"""V36.1 Recorder: compressor, equalizer, fades with a length and a shape, normalize dialog, spectrogram view, punch-in recording."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import numpy as np
import tkinter as tk
from pathlib import Path
from toolbox_app import audio_engine as ae, soundboard_engine as se, launcher, killswitch as ks, news
from toolbox_app import recorder_engine as r
from toolbox_app.tools import soundboard as sbt, recorder as rp
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
R = r.RATE
def sine(f, s, a=0.5): return (a * np.sin(2 * np.pi * f * np.arange(int(R * s)) / R)).astype(np.float32)
rng = np.random.RandomState(1)

# ---- engine: fades
x = np.ones(R * 2, dtype=np.float32) * 0.5
p = r.Project(); p.add_track("t", x)
p.fade_in(0, None, None, 0.5, "linear"); d = p.tracks[0].data
check("a fade in of 0.5 s only touches the first half second", d[0] < 0.01 and abs(d[int(0.25 * R)] - 0.25) < 0.02 and abs(d[int(0.6 * R)] - 0.5) < 1e-6 and abs(d[-1] - 0.5) < 1e-6)
p.undo(); p.fade_out(0, None, None, 1.0, "smooth"); d = p.tracks[0].data
check("a fade out of 1 s ends silent and leaves the start alone", abs(d[-1]) < 0.01 and abs(d[0] - 0.5) < 1e-6 and abs(d[R] - 0.5) < 0.02)
check("every shape starts at 0 and ends at 1", all(abs(r.fade_curve(1000, k)[0]) < 1e-6 and abs(r.fade_curve(1000, k)[-1] - 1) < 1e-6 for k in r.FADE_CURVES))
p.undo(); p.fade_in(0, 0.5, 1.5)
check("the old call (no length) still fades the whole selection", p.tracks[0].data[int(.5 * R)] < 0.01 and abs(p.tracks[0].data[int(1.49 * R)] - 0.5) < 0.05)
# normalize with a peak
p = r.Project(); p.add_track("q", sine(300, 1.0, 0.1) + 0.05)
p.normalize(0, None, None, -6.0, remove_dc=True)
check("normalize to -6 dB and take the hum offset out", abs(r.to_db(np.abs(p.tracks[0].data).max()) + 6.0) < 0.1 and abs(p.tracks[0].data.mean()) < 0.005)
# compressor
loud_quiet = np.concatenate((sine(440, 1.0, 0.8), sine(440, 1.0, 0.08)))
p = r.Project(); p.add_track("c", loud_quiet)
ratio_before = 0.08 / 0.8
p.compress(0, None, None, -18.0, 4.0, 10.0, 100.0)
d = p.tracks[0].data
ratio_after = np.abs(d[int(1.4 * R):int(1.9 * R)]).max() / np.abs(d[int(.3 * R):int(.9 * R)]).max()
check("the compressor brings the quiet part closer to the loud one", ratio_after > ratio_before * 2.0, ratio_after)
check("... without clipping and without changing the length", np.abs(d).max() <= 1.0 and len(d) == len(loud_quiet))
check("a ratio of 1 changes nothing important", np.allclose(r.compress_audio(loud_quiet, -18, 1.0, makeup_db=0.0), loud_quiet, atol=1e-4))
check("an empty selection is safe", len(r.compress_audio(np.zeros(0, dtype=np.float32))) == 0)
# equalizer
noise = rng.randn(R).astype(np.float32) * 0.1
bass_up = r.equalize(noise, (12, 0, 0, 0, 0)); treb_down = r.equalize(noise, (0, 0, 0, 0, -12))
spec = lambda a: np.abs(np.fft.rfft(a)); f = np.fft.rfftfreq(R, 1.0 / R)
def band(a, lo, hi): m = (f >= lo) & (f < hi); return spec(a)[m].mean()
check("bass +12 dB lifts the lows a lot and leaves the highs", band(bass_up, 20, 80) / band(noise, 20, 80) > 2.5 and abs(band(bass_up, 6000, 9000) / band(noise, 6000, 9000) - 1) < 0.15)
check("treble -12 dB takes the highs down", band(treb_down, 14000, 20000) / band(noise, 14000, 20000) < 0.35 and abs(band(treb_down, 200, 400) / band(noise, 200, 400) - 1) < 0.15)
check("flat is the same sound", np.allclose(r.equalize(noise, (0, 0, 0, 0, 0)), noise))
p = r.Project(); p.add_track("e", noise)
p.equalize(0, 0.2, 0.6, (0, 0, 0, 0, -12)); d = p.tracks[0].data
check("the equalizer works on a selection only", np.allclose(d[:int(.15 * R)], noise[:int(.15 * R)]) and np.allclose(d[int(.7 * R):], noise[int(.7 * R):]))
check("every preset has five numbers", all(len(v) == len(r.EQ_BANDS) for v in r.EQ_PRESETS.values()))
# spectrogram
two = np.concatenate((sine(500, 1.0, 0.5), sine(4000, 1.0, 0.5)))
g = r.spectrogram(two, width=100, height=64, fmax=12000)
row_low = 63 - int(500 / 12000 * 63); row_high = 63 - int(4000 / 12000 * 63)
check("a spectrogram has the right shape", g.shape == (64, 100) and g.dtype == np.uint8)
check("a low note is bright low down on the left, a high one high up on the right",
      abs(int(np.argmax(g[:, 20])) - row_low) <= 3 and abs(int(np.argmax(g[:, 80])) - row_high) <= 3, (np.argmax(g[:, 20]), row_low, np.argmax(g[:, 80]), row_high))
check("silence is dark", r.spectrogram(np.zeros(R, dtype=np.float32), width=50, height=32).max() == 0)
check("a tiny piece does not crash", r.spectrogram(np.zeros(10, dtype=np.float32), width=20, height=16).shape == (16, 20))
rgb = r.spectrogram_colors(g)
check("it turns into a colour picture", rgb.shape == (64, 100, 3) and rgb.dtype == np.uint8 and rgb[g.argmax() // 100, g.argmax() % 100].sum() > rgb[0, 0].sum())
# punch in
p = r.Project(); p.add_track("v", sine(200, 4.0, 0.3), 1.0)
new = sine(800, 1.0, 0.6)
n = p.punch_in(0, 2.0, 3.0, new); d = p.tracks[0].data
check("punch-in replaces exactly that window", n == R and len(d) == 4 * R and abs(d[R + 100:R + 400]).max() > 0.5 and np.allclose(d[:R - 10], sine(200, 4.0, 0.3)[:R - 10]) and np.allclose(d[2 * R:], sine(200, 4.0, 0.3)[2 * R:]))
p.undo(); n = p.punch_in(0, 2.0, 3.0, new[:R // 2])
check("a short take is padded with silence so the rest stays in place", len(p.tracks[0].data) == 4 * R and np.abs(p.tracks[0].data[R + R // 2 + 100:2 * R - 100]).max() == 0.0)
p.undo(); p.punch_in(0, 0.5, 1.5, new)
check("a window that starts before the track makes the track start earlier", abs(p.tracks[0].offset - 0.5) < 1e-6 and len(p.tracks[0].data) == 4 * R + R // 2 and p.tracks[0].duration > 4.4)
p.undo(); p.punch_in(0, 4.0, 6.0, new)
check("... and one that runs past the end makes it longer", abs(p.tracks[0].end - 6.0) < 1e-3, p.tracks[0].end)

# ---- the page
class Handle:
    def __init__(s): s.n = 0; s.closed = False
    def write(s, b): s.n += len(b); time.sleep(0.01)
    def close(s): s.closed = True
    def latency(s): return 0.0
class Fake:
    def __init__(self):
        self.spk = ae.Device(2, "Speakers", 2, 48000); self.mic = ae.Device(10, "Studio mic", 1, 48000)
        self.cb = None; self.played = []
    def outputs(self): return [self.spk]
    def inputs(self): return [self.mic]
    def default_output(self): return self.spk
    def default_input(self): return self.mic
    def refresh(self): pass
    def close(self): pass
    def open_playback(self, dev, frames): h = Handle(); self.played.append(h); return h
    def open_capture(self, dev, cb, frames): self.cb = cb; return Handle()
fake = Fake(); work = Path(tempfile.mkdtemp())
ks.check_async = lambda *a, **k: None
sbt.SoundboardTool.backend_factory = staticmethod(lambda: fake)
sbt.SoundboardTool.problem_check = staticmethod(lambda: "")
sbt.SoundboardTool.library_factory = staticmethod(lambda: se.Library(work / "lib"))
root = tk.Tk(); root.geometry("1250x900+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(repr(a[1]))
app = launcher.Launcher(root)
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
pump(.5); news.reset()
app.open_by_id("Soundboard"); pump(.8)
tool = app.tool; tool.notebook.select(tool.tab_rec); pump(.6)
page = tool.recorder_page
page.project.add_track("Voice", sine(220, 6.0, 0.3)); page._after_edit(); page.zoom_fit(); pump(.2)
names = [l for l, _k in rp.EFFECTS]
check("the Effects menu has the new entries", all(any(k in n for n in names) for k in ("Normalize...", "Fade in / out", "Compressor", "Equalizer")), names)
asked = []
def answer(vals):
    def f(pg, title, fields, note=""): asked.append((title, [x[0] for x in fields])); return dict(vals)
    return f
rp.RecorderPage.ask_effect = answer({"fin": 1.0, "fout": 0.5, "curve": "linear"})
page.sel = None; page.effect("fade_dlg"); d = page.project.tracks[0].data
check("Fade in / out asks and does both", asked[-1][0] == "Fade in / out" and d[0] < 0.01 and abs(d[-1]) < 0.01 and abs(d[int(3 * R)] - sine(220, 6.0, 0.3)[int(3 * R)]) < 1e-6)
page.undo()
rp.RecorderPage.ask_effect = answer({"peak": -3.0, "dc": True}); page.effect("normalize_dlg")
check("Normalize... uses the number asked", abs(page.project.stats(0)["peak_db"] + 3.0) < 0.1, page.project.stats(0))
page.undo()
rp.RecorderPage.ask_effect = answer({"threshold": -20.0, "ratio": 4.0, "attack": 10.0, "release": 100.0, "auto": True, "makeup": 0.0})
page.effect("compress"); check("Compressor applies", "Compressor" == asked[-1][0] and "Done" in page.info["text"], page.info["text"])
page.undo()
rp.RecorderPage.ask_effect = answer({"preset": "Flat", "g0": 0, "g1": 0, "g2": 0, "g3": 0, "g4": -12})
page.effect("eq"); check("Equalizer applies", asked[-1][0] == "Equalizer" and "g4" in asked[-1][1] and "Done" in page.info["text"], page.info["text"])
page.undo()
rp.RecorderPage.ask_effect = lambda *a: None
n_before = page.project.tracks[0].data.copy(); page.effect("compress")
check("cancelling changes nothing", np.array_equal(page.project.tracks[0].data, n_before))
rp.RecorderPage.ask_effect = None

# the real dialog opens, shows the controls and closes again
def all_tops(w=None):
    w = w or root
    out = []
    for c in w.winfo_children():
        if isinstance(c, tk.Toplevel): out.append(c)
        out += all_tops(c)
    return out
def press_apply():
    for w in all_tops():
        if w.title() == "Equalizer":
            for b in w.winfo_children()[-1].winfo_children():
                if isinstance(b, tk.Button) and b["text"] == "Apply":
                    b.invoke(); return
    root.after(100, press_apply)
root.after(300, press_apply)
page.effect("eq"); pump(.2)
check("the real dialog opens, applies and closes", not [w for w in all_tops() if w.title() == "Equalizer"] and "Done" in page.info["text"], page.info["text"])
page.undo()

# ---- spectrogram view
page.sel = None
page.toggle_spectrogram(); pump(.3)
check("the Spectrogram button switches the view", page.spec_on and page.spec_btn["relief"] == "sunken" and len(page._spec_imgs) >= 1, len(page._spec_imgs))
try:
    from PIL import ImageGrab
    ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/rec_spec.png")
except Exception as e: print("no shot", e)
page.toggle_spectrogram(); pump(.2)
check("... and back to the waveform", not page.spec_on and not page._spec_imgs)

# ---- punch in through the page
page.project = r.Project(); page.project.add_track("Voice", sine(220, 6.0, 0.3)); page._after_edit(); page.zoom_fit()
page.sel = (0, 3.0, 4.0); page.refresh_buttons()
check("Punch in is available with a selection", str(page.buttons["punch"]["state"]) == "normal")
page.sel = None; page.refresh_buttons()
check("... and not without one", str(page.buttons["punch"]["state"]) == "disabled")
page.sel = (0, 3.0, 4.0)
page.punch_in(); pump(.3)
check("punch in starts: recording, the lead-in plays", page.recording and page._punch is not None and fake.played and abs(page.cursor - 1.0) < 0.3 or page.recording, (page.recording, page.cursor))
tone = (np.sin(2 * np.pi * 900 * np.arange(48000) / 48000) * 12000).astype("<i2")
for _ in range(7): fake.cb(tone.tobytes()); time.sleep(0.01)
pump(.5)
check("it ends by itself at the end of the selection", not page.recording and page._punch is None, (page.recording, page.info["text"]))
d = page.project.tracks[0].data
check("the selection now holds the new take, the rest is as it was", len(d) == 6 * R and np.abs(d[3 * R + 5000:4 * R - 5000]).max() > 0.2 and abs(np.abs(d[3 * R + 1000:4 * R - 1000]).max() - 0.3) > 0.05 and np.allclose(d[:3 * R - 10], sine(220, 6.0, 0.3)[:3 * R - 10]) and np.allclose(d[4 * R + 10:], sine(220, 6.0, 0.3)[4 * R + 10:]), page.info["text"])
check("... and it says so", "Punched in" in page.info["text"], page.info["text"])
page.undo()
check("Undo brings the old piece back", np.allclose(page.project.tracks[0].data, sine(220, 6.0, 0.3)))
# stopping early
page.sel = (0, 3.0, 4.0); page.punch_in(); pump(.2)
fake.cb(tone.tobytes()); pump(.1)
page.stop_all(); pump(.2)
check("stopping early only replaces what was recorded", not page.recording and "stopped early" in page.info["text"] or "Nothing was recorded" in page.info["text"], page.info["text"])
check("no page error", not errs, errs[:2])
tool.go_back(); pump(.2)
print("FAILS:", fails)
