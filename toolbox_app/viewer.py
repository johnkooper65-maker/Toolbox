"""Toolbox's quick viewer: a small, fast window for pictures, GIFs, videos, sound, text and archives (and a hex view for
anything else, so any file can be opened).

It is not a tool. There's no tile for it: Windows starts it (Toolbox.exe --view <file>) when Toolbox is the default
program for a file type (Settings > Windows), and it opens without the launcher behind it, so it appears at once.

Pictures:  Left/Right (or the see-through arrows at the sides) = previous / next picture    G (or the grid icon) = all pictures
           Wheel = zoom    0 = fit    1 = actual size    R = rotate    Space = play / pause a GIF
Video/sound: Space or click = play / pause    hold the mouse button = 2x speed    Left/Right = -5 / +5 s    J / L = -10 / +10 s
           [ ] = slower / faster    \\ = normal speed    V = subtitles    G / H = subtitle delay    P = playlist
           Up/Down or wheel = volume    M = mute    N / B = next / previous in the playlist
Any file:  F or double-click = full screen    Esc = leave full screen / close
Text files open in a Notepad++-style editor (texteditor.py), archives in an explorer (archive_view.py) and anything
else in a hex view (hexview.py).
"""
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

from toolbox_app import codeview, timejump

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".jpe", ".jfif", ".bmp", ".webp", ".tif", ".tiff", ".ico", ".heic", ".heif",
              ".avif", ".tga", ".dib", ".ppm", ".pgm", ".pbm", ".apng", ".cur"}
GIF_EXTS = {".gif"}
VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm", ".m4v", ".mpg", ".mpeg", ".flv", ".ts", ".m2ts",
              ".mts", ".3gp", ".ogv", ".vob"}
AUDIO_EXTS = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".wma", ".oga", ".mka"}
TEXT_EXTS = {".txt", ".log", ".md", ".markdown", ".json", ".xml", ".csv", ".tsv", ".ini", ".cfg", ".conf", ".yml",
             ".yaml", ".toml", ".bat", ".cmd", ".ps1", ".py", ".js", ".ts", ".html", ".htm", ".css", ".srt", ".vtt",
             ".ass", ".ssa", ".nfo", ".properties", ".sh", ".java", ".c", ".h", ".cpp", ".cs", ".rtf", ".lrc",
             ".gitignore", ".hpp", ".cc", ".go", ".rs", ".php", ".rb", ".lua", ".kt", ".swift", ".vb", ".reg", ".inf",
             ".tex", ".jsx", ".tsx", ".scss", ".less", ".gradle", ".mcmeta", ".env", ".lst", ".diff", ".patch", ".url"}
ARCHIVE_EXTS = {".zip", ".jar", ".war", ".apk", ".xpi", ".zipx", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".tbz",
                ".tbz2", ".xz", ".txz", ".lzma", ".zst", ".tzst", ".iso", ".cab", ".cpio", ".arj", ".lzh", ".lha",
                ".z", ".cbz", ".cbr", ".img", ".wim", ".mcpack", ".mcaddon", ".mcworld"}
DOCUMENT_EXTS = {".pdf", ".doc", ".docx", ".xps"}                 # opened by the PDF editor
MODEL_EXTS = {".obj", ".stl", ".ply", ".off", ".3mf", ".gltf", ".glb", ".dxf", ".dwg", ".step", ".stp"}       # 3D models (looked at in the window, never edited)
SQL_EXTS = {".sql"}                                                       # SQL scripts: edited and run in the SQL viewer
DATABASE_EXTS = {".sqlite", ".sqlite3", ".db3", ".s3db"}                   # SQLite databases (read only; a plain .db is told by its first bytes)
BOOK_EXTS = {".epub", ".mobi", ".fb2"}                           # opened by the Book reader

# the tools the viewer hands a file to when it is something a tool shows better
VIEW_KINDS = ("text", "archive", "binary", "model", "database", "sql")      # shown in the window itself (no picture or sound)
HANDOFF = {"document": "PDF Editor", "book": "Book reader"}

# "Send to" (a video playing in the viewer): the label and the tool (id, or id#tab) that opens with this file
VIDEO_TARGETS = (("Video tools: cut it (Video trimmer)", "Video trimmer#trim"),
                 ("Video tools: edit on a timeline", "Video trimmer#edit"),
                 ("Make a GIF or trim it (GIF creator)", "GIF creator"),
                 ("Turn the speech into text (Transcriber)", "Soundboard#transcribe"),
                 ("Make it smaller (Compress)", "AI Upscaler#compress"),
                 ("Convert it (File Converter)", "File Converter"))

BG = "#101010"
FG = "#e6e6e6"
MUTED = "#8c8c8c"
ACCENT = "#3aa0ff"
SELECT = "#2b5d8f"
SURFACE = "#141414"                           # the control bar behind a sound file
TRACK = "#555555"
PAL = {}                                      # the whole palette of the person's theme (for the editor / explorer)


def use_palette():
    """Take the colours of the person's Toolbox theme (dark / light, colour scheme, accent) for this window."""
    global BG, FG, MUTED, ACCENT, SELECT, SURFACE, TRACK, PAL
    try:
        from toolbox_app import theme
        from toolbox_app.core import load_config
        cfg = load_config()
        mode = cfg.get("theme") if cfg.get("theme") in theme.PALETTES else "dark"
        scheme = cfg.get("scheme") if cfg.get("scheme") in theme.SCHEMES or cfg.get("scheme") == "Custom" else "Default"
        color = cfg.get("scheme_color") if theme.valid_color(cfg.get("scheme_color")) else ""
        if scheme == "Custom" and not color:
            scheme = "Default"
        accent = cfg.get("accent") if theme.valid_color(cfg.get("accent")) else None
        pal = theme.build_palette(mode, scheme, accent or None, color)
        PAL = dict(pal)
        BG, FG, MUTED, ACCENT = pal["bg"], pal["fg"], pal["muted"], pal["accent"]
        SELECT, SURFACE, TRACK = pal["select"], pal["surface"], pal["border"]
    except Exception:                                             # noqa: BLE001 - the plain dark look is fine
        pass


NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0
LOG_LIMIT = 200_000


def log_path():
    from toolbox_app.core import DATA_DIR
    return Path(DATA_DIR) / "viewer.log"


def sound_guard_path():
    from toolbox_app.core import DATA_DIR
    return Path(DATA_DIR) / "viewer.sound.guard"


def sound_guard_set():
    """Note that the sound system is about to be opened. If the program dies inside the sound driver (which no Python code can
    catch), the note stays, and the next start plays silently instead of dying again."""
    try:
        p = sound_guard_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
    except OSError:
        pass


def sound_guard_clear():
    try:
        sound_guard_path().unlink()
    except OSError:
        pass


def sound_guard_tripped():
    try:
        return sound_guard_path().exists()
    except OSError:
        return False


_LEFTOVER = None                              # did an earlier run of the viewer die while opening the sound? (looked at once per run)


def sound_guard_reset():
    """Forget an earlier crash (the person asked to try the sound again)."""
    global _LEFTOVER
    _LEFTOVER = False
    sound_guard_clear()


def log(text):
    """Write a line to viewer.log (the viewer has no console, so this is where a problem shows up). Never raises."""
    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > LOG_LIMIT:         # keep the newest half
            path.write_text(path.read_text(encoding="utf-8", errors="replace")[-LOG_LIMIT // 2:], encoding="utf-8")
        with open(path, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(text).rstrip() + "\n")
    except Exception:                                                 # noqa: BLE001 - a log must never be the problem
        pass


def log_exception(where, exc=None):
    import traceback
    if exc is None:
        log(f"{where}\n{traceback.format_exc()}")
    else:
        log(f"{where}\n" + "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))


def install_crash_log():
    """Anything that goes wrong in the viewer (a Python error in any thread, or the program dying in native code, like a
    sound driver crash) is written to viewer.log, so 'the window just closed' can be traced afterwards."""
    try:
        import faulthandler
        global _FAULT_FILE
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        _FAULT_FILE = open(path, "a", encoding="utf-8")
        faulthandler.enable(_FAULT_FILE, all_threads=True)
    except Exception:                                                 # noqa: BLE001
        pass

    def hook(et, ev, tb):
        log_exception("Unhandled error", ev)

    def thread_hook(args):
        log_exception(f"Error in thread {getattr(args.thread, 'name', '?')}", args.exc_value)
    sys.excepthook = hook
    threading.excepthook = thread_hook


_FAULT_FILE = None
TEXT_CHUNK = 1_000_000                        # bytes of a big text file read at a time (the rest loads when you scroll)
CACHE_IMAGES = 4
SPEEDS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 3.0, 4.0)
HOLD_SPEED = 2.0
HOLD_AFTER = 0.45                             # seconds the mouse button is held before the 2x speed starts
BAR = 78                                      # height of the play bar
GROUP_WINDOW = 5.0                            # files started within this many seconds of the first join its window


# --------------------------------------------------------------------------------------------- helpers (no window)
def kind_of(path):
    """'image' | 'gif' | 'video' | 'audio' | 'text' | 'archive' | 'document' | 'book', or None (see detect_kind)."""
    ext = Path(str(path)).suffix.lower()
    if ext in GIF_EXTS:
        return "gif"
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    if ext in AUDIO_EXTS:
        return "audio"
    if ext in TEXT_EXTS:
        return "text"
    if ext in MODEL_EXTS:
        return "model"
    if ext in DATABASE_EXTS:
        return "database"
    if ext in SQL_EXTS:
        return "sql"
    if ext in ARCHIVE_EXTS:
        return "archive"
    if ext in DOCUMENT_EXTS:
        return "document"
    if ext in BOOK_EXTS:
        return "book"
    return None


MAGIC = (
    (b"\x89PNG\r\n\x1a\n", "image"), (b"\xff\xd8\xff", "image"), (b"GIF87a", "gif"), (b"GIF89a", "gif"),
    (b"BM", None), (b"%PDF-", "document"), (b"PK\x03\x04", "archive"), (b"PK\x05\x06", "archive"),
    (b"Rar!\x1a\x07", "archive"), (b"7z\xbc\xaf\x27\x1c", "archive"), (b"\x1f\x8b", "archive"), (b"BZh", "archive"),
    (b"\xfd7zXZ\x00", "archive"), (b"MSCF", "archive"), (b"ID3", "audio"), (b"OggS", "audio"), (b"fLaC", "audio"),
    (b"\x28\xb5\x2f\xfd", "archive"), (b"\x1a\x45\xdf\xa3", "video"), (b"SQLite format 3\x00", "database"),
)


def sniff_text(head):
    """Does this start of a file look like text (no zero bytes, almost all printable in UTF-8 / Windows-1252 / UTF-16)?"""
    if not head:
        return True
    if head.startswith((b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff")):
        return True
    if b"\x00" in head:
        # UTF-16 without a BOM: every other byte is zero in mostly-ASCII text
        if len(head) >= 8 and (head[1::2].count(0) > len(head) * 0.4 or head[0::2].count(0) > len(head) * 0.4):
            return True
        return False
    bad = sum(1 for b in head if b < 9 or 13 < b < 32 and b != 27)
    return bad <= len(head) * 0.02


def detect_kind(path):
    """Which viewer a file gets: by its extension, else by looking inside it. Never None: unknown binary -> 'binary'."""
    k = kind_of(path)
    if k:
        return k
    try:
        with open(path, "rb") as f:
            head = f.read(8192)
    except OSError:
        return "binary"
    if head[4:8] == b"ftyp":
        return "video"
    if head[:4] == b"RIFF" and head[8:12] in (b"AVI ", b"WAVE", b"WEBP"):
        return {"AVI ": "video", "WAVE": "audio", "WEBP": "image"}[head[8:12].decode("ascii", "replace")]
    if head[257:262] == b"ustar":
        return "archive"
    for sig, kind in MAGIC:
        if kind and head.startswith(sig):
            return kind
    if head.startswith(b"BM") and len(head) > 26 and head[6:10] == b"\x00\x00\x00\x00":
        return "image"
    if sniff_text(head):
        return "text"
    return "binary"


def group_of(kind):
    """Files of one group are what Left/Right steps through (pictures with pictures, sound/video together ...)."""
    return {"image": "pic", "gif": "pic", "video": "av", "audio": "av"}.get(kind, kind)


def natural_key(name):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def siblings(path):
    """The files the viewer can open in the same folder, in Explorer's order (letters, numbers by value)."""
    folder = Path(path).parent
    try:
        names = [p.name for p in folder.iterdir() if p.is_file() and kind_of(p)]
    except OSError:
        return [Path(path).name]
    names.sort(key=natural_key)
    return names


def fit_zoom(iw, ih, vw, vh, grow=False):
    """How much to scale an iw x ih picture to fit a vw x vh view (never bigger than 100% unless `grow`)."""
    if iw <= 0 or ih <= 0 or vw <= 0 or vh <= 0:
        return 1.0
    z = min(vw / iw, vh / ih)
    return z if grow else min(1.0, z)


def view_to_image(x, y, cx, cy, zoom, vw, vh):
    """A point of the window as a point of the (rotated) picture, for the picture centred on (cx, cy) at this zoom."""
    return cx + (x - vw / 2) / zoom, cy + (y - vh / 2) / zoom


def ocr_region(box, cx, cy, zoom, vw, vh, iw, ih):
    """A box dragged in the window (x0, y0, x1, y1) as a box of picture pixels, kept inside the picture. None when it is
    too small (a click) or entirely outside the picture."""
    x0, y0 = view_to_image(min(box[0], box[2]), min(box[1], box[3]), cx, cy, zoom, vw, vh)
    x1, y1 = view_to_image(max(box[0], box[2]), max(box[1], box[3]), cx, cy, zoom, vw, vh)
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(iw, x1), min(ih, y1)
    if x1 - x0 < 6 or y1 - y0 < 6:
        return None
    return int(x0), int(y0), int(x1 + .999), int(y1 + .999)


def clamp_center(cx, cy, iw, ih, vw, vh, zoom):
    """Keep the picture on screen: the image point shown in the middle of the view."""
    half_w, half_h = vw / zoom / 2, vh / zoom / 2
    cx = iw / 2 if iw <= 2 * half_w else min(max(cx, half_w), iw - half_w)
    cy = ih / 2 if ih <= 2 * half_h else min(max(cy, half_h), ih - half_h)
    return cx, cy


def decode_text(raw):
    """Bytes -> text: BOMs first, then UTF-8, then Windows-1252 (which accepts everything)."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def fmt_time(seconds):
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fmt_speed(s):
    return f"{s:g}x"


def parse_probe(text):
    """What `ffmpeg -i file` prints -> {duration, width, height, fps, video, audio, rotate}."""
    info = {"duration": 0.0, "width": 0, "height": 0, "fps": 25.0, "video": False, "audio": False, "rotate": 0}
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if m:
        info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    for line in text.splitlines():
        if "Stream #" in line and "Video:" in line and not info["video"] and "attached pic" not in line:
            info["video"] = True
            d = re.search(r"[\s,](\d{2,5})x(\d{2,5})[\s,\[]", line + " ")
            if d:
                info["width"], info["height"] = int(d.group(1)), int(d.group(2))
            f = re.search(r"([\d.]+)\s*fps", line)
            if f and float(f.group(1)) > 0:
                info["fps"] = min(float(f.group(1)), 120.0)
            else:
                t = re.search(r"([\d.]+)\s*tbr", line)
                if t and float(t.group(1)) > 0:
                    info["fps"] = min(float(t.group(1)), 120.0)
        elif "Stream #" in line and "Audio:" in line:
            info["audio"] = True
    r = re.search(r"rotation of (-?[\d.]+) degrees", text) or re.search(r"rotate\s*:\s*(-?\d+)", text)
    if r:
        info["rotate"] = int(float(r.group(1))) % 360
    if info["rotate"] in (90, 270):
        info["width"], info["height"] = info["height"], info["width"]
    return info


def video_size(info, vw, vh, cap=2560):
    """The size (even numbers) ffmpeg should scale the video to so it fits the view."""
    w, h = info["width"] or 640, info["height"] or 360
    z = min(vw / w, vh / h, cap / w)
    z = max(z, 0.05)
    return max(2, int(w * z) // 2 * 2), max(2, int(h * z) // 2 * 2)


def due_frame(pending, clock_now, slack=0.004):
    """Is a decoded frame (pts, data) due to be shown at `clock_now`?"""
    return pending is not None and pending[0] <= clock_now + slack


def tempo_filter(speed):
    """ffmpeg's atempo only takes 0.5 .. 2.0 per step, so 3x is atempo=2,atempo=1.5. '' for normal speed."""
    if abs(speed - 1.0) < 0.001:
        return ""
    parts = []
    s = speed
    while s > 2.0:
        parts.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5")
        s /= 0.5
    parts.append(f"atempo={s:.4f}")
    return ",".join(parts)


def speed_step(current, d):
    """The next / previous speed in SPEEDS (d = +1 / -1)."""
    i = min(range(len(SPEEDS)), key=lambda k: abs(SPEEDS[k] - current))
    return SPEEDS[max(0, min(len(SPEEDS) - 1, i + d))]


def add_to_playlist(playlist, paths):
    """New list with the audio/video files of `paths` added (nothing twice). -> (list, how many were new)."""
    out = list(playlist)
    seen = {os.path.normcase(p) for p in out}
    n = 0
    for p in paths:
        p = os.path.abspath(str(p))
        if kind_of(p) in ("video", "audio") and os.path.normcase(p) not in seen:
            out.append(p)
            seen.add(os.path.normcase(p))
            n += 1
    return out, n


def next_in_playlist(index, count, d, repeat=False):
    """Index of the item after / before `index`, or None at the end (unless repeating)."""
    j = index + d
    if 0 <= j < count:
        return j
    return (j % count) if repeat and count else None


# --------------------------------------------------------------------------------------------- one window per group
def _lock_path():
    from toolbox_app.core import DATA_DIR
    return Path(DATA_DIR) / "viewer.lock"


def claim_or_forward(path, group, lock_file=None):
    """Several files opened together (Explorer starts one viewer per selected file) share one window.
    -> ('forwarded', None)  the running viewer took the file, nothing more to do
       ('primary', lock)    this process owns the window; call lock.serve(...) once the window exists
       ('alone', None)      just open a window of its own"""
    lock = Path(lock_file) if lock_file else _lock_path()
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return "alone", None
    deadline = time.time() + 3.0
    while True:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, b"0 pending")
            os.close(fd)
            return "primary", lock
        except FileExistsError:
            pass
        except OSError:
            return "alone", None
        try:
            parts = lock.read_text().split()
            port = int(parts[0])
        except (OSError, ValueError, IndexError):
            port = 0
        if port:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.4) as s:
                    s.sendall((group + "\t" + os.path.abspath(path) + "\n").encode("utf-8"))
                    s.settimeout(1.5)
                    reply = s.recv(16)
                if reply.startswith(b"OK"):
                    return "forwarded", None
                return "alone", None
            except OSError:
                try:                                          # nobody is listening: the lock is a leftover
                    if time.time() - lock.stat().st_mtime > 3:
                        lock.unlink()
                        continue
                except OSError:
                    continue
        if time.time() > deadline:
            try:                                              # the owner never got ready: take over
                lock.unlink()
            except OSError:
                pass
            return "alone", None
        time.sleep(0.08)


class GroupServer:
    """The window that owns the lock: listens on localhost for files other viewers hand over."""

    def __init__(self, lock, group, accept, dirs=False):
        self.lock, self.group, self.accept, self.dirs = lock, group, accept, dirs
        self.inbox = queue.Queue()
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        self.stamp = time.time()
        try:
            Path(lock).write_text(f"{self.port} {os.getpid()}")
        except OSError:
            pass
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            try:
                conn.settimeout(1.0)
                line = b""
                while not line.endswith(b"\n") and len(line) < 4096:
                    chunk = conn.recv(1024)
                    if not chunk:
                        break
                    line += chunk
                group, _, path = line.decode("utf-8", "replace").strip().partition("\t")
                ok = group == self.group and time.time() - self.stamp < GROUP_WINDOW \
                    and (os.path.isfile(path) or (self.dirs and os.path.isdir(path))) and self.accept(path)
                if ok:
                    self.stamp = time.time()
                    self.inbox.put(path)
                conn.sendall(b"OK" if ok else b"NO")
            except OSError:
                pass
            finally:
                conn.close()

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass
        try:
            Path(self.lock).unlink()
        except OSError:
            pass


# --------------------------------------------------------------------------------------------- video and sound
class VideoStream:
    """ffmpeg decoding one video to raw RGB frames of a fixed size. A thread keeps a few frames ready.
    `err` holds what ffmpeg complained about, `count` how many frames came out (to tell a real end from a stop)."""

    def __init__(self, ffmpeg, path, w, h, fps, start=0.0, tolerant=False):
        self.w, self.h, self.fps, self.start = w, h, fps, start
        self.frames = queue.Queue(maxsize=4)
        self.err = ""
        self.count = 0
        self._stop = threading.Event()
        pre = ["-err_detect", "ignore_err", "-fflags", "+discardcorrupt"] if tolerant else []
        cmd = [ffmpeg, "-v", "error", "-ss", f"{start:.3f}"] + pre + ["-i", str(path), "-an", "-sn", "-vf",
               f"scale={w}:{h}:flags=fast_bilinear", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                     creationflags=NO_WINDOW)
        threading.Thread(target=self._read_err, daemon=True).start()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _read_err(self):
        try:
            for line in self.proc.stderr:
                text = line.decode("utf-8", "replace").strip()
                if text:
                    self.err = (self.err + "\n" + text)[-1500:]
        except Exception:                                         # noqa: BLE001
            pass

    def _run(self):
        size = self.w * self.h * 3
        n = 0
        try:
            while not self._stop.is_set():
                data = self.proc.stdout.read(size)
                if len(data) < size:
                    break
                item = (self.start + n / self.fps, data)
                n += 1
                self.count = n
                while not self._stop.is_set():
                    try:
                        self.frames.put(item, timeout=0.1)
                        break
                    except queue.Full:
                        continue
        except Exception as e:                                    # noqa: BLE001
            self.err = (self.err + f"\n{e}")[-1500:]
        while not self._stop.is_set():
            try:
                self.frames.put(None, timeout=0.1)                # None = the end
                break
            except queue.Full:
                continue

    def close(self):
        self._stop.set()
        try:
            self.proc.kill()
        except Exception:                                         # noqa: BLE001
            pass


_SOUND_LOCK = threading.Lock()                # PortAudio is not safe when two threads start or stop it at the same moment


class AudioStream:
    """ffmpeg decoding sound, streamed to the speakers in small pieces (so a 2 hour film needs no big buffer).
    Its position is the clock the video follows. At another speed ffmpeg's atempo keeps the pitch."""
    RATE, CHANNELS = 48000, 2
    LATENCY = 0.06

    def __init__(self, ffmpeg, path, start=0.0, volume=1.0, backend=None, speed=1.0):
        self.start = start
        self.volume = volume
        self.speed = speed
        self.latency = self.LATENCY                              # replaced by what the sound card really buffers
        self.written = 0
        self.paused = False
        self.ended = False
        self.error = ""
        self.running = False
        self._backend = backend
        self.blocked = False                                     # True: the viewer died in the sound driver last time
        self._stop = threading.Event()
        self._cmd = [ffmpeg, "-v", "error", "-ss", f"{start:.3f}", "-i", str(path), "-vn", "-sn"]
        tf = tempo_filter(speed)
        if tf:
            self._cmd += ["-af", tf]
        self._cmd += ["-f", "s16le", "-ac", str(self.CHANNELS), "-ar", str(self.RATE), "-"]
        self.proc = None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def position(self):
        """Where in the file the sound is (file seconds, not playing seconds)."""
        return self.start + max(0.0, self.written / self.RATE - self.latency) * self.speed

    def _run(self):
        global _LEFTOVER
        own = None                                                # the sound system this stream started itself (and must stop again)
        with _SOUND_LOCK:                                         # one at a time: a restart (seek, speed) starts a new stream while the old one is still opening
            if self._stop.is_set():                               # already replaced before it began: nothing to open
                return
            if _LEFTOVER is None:
                _LEFTOVER = sound_guard_tripped()                 # a note from an EARLIER run (this run has not written one yet)
            if _LEFTOVER:
                self.blocked = True
                self.error = "Sound is off: the viewer closed while starting the sound last time. Press M twice to try again."
                log("Sound skipped: the viewer died while opening the sound last time (viewer.sound.guard). M twice = try again.")
                return
            sound_guard_set()
            try:
                from toolbox_app.audio_engine import Converter, FRAMES_PER_CHUNK, PawBackend
                backend = self._backend
                if backend is None:
                    backend = own = PawBackend()
                dev = backend.default_output()
                if dev is None:
                    self.error = "No sound output was found."
                    self._release(own)
                    sound_guard_clear()
                    return
                out = backend.open_playback(dev, FRAMES_PER_CHUNK)
                try:                                              # what we have written is only heard after the card's buffer
                    self.latency = min(0.6, max(self.LATENCY, float(out.latency())))
                except Exception:                                 # noqa: BLE001 - a backend that can't say: keep the default
                    pass
                conv = Converter(self.CHANNELS, self.RATE, dev.channels, dev.rate, self.volume)
                self.proc = subprocess.Popen(self._cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                             stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            except Exception as e:                                # noqa: BLE001 - no sound system: play silently
                self.error = f"No sound: {e}"
                self._release(own)
                sound_guard_clear()                               # a Python error is not a crash
                return
        self.running = True
        chunk_bytes = FRAMES_PER_CHUNK * self.CHANNELS * 2
        try:
            while not self._stop.is_set():
                if self.paused:
                    time.sleep(0.03)
                    continue
                data = self.proc.stdout.read(chunk_bytes)
                if not data:
                    self.ended = True
                    break
                conv.gain = self.volume
                out.write(conv.convert(data))
                self.written += len(data) // (self.CHANNELS * 2)
                if self.written >= self.RATE // 2:                # half a second went out fine: the sound system works
                    sound_guard_clear()
        except Exception as e:                                    # noqa: BLE001
            if not self._stop.is_set():
                self.error = f"Sound stopped: {e}"
        finally:
            self.running = False
            with _SOUND_LOCK:
                try:
                    out.close()
                except Exception:                                 # noqa: BLE001
                    pass
                self._release(own)
                sound_guard_clear()                               # it opened, played and closed: the sound system is fine (under the lock: not while another stream is opening)

    @staticmethod
    def _release(backend):
        """Stop a sound system this stream started (every stream used to leave one running)."""
        if backend is not None:
            try:
                backend.close()
            except Exception:                                     # noqa: BLE001
                pass

    def close(self):
        self._stop.set()
        try:
            if self.proc is not None:
                self.proc.kill()
        except Exception:                                         # noqa: BLE001
            pass


def draw_icon(c, name, cx, cy, color, tags, size=9):
    """The play-bar icons, drawn with shapes (no font needed): prev next rew skip play pause vol mute full list cc."""
    s = size
    kw = {"fill": color, "outline": "", "tags": tags}
    ln = {"fill": color, "width": 2, "tags": tags, "capstyle": "round", "joinstyle": "round"}
    if name == "play":
        c.create_polygon(cx - s * .6, cy - s, cx - s * .6, cy + s, cx + s, cy, **kw)
    elif name == "pause":
        c.create_rectangle(cx - s * .75, cy - s * .9, cx - s * .2, cy + s * .9, **kw)
        c.create_rectangle(cx + s * .2, cy - s * .9, cx + s * .75, cy + s * .9, **kw)
    elif name in ("prev", "next"):
        k = -1 if name == "prev" else 1
        c.create_polygon(cx - k * s * .1, cy, cx + k * s * .9, cy - s * .8, cx + k * s * .9, cy + s * .8, **kw)
        c.create_rectangle(cx - k * s * .9 - s * .12, cy - s * .8, cx - k * s * .9 + s * .12, cy + s * .8, **kw)
    elif name in ("rew", "skip"):
        k = -1 if name == "rew" else 1
        for off in (-.55, .45):
            x = cx + off * s
            c.create_polygon(x - k * s * .5, cy - s * .6 - 2, x - k * s * .5, cy + s * .6 - 2, x + k * s * .5, cy - 2, **kw)
        c.create_text(cx, cy + s * .95, text="10", fill=color, font=("Segoe UI", 7, "bold"), tags=tags)
    elif name in ("vol", "mute"):
        c.create_polygon(cx - s, cy - s * .35, cx - s * .45, cy - s * .35, cx + s * .1, cy - s * .85, cx + s * .1,
                         cy + s * .85, cx - s * .45, cy + s * .35, cx - s, cy + s * .35, **kw)
        if name == "vol":
            c.create_arc(cx - s * .3, cy - s * .55, cx + s * .5, cy + s * .55, start=-50, extent=100, style="arc",
                         outline=color, width=2, tags=tags)
            c.create_arc(cx - s * .6, cy - s * .95, cx + s * .95, cy + s * .95, start=-50, extent=100, style="arc",
                         outline=color, width=2, tags=tags)
        else:
            c.create_line(cx + s * .35, cy - s * .45, cx + s * 1.05, cy + s * .45, **ln)
            c.create_line(cx + s * 1.05, cy - s * .45, cx + s * .35, cy + s * .45, **ln)
    elif name == "full":
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            x, y = cx + sx * s * .9, cy + sy * s * .9
            c.create_line(x - sx * s * .6, y, x, y, x, y - sy * s * .6, **ln)
    elif name == "list":
        for i in (-1, 0, 1):
            c.create_line(cx - s * .2, cy + i * s * .65, cx + s * .95, cy + i * s * .65, **ln)
            c.create_oval(cx - s * .95, cy + i * s * .65 - 1.6, cx - s * .6, cy + i * s * .65 + 1.6, **kw)
    elif name == "send":                         # an arrow leaving a box: "send this to a tool"
        c.create_line(cx - s * .9, cy + s * .2, cx - s * .9, cy + s * .9, cx + s * .5, cy + s * .9, cx + s * .5, cy + s * .55, **ln)
        c.create_line(cx - s * .3, cy + s * .35, cx + s * .9, cy - s * .75, **ln)
        c.create_line(cx + s * .2, cy - s * .8, cx + s * .95, cy - s * .8, cx + s * .95, cy - s * .05, **ln)
    elif name == "cc":
        c.create_rectangle(cx - s * 1.05, cy - s * .75, cx + s * 1.05, cy + s * .75, outline=color, width=2, tags=tags)
        c.create_text(cx, cy, text="CC", fill=color, font=("Segoe UI", max(6, int(s * .7)), "bold"), tags=tags)


# --------------------------------------------------------------------------------------------- pictures: thumbnails
THUMB_W, THUMB_H = 168, 120
CELL_W, CELL_H = 188, 168
GALLERY_TOP = 46


def make_thumb(path):
    """A small picture (RGBA) of an image / GIF for the gallery: JPEGs are decoded at reduced size (fast)."""
    from PIL import Image, ImageOps
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except Exception:                                                 # noqa: BLE001
        pass
    with Image.open(path) as im:
        try:
            im.draft("RGB", (THUMB_W * 2, THUMB_H * 2))
        except Exception:                                             # noqa: BLE001
            pass
        im = ImageOps.exif_transpose(im)
        im.seek(0) if getattr(im, "n_frames", 1) > 1 else None
        im = im.convert("RGBA")
        if max(im.size) <= 64:                                        # cursors and icons are tiny: blow them up (crisp) so they can be seen
            k = max(1, min(THUMB_W // im.width, THUMB_H // im.height, 4))
            im = im.resize((im.width * k, im.height * k), Image.NEAREST)
        im.thumbnail((THUMB_W, THUMB_H), Image.BILINEAR)
        return im.copy()


def gallery_cols(width):
    return max(1, (width - 16) // CELL_W)


def gallery_cell_at(x, y, width, scroll, count):
    """Which picture is under (x, y) in the gallery grid, or None."""
    cols = gallery_cols(width)
    left = (width - cols * CELL_W) // 2
    if x < left or x >= left + cols * CELL_W or y < GALLERY_TOP:
        return None
    col = (x - left) // CELL_W
    row = (y - GALLERY_TOP + scroll) // CELL_H
    i = int(row * cols + col)
    return i if 0 <= i < count else None


def blend(a, b, t):
    """Colour a moved t of the way to colour b (both '#rrggbb')."""
    try:
        ra, ga, ba = int(a[1:3], 16), int(a[3:5], 16), int(a[5:7], 16)
        rb, gb, bb = int(b[1:3], 16), int(b[3:5], 16), int(b[5:7], 16)
        return "#%02x%02x%02x" % (round(ra + (rb - ra) * t), round(ga + (gb - ga) * t), round(ba + (bb - ba) * t))
    except (ValueError, IndexError):
        return a


def nav_icon(kind, strong=False, size=56):
    """A see-through round button (PIL image, RGBA): 'L' / 'R' arrow or 'G' gallery grid."""
    from PIL import Image, ImageDraw
    k = 4
    big = Image.new("RGBA", (size * k, size * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    a_bg = 150 if strong else 85
    d.ellipse((2, 2, size * k - 3, size * k - 3), fill=(15, 15, 15, a_bg))
    ink = (255, 255, 255, 245 if strong else 205)
    c = size * k / 2
    u = size * k / 100
    if kind in ("L", "R"):
        s = -1 if kind == "L" else 1
        pts = [(c - s * 9 * u, c - 22 * u), (c + s * 11 * u, c), (c - s * 9 * u, c + 22 * u)]
        d.line(pts, fill=ink, width=int(6 * u), joint="curve")
        for p in (pts[0], pts[2]):
            d.ellipse((p[0] - 3 * u, p[1] - 3 * u, p[0] + 3 * u, p[1] + 3 * u), fill=ink)
    elif kind == "T":                                                 # "read the text": a scan frame around a letter
        w = int(5 * u)
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            x, y = c + sx * 28 * u, c + sy * 28 * u
            d.line([(x - sx * 14 * u, y), (x, y), (x, y - sy * 14 * u)], fill=ink, width=w, joint="curve")
        d.line([(c - 13 * u, c - 13 * u), (c + 13 * u, c - 13 * u)], fill=ink, width=w)
        d.line([(c, c - 13 * u), (c, c + 15 * u)], fill=ink, width=w)
    elif kind == "P":                                                 # the Paint tool's logo
        from toolbox_app.paintlogo import glyph_paint
        g = int(size * k * 0.76)
        layer = Image.new("RGBA", (g, g), (0, 0, 0, 0))
        glyph_paint(ImageDraw.Draw(layer), g, (28, 28, 36, 255))
        alpha = 245 if strong else 215
        layer.putalpha(layer.getchannel("A").point(lambda a: a * alpha // 255))
        off = (size * k - g) // 2
        big.alpha_composite(layer, (off, off))
    else:
        for i in range(3):
            for j in range(3):
                x0 = c + (i - 1) * 17 * u - 6.5 * u
                y0 = c + (j - 1) * 17 * u - 6.5 * u
                d.rounded_rectangle((x0, y0, x0 + 13 * u, y0 + 13 * u), radius=2 * u, fill=ink)
    return big.resize((size, size), Image.LANCZOS)


# --------------------------------------------------------------------------------------------- the window
class Viewer:
    HIDE_AFTER = 2.5

    def __init__(self, root, path, backend=None, server=None):
        self.root = root
        self.backend = backend                 # tests hand in a fake sound output
        self.server = server                   # the shared-window listener (several files opened together)
        self.kind = None
        self.path = None
        self.files = []
        self.folder = ""
        self.index = 0
        self.fullscreen = False
        self.cache = {}                        # path -> PIL image (a few, so next/previous is instant)
        self.cache_order = []
        self.results = queue.Queue()
        self._load_token = 0
        self.codes = []                        # QR codes / barcodes found in the picture on screen
        self.img = None
        self.zoom = 1.0
        self.fit = True
        self.cx = self.cy = 0.0
        self.rotation = 0
        self.photo = None
        self.frames_info = None                # animated picture: (image, frame count, delays)
        self.gif_i = 0
        self.gif_next = 0.0
        self.gif_cache = {}
        self.gif_playing = True
        self.video = None
        self.audio = None
        self.pending = None
        self.info = None
        self.probe_text = ""
        self.vsize = (0, 0)
        self.playing = False
        self.t0 = 0.0
        self.base = 0.0
        self.volume = 1.0
        self.muted = False
        self.speed = 1.0
        self.holding = False
        self.hold_prev = 1.0
        self.last_move = time.time()
        self.controls_on = False
        self.ffmpeg = None
        self.btns = []                         # (x0, y0, x1, y1, name) of the play-bar buttons just drawn
        self.hover = None
        self._press = None                     # the button (or bar part) a mouse press started on
        self._drag = None
        self._resize_job = None
        self._render_job = None
        self._seek_job = None
        self._hold_job = None
        self._click_job = None
        self._audio_end = None
        self._show_one = False
        self.msg = ""
        self.view = None                       # the text editor / archive explorer / hex view in the window
        self.playlist = []
        self.pl_index = 0
        self.pl_frame = None
        self.pl_list = None
        self.repeat_var = tk.BooleanVar(value=False)
        self.subs = []                         # subtitles.Track list
        self.sub_i = -1
        self.sub_delay = 0.0
        self.sub_scale = 1.0
        self._sub_key = None
        self.sub_results = queue.Queue()
        self.gallery = False
        self.g_scroll = 0
        self.g_sel = 0
        self.thumbs = {}
        self.thumb_order = []
        self._thumb_q = None
        self._thumb_wanted = set()
        self._nav_imgs = {}
        self.ocr_mode, self.ocr_box, self.ocr_win, self.ocr_busy = False, None, None, False
        self.nav_on = False
        self._gallery_job = None

        root.configure(bg=BG)
        self.canvas = tk.Canvas(root, bg=BG, highlightthickness=0, bd=0, cursor="arrow")
        self.canvas.pack(fill="both", expand=True)
        self.host = tk.Frame(root, bg=BG)
        self.text_frame = self.host
        self._bind()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(15, self.tick)

    # ------------------------------------------------------------------ compat with the first viewer
    @property
    def text(self):
        return getattr(self.view, "text", None) if self.view is not None else None

    def _maybe_more(self):
        if self.view is not None and hasattr(self.view, "maybe_more"):
            self.view.maybe_more()

    def toggle_wrap(self):
        if self.view is not None and hasattr(self.view, "toggle_wrap_key"):
            self.view.toggle_wrap_key()

    # ------------------------------------------------------------------ setup / events
    def _key(self, seq, fn, always=False):
        """Bind a key on the whole window; a text editor / explorer in the window gets its own keys instead."""
        def handler(e):
            if self.view is not None and not always:
                return None
            if e.widget.winfo_class() in ("Entry", "Listbox", "Text", "TEntry", "Spinbox") and not always:
                return None
            return fn()
        self.root.bind(seq, handler)

    def _bind(self):
        r, c = self.root, self.canvas
        r.bind("<Escape>", lambda e: self.escape())
        r.bind("<F11>", lambda e: self.toggle_fullscreen())
        r.bind("<Alt-Left>", lambda e: self.step(-1))
        r.bind("<Alt-Right>", lambda e: self.step(1))
        self._key("<Left>", lambda: self.arrow(-1))
        self._key("<Right>", lambda: self.arrow(1))
        self._key("<Prior>", lambda: self.gallery_page(-1) if self.gallery else
                  self.av_step(-1) if self.kind in ("video", "audio") else self.step(-1))
        self._key("<Next>", lambda: self.gallery_page(1) if self.gallery else
                  self.av_step(1) if self.kind in ("video", "audio") else self.step(1))
        self._key("<Up>", lambda: self.gallery_move(0, -1) if self.gallery else
                  self.volume_by(0.05) if self.kind in ("video", "audio") else None)
        self._key("<Down>", lambda: self.gallery_move(0, 1) if self.gallery else
                  self.volume_by(-0.05) if self.kind in ("video", "audio") else None)
        self._key("<space>", self.space)
        self._key("<f>", self.toggle_fullscreen)
        self._key("<m>", self.toggle_mute)
        self._key("<r>", self.rotate)
        self._key("<Key-0>", self.set_fit)
        self._key("<Key-1>", self.actual_size)
        self._key("<a>", lambda: self.arrow(-1))
        self._key("<d>", lambda: self.arrow(1))
        self._key("<j>", lambda: self.skip(-10))
        self._key("<l>", lambda: self.skip(10))
        self._key("<bracketleft>", lambda: self.speed_by(-1))
        self._key("<bracketright>", lambda: self.speed_by(1))
        self._key("<backslash>", lambda: self.set_speed(1.0))
        self._key("<v>", self.cycle_subtitles)
        self._key("<g>", self.g_key)
        self._key("<h>", lambda: self.delay_by(0.1) if self.kind == "video" else None)
        self._key("<p>", self.toggle_playlist)
        self._key("<t>", self.ocr_toggle)
        self._key("<n>", lambda: self.av_step(1))
        self._key("<b>", lambda: self.av_step(-1))
        self._key("<Home>", self.first)
        self._key("<End>", self.last)
        self._key("<Return>", self.enter_key)
        self._key("<Delete>", lambda: None)
        c.bind("<Configure>", self.on_resize)
        r.bind("<MouseWheel>", self.on_wheel)
        r.bind("<Button-4>", lambda e: self.on_wheel(e, 120))
        r.bind("<Button-5>", lambda e: self.on_wheel(e, -120))
        c.bind("<ButtonPress-1>", self.on_press)
        c.bind("<B1-Motion>", self.on_drag)
        c.bind("<ButtonRelease-1>", self.on_release)
        c.bind("<Double-Button-1>", self.on_double)
        c.bind("<Motion>", self.on_motion)
        c.bind("<Leave>", self.on_leave)
        c.bind("<Button-3>", self.on_right)

    def on_leave(self, _e=None):
        if self.hover is not None:
            self.hover = None
            if self.controls_on:
                self.draw_controls()

    def on_right(self, e):
        if self.kind in ("image", "gif") and not self.gallery:
            self.step(1)

    def on_motion(self, e=None):
        self.last_move = time.time()
        if e is not None:
            self._mx = e.x
        if self.kind in ("video", "audio"):
            if not self.controls_on:
                self.controls_on = True
                self.canvas.configure(cursor="arrow")
                self.draw_controls()
            name = self.button_at(e.x, e.y) if e is not None else None
            if name != self.hover:
                self.hover = name
                self.canvas.configure(cursor="hand2" if name else "arrow")
                self.draw_controls()
        elif self.kind in ("image", "gif") and e is not None:
            if self.gallery:
                i = gallery_cell_at(e.x, e.y, self.canvas.winfo_width(), self.g_scroll, len(self.pic_paths()))
                if i is not None and i != self.g_sel:
                    self.g_sel = i
                    self.schedule_gallery()
                self.canvas.configure(cursor="hand2" if i is not None else "arrow")
                return
            name = self.nav_at(e.x, e.y)
            if name != self.hover or not self.nav_on:
                self.hover = name
                self.nav_on = True
                self.canvas.configure(cursor="hand2" if name else "arrow")
                self.draw_nav()

    # ------------------------------------------------------------------ opening
    def open(self, path):
        path = os.path.abspath(str(path))
        self.files = siblings(path)
        name = Path(path).name
        self.index = self.files.index(name) if name in self.files else 0
        if name not in self.files:
            self.files = [name]
            self.index = 0
        self.folder = str(Path(path).parent)
        self.playlist, self.pl_index = [], 0
        if kind_of(path) in ("video", "audio"):
            self.playlist, self.pl_index = [path], 0
        self.load(self.current_path())

    def current_path(self):
        return os.path.join(self.folder, self.files[self.index])

    def group_names(self):
        """The files Left/Right steps through: the ones of the same group as the one on screen."""
        g = group_of(self.kind)
        return [n for n in self.files if group_of(kind_of(n)) == g]

    def pic_paths(self):
        return [os.path.join(self.folder, n) for n in self.files if kind_of(n) in ("image", "gif")]

    def step(self, d):
        names = self.group_names()
        if len(names) < 2:
            return
        cur = self.files[self.index]
        i = names.index(cur) if cur in names else 0
        self.go_name(names[(i + d) % len(names)])

    def go_name(self, name):
        if name in self.files:
            self.go(self.files.index(name))

    def go(self, i):
        if not self.files or i == self.index and self.path:
            return
        self.index = max(0, min(len(self.files) - 1, i))
        self.load(self.current_path())

    def first(self):
        if self.gallery:
            return self.gallery_ends(False)
        names = self.group_names()
        if names and self.kind not in VIEW_KINDS:
            self.go_name(names[0])

    def last(self):
        if self.gallery:
            return self.gallery_ends(True)
        names = self.group_names()
        if names and self.kind not in VIEW_KINDS:
            self.go_name(names[-1])

    def enter_key(self):
        if self.gallery:
            self.gallery_open(self.g_sel)
        elif self.ocr_mode:
            self.ocr_read(None)

    def load(self, path):
        self.ocr_mode, self.ocr_box = False, None
        self.stop_media()
        self.close_gallery(redraw=False)
        self.path = path
        self.kind = detect_kind(path)
        name = Path(path).name
        if name in self.files:
            self.index = self.files.index(name)
        self.msg = ""
        self._load_token += 1
        keep_view = self.view is not None and self.kind == "text" and hasattr(self.view, "open_path")
        if not keep_view:
            self.close_view()
        self.canvas.delete("all")
        self.photo = None
        self.img = None
        self.frames_info = None
        self.gif_cache = {}
        self.rotation = 0
        self.fit = True
        self.codes = []
        self.subs, self.sub_i, self.sub_delay, self._sub_key = [], -1, 0.0, None
        self.set_title()
        if self.kind in ("image", "gif", "video", "audio") or self.kind not in VIEW_KINDS:
            self.host.pack_forget()
            self.canvas.pack(fill="both", expand=True)
        if self.kind in ("image", "gif"):
            self.canvas.configure(cursor="arrow")
            self.load_image(path, self._load_token)
        elif self.kind in ("video", "audio"):
            if path in self.playlist:
                self.pl_index = self.playlist.index(path)
            self.start_av(path)
            self.refresh_playlist()
        elif self.kind in VIEW_KINDS:
            self.show_view(path)
        elif self.kind in HANDOFF:
            self.hand_off(path)
        else:
            self.say("This kind of file can't be shown here.")

    def set_title(self, extra=""):
        names = self.group_names() if self.kind in ("image", "gif") else []
        if self.kind in ("video", "audio") and len(self.playlist) > 1:
            pos = f"  ({self.pl_index + 1}/{len(self.playlist)})"
        elif len(names) > 1 and os.path.basename(self.path or "") in names:
            pos = f"  ({names.index(os.path.basename(self.path)) + 1}/{len(names)})"
        else:
            pos = ""
        self.root.title(f"{Path(self.path).name}{pos}{('  -  ' + extra) if extra else ''}  -  Toolbox viewer")

    def say(self, text):
        self.msg = text
        self.canvas.delete("msg")
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        self.canvas.create_text(w // 2, h // 2, text=text, fill=MUTED, font=("Segoe UI", 13), tags="msg", width=max(200, w - 80),
                                justify="center")

    def hand_off(self, path):
        """A PDF / Word file or a book: the tool made for it opens it."""
        tool = HANDOFF.get(self.kind)
        self.say(f"Opening in {tool}...")
        try:
            spawn_tool(tool, path)
        except Exception as e:                                        # noqa: BLE001
            self.say(f"Couldn't start {tool}: {e}")

    # ------------------------------------------------------------------ views inside the window
    def show_view(self, path):
        self.canvas.pack_forget()
        self.host.pack(fill="both", expand=True)
        if self.view is not None and self.kind == "text" and hasattr(self.view, "open_path"):
            self.view.open_path(path)
            return
        for ch in self.host.winfo_children():
            ch.destroy()
        try:
            if self.kind == "text":
                from toolbox_app import texteditor
                self.view = texteditor.EditorView(self.host, self, path)
            elif self.kind == "archive":
                from toolbox_app import archive_view
                self.view = archive_view.ArchiveView(self.host, self, path)
            elif self.kind == "model":
                from toolbox_app import modelview
                self.view = modelview.ModelView(self.host, self, path)
            elif self.kind == "sql":
                from toolbox_app import sqlview, texteditor
                try:
                    self.view = sqlview.SqlView(self.host, self, path)
                except sqlview.SqlError:                             # too big to run: the plain editor still shows it
                    self.kind = "text"
                    self.view = texteditor.EditorView(self.host, self, path)
            elif self.kind == "database":
                from toolbox_app import dbview
                try:
                    self.view = dbview.DbView(self.host, self, path)
                except dbview.DbError:                               # not really a database: its bytes are still worth a look
                    from toolbox_app import hexview
                    self.view = hexview.HexView(self.host, self, path)
            else:
                from toolbox_app import hexview
                self.view = hexview.HexView(self.host, self, path)
        except Exception as e:                                        # noqa: BLE001
            self.view = None
            self.host.pack_forget()
            self.canvas.pack(fill="both", expand=True)
            self.say(f"Couldn't open this file: {e}")

    def close_view(self):
        if self.view is not None:
            try:
                self.view.destroy()
            except Exception:                                         # noqa: BLE001
                pass
            self.view = None
        for ch in self.host.winfo_children():
            ch.destroy()
        self.host.pack_forget()

    def open_extra(self, path):
        """A file another viewer window handed over (Explorer started one per selected file)."""
        path = os.path.abspath(path)
        k = detect_kind(path)
        if k in ("video", "audio") and self.kind in ("video", "audio"):
            self.enqueue([path])
        elif k == "text" and self.view is not None and hasattr(self.view, "open_path"):
            self.view.open_path(path)
        elif k in ("image", "gif") and self.kind in ("image", "gif"):
            name = Path(path).name
            if os.path.normcase(str(Path(path).parent)) == os.path.normcase(self.folder):
                if name not in self.files:
                    self.files.append(name)
                    self.files.sort(key=natural_key)
                    self.index = self.files.index(Path(self.path).name)
            elif path not in self.files:
                self.files.append(path)
            self.set_title()
            if self.gallery:
                self.schedule_gallery()

    def accepts_forward(self, path):
        return True

    # ------------------------------------------------------------------ pictures
    def load_image(self, path, token):
        img = self.cache.get(path)
        if img is not None:
            self.got_image(path, token, img, None)
            return
        self.say("Opening...")
        threading.Thread(target=self._decode, args=(path, token), daemon=True).start()

    def _decode(self, path, token):
        try:
            from PIL import Image, ImageOps
            try:
                import pillow_heif
                pillow_heif.register_heif_opener()
            except Exception:                                     # noqa: BLE001
                pass
            img = Image.open(path)
            frames = getattr(img, "n_frames", 1)
            if frames > 1 and (kind_of(path) == "gif" or Path(path).suffix.lower() in (".webp", ".png", ".apng")):
                delays = []
                for i in range(frames):
                    img.seek(i)
                    delays.append(max(20, int(img.info.get("duration", 100) or 100)))
                img.seek(0)
                self.results.put(("anim", path, token, img, delays))
                return
            img = ImageOps.exif_transpose(img)
            img.load()
            if img.mode not in ("RGB", "RGBA", "L", "LA"):
                img = img.convert("RGBA" if "A" in img.getbands() or img.mode == "P" else "RGB")
            self.results.put(("image", path, token, img, None))
        except Exception as e:                                    # noqa: BLE001
            self.results.put(("error", path, token, str(e), None))

    def got_image(self, path, token, img, delays):
        if token != self._load_token:
            if delays is None:
                self.remember(path, img)
            return
        self.msg = ""
        self.canvas.delete("msg")
        self.img = img
        self.fit = True
        self.cx, self.cy = img.width / 2, img.height / 2
        if delays is not None:
            self.frames_info = (img, len(delays), delays)
            self.gif_i, self.gif_next = 0, time.time()
            self.kind = "gif"
        else:
            self.kind = "image" if self.kind == "gif" else self.kind
            self.remember(path, img)
        self.render()
        self.set_title(f"{img.width}x{img.height}")
        self.preload_neighbors()
        self.nav_on = True
        self.draw_nav()
        self.find_codes(token, self.current_frame())

    def find_codes(self, token, img):
        """Look for QR codes / barcodes in the picture just opened (a badge appears when there are some)."""
        def done(codes):
            if token == self._load_token and codes:
                self.codes = codes
                self.draw_nav()
        codeview.scan_async(self.canvas, img.copy(), done)

    def codes_box(self):
        w = self.canvas.winfo_width()
        return (w - 150, 10, w - 10, 38)

    def draw_codes_badge(self):
        c = self.canvas
        if not self.codes:
            return
        x0, y0, x1, y1 = self.codes_box()
        c.create_rectangle(x0, y0, x1, y1, fill="#1d3b63", outline="#6fa8ff", tags="nav")
        c.create_text((x0 + x1) // 2, (y0 + y1) // 2, text="\u25a6 " + codeview.label(len(self.codes)).replace(" found", ""),
                      fill="#ffffff", font=("Segoe UI", 10, "bold"), tags="nav")

    def remember(self, path, img):
        self.cache[path] = img
        if path in self.cache_order:
            self.cache_order.remove(path)
        self.cache_order.append(path)
        while len(self.cache_order) > CACHE_IMAGES:
            self.cache.pop(self.cache_order.pop(0), None)

    def preload_neighbors(self):
        if self.kind != "image":
            return
        names = self.group_names()
        if len(names) < 2:
            return
        cur = self.files[self.index]
        i = names.index(cur) if cur in names else 0
        for d in (1, -1):
            p = os.path.join(self.folder, names[(i + d) % len(names)])
            if p not in self.cache and kind_of(p) == "image":
                threading.Thread(target=self._decode, args=(p, -1), daemon=True).start()

    def view_size(self):
        return max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())

    def current_frame(self):
        if self.frames_info is None:
            return self.img
        im, _n, _d = self.frames_info
        try:
            im.seek(self.gif_i)
            return im.convert("RGBA")
        except Exception:                                         # noqa: BLE001
            return im

    def render(self, frame=None):
        """Draw the visible part of the picture. Only that part is resized, so zooming in stays quick."""
        if self.img is None or self.kind not in ("image", "gif") or self.gallery:
            return
        from PIL import Image, ImageTk
        src = frame if frame is not None else self.current_frame()
        if self.rotation:
            src = src.rotate(-self.rotation, expand=True)
        vw, vh = self.view_size()
        iw, ih = src.size
        if self.fit:
            self.zoom = fit_zoom(iw, ih, vw, vh)
            self.cx, self.cy = iw / 2, ih / 2
        self.cx, self.cy = clamp_center(self.cx, self.cy, iw, ih, vw, vh, self.zoom)
        z = self.zoom
        x0 = max(0.0, self.cx - vw / z / 2)
        y0 = max(0.0, self.cy - vh / z / 2)
        x1 = min(float(iw), self.cx + vw / z / 2)
        y1 = min(float(ih), self.cy + vh / z / 2)
        crop = src.crop((int(x0), int(y0), max(int(x0) + 1, int(x1 + .999)), max(int(y0) + 1, int(y1 + .999))))
        out = (max(1, round((x1 - x0) * z)), max(1, round((y1 - y0) * z)))
        if crop.size != out:
            method = Image.NEAREST if z >= 3 else Image.BILINEAR
            crop = crop.resize(out, method, reducing_gap=2.0) if z < 1 else crop.resize(out, method)
        self.photo = ImageTk.PhotoImage(crop)
        px = vw // 2 + round((x0 + (x1 - x0) / 2 - self.cx) * z)
        py = vh // 2 + round((y0 + (y1 - y0) / 2 - self.cy) * z)
        self.canvas.delete("pic")
        self.canvas.create_image(px, py, image=self.photo, anchor="center", tags="pic")
        self.canvas.tag_lower("pic")

    def schedule_render(self):
        if self._render_job is None:
            self._render_job = self.root.after(8, self._do_render)

    def _do_render(self):
        self._render_job = None
        self.render()
        if self.img is not None and not self.gallery:
            self.set_title(f"{self.img.width}x{self.img.height}   {round(self.zoom * 100)}%")

    def set_fit(self):
        if self.kind in ("image", "gif"):
            self.fit = True
            self.schedule_render()

    def actual_size(self):
        if self.kind in ("image", "gif") and self.img is not None:
            self.fit = False
            self.zoom = 1.0
            self.schedule_render()

    def rotate(self):
        if self.kind in ("image", "gif") and self.img is not None:
            self.rotation = (self.rotation + 90) % 360
            self.fit = True
            self.gif_cache = {}
            self.schedule_render()

    def zoom_at(self, factor, x, y):
        if self.img is None:
            return
        vw, vh = self.view_size()
        old = self.zoom
        new = min(32.0, max(0.02, old * factor))
        # keep the point under the mouse where it is
        ix = self.cx + (x - vw / 2) / old
        iy = self.cy + (y - vh / 2) / old
        self.zoom = new
        self.cx = ix - (x - vw / 2) / new
        self.cy = iy - (y - vh / 2) / new
        self.fit = False
        self.gif_cache = {}
        self.schedule_render()

    # ------------------------------------------------------------------ pictures: arrows and the gallery
    def nav_image(self, key, strong):
        k = (key, strong)
        if k not in self._nav_imgs:
            from PIL import ImageTk
            self._nav_imgs[k] = ImageTk.PhotoImage(nav_icon(key, strong))
        return self._nav_imgs[k]

    def nav_centers(self):
        """The see-through buttons and where they sit: Paint on every picture; arrows and gallery with 2+ pictures."""
        w, h = self.view_size()
        if len(self.pic_paths()) < 2:
            return {"T": (w - 116, h - 44), "P": (w - 44, h - 44)}
        return {"L": (44, h // 2), "R": (w - 44, h // 2), "G": (w - 44, h - 44), "P": (w - 116, h - 44), "T": (w - 188, h - 44)}

    def nav_at(self, x, y):
        """Which see-through button the mouse is over: 'L', 'R', 'G', 'P', 'T' (read the text) or None."""
        for name, (cx, cy) in self.nav_centers().items():
            if (x - cx) ** 2 + (y - cy) ** 2 <= 32 ** 2:
                return name
        return None

    def draw_nav(self):
        c = self.canvas
        c.delete("nav")
        if self.kind not in ("image", "gif") or self.gallery or not self.nav_on:
            return
        try:
            for name, (cx, cy) in self.nav_centers().items():
                c.create_image(cx, cy, image=self.nav_image(name, name == self.hover), tags="nav")
        except Exception:                                             # noqa: BLE001 - never lose the picture over an icon
            pass
        self.draw_codes_badge()

    def open_in_paint(self):
        """Open this picture in the Paint tool (the same picture, a copy of the file is never made)."""
        if self.kind not in ("image", "gif") or not self.path or self.gallery:
            return
        try:
            spawn_tool("Paint", self.path)
            self.flash("Opening in Paint...")
        except Exception as e:                                        # noqa: BLE001
            self.say(f"Couldn't start Paint: {e}")

    # ------------------------------------------------------------------ reading the text in a picture
    def ocr_toggle(self):
        """The text-reader button (or T): drag a box around some text in the picture and it is read out. Enter reads all of it."""
        if self.kind not in ("image", "gif") or self.gallery or self.img is None:
            return
        if self.ocr_mode:
            self.ocr_cancel()
            return
        self.ocr_mode = True
        self.ocr_box = None
        self.canvas.configure(cursor="crosshair")
        self.flash("Drag a box around the text  -  Enter reads the whole picture  -  Esc cancels")

    def ocr_cancel(self):
        self.ocr_mode = False
        self.ocr_box = None
        self.canvas.delete("ocrbox")
        self.canvas.configure(cursor="arrow")

    def draw_ocr_box(self):
        c = self.canvas
        c.delete("ocrbox")
        if not self.ocr_box:
            return
        x0, y0, x1, y1 = self.ocr_box
        c.create_rectangle(x0, y0, x1, y1, outline="#000000", width=3, tags="ocrbox")
        c.create_rectangle(x0, y0, x1, y1, outline=ACCENT, width=1, dash=(5, 3), tags="ocrbox")

    def ocr_source(self, box):
        """The picture (or the part inside the dragged box) to read, as a PIL image; None when the box misses the picture."""
        src = self.current_frame()
        if src is None:
            return None
        if self.rotation:
            src = src.rotate(-self.rotation, expand=True)
        if box is None:
            return src.convert("RGB")
        vw, vh = self.view_size()
        reg = ocr_region(box, self.cx, self.cy, self.zoom, vw, vh, src.width, src.height)
        if reg is None:
            return None
        return src.crop(reg).convert("RGB")

    def ocr_read(self, box):
        if self.ocr_busy or not self.ocr_mode:
            return
        im = self.ocr_source(box)
        if im is None:
            self.ocr_box = None
            self.canvas.delete("ocrbox")
            self.flash("Drag a bigger box around the text")
            return
        self.ocr_busy = True
        self.flash("Reading the text...")
        token = self._load_token

        def work():
            from toolbox_app import ocr_engine
            try:
                text, err = ocr_engine.recognize(im), ""
            except Exception as e:                                    # noqa: BLE001
                text, err = "", str(e) or "The text could not be read."
            self.results.put(("ocr", text, token, err, None))          # (the window's own loop picks it up: no Tk calls from here)
        threading.Thread(target=work, daemon=True).start()

    def ocr_done(self, text, err, token):
        self.ocr_busy = False
        self.ocr_cancel()
        if token != self._load_token:
            return
        self.show_ocr_result(text, err)

    def show_ocr_result(self, text, err=""):
        if self.ocr_win is not None:
            try:
                self.ocr_win.destroy()
            except tk.TclError:
                pass
        win = tk.Toplevel(self.root)
        self.ocr_win = win
        win.title("Text from the picture  -  Toolbox viewer")
        win.configure(bg=SURFACE)
        win.geometry("520x360")
        win.transient(self.root)
        info = err or ("" if text.strip() else "No text was found in that part of the picture.")
        box = tk.Text(win, wrap="word", bg=BG, fg=FG, insertbackground=FG, relief="flat", font=("Segoe UI", 11), padx=10, pady=8)
        bar = tk.Frame(win, bg=SURFACE)
        bar.pack(side="bottom", fill="x", padx=8, pady=6)
        box.pack(fill="both", expand=True)
        box.insert("1.0", text)
        status = tk.Label(bar, text=info, bg=SURFACE, fg=MUTED, anchor="w", font=("Segoe UI", 9))

        def copy():
            data = box.get("1.0", "end-1c")
            self.root.clipboard_clear()
            self.root.clipboard_append(data)
            status.configure(text="Copied.")
        tk.Button(bar, text="Copy all", command=copy, padx=10).pack(side="left")
        tk.Button(bar, text="Close", command=win.destroy, padx=10).pack(side="left", padx=6)
        status.pack(side="left", fill="x", expand=True, padx=8)
        self.ocr_text = text
        if text.strip():
            copy_sel = box.get("1.0", "end-1c")
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append(copy_sel)
                status.configure(text="Copied to the clipboard too.")
            except tk.TclError:
                pass
        win.focus_set()

    def g_key(self):
        if self.kind in ("image", "gif"):
            self.toggle_gallery()
        elif self.kind == "video":
            self.delay_by(-0.1)

    def toggle_gallery(self):
        if self.gallery:
            self.close_gallery()
        else:
            self.open_gallery()

    def open_gallery(self):
        paths = self.pic_paths()
        if self.kind not in ("image", "gif") or len(paths) < 2:
            return
        self.gallery = True
        cur = os.path.normcase(self.path)
        self.g_sel = next((i for i, p in enumerate(paths) if os.path.normcase(p) == cur), 0)
        w, h = self.view_size()
        cols = gallery_cols(w)
        row = self.g_sel // cols
        self.g_scroll = max(0, row * CELL_H - (h - GALLERY_TOP) // 2 + CELL_H // 2)
        self.canvas.delete("all")
        self.canvas.configure(cursor="arrow")
        self.draw_gallery()
        self.set_title("all pictures")

    def close_gallery(self, redraw=True):
        if not self.gallery:
            return
        self.gallery = False
        self.canvas.delete("all")
        if redraw and self.img is not None:
            self.render()
            self.draw_nav()
            self.set_title(f"{self.img.width}x{self.img.height}")

    def gallery_open(self, i):
        paths = self.pic_paths()
        if i is None or not 0 <= i < len(paths):
            return
        p = paths[i]
        self.close_gallery(redraw=False)
        self.canvas.delete("all")
        if os.path.normcase(p) == os.path.normcase(self.path) and self.img is not None:
            self.render()
            self.draw_nav()
            return
        self.go_path(p)

    def go_path(self, p):
        name = Path(p).name
        if os.path.isabs(p) and os.path.normcase(str(Path(p).parent)) == os.path.normcase(self.folder) and name in self.files:
            self.go_name(name)
        elif p in self.files:
            self.go_name(p)
        else:
            self.load(p)

    def schedule_gallery(self):
        if self._gallery_job is None:
            self._gallery_job = self.root.after(12, self._do_gallery)

    def _do_gallery(self):
        self._gallery_job = None
        if self.gallery:
            self.draw_gallery()

    def request_thumb(self, path):
        if path in self.thumbs or path in self._thumb_wanted:
            return
        self._thumb_wanted.add(path)
        if self._thumb_q is None:
            self._thumb_q = queue.LifoQueue()
            threading.Thread(target=self._thumb_worker, daemon=True).start()
        self._thumb_q.put(path)

    def _thumb_worker(self):
        while True:
            path = self._thumb_q.get()
            try:
                self.results.put(("thumb", path, -2, make_thumb(path), None))
            except Exception:                                         # noqa: BLE001
                self.results.put(("thumb", path, -2, None, None))

    def got_thumb(self, path, img):
        from PIL import ImageTk
        self._thumb_wanted.discard(path)
        self.thumbs[path] = ImageTk.PhotoImage(img) if img is not None else False
        self.thumb_order.append(path)
        while len(self.thumb_order) > 700:
            self.thumbs.pop(self.thumb_order.pop(0), None)
        if self.gallery:
            self.schedule_gallery()

    def gallery_geometry(self, count):
        w, h = self.view_size()
        cols = gallery_cols(w)
        rows = (count + cols - 1) // cols
        view_h = max(1, h - GALLERY_TOP)
        self.g_scroll = max(0, min(self.g_scroll, max(0, rows * CELL_H - view_h)))
        return w, h, cols, rows

    def draw_gallery(self):
        c = self.canvas
        c.delete("g")
        paths = self.pic_paths()
        w, h, cols, rows = self.gallery_geometry(len(paths))
        left = (w - cols * CELL_W) // 2
        c.create_rectangle(0, 0, w, h, fill=BG, outline="", tags="g")
        first = int(self.g_scroll // CELL_H)
        last = int((self.g_scroll + h - GALLERY_TOP) // CELL_H)
        cur = os.path.normcase(self.path or "")
        for row in range(first, last + 1):
            for col in range(cols):
                i = row * cols + col
                if i >= len(paths):
                    break
                p = paths[i]
                x = left + col * CELL_W
                y = GALLERY_TOP + row * CELL_H - self.g_scroll
                sel = i == self.g_sel
                here = os.path.normcase(p) == cur
                c.create_rectangle(x + 6, y + 6, x + CELL_W - 6, y + CELL_H - 6, fill=SELECT if sel else SURFACE,
                                   outline=ACCENT if (sel or here) else TRACK, width=2 if (sel or here) else 1, tags="g")
                th = self.thumbs.get(p)
                if th:
                    c.create_image(x + CELL_W // 2, y + 12 + THUMB_H // 2, image=th, tags="g")
                else:
                    c.create_text(x + CELL_W // 2, y + 12 + THUMB_H // 2, text="..." if th is None else "?", fill=MUTED,
                                  font=("Segoe UI", 14), tags="g")
                    if th is None:
                        self.request_thumb(p)
                name = os.path.basename(p)
                if len(name) > 24:
                    name = name[:11] + "..." + name[-10:]
                c.create_text(x + CELL_W // 2, y + CELL_H - 20, text=name, fill=FG, font=("Segoe UI", 9), tags="g")
        bar = self.gallery_bar(w, h, rows)
        if bar:
            c.create_rectangle(w - 12, GALLERY_TOP + 4, w - 4, h - 4, fill=SURFACE, outline="", tags="g")
            c.create_rectangle(*bar, fill=ACCENT if self._press and self._press[0] == "gbar" else MUTED, outline="", tags="g")
        c.create_rectangle(0, 0, w, GALLERY_TOP - 4, fill=BG, outline="", tags="g")
        c.create_text(16, GALLERY_TOP // 2 - 2, anchor="w", fill=FG, font=("Segoe UI", 12, "bold"), tags="g",
                      text=f"{len(paths)} pictures")
        c.create_text(w - 16, GALLERY_TOP // 2 - 2, anchor="e", fill=MUTED, font=("Segoe UI", 10), tags="g",
                      text="Click one to open it   -   G or Esc to go back")

    def gallery_scroll_by(self, pixels):
        self.g_scroll += pixels
        self.gallery_geometry(len(self.pic_paths()))                  # keeps it inside the list
        self.schedule_gallery()

    def gallery_page(self, d):
        self.gallery_scroll_by(d * max(CELL_H, self.view_size()[1] - GALLERY_TOP - CELL_H))
        w, h, cols, rows = self.gallery_geometry(len(self.pic_paths()))
        row = int((self.g_scroll + (h - GALLERY_TOP) // 2) // CELL_H)               # the selection follows to the middle row
        self.g_sel = max(0, min(len(self.pic_paths()) - 1, row * cols + self.g_sel % cols))

    def gallery_ends(self, end):
        n = len(self.pic_paths())
        self.g_sel = n - 1 if end else 0
        self.g_scroll = 10 ** 9 if end else 0
        self.gallery_geometry(n)
        self.schedule_gallery()

    def gallery_bar(self, w, h, rows):
        """(x0, top, x1, bottom) of the scroll thumb, or None when everything fits."""
        view_h = max(1, h - GALLERY_TOP)
        total = rows * CELL_H
        if total <= view_h:
            return None
        track = view_h - 8
        th = max(36, track * view_h / total)
        top = GALLERY_TOP + 4 + (track - th) * (self.g_scroll / max(1, total - view_h))
        return w - 12, top, w - 4, top + th

    def gallery_bar_drag(self, y):
        """Scroll so the thumb is under the pointer at height y."""
        w, h, cols, rows = self.gallery_geometry(len(self.pic_paths()))
        view_h = max(1, h - GALLERY_TOP)
        total = rows * CELL_H
        track = view_h - 8
        th = max(36, track * view_h / total)
        frac = (y - GALLERY_TOP - 4 - th / 2) / max(1, track - th)
        self.g_scroll = max(0, min(1, frac)) * (total - view_h)
        self.schedule_gallery()

    def gallery_scroll_to(self, i):
        w, h, cols, rows = self.gallery_geometry(len(self.pic_paths()))
        top = (i // cols) * CELL_H
        view_h = h - GALLERY_TOP
        if top < self.g_scroll:
            self.g_scroll = top
        elif top + CELL_H > self.g_scroll + view_h:
            self.g_scroll = top + CELL_H - view_h

    def gallery_move(self, dx, dy):
        n = len(self.pic_paths())
        cols = gallery_cols(self.view_size()[0])
        i = self.g_sel + dx + dy * cols
        self.g_sel = max(0, min(n - 1, i))
        self.gallery_scroll_to(self.g_sel)
        self.schedule_gallery()

    # ------------------------------------------------------------------ mouse
    def on_wheel(self, e, delta=None):
        d = delta if delta is not None else e.delta
        if self.view is not None:
            return                                                    # a text editor / explorer scrolls itself
        if self.gallery:
            self.gallery_scroll_by(-d / 120.0 * CELL_H * 0.6)         # touchpads send small steps: scroll by that much
        elif self.kind in ("image", "gif"):
            self.zoom_at(1.15 if d > 0 else 1 / 1.15, e.x, e.y)
        elif self.kind in ("video", "audio"):
            self.volume_by(0.05 if d > 0 else -0.05)

    def on_press(self, e):
        self.root.focus_set()
        self._press = None
        self._drag = (e.x, e.y, self.cx, self.cy, False)
        if self.gallery:
            w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
            if e.x >= w - 18 and e.y >= GALLERY_TOP and self.gallery_bar(w, h, self.gallery_geometry(len(self.pic_paths()))[3]):
                self._press = ("gbar", None)
                self.gallery_bar_drag(e.y)
                return
            self._press = ("cell", gallery_cell_at(e.x, e.y, w, self.g_scroll, len(self.pic_paths())))
            return
        if self.kind in ("image", "gif"):
            if self.codes:
                x0, y0, x1, y1 = self.codes_box()
                if x0 <= e.x <= x1 and y0 <= e.y <= y1:
                    self._press = ("codes", None)
                    return
            name = self.nav_at(e.x, e.y)
            if name:
                self._press = ("btn", name)
            elif self.ocr_mode and self.img is not None:
                self._press = ("ocr", (e.x, e.y))
                self.ocr_box = (e.x, e.y, e.x, e.y)
                self.draw_ocr_box()
            return
        if self.kind not in ("video", "audio") or not self.info:
            return
        h = self.canvas.winfo_height()
        name = self.button_at(e.x, e.y) if self.controls_on else None
        if name == "seek":
            self._press = ("seek", name)
            self._drag = (e.x, e.y, self.cx, self.cy, True)
            self.seek_to_x(e.x)
        elif name == "vol":
            self._press = ("vol", name)
            self.volume_to_x(e.x)
        elif name:
            self._press = ("btn", name)
        elif self.controls_on and e.y >= h - BAR:
            self._press = ("bar", None)                     # empty bar: absorbs the click (no pause, no seek)
        else:
            self._hold_job = self.root.after(int(HOLD_AFTER * 1000), self.begin_hold)

    def on_drag(self, e):
        if not self._drag:
            return
        x0, y0, cx, cy, bar = self._drag
        if self._press and self._press[0] == "gbar":
            self.gallery_bar_drag(e.y)
        elif self._press and self._press[0] == "seek":
            self.seek_to_x(e.x)
        elif self._press and self._press[0] == "vol":
            self.volume_to_x(e.x)
        elif self._press and self._press[0] == "ocr":
            sx, sy = self._press[1]
            self.ocr_box = (sx, sy, e.x, e.y)
            self.draw_ocr_box()
        elif self._press:
            return
        elif self.kind in ("image", "gif") and self.img is not None and not self.gallery and (
                not self.fit or abs(e.x - x0) + abs(e.y - y0) > 3):
            self.fit = False
            self.cx = cx - (e.x - x0) / self.zoom
            self.cy = cy - (e.y - y0) / self.zoom
            self.schedule_render()
        elif self._hold_job is not None and abs(e.x - x0) + abs(e.y - y0) > 12:
            self.root.after_cancel(self._hold_job)
            self._hold_job = None

    def on_release(self, e):
        press, self._press = self._press, None
        drag, self._drag = self._drag, None
        if self._hold_job is not None:
            self.root.after_cancel(self._hold_job)
            self._hold_job = None
        was_holding = self.holding
        if self.holding:
            self.end_hold()
        if press:
            kind, name = press
            if kind == "gbar":
                self.schedule_gallery()
            elif kind == "btn" and self.button_hit(name, e.x, e.y):
                self.press_button(name)
            elif kind == "codes":
                codeview.show(self.root, self.codes)
            elif kind == "ocr":
                self.ocr_read(self.ocr_box)
            elif kind == "cell":
                if gallery_cell_at(e.x, e.y, self.canvas.winfo_width(), self.g_scroll, len(self.pic_paths())) == name:
                    self.gallery_open(name)
            return
        if drag and not was_holding and self.kind in ("video", "audio") and self.info and \
                abs(e.x - drag[0]) + abs(e.y - drag[1]) < 4:
            if self._click_job is not None:
                self.root.after_cancel(self._click_job)
            self._click_job = self.root.after(230, self.single_click)        # (a double-click is full screen, not 2 pauses)

    def single_click(self):
        self._click_job = None
        self.space()

    def on_double(self, e):
        if self._click_job is not None:
            self.root.after_cancel(self._click_job)
            self._click_job = None
        if self.gallery:
            return
        if self.kind in ("image", "gif") and self.nav_at(e.x, e.y):
            return
        if self.kind in ("video", "audio") and self.controls_on and (self.button_at(e.x, e.y) or e.y >= self.canvas.winfo_height() - BAR):
            return
        self.toggle_fullscreen()

    def on_resize(self, _e=None):
        if self.msg:
            self.say(self.msg)
        if self.gallery:
            self.schedule_gallery()
        elif self.kind in ("image", "gif"):
            self.gif_cache = {}
            self.schedule_render()
            self.draw_nav()
        elif self.kind == "video" and self.info and self.info["video"]:
            if self._resize_job is not None:
                self.root.after_cancel(self._resize_job)
            self._resize_job = self.root.after(250, self.video_resized)
        if self.controls_on:
            self.draw_controls()
        self.place_playlist()

    # ------------------------------------------------------------------ keys
    def escape(self):
        if self.view is not None and hasattr(self.view, "escape") and self.view.escape():
            return
        if self.ocr_mode:
            self.ocr_cancel()
        elif self.fullscreen:
            self.toggle_fullscreen()
        elif self.gallery:
            self.close_gallery()
        elif self.pl_frame is not None and self.pl_frame.winfo_ismapped():
            self.toggle_playlist()
        else:
            self.close()

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)

    def arrow(self, d):
        if self.gallery:
            self.gallery_move(d, 0)
        elif self.kind in ("video", "audio"):
            self.seek(self.position() + 5 * d)
        elif self.kind in VIEW_KINDS:
            return
        else:
            self.step(d)

    def space(self):
        if self.gallery:
            self.gallery_open(self.g_sel)
        elif self.kind in ("video", "audio"):
            self.toggle_pause()
        elif self.kind == "gif":
            self.gif_playing = not self.gif_playing
        elif self.kind == "image":
            self.step(1)

    def press_button(self, name):
        """A click on a play-bar button or a see-through picture button."""
        if name in ("L", "R"):
            self.step(-1 if name == "L" else 1)
        elif name == "G":
            self.toggle_gallery()
        elif name == "P":
            self.open_in_paint()
        elif name == "T":
            self.ocr_toggle()
        elif name == "play":
            self.toggle_pause()
        elif name == "rew":
            self.skip(-10)
        elif name == "skip":
            self.skip(10)
        elif name == "prev":
            self.av_step(-1)
        elif name == "next":
            self.av_step(1)
        elif name == "mute":
            self.toggle_mute()
        elif name == "full":
            self.toggle_fullscreen()
        elif name == "list":
            self.toggle_playlist()
        elif name == "speed":
            self.speed_menu()
        elif name == "jump":
            self.jump_to_time()
        elif name == "cc":
            self.subtitle_menu()
        elif name == "send":
            self.send_menu()
        elif name == "to_mp3":
            self.send_to("MP3 Player")
        elif name == "to_board":
            self.send_to("Soundboard")

    def send_menu(self):
        """The 'Send to' button of a video: a menu of the tools that can take this video."""
        if self.kind != "video" or not self.path:
            return
        x, y = self.btn_anchor("send")
        items = [(label, (lambda t=tid, l=label: self.send_to(t, l)), None) for label, tid in VIDEO_TARGETS]
        self.popup_menu(items, x, max(0, y - 20 - 24 * len(items)))

    def send_to(self, tool_id, label=""):
        """Audio view: open this song in the MP3 Player / the Soundboard (the sound here pauses so it isn't heard twice)."""
        if self.playing:
            self.toggle_pause()
        try:
            spawn_tool(tool_id, self.path)
            self.flash(f"Sent to {label or tool_id}")
        except Exception as e:                                        # noqa: BLE001
            self.flash(f"Couldn't open {tool_id}: {e}")

    # ------------------------------------------------------------------ video and sound
    def start_av(self, path):
        from toolbox_app import core
        self.ffmpeg = core.find_ffmpeg()
        self.canvas.configure(bg="#000000" if self.kind == "video" else BG)
        if not self.ffmpeg:
            self.say("Playing video and sound needs ffmpeg, which wasn't found.")
            return
        try:
            out = subprocess.run([self.ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, timeout=20,
                                 creationflags=NO_WINDOW)
            self.probe_text = (out.stderr or b"").decode("utf-8", errors="replace")
            self.info = parse_probe(self.probe_text)
        except Exception as e:                                    # noqa: BLE001
            self.say(f"Couldn't read this file: {e}")
            return
        if self.kind == "video" and not self.info["video"]:
            self.kind = "audio"
        if not self.info["video"] and not self.info["audio"]:
            self.info = None
            self.say("There's nothing in this file I can play.")
            return
        self.base = 0.0
        self.playing = True
        self.start_streams(0.0)
        self.controls_on = True
        self.last_move = time.time()
        if self.kind == "video":
            self.setup_subtitles(path)
        self.draw_controls()

    def start_streams(self, start, tolerant=False):
        self.close_streams()
        self.canvas.delete("stopmsg")
        self.base = start
        self.t0 = time.perf_counter()
        self.pending = None
        self._show_one = True
        self._audio_end = None
        if self.info["video"] and self.kind == "video":
            vw, vh = self.view_size()
            self.vsize = video_size(self.info, vw, vh)
            self.video = VideoStream(self.ffmpeg, self.path, self.vsize[0], self.vsize[1], self.info["fps"], start,
                                     tolerant=tolerant)
        if self.info["audio"]:
            self.audio = AudioStream(self.ffmpeg, self.path, start, 0.0 if self.muted else self.volume,
                                     backend=self.backend, speed=self.speed)
            self.audio.paused = not self.playing

    def close_streams(self):
        for s in (self.video, self.audio):
            if s is not None:
                s.close()
        self.video = self.audio = None
        self.pending = None

    def stop_media(self):
        for job in ("_seek_job", "_hold_job", "_click_job"):
            if getattr(self, job) is not None:
                try:
                    self.root.after_cancel(getattr(self, job))
                except Exception:                                 # noqa: BLE001
                    pass
                setattr(self, job, None)
        if self.holding:
            self.holding = False
            self.speed = self.hold_prev
        self.close_streams()
        self.playing = False
        self.info = None
        self.canvas.configure(bg=BG)
        self.controls_on = False
        self.btns = []
        if self.kind not in ("video", "audio"):
            self.hide_playlist()

    def position(self):
        """Where in the file we are (seconds of the file, whatever the speed)."""
        if self._seek_job is not None:
            return self.base                                      # a seek is on its way: the bar follows the pointer
        if self.audio is not None and self.audio.running and not self.audio.error:
            return self.audio.position()
        if self.playing:
            return self.base + (time.perf_counter() - self.t0) * self.speed
        return self.base

    def duration(self):
        return (self.info or {}).get("duration", 0.0)

    def toggle_pause(self):
        """Pause keeps the place (the clock stops where it is) and play carries on from there."""
        if not self.info:
            return
        if self.playing:
            self.base = self.position()
            self.playing = False
        else:
            if self.video is None and self.audio is None:               # it had ended: start over
                self.base = 0.0
                self.start_streams(0.0)
            self.t0 = time.perf_counter()
            self.playing = True
        if self.audio is not None:
            self.audio.paused = not self.playing
        self.draw_controls()

    def skip(self, seconds):
        if self.kind in ("video", "audio") and self.info:
            self.seek(self.position() + seconds)
            self.flash(("+" if seconds > 0 else "-") + f"{abs(seconds):g} s")

    def seek(self, t):
        if not self.info:
            return
        dur = self.duration()
        t = max(0.0, min(t, max(0.0, dur - 0.3) if dur else t))
        self.base = t
        self.t0 = time.perf_counter()
        if self._seek_job is not None:
            self.root.after_cancel(self._seek_job)
        self._seek_job = self.root.after(90, lambda: self._seek_now(t))       # a held key restarts ffmpeg only once
        self.draw_controls()

    def _seek_now(self, t):
        if self._seek_job is not None:
            try:
                self.root.after_cancel(self._seek_job)
            except Exception:                                     # noqa: BLE001
                pass
        self._seek_job = None
        if self.info:
            self.start_streams(t)

    def seek_geometry(self):
        w = self.canvas.winfo_width()
        return 66, max(67, w - 66)

    def jump_to_time(self):
        """Click on a time of the play bar: ask where to go and go there."""
        seconds = timejump.ask(self.root, self.position(), self.duration())
        if seconds is not None:
            self.seek(seconds)

    def seek_to_x(self, x):
        a, b = self.seek_geometry()
        frac = min(1.0, max(0.0, (x - a) / max(1, b - a)))
        self.seek(frac * self.duration())

    def volume_to_x(self, x):
        for x0, _y0, x1, _y1, name in self.btns:
            if name == "vol":
                self.volume = min(1.0, max(0.0, (x - x0 - 6) / max(1, x1 - x0 - 12)))
                self.muted = False
                if self.audio is not None:
                    self.audio.volume = self.volume
                self.draw_controls()
                return

    def video_resized(self):
        self._resize_job = None
        if self.info and self.kind == "video":
            self.start_streams(self.position())

    def volume_by(self, d):
        self.volume = min(1.5, max(0.0, self.volume + d))
        self.muted = False
        if self.audio is not None:
            self.audio.volume = self.volume
        self.flash(f"Volume {round(self.volume * 100)}%")

    def toggle_mute(self):
        if self.kind not in ("video", "audio"):
            return
        if self.audio is not None and self.audio.blocked:          # "Press M twice to try again": the second press tries the sound again
            if self.muted:
                self.muted = False
                sound_guard_reset()
                self.flash("Trying the sound again")
                if self.info:
                    self.start_streams(self.position())
                return
            self.muted = True
            self.flash("Muted - press M again to try the sound again")
            return
        self.muted = not self.muted
        if self.audio is not None:
            self.audio.volume = 0.0 if self.muted else self.volume
        self.flash("Muted" if self.muted else f"Volume {round(self.volume * 100)}%")

    # -- speed
    def set_speed(self, s, temp=False):
        s = max(SPEEDS[0], min(SPEEDS[-1], float(s)))
        if not self.info or self.kind not in ("video", "audio"):
            self.speed = s
            return
        if abs(s - self.speed) < 1e-6:
            return
        pos = self.position()
        self.speed = s
        self.base = pos
        self.t0 = time.perf_counter()
        if temp:
            self._seek_now(pos)                                   # at once (holding the button down)
        else:
            if self._seek_job is not None:
                self.root.after_cancel(self._seek_job)
            self._seek_job = self.root.after(90, lambda: self._seek_now(pos))
            self.flash(f"Speed {fmt_speed(s)}")
        self.draw_controls()

    def speed_by(self, d):
        if self.kind in ("video", "audio"):
            self.set_speed(speed_step(self.speed, d))

    def begin_hold(self):
        """The mouse button has been down for a moment: play at 2x until it is let go."""
        self._hold_job = None
        if self.info and self.kind in ("video", "audio") and self.playing and not self.holding:
            self.holding = True
            self.hold_prev = self.speed
            self.set_speed(HOLD_SPEED, temp=True)
            w = self.canvas.winfo_width()
            self.canvas.delete("badge")
            self.canvas.create_text(w // 2, 26, text=">>  2x speed", fill="#ffffff", font=("Segoe UI", 13, "bold"),
                                    tags="badge")

    def end_hold(self):
        self.holding = False
        self.canvas.delete("badge")
        self.set_speed(self.hold_prev, temp=True)

    def popup_menu(self, items, x, y):
        """items: (label, command, checked) or None for a separator. Opens a themed menu at (x, y) on screen."""
        m = tk.Menu(self.root, tearoff=0, bg=SURFACE, fg=FG, activebackground=SELECT, activeforeground=FG,
                    selectcolor=ACCENT, bd=0, relief="flat")
        self._menu_vars = []
        for it in items:
            if it is None:
                m.add_separator()
                continue
            label, cmd, checked = it
            if checked is None:
                m.add_command(label=label, command=cmd)
            else:
                var = tk.BooleanVar(value=bool(checked))
                self._menu_vars.append(var)
                m.add_checkbutton(label=label, command=cmd, variable=var)
        self.menu = m
        try:
            m.tk_popup(x, y)
        finally:
            m.grab_release()

    def btn_anchor(self, name):
        for x0, y0, x1, y1, n in self.btns:
            if n == name:
                return self.canvas.winfo_rootx() + x0, self.canvas.winfo_rooty() + y0
        return self.root.winfo_rootx() + 100, self.root.winfo_rooty() + 100

    def speed_menu(self):
        x, y = self.btn_anchor("speed")
        items = [(fmt_speed(s) + ("   (normal)" if s == 1.0 else ""), (lambda v=s: self.set_speed(v)),
                  abs(s - self.speed) < 1e-6) for s in reversed(SPEEDS)]
        self.popup_menu(items, x, max(0, y - 20 - 24 * len(items)))

    # -- subtitles
    def setup_subtitles(self, path):
        from toolbox_app import subtitles as S
        self.subs, self.sub_i, self.sub_delay, self._sub_key = [], -1, 0.0, None
        sidecars = S.find_sidecars(path)
        for p, label in sidecars:
            t = S.Track(label)
            t.source = ("file", p)
            self.subs.append(t)
        for n, lang, codec, _title in S.parse_subtitle_streams(self.probe_text):
            t = S.Track(f"Embedded {n + 1}" + (f" ({lang})" if lang else ""))
            t.source = ("embedded", n)
            self.subs.append(t)
        if sidecars:
            self.select_sub(0)

    def select_sub(self, i):
        self.sub_i = i if 0 <= i < len(self.subs) else -1
        self._sub_key = None
        if self.sub_i >= 0:
            t = self.subs[self.sub_i]
            if not t.loaded and not getattr(t, "loading", False):
                t.loading = True
                threading.Thread(target=self._load_track, args=(t, self.path, self._load_token), daemon=True).start()
        self.update_sub()

    def _load_track(self, track, path, token):
        from toolbox_app import subtitles as S
        cues = None
        try:
            kind, arg = track.source
            if kind == "file":
                cues = S.read_cues(arg)
            else:
                out = subprocess.run([self.ffmpeg, "-v", "error", "-i", str(path), "-map", f"0:s:{arg}", "-f", "srt", "-"],
                                     capture_output=True, timeout=120, creationflags=NO_WINDOW)
                cues = S.parse_srt_vtt(out.stdout.decode("utf-8", errors="replace"))
        except Exception:                                         # noqa: BLE001
            cues = None
        self.sub_results.put((token, track, cues))

    def cycle_subtitles(self):
        if self.kind != "video":
            return
        if not self.subs:
            self.flash("No subtitles in this video (add some from the CC button)")
            return
        i = self.sub_i + 1
        self.select_sub(i if i < len(self.subs) else -1)
        self.flash("Subtitles: " + (self.subs[self.sub_i].label if self.sub_i >= 0 else "off"))

    def delay_by(self, d):
        if self.kind == "video":
            self.sub_delay = round(self.sub_delay + d, 2)
            self._sub_key = None
            self.flash(f"Subtitle delay {self.sub_delay:+.1f} s")

    def add_subtitle_file(self):
        from tkinter import filedialog
        start = os.path.dirname(self.path or "")
        p = filedialog.askopenfilename(parent=self.root, title="Choose a subtitle file", initialdir=start,
                                       filetypes=[("Subtitles", "*.srt *.vtt *.ass *.ssa"), ("All files", "*.*")])
        if p:
            self.load_subtitle_file(p)

    def load_subtitle_file(self, p):
        from toolbox_app import subtitles as S
        t = S.Track(os.path.basename(p))
        t.source = ("file", p)
        self.subs.append(t)
        self.select_sub(len(self.subs) - 1)
        self.flash("Subtitles: " + t.label)

    def subtitle_menu(self):
        x, y = self.btn_anchor("cc")
        items = [("Off", lambda: self.select_sub(-1), self.sub_i < 0)]
        for i, t in enumerate(self.subs):
            items.append((t.label, (lambda k=i: self.select_sub(k)), i == self.sub_i))
        items += [None, ("Add subtitle file...", self.add_subtitle_file, None), None,
                  (f"Delay: {self.sub_delay:+.1f} s   (earlier: G)", lambda: self.delay_by(-0.1), None),
                  ("Later (H)", lambda: self.delay_by(0.1), None),
                  ("Reset delay", lambda: (setattr(self, "sub_delay", 0.0), setattr(self, "_sub_key", None)), None), None,
                  ("Bigger text", lambda: self.sub_size(1.15), None), ("Smaller text", lambda: self.sub_size(1 / 1.15), None)]
        self.popup_menu(items, x, max(0, y - 20 - 24 * len(items)))

    def sub_size(self, f):
        self.sub_scale = max(0.5, min(3.0, self.sub_scale * f))
        self._sub_key = None

    def update_sub(self):
        text = ""
        if self.sub_i >= 0 and self.kind == "video" and self.info:
            text = self.subs[self.sub_i].at(self.position() - self.sub_delay)
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        key = (text, self.controls_on, w, h, self.sub_scale)
        if key == self._sub_key:
            return
        self._sub_key = key
        c = self.canvas
        c.delete("sub")
        if not text:
            return
        size = max(12, int(h / 22 * self.sub_scale))
        font = ("Segoe UI", -size, "bold")
        y = h - (BAR + 14 if self.controls_on else 30)
        wrap = max(120, int(w * 0.88))
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-2, -2), (2, 2), (-2, 2), (2, -2)):
            c.create_text(w // 2 + dx, y + dy, text=text, fill="#000000", font=font, anchor="s", width=wrap,
                          justify="center", tags="sub")
        c.create_text(w // 2, y, text=text, fill="#ffffff", font=font, anchor="s", width=wrap, justify="center", tags="sub")

    # -- playlist
    def av_step(self, d):
        if self.kind not in ("video", "audio"):
            return
        if len(self.playlist) > 1:
            j = next_in_playlist(self.pl_index, len(self.playlist), d, repeat=True)
            if j is not None:
                self.play_index(j)
        else:
            self.step(d)

    def play_index(self, i):
        if 0 <= i < len(self.playlist):
            self.pl_index = i
            self.load(self.playlist[i])

    def enqueue(self, paths):
        """Add video / sound files to the playlist (a file handed over by another viewer, or 'Add files')."""
        self.playlist, n = add_to_playlist(self.playlist, paths)
        if not n:
            return
        self.refresh_playlist()
        first_new = len(self.playlist) - n
        if self.kind not in ("video", "audio") or not self.info:
            self.play_index(first_new)
        else:
            self.flash(f"Added {n} to the playlist ({len(self.playlist)} in all)")
        self.set_title()

    def build_playlist(self):
        f = tk.Frame(self.root, bg=SURFACE, highlightthickness=1, highlightbackground=TRACK)
        tk.Label(f, text="Playlist", bg=SURFACE, fg=FG, font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x", padx=10,
                                                                                                         pady=(8, 4))
        mid = tk.Frame(f, bg=SURFACE)
        mid.pack(fill="both", expand=True, padx=6)
        sb = tk.Scrollbar(mid)
        lb = tk.Listbox(mid, bg=SURFACE, fg=FG, selectbackground=SELECT, selectforeground=FG, activestyle="none",
                        borderwidth=0, highlightthickness=0, font=("Segoe UI", 10), yscrollcommand=sb.set, exportselection=False)
        sb.config(command=lb.yview)
        sb.pack(side="right", fill="y")
        lb.pack(side="left", fill="both", expand=True)
        lb.bind("<Double-Button-1>", lambda e: self.play_index(self.pl_selected()))
        lb.bind("<Return>", lambda e: self.play_index(self.pl_selected()))
        lb.bind("<Delete>", lambda e: self.pl_remove())
        row = tk.Frame(f, bg=SURFACE)
        row.pack(fill="x", padx=6, pady=6)
        for text, cmd in (("Add files...", self.pl_add_dialog), ("Remove", self.pl_remove), ("Clear", self.pl_clear)):
            tk.Button(row, text=text, command=cmd, bg=BG, fg=FG, activebackground=SELECT, activeforeground=FG,
                      relief="flat", bd=0, padx=8, pady=3, cursor="hand2").pack(side="left", padx=2)
        tk.Checkbutton(f, text="Repeat the list", variable=self.repeat_var, bg=SURFACE, fg=FG, selectcolor=BG,
                       activebackground=SURFACE, activeforeground=FG, anchor="w").pack(fill="x", padx=8, pady=(0, 8))
        self.pl_frame, self.pl_list = f, lb

    def pl_selected(self):
        sel = self.pl_list.curselection() if self.pl_list is not None else ()
        return sel[0] if sel else -1

    def pl_add_dialog(self):
        from tkinter import filedialog
        exts = " ".join("*" + e for e in sorted(VIDEO_EXTS | AUDIO_EXTS))
        paths = filedialog.askopenfilenames(parent=self.root, title="Add to the playlist",
                                            initialdir=os.path.dirname(self.path or ""),
                                            filetypes=[("Video and sound", exts), ("All files", "*.*")])
        if paths:
            self.enqueue(list(paths))

    def pl_remove(self):
        i = self.pl_selected()
        if i < 0 or i >= len(self.playlist) or len(self.playlist) < 2:
            return
        del self.playlist[i]
        if i < self.pl_index:
            self.pl_index -= 1
        elif i == self.pl_index:
            self.pl_index = min(self.pl_index, len(self.playlist) - 1)
            self.play_index(self.pl_index)
        self.refresh_playlist()

    def pl_clear(self):
        self.playlist = [self.path] if self.path in self.playlist else self.playlist[:1]
        self.pl_index = 0
        self.refresh_playlist()
        self.set_title()

    def refresh_playlist(self):
        if self.pl_list is None:
            return
        lb = self.pl_list
        lb.delete(0, "end")
        for i, p in enumerate(self.playlist):
            lb.insert("end", ("> " if i == self.pl_index else "   ") + f"{i + 1}. " + os.path.basename(p))
        if self.playlist:
            lb.selection_clear(0, "end")
            lb.selection_set(self.pl_index)
            lb.see(self.pl_index)

    def toggle_playlist(self):
        if self.kind not in ("video", "audio"):
            return
        if self.pl_frame is None:
            self.build_playlist()
            self.refresh_playlist()
        if self.pl_frame.winfo_ismapped():
            self.pl_frame.place_forget()
        else:
            self.place_playlist(force=True)

    def place_playlist(self, force=False):
        if self.pl_frame is None or not (force or self.pl_frame.winfo_ismapped()):
            return
        w, h = self.root.winfo_width(), self.root.winfo_height()
        pw = max(220, min(340, w // 3))
        self.pl_frame.place(x=w - pw, y=0, width=pw, height=max(60, h - BAR))
        self.pl_frame.lift()

    def hide_playlist(self):
        if self.pl_frame is not None:
            self.pl_frame.place_forget()

    # -- the bar
    def button_at(self, x, y):
        for x0, y0, x1, y1, name in reversed(self.btns):
            if x0 <= x <= x1 and y0 <= y <= y1:
                return name
        return None

    def button_hit(self, name, x, y):
        if name in ("L", "R", "G", "P"):
            return self.nav_at(x, y) == name
        return self.button_at(x, y) == name

    def flash(self, text):
        self.canvas.delete("flash")
        self.canvas.create_text(20, 18, text=text, anchor="nw", fill="#ffffff" if self.kind == "video" else FG,
                                font=("Segoe UI", 12, "bold"), tags="flash")
        self.root.after(900, lambda: self.canvas.delete("flash"))
        self.last_move = time.time()
        self.controls_on = True
        self.draw_controls()

    def draw_controls(self):
        c = self.canvas
        c.delete("ctl")
        self.btns = []
        if self.kind not in ("video", "audio") or not self.info:
            return
        w, h = c.winfo_width(), c.winfo_height()
        video = self.kind == "video"
        bar, ink, track = ("#141414", "#e6e6e6", "#555555") if video else (SURFACE, FG, TRACK)
        if self.kind == "audio":
            c.delete("note")
            c.create_text(w // 2, h // 2 - 50, text="♫", fill=ACCENT, font=("Segoe UI Symbol", 64), tags="note")
            c.create_text(w // 2, h // 2 + 30, text=Path(self.path).stem, fill=FG, font=("Segoe UI", 14), tags="note",
                          width=max(200, w - 80), justify="center")
            pills = [("to_mp3", "Send to MP3 Player"), ("to_board", "Send to Soundboard")]
            pw, ph, gap = 190, 34, 14
            side = w >= 2 * pw + gap + 40
            x = (w - (2 * pw + gap)) // 2 if side else (w - pw) // 2
            y = h // 2 + 84
            for name, label in pills:
                fill = SELECT if self.hover == name else blend(SURFACE, FG, .10)
                c.create_rectangle(x, y, x + pw, y + ph, fill=fill, outline=ACCENT if self.hover == name else TRACK, tags="ctl")
                c.create_text(x + pw // 2, y + ph // 2, text=label, fill=FG, font=("Segoe UI", 10, "bold"), tags="ctl")
                self.btns.append((x, y, x + pw, y + ph, name))
                if side:
                    x += pw + gap
                else:
                    y += ph + 10
        if not self.controls_on and self.playing and video:
            self.btns = []
            return
        y0 = h - BAR
        c.create_rectangle(0, y0, w, h, fill=bar, outline="", tags="ctl")
        pos, dur = self.position(), self.duration()
        # seek row
        ly = y0 + 17
        c.create_text(14, ly, text=fmt_time(pos), fill=ink, anchor="w", font=("Segoe UI", 10), tags="ctl")
        c.create_text(w - 14, ly, text=fmt_time(dur), fill=ink, anchor="e", font=("Segoe UI", 10), tags="ctl")
        a, b = self.seek_geometry()
        frac = min(1.0, max(0.0, (pos / dur) if dur else 0.0))
        c.create_line(a, ly, b, ly, fill=track, width=4, tags="ctl", capstyle="round")
        if frac > 0:
            c.create_line(a, ly, a + (b - a) * frac, ly, fill=ACCENT, width=4, tags="ctl", capstyle="round")
        r = 8 if self.hover == "seek" or (self._press and self._press[0] == "seek") else 6
        kx = a + (b - a) * frac
        c.create_oval(kx - r, ly - r, kx + r, ly + r, fill=ink, outline="", tags="ctl")
        self.btns.append((a - 8, y0, b + 8, y0 + 34, "seek"))
        self.btns.append((6, y0, a - 12, y0 + 34, "jump"))              # the times themselves: click to type a time
        self.btns.append((b + 12, y0, w - 6, y0 + 34, "jump"))
        # button row
        yc = y0 + 54

        def button(name, icon, x, width, size=9, color=None):
            cx = x + width / 2
            if self.hover == name:
                c.create_oval(cx - 19, yc - 19, cx + 19, yc + 19, fill=blend(bar, ink, .16), outline="", tags="ctl")
            draw_icon(c, icon, cx, yc, color or ink, "ctl", size)
            self.btns.append((x, yc - 20, x + width, yc + 20, name))
            return x + width

        x = 12
        x = button("prev", "prev", x, 38)
        x = button("rew", "rew", x, 40)
        x = button("play", "pause" if self.playing else "play", x, 48, size=11)
        x = button("skip", "skip", x, 40)
        x = button("next", "next", x, 38)
        x = button("mute", "mute" if self.muted or self.volume <= 0 else "vol", x + 10, 36)
        if w >= 640:
            sx0, sx1 = x + 4, x + 4 + 84
            c.create_line(sx0, yc, sx1, yc, fill=track, width=4, tags="ctl", capstyle="round")
            level = 0.0 if self.muted else min(1.0, self.volume)
            c.create_line(sx0, yc, sx0 + (sx1 - sx0) * level, yc, fill=ACCENT, width=4, tags="ctl", capstyle="round")
            kx = sx0 + (sx1 - sx0) * level
            c.create_oval(kx - 5, yc - 5, kx + 5, yc + 5, fill=ink, outline="", tags="ctl")
            self.btns.append((sx0 - 6, yc - 14, sx1 + 6, yc + 14, "vol"))
        # right side, from the edge inwards
        x = w - 12
        x -= 38
        button("full", "full", x, 38)
        x -= 38
        button("list", "list", x, 38, color=ACCENT if (self.pl_frame is not None and self.pl_frame.winfo_ismapped()) else None)
        if video:
            x -= 46
            button("cc", "cc", x, 46, color=ACCENT if self.sub_i >= 0 else None)
            x -= 46
            button("send", "send", x, 46, color=ACCENT if self.hover == "send" else None)
        x -= 62
        if self.hover == "speed":
            c.create_rectangle(x + 2, yc - 14, x + 60, yc + 14, fill=blend(bar, ink, .16), outline="", tags="ctl")
        c.create_text(x + 31, yc, text=fmt_speed(self.speed), fill=ACCENT if abs(self.speed - 1.0) > 1e-6 else ink,
                      font=("Segoe UI", 11, "bold"), tags="ctl")
        self.btns.append((x, yc - 20, x + 62, yc + 20, "speed"))
        if self.audio is not None and self.audio.error and not self.muted:
            c.create_text(w // 2, y0 - 12, text=self.audio.error, fill=MUTED, font=("Segoe UI", 10), tags="ctl")
        if self.hover == "seek" and getattr(self, "_mx", None) is not None and dur:
            fx = min(1.0, max(0.0, (self._mx - a) / max(1, b - a)))
            c.create_text(min(max(self._mx, 30), w - 30), y0 - 10, text=fmt_time(fx * dur), fill="#ffffff",
                          font=("Segoe UI", 10, "bold"), tags="ctl")

    # ------------------------------------------------------------------ the heartbeat
    def tick(self):
        try:
            self._tick()
            self._tick_errors = 0
        except tk.TclError:
            return
        except Exception as e:                                        # noqa: BLE001 - one bad frame must not end the viewer
            self._tick_errors = getattr(self, "_tick_errors", 0) + 1
            if self._tick_errors in (1, 10):
                log_exception("Error while playing", e)
            if self._tick_errors >= 50:                               # it keeps failing: stop playing, keep the window
                self._tick_errors = 0
                try:
                    self.close_streams()
                    self.playing = False
                    self.flash("Playback stopped after repeated errors (see viewer.log)")
                except Exception:                                     # noqa: BLE001
                    pass
        busy = self.kind in ("video",) and self.playing
        self.root.after(8 if busy else (15 if self.kind == "gif" else 30), self.tick)

    def _tick(self):
        while True:
            try:
                what, path, token, a, b = self.results.get_nowait()
            except queue.Empty:
                break
            if what == "ocr":
                self.ocr_done(path, a, token)
            elif what == "thumb":
                self.got_thumb(path, a)
            elif what == "error":
                if token == self._load_token:
                    self.say(f"Couldn't open this picture: {a}")
            elif token == -1:
                self.remember(path, a) if what == "image" else None
            else:
                self.got_image(path, token, a, b)
        while True:
            try:
                token, track, cues = self.sub_results.get_nowait()
            except queue.Empty:
                break
            track.loading = False
            if cues is None:
                track.failed = True
                track.set_cues([])
            else:
                track.set_cues(cues)
            self._sub_key = None
        if self.server is not None:
            while True:
                try:
                    extra = self.server.inbox.get_nowait()
                except queue.Empty:
                    break
                self.open_extra(extra)
        if self.kind == "gif" and self.frames_info is not None and self.gif_playing and not self.gallery:
            _im, n, delays = self.frames_info
            if time.time() >= self.gif_next:
                self.gif_i = (self.gif_i + 1) % n
                self.gif_next = time.time() + delays[self.gif_i] / 1000.0
                self.render()
        if self.kind in ("image", "gif") and self.nav_on and not self.gallery and time.time() - self.last_move > self.HIDE_AFTER + 1:
            self.nav_on = False
            self.canvas.delete("nav")
        if self.kind == "text" and self.view is not None and hasattr(self.view, "maybe_more"):
            self.view.maybe_more()
        if self.kind in ("video", "audio") and self.info:
            self.av_tick()

    def av_tick(self):
        now = self.position()
        if self.video is not None and (self.playing or self._show_one):
            shown = None
            while True:
                if self.pending is None:
                    try:
                        self.pending = self.video.frames.get_nowait()
                    except queue.Empty:
                        break
                    if self.pending is None:
                        if self.video_stopped_early():
                            return
                        self.video_ended()
                        return
                if due_frame(self.pending, now):
                    shown = self.pending
                    self.pending = None
                else:
                    break
            if shown is not None:
                self.paint_video(shown[1])
                self._show_one = False
        if self.audio is not None and self.audio.ended and self.playing and self.video is None:
            if self._audio_end is None:
                self._audio_end = time.time()
            if self.audio.position() >= self.duration() - 0.6 or time.time() - self._audio_end > 0.9:
                self.video_ended()
                return
        if self.kind == "video":
            self.update_sub()
        if self.controls_on:
            if self.playing and time.time() - self.last_move > self.HIDE_AFTER and self.kind == "video" \
                    and not self.holding and self.hover is None:
                self.controls_on = False
                self.canvas.delete("ctl")
                self.btns = []
                if self.fullscreen:
                    self.canvas.configure(cursor="none")
            elif int(now * 4) != getattr(self, "_last_ctl", -1):
                self._last_ctl = int(now * 4)
                self.draw_controls()

    def video_stopped_early(self):
        """The picture stream ended well before the end of the file: that is a decoding problem, not the end of the video.
        Try once more from here, more forgiving of damaged data; if it stops again say so (and why) instead of acting as if
        the video was over. -> True when handled."""
        dur = self.duration()
        now = self.position()
        if not self.info or dur <= 0 or now >= dur - 3.0:
            return False
        why = (self.video.err if self.video is not None else "").strip().splitlines()
        log(f"Video stopped at {now:.1f}s of {dur:.1f}s: {why[-1] if why else 'no message from ffmpeg'}")
        if not getattr(self, "_retried_at", None) or abs(self._retried_at - now) > 5.0:
            self._retried_at = now
            self.start_streams(now, tolerant=True)
            return True
        self.close_streams()
        self.playing = False
        self.base = now
        self.controls_on = True
        self.say_below(f"The video stopped at {fmt_time(now)}: {why[-1] if why else 'it could not be decoded further'}")
        self.draw_controls()
        return True

    def say_below(self, text):
        """A message over the picture that stays until playing starts again."""
        try:
            self.canvas.delete("stopmsg")
            vw, vh = self.view_size()
            self.canvas.create_text(vw // 2, max(30, vh // 2 - 40), text=text, fill="#ffffff", width=max(200, vw - 80),
                                    font=("Segoe UI", 13, "bold"), justify="center", tags="stopmsg")
        except Exception:                                         # noqa: BLE001
            pass

    def paint_video(self, data):
        from PIL import Image, ImageTk
        w, h = self.vsize
        img = Image.frombuffer("RGB", (w, h), data, "raw", "RGB", 0, 1)
        self.photo = ImageTk.PhotoImage(img)
        vw, vh = self.view_size()
        self.canvas.delete("pic")
        self.canvas.create_image(vw // 2, vh // 2, image=self.photo, anchor="center", tags="pic")
        self.canvas.tag_lower("pic")

    def video_ended(self):
        if len(self.playlist) > 1:
            j = next_in_playlist(self.pl_index, len(self.playlist), 1, self.repeat_var.get())
            if j is not None:
                self.play_index(j)
                return
        self.playing = False
        self.base = self.duration()
        self.close_streams()
        self.controls_on = True
        self.draw_controls()

    # ------------------------------------------------------------------ closing
    def close(self):
        if self.view is not None and hasattr(self.view, "can_close") and not self.view.can_close():
            return
        try:
            self.stop_media()
            if self.view is not None:
                self.view.destroy()
            if self.server is not None:
                self.server.close()
        finally:
            self.root.destroy()


# --------------------------------------------------------------------------------------------- start
def spawn_tool(tool_id, path):
    """Start Toolbox with one of its tools opened on this file (it joins the Toolbox that's already running)."""
    from toolbox_app import system
    program, args = system.app_launch_parts()
    cmd = [program] + ([args.strip('"')] if args else []) + ["--tool", tool_id, str(path)]
    flags = (0x00000008 | 0x00000200) if os.name == "nt" else 0
    return subprocess.Popen(cmd, close_fds=True, creationflags=flags, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def spawn_view(path):
    """Open a file in its own quick viewer window (what double-clicking inside an archive does)."""
    from toolbox_app import system
    program, args = system.app_launch_parts()
    cmd = [program] + ([args.strip('"')] if args else []) + ["--view", str(path)]
    flags = (0x00000008 | 0x00000200) if os.name == "nt" else 0
    return subprocess.Popen(cmd, close_fds=True, creationflags=flags, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def set_taskbar_identity(group):
    """Windows stacks the windows of one program into a single taskbar button. Every kind of file gets its own
    identity (and its own icon, see appicon.make_kind_icon), so a picture, a video, a text file ... stay apart."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Toolbox.Viewer." + str(group))
        return True
    except Exception:                                             # noqa: BLE001 - only the grouping is lost
        return False


def view_arg(argv):
    """The file after '--view' (a full path), or None."""
    args = list(argv[1:])
    if "--view" not in args:
        return None
    at = args.index("--view")
    if at + 1 >= len(args):
        return None
    return os.path.abspath(args[at + 1])


def window_size(path, screen_w, screen_h):
    """A comfortable starting window for the file (pictures start close to their own size)."""
    k = kind_of(path)
    w, h = int(screen_w * 0.62), int(screen_h * 0.7)
    if k in ("image", "gif"):
        try:
            from PIL import Image
            with Image.open(path) as im:
                iw, ih = im.size
            z = min(1.0, screen_w * 0.85 / iw, screen_h * 0.85 / ih)
            w, h = max(420, int(iw * z)), max(320, int(ih * z))
        except Exception:                                         # noqa: BLE001
            pass
    elif k in ("text", None):
        w, h = int(screen_w * 0.6), int(screen_h * 0.78)
    elif k == "archive":
        w, h = int(screen_w * 0.55), int(screen_h * 0.7)
    elif k in ("model", "database", "sql"):
        w, h = int(screen_w * 0.62), int(screen_h * 0.78)
    return min(max(w, 560), screen_w), min(max(h, 380), screen_h)


def run(path):
    install_crash_log()
    log(f"Viewer start: {path}")
    try:
        _run(path)
    except Exception as e:                                            # noqa: BLE001
        log_exception("The viewer stopped", e)
        raise
    sound_guard_clear()                                               # the window closed on its own: nothing crashed in the sound driver
    log("Viewer closed normally")


def _run(path):
    kind = detect_kind(path)
    if kind in HANDOFF:                                           # a PDF / Word file / book: its own tool, no viewer window
        try:
            spawn_tool(HANDOFF[kind], path)
            return
        except Exception:                                         # noqa: BLE001 - fall through to the "can't show" message
            pass
    server = None
    group = group_of(kind)
    if group in ("pic", "av", "text"):
        status, lock = claim_or_forward(path, group)
        if status == "forwarded":
            return                                                # another window took it
        if status == "primary":
            try:
                server = GroupServer(lock, group, lambda p: True)
            except OSError:
                server = None
    from toolbox_app import dpi
    dpi.enable(dpi.setting_on())
    use_palette()
    set_taskbar_identity(group)
    root = tk.Tk()
    root.report_callback_exception = lambda et, ev, tb: log_exception("Error in the window", ev)
    try:
        dpi.apply(root)
    except Exception:                                             # noqa: BLE001
        pass
    root.withdraw()
    try:
        from PIL import ImageTk
        from toolbox_app.appicon import make_kind_icon
        root._icons = [ImageTk.PhotoImage(make_kind_icon(group, n)) for n in (16, 32, 48, 64)]
        root.iconphoto(True, *root._icons)
    except Exception:                                             # noqa: BLE001
        pass
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    w, h = window_size(path, sw, sh)
    root.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 2 - 20)}")
    root.minsize(420, 300)
    app = Viewer(root, path, server=server)
    root.deiconify()
    root.update_idletasks()
    app.open(path)
    root.focus_force()
    root.mainloop()
