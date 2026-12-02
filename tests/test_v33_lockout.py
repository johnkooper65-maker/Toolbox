"""33.0: the secret code window locks after 3 wrong codes within 5 minutes (30 s, then doubling until a correct code)."""
import os, sys, tempfile, time, json
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
SRC = os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox")
sys.path.insert(0, SRC)
import tkinter as tk
from toolbox_app import killswitch as ks, core, achievements
FAILS = []
def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok: FAILS.append(name)

ks.reset_lock()
t0 = 1_000_000.0
check("fresh state is not locked", ks.locked_seconds(t0) == 0)
check("durations double", [ks.lock_duration(n) for n in (0, 1, 2, 3, 4, 5)] == [0, 30, 60, 120, 240, 480])
check("duration is capped", ks.lock_duration(500) == ks.LOCK_MAX_S)
# two wrong tries do not lock
ks.register_failure(t0); ks.register_failure(t0 + 10)
check("two wrong tries do not lock", ks.locked_seconds(t0 + 11) == 0)
# the third within five minutes locks for 30 s
left = ks.register_failure(t0 + 20)
check("third wrong try locks for 30 s", left == 30)
check("lock counts down", ks.locked_seconds(t0 + 20 + 10) == 20)
check("lock ends after 30 s", ks.locked_seconds(t0 + 20 + 31) == 0)
# tries too far apart do not add up: three tries, one more than 5 minutes after the first
ks.reset_lock()
ks.register_failure(t0); ks.register_failure(t0 + 100); left = ks.register_failure(t0 + 301)
check("tries more than 5 minutes apart do not lock", left == 0 and ks.locked_seconds(t0 + 302) == 0)
check("the old try dropped out, the two newer still count", ks.register_failure(t0 + 310) == 30)
# repeating doubles: 30 -> 60 -> 120
ks.reset_lock()
now = t0
seen = []
for round_ in range(4):
    for i in range(3):
        left = ks.register_failure(now + i)
    seen.append(left)
    now += 3 + left + 1                       # wait the lock out, then try again
check("each repeat doubles the lock: %s" % seen, seen == [30, 60, 120, 240])
# the lock survives a restart (it is read from the settings file each time)
check("the lock is saved in the settings file", core.load_config().get("code_lock", {}).get("level") == 4)
# a correct code resets everything
ks.reset_lock()
check("a correct code clears the lock and the doubling", ks.locked_seconds(now) == 0 and ks._lock_state()["level"] == 0)
for i in range(3): ks.register_failure(t0 + i)
for i in range(3): ks.register_failure(t0 + 100 + i)         # in the lock: still counted? (window is shut in real use)
ks.reset_lock()
left = [ks.register_failure(t0 + 1000 + i) for i in range(3)][-1]
check("after a reset the first lock is 30 s again", left == 30)
# a clock set back cannot stretch the lock beyond its own length
ks.reset_lock(); [ks.register_failure(t0 + i) for i in range(3)]
check("clock set back: still at most 30 s", ks.locked_seconds(t0 - 100000) <= 30)
# damaged data is ignored
core.save_config({"code_lock": {"fails": ["x", None], "level": "bad", "until": "zz"}})
check("damaged saved data counts as not locked", ks.locked_seconds() == 0)
core.save_config({"code_lock": {"fails": [float("nan")], "level": 1, "until": float("nan")}})
check("NaN in saved data counts as not locked", ks.locked_seconds() == 0)
ks.reset_lock()
# check_password: the right password works, wrong ones count, nothing is accepted while locked, a right one resets
check("the right password is accepted", ks.check_password("30032004"))
for _ in range(3): ks.check_password("nope")
check("three wrong passwords lock", ks.locked_seconds() > 0)
check("locked: even the right password is refused", not ks.check_password("30032004"))
ks.reset_lock()
check("after the lock is cleared the right password works", ks.check_password("30032004"))

# the window itself: does not open while locked, a hidden code and the password reset the lock
root = tk.Tk(); root.geometry("300x200+0+0"); root.update()
def find(w, cls):
    out = []
    for c in w.winfo_children():
        if isinstance(c, cls): out.append(c)
        out += find(c, cls)
    return out
def type_code(code):
    def go():
        d = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
        find(d, tk.Entry)[0].insert(0, code)
        [b for b in find(d, tk.Button) if b.cget("text") == "OK"][0].invoke()
    root.after(200, go)
apply = lambda w: None
ks.reset_lock()
for i in range(3):
    type_code("wrong%d" % i); ks.ask_password(root, apply)
check("three wrong codes typed in the window lock it", ks.locked_seconds() > 0)
t = time.time()
opened = []
orig = tk.Toplevel
class Spy(orig):
    def __init__(self, *a, **k): opened.append(1); super().__init__(*a, **k)
tk.Toplevel = Spy
res = ks.ask_password(root, apply)
tk.Toplevel = orig
check("a locked window does not open (no Toplevel made, returns False)", res is False and not opened and time.time() - t < 1)
# unlock by time: make the lock end, then a hidden code opens something and resets the doubling
st = ks._lock_state(); st["until"] = time.time() - 1; ks._save_lock_state(st)
check("lock over, level still remembered", ks.locked_seconds() == 0 and ks._lock_state()["level"] == 1)
got = []
achievements.HIDDEN_LISTENERS.append(got.append)
type_code("Sp1cy"); ks.ask_password(root, apply)
check("a hidden code works after the lock and resets the doubling", got == ["spicychat"] and ks._lock_state()["level"] == 0)
for i in range(3):
    type_code("zz%d" % i); ks.ask_password(root, apply)
check("after a reset the lock is 30 s again", 0 < ks.locked_seconds() <= 30)
ks.reset_lock()
type_code("30032004"); check("the right password returns True", ks.ask_password(root, apply) is True)
root.destroy()
print("FAILS:", FAILS)
sys.exit(1 if FAILS else 0)
