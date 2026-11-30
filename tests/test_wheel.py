import os, sys, tempfile, time, types
os.environ["HOME"] = tempfile.mkdtemp(); sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
root = tk.Tk(); H = {}
_o = tk.Misc.bind_all
def _ba(self, seq, func=None, add=None):
    if getattr(func, "__name__", "") == "handler": H["h"] = func
    return _o(self, seq, func, add)
tk.Misc.bind_all = _ba
from toolbox_app.launcher import Launcher
from toolbox_app.registry import TOOLS
app = Launcher(root); root.geometry("760x420")
def pump(s=.4):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
app.open_entry([t for t in TOOLS if t["name"] == "Temp Mail"][0]); pump(.6)
sf = app.tool.scroller
def ev(w, delta): return types.SimpleNamespace(x_root=w.winfo_rootx() + 4, y_root=w.winfo_rooty() + 4, delta=delta, num=0)
# over a plain label/frame -> page scrolls down, then up
lab = app.tool.addr_entry.master  # a Frame
pt = sf.canvas
H["h"](ev(pt, -120)); pump(.1); y = sf.canvas.yview()[0]; print("after wheel down over frame:", round(y, 3)); assert y > 0
H["h"](ev(pt, 120)); pump(.1); assert sf.canvas.yview()[0] < y
# over the message Text widget -> outer page must NOT scroll (the Text handles its own wheel)
sf.canvas.yview_moveto(0.3); pump(.1); before = sf.canvas.yview()[0]
txt = app.tool.text
txt.update(); txt.winfo_rooty()
# make sure the text widget is on screen for winfo_containing
sf.canvas.yview_moveto(1.0); pump(.2); before = sf.canvas.yview()[0]
H["h"](ev(txt, -120)); pump(.1); print("over Text unchanged:", sf.canvas.yview()[0] == before); assert sf.canvas.yview()[0] == before
# main menu grid still handled
app.tool.go_back(); pump(.4)
print("wheel OK")
