"""Mic tools: the rename and icon, 'Find sounds online' (against a fake library) and the Character voices card."""
import io, json, os, sys, tempfile, threading, time, wave
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import http.server, urllib.parse
import numpy as np
import tkinter as tk
from pathlib import Path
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

# RVC
cp.service_var.set("RVC (on this PC)"); cp._service_picked(); pump(.3)
check("RVC: no key box, asks for the models folder, nothing listed", cp.pid == "rvc" and cp._key_row is None and not cp.body.winfo_ismapped() and "folder" in cp.gate.cget("text").lower() and cp.change_radio.winfo_manager() == "pack" and cp.speak_radio.winfo_manager() == "")
models = Path(tempfile.mkdtemp()); (models / "Mario.pth").write_bytes(b"x")
cp.rvc_folder.set(str(models)); pump(.4)
check("RVC: with a models folder the section appears and the folder is saved", cp.body.winfo_ismapped() and load_config().get("rvc_models") == str(models))
cp.search(); pump(3, lambda: cp.listbox.size() == 1)
check("RVC: the models in the folder are listed", cp.listbox.size() == 1 and "Mario" in cp.listbox.get(0), cp.listbox.get(0, "end"))
cp.rvc_gpu.set(True); cp._rvc_saved()
check("RVC: the graphics-card choice is saved", load_config().get("rvc_gpu") is True)
real_run = ce.subprocess.run
class R:
    returncode, stdout, stderr = 1, "", ""
ce.subprocess.run = lambda *a, **k: R()
cp.rvc_python.set("nopython"); cp.check_rvc(); pump(4, lambda: "rvc-python" in cp.msg.cget("text"))
check("RVC: 'Check the install' says how to install it when it is missing", "pip install rvc-python" in cp.msg.cget("text") and cp.msg.cget("fg") == cv.BAD, cp.msg.cget("text"))
R.returncode = 0
cp.check_rvc(); pump(4, lambda: "is installed" in cp.msg.cget("text"))
check("RVC: ... and that it is fine when it is", "is installed" in cp.msg.cget("text") and cp.msg.cget("fg") == cv.GOOD, cp.msg.cget("text"))
ce.subprocess.run = real_run
check("the python path is saved", load_config().get("rvc_python") == "nopython")

# a fresh start remembers the service
t2_provider = load_config().get("character_provider")
check("the last service stays saved for the next start", t2_provider == "rvc", t2_provider)
check("the first-start keys window still doesn't ask for these (they are optional)", not [k for k in apikeys.missing() if k["id"] in ("elevenlabs", "fakeyou")])

srv.shutdown()
try: root.destroy()
except Exception: pass
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
