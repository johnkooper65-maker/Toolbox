"""Cursor skins for inside the Toolbox (unlocked by a secret, then Settings > Appearance).

Every skin is drawn here (no picture files shipped), saved as a real Windows .cur file in DATA_DIR/cursor_skins and handed to Tk
(`cursor="@file.cur"`), so it is the real pointer: it follows the mouse with no lag. The default pointer is always one pick away."""
import math
import os
import struct

from toolbox_app.core import DATA_DIR

SKIN_DIR = os.path.join(DATA_DIR, "cursor_skins")
SIZE = 32
BIG = 128                                   # drawn four times as large, then scaled down (smooth edges)
SETTING = "cursor_skin"                     # the chosen skin's id ("" = the normal pointer)
UNLOCK_SETTING = "secret_cursor"

OUTLINE = (20, 20, 28, 255)


def _canvas():
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (BIG, BIG), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def _poly(d, pts, fill, outline=OUTLINE, w=5):
    d.polygon(pts, fill=fill, outline=outline)
    d.line(list(pts) + [pts[0]], fill=outline, width=w, joint="curve")


def _arrow_pts(dx=0, dy=0, s=1.0):
    base = [(8, 6), (8, 96), (30, 76), (46, 114), (64, 106), (48, 70), (80, 70)]
    return [(x * s + dx, y * s + dy) for x, y in base]


def s_pixel_arrow(d):
    cells = ["X.........", "XX........", "XXX.......", "XXXX......", "XXXXX.....", "XXXXXX....", "XXXXXXX...", "XXXXXXXX..",
             "XXXXXXXXX.", "XXXXX.....", "XX.XX.....", "X..XX.....", "...XX.....", "....XX...."]
    u = 8
    for r, row in enumerate(cells):
        for c, ch in enumerate(row):
            if ch == "X":
                d.rectangle((6 + c * u, 6 + r * u, 6 + c * u + u - 1, 6 + r * u + u - 1), fill=(255, 255, 255, 255))
    for r, row in enumerate(cells):
        for c, ch in enumerate(row):
            if ch == "X":
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    rr, cc = r + dr, c + dc
                    inside = 0 <= rr < len(cells) and 0 <= cc < len(cells[rr]) and cells[rr][cc] == "X"
                    if not inside:
                        x0, y0 = 6 + c * u, 6 + r * u
                        if dr == -1: d.rectangle((x0, y0 - 3, x0 + u, y0), fill=OUTLINE)
                        if dr == 1: d.rectangle((x0, y0 + u, x0 + u, y0 + u + 3), fill=OUTLINE)
                        if dc == -1: d.rectangle((x0 - 3, y0, x0, y0 + u), fill=OUTLINE)
                        if dc == 1: d.rectangle((x0 + u, y0, x0 + u + 3, y0 + u), fill=OUTLINE)


def s_gold_arrow(d):
    _poly(d, _arrow_pts(), (255, 200, 40, 255))
    d.polygon([(14, 24), (14, 80), (28, 68)], fill=(255, 238, 150, 255))


def s_neon_arrow(d):
    for w, a in ((14, 50), (9, 90)):
        d.line(_arrow_pts() + [_arrow_pts()[0]], fill=(0, 240, 255, a), width=w, joint="curve")
    _poly(d, _arrow_pts(), (10, 18, 40, 255), outline=(0, 240, 255, 255), w=5)


def s_sword(d):
    _poly(d, [(6, 6), (14, 30), (92, 108), (108, 92), (30, 14)], (210, 220, 235, 255))
    d.line([(10, 10), (96, 96)], fill=(250, 252, 255, 255), width=5)
    _poly(d, [(78, 98), (98, 78), (116, 96), (96, 116)], (190, 140, 40, 255))
    d.line([(100, 100), (122, 122)], fill=(120, 70, 30, 255), width=14)
    d.ellipse((112, 112, 126, 126), fill=(200, 160, 50, 255), outline=OUTLINE, width=4)


def s_pickaxe(d):
    d.line([(24, 24), (112, 112)], fill=(140, 90, 40, 255), width=14)
    d.line([(24, 24), (112, 112)], fill=OUTLINE, width=2)
    _poly(d, [(8, 8), (44, 12), (84, 38), (92, 60), (60, 50), (40, 30)], (160, 170, 180, 255))


def s_wand(d):
    d.line([(26, 26), (112, 112)], fill=OUTLINE, width=16)
    d.line([(28, 28), (104, 104)], fill=(40, 40, 50, 255), width=9)
    d.line([(28, 28), (46, 46)], fill=(255, 255, 255, 255), width=9)
    for cx, cy, r in ((14, 14, 14), (30, 6, 6), (6, 32, 6)):
        d.polygon([(cx, cy - r), (cx + r * .3, cy - r * .3), (cx + r, cy), (cx + r * .3, cy + r * .3), (cx, cy + r),
                   (cx - r * .3, cy + r * .3), (cx - r, cy), (cx - r * .3, cy - r * .3)], fill=(255, 235, 120, 255))


def s_saber(d):
    for w, col in ((26, (60, 120, 255, 70)), (16, (90, 160, 255, 140))):
        d.line([(14, 14), (96, 96)], fill=col, width=w)
    d.line([(14, 14), (96, 96)], fill=(235, 245, 255, 255), width=8)
    d.line([(96, 96), (122, 122)], fill=OUTLINE, width=16)
    d.line([(98, 98), (120, 120)], fill=(150, 150, 160, 255), width=10)


def s_banana(d):
    _poly(d, [(8, 10), (30, 6), (60, 40), (96, 70), (116, 70), (122, 90), (92, 116), (50, 100), (20, 60)], (255, 224, 60, 255))
    d.line([(16, 16), (60, 60), (100, 96)], fill=(220, 180, 30, 255), width=4)
    d.rectangle((6, 4, 22, 14), fill=(110, 80, 30, 255), outline=OUTLINE)


def s_carrot(d):
    _poly(d, [(40, 30), (60, 20), (118, 100), (104, 116), (24, 56)], (255, 140, 30, 255))
    for a, b in (((46, 44), (66, 36)), ((62, 62), (82, 54)), ((80, 80), (98, 72))):
        d.line([a, b], fill=(210, 100, 20, 255), width=4)
    for pts in ([(40, 30), (6, 6), (24, 34)], [(40, 30), (10, 28), (30, 44)], [(40, 30), (28, 4), (50, 24)]):
        _poly(d, pts, (70, 190, 70, 255), w=3)


def s_fish(d):
    _poly(d, [(6, 6), (50, 24), (92, 56), (112, 36), (118, 84), (92, 70), (50, 100), (26, 64)], (90, 170, 255, 255))
    d.ellipse((24, 22, 36, 34), fill=(255, 255, 255, 255), outline=OUTLINE, width=3)
    d.ellipse((28, 26, 33, 31), fill=OUTLINE)


def s_plane(d):
    _poly(d, [(6, 6), (118, 50), (74, 70), (60, 116), (46, 74)], (255, 255, 255, 255))
    d.line([(6, 6), (74, 70)], fill=(170, 180, 200, 255), width=4)


def s_heart(d):
    pts = []
    for i in range(0, 360, 6):
        t = math.radians(i)
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((12 + (x + 17) * 3.0, 8 + (y + 17) * 3.0))
    _poly(d, pts, (235, 50, 85, 255))
    d.ellipse((24, 22, 40, 36), fill=(255, 170, 190, 255))


def s_star(d):
    pts = []
    for i in range(10):
        r = 54 if i % 2 == 0 else 22
        a = math.radians(-90 + i * 36)
        pts.append((62 + r * math.cos(a), 66 + r * math.sin(a)))
    _poly(d, pts, (255, 215, 60, 255))


def s_rocket(d):
    _poly(d, [(8, 8), (34, 14), (110, 90), (104, 112), (90, 118), (16, 42)], (240, 240, 250, 255))
    _poly(d, [(8, 8), (34, 14), (16, 42)], (235, 70, 70, 255), w=4)
    d.ellipse((58, 58, 80, 80), fill=(90, 170, 255, 255), outline=OUTLINE, width=4)
    _poly(d, [(100, 100), (126, 112), (112, 126)], (255, 160, 40, 255), w=3)


def s_donut(d):
    d.ellipse((14, 14, 114, 114), fill=(220, 160, 90, 255), outline=OUTLINE, width=5)
    d.ellipse((20, 20, 108, 108), fill=(255, 130, 190, 255))
    d.ellipse((46, 46, 82, 82), fill=(0, 0, 0, 0))
    d.ellipse((46, 46, 82, 82), outline=OUTLINE, width=4)
    for x, y, c in ((34, 44, (255, 255, 90)), (86, 36, (90, 220, 255)), (92, 80, (255, 255, 255)), (40, 88, (120, 255, 140))):
        d.line([(x, y), (x + 8, y + 5)], fill=c + (255,), width=5)


def s_ghost(d):
    _poly(d, [(14, 118), (14, 56), (30, 18), (64, 8), (98, 18), (114, 56), (114, 118), (98, 102), (82, 118), (64, 102), (46, 118), (30, 102)],
          (245, 245, 255, 255))
    for cx in (46, 82):
        d.ellipse((cx - 8, 44, cx + 8, 66), fill=OUTLINE)
    d.ellipse((54, 74, 74, 92), fill=OUTLINE)


def s_crystal(d):
    _poly(d, [(64, 6), (112, 44), (64, 122), (16, 44)], (80, 230, 245, 255))
    d.polygon([(64, 6), (16, 44), (64, 50)], fill=(170, 250, 255, 255))
    d.line([(16, 44), (112, 44)], fill=OUTLINE, width=3)
    d.line([(64, 50), (64, 122)], fill=(40, 170, 190, 255), width=3)


def s_paw(d):
    d.ellipse((34, 58, 98, 116), fill=(255, 190, 200, 255), outline=OUTLINE, width=4)
    for cx, cy in ((22, 48), (46, 22), (82, 22), (106, 48)):
        d.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), fill=(255, 190, 200, 255), outline=OUTLINE, width=4)


def s_hand(d):
    _poly(d, [(40, 8), (56, 8), (58, 60), (64, 52), (80, 54), (84, 62), (98, 62), (104, 78), (104, 100), (86, 120), (50, 120), (30, 86), (22, 62),
              (32, 56), (42, 74)], (255, 255, 255, 255), w=4)
    d.line([(64, 58), (64, 76)], fill=(160, 160, 170, 255), width=3)
    d.line([(82, 64), (82, 80)], fill=(160, 160, 170, 255), width=3)


def s_eye(d):
    _poly(d, [(6, 64), (34, 36), (64, 26), (94, 36), (122, 64), (94, 92), (64, 102), (34, 92)], (255, 255, 255, 255), w=4)
    d.ellipse((42, 38, 86, 90), fill=(70, 150, 90, 255), outline=OUTLINE, width=4)
    d.ellipse((55, 52, 73, 76), fill=OUTLINE)
    d.ellipse((60, 54, 66, 62), fill=(255, 255, 255, 255))


# id -> (name, draw function, hotspot in the 32x32 picture)

def s_hammer(d):
    d.polygon([(52, 44), (60, 36), (118, 94), (108, 104)], fill=(150, 98, 52, 255), outline=OUTLINE)
    d.line([(52, 44), (60, 36), (118, 94), (108, 104), (52, 44)], fill=OUTLINE, width=4, joint="curve")
    d.polygon([(8, 34), (34, 8), (74, 36), (62, 70), (30, 66)], fill=(170, 176, 188, 255), outline=OUTLINE)
    d.line([(8, 34), (34, 8), (74, 36), (62, 70), (30, 66), (8, 34)], fill=OUTLINE, width=5, joint="curve")
    d.polygon([(14, 34), (34, 14), (50, 24), (24, 44)], fill=(226, 230, 238, 255))


SKINS = (
    ("pixel", "Pixel arrow", s_pixel_arrow, (2, 2)),
    ("gold", "Golden arrow", s_gold_arrow, (2, 2)),
    ("neon", "Neon arrow", s_neon_arrow, (2, 2)),
    ("sword", "Sword", s_sword, (2, 2)),
    ("pickaxe", "Pickaxe", s_pickaxe, (2, 2)),
    ("wand", "Magic wand", s_wand, (4, 4)),
    ("saber", "Light sabre", s_saber, (4, 4)),
    ("banana", "Banana", s_banana, (3, 3)),
    ("carrot", "Carrot", s_carrot, (10, 8)),
    ("fish", "Fish", s_fish, (2, 2)),
    ("plane", "Paper plane", s_plane, (2, 2)),
    ("heart", "Heart", s_heart, (16, 16)),
    ("star", "Star", s_star, (16, 17)),
    ("rocket", "Rocket", s_rocket, (3, 3)),
    ("donut", "Donut", s_donut, (16, 16)),
    ("ghost", "Ghost", s_ghost, (16, 4)),
    ("crystal", "Crystal", s_crystal, (16, 3)),
    ("paw", "Cat paw", s_paw, (16, 20)),
    ("hand", "Glove", s_hand, (13, 3)),
    ("eye", "Eye", s_eye, (16, 16)),
    ("outline", "Outline arrow", None, (2, 2)),            # these two are pictures (cursor_skin_pics.py)
    ("buddy", "Blue buddy", None, (1, 1)),
)
HAMMER = ("hammer", "Hammer", s_hammer, (6, 6))          # not one of the skins to pick: the hammer secret's pointer
IDS = tuple(s[0] for s in SKINS)


def skin(sid):
    if sid == HAMMER[0]:
        return HAMMER
    return next((s for s in SKINS if s[0] == sid), None)


def picture(sid):
    """A picture skin as a 32x32 RGBA image (None when sid is not one)."""
    import base64
    import io
    from PIL import Image
    from toolbox_app.cursor_skin_pics import PICS
    if sid not in PICS:
        return None
    return Image.open(io.BytesIO(base64.b64decode(PICS[sid][0]))).convert("RGBA")


def render(sid, size=SIZE):
    """The skin as a PIL RGBA picture (size x size), or None for an unknown id."""
    from PIL import Image
    info = skin(sid)
    if info is None:
        return None
    if info[2] is None:                                       # a ready-made picture
        pic = picture(sid)
        return pic if pic is None or size == pic.width else pic.resize((size, size), Image.NEAREST)
    img, d = _canvas()
    info[2](d)
    return img.resize((size, size), Image.LANCZOS)


def cur_bytes(img, hotspot):
    """A Windows .cur file for a 32x32 RGBA picture: 32-bit pixels with alpha (bottom row first) and an empty AND mask."""
    img = img.convert("RGBA")
    w, h = img.size
    px = img.load()
    rows = []
    for y in range(h - 1, -1, -1):
        rows.append(b"".join(struct.pack("<BBBB", px[x, y][2], px[x, y][1], px[x, y][0], px[x, y][3]) for x in range(w)))
    xor = b"".join(rows)
    mask_row = ((w + 31) // 32) * 4
    mask = b"\x00" * (mask_row * h)
    header = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, len(xor) + len(mask), 0, 0, 0, 0)
    data = header + xor + mask
    hx, hy = max(0, min(w - 1, hotspot[0])), max(0, min(h - 1, hotspot[1]))
    entry = struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, hx, hy, len(data), 22)
    return struct.pack("<HHH", 0, 2, 1) + entry + data


def cur_path(sid, folder=None):
    return os.path.join(folder or SKIN_DIR, f"{sid}.cur")


def ensure_cur(sid, folder=None):
    """The skin's .cur file (made when missing). Returns its path or None."""
    info = skin(sid)
    if info is None:
        return None
    path = cur_path(sid, folder)
    if not os.path.isfile(path):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(cur_bytes(render(sid), info[3]))
        except (OSError, ImportError):
            return None
    return path


def cursor_spec(sid, folder=None):
    """What to give Tk as `cursor=` for a skin ('' = the normal pointer)."""
    path = ensure_cur(sid, folder) if sid else None
    return "@" + path.replace("\\", "/") if path else ""


def apply(root, sid, folder=None):
    """Give the Toolbox window (and the windows opened from it) the skin. Returns True when Tk accepted it."""
    spec = cursor_spec(sid, folder)
    ok = True
    for w in [root] + [c for c in root.winfo_children() if c.winfo_class() == "Toplevel"]:
        try:
            w.configure(cursor=spec)
        except Exception:                                    # noqa: BLE001 - Tk without Windows cursor files: the usual pointer stays
            ok = False
    return ok if spec else True
