"""8-bit icons for fishing: the rod (the Fishing licence), the Fish coin, the baits, the bobbers, the chest and the node of the prestige web.
Same 16 x 16 grid as the other icons of the slot machine; put into slots_icons.DRAW when this module is imported."""
from toolbox_app import slots_fish as sf
from toolbox_app import slots_icons as ic


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _dark(c, f=0.6):
    return tuple(int(v * f) for v in c)


def _rod(p):                                                # a rod with a line and a little fish on the hook
    for i in range(10):
        p.px(2 + i, 13 - i, (150, 100, 50)); p.px(3 + i, 13 - i, (100, 60, 28))
    p.line(12, 4, 13, 12, (230, 230, 240))
    p.poly([(9, 11), (11, 9), (14, 10), (15, 12), (14, 14), (11, 14)], (74, 163, 255)); p.poly([(15, 12), (16, 10), (16, 14)], (36, 90, 170))
    p.px(11, 11, (255, 255, 255)); p.px(10, 11, (20, 20, 28))
    p.rect(1, 13, 3, 14, (200, 208, 218))


def _fcoin(p):                                              # a blue-green coin with a little fish on it
    p.disc(8, 8, 7, (20, 110, 140)); p.disc(8, 8, 6, (58, 208, 216)); p.disc(8, 8, 4, (20, 110, 140))
    p.poly([(5, 8), (8, 6), (11, 8), (8, 10)], (255, 240, 160)); p.poly([(11, 8), (13, 6), (13, 10)], (255, 240, 160)); p.px(7, 7, (20, 20, 28))
    p.px(4, 4, (230, 255, 255)); p.px(5, 3, (230, 255, 255))


def _chest(p):                                              # a treasure chest
    p.rect(2, 6, 13, 13, (160, 104, 52)); p.rect(2, 4, 13, 7, (200, 140, 70)); p.rect(2, 7, 13, 8, (255, 210, 63))
    p.rect(7, 7, 8, 10, (255, 210, 63)); p.px(7, 9, (20, 20, 28)); p.rect(2, 12, 13, 13, (100, 60, 28))
    p.px(4, 5, (255, 230, 160)); p.px(11, 3, (255, 255, 255)); p.px(12, 2, (255, 255, 255))


def _n_fish(p):                                             # a fish on a teal disc
    p.disc(8, 8, 7, (20, 90, 110)); p.poly([(3, 8), (7, 4), (11, 5), (13, 8), (11, 11), (7, 12)], (255, 210, 63)); p.poly([(3, 8), (1, 5), (1, 11)], (255, 154, 60))
    p.px(10, 7, (20, 20, 28)); p.px(6, 6, (255, 240, 160)); p.px(7, 9, (255, 154, 60))


def _bait(color):
    c = _rgb(color)

    def draw(p):
        p.rect(4, 5, 11, 13, (160, 104, 52)); p.rect(3, 4, 12, 5, (200, 140, 70)); p.rect(5, 7, 10, 11, c)
        p.px(6, 8, (255, 255, 255)); p.px(9, 10, _dark(c)); p.px(7, 2, c); p.px(8, 3, c); p.px(9, 2, c)
    return draw


def _bobber(c1, c2):
    a, b = _rgb(c1), _rgb(c2)

    def draw(p):
        p.rect(7, 1, 8, 3, (230, 230, 240))
        p.disc(8, 8, 5, b); p.rect(3, 4, 13, 8, a); p.disc(8, 8, 5, b) if False else None
        p.rect(3, 9, 13, 11, b); p.px(5, 5, (255, 255, 255)); p.px(6, 5, (255, 255, 255)); p.rect(7, 13, 8, 14, (230, 230, 240))
    return draw


def register():
    ic.DRAW.update({"rod": _rod, "fcoin": _fcoin, "chest": _chest, "n_fish": _n_fish})
    for b in sf.BAITS:
        ic.DRAW["bait_" + b[0]] = _bait(b[5])
    for b in sf.BOBBERS:
        ic.DRAW["bobber_" + b[0]] = _bobber(b[3], b[4])
    if "n_fish" not in ic.BRANCH_ICONS:
        ic.BRANCH_ICONS = ic.BRANCH_ICONS + ("n_fish",)
    ic.KEYS = tuple(ic.DRAW)


register()
