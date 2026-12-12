"""E-learning pictures and sounds: where they are kept, putting a file in, and playing a sound or speaking a word.

Every deck has its own folder: <data>/elearning/media/<deck id>/. A card only holds the file NAME (see elearning.media_name),
so a card can never point outside that folder.

Playing is done by Windows (the "winmm" sound player for any sound file, the built-in voice for speaking). Anywhere else, and in
the tests, `Player` is replaced by a fake that only records what it was asked to play.
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys

from toolbox_app import elearning as el

SOUND_EXT = (".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".wma")
MAX_PICTURE = 900                 # pixels, the longest side: bigger pictures are made smaller when they are added
MAX_SOUND_BYTES = 25 * 1024 * 1024
MAX_PICTURE_BYTES = 40 * 1024 * 1024


class MediaError(Exception):
    pass


def deck_folder(root, deck_id):
    safe = "".join(ch for ch in str(deck_id) if ch.isalnum() or ch in "_-")
    if not safe:
        raise MediaError("This deck has no usable id.")
    return os.path.join(root, "media", safe)


def path_of(root, deck_id, name):
    """The full path of a card's picture or sound (None when it is not a usable name or the file is not there)."""
    name = el.media_name(name)
    if not name:
        return None
    path = os.path.join(deck_folder(root, deck_id), name)
    return path if os.path.isfile(path) else None


def _digest(data):
    return hashlib.sha1(data).hexdigest()[:10]


def _put(root, deck_id, stem, ext, data):
    """Write the bytes into the deck's media folder under a name made from what they are (so the same file is kept once)."""
    folder = deck_folder(root, deck_id)
    os.makedirs(folder, exist_ok=True)
    name = "%s_%s%s" % (stem, _digest(data), ext)
    path = os.path.join(folder, name)
    if not os.path.isfile(path):
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    return name


def _stem(source):
    base = os.path.splitext(os.path.basename(source))[0]
    base = "".join(ch if (ch.isalnum() or ch in "-_") else "_" for ch in base)[:30].strip("_")
    return base or "file"


def add_picture(root, deck_id, source):
    """Put a picture into the deck's media folder (made smaller when it is big). Returns the file name for the card."""
    try:
        if os.path.getsize(source) > MAX_PICTURE_BYTES:
            raise MediaError("That picture is too big (over 40 MB).")
        from PIL import Image
        im = Image.open(source)
        im.load()
    except MediaError:
        raise
    except Exception as e:                                       # noqa: BLE001 - not a picture, damaged, unreadable
        raise MediaError("Toolbox could not open that as a picture.") from e
    animated = getattr(im, "is_animated", False)
    if animated:                                                 # keep only the first picture of a GIF
        im.seek(0)
    if im.mode in ("P", "LA", "PA", "CMYK", "I;16", "I", "F"):
        im = im.convert("RGBA" if "A" in im.mode or im.mode == "P" else "RGB")
    if max(im.size) > MAX_PICTURE:
        im.thumbnail((MAX_PICTURE, MAX_PICTURE))
    out = io.BytesIO()
    has_alpha = im.mode == "RGBA" and im.getextrema()[3][0] < 255
    if has_alpha:
        im.save(out, "PNG")
        ext = ".png"
    else:
        im.convert("RGB").save(out, "JPEG", quality=88)
        ext = ".jpg"
    return _put(root, deck_id, _stem(source), ext, out.getvalue())


def add_sound(root, deck_id, source):
    """Put a sound file into the deck's media folder. Returns the file name for the card."""
    ext = os.path.splitext(source)[1].lower()
    if ext not in SOUND_EXT:
        raise MediaError("Pick a sound file (%s)." % ", ".join(SOUND_EXT))
    try:
        if os.path.getsize(source) > MAX_SOUND_BYTES:
            raise MediaError("That sound file is too big (over 25 MB).")
        with open(source, "rb") as f:
            data = f.read()
    except MediaError:
        raise
    except OSError as e:
        raise MediaError("Toolbox could not read that file.") from e
    if not data:
        raise MediaError("That sound file is empty.")
    return _put(root, deck_id, _stem(source), ext, data)


def add_bytes(root, deck_id, name, data):
    """A picture or sound that came with an imported deck (Anki, a shared deck file). Returns the stored name, or "" when it is
    not usable (wrong kind of file, too big)."""
    name = el.media_name(name)
    if not name or not data:
        return ""
    ext = os.path.splitext(name)[1].lower()
    if ext in el.PICTURE_EXT:
        if len(data) > MAX_PICTURE_BYTES:
            return ""
    elif ext in SOUND_EXT:
        if len(data) > MAX_SOUND_BYTES:
            return ""
    else:
        return ""
    return _put(root, deck_id, _stem(name), ext, data)


def files_of(deck):
    """The media file names the cards of a deck use."""
    out = []
    for c in deck.cards:
        for key in ("img", "snd"):
            if c.get(key) and c[key] not in out:
                out.append(c[key])
    return out


def delete_deck_media(root, deck_id):
    try:
        shutil.rmtree(deck_folder(root, deck_id))
        return True
    except (OSError, MediaError):
        return False


def unused(root, deck):
    """Media files in the deck's folder that no card uses any more."""
    try:
        have = os.listdir(deck_folder(root, deck.id))
    except (OSError, MediaError):
        return []
    used = set(files_of(deck))
    return [n for n in have if n not in used and not n.endswith(".tmp")]


# ------------------------------------------------------------------------------------------------ playing
class Player:
    """Plays a sound file or speaks a word. One thing at a time: a new one stops the one before."""
    alias = "toolbox_elearning"

    def __init__(self):
        self.mci = None
        self.speaker = None

    def available(self):
        return sys.platform == "win32"

    def stop(self):
        if self.speaker is not None:
            try:
                self.speaker.kill()
            except OSError:
                pass
            self.speaker = None
        if self.mci is not None:
            try:
                self.mci(f"close {self.alias}")
            except Exception:                                    # noqa: BLE001
                pass

    def _mci(self):
        if self.mci is None:
            import ctypes
            winmm = ctypes.windll.winmm

            def send(command):
                buf = ctypes.create_unicode_buffer(255)
                winmm.mciSendStringW(command, buf, 254, 0)
                return buf.value
            self.mci = send
        return self.mci

    def play(self, path):
        """Start playing a sound file (not waiting for it to end). True when it was started."""
        if not self.available() or not path or not os.path.isfile(path):
            return False
        self.stop()
        try:
            send = self._mci()
            send(f'open "{path}" alias {self.alias}')
            send(f"play {self.alias}")
            return True
        except Exception:                                        # noqa: BLE001
            return False

    def speak(self, text):
        """Say a text with Windows' own voice. True when it was started."""
        text = (text or "").strip()
        if not self.available() or not text:
            return False
        self.stop()
        script = ("Add-Type -AssemblyName System.Speech; "
                  "(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak($env:TOOLBOX_SPEAK)")
        try:
            flags = 0x08000000 if sys.platform == "win32" else 0                        # CREATE_NO_WINDOW
            self.speaker = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                                            env=dict(os.environ, TOOLBOX_SPEAK=text[:600]), creationflags=flags,
                                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except OSError:
            self.speaker = None
            return False


PLAYER = Player()
