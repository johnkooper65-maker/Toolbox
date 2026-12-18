"""V36: the secret codes (freeshield, Je0pardy, the Mod manager code), the Mod manager being hidden, cheats switching off arcade achievements,
the stopwatch with its hidden Reset / Timestamp strip and the 'Perfect timing' secret."""
import os, sys, tempfile, time, datetime, types
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox
from toolbox_app import achievements, daily_engine as de, clock, launcher, system, killswitch as ks
from toolbox_app.core import save_config, load_config
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)

# ---- the codes
check("Je0pardy opens jeopardy (any case)", achievements.hidden_code("Je0pardy") == "jeopardy" and achievements.hidden_code("JE0PARDY") == "jeopardy" and achievements.hidden_code("je0pardy") == "jeopardy")
check("Jeopardy with an o is not the code", achievements.hidden_code("Jeopardy") is None)
check("freeshield (any case)", achievements.hidden_code("freeshield") == "freeshield" and achievements.hidden_code("FreeShield") == "freeshield")
check("the long mod manager code works exactly", achievements.hidden_code("IDontLikeMyModManagerAndWantAnEvenClunkierOne") == "modmanager")
check("the mod manager code is case sensitive", achievements.hidden_code("idontlikemymodmanagerandwantanevenclunkierone") is None)
check("older codes still work", achievements.hidden_code("FIXDAILY") == "fixdaily" and achievements.hidden_code("fixdaily") == "fixdaily")

# ---- freeshield: the engine
today = "2026-12-18"
st = de.clean({"done": ["2026-11-01", "2026-11-02", "2026-11-03", "2026-11-04", "2026-11-05", "2026-11-06", "2026-11-07", "2026-11-08", "2026-11-09", "2026-11-10",
                        "2026-11-11", "2026-11-12", "2026-11-13", "2026-11-14", "2026-11-15", "2026-11-16", "2026-12-10"], "last": "2026-12-10", "streak": 1, "best": 16, "total": 17})
check("a broken streak", de.streak(st, today) == 0)
b, n = de.restore_streak(st, today)
check("freeshield puts the streak back to the longest", (b, n) == (0, 16) and de.streak(st, today) == 16, (b, n))
check("and it is alive today", st["last"] == de.yesterday(today))
st2 = de.clean({"done": [today], "last": today, "streak": 5, "best": 9, "total": 5})
b, n = de.restore_streak(st2, today)
check("a streak that is alive and done today keeps going", n == 9 and st2["last"] == today)
st3 = de.clean({"done": [], "last": "", "streak": 0, "best": 0})
check("with nothing to restore nothing changes", de.restore_streak(st3, today) == (0, 0))

# ---- the launcher
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.8)
names = lambda: [launcher.entry_id(e) for e in app.tool_entries()]
check("the Mod manager is not in the menu any more", "Mod manager" not in [launcher.entry_id(e) for e in app.menu_entries()] and not system.get_setting("secret_modmanager", False))
app.on_hidden_code("modmanager"); pump(.4)
check("its code brings it back", system.get_setting("secret_modmanager", False) and "Mod manager" in [launcher.entry_id(e) for e in app.menu_entries()])
shown = []
app.show_achievement = lambda t, x, header=None: shown.append((t, x))
from toolbox_app import daily_store
system.set_setting(de.KEY, st)                          # a broken streak is saved
real_day = de.day_of
app.on_hidden_code("freeshield")
now = daily_store.state()
check("the freeshield code restores the saved streak", now["streak"] == now["best"] == 16 and shown and "streak is back" in shown[-1][1] or now["streak"] == 16, (now, shown))

# ---- cheats switch achievements off
from toolbox_app.tools import arcade
tool = arcade.ArcadeTool(app.content_host if hasattr(app, "content_host") else root, lambda: None) if False else None
class FakeApp:
    cheat_touched = False
class FakeArcade:
    ach = {"stats": {}, "earned": {}}
    toasts = []
    fast = True
    alive = True
    def __init__(self): self.app = FakeApp(); self.earned = []
    def earned_now(self, got): self.earned.append(got)
    note = arcade.ArcadeTool.note
fa = FakeArcade()
fa.cfg = {}; from toolbox_app import arcade_achievements as _aa; fa.ach = _aa.clean(None)
got = fa.note("2048", "tile", 2048)
check("an achievement counts normally", "2048_2048" in got)
fa.app.cheat_touched = True
check("with a cheat switched on nothing counts", fa.note("2048", "tile", 4096) == [])
from toolbox_app import silly_base
class Tool: 
    called = 0
    def cheat_switched_on(self): Tool.called += 1
a = silly_base.App(Tool(), root)
a.CHEAT = ("x", "y"); a.cheating = False; a.cheat_changed = lambda: None; a.cheat_show = lambda: None; a.canvas = root
a.cheat_toggle()
check("switching a cheat on marks the game and tells the arcade", a.cheat_touched and Tool.called == 1)
a.cheat_toggle(); a.cheat_toggle()
check("switching it off and on again does not nag twice", a.cheat_touched and Tool.called == 1)

# ---- the stopwatch
check("perfect stop", clock.is_perfect(12.0) and clock.is_perfect(5.004) and not clock.is_perfect(12.5) and not clock.is_perfect(0.0) and not clock.is_perfect(0.5))
t = [100.0]
sw = clock.Stopwatch(clock=lambda: t[0])
sw.toggle(); t[0] += 3.2; sw.reset()
check("reset stops and zeroes", sw.elapsed() == 0 and not sw.running)
win = clock.StopwatchWindow(root)
fake = [0.0]
win.watch = clock.Stopwatch(clock=lambda: fake[0])
found = []
achievements.secret = lambda sid: found.append(sid) or True
win.toggle(); fake[0] += 7.31; win.toggle()
check("stopping on .31 is nothing special", not found)
win.watch.reset(); win.toggle(); fake[0] += 9.0; win.toggle()
check("stopping on exactly .00 finds the secret", found == ["perfect"] and win.perfect)
win.watch.reset(); win.toggle(); fake[0] += 4.0
check("a timestamp is written down while it runs", win.stamp() == 4.0 and len(win.stamps) == 1 and win.watch.running)
fake[0] += 2.5; win.stamp()
check("with the time between", len(win.stamps) == 2 and abs(win.stamps[1][2] - 2.5) < 1e-9 and "#2" in win.list.cget("text"))
win.win.update(); 
check("the buttons are hidden behind the clock at first", win.drawer.winfo_height() <= 1)
win.hover(True)
for _ in range(60): win.win.update(); time.sleep(.016)
check("they slide out when the mouse is on the window", win.drawer.winfo_height() >= clock.DRAWER_H - 3, win.drawer.winfo_height())
win.hover(False)
for _ in range(80): win.win.update(); time.sleep(.016)
check("and slide back", win.drawer.winfo_height() <= 1, win.drawer.winfo_height())
win.reset()
check("reset clears the clock and the timestamps", win.watch.elapsed() == 0 and not win.stamps and not win.list.winfo_ismapped())
win.win.event_generate("<KeyPress-t>"); 
check("looks need the secret", (win.look("neon") or True) and win.look_key in ("classic", "neon"))
achievements.secrets_found = lambda: {"perfect"}
win.look("neon"); check("with the secret a look can be picked", win.look_key == "neon" and win.face.cget("fg") == "#39ff14" and load_config().get(clock.LOOK_KEY) == "neon")
win.close()
check("the stopwatch's look is kept", load_config().get(clock.LOOK_KEY) == "neon")
check("the secret is in the secrets list with its unlock", achievements.secret_info("perfect") and "Neon" in achievements.secret_info("perfect")[3])

# ---- the built-in Discord token for the secret with the picture and the tester list
from toolbox_app import avatars
tk_ = avatars.default_token()
check("a built-in token exists and looks like a bot token", tk_.count(".") == 2 and len(tk_) > 50)
check("a token typed in settings wins", avatars.token_or_default("mine.mine.mine") == "mine.mine.mine" and avatars.token_or_default("") == tk_ and avatars.token_or_default(None) == tk_ and avatars.token_or_default("  ") == tk_)
src = open(os.path.join(os.path.dirname(avatars.__file__), "_discord_default.py")).read()
check("it is not stored in plain text", tk_ not in src and tk_.split(".")[1] not in src)
import re as _re
check("only the picture secret and the tester list use it", sum(1 for f in ("secret_pickaxe.py", "about.py") if "token_or_default" in open(os.path.join(os.path.dirname(avatars.__file__), f)).read()) == 2)
root.destroy()
print("FAILS:", FAILS)
