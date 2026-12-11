"""How playing cards look in the Mini arcade: smooth suit symbols, number cards with the usual pip layouts, face cards with a frame and a big letter.
A mixin for the arcade game windows (it uses the drawing helpers of ArcadeGame: rect, oval, poly, text) - the card size is CW x CH
and everything scales with CW, so the same code draws the big cards of Solitaire and the small ones of Spider."""
import math

from toolbox_app import arcade_engine as ae
from toolbox_app import cards_engine as ce


def _fit(pts):
    """Scale and centre a shape so that it fills the box -1..1 (the longer side touches the edge)."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    k = max(max(xs) - min(xs), max(ys) - min(ys)) / 2
    return [((x - cx) / k, (y - cy) / k) for x, y in pts]


def _circle(cx, cy, r, n=18):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _heart(n=44):
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        pts.append((16 * math.sin(t) ** 3, -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))))
    return _fit(pts)


def _glyphs():
    heart = _heart()
    spade_body = [(x * 0.96, (-y + 1) / 2 * 1.3 - 1.0) for x, y in heart]          # the heart upside down, as the top of the spade
    return {
        0: [spade_body, [(-0.1, 0.1), (0.1, 0.1), (0.4, 1.0), (-0.4, 1.0)]],                                    # spade
        1: [[(x * 0.98, y * 0.98) for x, y in heart]],                                                          # heart
        2: [_circle(0, -0.5, 0.4), _circle(-0.52, 0.18, 0.4), _circle(0.52, 0.18, 0.4), _circle(0, -0.05, 0.3),
            [(-0.1, 0.1), (0.1, 0.1), (0.38, 1.0), (-0.38, 1.0)]],                                             # club
        3: [[(0, -1.0), (0.7, 0), (0, 1.0), (-0.7, 0)]],                                                       # diamond
    }


def cards_cfg(cfg):
    """The Card games' own settings inside the arcade settings (made when missing)."""
    c = cfg.get("cards")
    if not isinstance(c, dict):
        c = cfg["cards"] = {}
    return c


def get_level(cfg, game):
    """The level chosen for a game ("easy" / "normal" / "hard"; TriPeaks: "easy" / "hard")."""
    lv = (cards_cfg(cfg).get("level") or {}).get(game)
    have = ce.levels(game)
    if lv not in have:
        if game == "klondike" and cfg.get("solitaire_draw") == 3 and "hard" in have:
            return "hard"
        return "normal" if "normal" in have else have[0]
    return lv


def set_level(cfg, game, level):
    cards_cfg(cfg).setdefault("level", {})
    if not isinstance(cards_cfg(cfg)["level"], dict):
        cards_cfg(cfg)["level"] = {}
    cards_cfg(cfg)["level"][game] = level


def next_level(game, level):
    order = ce.levels(game)
    return order[(order.index(level) + 1) % len(order)] if level in order else order[0]


GLYPHS = _glyphs()
PIPS = {
    2: [(0, -1), (0, 1)],
    3: [(0, -1), (0, 0), (0, 1)],
    4: [(-1, -1), (1, -1), (-1, 1), (1, 1)],
    5: [(-1, -1), (1, -1), (0, 0), (-1, 1), (1, 1)],
    6: [(-1, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (1, 1)],
    7: [(-1, -1), (1, -1), (0, -0.5), (-1, 0), (1, 0), (-1, 1), (1, 1)],
    8: [(-1, -1), (1, -1), (0, -0.5), (-1, 0), (1, 0), (0, 0.5), (-1, 1), (1, 1)],
    9: [(-1, -1), (1, -1), (-1, -1 / 3), (1, -1 / 3), (0, 0), (-1, 1 / 3), (1, 1 / 3), (-1, 1), (1, 1)],
    10: [(-1, -1), (1, -1), (0, -2 / 3), (-1, -1 / 3), (1, -1 / 3), (-1, 1 / 3), (1, 1 / 3), (0, 2 / 3), (-1, 1), (1, 1)],
}


class CardArt:
    CW, CH = 80, 108
    RED, BLACK, FACE, BACK, BACK2 = "#c62828", "#1b1b1b", "#f6f4ea", "#1f3f9a", "#3a63d6"

    def suit(self, cx, cy, r, s, color):
        """One suit symbol (0 spade, 1 heart, 2 club, 3 diamond) of size r around (cx, cy)."""
        for shape in GLYPHS[s]:
            self.poly([(cx + x * r, cy + y * r) for x, y in shape], color)

    def card(self, x, y, n, h=None):
        """A face-up card (h: only the top h units of it show, the rest is under the next card)."""
        CW, CH = self.CW, self.CH
        u = CW / 80.0
        col = self.RED if ae.card_red(n) else self.BLACK
        s, r = ae.card_suit(n), ae.card_rank(n)
        self.rect(x, y, CW, CH, self.FACE, "#2a2a2a")
        self.text(x + 5 * u, y + 10 * u, ae.RANKS[r], 13 * u, col, anchor="w")
        self.suit(x + CW - 11 * u, y + 11 * u, 6.2 * u, s, col)
        if h is not None and h <= 40 * u:
            return
        cx, cy = x + CW / 2, y + CH / 2 + 5 * u
        if r == 0:
            self.suit(cx, cy, 21 * u, s, col)
        elif r <= 9:
            for px, py in PIPS[r + 1]:
                self.suit(cx + px * 17 * u, cy + py * 31 * u, 8 * u, s, col)
        else:
            self.rect(x + 11 * u, y + 24 * u, CW - 22 * u, CH - 40 * u, "#fbf9f1", col)
            self.text(cx, cy, ae.RANKS[r], 30 * u, col)
            self.suit(x + 20 * u, y + 36 * u, 5.5 * u, s, col)
            self.suit(x + CW - 20 * u, y + CH - 30 * u, 5.5 * u, s, col)

    def back(self, x, y):
        CW, CH = self.CW, self.CH
        u = CW / 80.0
        self.rect(x, y, CW, CH, self.FACE, "#2a2a2a")
        self.rect(x + 4 * u, y + 4 * u, CW - 8 * u, CH - 8 * u, self.BACK)
        self.rect(x + 9 * u, y + 9 * u, CW - 18 * u, CH - 18 * u, self.BACK2)
        self.rect(x + 13 * u, y + 13 * u, CW - 26 * u, CH - 26 * u, self.BACK)

    def slot(self, x, y, label=""):
        self.rect(x, y, self.CW, self.CH, "#0b3d24", "#1d7a47")
        if label:
            self.text(x + self.CW / 2, y + self.CH / 2, label, 22 * self.CW / 80.0, "#1d7a47")
