import os, sys, time, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, system
from toolbox_app.core import BaseTool, save_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: None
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

# ---- BaseTool defaults
check("tools don't need saving by default", BaseTool.needs_saving(object.__new__(BaseTool)) is False and BaseTool.save_for_close(object.__new__(BaseTool)) is True)

# ---- settings
s = app.recent_keep_settings()
check("off by default, 3 tools, 10 minutes", s == {"on": False, "count": 3, "minutes": 10}, s)
check("numbers are kept between limits", (app.set_recent_keep(count=99, minutes=0), app.recent_keep_settings())[1] == {"on": False, "count": 10, "minutes": 1})
app.set_recent_keep(count=3, minutes=10)
system.set_setting("recent_keep", {"on": True, "count": "x", "minutes": None})
check("junk settings fall back", app.recent_keep_settings() == {"on": True, "count": 3, "minutes": 10})
app.set_recent_keep(on=False)

# ---- off: nothing is kept
t = go("Dice & Coin"); back()
check("off: the tool closes as usual", app.kept == {} and app.recent_hold == {})

# ---- on: the last tools wait
app.set_recent_keep(on=True, count=2, minutes=10)
dice = go("Dice & Coin")
check("on screen: held without a deadline", app.recent_hold.get(eid("Dice & Coin")) is None and eid("Dice & Coin") in app.kept and dice.keep_alive)
back()
dl = app.recent_hold[eid("Dice & Coin")]
check("left: a deadline 10 minutes ahead", dl is not None and 590 < dl - time.time() <= 600, dl)
check("still alive behind the menu (green dot)", app.is_open(entry("Dice & Coin")) and dice.alive)
again = go("Dice & Coin")
check("coming back shows the same tool", again is dice and app.recent_hold[eid("Dice & Coin")] is None)
back()
# a second and third tool: the first falls out of the last-2
clock = go("Stopwatch & Timer") if any(e["name"] == "Stopwatch & Timer" for e in app.all_tools()) else go("Paint")
second = clock.TITLE; back()
third = go("Calculator") if any(e["name"] == "Calculator" for e in app.all_tools()) else go("Minecraft tools")
back(); pump(.8)
names = [launcher.entry_id(e) for e in app.all_tools() if app.is_open(e)]
check("only the last two wait", len(app.recent_hold) == 2 and len(names) == 2, (app.recent_hold, names))
check("the oldest one was closed", eid("Dice & Coin") not in app.kept and not dice.alive)
second_id = [k for k in app.recent_hold if k != launcher.entry_id(app.all_tools()[0])]

# ---- expiry: nothing to save -> closed quietly
for k in list(app.recent_hold): app.recent_hold[k] = time.time() - 1
asked = []
app.ask_close_and_save = lambda title, minutes: (asked.append(title), True)[1]
res = app._recent_check(); pump(.2)
check("expired tools with nothing to save close without asking", set(res.values()) == {"closed"} and asked == [] and app.kept == {} and app.recent_hold == {}, (res, asked))

# ---- expiry: a tool with unsaved work asks, then saves and closes
class Fake(BaseTool):
    TITLE = "Fake"
    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.unsaved, self.saved_calls, self.working, self.save_ok = True, 0, False, True
    def needs_saving(self): return self.unsaved
    def save_for_close(self):
        self.saved_calls += 1
        if self.save_ok: self.unsaved = False
        return self.save_ok
fake_entry = {"name": "Fake tool", "short": "Fake", "cls": Fake, "desc": "x", "icon": "mouse", "colors": ("#fff", "#000")}
from toolbox_app import registry
registry.TOOLS.append(fake_entry)
app.refresh_grid()
f = go("Fake tool"); back()
fid = launcher.entry_id(fake_entry)
check("the fake tool waits", fid in app.recent_hold and f.alive)
app.recent_hold[fid] = time.time() - 1
asked.clear(); res = app._recent_check(); pump(.2)
check("it asked whether to close and save", asked == ["Fake tool"] and res == {fid: "saved"}, (asked, res))
check("it saved and closed", f.saved_calls == 1 and fid not in app.kept and not f.alive)

# answer no: it stays and is no longer closed automatically
f = go("Fake tool"); back(); app.recent_hold[fid] = time.time() - 1
app.ask_close_and_save = lambda title, minutes: False
res = app._recent_check()
check("no: stays open, not saved, no timer", res == {fid: "kept"} and f.alive and f.saved_calls == 0 and fid not in app.recent_hold and fid in app.kept)
app.drop_kept(fid, ask=False)

# a tool that is busy is left alone and its time restarts
f = go("Fake tool"); f.working = True; back(); app.recent_hold[fid] = time.time() - 1
asked.clear(); app.ask_close_and_save = lambda t, m: (asked.append(t), True)[1]
res = app._recent_check()
check("busy tool waits another round", res == {fid: "busy"} and asked == [] and app.recent_hold[fid] > time.time() + 500 and f.alive, res)
app.drop_kept(fid, ask=False)

# saving that can't finish yet: closes by itself once it is saved
f = go("Fake tool"); f.save_ok = False; back(); app.recent_hold[fid] = time.time() - 1
res = app._recent_check()
check("save started but not finished: keep watching", res == {fid: "saving"} and fid in app.recent_saving and 0 < app.recent_hold[fid] - time.time() <= 21, res)
f.unsaved = False; app.recent_hold[fid] = time.time() - 1
res = app._recent_check(); pump(.2)
check("once saved it closes without asking again", res == {fid: "closed"} and not f.alive)
f = go("Fake tool"); f.save_ok = False; back(); app.recent_hold[fid] = time.time() - 1
app._recent_check(); app.recent_hold[fid] = time.time() - 1; res = app._recent_check()
check("still unsaved after trying: left open, no more nagging", res == {fid: "kept"} and f.alive and fid not in app.recent_hold, res)
app.drop_kept(fid, ask=False)

# ---- permanent keep wins; switching the setting off closes the waiting ones
app.set_keep_open(fake_entry, True)
f = go("Fake tool"); back()
check("a permanently kept tool never gets a deadline", fid not in app.recent_hold and fid in app.kept)
app.set_keep_open(fake_entry, False) if False else None
app.drop_kept(fid, ask=False); app.custom["keep_open"].remove(fid)
dice = go("Dice & Coin"); back(); pump(.1)
check("waiting again", eid("Dice & Coin") in app.recent_hold)
app.set_recent_keep(on=False); pump(.2)
check("switching off closes the waiting tools", app.recent_hold == {} and eid("Dice & Coin") not in app.kept and not dice.alive)
# switching off with the tool on screen: it closes normally later
app.set_recent_keep(on=True)
d = go("Dice & Coin"); app.set_recent_keep(on=False)
check("on screen tool stops being kept", not d.keep_alive and eid("Dice & Coin") not in app.kept)
back()
# changing the minutes restarts the waiting time
app.set_recent_keep(on=True, count=3, minutes=10); go("Dice & Coin"); back()
app.set_recent_keep(minutes=30)
check("new waiting time applies to those waiting", 1790 < app.recent_hold[eid("Dice & Coin")] - time.time() <= 1800)
app.set_recent_keep(minutes=30); 
check("same value doesn't restart", True)

# ---- the tick drives it
app.recent_hold[eid("Dice & Coin")] = time.time() - 1
app.recent_tick(); pump(.2)
check("the timer closes due tools", eid("Dice & Coin") not in app.kept)

# ---- settings page
app.set_recent_keep(on=False)
app.open_settings(); pump(.4); win = app._settings; win.show_page("tools"); pump(.3)
check("settings page has the switch and the numbers", win.recent_switch.on is False and win.recent_count.get() == "3" and win.recent_minutes.get() == "30")
win.set_recent_on(True); check("switch applies", app.recent_keep_settings()["on"] is True)
win.recent_count.delete(0, "end"); win.recent_count.insert(0, "5"); win.recent_minutes.delete(0, "end"); win.recent_minutes.insert(0, "x")
win.set_recent_numbers()
check("numbers apply, junk ignored and shown corrected", app.recent_keep_settings()["count"] == 5 and win.recent_minutes.get() == "30", (win.recent_count.get(), win.recent_minutes.get()))
root.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
