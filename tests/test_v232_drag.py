"""v23.2: live (Android-style) Shift+drag: the held tile leaves the flow, the others glide, a gap opens where it
would land, and the held icon wiggles."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, menu
from toolbox_app.core import save_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
from toolbox_app import system as _sc; _sc.set_setting("classic_view", True); app.classic_changed(); root.update()
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.6)
g = app.grid_widget; c = g.canvas

def tile_center(i):
    x1, y1, x2, y2 = g._rects[i]
    return int((x1 + x2) / 2 - c.canvasx(0)), int((y1 + y2) / 2 - c.canvasy(0))
def names(): return [launcher.entry_id(e) for e in g.tools]
def pos_of(i):
    card = g._items[i][0]
    x, y = c.coords(card)[:2]
    return round(x), round(y)
def home_of(k): return tuple(map(round, g._rects[k][:2]))
def settle(t=.6): pump(t)

n = len(g.tools); rects = list(g._rects); before = names()
check("enough tools to test", n > 12, n)

# --- pick up tile 2 and move only a little (still over its own place)
sx, sy = tile_center(2)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1)
c.event_generate("<B1-Motion>", x=sx + 12, y=sy + 8, state=0x101); settle()
check("held", g._drag is not None and g._drag["moved"] and g._drag["slot"] is None)
check("the others closed up around the empty place: tile 3 is now where tile 2 was", pos_of(3) == home_of(2), (pos_of(3), rects[2]))
check("...and tile 4 where 3 was", pos_of(4) == home_of(3))
check("tiles before it didn't move", pos_of(1) == home_of(1) and pos_of(0) == home_of(0))
check("the last tile slid back one place", pos_of(n - 1) == home_of(n - 2), (pos_of(n - 1), rects[n - 2]))

# --- move over tile 6: a gap opens there
ex, ey = tile_center(6)
for k in range(1, 9):
    c.event_generate("<B1-Motion>", x=sx + 12 + (ex - sx - 12) * k // 8, y=sy + 8 + (ey - sy - 8) * k // 8, state=0x101); pump(.02)
settle()
check("slot 6", g._drag["slot"] == 6, g._drag["slot"])
check("tile 6 is one place earlier (the gap is at 6)", pos_of(6) == home_of(5), (pos_of(6), rects[5]))
check("tile 7 stays after the gap", pos_of(7) == home_of(7))
check("nobody sits in the gap", all(pos_of(k) != home_of(6) for k in range(n) if k != 2))
hx, hy = c.coords(g._items[2][0])[:2]
check("the held tile follows the pointer, not a slot", abs((hx + (rects[2][2] - rects[2][0]) / 2) - c.canvasx(g._drag["wx"])) < 3, (hx, g._drag["wx"]))

# --- move back over its own place: everything as it was
for k in range(1, 9):
    c.event_generate("<B1-Motion>", x=ex + (sx - ex) * k // 8, y=ey + (sy - ey) * k // 8, state=0x101); pump(.02)
settle()
bad = [k for k in range(n) if k != 2 and pos_of(k) != home_of(k)]
check("back over the old place: the layout is the original again", not bad, bad)
check("slot 2 now", g._drag["slot"] == 2)

# --- drop on 6
for k in range(1, 9):
    c.event_generate("<B1-Motion>", x=sx + (ex - sx) * k // 8, y=sy + (ey - sy) * k // 8, state=0x101); pump(.02)
settle(.4)
c.event_generate("<ButtonRelease-1>", x=ex, y=ey); pump(.15)
now = names()
check("order changed: old tile 2 is at 6", now[6] == before[2] and now[2:6] == before[3:7] and now[7:] == before[7:], now[:9])
check("no marker bar at any time", not c.find_withtag("dropbar"))
settle()
check("everything lands exactly on its place", all(pos_of(k) == home_of(k) for k in range(n)))
check("drag state cleared", g._drag is None and g._drag_job is None)

# --- the wiggle
before = names()
sx, sy = tile_center(1)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1)
c.event_generate("<B1-Motion>", x=sx + 30, y=sy + 30, state=0x101); pump(.05)
icon = g._items[1][1]
imgs = set()
for _ in range(30):
    pump(.02); imgs.add(c.itemcget(icon, "image"))
check("the held icon wiggles (its picture keeps changing)", len(imgs) >= 6, len(imgs))
other = g._items[4][1]
i1 = c.itemcget(other, "image"); pump(.1)
check("other icons stay still", c.itemcget(other, "image") == i1)
fr = g._drag["frames"]
check("a full swing to both sides", isinstance(fr, list) and len(fr) == g.WIGGLE_FRAMES)
root.event_generate("<Escape>"); pump(.9)
check("escape: order unchanged and all tiles home", names() == before and all(pos_of(k) == home_of(k) for k in range(len(g.tools))))
c.event_generate("<ButtonRelease-1>", x=sx, y=sy); pump(.1)

# --- favorites: the group is respected, other groups never move
app.toggle_favorite(g.tools[0]); app.toggle_favorite(g.tools[1]); pump(.6)
g = app.grid_widget; c = g.canvas; rects = list(g._rects); before = names(); n = len(g.tools)
check("two favorites on top", app.is_favorite(g.tools[0]) and app.is_favorite(g.tools[1]) and not app.is_favorite(g.tools[2]))
sx, sy = tile_center(8); fx, fy = tile_center(0)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1)
for k in range(1, 9):
    c.event_generate("<B1-Motion>", x=sx + (fx - sx) * k // 8, y=sy + (fy - sy) * k // 8, state=0x101); pump(.02)
settle()
slot = g._drag["slot"]
check("held over the favorites: the gap stays inside the normal group", slot is not None and slot >= 2, slot)
check("favorites didn't move", pos_of(0) == home_of(0) and pos_of(1) == home_of(1))
c.event_generate("<ButtonRelease-1>", x=fx, y=fy); pump(.9)
check("dropped inside the normal group, favorites untouched", names()[slot] == before[8] and names()[:2] == before[:2], (slot, names()[:4]))

# --- list layout
app.toggle_layout(); pump(.6)
g = app.grid_widget; c = g.canvas; rects = list(g._rects); before = names(); n = len(g.tools)
sx, sy = tile_center(3); ex, ey = tile_center(6)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1)
for k in range(1, 9):
    c.event_generate("<B1-Motion>", x=sx, y=sy + (ey - sy) * k // 8, state=0x101); pump(.02)
settle()
check("list: gap at 6, the rows between shifted up", g._drag["slot"] == 6 and pos_of(6) == home_of(5) and pos_of(7) == home_of(7), (g._drag["slot"], pos_of(6), pos_of(7)))
c.event_generate("<ButtonRelease-1>", x=sx, y=ey); pump(.9)
check("list drop", names()[6] == before[3])
app.set_layout("grid"); pump(.6)

# --- scrolling while held (small window so there is a scrollbar)
root.geometry("700x420+0+0"); pump(.9)
g = app.grid_widget; c = g.canvas
check("window is small enough to scroll", g.vsb.winfo_ismapped())
sx, sy = tile_center(0)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1)
c.event_generate("<B1-Motion>", x=sx + 10, y=sy + 10, state=0x101); pump(.05)
c.event_generate("<B1-Motion>", x=sx + 10, y=c.winfo_height() - 5, state=0x101); pump(.8)
check("held at the bottom edge: the menu scrolls along", c.canvasy(0) > 0, c.canvasy(0))
root.event_generate("<Escape>"); pump(.9)
c.event_generate("<ButtonRelease-1>", x=sx, y=sy); pump(.1)
check("escape ends it", g._drag is None)

# --- a redraw while holding (the window is resized) drops the drag without breaking anything
root.geometry("1200x900+0+0"); pump(.8)
g = app.grid_widget; c = g.canvas
sx, sy = tile_center(2)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1)
c.event_generate("<B1-Motion>", x=sx + 30, y=sy + 30, state=0x101); pump(.1)
root.geometry("1000x800+0+0"); pump(.9)
check("resize while holding: drag dropped, no crash", g._drag is None)
c.event_generate("<ButtonRelease-1>", x=sx, y=sy); pump(.1)
check("menu still fine afterwards", len(g.tools) > 0 and all(pos_of(k) == home_of(k) for k in range(len(g.tools))))
root.destroy()
print("FAILS:", fails); sys.exit(1 if fails else 0)
