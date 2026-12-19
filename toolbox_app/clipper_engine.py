"""Clipper engine: a "replay buffer" like Medal. ffmpeg records the screen all the time into short pieces (a few seconds each) and
throws the old ones away; press a key and the last N seconds are glued together into a clip. A second key starts / stops a normal
recording that keeps every piece until you stop it.

Nothing in here needs a window, so it can be tested without a screen:
  Settings / clean            the saved settings made safe
  detect_encoders / pick      which video encoders this PC's ffmpeg can really use (NVIDIA, AMD, Intel, or the CPU)
  capture_command             the ffmpeg command that records the pieces
  PcmMixer                    the computer's sound + the microphone, mixed into one stream for ffmpeg
  Buffer                      the pieces on disk: which ones to keep, which ones make the last N seconds
  Recorder                    runs ffmpeg (the real screen on Windows, a test picture in tests), the sound, and saves clips
  Library                     the clips folder with names, favourites and thumbnails
  is_admin / relaunch_as_admin    for games that run as administrator (Hoyoverse games ...): Toolbox must run as administrator too
"""
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from toolbox_app import soundboard_keys as sk
from toolbox_app.core import DATA_DIR, find_ffmpeg, unique_path

NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0
SEGMENT = 1.0                                  # seconds in one piece (a clip can start / end at a piece edge, so it is exact to about a second)
RATE, CHANNELS = 48000, 2
BUFFER_CHOICES = (15, 30, 60, 120, 300)
FPS_CHOICES = (30, 60, 90, 120, 144, 165, 240)
HEIGHT_CHOICES = (0, 1440, 1080, 720, 480)     # 0 = the screen's own size
QUALITY_CHOICES = ("high", "balanced", "small")
ENCODER_CHOICES = ("auto", "nvidia", "amd", "intel", "cpu")
TARGET_CHOICES = ("screen", "all", "window")
LAYOUT_CHOICES = ("grid", "list")
SORT_CHOICES = ("newest", "oldest", "longest", "name", "favourites")
CORNER_CHOICES = ("bottom-right", "bottom-left", "top-right", "top-left")
MAX_RECORD_MINUTES = (10, 30, 60, 120)
ACCENTS = ("#7c3aed", "#2563eb", "#0d9488", "#16a34a", "#f59e0b", "#e11d48", "#64748b")
CLIP_EXT = ".mp4"
KEY_SAVE, KEY_RECORD, KEY_SHOW = "save", "record", "show"

DEFAULTS = {
    "buffer_seconds": 30, "fps": 60, "height": 1080, "quality": "balanced", "encoder": "auto",
    "target": "screen", "window_title": "", "cursor": True,
    "audio_system": True, "audio_mic": False, "mic_device": "", "fast_grabber": True, "system_gain": 1.0, "mic_gain": 1.0,
    "folder": "", "buffer_on_start": False, "max_record_minutes": 30,
    "hotkeys": {KEY_SAVE: {"id": "|key:f8", "label": "F8"},
                KEY_RECORD: {"id": "alt|key:f8", "label": "Alt+F8"},
                KEY_SHOW: {"id": "alt+shift|vk:67", "label": "Alt+Shift+C"}},
    "toast": True, "toast_corner": "bottom-right", "toast_seconds": 4, "toast_sound": True,
    "layout": "grid", "card_size": 220, "sort": "newest", "accent": "#7c3aed", "show_game": True,
}


class ClipperError(Exception):
    """Something the person can understand (shown as it is)."""


# ============================================================================================ settings
def default_folder():
    return str(Path.home() / "Videos" / "Toolbox clips")


def _pick(value, choices, default):
    return value if value in choices else default


def _num(value, lo, hi, default):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    return min(max(v, lo), hi)


def clean_key(raw, default):
    """A saved shortcut made safe. Function keys may stand alone (F8); every other key needs Ctrl / Alt / Shift / Win, or typing would break."""
    if isinstance(raw, dict) and isinstance(raw.get("id"), str) and "|" in raw["id"]:
        mods, _bar, key = raw["id"].partition("|")
        parts = [m for m in mods.split("+") if m]
        if all(m in sk.MODS for m in parts) and key:
            if parts or re.fullmatch(r"key:f\d{1,2}", key):
                return {"id": raw["id"], "label": str(raw.get("label") or raw["id"])[:40]}
    return dict(default)


def clean(raw):
    """Saved settings made safe: always a complete dict."""
    raw = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULTS)
    b = int(_num(raw.get("buffer_seconds"), 0, 100000, DEFAULTS["buffer_seconds"]))
    out["buffer_seconds"] = b if b in BUFFER_CHOICES else DEFAULTS["buffer_seconds"]
    f = int(_num(raw.get("fps"), 0, 100000, DEFAULTS["fps"]))
    out["fps"] = f if f in FPS_CHOICES else DEFAULTS["fps"]
    h = int(_num(raw.get("height"), 0, 100000, DEFAULTS["height"]))
    out["height"] = h if h in HEIGHT_CHOICES else DEFAULTS["height"]
    out["quality"] = _pick(raw.get("quality"), QUALITY_CHOICES, DEFAULTS["quality"])
    out["encoder"] = _pick(raw.get("encoder"), ENCODER_CHOICES, DEFAULTS["encoder"])
    out["target"] = _pick(raw.get("target"), TARGET_CHOICES, DEFAULTS["target"])
    out["window_title"] = str(raw.get("window_title") or "")[:200]
    for k in ("cursor", "audio_system", "audio_mic", "fast_grabber", "buffer_on_start", "toast", "toast_sound", "show_game"):
        out[k] = bool(raw[k]) if k in raw else DEFAULTS[k]
    out["system_gain"] = _num(raw.get("system_gain"), 0.0, 4.0, 1.0)
    out["mic_gain"] = _num(raw.get("mic_gain"), 0.0, 4.0, 1.0)
    out["mic_device"] = str(raw.get("mic_device") or "")[:200]        # "" = the computer's default microphone
    out["folder"] = str(raw.get("folder") or "")
    m = int(_num(raw.get("max_record_minutes"), 1, 10000, DEFAULTS["max_record_minutes"]))
    out["max_record_minutes"] = m if m in MAX_RECORD_MINUTES else DEFAULTS["max_record_minutes"]
    keys = raw.get("hotkeys") if isinstance(raw.get("hotkeys"), dict) else {}
    hk, taken = {}, set()
    for name, default in DEFAULTS["hotkeys"].items():
        k = clean_key(keys.get(name), default)
        taken.add(k["id"])
        hk[name] = k
    if len({k["id"] for k in hk.values()}) < len(hk):          # two jobs on one key would fire both: everything goes back to the defaults
        hk = {name: dict(default) for name, default in DEFAULTS["hotkeys"].items()}
    out["hotkeys"] = hk
    out["toast_corner"] = _pick(raw.get("toast_corner"), CORNER_CHOICES, DEFAULTS["toast_corner"])
    out["toast_seconds"] = int(_num(raw.get("toast_seconds"), 1, 15, DEFAULTS["toast_seconds"]))
    out["layout"] = _pick(raw.get("layout"), LAYOUT_CHOICES, DEFAULTS["layout"])
    out["card_size"] = int(_num(raw.get("card_size"), 140, 360, DEFAULTS["card_size"]))
    out["sort"] = _pick(raw.get("sort"), SORT_CHOICES, DEFAULTS["sort"])
    acc = raw.get("accent")
    out["accent"] = acc if isinstance(acc, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", acc) else DEFAULTS["accent"]
    return out


def clips_folder(settings):
    return Path(settings.get("folder") or default_folder())


# ============================================================================================ encoders
ENCODERS = {
    "nvidia": "h264_nvenc", "amd": "h264_amf", "intel": "h264_qsv", "cpu": "libx264",
}
AUTO_ORDER = ("nvidia", "amd", "intel", "cpu")


def encoder_args(kind, quality, fps):
    """The ffmpeg video options for one encoder at one quality. A key frame every second, so every piece starts clean."""
    q = {"high": 0, "balanced": 1, "small": 2}.get(quality, 1)
    gop = ["-g", str(int(fps)), "-keyint_min", str(int(fps))]
    if kind == "nvidia":
        return ["-c:v", "h264_nvenc", "-preset", "fast", "-rc", "vbr", "-cq", str((20, 24, 29)[q]), "-b:v", "0"] + gop
    if kind == "amd":
        qp = str((20, 24, 29)[q])
        return ["-c:v", "h264_amf", "-quality", "speed", "-rc", "cqp", "-qp_i", qp, "-qp_p", qp] + gop
    if kind == "intel":
        return ["-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", str((20, 24, 29)[q])] + gop
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str((19, 23, 28)[q]), "-tune", "zerolatency"] + gop


def listed_encoders(ffmpeg, run=None):
    """The H.264 encoders this ffmpeg was built with: a set of kinds ("cpu", "nvidia" ...)."""
    run = run or _run
    try:
        text = run([ffmpeg, "-hide_banner", "-encoders"]).stdout
    except Exception:                                          # noqa: BLE001
        return {"cpu"}
    kinds = {k for k, name in ENCODERS.items() if re.search(r"\b" + re.escape(name) + r"\b", text)}
    return kinds or {"cpu"}


def works(ffmpeg, kind, run=None):
    """True when this encoder really starts here (a graphics card must be there): a 3-picture test encode."""
    run = run or _run
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=30:d=0.5", "-frames:v", "5"]
    cmd += encoder_args(kind, "balanced", 30) + ["-f", "null", "-"]
    try:
        return run(cmd).returncode == 0
    except Exception:                                          # noqa: BLE001
        return False


def detect_encoders(ffmpeg=None, run=None):
    """["nvidia", "cpu"] ...: the encoders that work here, the best first (cpu is always the last one)."""
    ffmpeg = ffmpeg or find_ffmpeg()
    if not ffmpeg:
        return []
    have = listed_encoders(ffmpeg, run)
    good = [k for k in AUTO_ORDER if k in have and (k == "cpu" or works(ffmpeg, k, run))]
    if "cpu" not in good:
        good.append("cpu")
    return good


def pick_encoder(choice, available):
    """The encoder to use: the chosen one when it works, else the best that does."""
    if choice in available:
        return choice
    return available[0] if available else "cpu"


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW, timeout=60)


ENCODER_NAMES = {"nvidia": "NVIDIA graphics card", "amd": "AMD graphics card", "intel": "Intel graphics",
                 "cpu": "the processor (works everywhere)", "auto": "Automatic (best one that works)"}


# ============================================================================================ the screen
def screen_geometry():
    """(x, y, width, height) of the primary screen and of the whole desktop: ((0, 0, w, h), (x, y, w, h)). Windows only; elsewhere 1920x1080."""
    try:
        import ctypes
        u = ctypes.windll.user32
        try:
            u.SetProcessDPIAware()
        except Exception:                                      # noqa: BLE001
            pass
        prim = (0, 0, u.GetSystemMetrics(0), u.GetSystemMetrics(1))
        virt = (u.GetSystemMetrics(76), u.GetSystemMetrics(77), u.GetSystemMetrics(78), u.GetSystemMetrics(79))
        if prim[2] > 0 and virt[2] > 0:
            return prim, virt
    except Exception:                                          # noqa: BLE001
        pass
    return (0, 0, 1920, 1080), (0, 0, 1920, 1080)


def foreground_title():
    """The title of the window in front (what is being played, to name the clip). '' when it can't be read."""
    try:
        import ctypes
        u = ctypes.windll.user32
        hwnd = u.GetForegroundWindow()
        n = u.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value
    except Exception:                                          # noqa: BLE001
        return ""


def safe_name(text, fallback="Clip"):
    """A title made fit for a file name."""
    t = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(text or ""))
    t = re.sub(r"\s+", " ", t).strip(" .")
    return t[:60] or fallback


def game_name(title):
    """'Genshin Impact' from a window title like 'Genshin Impact - 5.2' (just the first part, short)."""
    t = str(title or "").strip()
    for sep in (" - ", " \u2013 ", " | ", " \u2014 "):
        if sep in t:
            t = t.split(sep)[0]
    return safe_name(t, "")


# ============================================================================================ the ffmpeg command
def segment_pattern(workdir):
    return os.path.join(workdir, "seg_%06d.ts")


_DDAGRAB = {}


def has_ddagrab(ffmpeg, run=None):
    """Whether this ffmpeg has the ddagrab screen grabber (ffmpeg 6 and newer, Windows). Remembered per ffmpeg."""
    if ffmpeg in _DDAGRAB:
        return _DDAGRAB[ffmpeg]
    ok = False
    if sys.platform.startswith("win") or run is not None:
        try:
            out = (run or _run)([ffmpeg, "-hide_banner", "-filters"])
            ok = "ddagrab" in (out if isinstance(out, str) else getattr(out, "stdout", "") or "")
        except Exception:                                      # noqa: BLE001
            ok = False
    _DDAGRAB[ffmpeg] = ok
    return ok


def use_ddagrab(ffmpeg, settings):
    """ddagrab is used for the main screen at more than 60 frames a second (when this ffmpeg has it); everything else uses gdigrab."""
    return int(settings["fps"]) > 60 and settings["target"] == "screen" and bool(settings.get("fast_grabber", True)) and has_ddagrab(ffmpeg)


def capture_command(ffmpeg, settings, encoder, workdir, geometry=None, audio=False, source=None):
    """The ffmpeg command that records the screen into one-second pieces in `workdir`.
    `geometry` = (primary, desktop) as screen_geometry() gives it; `audio` = the sound comes in as raw 48 kHz stereo on stdin;
    `source` = a list of input options that replaces the screen (the tests use a made-up picture)."""
    fps = int(settings["fps"])
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
    fast = False
    if source is not None:
        cmd += list(source)
    elif use_ddagrab(ffmpeg, settings):
        # the Windows desktop-duplication grabber: it can really keep up with 90 - 240 frames a second (gdigrab tops out around 60)
        fast = True
        cmd += ["-f", "lavfi", "-i", "ddagrab=output_idx=0:framerate=%d:draw_mouse=%d" % (fps, 1 if settings["cursor"] else 0)]
    else:
        prim, virt = geometry or screen_geometry()
        cmd += ["-thread_queue_size", "512", "-f", "gdigrab", "-framerate", str(fps), "-draw_mouse", "1" if settings["cursor"] else "0"]
        if settings["target"] == "window" and settings["window_title"]:
            cmd += ["-i", "title=" + settings["window_title"]]
        else:
            x, y, w, h = prim if settings["target"] == "screen" else virt
            cmd += ["-offset_x", str(x), "-offset_y", str(y), "-video_size", f"{w}x{h}", "-i", "desktop"]
    if audio:
        cmd += ["-thread_queue_size", "512", "-f", "s16le", "-ar", str(RATE), "-ac", str(CHANNELS), "-i", "pipe:0"]
    vf = ["hwdownload", "format=bgra"] if fast else []
    if int(settings["height"]) > 0:
        vf.append(f"scale=-2:'min({int(settings['height'])},ih)'")
    else:
        vf.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")
    vf.append("format=yuv420p")
    cmd += ["-map", "0:v:0"] + (["-map", "1:a:0"] if audio else [])
    cmd += ["-vf", ",".join(vf), "-r", str(fps)]
    cmd += encoder_args(encoder, settings["quality"], fps)
    cmd += ["-force_key_frames", f"expr:gte(t,n_forced*{SEGMENT:g})"]
    if audio:
        cmd += ["-c:a", "aac", "-b:a", "160k", "-ar", str(RATE), "-ac", str(CHANNELS)]
    cmd += ["-f", "segment", "-segment_time", f"{SEGMENT:g}", "-segment_format", "mpegts", "-reset_timestamps", "1",
            "-segment_list", os.path.join(workdir, "list.csv"), "-segment_list_type", "csv", segment_pattern(workdir)]
    return cmd


def clip_command(ffmpeg, listfile, out):
    """Glue pieces together without re-encoding (fast: a clip is ready in a moment)."""
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", listfile,
            "-c", "copy", "-bsf:a", "aac_adtstoasc", "-movflags", "+faststart", out]


# ============================================================================================ the sound
class PcmMixer(threading.Thread):
    """Sends 48 kHz stereo sound to ffmpeg without ever stopping: what the sources gave in the last moments, added together; silence when they
    are quiet (a speaker loopback gives nothing while nothing plays, and ffmpeg needs the sound to keep up with the picture).
    `sink.write(bytes)` receives it. Sources call feed(name, bytes) with 16 bit stereo at 48 kHz (convert before)."""

    TICK = 0.02

    def __init__(self, sink, clock=time.perf_counter):
        super().__init__(daemon=True)
        self.sink, self.clock = sink, clock
        self.stop_flag = threading.Event()
        self.lock = threading.Lock()
        self.pending = {}                                       # name -> bytearray
        self.gain = {}
        self.sent = 0                                           # samples (per channel) sent so far
        self.peak = {}
        self.error = ""
        self.t0 = None

    def set_gain(self, name, gain):
        self.gain[name] = float(gain)

    def feed(self, name, data):
        with self.lock:
            buf = self.pending.setdefault(name, bytearray())
            buf += data
            limit = RATE * 4 * 2                                # more than two seconds waiting: drop the oldest (a stuck sink)
            if len(buf) > limit:
                del buf[:len(buf) - limit]

    def _take(self, n_samples):
        """n_samples of sound, mixed: bytes."""
        mix = np.zeros((n_samples, CHANNELS), dtype=np.int32)
        with self.lock:
            for name, buf in self.pending.items():
                want = n_samples * 4
                raw = bytes(buf[:want])
                del buf[:len(raw)]
                if not raw:
                    self.peak[name] = self.peak.get(name, 0.0) * 0.8
                    continue
                x = np.frombuffer(raw[:len(raw) - len(raw) % 4], dtype=np.int16).reshape(-1, CHANNELS).astype(np.float32)
                g = self.gain.get(name, 1.0)
                if g != 1.0:
                    x = x * g
                self.peak[name] = max(float(np.abs(x).max()) / 32768.0 if len(x) else 0.0, self.peak.get(name, 0.0) * 0.8)
                mix[:len(x)] += np.rint(x).astype(np.int32)
        return np.clip(mix, -32768, 32767).astype(np.int16).tobytes()

    def step(self, now=None):
        """Send what is due by now. (The thread calls this every 20 ms; tests call it with a made-up time.)"""
        now = self.clock() if now is None else now
        if self.t0 is None:
            self.t0 = now
        due = int(round((now - self.t0) * RATE)) - self.sent
        if due <= 0:
            return 0
        data = self._take(due)
        self.sent += due
        try:
            self.sink.write(data)
            flush = getattr(self.sink, "flush", None)
            if flush:
                flush()
        except (OSError, ValueError):
            self.error = "ffmpeg stopped taking the sound."
            self.stop_flag.set()
        return due

    def run(self):
        while not self.stop_flag.is_set():
            self.step()
            self.stop_flag.wait(self.TICK)

    def stop(self):
        self.stop_flag.set()


class LiveAudio:
    """Listens to the computer's sound (a WASAPI loopback) and / or the microphone through audio_engine's backend and feeds a PcmMixer."""

    def __init__(self, backend, mixer, system=True, mic=False, mic_name=""):
        self.backend, self.mixer, self.want_system, self.want_mic = backend, mixer, system, mic
        self.mic_name = mic_name or ""
        self.handles = []
        self.error = ""

    def pick_mic(self):
        """The microphone that was chosen in the settings (by name); the computer's default one when none was chosen or it is not plugged in."""
        if self.mic_name:
            try:
                for d in self.backend.inputs():
                    if d.name == self.mic_name:
                        return d
            except Exception:                                   # noqa: BLE001
                pass
        return self.backend.default_input()

    def start(self):
        from toolbox_app import audio_engine as ae
        opened = []
        try:
            if self.want_system:
                out = self.backend.default_output()
                loop = self.backend.loopback_of(out) if out is not None else None
                if loop is None:
                    raise ClipperError("The computer's sound can't be recorded here (no speaker output with a loopback was found).")
                opened.append(("system", loop))
            if self.want_mic:
                mic = self.pick_mic()
                if mic is None:
                    raise ClipperError("No microphone was found.")
                opened.append(("mic", mic))
            for name, dev in opened:
                conv = ae.Converter(dev.channels, dev.rate, CHANNELS, RATE, 1.0)
                handle = self.backend.open_capture(dev, lambda data, n=name, c=conv: self.mixer.feed(n, c.convert(bytes(data))), ae.FRAMES_PER_CHUNK)
                self.handles.append(handle)
        except ClipperError:
            self.stop()
            raise
        except Exception as e:                                  # noqa: BLE001
            self.stop()
            raise ClipperError(f"The sound could not be recorded: {e}") from None

    def stop(self):
        for h in self.handles:
            try:
                h.close()
            except Exception:                                   # noqa: BLE001
                pass
        self.handles = []


# ============================================================================================ the pieces on disk
class Piece:
    def __init__(self, index, path, seconds, done):
        self.index, self.path, self.seconds, self.done = index, path, seconds, done


class Buffer:
    """The one-second pieces ffmpeg writes into `workdir`. The newest one is still being written (it can be used: it is streamable)."""

    def __init__(self, workdir):
        self.workdir = workdir

    def list_file(self):
        return os.path.join(self.workdir, "list.csv")

    def durations(self):
        """{file name: seconds} of the pieces ffmpeg has finished (from its list)."""
        out = {}
        try:
            with open(self.list_file(), newline="", encoding="utf-8", errors="replace") as f:
                for row in csv.reader(f):
                    if len(row) >= 3:
                        try:
                            out[os.path.basename(row[0])] = max(0.0, float(row[2]) - float(row[1]))
                        except ValueError:
                            pass
        except OSError:
            pass
        return out

    def pieces(self):
        done = self.durations()
        found = []
        try:
            names = sorted(n for n in os.listdir(self.workdir) if re.fullmatch(r"seg_\d{6}\.ts", n))
        except OSError:
            return []
        for i, n in enumerate(names):
            idx = int(n[4:10])
            p = os.path.join(self.workdir, n)
            if n in done:
                found.append(Piece(idx, p, done[n] or SEGMENT, True))
            else:
                try:
                    if os.path.getsize(p) == 0:
                        continue
                except OSError:
                    continue
                found.append(Piece(idx, p, SEGMENT, False))        # being written: about one second at most
        return found

    def newest_index(self):
        ps = self.pieces()
        return ps[-1].index if ps else -1

    def last_seconds(self, seconds):
        """The pieces that make up the last `seconds` (at least one more than needed is NOT added: the clip is that long, to a piece)."""
        ps = self.pieces()
        chosen, total = [], 0.0
        for p in reversed(ps):
            chosen.append(p)
            total += p.seconds
            if total >= seconds:
                break
        return list(reversed(chosen))

    def since(self, index):
        return [p for p in self.pieces() if p.index >= index]

    def trim(self, keep_seconds, hold_from=None):
        """Delete the pieces older than the buffer needs (keep_seconds + a little): never the ones of a recording that is running."""
        ps = self.pieces()
        total, keep_from = 0.0, 0
        for p in reversed(ps):
            total += p.seconds
            if total >= keep_seconds + 2 * SEGMENT:
                keep_from = p.index
                break
        if hold_from is not None:
            keep_from = min(keep_from, hold_from)
        gone = 0
        for p in ps:
            if p.index < keep_from and p.done:
                try:
                    os.remove(p.path)
                    gone += 1
                except OSError:
                    pass
        return gone

    def total_seconds(self):
        return sum(p.seconds for p in self.pieces())


def write_concat_list(pieces, path):
    with open(path, "w", encoding="utf-8") as f:
        for p in pieces:
            f.write("file '%s'\n" % p.path.replace("\\", "/").replace("'", "'\\''"))


def probe_seconds(path, ffmpeg=None):
    """Length of a video file in seconds (0.0 when it can't be read)."""
    ff = ffmpeg or find_ffmpeg()
    if not ff:
        return 0.0
    try:
        r = subprocess.run([ff, "-hide_banner", "-i", str(path)], capture_output=True, text=True, errors="replace",
                           creationflags=NO_WINDOW, timeout=30)
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
        if m:
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except (OSError, subprocess.SubprocessError):
        pass
    return 0.0


# ============================================================================================ the recorder
class Recorder:
    """Starts ffmpeg, keeps the pieces tidy, and turns the last seconds (or a whole recording) into a clip file.

    `source`   input options that replace the screen (tests); `audio_backend` an audio_engine backend (None = no sound);
    `title_fn` gives the title of the window in front; `clock` for tests."""

    def __init__(self, settings, ffmpeg=None, workdir=None, source=None, audio_backend=None, title_fn=None, encoders=None,
                 geometry=None, clock=time.time):
        self.settings = clean(settings)
        self.ffmpeg = ffmpeg or find_ffmpeg()
        self.workdir = workdir or tempfile.mkdtemp(prefix="tbx_clipper_")
        self.source, self.audio_backend = source, audio_backend
        self.title_fn = title_fn or foreground_title
        self.encoders = encoders
        self.geometry = geometry
        self.clock = clock
        self.proc = None
        self.mixer = None
        self.live = None
        self.buf = Buffer(self.workdir)
        self.started_at = None
        self.record_from = None                                 # piece index where a normal recording began
        self.record_started = None
        self.encoder = None
        self.error = ""
        self.warning = ""                                       # something that works but isn't what was asked (e.g. no sound)
        self._stop = threading.Event()
        self._janitor = None
        self._err_lines = []
        self.lock = threading.Lock()
        self.saved = 0

    # ------------------------------------------------------------------ state
    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    @property
    def recording(self):
        return self.record_from is not None

    def buffered_seconds(self):
        return min(self.buf.total_seconds(), float(self.settings["buffer_seconds"]) + 2 * SEGMENT) if not self.recording else self.buf.total_seconds()

    # ------------------------------------------------------------------ start / stop
    def start(self):
        if self.running:
            return True
        if not self.ffmpeg:
            raise ClipperError("The Clipper needs ffmpeg. Run build.bat again (it installs imageio-ffmpeg).")
        self.error = self.warning = ""
        self._err_lines = []
        for n in os.listdir(self.workdir) if os.path.isdir(self.workdir) else []:
            if n.startswith("seg_") or n == "list.csv":
                try:
                    os.remove(os.path.join(self.workdir, n))
                except OSError:
                    pass
        os.makedirs(self.workdir, exist_ok=True)
        available = self.encoders if self.encoders is not None else detect_encoders(self.ffmpeg)
        self.encoder = pick_encoder(self.settings["encoder"], available)
        want_audio = self.settings["audio_system"] or self.settings["audio_mic"]
        audio = False
        if want_audio and self.audio_backend is not None:
            audio = True
        elif want_audio and self.source is None:
            self.warning = "The sound can't be recorded in this build, so the clips have no sound."
        cmd = capture_command(self.ffmpeg, self.settings, self.encoder, self.workdir, self.geometry, audio, self.source)
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE if audio else subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.PIPE, creationflags=NO_WINDOW)
        threading.Thread(target=self._read_errors, daemon=True).start()
        if audio:
            self.mixer = PcmMixer(self.proc.stdin)
            self.mixer.set_gain("system", self.settings["system_gain"])
            self.mixer.set_gain("mic", self.settings["mic_gain"])
            self.live = LiveAudio(self.audio_backend, self.mixer, self.settings["audio_system"], self.settings["audio_mic"], self.settings.get("mic_device", ""))
            try:
                self.live.start()
            except ClipperError as e:                           # the picture is more important than the sound: go on without it, and say so
                self.warning = str(e) + " The clips have no sound."
                self.mixer.feed("system", b"")
            self.mixer.start()
        self._stop.clear()
        self.started_at = self.clock()
        self._janitor = threading.Thread(target=self._tidy, daemon=True)
        self._janitor.start()
        return True

    def _read_errors(self):
        try:
            for line in iter(self.proc.stderr.readline, b""):
                text = line.decode("utf-8", "replace").strip()
                if text:
                    self._err_lines = (self._err_lines + [text])[-8:]
        except (OSError, ValueError):
            pass

    def _tidy(self):
        while not self._stop.wait(1.0):
            try:
                self.buf.trim(self.settings["buffer_seconds"], self.record_from)
            except Exception:                                   # noqa: BLE001
                pass
            if self.recording and self.record_started is not None and self.clock() - self.record_started > self.settings["max_record_minutes"] * 60:
                self.warning = "The recording hit its length limit and was stopped."
                self.record_from = None
                self.record_started = None

    def problem(self):
        """'' while ffmpeg runs well; else what went wrong in plain words."""
        if self.proc is None:
            return ""
        if self.proc.poll() is not None and not self._stop.is_set():
            tail = " ".join(self._err_lines[-3:])
            if "title=" in tail or "Can't find window" in tail or "Failed to find window" in tail:
                return "That window could not be found. Open the game first, or record the whole screen."
            return "The recording stopped by itself." + (" ffmpeg said: " + tail[:200] if tail else "")
        return ""

    def stop(self):
        self._stop.set()
        if self.mixer is not None:
            self.mixer.stop()
        if self.live is not None:
            self.live.stop()
        p, self.proc = self.proc, None
        if p is not None and p.poll() is None:
            try:
                if p.stdin:
                    p.stdin.close()
            except OSError:
                pass
            try:
                p.stdin = None
                p.terminate()
                p.wait(timeout=5)
            except (OSError, subprocess.SubprocessError):
                try:
                    p.kill()
                except OSError:
                    pass
        self.mixer = self.live = None
        self.record_from = self.record_started = None

    def cleanup(self):
        self.stop()
        shutil.rmtree(self.workdir, ignore_errors=True)

    # ------------------------------------------------------------------ clips
    def _title(self):
        try:
            return self.title_fn() or ""
        except Exception:                                       # noqa: BLE001
            return ""

    def _name_for(self, title, kind):
        game = game_name(title) if self.settings["show_game"] else ""
        stamp = time.strftime("%Y-%m-%d %H-%M-%S", time.localtime(self.clock()))
        return safe_name((game + " " if game else "") + stamp + (" recording" if kind == "recording" else ""))

    def _make(self, pieces, kind, title, folder=None):
        if not pieces:
            raise ClipperError("There is nothing recorded yet. Wait a moment after starting the replay buffer.")
        folder = Path(folder) if folder else clips_folder(self.settings)
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise ClipperError(f"The clips folder can't be used: {e.strerror or e}") from None
        out = unique_path(folder, self._name_for(title, kind), CLIP_EXT)
        listfile = os.path.join(self.workdir, f"clip_{int(self.clock() * 1000)}.txt")
        write_concat_list(pieces, listfile)
        try:
            r = subprocess.run(clip_command(self.ffmpeg, listfile, str(out)), capture_output=True, text=True, errors="replace",
                               creationflags=NO_WINDOW, timeout=300)
        finally:
            try:
                os.remove(listfile)
            except OSError:
                pass
        if r.returncode != 0 or not os.path.isfile(out) or os.path.getsize(out) == 0:
            try:
                os.remove(out)
            except OSError:
                pass
            raise ClipperError("The clip could not be made. " + (r.stderr.strip().splitlines() or [""])[-1][:200])
        self.saved += 1
        return str(out), title

    def save_clip(self, seconds=None, folder=None):
        """The last `seconds` (the buffer length when None) as a clip file. Returns (path, window title)."""
        if not self.running:
            raise ClipperError("The replay buffer isn't running. Switch it on first.")
        with self.lock:
            title = self._title()
            pieces = self.buf.last_seconds(seconds or self.settings["buffer_seconds"])
            return self._make(pieces, "clip", title, folder)

    # a normal recording: keep every piece from now until stop_recording()
    def start_recording(self):
        if not self.running:
            raise ClipperError("The replay buffer isn't running. Switch it on first.")
        if self.recording:
            return False
        self.record_title = self._title()
        self.record_from = self.buf.newest_index() + 1 if self.buf.newest_index() >= 0 else 0
        self.record_started = self.clock()
        return True

    def stop_recording(self, folder=None):
        """The whole recording as a file. Returns (path, window title) or None when none was running."""
        if not self.recording:
            return None
        with self.lock:
            first, self.record_from, self.record_started = self.record_from, None, None
            pieces = self.buf.since(first)
            title = getattr(self, "record_title", "") or self._title()
            return self._make(pieces, "recording", title, folder)

    def record_seconds(self):
        return 0.0 if not self.recording else sum(p.seconds for p in self.buf.since(self.record_from))

    def levels(self):
        return dict(self.mixer.peak) if self.mixer is not None else {}


# ============================================================================================ the library
THUMB_W = 320


class Library:
    """The clips in the folder. The extra information (favourites, the game's name) is kept next to them in `clips.json`, in Toolbox's data folder."""

    def __init__(self, folder, index_path=None):
        self.folder = Path(folder)
        self.index_path = Path(index_path) if index_path else Path(DATA_DIR) / "clipper_index.json"
        self.index = self._load()

    def _load(self):
        try:
            data = json.loads(self.index_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save(self):
        try:
            self.index_path.parent.mkdir(parents=True, exist_ok=True)
            self.index_path.write_text(json.dumps(self.index, indent=1), encoding="utf-8")
        except OSError:
            pass

    def _key(self, path):
        return os.path.normcase(os.path.abspath(str(path)))

    def note(self, path, game="", seconds=0.0, kind="clip"):
        self.index[self._key(path)] = {"game": game_name(game), "seconds": round(float(seconds), 2), "kind": kind, "favourite": False}
        self.save()

    def info(self, path):
        return self.index.get(self._key(path), {})

    def clips(self, sort="newest", search="", only_favourites=False):
        """[{path, name, game, seconds, size, mtime, favourite, kind}] for the files in the folder (also ones that were copied in by hand)."""
        out = []
        try:
            files = [p for p in self.folder.iterdir() if p.is_file() and p.suffix.lower() in (".mp4", ".mkv", ".mov", ".webm")]
        except OSError:
            files = []
        q = search.strip().lower()
        for p in files:
            try:
                st = p.stat()
            except OSError:
                continue
            meta = self.info(p)
            row = {"path": str(p), "name": p.stem, "game": meta.get("game", ""), "seconds": meta.get("seconds", 0.0), "size": st.st_size,
                   "mtime": st.st_mtime, "favourite": bool(meta.get("favourite")), "kind": meta.get("kind", "clip")}
            if only_favourites and not row["favourite"]:
                continue
            if q and q not in row["name"].lower() and q not in row["game"].lower():
                continue
            out.append(row)
        keys = {"newest": (lambda r: -r["mtime"]), "oldest": (lambda r: r["mtime"]), "longest": (lambda r: -r["seconds"]),
                "name": (lambda r: r["name"].lower()), "favourites": (lambda r: (not r["favourite"], -r["mtime"]))}
        out.sort(key=keys.get(sort, keys["newest"]))
        return out

    def set_favourite(self, path, on):
        meta = self.index.setdefault(self._key(path), {"game": "", "seconds": 0.0, "kind": "clip"})
        meta["favourite"] = bool(on)
        self.save()

    def rename(self, path, new_name):
        """The new path. Raises ClipperError when the name can't be used."""
        p = Path(path)
        name = safe_name(new_name, "")
        if not name:
            raise ClipperError("Type a name for the clip.")
        target = p.with_name(name + p.suffix)
        if target == p:
            return str(p)
        if target.exists():
            raise ClipperError("A clip with that name already exists.")
        try:
            p.rename(target)
        except OSError as e:
            raise ClipperError(f"The clip couldn't be renamed: {e.strerror or e}") from None
        meta = self.index.pop(self._key(p), None)
        if meta is not None:
            self.index[self._key(target)] = meta
        thumb = self.thumb_path(p)
        if thumb.exists():
            try:
                thumb.rename(self.thumb_path(target))
            except OSError:
                pass
        self.save()
        return str(target)

    def delete(self, path):
        """Remove the file (and its thumbnail). The person asked for this in the Clipper; nothing else ever deletes a clip."""
        p = Path(path)
        try:
            p.unlink()
        except FileNotFoundError:
            pass
        except OSError as e:
            raise ClipperError(f"The clip couldn't be deleted: {e.strerror or e}") from None
        self.index.pop(self._key(p), None)
        try:
            self.thumb_path(p).unlink()
        except OSError:
            pass
        self.save()

    def thumb_path(self, path):
        return Path(DATA_DIR) / "clipper_thumbs" / (re.sub(r"[^A-Za-z0-9]+", "_", self._key(path))[-120:] + ".png")

    def thumbnail(self, path, ffmpeg=None):
        """A PIL picture from the middle of the clip (kept as a file, so it is made once). None when it can't be made."""
        from PIL import Image
        tp = self.thumb_path(path)
        try:
            if tp.exists() and tp.stat().st_mtime >= os.path.getmtime(path):
                return Image.open(tp).convert("RGB")
        except OSError:
            pass
        ff = ffmpeg or find_ffmpeg()
        if not ff:
            return None
        secs = self.info(path).get("seconds") or probe_seconds(path, ff)
        at = max(0.0, secs / 2.0)
        try:
            r = subprocess.run([ff, "-v", "error", "-nostdin", "-ss", f"{at:.2f}", "-i", str(path), "-frames:v", "1", "-vf", f"scale={THUMB_W}:-2",
                                "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, creationflags=NO_WINDOW, timeout=30)
            if not r.stdout:
                return None
            import io
            img = Image.open(io.BytesIO(r.stdout)).convert("RGB")
        except (OSError, subprocess.SubprocessError, ValueError):
            return None
        try:
            tp.parent.mkdir(parents=True, exist_ok=True)
            img.save(tp)
        except OSError:
            pass
        return img


# ============================================================================================ administrator
def is_admin():
    """True when Toolbox runs as administrator (Windows). Elsewhere False."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:                                          # noqa: BLE001
        return False


def relaunch_command():
    """(program, arguments text) that start Toolbox again: the .exe when built, else pythonw + main.py (the same as "Restart Toolbox")."""
    from toolbox_app import system
    return system.app_launch_parts()


def relaunch_as_admin(shell_execute=None):
    """Ask Windows to start Toolbox again with administrator rights (the person sees the normal UAC question). True when Windows accepted
    the request - the caller then closes this copy. `shell_execute` is for tests."""
    prog, args = relaunch_command()
    if shell_execute is None:
        if not sys.platform.startswith("win"):
            return False
        try:
            import ctypes
            shell_execute = ctypes.windll.shell32.ShellExecuteW
        except Exception:                                      # noqa: BLE001
            return False
    try:
        rc = shell_execute(None, "runas", prog, args, None, 1)
    except Exception:                                          # noqa: BLE001
        return False
    return int(rc) > 32                                        # ShellExecute: a value over 32 means it worked (the person said no to UAC: 5)


# ============================================================================================ the keys
def combo_from_tk(keysym, state):
    """The shortcut made by a Tk key event while the person presses a new one: {"id", "label"}, or None while only modifiers are held / the key can't be used.
    A function key may stand alone; a letter or digit needs Ctrl / Alt / Shift."""
    ks = str(keysym)
    if ks in ("Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Meta_L", "Meta_R", "Super_L", "Super_R", "ISO_Level3_Shift"):
        return None
    mods = []
    if state & 0x4:
        mods.append("ctrl")
    if state & 0x20000 or state & 0x8:
        mods.append("alt")
    if state & 0x1:
        mods.append("shift")
    ordered = [m for m in sk.MODS if m in mods]
    if re.fullmatch(r"[Ff](\d{1,2})", ks):
        key, label = "key:" + ks.lower(), ks.upper()
    elif ks.lower() == "space" and ordered:
        key, label = "key:space", "Space"
    elif len(ks) == 1 and ks.isalnum() and ordered:
        key, label = "vk:%d" % ord(ks.upper()), ks.upper()
    else:
        return None
    return {"id": sk.combo_id(ordered, key), "label": sk.combo_label(ordered, label)}


def _vk_of(key_id):
    """The Windows virtual-key code of a saved key id ("key:f8", "vk:67", "key:space"), or None."""
    kind, _, name = key_id.partition(":")
    if kind == "vk" and name.isdigit():
        return int(name)
    if kind == "key":
        if re.fullmatch(r"f\d{1,2}", name) and 1 <= int(name[1:]) <= 24:
            return 0x70 + int(name[1:]) - 1
        return {"space": 0x20, "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23,
                "page_up": 0x21, "page_down": 0x22, "pause": 0x13, "print_screen": 0x2C, "scroll_lock": 0x91}.get(name)
    return None


MOD_VKS = {"ctrl": (0x11,), "alt": (0x12,), "shift": (0x10,), "win": (0x5B, 0x5C)}


class KeyPoller:
    """The second pair of eyes: a thread that asks Windows 'is this key down?' (GetAsyncKeyState) about 120 times a second.
    Some games (full screen ones, ones with an anti-cheat) take the keyboard hook away from other programs; the answer to that question is still there,
    so the shortcuts keep working in them. Only Windows; `state(vk)` can be replaced by the tests."""

    def __init__(self, on_combo, tracker):
        self.on_combo, self.tracker = on_combo, tracker
        self.thread = None
        self.stop_flag = threading.Event()
        self.state = self._real_state
        self.down = set()

    @staticmethod
    def _real_state(vk):
        import ctypes
        return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)

    @staticmethod
    def available():
        return sys.platform == "win32"

    def binds(self):
        """[(name, key vk, required modifiers)] of the shortcuts that can be polled."""
        out = []
        for name, b in dict(self.tracker.binds).items():
            held, _, key = b["id"].partition("|")
            vk = _vk_of(key)
            if vk is not None:
                out.append((name, vk, frozenset(m for m in held.split("+") if m)))
        return out

    def poll_once(self):
        """One look at the keyboard: fires every shortcut that has just been pressed."""
        mods_now = frozenset(m for m, vks in MOD_VKS.items() if any(self.state(v) for v in vks))
        for name, vk, mods in self.binds():
            active = self.state(vk) and mods_now == mods
            if active and name not in self.down:
                self.down.add(name)
                if self.tracker.capture is None:                   # (while a new shortcut is being picked the normal keyboard hook gets it)
                    self.on_combo(name)
            elif not active and name in self.down and not self.state(vk):
                self.down.discard(name)

    def start(self):
        if self.thread is not None or not self.available():
            return False
        self.stop_flag.clear()

        def run():
            while not self.stop_flag.wait(1 / 120.0):
                try:
                    self.poll_once()
                except Exception:                                  # noqa: BLE001 - the poller must go on
                    pass
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        return True

    def stop(self):
        self.stop_flag.set()
        self.thread = None
        self.down.clear()


class ClipKeys:
    """Watches the keyboard (in every program) for the Clipper's shortcuts. `on_fire(name)` is called from another thread: it only puts a request on a queue.
    Two watchers: the keyboard hook (pynput) and a poller (KeyPoller) for games that take the hook away; a shortcut both see only counts once."""

    def __init__(self, on_fire):
        self.on_fire = on_fire
        self.tracker = sk.ComboTracker(self._pressed)
        self.keys = sk.GlobalKeys(self.tracker)
        self.poller = KeyPoller(self._pressed, self.tracker)
        self.running = False
        self.fired = []
        self._last = ("", 0.0)
        self._lock = threading.Lock()

    def apply(self, hotkeys):
        self.tracker.binds = {name: {"id": k["id"], "label": k["label"]} for name, k in hotkeys.items()}

    def _pressed(self, name):
        with self._lock:
            now = time.monotonic()
            if name == self._last[0] and now - self._last[1] < 0.4:    # the hook and the poller both saw it
                return
            self._last = (name, now)
        self.fired.append(name)
        try:
            self.on_fire(name)
        except Exception:                                      # noqa: BLE001 - the keyboard thread must go on
            pass

    def start(self):
        if not self.running:
            hooked = self.keys.start()
            polled = self.poller.start()
            self.running = bool(hooked or polled)
        return self.running

    def stop(self):
        self.keys.stop()
        self.poller.stop()
        self.running = False

    @staticmethod
    def available():
        return sk.GlobalKeys.available() or KeyPoller.available()
