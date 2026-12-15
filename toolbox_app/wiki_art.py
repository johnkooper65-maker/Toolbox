"""The pictures of the Wiki tool's tiles, drawn with Pillow (no picture files, no logos: only original art that fits each wiki).

Every picture is TILE_W x TILE_H (twice the size the grid shows, so it stays sharp on a 4K screen). `preset_art(id)` gives the picture of
one of the four wikis that come with the tool; `generated_tile(name, url)` makes one for any other wiki (and is used when no picture can be found)."""
import colorsys
import hashlib
import math
import random
import urllib.parse

from PIL import Image, ImageDraw, ImageFilter, ImageFont

TILE_W, TILE_H = 368, 184
SS = 2                                                      # supersampling of the smooth pictures


def _font(size, bold=False):
    for name in (("segoeuib.ttf" if bold else "segoeui.ttf"), ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"), "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _has_glyph(font, ch):
    """True when `font` draws `ch` as a real letter (a missing one comes out as the same empty box as a character that does not exist)."""
    try:
        def mask(c):
            im = Image.new("L", (80, 80), 0)
            ImageDraw.Draw(im).text((10, 5), c, fill=255, font=font)
            return im.tobytes()
        return mask(ch) != mask("\uffff") and mask(ch) != mask("\U0010fffe")
    except Exception:                                            # noqa: BLE001
        return False


def _gradient(w, h, top, bottom):
    im = Image.new("RGB", (w, h), top)
    px = ImageDraw.Draw(im)
    for y in range(h):
        t = y / max(1, h - 1)
        px.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return im


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _pixels(w, h):
    """A small canvas (the pixel-art pictures are drawn at 1/4 size and blown up without smoothing)."""
    return Image.new("RGB", (w, h), (0, 0, 0))


# ------------------------------------------------------------------------------------------------ Wikipedia: books, a globe, letters
def art_wikipedia():
    w, h = TILE_W * SS, TILE_H * SS
    im = _gradient(w, h, _hex("#eef0f4"), _hex("#cfd5df"))
    d = ImageDraw.Draw(im, "RGBA")
    rnd = random.Random(7)
    f = _font(46 * SS // 2, True)
    scripts = "".join(ch for ch in "AΩあЖ字αאกअBéñßش한" if _has_glyph(f, ch)) or "AB"          # only letters the font really has (never an empty box)
    for i in range(26):
        x, y = rnd.randint(0, w), rnd.randint(0, int(h * 0.6))
        d.text((x, y), scripts[i % len(scripts)], fill=(60, 70, 90, rnd.randint(28, 70)), font=f)
    # a big globe
    cx, cy, r = int(w * 0.30), int(h * 0.50), int(h * 0.34)
    d.ellipse([cx - r + 6, cy - r + 10, cx + r + 6, cy + r + 10], fill=(0, 0, 0, 40))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(70, 120, 190, 255), outline=(30, 60, 110, 255), width=3 * SS)
    d.ellipse([cx - r * 0.7, cy - r * 0.8, cx + r * 0.1, cy - r * 0.15], fill=(255, 255, 255, 40))
    for k in (-0.6, -0.3, 0.0, 0.3, 0.6):                                              # latitudes
        yy = cy + r * k
        half = math.sqrt(max(0.0, r * r - (r * k) ** 2))
        d.line([cx - half, yy, cx + half, yy], fill=(255, 255, 255, 110), width=2 * SS)
    for k in (0.35, 0.7):                                                              # longitudes
        d.ellipse([cx - r * k, cy - r, cx + r * k, cy + r], outline=(255, 255, 255, 110), width=2 * SS)
    d.line([cx, cy - r, cx, cy + r], fill=(255, 255, 255, 110), width=2 * SS)
    for (ox, oy, rr) in ((-0.25, -0.2, 0.2), (0.25, 0.12, 0.17), (-0.05, 0.35, 0.12)):  # a few land masses
        d.ellipse([cx + r * (ox - rr), cy + r * (oy - rr * 0.8), cx + r * (ox + rr), cy + r * (oy + rr * 0.8)], fill=(120, 175, 110, 235))
    d.rectangle([cx - r * 0.5, cy + r + 8, cx + r * 0.5, cy + r + 20 * SS // 2], fill=(90, 70, 50, 255))
    d.rectangle([cx - r * 0.75, cy + r + 18 * SS // 2, cx + r * 0.75, cy + r + 28 * SS // 2], fill=(70, 52, 36, 255))
    # an open book
    bx, by, bw, bh = int(w * 0.50), int(h * 0.30), int(w * 0.42), int(h * 0.52)
    d.polygon([(bx, by + 10), (bx + bw / 2, by + 24), (bx + bw / 2, by + bh), (bx, by + bh - 14)], fill=(0, 0, 0, 40))
    d.polygon([(bx, by), (bx + bw / 2, by + 16), (bx + bw / 2, by + bh - 10), (bx, by + bh - 26)], fill=(250, 246, 236, 255), outline=(120, 110, 90, 255))
    d.polygon([(bx + bw, by), (bx + bw / 2, by + 16), (bx + bw / 2, by + bh - 10), (bx + bw, by + bh - 26)], fill=(244, 240, 228, 255), outline=(120, 110, 90, 255))
    for k in range(7):
        t = 0.22 + k * 0.1
        yl = by + bh * t
        d.line([bx + 14 * SS, yl, bx + bw / 2 - 12 * SS, yl + 12 * SS - (k * 1.2)], fill=(90, 90, 100, 150), width=2 * SS)
        d.line([bx + bw / 2 + 12 * SS, yl + 12 * SS - (k * 1.2), bx + bw - 14 * SS, yl], fill=(90, 90, 100, 150), width=2 * SS)
    d.rectangle([bx + 18 * SS, by + bh * 0.1, bx + 56 * SS, by + bh * 0.1 + 14 * SS], fill=(60, 70, 90, 170))
    d.polygon([(bx + bw * 0.74, by + 6), (bx + bw * 0.80, by + 8), (bx + bw * 0.80, by + bh * 0.42), (bx + bw * 0.77, by + bh * 0.37), (bx + bw * 0.74, by + bh * 0.42)], fill=(190, 50, 50, 255))
    return im.resize((TILE_W, TILE_H), Image.LANCZOS)


# ------------------------------------------------------------------------------------------------ Terraria: a block world in pixels
def art_terraria():
    w, h = TILE_W // 4, TILE_H // 4
    im = _gradient(w, h, _hex("#2f6fd0"), _hex("#a8dcff"))
    d = ImageDraw.Draw(im)
    rnd = random.Random(3)
    for _ in range(14):                                                                 # stars fade in at the top
        d.point((rnd.randint(0, w - 1), rnd.randint(0, 8)), fill=_hex("#e8f4ff"))
    d.rectangle([68, 5, 75, 12], fill=_hex("#fff2a0"))                                  # sun
    d.rectangle([66, 7, 77, 10], fill=_hex("#fff2a0"))
    d.rectangle([69, 3, 74, 14], fill=_hex("#fff2a0"))
    for cx, cy in ((10, 8), (38, 5), (52, 12)):                                         # blocky clouds
        for dx, dy, ww in ((0, 0, 9), (2, -2, 5), (-2, 2, 11)):
            d.rectangle([cx + dx, cy + dy, cx + dx + ww, cy + dy + 1], fill=_hex("#ffffff"))
    ground = 28
    heights = [ground + int(3 * math.sin(x / 9.0) + 2 * math.sin(x / 4.0)) for x in range(w)]
    for x in range(w):
        top = heights[x]
        d.line([(x, top), (x, h)], fill=_hex("#8b5a2b"))                                # dirt
        d.point((x, top), fill=_hex("#6fd35a"))                                         # grass
        d.point((x, top + 1), fill=_hex("#3fa34d"))
        for y in range(top + 3, h):
            r = rnd.random()
            if y > top + 12:
                d.point((x, y), fill=_hex("#6b6f78") if r < 0.8 else _hex("#555963"))   # stone below
            elif r < 0.12:
                d.point((x, y), fill=_hex("#6f4520"))
    for (ox, oy, colour) in ((12, 10, "#e9884a"), (13, 10, "#e9884a"), (40, 14, "#f6d44a"), (41, 15, "#f6d44a"), (66, 12, "#4ac8ff"), (65, 13, "#4ac8ff"), (28, 17, "#f6d44a"), (80, 15, "#e9884a")):
        y = heights[min(w - 1, ox)] + oy
        d.rectangle([ox, y, ox + 1, y + 1], fill=_hex(colour))
    tx = 22                                                                             # a tree
    base = heights[tx]
    d.rectangle([tx, base - 14, tx + 2, base - 1], fill=_hex("#6b4423"))
    for dy, ww in ((-22, 4), (-20, 7), (-18, 9), (-16, 9), (-14, 7), (-12, 4)):
        d.rectangle([tx + 1 - ww // 2 - 1, base + dy + 6, tx + 1 + ww // 2 + 1, base + dy + 7], fill=_hex("#2f8f3a") if dy % 4 else _hex("#3fae4a"))
    tx = 56                                                                             # a torch with a glow
    base = heights[tx]
    d.rectangle([tx, base - 6, tx + 1, base - 1], fill=_hex("#8b5a2b"))
    d.rectangle([tx - 1, base - 9, tx + 2, base - 6], fill=_hex("#ffb02e"))
    d.rectangle([tx, base - 11, tx + 1, base - 8], fill=_hex("#fff2a0"))
    bx = 78                                                                             # a little house of wood blocks
    base = heights[bx]
    d.rectangle([bx - 6, base - 9, bx + 6, base - 1], fill=_hex("#a9763f"))
    d.polygon([(bx - 8, base - 9), (bx, base - 15), (bx + 8, base - 9)], fill=_hex("#7a4a22"))
    d.rectangle([bx - 2, base - 6, bx + 1, base - 1], fill=_hex("#5a3516"))
    d.rectangle([bx + 3, base - 7, bx + 5, base - 5], fill=_hex("#9ad8ff"))
    d.line([(8, 27), (15, 17)], fill=_hex("#8b5a2b"), width=1)                          # a pickaxe stuck in the ground
    d.line([(7, 27), (14, 17)], fill=_hex("#6b4423"), width=1)
    d.rectangle([10, 15, 19, 16], fill=_hex("#c9d3dc"))
    d.rectangle([9, 16, 10, 17], fill=_hex("#aeb9c4"))
    d.rectangle([19, 16, 20, 17], fill=_hex("#aeb9c4"))
    return im.resize((TILE_W, TILE_H), Image.NEAREST)


# ------------------------------------------------------------------------------------------------ Stardew Valley: a farm in pixels
def art_stardew():
    w, h = TILE_W // 4, TILE_H // 4
    im = _gradient(w, h, _hex("#8fd0f0"), _hex("#fbeec2"))
    d = ImageDraw.Draw(im)
    rnd = random.Random(11)
    d.rectangle([66, 4, 73, 11], fill=_hex("#ffd84a"))                                  # sun
    d.rectangle([64, 6, 75, 9], fill=_hex("#ffd84a"))
    for cx, cy in ((12, 7), (44, 10)):
        for dx, dy, ww in ((0, 0, 10), (3, -2, 5), (-3, 2, 12)):
            d.rectangle([cx + dx, cy + dy, cx + dx + ww, cy + dy + 1], fill=_hex("#ffffff"))
    for x in range(w):                                                                  # far hills, then the meadow
        hill = 22 + int(3 * math.sin(x / 11.0))
        d.line([(x, hill), (x, h)], fill=_hex("#5aa13f"))
    d.rectangle([0, 27, w, h], fill=_hex("#6cc04a"))
    for _ in range(40):
        d.point((rnd.randint(0, w - 1), rnd.randint(27, 36)), fill=_hex("#58a83c"))
    hx = 20                                                                             # the farmhouse
    d.rectangle([hx, 17, hx + 20, 28], fill=_hex("#b57b45"))
    for y in range(18, 28, 3):
        d.line([(hx, y), (hx + 20, y)], fill=_hex("#9a6636"))
    d.polygon([(hx - 3, 18), (hx + 10, 8), (hx + 23, 18)], fill=_hex("#c4423a"))
    d.polygon([(hx - 3, 18), (hx + 10, 9), (hx + 23, 18), (hx + 20, 18), (hx + 10, 12), (hx, 18)], fill=_hex("#a5332d"))
    d.rectangle([hx + 3, 21, hx + 7, 28], fill=_hex("#5a3516"))
    d.rectangle([hx + 11, 20, hx + 17, 25], fill=_hex("#a8e0ff"))
    d.line([(hx + 14, 20), (hx + 14, 25)], fill=_hex("#8a5a2b"))
    d.rectangle([hx + 15, 5, hx + 17, 11], fill=_hex("#8a5a2b"))                        # chimney
    for fx in range(46, 92, 4):                                                         # a fence
        d.rectangle([fx, 24, fx + 1, 29], fill=_hex("#a9763f"))
    d.line([(46, 25), (90, 25)], fill=_hex("#c8924f"))
    d.line([(46, 28), (90, 28)], fill=_hex("#c8924f"))
    for row, y in enumerate((33, 38, 43)):                                              # tilled soil with crops
        d.rectangle([2, y, w - 3, y + 2], fill=_hex("#7a4e2a"))
        for x in range(5 + (row % 2) * 3, w - 6, 8):
            kind = (x + row) % 3
            if kind == 0:                                                               # parsnip leaves
                d.rectangle([x, y - 3, x, y], fill=_hex("#58b04a"))
                d.rectangle([x - 2, y - 2, x - 1, y - 1], fill=_hex("#7bd35e"))
                d.rectangle([x + 1, y - 2, x + 2, y - 1], fill=_hex("#7bd35e"))
            elif kind == 1:                                                             # pumpkin
                d.rectangle([x - 2, y - 3, x + 2, y], fill=_hex("#f08a1c"))
                d.rectangle([x, y - 4, x, y - 4], fill=_hex("#3f8f3a"))
            else:                                                                       # sunflower
                d.rectangle([x, y - 5, x, y], fill=_hex("#3f8f3a"))
                d.rectangle([x - 1, y - 7, x + 1, y - 5], fill=_hex("#ffd13a"))
                d.point((x, y - 6), fill=_hex("#6b3f1a"))
    return im.resize((TILE_W, TILE_H), Image.NEAREST)


# ------------------------------------------------------------------------------------------------ Abiotic Factor: a lab corridor
def art_abiotic():
    w, h = TILE_W * SS, TILE_H * SS
    im = _gradient(w, h, _hex("#0a1d24"), _hex("#14434d"))
    d = ImageDraw.Draw(im, "RGBA")
    vx, vy = w * 0.5, h * 0.45                                                          # the corridor goes away to one point
    d.polygon([(0, 0), (vx - 36 * SS, vy - 24 * SS), (vx - 36 * SS, vy + 24 * SS), (0, h)], fill=(14, 52, 60, 255))     # left wall
    d.polygon([(w, 0), (vx + 36 * SS, vy - 24 * SS), (vx + 36 * SS, vy + 24 * SS), (w, h)], fill=(12, 46, 54, 255))     # right wall
    d.polygon([(0, 0), (w, 0), (vx + 36 * SS, vy - 24 * SS), (vx - 36 * SS, vy - 24 * SS)], fill=(8, 30, 38, 255))      # ceiling
    d.polygon([(0, h), (w, h), (vx + 36 * SS, vy + 24 * SS), (vx - 36 * SS, vy + 24 * SS)], fill=(20, 38, 42, 255))     # floor
    for k in range(1, 6):                                                               # ribs along the walls
        t = k / 6.0
        x0, x1 = vx - 36 * SS - (vx - 36 * SS) * (1 - t) ** 1.6, vx + 36 * SS + (w - vx - 36 * SS) * (1 - t) ** 1.6
        y0, y1 = vy - 24 * SS - (vy - 24 * SS) * (1 - t) ** 1.6, vy + 24 * SS + (h - vy - 24 * SS) * (1 - t) ** 1.6
        d.line([x0, y0, x0, y1], fill=(0, 0, 0, 90), width=3 * SS)
        d.line([x1, y0, x1, y1], fill=(0, 0, 0, 90), width=3 * SS)
        lw = max(4, int((18 + 70 * (1 - t) ** 1.4) * SS / 2))
        ly = y0 + 2 * SS
        d.rectangle([vx - lw, ly, vx + lw, ly + 5 * SS], fill=(214, 255, 238, 235))      # a ceiling light
        d.polygon([(vx - lw, ly + 5 * SS), (vx + lw, ly + 5 * SS), (vx + lw * 2.2, ly + 50 * SS), (vx - lw * 2.2, ly + 50 * SS)], fill=(190, 255, 225, 22))
    stripe = 26 * SS                                                                    # hazard stripes along the floor edge
    for i in range(-2, w // stripe + 3):
        x = i * stripe
        d.polygon([(x, h), (x + stripe // 2, h), (x + stripe // 2 + 14 * SS, h - 14 * SS), (x + 14 * SS, h - 14 * SS)], fill=(244, 196, 30, 255))
    d.rectangle([vx - 30 * SS, vy - 20 * SS, vx + 30 * SS, vy + 22 * SS], fill=(4, 14, 18, 255), outline=(244, 196, 30, 255), width=2 * SS)   # a door at the end
    d.rectangle([vx - 22 * SS, vy - 14 * SS, vx + 22 * SS, vy + 22 * SS], fill=(26, 90, 100, 255))
    d.line([vx, vy - 14 * SS, vx, vy + 22 * SS], fill=(5, 20, 24, 255), width=3 * SS)
    d.ellipse([vx - 7 * SS, vy - 7 * SS, vx + 7 * SS, vy + 7 * SS], fill=(244, 196, 30, 255))
    for ang in (90, 210, 330):                                                          # a radiation sign on the door
        d.pieslice([vx - 6 * SS, vy - 6 * SS, vx + 6 * SS, vy + 6 * SS], ang - 30, ang + 30, fill=(10, 20, 24, 255))
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([vx - 70 * SS, vy - 46 * SS, vx + 70 * SS, vy + 60 * SS], fill=(120, 255, 210, 70))
    im = Image.alpha_composite(im.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(14 * SS))).convert("RGB")
    d = ImageDraw.Draw(im, "RGBA")
    fx, fy = int(w * 0.17), int(h * 0.72)                                               # a glowing flask in front
    d.polygon([(fx - 8 * SS, fy - 46 * SS), (fx + 8 * SS, fy - 46 * SS), (fx + 8 * SS, fy - 24 * SS), (fx + 30 * SS, fy + 12 * SS), (fx - 30 * SS, fy + 12 * SS), (fx - 8 * SS, fy - 24 * SS)],
              fill=(210, 245, 240, 70), outline=(220, 255, 250, 230))
    d.polygon([(fx - 20 * SS, fy - 6 * SS), (fx + 20 * SS, fy - 6 * SS), (fx + 30 * SS, fy + 12 * SS), (fx - 30 * SS, fy + 12 * SS)], fill=(90, 255, 140, 220))
    d.ellipse([fx - 8 * SS, fy - 2 * SS, fx - 2 * SS, fy + 4 * SS], fill=(220, 255, 230, 200))
    d.rectangle([fx - 10 * SS, fy - 50 * SS, fx + 10 * SS, fy - 45 * SS], fill=(140, 110, 80, 255))
    hx, hy, hr = int(w * 0.80), int(h * 0.66), int(h * 0.20)                            # a helmet and visor
    d.ellipse([hx - hr, hy - hr, hx + hr, hy + hr], fill=(226, 232, 236, 255), outline=(60, 80, 90, 255), width=3 * SS)
    d.rounded_rectangle([hx - hr * 0.72, hy - hr * 0.42, hx + hr * 0.72, hy + hr * 0.42], radius=int(hr * 0.3), fill=(20, 50, 60, 255), outline=(120, 190, 200, 255), width=2 * SS)
    d.arc([hx - hr * 0.6, hy - hr * 0.34, hx + hr * 0.6, hy + hr * 0.34], 200, 290, fill=(200, 255, 245, 220), width=3 * SS)
    d.rectangle([hx - hr * 0.5, hy + hr * 0.9, hx + hr * 0.5, hy + hr * 1.5], fill=(226, 232, 236, 255))
    return im.resize((TILE_W, TILE_H), Image.LANCZOS)


PRESET_ART = {"wikipedia": art_wikipedia, "terraria": art_terraria, "stardew": art_stardew, "abiotic": art_abiotic}


def preset_art(preset_id):
    """The picture (PIL image, TILE_W x TILE_H) of a preset wiki, or None for an id that is not one."""
    fn = PRESET_ART.get(preset_id)
    return fn() if fn else None


# ------------------------------------------------------------------------------------------------ any other wiki
def host_of(url):
    host = urllib.parse.urlsplit(url if "://" in url else "https://" + url).hostname or ""
    return host[4:] if host.startswith("www.") else host


def tile_hue(name, url):
    digest = hashlib.sha256((host_of(url) or name).lower().encode("utf-8")).digest()
    return digest[0] / 255.0, digest[1] / 255.0


def generated_tile(name, url):
    """A picture for a wiki that has none: a colour taken from its address, a pattern and the first letter of its name."""
    hue, var = tile_hue(name, url)
    w, h = TILE_W * SS, TILE_H * SS
    top = tuple(int(c * 255) for c in colorsys.hsv_to_rgb(hue, 0.55, 0.55))
    bottom = tuple(int(c * 255) for c in colorsys.hsv_to_rgb((hue + 0.08 + var * 0.1) % 1.0, 0.7, 0.28))
    im = _gradient(w, h, top, bottom).convert("RGBA")
    d = ImageDraw.Draw(im, "RGBA")
    rnd = random.Random(int(hue * 1e6))
    for _ in range(9):                                                                  # soft rings
        x, y, r = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(30, 120) * SS
        d.ellipse([x - r, y - r, x + r, y + r], outline=(255, 255, 255, 26), width=3 * SS)
    cx, cy, r = w // 2, h // 2 - 4 * SS, 52 * SS
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 235))
    letter = (name.strip()[:1] or host_of(url)[:1] or "W").upper()
    f = _font(int(r * 1.25), True)
    box = d.textbbox((0, 0), letter, font=f)
    d.text((cx - (box[0] + box[2]) / 2, cy - (box[1] + box[3]) / 2), letter, font=f, fill=tuple(int(c * 255) for c in colorsys.hsv_to_rgb(hue, 0.7, 0.4)) + (255,))
    return im.convert("RGB").resize((TILE_W, TILE_H), Image.LANCZOS)


def fit_cover(im, w=TILE_W, h=TILE_H):
    """A picture cropped to the tile's shape (it fills the whole tile)."""
    im = im.convert("RGB")
    scale = max(w / im.width, h / im.height)
    new = im.resize((max(w, int(round(im.width * scale))), max(h, int(round(im.height * scale)))), Image.LANCZOS)
    x, y = (new.width - w) // 2, (new.height - h) // 2
    return new.crop((x, y, x + w, y + h))


def icon_tile(icon, name, url):
    """A small picture (a site icon) is put on a coloured background in the middle, not blown up."""
    base = generated_tile("", url).filter(ImageFilter.GaussianBlur(10))
    ic = icon.convert("RGBA")
    side = 112
    scale = side / max(ic.width, ic.height)
    ic = ic.resize((max(1, int(ic.width * scale)), max(1, int(ic.height * scale))), Image.LANCZOS if scale < 1 else Image.BICUBIC)
    plate = Image.new("RGBA", (side + 28, side + 28), (255, 255, 255, 235))
    pd = ImageDraw.Draw(plate)
    pd.rounded_rectangle([0, 0, plate.width - 1, plate.height - 1], radius=22, outline=(255, 255, 255, 255), fill=(255, 255, 255, 235))
    out = base.convert("RGBA")
    px, py = (TILE_W - plate.width) // 2, (TILE_H - plate.height) // 2
    mask = Image.new("L", plate.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, plate.width - 1, plate.height - 1], radius=22, fill=255)
    out.paste(plate, (px, py), mask)
    out.paste(ic, (px + (plate.width - ic.width) // 2, py + (plate.height - ic.height) // 2), ic)
    return out.convert("RGB")
