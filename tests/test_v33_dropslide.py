"""v33: dropping a tile in the Android view slides it from where the pointer let go (it no longer snaps back first)."""
import os, sys, tempfile, time, types
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app import launcher, killswitch as ks, menulayout as ml, menupanels
from toolbox_app.core import save_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.8)
g = app.grid_widget; c = g.canvas
check("Android view is on", app.android_active() and g.android)
tools = app.visible_tools(); ka = launcher.entry_id(tools[0])
i = g._index_of[ka]
x1, y1, x2, y2 = g._rects[i]
sx, sy = int((x1 + x2) / 2), int((y1 + y2) / 2)
x0, y0, cw, ch, cols, nrows = g._geom
# drag the first tile to an empty cell two rows below the last row, and let go
tx = int(x0 + 3 * cw + cw / 2); ty = int(y0 + (nrows + 1) * ch + ch / 2)
g._drag_start(types.SimpleNamespace(x=sx, y=sy - int(c.canvasy(0)), state=0x1, x_root=0, y_root=0))
for k in range(1, 11):
    g._drag_motion(types.SimpleNamespace(x=sx + (tx - sx) * k // 10, y=sy + (ty - sy) * k // 10 - int(c.canvasy(0)), state=0x101, x_root=0, y_root=0)); root.update()
tag = f"tile{i}"
held = c.bbox(tag)
check("the held tile is at the pointer", abs((held[0] + held[2]) / 2 - tx) < cw and abs((held[1] + held[3]) / 2 - ty) < ch * 1.2, held)
check("its drawn place is remembered", g._disp[ka][0] != g._pos[ka][0] or g._disp[ka][1] != g._pos[ka][1])
# let go over the empty cell and look at the very next frames
g._a_release(types.SimpleNamespace(x=tx, y=ty - int(c.canvasy(0)), state=0x101, x_root=0, y_root=0))
root.update()
new_i = g._index_of[ka]
bb = c.bbox(f"tile{new_i}")
check("it was moved to a cell", ml and app.custom["place"].get(ka) is not None)
# the first frames: still near the pointer, nowhere near the old place
d_old = abs(bb[1] - g._rects[i][1]) if False else None
old_c = ((x1 + x2) / 2, (y1 + y2) / 2)
now_c = ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2)
dist_drop = ((now_c[0] - tx) ** 2 + (now_c[1] - ty) ** 2) ** .5
dist_old = ((now_c[0] - old_c[0]) ** 2 + (now_c[1] - old_c[1]) ** 2) ** .5
check("right after the drop it is still where the pointer let go (no jump back)", dist_drop < dist_old and dist_drop < max(cw, ch) * 1.6, (dist_drop, dist_old))
# midway it only gets closer to its final place, never farther
final = g._rects[g._index_of[ka]]
fc = ((final[0] + final[2]) / 2, (final[1] + final[3]) / 2)
prev = None; mono = True
end = time.time() + 1.0
while time.time() < end:
    root.update(); time.sleep(.01)
    b = c.bbox(f"tile{g._index_of[ka]}"); cc = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    d = ((cc[0] - fc[0]) ** 2 + (cc[1] - fc[1]) ** 2) ** .5
    if prev is not None and d > prev + 2: mono = False
    prev = d
check("it slides straight to its place", mono)
check("it ends exactly in its place", prev is not None and prev < 3, prev)
# a drop where nothing fits slides back from the pointer
i2 = g._index_of[ka]; r = g._rects[i2]
g._a_start = g._a_start
g._drag_start(types.SimpleNamespace(x=int((r[0] + r[2]) / 2), y=int((r[1] + r[3]) / 2) - int(c.canvasy(0)), state=0x1, x_root=0, y_root=0))
for k in range(1, 6):
    g._drag_motion(types.SimpleNamespace(x=int((r[0] + r[2]) / 2) - 40 * k, y=int((r[1] + r[3]) / 2) - int(c.canvasy(0)) - 30 * k, state=0x101, x_root=0, y_root=0)); root.update()
check("a drag is in progress", g._adrag is not None and g._adrag["moved"])
g._adrag["target"] = None
g._a_release(types.SimpleNamespace(x=0, y=0, state=0x101, x_root=0, y_root=0)); root.update()
b = c.bbox(f"tile{g._index_of[ka]}")
cc = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2); home_c = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
check("a drop with no fitting place slides back from where it was let go", ((cc[0] - home_c[0]) ** 2 + (cc[1] - home_c[1]) ** 2) ** .5 > 20)
pump(1.0)
b = c.bbox(f"tile{g._index_of[ka]}")
check("... and ends at its own place", abs((b[0] + b[2]) / 2 - home_c[0]) < 3 and abs((b[1] + b[3]) / 2 - home_c[1]) < 3)
print("ALL OK" if not fails else "FAILED %d" % len(fails))
sys.exit(1 if fails else 0)
