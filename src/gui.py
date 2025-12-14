import os
import threading
import queue
import asyncio
import contextlib
import time
from collections import deque
import numpy as np
from datetime import datetime
from regime_hmm import HMMRegime
from cex_node import CexNode, Quote, composite_mid

import tkinter as tk
from tkinter import ttk, messagebox

import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.patches import Rectangle
import matplotlib.ticker as mticker

from dotenv import load_dotenv
load_dotenv()

# Your modules
from pool_node import PoolNode
from pool_metrics import PoolMetrics

# Try multiple env var names per chain (so you can use MAINNET_RPC or MAINNET_WSS, etc.)
CHAIN_TO_ENVS = {
    "mainnet": ["MAINNET_WSS", "MAINNET_RPC"],
    "base": ["BASE_WSS", "BASE_RPC"],
    "arbitrum": ["ARBITRUM_WSS", "ARBITRUM_RPC"],
    "polygon": ["POLYGON_WSS", "POLYGON_RPC"],
}
CHAIN_TO_ID = {
    "mainnet": 1,
    "base": 8453,
    "arbitrum": 42161,
    "polygon": 137,
}


def default_rpc_for_chain(chain: str) -> str:
    for env in CHAIN_TO_ENVS.get(chain, []):
        v = os.getenv(env, "").strip()
        if v:
            return v
    return ""

def bar_vol_feature(candle):
    """
    range vol proxy
    """
    c = float(candle["c"])
    h = float(candle["h"])
    l = float(candle["l"])
    eps = 1e-12
    return max((h-l) / max(c, eps), 0.0)

# =============================================================================
# GUI APP
# =============================================================================
class MarketDashboard:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Live Uniswap Pool Dashboard")
        self.root.geometry("1200x800")
        self.root.configure(bg="#0d1117")

        # ttk dark theme
        self.style = ttk.Style()
        self.style.theme_use("clam")
        self.configure_dark_theme()

        # Thread-safe queue from backend -> GUI
        self.ui_queue: "queue.Queue[dict]" = queue.Queue()

        # Backend control
        self.stop_event = threading.Event()
        self.backend_thread: threading.Thread | None = None

        # GUI-owned rolling candles (don’t share deques across threads)
        self.max_bars = 30
        self.gui_candles = deque(maxlen=self.max_bars)
        self.total_candles = 0

        # Current forming candle snapshot (dict)
        self.gui_cur: dict | None = None

        # GUI state
        self.streaming = False

        # pool info (title label)
        self.pair_label: str | None = None

        self.cex_quotes = {}
        self.cex_primary_var = tk.StringVar(value="composite")
        self.basis_label = None

        # CEX and DEX prices used for markout and other calcs
        self.last_dex_px = None
        self.last_cex_px = None
        self.last_cex_venue = None 
        self.last_cex_ts = None 
        self.current_basis = 0

        # Build UI
        self.setup_ui()
        self.setup_chart()

        # Poll backend messages
        self.root.after(50, self.poll_ui_queue)

        # Clean shutdown
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    # ---------------------- THEME ----------------------
    def configure_dark_theme(self):
        bg = "#0d1117"
        fg = "#c9d1d9"
        accent = "#238636"
        entry_bg = "#161b22"

        self.style.configure("TFrame", background=bg)
        self.style.configure("TLabelframe", background=bg, foreground=fg)
        self.style.configure(
            "TLabelframe.Label",
            background=bg,
            foreground=fg,
            font=("Segoe UI", 10, "bold"),
        )
        self.style.configure("TLabel", background=bg, foreground=fg, font=("Segoe UI", 10))
        self.style.configure(
            "TButton",
            background=accent,
            foreground="white",
            font=("Segoe UI", 9, "bold"),
            padding=(10, 5),
        )
        self.style.map("TButton", background=[("active", "#2ea043"), ("disabled", "#21262d")])

        self.style.configure("TEntry", fieldbackground=entry_bg, foreground=fg, insertcolor=fg)

        self.style.configure("Accent.TButton", background="#da3633", foreground="white")
        self.style.map("Accent.TButton", background=[("active", "#f85149"), ("disabled", "#21262d")])

    # ---------------------- UI ----------------------
    def setup_ui(self):
        main = ttk.Frame(self.root, padding="15")
        main.grid(row=0, column=0, sticky="nsew")

        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(2, weight=1)

        # Header
        header = ttk.Frame(main)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 15))

        title = tk.Label(
            header,
            text="◈ LIVE UNISWAP DASHBOARD",
            font=("JetBrains Mono", 18, "bold"),
            bg="#0d1117",
            fg="#58a6ff",
        )
        title.pack(side="left")

        self.status_indicator = tk.Label(
            header,
            text="● DISCONNECTED",
            font=("Segoe UI", 10, "bold"),
            bg="#0d1117",
            fg="#f85149",
        )
        self.status_indicator.pack(side="right", padx=10)

        # Control Panel
        control = ttk.LabelFrame(main, text="Control Panel", padding="10")
        control.grid(row=1, column=0, sticky="ew", pady=(0, 15))

        control.columnconfigure(1, weight=0)  # chain dd
        control.columnconfigure(3, weight=0)  # bar sec entry
        control.columnconfigure(5, weight=0)  # max bars entry
        control.columnconfigure(7, weight=1)  # <-- CEX ref widget can expand
        control.columnconfigure(8, weight=1)  # <-- spacer column pushes buttons right

        ttk.Label(control, text="CEX Ref:").grid(row=0, column=6, sticky="w", padx=(12,8), pady=4)
        self.cex_ref_dd = ttk.Combobox(
            control,
            textvariable=self.cex_primary_var,
            values=["composite", "coinbase", "binance_us"],
            state="readonly",
            width=18,
        )
        self.cex_ref_dd.grid(row=0, column=7, sticky="ew", pady=4)


        self.chain_var = tk.StringVar(value="base")

        ttk.Label(control, text="Chain:").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        self.chain_dd = ttk.Combobox(
            control,
            textvariable=self.chain_var,
            values=["mainnet", "base", "arbitrum", "polygon"],
            state="readonly",
            width=10,
        )
        self.chain_dd.grid(row=0, column=1, sticky="w", pady=4)

        ttk.Label(control, text="Bar sec:").grid(row=0, column=2, sticky="w", padx=(12, 8), pady=4)
        self.bar_sec_var = tk.StringVar(value="5")
        self.bar_entry = ttk.Entry(control, textvariable=self.bar_sec_var, width=8)
        self.bar_entry.grid(row=0, column=3, sticky="w", pady=4)

        btns = ttk.Frame(control)
        btns.grid(row=0, column=9, rowspan=2, sticky="e", padx=(12, 0))

        self.start_btn = ttk.Button(btns, text="▶ Start", command=self.start_stream)
        self.start_btn.pack(side="top", fill="x", pady=(0, 6))

        self.stop_btn = ttk.Button(
            btns,
            text="■ Stop",
            style="Accent.TButton",
            command=self.stop_stream,
            state="disabled",
        )
        self.stop_btn.pack(side="top", fill="x")

        # Row 1: Pool + Max bars
        ttk.Label(control, text="Pool:").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        self.pool_var = tk.StringVar(value="0xd0b53D9277642d899DF5C87A3966A349A798F224")
        self.pool_entry = ttk.Entry(control, textvariable=self.pool_var)
        self.pool_entry.grid(row=1, column=1, columnspan=5, sticky="ew", pady=4)

        ttk.Label(control, text="Max bars:").grid(row=0, column=4, sticky="w", padx=(12, 8), pady=4)
        self.max_bars_var = tk.StringVar(value=str(self.max_bars))
        self.max_bars_entry = ttk.Entry(control, textvariable=self.max_bars_var, width=8)
        self.max_bars_entry.grid(row=0, column=5, sticky="w", pady=4)

        # Live price
        price_frame = ttk.Frame(main)
        price_frame.grid(row=3, column=0, sticky="ew", pady=(10, 0))

        ttk.Label(price_frame, text="CEX:", font=("Segoe UI", 10)).pack(side="left", padx=(24, 0))
        self.cex_price_label = tk.Label(
            price_frame,
            text="---.--",
            font=("JetBrains Mono", 16, "bold"),
            bg="#0d1117",
            fg="#ffa657",
        )
        self.cex_price_label.pack(side="left", padx=(8, 0))


        # Last price label
        ttk.Label(price_frame, text="Last Price:", font=("Segoe UI", 10)).pack(side="left")
        self.price_label = tk.Label(
            price_frame,
            text="---.--",
            font=("JetBrains Mono", 16, "bold"),
            bg="#0d1117",
            fg="#7ee787",
        )
        self.price_label.pack(side="left", padx=(8, 0))

        # Basis cex label 
        self.basis_label = tk.Label(
            price_frame,
            text=f"Basis: {self.current_basis} bps",
            font=("JetBrains Mono", 12, "bold"),
            bg="#0d1117",
            fg="#8b949e",
        )
        self.basis_label.pack(side="left", padx=(16, 0))


        #meta label
        self.meta_label = tk.Label(
            price_frame,
            text="",
            font=("JetBrains Mono", 10),
            bg="#0d1117",
            fg="#8b949e",
        )
        self.meta_label.pack(side="right")

        # Chart container
        chart_frame = ttk.LabelFrame(main, text="OHLC (bars) from Uniswap Swap Stream", padding="10")
        chart_frame.grid(row=2, column=0, sticky="nsew")
        chart_frame.columnconfigure(0, weight=1)
        chart_frame.rowconfigure(0, weight=1)

        self.chart_container = ttk.Frame(chart_frame)
        self.chart_container.grid(row=0, column=0, sticky="nsew")
        self.chart_container.columnconfigure(0, weight=1)
        self.chart_container.rowconfigure(0, weight=1)

    # ---------------------- CHART ----------------------
    def setup_chart(self):
        plt.style.use("dark_background")
        self.fig, self.ax = plt.subplots(figsize=(12, 6), facecolor="#0d1117")
        self.ax.set_facecolor("#161b22")

        self.canvas = FigureCanvasTkAgg(self.fig, master=self.chart_container)
        self.canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")

        self.ax.set_title("Waiting for data...", color="#c9d1d9", fontsize=12, fontweight="bold")
        self.ax.grid(True, alpha=0.2, color="#30363d", linestyle="--")
        self.fig.tight_layout()
        self.canvas.draw()

    def draw_chart(self):
        self.ax.clear()
        self.ax.set_facecolor("#161b22")
        self.ax.grid(True, alpha=0.2, color="#30363d", linestyle="--")
        self.ax.tick_params(colors="#8b949e", labelsize=9)

        # No scientific offset like +3.104e3
        self.ax.ticklabel_format(axis="y", style="plain", useOffset=False)
        self.ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.2f"))

        for spine in self.ax.spines.values():
            spine.set_color("#30363d")

        bars = list(self.gui_candles)
        if self.gui_cur is not None:
            bars = bars + [self.gui_cur]

        if not bars:
            self.ax.set_title("Waiting for data...", color="#c9d1d9", fontsize=12, fontweight="bold")
            self.canvas.draw_idle()
            return

        lows = [b["l"] for b in bars]
        highs = [b["h"] for b in bars]
        y_min, y_max = min(lows), max(highs)
        pad = max((y_max - y_min) * 0.1, 0.01)
        y_min -= pad
        y_max += pad

        # color of regimes
        BG = ["#2ea043", "#d29922", "#f85149"]

        width = 0.6
        for i, b in enumerate(bars):
            o, h, l, c = b["o"], b["h"], b["l"], b["c"]

            regime = int(b.get("regime", 0))
            regime = max(0, min(regime, 2))

            bg = Rectangle(
                (i - 0.5, y_min),
                1.0,
                (y_max - y_min),
                facecolor=BG[regime],
                edgecolor="none",
                alpha=0.10,
                zorder=0,
            )
            self.ax.add_patch(bg)

            up = c >= o
            body_color = "#3fb950" if up else "#f85149"
            edge_color = "#7ee787" if up else "#ff7b72"

            body_bottom = min(o, c)
            body_height = max(abs(c - o), 0.0001)

            rect = Rectangle(
                (i - width / 2, body_bottom),
                width,
                body_height,
                facecolor=body_color,
                edgecolor=edge_color,
                linewidth=1.5,
                alpha=0.9,
                zorder=2,
            )
            self.ax.add_patch(rect)

            # wicks
            self.ax.plot([i, i], [l, body_bottom], color=edge_color, linewidth=1.5, zorder=1)
            self.ax.plot([i, i], [body_bottom + body_height, h], color=edge_color, linewidth=1.5, zorder=1)

        x_labels = [datetime.fromtimestamp(b["t"]).strftime("%H:%M:%S") for b in bars]
        self.ax.set_xticks(range(len(bars)))
        self.ax.set_xticklabels(x_labels, rotation=45, ha="right", fontsize=8, color="#8b949e")

        self.ax.set_ylim(y_min, y_max)
        self.ax.set_xlim(-0.5, max(len(bars) - 0.5, 5))
        self.ax.set_ylabel("Price", color="#8b949e")
        self.ax.set_xlabel("Time", color="#8b949e")

        label = self.pair_label or self.pool_var.get().strip()
        self.ax.set_title(
            f"{label} | Shown: {len(bars) } | Total closed: {self.total_candles}",
            color="#c9d1d9",
            fontsize=12,
            fontweight="bold",
        )

        self.fig.tight_layout()
        self.canvas.draw_idle()

    # ---------------------- BACKEND CONTROL ----------------------
    def start_stream(self):
        if self.streaming:
            return
        self.total_candles = 0

        chain = self.chain_var.get().strip().lower()
        wss = default_rpc_for_chain(chain) 
        pool = self.pool_var.get().strip()

        if not wss.startswith("ws"):
            messagebox.showerror("Bad RPC", "WSS RPC must start with ws:// or wss://")
            return
        if not (pool.startswith("0x") and len(pool) == 42):
            messagebox.showerror("Bad Pool", "Pool address must be a 42-char hex address (0x...)")
            return

        try:
            bar_sec = int(self.bar_sec_var.get().strip())
            if bar_sec <= 0:
                raise ValueError
        except Exception:
            messagebox.showerror("Bad Bar Duration", "Bar sec must be a positive integer.")
            return

        try:
            self.max_bars = int(self.max_bars_var.get().strip())
            if self.max_bars <= 0:
                raise ValueError
        except Exception:
            messagebox.showerror("Bad Max Bars", "Max bars must be a positive integer.")
            return

        # Reset GUI state
        self.gui_candles = deque(maxlen=self.max_bars)
        self.gui_cur = None
        self.pair_label = None
        self.price_label.config(text="---.--")
        self.meta_label.config(text="")
        self.draw_chart()

        self.stop_event.clear()
        self.streaming = True
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.status_indicator.config(text="● STREAMING", fg="#58a6ff")

        self.backend_thread = threading.Thread(
            target=self._backend_thread_main,
            args=(wss, chain, pool, bar_sec),
            daemon=True,
        )
        self.backend_thread.start()

    def stop_stream(self):
        if not self.streaming:
            return
        self.stop_event.set()
        self.streaming = False

        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.status_indicator.config(text="● STOPPING...", fg="#d29922")

    def _backend_thread_main(self, wss: str, chain: str, pool: str, bar_sec: int):
        asyncio.run(self._backend_async_main(wss, chain, pool, bar_sec))

    async def _backend_async_main(self, wss: str, chain: str, pool: str, bar_sec: int):
        node = PoolNode(wss, chain, pool)

        try:
            await node.connect()
        except Exception as e:
            self.ui_queue.put({"type": "error", "msg": f"Failed to connect: {e!r}"})
            self.ui_queue.put({"type": "stopped"})
            return

        # Verify chain id matches selected chain (helps a ton with “wrong RPC” confusion)
        try:
            cid = await node.w3.eth.chain_id
            expected = CHAIN_TO_ID.get(chain)
            if expected is not None and cid != expected:
                self.ui_queue.put(
                    {
                        "type": "error",
                        "msg": f"RPC chain_id={cid}, expected {expected} for {chain}. Wrong RPC selected.",
                    }
                )
                await node.close()
                self.ui_queue.put({"type": "stopped"})
                return
        except Exception:
            # If chain id fetch fails, don’t hard fail; just proceed.
            pass

        # Init metrics (metadata + price conversion helpers)
        try:
            metrics = PoolMetrics(node, bar_duration=bar_sec)
            await metrics.init()
            # Compatibility guard: some older versions used candle_sec instead of bar_duration
        except Exception as e:
            self.ui_queue.put({"type": "error", "msg": f"Backend init failed: {e!r}"})
            with contextlib.suppress(Exception):
                await node.close()
            self.ui_queue.put({"type": "stopped"})
            return


        # ---- Regime model (online HMM over bar volatility) ----
        hmm = HMMRegime(n_states=3, sticky=0.97)
        vol_hist = deque(maxlen=600)     # keep recent vol history
        CALIBRATE_AFTER = 60             # wait for ~60 closed bars before calibrating

        self.ui_queue.put(
            {
                "type": "meta",
                "sym0": metrics.sym0,
                "sym1": metrics.sym1,
                "dec0": metrics.dec0,
                "dec1": metrics.dec1,
            }
        )

        # Subscribe to swaps
        swap_q = asyncio.Queue(maxsize=5000)
        swap_task = asyncio.create_task(node.run_swaps(swap_q))

        #======== CEX task=====================
        cex_q = asyncio.Queue(maxsize=2000)
        cex = CexNode(metrics.sym0, metrics.sym1)
        cex_task = asyncio.create_task(cex.run(cex_q, self.stop_event))


        async def cex_forwarder():
            while not self.stop_event.is_set():
                try:
                    m = await asyncio.wait_for(cex_q.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue
                self.ui_queue.put(m)
        cex_fwd_task = asyncio.create_task(cex_forwarder())

        # Backend candle state (TIME-BASED)
        lock = asyncio.Lock()
        last_px: float | None = None
        last_trade_ts: int | None = None
        last_trade_block: int | None = None




        def new_candle(bucket_ts: int, px: float) -> dict:
            return {"t": bucket_ts, "o": px, "h": px, "l": px, "c": px, "n": 0, "vol0": 0.0, "vol1": 0.0}

        async def seed_price_and_candle():
            nonlocal last_px
            try:
                s0 = await node.pool.functions.slot0().call()
                sqrtP = int(s0[0])
                last_px = float(metrics.price(sqrtP))
            except Exception:
                last_px = None

            if last_px is None:
                return

            now = int(time.time())
            bucket = now - (now % bar_sec)
            metrics._cur = new_candle(bucket, last_px)
            self.ui_queue.put(
                {
                    "type": "snapshot",
                    "cur": dict(metrics._cur),
                    "price": last_px,
                    "ts": now,
                    "block": None,
                }
            )

        async def apply_swap_to_current(ev: dict):
            """
            Update the *current* time-based bar with a swap event.
            Bars are closed only by bar_clock(), not by event-driven rollover.
            """
            nonlocal last_px, last_trade_ts, last_trade_block

            ts = int(ev.get("ts") or time.time())
            args = ev["args"]
            sqrtP = int(args["sqrtPriceX96"])
            px = float(metrics.price(sqrtP))

            # amounts -> volumes
            amt0 = abs(int(args["amount0"])) / (10 ** int(metrics.dec0))
            amt1 = abs(int(args["amount1"])) / (10 ** int(metrics.dec1))

            bucket = ts - (ts % bar_sec)

            # Ensure a current candle exists and is aligned
            if metrics._cur is None:
                if last_px is None:
                    last_px = px
                metrics._cur = new_candle(bucket, last_px)

            # If somehow we jumped forward multiple buckets (rare), fast-forward with empty closes
            while metrics._cur["t"] < bucket:
                closed = dict(metrics._cur)
                if hasattr(metrics, "candles"):
                    try:
                        metrics.candles.append(closed)
                    except Exception:
                        pass
                self.ui_queue.put({"type": "candle", "candle": closed})

                next_bucket = metrics._cur["t"] + bar_sec
                carry = float(metrics._cur["c"])
                metrics._cur = new_candle(next_bucket, carry)

            # Update OHLC
            metrics._cur["h"] = max(metrics._cur["h"], px)
            metrics._cur["l"] = min(metrics._cur["l"], px)
            metrics._cur["c"] = px
            metrics._cur["n"] += 1
            metrics._cur["vol0"] += float(amt0)
            metrics._cur["vol1"] += float(amt1)

            last_px = px
            last_trade_ts = ts
            last_trade_block = ev.get("blockNumber")

        async def bar_clock():
            """
            Close bars at strict time boundaries every bar_sec, even if there are no swaps.
            """
            nonlocal last_px

            while not self.stop_event.is_set():
                now = time.time()
                # next boundary in epoch seconds
                next_boundary = (int(now) - (int(now) % bar_sec)) + bar_sec
                await asyncio.sleep(max(0.0, next_boundary - time.time()))

                async with lock:
                    if metrics._cur is None:
                        # nothing yet; try to seed again
                        if last_px is None:
                            try:
                                s0 = await node.pool.functions.slot0().call()
                                last_px = float(metrics.price(int(s0[0])))
                            except Exception:
                                continue
                        bucket = next_boundary - bar_sec
                        metrics._cur = new_candle(bucket, last_px)
                        continue

                    # Close current candle
                    closed = dict(metrics._cur)
                    if hasattr(metrics, "candles"):
                        try:
                            metrics.candles.append(closed)
                        except Exception:
                            pass
                    vol = bar_vol_feature(closed)
                    vol_hist.append(vol)
                    if (not hmm.calibrated) and (len(vol_hist) >= CALIBRATE_AFTER):
                        hmm.calibrate(list(vol_hist))
                    if hmm.calibrated:
                        regime, probs = hmm.update(vol)
                    else:
                        regime, probs = 0, None

                    closed["vol"] = vol
                    closed["regime"] = regime
                    closed["regime_probs"] = probs.tolist() if probs is not None else None
                    self.ui_queue.put({"type": "candle", "candle": closed})

                    # Start next candle with carry-forward close
                    carry = float(metrics._cur["c"])
                    metrics._cur = new_candle(next_boundary, carry)

                    # Push a snapshot so GUI shows the new forming candle immediately
                    self.ui_queue.put(
                        {
                            "type": "snapshot",
                            "cur": dict(metrics._cur),
                            "price": carry,
                            "ts": int(time.time()),
                            "block": None,
                        }
                    )

        # Seed initial price/candle, start the clock
        try:
            await seed_price_and_candle()
        except Exception:
            pass

        bar_task = asyncio.create_task(bar_clock())

        # Snapshot throttle (seconds)
        SNAPSHOT_EVERY = 0.20  # ~5 fps max
        last_snapshot_t = 0.0


        #============================================================
        #========== MAIN LOOP=======================================
        #============================================================
        try:
            while not self.stop_event.is_set():
                try:
                    ev = await asyncio.wait_for(swap_q.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue

                async with lock:
                    await apply_swap_to_current(ev)

                    nowm = time.monotonic()
                    if metrics._cur is not None and (nowm - last_snapshot_t) >= SNAPSHOT_EVERY:
                        last_snapshot_t = nowm
                        # Prefer actual last trade timestamp for the price label
                        show_ts = last_trade_ts if last_trade_ts is not None else int(time.time())
                        self.ui_queue.put(
                            {
                                "type": "snapshot",
                                "cur": dict(metrics._cur),
                                "price": float(metrics._cur["c"]),
                                "ts": show_ts,
                                "block": last_trade_block,
                            }
                        )

        except Exception as e:
            self.ui_queue.put({"type": "error", "msg": f"Backend crashed: {e!r}"})
        finally:
            bar_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await bar_task

            swap_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await swap_task

            cex_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await cex_task

            cex_fwd_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await cex_fwd_task

            with contextlib.suppress(Exception):
                await node.close()

            self.ui_queue.put({"type": "stopped"})

    def _update_cex_and_basis_labels(self):
        """
        computes the current basis and updates the labels
        """
        ref_choice = self.cex_primary_var.get()

        ref_mid = None
        ref_venue= None

        if ref_choice == "composite":
            ref_mid = composite_mid(self.cex_quotes, max_age_s=3.0)
            ref_venue="composite"
        else:
            q = self.cex_quotes.get(ref_choice)
            if q and (time.time() - float(q.ts)) <= 3.0:
                ref_mid = float(q.mid)
                ref_venue = ref_choice

        if ref_mid is not None and ref_mid > 0:
            self.cex_price_label.config(text=f"{ref_mid:.2f} ({ref_venue})")
            self.last_cex_px = ref_mid
        else:
            self.cex_price_label.config(text="---.--")
            self.last_cex_px = None

        dex = self.last_dex_px
        if dex is not None and ref_mid is not None and ref_mid > 0:
            basis_bps = (float(dex) / float(ref_mid)-1.0) * 10_000
            self.basis_label.config(text=f"Basis: {basis_bps:+.1f} bps")
        else:
            self.basis_label.config(text="Basis: -- bps")


    # ---------------------- UI MESSAGE PUMP ----------------------
    def poll_ui_queue(self):
        try:
            while True:
                msg = self.ui_queue.get_nowait()
                t = msg.get("type")

                if t == "error":
                    self.streaming = False
                    self.start_btn.config(state="normal")
                    self.stop_btn.config(state="disabled")
                    self.status_indicator.config(text="● ERROR", fg="#f85149")
                    messagebox.showerror("Backend Error", msg.get("msg", "Unknown error"))

                elif t == "meta":
                    self.pair_label = f"{msg['sym0']}/{msg['sym1']}"
                    self.meta_label.config(
                        text=f"{msg['sym0']}/{msg['sym1']}  cb={msg.get('cb_product')} bn={msg.get('bn_stream')} dec0={msg['dec0']} dec1={msg['dec1']}"
                    )
                    self.status_indicator.config(text="● STREAMING", fg="#58a6ff")
                    self.draw_chart()

                elif t == "snapshot":
                    self.gui_cur = msg.get("cur")

                    p = msg.get("price")
                    ts = msg.get("ts")
                    if p is not None:
                        self.last_dex_px = float(p)
                        if ts is not None:
                            ts_str = datetime.fromtimestamp(int(ts)).strftime("%H:%M:%S")
                            self.price_label.config(text=f"{p:,.2f}  ({ts_str})")
                        else:
                            self.price_label.config(text=f"{p:,.2f}")


                    self._update_cex_and_basis_labels()
                    self.draw_chart()

                elif t == "candle":
                    c = msg["candle"]
                    self.total_candles +=1

                    if self.gui_cur is not None and self.gui_cur.get("t") == c.get("t"):
                        self.gui_cur = None

                    self.gui_candles.append(c)
                    self.draw_chart()

                elif t == "stopped":
                    self.streaming = False
                    self.start_btn.config(state="normal")
                    self.stop_btn.config(state="disabled")
                    self.status_indicator.config(text="● DISCONNECTED", fg="#f85149")

                elif t == "cex":
                    ex = msg.get("ex") or msg.get("venue")
                    if not ex:
                        continue
                    q = Quote(
                        ex=ex,
                        bid=float(msg["bid"]),
                        ask=float(msg["ask"]),
                        mid=float(msg["mid"]),
                        ts=float(msg["ts"]),
                    )
                    self.cex_quotes[ex] = q
                    self.last_cex_px = q.mid
                    self.last_cex_venue = ex
                    self.last_cex_ts = q.ts
                    self._update_cex_and_basis_labels()

        except queue.Empty:
            pass

        self.root.after(50, self.poll_ui_queue)

    # ---------------------- CLEAN EXIT ----------------------
    def on_closing(self):
        try:
            self.stop_event.set()
        except Exception:
            pass
        self.root.destroy()


# =============================================================================
# ENTRY POINT
# =============================================================================
def main():
    load_dotenv()
    root = tk.Tk()
    MarketDashboard(root)
    root.mainloop()


if __name__ == "__main__":
    main()

