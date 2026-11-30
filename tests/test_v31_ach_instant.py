import os, sys, time, json, tempfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {x}"))
    if not c: fails.append(n)
from toolbox_app import achievements as A, launcher, system
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True, "settings": {"intro": False, A.SETTING: True}})
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(2.0)
calls = []
A.set_caption_color = lambda w, c: calls.append(c)
toasts = []
app.ach.announce = lambda t, x: toasts.append(t)
app.open_settings(); pump(.3)
win = app._settings
check("no bar colour card yet", getattr(win, "caption_sw", None) is None)
seen = []
A.CHANGE_LISTENERS.append(lambda: seen.append(1))
# earn all but one by hand, then the last
need = app.ach.needed()
for aid in need[:-1]:
    app.ach.award(aid, quiet=True)
check("not gold before the last", A.caption_color() is None and calls[-1] is None, calls[-3:])
n = len(calls)
app.ach.award(need[-1], quiet=True)          # no pump, no tick: must be immediate
check("last one: bar gold in the same call", len(calls) > n and calls[-1] == A.GOLD, calls[-2:])
check("settings card appears at once", getattr(win, "caption_sw", None))
check("listeners told for every award", len(seen) == len(need), (len(seen), len(need)))
# the code
app.ach.reset()
check("reset: bar back at once", calls[-1] is None)
n = len(calls); toasts.clear()
app.ach.unlock_all()
check("code: gold in the same call", len(calls) > n and calls[-1] == A.GOLD and app.ach.complete())
check("code: still no pop-up", toasts == [], toasts)
app.ach.unlock_all()
print("FAILS:", fails); os._exit(1 if fails else 0)
