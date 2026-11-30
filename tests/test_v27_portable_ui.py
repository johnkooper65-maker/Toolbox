import os, sys, time, tempfile, json
T = tempfile.mkdtemp()
home = os.path.join(T, "home"); os.makedirs(home)
base = os.path.join(T, "usb"); os.makedirs(base)
os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; os.environ["TOOLBOX_PORTABLE_DIR"] = base
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, portable as pt, core
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
shown = []
messagebox.showinfo = lambda *a, **k: shown.append(a)
messagebox.showerror = lambda *a, **k: shown.append(a)
messagebox.showwarning = lambda *a, **k: shown.append(a)
save_config({"keys_prompt_done": True, "settings": {"intro": False}, "theme_x": "dark"})
(core.DATA_DIR).mkdir(parents=True, exist_ok=True)
(core.DATA_DIR / "mine.txt").write_text("regular")
check("starts in the user folder", not core.PORTABLE and str(core.DATA_DIR).startswith(home))
root = tk.Tk(); root.geometry("1100x850+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.5)
app.open_settings(); pump(.4); win = app._settings; win.show_page("data"); pump(.3)
check("switch is off", win.portable_sw.on is False)
check("restart button hidden", not win.portable_restart.winfo_ismapped())
win.portable_sw.toggle(); pump(.3)
pdata, pcfg = pt.portable_paths(base)
check("switching on copied the data", (pdata / "mine.txt").read_text() == "regular" and pcfg.exists())
check("flag written", pt.flag_on(base))
check("user folder untouched", (core.DATA_DIR / "mine.txt").exists())
check("message says copied", "Portable mode is on" in win.portable_msg.cget("text") and "Copied" in win.portable_msg.cget("text"), win.portable_msg.cget("text"))
check("restart is offered", win.portable_restart.winfo_ismapped() and "Restart Toolbox" in win.portable_msg.cget("text"))
# something changes in this regular run after the switch
time.sleep(1.1)
(core.DATA_DIR / "late.txt").write_text("late")
# simulate the restart into portable: quit runs the closing sync
restarted = []
orig = app.quit
app.restart_app.__func__  # exists
app.quit()
pump(.2)
check("closing copies the last changes", (pdata / "late.txt").exists())
try:
    root.winfo_exists(); alive = True
except tk.TclError:
    alive = False
check("window closed", not alive)
print("ALL OK" if not fails else "FAILS: %s" % fails)
