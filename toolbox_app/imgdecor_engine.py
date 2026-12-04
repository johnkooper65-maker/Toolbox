"""Pictures: watermarks, meme / caption text, and pictures <-> PDF. Pure functions (Pillow and PyMuPDF), no windows, so
they can be tested on their own. The Image tools tabs 'Watermark', 'Caption' and 'PDF' use them."""
import io
import math
import os
import re
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageOps

READ_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")
POSITIONS = ["Top left", "Top", "Top right", "Left", "Center", "Right", "Bottom left", "Bottom", "Bottom right"]
PAGE_SIZES = {"Same as the picture": None, "A4": (595.28, 841.89), "Letter": (612.0, 792.0)}
JPEG_QUALITY = 92


class DecorError(Exception):
    pass


# ------------------------------------------------------------------ fonts
WINDOWS_FONTS = {"impact": ("impact.ttf",), "bold": ("segoeuib.ttf", "arialbd.ttf", "calibrib.ttf"),
                 "regular": ("segoeui.ttf", "arial.ttf", "calibri.ttf")}
LINUX_FONTS = {"impact": ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                          "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
               "bold": ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
               "regular": ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                           "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf")}


def font_path(style="bold"):
    for name in WINDOWS_FONTS.get(style, ()):
        for folder in (os.environ.get("WINDIR", r"C:\Windows") + "\\Fonts", ):
            p = Path(folder.replace("\\", os.sep)) / name if os.sep != "\\" else Path(folder) / name
            if p.is_file():
                return str(p)
    for p in LINUX_FONTS.get(style, ()):
        if Path(p).is_file():
            return p
    return None


def load_font(size, style="bold"):
    size = max(6, int(size))
    path = font_path(style)
    try:
        return ImageFont.truetype(path, size) if path else ImageFont.load_default(size)
    except (OSError, TypeError):
        try:
            return ImageFont.load_default(size)
        except TypeError:
            return ImageFont.load_default()


def parse_color(value, default=(255, 255, 255)):
    try:
        return ImageColor.getrgb(value)[:3]
    except (ValueError, TypeError, AttributeError):
        return default


def open_picture(path):
    """The picture, turned the way it is meant to be seen, as RGB or RGBA. Raises DecorError with a plain reason."""
    try:
        with Image.open(path) as im:
            im.load()
            im = ImageOps.exif_transpose(im)
            if getattr(im, "n_frames", 1) > 1:
                im.seek(0)
            return im.convert("RGBA" if ("A" in im.getbands() or "transparency" in im.info) else "RGB")
    except (OSError, ValueError, Image.DecompressionBombError) as e:
        raise DecorError(f"{Path(path).name} can't be read as a picture ({e.__class__.__name__}).") from None


def list_pictures(folder):
    folder = Path(folder)
    return sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in READ_EXTS), key=lambda p: p.name.lower())


def save_like(img, dest, quality=JPEG_QUALITY):
    """Save in the format of the file name (a JPEG drops transparency onto white)."""
    dest = Path(dest)
    ext = dest.suffix.lower()
    if ext in (".jpg", ".jpeg"):
        if img.mode == "RGBA":
            flat = Image.new("RGB", img.size, (255, 255, 255))
            flat.paste(img, mask=img.getchannel("A"))
            img = flat
        img.convert("RGB").save(dest, "JPEG", quality=quality, optimize=True)
    elif ext == ".webp":
        img.save(dest, "WEBP", quality=quality)
    elif ext in (".tif", ".tiff"):
        img.save(dest, "TIFF")
    elif ext == ".bmp":
        img.convert("RGB").save(dest, "BMP")
    else:
        img.save(dest, "PNG")


def unique_path(path):
    path = Path(path)
    if not path.exists():
        return path
    for n in range(2, 10000):
        cand = path.with_name(f"{path.stem} ({n}){path.suffix}")
        if not cand.exists():
            return cand
    raise DecorError("Too many files with that name.")


# ------------------------------------------------------------------ watermark
def text_mark(text, color="#ffffff", target_width=400, shadow=True):
    """A transparent picture with the text (every line centred), about `target_width` pixels wide."""
    lines = [ln for ln in str(text).splitlines() if ln.strip()] or [" "]
    probe = load_font(100)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    widths = [d.textlength(ln, font=probe) for ln in lines]
    scale = max(0.05, target_width / max(1.0, max(widths)))
    size = max(8, int(100 * scale))
    font = load_font(size)
    pad = max(2, size // 6)
    line_h = int(size * 1.2)
    w = int(max(d.textlength(ln, font=font) for ln in lines)) + pad * 2
    h = line_h * len(lines) + pad * 2
    img = Image.new("RGBA", (max(1, w), max(1, h)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rgb = parse_color(color)
    dark = (0, 0, 0) if sum(rgb) > 380 else (255, 255, 255)
    for i, ln in enumerate(lines):
        x = (w - d.textlength(ln, font=font)) / 2
        y = pad + i * line_h
        if shadow:
            d.text((x + max(1, size // 24), y + max(1, size // 24)), ln, font=font, fill=dark + (110,))
        d.text((x, y), ln, font=font, fill=rgb + (255,))
    return img


def logo_mark(logo, target_width):
    logo = logo.convert("RGBA")
    ratio = target_width / max(1, logo.width)
    return logo.resize((max(1, int(logo.width * ratio)), max(1, int(logo.height * ratio))), Image.LANCZOS)


def with_opacity(mark, opacity):
    mark = mark.convert("RGBA")
    alpha = mark.getchannel("A").point(lambda a: int(a * max(0.0, min(1.0, opacity))))
    mark.putalpha(alpha)
    return mark


def place_xy(position, canvas, mark, margin):
    cw, ch = canvas
    mw, mh = mark
    col = {"left": margin, "": (cw - mw) // 2, "right": cw - mw - margin}
    row = {"top": margin, "": (ch - mh) // 2, "bottom": ch - mh - margin}
    p = position.lower()
    h = "left" if "left" in p else "right" if "right" in p else ""
    v = "top" if "top" in p else "bottom" if "bottom" in p else ""
    return col[h], row[v]


def apply_watermark(img, text="", logo=None, position="Bottom right", opacity=0.5, size_pct=25, margin_pct=2.5,
                    tile=False, angle=0, color="#ffffff", gap_pct=60):
    """`img` with a text and/or logo watermark. Same size as the original. Raises DecorError when there is no mark."""
    if not str(text).strip() and logo is None:
        raise DecorError("Type a text or choose a logo for the watermark.")
    base = img.convert("RGBA")
    w, h = base.size
    target = max(8, int(w * max(1, min(100, size_pct)) / 100))
    parts = []
    if logo is not None:
        parts.append(logo_mark(logo, target))
    if str(text).strip():
        parts.append(text_mark(text, color, target))
    if len(parts) == 2:                                           # logo above its text
        gap = max(2, parts[0].height // 8)
        mark = Image.new("RGBA", (max(p.width for p in parts), parts[0].height + gap + parts[1].height), (0, 0, 0, 0))
        mark.alpha_composite(parts[0], ((mark.width - parts[0].width) // 2, 0))
        mark.alpha_composite(parts[1], ((mark.width - parts[1].width) // 2, parts[0].height + gap))
    else:
        mark = parts[0]
    mark = with_opacity(mark, opacity)
    if angle % 360:
        mark = mark.rotate(angle, expand=True, resample=Image.BICUBIC)
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    if tile:
        gx = int(mark.width * (1 + gap_pct / 100))
        gy = int(mark.height * (1 + gap_pct / 100))
        gx, gy = max(8, gx), max(8, gy)
        rows = h // gy + 3
        for r in range(-1, rows):
            shift = (gx // 2) if r % 2 else 0
            for c in range(-1, w // gx + 3):
                layer.alpha_composite(*_clip(mark, c * gx + shift, r * gy, base.size))
    else:
        margin = int(min(w, h) * margin_pct / 100)
        x, y = place_xy(position, base.size, mark.size, margin)
        layer.alpha_composite(*_clip(mark, x, y, base.size))
    out = Image.alpha_composite(base, layer)
    return out if "A" in img.getbands() else out.convert("RGB")


def _clip(mark, x, y, size):
    """(the part of `mark` that lies on the canvas, its destination) for alpha_composite, which needs both inside."""
    w, h = size
    left, top = max(0, -x), max(0, -y)
    right, bottom = min(mark.width, w - x), min(mark.height, h - y)
    if right <= left or bottom <= top:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0)), (0, 0)
    return mark.crop((left, top, right, bottom)), (max(0, x), max(0, y))


def output_path(src, out_dir=None, suffix="_watermarked"):
    src = Path(src)
    folder = Path(out_dir) if out_dir else src.parent
    ext = src.suffix.lower() if src.suffix.lower() in READ_EXTS else ".png"
    return unique_path(folder / f"{src.stem}{suffix}{ext}")


def watermark_file(src, out_dir=None, **options):
    """Watermark one picture file; returns the new file. The original is never touched."""
    img = open_picture(src)
    dst = output_path(src, out_dir)
    if out_dir:
        Path(out_dir).mkdir(parents=True, exist_ok=True)
    save_like(apply_watermark(img, **options), dst)
    return dst


# ------------------------------------------------------------------ caption / meme text
def wrap_text(draw, text, font, max_width):
    lines = []
    for para in str(text).splitlines() or [""]:
        words = para.split()
        if not words:
            continue
        line = words[0]
        for word in words[1:]:
            if draw.textlength(line + " " + word, font=font) <= max_width:
                line += " " + word
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def fit_text(draw, text, max_width, max_height, start_size, style="impact", upper=True, min_size=10):
    """(font, lines) for the largest size <= start_size where the wrapped text fits in the box."""
    text = text.upper() if upper else text
    size = max(min_size, int(start_size))
    while True:
        font = load_font(size, style)
        lines = wrap_text(draw, text, font, max_width)
        too_wide = any(draw.textlength(ln, font=font) > max_width for ln in lines)
        height = len(lines) * int(size * 1.15)
        if (not too_wide and height <= max_height) or size <= min_size:
            return font, lines
        size = max(min_size, int(size * 0.92))


def draw_meme_text(draw, text, box, start_size, anchor, color, outline):
    x0, y0, x1, y1 = box
    font, lines = fit_text(draw, text, x1 - x0, y1 - y0, start_size)
    size = font.size if hasattr(font, "size") else int(start_size)
    line_h = int(size * 1.15)
    stroke = max(2, size // 9)
    total = line_h * len(lines)
    y = y0 if anchor == "top" else y1 - total
    for ln in lines:
        w = draw.textlength(ln, font=font)
        draw.text(((x0 + x1 - w) / 2, y), ln, font=font, fill=color, stroke_width=stroke, stroke_fill=outline)
        y += line_h


def caption_image(img, top="", bottom="", style="meme", size_pct=11, color="#ffffff", outline="#000000"):
    """The picture with text on it. style 'meme': big outlined capitals on the picture (top and bottom). style 'bar': the
    text sits on a white band added above / below the picture (so nothing is covered)."""
    if not str(top).strip() and not str(bottom).strip():
        raise DecorError("Type some text for the top or the bottom.")
    base = img.convert("RGBA") if style == "meme" else img.convert("RGB")
    w, h = base.size
    start = max(12, int(min(w, h * 1.6) * size_pct / 100))
    margin = max(4, int(w * 0.03))
    if style == "meme":
        canvas = base.copy()
        d = ImageDraw.Draw(canvas)
        rgb, edge = parse_color(color), parse_color(outline, (0, 0, 0))
        zone = int(h * 0.38)
        if str(top).strip():
            draw_meme_text(d, top, (margin, margin, w - margin, margin + zone), start, "top", rgb, edge)
        if str(bottom).strip():
            draw_meme_text(d, bottom, (margin, h - margin - zone, w - margin, h - margin), start, "bottom", rgb, edge)
        return canvas if "A" in img.getbands() else canvas.convert("RGB")
    bands = []
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    ink = parse_color(color if color not in ("#ffffff", "white") else "#000000", (0, 0, 0))
    for text in (top, bottom):
        if not str(text).strip():
            bands.append(None)
            continue
        font, lines = fit_text(probe, text, w - 2 * margin, int(h * 0.5), start * 0.7, "bold", upper=False)
        size = font.size if hasattr(font, "size") else int(start * 0.7)
        bands.append((font, lines, int(size * 1.2)))
    band_h = [0 if b is None else b[2] * len(b[1]) + margin * 2 for b in bands]
    canvas = Image.new("RGB", (w, h + sum(band_h)), (255, 255, 255))
    canvas.paste(base, (0, band_h[0]))
    d = ImageDraw.Draw(canvas)
    for index, b in enumerate(bands):
        if b is None:
            continue
        font, lines, line_h = b
        y = margin if index == 0 else band_h[0] + h + margin
        for ln in lines:
            tw = d.textlength(ln, font=font)
            d.text(((w - tw) / 2, y), ln, font=font, fill=ink)
            y += line_h
    return canvas


# ------------------------------------------------------------------ pictures <-> PDF
def _fitz():
    try:
        import pymupdf
        return pymupdf
    except ImportError:
        import fitz
        return fitz


def parse_pages(text, count):
    """'1-3, 5' -> [1, 2, 3, 5] (1-based, inside 1..count). Empty text = every page. Raises DecorError for nonsense."""
    text = (text or "").strip()
    if not text:
        return list(range(1, count + 1))
    pages = []
    for part in re.split(r"[,\s;]+", text):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)(?:\s*[-–]\s*(\d+))?", part)
        if not m:
            raise DecorError(f"I don't understand '{part}'. Use something like 1-3, 5.")
        a = int(m.group(1))
        b = int(m.group(2) or a)
        if a > b:
            a, b = b, a
        pages += [p for p in range(a, b + 1) if 1 <= p <= count]
    seen = []
    for p in pages:
        if p not in seen:
            seen.append(p)
    if not seen:
        raise DecorError(f"The PDF has {count} pages: none of those exist.")
    return seen


def _page_for(img_w, img_h, size_name, margin_pt, dpi):
    size = PAGE_SIZES.get(size_name)
    if size is None:
        return img_w * 72.0 / dpi, img_h * 72.0 / dpi, (0, 0, img_w * 72.0 / dpi, img_h * 72.0 / dpi)
    pw, ph = size
    if img_w > img_h:
        pw, ph = ph, pw
    box_w, box_h = pw - 2 * margin_pt, ph - 2 * margin_pt
    scale = min(box_w / img_w, box_h / img_h)
    w, h = img_w * scale, img_h * scale
    x, y = (pw - w) / 2, (ph - h) / 2
    return pw, ph, (x, y, x + w, y + h)


def picture_bytes(img, quality=88):
    if "A" in img.getbands():
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue()
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def images_to_pdf(paths, out, page="Same as the picture", margin_mm=0, dpi=150, quality=88, progress=None, cancelled=None):
    """One PDF with a page per picture, in the order given. Returns the path. Raises DecorError."""
    fitz = _fitz()
    paths = [Path(p) for p in paths]
    if not paths:
        raise DecorError("Add some pictures first.")
    out = Path(out)
    margin_pt = max(0.0, float(margin_mm)) * 72 / 25.4
    doc = fitz.open()
    try:
        for i, p in enumerate(paths):
            if cancelled is not None and cancelled():
                raise DecorError("Stopped.")
            img = open_picture(p)
            pw, ph, rect = _page_for(img.width, img.height, page, margin_pt, dpi)
            pg = doc.new_page(width=pw, height=ph)
            pg.insert_image(fitz.Rect(*rect), stream=picture_bytes(img, quality))
            if progress is not None:
                progress((i + 1) / len(paths))
        out.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(out), garbage=3, deflate=True)
    finally:
        doc.close()
    return out


def pdf_page_count(pdf):
    fitz = _fitz()
    try:
        with fitz.open(str(pdf)) as doc:
            if not doc.is_pdf:
                raise DecorError("That file isn't a PDF.")
            if doc.needs_pass:
                raise DecorError("That PDF is protected with a password.")
            return doc.page_count
    except DecorError:
        raise
    except Exception as e:                                         # noqa: BLE001
        raise DecorError(f"That file can't be opened as a PDF ({e.__class__.__name__}).") from None


def pdf_to_images(pdf, out_dir, fmt="png", dpi=150, pages=None, progress=None, cancelled=None):
    """Save the pages of a PDF as pictures (name_page_001.png ...). Returns the list of files."""
    fitz = _fitz()
    pdf, out_dir = Path(pdf), Path(out_dir)
    fmt = "jpg" if fmt.lower() in ("jpg", "jpeg") else "png"
    count = pdf_page_count(pdf)
    wanted = pages or list(range(1, count + 1))
    out_dir.mkdir(parents=True, exist_ok=True)
    made = []
    with fitz.open(str(pdf)) as doc:
        digits = max(3, len(str(count)))
        for i, number in enumerate(wanted):
            if cancelled is not None and cancelled():
                raise DecorError("Stopped.")
            pix = doc[number - 1].get_pixmap(dpi=int(dpi), alpha=False)
            dst = unique_path(out_dir / f"{pdf.stem}_page_{number:0{digits}d}.{fmt}")
            if fmt == "jpg":
                pix.save(str(dst), jpg_quality=92)
            else:
                pix.save(str(dst))
            made.append(dst)
            if progress is not None:
                progress((i + 1) / len(wanted))
    return made
