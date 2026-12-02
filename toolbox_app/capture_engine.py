"""Capture Tool engine: marking up screenshots, stitching a scrolling capture together, recording the screen to MP4
(with the computer's sound and / or the microphone, and a pause), and fitting a picture under an upload limit.
Everything here is plain code without windows, so it can be tested without a screen or a sound card; the parts that
touch the screen, the mouse wheel, the sound card or ffmpeg are handed in (or are small, replaceable functions)."""
import io
import os
import subprocess
import sys
import tempfile
import threading
import time
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from toolbox_app import audio_engine as ae
from toolbox_app import gif_engine as ge
from toolbox_app import sizetarget_engine as se

NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0
TOOL_KINDS = ("arrow", "box", "blur", "text")
DEFAULT_COLOR = "#ff3b30"
BLUR_LEVELS = {"Light": 6, "Medium": 12, "Strong": 24}
MAX_TEXT = 300
RATE = 48000                                  # the recorded sound: 48 kHz stereo
MIN_SIDE = 8


class CaptureError(Exception):
    """Something the person can understand (shown as it is)."""


# ------------------------------------------------------------------------------------------ marking up a picture
def _color(value, default=DEFAULT_COLOR):
    if isinstance(value, str) and len(value) == 7 and value.startswith("#"):
        try:
            int(value[1:], 16)
            return value
        except ValueError:
            pass
    return default


def _num(v, lo, hi, default):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, v))


def _point(p, size):
    try:
        x, y = float(p[0]), float(p[1])
    except (TypeError, ValueError, IndexError):
        return None
    w, h = size
    return (max(0.0, min(w - 1.0, x)), max(0.0, min(h - 1.0, y)))


def normalize_item(item, size):
    """A mark as a clean dict that fits inside a picture of `size` = (width, height), or None when it is not usable."""
    if not isinstance(item, dict) or item.get("kind") not in TOOL_KINDS:
        return None
    kind = item["kind"]
    out = {"kind": kind, "color": _color(item.get("color")), "width": int(_num(item.get("width"), 1, 40, 4))}
    if kind == "text":
        p = _point(item.get("p"), size)
        text = str(item.get("text") or "").strip()[:MAX_TEXT]
        if p is None or not text:
            return None
        out.update(p=p, text=text, size=int(_num(item.get("size"), 8, 300, 32)))
        return out
    a, b = _point(item.get("p1"), size), _point(item.get("p2"), size)
    if a is None or b is None:
        return None
    if kind == "arrow":
        if abs(a[0] - b[0]) + abs(a[1] - b[1]) < 3:
            return None
    else:
        if abs(a[0] - b[0]) < 2 or abs(a[1] - b[1]) < 2:
            return None
    out.update(p1=a, p2=b)
    if kind == "blur":
        out["strength"] = int(_num(item.get("strength"), 2, 60, BLUR_LEVELS["Medium"]))
    if kind == "box":
        out["fill"] = bool(item.get("fill"))
    return out


_FONT_NAMES = ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf", "NotoSans-Regular.ttf")


def load_font(px):
    px = max(6, int(px))
    for name in _FONT_NAMES:
        try:
            return ImageFont.truetype(name, px)
        except (OSError, ValueError):
            continue
    try:
        return ImageFont.load_default(px)
    except TypeError:                            # an old Pillow: only the small built-in font
        return ImageFont.load_default()


def arrow_points(p1, p2, width):
    """The three corners of an arrow head at p2 (pointing away from p1) and the point where the line should stop."""
    import math
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    head = min(max(14.0, width * 4.2), length * 0.7)
    spread = head * 0.55
    bx, by = p2[0] - ux * head, p2[1] - uy * head
    left = (bx - uy * spread, by + ux * spread)
    right = (bx + uy * spread, by - ux * spread)
    stop = (p2[0] - ux * head * 0.85, p2[1] - uy * head * 0.85)
    return p2, left, right, stop


def _box(a, b, size):
    x1, x2 = sorted((int(round(a[0])), int(round(b[0]))))
    y1, y2 = sorted((int(round(a[1])), int(round(b[1]))))
    return max(0, x1), max(0, y1), min(size[0], x2 + 1), min(size[1], y2 + 1)


def blur_region(img, box, strength):
    """Hide what is in `box`: blocks first (so the text cannot be read back out), then a soft blur."""
    x1, y1, x2, y2 = box
    if x2 - x1 < 1 or y2 - y1 < 1:
        return img
    part = img.crop(box)
    block = max(2, int(strength))
    small = part.resize((max(1, part.width // block), max(1, part.height // block)), Image.BILINEAR)
    part = small.resize(part.size, Image.NEAREST).filter(ImageFilter.GaussianBlur(max(1, block // 3)))
    img.paste(part, box)
    return img


def render(img, items):
    """`img` with the marks drawn on a copy of it (the original is not touched). Marks are drawn in the order given."""
    base = img.convert("RGB")
    size = base.size
    for raw in items or ():
        item = normalize_item(raw, size)
        if item is None:
            continue
        kind = item["kind"]
        if kind == "blur":
            blur_region(base, _box(item["p1"], item["p2"], size), item["strength"])
            continue
        draw = ImageDraw.Draw(base, "RGBA")
        color = item["color"]
        w = item["width"]
        if kind == "box":
            x1, y1, x2, y2 = _box(item["p1"], item["p2"], size)
            if item["fill"]:
                r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
                draw.rectangle([x1, y1, x2 - 1, y2 - 1], fill=(r, g, b, 70))
            draw.rectangle([x1, y1, x2 - 1, y2 - 1], outline=color, width=w)
        elif kind == "arrow":
            tip, left, right, stop = arrow_points(item["p1"], item["p2"], w)
            draw.line([item["p1"], stop], fill=color, width=w)
            draw.polygon([tip, left, right], fill=color)
        elif kind == "text":
            font = load_font(item["size"])
            x, y = item["p"]
            lines = item["text"].split("\n")
            for n, line in enumerate(lines):
                yy = y + n * item["size"] * 1.2
                draw.text((x + 1, yy + 1), line, font=font, fill="#000000")        # a thin shadow keeps it readable
                draw.text((x, yy), line, font=font, fill=color)
    return base


def crop_box(img, box):
    """The part of the picture inside box = (x1, y1, x2, y2) (clamped to the picture), or None when it is too small."""
    x1, y1, x2, y2 = box
    x1, x2 = sorted((int(x1), int(x2)))
    y1, y2 = sorted((int(y1), int(y2)))
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(img.width, x2), min(img.height, y2)
    if x2 - x1 < MIN_SIDE or y2 - y1 < MIN_SIDE:
        return None
    return img.crop((x1, y1, x2, y2))


def text_from_area(img, box, lang="", recognize=None):
    """The text found in box of the picture (empty string when there is none). Raises CaptureError when no reader is
    available. `recognize` is the reader (ocr_engine.recognize unless a test hands another in)."""
    part = crop_box(img, box)
    if part is None:
        raise CaptureError("That area is too small. Drag a bigger box around the text.")
    if recognize is None:
        from toolbox_app import ocr_engine
        recognize = ocr_engine.recognize
    try:
        return (recognize(part, lang) or "").strip()
    except Exception as e:                       # noqa: BLE001 - OcrError and anything the reader throws
        raise CaptureError(str(e) or "The text could not be read.") from None


# ------------------------------------------------------------------------------------------ saving a picture
def encode_png(img):
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "PNG", optimize=True)
    return buf.getvalue()


def encode_jpeg(img, quality):
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=int(quality), optimize=True)
    return buf.getvalue()


def fit_picture(img, target_mb):
    """(bytes, extension) of the picture as small as the limit needs: a PNG when that fits, else a JPEG with lower and
    lower quality, then smaller and smaller. Raises CaptureError when even a tiny version does not fit."""
    limit = se.budget_bytes(target_mb)
    data = encode_png(img)
    if len(data) <= limit:
        return data, ".png"
    work = img.convert("RGB")
    for _round in range(8):
        for q in (92, 85, 78, 70, 60, 50, 40):
            data = encode_jpeg(work, q)
            if len(data) <= limit:
                return data, ".jpg"
        if min(work.size) < 120:
            break
        work = work.resize((max(1, int(work.width * 0.8)), max(1, int(work.height * 0.8))), Image.LANCZOS)
    raise CaptureError(f"The picture can't be made smaller than {se.human(limit)}.")


# ------------------------------------------------------------------------------------------ scrolling capture
def _gray(img):
    return np.asarray(img.convert("L"), dtype=np.int16)


def static_rows(a, b, tol=2):
    """How many rows at the top and at the bottom are the same in the two grey pictures `a` and `b` (a header or a
    footer that stays put while the page scrolls). (rows, 0) with rows == height means the pictures are the same."""
    h = a.shape[0]
    same = np.abs(a - b).max(axis=1) <= tol
    if same.all():
        return h, 0
    top = int(np.argmin(same))                   # the first row that differs
    bottom = 0
    while bottom < h - top and same[h - 1 - bottom]:
        bottom += 1
    return top, bottom


def _signature(g):
    """Two numbers for each row (average, spread): enough to find where a band of rows went, cheap to compare."""
    x = g[:, ::3].astype(np.float32)
    return np.stack([x.mean(axis=1), x.std(axis=1)], axis=1)


def find_shift(prev, nxt, top=None, bottom=None, tol=4.0, tries=8):
    """How many pixel rows the content moved up between two pictures of the same size (grey arrays), or None when it
    cannot be told. Returns (shift, top, bottom): `top` / `bottom` are the rows that did not move.
    A band of rows from the upper part of the new picture is looked for in the old one; the best few matches are then
    checked against every pixel of the overlap."""
    if prev.shape != nxt.shape:
        return None
    h = prev.shape[0]
    if top is None or bottom is None:
        top, bottom = static_rows(prev, nxt)
    if top >= h:
        return None                              # nothing moved
    region = h - top - bottom
    if region < 40:
        return None
    band = max(12, min(48, region // 6))
    sp, sn = _signature(prev), _signature(nxt)
    from numpy.lib.stride_tricks import sliding_window_view
    lo, hi = top, h - bottom - band
    if hi <= lo:
        return None
    wins = np.transpose(sliding_window_view(sp[lo:hi + band], band, axis=0), (0, 2, 1))          # (n, band, 2)
    # bands of the new picture that have some detail (a blank band says nothing about where it went)
    step = max(1, band // 3)
    scored = []
    for q in range(top, h - bottom - band, step):
        win = sn[q:q + band]
        texture = float(win[:, 0].std() + win[:, 1].std())
        if texture >= 1.0:
            scored.append((texture, q))
    scored.sort(key=lambda item: item[1])              # from the top: those still overlap the old picture after a big move
    best = None
    for _texture, q in scored[:tries]:
        ref = sn[q:q + band]
        ssd = ((wins - ref[None, :, :]) ** 2).sum(axis=(1, 2))
        for idx in np.argsort(ssd)[:4]:
            d = lo + int(idx) - q
            if d < 1 or d > region - 8:
                continue
            a = prev[top + d:h - bottom:2, ::2]
            b = nxt[top:h - bottom - d:2, ::2]
            n = min(a.shape[0], b.shape[0])
            if n < 8:
                continue
            diff = float(np.abs(a[:n] - b[:n]).mean())
            if best is None or diff < best[0]:
                best = (diff, d)
        if best is not None and best[0] < 0.5:
            break
    if best is None or best[0] > tol:
        return None
    return best[1], top, bottom


def same_picture(a, b, tol=2):
    return a.shape == b.shape and int(np.abs(a - b).max()) <= tol


def stitch(frames, shifts, bottom=0):
    """One tall picture from the frames of a scrolling capture. `shifts[i]` is how far the content moved up between
    frames[i] and frames[i + 1]; `bottom` is the height of a footer that does not move (it is added once, at the end)."""
    if not frames:
        raise CaptureError("Nothing was captured.")
    if len(shifts) != len(frames) - 1:
        raise CaptureError("The pictures do not line up.")
    w, h = frames[0].size
    bottom = max(0, min(int(bottom), h - 1))
    parts = [np.asarray(frames[0].convert("RGB"))[:h - bottom]]
    for fr, d in zip(frames[1:], shifts):
        arr = np.asarray(fr.convert("RGB"))
        d = int(d)
        if d < 1:
            continue
        parts.append(arr[max(0, h - bottom - d):h - bottom])
    parts.append(np.asarray(frames[-1].convert("RGB"))[h - bottom:])
    return Image.fromarray(np.concatenate(parts, axis=0))


def stitch_auto(frames):
    """Line up the frames by themselves and stitch them: (picture, how many frames were used)."""
    if not frames:
        raise CaptureError("Nothing was captured.")
    grays = [_gray(f) for f in frames]
    used, shifts, bottom = [frames[0]], [], 0
    last = grays[0]
    for fr, g in zip(frames[1:], grays[1:]):
        if same_picture(last, g):
            continue
        top, bt = static_rows(last, g)
        if shifts:
            bt = bottom
        found = find_shift(last, g, top, bt)
        if found is None:
            break
        d, _top, bt = found
        if not shifts:
            bottom = bt
        shifts.append(d)
        used.append(fr)
        last = g
    return stitch(used, shifts, bottom), len(used)


class ScrollCapture:
    """Scrolls the page under the capture area a little at a time and grabs the area after each step, until the page
    stops moving. `grab()` returns the picture of the area, `scroll(clicks)` turns the mouse wheel (negative = down).
    How far one step goes is worked out from what actually happened, so it does not depend on the program's settings."""

    def __init__(self, grab, scroll, delay=0.35, max_frames=60, clicks=3, sleep=time.sleep):
        self.grab, self.scroll, self.delay, self.max_frames = grab, scroll, delay, max_frames
        self.clicks = max(1, int(clicks))
        self.sleep = sleep
        self.frames, self.shifts, self.bottom = [], [], 0
        self.note = ""

    def run(self, cancelled=None, progress=None):
        """Returns the stitched picture."""
        stop = cancelled or (lambda: False)
        first = self.grab()
        self.frames = [first]
        last = _gray(first)
        h = last.shape[0]
        fails = 0
        clicks = self.clicks
        while len(self.frames) < self.max_frames and not stop():
            self.scroll(-clicks)
            self.sleep(self.delay)
            img = self.grab()
            g = _gray(img)
            if same_picture(last, g):
                self.note = "Reached the end."
                break
            top, bottom = static_rows(last, g)
            if self.shifts:
                bottom = self.bottom                     # the footer is the one found at the first step
            found = find_shift(last, g, top, bottom)
            if found is None:
                fails += 1
                self.scroll(clicks)                      # too far (or the picture changed): back up and take a smaller step
                self.sleep(self.delay)
                if fails > 3 or clicks == 1:
                    self.note = "The page changed while it was captured, so the capture stopped here."
                    break
                clicks = max(1, clicks // 2)
                continue
            d, _top, bt = found
            if not self.shifts:
                self.bottom = bt
            self.shifts.append(d)
            self.frames.append(img)
            last = g
            if progress:
                progress(len(self.frames))
            # aim for steps of about half the height: enough overlap to line up, few enough frames
            if d < h * 0.35 or d > h * 0.7:
                clicks = max(1, int(round(clicks * (h * 0.5) / max(1, d))))
        else:
            self.note = self.note or ("Stopped." if stop() else "Reached the length limit.")
        return stitch(self.frames, self.shifts, self.bottom)


# ------------------------------------------------------------------------------------------ the sound of a recording
class AudioTrack:
    """One source of sound (the computer's output or a microphone), written to a file as 48 kHz stereo. Sources that
    send nothing while it is quiet (a speaker loopback) are filled up with silence, so the sound stays in step with
    the picture."""

    def __init__(self, path, in_ch, in_rate, clock=time.perf_counter, gain=1.0):
        self.path = path
        self.clock = clock
        self.conv = ae.Converter(in_ch, in_rate, 2, RATE, gain)
        self.file = open(path, "wb")
        self.samples = 0
        self.t0 = None
        self.paused_total = 0.0
        self.pause_at = None
        self.peak = 0.0
        self.lock = threading.Lock()

    def start(self, now=None):
        self.t0 = self.clock() if now is None else now

    def _active(self, now):
        return now - self.t0 - self.paused_total

    def feed(self, data, now=None):
        now = self.clock() if now is None else now
        with self.lock:
            if self.t0 is None or self.pause_at is not None or self.file is None:
                return
            out = self.conv.convert(bytes(data))
            frames = len(out) // 4
            if not frames:
                return
            self.peak = max(self.conv.peak_of(out), self.peak * 0.8)
            gap = int(self._active(now) * RATE) - frames - self.samples
            if gap > RATE // 25:
                self.file.write(b"\0" * (gap * 4))
                self.samples += gap
            self.file.write(out)
            self.samples += frames

    def pause(self, now=None):
        with self.lock:
            if self.pause_at is None and self.t0 is not None:
                self.pause_at = self.clock() if now is None else now

    def resume(self, now=None):
        with self.lock:
            if self.pause_at is not None:
                now = self.clock() if now is None else now
                self.paused_total += now - self.pause_at
                self.pause_at = None

    def finish(self, seconds):
        """Fill up with silence to `seconds` and close the file."""
        with self.lock:
            if self.file is None:
                return
            want = int(seconds * RATE)
            if want > self.samples:
                self.file.write(b"\0" * ((want - self.samples) * 4))
                self.samples = want
            self.file.close()
            self.file = None


def mix_to_wav(paths, out_path, seconds=None):
    """The raw tracks added together into one WAV file (48 kHz, stereo, 16 bit). Returns the number of seconds."""
    sizes = [os.path.getsize(p) for p in paths]
    total = max(sizes) // 4 if sizes else 0
    if seconds is not None:
        total = int(seconds * RATE)
    chunk = RATE * 4                                       # four seconds at a time
    files = [open(p, "rb") for p in paths]
    try:
        with wave.open(out_path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(RATE)
            done = 0
            while done < total:
                n = min(chunk, total - done)
                mix = np.zeros((n, 2), dtype=np.int32)
                for f in files:
                    raw = f.read(n * 4)
                    if raw:
                        x = np.frombuffer(raw[:len(raw) - len(raw) % 4], dtype=np.int16).reshape(-1, 2)
                        mix[:len(x)] += x
                w.writeframes(np.clip(mix, -32768, 32767).astype(np.int16).tobytes())
                done += n
    finally:
        for f in files:
            f.close()
    return total / float(RATE)


class AudioRecorder:
    """The computer's sound and / or the microphone, recorded together. `backend` is audio_engine's PawBackend (or
    anything with the same methods)."""

    def __init__(self, backend, system=True, mic=True, workdir=None, clock=time.perf_counter, system_gain=1.0, mic_gain=1.0):
        self.backend, self.want_system, self.want_mic = backend, bool(system), bool(mic)
        self.workdir = workdir or tempfile.mkdtemp(prefix="tbx_audio_")
        self.clock = clock
        self.system_gain, self.mic_gain = system_gain, mic_gain
        self.tracks, self.handles = {}, []
        self.error = ""

    def start(self):
        if not (self.want_system or self.want_mic):
            return
        opened = []
        try:
            if self.want_system:
                out = self.backend.default_output()
                loop = self.backend.loopback_of(out) if out is not None else None
                if loop is None:
                    raise ae.AudioError("The computer's sound can't be recorded here (no speaker output with a loopback was found).")
                opened.append(("system", loop, self.system_gain))
            if self.want_mic:
                mic = self.backend.default_input()
                if mic is None:
                    raise ae.AudioError("No microphone was found.")
                opened.append(("mic", mic, self.mic_gain))
            now = self.clock()
            for name, dev, gain in opened:
                track = AudioTrack(os.path.join(self.workdir, name + ".raw"), dev.channels, dev.rate, self.clock, gain)
                track.start(now)
                self.tracks[name] = track
                try:
                    handle = self.backend.open_capture(dev, track.feed, ae.FRAMES_PER_CHUNK)
                except Exception as e:                      # noqa: BLE001
                    raise ae.AudioError(f"Couldn't listen to \"{dev.name}\": {e}") from None
                self.handles.append(handle)
        except Exception:
            self._close_handles()
            for t in self.tracks.values():
                t.finish(0)
            raise

    def levels(self):
        return {name: t.peak for name, t in self.tracks.items()}

    def pause(self):
        now = self.clock()
        for t in self.tracks.values():
            t.pause(now)

    def resume(self):
        now = self.clock()
        for t in self.tracks.values():
            t.resume(now)

    def _close_handles(self):
        for h in self.handles:
            try:
                h.close()
            except Exception:                               # noqa: BLE001
                pass
        self.handles = []

    def stop(self, seconds):
        """Stop listening and mix everything into a WAV file of `seconds`. Returns its path (None when nothing was recorded)."""
        self._close_handles()
        if not self.tracks:
            return None
        for t in self.tracks.values():
            t.finish(seconds)
        out = os.path.join(self.workdir, "mix.wav")
        mix_to_wav([t.path for t in self.tracks.values()], out, seconds)
        return out

    def cleanup(self):
        import shutil
        shutil.rmtree(self.workdir, ignore_errors=True)


# ------------------------------------------------------------------------------------------ recording the screen
def ffmpeg_path():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:                                      # noqa: BLE001
        return "ffmpeg"


def even(n):
    return max(2, int(n) // 2 * 2)


class VideoRecorder(threading.Thread):
    """Grabs `bbox` = (left, top, right, bottom) `fps` times a second into an MP4 (without sound) through ffmpeg until
    stop() is called. pause() / resume() leave the time in between out of the video. When the computer is too slow for
    one grab per frame, the last picture is repeated so the video is as long as the recording really was."""

    def __init__(self, bbox, out_path, fps=30, cursor=True, grab=None, pointer=None, pointer_scale=(1.0, 1.0),
                 clock=time.perf_counter, ffmpeg=None, crf=21, max_seconds=None):
        super().__init__(daemon=True)
        self.bbox, self.out_path, self.fps, self.cursor = tuple(bbox), out_path, int(fps), cursor
        self.grab = grab or ge.grab_region
        self.pointer = pointer if pointer is not None else (ge.default_pointer() if cursor else None)
        self.pointer_scale = pointer_scale
        self.clock = clock
        self.ffmpeg = ffmpeg or ffmpeg_path()
        self.crf, self.max_seconds = crf, max_seconds
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.started = threading.Event()
        self.error = None
        self.frames = 0
        self.size = None
        self.paused_total = 0.0
        self._t0 = None
        self._pause_at = None
        self._stderr = []

    # -- controls
    def stop(self):
        self.stop_event.set()

    def pause(self):
        self.pause_event.set()

    def resume(self):
        self.pause_event.clear()

    @property
    def paused(self):
        return self.pause_event.is_set()

    @property
    def seconds(self):
        """How long the video is so far."""
        return self.frames / float(self.fps)

    def elapsed(self):
        """Recorded seconds, counted live (the video grows in whole frames, this does not)."""
        if self._t0 is None:
            return 0.0
        now = self._pause_at if self._pause_at is not None else self.clock()
        return max(0.0, now - self._t0 - self.paused_total)

    # -- the work
    def _picture(self):
        img = self.grab(self.bbox)
        if self.cursor and self.pointer is not None:
            try:
                px, py = self.pointer()
                px = int(round(px * self.pointer_scale[0])) - self.bbox[0]
                py = int(round(py * self.pointer_scale[1])) - self.bbox[1]
                if 0 <= px < img.width and 0 <= py < img.height:
                    ge.draw_cursor(img, px, py)
            except Exception:                              # noqa: BLE001
                pass
        if self.size is None:
            self.size = (even(img.width), even(img.height))
        if img.size != self.size:
            img = img.crop((0, 0, min(img.width, self.size[0]), min(img.height, self.size[1])))
            if img.size != self.size:
                canvas = Image.new("RGB", self.size)
                canvas.paste(img, (0, 0))
                img = canvas
        return img.convert("RGB").tobytes()

    def _start_ffmpeg(self, first):
        w, h = self.size
        cmd = [self.ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
               "-r", str(self.fps), "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(self.crf),
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", self.out_path]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)

        def read_err():
            try:
                for line in self.proc.stderr:
                    self._stderr.append(line.decode("utf-8", "replace"))
                    del self._stderr[:-20]
            except Exception:                              # noqa: BLE001
                pass
        threading.Thread(target=read_err, daemon=True).start()

    def run(self):
        written = 0
        try:
            frame = self._picture()
            self._start_ffmpeg(frame)
            self._t0 = self.clock()
            self.started.set()
            while True:
                if self.stop_event.is_set():
                    break
                now = self.clock()
                if self.pause_event.is_set():
                    if self._pause_at is None:
                        self._pause_at = now
                    self.stop_event.wait(0.03)
                    continue
                if self._pause_at is not None:
                    self.paused_total += now - self._pause_at
                    self._pause_at = None
                active = now - self._t0 - self.paused_total
                if self.max_seconds and active >= self.max_seconds:
                    break
                if written:
                    frame = self._picture()
                due = int(active * self.fps) + 1
                n = max(1, min(due - written, self.fps * 2))
                for _ in range(n):
                    self.proc.stdin.write(frame)
                written += n
                self.frames = written
                wait = (self._t0 + self.paused_total + written / float(self.fps)) - self.clock()
                if wait > 0:
                    self.stop_event.wait(wait)
        except (BrokenPipeError, OSError) as e:
            self.error = "ffmpeg stopped: " + ("".join(self._stderr).strip()[-300:] or str(e))
        except Exception as e:                             # noqa: BLE001
            self.error = f"{e.__class__.__name__}: {e}"
        finally:
            self.started.set()
            self._finish()

    def _finish(self):
        proc = getattr(self, "proc", None)
        if proc is None:
            return
        try:
            proc.stdin.close()
        except Exception:                                  # noqa: BLE001
            pass
        try:
            proc.wait(timeout=60)
        except Exception:                                  # noqa: BLE001
            proc.kill()
        if proc.returncode not in (0, None) and not self.error:
            self.error = "ffmpeg failed: " + ("".join(self._stderr).strip()[-300:] or f"code {proc.returncode}")


def mux(video, wav, out, ffmpeg=None):
    """Put the sound under the picture. Raises CaptureError when ffmpeg refuses."""
    cmd = [ffmpeg or ffmpeg_path(), "-y", "-loglevel", "error", "-i", video, "-i", wav, "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out]
    r = subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW)
    if r.returncode != 0 or not os.path.isfile(out):
        raise CaptureError("The sound could not be added to the video: " + r.stderr.decode("utf-8", "replace").strip()[-300:])
    return out


DISCORD_TARGETS = [("No limit", 0)] + [(label, mb) for mb, label in se.TARGETS]


def limit_from_label(label):
    """The size limit in MB that goes with a label of DISCORD_TARGETS (0 = none)."""
    return dict(DISCORD_TARGETS).get(label, 0)


def fit_file(src, dst, target_mb, cancel=None, progress=None, mode="length"):
    """A copy of the video / GIF `src` at `dst` that is under `target_mb` (a file that is small enough is copied as it is).
    Returns a short note on what was done. Raises CaptureError when it cannot be made to fit. `dst` must end in .mp4 for a
    video and .gif for a GIF."""
    import shutil
    src, dst = str(src), str(dst)
    work = tempfile.mkdtemp(prefix="tbx_fit_")
    try:
        try:
            res = se.fit(src, target_mb, mode=mode, where="folder", out_dir=work, progress=progress, cancel=cancel)
        except Exception as e:                                  # noqa: BLE001 - CompressError and friends
            raise CaptureError(str(e) or "The file could not be made smaller.") from None
        if res["status"] == "failed":
            raise CaptureError(res["note"] or "The file could not be made smaller.")
        os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
        if res["status"] == "skipped":
            shutil.copyfile(src, dst)
            return f"already under {target_mb:g} MB"
        os.replace(str(res["dst"]), dst)
        return f"{se.human(res['after'])}" + (f" ({res['note']})" if res.get("note") else "")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def default_name(kind):
    return {"shot": "Screenshot", "video": "Recording", "scroll": "Scrolling screenshot"}.get(kind, "Capture") + " " + time.strftime("%Y-%m-%d %H.%M.%S")
