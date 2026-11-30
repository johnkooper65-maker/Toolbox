"""V28: drag the edges of pictures / boxes to resize them like a window."""
import os, sys, tempfile
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import ttk
fails = []
def ok(c, m):
    print("ok" if c else "FAIL", "-", m)
    if not c: fails.append(m)

from toolbox_app import resizer, core
root = tk.Tk()
root.geometry("900x1100")
class Ev:
    def __init__(s, x, y, rx=None, ry=None):
        s.x, s.y, s.x_root, s.y_root = x, y, rx if rx is not None else x, ry if ry is not None else y

c = tk.Canvas(root, width=300, height=200)
c.pack(pady=5)
t = tk.Text(root, height=6, width=40)
t.pack(fill="x")
tree = ttk.Treeview(root, height=4)
tree.pack(fill="x")
root.update()
r = resizer.make_resizable(c, key="test.canvas", min_size=(100, 80))
ok(c._resizer is r and r.tag in c.bindtags()[0], "resizer is first in the bind tags")
ok(r.hit(150, 100) == "" and r.hit(298, 100) == "e" and r.hit(100, 198) == "s" and r.hit(298, 198) == "se" and r.hit(2, 100) == "w",
   "edges are detected (centered widget also has a left edge)")
# drag the right edge by 50 px: a centered picture grows by 100
root.update(); w0 = c.winfo_width(); print("w0", w0)
ok(r._press(Ev(w0 - 2, 100, 500, 300)) == "break", "pressing an edge starts a resize")
r._drag(Ev(0, 0, 550, 300)); root.update()
ok(c.winfo_width() == w0 + 100, f"centered: right edge +50 -> width +100 ({c.winfo_width()})")
r._release(Ev(0, 0))
ok(resizer.remembered("test.canvas") is not None and resizer.remembered("test.canvas")[0] == w0 + 100, "size is remembered")
# bottom edge
h0 = c.winfo_height()
r._press(Ev(50, h0 - 2, 500, 400)); r._drag(Ev(0, 0, 500, 440)); r._release(Ev(0, 0)); root.update()
ok(c.winfo_height() == h0 + 40, "bottom edge +40")
# minimum
r._press(Ev(c.winfo_width() - 2, 50, 500, 300)); r._drag(Ev(0, 0, -900, 300)); r._release(Ev(0, 0)); root.update()
ok(c.winfo_width() == r.min[0], f"never smaller than the minimum ({c.winfo_width()})")
# click in the middle is not taken
ok(r._press(Ev(50, 40)) is None, "a click inside is left to the picture")
# double click an edge: back to the start
r._reset(Ev(c.winfo_width() - 2, 40)); root.update()
ok(abs(c.winfo_width() - w0) <= 2 and abs(c.winfo_height() - h0) <= 2 and resizer.remembered("test.canvas") is None,
   f"double click resets ({c.winfo_width()}x{c.winfo_height()})")
# a new picture made later starts at the remembered size
resizer.remember("test.canvas2", (333, 222))
c2 = tk.Canvas(root, width=100, height=100); c2.pack()
resizer.make_resizable(c2, key="test.canvas2", min_size=(50, 50)); root.update()
ok((c2.winfo_width(), c2.winfo_height()) == (333, 222), "remembered size applied on creation")
# a text box that fills the window's width: only the height can change
rt = resizer.make_resizable(t, key="test.text", min_size=(100, 40))
ok(rt.hit(t.winfo_width() - 2, 20) == "" and rt.hit(30, t.winfo_height() - 2) == "s", "full-width box: only the bottom edge")
lines0 = int(t.cget("height"))
rt._press(Ev(30, t.winfo_height() - 2, 100, 100)); rt._drag(Ev(0, 0, 100, 220)); rt._release(Ev(0, 0)); root.update()
ok(int(t.cget("height")) > lines0, f"text box got taller ({lines0} -> {t.cget('height')} lines)")
rtree = resizer.make_resizable(tree, key="test.tree", min_size=(100, 40))
h = int(tree.cget("height"))
rtree._press(Ev(30, tree.winfo_height() - 2, 0, 100)); rtree._drag(Ev(0, 0, 0, 200)); rtree._release(Ev(0, 0)); root.update()
ok(int(tree.cget("height")) > h, "table got taller (rows)")
# callbacks
seen = []
c3 = tk.Canvas(root, width=120, height=80); c3.pack()
r3 = resizer.make_resizable(c3, on_resize=lambda w, h: seen.append((w, h)), min_size=(60, 40)); root.update()
r3._press(Ev(c3.winfo_width() - 2, c3.winfo_height() - 2, 0, 0)); r3._drag(Ev(0, 0, 10, 10)); r3._release(Ev(0, 0))
ok(seen and seen[-1][1] >= 90, f"on_resize called ({seen[-1:]})")
root.destroy()

# the Silly apps and the others use it
from toolbox_app import dpi
import toolbox_app.killswitch as ks
ks.check_async = lambda *a, **k: None
from toolbox_app.tools import silly
root = tk.Tk(); root.geometry("900x900")
host = tk.Frame(root); host.pack(fill="both", expand=True)
tool = silly.SillyTool(host, lambda: None)
tool.pack(fill="both", expand=True)
for key in ("ball", "spinner"):
    tool.open_app(key); root.update()
    cv = tool.app.canvas
    ok(getattr(cv, "_resizer", None) is not None, f"{key}: picture can be dragged bigger")
    w0 = cv.winfo_width()
    cv._resizer.set_size(w0 + 120, cv.winfo_height() + 120); root.update(); tool.app.draw()
    ok(cv.winfo_width() > w0, f"{key}: grew")
    k = tool.app.view(tool.app.base)[2]
    ok(k > 1.2, f"{key}: drawing scale follows ({k:.2f})")
root.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
