"""Batch image tools engine: crop to a ratio, resize, convert and compress many pictures the same way.

Each picture goes through the steps that are switched on, in this order: turn it the right way up, crop to a ratio, resize,
then save in the chosen format (JPEG / WebP can be squeezed to a quality or to a file size). The original is never changed
unless "replace" is chosen. No windows in here, so it can be tested on its own."""
import io
import os
from pathlib import Path

from PIL import Image, ImageOps

from toolbox_app.core import Cancelled, unique_path

READ_EXTS = (".png", ".jpg", ".jpeg", ".jfif", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".heic", ".heif")
RATIOS = [("16:9", (16, 9)), ("4:3", (4, 3)), ("3:2", (3, 2)), ("1:1", (1, 1)), ("21:9", (21, 9)), ("9:16", (9, 16)),
          ("3:4", (3, 4)), ("2:3", (2, 3)), ("4:5", (4, 5)), ("custom", None)]
ANCHORS = [("center", "Centre"), ("top", "Top"), ("bottom", "Bottom"), ("left", "Left"), ("right", "Right")]
RESIZE_MODES = [("percent", "Percent of the size"), ("fit", "Fit inside width x height"), ("width", "This width"),
                ("height", "This height"), ("fill", "Exactly width x height (crops the rest)")]
FORMATS = [("keep", "Keep each picture's format"), ("JPEG", "JPEG"), ("PNG", "PNG"), ("WEBP", "WebP"), ("BMP", "BMP"),
           ("TIFF", "TIFF")]
EXT = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "BMP": ".bmp", "TIFF": ".tif", "GIF": ".gif"}
KIND_OF_EXT = {".jpg": "JPEG", ".jpeg": "JPEG", ".jfif": "JPEG", ".png": "PNG", ".webp": "WEBP", ".bmp": "BMP",
               ".tif": "TIFF", ".tiff": "TIFF", ".gif": "GIF", ".heic": "JPEG", ".heif": "JPEG"}
MAX_SIDE = 30000
MAX_PIXELS = 200_000_000


class BatchError(Exception):
    """A problem that is worth showing to the person as it is written."""


DEFAULTS = {"crop": False, "ratio": "16:9", "ratio_w": 16, "ratio_h": 9, "anchor": "center",
            "resize": False, "mode": "fit", "percent": 50, "width": 1920, "height": 1080, "upscale": False,
            "format": "keep", "quality": 85, "target_kb": 0, "keep_info": True, "background": "#ffffff",
            "where": "suffix", "suffix": "_edit", "out_dir": None}


def normalize(raw):
    """Check the options and fill in what is missing. Raises BatchError with a sentence the screen can show."""
    o = dict(DEFAULTS)
    o.update({k: v for k, v in (raw or {}).items() if k in DEFAULTS})
    o["crop"], o["resize"], o["upscale"], o["keep_info"] = (bool(o[k]) for k in ("crop", "resize", "upscale", "keep_info"))
    if o["crop"]:
        if o["ratio"] == "custom":
            try:
                o["ratio_w"], o["ratio_h"] = float(o["ratio_w"]), float(o["ratio_h"])
            except (TypeError, ValueError):
                raise BatchError("Type the ratio as two numbers, like 5 and 4.") from None
            if not (0.05 <= o["ratio_w"] <= 100 and 0.05 <= o["ratio_h"] <= 100):
                raise BatchError("The ratio numbers must be between 0.05 and 100.")
        else:
            hit = dict(RATIOS).get(o["ratio"])
            if hit is None:
                raise BatchError("Pick a ratio.")
            o["ratio_w"], o["ratio_h"] = hit
        if o["anchor"] not in dict(ANCHORS):
            o["anchor"] = "center"
    if o["resize"]:
        if o["mode"] not in dict(RESIZE_MODES):
            raise BatchError("Pick how to resize.")
        try:
            o["percent"] = float(o["percent"])
            o["width"], o["height"] = int(float(o["width"])), int(float(o["height"]))
        except (TypeError, ValueError):
            raise BatchError("The sizes must be numbers.") from None
        if o["mode"] == "percent" and not (1 <= o["percent"] <= 1000):
            raise BatchError("The percentage must be between 1 and 1000.")
        need_w = o["mode"] in ("fit", "width", "fill")
        need_h = o["mode"] in ("fit", "height", "fill")
        for need, value, name in ((need_w, o["width"], "width"), (need_h, o["height"], "height")):
            if need and not (1 <= value <= MAX_SIDE):
                raise BatchError(f"The {name} must be between 1 and {MAX_SIDE} pixels.")
    if o["format"] not in dict(FORMATS):
        raise BatchError("Pick a format.")
    try:
        o["quality"] = int(float(o["quality"]))
        o["target_kb"] = float(o["target_kb"] or 0)
    except (TypeError, ValueError):
        raise BatchError("The quality and the size must be numbers.") from None
    if not 1 <= o["quality"] <= 100:
        raise BatchError("The quality must be between 1 and 100.")
    if o["target_kb"] < 0 or (0 < o["target_kb"] < 5):
        raise BatchError("The target size must be 0 (off) or at least 5 KB.")
    if o["where"] not in ("suffix", "folder", "replace"):
        o["where"] = "suffix"
    o["suffix"] = "".join(c for c in str(o["suffix"] or "") if c not in '\\/:*?"<>|') or "_edit"
    if not (o["crop"] or o["resize"] or o["format"] != "keep" or o["target_kb"] or o["quality"] != DEFAULTS["quality"]):
        raise BatchError("Switch on at least one step: crop, resize, a format or a quality.")
    return o


def open_picture(path):
    try:
        try:
            from pillow_heif import register_heif_opener
            register_heif_opener()
        except Exception:                                   # noqa: BLE001
            pass
        im = Image.open(path)
        if im.width * im.height > MAX_PIXELS:
            raise BatchError("That picture is too big.")
        exif = im.getexif()
        fmt = im.format
        icc = im.info.get("icc_profile")
        animated = bool(getattr(im, "is_animated", False))
        im.load()
        im = ImageOps.exif_transpose(im)
    except BatchError:
        raise
    except Exception as exc:                                # noqa: BLE001
        raise BatchError("I can't open that picture.") from exc
    return im, {"exif": exif, "icc": icc, "format": fmt, "animated": animated}


def crop_to_ratio(im, rw, rh, anchor="center"):
    """The biggest part of the picture with the ratio rw:rh, taken from the chosen side."""
    w, h = im.size
    target = rw / rh
    if w / h > target:
        nw, nh = max(1, round(h * target)), h
    else:
        nw, nh = w, max(1, round(w / target))
    x = {"left": 0, "right": w - nw}.get(anchor, (w - nw) // 2)
    y = {"top": 0, "bottom": h - nh}.get(anchor, (h - nh) // 2)
    return im.crop((x, y, x + nw, y + nh))


def new_size(size, o):
    """The size the resize step makes: (w, h)."""
    w, h = size
    mode = o["mode"]
    if mode == "percent":
        f = o["percent"] / 100.0
        nw, nh = w * f, h * f
    elif mode == "fit":
        f = min(o["width"] / w, o["height"] / h)
        if f > 1 and not o["upscale"]:
            f = 1
        nw, nh = w * f, h * f
    elif mode == "width":
        f = o["width"] / w
        if f > 1 and not o["upscale"]:
            f = 1
        nw, nh = w * f, h * f
    elif mode == "height":
        f = o["height"] / h
        if f > 1 and not o["upscale"]:
            f = 1
        nw, nh = w * f, h * f
    else:
        return o["width"], o["height"]
    nw, nh = max(1, round(nw)), max(1, round(nh))
    if nw > MAX_SIDE or nh > MAX_SIDE or nw * nh > MAX_PIXELS:
        raise BatchError("That would make the picture too big.")
    return nw, nh


def apply_steps(im, o):
    """Crop and resize `im` as the options say (the format step is separate)."""
    if o["crop"]:
        im = crop_to_ratio(im, o["ratio_w"], o["ratio_h"], o["anchor"])
    if o["resize"]:
        if o["mode"] == "fill":
            im = ImageOps.fit(im, (o["width"], o["height"]), Image.LANCZOS, centering={
                "top": (0.5, 0.0), "bottom": (0.5, 1.0), "left": (0.0, 0.5), "right": (1.0, 0.5)}.get(o["anchor"], (0.5, 0.5))
                if o["crop"] else (0.5, 0.5))
        else:
            size = new_size(im.size, o)
            if size != im.size:
                im = im.resize(size, Image.LANCZOS)
    return im


def kind_for(path, o, fallback=None):
    if o["format"] != "keep":
        return o["format"]
    return KIND_OF_EXT.get(Path(path).suffix.lower(), fallback or "PNG")


def _flatten(im, color):
    if im.mode in ("RGBA", "LA", "P") or "transparency" in im.info:
        rgba = im.convert("RGBA")
        base = Image.new("RGBA", rgba.size, color)
        base.alpha_composite(rgba)
        return base.convert("RGB")
    return im.convert("RGB") if im.mode != "RGB" else im


def encode(im, kind, o, meta=None):
    """The picture as bytes in `kind`. Returns (bytes, quality used or None)."""
    meta = meta or {}
    extra = {}
    if o["keep_info"] and meta.get("icc"):
        extra["icc_profile"] = meta["icc"]
    exif_bytes = None
    if o["keep_info"] and meta.get("exif") is not None and len(meta["exif"]):
        ex = meta["exif"]
        ex[0x0112] = 1                                      # it was turned already
        exif_bytes = ex.tobytes()
    if kind in ("JPEG", "WEBP"):
        if kind == "JPEG":
            im = _flatten(im, o["background"])
        elif im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
        if exif_bytes is not None:
            extra["exif"] = exif_bytes

        def attempt(q):
            buf = io.BytesIO()
            if kind == "JPEG":
                im.save(buf, "JPEG", quality=q, optimize=True, progressive=True, **extra)
            else:
                im.save(buf, "WEBP", quality=q, method=4, **extra)
            return buf.getvalue()
        if o["target_kb"] > 0:
            limit = int(o["target_kb"] * 1024)
            lo, hi, best = 1, o["quality"], None
            data = attempt(hi)
            if len(data) <= limit:
                return data, hi
            while lo <= hi:
                mid = (lo + hi) // 2
                data = attempt(mid)
                if len(data) <= limit:
                    best, lo = (data, mid), mid + 1
                else:
                    hi = mid - 1
            if best is None:
                raise BatchError(f"Even the lowest quality is bigger than {o['target_kb']:g} KB. Make it smaller first.")
            return best
        return attempt(o["quality"]), o["quality"]
    buf = io.BytesIO()
    if kind == "PNG":
        if exif_bytes is not None:
            extra["exif"] = exif_bytes
        im.save(buf, "PNG", optimize=True, **extra)
    elif kind == "GIF":
        im.convert("P", palette=Image.ADAPTIVE).save(buf, "GIF")
    elif kind == "BMP":
        _flatten(im, o["background"]).save(buf, "BMP")
    elif kind == "TIFF":
        if exif_bytes is not None:
            extra["exif"] = exif_bytes
        im.save(buf, "TIFF", compression="tiff_lzw", **extra)
    else:
        raise BatchError("That format isn't supported.")
    return buf.getvalue(), None


def output_path(src, kind, o):
    src = Path(src)
    ext = EXT.get(kind, src.suffix)
    if o["where"] == "replace" and src.suffix.lower() == ext:
        return src
    if o["where"] == "folder" and o["out_dir"]:
        return unique_path(Path(o["out_dir"]), src.stem, ext)
    if o["where"] == "replace":
        return unique_path(src.parent, src.stem, ext)
    return unique_path(src.parent, src.stem + o["suffix"], ext)


def process_file(src, o, cancel=None):
    """Run one picture through the steps and save it. `o` must come from normalize(). Returns
    {"dst", "before", "after", "size", "quality"}."""
    if cancel is not None and cancel.is_set():
        raise Cancelled()
    src = Path(src)
    im, meta = open_picture(src)
    if meta.get("animated"):
        raise BatchError("Animated pictures are not changed here.")
    im = apply_steps(im, o)
    kind = kind_for(src, o, meta.get("format"))
    data, q = encode(im, kind, o, meta)
    dst = output_path(src, kind, o)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tbtmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return {"dst": dst, "before": src.stat().st_size if dst != src else len(data), "after": len(data), "size": im.size,
            "quality": q}


def preview(src, o, side=360):
    """(the picture after the steps, shrunk to fit `side`, the size of the saved file in bytes, the size in pixels)."""
    im, meta = open_picture(src)
    if meta.get("animated"):
        raise BatchError("Animated pictures are not changed here.")
    im = apply_steps(im, o)
    kind = kind_for(src, o, meta.get("format"))
    try:
        data, _q = encode(im, kind, o, meta)
        size = len(data)
    except BatchError:
        size = 0
    shown = im.copy()
    shown.thumbnail((side, side))
    return shown, size, im.size


def list_pictures(folder):
    return sorted(p for p in Path(folder).rglob("*") if p.is_file() and p.suffix.lower() in READ_EXTS)
