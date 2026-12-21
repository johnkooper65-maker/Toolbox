"""Sounds of the Mini arcade. The sound effects are from the public Kenney audio packs (see arcade_sound_data.py), kept inside the
program; they are played with winsound on Windows and not at all anywhere else (the tests only look at what would be played).

A short sound never cuts off a more important one that is still playing (the game-over jingle, a win)."""
import base64
import random
import time
import zlib

from toolbox_app import sfx34

ENABLED = [True]
VOLUME = [0.7]                                  # 0.0 - 1.0, the slider on the Mini arcade's main menu
DEFAULT_VOLUME = 70                             # in percent
PRIORITY = {"s_jackpot": 3, "s_transcend": 3, "s_achieve": 2, "s_good2": 2, "s_catch": 2, "win": 3, "gameover": 3, "die": 3, "jackpot": 3, "start": 2, "explode": 2, "boom": 2, "power": 2, "ghost": 2, "levelup": 2,
            "drain": 2, "fruit": 2, "merge": 2}
HISTORY = []                                    # the last sounds asked for (for the tests)
_CACHE = {}
_BUSY = [0.0, 0]
_LAST = {}                                       # when each sound was last played (a sound is not repeated within MIN_GAP)
MIN_GAP = 0.05                                # when the sound that is playing ends, and how important it is


def _tables():
    from toolbox_app.arcade_sound_data import DATA
    from toolbox_app.card_sound_data import DATA as CARDS
    try:
        from toolbox_app.slots_sound_data import DATA as SLOTS            # (the synthesised sounds of the slot machine: names start with "s_")
        CARDS = dict(CARDS, **SLOTS)
    except ImportError:
        pass
    return DATA, CARDS


def names():
    d, c = _tables()
    return sorted(set(d) | set(c))


def canonical(wav):
    """The same sound as a plain 16-bit mono WAV with the usual 44-byte header. The packs' files carry an extra LIST chunk, so the
    samples did not start at byte 44 (the volume code treated the chunk names as samples and broke the file: silence)."""
    import struct
    if len(wav) < 12 or wav[:4] != b"RIFF" or wav[8:12] != b"WAVE":
        raise ValueError("not a WAV")
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(wav):
        cid, size = wav[pos:pos + 4], struct.unpack("<I", wav[pos + 4:pos + 8])[0]
        body = wav[pos + 8:pos + 8 + size]
        if cid == b"fmt ":
            fmt = body
        elif cid == b"data":
            data = body
            break
        pos += 8 + size + (size & 1)
    if fmt is None or data is None or len(fmt) < 16:
        raise ValueError("no fmt or data chunk")
    tag, channels, rate, _br, _ba, bits = struct.unpack("<HHIIHH", fmt[:16])
    if (tag, channels, bits) != (1, 1, 16):
        raise ValueError("not 16-bit mono PCM")
    data = data[:len(data) // 2 * 2]
    return (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
            + b"data" + struct.pack("<I", len(data)) + data)


def get(name):
    """The WAV bytes of a sound (None for an unknown name)."""
    if name in _CACHE:
        return _CACHE[name]
    try:
        d, c = _tables()
        raw = d.get(name) or c.get(name)
        wav = canonical(zlib.decompress(base64.b64decode("".join(raw)))) if raw else None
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
    wav = canonical(wav)                                   # the samples always start at byte 44
    body = array.array("h")
    body.frombytes(wav[44:])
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


def warm():
    """Decode every sound (and the volume copy at the current level) ahead of time, so that the first sound of a game does not stutter."""
    for n in names():
        w = get(n)
        if w:
            at_volume(n, w)


def repair():
    """The 'Fix sound' button: write every sound as a real WAV file in the data folder, make playing from those files the first choice,
    play a test sound. Returns (ok, text for the person)."""
    import os
    import sys
    if not sys.platform.startswith("win"):
        return False, "Sound is only played on Windows."
    try:
        folder = os.path.join(sfx34.sound_dir(), "arcade")
        os.makedirs(folder, exist_ok=True)
        count = 0
        for n in names():
            w = get(n)
            if w:
                with open(os.path.join(folder, n + ".wav"), "wb") as f:
                    f.write(w)
                count += 1
    except Exception as e:                                   # noqa: BLE001
        return False, f"Could not write the sound files ({e})."
    test = at_volume("menu_pick", get("menu_pick")) if get("menu_pick") else None
    if test is None:
        return False, "The built-in sounds are missing from this copy of the program."
    for how in ("file", "mem", "ps"):                        # the files first: that is the way that works on almost every PC
        sfx34.LAST["error"] = ""
        if sfx34.play(test, force=how):
            sfx34._GOOD[0] = how
            return True, f"Sound fixed ({count} sounds written to {folder}; playing by '{how}'). Did you hear a blip?"
    return False, "Windows would not play the sound (" + (sfx34.LAST["error"] or "no sound device?") + ")."


# ---------------------------------------------------------------- the card games: real card sounds instead of beeps
CARD_VARIANTS = {"card_slide": 6, "card_place": 4, "card_shove": 3, "card_fan": 2, "card_shuffle": 1, "card_pack": 1}
CARD_MAP = {                                    # the name a game asks for -> the kind of card sound that fits it
    "place": "card_place", "tile": "card_place", "good": "card_place", "good2": "card_place", "hit": "card_place", "coin": "card_place",
    "slide": "card_slide", "tick": "card_slide", "menu_move": "card_slide", "flip": "card_slide", "draw": "card_slide",
    "back": "card_shove", "error": "card_shove", "gameover": "card_shove", "die": "card_shove",
    "start": "card_shuffle", "win": "card_fan", "jackpot": "card_fan", "levelup": "card_fan", "menu_pick": "card_pack",
}
_LAST_VARIANT = {}


def card_sound(kind):
    """The name of one recording of this kind of card sound (a different one from last time, so a long run does not sound like a loop)."""
    if kind in CARD_MAP:
        kind = CARD_MAP[kind]
    n = CARD_VARIANTS.get(kind)
    if not n:
        return kind
    if n == 1:
        return kind
    pick = random.randint(1, n)
    if pick == _LAST_VARIANT.get(kind):
        pick = pick % n + 1
    _LAST_VARIANT[kind] = pick
    return f"{kind}_{pick}"


def play_card(kind):
    """Play a card sound: kind is a card sound family ("card_slide", "card_place", "card_shove", "card_fan", "card_shuffle", "card_pack") or any
    name the games used for their beeps ("good", "place", "error", ...), which is turned into the matching card sound."""
    return play(card_sound(kind))
