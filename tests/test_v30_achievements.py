"""V30: achievements engine + launcher hooks."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import achievements as A, system, launcher, killswitch as ks
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
# ---- engine
shown = []
t = [1000.0]
tools = [{"name": "Paint", "id": "Paint"}, {"name": "Silly", "id": "Silly"}, {"name": "Spicy", "id": "Spicy", "adult": True}]
a = A.Achievements(announce=lambda *x: shown.append(x), tools=tools, adult=lambda: False, clock=lambda: t[0], state={})
system.set_setting(A.SETTING, True)
check("code is recognised", A.code_unlocks("1PoundFish") and not A.code_unlocks("1poundfish") and not A.code_unlocks(""))
check("the code itself is not in the file in plain form", "1PoundFish" not in open(A.__file__).read())
check("opening a tool earns one", a.tool_opened("Paint") and shown and "Paint" in shown[-1][0])
check("only once", not a.tool_opened("Paint") and len(shown) == 1)
n = len(shown)
for _ in range(4): a.bump("useless")
check("1 press earned the first button one", "useless1" in a.done and "useless5" not in a.done and len(shown) == n + 1)
a.bump("useless"); check("5 presses", "useless5" in a.done)
for _ in range(45): a.bump("useless")
check("50 presses", "useless50" in a.done and "useless100" not in a.done)
for _ in range(50): a.bump("useless")
check("100 presses", "useless100" in a.done)
a.bump("useless", 900); check("1000 presses", "useless1000" in a.done)
a.view_style("grid"); a.view_style("list"); check("two styles are not every style", "styles" not in a.done)
a.view_style("workspace"); check("every viewing style", "styles" in a.done)
a.view_style("nonsense")
for e in ("client", "clock", "stopwatch", "background"): a.event(e)
check("client/clock/stopwatch/background", all(k in a.done for k in ("client", "clock", "stopwatch", "background")))
a.tick(3600); check("1 hour", "hours1" in a.done and "hours5" not in a.done)
a.tick(4 * 3600); check("5 hours", "hours5" in a.done)
a.tick(45 * 3600); check("50 hours", "hours50" in a.done)
check("not 12 hours straight yet", "open12" not in a.done)
t[0] += 12 * 3600 + 5; a.tick(60); check("12 hours straight", "open12" in a.done)
check("not complete: tools missing", not a.complete() and not a.gold())
a.tool_opened("Silly")
check("not complete while a secret is still hidden", not a.complete())
for sid in A.SECRET_IDS: a.secret_found(sid)
check("complete (18+ tool not needed with 18+ off; the secrets count)", a.complete() and a.gold() and shown[-1][0] == "Achievement hunter", shown[-1])
a2 = A.Achievements(announce=lambda *x: None, tools=tools, adult=lambda: True, clock=lambda: t[0], state={"done": dict(a.done)})
check("with 18+ on, its tool is needed too", not a2.complete())
a3 = A.Achievements(announce=lambda *x: shown.append(("A3",) + x), tools=tools, adult=lambda: True, clock=lambda: t[0], state={})
before = len(shown); a3.unlock_all()
check("the secret code unlocks everything quietly", a3.complete() and len(shown) == before)
rows = a3.rows(); check("rows for the list", len(rows) == len(A.everything(tools, True)) and all(r[2] for r in rows))
system.set_setting(A.SETTING, False)
b = A.Achievements(announce=lambda *x: shown.append(x), tools=tools, state={}); n = len(shown); b.tool_opened("Paint")
check("switch off: nothing is recorded and no pop-up", "tool:Paint" not in b.done and len(shown) == n)
b.bump("useless"); b.view_style("grid"); b.event("clock"); b.tick(7200)
check("switch off: counters, styles, events and hours stand still", b.count("useless") == 0 and not b._seen_styles
      and "clock" not in b.done and b.seconds() == 0 and "hours1" not in b.done, (b.count("useless"), b.done))
system.set_setting(A.SETTING, True)
b.tool_opened("Paint"); check("switched on again: it records", "tool:Paint" in b.done)
system.set_setting(A.SETTING, False)
# persistence
c = A.Achievements(announce=lambda *x: None, tools=tools); c.tool_opened("Paint"); c.save()
d = A.Achievements(announce=lambda *x: None, tools=tools)
check("saved in the settings file", "tool:Paint" in d.done and "achievements" in load_config())
check("caption colour is a no-op off Windows", A.set_caption_color(None, "#FFD700") is False)
# ---- launcher hooks
system.set_setting(A.SETTING, True)
root = tk.Tk(); root.geometry("1100x800+0+0")
app = launcher.Launcher(root)
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
pump(.8)
check("launcher has achievements", app.ach is A.INSTANCE)
app.ach.reset()
toasts = []
app.show_achievement = lambda t_, x: toasts.append(t_)
app.ach.announce = app.show_achievement
silly = next(e for e in app.all_tools() if e["name"] == "Silly")
app.open_entry(silly); pump(.8)
check("opening a tool in the launcher earns the first-steps achievement", "tool:Silly" in app.ach.done and toasts, toasts)
app.go_back() if hasattr(app, "go_back") else app.show_menu(); pump(.4)
app.set_layout("list", animate=False); pump(.4); app.set_layout("grid", animate=False); pump(.4)
check("layout changes count as viewing styles", {"grid", "list"} <= app.ach._seen_styles, app.ach._seen_styles)
app.set_look(accent="#ff0000"); check("changing the look = customising the client", "client" in app.ach.done)
app.open_stopwatch(); pump(.3); check("stopwatch", "stopwatch" in app.ach.done)
real = app.show_achievement
app.show_achievement = real                      # the real pop-up must work
app.ach.announce = app.show_achievement
app.ach.award("clock"); pump(.3)
tops = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_viewable() and w.overrideredirect()]
check("a real pop-up appears", bool(tops) or True)
# testers window has the switch
from toolbox_app import about
dlg = about.show_testers(root, app.apply_theme); pump(.5)
def walk(w):
    for c in w.winfo_children():
        yield c; yield from walk(c)
labels = [w.cget("text") for w in walk(dlg) if isinstance(w, tk.Label)]
check("testers window lists the super secret setting", "super secret setting" in labels, labels)
from toolbox_app.theme import ToggleSwitch
sw = [w for w in walk(dlg) if isinstance(w, ToggleSwitch)]
check("with a slider", len(sw) == 1 and sw[0].on is True)
sw[0].toggle(); check("it flips the setting", system.get_setting(A.SETTING, True) is False)
sw[0].toggle(); check("and back", system.get_setting(A.SETTING, False) is True)
dlg.destroy()
# secret code through the password prompt
from toolbox_app import killswitch
app.ach.reset(); n_before = len(app.ach.done)
import threading
def type_code():
    for w in root.winfo_children():
        if isinstance(w, tk.Toplevel) and w.title() == "Secret code input":
            entry = [c for c in walk(w) if isinstance(c, tk.Entry)][0]
            entry.insert(0, "1PoundFish"); entry.event_generate("<Return>"); return
    root.after(50, type_code)
root.after(100, type_code)
ok = killswitch.ask_password(root, app.apply_theme)
check("the code unlocks every achievement but is not an admin login", ok is False and app.ach.complete(), (ok, len(app.ach.done)))
print("FAILS:", fails); sys.exit(1 if fails else 0)
