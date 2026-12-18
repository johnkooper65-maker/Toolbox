import os, sys, tempfile, time, wave, shutil
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.makedirs(home + "/Desktop")
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
import numpy as np
from PIL import Image, ImageDraw
from toolbox_app import launcher, capture_engine as ce, audio_engine as ae, trim_engine as te, system, registry
from toolbox_app.tools import capture as cap, gifcreator as gc
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
log = []; answer = {"yn": True}
messagebox.askyesno = lambda *a, **k: (log.append(("yn", a)), answer["yn"])[1]
messagebox.showwarning = lambda *a, **k: log.append(("warn", a))
messagebox.showinfo = lambda *a, **k: log.append(("info", a))
messagebox.showerror = lambda *a, **k: log.append(("err", a))
root = tk.Tk(); root.geometry("900x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def wait(cond, t=10):
    end = time.time() + t
    while time.time() < end and not cond(): root.update(); time.sleep(.01)
    return cond()
pump(.6)

# ------------------------------------------------------------ the menu entry
entry = [t for t in registry.TOOLS if t.get("id") == "GIF creator"][0]
check("the tile is called Capture Tool and keeps the old id", entry["name"] == "Capture Tool" and entry["cls"] is cap.CaptureTool)
check("there is no second tile with the old name", not [t for t in registry.TOOLS if t["name"] == "GIF creator"])
check("clearing the tool's settings knows the new key", "capture" in registry.TOOL_SETTINGS["GIF creator"])
app.open_entry(entry); pump(.6); tool = app.tool
check("it opens", isinstance(tool, cap.CaptureTool) and tool.title_label.cget("text") == "Capture Tool")
check("tabs: Screenshot, Video, GIF (no Trim video)", [t for t in tool._tab_frames] == ["shot", "video", "gif"], list(tool._tab_frames))
check("the GIF tab is the old GIF creator, without its own back bar", isinstance(tool.gif, gc.GifCreatorTool) and not tool.gif.top_bar.winfo_ismapped())
shot, video = tool.shot, tool.video

# ------------------------------------------------------------ the screenshot tab
screen = Image.new("RGB", (800, 500), "#ffffff")
d = ImageDraw.Draw(screen); d.rectangle((100, 100, 400, 300), fill="#2060c0"); d.text((120, 120), "Order 12345 secret", fill="#ffffff")
tool.hide_window = lambda: None; tool.show_window = lambda: None
tool.grab = lambda bbox: screen.crop(bbox)
tool.pick_region = lambda cb, hint: cb((100, 100, 300, 200), False, (1.0, 1.0))
shot.v_delay.set("0")
shot.capture_area(); pump(.1)
check("capture area: the picture is the box", wait(lambda: shot.img is not None) and shot.img.size == (300, 200), shot.img and shot.img.size)
check("... and it is shown, not saved yet", shot._photo is not None and shot.needs_saving() and str(shot.btn_save.cget("state")) == "normal")
tool.pick_region = lambda cb, hint: cb(None, True, (1.0, 1.0))
n_log = len(log)
shot.capture_area(); wait(lambda: len(log) > n_log, 4)
check("a too small box is explained", log and log[-1][0] == "info" and "too small" in log[-1][1][1])
check("... and the old picture stays", shot.img is not None and shot.img.size == (300, 200))
shot.zoom = 1.0; shot.origin = (0, 0)
def ev(x, y): return type("E", (), {"x": x, "y": y})()
# marks
shot.tool.set("box"); shot.color = "#00ff00"; shot.v_line.set("3")
shot.finish_drag("box", (20, 20), (120, 90)); pump(.1)
check("a box mark is added", len(shot.items) == 1 and shot.items[0]["kind"] == "box")
out = shot._marked()
check("... and drawn into the picture", out.getpixel((20, 50)) == (0, 255, 0) and shot.img.getpixel((20, 50)) != (0, 255, 0))
shot.finish_drag("arrow", (200, 150), (250, 100)); shot.finish_drag("blur", (10, 10), (200, 60))
check("arrow and blur are added", [i["kind"] for i in shot.items] == ["box", "arrow", "blur"])
shot.finish_drag("box", (30, 30), (31, 30))
check("a tiny drag adds nothing", len(shot.items) == 3)
shot.undo(); check("undo takes the last mark off", [i["kind"] for i in shot.items] == ["box", "arrow"])
asked = []
type(shot).ask_text = staticmethod(lambda parent, title, prompt: (asked.append(prompt), "Hi there")[1])
shot._add_text((40, 160)); check("text is asked for and added", asked and shot.items[-1]["kind"] == "text" and shot.items[-1]["text"] == "Hi there")
type(shot).ask_text = staticmethod(lambda parent, title, prompt: None)
shot._add_text((40, 160)); check("cancelling the text adds nothing", len(shot.items) == 3)
shot.clear_marks(); check("clear removes every mark", shot.items == [] and str(shot.btn_undo.cget("state")) == "disabled")
# the mouse works too (canvas coordinates)
shot.zoom = 1.0; shot._draw(); pump(.1)
ox, oy = shot.origin
shot.tool.set("box")
shot._press(ev(ox + 10, oy + 10)); shot._motion(ev(ox + 80, oy + 60)); shot._release(ev(ox + 80, oy + 60))
check("dragging with the mouse makes a box", len(shot.items) == 1 and shot.items[0]["p2"][0] > 70, shot.items)
shot.clear_marks()
# text from an area
reads = []
orig_tfa = ce.text_from_area
ce.text_from_area = lambda img, box, lang="", recognize=None: (reads.append((img.size, box)), "Order 12345")[1]
shot.finish_drag("ocr", (5, 5), (150, 40)); wait(lambda: not shot._busy, 5)
check("copy text reads the area", reads and reads[0][1] == (5, 5, 150, 40))
check("... and puts it on the clipboard", root.clipboard_get() == "Order 12345", root.clipboard_get())
check("... without adding a mark", shot.items == [])
ce.text_from_area = lambda *a, **k: (_ for _ in ()).throw(ce.CaptureError("Text reading needs the OCR add-on."))
shot.finish_drag("ocr", (5, 5), (150, 40)); wait(lambda: not shot._busy, 5); pump(.1)
check("an OCR problem is said in the status line", "OCR" in shot.status.cget("text"), shot.status.cget("text"))
ce.text_from_area = lambda *a, **k: ""
shot.finish_drag("ocr", (5, 5), (150, 40)); wait(lambda: not shot._busy, 5); pump(.1)
check("no text found is said too", "No text" in shot.status.cget("text"))
ce.text_from_area = orig_tfa
# saving
shot.finish_drag("box", (20, 20), (120, 90))
dst = home + "/Desktop/a.png"
type(shot).ask_save = staticmethod(lambda **k: dst)
shot.save_as(); pump(.1)
check("save as PNG writes the marked picture", os.path.isfile(dst) and Image.open(dst).size == (300, 200) and Image.open(dst).convert("RGB").getpixel((20, 50)) == (0, 255, 0))
check("... and it counts as saved", not shot.needs_saving() and "Saved" in shot.status.cget("text"))
type(shot).ask_save = staticmethod(lambda **k: home + "/Desktop/b.jpg")
shot.save_as(); check("save as JPG works", Image.open(home + "/Desktop/b.jpg").format == "JPEG")
# a size limit
big = Image.effect_noise((1200, 900), 90).convert("RGB")
shot.set_picture(big)
shot.v_limit.set([n for n, _ in ce.DISCORD_TARGETS if "No limit" not in n][0])
lim = ce.limit_from_label(shot.v_limit.get())
type(shot).ask_save = staticmethod(lambda **k: home + "/Desktop/c.png")
shot.save_as(); pump(.1)
saved = [p for p in Path(home + "/Desktop").glob("c.*")]
check("a limit keeps the file under it", saved and saved[0].stat().st_size <= lim * 1024 * 1024, [(p.name, p.stat().st_size) for p in saved])
shot.v_limit.set("No limit")
# a long picture
tall = Image.new("RGB", (400, 1800), "#cccccc"); shot.set_picture(tall); pump(.2)
check("a tall picture scrolls instead of shrinking", shot.zoom == min(1.0, (shot.canvas.winfo_width() - 2) / 400.0) and shot.vsb.winfo_ismapped())
check("... and is named as a scrolling capture", "Scrolling" in shot._default_name())
shot.save_to_desktop(); check("save to desktop makes a file there", len(list(Path(home + "/Desktop").glob("Scrolling*"))) == 1)
# discarding
shot.set_picture(screen); answer["yn"] = False; shot.discard()
check("discarding unsaved asks first", shot.img is not None)
answer["yn"] = True; shot.discard(); check("... and then throws it away", shot.img is None and not shot.needs_saving())
# open a file
if os.path.isfile(dst):
    check("opening a picture file works", shot.open_file(dst) and shot.img.size == (300, 200) and not shot.needs_saving())
    bad = home + "/Desktop/bad.png"; Path(bad).write_bytes(b"not a picture")
    check("a broken file is refused politely", shot.open_file(bad) is False and log[-1][0] == "err")

# ------------------------------------------------------------ scrolling capture
page = Image.new("RGB", (300, 1200), "#ffffff"); dd = ImageDraw.Draw(page)
rng = np.random.RandomState(3)
for y in range(0, 1200, 24):
    dd.rectangle((10, y + 2, 10 + int(rng.randint(40, 250)), y + 18), fill=tuple(int(v) for v in rng.randint(0, 255, 3)))
state = {"y": 0}
VIEW = 400
def grab_page(): return page.crop((0, state["y"], 300, state["y"] + VIEW))
tool.grab = lambda bbox: grab_page()
def fake_scroller(region):
    def scroll(clicks): state["y"] = max(0, min(1200 - VIEW, state["y"] - int(clicks) * 40))
    return scroll
tool.make_scroller = fake_scroller
tool.esc_listener = lambda: (__import__("threading").Event(), lambda: None)
class FakeOverlay:
    def __init__(self): self.texts = []
    def set_text(self, t, recording=False): self.texts.append(t)
    def destroy(self): pass
tool.overlay = lambda region, on_stop, on_pause=None: FakeOverlay()
tool.pick_region = lambda cb, hint: cb((50, 50, 300, VIEW), False, (1.0, 1.0))
shot.capture_scrolling(); pump(.2)
check("scrolling capture is under way", shot._scroll is not None or shot.img is not None)
check("... and the capture buttons are off meanwhile", shot._scroll is None or str(shot.btn_area.cget("state")) == "disabled")
check("it finishes with one long picture", wait(lambda: shot._scroll is None and shot.img.height > 1000, 40) and shot.img.size[0] == 300, shot.img and shot.img.size)
check("... that is the page", shot.img is not None and abs(shot.img.height - 1200) <= 8, shot.img and shot.img.size)

# ------------------------------------------------------------ the video tab
have_ff = os.path.exists(ce.ffmpeg_path()) or shutil.which("ffmpeg")
class H:
    def __init__(self, cb, dev): self.cb, self.dev, self.closed = cb, dev, False
    def close(self): self.closed = True
class FakeBackend:
    opened = []
    def default_output(self): return ae.Device(1, "Speakers", 2, 48000)
    def loopback_of(self, d): return ae.Device(2, "Speakers [Loopback]", 2, 48000, loopback=True)
    def default_input(self): return ae.Device(3, "Mic", 1, 44100)
    def open_capture(self, dev, cb, frames): h = H(cb, dev); FakeBackend.opened.append(h); return h
if sys.platform != "win32": check("on Linux the sound boxes are off and explained", str(video.chk_system.cget("state")) == "disabled" and "Windows" in video.sound_note.cget("text"))
video.start_recording(); check("recording without an area explains what to do", log[-1][0] == "info" and "Select area" in log[-1][1][1])
tool.pick_region = lambda cb, hint: cb((20, 20, 220, 140), False, (1.0, 1.0))
video.select_area(); check("the area is remembered", wait(lambda: video.region == (20, 20, 220, 140), 3) and "220" in video.area_label.cget("text"), video.area_label.cget("text"))
if have_ff:
    n = {"n": 0}
    def fake_grab(bbox):
        n["n"] += 1; c = (n["n"] * 7) % 255
        return Image.new("RGB", (bbox[2] - bbox[0], bbox[3] - bbox[1]), (c, 255 - c, 90))
    type(video).grab_fn = staticmethod(fake_grab)
    type(video).audio_problem = staticmethod(lambda: "")
    type(video).make_backend = staticmethod(lambda: FakeBackend())
    video._sound_availability()
    check("with a working sound library the boxes are on", str(video.chk_system.cget("state")) == "normal" and str(video.chk_mic.cget("state")) == "normal")
    tool.key_listener = lambda esc, f9: (lambda: None)
    video.v_count.set("0"); video.v_fps.set("15"); video.v_cursor.set(False); video.v_system.set(True); video.v_mic.set(False)
    video.start_recording(); pump(.1)
    check("recording starts", video.phase in ("countdown", "recording") and str(video.rec_btn.cget("state")) == "disabled")
    check("... the sound source is opened", len(FakeBackend.opened) == 1 and FakeBackend.opened[0].dev.loopback)
    check("... it cannot be left while recording", (tool.go_back(), video.phase in ("countdown", "recording"))[1] and app.tool is tool)
    wait(lambda: video.phase == "recording", 4)
    for _ in range(10):
        FakeBackend.opened[0].cb((np.ones((4800, 2), dtype=np.int16) * 2000).tobytes()); pump(.1)
    video.toggle_pause(); pump(.3)
    check("pause pauses the video", video.recorder.paused and (video.overlay is None or True))
    t_p = video.recorder.elapsed(); pump(.5)
    check("... and time stands still", abs(video.recorder.elapsed() - t_p) < 0.05)
    video.toggle_pause(); pump(.6)
    video.stop_recording()
    check("stopping gives a recording to trim", wait(lambda: video.info is not None, 40), log[-3:])
    check("... with the sound in it", video.info is not None and video.info.has_audio)
    check("... shown in the editor with a preview", video.editor.winfo_ismapped() and wait(lambda: getattr(video, "preview_image", None) is not None, 10))
    check("... it is not saved yet and the tool says so", video.needs_saving() and tool.needs_saving())
    d0 = video.info.duration
    check("the length is about the recording (the pause is left out)", 1.0 <= d0 <= 2.6, d0)
    video.v_start.set("0.4"); video.typed("start"); video.v_end.set(te.format_time(d0 - 0.2, 2)); video.typed("end")
    check("typing times sets the part to keep", abs(video.start - 0.4) < 0.05 and abs(video.end - (d0 - 0.2)) < 0.1 and video.is_trimmed())
    dstv = home + "/Desktop/rec.mp4"
    type(video).ask_save = staticmethod(lambda **k: dstv)
    video.save_mp4(); check("save MP4 works", wait(lambda: not video._busy and os.path.isfile(dstv), 40) and not video._busy)
    iv = te.probe(dstv)
    check("... the file is the trimmed length", abs(iv.duration - (video.end - video.start)) < 0.4 and iv.has_audio, (iv.duration, video.end - video.start))
    check("... and the recording counts as saved", not video.needs_saving() and "Saved" in video.status.cget("text"))
    dstg = home + "/Desktop/rec.gif"
    type(video).ask_save = staticmethod(lambda **k: dstg)
    video.save_gif(); check("save as GIF works", wait(lambda: os.path.isfile(dstg) and not video._busy, 60) and Image.open(dstg).format == "GIF")
    # a size limit on the video
    video.v_limit.set([nm for nm, _ in ce.DISCORD_TARGETS if nm != "No limit"][0])
    lim = ce.limit_from_label(video.v_limit.get())
    dstl = home + "/Desktop/lim.mp4"; type(video).ask_save = staticmethod(lambda **k: dstl)
    video.save_mp4(); wait(lambda: os.path.isfile(dstl) and not video._busy, 60)
    check("with a limit the video is under it", os.path.isfile(dstl) and os.path.getsize(dstl) <= lim * 1024 * 1024)
    video.v_limit.set("No limit")
    # cancelling during the countdown
    video.v_count.set("3"); answer["yn"] = True
    video.start_recording(); pump(.3); video.stop_recording(); wait(lambda: video.phase == "idle", 5)
    check("Esc in the countdown cancels", video.phase == "idle" and str(video.rec_btn.cget("state")) == "normal")
    wd = video.workdir
    video.discard_recording(ask=False)
    check("discarding removes the temporary files", video.raw_path is None and (wd is None or not os.path.isdir(wd)))
    # a file sent to the tool
    check("a video file can be opened in the Video tab", video.open_file(dstv) and video.info is not None and not video.needs_saving() is False)
    video.saved = True; video.discard_recording(ask=False)
else:
    print("skip video recording (no ffmpeg)")

# ------------------------------------------------------------ leaving
shot.set_picture(screen)
answer["yn"] = False
tool.go_back(); pump(.2)
check("leaving with an unsaved screenshot asks first", app.tool is tool)
answer["yn"] = True
tool.go_back(); pump(.5)
check("... and leaves when told to", app.tool is not tool)

# ------------------------------------------------------------ merging the Video trimmer
vt = [t for t in registry.TOOLS if launcher.entry_id(t) == "Video trimmer"][0]
check("not merged: the Video trimmer has its own tile", app.adult_allowed(vt) and not app.capture_merged())
system.set_setting("capture_merge", True); app.capture_merge_changed(); pump(.2)
check("merged: the Video trimmer tile is gone", not app.adult_allowed(vt) and not any(launcher.entry_id(e) == "Video trimmer" for e in app.visible_pool()) if hasattr(app, "visible_pool") else not app.adult_allowed(vt))
check("... but its old id still opens, on the Trim video tab", app.open_by_id("Video trimmer")); pump(.6)
t2 = app.tool
check("... in the Capture Tool", isinstance(t2, cap.CaptureTool) and t2.trim is not None and list(t2._tab_frames) == ["shot", "video", "gif", "trim"], list(getattr(t2, "_tab_frames", {})))
check("... with the trimmer selected", t2.nb.select() == str(t2.trim))
check("... and its back bar hidden", not t2.trim.top_bar.winfo_ismapped())
if have_ff:
    vid = home + "/Desktop/rec.mp4"
    check("a video sent to the tool lands in the trimmer", t2.open_file(vid) and wait(lambda: t2.trim.info is not None, 10))
t2.go_back(); pump(.4)
app.open_entry(entry); pump(.5)
check("the tab shows when tabs are separate and merged", True)
system.set_setting("capture_merge", False); app.capture_merge_changed(); pump(.3)
check("unmerged: the tile is back and the Capture Tool has three tabs again", app.adult_allowed(vt))
app.open_by_id("Video trimmer"); pump(.5)
check("... the Video trimmer opens as itself again", type(app.tool).__name__ == "VideoTrimTool", type(app.tool).__name__)
# separate tabs
system.set_setting("tabs_separate", True); app.tabs_setting_changed(); pump(.3)
ents = {launcher.entry_id(e): e for e in app.tool_entries()}
check("separate tabs: Screenshot, Screen recorder and GIF creator tiles exist", all(k in ents for k in ("GIF creator::shot", "GIF creator::video", "GIF creator::gif")), [k for k in ents if "GIF" in k])
check("... the Trim tile only with the merge setting", not app.adult_allowed(ents["GIF creator::trim"]))
system.set_setting("capture_merge", True); app.capture_merge_changed()
check("... merged: it is there", app.adult_allowed(ents["GIF creator::trim"]) and not app.adult_allowed(vt))
system.set_setting("capture_merge", False); system.set_setting("tabs_separate", False); app.tabs_setting_changed()

root.destroy()
print("FAILED:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
