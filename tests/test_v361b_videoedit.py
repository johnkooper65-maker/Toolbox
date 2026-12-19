"""V36.1b Video editor fixes: upright phone pictures/videos, portrait preview, timeline drag/scrub/trim/zoom, drag and drop from Explorer."""
import os, sys, tempfile, time, subprocess, types, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
from PIL import Image, ImageDraw, ImageStat
from toolbox_app import video_edit_engine as ve, trim_engine as te, theme, filedrop
from toolbox_app.tools import videotrim as vt, videoedit as vx
from toolbox_app.core import find_ffmpeg
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)
messagebox.askyesno = lambda *a, **k: True
messagebox.showwarning = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
ff = find_ffmpeg(); wd = tempfile.mkdtemp()
def run(*a): subprocess.run([ff, "-y", "-loglevel", "error", *a], check=True)
def make(name, src, dur, size="320x180", audio=True):
    p = os.path.join(wd, name)
    cmd = ["-f", "lavfi", "-i", f"{src}=size={size}:rate=30"] + (["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000"] if audio else [])
    run(*cmd, "-t", str(dur), "-c:v", "libx264", "-pix_fmt", "yuv420p", *(["-c:a", "aac"] if audio else []), p); return p
A, B, C = make("a.mp4", "testsrc2", 4), make("b.mp4", "smptebars", 3, audio=False), make("c.mp4", "testsrc", 2)
raw = make("raw.mp4", "testsrc2", 3, size="320x180", audio=False)
ROT = os.path.join(wd, "rot.mp4"); run("-display_rotation", "90", "-i", raw, "-c", "copy", ROT)
# a phone photo: stored sideways (1600x1200) with the 'turn me' note (6) so it is SEEN as 1200x1600 with horizontal stripes
im = Image.new("RGB", (1600, 1200), "#103050"); d = ImageDraw.Draw(im)
for i in range(0, 1600, 100): d.rectangle([i, 0, i + 50, 1200], fill=(40 + i // 10, 90, 160))
ex = Image.Exif(); ex[0x0112] = 6
PHOTO = os.path.join(wd, "photo.jpg"); im.save(PHOTO, exif=ex, quality=92)
PORTRAIT = os.path.join(wd, "portrait.png"); Image.new("RGB", (540, 960), "#336699").save(PORTRAIT)
PLAIN = os.path.join(wd, "plain.png"); Image.new("RGB", (200, 100), "#ff8800").save(PLAIN)
M = os.path.join(wd, "m.wav"); run("-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000", "-t", "5", M)

# ================================================================== engine
check("probe: a phone video stored sideways reports the size it is SEEN at",
      te.parse_probe("Duration: 00:00:04.00\n Stream #0:0: Video: h264, 960x540, 30 fps\n    displaymatrix: rotation of -90.00 degrees")["width"] == 540)
p2 = te.parse_probe("Duration: 00:00:04.00\n Stream #0:0: Video: h264, 960x540, 30 fps\n   Metadata:\n     rotate          : 270")
check("probe: the older 'rotate' note too", (p2["width"], p2["height"]) == (540, 960), p2)
p3 = te.parse_probe("Duration: 00:00:04.00\n Stream #0:0: Video: h264, 960x540, 30 fps\n    displaymatrix: rotation of 180.00 degrees")
check("probe: upside-down keeps the size", (p3["width"], p3["height"]) == (960, 540))
check("probe: no note, no change", (te.parse_probe("Duration: 00:00:04.00\n Stream #0:0: Video: h264, 960x540, 30 fps")["width"]) == 960)
r = te.probe(ROT)
check("probe of a real sideways video", (r.width, r.height) == (180, 320), (r.width, r.height))
check("image size follows the turn note", ve.image_size(PHOTO) == (1200, 1600) and ve.image_size(PLAIN) == (200, 100), ve.image_size(PHOTO))
pr = ve.Project(); pr.add_clip(PHOTO)
check("a clip made from the photo is upright", (pr.clips[0].width, pr.clips[0].height) == (1200, 1600))
c0 = pr.clips[0]
pic = ve._source_frame(c0, 0, 400)
check("its picture is upright (taller than wide) with horizontal stripes", pic is not None and pic.height > pic.width and
      ImageStat.Stat(pic.resize((1, 40))).stddev[2] > 5 + ImageStat.Stat(pic.resize((40, 1))).stddev[2], (pic.size if pic else None))
up = ve.upright_path(PHOTO, wd)
check("a turned copy for ffmpeg", up != PHOTO and os.path.isfile(up) and Image.open(up).size == (1200, 1600))
check("a normal picture is used as it is", ve.upright_path(PLAIN, wd) == PLAIN)
th = ve.thumbnail(c0, 96, height=54)
check("a thumbnail of an upright picture fits the track height", th is not None and th.height <= 54 and th.width <= 96, th.size if th else None)
# export of the photo comes out upright
pr.set_canvas((360, 640), 24); outp = os.path.join(wd, "photo_out.mp4")
ve.export(pr, outp, quality="Small file")
oi = te.probe(outp); fr = te.frame_at(oi, 1.0, 360).convert("RGB")
check("the exported photo is upright", (oi.width, oi.height) == (360, 640) and
      ImageStat.Stat(fr.resize((1, 40))).stddev[2] > 5 + ImageStat.Stat(fr.resize((40, 1))).stddev[2], (oi.width, oi.height))
# a picture with a speed keeps its length
pr2 = ve.Project(); pr2.add_clip(PLAIN); pr2.set_prop(0, "speed", 2.0); pr2.set_canvas((320, 180), 24)
outp2 = os.path.join(wd, "speed_out.mp4"); ve.export(pr2, outp2, quality="Small file")
check("a picture at 2x lasts half as long (in the file as on the timeline)", abs(pr2.duration - 2.5) < 0.01 and abs(te.probe(outp2).duration - 2.5) < 0.3, te.probe(outp2).duration)
pr3 = ve.Project()
for f in (A, B, C): pr3.add_clip(te.probe(f))
n = len(pr3.undo_stack)
pr3.move(0, 2, record=False)
check("a move without its own undo step", len(pr3.undo_stack) == n and [Path(c.path).name for c in pr3.clips] == ["b.mp4", "c.mp4", "a.mp4"])
pr3.move(2, 0)
check("a normal move still has one", len(pr3.undo_stack) == n + 1)

# ================================================================== the window
root = tk.Tk(); root.geometry("1250x900+0+0")
tool = vt.VideoTrimTool(root, lambda: None); tool.pack(fill="both", expand=True)
ed = tool.editor
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=25):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
def ev(x, y): return types.SimpleNamespace(x=x, y=y, x_root=x, y_root=y, delta=120)
pump(.6)
theme.apply_theme_tree(tool, theme.PALETTES["dark"]); tool.apply_theme_extras(theme.PALETTES["dark"]); pump(.3)
tool.nb.select(tool.edit_scroll); pump(.5)
def fresh():
    ed._canvas_user = False
    ed.new_project(); ed.media = []; ed.refresh_bin(); pump(.2)
    ed.project.set_canvas((1920, 1080), 30); ed.refresh(); pump(.2)

# ---- portrait
fresh()
ed.import_media([PORTRAIT]); ed.add_media(PORTRAIT); pump(.5)
check("a portrait picture sets the Vertical picture size", ed.project.canvas == (1080, 1920), ed.project.canvas)
check("and the preview grows taller", int(float(ed.view.cget("height"))) == vx.VIEW_H["tall"])
pump(.5)
bw, bh = ed._box()
check("the picture box has the picture's shape (not the whole canvas)", abs(bw / bh - 9 / 16) < 0.02 and bw < ed.view.winfo_width() / 2, (bw, bh, ed.view.winfo_width()))
check("the preview is made as wide as the box", until(lambda: ed.frame_img is not None, 10) and ed._frame_w == max(160, min(960, bw)) and abs(ed.frame_img.width / ed.frame_img.height - 9 / 16) < 0.02, (ed._frame_w, ed.frame_img.size if ed.frame_img else None))
vb = ed.view_box
check("and sits inside the view", vb[0] >= 0 and vb[1] >= 0 and vb[0] + vb[2] <= ed.view.winfo_width() and vb[1] + vb[3] <= ed.view.winfo_height(), vb)
ed.set_canvas("1080p (1920 x 1080)", 30); pump(.5)
check("a wide picture size gets the shorter preview back", int(float(ed.view.cget("height"))) == vx.VIEW_H["wide"] and abs(ed._box()[0] / ed._box()[1] - 16 / 9) < 0.03)
ed.set_canvas("Square (1080 x 1080)", 30); pump(.3)
check("a square one a middle height", int(float(ed.view.cget("height"))) == vx.VIEW_H["square"])
# a resized window: the picture is scaled to the new box at once
ed.view.configure(height=vx.VIEW_H["wide"]); ed.set_canvas("Vertical (1080 x 1920)", 30); ed.view.configure(height=300); root.update(); pump(.5)
bw, bh = ed._box()
check("the picture keeps its shape in whatever box there is", abs(ed.view_box[2] / ed.view_box[3] - 9 / 16) < 0.03)

# ---- phone photo / video
fresh(); ed.import_media([PHOTO]); ed.add_media(PHOTO); pump(.4)
check("a phone photo is taken as upright (Vertical size)", ed.project.canvas == (1080, 1920) and (ed.project.clips[0].width, ed.project.clips[0].height) == (1200, 1600))
until(lambda: ed.frame_img is not None, 10)
check("and the preview shows it upright", ed.frame_img is not None and ImageStat.Stat(ed.frame_img.resize((1, 40))).stddev[2] > 5 + ImageStat.Stat(ed.frame_img.resize((40, 1))).stddev[2])
fresh(); ed.import_media([ROT]); ed.add_media(ROT); pump(.4)
check("a video stored sideways gets the Vertical size", ed.project.canvas == (1080, 1920) and (ed.project.clips[0].width, ed.project.clips[0].height) == (180, 320))
# the first clip must not override a size the person picked
fresh(); ed.set_canvas("Square (1080 x 1080)", 30); ed.import_media([A]); ed.add_media(A); pump(.3)
check("a chosen picture size is kept when the first clip comes", ed.project.canvas == (1080, 1080), ed.project.canvas)
fresh(); ed.add_media(A); pump(.2); ed.add_media(M); pump(.2)
check("adding a sound does not change the picture size", ed.project.canvas == (1280, 720) and len(ed.project.music) == 1, ed.project.canvas)
fresh(); ed.add_media(make("sq.mp4", "testsrc2", 1, size="240x240", audio=False)); pump(.2)
check("a square video gets the Square size", ed.project.canvas == (1080, 1080), ed.project.canvas)

# ---- the timeline
fresh()
for f in (A, B, C): ed.import_media([f]); ed.add_media(f, at_end=True)
pump(.6); ed.zoom_to(60); pump(.2)
def blk(i): return [b for b in ed.blocks if b[0] == "clip"][i]
def mid(i): b = blk(i); return (b[2] + b[3]) / 2, (b[4] + b[5]) / 2
names = lambda: [Path(c.path).name for c in ed.project.clips]
n_undo = len(ed.project.undo_stack)
x, y = mid(1)
ed._tl_press(ev(x, y)); ed._tl_release(None)
want = ed._t(x)
check("a click on a clip selects it AND puts the playhead there", ed.sel == ("clip", 1) and abs(ed.head - want) < 0.05, (ed.sel, ed.head, want))
check("a plain click changes nothing in the project", len(ed.project.undo_stack) == n_undo and names() == ["a.mp4", "b.mp4", "c.mp4"])
# trimming the start: the same mouse position always gives the same trim (it used to creep on every move)
c1 = ed.project.clips[1]; s0 = c1.start; b = blk(1)
ed._tl_press(ev(b[2] + 2, y)); check("grabbing the left end", ed._drag["mode"] == "in")
ed._tl_motion(ev(b[2] + 2 + 60, y)); s_a = ed.project.clips[1].start
ed._tl_motion(ev(b[2] + 2 + 60, y)); ed._tl_motion(ev(b[2] + 2 + 60, y)); s_b = ed.project.clips[1].start
ed._tl_release(None)
check("trimming the start gives the same value for the same position", abs(s_a - s_b) < 1e-9 and abs(s_b - (s0 + (60 + 2 - 0) / 60.0 * 1.0 - 2 / 60.0)) < 0.2 and s_b > 0.5, (s_a, s_b))
check("and is one undo step", len(ed.project.undo_stack) == n_undo + 1 and ed.undo() and abs(ed.project.clips[1].start - s0) < 1e-9)
b = blk(1)
ed._tl_press(ev(b[3] - 2, y)); check("grabbing the right end", ed._drag["mode"] == "out")
ed._tl_motion(ev(b[3] - 2 - 60, y)); ed._tl_release(None)
check("trimming the end", abs(ed.project.clips[1].end - (3.0 - 1.0)) < 0.2, ed.project.clips[1].end)
ed.undo(); pump(.1)
# reorder: ONE undo step however far you drag
x0, y0 = mid(0); n_undo = len(ed.project.undo_stack)
ed._tl_press(ev(x0, y0))
ed._tl_motion(ev(x0 + 6, y0)); step1 = names()
ed._tl_motion(ev(ed._x(5.2), y0)); step2 = names()
ed._tl_motion(ev(ed._x(8.9), y0)); step3 = names()
check("dragging a clip over the next one swaps them", step1 == ["a.mp4", "b.mp4", "c.mp4"] and step2 == ["b.mp4", "a.mp4", "c.mp4"], (step1, step2))
check("and past the last one puts it last", step3 == ["b.mp4", "c.mp4", "a.mp4"], step3)
check("a ghost shows where it is dragged", ed._ghost is not None)
ed._tl_release(None)
check("the whole drag is one undo step", len(ed.project.undo_stack) == n_undo + 1 and ed._ghost is None)
ed.undo(); check("undo puts them all back", names() == ["a.mp4", "b.mp4", "c.mp4"])
# a drag that does not cross anything leaves the order alone
x0, y0 = mid(1); ed._tl_press(ev(x0, y0)); ed._tl_motion(ev(x0 + 15, y0)); ed._tl_release(None)
check("a small drag does not reorder", names() == ["a.mp4", "b.mp4", "c.mp4"])
# one clip only: the drag scrubs
fresh(); ed.add_media(A); pump(.5); ed.zoom_to(60)
x0, y0 = mid(0); n_undo = len(ed.project.undo_stack)
ed._tl_press(ev(x0, y0)); ed._tl_motion(ev(x0 + 80, y0)); h1 = ed.head
ed._tl_motion(ev(x0 + 30, y0)); h2 = ed.head; ed._tl_release(None)
check("with one clip, dragging on it scrubs the playhead", h1 > h2 > 0 and abs(h1 - ed._t(x0 + 80)) < 0.1, (h1, h2))
check("and changes nothing", len(ed.project.undo_stack) == n_undo and len(ed.project.clips) == 1)
# the ruler, an empty spot and the red line all scrub
ed._tl_press(ev(ed._x(1.0), 8)); ed._tl_motion(ev(ed._x(2.5), 8)); ed._tl_release(None)
check("drag on the ruler scrubs", abs(ed.head - 2.5) < 0.1, ed.head)
ed._tl_press(ev(ed._x(2.5) + 2, ed.rows["v"][0] + 20)); check("the red line can be grabbed even over a clip", ed._drag["mode"] == "head" and ed.sel == ("clip", 0) or ed._drag["mode"] == "head")
ed._tl_motion(ev(ed._x(1.2), ed.rows["v"][0] + 20)); ed._tl_release(None)
check("and dragged", abs(ed.head - 1.2) < 0.1, ed.head)
ed._tl_press(ev(ed._x(4.8), ed.rows["t"][0] + 5)); ed._tl_motion(ev(ed._x(3.0), ed.rows["t"][0] + 5)); ed._tl_release(None)
check("dragging on an empty spot scrubs and deselects", ed.sel is None and abs(ed.head - 3.0) < 0.1, (ed.sel, ed.head))
# text and music still move
ed.add_media(M); pump(.2)
ed.add_text(); pump(.2)
tb = [b for b in ed.blocks if b[0] == "text"][0]; s_old = ed.project.texts[0].start
ed._tl_press(ev((tb[2] + tb[3]) / 2, (tb[4] + tb[5]) / 2)); ed._tl_motion(ev((tb[2] + tb[3]) / 2 + 60, (tb[4] + tb[5]) / 2)); ed._tl_release(None)
check("a text block moves in time", ed.project.texts[0].start > s_old + 0.5, ed.project.texts[0].start)
mb = [b for b in ed.blocks if b[0] == "music"][0]; ms = ed.project.music[0].start
ed._tl_press(ev((mb[2] + mb[3]) / 2, (mb[4] + mb[5]) / 2)); ed._tl_motion(ev((mb[2] + mb[3]) / 2 + 60, (mb[4] + mb[5]) / 2)); ed._tl_release(None)
check("so does the music", ed.project.music[0].start > ms + 0.5, ed.project.music[0].start)
mb = [b for b in ed.blocks if b[0] == "music"][0]; mf = ed.project.music[0].src_start
ed._tl_press(ev(mb[2] + 2, (mb[4] + mb[5]) / 2)); check("grab the music's left end", ed._drag["mode"] == "in")
ed._tl_motion(ev(mb[2] + 62, (mb[4] + mb[5]) / 2)); ed._tl_motion(ev(mb[2] + 62, (mb[4] + mb[5]) / 2)); ed._tl_release(None)
check("trimming the music start is not cumulative", abs(ed.project.music[0].src_start - (mf + 1.0)) < 0.3, ed.project.music[0].src_start)

# ---- zoom and scroll
fresh()
for f in (A, B, C): ed.add_media(f, at_end=True)
pump(.4); ed.zoom_to(60); pump(.2)
check("it all fits: the wheel is passed on to the page", ed._tl_wheel_px(60) is False)
t_before = ed._t(ed.tl.canvasx(300)); ed.zoom_to(200, 300); pump(.2)
t_after = ed._t(ed.tl.canvasx(300))
check("zooming keeps the time under the pointer where it is", abs(ed.pps - 200) < 1 and abs(t_after - t_before) < 0.1, (t_before, t_after))
check("zoom slider follows", int(float(ed.zoom.get())) == 200)
check("wide: the wheel scrolls the timeline", ed._tl_wheel_px(60) is True and ed.tl.canvasx(0) > 40, ed.tl.canvasx(0))
p0 = ed.pps; r = ed._tl_ctrl_wheel(ev(300, 50)); pump(.1)
check("Ctrl + wheel zooms in and swallows the event", r == "break" and ed.pps > p0, (p0, ed.pps))
p0 = ed.pps; ed._tl_ctrl_wheel(types.SimpleNamespace(x=300, y=50, delta=-120)); check("and out", ed.pps < p0)
ed.zoom_to(300); ed.seek(0); pump(.1); ed.seek(ed.project.duration); pump(.2)
check("jumping to the end scrolls the playhead into view", ed.tl.canvasx(0) > 0 and ed.tl.canvasx(0) <= ed._x(ed.head) <= ed.tl.canvasx(0) + ed.tl.winfo_width(), (ed.tl.canvasx(0), ed._x(ed.head)))
ed.zoom_to(60)
f = ed._fit_text("A very long file name that cannot possibly fit_____________", ("Segoe UI", 9, "bold"), 90)
check("long names are cut with an ellipsis on one line", f.endswith("\u2026") and ed._tkfont(("Segoe UI", 9, "bold")).measure(f) <= 90 and "\n" not in f, f)
check("short names stay as they are", ed._fit_text("a", ("Segoe UI", 9, "bold"), 90) == "a" and ed._fit_text("abc", ("Segoe UI", 9, "bold"), 0) == "")

# ---- drag and drop from Explorer
check("dropping is available (tkdnd loaded)", ed.drop_ok and filedrop.ready(ed))
def tcl_drop(widget, paths, x=5, y=5):
    """What tkdnd does when Explorer drops files on `widget`: run the <<Drop>> binding with the paths as a Tcl list."""
    cmd = widget.tk.call("bind", str(widget), "<<Drop>>").split()[0]
    data = " ".join("{%s}" % p for p in paths)
    return widget.tk.call(cmd, "copy", "copy", "1", "", "", "", "", data, "", "", "", "", "DND_Files", "", "", str(widget), str(x), str(y))
check("the preview, the timeline, the media list and the page are drop targets", all(getattr(w, "_tbx_drop", None) for w in (ed.view, ed.tl, ed.bin, ed)))
fresh(); sp = os.path.join(wd, "dir with space"); os.makedirs(sp); D = os.path.join(sp, "d d.mp4"); os.replace(make("tmpd.mp4", "testsrc2", 2, audio=False), D)
r = tcl_drop(ed.view, [D]); pump(.6)
check("a file dropped on the preview goes on the timeline (spaces in the path are fine)", r == "copy" and names() == ["d d.mp4"] and ed.bin.size() == 1, names())
tcl_drop(ed.view, [A, PLAIN]); pump(.6)
check("two files go in the order dropped, at the end", names() == ["d d.mp4", "a.mp4", "plain.png"], names())
# timeline: drop position decides
tcl_drop_pos = lambda t, paths: ed._on_drop(paths, ed.tl, ed.tl.winfo_rootx() + (ed._x(t) - ed.tl.canvasx(0)), ed.tl.winfo_rooty() + 40)
lay = ed.project.layout(); first_half = (lay[0][1] + lay[0][2]) / 4
tcl_drop_pos(first_half, [B]); pump(.4)
check("dropped on the first half of the first clip: before it", names()[0] == "b.mp4" and len(names()) == 4, names())
lay = ed.project.layout(); t2 = lay[1][1] + (lay[1][2] - lay[1][1]) * 0.8
tcl_drop_pos(t2, [C]); pump(.4)
check("dropped on the second half of a clip: after it", names()[:3] == ["b.mp4", "d d.mp4", "c.mp4"], names())
tcl_drop_pos(ed.project.duration + 5, [A]); pump(.3)
check("dropped past the end: at the end", names()[-1] == "a.mp4")
check("one drop is one undo step per file, and they can be undone", ed.undo() and names()[-1] == "plain.png")
n = len(names()); k = ed.bin.size()
ed._on_drop([os.path.join(wd, "sq.mp4")], ed.bin); pump(.3)
check("dropped on the media list: imported only", ed.bin.size() == k + 1 and len(names()) == n and "Imported" in ed.status_var.get(), ed.status_var.get())
# a sound lands where it was dropped
ed._on_drop([M], ed.tl, ed.tl.winfo_rootx() + (ed._x(2.0) - ed.tl.canvasx(0)), ed.tl.winfo_rooty() + 100); pump(.3)
check("a sound becomes music at the drop position", len(ed.project.music) == 1 and abs(ed.project.music[0].start - 2.0) < 0.1, [m.start for m in ed.project.music])
# folders and project files and rubbish
fresh(); fo = os.path.join(wd, "folder"); os.makedirs(fo)
for nm, src in (("2.mp4", B), ("1.mp4", A)): os.replace(make("t_" + nm, "testsrc2", 1, audio=False), os.path.join(fo, nm))
open(os.path.join(fo, "notes.txt"), "w").write("hi")
ed.drop_files([fo]); pump(.5)
check("a folder gives the media inside it, in name order", names() == ["1.mp4", "2.mp4"], names())
ed.drop_files([os.path.join(fo, "notes.txt")])
check("a file that is not media is refused politely", names() == ["1.mp4", "2.mp4"] and "Nothing there" in ed.status_var.get(), ed.status_var.get())
proj_path = os.path.join(wd, "dropped.tbxvid"); ed.project.save(proj_path); ed.new_project(); pump(.2)
ed.drop_files([proj_path]); pump(.3)
check("a dropped project file opens", names() == ["1.mp4", "2.mp4"], names())
ed.exporting = True; ed.drop_files([A]); ed.exporting = False
check("nothing is added while an export is running", names() == ["1.mp4", "2.mp4"] and "export" in ed.status_var.get().lower())
check("the preview lights up while files are over it", (ed._drop_enter(), ed.view.cget("highlightthickness"))[1] in (3, "3") and (ed._drop_leave(), ed.view.cget("highlightthickness"))[1] in (0, "0"))
ed.sel = ("clip", 0); ed.refresh_inspector(); pump(.2)
kid = [w for w in ed.insp_inner.winfo_children()][0]
check("the inspector (rebuilt each time) takes drops too", getattr(kid, "_tbx_drop", None) is not None or getattr(kid, "master", None) is not None and getattr(ed.insp_inner, "_tbx_drop", None))
# the Trim tab takes a dropped video too
tool.nb.select(tool.trim_scroll); pump(.3); tool.info = None
tcl_drop(tool.open_btn, [A]); until(lambda: tool.info is not None, 20)
check("a video dropped on the Trim tab opens there", tool.info is not None and Path(tool.info.path).name == "a.mp4")
tcl_drop(tool.open_btn, [os.path.join(fo, "notes.txt")])
check("something else gets a hint", "Drop a video" in tool.status.cget("text"), tool.status.cget("text"))
tool.nb.select(tool.edit_scroll); pump(.3)
# no tkdnd: nothing breaks
orig = filedrop.ready; filedrop.ready = lambda w: False
tmpf = tk.Frame(root); check("without tkdnd registering is a polite no", filedrop.register(tmpf, lambda *a: None) is False); filedrop.ready = orig
# playing / export still fine with the new box (small smoke test)
fresh(); ed.add_media(PORTRAIT); pump(.4); ed.project.set_canvas((270, 480), 24); ed.refresh(); pump(.3)
ed.toggle_play(); check("a portrait project plays", until(lambda: ed.playing, 90)); pump(1.2)
check("the played picture has the box's shape", ed.frame_img is not None and abs(ed.frame_img.width / ed.frame_img.height - 9 / 16) < 0.03, ed.frame_img.size if ed.frame_img else None)
ed.stop_play(); ed.shutdown()
print("FAILS:", FAILS)
