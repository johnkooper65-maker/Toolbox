"""The Slot machine (in the Mini arcade): a dark little room, a red cabinet with a 3x3 grid like a modern roguelike slot machine
(rows, columns and diagonals all win), a lever you pull, reels that blur, stop one by one with a thunk and a bounce, glowing
winning patterns, a shower of coins, and fireworks for the big ones. Only pretend credits. The rules are in toolbox_app/silly_more.py."""
import math
import random
import time
import tkinter as tk

from toolbox_app import access, arcade_audio, dpi
from toolbox_app import silly_more as sm
from toolbox_app import slots_meta as meta
from toolbox_app import slots_unlocks
from toolbox_app import slots_garden as sg
from toolbox_app import slots_fish as sf
from toolbox_app import slots_upgrades as su
from toolbox_app.silly_base import App
from toolbox_app.tools import slots_dialogs, slots_fx

W, H = 784, 520                                            # the machine is drawn in these units and scaled to the window
CELL = 94
GX, GY = 177, 150                                          # top-left of the 3x3 grid
BODY = (130, 22, 506, 494)
PANEL = "#12070a"                                          # the dark panel above and below the grid (symbols are covered with it)
GOLD, GOLD_D, GOLD_L = "#e8b93a", "#8a6614", "#ffe48a"
LEVER = (534, 262)                                         # where the lever turns
LEVER_LEN = 104
SYMBOL_NAMES = {"cherry": "Cherry", "lemon": "Lemon", "orange": "Orange", "clover": "Clover", "bell": "Bell", "bar": "BAR",
                "seven": "Seven", "diamond": "Diamond", "star": "Star", "horseshoe": "Horseshoe", "heart": "Heart", "crown": "Crown",
                "ruby": "Ruby", "comet": "Comet"}
SYMBOL_COLOR = {"cherry": "#d62828", "lemon": "#ffe14d", "orange": "#ff8c1a", "clover": "#2fbf4a", "bell": "#f5c542",
                "bar": "#2a2a2a", "seven": "#ff2a2a", "diamond": "#59d8ff", "star": "#ffd23a", "horseshoe": "#c8d0da", "heart": "#ff4a6a",
                "crown": "#ffc83a", "ruby": "#e0245e", "comet": "#9ac8ff"}
PATTERN_COLORS = ("#ffd23f", "#ff6b6b", "#4aa3ff", "#7bd88f", "#c78bff", "#ff9a3c", "#5ee8ff", "#ff7ad9", "#b8e04a", "#ff8a8a", "#6aa0ff", "#e0c060")
GRID_BOX = (158.0, 150.0, 478.0, 432.0)                     # the most the grid may fill (x0, y0, x1, y1): the cells shrink on a bigger grid
POSTER_BOX = (10, 100, 120, 440)                            # the poster with the patterns (it can be folded away)
FONT = "Segoe UI"
MONO = "Courier New"


def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Pen:
    """Draws in the machine's own units on a Tk canvas: (x, y) are units, k scales them, (ox, oy) is where the units start."""

    def __init__(self, canvas, k=1.0, ox=0.0, oy=0.0, tag=""):
        self.c, self.k, self.ox, self.oy, self.tag = canvas, k, ox, oy, tag

    def _p(self, x, y):
        return self.ox + x * self.k, self.oy + y * self.k

    def _flat(self, pts):
        out = []
        for x, y in pts:
            out += self._p(x, y)
        return out

    def rect(self, x0, y0, x1, y1, fill="", outline="", width=1, stipple=""):
        a, b = self._p(x0, y0), self._p(x1, y1)
        kw = {"stipple": stipple} if stipple else {}
        return self.c.create_rectangle(a[0], a[1], b[0], b[1], fill=fill, outline=outline, width=max(1, width * self.k) if outline else 0,
                                       tags=self.tag, **kw)

    def oval(self, x0, y0, x1, y1, fill="", outline="", width=1, stipple=""):
        a, b = self._p(x0, y0), self._p(x1, y1)
        kw = {"stipple": stipple} if stipple else {}
        return self.c.create_oval(a[0], a[1], b[0], b[1], fill=fill, outline=outline, width=max(1, width * self.k) if outline else 0,
                                  tags=self.tag, **kw)

    def circle(self, x, y, r, fill="", outline="", width=1, stipple=""):
        return self.oval(x - r, y - r, x + r, y + r, fill, outline, width, stipple)

    def poly(self, pts, fill="", outline="", width=1, smooth=False, stipple=""):
        kw = {"stipple": stipple} if stipple else {}
        return self.c.create_polygon(self._flat(pts), fill=fill, outline=outline, width=max(1, width * self.k) if outline else 0,
                                     smooth=smooth, tags=self.tag, **kw)

    def line(self, pts, fill="#ffffff", width=1, smooth=False, cap="round", dash=None):
        kw = {"dash": dash} if dash else {}
        return self.c.create_line(self._flat(pts), fill=fill, width=max(1, width * self.k), smooth=smooth, capstyle=cap,
                                  joinstyle="round", tags=self.tag, **kw)

    def text(self, x, y, s, size, fill="#ffffff", font=FONT, anchor="center", bold=True):
        px, py = self._p(x, y)
        return self.c.create_text(px, py, text=s, fill=fill, anchor=anchor, tags=self.tag,
                                  font=(font, -max(6, int(round(size * self.k))), "bold" if bold else "normal"))


# ------------------------------------------------------------------------------------------------ the symbols
def draw_symbol(p, name, cx, cy, s, t=0.0):
    """One symbol centred at (cx, cy) in a cell of size s. Everything is drawn with shapes, so it is the same on every PC."""
    def X(v):
        return cx + v * s

    def Y(v):
        return cy + v * s

    def pt(a, b):
        return (X(a), Y(b))

    if name == "cherry":
        p.line([pt(-.17, .12), pt(-.1, -.2), pt(.06, -.34)], "#3f8a26", s * .035, smooth=True)
        p.line([pt(.2, .18), pt(.16, -.15), pt(.06, -.34)], "#3f8a26", s * .035, smooth=True)
        p.poly([pt(.06, -.34), pt(.22, -.4), pt(.32, -.3), pt(.16, -.24)], "#5cc238", "#2f6e1a", s * .02)
        for ex, ey in ((-.2, .2), (.2, .24)):
            p.circle(X(ex), Y(ey), s * .17, "#7a0f0f")
            p.circle(X(ex), Y(ey) - s * .01, s * .16, "#d62828")
            p.circle(X(ex) + s * .03, Y(ey) + s * .03, s * .11, "#e83a3a")
            p.oval(X(ex) - s * .1, Y(ey) - s * .11, X(ex) - s * .02, Y(ey) - s * .05, "#ffb0b0")
    elif name == "lemon":
        body = [pt(-.4, 0), pt(-.3, -.12), pt(-.14, -.2), pt(.14, -.2), pt(.3, -.12), pt(.4, 0), pt(.3, .12), pt(.14, .2), pt(-.14, .2), pt(-.3, .12)]
        p.poly(body, "#b39a00", "#7a6a00", s * .02, smooth=True)
        p.poly([pt(a * .97, b * .9) for a, b in ((-.4, 0), (-.3, -.12), (-.14, -.2), (.14, -.2), (.3, -.12), (.4, 0), (.3, .1), (.14, .18), (-.14, .18), (-.3, .1))],
               "#ffe94d", "", 1, smooth=True)
        p.oval(X(-.24), Y(-.13), X(.0), Y(-.04), "#fff7a8")
        p.poly([pt(.34, -.1), pt(.5, -.24), pt(.42, -.06)], "#5cc238", "#2f6e1a", s * .015)
    elif name == "orange":
        p.circle(X(0), Y(.04), s * .34, "#a85200")
        p.circle(X(0), Y(.02), s * .33, "#ff8c1a")
        p.circle(X(.04), Y(.06), s * .26, "#ffa23a")
        p.oval(X(-.22), Y(-.2), X(-.04), Y(-.08), "#ffd9a0")
        for dx, dy in ((-.12, .1), (.1, .0), (.0, .2), (.16, .18), (-.04, -.06)):
            p.circle(X(dx), Y(dy), s * .012, "#c26400")
        p.poly([pt(0, -.3), pt(.16, -.42), pt(.26, -.32), pt(.1, -.24)], "#5cc238", "#2f6e1a", s * .015)
        p.line([pt(0, -.32), pt(0, -.24)], "#5a3a10", s * .03)
    elif name == "clover":
        p.line([pt(0, .06), pt(.04, .3), pt(.16, .4)], "#1f7a30", s * .05, smooth=True)
        for ang in (45, 135, 225, 315):
            a = math.radians(ang)
            ux, uy = math.cos(a), math.sin(a)
            vx, vy = -uy, ux
            cxl, cyl = ux * .17, uy * .17 - .04
            for sg in (-1, 1):
                p.circle(X(cxl + vx * sg * .09), Y(cyl + vy * sg * .09), s * .12, "#1f9a3a")
            p.poly([pt(cxl + vx * .2, cyl + vy * .2), pt(cxl - vx * .2, cyl - vy * .2), pt(ux * .02, uy * .02 - .04)], "#1f9a3a")
            for sg in (-1, 1):
                p.circle(X(cxl + vx * sg * .09 - ux * .01), Y(cyl + vy * sg * .09 - uy * .01), s * .1, "#3bd45c")
            p.line([pt(ux * .03, uy * .03 - .04), pt(ux * .26, uy * .26 - .04)], "#157a2c", s * .012)
        p.circle(X(0), Y(-.04), s * .035, "#a8ffb8")
    elif name == "bell":
        p.poly([pt(-.1, -.3), pt(.1, -.3), pt(.2, -.18), pt(.26, .1), pt(.34, .2), pt(-.34, .2), pt(-.26, .1), pt(-.2, -.18)],
               "#9a7400", "#6a4e00", s * .02, smooth=True)
        p.poly([pt(-.08, -.28), pt(.08, -.28), pt(.16, -.17), pt(.21, .1), pt(.28, .17), pt(-.28, .17), pt(-.21, .1), pt(-.16, -.17)],
               "#f5c542", "", 1, smooth=True)
        p.poly([pt(-.1, -.24), pt(-.04, -.24), pt(-.1, .1), pt(-.17, .12)], "#fff0a0")
        p.line([pt(-.34, .2), pt(.34, .2)], "#9a7400", s * .035)
        p.circle(X(0), Y(.27), s * .06, "#6a4e00")
        p.circle(X(0), Y(-.33), s * .035, "#6a4e00")
    elif name == "bar":
        p.rect(X(-.4), Y(-.2), X(.4), Y(.2), "#111111", GOLD, s * .03)
        p.rect(X(-.36), Y(-.16), X(.36), Y(-.1), "#3a3a3a")
        p.rect(X(-.36), Y(.1), X(.36), Y(.16), "#3a3a3a")
        p.text(X(0) + 1, Y(0) + 1, "BAR", s * .26, "#000000")
        p.text(X(0), Y(0), "BAR", s * .26, "#fff3c0")
    elif name == "seven":
        shape = [(-.28, -.36), (.32, -.36), (.32, -.22), (.02, .38), (-.17, .38), (.1, -.2), (-.28, -.2)]
        p.poly([pt(a + .025, b + .025) for a, b in shape], "#3a0000")
        p.poly([pt(a, b) for a, b in shape], "#ff2a2a", "#7a0000", s * .03)
        p.poly([pt(-.25, -.33), pt(.29, -.33), pt(.29, -.29), pt(-.25, -.29)], "#ff9a9a")
        p.line([pt(.2, -.2), pt(-.0, .2)], "#ff7070", s * .03)
    elif name == "star":
        pts, inner = [], []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = .42 if i % 2 == 0 else .18
            pts.append(pt(math.cos(a) * r, math.sin(a) * r + .02))
        p.poly(pts, "#ffd23a", "#8a6614", s * .03)
        p.poly([pt(0, -.38), pt(.08, -.1), pt(-.08, -.1)], "#fff3a0")
        p.line([pt(-.12, -.04), pt(-.34, -.1)], "#fff3a0", s * .02)
        p.circle(X(0), Y(.02), s * .035, "#fff8d0")
    elif name == "horseshoe":
        arc = []
        for i in range(21):
            a = math.pi * (0.0 + i / 20.0)
            arc.append(pt(math.cos(a) * .27, math.sin(a) * .29 - .0))
        arc = [pt(-.27, -.32)] + [pt(-.27, -.1)] + arc[::-1][:0] + [pt(math.cos(math.pi * (1 - i / 20.0)) * .27, math.sin(math.pi * (1 - i / 20.0)) * .3) for i in range(21)] + [pt(.27, -.1), pt(.27, -.32)]
        p.line(arc, "#3a4250", s * .2, smooth=True)
        p.line(arc, "#c8d0da", s * .15, smooth=True)
        p.line(arc, "#f2f6fa", s * .04, smooth=True)
        for ang in (-.2, .0, .2):
            p.circle(X(-.27 + ang * .02), Y(-.22 + ang * .3 + .1), s * .018, "#3a4250")
            p.circle(X(.27 - ang * .02), Y(-.22 + ang * .3 + .1), s * .018, "#3a4250")
    elif name == "heart":
        p.circle(X(-.16), Y(-.12), s * .2, "#8a1030")
        p.circle(X(.16), Y(-.12), s * .2, "#8a1030")
        p.poly([pt(-.36, -.04), pt(.36, -.04), pt(0, .38)], "#8a1030")
        p.circle(X(-.16), Y(-.13), s * .18, "#ff4a6a")
        p.circle(X(.16), Y(-.13), s * .18, "#ff4a6a")
        p.poly([pt(-.33, -.06), pt(.33, -.06), pt(0, .34)], "#ff4a6a")
        p.oval(X(-.27), Y(-.25), X(-.1), Y(-.15), "#ffc0cc")
    elif name == "crown":
        p.poly([pt(-.38, .22), pt(-.4, -.2), pt(-.2, -.02), pt(0, -.3), pt(.2, -.02), pt(.4, -.2), pt(.38, .22)], "#8a6614")
        p.poly([pt(-.35, .2), pt(-.37, -.14), pt(-.19, .02), pt(0, -.25), pt(.19, .02), pt(.37, -.14), pt(.35, .2)], "#ffc83a")
        p.rect(X(-.38), Y(.16), X(.38), Y(.28), "#8a6614", "", 1)
        p.rect(X(-.35), Y(.17), X(.35), Y(.25), "#ffd86b")
        for dx, col in ((-.37, "#59d8ff"), (0, "#ff4a6a"), (.37, "#7bd88f")):
            p.circle(X(dx), Y(-.2 if dx else -.3), s * .045, col)
        p.circle(X(-.16), Y(.21), s * .03, "#ff4a6a")
        p.circle(X(.16), Y(.21), s * .03, "#59d8ff")
        p.line([pt(-.3, .02), pt(-.2, .1)], "#fff3b0", s * .02)
    elif name == "ruby":
        p.poly([pt(-.2, -.34), pt(.2, -.34), pt(.4, -.04), pt(0, .38), pt(-.4, -.04)], "#e0245e", "#6a0a2a", s * .025)
        p.poly([pt(-.2, -.34), pt(.2, -.34), pt(.12, -.04), pt(-.12, -.04)], "#ff7a9a")
        p.poly([pt(-.4, -.04), pt(-.12, -.04), pt(0, .38)], "#b0124a")
        p.poly([pt(.4, -.04), pt(.12, -.04), pt(0, .38)], "#c8184f")
        p.line([pt(-.4, -.04), pt(.4, -.04)], "#ffb0c4", s * .012)
        tw = .5 + .5 * math.sin(t * 4 + 1)
        r = .05 + .06 * tw
        p.line([pt(-.22 - r, -.22), pt(-.22 + r, -.22)], "#ffffff", s * .02)
        p.line([pt(-.22, -.22 - r), pt(-.22, -.22 + r)], "#ffffff", s * .02)
    elif name == "comet":
        p.poly([pt(-.42, .4), pt(.06, -.12), pt(.14, -.04)], "#4a78d0")
        p.poly([pt(-.3, .42), pt(.1, -.08), pt(.2, .02)], "#8ab8ff")
        p.poly([pt(-.18, .4), pt(.14, -.04), pt(.24, .06)], "#d0e4ff")
        p.circle(X(.2), Y(-.14), s * .21, "#3a58a0")
        p.circle(X(.2), Y(-.15), s * .19, "#bcd8ff")
        p.circle(X(.17), Y(-.18), s * .11, "#ffffff")
        for dx, dy in ((.38, -.36), (-.3, -.2), (.4, .2)):
            tw = .5 + .5 * math.sin(t * 5 + dx * 9)
            p.circle(X(dx), Y(dy), s * (.02 + .02 * tw), "#ffffff")
    elif name == "diamond":
        top, mid, bot = -.34, -.1, .36
        p.poly([pt(-.22, top), pt(.22, top), pt(.38, mid), pt(0, bot), pt(-.38, mid)], "#59d8ff", "#0b6b8f", s * .025)
        p.poly([pt(-.22, top), pt(.22, top), pt(.14, mid), pt(-.14, mid)], "#b8f0ff")
        p.poly([pt(-.38, mid), pt(-.14, mid), pt(0, bot)], "#2fa8d8")
        p.poly([pt(.38, mid), pt(.14, mid), pt(0, bot)], "#3fbfea")
        p.line([pt(-.38, mid), pt(.38, mid)], "#d9f6ff", s * .012)
        tw = .5 + .5 * math.sin(t * 5)
        r = s * (.05 + .05 * tw)
        p.line([pt(-.2, -.22), pt(-.2 + r / s, -.22)], "#ffffff", s * .02)
        p.line([pt(-.2 - r / s, -.22), pt(-.2, -.22)], "#ffffff", s * .02)
        p.line([pt(-.2, -.22 - r / s), pt(-.2, -.22 + r / s)], "#ffffff", s * .02)


short_number = su.short_number


# ------------------------------------------------------------------------------------------------ the app
class SlotsApp(App):
    """A pretend slot machine: fake credits, a 3x3 grid with eight patterns, a lever and a lot of coins."""
    FRAME = 16
    BOUNCE_S = 0.28                                       # how long a reel bounces after it stopped
    BIG_X, JACKPOT_X = 12, 60                             # a win of this many times the bet is a big win / a jackpot

    LETTERS = {"cherry": "Ch", "lemon": "Le", "orange": "Or", "clover": "Cl", "bell": "Be", "bar": "Ba", "seven": "7", "diamond": "Di",
               "star": "St", "horseshoe": "Ho", "heart": "He", "crown": "Cr", "ruby": "Ru", "comet": "Co"}
    PHONE = (596, 424)                                  # where the phone rests on the machine (machine units)

    def calm(self):
        """Less movement: the Toolbox's own setting, or the calm mode of the slot machine settings."""
        return bool(access.reduce_motion() or self.settings["calm"])

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.machine = sm.SlotMachine()
        saved = tool.cfg.get("slots")
        self.settings = slots_dialogs.clean_settings(saved.get("settings") if isinstance(saved, dict) else None)
        self.machine.load(saved)
        self.machine.auto_repay = self.settings["autorepay"]
        self.loan_dialog = None
        self.settings_dialog = None
        self.phone_t = 0.0                                # 0 = off the machine, 1 = on it
        self.phone_ring = 0.0
        self.phone_beep = 0.0
        self.over_btn = None
        self.shop = None
        self.auto_lever = bool(isinstance(saved, dict) and saved.get("auto_lever"))
        self.auto_buyer = bool(isinstance(saved, dict) and saved.get("auto_buyer"))
        self._play_t = time.perf_counter()
        self._idle_t = time.perf_counter()                 # (the generators earn from the moment the machine is opened, not only after the first spin)
        self._last_auto = time.perf_counter()
        self._last_buy = time.perf_counter()
        self.rng = random.Random()
        self.spinning = False
        self.shown_credits = self.machine.credits
        self.disp_credits = float(self.machine.credits)
        self.disp_win = 0.0
        self.offsets = [float(p) for p in self.machine.positions]
        self.anim = None
        self.result = None
        self.win_cells = set()
        self.win_lines = []
        self.win_runs = {}
        self.flash = 0
        self.stopped = [True] * sm.MAX_COLS
        self.t_stop = [0.0] * sm.MAX_COLS
        self.poster_open = not (isinstance(saved, dict) and saved.get("ui_poster") is False)     # the poster with the patterns (it can be folded away)
        self.coins, self.sparks, self.popups = [], [], []
        self.lever_t = None
        self.shake = 0.0
        self.shake_off = (0.0, 0.0)
        self.big = 0.0                                    # seconds left of the big-win show
        self.big_kind = ""
        self.big_t0 = 0.0
        self.win_t0 = 0.0
        self.t_start = time.perf_counter()
        self.tray = 0                                     # how many coins lie in the tray
        self.job = None
        self._geom = None
        self.toasts = []                                  # banners on the machine: [{"text", "col", "t0"}]
        self._orb_t = 0.0
        self.fin_canvas = None
        self.finale = None
        # ---- layout: machine on the left, the paytable card on the right
        main = tk.Frame(self.frame)
        main.pack(fill="both", expand=True)
        left = tk.Frame(main)
        left.pack(side="left", fill="both", expand=True, padx=(4, 8), pady=4)
        self.info = tk.Label(left, text="")                # (the numbers are drawn on the machine; this keeps them as text too)
        self.canvas = tk.Canvas(left, width=dpi.px(W * 0.8), height=dpi.px(H * 0.8), bg="#030805", highlightthickness=0, takefocus=1)
        self.canvas._own_bg = True
        self.canvas.pack(fill="both", expand=True)
        self.reels = tk.Canvas(self.canvas, bg="#f1e9d4", highlightthickness=0, bd=0)
        self.reels._own_bg = True
        self.reels.bind("<Button-1>", lambda e: self.canvas.focus_set())
        self.canvas.bind("<Configure>", lambda e: self.resized())
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Leave>", self.on_leave)
        self.msg = tk.Label(left, text="Pull the lever (or press SPIN / Space).", font=(FONT, 11), anchor="w")
        self.msg.pack(fill="x", pady=(4, 2))
        bar = tk.Frame(left)
        bar.pack(fill="x")
        self.spin_holder = tk.Frame(bar, bg="#030805")
        self.spin_holder._keep_colors = True
        self.spin_holder.pack(side="left")
        self.spin_btn = tk.Button(self.spin_holder, text="SPIN", width=9, font=(FONT, 13, "bold"), bg="#c8202f", fg="#ffffff",
                                  activebackground="#e8404f", activeforeground="#ffffff", relief="raised", bd=3, command=self.spin)
        self.spin_btn.pack(padx=2, pady=2)
        self.bet_dn = tk.Button(bar, text="Bet -", command=lambda: self.change_bet(-1))
        self.bet_dn.pack(side="left", padx=(10, 2))
        self.bet_up = tk.Button(bar, text="Bet +", command=lambda: self.change_bet(1))
        self.bet_up.pack(side="left", padx=2)
        self.max_btn = tk.Button(bar, text="Max bet", command=self.max_bet)
        self.max_btn.pack(side="left", padx=2)
        self.settings_btn = tk.Button(bar, text="\u2699 Settings", command=self.open_settings)
        self.settings_btn.pack(side="left", padx=10)
        self.sound_on = tk.BooleanVar(value=bool(tool.cfg.get("arcade_sound", True)))
        arcade_audio.set_enabled(self.sound_on.get())
        tk.Checkbutton(bar, text="Sound", variable=self.sound_on, command=self.sound_changed).pack(side="right")
        self.top_btn = tk.Button(bar, text="", command=self.toggle_top)             # hide / show the bars of the Toolbox above the machine
        self.top_btn.pack(side="right", padx=(0, 6))
        self.poster_btn = tk.Button(bar, text="", command=self.toggle_poster)
        self.poster_btn.pack(side="right", padx=2)
        self.bar = bar
        self.stats = tk.Label(left, text="", fg="#888888", anchor="w")                # (the numbers that used to be in the column on the right)
        self.stats.pack(fill="x")
        tk.Label(left, text="Fake money only. Nothing here is real.", fg="#888888", anchor="w").pack(fill="x")
        self.main = main
        self.left = left
        self.nav_hover = None                                                       # the button above the phone that the pointer is on
        self._nav_boxes = []
        self._nav_imgs = {}
        self._key_ids = []
        top = tool.winfo_toplevel()
        for seq in ("<space>", "<Return>"):
            self._key_ids.append((top, seq, top.bind(seq, self.on_key, add="+")))
        self.top_hidden = False
        self.apply_folds()
        if bool(tool.cfg.get("slots_hide_top")):
            self.set_top_hidden(True)
        slots_unlocks.add(sorted(self.machine.unlocked))      # (what an older save of the machine had earned counts for the Toolbox too)
        self.refresh()
        if self.machine.offline_gain:
            self.msg.config(text="Your Night shift made %s credits while the Toolbox was closed." % short_number(self.machine.offline_gain))
            self.shown_credits = self.machine.credits
        self.later(60, self.resized)
        self.tick()

    # ---------------------------------------------------------------- small things
    def sound_changed(self):
        on = bool(self.sound_on.get())
        arcade_audio.set_enabled(on)
        self.tool.cfg["arcade_sound"] = on
        self.tool.save()

    @staticmethod
    def sfx(name):
        """Play a sound of the slot machine: the synthesised "s_<name>" one when there is one (see slots_sound_data), else the arcade's."""
        return arcade_audio.play("s_" + name if arcade_audio.get("s_" + name) else name)

    def on_key(self, e=None):
        try:
            focus = self.tool.focus_get()
        except (KeyError, tk.TclError):
            focus = None
        if focus is not None and focus.winfo_class() in ("Entry", "TEntry", "Text", "TCombobox", "Spinbox"):
            return None
        if self.ok() and self.spin():
            return "break"
        return None

    def close(self):
        if self.top_hidden:                                  # (the bars are back for the other games; the choice is kept for the next time)
            hidden_pref = True
            self.set_top_hidden(False)
            self.tool.cfg["slots_hide_top"] = hidden_pref
        if self.shop is not None:
            self.shop.stop()
        for top, seq, fid in self._key_ids:
            try:
                top.unbind(seq, fid)
            except tk.TclError:
                pass
        self._key_ids = []
        self.save()
        super().close()

    def save(self):
        st = self.machine.state()
        st["auto_lever"], st["auto_buyer"] = bool(self.auto_lever), bool(self.auto_buyer)
        st["ui_poster"] = bool(self.poster_open)
        st["settings"] = dict(self.settings)
        self.tool.cfg["slots"] = st
        self.tool.save()

    # ---------------------------------------------------------------- geometry
    def view_x0(self):
        """The left edge of what is shown, in machine units (the poster with the patterns sits on the left; folded away, the view moves in)."""
        return 0.0 if self.poster_open else 66.0

    def view_k(self):
        c = self.canvas
        w, h = max(80, c.winfo_width()), max(60, c.winfo_height())
        x0 = self.view_x0()
        k = min(w / float(W - x0), h / float(H))
        return k, (w - (W - x0) * k) / 2.0 - x0 * k, (h - H * k) / 2.0

    def extent(self):
        """(left, top, right, bottom) of the whole canvas in machine units (bigger than W x H when the window has another shape)."""
        k, ox, oy = self.view_k()
        c = self.canvas
        w, h = max(80, c.winfo_width()), max(60, c.winfo_height())
        return -ox / k, -oy / k, (w - ox) / k, (h - oy) / k

    def geo(self):
        """Where the grid sits: the cells get smaller when the machine has more reels or rows."""
        m = self.machine
        key = (m.cols, m.rows)
        g = getattr(self, "_geo", None)
        if g is None or g["key"] != key:
            bx0, by0, bx1, by1 = GRID_BOX
            cell = min(float(CELL), (bx1 - bx0) / m.cols, (by1 - by0) / m.rows)
            gw, gh = cell * m.cols, cell * m.rows
            gx, gy = (bx0 + bx1) / 2.0 - gw / 2.0, (by0 + by1) / 2.0 - gh / 2.0
            g = self._geo = {"key": key, "cell": cell, "gx": gx, "gy": gy, "gw": gw, "gh": gh, "cx": gx + gw / 2.0, "cy": gy + gh / 2.0,
                             "floor": by1 + 32}
        return g

    def toggle_poster(self):
        self.poster_open = not self.poster_open
        self.apply_folds()
        self.save()

    def apply_folds(self):
        """Show or fold away the poster with the patterns (on the machine)."""
        self.poster_btn.config(text="Hide patterns" if self.poster_open else "Show patterns")
        self.top_btn.config(text="Show top bar" if self.top_hidden else "Hide top bar")
        self._geom = None
        try:
            self.canvas.after_idle(self.resized)
        except tk.TclError:
            pass

    # ---- the bars of the Toolbox above the machine ("Back to menu", "All the games"): they can be hidden so that nobody takes them for "Back to the machine"
    def top_widgets(self):
        t = self.tool
        return [w for w in (getattr(t, "top_bar", None), getattr(t, "header", None)) if w is not None]

    def set_top_hidden(self, hidden):
        hidden = bool(hidden)
        self.top_hidden = hidden
        t = self.tool
        for w in self.top_widgets():
            try:
                if hidden:
                    w.pack_forget()
                elif w is getattr(t, "top_bar", None):
                    w.pack(fill="x", padx=8, pady=(8, 0), before=t.scroller)
                else:
                    w.pack(fill="x", padx=10, pady=(8, 0), before=t.content)
            except tk.TclError:
                pass
        t.cfg["slots_hide_top"] = hidden
        self.apply_folds()
        if self.shop is not None:
            self.shop.top_changed()

    def toggle_top(self):
        self.set_top_hidden(not self.top_hidden)
        self.tool.save()

    def resized(self):
        if not self.ok():
            return
        self._geom = None
        self.draw_all()

    def pen(self, tag):
        k, ox, oy = self.view_k()
        return Pen(self.canvas, k, ox, oy, tag)

    # ---------------------------------------------------------------- the still picture (room, cabinet, sign, window frame)
    def draw_static(self):
        c = self.canvas
        self._moved = (0.0, 0.0)
        c.delete("st")
        p = self.pen("st")
        k, ox, oy = self.view_k()
        w, h = max(80, c.winfo_width()), max(60, c.winfo_height())
        sk = meta.skin(self.machine.skin)
        classic = sk[0] == "classic"
        ex0, ey0, ex1, ey1 = self.extent()                                # (the room fills the whole canvas, whatever its shape)
        c.create_rectangle(0, 0, w, h, fill="#030805" if classic else sk[4], outline="", tags="st")
        wall_t, wall_b = ("#06130c", "#020503") if classic else (sk[3], sk[4])
        for i in range(16):                                              # the room: a wall that gets lighter towards the lamp
            ya = ey0 + i * (ey1 - ey0) / 16.0
            p.rect(ex0 - 2, ya, ex1 + 2, ya + (ey1 - ey0) / 16.0 + 1, mix(wall_t, wall_b, i / 15.0))
        p.poly([(300, 0), (340, 0), (600, 520), (40, 520)], "#2a3a1c" if classic else mix(wall_t, "#ffffff", .18), stipple="gray12")          # the cone of light from the lamp
        p.poly([(310, 0), (330, 0), (440, 520), (200, 520)], "#4a5a2a" if classic else mix(wall_t, "#ffffff", .3), stipple="gray12")
        p.line([(320, 0), (320, 10)], "#222a20", 2)
        p.oval(310, 8, 330, 24, "#e8d890", "#7a7040", 2)
        floor_c = "#0b1a10" if classic else mix(wall_b, sk[5], .45)
        yb = max(H, ey1)
        for yy in range(496, int(yb) + 4, 4):                            # the grate floor
            p.line([(ex0 - 2, yy), (ex1 + 2, yy)], floor_c, 1)
        for i in range(int(ex0 // 28) * 28 - 28, int(ex1) + 28, 28):
            p.line([(i, 496), (i - 18, yb + 4)], floor_c, 1)
        slots_fx.backdrop(p, sk[0], (ex0, ey0, ex1, ey1))
        g = self.geo()
        gx, gy, gw, gh, cell = g["gx"], g["gy"], g["gw"], g["gh"], g["cell"]
        x0, y0, x1, y1 = BODY                                            # the cabinet
        p.rect(x0 - 6, y0 - 6, x1 + 6, y1 + 6, "#0a0405")
        tier = self.machine.machine_tier()
        top_c, bot_c, trim_d, trim = self.TIER_LOOK[min(tier, len(self.TIER_LOOK) - 1)] if classic else (sk[6], sk[7], sk[8], sk[9])
        for i in range(24):
            ya = y0 + (y1 - y0) * i / 24.0
            p.rect(x0, ya, x1, ya + (y1 - y0) / 24.0 + 1, mix(top_c, bot_c, i / 23.0))
        p.rect(x0, y0, x1, y1, "", trim_d, 3)
        p.rect(x0 + 6, y0 + 6, x1 - 6, y1 - 6, "", trim, 2)
        if tier >= 3:                                                              # lamps down both sides (more of them on a better machine)
            for j in range(min(12, 3 + tier * 2)):
                ly = y0 + 40 + j * (y1 - y0 - 80) / max(1, min(12, 3 + tier * 2) - 1)
                p.circle(x0 + 3, ly, 3, trim)
                p.circle(x1 - 3, ly, 3, trim)
        if tier >= 6:                                                              # a crown on the top
            for j, hh in enumerate((10, 18, 10)):
                cx = 318 + (j - 1) * 24
                p.poly([(cx - 9, y0 - 6), (cx, y0 - 6 - hh), (cx + 9, y0 - 6)], trim)
        p.rect(x0 + 8, y0 + 8, x0 + 16, y1 - 8, "#b82a3c", stipple="gray25")        # a shine down the left side
        p.rect(x0 + 18, y0 + 18, x1 - 18, 90, "#0c0c0a", GOLD_D, 3)                 # the sign
        p.rect(x0 + 22, y0 + 22, x1 - 22, 86, "#16260f" if classic else mix(sk[7], "#000000", .55), trim if not classic else GOLD, 1)
        title, tcol = self.sign()
        p.text(318, 65, title, 24 if len(title) < 15 else 19, "#06210a", anchor="center")
        p.text(316, 63, title, 24 if len(title) < 15 else 19, tcol, anchor="center")
        draw_symbol(p, "clover", x0 + 50, 63, 26)                                   # inside the sign, not over its frame
        draw_symbol(p, "clover", x1 - 50, 63, 26)
        slots_fx.front(p, sk[0], BODY, 0.0)
        p.rect(x0 + 18, 96, x1 - 18, GRID_BOX[1], PANEL, GOLD_D, 2)                           # the hood above the grid (the numbers go here)
        p.rect(x0 + 18, GRID_BOX[3], x1 - 18, GRID_BOX[3] + 52, PANEL, GOLD_D, 2)   # the tray below it
        p.rect(x0 + 18, GRID_BOX[1] - 2, x1 - 18, GRID_BOX[3] + 2, PANEL)               # the dark panel behind the grid (a small grid does not fill it)
        p.rect(gx - 12, gy - 12, gx + gw + 12, gy + gh + 12, GOLD_D)
        p.rect(gx - 8, gy - 8, gx + gw + 8, gy + gh + 8, GOLD)
        p.rect(gx - 4, gy - 4, gx + gw + 4, gy + gh + 4, "#1a0a0e")
        if self.poster_open:                                                         # the poster with the patterns (left)
            px0, py0, px1, py1 = POSTER_BOX
            p.rect(px0, py0, px1, py1, "#1a1208", GOLD_D, 3)
            p.rect(px0 + 4, py0 + 4, px1 - 4, py1 - 4, "#241a0c")
            p.text(65, 120, "PATTERNS", 13, GOLD_L)
            p.line([(22, 132), (108, 132)], GOLD_D, 2)
            p.text(65, 428, "3 or more in a pattern win", 8, "#a89860", bold=False)
        # the lever's housing (right)
        lx, ly = LEVER
        p.rect(lx - 30, ly - 24, lx + 6, ly + 24, "#2a2a30", "#101014", 3)
        p.rect(lx - 26, ly - 20, lx + 2, ly + 20, "#4a4a55", "#2a2a30", 2)
        p.circle(lx - 12, ly, 8, "#7a7a88", "#1a1a20", 2)
        gkw, gkh = max(2, int(gw * k)), max(2, int(gh * k))
        self.reels.config(width=gkw, height=gkh)
        c.create_window(ox + gx * k, oy + gy * k, window=self.reels, anchor="nw", width=gkw, height=gkh, tags="st",
                        state="hidden" if self.machine.seized else "normal")
        self.canvas.tag_lower("st")

    # ---------------------------------------------------------------- the moving picture
    def lever_angle(self):
        if self.lever_t is None:
            return 20.0
        t = time.perf_counter() - self.lever_t
        if t < 0.28:
            x = t / 0.28
            return 20.0 + 140.0 * (1 - (1 - x) ** 2)
        if t < 0.8:
            x = (t - 0.28) / 0.52
            return 160.0 - 140.0 * (1 - (1 - x) ** 3) + 14.0 * math.sin(x * 9.0) * (1 - x) ** 2
        self.lever_t = None
        return 20.0

    def lever_knob(self):
        a = math.radians(self.lever_angle())
        lx, ly = LEVER
        return lx + math.sin(a) * LEVER_LEN, ly - math.cos(a) * LEVER_LEN

    def on_click(self, e):
        self.canvas.focus_set()
        if self.orb_try(self.canvas, e):
            return
        k, ox, oy = self.view_k()
        x, y = (e.x - ox) / k, (e.y - oy) / k
        key, tab = self.nav_at(x, y)
        if key is not None:
            self.sfx("tick")
            self.open_shop(tab)
            return
        if self.phone_hit(x, y):
            self.open_phone()
            return
        if self.machine.seized:
            return
        kx, ky = self.lever_knob()
        lx, ly = LEVER
        d_knob = math.hypot(x - kx, y - ky)
        t = max(0.0, min(1.0, ((x - lx) * (kx - lx) + (y - ly) * (ky - ly)) / float(LEVER_LEN ** 2)))
        d_arm = math.hypot(x - (lx + (kx - lx) * t), y - (ly + (ky - ly) * t))
        if d_knob < 26 or d_arm < 12:
            self.spin()

    def on_leave(self, e=None):
        if self.nav_hover is not None:
            self.nav_hover = None
            self.draw_dyn_safe()

    def on_motion(self, e):
        k, ox, oy = self.view_k()
        x, y = (e.x - ox) / k, (e.y - oy) / k
        kx, ky = self.lever_knob()
        key, _tab = self.nav_at(x, y)
        try:
            self.canvas.config(cursor="hand2" if math.hypot(x - kx, y - ky) < 26 or self.phone_hit(x, y) or key else "")
        except tk.TclError:
            pass
        if key != self.nav_hover:
            self.nav_hover = key
            self.draw_dyn_safe()

    # ---- the buttons above the phone (Upgrades, Skins, and Prestige / Transcend / Garden / Fishing / Crafting once they exist)
    NAV_X0, NAV_X1, NAV_Y0, NAV_H, NAV_GAP = 672.0, 766.0, 38.0, 38.0, 6.0

    def nav_photo(self, icon, size):
        from PIL import Image, ImageTk
        from toolbox_app import slots_icons
        key = (icon, size)
        ph = self._nav_imgs.get(key)
        if ph is None:
            im = slots_icons.icon(icon, 1)
            ph = self._nav_imgs[key] = ImageTk.PhotoImage(im.resize((size, size), Image.NEAREST))
        return ph

    def nav_at(self, x, y):
        for key, x0, y0, x1, y1, tab in self._nav_boxes:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return key, tab
        return None, None

    def draw_nav(self, p, now):
        """Nice chunky 8-bit buttons on the right of the machine, above the phone."""
        self._nav_boxes = []
        if self.machine.seized or self.over_btn is not None:
            return
        k, _ox, _oy = self.view_k()
        size = max(12, int(round(24 * k)))
        for i, (key, label, col, icon, badge, tab) in enumerate(self.nav_items()):
            x0, x1 = self.NAV_X0, self.NAV_X1
            y0 = self.NAV_Y0 + i * (self.NAV_H + self.NAV_GAP)
            y1 = y0 + self.NAV_H
            self._nav_boxes.append((key, x0, y0, x1, y1, tab))
            hov = self.nav_hover == key
            lift = -1.5 if hov else 0.0
            y0 += lift
            y1 += lift
            c = 3.0                                                    # chamfered corners: the 8-bit look

            def shape(a, b, c_, d, cut):
                return [(a + cut, b), (c_ - cut, b), (c_, b + cut), (c_, d - cut), (c_ - cut, d), (a + cut, d), (a, d - cut), (a, b + cut)]
            p.poly(shape(x0 + 2, y0 + 3, x1 + 2, y1 + 3, c), "#000000", stipple="gray50")                       # the shadow
            p.poly(shape(x0, y0, x1, y1, c), "#0a0c10")                                                           # the dark edge
            base = mix(col, "#000000", .55 if not hov else .38)
            p.poly(shape(x0 + 1.5, y0 + 1.5, x1 - 1.5, y1 - 1.5, c - 1), base)
            p.poly(shape(x0 + 1.5, y0 + 1.5, x1 - 1.5, y0 + (y1 - y0) * .46, c - 1), mix(base, col, .42 if hov else .3))     # the shiny top half
            p.rect(x0 + 5, y0 + 1.5, x1 - 5, y0 + 2.5, mix(col, "#ffffff", .55))                                   # a bright line on the top edge
            p.rect(x0 + 5, y1 - 2.5, x1 - 5, y1 - 1.5, mix(col, "#000000", .7))                                    # and a dark one at the bottom
            p.rect(x0 + 1.5, y0 + 5, x0 + 4.5, y1 - 5, col)                                                         # the stripe in the colour of the button
            ix, iy = x0 + 17, (y0 + y1) / 2.0
            ax, ay = p._p(ix, iy)
            self.canvas.create_image(ax, ay, image=self.nav_photo(icon, size), tags="dy")
            ty = (y0 + y1) / 2.0 - (6.0 if badge else 0.0)
            p.text(x0 + 32 + 1, ty + 1, label, 10, "#000000", font=FONT, anchor="w")
            p.text(x0 + 32, ty, label, 10, "#ffffff" if hov else "#f2f2f2", font=FONT, anchor="w")
            if badge:
                p.text(x0 + 32, ty + 12, badge, 8, "#ffe9a0", font=FONT, anchor="w")

    def phone_hit(self, x, y):
        if self.phone_t < 0.6:
            return False
        px, py = self.phone_xy()
        return abs(x - px) < 28 and abs(y - py) < 42

    def phone_wanted(self):
        m = self.machine
        return (m.can_borrow() or m.loan is not None) and not m.seized

    def phone_xy(self):
        e = self.ease(self.phone_t)
        return self.PHONE[0] + (1 - e) * 90, self.PHONE[1]

    def update_phone(self, now, dt):
        """The phone slides in from the right when no bet can be made (and while there is a loan), and rings (a wobble and sound waves)."""
        want = 1.0 if self.phone_wanted() else 0.0
        calm = self.calm()
        if calm:
            self.phone_t = want
        elif self.phone_t != want:
            self.phone_t = min(want, self.phone_t + dt * 2.2) if want > self.phone_t else max(want, self.phone_t - dt * 2.2)
        ringing = self.machine.can_borrow() and self.phone_t >= 1.0
        self.phone_ring = 1.0 if ringing else 0.0
        if not self.phone_wanted():
            self.phone_rings = 0
        if ringing and now - self.phone_beep > 3.5 and getattr(self, "phone_rings", 0) < 3:       # (it rings three times, then it only waits)
            self.phone_beep = now
            self.phone_rings = getattr(self, "phone_rings", 0) + 1
            self.sfx("phone")
        return (self.phone_t != want) or (ringing and not calm)

    def draw_phone(self, p, now):
        if self.phone_t <= 0.001:
            return
        m = self.machine
        x, y = self.phone_xy()
        t = now - self.t_start
        wob = math.sin(t * 38) * 3.0 if (self.phone_ring and not self.calm()) else 0.0
        x += wob
        ang = math.sin(t * 38) * .06 if (self.phone_ring and not self.calm()) else 0.0

        def R(dx, dy):
            return (x + dx * math.cos(ang) - dy * math.sin(ang), y + dx * math.sin(ang) + dy * math.cos(ang))
        if self.phone_ring and not self.calm():                          # sound waves
            for i in range(3):
                f = ((t * 1.6 + i / 3.0) % 1.0)
                r = 36 + f * 22
                col = mix("#ffd86b", "#030805", f)
                p.line([R(-r * .8, -30 - f * 6), R(-r * 1.0, -42 - f * 8)], col, 3)
                p.line([R(r * .8, -30 - f * 6), R(r * 1.0, -42 - f * 8)], col, 3)
        p.rect(x - 24, y - 38, x + 24, y + 38, "#000000", stipple="gray50")
        p.poly([R(-22, -36), R(22, -36), R(22, 36), R(-22, 36)], "#1a1c24", "#8a90a4", 2)
        glow = 0.5 + 0.5 * math.sin(t * 6) if self.phone_ring else 0.3
        p.poly([R(-18, -28), R(18, -28), R(18, 24), R(-18, 24)], mix("#12304a", "#3a86c8", glow))
        if self.phone_ring or m.loan is None:                             # a handset on the screen: a green call button
            p.circle(*R(0, -2), 12, "#1f8a3a")
            p.circle(*R(0, -2), 10, "#35c45a")
            p.line([R(-6, 5), R(6, -9)], "#ffffff", 4)
            p.rect(*R(-8, 2), *R(-3, 8), "#ffffff") if ang == 0 else p.poly([R(-9, 2), R(-3, 2), R(-3, 8), R(-9, 8)], "#ffffff")
            p.poly([R(3, -10), R(9, -10), R(9, -4), R(3, -4)], "#ffffff")
        else:
            p.text(x, y - 16, "LOAN", 8, "#ffd86b", font=FONT)
            p.text(x, y - 2, str(m.loan["left"]), 14, "#ffffff", font=MONO)
            p.text(x, y + 12, "spins", 7, "#bcd8ff", font=FONT)
        p.circle(*R(0, 31), 3, "#8a90a4")
        label = "ANSWER" if self.phone_ring else ("OWED " + short_number(m.loan["owed"]) if m.loan else "")
        if label:
            p.text(x, y + 52, label, 9, "#ffd86b" if self.phone_ring else "#ff9a8a", font=FONT)

    def draw_over(self, p):
        """Game over: the loan sharks took the machine."""
        e = self.extent()
        x0, y0, x1, y1 = e if len(e) == 4 else (0, 0, W, H)
        p.rect(x0, y0, x1, y1, "#000000", stipple="gray75")
        cx, cy = (x0 + x1) / 2.0, H * .42
        for j in range(5):                                                  # chains across the machine
            yy = H * (.12 + j * .19)
            p.line([(x0, yy), (x1, yy + 30)], "#2a2a32", 9)
            p.line([(x0, yy), (x1, yy + 30)], "#9a9aa8", 5)
        p.text(cx + 2, cy + 2, "GAME OVER", 48, "#000000")
        p.text(cx, cy, "GAME OVER", 48, "#ff4a4a")
        p.text(cx, cy + 46, "The loan sharks took your slot machine.", 14, "#ffffff", font=FONT)
        p.text(cx, cy + 68, "Everything is gone. Time to start again.", 11, "#c8c8d0", font=FONT)

    def cell_xy(self, row, col):
        g = self.geo()
        return g["gx"] + (col + .5) * g["cell"], g["gy"] + (row + .5) * g["cell"]

    def draw_all(self):
        self.draw_static()
        self.draw_dyn()

    def draw_dyn(self):
        c = self.canvas
        px_, py_ = self.shake_off
        mv = getattr(self, "_moved", (0.0, 0.0))
        if mv != (0.0, 0.0):                                              # put the still picture back before drawing the new frame
            c.move("st", -mv[0], -mv[1])
        c.delete("dy")
        p = self.pen("dy")
        now = time.perf_counter()
        t = now - self.t_start
        calm = self.calm()
        m = self.machine
        # ---- the grid: the reels, drawn on their own little canvas (it cuts off what is outside the window, like a real reel)
        k, ox, oy = self.view_k()
        g = self.geo()
        gx, gy, gw, gh, cell = g["gx"], g["gy"], g["gw"], g["gh"], g["cell"]
        rows_n, cols_n = m.rows, m.cols
        off0 = -((rows_n - 1) // 2)                                      # (the symbol at the stop of a reel is this many rows from the top row)
        self.reels.delete("dy")
        ps = Pen(self.reels, k, -gx * k, -gy * k, "dy")
        edge = min(16.0, cell * .17)
        for r in range(cols_n):
            x0 = gx + r * cell
            ps.rect(x0, gy, x0 + cell, gy + gh, "#f1e9d4")
            o = self.offsets[r] if r < len(self.offsets) else 0.0
            strip = m.strips[r]
            n = len(strip)
            speed = 0.0
            if self.anim and r < len(self.anim) and not self.stopped[r]:
                a = self.anim[r]
                x = (now - self.t0) / a["time"]
                speed = 0.0 if x >= 1 else a["dist"] * 3 * (1 - x) ** 2 / a["time"]       # cells per second
            blur = speed > 7.0
            first = int(math.floor(o)) - rows_n
            for i in range(first, first + 2 * rows_n + 2):
                yc = gy + cell * (0.5 - off0) + (i - o) * cell
                if yc + cell / 2 <= gy or yc - cell / 2 >= gy + gh:
                    continue
                name = strip[i % n]
                row = int(round((yc - gy) / cell - .5))
                glow = (not self.spinning) and (row, r) in self.win_cells
                if glow:
                    pulse = 1.0 if self.settings["noflash"] else .5 + .5 * math.sin((now - self.win_t0) * 9.0)
                    ps.rect(x0 + 3, yc - cell / 2 + 3, x0 + cell - 3, yc + cell / 2 - 3, mix("#fff2b0", "#ffd23f", pulse), "#ff9a1a", 2)
                else:
                    ps.rect(x0 + 2, yc - cell / 2 + 2, x0 + cell - 2, yc + cell / 2 - 2, "#f7f0de", "#d8cdb0", 1)
                if blur:
                    col = SYMBOL_COLOR[name]
                    ps.rect(x0 + cell * .26, yc - cell * .46, x0 + cell * .74, yc + cell * .46, mix(col, "#f7f0de", .55))
                    ps.rect(x0 + cell * .36, yc - cell * .46, x0 + cell * .64, yc + cell * .46, mix(col, "#f7f0de", .3))
                    ps.rect(x0 + cell * .46, yc - cell * .46, x0 + cell * .54, yc + cell * .46, mix(col, "#ffffff", .2))
                else:
                    sc = cell * (0.92 + (0.10 * (.5 + .5 * math.sin((now - self.win_t0) * 9.0)) if glow else 0))
                    draw_symbol(ps, name, x0 + cell / 2, yc, sc, t)
                    if self.settings["letters"]:
                        lx_, ly_ = x0 + cell * .8, yc + cell * .36
                        ps.rect(lx_ - cell * .15, ly_ - cell * .1, lx_ + cell * .15, ly_ + cell * .1, "#ffffff", "#000000", 1)
                        ps.text(lx_, ly_ - cell * .075, self.LETTERS.get(name, name[:2]), max(7, cell * .15), "#000000", font=FONT)
            # the roundness of a real reel: darker towards the top and bottom edge
            ps.rect(x0, gy, x0 + cell, gy + edge, "#000000", stipple="gray50")
            ps.rect(x0, gy + edge, x0 + cell, gy + edge * 2.1, "#000000", stipple="gray25")
            ps.rect(x0, gy + gh - edge, x0 + cell, gy + gh, "#000000", stipple="gray50")
            ps.rect(x0, gy + gh - edge * 2.1, x0 + cell, gy + gh - edge, "#000000", stipple="gray25")
            if self.t_stop[r] and now - self.t_stop[r] < 0.12:             # a flash as the reel hits its stop
                ps.rect(x0, gy, x0 + cell, gy + gh, "#ffffff", stipple="gray12")
            if r:
                ps.rect(x0 - 2, gy, x0 + 2, gy + gh, GOLD_D)
        for rr in range(1, rows_n):
            ps.rect(gx, gy + rr * cell - 1, gx + gw, gy + rr * cell + 1, "#3a2a10", stipple="gray50")
        x0b, y0b, x1b, y1b = BODY
        # ---- the lines of a win, over the grid
        if self.win_lines and not self.spinning:
            for j, n in enumerate(self.win_lines):
                cells = m.patterns[n][:self.win_runs.get(n, len(m.patterns[n]))]
                pts = []
                for (row, col) in cells:
                    pts += list(self.cell_xy(row, col))
                pulse = .5 + .5 * math.sin((now - self.win_t0) * 8.0 + j)
                col = PATTERN_COLORS[n % len(PATTERN_COLORS)]
                lw = max(2.0, 8 * min(1.0, cell / 80.0))
                ps.line([(pts[i], pts[i + 1]) for i in range(0, len(pts), 2)], "#000000", lw)
                ps.line([(pts[i], pts[i + 1]) for i in range(0, len(pts), 2)], mix(col, "#ffffff", pulse * .6), lw / 2.0)
                for q in range(2):                                         # sparks running along the line
                    f = ((now - self.win_t0) * 1.4 + q * .5) % 1.0
                    nseg = len(cells) - 1
                    seg = min(nseg - 1, int(f * nseg))
                    gg = f * nseg - seg
                    a_, b_ = cells[seg], cells[seg + 1]
                    ax, ay = self.cell_xy(*a_)
                    bx, by = self.cell_xy(*b_)
                    ps.circle(ax + (bx - ax) * gg, ay + (by - ay) * gg, 5 * min(1.0, cell / 60.0 + .3), "#ffffff")
        # ---- the sign: bulbs that chase each other (all of them flash for a big win)
        bulbs = []
        for i in range(17):
            bulbs.append((x0b + 22 + i * (x1b - x0b - 44) / 16.0, 28))
            bulbs.append((x0b + 22 + i * (x1b - x0b - 44) / 16.0, 88))
        for j in range(1, 4):
            bulbs.append((x0b + 22, 28 + j * 15))
            bulbs.append((x1b - 22, 28 + j * 15))
        for i, (bx, by) in enumerate(bulbs):
            if self.big > 0 and not calm:
                on = int(t * 8) % 2 == (i % 2)
            elif self.settings["noflash"]:
                on = i % 2 == 0
            elif self.spinning and not calm:
                on = int(t * 12 + i) % 3 == 0
            else:
                on = (int(t * 3) + i) % 4 == 0 if not calm else i % 4 == 0
            b_on, b_glow, b_off = slots_fx.bulb_colors(m.skin, i, on, t)
            p.circle(bx, by, 4.5, b_on if on else b_off, "#2a1a04", 1)
            if on:
                p.circle(bx, by, 7, b_glow, stipple="gray25")
        # ---- the numbers in the hood
        for i, (label, value, col) in enumerate((("CREDITS", int(round(self.disp_credits)), "#7dff8a"), ("BET", m.total_bet(), "#ffb000"),
                                                 ("WIN", int(round(self.disp_win)), "#ff6bd0" if self.disp_win else "#a05a8a"))):
            bx = 144 + i * 120
            p.rect(bx, 104, bx + 112, 144, "#000000", GOLD_D, 2)
            p.text(bx + 56, 112, ("BET  (%d x %d)" % (m.bet, m.lines)) if label == "BET" else label, 9, "#8a7a50")
            p.text(bx + 56, 129, short_number(value), 24 if self.settings["bignums"] else 21, col, font=MONO)
        # ---- the patterns poster (a little picture of every pattern; the ones that won flash)
        if self.poster_open:
            pats = m.patterns
            n_p = len(pats)
            ncol = 2 if n_p <= 10 else (3 if n_p <= 21 else 4)
            gap = 4.0
            tw = (POSTER_BOX[2] - POSTER_BOX[0] - 16 - gap * (ncol - 1)) / ncol
            nrow = int(math.ceil(n_p / float(ncol)))
            th = min(tw * rows_n / float(cols_n) + 6 if cols_n > 3 else tw, (POSTER_BOX[3] - 144 - 14 - 12 * nrow) / float(nrow))
            th = max(12.0, th)
            for n in range(n_p):
                col_i, row_i = n % ncol, n // ncol
                px0 = POSTER_BOX[0] + 8 + col_i * (tw + gap)
                py0 = 142 + row_i * (th + 12)
                hit = (not self.spinning) and n in self.win_lines
                flash = hit and (self.settings["noflash"] or int((now - self.win_t0) * 6) % 2 == 0)
                pc = PATTERN_COLORS[n % len(PATTERN_COLORS)]
                p.rect(px0, py0, px0 + tw, py0 + th, "#ffefa0" if flash else "#0c0c0a", pc, 1.5)
                cw, ch = (tw - 6) / float(cols_n), (th - 6) / float(rows_n)
                rr_ = max(1.0, min(cw, ch) * .32)
                cellset = set(pats[n])
                for rr in range(rows_n):
                    for cc in range(cols_n):
                        lit = (rr, cc) in cellset
                        p.circle(px0 + 3 + (cc + .5) * cw, py0 + 3 + (rr + .5) * ch, rr_ * (1.45 if lit else 0.85), pc if lit else "#2a2618")
                p.text(px0 + tw / 2, py0 + th + 5, str(n + 1), 7 if n_p > 12 else 9, pc)
        # ---- the tray with the coins
        for i in range(min(60, self.tray)):
            cxp = 170 + (i * 37) % 300 + (i % 3) * 3                            # all of them inside the tray
            cyp = GRID_BOX[3] + 34 - (i // 11) * 5 - (i % 4)
            p.oval(cxp - 9, cyp - 4, cxp + 9, cyp + 4, "#9a7400", "#5a4400", 1)
            p.oval(cxp - 9, cyp - 5.5, cxp + 9, cyp + 2.5, GOLD, "#8a6614", 1)
        # ---- coins in the air, little numbers, sparks (drawn on both canvases: the reels' canvas cuts them off at the window)
        for q in (p, ps):
            for cn in self.coins:
                wdt = abs(math.cos(cn["rot"])) * cn["r"]
                q.oval(cn["x"] - wdt, cn["y"] - cn["r"], cn["x"] + wdt, cn["y"] + cn["r"], GOLD_L if cn["rot"] % 6.28 < 3.14 else GOLD, "#8a6614", 1)
            for sp in self.sparks:
                f = max(0.0, sp["life"] / sp["max"])
                q.circle(sp["x"], sp["y"], sp["r"] * (.4 + f), sp["col"] if f > .35 else "#8a6614")
            for pop in self.popups:
                f = pop["age"] / pop["life"]
                q.text(pop["x"] + 1, pop["y"] - f * 40 + 1, pop["text"], 20, "#000000", font=FONT)
                q.text(pop["x"], pop["y"] - f * 40, pop["text"], 20, mix("#fff0a0", "#ff9a1a", f), font=FONT)
        # ---- the lever
        lx, ly = LEVER
        kx, ky = self.lever_knob()
        p.line([(lx - 10, ly), (kx, ky)], "#101014", 12)
        p.line([(lx - 10, ly), (kx, ky)], "#a8a8b8", 8)
        p.line([(lx - 10, ly - 1.5), (kx, ky - 1.5)], "#e8e8f4", 2)
        p.circle(kx, ky, 17, "#5a0a14")
        p.circle(kx, ky, 15, "#d41f35")
        p.circle(kx - 4, ky - 5, 5, "#ff9aa6")
        p.circle(lx - 10, ly, 7, "#c8c8d4", "#1a1a20", 2)
        if self.lever_t is None and not self.spinning and not calm and m.can_spin():
            p.text(lx, ly + LEVER_LEN * .35 + 34, "PULL", 10, mix("#665533", "#ffd23f", .5 + .5 * math.sin(t * 3)))
        # ---- the skin (snow, stars, ...), the effects of the upgrades, the power-ups that run, the banners
        slots_fx.skin_dyn(p, m.skin, t, calm, self.extent())
        slots_fx.effects_dyn(p, m.effects_on, t, calm, m.win_run, bool(m.active_powerups()), self.big > 0)
        self.draw_chips(p, now)
        self.draw_phone(p, now)
        self.draw_nav(p, now)
        # ---- the big win
        if self.big > 0:
            age = now - self.big_t0
            f = min(1.0, age / 0.35)
            word = "JACKPOT!" if self.big_kind == "jackpot" else "BIG WIN!"
            size = 54 * (0.4 + 0.6 * f) * (1 + 0.04 * math.sin(age * 12))
            mx_, my_ = g["cx"], g["cy"]
            for q in (p, ps):
                if not calm and not self.settings["noflash"]:
                    for i in range(14):                                     # rays from the middle of the grid
                        a = i * math.pi / 7 + age * .8
                        q.poly([(mx_, my_), (mx_ + math.cos(a - .09) * 420, my_ + math.sin(a - .09) * 420),
                                (mx_ + math.cos(a + .09) * 420, my_ + math.sin(a + .09) * 420)], "#ffd23f", stipple="gray12")
                q.text(mx_ + 3, my_ + 3, word, size * .72, "#000000")
                q.text(mx_, my_, word, size * .72, mix("#ffe48a", "#ff7a1a", .5 + .5 * math.sin(age * 10)))
                q.text(mx_, my_ + 40, "+%d" % self.result["win"], 24, "#ffffff", font=MONO)
        if m.seized:
            self.draw_over(p)
        # shake the whole picture (the thunk of a reel stopping)
        self.canvas.tag_raise("dy")
        c.move("all", px_, py_)
        self._moved = (px_, py_)
        self.draw_orb(c)

    def draw_chips(self, p, now):
        """Top left: the power-ups that run (with the seconds left), the free spins, and the banner with the news."""
        m = self.machine
        rows = []
        for kind, left, total in m.active_powerups():
            name, short, col, _v, _s, _t = meta.POWERUPS[kind]
            val = m.fx[kind][1]
            label = "%s %s%s" % (name, ("x%g" % val) if kind in ("frenzy", "lucky") else ("-%g%%" % val), "  %ds" % math.ceil(left))
            rows.append((label, col, left / max(1.0, total)))
        if m.free_left:
            rows.append(("Free spins: %d" % m.free_left, "#ff6bd6", 1.0))
        for j, (label, col, frac) in enumerate(rows[:5]):
            y = 8 + j * 24
            p.rect(8, y, 150, y + 20, "#0b0e16", col, 1)
            p.rect(9, y + 1, 9 + 140 * max(0.0, min(1.0, frac)), y + 19, mix(col, "#000000", .55))
            p.text(78, y + 10, label, 11, "#ffffff")
        if self.toasts:
            tt = self.toasts[0]
            age = now - tt["t0"]
            if age > 4.6:
                self.toasts.pop(0)
            else:
                slide = min(1.0, age / 0.3) if age < 4.2 else max(0.0, (4.6 - age) / 0.4)
                y = -34 + 42 * slide
                p.rect(318 - 230, y, 318 + 230, y + 30, "#0b0e16", tt["col"], 2)
                p.text(318, y + 15, tt["text"], 12, tt["col"])

    # ---------------------------------------------------------------- the loop
    def tick(self):
        if not self.ok():
            return
        now = time.perf_counter()
        dt = min(0.05, now - getattr(self, "_last", now))
        self._last = now
        busy = self.update(now, dt)
        self.machine.play_secs += min(1.0, now - getattr(self, "_play_t", now)) if hasattr(self, "_play_t") else 0.0
        self._play_t = now
        self.passive_income(now)
        try:
            self.draw_dyn_safe()
        except tk.TclError:
            return
        self.later(self.FRAME if busy else (33 if self.ambient() else 110), self.tick)

    def ambient(self):
        """Something that moves all the time (snow, an effect, an orb, a power-up) but is no reason for the full frame rate."""
        if self.calm():
            return bool(self.machine.orb)
        m = self.machine
        if self.phone_t > 0:
            return True
        return bool(m.skin in ("christmas", "neon", "retro", "royal", "midas", "cosmic", "singularity") or m.effects_on or m.orb or m.fx or m.free_left or self.toasts)

    # (body top, body bottom, trim dark, trim) by machine tier
    TIER_LOOK = (("#8c1424", "#4a0a14", GOLD_D, GOLD), ("#8c1424", "#4a0a14", GOLD_D, GOLD), ("#8c1424", "#4a0a14", "#a37a1a", "#f2c84a"),
                 ("#7a1230", "#3e0820", "#b8860b", "#ffd84a"), ("#12486e", "#08203a", "#2a8aaa", "#6ef0ff"), ("#4a5a6a", "#202a36", "#8a98a8", "#e0eef8"),
                 ("#5a4a7a", "#2a2040", "#b8a8d8", "#f0e6ff"), ("#8a6a10", "#4a3404", "#c9a227", "#ffe48a"), ("#0f4a5a", "#062a36", "#3ac8e0", "#bff4ff"),
                 ("#303038", "#101014", "#c8c8d8", "#ffffff"))
    SIGNS = (("LUCKY CLOVER", "#7dff8a"), ("LUCKY CLOVER", "#7dff8a"), ("LUCKY CLOVER II", "#7dff8a"), ("LUCKY CLOVER DELUXE", "#9dffb0"),
             ("LUCKY CLOVER NEON", "#6ef0ff"), ("LUCKY CLOVER CHROME", "#d8f0ff"), ("LUCKY CLOVER MARBLE", "#f0e6ff"),
             ("LUCKY CLOVER GOLD", "#ffe48a"), ("LUCKY CLOVER CRYSTAL", "#bff4ff"), ("LUCKY CLOVER PLATINUM", "#ffffff"))

    def sign(self):
        """The name on the sign and its colour: the machine gets bigger and better with the Machine nodes of the prestige web (a skin has its own sign)."""
        sk = meta.skin(self.machine.skin)
        if sk[0] != "classic":
            return sk[10], sk[11]
        return self.SIGNS[min(self.machine.machine_tier(), len(self.SIGNS) - 1)]

    def passive_income(self, now):
        """The generators and the interest: every half second the credits they made go on the machine (not while the reels turn).
        Also the automation of the prestige web: the auto lever and the auto buyer."""
        last = getattr(self, "_idle_t", now)
        m = self.machine
        if not m.seized:
            self.garden_background(now)
            self.fish_background(now)
            self.arcade_background(now)
        if self.spinning or m.seized:
            self._idle_t = now
            return
        if now - last >= 0.5:
            self._idle_t = now
            got = m.idle(min(now - last, 5.0))
            if m.loan is not None:
                ev = m.loan_check()
                if ev:
                    self.loan_event(ev)
            if got:
                self.shown_credits = m.credits
                self.achieve("peak", m.credits)
                self.refresh()
                if now - getattr(self, "_saved_t", 0.0) > 15:
                    self._saved_t = now
                    self.save()
        pb = m.pbonus()
        if now - getattr(self, "_stat_t", 0.0) > 4.0:
            self._stat_t = now
            self.report_stats()
        if self.auto_buyer and pb["autobuy"] and now - self._last_buy >= 0.6:
            self._last_buy = now
            uid = m.auto_buy()
            if uid:
                self.shown_credits = m.credits
                self.achieve("upgrades", len(m.owned))
                if uid in su.GEN_IDS:
                    self.achieve("income", m.generators())
                if uid == "omega":
                    self.achieve("golden")
                if m.maxed():
                    self.achieve("maxed")
                self.sfx("tick")
                self.refresh()
                if self.shop_open():
                    self.shop.refresh_cells()
        self.orb_update()
        self.craft_background(now)
        self.tickets_toast()
        lever = m.lever_secs()
        if self.auto_lever and lever > 0 and now - self._last_auto >= lever:
            self._last_auto = now
            if self.ok() and m.can_spin():
                self.spin()

    def draw_dyn_safe(self):
        k, ox, oy = self.view_k()
        key = (round(k, 3), round(ox), round(oy))
        if self._geom != key:                                              # the window changed size: draw the still picture again
            self._geom = key
            self.draw_static()
        self.draw_dyn()

    def update(self, now, dt):
        busy = False
        calm = self.calm()
        if self.update_phone(now, dt):
            busy = True
        # the reels
        if self.spinning and self.anim:
            t = now - self.t0
            for r, a in enumerate(self.anim):
                x = t / a["time"]
                k = self.ease(x)
                self.offsets[r] = a["from"] - a["dist"] * k
                if x >= 1.0:
                    if not self.stopped[r]:
                        self.stopped[r] = True
                        self.t_stop[r] = now
                        self.shake = 0.0 if calm or self.settings["noshake"] else 5.0
                        self.sfx("stop")
                    tau = t - a["time"]
                    if tau < self.BOUNCE_S and not calm:
                        self.offsets[r] = a["from"] - a["dist"] + .09 * math.exp(-9 * tau) * math.sin(32 * tau)
                    else:
                        self.offsets[r] = a["from"] - a["dist"]
            busy = True
            if all(self.stopped) and t >= max(a["time"] for a in self.anim) + (0.0 if calm else self.BOUNCE_S):
                for r in range(len(self.result["positions"])):
                    self.offsets[r] = float(self.result["positions"][r])
                self.land()
        # the shake
        if self.shake > 0.05:
            ang = now * 90
            self.shake_off = (math.sin(ang) * self.shake * self._unit(), math.cos(ang * 1.3) * self.shake * self._unit())
            self.shake *= math.exp(-dt * 14)
            busy = True
        else:
            self.shake = 0.0
            self.shake_off = (0.0, 0.0)
        # the numbers roll
        for name, target in (("disp_credits", self.shown_credits), ("disp_win", self.target_win())):
            cur = getattr(self, name)
            if abs(cur - target) > 0.5:
                step = max(1.0, abs(target - cur) * min(1.0, dt * 4.0)) if not calm else abs(target - cur)
                setattr(self, name, cur + math.copysign(min(step, abs(target - cur)), target - cur))
                busy = True
            else:
                setattr(self, name, float(target))
        # coins, sparks, popups
        g = 900.0
        for cn in self.coins[:]:
            cn["vy"] += g * dt
            cn["x"] += cn["vx"] * dt
            cn["y"] += cn["vy"] * dt
            cn["rot"] += cn["vr"] * dt
            floor = self.geo()["floor"]
            if cn["y"] > floor and cn["x"] > 140 and cn["x"] < 500:
                if cn["bounces"] < 1:
                    cn["bounces"] += 1
                    cn["vy"] *= -.35
                    cn["y"] = floor
                else:
                    self.coins.remove(cn)
                    self.tray = min(60, self.tray + 1)
            elif cn["y"] > H + 20:
                self.coins.remove(cn)
        for sp in self.sparks[:]:
            sp["life"] -= dt
            sp["vy"] += 300 * dt
            sp["x"] += sp["vx"] * dt
            sp["y"] += sp["vy"] * dt
            if sp["life"] <= 0:
                self.sparks.remove(sp)
        for pop in self.popups[:]:
            pop["age"] += dt
            if pop["age"] >= pop["life"]:
                self.popups.remove(pop)
        if self.big > 0:
            before = self.big
            self.big -= dt
            if int(before * 3) != int(self.big * 3) and not calm:
                gg = self.geo()
                self.firework(self.rng.uniform(gg["gx"], gg["gx"] + gg["gw"]), self.rng.uniform(gg["gy"] - 30, gg["gy"] + gg["gh"] * .66))
                if "fireworks" in self.machine.effects_on:                     # (the Fireworks effect: three more, all over the room)
                    for _ in range(3):
                        self.firework(self.rng.uniform(30, W - 30), self.rng.uniform(30, 300))
        if self.lever_t is not None:
            busy = True
        if self.coins or self.sparks or self.popups or self.big > 0:
            busy = True
        if (self.win_lines and not self.spinning) and not calm:
            busy = True                                                    # the glowing win
        return busy

    def target_win(self):
        if self.spinning or not self.result:
            return 0
        return self.result["win"]

    def _unit(self):
        return self.view_k()[0]

    def firework(self, x, y):
        col = self.rng.choice(("#ffd23f", "#ff6bd0", "#7dff8a", "#5ee8ff", "#ff7a1a"))
        for i in range(26):
            a = self.rng.uniform(0, 6.283)
            v = self.rng.uniform(60, 200)
            self.sparks.append({"x": x, "y": y, "vx": math.cos(a) * v, "vy": math.sin(a) * v - 40, "life": self.rng.uniform(.5, 1.1),
                                "max": 1.1, "r": self.rng.uniform(2, 3.6), "col": col})
        self.sfx("good2")

    def burst_coins(self, n):
        for _ in range(n):
            gg = self.geo()
            self.coins.append({"x": self.rng.uniform(gg["gx"] + 20, gg["gx"] + gg["gw"] - 20), "y": gg["gy"] + self.rng.uniform(-10, 30),
                               "vx": self.rng.uniform(-90, 90), "vy": self.rng.uniform(-420, -120), "rot": self.rng.uniform(0, 6.28),
                               "vr": self.rng.uniform(8, 18), "r": self.rng.uniform(8, 11), "bounces": 0})

    # ---------------------------------------------------------------- buttons
    def refresh(self):
        m = self.machine
        cr = int(self.shown_credits)
        self.info.config(text="Credits: %s      Bet per line: %s      Lines: %d      Total bet: %s" % (
            cr if cr < 10 ** 9 else short_number(cr), m.bet if m.bet < 10 ** 9 else short_number(m.bet), m.lines,
            m.total_bet() if m.total_bet() < 10 ** 9 else short_number(m.total_bet())))
        busy = self.spinning
        self.spin_btn.config(state="disabled" if busy or not m.can_spin() or m.seized else "normal")
        for b in (self.bet_dn, self.bet_up, self.max_btn):
            b.config(state="disabled" if busy else "normal")
        bits = ["Spins: %d" % m.spins, "Biggest win: %s" % self.short(m.biggest), "Played: %s" % self.short(m.spent), "Won: %s" % self.short(m.won)]
        if m.income() >= 1:
            bits.append("Income: %s a second" % short_number(int(m.income())))
        if m.pity_chance() > 0:
            bits.append("Luck boost: %d%% (%d dead spins)" % (round(m.pity_chance() * 100), m.loss_run))
        if m.transcends:
            bits.append("Transcends: %d" % m.transcends)
        if m.aether:
            bits.append("Aether: %d" % m.aether)
        self.stats.config(text="   \u00b7   ".join(bits))
        self.refresh_shop_buttons()

    @staticmethod
    def short(n):
        """A number for the small texts: whole up to 100 million, then 1.2B style."""
        n = int(n)
        return format(n, ",") if n < 10 ** 8 else short_number(n)

    def nav_items(self):
        """The buttons above the phone: [(key, label, colour, icon, badge text, the shop tab it opens)]. Upgrades and Skins are always there; the others
        come when there is something to open: Prestige after the first ascension (or when one is possible), Transcend once the Threshold is owned or
        after a transcend, Garden, Fishing and Crafting once they are unlocked."""
        m = self.machine
        ready = len(m.buyable())
        gain = m.token_gain()
        items = [("up", "Upgrades", "#e0a82a", "cog", ("%d ready" % ready) if ready else "", "up"),
                 ("skins", "Skins", "#c070e0", "star", "", "skins"),
                 ("stats", "Stats", "#e8e8f0", "percent", "", "stats")]
        if m.ascensions or m.tokens or gain:
            items.append(("web", "Prestige", "#58c878", "clover", ("+%d token%s" % (gain, "" if gain == 1 else "s")) if gain else ("%d token%s" % (m.tokens, "" if m.tokens == 1 else "s") if m.tokens else ""), "web"))
        if m.pbonus()["transcend"] or m.transcends or m.aether:
            items.append(("tr", "Transcend", "#5ec8ff", "n_transcend", ("+%d aether" % m.aether_gain()) if m.can_transcend() else ("%d aether" % m.aether if m.aether else ""), "tr"))
        if m.garden_open():
            items.append(("garden", "Garden", "#7ad04a", "n_garden", "", "garden"))
        if m.fish_open():
            items.append(("fish", "Fishing", "#4aa3ff", "n_fish", "", "fish"))
        if m.craft_open():
            items.append(("craft", "Crafting", "#d9a066", "n_craft", "", "craft"))
        if m.gacha_open():
            items.append(("shrine", "Shrine", "#ffe08a", "n_gacha", ("%d ticket%s" % (m.gacha.tickets, "" if m.gacha.tickets == 1 else "s")) if m.gacha.tickets else "", "shrine"))
        if m.arcade_open():
            items.append(("arcade", "Arcade", "#ffc83a", "n_arcade", ("%d chips" % int(m.arcade.chips)) if m.arcade.chips >= 1 else "", "arcade"))
        if m.house_open():
            items.append(("house", "House", "#c8553a", "n_house", ("%d \u03b1" % m.house.alpha) if m.house.alpha else "", "house"))
        return items

    def refresh_shop_buttons(self):
        """(The buttons are drawn on the machine every frame; this only makes sure the picture is redrawn when something about them changed.)"""
        self._nav_key = None

    # ---------------------------------------------------------------- the shop
    def open_shop(self, tab="up"):
        """The machine makes room for the shop (the upgrade grid and the prestige web); the machine keeps earning in the background."""
        from toolbox_app.tools import slots_shop
        if self.shop is None:
            self.shop = slots_shop.SlotsShop(self, self.main)
        self.left.pack_forget()
        self.shop.pack(fill="both", expand=True)
        self.shop.show(tab)
        self.shop.start()
        return True

    def close_shop(self):
        if self.shop is not None:
            self.shop.stop()
            self.shop.pack_forget()
        self.left.pack(side="left", fill="both", expand=True, padx=(4, 4), pady=4)
        self._geom = None
        self.refresh()
        return True

    def shop_open(self):
        return self.shop is not None and self.shop.winfo_manager() != ""

    def buy_upgrade(self, uid):
        """Buy an upgrade with credits (the shop calls this when you click one)."""
        if self.spinning:
            self.msg.config(text="Wait for the reels to stop.")
            return False
        m = self.machine
        paid = m.buy(uid)
        if paid is None:
            self.sfx("error")
            self.need_materials("upgrade", uid)
            return False
        self.shown_credits = m.credits
        self.sfx("buy")
        u = su.UPGRADE[uid]
        self.msg.config(text="Bought %s: %s" % (u["name"], u["desc"]))
        self.achieve("upgrades", len(m.owned))
        if uid in su.GEN_IDS:
            self.achieve("income", m.generators())
        if uid == "omega":
            self.achieve("golden")
        if m.maxed():
            self.achieve("maxed")
        self.report_stats()
        self.refresh()
        self.save()
        return True

    def buy_node(self, nid):
        """Spend Clover tokens on a node of the prestige web."""
        m = self.machine
        paid = m.buy_node(nid)
        if paid is None:
            self.sfx("error")
            self.need_materials("node", nid)
            return False
        self.sfx("good2")
        n = su.NODES[nid]
        self.msg.config(text="Prestige: %s. %s" % (n["name"], n["desc"]))
        self.achieve("nodes", len(m.nodes))
        self.achieve("mastery", sum(1 for k in m.nodes if su.NODES[k].get("optional")))
        if len(m.nodes) >= len(su.NODES) - 1:
            self.achieve("webmaster")
        self._geom = None                                   # (a Machine node can change how the machine looks)
        self.report_stats()
        self.refresh()
        self.save()
        return True

    def do_ascend(self):
        """The reset itself (the shop shows the flash and then calls this)."""
        m = self.machine
        before = m.token_gain()
        got = m.ascend()
        if not got:
            return 0
        self.shown_credits = m.credits
        self.disp_credits = float(m.credits)
        self.sfx("jackpot")
        self.msg.config(text="You ascended: +%d Clover tokens. A new run begins." % got)
        self.achieve("ascensions", m.ascensions)
        self.achieve("tokens", m.claimed)
        self._geom = None
        self.report_stats()
        self.refresh()
        self.save()
        return got

    def change_bet(self, d):
        if self.spinning:
            return False
        self.machine.bet_step(d)
        self.machine.set_bet(self.machine.bet)
        self.sfx("tick")
        self.win_lines, self.win_cells = [], set()
        self.refresh()
        return True

    def max_bet(self):
        if self.spinning:
            return False
        best = self.machine.max_bet()                       # all lines together: 75% of the credits
        self.machine.bet = best
        self.sfx("tick")
        self.refresh()
        return True

    # ---------------------------------------------------------------- the phone (loans), settings, game over
    def open_settings(self):
        if self.settings_dialog is not None and self.settings_dialog.alive():
            self.settings_dialog.win.lift()
            return self.settings_dialog
        self.settings_dialog = slots_dialogs.SettingsDialog(self)
        return self.settings_dialog

    def set_setting(self, key, value):
        self.settings[key] = value
        if key == "autorepay":
            self.machine.auto_repay = bool(value)
        self._geom = None
        self.save()

    # ---- the garden (the page itself is in slots_garden_ui.py; it grows in the background, also while the machine is on screen)
    def garden_changed(self):
        self.refresh()
        self.report_garden()
        self.save()
        if self.shop_open():
            self.shop.refresh_cells(force=True)

    def achieve_garden(self):
        self.report_garden()

    def report_garden(self):
        g = self.machine.garden
        a = self.achieve
        a("g_harvested", g.harvested)
        a("g_bred", g.bred)
        a("g_codex", len(g.codex))
        a("g_tier", g.best_tier)
        a("g_heir", sum(g.heir.values()) if isinstance(g.heir, dict) else 0)

    # ---- fishing (the page is in slots_fish_ui.py; the auto-fisher and the market run in the background)
    def fish_changed(self):
        self.refresh()
        self.report_fish()
        self.save()
        if self.shop_open():
            self.shop.refresh_cells(force=True)

    def report_fish(self):
        f = self.machine.fish
        a = self.achieve
        a("f_caught", f.fish_total)
        a("f_codex", f.codex_count())
        a("f_tier", f.best_tier_caught())
        a("f_coins", min(10 ** 15, f.coins_total))
        a("f_profit", max(0, int(f.market.profit)))
        a("f_chests", f.chests)
        a("f_streak", f.best_streak)
        a("f_asc", f.asc)

    def fish_background(self, now):
        m = self.machine
        if not m.fish_open():
            self._f_last = now
            return
        dt = min(5.0, max(0.0, now - getattr(self, "_f_last", now)))
        self._f_last = now
        if dt <= 0:
            return
        got = m.fish_tick(dt)
        if got:
            for c in got:
                if c["tier"] >= 4 or c["new"]:
                    nm = sf.BY_ID[c["fish"]][1]
                    self.toast("Auto-fisher caught: %s%s" % (nm, " (new!)" if c["new"] else ""), sf.TIER_COLORS[c["tier"] - 1])
            self.report_fish()
        if now - getattr(self, "_f_save", 0.0) > 20.0:
            self._f_save = now
            self.report_fish()

    # ---- the Arcade and the House (36.3; the pages are in slots_arcade_ui.py; the games play in the background)
    def arcade_changed(self):
        self.refresh()
        self.report_arcade()
        self.save()
        self.refresh_shop_buttons()

    def house_changed(self):
        self.refresh()
        self.report_arcade()
        self.save()
        self.refresh_shop_buttons()
        if self.shop_open():
            self.shop.refresh_cells(force=True)

    def report_arcade(self):
        a, hs = self.machine.arcade, self.machine.house
        ach = self.achieve
        ach("a_rounds", sum(a.rounds.values()))
        ach("a_chips", min(10 ** 15, int(a.chips_total)))
        ach("a_rewards", a.rewards)
        ach("h_bricks", hs.best_bricks)
        ach("h_alpha", hs.alpha_total)
        ach("h_reno", hs.renovations)

    def arcade_result(self, res):
        """A round by hand (or one that was watched): show the big rewards."""
        r, texts = res
        for t in texts:
            self.toast("Arcade reward: %s!" % t, "#ffe08a")
            self.sfx("sparkle")
        self.report_arcade()

    def arcade_background(self, now):
        m = self.machine
        if not m.arcade_open():
            self._a_last = now
            return
        dt = min(5.0, max(0.0, now - getattr(self, "_a_last", now)))
        self._a_last = now
        if dt > 0:
            for r, texts in m.arcade_tick(dt):
                for t in texts:
                    self.toast("Arcade reward: %s!" % t, "#ffe08a")
                    self.sfx("sparkle")
        if m.house_open():
            if m.house_work(dt):
                self.refresh_shop_buttons()
        if now - getattr(self, "_a_save", 0.0) > 15.0:
            self._a_save = now
            self.report_arcade()

    def craft_changed(self):
        self.refresh()
        self.report_craft()
        self.save()
        if self.shop_open():
            self.shop.refresh_cells(force=True)

    def gacha_changed(self):
        self.refresh()
        self.report_gacha()
        self.save()
        self.refresh_shop_buttons()

    def report_gacha(self):
        g = self.machine.gacha
        self.achieve("w_wishes", g.pulls)
        self.achieve("w_blessings", len(g.seen))
        self.achieve("w_five", g.five)

    def tickets_toast(self):
        """A Wish ticket was found (a big win, a harvest): say so."""
        n = self.machine.pop_tickets()
        if n:
            self.toast("Wish ticket found!" if n == 1 else "%d Wish tickets found!" % n, "#ffe08a")
            self.sfx("sparkle")
            self.refresh_shop_buttons()

    def report_craft(self):
        c = self.machine.crafting
        self.achieve("c_made", len(c.crafted))

    def craft_background(self, now):
        m = self.machine
        if not m.craft_open():
            self._c_last = now
            return
        dt = min(5.0, max(0.0, now - getattr(self, "_c_last", now)))
        self._c_last = now
        done = m.craft_tick(dt)
        if done:
            from toolbox_app import slots_craft as scr
            self.toast("Crafted: %s" % scr.TRINKET[done][1], scr.TIER_COLORS[scr.tier_of(done)])
            self.sfx("good")
            self.report_craft()
            self.refresh()

    def garden_background(self, now):
        m = self.machine
        if not m.garden_open():
            self._g_last = now
            return
        dt = min(5.0, now - getattr(self, "_g_last", now))
        self._g_last = now
        m.garden_tick(dt)
        if now - getattr(self, "_g_work", 0.0) > 1.0:
            self._g_work = now
            for r in m.garden_work():
                self.toast("Harvested %d %s" % (r["amount"], sg.mat_name(r["crop"])), sg.CROP[r["crop"]][8])
                self.report_garden()
            for k, b in enumerate(m.garden.bench):
                if b is not None and b["left"] <= 0 and not b.get("told"):
                    b["told"] = True
                    self.toast("The crossbreeding bench is done!", "#7dff8a")
                    self.sfx("good")

    def need_materials(self, kind, ident):
        """A purchase failed: when it is the materials that are missing, say so."""
        m = self.machine
        mats = m.mats_of(kind, ident)
        if mats and not m.has_mats(kind, ident):
            text = "Materials missing: " + ", ".join("%d %s (you have %d)" % (n, sg.mat_name(c), m.garden.mats.get(c, 0)) for c, n in mats.items())
            self.msg.config(text=text)
            if self.shop_open():
                self.shop.note(text)

    def open_phone(self):
        """Answer the phone: the loan window (a loan to take, or the loan you have)."""
        m = self.machine
        if m.seized or self.spinning:
            return None
        if m.loan is None and not m.can_borrow():
            return None
        if self.loan_dialog is not None and self.loan_dialog.alive():
            self.loan_dialog.win.lift()
            return self.loan_dialog
        self.sfx("tick")
        self.loan_dialog = slots_dialogs.LoanDialog(self)
        return self.loan_dialog

    def take_loan(self, index):
        m = self.machine
        got = m.take_loan(index)
        if got is None:
            self.sfx("error")
            return False
        amount, owed, spins = got
        self.shown_credits = m.credits
        self.msg.config(text="Vinnie lent you %s credits. Pay back %s within %d spins." % (short_number(amount), short_number(owed), spins))
        self.toast("Loan: %s credits. Pay back %s in %d spins." % (short_number(amount), short_number(owed), spins), "#ffd86b")
        self.sfx("coin")
        self.burst_coins(10)
        self.achieve("loans", 1, True)
        self.refresh()
        self.save()
        return True

    def repay_loan(self):
        m = self.machine
        paid = m.repay_loan()
        if paid is None:
            self.sfx("error")
            return False
        self.shown_credits = m.credits
        self.toast("Loan paid back: %s credits." % short_number(paid), "#7dff8a")
        self.msg.config(text="You paid back the loan. Vinnie is happy.")
        self.sfx("good")
        self.achieve("repaid", 1, True)
        self.refresh()
        self.save()
        return True

    def loan_event(self, ev):
        """What loan_check() found: 'repaid' (by itself) or 'seized' (game over)."""
        if ev == "repaid":
            self.shown_credits = self.machine.credits
            self.toast("Your loan was paid back by itself.", "#7dff8a")
            self.sfx("good")
            self.achieve("repaid", 1, True)
            self.refresh()
            self.save()
        elif ev == "seized":
            self.game_over()

    def game_over(self):
        """The spins ran out: the loan sharks take the machine. The overlay shows and a button starts again."""
        self.spinning = False
        self.auto_lever = False
        self._geom = None                                  # (draw the still picture again: the reels go away)
        for d in (self.loan_dialog, self.settings_dialog):
            if d is not None and d.alive():
                (d.close)()
        self.sfx("error")
        self.msg.config(text="The loan sharks took your slot machine. Game over.")
        self.show_over_button()
        self.refresh()
        self.save()

    def show_over_button(self):
        if self.over_btn is None:
            self.over_btn = tk.Button(self.canvas, text="Start over", font=(FONT, 14, "bold"), bg="#c8202f", fg="#ffffff", activebackground="#e8404f",
                                      activeforeground="#ffffff", relief="raised", bd=3, padx=18, pady=6, command=self.reset_machine)
        self.over_btn.place(relx=0.5, rely=0.74, anchor="center")

    def reset_machine(self):
        """Start the slot machine from nothing (after a game over, or from the settings). Settings, unlocks and achievements stay."""
        old = self.machine
        self.machine = old.fresh()
        self.machine.auto_repay = self.settings["autorepay"]
        if self.over_btn is not None:
            self.over_btn.place_forget()
        self.result, self.anim = None, None
        self.spinning = False
        self.win_lines, self.win_cells, self.win_runs = [], set(), {}
        self.coins, self.sparks, self.popups, self.toasts = [], [], [], []
        self.big, self.tray, self.phone_t = 0.0, 0, 0.0
        self.shown_credits = self.machine.credits
        self.disp_credits = float(self.machine.credits)
        self.disp_win = 0.0
        self.offsets = [float(p) for p in self.machine.positions]
        self.auto_lever = self.auto_buyer = False
        if self.shop_open():
            self.close_shop()
        if self.shop is not None:
            try:
                self.shop.refresh_cells(force=True)
            except tk.TclError:
                pass
        self._geom = None
        self.msg.config(text="A fresh machine. Pull the lever (or press SPIN / Space).")
        self.apply_folds()
        self.refresh()
        self.save()
        return True

    # ---------------------------------------------------------------- the spin
    def achieve(self, key, value=1, add=False):
        try:
            self.tool.note("slots", key, value, add)
        except Exception:                                    # noqa: BLE001 - (not inside the arcade: nothing to tell)
            pass


    # ---------------------------------------------------------------- the news, the stats for the achievements
    def toast(self, text, col="#ffd86b"):
        """A banner on the machine (and in the shop) for a few seconds."""
        self.toasts.append({"text": text, "col": col, "t0": time.perf_counter()})
        self.toasts = self.toasts[-6:]
        if self.toasts and len(self.toasts) == 1:
            self.toasts[0]["t0"] = time.perf_counter()
        try:
            self.msg.config(text=text)
        except tk.TclError:
            pass
        if self.shop_open():
            self.shop.note(text)

    def handle_news(self):
        m = self.machine
        for kind, ident in m.pop_news():
            if kind == "unlock":
                slots_unlocks.add([ident])
                u = meta.UNLOCK_BY_ID[ident]
                self.toast("Unlocked for the Toolbox: %s" % u[1], "#ffd86b")
                self.sfx("good2")
            elif kind == "skin":
                self.toast("New skin: %s (pick it under Skins)" % meta.SKIN_BY_ID[ident][1], "#7fdcff")
                self.sfx("good")
            elif kind == "effect":
                self.toast("New effect: %s (it is switched on; see Skins)" % meta.EFFECT_BY_ID[ident][1], "#c58bff")
                self.sfx("good")

    def report_stats(self):
        """Tell the achievements what was reached (it only keeps the best, so calling this often is fine) and show what was unlocked."""
        m = self.machine
        self.handle_news()
        a = self.achieve
        a("upgrades", len(m.owned))
        a("transcends", m.transcends)
        a("giga", len(m.giga))
        a("aether", m.aether_all)
        a("orbs", m.orbs_taken)
        a("orb_kinds", len(m.orb_kinds))
        a("skins", len(m.skins))
        a("effects", len(m.effects))
        a("xmas", m.xmas_spins)
        a("unlocks", len(m.unlocked))
        a("winrun", m.win_run)
        a("nodes", len(m.nodes))
        a("mastery", sum(1 for k in m.nodes if su.NODES[k].get("optional")))
        a("grid_cols", m.cols)
        a("grid_cells", m.cols * m.rows)
        a("symbols", len(m.symbols))
        a("games_lost", m.games_lost)

    # ---------------------------------------------------------------- the power-up orbs
    def orb_update(self):
        m = self.machine
        was = m.orb
        new = m.orb_tick()
        if new is not None and was is None:
            name = meta.POWERUPS[new["kind"]][0]
            self.sfx("tick")
            self.toast("A power-up is floating around: %s! Click it." % name, meta.POWERUPS[new["kind"]][2])

    ORB_ZONES = ((560, 50, 610, 100), (596, 240, 612, 320), (40, 470, 92, 490))      # where the centre of an orb may float on the machine (machine units)

    def orb_spot(self, cv):
        """On the machine an orb floats beside it, never over the grid or the numbers: its place in pixels (None on the other canvases)."""
        m = self.machine
        if cv is not self.canvas or m.orb is None:
            return None
        orb = m.orb
        zi = int(orb["x"] * 2.999)
        x0, y0, x1, y1 = self.ORB_ZONES[zi % len(self.ORB_ZONES)]
        u = (orb["x"] * 3.0) % 1.0
        k, ox, oy = self.view_k()
        return ox + (x0 + (x1 - x0) * u) * k, oy + (y0 + (y1 - y0) * orb["y"]) * k

    def orb_try(self, cv, e):
        """A click on a canvas: True when it hit the orb (the orb was used then)."""
        m = self.machine
        if m.orb is None:
            return False
        try:
            vx, vy = cv.canvasx(0), cv.canvasy(0)
            x, y = cv.canvasx(e.x), cv.canvasy(e.y)
            ox, oy = slots_fx.orb_box(cv.winfo_width(), cv.winfo_height(), m.orb, m.clock(), vx, vy, self.orb_spot(cv))
        except tk.TclError:
            return False
        if math.hypot(x - ox, y - oy) > slots_fx.ORB_R + 14:
            return False
        self.take_orb()
        return True

    def draw_orb(self, cv):
        m = self.machine
        if m.orb is None:
            cv.delete("orb")
            return
        slots_fx.draw_orb(cv, m.orb, m.clock(), "orb", cv.canvasx(0), cv.canvasy(0), at=self.orb_spot(cv))

    def take_orb(self):
        m = self.machine
        res = m.take_orb()
        if not res:
            return False
        name = meta.POWERUPS[res["kind"]][0]
        text = "%s! %s" % (name, res["text"])
        if res["gain"]:
            text += "  +%s credits." % short_number(res["gain"])
            self.shown_credits = m.credits
        self.toast(text, meta.POWERUPS[res["kind"]][2])
        self.sfx("orb")
        if not self.calm():
            self.burst_coins(12)
            gg = self.geo()
            self.firework(self.rng.uniform(gg["gx"], gg["gx"] + gg["gw"]), self.rng.uniform(gg["gy"] - 30, gg["gy"] + gg["cell"]))
        self.report_stats()
        self.refresh()
        self.save()
        if self.shop_open():
            self.shop.refresh_cells(force=True)
            self.shop.refresh()
        return True

    # ---------------------------------------------------------------- skins and effects
    def set_skin(self, sid):
        m = self.machine
        if not m.set_skin(sid):
            self.sfx("error")
            return False
        self._geom = None
        self.sfx("tick")
        self.save()
        return True

    def toggle_effect(self, eid):
        if not self.machine.toggle_effect(eid):
            self.sfx("error")
            return False
        self.sfx("tick")
        self.save()
        return True

    # ---------------------------------------------------------------- Transcend, the giga upgrades and the finale
    def do_transcend(self):
        """The big reset itself (the shop shows the flash and then calls this)."""
        m = self.machine
        got = m.transcend()
        if not got:
            return 0
        self.shown_credits = m.credits
        self.disp_credits = float(m.credits)
        self.sfx("transcend")
        self.toast("You transcended: +%d Aether. Everything starts again." % got, "#b9b9ff")
        self._geom = None
        self.report_stats()
        self.refresh()
        self.save()
        if m.finale_pending:
            self.later(1200, self.play_finale)
        return got

    def buy_giga(self, gid):
        m = self.machine
        paid = m.buy_giga(gid)
        if paid is None:
            self.sfx("error")
            self.need_materials("giga", gid)
            return False
        g = meta.GIGA_BY_ID[gid]
        self.sfx("jackpot" if len(m.giga) == len(meta.GIGA) else "good2")
        self.toast("%s: %s" % (g[1], g[4]), "#b9b9ff")
        self.report_stats()
        self._geom = None
        self.refresh()
        self.save()
        return True

    def play_finale(self, replay=False):
        """The special animation of the 10th Transcend (also from the Transcend screen once it was seen)."""
        if self.finale is not None or not self.ok():
            return False
        self.fin_canvas = tk.Canvas(self.frame, bg="#000000", highlightthickness=0, cursor="hand2")
        self.fin_canvas._own_bg = True
        self.fin_canvas.place(x=0, y=0, relwidth=1, relheight=1)
        tk.Misc.lift(self.fin_canvas)                # (a Canvas has its own lift: tag_raise)
        text = "Unlocked for the Toolbox: the rainbow logo" if "logo_rgb" in self.machine.unlocked and not replay else ""
        self.finale = slots_fx.Finale(self.fin_canvas, self.end_finale, self.calm(), text)
        self.sfx("transcend")
        self.finale.start()
        return True

    def end_finale(self):
        m = self.machine
        m.finale_seen, m.finale_pending = True, False
        self.finale = None
        try:
            self.fin_canvas.destroy()
        except tk.TclError:
            pass
        self.fin_canvas = None
        self.achieve("transcends", m.transcends)
        self.save()
        self.refresh()

    def spin(self):
        if self.spinning or not self.ok():
            return False
        m = self.machine
        if m.seized:
            return False
        if not m.can_spin():
            self.msg.config(text="Not enough credits. Lower the bet, or answer the phone." if self.machine.can_borrow() else "Not enough credits. Lower the bet.")
            self.sfx("error")
            return False
        before = list(m.positions)
        self.offsets = (self.offsets + [0.0] * m.cols)[:m.cols]
        result = m.spin()
        self.achieve("spins", 1, True)
        self.achieve("bet", m.total_bet())
        self.spinning = True
        self.win_lines, self.win_cells = [], set()
        self.big = 0.0
        self.result = result
        self.shown_credits = result["credits"] - result["win"]
        self.msg.config(text="Spinning...")
        calm = self.calm()
        self.anim = []
        for r in range(m.cols):
            length = len(m.strips[r])
            extra = (before[r] - result["positions"][r]) % length
            speed = slots_dialogs.SPEED_FACTOR[self.settings["speed"]]
            loops = 0 if calm or speed < 0.2 else 3 + r * 2
            base = 0.25 + 0.1 * r if calm else 1.0 + r * min(0.5, 1.2 / max(1, m.cols - 1))
            self.anim.append({"from": float(before[r]), "dist": loops * length + extra, "time": max(0.04, base * speed) if speed < 1.0 else base})
        self.stopped = [False] * m.cols
        self.t_stop = [0.0] * sm.MAX_COLS
        self.t0 = time.perf_counter()
        self.lever_t = None if calm else self.t0
        self.sfx("lever")
        self.later(120, lambda: self.sfx("spin"))
        if not calm and self.rng.random() < .3:                              # a few lucky sparks from the top of the machine
            for _ in range(18):
                self.sparks.append({"x": self.rng.uniform(150, 490), "y": 96, "vx": self.rng.uniform(-80, 80), "vy": self.rng.uniform(-160, -40),
                                    "life": .8, "max": .8, "r": 2.6, "col": "#ffe48a"})
        self.refresh()
        return True

    @staticmethod
    def ease(x):
        x = max(0.0, min(1.0, x))
        return 1 - (1 - x) ** 3

    def land(self):
        res = self.result
        self.spinning = False
        self.machine.set_bet(self.machine.bet)                   # the credits changed: the bet stays within 75% of them
        self.shown_credits = res["credits"]
        self.win_lines = [w[0] for w in res["wins"]]
        self.win_cells = set()
        self.win_runs = {}
        for n, symbols, win in res["wins"]:
            self.win_runs[n] = len(symbols)
            for (row, col) in self.machine.patterns[n][:len(symbols)]:
                self.win_cells.add((row, col))
        self.win_t0 = time.perf_counter()
        calm = self.calm()
        if res["win"]:
            names = ", ".join("%s" % SYMBOL_NAMES[w[1][0]] for w in res["wins"][:3])
            self.msg.config(text="You won %s!  (%s)" % (self.short(res["win"]), names))
            ratio = res["win"] / float(max(1, self.machine.total_bet()))
            self.achieve("biggest", res["win"])
            if ratio >= self.JACKPOT_X:
                self.achieve("jackpot")
            if ratio >= self.BIG_X:
                self.achieve("big")
            if not calm:
                self.burst_coins(int(min(70, 6 + ratio * 1.6)))
                x, y = self.cell_xy(1, 1)
                self.popups.append({"x": x, "y": y, "text": "+" + self.short(res["win"]), "age": 0.0, "life": 1.4})
                self.sfx("shower_big" if ratio >= 12 else "shower")
            else:
                self.sfx("coin")
            if ratio >= self.JACKPOT_X:
                self.big_kind, self.big, self.big_t0 = "jackpot", 3.2, self.win_t0
                self.sfx("jackpot")
            elif ratio >= self.BIG_X:
                self.big_kind, self.big, self.big_t0 = "big", 2.2, self.win_t0
                self.sfx("jackpot" if ratio >= 25 else "good")
            else:
                self.sfx("good")
        else:
            self.msg.config(text="No win this time." + ("  Cashback: %d." % res["cash"] if res.get("cash") else ""))
        if res.get("pity"):
            self.msg.config(text=self.msg.cget("text") + "  Soft pity: your luck broke a streak of %d dead spins." % res["pity"])
            self.toast("Luck turned: a win after %d dead spins" % res["pity"], "#8fe3ff")
            self.achieve("pity", 1, True)
        if res.get("bonus"):
            self.msg.config(text=self.msg.cget("text") + "  Spin bonus: +%s." % short_number(res["bonus"]))
        if res.get("lucky"):
            self.msg.config(text=self.msg.cget("text") + "  Lucky spin: doubled!")
            self.achieve("lucky", 1, True)
        if res.get("jackpot"):
            self.msg.config(text=self.msg.cget("text") + "  Jackpot chance: x5!")
            self.achieve("mult5", 1, True)
        if res.get("combo"):
            self.msg.config(text=self.msg.cget("text") + "  Combo +%g%%." % round(res["combo"] * 100, 1))
        if res.get("streak"):
            self.msg.config(text=self.msg.cget("text") + "  Streak +%g%%." % round(res["streak"] * 100, 1))
        if res.get("free"):
            self.msg.config(text=self.msg.cget("text") + "  Free spin!")
            self.achieve("freespins", 1, True)
        if res.get("refund"):
            self.msg.config(text=self.msg.cget("text") + "  Insurance: +%s." % short_number(res["refund"]))
        self.achieve("peak", self.machine.credits)
        self.report_stats()
        self.refresh()
        self.save()
        if self.machine.seized or res.get("loan") == "seized":
            self.game_over()
        elif res.get("loan") == "repaid":
            self.loan_event("repaid")
        if not self.machine.can_spin() and not self.machine.seized:
            self.msg.config(text=self.msg.cget("text") + ("  You can't bet any more: answer the phone." if self.machine.can_borrow() else "  You can't bet any more."))
