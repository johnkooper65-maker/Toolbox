"""The Card games screen, laid out like the Microsoft Solitaire Collection (a grid of big picture tiles, the Daily challenge first), and the
Daily challenge screen: today's game, your streak, the bar that shows the next reward, and the rewards you have won.

Everything on the tiles is drawn (no picture files): the cards on them are drawn by the same code as the cards in the games."""
import datetime
import math
import time
import tkinter as tk

from toolbox_app import access, cards_engine as ce, daily_engine as de, daily_store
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
        try:
            self.BACK, self.BACK2 = daily_store.card_back()
        except Exception:                                    # noqa: BLE001
            pass

    def size(self, cw):
        self.CW = cw
        self.CH = round(cw * 108 / 80.0)

    def rect(self, x, y, w, h, fill, outline=""):
        return self.canvas.create_rectangle(x, y, x + w, y + h, fill=fill, outline=outline)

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
    ch = de.challenge(de.day_of(today))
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
    """A row of the rewards along a bar that fills with your streak. The next reward pulses, and the text says how many more days it takes."""

    def __init__(self, app, parent, height=118):
        self.app = app
        self.canvas = tk.Canvas(parent, height=height, highlightthickness=0, bg="#0e1c24")
        self.canvas._own_bg = True
        self.hover = None
        self.job = None
        self.spots = []                                    # [(x, reward index)] of the markers, for the mouse
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<Motion>", self.moved)
        self.canvas.bind("<Leave>", lambda e: self.set_hover(None))
        self.start()

    # ---- what it shows
    @staticmethod
    def headline(st, today):
        now = de.streak(st, today)
        nxt, left = de.next_reward(st, today)
        if nxt is None:
            return "Every reward is unlocked. You are a legend!", None
        if now == 0:
            return "Win today's Daily challenge to start a streak. Next reward: %s (after %d day%s in a row)" % (
                nxt[2], nxt[0], "" if nxt[0] == 1 else "s"), nxt
        left = max(1, left)
        return "Next reward: %s - %d more daily challenge%s in a row" % (nxt[2], left, "" if left == 1 else "s"), nxt

    @staticmethod
    def positions(width, n=len(de.REWARDS), pad=46):
        return [pad + (width - 2 * pad) * (i + 0.5) / n for i in range(n)]

    @staticmethod
    def fill_x(days, rewards, xs, x0):
        """The x of a streak of `days`: a straight line from marker to marker."""
        pts = [(0, x0)] + [(r[0], xs[i]) for i, r in enumerate(rewards)]
        if days <= 0:
            return x0
        for (d0, x_a), (d1, x_b) in zip(pts, pts[1:]):
            if days <= d1:
                return x_a + (x_b - x_a) * (days - d0) / float(d1 - d0)
        return pts[-1][1]

    def draw(self):
        c = self.canvas
        try:
            if not c.winfo_exists():
                return
        except tk.TclError:
            return
        c.delete("all")
        w = max(c.winfo_width(), 300)
        today = de.day_of()
        st = daily_store.state()
        now, best = de.streak(st, today), st["best"]
        rewards = de.REWARDS
        xs = self.positions(w)
        y = 58
        x0 = xs[0] - (xs[1] - xs[0]) * 0.5
        text, nxt = self.headline(st, today)
        c.create_text(w / 2, 16, text=text, fill="#ffffff", font=(UI, -15, "bold"))
        c.create_rectangle(x0, y - 5, xs[-1], y + 5, fill="#223844", outline="")
        if best > 0:
            c.create_rectangle(x0, y - 5, max(x0, self.fill_x(best, rewards, xs, x0)), y + 5, fill=GOLD_DIM, outline="")
        if now > 0:
            c.create_rectangle(x0, y - 5, max(x0, self.fill_x(now, rewards, xs, x0)), y + 5, fill=GOLD, outline="")
        pulse = 0.5 + 0.5 * math.sin(time.time() * 4.0) if not access.reduce_motion() else 0.0
        self.spots = []
        for i, r in enumerate(rewards):
            x = xs[i]
            won = r[0] <= best
            is_next = nxt is not None and r is nxt
            self.spots.append((x, i))
            if is_next:
                c.create_oval(x - 19 - 3 * pulse, y - 19 - 3 * pulse, x + 19 + 3 * pulse, y + 19 + 3 * pulse, outline=GOLD, width=2)
            c.create_oval(x - 15, y - 15, x + 15, y + 15, fill=GOLD if won else "#2b4452", outline="#ffffff" if (won or is_next) else "#4b6575", width=2)
            c.create_text(x, y, text="✓" if won else str(r[0]), fill=INK if won else "#ffffff", font=(UI, -14 if len(str(r[0])) < 3 else -11, "bold"))
            c.create_text(x, y + 30, text=r[2], fill="#ffffff" if (won or is_next) else "#8fa6b3", font=(UI, -11, "bold" if is_next else "normal"),
                          width=max(60, (xs[1] - xs[0]) - 4))
        shown = self.hover if self.hover is not None else None
        if shown is not None:
            r = rewards[shown]
            c.create_text(w / 2, 106, text="Day %d: %s - %s" % (r[0], r[2], r[3]), fill="#cfe3ee", font=(UI, -12), width=w - 20)
        else:
            c.create_text(w / 2, 106, text="Point at a reward to see what it is.", fill="#6f8a99", font=(UI, -12))

    # ---- the mouse
    def moved(self, e):
        idx = None
        for x, i in self.spots:
            if abs(e.x - x) <= 24 and 28 <= e.y <= 100:
                idx = i
                break
        self.set_hover(idx)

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
            cv = tk.Canvas(grid, width=TW, height=TH, highlightthickness=0, bd=0, bg=shade(tile[3], 0.6), cursor="hand2")
            cv._own_bg = True
            cv.grid(row=n // 4, column=n % 4, padx=6, pady=6)
            cv.bind("<Button-1>", lambda e, t=tile: self.clicked(t, e))
            cv.bind("<Enter>", lambda e, g=tile[0]: self.set_hot(g))
            cv.bind("<Leave>", lambda e, g=tile[0]: self.set_hot(None) if self.hot == g else None)
            self.canvases[tile[0]] = cv
        self.draw_all()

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
            ch = de.challenge()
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
        self.bar.draw()


# ---------------------------------------------------------------- the Daily challenge screen
class DailyApp(App):
    TITLE = "Daily challenge"
    ID = "daily"
    PARENT = "cards"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        f = self.frame
        self.today = de.day_of()
        self.ch = de.challenge(self.today)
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
        left = tk.Frame(body)
        left.pack(side="left", anchor="n", padx=(0, 20))
        right = tk.Frame(body)
        right.pack(side="left", anchor="n", fill="x", expand=True)
        self.build_today(left)
        self.build_calendar(left)
        self.build_rewards(right)
        self.show_flash()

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
        cv = tk.Canvas(parent, width=400, height=150, highlightthickness=0, bg="#16303a")
        cv._own_bg = True
        cv.pack(anchor="w")
        art = MiniArt(cv, 56)
        art.card(18, 14, card_n(0, 0))
        art.card(42, 22, card_n(1, 12))
        cv.create_text(120, 30, text="Today: " + self.ch["name"], anchor="w", fill="#ffffff", font=(UI, -20, "bold"))
        cv.create_text(120, 58, text=self.ch["level"].capitalize() + " level", anchor="w", fill=GOLD, font=(UI, -14, "bold"))
        cv.create_text(120, 96, text=self.ch["text"], anchor="nw", fill="#cfd8de", font=(UI, -12), width=270)
        row = tk.Frame(parent)
        row.pack(anchor="w", pady=(8, 0))
        if done:
            tk.Label(row, text="✓ Done today. Come back tomorrow for the next one.", fg="#2f9d4a", font=(UI, 11, "bold")).pack(side="left")
            tk.Button(row, text="Play it again for fun", command=self.play).pack(side="left", padx=10)
        else:
            tk.Button(row, text="Play today's challenge", font=(UI, 11, "bold"), padx=14, pady=4, command=self.play).pack(side="left")
        n, best, total = de.streak(st, self.today), st["best"], st["total"]
        tk.Label(parent, text="Streak: %d day%s     Best: %d     Challenges won: %d" % (n, "" if n == 1 else "s", best, total),
                 font=(UI, 11, "bold")).pack(anchor="w", pady=(8, 2))
        tk.Label(parent, text="Everyone gets the same deal today, and every deal can be won. The cheat buttons are off in a daily challenge, "
                              "and leaving one does not save it: you start it again.", fg="#888888", justify="left", wraplength=400).pack(anchor="w")

    def play(self):
        self.tool.open_game(self.ch["app"], daily=self.ch)

    def build_calendar(self, parent):
        st = daily_store.state()
        tk.Label(parent, text="The last 14 days", font=(UI, 10, "bold")).pack(anchor="w", pady=(10, 2))
        cv = tk.Canvas(parent, width=400, height=44, highlightthickness=0, bg="#16303a")
        cv._own_bg = True
        cv.pack(anchor="w")
        for i, (day, won) in enumerate(de.calendar(st, self.today, 14)):
            x = 16 + i * 27.5
            last = day == self.today
            cv.create_oval(x - 10, 8, x + 10, 28, fill=GOLD if won else "#2b4452", outline="#ffffff" if last else "#4b6575", width=2 if last else 1)
            if won:
                cv.create_text(x, 18, text="✓", fill=INK, font=(UI, -13, "bold"))
            cv.create_text(x, 37, text=str(de.to_date(day).day), fill="#8fa6b3", font=(UI, -10))

    # ---- the rewards and what to do with them
    @staticmethod
    def unlock_day(reward_id):
        return next((r[0] for r in de.REWARDS if r[1] == reward_id), 0)

    def build_rewards(self, parent):
        st = daily_store.state()
        style = daily_store.style()
        tk.Label(parent, text="Your rewards", font=(UI, 14, "bold")).pack(anchor="w")
        have = de.unlocked_ids(st)

        def locked_note(rid):
            return "" if rid in have else "   (locked: %d days in a row)" % self.unlock_day(rid)

        # card backs and table colours: little pictures to pick from
        self.pick_row(parent, "Card backs", de.BACKS, "back", style, have, lambda cv, key: self.draw_back(cv, key))
        self.pick_row(parent, "Table colour", de.FELTS, "felt", style, have, lambda cv, key: self.draw_felt(cv, key))
        # the trail
        box = tk.Frame(parent)
        box.pack(anchor="w", fill="x", pady=(10, 0))
        box2 = tk.Frame(parent)
        box2.pack(anchor="w", fill="x")
        self.trail_var = tk.BooleanVar(value=bool(style["trail"]))
        cb = tk.Checkbutton(box, text="Cursor trail" + locked_note("trail"), variable=self.trail_var, command=self.trail_changed,
                            state="normal" if "trail" in have else "disabled")
        cb.pack(side="left")
        self.trail_style_var = tk.StringVar(value=de.pick(de.TRAILS, style["trail_style"], st, "sparkle"))
        for key, (name, rid, _g, _c) in de.TRAILS.items():
            tk.Radiobutton(box2, text=name, value=key, variable=self.trail_style_var, command=self.trail_changed,
                           state="normal" if rid in have else "disabled").pack(side="left", padx=(16 if key == "sparkle" else 3, 3))
        if "trail_styles" not in have:
            tk.Label(box2, text="(more styles at %d days)" % self.unlock_day("trail_styles"), fg="#888888").pack(side="left")
        # the logo
        self.logo_var = tk.BooleanVar(value=bool(style["logo_rgb"]))
        tk.Checkbutton(parent, text="Rainbow logo in the corner" + locked_note("logo_rgb"), variable=self.logo_var, command=self.logo_changed,
                       state="normal" if "logo_rgb" in have else "disabled").pack(anchor="w", pady=(8, 0))
        # cursor skins
        self.skin_row(parent, st)
        # the ones that just work
        for rid, text in (("gold_win", "Golden victory: winning a card game showers the table in gold"),
                          ("arcade_gold", "Golden arcade: the Mini arcade's title shines gold")):
            ok = rid in have
            tk.Label(parent, text=("✓ " if ok else "• ") + text + ("" if ok else "   (locked: %d days in a row)" % self.unlock_day(rid)),
                     fg="#2f9d4a" if ok else "#888888", justify="left", wraplength=400).pack(anchor="w", pady=(6, 0))

    def pick_row(self, parent, title, table, key, style, have, painter):
        st = daily_store.state()
        tk.Label(parent, text=title, font=(UI, 10, "bold")).pack(anchor="w", pady=(10, 2))
        row = tk.Frame(parent)
        row.pack(anchor="w")
        var = tk.StringVar(value=de.pick(table, style[key], st, "classic" if key == "back" else "green"))
        setattr(self, key + "_var", var)
        for k, v in table.items():
            ok = v[1] is None or v[1] in have
            cell = tk.Frame(row)
            cell.pack(side="left", padx=2)
            cv = tk.Canvas(cell, width=44, height=58, highlightthickness=0, bg="#16303a", cursor="hand2" if ok else "")
            cv._own_bg = True
            cv.pack()
            painter(cv, k)
            if not ok:
                cv.create_rectangle(0, 0, 44, 58, fill="#16303a", stipple="gray50", outline="")
                cv.create_text(22, 29, text="%dd" % self.unlock_day(v[1]), fill="#ffffff", font=(UI, -13, "bold"))
            else:
                cv.bind("<Button-1>", lambda e, k=k, var=var, key=key: self.picked(key, var, k))
            tk.Radiobutton(cell, text=v[0].split()[0], value=k, variable=var, state="normal" if ok else "disabled",
                           command=lambda k=k, var=var, key=key: self.picked(key, var, k)).pack()

    @staticmethod
    def draw_back(cv, key):
        art = MiniArt(cv, 36)
        art.BACK, art.BACK2 = de.BACKS[key][2], de.BACKS[key][3]
        art.back(4, 4)

    @staticmethod
    def draw_felt(cv, key):
        felt, line = de.FELTS[key][2], de.FELTS[key][3]
        cv.create_rectangle(2, 2, 42, 56, fill=felt, outline=line, width=2)
        cv.create_rectangle(10, 12, 34, 44, fill=shade(felt, 0.78), outline=line)

    def picked(self, key, var, k):
        var.set(k)
        daily_store.set_style(**{key: k})

    def trail_changed(self):
        daily_store.set_style(trail=bool(self.trail_var.get()), trail_style=self.trail_style_var.get())
        self.applied()

    def logo_changed(self):
        daily_store.set_style(logo_rgb=bool(self.logo_var.get()))
        self.applied()

    def applied(self):
        try:
            from toolbox_app import rewards_apply
            rewards_apply.apply_all(self.tool.launcher())
        except Exception:                                    # noqa: BLE001
            pass

    def skin_row(self, parent, st):
        from tkinter import ttk
        from toolbox_app import cursor_skins, system
        reward_ids = de.skins(st)
        found = bool(system.get_setting(cursor_skins.UNLOCK_SETTING, False))
        ids, names = cursor_skins.available(found, reward_ids)
        row = tk.Frame(parent)
        row.pack(anchor="w", pady=(8, 0))
        tk.Label(row, text="Cursor skin").pack(side="left")
        more = tk.Frame(parent)
        more.pack(anchor="w")
        if not reward_ids and not found:
            tk.Label(row, text="   (the Ace of spades cursor comes at %d days)" % self.unlock_day("skin_ace"), fg="#888888").pack(side="left")
            return
        values = ["Normal pointer"] + names
        keys = [""] + ids
        now = str(system.get_setting(cursor_skins.SETTING, "") or "")
        var = tk.StringVar(value=values[keys.index(now)] if now in keys else values[0])
        combo = ttk.Combobox(row, textvariable=var, values=values, state="readonly", width=22)
        combo.pack(side="left", padx=8)

        def chosen(_e=None):
            hub = self.tool.hub()
            if hub is not None:
                hub.set_cursor_skin(keys[values.index(var.get())])

        combo.bind("<<ComboboxSelected>>", chosen)
        if len(de.REWARD_SKINS) > len(reward_ids):
            tk.Label(more, text="More skins at %s days in a row." % " and ".join(str(self.unlock_day(rid)) for rid in de.REWARD_SKINS
                                                                         if de.REWARD_SKINS[rid] not in reward_ids), fg="#888888").pack(side="left")

    def retheme(self):
        self.bar.draw()
