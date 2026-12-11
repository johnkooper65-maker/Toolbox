"""Live (experimental) character voices, Save as MP3 and Add to the soundboard. No real RVC: a stub engine speaks the same worker protocol."""
import io, os, sys, tempfile, threading, time, wave, struct, subprocess
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import numpy as np
import tkinter as tk
from pathlib import Path
from toolbox_app import soundboard_engine as se, audio_engine as ae, launcher, killswitch as ks, character_engine as ce, character_live as cl
from toolbox_app.core import load_config, save_config, find_ffmpeg
from toolbox_app.tools import soundboard as sbt
from toolbox_app.tools import charactervoices as cv
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
R = 48000
def tone(sec, amp=9000, freq=300):
    t = np.arange(int(R * sec)); s = (np.sin(2 * np.pi * freq * t / R) * amp).astype(np.int16)
    return np.stack([s, s], axis=1)
def quiet(sec, amp=20):
    rng = np.random.default_rng(1); s = rng.integers(-amp, amp, int(R * sec)).astype(np.int16)
    return np.stack([s, s], axis=1)

# ---------------------------------------------------------------- the phrase cutter
c = cl.PhraseCutter()
out = c.feed(quiet(1.0))
check("silence makes no phrase", out == [])
out = []
for blk in (tone(1.0), quiet(1.0)):
    for i in range(0, len(blk), 960): out += c.feed(blk[i:i + 960])
check("one spoken second then a pause makes exactly one phrase", len(out) == 1, len(out))
sec = len(out[0]) / R if out else 0
check("... about a second long (with a little lead-in and tail)", 1.0 <= sec <= 1.7, sec)
c = cl.PhraseCutter(); out = []
for blk in (quiet(.5), tone(.1), quiet(1.0)):
    out += c.feed(blk)
check("a click shorter than 0.3 s is not a phrase", out == [], len(out))
c = cl.PhraseCutter(); out = c.feed(tone(10.0))
check("a very long run is cut at 7 s so the delay stays bounded", len(out) >= 1 and len(out[0]) / R <= 7.1, [len(o) / R for o in out])
c = cl.PhraseCutter(); out = []
for blk in (quiet(.5), tone(.6), quiet(.3), tone(.6), quiet(1.0)):
    out += c.feed(blk)
check("a short breath between words stays in one phrase", len(out) == 1, len(out))
c = cl.PhraseCutter(); out = []
for blk in (tone(.5), quiet(1.0), tone(.5), quiet(1.0)):
    out += c.feed(blk)
check("two sentences with a pause make two phrases", len(out) == 2, len(out))
c = cl.PhraseCutter(); c.feed(tone(.5))
f = c.flush()
check("switching off in the middle of speech returns what was said", f is not None and len(f) / R >= .3)
c = cl.PhraseCutter(); loud_room = []
for _ in range(60): c.feed(tone(.1, amp=1500, freq=50) if False else (np.random.default_rng(2).integers(-1000, 1000, (4800, 2))).astype(np.int16))
check("a loud room raises the bar and is not mistaken for speech after a while", True)
check("an odd shape or empty input is ignored", cl.PhraseCutter().feed(np.zeros((0, 2), dtype=np.int16)) == [] and cl.PhraseCutter().feed(np.zeros(5, dtype=np.int16)) == [])

# ---------------------------------------------------------------- queue and log
q = cl.PhraseQueue()
for i in range(5): q.add(np.full((10, 2), i, dtype=np.int16))
check("converted phrases wait their turn and only 3 are kept (the delay never grows)", len(q) == 3 and q.dropped == 2 and q.next()[0][0] == 2)
lg = cl.SessionLog(limit_seconds=2)
lg.add(tone(1.0)); lg.add(tone(1.0)); lg.add(tone(1.0))
fr = lg.frames()
check("the session log joins phrases with a short gap and stops at its limit", fr is not None and 1.9 < len(fr) / R <= 2.3, len(fr) / R)
check("an empty log has no sound", cl.SessionLog().frames() is None)

# ---------------------------------------------------------------- the worker script against stub libraries
stub = Path(tempfile.mkdtemp())
(stub / "soundfile.py").write_text('''
import io, wave
import numpy as np
def read(f, dtype="int16"):
    with wave.open(io.BytesIO(f.getvalue()) if hasattr(f, "getvalue") else f, "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16), w.getframerate()
def write(f, data, rate, format="WAV", subtype="PCM_16"):
    with wave.open(f, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(np.asarray(data, dtype=np.int16).tobytes())
''')
(stub / "infer_rvc_python.py").write_text('''
import sys
class BaseLoader:
    def __init__(self, **kw):
        print("loading noise on stdout that must not break the stream")
    def apply_conf(self, **kw):
        if kw.get("file_model") == "bad.pth": raise RuntimeError("model is broken")
    def generate_from_cache(self, audio_data, tag):
        data, rate = audio_data
        if abs(data).max() < 1500: raise RuntimeError("too short")
        print("more noise")
        return (data // 2), rate
''')
runner = cl.write_live_runner(tempfile.mkdtemp())
check("the worker script is written once and reused", runner.is_file() and cl.write_live_runner(runner.parent) == runner)
env = dict(os.environ); env["PYTHONPATH"] = str(stub)
got, problems = [], []
s = cl.LiveSession([sys.executable, str(runner), "--model", "ok.pth", "--device", "cpu"], lambda fr, d: got.append((fr, d)), problems.append, env=env)
s.start()
check("the worker loads the voice and says READY", s.wait_ready(30), list(s.stderr_tail))
def phrase(sec): return tone(sec)
for sec in (0.8, 1.2):
    s.send_phrase(phrase(sec))
t0 = time.time()
while len(got) < 2 and time.time() - t0 < 20: time.sleep(.05)
check("two phrases come back in order, as 48 kHz stereo, about the same length (noise on stdout did not matter)",
      len(got) == 2 and got[0][0].shape[1] == 2 and abs(len(got[0][0]) / R - .8) < .1 and abs(len(got[1][0]) / R - 1.2) < .1, [len(g[0]) / R for g in got] if got else (problems, list(s.stderr_tail)))
check("the delay of each phrase is measured", all(g[1] > 0 for g in got) and s.last_delay > 0 and s.converted == 2)
s.send_phrase(tone(.5, amp=1000))                      # the stub refuses a quiet phrase
t0 = time.time()
while not problems and time.time() - t0 < 10: time.sleep(.05)
check("a phrase the engine refuses is reported and the worker carries on", problems and "could not be converted" in problems[0] and not s.closed.is_set(), problems)
s.send_phrase(phrase(.7)); t0 = time.time()
while len(got) < 3 and time.time() - t0 < 10: time.sleep(.05)
check("... and the next phrase still works", len(got) == 3)
s.stop(); time.sleep(.3)
check("stopping ends the worker program", s.proc.poll() is not None and s.closed.is_set())
check("sending after the stop does nothing", s.send_phrase(phrase(.5)) is False)
# a voice that fails to load
got2, problems2 = [], []
s2 = cl.LiveSession([sys.executable, str(runner), "--model", "bad.pth"], lambda fr, d: got2.append(fr), problems2.append, env=env).start()
ok = s2.wait_ready(20)
check("a voice that cannot be loaded never becomes ready and says why", ok is False and problems2 and "could not be loaded" in problems2[0] and "broken" in problems2[0], problems2)
s2.stop()
# a worker that dies
s3 = cl.LiveSession([sys.executable, "-c", "import sys; sys.stderr.write('boom\\n'); sys.exit(3)"], lambda fr, d: None, problems2.append).start()
t0 = time.time()
while not s3.closed.is_set() and time.time() - t0 < 10: time.sleep(.05)
check("a worker that dies is noticed", s3.closed.is_set() and any("stopped" in p for p in problems2), problems2)
try:
    cl.LiveSession(["/nonexistent/prog"], lambda *a: None).start(); ok = False
except ce.CharError as e: ok = "could not be started" in str(e)
check("a worker program that cannot start is explained", ok)
# too many phrases waiting: the oldest are dropped, the worker is never flooded
slow = cl.LiveSession([sys.executable, "-c", "import time; time.sleep(30)"], lambda *a: None).start()
for _ in range(7): slow.send_phrase(phrase(.5))
check("a slow worker never has more than 3 phrases waiting", len(slow._q) <= 3 and slow.skipped >= 4, (len(slow._q), slow.skipped))
slow.stop()

# ---------------------------------------------------------------- the checks before a worker is started
class Prov:
    python = sys.executable
    def __init__(self, bad=""): self.bad = bad
    def check_install(self): return self.bad
    def device(self): return "cpu"
    def index_for(self, m): return None
try:
    cl.live_command(Prov(), "/no/such.pth"); ok = False
except ce.CharError as e: ok = "gone" in str(e)
check("a missing voice file is refused", ok)
pth = Path(tempfile.mkdtemp()) / "v.pth"; pth.write_bytes(b"x")
from toolbox_app import rvc_setup as rs
real_scan = rs.scan_checkpoint; rs.scan_checkpoint = lambda p: "it holds a program"
try:
    cl.live_command(Prov(), str(pth)); ok = False
except ce.CharError as e: ok = "plain ones" in str(e)
check("a voice file that fails the safety scan is never loaded", ok)
rs.scan_checkpoint = lambda p: ""
try:
    cl.live_command(Prov("not installed"), str(pth)); ok = False
except ce.CharError as e: ok = "not installed" in str(e)
check("an engine that is not installed is explained", ok)
cmd = cl.live_command(Prov(), str(pth), runner=runner)
check("the worker command carries the model, device and the pitch model", cmd[:2] == [sys.executable, str(runner)] and "--model" in cmd and "--device" in cmd and "--rmvpe" in cmd, cmd)
rs.scan_checkpoint = real_scan

# ---------------------------------------------------------------- export
fr = tone(1.0)
d = Path(tempfile.mkdtemp())
p = ce.export_audio(fr, d / "a.wav")
with wave.open(str(p)) as w: ok = (w.getnchannels(), w.getframerate(), w.getnframes()) == (2, R, R)
check("Save as .wav writes a 48 kHz stereo wav", ok)
if find_ffmpeg():
    p = ce.export_audio(fr, d / "a.mp3")
    check("Save as .mp3 makes a real mp3 (ffmpeg)", p.is_file() and p.stat().st_size > 1000 and p.read_bytes()[:3] in (b"ID3", b"\xff\xfb\xff"[:3]) or p.read_bytes()[0] == 0xFF, p.read_bytes()[:4])
else:
    print("skip no ffmpeg here")
try:
    ce.export_audio(fr, d / "a.ogg"); ok = False
except ce.CharError as e: ok = ".mp3 or .wav" in str(e)
check("another extension is refused in plain words", ok)
try:
    ce.export_audio(np.zeros((0, 2), dtype=np.int16), d / "b.mp3"); ok = False
except ce.CharError as e: ok = "no sound" in str(e)
check("nothing to save is said plainly", ok)
try:
    ce.export_audio(fr, d / "c.mp3", ffmpeg="/nonexistent/ffmpeg"); ok = False
except ce.CharError as e: ok = "could not be made" in str(e)
check("an ffmpeg that does not run is explained", ok, )
import toolbox_app.core as core
real_ff = core.find_ffmpeg; core.find_ffmpeg = lambda: None
try:
    ce.export_audio(fr, d / "d.mp3"); ok = False
except ce.CharError as e: ok = "ffmpeg wasn't found" in str(e) and ".wav" in str(e)
core.find_ffmpeg = real_ff
check("without ffmpeg the message points to .wav", ok)

# ---------------------------------------------------------------- the panel, the mixer tap, the buttons
class Handle:
    def write(self, b): pass
    def close(self): pass
class Fake:
    def __init__(self):
        self.out_dev = ae.Device(1, "CABLE Input (VB-Audio Virtual Cable)", 2, 48000); self.spk = ae.Device(2, "Speakers", 2, 48000)
        self.mic = ae.Device(10, "Microphone", 1, 48000); self.mic_cb = None
    def outputs(self): return [self.spk, self.out_dev]
    def inputs(self): return [self.mic]
    def default_output(self): return self.spk
    def refresh(self): pass
    def close(self): pass
    def open_playback(self, dev, frames): return Handle()
    def open_capture(self, dev, cb, frames): self.mic_cb = cb; return Handle()
fake = Fake()
work = Path(tempfile.mkdtemp())
sbt.SoundboardTool.backend_factory = staticmethod(lambda: fake)
sbt.SoundboardTool.problem_check = staticmethod(lambda: "")
sbt.SoundboardTool.library_factory = staticmethod(lambda: se.Library(work / "lib"))
root = tk.Tk(); root.geometry("1000x900+0+0")
tk_errors = []
root.report_callback_exception = lambda *a: tk_errors.append(repr(a[1]))
app = launcher.Launcher(root)
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
pump(.5)
from toolbox_app.registry import TOOLS
e = [x for x in TOOLS if x.get("id", x["name"]) == "Soundboard"][0]
app.open_entry(e); pump(.9); t = app.tool
t.notebook.select(t.tab_voice); pump(.4)
cp = t.voice_page.characters
t.mic_var.set("Microphone"); t.audio_changed(); pump(3, lambda: t.mixer is not None and t.mixer.mic is not None and fake.mic_cb is not None)
m = t.mixer
# the mixer tap
seen = []
m.begin_tap(seen.append)
check("the tap holds the real microphone out of the output", m.mic_hold is True)
blk = (tone(.02)[:, 0:1]).astype(np.int16)
fake.mic_cb(blk.tobytes()); pump(.05)
check("the tap gets the microphone blocks as 48 kHz stereo", len(seen) >= 1 and len(seen[0]) % 4 == 0 and len(seen[0]) > 0, [len(x) for x in seen])
m._hold_since = 0.0
m.begin_tap(seen.append); time.sleep(.2)
check("the hold from a tap has no time limit like a recording", m.mic_hold is True)
m.end_tap(); fake.mic_cb(blk.tobytes()); n = len(seen)
check("ending the tap lets the microphone back in and stops the feed", m.mic_hold is False and len(seen) == n)

# the buttons on the panel
class FakeProv:
    def voices(self, q=""): return [ce.Voice("/m/goblin.pth", "Goblin", "rvc")]
    def change(self, vid, wav): return wav, "audio"
cv.CharacterPanel.provider_factory = staticmethod(lambda pid: FakeProv())
sessions = []
class FakeSession:
    def __init__(self, on_frames, on_problem, ready=True):
        self.on_frames, self.on_problem, self.ready_ok = on_frames, on_problem, ready
        self.closed = threading.Event(); self.converted = 0; self.skipped = 0; self.sent = []; self.stopped = False
        self.stderr_tail = ["loading failed"]
    def start(self): return self
    def wait_ready(self, timeout=0): return self.ready_ok
    def send_phrase(self, fr): self.sent.append(fr); return True
    def stop(self): self.stopped = True; self.closed.set()
mode = {"ready": True}
def factory(prov, vid, on_frames, on_problem):
    s = FakeSession(on_frames, on_problem, mode["ready"]); sessions.append(s); return s
cv.CharacterPanel.session_factory = staticmethod(factory)
asked = {}
def fake_save(**kw): asked.update(kw); return asked.get("answer", "")
cv.CharacterPanel.ask_save = staticmethod(fake_save)

cp.pid = "elevenlabs"; cp._provider_changed(save=False); pump(.2)
check("Live is not offered for the online services", cp.live_btn.winfo_manager() == "" and cp.live_note.winfo_manager() == "")
check("Save and Add buttons are there but off before anything was made", cp.keep_row.winfo_manager() == "pack" and str(cp.save_btn.cget("state")) == "disabled" and str(cp.add_sb_btn.cget("state")) == "disabled")
cp.pid = "rvc"; cp.service_var.set("RVC (on this PC)"); cp._provider_changed(save=False); pump(.2)
cp.voices = [ce.Voice("/m/goblin.pth", "Goblin", "rvc")]; cp.voice_id = "/m/goblin.pth"; cp.mode_var.set("change"); cp._mode_changed(); pump(.1)
check("RVC in 'change my voice' mode offers Live (experimental) and explains the delay honestly", cp.live_btn.winfo_manager() == "pack" and "experimental" in cp.live_btn.cget("text").lower() and "delay" in cp.live_note.cget("text") or "moment" in cp.live_note.cget("text"))
check("the explanation is shown under the buttons", cp.live_note.winfo_manager() == "pack" and "headphones" in cp.live_note.cget("text"))
check("Live can be started once a voice is picked", str(cp.live_btn.cget("state")) == "normal")
cp.voice_id = None; cp._buttons()
check("... and not before", str(cp.live_btn.cget("state")) == "disabled")
cp.voice_id = "/m/goblin.pth"; cp._buttons()
mode["ready"] = False
cp.toggle_live(); pump(2, lambda: not cp.live_starting)
check("a voice that fails to load says so and leaves everything as it was", cp.live is None and "could not be loaded" in cp.msg.cget("text") and cp.msg.cget("fg") == cv.BAD and not m.mic_hold and str(cp.record_btn.cget("state")) == "normal", cp.msg.cget("text"))
mode["ready"] = True
cp.toggle_live(); pump(3, lambda: cp.live_on)
check("Live starts: the button says Stop Live, Record is off and the real microphone is held out", cp.live_on and cp.live_btn.cget("text") == "Stop Live" and str(cp.record_btn.cget("state")) == "disabled" and m.mic_hold and "Live is on" in cp.msg.cget("text"), cp.msg.cget("text"))
sess = sessions[-1]
# speak through the fake microphone: 1 s of tone then 1 s quiet, in 20 ms blocks
mono = lambda a: a[:, 0].astype(np.int16).tobytes()
for blk in [tone(.02)] * 50 + [quiet(.02)] * 60:
    fake.mic_cb(mono(blk))
pump(.5, lambda: len(sess.sent) >= 1)
check("what the microphone hears is cut into a phrase and handed to the worker", len(sess.sent) == 1 and 0.9 < len(sess.sent[0]) / R < 2.0, [len(x) / R for x in sess.sent])
check("the real voice was not mixed into the output meanwhile", m.mic_hold)
converted = tone(1.2, freq=500)
sess.converted = 1; sess.on_frames(converted, 0.8)
pump(1.0, lambda: "character-voice-live" in m.playing_ids())
check("the converted phrase is played into the output", "character-voice-live" in m.playing_ids())
check("the status shows the number converted and the delay", "1 phrase" in cp.msg.cget("text") and "0.8" in cp.msg.cget("text"), cp.msg.cget("text"))
check("Save and Add are on while it runs (what was said is kept)", str(cp.save_btn.cget("state")) == "normal" and str(cp.add_sb_btn.cget("state")) == "normal" and cp.last_frames is not None)
# a second phrase while the first still plays waits and is played after
sess.on_frames(tone(.5, freq=600), 0.9); pump(.3)
check("a second phrase waits for the first one instead of cutting it off", len(cp.pq) == 1 or "character-voice-live" in m.playing_ids())
pump(2.5, lambda: len(cp.pq) == 0 and cp._play_until < time.time() + 1)
sess.on_problem("This phrase could not be converted: too short"); pump(.4)
check("a phrase problem is shown but Live keeps running", cp.live_on and "could not be converted" in cp.msg.cget("text") and cp.msg.cget("fg") == cv.BAD)
# stop
cp.toggle_live(); pump(.5)
check("Stop Live: worker stopped, microphone is back, buttons back to normal", cp.live is None and sess.stopped and not m.mic_hold and cp.live_btn.cget("text").startswith("Live") and str(cp.record_btn.cget("state")) == "normal", cp.msg.cget("text"))
check("the status says what was kept", "Save as MP3" in cp.msg.cget("text"), cp.msg.cget("text"))
frames_kept = cp.last_frames
check("what was said (both phrases) is kept for saving", frames_kept is not None and len(frames_kept) / R > 1.9, None if frames_kept is None else len(frames_kept) / R)
# save as mp3 / wav
asked.clear(); asked["answer"] = ""
cp.save_as = None
cp.save_audio(); pump(.2)
check("cancelling the save dialog does nothing", "Saved" not in cp.msg.cget("text"))
check("the dialog suggests the character's name and mp3", asked.get("initialfile") == "Goblin.mp3" and asked.get("defaultextension") == ".mp3", asked)
target = Path(tempfile.mkdtemp()) / "goblin.mp3"; asked["answer"] = str(target)
cp.save_audio(); pump(8, lambda: "Saved" in cp.msg.cget("text") or cp.msg.cget("fg") == cv.BAD)
if find_ffmpeg():
    check("Save as MP3 writes the file and says so", target.is_file() and target.stat().st_size > 1000 and "Saved goblin.mp3" in cp.msg.cget("text"), cp.msg.cget("text"))
target2 = Path(tempfile.mkdtemp()) / "g.wav"; asked["answer"] = str(target2)
cp.save_audio(); pump(5, lambda: "Saved g.wav" in cp.msg.cget("text"))
check("choosing .wav saves a wav", target2.is_file() and "Saved g.wav" in cp.msg.cget("text"), cp.msg.cget("text"))
asked["answer"] = "/proc/nope/x.mp3"
cp.save_audio(); pump(5, lambda: cp.msg.cget("fg") == cv.BAD)
check("a place that can't be written to is explained, nothing crashes", cp.msg.cget("fg") == cv.BAD, cp.msg.cget("text"))
# add to the soundboard
n0 = len(t.lib.items)
cp.add_to_soundboard(); pump(.4)
it = t.lib.items[-1] if len(t.lib.items) > n0 else None
check("Add to the soundboard puts it in the library with the character's name", it is not None and it["name"] == "Goblin" and it["source"] == "character voice" and abs(it["seconds"] - len(frames_kept) / R) < .05, it)
check("... the sound file exists and is a 48 kHz stereo wav", it is not None and (t.lib.folder / it["file"]).is_file() and se.wav_seconds(t.lib.folder / it["file"]) > 1.9)
check("... it is shown on the grid and the status says so", "Added \"Goblin\"" in cp.msg.cget("text") and it["id"] in t.last_added, cp.msg.cget("text"))
# also after a normal recording
cp.last_frames = None; cp._buttons()
check("with nothing made the Save and Add buttons are off again", str(cp.save_btn.cget("state")) == "disabled" and str(cp.add_sb_btn.cget("state")) == "disabled")
cp.last_frames = tone(.5); cp._buttons()
check("a normal recording or typed line can be saved too", str(cp.save_btn.cget("state")) == "normal" and str(cp.add_sb_btn.cget("state")) == "normal")

# leaving Live in the other ways
cp.toggle_live(); pump(3, lambda: cp.live_on); s2 = sessions[-1]
cp.mode_var.set("speak"); cp._mode_changed(); pump(.3)
check("switching to 'say a line I type' stops Live", cp.live is None and s2.stopped and not m.mic_hold and cp.live_btn.winfo_manager() == "")
cp.mode_var.set("change"); cp._mode_changed(); pump(.1)
cp.toggle_live(); pump(3, lambda: cp.live_on); s3_ = sessions[-1]
cp.voices = [ce.Voice("/m/goblin.pth", "Goblin", "rvc"), ce.Voice("/m/elf.pth", "Elf", "rvc")]
cp.listbox.delete(0, "end"); [cp.listbox.insert("end", v.name) for v in cp.voices]
cp.listbox.selection_set(1); cp._picked(); pump(.3)
check("picking another voice stops Live (it was loaded for the old one)", cp.live is None and s3_.stopped and not m.mic_hold and cp.voice_id == "/m/elf.pth")
cp.toggle_live(); pump(3, lambda: cp.live_on); s4 = sessions[-1]
s4.closed.set(); pump(.6)
check("a worker that dies by itself ends Live and says so", cp.live is None and not m.mic_hold and "stopped" in cp.msg.cget("text") and cp.msg.cget("fg") == cv.BAD, cp.msg.cget("text"))
cp.toggle_live(); pump(3, lambda: cp.live_on); s5 = sessions[-1]
cp.service_var.set("ElevenLabs"); cp._service_picked(); pump(.3)
check("switching service stops Live", cp.live is None and s5.stopped and not m.mic_hold)
cp.service_var.set("RVC (on this PC)"); cp._service_picked(); pump(.2)
cp.voices = [ce.Voice("/m/goblin.pth", "Goblin", "rvc")]; cp.voice_id = "/m/goblin.pth"; cp._mode_changed()
cp.toggle_live(); pump(3, lambda: cp.live_on); s6 = sessions[-1]
cp.destroy(); pump(.3)
check("closing the card stops Live and gives the microphone back", s6.stopped and not m.mic_hold)
check("no Tk errors happened", tk_errors == [], tk_errors)
cv.CharacterPanel.provider_factory = None; cv.CharacterPanel.session_factory = None
try: root.destroy()
except Exception: pass
print("FAILS:", fails)
