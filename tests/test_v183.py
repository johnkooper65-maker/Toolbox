import os, sys, tempfile, time, json, types, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, system, intro, jingle_data, clock, killswitch as ks, settings, about
from toolbox_app.core import load_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
log = []
messagebox.showinfo = lambda *a, **k: log.append(("info", a))
messagebox.askyesno = lambda *a, **k: (log.append(("yn", a)), state["yn"])[1]
state = {"yn": True}
ks.check_async = lambda *a, **k: None

root = tk.Tk(); root.geometry("900x800+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def find(w, cls, text=None):
    out = []
    for c in w.winfo_children():
        if isinstance(c, cls) and (text is None or str(c.cget("text")) == text): out.append(c)
        out += find(c, cls, text)
    return out
pump(.5)
check("version 18.3", bool(__import__("re").fullmatch(r"\d+\.\d+(\.\d+)?", about.VERSION)))

# ------------------------------------------------------------------ jingle (mp3)
data = jingle_data.mp3_bytes()
check("mp3 is embedded and valid", data[:3] == b"ID3" or data[0] == 0xFF, data[:4])
_up = "/mnt/user-data/uploads/21d8a04f-samsung-tv-startup-sound.mp3"          # (the picture file only exists on the machine it was uploaded to)
if os.path.exists(_up): check("embedded mp3 is the uploaded file", data == open(_up, "rb").read())
cmds = []
intro._mci = lambda c: (cmds.append(c), (0, ""))[1]
ok = intro._play_windows()
check("windows playback opens the mp3 with MCI and plays it", ok and len(cmds) == 3 and cmds[1].startswith("open ") and ".mp3" in cmds[1]
      and "mpegvideo" in cmds[1] and cmds[2].startswith("play "), cmds)
path = cmds[1].split('"')[1]
check("the mp3 file was written for MCI", open(path, "rb").read() == data)
cmds.clear(); intro._mci = lambda c: (cmds.append(c), (263, "") if c.startswith("open") else (0, ""))[1]
check("failed MCI open reports False (falls back to the chime)", intro._play_windows() is False)

# ------------------------------------------------------------------ age double check
asked = []
def fake_age(parent, apply_theme=None):
    asked.append(1); return state["age"]
settings.confirm_age = fake_age
app.open_settings(); pump(.4)
sw = app.settings_win if hasattr(app, "settings_win") else None
win = [v for v in vars(app).values() if isinstance(v, settings.SettingsWindow)]
sett = win[0] if win else None
check("settings window found", sett is not None)
sett.show_page("content"); pump(.2)
state["age"] = False
sett.adult.toggle(); pump(.3)
check("saying no keeps 18+ off and puts the switch back", not system.get_setting("adult_content", False) and sett.adult.on is False and asked == [1])
state["age"] = True
sett.adult.toggle(); pump(.3)
check("saying yes switches 18+ on", system.get_setting("adult_content") is True and sett.adult.on is True and len(asked) == 2)
sett.adult.toggle(); pump(.3)
check("switching off needs no question", system.get_setting("adult_content") is False and len(asked) == 2)
# the real dialog
settings.confirm_age = None
import importlib; importlib.reload(settings)
res = {}
def click(label):
    for t in root.winfo_children():
        if isinstance(t, tk.Toplevel) and t.title() == "Age check":
            lab = [l for l in find(t, tk.Label)][0]
            res["text"] = lab.cget("text")
            [b for b in find(t, tk.Button, label)][0].invoke(); return
    res["missing"] = True
root.after(300, lambda: click("No")); r = settings.confirm_age(root); pump(.1)
check("real age window: asks the exact question, No -> False", r is False and res.get("text") == "The tools locked behind this switch are only meant for people of age. Are you 18 years or older?", res)
root.after(300, lambda: click("Yes")); r = settings.confirm_age(root); pump(.1)
check("real age window: Yes -> True", r is True)
def close_x():
    for t in root.winfo_children():
        if isinstance(t, tk.Toplevel) and t.title() == "Age check": t.destroy(); return
root.after(300, close_x); check("closing the age window counts as No", settings.confirm_age(root) is False)
sett.dlg.destroy(); pump(.1)

# ------------------------------------------------------------------ clock
t = time.struct_time((2026, 11, 25, 14, 5, 9, 2, 329, 0)); t2 = time.struct_time((2026, 11, 25, 0, 5, 9, 2, 329, 0)); t3 = time.struct_time((2026, 11, 25, 15, 7, 1, 2, 329, 0))
cfg = dict(clock.DEFAULTS)
check("24h with seconds", clock.format_time(t, cfg) == "14:05:09")
check("no seconds", clock.format_time(t, dict(cfg, seconds=False)) == "14:05")
check("12h midnight / afternoon", clock.format_time(t2, dict(cfg, h24=False)) == "12:05:09 AM" and clock.format_time(t3, dict(cfg, h24=False, seconds=False)) == "3:07 PM")
check("broken config falls back to defaults", (system.get_setting("x") or True) and clock.load_cfg() == clock.DEFAULTS)
from toolbox_app.core import save_config
save_config({"clock": {"size": "huge", "color": "red", "family": 5, "bold": 1}}); l = clock.load_cfg()
check("bad values are repaired", l["size"] == 14 and l["color"] == "" and l["family"] == "Segoe UI" and l["bold"] is True, l)
save_config({"clock": {}})
app.show_menu(); pump(.5)
c = app.clock_box
bar = c.master
check("clock exists in the header", c.winfo_exists() and c.winfo_manager() == "pack")
c = app.clock_label
vl, tb = app.version_label, app._tutorial_btn
bx = app.clock_box
check("clock sits between the version number and Build a tool", vl.winfo_x() + vl.winfo_width() <= bx.winfo_x() and bx.winfo_x() + bx.winfo_width() <= tb.winfo_x(), (vl.winfo_x() + vl.winfo_width(), bx.winfo_x(), bx.winfo_width(), tb.winfo_x()))
shown_now = c.cget("text"); real = clock.format_time(time.localtime(), clock.load_cfg())
check("clock shows the machine's local time", shown_now[:5] == real[:5] or abs(int(shown_now[3:5]) - int(real[3:5])) in (0, 1, 59), (shown_now, real))
first = c.cget("text"); pump(2.2)
check("clock ticks", c.cget("text") != first)
os.system("import -window root /home/claude/t/v183_header.png")
# appearance settings
app.open_settings(); pump(.4)
sett = [v for v in vars(app).values() if isinstance(v, settings.SettingsWindow)][0]
sett.show_page("appearance"); pump(.2)
sett.clock_font.set("Courier New"); sett.clock_font.event_generate("<<ComboboxSelected>>"); pump(.2)
c = app.clock_label
check("font setting applies + is saved", c.cget("font").startswith("{Courier New}") or "Courier New" in str(c.cget("font")), c.cget("font"))
check("saved in config", load_config()["clock"]["family"] == "Courier New")
sett.clock_bold.invoke(); sett.clock_italic.invoke(); pump(.2)
import tkinter.font as tkfont
a = tkfont.Font(root=root, font=c.cget("font")).actual()
check("bold + italic apply", a["weight"] == "bold" and a["slant"] == "italic", a)
sett.set_clock(color="#ff0000"); pump(.2)
check("colour applies and survives a theme repaint", str(c.cget("fg")) == "#ff0000"); app.set_look(mode="light"); pump(.2); app.set_look(mode="dark"); pump(.2)
check("colour kept after dark/light switch", str(app.clock_label.cget("fg")) == "#ff0000")
sett.clock_size.set(30); pump(.3)
a = tkfont.Font(root=root, font=app.clock_label.cget("font")).actual()
check("size slider applies", load_config()["clock"]["size"] == 30 and abs(a["size"]) in (30,) , (a["size"], load_config()["clock"]))
sett.set_clock(seconds=False, h24=False); pump(.2)
check("seconds / 12h options", "M" in app.clock_label.cget("text") and app.clock_label.cget("text").count(":") == 1, app.clock_label.cget("text"))
sett.set_clock(show=False); pump(.2)
check("clock can be hidden", not app.clock_box.winfo_manager())
sett.set_clock(show=True); pump(.2)
check("and shown again", app.clock_box.winfo_manager() == "pack")
os.system("import -window root /home/claude/t/v183_settings.png")
app.settings_win = None
sett.dlg.destroy(); pump(.1)
app.show_menu(); pump(.3)
check("clock settings survive the menu being rebuilt", app.clock_label.cget("fg") == "#ff0000" and "M" in app.clock_label.cget("text"))
save_config({"clock": clock.DEFAULTS}); app.show_menu(); pump(.3)

def dbl(w):
    for _ in range(2):
        w.event_generate('<ButtonPress-1>'); w.event_generate('<ButtonRelease-1>')
# ------------------------------------------------------------------ stopwatch
w = clock.Stopwatch(clock=lambda: tm[0]); tm = [100.0]
check("stopwatch starts stopped at 0", not w.running and w.elapsed() == 0)
tm[0] = 105; check("does not run by itself", w.elapsed() == 0)
w.toggle(); tm[0] = 107.5; check("click starts", w.running and abs(w.elapsed() - 2.5) < 1e-9)
w.toggle(); tm[0] = 200; check("click stops and freezes", not w.running and abs(w.elapsed() - 2.5) < 1e-9)
w.toggle(); tm[0] = 201; check("click continues", abs(w.elapsed() - 3.5) < 1e-9)
check("text format", clock.stopwatch_text(0) == "00:00.00" and clock.stopwatch_text(75.5) == "01:15.50" and clock.stopwatch_text(3725.25) == "1:02:05.25")
c = app.clock_label
dbl(c); pump(.4)
sw = app._stopwatch
check("double-click opens the stopwatch window", sw.alive() and sw.win.title() == "Stopwatch")
check("it shows 00:00.00 and is NOT running", sw.face.cget("text") == "00:00.00" and not sw.watch.running)
pump(.6); check("still 0 after waiting (waits for a click)", sw.face.cget("text") == "00:00.00")
sw.face.event_generate("<Button-1>"); pump(.7)
check("click starts it", sw.watch.running and sw.face.cget("text") != "00:00.00", sw.face.cget("text"))
sw.face.event_generate("<Button-1>"); pump(.1); frozen = sw.face.cget("text"); pump(.5)
check("click stops it", not sw.watch.running and sw.face.cget("text") == frozen)
dbl(c); pump(.2)
check("double-click again just brings the same window forward", app._stopwatch is sw)
sw.close(); pump(.2)
check("closed", not sw.alive())
dbl(c); pump(.3)
check("reopening gives a fresh stopwatch at zero", app._stopwatch is not sw and app._stopwatch.face.cget("text") == "00:00.00" and not app._stopwatch.watch.running)
os.system("import -window root /home/claude/t/v183_stopwatch.png")
app._stopwatch.close(); pump(.1)

# ------------------------------------------------------------------ whole-program killswitch
check("'*' is a valid switch key", ks.normalise({"disabled": {"*": "Down for maintenance"}}) == {"*": "Down for maintenance"})
check("whole_program_off", ks.whole_program_off({"*": "why"}) == "why" and ks.whole_program_off({"*": ""}) == "" and ks.whole_program_off({"a": "b"}) is None and ks.whole_program_off({}) is None)
check("closed text", ks.closed_text("").startswith("Toolbox has been switched off") and ks.closed_text("because").endswith("because"))
# boot gate
orig = ks._check_once
ks._check_once = lambda timeout=4: {"*": "Maintenance until 5pm"}
check("boot gate: switch on -> reason", ks.boot_gate() == "Maintenance until 5pm" and ks.cached() == {"*": "Maintenance until 5pm"})
ks._check_once = lambda timeout=4: {}
check("boot gate: switch lifted -> may start (cache updated)", ks.boot_gate() is None and ks.cached() == {})
def offline(timeout=4): raise ks.KillswitchError("offline")
ks._check_once = lambda timeout=4: {"*": "x"}; ks.boot_gate()
ks._check_once = offline
check("boot gate offline keeps the last known state (still off)", ks.boot_gate() == "x")
ks._check_once = lambda timeout=4: {}; ks.boot_gate(); ks._check_once = offline
check("boot gate offline and nothing known -> may start", ks.boot_gate() is None)
ks._check_once = orig
# running app receives the switch
quits = []
app.quit = lambda force=False: quits.append(force)
log.clear(); app.apply_killswitch({"*": "Closed for repairs"}); pump(.1)
check("running app: shows the reason, then closes", log and log[-1][0] == "info" and "Closed for repairs" in log[-1][1][1] and "switched off" in log[-1][1][1] and quits == [True], (log, quits))
app.admin_bypass = True; quits.clear(); log.clear(); app.killed = {}
app.apply_killswitch({"*": "Closed"}); pump(.1)
check("admin's own copy is never closed", not quits and not log)
app.admin_bypass = False; app.killed = {}; app._closing_for_killswitch = False
app.apply_killswitch({}); 
# a normal tool switch still works and the menu still builds with the '*' key around
app.apply_killswitch({"Paint": "off"}); pump(.2)
check("single tool switch unaffected", app.killed == {"Paint": "off"} and not quits)
app.apply_killswitch({})
# admin window
app.admin_bypass = True
orig_fetch = ks.fetch_remote; ks.fetch_remote = lambda *a, **k: ({}, '')
adm = ks.AdminWindow(app); pump(.4)
check("admin window has the ENTIRE program row", "*" in adm.rows and any("ENTIRE" in str(cb.cget("text")) for cb in find(adm.dlg, tk.Checkbutton)))
adm.rows["*"][0].set(True); adm.rows["*"][1].set("Back at 5")
check("collect includes it", adm._collect() == {"*": "Back at 5"})
published = []
orig_pub = ks.publish; ks.publish = lambda d, tok="": published.append(d)
state["yn"] = False; log.clear(); adm.publish(); pump(.3)
check("publishing it asks to confirm; No cancels", log and log[-1][0] == "yn" and not published)
state["yn"] = True; adm.publish(); pump(.6)
check("Yes publishes", published == [{"*": "Back at 5"}], published)
check("the admin's own app stays open", not quits)
ks.publish = orig_pub; adm.dlg.destroy(); pump(.1)

# main(): closed at launch
app.destroy = None
root.destroy()
tkroots = []
real_tk = tk.Tk
launcher.system.become_only_instance = lambda **k: True
launcher.system.refresh_autostart = lambda: None
launcher.system.refresh_icon_cache_once = lambda v: None
msgs = []; messagebox.showinfo = lambda *a, **k: msgs.append(a)
built = []
real_launcher = launcher.Launcher
launcher.Launcher = lambda r: (built.append(1), real_launcher(r))[1]
ks.boot_gate = lambda timeout=4: "Shut for now"
sys.argv = ["Toolbox.exe"]
launcher.main()
check("main: switch on -> message with the reason, then closes without starting", msgs and "Shut for now" in msgs[0][1] and not built, (msgs, built))
msgs.clear(); sys.argv = ["Toolbox.exe", "--admin"]
launcher.admin_bypass_ok = lambda r: False
launcher.main()
check("--admin with the wrong password: same message", msgs and not built)
ks.boot_gate = lambda timeout=4: None
print("FAILS:", fails); sys.exit(1 if fails else 0)
