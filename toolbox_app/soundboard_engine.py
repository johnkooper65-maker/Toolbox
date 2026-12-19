"""Soundboard engine: the library of sounds (kept as 48 kHz stereo wav files) and the mixer that plays them.

The mixer opens ONE output (for example a virtual cable that other programs use as a microphone), mixes every sound that
is playing into it - and optionally the sound of a real microphone as well - and can send the sounds to a second output
too, so you hear them yourself.  Talking to Windows is done through the same backend objects as the audio splitter
(audio_engine.PawBackend); everything else works on any object with the same few methods, so it is tested without
sound hardware."""
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import wave
from collections import deque
from pathlib import Path

import numpy as np

from toolbox_app.audio_engine import AudioError, Converter
from toolbox_app.core import DATA_DIR, find_ffmpeg, yt_dlp, youtube_options

RATE = 48000
CHANNELS = 2
CHUNK = 480                                   # frames per step: 10 ms
MAX_SECONDS = 300                             # a sound is at most 5 minutes (the rest is cut off)
MAX_LINK_SECONDS = 1800                       # a link longer than 30 minutes needs a start / end
MAX_VOICES = 16
MAX_NAME = 40
NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0
AUDIO_TYPES = (("Sound files", "*.mp3 *.wav *.ogg *.m4a *.aac *.flac *.opus *.wma *.mp4 *.webm *.mkv"), ("All files", "*.*"))
LIBRARY_FOLDER = DATA_DIR / "soundboard"


# ================================================================ small helpers
def parse_time(text):
    """'83', '1:23', '1:23.5' or '' -> seconds (None for empty). Raises ValueError with a friendly message."""
    text = (text or "").strip().replace(",", ".")
    if not text:
        return None
    parts = text.split(":")
    try:
        if len(parts) > 3 or any(p.strip() == "" for p in parts):
            raise ValueError
        nums = [float(p) for p in parts]
    except ValueError:
        raise ValueError(f"\"{text}\" isn't a time. Use seconds (83) or minutes:seconds (1:23).") from None
    if any(n < 0 for n in nums):
        raise ValueError("A time can't be negative.")
    secs = 0.0
    for n in nums:
        secs = secs * 60 + n
    return secs


def clean_name(text, fallback="Sound"):
    name = re.sub(r"\s+", " ", str(text or "")).strip()
    return (name or fallback)[:MAX_NAME].strip() or fallback


def name_from_path(path):
    return clean_name(Path(str(path)).stem.replace("_", " "))


def looks_like_link(text):
    return bool(re.match(r"\s*https?://\S+", text or "", re.I))


def kind_color(sid):
    """A steady colour per sound (so the grid isn't one flat colour, like on the sites that inspired it)."""
    h = 0
    for ch in str(sid):
        h = (h * 31 + ord(ch)) & 0xFFFFFF
    return PALETTE[h % len(PALETTE)]


PALETTE = ["#e5484d", "#f76b15", "#e2a11b", "#30a46c", "#12a594", "#0091ff", "#3e63dd", "#8e4ec6", "#d6409f",
           "#6e56cf", "#00a2c7", "#ab6400"]


# ================================================================ making a wav out of anything ffmpeg can read
def _is_mono(ffmpeg, src):
    try:
        r = subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-i", str(src)], capture_output=True,
                           text=True, timeout=60, creationflags=NO_WINDOW)
    except Exception:
        return False
    for line in (r.stderr or "").splitlines():
        if "Audio:" in line:
            return ", mono" in line or ", 1 channels" in line
    return False


def convert_to_wav(src, dst, start=None, end=None, max_seconds=MAX_SECONDS):
    """Write `dst` as 48 kHz stereo 16 bit wav, optionally only from `start` to `end` seconds.
    Returns (length in seconds, was it cut at the maximum).  Raises AudioError."""
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise AudioError("ffmpeg wasn't found, so sounds can't be converted (rebuild with build.bat).")
    if start is not None and end is not None and end <= start:
        raise AudioError("The end time must be after the start time.")
    length = None if end is None else end - (start or 0)
    cut = length is None or length > max_seconds
    cmd = [ffmpeg, "-nostdin", "-y", "-v", "error"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(src), "-t", f"{min(length, max_seconds) if length else max_seconds:.3f}",
            "-vn"]
    if _is_mono(ffmpeg, src):
        # ffmpeg's own mono -> stereo upmix is 3 dB quieter; copy the channel instead
        cmd += ["-af", "pan=stereo|c0=c0|c1=c0"]
    cmd += ["-ac", str(CHANNELS), "-ar", str(RATE), "-c:a", "pcm_s16le", str(dst)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AudioError(f"The sound couldn't be converted: {e}") from None
    if r.returncode != 0 or not Path(dst).exists():
        tail = (r.stderr or "").strip().splitlines()[-1:] or ["unknown error"]
        raise AudioError(f"That doesn't look like a sound file ({tail[0][:120]}).")
    seconds = wav_seconds(dst)
    if seconds <= 0.01:
        Path(dst).unlink(missing_ok=True)
        raise AudioError("There is no sound in that file (or in the part you picked).")
    return seconds, cut and seconds >= max_seconds - 0.5


def wav_seconds(path):
    try:
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / float(w.getframerate() or RATE)
    except (OSError, wave.Error, EOFError):
        return 0.0


def read_wav(path):
    """int16 samples (frames, 2) of one of our wav files."""
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise AudioError("That sound file has an unexpected format.")
        ch = w.getnchannels()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    data = data[: len(data) - len(data) % ch].reshape(-1, ch)
    if ch == 1:
        data = np.repeat(data, 2, axis=1)
    elif ch > 2:
        data = data[:, :2]
    return data


# ================================================================ sound from a link (YouTube, SoundCloud, a direct mp3 ...)
def fetch_link(url, folder, start=None, end=None, progress=None, cancelled=None):
    """Download the sound of one link into `folder`. Returns (path of the downloaded file, title).
    Raises AudioError with a message that can be shown as it is."""
    if yt_dlp is None:
        raise AudioError("The downloader (yt-dlp) isn't available in this build.")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)

    def hook(d):
        if cancelled and cancelled():
            raise AudioError("Cancelled.")
        if progress and d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                progress(min(99, int(d.get("downloaded_bytes", 0) * 100 / total)))
    opts = {"format": "bestaudio/best", "outtmpl": str(folder / "%(id)s.%(ext)s"), "noplaylist": True, "quiet": True,
            "no_warnings": True, "progress_hooks": [hook], **youtube_options()}
    ffmpeg = find_ffmpeg()
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False) or {}
            if info.get("entries"):
                raise AudioError("That link is a playlist. Paste the link of one video or track instead.")
            duration = info.get("duration")
            if duration and duration > MAX_LINK_SECONDS and start is None and end is None:
                raise AudioError(f"That is {int(duration // 60)} minutes long. Fill in a start and end time to "
                                 "keep just the part you want.")
            info = ydl.extract_info(url, download=True) or {}
            path = Path(ydl.prepare_filename(info))
    except AudioError:
        raise
    except Exception as e:  # noqa: BLE001 - yt-dlp raises its own error types
        from toolbox_app.core import explain_youtube_error
        text = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).strip()
        raise AudioError(explain_youtube_error(text.splitlines()[-1] if text else "The download failed.")) from None
    if not path.exists():
        found = sorted(folder.glob(f"{info.get('id', '*')}.*"))
        if not found:
            raise AudioError("The download finished but the file wasn't found.")
        path = found[0]
    return path, str(info.get("title") or path.stem)


# ================================================================ the library of sounds
class Library:
    """Your sounds: [{"id", "name", "file", "fav", "added", "seconds", "source"}] saved in library.json."""
    CACHE_LIMIT = 400 * 1024 * 1024               # bytes of decoded sound kept in memory

    def __init__(self, folder=None):
        self.folder = Path(folder) if folder else LIBRARY_FOLDER
        self.items = []
        self._cache = {}                          # id -> int16 samples, oldest first
        self._lock = threading.Lock()
        self.load()

    @property
    def index_path(self):
        return self.folder / "library.json"

    def load(self):
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            raw = data.get("sounds", []) if isinstance(data, dict) else []
        except (OSError, ValueError):
            raw = []
        self.items = []
        try:                                              # one directory listing instead of one lookup per sound
            present = {e.name for e in os.scandir(self.folder) if e.is_file()}
        except OSError:
            present = set()
        for it in raw:
            name = str(it.get("file", "")) if isinstance(it, dict) else ""
            if isinstance(it, dict) and it.get("id") and (
                    name in present or (("/" in name or "\\" in name) and (self.folder / name).is_file())):
                self.items.append({"id": str(it["id"]), "name": clean_name(it.get("name")), "file": str(it["file"]),
                                   "fav": bool(it.get("fav")), "added": float(it.get("added", 0) or 0),
                                   "seconds": float(it.get("seconds", 0) or 0), "source": str(it.get("source", ""))})

    def save(self):
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            self.index_path.write_text(json.dumps({"sounds": self.items}, indent=1), encoding="utf-8")
        except OSError:
            pass

    def get(self, sid):
        return next((i for i in self.items if i["id"] == sid), None)

    def new_wav_path(self):
        """Where the next converted sound is written (the file isn't part of the library until add_wav)."""
        self.folder.mkdir(parents=True, exist_ok=True)
        return self.folder / f"new_{int(time.time() * 1000)}_{threading.get_ident() % 1000}.wav"

    def add_wav(self, wav_path, name, source="", seconds=None):
        sid = f"s{int(time.time() * 1000)}{len(self.items)}"
        while self.get(sid):
            sid += "x"
        target = self.folder / f"{sid}.wav"
        Path(wav_path).replace(target)
        item = {"id": sid, "name": clean_name(name), "file": target.name, "fav": False, "added": time.time(),
                "seconds": float(seconds if seconds is not None else wav_seconds(target)), "source": source}
        self.items.append(item)
        self.save()
        return item

    def rename(self, sid, name):
        it = self.get(sid)
        if it is not None:
            it["name"] = clean_name(name, it["name"])
            self.save()
        return it

    def set_fav(self, sid, fav):
        it = self.get(sid)
        if it is not None:
            it["fav"] = bool(fav)
            self.save()
        return it

    def delete(self, sid):
        it = self.get(sid)
        if it is None:
            return False
        self.items.remove(it)
        with self._lock:
            self._cache.pop(sid, None)
        try:
            (self.folder / it["file"]).unlink(missing_ok=True)
        except OSError:
            pass
        self.save()
        return True

    def samples(self, sid):
        """The decoded sound (int16, frames x 2), kept in memory for the next time."""
        with self._lock:
            if sid in self._cache:
                data = self._cache.pop(sid)
                self._cache[sid] = data              # most recently used goes last
                return data
        it = self.get(sid)
        if it is None:
            raise AudioError("That sound isn't in the library any more.")
        try:
            data = read_wav(self.folder / it["file"])
        except (OSError, wave.Error, EOFError) as e:
            raise AudioError(f"The sound file couldn't be read: {e}") from None
        with self._lock:
            self._cache[sid] = data
            while len(self._cache) > 1 and sum(d.nbytes for d in self._cache.values()) > self.CACHE_LIMIT:
                self._cache.pop(next(iter(self._cache)))
        return data

    def visible(self, query="", fav_only=False):
        """What the grid shows: favorites first, then the newest; a search keeps matches only (names that start
        with the search first)."""
        words = [w for w in query.lower().split() if w]
        items = [i for i in self.items if (i["fav"] or not fav_only)
                 and all(w in i["name"].lower() for w in words)]
        first = " ".join(words)
        items.sort(key=lambda i: (not i["fav"], not (first and i["name"].lower().startswith(first)), -i["added"]))
        return items


# ================================================================ checking the way of the voice
def voice_path_report(rep, voice_on, cable_found=False):
    """Words for 'does my microphone reach the output?': (the first thing that is wrong or "" , [lines of what was seen]).
    `rep` is Mixer.report() or None when no mixer runs; `cable_found` = a virtual cable is among the outputs."""
    if rep is None:
        return ("Nothing is playing: no output is open. Pick an output at the top of the Soundboard.", ["The sound is not started."])
    lines = [f"Output: {rep['out']} ({rep['out_channels']} ch, {rep['out_rate']} Hz), {rep['out_blocks']} blocks written"]
    is_cable = "cable input" in rep["out"].lower() or "hi-fi cable" in rep["out"].lower()
    if not rep["mic"]:
        return ("No microphone is picked. Pick one under \"Mix in my microphone\" at the top of the Soundboard.", lines + ["Microphone: none picked"])
    lines.append(f"Microphone: {rep['mic']} ({rep['mic_channels']} ch, {rep['mic_rate']} Hz)")
    lines.append(f"Heard from the microphone: {rep['mic_blocks']} blocks in {rep['seconds']:.0f} s, loudest {rep['mic_peak'] * 100:.1f}% of full scale; "
                 f"{rep['mic_passed']} blocks mixed into the output")
    if "mic_volume" in rep:
        lines.append(f"Microphone volume (Soundboard tab): {rep['mic_volume'] * 100:.0f}%")
    lines.append("Voice changer: " + ("on" if voice_on else "off (the microphone goes through as it is)"))
    if rep.get("voice_errors"):
        lines.append(f"The voice effect failed {rep['voice_errors']} time(s) and let your voice through unchanged for those moments (last: {rep.get('voice_last_error', '')})")
    if rep.get("mix_errors"):
        lines.append(f"Mixing failed on {rep['mix_errors']} block(s); the sound carried on")
    if rep.get("monitor_error"):
        lines.append(rep["monitor_error"] + " (the main output was not affected)")
    if rep.get("mic_hold"):
        lines.append("Your microphone is held back right now because Character voices (a recording or Live) is using it")
    problem = ""
    if rep["error"] or not rep["running"]:
        problem = rep["error"] or "The sound stopped."
    elif rep["seconds"] < 2:
        problem = ""
        lines.append("(Only just started: press the button again in a few seconds.)")
    elif rep["mic_blocks"] == 0:
        problem = ("The microphone was opened but Windows delivers no sound from it. Close other programs that hold it (exclusive mode in "
                   "Windows Sound settings > the microphone > Properties > Advanced), try another microphone in the list, then press "
                   "\"Refresh the lists\".")
    elif rep["mic_peak"] < 0.005:
        problem = ("Only silence comes from the microphone. Check that it is not muted, that the right one is picked, and that Windows lets "
                   "desktop apps use it (Settings > Privacy & security > Microphone).")
    elif rep.get("mic_volume", 1.0) < 0.01:
        problem = ("The Microphone volume on the Soundboard tab is at 0%, so your voice is mixed into the output at no volume at all. "
                   "Move that slider up (100% is normal) and press this button again.")
    elif rep["mic_passed"] == 0:
        problem = "The sound of the microphone arrives but is not passed on. Press \"Refresh the lists\" and try again."
    elif not is_cable:
        problem = ("The output is \"%s\", not the virtual cable, so Discord and games cannot hear it. Press \"Set up for Discord\" (or pick "
                   "\"CABLE Input\" as the output at the top)." % rep["out"]) if cable_found else \
                  ("The output is \"%s\" and no virtual cable was found, so other programs cannot hear it. Install VB-Cable first." % rep["out"])
    if not problem and rep["seconds"] >= 2:
        lines.append("Your voice reaches \"%s\". In Discord choose \"CABLE Output\" as the input device; if it still hears nothing, turn its "
                     "Noise Suppression off and set the Input Sensitivity to manual." % rep["out"])
    return (problem, lines)


# ================================================================ the mixer
class Voice:
    def __init__(self, sid, data, gain=1.0):
        self.sid, self.data, self.gain, self.pos = sid, data, gain, 0


class FeedbackGuard:
    """Hears a microphone howl (the microphone picking up the speakers that play the microphone). A real howl is one pure tone that gets
    louder and louder, or one that has already run into the top and stays there; speech, music and noise are neither. Feed it the sound
    of the microphone as it goes into the mix (frames x channels, 16 bit numbers); feed() returns True the moment it hears a howl."""
    WINDOW = 4800                    # 0.1 s at 48 kHz
    HISTORY = 12                     # windows looked at (1.2 s)

    def __init__(self, rate=RATE):
        self.rate = rate
        self._buf = []
        self._n = 0
        self.levels = deque(maxlen=self.HISTORY)       # (rms 0..1, peak 0..1, tonal 0..1) per window
        self.tripped = False

    def reset(self):
        self._buf, self._n = [], 0
        self.levels.clear()
        self.tripped = False

    @staticmethod
    def _tonal(mono):
        """How much of the sound is in one narrow peak of the spectrum (1 = a pure tone, ~0.05 = noise or speech)."""
        n = len(mono)
        if n < 512:
            return 0.0
        spec = np.abs(np.fft.rfft(mono * np.hanning(n))) ** 2
        spec[:3] = 0.0                                          # no steady hum offset
        total = float(spec.sum())
        if total <= 0:
            return 0.0
        k = int(np.argmax(spec))
        return float(spec[max(0, k - 3):k + 4].sum() / total)

    def feed(self, frames):
        if self.tripped:
            return True
        x = np.asarray(frames, dtype=np.float32)
        mono = (x.mean(axis=1) if x.ndim == 2 else x) / 32768.0
        self._buf.append(mono)
        self._n += len(mono)
        if self._n < self.WINDOW:
            return False
        w = np.concatenate(self._buf)[: self.WINDOW] if self._n >= self.WINDOW else np.concatenate(self._buf)
        rest = np.concatenate(self._buf)[self.WINDOW:]
        self._buf, self._n = ([rest] if len(rest) else []), len(rest)
        rms = float(np.sqrt(np.mean(w * w)))
        self.levels.append((rms, float(np.abs(w).max()), self._tonal(w) if rms > 0.01 else 0.0))
        self.tripped = self._howling()
        return self.tripped

    def _howling(self):
        lv = list(self.levels)
        # a howl that has hit the ceiling: loud, one tone, for half a second
        if len(lv) >= 6 and all(r > 0.22 and t >= 0.5 for r, _p, t in lv[-6:]) and max(p for _r, p, _t in lv[-6:]) >= 0.9:
            return True
        # a howl that is building up: one tone, 8 dB louder than 0.7 s ago, never getting quieter on the way
        if len(lv) >= 8:
            last = lv[-8:]
            db = [20.0 * math.log10(max(r, 1e-5)) for r, _p, _t in last]
            steps_up = sum(1 for a, b in zip(db, db[1:]) if b >= a - 1.0)
            if last[-1][0] > 0.04 and db[-1] - db[0] >= 8.0 and steps_up >= 6 and all(t >= 0.4 for _r, _p, t in last[-4:]):
                return True
        return False


class Mixer:
    """Plays sounds into `out`; with `mic` the sound of that microphone is mixed in; with `monitor` the sounds (not the
    microphone) are also played there.  start() opens the devices, stop() closes them."""
    PRIME_CHUNKS = 3

    def __init__(self, backend, out, mic=None, monitor=None, volume=1.0, mic_volume=1.0, buffer_ms=100):
        self.backend, self.out, self.mic, self.monitor = backend, out, mic, monitor
        self.volume, self.mic_volume = max(0.0, volume), max(0.0, mic_volume)
        self.buffer_ms = buffer_ms
        self.error = ""
        self.running = False
        self.peak = 0.0
        self.mic_processor = None             # the voice changer: a function (n, 2) frames -> (n, 2) frames for the microphone
        self.monitor_voice = False            # also play the (changed) microphone on the monitor output
        self.monitor_sounds = True            # the sounds go to the monitor output (False: only the voice does, when monitor_voice is on)
        self.mic_hold = False                 # while recording for the character voices the microphone is kept out of the mix
        self._tap = None                      # the live character voice: gets every block the microphone delivers (48 kHz stereo int16 bytes)
        self._cap = None                      # the recording (bytearray of 48 kHz stereo int16) while one is running
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._voices = []
        self._out_h = self._mon_h = self._mic_h = None
        self._thread = self._mon_thread = None
        self._mic_buf = bytearray()
        self._mic_primed = False
        self._mon_q = deque(maxlen=max(4, buffer_ms // 10))
        self._mon_event = threading.Event()
        self._out_conv = self._mon_conv = self._mic_conv = None
        self._mic_started = self._mic_last_sound = 0.0
        self.mic_blocks = 0                   # sound blocks the microphone delivered (what Windows hands over)
        self.mic_peak = 0.0                   # the loudest of them, 0..1
        self.mic_passed = 0                   # blocks of it that were mixed into the output
        self.out_blocks = 0                   # blocks written to the output
        self.voice_errors = 0                 # times the voice effect failed on a block (the block then goes through unchanged)
        self.voice_last_error = ""
        self._voice_fail_run = 0              # failures in a row
        self.mix_errors = 0                   # times mixing a block failed (the block was skipped, the sound carried on)
        self.monitor_error = ""               # the speakers output stopped; the main output (the cable) carries on without it
        self._hold_since = 0.0
        self.guard = FeedbackGuard()
        self.guard_on = True                  # listen for a howl (microphone -> speakers -> microphone) and mute the microphone when one starts
        self.feedback_muted = False           # the microphone was muted by the guard
        self.feedback_count = 0

    def clear_feedback(self):
        """The person fixed it (headphones, speakers down): let the microphone through again and listen again."""
        self.guard.reset()
        self.feedback_muted = False

    def report(self):
        """What the mixer has done so far, for the 'check the voice path' button: plain numbers, no judgement."""
        return {"running": self.running, "error": self.error, "mic": self.mic.name if self.mic is not None else "",
                "mic_rate": self.mic.rate if self.mic is not None else 0, "mic_channels": self.mic.channels if self.mic is not None else 0,
                "out": self.out.name, "out_rate": self.out.rate, "out_channels": self.out.channels,
                "mic_blocks": self.mic_blocks, "mic_peak": self.mic_peak, "mic_passed": self.mic_passed, "out_blocks": self.out_blocks,
                "seconds": max(0.0, time.time() - self._mic_started) if self._mic_started else 0.0,
                "voice": self.mic_processor is not None, "mic_volume": self.mic_volume,
                "voice_errors": self.voice_errors, "voice_last_error": self.voice_last_error, "mix_errors": self.mix_errors,
                "monitor_error": self.monitor_error, "mic_hold": bool(self.mic_hold),
                "feedback_muted": self.feedback_muted, "feedback_count": self.feedback_count}

    def mic_silent_seconds(self):
        """How long the microphone has delivered nothing but silence (0 when there is no microphone or it was heard lately)."""
        if self.mic is None or not self.running:
            return 0.0
        return max(0.0, time.time() - max(self._mic_started, self._mic_last_sound))

    # ---- opening / closing
    def start(self):
        b = self.backend
        self._out_conv = Converter(CHANNELS, RATE, self.out.channels, self.out.rate)
        try:
            self._out_h = b.open_playback(self.out, CHUNK)
        except Exception as e:  # noqa: BLE001
            raise AudioError(f"Couldn't open \"{self.out.name}\" to play on: {e}") from None
        if self.monitor is not None:
            self._mon_conv = Converter(CHANNELS, RATE, self.monitor.channels, self.monitor.rate)
            try:
                self._mon_h = b.open_playback(self.monitor, CHUNK)
            except Exception as e:  # noqa: BLE001
                self._close_handles()
                raise AudioError(f"Couldn't open \"{self.monitor.name}\" to play on: {e}") from None
        if self.mic is not None:
            self._mic_conv = Converter(self.mic.channels, self.mic.rate, CHANNELS, RATE)
            try:
                self._mic_h = b.open_capture(self.mic, self._on_mic, CHUNK)
            except Exception as e:  # noqa: BLE001
                self._close_handles()
                raise AudioError(f"Couldn't listen to the microphone \"{self.mic.name}\": {e}") from None
        self._mic_started = time.time()
        self.running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        if self._mon_h is not None:
            self._mon_thread = threading.Thread(target=self._run_monitor, daemon=True)
            self._mon_thread.start()

    def stop(self):
        self._stop.set()
        self._mon_event.set()
        self.running = False
        for t in (self._thread, self._mon_thread):
            if t is not None and t is not threading.current_thread():
                t.join(timeout=2)
        self._close_handles()
        with self._lock:
            self._voices.clear()

    def _close_handles(self):
        for h in (self._mic_h, self._out_h, self._mon_h):
            if h is not None:
                try:
                    h.close()
                except Exception:  # noqa: BLE001
                    pass
        self._mic_h = self._out_h = self._mon_h = None

    # ---- controls (any thread)
    def play(self, sid, samples, gain=1.0):
        """Start a sound; if it is already playing it starts again from the beginning."""
        with self._lock:
            self._voices = [v for v in self._voices if v.sid != sid]
            self._voices.append(Voice(sid, samples, gain))
            while len(self._voices) > MAX_VOICES:
                self._voices.pop(0)

    def stop_sound(self, sid):
        with self._lock:
            self._voices = [v for v in self._voices if v.sid != sid]

    def stop_all(self):
        with self._lock:
            self._voices.clear()

    def playing_ids(self):
        with self._lock:
            return {v.sid for v in self._voices}

    def set_volume(self, v):
        self.volume = max(0.0, float(v))

    CAPTURE_LIMIT = 60 * RATE * CHANNELS * 2        # a recording is never longer than a minute

    def begin_capture(self):
        """Start recording what the microphone hears (before any voice effect) and keep it out of the output meanwhile."""
        with self._lock:
            self._cap = bytearray()
            self.mic_hold = True
            self._hold_since = time.time()

    def end_capture(self):
        """Stop recording: (n, 2) int16 frames at 48 kHz (possibly none). The microphone goes back into the output."""
        with self._lock:
            data = bytes(self._cap or b"")
            self._cap = None
            self.mic_hold = False
        return np.frombuffer(data[: len(data) // 4 * 4], dtype=np.int16).reshape(-1, CHANNELS).copy()

    def begin_tap(self, fn):
        """Hand every block of microphone sound to fn(bytes) (before any voice effect) and keep the microphone out of the output
        for as long as it lasts (the live character voice speaks instead). fn must return quickly."""
        with self._lock:
            self._tap = fn
            self.mic_hold = True
            self._hold_since = 0.0            # (no time limit: this is not a recording)

    def end_tap(self):
        with self._lock:
            self._tap = None
            self.mic_hold = False

    def set_mic_volume(self, v):
        self.mic_volume = max(0.0, float(v))

    # ---- the microphone side
    def _on_mic(self, data):
        if self._stop.is_set():
            return
        try:
            out = self._mic_conv.convert(bytes(data))
        except Exception:  # noqa: BLE001
            return
        self.mic_blocks += 1
        try:
            if len(out) >= 2:
                peak = int(np.abs(np.frombuffer(out[: len(out) // 2 * 2], dtype=np.int16).astype(np.int32)).max())
                self.mic_peak = max(self.mic_peak, peak / 32768.0)
                if peak > 150:
                    self._mic_last_sound = time.time()
        except ValueError:
            pass
        tap = self._tap
        if tap is not None:
            try:
                tap(out)
            except Exception:  # noqa: BLE001 - the live voice must never break the microphone path
                pass
        with self._lock:
            if self._cap is not None and len(self._cap) < self.CAPTURE_LIMIT:
                self._cap += out
            self._mic_buf += out
            limit = int(self.buffer_ms / 1000.0 * RATE) * CHANNELS * 2
            if len(self._mic_buf) > limit:                 # falling behind: drop the oldest so the delay stays small
                del self._mic_buf[: len(self._mic_buf) - limit]

    def _take_mic(self):
        need = CHUNK * CHANNELS * 2
        with self._lock:
            if not self._mic_primed:
                if len(self._mic_buf) >= need * self.PRIME_CHUNKS:
                    self._mic_primed = True
                else:
                    return None
            if len(self._mic_buf) < need:
                self._mic_primed = False
                return None
            chunk = bytes(self._mic_buf[:need])
            del self._mic_buf[:need]
        frames = np.frombuffer(chunk, dtype=np.int16).reshape(-1, CHANNELS).astype(np.float32)
        proc = self.mic_processor
        if proc is not None:
            raw = frames
            try:
                frames = proc(raw)
                if getattr(frames, "shape", None) != raw.shape:
                    raise ValueError("the voice effect returned a different amount of sound")
                self._voice_fail_run = 0
            except Exception as e:  # noqa: BLE001 - a broken effect must never silence the microphone: this block goes through unchanged
                frames = raw
                self.voice_errors += 1
                self._voice_fail_run += 1
                self.voice_last_error = f"{type(e).__name__}: {e}"[:160]
                if self.voice_errors == 1:
                    try:
                        from toolbox_app.core import log_error
                        log_error()
                    except Exception:  # noqa: BLE001
                        pass
                if self._voice_fail_run >= 300 and self.mic_processor is proc:       # 3 seconds of nothing but failures: give up on it
                    self.mic_processor = None
        return frames

    # ---- the loop
    def _mix_sounds(self):
        acc = np.zeros((CHUNK, CHANNELS), dtype=np.float32)
        with self._lock:
            alive = []
            for v in self._voices:
                n = min(CHUNK, len(v.data) - v.pos)
                if n > 0:
                    acc[:n] += v.data[v.pos:v.pos + n].astype(np.float32) * v.gain
                    v.pos += n
                if v.pos < len(v.data):
                    alive.append(v)
            self._voices = alive
        return acc * self.volume

    @staticmethod
    def _to_bytes(x):
        return np.clip(np.rint(x), -32768, 32767).astype(np.int16).tobytes()

    def _run(self):
        chunk_s = CHUNK / float(RATE)
        due = time.perf_counter()
        write_fails = 0
        try:
            while not self._stop.is_set():
                sounds = self._mix_sounds()
                mix = sounds
                heard = sounds if self.monitor_sounds else sounds * 0.0
                try:
                    if self.mic_hold and self._hold_since and time.time() - self._hold_since > self.CAPTURE_LIMIT / (RATE * CHANNELS * 2) + 10:
                        with self._lock:                   # a recording that was never ended: the microphone must not stay muted
                            self._cap = None
                            self.mic_hold = False
                    if self.mic is not None:
                        mic = self._take_mic()
                        if mic is not None:
                            self.mic_passed += 1
                            if self.feedback_muted:
                                mic = mic * 0.0
                            elif self.guard_on and not self.mic_hold and self.guard.feed(mic * self.mic_volume):
                                self.feedback_muted = True                       # a howl: the microphone goes quiet by itself
                                self.feedback_count += 1
                                mic = mic * 0.0
                            mix = sounds if self.mic_hold else sounds + mic * self.mic_volume
                            if self.monitor_voice:
                                heard = mix if self.monitor_sounds else (mix - sounds)
                except Exception:  # noqa: BLE001 - one bad block must not end the sound: the sounds go on without it
                    self.mix_errors += 1
                    mix = heard = sounds
                data = self._to_bytes(mix)
                self.peak = max(float(np.max(np.abs(mix))) / 32768.0, self.peak * 0.85) if mix.any() else self.peak * 0.85
                out = self._out_conv.convert(data)
                if out:
                    try:
                        self._out_h.write(out)
                        write_fails = 0
                    except Exception:  # noqa: BLE001 - a device that hiccups gets a few tries; one that is gone ends the sound
                        write_fails += 1
                        if write_fails > 20:
                            raise
                        self._stop.wait(0.02)
                    self.out_blocks += 1
                if self._mon_h is not None:
                    self._mon_q.append(self._to_bytes(heard))
                    self._mon_event.set()
                due += chunk_s                       # never run faster than real time, even if write() returns at once
                now = time.perf_counter()
                if due - now > 0.02:
                    self._stop.wait(due - now - 0.01)
                elif now - due > 0.25:
                    due = now
        except Exception as e:  # noqa: BLE001 - e.g. the device was unplugged
            if not self._stop.is_set():
                self.error = f"The sound stopped: {e}"
        finally:
            self.running = False

    def _run_monitor(self):
        try:
            while not self._stop.is_set():
                if not self._mon_q:
                    self._mon_event.wait(0.1)
                    self._mon_event.clear()
                    continue
                try:
                    data = self._mon_q.popleft()
                except IndexError:
                    continue
                out = self._mon_conv.convert(data)
                if out:
                    self._mon_h.write(out)
        except Exception as e:  # noqa: BLE001
            # The speakers / headphones went away (unplugged, switched, Bluetooth). That must not stop what goes to the cable:
            # the second output is simply dropped and the main one carries on.
            if not self._stop.is_set():
                self.monitor_error = f"The second output stopped: {e}"
                h, self._mon_h = self._mon_h, None
                self._mon_q.clear()
                if h is not None:
                    try:
                        h.close()
                    except Exception:  # noqa: BLE001
                        pass
