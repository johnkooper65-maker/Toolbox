"""Extras of the MP3 Player that need no window: synced lyrics (.lrc files next to a song, tags inside it, or the free
LRCLIB service), the equalizer, the sleep timer and the keyboard's media keys. The player and its window use these."""
import bisect
import hashlib
import json
import math
import re
import threading
import time
from pathlib import Path

import numpy as np

from toolbox_app.core import DATA_DIR

RATE = 48000
LYRICS_CACHE = DATA_DIR / "mp3player" / "lyrics"
LRCLIB = "https://lrclib.net/api"
USER_AGENT = "Toolbox-MP3-Player/34 (https://github.com/johnkooper65-maker/Toolbox)"
TIME_TAG = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
WORD_TAG = re.compile(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>")
META_TAG = re.compile(r"^\[([a-zA-Z]+):(.*)\]\s*$")


# ================================================================ lyrics
class Lyrics:
    """Lines of a song: [(seconds, text)] when they are synced, [(None, text)] when they are only plain text."""

    def __init__(self, lines, synced, source=""):
        self.lines = lines
        self.synced = bool(synced)
        self.source = source
        self.times = [t for t, _ in lines] if synced else []

    def __bool__(self):
        return any(text.strip() for _t, text in self.lines)

    def index_at(self, position):
        """Which line is being sung at `position` seconds (-1 before the first line, or for plain lyrics)."""
        if not self.synced or not self.times:
            return -1
        return bisect.bisect_right(self.times, position + 0.05) - 1

    def text(self):
        return "\n".join(t for _s, t in self.lines)


def _seconds(minutes, seconds, fraction):
    frac = 0.0
    if fraction:
        frac = int(fraction) / (10 ** len(fraction))
    return int(minutes) * 60 + int(seconds) + frac


def parse_lrc(text, source=""):
    """Lyrics from the text of an .lrc file, or - when it has no time tags - from plain text."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿")
    stamped, plain, offset = [], [], 0.0
    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            if stamped or plain:
                plain.append("")
            continue
        tags = []
        pos = 0
        while True:
            m = TIME_TAG.match(line, pos)
            if not m:
                break
            tags.append(_seconds(*m.groups()))
            pos = m.end()
        if tags:
            body = WORD_TAG.sub("", line[pos:]).strip()
            stamped.extend((t, body) for t in tags)
            continue
        meta = META_TAG.match(line)
        if meta:
            if meta.group(1).lower() == "offset":
                try:
                    offset = int(meta.group(2).strip()) / 1000.0
                except ValueError:
                    pass
            continue
        plain.append(WORD_TAG.sub("", line))
    if stamped:
        stamped.sort(key=lambda x: x[0])
        return Lyrics([(max(0.0, t - offset), s) for t, s in stamped], True, source)
    while plain and not plain[-1]:
        plain.pop()
    return Lyrics([(None, s) for s in plain], False, source)


def read_text_file(path):
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            return Path(path).read_text(encoding=enc)
        except (UnicodeError, OSError):
            continue
    return ""


def local_lyrics(path):
    """Lyrics saved next to the song (same name, .lrc first, then .txt), or None."""
    p = Path(path)
    for ext in (".lrc", ".LRC", ".txt"):
        cand = p.with_suffix(ext)
        if cand.is_file():
            lyr = parse_lrc(read_text_file(cand), f"the file {cand.name}")
            if lyr:
                return lyr
    return None


def embedded_lyrics(path):
    """Lyrics written inside the song's tags (ID3 USLT / Vorbis LYRICS), or None. Needs mutagen."""
    try:
        import mutagen
    except ImportError:
        return None
    try:
        f = mutagen.File(str(path))
        if f is None or f.tags is None:
            return None
        found = ""
        tags = f.tags
        if hasattr(tags, "getall"):
            for frame in tags.getall("USLT"):
                found = str(frame.text)
                break
        if not found:
            for key in ("LYRICS", "lyrics", "UNSYNCEDLYRICS", "\xa9lyr"):
                try:
                    v = tags.get(key)
                except Exception:                              # noqa: BLE001
                    v = None
                if v:
                    found = str(v[0]) if isinstance(v, list) else str(v)
                    break
    except Exception:                                          # noqa: BLE001 - a damaged tag is not a reason to fail
        return None
    lyr = parse_lrc(found, "the song's tags") if found.strip() else None
    return lyr or None


def cache_key(artist, title, album, duration):
    raw = "|".join(str(x or "").strip().lower() for x in (artist, title, album)) + f"|{int(round(duration or 0))}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:24]


def clean_title(title):
    """'Song (Remastered 2011) [Live]' -> 'Song', for a better match online."""
    t = re.sub(r"[\(\[][^)\]]*[\)\]]", "", str(title or ""))
    return re.sub(r"\s+", " ", t).strip(" -") or str(title or "")


def fetch_online(artist, title, album="", duration=0, get=None, timeout=10):
    """Ask LRCLIB (free, no key) for the lyrics. Returns Lyrics, a 'not found' None, or raises OSError for a network
    problem. `get(url, params, headers, timeout)` can be replaced (tests)."""
    if get is None:
        import requests
        get = lambda url, params, headers, timeout: requests.get(url, params=params, headers=headers, timeout=timeout)  # noqa: E731
    headers = {"User-Agent": USER_AGENT}
    if not str(title or "").strip():
        return None

    def call(path, params):
        try:
            r = get(f"{LRCLIB}/{path}", params, headers, timeout)
        except Exception as e:                                 # noqa: BLE001
            raise OSError(f"Couldn't reach the lyrics service ({e.__class__.__name__}).") from None
        if r.status_code == 404:
            return None
        if r.status_code == 429:
            raise OSError("The lyrics service is busy right now. Try again in a minute.")
        if r.status_code != 200:
            raise OSError(f"The lyrics service answered with an error ({r.status_code}).")
        try:
            return r.json()
        except ValueError:
            return None

    def pick(rec):
        if not isinstance(rec, dict) or rec.get("instrumental"):
            return None
        synced, plain = rec.get("syncedLyrics"), rec.get("plainLyrics")
        if synced and str(synced).strip():
            lyr = parse_lrc(synced, "LRCLIB")
            if lyr and lyr.synced:
                return lyr
        if plain and str(plain).strip():
            return parse_lrc(plain, "LRCLIB") or None
        return None

    params = {"track_name": clean_title(title), "artist_name": artist or ""}
    if album:
        params["album_name"] = album
    if duration and 1 <= duration <= 3600:
        params["duration"] = int(round(duration))
    lyr = pick(call("get", params)) if artist else None
    if lyr:
        return lyr
    data = call("search", {"q": f"{artist} {clean_title(title)}".strip()})
    if isinstance(data, list):
        best = None
        for rec in data:
            got = pick(rec)
            if not got:
                continue
            score = (got.synced, -abs(float(rec.get("duration") or 0) - float(duration or 0)) if duration else 0)
            if best is None or score > best[0]:
                best = (score, got)
        if best:
            return best[1]
    return None


def find_lyrics(path, artist="", title="", album="", duration=0, online=True, cache_dir=None, get=None):
    """The lyrics of a song, trying (in this order) a file next to it, the song's own tags, the saved copy of an earlier
    download, and the online service. Returns (Lyrics or None, message). The message says why there are none."""
    lyr = local_lyrics(path)
    if lyr:
        return lyr, ""
    emb = embedded_lyrics(path)
    if emb and emb.synced:
        return emb, ""
    cache = Path(cache_dir or LYRICS_CACHE)
    key = cache_key(artist, title, album, duration)
    saved = cache / f"{key}.lrc"
    if saved.is_file():
        lyr = parse_lrc(read_text_file(saved), "an earlier download")
        if lyr:
            return lyr, ""
    if emb:
        return emb, ""
    if not online:
        return None, "No lyrics next to this song. (Looking online is switched off.)"
    try:
        lyr = fetch_online(artist, title, album, duration, get=get)
    except OSError as e:
        return None, str(e)
    if lyr is None:
        return None, "No lyrics were found for this song."
    try:
        cache.mkdir(parents=True, exist_ok=True)
        saved.write_text(lyr.text() if not lyr.synced else
                         "\n".join(f"[{int(t // 60):02d}:{t % 60:05.2f}]{s}" for t, s in lyr.lines), encoding="utf-8")
    except OSError:
        pass
    return lyr, ""


# ================================================================ equalizer
BANDS = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
BAND_LABELS = ["31", "62", "125", "250", "500", "1k", "2k", "4k", "8k", "16k"]
MAX_GAIN = 12.0
PRESETS = {
    "Flat": [0] * 10,
    "Bass boost": [6, 5, 4, 2, 0, 0, 0, 0, 0, 0],
    "Treble boost": [0, 0, 0, 0, 0, 1, 2, 4, 5, 6],
    "Vocal": [-2, -2, -1, 1, 3, 4, 3, 1, 0, -1],
    "Rock": [4, 3, 1, -1, -2, -1, 1, 3, 4, 4],
    "Pop": [-1, 1, 3, 4, 3, 0, -1, -1, 1, 2],
    "Classical": [3, 2, 1, 0, 0, 0, -1, -1, 2, 3],
    "Loudness": [5, 4, 1, 0, -1, 0, -1, 0, 3, 4],
}
TAPS = 1025


def clamp_gains(gains):
    out = []
    for i in range(len(BANDS)):
        try:
            v = float(gains[i])
        except (IndexError, TypeError, ValueError):
            v = 0.0
        out.append(max(-MAX_GAIN, min(MAX_GAIN, v)))
    return out


def design_fir(gains_db, rate=RATE, taps=TAPS):
    """A linear-phase FIR filter (taps long) whose loudness follows the band gains (smoothly between the band
    frequencies). A preamp lowers everything by the biggest boost, so a boosted band cannot make the sound clip."""
    gains = clamp_gains(gains_db)
    n = 8192
    freqs = np.fft.rfftfreq(n, 1.0 / rate)
    logf = np.log10(np.maximum(freqs, 1.0))
    centres = np.log10(np.array(BANDS, dtype=float))
    curve = np.interp(logf, centres, gains)                    # dB per frequency; flat beyond the outer bands
    preamp = -max(0.0, max(gains))
    mag = 10 ** ((curve + preamp) / 20.0)
    ir = np.fft.irfft(mag, n)
    ir = np.roll(ir, taps // 2)[:taps]
    return (ir * np.hanning(taps)).astype(np.float64)


class EqFilter:
    """The equalizer on a stream of int16 stereo chunks (frames, 2). Flat = untouched (no delay, no work)."""

    def __init__(self, rate=RATE):
        self.rate = rate
        self.gains = [0.0] * len(BANDS)
        self.enabled = True
        self._fir = None
        self._hist = np.zeros((TAPS - 1, 2))
        self._lock = threading.Lock()

    def is_flat(self):
        return (not self.enabled) or all(abs(g) < 0.05 for g in self.gains)

    def set_gains(self, gains):
        with self._lock:
            self.gains = clamp_gains(gains)
            self._fir = None if self.is_flat() else design_fir(self.gains, self.rate)

    def set_enabled(self, on):
        with self._lock:
            self.enabled = bool(on)
            self._fir = None if self.is_flat() else design_fir(self.gains, self.rate)

    def reset(self):
        with self._lock:
            self._hist = np.zeros((TAPS - 1, 2))

    def process(self, chunk):
        """The chunk with the equalizer applied (same shape and type)."""
        fir = self._fir
        if fir is None or len(chunk) == 0:
            return chunk
        with self._lock:
            x = np.vstack([self._hist, chunk.astype(np.float64)])
            self._hist = x[-(TAPS - 1):]
            size = 1 << int(math.ceil(math.log2(len(x) + TAPS)))
            spec = np.fft.rfft(fir, size)
            out = np.empty((len(chunk), 2))
            for ch in range(2):
                full = np.fft.irfft(np.fft.rfft(x[:, ch], size) * spec, size)
                # only the part where the whole filter lay on real samples; the sound is delayed by (TAPS-1)/2 samples
                # (about 10 ms), the same for every chunk, so the chunks join without a click
                out[:, ch] = full[TAPS - 1:TAPS - 1 + len(chunk)]
        return np.clip(out, -32768, 32767).astype(chunk.dtype)


# ================================================================ sleep timer
class SleepTimer:
    """Stops the music after a time (or at the end of the song), fading it out over the last seconds."""
    FADE_SECONDS = 12.0

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.end = None                  # clock time the music stops
        self.at_track_end = False

    def start(self, minutes):
        self.at_track_end = False
        self.end = self.clock() + max(0.1, float(minutes)) * 60.0

    def start_at_track_end(self):
        self.end = None
        self.at_track_end = True

    def cancel(self):
        self.end = None
        self.at_track_end = False

    def active(self):
        return self.end is not None or self.at_track_end

    def remaining(self):
        """Seconds left, or None (not running, or waiting for the song to end)."""
        return None if self.end is None else max(0.0, self.end - self.clock())

    def fade(self):
        """1.0 normally, down to 0.0 during the last seconds."""
        left = self.remaining()
        if left is None or left >= self.FADE_SECONDS:
            return 1.0
        return max(0.0, left / self.FADE_SECONDS)

    def due(self):
        return self.end is not None and self.clock() >= self.end

    def label(self):
        if self.at_track_end:
            return "after this song"
        left = self.remaining()
        if left is None:
            return ""
        m, s = divmod(int(math.ceil(left)), 60)
        return f"{m}:{s:02d}"


# ================================================================ media keys
MEDIA_NAMES = {"media_play_pause": "toggle", "media_next": "next", "media_previous": "previous", "media_stop": "stop"}


class MediaKeys:
    """Listens for the keyboard's play/pause, next, previous and stop keys, wherever the focus is. `on_action(name)` is
    called from the listener's thread with 'toggle', 'next', 'previous' or 'stop' - hand it to the window's queue."""

    def __init__(self, on_action, listener_factory=None):
        self.on_action = on_action
        self.factory = listener_factory
        self.listener = None
        self.error = ""

    def available(self):
        if self.factory is not None:
            return True
        try:
            from pynput import keyboard  # noqa: F401
            return True
        except Exception:                                      # noqa: BLE001 - no display, not installed, ...
            return False

    def start(self):
        if self.listener is not None:
            return True
        try:
            if self.factory is not None:
                self.listener = self.factory(self._press)
            else:
                from pynput import keyboard
                self.listener = keyboard.Listener(on_press=lambda key: self._press(getattr(key, "name", None)))
            self.listener.start()
            return True
        except Exception as e:                                 # noqa: BLE001
            self.listener = None
            self.error = f"{e.__class__.__name__}: {e}"
            return False

    def _press(self, name):
        action = MEDIA_NAMES.get(str(name))
        if action:
            try:
                self.on_action(action)
            except Exception:                                  # noqa: BLE001
                pass

    def stop(self):
        lst, self.listener = self.listener, None
        if lst is not None:
            try:
                lst.stop()
            except Exception:                                  # noqa: BLE001
                pass
