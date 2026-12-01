import os, sys, tempfile, time, types, math, queue, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import numpy as np
from toolbox_app import audio_engine as ae
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

# ---------------- channels
st = np.array([[1, 2], [3, 4]], dtype=np.float32)
check("mono -> stereo copies", ae.remap_channels(np.array([[5], [6]], np.float32), 2).tolist() == [[5, 5], [6, 6]])
check("stereo -> mono averages", ae.remap_channels(st, 1).tolist() == [[1.5], [3.5]])
o = ae.remap_channels(st, 6)
check("stereo -> 5.1 uses the front two", o.shape == (2, 6) and o[:, :2].tolist() == st.tolist() and not o[:, 2:].any())
check("5.1 -> stereo drops the rest", ae.remap_channels(np.arange(12, dtype=np.float32).reshape(2, 6), 2).tolist() == [[0, 1], [6, 7]])
# ---------------- resampling stays a clean sine across chunk joins
def sine(n, rate, f=1000, start=0):
    t = (np.arange(n) + start) / rate
    return (np.sin(2 * np.pi * f * t) * 0.8).astype(np.float32)
for in_rate, out_rate in ((44100, 48000), (48000, 44100), (48000, 96000), (96000, 48000)):
    r = ae.Resampler(in_rate, out_rate)
    total = in_rate // 2; sig = sine(total, in_rate)[:, None]
    rng = np.random.default_rng(1); outs = []; i = 0
    while i < total:
        n = int(rng.integers(1, 1500)); outs.append(r.process(sig[i:i + n])); i += n
    y = np.vstack(outs)[:, 0]
    ref = sine(len(y), out_rate)
    err = np.max(np.abs(y[5:-5] - ref[5:-5]))
    check(f"resample {in_rate}->{out_rate}: right length and clean (err {err:.4f})", abs(len(y) - total * out_rate / in_rate) <= 2 and err < 0.03, (len(y), err))
# ---------------- converter
c = ae.Converter(2, 48000, 2, 48000, 1.0)
pcm = np.array([[1000, -1000], [32767, -32768]], np.int16).tobytes()
check("same format passes through untouched", c.convert(pcm) == pcm)
c.gain = 0.5; out = np.frombuffer(c.convert(pcm), np.int16)
check("volume halves", out.tolist() == [500, -500, 16384, -16384], out.tolist())
c.gain = 1.5; out = np.frombuffer(c.convert(pcm), np.int16)
check("volume boost clips instead of wrapping", out.tolist()[2:] == [32767, -32768] and out[0] == 1500, out.tolist())
check("half a frame is ignored", c.convert(pcm[:5]) == c.convert(pcm[:4]) and ae.Converter(2, 48000, 2, 48000).convert(b"\x01") == b"")
check("peak", abs(c.peak_of(pcm) - 1.0) < 1e-6 and c.peak_of(b"") == 0)

# ---------------- router with a fake backend
class Handle:
    def __init__(self): self.closed = False; self.written = []; self.fail = None
    def write(self, b):
        if self.fail: raise OSError(self.fail)
        self.written.append(b)
    def close(self): self.closed = True
class Fake:
    def __init__(self):
        self.spk = ae.Device(1, "Speakers", 2, 48000); self.hp = ae.Device(2, "Headphones", 2, 48000)
        self.loops = {"Speakers": ae.Device(11, "Speakers [Loopback]", 2, 48000, True)}
        self.cb = None; self.out = Handle(); self.cap = Handle(); self.fail_open = None
    def loopback_of(self, d): return self.loops.get(d.name)
    def open_capture(self, d, cb, frames):
        if self.fail_open == "cap": raise OSError("busy")
        self.cb = cb; return self.cap
    def open_playback(self, d, frames):
        if self.fail_open == "play": raise OSError("in use")
        return self.out
fb = Fake()
try: ae.Router(fb, fb.spk, fb.spk).start(); check("same device refused", False)
except ae.AudioError as e: check("same device refused", "different" in str(e))
fb2 = Fake(); fb2.loops = {}
try: ae.Router(fb2, fb2.spk, fb2.hp).start(); check("no loopback explained", False)
except ae.AudioError as e: check("no loopback explained", "loopback" in str(e))
for which in ("play", "cap"):
    f3 = Fake(); f3.fail_open = which
    try: ae.Router(f3, f3.spk, f3.hp).start(); check(f"open {which} failure explained", False)
    except ae.AudioError as e: check(f"open {which} failure explained", "Couldn't" in str(e) and (which != "cap" or f3.out.closed), str(e))
r = ae.Router(fb, fb.spk, fb.hp, volume=1.0, buffer_ms=140); r.start()
chunk = np.array([[100, -100]] * 480, np.int16).tobytes()
fb.cb(chunk); fb.cb(chunk); time.sleep(.3)
check("sound is copied to the second output", b"".join(fb.out.written) == chunk * 2 and r.running)
check("level meter reacts", r.peak > 0.001, r.peak)
r.set_volume(0.5); fb.cb(chunk); time.sleep(.2)
check("volume changes live", np.frombuffer(fb.out.written[-1], np.int16)[0] == 50)
time.sleep(1.2); check("meter falls back when quiet", r.peak < 0.001, r.peak)
r.stop()
check("stop closes both streams and ends", fb.out.closed and fb.cap.closed and not r.running)
fb.cb(chunk); time.sleep(.1)
check("nothing is written after stop", len(fb.out.written) == 3)
# falling behind drops the oldest sound instead of building up delay
fb = Fake(); gate = threading.Event(); orig = fb.out.write
def slow(b): gate.wait(); orig(b)
fb.out.write = slow
r = ae.Router(fb, fb.spk, fb.hp, buffer_ms=50); r.start()
for i in range(60): fb.cb(np.full((480, 2), i, np.int16).tobytes())
check("overflow drops old chunks", r.dropped > 40 and r._q.qsize() <= r._max_chunks, (r.dropped, r._q.qsize()))
gate.set(); time.sleep(.3)
last = np.frombuffer(fb.out.written[-1], np.int16)[0]
check("the newest sound is what survived", last == 59, last)
r.stop()
# unplugged device
fb = Fake(); r = ae.Router(fb, fb.spk, fb.hp); r.start(); fb.out.fail = "device removed"; fb.cb(chunk); time.sleep(.4)
check("a failing output stops the copy with a message", not r.running and "device removed" in r.error and fb.cap.closed, (r.running, r.error))
# different formats end to end
fb = Fake(); fb.loops["Speakers"] = ae.Device(11, "Speakers [Loopback]", 2, 44100, True); fb.hp = ae.Device(2, "Headphones", 1, 48000)
r = ae.Router(fb, fb.spk, fb.hp); r.start()
fb.cb(np.array([[1000, 3000]] * 441, np.int16).tobytes()); time.sleep(.3)
out = np.frombuffer(b"".join(fb.out.written), np.int16)
check("stereo 44.1k -> mono 48k", abs(len(out) - 480) <= 2 and abs(int(out.mean()) - 2000) < 5, (len(out), out.mean()))
r.stop()

# ---------------- the Windows backend against a stand-in for PyAudioWPatch
class FakePA:
    paWASAPI = 13; paInt16 = 8; paContinue = 0
    class PyAudio:
        terminated = 0
        def __init__(self):
            self.infos = [
                {"index": 0, "name": "MME Speakers", "hostApi": 0, "maxInputChannels": 0, "maxOutputChannels": 2, "defaultSampleRate": 44100.0},
                {"index": 5, "name": "Speakers (Realtek)", "hostApi": 3, "maxInputChannels": 0, "maxOutputChannels": 2, "defaultSampleRate": 48000.0},
                {"index": 6, "name": "Headphones (USB)", "hostApi": 3, "maxInputChannels": 0, "maxOutputChannels": 2, "defaultSampleRate": 44100.0},
                {"index": 7, "name": "Microphone (USB)", "hostApi": 3, "maxInputChannels": 1, "maxOutputChannels": 0, "defaultSampleRate": 44100.0},
                {"index": 8, "name": "Speakers (Realtek) [Loopback]", "hostApi": 3, "maxInputChannels": 2, "maxOutputChannels": 0, "defaultSampleRate": 48000.0, "isLoopbackDevice": True},
                {"index": 9, "name": "Headphones (USB) [Loopback]", "hostApi": 3, "maxInputChannels": 2, "maxOutputChannels": 0, "defaultSampleRate": 44100.0, "isLoopbackDevice": True},
            ]
            self.opened = []
        def get_host_api_info_by_type(self, t): return {"index": 3, "defaultOutputDevice": 6}
        def get_device_count(self): return len(self.infos)
        def get_device_info_by_index(self, i): return self.infos[i]
        def open(self, **kw):
            self.opened.append(kw)
            class S:
                def stop_stream(s): pass
                def close(s): pass
                def write(s, d): pass
            return S()
        def terminate(self): FakePA.PyAudio.terminated += 1
b = ae.PawBackend(module=FakePA)
names = [d.name for d in b.outputs()]
check("only WASAPI playback devices are listed (no mic, no loopback, no MME)", names == ["Speakers (Realtek)", "Headphones (USB)"], names)
check("default output follows Windows", b.default_output().name == "Headphones (USB)")
sp = b.outputs()[0]
lp = b.loopback_of(sp)
check("loopback twin is found by name", lp.name == "Speakers (Realtek) [Loopback]" and lp.loopback and lp.channels == 2 and lp.rate == 48000, lp)
fb_dev = ae.Device(99, "Nothing", 2, 48000); check("unknown device has no loopback", b.loopback_of(fb_dev) is None)
got = []
h = b.open_capture(lp, lambda d: got.append(d), 480); kw = b.p.opened[-1]
check("capture opens the loopback input in 16 bit", kw["input"] and kw["input_device_index"] == 8 and kw["format"] == FakePA.paInt16 and kw["rate"] == 48000 and kw["channels"] == 2, kw)
res = kw["stream_callback"](b"abc", 1, {}, 0)
check("capture callback hands sound on and keeps going", got == [b"abc"] and res == (None, FakePA.paContinue))
b.open_playback(b.outputs()[1], 480); kw = b.p.opened[-1]
check("playback opens the chosen output", kw["output"] and kw["output_device_index"] == 6 and kw["rate"] == 44100, kw)
before = FakePA.PyAudio.terminated; b.refresh(); check("refresh restarts the sound system", FakePA.PyAudio.terminated == before + 1 and len(b.outputs()) == 2)
b.close(); check("close", b.p is None)
if sys.platform != "win32": check("not Windows -> clear message", "only works on Windows" in ae.library_problem())
print("FAILS:", fails); sys.exit(1 if fails else 0)
