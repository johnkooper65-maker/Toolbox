"""v33: the earthquake - fast on a full desktop (one batch, not one repaint per icon), nobody can leave while it is happening,
and leaving anyway (or closing Toolbox, or a crash) puts the desktop icons back by itself."""
import os, sys, tempfile, time, json, random, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app.tools import silly as sl
from toolbox_app import silly_engine as se, core, launcher, killswitch as ks
from toolbox_app.core import save_config
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
T = tempfile.mkdtemp()

# ---------------------------------------------------------------- the engine: one batch for the whole desktop
class Counting(se.MemoryDesktop):
    def __init__(self, *a, **k): super().__init__(*a, **k); self.sets = 0; self.order = []
    def set(self, i, x, y): self.sets += 1; self.order.append(("set", self.open_batches)); super().set(i, x, y)
full = [((i % 25) * 75, (i // 25) * 90) for i in range(400)]                # a completely full desktop
d = Counting(full)
bk = os.path.join(T, "e", "icons.json")
n = se.scramble_icons(d, bk, random.Random(3))
check("a full desktop is scrambled in ONE batch", n == 400 and d.batches == 1 and d.sets == 400 and d.open_batches == 0, (d.batches, d.sets))
check("every icon moved while the desktop was in its batch (redraw off)", all(o == ("set", 1) for o in d.order))
d.order = []
check("restore is one batch too and puts everything back", se.restore_icons(d, bk) == 400 and d.batches == 2 and d.pos == full and all(o == ("set", 1) for o in d.order))
# the batch is closed even when a move fails
class Bad(Counting):
    def set(self, i, x, y):
        if i == 5: raise RuntimeError("boom")
        super().set(i, x, y)
b = Bad(full[:20])
try: se.scramble_icons(b, os.path.join(T, "b.json"), random.Random(1)); check("an error is passed on", False)
except RuntimeError: check("an error is passed on", True)
check("... and the desktop is not left frozen", b.open_batches == 0 and b.batches == 1)
# should_stop halts the moving
st = {"n": 0}
def stop_after_3(): st["n"] += 1; return st["n"] > 3
s2 = Counting(full[:20]); se.scramble_icons(s2, os.path.join(T, "s2.json"), random.Random(2), should_stop=stop_after_3)
check("should_stop halts the moving at once", s2.sets == 3 and s2.open_batches == 0, s2.sets)
# the Windows desktop switches redrawing and snapping off for a batch (messages recorded)
class FakeUser:
    def __init__(self): self.msgs = []
    def SendMessageW(self, hwnd, msg, w, l):
        self.msgs.append((msg, w, l)); return 0x00080000 if msg == 0x1037 else 0
    def InvalidateRect(self, *a): self.msgs.append(("inval",)); return 1
    def UpdateWindow(self, *a): self.msgs.append(("upd",)); return 1
wd = se.WinDesktop.__new__(se.WinDesktop); wd.user32 = FakeUser(); wd.lv = 1
with se.batch(wd): wd.user32.msgs.append(("moves",))
m = wd.user32.msgs
check("a Windows batch: snapping off, redraw off, ... redraw on, snapping back on, repaint",
      m[0] == (0x1037, 0, 0) and (0x1036, 0x80000, 0) in m and (0x000B, 0, 0) in m and m.index((0x000B, 0, 0)) < m.index(("moves",)) < m.index((0x000B, 1, 0))
      and (0x1036, 0x80000, 0x80000) in m and m[-2:] == [("inval",), ("upd",)], m)
wd.user32 = FakeUser(); wd.user32.SendMessageW = lambda h, msg, w, l: (wd.user32.msgs.append((msg, w, l)) or 0)   # snapping was off already
with se.batch(wd): pass
check("snapping that was off stays off (nothing to switch back)", not any(x[0] == 0x1036 for x in wd.user32.msgs))

# ---------------------------------------------------------------- the tool
class Rec:
    def __init__(self): self.log = []
    def loop(self, p): pass
    def once(self, p): self.log.append(p)
    def stop(self): self.log.append("stop")
rec = Rec()
class SlowDesk(se.MemoryDesktop):
    delay = 0.0
    def set(self, i, x, y):
        if self.delay: time.sleep(self.delay)
        super().set(i, x, y)
ORIG = [(i * 75, (i % 6) * 90) for i in range(30)]
desk = SlowDesk(list(ORIG))
S = sl.SillyTool
S.sound = rec; S.data_dir = os.path.join(T, "silly"); S.fullscreen = False; S.allow_opaque_overlay = True
S.desktop_factory = staticmethod(lambda: desk)
sl.DATA_DIR = Path(T)
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1000x800+30+30")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=10):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
sl.QuakeApp.DURATION = 1.0
app = launcher.Launcher(root); pump(.6)
backs = []
def open_quake():
    entry = next(e for e in app.tool_entries() if launcher.entry_id(e) == "Silly")
    app.open_entry(entry); pump(.4)
    t = app.tool; t.open_app("quake"); pump(.2); return t, t.app
t, a = open_quake()
check("the Silly tool is on screen with the earthquake", t.app_key == "quake" and app.tool is t)
backup = t.icon_backup()
pos0 = (root.winfo_x(), root.winfo_y())

# -- failsafe 1: nobody leaves while it is happening
check("before the quake the screen can be left", not t.leave_locked() and not app.leave_refused())
a.shuffle_var.set(True); a.start(); pump(.3)
check("the quake is on and the screen is locked", a.shaking and a.locked() and t.leave_locked())
check("the Back-to-silly button is switched off", str(t.back_btn.cget("state")) == "disabled")
t.show_grid(); pump(.1)
check("'All the silly things' does nothing", t.app is a and t.app_key == "quake")
t.go_back(); pump(.1)
check("'Back to menu' does nothing", app.tool is t and t.alive and t.app is a)
app.show_menu(); pump(.1)
check("the menu cannot be opened over it", app.tool is t and t.alive)
other = next(e for e in app.tool_entries() if launcher.entry_id(e) != "Silly")
app.open_entry(other); pump(.1)
check("another tool cannot be opened either", app.tool is t and t.alive)
check("the person is told why", "can't leave" in a.status.cget("text"))
check("the restore button cannot be used meanwhile", not a.restore_btn.winfo_ismapped() or str(a.restore_btn.cget("state")) == "disabled")
check("the quake carries on", until(lambda: not a.shaking, 5) and until(lambda: not a.active, 8))
check("the icons were thrown and the lock is gone", desk.pos != ORIG and not t.leave_locked() and not app.leave_refused())
check("the pending marker is gone after a proper finish", not se.has_pending(backup))
check("the window is back where it was", (root.winfo_x(), root.winfo_y()) == pos0)
check("the buttons work again", str(t.back_btn.cget("state")) == "normal" and str(a.go.cget("state")) == "normal")
a.restore(); until(lambda: desk.pos == ORIG, 4); pump(.2)
check("put back by the button", desk.pos == ORIG)

# a stuck desktop never keeps anybody here
a.shuffle_var.set(True); a.start(); pump(.1)
a.deadline = time.monotonic() - 1
check("the lock lets go by itself after its time limit", not a.locked() and not t.leave_locked() and not app.leave_refused())
a.deadline = time.monotonic() + 30
until(lambda: not a.active, 10); a.restore(); until(lambda: desk.pos == ORIG, 4)

# -- failsafe 2: leaving anyway puts the desktop back
# (a) during the shaking
a.shuffle_var.set(True); a.start(); pump(.3)
check("(a) marker written while it shakes", se.has_pending(backup))
a.leave_failsafe(); pump(.1)
check("(a) leaving during the shaking: desktop is normal", desk.pos == ORIG and not se.has_pending(backup) and not os.path.exists(backup))
check("(a) the window is back, the sound is stopped", (root.winfo_x(), root.winfo_y()) == pos0 and "stop" in rec.log and not a.active and not a.shaking, ((root.winfo_x(), root.winfo_y()), pos0, "stop" in rec.log, a.active, a.shaking))
pump(1.5)
check("(a) and the quake does not go on by itself afterwards", desk.pos == ORIG)
# (b) while the icons are flying
t, a = open_quake() if app.tool is not t or not t.alive else (t, a)
desk.delay = 0.03
a.shuffle_var.set(True); a.start()
check("(b) the icons are being moved", until(lambda: desk.pos != ORIG and a.active and not a.shaking, 8))
a.leave_failsafe()
desk.delay = 0
check("(b) leaving while they fly: all back at once", desk.pos == ORIG and not se.has_pending(backup), desk.pos[:4])
pump(.6)
check("(b) nothing moves them again", desk.pos == ORIG)
# (c) Back to menu is refused, but the tool being closed (Toolbox quits / crash handler) reverts
a.shuffle_var.set(True); a.start(); pump(.2)
until(lambda: desk.pos != ORIG, 6)
t.destroy(); pump(.3)
check("(c) closing Toolbox during the quake puts the icons back", desk.pos == ORIG and not se.has_pending(backup))
# (d) the screen is left by force while shaking (the Silly tool is closed without the menu's help)
app.show_menu(); pump(.3)
t, a = open_quake()
a.shuffle_var.set(True); a.start(); pump(.2)
t._shutdown(); pump(.1)
check("(d) a forced shutdown reverts too", desk.pos == ORIG and not se.has_pending(backup))
# without shuffling there is nothing to put back, and the lock still holds
app.show_menu(); pump(.3)
t, a = open_quake()
a.shuffle_var.set(False); a.start(); pump(.2)
check("no shuffling: still locked while it shakes", t.leave_locked() and not se.has_pending(backup))
until(lambda: not a.active, 5)
check("no shuffling: lock gone, icons untouched", not t.leave_locked() and desk.pos == ORIG)

# -- failsafe 2 after a crash: the next start puts them back
app.show_menu(); pump(.3)
se.scramble_icons(desk, backup, random.Random(5)); se.mark_pending(backup)
check("(crash) the icons are scrambled and a marker is left", desk.pos != ORIG and se.has_pending(backup))
se.WinDesktop = lambda: desk
sl.recover_quake()
check("(crash) the next start puts them back", until(lambda: desk.pos == ORIG and not se.has_pending(backup) and not os.path.exists(backup), 5))
sl.recover_quake()
check("nothing happens when there is no marker", desk.pos == ORIG)
print("ALL OK" if not fails else "FAILED %d" % len(fails)); sys.exit(1 if fails else 0)
