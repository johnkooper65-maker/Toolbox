"""How playing cards look in the Mini arcade: smooth suit symbols, number cards with the usual pip layouts, face cards with a crown (king, queen) or a cap (jack) over a big suit symbol. The corner shows only the rank.
A mixin for the arcade game windows (it uses the drawing helpers of ArcadeGame: rect, oval, poly, text) - the card size is CW x CH
and everything scales with CW, so the same code draws the big cards of Solitaire and the small ones of Spider."""
import math

from toolbox_app import arcade_engine as ae
from toolbox_app import cards_engine as ce


def _shade(color, f):
    """A colour made darker (f < 1) or lighter (f > 1)."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * f))) for v in (r, g, b))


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


_BACK_PHOTOS = {}                                              # (width, height in pixels) -> the picture of the player's own card back


def custom_back_photo(w, h):
    """The player's own card back as a Tk picture of w x h pixels (kept, so a table of cards makes it once). None when there is none."""
    from toolbox_app import card_back_engine as cbe
    if w < 4 or h < 4 or not cbe.exists():
        return None
    ver = cbe.version()
    if _BACK_PHOTOS.get("version") != ver:
        _BACK_PHOTOS.clear()
        _BACK_PHOTOS["version"] = ver
    key = (int(w), int(h))
    if key not in _BACK_PHOTOS:
        from PIL import Image, ImageTk
        im = Image.open(str(cbe.path())).convert("RGB").resize(key, Image.LANCZOS)
        _BACK_PHOTOS[key] = ImageTk.PhotoImage(im)
    return _BACK_PHOTOS[key]


class CardArt:
    CW, CH = 80, 108
    RED, BLACK, FACE, BACK, BACK2 = "#c62828", "#1b1b1b", "#f6f4ea", "#1f3f9a", "#3a63d6"
    SLOT_LINE, SLOT_FILL = "#1d7a47", "#0b3d24"

    BACK_KEY = "classic"
    SUIT_COL = {}                                          # the four-colour deck: {suit: colour}
    win_fx = "off"                                         # the win shower: "gold", "rainbow" or "off"

    def apply_card_look(self):
        """The card back, card face and suit colours the player picked (the Daily challenge rewards) - the free ones until a reward unlocks more."""
        try:
            from toolbox_app import daily_store
            self.BACK, self.BACK2 = daily_store.card_back()
            self.BACK_KEY = daily_store.back_key()
            self.FACE = daily_store.card_face()
            self.SUIT_COL = daily_store.suit_colors()
            self.win_fx = daily_store.win_fx()
        except Exception:                                    # noqa: BLE001 - the classic look is always there
            return

    def suit_col(self, s):
        return self.SUIT_COL.get(s) or (self.RED if s in (1, 3) else self.BLACK)

    def apply_style(self):
        """The look of the cards and the table colour the player picked."""
        self.apply_card_look()
        try:
            from toolbox_app import daily_store
            felt, line = daily_store.felt()
        except Exception:                                    # noqa: BLE001
            return
        self.BG, self.SLOT_LINE, self.SLOT_FILL = felt, line, _shade(felt, 0.78)
        try:
            self.canvas.configure(bg=felt)
        except Exception:                                    # noqa: BLE001
            pass

    def suit(self, cx, cy, r, s, color):
        """One suit symbol (0 spade, 1 heart, 2 club, 3 diamond) of size r around (cx, cy)."""
        for shape in GLYPHS[s]:
            self.poly([(cx + x * r, cy + y * r) for x, y in shape], color, color)      # outlined in the same colour: Tk leaves the right and bottom pixels of a plain polygon out, which made the symbols look lopsided

    def gold_sparkles(self, x, y):
        """A few sparkles around a card of the winning shower (golden or rainbow, once the reward is won)."""
        if self.win_fx == "off":
            return
        import random
        from toolbox_app import daily_engine as de
        cols = de.win_colours(self.win_fx)
        glyph = de.win_glyph(self.win_fx)
        for _ in range(3):
            self.text(x + random.uniform(-6, self.CW + 6), y + random.uniform(-6, self.CH + 6), glyph, random.choice((8, 10, 12)), random.choice(cols))

    def emblem(self, cx, cy, hw, hh, rank):
        """The crown of a king, the tiara of a queen or the cap of a jack, centred on (cx, cy), half as wide as hw and as high as hh."""
        gold, dark = "#e0ad1f", "#7a5200"
        if rank == 12:                                              # king: three points, a cross on the middle one
            pts = [(-1, 1), (-1, -0.45), (-0.5, 0.1), (0, -0.7), (0.5, 0.1), (1, -0.45), (1, 1)]
            self.poly([(cx + x * hw, cy + y * hh) for x, y in pts], gold, dark)
            self.rect(cx - 0.07 * hw, cy - 1.0 * hh, 0.14 * hw, 0.5 * hh, dark)
            self.rect(cx - 0.22 * hw, cy - 0.88 * hh, 0.44 * hw, 0.13 * hh, dark)
            self.rect(cx - hw, cy + 0.55 * hh, 2 * hw, 0.45 * hh, "#c98f10", dark)
        elif rank == 11:                                            # queen: a band with five pearls
            pts = [(-1, 1), (-1, -0.2), (-0.5, 0.25), (0, -0.4), (0.5, 0.25), (1, -0.2), (1, 1)]
            self.poly([(cx + x * hw, cy + y * hh) for x, y in pts], gold, dark)
            for x, y in ((-1, -0.3), (-0.5, 0.15), (0, -0.55), (0.5, 0.15), (1, -0.3)):
                self.oval(cx + x * hw, cy + y * hh, 0.17 * hw, "#f4f1e6", dark)
            self.rect(cx - hw, cy + 0.55 * hh, 2 * hw, 0.45 * hh, "#c98f10", dark)
        else:                                                       # jack: a cap with a feather
            cap = [(-1, 1), (-1, 0.1), (-0.5, -0.5), (0.2, -0.75), (0.9, -0.3), (1, 1)]
            self.poly([(cx + x * hw, cy + y * hh) for x, y in cap], "#3f6fd0", dark)
            feather = [(0.2, -0.75), (0.7, -1.0), (1.0, -0.7), (0.55, -0.5)]
            self.poly([(cx + x * hw, cy + y * hh) for x, y in feather], "#d63a3a", dark)
            self.rect(cx - hw, cy + 0.55 * hh, 2 * hw, 0.45 * hh, gold, dark)

    def card(self, x, y, n, h=None):
        """A face-up card (h: only the top h units of it show, the rest is under the next card)."""
        CW, CH = self.CW, self.CH
        u = CW / 80.0
        s, r = ae.card_suit(n), ae.card_rank(n)
        col = self.suit_col(s)
        self.rect(x, y, CW, CH, self.FACE, "#2a2a2a")
        self.text(x + 5 * u, y + 10 * u, ae.RANKS[r], 13 * u, col, anchor="w")             # the corner is just the rank: no little suit symbol next to it
        if h is not None and h <= 40 * u:
            return
        cx, cy = x + CW / 2, y + CH / 2 + 5 * u
        if r == 0:
            self.suit(cx, cy, 21 * u, s, col)
        elif r <= 9:
            for px, py in PIPS[r + 1]:
                self.suit(cx + px * 17 * u, cy + py * 31 * u, 8 * u, s, col)
        else:
            self.emblem(cx, y + 36 * u, 22 * u, 13 * u, r)
            self.suit(cx, y + 76 * u, 17 * u, s, col)

    def back(self, x, y):
        CW, CH = self.CW, self.CH
        u = CW / 80.0
        self.rect(x, y, CW, CH, self.FACE, "#2a2a2a")
        if self.BACK_KEY == "custom" and self.custom_back(x, y):                # your own picture (the day 125 reward)
            return
        self.rect(x + 4 * u, y + 4 * u, CW - 8 * u, CH - 8 * u, self.BACK)
        self.rect(x + 9 * u, y + 9 * u, CW - 18 * u, CH - 18 * u, self.BACK2)
        if self.BACK_KEY == "solar":                                   # the year reward: a sunburst of nested golds
            golds = ("#ffcc33", "#ff9f1c", "#fff1a8", "#e0ad1f", "#ffd23a")
            for i, col in enumerate(golds):
                inset = (9 + i * 2.6) * u
                self.rect(x + inset, y + inset, CW - 2 * inset, CH - 2 * inset, col)
        if self.BACK_KEY == "prism":                                   # the Centurion back: a stripe of every colour
            from toolbox_app import daily_engine as de
            w = (CW - 18 * u) / len(de.RAINBOW)
            for i, col in enumerate(de.RAINBOW):
                self.rect(x + 9 * u + i * w, y + 9 * u, w + 0.6, CH - 18 * u, col)
        self.rect(x + 13 * u, y + 13 * u, CW - 26 * u, CH - 26 * u, self.BACK)

    def img_k(self):
        """Pixels per unit of the picture of a card back (the canvas may be scaled afterwards, see MiniArt)."""
        return self.k

    def custom_back(self, x, y):
        """Draw the player's own card back inside the white edge of a card. False when there is none (the usual back is drawn instead)."""
        try:
            photo = custom_back_photo(round((self.CW - 8 * self.CW / 80.0) * self.img_k()), round((self.CH - 8 * self.CW / 80.0) * self.img_k()))
            if photo is None or not hasattr(self, "image"):
                return False
            u = self.CW / 80.0
            self.image(x + 4 * u, y + 4 * u, photo)
            return True
        except Exception:                                    # noqa: BLE001 - the usual back is always there
            return False

    def slot(self, x, y, label=""):
        self.rect(x, y, self.CW, self.CH, self.SLOT_FILL, self.SLOT_LINE)
        if label:
            self.text(x + self.CW / 2, y + self.CH / 2, label, 22 * self.CW / 80.0, self.SLOT_LINE)
