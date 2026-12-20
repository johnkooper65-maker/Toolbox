"""8-bit icons for the garden: one for every crop's material (crop_<id>), the fertilizers (fert_<id>), the sprouts, seeds and the garden node.
They are drawn on the same 16 x 16 grid as the other icons of the slot machine and put into slots_icons.DRAW when this module is imported."""
from toolbox_app import slots_garden as sg
from toolbox_app import slots_icons as ic


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _dark(c, f=0.62):
    return tuple(int(v * f) for v in c)


def _nugget(p, c1, c2):
    d = _dark(c1)
    p.poly([(2, 10), (4, 5), (9, 3), (13, 6), (14, 11), (10, 14), (4, 13)], d)
    p.poly([(3, 9), (5, 5), (9, 4), (12, 6), (13, 10), (9, 12), (5, 12)], c1)
    p.poly([(5, 6), (9, 5), (8, 7), (6, 8)], c2)
    p.px(10, 6, c2); p.px(5, 10, _mix(c1, c2, .4)); p.px(11, 10, d)


def _gem(p, c1, c2):
    d = _dark(c1)
    p.poly([(4, 4), (11, 4), (14, 8), (8, 14), (1, 8)], d)
    p.poly([(4, 5), (11, 5), (13, 8), (8, 13), (2, 8)], c1)
    p.poly([(4, 5), (11, 5), (10, 8), (5, 8)], _mix(c1, c2, .55))
    p.poly([(2, 8), (5, 8), (8, 13)], _mix(c1, d, .5))
    p.px(6, 6, c2); p.px(7, 6, c2)


def _crystal(p, c1, c2):
    d = _dark(c1)
    for x0, top, w in ((3, 6, 3), (6, 2, 4), (10, 5, 3)):
        p.poly([(x0, 14), (x0, top + 3), (x0 + w // 2 + 1, top), (x0 + w, top + 3), (x0 + w, 14)], c1)
        p.rect(x0, top + 4, x0, 13, d)
        p.px(x0 + 1, top + 4, c2); p.px(x0 + 1, top + 5, c2)
    p.rect(2, 14, 13, 14, d)


def _shard(p, c1, c2):
    d = _dark(c1)
    p.poly([(7, 1), (11, 5), (10, 14), (5, 14), (4, 6)], d)
    p.poly([(7, 2), (10, 5), (9, 13), (6, 13), (5, 6)], c1)
    p.poly([(7, 2), (8, 4), (7, 12), (6, 13), (6, 6)], c2)


def _orb(p, c1, c2):
    d = _dark(c1)
    p.disc(8, 8, 6, d); p.disc(8, 8, 5, c1); p.disc(7, 7, 3, _mix(c1, c2, .4))
    p.px(6, 5, c2); p.px(7, 5, c2); p.px(5, 6, c2)


def _cookie(p, c1, c2):
    d = _dark(c1)
    p.disc(8, 8, 6, d); p.disc(8, 8, 5, c1)
    for x, y in ((6, 5), (10, 6), (5, 9), (9, 9), (7, 11), (11, 10), (8, 7)):
        p.px(x, y, c2)
    p.px(5, 6, _mix(c1, (255, 255, 255), .35))


def _meteor(p, c1, c2):
    _nugget(p, c1, _mix(c1, (255, 255, 255), .35))
    for x, y in ((6, 8), (7, 9), (8, 10), (10, 7), (9, 6), (11, 9)):
        p.px(x, y, c2)
    p.px(12, 3, c2); p.px(13, 2, (255, 230, 140)); p.px(2, 3, c2)


def _void(p, c1, c2):
    p.disc(8, 8, 6, c2); p.disc(8, 8, 5, c1)
    p.disc(8, 8, 3, _mix(c1, c2, .25)); p.disc(8, 8, 1, c1)
    for x, y in ((3, 4), (13, 5), (12, 12), (4, 12)):
        p.px(x, y, c2)


def _clock(p, c1, c2):
    d = _dark(c1)
    p.poly([(5, 2), (11, 2), (14, 8), (11, 14), (5, 14), (2, 8)], d)
    p.poly([(5, 3), (10, 3), (13, 8), (10, 13), (5, 13), (3, 8)], c1)
    p.disc(8, 8, 3, c2)
    p.line(8, 8, 8, 5, d); p.line(8, 8, 10, 8, d)


def _flame(p, c1, c2):
    d = _dark(c1)
    p.poly([(8, 1), (12, 7), (13, 11), (8, 15), (3, 11), (4, 7), (6, 5)], d)
    p.poly([(8, 3), (11, 8), (12, 11), (8, 14), (4, 11), (5, 8), (7, 6)], c1)
    p.poly([(8, 8), (10, 11), (8, 13), (6, 11)], c2)


def _star(p, c1, c2):
    d = _dark(c1)
    pts = [(8, 1), (10, 6), (15, 6), (11, 9), (13, 14), (8, 11), (3, 14), (5, 9), (1, 6), (6, 6)]
    p.poly(pts, d)
    p.poly([(8, 2), (10, 6), (13, 7), (10, 9), (11, 12), (8, 10), (5, 12), (6, 9), (3, 7), (6, 6)], c1)
    p.disc(8, 8, 1, c2)


def _swirl(p, c1, c2):
    p.disc(8, 8, 6, c1)
    pts = [(8, 8), (9, 8), (9, 9), (8, 10), (6, 10), (5, 8), (6, 6), (8, 5), (10, 5), (12, 7), (12, 10), (10, 12), (7, 13), (4, 12), (3, 9)]
    for a, b in zip(pts, pts[1:]):
        p.line(a[0], a[1], b[0], b[1], c2)
    p.px(8, 8, c2)


def _infinity(p, c1, c2):
    d = _dark(c1)
    p.disc(5, 8, 3, c1); p.disc(11, 8, 3, c1); p.disc(5, 8, 1, d); p.disc(11, 8, 1, d); p.rect(6, 7, 10, 9, c1)
    p.px(4, 6, c2); p.px(10, 6, c2); p.px(8, 8, c2)


def _cube(p, c1, c2):
    d = _dark(c1)
    p.poly([(8, 2), (14, 5), (8, 8), (2, 5)], _mix(c1, (255, 255, 255), .3))
    p.poly([(2, 5), (8, 8), (8, 14), (2, 11)], c1)
    p.poly([(14, 5), (8, 8), (8, 14), (14, 11)], c2)
    p.line(8, 8, 8, 14, d)


def _ingot(p, c1, c2):
    d = _dark(c1)
    p.poly([(1, 11), (4, 5), (12, 5), (15, 11)], d)
    p.poly([(2, 10), (5, 6), (11, 6), (14, 10)], c1)
    p.rect(1, 11, 14, 13, d); p.rect(2, 11, 13, 12, _mix(c1, d, .4))
    p.rect(5, 6, 9, 7, c2); p.px(4, 8, c2)


def _drop(p, c1, c2):
    d = _dark(c1)
    p.poly([(8, 1), (12, 7), (13, 10), (11, 13), (8, 14), (5, 13), (3, 10), (4, 7)], d)
    p.poly([(8, 3), (11, 8), (12, 10), (10, 12), (8, 13), (6, 12), (4, 10), (5, 8)], c1)
    p.px(6, 9, c2); p.px(6, 10, c2); p.px(7, 11, c2); p.px(7, 6, _mix(c1, c2, .5))


def _bolt(p, c1, c2):
    d = _dark(c1)
    p.poly([(9, 1), (3, 9), (7, 9), (5, 15), (13, 6), (9, 6), (11, 1)], d)
    p.poly([(9, 2), (4, 9), (8, 9), (6, 14), (12, 7), (8, 7), (10, 2)], c1)
    p.px(8, 4, c2); p.px(7, 6, c2); p.px(6, 8, c2)


def _feather(p, c1, c2):
    d = _dark(c1)
    p.poly([(13, 1), (6, 3), (3, 8), (2, 14), (5, 11), (9, 9), (12, 5)], d)
    p.poly([(12, 2), (6, 4), (4, 8), (4, 12), (6, 10), (9, 8), (11, 5)], c1)
    p.line(3, 13, 11, 4, c2); p.px(7, 5, c2); p.px(5, 8, _mix(c1, c2, .5))


SHAPES = {"ingot": _ingot, "drop": _drop, "bolt": _bolt, "feather": _feather, "nugget": _nugget, "gem": _gem, "crystal": _crystal, "shard": _shard, "orb": _orb, "cookie": _cookie, "meteor": _meteor, "void": _void,
          "clock": _clock, "flame": _flame, "star": _star, "swirl": _swirl, "infinity": _infinity, "cube": _cube}


def _crop_icon(shape, c1, c2):
    fn = SHAPES[shape]
    c1, c2 = _rgb(c1), _rgb(c2)
    return lambda p: fn(p, c1, c2)


def _sprout(p):                                             # a sprout: two leaves on a stem (the money of the garden)
    p.rect(7, 8, 8, 14, (60, 140, 60)); p.poly([(7, 8), (2, 4), (2, 8), (6, 10)], (90, 200, 100)); p.poly([(8, 8), (13, 3), (14, 7), (9, 10)], (120, 230, 130))
    p.px(3, 5, (200, 255, 200)); p.px(12, 4, (220, 255, 220)); p.rect(5, 14, 10, 14, (120, 80, 40))


def _seed(p):                                               # a seed packet
    p.rect(3, 2, 12, 14, (230, 220, 190)); p.rect(3, 2, 12, 4, (90, 170, 90)); p.rect(5, 6, 10, 11, (120, 200, 120)); p.px(7, 8, (255, 255, 255))
    p.px(8, 8, (255, 255, 255)); p.px(7, 9, (60, 120, 60)); p.px(8, 9, (60, 120, 60))


def _n_garden(p):                                           # a leaf on a green disc
    p.disc(8, 8, 7, (50, 120, 60)); p.poly([(4, 11), (4, 5), (10, 3), (12, 8), (7, 12)], (150, 235, 120))
    p.line(4, 11, 10, 5, (60, 140, 60)); p.px(6, 5, (230, 255, 220))


def _fert(color):
    c = _rgb(color)

    def draw(p):
        p.poly([(4, 4), (11, 4), (13, 14), (2, 14)], (190, 150, 90)); p.rect(4, 3, 11, 4, (140, 100, 50))
        p.rect(5, 7, 10, 11, c); p.px(6, 8, (255, 255, 255)); p.px(9, 10, _dark(c))
    return draw


def register():
    for cid, _n, _m, _t, _s, _lo, _hi, shape, c1, c2, _leaf, _txt in sg.CROPS:
        ic.DRAW["crop_" + cid] = _crop_icon(shape, c1, c2)
    for fid, col in sg.FERT_COLORS.items():
        ic.DRAW["fert_" + fid] = _fert(col)
    ic.DRAW.update({"sprout": _sprout, "seed": _seed, "n_garden": _n_garden})
    if "n_garden" not in ic.BRANCH_ICONS:
        ic.BRANCH_ICONS = ic.BRANCH_ICONS + ("n_garden",)
    ic.KEYS = tuple(ic.DRAW)


register()
