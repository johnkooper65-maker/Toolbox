"""Collage maker engine: put several pictures on one canvas. Layouts (grid, one row, one column, one big picture with
the rest next to it), spacing and margin, a colour or see-through background, a border and rounded corners around each
picture, and either "fill the cell" (the picture is cropped to fit) or "fit inside" (the whole picture, empty space left).
Everything is a plain function so it can be tested without a window; a preview is the same drawing at a smaller scale."""
import io
import math
import os
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageOps

READ_EXTS = (".png", ".jpg", ".jpeg", ".jfif", ".webp", ".bmp", ".tif", ".tiff", ".gif")
LAYOUTS = [("grid", "Grid"), ("row", "One row"), ("column", "One column"), ("big_left", "One big picture on the left"),
           ("big_top", "One big picture on top")]
SIZES = [("1080x1080", "Square 1080 x 1080"), ("1920x1080", "Wide 1920 x 1080"), ("1080x1920", "Tall 1080 x 1920"),
         ("3000x2000", "Print 3000 x 2000"), ("2000x3000", "Print 2000 x 3000"), ("custom", "My own size")]
FITS = [("fill", "Fill each space (crops the picture)"), ("fit", "Show the whole picture")]
MAX_SIDE = 8000
MAX_PIXELS = 50_000_000
MAX_PICTURES = 36
BIG_SHARE = 0.6


class CollageError(Exception):
    """A problem that is worth showing to the person as it is written."""


DEFAULTS = {"layout": "grid", "columns": 0, "size": "1080x1080", "width": 1080, "height": 1080, "spacing": 12, "margin": 12,
            "radius": 0, "border": 0, "border_color": "#ffffff", "background": "#ffffff", "transparent": False,
            "fit": "fill", "format": "PNG", "quality": 92}


def _color(value, name):
    try:
        return ImageColor.getrgb(str(value))[:3]
    except ValueError:
        raise CollageError(f"The {name} colour isn't a colour.") from None


def normalize(raw):
    """Check the options and fill in what is missing. Raises CollageError with a sentence the screen can show."""
    o = dict(DEFAULTS)
    o.update({k: v for k, v in (raw or {}).items() if k in DEFAULTS})
    if o["layout"] not in dict(LAYOUTS):
        raise CollageError("Pick a layout.")
    if o["fit"] not in dict(FITS):
        o["fit"] = "fill"
    if o["format"] not in ("PNG", "JPEG"):
        raise CollageError("A collage is saved as PNG or JPEG.")
    try:
        if o["size"] != "custom" and o["size"] in dict(SIZES):
            o["width"], o["height"] = (int(x) for x in o["size"].split("x"))
        else:
            o["size"] = "custom"
            o["width"], o["height"] = int(float(o["width"])), int(float(o["height"]))
        for k in ("columns", "spacing", "margin", "radius", "border", "quality"):
            o[k] = int(float(o[k]))
    except (TypeError, ValueError):
        raise CollageError("The sizes must be numbers.") from None
    if not (16 <= o["width"] <= MAX_SIDE and 16 <= o["height"] <= MAX_SIDE):
        raise CollageError(f"The size must be between 16 and {MAX_SIDE} pixels on each side.")
    if o["width"] * o["height"] > MAX_PIXELS:
        raise CollageError("That size is too big. Try a smaller one.")
    if not 0 <= o["columns"] <= 12:
        raise CollageError("The number of columns must be between 1 and 12 (0 picks it for you).")
    for k, hi in (("spacing", 200), ("margin", 400), ("radius", 1000), ("border", 100)):
        if not 0 <= o[k] <= hi:
            raise CollageError(f"{k.capitalize()} must be between 0 and {hi}.")
    if not 1 <= o["quality"] <= 100:
        raise CollageError("The quality must be between 1 and 100.")
    o["transparent"] = bool(o["transparent"]) and o["format"] == "PNG"
    _color(o["background"], "background")
    _color(o["border_color"], "border")
    return o


def cell_rects(layout, n, width, height, spacing=0, margin=0, columns=0, aspect=1.0):
    """Where the n pictures go: a list of (x, y, w, h) with whole numbers, inside the canvas minus the margin.
    `aspect` is the usual width/height of the pictures, which helps the grid pick how many columns it uses."""
    if n < 1:
        return []
    x0 = y0 = margin
    aw, ah = width - 2 * margin, height - 2 * margin
    if aw < n or ah < n:
        raise CollageError("The margin is too big for that size.")

    def split(total, parts, gap):
        """`parts` lengths that fill `total` with `gap` between them; returns [(start, length)]."""
        room = total - gap * (parts - 1)
        if room < parts:
            raise CollageError("The spacing is too big for that size.")
        out, pos = [], 0
        for i in range(parts):
            length = room * (i + 1) // parts - room * i // parts
            out.append((pos, length))
            pos += length + gap
        return out

    rects = []
    if layout == "row":
        rects = [(x0 + s, y0, ln, ah) for s, ln in split(aw, n, spacing)]
    elif layout == "column":
        rects = [(x0, y0 + s, aw, ln) for s, ln in split(ah, n, spacing)]
    elif layout in ("big_left", "big_top") and n > 1:
        rest = n - 1
        if layout == "big_left":
            bw = max(1, int(round((aw - spacing) * (BIG_SHARE if rest > 1 else 0.5))))
            rects.append((x0, y0, bw, ah))
            sw = aw - spacing - bw
            if sw < 1:
                raise CollageError("The spacing is too big for that size.")
            rects += [(x0 + bw + spacing, y0 + s, sw, ln) for s, ln in split(ah, rest, spacing)]
        else:
            bh = max(1, int(round((ah - spacing) * (BIG_SHARE if rest > 1 else 0.5))))
            rects.append((x0, y0, aw, bh))
            sh = ah - spacing - bh
            if sh < 1:
                raise CollageError("The spacing is too big for that size.")
            rects += [(x0 + s, y0 + bh + spacing, ln, sh) for s, ln in split(aw, rest, spacing)]
    elif layout in ("big_left", "big_top"):
        rects = [(x0, y0, aw, ah)]
    else:                                                    # grid
        cols = columns if columns else best_columns(n, aw, ah, aspect)
        cols = max(1, min(cols, n))
        rows = math.ceil(n / cols)
        row_split = split(ah, rows, spacing)
        full = split(aw, cols, spacing)
        for r in range(rows):
            count = min(cols, n - r * cols)
            ys, hh = row_split[r]
            if count == cols:
                rects += [(x0 + s, y0 + ys, ln, hh) for s, ln in full]
            else:                                            # a short last row is centred, cells keep the same width
                cw = full[0][1]
                used = count * cw + (count - 1) * spacing
                start = (aw - used) // 2
                rects += [(x0 + start + i * (cw + spacing), y0 + ys, cw, hh) for i in range(count)]
    return rects


def best_columns(n, aw, ah, aspect=1.0):
    """The number of columns that makes each space closest in shape to the pictures."""
    best, score = 1, None
    for cols in range(1, n + 1):
        rows = math.ceil(n / cols)
        empty = rows * cols - n
        shape = abs(math.log(max(1e-6, (aw / cols) / (ah / rows)) / max(1e-6, aspect)))
        s = shape + 0.35 * empty / n
        if score is None or s < score - 1e-9:
            best, score = cols, s
    return best


def load_picture(path, max_side=None):
    try:
        im = Image.open(path)
        if getattr(im, "is_animated", False):
            im.seek(0)
        im.load()
        im = ImageOps.exif_transpose(im)
        if max_side:
            im.thumbnail((max_side, max_side), Image.LANCZOS)
        return im.convert("RGBA")
    except Exception as exc:                                # noqa: BLE001
        raise CollageError(f"I can't open {Path(str(path)).name}.") from exc


def _place(pic, rect, fit, radius, border, border_color, canvas):
    x, y, w, h = rect
    if w < 1 or h < 1:
        return
    if fit == "fill":
        tile = ImageOps.fit(pic, (w, h), Image.LANCZOS)
    else:
        scale = min(w / pic.width, h / pic.height)
        tw, th = max(1, round(pic.width * scale)), max(1, round(pic.height * scale))
        tile = pic.resize((tw, th), Image.LANCZOS)
        x, y, w, h = x + (w - tw) // 2, y + (h - th) // 2, tw, th
    r = min(radius, w // 2, h // 2)
    mask = Image.new("L", (w, h), 0)
    if r:
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=255)
    else:
        ImageDraw.Draw(mask).rectangle((0, 0, w - 1, h - 1), fill=255)
    alpha = tile.getchannel("A")
    mask = ImageOps.multiply(mask, alpha) if alpha.getextrema() != (255, 255) else mask
    canvas.paste(tile, (x, y), mask)
    if border > 0:
        b = min(border, w // 2, h // 2)
        draw = ImageDraw.Draw(canvas)
        if r:
            draw.rounded_rectangle((x, y, x + w - 1, y + h - 1), radius=r, outline=border_color + (255,), width=b)
        else:
            draw.rectangle((x, y, x + w - 1, y + h - 1), outline=border_color + (255,), width=b)


def render(pictures, o, scale=1.0):
    """Draw the collage. `pictures` are PIL images in the order they go; `o` comes from normalize(). `scale` shrinks the
    canvas and every pixel measure together (used for the preview). Returns an RGBA image."""
    if not pictures:
        raise CollageError("Add some pictures first.")
    if len(pictures) > MAX_PICTURES:
        raise CollageError(f"A collage can hold {MAX_PICTURES} pictures at most.")
    s = float(scale)
    width, height = max(16, round(o["width"] * s)), max(16, round(o["height"] * s))
    spacing, margin = round(o["spacing"] * s), round(o["margin"] * s)
    radius, border = round(o["radius"] * s), (max(1, round(o["border"] * s)) if o["border"] else 0)
    bg = _color(o["background"], "background")
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0) if o["transparent"] else bg + (255,))
    aspect = sum(p.width / p.height for p in pictures) / len(pictures)
    rects = cell_rects(o["layout"], len(pictures), width, height, spacing, margin, o["columns"], aspect)
    bcol = _color(o["border_color"], "border")
    for pic, rect in zip(pictures, rects):
        _place(pic, rect, o["fit"], radius, border, bcol, canvas)
    return canvas


def encode(img, o):
    buf = io.BytesIO()
    if o["format"] == "JPEG":
        base = Image.new("RGB", img.size, _color(o["background"], "background"))
        base.paste(img, (0, 0), img)
        base.save(buf, "JPEG", quality=o["quality"], optimize=True)
    else:
        img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def save(pictures, o, dst):
    """Render at full size and write `dst` (never half-written). Returns the Path."""
    img = render(pictures, o)
    data = encode(img, o)
    dst = Path(dst)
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
    return dst


def extension(o):
    return ".png" if o["format"] == "PNG" else ".jpg"


def list_pictures(folder):
    return sorted(p for p in Path(folder).rglob("*") if p.is_file() and p.suffix.lower() in READ_EXTS)
