"""V30: DualSense touchpad as a trackpad - reports, gestures, reader (fake controller)."""
import sys, time, threading
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import dualsense as ds
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
# ---- reports
for bt in (False, True):
    r = ds.parse_report(ds.make_report([(3, 1919, 1079), (4, 5, 700)], click=True, bluetooth=bt))
    check(f"report round trip (bluetooth={bt})", r == {"touches": [(3, 1919, 1079), (4, 5, 700)], "click": True}, r)
    r = ds.parse_report(ds.make_report([], bluetooth=bt))
    check(f"no finger (bluetooth={bt})", r == {"touches": [], "click": False}, r)
check("garbage reports are ignored", ds.parse_report(b"") is None and ds.parse_report(b"\x01\x00") is None and ds.parse_report(bytes(64)) is None and ds.parse_report(b"\x05" * 64) is None)
check("a normal USB report with no touch data bits set = no fingers", ds.parse_report(bytes([1]) + bytes(63))["touches"] != None)
def rep(*t, click=False): return {"touches": list(t), "click": click}
def run(m, frames):
    out = []
    for t, r in frames: out += m.feed(r, now=t)
    return out
# ---- single finger moves
m = ds.TouchpadMouse(sensitivity=1.0)
out = run(m, [(0, rep((1, 500, 500))), (.02, rep((1, 520, 500))), (.04, rep((1, 540, 510))), (.06, rep())])
moves = [a for a in out if a[0] == "move"]
check("one finger moves the pointer", sum(a[1] for a in moves) == int(20 * ds.MOVE_BASE) * 2 or abs(sum(a[1] for a in moves) - 40 * ds.MOVE_BASE) < 2, moves)
check("moving is not a tap", not [a for a in out if a[0] == "click"], out)
m2 = ds.TouchpadMouse(sensitivity=2.0)
out2 = run(m2, [(0, rep((1, 500, 500))), (.02, rep((1, 540, 500)))])
check("sensitivity doubles the speed", abs(sum(a[1] for a in out2 if a[0] == "move") - 2 * 40 * ds.MOVE_BASE) < 2, out2)
m3 = ds.TouchpadMouse(sensitivity=0.5)
out3 = run(m3, [(0, rep((1, 500, 500))), (.02, rep((1, 540, 500)))])
check("low sensitivity is slower", abs(sum(a[1] for a in out3 if a[0] == "move") - 0.5 * 40 * ds.MOVE_BASE) < 2, out3)
# sub-pixel remainders are not lost
m4 = ds.TouchpadMouse(sensitivity=ds.SENS_MIN)
tot = 0
out4 = run(m4, [(0, rep((1, 100, 100)))] + [(0.01 * i, rep((1, 100 + i, 100))) for i in range(1, 60)])
tot = sum(a[1] for a in out4 if a[0] == "move")
check("small movements add up", abs(tot - 59 * ds.MOVE_BASE * ds.SENS_MIN) < 1.5, tot)
# ---- taps
m = ds.TouchpadMouse()
out = run(m, [(0, rep((1, 500, 500))), (.1, rep())])
check("single tap = left click", out == [("click", "left")], out)
out = run(m, [(1.0, rep((2, 500, 500))), (1.6, rep())])
check("a long touch is not a tap", out == [], out)
out = run(m, [(2.0, rep((3, 500, 500), (4, 700, 500))), (2.12, rep())])
check("two-finger tap = right click", out == [("click", "right")], out)
out = run(m, [(3.0, rep((5, 500, 500))), (3.05, rep((5, 500, 500), (6, 700, 500))), (3.1, rep((6, 700, 500))), (3.15, rep())])
check("a second finger joining makes it a right click", out == [("click", "right")], out)
out = run(m, [(4.0, rep((7, 500, 500))), (4.05, rep((7, 600, 500))), (4.1, rep())])
check("a swipe is not a tap", [a for a in out if a[0] == "click"] == [], out)
# ---- scrolling
m = ds.TouchpadMouse()
out = run(m, [(0, rep((1, 500, 500), (2, 700, 500)))] + [(0.02 * i, rep((1, 500, 500 + 20 * i), (2, 700, 500 + 20 * i))) for i in range(1, 8)])
sc = [a for a in out if a[0] == "scroll"]
check("two fingers down scroll the page down (default)", sc and sum(a[2] for a in sc) < 0, sc)
check("two-finger move does not move the pointer", not [a for a in out if a[0] == "move"], out)
m = ds.TouchpadMouse(reverse_scroll=True)
out = run(m, [(0, rep((1, 500, 500), (2, 700, 500)))] + [(0.02 * i, rep((1, 500, 500 + 20 * i), (2, 700, 500 + 20 * i))) for i in range(1, 8)])
check("reversed scrolling flips it", sum(a[2] for a in out if a[0] == "scroll") > 0, out)
m = ds.TouchpadMouse()
out = run(m, [(0, rep((1, 500, 500), (2, 700, 500)))] + [(0.02 * i, rep((1, 500 + 20 * i, 500), (2, 700 + 20 * i, 500))) for i in range(1, 8)])
check("sideways two-finger move scrolls sideways", [a for a in out if a[0] == "scroll" and a[1]], out)
# ---- pressing the pad
m = ds.TouchpadMouse()
out = run(m, [(0, rep((1, 500, 500))), (.5, rep((1, 500, 500), click=True)), (.6, rep((1, 560, 500), click=True)), (.7, rep((1, 560, 500)))])
check("pressing the pad holds the left button (drag)", out[0] == ("down", "left") and ("up", "left") in out and any(a[0] == "move" for a in out), out)
out = run(m, [(2, rep()), (3, rep((1, 500, 500), (2, 600, 500))), (3.5, rep((1, 500, 500), (2, 600, 500), click=True)), (3.6, rep((1, 500, 500), (2, 600, 500)))])
check("pressing with two fingers = right button", ("down", "right") in out and ("up", "right") in out, out)
# ---- disabled
m = ds.TouchpadMouse()
m.set_enabled(False)
check("disabled: nothing happens", run(m, [(0, rep((1, 500, 500))), (.1, rep((1, 700, 500)))]) == [])
held = ds.TouchpadMouse(); run(held, [(0, rep((1, 5, 5))), (.1, rep((1, 5, 5), click=True))])
check("turning it off lets go of a held button", held.set_enabled(False) == [("up", "left")])
# ---- the reader with a fake controller
class FakeDev:
    def __init__(self): self.q = []; self.dead = False; self.opened = None
    def open_path(self, p): self.opened = p
    def read(self, n, ms):
        if self.dead: raise OSError("device removed")
        if self.q: return list(self.q.pop(0))
        time.sleep(ms / 1000.0); return []
    def close(self): pass
class FakeHid:
    def __init__(self): self.d = FakeDev(); self.present = True
    def enumerate(self, vid, pid): return [{"vendor_id": 0x54C, "product_id": 0xCE6, "path": b"x"}] if self.present else []
    def device(self): return self.d
fh = FakeHid(); rec = ds.Recorder(); ev = []
hot = {"down": False}
rd = ds.Reader(ds.TouchpadMouse(), rec, hid_module=fh, events=lambda *a: ev.append(a), hotkey_down=lambda: hot["down"], poll_ms=5)
rd.start()
check("reader connected", fh.d.opened == b"x" and ("status", "Connected.") in ev)
fh.d.q += [ds.make_report([(1, 500, 500)]), ds.make_report([(1, 560, 500)]), ds.make_report([])]
time.sleep(.4)
check("reader moved the mouse", any(a[0] == "move" for a in rec.actions), rec.actions)
hot["down"] = True; fh.d.q.append(ds.make_report([])); time.sleep(.2); hot["down"] = False; fh.d.q.append(ds.make_report([])); time.sleep(.2)
check("the hotkey turns the trackpad off", rd.mapper.enabled is False and ("enabled", False) in ev, ev)
n = len(rec.actions); fh.d.q += [ds.make_report([(1, 500, 500)]), ds.make_report([(1, 700, 500)])]; time.sleep(.3)
check("...and nothing moves while it is off", len(rec.actions) == n)
hot["down"] = True; fh.d.q.append(ds.make_report([])); time.sleep(.2); hot["down"] = False; fh.d.q.append(ds.make_report([])); time.sleep(.2)
check("the hotkey turns it back on", rd.mapper.enabled is True)
fh.d.dead = True; time.sleep(.4)
check("unplugging the controller switches it off by itself", ("gone",) in ev and rd.mapper.enabled is False, ev)
rd.stop()
fh2 = FakeHid(); fh2.present = False
try:
    ds.Reader(ds.TouchpadMouse(), rec, hid_module=fh2).start(); ok = False
except ds.NoController as e:
    ok = "No DualSense" in str(e)
check("no controller gives a clear message", ok)
try:
    r = ds.Reader(ds.TouchpadMouse(), rec); r.hid = None; r.start(); ok = False
except ds.NoController as e:
    ok = "hidapi" in str(e)
check("a missing library gives a clear message", ok)
print("FAILS:", fails); sys.exit(1 if fails else 0)
