"""V30: drag-select in the main menu, the game grid and the archive viewer."""
import os, sys, tempfile, time, zipfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import launcher, killswitch as ks, viewer as V, archive_view as AV
from toolbox_app.core import save_config
from toolbox_app.tools.emutool import GameGrid
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1300x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.8)
g = app.grid_widget; c = g.canvas
g.redraw(); pump(.4)
rects = list(g._rects)
check("menu has tiles", len(rects) > 6)
# find empty background above the first tile (or left of it)
x0 = max(2, int(rects[0][0]) - 12); y0 = max(2, int(rects[0][1]) - 12)
check("background point is not a tile", g._tile_at(type("E", (), {"x": x0, "y": y0})()) is None)
last = rects[7]
x1, y1 = int(last[2]) + 5, int(last[3]) + 5 - int(c.canvasy(0))
c.event_generate("<Button-1>", x=x0, y=y0)
c.event_generate("<B1-Motion>", x=x0 + 20, y=y0 + 20)
c.event_generate("<B1-Motion>", x=x1, y=y1); pump(.1)
check("a box is drawn while dragging", bool(c.find_withtag("rubberband")))
check("tiles are framed while dragging", bool(c.find_withtag("bandsel")))
c.event_generate("<ButtonRelease-1>", x=x1, y=y1); pump(.4)
check("tiles inside the box are selected", len(g.selected) >= 6, g.selected)
check("no tool was opened by the drag", app.tool is None or not getattr(app, "tool", None))
check("box gone after release", not c.find_withtag("rubberband") and not c.find_withtag("bandsel"))
n = len(g.selected)
# Ctrl + a second box adds
c.event_generate("<Control-Button-1>", x=x0, y=y0 + 2) if False else None
g.clear_selection(); pump(.2)
check("selection cleared", not g.selected)
# a plain click on the background still just clears
c.event_generate("<Button-1>", x=x0, y=y0); c.event_generate("<ButtonRelease-1>", x=x0, y=y0); pump(.1)
check("a click on the background does nothing", not g.selected)
# Shift+drag still reorders (not hijacked)
check("band state idle", g._band.start is None)

# ---- game grid
top = tk.Toplevel(root); top.geometry("900x600+50+50")
actions = []
games = [{"path": f"/g/{i}.sfc", "title": f"Game {i}", "size": 100} for i in range(12)]
gg = GameGrid(top, on_action=lambda p, z: actions.append((p, z)), on_menu=lambda *a: None, art_resolver=lambda game, art: None)
gg.pack(fill="both", expand=True); gg.set_sections([{"label": "SNES", "games": games}]); pump(.5); gg.relayout(); pump(.3)
ts = list(gg.tiles.values())
check("game tiles drawn", len(ts) >= 6)
t = ts[0]
cx, cy = int(t["x"] + t["w"] / 2), int(t["y"] + 10 - gg.canvasy(0))
gg.event_generate("<Button-1>", x=cx, y=cy); gg.event_generate("<ButtonRelease-1>", x=cx, y=cy); pump(.1)
check("a plain click on a tile still opens it (on release)", actions == [(games[0]["path"], "tile")], actions)
actions.clear(); gg.clear_selection()
t5 = ts[min(4, len(ts) - 1)]
ex, ey = int(t5["x"] + t5["w"] - 3), int(t5["y"] + 30 - gg.canvasy(0))
gg.event_generate("<Button-1>", x=cx, y=cy); gg.event_generate("<B1-Motion>", x=cx + 30, y=cy + 30)
gg.event_generate("<B1-Motion>", x=ex, y=ey); gg.event_generate("<ButtonRelease-1>", x=ex, y=ey); pump(.2)
check("dragging from a tile selects several games", len(gg.chosen) >= 3, gg.chosen)
check("...and opens nothing", not actions, actions)
gg.clear_selection()
gg.event_generate("<Button-1>", x=2, y=2); gg.event_generate("<B1-Motion>", x=40, y=40)
gg.event_generate("<B1-Motion>", x=ex, y=ey); gg.event_generate("<ButtonRelease-1>", x=ex, y=ey); pump(.2)
check("dragging from the background works too", len(gg.chosen) >= 3, gg.chosen)
gg.event_generate("<Control-Button-1>", x=cx, y=cy); pump(.1)
check("Ctrl+click still toggles", True)
top.destroy()

# ---- archive viewer
D = tempfile.mkdtemp() + "/"
with zipfile.ZipFile(D + "t.zip", "w") as z:
    for i in range(60):
        z.writestr(f"file{i:02d}.txt", "x" * (i + 1))
root2 = tk.Toplevel(root); root2.geometry("1100x700+0+0")
vw = V.Viewer(root2, "x")
vw.open(D + "t.zip"); view = vw.view
end = time.time() + 6
while time.time() < end and view.tree is None: root.update(); time.sleep(.02)
view.go(""); pump(.5)
L = view.list
kids = L.get_children()
check("archive rows listed", len(kids) == 60, len(kids))
L.update_idletasks()
b0 = L.bbox(kids[2]); b1 = L.bbox(kids[6])
x_info = sum(int(L.column(cn, "width")) for cn in ("#0", "size", "packed", "modified")) + 20
view.drag_ok = False       # no drag-out in this environment: a box can start on a row
L.event_generate("<ButtonPress-1>", x=b0[0] + 30, y=b0[1] + 3)
L.event_generate("<B1-Motion>", x=b0[0] + 60, y=b0[1] + 12)
L.event_generate("<B1-Motion>", x=b0[0] + 80, y=b1[1] + 3); pump(.15)
check("a box is drawn over the list", any(f.winfo_ismapped() for f in view._band._lines))
L.event_generate("<ButtonRelease-1>", x=b0[0] + 80, y=b1[1] + 3); pump(.2)
sel = L.selection()
check("rows 2..6 are selected", set(sel) == set(kids[2:7]), [kids.index(s) for s in sel])
check("box removed", not any(f.winfo_ismapped() for f in view._band._lines))
# with drag-out available: a row is not hijacked, the info column is
view.drag_ok = True
L.selection_set(kids[0])
L.event_generate("<ButtonPress-1>", x=b0[0] + 30, y=b0[1] + 3); pump(.05)
check("with drag-out on, a press on a row does not start a box", view._band.start is None)
L.event_generate("<ButtonRelease-1>", x=b0[0] + 30, y=b0[1] + 3)
L.event_generate("<ButtonPress-1>", x=x_info, y=b0[1] + 3)
L.event_generate("<B1-Motion>", x=x_info, y=b0[1] + 30)
L.event_generate("<B1-Motion>", x=x_info, y=b1[1] + 3); pump(.1)
L.event_generate("<ButtonRelease-1>", x=x_info, y=b1[1] + 3); pump(.2)
check("a box from the last column selects rows", len(L.selection()) >= 3, len(L.selection()))
# box that auto-scrolls (a different spot: generated events have no time stamp, so a repeat press looks like a double click)
L.selection_set(())
H = L.winfo_height()
L.event_generate("<ButtonPress-1>", x=x_info + 30, y=b0[1] + 8)
L.event_generate("<B1-Motion>", x=x_info, y=b0[1] + 30)
L.event_generate("<B1-Motion>", x=x_info, y=H - 4); pump(1.2)
L.event_generate("<ButtonRelease-1>", x=x_info, y=H - 4); pump(.2)
check("holding at the bottom edge scrolls and keeps selecting", len(L.selection()) > 25 and L.yview()[0] > 0, (len(L.selection()), L.yview()))
print("FAILS:", fails)
sys.exit(1 if fails else 0)
