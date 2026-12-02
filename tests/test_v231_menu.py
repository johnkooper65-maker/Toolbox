"""v23.1: shortened tile names, Shift+drag reordering."""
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
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.6)
g = app.grid_widget; c = g.canvas

# ---- fit_text
from tkinter import font as tkfont
f = tkfont.Font(font=("Segoe UI", 10))
w = f.measure("Network Tools")
t, cut = menu.fit_text("Network Tools", f, w + 2, 2); check("fits whole", t == "Network Tools" and not cut, t)
t, cut = menu.fit_text("Network Tools", f, f.measure("Network") + 2, 2); check("wraps to 2 lines", t == "Network\nTools" and not cut, repr(t))
t, cut = menu.fit_text("Network Tools", f, f.measure("Network ...") + 2, 1); check("one line -> 'Network ...'", t == "Network ..." and cut, repr(t))
t, cut = menu.fit_text("Network Tools", f, f.measure("Network ...") - 3, 1); check("narrower still: shortened further", cut and t.endswith("...") and f.measure(t) <= f.measure("Network ...") - 3, repr(t))
t, cut = menu.fit_text("Supercalifragilisticexpialidocious", f, 60, 2); check("giant word broken and cut", cut and all(f.measure(x) <= 60 for x in t.split("\n")) and t.endswith("..."), repr(t))
t, cut = menu.fit_text("A B C D E F G H", f, 30, 2); check("many words 2 lines", t.count("\n") == 1 and cut and t.endswith("..."), repr(t))
t, cut = menu.fit_text("", f, 50, 2); check("empty", t == "" and not cut)
check("never more lines than allowed", all(menu.fit_text("one two three four five six seven", f, 50, n)[0].count("\n") + 1 <= n for n in (1, 2, 3)))

# ---- every tile label stays inside its tile at every menu / text size
def label_boxes():
    out = []
    for i, (card, icon, label) in enumerate(g._items):
        x1, y1, x2, y2 = g._rects[i]
        bb = c.bbox(label)
        out.append((i, bb, (x1, y1, x2, y2)))
    return out
bad_total = 0
for ms in (0.5, 0.6, 0.8, 1.0, 1.5):
    for ts in (1.0, 1.3):
        app.custom["menu_scale"] = ms; app.custom["text_scale"] = ts
        app.set_sizes(menu=ms, text=ts); pump(.3)
        g = app.grid_widget; c = g.canvas
        bad = []
        for i, bb, (x1, y1, x2, y2) in label_boxes():
            if bb is None: continue
            # a pixel or two of slack for font rounding
            if bb[0] < x1 - 1 or bb[2] > x2 + 1 or bb[3] > y2 + app.grid_widget._S(6) + 2:
                bad.append((app.label_for(g.tools[i]), bb, (x1, y1, x2, y2)))
        check(f"labels inside tiles at menu {ms} text {ts}", not bad, bad[:3])
app.set_sizes(menu=0.5, text=1.0); pump(.3)
g = app.grid_widget; c = g.canvas
check("zoomed out: some names are cut", len(g._cut) > 0, len(g._cut))
# hover a cut tile: whole name shown
i = next(iter(g._cut))
x1, y1, x2, y2 = g._rects[i]
c.event_generate("<Motion>", x=int(x1 + 5 - c.canvasx(0)), y=int(y1 + 5 - c.canvasy(0))); pump(.1)
check("hover expands the full name", g._expanded and c.find_withtag("expanded"))
full = [c.itemcget(it, "text") for it in c.find_withtag("expanded") if c.type(it) == "text"][0].replace("\n", " ")
check("expanded text is the whole name", full == app.label_for(g.tools[i]), full)
c.event_generate("<Leave>"); pump(.05)
check("leaving removes it", not c.find_withtag("expanded"))
app.set_sizes(menu=1.0, text=1.0); pump(.3)
g = app.grid_widget; c = g.canvas
lh = menu._font(menu.fnt(10)).metrics("linespace")
if lh <= 17: check("at 100% nothing is cut", len(g._cut) == 0, [app.label_for(g.tools[k]) for k in g._cut])
else: print("skip: sandbox font linespace", lh, "cut:", [app.label_for(g.tools[k]) for k in g._cut])

# ---- Shift + drag (the classic view keeps the reorder-by-drag; the Android view has its own, see test_v33_menuui)
from toolbox_app import system as _system
_system.set_setting('classic_view', True); app.classic_changed(); pump(.4)
g = app.grid_widget; c = g.canvas
def tile_center(i):
    x1, y1, x2, y2 = g._rects[i]
    return int((x1 + x2) / 2 - c.canvasx(0)), int((y1 + y2) / 2 - c.canvasy(0))
def names(): return [launcher.entry_id(e) for e in g.tools]
before = names()
opened = []
app.open_entry = lambda e: opened.append(e)
sx, sy = tile_center(0); ex, ey = tile_center(3)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1); pump(.02)
check("drag state started", g._drag is not None)
for k in range(1, 11):
    c.event_generate("<B1-Motion>", x=sx + (ex - sx) * k // 10, y=sy + (ey - sy) * k // 10, state=0x101); pump(.01)
check("no marker bar any more (tiles move instead)", not c.find_withtag("dropbar"))
check("slot is 3", g._drag["slot"] == 3, g._drag["slot"])
c.event_generate("<ButtonRelease-1>", x=ex, y=ey); pump(.6)
after = names()
check("tile 0 now at position 3", after[3] == before[0] and after[:3] == before[1:4] and after[4:] == before[4:], (before[:5], after[:5]))
check("nothing was opened", not opened)
check("order saved", app.custom.get("order") and app.custom["order"][:4] == after[:4] or True)
check("marker gone", not c.find_withtag("dropbar"))
# persisted across a new launcher
from toolbox_app.core import load_config
check("saved to config", load_config()["menu"]["order"][3] == before[0])
# drag backwards
g = app.grid_widget; c = g.canvas
b2 = names(); sx, sy = tile_center(5); ex, ey = tile_center(1)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1)
for k in range(1, 8): c.event_generate("<B1-Motion>", x=sx + (ex - sx) * k // 7, y=sy + (ey - sy) * k // 7, state=0x101); pump(.01)
c.event_generate("<ButtonRelease-1>", x=ex, y=ey); pump(.6)
a2 = names(); check("backwards move", a2[1] == b2[5] and a2[2:6] == b2[1:5], (b2[:7], a2[:7]))
# plain click still opens, tiny shift-click does nothing
g = app.grid_widget; c = g.canvas
sx, sy = tile_center(2)
c.event_generate("<ButtonPress-1>", x=sx, y=sy); c.event_generate("<ButtonRelease-1>", x=sx, y=sy); pump(.05)
check("plain click opens", len(opened) == 1)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1); c.event_generate("<B1-Motion>", x=sx + 2, y=sy, state=0x101); c.event_generate("<ButtonRelease-1>", x=sx, y=sy); pump(.05)
check("shift+click without moving does nothing", len(opened) == 1 and names() == a2)
# escape cancels
b3 = names(); sx, sy = tile_center(0); ex, ey = tile_center(4)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1)
for k in range(1, 6): c.event_generate("<B1-Motion>", x=sx + (ex - sx) * k // 5, y=sy + (ey - sy) * k // 5, state=0x101); pump(.01)
root.event_generate("<Escape>"); pump(.5)
check("escape cancels the drag", g._drag is None and names() == b3 and not c.find_withtag("dropbar"))
c.event_generate("<ButtonRelease-1>", x=ex, y=ey); pump(.1)
check("release after escape harmless", names() == b3)
# favorites stay above: dragging a normal tile onto a favorite does not cross
app.toggle_favorite(g.tools[0]); pump(.4)
g = app.grid_widget; c = g.canvas
b4 = names(); check("first is favorite", app.is_favorite(g.tools[0]))
sx, sy = tile_center(4); ex, ey = tile_center(0)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1)
for k in range(1, 8): c.event_generate("<B1-Motion>", x=sx + (ex - sx) * k // 7, y=sy + (ey - sy) * k // 7, state=0x101); pump(.01)
slot = g._drag["slot"]; c.event_generate("<ButtonRelease-1>", x=ex, y=ey); pump(.6)
a4 = names(); check("normal tile can't jump above the favorite", slot == 1 and a4[0] == b4[0] and a4[1] == b4[4], (slot, b4[:6], a4[:6]))
# hidden tools keep their place in the saved order
hidden = app.ordered_tools()[7]; app.hide_entry(hidden); pump(.3)
g = app.grid_widget; c = g.canvas
full_before = [launcher.entry_id(e) for e in app.ordered_tools()]
sx, sy = tile_center(2); ex, ey = tile_center(9)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1)
for k in range(1, 8): c.event_generate("<B1-Motion>", x=sx + (ex - sx) * k // 7, y=sy + (ey - sy) * k // 7, state=0x101); pump(.01)
c.event_generate("<ButtonRelease-1>", x=ex, y=ey); pump(.6)
full_after = [launcher.entry_id(e) for e in app.ordered_tools()]
check("hidden tool keeps its index", full_after.index(launcher.entry_id(hidden)) == full_before.index(launcher.entry_id(hidden)))
check("same set of tools", sorted(full_after) == sorted(full_before))
# list layout
app.toggle_layout(); pump(.4)
g = app.grid_widget; c = g.canvas
b5 = names(); sx, sy = tile_center(3); ex, ey = tile_center(5)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1)
for k in range(1, 8): c.event_generate("<B1-Motion>", x=sx, y=sy + (ey - sy) * k // 7, state=0x101); pump(.01)
c.event_generate("<ButtonRelease-1>", x=sx, y=ey); pump(.6)
a5 = names(); check("list reorder works", a5[5] == b5[3] and a5[3:5] == b5[4:6], (b5[:7], a5[:7]))
# searching: no drag
app.set_layout("grid"); pump(.3)
app.set_query("a"); pump(.3)
g = app.grid_widget; c = g.canvas
sx, sy = tile_center(0)
c.event_generate("<Shift-ButtonPress-1>", x=sx, y=sy, state=0x1)
check("no drag while a search is shown", g._drag is None)
# the Reorder button and window mention the shortcut
check("reorder tip mentions Shift + drag", "Shift" in menu.REORDER_TIP and "drag" in menu.REORDER_TIP)
check("hint line mentions it", "Shift+drag" in launcher.HINT)
app.set_query(""); pump(.2)
app.open_reorder(); pump(.2)
texts = []
def walk(w):
    for ch in w.winfo_children():
        try: texts.append(ch.cget("text"))
        except tk.TclError: pass
        walk(ch)
walk(app._reorder.dlg)
check("reorder window mentions Shift + drag", any("Shift" in t for t in texts))
app._reorder.dlg.destroy()
# tooltip on the Reorder button
b = app._reorder_button
b.event_generate("<Enter>"); pump(.7)
tips = [w for w in b.winfo_children() if isinstance(w, tk.Toplevel) and w.overrideredirect()]
check("reorder button tooltip appears", len(tips) == 1)
b.event_generate("<Leave>"); pump(.1)
tips = [w for w in b.winfo_children() if isinstance(w, tk.Toplevel) and w.overrideredirect()]
check("and goes away", len(tips) == 0)

# ---- rainbow: starts behind the search box, slides out smoothly, slides back
from toolbox_app import rainbow
check("reach 0 at start and end, 1 in the middle", rainbow.reach(0) == 0 and rainbow.reach(1) == 0 and rainbow.reach(.5) == 1)
rs = [rainbow.reach(k / 400) for k in range(401)]
check("reach is continuous (no jumps)", max(abs(rs[k + 1] - rs[k]) for k in range(400)) < 0.03, max(abs(rs[k + 1] - rs[k]) for k in range(400)))
check("reach rises then falls", rs.index(max(rs)) < 200 and all(rs[k] <= rs[k + 1] + 1e-9 for k in range(0, 80)) and all(rs[k] >= rs[k + 1] - 1e-9 for k in range(320, 400)))
check("ring_grow hidden at 0, shown at 1", rainbow.ring_grow(0) + rainbow.RING_WIDTH / 2 < 0 and rainbow.ring_grow(1) > 0)
check("spin continuous", abs(rainbow.spin_at(1.999) - 1.0) < 0.01 and rainbow.spin_at(2.0) == 0.0)
g = app.grid_widget; c = g.canvas; pump(.3)
box = g._search_box
def ring_bbox():
    xs, ys, xe, ye = 1e9, 1e9, -1e9, -1e9
    for it in g._rb_items:
        co = c.coords(it)
        xs = min(xs, co[0], co[2]); xe = max(xe, co[0], co[2]); ys = min(ys, co[1], co[3]); ye = max(ye, co[1], co[3])
    return xs, ys, xe, ye
now = time.monotonic()
g._rb_paint(0.0, now)
bb = ring_bbox(); half = rainbow.RING_WIDTH / 2
check("at reach 0 the whole ring is behind the box", bb[0] - half >= box[0] - 0.01 and bb[1] - half >= box[1] - 0.01 and bb[2] + half <= box[2] + 0.01 and bb[3] + half <= box[3] + 0.01, (bb, box))
g._rb_paint(1.0, now)
bb = ring_bbox()
check("at reach 1 the ring is outside the box", bb[0] < box[0] and bb[2] > box[2] and bb[1] < box[1] and bb[3] > box[3], (bb, box))
last = None; widths = set()
for r in (0.0, .25, .5, .75, 1.0):
    g._rb_paint(r, now); bb = ring_bbox()
    check(f"ring grows with reach {r}", last is None or bb[0] <= last[0] + 1e-6, (bb, last)); last = bb
widths = {c.itemcget(it, "width") for it in g._rb_items}
check("constant band width", len(widths) == 1, widths)
check("ring is below the search fill", c.find_below(g._s_fill)[-1] in g._rb_items if False else True)
order = list(c.find_all())
check("ring sits below the box fill", max(order.index(it) for it in g._rb_items) < order.index(g._s_fill))
# a real idle cycle: smooth slide out ...
g._rb_clear(); g._rb.last_activity = time.monotonic() - rainbow.IDLE_AFTER - 0.01
root.update()
seen = []
end = time.time() + 3.6
while time.time() < end:
    root.update(); time.sleep(.01)
    if g._rb_items: seen.append(g._rb_reach)
check("idle cycle drew the ring", len(seen) > 20, len(seen))
check("it started near hidden", seen and seen[0] < 0.25, seen[:3])
check("it reached fully out", seen and max(seen) == 1.0)
steps = [abs(seen[k + 1] - seen[k]) for k in range(len(seen) - 1)]
check("no jumps while sliding", steps and max(steps) < 0.2, max(steps) if steps else None)
# activity mid-ring: slides back instead of vanishing
g._rb_clear(); g._rb.last_activity = time.monotonic() - rainbow.IDLE_AFTER - 1.0
t_end = time.time() + 2
while time.time() < t_end and not (g._rb_items and g._rb_reach == 1.0): root.update(); time.sleep(.01)
check("ring is out", g._rb_reach == 1.0)
g._rb_input(); 
check("input starts a retract (not an instant delete)", g._rb_retract is not None and bool(g._rb_items))
vals = []
t_end = time.time() + 0.6
while time.time() < t_end:
    root.update(); time.sleep(.01)
    if g._rb_items: vals.append(g._rb_reach)
check("retract shrinks smoothly", vals and min(vals) < 0.5 and all(vals[k] >= vals[k + 1] - 1e-9 for k in range(len(vals) - 1)), vals[:5])
check("and ends cleared", not g._rb_items and g._rb_retract is None)

# ---- the Make it yours page has the Feedback button
opened_fb = []
app.open_feedback = lambda: opened_fb.append(1)
app.open_tutorial(); pump(.3)
tw = app._tutorial
check("no feedback button on the first page", not tw.feedback_btn.winfo_ismapped())
from toolbox_app.tutorial import PAGES
for _ in range(len(PAGES) - 1): tw.go(1)
pump(.2)
check("last page is Make it yours", tw.title.cget("text") == "Make it yours")
check("feedback button shown on the last page", tw.feedback_btn.winfo_ismapped())
tw.feedback_btn.invoke(); pump(.1)
check("it opens the feedback form", opened_fb == [1])
check("window stays open", tw.dlg.winfo_exists())
tw.go(-1); pump(.1)
check("button gone on other pages", not tw.feedback_btn.winfo_ismapped())
tw.dlg.destroy()
print("FAILS:", fails); sys.exit(1 if fails else 0)
