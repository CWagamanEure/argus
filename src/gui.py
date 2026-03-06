import os
import tempfile
from pathlib import Path
from dotenv import load_dotenv
import tkinter as tk


def _ensure_plot_cache_dirs():
    """
    Matplotlib/fontconfig can stall at startup if HOME cache dirs are not writable.
    Point both caches to a writable temp location when needed.
    """
    if os.getenv("MPLCONFIGDIR"):
        return

    default_mpl = Path.home() / ".matplotlib"
    if default_mpl.exists() and os.access(default_mpl, os.W_OK):
        return

    cache_root = Path(tempfile.gettempdir()) / "argus-cache"
    (cache_root / "matplotlib").mkdir(parents=True, exist_ok=True)
    (cache_root / "xdg").mkdir(parents=True, exist_ok=True)
    os.environ["MPLCONFIGDIR"] = str(cache_root / "matplotlib")
    os.environ.setdefault("XDG_CACHE_HOME", str(cache_root / "xdg"))


def main():
    _ensure_plot_cache_dirs()
    load_dotenv()
    from ui.view import DashboardView
    from ui.controller import DashboardController

    root = tk.Tk()
    view = DashboardView(root)
    DashboardController(view)
    root.mainloop()


if __name__ == "__main__":
    main()
