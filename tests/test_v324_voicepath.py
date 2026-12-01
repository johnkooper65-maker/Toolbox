import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import numpy as np
from toolbox_app import soundboard_engine as se, audio_engine as ae
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
class H:
    def __init__(self): self.w = []; self.closed = False
    def write(self, b): self.w.append(b)
    def close(self): self.closed = True
class B:
    def __init__(self): self.cb = None
    def open_playback(self, d, f): self.out = H(); return self.out
    def open_capture(self, d, cb, f): self.cb = cb; return H()
cable = ae.Device(1, "CABLE Input (VB-Audio Virtual Cable)", 2, 48000)
spk = ae.Device(2, "Speakers", 2, 48000)
mic = ae.Device(3, "Microphone", 1, 44100)
def run(out, amp, secs=2.2, feed=True):
    b = B(); m = se.Mixer(b, out, mic=mic); m.start()
    t0 = time.time()
    tone = (np.sin(2 * np.pi * 300 * np.arange(441) / 44100) * amp).astype(np.int16).tobytes()
    while feed and time.time() - t0 < secs:
        b.cb(tone); time.sleep(.01)
    if not feed: time.sleep(secs)
    rep = m.report(); m.stop(); return rep, b
rep, b = run(cable, 9000)
check("blocks are counted", rep["mic_blocks"] > 100 and rep["out_blocks"] > 100 and rep["mic_passed"] > 50, rep)
check("the loudest block is measured (9000/32768 = 27%)", 0.25 < rep["mic_peak"] < 0.3, rep["mic_peak"])
check("report names the devices and formats", rep["mic"] == "Microphone" and rep["mic_rate"] == 44100 and rep["out"].startswith("CABLE Input") and rep["mic_channels"] == 1)
out = np.frombuffer(b"".join(b.out.w), np.int16)
check("the microphone is really in what is written to the output", np.abs(out).max() > 5000, np.abs(out).max())
prob, lines = se.voice_path_report(rep, True, True)
check("all well: no problem, says what to pick in Discord", prob == "" and any("CABLE Output" in l for l in lines), (prob, lines))
rep, _ = run(spk, 9000)
prob, _l = se.voice_path_report(rep, True, True)
check("output is the speakers while a cable exists: says to set up", "not the virtual cable" in prob and "Set up for Discord" in prob, prob)
prob, _l = se.voice_path_report(rep, True, False)
check("... and without a cable: install it", "no virtual cable" in prob, prob)
rep, _ = run(cable, 0)
prob, _l = se.voice_path_report(rep, True, True)
check("only silence: points at mute and Windows privacy", "silence" in prob and "Privacy" in prob, prob)
rep, _ = run(cable, 0, feed=False)
prob, _l = se.voice_path_report(rep, True, True)
check("nothing delivered at all: says Windows hands over no sound", "delivers no sound" in prob, prob)
rep, _ = run(cable, 9000, secs=.5)
prob, lines = se.voice_path_report(rep, True, True)
check("just started: no verdict yet", prob == "" and any("Only just started" in l for l in lines))
prob, lines = se.voice_path_report(None, True, True)
check("no mixer", "no output is open" in prob)
b = B(); m = se.Mixer(b, cable); m.start(); rep = m.report(); m.stop()
prob, lines = se.voice_path_report(rep, True, True)
check("no microphone picked", "No microphone is picked" in prob and any("none picked" in l for l in lines))
rep = dict(rep, mic="Microphone", mic_rate=48000, mic_channels=1, error="The sound stopped: device unplugged", running=False, seconds=5)
prob, _l = se.voice_path_report(rep, False, True)
check("a stopped mixer shows its error", "unplugged" in prob)
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
