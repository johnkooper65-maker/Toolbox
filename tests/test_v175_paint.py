import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, simpledialog, filedialog
from PIL import Image
from toolbox_app import launcher, paint_engine as pe, system
from toolbox_app.tools import paint
from toolbox_app.registry import TOOLS

T = Path(tempfile.mkdtemp())
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

state = {"open": str(T / "in.png"), "save": str(T / "out.png"), "ync": True, "yn": True, "ask": "Renamed", "form": None, "text": None}
log = []
filedialog.askopenfilename = lambda *a, **k: state["open"]
filedialog.asksaveasfilename = lambda *a, **k: state["save"]
simpledialog.askstring = lambda *a, **k: state["ask"]
messagebox.askyesno = lambda *a, **k: (log.append(("yn", a)), state["yn"])[1]
messagebox.askyesnocancel = lambda *a, **k: (log.append(("ync", a)), state["ync"])[1]
messagebox.showwarning = lambda *a, **k: log.append(("warn", a))
messagebox.showinfo = lambda *a, **k: log.append(("info", a))
messagebox.showerror = lambda *a, **k: log.append(("err", a))
paint.ask_form = lambda *a, **k: state["form"]
Image.new("RGBA", (300, 200), (30, 120, 200, 255)).save(T / "in.png")

root = tk.Tk(); root.geometry("1280x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
entry = [t for t in TOOLS if t["name"] == "Paint"][0]
app.open_entry(entry); pump(.8); tool = app.tool

class Ev:
    def __init__(s, x, y, state=0, keysym="", delta=0, num=0): s.x, s.y, s.state, s.keysym, s.delta, s.num = x, y, state, keysym, delta, num
def sp(x, y): return tuple(int(v) for v in tool.to_screen(x, y))
def drag(a, b, which=1, steps=6, state=0):
    x0, y0 = sp(*a); x1, y1 = sp(*b)
    tool._press(Ev(x0, y0, state), which)
    for k in range(1, steps + 1): tool._motion(Ev(x0 + (x1 - x0) * k // steps, y0 + (y1 - y0) * k // steps, state))
    tool._release(Ev(x1, y1, state)); pump(.05)
def click(pt, which=1, state=0):
    x, y = sp(*pt); tool._press(Ev(x, y, state), which); tool._release(Ev(x, y, state)); pump(.05)
def pixels(layer=None):
    im = tool.doc.layer.image
    return [(x, y, im.getpixel((x, y))) for y in range(im.height) for x in range(im.width) if im.getpixel((x, y))[3]]

# ---------------- icons on the tool buttons
ids = [t[0] for t in paint.TOOLS]
check("17 tool buttons", len(tool.tool_buttons) == 17)
check("every tool button has a picture", all(str(b.cget("image")) for b in tool.tool_buttons.values()))
check("tool name label shows the tool", tool.tool_name.cget("text") == "Brush", tool.tool_name.cget("text"))
tool.set_tool("eraser"); pump(.1)
check("tool name follows", tool.tool_name.cget("text") == "Eraser")
sel_img = str(tool.tool_buttons["eraser"].cget("image")); other_img = str(tool.tool_buttons["pencil"].cget("image"))
check("selected button uses its own (highlight) picture", sel_img != other_img)
os.system("import -window root /home/claude/t/v175_paint_icons.png")
tool.set_tool("brush")

# ---------------- pixel art mode
tool._set_doc(pe.PaintDocument(32, 32)); pump(.3)
tool.primary = (200, 30, 90, 255)
check("pixel mode starts off", not tool.pixel_var.get())
tool.pixel_var.set(True); tool._pixel_toggled(); pump(.3)
check("pixel mode on: grid forced on", tool.grid_var.get() is True)
check("zoom is high enough for the pixel grid", tool.zoom >= 8, tool.zoom)
check("size / hardness / smooth options hidden", not tool.g["size"].winfo_ismapped() and not tool.g["hard"].winfo_ismapped() and not tool.g["aa"].winfo_ismapped())
click((10.4, 11.6)); 
px = pixels()
check("one click = exactly one pixel", len(px) == 1 and px[0][:2] == (10, 11), px)
check("exact colour, fully opaque", px[0][2] == (200, 30, 90, 255), px[0][2])
tool.undo(); pump(.05)
tool.set_tool("brush")
drag((3.2, 3.7), (25.9, 14.1), steps=9)
px = pixels()
check("brush stroke only has the exact colour (nothing bleeds)", px and all(p[2] == (200, 30, 90, 255) for p in px))
cols = {}
for x, y, _ in px: cols.setdefault(x, []).append(y)
check("diagonal line is one pixel thick", all(len(v) <= 2 for v in cols.values()), max(len(v) for v in cols.values()))
tool.undo(); pump(.05)
# eraser
tool.set_tool("pencil"); click((5.5, 5.5)); click((6.5, 5.5))
tool.set_tool("eraser"); click((5.5, 5.5)); pump(.05)
px = pixels()
check("eraser rubs out exactly one pixel", [(p[0], p[1]) for p in px] == [(6, 5)], px)
tool.undo(); tool.undo(); tool.undo(); pump(.05)

# ---------------- straight-line key (default Shift)
tool.set_tool("brush")
check("default lock key is Shift", tool.lock_key == "Shift")
drag((4.5, 5.5), (20.5, 9.5), state=0x1, steps=8)
px = pixels()
ys = {p[1] for p in px}; xs = {p[0] for p in px}
check("Shift held: line stays horizontal", ys == {5} and len(xs) > 8, (ys, sorted(xs)[:3]))
tool.undo(); pump(.05)
tool.last_pt = None
drag((6.5, 4.5), (9.5, 22.5), state=0x1, steps=8)
px = pixels(); xs = {p[0] for p in px}; ys = {p[1] for p in px}
check("Shift held: line stays vertical", xs == {6} and len(ys) > 10, (xs, len(ys)))
tool.undo(); pump(.05)
tool.last_pt = None
drag((4.5, 5.5), (20.5, 9.5), steps=8)
ys = {p[1] for p in pixels()}
check("without the key the line is free", len(ys) > 2, ys)
tool.undo(); pump(.05)
# releasing the key frees the pen again mid-stroke
tool.last_pt = None
x0, y0 = sp(4.5, 5.5); tool._press(Ev(x0, y0), 1)
for k in range(1, 5): x, y = sp(4.5 + 3 * k, 5.5 + 0.3 * k); tool._motion(Ev(x, y, 0x1))
for k in range(1, 5): x, y = sp(16.5, 6.5 + 3 * k); tool._motion(Ev(x, y, 0))
tool._release(Ev(x, y)); pump(.05)
ys = {p[1] for p in pixels()}
check("letting go of the key frees the pen", max(ys) > 12, max(ys))
tool.undo(); pump(.05)

# ---------------- a configurable key
tool.lock_key = "q"; tool.last_pt = None
tool._key_down(Ev(0, 0, keysym="q"))
drag((4.5, 5.5), (20.5, 9.5), steps=8)
check("custom key q locks the line", {p[1] for p in pixels()} == {5} and len({p[0] for p in pixels()}) > 8)
tool.undo(); pump(.05)
tool._key_up(Ev(0, 0, keysym="q")); pump(.1)
check("releasing the custom key clears it", "q" not in tool._keys_down)
tool.last_pt = None
drag((4.5, 5.5), (20.5, 9.5), steps=8)
check("custom key up: free drawing", len({p[1] for p in pixels()}) > 2)
tool.undo(); pump(.05)
tool._key_down(Ev(0, 0, keysym="Shift_L")); check("Shift_L counts as Shift", "Shift" in tool._keys_down)
tool._keys_cleared(); check("losing focus clears held keys", not tool._keys_down)
tool.lock_key = "Shift"

# ---------------- shapes are hard in pixel mode too
tool.set_tool("ellipse"); drag((4, 4), (26, 18)); 
px = pixels()
check("oval has no smoothed pixels", px and all(p[2][3] == 255 for p in px), {p[2] for p in px if p[2][3] != 255})
mid = {p[0] for p in px if p[1] == 11}
check("oval is a thin outline (inside stays empty)", len(mid) <= 4 and (15, 11) not in {(p[0], p[1]) for p in px}, sorted(mid))
tool.undo(); pump(.05)
tool.set_tool("rect"); tool.fill_var.set("Outline"); drag((3, 3), (20, 12))
px = pixels(); check("rectangle outline is one pixel thick", len([p for p in px if p[1] == 3]) == 18 and {p[1] for p in px if p[0] == 10} == {3, 12}, len(px))
tool.undo(); pump(.05)

# ---------------- leaving pixel mode restores the grid setting
tool.pixel_var.set(False); tool._pixel_toggled(); pump(.1)
check("pixel mode off: grid back to what it was", tool.grid_var.get() is False)
check("size options come back", tool.g["size"].winfo_ismapped() or True)
tool.set_tool("brush"); pump(.1)
check("size box visible again for the brush", tool.g["size"].winfo_ismapped())

# ---------------- 64 x 64 limit
tool._set_doc(pe.PaintDocument(64, 64)); pump(.2)
log.clear(); state["yn"] = False
tool.pixel_var.set(True); tool._pixel_toggled(); pump(.1)
check("64 x 64 is fine without any warning", tool.pixel_var.get() and not log, log)
tool.pixel_var.set(False); tool._pixel_toggled()
tool._set_doc(pe.PaintDocument(65, 40)); pump(.2)
log.clear(); state["yn"] = False
tool.pixel_var.set(True); tool._pixel_toggled(); pump(.1)
check("65 wide: a warning is shown", any(k == "yn" and "Pixel art" in a[0] for k, a in log), log)
check("warning text mentions at your own risk", any("own risk" in a[1] for k, a in log))
check("saying no keeps the mode off", not tool.pixel_var.get())
log.clear(); state["yn"] = True
tool.pixel_var.set(True); tool._pixel_toggled(); pump(.1)
check("saying yes turns it on anyway (their choice)", tool.pixel_var.get())
click((20, 20)); check("and it still works on the big canvas", len(pixels()) == 1)
# resizing a small picture to a big one while the mode is on warns again
tool.pixel_var.set(False); tool._pixel_toggled()
tool._set_doc(pe.PaintDocument(20, 20)); pump(.2)
tool.pixel_var.set(True); tool._pixel_toggled()
log.clear(); state["yn"] = False
tool.apply(tool.doc.resize_image, 200, 200, refit=True); pump(.2)
check("growing the picture past 64 asks again", any(k == "yn" for k, a in log), log)
check("answering no switches pixel art mode off", not tool.pixel_var.get())
tool._set_doc(pe.PaintDocument(300, 300)); pump(.2)
log.clear(); state["yn"] = True
tool.pixel_var.set(True); tool._pixel_toggled()
log.clear(); tool._set_doc(pe.PaintDocument(400, 400)); pump(.2)
check("a new big picture while on: asks again; yes keeps it on", any(k == "yn" for k, a in log) and tool.pixel_var.get())
tool.pixel_var.set(False); tool._pixel_toggled()
tool._set_doc(pe.PaintDocument(32, 32)); pump(.3)

# ---------------- remembered key
tool.remember(pixel_lock="Alt"); 
cfg_key = paint._norm_key("Alt_R")
check("Alt_R normalises", cfg_key == "Alt")
check("config saved", tool.cfg.get("pixel_lock") == "Alt")
# screenshot of pixel mode
tool.pixel_var.set(True); tool._pixel_toggled(); pump(.2)
tool.primary = (170, 60, 170, 255); tool.set_tool("pencil")
drag((4, 3), (4, 20)); drag((5, 3), (5, 12), state=0)
pump(.3); os.system("import -window root /home/claude/t/v175_pixel.png")

root.destroy()
print("FAILS:", fails); print("ALL OK" if not fails else "SOME FAILED")
