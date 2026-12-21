"""The 8-bit icons of the slot machine's upgrades and prestige web. Every icon is drawn on a 16 x 16 grid (one dot = one pixel, like on an old
console), with a dark outline, and then made 3 or 4 times bigger without smoothing. No Tk in here (Pillow only): icon(key) gives an RGBA
image, and gray() / locked() give the dim versions for upgrades that cannot be bought yet."""
from PIL import Image, ImageDraw

N = 16
Y, YD, YL = (255, 210, 63), (201, 143, 18), (255, 240, 160)
W, K = (250, 250, 250), (20, 20, 28)
R, RD = (230, 57, 70), (150, 30, 45)
G, GD = (80, 200, 110), (36, 120, 60)
B, BD = (74, 163, 255), (36, 90, 170)
C = (94, 232, 255)
P, PD = (199, 139, 255), (110, 70, 170)
O, OD = (255, 154, 60), (190, 95, 20)
S, SD = (200, 208, 218), (110, 122, 136)
BR, BRD = (160, 104, 52), (100, 60, 28)
PK = (255, 122, 217)


def _c4(c):
    return tuple(c) if len(c) == 4 else tuple(c) + (255,)


class _Pen:
    def __init__(self):
        self.im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def px(self, x, y, c):
        if 0 <= x < N and 0 <= y < N:
            self.im.putpixel((x, y), _c4(c))

    def rect(self, x0, y0, x1, y1, c):
        self.d.rectangle([x0, y0, x1, y1], fill=_c4(c))

    def disc(self, cx, cy, r, c):
        for y in range(N):
            for x in range(N):
                if (x - cx) ** 2 + (y - cy) ** 2 <= r * r + 0.3:
                    self.px(x, y, c)

    def line(self, x0, y0, x1, y1, c):
        self.d.line([x0, y0, x1, y1], fill=_c4(c))

    def poly(self, pts, c):
        self.d.polygon(pts, fill=_c4(c))


def _coin(p, cx, cy, r=3):
    p.disc(cx, cy, r, YD)
    p.disc(cx, cy, r - 1, Y)
    p.px(cx - 1, cy - 1, YL)


# ---------------------------------------------------------------- the icons
def _press(p):                                              # a coin press
    p.rect(3, 2, 12, 4, SD); p.rect(3, 2, 12, 3, S); p.rect(7, 5, 8, 8, SD)
    p.rect(2, 12, 13, 14, SD); p.rect(2, 12, 13, 12, S); _coin(p, 8, 10, 2)


def _clover(p):                                             # a four-leaf clover
    for cx, cy in ((5, 5), (10, 5), (5, 10), (10, 10)):
        p.disc(cx, cy, 2.2, G)
    p.rect(6, 6, 9, 9, GD); p.px(5, 4, (150, 240, 170)); p.px(10, 4, (150, 240, 170))
    p.line(8, 11, 10, 14, GD); p.line(9, 11, 11, 14, GD)


def _gem(p):                                                # a diamond
    p.poly([(3, 6), (5, 2), (10, 2), (12, 6), (7, 13)], C)
    p.poly([(3, 6), (12, 6), (7, 13)], B)
    p.line(5, 2, 7, 6, W); p.line(10, 2, 8, 6, (200, 245, 255)); p.px(5, 3, W)


def _casino(p):                                             # a building with a star sign
    p.rect(2, 5, 13, 14, RD); p.rect(2, 5, 13, 6, R); p.rect(5, 10, 6, 14, K); p.rect(9, 10, 10, 14, K)
    p.rect(3, 2, 12, 4, Y); p.rect(3, 2, 12, 2, YL); p.px(5, 3, R); p.px(8, 3, R); p.px(10, 3, R)


def _fleet(p):                                              # a row of slot machines
    for x0, col in ((1, R), (6, B), (11, G)):
        p.rect(x0, 4, x0 + 3, 13, col); p.rect(x0 + 1, 6, x0 + 2, 8, W); p.px(x0 + 1, 11, YD); p.px(x0 + 2, 11, YD)
    p.rect(0, 14, 15, 14, SD)


def _cog(p):                                                # a gear
    p.disc(7, 7, 4.5, SD)
    for x, y in ((7, 1), (7, 12), (1, 7), (12, 7), (3, 3), (11, 3), (3, 11), (11, 11)):
        p.rect(x, y, x + 1, y + 1, SD)
    p.disc(7, 7, 3.5, S); p.disc(7, 7, 1.3, K)


def _vault(p):                                              # a safe
    p.rect(2, 2, 13, 13, SD); p.rect(3, 3, 12, 12, S); p.disc(8, 7, 3, SD); p.disc(8, 7, 2, Y)
    p.px(8, 5, K); p.px(8, 9, K); p.px(6, 7, K); p.px(10, 7, K); p.rect(4, 14, 5, 14, K); p.rect(10, 14, 11, 14, K)


def _mint(p):                                               # a stack of coins
    for i, y in enumerate((11, 8, 5)):
        p.rect(3, y, 12, y + 2, YD); p.rect(3, y, 12, y, Y); p.px(4, y, YL)
    _coin(p, 11, 3, 2)


def _bank(p):                                               # a bank with pillars
    p.poly([(1, 6), (7, 1), (14, 6)], S); p.rect(1, 6, 14, 6, SD)
    for x in (3, 6, 9, 12):
        p.rect(x, 7, x + 1, 12, W if x % 2 else S)
    p.rect(1, 13, 14, 14, SD); p.px(7, 4, Y)


def _galaxy(p):                                             # a spiral of stars
    p.disc(7, 7, 2, Y)
    for x, y, c in ((7, 2, W), (11, 4, P), (12, 8, W), (10, 12, P), (5, 12, W), (2, 9, P), (3, 4, W), (9, 3, P), (13, 6, W), (6, 13, P)):
        p.px(x, y, c)
    p.px(5, 6, YL); p.px(9, 8, YL)


def _clock(p):                                              # a clock (the time machine)
    p.disc(7, 7, 6, SD); p.disc(7, 7, 5, W); p.line(7, 7, 7, 3, K); p.line(7, 7, 10, 8, R)
    p.px(7, 7, K); p.rect(3, 0, 4, 1, SD); p.rect(10, 0, 11, 1, SD)


def _hand(p):                                               # a hand with a coin (the refill)
    p.rect(2, 9, 12, 13, (255, 205, 160)); p.rect(2, 9, 12, 9, (255, 225, 190)); p.rect(12, 9, 14, 11, (255, 205, 160))
    for x in (3, 5, 7, 9):
        p.px(x, 13, (225, 170, 125))
    _coin(p, 7, 5, 3)


def _star(p):                                               # a star (the payout)
    p.poly([(7, 0), (9, 5), (14, 5), (10, 8), (12, 13), (7, 10), (2, 13), (4, 8), (0, 5), (5, 5)], Y)
    p.poly([(7, 2), (8, 6), (7, 8), (6, 6)], YL)


def _cherry(p):                                             # two cherries
    p.line(5, 11, 8, 2, GD); p.line(10, 11, 8, 2, GD); p.rect(8, 1, 10, 2, G)
    p.disc(5, 11, 3, R); p.disc(11, 11, 3, R); p.px(4, 10, (255, 170, 170)); p.px(10, 10, (255, 170, 170))


def _back(p):                                               # an arrow back (the cashback)
    p.poly([(1, 8), (6, 3), (6, 13)], B); p.rect(6, 6, 13, 10, B); p.rect(6, 6, 13, 7, C); p.rect(13, 6, 14, 10, BD)


def _dice(p):                                               # a die
    p.rect(2, 2, 13, 13, W); p.rect(13, 3, 13, 13, S); p.rect(3, 13, 13, 13, S)
    for x, y in ((4, 4), (10, 4), (7, 7), (4, 10), (10, 10)):
        p.rect(x, y, x + 1, y + 1, R)


def _chip(p):                                               # a poker chip
    p.disc(7, 7, 6, RD); p.disc(7, 7, 5, R)
    for x, y in ((7, 1), (7, 12), (1, 7), (12, 7)):
        p.rect(x, y, x + 1, y + 1, W)
    p.disc(7, 7, 3, W); p.disc(7, 7, 2, R)


def _percent(p):                                            # a percent sign with an arrow up
    p.disc(4, 4, 2, G); p.disc(11, 11, 2, G); p.px(4, 4, K); p.px(11, 11, K)
    p.line(12, 2, 3, 13, GD); p.line(13, 2, 4, 13, G)
    p.poly([(11, 0), (15, 0), (15, 4)], Y)


def _lever(p):                                              # the lever
    p.rect(6, 12, 9, 14, SD); p.rect(7, 4, 8, 12, S); p.disc(7, 3, 3, R); p.px(6, 2, (255, 170, 170))
    p.rect(7, 4, 7, 12, W)


def _megaphone(p):                                          # a megaphone (the marketing)
    p.poly([(2, 6), (9, 6), (14, 2), (14, 13), (9, 10), (2, 10)], O); p.rect(2, 6, 3, 10, OD); p.rect(4, 11, 6, 14, OD)
    p.line(9, 6, 14, 2, Y); p.px(11, 6, YL)


def _building(p):                                           # an office block (the franchise)
    p.rect(3, 1, 12, 14, SD); p.rect(4, 2, 11, 14, S)
    for y in (3, 6, 9):
        for x in (5, 8):
            p.rect(x, y, x + 1, y + 1, Y if (x + y) % 2 else B)
    p.rect(6, 12, 9, 14, BRD)


def _globe(p):                                              # a globe (the global brand)
    p.disc(7, 7, 6, B); p.rect(3, 4, 6, 7, G); p.rect(8, 8, 11, 11, G); p.rect(9, 3, 10, 4, G)
    p.px(4, 3, C); p.px(5, 3, C)


def _omega(p):                                              # a golden machine with an omega
    p.rect(2, 1, 13, 14, YD); p.rect(3, 2, 12, 13, Y); p.rect(3, 2, 12, 2, YL); p.rect(4, 4, 11, 9, K)
    for x in (5, 8, 11):
        p.rect(x - 1, 5, x, 8, C if x == 8 else W)
    p.rect(4, 11, 11, 12, YD); p.rect(1, 14, 14, 14, YD)


# the web
def _n_fortune(p):
    _coin(p, 6, 6, 4); _coin(p, 11, 10, 3)


def _n_winnings(p):                                         # a horseshoe
    p.rect(2, 3, 4, 11, S); p.rect(11, 3, 13, 11, S); p.rect(3, 11, 12, 13, S); p.rect(5, 10, 10, 10, S)
    p.rect(2, 3, 2, 11, W); p.rect(3, 13, 12, 13, SD); p.rect(4, 3, 4, 10, SD); p.rect(11, 3, 11, 10, SD)
    for y in (4, 7, 10):
        p.px(3, y, K); p.px(12, y, K)


def _n_interest(p):                                         # a piggy bank
    p.disc(7, 8, 5, PK); p.rect(11, 7, 14, 9, PK); p.px(13, 8, K); p.rect(4, 2, 5, 4, PK); p.rect(4, 12, 5, 14, PK); p.rect(9, 12, 10, 14, PK)
    p.px(10, 6, K); p.rect(6, 3, 8, 3, K)


def _n_luck(p):
    _clover(p)


def _n_start(p):                                            # a rocket
    p.poly([(7, 0), (10, 4), (10, 11), (4, 11), (4, 4)], S); p.disc(7, 6, 1.6, B)
    p.poly([(4, 8), (1, 12), (4, 11)], R); p.poly([(10, 8), (13, 12), (10, 11)], R); p.poly([(5, 12), (7, 15), (9, 12)], O); p.px(7, 13, Y)


def _n_ascend(p):                                           # wings and an arrow up
    p.poly([(7, 1), (11, 7), (9, 7), (9, 13), (5, 13), (5, 7), (3, 7)], Y); p.px(6, 4, YL)
    p.line(0, 8, 3, 11, W); p.line(15, 8, 12, 11, W); p.line(0, 5, 3, 8, S); p.line(15, 5, 12, 8, S)


def _n_machine(p):                                          # a little slot machine
    p.rect(2, 1, 11, 14, RD); p.rect(3, 2, 10, 13, R); p.rect(4, 4, 9, 8, W)
    for x in (4, 6, 8):
        p.rect(x, 5, x + 1, 7, G if x == 6 else R)
    p.rect(12, 3, 12, 8, S); p.disc(12, 3, 1.5, Y); p.rect(4, 10, 9, 11, YD)


def _n_auto(p):                                             # a robot head
    p.rect(3, 4, 12, 12, S); p.rect(3, 4, 12, 4, W); p.rect(5, 6, 6, 7, C); p.rect(9, 6, 10, 7, C); p.rect(5, 10, 10, 10, SD)
    p.rect(7, 1, 8, 3, SD); p.px(7, 0, R); p.px(8, 0, R); p.rect(1, 7, 2, 9, SD); p.rect(13, 7, 14, 9, SD)


def _core(p):                                               # the centre of the web
    p.poly([(7, 0), (9, 6), (15, 7), (9, 9), (7, 15), (5, 9), (0, 7), (5, 6)], Y)
    p.disc(7, 7, 2.5, W)


DRAW = {"press": _press, "clover": _clover, "gem": _gem, "casino": _casino, "fleet": _fleet, "cog": _cog, "vault": _vault, "mint": _mint,
        "bank": _bank, "galaxy": _galaxy, "clock": _clock, "hand": _hand, "star": _star, "cherry": _cherry, "back": _back, "dice": _dice,
        "chip": _chip, "percent": _percent, "lever": _lever, "megaphone": _megaphone, "building": _building, "globe": _globe,
        "omega": _omega, "n_fortune": _n_fortune, "n_winnings": _n_winnings, "n_interest": _n_interest, "n_luck": _n_luck,
        "n_start": _n_start, "n_ascend": _n_ascend, "n_machine": _n_machine, "n_auto": _n_auto, "core": _core}
BRANCH_ICONS = ("n_fortune", "n_winnings", "n_interest", "n_luck", "n_start", "n_ascend", "n_machine", "n_auto")
KEYS = tuple(DRAW)


# ---------------------------------------------------------------- the second set (the 20 new upgrade types, the giga upgrades, the new nodes)
def _gem2(p):                                               # a cut diamond with sparkles
    p.poly([(2, 7), (5, 3), (10, 3), (13, 7), (7.5, 14)], C)
    p.poly([(2, 7), (13, 7), (7.5, 14)], B); p.line(5, 3, 7, 7, W); p.line(10, 3, 8, 7, W)
    p.px(13, 2, W); p.px(12, 1, W); p.px(14, 1, W); p.px(12, 3, W); p.px(13, 0, W)


def _seven(p):                                              # a red seven
    p.rect(3, 2, 12, 4, R); p.rect(10, 4, 12, 6, R); p.line(11, 6, 6, 13, R); p.line(10, 6, 5, 13, R); p.line(12, 6, 7, 13, RD)
    p.rect(3, 2, 12, 2, (255, 150, 150))


def _bar(p):                                                # a BAR sign
    p.rect(1, 4, 14, 11, K); p.rect(2, 5, 13, 10, W)
    for x in (3, 6, 7, 10, 11):
        p.rect(x, 6, x, 9, K)
    p.rect(3, 6, 4, 6, R); p.rect(3, 9, 4, 9, R)


def _bell(p):                                               # a golden bell
    p.poly([(8, 2), (11, 5), (12, 11), (14, 12), (14, 13), (2, 13), (2, 12), (4, 11), (5, 5)], Y)
    p.rect(2, 12, 13, 13, YD); p.disc(8, 14, 1.3, YD); p.line(6, 4, 5, 10, YL); p.px(8, 1, YD)


def _orange(p):                                             # an orange with a leaf
    p.disc(8, 9, 5, O); p.disc(7, 8, 2, (255, 190, 110)); p.px(8, 3, GD); p.rect(8, 2, 11, 3, G); p.px(11, 3, GD)


def _link(p):                                               # a chain (combo)
    p.rect(1, 5, 7, 10, S); p.rect(3, 7, 5, 8, (0, 0, 0, 0)); p.rect(8, 5, 14, 10, SD); p.rect(10, 7, 12, 8, (0, 0, 0, 0))
    p.rect(6, 7, 9, 8, Y)
    for x in (1, 8):
        p.rect(x, 5, x + 6, 5, W)


def _flame(p):                                              # a flame (win streak)
    p.poly([(8, 1), (12, 7), (13, 11), (8, 15), (3, 11), (4, 6), (6, 8)], O)
    p.poly([(8, 6), (11, 10), (8, 14), (5, 10)], Y); p.poly([(8, 9), (9, 12), (8, 14), (7, 12)], W)


def _loop(p):                                               # a curved arrow (comeback)
    p.disc(8, 8, 5, B); p.disc(8, 8, 3, (0, 0, 0, 0)); p.rect(8, 2, 13, 8, (0, 0, 0, 0)); p.poly([(8, 1), (13, 5), (8, 8)], C)
    p.px(11, 10, B); p.px(12, 8, B)


def _ticket(p):                                             # a free-spin ticket
    p.rect(1, 4, 14, 11, R); p.rect(1, 4, 14, 5, (255, 120, 120)); p.rect(5, 4, 5, 11, (0, 0, 0, 0)); p.rect(1, 7, 2, 8, (0, 0, 0, 0)); p.rect(13, 7, 14, 8, (0, 0, 0, 0))
    p.rect(7, 6, 12, 9, W); p.px(8, 7, R); p.px(10, 8, R); p.px(11, 7, R)


def _crown(p):                                              # a crown (jackpot)
    p.poly([(2, 4), (5, 8), (8, 3), (11, 8), (14, 4), (13, 12), (3, 12)], Y)
    p.rect(3, 12, 13, 13, YD); p.px(2, 3, YL); p.px(8, 2, YL); p.px(14, 3, YL); p.px(5, 10, R); p.px(8, 10, B); p.px(11, 10, G)


def _tag(p):                                                # a price tag (haggler)
    p.poly([(2, 8), (8, 2), (14, 2), (14, 8), (8, 14)], G); p.poly([(3, 8), (8, 3), (13, 3), (13, 8), (8, 13)], (120, 230, 150))
    p.disc(11, 5, 1.2, K); p.line(7, 9, 9, 7, K); p.px(8, 8, W)


def _magnet(p):                                             # a horseshoe magnet (token magnet / power-up magnet)
    p.rect(2, 2, 5, 9, R); p.rect(10, 2, 13, 9, R); p.rect(2, 9, 13, 12, S); p.rect(5, 9, 10, 10, (0, 0, 0, 0))
    p.rect(2, 2, 5, 3, W); p.rect(10, 2, 13, 3, W); p.rect(2, 9, 5, 9, RD); p.rect(10, 9, 13, 9, RD); p.rect(5, 9, 10, 11, SD)


def _hourglass(p):                                          # an hourglass
    p.rect(3, 1, 12, 2, BR); p.rect(3, 13, 12, 14, BR); p.poly([(4, 3), (11, 3), (8, 7), (11, 12), (4, 12), (7, 7)], (200, 235, 255))
    p.poly([(5, 11), (10, 11), (8, 8)], Y); p.rect(7, 4, 8, 5, Y)


def _bolt(p):                                               # a lightning bolt
    p.poly([(9, 1), (3, 9), (7, 9), (6, 15), (13, 6), (9, 6)], Y); p.poly([(9, 2), (6, 8), (9, 8)], YL)


def _book(p):                                               # a collection book
    p.rect(2, 2, 13, 13, P); p.rect(3, 2, 13, 3, (225, 190, 255)); p.rect(4, 4, 12, 12, W); p.rect(2, 2, 3, 13, PD)
    for y in (6, 8, 10):
        p.rect(5, y, 11, y, SD)
    p.px(10, 5, R)


def _factory(p):                                            # a factory with a chimney
    p.rect(2, 7, 13, 14, SD); p.rect(2, 7, 13, 8, S); p.rect(10, 2, 12, 8, RD); p.rect(10, 2, 12, 2, R)
    for x in (4, 7):
        p.rect(x, 10, x + 1, 12, Y)
    p.disc(12, 1, 1, W)


def _umbrella(p):                                           # an umbrella (insurance)
    p.poly([(1, 8), (3, 4), (8, 2), (13, 4), (15, 8)], R); p.poly([(5, 8), (8, 2), (11, 8)], W)
    p.line(8, 8, 8, 13, S); p.px(7, 14, S); p.px(6, 14, S); p.rect(1, 8, 14, 8, RD)


def _moon(p):                                               # a moon and a star (night owl)
    p.disc(7, 8, 6, YL); p.disc(10, 6, 5, (0, 0, 0, 0)); p.px(12, 4, W); p.px(12, 3, W); p.px(11, 4, W); p.px(13, 4, W); p.px(12, 5, W)
    p.disc(7, 9, 5, Y); p.disc(10, 6, 5, (0, 0, 0, 0))


def _spiral(p):                                             # a spiral (overclock)
    p.disc(8, 8, 6, P); p.disc(8, 8, 4, (0, 0, 0, 0)); p.disc(8, 8, 2.2, C); p.rect(8, 2, 14, 7, (0, 0, 0, 0)); p.px(8, 2, W); p.px(9, 3, W)
    p.rect(13, 8, 14, 9, C); p.px(8, 8, W)


def _orb(p):                                                # a glowing orb (power-ups)
    p.disc(8, 8, 6, (255, 220, 120)); p.disc(8, 8, 4, (255, 245, 190)); p.disc(7, 7, 1.5, W)


def _bag(p):                                                # a money bag
    p.poly([(5, 3), (11, 3), (9, 6), (13, 10), (13, 14), (3, 14), (3, 10), (7, 6)], G); p.rect(5, 2, 10, 3, GD)
    p.rect(7, 8, 8, 12, Y); p.px(9, 9, YD); p.px(6, 11, YD)


def _snowflake(p):                                          # a snowflake (the Christmas skin)
    for a, b in ((8, 1), (8, 14)):
        p.px(8, a, W); p.px(8, b, W)
    p.line(8, 1, 8, 14, W); p.line(1, 8, 14, 8, W); p.line(3, 3, 12, 12, C); p.line(12, 3, 3, 12, C)
    p.disc(8, 8, 1.3, W)


def _giga(n, col, dark):
    def draw(p):
        p.disc(8, 8, 7, dark); p.disc(8, 8, 6, col)
        for a in range(0, 16, 3):
            p.px(a, 0 if a % 2 else 1, col)
        p.disc(8, 8, 5, dark); p.disc(8, 8, 4.4, col)
        digits = {1: ("010", "110", "010", "010", "111"), 2: ("111", "001", "111", "100", "111"), 3: ("111", "001", "111", "001", "111"),
                  4: ("101", "101", "111", "001", "001"), 5: ("111", "100", "111", "001", "111"), 6: ("111", "100", "111", "101", "111"),
                  7: ("111", "001", "010", "010", "010"), 8: ("111", "101", "111", "101", "111"), 9: ("111", "101", "111", "001", "111")}
        if n < 10:
            for y, row in enumerate(digits[n]):
                for x, ch in enumerate(row):
                    if ch == "1":
                        p.px(6 + x, 5 + y, K)
        else:
            for y, row in enumerate(digits[1]):
                for x, ch in enumerate(row):
                    if ch == "1":
                        p.px(4 + x, 5 + y, K)
            for y, row in enumerate(("111", "101", "101", "101", "111")):
                for x, ch in enumerate(row):
                    if ch == "1":
                        p.px(9 + x, 5 + y, K)
    return draw


def _n_surge(p):                                            # a bolt in a circle
    p.disc(8, 8, 6, (40, 70, 130)); _bolt_small(p)


def _bolt_small(p):
    p.poly([(9, 3), (5, 9), (8, 9), (7, 13), (11, 7), (8, 7)], Y)


def _n_trade(p):
    p.disc(8, 8, 6, (30, 110, 60)); p.rect(5, 5, 10, 6, Y); p.rect(6, 9, 11, 10, Y); p.px(10, 4, Y); p.px(5, 11, Y)


def _n_spark(p):                                            # a sparkle
    p.disc(8, 8, 6, (110, 40, 130)); p.line(8, 3, 8, 13, W); p.line(3, 8, 13, 8, W); p.line(5, 5, 11, 11, YL); p.line(11, 5, 5, 11, YL)


def _n_transcend(p):                                        # the final node: an eye in a star
    p.disc(8, 8, 7, (60, 20, 90)); p.disc(8, 8, 6, (150, 70, 220)); p.poly([(1, 8), (8, 4), (15, 8), (8, 12)], W)
    p.disc(8, 8, 2.5, C); p.disc(8, 8, 1.2, K); p.px(1, 1, YL); p.px(14, 14, YL); p.px(14, 1, YL); p.px(1, 14, YL)


def _horseshoe(p):                                          # a lucky horseshoe
    _n_winnings(p)


def _heart(p):                                              # a heart
    p.disc(5, 5, 3, R); p.disc(10, 5, 3, R); p.poly([(1, 6), (14, 6), (8, 14)], R)
    p.px(4, 4, (255, 170, 170)); p.px(5, 3, (255, 170, 170)); p.rect(7, 11, 8, 12, RD)


def _ruby(p):                                               # a red gem
    p.poly([(4, 3), (11, 3), (14, 7), (8, 14), (1, 7)], R); p.poly([(4, 3), (11, 3), (10, 7), (5, 7)], (255, 140, 150))
    p.poly([(1, 7), (5, 7), (8, 14)], RD); p.px(5, 4, W)


def _comet(p):                                              # a comet with a tail
    p.poly([(1, 14), (9, 5), (11, 7)], (120, 160, 255)); p.poly([(3, 15), (10, 7), (11, 9)], (190, 215, 255))
    p.disc(11, 5, 3, W); p.disc(11, 5, 2, YL); p.px(14, 2, YL)


def _n_grid(p):                                             # a little grid
    p.disc(8, 8, 7, (150, 70, 40)); p.rect(3, 3, 12, 12, K)
    for x in (3, 6, 9):
        for y in (3, 6, 9):
            p.rect(x + 1 if x == 3 else x, y, x + 2, y + 2, (255, 190, 140))
    p.rect(4, 4, 5, 5, W)


GIGA_COLORS = (((255, 210, 63), (150, 100, 10)), ((123, 216, 143), (30, 110, 60)), ((199, 139, 255), (100, 60, 160)), ((255, 154, 60), (160, 80, 10)),
               ((94, 232, 255), (20, 100, 140)), ((255, 122, 217), (140, 40, 110)), ((120, 150, 255), (40, 60, 150)), ((255, 107, 107), (150, 40, 40)),
               ((74, 163, 255), (30, 80, 150)), ((255, 255, 255), (130, 130, 150)))
DRAW.update({"gem2": _gem2, "seven": _seven, "bar": _bar, "bell": _bell, "orange": _orange, "link": _link, "flame": _flame, "loop": _loop,
             "ticket": _ticket, "crown": _crown, "tag": _tag, "magnet": _magnet, "hourglass": _hourglass, "bolt": _bolt, "book": _book,
             "factory": _factory, "umbrella": _umbrella, "moon": _moon, "spiral": _spiral, "orb": _orb, "bag": _bag, "snowflake": _snowflake,
             "n_surge": _n_surge, "n_trade": _n_trade, "n_spark": _n_spark, "n_transcend": _n_transcend,
             "horseshoe": _horseshoe, "heart": _heart, "ruby": _ruby, "comet": _comet, "n_grid": _n_grid})
for _i, (_c, _d) in enumerate(GIGA_COLORS):
    DRAW["giga%d" % (_i + 1)] = _giga(_i + 1, _c, _d)
BRANCH_ICONS = BRANCH_ICONS + ("n_surge", "n_trade", "n_spark", "n_grid")
KEYS = tuple(DRAW)


def _outline(im):
    """A dark one-pixel outline around the drawn dots (the 8-bit look)."""
    a = im.split()[3]
    out = Image.new("RGBA", (N + 2, N + 2), (0, 0, 0, 0))
    base = Image.new("RGBA", (N + 2, N + 2), (0, 0, 0, 0))
    base.paste(im, (1, 1))
    ap = a.load()
    op = out.load()
    for y in range(N):
        for x in range(N):
            if ap[x, y] > 0:
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        op[x + 1 + dx, y + 1 + dy] = K + (255,)
    out.alpha_composite(base)
    return out


_CACHE = {}


def icon(key, scale=3):
    """The icon as an RGBA picture of (16 + 2) * scale pixels square (with the outline), the dots made big and sharp."""
    k = (key, scale)
    if k not in _CACHE:
        p = _Pen()
        DRAW[key](p)
        _CACHE[k] = _outline(p.im).resize(((N + 2) * scale, (N + 2) * scale), Image.NEAREST)
    return _CACHE[k].copy()


def gray(im, dim=0.28):
    """The dim version for something that cannot be bought yet: gray and almost black."""
    out = im.copy()
    px = out.load()
    for y in range(out.height):
        for x in range(out.width):
            r, g, b, a = px[x, y]
            if a:
                v = int((0.3 * r + 0.59 * g + 0.11 * b) * dim)
                px[x, y] = (v, v, v + 2, a)
    return out


def locked(im):
    """A black silhouette (the upgrade is not shown yet)."""
    out = im.copy()
    px = out.load()
    for y in range(out.height):
        for x in range(out.width):
            r, g, b, a = px[x, y]
            if a:
                px[x, y] = (14, 14, 20, a)
    return out


from toolbox_app import slots_garden_icons  # noqa: E402,F401  (adds the icons of the garden)
from toolbox_app import slots_fish_icons  # noqa: E402,F401  (adds the icons of fishing)
from toolbox_app import slots_craft_icons  # noqa: E402,F401  (adds the icons of crafting and the new branches)
