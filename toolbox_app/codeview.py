"""Shows what the QR codes and barcodes inside a picture say (Paint, the viewer and the file editors share this)."""
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox

from toolbox_app import qr_engine as qe


def scan_async(widget, source, done, thorough=False):
    """Look for codes in a PIL image or a path without freezing the window; done(list) runs on the Tk thread."""
    box = {}

    def work():
        try:
            box["codes"] = qe.scan_image(source, thorough=thorough)
        except Exception:                                         # noqa: BLE001 - a picture without a reader just has no codes
            box["codes"] = []

    def poll():
        if "codes" not in box:
            try:
                widget.after(60, poll)
            except tk.TclError:
                pass
            return
        try:
            if widget.winfo_exists():
                done(box["codes"])
        except tk.TclError:
            pass

    threading.Thread(target=work, daemon=True).start()
    widget.after(60, poll)


def label(n):
    return f"{n} code{'s' if n != 1 else ''} found"


def summary(r):
    """The text shown for one code."""
    wifi = qe.parse_wifi(r["text"]) if r["kind"] == "wifi" else None
    if wifi:
        return (f"Network: {wifi['ssid']}\nSecurity: {wifi['security']}\n"
                f"Password: {wifi['password'] or '(none)'}")
    return r["text"]


def show(parent, codes):
    """A small window listing every code with its contents, Copy and (for web links) Open."""
    win = tk.Toplevel(parent)
    win.title("Codes in this picture")
    win.transient(parent.winfo_toplevel())
    win.geometry("460x360")
    win.minsize(320, 220)
    body = tk.Frame(win)
    body.pack(fill="both", expand=True, padx=10, pady=10)
    tk.Label(body, text=label(len(codes)), anchor="w", font=("Segoe UI", 10, "bold")).pack(fill="x")
    canvas = tk.Canvas(body, highlightthickness=0)
    bar = tk.Scrollbar(body, command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    inner = tk.Frame(canvas)
    canvas.create_window((0, 0), window=inner, anchor="nw", tags="inner")
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure("inner", width=e.width))
    inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

    def copy(text):
        win.clipboard_clear()
        win.clipboard_append(text)

    def open_link(text):
        if messagebox.askyesno("Open link", f"Open this link in your browser?\n\n{text}\n\nOnly open links from codes you trust.",
                               parent=win):
            webbrowser.open(text.strip())

    for r in codes:
        card = tk.LabelFrame(inner, text=f"{r['format']}  -  {qe.describe(r)}", padx=6, pady=4)
        card.pack(fill="x", pady=4)
        txt = tk.Text(card, height=min(6, summary(r).count("\n") + 2), wrap="word", relief="flat")
        txt.insert("1.0", summary(r))
        txt.configure(state="disabled")
        txt.pack(fill="x")
        row = tk.Frame(card)
        row.pack(fill="x", pady=(4, 0))
        tk.Button(row, text="Copy", command=lambda t=r["text"]: copy(t)).pack(side="left")
        if r["kind"] == "link" and qe.safe_link(r["text"]):
            tk.Button(row, text="Open link", command=lambda t=r["text"]: open_link(t)).pack(side="left", padx=6)
        wifi = qe.parse_wifi(r["text"]) if r["kind"] == "wifi" else None
        if wifi and wifi["password"]:
            tk.Button(row, text="Copy password", command=lambda t=wifi["password"]: copy(t)).pack(side="left", padx=6)
    tk.Button(win, text="Close", command=win.destroy).pack(pady=(0, 10))
    win.bind("<Escape>", lambda e: win.destroy())
    return win
