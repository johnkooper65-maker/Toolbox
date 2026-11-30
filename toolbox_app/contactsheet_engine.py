"""Video Contact Sheet engine: pick timestamps, grab a frame at each one with ffmpeg and lay the frames out in one picture
(with the file's details on top and a time label on every frame). No windows in here."""
import io
import math
import os
import subprocess
import sys

NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0
MAX_IMAGES = 200
MIN_THUMB, MAX_THUMB = 60, 1920
MAX_SHEET_PIXELS = 120_000_000                        # refuse a sheet that would need a gigabyte of memory

LABEL_POSITIONS = ("On the picture (bottom right)", "On the picture (bottom left)", "Below each picture", "No labels")
SPACING_MODES = ("Evenly across the video", "Every N seconds")
BACKGROUNDS = {"Dark": ("#1e1e1e", "#f0f0f0"), "Black": ("#000000", "#ffffff"), "White": ("#ffffff", "#202020"),
               "Light grey": ("#e6e6e6", "#202020")}
FORMATS = ("PNG", "JPEG")


class SheetError(Exception):
    """Something the person can fix or should know (message is plain English)."""


class Cancelled(Exception):
    pass


# ================================================================ small helpers
def fmt_time(seconds, show_hours=None):
    seconds = max(0, int(round(float(seconds))))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if show_hours is None:
        show_hours = h > 0
    return "%d:%02d:%02d" % (h, m, s) if show_hours else "%d:%02d" % (h * 60 + m, s)


def fmt_size(n):
    n = float(n)
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%d %s" % (n, unit)) if unit == "bytes" else "%.1f %s" % (n, unit)
        n /= 1024.0
    return "%d bytes" % n


def parse_color(text, default="#1e1e1e"):
    t = str(text or "").strip()
    if len(t) == 7 and t[0] == "#":
        try:
            int(t[1:], 16)
            return t
        except ValueError:
            pass
    return default


def number(value, name, lo, hi, default=None, as_float=False):
    if str(value).strip() == "" and default is not None:
        return default
    try:
        n = float(str(value).strip().replace(",", "."))
    except ValueError:
        raise SheetError("%s must be a number." % name) from None
    if not lo <= n <= hi:
        raise SheetError("%s must be between %g and %g." % (name, lo, hi))
    return n if as_float else int(n)


# ================================================================ timestamps
def make_timestamps(duration, count, mode=SPACING_MODES[0], interval=60.0, skip_start=0.0, skip_end=0.0):
    """The moments (seconds) to grab. 'Evenly' puts `count` frames at the middles of equal parts of the video;
    'Every N seconds' starts after the skipped intro and steps by `interval`, up to `count` frames."""
    duration = float(duration)
    if duration <= 0:
        raise SheetError("The video's length couldn't be read.")
    count = max(1, min(MAX_IMAGES, int(count)))
    start = max(0.0, min(float(skip_start), duration * 0.9))
    end = duration - max(0.0, min(float(skip_end), duration * 0.9))
    if end <= start:
        start, end = 0.0, duration
    last = max(0.0, duration - 0.1)
    if mode == SPACING_MODES[1]:
        step = max(0.1, float(interval))
        out, t = [], start
        while t <= end and len(out) < count:
            out.append(min(t, last))
            t += step
        return out or [min(start, last)]
    span = end - start
    return [min(last, start + span * (i + 0.5) / count) for i in range(count)]


def auto_columns(count):
    """Columns that make a roughly 4:3 grid."""
    if count <= 1:
        return 1
    return max(1, min(count, int(math.ceil(math.sqrt(count * 1.33)))))


# ================================================================ layout
def thumb_size(vw, vh, thumb_w):
    thumb_w = max(MIN_THUMB, min(MAX_THUMB, int(thumb_w)))
    h = max(2, int(round(thumb_w * float(vh) / max(1, vw))))
    return thumb_w // 2 * 2, h // 2 * 2


def plan(count, cols, thumb_w, vw, vh, gap, margin, header_h, label_h):
    """{'cols','rows','tw','th','width','height','positions':[(x, y)]} for the sheet."""
    cols = max(1, min(count, cols if cols > 0 else auto_columns(count)))
    rows = int(math.ceil(count / float(cols)))
    tw, th = thumb_size(vw, vh, thumb_w)
    cell_h = th + label_h
    width = margin * 2 + cols * tw + (cols - 1) * gap
    height = margin * 2 + header_h + rows * cell_h + (rows - 1) * gap
    positions = [(margin + (i % cols) * (tw + gap), margin + header_h + (i // cols) * (cell_h + gap)) for i in range(count)]
    return {"cols": cols, "rows": rows, "tw": tw, "th": th, "width": width, "height": height, "positions": positions}


def width_for_sheet(sheet_w, cols, gap, margin):
    """The thumbnail width that makes the whole sheet `sheet_w` wide."""
    return max(MIN_THUMB, int((sheet_w - margin * 2 - (cols - 1) * gap) // cols))


# ================================================================ ffmpeg
def probe(ffmpeg, path):
    """{'duration','width','height','fps'} of the video (via ffmpeg -i). Raises SheetError."""
    from toolbox_app import viewer
    if not ffmpeg:
        raise SheetError("ffmpeg wasn't found, so videos can't be read.")
    if not os.path.isfile(path):
        raise SheetError("That file doesn't exist.")
    try:
        out = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, timeout=30, creationflags=NO_WINDOW)
    except Exception as e:                                       # noqa: BLE001
        raise SheetError("That file couldn't be read.") from e
    info = viewer.parse_probe((out.stderr or b"").decode("utf-8", errors="replace"))
    if not info["video"] or not info["width"]:
        raise SheetError("That file has no picture (it isn't a video).")
    if info["duration"] <= 0:
        raise SheetError("That video's length couldn't be read.")
    return info


def grab_frame(ffmpeg, path, t, width):
    """The picture at second `t`, scaled to `width` pixels wide, as a PIL image; None when ffmpeg gives nothing."""
    from PIL import Image
    cmd = [ffmpeg, "-v", "error", "-ss", "%.3f" % t, "-i", str(path), "-frames:v", "1", "-an", "-sn",
           "-vf", "scale=%d:-2:flags=lanczos" % width, "-f", "image2pipe", "-vcodec", "png", "-"]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=120, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    except Exception:                                            # noqa: BLE001
        return None
    if not out.stdout:
        return None
    try:
        img = Image.open(io.BytesIO(out.stdout))
        img.load()
        return img.convert("RGB")
    except Exception:                                            # noqa: BLE001
        return None


# ================================================================ drawing
_FONT_CACHE = {}


def load_font(size):
    from PIL import ImageFont
    size = max(8, int(size))
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    font = None
    for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf", "FreeSans.ttf"):
        try:
            font = ImageFont.truetype(name, size)
            break
        except (OSError, ValueError):
            continue
    if font is None:
        try:
            font = ImageFont.load_default(size)
        except TypeError:
            font = ImageFont.load_default()
    _FONT_CACHE[size] = font
    return font


def _text_size(draw, text, font):
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0], box[3] - box[1], box[1]


def header_lines(path, info, size_bytes):
    name = os.path.basename(path)
    return [name,
            "Size: %s    Length: %s    Resolution: %dx%d    Frame rate: %s fps" % (
                fmt_size(size_bytes), fmt_time(info["duration"], True), info["width"], info["height"],
                ("%g" % round(info["fps"], 2)))]


def compose(frames, times, info, opts, path="", size_bytes=0):
    """Build the sheet picture. frames = [PIL image or None]; times = [seconds]; opts is a dict (see DEFAULTS)."""
    from PIL import Image, ImageDraw
    o = dict(DEFAULTS)
    o.update(opts or {})
    bg, fg = BACKGROUNDS.get(o["background"], BACKGROUNDS["Dark"])
    gap, margin = int(o["gap"]), int(o["margin"])
    count = len(frames)
    font_size = int(o["font_size"])
    label_h = int(font_size * 1.7) if o["labels"] == LABEL_POSITIONS[2] else 0
    header_h = 0
    lines = []
    if o["header"]:
        lines = header_lines(path, info, size_bytes)
        header_h = int(font_size * 1.4) * len(lines) + int(font_size * 1.0)
    cols = int(o["columns"])
    if o["sheet_width"]:
        tw_target = width_for_sheet(int(o["sheet_width"]), max(1, min(count, cols if cols > 0 else auto_columns(count))), gap, margin)
    else:
        tw_target = int(o["thumb_width"])
    lay = plan(count, cols, tw_target, info["width"], info["height"], gap, margin, header_h, label_h)
    if lay["width"] * lay["height"] > MAX_SHEET_PIXELS:
        raise SheetError("That sheet would be too big (%d x %d). Use fewer or smaller pictures." % (lay["width"], lay["height"]))
    if o["sheet_width"] and int(o["sheet_width"]) > lay["width"]:          # the asked width exactly: the grid sits in the middle
        extra = int(o["sheet_width"]) - lay["width"]
        lay["positions"] = [(x + extra // 2, y) for x, y in lay["positions"]]
        lay["width"] = int(o["sheet_width"])
    if lay["width"] * lay["height"] > MAX_SHEET_PIXELS:
        raise SheetError("That sheet would be too big (%d x %d). Use fewer or smaller pictures." % (lay["width"], lay["height"]))
    sheet = Image.new("RGB", (lay["width"], lay["height"]), bg)
    d = ImageDraw.Draw(sheet, "RGBA")
    font = load_font(font_size)
    y = margin
    for line in lines:
        d.text((margin, y), line, fill=fg, font=font)
        y += int(font_size * 1.4)
    show_hours = max(times or [0]) >= 3600
    tw, th = lay["tw"], lay["th"]
    for i, (frame, t) in enumerate(zip(frames, times)):
        x, y = lay["positions"][i]
        if frame is None:
            d.rectangle([x, y, x + tw, y + th], fill="#303030")
            d.text((x + 8, y + 8), "(no picture)", fill="#aaaaaa", font=font)
        else:
            f = frame if frame.size == (tw, th) else frame.resize((tw, th), Image.LANCZOS)
            sheet.paste(f, (x, y))
        label = fmt_time(t, show_hours)
        if o["labels"] == LABEL_POSITIONS[3]:
            continue
        w, h, off = _text_size(d, label, font)
        if o["labels"] == LABEL_POSITIONS[2]:
            d.text((x + (tw - w) // 2, y + th + (label_h - h) // 2 - off), label, fill=fg, font=font)
        else:
            padx, pady = max(4, font_size // 3), max(2, font_size // 5)
            bw, bh = w + padx * 2, h + pady * 2
            bx = x + tw - bw - 4 if o["labels"] == LABEL_POSITIONS[0] else x + 4
            by = y + th - bh - 4
            d.rectangle([bx, by, bx + bw, by + bh], fill=(0, 0, 0, 170))
            d.text((bx + padx, by + pady - off), label, fill=(255, 255, 255, 255), font=font)
    return sheet


DEFAULTS = {"count": 20, "spacing": SPACING_MODES[0], "interval": 60.0, "skip_start": 0.0, "skip_end": 0.0, "columns": 0,
            "thumb_width": 320, "sheet_width": 0, "gap": 6, "margin": 12, "labels": LABEL_POSITIONS[0], "font_size": 16,
            "header": True, "background": "Dark"}


def build(ffmpeg, path, opts, progress=None, cancelled=None):
    """Make the whole sheet. progress(done, total) is called after each frame; cancelled() -> True stops (raises Cancelled).
    Returns (PIL image, info, times)."""
    o = dict(DEFAULTS)
    o.update(opts or {})
    info = probe(ffmpeg, path)
    times = make_timestamps(info["duration"], o["count"], o["spacing"], o["interval"], o["skip_start"], o["skip_end"])
    cols = int(o["columns"])
    c = max(1, min(len(times), cols if cols > 0 else auto_columns(len(times))))
    tw = width_for_sheet(int(o["sheet_width"]), c, int(o["gap"]), int(o["margin"])) if o["sheet_width"] else int(o["thumb_width"])
    tw = max(MIN_THUMB, min(MAX_THUMB, tw))
    frames = []
    for i, t in enumerate(times):
        if cancelled and cancelled():
            raise Cancelled()
        frames.append(grab_frame(ffmpeg, path, t, tw))
        if progress:
            progress(i + 1, len(times))
    if not any(f is not None for f in frames):
        raise SheetError("No pictures could be taken from that video.")
    size = os.path.getsize(path) if os.path.exists(path) else 0
    return compose(frames, times, info, o, path, size), info, times


def save_sheet(img, path, fmt="PNG", quality=90):
    fmt = "JPEG" if str(fmt).upper() in ("JPEG", "JPG") else "PNG"
    try:
        if fmt == "JPEG":
            img.convert("RGB").save(path, "JPEG", quality=max(30, min(100, int(quality))), optimize=True)
        else:
            img.save(path, "PNG", optimize=False)
    except OSError as e:
        raise SheetError("Couldn't save it: %s" % (e.strerror or e)) from e
    return path
