"""V36.1: the microphone howl guard (microphone -> speakers -> microphone) mutes the microphone by itself."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import numpy as np
import tkinter as tk
from pathlib import Path
from toolbox_app import soundboard_engine as se, audio_engine as ae, launcher, killswitch as ks
from toolbox_app.tools import soundboard as sbt
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
R = 48000
rng = np.random.RandomState(7)
def stereo(mono): return np.repeat(mono[:, None], 2, axis=1).astype(np.float32)
def run_guard(gen, seconds):
    g = se.FeedbackGuard(); t = 0
    for k in range(int(seconds * 100)):
        n = 480
        if g.feed(gen(k, n)): return k / 100.0, g
    return None, g
# a howl that builds up: one tone, +12 dB per second, from very quiet
def howl(k, n, f=2300.0, start=0.003):
    t = (np.arange(n) + k * n) / R
    amp = min(1.0, start * 10 ** (12.0 * (k / 100.0) / 20.0))
    return stereo(np.sin(2 * np.pi * f * t) * amp * 32768)
when, g = run_guard(howl, 6)
check("a growing howl is caught", when is not None and when < 4.5, when)
check("... before it reaches full volume", when is not None and min(1.0, 0.003 * 10 ** (12.0 * when / 20.0)) < 0.9, when)
# a howl that is already at the ceiling
loud = lambda k, n: stereo(np.sin(2 * np.pi * 1800 * (np.arange(n) + k * n) / R) * 0.97 * 32768)
when, g = run_guard(loud, 3)
check("a pinned howl is caught within a second", when is not None and when < 1.0, when)
# speech-like: bursts of filtered noise rising and falling
def speech(k, n):
    env = 0.5 + 0.5 * np.sin(2 * np.pi * 3.0 * k / 100.0)
    x = rng.randn(n) * 0.25 * env
    x = np.convolve(x, np.ones(6) / 6, mode="same")
    return stereo(x * 32768)
check("speech-like sound is left alone", run_guard(speech, 20)[0] is None)
# loud noise / a crash cymbal
check("loud noise is left alone", run_guard(lambda k, n: stereo(rng.randn(n) * 0.5 * 32768), 10)[0] is None)
# music-like: several notes at once, loud
def music(k, n):
    t = (np.arange(n) + k * n) / R
    return stereo(sum(np.sin(2 * np.pi * f * t) * 0.15 for f in (220, 277, 330, 440, 554, 660)) * 32768)
check("loud music (many notes) is left alone", run_guard(music, 10)[0] is None)
# a steady loud single tone that is not rising and not at the ceiling (a test tone, a whistle held steady)
check("a steady moderately loud tone is left alone", run_guard(lambda k, n: stereo(np.sin(2 * np.pi * 700 * (np.arange(n) + k * n) / R) * 0.3 * 32768), 10)[0] is None)
# quiet room
check("a quiet room is left alone", run_guard(lambda k, n: stereo(rng.randn(n) * 0.002 * 32768), 10)[0] is None)
# reset
g.reset(); check("reset forgets", not g.tripped and not g.levels)
# ---- through the mixer
class H:
    def __init__(self): self.w = []
    def write(self, b): self.w.append(b)
    def close(self): pass
class B:
    def __init__(self): self.out = H()
    def open_playback(self, d, f): return self.out
    def open_capture(self, d, cb, f): self.cb = cb; return H()
spk = ae.Device(1, "Speakers", 2, 48000); mic = ae.Device(3, "Microphone", 1, 48000)
b = B(); m = se.Mixer(b, spk, mic=mic, mic_volume=1.0); m.start()
t0 = time.time(); k = 0
while time.time() - t0 < 12 and not m.feedback_muted:
    t = (np.arange(480) + k * 480) / R
    amp = min(1.0, 0.003 * 10 ** (12.0 * (k / 100.0) / 20.0))
    b.cb((np.sin(2 * np.pi * 2300 * t) * amp * 32768).astype("<i2").tobytes()); k += 1; time.sleep(0.01)
check("the mixer mutes the microphone when it howls", m.feedback_muted and m.feedback_count == 1 and m.report()["feedback_muted"], (m.feedback_muted, k))
n_before = len(b.out.w)
for _ in range(60):
    b.cb((np.sin(2 * np.pi * 2300 * np.arange(480) / R) * 0.9 * 32768).astype("<i2").tobytes()); time.sleep(0.01)
time.sleep(0.05)
tail = np.frombuffer(b"".join(b.out.w[-12:]), dtype="<i2")
check("... and nothing of it reaches the output any more", np.abs(tail).max() == 0, int(np.abs(tail).max()))
m.clear_feedback()
for _ in range(60):
    b.cb((np.sin(2 * np.pi * 300 * np.arange(480) / R) * 0.2 * 32768).astype("<i2").tobytes()); time.sleep(0.01)
time.sleep(0.2)
tail = np.frombuffer(b"".join(b.out.w[-40:]), dtype="<i2")
check("after Unmute the microphone is heard again", not m.feedback_muted and np.abs(tail).max() > 1000, (m.feedback_muted, int(np.abs(tail).max()), len(tail), len(b.out.w)))
m.stop()
# the guard can be switched off
b = B(); m = se.Mixer(b, spk, mic=mic); m.guard_on = False; m.start()
for k in range(250):
    b.cb((np.sin(2 * np.pi * 1800 * (np.arange(480) + k * 480) / R) * 0.97 * 32768).astype("<i2").tobytes()); time.sleep(0.004)
check("with the guard off nothing is muted", not m.feedback_muted); m.stop()
# a steady tone like the old tests use must pass
b = B(); m = se.Mixer(b, spk, mic=mic); m.start(); t0 = time.time()
tone = (np.sin(2 * np.pi * 300 * np.arange(480) / R) * 9000).astype("<i2").tobytes()
while time.time() - t0 < 2.5: b.cb(tone); time.sleep(.01)
check("an ordinary steady microphone sound is not a howl", not m.feedback_muted); m.stop()

# ---- the tool shows it
class Handle:
    def __init__(self): self.written = []
    def write(self, bb): self.written.append(bb)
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
fake = Fake(); work = Path(tempfile.mkdtemp())
sbt.SoundboardTool.backend_factory = staticmethod(lambda: fake)
sbt.SoundboardTool.problem_check = staticmethod(lambda: "")
sbt.SoundboardTool.library_factory = staticmethod(lambda: se.Library(work / "lib"))
root = tk.Tk(); root.geometry("1000x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
pump(.5); app.open_by_id("Soundboard"); pump(1.0)
tool = app.tool
tool.out_var.set("CABLE Input (VB-Audio Virtual Cable)"); tool.mic_var.set("Microphone"); tool.apply_audio(); pump(1.0, lambda: tool.mixer is not None and tool.mixer.running)
check("the tool has a running mixer with the mic", tool.mixer is not None and tool.mixer.mic is not None)
if tool.mixer is not None:
    k = 0
    t0 = time.time()
    while time.time() - t0 < 12 and not tool.mixer.feedback_muted:
        t = (np.arange(480) + k * 480) / R
        amp = min(1.0, 0.003 * 10 ** (12.0 * (k / 100.0) / 20.0))
        fake.mic_cb((np.sin(2 * np.pi * 2300 * t) * amp * 32768).astype("<i2").tobytes()); k += 1; root.update(); time.sleep(0.01)
    pump(.5, lambda: tool.feedback_btn.winfo_ismapped())
    check("the tool says Feedback! and offers to unmute", "Feedback" in tool.audio_msg["text"] and tool.feedback_btn.winfo_ismapped(), tool.audio_msg["text"])
    tool.feedback_btn.invoke(); pump(.2)
    check("Unmute puts the microphone back and hides the button", not tool.mixer.feedback_muted and not tool.feedback_btn.winfo_ismapped())
tool.go_back(); pump(.3)
print("FAILS:", fails)
