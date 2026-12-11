"""The pictures of the cursor skins. Every skin is drawn twice: the normal pointer and a "hover" pointer (the one shown over
something that can be pressed): the same picture, glowing, with little click rays at its tip. Everything is drawn at 8x and
scaled down, so the edges are smooth. Coordinates in the drawing functions are on a 128 x 128 sheet.

A skin function takes no arguments and returns (picture, hotspot, glow colour): picture is a 128x128 RGBA image, hotspot the pixel
(on the 128 sheet) that clicks, glow the colour of the hover glow."""
import math

K = 2                                  # drawing scale: the sheet is really 256 x 256
N = 128 * K
OUT = (22, 24, 40, 255)                # the dark outline every skin has
WHITE = (255, 255, 255, 255)


def _pil():
    from PIL import Image, ImageDraw, ImageFilter
    return Image, ImageDraw, ImageFilter


class Pen:
    def __init__(self):
        Image, ImageDraw, _ = _pil()
        self.img = Image.new("RGBA", (N, N), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    @staticmethod
    def P(pts):
        return [(x * K, y * K) for x, y in pts]

    def poly(self, pts, fill, out=OUT, w=5):
        pts = self.P(pts)
        self.d.polygon(pts, fill=fill)
        if out:
            self.d.line(pts + [pts[0]], fill=out, width=max(1, int(w * K)), joint="curve")

    def blob(self, pts, fill, out=OUT, w=5, closed=True, n=10):
        self.poly(smooth(pts, n, closed), fill, out, w)

    def fill(self, pts, fill):
        self.d.polygon(self.P(pts), fill=fill)

    def line(self, pts, fill, w=4):
        pts = self.P(pts)
        self.d.line(pts, fill=fill, width=max(1, int(w * K)), joint="curve")
        r = max(1, int(w * K / 2))
        for x, y in (pts[0], pts[-1]):                    # round ends
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=fill)

    def oval(self, cx, cy, rx, ry=None, fill=WHITE, out=OUT, w=5):
        ry = rx if ry is None else ry
        self.d.ellipse(((cx - rx) * K, (cy - ry) * K, (cx + rx) * K, (cy + ry) * K), fill=fill,
                       outline=out, width=max(1, int(w * K)) if out else 0)

    def spark(self, cx, cy, r, fill=(255, 255, 255, 255)):
        pts = []
        for i in range(8):
            a = math.radians(-90 + i * 45)
            rr = r if i % 2 == 0 else r * 0.28
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        self.fill(pts, fill)


def smooth(pts, n=10, closed=True):
    """A rounded line through the points (Catmull-Rom)."""
    out = []
    m = len(pts)
    rng = range(m) if closed else range(m - 1)
    for i in rng:
        p0 = pts[(i - 1) % m] if (closed or i > 0) else pts[0]
        p1, p2 = pts[i], pts[(i + 1) % m]
        p3 = pts[(i + 2) % m] if (closed or i + 2 < m) else pts[-1]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in range(2)))
    if not closed:
        out.append(tuple(pts[-1]))
    return out


def mixc(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)) + (255,)


def diagonal(pen, tip, angle=45):
    """An upright drawing (tip at the top) turned so that its tip points to the top-left, then grown to fill the sheet.
    It is turned on a sheet twice as big, so no corner is ever cut off. Returns (picture on the 128 sheet, hotspot on the 128 sheet)."""
    Image, _, _ = _pil()
    big = Image.new("RGBA", (N * 2, N * 2), (0, 0, 0, 0))
    big.paste(pen.img, (N // 2, N // 2))
    c = N                                                   # centre of the big sheet
    img = big.rotate(angle, resample=Image.BICUBIC, center=(c, c))
    th = math.radians(angle)
    dx, dy = tip[0] * K + N // 2 - c, tip[1] * K + N // 2 - c
    hx = c + dx * math.cos(th) + dy * math.sin(th)
    hy = c - dx * math.sin(th) + dy * math.cos(th)
    box = img.getbbox()
    if box is None:
        return Image.new("RGBA", (128, 128), (0, 0, 0, 0)), (3, 3)
    crop = img.crop(box)
    want = (128 - 6) * K
    scale = min(want / crop.width, want / crop.height)
    crop = crop.resize((max(1, int(crop.width * scale)), max(1, int(crop.height * scale))), Image.LANCZOS)
    out = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    out.paste(crop, (3 * K, 3 * K))
    hx, hy = (hx - box[0]) * scale + 3 * K, (hy - box[1]) * scale + 3 * K
    return out.resize((128, 128), Image.LANCZOS), (hx / K, hy / K)


def flat(pen, hot):
    from PIL import Image
    return pen.img.resize((128, 128), Image.LANCZOS), hot


# ------------------------------------------------------------------------------------------------ pointers
ARROW = [(8, 6), (8, 98), (30, 78), (46, 118), (66, 109), (50, 71), (82, 71)]


def _arrow(pen, fill, light, dark, extra=None):
    pen.poly(ARROW, fill)
    pen.fill([(14, 26), (14, 82), (30, 68), (30, 40)], light)
    pen.fill([(46, 71), (58, 100), (66, 96), (53, 71)], dark)
    pen.line([(8, 6), (8, 98), (30, 78), (46, 118), (66, 109), (50, 71), (82, 71), (8, 6)], OUT, 5)


def s_pixel():
    pen = Pen()
    cells = ["X..........", "XX.........", "XXX........", "XXXX.......", "XXXXX......", "XXXXXX.....", "XXXXXXX....",
             "XXXXXXXX...", "XXXXXXXXX..", "XXXXXXXXXX.", "XXXXXXX....", "XXXXXXXX...", "XX.XXXX....", "X..XXXX....", "....XXXX...", ".....XXX..."]
    u = 7
    ox = oy = 6

    def at(r, c):
        return 0 <= r < len(cells) and 0 <= c < len(cells[r]) and cells[r][c] == "X"
    for r, row in enumerate(cells):
        for c, _ in enumerate(row):
            if not at(r, c):
                if any(at(r + a, c + b) for a, b in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1))):
                    pen.fill([(ox + c * u - 1, oy + r * u - 1), (ox + (c + 1) * u + 1, oy + r * u - 1),
                              (ox + (c + 1) * u + 1, oy + (r + 1) * u + 1), (ox + c * u - 1, oy + (r + 1) * u + 1)], OUT)
    for r, row in enumerate(cells):
        for c, ch in enumerate(row):
            if ch == "X":
                shade = (255, 255, 255, 255) if c <= r // 2 + 1 else (214, 222, 236, 255)
                pen.fill([(ox + c * u, oy + r * u), (ox + (c + 1) * u, oy + r * u), (ox + (c + 1) * u, oy + (r + 1) * u),
                          (ox + c * u, oy + (r + 1) * u)], shade)
    return flat(pen, (ox, oy)) + ((120, 200, 255),)


def s_gold():
    pen = Pen()
    _arrow(pen, (255, 196, 36, 255), (255, 240, 160, 255), (214, 134, 18, 255))
    pen.spark(92, 30, 14, (255, 250, 200, 255))
    return flat(pen, (8, 6)) + ((255, 215, 80),)


def s_neon():
    Image, _, ImageFilter = _pil()
    pen = Pen()
    glow = Pen()
    for w, a in ((16, 70), (10, 120)):
        glow.d.line(Pen.P(ARROW + [ARROW[0]]), fill=(0, 240, 255, a), width=w * K, joint="curve")
    glow.img = glow.img.filter(ImageFilter.GaussianBlur(5 * K))
    pen.img = glow.img
    pen.d = _pil()[1].Draw(pen.img)
    pen.poly(ARROW, (8, 14, 36, 255), out=(0, 245, 255, 255), w=5)
    pen.line([(20, 30), (20, 78)], (0, 245, 255, 120), 3)
    pen.line([(8, 6), (8, 98), (30, 78), (46, 118), (66, 109), (50, 71), (82, 71), (8, 6)], (255, 255, 255, 220), 1.6)
    return flat(pen, (8, 6)) + ((0, 240, 255),)


def s_plane():
    pen = Pen()
    pen.poly([(8, 8), (120, 50), (78, 72), (66, 118)], (250, 252, 255, 255))
    pen.fill([(8, 8), (78, 72), (66, 118), (52, 78)], (204, 214, 232, 255))
    pen.poly([(8, 8), (120, 50), (78, 72), (52, 78)], (250, 252, 255, 255), out=None)
    pen.line([(8, 8), (78, 72), (66, 118)], OUT, 4)
    pen.line([(8, 8), (120, 50), (78, 72), (66, 118), (52, 78), (8, 8)], OUT, 5)
    pen.line([(78, 72), (52, 78)], OUT, 3)
    return flat(pen, (8, 8)) + ((140, 200, 255),)


# ------------------------------------------------------------------------------------------------ tools (drawn upright, tip up)
def s_sword():
    pen = Pen()
    pen.poly([(64, 4), (76, 24), (76, 84), (52, 84), (52, 24)], (212, 222, 238, 255))          # blade
    pen.fill([(64, 12), (76, 28), (76, 84), (64, 84)], (150, 164, 190, 255))
    pen.line([(64, 20), (64, 80)], (246, 250, 255, 255), 3)
    pen.line([(64, 4), (76, 24), (76, 84), (52, 84), (52, 24), (64, 4)], OUT, 5)
    pen.poly([(30, 84), (98, 84), (98, 96), (30, 96)], (214, 160, 40, 255))                      # guard
    pen.fill([(30, 90), (98, 90), (98, 96), (30, 96)], (160, 108, 20, 255))
    pen.oval(30, 90, 8, 8, (240, 196, 70, 255))
    pen.oval(98, 90, 8, 8, (240, 196, 70, 255))
    pen.poly([(58, 96), (70, 96), (70, 118), (58, 118)], (126, 70, 36, 255))                     # grip
    for y in (102, 109, 116):
        pen.line([(58, y), (70, y - 4)], (84, 44, 20, 255), 2.5)
    pen.oval(64, 123, 9, 7, (240, 196, 70, 255))
    pen.oval(64, 90, 5, 5, (230, 60, 80, 255), out=OUT, w=3)
    return diagonal(pen, (64, 4)) + ((200, 225, 255),)


def s_pickaxe():
    pen = Pen()
    pen.poly([(57, 30), (71, 30), (71, 122), (57, 122)], (166, 108, 52, 255))                    # shaft
    pen.fill([(57, 30), (63, 30), (63, 122), (57, 122)], (200, 140, 76, 255))
    pen.line([(57, 30), (71, 30), (71, 122), (57, 122), (57, 30)], OUT, 4)
    head = [(4, 38), (20, 18), (44, 8), (64, 6), (84, 8), (108, 18), (124, 38), (112, 36), (94, 28), (74, 26), (54, 26), (34, 28), (16, 36)]
    pen.blob(head, (182, 192, 208, 255), w=5, closed=True, n=6)
    pen.fill([(24, 26), (46, 15), (64, 13), (64, 24), (44, 26)], (230, 236, 246, 255))
    pen.poly([(52, 24), (76, 24), (76, 36), (52, 36)], (118, 90, 56, 255), w=4)                  # binding
    return diagonal(pen, (64, 6)) + ((210, 220, 240),)


def s_wand():
    pen = Pen()
    pen.poly([(58, 34), (70, 34), (70, 122), (58, 122)], (44, 44, 62, 255))
    pen.fill([(58, 34), (63, 34), (63, 122), (58, 122)], (92, 92, 120, 255))
    pen.fill([(58, 34), (70, 34), (70, 52), (58, 52)], WHITE)
    pen.fill([(58, 106), (70, 106), (70, 122), (58, 122)], WHITE)
    pen.line([(58, 34), (70, 34), (70, 122), (58, 122), (58, 34)], OUT, 4)
    pen.line([(58, 52), (70, 52)], OUT, 3)
    pen.line([(58, 106), (70, 106)], OUT, 3)
    star = []
    for i in range(10):
        r = 24 if i % 2 == 0 else 10
        a = math.radians(-90 + i * 36)
        star.append((64 + r * math.cos(a), 20 + r * math.sin(a)))
    pen.poly(star, (255, 226, 80, 255), w=4)
    pen.fill([(64, 6), (68, 18), (60, 18)], (255, 250, 200, 255))
    pen.spark(94, 14, 9, (255, 240, 150, 255))
    pen.spark(34, 40, 7, (255, 240, 150, 255))
    return diagonal(pen, (64, 0)) + ((255, 226, 100),)


def s_saber():
    Image, _, ImageFilter = _pil()
    pen = Pen()
    halo = Pen()
    halo.d.line(Pen.P([(64, 8), (64, 78)]), fill=(70, 130, 255, 150), width=30 * K)
    halo.img = halo.img.filter(ImageFilter.GaussianBlur(6 * K))
    pen.img = halo.img
    pen.d = _pil()[1].Draw(pen.img)
    pen.poly([(54, 8), (74, 8), (74, 80), (54, 80)], (96, 160, 255, 255), out=None)
    pen.d.rounded_rectangle((54 * K, 4 * K, 74 * K, 80 * K), radius=10 * K, fill=(120, 180, 255, 255))
    pen.d.rounded_rectangle((59 * K, 6 * K, 69 * K, 80 * K), radius=5 * K, fill=(236, 246, 255, 255))
    pen.poly([(52, 80), (76, 80), (76, 90), (52, 90)], (176, 180, 192, 255))
    pen.poly([(55, 90), (73, 90), (73, 120), (55, 120)], (70, 74, 90, 255))
    for y in (96, 104, 112):
        pen.line([(55, y), (73, y)], (130, 136, 156, 255), 3)
    pen.poly([(52, 120), (76, 120), (76, 126), (52, 126)], (176, 180, 192, 255), w=3)
    pen.oval(64, 85, 3, 3, (255, 70, 70, 255), out=None)
    return diagonal(pen, (64, 4)) + ((110, 170, 255),)


def s_carrot():
    pen = Pen()
    body = [(64, 120), (46, 56), (50, 38), (64, 32), (78, 38), (82, 56)]
    pen.blob(body, (255, 142, 32, 255), w=5, n=8)
    pen.fill([(52, 44), (60, 38), (58, 100), (54, 70)], (255, 190, 100, 255))
    for y, hw in ((56, 12), (72, 9), (88, 6)):
        pen.line([(64 - hw, y), (64 - hw + 10, y + 2)], (212, 98, 16, 255), 3)
    for pts in ([(64, 40), (44, 30), (26, 10), (30, 4), (48, 12), (60, 28)],
                [(64, 40), (56, 22), (60, 2), (68, 2), (72, 22)],
                [(64, 40), (70, 28), (86, 12), (100, 10), (96, 22), (80, 38)]):
        pen.poly(smooth(pts, 4), (76, 196, 84, 255), w=4)
    pen.line([(62, 36), (46, 16)], (40, 140, 52, 255), 2.5)
    pen.line([(66, 36), (64, 12)], (40, 140, 52, 255), 2.5)
    pen.line([(68, 38), (88, 20)], (40, 140, 52, 255), 2.5)
    return diagonal(pen, (64, 120), 225) + ((255, 180, 90),)


def s_banana():
    pen = Pen()
    cx, cy, R = 104, 24, 80
    outer, inner = [], []
    steps = 26
    for i in range(steps + 1):
        u = i / steps
        ang = math.radians(178 - u * 108)                     # from the stem end round to the tip
        thick = 7 + 30 * math.sin(math.pi * u) ** 0.7
        outer.append((cx + R * math.cos(ang), cy + R * math.sin(ang)))
        inner.append((cx + (R - thick) * math.cos(ang), cy + (R - thick) * math.sin(ang)))
    body = outer + inner[::-1]
    pen.poly(body, (255, 214, 48, 255), w=5)
    shade = [(cx + (R - 3 - 8 * math.sin(math.pi * i / steps)) * math.cos(math.radians(178 - i / steps * 108)),
              cy + (R - 3 - 8 * math.sin(math.pi * i / steps)) * math.sin(math.radians(178 - i / steps * 108))) for i in range(3, steps - 2)]
    pen.line(shade, (226, 168, 24, 255), 3)                  # the ridge on the outside
    lit = [(cx + (R - 20 * math.sin(math.pi * i / steps) - 6) * math.cos(math.radians(178 - i / steps * 108)),
            cy + (R - 20 * math.sin(math.pi * i / steps) - 6) * math.sin(math.radians(178 - i / steps * 108))) for i in range(4, steps - 4)]
    pen.line(lit, (255, 242, 150, 255), 4)                   # the light on the inside
    pen.poly([(outer[0][0] - 10, outer[0][1] - 6), (outer[0][0] + 6, outer[0][1] - 8), (outer[0][0] + 8, outer[0][1] + 12),
              (outer[0][0] - 4, outer[0][1] + 14)], (130, 92, 44, 255), w=4)
    tx, ty = outer[-1]
    pen.oval(tx + 1, ty + 1, 6, 6, (92, 62, 30, 255), w=3)
    return flat(pen, (outer[0][0] - 2, outer[0][1] - 4)) + ((255, 232, 100),)


def s_fish():
    pen = Pen()
    blue, light, dark = (74, 160, 240, 255), (150, 208, 255, 255), (44, 112, 200, 255)
    pen.poly([(66, 40), (84, 14), (98, 16), (94, 42)], (255, 148, 56, 255), w=5)                  # back fin
    pen.poly([(98, 64), (126, 34), (118, 64), (126, 94)], (255, 148, 56, 255), w=5)               # tail
    body = [(8, 64), (22, 44), (46, 32), (72, 34), (96, 52), (100, 64), (96, 76), (72, 94), (46, 96), (22, 84)]
    pen.poly(smooth(body, 8), blue, w=5)
    belly = [(14, 70), (30, 84), (54, 90), (80, 84), (96, 70), (70, 76), (40, 76)]
    pen.fill(smooth(belly, 6), light)
    pen.line(smooth([(26, 48), (48, 38), (70, 40)], 6, False), (130, 192, 255, 255), 4)
    pen.line(smooth(body, 8) + [smooth(body, 8)[0]], OUT, 5)
    pen.line(smooth([(36, 46), (42, 64), (36, 82)], 6, False), dark, 4)                           # the gill
    pen.poly(smooth([(54, 66), (68, 62), (76, 74), (62, 78)], 5), (255, 148, 56, 255), w=4)       # side fin
    pen.oval(24, 58, 8, 8, WHITE, w=4)
    pen.oval(26, 59, 3.6, 3.6, OUT, out=None)
    pen.line([(10, 70), (18, 72)], OUT, 3)                                                       # the mouth
    for x, y in ((62, 52), (76, 56), (70, 70), (84, 64)):
        pen.line(smooth([(x - 4, y - 2), (x, y + 3), (x + 4, y - 2)], 4, False), dark, 2.4)
    return diagonal(pen, (8, 64), -45) + ((130, 200, 255),)


def s_rocket():
    pen = Pen()
    half = [(64, 3), (77, 13), (86, 34), (90, 62), (90, 92), (86, 100)]                   # the right side of the body, nose to base
    loop = half + [(128 - x, y) for x, y in reversed(half)][:-1]
    body = smooth(loop, 6, True)
    # fins first, so the body sits over their roots
    pen.poly([(84, 66), (118, 100), (120, 118), (88, 104)], (236, 70, 76, 255), w=5)
    pen.poly([(44, 66), (10, 100), (8, 118), (40, 104)], (236, 70, 76, 255), w=5)
    pen.poly([(52, 98), (76, 98), (64, 126)], (255, 170, 40, 255), w=5)                    # the flame
    pen.poly([(58, 98), (70, 98), (64, 114)], (255, 238, 130, 255), out=None)
    pen.poly(body, (244, 246, 252, 255), w=5)
    shade = [q for q in body if q[0] >= 76 and q[1] >= 36]
    pen.fill(shade + [(76, 100)], (204, 212, 232, 255))
    nose = [q for q in body if q[1] <= 36]
    pen.fill(nose, (236, 70, 76, 255))
    pen.line(body + [body[0]], OUT, 5)
    pen.line([(41, 36), (87, 36)], OUT, 4)
    pen.oval(64, 64, 13, 13, (90, 176, 255, 255), w=5)                                      # the window
    pen.oval(60, 60, 4, 3.4, WHITE, out=None)
    pen.poly([(48, 100), (80, 100), (76, 109), (52, 109)], (110, 118, 140, 255), w=4)        # the nozzle
    return diagonal(pen, (64, 3)) + ((255, 190, 90),)


# ------------------------------------------------------------------------------------------------ shapes
def s_heart():
    pen = Pen()

    def heart(scale, dx, dy):
        pts = []
        for i in range(0, 360, 6):
            t = math.radians(i)
            x = 16 * math.sin(t) ** 3
            y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
            pts.append((64 + x * 3.3 * scale + dx, 60 + y * 3.3 * scale + dy))
        return pts
    pen.poly(heart(1.0, 0, 0), (214, 38, 82, 255), w=5)
    pen.fill(heart(0.84, -2.5, -3.5), (240, 72, 112, 255))
    pen.line(heart(1.0, 0, 0) + [heart(1.0, 0, 0)[0]], OUT, 5)
    pen.oval(36, 34, 8, 5.5, (255, 196, 212, 255), out=None)
    pen.oval(49, 28, 3.2, 2.4, (255, 214, 226, 255), out=None)
    return flat(pen, (64, 62)) + ((255, 120, 150),)


def s_star():
    pen = Pen()
    pts = []
    for i in range(10):
        r = 58 if i % 2 == 0 else 25
        a = math.radians(-90 + i * 36)
        pts.append((64 + r * math.cos(a), 68 + r * math.sin(a)))
    pen.poly(pts, (255, 214, 56, 255), w=5)
    pen.fill([pts[0], pts[1], (64, 68), pts[9]], (255, 244, 160, 255))
    pen.fill([pts[4], pts[5], (64, 68), pts[3]], (224, 160, 20, 255))
    pen.line(pts + [pts[0]], OUT, 5)
    pen.oval(54, 70, 3.6, 4.6, OUT, out=None)
    pen.oval(74, 70, 3.6, 4.6, OUT, out=None)
    pen.line([(57, 82), (64, 87), (71, 82)], OUT, 3)
    return flat(pen, (64, 68)) + ((255, 226, 100),)


def s_donut():
    pen = Pen()
    pen.oval(64, 66, 52, 50, (226, 164, 92, 255))
    pen.oval(64, 62, 50, 46, (255, 126, 186, 255), out=OUT, w=5)
    pen.oval(64, 62, 17, 15, (0, 0, 0, 0), out=OUT, w=4)
    pen.d.ellipse((47 * K, 47 * K, 81 * K, 77 * K), fill=(0, 0, 0, 0))
    pen.d.ellipse((47 * K, 47 * K, 81 * K, 77 * K), outline=OUT, width=4 * K)
    pen.blob([(24, 50), (34, 30), (52, 20)], (255, 190, 220, 255), out=None, closed=False, n=6)
    for x, y, c, a in ((34, 56, (255, 240, 90), 25), (88, 34, (90, 222, 255), -30), (98, 70, (255, 255, 255), 50), (46, 86, (120, 255, 150), -20),
                       (70, 94, (255, 240, 90), 15), (82, 52, (170, 130, 255), 60)):
        dx, dy = 5 * math.cos(math.radians(a)), 5 * math.sin(math.radians(a))
        pen.line([(x - dx, y - dy), (x + dx, y + dy)], c + (255,), 4)
    return flat(pen, (64, 64)) + ((255, 160, 210),)


def s_ghost():
    pen = Pen()
    body = [(16, 120), (14, 60), (26, 24), (64, 8), (102, 24), (114, 60), (112, 120), (96, 104), (80, 120), (64, 104), (48, 120), (32, 104)]
    pen.poly(smooth(body, 6), (246, 247, 255, 255), w=5)
    pen.blob([(24, 56), (30, 30), (50, 18)], WHITE, out=None, closed=False, n=6)
    pen.fill([(96, 60), (110, 60), (108, 112), (98, 104)], (206, 210, 240, 255))
    pen.oval(46, 54, 9, 12, OUT, out=None)
    pen.oval(82, 54, 9, 12, OUT, out=None)
    pen.oval(49, 49, 3.4, 3.4, WHITE, out=None)
    pen.oval(85, 49, 3.4, 3.4, WHITE, out=None)
    pen.oval(64, 80, 8, 9, OUT, out=None)
    pen.oval(30, 74, 7, 4.5, (255, 182, 200, 255), out=None)
    pen.oval(98, 74, 7, 4.5, (255, 182, 200, 255), out=None)
    return flat(pen, (64, 8)) + ((200, 210, 255),)


def s_crystal():
    pen = Pen()
    pen.poly([(64, 4), (112, 44), (64, 124), (16, 44)], (86, 226, 244, 255))
    pen.fill([(64, 4), (16, 44), (64, 52)], (178, 250, 255, 255))
    pen.fill([(64, 52), (112, 44), (64, 124)], (40, 160, 200, 255))
    pen.fill([(64, 52), (16, 44), (64, 124)], (60, 196, 226, 255))
    pen.line([(16, 44), (112, 44)], OUT, 3)
    pen.line([(64, 4), (64, 124)], (30, 120, 160, 255), 2.4)
    pen.line([(64, 4), (112, 44), (64, 124), (16, 44), (64, 4)], OUT, 5)
    pen.spark(88, 24, 9)
    return flat(pen, (64, 5)) + ((140, 240, 255),)


def s_paw():
    pen = Pen()
    pad = (255, 150, 176, 255)
    for cx, cy, rx, ry in ((24, 52, 13, 17), (48, 26, 13, 17), (80, 26, 13, 17), (104, 52, 13, 17)):
        pen.oval(cx, cy, rx, ry, pad, w=5)
    pen.blob([(64, 56), (92, 78), (100, 104), (84, 120), (64, 112), (44, 120), (28, 104), (36, 78)], pad, w=5, n=8)
    pen.blob([(46, 72), (54, 62), (64, 60)], (255, 210, 224, 255), out=None, closed=False, n=5)
    return flat(pen, (64, 66)) + ((255, 170, 195),)


def s_glove():
    pen = Pen()
    pen.poly([(38, 8), (56, 8), (58, 54), (64, 48), (80, 50), (82, 58), (98, 58), (106, 76), (106, 100), (88, 124), (48, 124), (28, 90), (18, 64),
              (28, 56), (40, 74)], (255, 255, 255, 255), w=5)
    pen.fill([(86, 70), (104, 78), (104, 100), (88, 120), (80, 120)], (214, 220, 236, 255))
    pen.line([(66, 56), (66, 78)], (150, 158, 180, 255), 3)
    pen.line([(84, 62), (84, 80)], (150, 158, 180, 255), 3)
    pen.poly([(48, 100), (96, 100), (92, 124), (50, 124)], (86, 140, 255, 255), w=4)
    pen.line([(50, 108), (94, 108)], (190, 214, 255, 255), 2.5)
    return flat(pen, (47, 8)) + ((190, 214, 255),)


def s_eye():
    pen = Pen()
    pen.blob([(6, 64), (30, 40), (64, 28), (98, 40), (122, 64), (98, 88), (64, 100), (30, 88)], WHITE, w=5, n=8)
    pen.oval(64, 64, 24, 28, (62, 156, 98, 255), w=5)
    pen.oval(64, 64, 12, 15, OUT, out=None)
    pen.oval(70, 54, 5, 6, WHITE, out=None)
    pen.line([(24, 44), (14, 28)], OUT, 4)
    pen.line([(64, 28), (64, 14)], OUT, 4)
    pen.line([(104, 44), (114, 28)], OUT, 4)
    return flat(pen, (64, 64)) + ((150, 240, 180),)


def s_hammer():
    """A claw hammer: a long wooden handle with a grip, a steel head with a flat striking face on one side and a curved claw on the
    other."""
    pen = Pen()
    pen.poly([(57, 50), (71, 50), (70, 118), (58, 118)], (186, 124, 60, 255))                    # the handle
    pen.fill([(57, 50), (63, 50), (62, 118), (58, 118)], (222, 164, 98, 255))
    pen.fill([(66, 50), (71, 50), (70, 118), (66, 118)], (150, 96, 44, 255))
    pen.line([(57, 50), (71, 50), (70, 118), (58, 118), (57, 50)], OUT, 4)
    pen.poly([(55, 92), (73, 92), (73, 120), (55, 120)], (60, 64, 80, 255), w=4)                 # the rubber grip
    for y in (98, 105, 112):
        pen.line([(56, y), (72, y)], (110, 114, 134, 255), 2)
    pen.poly([(30, 20), (92, 20), (92, 52), (30, 52)], (156, 164, 182, 255), w=5)                # the head
    pen.fill([(34, 24), (88, 24), (88, 32), (34, 32)], (224, 232, 246, 255))
    pen.fill([(34, 46), (88, 46), (88, 49), (34, 49)], (110, 118, 138, 255))
    pen.poly([(10, 14), (34, 14), (34, 58), (10, 58)], (112, 120, 140, 255), w=5)                # the striking face
    pen.fill([(14, 18), (30, 18), (30, 28), (14, 28)], (200, 208, 226, 255))
    pen.poly([(92, 22), (108, 20), (120, 8), (124, 14), (116, 38), (100, 52), (92, 52)], (156, 164, 182, 255), w=5)   # the claw
    pen.line([(96, 36), (118, 14)], (96, 104, 124, 255), 3)
    return diagonal(pen, (10, 36), 45) + ((255, 200, 120),)


# ------------------------------------------------------------------------------------------------ the Daily challenge rewards
def s_ace():
    """The ace of spades."""
    pen = Pen()
    card = [(26, 6), (102, 6), (102, 120), (26, 120)]
    pen.poly(card, (250, 247, 236, 255), w=5)
    pen.fill([(32, 12), (96, 12), (96, 22), (32, 22)], (255, 255, 255, 255))
    body = []
    for i in range(0, 360, 6):
        t = math.radians(i)
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)      # a heart turned upside down is the top of a spade
        body.append((64 + x * 2.35, 66 + y * 2.35))
    pen.fill(body, (28, 28, 36, 255))
    pen.fill([(58, 80), (70, 80), (78, 108), (50, 108)], (28, 28, 36, 255))
    pen.line([(37, 38), (43, 16), (49, 38)], (28, 28, 36, 255), 4)
    pen.line([(39, 30), (47, 30)], (28, 28, 36, 255), 3)
    pen.line([(26, 6), (102, 6), (102, 120), (26, 120), (26, 6)], OUT, 5)
    pen.spark(88, 28, 6, (255, 214, 90, 255))
    return flat(pen, (27, 7)) + ((170, 200, 255),)


def s_crown():
    """A golden crown with gems."""
    pen = Pen()
    body = [(20, 100), (14, 34), (42, 62), (64, 22), (86, 62), (114, 34), (108, 100)]
    pen.poly(body, (255, 204, 58, 255), w=5)
    pen.fill([(26, 92), (22, 50), (42, 70), (50, 92)], (255, 236, 150, 255))
    pen.fill([(84, 92), (90, 70), (108, 52), (103, 92)], (222, 150, 20, 255))
    pen.poly([(18, 92), (110, 92), (108, 108), (20, 108)], (230, 160, 26, 255), w=5)
    for cx, cy, col in ((14, 32, (226, 56, 76, 255)), (64, 20, (70, 140, 255, 255)), (114, 32, (60, 200, 120, 255))):
        pen.oval(cx, cy, 8, 8, col, w=4)
    for cx, col in ((40, (226, 56, 76, 255)), (64, (70, 140, 255, 255)), (88, (60, 200, 120, 255))):
        pen.oval(cx, 100, 5, 5, col, w=3)
    pen.line(body + [body[0]], OUT, 5)
    return flat(pen, (14, 32)) + ((255, 220, 100),)


def s_joker():
    """A jester's hat with bells."""
    pen = Pen()
    left = [(24, 100), (22, 70), (8, 24), (46, 58), (50, 100)]
    mid = [(50, 100), (46, 58), (64, 12), (82, 58), (78, 100)]
    right = [(78, 100), (82, 58), (120, 24), (106, 70), (104, 100)]
    pen.poly(left, (226, 56, 76, 255), w=5)
    pen.poly(mid, (70, 140, 255, 255), w=5)
    pen.poly(right, (226, 56, 76, 255), w=5)
    pen.poly([(22, 92), (106, 92), (106, 112), (22, 112)], (255, 204, 58, 255), w=5)
    for cx in (36, 64, 92):
        pen.poly([(cx, 94), (cx + 7, 102), (cx, 110), (cx - 7, 102)], (226, 56, 76, 255), w=3)
    for cx, cy in ((8, 22), (64, 10), (120, 22)):
        pen.oval(cx, cy, 8, 8, (255, 214, 60, 255), w=4)
        pen.oval(cx - 2.5, cy - 2.5, 2.6, 2.6, (255, 255, 220, 255), out=None)
    return flat(pen, (8, 22)) + ((255, 230, 120),)


SKIN_FUNCS = {
    "pixel": s_pixel, "gold": s_gold, "neon": s_neon, "sword": s_sword, "pickaxe": s_pickaxe, "wand": s_wand, "saber": s_saber,
    "banana": s_banana, "carrot": s_carrot, "fish": s_fish, "plane": s_plane, "heart": s_heart, "star": s_star, "rocket": s_rocket,
    "donut": s_donut, "ghost": s_ghost, "crystal": s_crystal, "paw": s_paw, "hand": s_glove, "eye": s_eye, "hammer": s_hammer,
    "ace": s_ace, "crown": s_crown, "joker": s_joker,
}


# ------------------------------------------------------------------------------------------------ the hover variant
def hover_version(img, hot, glow):
    """The picture with a soft glow around it (the hotspot stays where it was)."""
    Image, ImageDraw, ImageFilter = _pil()
    big = img.resize((N, N), Image.LANCZOS)
    alpha = big.getchannel("A")
    halo = alpha.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(4 * K))
    glow_layer = Image.new("RGBA", (N, N), tuple(glow) + (0,))
    glow_layer.putalpha(halo.point(lambda v: min(255, int(v * 1.9))))
    out = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    out.alpha_composite(glow_layer)
    out.alpha_composite(big)
    return out.resize((128, 128), Image.LANCZOS)


def _hammer_picture():
    """The hammer the way it was asked for (a steel mallet with a wooden handle): (normal, hover, hotspot) on the 128 sheet."""
    try:
        import base64
        import io
        Image = _pil()[0]
        from toolbox_app.cursor_skin_pics import HAMMER_PIC

        def load(key):
            return Image.open(io.BytesIO(base64.b64decode("".join(HAMMER_PIC[key])))).convert("RGBA")
        return load("normal"), load("hover"), tuple(HAMMER_PIC["hot"])
    except Exception:                                        # noqa: BLE001 - the drawn hammer below is the fallback
        return None


def build(sid):
    """(normal picture, hover picture, hotspot) on the 128 sheet for a drawn skin, or None."""
    if sid == "hammer":
        pic = _hammer_picture()
        if pic is not None:
            return pic
    fn = SKIN_FUNCS.get(sid)
    if fn is None:
        return None
    img, hot, glow = fn()
    return img, hover_version(img, hot, glow), hot
