import tkinter as tk
from tkinter import ttk, messagebox
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from ui.chart import CandleChart


class DashboardView:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Live Uniswap Pool Dashboard")
        self.root.geometry("1200x800")
        self.root.configure(bg="#0d1117")

        self.style = ttk.Style()
        self.style.theme_use("clam")
        self._configure_dark_theme()

        # inputs
        self.chain_var = tk.StringVar(value="base")
        self.pool_var = tk.StringVar(value="0xd0b53D9277642d899DF5C87A3966A349A798F224")
        self.bar_sec_var = tk.StringVar(value="5")
        self.max_bars_var = tk.StringVar(value="30")
        self.cex_primary_var = tk.StringVar(value="composite")
        self.hmm_candles_var = tk.StringVar(value="60")

        self._build_ui()
        self._build_chart()

    def _configure_dark_theme(self):
        bg = "#0d1117"
        fg = "#c9d1d9"
        accent = "#238636"
        entry_bg = "#161b22"
        self.style.configure("TFrame", background=bg)
        self.style.configure("TLabelframe", background=bg, foreground=fg)
        self.style.configure(
            "TLabelframe.Label", background=bg, foreground=fg, font=("Segoe UI", 10, "bold")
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
        self.style.map(
            "Accent.TButton", background=[("active", "#f85149"), ("disabled", "#21262d")]
        )

    def _build_ui(self):
        main = ttk.Frame(self.root, padding="15")
        main.grid(row=0, column=0, sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(2, weight=1)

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
            header, text="● DISCONNECTED", font=("Segoe UI", 10, "bold"), bg="#0d1117", fg="#f85149"
        )
        self.status_indicator.pack(side="right", padx=10)

        # control panel
        control = ttk.LabelFrame(main, text="Control Panel", padding="10")
        control.grid(row=1, column=0, sticky="ew", pady=(0, 15))
        control.columnconfigure(7, weight=1)

        control.columnconfigure(1, weight=0)  # chain dd
        control.columnconfigure(3, weight=0)  # bar sec entry
        control.columnconfigure(5, weight=0)  # max bars entry
        control.columnconfigure(7, weight=1)  # cex ref expands
        control.columnconfigure(8, weight=1)  # spacer pushes buttons right

        ttk.Label(control, text="Chain:").grid(row=0, column=0, sticky="w")
        ttk.Combobox(
            control,
            textvariable=self.chain_var,
            values=["mainnet", "base", "arbitrum", "polygon"],
            state="readonly",
            width=10,
        ).grid(row=0, column=1, sticky="w")

        ttk.Label(control, text="Bar sec:").grid(row=0, column=2, sticky="w", padx=(12, 8))
        ttk.Entry(control, textvariable=self.bar_sec_var, width=8).grid(row=0, column=3, sticky="w")

        ttk.Label(control, text="Max bars:").grid(row=0, column=4, sticky="w", padx=(12, 8))
        ttk.Entry(control, textvariable=self.max_bars_var, width=8).grid(
            row=0, column=5, sticky="w"
        )

        ttk.Label(control, text="CEX Ref:").grid(row=0, column=6, sticky="w", padx=(12, 8))
        ttk.Combobox(
            control,
            textvariable=self.cex_primary_var,
            values=["composite", "coinbase", "binance_us"],
            state="readonly",
            width=18,
        ).grid(row=0, column=7, sticky="ew")

        ttk.Label(control, text="Pool:").grid(row=1, column=0, sticky="w")
        ttk.Entry(control, textvariable=self.pool_var).grid(
            row=1, column=1, columnspan=7, sticky="ew"
        )

        # buttons
        btns = ttk.Frame(control)
        btns.grid(row=0, column=9, rowspan=2, sticky="e", padx=(12, 0))
        self.start_btn = ttk.Button(btns, text="▶ Start")
        self.stop_btn = ttk.Button(btns, text="■ Stop", style="Accent.TButton", state="disabled")
        self.hmm_apply_btn = ttk.Button(btns, text="Apply HMM")
        self.hmm_label = ttk.Label(btns, text="HMM warmup:")
        self.hmm_entry = ttk.Entry(btns, textvariable=self.hmm_candles_var, width=8)
        self.start_btn.pack(side="top", fill="x", pady=(0, 6))
        self.stop_btn.pack(side="top", fill="x")
        self.hmm_label.pack(side="top", anchor="e", pady=(10, 2))
        self.hmm_entry.pack(side="top", fill="x")
        self.hmm_apply_btn.pack(side="top", fill="x", pady=(6, 0))

        # labels
        price_frame = ttk.Frame(main)
        price_frame.grid(row=3, column=0, sticky="ew", pady=(10, 0))

        self.cex_price_label = tk.Label(
            price_frame,
            text="---.--",
            font=("JetBrains Mono", 16, "bold"),
            bg="#0d1117",
            fg="#ffa657",
        )
        self.cex_price_label.pack(side="left", padx=(8, 0))

        self.price_label = tk.Label(
            price_frame,
            text="---.--",
            font=("JetBrains Mono", 16, "bold"),
            bg="#0d1117",
            fg="#7ee787",
        )
        self.price_label.pack(side="left", padx=(16, 0))

        self.basis_label = tk.Label(
            price_frame,
            text="Basis: -- bps",
            font=("JetBrains Mono", 12, "bold"),
            bg="#0d1117",
            fg="#8b949e",
        )
        self.basis_label.pack(side="left", padx=(16, 0))

        self.meta_label = tk.Label(
            price_frame, text="", font=("JetBrains Mono", 10), bg="#0d1117", fg="#8b949e"
        )
        self.meta_label.pack(side="right")

        # chart container
        chart_frame = ttk.LabelFrame(
            main, text="OHLC (bars) from Uniswap Swap Stream", padding="10"
        )
        chart_frame.grid(row=2, column=0, sticky="nsew")
        chart_frame.columnconfigure(0, weight=1)
        chart_frame.rowconfigure(0, weight=1)

        self.chart_container = ttk.Frame(chart_frame)
        self.chart_container.grid(row=0, column=0, sticky="nsew")
        self.chart_container.columnconfigure(0, weight=1)
        self.chart_container.rowconfigure(0, weight=1)

    def _build_chart(self):
        plt.style.use("dark_background")
        self.fig, self.ax = plt.subplots(figsize=(12, 6), facecolor="#0d1117")
        self.ax.set_facecolor("#161b22")

        self.canvas = FigureCanvasTkAgg(self.fig, master=self.chart_container)
        self.canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")
        self.chart = CandleChart(self.ax, self.canvas)

        self.ax.set_title("Waiting for data...")
        self.fig.tight_layout()
        self.canvas.draw_idle()

    # --- small helpers used by controller ---
    def show_error(self, title: str, msg: str):
        messagebox.showerror(title, msg)

    def set_status(self, text: str, color: str):
        self.status_indicator.config(text=text, fg=color)
