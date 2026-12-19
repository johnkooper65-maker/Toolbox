"""V36 Clipper engine: settings, encoders, the ffmpeg command, the pieces, the recorder with a made-up screen, the library, administrator."""
import os, sys, tempfile, time, io, subprocess, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
from toolbox_app import clipper_engine as ce
from toolbox_app.core import find_ffmpeg
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)
ff = find_ffmpeg()

# ---- settings
d = ce.clean(None)
check("defaults are complete", d["buffer_seconds"] == 30 and d["fps"] == 60 and d["encoder"] == "auto" and set(d["hotkeys"]) == {"save", "record", "show"})
check("default keys", d["hotkeys"]["save"]["label"] == "F8" and d["hotkeys"]["record"]["label"] == "Alt+F8")
c = ce.clean({"buffer_seconds": 61, "fps": 145, "height": 999, "quality": "x", "encoder": "gpu", "target": "moon", "accent": "red", "card_size": 5000, "layout": "wall",
              "hotkeys": {"save": {"id": "|vk:65", "label": "A"}, "record": {"id": "ctrl|key:f5", "label": "Ctrl+F5"}}})
check("nonsense falls back", c["buffer_seconds"] == 30 and c["fps"] == 60 and c["height"] == 1080 and c["quality"] == "balanced" and c["encoder"] == "auto" and c["target"] == "screen" and c["accent"] == "#7c3aed" and c["card_size"] == 360 and c["layout"] == "grid")
check("a bare letter is not a hotkey (it would block typing)", c["hotkeys"]["save"]["id"] == "|key:f8")
check("a good hotkey is kept", c["hotkeys"]["record"]["id"] == "ctrl|key:f5")
c2 = ce.clean({"hotkeys": {"save": {"id": "alt|key:f8", "label": "Alt+F8"}}})
check("two jobs on one key: all keys go back to the defaults", c2["hotkeys"] == ce.DEFAULTS["hotkeys"], c2["hotkeys"])
c3 = ce.clean({"buffer_seconds": 120, "fps": 60, "height": 720, "audio_mic": True, "toast": False, "folder": "/x/y"})
check("good values stay", c3["buffer_seconds"] == 120 and c3["fps"] == 60 and c3["height"] == 720 and c3["audio_mic"] is True and c3["toast"] is False and c3["folder"] == "/x/y")
check("folder default", str(ce.clips_folder(ce.clean({}))).endswith(os.path.join("Videos", "Toolbox clips")))

# ---- names
check("game name from a title", ce.game_name("Genshin Impact - 5.2") == "Genshin Impact" and ce.game_name("") == "" and ce.game_name("Honkai: Star Rail") == "Honkai Star Rail")
check("safe name", ce.safe_name('a<b>:c"/d') == "a b c d" and ce.safe_name("   ") == "Clip")

# ---- encoders
fake = lambda out, rc=0: (lambda cmd: subprocess.CompletedProcess(cmd, rc, stdout=out, stderr=""))
text = " V....D libx264  x\n V....D h264_nvenc nv\n V....D h264_amf amd\n"
check("listed encoders", ce.listed_encoders("ffmpeg", fake(text)) == {"cpu", "nvidia", "amd"})
check("none listed -> cpu", ce.listed_encoders("ffmpeg", fake("")) == {"cpu"})
calls = []
def run_(cmd):
    calls.append(cmd)
    if "-encoders" in cmd: return subprocess.CompletedProcess(cmd, 0, stdout=text, stderr="")
    return subprocess.CompletedProcess(cmd, 1 if "h264_nvenc" in cmd else 0, stdout="", stderr="")
good = ce.detect_encoders("ffmpeg", run_)
check("an encoder that can't start is skipped", good == ["amd", "cpu"], good)
check("pick: chosen one that works", ce.pick_encoder("amd", good) == "amd" and ce.pick_encoder("nvidia", good) == "amd" and ce.pick_encoder("auto", good) == "amd" and ce.pick_encoder("cpu", good) == "cpu" and ce.pick_encoder("auto", []) == "cpu")
real = ce.detect_encoders(ff)
check("real ffmpeg: the cpu encoder works", real and real[-1] == "cpu", real)
check("encoder args differ", "h264_nvenc" in ce.encoder_args("nvidia", "high", 60) and "libx264" in ce.encoder_args("cpu", "small", 30) and "60" in ce.encoder_args("cpu", "high", 60))

# ---- the command
s = ce.clean({"fps": 60, "height": 720})
cmd = ce.capture_command("ffmpeg", s, "cpu", "/w", geometry=((0, 0, 2560, 1440), (-1920, 0, 4480, 1440)))
j = " ".join(cmd)
check("screen: the first monitor only", "gdigrab" in j and "-offset_x 0" in j and "-video_size 2560x1440" in j and "-framerate 60" in j and "-i desktop" in j)
check("scale to the chosen height and even sizes", "scale=-2:'min(720,ih)'" in j and "format=yuv420p" in j)
check("pieces of one second", "-segment_time 1" in j and "seg_%06d.ts" in j and "-force_key_frames" in j)
cmd = ce.capture_command("ffmpeg", ce.clean({"target": "all"}), "cpu", "/w", geometry=((0, 0, 2560, 1440), (-1920, 0, 4480, 1440)), audio=True)
j = " ".join(cmd)
check("all screens + sound from stdin", "-offset_x -1920" in j and "-video_size 4480x1440" in j and "pipe:0" in j and "aac" in j and "-map 1:a:0" in j)
cmd = ce.capture_command("ffmpeg", ce.clean({"target": "window", "window_title": "Game", "cursor": False}), "cpu", "/w")
j = " ".join(cmd)
check("a window by its title, no cursor", "title=Game" in j and "-draw_mouse 0" in j)
check("source replaces the screen", "gdigrab" not in " ".join(ce.capture_command("ffmpeg", s, "cpu", "/w", source=["-f", "lavfi", "-i", "x"])))
check("clip command copies", "-c" in ce.clip_command("ffmpeg", "l.txt", "o.mp4") and "copy" in ce.clip_command("ffmpeg", "l.txt", "o.mp4"))

# ---- the sound mixer (no clock, no ffmpeg)
class Sink:
    def __init__(self): self.data = b""
    def write(self, b): self.data += b
import numpy as np
sink = Sink(); mx = ce.PcmMixer(sink)
one = (np.ones((4800, 2), dtype=np.int16) * 1000).tobytes()
mx.feed("system", one); mx.feed("mic", one); mx.set_gain("mic", 0.5)
mx.step(now=100.0); n = mx.step(now=100.1)
arr = np.frombuffer(sink.data, dtype=np.int16)
check("the mixer sends the time that passed (100 ms = 4800 samples)", n == 4800 and len(arr) == 4800 * 2, (n, len(arr)))
check("sources are added (1000 + 500) with their gain", int(arr[0]) == 1500, list(arr[:4]))
mx.step(now=100.2)
arr = np.frombuffer(sink.data, dtype=np.int16)
check("quiet source: silence keeps time", len(arr) == 9600 * 2 and not arr[9600:].any())
check("peak is measured", mx.peak["system"] > 0)
big = (np.ones((4800 * 3, 2), dtype=np.int16) * 30000).tobytes()
mx.feed("a", big); mx.feed("b", big)
sink2 = Sink(); mx2 = ce.PcmMixer(sink2); mx2.feed("a", big); mx2.feed("b", big); mx2.step(now=1.0); mx2.step(now=1.05)
check("loud sources are clipped, not wrapped", np.frombuffer(sink2.data, dtype=np.int16).max() == 32767)
check("sound that piles up is limited", len(mx2.pending["a"]) <= ce.RATE * 4 * 2)
class Broken:
    def write(self, b): raise OSError("x")
mx3 = ce.PcmMixer(Broken()); mx3.step(now=0.0); mx3.step(now=0.1)
check("a closed ffmpeg stops the mixer", mx3.stop_flag.is_set() and mx3.error)

# ---- the buffer from fake pieces
wd = tempfile.mkdtemp(); buf = ce.Buffer(wd)
for i in range(10):
    open(os.path.join(wd, "seg_%06d.ts" % i), "wb").write(b"x" * 10)
open(os.path.join(wd, "list.csv"), "w").write("".join("seg_%06d.ts,%d.000000,%d.000000\n" % (i, i, i + 1) for i in range(9)))
ps = buf.pieces()
check("ten pieces, nine finished", len(ps) == 10 and sum(p.done for p in ps) == 9)
check("the last 3 seconds = 3 pieces", [p.index for p in buf.last_seconds(3)] == [7, 8, 9])
check("asking for more than there is gives all", len(buf.last_seconds(500)) == 10)
check("since an index", [p.index for p in buf.since(8)] == [8, 9])
gone = buf.trim(3)
check("trim keeps the buffer + two spare pieces", gone == 5 and [p.index for p in buf.pieces()][0] == 5, (gone, [p.index for p in buf.pieces()]))
buf.trim(1, hold_from=5)
check("a running recording holds its pieces", buf.pieces()[0].index == 5)
check("newest index", buf.newest_index() == 9)
open(os.path.join(wd, "seg_000010.ts"), "wb").close()
check("an empty piece is ignored", buf.newest_index() == 9)

# ---- the recorder with a made-up screen
SRC = ["-re", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30"]
st = ce.clean({"buffer_seconds": 15, "fps": 30, "height": 0, "encoder": "cpu", "audio_system": False, "audio_mic": False, "show_game": True})
out_dir = tempfile.mkdtemp()
rec = ce.Recorder(st, source=SRC, title_fn=lambda: "My Game - level 3", encoders=["cpu"])
try:
    rec.save_clip(); check("no clip before it runs", False)
except ce.ClipperError as e:
    check("no clip before it runs", "isn't running" in str(e))
rec.start()
check("running", rec.running and rec.encoder == "cpu")
t0 = time.time()
while time.time() - t0 < 12 and rec.buf.total_seconds() < 4: time.sleep(.3)
check("pieces appear", rec.buf.total_seconds() >= 3, rec.buf.total_seconds())
path, title = rec.save_clip(2, folder=out_dir)
secs = ce.probe_seconds(path, ff)
check("a clip is a real video of about the asked length", os.path.isfile(path) and 1.5 <= secs <= 4.5 and path.endswith(".mp4"), (path, secs))
check("named after the game and the time", os.path.basename(path).startswith("My Game 20"), os.path.basename(path))
check("window title is returned", title == "My Game - level 3")
p2, _t = rec.save_clip(2, folder=out_dir)
check("two clips never overwrite each other", p2 != path and os.path.isfile(p2))
# a normal recording
check("start a recording", rec.start_recording() and rec.recording and not rec.start_recording())
time.sleep(3.2)
r = rec.stop_recording(folder=out_dir)
check("stop gives the whole recording", r is not None and os.path.isfile(r[0]) and ce.probe_seconds(r[0], ff) >= 2.0 and "recording" in r[0], r)
check("nothing to stop now", rec.stop_recording() is None and not rec.recording)
# the buffer stays small
time.sleep(1.2)
n_before = len(rec.buf.pieces())
check("old pieces are thrown away over time", n_before < 40)
rec.stop()
check("stop ends ffmpeg", not rec.running)
rec.cleanup()
check("cleanup removes the pieces", not os.path.isdir(rec.workdir))

# ffmpeg that dies is noticed
bad = ce.Recorder(st, source=["-f", "lavfi", "-i", "nonexistent_source_xyz"], encoders=["cpu"])
bad.start(); time.sleep(1.5)
check("a dead ffmpeg is noticed", "stopped by itself" in bad.problem(), bad.problem())
bad.cleanup()

# a recording with sound through a pretend sound card
class Handle:
    def close(self): pass
class Dev:
    def __init__(self, n, loop=False): self.name, self.channels, self.rate, self.loopback = n, 2, 48000, loop
class Backend:
    def __init__(self): self.cb = {}
    def default_output(self): return Dev("Speakers")
    def default_input(self): return Dev("Mic")
    def loopback_of(self, d): return Dev("Speakers [Loopback]", True)
    def open_capture(self, dev, on_data, frames):
        self.cb[dev.name] = on_data; return Handle()
be = Backend()
sa = ce.clean({"buffer_seconds": 15, "height": 0, "encoder": "cpu", "audio_system": True, "audio_mic": True})
rec2 = ce.Recorder(sa, source=SRC, audio_backend=be, encoders=["cpu"], title_fn=lambda: "")
rec2.start()
check("sound sources are opened", "Speakers [Loopback]" in be.cb and "Mic" in be.cb)
tone = (np.sin(np.arange(4800) / 10.0) * 8000).astype(np.int16)
stereo = np.stack([tone, tone], 1).tobytes()
t0 = time.time()
while time.time() - t0 < 4:
    be.cb["Speakers [Loopback]"](stereo); time.sleep(.1)
path3, _ = rec2.save_clip(3, folder=out_dir)
r = subprocess.run([ff, "-hide_banner", "-i", path3], capture_output=True, text=True).stderr
check("the clip has sound", "Audio: aac" in r, r[-300:])
check("levels are measured", rec2.levels().get("system", 0) > 0)
rec2.cleanup()
# no loopback: the picture still records, with a warning
class NoLoop(Backend):
    def loopback_of(self, d): return None
rec3 = ce.Recorder(sa, source=SRC, audio_backend=NoLoop(), encoders=["cpu"], title_fn=lambda: "")
rec3.start()
check("no loopback: carries on and says so", rec3.running and "no sound" in rec3.warning.lower(), rec3.warning)
rec3.cleanup()

# ---- the library
lib = ce.Library(out_dir, os.path.join(home, "idx.json"))
lib.note(path, "My Game", 2.0)
rows = lib.clips()
check("the library lists the clips", len(rows) >= 4 and any(r["path"] == path and r["game"] == "My Game" for r in rows), len(rows))
lib.set_favourite(path, True)
check("favourites", [r["path"] for r in lib.clips(only_favourites=True)] == [path] and lib.clips(sort="favourites")[0]["path"] == path)
check("search", all("my game" in (r["name"] + r["game"]).lower() for r in lib.clips(search="my game")) and lib.clips(search="zzzz") == [])
new = lib.rename(path, "Epic win?")
check("rename keeps the extension, drops bad letters", os.path.basename(new) == "Epic win.mp4" and os.path.isfile(new) and not os.path.isfile(path))
check("the notes follow the rename", lib.info(new).get("favourite") is True and lib.info(new).get("game") == "My Game")
try: lib.rename(new, "   "); check("empty name refused", False)
except ce.ClipperError: check("empty name refused", True)
try: lib.rename(new, Path(p2).stem); check("taken name refused", False)
except ce.ClipperError as e: check("taken name refused", "already exists" in str(e))
th = lib.thumbnail(new)
check("a thumbnail is made (and kept)", th is not None and th.width == 320 and lib.thumb_path(new).exists(), th)
lib2 = ce.Library(out_dir, os.path.join(home, "idx.json"))
check("the notes are kept on disk", lib2.info(new).get("favourite") is True)
lib.delete(new)
check("delete removes file, notes and thumbnail", not os.path.exists(new) and lib.info(new) == {} and not lib.thumb_path(new).exists())
for sort in ce.SORT_CHOICES:
    lib.clips(sort=sort)
check("every sort works", True)

# ---- administrator
check("not admin here", ce.is_admin() is False)
got = []
check("relaunch asks Windows for 'runas'", ce.relaunch_as_admin(lambda *a: (got.append(a), 42)[1]) is True and got[0][1] == "runas")
check("the person said no to UAC", ce.relaunch_as_admin(lambda *a: 5) is False)
check("relaunch fails safe", ce.relaunch_as_admin(lambda *a: 1 / 0) is False and ce.relaunch_as_admin() is False)
print("FAILS:", FAILS)
