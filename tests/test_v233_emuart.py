import os, sys, tempfile
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import ImageChops
from toolbox_app.tools import emutool as et
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {extra}"))
    if not c: fails.append(n)
root = tk.Tk()
a = et._placeholder_game_art(112, "#2a3b5c", "Crash Bandicoot (Track 01)")
b = et._placeholder_game_art(112, "#2a3b5c", "Crash Bandicoot")
c = et._placeholder_game_art(112, "#2a3b5c", "Track & Field")
d = et._placeholder_game_art(112, "#2a3b5c")
e = et._placeholder_game_art(112, "#2a3b5c", "A Very Long Game Title That Needs Several Lines To Fit On A Small Tile Indeed")
for im in (a, b, c, d, e):
    check("is an image of the right size", getattr(im, "size", None) == (112, 112), getattr(im, "size", None))
check("(Track 01) isn't drawn: same picture as without", ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox() is None)
check("a name changes the picture vs the glyph", ImageChops.difference(b.convert("RGB"), d.convert("RGB")).getbbox() is not None)
check("Track & Field differs from Crash Bandicoot", ImageChops.difference(b.convert("RGB"), c.convert("RGB")).getbbox() is not None)
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S): {fails}")
