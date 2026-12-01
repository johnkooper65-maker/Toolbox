import os, sys, time, threading, tempfile
sys.path.insert(0, "/home/claude/stage/toolbox")
tmp = tempfile.mkdtemp(); os.environ["HOME"] = tmp
from toolbox_app import viewer, core
from pathlib import Path
core.DATA_DIR = Path(tmp) / "d"
viewer.sound_guard_clear(); viewer._LEFTOVER=None

class Out:
    def __init__(s): s.n = 0
    def write(s, d): s.n += len(d)
    def latency(s): return 0.01
    def close(s): pass
class Dev: channels = 2; rate = 48000
class Good:
    def default_output(s): return Dev()
    def open_playback(s, d, f): return Out()
class Boom:
    def default_output(s): return Dev()
    def open_playback(s, d, f): raise RuntimeError("no device")

import shutil
ff = shutil.which("ffmpeg")
mp4 = "/mnt/user-data/uploads/I_got_into_Weight_Lifting.mp4"
# 1. good open: the guard is set while opening and cleared after sound flows
a = viewer.AudioStream(ff, mp4, backend=Good())
for _ in range(100):
    if a.written > 48000: break
    time.sleep(0.05)
time.sleep(0.2)
assert a.written > 24000 and not viewer.sound_guard_tripped(), (a.written, a.error)
a.close(); a.thread.join(5)
# 2. a python error is not a crash
a = viewer.AudioStream(ff, mp4, backend=Boom()); a.thread.join(5)
assert "No sound" in a.error and not viewer.sound_guard_tripped() and not a.blocked
# 3. a leftover guard (the program died in the driver): sound is skipped, not tried
viewer.sound_guard_set(); viewer._LEFTOVER=None
a = viewer.AudioStream(ff, mp4, backend=Good()); a.thread.join(5)
assert a.blocked and "M twice" in a.error and a.written == 0 and viewer.sound_guard_tripped()
a.close()
viewer.sound_guard_reset()
# 4. the real bug: streams started at the same moment must never touch the sound system at the same time
import threading
busy = {"n": 0, "max": 0, "opened": 0, "closed": 0}
lk = threading.Lock()
class SlowOut(Out):
    def close(s):
        with lk: busy["n"] += 1; busy["max"] = max(busy["max"], busy["n"])
        time.sleep(0.05)
        with lk: busy["n"] -= 1; busy["closed"] += 1
class SlowBackend:
    made = 0
    def __init__(s):
        with lk: busy["n"] += 1; busy["max"] = max(busy["max"], busy["n"])
        time.sleep(0.05)
        with lk: busy["n"] -= 1
        SlowBackend.made += 1
    def default_output(s): return Dev()
    def open_playback(s, d, f):
        with lk: busy["n"] += 1; busy["max"] = max(busy["max"], busy["n"])
        time.sleep(0.1)
        with lk: busy["n"] -= 1; busy["opened"] += 1
        return SlowOut()
    def close(s):
        with lk: busy["n"] += 1; busy["max"] = max(busy["max"], busy["n"])
        time.sleep(0.02)
        with lk: busy["n"] -= 1; busy["closed"] += 100
import toolbox_app.audio_engine as ae
ae.PawBackend = SlowBackend
streams = []
for i in range(5):
    streams.append(viewer.AudioStream(ff, mp4))
    if i < 4: streams[-1].close()                       # each is replaced at once, like a seek or a resize
time.sleep(1.5)
for st in streams: st.close()
for st in streams: st.thread.join(5)
assert busy["max"] == 1, busy
assert busy["closed"] >= 100, busy                      # the sound system a stream started was stopped again
assert not viewer.sound_guard_tripped()
print("sound guard ok", busy)
