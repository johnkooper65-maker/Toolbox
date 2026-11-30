import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from PIL import Image
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import launcher, paint_engine as pe
from toolbox_app.registry import TOOLS
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
messagebox.showinfo = messagebox.showwarning = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
T = Path(tempfile.mkdtemp())
im = Image.new("RGBA", (50, 40), (0, 0, 0, 0))
for x in range(10, 30):
    for y in range(8, 30): im.putpixel((x, y), (10, 200, 10, 128))      # half-transparent green block
im.save(T / "a.png")
Image.new("RGBA", (80, 60), (200, 10, 10, 255)).save(T / "b.png")
root = tk.Tk(); root.geometry("1280x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
app.open_entry([t for t in TOOLS if t["name"] == "Paint"][0]); pump(.8); tool = app.tool
tool.open_path(str(T / "a.png")); tool.open_path(str(T / "b.png")); pump(.3)
check("two pictures", len(tool.projects) == 2)
# ---- 1. drag tab a onto tab b
mains = tool._tab_main
a_btn, b_btn = mains[0], mains[1]
def center(w):
    return w.winfo_rootx() + w.winfo_width() // 2, w.winfo_rooty() + w.winfo_height() // 2
ax, ay = center(a_btn); bx, by = center(b_btn)
tool.switch_project(1); pump(.2)
mains = tool._tab_main; a_btn, b_btn = mains[0], mains[1]
ax, ay = center(a_btn); bx, by = center(b_btn)
n0 = len(tool.projects[1]["doc"].layers)
a_btn.event_generate("<ButtonPress-1>", x=5, y=5, rootx=ax, rooty=ay); pump(.05)
for k in range(1, 8):
    a_btn.event_generate("<B1-Motion>", x=5, y=5, rootx=ax + (bx - ax) * k // 7, rooty=ay + (by - ay) * k // 7); pump(.02)
check("target tab is highlighted while hovering", tool._hot_tab == 1, tool._hot_tab)
a_btn.event_generate("<ButtonRelease-1>", x=5, y=5, rootx=bx, rooty=by); pump(.3)
tdoc = tool.projects[1]["doc"]
check("the picture landed on a new layer of the other picture", len(tdoc.layers) == n0 + 1 and tool.cur == 1, (len(tdoc.layers), n0, tool.cur))
px = tdoc.layer.image.getpixel((15, 15))
check("transparency kept (half-transparent green)", px[3] == 128 and px[1] == 200, px)
check("the transparent surroundings stay transparent", tdoc.layer.image.getpixel((2, 2))[3] == 0)
check("source picture untouched", tool.projects[0]["doc"].layer.image.getpixel((15, 15))[3] == 128)
# ---- 2. clipboard shared: copy in one, paste in other
tool.switch_project(0); pump(.2)
tool.doc.set_selection(tool.doc.shape_mask("rect", (10, 8, 30, 30)), "replace")
tool.copy(); tool.switch_project(1); pump(.2); n1 = len(tool.doc.layers); tool.paste(); pump(.2)
check("copy then paste in another picture", len(tool.doc.layers) == n1 + 1 and tool.doc.layer.image.getpixel((tool.doc.layer.image.getbbox()[0] + 3, tool.doc.layer.image.getbbox()[1] + 3))[3] == 128)
# shared between two Paint windows
from toolbox_app.tools.paint import PaintTool
other = PaintTool(root, lambda: None); pump(.3)
check("clipboard shared between Paint windows", other.clip_image is not None and other.clip_image[0].size == tool.clip_image[0].size)
other.destroy()
# ---- 3. move-tool drag of a selection onto a tab
tool.switch_project(0); pump(.2)
tool.set_tool("move", say=False)
tool.doc.set_selection(tool.doc.shape_mask("rect", (10, 8, 30, 30)), "replace"); tool.refresh(); pump(.2)
before = tool.doc.layer.image.copy()
ix, iy = tool.to_screen(15, 15)
c = tool.canvas
cx, cy = c.winfo_rootx(), c.winfo_rooty()
b_btn = tool._tab_main[1]; bx, by = center(b_btn)
nl = len(tool.projects[1]["doc"].layers)
c.event_generate("<ButtonPress-1>", x=int(ix), y=int(iy)); pump(.05)
for k in range(1, 6):
    c.event_generate("<B1-Motion>", x=int(ix) + 5 * k, y=int(iy) + 5 * k, rootx=cx + int(ix) + 5 * k, rooty=cy + int(iy) + 5 * k); pump(.02)
class E: pass
e = E(); e.x_root, e.y_root = bx, by; e.x, e.y = int(ix) + 30, int(iy) + 30; e.widget = c
tool._motion(e) if False else None
tool._drag_to_tab_test = True
tool._release(e); pump(.3)
check("dropping a moved selection on a tab copies it there", len(tool.projects[1]["doc"].layers) == nl + 1 and tool.cur == 1, (len(tool.projects[1]["doc"].layers), nl, tool.cur))
check("and the source was not moved", tool.projects[0]["doc"].layer.image.getpixel((15, 15))[3] == 128 and tool.projects[0]["doc"].layer.image.tobytes() == before.tobytes())
print("ALL OK" if not fails else fails)
root.destroy()
