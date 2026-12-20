"""The Slot machine (in the Mini arcade): a dark little room, a red cabinet with a 3x3 grid like a modern roguelike slot machine
(rows, columns and diagonals all win), a lever you pull, reels that blur, stop one by one with a thunk and a bounce, glowing
winning patterns, a shower of coins, and fireworks for the big ones. Only pretend credits. The rules are in toolbox_app/silly_more.py."""
import math
import random
import time
import tkinter as tk

from toolbox_app import access, arcade_audio, dpi
from toolbox_app import silly_more as sm
from toolbox_app import slots_upgrades as su
from toolbox_app.silly_base import App

W, H = 640, 520                                            # the machine is drawn in these units and scaled to the window
CELL = 94
GX, GY = 177, 150                                          # top-left of the 3x3 grid
BODY = (130, 22, 506, 494)
PANEL = "#12070a"                                          # the dark panel above and below the grid (symbols are covered with it)
GOLD, GOLD_D, GOLD_L = "#e8b93a", "#8a6614", "#ffe48a"
LEVER = (534, 262)                                         # where the lever turns
LEVER_LEN = 104
SYMBOL_NAMES = {"cherry": "Cherry", "lemon": "Lemon", "orange": "Orange", "clover": "Clover", "bell": "Bell", "bar": "BAR",
                "seven": "Seven", "diamond": "Diamond"}
SYMBOL_COLOR = {"cherry": "#d62828", "lemon": "#ffe14d", "orange": "#ff8c1a", "clover": "#2fbf4a", "bell": "#f5c542",
                "bar": "#2a2a2a", "seven": "#ff2a2a", "diamond": "#59d8ff"}
PATTERN_COLORS = ("#ffd23f", "#ff6b6b", "#4aa3ff", "#7bd88f", "#c78bff", "#ff9a3c", "#5ee8ff", "#ff7ad9")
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

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.machine = sm.SlotMachine()
        saved = tool.cfg.get("slots")
        self.machine.load(saved)
        self.shop = None
        self.auto_lever = bool(isinstance(saved, dict) and saved.get("auto_lever"))
        self.auto_buyer = bool(isinstance(saved, dict) and saved.get("auto_buyer"))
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
        self.flash = 0
        self.stopped = [True, True, True]
        self.t_stop = [0.0, 0.0, 0.0]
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
        self.lines_dn = tk.Button(bar, text="Patterns -", command=lambda: self.change_lines(-1))
        self.lines_dn.pack(side="left", padx=(10, 2))
        self.lines_up = tk.Button(bar, text="Patterns +", command=lambda: self.change_lines(1))
        self.lines_up.pack(side="left", padx=2)
        self.refill_btn = tk.Button(bar, text="Refill credits", command=self.refill, state="disabled")
        self.refill_btn.pack(side="left", padx=10)
        self.sound_on = tk.BooleanVar(value=bool(tool.cfg.get("arcade_sound", True)))
        arcade_audio.set_enabled(self.sound_on.get())
        tk.Checkbutton(bar, text="Sound", variable=self.sound_on, command=self.sound_changed).pack(side="right")
        tk.Label(left, text="Fake money only. Nothing here is real.", fg="#888888", anchor="w").pack(fill="x")
        self.main = main
        self.left = left
        right = tk.Frame(main)
        self.right = right
        right.pack(side="left", anchor="n", pady=8)
        sw = tk.Frame(right)
        sw.pack(anchor="w", fill="x")
        self.shop_btn = tk.Button(sw, text="Upgrades", command=lambda: self.open_shop("up"))
        self.shop_btn.pack(side="left", padx=(0, 2))
        self.prestige_btn = tk.Button(sw, text="Prestige web", command=lambda: self.open_shop("web"))
        self.prestige_btn.pack(side="left")
        self.side = tk.Frame(right)
        self.side.pack(anchor="w", fill="x", pady=(6, 0))
        pay = self.pay_frame = tk.Frame(self.side)
        tk.Label(pay, text="What a pattern pays", font=(FONT, 10, "bold")).pack(anchor="w")
        self.pay_note = tk.Label(pay, text="", fg="#888888", justify="left", wraplength=dpi.px(190))
        self.pay_note.pack(anchor="w")
        table = tk.Frame(pay)
        table.pack(anchor="w", pady=(4, 0))
        self._mini = []
        self.pay_labels = {}
        for r, name in enumerate(reversed(sm.SYMBOLS)):
            mini = tk.Canvas(table, width=dpi.px(30), height=dpi.px(28), highlightthickness=0)
            mini.grid(row=r, column=0, pady=1)
            self._mini.append((mini, name))
            lab = tk.Label(table, text="", anchor="w")
            lab.grid(row=r, column=1, sticky="w", padx=4)
            self.pay_labels[name] = lab
        self.two_label = tk.Label(pay, text="", fg="#888888", justify="left", wraplength=dpi.px(190))
        self.two_label.pack(anchor="w", pady=(6, 0))
        tk.Label(pay, text="Rows, columns and both diagonals all count. Every pattern you turn on is one more bet.", fg="#888888",
                 justify="left", wraplength=dpi.px(190)).pack(anchor="w", pady=(2, 0))
        self.pay_frame.pack(anchor="w", fill="x")
        self.stats = tk.Label(right, text="", fg="#888888", justify="left")
        self.stats.pack(anchor="w", pady=(10, 0))
        self._key_ids = []
        top = tool.winfo_toplevel()
        for seq in ("<space>", "<Return>"):
            self._key_ids.append((top, seq, top.bind(seq, self.on_key, add="+")))
        self.draw_minis()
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
        return arcade_audio.play(name)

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
        self.tool.cfg["slots"] = st
        self.tool.save()

    def draw_minis(self):
        for mini, name in self._mini:
            mini.delete("all")
            draw_symbol(Pen(mini, 1.0), name, dpi.px(15), dpi.px(14), dpi.px(26))

    # ---------------------------------------------------------------- geometry
    def view_k(self):
        c = self.canvas
        w, h = max(80, c.winfo_width()), max(60, c.winfo_height())
        k = min(w / float(W), h / float(H))
        return k, (w - W * k) / 2.0, (h - H * k) / 2.0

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
        c.create_rectangle(0, 0, w, h, fill="#030805", outline="", tags="st")
        for i in range(16):                                              # the room: a wall that gets lighter towards the lamp
            y0 = i * H / 16.0
            p.rect(0, y0, W, y0 + H / 16.0 + 1, mix("#06130c", "#020503", i / 15.0))
        p.poly([(300, 0), (340, 0), (600, 520), (40, 520)], "#2a3a1c", stipple="gray12")          # the cone of light from the lamp
        p.poly([(310, 0), (330, 0), (440, 520), (200, 520)], "#4a5a2a", stipple="gray12")
        p.line([(320, 0), (320, 10)], "#222a20", 2)
        p.oval(310, 8, 330, 24, "#e8d890", "#7a7040", 2)
        for i in range(7):                                               # the grate floor
            p.line([(0, 496 + i * 4), (W, 496 + i * 4)], "#0b1a10", 1)
        for i in range(0, W, 28):
            p.line([(i, 496), (i - 18, 520)], "#0b1a10", 1)
        x0, y0, x1, y1 = BODY                                            # the cabinet
        p.rect(x0 - 6, y0 - 6, x1 + 6, y1 + 6, "#0a0405")
        tier = self.machine.machine_tier()
        top_c, bot_c, trim_d, trim = self.TIER_LOOK[min(tier, len(self.TIER_LOOK) - 1)]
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
        p.rect(x0 + 22, y0 + 22, x1 - 22, 86, "#16260f", GOLD, 1)
        title, tcol = self.sign()
        p.text(318, 65, title, 24 if len(title) < 15 else 19, "#06210a", anchor="center")
        p.text(316, 63, title, 24 if len(title) < 15 else 19, tcol, anchor="center")
        draw_symbol(p, "clover", x0 + 50, 63, 26)                                   # inside the sign, not over its frame
        draw_symbol(p, "clover", x1 - 50, 63, 26)
        p.rect(x0 + 18, 96, x1 - 18, GY, PANEL, GOLD_D, 2)                           # the hood above the grid (the numbers go here)
        p.rect(x0 + 18, GY + 3 * CELL, x1 - 18, GY + 3 * CELL + 52, PANEL, GOLD_D, 2)   # the tray below it
        p.rect(GX - 12, GY - 12, GX + 3 * CELL + 12, GY + 3 * CELL + 12, GOLD_D)
        p.rect(GX - 8, GY - 8, GX + 3 * CELL + 8, GY + 3 * CELL + 8, GOLD)
        p.rect(GX - 4, GY - 4, GX + 3 * CELL + 4, GY + 3 * CELL + 4, "#1a0a0e")
        # the poster with the patterns (left)
        p.rect(10, 100, 120, 440, "#1a1208", GOLD_D, 3)
        p.rect(14, 104, 116, 436, "#241a0c")
        p.text(65, 120, "PATTERNS", 13, GOLD_L)
        p.line([(22, 132), (108, 132)], GOLD_D, 2)
        p.text(65, 424, "any 3 in a pattern win", 8, "#a89860", bold=False)
        # the lever's housing (right)
        lx, ly = LEVER
        p.rect(lx - 30, ly - 24, lx + 6, ly + 24, "#2a2a30", "#101014", 3)
        p.rect(lx - 26, ly - 20, lx + 2, ly + 20, "#4a4a55", "#2a2a30", 2)
        p.circle(lx - 12, ly, 8, "#7a7a88", "#1a1a20", 2)
        gk = int(3 * CELL * k)
        self.reels.config(width=gk, height=gk)
        c.create_window(ox + GX * k, oy + GY * k, window=self.reels, anchor="nw", width=gk, height=gk, tags="st")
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
        k, ox, oy = self.view_k()
        x, y = (e.x - ox) / k, (e.y - oy) / k
        kx, ky = self.lever_knob()
        lx, ly = LEVER
        d_knob = math.hypot(x - kx, y - ky)
        t = max(0.0, min(1.0, ((x - lx) * (kx - lx) + (y - ly) * (ky - ly)) / float(LEVER_LEN ** 2)))
        d_arm = math.hypot(x - (lx + (kx - lx) * t), y - (ly + (ky - ly) * t))
        if d_knob < 26 or d_arm < 12:
            self.spin()

    def on_motion(self, e):
        k, ox, oy = self.view_k()
        x, y = (e.x - ox) / k, (e.y - oy) / k
        kx, ky = self.lever_knob()
        try:
            self.canvas.config(cursor="hand2" if math.hypot(x - kx, y - ky) < 26 else "")
        except tk.TclError:
            pass

    def cell_xy(self, row, col):
        return GX + (col + .5) * CELL, GY + (row + .5) * CELL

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
        calm = access.reduce_motion()
        m = self.machine
        # ---- the grid: three reels, drawn on their own little canvas (it cuts off what is outside the window, like a real reel)
        k, ox, oy = self.view_k()
        self.reels.delete("dy")
        ps = Pen(self.reels, k, -GX * k, -GY * k, "dy")
        for r in range(3):
            x0 = GX + r * CELL
            ps.rect(x0, GY, x0 + CELL, GY + 3 * CELL, "#f1e9d4")
            o = self.offsets[r]
            strip = m.strips[r]
            n = len(strip)
            speed = 0.0
            if self.anim and not self.stopped[r]:
                a = self.anim[r]
                x = (now - self.t0) / a["time"]
                speed = 0.0 if x >= 1 else a["dist"] * 3 * (1 - x) ** 2 / a["time"]       # cells per second
            blur = speed > 7.0
            first = int(math.floor(o)) - 3
            for i in range(first, first + 8):
                yc = GY + CELL * 1.5 + (i - o) * CELL
                if yc + CELL / 2 <= GY or yc - CELL / 2 >= GY + 3 * CELL:
                    continue
                name = strip[i % n]
                row = int(round((yc - GY) / CELL - .5))
                glow = (not self.spinning) and (row, r) in self.win_cells
                if glow:
                    pulse = .5 + .5 * math.sin((now - self.win_t0) * 9.0)
                    ps.rect(x0 + 3, yc - CELL / 2 + 3, x0 + CELL - 3, yc + CELL / 2 - 3, mix("#fff2b0", "#ffd23f", pulse), "#ff9a1a", 2)
                else:
                    ps.rect(x0 + 2, yc - CELL / 2 + 2, x0 + CELL - 2, yc + CELL / 2 - 2, "#f7f0de", "#d8cdb0", 1)
                if blur:
                    col = SYMBOL_COLOR[name]
                    ps.rect(x0 + CELL * .26, yc - CELL * .46, x0 + CELL * .74, yc + CELL * .46, mix(col, "#f7f0de", .55))
                    ps.rect(x0 + CELL * .36, yc - CELL * .46, x0 + CELL * .64, yc + CELL * .46, mix(col, "#f7f0de", .3))
                    ps.rect(x0 + CELL * .46, yc - CELL * .46, x0 + CELL * .54, yc + CELL * .46, mix(col, "#ffffff", .2))
                else:
                    sc = CELL * (0.92 + (0.10 * (.5 + .5 * math.sin((now - self.win_t0) * 9.0)) if glow else 0))
                    draw_symbol(ps, name, x0 + CELL / 2, yc, sc, t)
            # the roundness of a real reel: darker towards the top and bottom edge
            ps.rect(x0, GY, x0 + CELL, GY + 16, "#000000", stipple="gray50")
            ps.rect(x0, GY + 16, x0 + CELL, GY + 34, "#000000", stipple="gray25")
            ps.rect(x0, GY + 3 * CELL - 16, x0 + CELL, GY + 3 * CELL, "#000000", stipple="gray50")
            ps.rect(x0, GY + 3 * CELL - 34, x0 + CELL, GY + 3 * CELL - 16, "#000000", stipple="gray25")
            if self.t_stop[r] and now - self.t_stop[r] < 0.12:             # a flash as the reel hits its stop
                ps.rect(x0, GY, x0 + CELL, GY + 3 * CELL, "#ffffff", stipple="gray12")
            if r:
                ps.rect(x0 - 2, GY, x0 + 2, GY + 3 * CELL, GOLD_D)
        for rr in (1, 2):
            ps.rect(GX, GY + rr * CELL - 1, GX + 3 * CELL, GY + rr * CELL + 1, "#3a2a10", stipple="gray50")
        x0b, y0b, x1b, y1b = BODY
        # ---- the lines of a win, over the grid
        if self.win_lines and not self.spinning:
            for j, n in enumerate(self.win_lines):
                cells = sm.PATTERNS[n]
                pts = []
                for (row, col) in cells:
                    pts += list(self.cell_xy(row, col))
                pulse = .5 + .5 * math.sin((now - self.win_t0) * 8.0 + j)
                col = PATTERN_COLORS[n % len(PATTERN_COLORS)]
                ps.line([(pts[i], pts[i + 1]) for i in range(0, len(pts), 2)], "#000000", 8)
                ps.line([(pts[i], pts[i + 1]) for i in range(0, len(pts), 2)], mix(col, "#ffffff", pulse * .6), 4)
                for q in range(2):                                         # sparks running along the line
                    f = ((now - self.win_t0) * 1.4 + q * .5) % 1.0
                    seg = min(1, int(f * 2))
                    g = f * 2 - seg
                    a_, b_ = cells[seg], cells[seg + 1]
                    ax, ay = self.cell_xy(*a_)
                    bx, by = self.cell_xy(*b_)
                    ps.circle(ax + (bx - ax) * g, ay + (by - ay) * g, 5, "#ffffff")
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
            elif self.spinning and not calm:
                on = int(t * 12 + i) % 3 == 0
            else:
                on = (int(t * 3) + i) % 4 == 0 if not calm else i % 4 == 0
            p.circle(bx, by, 4.5, "#ffe58a" if on else "#6a4a10", "#2a1a04", 1)
            if on:
                p.circle(bx, by, 7, "#ffcc33", stipple="gray25")
        # ---- the numbers in the hood
        for i, (label, value, col) in enumerate((("CREDITS", int(round(self.disp_credits)), "#7dff8a"), ("BET", m.total_bet(), "#ffb000"),
                                                 ("WIN", int(round(self.disp_win)), "#ff6bd0" if self.disp_win else "#a05a8a"))):
            bx = 144 + i * 120
            p.rect(bx, 104, bx + 112, 144, "#000000", GOLD_D, 2)
            p.text(bx + 56, 112, ("BET  (%d x %d)" % (m.bet, m.lines)) if label == "BET" else label, 9, "#8a7a50")
            p.text(bx + 56, 129, short_number(value), 21, col, font=MONO)
        # ---- the patterns poster
        for n in range(len(sm.PATTERNS)):
            col_i, row_i = n % 2, n // 2
            px0, py0 = 22 + col_i * 46, 142 + row_i * 70
            on = n < m.lines
            hit = (not self.spinning) and n in self.win_lines
            flash = hit and int((now - self.win_t0) * 6) % 2 == 0
            p.rect(px0, py0, px0 + 40, py0 + 40, "#ffefa0" if flash else ("#0c0c0a" if on else "#14120c"), PATTERN_COLORS[n] if on else "#3a3220", 2)
            for rr in range(3):
                for cc in range(3):
                    cx_, cy_ = px0 + 7 + cc * 13, py0 + 7 + rr * 13
                    lit = (rr, cc) in sm.PATTERNS[n]
                    p.circle(cx_, cy_, 3.6 if lit else 2.2, (PATTERN_COLORS[n] if on else "#4a4430") if lit else "#2a2618")
            p.text(px0 + 20, py0 + 53, str(n + 1), 9, PATTERN_COLORS[n] if on else "#4a4430")
        # ---- the tray with the coins
        for i in range(min(60, self.tray)):
            cxp = 170 + (i * 37) % 300 + (i % 3) * 3                            # all of them inside the tray
            cyp = GY + 3 * CELL + 34 - (i // 11) * 5 - (i % 4)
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
        # ---- the big win
        if self.big > 0:
            age = now - self.big_t0
            f = min(1.0, age / 0.35)
            word = "JACKPOT!" if self.big_kind == "jackpot" else "BIG WIN!"
            size = 54 * (0.4 + 0.6 * f) * (1 + 0.04 * math.sin(age * 12))
            mx_, my_ = GX + 1.5 * CELL, GY + 1.5 * CELL
            for q in (p, ps):
                if not calm:
                    for i in range(14):                                     # rays from the middle of the grid
                        a = i * math.pi / 7 + age * .8
                        q.poly([(mx_, my_), (mx_ + math.cos(a - .09) * 420, my_ + math.sin(a - .09) * 420),
                                (mx_ + math.cos(a + .09) * 420, my_ + math.sin(a + .09) * 420)], "#ffd23f", stipple="gray12")
                q.text(mx_ + 3, my_ + 3, word, size * .72, "#000000")
                q.text(mx_, my_, word, size * .72, mix("#ffe48a", "#ff7a1a", .5 + .5 * math.sin(age * 10)))
                q.text(mx_, my_ + 40, "+%d" % self.result["win"], 24, "#ffffff", font=MONO)
        # shake the whole picture (the thunk of a reel stopping)
        self.canvas.tag_raise("dy")
        c.move("all", px_, py_)
        self._moved = (px_, py_)

    # ---------------------------------------------------------------- the loop
    def tick(self):
        if not self.ok():
            return
        now = time.perf_counter()
        dt = min(0.05, now - getattr(self, "_last", now))
        self._last = now
        busy = self.update(now, dt)
        self.passive_income(now)
        try:
            self.draw_dyn_safe()
        except tk.TclError:
            return
        self.later(self.FRAME if busy else 110, self.tick)

    # (body top, body bottom, trim dark, trim) by machine tier
    TIER_LOOK = (("#8c1424", "#4a0a14", GOLD_D, GOLD), ("#8c1424", "#4a0a14", GOLD_D, GOLD), ("#8c1424", "#4a0a14", "#a37a1a", "#f2c84a"),
                 ("#7a1230", "#3e0820", "#b8860b", "#ffd84a"), ("#12486e", "#08203a", "#2a8aaa", "#6ef0ff"), ("#4a5a6a", "#202a36", "#8a98a8", "#e0eef8"),
                 ("#5a4a7a", "#2a2040", "#b8a8d8", "#f0e6ff"), ("#8a6a10", "#4a3404", "#c9a227", "#ffe48a"), ("#0f4a5a", "#062a36", "#3ac8e0", "#bff4ff"),
                 ("#303038", "#101014", "#c8c8d8", "#ffffff"))
    SIGNS = (("LUCKY CLOVER", "#7dff8a"), ("LUCKY CLOVER", "#7dff8a"), ("LUCKY CLOVER II", "#7dff8a"), ("LUCKY CLOVER DELUXE", "#9dffb0"),
             ("LUCKY CLOVER NEON", "#6ef0ff"), ("LUCKY CLOVER CHROME", "#d8f0ff"), ("LUCKY CLOVER MARBLE", "#f0e6ff"),
             ("LUCKY CLOVER GOLD", "#ffe48a"), ("LUCKY CLOVER CRYSTAL", "#bff4ff"), ("LUCKY CLOVER PLATINUM", "#ffffff"))

    def sign(self):
        """The name on the sign and its colour: the machine gets bigger and better with the Machine nodes of the prestige web."""
        return self.SIGNS[min(self.machine.machine_tier(), len(self.SIGNS) - 1)]

    def passive_income(self, now):
        """The generators and the interest: every half second the credits they made go on the machine (not while the reels turn).
        Also the automation of the prestige web: the auto lever and the auto buyer."""
        last = getattr(self, "_idle_t", now)
        m = self.machine
        if self.spinning:
            self._idle_t = now
            return
        if now - last >= 0.5:
            self._idle_t = now
            got = m.idle(min(now - last, 5.0))
            if got:
                self.shown_credits = m.credits
                self.achieve("peak", m.credits)
                self.refresh()
                if now - getattr(self, "_saved_t", 0.0) > 15:
                    self._saved_t = now
                    self.save()
        pb = m.pbonus()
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
        if self.auto_lever and pb["lever"] > 0 and now - self._last_auto >= pb["lever"]:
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
        calm = access.reduce_motion()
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
                        self.shake = 0.0 if calm else 5.0
                        self.sfx("place")
                    tau = t - a["time"]
                    if tau < self.BOUNCE_S and not calm:
                        self.offsets[r] = a["from"] - a["dist"] + .09 * math.exp(-9 * tau) * math.sin(32 * tau)
                    else:
                        self.offsets[r] = a["from"] - a["dist"]
            busy = True
            if all(self.stopped) and t >= max(a["time"] for a in self.anim) + (0.0 if calm else self.BOUNCE_S):
                for r in range(3):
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
            floor = GY + 3 * CELL + 30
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
                self.firework(self.rng.uniform(GX, GX + 3 * CELL), self.rng.uniform(GY - 30, GY + 2 * CELL))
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
            self.coins.append({"x": self.rng.uniform(GX + 20, GX + 3 * CELL - 20), "y": GY + self.rng.uniform(-10, 30),
                               "vx": self.rng.uniform(-90, 90), "vy": self.rng.uniform(-420, -120), "rot": self.rng.uniform(0, 6.28),
                               "vr": self.rng.uniform(8, 18), "r": self.rng.uniform(8, 11), "bounces": 0})

    # ---------------------------------------------------------------- buttons
    def refresh(self):
        m = self.machine
        cr = int(self.shown_credits)
        self.info.config(text="Credits: %s      Bet per line: %s      Lines: %d      Total bet: %s" % (
            cr if cr < 10 ** 9 else short_number(cr), m.bet if m.bet < 10 ** 9 else short_number(m.bet), m.lines,
            m.total_bet() if m.total_bet() < 10 ** 9 else short_number(m.total_bet())))
        self.pay_note.config(text="three in a row on one pattern, with %d credits on each pattern (%d patterns = %d in all)" % (
            m.bet, m.lines, m.total_bet()))
        mult = m.pay_mult()
        for name, lab in self.pay_labels.items():
            lab.config(text="%s  x%d = %d" % (SYMBOL_NAMES[name], sm.PAYOUT[name], int(round(sm.PAYOUT[name] * m.bet * mult))))
        self.two_label.config(text="Two cherries at the start of a pattern pay x%d = %d." % (m.two_cherries(), int(round(m.two_cherries() * m.bet * mult))))
        busy = self.spinning
        self.spin_btn.config(state="disabled" if busy or not m.can_spin() else "normal")
        for b in (self.bet_dn, self.bet_up, self.max_btn, self.lines_dn, self.lines_up):
            b.config(state="disabled" if busy else "normal")
        self.refill_btn.config(state="normal" if not busy and not m.can_spin() else "disabled")
        self.stats.config(text="Spins: %d\nBiggest win: %d\nPlayed: %d\nWon: %d" % (m.spins, m.biggest, m.spent, m.won)
                          + ("\nIncome: %s a second" % format(int(m.income()), ",") if m.income() >= 1 else ""))
        self.refresh_shop_buttons()

    def refresh_shop_buttons(self):
        m = self.machine
        ready = len(m.buyable())
        self.shop_btn.config(text="Upgrades" + (" (%d)" % ready if ready else ""))
        gain = m.token_gain()
        self.prestige_btn.config(text="Prestige web" + (" (+%d)" % gain if gain else (" (%d)" % m.tokens if m.tokens else "")))

    # ---------------------------------------------------------------- the shop
    def open_shop(self, tab="up"):
        """The machine makes room for the shop (the upgrade grid and the prestige web); the machine keeps earning in the background."""
        from toolbox_app.tools import slots_shop
        if self.shop is None:
            self.shop = slots_shop.SlotsShop(self, self.main)
        self.left.pack_forget()
        self.right.pack_forget()
        self.shop.pack(fill="both", expand=True)
        self.shop.show(tab)
        self.shop.start()
        return True

    def close_shop(self):
        if self.shop is not None:
            self.shop.stop()
            self.shop.pack_forget()
        self.left.pack(side="left", fill="both", expand=True, padx=(4, 8), pady=4)
        self.right.pack(side="left", anchor="n", pady=8)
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
            return False
        self.shown_credits = m.credits
        self.sfx("coin")
        u = su.UPGRADE[uid]
        self.msg.config(text="Bought %s: %s" % (u["name"], u["desc"]))
        self.achieve("upgrades", len(m.owned))
        if uid in su.GEN_IDS:
            self.achieve("income", m.generators())
        if uid == "omega":
            self.achieve("golden")
        if m.maxed():
            self.achieve("maxed")
        self.refresh()
        self.save()
        return True

    def buy_node(self, nid):
        """Spend Clover tokens on a node of the prestige web."""
        m = self.machine
        paid = m.buy_node(nid)
        if paid is None:
            self.sfx("error")
            return False
        self.sfx("good2")
        n = su.NODES[nid]
        self.msg.config(text="Prestige: %s. %s" % (n["name"], n["desc"]))
        self.achieve("nodes", len(m.nodes))
        if len(m.nodes) >= len(su.NODES) - 1:
            self.achieve("webmaster")
        self._geom = None                                   # (a Machine node can change how the machine looks)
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

    def change_lines(self, d):
        if self.spinning:
            return False
        self.machine.lines = max(1, min(sm.MAX_LINES, self.machine.lines + d))
        self.machine.set_bet(self.machine.bet)
        self.sfx("tick")
        self.win_lines, self.win_cells = [], set()
        self.refresh()
        return True

    def refill(self):
        if self.spinning:
            return False
        self.machine.refill()
        self.shown_credits = self.machine.credits
        self.msg.config(text="Here are %d more pretend credits." % self.machine.refill_amount())
        self.achieve("refills", 1, True)
        self.sfx("coin")
        self.burst_coins(14)
        self.refresh()
        self.save()
        return True

    # ---------------------------------------------------------------- the spin
    def achieve(self, key, value=1, add=False):
        try:
            self.tool.note("slots", key, value, add)
        except Exception:                                    # noqa: BLE001 - (not inside the arcade: nothing to tell)
            pass

    def spin(self):
        if self.spinning or not self.ok():
            return False
        m = self.machine
        if not m.can_spin():
            self.msg.config(text="Not enough credits. Lower the bet or refill.")
            self.sfx("error")
            return False
        before = list(m.positions)
        result = m.spin()
        self.achieve("spins", 1, True)
        self.achieve("bet", m.total_bet())
        self.spinning = True
        self.win_lines, self.win_cells = [], set()
        self.big = 0.0
        self.result = result
        self.shown_credits = result["credits"] - result["win"]
        self.msg.config(text="Spinning...")
        calm = access.reduce_motion()
        self.anim = []
        for r in range(3):
            length = len(m.strips[r])
            extra = (before[r] - result["positions"][r]) % length
            loops = 0 if calm else 3 + r * 2
            self.anim.append({"from": float(before[r]), "dist": loops * length + extra,
                              "time": 0.25 + 0.1 * r if calm else 1.0 + 0.5 * r})
        self.stopped = [False, False, False]
        self.t_stop = [0.0, 0.0, 0.0]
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
        for n, symbols, win in res["wins"]:
            for i, (row, col) in enumerate(sm.PATTERNS[n]):
                if symbols[i] == symbols[0]:
                    self.win_cells.add((row, col))
        self.win_t0 = time.perf_counter()
        calm = access.reduce_motion()
        if res["win"]:
            names = ", ".join("%s" % SYMBOL_NAMES[w[1][0]] for w in res["wins"][:3])
            self.msg.config(text="You won %d!  (%s)" % (res["win"], names))
            ratio = res["win"] / float(max(1, self.machine.total_bet()))
            self.achieve("biggest", res["win"])
            if ratio >= self.JACKPOT_X:
                self.achieve("jackpot")
            if ratio >= self.BIG_X:
                self.achieve("big")
            if not calm:
                self.burst_coins(int(min(70, 6 + ratio * 1.6)))
                x, y = self.cell_xy(1, 1)
                self.popups.append({"x": x, "y": y, "text": "+%d" % res["win"], "age": 0.0, "life": 1.4})
                for i in range(min(8, 2 + int(ratio / 4))):
                    self.later(80 * i, lambda: self.sfx("coin"))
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
        if res.get("bonus"):
            self.msg.config(text=self.msg.cget("text") + "  Spin bonus: +%s." % short_number(res["bonus"]))
        if res.get("lucky"):
            self.msg.config(text=self.msg.cget("text") + "  Lucky spin: doubled!")
            self.achieve("lucky", 1, True)
        self.achieve("peak", self.machine.credits)
        self.refresh()
        self.save()
        if not self.machine.can_spin():
            self.msg.config(text=self.msg.cget("text") + "  You're out of credits - press Refill.")
