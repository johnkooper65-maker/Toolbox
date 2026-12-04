"""Dynamic MP3 player: the library (imported folders/files, tags, cover art, custom albums) and the
engine that plays one track at a time.

Decoding reuses the same idea as the soundboard: ffmpeg turns whatever format the file is into a plain
48 kHz stereo wav, which is then streamed to the sound card through the same WASAPI backend as the audio
splitter (audio_engine.PawBackend) - resampled/remapped on the way out so it works on any device.  Tags and
cover art come from mutagen when it's installed; without it a track still plays, just titled by its filename
and with no picture.
"""
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

import numpy as np

from toolbox_app.audio_engine import Converter, FRAMES_PER_CHUNK, PawBackend
from toolbox_app.core import DATA_DIR, find_ffmpeg
from toolbox_app.mp3_extras import EqFilter

try:
    import mutagen
except ImportError:
    mutagen = None

RATE = 48000
CHANNELS = 2
MAX_TRACK_SECONDS = 3 * 3600                  # 3 hours: a safety cap, not a normal song length
AUDIO_EXT = {".mp3", ".flac", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".wma"}
LIBRARY_FOLDER = DATA_DIR / "mp3player"
NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0
SORTS = ("folder", "date", "alpha", "artist", "album")


class PlayerError(Exception):
    """Something the person can understand (shown as it is)."""


def playback_problem():
    """'' if music can be played here, else a plain-language reason."""
    if not sys.platform.startswith("win"):
        return "Playing music only works on Windows."
    try:
        import pyaudiowpatch  # noqa: F401
    except Exception as e:                                   # noqa: BLE001
        return f"The sound library (PyAudioWPatch) isn't available in this build: {e.__class__.__name__}"
    return ""


def clean_text(text, fallback=""):
    return re.sub(r"\s+", " ", str(text or "")).strip()[:120] or fallback


def is_audio_file(path):
    return Path(str(path)).suffix.lower() in AUDIO_EXT


def scan_folder(folder):
    """Every audio file under `folder` (recursive), sorted."""
    try:
        return sorted(p for p in Path(folder).rglob("*") if p.is_file() and is_audio_file(p))
    except OSError:
        return []


def mmss(seconds):
    s = max(0, int(round(seconds or 0)))
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# ================================================================ probing / decoding with ffmpeg
def probe_duration(path):
    """Length in seconds without decoding the whole file (reads ffmpeg's own "Duration:" line)."""
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        return 0.0
    try:
        r = subprocess.run([ffmpeg, "-nostdin", "-hide_banner", "-i", str(path)], capture_output=True,
                           text=True, timeout=20, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return 0.0
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr or "")
    if not m:
        return 0.0
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


def decode_to_wav(src, dst):
    """Write `dst` as 48 kHz stereo 16-bit wav. Raises PlayerError."""
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise PlayerError("ffmpeg wasn't found, so music can't be played (rebuild with build.bat).")
    cmd = [ffmpeg, "-nostdin", "-y", "-v", "error", "-i", str(src), "-t", str(MAX_TRACK_SECONDS),
           "-vn", "-ac", str(CHANNELS), "-ar", str(RATE), "-c:a", "pcm_s16le", str(dst)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise PlayerError(f"Couldn't decode that file: {e}") from None
    if r.returncode != 0 or not Path(dst).exists():
        tail = (r.stderr or "").strip().splitlines()[-1:] or ["unknown error"]
        raise PlayerError(f"That doesn't look like an audio file ({tail[0][:120]}).")


def read_wav(path):
    """int16 samples (frames, 2) of a wav file written by decode_to_wav."""
    with wave.open(str(path), "rb") as w:
        ch = w.getnchannels()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    data = data[: len(data) - len(data) % ch].reshape(-1, ch)
    if ch == 1:
        data = np.repeat(data, 2, axis=1)
    elif ch > 2:
        data = data[:, :2]
    return data


# ================================================================ tags & cover art
def _int(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def tag_number(value):
    """The number in a tag like "3", "03" or "3/12" (track 3 of 12); 0 when there isn't one."""
    m = re.match(r"\s*(\d+)", str(value or ""))
    return int(m.group(1)) if m else 0


def read_tags(path):
    """{"title", "artist", "album", "duration", "track", "disc", "genre", "composer", "year"} - best effort, never
    raises. track / disc are 0 when the file doesn't say."""
    title, artist, album, duration, track, disc = Path(path).stem, "", "", 0.0, 0, 0
    genre = composer = year = ""
    if mutagen is not None:
        try:
            f = mutagen.File(path, easy=True)
            if f is not None:
                if f.info is not None:
                    duration = float(getattr(f.info, "length", 0) or 0)
                title = clean_text((f.get("title") or [None])[0], Path(path).stem) if f.get("title") else title
                artist = clean_text((f.get("artist") or [""])[0]) if f.get("artist") else ""
                album = clean_text((f.get("album") or [""])[0]) if f.get("album") else ""
                track = tag_number((f.get("tracknumber") or [""])[0]) if f.get("tracknumber") else 0
                disc = tag_number((f.get("discnumber") or [""])[0]) if f.get("discnumber") else 0
                genre = clean_text((f.get("genre") or [""])[0]) if f.get("genre") else ""
                composer = clean_text((f.get("composer") or [""])[0]) if f.get("composer") else ""
                date = (f.get("date") or f.get("originaldate") or [""])[0] if (f.get("date") or f.get("originaldate")) else ""
                m = re.search(r"(\d{4})", str(date))
                year = m.group(1) if m else ""
        except Exception:                                   # noqa: BLE001 - a broken tag shouldn't break the import
            pass
    if not duration:
        duration = probe_duration(path)
    return {"title": title, "artist": artist, "album": album, "duration": duration, "track": track, "disc": disc,
            "genre": genre, "composer": composer, "year": year}


def extract_art(path, dest):
    """Save the file's embedded cover picture to `dest`. Returns True if there was one."""
    if mutagen is None:
        return False
    try:
        f = mutagen.File(path)
    except Exception:                                        # noqa: BLE001
        return False
    if f is None:
        return False
    data = None
    tags = getattr(f, "tags", None)
    if tags is not None:
        for key in (tags.keys() if hasattr(tags, "keys") else []):
            if str(key).startswith("APIC"):
                data = tags[key].data
                break
    if data is None and getattr(f, "pictures", None):        # FLAC / OGG
        data = f.pictures[0].data
    if data is None:
        try:
            covr = f["covr"]                                  # MP4 / M4A
            if covr:
                data = bytes(covr[0])
        except (KeyError, TypeError):
            pass
    if not data:
        return False
    try:
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(data)
        return True
    except OSError:
        return False


# ================================================================ the library (tracks + custom albums)
class Library:
    """Your music: imported folders/files, one entry per track, and custom albums (named lists of tracks).
    Saved to library.json; missing files quietly fall out at load time."""

    def __init__(self, folder=None, check_files=True):
        self.data_dir = Path(folder) if folder else LIBRARY_FOLDER
        self.art_dir = self.data_dir / "art"
        self.check_files = check_files   # False: don't look at every file when loading (a big library; prune_missing does it later)
        self.version = 0            # goes up whenever the songs change (the sorted lists and the search index watch it)
        self._sorted = {}           # sort name -> (version, [tracks])
        self.tracks = {}            # path (str) -> track dict
        self.folders = []           # imported folder paths (str)
        self.albums = {}            # id -> {"name", "tracks": [paths], "created"}
        self._next_album = 1
        self.load()

    @property
    def index_path(self):
        return self.data_dir / "library.json"

    def load(self):
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        self.tracks = {}
        for path, t in (data.get("tracks") or {}).items():
            if isinstance(t, dict) and (not self.check_files or Path(path).is_file()):
                self.tracks[path] = self._clean_track(path, t, self.check_files)
        self.folders = [str(f) for f in (data.get("folders") or []) if isinstance(f, (str, Path))]
        self.albums = {}
        for aid, a in (data.get("albums") or {}).items():
            if isinstance(a, dict):
                tracks = [p for p in (a.get("tracks") or []) if p in self.tracks]
                self.albums[str(aid)] = {"name": clean_text(a.get("name"), "Album"), "tracks": tracks,
                                         "created": float(a.get("created", 0) or 0)}
        nums = [int(a) for a in self.albums if str(a).isdigit()]
        self._next_album = max(nums, default=0) + 1

    @staticmethod
    def _clean_track(path, t, check_files=True):
        art = str(t.get("art", "")) if t.get("art") else ""
        if art and check_files and not Path(art).is_file():
            art = ""
        return {"path": path, "title": clean_text(t.get("title"), Path(path).stem), "artist": clean_text(t.get("artist")),
                "album": clean_text(t.get("album")), "duration": float(t.get("duration", 0) or 0),
                "track": _int(t.get("track")), "disc": _int(t.get("disc")), "numbered": bool(t.get("numbered")),
                "added": float(t.get("added", 0) or 0), "folder": str(t.get("folder", "")),
                "genre": clean_text(t.get("genre")), "composer": clean_text(t.get("composer")),
                "year": str(t.get("year", "") or "")[:4], "extra": bool(t.get("extra")), "art": art}

    def changed(self):
        """Call after the songs changed in any way (added, removed, tags edited)."""
        self.version += 1

    def save(self):
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            self.index_path.write_text(json.dumps({"tracks": self.tracks, "folders": self.folders,
                                                   "albums": self.albums}, indent=1), encoding="utf-8")
        except OSError:
            pass

    # ---- importing ----
    def make_track(self, path, source_folder=""):
        """The track dict for a file (tags read, cover picture saved) WITHOUT adding it: safe on a worker thread."""
        path = str(Path(path))
        tags = read_tags(path)
        art = ""
        dest = self.art_dir / (hashlib.sha1(path.encode("utf-8")).hexdigest() + ".jpg")
        if extract_art(path, dest):
            art = str(dest)
        return {"path": path, "title": tags["title"], "artist": tags["artist"], "album": tags["album"],
                "duration": tags["duration"], "track": tags["track"], "disc": tags["disc"], "numbered": True,
                "added": time.time(), "folder": source_folder, "art": art,
                "genre": tags.get("genre", ""), "composer": tags.get("composer", ""), "year": tags.get("year", ""),
                "extra": True}

    def add_file(self, path, source_folder=""):
        """Add one file (no-op if already in the library). Returns the track dict."""
        path = str(Path(path))
        if path in self.tracks:
            return self.tracks[path]
        track = self.make_track(path, source_folder)
        self.tracks[path] = track
        self.changed()
        return track

    def add_tracks(self, tracks):
        """Put track dicts made by make_track (on a worker thread) into the library. Returns how many were new."""
        n = 0
        for t in tracks:
            if t["path"] not in self.tracks:
                self.tracks[t["path"]] = t
                n += 1
        if n:
            self.changed()
        return n

    def missing_numbers(self):
        """Tracks imported before track numbers were read (the key is absent, as opposed to 0 = 'no number')."""
        return [p for p, t in self.tracks.items() if not t.get("numbered")]

    def fill_numbers(self, paths=None):
        """Read the track / disc number of tracks that don't have one recorded yet. Returns how many were read.
        (Safe to run on a worker thread: it only touches the track dicts it is given.)"""
        done = 0
        for p in (paths if paths is not None else self.missing_numbers()):
            t = self.tracks.get(p)
            if t is None:
                continue
            tags = read_tags(p)
            t["track"], t["disc"], t["numbered"] = tags["track"], tags["disc"], True
            t["genre"], t["composer"], t["year"], t["extra"] = tags["genre"], tags["composer"], tags["year"], True
            done += 1
        if done:
            self.changed()
        return done

    def missing_extra(self):
        """Songs whose genre / composer / year were never read (imported by an older version): read in the background."""
        return [p for p, t in self.tracks.items() if not t.get("extra")]

    def add_folder(self, folder):
        """Import every audio file under `folder`. Returns the new tracks."""
        folder = str(Path(folder))
        if folder not in self.folders:
            self.folders.append(folder)
        added = [self.add_file(p, source_folder=folder) for p in scan_folder(folder)
                 if str(p) not in self.tracks]
        self.save()
        return added

    def remove_track(self, path):
        path = str(path)
        track = self.tracks.pop(path, None)
        if track and track.get("art"):
            Path(track["art"]).unlink(missing_ok=True)
        for album in self.albums.values():
            if path in album["tracks"]:
                album["tracks"].remove(path)
        self.changed()
        self.save()

    def remove_tracks(self, paths):
        """remove_track for several songs at once (one save)."""
        gone = {str(p) for p in paths}
        for path in gone:
            track = self.tracks.pop(path, None)
            if track and track.get("art"):
                Path(track["art"]).unlink(missing_ok=True)
        for album in self.albums.values():
            album["tracks"] = [p for p in album["tracks"] if p not in gone]
        self.changed()
        self.save()
        return len(gone)

    def remove_folder(self, folder):
        """Forget the folder and every track that was imported from it."""
        folder = str(folder)
        if folder in self.folders:
            self.folders.remove(folder)
        for path in [p for p, t in self.tracks.items() if t.get("folder") == folder]:
            self.remove_track(path)
        self.save()

    # ---- browsing ----
    def all_tracks(self, sort="folder"):
        """Every song, in the order of `sort`. The sorted list is kept until a song changes, so asking again (a
        search, a refresh) doesn't sort the whole library again."""
        cached = self._sorted.get(sort)
        if cached is not None and cached[0] == self.version and len(cached[1]) == len(self.tracks):
            return list(cached[1])
        items = list(self.tracks.values())
        if sort == "alpha":
            items.sort(key=lambda t: t["title"].lower())
        elif sort == "date":
            items.sort(key=lambda t: -t["added"])
        elif sort == "artist":
            items.sort(key=lambda t: (t["artist"].lower(), t["title"].lower()))
        elif sort == "album":
            # inside an album: the songs that carry a track number come first, in track order (disc by disc);
            # the ones without a number follow alphabetically
            items.sort(key=lambda t: (t["album"].lower(), 0 if t.get("track") else 1,
                                      (t.get("disc") or 1) if t.get("track") else 0,
                                      t.get("track") or 0, t["title"].lower()))
        else:                                                 # "folder": grouped by the folder you imported from
            items.sort(key=lambda t: (t["folder"].lower(), t["title"].lower()))
        self._sorted[sort] = (self.version, items)
        return list(items)

    def prune_missing(self, cancel=None):
        """Forget songs whose file is gone (on a worker thread for a big library). Returns the paths removed."""
        gone = []
        for i, p in enumerate(list(self.tracks)):
            if cancel is not None and i % 500 == 0 and cancel():
                break
            if not Path(p).is_file():
                gone.append(p)
        if gone:
            self.remove_tracks(gone)
        return gone

    def new_files(self, cancel=None):
        """Audio files in the imported folders that aren't in the library yet (a folder that gained songs)."""
        known = set(self.tracks)
        found = []
        for folder in list(self.folders):
            if cancel is not None and cancel():
                break
            for p in scan_folder(folder):
                if str(p) not in known:
                    found.append((str(p), folder))
        return found

    # ---- custom albums (playlists) ----
    def create_album(self, name):
        aid = str(self._next_album)
        self._next_album += 1
        self.albums[aid] = {"name": clean_text(name, "New album"), "tracks": [], "created": time.time()}
        self.save()
        return aid

    def rename_album(self, aid, name):
        if aid in self.albums:
            self.albums[aid]["name"] = clean_text(name, self.albums[aid]["name"])
            self.save()

    def delete_album(self, aid):
        self.albums.pop(aid, None)
        self.save()

    def album_add(self, aid, paths):
        album = self.albums.get(aid)
        if not album:
            return
        for p in paths:
            p = str(p)
            if p in self.tracks and p not in album["tracks"]:
                album["tracks"].append(p)
        self.save()

    def album_remove(self, aid, path):
        album = self.albums.get(aid)
        if album and path in album["tracks"]:
            album["tracks"].remove(path)
            self.save()

    def album_remove_many(self, aid, paths):
        album = self.albums.get(aid)
        gone = {str(p) for p in paths}
        if album and gone & set(album["tracks"]):
            album["tracks"] = [p for p in album["tracks"] if p not in gone]
            self.save()

    def album_tracks(self, aid):
        album = self.albums.get(aid)
        if not album:
            return []
        return [self.tracks[p] for p in album["tracks"] if p in self.tracks]


# ================================================================ the play queue (order, shuffle, repeat)
class PlaylistController:
    """The current play queue and its shuffle/repeat state. Doesn't touch audio at all - a Player is told
    what to load from controller.current()."""
    REPEAT_MODES = ("off", "all", "one")

    def __init__(self):
        self.base = []            # paths, in the order they were given (the list/album you started from)
        self.order = []           # paths, in play order (shuffled copy of base, or base itself)
        self.pos = -1
        self.shuffle = False
        self.repeat = "off"

    def set_list(self, paths, start_path=None):
        """Replace the queue. `start_path`, if given and in the list, is what plays first - when shuffled,
        the rest of the list is shuffled behind it; when not, it just starts where it sits in the list
        (so Previous/Next still step through the list in order)."""
        self.base = [str(p) for p in paths]
        self._rebuild(keep_current=False)
        start_path = str(start_path) if start_path is not None else None
        if start_path is not None and start_path in self.order:
            if self.shuffle:
                self.order.remove(start_path)
                self.order.insert(0, start_path)
                self.pos = 0
            else:
                self.pos = self.order.index(start_path)
        else:
            self.pos = 0 if self.order else -1

    def _rebuild(self, keep_current=True):
        current = self.current() if keep_current else None
        self.order = list(self.base)
        if self.shuffle:
            random.shuffle(self.order)
        if current is not None and current in self.order:
            self.order.remove(current)
            self.order.insert(0, current)
            self.pos = 0
        elif not keep_current:
            self.pos = -1

    def set_shuffle(self, on):
        self.shuffle = bool(on)
        self._rebuild(keep_current=True)

    def set_repeat(self, mode):
        if mode in self.REPEAT_MODES:
            self.repeat = mode

    def cycle_repeat(self):
        i = self.REPEAT_MODES.index(self.repeat)
        self.repeat = self.REPEAT_MODES[(i + 1) % len(self.REPEAT_MODES)]
        return self.repeat

    def current(self):
        return self.order[self.pos] if 0 <= self.pos < len(self.order) else None

    def play_at(self, path):
        """The person clicked a specific track: make it current."""
        path = str(path)
        if path in self.order:
            self.pos = self.order.index(path)
            return self.current()
        return None

    def has_next(self):
        return bool(self.order) and (self.pos + 1 < len(self.order) or self.repeat == "all")

    def next(self, natural_end=False):
        """Move to the next track. `natural_end=True` means the current track finished on its own
        (so repeat-one plays it again instead of advancing)."""
        if not self.order:
            self.pos = -1
            return None
        if natural_end and self.repeat == "one":
            return self.current()
        if self.pos + 1 < len(self.order):
            self.pos += 1
        elif self.repeat == "all":
            self.pos = 0
            if self.shuffle:
                self._rebuild(keep_current=False)
                self.pos = 0
        elif natural_end:
            self.pos = len(self.order)                        # past the end: the queue is done
            return None
        else:
            self.pos = 0                                       # manual "skip" past the end wraps around
        return self.current()

    def peek_next(self):
        """The track that would follow when the current one ends on its own - without moving to it. None when the queue
        is done (or when the next one can't be known yet: repeat-all with shuffle builds a new order at the end)."""
        if not self.order or self.pos < 0:
            return None
        if self.repeat == "one":
            return self.current()
        if self.pos + 1 < len(self.order):
            return self.order[self.pos + 1]
        if self.repeat == "all" and not self.shuffle:
            return self.order[0]
        return None

    def previous(self):
        if not self.order:
            return None
        self.pos = (self.pos - 1) % len(self.order)
        return self.current()


# ================================================================ playback
class Player:
    """Plays one decoded track through the default sound output, in its own thread."""

    def __init__(self, backend=None):
        self.backend = backend
        self._own_backend = backend is None
        self.frames = None
        self.pos = 0
        self.volume = 1.0
        self.playing = False
        self.loaded_path = None
        self.duration = 0.0
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._paused.set()
        self._thread = None
        self._lock = threading.Lock()
        self.on_finished = None       # called (off the UI thread!) when a track ends on its own
        self.on_error = None          # called (off the UI thread!) with a message string
        self.on_crossfaded = None     # called (off the UI thread!) with the path of the song the music faded over to
        self.eq = EqFilter()          # the equalizer (flat until its gains are set)
        self.fade = 1.0               # 0..1, multiplied with the volume (the sleep timer fades the music out with it)
        self.crossfade = 0.0          # seconds the end of a song and the start of the next one overlap (0 = off)
        self._next = None             # (path, frames) of the song prepared for a crossfade
        self._next_path = None        # the song being decoded for it
        self._xf_pos = 0              # how far into the next song the crossfade has mixed

    def _ensure_backend(self):
        if self.backend is None:
            self.backend = PawBackend()
        return self.backend

    def load(self, path):
        """Decode `path` into memory, ready to play(). Raises PlayerError."""
        self.stop()
        fd, tmp_name = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        tmp = Path(tmp_name)
        try:
            decode_to_wav(path, tmp)
            frames = read_wav(tmp)
        finally:
            tmp.unlink(missing_ok=True)
        with self._lock:
            self.frames = frames
            self.pos = 0
            self.loaded_path = str(path)
            self.duration = len(frames) / float(RATE)
            self._next, self._next_path, self._xf_pos = None, None, 0
        self.eq.reset()

    def set_crossfade(self, seconds):
        try:
            self.crossfade = max(0.0, min(12.0, float(seconds)))
        except (TypeError, ValueError):
            self.crossfade = 0.0

    def prepare_next(self, path):
        """Decode `path` in the background so the music can fade over to it. Safe to call again for the same song."""
        path = str(path)
        with self._lock:
            if self.crossfade <= 0 or path in (self._next_path, (self._next or (None,))[0]):
                return False
            self._next, self._next_path = None, path

        def job():
            fd, tmp_name = tempfile.mkstemp(suffix=".wav")
            os.close(fd)
            tmp = Path(tmp_name)
            try:
                decode_to_wav(path, tmp)
                frames = read_wav(tmp)
            except Exception:                                  # noqa: BLE001 - then the songs simply follow each other
                with self._lock:
                    if self._next_path == path:
                        self._next_path = None
                return
            finally:
                tmp.unlink(missing_ok=True)
            with self._lock:
                if self._next_path == path:                    # still the song that is wanted
                    self._next = (path, frames)

        threading.Thread(target=job, daemon=True).start()
        return True

    def cancel_next(self):
        """Forget the song that was prepared for a crossfade (the plan changed)."""
        with self._lock:
            self._next, self._next_path, self._xf_pos = None, None, 0

    def next_ready(self):
        with self._lock:
            return self._next is not None

    def play(self):
        if self.frames is None:
            return
        self._paused.clear()
        self.playing = True
        if self._thread is None or not self._thread.is_alive():
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def pause(self):
        self._paused.set()
        self.playing = False

    def stop(self):
        self._stop.set()
        self._paused.set()
        t = self._thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=2)
        self._thread = None
        self.playing = False
        with self._lock:
            self.pos = 0

    def seek(self, seconds):
        with self._lock:
            if self.frames is not None:
                self.pos = max(0, min(len(self.frames), int(seconds * RATE)))
                self._xf_pos = 0

    def position(self):
        with self._lock:
            return self.pos / float(RATE)

    def set_volume(self, v):
        self.volume = max(0.0, min(1.5, float(v)))

    def close(self):
        self.stop()
        if self._own_backend and self.backend is not None:
            try:
                self.backend.close()
            except Exception:                                  # noqa: BLE001
                pass
            self.backend = None

    def _run(self):
        try:
            backend = self._ensure_backend()
        except Exception as e:                                 # noqa: BLE001
            if self.on_error:
                self.on_error(f"Couldn't start the sound system: {e}")
            self.playing = False
            return
        try:
            dev = backend.default_output()
        except Exception as e:                                 # noqa: BLE001
            if self.on_error:
                self.on_error(f"Couldn't find a sound output: {e}")
            self.playing = False
            return
        if dev is None:
            if self.on_error:
                self.on_error("No sound output device was found.")
            self.playing = False
            return
        conv = Converter(CHANNELS, RATE, dev.channels, dev.rate, self.volume)
        try:
            out = backend.open_playback(dev, FRAMES_PER_CHUNK)
        except Exception as e:                                 # noqa: BLE001
            if self.on_error:
                self.on_error(f"Couldn't open the speakers: {e}")
            self.playing = False
            return
        finished_naturally = False
        try:
            while not self._stop.is_set():
                if self._paused.is_set():
                    time.sleep(0.05)
                    continue
                conv.gain = self.volume * self.fade
                changed = None
                with self._lock:
                    if self.frames is None:
                        break
                    remaining = len(self.frames) - self.pos
                    xf = int(self.crossfade * RATE)
                    nxt = self._next
                    if xf > 0 and nxt is not None and 0 < remaining <= xf and len(nxt[1]) > 0:
                        n = min(FRAMES_PER_CHUNK, remaining)           # the end of this song fades out, the next fades in
                        a = self.frames[self.pos:self.pos + n].astype(np.float32)
                        b = np.zeros((n, 2), dtype=np.float32)
                        part = nxt[1][self._xf_pos:self._xf_pos + n]
                        b[:len(part)] = part
                        t = np.clip((xf - remaining + np.arange(n)) / float(xf), 0.0, 1.0)[:, None]
                        chunk = (a * np.cos(t * np.pi / 2) + b * np.sin(t * np.pi / 2)).astype(np.int16)
                        self.pos += n
                        self._xf_pos += n
                        if self.pos >= len(self.frames):                # the old song is used up: the new one carries on
                            self.frames, self.pos = nxt[1], min(self._xf_pos, len(nxt[1]))
                            self.loaded_path, self.duration = nxt[0], len(nxt[1]) / float(RATE)
                            self._next, self._next_path, self._xf_pos = None, None, 0
                            changed = self.loaded_path
                    else:
                        chunk = self.frames[self.pos:self.pos + FRAMES_PER_CHUNK]
                        self.pos += len(chunk)
                if len(chunk) == 0:
                    finished_naturally = True
                    break
                out.write(conv.convert(self.eq.process(chunk).tobytes()))
                if changed is not None and self.on_crossfaded:
                    try:
                        self.on_crossfaded(changed)
                    except Exception:                          # noqa: BLE001
                        pass
        except Exception as e:                                 # noqa: BLE001 - e.g. the device was unplugged
            if not self._stop.is_set() and self.on_error:
                self.on_error(f"Playback stopped: {e}")
        finally:
            try:
                out.close()
            except Exception:                                  # noqa: BLE001
                pass
        self.playing = False
        if finished_naturally and not self._stop.is_set() and self.on_finished:
            self.on_finished()
