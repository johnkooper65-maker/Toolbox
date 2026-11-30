"""Camera access (through the ffmpeg that comes with Toolbox) and the picture filters for the Webcam Filters tool.

Nothing here opens a camera on its own: a camera is only touched when open_camera() is called, which the tools only do
after the person has pressed the "Turn camera on" button."""
import re
import subprocess
import sys
import threading
import time
from collections import deque

import numpy as np

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
WIDTH, HEIGHT = 640, 480


class CameraError(Exception):
    pass


def _ffmpeg(ffmpeg=None):
    if ffmpeg:
        return ffmpeg
    from toolbox_app.core import find_ffmpeg
    return find_ffmpeg()


# ------------------------------------------------------------------------------------------------ finding cameras
def parse_dshow_list(text):
    """The camera names in the output of `ffmpeg -list_devices true -f dshow -i dummy` (new and old layouts)."""
    names = []
    old_section = None
    for line in (text or "").splitlines():
        m = re.search(r'"([^"]+)"\s+\(video\)', line)
        if m:
            names.append(m.group(1))
            continue
        if "DirectShow video devices" in line:
            old_section = True
            continue
        if "DirectShow audio devices" in line:
            old_section = False
            continue
        if old_section and "Alternative name" not in line:
            m = re.search(r'\]\s+"([^"]+)"\s*$', line)
            if m:
                names.append(m.group(1))
    out = []
    for n in names:
        if n not in out:
            out.append(n)
    return out


def list_cameras(ffmpeg=None, run=subprocess.run, platform=None):
    """Names of the cameras Windows knows about (just the list: no camera is opened)."""
    if (platform or sys.platform) != "win32":
        raise CameraError("Cameras can only be used on Windows.")
    exe = _ffmpeg(ffmpeg)
    if not exe:
        raise CameraError("The video component (ffmpeg) is missing from this copy of Toolbox.")
    try:
        r = run([exe, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"], capture_output=True,
                text=True, timeout=20, creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        raise CameraError("Toolbox couldn't look for cameras.") from e
    return parse_dshow_list((r.stderr or "") + (r.stdout or ""))


# ------------------------------------------------------------------------------------------------ the live picture
def explain_camera_error(text):
    t = (text or "").lower()
    if "could not run graph" in t or "i/o error" in t or "in use" in t or "busy" in t or "0x80070020" in t:
        return "The camera is being used by another program. Close it there and try again."
    if "access is denied" in t or "permission" in t or "0x80070005" in t:
        return ("Windows isn't letting Toolbox use the camera. Open Settings > Privacy & security > Camera and allow "
                "desktop apps to use it.")
    if "could not find video device" in t or "no such device" in t or "does not exist" in t:
        return "That camera wasn't found. Is it plugged in?"
    return "The camera couldn't be started."


class CameraStream:
    """Frames (RGB, WIDTH x HEIGHT, as bytes) from a camera. `input_args` is only used by tests (a fake picture source)."""

    def __init__(self, name=None, ffmpeg=None, input_args=None, fps=30, width=WIDTH, height=HEIGHT):
        exe = _ffmpeg(ffmpeg)
        if not exe:
            raise CameraError("The video component (ffmpeg) is missing from this copy of Toolbox.")
        self.w, self.h = width, height
        self.frames = deque(maxlen=2)
        self.errors = deque(maxlen=12)
        self.stopping = False
        self.count = 0
        if input_args is None:
            if not name:
                raise CameraError("Pick a camera first.")
            input_args = ["-f", "dshow", "-framerate", str(fps), "-i", f"video={name}"]
        cmd = [exe, "-hide_banner", "-loglevel", "error"] + list(input_args) + \
            ["-vf", f"scale={width}:{height}", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                         creationflags=_NO_WINDOW)
        except OSError as e:
            raise CameraError("The video component (ffmpeg) couldn't be started.") from e
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._read_errors, daemon=True).start()

    def _read(self):
        size = self.w * self.h * 3
        try:
            while not self.stopping:
                buf = self.proc.stdout.read(size)
                if not buf or len(buf) < size:
                    break
                self.frames.append(buf)
                self.count += 1
        except (OSError, ValueError):
            pass

    def _read_errors(self):
        try:
            for line in self.proc.stderr:
                self.errors.append(line.decode("utf-8", errors="replace").strip())
        except (OSError, ValueError):
            pass

    def latest(self):
        try:
            return self.frames.pop()
        except IndexError:
            return None

    @property
    def alive(self):
        return self.proc.poll() is None

    def problem(self):
        return explain_camera_error("\n".join(self.errors))

    def stop(self):
        self.stopping = True
        try:
            self.proc.kill()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=3)
        except Exception:                                        # noqa: BLE001
            pass
        for s in (self.proc.stdout, self.proc.stderr):
            try:
                s.close()
            except Exception:                                    # noqa: BLE001
                pass


def _try_open(name, ffmpeg, input_args, wait, make):
    stream = make(name, ffmpeg=ffmpeg, input_args=input_args)
    end = time.time() + wait
    while time.time() < end:
        if stream.count > 0 or (hasattr(stream, "frames") and len(stream.frames)):
            return stream
        if not stream.alive:
            break
        time.sleep(0.05)
    problem = stream.problem() if hasattr(stream, "problem") else "The camera couldn't be started."
    stream.stop()
    raise CameraError(problem)


def open_camera(name, ffmpeg=None, input_args=None, wait=6.0, factory=None):
    """Start a camera and wait for its first picture. Raises CameraError (with a helpful message) when it won't start.
    Cameras that don't do 30 pictures a second are tried again with their own speed."""
    make = factory or CameraStream
    if input_args is not None or not name:
        return _try_open(name, ffmpeg, input_args, wait, make)
    last = None
    for args in (["-f", "dshow", "-framerate", "30", "-i", f"video={name}"], ["-f", "dshow", "-i", f"video={name}"]):
        try:
            return _try_open(name, ffmpeg, args, wait, make)
        except CameraError as e:
            last = e
            if "another program" in str(e) or "Privacy" in str(e) or "plugged in" in str(e):
                break                                            # a different speed won't help
    raise last


def to_array(frame, w=WIDTH, h=HEIGHT):
    return np.frombuffer(frame, dtype=np.uint8).reshape(h, w, 3)


# ------------------------------------------------------------------------------------------------ filters
class Context:
    """Remembers what the filters need between pictures (lookup tables per picture size, the previous picture)."""

    def __init__(self):
        self.maps = {}
        self.prev = None
        self.tick = 0

    def grid(self, h, w):
        key = ("grid", h, w)
        if key not in self.maps:
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            self.maps[key] = (yy, xx)
        return self.maps[key]


def _lum(a):
    return (a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114)


def _gray3(g):
    g = np.clip(g, 0, 255).astype(np.uint8)
    return np.stack([g, g, g], axis=-1)


def _remap(a, ys, xs):
    h, w = a.shape[:2]
    ys = np.clip(ys, 0, h - 1).astype(np.int32)
    xs = np.clip(xs, 0, w - 1).astype(np.int32)
    return a[ys, xs]


def _normal(a, ctx):
    return a


def _bw(a, ctx):
    return _gray3(_lum(a.astype(np.float32)))


def _sepia(a, ctx):
    g = _lum(a.astype(np.float32))
    return np.clip(np.stack([g * 1.07, g * 0.74, g * 0.43], axis=-1), 0, 255).astype(np.uint8)


def _negative(a, ctx):
    return 255 - a


def _thermal(a, ctx):
    g = _lum(a.astype(np.float32)) / 255.0
    stops = np.array([[0, 0, 0], [40, 0, 120], [200, 0, 60], [255, 140, 0], [255, 255, 80], [255, 255, 255]], np.float32)
    pos = g * (len(stops) - 1)
    i = np.clip(pos.astype(np.int32), 0, len(stops) - 2)
    f = (pos - i)[..., None]
    return (stops[i] * (1 - f) + stops[i + 1] * f).astype(np.uint8)


def _night(a, ctx):
    g = np.clip(_lum(a.astype(np.float32)) * 1.8, 0, 255)
    rng = np.random.default_rng(ctx.tick)
    g = np.clip(g + rng.normal(0, 14, g.shape), 0, 255)
    return np.stack([g * 0.15, g, g * 0.2], axis=-1).astype(np.uint8)


def _mirror_left(a, ctx):                     # left half mirrored onto the right
    h, w = a.shape[:2]
    out = a.copy()
    out[:, w - w // 2:] = a[:, :w // 2][:, ::-1][:, :w // 2]
    return out


def _mirror_right(a, ctx):
    h, w = a.shape[:2]
    out = a.copy()
    out[:, :w // 2] = a[:, w - w // 2:][:, ::-1]
    return out


def _upside(a, ctx):
    return a[::-1]


def _bulge(strength):
    def f(a, ctx):
        h, w = a.shape[:2]
        key = ("bulge", h, w, strength)
        if key not in ctx.maps:
            yy, xx = ctx.grid(h, w)
            cy, cx = h / 2, w / 2
            dy, dx = (yy - cy) / (h / 2), (xx - cx) / (w / 2)
            r = np.sqrt(dx * dx + dy * dy)
            k = np.where(r < 1, np.power(np.maximum(r, 1e-6), strength) / np.maximum(r, 1e-6), 1.0)
            ctx.maps[key] = (cy + dy * k * (h / 2), cx + dx * k * (w / 2))
        ys, xs = ctx.maps[key]
        return _remap(a, ys, xs)
    return f


def _swirl(a, ctx):
    h, w = a.shape[:2]
    key = ("swirl", h, w)
    if key not in ctx.maps:
        yy, xx = ctx.grid(h, w)
        cy, cx = h / 2, w / 2
        dy, dx = yy - cy, xx - cx
        r = np.sqrt(dx * dx + dy * dy)
        rad = min(h, w) / 2
        ang = np.arctan2(dy, dx) + np.where(r < rad, 3.0 * (1 - r / rad) ** 2, 0.0)
        ctx.maps[key] = (cy + np.sin(ang) * r, cx + np.cos(ang) * r)
    ys, xs = ctx.maps[key]
    return _remap(a, ys, xs)


def _ripple(a, ctx):
    h, w = a.shape[:2]
    yy, xx = ctx.grid(h, w)
    t = ctx.tick * 0.25
    return _remap(a, yy + np.sin(xx / 22.0 + t) * 7, xx + np.sin(yy / 18.0 + t * 1.3) * 7)


def _pixelate(a, ctx):
    h, w = a.shape[:2]
    s = 16
    small = a[:h - h % s, :w - w % s].reshape(h // s, s, w // s, s, 3).mean(axis=(1, 3)).astype(np.uint8)
    big = np.repeat(np.repeat(small, s, axis=0), s, axis=1)
    out = a.copy()
    out[:big.shape[0], :big.shape[1]] = big
    return out


def _posterize(a, ctx):
    return ((a // 64) * 64 + 32).astype(np.uint8)


def _pil(a, fn):
    from PIL import Image
    return np.asarray(fn(Image.fromarray(a)).convert("RGB"))


def _blur(a, ctx):
    from PIL import ImageFilter
    return _pil(a, lambda im: im.filter(ImageFilter.GaussianBlur(5)))


def _sharpen(a, ctx):
    from PIL import ImageFilter
    return _pil(a, lambda im: im.filter(ImageFilter.UnsharpMask(radius=3, percent=220, threshold=2)))


def _emboss(a, ctx):
    from PIL import ImageFilter
    return _pil(a, lambda im: im.convert("L").filter(ImageFilter.EMBOSS))


def _edges(a, ctx):
    g = _lum(a.astype(np.float32))
    gx = np.abs(np.diff(g, axis=1, prepend=g[:, :1]))
    gy = np.abs(np.diff(g, axis=0, prepend=g[:1]))
    e = np.clip((gx + gy) * 4, 0, 255)
    return _gray3(255 - e)


def _sketch(a, ctx):
    from PIL import ImageFilter
    g = _lum(a.astype(np.float32))
    inv_blur = np.asarray(_pil(a, lambda im: im.convert("L").filter(ImageFilter.GaussianBlur(8))).copy(), dtype=np.float32)
    if inv_blur.ndim == 3:
        inv_blur = inv_blur[..., 0]
    out = np.clip(g * 255.0 / np.maximum(inv_blur, 1.0), 0, 255)
    return _gray3(out)


def _cartoon(a, ctx):
    p = _posterize(a, ctx).astype(np.float32)
    e = (_edges(a, ctx)[..., 0:1].astype(np.float32) / 255.0)
    e = np.where(e < 0.7, 0.0, 1.0)
    return np.clip(p * e, 0, 255).astype(np.uint8)


def _tint(rgb):
    r, g, b = rgb

    def f(a, ctx):
        l = _lum(a.astype(np.float32))
        return np.clip(np.stack([l * r, l * g, l * b], axis=-1), 0, 255).astype(np.uint8)
    return f


def _kaleido(a, ctx):
    h, w = a.shape[:2]
    q = a[:h // 2, :w // 2]
    top = np.concatenate([q, q[:, ::-1]], axis=1)
    out = np.concatenate([top, top[::-1]], axis=0)
    return out[:h, :w] if out.shape[:2] == (h, w) else np.pad(out, ((0, h - out.shape[0]), (0, w - out.shape[1]), (0, 0)), mode="edge")


def _matrix(a, ctx):
    g = _lum(a.astype(np.float32))
    h, w = g.shape
    rng = np.random.default_rng(ctx.tick // 3)
    cols = rng.random(w // 10 + 1)
    yy = (np.arange(h)[:, None] / h)
    rain = np.clip(1 - ((yy + ctx.tick * 0.02 + np.repeat(cols, 10)[None, :w]) % 1.0) * 1.6, 0, 1)
    lit = np.clip(g / 255.0 * 0.8 + rain * 0.6, 0, 1) * 255
    return np.stack([lit * 0.1, lit, lit * 0.15], axis=-1).astype(np.uint8)


def _old_film(a, ctx):
    s = _sepia(a, ctx).astype(np.float32)
    h, w = s.shape[:2]
    rng = np.random.default_rng(ctx.tick)
    s += rng.normal(0, 10, (h, w, 1))
    yy, xx = ctx.grid(h, w)
    v = 1 - 0.55 * (((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    s *= np.clip(v, 0.2, 1)[..., None]
    if rng.random() < 0.25:
        x = int(rng.integers(0, w))
        s[:, x:x + 1] = 235
    return np.clip(s, 0, 255).astype(np.uint8)


def _trails(a, ctx):
    p = ctx.prev if ctx.prev is not None and ctx.prev.shape == a.shape else a
    out = (a.astype(np.float32) * 0.35 + p.astype(np.float32) * 0.65).astype(np.uint8)
    ctx.prev = out
    return out


def _rainbow(a, ctx):
    h, w = a.shape[:2]
    yy, xx = ctx.grid(h, w)
    ph = (xx / w * 6.28 + ctx.tick * 0.1)
    shift = np.stack([np.sin(ph) * 60, np.sin(ph + 2.09) * 60, np.sin(ph + 4.19) * 60], axis=-1)
    return np.clip(a.astype(np.float32) * 0.7 + 90 + shift, 0, 255).astype(np.uint8)


def _stretch(a, ctx):
    h, w = a.shape[:2]
    yy, xx = ctx.grid(h, w)
    dx = (xx - w / 2) / (w / 2)
    return _remap(a, yy, w / 2 + np.sign(dx) * (np.abs(dx) ** 1.7) * (w / 2))


def _vhs(a, ctx):
    h, w = a.shape[:2]
    out = a.copy()
    out[:, 3:, 0] = a[:, :-3, 0]
    out[:, :-3, 2] = a[:, 3:, 2]
    rng = np.random.default_rng(ctx.tick)
    for _ in range(3):
        y = int(rng.integers(0, h - 6))
        out[y:y + 3] = np.roll(out[y:y + 3], int(rng.integers(-20, 20)), axis=1)
    out[::2] = (out[::2] * 0.88).astype(np.uint8)
    return out


FILTERS = (("normal", "Normal", _normal), ("bw", "Black & white", _bw), ("sepia", "Sepia", _sepia),
           ("negative", "Negative", _negative), ("thermal", "Thermal", _thermal), ("night", "Night vision", _night),
           ("sketch", "Pencil sketch", _sketch), ("cartoon", "Cartoon", _cartoon), ("emboss", "Emboss", _emboss),
           ("edges", "Outlines", _edges), ("posterize", "Posterize", _posterize), ("pixelate", "Pixelate", _pixelate),
           ("blur", "Soft blur", _blur), ("sharpen", "Sharpen", _sharpen), ("bulge", "Fat face", _bulge(0.55)),
           ("pinch", "Tiny face", _bulge(1.8)), ("swirl", "Swirl", _swirl), ("ripple", "Ripple", _ripple),
           ("stretch", "Stretch", _stretch), ("mirror_l", "Mirror (left)", _mirror_left),
           ("mirror_r", "Mirror (right)", _mirror_right), ("kaleido", "Kaleidoscope", _kaleido),
           ("upside", "Upside down", _upside), ("red", "Red tint", _tint((1.2, 0.35, 0.35))),
           ("green", "Green tint", _tint((0.4, 1.15, 0.45))), ("blue", "Blue tint", _tint((0.4, 0.6, 1.25))),
           ("matrix", "Matrix", _matrix), ("film", "Old film", _old_film), ("vhs", "VHS tape", _vhs),
           ("trails", "Ghost trails", _trails), ("rainbow", "Rainbow", _rainbow))
FILTER_IDS = tuple(f[0] for f in FILTERS)
_BY_ID = {f[0]: f[2] for f in FILTERS}


def adjust(a, brightness=0, contrast=1.0, saturation=1.0):
    """brightness -100..100, contrast 0.2..3, saturation 0..3 (the classic webcam software sliders)."""
    if brightness == 0 and abs(contrast - 1) < 1e-3 and abs(saturation - 1) < 1e-3:
        return a
    f = a.astype(np.float32)
    if abs(saturation - 1) > 1e-3:
        g = _lum(f)[..., None]
        f = g + (f - g) * saturation
    f = (f - 128.0) * contrast + 128.0 + brightness * 1.5
    return np.clip(f, 0, 255).astype(np.uint8)


def apply_filter(fid, a, ctx):
    """Run filter `fid` on the picture `a` (H x W x 3 uint8). Always returns a picture of the same size."""
    fn = _BY_ID.get(fid, _normal)
    out = fn(a, ctx)
    if out.shape != a.shape or out.dtype != np.uint8:
        out = np.clip(out, 0, 255).astype(np.uint8)
        if out.shape != a.shape:
            raise CameraError(f"The {fid} filter changed the picture size.")
    return np.ascontiguousarray(out)


def process(a, fid, ctx, brightness=0, contrast=1.0, saturation=1.0, mirror=False):
    ctx.tick += 1
    out = apply_filter(fid, a, ctx)
    out = adjust(out, brightness, contrast, saturation)
    if mirror:
        out = out[:, ::-1]
    return np.ascontiguousarray(out)


# ------------------------------------------------------------------------------------------------ other programs
OBS_URL = "https://obsproject.com"
VIRTUAL_NAME = "OBS Virtual Camera"
SHARE_HELP = (
    "To use the filtered picture in Discord, Zoom, Teams, Google Meet, OBS and so on:\n"
    "1. Install OBS Studio (free, obsproject.com). It brings the \"OBS Virtual Camera\" with it. You never have to "
    "open OBS, and it must not be sending its own virtual camera at the same time.\n"
    "2. Turn the camera on here, then tick \"Send to other programs\".\n"
    "3. In Discord (User Settings > Voice & Video), Zoom, Teams... choose \"OBS Virtual Camera\" as the camera.\n"
    "The other programs see the picture with your effect. The picture is not mirrored for them, so writing reads "
    "correctly. Untick the box (or leave this tool) to stop sharing.")


def explain_virtual_error(text):
    """Turn what the virtual camera library said into something a person can act on."""
    low = (text or "").lower()
    if "no module" in low or "not installed" in low or "import" in low:
        return ("The part that sends the picture to other programs (pyvirtualcam) is missing from this copy of "
                "Toolbox. Reinstalling Toolbox should bring it back.")
    if "in use" in low or "already" in low or "busy" in low:
        return ("The virtual camera is busy. Stop \"Start Virtual Camera\" in OBS (or close the program that "
                "is using it) and try again.")
    return ("No virtual camera was found. Install OBS Studio (free, from " + OBS_URL + "), then try again: it "
            "brings the \"OBS Virtual Camera\" that Discord, Zoom and the others can pick as their camera. "
            "You don't need to keep OBS open.")


class VirtualCamera:
    """Sends pictures to a virtual camera (the \"OBS Virtual Camera\") so other programs can use them as a webcam.
    `module` is only given by tests: a stand-in for pyvirtualcam."""

    def __init__(self, width=WIDTH, height=HEIGHT, fps=30, module=None):
        if module is None:
            try:
                import pyvirtualcam as module
            except Exception as e:                               # noqa: BLE001
                raise CameraError(explain_virtual_error("no module: " + str(e))) from e
        self.w, self.h = int(width), int(height)
        self.frames_sent = 0
        try:
            fmt = getattr(getattr(module, "PixelFormat", None), "RGB", None)
            kw = {"fmt": fmt} if fmt is not None else {}
            self.cam = module.Camera(width=self.w, height=self.h, fps=fps, **kw)
        except CameraError:
            raise
        except Exception as e:                                   # noqa: BLE001
            raise CameraError(explain_virtual_error(str(e))) from e

    @property
    def device(self):
        return str(getattr(self.cam, "device", VIRTUAL_NAME) or VIRTUAL_NAME)

    def send(self, arr, mirrored=False):
        """Send one picture (H x W x 3 uint8). `mirrored` pictures are flipped back so text isn't backwards."""
        a = np.asarray(arr)
        if mirrored:
            a = a[:, ::-1]
        if a.shape != (self.h, self.w, 3):
            from PIL import Image
            a = np.asarray(Image.fromarray(np.ascontiguousarray(a)).resize((self.w, self.h)))
        try:
            self.cam.send(np.ascontiguousarray(a, dtype=np.uint8))
        except Exception as e:                                   # noqa: BLE001
            raise CameraError("The virtual camera stopped working (" + str(e)[:80] + ").") from e
        self.frames_sent += 1

    def close(self):
        cam, self.cam = getattr(self, "cam", None), None
        if cam is not None:
            try:
                cam.close()
            except Exception:                                    # noqa: BLE001
                pass
