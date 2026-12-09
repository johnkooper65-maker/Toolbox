"""The small window of the Countdowns widget: the dates in a list, add a new one, remove one."""
import tkinter as tk
from tkinter import ttk

from toolbox_app import widgets_extra as wx


class CountdownWindow:
    def __init__(self, host):
        self.host = host
        self.win = win = tk.Toplevel(host.root)
        win.title("Countdowns")
        win.transient(host.root)
        win.resizable(False, False)
        body = tk.Frame(win)
        body.pack(fill="both", expand=True, padx=16, pady=14)
        tk.Label(body, text="Countdowns", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x")
        tk.Label(body, text="A game release, a birthday, a holiday: type a name and a date (2027-03-14 or 14-03-2027).",
                 fg="#888888", anchor="w", justify="left", wraplength=380).pack(fill="x", pady=(2, 8))
        self.lb = tk.Listbox(body, height=8, width=48, activestyle="none")
        self.lb.pack(fill="x")
        row = tk.Frame(body)
        row.pack(fill="x", pady=(8, 0))
        tk.Label(row, text="Name").grid(row=0, column=0, sticky="w")
        tk.Label(row, text="Date").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.name = tk.Entry(row, width=30)
        self.name.grid(row=0, column=1, sticky="we", padx=(8, 0))
        self.day = tk.Entry(row, width=14)
        self.day.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=(4, 0))
        self.yearly = tk.BooleanVar(value=False)
        tk.Checkbutton(row, text="Every year (birthdays)", variable=self.yearly).grid(row=2, column=1, sticky="w", padx=(4, 0))
        self.msg = tk.Label(body, text="", anchor="w", fg="#c0392b")
        self.msg.pack(fill="x", pady=(6, 0))
        btns = tk.Frame(body)
        btns.pack(fill="x", pady=(6, 0))
        tk.Button(btns, text="Add", width=10, command=self.add).pack(side="left")
        tk.Button(btns, text="Remove selected", command=self.remove).pack(side="left", padx=8)
        tk.Button(btns, text="Close", command=win.destroy).pack(side="right")
        self.refresh()
        try:
            host.apply_theme(win)
        except Exception:                                     # noqa: BLE001
            pass

    def refresh(self):
        self.lb.delete(0, "end")
        for e in wx.countdowns():
            d = wx.days_left(e)
            self.lb.insert("end", f"{e['name']}   {e['date']}{'  (yearly)' if e['yearly'] else ''}   -   {wx.countdown_text(d)}")

    def add(self):
        entry = wx.add_countdown(self.name.get(), self.day.get(), self.yearly.get())
        if entry is None:
            self.msg.config(text="Type a name and a date like 2027-03-14.")
            return False
        self.msg.config(text="")
        self.name.delete(0, "end")
        self.day.delete(0, "end")
        self.refresh()
        return True

    def remove(self):
        sel = self.lb.curselection()
        if sel and wx.remove_countdown(sel[0]):
            self.refresh()
            return True
        return False
