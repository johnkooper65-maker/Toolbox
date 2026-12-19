"""Video editor engine (the "Edit" tab of Video tools): a timeline of clips like Premiere Pro, made simple.

  Project            clips in a row (split, cut out, move, speed, volume, fades, colour, flip / turn), the way they join (cut, dip to black,
                     cross-fade), text on top, a music track, the picture size; undo / redo; saved as a .tbxvid file
  export_command     the ffmpeg command that renders the project (or a small, fast copy of it for the preview)
  run_ffmpeg         runs it with progress and cancel
  frame_at           one picture of the project at a moment (the preview window and scrubbing)

Nothing here needs a window, so it is tested without a screen (with real ffmpeg)."""
import copy
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

from toolbox_app import trim_engine as te
from toolbox_app.core import Cancelled, find_ffmpeg

NO_WINDOW = te.NO_WINDOW
EXT = ".tbxvid"
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".webp")
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".opus", ".wma")
CANVAS = {"1080p (1920 x 1080)": (1920, 1080), "720p (1280 x 720)": (1280, 720), "4K (3840 x 2160)": (3840, 2160),
          "Vertical (1080 x 1920)": (1080, 1920), "Square (1080 x 1080)": (1080, 1080), "480p (854 x 480)": (854, 480)}
FPS_CHOICES = (24, 25, 30, 50, 60)
TRANSITIONS = ("cut", "fade", "crossfade")
TRANSITION_NAMES = {"cut": "Cut", "fade": "Dip to black", "crossfade": "Cross-fade"}
QUALITY = {"High": 18, "Medium": 23, "Small file": 28}
OUT_FORMATS = ("mp4", "mkv", "webm")
MIN_CLIP = 0.1
MAX_SPEED, MIN_SPEED = 8.0, 0.1
IMAGE_SECONDS = 5.0
PREVIEW_WIDTH = 640
UNDO_LIMIT = 100


class EditError(Exception):
    """Something the person can understand (shown as it is)."""


def _num(v, lo, hi, default):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    if math.isnan(x):
        return default
    return min(max(x, lo), hi)


def format_time(sec):
    sec = max(0.0, float(sec))
    m, s = divmod(sec, 60)
    h, m = divmod(int(m), 60)
    return (f"{h}:{m:02d}:{s:05.2f}" if h else f"{m}:{s:05.2f}")


# ============================================================================================ the pieces of a project
class Clip:
    FIELDS = ("path", "start", "end", "speed", "volume", "muted", "fade_in", "fade_out", "brightness", "contrast", "saturation", "flip", "turn",
              "trans_kind", "trans_seconds", "label", "src_duration", "width", "height", "has_audio", "image")

    def __init__(self, path, start=0.0, end=0.0, src_duration=0.0, width=0, height=0, has_audio=True, image=False):
        self.path = str(path)
        self.start, self.end = float(start), float(end)
        self.speed = 1.0
        self.volume = 1.0
        self.muted = False
        self.fade_in = self.fade_out = 0.0
        self.brightness, self.contrast, self.saturation = 0.0, 1.0, 1.0
        self.flip = False
        self.turn = 0                                      # 0 / 90 / 180 / 270 degrees clockwise
        self.trans_kind, self.trans_seconds = "cut", 0.5   # how this clip comes in after the one before it
        self.label = Path(path).stem
        self.src_duration = float(src_duration)
        self.width, self.height = int(width), int(height)
        self.has_audio = bool(has_audio) and not image
        self.image = bool(image)

    @property
    def duration(self):
        return max(0.0, (self.end - self.start) / self.speed)

    def to_dict(self):
        return {k: getattr(self, k) for k in self.FIELDS}

    @classmethod
    def from_dict(cls, d):
        c = cls(d.get("path", ""), 0, 0)
        for k in cls.FIELDS:
            if k in d:
                setattr(c, k, d[k])
        c.clean()
        return c

    def clean(self):
        self.path = str(self.path)
        sd = max(0.0, _num(self.src_duration, 0, 1e7, 0.0))
        self.src_duration = sd
        self.start = _num(self.start, 0, sd if sd else 1e7, 0.0)
        self.end = _num(self.end, 0, 1e7, sd or self.start + MIN_CLIP)
        if sd:
            self.end = min(self.end, sd)
        if self.end < self.start + MIN_CLIP:
            self.end = self.start + MIN_CLIP
        self.speed = _num(self.speed, MIN_SPEED, MAX_SPEED, 1.0)
        self.volume = _num(self.volume, 0.0, 4.0, 1.0)
        self.muted = bool(self.muted)
        self.fade_in = _num(self.fade_in, 0.0, 30.0, 0.0)
        self.fade_out = _num(self.fade_out, 0.0, 30.0, 0.0)
        self.brightness = _num(self.brightness, -1.0, 1.0, 0.0)
        self.contrast = _num(self.contrast, 0.0, 3.0, 1.0)
        self.saturation = _num(self.saturation, 0.0, 3.0, 1.0)
        self.flip = bool(self.flip)
        self.turn = int(self.turn) if int(_num(self.turn, 0, 360, 0)) in (0, 90, 180, 270) else 0
        self.trans_kind = self.trans_kind if self.trans_kind in TRANSITIONS else "cut"
        self.trans_seconds = _num(self.trans_seconds, 0.1, 5.0, 0.5)
        self.width, self.height = max(0, int(_num(self.width, 0, 20000, 0))), max(0, int(_num(self.height, 0, 20000, 0)))
        self.has_audio = bool(self.has_audio) and not self.image
        self.image = bool(self.image)
        self.label = str(self.label or "")[:80]

    def effect_text(self):
        bits = []
        if abs(self.speed - 1.0) > 1e-6:
            bits.append(f"{self.speed:g}x")
        if self.muted:
            bits.append("muted")
        elif abs(self.volume - 1.0) > 1e-6:
            bits.append(f"vol {int(self.volume * 100)}%")
        if self.brightness or self.contrast != 1.0 or self.saturation != 1.0:
            bits.append("colour")
        if self.flip:
            bits.append("flipped")
        if self.turn:
            bits.append(f"{self.turn}\u00b0")
        return " \u00b7 ".join(bits)


class Text:
    FIELDS = ("text", "start", "end", "x", "y", "size", "color", "box", "bold")

    def __init__(self, text="Your text", start=0.0, end=3.0):
        self.text, self.start, self.end = text, float(start), float(end)
        self.x, self.y = 0.5, 0.85                          # the middle of the text, as a part of the picture
        self.size = 6.0                                     # the height of a line: percent of the picture's height
        self.color = "#ffffff"
        self.box = True                                     # a dark box behind it, easier to read
        self.bold = True

    def to_dict(self):
        return {k: getattr(self, k) for k in self.FIELDS}

    @classmethod
    def from_dict(cls, d):
        t = cls()
        for k in cls.FIELDS:
            if k in d:
                setattr(t, k, d[k])
        t.clean()
        return t

    def clean(self):
        self.text = str(self.text)[:500]
        self.start = _num(self.start, 0, 1e6, 0.0)
        self.end = max(self.start + 0.1, _num(self.end, 0, 1e6, self.start + 3))
        self.x, self.y = _num(self.x, 0, 1, 0.5), _num(self.y, 0, 1, 0.85)
        self.size = _num(self.size, 1.0, 40.0, 6.0)
        self.color = self.color if isinstance(self.color, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", self.color) else "#ffffff"
        self.box, self.bold = bool(self.box), bool(self.bold)


class Music:
    FIELDS = ("path", "start", "src_start", "src_end", "volume", "fade_in", "fade_out", "label", "src_duration")

    def __init__(self, path="", src_duration=0.0):
        self.path = str(path)
        self.start = 0.0                                    # where it begins on the timeline
        self.src_start, self.src_end = 0.0, float(src_duration)
        self.volume = 0.6
        self.fade_in = self.fade_out = 0.0
        self.label = Path(path).stem
        self.src_duration = float(src_duration)

    @property
    def duration(self):
        return max(0.0, self.src_end - self.src_start)

    def to_dict(self):
        return {k: getattr(self, k) for k in self.FIELDS}

    @classmethod
    def from_dict(cls, d):
        m = cls(d.get("path", ""))
        for k in cls.FIELDS:
            if k in d:
                setattr(m, k, d[k])
        m.clean()
        return m

    def clean(self):
        self.src_duration = _num(self.src_duration, 0, 1e7, 0.0)
        self.src_start = _num(self.src_start, 0, 1e7, 0.0)
        self.src_end = max(self.src_start + MIN_CLIP, _num(self.src_end, 0, 1e7, self.src_duration or self.src_start + 1))
        if self.src_duration:
            self.src_end = min(self.src_end, self.src_duration)
        self.start = _num(self.start, 0, 1e6, 0.0)
        self.volume = _num(self.volume, 0, 4, 0.6)
        self.fade_in, self.fade_out = _num(self.fade_in, 0, 60, 0), _num(self.fade_out, 0, 60, 0)


# ============================================================================================ the project
class Project:
    def __init__(self):
        self.clips = []
        self.texts = []
        self.music = []
        self.canvas = (1920, 1080)
        self.fps = 30
        self.background = "#000000"
        self.undo_stack, self.redo_stack = [], []
        self.path = None
        self.dirty = False

    # ------------------------------------------------------------------ saving
    def to_dict(self):
        return {"version": 1, "canvas": list(self.canvas), "fps": self.fps, "background": self.background,
                "clips": [c.to_dict() for c in self.clips], "texts": [t.to_dict() for t in self.texts], "music": [m.to_dict() for m in self.music]}

    def load_dict(self, d):
        if not isinstance(d, dict):
            raise EditError("That is not a Toolbox video project.")
        cv = d.get("canvas")
        self.canvas = (int(_num(cv[0], 64, 8192, 1920)), int(_num(cv[1], 64, 8192, 1080))) if isinstance(cv, (list, tuple)) and len(cv) == 2 else (1920, 1080)
        self.fps = int(d["fps"]) if d.get("fps") in FPS_CHOICES else 30
        bg = d.get("background")
        self.background = bg if isinstance(bg, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", bg) else "#000000"
        self.clips = [Clip.from_dict(c) for c in d.get("clips", []) if isinstance(c, dict)]
        self.texts = [Text.from_dict(t) for t in d.get("texts", []) if isinstance(t, dict)]
        self.music = [Music.from_dict(m) for m in d.get("music", []) if isinstance(m, dict)]

    def save(self, path):
        p = Path(path)
        if p.suffix.lower() != EXT:
            p = p.with_suffix(EXT)
        p.write_text(json.dumps(self.to_dict(), indent=1), encoding="utf-8")
        self.path = str(p)
        self.dirty = False
        return str(p)

    @classmethod
    def load(cls, path):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise EditError("That project file could not be read.") from None
        pr = cls()
        pr.load_dict(data)
        pr.path = str(path)
        return pr

    def missing(self):
        """The files the project uses that are not there any more."""
        names = [c.path for c in self.clips] + [m.path for m in self.music]
        return sorted({n for n in names if not os.path.isfile(n)})

    # ------------------------------------------------------------------ undo
    def _snap(self):
        return json.dumps(self.to_dict())

    def push(self):
        self.undo_stack.append(self._snap())
        del self.undo_stack[:-UNDO_LIMIT]
        self.redo_stack = []
        self.dirty = True

    def undo(self):
        if not self.undo_stack:
            return False
        self.redo_stack.append(self._snap())
        self.load_dict(json.loads(self.undo_stack.pop()))
        self.dirty = True
        return True

    def redo(self):
        if not self.redo_stack:
            return False
        self.undo_stack.append(self._snap())
        self.load_dict(json.loads(self.redo_stack.pop()))
        self.dirty = True
        return True

    # ------------------------------------------------------------------ the timeline
    def layout(self):
        """[(clip, start, end)] on the timeline. A cross-fade pulls the clip back over the end of the one before it."""
        out, t, prev_end = [], 0.0, 0.0
        for i, c in enumerate(self.clips):
            d = c.duration
            start = t
            if i > 0 and c.trans_kind == "crossfade":
                ov = min(c.trans_seconds, d * 0.9, out[-1][2] - out[-1][1] if out else 0.0)
                start = max(0.0, prev_end - ov)
            end = start + d
            out.append((c, start, end))
            prev_end = end
            t = end
        return out

    @property
    def duration(self):
        lay = self.layout()
        return lay[-1][2] if lay else 0.0

    def index_at(self, t):
        """The index of the clip at timeline second t (the later one inside a cross-fade), or None."""
        found = None
        for i, (_c, a, b) in enumerate(self.layout()):
            if a <= t < b:
                found = i
        if found is None and self.clips and t >= self.duration - 1e-6:
            return len(self.clips) - 1
        return found

    # ------------------------------------------------------------------ editing (every change can be undone)
    def add_clip(self, info, index=None, start=None, end=None):
        """Put a file on the timeline. `info` = trim_engine.MediaInfo, or an image path (str)."""
        if isinstance(info, (str, Path)):
            p = Path(info)
            if p.suffix.lower() not in IMAGE_EXTS:
                raise EditError("That file can't be added.")
            try:
                w, h = image_size(p)
            except Exception:                                           # noqa: BLE001
                raise EditError("That picture could not be opened.") from None
            c = Clip(p, 0, IMAGE_SECONDS, IMAGE_SECONDS * 20, w, h, False, True)
        else:
            c = Clip(info.path, 0, info.duration, info.duration, info.width, info.height, info.has_audio, False)
            if start is not None:
                c.start = start
            if end is not None:
                c.end = end
        c.clean()
        self.push()
        at = len(self.clips) if index is None else max(0, min(index, len(self.clips)))
        self.clips.insert(at, c)
        if at == 0 and len(self.clips) > 1:
            self.clips[1].trans_kind = self.clips[1].trans_kind
        return at

    def split(self, t):
        """Cut the clip at timeline second t into two. True when it was cut."""
        i = self.index_at(t)
        if i is None:
            return False
        c, a, b = self.layout()[i]
        local = t - a
        if local < MIN_CLIP or b - t < MIN_CLIP:
            return False
        self.push()
        src = c.start + local * c.speed
        second = copy.deepcopy(c)
        second.start = src
        second.trans_kind, second.fade_in = "cut", 0.0
        c.end = src
        c.fade_out = 0.0
        self.clips.insert(i + 1, second)
        return True

    def delete(self, index, ripple=True):
        if not 0 <= index < len(self.clips):
            return False
        self.push()
        gone = self.clips.pop(index)
        if index == 0 and self.clips:
            self.clips[0].trans_kind = "cut"
        return gone is not None

    def move(self, index, to, record=True):
        """Put clip `index` at place `to`. record=False: no undo step of its own (a drag makes one step, then moves many times)."""
        if not (0 <= index < len(self.clips)) or not (0 <= to < len(self.clips)) or index == to:
            return False
        if record:
            self.push()
        else:
            self.dirty = True
        c = self.clips.pop(index)
        self.clips.insert(to, c)
        self.clips[0].trans_kind = "cut"
        return True

    def duplicate(self, index):
        if not 0 <= index < len(self.clips):
            return False
        self.push()
        c = copy.deepcopy(self.clips[index])
        c.trans_kind = "cut"
        self.clips.insert(index + 1, c)
        return True

    def set_prop(self, index, key, value):
        """Change one setting of a clip (it is cleaned: nothing out of range gets in)."""
        if not 0 <= index < len(self.clips) or key not in Clip.FIELDS or key in ("path", "src_duration", "image", "has_audio"):
            return False
        c = self.clips[index]
        if getattr(c, key) == value:
            return False
        self.push()
        setattr(c, key, value)
        c.clean()
        if index == 0:
            c.trans_kind = "cut"
        return True

    def set_range(self, index, start, end):
        if not 0 <= index < len(self.clips):
            return False
        c = self.clips[index]
        before = (c.start, c.end)
        self.push()
        c.start, c.end = start, end
        c.clean()
        if before == (c.start, c.end):
            self.undo_stack.pop()
            return False
        return True

    def trim_to(self, index, t, edge):
        """Drag the left or right edge of a clip to timeline second t (edge "in" or "out")."""
        if not 0 <= index < len(self.clips):
            return False
        c, a, b = self.layout()[index]
        if edge == "in":
            delta = max(0.0, (t - a)) * c.speed
            return self.set_range(index, c.start + delta, c.end)
        new_end = c.start + max(MIN_CLIP, (t - a)) * c.speed
        return self.set_range(index, c.start, new_end)

    def add_text(self, text="Your text", start=0.0, end=None):
        self.push()
        t = Text(text, start, end if end is not None else start + 3.0)
        t.clean()
        self.texts.append(t)
        return len(self.texts) - 1

    def set_text(self, index, **kw):
        if not 0 <= index < len(self.texts):
            return False
        self.push()
        t = self.texts[index]
        for k, v in kw.items():
            if k in Text.FIELDS:
                setattr(t, k, v)
        t.clean()
        return True

    def delete_text(self, index):
        if not 0 <= index < len(self.texts):
            return False
        self.push()
        self.texts.pop(index)
        return True

    def add_music(self, path, duration, start=0.0):
        self.push()
        m = Music(path, duration)
        m.start = start
        m.clean()
        self.music.append(m)
        return len(self.music) - 1

    def set_music(self, index, **kw):
        if not 0 <= index < len(self.music):
            return False
        self.push()
        m = self.music[index]
        for k, v in kw.items():
            if k in Music.FIELDS and k not in ("path", "src_duration"):
                setattr(m, k, v)
        m.clean()
        return True

    def delete_music(self, index):
        if not 0 <= index < len(self.music):
            return False
        self.push()
        self.music.pop(index)
        return True

    def set_canvas(self, size, fps=None):
        self.push()
        self.canvas = (int(size[0]), int(size[1]))
        if fps in FPS_CHOICES:
            self.fps = fps

    def snap_points(self):
        """Timeline seconds the playhead likes to jump to: the clip edges."""
        pts = {0.0}
        for _c, a, b in self.layout():
            pts.add(round(a, 3))
            pts.add(round(b, 3))
        return sorted(pts)


# ============================================================================================ the ffmpeg command
def even(n):
    n = int(round(n))
    return max(2, n - n % 2)


def atempo_chain(speed):
    """ffmpeg's atempo only takes 0.5 .. 2: other speeds are several steps in a row."""
    parts, s = [], float(speed)
    while s > 2.0 + 1e-9:
        parts.append("atempo=2.0")
        s /= 2.0
    while s < 0.5 - 1e-9:
        parts.append("atempo=0.5")
        s /= 0.5
    parts.append(f"atempo={s:.6f}")
    return ",".join(parts)


def find_font(bold=True):
    """A TrueType font file for the text on top of the video."""
    names = (["arialbd.ttf", "segoeuib.ttf", "calibrib.ttf"] if bold else ["arial.ttf", "segoeui.ttf", "calibri.ttf"])
    dirs = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"), "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation",
            "/Library/Fonts", "/System/Library/Fonts/Supplemental"]
    names += ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", "LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf", "Arial Bold.ttf" if bold else "Arial.ttf"]
    for d in dirs:
        for n in names:
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
    return None


def text_picture(t, canvas_h, scale=1.0):
    """The text as a transparent picture (RGBA), the right size for a picture of height `canvas_h`."""
    px = max(8, int(canvas_h * t.size / 100.0 * scale))
    fp = find_font(t.bold)
    try:
        font = ImageFont.truetype(fp, px) if fp else ImageFont.load_default()
    except OSError:
        font = ImageFont.load_default()
    lines = (t.text or " ").split("\n")
    probe = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    boxes = [probe.textbbox((0, 0), ln or " ", font=font) for ln in lines]
    w = max(b[2] - b[0] for b in boxes)
    lh = max(b[3] - b[1] for b in boxes) + int(px * 0.25)
    pad = int(px * 0.4) if t.box else int(px * 0.1)
    img = Image.new("RGBA", (w + 2 * pad, lh * len(lines) + 2 * pad - int(px * 0.15)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if t.box:
        d.rounded_rectangle([0, 0, img.width - 1, img.height - 1], radius=int(px * 0.3), fill=(0, 0, 0, 170))
    r, g, b = int(t.color[1:3], 16), int(t.color[3:5], 16), int(t.color[5:7], 16)
    for i, ln in enumerate(lines):
        bb = probe.textbbox((0, 0), ln or " ", font=font)
        x = (img.width - (bb[2] - bb[0])) // 2 - bb[0]
        d.text((x, pad + i * lh - bb[1]), ln, font=font, fill=(r, g, b, 255), stroke_width=max(0, px // 18) if not t.box else 0, stroke_fill=(0, 0, 0, 255))
    return img


def _eq(c):
    if c.brightness == 0.0 and c.contrast == 1.0 and c.saturation == 1.0:
        return ""
    return f",eq=brightness={c.brightness:.3f}:contrast={c.contrast:.3f}:saturation={c.saturation:.3f}"


def export_command(project, out, ffmpeg=None, quality="Medium", fmt="mp4", preview=False, workdir=None):
    """The ffmpeg command that renders the project to `out`. preview=True makes a small, quick copy (for playing in the window).
    Returns (command list, total seconds)."""
    ff = ffmpeg or find_ffmpeg()
    if not ff:
        raise EditError("Editing needs ffmpeg. Run build.bat again (it installs imageio-ffmpeg).")
    if not project.clips:
        raise EditError("Add a video to the timeline first.")
    W, H = project.canvas
    fps = project.fps
    scale = 1.0
    if preview:
        scale = min(1.0, PREVIEW_WIDTH / float(W))
        fps = min(fps, 24)
    W, H = even(W * scale), even(H * scale)
    lay = project.layout()
    total = project.duration
    workdir = workdir or tempfile.mkdtemp(prefix="tbx_vedit_")
    cmd = [ff, "-hide_banner", "-loglevel", "error", "-y", "-nostdin"]
    inputs = {}                                                   # file -> input number (a file used twice is read once)
    n_in = 0
    chains, vlabels, alabels = [], [], []
    bg = project.background.replace("#", "0x")
    # fades that come from "dip to black" joins
    fade_in = [c.fade_in for c, _a, _b in lay]
    fade_out = [c.fade_out for c, _a, _b in lay]
    for i, (c, _a, _b) in enumerate(lay):
        if i > 0 and c.trans_kind == "fade":
            d = min(c.trans_seconds, c.duration / 2)
            fade_in[i] = max(fade_in[i], d)
            fade_out[i - 1] = max(fade_out[i - 1], min(d, lay[i - 1][0].duration / 2))
    for i, (c, _a, _b) in enumerate(lay):
        d = c.duration
        if c.image:
            cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{c.end - c.start:.3f}", "-i", upright_path(c.path, workdir)]
            n = n_in
            n_in += 1
        else:
            if c.path not in inputs:
                cmd += ["-i", c.path]
                inputs[c.path] = n_in
                n_in += 1
            n = inputs[c.path]
        v = f"[{n}:v]"
        if c.image:
            v += f"trim=duration={c.end - c.start:.3f},setpts=(PTS-STARTPTS)/{c.speed:.6f}"
        else:
            v += f"trim=start={c.start:.3f}:end={c.end:.3f},setpts=(PTS-STARTPTS)/{c.speed:.6f}"
        v += f",fps={fps}"
        if c.turn:
            v += ",transpose=1" if c.turn == 90 else ",transpose=2,transpose=2" if c.turn == 180 else ",transpose=2"
        if c.flip:
            v += ",hflip"
        v += f",scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color={bg},setsar=1,format=yuv420p{_eq(c)}"
        if fade_in[i] > 0:
            v += f",fade=t=in:st=0:d={min(fade_in[i], d):.3f}"
        if fade_out[i] > 0:
            f = min(fade_out[i], d)
            v += f",fade=t=out:st={max(0.0, d - f):.3f}:d={f:.3f}"
        v += f",settb=AVTB[v{i}]"
        chains.append(v)
        if c.has_audio and not c.muted:
            a = f"[{n}:a]atrim=start={c.start:.3f}:end={c.end:.3f},asetpts=PTS-STARTPTS"
            if abs(c.speed - 1.0) > 1e-6:
                a += "," + atempo_chain(c.speed)
            a += f",aresample=48000,aformat=channel_layouts=stereo,volume={c.volume:.3f}"
        else:
            a = f"anullsrc=r=48000:cl=stereo:d={d:.3f},asetpts=PTS-STARTPTS"
            a += f",aformat=channel_layouts=stereo"
        if fade_in[i] > 0:
            a += f",afade=t=in:st=0:d={min(fade_in[i], d):.3f}"
        if fade_out[i] > 0:
            f = min(fade_out[i], d)
            a += f",afade=t=out:st={max(0.0, d - f):.3f}:d={f:.3f}"
        a += f",atrim=duration={d:.3f}[a{i}]"
        chains.append(a)
        vlabels.append(f"[v{i}]")
        alabels.append(f"[a{i}]")
    # join the clips
    cur_v, cur_a, cur_len = vlabels[0], alabels[0], lay[0][0].duration
    for i in range(1, len(lay)):
        c = lay[i][0]
        d = c.duration
        nv, na = f"[jv{i}]", f"[ja{i}]"
        if c.trans_kind == "crossfade":
            ov = min(c.trans_seconds, d * 0.9, lay[i - 1][0].duration)
            chains.append(f"{cur_v}{vlabels[i]}xfade=transition=fade:duration={ov:.3f}:offset={max(0.0, cur_len - ov):.3f},settb=AVTB{nv}")
            chains.append(f"{cur_a}{alabels[i]}acrossfade=d={ov:.3f}{na}")
            cur_len = cur_len + d - ov
        else:
            chains.append(f"{cur_v}{cur_a}{vlabels[i]}{alabels[i]}concat=n=2:v=1:a=1[cv{i}]{na}")
            chains.append(f"[cv{i}]fps={fps},settb=AVTB{nv}")
            cur_len += d
        cur_v, cur_a = nv, na
    # text on top
    for k, t in enumerate(project.texts):
        pic = text_picture(t, H)
        png = os.path.join(workdir, f"text_{k}.png")
        pic.save(png)
        cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{max(total, 0.1):.3f}", "-i", png]
        n = n_in
        n_in += 1
        nv = f"[tv{k}]"
        x = f"{t.x:.4f}*W-w/2"
        y = f"{t.y:.4f}*H-h/2"
        chains.append(f"{cur_v}[{n}:v]overlay=x='max(0,min(W-w,{x}))':y='max(0,min(H-h,{y}))':enable='between(t,{t.start:.3f},{t.end:.3f})':format=auto,format=yuv420p{nv}")
        cur_v = nv
    # music under everything
    mus = []
    for k, m in enumerate(project.music):
        cmd += ["-i", m.path]
        n = n_in
        n_in += 1
        ch = f"[{n}:a]atrim=start={m.src_start:.3f}:end={m.src_end:.3f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,volume={m.volume:.3f}"
        if m.fade_in > 0:
            ch += f",afade=t=in:st=0:d={min(m.fade_in, m.duration):.3f}"
        if m.fade_out > 0:
            f = min(m.fade_out, m.duration)
            ch += f",afade=t=out:st={max(0.0, m.duration - f):.3f}:d={f:.3f}"
        ms = int(round(m.start * 1000))
        ch += f",adelay={ms}|{ms}[mu{k}]"
        chains.append(ch)
        mus.append(f"[mu{k}]")
    if mus:
        chains.append(f"{cur_a}{''.join(mus)}amix=inputs={1 + len(mus)}:duration=first:dropout_transition=0,volume={1 + len(mus)}[amix]")
        cur_a = "[amix]"
    cmd += ["-filter_complex", ";".join(chains), "-map", cur_v, "-map", cur_a, "-t", f"{total:.3f}"]
    if preview:
        cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k"]
    elif fmt == "webm":
        cmd += ["-c:v", "libvpx-vp9", "-crf", str(QUALITY.get(quality, 23) + 7), "-b:v", "0", "-row-mt", "1", "-c:a", "libopus", "-b:a", "160k"]
    else:
        cmd += ["-c:v", "libx264", "-preset", "medium" if not preview else "ultrafast", "-crf", str(QUALITY.get(quality, 23)), "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k"]
        if fmt == "mp4":
            cmd += ["-movflags", "+faststart"]
    cmd += ["-r", str(fps), "-progress", "pipe:1", "-nostats", str(out)]
    return cmd, total


def run_ffmpeg(cmd, total, progress=None, stop=None):
    """Run an export command. progress(0..1) is called while it works; stop.is_set() cancels (then Cancelled is raised and the half file is removed)."""
    out = cmd[-1]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace", creationflags=NO_WINDOW)
    err = []
    t = threading.Thread(target=lambda: err.extend(proc.stderr.read().splitlines()), daemon=True)
    t.start()
    cancelled = False
    try:
        for line in proc.stdout:
            if stop is not None and stop.is_set():
                cancelled = True
                proc.terminate()
                break
            m = re.match(r"out_time_(?:us|ms)=(\d+)", line.strip())
            if m and progress and total > 0:
                progress(min(0.999, int(m.group(1)) / 1e6 / total))
        proc.wait(timeout=60)
    except subprocess.TimeoutExpired:
        proc.kill()
    finally:
        t.join(timeout=2)
    if cancelled:
        try:
            os.remove(out)
        except OSError:
            pass
        raise Cancelled()
    if proc.returncode != 0 or not os.path.isfile(out) or os.path.getsize(out) == 0:
        try:
            os.remove(out)
        except OSError:
            pass
        raise EditError("The video could not be made. " + (err[-1][:240] if err else ""))
    if progress:
        progress(1.0)
    return out


def export(project, out, quality="Medium", fmt="mp4", progress=None, stop=None, ffmpeg=None, preview=False):
    """Render the project to the file `out`. Returns the path."""
    workdir = tempfile.mkdtemp(prefix="tbx_vedit_")
    try:
        cmd, total = export_command(project, out, ffmpeg, quality, fmt, preview, workdir)
        return run_ffmpeg(cmd, total, progress, stop)
    finally:
        import shutil
        shutil.rmtree(workdir, ignore_errors=True)


# ============================================================================================ one picture of the project
_PIC_CACHE = {}                                                          # (path, mtime, size, wanted width) -> a small upright copy


def _stamp(path):
    try:
        st = os.stat(path)
        return st.st_mtime_ns, st.st_size
    except OSError:
        return 0, 0


def image_size(path):
    """(width, height) of a picture the way it is SEEN: phone photos carry a 'turn me' note (EXIF) that sideways-stored pictures need."""
    with Image.open(path) as im:
        w, h = im.size
        try:
            turned = im.getexif().get(0x0112, 1) in (5, 6, 7, 8)
        except Exception:                                                # noqa: BLE001
            turned = False
    return (h, w) if turned else (w, h)


def _picture(path, width):
    """The picture, upright, as RGB. Big photos are made smaller first (and remembered) so scrubbing stays quick."""
    key = (str(path),) + _stamp(path) + (int(width),)
    hit = _PIC_CACHE.get(key)
    if hit is not None:
        return hit.copy()
    try:
        with Image.open(path) as im:
            pic = ImageOps.exif_transpose(im).convert("RGB")
    except Exception:                                                    # noqa: BLE001
        return None
    want = max(64, int(width) * 2)
    if max(pic.size) > want * 2:                                         # far more pixels than the preview can show
        pic.thumbnail((want * 2, want * 2))
    if len(_PIC_CACHE) >= 12:
        _PIC_CACHE.pop(next(iter(_PIC_CACHE)))
    _PIC_CACHE[key] = pic
    return pic.copy()


def upright_path(path, workdir=None):
    """A picture file ffmpeg will show the right way up: the file itself, or (when it carries a 'turn me' note) a turned copy."""
    try:
        with Image.open(path) as im:
            orient = im.getexif().get(0x0112, 1)
            if orient in (None, 0, 1):
                return str(path)
            fixed = ImageOps.exif_transpose(im).convert("RGB")
    except Exception:                                                    # noqa: BLE001
        return str(path)
    folder = workdir or tempfile.gettempdir()
    mt, size = _stamp(path)
    out = os.path.join(folder, "tbx_upright_%x_%x_%x.png" % (abs(hash(str(path))) & 0xFFFFFFFF, mt & 0xFFFFFFFF, size))
    if not os.path.isfile(out):
        fixed.save(out)
    return out


def _source_frame(c, local, width, ffmpeg=None):
    """The picture of one clip at `local` seconds into the clip (before speed)."""
    if c.image:
        return _picture(c.path, width)
    info = te.MediaInfo(c.path, "video", max(c.src_duration, c.end), c.width, c.height)
    pic = te.frame_at(info, c.start + local * c.speed, max_width=width, ffmpeg=ffmpeg)
    return pic.convert("RGB") if pic is not None else None


def _fit(pic, W, H, bg):
    pic = pic.copy()
    pic.thumbnail((W, H))
    base = Image.new("RGB", (W, H), bg)
    base.paste(pic, ((W - pic.width) // 2, (H - pic.height) // 2))
    return base


def _look(pic, c):
    if c.turn:
        pic = pic.rotate(-c.turn, expand=True)
    if c.flip:
        pic = pic.transpose(Image.FLIP_LEFT_RIGHT)
    if c.brightness:
        pic = ImageEnhance.Brightness(pic).enhance(1.0 + c.brightness)
    if c.contrast != 1.0:
        pic = ImageEnhance.Contrast(pic).enhance(c.contrast)
    if c.saturation != 1.0:
        pic = ImageEnhance.Color(pic).enhance(c.saturation)
    return pic


def frame_at(project, t, width=640, ffmpeg=None):
    """A PIL picture of the project at timeline second `t` (clip look, cross-fade, dip to black, text). None when there is nothing to show."""
    lay = project.layout()
    if not lay:
        return None
    W = even(width)
    H = even(width * project.canvas[1] / float(project.canvas[0]))
    bg = project.background
    t = max(0.0, min(t, max(0.0, project.duration - 0.01)))
    shown = [(i, c, a, b) for i, (c, a, b) in enumerate(lay) if a <= t < b]
    if not shown:
        shown = [(len(lay) - 1,) + lay[-1]]
    layers = []
    for i, c, a, b in shown:
        pic = _source_frame(c, t - a, W, ffmpeg)
        if pic is None:
            pic = Image.new("RGB", (W, H), "#222222")
        pic = _fit(_look(pic, c), W, H, bg)
        alpha = 1.0
        d = c.duration
        fi = c.fade_in
        fo = c.fade_out
        if i > 0 and c.trans_kind == "fade":
            fi = max(fi, min(c.trans_seconds, d / 2))
        if i + 1 < len(lay) and lay[i + 1][0].trans_kind == "fade":
            fo = max(fo, min(lay[i + 1][0].trans_seconds, d / 2))
        if fi > 0 and t - a < fi:
            alpha = min(alpha, (t - a) / fi)
        if fo > 0 and b - t < fo:
            alpha = min(alpha, (b - t) / fo)
        if alpha < 1.0:
            pic = Image.blend(Image.new("RGB", (W, H), bg), pic, max(0.0, alpha))
        layers.append((c, pic, a, b))
    out = layers[0][1]
    if len(layers) > 1:                                                  # a cross-fade: the later clip fades in
        later = layers[-1]
        k = min(1.0, max(0.0, (t - later[2]) / max(0.001, layers[0][3] - later[2])))
        out = Image.blend(layers[0][1], later[1], k)
    out = out.convert("RGBA")
    for tx in project.texts:
        if tx.start <= t < tx.end:
            tp = text_picture(tx, H)
            x = int(tx.x * W - tp.width / 2)
            y = int(tx.y * H - tp.height / 2)
            out.alpha_composite(tp, (max(0, min(W - tp.width, x)) if tp.width <= W else 0, max(0, min(H - tp.height, y)) if tp.height <= H else 0))
    return out.convert("RGB")


def thumbnail(clip, width=120, ffmpeg=None, height=None):
    """A small picture of the start of a clip, for the timeline (height: it also fits this tall, for upright pictures)."""
    pic = _source_frame(clip, 0.0, width, ffmpeg)
    if pic is None:
        return None
    pic = pic.copy()
    pic.thumbnail((width, height or width))
    return pic


# ============================================================================================ the sound of the preview
def audio_pcm_command(path, ffmpeg=None, start=0.0):
    """ffmpeg command that sends the sound of the preview file as 48 kHz stereo 16-bit to stdout."""
    ff = ffmpeg or find_ffmpeg()
    return [ff, "-v", "error", "-nostdin", "-ss", f"{start:.3f}", "-i", str(path), "-vn", "-f", "s16le", "-ar", "48000", "-ac", "2", "-"]


def video_pcm_command(path, width, height, fps, ffmpeg=None, start=0.0):
    """ffmpeg command that sends the pictures of the preview file as raw RGB frames to stdout (for playing in the window)."""
    ff = ffmpeg or find_ffmpeg()
    return [ff, "-v", "error", "-nostdin", "-ss", f"{start:.3f}", "-i", str(path), "-an", "-vf", f"scale={width}:{height},fps={fps}",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]


def project_key(project):
    """Changes whenever the project changes in a way the preview would show."""
    return json.dumps(project.to_dict(), sort_keys=True)
