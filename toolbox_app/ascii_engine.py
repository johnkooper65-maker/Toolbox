"""ASCII Art Generator engine: turns a picture into text (plain, or with a colour for every character) and saves it
as .txt, .html or a picture (.png). Nothing here touches the screen."""
import html
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

# name -> characters from darkest to lightest-ink (the first character is used for the paper colour)
CHARSETS = {
    "Classic": " .:-=+*#%@",
    "Detailed": " .'`^\",:;Il!i><~+_-?][}{1)(|\\/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$",
    "Blocks": " ░▒▓█",
    "Simple": " .oO@",
    "Binary": " 01",
    "Dots": " ⠂⠒⠶⠿⣿",
    "Letters": " .-ivlcaoeDGWM",
}
CUSTOM = "Custom..."
DEFAULT_CHARSET = "Classic"
CHAR_ASPECT = 0.5            # a character cell is about twice as tall as it is wide
MAX_WIDTH, MIN_WIDTH = 400, 10
MAX_PIXELS = 400_000_000      # refuse absurd pictures before they eat all memory
_FONTS = ("consola.ttf", "Consolas.ttf", "cour.ttf", "DejaVuSansMono.ttf", "LiberationMono-Regular.ttf",
          "Menlo.ttc", "Courier New.ttf")


class AsciiError(Exception):
    """A problem that can be shown to the person as written."""


def open_image(path):
    """Open any picture Pillow understands, flatten transparency onto white, fix the camera rotation."""
    try:
        with Image.open(path) as im:
            if im.size[0] * im.size[1] > MAX_PIXELS:
                raise AsciiError("That picture is far too big to open.")
            im.seek(0)
            im = ImageOps.exif_transpose(im)
            im.load()
            im = im.convert("RGBA")
    except AsciiError:
        raise
    except Exception as e:                           # noqa: BLE001 - not a picture, damaged...
        raise AsciiError(f"That file isn't a picture Toolbox can open ({e.__class__.__name__}).") from None
    paper = Image.new("RGBA", im.size, (255, 255, 255, 255))
    return Image.alpha_composite(paper, im).convert("RGB")


def ramp_for(name, custom=""):
    """The character ramp for a charset name (or the person's own characters, ordered dark to light as typed)."""
    if name == CUSTOM:
        chars = "".join(dict.fromkeys(custom or ""))
        if len(chars) < 2:
            raise AsciiError("Type at least two different characters for your own set.")
        return chars
    return CHARSETS.get(name, CHARSETS[DEFAULT_CHARSET])


def convert(image, width=100, ramp=None, invert=False, contrast=1.0, brightness=1.0, color=False,
            aspect=CHAR_ASPECT, dark_background=True):
    """Convert a PIL image to ASCII. Returns {"lines": [str], "colors": [[(r,g,b)]] or None, "width", "height"}.
    `ramp` runs from the darkest picture area to the lightest (reversed internally for a dark screen: bright
    pixels get the 'inkiest' characters). `invert` flips it."""
    ramp = ramp or CHARSETS[DEFAULT_CHARSET]
    if len(ramp) < 2:
        raise AsciiError("The character set needs at least two characters.")
    width = max(MIN_WIDTH, min(MAX_WIDTH, int(width)))
    w, h = image.size
    if w < 1 or h < 1:
        raise AsciiError("The picture is empty.")
    rows = max(1, int(round(h / w * width * aspect)))
    small = image.convert("RGB").resize((width, rows), Image.LANCZOS)
    if contrast != 1.0:
        small = ImageEnhance.Contrast(small).enhance(contrast)
    if brightness != 1.0:
        small = ImageEnhance.Brightness(small).enhance(brightness)
    gray = small.convert("L")
    chars = ramp if dark_background else ramp[::-1]
    if invert:
        chars = chars[::-1]
    n = len(chars)
    px, cpx = gray.load(), small.load()
    lines, colors = [], []
    for y in range(rows):
        row, crow = [], []
        for x in range(width):
            row.append(chars[min(n - 1, px[x, y] * n // 256)])
            if color:
                crow.append(cpx[x, y])
        lines.append("".join(row))
        if color:
            colors.append(crow)
    return {"lines": lines, "colors": colors if color else None, "width": width, "height": rows}


def to_text(result):
    return "\n".join(line.rstrip() for line in result["lines"]) + "\n"


DISCORD_LIMIT, DISCORD_NITRO_LIMIT = 2000, 4000     # characters in one message (longer text becomes message.txt)
FENCE = "```"
DISCORD_SLACK = 60                                  # Discord must never turn the paste into message.txt, so stay clearly under its limit


def discord_text(result):
    """The art ready to paste into Discord: inside a code block so the spacing stays."""
    return f"{FENCE}\n{to_text(result)}{FENCE}"


def discord_width(image_size, limit=DISCORD_LIMIT, aspect=CHAR_ASPECT):
    """The widest picture (in characters) whose pasted text, code block included, still fits in one Discord message
    instead of turning into a message.txt file."""
    w, h = image_size
    if w < 1 or h < 1:
        raise AsciiError("The picture is empty.")
    budget = limit - len(FENCE) * 2 - 1 - DISCORD_SLACK  # the fences and the new lines around the art, and some room to spare

    def size(width):                                      # characters a picture this wide takes (never more)
        rows = max(1, int(round(h / w * width * aspect)))
        return (width + 2) * rows                         # a line break counts as two: Windows pastes it as CR+LF

    if size(MIN_WIDTH) > budget:
        raise AsciiError("That picture is too tall and thin to fit in one Discord message.")
    lo, hi = MIN_WIDTH, MAX_WIDTH
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if size(mid) <= budget:
            lo = mid
        else:
            hi = mid - 1
    return lo


def to_html(result, dark=True, font_px=8):
    """A self-contained web page with the art (coloured characters when the result has colours)."""
    bg, fg = ("#000000", "#e6e6e6") if dark else ("#ffffff", "#111111")
    out = [f"<!DOCTYPE html><meta charset='utf-8'><title>ASCII art</title><body style='margin:0;background:{bg}'>",
           f"<pre style=\"font:{font_px}px/{int(font_px * 1.1)}px Consolas,'Courier New',monospace;"
           f"letter-spacing:0;color:{fg};margin:12px\">"]
    colors = result.get("colors")
    for y, line in enumerate(result["lines"]):
        if colors:
            parts = []
            for x, ch in enumerate(line):
                r, g, b = colors[y][x]
                parts.append(f"<span style='color:#{r:02x}{g:02x}{b:02x}'>{html.escape(ch)}</span>")
            out.append("".join(parts))
        else:
            out.append(html.escape(line))
    out.append("</pre>")
    return "\n".join(out)


def find_font(size):
    for name in _FONTS:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:                                  # old Pillow
        return ImageFont.load_default()


def to_image(result, dark=True, font_size=12):
    """Draw the art as a picture (PNG). Characters are drawn one by one so wide letters can't shift the grid."""
    font = find_font(font_size)
    try:
        cw = max(1, int(round(font.getlength("M"))))
    except AttributeError:
        cw = max(1, font.getsize("M")[0])
    ch = max(1, int(font_size * 1.15))
    w, h = result["width"], result["height"]
    if w * cw * h * ch > 200_000_000:
        raise AsciiError("That would be an enormous picture. Use a smaller width.")
    bg, fg = ((0, 0, 0), (230, 230, 230)) if dark else ((255, 255, 255), (20, 20, 20))
    im = Image.new("RGB", (w * cw, h * ch), bg)
    d = ImageDraw.Draw(im)
    colors = result.get("colors")
    for y, line in enumerate(result["lines"]):
        if not colors:
            d.text((0, y * ch), line, fill=fg, font=font) if cw * len(line) < 4000 else None
            if cw * len(line) >= 4000:
                for x, c in enumerate(line):
                    d.text((x * cw, y * ch), c, fill=fg, font=font)
            continue
        for x, c in enumerate(line):
            if c != " ":
                d.text((x * cw, y * ch), c, fill=colors[y][x], font=font)
    return im


def save(result, path, dark=True, font_size=12):
    """Write the art to `path`; the format comes from the ending (.txt .html .png .jpg)."""
    path = Path(path)
    ext = path.suffix.lower()
    try:
        if ext in (".htm", ".html"):
            path.write_text(to_html(result, dark), encoding="utf-8")
        elif ext in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
            to_image(result, dark, font_size).save(path)
        else:
            path.write_text(to_text(result), encoding="utf-8")
    except OSError as e:
        raise AsciiError(f"It couldn't be saved there ({e.strerror or e.__class__.__name__}).") from None
    return path
