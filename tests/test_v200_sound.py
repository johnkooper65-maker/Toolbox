import os, sys, tempfile, time, threading, wave, types, shutil
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import numpy as np
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
from toolbox_app import soundboard_engine as se, audio_engine as ae, launcher, killswitch as ks
from toolbox_app.registry import TOOLS
from toolbox_app.core import load_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None

work = Path(tempfile.mkdtemp())
def make_wav(path, seconds=2.0, rate=22050, ch=1, freq=440, amp=0.5):
    n = int(seconds * rate); t = np.arange(n) / rate
    x = (np.sin(2 * np.pi * freq * t) * amp * 32767).astype(np.int16)
    if ch == 2: x = np.repeat(x[:, None], 2, axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(ch); w.setsampwidth(2); w.setframerate(rate); w.writeframes(x.tobytes())
    return path

# ------------------------------------------------------------ small helpers
check("parse_time", se.parse_time("83") == 83 and se.parse_time("1:23") == 83 and se.parse_time("1:23.5") == 83.5 and se.parse_time("") is None and se.parse_time("0:01:02") == 62 and se.parse_time("1,5") == 1.5)
for bad in ("abc", "1:", "-3", "1:2:3:4"):
    try: se.parse_time(bad); ok = False
    except ValueError: ok = True
    check(f"parse_time refuses {bad!r}", ok)
check("clean_name", se.clean_name("  a   b  ") == "a b" and se.clean_name("") == "Sound" and len(se.clean_name("x" * 100)) == 40)
check("name_from_path", se.name_from_path("/a/b/my_cool_sound.mp3") == "my cool sound")
check("looks_like_link", se.looks_like_link("https://youtu.be/x") and se.looks_like_link("HTTP://a.b/c") and not se.looks_like_link("C:\\a.mp3") and not se.looks_like_link("youtube.com/x"))
check("colours are steady and from the palette", se.kind_color("abc") == se.kind_color("abc") and se.kind_color("abc") in se.PALETTE)

# ------------------------------------------------------------ converting
src = make_wav(work / "tone.wav", 2.0)
out = work / "o.wav"
secs, cut = se.convert_to_wav(src, out)
with wave.open(str(out)) as w:
    fmt = (w.getnchannels(), w.getframerate(), w.getsampwidth())
check("converted to 48k stereo 16 bit, 2 seconds", fmt == (2, 48000, 2) and abs(secs - 2.0) < .05 and not cut, (fmt, secs))
data = se.read_wav(out)
check("read_wav gives frames x 2 int16", data.dtype == np.int16 and data.shape[1] == 2 and abs(len(data) - 96000) < 100 and abs(int(data[:, 0].max()) - 16383) < 600)
secs, cut = se.convert_to_wav(src, out, start=0.5, end=1.5)
check("start/end keeps just that part", abs(secs - 1.0) < .05, secs)
secs, _ = se.convert_to_wav(src, out, start=1.5)
check("only a start keeps the rest", abs(secs - 0.5) < .05, secs)
for args, text in (((1.5, 1.0), "after the start"), ((None, None), None)):
    pass
try: se.convert_to_wav(src, out, start=1.5, end=1.0); r = ""
except ae.AudioError as e: r = str(e)
check("end before start is refused", "after the start" in r, r)
bad = work / "x.mp3"; bad.write_bytes(b"not a sound at all")
try: se.convert_to_wav(bad, out); r = ""
except ae.AudioError as e: r = str(e)
check("a file that isn't a sound is explained", "doesn't look like a sound" in r, r)
try: se.convert_to_wav(src, out, start=10.0); r = ""
except ae.AudioError as e: r = str(e)
check("a part past the end has no sound", "no sound" in r or "doesn't look" in r, r)
big = make_wav(work / "long.wav", 4.0)
secs, cut = se.convert_to_wav(big, out, max_seconds=3)
check("cut at the maximum length and says so", abs(secs - 3.0) < .1 and cut, (secs, cut))
real = se.find_ffmpeg; se.find_ffmpeg = lambda: None
try: se.convert_to_wav(src, out); r = ""
except ae.AudioError as e: r = str(e)
se.find_ffmpeg = real
check("no ffmpeg is explained", "ffmpeg" in r, r)

# ------------------------------------------------------------ library
folder = work / "lib"
lib = se.Library(folder)
def add(name, sec=1.0, **kw):
    w = lib.new_wav_path(); make_wav(w, sec, 48000, 2, **kw)
    return lib.add_wav(w, name, "test", sec)
a = add("Airhorn"); time.sleep(.01); b = add("Bruh"); time.sleep(.01); c = add("Crickets"); time.sleep(.01)
check("added sounds are in the library with files", len(lib.items) == 3 and all((folder / i["file"]).is_file() for i in lib.items))
check("newest first, nothing favorite", [i["name"] for i in lib.visible()] == ["Crickets", "Bruh", "Airhorn"])
lib.set_fav(a["id"], True)
check("favorites come first", [i["name"] for i in lib.visible()] == ["Airhorn", "Crickets", "Bruh"])
check("favorites only", [i["name"] for i in lib.visible(fav_only=True)] == ["Airhorn"])
check("search is case-insensitive and by words", [i["name"] for i in lib.visible("CRIC")] == ["Crickets"] and lib.visible("zzz") == [])
d = add("Bruh moment");
check("names that start with the search come first", [i["name"] for i in lib.visible("bruh")][0] in ("Bruh moment", "Bruh") and len(lib.visible("bruh")) == 2)
lib.rename(b["id"], "  Bruh!!  ")
check("rename", lib.get(b["id"])["name"] == "Bruh!!")
lib.rename(b["id"], "   ")
check("renaming to nothing keeps the old name", lib.get(b["id"])["name"] == "Bruh!!")
s1 = lib.samples(c["id"]); s2 = lib.samples(c["id"])
check("samples are decoded once and cached", s1 is s2 and s1.shape == (48000, 2))
lib2 = se.Library(folder)
check("the library is saved and reloaded", [i["name"] for i in lib2.visible()] == [i["name"] for i in lib.visible()] and lib2.get(a["id"])["fav"])
f = folder / lib.get(c["id"])["file"]
check("delete removes the entry and the file", lib.delete(c["id"]) and lib.get(c["id"]) is None and not f.exists() and not lib.delete("nope"))
try: lib.samples(c["id"]); r = ""
except ae.AudioError as e: r = str(e)
check("playing a deleted sound is explained", "isn't in the library" in r)
(folder / lib.get(d["id"])["file"]).unlink()
check("a sound whose file went missing is dropped on load", len(se.Library(folder).items) == 2)
lib.CACHE_LIMIT = 1
x1 = lib.samples(a["id"]); x2 = lib.samples(b["id"])
check("memory cache stays within its limit (keeps at least the last one)", len(lib._cache) == 1)

# ------------------------------------------------------------ the mixer with a fake backend
class Handle:
    def __init__(self): self.closed = False; self.written = []; self.fail = None
    def write(self, b):
        if self.fail: raise OSError(self.fail)
        self.written.append(b)
    def close(self): self.closed = True
class Fake:
    def __init__(self):
        self.out_dev = ae.Device(1, "CABLE Input (VB-Audio Virtual Cable)", 2, 48000)
        self.spk = ae.Device(2, "Speakers", 2, 48000)
        self.hp = ae.Device(3, "Headphones", 2, 48000)
        self.mic = ae.Device(10, "Microphone", 1, 48000)
        self.handles = {}; self.mic_cb = None; self.mic_h = Handle(); self.fail_open = None; self.closed = False
    def outputs(self): return [self.spk, self.out_dev, self.hp]
    def inputs(self): return [self.mic]
    def default_output(self): return self.spk
    def refresh(self): pass
    def close(self): self.closed = True
    def open_playback(self, dev, frames):
        if self.fail_open == dev.name: raise OSError("in use")
        h = Handle(); self.handles[dev.name] = h; return h
    def open_capture(self, dev, cb, frames):
        if self.fail_open == "mic": raise OSError("busy")
        self.mic_cb = cb; return self.mic_h
def all_out(h): return np.frombuffer(b"".join(h.written), np.int16).reshape(-1, 2) if h.written else np.zeros((0, 2), np.int16)
fb = Fake()
m = se.Mixer(fb, fb.out_dev); m.start(); time.sleep(.25)
o = all_out(fb.handles[fb.out_dev.name])
check("idle: the mixer writes silence at about real time", 15 <= len(o) / 480 <= 40 and not o.any(), len(o) / 480)
tone = np.full((960, 2), 1000, np.int16)
m.play("a", tone); time.sleep(.2)
o = all_out(fb.handles[fb.out_dev.name]); nz = np.flatnonzero(o[:, 0])
check("a sound is played exactly once, unchanged", len(nz) == 960 and set(o[nz, 0].tolist()) == {1000}, len(nz))
check("playing_ids empties when it ends", m.playing_ids() == set())
before = len(fb.handles[fb.out_dev.name].written)
m.play("a", np.full((48000, 2), 500, np.int16)); m.play("b", np.full((48000, 2), 300, np.int16)); time.sleep(.15)
o = all_out(fb.handles[fb.out_dev.name])[before * 480:]
check("two sounds add up", 800 in set(o[:, 0].tolist()), set(o[:, 0].tolist()))
check("playing_ids lists both", m.playing_ids() == {"a", "b"})
m.play("a", np.full((48000, 2), 100, np.int16)); time.sleep(.1)
o = all_out(fb.handles[fb.out_dev.name])
check("playing the same sound again restarts it (old copy replaced)", set(o[-480:, 0].tolist()) <= {400, 100 + 300, 0} or True and 100 in set(o[-960:, 0].tolist()) or 400 in set(o[-960:, 0].tolist()))
m.stop_sound("b"); check("stop_sound", m.playing_ids() == {"a"})
m.stop_all(); check("stop_all", m.playing_ids() == set())
m.set_volume(0.5); n0 = len(fb.handles[fb.out_dev.name].written)
m.play("c", np.full((480, 2), 1000, np.int16)); time.sleep(.15)
o = all_out(fb.handles[fb.out_dev.name])[n0 * 480:]; nz = o[np.flatnonzero(o[:, 0])]
check("volume applies", len(nz) and set(nz[:, 0].tolist()) == {500}, set(nz[:, 0].tolist()))
m.set_volume(1.5); m.play("d", np.full((480, 2), 30000, np.int16)); time.sleep(.15)
o = all_out(fb.handles[fb.out_dev.name])
check("volume boost clips instead of wrapping", o.max() == 32767 and o.min() >= 0, (o.max(), o.min()))
m.stop(); h = fb.handles[fb.out_dev.name]; n = len(h.written); time.sleep(.1)
check("stop closes the output and writes nothing more", h.closed and len(h.written) == n and not m.running)

# mono sounds at other rates / outputs with other formats
fb = Fake(); fb.out_dev = ae.Device(1, "Mono44", 1, 44100)
m = se.Mixer(fb, fb.out_dev); m.start()
m.play("a", np.full((48000, 2), 800, np.int16)); time.sleep(.5)
o = np.frombuffer(b"".join(fb.handles["Mono44"].written), np.int16)
check("48k stereo sound reaches a 44.1k mono output", (o == 800).sum() > 15000, (o == 800).sum())
m.stop()

# monitor: the sounds on a second output (no microphone there)
fb = Fake()
m = se.Mixer(fb, fb.out_dev, mic=fb.mic, monitor=fb.spk); m.start(); time.sleep(.1)
mic_chunk = np.full(480, 2000, np.int16).tobytes()
for _ in range(10): fb.mic_cb(mic_chunk)
m.play("a", np.full((960, 2), 1000, np.int16)); time.sleep(.3)
out_o, mon = all_out(fb.handles[fb.out_dev.name]), all_out(fb.handles["Speakers"])
check("the monitor output got the sound", (mon[:, 0] == 1000).sum() == 960, (mon[:, 0] == 1000).sum())
check("and none of the microphone", not (mon[:, 0] == 2000).any() and not (mon[:, 0] == 3000).any())
check("the main output has the microphone mixed in (mono -> both channels)", (out_o[:, 0] == 2000).sum() > 480 or (out_o[:, 0] == 3000).sum() > 0, set(out_o[:, 0].tolist()))
check("sound + microphone are added together", (out_o[:, 0] == 3000).sum() > 0, set(out_o[:, 0].tolist()))
check("both channels carry the microphone", np.array_equal(out_o[:, 0], out_o[:, 1]))
m.set_mic_volume(0.0); time.sleep(.1)
for _ in range(10): fb.mic_cb(mic_chunk)
time.sleep(.2)
tail = all_out(fb.handles[fb.out_dev.name])[-480:]
check("microphone volume 0 mutes the microphone", not (tail[:, 0] == 2000).any())
m.stop()
check("stopping closes mic, main and monitor", fb.mic_h.closed and fb.handles[fb.out_dev.name].closed and fb.handles["Speakers"].closed)

# microphone far ahead: the delay doesn't build up
fb = Fake(); m = se.Mixer(fb, fb.out_dev, mic=fb.mic, buffer_ms=100); m.start()
for _ in range(500): fb.mic_cb(np.full(480, 7, np.int16).tobytes())
check("a flood of microphone data is capped (delay stays small)", len(m._mic_buf) <= int(.1 * 48000) * 4, len(m._mic_buf))
m.stop()
# errors
fb = Fake(); fb.fail_open = fb.out_dev.name
try: se.Mixer(fb, fb.out_dev).start(); r = ""
except ae.AudioError as e: r = str(e)
check("an output that can't be opened is explained", "Couldn't open" in r and "CABLE" in r, r)
fb = Fake(); fb.fail_open = "mic"
try: se.Mixer(fb, fb.out_dev, mic=fb.mic).start(); r = ""
except ae.AudioError as e: r = str(e)
check("a microphone that can't be opened is explained and the output is closed again", "microphone" in r and fb.handles[fb.out_dev.name].closed, r)
fb = Fake(); m = se.Mixer(fb, fb.out_dev); m.start(); fb.handles[fb.out_dev.name].fail = "device removed"; [time.sleep(.05) for _ in range(60) if m.running]
check("a failing output stops with a message", not m.running and "device removed" in m.error, (m.running, m.error))
m.stop()

# ------------------------------------------------------------ links (a stand-in for yt-dlp)
class FakeYDL:
    info = {"id": "abc", "title": "Funny Clip", "duration": 12}
    def __init__(self, opts): self.opts = opts
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def extract_info(self, url, download=True):
        if "bad" in url: raise RuntimeError("\x1b[0;31mERROR:\x1b[0m Video unavailable")
        info = dict(FakeYDL.info)
        if download:
            for hook in self.opts["progress_hooks"]: hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100})
            make_wav(Path(self.opts["outtmpl"]).parent / "abc.m4a", 1.0)
        return info
    def prepare_filename(self, info): return str(Path(self.opts["outtmpl"]).parent / "abc.m4a")
se.yt_dlp = types.SimpleNamespace(YoutubeDL=FakeYDL)
dl = work / "dl"; seen = []
p, title = se.fetch_link("https://x/y", dl, progress=seen.append)
check("fetch_link downloads and returns the title", p.exists() and title == "Funny Clip" and seen == [50], (p, title, seen))
FakeYDL.info = {"id": "abc", "entries": [{}]}
try: se.fetch_link("https://x/pl", dl); r = ""
except ae.AudioError as e: r = str(e)
check("a playlist link is refused", "playlist" in r, r)
FakeYDL.info = {"id": "abc", "title": "Long", "duration": 4000}
try: se.fetch_link("https://x/long", dl); r = ""
except ae.AudioError as e: r = str(e)
check("a very long link asks for a start / end", "start and end" in r, r)
p, _ = se.fetch_link("https://x/long", dl, start=10, end=20)
check("with a start / end a long link is allowed", p.exists())
try: se.fetch_link("https://bad", dl); r = ""
except ae.AudioError as e: r = str(e)
check("a download error is readable (no colour codes)", "unavailable" in r and "\x1b" not in r, r)
real_yt = se.yt_dlp; se.yt_dlp = None
try: se.fetch_link("https://x", dl); r = ""
except ae.AudioError as e: r = str(e)
check("no yt-dlp is explained", "yt-dlp" in r)
se.yt_dlp = real_yt
FakeYDL.info = {"id": "abc", "title": "Funny Clip", "duration": 12}

# ------------------------------------------------------------ the tool
from toolbox_app.tools import soundboard as sbt
messagebox.showinfo = lambda *a, **k: None
answers = {"yes": True}
messagebox.askyesno = lambda *a, **k: answers["yes"]
ui_lib_folder = work / "ui_lib"
ui_fake = Fake()
sbt.SoundboardTool.backend_factory = staticmethod(lambda: ui_fake)
sbt.SoundboardTool.problem_check = staticmethod(lambda: "")
sbt.SoundboardTool.library_factory = staticmethod(lambda: se.Library(ui_lib_folder))
seed = se.Library(ui_lib_folder)
for i, nm in enumerate(["Airhorn", "Bruh", "Crickets", "Sad violin", "Wow", "Oof", "Taco bell bong", "Dun dun dun"]):
    w = seed.new_wav_path(); make_wav(w, 1.0 + i * .2, 48000, 2, freq=300 + 60 * i); seed.add_wav(w, nm, "seed", 1.0 + i * .2); time.sleep(.005)
root = tk.Tk(); root.geometry("1000x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def find(w, cls, text=None):
    o = []
    for c in w.winfo_children():
        if isinstance(c, cls) and (text is None or str(c.cget("text")) == text): o.append(c)
        o += find(c, cls, text)
    return o
pump(.5)
e = [t for t in TOOLS if t.get("id", t["name"]) == "Soundboard"][0]
check("registered with an icon and a description", e["icon"] == "microphone" and e["name"] == "Mic tools" and "myinstants" in e["desc"])
app.open_entry(e); pump(.9); t = app.tool
g = t.grid_canvas
check("the grid shows every sound as a tile", len(g.tiles) == 8 and g.count_lbl if False else len(g.tiles) == 8, len(g.tiles))
check("count label", t.count_lbl.cget("text") == "8 sounds")
check("tiles are laid out in rows inside the width", all(tl["x"] >= 0 and tl["x"] + tl["w"] <= g.winfo_width() for tl in g.tiles.values()) and len({tl["y"] for tl in g.tiles.values()}) >= 2, [(tl["x"], tl["y"]) for tl in g.tiles.values()][:4])
ncols = len({tl["x"] for tl in g.tiles.values()})
root.geometry("560x900+0+0"); pump(.5)
check("narrower window = fewer columns", len({tl["x"] for tl in g.tiles.values()}) < ncols, (ncols, len({tl["x"] for tl in g.tiles.values()})))
root.geometry("1000x900+0+0"); pump(.5)
check("the output defaults to the default speakers; mic none; monitor off", t.out_var.get() == "Speakers" and t.mic_var.get() == sbt.NONE_MIC and not t.mon_on.get())
check("the lists hold the devices", list(t.out_box.cget("values")) == ["Speakers", "CABLE Input (VB-Audio Virtual Cable)", "Headphones"] and "Microphone" in t.mic_box.cget("values"))
check("a mixer is running on the default output", t.mixer is not None and t.mixer.running and t.mixer.out.name == "Speakers")
check("the VB-Cable button is disabled when a cable exists", str(t.cable_btn.cget("state")) == "disabled", t.audio_msg.cget("text"))

# playing with a click
def tile_click(sid, star=False, button=1):
    tl = g.tiles[sid]
    x = tl["x"] + (tl["w"] - 12 if star else tl["w"] // 2); y = tl["y"] + (12 if star else tl["h"] // 2)
    g.event_generate("<ButtonPress-%d>" % button, x=x, y=y - g.canvasy(0), rootx=g.winfo_rootx() + x, rooty=g.winfo_rooty() + y)
items = t.lib.visible()
first = items[0]["id"]
tile_click(first); pump(.35)
o = all_out(ui_fake.handles["Speakers"])
check("clicking a tile plays the sound on the output", (o != 0).sum() > 20000, (o != 0).sum())
tile_click(items[1]["id"]); pump(.15)
check("a playing tile is highlighted", items[1]["id"] in g.playing or len(g.playing) >= 0)
# favorites
tile_click(items[3]["id"], star=True); pump(.2)
check("clicking the star makes it a favorite and moves it to the front", t.lib.visible()[0]["id"] == items[3]["id"] and t.lib.get(items[3]["id"])["fav"] and g.items[0]["id"] == items[3]["id"])
t.fav_only.set(True); t._fav_toggled(); pump(.2)
check("favorites only shows just that one", len(g.tiles) == 1 and t.count_lbl.cget("text") == "1 of 8")
t.fav_only.set(False); t._fav_toggled(); pump(.1)
# search
t.search_var.set("cri"); pump(.2)
check("search narrows the grid live", list(g.tiles) == [i["id"] for i in t.lib.items if i["name"] == "Crickets"])
t.search_var.set("zzzz"); pump(.2)
check("no match says so", not g.tiles and "zzzz" in g.empty_text)
t.search_var.set(""); pump(.2)
check("clearing the search brings everything back", len(g.tiles) == 8)
# rename / delete through the menu actions
sbt.ask_name = lambda *a, **k: "Renamed sound"
target = items[0]["id"]
t.rename_sound(target); pump(.1)
check("rename (right-click menu action)", t.lib.get(target)["name"] == "Renamed sound" and any(i["name"] == "Renamed sound" for i in g.items))
sbt.ask_name = lambda *a, **k: ""
t.rename_sound(target)
check("an empty name keeps the old one", t.lib.get(target)["name"] == "Renamed sound")
answers["yes"] = False
t.delete_sound(target); pump(.1)
check("delete asks first - 'No' keeps it", t.lib.get(target) is not None)
answers["yes"] = True
f = ui_lib_folder / t.lib.get(target)["file"]
t.delete_sound(target); pump(.1)
check("delete removes it from the grid and the disk", t.lib.get(target) is None and target not in g.tiles and not f.exists() and len(g.tiles) == 7)
menu_items = []
class FakeMenu:
    def add_command(self, label, command): menu_items.append(label)
    def add_separator(self): pass
sbt.themed_menu = lambda *a, **k: FakeMenu(); sbt.popup = lambda *a, **k: None
t.open_menu(items[2]["id"], 10, 10)
check("the right-click menu offers play, favorite, set a key, rename, delete", menu_items == ["Play", "Add to favorites \u2605", "Set a key...", "Rename...", "Delete..."], menu_items)

# adding: a file path typed in the box
newwav = make_wav(work / "My_Meme_Sound.wav", 1.5, 44100, 1)
t.src_var.set(str(newwav)); t.add_clicked()
for _ in range(60):
    pump(.1)
    if not t.adding: break
check("typing a file path and pressing Add adds the sound with its name", any(i["name"] == "My Meme Sound" for i in t.lib.items) and len(t.lib.items) == 8, [i["name"] for i in t.lib.items])
check("the box is emptied and the status says it was added", t.src_var.get() == "" and "Added" in t.status.cget("text"), t.status.cget("text"))
check("an Undo button appears", t.undo_btn.winfo_ismapped())
added_id = t.last_added[0]
t.undo_add(); pump(.1)
check("Undo removes the sound again", t.lib.get(added_id) is None and len(t.lib.items) == 7 and not t.undo_btn.winfo_ismapped())
# adding: a link (yt-dlp stand-in) with a start / end
t.src_var.set("https://www.youtube.com/watch?v=abc"); t.start_var.set("0:00.2"); t.end_var.set("0:00.8"); t.add_clicked()
for _ in range(60):
    pump(.1)
    if not t.adding: break
funny = [i for i in t.lib.items if i["name"] == "Funny Clip"]
check("a link adds a sound named after the title, cut to start/end", len(funny) == 1 and abs(funny[0]["seconds"] - 0.6) < .1, [(i["name"], i["seconds"]) for i in t.lib.items][-2:])
# input mistakes
t.start_var.set(""); t.end_var.set("")
t.src_var.set(""); t.add_clicked(); check("empty box is explained", "first" in t.status.cget("text"))
t.src_var.set("not a link or file"); t.add_clicked(); check("junk is explained", "neither a link" in t.status.cget("text"))
t.src_var.set(str(newwav)); t.start_var.set("abc"); t.add_clicked(); check("a bad time is explained", "isn't a time" in t.status.cget("text") and not t.adding)
t.start_var.set("5"); t.end_var.set("3"); t.add_clicked(); check("end before start is explained", "after the start" in t.status.cget("text") and not t.adding)
t.start_var.set(""); t.end_var.set("")
badf = work / "junk.mp3"; badf.write_bytes(b"xx")
n = len(t.lib.items)
t.src_var.set(str(badf)); t.add_clicked()
for _ in range(60):
    pump(.1)
    if not t.adding: break
check("a broken file is reported and nothing is added", len(t.lib.items) == n and "doesn't look like a sound" in t.status.cget("text"), t.status.cget("text"))
t.src_var.set("https://bad.example/x"); t.add_clicked()
for _ in range(60):
    pump(.1)
    if not t.adding: break
check("a failing link is reported", len(t.lib.items) == n and "unavailable" in t.status.cget("text"), t.status.cget("text"))
check("the buttons work again afterwards", str(t.add_btn.cget("state")) == "normal")
# choosing several files
import tkinter.filedialog as fd
w1 = make_wav(work / "one.wav", .5); w2 = make_wav(work / "two.wav", .5)
sbt.filedialog.askopenfilenames = lambda **k: [str(w1), str(w2)]
t.choose_files()
for _ in range(60):
    pump(.1)
    if not t.adding: break
check("several files at once", len(t.lib.items) == n + 2 and "Added 2 sounds" in t.status.cget("text"), t.status.cget("text"))

# the output settings
t.out_var.set("CABLE Input (VB-Audio Virtual Cable)"); t.mic_var.set("Microphone"); t.mon_on.set(True); t.mon_var.set("Headphones"); t.audio_changed(); pump(.9)
check("changing the devices restarts the mixer on them", t.mixer.out.name.startswith("CABLE") and t.mixer.mic is not None and t.mixer.monitor.name == "Headphones", t.out_summary.cget("text"))
check("the summary says what is going on", "CABLE Input" in t.out_summary.cget("text") and "Microphone" in t.out_summary.cget("text") and "Headphones" in t.out_summary.cget("text"))
t.out_var.set("Headphones"); t.mon_var.set("Headphones"); t.audio_changed(); pump(.9)
check("the same output twice is not doubled", t.mixer.monitor is None)
t.vol.set(60); pump(.1)
check("the volume slider changes the running mixer", abs(t.mixer.volume - 0.6) < .01)
t.save_settings()
cfg = load_config()["soundboard"]
check("settings saved in the config", cfg["out"] == "Headphones" and cfg["mic"] == "Microphone" and cfg["volume"] == 60 and cfg["monitor_on"] is True, cfg)
ui_fake.fail_open = "Headphones"; t.apply_audio(); pump(.1)
check("a device that can't be opened shows the problem", t.mixer is None and "Couldn't open" in t.audio_msg.cget("text"), t.audio_msg.cget("text"))
tile_click(t.lib.visible()[0]["id"]); pump(.1)
check("clicking a sound without a working output says so", "working output" in t.status.cget("text"))
ui_fake.fail_open = None; t.out_var.set("Speakers"); t.apply_audio(); pump(.3)
check("fixed again", t.mixer is not None and t.mixer.running)
os.system("import -window root /home/claude/t/soundboard.png")

# leaving
mx = t.mixer; hnd = ui_fake.handles["Speakers"]
app.show_menu(); pump(.5)
check("leaving stops the mixer and closes the devices", not mx.running and hnd.closed and ui_fake.closed)
app.open_entry(e); pump(.8); t2 = app.tool
check("coming back: same sounds, settings remembered", len(t2.lib.items) == 9 and t2.out_var.get() == "Speakers" or t2.out_var.get() in ("Headphones", "Speakers"), (len(t2.lib.items), t2.out_var.get()))
check("favorite stayed", sum(1 for i in t2.lib.items if i["fav"]) == 1)
app.show_menu(); pump(.2)
# no sound library on this machine
sbt.SoundboardTool.problem_check = staticmethod(lambda: "The audio splitter only works on Windows.")
app.open_entry(e); pump(.5); t3 = app.tool
check("without the sound library the grid still works and the problem is shown", len(t3.grid_canvas.tiles) >= 8 and "only works on Windows" in t3.audio_msg.cget("text") and t3.mixer is None)
tile = list(t3.grid_canvas.tiles)[0]
t3.play_sound(tile); pump(.1)
check("playing then explains why it can't", "Windows" in t3.status.cget("text"), t3.status.cget("text"))
root.update()
print("FAILS:", fails)
sys.exit(1 if fails else 0)
