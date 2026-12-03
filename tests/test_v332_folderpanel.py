"""33.2: an opened folder is a panel inside the menu (not a window): it grows out of its tile, a click anywhere else (or Escape)
shrinks it back, only one is open; and the menu only scrolls when the apps do not fit."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, menulayout as ml, menupanels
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
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.8)
def g(): return app.grid_widget
def key(e): return launcher.entry_id(e)
def live(): return app.folder_panels()
def toplevels(): return [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
def tile_xy(entry_key):
    i = next(n for n, e in enumerate(g().tools) if key(e) == entry_key)
    x1, y1, x2, y2 = g()._rects[i]
    c = g().canvas
    return int((x1 + x2) / 2 - c.canvasx(0)), int((y1 + y2) / 2 - c.canvasy(0))
def click(widget, x, y):
    widget.event_generate("<ButtonPress-1>", x=x, y=y); widget.event_generate("<ButtonRelease-1>", x=x, y=y)

tools = app.visible_tools()
k0, k1, k2, k3 = (key(t) for t in tools[:4])
app.android_drop(k0, ("merge", k1)); pump(.4)
app.android_drop(k2, ("merge", k3)); pump(.4)
f1, f2 = ml.folders(app.custom)[:2]
fe1 = next(e for e in app.menu_entries() if e.get("folder") == f1["id"])
fe2 = next(e for e in app.menu_entries() if e.get("folder") == f2["id"])

# ---- opens inside the menu, not as a window of its own
before = len(toplevels())
tile = g().tile_origin(key(fe1))
app.open_entry(fe1); root.update()
fw = live()[0]
check("an opened folder is a panel, not a window", isinstance(fw, tk.Frame) and not isinstance(fw, tk.Toplevel) and len(toplevels()) == before)
check("it lives in the menu's own part of the window", fw.winfo_toplevel() is root and fw.master is g().master)
w0 = int(fw.place_info()["width"])
check("it starts as the size of the folder's tile", abs(w0 - tile[2]) <= 2 and abs(int(fw.place_info()["height"]) - tile[3]) <= 2, (w0, tile))
pump(.6)
check("then it opens up", fw.winfo_width() >= 300 and fw.winfo_height() >= 200, (fw.winfo_width(), fw.winfo_height()))
area = g().master
check("and stays inside the window", fw.winfo_x() >= 0 and fw.winfo_y() >= 0 and fw.winfo_x() + fw.winfo_width() <= area.winfo_width() and fw.winfo_y() + fw.winfo_height() <= area.winfo_height())
check("its tools are drawn", len(fw.grid_view._rects) == 2)
check("the tool tiles inside work (same grid)", fw.grid_view.winfo_viewable())

# ---- a click inside does nothing to it
click(fw.head, 4, 4); pump(.2)
check("a click inside keeps it open", fw in live())
fw.grid_view.canvas.event_generate("<ButtonPress-1>", x=3, y=3); pump(.2)
check("... also on the empty part of its grid", fw in live())

# ---- a click anywhere else shrinks it back to the tile
c = g().canvas
click(c, 5, c.winfo_height() - 5); root.update()
check("a click elsewhere starts closing it", fw.closing and fw not in app._panels)
seen = []
for _ in range(40):
    root.update(); time.sleep(.01)
    try:
        if fw.winfo_exists(): seen.append(fw.winfo_width())
    except tk.TclError:
        break
pump(.4)
check("it shrinks on the way out", seen and min(seen) < max(seen), seen[:6])
check("then it is gone", not fw.winfo_exists())
check("nothing is left open", not live())

# ---- Escape
app.open_entry(fe1); pump(.5)
fw = live()[0]
app._panel_escape(); pump(.5)
check("Escape closes it", not live() and not fw.winfo_exists())

# ---- the Close button
app.open_entry(fe1); pump(.5)
fw = live()[0]
for b in fw.head.winfo_children():
    if isinstance(b, tk.Button) and b.cget("text") == "Close": b.invoke()
pump(.5)
check("the Close button closes it", not live())

# ---- the tile of an open folder closes it; the click that opens one does not close it at once
x, y = tile_xy(key(fe1))
click(c, x, y); pump(.6)
check("a click on the folder's tile opens it (and the same click does not close it)", len(live()) == 1 and live()[0].fid == f1["id"])
fw = live()[0]
x, y = tile_xy(key(fe1))
click(c, x, y); pump(.6)
check("a click on its tile again closes it", not live())

# ---- only one folder at a time
app.open_entry(fe1); pump(.5)
fw1 = live()[0]
x, y = tile_xy(key(fe2))
click(c, x, y); pump(.7)
l = live()
check("opening another folder closes the first and opens the second", len(l) == 1 and l[0].fid == f2["id"] and not fw1.winfo_exists(), [w.fid for w in l])
l[0].close(animate=False)
check("closing without the animation is at once", not live() and not l[0].winfo_exists())

# ---- a menu or dialog (another window) does not count as a click elsewhere
app.open_entry(fe1); pump(.5)
fw = live()[0]
top = tk.Toplevel(root); lab = tk.Label(top, text="x"); lab.pack(); pump(.2)
lab.event_generate("<ButtonPress-1>", x=2, y=2); pump(.2)
check("a click in another window does not close it", fw in live())
top.destroy()
app.close_panels()
check("close_panels removes it at once", not live() and not fw.winfo_exists())

# ---- renaming from inside, then closing keeps the name
app.open_entry(fe1); pump(.5)
fw = live()[0]
fw.name_var.set("Pals"); fw.close(); pump(.5)
check("a name typed in the folder is kept when it closes", ml.folder_by_id(app.custom, f1["id"])["name"] == "Pals")

# ---- taking the folder apart closes it
app.open_entry(fe2); pump(.5)
fw = live()[0]
app.disband_folder(f2["id"]); pump(.4)
check("disbanding the folder closes its panel", not live() and not fw.winfo_exists())

# ---- the menu scrolls only when the apps do not fit
bad = []
for h in range(520, 1301, 60):
    root.geometry(f"1200x{h}+0+0"); pump(.35)
    gw = g()
    if not gw.android: continue
    x0, y0, cw, ch, cols, rows = gw._geom
    sl, st, sr, sb_ = gw._sb_rooms(); pt, pb = gw._plus_rooms()
    content = rows * ch + 12 + max(st, pt) + max(sb_, pb)
    height = gw.canvas.winfo_height()
    if gw.vsb.winfo_ismapped() != (content > height):
        bad.append((h, content, height, gw.vsb.winfo_ismapped()))
check("a scrollbar shows exactly when the apps do not fit", not bad, bad)
root.geometry("1200x900+0+0"); pump(.4)
# a full window still has room to drop onto a new row when it already scrolls
root.geometry("1200x520+0+0"); pump(.4)
gw = g(); x0, y0, cw, ch, cols, rows = gw._geom
region = [float(v) for v in str(gw.canvas.cget("scrollregion")).split()]
check("a menu that scrolls keeps its spare row at the end", region[3] >= (rows + 1) * ch, (region, rows, ch))
root.geometry("1200x900+0+0"); pump(.4)

print("FAILS:", fails)
root.destroy()
sys.exit(1 if fails else 0)
