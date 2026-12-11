"""Character voices: make your voice (or a typed line) sound like a character, with an AI voice service.

No tkinter in here. Three providers share one small interface:

    provider.voices(query)          -> [Voice(id, name, detail)]      (what can be picked)
    provider.change(voice_id, wav)  -> (bytes, kind)                  ("Change my voice": a recorded wav in, converted audio out)
    provider.speak(voice_id, text)  -> (bytes, kind)                  ("Type a line": text in, spoken audio out)

`kind` is "pcm16k" (raw 16 bit mono samples at 16 kHz) or "audio" (a wav / mp3 file); decode_reply() turns either into the
48 kHz stereo samples the Soundboard's mixer plays.

  ElevenLabs   needs the person's own API key (free plan: its stock voices; the community "character" voices need a paid plan).
  FakeYou      thousands of character voices for typed lines; the optional API token lifts its limit for anonymous use.
  RVC          runs on this PC with an engine and free community voice files that Toolbox downloads itself (rvc_setup.py); no account.

None of these is real time: the person records a sentence, it is converted, and the result is played into the output.
The one exception is the experimental Live mode of RVC (character_live.py): phrase by phrase, with a short delay.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
from collections import namedtuple
from pathlib import Path

import numpy as np

from toolbox_app import audio_engine as ae

RATE, CHANNELS = 48000, 2
MAX_RECORD_SECONDS = 40
MAX_TEXT = 300
MAX_REPLY_BYTES = 60 * 1024 * 1024
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
USER_AGENT = "Toolbox-CharacterVoices/1.0"

Voice = namedtuple("Voice", "id name detail")


class CharError(Exception):
    """Something to tell the person in plain words."""


# ================================================================ audio in / out
def frames_to_wav16k(frames):
    """(n, 2) int16 frames at 48 kHz (what the mixer recorded) -> a mono 16 kHz wav file as bytes."""
    arr = np.asarray(frames, dtype=np.int16)
    if arr.ndim != 2 or arr.shape[0] < RATE // 5:
        raise CharError("Nothing was recorded (hold the button while you speak, for at least a second).")
    mono = ae.Converter(CHANNELS, RATE, 1, 16000).convert(arr.tobytes())
    import io
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(mono)
    return buf.getvalue()


def _wav_to_frames(data):
    import io
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            ch, width, rate, raw = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.readframes(w.getnframes())
    except (wave.Error, EOFError):
        return None
    if width != 2 or ch not in (1, 2):
        return None
    return np.frombuffer(ae.Converter(ch, rate, CHANNELS, RATE).convert(raw), dtype=np.int16).reshape(-1, CHANNELS).copy()


def frames_to_wav48(frames):
    """(n, 2) int16 frames at 48 kHz -> a stereo 16 bit wav file as bytes (what the Soundboard keeps)."""
    import io
    arr = np.ascontiguousarray(np.asarray(frames, dtype=np.int16))
    if arr.ndim != 2 or arr.shape[1] != CHANNELS or not len(arr):
        raise CharError("There is no sound to save yet.")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(CHANNELS)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(arr.tobytes())
    return buf.getvalue()


def export_audio(frames, path, ffmpeg=None, runner=None):
    """Save converted sound as an .mp3 (needs ffmpeg, which Toolbox ships) or a .wav. Returns the path. Raises CharError."""
    path = Path(path)
    wav = frames_to_wav48(frames)
    if path.suffix.lower() == ".wav":
        try:
            path.write_bytes(wav)
        except OSError as e:
            raise CharError(f"The file could not be saved ({e}).") from None
        return path
    if path.suffix.lower() != ".mp3":
        raise CharError("Choose a file name that ends in .mp3 or .wav.")
    if ffmpeg is None:
        from toolbox_app.core import find_ffmpeg
        ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise CharError("ffmpeg wasn't found, so an MP3 can't be made here. Save it as a .wav instead.")
    work = Path(tempfile.mkdtemp(prefix="toolbox-voice-"))
    try:
        src = work / "voice.wav"
        src.write_bytes(wav)
        cmd = [ffmpeg, "-nostdin", "-y", "-v", "error", "-i", str(src), "-vn", "-codec:a", "libmp3lame", "-q:a", "2", str(path)]
        try:
            r = (runner or subprocess.run)(cmd, capture_output=True, text=True, timeout=300, creationflags=NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise CharError(f"The MP3 could not be made ({e}).") from None
        if r.returncode != 0 or not path.exists():
            tail = (r.stderr or "").strip().splitlines()[-1:] or ["unknown error"]
            raise CharError(f"The MP3 could not be made ({tail[0][:120]}).")
        return path
    finally:
        shutil.rmtree(work, ignore_errors=True)


def decode_reply(data, kind="audio", ffmpeg_wav=None):
    """What a service sent back -> (n, 2) int16 frames at 48 kHz. `ffmpeg_wav(src, dst)` turns other formats (mp3...) into a wav."""
    if not data:
        raise CharError("The service sent back no sound.")
    if kind == "pcm16k":
        out = ae.Converter(1, 16000, CHANNELS, RATE).convert(data)
        frames = np.frombuffer(out, dtype=np.int16).reshape(-1, CHANNELS).copy()
    elif data[:4] == b"RIFF":
        frames = _wav_to_frames(data)
        if frames is None:
            frames = _through_ffmpeg(data, ".wav", ffmpeg_wav)
    else:
        frames = _through_ffmpeg(data, ".mp3", ffmpeg_wav)
    if frames is None or len(frames) < RATE // 20:
        raise CharError("The service sent back no sound.")
    return frames


def _through_ffmpeg(data, suffix, ffmpeg_wav):
    if ffmpeg_wav is None:
        from toolbox_app import soundboard_engine as se
        ffmpeg_wav = lambda src, dst: se.convert_to_wav(src, dst)                # noqa: E731
    work = Path(tempfile.mkdtemp(prefix="toolbox-voice-"))
    try:
        src, dst = work / ("in" + suffix), work / "out.wav"
        src.write_bytes(data)
        try:
            ffmpeg_wav(src, dst)
        except Exception as e:                                                   # noqa: BLE001
            raise CharError(f"The sound that came back could not be read ({e}).") from None
        return _wav_to_frames(dst.read_bytes())
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ================================================================ a little HTTP
def http(method, url, headers=None, body=None, timeout=90):
    """(status, body bytes). Errors with a status (401, 429...) are returned, not raised; only no-connection raises CharError."""
    req = urllib.request.Request(url, data=body, method=method, headers=dict({"User-Agent": USER_AGENT}, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(MAX_REPLY_BYTES + 1)[:MAX_REPLY_BYTES]
    except urllib.error.HTTPError as e:
        try:
            return e.code, e.read(200000)
        except Exception:                                                        # noqa: BLE001
            return e.code, b""
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise CharError(f"Couldn't reach the service ({getattr(e, 'reason', e)}). Check your internet connection.") from None


def multipart(fields, files):
    """(body, content type) for a multipart/form-data upload. files = {name: (filename, bytes, content type)}."""
    boundary = "----toolbox" + uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for k, (fname, data, ctype) in files.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{fname}"\r\n'
                     f'Content-Type: {ctype}\r\n\r\n'.encode() + data + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _json(body, what):
    try:
        return json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        raise CharError(f"{what} sent something unexpected.") from None


def _detail(body):
    """The service's own explanation out of an error body, shortened."""
    try:
        j = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return ""
    d = j.get("detail", j) if isinstance(j, dict) else j
    if isinstance(d, dict):
        d = d.get("message") or d.get("status") or ""
    if isinstance(d, list):
        d = "; ".join(str(x.get("msg", x)) if isinstance(x, dict) else str(x) for x in d[:2])
    return str(d)[:200]


# ================================================================ providers
class Provider:
    id = ""
    label = ""
    needs_key = False
    key_id = ""                  # the id of the entry in apikeys.KEYS
    modes = ()                   # "change" and / or "speak"
    blurb = ""

    def __init__(self, key=""):
        self.key = (key or "").strip()

    def voices(self, query=""):
        raise NotImplementedError

    def change(self, voice_id, wav):
        raise CharError("This service can't change a recorded voice.")

    def speak(self, voice_id, text):
        raise CharError("This service can't speak a typed line.")


class ElevenLabs(Provider):
    id, label, needs_key, key_id = "elevenlabs", "ElevenLabs", True, "elevenlabs"
    modes = ("change", "speak")
    BASE = "https://api.elevenlabs.io"
    STS_MODEL = "eleven_multilingual_sts_v2"
    TTS_MODEL = "eleven_multilingual_v2"
    blurb = ("Needs your own ElevenLabs API key. The free plan can use its stock voices; the community voices (many characters) "
             "need a paid plan. Your recording is sent to ElevenLabs.")

    def _headers(self, extra=None):
        return dict({"xi-api-key": self.key, "Accept": "*/*"}, **(extra or {}))

    def _fail(self, status, body):
        d = _detail(body)
        low = (d + " " + body.decode("utf-8", "replace")[:300]).lower()
        if status == 401:
            raise CharError("ElevenLabs didn't accept that key. Copy it again from your ElevenLabs account (API keys).")
        if status in (402, 403) or "paid_plan" in low or "payment" in low or "not available for free" in low:
            raise CharError("ElevenLabs says this voice (or feature) needs a paid plan. Pick one of its stock voices, or upgrade."
                            + (f" ({d})" if d else ""))
        if status == 429 or "quota" in low:
            raise CharError("ElevenLabs says you ran out of credits or sent too many requests. Try again later."
                            + (f" ({d})" if d else ""))
        if status == 404:
            raise CharError("ElevenLabs doesn't know that voice any more. Search again and pick another.")
        raise CharError(f"ElevenLabs refused ({status})" + (f": {d}" if d else "."))

    def voices(self, query="", limit=100):
        out, token = [], None
        for _ in range(3):
            q = {"page_size": 100}
            if query:
                q["search"] = query
            if token:
                q["next_page_token"] = token
            status, body = http("GET", f"{self.BASE}/v2/voices?" + urllib.parse.urlencode(q), self._headers())
            if status != 200:
                self._fail(status, body)
            j = _json(body, "ElevenLabs")
            for v in j.get("voices") or []:
                labels = v.get("labels") or {}
                bits = [str(v.get("category") or "")] + [str(x) for x in (labels.get("accent"), labels.get("gender"), labels.get("age")) if x]
                out.append(Voice(str(v.get("voice_id", "")), str(v.get("name", "")), ", ".join(b for b in bits if b)))
            token = j.get("next_page_token")
            if not j.get("has_more") or not token or len(out) >= limit:
                break
        return [v for v in out if v.id][:limit]

    def _post(self, paths, query, body, ctype):
        """POST to the first path that exists; PCM output first, the default (mp3) if the plan or model refuses it."""
        last = None
        for fmt in ("pcm_16000", None):
            q = ("?" + urllib.parse.urlencode({"output_format": fmt})) if fmt else ""
            for path in paths:
                status, data = http("POST", self.BASE + path + q, self._headers({"Content-Type": ctype}), body, timeout=120)
                if status == 200:
                    return data, ("pcm16k" if fmt else "audio")
                last = (status, data)
                if status != 404:
                    break
            if last and last[0] in (401, 402, 429):
                break
        self._fail(*last)

    def change(self, voice_id, wav):
        body, ctype = multipart({"model_id": self.STS_MODEL, "remove_background_noise": "true"}, {"audio": ("voice.wav", wav, "audio/wav")})
        vid = urllib.parse.quote(voice_id, safe="")
        return self._post([f"/v1/voice-changer/{vid}", f"/v1/speech-to-speech/{vid}"], "", body, ctype)

    def speak(self, voice_id, text):
        body = json.dumps({"text": text[:MAX_TEXT], "model_id": self.TTS_MODEL}).encode()
        return self._post([f"/v1/text-to-speech/{urllib.parse.quote(voice_id, safe='')}"], "", body, "application/json")


class FakeYou(Provider):
    id, label, needs_key, key_id = "fakeyou", "FakeYou", True, "fakeyou"
    modes = ("speak",)
    BASE = "https://api.fakeyou.com"
    AUDIO_BASE = "https://storage.googleapis.com/vocodes-public"
    POLL_SECONDS, POLL_EVERY = 150, 1.5
    blurb = ("Thousands of character voices (games, cartoons...) for typed lines. Free; an API token from your FakeYou account lifts "
             "the limit it puts on anonymous use. What you type is sent to FakeYou.")
    _models = None
    _models_at = 0.0

    def _headers(self, extra=None):
        h = {"Accept": "application/json"}
        if self.key:
            h["Authorization"] = "Bearer " + self.key
        return dict(h, **(extra or {}))

    def voices(self, query="", limit=200):
        cls = type(self)
        if cls._models is None or time.time() - cls._models_at > 600:
            status, body = http("GET", self.BASE + "/tts/list", self._headers())
            if status != 200:
                raise CharError(f"FakeYou didn't give its voice list ({status}).")
            cls._models = _json(body, "FakeYou").get("models") or []
            cls._models_at = time.time()
        words = [w for w in query.lower().split() if w]
        out = []
        for m in cls._models:
            title = str(m.get("title", ""))
            if words and not all(w in title.lower() for w in words):
                continue
            rating = (m.get("user_ratings") or {}).get("positive_count", 0) or 0
            out.append((-rating, title.lower(), Voice(str(m.get("model_token", "")), title,
                                                      f"by {m.get('creator_display_name') or m.get('creator_username') or '?'}, "
                                                      f"{m.get('ietf_language_tag') or ''}".rstrip(", "))))
        out.sort(key=lambda t: t[:2])
        return [v for _a, _b, v in out if v.id][:limit]

    def speak(self, voice_id, text):
        payload = json.dumps({"tts_model_token": voice_id, "uuid_idempotency_token": str(uuid.uuid4()),
                              "inference_text": text[:MAX_TEXT]}).encode()
        status, body = http("POST", self.BASE + "/tts/inference", self._headers({"Content-Type": "application/json"}), payload)
        j = _json(body, "FakeYou") if body else {}
        job = j.get("inference_job_token") or ""
        if status == 429 or "too_many" in job:
            raise CharError("FakeYou says there are too many requests from your connection right now. Add your FakeYou API token "
                            "(under Character voices) or try again in a minute.")
        if status != 200 or not j.get("success") or not job:
            raise CharError("FakeYou refused that line" + (f": {j.get('error_reason')}" if j.get("error_reason") else f" ({status})."))
        end = time.time() + self.POLL_SECONDS
        while time.time() < end:
            status, body = http("GET", f"{self.BASE}/tts/job/{urllib.parse.quote(job, safe='')}", self._headers())
            st = (_json(body, "FakeYou").get("state") or {}) if status == 200 else {}
            name = st.get("status", "")
            if name == "complete_success" and st.get("maybe_public_bucket_wav_audio_path"):
                code, audio = http("GET", self.AUDIO_BASE + st["maybe_public_bucket_wav_audio_path"], timeout=120)
                if code != 200:
                    raise CharError(f"FakeYou made the sound but it could not be downloaded ({code}).")
                return audio, "audio"
            if name in ("complete_failure", "dead"):
                raise CharError("FakeYou could not make that line with this voice. Try another voice or other words.")
            time.sleep(self.POLL_EVERY)
        raise CharError("FakeYou is taking too long (it queues anonymous requests). Try again later.")


class Rvc(Provider):
    id, label, needs_key = "rvc", "RVC (on this PC)", False
    modes = ("change",)
    TIMEOUT = 600
    blurb = ("Runs on this PC, no account and no key. Toolbox can download the voice engine (about 3 GB, once) and free community "
             "voices for you right here; the first conversion can be slow, a graphics card makes it fast.")

    def __init__(self, models_dir="", python="", use_gpu=False):
        super().__init__("")
        from toolbox_app import rvc_setup
        self.models_dir = str(models_dir or rvc_setup.voices_dir())
        self.use_gpu = bool(use_gpu)
        self.python = str(python or "") or (str(rvc_setup.python_path()) if rvc_setup.is_installed() else "")
        self.own_engine = not python

    def voices(self, query="", limit=500):
        from toolbox_app import rvc_setup
        root = Path(self.models_dir)
        if not root.is_dir() and root == rvc_setup.voices_dir():
            root.mkdir(parents=True, exist_ok=True)
        if not root.is_dir():
            raise CharError("The folder with the voice models does not exist. Pick another, or clear the box to use Toolbox's own.")
        words = [w for w in query.lower().split() if w]
        out = []
        for p in sorted(root.rglob("*.pth")):
            if any(w not in (p.stem + " " + p.parent.name).lower() for w in words):
                continue
            idx = self.index_for(p)
            out.append(Voice(str(p), p.stem, ", ".join(x for x in (p.parent.name if p.parent != root else "", "with index" if idx else "") if x)))
            if len(out) >= limit:
                break
        if not out:
            raise CharError("No .pth voice models were found in that folder yet. Use \"Get voices online\" below, or copy .pth files there."
                            if not words else "No model there matches that.")
        return out

    @staticmethod
    def index_for(model):
        model = Path(model)
        for cand in sorted(model.parent.glob("*.index")):
            if model.stem.lower()[:6] in cand.stem.lower() or len(list(model.parent.glob("*.pth"))) == 1:
                return cand
        return None

    def check_install(self):
        """'' when the engine can be imported by the Python in use, otherwise what to do."""
        from toolbox_app import rvc_setup
        if not self.python:
            return "The voice engine is not installed yet. Press \"Install the voice engine\" above."
        try:
            r = subprocess.run([self.python, "-c", "import infer_rvc_python"], capture_output=True, text=True, timeout=120,
                               creationflags=NO_WINDOW, env=rvc_setup.child_env())
        except (OSError, subprocess.TimeoutExpired) as e:
            return f"The voice engine can't be started ({e}). Press \"Install the voice engine\" again."
        if r.returncode != 0 and rvc_setup.is_numpy_abi_problem((r.stderr or "") + (r.stdout or "")) and self.own_engine:
            # the numpy 1.x / 2.x mix-up: put numpy right once (about a minute), then look again
            try:
                if rvc_setup.repair_numpy(self.python, rvc_setup.child_env()):
                    r = subprocess.run([self.python, "-c", "import infer_rvc_python"], capture_output=True, text=True, timeout=120,
                                       creationflags=NO_WINDOW, env=rvc_setup.child_env())
                if r.returncode != 0 and rvc_setup.is_numpy_abi_problem((r.stderr or "") + (r.stdout or "")):
                    rvc_setup.repair_numpy(self.python, rvc_setup.child_env(), deep=True)
                    r = subprocess.run([self.python, "-c", "import infer_rvc_python"], capture_output=True, text=True, timeout=120,
                                       creationflags=NO_WINDOW, env=rvc_setup.child_env())
            except (OSError, subprocess.TimeoutExpired, rvc_setup.SetupError):
                pass
        if r.returncode != 0:
            return "The voice engine is damaged or incomplete. Press \"Install the voice engine\" again."
        return ""

    def device(self):
        from toolbox_app import rvc_setup
        if not self.use_gpu:
            return "cpu"
        info = rvc_setup.engine_info()
        return "cuda" if (info.get("cuda_works") or not self.own_engine) else "cpu"

    def command(self, model, src, dst):
        from toolbox_app import rvc_setup
        cmd = [self.python, str(rvc_setup.runner_path()), "--model", str(model), "--input", str(src), "--output", str(dst),
               "--device", self.device(), "--rmvpe", str(rvc_setup.rmvpe_path())]
        idx = self.index_for(model)
        if idx:
            cmd += ["--index", str(idx)]
        return cmd

    def change(self, voice_id, wav):
        from toolbox_app import rvc_setup
        if not Path(voice_id).is_file():
            raise CharError("That voice model file is gone. Search the models again.")
        why = rvc_setup.scan_checkpoint(voice_id)
        if why:
            raise CharError(f"This voice was not used: {why}. Voice files can hide programs, so Toolbox only loads plain ones.")
        problem = self.check_install()
        if problem:
            raise CharError(problem)
        rvc_setup.write_runner()
        work = Path(tempfile.mkdtemp(prefix="toolbox-rvc-"))
        try:
            src, dst = work / "in.wav", work / "out.wav"
            src.write_bytes(wav)
            try:
                r = subprocess.run(self.command(voice_id, src, dst), capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   timeout=self.TIMEOUT, creationflags=NO_WINDOW, cwd=str(rvc_setup.base_dir()), env=rvc_setup.child_env())
            except subprocess.TimeoutExpired:
                raise CharError("RVC took longer than ten minutes and was stopped.") from None
            except OSError as e:
                raise CharError(f"RVC could not be started ({e}).") from None
            if r.returncode != 0 or not dst.exists():
                tail = [x for x in (r.stderr or r.stdout or "").strip().splitlines() if x.strip()][-1:] or ["no message"]
                raise CharError("RVC failed: " + tail[0][:200])
            return dst.read_bytes(), "audio"
        finally:
            shutil.rmtree(work, ignore_errors=True)


PROVIDERS = [ElevenLabs, FakeYou, Rvc]


def provider_class(pid):
    return next((c for c in PROVIDERS if c.id == pid), PROVIDERS[0])
