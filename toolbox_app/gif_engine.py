"""GIF creator engine (Pillow only): grab a piece of the screen over time, then turn the frames into a GIF.

Nothing here needs a window, so it can be tested without a screen:
  Recorder    - a thread that grabs one area of the screen again and again
  build_plan  - which frames to show, for how long (trim, speed, frame rate, reverse, boomerang)
  encode_gif  - writes the plan as a GIF (resize, shared colour palette, loop)
"""
import io
import sys
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw

MIN_REGION = 16                 # smallest area (pixels) that can be recorded
MIN_DELAY_MS = 20               # browsers play GIF frames shorter than this much slower than asked
WARN_BYTES = 600 * 1024 ** 2    # a recording this big gets a warning ...
MAX_BYTES = 1536 * 1024 ** 2    # ... and this big is refused (it is all kept in memory until you save)
MAX_SECONDS = 300
BIG_SCREEN_FACTOR = 4           # a 4K monitor has about four times the pixels of a 1080p one: its limits are four times higher

SIZE_CHOICES = [("Full size", 1.0), ("Three quarters", 0.75), ("Half", 0.5), ("Quarter", 0.25)]
FPS_CHOICES = [5, 8, 10, 12, 15, 20, 25, 30]
SPEED_CHOICES = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0]
COLOR_CHOICES = [256, 128, 64, 32, 16]
SCALE_CHOICES = [1.0, 0.75, 0.5, 0.33, 0.25]
LOOP_CHOICES = [("Forever", 0), ("Once", 1), ("2 times", 2), ("3 times", 3), ("5 times", 5)]


def _resample():
    return getattr(Image, "Resampling", Image).LANCZOS


# ------------------------------------------------------------------ small helpers
def normalize_region(x1, y1, x2, y2):
    """(x, y, width, height) from two corners given in any order."""
    x, y = min(x1, x2), min(y1, y2)
    return int(x), int(y), int(abs(x2 - x1)), int(abs(y2 - y1))


def physical_bbox(region, scale=(1.0, 1.0)):
    """(left, top, right, bottom) in real screen pixels for a region (x, y, w, h) given in the window system's own
    units. With Windows display scaling (125%, 150%...) the two differ: the box you drag is measured in scaled
    units while the screen grab works in real pixels, so everything is multiplied by `scale` (real / scaled)."""
    x, y, w, h = region
    sx, sy = scale
    return (int(round(x * sx)), int(round(y * sy)), int(round((x + w) * sx)), int(round((y + h) * sy)))


def physical_size(region, scale=(1.0, 1.0)):
    l, t, r, b = physical_bbox(region, scale)
    return r - l, b - t


def valid_region(region):
    return region is not None and region[2] >= MIN_REGION and region[3] >= MIN_REGION


def scaled_size(w, h, scale):
    return max(1, int(round(w * scale))), max(1, int(round(h * scale)))


def estimate_bytes(w, h, fps, seconds, scale=1.0):
    """Memory the frames of a recording take (they are kept as plain pictures until you save)."""
    sw, sh = scaled_size(w, h, scale)
    return int(sw * sh * 3 * fps * seconds)


def limits(screen_w=1920, screen_h=1080):
    """(warning size, refusal size) in bytes for a recording on a monitor of this many pixels. A 4K screen makes big
    recordings by nature, so its limits are raised (see BIG_SCREEN_FACTOR)."""
    from toolbox_app import dpi
    k = BIG_SCREEN_FACTOR if dpi.is_4k(int(screen_w), int(screen_h)) else 1
    return WARN_BYTES * k, MAX_BYTES * k


def human_size(n):
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.1f} GB"
    if n >= 1024 ** 2:
        return f"{n / 1024 ** 2:.1f} MB"
    return f"{max(1, n // 1024)} KB"


def seconds_text(sec):
    return f"{sec:.1f} s" if sec < 60 else f"{int(sec // 60)}:{sec % 60:04.1f}"


def desktop_folder():
    """The person's Desktop folder (also when OneDrive has moved it)."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(520)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0 and buf.value:   # CSIDL_DESKTOPDIRECTORY
                return Path(buf.value)
        except Exception:                                # noqa: BLE001
            pass
    home = Path.home()
    for cand in (home / "Desktop", home / "OneDrive" / "Desktop"):
        if cand.is_dir():
            return cand
    return home


def default_name():
    return "GIF " + time.strftime("%Y-%m-%d %H.%M.%S")


# ------------------------------------------------------------------ the screen
def grab_region(bbox):
    """The pixels inside bbox = (left, top, right, bottom) in screen coordinates, as an RGB picture."""
    from PIL import ImageGrab
    try:
        im = ImageGrab.grab(bbox=bbox, include_layered_windows=True, all_screens=True)
    except TypeError:                                    # an old Pillow without those options
        im = ImageGrab.grab(bbox=bbox)
    return im.convert("RGB")


def grab_screen():
    """The whole desktop (all screens) as one picture."""
    from PIL import ImageGrab
    try:
        im = ImageGrab.grab(all_screens=True)
    except TypeError:
        im = ImageGrab.grab()
    return im.convert("RGB")


def default_pointer():
    """A function giving the mouse position in screen coordinates (None where that can't be done)."""
    if not sys.platform.startswith("win"):
        return None
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32

        def pointer():
            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            return pt.x, pt.y
        return pointer
    except Exception:                                    # noqa: BLE001
        return None


def draw_cursor(img, x, y):
    """Draw a mouse arrow with its tip at (x, y) on the picture."""
    d = ImageDraw.Draw(img)
    arrow = [(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12)]
    d.polygon([(x + px, y + py) for px, py in arrow], fill=(255, 255, 255), outline=(0, 0, 0))


# ------------------------------------------------------------------ recording
class Frame:
    """One picture of the recording and how long it is shown (seconds)."""
    __slots__ = ("img", "dur")

    def __init__(self, img, dur):
        self.img, self.dur = img, dur


class Recorder(threading.Thread):
    """Grabs the area bbox = (left, top, right, bottom) `fps` times a second for `seconds` seconds (or until
    stop is set). When the computer can't keep up, frames just arrive later - nothing is sped up or skipped
    in the result, because every frame remembers when it was taken."""

    def __init__(self, bbox, fps=15, seconds=5, scale=1.0, cursor=True, grab=None, pointer=None,
                 clock=time.perf_counter, pointer_scale=(1.0, 1.0)):
        super().__init__(daemon=True)
        self.bbox, self.fps, self.seconds, self.scale, self.cursor = tuple(bbox), fps, seconds, scale, cursor
        self.pointer_scale = pointer_scale               # the mouse position is in scaled units too (see physical_bbox)
        self.grab = grab or grab_region
        self.pointer = pointer if pointer is not None else (default_pointer() if cursor else None)
        self.clock = clock
        self.stop = threading.Event()
        self.shots = []                                  # [(seconds since start, picture)]
        self.elapsed = 0.0
        self.error = None

    def run(self):
        interval = 1.0 / self.fps
        start = self.clock()
        due = start
        try:
            while not self.stop.is_set():
                now = self.clock()
                if now - start >= self.seconds:
                    break
                img = self.grab(self.bbox)
                if self.cursor and self.pointer is not None:
                    try:
                        px, py = self.pointer()
                        px = int(round(px * self.pointer_scale[0])) - self.bbox[0]
                        py = int(round(py * self.pointer_scale[1])) - self.bbox[1]
                        if 0 <= px < img.width and 0 <= py < img.height:
                            draw_cursor(img, px, py)
                    except Exception:                    # noqa: BLE001 - a missing cursor is not worth failing for
                        pass
                if self.scale != 1.0:
                    img = img.resize(scaled_size(img.width, img.height, self.scale), _resample())
                self.shots.append((now - start, img))
                due += interval
                wait = due - self.clock()
                if wait > 0:
                    self.stop.wait(wait)
                else:
                    due = self.clock()                   # behind schedule: carry on from now, don't rush to catch up
        except Exception as exc:                         # noqa: BLE001
            self.error = f"{exc.__class__.__name__}: {exc}"
        self.elapsed = min(self.clock() - start, self.seconds)

    def frames(self):
        return shots_to_frames(self.shots, self.elapsed, 1.0 / self.fps)


def shots_to_frames(shots, elapsed, fallback):
    """[(time, picture)] -> [Frame]: each picture is shown until the next one was taken."""
    out = []
    for i, (t, img) in enumerate(shots):
        if i + 1 < len(shots):
            dur = shots[i + 1][0] - t
        else:
            dur = max(fallback * 0.5, min(elapsed - t, fallback * 2)) if elapsed > t else fallback
        out.append(Frame(img, max(dur, 0.001)))
    return out


# ------------------------------------------------------------------ editing
def total_seconds(frames):
    return sum(f.dur for f in frames)


def frame_start_times(frames):
    out, t = [], 0.0
    for f in frames:
        out.append(t)
        t += f.dur
    return out


def build_plan(frames, start=0, end=None, speed=1.0, max_fps=None, reverse=False, boomerang=False):
    """[(frame index, milliseconds)] - exactly what the GIF will show.
    start / end: first and last frame to use.  speed: 2.0 plays twice as fast.  max_fps: drop frames above this rate.
    reverse: play backwards.  boomerang: forwards, then backwards again."""
    if not frames:
        return []
    n = len(frames)
    end = n - 1 if end is None else end
    start = max(0, min(start, n - 1))
    end = max(start, min(end, n - 1))
    kept = []                                            # [index, seconds]
    gap = (1.0 / max_fps - 1e-6) if max_fps else 0.0
    for i in range(start, end + 1):
        if not kept or kept[-1][1] >= gap:
            kept.append([i, frames[i].dur])
        else:
            kept[-1][1] += frames[i].dur                 # a dropped frame's time goes to the one before it
    seq = [tuple(k) for k in kept]
    if reverse:
        seq.reverse()
    if boomerang and len(seq) > 2:
        seq = seq + seq[-2:0:-1]
    elif boomerang and len(seq) == 2:
        seq = seq + seq[:1]
    plan, carry = [], 0.0
    speed = max(speed, 0.05)
    for idx, sec in seq:
        want = sec / speed * 1000 + carry                # GIF times are whole 10 ms steps: carry the rounding error on
        ms = max(MIN_DELAY_MS, int(round(want / 10.0)) * 10)
        carry = max(-200.0, min(200.0, want - ms))
        plan.append((idx, ms))
    return plan


def plan_seconds(plan):
    return sum(ms for _, ms in plan) / 1000.0


# ------------------------------------------------------------------ writing the GIF
def _sample(items, limit=8):
    """Up to `limit` items spread evenly over the list."""
    if len(items) <= limit:
        return list(items)
    step = (len(items) - 1) / (limit - 1)
    return [items[int(round(i * step))] for i in range(limit)]


def _shared_palette(images, colors):
    """One colour palette for the whole GIF, built from a few frames spread over it (so colours don't flicker)."""
    tiles = []
    for im in images:
        w = min(im.width, 320)
        tiles.append(im.resize((w, max(1, int(im.height * w / im.width))), _resample()))
    sheet = Image.new("RGB", (max(t.width for t in tiles), sum(t.height for t in tiles)))
    y = 0
    for t in tiles:
        sheet.paste(t, (0, y))
        y += t.height
    quant = getattr(Image, "Quantize", Image)
    return sheet.quantize(colors=colors, method=quant.MEDIANCUT)


def encode_gif(frames, plan, target, scale=1.0, colors=256, dither=False, loop=0, progress=None, cancelled=None):
    """Write the plan as a GIF to `target` (a path or a file object). Returns the plan's length in seconds.
    loop: 0 = forever, 1 = play once, n = play n times.  progress(done, total) is called now and then;
    cancelled() can return True to stop (nothing useful is written then; the function returns None)."""
    if not plan:
        raise ValueError("There is nothing to save.")
    first = frames[plan[0][0]].img
    size = scaled_size(first.width, first.height, scale)
    cache = {}

    def prepared(idx):
        if idx not in cache:
            im = frames[idx].img
            cache[idx] = im if im.size == size else im.resize(size, _resample())
        return cache[idx]

    used = sorted({idx for idx, _ in plan})
    palette = _shared_palette([prepared(i) for i in _sample(used)], max(2, min(256, colors)))
    dith = getattr(Image, "Dither", Image)
    mode = dith.FLOYDSTEINBERG if dither else dith.NONE
    total = len(plan)
    stopped = []

    def pictures():
        for n, (idx, _) in enumerate(plan):
            if cancelled is not None and cancelled():
                stopped.append(True)
                return
            if progress is not None:
                progress(n, total)
            yield prepared(idx).quantize(palette=palette, dither=mode)
            if len(cache) > 40 and idx in cache:
                cache.pop(idx, None)                     # keep memory in check on long recordings

    gen = pictures()
    head = next(gen, None)
    if head is None:
        return None                                       # cancelled before the first picture
    options = {"save_all": True, "append_images": gen, "duration": [ms for _, ms in plan],
               "disposal": 1, "optimize": False}
    if loop == 0:
        options["loop"] = 0
    elif loop > 1:
        options["loop"] = loop - 1
    head.save(target, format="GIF", **options)
    if stopped:
        return None
    if progress is not None:
        progress(total, total)
    return plan_seconds(plan)


def encode_to_bytes(*args, **kwargs):
    buf = io.BytesIO()
    result = encode_gif(args[0], args[1], buf, *args[2:], **kwargs)
    return None if result is None else buf.getvalue()
