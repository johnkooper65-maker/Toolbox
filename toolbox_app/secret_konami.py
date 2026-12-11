"""The cheat code: the arrow keys in a famous order, B, A, Enter - typed inside the Mini arcade - unlocks the cheat buttons in some of its games.
A little 8-bit animation plays over the window while it does."""
import math
import random
import time
import tkinter as tk
from tkinter import font as tkfont

from toolbox_app import sfx34

SEQUENCE = ("up", "up", "down", "down", "left", "right", "left", "right", "b", "a", "return")
ARM_S = 6.0                                         # after the arrows, typing is off this long (waiting for B, A, Enter)
GAP_S = 8.0                                         # a pause longer than this starts the code over


class KonamiDetector:
    def __init__(self, clock=time.time):
        self.clock = clock
        self.keys = []
        self.last = 0.0

    @staticmethod
    def norm(keysym):
        k = str(keysym).lower()
        return "return" if k in ("kp_enter", "return") else k

    def armed(self):
        """True while the first eight keys (the arrows) of the code were just typed: B, A and Enter are expected next."""
        if len(self.keys) < 8 or len(self.keys) >= len(SEQUENCE):
            return False
        if self.clock() - self.last > ARM_S:
            return False
        return tuple(self.keys) == SEQUENCE[:len(self.keys)]

    def is_next(self, keysym):
        """True when this key is the next one of a code that is in progress (after the arrows): it must not go to the search."""
        return self.armed() and self.norm(keysym) == SEQUENCE[len(self.keys)]

    def feed(self, keysym):
        """One key was pressed. Returns True when the last keys typed are the code."""
        now = self.clock()
        if self.keys and now - self.last > GAP_S:
            self.keys = []
        self.last = now
        k = self.norm(keysym)
        if k in ("shift_l", "shift_r", "control_l", "control_r", "alt_l", "alt_r", "caps_lock"):
            return False                                       # a modifier on its own is not a key of the code
        self.keys = (self.keys + [k])[-len(SEQUENCE):]
        if tuple(self.keys) == SEQUENCE:
            self.keys = []
            return True
        return False


# ---------------------------------------------------------------- the animation
TOTAL_S = 4.2
PIXEL = 8
COLORS = ("#ff004d", "#ffa300", "#ffec27", "#00e436", "#29adff", "#83769c", "#ff77a8", "#ffccaa")
COIN = ("..yyyy..", ".yYYYYy.", "yYYwwYYy", "yYwYYYYy", "yYwYYYYy", "yYYYYYYy", ".yYYYYy.", "..yyyy..")
COIN_COLORS = {"y": "#ab5236", "Y": "#ffec27", "w": "#fff1e8"}
PAD = ("..XXXXXXXX..", ".XXXXXXXXXX.", "XXDDXXXXRBXX", "XDDDDXXXBRXX", "XXDDXXXXXXXX", ".XXXXXXXXXX.", "..XXXXXXXX..")
PAD_COLORS = {"X": "#5f574f", "D": "#1d2b53", "R": "#ff004d", "B": "#29adff"}


def banner_text(t):
    """What the 8-bit screen says at second t of the animation: (headline, second line)."""
    if t < 1.0:
        return "", ""
    if t < 2.4:
        return "CHEAT CODE ACCEPTED", ""
    return "CHEAT BUTTONS UNLOCKED", "IN THE MINI ARCADE"


class KonamiOverlay:
    """A black 8-bit screen over the whole Toolbox window: flash, scanlines, stars, the banner, a coin and a joypad."""

    def __init__(self, app, on_done=None, rng=random, sound=True):
        self.app = app
        self.on_done = on_done or (lambda: None)
        self.rng = rng
        self.t0 = time.perf_counter()
        self.done = False
        root = app.root
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)
        try:
            self.top.attributes("-topmost", True)
        except tk.TclError:
            pass
        root.update_idletasks()
        w, h = max(300, root.winfo_width()), max(240, root.winfo_height())
        self.w, self.h = w, h
        self.top.geometry(f"{w}x{h}+{root.winfo_rootx()}+{root.winfo_rooty()}")
        self.c = tk.Canvas(self.top, width=w, height=h, bg="#000000", highlightthickness=0)
        self.c.pack()
        self.stars = [[rng.uniform(0, w), rng.uniform(0, h), rng.choice((1, 2, 3)) * 40.0] for _ in range(60)]
        self.top.bind("<Button-1>", self._skip)
        self.top.bind("<Key>", self._skip)
        try:
            self.top.focus_force()
        except tk.TclError:
            pass
        if sound:
            sfx34.play(sfx34.level_up())
        self.job = None
        self.last = self.t0
        self._tick()

    def _skip(self, _event=None):
        if time.perf_counter() - self.t0 > 0.8:                # the Enter that finished the code must not close it again
            self.finish()

    def _tick(self):
        self.job = None
        if self.done:
            return
        try:
            self.frame(time.perf_counter() - self.t0)
        except tk.TclError:
            self.finish()
            return
        if time.perf_counter() - self.t0 >= TOTAL_S:
            self.finish()
            return
        self.job = self.app.root.after(33, self._tick)

    def _pixels(self, art, colors, x, y, scale=PIXEL):
        for r, row in enumerate(art):
            for k, ch in enumerate(row):
                col = colors.get(ch)
                if col:
                    self.c.create_rectangle(x + k * scale, y + r * scale, x + (k + 1) * scale, y + (r + 1) * scale, fill=col, outline="")

    def frame(self, t):
        c, w, h = self.c, self.w, self.h
        c.delete("all")
        now = time.perf_counter()
        dt, self.last = min(0.1, now - self.last), now
        for s in self.stars:                                 # stars scrolling left
            s[0] -= s[2] * dt
            if s[0] < 0:
                s[0], s[1] = w, self.rng.uniform(0, h)
            sz = 2 if s[2] > 80 else 3
            c.create_rectangle(s[0], s[1], s[0] + sz, s[1] + sz, fill="#ffffff" if s[2] > 80 else "#83769c", outline="")
        if t < 0.35:                                          # a flash at the start
            c.create_rectangle(0, 0, w, h, fill="#ffffff" if int(t * 40) % 2 == 0 else "#29adff", outline="")
        if t < 1.2:                                           # scanlines wipe down
            edge = h * min(1.0, t / 0.9)
            for y in range(0, int(edge), 6):
                c.create_line(0, y, w, y, fill="#1d2b53")
        head, sub = banner_text(t)
        cy = h * 0.38
        if head:
            shown = head[: int((t - (1.0 if head == "CHEAT CODE ACCEPTED" else 2.4)) * 24) + 1]
            font = ("Consolas", max(16, min(36, w // 22)), "bold")
            c.create_text(w / 2 + 3, cy + 3, text=shown, fill="#ff004d", font=font)
            c.create_text(w / 2, cy, text=shown, fill="#ffec27", font=font)
        if sub:
            blink = int(t * 5) % 2 == 0
            font = ("Consolas", max(22, min(54, w // 14)), "bold")
            c.create_text(w / 2 + 4, cy + 64 + 4, text=sub, fill="#29adff", font=font)
            c.create_text(w / 2, cy + 64, text=sub, fill=COLORS[int(t * 8) % len(COLORS)], font=font)
            bob = math.sin(t * 8) * 6
            try:
                half = tkfont.Font(root=self.top, font=font).measure(sub) / 2          # the coins sit beside the words, not on them
            except tk.TclError:
                half = len(sub) * font[1] * 0.35
            gap = half + 24 + 8 * PIXEL
            self._pixels(COIN, COIN_COLORS, w / 2 - gap, cy + 64 - 4 * PIXEL + bob)
            self._pixels(COIN, COIN_COLORS, w / 2 + gap - 8 * PIXEL, cy + 64 - 4 * PIXEL - bob)
            self._pixels(PAD, PAD_COLORS, w / 2 - 6 * PIXEL, cy + 120)
            if blink:
                c.create_text(w / 2, cy + 120 + 7 * PIXEL + 30, text="PRESS ANY KEY", fill="#fff1e8", font=("Consolas", 14, "bold"))

    def finish(self):
        if self.done:
            return
        self.done = True
        if self.job is not None:
            try:
                self.app.root.after_cancel(self.job)
            except tk.TclError:
                pass
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        try:
            self.on_done()
        except Exception:                                    # noqa: BLE001
            pass
