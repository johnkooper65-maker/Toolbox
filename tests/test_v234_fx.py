"""v23.4/23.5: the page is never seen changing - the veil goes up first, the change happens under it."""
import os, sys, time
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import ttk
from PIL import Image
from toolbox_app import fx
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {extra}"))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("700x500+0+0")
nb = ttk.Notebook(root); nb.pack(fill="both", expand=True)
pages = []
for color in ("#aa2222", "#2222aa"):
    f = tk.Frame(nb, bg=color); nb.add(f, text=color); pages.append(f)
body = tk.Frame(root, bg="#223322", width=400, height=200); body.pack()
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.005)
pump(.4)

def veils(widget=root):
    return [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]

# ---------------- fade, label veil (no transparent windows here)
fx.OVERLAY = False
log = []
def change():
    log.append(("change", [type(w).__name__ for w in body.winfo_children()]))
fx.fade_change(body, change, bg="#223322")
check("label fade: veil up, nothing changed yet", len(body.winfo_children()) == 1 and not log)
pump(.1)
pump(.5)
check("label fade: change ran once, with the veil still up", len(log) == 1 and log[0][1] == ["Label"], log)
check("label fade: veil gone after", not body.winfo_children())
# cut short: change still happens, once
log.clear()
fx.fade_change(body, change, bg="#223322"); pump(.02)
fx.fade_change(body, change, bg="#223322"); pump(.7)
check("a second fade cuts the first short but its change still runs", len(log) == 2, log)
check("and it ends tidy", not body.winfo_children() and getattr(body, "_fx", None) is None)

# ---------------- fade, window veil
fx.OVERLAY = True
seen = {}
def change2():
    ts = veils()
    seen["veils"] = len(ts)
    seen["alpha"] = float(ts[0].attributes("-alpha")) if ts else None
    seen["geom"] = ts[0].winfo_geometry() if ts else None
fx.fade_change(body, change2, bg="#223322")
check("window fade: veil exists at once, change not run yet", len(veils()) == 1 and not seen)
pump(.1)
a_mid = float(veils()[0].attributes("-alpha")) if veils() else None
pump(.6)
check("window fade: the change ran while the veil was fully opaque", seen.get("veils") == 1 and seen.get("alpha", 0) >= 0.99, seen)
check("window fade: veil lies exactly on the widget", seen.get("geom", "").startswith(f"{body.winfo_width()}x{body.winfo_height()}"), (seen, body.winfo_width(), body.winfo_height()))
check("window fade: veil gone, effect cleared", not veils() and getattr(body, "_fx", None) is None)
# cancel mid-way keeps the change
seen.clear(); fx.fade_change(body, change2, bg="#223322"); pump(.03); fx.cancel(body)
check("cancelling still runs the change and removes the veil", seen and not veils())
# effects off
seen.clear(); fx.ENABLED = False; fx.fade_change(body, change2); fx.ENABLED = True
check("effects off: changes at once, no veil", seen and not veils())

# ---------------- no slide between tabs any more (v23.5)
check("fx has no slide code left", not hasattr(fx, "slide_start") and not hasattr(fx, "slide_run"))
from toolbox_app.core import BaseTool
check("tabs no longer take a picture or put up a veil", not hasattr(BaseTool, "_remember_tab_look") and not hasattr(BaseTool, "_start_tab_slide"))
nb.select(pages[0]); pump(.1)
x = next(x for x in range(2, nb.winfo_width(), 6) if nb.identify(x, 8) == "label" and nb.index(f"@{x},8") == 1)
nb.event_generate("<ButtonPress-1>", x=x, y=8); nb.event_generate("<ButtonRelease-1>", x=x, y=8); pump(.05)
check("switching tabs is immediate: no veil of any kind", nb.select() == str(pages[1]) and not veils() and not [w for w in nb.winfo_children() if isinstance(w, tk.Label)])
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S): {fails}")
