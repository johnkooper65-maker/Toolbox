"""Extend canvas: make a picture bigger and let an AI imagine what the new edges might look like (Paint > Extend canvas).

The AI is LaMa ("big-lama", Apache 2.0, in the ONNX version of Carve/LaMa-ONNX): a network that fills in missing parts of a picture, trained on
photos, rooms, streets and landscapes. It continues what is there - sky, grass, walls, water, floors, textures and the edges of things - but it
cannot invent new objects or people. It is downloaded once (about 200 MB) and runs on this PC; the picture never leaves it. Without it (or without
`onnxruntime`) there is a "quick" version that continues the edges with mirrored, softened and grained copies, which works on smooth backgrounds.

The network works on 512 x 512 pictures: the whole canvas is shrunk to that size, the new parts are filled in, and only the NEW parts are brought back
to the real size (your own pixels are never touched, apart from a very thin blend along the seam). Big extensions are done in steps so the AI always has
enough picture around the part it fills in. No windows in here, so the tests can use a pretend network."""
import math
import random
import time
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageFilter

from toolbox_app.core import DATA_DIR, Cancelled

MODEL_URL = "https://huggingface.co/Carve/LaMa-ONNX/resolve/main/lama_fp32.onnx"
MODEL_FILE = "lama_fp32.onnx"
MODEL_MIN_BYTES = 100_000_000
MODEL_APPROX_MB = 208
ENGINE_ROOT = DATA_DIR / "engines" / "extend"
SIZE = 512
MAX_SIDE = 8000                    # the new canvas may not be larger than this on either side
MAX_PIXELS = 36_000_000
MAX_STEP = 0.5                     # each AI pass adds at most half of the current picture to a side
_SESSIONS = {}

RATIOS = (("Wide 16:9", (16, 9)), ("Ultrawide 21:9", (21, 9)), ("Classic 4:3", (4, 3)), ("Square 1:1", (1, 1)), ("Portrait 3:4", (3, 4)),
          ("Tall 9:16", (9, 16)))


class ExtendError(Exception):
    """A problem worth showing to the person as it is written."""


# ------------------------------------------------------------------ the model
def model_path(root=None):
    return Path(root or ENGINE_ROOT) / MODEL_FILE


def installed(root=None):
    p = model_path(root)
    return p.is_file() and p.stat().st_size >= MODEL_MIN_BYTES


def runtime_problem():
    try:
        import onnxruntime  # noqa: F401
    except Exception:                                   # noqa: BLE001
        return ("This build of Toolbox doesn't include the part that runs the AI (onnxruntime). A Toolbox built from this version has it; "
                "until then the quick version still works.")
    return ""


def install_model(progress=None, cancel=None, root=None, session=None, url=None):
    """Download the AI. progress(done_bytes, total_bytes or 0). Checked for size and that it can really be loaded before it is kept."""
    root = Path(root or ENGINE_ROOT)
    root.mkdir(parents=True, exist_ok=True)
    part, dst = root / (MODEL_FILE + ".part"), root / MODEL_FILE
    try:
        try:
            r = (session or requests).get(url or MODEL_URL, stream=True, timeout=30)
            r.raise_for_status()
            total = int(r.headers.get("content-length") or 0)
        except requests.RequestException as exc:
            raise ExtendError(f"Couldn't download the AI ({exc.__class__.__name__}). Check your internet connection and try again.") from exc
        done = 0
        with open(part, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
        if done < MODEL_MIN_BYTES or (total and done != total):
            raise ExtendError("The download is incomplete or damaged, so it was not used. Try again.")
        part.replace(dst)
        _SESSIONS.pop(str(dst), None)
        return dst
    finally:
        if part.exists():
            try:
                part.unlink()
            except OSError:
                pass


def remove_model(root=None):
    p = model_path(root)
    _SESSIONS.pop(str(p), None)
    try:
        p.unlink()
        return True
    except OSError:
        return False


def load_session(root=None):
    why = runtime_problem()
    if why:
        raise ExtendError(why)
    if not installed(root):
        raise ExtendError("The AI isn't downloaded yet.")
    path = str(model_path(root))
    if path not in _SESSIONS:
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        try:
            _SESSIONS[path] = ort.InferenceSession(path, sess_options=opts, providers=["CPUExecutionProvider"])
        except Exception as exc:                        # noqa: BLE001
            raise ExtendError("The AI file couldn't be loaded. Delete it (Remove the AI) and download it again.") from exc
    return _SESSIONS[path]


# ------------------------------------------------------------------ where to grow
def check_extension(size, ext):
    """(new_w, new_h, left, top) for growing `size` by ext = (left, top, right, bottom) pixels. Raises ExtendError when it makes no sense."""
    w, h = size
    left, top, right, bottom = (int(round(v)) for v in ext)
    if min(left, top, right, bottom) < 0:
        raise ExtendError("The picture can only grow, not shrink: use the Crop in Paint to cut it down.")
    if not (left or top or right or bottom):
        raise ExtendError("Choose where the picture should grow first: drag one of its edges, or pick a shape.")
    nw, nh = w + left + right, h + top + bottom
    if nw > MAX_SIDE or nh > MAX_SIDE or nw * nh > MAX_PIXELS:
        raise ExtendError("That would be too big (up to %d pixels on a side and %d million in all). Grow it a little less." % (MAX_SIDE, MAX_PIXELS // 1_000_000))
    return nw, nh, left, top


def ratio_extension(size, ratio, anchor=(0.5, 0.5)):
    """How much to add on each side so that the picture gets the shape `ratio` = (w, h), keeping the picture at `anchor` (0..1 across, 0..1 down)
    of the new canvas: (0.5, 0.5) = in the middle, (0, 0.5) = on the left edge (all the new room is on the right)."""
    w, h = size
    rw, rh = ratio
    if w * rh >= h * rw:                         # the picture is wider than the shape: grow the height
        nw, nh = w, math.ceil(w * rh / rw)
    else:
        nw, nh = math.ceil(h * rw / rh), h
    extra_x, extra_y = nw - w, nh - h
    ax, ay = min(1.0, max(0.0, anchor[0])), min(1.0, max(0.0, anchor[1]))
    left, top = round(extra_x * ax), round(extra_y * ay)
    return left, top, extra_x - left, extra_y - top


def grow_all(size, fraction):
    """The same share of the picture on every side: grow_all((1000, 600), 0.1) = 100 px left/right and 60 px top/bottom."""
    w, h = size
    return round(w * fraction), round(h * fraction), round(w * fraction), round(h * fraction)


def plan_steps(size, ext, max_step=MAX_STEP):
    """Split a big growth into passes: [(left, top, right, bottom), ...] that add up to `ext`, none adding more than `max_step` of the current size
    to one side, so every pass has plenty of real picture next to what it imagines."""
    w, h = size
    rest = list(int(round(v)) for v in ext)
    passes = []
    while any(rest) and len(passes) < 12:
        cw = w + sum(p[0] + p[2] for p in passes)
        ch = h + sum(p[1] + p[3] for p in passes)
        caps = (int(cw * max_step), int(ch * max_step), int(cw * max_step), int(ch * max_step))
        step = tuple(min(r, max(c, 1)) for r, c in zip(rest, caps))
        passes.append(step)
        rest = [r - s for r, s in zip(rest, step)]
    if any(rest):                                     # (cannot happen for sane sizes: the last pass takes what is left)
        passes[-1] = tuple(p + r for p, r in zip(passes[-1], rest))
    return passes


# ------------------------------------------------------------------ filling
def _canvas(img, ext):
    """(RGB array of the new canvas with the picture in place and the new part still empty, mask True where new, alpha array of the picture or None)."""
    w, h = img.size
    nw, nh, left, top = check_extension(img.size, ext)
    rgba = img.convert("RGBA")
    arr = np.asarray(rgba)
    canvas = np.zeros((nh, nw, 4), np.uint8)
    canvas[top:top + h, left:left + w] = arr
    mask = np.ones((nh, nw), bool)
    mask[top:top + h, left:left + w] = False
    return canvas, mask, (left, top, w, h)

# What kind of picture is being grown. The AI is the same for all of them; the profile changes what is done around it.
#   max_step     how much of the picture one pass may add to a side (smaller = the AI sees more real picture next to what it imagines)
#   window       work on the strip of the picture next to the new part instead of the whole canvas, so the 512 x 512 the AI sees has more detail
#   start        what the new part is filled with before the AI looks at it (a different one for each version)
#   grain        how much of the picture's own fine noise the new part gets (0 = none, cartoons have none)
#   match        pull the new part's colours and brightness towards the picture's edge
#   sharpen      make the new part as sharp as the picture is
#   flat         clean the new part into flat areas and snap it to the colours the picture really uses (cartoons)
#   feather      pixels of blending along the seam (1 = a crisp seam)
#   detail       how much real fine detail from the picture itself the new part gets (0 = none; real_detail below)
PROFILES = {
    "auto": {"label": "General  (a bit of everything)", "max_step": MAX_STEP, "window": False, "start": ("mirror", "edge", "mean"), "grain": 1.0,
             "match": False, "sharpen": False, "flat": False, "feather": None, "detail": 0.85,
             "note": "Works for most pictures. The new edges get real detail from your own picture."},
    "photo": {"label": "Real photo", "max_step": 0.3, "window": True, "start": ("mirror", "mean", "edge"), "grain": 1.25,
              "match": True, "sharpen": False, "flat": False, "feather": None, "detail": 1.0,
              "note": "For camera photos: the new edges copy the grain, texture and colour of your photo."},
    "anime": {"label": "Anime / cartoon / drawing", "max_step": 0.4, "window": True, "start": ("edge", "mean", "mirror"), "grain": 0.0,
              "match": False, "sharpen": False, "flat": True, "feather": 1, "detail": 0.0,
              "note": "For drawings: flat colours, no grain, a crisp seam, only your picture's colours."},
}
PROFILE_ORDER = ("auto", "photo", "anime")


def profile_of(name):
    """The settings of a profile (an unknown name means "auto")."""
    return PROFILES.get(name) or PROFILES["auto"]


def mirror_fill(canvas, box, mode="mirror"):
    """The new part filled with something plausible to start from: mirrored copies of the edge ("mirror"), the stretched last row/column ("edge"),
    or the average colour of the nearest edge ("mean")."""
    left, top, w, h = box
    nh, nw = canvas.shape[:2]
    src = canvas[top:top + h, left:left + w, :3]
    pad = ((top, nh - top - h), (left, nw - left - w), (0, 0))
    if mode == "edge":
        out = np.pad(src, pad, mode="edge")
    elif mode == "mean":
        out = np.pad(src, pad, mode="mean", stat_length=int(max(2, min(40, min(h, w) // 8))))
    else:
        out = np.pad(src, pad, mode="symmetric") if (top <= h and nh - top - h <= h and left <= w and nw - left - w <= w) else _mirror_big(src, pad)
    return out


def _mirror_big(src, pad):
    """symmetric padding that also works when the new part is wider than the picture (np.pad does it in steps)."""
    out = src
    for axis, (a, b) in enumerate(pad[:2]):
        out = np.pad(out, [(a, b) if i == axis else (0, 0) for i in range(3)], mode="symmetric")
    return out


def _gauss(img, radius):
    return img.filter(ImageFilter.GaussianBlur(radius))


def quick_fill(canvas, mask, box, rng, variant=0, profile="auto", grain=True):
    """The offline version: mirrored edge, softer and softer the farther it gets from the picture, with grain like the picture's own."""
    left, top, w, h = box
    nh, nw = canvas.shape[:2]
    prof = profile_of(profile)
    if prof["flat"]:
        base = mirror_fill(canvas, box, "edge" if variant % 3 != 2 else "mean")      # a drawing goes on in flat colour, not in mirrored lines
    else:
        base = mirror_fill(canvas, box, "mirror" if variant % 3 != 2 else "edge")
    img = Image.fromarray(base.astype(np.uint8), "RGB")
    soft = _gauss(img, max(2.0, min(nw, nh) / 28))
    soft2 = _gauss(img, max(6.0, min(nw, nh) / 8))
    # distance from the picture (in pixels) decides how soft it is
    ys, xs = np.mgrid[0:nh, 0:nw]
    dx = np.maximum(np.maximum(left - xs, xs - (left + w - 1)), 0)
    dy = np.maximum(np.maximum(top - ys, ys - (top + h - 1)), 0)
    dist = np.hypot(dx, dy).astype(np.float32)
    reach = max(24.0, min(w, h) * (0.45, 0.2, 0.06)[variant % 3])        # versions 2 and 3 go soft sooner
    t1 = np.clip(dist / reach, 0, 1)[..., None]
    a, b, c = np.asarray(img, np.float32), np.asarray(soft, np.float32), np.asarray(soft2, np.float32)
    out = a * (1 - t1) + b * t1
    t2 = np.clip((dist - reach) / (reach * 2), 0, 1)[..., None]
    out = out * (1 - t2) + c * t2
    if prof["grain"] and grain:
        out = out + prof["grain"] * _grain(canvas[top:top + h, left:left + w, :3], out.shape, rng)
    return np.clip(out, 0, 255).astype(np.uint8)


def _grain(src, shape, rng):
    """Noise like the picture's own fine detail (so the new part isn't suspiciously smooth)."""
    s = src[::2, ::2].astype(np.float32)
    if s.shape[0] < 3 or s.shape[1] < 3:
        return 0.0
    hp = s[1:-1, 1:-1] - (s[:-2, 1:-1] + s[2:, 1:-1] + s[1:-1, :-2] + s[1:-1, 2:]) / 4
    sigma = float(min(7.0, max(0.0, hp.std() * 0.55)))
    gen = np.random.default_rng(rng.randrange(1 << 30))
    return gen.normal(0.0, sigma, shape).astype(np.float32) if sigma > 0.3 else 0.0


def _ai_inputs(session):
    names = [i.name for i in session.get_inputs()]
    img = next((n for n in names if "image" in n.lower() or n.lower() in ("img", "input")), names[0])
    msk = next((n for n in names if "mask" in n.lower()), names[-1] if len(names) > 1 else None)
    return img, msk


def ai_fill(session, canvas, mask, box, variant=0, profile="auto"):
    """Ask the network to fill the new part: the whole canvas goes in at 512 x 512, the filled picture comes out; returns a full-size RGB array of just
    what the network made (only the new part of it is used)."""
    nh, nw = canvas.shape[:2]
    scale = SIZE / float(max(nw, nh))
    sw, sh = max(8, round(nw * scale)), max(8, round(nh * scale))
    start = mirror_fill(canvas, box, profile_of(profile)["start"][variant % 3])
    base = Image.fromarray(start.astype(np.uint8), "RGB").resize((sw, sh), Image.LANCZOS)
    m = Image.fromarray((mask * 255).astype(np.uint8), "L").resize((sw, sh), Image.NEAREST)
    arr = np.zeros((SIZE, SIZE, 3), np.float32)
    marr = np.ones((SIZE, SIZE), np.float32)                      # what lies outside the canvas counts as missing too
    arr[:sh, :sw] = np.asarray(base, np.float32) / 255.0
    marr[:sh, :sw] = (np.asarray(m) > 127).astype(np.float32)
    if variant % 3 == 1:
        arr = arr * (marr[..., None] < 0.5) + (arr.mean() * (marr[..., None] >= 0.5))
    img_name, mask_name = _ai_inputs(session)
    feed = {img_name: arr.transpose(2, 0, 1)[None].astype(np.float32)}
    if mask_name is not None:
        feed[mask_name] = marr[None, None].astype(np.float32)
    try:
        out = session.run(None, feed)[0]
    except Exception as exc:                                       # noqa: BLE001
        raise ExtendError("The AI could not process this picture (%s)." % exc.__class__.__name__) from exc
    out = np.asarray(out)[0]
    if out.ndim == 3 and out.shape[0] in (1, 3):
        out = out.transpose(1, 2, 0)
    if out.shape[-1] == 1:
        out = np.repeat(out, 3, axis=-1)
    if float(np.nanmax(out)) <= 1.5:                               # 0..1 instead of 0..255
        out = out * 255.0
    out = np.clip(np.nan_to_num(out), 0, 255).astype(np.uint8)[:sh, :sw]
    big = Image.fromarray(out, "RGB").resize((nw, nh), Image.BICUBIC)
    return np.asarray(big)


# ------------------------------------------------------------------ colour match and real detail (V36.3)
# What the network makes is smooth, a little washed out and "smeared" far from the picture. Two things fix most of it, and neither needs a bigger AI:
#  1. harmonize: along every side the colour of what the AI made is pulled to the colour of the picture's own edge, softly fading out with distance.
#     No haze, no frame around the picture.
#  2. real_detail: the fine detail (grain, twigs, ripples, bricks, clouds) of the NEW part is taken from the picture itself: every little square of the
#     new part gets the fine detail of the square of the real picture that looks most like it (colour and shape), the AI only decides colours and shapes.
def _side_views(cur, known, side):
    """The canvas turned so that `side` is the LEFT one (views: writing into them writes into the canvas)."""
    if side == "left":
        return cur, known
    if side == "right":
        return cur[:, ::-1], known[:, ::-1]
    if side == "top":
        return cur.transpose(1, 0, 2), known.T
    return cur.transpose(1, 0, 2)[:, ::-1], known.T[:, ::-1]


def _gauss_f(arr, sigma):
    """A Gaussian blur of a float array (h, w) or (h, w, c), separable, edges repeated."""
    if sigma <= 0.05:
        return arr.astype(np.float32)
    r = max(1, int(math.ceil(sigma * 3)))
    x = np.arange(-r, r + 1, dtype=np.float32)
    k = np.exp(-(x * x) / (2.0 * sigma * sigma))
    k /= k.sum()
    out = arr.astype(np.float32)
    for axis in (0, 1):
        pad = [(0, 0)] * out.ndim
        pad[axis] = (r, r)
        padded = np.pad(out, pad, mode="edge")
        n = out.shape[axis]
        acc = np.zeros_like(out)
        for i, wgt in enumerate(k):
            sl = [slice(None)] * out.ndim
            sl[axis] = slice(i, i + n)
            acc += wgt * padded[tuple(sl)]
        out = acc
    return out


def harmonize(gen, canvas, mask, box, strength=1.0):
    """gen (float32 RGB canvas: real pixels + what the AI made): pull the new part's colour towards the picture's edge, fading out over the new part."""
    left, top, w, h = box
    nh, nw = mask.shape
    real = canvas[..., :3].astype(np.float32)
    band = 6
    corr = np.zeros((nh, nw, 3), np.float32)
    wsum = np.zeros((nh, nw, 1), np.float32)
    sig = max(6.0, min(nw, nh) / 60.0)                               # smooth along the edge so one odd pixel row does not matter
    sides = (("left", left), ("right", nw - left - w), ("top", top), ("bottom", nh - top - h))
    for side, ext in sides:
        if ext <= 0:
            continue
        rv, mv = _side_views(real, ~mask, side)
        gv, _ = _side_views(gen, ~mask, side)
        hv, wv = mv.shape
        x_in = ext                                                    # in this side's view the picture starts at column x_in
        a, b = (top, top + h) if side in ("left", "right") else (left, left + w)
        if b <= a or x_in + band > wv:
            continue
        # the colour difference along the edge (only where the picture has solid pixels next to it)
        r_edge = rv[a:b, x_in:x_in + band].mean(axis=1)
        g_edge = gv[a:b, max(0, x_in - band):x_in].mean(axis=1)
        d1 = _gauss_f((r_edge - g_edge)[None, :, :], sig)[0] if b - a > 4 else (r_edge - g_edge)
        # push it sideways too (the corners) and outwards, fading
        lam = max(48.0, 0.7 * ext)
        full = np.pad(d1, ((a, hv - b), (0, 0)), mode="edge")
        # fade along the edge past the ends of the picture (the corners get less)
        idx = np.arange(hv, dtype=np.float32)
        far = np.maximum(np.maximum(a - idx, idx - (b - 1)), 0)
        full = full * np.exp(-far / float(lam))[:, None]
        dist = np.arange(wv, dtype=np.float32)
        decay = np.where(dist < x_in, np.exp(-(x_in - dist - 0.5) / float(lam)), 0.0).astype(np.float32)
        ext_map = full[:, None, :] * decay[None, :, None]
        wmap = (np.exp(-far / float(lam))[:, None] * decay[None, :])[..., None]
        cv_, _ = _side_views(corr, ~mask, side)
        wv_, _ = _side_views(wsum, ~mask, side)
        cv_ += ext_map
        wv_ += wmap
    fix = corr / np.maximum(wsum, 1.0)
    out = gen.astype(np.float32).copy()
    out[mask] = out[mask] + strength * fix[mask]
    return np.clip(out, 0, 255)


DETAIL_PATCH = 16
FEATURE_GRID = 4
DETAIL_MAX_PIXELS = 10_000_000      # bigger canvases keep the grain of before (the detail needs a lot of memory)
HARMONIZE_MAX_PIXELS = 20_000_000


def _patch_features(low, ys, xs, p, grid):
    """Average colour of a grid x grid raster of every p x p patch at the corners (ys[i], xs[i]): (n, grid*grid*3)."""
    g = p // grid
    # integral image so every cell mean is O(1)
    integ = np.zeros((low.shape[0] + 1, low.shape[1] + 1, 3), np.float64)
    integ[1:, 1:] = low.cumsum(0).cumsum(1)
    feats = []
    for gy in range(grid):
        for gx in range(grid):
            y0, x0 = ys + gy * g, xs + gx * g
            y1, x1 = y0 + g, x0 + g
            cell = (integ[y1, x1] - integ[y0, x1] - integ[y1, x0] + integ[y0, x0]) / float(g * g)
            feats.append(cell)
    return np.concatenate(feats, axis=1).astype(np.float32)


def real_detail(gen, canvas, mask, box, rng, amount=1.0, progress=None):
    """gen (float32 RGB canvas): the fine detail of the new part replaced by detail taken from the picture itself. Returns a new float32 canvas."""
    nh, nw = mask.shape
    left, top, w, h = box
    P, G = DETAIL_PATCH, FEATURE_GRID
    sigma = float(min(5.0, max(1.6, max(nw, nh) / 700.0)))
    real = canvas[..., :3].astype(np.float32)
    mix = np.where(mask[..., None], gen, real).astype(np.float32)
    low = _gauss_f(mix, sigma)
    high_real = real - _gauss_f(real, sigma)                         # the picture's own fine detail
    # far from the picture the network's own streaks and smears are smoothed away too (the real detail then takes their place)
    ys_, xs_ = np.mgrid[0:nh, 0:nw]
    dist = np.hypot(np.maximum(np.maximum(left - xs_, xs_ - (left + w - 1)), 0), np.maximum(np.maximum(top - ys_, ys_ - (top + h - 1)), 0)).astype(np.float32)
    far = np.clip(dist / max(64.0, 0.35 * min(nw, nh)), 0.0, 1.0)[..., None]
    low = low * (1 - far) + _gauss_f(mix, sigma * 3.0) * far
    # candidates: patches fully inside the picture (stride half a patch; a lot of pictures: thinned out)
    if w < P * 2 or h < P * 2:
        return gen
    step = max(P // 2, int(math.ceil(math.sqrt((w // (P // 2)) * (h // (P // 2)) / 24000.0)) * (P // 2)))
    cy = np.arange(top, top + h - P + 1, step)
    cx = np.arange(left, left + w - P + 1, step)
    cyy, cxx = np.meshgrid(cy, cx, indexing="ij")
    cyy, cxx = cyy.ravel(), cxx.ravel()
    cfeat = _patch_features(_gauss_f(real, sigma), cyy, cxx, P, G)
    # queries: patches (stride P/2) that touch the new part
    qy = np.arange(0, nh - P + 1 + (P // 2), P // 2)
    qx = np.arange(0, nw - P + 1 + (P // 2), P // 2)
    qy = np.minimum(qy, nh - P)
    qx = np.minimum(qx, nw - P)
    qyy, qxx = np.meshgrid(np.unique(qy), np.unique(qx), indexing="ij")
    qyy, qxx = qyy.ravel(), qxx.ravel()
    im = np.zeros((nh + 1, nw + 1), np.int32)
    im[1:, 1:] = mask.astype(np.int32).cumsum(0).cumsum(1)
    cnt = im[qyy + P, qxx + P] - im[qyy, qxx + P] - im[qyy + P, qxx] + im[qyy, qxx]
    keep = cnt > 0
    qyy, qxx = qyy[keep], qxx[keep]
    if len(qyy) == 0 or len(cyy) == 0:
        return gen
    qfeat = _patch_features(low, qyy, qxx, P, G)
    # nearest candidates (squared distance of the cell colours), in chunks; a random one of the best few so a texture does not repeat in lines
    best = np.zeros(len(qyy), np.int64)
    c2 = (cfeat * cfeat).sum(1)
    gen_rng = np.random.default_rng(rng.randrange(1 << 30))
    chunk = 1500
    for i in range(0, len(qyy), chunk):
        q = qfeat[i:i + chunk]
        d = (q * q).sum(1)[:, None] - 2.0 * (q @ cfeat.T) + c2[None, :]
        k = min(4, d.shape[1])
        part = np.argpartition(d, k - 1, axis=1)[:, :k]
        pick = gen_rng.integers(0, k, size=len(q))
        best[i:i + chunk] = part[np.arange(len(q)), pick]
        if progress:
            progress(min(len(qyy), i + chunk), len(qyy))
    # put the details down, Hann-weighted; sqrt(sum of squared weights) keeps the strength of the detail the same where patches overlap
    win1 = np.hanning(P + 2)[1:-1].astype(np.float32)
    win = (win1[:, None] * win1[None, :])[..., None]
    acc = np.zeros((nh, nw, 3), np.float32)
    w1 = np.zeros((nh, nw, 1), np.float32)
    w2 = np.zeros((nh, nw, 1), np.float32)
    for j in range(len(qyy)):
        y, x = qyy[j], qxx[j]
        sy, sx = cyy[best[j]], cxx[best[j]]
        acc[y:y + P, x:x + P] += high_real[sy:sy + P, sx:sx + P] * win
        w1[y:y + P, x:x + P] += win
        w2[y:y + P, x:x + P] += win * win
    detail = acc / np.maximum(np.sqrt(w2), 1e-3)
    detail[w1[..., 0] < 0.05] = 0
    out = gen.astype(np.float32).copy()
    new = low + amount * detail
    out[mask] = new[mask]
    return np.clip(out, 0, 255)


def window_of(canvas_shape, ext, box):
    """(x0, y0, x1, y1) of the part of the canvas the AI should look at: the new parts and the real picture within a few widths of them. The whole
    canvas when that would not be much smaller."""
    nh, nw = canvas_shape[:2]
    left, top, w, h = box
    el, et = left, top
    er, eb = nw - left - w, nh - top - h
    ctx = int(2 * max(el, er, et, eb)) + 48

    def span(lo_ext, hi_ext, lo_edge, size, total):
        if lo_ext > 0 and hi_ext > 0:
            return 0, total
        if lo_ext > 0:
            return 0, min(total, lo_edge + ctx)
        if hi_ext > 0:
            return max(0, lo_edge + size - ctx), total
        return 0, total
    x0, x1 = span(el, er, left, w, nw)
    y0, y1 = span(et, eb, top, h, nh)
    if (x1 - x0) * (y1 - y0) > 0.8 * nw * nh or max(x1 - x0, y1 - y0) > 0.75 * max(nw, nh):      # no gain: the AI would not see more detail
        return 0, 0, nw, nh
    return x0, y0, x1, y1


def _fill_window(session, canvas, mask, box, variant, profile):
    """ai_fill on the window of the canvas that matters, put back into a full-size array."""
    nh, nw = canvas.shape[:2]
    left, top, w, h = box
    x0, y0, x1, y1 = window_of(canvas.shape, None, box) if profile_of(profile)["window"] else (0, 0, nw, nh)
    if (x0, y0, x1, y1) == (0, 0, nw, nh):
        return ai_fill(session, canvas, mask, box, variant, profile)
    cl, ct = max(left, x0), max(top, y0)
    cr, cb = min(left + w, x1), min(top + h, y1)
    sub = canvas[y0:y1, x0:x1]
    gen_sub = ai_fill(session, sub, mask[y0:y1, x0:x1], (cl - x0, ct - y0, cr - cl, cb - ct), variant, profile)
    gen = np.zeros(canvas.shape[:2] + (3,), np.uint8)
    gen[y0:y1, x0:x1] = gen_sub
    return gen


def _edge_strip(shape, box, width):
    """True on the real pixels within `width` of a side of the picture that is being grown (done with slices: no slow filters on big pictures)."""
    nh, nw = shape[:2]
    left, top, w, h = box
    out = np.zeros((nh, nw), bool)
    width = int(width)
    if left > 0:
        out[top:top + h, left:left + min(width, w)] = True
    if nw - left - w > 0:
        out[top:top + h, left + max(0, w - width):left + w] = True
    if top > 0:
        out[top:top + min(width, h), left:left + w] = True
    if nh - top - h > 0:
        out[top + max(0, h - width):top + h, left:left + w] = True
    return out


def _strip_stats(rgb, mask, box, width):
    """Mean and spread per channel of the real pixels within `width` of the new part (the edge of the picture), or None."""
    near = _edge_strip(mask.shape, box, width)
    if near.sum() < 16:
        return None
    px = rgb[near].astype(np.float32)
    return px.mean(axis=0), px.std(axis=0) + 1e-3


def _sharpness(rgb, sel):
    """How much fine detail there is (the spread of the difference to a blurred copy) inside the boolean area `sel`."""
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")
    blur = np.asarray(_gauss(img, 1.2), np.float32)
    d = (np.asarray(img, np.float32) - blur)[sel]
    return float(d.std()) if d.size else 0.0


def finish_new_part(gen, canvas, mask, box, profile, rng):
    """The profile's clean-up of what was made for the new part (a float RGB array the size of the canvas); returns the same."""
    prof = profile_of(profile)
    rgb = canvas[..., :3]
    gen = gen.astype(np.float32)
    if prof["match"]:
        ref = _strip_stats(rgb, mask, box, max(12, min(canvas.shape[:2]) // 20))
        if ref is not None:
            px = gen[mask]
            mean, sd = px.mean(axis=0), px.std(axis=0) + 1e-3
            # only the average brightness and colour move to the edge's; the contrast changes a little at most
            gain = np.clip(ref[1] / sd, 0.8, 1.25)
            gen[mask] = (px - mean) * (1 + (gain - 1) * 0.5) + ref[0] * 0.75 + mean * 0.25
    if prof["sharpen"]:
        real = _edge_strip(mask.shape, box, 60)
        if real.sum() > 64 and mask.any():
            want, have = _sharpness(rgb, real), _sharpness(gen, mask)
            if have < want * 0.9:
                amount = int(np.clip((want / max(have, 0.5) - 1) * 120, 30, 220))
                img = Image.fromarray(np.clip(gen, 0, 255).astype(np.uint8), "RGB").filter(ImageFilter.UnsharpMask(radius=1.6, percent=amount, threshold=2))
                gen[mask] = np.asarray(img, np.float32)[mask]
    if prof["flat"] and mask.any():
        img = Image.fromarray(np.clip(gen, 0, 255).astype(np.uint8), "RGB").filter(ImageFilter.MedianFilter(5))
        pal = _palette_of(canvas, box)
        if pal is not None:
            img = img.quantize(palette=pal, dither=Image.Dither.NONE).convert("RGB")
        gen[mask] = np.asarray(img, np.float32)[mask]
    return gen


def _palette_of(canvas, box, colours=24):
    """A palette image with the colours the real picture uses most (None for a picture with see-through parts only)."""
    left, top, w, h = box
    real = canvas[top:top + h, left:left + w, :3]
    if real.size == 0:
        return None
    small = Image.fromarray(real[::max(1, h // 256), ::max(1, w // 256)].copy(), "RGB")
    try:
        return small.quantize(colors=colours, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    except (ValueError, OSError):
        return None


def _seam_blend(original_rgb, generated_rgb, mask, feather):
    """The picture's own pixels stay; the generated ones fill the new part; along the seam they are blended over a few pixels (into the new side
    and a hair into the picture) so no line shows."""
    m = Image.fromarray((mask * 255).astype(np.uint8), "L")
    if feather >= 1:
        grown = m.filter(ImageFilter.MaxFilter(int(feather) * 2 + 1))
        alpha = np.asarray(_gauss(grown, feather / 2.0), np.float32) / 255.0
    else:
        alpha = mask.astype(np.float32)
    alpha[mask] = 1.0
    alpha = alpha[..., None]
    return (original_rgb.astype(np.float32) * (1 - alpha) + generated_rgb.astype(np.float32) * alpha)


def extend_once(img, ext, session=None, variant=0, rng=None, profile="auto", grain=True):
    """One pass: the picture grown by `ext`, the new part filled in by the AI (session given) or the quick method. Returns an RGBA picture."""
    rng = rng or random.Random()
    canvas, mask, box = _canvas(img, ext)
    left, top, w, h = box
    if session is not None:
        gen = _fill_window(session, canvas, mask, box, variant, profile)
        # the network's picture is soft: give the new part the same fine grain as the real one (a drawing has none)
        amount = profile_of(profile)["grain"] if grain else 0.0
        gen = gen.astype(np.float32)
        if amount:
            gen = gen + amount * _grain(canvas[top:top + h, left:left + w, :3], gen.shape, rng)
        gen = np.clip(gen, 0, 255)
    else:
        gen = quick_fill(canvas, mask, box, rng, variant, profile, grain).astype(np.float32)
    if profile_of(profile)["detail"] > 0 and mask.size <= HARMONIZE_MAX_PIXELS:
        gen = harmonize(gen, canvas, mask, box)                    # the colour of the new part follows the colour of the picture's edge
    gen = finish_new_part(gen, canvas, mask, box, profile, rng)
    feather = profile_of(profile)["feather"] or max(2, round(min(canvas.shape[:2]) / 220))
    rgb = _seam_blend(canvas[..., :3], gen, mask, feather)
    out = np.zeros(canvas.shape, np.uint8)
    out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out[..., 3] = 255
    out[top:top + h, left:left + w, 3] = canvas[top:top + h, left:left + w, 3]     # the picture's own see-through parts stay see-through
    if canvas[top:top + h, left:left + w, 3].min() < 255:                           # keep the real pixels exactly where the picture is solid
        solid = canvas[..., 3] == 255
        solid[mask] = False
        out[..., :3][solid & ~_near(mask, feather)] = canvas[..., :3][solid & ~_near(mask, feather)]
    else:
        keep = ~_near(mask, feather)
        out[..., :3][keep] = canvas[..., :3][keep]
    return Image.fromarray(out, "RGBA")


def detail_ok(size, ext, profile):
    """Will the new part get real detail from the picture (the profile wants it, the picture is big enough and the canvas not too big)?"""
    if profile_of(profile)["detail"] <= 0:
        return False
    w, h = size
    nw, nh = w + int(round(ext[0])) + int(round(ext[2])), h + int(round(ext[1])) + int(round(ext[3]))
    return w >= 2 * DETAIL_PATCH and h >= 2 * DETAIL_PATCH and nw * nh <= DETAIL_MAX_PIXELS


def polish(result, original, ext, profile, rng):
    """The last step of a growth: the new part of `result` (the original grown by `ext`) gets the picture's own fine detail. Returns an RGBA picture."""
    canvas, mask, box = _canvas(original.convert("RGBA"), ext)
    arr = np.asarray(result.convert("RGBA"))
    gen = real_detail(arr[..., :3].astype(np.float32), canvas, mask, box, rng, profile_of(profile)["detail"])
    feather = profile_of(profile)["feather"] or max(2, round(min(canvas.shape[:2]) / 220))
    rgb = _seam_blend(arr[..., :3], gen, mask, feather)
    out = arr.copy()
    keep = ~_near(mask, feather)
    out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out[..., :3][keep] = arr[..., :3][keep]
    return Image.fromarray(out, "RGBA")


def _near(mask, feather):
    """True in the new part and within `feather` pixels of it."""
    m = Image.fromarray((mask * 255).astype(np.uint8), "L").filter(ImageFilter.MaxFilter(int(feather) * 2 + 1))
    return np.asarray(m) > 0


def extend(img, ext, mode="ai", session=None, variant=0, seed=None, progress=None, cancel=None, profile="auto"):
    """The whole job. `mode` "ai" (needs `session`) or "quick". Big growths run as several passes. progress(done_steps, total_steps)."""
    if mode == "ai" and session is None:
        raise ExtendError("The AI isn't ready.")
    check_extension(img.size, ext)
    rng = random.Random(seed if seed is not None else time.time_ns())
    steps = plan_steps(img.size, ext, profile_of(profile)["max_step"])
    detail = detail_ok(img.size, ext, profile)
    cur = img.convert("RGBA")
    for i, step in enumerate(steps):
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        if progress:
            progress(i, len(steps) + (1 if detail else 0))
        cur = extend_once(cur, step, session if mode == "ai" else None, variant, rng, profile, grain=not detail)
    if detail:
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        if progress:
            progress(len(steps), len(steps) + 1)
        cur = polish(cur, img, ext, profile, rng)                         # the real detail goes in once, at the end, from the picture itself
    if progress:
        progress(len(steps) + (1 if detail else 0), len(steps) + (1 if detail else 0))
    return cur


def differs(a, b, threshold=1.0):
    """Do two results really look different (mean difference per channel above `threshold`)?"""
    if a.size != b.size:
        return True
    return float(np.abs(np.asarray(a.convert("RGB"), np.int16) - np.asarray(b.convert("RGB"), np.int16)).mean()) > threshold


def open_picture(path):
    """A Pillow RGBA image of a file, turned the right way up."""
    from PIL import ImageOps
    try:
        im = Image.open(path)
        im = ImageOps.exif_transpose(im)
        return im.convert("RGBA")
    except Exception as exc:                                       # noqa: BLE001
        raise ExtendError("That picture couldn't be opened (%s)." % exc.__class__.__name__) from exc
