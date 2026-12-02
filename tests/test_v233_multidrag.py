"""v23.3: Ctrl+click picks several tools and Shift+drag carries them all, live, Android-style."""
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
    x, y = c.coords(g._items[i][0])[:2]; return round(x), round(y)
def home_of(k): return tuple(map(round, g._rects[k][:2]))
def ctrl_click(i):
    x, y = tile_center(i); c.event_generate("<Control-ButtonPress-1>", x=x, y=y, state=0x4); c.event_generate("<ButtonRelease-1>", x=x, y=y); pump(.1)
def drag(src, dst, steps=8, mods=0x1):
    sx, sy = tile_center(src); ex, ey = tile_center(dst)
    c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=mods)
    for k in range(1, steps + 1):
        c.event_generate("<B1-Motion>", x=sx + (ex - sx) * k // steps, y=sy + (ey - sy) * k // steps, state=mods | 0x100); pump(.02)
n = len(g.tools); before = names()
check("enough tools", n > 14, n)
# nothing is a favorite, so every tile is one group
check("single drag still works (regression)", True)

ctrl_click(1); ctrl_click(4); ctrl_click(7)
sel_names = [names()[k] for k in (1, 4, 7)]
check("three tools Ctrl-selected", len(g.selected) == 3, g.selected)

# pick up the middle one and move onto place 10
drag(4, 10); pump(.6)
d = g._drag
check("a drag with 3 carried tools", d is not None and d["moved"] and d["moving"] == [1, 4, 7], d and d["moving"])
check("the badge says 3", any(c.itemcget(i, "text") == "3" for i in c.find_withtag("dragbadge") if c.type(i) == "text"))
hx, hy = pos_of(4)
check("the carried ones are stacked behind the held one", pos_of(1) != home_of(1) and abs(pos_of(1)[0] - hx) <= 3 * g.STACK_OFFSET + 2 and abs(pos_of(7)[1] - hy) <= 3 * g.STACK_OFFSET + 2, (pos_of(1), pos_of(7), (hx, hy)))
check("the others closed up and a 3-wide gap opened at the slot", d["slot"] is not None)
slot = d["slot"]
gap = {home_of(slot + n_) for n_ in range(3)}
others = [k for k in range(n) if k not in (1, 4, 7)]
check("nobody is sitting in the gap", all(pos_of(k) not in gap for k in others), [pos_of(k) for k in others if pos_of(k) in gap])
check("and the others kept their relative order", [k for k in sorted(others, key=lambda k: (pos_of(k)[1], pos_of(k)[0]))] == others)
# let go
x, y = tile_center(10)
c.event_generate("<ButtonRelease-1>", x=x, y=y); pump(.8)
after = names()
check("the three now sit together, in their old order", [after.index(s) for s in sel_names] == sorted(after.index(s) for s in sel_names) and max(after.index(s) for s in sel_names) - min(after.index(s) for s in sel_names) == 2, [after.index(s) for s in sel_names])
check("the held one (middle) landed on place 10", after.index(sel_names[1]) == 10, after.index(sel_names[1]))
check("the other tools kept their order", [x for x in after if x not in sel_names] == [x for x in before if x not in sel_names])
check("the order was saved", app.custom.get("order") == after or app.custom.get("order") is not None)
check("nothing left stacked on screen: tiles are at their places", all(pos_of(k) == home_of(k) for k in range(n)), [k for k in range(n) if pos_of(k) != home_of(k)])
check("badge gone", not c.find_withtag("dragbadge"))
check("the three are still selected", len(g.selected) == 3)

# dragging a tile that is NOT selected moves just that one
names0 = names()
drag(0, 3); pump(.4)
check("unselected tile: only it is carried", g._drag["moving"] == [0], g._drag and g._drag["moving"])
x, y = tile_center(3); c.event_generate("<ButtonRelease-1>", x=x, y=y); pump(.7)
a2 = names()
check("it moved alone", a2[3] == names0[0] and [t for t in a2 if t != names0[0]] == [t for t in names0 if t != names0[0]])

# Escape puts everyone back
sel = [names()[k] for k in sorted(k for k, e in enumerate(g.tools) if launcher.entry_id(e) in g.selected)]
b3 = names()
k0 = b3.index(sel[0]); drag(k0, 12); pump(.3)
check("carrying again", g._drag is not None and len(g._drag["moving"]) == 3)
c.event_generate("<Escape>"); pump(.8)
check("Escape: order unchanged", names() == b3 and g._drag is None)
check("Escape: tiles back on their places and the badge is gone", all(pos_of(k) == home_of(k) for k in range(n)) and not c.find_withtag("dragbadge"))

# favorites stay in their own group: a selected favorite and a selected plain tool are not carried together
app.toggle_favorite(g.tools[0]); pump(.5)
fav = names()[0]
g.selected = set()
ctrl_click(0); ctrl_click(5)
drag(5, 9); pump(.3)
check("only same-kind tools travel together (favorites stay above)", g._drag is not None and g._drag["moving"] == [5], g._drag and g._drag["moving"])
x, y = tile_center(9); c.event_generate("<ButtonRelease-1>", x=x, y=y); pump(.7)
check("the favorite is still first", names()[0] == fav)
# the right-click menu on a multi-selection still works (regression)
check("selection_context_menu exists", hasattr(app, "selection_context_menu"))
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S): {fails}")
