import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import numpy as np
import tkinter as tk
from pathlib import Path
from toolbox_app import soundboard_engine as se, audio_engine as ae, launcher, killswitch as ks
from toolbox_app.registry import TOOLS
from toolbox_app.tools import soundboard as sbt
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
# ---- the engine: the report names a microphone volume of 0%
class H:
    def write(self, b): pass
    def close(self): pass
class B:
    def open_playback(self, d, f): return H()
    def open_capture(self, d, cb, f): self.cb = cb; return H()
cable = ae.Device(1, "CABLE Input (VB-Audio Virtual Cable)", 2, 48000)
mic = ae.Device(3, "Microphone", 1, 44100)
def run(vol):
    b = B(); m = se.Mixer(b, cable, mic=mic, mic_volume=vol); m.start()
    tone = (np.sin(2 * np.pi * 300 * np.arange(441) / 44100) * 9000).astype(np.int16).tobytes(); t0 = time.time()
    while time.time() - t0 < 2.2: b.cb(tone); time.sleep(.01)
    rep = m.report(); m.stop(); return rep
rep = run(0.0)
prob, lines = se.voice_path_report(rep, True, True)
check("microphone volume at 0%: the check says so and names the slider", "Microphone volume" in prob and "0%" in prob and "Soundboard tab" in prob, prob)
check("... and the volume is listed among what was seen", any("Microphone volume (Soundboard tab): 0%" in l for l in lines), lines)
rep = run(1.0)
prob, lines = se.voice_path_report(rep, True, True)
check("at 100% nothing is wrong", prob == "" and any("(Soundboard tab): 100%" in l for l in lines), (prob, lines))
old = {k: v for k, v in rep.items() if k != "mic_volume"}
check("a report without the volume (old shape) still works", se.voice_path_report(old, True, True)[0] == "")
# ---- the tool
class Handle:
    def __init__(self): self.written = []
    def write(self, b): self.written.append(b)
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
app = launcher.Launcher(root)
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
pump(.5)
app.open_entry([x for x in TOOLS if x.get("id", x["name"]) == "Soundboard"][0]); pump(.9); t = app.tool; vp = t.voice_page
t.notebook.select(t.tab_voice); pump(.3)
t.mic_var.set("Microphone"); t.audio_changed(); pump(3, lambda: t.mixer is not None and t.mixer.mic is not None)
t.mic_vol.set(0); t._mic_vol_moved(0); pump(.2)
check("the slider is at 0% and the mixer follows it", t.mic_vol.get() == 0 and t.mixer is not None and t.mixer.mic_volume == 0, (t.mic_vol.get(), getattr(t.mixer, "mic_volume", "no mixer")))
vp.on_var.set(False); vp._toggled(); pump(.2)
check("with the voice changer off, a 0% microphone is left alone (sounds only)", t.mic_vol.get() == 0)
vp.on_var.set(True); vp._toggled(); pump(.3)
check("switching the voice changer on lifts the microphone to 100%", t.mic_vol.get() == 100, t.mic_vol.get())
check("... the running mixer got it", t.mixer is not None and abs(t.mixer.mic_volume - 1.0) < 0.001, getattr(t.mixer, "mic_volume", None))
check("... and the page says what happened", "0%" in vp.live.cget("text") and "100%" in vp.live.cget("text"), vp.live.cget("text"))
# a saved 0% with the voice changer already on (the state a person can be stuck in): opening the sound raises it
t.mic_vol.set(0); t._mic_vol_moved(0); pump(.2)
t.audio_changed(); pump(3, lambda: t.mic_vol.get() == 100 and t.mixer is not None and t.mixer.mic is not None and abs(t.mixer.mic_volume - 1) < .001)
check("voice changer on and 0% when the audio is (re)started: lifted again", t.mic_vol.get() == 100 and abs(t.mixer.mic_volume - 1.0) < 0.001, (t.mic_vol.get(), getattr(t.mixer, "mic_volume", None)))
# the check button text
txt = t.voice_path_text()
check("the button's text lists the volume", "Microphone volume (Soundboard tab): 100%" in txt, txt)
# a volume the person chose on purpose is not touched
t.mic_vol.set(60); t._mic_vol_moved(60); pump(.2); t.audio_changed(); pump(1.5)
check("60% stays 60%", t.mic_vol.get() == 60)
# Set up for Discord also makes sure the voice is audible
t.mic_vol.set(0); t._mic_vol_moved(0); pump(.2); t.setup_for_discord(); pump(.5)
check("Set up for Discord lifts a 0% microphone", t.mic_vol.get() == 100, t.mic_vol.get())
try: root.destroy()
except Exception: pass
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
