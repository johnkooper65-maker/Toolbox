"""35: any arrow key on the home screen turns off type-to-search for 30 s (and the old cheat-code lock still holds)."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import launcher, killswitch as ks
from toolbox_app.core import save_config
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
app = launcher.Launcher(root); pump(1.0)
g = app.grid_widget
def key(k):
    w = root.focus_get() or root
    w.event_generate("<KeyPress>", keysym=k); pump(.04); w.event_generate("<KeyRelease>", keysym=k); pump(.04)
def reset():
    g.canvas.focus_force(); pump(.1)
    try: g.search_var.set("")
    except Exception: pass
    app.search_lock_until = 0.0
    app.secrets.konami.keys = []
reset(); key("m")
check("typing a letter starts the search as before", g.search_text() == "m", g.search_text())
reset(); key("Up"); key("m")
check("after an arrow key a letter does not start a search", g.search_text() == "", g.search_text())
check("... nor the next ones", (key("o"), key("z"), g.search_text() == "")[2])
for k in ("Down", "Left", "Right"):
    reset(); key(k); key("m"); check(k + " locks it too", g.search_text() == "")
reset(); key("Up")
real = time.time
launcher.time.time = lambda: real() + 29; key("m"); check("still locked after 29 s", g.search_text() == "")
launcher.time.time = lambda: real() + 31; key("m"); check("typing starts a search again after 30 s", g.search_text() == "m", g.search_text())
launcher.time.time = real
# the cheat code still goes through (the lock does not stop the code itself)
reset()
for k in ["Up", "Up", "Down", "Down", "Left", "Right", "Left", "Right"]: key(k)
check("the cheat code only counts inside the Mini arcade (nothing armed in the menu)", not app.secrets.konami.armed())
key("b"); check("B does not start a search", g.search_text() == "")
# arrow keys inside a tool do nothing to the lock
app.search_lock_until = 0.0
print("FAILS:", fails)
