"""V36: the Voice changer's playback is its own switch: the second output can carry only the voice (no sounds)."""
import os, sys, time
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import numpy as np
from toolbox_app import soundboard_engine as se, audio_engine as ae
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
class Handle:
    def __init__(self): self.closed = False; self.written = []
    def write(self, b): self.written.append(b)
    def close(self): self.closed = True
class Fake:
    def __init__(self):
        self.out_dev = ae.Device(1, "CABLE Input (VB-Audio Virtual Cable)", 2, 48000)
        self.spk = ae.Device(2, "Speakers", 2, 48000)
        self.mic = ae.Device(10, "Microphone", 1, 48000)
        self.handles = {}; self.mic_cb = None; self.mic_h = Handle()
    def open_playback(self, dev, frames):
        h = Handle(); self.handles[dev.name] = h; return h
    def open_capture(self, dev, cb, frames):
        self.mic_cb = cb; return self.mic_h
def all_out(h): return np.frombuffer(b"".join(h.written), np.int16).reshape(-1, 2)
for sounds_on in (False, True):
    fb = Fake()
    m = se.Mixer(fb, fb.out_dev, mic=fb.mic, monitor=fb.spk); m.monitor_voice = True; m.monitor_sounds = sounds_on; m.start(); time.sleep(.1)
    mic_chunk = np.full(480, 2000, np.int16).tobytes()
    for _ in range(10): fb.mic_cb(mic_chunk)
    m.play("a", np.full((960, 2), 1000, np.int16)); time.sleep(.4)
    mon = all_out(fb.handles["Speakers"])
    has_voice = ((mon[:, 0] == 2000) | (mon[:, 0] == 3000)).any()
    has_sound = ((mon[:, 0] == 1000) | (mon[:, 0] == 3000)).any()
    check(f"sounds_on={sounds_on}: the voice reaches the speakers", has_voice)
    check(f"sounds_on={sounds_on}: the sounds {'do' if sounds_on else 'do not'} reach the speakers", has_sound == sounds_on, set(mon[:, 0].tolist()))
    m.stop()
fb = Fake()
m = se.Mixer(fb, fb.out_dev, mic=fb.mic, monitor=fb.spk); m.monitor_sounds = True; m.start(); time.sleep(.1)
for _ in range(10): fb.mic_cb(np.full(480, 2000, np.int16).tobytes())
time.sleep(.3); mon = all_out(fb.handles["Speakers"])
check("playback of the voice off: the microphone never reaches the speakers", not ((mon[:, 0] == 2000) | (mon[:, 0] == 3000)).any())
m.stop()
print("FAILS:", fails); sys.exit(1 if fails else 0)
