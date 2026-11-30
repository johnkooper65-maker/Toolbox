"""V28: right-click menu on by default + new entries (video trimmer, MP3 player, soundboard, compress)."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import Image
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import winintegration as wi, system, launcher
exec(open("test_v26_winint.py").read().split("w = FakeW()")[0].split("class Key:")[1].join(["class Key:", ""]))
store = {}
get = lambda k, d=False: store.get(k, d); put = lambda k, v: store.__setitem__(k, v)
w = FakeW()
check("first run installs it", wi.ensure_default(get, put, w, lambda: None) == "installed" and wi.context_menu_state(w) == "on" and store["context_menu_default_done"])
check("already on: nothing to do", wi.ensure_default(get, put, w, lambda: None) == "skipped")
w.keys["software\\classes\\systemfileassociations\\.png\\shell\\toolbox\\shell\\02converter\\command"][""] = "old"
check("an older copy of the menu is brought up to date", wi.ensure_default(get, put, w, lambda: None) == "refreshed" and wi.context_menu_state(w) == "on")
wi.remove_context_menu(w, lambda: None)
check("removed another way: not forced back", wi.ensure_default(get, put, w, lambda: None) == "skipped" and wi.context_menu_state(w) == "off")
store.clear(); store["context_menu_off"] = True
check("switched off in Settings: never again", wi.ensure_default(get, put, w, lambda: None) == "skipped" and wi.context_menu_state(w) == "off")
check("not on Windows: skipped", wi.ensure_default(get, put) == "skipped" if not wi.IS_WIN else True)

# settings switch remembers the choice
from toolbox_app import settings as st
class FakeInt:
    calls = []
    IS_WIN = True
    system = system
    @staticmethod
    def context_menu_state(): return "on"
    @staticmethod
    def install_context_menu(): FakeInt.calls.append("install")
    @staticmethod
    def remove_context_menu(): FakeInt.calls.append("remove")
    @staticmethod
    def pdf_state(): return "none"
root = tk.Tk(); root.geometry("1000x900")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
page = st.SettingsPage if hasattr(st, "SettingsPage") else None
sp = [getattr(st, n) for n in dir(st) if n.lower().startswith("settings") and isinstance(getattr(st, n), type)]
# use the same hook the existing settings test uses
cls = [c for c in sp if hasattr(c, "set_context_menu")][0]
cls.winint = FakeInt
obj = cls.__new__(cls); obj.win_say = lambda t: None; obj._set_switch = lambda *a: None; obj.ctx_switch = None
obj.set_context_menu(False); check("switching it off in Settings is remembered", system.get_setting("context_menu_off", False) is True and FakeInt.calls[-1] == "remove")
obj.set_context_menu(True); check("switching it on again clears that", system.get_setting("context_menu_off", True) is False and FakeInt.calls[-1] == "install")

# tools take the files
from toolbox_app.registry import TOOLS
by = {e.get("id", e["name"]): e for e in TOOLS}
def make(eid):
    t = by[eid]["cls"](root, lambda: None); t.pack(fill="both", expand=True); pump(.5); return t
png = os.path.join(home, "pic.png"); Image.new("RGB", (40, 30), "red").save(png)
zipf = os.path.join(home, "notes.txt"); open(zipf, "w").write("hello")
t = make("AI Upscaler")
check("compress tab takes a picture", t.open_file_in_tab(png, "compress") and t.compress_tab.kind() == "pictures"
      and [str(i["path"]) for i in t.compress_tab.items] == [png] and t.nb.select() == str(t.compress_tab))
t.compress_tab.items.clear()
gif = os.path.join(home, "a.gif"); Image.new("RGB", (8, 8), "red").save(gif)
check("a gif switches it to GIF/MP4 mode", t.open_file_in_tab(gif, "compress") and t.compress_tab.kind() == "media")
check("any other file is packed into an archive", t.open_file_in_tab(zipf, "compress") and t.compress_tab.kind() == "archive")
t.destroy()
t = make("Soundboard")
jobs = []; t.start_adding = lambda j: jobs.append(j)
check("soundboard adds the file as a sound", t.open_file(png) and jobs == [[("file", png)]])
t.destroy()
t = make("MP3 Player")
got = []; t.receive_files = lambda p: (got.append(p), True)[1]
check("MP3 player takes songs", t.open_file(os.path.join(home, "x.mp3")) and got == [[os.path.join(home, "x.mp3")]])
check("and refuses a picture", t.open_file(png) is False)
t.destroy()
# launcher: "Tool#tab"
app = launcher.Launcher(root); pump(.5)
check("launcher opens a tool on its tab", app.open_file_in_tool("AI Upscaler#compress", png) is True and app.tool.nb.select() == str(app.tool.compress_tab))
check("and the compress list has the file", [str(i["path"]) for i in app.tool.compress_tab.items][-1:] == [png])
app.tool_back() if hasattr(app, "tool_back") else None
check("ensure_context_menu never raises", app.ensure_context_menu() in ("skipped", "installed", "refreshed"))
root.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
