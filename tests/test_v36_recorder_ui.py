"""Mic tools > Recorder: the tab, recording from a fake microphone, selecting, editing, right-click convert (voice changer + RVC), files."""
import io, os, sys, tempfile, time, wave
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import numpy as np
import tkinter as tk
from pathlib import Path
from toolbox_app import audio_engine as ae, soundboard_engine as se, launcher, killswitch as ks, news, theme, character_engine as ce
from toolbox_app import recorder_engine as re_, voice_engine as ve
from toolbox_app.tools import soundboard as sbt, recorder as rp
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
R = 48000
class Handle:
    def __init__(s): s.n = 0; s.closed = False
    def write(s, b): s.n += len(b); time.sleep(0.02)
    def close(s): s.closed = True
class Fake:
    def __init__(self):
        self.spk = ae.Device(2, "Speakers", 2, 48000); self.mic = ae.Device(10, "Studio mic", 1, 48000); self.mic2 = ae.Device(11, "Headset", 2, 44100)
        self.cb = None; self.played = []; self.mute = False
    def outputs(self): return [self.spk]
    def inputs(self): return [self.mic, self.mic2]
    def default_output(self): return self.spk
    def default_input(self): return self.mic2
    def refresh(self): pass
    def close(self): pass
    def open_playback(self, dev, frames): h = Handle(); self.played.append(h); return h
    def open_capture(self, dev, cb, frames): self.cb = cb; self.cap_dev = dev; return Handle()
fake = Fake()
work = Path(tempfile.mkdtemp())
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
pump(.5)
news.reset()
app.open_by_id("Soundboard"); pump(.8)
tool = app.tool
check("Mic tools has a Recorder tab with a star", [t for t, _ in tool.TABS][-1] == "recorder" and news.is_new("Mic tools::recorder"))
tool.notebook.select(tool.tab_rec); pump(.6)
check("opening the tab takes the star away", not news.is_new("Mic tools::recorder"))
page = tool.recorder_page
check("the recorder page is built when its tab opens", page is not None and isinstance(page, rp.RecorderPage))
check("the microphones are listed, the default one picked", list(page.mic_box["values"]) == ["Studio mic", "Headset"] and page.mic_var.get() == "Headset", page.mic_var.get())
check("the buttons start disabled where there is nothing", str(page.buttons["cut"]["state"]) == "disabled" and str(page.fx_btn["state"]) == "disabled"
      and str(page.play_btn["state"]) == "disabled" and str(page.rec_btn["state"]) == "normal")

# ---- recording
tone = (np.sin(2 * np.pi * 220 * np.arange(44100) / 44100) * 9000).astype("<i2")
blk = np.repeat(tone[:, None], 2, axis=1).tobytes()
page.toggle_record(); pump(.2)
check("recording starts on the picked microphone", page.recording and fake.cap_dev.name == "Headset" and page.rec_btn["text"].startswith("● Recording"))
check("the record button locks play", str(page.play_btn["state"]) == "disabled" and str(page.stop_btn["state"]) == "normal")
fake.cb(blk); fake.cb(blk); pump(.3)
check("the time and the meter move", page.time_lbl["text"].startswith("0:02") or page.time_lbl["text"].startswith("0:01"), page.time_lbl["text"])
check("the tool counts as busy while recording", tool.is_working())
page.stop_all(); pump(.3)
check("stop makes a track", len(page.project.tracks) == 1 and abs(page.project.tracks[0].duration - 2.0) < 0.05 and not page.recording, [t.duration for t in page.project.tracks])
check("the tool wants to save it on close", tool.needs_saving())
check("buttons are on now", str(page.fx_btn["state"]) == "normal" and str(page.play_btn["state"]) == "normal")
page.toggle_record(); pump(.1); page.stop_all(); pump(.1)
check("stopping with no sound says so, adds no track", len(page.project.tracks) == 1 and "Nothing was recorded" in page.info["text"])

# ---- the mouse: select, cursor, header buttons
c = page.canvas; pump(.2)
def ev(kind, x, y, state=0):
    c.event_generate(kind, x=x, y=y, state=state | (0x100 if 'Motion' in kind else 0))
page.t0, page.pps = 0.0, 100.0; page.redraw(); pump(.1)
ty = rp.RULER_H + 40
ev("<ButtonPress-1>", rp.HEAD_W + 50, ty); ev("<B1-Motion>", rp.HEAD_W + 150, ty); ev("<B1-Motion>", rp.HEAD_W + 250, ty); ev("<ButtonRelease-1>", rp.HEAD_W + 250, ty); pump(.2)
check("dragging selects a piece", page.sel is not None and abs(page.sel[1] - 0.5) < 0.05 and abs(page.sel[2] - 2.5 + 0.5) < 0.1 or (page.sel and abs(page.sel[2] - 2.5) < 0.1), page.sel)
check("selection buttons enable", str(page.buttons["cut"]["state"]) == "normal" and "Selected" in page.info["text"])
page.copy(); check("copy fills the clipboard", page.project.clipboard is not None and str(page.buttons["paste"]["state"]) == "normal")
before = page.project.tracks[0].duration
page.cut(); pump(.1)
check("cut shortens", page.project.tracks[0].duration < before - 0.5 and page.sel is None)
page.paste(); pump(.1)
check("paste restores the length", abs(page.project.tracks[0].duration - before) < 0.02)
page.undo(); page.undo(); pump(.1)
check("undo twice puts the first state back", abs(page.project.tracks[0].duration - before) < 0.02)
ev("<ButtonPress-1>", rp.HEAD_W + 120, rp.RULER_H - 5); ev("<ButtonRelease-1>", rp.HEAD_W + 120, rp.RULER_H - 5); pump(.1)
check("clicking the ruler places the playhead", abs(page.cursor - 1.2) < 0.05, page.cursor)
# mute / solo
ev("<ButtonPress-1>", 14 + 24, rp.RULER_H + 42); ev("<ButtonRelease-1>", 14 + 24, rp.RULER_H + 42); pump(.1)
check("the Mute box mutes", page.project.tracks[0].mute)
ev("<ButtonPress-1>", 14 + 24, rp.RULER_H + 42); ev("<ButtonRelease-1>", 14 + 24, rp.RULER_H + 42); pump(.1)
check("... and unmutes", not page.project.tracks[0].mute)
ev("<ButtonPress-1>", 14 + 65, rp.RULER_H + 80); ev("<ButtonRelease-1>", 14 + 65, rp.RULER_H + 80); pump(.1)
check("the volume bar sets the gain (half = 50%)", abs(page.project.tracks[0].gain - 1.0) < 0.1, page.project.tracks[0].gain)
# shift-drag slides the track
page.sel = None
ev("<ButtonPress-1>", rp.HEAD_W + 100, ty, 0x1); ev("<B1-Motion>", rp.HEAD_W + 200, ty, 0x1); ev("<B1-Motion>", rp.HEAD_W + 300, ty, 0x1); ev("<ButtonRelease-1>", rp.HEAD_W + 300, ty, 0x1); pump(.1)
check("Shift+drag slides the track in time", abs(page.project.tracks[0].offset - 2.0) < 0.05, page.project.tracks[0].offset)
page.undo(); pump(.1)
check("... and undo puts it back", page.project.tracks[0].offset == 0.0)

# ---- effects (on the whole track when nothing is selected)
page.sel = None
page.effect("normalize"); st = page.project.stats(0)
check("Normalize brings the peak to -1 dB", abs(st["peak_db"] + 1.0) < 0.1, st)
rp.RecorderPage.ask_number = lambda s, t, x, d, lo, hi: -6.0
page.effect("amplify")
check("Amplify asks and applies", abs(page.project.stats(0)["peak_db"] + 7.0) < 0.15, page.project.stats(0))
rp.RecorderPage.ask_number = None
page.effect("fade_out"); check("Fade out", abs(page.project.tracks[0].data[-20:]).max() < 0.02)
page.undo(); page.undo(); page.undo()

# ---- right-click menu: convert with the voice changer
page.sel = (0, 0.5, 1.5); page.cur_track = 0; page.redraw()
m = page.build_menu(0)
labels = [m.entrycget(i, "label") for i in range(m.index("end") + 1) if m.type(i) in ("command", "cascade")]
check("the right-click menu has the editing commands and Convert", {"Cut", "Copy", "Paste", "Delete"} <= set(labels) and any(l.startswith("Convert the selection") for l in labels), labels)
conv = m.nametowidget(m.entrycget([i for i in range(m.index("end") + 1) if m.type(i) == "cascade" and m.entrycget(i, "label").startswith("Convert")][0], "menu"))
clabels = [conv.entrycget(i, "label") for i in range(conv.index("end") + 1) if conv.type(i) in ("command", "cascade", "checkbutton")]
check("Convert offers the voice changer, Autotune and RVC", "Voice changer" in clabels and "Autotune now" in clabels and "With an RVC voice" in clabels, clabels)
vc = conv.nametowidget(conv.entrycget(clabels.index("Voice changer") + 0 if False else [i for i in range(conv.index("end") + 1) if conv.type(i) == "cascade" and conv.entrycget(i, "label") == "Voice changer"][0], "menu"))
vlabels = [vc.entrycget(i, "label") for i in range(vc.index("end") + 1) if vc.type(i) in ("command", "cascade")]
check("the autotune profile is the first voice", vlabels[:2] == ["Autotune", "Autotune (hard, pop)"], vlabels[:3])
n_before = len(page.project.tracks)
page.convert_voice(0, "Autotune"); pump(.05)
check("converting runs in the background and locks the page", page.converting and str(page.buttons["cut"]["state"]) == "disabled")
pump(8, lambda: not page.converting)
check("the result is a NEW track next to the original", len(page.project.tracks) == n_before + 1 and page.project.tracks[1].name == "Recording 1 (Autotune)" and abs(page.project.tracks[1].duration - 1.0) < 0.01, [t.name for t in page.project.tracks])
check("... and the original is untouched", abs(page.project.tracks[0].duration - 2.0) < 0.05)
check("... saying where it went", "own track" in page.info["text"])
page.undo(); pump(.1)
page.replace_var.set(True)
page.sel = (0, 0.5, 1.5); orig = page.project.tracks[0].data.copy()
page.convert_voice(0, "Chipmunk"); pump(8, lambda: not page.converting)
f = ve.detect_pitch(page.project.tracks[0].data[int(.7 * R):int(.7 * R) + 2048])
check("with 'replace' the selection itself changes (chipmunk = higher)", len(page.project.tracks) == n_before and f > 300 and np.allclose(page.project.tracks[0].data[:int(.4 * R)], orig[:int(.4 * R)]), f)
page.undo(); page.replace_var.set(False)

# ---- RVC
class FakeRvc:
    calls = []
    def change(self, vid, wav):
        FakeRvc.calls.append((vid, len(wav))); time.sleep(0.4)
        b = io.BytesIO()
        with wave.open(b, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
            w.writeframes((np.sin(2 * np.pi * 440 * np.arange(24000) / 24000) * 9000).astype("<i2").tobytes())
        return b.getvalue(), "audio"
rp.RecorderPage.rvc_provider_factory = staticmethod(lambda: FakeRvc())
rp.RecorderPage.rvc_voices_factory = staticmethod(lambda: [("Anime girl", "/v/anime.pth"), ("Narrator", "/v/narr.pth")])
m = page.build_menu(0)
conv = m.nametowidget(m.entrycget([i for i in range(m.index("end") + 1) if m.type(i) == "cascade" and m.entrycget(i, "label").startswith("Convert")][0], "menu"))
rv = conv.nametowidget(conv.entrycget([i for i in range(conv.index("end") + 1) if conv.type(i) == "cascade" and conv.entrycget(i, "label") == "With an RVC voice"][0], "menu"))
check("the RVC voices are listed in the menu", [rv.entrycget(i, "label") for i in range(rv.index("end") + 1)] == ["Anime girl", "Narrator"])
page.sel = (0, 0.0, 1.0)
rv.invoke(0); pump(.05)
check("an RVC conversion starts (busy)", page.converting)
pump(5, lambda: not page.converting)
check("RVC made a new track with the converted sound", FakeRvc.calls and FakeRvc.calls[0][0] == "/v/anime.pth" and page.project.tracks[1].name.endswith("(Anime girl)")
      and abs(ve.detect_pitch(page.project.tracks[1].data[2000:4048]) - 440) < 6, [t.name for t in page.project.tracks])
page.undo()
class BadRvc:
    def change(self, v, w): raise ce.CharError("The RVC engine isn't installed yet")
rp.RecorderPage.rvc_provider_factory = staticmethod(lambda: BadRvc())
page.sel = (0, 0.0, 1.0); page.convert_rvc(0, "/v/anime.pth", "Anime girl"); pump(5, lambda: not page.converting)
check("an RVC problem is shown in plain words, nothing breaks", "isn't installed" in page.info["text"] and not page.converting and len(page.project.tracks) == 1)
page.sel = (0, 0.0, 0.05); page.convert_rvc(0, "/v/anime.pth", "Anime girl"); pump(.3)
check("a piece that's too short is refused", "too short" in page.info["text"] and not page.converting)
rp.RecorderPage.rvc_voices_factory = staticmethod(lambda: [])
m = page.build_menu(0)
conv = m.nametowidget(m.entrycget([i for i in range(m.index("end") + 1) if m.type(i) == "cascade" and m.entrycget(i, "label").startswith("Convert")][0], "menu"))
rv = conv.nametowidget(conv.entrycget([i for i in range(conv.index("end") + 1) if conv.type(i) == "cascade" and conv.entrycget(i, "label") == "With an RVC voice"][0], "menu"))
check("with no RVC voices the menu explains where to get them", "No RVC voices" in rv.entrycget(0, "label") and str(rv.entrycget(0, "state")) == "disabled")

# ---- playing
page.sel = None; page.set_cursor(0.0)
page.toggle_play(); pump(.3)
check("play starts and the playhead moves", page.playing and page.cursor > 0.0 and page.play_btn["text"].startswith("⏸"), (page.playing, page.cursor))
page.toggle_play(); pump(.2)
check("pause keeps the position", not page.playing and page.cursor > 0.0)
page.toggle_play(); pump(.1); page.stop_all(); pump(.1)
check("stop ends it", not page.playing)
page.sel = (0, 0.5, 0.7); page.toggle_play(); pump(2.5, lambda: not page.playing)
check("a selection plays only itself and then stops by itself", not page.playing and fake.played and fake.played[-1].closed and 0.15 * R * 4 < fake.played[-1].n < 0.3 * R * 4, fake.played[-1].n)
page.sel = None

# ---- files: export, project save/open, import
exp = str(work / "mix.mp3")
rp.RecorderPage.ask_export = lambda s, d: exp
page.export_dialog(); pump(8, lambda: not page.exporting)
check("export writes the file", os.path.isfile(exp) and os.path.getsize(exp) > 1000 and "Exported" in page.info["text"], page.info["text"])
proj = str(work / "a.tbxaud")
rp.RecorderPage.ask_save_project = lambda s: proj
check("save project", page.save_project() and os.path.isfile(proj) and not page.project.dirty and not tool.needs_saving())
page.effect("reverse"); check("a change makes it unsaved again", tool.needs_saving())
rp.RecorderPage.confirm = lambda s, t, x: True
rp.RecorderPage.ask_open_project = lambda s: proj
check("open project", page.open_project() and len(page.project.tracks) == 1 and not page.project.dirty)
src = str(work / "talk.wav"); re_.write_wav(src, (np.sin(2 * np.pi * 300 * np.arange(R * 2) / R) * 0.3).astype(np.float32))
rp.RecorderPage.ask_open = lambda s: src
page.open_sound(); pump(3, lambda: not page.converting)
check("open sound adds a track named after the file", len(page.project.tracks) == 2 and page.project.tracks[1].name == "talk" and abs(page.project.tracks[1].duration - 2.0) < 0.01)
bad = str(work / "bad.mp3"); open(bad, "wb").write(b"nope")
page.open_sound(bad); pump(4, lambda: not page.converting)
check("a broken file is explained", len(page.project.tracks) == 2 and ("no sound" in page.info["text"] or "Couldn't" in page.info["text"]), page.info["text"])
check("open_file_in_tab sends a file to the recorder", tool.open_file_in_tab(src, "recorder")); pump(3, lambda: not page.converting)
check("... as one more track", len(page.project.tracks) == 3)
page.remove_track(2); page.duplicate_track(0); check("duplicate and remove", len(page.project.tracks) == 3 and page.project.tracks[1].name.endswith("(copy)"))
rp.RecorderPage.ask_name = lambda s, old: "Intro take"
page.rename_track(0); check("rename", page.project.tracks[0].name == "Intro take")
page.zoom(2.0); page.zoom_fit(); page.select_all(); check("zoom + select all", page.sel is not None and page.pps > 2)
page.t0 = 0; page.cur_track = 0; page.set_cursor(1.0); page.split_here(); check("split at the playhead", len(page.project.tracks) == 4)

# ---- the look
theme.apply_theme_tree(page, theme.PALETTES["dark"]); page.apply_theme(theme.PALETTES["dark"]); pump(.4)
root.update()
try:
    from PIL import ImageGrab
    ImageGrab.grab(bbox=(0, 0, 1250, 900)).save("/tmp/recorder.png")
except Exception as e: print("no shot", e)

# ---- leaving
tool.go_back(); pump(.3)
check("no stray errors", not errs, errs[:3])
print("FAILS:", fails)
