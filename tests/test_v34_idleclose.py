"""Background tools that have nothing to do close themselves after 30 minutes."""
import os, sys, time, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, system
from toolbox_app.core import save_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1100x850+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.5)
def entry(name): return next(e for e in app.all_tools() if e["name"] == name)
def eid(name): return launcher.entry_id(entry(name))
def go(name):
    app.open_entry(entry(name)); pump(.35); return app.tool
def back():
    app.tool.go_back(); pump(.25)
check("on by default, 30 minutes", app.idle_close_enabled() and launcher.IDLE_CLOSE_MINUTES == 30)
# a tool that is left running in the background without being asked to stay (a job was running when the person left)
tool = go("Dice & Coin"); tool.keep_alive = True; app.kept[eid("Dice & Coin")] = tool; back()
e = eid("Dice & Coin")
check("it is in the background", e in app.kept and tool.alive)
t0 = 1_000_000.0
check("first look: its idle time starts, nothing closes", app._idle_check(t0) == {} and e in app.idle_since)
check("after 29 minutes: still there", app._idle_check(t0 + 29 * 60) == {} and e in app.kept)
tool.is_working = lambda: True
app._idle_check(t0 + 31 * 60)
check("working: never closed, the time is forgotten", e in app.kept and e not in app.idle_since)
tool.is_working = lambda: False
app._idle_check(t0 + 32 * 60)
check("done working: the 30 minutes start again", e in app.kept and app._idle_check(t0 + 61 * 60) == {} and e in app.kept)
res = app._idle_check(t0 + 63 * 60); pump(.3)
check("after 30 idle minutes it closes", res == {e: "closed"} and e not in app.kept and not tool.alive, res)
# a tool kept for good is never closed
tool = go("Dice & Coin"); app.custom.setdefault("keep_open", []).append(e); tool.keep_alive = True; app.kept[e] = tool; back()
app._idle_check(t0); check("kept for good: never counted", e not in app.idle_since and app._idle_check(t0 + 99 * 60) == {} and e in app.kept)
app.custom["keep_open"].remove(e); app.drop_kept(e, ask=False); pump(.2)
# a tool waiting under "Recently used tools" has its own timer
app.set_recent_keep(on=True, count=3, minutes=10)
tool = go("Dice & Coin"); back()
check("recently used: handled by its own timer", e in app.recent_hold and (app._idle_check(t0), app._idle_check(t0 + 99 * 60))[1] == {} and e in app.kept)
app.set_recent_keep(on=False); app.drop_kept(e, ask=False); pump(.2)
# unsaved work asks first
tool = go("Dice & Coin"); tool.keep_alive = True; app.kept[e] = tool; back()
tool.needs_saving = lambda: True
saved = []; tool.save_for_close = lambda: (saved.append(1), True)[1]
asked = []
app.ask_close_and_save = lambda title, minutes: (asked.append(title), False)[1]
app._idle_check(t0); res = app._idle_check(t0 + 31 * 60)
check("unsaved work: asks, 'no' keeps it open and does not ask again at once", res == {e: "kept"} and asked and e in app.kept and app._idle_check(t0 + 32 * 60) == {} and len(asked) == 1)
app.ask_close_and_save = lambda title, minutes: (asked.append(title), True)[1]
res = app._idle_check(t0 + 62 * 60); pump(.3)
check("'yes': saved, then closed", res == {e: "saved"} and saved and e not in app.kept)
# switched off
tool = go("Dice & Coin"); tool.keep_alive = True; app.kept[e] = tool; back()
app.set_idle_close(False)
check("switched off: nothing closes", not app.idle_close_enabled() and app._idle_check(t0 + 999 * 60) == {} and e in app.kept and app.idle_since == {})
app.set_idle_close(True); app.drop_kept(e, ask=False)
print("ALL OK" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
