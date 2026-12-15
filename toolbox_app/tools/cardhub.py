"""The Card games screen, laid out like the Microsoft Solitaire Collection (a grid of big picture tiles, the Daily challenge first), and the
Daily challenge screen: today's game, your streak, the bar that shows the next reward, and the rewards you have won.

Everything on the tiles is drawn (no picture files): the cards on them are drawn by the same code as the cards in the games."""
import datetime
import math
import time
import tkinter as tk

from toolbox_app import access, cards_engine as ce, daily_engine as de, daily_store, dpi
from toolbox_app.silly_base import App
from toolbox_app.tools import cardart
from toolbox_app.tools.cardart import CardArt

UI = "Segoe UI"
CARD_FONT = "Courier New"
TW, AH, NH, CH_ROW = 206, 118, 30, 30                    # tile width, height of the picture, of the name bar, of the row of level chips
TH = AH + NH + CH_ROW
PAGE_BG = "#0c2a33"
GOLD, GOLD_DIM, INK = "#ffd23a", "#8a6d1c", "#1a1a22"

# id of the window, level key (None: no levels), title, colour of the tile, what it is (shown for games without levels)
TILES = (
    ("daily", None, "Daily challenge", "#a8741a", ""),
    ("solitaire", "klondike", "Klondike", "#1d6b3f", ""),
    ("freecell", "freecell", "FreeCell", "#1f5f8f", ""),
    ("spider", "spider", "Spider", "#7a2a35", ""),
    ("pyramid", "pyramid", "Pyramid", "#6b4a1f", ""),
    ("tripeaks", "tripeaks", "TriPeaks", "#17666b", ""),
    ("blackjack", None, "Blackjack", "#26303a", "Beat the dealer to 21. No chips, just cards."),
    ("highlow", None, "Higher or Lower", "#3a2a6b", "Guess higher or lower. A game of chance."),
)
HUB_GAMES = tuple(t[0] for t in TILES[1:])


def card_n(suit, rank):
    return suit * 13 + rank                              # suit 0 spade 1 heart 2 club 3 diamond, rank 0 ace .. 12 king


class MiniArt(CardArt):
    """Draws cards on any canvas at any size (the tiles' pictures, the swatches of the card backs)."""

    def __init__(self, canvas, cw=40):
        self.canvas = canvas
        self.k, self.ox, self.oy = 1.0, 0.0, 0.0
        self.size(cw)
        self.apply_card_look()

    def size(self, cw):
        self.CW = cw
        self.CH = round(cw * 108 / 80.0)

    def rect(self, x, y, w, h, fill, outline=""):
        return self.canvas.create_rectangle(x, y, x + w, y + h, fill=fill, outline=outline)

    def img_k(self):
        return dpi.SCALE                                 # these canvases are scaled after drawing (dpi.scale_canvas): pictures are made that big

    def image(self, x, y, photo):
        return self.canvas.create_image(x, y, image=photo, anchor="nw")

    def oval(self, cx, cy, r, fill, outline=""):
        return self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fill, outline=outline)

    def line(self, x0, y0, x1, y1, fill, width=1):
        return self.canvas.create_line(x0, y0, x1, y1, fill=fill, width=width)

    def poly(self, pts, fill, outline=""):
        flat = []
        for x, y in pts:
            flat += [x, y]
        return self.canvas.create_polygon(flat, fill=fill, outline=outline)

    def text(self, x, y, s, size, fill="#ffffff", anchor="center", font=CARD_FONT):
        return self.canvas.create_text(x, y, text=s, fill=fill, anchor=anchor, font=(font, -max(6, round(size * 1.333)), "bold"))


# ---------------------------------------------------------------- the pictures on the tiles (each is drawn inside 0..TW x 0..AH)
def art_klondike(a):
    a.size(34)
    faces = (card_n(0, 0), card_n(1, 11), card_n(2, 6), card_n(3, 10), card_n(0, 12))
    for i, n in enumerate(faces):
        x = 16 + i * 36
        for j in range(i):
            a.back(x, 10 + j * 7)
        a.card(x, 10 + i * 7, n)


def art_freecell(a):
    a.size(28)
    for i in range(4):
        a.slot(10 + i * 31, 8)
        a.slot(TW - 10 - 28 - (3 - i) * 31, 8)
    a.card(TW - 10 - 28 - 3 * 31, 8, card_n(0, 0))
    a.card(TW - 10 - 28 - 2 * 31, 8, card_n(1, 0))
    for col in range(6):
        x = 14 + col * 31
        for j, n in enumerate((card_n(col % 4, 3 + col), card_n((col + 1) % 4, 8 - col))):
            a.card(x, 50 + j * 14, n)


def art_spider(a):
    a.size(38)
    for col in range(3):
        for j in range(3):
            a.back(12 + col * 10, 10 + j * 8 + col * 0)
    a.size(40)
    for i, r in enumerate((12, 11, 10, 9, 8)):
        a.card(70 + i * 24, 14 + i * 4, card_n(0, r))


def art_pyramid(a):
    a.size(30)
    n = 0
    seq = (card_n(1, 5), card_n(0, 7), card_n(2, 11), card_n(3, 1), card_n(0, 4), card_n(1, 8), card_n(2, 2), card_n(3, 9), card_n(0, 10), card_n(1, 3))
    for r in range(4):
        for i in range(r + 1):
            x = TW / 2 - (r + 1) * 17 + i * 34 + 0
            y = 6 + r * 26
            a.card(x, y, seq[n])
            n += 1


def art_tripeaks(a):
    a.size(20)
    for p in range(3):
        cx = 38 + p * 66
        for r in range(3):
            for i in range(r + 1):
                a.back(cx - (r + 1) * 11 + i * 22, 6 + r * 17)
    for i in range(9):
        a.card(7 + i * 21, 66, card_n((i + 1) % 4, (3 * i + 1) % 13))
    a.back(TW - 40, 92)


def art_blackjack(a):
    a.size(56)
    a.card(24, 14, card_n(0, 0))
    a.card(64, 22, card_n(1, 12))
    a.text(160, 56, "21", 42, GOLD, font=UI)


def art_highlow(a):
    a.size(58)
    a.card(34, 14, card_n(1, 6))
    a.poly([(150, 18), (178, 52), (122, 52)], "#4ee06a")
    a.poly([(150, 100), (178, 66), (122, 66)], "#ff5c6c")


def art_daily(a, today=None):
    c = a.canvas
    today = today or datetime.date.today()
    st = daily_store.state()
    done = de.is_done(st, de.day_of(today))
    a.rect(34, 12, 92, 96, "#f6f4ea", "#2a2a2a")
    a.rect(34, 12, 92, 26, "#c62828", "#2a2a2a")
    a.text(80, 25, today.strftime("%b").upper(), 14, "#ffffff", font=UI)
    a.text(80, 70, str(today.day), 40, "#1b1b1b", font=UI)
    a.text(80, 98, today.strftime("%a").upper(), 10, "#666666", font=UI)
    for x in (48, 112):
        a.rect(x, 6, 4, 14, "#444444")
    ch = daily_store.challenge(de.day_of(today))
    if done:
        a.oval(160, 40, 20, "#3ddc6b", "#0c5a26")
        a.text(160, 40, "✓", 26, "#ffffff", font=UI)
        a.text(160, 78, "DONE", 12, "#ffffff", font=UI)
    else:
        a.text(160, 36, "✦", 36, GOLD, font="Segoe UI Symbol")
        a.text(160, 78, ch["name"].upper(), 11, "#ffffff", font=UI)
        a.text(160, 94, ch["level"].upper(), 9, "#ffe9a8", font=UI)
    n = de.streak(st, de.day_of(today))
    if n:
        a.text(160, 108, "%d in a row" % n, 9, "#ffffff", font=UI)


ARTS = {"daily": art_daily, "solitaire": art_klondike, "freecell": art_freecell, "spider": art_spider, "pyramid": art_pyramid,
        "tripeaks": art_tripeaks, "blackjack": art_blackjack, "highlow": art_highlow}


def shade(color, f):
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * f))) for v in (r, g, b))


# ---------------------------------------------------------------- the bar that shows the rewards
class RewardBar:
    """A row of rewards along a bar that fills with your streak (8 at a time, with arrows to see the others). The next reward pulses, and the
    text says how many more days it takes."""
    VISIBLE = 8

    def __init__(self, app, parent, height=146):
        self.app = app
        self.canvas = tk.Canvas(parent, height=dpi.px(height), highlightthickness=0, bg="#0e1c24")
        self.canvas._own_bg = True
        self.hover = None
        self.offset = None                                 # None = the window follows your progress; a number = the player paged
        self.job = None
        self.spots = []                                    # [(x, reward index)] of the markers, for the mouse
        self.arrows = []                                   # [(x0, x1, direction)]
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<Motion>", self.moved)
        self.canvas.bind("<Leave>", lambda e: self.set_hover(None))
        self.canvas.bind("<Button-1>", self.clicked)
        self.start()

    # ---- what it shows
    @staticmethod
    def headline(st, today):
        now = de.streak(st, today)
        nxt, left = de.next_reward(st, today)
        if nxt is None:
            return "Every reward is unlocked. You are a legend!", None
        if de.shield_saves(st, today):
            return "A streak shield is covering your break. Win today to keep your streak! Next reward: %s" % nxt[2], nxt
        if now == 0:
            return "Win today's Daily challenge to start a streak. Next reward: %s (after %d day%s in a row)" % (
                nxt[2], nxt[0], "" if nxt[0] == 1 else "s"), nxt
        left = max(1, left)
        return "Next reward: %s - %d more daily challenge%s in a row" % (nxt[2], left, "" if left == 1 else "s"), nxt

    @staticmethod
    def subline(st, today):
        won = len(de.unlocked_ids(st))
        out = "%s   \u2022   Streak %d   \u2022   %d of %d rewards" % (de.rank(st), de.streak(st, today), won, len(de.REWARDS))
        if st["shields"]:
            out += "   \u2022   %d shield%s" % (st["shields"], "" if st["shields"] == 1 else "s")
        if st.get("dice"):
            out += "   \u2022   %d dice" % st["dice"] if st["dice"] != 1 else "   \u2022   1 die"
        return out

    @staticmethod
    def positions(width, n=VISIBLE, pad=60):
        return [pad + (width - 2 * pad) * (i + 0.5) / n for i in range(n)]

    @staticmethod
    def fill_x(days, rewards, xs, x0, base_day=0):
        """The x of a streak of `days`: a straight line from marker to marker (`rewards` are the ones on show, base_day the milestone before them)."""
        if days <= base_day:
            return x0
        pts = [(base_day, x0)] + [(r[0], xs[i]) for i, r in enumerate(rewards)]
        for (d0, x_a), (d1, x_b) in zip(pts, pts[1:]):
            if days <= d1:
                return x_a + (x_b - x_a) * (days - d0) / float(d1 - d0)
        return pts[-1][1]

    def first(self, st):
        """The index of the first reward on show."""
        n = len(de.REWARDS)
        if self.offset is not None:
            start = self.offset
        else:
            nxt = next((i for i, r in enumerate(de.REWARDS) if r[0] > st["best"]), n - 1)
            start = nxt - 3
        return max(0, min(start, n - self.VISIBLE))

    def draw(self):
        c = self.canvas
        try:
            if not c.winfo_exists():
                return
        except tk.TclError:
            return
        c.delete("all")
        w = max(c.winfo_width() / dpi.SCALE, 300)
        today = de.day_of()
        st = daily_store.state()
        now, best = de.streak(st, today), st["best"]
        start = self.first(st)
        shown = de.REWARDS[start:start + self.VISIBLE]
        base = de.REWARDS[start - 1][0] if start > 0 else 0
        xs = self.positions(w, len(shown))
        y = 76
        x0 = xs[0] - (xs[1] - xs[0]) * 0.5
        text, nxt = self.headline(st, today)
        c.create_text(w / 2, 16, text=text, fill="#ffffff", font=(UI, -15, "bold"))
        c.create_text(w / 2, 40, text=self.subline(st, today), fill="#9fd4e4", font=(UI, -12))
        c.create_rectangle(x0, y - 5, xs[-1], y + 5, fill="#223844", outline="")
        if best > base:
            c.create_rectangle(x0, y - 5, max(x0, self.fill_x(best, shown, xs, x0, base)), y + 5, fill=GOLD_DIM, outline="")
        if now > base:
            c.create_rectangle(x0, y - 5, max(x0, self.fill_x(now, shown, xs, x0, base)), y + 5, fill=GOLD, outline="")
        pulse = 0.5 + 0.5 * math.sin(time.time() * 4.0) if not access.reduce_motion() else 0.0
        self.spots = []
        for k, r in enumerate(shown):
            i = start + k
            x = xs[k]
            won = r[0] <= best
            is_next = nxt is not None and r is nxt
            self.spots.append((x, i))
            if is_next:
                c.create_oval(x - 19 - 3 * pulse, y - 19 - 3 * pulse, x + 19 + 3 * pulse, y + 19 + 3 * pulse, outline=GOLD, width=2)
            c.create_oval(x - 15, y - 15, x + 15, y + 15, fill=GOLD if won else "#2b4452", outline="#ffffff" if (won or is_next) else "#4b6575", width=2)
            c.create_text(x, y, text="\u2713" if won else str(r[0]), fill=INK if won else "#ffffff", font=(UI, -14 if len(str(r[0])) < 3 else -11, "bold"))
            c.create_text(x, y + 30, text=r[2], fill="#ffffff" if (won or is_next) else "#8fa6b3", font=(UI, -11, "bold" if is_next else "normal"),
                          width=max(60, (xs[1] - xs[0]) - 4))
        self.arrows = []
        for x, d, glyph, ok in ((16, -1, "\u25c0", start > 0), (w - 16, 1, "\u25b6", start + self.VISIBLE < len(de.REWARDS))):
            if ok:
                c.create_text(x, y, text=glyph, fill=GOLD, font=("Segoe UI Symbol", -20, "bold"))
                self.arrows.append((x - 16, x + 16, d))
        if self.hover is not None:
            r = de.REWARDS[self.hover]
            c.create_text(w / 2, 128, text="Day %d: %s - %s" % (r[0], r[2], r[3]), fill="#cfe3ee", font=(UI, -12), width=w - 20)
        else:
            c.create_text(w / 2, 128, text="Point at a reward to see what it is.", fill="#6f8a99", font=(UI, -12))
        dpi.scale_canvas(c)

    # ---- the mouse
    def moved(self, e):
        idx = None
        ex, ey = e.x / dpi.SCALE, e.y / dpi.SCALE
        for x, i in self.spots:
            if abs(ex - x) <= 24 and 40 <= ey <= 118:
                idx = i
                break
        self.set_hover(idx)

    def clicked(self, e):
        for x0, x1, d in self.arrows:
            if x0 <= e.x / dpi.SCALE <= x1:
                st = daily_store.state()
                self.offset = max(0, min(self.first(st) + d * (self.VISIBLE // 2), len(de.REWARDS) - self.VISIBLE))
                self.draw()
                return

    def set_hover(self, idx):
        if idx != self.hover:
            self.hover = idx
            self.draw()

    # ---- the pulse
    def start(self):
        if self.job is None and not access.reduce_motion():
            self.tick()

    def tick(self):
        self.job = None
        if not self.app.ok():
            return
        try:
            nxt = RewardBar.headline(daily_store.state(), de.day_of())[1]
            if nxt is not None and self.canvas.winfo_ismapped():
                self.draw()
            self.job = self.app.later(90, self.tick)
        except tk.TclError:
            pass


# ---------------------------------------------------------------- the Card games screen
class CardsHubApp(App):
    """A grid of picture tiles, 4 wide: the Daily challenge first, then every card game; the games with levels have a row of level buttons."""
    TITLE = "Card games"
    ID = "cards"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.canvases = {}
        self.hot = None
        f = self.frame
        top = tk.Frame(f)
        top.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(top, text="Card games", font=(UI, 20, "bold")).pack(side="left")
        self.sub = tk.Label(top, text="Every deal in the games with levels can be won: a solver checked them all.", fg="#888888")
        self.sub.pack(side="left", padx=14)
        self.bar = RewardBar(self, f)
        self.bar.canvas.pack(fill="x", padx=14, pady=(2, 8))
        grid = tk.Frame(f)
        grid.pack(padx=10, pady=(0, 10))
        for n, tile in enumerate(TILES):
            cv = tk.Canvas(grid, width=dpi.px(TW), height=dpi.px(TH), highlightthickness=0, bd=0, bg=shade(tile[3], 0.6), cursor="hand2")
            cv._own_bg = True
            cv.grid(row=n // 4, column=n % 4, padx=6, pady=6)
            cv.bind("<Button-1>", lambda e, t=tile: self.clicked(t, e))
            cv.bind("<Enter>", lambda e, g=tile[0]: self.set_hot(g))
            cv.bind("<Leave>", lambda e, g=tile[0]: self.set_hot(None) if self.hot == g else None)
            self.canvases[tile[0]] = cv
        self.custom = tk.Canvas(f, width=dpi.px(4 * (TW + 12) - 12), height=dpi.px(58), highlightthickness=0, bd=0, bg="#1b2733", cursor="hand2")
        self.custom._own_bg = True
        self.custom.pack(pady=(0, 14))
        self.custom.bind("<Button-1>", lambda e: self.tool.open_game("customize"))
        self.custom.bind("<Enter>", lambda e: self.draw_custom(True))
        self.custom.bind("<Leave>", lambda e: self.draw_custom(False))
        self.draw_custom(False)
        self.draw_all()

    def draw_custom(self, hot):
        """The wide button under the grid: Card customization (backs, table colours, faces ...)."""
        cv = self.custom
        try:
            cv.delete("all")
        except tk.TclError:
            return
        w = 4 * (TW + 12) - 12
        cv.create_rectangle(0, 0, w, 58, fill="#26384a" if hot else "#1b2733", outline=GOLD if hot else "#34506a", width=2 if hot else 1)
        art = MiniArt(cv, 26)
        for i, key in enumerate(("classic", "crimson", "gold")):
            art.BACK, art.BACK2 = de.BACKS[key][2], de.BACKS[key][3]
            art.BACK_KEY = key
            art.back(14 + i * 22, 9)
        art.apply_card_look()
        art.card(100, 11, card_n(0, 0))
        cv.create_text(150, 20, text="Customize your cards", anchor="w", fill="#ffffff", font=(UI, -17, "bold"))
        st = daily_store.state()
        have = len(customize_ids(st))
        total = len(customize_all())
        cv.create_text(150, 40, text="Card backs, table colours, card faces and more   \u2022   %d of %d unlocked" % (have, total), anchor="w", fill="#9fd4e4", font=(UI, -12))
        cv.create_text(w - 16, 29, text="\u25b6", anchor="e", fill=GOLD, font=("Segoe UI Symbol", -20, "bold"))
        dpi.scale_canvas(cv)

    # ---- drawing
    def draw_all(self):
        for t in TILES:
            self.draw_tile(t)

    def level_of(self, lkey):
        return cardart.get_level(self.tool.cfg, lkey)

    def draw_tile(self, tile):
        gid, lkey, title, color, blurb = tile
        cv = self.canvases[gid]
        if not cv.winfo_exists():
            return
        cv.delete("all")
        hot = self.hot == gid
        base = shade(color, 1.18 if hot else 1.0)
        cv.configure(bg=shade(color, 0.6))
        cv.create_rectangle(0, 0, TW, AH, fill=base, outline="")
        cv.create_rectangle(0, AH * 0.55, TW, AH, fill=shade(base, 0.9), outline="")
        art = MiniArt(cv, 34)
        ARTS[gid](art)
        cv.create_rectangle(0, AH, TW, TH, fill=shade(color, 0.42), outline="")
        cv.create_text(10, AH + NH / 2, text=title, anchor="w", fill="#ffffff", font=(UI, -17, "bold"))
        if gid == "daily":
            st = daily_store.state()
            n = de.streak(st, de.day_of())
            done = de.is_done(st, de.day_of())
            ch = daily_store.challenge()
            cv.create_text(10, AH + NH + CH_ROW / 2, anchor="w", font=(UI, -12), fill="#6bff8a" if done else "#ffe9a8",
                           text=("Done today. Streak: %d" % n) if done else "Today: %s, %s" % (ch["name"], ch["level"]))
        elif lkey:
            cur = self.level_of(lkey)
            x = 10
            for lv in ce.levels(lkey):
                w = 20 + 7 * len(lv)
                sel = lv == cur
                tag = "chip_" + lv
                cv.create_rectangle(x, AH + NH + 4, x + w, AH + NH + CH_ROW - 4, fill=GOLD if sel else shade(color, 0.7), outline="#ffffff" if not sel else GOLD, tags=(tag,))
                cv.create_text(x + w / 2, AH + NH + CH_ROW / 2, text=lv.capitalize(), fill=INK if sel else "#ffffff", font=(UI, -12, "bold"), tags=(tag,))
                x += w + 5
        else:
            cv.create_text(10, AH + NH + CH_ROW / 2, text=blurb, anchor="w", fill="#cfd8de", font=(UI, -11), width=TW - 16)
        cv.create_rectangle(1, 1, TW - 1, TH - 1, outline=GOLD if hot else shade(color, 0.8), width=3 if hot else 1)
        dpi.scale_canvas(cv)

    def set_hot(self, gid):
        old, self.hot = self.hot, gid
        for g in {old, gid} - {None}:
            self.draw_tile(next(t for t in TILES if t[0] == g))

    # ---- the mouse
    def clicked(self, tile, e):
        gid, lkey = tile[0], tile[1]
        cv = self.canvases[gid]
        for item in cv.find_overlapping(e.x, e.y, e.x, e.y):
            for tag in cv.gettags(item):
                if tag.startswith("chip_") and lkey:
                    self.chose(lkey, tag[5:])
                    self.draw_tile(tile)
                    return
        self.tool.open_game(gid)

    def chose(self, lkey, lv):
        cardart.set_level(self.tool.cfg, lkey, lv)
        sv = cardart.cards_cfg(self.tool.cfg).get("save")
        if isinstance(sv, dict) and isinstance(sv.get(lkey), dict) and sv[lkey].get("level") != lv:
            sv[lkey] = None                                   # a level was picked: the next game is a new one of that level
        if lkey == "klondike" and isinstance(self.tool.cfg.get("solitaire"), dict) and self.tool.cfg["solitaire"].get("level") not in (None, lv):
            self.tool.cfg["solitaire"] = None
        self.tool.save()

    def retheme(self):
        self.draw_all()
        self.draw_custom(False)
        self.bar.draw()


def cardart_has_custom():
    from toolbox_app import card_back_engine
    return card_back_engine.exists()


def customize_all():
    """Every card look there is: [(table name, id)] over the backs, table colours and faces, plus the four-colour deck and the win showers."""
    out = [("back", k) for k in de.BACKS] + [("felt", k) for k in de.FELTS] + [("face", k) for k in de.FACES]
    out += [("four", "four")] + [("win", k) for k in de.WIN_FX]
    return out


def customize_ids(st):
    """Those of customize_all() that are open to the player."""
    have = de.unlocked_ids(st)
    out = []
    for kind, k in customize_all():
        if kind == "back": need = de.BACKS[k][1]
        elif kind == "felt": need = de.FELTS[k][1]
        elif kind == "face": need = de.FACES[k][1]
        elif kind == "four": need = "four_colour"
        else: need = de.WIN_FX[k][1]
        if need is None or need in have:
            out.append((kind, k))
    return out


# ---------------------------------------------------------------- the Daily challenge screen
class DailyApp(App):
    TITLE = "Daily challenge"
    ID = "daily"
    PARENT = "cards"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        f = self.frame
        self.today = de.day_of()
        self.ch = daily_store.challenge(self.today)
        head = tk.Frame(f)
        head.pack(fill="x", padx=14, pady=(10, 2))
        tk.Label(head, text="Daily challenge", font=(UI, 20, "bold")).pack(side="left")
        tk.Label(head, text=datetime.date.today().strftime("%A %d %B %Y"), fg="#888888").pack(side="left", padx=14)
        self.flash_box = tk.Frame(f)
        self.flash_box.pack(fill="x", padx=14)
        self.bar = RewardBar(self, f)
        self.bar.canvas.pack(fill="x", padx=14, pady=(2, 8))
        body = tk.Frame(f)
        body.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        left = self.left = tk.Frame(body)
        left.pack(side="left", anchor="n", padx=(0, 20))
        right = tk.Frame(body)
        right.pack(side="left", anchor="n", fill="x", expand=True)
        self.fill_left()
        self.build_rewards(right)
        self.show_flash()

    def fill_left(self):
        self.build_today(self.left)
        self.build_calendar(self.left)

    def throw(self):
        """The reroll die: today's challenge turns into another game or level, at random."""
        from tkinter import messagebox
        if not daily_store.can_throw(self.today):
            return
        if not messagebox.askyesno("Reroll dice", "Throw a die? Today's challenge turns into another game or level, picked at random. "
                                   "The die is used up and you cannot go back.", parent=self.frame):
            return
        new = daily_store.throw_die(self.today)
        if new is None:
            return
        self.ch = new
        for w in self.left.winfo_children():
            w.destroy()
        self.fill_left()
        self.bar.draw()

    # ---- the result of a challenge that was just won
    def show_flash(self):
        flash = getattr(self.tool, "daily_flash", None)
        self.tool.daily_flash = None
        if not flash:
            return
        box = tk.Frame(self.flash_box, bd=2, relief="groove", padx=10, pady=6)
        box.pack(fill="x", pady=(0, 6))
        if flash.get("already"):
            tk.Label(box, text="That challenge was already done today - well played again!", font=(UI, 11, "bold")).pack(anchor="w")
            return
        tk.Label(box, text="Daily challenge complete!  %d day%s in a row." % (flash["streak"], "" if flash["streak"] == 1 else "s"),
                 font=(UI, 12, "bold"), fg="#2f9d4a").pack(anchor="w")
        for name in flash.get("new", []):
            tk.Label(box, text="★ New reward unlocked: " + name, font=(UI, 11, "bold"), fg="#c28a00").pack(anchor="w")

    # ---- today
    def build_today(self, parent):
        st = daily_store.state()
        done = de.is_done(st, self.today)
        cv = tk.Canvas(parent, width=dpi.px(400), height=dpi.px(150), highlightthickness=0, bg="#16303a")
        cv._own_bg = True
        cv.pack(anchor="w")
        art = MiniArt(cv, 56)
        art.card(18, 14, card_n(0, 0))
        art.card(42, 22, card_n(1, 12))
        cv.create_text(120, 30, text="Today: " + self.ch["name"], anchor="w", fill="#ffffff", font=(UI, -20, "bold"))
        cv.create_text(120, 58, text=self.ch["level"].capitalize() + " level", anchor="w", fill=GOLD, font=(UI, -14, "bold"))
        cv.create_text(120, 96, text=self.ch["text"], anchor="nw", fill="#cfd8de", font=(UI, -12), width=270)
        dpi.scale_canvas(cv)
        row = tk.Frame(parent)
        row.pack(anchor="w", pady=(8, 0))
        if done:
            tk.Label(row, text="✓ Done today. Come back tomorrow for the next one.", fg="#2f9d4a", font=(UI, 11, "bold")).pack(side="left")
            tk.Button(row, text="Play it again for fun", command=self.play).pack(side="left", padx=10)
        else:
            tk.Button(row, text="Play today's challenge", font=(UI, 11, "bold"), padx=14, pady=4, command=self.play).pack(side="left")
            if st["dice"] > 0:
                self.dice_btn = tk.Button(row, text="\u2684 Reroll dice (%d)" % st["dice"], command=self.throw)
                self.dice_btn.pack(side="left", padx=10)
        n, best, total = de.streak(st, self.today), st["best"], st["total"]
        tk.Label(parent, text="Streak: %d day%s     Best: %d     Challenges won: %d" % (n, "" if n == 1 else "s", best, total),
                 font=(UI, 11, "bold")).pack(anchor="w", pady=(8, 2))
        tk.Label(parent, text="Rank: %s" % de.rank(st) + ("     Streak shields: %d" % st["shields"] if "shield" in de.unlocked_ids(st) else "")
                 + ("     Reroll dice: %d" % st["dice"] if "dice1" in de.unlocked_ids(st) else ""),
                 fg="#c28a00").pack(anchor="w")
        tk.Label(parent, text="Everyone gets the same deal today, and every deal can be won. The cheat buttons are off in a daily challenge, "
                              "and leaving one does not save it: you start it again.", fg="#888888", justify="left", wraplength=400).pack(anchor="w")

    def play(self):
        self.tool.open_game(self.ch["app"], daily=self.ch)

    def build_calendar(self, parent):
        st = daily_store.state()
        tk.Label(parent, text="The last 14 days", font=(UI, 10, "bold")).pack(anchor="w", pady=(10, 2))
        cv = tk.Canvas(parent, width=dpi.px(400), height=dpi.px(44), highlightthickness=0, bg="#16303a")
        cv._own_bg = True
        cv.pack(anchor="w")
        for i, (day, won) in enumerate(de.calendar(st, self.today, 14)):
            x = 16 + i * 27.5
            last = day == self.today
            cv.create_oval(x - 10, 8, x + 10, 28, fill=GOLD if won else "#2b4452", outline="#ffffff" if last else "#4b6575", width=2 if last else 1)
            if won:
                cv.create_text(x, 18, text="✓", fill=INK, font=(UI, -13, "bold"))
            cv.create_text(x, 37, text=str(de.to_date(day).day), fill="#8fa6b3", font=(UI, -10))
        dpi.scale_canvas(cv)

    # ---- the rewards: what there is, and what is won (nothing is changed here: card looks are in Card customization, the rest in Settings)
    @staticmethod
    def unlock_day(reward_id):
        return next((r[0] for r in de.REWARDS if r[1] == reward_id), 0)

    def build_rewards(self, parent):
        st = daily_store.state()
        have = de.unlocked_ids(st)
        head = tk.Frame(parent)
        head.pack(fill="x")
        tk.Label(head, text="Rewards", font=(UI, 14, "bold")).pack(side="left")
        tk.Label(head, text="%d of %d won" % (len(have), len(de.REWARDS)), fg="#888888").pack(side="left", padx=10)
        tk.Button(head, text="Customize your cards", command=lambda: self.tool.open_game("customize")).pack(side="right")
        tk.Label(parent, text="Card looks are picked in Card customization. The cursor trail, cursor skins and the rainbow logo are in Settings > Appearance.",
                 fg="#888888", justify="left", wraplength=400).pack(anchor="w", pady=(4, 6))
        for days, rid, name, desc in de.REWARDS:
            ok = rid in have
            row = tk.Frame(parent)
            row.pack(fill="x", pady=1)
            tk.Label(row, text="\u2713" if ok else "%dd" % days, width=4, font=(UI, 10, "bold"), fg="#2f9d4a" if ok else "#888888").pack(side="left", anchor="n")
            col = tk.Frame(row)
            col.pack(side="left", fill="x")
            tk.Label(col, text=name, font=(UI, 10, "bold"), fg="#2f9d4a" if ok else "#aaaaaa", anchor="w").pack(anchor="w")
            tk.Label(col, text=desc, fg="#2f9d4a" if ok else "#777777", justify="left", wraplength=370, anchor="w", font=(UI, 9)).pack(anchor="w")

    def retheme(self):
        self.bar.draw()


# ---------------------------------------------------------------- Card customization: only the looks of the card games
class CustomizeApp(App):
    TITLE = "Card customization"
    ID = "customize"
    PARENT = "cards"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        f = self.frame
        head = tk.Frame(f)
        head.pack(fill="x", padx=14, pady=(10, 2))
        tk.Label(head, text="Card customization", font=(UI, 20, "bold")).pack(side="left")
        self.count = tk.Label(head, text="", fg="#888888")
        self.count.pack(side="left", padx=14)
        tk.Label(f, text="How the cards and the table look in all the card games. More looks are won with the Daily challenge: the locked ones show the number "
                         "of days in a row they need.", fg="#888888", justify="left", wraplength=900).pack(anchor="w", padx=14)
        body = tk.Frame(f)
        body.pack(fill="both", expand=True, padx=14, pady=8)
        left = tk.Frame(body)
        left.pack(side="left", anchor="n", padx=(0, 18))
        self.prev = tk.Canvas(left, width=dpi.px(360), height=dpi.px(250), highlightthickness=0)
        self.prev._own_bg = True
        self.prev.pack(anchor="n")
        tk.Button(left, text="Back to the standard look", command=self.reset).pack(anchor="w", pady=(10, 0))
        right = tk.Frame(body)
        right.pack(side="left", anchor="n", fill="x", expand=True)
        self.vars = {}
        self.build(right)
        self.refresh()

    # ---- the preview
    def refresh(self):
        c = self.prev
        try:
            c.delete("all")
        except tk.TclError:
            return
        st = daily_store.state()
        felt, line = daily_store.felt()
        c.configure(bg=felt)
        art = MiniArt(c, 54)
        art.slot(76, 14, "\u2660")
        art.back(14, 14)
        art.back(18, 18)
        faces = (card_n(0, 0), card_n(1, 12), card_n(2, 10), card_n(3, 11), card_n(1, 9), card_n(3, 6))
        for i, n in enumerate(faces):
            art.card(16 + i * 54, 100, n)
        fx = daily_store.win_fx()
        if fx != "off":
            import random
            rnd = random.Random(7)
            cols = de.win_colours(fx)
            for _ in range(22):
                c.create_text(rnd.uniform(130, 350), rnd.uniform(10, 84), text=de.win_glyph(fx), fill=rnd.choice(cols), font=("Segoe UI Symbol", -rnd.choice((10, 14, 18))))
        c.create_text(180, 238, text="Preview", fill=line, font=(UI, -11, "bold"))
        dpi.scale_canvas(c)
        self.count.config(text="%d of %d looks unlocked" % (len(customize_ids(st)), len(customize_all())))

    # ---- the pickers
    @staticmethod
    def unlock_day(reward_id):
        return next((r[0] for r in de.REWARDS if r[1] == reward_id), 0)

    def build(self, parent):
        style = daily_store.style()
        st = daily_store.state()
        have = de.unlocked_ids(st)
        self.pick_row(parent, "Card backs", de.BACKS, "back", style, have, self.draw_back, per_row=6)
        mine = tk.Frame(parent)
        mine.pack(anchor="w", pady=(2, 0))
        ok_mine = "custom_back" in have
        self.mine_btn = tk.Button(mine, text="Make my own card back from a picture...", command=self.make_mine, state="normal" if ok_mine else "disabled")
        self.mine_btn.pack(side="left")
        tk.Label(mine, text="" if ok_mine else "   (locked: %d days in a row)" % self.unlock_day("custom_back"), fg="#888888").pack(side="left")
        self.pick_row(parent, "Table colour", de.FELTS, "felt", style, have, self.draw_felt, per_row=6)
        self.pick_row(parent, "Card faces", de.FACES, "face", style, have, self.draw_face, per_row=6)
        # the four-colour deck
        self.four_var = tk.BooleanVar(value=bool(style["four"]))
        ok = "four_colour" in have
        tk.Checkbutton(parent, text="Four-colour deck: clubs green, diamonds blue" + ("" if ok else "   (locked: %d days in a row)" % self.unlock_day("four_colour")),
                       variable=self.four_var, command=self.four_changed, state="normal" if ok else "disabled").pack(anchor="w", pady=(12, 0))
        # the win shower
        tk.Label(parent, text="When you win", font=(UI, 10, "bold")).pack(anchor="w", pady=(12, 2))
        row = tk.Frame(parent)
        row.pack(anchor="w")
        self.win_var = tk.StringVar(value=daily_store.win_fx())
        for key, (name, rid) in de.WIN_FX.items():
            ok = rid is None or rid in have
            tk.Radiobutton(row, text=name if ok else "%s (%d days)" % (name, self.unlock_day(rid)), value=key, variable=self.win_var,
                           command=self.win_changed, state="normal" if ok else "disabled").pack(side="left", padx=(0, 8))

    def pick_row(self, parent, title, table, key, style, have, painter, per_row=5):
        st = daily_store.state()
        tk.Label(parent, text=title, font=(UI, 10, "bold")).pack(anchor="w", pady=(10, 2))
        grid = tk.Frame(parent)
        grid.pack(anchor="w")
        default = next(iter(table))
        var = tk.StringVar(value=de.pick(table, style[key], st, default))
        self.vars[key] = var
        for n, (k, v) in enumerate(table.items()):
            ok = v[1] is None or v[1] in have
            cell = tk.Frame(grid)
            cell.grid(row=n // per_row, column=n % per_row, padx=2, pady=(0, 4))
            cv = tk.Canvas(cell, width=dpi.px(44), height=dpi.px(58), highlightthickness=0, bg="#16303a", cursor="hand2" if ok else "")
            cv._own_bg = True
            cv.pack()
            painter(cv, k)
            if key == "back":
                self.__dict__.setdefault("back_cells", []).append((cv, k))
            if not ok:
                cv.create_rectangle(0, 0, 44, 58, fill="#16303a", stipple="gray50", outline="")
                cv.create_text(22, 29, text="%dd" % self.unlock_day(v[1]), fill="#ffffff", font=(UI, -13, "bold"))
                dpi.scale_canvas(cv)
            else:
                dpi.scale_canvas(cv)
                cv.bind("<Button-1>", lambda e, k=k, key=key: self.picked(key, k))
            tk.Radiobutton(cell, text=v[0].split()[0], value=k, variable=var, state="normal" if ok else "disabled",
                           command=lambda k=k, key=key: self.picked(key, k)).pack()

    @staticmethod
    def draw_back(cv, key):
        art = MiniArt(cv, 36)
        art.BACK, art.BACK2, art.BACK_KEY = de.BACKS[key][2], de.BACKS[key][3], key
        art.back(4, 4)

    @staticmethod
    def draw_felt(cv, key):
        felt, line = de.FELTS[key][2], de.FELTS[key][3]
        cv.create_rectangle(2, 2, 42, 56, fill=felt, outline=line, width=2)
        cv.create_rectangle(10, 12, 34, 44, fill=shade(felt, 0.78), outline=line)

    @staticmethod
    def draw_face(cv, key):
        art = MiniArt(cv, 36)
        art.FACE = de.FACES[key][2]
        art.card(4, 4, card_n(1, 0))

    def make_mine(self):
        """The window where a picture is cut into your own card back (the day 125 reward)."""
        from toolbox_app.tools.cardback_maker import BackMaker
        maker = BackMaker(self.frame, apply_theme=lambda w: self.tool.theme_it(w))
        if maker.wait():
            if cardart_has_custom():
                self.vars["back"].set("custom")
                daily_store.set_style(back="custom")
            elif self.vars["back"].get() == "custom":
                self.vars["back"].set("classic")
                daily_store.set_style(back="classic")
            self.refresh_backs()
            self.refresh()

    def refresh_backs(self):
        """Draw the card back cells again (after your own back was made, changed or removed)."""
        for cv, key in getattr(self, "back_cells", ()):
            if key != "custom":
                continue
            try:
                cv.delete("all")
                self.draw_back(cv, key)
                dpi.scale_canvas(cv)
            except tk.TclError:
                pass

    def picked(self, key, k):
        self.vars[key].set(k)
        daily_store.set_style(**{key: k})
        self.refresh()

    def four_changed(self):
        daily_store.set_style(four=bool(self.four_var.get()))
        self.refresh()

    def win_changed(self):
        daily_store.set_style(win_fx=self.win_var.get())
        self.refresh()

    def reset(self):
        daily_store.set_style(back="classic", felt="green", face="classic", four=False, win_fx="gold")
        for key, default in (("back", "classic"), ("felt", "green"), ("face", "classic")):
            self.vars[key].set(default)
        self.four_var.set(False)
        self.win_var.set(daily_store.win_fx())
        self.refresh()

    def retheme(self):
        self.refresh()
