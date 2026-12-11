"""35: the search bar and + stay above a taskbar that slides over the bottom of the window."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import taskbar as tb
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
SCREEN = (0, 0, 1920, 1080)
bar = (3, (0, 1040, 1920, 1080))                       # a normal taskbar, 40 px, at the bottom
check("a maximised window above a normal taskbar: nothing to lift", tb.lift((0, 0, 1920, 1040), bar) == 0)
check("a full-screen window under an auto-hiding taskbar (only a sliver is there): lifted by its thickness", 40 <= tb.lift((0, 0, 1920, 1080), (3, (0, 1078, 1920, 1080)), True) <= 64, tb.lift((0, 0, 1920, 1080), (3, (0, 1078, 1920, 1080)), True))
check("the same at 200% scaling is lifted more", tb.lift((0, 0, 3840, 2160), (3, (0, 2158, 3840, 2160)), True, 2.0) >= 96)
check("a window pushed 30 px into the taskbar is lifted past it", 30 <= tb.lift((0, 0, 1920, 1070), bar) <= 48, tb.lift((0, 0, 1920, 1070), bar))
check("a taller taskbar covers more", tb.lift((0, 0, 1920, 1080), (3, (0, 980, 1920, 1080))) > tb.lift((0, 0, 1920, 1080), bar))
check("a window dragged far below is lifted by no more than the limit", tb.lift((0, 900, 1920, 1900), bar) <= 40 * tb.LIMIT_THICK + tb.STEP and tb.lift((0, 900, 1920, 1900), bar) > 0, tb.lift((0, 900, 1920, 1900), bar))
check("a small window never loses more than a third of its height", tb.lift((0, 1000, 300, 1100), bar) <= 100 * 0.34 + tb.STEP, tb.lift((0, 1000, 300, 1100), bar))
check("a window on another screen is not touched", tb.lift((2000, 0, 3000, 1080), bar) == 0)
check("a taskbar at another edge does not lift the bottom", tb.lift((0, 0, 1920, 1080), (1, (0, 0, 1920, 40))) == 0 and tb.lift((0, 0, 1920, 1080), (0, (0, 0, 48, 1080))) == 0)
check("no taskbar info: nothing", tb.lift((0, 0, 10, 10), None) == 0 and tb.inset_for((0, 0, 10, 10)) == 0 and tb.read() is None)
check("the lift moves in steps", all(tb.lift((0, 0, 1920, 1040 + d), bar) % tb.STEP == 0 for d in range(0, 40)))
check("probe stand-in works", tb.inset_for((0, 0, 1920, 1080), 1.0, lambda: (3, (0, 1078, 1920, 1080), True)) > 0)

import tkinter as tk
from toolbox_app import launcher, killswitch as ks
from toolbox_app.core import save_config
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
app = launcher.Launcher(root); pump(1.0)
g = app.grid_widget; c = g.canvas
def boxes():
    pump(.4)
    g.redraw(); pump(.3)
    return g._search_box, g._plus_cur
sbox, pbox = boxes()
H = c.winfo_height()
check("without a taskbar the search bar sits at the bottom as before", sbox and sbox[3] > H - 30, (sbox, H))
app._inset = 60
sbox2, pbox2 = boxes()
check("with the taskbar over the bottom: the search bar is lifted by about that much", sbox2[3] <= H - 60 and abs((sbox[3] - sbox2[3]) - 60) <= 2, (sbox, sbox2))
if pbox2 and pbox:
    check("... and the + too", abs((pbox[3] - pbox2[3]) - 60) <= 2 or pbox2[3] <= H - 60, (pbox, pbox2))
app._inset = 10 ** 6
sbox3, _p = boxes()
check("an absurd lift is capped (the bar stays inside the window)", 0 < sbox3[1] and sbox3[3] <= H, sbox3)
app._inset = 0
sbox4, _p = boxes()
check("back to normal when the taskbar is gone", abs(sbox4[3] - sbox[3]) <= 1, (sbox4, sbox))
# the check itself, with a taskbar standing in
fake = (3, (0, 0, 10 ** 5, 10 ** 5), True)
tb.read = lambda: fake
app._check_inset(); pump(.5)
check("_check_inset lifts it when the (pretend) taskbar covers the window", app.bottom_inset() > 0, app.bottom_inset())
tb.read = lambda: None
app._check_inset(); pump(.5)
check("... and drops it again", app.bottom_inset() == 0)
print("FAILS:", fails)
