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
# the tray icon's own thread must not keep the program alive: pystray makes it a normal thread, Tray.show makes it a daemon
import types, threading
made = {}
class FakeIcon:
    def __init__(self, name, image, title, menu): made["icon"] = self; self.ran = threading.Event()
    def run_detached(self, setup=None): self._run_detached()
    def _run_detached(self): threading.Thread(target=self._run).start()        # what pystray does
    def _run(self): made["daemon"] = threading.current_thread().daemon; self.ran.set(); time.sleep(.2)
    def stop(self): pass
fake = types.ModuleType("pystray"); fake.Icon = FakeIcon
class MI:
    def __init__(self, *a, **k): pass
class Menu:
    SEPARATOR = object()
    def __init__(self, *a): pass
fake.MenuItem = MI; fake.Menu = Menu
sys.modules["pystray"] = fake
tray = system.Tray()
ok = tray.show("Toolbox", [], [])
made["icon"].ran.wait(2)
check("the tray icon's thread is a daemon", ok and made.get("daemon") is True, made)
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
