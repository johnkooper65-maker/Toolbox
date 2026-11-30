"""V31 batch A: workspace double-click + Ctrl+T, tray while unfocused, title bar colour, Steam open-now option."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import launcher, achievements as A, system, killswitch as ks
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1100x800+0+0")
app = launcher.Launcher(root)
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
pump(.8)
# ---- workspace: the double-click really opens the picker and keeps it open
app.set_layout("workspace", animate=False); pump(1.0)
v = app.workspace_view; desk = v.current.desk
root.focus_force(); pump(.2)
for t in (1000, 1100):                                   # two presses 100 ms apart = a double-click
    desk.event_generate("<ButtonPress-1>", x=300, y=300, time=t); desk.event_generate("<ButtonRelease-1>", x=300, y=300, time=t + 20)
pump(.5)
check("double-click on the desktop opens the tool list and it stays", v.picker is not None and v.picker.winfo_exists())
v.close_picker()
root.event_generate("<Control-t>"); pump(.3)
check("Ctrl+T opens it too", v.picker is not None)
v.close_picker()
t = tk.Text(root); t.place(x=0, y=0, width=10, height=10); t.focus_force(); root.update()
t.event_generate("<Control-t>"); pump(.3)
check("Ctrl+T from a text box opens it as well", v.picker is not None)
v.close_picker(); t.destroy()
app.set_layout("grid", animate=False); pump(.6)
before = app.workspace_view.picker
root.event_generate("<Control-t>"); pump(.2)
check("Ctrl+T does nothing outside the workspace", app.workspace_view is None or app.workspace_view.picker is before)
# ---- the tray icon follows focus
class FakeTray:
    def __init__(self): self.icon = None; self.log = []
    def show(self, *a, **k): self.icon = object(); self.log.append("show"); return True
    def hide(self): self.icon = None; self.log.append("hide")
    def update(self, *a, **k): pass
    def notify(self, *a, **k): pass
app.tray = FakeTray(); system.tray_available = lambda: True
app.stop_page_watch = lambda: None; app.start_page_watch = lambda: True
state = {"focus": None}
root.focus_displayof = lambda: state["focus"]
app.sync_idle_tray()
check("another program in front: the icon appears", app.tray.icon is not None and app._idle_tray)
state["focus"] = root
app.sync_idle_tray()
check("Toolbox in front again: the icon goes", app.tray.icon is None and not app._idle_tray, app.tray.log)
system.set_setting("tray_unfocused", False); state["focus"] = None
app.sync_idle_tray()
check("the setting off: no icon", app.tray.icon is None)
system.set_setting("tray_unfocused", True)
app.root.withdraw(); app.sync_idle_tray()
check("a window hidden to the tray is left to the normal tray", app.tray.icon is None)
app.root.deiconify(); pump(.2)
# ---- title bar colour
A.set_enabled(True)
check("no colour until every achievement is earned", A.caption_color() is None)
app.ach.unlock_all(); pump(.1)
check("gold when everything is earned", A.caption_color() == A.GOLD, A.caption_color())
system.set_setting(A.CAPTION_SETTING, "#3E63DD"); check("a picked colour wins", A.caption_color() == "#3E63DD")
system.set_setting(A.CAPTION_SETTING, "javascript"); check("junk falls back to gold", A.caption_color() == A.GOLD)
system.set_setting(A.CAPTION_SETTING, "")
A.set_enabled(False); check("switch off: no colour", A.caption_color() is None); A.set_enabled(True)
app.open_settings(); pump(.8)
st = app._settings; st.show_page("appearance"); pump(.3)
check("Settings > Appearance shows the colour once earned", hasattr(st, "caption_sw") and len(st.caption_sw) == len(A.CAPTION_CHOICES))
st.pick_caption("#E5484D"); check("picking saves it", system.get_setting(A.CAPTION_SETTING, "") == "#E5484D" and A.caption_color() == "#E5484D")
st.pick_caption(A.GOLD); check("gold goes back to the default", system.get_setting(A.CAPTION_SETTING, None) == "")
st.dlg.destroy()
app.ach.reset(); A.set_enabled(True)
app.open_settings(); pump(.8); st = app._settings
check("without the achievements the setting is not there", not hasattr(st, "caption_sw"))
st.dlg.destroy()
# ---- Steam random pick: open right away
from toolbox_app.registry import TOOLS
ent = next(e for e in TOOLS if (e.get("id") or e["name"]) == "Steam Wishlist Prices")
app.open_entry(ent); pump(.8)
tool = app.tool
tab = getattr(tool, "picker", None) or next((w for w in tool.winfo_children()), None)
def find(w, cls_name):
    out = []
    for c in w.winfo_children():
        if c.__class__.__name__ == cls_name: out.append(c)
        out += find(c, cls_name)
    return out
pick = next((x for x in [tool] + find(tool, "PickPanel") if hasattr(x, "open_now_var")), None)
check("the Steam random pick has the option", pick is not None)
if pick:
    pick.open_now_var.set(True); pick._save_options()
    check("it is saved", load_config().get(next(k for k in load_config() if "pick" in k.lower() and isinstance(load_config()[k], dict) and "open_now" in load_config()[k]), {}).get("open_now") is True)
    opened = []
    pick.steam_opener = lambda url: opened.append(url)
    pick.result = {"winner": 620, "source": "library"}
    pick.launch_game(); check("launching asks Steam to start the game", opened == ["steam://rungameid/620"], opened)
print("FAILS:", fails); sys.exit(1 if fails else 0)
