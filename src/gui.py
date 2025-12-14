from dotenv import load_dotenv
import tkinter as tk
from ui.view import DashboardView
from ui.controller import DashboardController

def main():
    load_dotenv()
    root = tk.Tk()
    view = DashboardView(root)
    DashboardController(view)
    root.mainloop()

if __name__ == "__main__":
    main()

