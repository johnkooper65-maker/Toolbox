"""Character voices (engine) and the online sound search (engine), against local fake servers. No real service is contacted."""
import io, json, os, sys, tempfile, threading, time, wave
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import http.server, subprocess, urllib.parse
from pathlib import Path
import numpy as np
from toolbox_app import character_engine as ce, sfx_engine as sfx, soundboard_engine as se, audio_engine as ae

fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)

def wav_bytes(seconds=0.6, rate=22050, ch=1, freq=440):
    t = np.arange(int(rate * seconds)); s = (np.sin(2 * np.pi * freq * t / rate) * 12000).astype(np.int16)
    if ch == 2: s = np.repeat(s[:, None], 2, axis=1)
    b = io.BytesIO()
    with wave.open(b, "wb") as w: w.setnchannels(ch); w.setsampwidth(2); w.setframerate(rate); w.writeframes(s.tobytes())
    return b.getvalue()
def pcm16k(seconds=0.5):
    t = np.arange(int(16000 * seconds)); return (np.sin(2 * np.pi * 300 * t / 16000) * 9000).astype(np.int16).tobytes()

S = {"seen": [], "pcm": True, "polls": 0, "tts_429": False}
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body=b"", ctype="application/json"):
        if isinstance(body, (dict, list)): body = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = urllib.parse.parse_qs(u.query)
        S["seen"].append(("GET", u.path, {k.lower(): v for k, v in self.headers.items()}))
        if u.path == "/v2/voices":
            if self.headers.get("xi-api-key") != "good": return self.send(401, {"detail": {"status": "invalid_api_key"}})
            word = (q.get("search") or [""])[0].lower()
            vs = [{"voice_id": "v1", "name": "Rachel", "category": "premade", "labels": {"accent": "american", "gender": "female"}},
                  {"voice_id": "v2", "name": "Goblin King", "category": "professional", "labels": {}}]
            return self.send(200, {"voices": [v for v in vs if word in v["name"].lower()], "has_more": False})
        if u.path == "/tts/list":
            return self.send(200, {"success": True, "models": [
                {"model_token": "TM:a", "title": "Mario", "creator_display_name": "bob", "ietf_language_tag": "en", "user_ratings": {"positive_count": 5}},
                {"model_token": "TM:b", "title": "Mario Kart announcer", "creator_username": "al", "ietf_language_tag": "en", "user_ratings": {"positive_count": 50}},
                {"model_token": "TM:c", "title": "Glados", "creator_username": "x", "ietf_language_tag": "en", "user_ratings": {"positive_count": 1}}]})
        if u.path.startswith("/tts/job/"):
            S["polls"] += 1
            if S["polls"] < 3: return self.send(200, {"success": True, "state": {"status": "started"}})
            return self.send(200, {"success": True, "state": {"status": "complete_success", "maybe_public_bucket_wav_audio_path": "/audio/x.wav"}})
        if u.path == "/audio/x.wav": return self.send(200, wav_bytes(), "audio/wav")
        if u.path == "/sfx/boom.mp3" or u.path == "/sfx/boom.wav": return self.send(200, wav_bytes(1.0), "audio/wav")
        if u.path == "/sfx/tiny.mp3": return self.send(200, b"x" * 10, "audio/mpeg")
        if u.path == "/v1/audio/":
            S["last_q"] = q
            if (q.get("q") or [""])[0] == "limit": return self.send(429, {})
            base = f"http://127.0.0.1:{PORT}"
            return self.send(200, {"result_count": 41, "results": [
                {"id": "a1", "title": "Big boom", "creator": "joe", "license": "by", "license_version": "4.0", "duration": 2500, "url": base + "/sfx/boom.wav", "foreign_landing_url": "https://freesound.org/s/1", "filetype": "wav", "attribution": "Big boom by joe"},
                {"id": "a2", "title": "Insecure", "url": "http://evil.example/x.mp3", "license": "cc0", "duration": 100},
                {"id": "a3", "title": "Mature", "url": base + "/sfx/boom.wav", "mature": True},
                {"id": "a4", "title": "Zero", "license": "cc0", "url": base + "/sfx/boom.wav"}]})
        self.send(404, {})
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0); body = self.rfile.read(n); u = urllib.parse.urlparse(self.path); q = urllib.parse.parse_qs(u.query)
        S["seen"].append(("POST", u.path, {k.lower(): v for k, v in self.headers.items()}, body, q))
        if u.path.startswith(("/v1/voice-changer/", "/v1/text-to-speech/")):
            if self.headers.get("xi-api-key") != "good": return self.send(401, {"detail": {"status": "invalid_api_key"}})
            vid = u.path.rsplit("/", 1)[1]
            if vid == "paid": return self.send(402, {"detail": {"status": "payment_required", "message": "needs a paid plan"}})
            if q.get("output_format") == ["pcm_16000"]:
                if S["pcm"]: return self.send(200, pcm16k(), "application/octet-stream")
                return self.send(400, {"detail": "no pcm"})
            return self.send(200, wav_bytes(), "audio/wav")
        if u.path == "/tts/inference":
            if S["tts_429"]: return self.send(200, {"success": False, "inference_job_token": "synthetic_too_many_requests"})
            return self.send(200, {"success": True, "inference_job_token": "JTINF:1"})
        self.send(404, {})

srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler); PORT = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{PORT}"
ce.ElevenLabs.BASE = BASE; ce.FakeYou.BASE = BASE; ce.FakeYou.AUDIO_BASE = BASE; ce.FakeYou.POLL_EVERY = 0.01
sfx.SECURE_PREFIXES = ("https://", BASE)

# ---------------------------------------------------------------- audio helpers
frames = (np.sin(2 * np.pi * 300 * np.arange(48000) / 48000)[:, None] * 8000).astype(np.int16).repeat(2, axis=1)
w = ce.frames_to_wav16k(frames)
with wave.open(io.BytesIO(w)) as r:
    check("a recording becomes a mono 16 kHz wav", (r.getnchannels(), r.getframerate(), r.getsampwidth()) == (1, 16000, 2) and abs(r.getnframes() - 16000) < 50, (r.getnchannels(), r.getframerate(), r.getnframes()))
try: ce.frames_to_wav16k(np.zeros((100, 2), dtype=np.int16)); ok = False
except ce.CharError as e: ok = "recorded" in str(e)
check("a recording that is too short is refused in plain words", ok)
f = ce.decode_reply(pcm16k(0.5), "pcm16k")
check("raw 16 kHz mono comes back as 48 kHz stereo", f.shape[1] == 2 and abs(len(f) - 24000) < 100 and int(np.abs(f).max()) > 3000, f.shape)
f = ce.decode_reply(wav_bytes(0.5, 22050, 1), "audio")
check("a mono 22 kHz wav is converted to 48 kHz stereo", f.shape[1] == 2 and abs(len(f) - 24000) < 100, f.shape)
f = ce.decode_reply(wav_bytes(0.5, 44100, 2), "audio")
check("a stereo 44.1 kHz wav too", abs(len(f) - 24000) < 100, f.shape)
calls = []
def fake_ff(src, dst): calls.append(Path(src).suffix); Path(dst).write_bytes(wav_bytes(0.4, 24000))
f = ce.decode_reply(b"ID3\x03\x00fakemp3", "audio", fake_ff)
check("anything that is not a wav goes through ffmpeg (mp3)", calls == [".mp3"] and len(f) > 15000, calls)
for bad in (b"", ):
    try: ce.decode_reply(bad); ok = False
    except ce.CharError: ok = True
    check("an empty reply is an error", ok)
def boom(src, dst): raise RuntimeError("no ffmpeg")
try: ce.decode_reply(b"ID3junk", "audio", boom); ok = False
except ce.CharError as e: ok = "could not be read" in str(e)
check("a sound ffmpeg can't read is explained", ok)

# ---------------------------------------------------------------- ElevenLabs
try: ce.ElevenLabs("bad").voices(); ok = False
except ce.CharError as e: ok = "didn't accept that key" in str(e)
check("ElevenLabs: a wrong key is explained", ok)
el = ce.ElevenLabs("good")
vs = el.voices()
check("ElevenLabs: voices listed with detail", [v.name for v in vs] == ["Rachel", "Goblin King"] and "american" in vs[0].detail and vs[0].id == "v1", vs)
check("ElevenLabs: search words go to the service", [v.name for v in el.voices("goblin")] == ["Goblin King"])
check("ElevenLabs: the key travels in the xi-api-key header", any(s[0] == "GET" and s[2].get("xi-api-key") == "good" for s in S["seen"]))
S["seen"].clear()
data, kind = el.change("v1", w)
post = [s for s in S["seen"] if s[0] == "POST"][0]
check("ElevenLabs change: PCM asked for first and returned as pcm16k", kind == "pcm16k" and post[4].get("output_format") == ["pcm_16000"], (kind, post[4]))
check("ElevenLabs change: audio and the speech-to-speech model are in the upload", b'name="audio"' in post[3] and b"eleven_multilingual_sts_v2" in post[3] and post[2]["content-type"].startswith("multipart/form-data"))
S["pcm"] = False; S["seen"].clear()
data, kind = el.change("v1", w)
check("ElevenLabs change: when PCM is refused it asks again for the default and the wav is read", kind == "audio" and len(S["seen"]) == 2 and len(ce.decode_reply(data, kind)) > 5000, (kind, len(S["seen"])))
S["pcm"] = True
data, kind = el.speak("v1", "hello there " * 40)
txt = json.loads([s for s in S["seen"] if s[0] == "POST"][-1][3])
check("ElevenLabs speak: text is cut to the limit and sent as JSON", kind == "pcm16k" and len(txt["text"]) == ce.MAX_TEXT and txt["model_id"] == ce.ElevenLabs.TTS_MODEL, (kind, len(txt["text"])))
try: el.change("paid", w); ok = False
except ce.CharError as e: ok = "paid plan" in str(e)
check("ElevenLabs: a paid-plan voice is explained", ok)
try: ce.ElevenLabs("bad").change("v1", w); ok = False
except ce.CharError as e: ok = "key" in str(e)
check("ElevenLabs change with a wrong key is explained", ok)
ce.ElevenLabs.BASE = "http://127.0.0.1:1"
try: ce.ElevenLabs("good").voices(); ok = False
except ce.CharError as e: ok = "Couldn't reach" in str(e)
check("no connection: said plainly", ok)
ce.ElevenLabs.BASE = BASE

# ---------------------------------------------------------------- FakeYou
fy = ce.FakeYou("tok")
vs = fy.voices()
check("FakeYou: voices listed, best rated first", [v.name for v in vs] == ["Mario Kart announcer", "Mario", "Glados"], [v.name for v in vs])
check("FakeYou: a search keeps only matching titles", [v.name for v in fy.voices("mario")] == ["Mario Kart announcer", "Mario"] and [v.name for v in fy.voices("kart mario")] == ["Mario Kart announcer"])
S["seen"].clear()
data, kind = fy.speak("TM:a", "it's me")
check("FakeYou speak: waits for the job, downloads the wav", kind == "audio" and len(ce.decode_reply(data, kind)) > 5000 and S["polls"] >= 3, S["polls"])
check("FakeYou: the token is sent as a bearer", any(s[0] == "POST" and s[2].get("authorization") == "Bearer tok" for s in S["seen"]))
S["tts_429"] = True
try: fy.speak("TM:a", "x"); ok = False
except ce.CharError as e: ok = "too many requests" in str(e) and "token" in str(e)
check("FakeYou: being throttled says what to do", ok)
S["tts_429"] = False

# ---------------------------------------------------------------- RVC (subprocess replaced)
import zipfile, pickle
from toolbox_app import rvc_setup as rs
rs.BASE_OVERRIDE = tempfile.mkdtemp()
def ckpt_bytes(obj=None, raw=None):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z: z.writestr("m/data.pkl", raw if raw is not None else pickle.dumps(obj or {"a": 1}, protocol=2))
    return b.getvalue()
class Evil:
    def __reduce__(self): return (os.system, ("echo x",))
models = Path(tempfile.mkdtemp()); (models / "Mario").mkdir()
(models / "Mario" / "Mario.pth").write_bytes(ckpt_bytes()); (models / "Mario" / "added_Mario_v2.index").write_bytes(b"y"); (models / "Solo.pth").write_bytes(ckpt_bytes()); (models / "Bad.pth").write_bytes(ckpt_bytes(Evil()))
rv = ce.Rvc(models, "fakepython", use_gpu=False)
vs = rv.voices()
check("RVC: the .pth files are listed, an index is noted", [v.name for v in vs] == ["Bad", "Mario", "Solo"] and next(v for v in vs if v.name == "Mario").detail == "Mario, with index" and next(v for v in vs if v.name == "Solo").detail == "", vs)
check("RVC: a search narrows the models", [v.name for v in rv.voices("solo")] == ["Solo"])
try: ce.Rvc(models / "nope", "p").voices(); ok = False
except ce.CharError as e: ok = "does not exist" in str(e)
check("RVC: a missing folder is explained", ok)
empty = Path(tempfile.mkdtemp())
try: ce.Rvc(empty, "p").voices(); ok = False
except ce.CharError as e: ok = "No .pth" in str(e) and "Get voices online" in str(e)
check("RVC: a folder without models points to the download", ok)
default = ce.Rvc("", "p")
check("RVC: with no folder given Toolbox's own voices folder is used (and created)", default.models_dir == str(rs.voices_dir()) and not default.models_dir == "")
try: default.voices()
except ce.CharError: pass
check("... it exists afterwards", rs.voices_dir().is_dir())
mario = next(v for v in vs if v.name == "Mario").id
cmd = rv.command(mario, "in.wav", "out.wav")
check("RVC: command line runs the engine's runner with the model, the index, the input, the output and the processor",
      cmd[0] == "fakepython" and cmd[1] == str(rs.runner_path()) and cmd[cmd.index("--model") + 1] == mario and cmd[cmd.index("--device") + 1] == "cpu"
      and "--index" in cmd and cmd[cmd.index("--input") + 1] == "in.wav" and cmd[cmd.index("--output") + 1] == "out.wav" and cmd[cmd.index("--rmvpe") + 1] == str(rs.rmvpe_path()), cmd)
solo = next(v for v in vs if v.name == "Solo").id
check("RVC: a model without an index is run without one", "--index" not in rv.command(solo, "i", "o"))
check("RVC: a custom Python with the graphics card asks for cuda, the engine's own only when CUDA works",
      ce.Rvc(models, "p", True).command(solo, "i", "o")[ce.Rvc(models, "p", True).command(solo, "i", "o").index("--device") + 1] == "cuda"
      and ce.Rvc(models, "", True).device() == "cpu")
real_run = subprocess.run; state = {"import_ok": True, "rc": 0, "calls": []}
class R:
    def __init__(self, rc=0, out="", err=""): self.returncode, self.stdout, self.stderr = rc, out, err
def fake_run(cmd, **kw):
    state["calls"].append((cmd, kw))
    if "-c" in cmd: return R(0 if state["import_ok"] else 1)
    dst = Path(cmd[cmd.index("--output") + 1])
    if state["rc"] == 0: dst.write_bytes(wav_bytes(0.5, 40000))
    return R(state["rc"], "", "Traceback...\nValueError: model is broken")
ce.subprocess.run = fake_run
check("RVC: check_install is silent when the engine imports", rv.check_install() == "")
data, kind = rv.change(mario, w)
call = state["calls"][-1]
check("RVC change: the converted wav comes back", kind == "audio" and len(ce.decode_reply(data, kind)) > 10000)
check("RVC change: it runs in the engine's folder with the engine's private environment, and the runner exists", call[1]["cwd"] == str(rs.base_dir()) and call[1]["env"]["HF_HOME"] == str(rs.base_dir() / "hf") and rs.runner_path().is_file())
n = len(state["calls"])
try: rv.change(str(models / "Bad.pth"), w); ok = False
except ce.CharError as e: ok = "not used" in str(e) and "program call" in str(e)
check("RVC change: a voice file that fails the safety check is refused before anything is started", ok and len(state["calls"]) == n)
state["rc"] = 1
try: rv.change(mario, w); ok = False
except ce.CharError as e: ok = "model is broken" in str(e)
check("RVC change: a failure shows its last line", ok)
state["rc"] = 0; state["import_ok"] = False
try: rv.change(mario, w); ok = False
except ce.CharError as e: ok = "Install the voice engine" in str(e)
check("RVC: a damaged engine says to install it again", ok)
no_py = ce.Rvc(models, "", False); no_py.python = ""
check("RVC: no engine at all says to install it", "not installed" in no_py.check_install() and "Install the voice engine" in no_py.check_install())
try: rv.change(str(models / "gone.pth"), w); ok = False
except ce.CharError as e: ok = "gone" in str(e)
check("RVC: a deleted model is explained", ok)
ce.subprocess.run = real_run
check("providers: three, ElevenLabs first, unknown ids fall back to it", [c.id for c in ce.PROVIDERS] == ["elevenlabs", "fakeyou", "rvc"] and ce.provider_class("zzz") is ce.ElevenLabs and ce.provider_class("rvc") is ce.Rvc)
check("providers: online ones need a key, RVC doesn't", ce.ElevenLabs.needs_key and ce.FakeYou.needs_key and not ce.Rvc.needs_key)
from toolbox_app import apikeys
check("both online providers have an entry in the key list", {k["id"] for k in apikeys.KEYS} >= {"elevenlabs", "fakeyou"} and ce.ElevenLabs.key_id == "elevenlabs" and ce.FakeYou.key_id == "fakeyou")
check("their keys are optional (the first-start window doesn't nag) and secret", all(k.get("optional") and k["secret"] for k in apikeys.KEYS if k["id"] in ("elevenlabs", "fakeyou")))

# ---------------------------------------------------------------- the mixer capture
class H:
    def write(self, b): pass
    def close(self): pass
class B:
    def open_playback(self, d, f): return H()
    def open_capture(self, d, cb, f): self.cb = cb; return H()
cable = ae.Device(1, "CABLE Input (VB-Audio Virtual Cable)", 2, 48000); mic = ae.Device(3, "Microphone", 1, 48000)
b = B(); m = se.Mixer(b, cable, mic=mic); m.start()
tone = (np.sin(2 * np.pi * 300 * np.arange(4800) / 48000) * 9000).astype(np.int16).tobytes()
m.begin_capture(); check("capture holds the microphone out of the mix", m.mic_hold)
for _ in range(10): b.cb(tone)
got = m.end_capture()
check("capture returns what the microphone heard as 48 kHz stereo", got.ndim == 2 and got.shape[1] == 2 and abs(len(got) - 48000) < 400 and int(np.abs(got).max()) > 5000, got.shape)
check("... and the microphone goes back into the mix", not m.mic_hold and m._cap is None)
check("ending twice is harmless", len(m.end_capture()) == 0)
m.begin_capture()
for _ in range(700): b.cb(tone)
got = m.end_capture()
check("a recording is capped (about a minute)", len(got) * 4 <= m.CAPTURE_LIMIT + 4800 * 4, len(got))
m.stop()

# ---------------------------------------------------------------- the sound search
AB = BASE + "/v1/audio/"
sounds, total = sfx.search("boom", base=AB)
check("sfx: only secure, not-mature sounds are kept, total is the library's", [s.id for s in sounds] == ["a1", "a4"] and total == 41, ([s.id for s in sounds], total))
s0 = sounds[0]
check("sfx: title, creator, license, length and landing page are read", (s0.title, s0.creator, s0.license, s0.seconds, s0.landing) == ("Big boom", "joe", "CC BY 4.0", 2.5, "https://freesound.org/s/1"), s0)
check("sfx: a CC0 sound with no creator", sounds[1].license == "CC0" and sounds[1].creator == "unknown" and sounds[1].seconds == 0.0, sounds[1])
check("sfx: mature content is off and only the sound-effect collection is searched", S["last_q"].get("mature") == ["false"] and S["last_q"].get("source") == ["freesound"] and "category" not in S["last_q"], S["last_q"])
try: sfx.search("   ", base=AB); ok = False
except sfx.SfxError as e: ok = "Type what" in str(e)
check("sfx: an empty search is explained", ok)
try: sfx.search("limit", base=AB); ok = False
except sfx.SfxError as e: ok = "too many" in str(e)
check("sfx: being rate limited is explained", ok)
try: sfx.search("x", base="http://127.0.0.1:1/"); ok = False
except sfx.SfxError as e: ok = "Couldn't reach" in str(e)
check("sfx: no connection is explained", ok)
try: sfx.parse([]); ok = False
except sfx.SfxError: ok = True
check("sfx: unexpected data is an error", ok)
tmp = Path(tempfile.mkdtemp())
p = sfx.download(BASE + "/sfx/boom.wav", tmp)
check("sfx: a sound downloads into the folder", p.exists() and p.suffix == ".wav" and p.stat().st_size > 1000, p)
try: sfx.download("http://evil.example/a.mp3", tmp); ok = False
except sfx.SfxError as e: ok = "secure" in str(e)
check("sfx: a plain http link is refused", ok)
try: sfx.download(BASE + "/sfx/tiny.mp3", tmp); ok = False
except sfx.SfxError as e: ok = "empty" in str(e)
check("sfx: an empty download is refused", ok)
try: sfx.download(BASE + "/sfx/missing.mp3", tmp); ok = False
except sfx.SfxError as e: ok = "404" in str(e)
check("sfx: a missing file says so", ok)
try: sfx.download(BASE + "/sfx/boom.wav", tmp, cancelled=lambda: True); ok = False
except sfx.SfxError as e: ok = "Cancelled" in str(e)
check("sfx: cancelling stops the download", ok)
old = sfx.MAX_BYTES; sfx.MAX_BYTES = 100
try: sfx.download(BASE + "/sfx/boom.wav", tmp); ok = False
except sfx.SfxError as e: ok = "too big" in str(e)
sfx.MAX_BYTES = old
check("sfx: a huge file is refused", ok)

srv.shutdown()
print("FAILS:", fails)
sys.exit(1 if fails else 0)
