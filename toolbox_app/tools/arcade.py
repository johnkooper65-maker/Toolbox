"""Mini arcade: a game-select screen in the style of an old console's cartridge menu, with
retro cover art for every game: 2048, Snake, Minesweeper, Pong, Pinball, Pac-Man, Space Invaders, the Slot machine, Tic-tac-toe and the Card games."""
import math
import random
import threading
import time
import tkinter as tk
from tkinter import messagebox

from toolbox_app import arcade_audio, daily_store, dpi, theme
from toolbox_app.core import BaseTool, load_config, save_config
from toolbox_app.tools import arcade_games as ag
from toolbox_app.tools import cardgames as cg
from toolbox_app.tools import silly_apps as sa
from toolbox_app.tools import silly_games as sg

SETTINGS_KEY = "arcade"
FONT = "Courier New"
ORDER = ("2048", "snake", "mines", "pong", "pinball", "pacman", "invaders", "slots", "tictactoe", "cards")
TOP_ROW = 5                                               # cards on the first row (the rest are centred below)
MOVED_KEYS = ("mines", "pong", "slots", "ttt_mode", "ttt_level", "ttt_side")     # settings these games kept in Silly before
INFO = {"2048": ("2048", "Slide and merge the tiles. Can you make 2048?"),
        "snake": ("Snake", "Eat the apples, don't bite your tail."),
        "mines": ("Minesweeper", "Any size, any number of mines. Best times, and a game you leave is kept."),
        "pong": ("Pong", "The classic. Against the computer (three levels) or a friend."),
        "pinball": ("Pinball", "Space table: bumpers, lanes, kickers and two flippers."),
        "pacman": ("Pac-Man", "Eat every dot and keep away from the ghosts."),
        "invaders": ("Space Invaders", "Shoot the descending aliens before they land."),
        "slots": ("Slot machine", "Fake credits, five lines, a paytable. Nothing is real."),
        "tictactoe": ("Tic-tac-toe", "Against a friend or the computer, with four levels."),
        "cards": ("Card games", "Klondike, FreeCell, Spider, Pyramid, TriPeaks, Blackjack, Higher or Lower.")}
MENU_W, MENU_H = 780, 440
CARD_W, CARD_H = 136, 122
CARDS_Y, ROW_GAP = 106, 14
GOLD_COLORS = ("#ffd23a", "#fff1a8", "#ffb000", "#ffe066", "#ffcc33")      # the title of the "Golden arcade" Daily challenge reward
TITLE_COLORS = ("#ff5a5a", "#ffb03a", "#ffe94a", "#6bff6b", "#4ac8ff", "#a06bff", "#ff6bd0", "#ff5a5a", "#ffb03a", "#ffe94a", "#6bff6b")
STARS = tuple((random.Random(i * 31 + 7).randrange(MENU_W), random.Random(i * 17 + 3).randrange(MENU_H), i % 3) for i in range(60))


def card_positions():
    """(x, y) of each card's top-left corner in menu units: TOP_ROW on the first row, the rest centred on the second."""
    out = []
    gap = 16
    for i in range(len(ORDER)):
        row, col = (0, i) if i < TOP_ROW else (1, i - TOP_ROW)
        n = TOP_ROW if row == 0 else len(ORDER) - TOP_ROW
        x0 = (MENU_W - (n * CARD_W + (n - 1) * gap)) / 2
        out.append((x0 + col * (CARD_W + gap), CARDS_Y + row * (CARD_H + ROW_GAP)))
    return out


def move_selection(i, key):
    """Where the highlight goes when an arrow key is pressed."""
    n = len(ORDER)
    if key == "Left":
        return (i - 1) % n
    if key == "Right":
        return (i + 1) % n
    if key == "Up":
        return i - TOP_ROW if i >= TOP_ROW else min(i + TOP_ROW, n - 1)
    if key == "Down":
        return min(i + TOP_ROW, n - 1) if i < TOP_ROW else i - TOP_ROW
    return i


class Pix:
    """Draws squares in the menu's own units, scaled to the canvas."""

    def __init__(self, canvas, k, ox, oy):
        self.c, self.k, self.ox, self.oy = canvas, k, ox, oy

    def rect(self, x, y, w, h, fill, outline=""):
        k = self.k
        return self.c.create_rectangle(self.ox + x * k, self.oy + y * k, self.ox + (x + w) * k, self.oy + (y + h) * k, fill=fill, outline=outline)

    def text(self, x, y, s, size, fill, anchor="center", bold=True):
        return self.c.create_text(self.ox + x * self.k, self.oy + y * self.k, text=s, fill=fill, anchor=anchor,
                                  font=(FONT, -max(8, round(size * self.k * 1.333)), "bold" if bold else "normal"))

    def oval(self, cx, cy, r, fill, outline=""):
        k = self.k
        return self.c.create_oval(self.ox + (cx - r) * k, self.oy + (cy - r) * k, self.ox + (cx + r) * k, self.oy + (cy + r) * k, fill=fill, outline=outline)

    def sprite(self, x, y, rows, color, px=1.0):
        for r, row in enumerate(rows):
            for c, ch in enumerate(row):
                if ch == "X":
                    self.rect(x + c * px, y + r * px, px, px, color)

    def poly(self, pts, fill, outline=""):
        k = self.k
        flat = []
        for a, b in pts:
            flat += [self.ox + a * k, self.oy + b * k]
        return self.c.create_polygon(flat, fill=fill, outline=outline)

    def arc(self, cx, cy, r, start, extent, fill):
        k = self.k
        return self.c.create_arc(self.ox + (cx - r) * k, self.oy + (cy - r) * k, self.ox + (cx + r) * k, self.oy + (cy + r) * k,
                                 start=start, extent=extent, fill=fill, outline="", style="pieslice")


def bands(p, x, y, w, h, colors):
    n = len(colors)
    for i, col in enumerate(colors):
        p.rect(x, y + h * i / n, w, h / n + 0.6, col)


# ---------------------------------------------------------------- cover art (each fits a w x h box at x, y)
def cover_2048(p, x, y, w, h, t):
    bands(p, x, y, w, h, ("#bbada0", "#b3a597", "#bbada0"))
    cells = ((2, "#eee4da", "#776e65"), (4, "#ede0c8", "#776e65"), (128, "#edcf72", "#ffffff"), (2048, "#edc22e", "#ffffff"))
    s = 34
    for i, (v, bg, fg) in enumerate(cells):
        cx, cy = x + 12 + (i % 2) * (s + 8), y + 6 + (i // 2) * (s + 4)
        p.rect(cx, cy, s, s, bg)
        p.text(cx + s / 2, cy + s / 2, str(v), 12 if v < 100 else 9, fg)
    p.rect(x + w - 24, y + 10, 14, 4, "#776e65")
    p.rect(x + w - 24, y + 22, 10, 4, "#776e65")


def cover_snake(p, x, y, w, h, t):
    bands(p, x, y, w, h, ("#0f3d1a", "#124a20", "#0f3d1a", "#124a20"))
    path = ((2, 6), (3, 6), (4, 6), (5, 6), (5, 5), (5, 4), (6, 4), (7, 4), (8, 4), (8, 5), (8, 6), (8, 7), (7, 7))
    for i, (cx, cy) in enumerate(path):
        p.rect(x + 8 + cx * 8, y + cy * 8 - 12, 7, 7, "#7ee787" if i == len(path) - 1 else "#3fb950" if i % 2 else "#2ea043")
    ax, ay = x + 8 + 3 * 8, y + 4
    p.oval(ax + 4, ay + 5, 5, "#ff4040")
    p.rect(ax + 3, ay - 1, 2, 3, "#7ee787")


def cover_mines(p, x, y, w, h, t):
    p.rect(x, y, w, h, "#9aa0a8")
    cols, rows, cw = 5, 3, 20
    ox = x + (w - (cols * cw - 2)) / 2                      # the board sits in the middle of the picture
    oy = y + (h - (rows * cw - 2)) / 2
    for i in range(cols):
        for j in range(rows):
            cx, cy = ox + i * cw, oy + j * cw
            opened = (i, j) in ((0, 0), (1, 0), (0, 1), (1, 1), (0, 2))
            p.rect(cx, cy, cw - 2, cw - 2, "#c4c8ce" if opened else "#d3d7dc")
            if not opened:
                p.rect(cx, cy, cw - 2, 2, "#ffffff")
                p.rect(cx, cy + cw - 4, cw - 2, 2, "#6c727a")
    p.text(ox + 9, oy + 9, "1", 12, "#2f6bff")
    p.text(ox + cw + 9, oy + 9, "2", 12, "#2fa84f")
    p.text(ox + 9, oy + cw + 9, "1", 12, "#2f6bff")
    # a mine and a flag
    mx, my = ox + 3 * cw + 9, oy + 1 * cw + 9
    p.oval(mx, my, 5, "#202020")
    for dx, dy in ((-8, 0), (8, 0), (0, -8), (0, 8)):
        p.rect(mx + dx - 1, my + dy - 1, 2, 2, "#202020")
    fx, fy = ox + 4 * cw + 6, oy + 2 * cw + 3
    p.rect(fx, fy, 2, 12, "#202020")
    p.rect(fx + 2, fy, 8, 5, "#ff3b3b")


def cover_pong(p, x, y, w, h, t):
    p.rect(x, y, w, h, "#000000")
    for i in range(0, int(h), 8):
        p.rect(x + w / 2 - 1, y + i, 2, 4, "#bbbbbb")
    bounce = (math.sin(t * 2.2) + 1) / 2
    p.rect(x + 8, y + 18 + bounce * 12, 5, 24, "#ffffff")
    p.rect(x + w - 13, y + 34 - bounce * 14, 5, 24, "#ffffff")
    p.rect(x + 22 + bounce * (w - 50), y + 28 + math.sin(t * 3.3) * 12, 5, 5, "#ffffff")
    p.text(x + w / 2 - 18, y + 12, "3", 14, "#ffffff")
    p.text(x + w / 2 + 18, y + 12, "5", 14, "#ffffff")


def cover_pinball(p, x, y, w, h, t):
    bands(p, x, y, w, h, ("#1a0a3a", "#2a1060", "#1a0a3a"))
    for cx, cy in ((x + 28, y + 20), (x + w - 28, y + 20), (x + w / 2, y + 24)):
        p.oval(cx, cy, 10, "#ff3b8d", "#ffffff")
        p.oval(cx, cy, 4.5, "#ffffff" if int(t * 3) % 2 else "#8a1b4f")
    p.rect(x + 22, y + h - 14, 30, 5, "#37d9ff")
    p.rect(x + w - 52, y + h - 14, 30, 5, "#37d9ff")
    p.oval(x + w / 2 + math.sin(t * 2) * 30, y + 52 + abs(math.sin(t * 2.3)) * 10, 4.5, "#e8e8f0", "#ffffff")   # rolls below the bumpers, never through them


def cover_pacman(p, x, y, w, h, t):
    p.rect(x, y, w, h, "#000000")
    p.rect(x + 4, y + 4, w - 8, 3, "#2f5fff")
    p.rect(x + 4, y + h - 7, w - 8, 3, "#2f5fff")
    for i in range(6):
        p.rect(x + 56 + i * 9, y + h / 2 - 1, 3, 3, "#ffd9a0")
    m = abs(math.sin(t * 5)) * 38 + 4
    p.arc(x + 32, y + h / 2, 17, m / 2, 360 - m, "#ffe600")
    gx = x + 100 - ((t * 20) % 8)
    p.oval(gx, y + h / 2 - 3, 11, "#ff3030")
    p.rect(gx - 11, y + h / 2 - 3, 22, 14, "#ff3030")
    for ex in (-4, 4):
        p.oval(gx + ex, y + h / 2 - 5, 3.5, "#ffffff")
        p.oval(gx + ex - 1, y + h / 2 - 5, 1.6, "#1010ff")


def cover_invaders(p, x, y, w, h, t):
    p.rect(x, y, w, h, "#000010")
    for i in range(14):
        p.rect(x + (i * 37) % int(w), y + (i * 23) % int(h * 0.7), 1, 1, "#556")
    phase = int(t * 2) % 2
    for row, (sprite, col) in enumerate(((ag.ALIEN_A, "#f85149"), (ag.ALIEN_B, "#d29922"), (ag.ALIEN_C, "#3fb950"))):
        for c in range(4):
            p.sprite(x + 12 + c * 24 + (phase * 3), y + 6 + row * 15, sprite[phase], col, 1.5)
    p.sprite(x + w / 2 - 10, y + h - 14, ag.CANNON, "#7ee787", 1.5)
    p.rect(x + w / 2 - 1, y + h - 36, 2, 12, "#ffffff")


def cover_slots(p, x, y, w, h, t):
    bands(p, x, y, w, h, ("#3a0a12", "#5a1020", "#3a0a12"))
    p.rect(x + 10, y + 8, w - 20, h - 22, "#ffd23a")
    p.rect(x + 13, y + 11, w - 26, h - 28, "#150508")
    rw = (w - 26 - 8) / 3
    spin = int(t * 6) % 3
    faces = (("7", "#ff3b3b"), ("7", "#ff3b3b"), ("7", "#ff3b3b"))
    for i in range(3):
        rx = x + 15 + i * (rw + 2)
        p.rect(rx, y + 14, rw, h - 34, "#fff6e0")
        if (int(t * 1.2) % 4 == 3) and i == spin:
            p.text(rx + rw / 2, y + h / 2 - 6, ("?", "*", "$")[int(t * 10) % 3], 20, "#888888")
        else:
            p.text(rx + rw / 2, y + h / 2 - 6, faces[i][0], 22, faces[i][1])
    p.rect(x + 10, y + h / 2 - 7, w - 20, 2, "#37d97a")                                   # the win line
    for i in range(7):
        p.oval(x + 16 + i * (w - 32) / 6, y + h - 7, 2.2, "#ffffff" if (int(t * 4) + i) % 2 else "#ffd23a")


def cover_tictactoe(p, x, y, w, h, t):
    p.rect(x, y, w, h, "#12304a")
    s = min(w, h) - 14
    ox, oy = x + (w - s) / 2, y + (h - s) / 2
    c = s / 3
    for i in (1, 2):
        p.rect(ox + i * c - 1.5, oy, 3, s, "#e8f1ff")
        p.rect(ox, oy + i * c - 1.5, s, 3, "#e8f1ff")
    for (cx, cy) in ((0, 0), (1, 1), (2, 2)):                                             # X, X, X on the diagonal
        mx, my = ox + cx * c + c / 2, oy + cy * c + c / 2
        r = c * 0.28
        for d in (-1, 1):
            for k in range(-int(r), int(r) + 1):
                p.rect(mx + k - 1, my + d * k - 1, 2.6, 2.6, "#ff6b6b")
    for (cx, cy) in ((1, 0), (0, 2)):
        mx, my = ox + cx * c + c / 2, oy + cy * c + c / 2
        p.oval(mx, my, c * 0.3, "#4ac8ff")
        p.oval(mx, my, c * 0.19, "#12304a")
    if int(t * 2) % 2 == 0:
        p.rect(ox + 2, oy + 2, 1, 1, "#12304a")


def cover_cards(p, x, y, w, h, t):
    """Three fanned cards on the green table."""
    from toolbox_app.tools.cardart import GLYPHS
    bands(p, x, y, w, h, ("#0d4a2b", "#0f5532", "#0d4a2b", "#0f5532"))

    def glyph(cx, cy, r, suit, col):
        for shape in GLYPHS[suit]:
            p.poly([(cx + a * r, cy + b * r) for a, b in shape], col)

    def card(cx, cy, rank, suit):
        col = "#c62828" if suit in (1, 3) else "#1b1b1b"
        p.rect(cx, cy, 34, 46, "#f6f4ea", "#2a2a2a")
        p.text(cx + 8, cy + 9, rank, 9, col)
        glyph(cx + 17, cy + 29, 9, suit, col)
    mid = x + w / 2
    bob = math.sin(t * 2) * 1.5
    card(mid - 46, y + 22 + bob, "10", 2)
    card(mid + 12, y + 22 - bob, "A", 0)
    card(mid - 17, y + 12, "Q", 1)
    glyph(x + 14, y + h - 10, 5, 0, "#2a8a55")
    glyph(x + w - 14, y + h - 10, 5, 1, "#2a8a55")


COVERS = {"2048": cover_2048, "snake": cover_snake, "mines": cover_mines, "pong": cover_pong, "pinball": cover_pinball,
          "pacman": cover_pacman, "invaders": cover_invaders, "slots": cover_slots, "tictactoe": cover_tictactoe, "cards": cover_cards}


class ArcadeTool(BaseTool):
    TITLE = "Mini arcade"
    KONAMI = True                                             # the cheat code only works while this tool is open (secrets_hub)

    pal = None
    fast = False                                              # tests: no waiting

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        for key in MOVED_KEYS:                                # these games used to live in Silly: keep their settings, best times and credits
            if key not in self.cfg:
                old = load_config().get("silly", {})
                if isinstance(old, dict) and key in old:
                    self.cfg[key] = dict(old[key]) if isinstance(old[key], dict) else old[key]
        vol = self.cfg.get("volume")
        self.volume = vol if isinstance(vol, (int, float)) and 0 <= vol <= 100 else arcade_audio.DEFAULT_VOLUME
        arcade_audio.set_volume(self.volume)
        threading.Thread(target=arcade_audio.warm, daemon=True).start()          # decode the sounds now, not in the middle of a game
        self.app = None
        self.app_key = None
        self.sel = 0
        self.t0 = time.perf_counter()
        self.menu_job = None
        self.menu = None
        self.gold = False                                    # the "Golden arcade" reward (looked up whenever the game list is shown)
        self.stage = tk.Frame(self.body)
        self.stage.pack(fill="both", expand=True)
        self.header = tk.Frame(self.stage)
        self.header.pack(fill="x", padx=10, pady=(8, 0))
        self.back_btn = tk.Button(self.header, text="← All the games", command=self.show_menu)
        self.content = tk.Frame(self.stage)
        self.content.pack(fill="both", expand=True, padx=10, pady=6)
        self.show_menu()

    def tip_steps(self):
        """Extra tips for the first-open tour."""
        return [(self.content, "Pick a game with the arrow keys and Enter, or click a cover. Inside a game, \u201cAll the games\u201d brings you back here.")]

    # ------------------------------------------------------------ saving
    def save(self):
        try:
            save_config({SETTINGS_KEY: dict(self.cfg)})
        except Exception:                                      # noqa: BLE001
            pass

    # ------------------------------------------------------------ theme
    def palette(self):
        return self.pal or theme.PALETTES["dark"]

    def theme_it(self, widget=None):
        try:
            theme.apply_theme_tree(widget or self.content, self.palette())
        except tk.TclError:
            pass

    def apply_theme_extras(self, pal):
        self.pal = pal
        if self.app is not None:
            try:
                self.app.retheme()
            except tk.TclError:
                pass

    # ------------------------------------------------------------ the game-select screen
    def clear_content(self):
        if self.menu_job is not None:
            try:
                self.after_cancel(self.menu_job)
            except tk.TclError:
                pass
            self.menu_job = None
        if self.app is not None:
            try:
                self.app.close()
            except Exception:                                  # noqa: BLE001
                pass
            self.app = None
            self.app_key = None
        self.menu = None
        for w in self.content.winfo_children():
            try:
                w.destroy()
            except tk.TclError:
                pass

    def show_menu(self):
        self.gold = daily_store.arcade_gold_on()
        self.clear_content()
        self.back_btn.pack_forget()
        self.save()
        bar = tk.Frame(self.content)                                  # the volume slider, under the picture (all the games use it)
        bar.pack(side="bottom", fill="x", pady=(6, 0))
        tk.Label(bar, text="Volume").pack(side="left", padx=(8, 6))
        self.vol_scale = tk.Scale(bar, from_=0, to=100, orient="horizontal", showvalue=False, length=dpi.px(220), command=self.set_volume)
        self.vol_scale.set(int(self.volume))
        self.vol_scale.pack(side="left")
        self.vol_label = tk.Label(bar, text=f"{int(self.volume)}%", width=5, anchor="w")
        self.vol_label.pack(side="left", padx=6)
        self.vol_scale.bind("<ButtonRelease-1>", self.volume_released)
        self.fix_btn = tk.Button(bar, text="Fix sound", command=self.fix_sound)             # re-writes the sounds as files and plays a test
        self.fix_btn.pack(side="left", padx=(10, 6))
        self.fix_label = tk.Label(bar, text="", anchor="w", wraplength=dpi.px(360), justify="left")
        self.fix_label.pack(side="left", fill="x", expand=True)
        self.vol_bar = bar
        self.theme_it(bar)
        c = tk.Canvas(self.content, width=dpi.px(MENU_W), height=dpi.px(MENU_H), bg="#0b0f3a", highlightthickness=0, takefocus=1)
        c._own_bg = True
        c.pack(fill="both", expand=True)
        self.menu = c
        c.bind("<KeyPress>", self.menu_key)
        c.bind("<Motion>", self.menu_motion)
        c.bind("<Button-1>", self.menu_click)
        c.bind("<Configure>", lambda e: self.draw_menu())
        c.focus_set()
        self.draw_menu()
        self.tick_menu()

    def set_volume(self, value):
        try:
            v = int(float(value))
        except (TypeError, ValueError):
            return
        self.volume = v
        arcade_audio.set_volume(v)
        self.cfg["volume"] = v
        try:
            self.vol_label.config(text=f"{v}%")
        except (tk.TclError, AttributeError):
            pass

    def fix_sound(self):
        ok, text = arcade_audio.repair()
        try:
            self.fix_label.config(text=text)
        except (tk.TclError, AttributeError):
            pass
        return ok

    def volume_released(self, _e=None):
        self.save()
        arcade_audio.play("menu_pick")                                 # so you hear how loud it is
        if self.menu is not None:
            self.menu.focus_set()

    def tick_menu(self):
        self.menu_job = None
        if not self.alive or self.menu is None:
            return
        self.draw_menu()
        self.menu_job = self.after(40, self.tick_menu)

    def layout(self):
        c = self.menu
        w, h = max(80, c.winfo_width()), max(60, c.winfo_height())
        k = min(w / MENU_W, h / MENU_H)
        return k, (w - MENU_W * k) / 2, (h - MENU_H * k) / 2

    def draw_menu(self):
        c = self.menu
        if c is None:
            return
        try:
            k, ox, oy = self.layout()
            t = time.perf_counter() - self.t0
            c.delete("all")
            w, h = max(80, c.winfo_width()), max(60, c.winfo_height())
            c.create_rectangle(0, 0, w, h, fill="#070a28", outline="")
            p = Pix(c, k, ox, oy)
            for band in range(14):                                        # a sky of stripes, like an old title screen
                p.rect(0, band * MENU_H / 14, MENU_W, MENU_H / 14 + 1, ("#0b0f3a", "#0d1347", "#101657", "#131a66")[band * 4 // 14])
            for (sx, sy, sz) in STARS:
                if int(t * 2 + sx) % 3 != sz:
                    p.rect(sx, sy, 2, 2, "#c8d0ff" if sz else "#ffffff")
            # the title
            title = "MINI ARCADE"
            step = 24                                                     # a letter is about 18 wide: leave a gap between them
            for i, ch in enumerate(title):
                x = MENU_W / 2 - len(title) * step / 2 + i * step + step / 2
                y = 36 + math.sin(t * 3 + i * 0.5) * 3
                p.text(x + 2, y + 2, ch, 22, "#000000")
                p.text(x, y, ch, 22, GOLD_COLORS[(i + int(t * 4)) % len(GOLD_COLORS)] if self.gold else TITLE_COLORS[i % len(TITLE_COLORS)])
            if int(t * 2) % 2 == 0:
                p.text(MENU_W / 2, 78, "SELECT A GAME", 10, "#ffffff")
            # the cards
            for i, (gid, (x, y)) in enumerate(zip(ORDER, card_positions())):
                on = i == self.sel
                dy = -abs(math.sin(t * 5)) * 4 if on else 0
                y += dy
                p.rect(x - 4, y - 4, CARD_W + 8, CARD_H + 8, "#ffd23a" if on else "#2a2f6e")
                p.rect(x - 2, y - 2, CARD_W + 4, CARD_H + 4, "#000000")
                COVERS[gid](p, x + 4, y + 4, CARD_W - 8, CARD_H - 38, t)
                p.rect(x + 4, y + CARD_H - 30, CARD_W - 8, 24, "#e6e6f0" if on else "#9aa0c8")
                p.text(x + CARD_W / 2, y + CARD_H - 18, INFO[gid][0].upper(), min(11, 112 / (len(INFO[gid][0]) * 0.8)), "#101030")
                if on:                                                    # the little pointer
                    px = x + CARD_W / 2
                    for r in range(4):
                        p.rect(px - 8 + r * 2, y - 14 + r * 3 + dy / 2, 16 - r * 4, 3, "#ffd23a")
            # the bottom line
            gid = ORDER[self.sel]
            p.rect(30, 398, MENU_W - 60, 32, "#000000", "#ffd23a")
            best = (self.cfg.get("best") or {}).get(gid)
            line = INFO[gid][1] + (f"   HI {best}" if best else "")
            p.text(MENU_W / 2, 414, line[:80], 9, "#ffffff")
            p.text(MENU_W / 2, 386, "ARROWS: CHOOSE   ENTER: PLAY", 8, "#8f98e8")
        except tk.TclError:
            pass

    def hit(self, x, y):
        """Which card is at this canvas pixel (None when none)."""
        k, ox, oy = self.layout()
        mx, my = (x - ox) / k, (y - oy) / k
        for i, (cx, cy) in enumerate(card_positions()):
            if cx <= mx <= cx + CARD_W and cy - 6 <= my <= cy + CARD_H:
                return i
        return None

    def menu_motion(self, e):
        i = self.hit(e.x, e.y)
        if i is not None and i != self.sel:
            self.sel = i
            arcade_audio.play("menu_move")

    def menu_click(self, e):
        self.menu.focus_set()
        i = self.hit(e.x, e.y)
        if i is not None:
            self.sel = i
            self.open_game(ORDER[i])

    def menu_key(self, e):
        if e.keysym in ("Left", "Right", "Up", "Down"):
            now = move_selection(self.sel, e.keysym)
            if now != self.sel:
                arcade_audio.play("menu_move")
            self.sel = now
        elif e.keysym in ("Return", "space", "KP_Enter"):
            if self.code_in_progress(e.keysym):
                return
            self.open_game(ORDER[self.sel])

    # ------------------------------------------------------------ the cheat buttons (the cheat code, typed in here)
    def launcher(self):
        return getattr(self.winfo_toplevel(), "toolbox_launcher", None)

    def hub(self):
        return getattr(self.launcher(), "secrets", None)

    def code_in_progress(self, keysym):
        """The Enter that ends the cheat code must not start a game."""
        try:
            return bool(self.hub().konami.is_next(keysym))
        except Exception:                                    # noqa: BLE001
            return False

    def cheats_on(self):
        from toolbox_app import system
        return bool(system.get_setting("secret_arcade_cheats", False))

    def cheats_changed(self):
        """The cheat code was typed: the game that is open gets its cheat button now."""
        if self.app is not None:
            self.install_cheat(self.app)

    def install_cheat(self, app):
        if not self.cheats_on() or getattr(self, "daily_ctx", None):             # (a daily challenge is played without cheats)
            return
        try:
            app.install_cheat()
        except Exception:                                    # noqa: BLE001
            pass

    # ------------------------------------------------------------ leaving a board that is not kept
    def ask_unsaved(self, what="leave"):
        """A daily challenge board is never saved. True when the person is fine with losing it."""
        if what == "restart":
            title, text = "Restart this board?", ("Restart this daily challenge board?\n\nYour moves so far are not saved: "
                                                   "you start again from the beginning.")
        else:
            title, text = "Leave this board?", ("Leave this daily challenge board?\n\nIt is not saved. If you leave now you will "
                                                 "have to start it again from the beginning.")
        try:
            return bool(self.confirm_unsaved(title, text, self))
        except tk.TclError:
            return True

    confirm_unsaved = staticmethod(lambda title, text, parent: messagebox.askyesno(
        title, text, parent=parent, icon="warning", default="no"))

    def unsaved_board(self):
        app = self.app
        return bool(app is not None and getattr(app, "daily_has_progress", None) and app.daily_has_progress())

    def leave_board(self, go):
        """A back button was pressed: warn first when a daily board in progress would be lost."""
        if self.unsaved_board() and not self.ask_unsaved("leave"):
            return False
        go()
        return True

    # ------------------------------------------------------------ playing
    def open_game(self, gid, daily=None):
        arcade_audio.play("menu_pick")
        cls = ag.GAMES.get(gid) or cg.CARD_GAMES.get(gid) or {"mines": sg.MinesApp, "pong": sg.PongApp, "slots": sa.SlotsApp, "tictactoe": sa.TicTacToeApp}.get(gid)
        if cls is None:
            return False
        self.clear_content()
        self.daily_ctx = daily                                  # a daily challenge: which deal to play (card_games reads it when the game is built)
        parent = getattr(cls, "PARENT", None)                  # a card game goes back to the Card games screen, the rest to the game list
        if daily:
            self.back_btn.config(text="\u2190 Daily challenge", command=lambda: self.leave_board(lambda: self.open_game("daily")))
        elif parent:
            self.back_btn.config(text="\u2190 All card games", command=lambda: self.leave_board(lambda: self.open_game(parent)))
        else:
            self.back_btn.config(text="\u2190 All the games", command=lambda: self.leave_board(self.show_menu))
        self.back_btn.pack(side="left")
        self.app = cls(self, self.content)
        self.app_key = gid
        self.app.frame.pack(fill="both", expand=True)
        self.theme_it()
        self.app.retheme()
        self.install_cheat(self.app)
        return True

    def _shutdown(self):
        if self.menu_job is not None:
            try:
                self.after_cancel(self.menu_job)
            except tk.TclError:
                pass
            self.menu_job = None
        if self.app is not None:
            try:
                self.app.close()
            except Exception:                                  # noqa: BLE001
                pass
            self.app = None
        self.save()

    def go_back(self):
        if self.unsaved_board() and not self.ask_unsaved("leave"):
            return                                           # stay on the board
        self._shutdown()
        super().go_back()

    def destroy(self):
        self._shutdown()
        super().destroy()
