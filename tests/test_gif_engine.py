import os, sys, io, time, tempfile, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from PIL import Image, ImageSequence
from toolbox_app import gif_engine as ge
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

# --- helpers
check("normalize region any corner order", ge.normalize_region(50, 60, 10, 20) == (10, 20, 40, 40))
check("valid region", ge.valid_region((0, 0, 20, 20)) and not ge.valid_region((0, 0, 10, 40)) and not ge.valid_region(None))
check("estimate bytes", ge.estimate_bytes(1920, 1080, 15, 10, 0.5) == 960 * 540 * 3 * 150)
check("human size", ge.human_size(5 * 1024 ** 2) == "5.0 MB" and ge.human_size(2048) == "2 KB")
check("seconds text", ge.seconds_text(3.04) == "3.0 s" and ge.seconds_text(75.5) == "1:15.5")
check("desktop folder exists", ge.desktop_folder().is_dir())

# --- recorder with a fake screen and a fake clock-free run
shots = []
def fake_grab(bbox):
    l, t, r, b = bbox; n = len(shots); shots.append(n)
    return Image.new("RGB", (r - l, b - t), (n * 10 % 255, 50, 90))
rec = ge.Recorder((100, 50, 164, 114), fps=20, seconds=0.5, grab=fake_grab, cursor=False)
t0 = time.time(); rec.start(); rec.join(3)
check("recorder stops by itself at the time limit", not rec.is_alive() and 0.45 < time.time() - t0 < 1.2, time.time() - t0)
check("about fps*seconds frames", 8 <= len(rec.shots) <= 12, len(rec.shots))
fr = rec.frames()
check("frames have sensible lengths", all(0.03 < f.dur < 0.08 for f in fr[:-1]), [round(f.dur, 3) for f in fr])
check("total length matches the time asked", abs(ge.total_seconds(fr) - 0.5) < 0.12, ge.total_seconds(fr))
check("pictures have the area's size", fr[0].img.size == (64, 64))
rec = ge.Recorder((0, 0, 100, 60), fps=50, seconds=30, scale=0.5, grab=lambda b: Image.new("RGB", (100, 60), "red"), cursor=False)
rec.start(); time.sleep(0.2); rec.stop.set(); rec.join(2)
check("stop() ends early; size scaled", not rec.is_alive() and rec.elapsed < 1 and rec.shots[0][1].size == (50, 30))
rec = ge.Recorder((0, 0, 10, 10), fps=10, seconds=1, grab=lambda b: 1 / 0, cursor=False); rec.start(); rec.join(2)
check("a failing screen grab is reported, not raised", rec.error and "ZeroDivision" in rec.error and not rec.shots)
# cursor
rec = ge.Recorder((10, 10, 110, 110), fps=10, seconds=0.15, grab=lambda b: Image.new("RGB", (100, 100), (0, 0, 255)), pointer=lambda: (50, 60), cursor=True)
rec.start(); rec.join(2)
im = rec.shots[0][1]
check("mouse arrow drawn at the pointer", im.getpixel((40 + 1, 50 + 3)) != (0, 0, 255) and im.getpixel((5, 5)) == (0, 0, 255))
rec = ge.Recorder((10, 10, 110, 110), fps=10, seconds=0.15, grab=lambda b: Image.new("RGB", (100, 100), (0, 0, 255)), pointer=lambda: (900, 900), cursor=True)
rec.start(); rec.join(2); check("pointer outside the area draws nothing", rec.shots[0][1].getcolors() == [(10000, (0, 0, 255))])
rec = ge.Recorder((125, 125, 375, 375), fps=10, seconds=0.15, grab=lambda b: Image.new("RGB", (250, 250), (0, 0, 255)), pointer=lambda: (150, 160), pointer_scale=(1.25, 1.25), cursor=True)
rec.start(); rec.join(2); im = rec.shots[0][1]
check("mouse arrow is placed using display scaling (150*1.25-125 = 62, 160*1.25-125 = 75)", im.getpixel((62 + 1, 75 + 3)) != (0, 0, 255) and im.getpixel((30, 30)) == (0, 0, 255))
# slow machine: frames come late but keep their real times
slow = ge.Recorder((0, 0, 10, 10), fps=50, seconds=0.5, grab=lambda b: (time.sleep(0.1), Image.new("RGB", (10, 10)))[1], cursor=False)
slow.start(); slow.join(3)
fs = slow.frames()
check("slow grabbing: durations reflect real time (not 20 ms)", all(f.dur > 0.08 for f in fs[:-1]) and abs(ge.total_seconds(fs) - 0.5) < 0.25, [round(f.dur, 3) for f in fs])

# --- plans
F = lambda *d: [ge.Frame(Image.new("RGB", (8, 8), (i * 20, 0, 0)), x) for i, x in enumerate(d)]
fr = F(.1, .1, .1, .1, .1, .1)
p = ge.build_plan(fr)
check("plain plan: all frames, 100 ms", p == [(i, 100) for i in range(6)], p)
check("trim", ge.build_plan(fr, 2, 4) == [(2, 100), (3, 100), (4, 100)])
check("trim values are clamped", ge.build_plan(fr, -5, 99) == p and ge.build_plan(fr, 4, 1) == [(4, 100)])
check("speed 2x halves the times", ge.build_plan(fr, speed=2) == [(i, 50) for i in range(6)])
check("speed 0.5x doubles them", ge.build_plan(fr, speed=0.5) == [(i, 200) for i in range(6)])
check("reverse", [i for i, _ in ge.build_plan(fr, reverse=True)] == [5, 4, 3, 2, 1, 0])
check("boomerang: forwards then back without repeating the ends", [i for i, _ in ge.build_plan(fr, 0, 3, boomerang=True)] == [0, 1, 2, 3, 2, 1])
check("boomerang of two frames", [i for i, _ in ge.build_plan(fr, 0, 1, boomerang=True)] == [0, 1, 0])
d = ge.build_plan(fr, max_fps=5)
check("max fps drops frames but keeps the total time", [i for i, _ in d] == [0, 2, 4] and sum(m for _, m in d) == 600, d)
check("short frames are never below 20 ms", min(m for _, m in ge.build_plan(F(.001, .001, .001), speed=4)) == 20)
odd = ge.build_plan(F(*[1 / 15] * 30))
check("rounding error doesn't build up (15 fps over 2 s = 2.0 s)", abs(ge.plan_seconds(odd) - 2.0) < 0.03 and set(m for _, m in odd) <= {60, 70}, (ge.plan_seconds(odd), set(m for _, m in odd)))
check("empty list gives an empty plan", ge.build_plan([]) == [])
check("frame start times", [round(x, 2) for x in ge.frame_start_times(F(.1, .2, .3))] == [0, .1, .3])

# --- writing
def screen(i):
    im = Image.new("RGB", (160, 90), (240, 240, 240))
    from PIL import ImageDraw
    d = ImageDraw.Draw(im); d.rectangle([10 + i * 10, 20, 50 + i * 10, 60], fill=(200, 30, 30)); d.text((5, 5), f"{i}", fill=(0, 0, 0))
    return im
fr = [ge.Frame(screen(i), 0.1) for i in range(8)]
out = tempfile.mkdtemp() + "/a.gif"
plan = ge.build_plan(fr)
sec = ge.encode_gif(fr, plan, out)
g = Image.open(out)
check("a GIF is written", g.format == "GIF" and g.n_frames == 8 and g.size == (160, 90), (g.format, getattr(g, "n_frames", 0)))
check("with the right timing", all(f.info["duration"] == 100 for f in ImageSequence.Iterator(Image.open(out))) and abs(sec - .8) < 1e-6)
check("loops forever by default", Image.open(out).info.get("loop") == 0)
ge.encode_gif(fr, plan, out, loop=1); check("play once = no loop block", "loop" not in Image.open(out).info)
ge.encode_gif(fr, plan, out, loop=3); check("3 times = loop count 2", Image.open(out).info.get("loop") == 2)
ge.encode_gif(fr, ge.build_plan(fr, 2, 5), out, scale=.5)
g = Image.open(out); check("trim + resize applied", g.n_frames == 4 and g.size == (80, 45), (g.n_frames, g.size))
big = ge.encode_to_bytes(fr, plan, colors=256); small = ge.encode_to_bytes(fr, plan, scale=.5, colors=16)
check("smaller size / fewer colours gives a smaller file", len(small) < len(big) * 0.6, (len(small), len(big)))
im = Image.open(io.BytesIO(big)); im.seek(0)
check("colours are right (red box stays red)", abs(im.convert("RGB").getpixel((30, 40))[0] - 200) < 12 and im.convert("RGB").getpixel((30, 40))[1] < 60)
check("dither option works", len(ge.encode_to_bytes(fr, plan, dither=True)) > 100)
rev = ge.encode_to_bytes(fr, ge.build_plan(fr, reverse=True))
im = Image.open(io.BytesIO(rev)); im.seek(0)
check("reverse: first picture is the last frame", im.convert("RGB").getpixel((10 + 7 * 10 + 5, 40))[0] > 150)
# identical frames merge into one long frame
same = [ge.Frame(screen(1), 0.1) for _ in range(5)]
g = Image.open(io.BytesIO(ge.encode_to_bytes(same, ge.build_plan(same))))
check("identical frames merge but keep the time", g.n_frames == 1 and g.info["duration"] == 500, (g.n_frames, g.info.get("duration")))
# progress + cancel
seen = []; ge.encode_gif(fr, plan, io.BytesIO(), progress=lambda d, t: seen.append((d, t)))
check("progress reported up to the total", seen[0][0] == 0 and seen[-1] == (8, 8) and all(t == 8 for _, t in seen))
n = []; res = ge.encode_gif(fr, plan, io.BytesIO(), cancelled=lambda: (n.append(1), len(n) > 3)[1])
check("cancel stops the encode", res is None)
check("cancel before the first frame", ge.encode_gif(fr, plan, io.BytesIO(), cancelled=lambda: True) is None)
try: ge.encode_gif(fr, [], io.BytesIO()); check("empty plan refused", False)
except ValueError: check("empty plan refused", True)
one = ge.encode_to_bytes(fr[:1], ge.build_plan(fr[:1])); check("a single frame works", Image.open(io.BytesIO(one)).n_frames == 1)
# a long recording doesn't need all resized frames at once
many = [ge.Frame(screen(i % 8), 0.05) for i in range(120)]
data = ge.encode_to_bytes(many, ge.build_plan(many), scale=.5); check("120 frames", Image.open(io.BytesIO(data)).n_frames >= 8)
print("FAILS:", fails); print("ALL OK" if not fails else "SOME FAILED")
