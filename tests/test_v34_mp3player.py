import os, sys, tempfile, time, subprocess
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import numpy as np
from toolbox_app import mp3_engine as me, mp3_extras as ex
from toolbox_app.audio_engine import Device
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (f" {extra}" if extra and not c else ""))
    if not c: fails.append(n)
d = Path(tempfile.mkdtemp())
def mp3(name, freq, sec):
    p = d / name
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={sec}", "-c:a", "libmp3lame", str(p)], check=True)
    return p
A, B = mp3("a.mp3", 440, 2), mp3("b.mp3", 1760, 2)
class Handle:
    def __init__(self): self.written = []; self.closed = False
    def write(self, b): self.written.append(b); time.sleep(0.003)
    def close(self): self.closed = True
class FB:
    def __init__(self): self.handles = []
    def default_output(self): return Device(1, "Fake", 2, 48000)
    def open_playback(self, dev, frames): h = Handle(); self.handles.append(h); return h
def samples(h): return np.frombuffer(b"".join(h.written), dtype=np.int16).reshape(-1, 2)
def band(sig, f, lo=0.02):
    spec = np.abs(np.fft.rfft(sig[:, 0].astype(float)))
    freqs = np.fft.rfftfreq(len(sig), 1 / 48000)
    return spec[(freqs > f * 0.97) & (freqs < f * 1.03)].max() / max(1.0, spec.max())
def wait(cond, t=15):
    end = time.time() + t
    while time.time() < end and not cond(): time.sleep(0.02)
    return cond()
# -------- no crossfade: unchanged behaviour
fb = FB(); p = me.Player(backend=fb); fin, cf = [], []
p.on_finished = lambda: fin.append(1); p.on_crossfaded = cf.append
p.load(str(A)); p.prepare_next(str(B))
check("prepare_next does nothing while the crossfade is off", not p.next_ready() and p._next_path is None)
p.play(); check("track ends on its own", wait(lambda: fin) and not cf)
n0 = len(samples(fb.handles[0]))
# -------- crossfade 1 s
fb = FB(); p = me.Player(backend=fb); fin, cf = [], []
p.on_finished = lambda: fin.append(1); p.on_crossfaded = cf.append
p.set_crossfade(1.0); check("crossfade is stored and limited", p.crossfade == 1.0 and (p.set_crossfade(99), p.crossfade)[1] == 12.0 and (p.set_crossfade("x"), p.crossfade)[1] == 0.0); p.set_crossfade(1.0)
p.load(str(A)); check("prepare_next starts", p.prepare_next(str(B)) is True and p.prepare_next(str(B)) is False)
check("the next song is decoded in the background", wait(p.next_ready, 10))
p.play(); check("the music fades over: one callback, with the new song", wait(lambda: cf, 15) and cf == [str(B)], cf)
check("the player now is the new song", p.loaded_path == str(B) and abs(p.duration - 2.0) < 0.3 and fin == [])
check("then the new song ends by itself", wait(lambda: fin, 15) and fin == [1])
sig = samples(fb.handles[0])
check("one output stream the whole time, shorter than the two songs together by about the overlap", len(fb.handles) == 1 and 2 * n0 - 52000 < len(sig) < 2 * n0 - 44000, (len(sig), n0))
start = int(1.0 * 48000); mix = sig[start + 4000:start + 44000]
check("before the fade only the first note, after it only the second, in the fade both", band(sig[2000:30000], 440) > 0.8 and band(sig[2000:30000], 1760) < 0.05 and band(sig[-40000:-4000], 1760) > 0.8 and band(sig[-40000:-4000], 440) < 0.05 and band(mix, 440) > 0.1 and band(mix, 1760) > 0.1, (band(mix, 440), band(mix, 1760)))
ramp = [np.abs(sig[i:i + 4800, 0].astype(int)).max() for i in range(start - 4800, start + 52000, 4800)]
check("no jump in loudness around the fade", max(abs(a - b) for a, b in zip(ramp, ramp[1:])) < 9000, ramp)
# a manual load drops the prepared song
p2 = me.Player(backend=FB()); p2.set_crossfade(2); p2.load(str(A)); p2.prepare_next(str(B)); wait(p2.next_ready)
p2.load(str(A)); check("loading another song clears the prepared one", not p2.next_ready() and p2._next_path is None)
# a song that cannot be decoded: the songs just follow each other
fb = FB(); p3 = me.Player(backend=fb); fin3, cf3 = [], []; p3.on_finished = lambda: fin3.append(1); p3.on_crossfaded = cf3.append
p3.set_crossfade(1); p3.load(str(A)); p3.prepare_next(str(d / "missing.mp3")); time.sleep(1.0); p3.play()
check("a missing next song: the first one ends normally", wait(lambda: fin3, 15) and not cf3 and not p3.next_ready())
# -------- fade and eq
fb = FB(); p4 = me.Player(backend=fb); p4.on_finished = lambda: None; p4.load(str(A)); p4.fade = 0.5; p4.play(); wait(lambda: not p4.playing)
base = np.abs(samples(fb.handles[0])[5000:90000, 0].astype(int)).max()
fb = FB(); p5 = me.Player(backend=fb); p5.load(str(A)); p5.play(); wait(lambda: not p5.playing)
full = np.abs(samples(fb.handles[0])[5000:90000, 0].astype(int)).max()
check("the fade multiplies the volume", 0.4 < base / full < 0.6, (base, full))
fb = FB(); p6 = me.Player(backend=fb); p6.eq.set_gains([-12] * 10); p6.load(str(A)); p6.play(); wait(lambda: not p6.playing)
cut = np.abs(samples(fb.handles[0])[5000:90000, 0].astype(int)).max()
check("the equalizer is in the signal path", cut < full * 0.4, (cut, full))
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
