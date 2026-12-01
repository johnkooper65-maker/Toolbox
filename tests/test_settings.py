import os, sys, types, tempfile, json, time, pathlib, subprocess
home = tempfile.mkdtemp()
os.environ["HOME"] = home
os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")

# --- fake pystray + winreg
class FakeIcon:
    instances = []
    def __init__(self, name, image, title, menu): self.running = False; FakeIcon.instances.append(self); self.menu = menu
    def run_detached(self): self.running = True
    def stop(self): self.running = False
pystray = types.ModuleType("pystray")
pystray.Icon = FakeIcon
class _Menu(tuple):
    SEPARATOR = object()
    def __new__(cls, *items): return tuple.__new__(cls, items)
pystray.Menu = _Menu
pystray.MenuItem = lambda text, cb, default=False, enabled=True: (text, cb)
import importlib.machinery
pystray.__spec__ = importlib.machinery.ModuleSpec("pystray", None)
sys.modules["pystray"] = pystray

store = {}
winreg = types.ModuleType("winreg")
winreg.HKEY_CURRENT_USER = 1; winreg.REG_SZ = 1; winreg.REG_BINARY = 3; winreg.KEY_SET_VALUE = 2
class K:
    def __init__(s, path): s.path = path
    def __enter__(s): return s
    def __exit__(s, *a): pass
def OpenKey(root, path, res=0, acc=0): 
    if path not in store: raise OSError("nokey")
    return K(path)
def CreateKey(root, path): store.setdefault(path, {}); return K(path)
def SetValueEx(k, name, r, t, v): store[k.path][name] = v
def QueryValueEx(k, name):
    if name not in store[k.path]: raise OSError("noval")
    return store[k.path][name], 1
def DeleteValue(k, name):
    if name not in store[k.path]: raise OSError("noval")
    del store[k.path][name]
for f in (OpenKey, CreateKey, SetValueEx, QueryValueEx, DeleteValue): setattr(winreg, f.__name__, f)
sys.modules["winreg"] = winreg

import tkinter as tk
from toolbox_app import system
system.IS_WIN = True
from toolbox_app import core
from toolbox_app.launcher import Launcher
import toolbox_app.launcher as L

root = tk.Tk()
from toolbox_app import killswitch as _ks; _ks.check_async = lambda *a, **k: None   # no live kill-switch answer may be written into the settings during the test
app = Launcher(root)
root.update()
def click3(wd):
    wd.update()
    for _ in range(3):
        wd.event_generate("<ButtonPress-1>", x=3, y=3); wd.event_generate("<ButtonRelease-1>", x=3, y=3)
def shot(name):
    root.update(); time.sleep(.2); root.update()
    subprocess.run(["import", "-window", "root", f"/home/claude/t/{name}.png"])

assert not hasattr(app, "switch")
assert app._gear.winfo_ismapped()
app._gear.invoke(); root.update()
w = app._settings
assert w.dlg.winfo_exists()
assert not system.get_autostart() and not system.get_setting("tray")
shot("settings_light")

# autostart toggle
w.auto.toggle(); root.update()
assert system.get_autostart(); print("run key:", store)
assert "--autostart" in list(store.values())[0]["Toolbox"]
w.auto.toggle(); root.update(); assert not system.get_autostart()
# tray toggle
w.tray.toggle(); assert system.get_setting("tray") is True
# dark + scheme + accent
assert app.mode == "dark"      # dark is the default now
w.dark.toggle(); root.update(); assert app.mode == "light"; w.dark.toggle(); root.update(); assert app.mode == "dark"
w.pick_scheme("Ocean"); w.pick_accent("Purple"); root.update()
cfg = json.load(open(core.CONFIG_PATH)); print(cfg)
assert cfg["theme"] == "dark" and cfg["scheme"] == "Ocean" and cfg["accent"] == "#7c3aed"
assert app.root.cget("bg") == app.pal["bg"]
assert w.dlg.cget("bg") == app.pal["bg"]
shot("settings_dark_ocean")
# triple click version in settings -> testers
w.show_page('updates'); root.update(); click3(w.version)
root.update(); assert app._testers.winfo_exists(); print("testers parent:", app._testers.master)
shot("settings_testers")
app._testers.destroy(); root.update()
# main version label triple click still works
w.close(); root.update()
click3(app.version_label)
root.update(); assert app._testers.winfo_exists(); app._testers.destroy()

# tray on close
app.on_close(); root.update()
assert root.state() == "withdrawn" and FakeIcon.instances[-1].running
system.requests.put("show"); app.poll_requests(); root.update()
assert root.state() == "normal" and not FakeIcon.instances[-1].running
# tray off -> close quits
system.set_setting("tray", False)
# clear user data: set up fake data
(core.DATA_DIR / "icons").mkdir(parents=True, exist_ok=True)
(core.DATA_DIR / "icons" / "a.png").write_bytes(b"x")
app.custom["names"]["x"] = "Foo"; app._save_custom(); core.save_config({"discord_token": "abc"})
app.custom["favorites"] = ["youtube"]
# cancelled at first confirm
from tkinter import messagebox
messagebox.askyesno = lambda *a, **k: False
app.open_settings(); root.update(); w = app._settings
w.clear_data(); assert core.DATA_DIR.exists() and "discord_token" in json.load(open(core.CONFIG_PATH))
# confirmed first, cancelled second
messagebox.askyesno = lambda *a, **k: True
w._type_delete = lambda: False
w.clear_data(); assert core.DATA_DIR.exists()
# real second dialog: type wrong then right
w2 = app._settings
def drive():
    d = [c for c in w2.dlg.winfo_children() if isinstance(c, tk.Toplevel)][0]
    ent = [c for c in d.winfo_children()[0].winfo_children() if isinstance(c, tk.Entry)][0]
    btns = [c for c in d.winfo_children()[0].winfo_children()[-1].winfo_children() if isinstance(c, tk.Button)]
    confirm = [b for b in btns if "Delete" in b.cget("text")][0]
    ent.insert(0, "delete"); root.update(); assert str(confirm.cget("state")) == "disabled"
    shot("delete_dialog")
    ent.delete(0, "end"); ent.insert(0, "DELETE"); root.update(); assert str(confirm.cget("state")) == "normal"
    confirm.invoke()
del w._type_delete
messagebox.showinfo = lambda *a, **k: None
root.after(300, drive)
w2.clear_data(); root.update()
cfg = json.load(open(core.CONFIG_PATH)); print("after wipe:", cfg, core.DATA_DIR.exists())
assert set(cfg) == {"settings"} and not core.DATA_DIR.exists()
assert app.mode == "dark" and app.custom["favorites"] == []
shot("after_wipe")
# on_close with tray off quits
app.on_close()
try: root.winfo_exists(); print("root alive?")
except tk.TclError: print("root destroyed OK")
print("ALL OK")
