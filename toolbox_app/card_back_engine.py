"""Your own card back (the reward of day 125 of the Daily challenge). No Tk in here, only Pillow, so it can be tested without a window.

You pick any picture; it is cropped to the shape of a card back (72 x 100, the part inside the white edge of a card), zoomed and moved the way
you like, and given a frame. The result is kept as one small PNG in the Toolbox data folder, so the original picture can be moved or deleted
afterwards. The card games draw that PNG (scaled to the size of the card) wherever they draw a card back."""
import json
import os
from pathlib import Path

INNER_W, INNER_H = 72, 100                   # the inside of a card back, in card units (a card is 80 x 108)
OUT_W, OUT_H = INNER_W * 4, INNER_H * 4      # the size of the PNG that is kept
FRAMES = ("none", "thin", "double")
FRAME_NAMES = {"none": "No frame", "thin": "Thin frame", "double": "Double frame"}
FILE_NAME = "custom_back.png"
INFO_NAME = "custom_back.json"
MAX_ZOOM = 4.0


def folder():
    """The folder that holds your card back (made when needed)."""
    from toolbox_app.core import DATA_DIR
    p = Path(DATA_DIR) / "card_backs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def box(size, zoom=1.0, cx=0.5, cy=0.5):
    """The part of a picture (size = (width, height)) that is cut out: (left, top, right, bottom). zoom 1 is the biggest part that has the shape
    of a card back; a bigger zoom cuts out a smaller part. (cx, cy) is where the middle of the part is, from 0 (left / top) to 1 (right / bottom),
    kept so the part never leaves the picture."""
    w, h = size
    if w < 1 or h < 1:
        raise ValueError("The picture has no size.")
    zoom = clamp(float(zoom), 1.0, MAX_ZOOM)
    ratio = INNER_W / INNER_H
    if w / h > ratio:                         # wider than a card back: the height is the limit
        bh = float(h)
        bw = bh * ratio
    else:
        bw = float(w)
        bh = bw / ratio
    bw, bh = bw / zoom, bh / zoom
    mx = bw / 2 + clamp(float(cx), 0.0, 1.0) * (w - bw)       # the middle can move as far as the part stays inside
    my = bh / 2 + clamp(float(cy), 0.0, 1.0) * (h - bh)
    return (mx - bw / 2, my - bh / 2, mx + bw / 2, my + bh / 2)


def open_picture(path):
    """A picture file as an RGB image (a flat colour behind any see-through parts). Raises ValueError when it is not a picture."""
    from PIL import Image, ImageOps
    try:
        im = Image.open(str(path))
        im.load()
    except Exception as e:                    # noqa: BLE001 - anything that is not a picture
        raise ValueError("That file is not a picture Toolbox can read.") from e
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        base = Image.new("RGBA", im.size, (255, 255, 255, 255))
        base.alpha_composite(im)
        im = base
    return im.convert("RGB")


def frame_it(im, frame):
    """Draw a frame inside the edge of the back (like the pattern of a real card back)."""
    from PIL import ImageDraw
    if frame not in ("thin", "double"):
        return im
    d = ImageDraw.Draw(im)
    w, h = im.size
    d.rectangle([8, 8, w - 9, h - 9], outline=(255, 255, 255), width=4)
    if frame == "double":
        d.rectangle([20, 20, w - 21, h - 21], outline=(255, 255, 255), width=2)
    return im


def make_back(picture, zoom=1.0, cx=0.5, cy=0.5, frame="thin", size=(OUT_W, OUT_H)):
    """The card back made from a picture (a path or a PIL image): a PIL image of the given size."""
    from PIL import Image
    im = picture if hasattr(picture, "size") else open_picture(picture)
    im = im.convert("RGB")
    out = im.crop(tuple(int(round(v)) for v in box(im.size, zoom, cx, cy))).resize((OUT_W, OUT_H), Image.LANCZOS)
    out = frame_it(out, frame if frame in FRAMES else "thin")
    if tuple(size) != (OUT_W, OUT_H):
        out = out.resize(tuple(size), Image.LANCZOS)
    return out


def path():
    return folder() / FILE_NAME


def exists():
    try:
        return path().is_file()
    except OSError:
        return False


def info():
    """What the back was made with ({"zoom", "cx", "cy", "frame", "name"}), or {} when there is none."""
    try:
        raw = json.loads((folder() / INFO_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def save(picture, zoom=1.0, cx=0.5, cy=0.5, frame="thin"):
    """Make the back and keep it (replacing the old one). Returns the path of the PNG."""
    out = make_back(picture, zoom, cx, cy, frame)
    target = path()
    tmp = target.with_suffix(".tmp.png")
    out.save(str(tmp), "PNG")
    os.replace(str(tmp), str(target))
    name = Path(str(picture)).name if not hasattr(picture, "size") else ""
    try:
        (folder() / INFO_NAME).write_text(json.dumps({"zoom": float(zoom), "cx": float(cx), "cy": float(cy), "frame": frame, "name": name}),
                                          encoding="utf-8")
    except OSError:
        pass
    return target


def remove():
    """Take your card back away (the card games go back to the other backs)."""
    for n in (FILE_NAME, INFO_NAME):
        try:
            (folder() / n).unlink()
        except OSError:
            pass


def version():
    """A number that changes when the back changes (so the drawn pictures can be kept and thrown away in time)."""
    try:
        s = path().stat()
        return (int(s.st_mtime_ns), s.st_size)
    except OSError:
        return (0, 0)
