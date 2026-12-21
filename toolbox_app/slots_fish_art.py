"""8-bit pictures of the fish of the Fishing tab (24 x 18 pixels each, facing right), made from shapes, a body palette and a pattern.
Every fish is a "shape" (the outline: a standard fish, an eel, a jellyfish, an angler, a ray ...) coloured with a palette and a pattern.
Pillow only, no Tk. fish_image(spec) gives an RGBA picture with a dark outline (one dot = one pixel, scaled up by the caller without smoothing)."""
import math
import random
from PIL import Image

W, H = 28, 22                                               # the size of a finished sprite (without the outline)
MW, MH, OX, OY = 40, 32, 8, 6                               # the drawing board is bigger, and the fish is centred on the sprite in the end

# layer numbers on the map
EMPTY, BODY, FIN, EYE, PUPIL, ACCENT, GLOW, TEETH, BELLY, DARKBODY, FIN2, SHINE = range(12)


def _rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Map:
    def __init__(self):
        self.m = [[EMPTY] * MW for _ in range(MH)]

    def put(self, x, y, v, only_empty=False):
        x, y = int(round(x)) + OX, int(round(y)) + OY
        if 0 <= x < MW and 0 <= y < MH and (not only_empty or self.m[y][x] == EMPTY):
            self.m[y][x] = v

    def get(self, x, y):
        x, y = x + OX, y + OY
        return self.m[y][x] if 0 <= x < MW and 0 <= y < MH else EMPTY

    def ellipse(self, cx, cy, rx, ry, v=BODY, only_empty=False):
        for y in range(-OY, MH - OY):
            for x in range(-OX, MW - OX):
                if ((x - cx) / (rx + 0.35)) ** 2 + ((y - cy) / (ry + 0.35)) ** 2 <= 1.0:
                    self.put(x, y, v, only_empty)

    def poly(self, pts, v=FIN, only_empty=False):
        n = len(pts)
        for y in range(-OY, MH - OY):
            for x in range(-OX, MW - OX):
                inside, j = False, n - 1
                for i in range(n):
                    xi, yi = pts[i]
                    xj, yj = pts[j]
                    if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-9) + xi:
                        inside = not inside
                    j = i
                if inside:
                    self.put(x, y, v, only_empty)

    def line(self, x0, y0, x1, y1, v=FIN, thick=1):
        n = int(max(abs(x1 - x0), abs(y1 - y0))) * 2 + 1
        for i in range(n + 1):
            t = i / float(n)
            x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            self.put(x, y, v)
            if thick > 1:
                self.put(x, y + 1, v)

    def cells(self, *vals):
        return [(x, y) for y in range(MH) for x in range(MW) if self.m[y][x] in vals]


# ------------------------------------------------------------------------------------------------ the shapes (each fills the map)
def shape_std(m, rx=8, ry=5, tail=5, dorsal=3, anal=2, long_fins=False, cx=13, cy=9):
    m.ellipse(cx, cy, rx, ry, BODY)
    bx = cx - rx
    th = max(3, ry + 1)
    m.poly([(bx + 2, cy), (bx - tail, cy - th), (bx - tail + 2, cy), (bx - tail, cy + th)], FIN)           # a forked tail
    d = dorsal + (3 if long_fins else 0)
    m.poly([(cx - 3, cy - ry + 1), (cx - 1, cy - ry - d), (cx + 3, cy - ry + 1)] if not long_fins
           else [(cx + 3, cy - ry + 1), (cx - 1, cy - ry - 3), (cx - 7, cy - ry - 3), (cx - 6, cy - ry + 1)], FIN)
    m.poly([(cx - 2, cy + ry - 1), (cx - 3, cy + ry + anal + (2 if long_fins else 0)), (cx + 2, cy + ry - 1)], FIN)
    m.poly([(cx, cy + 1), (cx - 3, cy + 4), (cx + 1, cy + 3)], FIN)                                        # a side fin
    ex, ey = cx + rx - 3, cy - 1
    m.put(ex, ey, EYE); m.put(ex + 1, ey, PUPIL)
    m.put(cx + rx, cy + 1, DARKBODY)                                                                       # the mouth
    return ex, ey


def shape_round(m, r=6, spikes=True, cx=12, cy=9):
    m.ellipse(cx, cy, r, r - 1, BODY)
    bx = cx - r
    m.poly([(bx + 1, cy), (bx - 3, cy - 2), (bx - 3, cy + 2)], FIN)
    m.poly([(cx - 1, cy - r + 1), (cx + 1, cy - r - 1), (cx + 3, cy - r + 1)], FIN)
    m.poly([(cx + 1, cy + 1), (cx - 2, cy + 3), (cx + 1, cy + 3)], FIN)
    if spikes:
        for a in range(0, 360, 28):
            x = cx + math.cos(math.radians(a)) * (r + 1.2)
            y = cy + math.sin(math.radians(a)) * (r - 1 + 1.2)
            if not (-60 < ((a + 180) % 360) - 180 < 60 and abs(math.sin(math.radians(a))) < 0.3):
                m.put(x, y, ACCENT, True)
    m.put(cx + r - 2, cy - 1, EYE); m.put(cx + r - 1, cy - 1, PUPIL); m.put(cx + r - 2, cy - 2, EYE); m.put(cx + r - 1, cy - 2, PUPIL)
    m.put(cx + r, cy + 1, DARKBODY)
    return cx + r - 2, cy - 1


def shape_eel(m, amp=3, thick=3, length=20, fin_tail=True):
    pts = []
    for i in range(length + 1):
        pts.append((2 + i, 9 + amp * math.sin(i * 0.42 + 0.5) * min(1.0, 0.25 + i / 10.0)))
    for i, (x, y) in enumerate(pts):
        th = 1.2 + (thick - 1.2) * min(1.0, i / 8.0)                                                         # thin tail, thick front
        for k in range(int(round(th))):
            m.put(x, y - th / 2.0 + k + 0.5, BODY)
        if 1 <= i < length - 3:
            m.put(x, y - th / 2.0 - 0.6, FIN)                                                                # a low fin along the back
    hx, hy = pts[-1]
    m.ellipse(hx - 1, hy, 2, 1.6, BODY)
    m.put(hx, hy - 1, EYE); m.put(hx + 1, hy - 1, PUPIL)
    m.put(hx + 1, hy + 1, DARKBODY)
    return None


def shape_jelly(m, rx=7, ry=5, cx=12, tent=5, cy=7):
    m.ellipse(cx, cy, rx, ry, BODY)
    for y in range(cy + 1 + OY, MH):
        for x in range(MW):
            if m.m[y][x] == BODY:
                m.m[y][x] = EMPTY
    for x in range(cx - rx, cx + rx + 1):                                                                  # a wavy skirt
        m.put(x, cy + 1 + ((x + 1) % 2), FIN)
    for k in range(tent):
        x = cx - rx + 1 + k * (2 * rx - 2) / max(1, tent - 1)
        ln = 5 + (k * 3) % 4
        for j in range(ln):
            m.put(x + (1 if (j // 2) % 2 else 0) * (1 if k % 2 else -1) * 0.6, cy + 3 + j, FIN2 if k % 2 else FIN)
    m.put(cx - 2, cy - 1, EYE); m.put(cx + 2, cy - 1, EYE); m.put(cx - 2, cy, PUPIL); m.put(cx + 2, cy, PUPIL)
    return None


def shape_angler(m):
    cx, cy = 12, 10
    m.ellipse(cx, cy, 8, 6, BODY)
    m.poly([(cx - 7, cy), (cx - 11, cy - 3), (cx - 11, cy + 3)], FIN)
    m.poly([(cx - 3, cy - 5), (cx - 1, cy - 8), (cx + 2, cy - 5)], FIN)
    m.poly([(cx - 1, cy + 5), (cx - 3, cy + 8), (cx + 2, cy + 5)], FIN)
    for x in range(cx + 2, cx + 9):                                                                          # the big mouth line and teeth
        m.put(x, cy + 2, DARKBODY)
    for x in range(cx + 3, cx + 9, 2):
        m.put(x, cy + 1, TEETH); m.put(x, cy + 3, TEETH)
    m.line(cx + 3, cy - 5, cx + 5, cy - 9, FIN)                                                              # the lantern on a stalk
    m.line(cx + 5, cy - 9, cx + 9, cy - 8, FIN)
    for dx, dy in ((9, -7), (10, -7), (9, -6), (10, -6), (8, -7)):
        m.put(cx + dx, cy + dy, GLOW)
    m.put(cx + 5, cy - 2, EYE); m.put(cx + 6, cy - 2, PUPIL); m.put(cx + 5, cy - 3, EYE); m.put(cx + 6, cy - 3, PUPIL)
    return None


def shape_viper(m):
    cx, cy = 12, 9
    m.ellipse(cx, cy, 8, 3, BODY)
    m.poly([(cx - 7, cy), (cx - 12, cy - 4), (cx - 10, cy), (cx - 12, cy + 4)], FIN)
    m.poly([(cx - 3, cy - 3), (cx - 2, cy - 7), (cx + 1, cy - 3)], FIN)
    m.poly([(cx + 4, cy - 1), (cx + 11, cy - 1), (cx + 11, cy + 3), (cx + 4, cy + 3)], BODY)                # the head with the huge jaw
    for x in range(cx + 5, cx + 11):
        m.put(x, cy + 1, DARKBODY)
    for x in range(cx + 5, cx + 11, 2):
        m.put(x, cy, TEETH); m.put(x, cy + 2, TEETH)
    m.put(cx + 6, cy - 1, EYE); m.put(cx + 7, cy - 1, PUPIL)
    return None


def shape_shark(m, scale=1.0):
    cx, cy = 12, 10
    m.ellipse(cx, cy, 9, 4, BODY)
    m.poly([(cx + 7, cy - 3), (cx + 12, cy + 1), (cx + 8, cy + 3)], BODY)                                    # the snout
    m.poly([(cx - 2, cy - 3), (cx + 1, cy - 8), (cx + 3, cy - 3)], FIN)                                      # the big dorsal fin
    m.poly([(cx - 8, cy), (cx - 12, cy - 6), (cx - 10, cy - 1), (cx - 12, cy + 4)], FIN)
    m.poly([(cx, cy + 3), (cx - 2, cy + 7), (cx + 3, cy + 3)], FIN)
    m.put(cx + 7, cy - 1, EYE); m.put(cx + 8, cy - 1, PUPIL)
    for k in range(3):
        m.put(cx + 3 - k, cy - 1 + k // 2, DARKBODY); m.put(cx + 3 - k, cy + 1, DARKBODY) if k == 1 else None
    return None


def shape_squid(m, arms=5):
    cx, cy = 8, 9
    m.poly([(1, cy), (9, cy - 4), (13, cy - 4), (13, cy + 4), (9, cy + 4)], BODY)                            # the mantle
    m.poly([(1, cy), (5, cy - 5), (7, cy - 3)], FIN)
    m.poly([(1, cy), (5, cy + 5), (7, cy + 3)], FIN)
    m.ellipse(14, cy, 2, 3, BODY)
    for k in range(arms):
        y = cy - 3 + k * 6.0 / max(1, arms - 1)
        ln = 8 if k in (0, arms - 1) else 6 + (k % 2) * 2
        for j in range(ln):
            m.put(16 + j, y + math.sin(j * 0.9 + k) * 0.7, FIN if k % 2 else FIN2)
    m.put(14, cy - 1, EYE); m.put(15, cy - 1, PUPIL)
    return None


def shape_octopus(m):
    cx, cy = 10, 6
    m.ellipse(cx, cy, 6, 5, BODY)
    for k in range(7):
        x = cx - 5 + k * 10.0 / 6
        for j in range(8):
            m.put(x + math.sin(j * 0.8 + k) * (1 + j * 0.15) * (1 if k % 2 else -1) * 0.7 + (j * (k - 3)) * 0.12, cy + 5 + j, FIN if k % 2 else FIN2)
    m.put(cx - 2, cy + 1, EYE); m.put(cx + 2, cy + 1, EYE); m.put(cx - 2, cy + 2, PUPIL); m.put(cx + 2, cy + 2, PUPIL)
    return None


SEAHORSE = (
    "..........BB.......",
    ".........BBBB......",
    "........BBBBBBB....",
    "........BBEPBBBBBBB",
    "........BBBBBBBBBBB",
    "........BBBBB......",
    ".......BBBBB.......",
    "....FF.BBBBB.......",
    "...FFF.BBBBBB......",
    "...FF..BBBBBBB.....",
    "...FF..BBBBBB......",
    "........BBBBB......",
    ".........BBBB......",
    ".........BBB.......",
    "........BBBB.......",
    ".......BBBB........",
    ".......BBB.........",
    ".......BBBB........",
)


def _ascii(m, rows, ox=0, oy=0, mp=None):
    mp = mp or {"B": BODY, "F": FIN, "E": EYE, "P": PUPIL, "A": ACCENT, "D": DARKBODY, "G": GLOW, "T": TEETH}
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in mp:
                m.put(x + ox, y + oy, mp[ch])


def shape_seahorse(m):
    _ascii(m, SEAHORSE, 2, 0)
    for k in range(5):                                                                                       # the crest and the spiny back
        m.put(11 + k // 2, k - 1 if k else 0, FIN)
    for y in (6, 8, 10):
        m.put(8, y, FIN2)
    return None


def shape_box(m):
    cx, cy = 12, 9
    m.poly([(cx - 6, cy - 5), (cx + 5, cy - 5), (cx + 8, cy - 2), (cx + 8, cy + 3), (cx + 5, cy + 6), (cx - 6, cy + 6), (cx - 8, cy + 3), (cx - 8, cy - 3)], BODY)
    m.poly([(cx - 8, cy), (cx - 12, cy - 2), (cx - 12, cy + 2)], FIN)
    m.poly([(cx - 1, cy + 6), (cx + 1, cy + 8), (cx + 3, cy + 6)], FIN)
    m.poly([(cx - 3, cy - 5), (cx - 1, cy - 8), (cx + 1, cy - 5)], FIN)
    m.put(cx + 5, cy - 1, EYE); m.put(cx + 6, cy - 1, PUPIL)
    m.put(cx + 8, cy + 1, DARKBODY)
    return None


def shape_lion(m):
    cx, cy = 12, 9
    m.ellipse(cx, cy, 6, 4, BODY)
    m.poly([(cx - 5, cy), (cx - 10, cy - 3), (cx - 10, cy + 3)], FIN)
    for k in range(7):                                                                                       # the spiky fan fins
        a = math.radians(-150 + k * 20)
        m.line(cx - 1, cy - 3, cx - 1 + math.cos(a) * 9, cy - 3 + math.sin(a) * 9, FIN if k % 2 else FIN2)
    for k in range(5):
        a = math.radians(20 + k * 25)
        m.line(cx + 1, cy + 2, cx + 1 + math.cos(a) * 7, cy + 2 + math.sin(a) * 7, FIN2 if k % 2 else FIN)
    m.put(cx + 4, cy - 1, EYE); m.put(cx + 5, cy - 1, PUPIL)
    return None


def shape_pike(m, snout=3):
    cx, cy = 11, 9
    m.ellipse(cx, cy, 9, 3, BODY)
    m.poly([(cx + 7, cy - 2), (cx + 11 + snout, cy), (cx + 7, cy + 2)], BODY)
    m.poly([(cx - 8, cy), (cx - 11, cy - 4), (cx - 9, cy), (cx - 11, cy + 4)], FIN)
    m.poly([(cx - 6, cy - 2), (cx - 5, cy - 5), (cx - 1, cy - 2)], FIN)
    m.poly([(cx - 6, cy + 2), (cx - 5, cy + 5), (cx - 1, cy + 2)], FIN)
    m.put(cx + 6, cy - 1, EYE); m.put(cx + 7, cy - 1, PUPIL)
    return None


def shape_sword(m):
    cx, cy = 11, 9
    m.ellipse(cx, cy, 8, 3, BODY)
    m.line(cx + 6, cy - 1, 23, cy - 2, BODY)
    m.line(cx + 6, cy, 23, cy - 2, BODY)
    m.poly([(cx - 7, cy), (cx - 11, cy - 5), (cx - 9, cy), (cx - 11, cy + 5)], FIN)
    m.poly([(cx - 3, cy - 3), (cx, cy - 8), (cx + 4, cy - 3)], FIN)
    m.poly([(cx - 1, cy + 3), (cx - 2, cy + 6), (cx + 2, cy + 3)], FIN)
    m.put(cx + 5, cy - 1, EYE); m.put(cx + 6, cy - 1, PUPIL)
    return None


def shape_ray(m):
    cx, cy = 11, 9
    m.poly([(cx + 10, cy), (cx + 2, cy - 7), (cx - 3, cy - 6), (cx - 6, cy), (cx - 3, cy + 6), (cx + 2, cy + 7)], BODY)
    m.poly([(cx - 5, cy - 1), (cx - 11, cy - 6), (cx - 12, cy - 4), (cx - 6, cy + 1)], FIN)
    m.line(cx - 5, cy, 0, cy + 5, FIN)
    m.put(cx + 6, cy - 2, EYE); m.put(cx + 7, cy - 2, PUPIL); m.put(cx + 6, cy + 2, EYE); m.put(cx + 7, cy + 2, PUPIL)
    return None


def shape_whale(m):
    cx, cy = 12, 10
    m.ellipse(cx, cy, 10, 6, BODY)
    m.poly([(cx - 9, cy + 1), (cx - 13, cy - 4), (cx - 12, cy - 6), (cx - 8, cy - 3)], FIN)
    m.poly([(cx - 9, cy + 1), (cx - 12, cy + 5), (cx - 8, cy + 3)], FIN)
    m.poly([(cx + 1, cy + 3), (cx - 3, cy + 7), (cx + 3, cy + 5)], FIN)
    m.put(cx + 6, cy - 1, EYE); m.put(cx + 7, cy - 1, PUPIL)
    for x in range(cx + 2, cx + 10):
        m.put(x, cy + 2, DARKBODY)
    return None


SHAPES = {"std": shape_std, "round": shape_round, "eel": shape_eel, "jelly": shape_jelly, "angler": shape_angler, "viper": shape_viper, "shark": shape_shark,
          "squid": shape_squid, "octopus": shape_octopus, "seahorse": shape_seahorse, "box": shape_box, "lion": shape_lion, "pike": shape_pike,
          "sword": shape_sword, "ray": shape_ray, "whale": shape_whale}


# ------------------------------------------------------------------------------------------------ patterns on the body
def apply_pattern(m, name, seed):
    rnd = random.Random(seed)
    body = m.cells(BODY)
    if not body or name == "none":
        return
    xs = [x for x, _ in body]
    ys = [y for _, y in body]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    for x, y in body:
        u = (x - x0) / float(max(1, x1 - x0))
        v = (y - y0) / float(max(1, y1 - y0))
        hit = False
        if name == "stripes":
            hit = (x % 4) in (0, 1) and 0.12 < u < 0.82
        elif name == "bands":
            hit = int(u * 12) in (2, 3) or int(u * 12) in (7, 8)
        elif name == "spots":
            hit = (x * 7 + y * 13 + seed) % 9 == 0 or (x * 3 + y * 5 + seed) % 11 == 0
        elif name == "lateral":
            hit = 0.42 < v < 0.58 and 0.1 < u < 0.9
        elif name == "patches":
            hit = ((x // 3) * 5 + (y // 3) * 11 + seed) % 7 in (0, 1)
        elif name == "belly_dots":
            hit = v > 0.62 and (x % 3 == 0) and (y % 2 == 0)
        elif name == "scales":
            hit = (x + y) % 3 == 0 and 0.15 < u < 0.85
        elif name == "chips":
            hit = (x * 5 + y * 3 + seed) % 8 == 0
        elif name == "stars":
            hit = (x * 11 + y * 7 + seed) % 10 == 0
        elif name == "zig":
            hit = abs(((x + (y % 2) * 2) % 6) - 3) <= 0 and 0.2 < v < 0.8
        elif name == "bones":
            hit = (0.45 < v < 0.55) or (x % 3 == 0 and 0.25 < v < 0.75 and 0.15 < u < 0.7)
        elif name == "rainbow":
            m.m[y][x] = [BODY, ACCENT, GLOW, FIN, FIN2][int(v * 5) % 5] if int(v * 5) % 5 else BODY
            continue
        elif name == "glitch":
            hit = rnd.random() < 0.22
        elif name == "clock":
            hit = False
        elif name == "rings":
            d = math.hypot((x - (x0 + x1) / 2.0) / max(1, (x1 - x0) / 2.0), (y - (y0 + y1) / 2.0) / max(1, (y1 - y0) / 2.0))
            hit = abs(d - 0.55) < 0.12 or d < 0.16
        elif name == "crystals":
            hit = (x + 2 * y) % 5 == 0
        if hit:
            m.m[y][x] = ACCENT


# ------------------------------------------------------------------------------------------------ colours and the picture
def render(spec):
    """spec = dict(shape, body, belly, fin, accent, pattern, seed, glow, shape_args). Returns an RGBA picture, W x H, with the outline."""
    m = Map()
    args = spec.get("shape_args", {})
    SHAPES[spec["shape"]](m, **args)
    body = _rgb(spec["body"])
    belly = _rgb(spec.get("belly", spec["body"]))
    fin = _rgb(spec.get("fin", spec["body"]))
    accent = _rgb(spec.get("accent", "#ffffff"))
    glow = _rgb(spec.get("glow", "#fff4a0"))
    if spec.get("pattern") and spec["pattern"] != "none":
        apply_pattern(m, spec["pattern"], spec.get("seed", 1))
    cells = m.cells(BODY, ACCENT)
    ys = [y for _, y in cells] or [0]
    y0, y1 = min(ys), max(ys)
    dark = _mix(body, (0, 0, 20), 0.35)
    im = Image.new("RGBA", (MW, MH), (0, 0, 0, 0))
    px = im.load()
    for y in range(MH):
        for x in range(MW):
            v = m.m[y][x]
            if v == EMPTY:
                continue
            t = (y - y0) / float(max(1, y1 - y0))
            if v == BODY:
                c = _mix(dark, body, min(1.0, t * 3.0)) if t < 0.33 else (body if t < 0.62 else _mix(body, belly, min(1.0, (t - 0.62) * 3.0)))
                if (x + y) % 2 == 0 and 0.28 < t < 0.4:
                    c = _mix(dark, body, 0.5)                                                                # a dithered shadow along the back
            elif v == ACCENT:
                c = accent if t < 0.75 else _mix(accent, belly, 0.4)
            elif v == FIN:
                c = fin
            elif v == FIN2:
                c = _mix(fin, (255, 255, 255), 0.25)
            elif v == EYE:
                c = (255, 255, 255)
            elif v == PUPIL:
                c = (15, 15, 30)
            elif v == GLOW:
                c = glow
            elif v == TEETH:
                c = (245, 245, 235)
            elif v == DARKBODY:
                c = _mix(body, (0, 0, 0), 0.65)
            else:
                c = body
            px[x, y] = c + (255,)
    # the highlight on the back
    for x, y in m.cells(BODY):
        t = (y - y0) / float(max(1, y1 - y0))
        if t < 0.22 and (x + y) % 3 == 0 and m.m[y - 1][x] == EMPTY:
            px[x, y] = _mix(body, (255, 255, 255), 0.4) + (255,)
    # the fish goes to the middle of the sprite (a few have a long snout or tentacles: they just get as much room as they need)
    bb = im.getbbox() or (0, 0, 1, 1)
    fish = im.crop(bb)
    out = Image.new("RGBA", (W + 2, H + 2), (0, 0, 0, 0))
    out.paste(fish, (1 + max(0, (W - fish.width) // 2), 1 + max(0, (H - fish.height) // 2)))
    op = out.load()
    ol = _mix(body, (0, 0, 15), 0.82)
    src = out.copy().load()
    for y in range(H + 2):
        for x in range(W + 2):
            if src[x, y][3] == 0:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < W + 2 and 0 <= ny < H + 2 and src[nx, ny][3]:
                        op[x, y] = ol + (255,)
                        break
    return out


def crop(im):
    bb = im.getbbox()
    return im.crop(bb) if bb else im
