"""V36.1: Display Manager favourites follow the theme."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app.tools import displaymanager as dm
from toolbox_app import display_engine as de, theme
from toolbox_app.display_engine import Mode
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("800x700")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
class Fake:
    def __init__(s): s.cur = Mode(1920,1080,144,32)
    def monitors(s): return [{"id": "D1", "name": "Dell", "primary": True}]
    def modes(s, d): return [Mode(1920,1080,60,32), Mode(1920,1080,144,32), Mode(2560,1440,165,32)]
    def current(s, d): return s.cur
    def apply(s, d, m, persist): s.cur = m; return 0
dm.DisplayManagerTool.backend_factory = staticmethod(lambda: Fake())
tool = dm.DisplayManagerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
for key in ("dark", "light") + tuple(k for k in theme.PALETTES if k not in ("dark", "light"))[:3]:
    pal = theme.PALETTES[key]
    theme.apply_theme_tree(tool, pal); pump(.1)
    tool.favorites = [{"width": 1920, "height": 1080, "hz": 144}, {"width": 2560, "height": 1440, "hz": 165}, {"width": 1280, "height": 720, "hz": 60}]
    tool.fill_favorites(); pump(.1)
    btns = [w for cell in tool.fav_frame.winfo_children() for w in cell.winfo_children() if isinstance(w, tk.Button)]
    main = [b for b in btns if "Hz" in b.cget("text")]
    check(f"{key}: favourite buttons use the theme button colour (or accent for the one in use)",
          len(main) == 3 and all(str(b.cget("bg")).lower() in (pal["button"].lower(), pal["accent"].lower()) for b in main), [b.cget("bg") for b in main])
    cur = [b for b in main if "1920" in b.cget("text")][0]
    check(f"{key}: the one in use stands out", str(cur.cget("bg")).lower() == pal["accent"].lower() and cur.cget("relief") == "flat")
    x = [b for b in btns if b.cget("text") == "✕"]
    check(f"{key}: remove buttons themed", all(str(b.cget("bg")).lower() == pal["button"].lower() for b in x))
    check(f"{key}: cells sit on the card colour", all(str(cell.cget("bg")).lower() == pal["surface"].lower() for cell in tool.fav_frame.winfo_children()) and str(tool.fav_frame.cget("bg")).lower() == pal["surface"].lower())
tool.favorites = []; tool.fill_favorites(); pump(.1)
lab = tool.fav_frame.winfo_children()[0]
check("empty message themed", str(lab.cget("bg")).lower() == theme.LAST_PAL["surface"].lower())
theme.apply_theme_tree(tool, theme.PALETTES["dark"]); tool.favorites = [{"width": 1920, "height": 1080, "hz": 144}]; tool.fill_favorites(); pump(.2)
if os.environ.get("SHOT"):
    from PIL import ImageGrab; ImageGrab.grab(bbox=(0, 0, 800, 700)).save("/tmp/dm_theme.png")
print("\nALL OK" if not fails else "\nFAILS: %s" % fails)
