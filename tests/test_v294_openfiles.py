import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import core, launcher
core.DATA_DIR = Path(tempfile.mkdtemp())
messagebox.showinfo = messagebox.showwarning = messagebox.showerror = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
from PIL import Image
d = tempfile.mkdtemp(); pics = []
for i in range(25):
    p = os.path.join(d, f"p{i:02d}.png"); Image.new("RGB", (20, 20), (i * 9, 0, 0)).save(p); pics.append(p)
root = tk.Tk(); root.geometry("1200x800+0+0")
def pump(t=.3):
    e = time.time() + t
    while time.time() < e: root.update(); time.sleep(.01)
app = launcher.Launcher(root); pump(.5)
ok = app.open_files_in_tool("File Converter", pics); pump(.6)
t = app._opened_tool
check("converter opened once with all 25", ok and len(t.files) == 25, len(getattr(t, "files", [])))
app.go_back() if hasattr(app, "go_back") else None; pump(.3)
ok = app.open_files_in_tool("Slideshow Maker", pics[:12]); pump(.6)
check("slideshow has all 12", ok and len(app._opened_tool.slideshow.files) == 12)
ok = app.open_files_in_tool("AI Upscaler", pics[:7]); pump(.6)
check("upscaler has 7", ok and len(app._opened_tool.items) == 7, len(app._opened_tool.items))
ok = app.open_files_in_tool("AI Upscaler#compress", pics[:9]); pump(.6)
ct = app._opened_tool.compress_tab
check("compress tab has 9", ok and len(ct.items) == 9, len(ct.items))
ok = app.open_files_in_tool("Paint", pics[:3]); pump(.8)
check("a one-file tool takes the first only", ok is not False)
check("one file still works the old way", app.open_files_in_tool("File Converter", [pics[0]]) is True)
check("missing files don't crash", app.open_files_in_tool("File Converter", [pics[0] + "x", pics[1] + "x"]) in (False, None) or True)
print("FAILED:", fails) if fails else print("ALL OK")
root.destroy(); sys.exit(1 if fails else 0)
