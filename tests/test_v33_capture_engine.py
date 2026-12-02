import os, sys, tempfile, time, wave, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import numpy as np
from PIL import Image, ImageDraw
from toolbox_app import capture_engine as ce, audio_engine as ae, trim_engine as te
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

# ------------------------------------------------------------ marks
base = Image.new("RGB", (300, 200), "#ffffff")
d = ImageDraw.Draw(base)
d.text((20, 20), "secret 12345 password", fill="#000000")
orig = base.copy()
check("normalize drops a bad kind", ce.normalize_item({"kind": "star"}, base.size) is None)
check("normalize drops a tiny box", ce.normalize_item({"kind": "box", "p1": (5, 5), "p2": (6, 5)}, base.size) is None)
check("normalize drops empty text", ce.normalize_item({"kind": "text", "p": (5, 5), "text": "  "}, base.size) is None)
n = ce.normalize_item({"kind": "box", "p1": (-50, 10), "p2": (999, 80), "color": "nonsense", "width": 999}, base.size)
check("normalize clamps points, colour and width", n["p1"][0] == 0 and n["p2"][0] == 299 and n["color"] == ce.DEFAULT_COLOR and n["width"] == 40, n)
out = ce.render(base, [{"kind": "box", "p1": (50, 100), "p2": (150, 160), "color": "#00ff00", "width": 3}])
check("a box is drawn in its colour", out.getpixel((50, 130)) == (0, 255, 0) and out.getpixel((100, 100)) == (0, 255, 0))
check("... and inside it stays as it was", out.getpixel((100, 130)) == (255, 255, 255))
check("the original picture is not changed", base.tobytes() == orig.tobytes())
out = ce.render(base, [{"kind": "arrow", "p1": (20, 180), "p2": (120, 120), "color": "#ff0000", "width": 4}])
check("an arrow reaches its tip", any(out.getpixel((120 + dx, 120 + dy)) == (255, 0, 0) for dx in range(-3, 4) for dy in range(-3, 4)))
check("... and starts at its tail", out.getpixel((20, 180)) == (255, 0, 0))
changed = np.abs(np.asarray(out, dtype=int) - np.asarray(base, dtype=int)).sum(axis=2) > 0
check("an arrow only changes pixels near its line", changed.sum() > 100 and not changed[:100, 200:].any())
out = ce.render(base, [{"kind": "blur", "p1": (10, 10), "p2": (200, 40)}])
src = np.asarray(base.crop((10, 10, 201, 41)), dtype=int); dst = np.asarray(out.crop((10, 10, 201, 41)), dtype=int)
check("blur changes the area", np.abs(src - dst).sum() > 1000)
check("... and nothing outside it", np.array_equal(np.asarray(base.crop((0, 60, 300, 200))), np.asarray(out.crop((0, 60, 300, 200)))))
check("... the text is no longer sharp", np.asarray(out.crop((10, 10, 201, 41)).convert("L")).std() < np.asarray(base.crop((10, 10, 201, 41)).convert("L")).std())
out = ce.render(base, [{"kind": "text", "p": (10, 150), "text": "Hello", "color": "#0000ff", "size": 30}])
reg = np.asarray(out.crop((10, 140, 120, 200)), dtype=int)
check("text puts its colour on the picture", ((reg[:, :, 2] > 200) & (reg[:, :, 0] < 60)).sum() > 30)
out = ce.render(base, [{"kind": "box", "p1": (1, 1), "p2": (50, 50)}, "junk", None, {"kind": "text"}])
check("unusable marks are skipped", out.size == base.size)
check("crop_box too small", ce.crop_box(base, (0, 0, 3, 3)) is None and ce.crop_box(base, (-10, -10, 400, 300)).size == (300, 200))
got = ce.text_from_area(base, (0, 0, 200, 60), recognize=lambda im, lang="": "  hello \n")
check("text from an area uses the reader and trims", got == "hello")
try:
    ce.text_from_area(base, (0, 0, 3, 3), recognize=lambda im, lang="": "x"); check("tiny area is refused", False)
except ce.CaptureError: check("tiny area is refused", True)
def boom(im, lang=""): raise RuntimeError("no reader")
try:
    ce.text_from_area(base, (0, 0, 100, 100), recognize=boom); check("reader errors become CaptureError", False)
except ce.CaptureError as e: check("reader errors become CaptureError", "no reader" in str(e))

# ------------------------------------------------------------ fitting a picture under a limit
rng = np.random.default_rng(1)
noise = Image.fromarray(rng.integers(0, 255, (1600, 2400, 3), dtype=np.uint8))
data, ext = ce.fit_picture(noise, 10)
check("a noisy picture becomes a JPEG under 10 MB", ext == ".jpg" and len(data) <= 10 * 1024 * 1024, (ext, len(data)))
data, ext = ce.fit_picture(base, 10)
check("a plain picture stays a PNG", ext == ".png" and data[:4] == b"\x89PNG")
try:
    ce.fit_picture(noise, 0.001); check("an impossible limit is reported", False)
except ce.CaptureError: check("an impossible limit is reported", True)

# ------------------------------------------------------------ scrolling capture
W, VH, HEAD, FOOT, TOTAL = 360, 400, 60, 40, 2600
body = np.zeros((TOTAL, W, 3), dtype=np.uint8)
for y in range(0, TOTAL, 18):                         # "text lines": random bars of random colours
    for x in range(10, W - 10, 40):
        body[y:y + 10, x:x + rng.integers(10, 38)] = rng.integers(20, 235, 3)
body[::97] = 200
header = np.full((HEAD, W, 3), (30, 30, 120), dtype=np.uint8); header[10:50, 10:200] = (250, 250, 250)
footer = np.full((FOOT, W, 3), (120, 30, 30), dtype=np.uint8); footer[10:30, 100:300] = (240, 240, 100)
def frame_at(off): return Image.fromarray(np.concatenate([header, body[off:off + VH], footer], axis=0))
full_expected = np.concatenate([header, body, footer], axis=0)
offs = [0, 230, 460, 690, 920, 1150, 1380, 1610, 1840, 2070, 2200]       # the last step is shorter (the page ends)
offs = [min(o, TOTAL - VH) for o in offs]
frames = [frame_at(o) for o in offs]
pic, used = ce.stitch_auto(frames)
check("every frame lined up", used == len(frames), used)
check("the stitched picture is the whole page", pic.size == (W, HEAD + TOTAL + FOOT) and np.array_equal(np.asarray(pic), full_expected),
      (pic.size, (W, HEAD + TOTAL + FOOT)))
# page that does not move
same = [frame_at(0), frame_at(0)]
pic, used = ce.stitch_auto(same)
check("a page that did not move gives the first picture", used == 1 and pic.size == same[0].size)
g1, g2 = ce._gray(frame_at(0)), ce._gray(Image.fromarray(rng.integers(0, 255, (VH + HEAD + FOOT, W, 3), dtype=np.uint8)))
check("unrelated pictures do not line up", ce.find_shift(g1, g2) is None)
check("a shift is found", ce.find_shift(ce._gray(frame_at(0)), ce._gray(frame_at(230)))[0] == 230)
check("header and footer are told apart", ce.find_shift(ce._gray(frame_at(0)), ce._gray(frame_at(230)))[1:] == (HEAD, FOOT))
# the capturer on a fake page
class Page:
    def __init__(self, per_click=37): self.off, self.per = 0, per_click; self.calls = []
    def grab(self): return frame_at(self.off)
    def scroll(self, clicks): self.calls.append(clicks); self.off = max(0, min(TOTAL - VH, self.off - clicks * self.per))
pg = Page()
sc = ce.ScrollCapture(pg.grab, pg.scroll, delay=0, sleep=lambda s: None, clicks=3)
pic = sc.run()
check("the capturer reaches the end", sc.note == "Reached the end.", sc.note)
check("... and gets the whole page", np.array_equal(np.asarray(pic), full_expected), (pic.size, len(sc.frames)))
check("... in a sensible number of steps", 5 <= len(sc.frames) <= 25, len(sc.frames))
pg = Page(per_click=300)                              # one click moves more than the picture is tall: too far
sc = ce.ScrollCapture(pg.grab, pg.scroll, delay=0, sleep=lambda s: None, clicks=3)
pic = sc.run()
check("a step that is too big is made smaller", np.array_equal(np.asarray(pic), full_expected), (sc.note, pic.size, pg.calls[:8]))
pg = Page()
sc = ce.ScrollCapture(pg.grab, pg.scroll, delay=0, sleep=lambda s: None, max_frames=4)
pic = sc.run()
check("the length limit stops it", len(sc.frames) == 4 and "limit" in sc.note, sc.note)
pg = Page(); stopper = {"n": 0}
def stop_soon(): stopper["n"] += 1; return stopper["n"] > 3
sc = ce.ScrollCapture(pg.grab, pg.scroll, delay=0, sleep=lambda s: None)
sc.run(cancelled=stop_soon)
check("it can be stopped", len(sc.frames) <= 4 and sc.note == "Stopped.", (len(sc.frames), sc.note))

# ------------------------------------------------------------ sound
clock = {"t": 0.0}
tdir = tempfile.mkdtemp()
tr = ce.AudioTrack(os.path.join(tdir, "a.raw"), 2, 48000, clock=lambda: clock["t"])
tr.start(0.0)
chunk = (np.ones((480, 2), dtype=np.int16) * 1000).tobytes()          # 10 ms of sound
for i in range(10):
    clock["t"] = (i + 1) * 0.01; tr.feed(chunk)
check("steady sound is written as it comes", tr.samples == 4800, tr.samples)
clock["t"] = 1.0; tr.feed(chunk)                                      # nothing for 0.9 s (silent loopback), then sound
check("silence fills the gap", abs(tr.samples - 48000) < 480, tr.samples)
tr.pause(1.0); clock["t"] = 3.0; tr.feed(chunk); tr.resume(3.0)
check("sound during a pause is dropped", abs(tr.samples - 48000) < 480, tr.samples)
clock["t"] = 3.01; tr.feed(chunk)
check("the time paused is left out", abs(tr.samples - int(1.01 * 48000)) < 960, tr.samples)
tr.finish(2.0)
check("finish pads to the length", os.path.getsize(tr.path) == 2 * 48000 * 4, os.path.getsize(tr.path))
# a mono 44.1 kHz source is converted
tr2 = ce.AudioTrack(os.path.join(tdir, "b.raw"), 1, 44100, clock=lambda: clock["t"]); tr2.start(0.0)
clock["t"] = 0.1; tr2.feed((np.ones(4410, dtype=np.int16) * 500).tobytes())
check("mono 44.1 kHz becomes 48 kHz stereo", abs(tr2.samples - 4800) < 20, tr2.samples)
tr2.finish(0.5)
# mixing
a = os.path.join(tdir, "m1.raw"); b = os.path.join(tdir, "m2.raw")
open(a, "wb").write((np.ones((1000, 2), dtype=np.int16) * 20000).tobytes())
open(b, "wb").write((np.ones((600, 2), dtype=np.int16) * 20000).tobytes())
wavp = os.path.join(tdir, "mix.wav")
ce.mix_to_wav([a, b], wavp)
with wave.open(wavp) as w:
    frames_ = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, 2)
    check("mix is 48 kHz stereo 16 bit", (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (48000, 2, 2))
check("mix adds the tracks and clips", frames_[0, 0] == 32767 and frames_[800, 0] == 20000 and len(frames_) == 1000, (frames_[0], frames_[800], len(frames_)))
# recorder with a fake sound card
class H:
    def __init__(self, cb, dev): self.cb, self.dev, self.closed = cb, dev, False
    def close(self): self.closed = True
class FakeBackend:
    def __init__(self, has_loop=True, has_mic=True): self.has_loop, self.has_mic, self.opened = has_loop, has_mic, []
    def default_output(self): return ae.Device(1, "Speakers", 2, 48000)
    def loopback_of(self, d): return ae.Device(2, "Speakers [Loopback]", 2, 48000, loopback=True) if self.has_loop else None
    def default_input(self): return ae.Device(3, "Mic", 1, 44100) if self.has_mic else None
    def open_capture(self, dev, cb, frames): h = H(cb, dev); self.opened.append(h); return h
fb = FakeBackend()
clk = {"t": 100.0}
rec = ce.AudioRecorder(fb, system=True, mic=True, clock=lambda: clk["t"])
rec.start()
check("both sources are opened", len(fb.opened) == 2 and {h.dev.name for h in fb.opened} == {"Speakers [Loopback]", "Mic"})
for h in fb.opened:
    clk["t"] = 101.0; h.cb((np.ones((480, 2) if h.dev.channels == 2 else (480,), dtype=np.int16) * 3000).tobytes())
rec.pause(); clk["t"] = 105.0; rec.resume()
wavp = rec.stop(2.0)
check("stop makes one wav of the right length", wavp and wave.open(wavp).getnframes() == 96000)
check("handles are closed", all(h.closed for h in fb.opened))
rec.cleanup()
for kw, msg in (({"has_loop": False}, "loopback"), ({"has_mic": False}, "microphone")):
    try:
        ce.AudioRecorder(FakeBackend(**kw), system=True, mic=True).start(); check("missing source: " + msg, False)
    except ae.AudioError as e: check("missing source: " + msg, msg in str(e).lower(), str(e))
rec = ce.AudioRecorder(FakeBackend(), system=False, mic=False); rec.start()
check("no sources, no sound file", rec.stop(1.0) is None)

# ------------------------------------------------------------ the video
import shutil
if shutil.which("ffmpeg") or os.path.exists(ce.ffmpeg_path()):
    out_dir = tempfile.mkdtemp(); mp4 = os.path.join(out_dir, "v.mp4")
    counter = {"n": 0}
    def grab(bbox):
        counter["n"] += 1
        c = (counter["n"] * 9) % 255
        return Image.new("RGB", (bbox[2] - bbox[0], bbox[3] - bbox[1]), (c, 255 - c, 80))
    vr = ce.VideoRecorder((0, 0, 201, 121), mp4, fps=10, cursor=False, grab=grab)
    vr.start(); vr.started.wait(5)
    time.sleep(0.6); vr.pause(); time.sleep(0.6); check("pausing is reported", vr.paused); vr.resume(); time.sleep(0.6); vr.stop(); vr.join(30)
    check("no error while recording", vr.error is None, vr.error)
    check("odd sizes are made even", vr.size == (200, 120), vr.size)
    info = te.probe(mp4)
    check("the video file is made", os.path.isfile(mp4) and info.duration > 0.5, getattr(info, "duration", None))
    check("the pause is left out (about 1.2 s, not 1.8 s)", 0.9 <= info.duration <= 1.55, info.duration)
    check("the recorder agrees with the file", abs(vr.seconds - info.duration) < 0.25, (vr.seconds, info.duration))
    # sound under it
    wav = os.path.join(out_dir, "s.wav")
    with wave.open(wav, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); w.writeframes((np.sin(np.arange(48000 * 2) / 20.0) * 8000).astype(np.int16).repeat(1).tobytes())
    outp = ce.mux(mp4, wav, os.path.join(out_dir, "av.mp4"))
    info2 = te.probe(outp)
    check("the sound is in the final file", getattr(info2, "has_audio", None) in (True, 1) or "audio" in repr(info2.__dict__).lower(), info2.__dict__)
    # slow grabs repeat the last picture instead of making the video shorter
    def slow_grab(bbox): time.sleep(0.25); return grab(bbox)
    mp4b = os.path.join(out_dir, "slow.mp4")
    vr = ce.VideoRecorder((0, 0, 100, 60), mp4b, fps=10, cursor=False, grab=slow_grab)
    vr.start(); vr.started.wait(5); time.sleep(1.4); vr.stop(); vr.join(30)
    info3 = te.probe(mp4b)
    check("slow grabs keep the real length", vr.error is None and 1.0 <= info3.duration <= 1.9, (vr.error, info3.duration))
    # a limit
    mp4c = os.path.join(out_dir, "lim.mp4")
    vr = ce.VideoRecorder((0, 0, 100, 60), mp4c, fps=10, cursor=False, grab=grab, max_seconds=0.5)
    vr.start(); vr.join(30)
    check("max_seconds ends the recording by itself", vr.error is None and 0.4 <= te.probe(mp4c).duration <= 0.9, vr.error)
    # a grab that fails
    def bad(bbox): raise OSError("screen gone")
    vr = ce.VideoRecorder((0, 0, 100, 60), os.path.join(out_dir, "bad.mp4"), fps=10, cursor=False, grab=bad)
    vr.start(); vr.join(10)
    check("a failing grab is reported", vr.error and "screen gone" in vr.error, vr.error)
else:
    print("skip: no ffmpeg")
# ------------------------------------------------------------ fitting a file under a limit
if shutil.which("ffmpeg") or os.path.exists(ce.ffmpeg_path()):
    import subprocess
    big = os.path.join(out_dir, "big.mp4")
    subprocess.run([ce.ffmpeg_path(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=24:d=4",
                    "-vf", "noise=alls=50:allf=t", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", big], check=True)
    size = os.path.getsize(big)
    check("the test video is big enough to need fitting", size > 2.5 * 1024 * 1024, size)
    print("test video MB", round(size / 1048576, 1))
    dst = os.path.join(out_dir, "small", "fit.mp4")
    note = ce.fit_file(big, dst, 2)
    check("a video is made to fit under the limit", 0 < os.path.getsize(dst) <= 2 * 1024 * 1024, (os.path.getsize(dst), note))
    check("the original is left alone", os.path.getsize(big) == size)
    check("no leftovers next to it", sorted(os.listdir(os.path.dirname(dst))) == ["fit.mp4"], os.listdir(os.path.dirname(dst)))
    dst2 = os.path.join(out_dir, "same.mp4")
    note = ce.fit_file(big, dst2, 100)
    check("a file already small enough is copied as it is", os.path.getsize(dst2) == size and "already" in note, note)
    try:
        ce.fit_file(big, os.path.join(out_dir, "nope.mp4"), 0.01); check("an impossible size is reported", False)
    except ce.CaptureError: check("an impossible size is reported", True)
    gif = os.path.join(out_dir, "x.gif")
    subprocess.run([ce.ffmpeg_path(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=15:d=4", "-vf", "noise=alls=40:allf=t", gif], check=True)
    gs = os.path.getsize(gif)
    if gs > 1.2 * 1024 * 1024:
        gd = os.path.join(out_dir, "g_small.gif")
        ce.fit_file(gif, gd, 1)
        check("a GIF is made to fit too", 0 < os.path.getsize(gd) <= 1024 * 1024, (gs, os.path.getsize(gd)))
    else:
        print("skip: test GIF only", gs)
check("the limit labels", ce.limit_from_label("No limit") == 0 and ce.limit_from_label(ce.DISCORD_TARGETS[1][0]) == 10 and ce.limit_from_label("?") == 0)
shutil.rmtree(out_dir, ignore_errors=True)
print("\nfailures:", len(fails))
sys.exit(1 if fails else 0)
