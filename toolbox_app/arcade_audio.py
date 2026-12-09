"""Sounds of the Mini arcade. The sound effects are from the public Kenney audio packs (see arcade_sound_data.py), kept inside the
program; they are played with winsound on Windows and not at all anywhere else (the tests only look at what would be played).

A short sound never cuts off a more important one that is still playing (the game-over jingle, a win)."""
import base64
import time
import zlib

from toolbox_app import sfx34

ENABLED = [True]
VOLUME = [0.7]                                  # 0.0 - 1.0, the slider on the Mini arcade's main menu
DEFAULT_VOLUME = 70                             # in percent
PRIORITY = {"win": 3, "gameover": 3, "die": 3, "jackpot": 3, "start": 2, "explode": 2, "boom": 2, "power": 2, "ghost": 2, "levelup": 2,
            "drain": 2, "fruit": 2, "merge": 2}
HISTORY = []                                    # the last sounds asked for (for the tests)
_CACHE = {}
_BUSY = [0.0, 0]
_LAST = {}                                       # when each sound was last played (a sound is not repeated within MIN_GAP)
MIN_GAP = 0.05                                # when the sound that is playing ends, and how important it is


def names():
    from toolbox_app.arcade_sound_data import DATA
    return sorted(DATA)


def get(name):
    """The WAV bytes of a sound (None for an unknown name)."""
    if name in _CACHE:
        return _CACHE[name]
    try:
        from toolbox_app.arcade_sound_data import DATA
        raw = DATA.get(name)
        wav = zlib.decompress(base64.b64decode("".join(raw))) if raw else None
    except Exception:                                    # noqa: BLE001 - a missing sound is not worth a crash
        wav = None
    _CACHE[name] = wav
    return wav


def seconds(wav):
    return max(0.0, (len(wav) - 44) / (sfx34.RATE * 2.0)) if wav else 0.0


def set_volume(percent):
    """The volume in percent (0-100)."""
    try:
        VOLUME[0] = max(0.0, min(1.0, float(percent) / 100.0))
    except (TypeError, ValueError):
        VOLUME[0] = DEFAULT_VOLUME / 100.0


def volume_percent():
    return int(round(VOLUME[0] * 100))


def scale_wav(wav, factor):
    """A 16-bit mono WAV with every sample multiplied by factor (the 44-byte header is kept as it is)."""
    import array
    if factor >= 0.999:
        return wav
    body = array.array("h")
    body.frombytes(wav[44:44 + (len(wav) - 44) // 2 * 2])
    body = array.array("h", (int(v * factor) for v in body))
    return wav[:44] + body.tobytes()


_SCALED = {}


def at_volume(name, wav):
    key = (name, int(round(VOLUME[0] * 20)))
    if key not in _SCALED:
        _SCALED[key] = scale_wav(wav, (key[1] / 20.0) ** 1.6)          # a gentler curve: half the slider is about a third of the loudness
    return _SCALED[key]


def set_enabled(on):
    ENABLED[0] = bool(on)


def play(name, now=None):
    """Play a sound by name. Returns True when it was started (or would be, off Windows: see HISTORY)."""
    if not ENABLED[0] or VOLUME[0] <= 0.0:
        return False
    wav = get(name)
    if not wav:
        return False
    now = time.perf_counter() if now is None else now
    if now - _LAST.get(name, -1.0) < MIN_GAP:
        return False
    prio = PRIORITY.get(name, 1)
    if now < _BUSY[0] and prio < _BUSY[1]:
        return False
    _LAST[name] = now
    _BUSY[0], _BUSY[1] = now + seconds(wav), prio
    HISTORY.append(name)
    del HISTORY[:-60]
    sfx34.play(at_volume(name, wav))
    return True
