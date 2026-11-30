"""Little pictures for the Paint tool buttons (pencil, eraser, bucket ...).

Every icon is drawn with Pillow at 8x size and shrunk, so the edges are smooth and nothing has to ship next to the
program.  `tool_icon(tool_id, px, fg, hi)` returns an RGBA picture; `fg` is the main line colour and `hi` a second
colour for small details (the paint drop of the bucket, the star of the magic wand ...).
"""
import math

from PIL import Image, ImageDraw

SS = 8                                   # draw this many times bigger, then shrink
GRID = 32.0                              # all coordinates below are on a 32 x 32 grid


def _rgba(color, alpha=255):
    if isinstance(color, str):
        c = color.lstrip("#")
        return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), alpha)
    return (color[0], color[1], color[2], alpha)


class _Pen:
    """Drawing helper working in grid units."""

    def __init__(self, px, fg, hi):
        self.S = px * SS
        self.u = self.S / GRID
        self.img = Image.new("RGBA", (self.S, self.S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)
        self.fg, self.hi = _rgba(fg), _rgba(hi)

    def p(self, *pts):
        return [(x * self.u, y * self.u) for x, y in pts]

    def w(self, width):
        return max(1, round(width * self.u))

    def line(self, pts, width=2.4, color=None):
        pts = self.p(*pts)
        self.d.line(pts, fill=color or self.fg, width=self.w(width), joint="curve")
        r = self.w(width) / 2.0                 # round ends
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=color or self.fg)

    def poly(self, pts, fill=None, outline=None, width=2.0):
        pts = self.p(*pts)
        if fill is not None:
            self.d.polygon(pts, fill=fill)
        if outline is not None:
            self.d.line(pts + [pts[0]], fill=outline, width=self.w(width), joint="curve")

    def rect(self, box, fill=None, outline=None, width=2.0, radius=0.0):
        x0, y0, x1, y1 = [v * self.u for v in box]
        if radius:
            self.d.rounded_rectangle([x0, y0, x1, y1], radius=radius * self.u, fill=fill, outline=outline,
                                     width=self.w(width))
        else:
            self.d.rectangle([x0, y0, x1, y1], fill=fill, outline=outline, width=self.w(width))

    def oval(self, box, fill=None, outline=None, width=2.0):
        x0, y0, x1, y1 = [v * self.u for v in box]
        self.d.ellipse([x0, y0, x1, y1], fill=fill, outline=outline, width=self.w(width))

    def arc(self, box, a0, a1, width=2.4, color=None):
        x0, y0, x1, y1 = [v * self.u for v in box]
        self.d.arc([x0, y0, x1, y1], a0, a1, fill=color or self.fg, width=self.w(width))

    def rotate(self, degrees):
        """Turn everything drawn so far around the centre (counter-clockwise)."""
        self.img = self.img.rotate(degrees, resample=Image.BICUBIC, center=(self.S / 2, self.S / 2))
        self.d = ImageDraw.Draw(self.img)

    def done(self, px):
        return self.img.resize((px, px), Image.LANCZOS)


def _faded(color, alpha):
    c = _rgba(color)
    return (c[0], c[1], c[2], alpha)


# ---------------------------------------------------------------- one drawing function per tool
def _pencil(g):
    g.poly([(3, 16), (8, 11.5), (27, 11.5), (27, 20.5), (8, 20.5)], fill=_faded(g.fg, 70), outline=g.fg, width=1.8)
    g.line([(8, 11.5), (8, 20.5)], 1.6)
    g.poly([(3, 16), (6, 14.3), (6, 17.7)], fill=g.hi)
    g.line([(23, 11.5), (23, 20.5)], 1.6)
    g.rotate(45)


def _brush(g):
    g.line([(14, 16), (29, 16)], 3.2)                           # handle
    g.rect((9.5, 12.5, 15, 19.5), fill=_faded(g.fg, 110), outline=g.fg, width=1.6, radius=1)      # ferrule
    g.poly([(9.5, 13), (4, 12), (2, 16), (4, 20), (9.5, 19)], fill=g.hi)                          # bristles
    g.rotate(45)


def _eraser(g):
    g.rect((4, 11, 28, 22), fill=_faded(g.fg, 55), outline=g.fg, width=1.8, radius=2.5)
    g.rect((4, 11, 14, 22), fill=g.hi, outline=g.fg, width=1.8, radius=2.5)
    g.rotate(-35)


def _fill(g):
    g.arc((10, 4, 22, 17), 180, 360, 1.8)                       # handle
    g.poly([(7, 13), (25, 13), (22.5, 27), (9.5, 27)], fill=_faded(g.fg, 55), outline=g.fg, width=1.8)
    g.line([(8, 18), (24, 18)], 1.4)
    g.rotate(25)
    g.poly([(27.5, 17.5), (30, 22), (27.5, 24.5), (25, 22)], fill=g.hi)    # a drop of paint
    g.oval((25, 21, 30, 26), fill=g.hi)


def _picker(g):
    """An eyedropper: rubber bulb, collar, glass tube with colour in it and a pointed tip.  It is drawn standing up
    in the middle of the grid and then tipped over, so every part stays inside the picture."""
    g.rect((12.2, 2.6, 19.8, 11.2), fill=g.hi, radius=3.6)                                   # rubber bulb
    g.rect((9.6, 10.6, 22.4, 14.4), fill=g.fg, radius=1.4)                                   # collar
    g.rect((12.6, 14.4, 19.4, 25.2), fill=_faded(g.fg, 60), outline=g.fg, width=1.7)         # glass tube
    g.rect((13.9, 19.0, 18.1, 25.2), fill=g.hi)                                              # the colour it holds
    g.poly([(12.6, 25.2), (19.4, 25.2), (16.9, 30.0), (15.1, 30.0)], fill=g.fg)             # tip
    g.rotate(-45)


def _text(g):
    g.line([(6, 27), (16, 4.5), (26, 27)], 3.0)
    g.line([(10.2, 19.5), (21.8, 19.5)], 2.6)


def _line(g):
    g.line([(6, 26), (26, 6)], 2.8)
    g.rect((3.5, 23.5, 8.5, 28.5), fill=g.hi)
    g.rect((23.5, 3.5, 28.5, 8.5), fill=g.hi)


def _rect(g):
    g.rect((4.5, 8, 27.5, 24), outline=g.fg, width=2.6)


def _rounded(g):
    g.rect((4.5, 8, 27.5, 24), outline=g.fg, width=2.6, radius=6)


def _ellipse(g):
    g.oval((4, 7, 28, 25), outline=g.fg, width=2.6)


def _dashed_rect(g, x0, y0, x1, y1, width=2.2, dash=3.4, gap=2.4):
    for (ax, ay), (bx, by) in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        length = math.hypot(bx - ax, by - ay)
        pos = 0.0
        while pos < length:
            end = min(length, pos + dash)
            t0, t1 = pos / length, end / length
            g.d.line(g.p((ax + (bx - ax) * t0, ay + (by - ay) * t0), (ax + (bx - ax) * t1, ay + (by - ay) * t1)),
                     fill=g.fg, width=g.w(width))
            pos += dash + gap


def _select(g):
    _dashed_rect(g, 5, 7, 27, 25)


def _dashed_ellipse(g, box, width=2.2, step=24):
    for a in range(0, 360, step):
        g.arc(box, a, a + step * 0.58, width)


def _oval_select(g):
    _dashed_ellipse(g, (4.5, 6.5, 27.5, 25.5))


def _lasso(g):
    _dashed_ellipse(g, (4.5, 4.5, 27.5, 22.5), step=26)
    g.line([(11, 21.5), (9, 25), (11.5, 28), (14.5, 27)], 2.0, g.hi)       # the rope


def _wand(g):
    g.line([(5, 27), (19, 13)], 3.8)
    g.line([(5, 27), (9, 23)], 3.8, g.hi)
    cx, cy = 23.5, 8.5                                             # a four-pointed sparkle
    r, q = 6.5, 1.8
    g.poly([(cx, cy - r), (cx + q, cy - q), (cx + r, cy), (cx + q, cy + q), (cx, cy + r), (cx - q, cy + q),
            (cx - r, cy), (cx - q, cy - q)], fill=g.hi)
    g.oval((4.5, 5.5, 7.5, 8.5), fill=g.hi)
    g.oval((25.5, 21, 28, 23.5), fill=g.hi)


def _move(g):
    g.line([(16, 4.5), (16, 27.5)], 2.4)
    g.line([(4.5, 16), (27.5, 16)], 2.4)
    for pts in (((16, 2), (12, 7), (20, 7)), ((16, 30), (12, 25), (20, 25)),
                ((2, 16), (7, 12), (7, 20)), ((30, 16), (25, 12), (25, 20))):
        g.poly(list(pts), fill=g.fg)


def _zoom(g):
    g.oval((4.5, 4.5, 20.5, 20.5), fill=_faded(g.hi, 60), outline=g.fg, width=2.6)
    g.line([(18.5, 18.5), (27.5, 27.5)], 4.2)
    g.line([(9, 12.5), (16, 12.5)], 2.0)
    g.line([(12.5, 9), (12.5, 16)], 2.0)


def _pan(g):
    for x, top in ((9.3, 6.5), (13.4, 4), (17.5, 4.8), (21.6, 8.3)):         # fingers
        g.rect((x - 1.7, top, x + 1.7, 20), fill=g.fg, radius=1.7)
    g.rect((7.3, 13.5, 25.2, 27), fill=g.fg, radius=5)                       # palm
    g.poly([(7.6, 18.5), (4.2, 14.5), (6.5, 12.7), (10.2, 16)], fill=g.fg)    # thumb
    g.oval((2.6, 11.7, 7.2, 16.3), fill=g.fg)
    for x in (11.35, 15.45, 19.55):                                          # little gaps between the fingers
        g.d.line(g.p((x, 11), (x, 17.5)), fill=(0, 0, 0, 0), width=g.w(0.9))


DRAWERS = {
    "pencil": _pencil, "brush": _brush, "eraser": _eraser, "fill": _fill, "picker": _picker, "text": _text,
    "line": _line, "rect": _rect, "rounded": _rounded, "ellipse": _ellipse, "select": _select, "oval": _oval_select,
    "lasso": _lasso, "wand": _wand, "move": _move, "zoom": _zoom, "pan": _pan,
}


def tool_icon(tool_id, px=28, fg="#222222", hi="#3b82f6"):
    """The picture for one tool (an RGBA Pillow image, px x px)."""
    g = _Pen(px, fg, hi)
    DRAWERS.get(tool_id, _rect)(g)
    return g.done(px)
