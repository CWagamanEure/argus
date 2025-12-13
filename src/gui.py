import tkinter as tk
from tkinter import ttk, messagebox
import threading
from datetime import datetime
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.patches import Rectangle

class MarketDashboard:

    def __init__(self, root, pool_metrics):
        self.root = root
        self.root.title("Live Uniswap Pool Dashboard")
        self.root.geometry("1200x800")
        self.root.configure(bg="#0d1117")

        # dark theme
        self.style = ttk.Style()
        self.style.theme_use("clam")
        self.configure_dark_theme()

        # this is where the node connection will live
        # this pool_metrics is the object
        self.pool_metrics = pool_metrics
        self.connected = False
        self.streaming = False
        # data storage
        self.bar_duration = self.pool_metrics.get_bar_duration()
        self.max_bars = 10
        self.ohlc_bars = self.pool_metrics.candles() 
        self.current_bar = None
        self.bar_start_time = None
        self.price_history = self.pool_metrics.price_history() 
        self.last_update_time = None
        # TODO implement markov model
        self.regime_model = None


        # Thread synch
        self.bar_lock = threading.Lock()
        self.update_thread = None
        self.running = False

        # Build the UI
        self.setup_ui()
        self.setup_chart()


    def configure_dark_theme(self):
        bg_color = '#0d1117'                            # Main background
        fg_color = '#c9d1d9'                            # Text color
        accent_color = '#238636'                        # Button accent (green)
        entry_bg = '#161b22'                            # Input field background

        # Configure each widget type
        self.style.configure('TFrame', background=bg_color)
        self.style.configure('TLabelframe', background=bg_color, foreground=fg_color)
        self.style.configure('TLabelframe.Label', background=bg_color, foreground=fg_color,
                            font=('Segoe UI', 10, 'bold'))
        self.style.configure('TLabel', background=bg_color, foreground=fg_color,
                            font=('Segoe UI', 10))
        self.style.configure('TButton', background=accent_color, foreground='white',
                            font=('Segoe UI', 9, 'bold'), padding=(10, 5))
        self.style.map('TButton',
                      background=[('active', '#2ea043'), ('disabled', '#21262d')])
        self.style.configure('TEntry', fieldbackground=entry_bg, foreground=fg_color,
                            insertcolor=fg_color)
        # Red accent style for stop/disconnect buttons
        self.style.configure('Accent.TButton', background='#da3633', foreground='white')
        self.style.map('Accent.TButton',
                      background=[('active', '#f85149'), ('disabled', '#21262d')])

    def setup_ui(self):





