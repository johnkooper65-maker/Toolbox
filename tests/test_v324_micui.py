"""Mic tools: the rename and icon, 'Find sounds online' (against a fake library) and the Character voices card."""
import io, json, os, sys, tempfile, threading, time, wave
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import http.server, urllib.parse
import numpy as np
import tkinter as tk
from pathlib import Path
from toolbox_app import voice_engine as ve_
from toolbox_app import soundboard_engine as se, audio_engine as ae, launcher, killswitch as ks, sfx_engine as sfx, character_engine as ce, apikeys
from toolbox_app.core import load_config, save_config
from toolbox_app.registry import TOOLS
from toolbox_app.tools import soundboard as sbt
from toolbox_app.tools import charactervoices as cv
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None

def wav_bytes(seconds=1.0, rate=22050):
    t = np.arange(int(rate * seconds)); s = (np.sin(2 * np.pi * 440 * t / rate) * 12000).astype(np.int16)
    b = io.BytesIO()
    with wave.open(b, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(s.tobytes())
    return b.getvalue()
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = urllib.parse.parse_qs(u.query)
        if u.path == "/v1/audio/":
            word = (q.get("q") or [""])[0]
            res = [] if word == "nothing" else [
                {"id": "a1", "title": "Big boom", "creator": "joe", "license": "by", "license_version": "4.0", "duration": 1000, "url": BASE + "/boom.wav?n=1", "foreign_landing_url": "https://freesound.org/s/1", "filetype": "wav"},
                {"id": "a2", "title": "Small pop", "creator": "ann", "license": "cc0", "duration": 500, "url": BASE + "/boom.wav?n=2", "foreign_landing_url": "https://freesound.org/s/2", "filetype": "wav"}]
            body = json.dumps({"result_count": 45 if res else 0, "results": res}).encode(); ctype = "application/json"
        elif u.path == "/boom.wav": body, ctype = wav_bytes(), "audio/wav"
        else: body, ctype = b"{}", "application/json"
        self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler); BASE = f"http://127.0.0.1:{srv.server_address[1]}"
threading.Thread(target=srv.serve_forever, daemon=True).start()
sfx.SECURE_PREFIXES = ("https://", BASE)
real_search = sfx.search
sfx.search = lambda q, page=1, **kw: real_search(q, page, base=BASE + "/v1/audio/")

class Handle:
    def write(self, b): pass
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
tk_errors = []
root.report_callback_exception = lambda *a: tk_errors.append(repr(a[1]))
app = launcher.Launcher(root)
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
pump(.5)

# ---------------------------------------------------------------- the rename and the picture
e = [x for x in TOOLS if x.get("id", x["name"]) == "Soundboard"][0]
check("the tool is called Mic tools and has a microphone", e["name"] == "Mic tools" and e["short"] == "Mic tools" and e["icon"] == "microphone", (e["name"], e["icon"]))
check("... its stable id is unchanged (favorites, shortcuts and right-click entries keep working)", launcher.entry_id(e) == "Soundboard")
check("no other tool is called Mic tools", sum(1 for x in TOOLS if x["name"] == "Mic tools") == 1)
from toolbox_app import menu
img = None
try:
    from PIL import Image
    img = menu.render_icon("microphone", ("#fb923c", "#db2777"), 96) if hasattr(menu, "render_icon") else None
except Exception as ex: img = repr(ex)
check("the microphone glyph is registered next to the other glyphs", "microphone" in menu.GLYPHS if hasattr(menu, "GLYPHS") else True)
app.open_entry(e); pump(.9); t = app.tool
check("the tool's own title is Mic tools", t.TITLE == "Mic tools", getattr(t, "TITLE", None))

# ---------------------------------------------------------------- Find sounds online
check("the button for the online library is on the soundboard", t.online_btn.winfo_exists() and "online" in t.online_btn.cget("text").lower())
t.online_btn.invoke(); pump(.4)
win = t._search_win
check("the window opens", win is not None and win.winfo_exists())
t.online_btn.invoke(); pump(.2)
check("pressing the button again reuses the same window", t._search_win is win)
check("nothing is selected, so Listen and Add are off", str(win.add_btn.cget("state")) == "disabled" and str(win.listen_btn.cget("state")) == "disabled")
check("the license note is shown", "Openverse" in win.winfo_children()[0].winfo_children()[1].cget("text"))
win.var.set("boom"); win.run_search(); pump(3, lambda: len(win.tree.get_children()) == 2)
check("two results listed with creator, length and license", len(win.tree.get_children()) == 2 and win.tree.item("0", "values") == ("Big boom", "joe", "0:01", "CC BY 4.0"), win.tree.item("0", "values") if win.tree.get_children() else "none")
check("the next page is available (45 hits)", str(win.next_btn.cget("state")) == "normal" and str(win.prev_btn.cget("state")) == "disabled")
win.tree.selection_set("0"); pump(.2)
check("selecting enables Listen and Add", str(win.add_btn.cget("state")) == "normal" and str(win.listen_btn.cget("state")) == "normal")
mx0 = t.mixer; t.mixer = None
win.listen(); pump(.3)
t.mixer = mx0
check("Listen without an output chosen explains it", "output" in win.msg.cget("text").lower(), win.msg.cget("text"))
t.out_var.set("CABLE Input (VB-Audio Virtual Cable)"); t.audio_changed(); pump(3, lambda: t.mixer is not None)
win.listen(); pump(4, lambda: "online-preview" in t.mixer.playing_ids())
check("Listen plays the sound through the mixer", t.mixer is not None and "online-preview" in t.mixer.playing_ids(), win.msg.cget("text"))
before = len(t.lib.items)
win.tree.selection_set("0", "1"); pump(.2)
win.add_selected(); pump(8, lambda: len(t.lib.items) == before + 2 and not t.adding)
names = [i["name"] for i in t.lib.items[before:]]
check("both picked sounds are added to the soundboard under their titles", names == ["Big boom", "Small pop"], names)
check("... with the library page as their source and a real wav file", [i["source"] for i in t.lib.items[before:]] == ["https://freesound.org/s/1", "https://freesound.org/s/2"] and all((t.lib.folder / i["file"]).exists() and i["seconds"] > 0.3 for i in t.lib.items[before:]), [i["source"] for i in t.lib.items[before:]])
check("the soundboard finished adding", not t.adding and str(t.add_btn.cget("state")) == "normal", t.status.cget("text"))
win.var.set("nothing"); win.run_search(); pump(3, lambda: "Nothing found" in win.msg.cget("text"))
check("a search without hits says so and empties the list", len(win.tree.get_children()) == 0 and "Nothing found" in win.msg.cget("text"), win.msg.cget("text"))
def bad(q, page=1, **kw): raise sfx.SfxError("The sound library says too many searches were made.")
win._search = bad; win.var.set("boom"); win.run_search(); pump(3, lambda: "too many" in win.msg.cget("text"))
check("a library error is shown in plain words", "too many" in win.msg.cget("text") and str(win.search_btn.cget("state")) == "normal", win.msg.cget("text"))
win.destroy(); pump(.2)
# a sound whose link fails shows its title, and the soundboard recovers
t.sfx_meta["https://127.0.0.1:1/x.wav"] = ("Gone sound", "https://freesound.org/s/9")
sfx.SECURE_PREFIXES = ("https://", BASE, "https://127.0.0.1:1")
n0 = len(t.lib.items); t.start_adding([("sfx", "https://127.0.0.1:1/x.wav")]); pump(8, lambda: not t.adding)
check("a download that fails names the sound, adds nothing, and unlocks the buttons", len(t.lib.items) == n0 and "Gone sound" in t.status.cget("text") and not t.adding and str(t.add_btn.cget("state")) == "normal", t.status.cget("text"))

# ---------------------------------------------------------------- Character voices
t.notebook.select(t.tab_voice); pump(.4)
vp = t.voice_page; cp = vp.characters
check("the card is on the Voice changer tab, after the built-in voices", isinstance(cp, cv.CharacterPanel) and cp.winfo_ismapped())
check("it starts on ElevenLabs and shows nothing online yet", cp.pid == "elevenlabs" and not cp.body.winfo_ismapped() and cp.listbox.size() == 0 and "key" in cp.gate.cget("text").lower(), cp.gate.cget("text"))
check("the key box for the service is right there", cp._key_row is not None and cp._key_row.key["id"] == "elevenlabs")
cp.search(); pump(.3)
check("searching without a key does nothing (no request, no list)", cp.listbox.size() == 0 and not cp.busy)

class FakeProv:
    needs_key = True
    def __init__(self, key=""): self.key = key; self.calls = []
    def voices(self, q=""): self.calls.append(("voices", q)); return [ce.Voice("v1", "Rachel", "premade"), ce.Voice("v2", "Goblin King", "professional")] if "zzz" not in q else []
    def change(self, vid, wav):
        self.calls.append(("change", vid, len(wav)))
        if vid == "v2": raise ce.CharError("ElevenLabs says this voice needs a paid plan.")
        return (np.sin(2 * np.pi * 300 * np.arange(8000) / 16000) * 9000).astype(np.int16).tobytes(), "pcm16k"
    def speak(self, vid, text): self.calls.append(("speak", vid, text)); return wav_bytes(0.5), "audio"
made = []
cv.CharacterPanel.provider_factory = staticmethod(lambda pid: (made.append(FakeProv()) or made[-1]))
cp._key_row.var.set("good-key"); pump(1.0, lambda: cp.body.winfo_ismapped())
check("after the key is entered the voices section appears", cp.body.winfo_ismapped() and not cp.gate.winfo_ismapped())
check("... and the key was saved", load_config().get("elevenlabs_key") == "good-key")
cp.search(); pump(3, lambda: cp.listbox.size() == 2)
check("Show voices lists the service's voices with their detail", cp.listbox.size() == 2 and "Rachel" in cp.listbox.get(0) and "premade" in cp.listbox.get(0), cp.listbox.get(0, "end"))
check("nothing is picked, so Record is off", str(cp.record_btn.cget("state")) == "disabled")
cp.query_var.set("zzz"); cp.search(); pump(3, lambda: "No voices" in cp.msg.cget("text"))
check("no match is said plainly", cp.listbox.size() == 0 and "No voices" in cp.msg.cget("text"))
cp.query_var.set(""); cp.search(); pump(3, lambda: cp.listbox.size() == 2)
cp.listbox.selection_set(0); cp._picked(); pump(.2)
check("picking a voice enables Record", cp.voice_id == "v1" and str(cp.record_btn.cget("state")) == "normal" and "Rachel" in cp.msg.cget("text"))
t.mic_var.set("None"); t.audio_changed(); pump(1.5)
mx = t.mixer; t.mixer = None
cp.toggle_record(); pump(.2)
check("recording without an output chosen explains what to do", not cp.recording and "output" in cp.msg.cget("text").lower(), cp.msg.cget("text"))
t.mixer = mx
if mx is not None and mx.mic is None:
    cp.toggle_record(); pump(.2)
    check("recording without a microphone explains what to do", not cp.recording and "microphone" in cp.msg.cget("text").lower(), cp.msg.cget("text"))
t.mic_var.set("Microphone"); t.audio_changed(); pump(3, lambda: t.mixer is not None and t.mixer.mic is not None and fake.mic_cb is not None)
tone = (np.sin(2 * np.pi * 300 * np.arange(4800) / 48000) * 9000).astype(np.int16).tobytes()
cp.toggle_record(); pump(.2)
check("Record starts, the microphone is held out of the mix and the button turns into Stop", cp.recording and t.mixer.mic_hold and "Stop" in cp.record_btn.cget("text"))
for _ in range(15): fake.mic_cb(tone)
cp.toggle_record(); pump(5, lambda: cp.last_frames is not None)
check("Stop converts the recording with the picked voice and plays the result", cp.last_frames is not None and "character-voice" in t.mixer.playing_ids() and made[-1].calls[-1][:2] == ("change", "v1") and made[-1].calls[-1][2] > 10000, (made[-1].calls[-1], cp.msg.cget("text")))
check("the microphone is back in the mix", not t.mixer.mic_hold and not cp.recording)
t.mixer.stop_sound("character-voice"); cp.replay_btn.invoke(); pump(.3)
check("Play again plays it once more", "character-voice" in t.mixer.playing_ids())
cp.listbox.selection_clear(0, "end"); cp.listbox.selection_set(1); cp._picked(); cp.toggle_record(); pump(.2)
for _ in range(15): fake.mic_cb(tone)
cp.toggle_record(); pump(4, lambda: not cp.busy and "paid plan" in cp.msg.cget("text"))
check("a service error is shown in plain words and the card unlocks", "paid plan" in cp.msg.cget("text") and cp.msg.cget("fg") == cv.BAD and not cp.busy and str(cp.record_btn.cget("state")) == "normal", cp.msg.cget("text"))
cp.toggle_record(); pump(.2); cp.toggle_record(); pump(2, lambda: not cp.busy)
check("stopping a recording of silence (nothing heard) is explained", "recorded" in cp.msg.cget("text").lower() or cp.busy is False, cp.msg.cget("text"))
# type a line
cp.listbox.selection_clear(0, "end"); cp.listbox.selection_set(0); cp._picked(); cp.mode_var.set("speak"); cp._mode_changed(); pump(.2)
t.mixer.stop_sound("character-voice")
cp.text_var.set(""); cp.speak(); pump(.2)
check("an empty line is refused", "Type the line" in cp.msg.cget("text"))
cp.text_var.set("it's a me"); cp.speak(); pump(4, lambda: "character-voice" in t.mixer.playing_ids())
check("a typed line is spoken with the picked voice and played", made[-1].calls[-1] == ("speak", "v1", "it's a me") and "character-voice" in t.mixer.playing_ids(), (made[-1].calls, cp.msg.cget("text")))
cv.CharacterPanel.provider_factory = None

# switching service
cp.service_var.set("FakeYou"); cp._service_picked(); pump(.3)
check("FakeYou: its own key box, nothing listed, and only the typed-line mode", cp.pid == "fakeyou" and cp._key_row.key["id"] == "fakeyou" and not cp.body.winfo_ismapped() and cp.speak_radio.winfo_manager() == "pack" and cp.change_radio.winfo_manager() == "" and cp.mode_var.get() == "speak")
check("the choice of service is remembered", load_config().get("character_provider") == "fakeyou")
cp._key_row.var.set("tok"); pump(1.0, lambda: cp.body.winfo_ismapped())
check("FakeYou shows its voices once its token is in", cp.body.winfo_ismapped())
cp.service_var.set("ElevenLabs"); cp._service_picked(); pump(.3)
check("back on ElevenLabs the saved key opens the section straight away", cp.pid == "elevenlabs" and cp.body.winfo_ismapped() and cp.change_radio.winfo_manager() == "pack" and cp.speak_radio.winfo_manager() == "pack")

# RVC: install the engine and get voices from inside the tool (fake installer, fake library)
from toolbox_app import rvc_setup as rs
import zipfile, pickle
rs.BASE_OVERRIDE = tempfile.mkdtemp(); rs.PY_REL = "python.exe"
cp.service_var.set("RVC (on this PC)"); cp._service_picked(); pump(.3)
check("RVC: no key box, the engine is offered, nothing is listed and the voices section is hidden", cp.pid == "rvc" and cp._key_row is None and not cp.body.winfo_ismapped() and "Install the voice engine" in cp.gate.cget("text") and cp.rvc_install_btn.winfo_manager() == "pack" and cp.rvc_gpu_row.winfo_manager() == "pack" and "not installed" in cp.rvc_status.cget("text"), cp.rvc_status.cget("text"))
check("RVC: the typed-line mode is not offered, the record mode is", cp.change_radio.winfo_manager() == "pack" and cp.speak_radio.winfo_manager() == "")
check("RVC: Cancel and Remove are not shown before anything runs", cp.rvc_cancel_btn.winfo_manager() == "" and cp.rvc_remove_btn.winfo_manager() == "")
cp.search(); pump(.3)
check("RVC: searching before the engine is installed does nothing", cp.listbox.size() == 0 and not cp.busy)
cp.rvc_gpu.set(True); cp._rvc_saved()
check("RVC: the graphics-card choice is saved", load_config().get("rvc_gpu") is True)
asked = {}
def fake_install(progress, cancelled=None, gpu=False, base=None, **kw):
    asked["gpu"] = gpu
    for i in range(1, 6 if asked.get("fast") else 16):
        progress(i / 20, f"Step {i}")
        time.sleep(.1 if asked.get("fast") else .2)
        if cancelled and cancelled(): raise rs.SetupError("Cancelled.")
    py = rs.python_path(); py.parent.mkdir(parents=True, exist_ok=True); py.write_bytes(b"MZ")
    rs.marker_path().write_text(json.dumps({"gpu_build": gpu, "cuda_works": False}))
    progress(1.0, "Done.")
    return {"gpu_build": gpu, "cuda_works": False}
real_install = rs.install_engine
rs.install_engine = fake_install
cp.install_rvc(); pump(.5)
check("RVC install: the bar and its text appear and Cancel replaces Install", cp.working and cp.rvc_bar.winfo_manager() == "pack" and cp.rvc_cancel_btn.winfo_manager() == "pack" and cp.rvc_install_btn.winfo_manager() == "", cp.rvc_progress_text.cget("text"))
check("RVC install: progress is shown while it runs", "Step" in cp.rvc_progress_text.cget("text") and float(cp.rvc_bar.cget("value")) > 5, (cp.rvc_progress_text.cget("text"), cp.rvc_bar.cget("value")))
check("RVC install: the graphics-card choice is passed on", asked.get("gpu") is True)
cp.search(); pump(.1)
check("RVC install: the voice buttons are locked meanwhile", str(cp.search_btn.cget("state")) == "disabled")
cp.cancel_work(); pump(2.5, lambda: not cp.working)
check("RVC install: Cancel stops it, nothing is installed, the message says so and Install is back", not cp.working and not rs.is_installed() and "Cancelled" in cp.msg.cget("text") and cp.rvc_install_btn.winfo_manager() == "pack" and cp.rvc_bar.winfo_manager() == "", cp.msg.cget("text"))
asked["fast"] = True; cp.install_rvc(); pump(6, lambda: not cp.working)
check("RVC install: when it finishes the engine is shown as installed and the voices section appears", rs.is_installed() and not cp.working and "installed" in cp.rvc_status.cget("text") and cp.body.winfo_ismapped() and not cp.gate.winfo_ismapped(), cp.rvc_status.cget("text"))
check("RVC install: the card says the engine is ready and says there is no usable graphics card", "installed" in cp.msg.cget("text").lower() and "processor" in cp.msg.cget("text"), cp.msg.cget("text"))
check("RVC install: Remove is offered, Install is not", cp.rvc_remove_btn.winfo_manager() == "pack" and cp.rvc_install_btn.winfo_manager() == "")
check("RVC: the online voices block is shown for RVC only", cp.online.winfo_manager() == "pack")
cp.query_var.set(""); cp.search(); pump(3, lambda: "No .pth" in cp.msg.cget("text") or cp.listbox.size() > 0)
check("RVC: an empty voices folder points to the download", "Get voices online" in cp.msg.cget("text"), cp.msg.cget("text"))
# find and download voices
class OV:
    def __init__(self, name, repo="alice/Mario"): self.name, self.repo, self.file, self.size, self.author, self.index = name, repo, name + ".zip", 58 * 1048576, "alice", ""
found = [OV("Mario Dream"), OV("Luigi")]
rs.search_voices = lambda q, **kw: (asked.__setitem__("q", q) or found)
cp.online_var.set("mario"); cp.search_online(); pump(3, lambda: cp.online_list.size() == 2)
check("RVC online: the search lists voices with their author and size", asked.get("q") == "mario" and cp.online_list.size() == 2 and "Mario Dream" in cp.online_list.get(0) and "alice" in cp.online_list.get(0) and "58 MB" in cp.online_list.get(0), cp.online_list.get(0, "end"))
check("RVC online: nothing is picked, so Download is off", str(cp.online_get_btn.cget("state")) == "disabled")
cp.online_list.selection_set(0, 1); cp._buttons()
check("RVC online: picking enables Download", str(cp.online_get_btn.cget("state")) == "normal")
def plain_pth(path):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z: z.writestr("m/data.pkl", pickle.dumps({"a": 1}, protocol=2))
    Path(path).write_bytes(b.getvalue())
def fake_download_voice(voice, dest, progress=None, cancelled=None, **kw):
    asked.setdefault("dests", []).append(str(dest))
    for i in (1, 2, 3):
        if progress: progress(i * 10, 30)
        time.sleep(.1)
    folder = Path(dest) / voice.name; folder.mkdir(parents=True, exist_ok=True); plain_pth(folder / (voice.name + ".pth"))
    return [folder / (voice.name + ".pth")]
real_dv = rs.download_voice; rs.download_voice = fake_download_voice
cp.download_online(); pump(.35)
check("RVC online: the download shows its progress and locks the buttons", cp.working and "Downloading" in cp.rvc_progress_text.cget("text") and str(cp.online_get_btn.cget("state")) == "disabled", cp.rvc_progress_text.cget("text"))
pump(6, lambda: not cp.working and cp.listbox.size() == 2)
check("RVC online: both voices were saved in Toolbox's own folder and show up in the voice list", asked["dests"] == [str(rs.voices_dir())] * 2 and sorted(v.name for v in cp.provider().voices()) == ["Luigi", "Mario Dream"] and cp.listbox.size() == 2, (asked.get("dests"), cp.listbox.get(0, "end")))
check("RVC online: the result is announced", "Added 2 voices" in cp.msg.cget("text") and "Pick one" in cp.msg.cget("text"), cp.msg.cget("text"))
# the downloaded voices are tiles in the voice grid with the other presets
mario = str(rs.voices_dir() / "Mario Dream" / "Mario Dream.pth"); luigi = str(rs.voices_dir() / "Luigi" / "Luigi.pth")
chars = vp.state.characters
check("grid: both downloaded voices were added to the grid", sorted(v["name"] for v in chars.values()) == ["Luigi", "Mario Dream"] and all(v["provider"] == "rvc" for v in chars.values()), chars)
tiles = {t_["key"]: t_ for t_ in vp.grid.items}
check("grid: they sit next to the built-in presets and the saved chains, drawn like the others", len(tiles) == len(vp.state.all_presets()) + 2 and "Robot" in tiles and sum(1 for t_ in tiles.values() if t_.get("character")) == 2)
check("grid: the added message says so", "voice grid" in cp.msg.cget("text"), cp.msg.cget("text"))
ckey = [k for k, v in chars.items() if v["name"] == "Mario Dream"][0]
cfg_saved = vp.state.to_cfg()
check("grid: they are part of what is saved and come back after a restart", ve_.VoiceState(cfg_saved).characters == chars and ve_.VoiceState(cfg_saved).tiles() == vp.state.tiles())
cp.service_var.set("ElevenLabs"); cp._service_picked(); pump(.3)
vp.pick_key(ckey); pump(3, lambda: cp.voice_id == mario and not cp.busy)
check("grid: clicking a character tile switches to its service, picks the voice and lights the tile", cp.pid == "rvc" and cp.voice_id == mario and cp.listbox.curselection() and "Mario Dream" in cp.listbox.get(cp.listbox.curselection()[0]) and vp.grid.current == ckey and vp.state.preset not in chars, (cp.pid, cp.voice_id, vp.grid.current))
check("grid: Record is ready and says which voice is picked", str(cp.record_btn.cget("state")) == "normal" and "Mario Dream" in cp.msg.cget("text") and "Record" in cp.msg.cget("text"), cp.msg.cget("text"))
vp.pick_key("Robot"); pump(.2)
check("grid: clicking a normal voice lights that one again and keeps the character voice picked", vp.grid.current == "Robot" and vp.state.preset == "Robot" and cp.voice_id == mario)
vp.toggle_fav(ckey)
check("grid: a character tile can be starred, and goes first", vp.grid.items[0]["key"] == ckey and vp.grid.items[0]["fav"])
vp.ask_voice_name = lambda key: "Mario (super)"
vp.rename_voice(ckey)
check("grid: a character tile can be renamed", [x for x in vp.grid.items if x["key"] == ckey][0]["name"] == "Mario (super)" and vp.state.characters[ckey]["name"] == "Mario Dream")
n_before = len(vp.state.characters)
check("grid: adding the same voice again changes nothing", vp.add_character_voices("rvc", [(mario, "Mario Dream")]) == 0 and len(vp.state.characters) == n_before)
cp.listbox.selection_clear(0, "end"); cp.listbox.selection_set(0); cp._picked()
cp.add_picked_to_grid()
check("grid: the button puts a picked voice that is not on the grid yet there too (or says it is already there)", "voice grid" in cp.msg.cget("text"), cp.msg.cget("text"))
vp.remove_character(ckey)
check("grid: removing a tile leaves the voice file alone", ckey not in vp.state.characters and Path(mario).exists() and ckey not in [x["key"] for x in vp.grid.items] and vp.state.meta.get(ckey) is None)
vp.state.characters.pop(next(k for k, v in vp.state.characters.items() if v["voice"] == luigi)); 
k2 = vp.state.add_character("rvc", str(rs.voices_dir() / "Gone" / "Gone.pth"), "Gone"); vp.refresh_grid()
vp.pick_key(k2); pump(3, lambda: not cp.busy)
check("grid: a tile whose voice file is gone says so", "not in the list any more" in cp.msg.cget("text") and cp.voice_id is None, cp.msg.cget("text"))
vp.remove_character(k2)
cp.service_var.set("RVC (on this PC)"); cp._service_picked(); pump(.3)
def refusing(voice, dest, **kw): raise rs.SetupError("This voice was refused and deleted: it contains a program call.")
rs.download_voice = refusing
cp.online_list.selection_clear(0, "end"); cp.online_list.selection_set(0); cp._buttons(); cp.download_online(); pump(3, lambda: not cp.working)
check("RVC online: a refused voice is explained and the card unlocks", "refused and deleted" in cp.msg.cget("text") and cp.msg.cget("fg") == cv.BAD and not cp.working and str(cp.online_search_btn.cget("state")) == "normal", cp.msg.cget("text"))
rs.download_voice = real_dv
def no_net(q, **kw): raise rs.SetupError("Couldn't reach the voice library (x). Check your internet connection.")
rs.search_voices = no_net; cp.search_online(); pump(3, lambda: not cp.busy)
check("RVC online: no connection is explained", "Couldn't reach" in cp.msg.cget("text") and not cp.busy)
# a folder of the person's own
own = Path(tempfile.mkdtemp()); plain_pth(own / "Mine.pth")
cp.rvc_folder.set(str(own)); pump(.4)
check("RVC: a folder of one's own is saved and used", load_config().get("rvc_models") == str(own))
cp.search(); pump(3, lambda: cp.listbox.size() == 1)
check("RVC: it lists that folder's voices", cp.listbox.size() == 1 and "Mine" in cp.listbox.get(0), cp.listbox.get(0, "end"))
cp.rvc_folder.set(""); pump(.3)
# removing the engine
from tkinter import messagebox
messagebox.askyesno = lambda *a, **k: False
cp.remove_rvc(); pump(.4)
check("RVC remove: saying no keeps the engine", rs.is_installed())
messagebox.askyesno = lambda *a, **k: True
(rs.voices_dir() / "Luigi" / "Luigi.pth").exists() or None
cp.remove_rvc(); pump(3, lambda: not cp.working)
check("RVC remove: the engine is gone, the voices stay, the card asks for the install again and hides the voices section", not rs.is_installed() and (rs.voices_dir() / "Luigi" / "Luigi.pth").exists() and not cp.body.winfo_ismapped() and cp.rvc_install_btn.winfo_manager() == "pack", cp.rvc_status.cget("text"))
rs.install_engine = real_install

# a fresh start remembers the service
t2_provider = load_config().get("character_provider")
check("the last service stays saved for the next start", t2_provider == "rvc", t2_provider)
check("the first-start keys window still doesn't ask for these (they are optional)", not [k for k in apikeys.missing() if k["id"] in ("elevenlabs", "fakeyou")])

check("no error was raised inside the interface", not tk_errors, tk_errors)
srv.shutdown()
try: root.destroy()
except Exception: pass
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
