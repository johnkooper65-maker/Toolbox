"""V36 video editor engine: the timeline, the edits, undo, saving, the ffmpeg command and a real render with ffmpeg."""
import os, sys, tempfile, time, json, subprocess, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
from PIL import Image
from toolbox_app import video_edit_engine as ve, trim_engine as te
from toolbox_app.core import find_ffmpeg, Cancelled
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)
ff = find_ffmpeg()
wd = tempfile.mkdtemp()
def make(name, src, dur, audio=True, size="320x180"):
    p = os.path.join(wd, name)
    cmd = [ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"{src}=size={size}:rate=30"]
    if audio: cmd += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000"]
    cmd += ["-t", str(dur), "-c:v", "libx264", "-pix_fmt", "yuv420p"] + (["-c:a", "aac"] if audio else []) + [p]
    subprocess.run(cmd, check=True); return p
A = make("a.mp4", "testsrc2", 4); B = make("b.mp4", "smptebars", 3, audio=False, size="160x120"); C = make("c.mp4", "rgbtestsrc", 2)
M = os.path.join(wd, "m.wav"); subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000", "-t", "6", M], check=True)
IMG = os.path.join(wd, "p.png"); Image.new("RGB", (200, 100), "#ff8800").save(IMG)
ia, ib, ic = te.probe(A), te.probe(B), te.probe(C)

pr = ve.Project()
check("an empty project has no length", pr.duration == 0 and pr.layout() == [] and pr.index_at(0) is None)
try: ve.export_command(pr, "x.mp4", ff); check("export needs a clip", False)
except ve.EditError as e: check("export needs a clip", "Add a video" in str(e))
pr.add_clip(ia); pr.add_clip(ib); pr.add_clip(ic)
check("three clips in a row", len(pr.clips) == 3 and abs(pr.duration - (ia.duration + ib.duration + ic.duration)) < 1e-6, pr.duration)
check("the clip at a time", pr.index_at(0.5) == 0 and pr.index_at(ia.duration + 0.1) == 1 and pr.index_at(pr.duration) == 2)
check("clip facts", pr.clips[1].has_audio is False and pr.clips[0].width == 320)

# editing
n = len(pr.undo_stack)
check("split", pr.split(2.0) and len(pr.clips) == 4 and abs(pr.clips[0].end - 2.0) < 1e-6 and abs(pr.clips[1].start - 2.0) < 1e-6)
check("split keeps the total length", abs(pr.duration - (ia.duration + ib.duration + ic.duration)) < 1e-6)
check("a split too close to an edge is refused", pr.split(0.02) is False and pr.split(pr.layout()[0][2] - 0.02) is False and len(pr.clips) == 4)
check("split outside everything", pr.split(999) is False)
check("undo a split", pr.undo() and len(pr.clips) == 3 and pr.redo() and len(pr.clips) == 4)
pr.undo()
check("ripple delete", pr.delete(1) and len(pr.clips) == 2 and abs(pr.duration - (ia.duration + ic.duration)) < 1e-6)
pr.undo()
check("move a clip", pr.move(2, 0) and pr.clips[0].path == C and pr.clips[0].trans_kind == "cut")
pr.undo()
check("duplicate", pr.duplicate(0) and len(pr.clips) == 4 and pr.clips[1].path == A); pr.undo()
check("speed changes the length", pr.set_prop(0, "speed", 2.0) and abs(pr.clips[0].duration - ia.duration / 2) < 1e-6)
check("speed is kept in range", pr.set_prop(0, "speed", 100) and pr.clips[0].speed == 8.0 and pr.set_prop(0, "speed", 0.0001) and pr.clips[0].speed == 0.1)
pr.set_prop(0, "speed", 1.0)
check("unknown or locked settings are refused", not pr.set_prop(0, "path", "x") and not pr.set_prop(0, "nope", 1) and not pr.set_prop(9, "speed", 2))
check("same value is not an edit", not pr.set_prop(0, "speed", 1.0))
check("volume / fade / colour are cleaned", pr.set_prop(0, "volume", -5) and pr.clips[0].volume == 0.0 and pr.set_prop(0, "contrast", 99) and pr.clips[0].contrast == 3.0 and pr.set_prop(0, "turn", 45) and pr.clips[0].turn == 0)
pr.set_prop(0, "volume", 1.0); pr.set_prop(0, "contrast", 1.0)
check("trim the edges", pr.trim_to(0, 1.0, "in") and abs(pr.clips[0].start - 1.0) < 1e-6 and pr.trim_to(0, 2.5, "out") and abs(pr.clips[0].end - 3.5) < 1e-6, (pr.clips[0].start, pr.clips[0].end))
check("a range can't go past the file or below the minimum", pr.set_range(0, 0, 999) and pr.clips[0].end == ia.duration and pr.set_range(0, 3.99, 3.995) and pr.clips[0].end - pr.clips[0].start >= ve.MIN_CLIP - 1e-9)
pr.set_range(0, 0, ia.duration)
check("the first clip can't have a transition", pr.set_prop(0, "trans_kind", "crossfade") and pr.clips[0].trans_kind == "cut")
check("a cross-fade overlaps the clips", pr.set_prop(1, "trans_kind", "crossfade") and pr.set_prop(1, "trans_seconds", 1.0) and abs(pr.duration - (ia.duration + ib.duration + ic.duration - 1.0)) < 1e-6, pr.duration)
check("snap points are the clip edges", len(pr.snap_points()) >= 4 and pr.snap_points()[0] == 0.0)
pr.set_prop(1, "trans_kind", "cut")
# text, music, canvas
ti = pr.add_text("Hello\nworld", 0.5, 2.5); pr.set_text(ti, x=2.0, size=500, color="red")
t = pr.texts[0]
check("text is cleaned", t.x == 1.0 and t.size == 40.0 and t.color == "#ffffff" and t.end > t.start)
pic = ve.text_picture(pr.texts[0], 720)
check("the text picture is transparent with some text", pic.mode == "RGBA" and pic.width > 20 and pic.getchannel("A").getbbox() is not None)
mi = pr.add_music(M, 6.0, 1.0); pr.set_music(mi, volume=9, src_end=99, fade_out=1.0)
check("music is cleaned", pr.music[0].volume == 4.0 and pr.music[0].src_end == 6.0 and pr.music[0].start == 1.0)
pr.set_music(mi, volume=0.5)
pr.set_canvas((1280, 720), 25)
check("canvas + fps", pr.canvas == (1280, 720) and pr.fps == 25)
pr.set_canvas((1920, 1080), 99); check("a wrong fps is ignored", pr.fps == 25)
check("an image clip", pr.add_clip(IMG, index=0) == 0 and pr.clips[0].image and pr.clips[0].duration == ve.IMAGE_SECONDS and not pr.clips[0].has_audio)
try: pr.add_clip(os.path.join(wd, "a.mp4")); check("a video path is not an image", False)
except ve.EditError: check("a video path is not an image", True)
pr.delete(0)
# saving
f = pr.save(os.path.join(wd, "proj"))
check("saved as .tbxvid", f.endswith(".tbxvid") and os.path.isfile(f) and not pr.dirty)
pr2 = ve.Project.load(f)
a_, b_ = json.loads(ve.project_key(pr2)), json.loads(ve.project_key(pr))
check("loading gives the same project", a_ == b_, [(k, a_[k], b_[k]) for k in a_ if a_[k] != b_[k]][:1])
check("nothing is missing", pr.missing() == [])
d = json.load(open(f)); d["clips"][0]["path"] = "/gone.mp4"; d["clips"][0]["speed"] = "abc"; d["canvas"] = "junk"
json.dump(d, open(f, "w"))
pr3 = ve.Project.load(f)
check("a damaged project loads safely, missing files are listed", pr3.clips[0].speed == 1.0 and pr3.canvas == (1920, 1080) and "/gone.mp4" in pr3.missing())
open(f, "w").write("not json")
try: ve.Project.load(f); check("a broken project file is refused", False)
except ve.EditError: check("a broken project file is refused", True)
check("atempo chains", ve.atempo_chain(4.0).count("atempo") == 2 and ve.atempo_chain(0.25).count("atempo") == 2 and ve.atempo_chain(1.5) == "atempo=1.500000")

# the command and a real render
def render(pr, name, **kw):
    out = os.path.join(wd, name); got = []
    ve.export(pr, out, progress=lambda f: got.append(f), **kw)
    return out, got
def dur(p): return te.probe(p).duration
p1 = ve.Project(); p1.add_clip(ia, start=0, end=2.0); p1.add_clip(ib, start=0, end=1.5); p1.add_clip(ic, start=0, end=1.0)
p1.set_canvas((640, 360), 30)
out, got = render(p1, "r1.mp4")
inf = te.probe(out)
check("render: cuts (three clips, one without sound)", abs(inf.duration - 4.5) < 0.3 and inf.width == 640 and inf.height == 360 and inf.has_audio, (inf.duration, inf.width, inf.height))
check("render: progress goes up to 1", got and got[-1] == 1.0 and got == sorted(got))
p1.set_prop(1, "trans_kind", "crossfade"); p1.set_prop(1, "trans_seconds", 0.5)
p1.set_prop(2, "trans_kind", "fade"); p1.set_prop(2, "trans_seconds", 0.4)
out, _ = render(p1, "r2.mp4")
check("render: cross-fade shortens, dip to black stays", abs(dur(out) - (4.5 - 0.5)) < 0.3, dur(out))
p1.set_prop(0, "speed", 2.0); p1.set_prop(0, "flip", True); p1.set_prop(0, "turn", 90); p1.set_prop(0, "brightness", 0.2); p1.set_prop(0, "saturation", 0.0); p1.set_prop(0, "fade_in", 0.3)
p1.set_prop(2, "volume", 0.5); p1.set_prop(0, "muted", True)
p1.add_text("Hi there", 0.2, 1.5); p1.add_music(M, 6.0, 0.5); p1.set_music(0, fade_in=0.2, fade_out=0.5)
out, _ = render(p1, "r3.mp4")
check("render: speed, flip, turn, colour, text, music, fades", abs(dur(out) - p1.duration) < 0.35 and te.probe(out).has_audio, (dur(out), p1.duration))
im = ve.frame_at(p1, 0.5, 320)
check("a preview picture is made", im is not None and im.size == (320, 180), im and im.size)
a_sig = te.frame_at(te.probe(out), 0.8, 320)
check("the preview picture can be compared to the render", a_sig is not None)
# image clip and the same file used twice
p2 = ve.Project(); p2.add_clip(IMG); p2.add_clip(ia, start=0, end=1.0); p2.add_clip(ia, start=2.0, end=3.0); p2.set_canvas((320, 180), 24)
p2.set_prop(0, "speed", 1.0); p2.set_range(0, 0, 1.5)
out, _ = render(p2, "r4.mp4", quality="Small file")
check("render: a picture, and one file used twice", abs(dur(out) - 3.5) < 0.35, dur(out))
p2.set_range(0, 0, 1.5)
out, _ = render(p2, "r5.webm", fmt="webm")
check("render: webm", os.path.isfile(out) and dur(out) > 3)
# the preview copy
cmd, total = ve.export_command(p1, os.path.join(wd, "pv.mp4"), ff, preview=True)
check("preview is small and fast", "ultrafast" in cmd and any(("scale=640:" in x) for x in cmd if isinstance(x, str)), [x for x in cmd if 'scale' in x][:1])
# cancel
stop = threading.Event()
big = ve.Project(); big.add_clip(ia); big.set_canvas((3840, 2160), 60)
for _ in range(3): big.add_clip(ia)
def later(): time.sleep(0.6); stop.set()
threading.Thread(target=later, daemon=True).start()
outc = os.path.join(wd, "cancel.mp4")
try: ve.export(big, outc, stop=stop); check("cancel stops the render", False)
except Cancelled: check("cancel stops the render", not os.path.exists(outc))
# a broken source
bad = ve.Project(); bad.add_clip(ia); bad.clips[0].path = os.path.join(wd, "nothing.mp4")
try: ve.export(bad, os.path.join(wd, "bad.mp4")); check("a missing file is a plain message", False)
except ve.EditError as e: check("a missing file is a plain message", "could not be made" in str(e))
check("no half file is left", not os.path.exists(os.path.join(wd, "bad.mp4")))
check("pipe commands", "-f" in ve.audio_pcm_command("x.mp4", ff) and "rawvideo" in ve.video_pcm_command("x.mp4", 64, 36, 15, ff))
check("format_time", ve.format_time(65.5) == "1:05.50" and ve.format_time(3725) == "1:02:05.00")
print("FAILS:", FAILS)
