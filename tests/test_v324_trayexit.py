import os, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import launcher, killswitch as ks, system
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("800x600+0+0")
app = launcher.Launcher(root)
for _ in range(10): root.update(); time.sleep(.02)
hid = []
class FakeIcon:
    def stop(self): hid.append("stopped")
app.tray.icon = FakeIcon()
child = tk.Toplevel(root); child.update(); child.destroy(); root.update()
check("a child window closing leaves the icon alone", not hid and app.tray.icon is not None)
root.destroy()
check("the window destroyed in any way: the tray icon is stopped", hid == ["stopped"] and app.tray.icon is None, hid)
# hide twice is harmless, and a stop that fails does not raise
app.tray.hide()
class Bad:
    def stop(self): raise RuntimeError("x")
app.tray.icon = Bad(); app.tray.hide()
check("hide is safe to repeat", app.tray.icon is None)
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
