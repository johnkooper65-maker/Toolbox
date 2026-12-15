"""V36 Silly: more things the useless button does (double click, keys, missed clicks, mouse wheel size, peek-a-boo, weekday, six new shows)."""
import os, sys, tempfile, time, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app.tools import silly as sl
from toolbox_app import silly_engine as se
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)

# ---- engine
b = se.UselessButton(rng=random.Random(1))
check("new milestones exist", all(k in se.MILESTONES for k in (15, 55, 175, 275, 450, 850)) and {se.MILESTONES[k][0] for k in (15, 55, 175, 275, 450, 850)} == {"orbit", "bounce", "tiny", "balloon", "ring", "countdown"})
check("the old milestones are all still there", all(k in se.MILESTONES for k in (10, 25, 42, 50, 100, 150, 200, 1000, 5000)))
check("the double click text stays gone (V34.1)", not hasattr(se, "DOUBLE_CLICK"))
check("key / escape messages", b.key_message("a") in se.KEY_MESSAGES and b.key_message("Escape") in se.ESCAPE_MESSAGES)
msgs = [b.miss() for _ in range(5)]
check("5 misses in a row end in the longer comment", msgs[4] in se.MISS_STREAK_MESSAGES and all(m in se.MISS_MESSAGES for m in msgs[:4]), msgs)
b.reset_streaks(); check("a real press starts the misses again", b.miss() in se.MISS_MESSAGES)
r = [b.right_clicked() for _ in range(5)]
check("5 right clicks: a longer comment", r[4] in se.RIGHT_STREAK_MESSAGES and r[0] in se.RIGHT_CLICK, r)
check("peek-a-boo needs quick visits", b.peekaboo(100.0) == "" and b.peekaboo(100.5) == "" and b.peekaboo(101.0) in se.PEEKABOO_MESSAGES)
b2 = se.UselessButton(rng=random.Random(1))
check("slow visits do nothing", b2.peekaboo(0) == "" and b2.peekaboo(5) == "" and b2.peekaboo(10) == "")
check("wheel steps: up grows, down shrinks, ends stop", b.wheel_scale(20, True) == 24 and b.wheel_scale(20, False) == 18 and b.wheel_scale(36, True) == 36 and b.wheel_scale(12, False) == 12 and b.wheel_scale(21, True) in se.BUTTON_SCALE)
check("weekday messages: Monday, Friday, weekend, none midweek", b.weekday_message(0) and b.weekday_message(4) and b.weekday_message(5) and b.weekday_message(6) and not b.weekday_message(2))
check("scroll messages", b.scale_message(True) in se.SCROLL_GROW and b.scale_message(False) in se.SCROLL_SHRINK)

# ---- in the window
root = tk.Tk(); root.geometry("1000x800+0+0")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
T = tempfile.mkdtemp(); S = sl.SillyTool
S.data_dir = os.path.join(T, "silly"); S.fullscreen = False; S.temp_root = os.path.join(T, "tmp")
tool = S(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
tool.open_app("useless"); u = tool.app; pump(.4)
u.logic.rng = random.Random(3)
class Ev:
    def __init__(self, **k): self.__dict__.update(k)
# weekday on the 3rd press
u.logic.count = 2; u._double = False; u.msg.config(text="")
real = time.localtime
class FT(tuple):
    tm_wday = 0; tm_hour = 12
time.localtime = lambda *a: FT()
u.press(); time.localtime = real
check("press 3 on a Monday says so", u.msg.cget("text") == se.WEEKDAY_MESSAGES[0], u.msg.cget("text"))
# keys
u.last_key = 0; u.key_pressed(Ev(keysym="x"))
check("a key comment", u.msg.cget("text") in se.KEY_MESSAGES)
u.last_key = 0; u.key_pressed(Ev(keysym="Escape"))
check("escape has its own", u.msg.cget("text") in se.ESCAPE_MESSAGES)
u.msg.config(text="same"); u.last_key = time.time(); u.key_pressed(Ev(keysym="y"))
check("keys are not commented on every time", u.msg.cget("text") == "same")
u.last_key = 0; u.key_pressed(Ev(keysym="space"))
check("space (a press) gets no key comment", u.msg.cget("text") == "same")
# a real key reaches the handler
u.btn.focus_force(); pump(.1); u.last_key = 0; u.btn.event_generate("<Key>", keysym="q"); pump(.1)
check("a real key press on the button", u.msg.cget("text") in se.KEY_MESSAGES + se.ESCAPE_MESSAGES)
# misses
u.logic.reset_streaks()
for i in range(5):
    u.arena.event_generate("<Button-1>", x=5, y=5); pump(.02)
check("clicking the empty box counts as a miss (5 = longer comment)", u.msg.cget("text") in se.MISS_STREAK_MESSAGES, u.msg.cget("text"))
# a click on the button is not a miss
u.logic.misses = 0
u.btn.event_generate("<ButtonPress-1>", x=10, y=10); u.btn.event_generate("<ButtonRelease-1>", x=10, y=10); pump(.4)
check("a click on the button is not a miss", u.logic.misses == 0)
# right clicks
for i in range(5): u.right_click()
check("right clicks add up", u.msg.cget("text") in se.RIGHT_STREAK_MESSAGES)
# wheel on the button
u.last_wheel = 0
u.wheel(Ev(widget=u.btn, delta=120, num=0))
check("wheel up on the button makes it bigger", u.font_size == 24 and "24" in str(u.btn.cget("font")), (u.font_size, u.btn.cget("font")))
u.wheel(Ev(widget=u.btn, delta=-120, num=0)); u.wheel(Ev(widget=u.btn, delta=-120, num=0))
check("... and down smaller", u.font_size == 18)
u.wheel(Ev(widget=u.arena, delta=-120, num=0))
check("wheel on the box leaves the size alone", u.font_size == 18)
for i in range(20): u.wheel(Ev(widget=u.btn, delta=120, num=0))
check("the size is capped", u.font_size == 36)
for i in range(20): u.wheel(Ev(widget=u.btn, delta=-120, num=0))
check("... both ways", u.font_size == 12)
u.font_size = 20; u.btn.config(font=("Segoe UI", 20, "bold"))
# quick effects use the chosen size
u.font_size = 24; u.quick("grow"); check("grow is relative to the size", "31" in str(u.btn.cget("font"))); pump(.4)
check("... and goes back to the chosen size", "24" in str(u.btn.cget("font")))
u.font_size = 20; u.btn.config(font=("Segoe UI", 20, "bold"))
# peek-a-boo
u.logic.visits = []
t0 = time.time()
for k in range(3): u.hover_enter(); u.hover_leave()
check("three quick visits: peek-a-boo", u.msg.cget("text") in se.PEEKABOO_MESSAGES, u.msg.cget("text"))
# the shows
def run(name, fn, wait):
    fn(); pump(.1)
    pump(wait)
    ok = u.ok() and abs(u.pos[0] - 0.5) < 1e-6 and abs(u.pos[1] - 0.5) < 1e-6 and u.shift == (0, 0)
    check("%s runs and the button is back in the middle, in one piece" % name, ok and u.btn.cget("text") == se.button_look(u.logic.count)[0], (u.pos, u.shift, u.btn.cget("text")))
u.logic.count = 15; u.refresh_look()
u.orbit(); pump(.3); moved = u.pos != (0.5, 0.5)
check("orbit: the button leaves the middle", moved)
pump(2.2); check("orbit ends in the middle", u.pos == (0.5, 0.5))
u.bounce(); pump(.4); inside = 0.1 <= u.pos[0] <= 0.9 and 0.2 <= u.pos[1] <= 0.8
check("bounce stays inside the box", inside and u.pos != (0.5, 0.5))
seen = []
for i in range(40):
    pump(.09); seen.append(u.pos)
check("... all the time", all(0.099 <= x <= 0.901 and 0.199 <= y <= 0.801 for x, y in seen))
pump(1.0); check("bounce ends in the middle", u.pos == (0.5, 0.5))
u.tiny(); pump(.2)
check("tiny: a small button somewhere", "6" in str(u.btn.cget("font")) and u.btn.cget("padx") == 4)
pump(3.4); check("tiny comes back", u.btn.cget("padx") == 36 and u.btn.cget("pady") == 22 and u.pos == (0.5, 0.5))
u.balloon(); pump(.5); big = "20" not in str(u.btn.cget("font"))
check("balloon swells", big)
pump(1.6); check("... and pops back, with confetti", "20" in str(u.btn.cget("font")) and "Pop" in u.msg.cget("text"))
until = time.time() + 12
while u.fx_running and time.time() < until: pump(.2)
u.ring(); pump(.3); check("ring: the phone text", "RING" in u.btn.cget("text"))
pump(2.0); check("ring ends calm", u.shift == (0, 0) and "RING" not in u.btn.cget("text"))
u.countdown(); pump(.9); check("countdown counts", u.btn.cget("text") in ("5", "4"))
pump(4.6); check("... and ends in nothing", "never is" in u.msg.cget("text") and u.btn.cget("text") == se.button_look(u.logic.count)[0], (u.msg.cget("text"), u.btn.cget("text")))
# the milestone presses start them
for n, name in ((15, "orbit"), (55, "bounce"), (175, "tiny"), (275, "balloon"), (450, "ring"), (850, "countdown")):
    called = []
    setattr(u, name, lambda nm=name: called.append(nm))
    u.logic.count = n - 1; u.logic.times.clear(); u.strike_left = 0; u.press()
    check("press %d starts %s" % (n, name), called == [name], (called, u.msg.cget("text")))
    delattr(u, name)
tool.close() if hasattr(tool, "close") else None
print("FAILS:", FAILS)
