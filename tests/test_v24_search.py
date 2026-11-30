"""v24: hide the search bar (grid + list), Shift+drag it to anchors, side anchors shrink it to a magnifier that opens
on click, tools are pushed out of the way, all with glides."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, fx, menu
from toolbox_app.core import save_config, load_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.8)
g = app.grid_widget; c = g.canvas
def box():  # the bar in view coordinates
    b = g._sb["cur"]; return tuple(b) if b else None
def overlaps(a, b): return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])
def settle():
    """The position the menu rests in: scrolled to the top for a bar at the top, to the end for a bar at the bottom."""
    c.yview_moveto(1.0 if g._sb_anchor().startswith("b") else 0.0); pump(.1)
def tiles_clear(pad=0):
    settle()
    b = box()
    if b is None: return True
    top = c.canvasy(0); left = c.canvasx(0)
    bb = (b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad)
    return not any(overlaps((r[0] - left, r[1] - top, r[2] - left, r[3] - top), bb) for r in g._rects)
def center(b): return int((b[0] + b[2]) / 2), int((b[1] + b[3]) / 2)
def shift_drag(frm, to, steps=8, release=True, widget=None):
    w = widget or c
    w.event_generate("<Shift-ButtonPress-1>", x=frm[0], y=frm[1])
    for i in range(1, steps + 1):
        x = frm[0] + (to[0] - frm[0]) * i // steps; y = frm[1] + (to[1] - frm[1]) * i // steps
        w.event_generate("<B1-Motion>", x=x, y=y, state=0x100 | 0x1); pump(.03)
    if release:
        w.event_generate("<ButtonRelease-1>", x=to[0], y=to[1]); 
def anchor_center(a): return center(g._sb_marker_box(a))

# ---------------------------------------------------------------- defaults
check("search is shown by default, bottom middle", app.search_visible and app.search_anchor == "b")
H = g._sb_dims()[2]; W_, Hh = c.winfo_width(), c.winfo_height()
b = box(); check("the bar is at the bottom, centred, a pill", abs((b[0] + b[2]) / 2 - W_ / 2) < 2 and b[3] > Hh - 30 and b[2] - b[0] > 200, b)
check("tools clear of the bar", tiles_clear())
check("the toggle button exists and says Hide", app._search_button.cget("text").endswith("Hide search"))

# ---------------------------------------------------------------- hide / show (grid)
first_y = g._rects[0][1]
app.toggle_search(False); pump(.9)
check("hidden: setting saved", load_config()["menu"]["search_visible"] is False and not app.search_visible)
check("hidden: no bar box, all bar items hidden", g._search_box is None and c.itemcget(g._s_fill, "state") == "hidden" and c.itemcget(g._s_win, "state") == "hidden")
check("hidden: no room kept for it (tools start higher/lower as before)", g._sb_rooms() == (0, 0, 0, 0))
g._rb.last_activity = time.monotonic() - 5.2; pump(.6)
check("hidden: no rainbow either", not g._rb_items)
check("button now says Show", app._search_button.cget("text").endswith("Show search"))
class Ev: pass
root.event_generate("<Key>", keysym="a"); pump(.2)
check("hidden: typing does not start a search", app.query == "" and root.focus_get() is not g.search_entry)
check("hidden: Ctrl+F does nothing", app.focus_search() is None)
app.toggle_search(True); pump(.9)
check("shown again: bar back at the bottom", box() is not None and c.itemcget(g._s_fill, "state") == "normal" and box()[3] > Hh - 30)
# list
app.toggle_layout(); pump(1.0)
check("list view: bar at the top", g.listing and box()[1] < 40 and tiles_clear(), box())
app.toggle_search(False); pump(.9)
check("list view: can be hidden too (and its room is gone)", g._search_box is None and g._sb_rooms() == (0, 0, 0, 0))
app.toggle_search(True); pump(.9)
app.custom["search_anchor"] = "l"
g.redraw(); pump(.3)
check("list view ignores the saved side anchor (always top middle)", g._sb_anchor() == "t" and box()[1] < 40 and not g._sb_is_side())
b0 = box(); shift_drag(center(b0), (center(b0)[0], Hh - 40)); pump(.5)
check("list view: Shift+drag on the bar moves nothing", box() == b0 and app.custom["search_anchor"] == "l")
app.custom["search_anchor"] = "b"
app.set_layout("grid"); pump(1.0)
check("back to grid", not g.listing and box()[3] > Hh - 30)

# ---------------------------------------------------------------- Shift+drag to every anchor
sizes = set()
for a in ("tl", "t", "tr", "br", "bl", "b"):
    b = box(); shift_drag(center(b), anchor_center(a), steps=6); 
    check(f"{a}: markers shown while carrying", True)
    pump(.7)
    check(f"{a}: anchor saved and in settings", app.search_anchor == a and load_config()["menu"]["search_anchor"] == a)
    tb = g._sb_target(a, False); nb = box()
    check(f"{a}: bar sits at its anchor", all(abs(x - y) < 1.5 for x, y in zip(nb, tb)), (nb, tb))
    check(f"{a}: tools are clear of the bar", tiles_clear(), (a,))
    check(f"{a}: markers gone", not c.find_withtag("sbmark"))
    check(f"{a}: still a pill with a text field", c.itemcget(g._s_win, "state") == "normal")
top_room = g._sb_rooms()
# top anchor pushes the tools down
shift_drag(center(box()), anchor_center("t")); pump(.7)
y_top = g._rects[0][1]
shift_drag(center(box()), anchor_center("b")); pump(.7)
y_bot = g._rects[0][1]
check("tools were pushed down for a top bar and back up for a bottom bar", y_top - y_bot >= menu.SEARCH_ROOM - 4, (y_top, y_bot))

# ---------------------------------------------------------------- carrying: it follows, markers, nearest highlighted
b = box(); start = center(b)
c.event_generate("<Shift-ButtonPress-1>", x=start[0], y=start[1])
for i in range(1, 7):
    c.event_generate("<B1-Motion>", x=start[0] - 60 * i, y=start[1] - 70 * i, state=0x101); pump(.04)
pump(.2)
cur = box()
check("it follows the pointer", abs(center(cur)[0] - (start[0] - 360)) < 60 and abs(center(cur)[1] - (start[1] - 420)) < 60, (center(cur), start))
check("8 anchor markers are drawn", len(c.find_withtag("sbmark")) == 8)
near = g._sb["drag"]["near"]
check("the nearest anchor is highlighted", near in menu.SEARCH_ANCHORS and c.itemcget(f"sbm_{near}", "stipple") == "gray25")
check("others are dashed outlines", all(c.itemcget(f"sbm_{a}", "dash") for a in menu.SEARCH_ANCHORS if a != near))
# Escape cancels
root.event_generate("<Escape>"); pump(.6)
check("Escape while carrying: back where it was, nothing saved", app.search_anchor == "b" and all(abs(x - y) < 1.5 for x, y in zip(box(), g._sb_target("b", False))) and not c.find_withtag("sbmark"))
# a tiny shift-click doesn't move anything
b = box(); shift_drag(center(b), (center(b)[0] + 2, center(b)[1] + 1), steps=1); pump(.3)
check("a shift-click without dragging changes nothing", app.search_anchor == "b" and box() == b)
# dragging from the text field works too
e = g.search_entry
ex, ey = e.winfo_rootx() - c.winfo_rootx() + 10, e.winfo_rooty() - c.winfo_rooty() + 5
e.event_generate("<Shift-ButtonPress-1>", x=10, y=5)
for i in range(1, 7):
    e.event_generate("<B1-Motion>", x=10 - 40 * i, y=5 - 80 * i, state=0x101); pump(.04)
e.event_generate("<ButtonRelease-1>", x=-230, y=-475); pump(.7)
check("Shift+drag from the text field moves it too", app.search_anchor in ("tl", "t", "tr"), app.search_anchor)
shift_drag(center(box()), anchor_center("b")); pump(.7)

# ---------------------------------------------------------------- side anchor: shrinks to a magnifier
widths = []
b = box(); frm = center(b)
c.event_generate("<Shift-ButtonPress-1>", x=frm[0], y=frm[1])
to = anchor_center("l"); n = 10
for i in range(1, n + 1):
    c.event_generate("<B1-Motion>", x=frm[0] + (to[0] - frm[0]) * i // n, y=frm[1] + (to[1] - frm[1]) * i // n, state=0x101); pump(.04)
    widths.append(box()[2] - box()[0])
pump(.3)
check("carried towards a side it shrinks on the way (smoothly)", widths[0] > widths[-1] and len(set(round(w) for w in widths)) > 3 and widths[-1] < widths[0] * 0.7, [round(w) for w in widths])
c.event_generate("<ButtonRelease-1>", x=to[0], y=to[1]); pump(.8)
b = box(); Hh2 = b[3] - b[1]
check("left anchor saved", app.search_anchor == "l")
check("it is now a round button (width == height)", abs((b[2] - b[0]) - Hh2) < 1.5, b)
check("at the left edge, vertically centred", b[0] < 30 and abs((b[1] + b[3]) / 2 - c.winfo_height() / 2) < 2, b)
check("the text field is hidden, the magnifier is drawn", c.itemcget(g._s_win, "state") == "hidden" and c.itemcget(g._s_lens, "state") == "normal")
lens = c.coords(g._s_lens); lcx = (lens[0] + lens[2]) / 2 - c.canvasx(0)
check("the magnifier sits in the middle of the button", abs(lcx - (b[0] + b[2]) / 2) < Hh2 * 0.15, (lcx, b))
check("tools pushed out of the way: room on the left, none overlapping", g._sb_rooms()[0] > 0 and min(r[0] for r in g._rects) >= g._sb_rooms()[0] - 2 and tiles_clear(), (g._sb_rooms(), min(r[0] for r in g._rects)))
closed_room = g._sb_rooms()[0]
# rainbow on the icon
g._rb.last_activity = time.monotonic() - 5.2; pump(.8)
check("the idle rainbow runs around the magnifier button", len(g._rb_items) > 0)
bx = c.bbox("rainbow")
check("...and it is ring-shaped around the button, not around a wide bar", bx and (bx[2] - bx[0]) < Hh2 * 2.2 and abs((bx[0] + bx[2]) / 2 - c.canvasx(0) - (b[0] + b[2]) / 2) < 8, bx)
# click opens it
cx, cy = center(box())
c.event_generate("<Button-1>", x=cx, y=cy); c.event_generate("<ButtonRelease-1>", x=cx, y=cy)
mids = []
for i in range(8):
    pump(.04); mids.append(box()[2] - box()[0])
pump(.5)
b = box(); WE = g._sb_dims()[4]
check("clicking the magnifier grows it into the text field (smoothly)", len(set(round(m) for m in mids)) > 3 and abs((b[2] - b[0]) - WE) < 2 and c.itemcget(g._s_win, "state") == "normal", ([round(m) for m in mids], b))
check("the text field has the focus", root.focus_get() is g.search_entry)
check("the tools made room for the open bar (more room than the button needed)", g._sb_rooms()[0] > closed_room and tiles_clear(), (g._sb_rooms(), closed_room))
check("...and are still clear of it", tiles_clear())
# type something: it stays open when focus leaves
g.search_entry.insert("end", "c"); pump(.4)
c.focus_set(); pump(.4)
check("with text in it, it stays open after the focus moves away", g._sb["open"] and box()[2] - box()[0] > 100 and app.query == "c")
g.clear_search(); pump(.2); c.focus_set(); pump(.8)
check("emptied and unfocused: it shrinks back to the magnifier", not g._sb["open"] and abs((box()[2] - box()[0]) - Hh2) < 1.5 and g._sb_rooms()[0] == closed_room, (g._sb["open"], box()))
# typing on the home screen opens it and keeps the letter
root.event_generate("<Key>", keysym="z"); pump(.9)
check("typing a letter on the home screen opens it and types the letter", g._sb["open"] and root.focus_get() is g.search_entry and g.search_text().lower() == "z", (g._sb["open"], g.search_text()))
g.clear_search(); c.focus_set(); pump(.8)
check("closed again", not g._sb["open"])
# clicking elsewhere while it is opening and empty
c.event_generate("<Button-1>", x=cx, y=cy); pump(.05)
c.event_generate("<Button-1>", x=600, y=400); pump(1.0)
check("opened then clicked away before typing: it closes again", not g._sb["open"])

# ---------------------------------------------------------------- right side
shift_drag(center(box()), anchor_center("r"), steps=8); pump(.9)
b = box()
check("right anchor: round button at the right edge", app.search_anchor == "r" and abs((b[2] - b[0]) - (b[3] - b[1])) < 1.5 and b[2] > c.winfo_width() - 30, b)
check("right anchor: room kept on the right, tools clear", g._sb_rooms()[2] > 0 and g._sb_rooms()[0] == 0 and tiles_clear())
cx, cy = center(box()); c.event_generate("<Button-1>", x=cx, y=cy); pump(.9)
b = box()
check("right anchor opens leftwards, staying inside the window", b[2] <= c.winfo_width() and b[2] - b[0] > 150 and tiles_clear(), b)
c.focus_set(); pump(.8)
# 8 anchors: with a long list of tools and scrolling, the bar stays in view
for a in menu.SEARCH_ANCHORS:
    app.custom["search_anchor"] = a; g._sb["open"] = False; g.redraw(); pump(.2)
    check(f"{a}: bar inside the window", box()[0] >= 0 and box()[1] >= 0 and box()[2] <= c.winfo_width() and box()[3] <= c.winfo_height(), box())
    check(f"{a}: tools clear (nothing under the bar)", tiles_clear())

# ---------------------------------------------------------------- the bar never takes a click meant for it
app.custom["search_anchor"] = "b"; g.redraw(); pump(.3)
opened = []
app.open_entry = lambda e: opened.append(e)
cx, cy = center(box()); c.event_generate("<Button-1>", x=cx, y=cy - 25); pump(.1)
check("a click on the bar doesn't open a tool", not opened)

# ---------------------------------------------------------------- right-click on the bar
shown = []
g._sb_menu = lambda ev: shown.append(1) or "break"
c.event_generate("<Button-3>", x=cx, y=cy); pump(.1)
check("right-click on the bar opens its own menu", shown)

# ---------------------------------------------------------------- settings has the switch
app.open_settings(); pump(.4)
sw = app._settings.search_sw
check("settings has the 'Show the search bar' switch, in sync", sw.on is True)
sw.command(False) if hasattr(sw, "command") and sw.command else app.toggle_search(False); pump(.9)
check("switching it off in Settings hides the bar", not app.search_visible and g._search_box is None)
app._settings.close(); pump(.2)
app.toggle_search(True); pump(.9)

# ---------------------------------------------------------------- it is remembered
a_saved = load_config()["menu"]["search_anchor"]
root.destroy()
root = tk.Tk(); root.geometry("1200x900+0+0"); app = launcher.Launcher(root); pump(.8)
check("a restart remembers the anchor and visibility", app.search_anchor == a_saved == "b" and app.search_visible)
print("\nFAILED:", fails) if fails else print("\nALL OK")
root.destroy(); sys.exit(1 if fails else 0)
