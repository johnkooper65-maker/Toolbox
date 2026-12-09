"""Small sounds made in memory (no files shipped): an 8-bit arpeggio, a window cracking, glass breaking, a hammer knock and a
start-up chime. Played with winsound on Windows; anywhere else (and in the tests) nothing is played, the bytes are just made.
All of them return a WAV file as bytes."""
import io
import math
import random
import struct
import sys
import wave

RATE = 22050


def _wav(samples):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", max(-32767, min(32767, int(v * 32767)))) for v in samples))
    return buf.getvalue()


def square_notes(notes, note_s=0.09, volume=0.25):
    """An arpeggio of square-wave notes (Hz; 0 is a rest), the way old games beeped."""
    out = []
    for f in notes:
        n = int(RATE * note_s)
        for i in range(n):
            env = 1.0 - i / n * 0.6
            out.append(0.0 if not f else (volume * env if (i * f / RATE) % 1.0 < 0.5 else -volume * env))
    return _wav(out)


def level_up():
    return square_notes((392, 494, 587, 784, 0, 587, 784, 988), 0.08)


def crack(seed=0, seconds=0.35):
    """A short dry crack: a noise burst that dies away fast, with a click at the start."""
    rng = random.Random(seed)
    n = int(RATE * seconds)
    out = []
    for i in range(n):
        t = i / n
        env = math.exp(-t * 14)
        click = 1.0 if i < 40 else 0.0
        out.append((rng.uniform(-1, 1) * env * 0.8 + click * 0.5) * (0.55 + 0.45 * math.sin(i * 0.9)))
    return _wav(out)


def glass_break(seconds=1.1):
    """Breaking glass: a burst of noise, then a rain of small high chimes."""
    rng = random.Random(7)
    n = int(RATE * seconds)
    out = [0.0] * n
    for i in range(int(RATE * 0.12)):
        out[i] += rng.uniform(-1, 1) * math.exp(-i / (RATE * 0.04)) * 0.9
    for _ in range(26):
        start = int(rng.uniform(0.02, 0.85) * n)
        freq = rng.uniform(2200, 6500)
        length = int(RATE * rng.uniform(0.04, 0.16))
        for k in range(min(length, n - start)):
            out[start + k] += math.sin(2 * math.pi * freq * k / RATE) * math.exp(-k / (length / 4)) * rng.uniform(0.08, 0.2)
    return _wav(out)


def knock(seconds=0.22):
    """A hammer blow: a low thump with a little noise."""
    rng = random.Random(3)
    n = int(RATE * seconds)
    return _wav([(math.sin(2 * math.pi * 90 * i / RATE) * 0.8 + rng.uniform(-1, 1) * 0.3) * math.exp(-i / n * 9) for i in range(n)])


def chime():
    """A soft start-up chime (rising, bell-like)."""
    total = int(RATE * 1.9)
    out = [0.0] * total
    for freq, start, length in ((523, 0.0, 0.8), (659, 0.2, 0.8), (784, 0.4, 0.9), (1047, 0.62, 1.2)):
        s0, n = int(start * RATE), int(length * RATE)
        for k in range(min(n, total - s0)):
            out[s0 + k] += (math.sin(2 * math.pi * freq * k / RATE) + 0.4 * math.sin(4 * math.pi * freq * k / RATE)) * math.exp(-k / n * 4) * 0.18
    return _wav(out)


_KEEP = []                                                   # the buffers that are still playing (the sound card reads them after play returns)
_GOOD = [None]                                               # the way of playing that worked last: "mem", "file" or "ps"
LAST = {"how": "", "error": ""}                              # for the "Fix sound" button of the Mini arcade
SND_ASYNC, SND_NODEFAULT, SND_MEMORY, SND_FILENAME = 0x1, 0x2, 0x4, 0x20000


def sound_dir():
    """Where the sounds are kept as real files (the fallback; the 'Fix sound' button writes them)."""
    import os
    import tempfile
    try:
        from toolbox_app import core
        base = os.path.join(str(core.DATA_DIR), "sounds")
    except Exception:                                        # noqa: BLE001
        base = os.path.join(tempfile.gettempdir(), "toolbox_sounds")
    os.makedirs(base, exist_ok=True)
    return base


def wav_file(wav):
    """The sound as a file on disk (written once; the name comes from the content)."""
    import hashlib
    import os
    path = os.path.join(sound_dir(), hashlib.md5(wav).hexdigest()[:16] + ".wav")
    if not os.path.exists(path) or os.path.getsize(path) != len(wav):
        with open(path, "wb") as f:
            f.write(wav)
    return path


def _play_mem(wav):
    # winsound itself refuses SND_MEMORY together with SND_ASYNC (RuntimeError), so go to winmm directly and keep the buffer alive
    import ctypes
    buf = ctypes.create_string_buffer(bytes(wav), len(wav))
    _KEEP.append(buf)
    del _KEEP[:-12]
    fn = ctypes.windll.winmm.PlaySoundW
    fn.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
    fn.restype = ctypes.c_int
    if not fn(ctypes.addressof(buf), None, SND_MEMORY | SND_ASYNC | SND_NODEFAULT):
        raise OSError("PlaySoundW refused the sound")


def _play_file(wav):
    import winsound
    winsound.PlaySound(wav_file(wav), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)


def _play_ps(wav):
    import subprocess
    path = wav_file(wav).replace("'", "''")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", f"(New-Object Media.SoundPlayer '{path}').PlaySync()"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)


METHODS = {"mem": _play_mem, "file": _play_file, "ps": _play_ps}
ORDER = ["mem", "file", "ps"]


def play(wav, force=None):
    """Play the sound without waiting. Returns True when something was started (Windows only). If one way of playing fails the next is
    tried, and the one that worked is used first from then on."""
    if not sys.platform.startswith("win") or not wav:
        return False
    tries = [force] if force else ([_GOOD[0]] if _GOOD[0] else []) + [m for m in ORDER if m != _GOOD[0]]
    for how in tries:
        try:
            METHODS[how](wav)
        except Exception as e:                               # noqa: BLE001 - a missing sound is not worth a crash
            LAST["error"] = f"{how}: {e}"
            if _GOOD[0] == how:
                _GOOD[0] = None
            continue
        _GOOD[0] = how
        LAST["how"] = how
        return True
    return False
