import threading, queue
from datetime import datetime
from collections import deque
from adapters.cex_node import Quote
from app.config import default_rpc_for_chain
from app.state import DashboardState, compute_ref_mid
from backend.engine import MarketEngine


class DashboardController:
    def __init__(self, view):
        self.view = view
        self.ui_queue: "queue.Queue[dict]" = queue.Queue()
        self.stop_event = threading.Event()
        self.backend_thread = None

        self.state = DashboardState(max_bars=int(self.view.max_bars_var.get()))
        self.streaming = False

        self.engine = MarketEngine(self.ui_queue, self.stop_event)

        # wire buttons
        self.view.start_btn.config(command=self.start_stream)
        self.view.stop_btn.config(command=self.stop_stream)
        self.view.hmm_apply_btn.config(command=self.apply_hmm_warmup)

        # poll loop
        self.view.root.after(50, self.poll_ui_queue)
        self.view.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def start_stream(self):
        if self.streaming:
            return

        chain = self.view.chain_var.get().strip().lower()
        wss = default_rpc_for_chain(chain)
        pool = self.view.pool_var.get().strip()

        if not wss.startswith("ws"):
            self.view.show_error("Bad RPC", "WSS RPC must start with ws:// or wss://")
            return
        if not (pool.startswith("0x") and len(pool) == 42):
            self.view.show_error("Bad Pool", "Pool address must be a 42-char hex address (0x...)")
            return

        try:
            bar_sec = int(self.view.bar_sec_var.get().strip())
            max_bars = int(self.view.max_bars_var.get().strip())
            if bar_sec <= 0 or max_bars <= 0:
                raise ValueError
        except Exception:
            self.view.show_error("Bad Inputs", "Bar sec / Max bars must be positive integers.")
            return

        if not self.apply_hmm_warmup(show_feedback=False):
            return

        # reset state
        self.state = DashboardState(max_bars=max_bars, gui_candles=deque(maxlen=max_bars))
        self.view.price_label.config(text="---.--")
        self.view.cex_price_label.config(text="---.--")
        self.view.basis_label.config(text="Basis: -- bps")
        self.view.meta_label.config(text="")
        self.view.chart.draw(
            self.state.gui_candles,
            self.state.gui_cur,
            self.state.pair_label,
            self.state.total_candles,
        )

        self.stop_event.clear()
        self.streaming = True
        self.view.start_btn.config(state="disabled")
        self.view.stop_btn.config(state="normal")
        self.view.set_status("● STREAMING", "#58a6ff")

        self.backend_thread = threading.Thread(
            target=self.engine.run, args=(wss, chain, pool, bar_sec), daemon=True
        )
        self.backend_thread.start()

    def apply_hmm_warmup(self, show_feedback: bool = True) -> bool:
        try:
            warmup = int(self.view.hmm_candles_var.get().strip())
            if warmup <= 0:
                raise ValueError
        except Exception:
            self.view.show_error("Bad HMM Warmup", "HMM warmup candles must be a positive integer.")
            return False

        self.engine.set_calibrate_after(warmup)
        if show_feedback:
            self.view.set_status(f"● HMM warmup set to {warmup}", "#8b949e")
        return True

    def stop_stream(self):
        if not self.streaming:
            return
        self.stop_event.set()
        self.streaming = False
        self.view.start_btn.config(state="normal")
        self.view.stop_btn.config(state="disabled")
        self.view.set_status("● STOPPING...", "#d29922")

    def _update_prices(self):
        ref_choice = self.view.cex_primary_var.get()
        ref_mid, ref_venue = compute_ref_mid(self.state, ref_choice, max_age_s=3.0)

        if ref_mid is not None:
            self.view.cex_price_label.config(text=f"{ref_mid:.4f} ({ref_venue})")
        else:
            self.view.cex_price_label.config(text="---.--")

        dex = self.state.last_dex_px
        if dex is not None and ref_mid is not None and ref_mid > 0:
            basis_bps = (float(dex) / float(ref_mid) - 1.0) * 10_000
            self.view.basis_label.config(text=f"Basis: {basis_bps:+.1f} bps")
        else:
            self.view.basis_label.config(text="Basis: -- bps")

    def poll_ui_queue(self):
        try:
            while True:
                msg = self.ui_queue.get_nowait()
                t = msg.get("type")

                if t == "error":
                    self.streaming = False
                    self.view.start_btn.config(state="normal")
                    self.view.stop_btn.config(state="disabled")
                    self.view.set_status("● ERROR", "#f85149")
                    self.view.show_error("Backend Error", msg.get("msg", "Unknown error"))

                elif t == "meta":
                    self.state.pair_label = f"{msg['sym0']}/{msg['sym1']}"
                    self.view.meta_label.config(
                        text=f"{self.state.pair_label}  dec0={msg['dec0']} dec1={msg['dec1']}"
                    )
                    self.view.set_status("● STREAMING", "#58a6ff")
                    self.view.chart.draw(
                        self.state.gui_candles,
                        self.state.gui_cur,
                        self.state.pair_label,
                        self.state.total_candles,
                    )

                elif t == "snapshot":
                    self.state.gui_cur = msg.get("cur")
                    p = msg.get("price")
                    ts = msg.get("ts")
                    if p is not None:
                        self.state.last_dex_px = float(p)
                        if ts is not None:
                            ts_str = datetime.fromtimestamp(int(ts)).strftime("%H:%M:%S")
                            self.view.price_label.config(text=f"{p:,.4f} ({ts_str})")
                        else:
                            self.view.price_label.config(text=f"{p:,.4f}")

                    self._update_prices()
                    self.view.chart.draw(
                        self.state.gui_candles,
                        self.state.gui_cur,
                        self.state.pair_label,
                        self.state.total_candles,
                    )

                elif t == "candle":
                    c = msg["candle"]
                    self.state.total_candles += 1
                    if self.state.gui_cur is not None and self.state.gui_cur.get("t") == c.get("t"):
                        self.state.gui_cur = None
                    self.state.gui_candles.append(c)
                    self.view.chart.draw(
                        self.state.gui_candles,
                        self.state.gui_cur,
                        self.state.pair_label,
                        self.state.total_candles,
                    )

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
                    self.state.cex_quotes[ex] = q
                    self._update_prices()

                elif t == "stopped":
                    self.streaming = False
                    self.view.start_btn.config(state="normal")
                    self.view.stop_btn.config(state="disabled")
                    self.view.set_status("● DISCONNECTED", "#f85149")

        except queue.Empty:
            pass

        self.view.root.after(50, self.poll_ui_queue)

    def on_close(self):
        try:
            self.stop_event.set()
        except Exception:
            pass
        self.view.root.destroy()
