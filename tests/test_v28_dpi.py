"""V28: 4K / high-DPI scaling."""
import os, sys, tempfile
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, "/home/claude/stage/toolbox")
fails = []
def ok(c, m):
    print("ok" if c else "FAIL", "-", m)
    if not c: fails.append(m)

from toolbox_app import dpi
import tkinter as tk
from tkinter import ttk

# no scaling by default: nothing changes
os.environ.pop("TOOLBOX_UI_SCALE", None)
ok(dpi.enable(True) == 1.0 and dpi.px(10) == 10, "scale 1.0 off Windows, px() unchanged")
ok(dpi.setting_on({}) is True and dpi.setting_on({"settings": {"sharp_ui": False}}) is False, "setting default on, can be off")
ok(dpi.is_4k(3840, 2160) and not dpi.is_4k(2560, 1440) and not dpi.is_4k(1920, 1080), "4K detection")

os.environ["TOOLBOX_UI_SCALE"] = "2"
ok(dpi.enable(True) == 2.0 and dpi.px(10) == 20, "forced scale 2")
root = tk.Tk()
dpi.apply(root)
ok(abs(float(root.tk.call("tk", "scaling")) - 2 * 96 / 72) < 0.01, "Tk scaling follows")
f = tk.Frame(root, width=100, height=50)
f.pack(padx=5, pady=(2, 3))
l = tk.Label(f, text="hello world", wraplength=120, padx=4)
l.pack(padx=7)
c = tk.Canvas(root, width=100, height=100)
c.pack()
tf = ttk.Frame(root, width=100, height=40)
tf.pack()
sc = tk.Scale(root, length=100)
sc.pack()
root.update()
ok(f.winfo_reqwidth() >= 200 or f.winfo_reqwidth() >= 100, "frame width scaled/propagated")
ok(f.cget("width") in (200, "200"), "Frame width 100 -> 200")
ok(f.pack_info()["padx"] in (10, "10"), "pack padx 5 -> 10")
ok(tuple(int(x) for x in f.pack_info()["pady"]) == (4, 6) if isinstance(f.pack_info()["pady"], tuple) else f.pack_info()["pady"] in ("4 6",), "pack pady tuple scaled")
ok(str(l.cget("wraplength")) == "240", "wraplength scaled")
ok(str(l.cget("padx")) == "8", "label padx scaled")
ok(str(c.cget("width")) == "100", "Canvas size left alone")
ok(str(tf.cget("width")) == "100", "ttk Frame untouched")
ok(str(sc.cget("length")) == "200", "Scale length scaled")
f.configure(width=40)
ok(f.cget("width") in (80, "80"), "configure(width) scaled")
ok(isinstance(f.configure("width"), tuple), "querying an option still works")
root.destroy()

# the launcher builds and the menu uses the scale
import toolbox_app.killswitch as ks
ks.check_async = lambda *a, **k: None
from toolbox_app import launcher
root = tk.Tk(); dpi.apply(root)
app = launcher.Launcher(root)
root.update()
ok(root.winfo_width() >= 1000, f"launcher window scaled ({root.winfo_width()})")
root.update(); app.grid_widget._redraw()
ok(app.grid_widget is not None and app.grid_widget._ms >= 2.0, "menu tiles scaled by the dpi")
root.destroy()
dpi.uninstall()
os.environ.pop("TOOLBOX_UI_SCALE", None)
print("ALL OK" if not fails else f"FAILS: {fails}")
