"""Sound recorder / editor engine (the Recorder tab of Mic tools): record from a microphone, cut, copy, paste, fade, normalise,
reduce noise, change a track with the voice changer or RVC, mix the tracks and export. No tkinter in here; sound devices and
ffmpeg are handed in, so everything is tested with fakes and real files.

Sound is kept as mono float32 at 48 kHz. A project is a list of tracks; each track has a start time, so tracks can be
slid against each other like in Audacity. Every edit makes a NEW array (the old one stays in the undo list), so undo is cheap.
"""
import copy
import io
import json
import math
import os
import subprocess
import tempfile
import threading
import time
import wave
import zipfile
from pathlib import Path

import numpy as np

RATE = 48000
MAX_UNDO = 40
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
EXPORT_FORMATS = {"wav": "WAV (lossless)", "mp3": "MP3", "flac": "FLAC (lossless)", "ogg": "OGG", "m4a": "M4A (AAC)"}
COLORS = ("#60a5fa", "#f472b6", "#34d399", "#fbbf24", "#a78bfa", "#fb7185", "#22d3ee", "#fb923c")


class RecorderError(Exception):
    """Something to tell the person in plain words."""


def to_db(x):
    return 20.0 * math.log10(max(float(x), 1e-9))


def from_db(db):
    return 10.0 ** (db / 20.0)


# ============================================================================================ tracks
class Track:
    def __init__(self, name="Track", data=None, offset=0.0, gain=1.0, mute=False, solo=False, color=None):
        self.name = name
        self.data = np.zeros(0, dtype=np.float32) if data is None else np.asarray(data, dtype=np.float32)
        self.offset = max(0.0, float(offset))
        self.gain = float(gain)
        self.mute = bool(mute)
        self.solo = bool(solo)
        self.color = color or COLORS[0]

    @property
    def duration(self):
        return len(self.data) / RATE

    @property
    def end(self):
        return self.offset + self.duration

    def copy(self):
        return Track(self.name, self.data, self.offset, self.gain, self.mute, self.solo, self.color)      # data is never changed in place

    def info(self):
        return {"name": self.name, "offset": self.offset, "gain": self.gain, "mute": self.mute, "solo": self.solo, "color": self.color}


def peaks(data, bins):
    """Loudest value (0..1) in each of `bins` equal pieces of the sound, for drawing a waveform."""
    n = len(data)
    if n == 0 or bins <= 0:
        return np.zeros(max(bins, 0), dtype=np.float32)
    a = np.abs(np.asarray(data, dtype=np.float32))
    edges = np.linspace(0, n, bins + 1).astype(np.int64)
    out = np.zeros(bins, dtype=np.float32)
    for i in range(bins):
        lo, hi = edges[i], max(edges[i + 1], edges[i] + 1)
        if lo < n:
            out[i] = a[lo:hi].max()
    return out


def peak_pairs(data, bins):
    """(low, high) per piece: a proper waveform (the real shape) for drawing."""
    n = len(data)
    lo_hi = np.zeros((max(bins, 0), 2), dtype=np.float32)
    if n == 0 or bins <= 0:
        return lo_hi
    d = np.asarray(data, dtype=np.float32)
    edges = np.linspace(0, n, bins + 1).astype(np.int64)
    for i in range(bins):
        a, b = edges[i], max(edges[i + 1], edges[i] + 1)
        if a < n:
            seg = d[a:b]
            lo_hi[i, 0], lo_hi[i, 1] = seg.min(), seg.max()
    return lo_hi


# ============================================================================================ reading and writing files
# ============================================================================================ effects (pure functions)
FADE_CURVES = {"smooth": "Smooth (natural)", "linear": "Straight line", "fast": "Quick at first", "slow": "Slow at first"}
EQ_BANDS = (("Bass", 100.0), ("Low mid", 400.0), ("Mid", 1500.0), ("High mid", 4000.0), ("Treble", 10000.0))   # name, centre in Hz
EQ_PRESETS = {
    "Flat": (0, 0, 0, 0, 0),
    "Voice clarity": (-4, -1, 2, 4, 1),
    "Warm": (3, 2, 0, -2, -3),
    "Bright": (-2, -1, 0, 3, 5),
    "Less boom": (-6, -2, 0, 0, 0),
    "Phone call": (-12, -3, 4, 3, -10),
}


def fade_curve(n, kind="smooth"):
    """n gain values from 0 to 1 (a fade in); use [::-1] for a fade out."""
    t = np.linspace(0.0, 1.0, max(1, n), dtype=np.float32)
    if kind == "linear":
        return t
    if kind == "fast":
        return np.sqrt(t)
    if kind == "slow":
        return t ** 3
    return (0.5 - 0.5 * np.cos(np.pi * t)).astype(np.float32)           # smooth: a half cosine, no click at either end


def compress_audio(x, threshold_db=-18.0, ratio=3.0, attack_ms=10.0, release_ms=120.0, makeup_db=None, rate=RATE):
    """A simple feed-forward compressor: sound above the threshold is turned down by `ratio` (3:1 = every 3 dB above the
    threshold become 1 dB). The make-up gain brings the loudness back (None = automatic, so the peaks end up where they were)."""
    x = np.asarray(x, dtype=np.float32)
    if not len(x):
        return x
    ratio = max(1.0, float(ratio))
    env = np.abs(x)
    # follow the level with an attack / release smoother, done block-wise (fast enough for minutes of sound)
    hop = max(1, int(rate * 0.002))
    n_blocks = (len(env) + hop - 1) // hop
    pad = np.zeros(n_blocks * hop - len(env), dtype=np.float32)
    blocks = np.concatenate((env, pad)).reshape(n_blocks, hop).max(axis=1)
    a_att = math.exp(-hop / (rate * max(0.5, attack_ms) / 1000.0))
    a_rel = math.exp(-hop / (rate * max(1.0, release_ms) / 1000.0))
    sm = np.empty(n_blocks, dtype=np.float32)
    level = 0.0
    for k in range(n_blocks):
        b = float(blocks[k])
        coef = a_att if b > level else a_rel
        level = coef * level + (1.0 - coef) * b
        sm[k] = level
    db = 20.0 * np.log10(np.maximum(sm, 1e-6))
    over = np.maximum(db - threshold_db, 0.0)
    gain_db = -over * (1.0 - 1.0 / ratio)
    g = from_db(gain_db).astype(np.float32)
    g_full = np.repeat(g, hop)[: len(x)]
    out = x * g_full
    if makeup_db is None:
        before = float(np.percentile(np.abs(x), 99.5))            # a few stray peaks must not decide how much to lift
        after = float(np.percentile(np.abs(out), 99.5))
        makeup = (before / after) if after > 1e-6 else 1.0
        makeup = min(makeup, 8.0)
    else:
        makeup = from_db(makeup_db)
    return np.clip(out * makeup, -1.0, 1.0).astype(np.float32)


def _peaking(f0, gain_db, q, rate):
    """Biquad coefficients (b, a) of a peaking EQ band (the RBJ cookbook)."""
    A = 10 ** (gain_db / 40.0)
    w0 = 2 * math.pi * min(f0, rate * 0.45) / rate
    alpha = math.sin(w0) / (2 * q)
    b = [1 + alpha * A, -2 * math.cos(w0), 1 - alpha * A]
    a = [1 + alpha / A, -2 * math.cos(w0), 1 - alpha / A]
    return np.array(b) / a[0], np.array(a) / a[0]


def _shelf(f0, gain_db, rate, high):
    A = 10 ** (gain_db / 40.0)
    w0 = 2 * math.pi * min(f0, rate * 0.45) / rate
    cs, sn = math.cos(w0), math.sin(w0)
    alpha = sn / 2 * math.sqrt(2.0)
    t = 2 * math.sqrt(A) * alpha
    if not high:
        b = [A * ((A + 1) - (A - 1) * cs + t), 2 * A * ((A - 1) - (A + 1) * cs), A * ((A + 1) - (A - 1) * cs - t)]
        a = [(A + 1) + (A - 1) * cs + t, -2 * ((A - 1) + (A + 1) * cs), (A + 1) + (A - 1) * cs - t]
    else:
        b = [A * ((A + 1) + (A - 1) * cs + t), -2 * A * ((A - 1) + (A + 1) * cs), A * ((A + 1) + (A - 1) * cs - t)]
        a = [(A + 1) - (A - 1) * cs + t, 2 * ((A - 1) - (A + 1) * cs), (A + 1) - (A - 1) * cs - t]
    return np.array(b) / a[0], np.array(a) / a[0]


def _biquad(x, b, a):
    try:
        from scipy.signal import lfilter
        return lfilter(b, a, x).astype(np.float32)
    except Exception:                                      # noqa: BLE001 - without scipy: a plain loop (slow, but right)
        y = np.zeros(len(x), dtype=np.float64)
        x1 = x2 = y1 = y2 = 0.0
        for n, v in enumerate(x.astype(np.float64)):
            o = b[0] * v + b[1] * x1 + b[2] * x2 - a[1] * y1 - a[2] * y2
            x2, x1, y2, y1 = x1, v, y1, o
            y[n] = o
        return y.astype(np.float32)


def equalize(x, gains_db, rate=RATE):
    """A five band equaliser (EQ_BANDS): gains in dB, -12 .. +12 each. Bass and treble are shelves, the rest are bells."""
    x = np.asarray(x, dtype=np.float32)
    out = x
    for k, ((_name, f0), g) in enumerate(zip(EQ_BANDS, gains_db)):
        g = max(-18.0, min(18.0, float(g)))
        if abs(g) < 0.05:
            continue
        if k == 0:
            b, a = _shelf(f0 * 1.5, g, rate, high=False)
        elif k == len(EQ_BANDS) - 1:
            b, a = _shelf(f0 * 0.6, g, rate, high=True)
        else:
            b, a = _peaking(f0, g, 1.0, rate)
        out = _biquad(out, b, a)
    return np.clip(out, -1.0, 1.0).astype(np.float32)


def spectrogram(x, rate=RATE, width=400, height=96, fmax=12000.0, floor_db=-90.0):
    """A picture of the sound: rows = pitch (low at the bottom, up to fmax Hz), columns = time. Returns a uint8 array
    (height, width) of 0..255 loudness. Pure numpy, so it also works in the tests."""
    x = np.asarray(x, dtype=np.float32)
    width, height = max(1, int(width)), max(2, int(height))
    if len(x) < 64:
        return np.zeros((height, width), dtype=np.uint8)
    nfft = 1024
    win = np.hanning(nfft).astype(np.float32)
    # one frame per column, taken evenly over the whole piece
    centres = np.linspace(nfft // 2, max(nfft // 2, len(x) - nfft // 2 - 1), width)
    xp = np.concatenate((np.zeros(nfft // 2, dtype=np.float32), x, np.zeros(nfft // 2, dtype=np.float32)))
    idx = centres.astype(np.int64)[:, None] + np.arange(nfft)[None, :]
    frames = xp[np.clip(idx, 0, len(xp) - 1)] * win[None, :]
    mag = np.abs(np.fft.rfft(frames, axis=1)) / (nfft / 4.0)
    freqs = np.fft.rfftfreq(nfft, 1.0 / rate)
    top = int(np.searchsorted(freqs, min(fmax, rate / 2.0)))
    mag = mag[:, 1:max(top, 3)]                                     # (width, bins)
    bins = mag.shape[1]
    # squeeze / stretch the bins onto `height` rows (a log-ish axis would be nicer, but a straight one shows speech well)
    src = np.linspace(0, bins - 1, height)
    lo = np.floor(src).astype(int)
    hi = np.minimum(lo + 1, bins - 1)
    fr = (src - lo)[None, :]
    rows = mag[:, lo] * (1 - fr) + mag[:, hi] * fr                  # (width, height)
    db = 20.0 * np.log10(np.maximum(rows, 1e-9))
    img = np.clip((db - floor_db) / (-floor_db), 0.0, 1.0)
    return (img.T[::-1] * 255).astype(np.uint8)


def spectrogram_colors(gray):
    """A 0..255 loudness picture as an RGB uint8 picture (dark blue -> purple -> orange -> yellow)."""
    t = gray.astype(np.float32) / 255.0
    r = np.clip(t * 2.2 - 0.35, 0, 1)
    g = np.clip(t * 2.0 - 1.0, 0, 1) ** 1.2
    b = np.clip(0.25 + t * 1.2, 0, 1) * np.clip(1.6 - t * 1.6, 0, 1) + np.clip(t - 0.9, 0, 1) * 2
    return (np.stack((r, g, np.clip(b, 0, 1)), axis=-1) * 255).astype(np.uint8)


def find_ffmpeg():
    try:
        from toolbox_app import core
        return core.find_ffmpeg()
    except Exception:  # noqa: BLE001
        return None


def decode_file(path, ffmpeg=None):
    """Any sound (or the sound of a video) -> mono float32 at 48 kHz."""
    path = str(path)
    if not os.path.isfile(path):
        raise RecorderError("That file isn't there any more.")
    if path.lower().endswith(".wav"):
        got = _read_wav(path)
        if got is not None:
            return got
    ff = ffmpeg or find_ffmpeg()
    if not ff:
        raise RecorderError("This kind of file needs ffmpeg, and it wasn't found. (WAV files open without it.)")
    cmd = [ff, "-nostdin", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=1800, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RecorderError(f"Couldn't read that file ({e}).") from None
    if r.returncode != 0 or not r.stdout:
        msg = (r.stderr or b"").decode("utf-8", "replace").strip().splitlines()
        raise RecorderError("That file has no sound I can read" + (f" ({msg[-1][:120]})." if msg else "."))
    return np.frombuffer(r.stdout[: len(r.stdout) // 4 * 4], dtype="<f4").astype(np.float32).copy()


def _read_wav(path):
    try:
        with wave.open(path, "rb") as w:
            ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            raw = w.readframes(n)
    except (wave.Error, EOFError, OSError):
        return None
    if width == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 1:
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 4:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        return None
    if ch > 1:
        x = x[: len(x) // ch * ch].reshape(-1, ch).mean(axis=1)
    return resample(x, rate, RATE)


def resample(x, rate_in, rate_out=RATE):
    x = np.asarray(x, dtype=np.float32)
    if rate_in == rate_out or len(x) == 0:
        return x
    n_out = int(round(len(x) * rate_out / rate_in))
    return np.interp(np.linspace(0, len(x) - 1, n_out), np.arange(len(x)), x).astype(np.float32)


def to_int16(x):
    return (np.clip(np.nan_to_num(x), -1.0, 1.0) * 32767.0).astype("<i2")


def wav_bytes(x, rate=RATE):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(to_int16(x).tobytes())
    return buf.getvalue()


def write_wav(path, x):
    Path(path).write_bytes(wav_bytes(x))


# ============================================================================================ the project
class Project:
    def __init__(self):
        self.tracks = []
        self.undo_stack, self.redo_stack = [], []
        self.clipboard = None                   # a numpy array
        self.dirty = False
        self.path = ""                          # where it was saved as a project
        self._color_i = 0

    # ---- undo
    def _snapshot(self):
        return [t.copy() for t in self.tracks]

    def checkpoint(self):
        self.undo_stack.append(self._snapshot())
        del self.undo_stack[:-MAX_UNDO]
        self.redo_stack.clear()
        self.dirty = True

    def can_undo(self):
        return bool(self.undo_stack)

    def can_redo(self):
        return bool(self.redo_stack)

    def undo(self):
        if not self.undo_stack:
            return False
        self.redo_stack.append(self._snapshot())
        self.tracks = self.undo_stack.pop()
        self.dirty = True
        return True

    def redo(self):
        if not self.redo_stack:
            return False
        self.undo_stack.append(self._snapshot())
        self.tracks = self.redo_stack.pop()
        self.dirty = True
        return True

    # ---- tracks
    def next_color(self):
        c = COLORS[self._color_i % len(COLORS)]
        self._color_i += 1
        return c

    def add_track(self, name, data, offset=0.0):
        self.checkpoint()
        t = Track(name, data, offset, color=self.next_color())
        self.tracks.append(t)
        return len(self.tracks) - 1

    def remove_track(self, i):
        if 0 <= i < len(self.tracks):
            self.checkpoint()
            del self.tracks[i]
            return True
        return False

    def duplicate_track(self, i):
        t = self.tracks[i]
        self.checkpoint()
        c = t.copy()
        c.name = t.name + " (copy)"
        c.color = self.next_color()
        self.tracks.insert(i + 1, c)
        return i + 1

    def rename_track(self, i, name):
        name = (name or "").strip()
        if 0 <= i < len(self.tracks) and name:
            self.checkpoint()
            self.tracks[i].name = name[:60]

    def set_track(self, i, **props):
        """gain / mute / solo / offset (no undo step for these: they are mixer knobs)."""
        t = self.tracks[i]
        if "gain" in props:
            t.gain = float(min(max(props["gain"], 0.0), 4.0))
        if "mute" in props:
            t.mute = bool(props["mute"])
        if "solo" in props:
            t.solo = bool(props["solo"])
        if "offset" in props:
            t.offset = max(0.0, float(props["offset"]))
        self.dirty = True

    def length(self):
        return max((t.end for t in self.tracks), default=0.0)

    # ---- selection helpers
    def _range(self, i, a, b):
        """(first, last) sample of a time range (seconds on the project's timeline) inside track i."""
        t = self.tracks[i]
        n = len(t.data)
        lo = int(round((min(a, b) - t.offset) * RATE))
        hi = int(round((max(a, b) - t.offset) * RATE))
        lo, hi = min(max(lo, 0), n), min(max(hi, 0), n)
        return lo, hi

    def has_selection(self, i, a, b):
        lo, hi = self._range(i, a, b)
        return hi - lo > 0

    def _replace(self, i, lo, hi, piece, new_offset=None):
        t = self.tracks[i]
        t.data = np.concatenate((t.data[:lo], np.asarray(piece, dtype=np.float32), t.data[hi:])).astype(np.float32)
        if new_offset is not None:
            t.offset = new_offset

    # ---- editing
    def copy(self, i, a, b):
        lo, hi = self._range(i, a, b)
        if hi - lo <= 0:
            return False
        self.clipboard = self.tracks[i].data[lo:hi].copy()
        return True

    def cut(self, i, a, b):
        lo, hi = self._range(i, a, b)
        if hi - lo <= 0:
            return False
        self.checkpoint()
        self.clipboard = self.tracks[i].data[lo:hi].copy()
        self._replace(i, lo, hi, np.zeros(0, dtype=np.float32))
        return True

    def delete(self, i, a, b):
        lo, hi = self._range(i, a, b)
        if hi - lo <= 0:
            return False
        self.checkpoint()
        self._replace(i, lo, hi, np.zeros(0, dtype=np.float32))
        return True

    def paste(self, i, at):
        if self.clipboard is None or not len(self.clipboard):
            return False
        t = self.tracks[i]
        self.checkpoint()
        pos = int(round((at - t.offset) * RATE))
        if pos < 0:                                   # before the start: the track starts earlier
            t.data = np.concatenate((np.zeros(-pos, dtype=np.float32), t.data))
            t.offset = max(0.0, at)
            pos = 0
        if pos > len(t.data):
            t.data = np.concatenate((t.data, np.zeros(pos - len(t.data), dtype=np.float32)))
        t.data = np.concatenate((t.data[:pos], self.clipboard, t.data[pos:])).astype(np.float32)
        return True

    def paste_as_track(self, at=0.0):
        if self.clipboard is None or not len(self.clipboard):
            return -1
        return self.add_track("Pasted", self.clipboard.copy(), at)

    def trim_to(self, i, a, b):
        """Keep only the selection."""
        lo, hi = self._range(i, a, b)
        if hi - lo <= 0:
            return False
        self.checkpoint()
        t = self.tracks[i]
        t.data = t.data[lo:hi].copy()
        t.offset = t.offset + lo / RATE
        return True

    def split(self, i, at):
        """Cut the track in two at a time; the second part becomes a new track."""
        t = self.tracks[i]
        pos = int(round((at - t.offset) * RATE))
        if pos <= 0 or pos >= len(t.data):
            return -1
        self.checkpoint()
        second = Track(t.name + " (2)", t.data[pos:].copy(), t.offset + pos / RATE, t.gain, t.mute, False, self.next_color())
        t.data = t.data[:pos].copy()
        self.tracks.insert(i + 1, second)
        return i + 1

    def silence(self, i, a, b):
        lo, hi = self._range(i, a, b)
        if hi - lo <= 0:
            return False
        self.checkpoint()
        self._replace(i, lo, hi, np.zeros(hi - lo, dtype=np.float32))
        return True

    def insert_silence(self, i, at, seconds):
        t = self.tracks[i]
        n = int(round(max(0.0, seconds) * RATE))
        if n <= 0:
            return False
        pos = min(max(int(round((at - t.offset) * RATE)), 0), len(t.data))
        self.checkpoint()
        self._replace(i, pos, pos, np.zeros(n, dtype=np.float32))
        return True

    # ---- effects (on a selection, or on the whole track when there is no selection)
    def _span(self, i, a, b):
        t = self.tracks[i]
        if a is None or b is None or abs(b - a) < 1.0 / RATE:
            return 0, len(t.data)
        return self._range(i, a, b)

    def apply(self, i, a, b, fn, label=""):
        """Run fn(samples) -> samples of the same length on the selection. Returns the number of samples changed."""
        lo, hi = self._span(i, a, b)
        if hi - lo <= 0:
            return 0
        piece = np.asarray(fn(self.tracks[i].data[lo:hi].copy()), dtype=np.float32)
        if len(piece) != hi - lo:                     # an effect with a tail (echo...) is cut / padded back to size
            piece = piece[: hi - lo] if len(piece) > hi - lo else np.concatenate((piece, np.zeros(hi - lo - len(piece), dtype=np.float32)))
        self.checkpoint()
        self._replace(i, lo, hi, piece)
        return hi - lo

    def amplify(self, i, a, b, db):
        g = from_db(db)
        return self.apply(i, a, b, lambda x: np.clip(x * g, -1.0, 1.0))

    def normalize(self, i, a, b, peak_db=-1.0, remove_dc=True):
        def fn(x):
            if remove_dc and len(x):
                x = x - x.mean()
            m = float(np.abs(x).max()) if len(x) else 0.0
            return x if m < 1e-6 else x * (from_db(peak_db) / m)
        return self.apply(i, a, b, fn)

    def fade_in(self, i, a, b, seconds=None, curve=None):
        """Fade in over the selection (or the whole track). `seconds` fades only that much of the start of it."""
        return self.apply(i, a, b, lambda x: self._fade(x, seconds, curve, True))

    def fade_out(self, i, a, b, seconds=None, curve=None):
        return self.apply(i, a, b, lambda x: self._fade(x, seconds, curve, False))

    @staticmethod
    def _fade(x, seconds, curve, fade_in):
        if curve is None:                                           # the original shape, kept for old callers
            n = len(x)
            ramp = np.linspace(0.0, 1.0, n, dtype=np.float32) ** 1.5
            return x * (ramp if fade_in else ramp[::-1])
        n = len(x) if not seconds else min(len(x), max(1, int(round(seconds * RATE))))
        ramp = fade_curve(n, curve)
        out = x.copy()
        if fade_in:
            out[:n] = out[:n] * ramp
        else:
            out[len(x) - n:] = out[len(x) - n:] * ramp[::-1]
        return out

    def compress(self, i, a, b, threshold_db=-18.0, ratio=3.0, attack_ms=10.0, release_ms=120.0, makeup_db=None):
        """Even out the loudness: loud parts are turned down, then the whole is made up to loudness again."""
        return self.apply(i, a, b, lambda x: compress_audio(x, threshold_db, ratio, attack_ms, release_ms, makeup_db))

    def equalize(self, i, a, b, gains_db):
        """The five band equaliser (EQ_BANDS) on the selection."""
        return self.apply(i, a, b, lambda x: equalize(x, gains_db))

    def reverse(self, i, a, b):
        return self.apply(i, a, b, lambda x: x[::-1].copy())

    def invert(self, i, a, b):
        return self.apply(i, a, b, lambda x: -x)

    def remove_noise(self, i, a, b, amount=60.0):
        from toolbox_app import voice_engine as ve
        return self.apply(i, a, b, lambda x: ve.VoiceChain([{"fx": "denoise", "p": {"amount": amount}}]).process_all(x))

    def cut_silence(self, i, threshold_db=-45.0, keep=0.15):
        """Shorten every pause longer than `keep` seconds (gaps below the threshold) to `keep` seconds."""
        t = self.tracks[i]
        x = t.data
        if not len(x):
            return 0
        win = int(RATE * 0.02)
        nwin = len(x) // win
        if nwin < 2:
            return 0
        rms = np.sqrt((x[: nwin * win].reshape(nwin, win) ** 2).mean(axis=1))
        quiet = rms < from_db(threshold_db)
        keep_w = max(1, int(round(keep / 0.02)))
        out, run = [], 0
        for k in range(nwin):
            if quiet[k]:
                run += 1
                if run > keep_w:
                    continue
            else:
                run = 0
            out.append(x[k * win:(k + 1) * win])
        out.append(x[nwin * win:])
        new = np.concatenate(out).astype(np.float32)
        removed = len(x) - len(new)
        if removed <= 0:
            return 0
        self.checkpoint()
        t.data = new
        return removed / RATE

    def change_speed(self, i, a, b, factor):
        """Faster / slower (the pitch changes with it, like a tape)."""
        lo, hi = self._span(i, a, b)
        if hi - lo <= 0 or factor <= 0:
            return 0
        x = self.tracks[i].data[lo:hi]
        n = max(1, int(round(len(x) / factor)))
        y = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
        self.checkpoint()
        self._replace(i, lo, hi, y)
        return n

    def apply_voice(self, i, a, b, preset=None, spec=None):
        """Change a track (or the selection) with the voice changer: a preset name from voice_engine, or a chain spec."""
        from toolbox_app import voice_engine as ve
        if spec is None:
            if preset not in ve.VOICE_PRESETS:
                raise RecorderError("That voice isn't in the voice changer.")
            spec = ve.preset_spec(preset)
        lo, hi = self._span(i, a, b)
        if hi - lo <= 0:
            return 0
        chain = ve.VoiceChain(spec)
        delay = int(chain.latency_ms() * RATE / 1000.0) if chain.active() else 0
        x = self.tracks[i].data[lo:hi]
        padded = np.concatenate((x, np.zeros(delay + int(RATE * 0.3), dtype=np.float32)))        # room for the effect's delay and echo tail
        y = chain.process_all(padded)[delay:delay + (hi - lo)]                                    # cancel the effect's own delay
        self.checkpoint()
        self._replace(i, lo, hi, y)
        return hi - lo

    def replace_with(self, i, a, b, new_data):
        """Swap the selection (or the whole track) for new sound (a converted take, for example)."""
        lo, hi = self._span(i, a, b)
        self.checkpoint()
        self._replace(i, lo, hi, np.asarray(new_data, dtype=np.float32))
        return len(new_data)

    def punch_in(self, i, a, b, new_data):
        """Punch-in recording: the sound taken between a and b seconds (on the track's clock) is replaced by `new_data`.
        The new take is made to fit that window exactly (a shorter take is padded with silence, a longer one is cut), so
        everything after it stays where it was. Returns the number of samples written."""
        t = self.tracks[i]
        lo = int(round((a - t.offset) * RATE))
        hi = int(round((b - t.offset) * RATE))
        if hi <= lo:
            return 0
        new = np.asarray(new_data, dtype=np.float32)
        n = hi - lo
        new = new[:n] if len(new) >= n else np.concatenate((new, np.zeros(n - len(new), dtype=np.float32)))
        self.checkpoint()
        if lo < 0:                                    # the window starts before the track: it grows to the left
            t.data = np.concatenate((np.zeros(-lo, dtype=np.float32), t.data))
            t.offset = max(0.0, t.offset + lo / RATE)
            hi -= lo
            lo = 0
        if hi > len(t.data):
            t.data = np.concatenate((t.data, np.zeros(hi - len(t.data), dtype=np.float32)))
        t.data = np.concatenate((t.data[:lo], new, t.data[hi:])).astype(np.float32)
        return n

    def add_converted(self, i, a, b, new_data, label):
        """Put converted sound on a NEW track next to the original (so nothing is lost)."""
        lo, hi = self._span(i, a, b)
        t = self.tracks[i]
        self.checkpoint()
        new = Track(f"{t.name} ({label})", np.asarray(new_data, dtype=np.float32), t.offset + lo / RATE, t.gain, False, False, self.next_color())
        # the old sound must not play together with the new one (two versions of the same voice at once sound like a smeared echo and
        # make a conversion seem to do nothing): the whole track is muted, a converted piece is silenced in the original (Undo brings it back)
        if lo <= 0 and hi >= len(t.data):
            t.mute = True
        else:
            t.data = t.data.copy()
            t.data[lo:hi] = 0.0
        self.tracks.insert(i + 1, new)
        return i + 1

    # ---- mixing
    def mixdown(self, a=0.0, b=None):
        """All tracks (with gain / mute / solo) as one mono sound between a and b seconds."""
        end = self.length() if b is None else b
        n = max(0, int(round((end - a) * RATE)))
        out = np.zeros(n, dtype=np.float32)
        solo = any(t.solo for t in self.tracks)
        for t in self.tracks:
            if t.mute or (solo and not t.solo):
                continue
            start = int(round((t.offset - a) * RATE))
            src_lo = max(0, -start)
            dst_lo = max(0, start)
            m = min(len(t.data) - src_lo, n - dst_lo)
            if m > 0:
                out[dst_lo:dst_lo + m] += t.data[src_lo:src_lo + m] * t.gain
        return out

    # ---- measuring
    def stats(self, i, a=None, b=None):
        lo, hi = self._span(i, a, b)
        x = self.tracks[i].data[lo:hi]
        if not len(x):
            return {"peak_db": -90.0, "rms_db": -90.0, "seconds": 0.0, "clipped": 0}
        return {"peak_db": to_db(np.abs(x).max()), "rms_db": to_db(np.sqrt(np.mean(x.astype(np.float64) ** 2))),
                "seconds": len(x) / RATE, "clipped": int((np.abs(x) >= 0.999).sum())}

    # ---- saving / opening a project (a zip: project.json and one .npy per track)
    def save(self, path):
        path = str(path)
        meta = {"version": 1, "tracks": [t.info() for t in self.tracks]}
        tmp = path + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("project.json", json.dumps(meta, indent=1))
            for k, t in enumerate(self.tracks):
                buf = io.BytesIO()
                np.save(buf, t.data.astype(np.float32), allow_pickle=False)
                z.writestr(f"track{k}.npy", buf.getvalue())
        os.replace(tmp, path)
        self.path = path
        self.dirty = False

    @classmethod
    def load(cls, path):
        p = cls()
        try:
            with zipfile.ZipFile(str(path)) as z:
                meta = json.loads(z.read("project.json").decode("utf-8"))
                for k, info in enumerate(meta.get("tracks", [])[:64]):
                    data = np.load(io.BytesIO(z.read(f"track{k}.npy")), allow_pickle=False).astype(np.float32).ravel()
                    p.tracks.append(Track(str(info.get("name", f"Track {k + 1}"))[:60], data, float(info.get("offset", 0.0)),
                                          float(info.get("gain", 1.0)), bool(info.get("mute", False)), bool(info.get("solo", False)),
                                          str(info.get("color") or COLORS[k % len(COLORS)])))
        except (zipfile.BadZipFile, KeyError, ValueError, OSError, json.JSONDecodeError):
            raise RecorderError("That isn't a recording project Toolbox can open.") from None
        p.path = str(path)
        p._color_i = len(p.tracks)
        return p

    # ---- exporting
    def export(self, path, a=0.0, b=None, ffmpeg=None, fmt=None):
        """Mix everything down into a sound file. WAV needs nothing; the other formats go through ffmpeg."""
        x = self.mixdown(a, b)
        if not len(x):
            raise RecorderError("There's nothing to export yet.")
        peak = float(np.abs(x).max())
        if peak > 1.0:
            x = x / peak                       # never clip the file: bring it back to full scale
        fmt = (fmt or Path(path).suffix.lstrip(".") or "wav").lower()
        if fmt == "wav":
            write_wav(path, x)
            return str(path)
        if fmt not in EXPORT_FORMATS:
            raise RecorderError(f"I can't make .{fmt} files. Pick one of: " + ", ".join(EXPORT_FORMATS) + ".")
        ff = ffmpeg or find_ffmpeg()
        if not ff:
            raise RecorderError("Exporting this format needs ffmpeg, and it wasn't found. WAV works without it.")
        codec = {"mp3": ["-c:a", "libmp3lame", "-q:a", "2"], "flac": ["-c:a", "flac"], "ogg": ["-c:a", "libvorbis", "-q:a", "5"],
                 "m4a": ["-c:a", "aac", "-b:a", "192k"]}[fmt]
        cmd = [ff, "-nostdin", "-y", "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-"] + codec + [str(path)]
        try:
            r = subprocess.run(cmd, input=to_int16(x).tobytes(), capture_output=True, timeout=1800, creationflags=NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise RecorderError(f"Exporting failed ({e}).") from None
        if r.returncode != 0 or not os.path.isfile(path):
            raise RecorderError("Exporting failed: " + ((r.stderr or b"").decode("utf-8", "replace").strip().splitlines() or ["unknown"])[-1][:140])
        return str(path)


# ============================================================================================ recording
class Recorder:
    """Records a microphone into a growing array. `backend` is the Toolbox sound backend (PawBackend or a fake);
    the sound comes in on its own thread, so reading `level` / `seconds` is always safe."""
    MAX_SECONDS = 4 * 3600

    def __init__(self, backend, device):
        from toolbox_app import audio_engine as ae
        self.backend, self.device = backend, device
        self.conv = ae.Converter(device.channels, device.rate, 1, RATE)
        self._chunks = []
        self._n = 0
        self._lock = threading.Lock()
        self.level = 0.0
        self.peak = 0.0
        self.handle = None
        self.recording = False
        self.paused = False
        self.clipped = 0
        self.started = 0.0
        self.last_data = 0.0

    def start(self):
        if self.recording:
            return
        try:
            self.handle = self.backend.open_capture(self.device, self._on_data, 1024)
        except Exception as e:  # noqa: BLE001
            raise RecorderError(f"Couldn't listen to \"{self.device.name}\": {e}") from None
        self.recording = True
        self.started = time.time()

    def _on_data(self, data):
        if not self.recording or self.paused:
            return
        try:
            pcm = np.frombuffer(self.conv.convert(data), dtype="<i2")
        except Exception:  # noqa: BLE001
            return
        x = pcm.astype(np.float32) / 32768.0
        if not len(x):
            return
        m = float(np.abs(x).max())
        with self._lock:
            if self._n < self.MAX_SECONDS * RATE:
                self._chunks.append(x)
                self._n += len(x)
            self.level = m
            self.peak = max(self.peak, m)
            if m >= 0.999:
                self.clipped += 1
            self.last_data = time.time()

    @property
    def seconds(self):
        with self._lock:
            return self._n / RATE

    def pause(self, on=True):
        self.paused = bool(on)

    def stop(self):
        """Stop and return everything heard as one array."""
        self.recording = False
        h, self.handle = self.handle, None
        if h is not None:
            try:
                h.close()
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            data = np.concatenate(self._chunks) if self._chunks else np.zeros(0, dtype=np.float32)
            self._chunks = []
            self._n = 0
        return data

    def silent_for(self):
        """Seconds since any sound arrived while recording (to tell the person when the microphone gives nothing)."""
        if not self.recording:
            return 0.0
        return time.time() - (self.last_data or self.started)


# ============================================================================================ playing
class Player:
    """Plays a mono array on an output device from a position; `position` is the time being heard."""

    def __init__(self, backend, device):
        from toolbox_app import audio_engine as ae
        self.backend, self.device = backend, device
        self.conv = ae.Converter(1, RATE, device.channels, device.rate)
        self.playing = False
        self.start_at = 0.0
        self._pos = 0
        self._thread = None
        self._stop = threading.Event()
        self.error = ""
        self.level = 0.0
        self.on_end = None

    @property
    def position(self):
        return self.start_at + self._pos / RATE

    def play(self, x, start=0.0):
        self.stop()
        self.error = ""
        self._stop.clear()
        x = np.asarray(x, dtype=np.float32)
        first = min(max(int(start * RATE), 0), len(x))
        self.start_at, self._pos = first / RATE, 0
        data = x[first:]
        if not len(data):
            return False
        self.playing = True
        self._thread = threading.Thread(target=self._run, args=(data,), daemon=True)
        self._thread.start()
        return True

    def _run(self, data):
        h = None
        try:
            h = self.backend.open_playback(self.device, 1024)
            step = 1024
            for i in range(0, len(data), step):
                if self._stop.is_set():
                    break
                block = data[i:i + step]
                self.level = float(np.abs(block).max()) if len(block) else 0.0
                h.write(self.conv.convert(to_int16(block).tobytes()))
                self._pos = i + len(block)
        except Exception as e:  # noqa: BLE001
            self.error = f"Couldn't play the sound: {e}"
        finally:
            if h is not None:
                try:
                    h.close()
                except Exception:  # noqa: BLE001
                    pass
            self.playing = False
            self.level = 0.0
            cb = self.on_end
            if cb is not None and not self._stop.is_set():
                try:
                    cb()
                except Exception:  # noqa: BLE001
                    pass

    def stop(self):
        self._stop.set()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout=3)
        self.playing = False
        self._thread = None


# ============================================================================================ converting with RVC
def rvc_convert(data, voice_path, provider=None):
    """A mono 48 kHz array through an RVC voice model -> mono 48 kHz array. `provider` is a character_engine.Rvc (or a fake)."""
    from toolbox_app import audio_engine as ae
    from toolbox_app import character_engine as ce
    data = np.asarray(data, dtype=np.float32)
    if len(data) < RATE // 5:
        raise RecorderError("That piece is too short to convert (pick at least a second).")
    prov = provider or ce.Rvc()
    st = np.repeat(to_int16(data)[:, None], 2, axis=1)
    try:
        wav = ce.frames_to_wav16k(st)
        reply, kind = prov.change(str(voice_path), wav)
        frames = ce.decode_reply(reply, kind)
    except ce.CharError as e:
        raise RecorderError(str(e)) from None
    return (frames.astype(np.float32).mean(axis=1) / 32768.0).astype(np.float32)
