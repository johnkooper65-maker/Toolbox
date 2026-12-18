"""V36: physical 3D dice - shapes, physics that always lands on the rolled number, drawing, and the tab in Dice & Coin."""
import os, sys, tempfile, time, random, math
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app import dice3d_engine as d, dice_engine as de
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)

# ---- maths
q = d.qaxis((0, 0, 1), math.pi / 2)
v = d.qrotate(q, (1, 0, 0))
check("quaternion turns x to y", abs(v[0]) < 1e-9 and abs(v[1] - 1) < 1e-9)
a = d.vnorm((1, 2, 3)); b = d.vnorm((-2, 0.5, 1))
check("qbetween maps a onto b", all(abs(x - y) < 1e-9 for x, y in zip(d.qrotate(d.qbetween(a, b), a), b)))
check("qbetween opposite vectors", all(abs(x - y) < 1e-9 for x, y in zip(d.qrotate(d.qbetween((0, 0, 1), (0, 0, -1)), (0, 0, 1)), (0, 0, -1))))
check("slerp ends", all(abs(x - y) < 1e-9 for x, y in zip(d.qslerp(d.IDENTITY, q, 1.0), q)))
check("blend", d.blend("#000000", "#ffffff", 0.5) == "#808080")
# ---- shapes
for s in d.SIDES_AVAILABLE:
    sh = d.get_shape(s)
    check("d%d has %d faces numbered 1..%d" % (s, s, s), len(sh.faces) == s and sorted(sh.values) == list(range(1, s + 1)))
    check("d%d faces are flat and face outward" % s, all(abs(sum(abs(d.vdot(n, sh.verts[k]) - d.vdot(n, c)) for k in idx)) < 1e-6 and d.vdot(n, c) > 0 for idx, n, c in sh.faces))
    if s != 4:
        ok = True
        for i, (_a, n, _c) in enumerate(sh.faces):
            j = next(k for k, f in enumerate(sh.faces) if d.vdot(f[1], n) < -0.999)
            ok &= sh.values[i] + sh.values[j] == s + 1
        check("d%d opposite faces add up to %d" % (s, s + 1), ok)
check("labels: d10 shows 0 for ten, d100 parts", d.label_for(10, 10) == "0" and d.label_for(20, 10) == "10" and d.label_for(10, 7, "tens") == "70" and d.label_for(10, 10, "tens") == "00" and d.label_for(10, 10, "units") == "0")
check("d100 split", d.d100_parts(73) == (7, 3) and d.d100_parts(100) == (10, 10) and d.d100_parts(10) == (1, 10) and d.d100_parts(1) == (10, 1) and d.d100_parts(5) == (10, 5))
for t in range(1, 101):
    tn, un = d.d100_parts(t)
    assert (tn % 10) * 10 + (un % 10) == t % 100 or t == 100, t
# ---- the physics lands on the rolled number, always
bad = []
for s in d.SIDES_AVAILABLE:
    for seed in range(40):
        rng = random.Random(seed * 7 + s)
        val = rng.randint(1, s)
        w = d.World(800, 420, random.Random(seed)); b = d.Body(s, 40, val)
        w.throw([b], side=rng.choice(["left", "right", "top", "bottom", None]))
        t = w.run(9.0)
        up = b.up_face()
        if not (w.done() and b.shape.values[up] == val and abs(abs(d.qrotate(b.q, b.shape.faces[b.target][1])[2]) - 1) < 1e-6 and t < 6.5):
            bad.append((s, seed, val, round(t, 2)))
check("240 throws all end done, face up = the rolled number, within 6.5 s", not bad, bad[:5])
w = d.World(800, 420, random.Random(3)); bs = [d.Body(6, 30, k % 6 + 1) for k in range(8)]
w.throw(bs); w.run(9.0)
check("8 dice all land on their numbers", w.done() and all(b.shape.values[b.up_face()] == b.value for b in bs))
check("dice stay on the table", all(abs(b.x) <= 400 and abs(b.y) <= 210 for b in bs))
sep = min(math.hypot(a.x - c.x, a.y - c.y) for i, a in enumerate(bs) for c in bs[i + 1:])
check("dice don't lie inside each other", sep > 30, sep)
# a flick
w = d.World(800, 420, random.Random(5)); b = d.Body(20, 40, 17)
w.throw_from([b], -300, 0, 900, 100); t = w.run(9)
check("a flick lands too", w.done() and b.shape.values[b.up_face()] == 17 and b.x > -300)
# dice move during the throw (not teleporting) and tumble
w = d.World(800, 420, random.Random(8)); b = d.Body(20, 40, 5); w.throw([b], side="left")
x0 = b.x; w.step(1/60); w.step(1/60); w.step(1/60)
check("it travels across the table", b.x > x0 + 20 and b.phase == "fly")
# ---- drawing
faces = d.project(b, 450, 250)
check("only front faces are drawn, far to near", 1 <= len(faces) <= 20 and all(f["view"] > 0 for f in faces) and [f["depth"] for f in faces] == sorted([f["depth"] for f in faces], reverse=True))
check("each face has a polygon and a label", all(len(f["pts"]) >= 3 and f["label"] for f in faces))
sx, sy, rx, ry, st = d.shadow(b, 450, 250)
check("shadow is sane", rx > 0 and ry > 0 and 0 < st <= 1)
w = d.World(800, 420, random.Random(9)); b = d.Body(20, 40, 12); w.throw([b]); w.run(9)
top = [f for f in d.project(b, 400, 210) if f["face"] == b.target][0]
check("the rolled face looks straight at us and its number is 12", top["label"] == "12" and top["view"] > 0.99)


# ---- real tumbling: no sudden switch at the end, never rolls like a ball
jumps = []; spin = []
for s_ in (6, 8, 12, 20):
    for seed in range(8):
        rng = random.Random(seed + s_ * 31)
        w = d.World(800, 420, random.Random(seed)); b = d.Body(s_, 40, rng.randint(1, s_)); w.throw([b], side="left")
        last = b.q; worst = 0.0
        while not w.done():
            w.step(1 / 60)
            dot = abs(sum(x * y for x, y in zip(last, b.q))); worst = max(worst, 2 * math.acos(min(1.0, dot)))
            last = b.q
        jumps.append(worst)
check("the die never turns more than ~2 rad between two frames (no snap to the result)", max(jumps) < 2.0, max(jumps))
w = d.World(800, 420, random.Random(2)); b = d.Body(20, 40, 7); w.throw([b], side="left")
t0 = time.perf_counter(); w2 = d.World(800, 420, random.Random(3)); bs2 = [d.Body(20, 40, k + 1) for k in range(6)]; w2.throw(bs2)
check("working out a throw of six d20 takes well under a second", time.perf_counter() - t0 < 1.0, time.perf_counter() - t0)
low = 1e9
while not w.done():
    w.step(1 / 60); low = min(low, b.z)
check("a die never sinks into the table", low >= b.rest_height * 0.97, (low, b.rest_height))

# ---- the tab
from tkinter import messagebox
from toolbox_app import killswitch as ks
from toolbox_app.tools.dicetool import DiceTool
from toolbox_app.tools import dice_physical as dp
from toolbox_app.core import load_config
root = tk.Tk(); root.geometry("1000x760+0+0")
frame = tk.Frame(root); frame.pack(fill="both", expand=True)
tool = DiceTool(frame, lambda: None); tool.pack(fill="both", expand=True)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.4)
check("tab list", [t for t, _l in tool.TABS] == ["dice", "physical", "coin"] and set(tool._tab_frames) == {"dice", "physical", "coin"})
ph = tool.phys
tool.notebook.select(ph); pump(.4)
check("arena is drawn", ph.arena.winfo_width() > 300 and ph.frames_drawn >= 1)
ph.sides_var.set("20"); ph.count_var.set("2")
tool.rng = random.Random(4)
t0 = time.time(); ph.roll(); pump(.2)
check("rolling animates (busy, button off)", ph.busy and str(ph.roll_btn["state"]) == "disabled" and ph.world.bodies and ph.world.bodies[0].phase in ("fly", "settle"))
n0 = ph.frames_drawn; pump(.5)
check("frames keep coming", ph.frames_drawn > n0 + 5)
end = time.time() + 9
while ph.busy and time.time() < end: pump(.1)
check("it finishes by itself", not ph.busy and ph.result is not None and str(ph.roll_btn["state"]) == "normal")
r = ph.result
check("total and detail shown", ph.total_label.cget("text") == "Total: %d" % r.total and "d20" in ph.detail_label.cget("text"))
check("bodies show the rolled numbers", [b.shape.values[b.up_face()] for b in ph.world.bodies] == r.rolls)
check("history has it (both tabs)", tool.dice_history.items[0].endswith("(physical)") and ph.log.size() == 1 and tool.dice_log.size() == 1)
# d100 gives two dice
ph.sides_var.set("100"); ph.count_var.set("1"); tool.animate = False; ph.roll()
check("d100 = two d10 that read the result", len(ph.world.bodies) == 2 and ph.world.done() and (lambda t, u: (t.value % 10) * 10 + (u.value % 10))(*ph.world.bodies) in (ph.result.total % 100,))
labels = [f["label"] for b in ph.world.bodies for f in d3_proj(b)] if False else None
# advantage keeps one dropped body
ph.sides_var.set("20"); ph.count_var.set("1"); ph.mode_var.set(de.ADVANTAGE); ph.roll()
check("advantage throws two, one is dimmed (dropped)", len(ph.world.bodies) == 2 and sum(b.dropped for b in ph.world.bodies) == 1)
ph.mode_var.set(de.NORMAL)
# errors
ph.sides_var.set("7"); ph.roll()
check("a 7-sided die has no physical shape: says so", "Physical dice come as" in ph.detail_label.cget("text"))
ph.sides_var.set("6"); ph.count_var.set("9"); ph.roll()
check("too many dice says so", "up to 8" in ph.detail_label.cget("text"))
ph.count_var.set("2"); ph.text_var.set("3d8+1"); ph.roll_from_text()
check("typed 3d8+1", ph.sides_var.get() == "8" and ph.count_var.get() == "3" and ph.mod_var.get() == "1" and ph.result.count == 3 and ph.result.total == sum(ph.result.rolls) + 1)
ph.text_var.set("hello"); ph.roll_from_text()
check("bad text is explained", ph.detail_label.cget("text") != "" and ph.result.count == 3)
# looks are saved
ph.set_look(die="Obsidian", table="Slate"); pump(.1)
check("look saved", load_config()[dp.PREFS_KEY] == {"die": "Obsidian", "table": "Slate"})
ph.draw()
check("slate/obsidian drawn", ph.arena.cget("bg") != "" and len(ph.arena.find_all()) > 20)
# a flick by hand
tool.animate = True
ph.sides_var.set("6"); ph.count_var.set("1")
class E:  # fake mouse event
    def __init__(s, x, y): s.x, s.y = x, y
ph._press(E(100, 200)); time.sleep(.02); ph._motion(E(180, 190)); time.sleep(.02); ph._motion(E(300, 180)); ph._release(E(300, 180)); pump(.15)
check("flicking with the mouse throws the dice", ph.busy and ph.world.bodies[0].vx > 100)
end = time.time() + 9
while ph.busy and time.time() < end: pump(.1)
check("and they land", not ph.busy)
ph._press(E(10, 10)); ph._release(E(10, 10))
check("a plain click does nothing", not ph.busy)
# the normal Dice tab still works
tool.sides_var.set("6"); tool.count_var.set("1"); tool.animate = False; tool.roll_dice()
check("the plain Dice tab still rolls", tool.total_label.cget("text").startswith("Total"))
# leaving stops the loop cleanly
ph.sides_var.set("20"); tool.animate = True; ph.roll(); pump(.1)
tool.destroy(); pump(.2)
check("destroying mid-roll is fine", True)
root.destroy()
print("FAILS:", FAILS)
