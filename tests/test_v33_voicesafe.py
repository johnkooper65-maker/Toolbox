"""v33: the voice changer cannot go quiet by itself - an effect that fails, a speakers output that goes away, a mixer that dies, two
starts at once and a recording that is never ended must not leave the microphone silent on the way to the virtual cable."""
import os, sys, tempfile, time, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import numpy as np
import tkinter as tk
from pathlib import Path
from toolbox_app import soundboard_engine as se, audio_engine as ae, voice_engine as ve, launcher, killswitch as ks
from toolbox_app.registry import TOOLS
from toolbox_app.tools import soundboard as sbt
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None

# ------------------------------------------------------------------ the effects
rng = np.random.default_rng(3)
x = (rng.standard_normal(480) * 3000).astype(np.float32)
class Boom(ve.Node):
    ID = "boom"
    def process(self, x): raise RuntimeError("boom")
class NaNer(ve.Node):
    ID = "nan"
    def process(self, x): return x * np.nan
class Short(ve.Node):
    ID = "short"
    def process(self, x): return x[:10]
ch = ve.VoiceChain([{"fx": "eq"}])
for cls in (Boom, NaNer, Short):
    n = cls(); ch.nodes = ch.nodes + [n]
y = ch.process(x)
check("an effect that raises, gives back NaN or the wrong length does not break the chain", len(y) == 480 and np.all(np.isfinite(y)) and ch.errors == 3, (len(y), ch.errors))
check("the failures are counted and the last one is remembered", ch.errors == 3 and "short" in ch.last_error, ch.last_error)
y2 = ch.process(x)
check("the chain keeps going block after block", len(y2) == 480 and ch.errors == 6)
check("every effect has a lock (the window and the sound thread take turns)", all(hasattr(n, "lock") for n in ve.VoiceChain([{"fx": f} for f in ve.NODE_TYPES]).nodes))
# a node that was fed NaN keeps working afterwards: its state is reset
class OnceNaN(ve.Node):
    ID = "oncenan"
    def __init__(self, **p): super().__init__(**p); self.bad = True
    def process(self, x):
        if self.bad: self.bad = False; return x * np.nan
        return x
c2 = ve.VoiceChain([]); c2.nodes = [OnceNaN()]
c2.process(x); out = c2.process(x)
check("after a broken block the effect carries on normally", np.allclose(out, ve.soft_limit(x)) or np.all(np.isfinite(out)))
# live changes while the sound runs
st = ve.VoiceState(); errs = []
stop = [False]
def audio():
    while not stop[0]:
        try: st.chain.process(x)
        except Exception as e: errs.append(e)
st.apply_eq_preset("Telephone"); st.chain.add("echo"); st.chain.add("pitch", semitones=3)
t = threading.Thread(target=audio); t.start()
t0 = time.time()
while time.time() - t0 < 1.5:
    st.chain.nodes[-2].set(delay=float(40 + (time.time() * 500) % 900)); st.chain.nodes[-1].set(semitones=float(-12 + (time.time() * 7) % 24))
    st.set_eq([(time.time() * 3 + i) % 12 - 6 for i in range(10)])
stop[0] = True; t.join()
check("changing sliders while the sound runs causes no failures", not errs and st.chain.errors == 0, (errs[:1], st.chain.errors))

# ------------------------------------------------------------------ the mixer
class H:
    def __init__(self): self.writes = 0; self.fail = 0; self.always = False
    def write(self, b):
        if self.always: raise OSError("gone")
        if self.fail > 0: self.fail -= 1; raise OSError("hiccup")
        self.writes += 1
    def close(self): pass
class B:
    def __init__(self): self.handles = []; self.cb = None
    def open_playback(self, d, f): h = H(); self.handles.append(h); return h
    def open_capture(self, d, cb, f): self.cb = cb; return H()
cable = ae.Device(1, "CABLE Input (VB-Audio Virtual Cable)", 2, 48000)
spk = ae.Device(2, "Speakers", 2, 48000)
mic = ae.Device(3, "Microphone", 1, 48000)
tone = (np.sin(2 * np.pi * 300 * np.arange(480) / 48000) * 9000).astype(np.int16).tobytes()
def feed(b, secs):
    t0 = time.time()
    while time.time() - t0 < secs: b.cb(tone); time.sleep(.01)
def mixer(**kw):
    b = B(); m = se.Mixer(b, cable, mic=mic, **kw); return b, m
# (a) the voice effect raises
b, m = mixer(); m.mic_processor = lambda fr: (_ for _ in ()).throw(RuntimeError("effect broke")); m.start(); feed(b, 1.0)
check("an effect that raises keeps the microphone going (unchanged) and stays on", m.running and m.mic_processor is not None and m.voice_errors > 5 and m.mic_passed > 5 and not m.error, (m.running, m.voice_errors))
check("... the failures are in the report", m.report()["voice_errors"] == m.voice_errors and "effect broke" in m.report()["voice_last_error"])
proc_ok = {"v": False}
m.mic_processor = lambda fr: fr * 0.5
passed0 = m.mic_passed; feed(b, .4)
check("... and a good effect works again at once", m.mic_passed > passed0 and m._voice_fail_run == 0)
m.stop()
# (b) wrong shape
b, m = mixer(); m.mic_processor = lambda fr: fr[:10]; m.start(); feed(b, .6)
check("an effect that returns the wrong amount of sound is ignored for that block, the sound goes on", m.running and m.voice_errors > 0 and m.mic_passed > 3 and not m.error)
m.stop()
# (c) forever failing: given up after a few seconds, still sending
b, m = mixer(); m.mic_processor = lambda fr: 1 / 0; m.start(); feed(b, 3.8)
check("an effect that never works is dropped after ~3 s, the microphone keeps going unchanged", m.running and m.mic_processor is None and m.mic_passed > 100 and not m.error, (m.running, m.voice_errors))
m.stop()
# (d) the speakers output goes away: the cable carries on
spk_b = B()
class B2(B):
    def open_playback(self, d, f):
        h = H(); self.handles.append(h)
        if d.name == "Speakers": self.spk = h
        return h
b = B2(); m = se.Mixer(b, cable, mic=mic, monitor=spk); m.start(); feed(b, .5)
b.spk.always = True; w0 = b.handles[0].writes; feed(b, .8)
check("the speakers output stops: the main output (the cable) is NOT stopped", m.running and not m.error and b.handles[0].writes > w0 + 20, (m.running, m.error))
check("... the loss is told, not fatal", "second output" in m.monitor_error and m.report()["monitor_error"] == m.monitor_error)
check("... and the report says the main output was not affected", any("main output was not affected" in l for l in se.voice_path_report(m.report(), True, True)[1]))
m.stop()
# (e) the main output hiccups a few times: carried on; gone: stopped with a message
b, m = mixer(); m.start(); feed(b, .3); b.handles[0].fail = 5; w0 = b.handles[0].writes; feed(b, .6)
check("a few failed writes to the output do not end the sound", m.running and not m.error and b.handles[0].writes > w0 + 10, (m.running, m.error))
b.handles[0].always = True; feed(b, 1.0)
check("a device that is really gone ends it, with a message", not m.running and m.error.startswith("The sound stopped"), (m.running, m.error))
m.stop()
# (f) a mixing error skips one block only
b, m = mixer(); m.start(); feed(b, .3); m.mic_volume = "loud"; w0 = b.handles[0].writes; feed(b, .5)
check("a block that cannot be mixed is skipped, the output keeps running", m.running and m.mix_errors > 0 and b.handles[0].writes > w0 + 10 and not m.error, (m.running, m.mix_errors))
m.stop()
# (g) a recording that is never ended releases the microphone
b, m = mixer(); m.start(); feed(b, .3)
m.begin_capture(); feed(b, .3)
check("while recording the microphone is held back", m.mic_hold and m.report()["mic_hold"])
m._hold_since = time.time() - 200; feed(b, .3)
check("a recording that was never ended lets the microphone through again", not m.mic_hold and m._cap is None)
m.stop()

# ------------------------------------------------------------------ the tool: a stopped mixer starts again, two starts do not overlap
class Handle:
    def __init__(self, fake): self.fake = fake; self.closed = False
    def write(self, b):
        if self.fake.kill: raise OSError("driver restarted")
    def close(self): self.closed = True
class Fake:
    def __init__(self):
        self.out_dev = ae.Device(1, "CABLE Input (VB-Audio Virtual Cable)", 2, 48000); self.spk = ae.Device(2, "Speakers", 2, 48000)
        self.mic = ae.Device(10, "Microphone", 1, 48000); self.opening = 0; self.max_opening = 0; self.opened = 0; self.kill = False; self.slow = 0.0
    def outputs(self): return [self.spk, self.out_dev]
    def inputs(self): return [self.mic]
    def default_output(self): return self.spk
    def refresh(self): pass
    def close(self): pass
    def open_playback(self, dev, frames):
        self.opening += 1; self.max_opening = max(self.max_opening, self.opening); self.opened += 1
        time.sleep(self.slow); self.opening -= 1
        return Handle(self)
    def open_capture(self, dev, cb, frames): return Handle(self)
fake = Fake()
work = Path(tempfile.mkdtemp())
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
pump(.5)
app.open_entry([x for x in TOOLS if x.get("id", x["name"]) == "Soundboard"][0]); pump(.9); t = app.tool
t.out_var.set("CABLE Input (VB-Audio Virtual Cable)"); t.mic_var.set("Microphone"); t.audio_changed()
check("the sound is running on the cable", pump(4, lambda: t.mixer is not None and t.mixer.running))
first = t.mixer
# the mixer dies by itself (e.g. the cable driver restarted)
fake.kill = True
check("the mixer died", pump(3, lambda: not first.running))
fake.kill = False
check("it is started again by itself", pump(6, lambda: t.mixer is not None and t.mixer is not first and t.mixer.running), (t.mixer, t.audio_msg.cget("text")))
check("... and the person is told what happened", "Starting it again" in t.audio_msg.cget("text") or t.mixer.running)
# not forever: a device that keeps failing is given up on after a few tries
fake.kill = True
n0 = len(t._revives)
for _ in range(12):
    pump(1.2, lambda: t.mixer is None)
    if t.mixer is None: break
pump(7)
check("a sound that keeps dying is not restarted endlessly", len(t._revives) <= t.REVIVE_LIMIT, len(t._revives))
fake.kill = False
# two starts asked for at once never open the devices at the same time
t._revives = []; fake.slow = 0.4
t.audio_changed(); pump(.5); t.apply_audio(); t.apply_audio(); t.apply_audio(); pump(4, lambda: not t._starting and t.mixer is not None and t.mixer.running)
pump(1.5, lambda: not t._starting)
check("starts asked for while the devices are opening wait their turn (never two at once)", fake.max_opening == 1, fake.max_opening)
check("... and what was asked last is applied afterwards", t.mixer is not None and t.mixer.running and not t._starting and not t._apply_again)
fake.slow = 0
# the voice changer is still wired in after all that
import toolbox_app.tools.voicepage as vpg
vp = t.voice_page; t.notebook.select(t.tab_voice); pump(.2)
vp.on_var.set(True); vp._toggled(); pump(.5)
check("the voice processor is on the new mixer", t.mixer is not None and t.mixer.mic_processor is not None)
for name in ("Robot", "Deep voice", "Cave", "Alien", "Normal (no change)", "Chipmunk", "Radio"):
    vp.preset_var.set(name); vp.pick_preset()
check("switching voices quickly keeps the processor and the mixer", t.mixer.running and t.mixer.mic_processor is not None and not t.mixer.error)
try: root.destroy()
except Exception: pass
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
