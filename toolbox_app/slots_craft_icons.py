"""The 8-bit icons of crafting: one for each of the 30 trinkets (drawn by kind and tinted with the trinket's colour), the new upgrade icons (rows, diagonals,
columns) and the icons of the Powerups and Crafting branches of the prestige web. Same 16 x 16 pen as slots_icons.py; this module adds its icons to DRAW."""
from toolbox_app import slots_icons as ic
from toolbox_app import slots_craft as sc
from toolbox_app import slots_gacha as sg


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _dk(c, f=0.62):
    return tuple(int(v * f) for v in c)


def _lt(c, f=0.45):
    return tuple(int(v + (255 - v) * f) for v in c)


def _kind(name, fn):
    def maker(col):
        c = _hex(col)

        def draw(p):
            fn(p, c, _dk(c), _lt(c))
        return draw
    return name, maker


def k_coin(p, c, d, l):
    p.disc(7, 8, 6, d); p.disc(7, 8, 5, c); p.rect(6, 4, 8, 11, d); p.rect(7, 5, 7, 10, l); p.px(4, 5, l); p.px(5, 4, l)


def k_ring(p, c, d, l):
    p.disc(7, 9, 5, c); p.disc(7, 9, 3, (0, 0, 0, 0)); p.rect(6, 2, 8, 4, ic.C); p.px(7, 1, ic.W); p.px(3, 7, l); p.px(4, 6, l)
    for y in range(16):
        for x in range(16):
            if (x - 7) ** 2 + (y - 9) ** 2 <= 9.3:
                p.im.putpixel((x, y), (0, 0, 0, 0))
    p.rect(6, 2, 8, 4, ic.C); p.px(7, 1, ic.W)


def k_paw(p, c, d, l):
    p.disc(7, 10, 3.4, c)
    for x, y in ((3, 5), (6, 3), (9, 3), (12, 5)):
        p.disc(x, y, 1.6, c)
    p.px(6, 9, l); p.px(7, 12, d); p.px(8, 12, d)


def k_pig(p, c, d, l):
    p.disc(7, 8, 5, c); p.rect(11, 7, 14, 9, d); p.px(12, 8, ic.K); p.rect(4, 2, 5, 4, c); p.rect(5, 12, 5, 14, d); p.rect(9, 12, 9, 14, d)
    p.px(9, 6, ic.K); p.rect(5, 4, 8, 4, ic.K); p.px(5, 6, l); p.px(6, 6, l)


def k_seed(p, c, d, l):
    p.disc(7, 9, 5, c); p.rect(6, 1, 7, 5, ic.GD); p.rect(8, 2, 10, 3, ic.G); p.px(5, 7, l); p.px(5, 8, l); p.px(9, 11, d)


def k_watch(p, c, d, l):
    p.disc(7, 9, 5.4, ic.S); p.disc(7, 9, 4.2, c); p.rect(6, 1, 8, 3, ic.SD)
    p.line(7, 9, 7, 6, ic.K); p.line(7, 9, 10, 9, ic.K); p.px(7, 9, ic.R)


def k_clover(p, c, d, l):
    pts = ((5, 4), (10, 4), (5, 9), (10, 9))
    for x, y in pts:
        p.disc(x, y, 3.1, d)
    for x, y in pts:
        p.disc(x, y, 2.2, c)
    p.disc(7.5, 6.5, 1.3, d)
    for x, y in pts:
        p.px(x - 1, y - 1, l)
    p.rect(7, 11, 8, 14, _GRD); p.px(9, 14, _GRD); p.px(10, 13, _GRD)


def k_bell(p, c, d, l):
    p.poly([(7, 1), (11, 6), (13, 12), (2, 12), (4, 6)], c); p.rect(2, 11, 13, 12, d); p.disc(7, 14, 1.2, ic.BRD); p.px(5, 5, l); p.px(5, 7, l); p.px(7, 0, ic.K)


def k_die(p, c, d, l):
    p.rect(2, 2, 13, 13, c); p.rect(2, 13, 13, 13, d); p.rect(13, 2, 13, 13, d)
    for x, y in ((4, 4), (10, 4), (7, 7), (4, 10), (10, 10)):
        p.rect(x, y, x + 1, y + 1, ic.K)


def k_book(p, c, d, l):
    p.rect(2, 2, 13, 13, d); p.rect(3, 2, 12, 12, c); p.rect(4, 4, 11, 4, ic.W); p.rect(4, 7, 11, 7, ic.W); p.rect(4, 10, 9, 10, ic.W); p.px(11, 11, ic.R)


def k_net(p, c, d, l):
    p.rect(2, 2, 13, 13, d)
    for i in range(3, 14, 3):
        p.line(2, i, 13, i, c); p.line(i, 2, i, 13, c)
    p.rect(2, 2, 13, 2, l)


def k_compass(p, c, d, l):
    p.disc(7, 8, 6, d); p.disc(7, 8, 5, ic.W); p.poly([(7, 3), (9, 8), (7, 7), (5, 8)], ic.R); p.poly([(7, 13), (9, 8), (7, 9), (5, 8)], ic.S)
    p.px(7, 1, c); p.px(7, 15, c)


def k_tooth(p, c, d, l):
    p.rect(3, 2, 12, 8, c); p.rect(3, 8, 5, 14, c); p.rect(10, 8, 12, 14, c); p.rect(6, 8, 9, 10, c); p.px(4, 3, l); p.px(5, 3, l); p.px(11, 7, d); p.px(4, 12, d)


def k_magnet(p, c, d, l):
    p.rect(2, 3, 5, 11, c); p.rect(10, 3, 13, 11, c); p.rect(5, 10, 10, 13, d); p.rect(2, 2, 5, 4, ic.W); p.rect(10, 2, 13, 4, ic.W); p.px(3, 6, l); p.px(11, 6, l)
    p.rect(6, 10, 9, 11, c)


def k_hourglass(p, c, d, l):
    p.rect(3, 1, 12, 2, d); p.rect(3, 13, 12, 14, d); p.poly([(4, 3), (11, 3), (8, 7), (7, 7)], ic.W); p.poly([(7, 8), (8, 8), (11, 12), (4, 12)], ic.W)
    p.poly([(5, 10), (10, 10), (11, 12), (4, 12)], c); p.px(7, 8, c); p.px(7, 9, c)


def k_cube(p, c, d, l):
    p.poly([(7, 1), (13, 4), (7, 7), (1, 4)], l); p.poly([(1, 4), (7, 7), (7, 14), (1, 11)], c); p.poly([(13, 4), (7, 7), (7, 14), (13, 11)], d)


def k_glove(p, c, d, l):
    p.rect(3, 7, 13, 12, c)
    for x0, y0, x1 in ((3, 2, 4), (6, 1, 7), (9, 2, 10), (12, 4, 13)):
        p.rect(x0, y0, x1, 7, c)
    p.rect(1, 8, 2, 11, c); p.px(2, 12, c)
    p.rect(4, 12, 12, 14, d); p.rect(3, 12, 3, 14, d); p.px(5, 9, l); p.px(6, 9, l); p.px(4, 3, l); p.px(7, 2, l)


def k_eye(p, c, d, l):
    p.poly([(1, 8), (7, 3), (14, 8), (7, 13)], ic.W); p.disc(7, 8, 3.2, c); p.disc(7, 8, 1.5, ic.K); p.px(6, 7, ic.W); p.rect(1, 8, 1, 8, d)


def k_jar(p, c, d, l):
    p.rect(3, 1, 12, 3, d); p.rect(3, 4, 12, 14, ic.S); p.rect(4, 4, 11, 13, (210, 235, 250)); p.disc(7, 10, 3, c); p.disc(9, 8, 2, l); p.px(5, 5, ic.W)


def k_chip(p, c, d, l):
    p.disc(7, 8, 6, d); p.disc(7, 8, 5, c)
    for a in ((7, 2), (7, 13), (1, 8), (12, 8)):
        p.rect(a[0], a[1], a[0] + 1, a[1] + 1, ic.W)
    p.disc(7, 8, 2.5, ic.W); p.disc(7, 8, 1.4, c)


def k_locket(p, c, d, l):
    p.rect(7, 0, 8, 4, ic.S); p.disc(7, 9, 5, d); p.disc(7, 9, 4, c); p.rect(6, 7, 8, 11, ic.W); p.px(7, 9, ic.R); p.px(4, 7, l); p.px(5, 6, l)


def k_heart(p, c, d, l):
    p.disc(5, 6, 3.4, c); p.disc(10, 6, 3.4, c); p.poly([(1, 7), (14, 7), (7, 14)], c); p.px(4, 4, l); p.px(5, 4, l); p.px(10, 11, d); p.px(9, 12, d)


def k_crown(p, c, d, l):
    p.poly([(1, 12), (1, 4), (4, 8), (7, 2), (10, 8), (13, 4), (13, 12)], ic.Y); p.rect(1, 11, 13, 13, ic.YD)
    for x in (3, 7, 11):
        p.disc(x, 11, 1.2, c)
    p.px(7, 4, ic.W)


def _grid(rows, pal):
    """An icon from 16 rows of 16 characters ('.' = nothing); `pal` maps a character to a colour."""
    def draw(p, c, d, l):
        for y, row in enumerate(rows):
            for x, ch in enumerate(row[:16]):
                if ch == ".":
                    continue
                col = {"c": c, "d": d, "l": l}.get(ch) or pal.get(ch)
                if col is not None:
                    p.px(x, y, col)
    return draw


_W, _S, _SD = (250, 250, 250), (210, 218, 228), (120, 132, 150)
_GEM, _GEMD = (94, 232, 255), (36, 130, 190)
_GR, _GRD = (80, 200, 110), (36, 120, 60)

k_ring = _grid((
    "................",
    ".......ee.......",
    "......eEEe......",
    ".......ee.......",
    "......cccc......",
    ".....cllccc.....",
    "....cl....cc....",
    "...cl......cc...",
    "...cl......dc...",
    "...cc......dc...",
    "...cc......dd...",
    "....cc....dd....",
    ".....cdddddd....",
    "......dddd......",
    "................",
    "................"), {"e": _GEM, "E": _GEMD})

k_paw = _grid((
    ".......ss.......",
    "......s..s......",
    "......s..s......",
    ".......ss.......",
    ".......cc.......",
    "......cccc......",
    ".....cclccc.....",
    "....ccllcccc....",
    "....cclcccccd...",
    "....cccccccdd...",
    "....ccccccdd....",
    ".....cccccdd....",
    ".....cc.cc.dd...",
    "....cc..cc..dd..",
    "....c...c....d..",
    "................"), {"s": _S})

k_hook = _grid((
    "......sss.......",
    "......s.s.......",
    "......sss.......",
    "......ss........",
    "......ss........",
    "......ss........",
    "......ss........",
    "......ss........",
    "......ss........",
    "......cc........",
    "......cc........",
    ".c....cc........",
    ".cc...cd........",
    ".ccc.ccd........",
    "..cccdd.........",
    "...dd..........."), {"s": _S})

k_pen = _grid((
    "..............dd",
    ".............dcd",
    "............dccd",
    "...........dccd.",
    "..........dccd..",
    ".........dlcd...",
    "........dlcd....",
    ".......dwwd.....",
    "......dwwd......",
    ".....sssd.......",
    "....sSsd........",
    "...sSsd.........",
    "..sSd...........",
    ".sSd............",
    "sSd.............",
    "S..............."), {"w": _W, "s": _S, "S": _SD})

k_whistle = _grid((
    "................",
    "................",
    "..........ss....",
    "..........ss....",
    "...cccccc.ss....",
    "..cllllccccc....",
    ".dcllllcccccc...",
    ".dcccccccckkcc..",
    ".dcccccccckkcc..",
    "..dccccccccccc..",
    "...ddddddddddd..",
    "................",
    "................",
    "................",
    "................",
    "................"), {"s": _S, "k": (20, 20, 28)})

k_feather = _grid((
    "..............cc",
    "............cccl",
    "..........cccclc",
    "........ccccllcd",
    "......ccccllccdd",
    ".....cccclcccdd.",
    "....ccclccccdd..",
    "...cclccccddd...",
    "..cllcccddd.....",
    "..cclcddd.......",
    ".dccdd..........",
    ".dsd............",
    "ds..............",
    "s...............",
    "................",
    "................"), {"s": _SD})

k_dice2 = _grid((
    "................",
    "........dddd....",
    ".......dccccd...",
    "......dcwccwcd..",
    "......dcccccd...",
    "......dcwccwcd..",
    "..dddddcccccd...",
    ".dcccccd.dddd...",
    ".dcwccwcd.......",
    ".dcccccd........",
    ".dcwccwcd.......",
    ".dcccccd........",
    "..ddddd.........",
    "................",
    "................",
    "................"), {"w": (30, 20, 40)})

k_lens = _grid((
    "................",
    "....ssssss......",
    "...sddddddS.....",
    "..sdwwlllldS....",
    "..sdwlcccldS....",
    "..sdlccccldS....",
    "..sdlccccldS....",
    "..sdllcclldS....",
    "...sddddddS.....",
    "....SSSSSS.s....",
    "..........bb....",
    "...........bb...",
    "............bb..",
    ".............bb.",
    "..............dd",
    "................"), {"s": _S, "S": _SD, "w": _W, "b": (160, 104, 52)})


KINDS = dict(_kind(n, f) for n, f in (
    ("coin", k_coin), ("ring", k_ring), ("paw", k_paw), ("pig", k_pig), ("seed", k_seed), ("watch", k_watch), ("clover", k_clover), ("bell", k_bell),
    ("die", k_die), ("book", k_book), ("net", k_net), ("compass", k_compass), ("tooth", k_tooth), ("magnet", k_magnet), ("hourglass", k_hourglass),
    ("cube", k_cube), ("glove", k_glove), ("hook", k_hook), ("pen", k_pen), ("eye", k_eye), ("jar", k_jar), ("whistle", k_whistle), ("chip", k_chip),
    ("feather", k_feather), ("lens", k_lens), ("locket", k_locket), ("heart", k_heart), ("dice2", k_dice2), ("crown", k_crown)))


# ---- the new upgrade icons
def _rows(p):                                               # three lines of symbols
    for y in (3, 7, 11):
        p.rect(1, y, 14, y + 2, ic.W if y == 7 else ic.S)
    for x in (2, 6, 10):
        p.rect(x, 7, x + 2, 9, ic.R)


def _diag(p):                                               # a diagonal line of symbols
    p.line(1, 1, 14, 14, ic.Y); p.line(2, 1, 14, 13, ic.YD)
    for i in (2, 7, 12):
        p.rect(i - 1, i - 1, i + 1, i + 1, ic.R)


def _columns(p):                                            # three columns with a match across
    for x in (2, 6, 10):
        p.rect(x, 1, x + 3, 14, ic.S); p.rect(x, 1, x, 14, ic.W)
    for y in (3, 7, 11):
        p.rect(6, y, 9, y + 1, ic.G)


def _n_power(p):                                            # an orb with a spark
    p.disc(7, 8, 6, ic.OD); p.disc(7, 8, 5, ic.O); p.disc(7, 8, 3, ic.Y); p.px(5, 5, ic.W); p.px(6, 5, ic.W); p.px(5, 6, ic.W)
    p.px(7, 0, ic.Y); p.px(7, 15, ic.Y); p.px(0, 8, ic.Y); p.px(14, 8, ic.Y)


def _n_craft(p):                                            # an anvil with a hammer
    p.rect(2, 8, 13, 10, ic.SD); p.rect(4, 6, 12, 8, ic.S); p.rect(5, 10, 10, 13, ic.SD); p.rect(3, 13, 12, 14, ic.K)
    p.px(13, 7, ic.S); p.px(14, 8, ic.S); p.rect(4, 6, 5, 6, ic.W)
    p.rect(8, 1, 9, 5, ic.BR); p.rect(5, 1, 10, 2, ic.S)


def _n_gacha(p):                                            # a big sparkle over a little well
    p.rect(3, 11, 12, 14, ic.SD); p.rect(4, 11, 11, 11, ic.S); p.rect(5, 12, 10, 13, ic.B)
    p.rect(7, 1, 8, 10, ic.Y); p.rect(3, 5, 12, 6, ic.Y); p.rect(5, 3, 10, 8, ic.YD); p.rect(6, 4, 9, 7, ic.W)
    p.px(2, 2, ic.W); p.px(13, 9, ic.W)


def _n_arcade(p):                                           # a little arcade cabinet with a coin slot
    p.rect(3, 1, 12, 14, ic.P); p.rect(4, 2, 11, 3, ic.PD); p.rect(4, 4, 11, 8, ic.K); p.rect(5, 5, 6, 6, ic.Y); p.rect(8, 6, 9, 7, ic.G)
    p.rect(4, 9, 11, 10, ic.PD); p.px(5, 9, ic.R); p.px(9, 9, ic.Y); p.rect(7, 11, 8, 12, ic.K); p.rect(3, 14, 12, 14, ic.PD)


def _n_house(p):                                            # a brick house with a gold roof
    p.rect(2, 8, 13, 14, ic.R); p.rect(2, 8, 13, 8, ic.RD); p.rect(2, 11, 13, 11, ic.RD)
    p.rect(1, 7, 14, 7, ic.YD); p.rect(2, 6, 13, 6, ic.Y); p.rect(4, 5, 11, 5, ic.Y); p.rect(6, 4, 9, 4, ic.YL); p.rect(7, 3, 8, 3, ic.YL)
    p.rect(6, 11, 8, 14, ic.BRD); p.rect(10, 9, 12, 10, ic.YL)


# ---- the icons of the six Mastery arms (36.3)
def _n_harvest(p):                                          # a bundle of wheat with a bow
    p.rect(7, 6, 8, 14, ic.GD)
    for dx, dy in ((-3, 3), (-1, 1), (2, 1), (4, 3)):
        p.disc(7 + dx, 4 + dy, 1, ic.Y); p.px(7 + dx, 3 + dy, ic.YL)
    p.disc(7, 3, 1, ic.Y); p.px(7, 2, ic.YL)
    p.rect(5, 10, 10, 11, ic.R); p.px(5, 12, ic.R); p.px(10, 12, ic.R)


def _n_deep(p):                                             # an anchor over waves
    p.rect(7, 2, 8, 11, ic.S); p.rect(5, 4, 10, 5, ic.S); p.disc(7, 2, 1, ic.W)
    p.line(2, 9, 5, 12, ic.S); p.line(13, 9, 10, 12, ic.S); p.rect(5, 12, 10, 12, ic.S)
    for x in (1, 5, 9, 13):
        p.px(x, 14, ic.B); p.px(x + 1, 13, ic.C); p.px(x + 2, 14, ic.B)


def _n_artisan(p):                                          # a cut gem in a setting
    p.poly([(3, 6), (6, 3), (10, 3), (13, 6), (8, 13)], ic.C); p.poly([(5, 6), (7, 4), (9, 4), (11, 6), (8, 11)], ic.W)
    p.line(3, 6, 13, 6, ic.B); p.line(6, 3, 8, 13, ic.B); p.line(10, 3, 8, 13, ic.B)
    p.px(5, 4, ic.W); p.px(12, 2, ic.Y); p.px(13, 3, ic.Y); p.px(12, 4, ic.Y)


def _n_wish(p):                                             # a shooting star
    p.poly([(11, 2), (12, 5), (15, 6), (12, 8), (13, 11), (10, 9), (7, 11), (8, 8), (5, 6), (8, 5)], ic.Y)
    p.poly([(11, 4), (11, 6), (13, 6), (11, 7), (11, 9), (10, 7), (9, 7)], ic.YL)
    p.line(1, 13, 7, 9, ic.O); p.line(2, 11, 6, 8, ic.YD); p.px(1, 10, ic.W); p.px(3, 14, ic.W)


def _n_empire(p):                                           # a crown on a coin
    p.disc(8, 9, 6, ic.YD); p.disc(8, 9, 5, ic.Y)
    p.poly([(3, 12), (3, 5), (6, 8), (8, 4), (10, 8), (13, 5), (13, 12)], ic.R); p.rect(3, 12, 13, 13, ic.O)
    p.px(3, 4, ic.W); p.px(8, 3, ic.W); p.px(13, 4, ic.W); p.px(8, 10, ic.W)


def _n_orbs(p):                                             # an orb with two rings
    p.disc(8, 8, 4, ic.OD); p.disc(8, 8, 3, ic.O); p.disc(8, 8, 1, ic.Y); p.px(6, 6, ic.W)
    p.line(1, 11, 15, 5, ic.Y); p.line(1, 12, 15, 6, ic.YD); p.px(14, 3, ic.Y); p.px(2, 13, ic.Y)


BLESS_KIND = {"sprout": "seed", "fish": "hook", "bag": "jar", "anvil": "magnet", "compass": "compass", "hourglass": "hourglass", "wheat": "feather", "dice": "die",
              "wave": "net", "orb": "eye", "pearl": "locket", "book": "book", "moon": "lens", "halo": "ring", "star": "chip", "crown": "crown", "clover": "clover",
              "coin": "coin"}


def register():
    ic.DRAW.update({"rows": _rows, "diag": _diag, "columns": _columns, "n_power": _n_power, "n_craft": _n_craft, "n_gacha": _n_gacha, "n_arcade": _n_arcade, "n_house": _n_house})
    for b in sg.BLESSINGS:
        ic.DRAW["bless_" + b[0]] = KINDS[BLESS_KIND[b[3]]](b[4])
    for t in sc.TRINKETS:
        ic.DRAW["trinket_" + t[0]] = KINDS[t[3]](t[4])
    ic.DRAW.update({"n_harvest": _n_harvest, "n_deep": _n_deep, "n_artisan": _n_artisan, "n_wish": _n_wish, "n_empire": _n_empire, "n_orbs": _n_orbs})
    for b in ("n_power", "n_craft", "n_gacha", "n_harvest", "n_deep", "n_artisan", "n_wish", "n_empire", "n_orbs"):    # (the order of the arms of the web)
        if b not in ic.BRANCH_ICONS:
            ic.BRANCH_ICONS = ic.BRANCH_ICONS + (b,)
    ic.KEYS = tuple(ic.DRAW)


register()
