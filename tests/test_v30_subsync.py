import sys, time, types, os, tempfile
_h = tempfile.mkdtemp(); os.environ["HOME"] = _h; os.environ["USERPROFILE"] = _h   # its own data folder: a leftover sound-guard note on this machine must not mute the test
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import viewer as V
V._LEFTOVER = None
class Out:
    def __init__(s, lat): s.lat = lat; s.n = 0
    def write(s, d): s.n += len(d)
    def close(s): pass
    def latency(s): return s.lat
class Dev: channels = 2; rate = 48000; index = 0
class BE:
    def __init__(s, lat): s.lat = lat
    def default_output(s): return Dev()
    def open_playback(s, dev, frames): return Out(s.lat)
import shutil
ff = shutil.which("ffmpeg")
if not ff: print("no ffmpeg; skipping"); sys.exit(0)
import subprocess, tempfile, os
d = tempfile.mkdtemp(); wav = os.path.join(d, "a.wav")
subprocess.run([ff, "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=3", wav], check=True)
res = {}
for lat in (0.0, 0.25):
    a = V.AudioStream(ff, wav, backend=BE(lat))
    t0 = time.time()
    while a.running is False and time.time() - t0 < 3: time.sleep(0.01)
    time.sleep(0.5)
    res[lat] = (a.latency, a.position(), a.written / a.RATE)
    a.close()
print(res)
assert res[0.0][0] == V.AudioStream.LATENCY
assert abs(res[0.25][0] - 0.25) < 1e-9
assert abs(res[0.25][1] - (res[0.25][2] - 0.25)) < 0.5   # positions lag the written audio by the card's latency
# Position never goes below the start
a = V.AudioStream(ff, wav, start=1.0, backend=BE(0.4)); time.sleep(0.05)
assert a.position() >= 1.0
a.close()
print("ok")
