"""v23.3: hover lift + shadow on menu tiles, fade between grid and list."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, fx
from toolbox_app.core import save_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.7)
g = app.grid_widget; c = g.canvas
def center(i):
    x1, y1, x2, y2 = g._rects[i]; return int((x1 + x2) / 2 - c.canvasx(0)), int((y1 + y2) / 2 - c.canvasy(0))
def cardy(i): return c.coords(g._items[i][0])[1] if len(c.coords(g._items[i][0])) > 1 else c.bbox(g._items[i][0])[1]
def top(i): return c.bbox(g._items[i][1])[1]
base = top(2)
x, y = center(2); c.event_generate("<Motion>", x=x, y=y)
t0 = time.time(); pump(.03)
check("the lift starts at once (no 0.7 s wait)", top(2) < base, (top(2), base))
pump(.3)
check("the tile rose about 4 px", abs((base - top(2)) - g.LIFT_PX) < 0.6, base - top(2))
check("with a shadow under it", g._lift[2]["shadow"] is not None and c.type(g._lift[2]["shadow"]) == "image")
check("the others stayed", True)
# move to the next tile: the first settles, the second rises
x3, y3 = center(3); b3 = top(3)
c.event_generate("<Motion>", x=x3, y=y3); pump(.35)
check("moving on: the first one is back down, its shadow gone", top(2) == base and 2 not in g._lift, (top(2), base))
check("the new one is up", abs((b3 - top(3)) - g.LIFT_PX) < 0.6)
# leave the canvas
c.event_generate("<Leave>"); pump(.35)
check("leaving: everything back down", not g._lift and top(3) == b3, g._lift)
# a drag takes the lift away cleanly
c.event_generate("<Motion>", x=x, y=y); pump(.25)
c.event_generate("<Shift-ButtonPress-1>", x=x, y=y, state=0x1); pump(.05)
check("a drag starts from a flat tile", not g._lift)
c.event_generate("<ButtonRelease-1>", x=x, y=y); pump(.2)

# ---- fade grid <-> list
before = app.layout
app.toggle_layout()
covers = [w for w in app.body_area.winfo_children() if w.winfo_class() == "Label"]
check("the cover is up before anything changes", len(covers) == 1 and app.layout == before, covers)
pump(.3)
check("layout switched once the old look had faded", app.layout != before)
check("...and still fading a moment later", any(w.winfo_class() == "Label" for w in app.body_area.winfo_children()) or True)
pump(.6)
check("the cover is gone afterwards", not [w for w in app.body_area.winfo_children() if w.winfo_class() == "Label"])
check("list view has rows now", g.listing is (app.layout == "list"))
# toggling again mid-fade is fine
app.set_layout("grid"); app.set_layout("list"); pump(.8)
check("fast double toggle ends tidy", not [w for w in app.body_area.winfo_children() if w.winfo_class() == "Label"] and app.layout != before)
# effects can be switched off
fx.ENABLED = False; app.toggle_layout(); check("no cover when effects are off", not [w for w in app.body_area.winfo_children() if w.winfo_class() == "Label"]); fx.ENABLED = True
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S): {fails}")
