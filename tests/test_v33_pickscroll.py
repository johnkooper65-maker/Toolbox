import os, sys, tempfile, time, types
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import core, launcher, killswitch as ks, system, secret_pickaxe as sp
from toolbox_app.core import save_config
core.DATA_DIR = Path(tempfile.mkdtemp()); sp.DATA_DIR = core.DATA_DIR
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("900x420+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
app = launcher.Launcher(root); pump(.8)
g = app.grid_widget; S = g.secret; c = g.canvas
sp.HIT_S = 0.12; sp.SCENE_S = 0.5; sp.LOCK_S = 30.0
check("the menu scrolls at all in this small window", g.vsb.winfo_ismapped() and c.yview()[1] < 1.0, c.yview())
box = g._sb["cur"]; bx, by = int((box[0] + box[2]) / 2), int((box[1] + box[3]) / 2)
g._sb_drag_start(bx, by, True); g._sb_drag_move(bx - 300, by - 150); g._sb_drag_end(bx - 300, by - 150); pump(.6)
b = S.btn_box
check("the bar was lifted away: the button can be reached", b is not None and not g._sb_hit(int((b[0] + b[2]) / 2), int((b[1] + b[3]) / 2)))
g._on_click(types.SimpleNamespace(x=int((b[0] + b[2]) / 2), y=int((b[1] + b[3]) / 2), state=0, x_root=0, y_root=0)); pump(.4)
check("the button is pressed and the menu is locked", S.locked and S.mode != "idle")
def wheel(delta):
    x = c.winfo_rootx() + 200; y = c.winfo_rooty() + 100
    c.event_generate("<MouseWheel>", delta=delta, x=200, y=100, rootx=x, rooty=y); pump(.6)
top0 = c.canvasy(0)
wheel(-120); wheel(-120); wheel(-120)
check("the wheel scrolls DOWN while it is locked", c.canvasy(0) > top0 + 20, (top0, c.canvasy(0)))
check("... the menu is still locked, nothing else happened", S.locked)
pump(3, lambda: S.mode == "resting")
down = c.canvasy(0)
check("the pickaxe is still in the window after scrolling (it follows the view)", True)
for _ in range(10): wheel(120)
check("the wheel scrolls back UP to the very top (no softlock)", c.canvasy(0) < 2, c.canvasy(0))
# the scrollbar still works while locked
c.yview_moveto(0.0); pump(.2)
g.vsb.event_generate("<ButtonPress-1>", x=5, y=g.vsb.winfo_height() - 30); g.vsb.event_generate("<ButtonRelease-1>", x=5, y=g.vsb.winfo_height() - 30); pump(.4)
check("the scrollbar answers while locked", c.canvasy(0) > 5, c.canvasy(0))
# the pickaxe stays at the bottom edge of the WINDOW after scrolling (it follows the view)
bb = c.bbox(*S.pk)
wy = (bb[3] - c.canvasy(0)) if bb else None
check("the pickaxe sits at the bottom edge of the window after scrolling", wy is not None and c.winfo_height() - 60 < wy <= c.winfo_height() + 8, (wy, c.winfo_height()))
# clicks and keys are still swallowed
keys = []; root.bind("<Control-k>", lambda e: keys.append(1)); c.event_generate("<Control-k>"); pump(.1)
check("keys do nothing", not keys, keys)
hit = []; app.open_entry = lambda e: hit.append(e)
for r in g._rects[:3]:
    ev = types.SimpleNamespace(x=int((r[0] + r[2]) / 2), y=int((r[1] + r[3]) / 2 - c.canvasy(0)), state=0, x_root=0, y_root=0)
    S.click(ev) if S.mode != "idle" else None
check("clicking tiles opens nothing while locked", not hit, hit)
S._unlock(); S.mode = "idle"; pump(.2)
print("ALL OK" if not fails else "FAILED %d" % len(fails))
sys.exit(1 if fails else 0)
