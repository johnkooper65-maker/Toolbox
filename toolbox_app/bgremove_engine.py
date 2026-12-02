"""Background remover engine: cuts the subject out of a picture and leaves the rest transparent, all on this PC.

The "engine" is a small neural network (U2-Net, an ONNX file) that is downloaded once, on demand, from the rembg
project's GitHub release page and kept in Toolbox's data folder. Nothing is uploaded anywhere: the picture never leaves
the PC. Running it needs the `onnxruntime` library; if this build of Toolbox doesn't have it, `runtime_problem()` says so.
No windows in here, so it can be tested on its own."""
import hashlib
import time
from pathlib import Path

import requests
from PIL import Image, ImageFilter

from toolbox_app.core import DATA_DIR, Cancelled

RELEASE = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/"
ENGINE_ROOT = DATA_DIR / "engines" / "bgremove"
# key, label, file, size in bytes, sha256 of the file
MODELS = [
    ("quick", "Quick  (small, 4.5 MB download)", "u2netp.onnx", 4574861,
     "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8"),
    ("better", "Better edges  (44 MB download)", "silueta.onnx", 44173029,
     "75da6c8d2f8096ec743d071951be73b4a8bc7b3e51d9a6625d63644f90ffeedb"),
]
MODEL_BY_KEY = {m[0]: m for m in MODELS}
READ_EXTS = (".png", ".jpg", ".jpeg", ".jfif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif")
INPUT = 320
MAX_PIXELS = 100_000_000
_SESSIONS = {}


class BgError(Exception):
    """A problem that is worth showing to the person as it is written."""


def model_path(key, root=None):
    return Path(root or ENGINE_ROOT) / MODEL_BY_KEY[key][2]


def installed(key, root=None):
    p = model_path(key, root)
    return p.is_file() and p.stat().st_size == MODEL_BY_KEY[key][3]


def runtime_problem():
    """"" when the library that runs the network is there, else a sentence for the person."""
    try:
        import numpy  # noqa: F401
        import onnxruntime  # noqa: F401
    except Exception:                                   # noqa: BLE001
        return ("This build of Toolbox doesn't include the part that runs the background remover (onnxruntime). "
                "It is in the build instructions (requirements.txt), so a Toolbox built from this version has it.")
    return ""


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def install_model(key, progress=None, cancel=None, root=None, session=None, url=None):
    """Download one model. progress(done_bytes, total_bytes). The file is checked (size and checksum) before it is used."""
    _k, _label, name, size, digest = MODEL_BY_KEY[key]
    root = Path(root or ENGINE_ROOT)
    root.mkdir(parents=True, exist_ok=True)
    part = root / (name + ".part")
    dst = root / name
    try:
        try:
            r = (session or requests).get(url or RELEASE + name, stream=True, timeout=30)
            r.raise_for_status()
        except requests.RequestException as exc:
            raise BgError(f"Couldn't download the background remover ({exc.__class__.__name__}). Check your internet "
                          "connection and try again.") from exc
        done = 0
        with open(part, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, size)
        if done != size or sha256_of(part) != digest:
            raise BgError("The download is damaged (it doesn't match the original), so it was not used. Try again.")
        part.replace(dst)
        _SESSIONS.pop(str(dst), None)
        return dst
    finally:
        if part.exists():
            try:
                part.unlink()
            except OSError:
                pass


def remove_model(key, root=None):
    p = model_path(key, root)
    _SESSIONS.pop(str(p), None)
    try:
        p.unlink()
        return True
    except OSError:
        return False


def _session(key, root=None):
    why = runtime_problem()
    if why:
        raise BgError(why)
    if not installed(key, root):
        raise BgError("The background remover isn't downloaded yet.")
    path = str(model_path(key, root))
    if path not in _SESSIONS:
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        try:
            _SESSIONS[path] = ort.InferenceSession(path, sess_options=opts, providers=["CPUExecutionProvider"])
        except Exception as exc:                        # noqa: BLE001
            raise BgError("The background remover file couldn't be loaded. Delete it and download it again.") from exc
    return _SESSIONS[path]


def open_picture(path):
    """A Pillow image (RGB or RGBA) of the file, turned the right way up."""
    try:
        from PIL import ImageOps
        try:
            from pillow_heif import register_heif_opener
            register_heif_opener()
        except Exception:                               # noqa: BLE001
            pass
        im = Image.open(path)
        if im.width * im.height > MAX_PIXELS:
            raise BgError("That picture is too big for the background remover.")
        im = ImageOps.exif_transpose(im)
        im.load()
    except BgError:
        raise
    except Exception as exc:                            # noqa: BLE001
        raise BgError("I can't open that picture.") from exc
    return im if im.mode in ("RGB", "RGBA") else im.convert("RGBA" if "A" in im.getbands() or im.mode == "P" else "RGB")


def predict_mask(img, key="quick", root=None):
    """The network's guess as a grey picture the size of `img` (white = subject)."""
    import numpy as np
    sess = _session(key, root)
    rgb = img.convert("RGB").resize((INPUT, INPUT), Image.LANCZOS)
    arr = np.asarray(rgb, dtype=np.float32)
    arr = arr / max(float(arr.max()), 1e-6)
    arr = (arr - np.array([0.485, 0.456, 0.406], dtype=np.float32)) / np.array([0.229, 0.224, 0.225], dtype=np.float32)
    arr = arr.transpose(2, 0, 1)[None].astype(np.float32)
    out = sess.run(None, {sess.get_inputs()[0].name: arr})[0][:, 0, :, :]
    lo, hi = float(out.min()), float(out.max())
    out = (out - lo) / (hi - lo) if hi > lo else np.zeros_like(out)
    mask = Image.fromarray((out[0] * 255).astype("uint8"), "L")
    return mask.resize(img.size, Image.LANCZOS)


def shape_mask(mask, cutoff=0.5, softness=0.3, feather=0.0):
    """Turn the network's grey guess into the final see-through mask. cutoff 0..1 (higher = cuts closer), softness 0..1
    (how gradual the edge is), feather in pixels (blurs the edge a little)."""
    import numpy as np
    a = np.asarray(mask, dtype=np.float32) / 255.0
    width = max(0.02, float(softness))
    lo = float(cutoff) - width / 2
    a = np.clip((a - lo) / width, 0.0, 1.0)
    out = Image.fromarray((a * 255).astype("uint8"), "L")
    if feather and feather > 0:
        out = out.filter(ImageFilter.GaussianBlur(float(feather)))
    return out


def apply_mask(img, mask):
    """The picture with `mask` as its see-through part (an existing transparency is kept where the mask allows it)."""
    out = img.convert("RGBA")
    if "A" in img.getbands():
        from PIL import ImageChops
        mask = ImageChops.multiply(mask, img.getchannel("A"))
    out.putalpha(mask)
    return out


def remove_background(img, key="quick", cutoff=0.5, softness=0.3, feather=0.0, mask=None, root=None):
    """The picture with its background made transparent. Pass `mask` (from predict_mask) to change the sliders without
    running the network again."""
    mask = mask if mask is not None else predict_mask(img, key, root)
    return apply_mask(img, shape_mask(mask, cutoff, softness, feather))


def trim_transparent(img, pad=0):
    """Crop away the empty see-through border around the subject."""
    box = img.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if not box:
        return img
    l, t, r, b = box
    return img.crop((max(0, l - pad), max(0, t - pad), min(img.width, r + pad), min(img.height, b + pad)))


def on_background(img, color):
    """The cutout laid on a solid colour ("#rrggbb"), flattened to RGB."""
    base = Image.new("RGBA", img.size, color)
    base.alpha_composite(img.convert("RGBA"))
    return base.convert("RGB")


def checkerboard(size, cell=12, a="#cfcfcf", b="#ffffff"):
    """The grey-white squares transparent areas are drawn on."""
    from PIL import ImageDraw
    im = Image.new("RGB", size, b)
    d = ImageDraw.Draw(im)
    for y in range(0, size[1], cell):
        for x in range(0, size[0], cell):
            if (x // cell + y // cell) % 2 == 0:
                d.rectangle([x, y, x + cell - 1, y + cell - 1], fill=a)
    return im


def output_path(src, where="suffix", out_dir=None):
    from toolbox_app.core import unique_path
    src = Path(src)
    if where == "folder" and out_dir:
        return unique_path(Path(out_dir), src.stem + "_cutout", ".png")
    return unique_path(src.parent, src.stem + "_cutout", ".png")


def process_file(src, key="quick", cutoff=0.5, softness=0.3, feather=0.0, trim=False, color=None, where="suffix",
                 out_dir=None, root=None, cancel=None):
    """Cut out one file and save it as a PNG (or a JPEG-free flat PNG on `color`). Returns the new path."""
    if cancel is not None and cancel.is_set():
        raise Cancelled()
    img = open_picture(src)
    out = remove_background(img, key, cutoff, softness, feather, root=root)
    if trim:
        out = trim_transparent(out)
    if color:
        out = on_background(out, color)
    dst = output_path(src, where, out_dir)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tbtmp")
    try:
        out.save(tmp, "PNG", optimize=True)
        tmp.replace(dst)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return dst


def list_pictures(folder):
    folder = Path(folder)
    return sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in READ_EXTS
                  and not p.stem.endswith("_cutout"))
