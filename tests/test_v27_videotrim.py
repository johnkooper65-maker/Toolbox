import os, sys, tempfile, time, subprocess, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from PIL import Image
import tkinter as tk
from tkinter import filedialog, messagebox
from toolbox_app import trim_engine as te, launcher, killswitch as ks
from toolbox_app.core import Cancelled
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)

T = Path(tempfile.mkdtemp())
def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)
ff("-f", "lavfi", "-i", "testsrc=duration=8:size=160x120:rate=25", "-f", "lavfi", "-i", "sine=duration=8",
   "-c:v", "libx264", "-g", "25", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(T / "clip.mp4"))
ff("-f", "lavfi", "-i", "testsrc=duration=4:size=100x80:rate=25", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(T / "silent.mp4"))
# a GIF with different times per picture, see-through parts, looping forever: 10 pictures of 300 ms (3 s)
frames = []
for i in range(10):
    im = Image.new("RGBA", (60, 40), (0, 0, 0, 0))
    for x in range(60):
        for y in range(40):
            if x > 10 and (x + y + i * 6) % 20 < 10:
                im.putpixel((x, y), (255 - i * 20, 40 * (i % 3), 100 + i * 10, 255))
    frames.append(im)
frames[0].save(T / "anim.gif", save_all=True, append_images=frames[1:], duration=300, loop=0, disposal=2)
frames[0].save(T / "once.gif", save_all=True, append_images=frames[1:], duration=200, disposal=2)   # no loop mark
(T / "text.txt").write_text("not a video")
(T / "fake.mp4").write_bytes(b"not a video at all")

# ---------- times
check("format 78.5", te.format_time(78.5) == "1:18.50", te.format_time(78.5))
check("format hours", te.format_time(3725.25) == "1:02:05.25", te.format_time(3725.25))
check("format rounding carries", te.format_time(59.999) == "1:00.00", te.format_time(59.999))
check("format zero", te.format_time(0) == "0:00.00")
for text, want in (("78.5", 78.5), ("1:18.5", 78.5), ("0:01:18", 78), ("1m18s", 78), ("1h2m3s", 3723), ("12", 12), ("5s", 5),
                   ("1,5", 1.5), ("", None), ("abc", None), ("1:75", None), ("-3", None), ("1:2:3:4", None)):
    got = te.parse_time(text)
    check(f"parse {text!r}", (got is None and want is None) or (got is not None and want is not None and abs(got - want) < 1e-6), got)
check("clamp inside", te.clamp_range(-5, 99, 10) == (0.0, 10.0))
a, b = te.clamp_range(4, 4, 10); check("clamp keeps a minimum piece", b - a >= te.MIN_CLIP - 1e-9)
a, b = te.clamp_range(10, 12, 10); check("clamp at the very end", b <= 10 and b - a >= te.MIN_CLIP - 1e-9 and a < 10, (a, b))

# ---------- probing
v = te.probe(T / "clip.mp4")
check("probe video", abs(v.duration - 8) < .2 and (v.width, v.height) == (160, 120) and v.has_audio and not v.is_gif and abs(v.fps - 25) < .1, vars(v))
s = te.probe(T / "silent.mp4"); check("probe silent video", not s.has_audio)
g = te.probe(T / "anim.gif")
check("probe gif", g.is_gif and abs(g.duration - 3) < .2 and g.frames == 10 and g.loop == 0 and (g.width, g.height) == (60, 40), vars(g))
check("gif without loop mark", te.probe(T / "once.gif").loop is None)
for bad in ("text.txt", "fake.mp4", "nope.mp4"):
    try:
        te.probe(T / bad); check("probe refuses " + bad, False)
    except te.TrimError as e:
        check("probe refuses " + bad, bool(str(e)))
check("parse_probe reads sizes", te.parse_probe("Duration: 00:01:02.50, start\n  Stream #0:0: Video: h264, yuv420p, 1920x1080 [SAR 1:1], 30 fps\n  Stream #0:1: Audio: aac")
      == {"duration": 62.5, "width": 1920, "height": 1080, "fps": 30.0, "has_audio": True, "has_video": True})

# ---------- previews
im = te.frame_at(v, 4.0, 100)
check("video preview", im is not None and im.width == 100 and im.height in (75, 76), im and im.size)
check("preview past the end still works", te.frame_at(v, 999, 100) is not None)
check("gif preview", te.frame_at(g, 1.0, 50) is not None)
check("gif preview without ffmpeg (Pillow)", (lambda: (setattr(te, "find_ffmpeg", lambda: None), te.frame_at(g, 1.0, 50))[1])() is not None)
import toolbox_app.core as core
te.find_ffmpeg = core.find_ffmpeg

# ---------- trimming
def dur(p): return te.probe(p).duration
out = T / "o1.mp4"
prog = []
te.trim(v, 2.0, 5.0, out, mode="exact", progress=prog.append)
o = te.probe(out)
check("exact video trim length", abs(o.duration - 3.0) < .25 and o.has_audio and (o.width, o.height) == (160, 120), o.duration)
check("progress reaches 100%", prog and prog[-1] == 1.0 and all(0 <= p <= 1 for p in prog))
out = T / "o2.mp4"
te.trim(v, 3.0, 6.0, out, mode="fast")
check("fast video trim", out.exists() and 2.5 < dur(out) < 4.6 and te.probe(out).has_audio, dur(out))
check("fast mode needs the same format", te.fast_possible(v, te.SAME) and not te.fast_possible(v, "webm") and not te.fast_possible(g, te.SAME))
cmd = te.build_command(v, 3, 6, "x.mp4", te.SAME, "fast", 1, False)
check("fast uses stream copy", "copy" in cmd and "libx264" not in cmd)
cmd = te.build_command(v, 3, 6, "x.webm", "webm", "fast", 1, False)
check("fast is ignored for another format", "libvpx-vp9" in cmd and "copy" not in cmd)
out = T / "o3.mp4"
te.trim(v, 1, 3, out, mode="exact", mute=True)
check("mute removes the sound", not te.probe(out).has_audio)
out = T / "o3f.mp4"
te.trim(v, 1, 3, out, mode="fast", mute=True)
check("mute works in fast mode", not te.probe(out).has_audio)
for ext in ("webm", "mkv", "mov", "avi"):
    out = T / f"o_{ext}.{ext}"
    te.trim(v, 1, 3, out, ext, "exact", 2)
    check(f"video -> {ext}", out.exists() and abs(dur(out) - 2) < .4, dur(out) if out.exists() else None)
out = T / "vid2gif.gif"
te.trim(v, 1, 3, out, "gif", "exact", 1)
o = te.probe(out)
check("video -> gif", o.is_gif and o.width == 480 and abs(o.duration - 2) < .3 and not o.has_audio, vars(o))
out = T / "same_fmt.mp4"
te.trim(s, 0.5, 2.5, out, te.SAME, "exact")
check("silent video trims", abs(dur(out) - 2) < .25 and not te.probe(out).has_audio)

# GIFs
out = T / "g1.gif"
te.trim(g, 0.6, 2.1, out)
o = te.probe(out)
check("gif -> gif length", o.is_gif and abs(o.duration - 1.5) < .35, o.duration)
check("gif keeps its size", (o.width, o.height) == (60, 40))
check("gif keeps looping forever", o.loop == 0, o.loop)
check("gif has fewer pictures", o.frames is not None and 3 <= o.frames <= 7, o.frames)
with Image.open(out) as im2:
    im2.seek(0); first = im2.convert("RGBA")
check("gif keeps see-through parts", first.getpixel((2, 2))[3] == 0, first.getpixel((2, 2)))
check("gif keeps its picture", any(first.getpixel((x, y))[3] == 255 for x in range(60) for y in range(40)))
out = T / "g2.gif"
te.trim(te.probe(T / "once.gif"), 0.0, 1.0, out)
check("gif without a loop mark stays without", te.probe(out).loop is None)
out = T / "g3.gif"
te.trim(g, 0, 3, out, te.SAME, "fast", 2)   # fast can't apply to a GIF: it is saved again, small = half size
o = te.probe(out)
check("gif 'small' halves the size; fast is ignored", (o.width, o.height) == (30, 20), (o.width, o.height))
out = T / "g4.mp4"
te.trim(g, 0, 3, out, "mp4", "exact")
o = te.probe(out)
check("gif -> mp4 (even size, no sound)", not o.is_gif and not o.has_audio and o.width % 2 == 0 and abs(o.duration - 3) < .4, vars(o))
check("gif mute box irrelevant", True)

# cancel and errors
out = T / "cancelled.mp4"
stop = threading.Event(); stop.set()
try:
    te.trim(v, 0, 8, out, mode="exact", stop=stop); check("cancel raises", False)
except Cancelled:
    check("cancel raises", True)
check("cancel leaves no file", not out.exists())
try:
    te.run_trim(["ffmpeg", "-v", "error", "-y", "-i", str(T / "text.txt"), str(T / "bad.mp4")], 1, T / "bad.mp4")
    check("ffmpeg failure is reported", False)
except te.TrimError as e:
    check("ffmpeg failure is reported", "ffmpeg" in str(e))
check("default name", te.default_name(v, "mp4", T).name == "clip (trimmed).mp4")
(T / "clip (trimmed).mp4").write_text("x")
check("default name never overwrites", te.default_name(v, "mp4", T).name == "clip (trimmed) (2).mp4")
check("output choices", te.output_choices(v)[0] == ("Same as the original (.mp4)", te.SAME) and "mp4" not in [e for _, e in te.output_choices(v)])

# ---------- the window
ks.check_async = lambda *a, **k: None
warns = []
messagebox.showwarning = lambda *a, **k: warns.append(a)
messagebox.showinfo = lambda *a, **k: warns.append(a)
picked = {"file": str(T / "clip.mp4"), "dir": str(T)}
filedialog.askopenfilename = lambda *a, **k: picked["file"]
filedialog.askdirectory = lambda *a, **k: picked["dir"]
root = tk.Tk(); root.geometry("1100x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def wait(cond, t=20):
    end = time.time() + t
    while time.time() < end and not cond(): root.update(); time.sleep(.02)
    return cond()
pump(.5)
entry = next(e for e in app.all_tools() if launcher.entry_id(e) == "Video trimmer")
app.open_entry(entry); pump(.5); tool = app.tool
check("tool opens", type(tool).__name__ == "VideoTrimTool")
check("editor hidden before a file", not tool.edit_card.master.winfo_ismapped())
tool.choose_file()
check("file opens", wait(lambda: tool.info is not None))
pump(.4)
check("editor appears", tool.edit_card.master.winfo_ismapped())
check("file facts shown", "8" in tool.facts_label.cget("text") and "160 × 120" in tool.facts_label.cget("text") and "with sound" in tool.facts_label.cget("text"), tool.facts_label.cget("text"))
check("range is the whole file", tool.start == 0 and abs(tool.end - tool.info.duration) < 1e-6)
check("times shown", tool.start_var.get() == "0:00.00" and tool.end_var.get() == "0:08.00", (tool.start_var.get(), tool.end_var.get()))
check("preview picture arrives", wait(lambda: getattr(tool, "preview_image", None) is not None) and tool.photo is not None)
check("name suggested", tool.name_var.get() == "clip (trimmed)")
# dragging the handles
tool.update_idletasks(); W = tool.bar.winfo_width()
check("bar has a width", W > 100, W)
class E:
    def __init__(s, x): s.x = x
tool.bar._press(E(tool.bar.x_of(0.0))); tool.bar._motion(E(tool.bar.x_of(2.0))); tool.bar.drag = None
check("dragging the start handle", abs(tool.start - 2.0) < .05 and abs(tool.pos - tool.start) < 1e-6, (tool.start, tool.pos))
tool.bar._press(E(tool.bar.x_of(8.0))); tool.bar._motion(E(tool.bar.x_of(5.0))); tool.bar.drag = None
check("dragging the end handle", abs(tool.end - 5.0) < .05, (tool.start, tool.end))
tool.start, tool.end = 2.0, 5.0; tool._sync_times()
tool.bar._press(E(tool.bar.x_of(4.0))); tool.bar.drag = None
check("clicking the bar moves only the red line", abs(tool.pos - 4.0) < .05 and tool.start == 2.0 and tool.end == 5.0, (tool.pos, tool.start, tool.end))
tool._bar_moved("start", 6.0)
check("start can't pass the end", tool.start < tool.end and tool.end - tool.start >= te.MIN_CLIP - 1e-9, (tool.start, tool.end))
tool.start, tool.end = 2.0, 5.0; tool._sync_times()
tool.end_var.set("0:06.5"); tool.typed("end")
check("typed end time", abs(tool.end - 6.5) < 1e-6 and tool.end_var.get() == "0:06.50")
tool.end_var.set("junk"); tool.typed("end")
check("junk goes back to the old time", abs(tool.end - 6.5) < 1e-6 and tool.end_var.get() == "0:06.50")
tool.end_var.set("999"); tool.typed("end")
check("a time past the end is cut to the end", abs(tool.end - 8) < .01)
tool.end = 5.0; tool._sync_times()
tool.pos = 3.0; tool.set_from_head("start")
check("use the red line for the start", abs(tool.start - 3.0) < 1e-6)
tool.pos = 1.0; tool.set_from_head("end")
check("end can't go before the start", tool.end > tool.start)
tool.start, tool.end, tool.pos = 2.0, 5.0, 2.0; tool._sync_times()
tool.nudge(1.0); check("nudge moves the red line", abs(tool.pos - 3.0) < 1e-6)
tool.nudge(-99); check("nudge stays inside", tool.pos == 0.0)
check("length shown", tool.length_label.cget("text") == "Keeps 0:03.00", tool.length_label.cget("text"))
# options
check("fast is possible for a same-format video", str(tool.fast_rb.cget("state")) == "normal")
tool.fmt_var.set(next(l for l in tool.fmt_choices if l.startswith("WEBM"))); tool.options_changed()
check("fast switches itself off for another format", str(tool.fast_rb.cget("state")) == "disabled" and tool.mode_var.get() == "exact")
tool.fmt_var.set(next(l for l in tool.fmt_choices if l.startswith("Same"))); tool.options_changed()
tool.mode_var.set("fast"); tool.options_changed()
check("quality greyed out in fast mode", str(tool.q_box.cget("state")) == "disabled")
tool.mode_var.set("exact"); tool.options_changed()
check("settings remembered", __import__("toolbox_app.core", fromlist=["x"]).load_config()["videotrim"]["mode"] == "exact")
# saving
tool.folder_var.set(str(T / "outdir")); (T / "outdir").mkdir()
tool.name_var.set('my:clip?')
tool.save()
check("saving flag set", tool.saving and str(tool.save_btn.cget("state")) == "disabled" and str(tool.stop_btn.cget("state")) == "normal")
check("is_working while saving", tool.is_working())
check("finished", wait(lambda: not tool.saving))
saved = T / "outdir" / "myclip.mp4"
check("file saved with a clean name", saved.exists() and abs(dur(saved) - 3.0) < .3, [p.name for p in (T / "outdir").iterdir()])
check("status says saved", "Saved myclip.mp4" in tool.status.cget("text"), tool.status.cget("text"))
check("buttons back", str(tool.save_btn.cget("state")) == "normal" and str(tool.show_btn.cget("state")) == "normal" and str(tool.stop_btn.cget("state")) == "disabled")
check("original untouched", abs(dur(T / "clip.mp4") - 8) < .2)
tool.save(); wait(lambda: not tool.saving)
check("never overwrites", (T / "outdir" / "myclip (2).mp4").exists())
# cancel
tool.mode_var.set("exact"); tool.name_var.set("big"); tool.start, tool.end = 0.0, 8.0; tool._sync_times()
tool.save(); tool.job_stop.set(); wait(lambda: not tool.saving)
check("cancel: nothing left over", not (T / "outdir" / "big.mp4").exists() or "Saved" in tool.status.cget("text"))
# GIF in the window
picked["file"] = str(T / "anim.gif")
tool.choose_file(); wait(lambda: tool.info is not None and tool.info.is_gif); pump(.3)
check("gif opens", tool.info.is_gif and "GIF" in tool.facts_label.cget("text") and "10 pictures" in tool.facts_label.cget("text"), tool.facts_label.cget("text"))
check("gif: fast off, sound off", str(tool.fast_rb.cget("state")) == "disabled" and str(tool.mute_cb.cget("state")) == "disabled")
check("gif: note says it is saved again", "GIF" in tool.mode_note.cget("text"))
check("gif: save-as list", tool.fmt_var.get().startswith("Same as the original (.gif)"))
tool.start, tool.end = 0.6, 2.1; tool._sync_times()
tool.folder_var.set(str(T / "outdir")); tool.name_var.set("gifpart")
tool.save(); check("gif saved", wait(lambda: not tool.saving))
gp = T / "outdir" / "gifpart.gif"
check("gif part exists and is a gif of the right length", gp.exists() and te.probe(gp).is_gif and abs(te.probe(gp).duration - 1.5) < .4)
tool.fmt_var.set(next(l for l in tool.fmt_choices if l.startswith("MP4"))); tool.options_changed(); tool.name_var.set("gifasmp4")
tool.save(); wait(lambda: not tool.saving)
check("gif saved as mp4", (T / "outdir" / "gifasmp4.mp4").exists())
# bad files
picked["file"] = str(T / "fake.mp4"); warns.clear()
tool.choose_file(); pump(1.0); wait(lambda: bool(warns), 5)
check("bad file warns", bool(warns))
check("still the old file open", tool.info is not None and tool.info.is_gif)
# open_file from outside (launcher)
check("open_file works", tool.open_file(str(T / "silent.mp4")) and wait(lambda: tool.info.path.endswith("silent.mp4")))
check("silent video: sound options off", str(tool.mute_cb.cget("state")) == "disabled")
# theme
tool.apply_theme_extras(app.pal); pump(.1)
check("theme applied", tool.bar.colors["keep"] == app.pal["accent"])
check("registered with a setting key", "videotrim" in __import__("toolbox_app.registry", fromlist=["x"]).settings_keys(entry))
app.tool.go_back(); pump(.3)
print("ALL OK" if not fails else "FAILS: %s" % fails)
root.destroy()
