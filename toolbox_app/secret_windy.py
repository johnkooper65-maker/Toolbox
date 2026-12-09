"""The windy cursor: now and then (1 in 100 each time you change screen) a cursor dashes across the Toolbox window. Catch it
with a click and it drops to the bottom edge like the pickaxe does; click it once more there and it is yours: cursor skins appear
in Settings > Appearance. A cursor nobody clicks flies off and is gone."""
import math
import random
import time
import tkinter as tk

from toolbox_app.secret_pickaxe import fall_step

CHANCE = 0.01
SIZE = 40
DASH_S = 2.3                       # time to cross the window
REST_LIMIT_S = 90.0                # a caught cursor nobody clicks again vanishes after this long
TRANSPARENT = "#010101"
TICK_MS = 16
ARROW = [(3, 2), (3, 28), (10, 22), (15, 34), (20, 32), (15, 21), (25, 21)]


def dash_pos(t, dur, x0, x1, y0, amp, waves=2.5):
    """Where the cursor is t seconds into its dash: it crosses from x0 to x1 and wobbles up and down like it is in the wind."""
    p = max(0.0, min(1.0, t / dur))
    return x0 + (x1 - x0) * p, y0 + amp * math.sin(p * 2 * math.pi * waves), p >= 1.0


def spawn_chance(rng=random, chance=CHANCE):
    return rng.random() < chance


class WindyCursor:
    def __init__(self, app, rng=random, on_caught=None):
        self.app = app
        self.rng = rng
        self.on_caught = on_caught or (lambda: None)
        self.top = None
        self.state = "none"                                   # none | dash | fall | rest
        self.job = None
        self.pos = [0.0, 0.0]
        self.vel = [0.0, 0.0]
        self.rel = (0.0, 0.0)
        self.t0 = 0.0
        self.last = 0.0
        self.path = None

    def active(self):
        return self.state != "none"

    # ---- coming into view
    def spawn(self):
        if self.state != "none":
            return False
        root = self.app.root
        try:
            if not root.winfo_viewable():
                return False
            rx, ry, rw, rh = root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height()
        except tk.TclError:
            return False
        if rw < 200 or rh < 200:
            return False
        top = self.top = tk.Toplevel(root)
        top.overrideredirect(True)
        try:
            top.attributes("-topmost", True)
            top.attributes("-transparentcolor", TRANSPARENT)
        except tk.TclError:
            pass
        c = self.canvas = tk.Canvas(top, width=SIZE, height=SIZE, bg=TRANSPARENT, highlightthickness=0, cursor="hand2")
        c.pack()
        c.create_polygon(*[v for p in ARROW for v in p], fill="#ffffff", outline="#101018", width=2)
        c.bind("<Button-1>", self._click)
        left = self.rng.random() < 0.5
        x0, x1 = (rx - SIZE, rx + rw) if left else (rx + rw, rx - SIZE)
        y0 = ry + rh * self.rng.uniform(0.25, 0.7)
        self.path = (x0, x1, y0, rh * self.rng.uniform(0.05, 0.12))
        self.state = "dash"
        self.t0 = self.last = time.perf_counter()
        self._place(x0, y0)
        self._run()
        return True

    def _place(self, x, y):
        self.pos = [x, y]
        try:
            self.top.geometry(f"{SIZE}x{SIZE}+{int(x)}+{int(y)}")
            self.top.lift()
        except tk.TclError:
            pass

    def _run(self):
        self._stop()
        try:
            self.job = self.app.root.after(TICK_MS, self._tick)
        except tk.TclError:
            self.job = None

    def _stop(self):
        if self.job is not None:
            try:
                self.app.root.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None

    def _tick(self):
        self.job = None
        try:
            self.step()
        except tk.TclError:
            self.vanish()
            return
        if self.state != "none":
            self._run()

    # ---- one step of the motion (also called directly by the tests with a time)
    def step(self, now=None):
        now = time.perf_counter() if now is None else now
        dt = min(0.08, max(0.001, now - self.last))
        self.last = now
        root = self.app.root
        rx, ry, rw, rh = root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height()
        if self.state == "dash":
            x0, x1, y0, amp = self.path
            x, y, done = dash_pos(now - self.t0, DASH_S, x0, x1, y0, amp)
            self.vel = [(x - self.pos[0]) / dt, (y - self.pos[1]) / dt]
            self._place(x, y)
            if done:
                self.vanish()
        elif self.state == "fall":
            floor = ry + rh - SIZE - 6
            y, vy, settled = fall_step(self.pos[1], self.vel[1], dt, floor)
            self.vel[0] *= 0.985
            x = min(max(self.pos[0] + self.vel[0] * dt, rx), rx + rw - SIZE)
            self.vel[1] = vy
            self._place(x, y)
            if settled:
                self.state = "rest"
                self.t0 = now
                self.rel = (x - rx, y - ry)
        elif self.state == "rest":
            self._place(rx + self.rel[0], ry + self.rel[1])      # stays at its spot when the window is moved
            if now - self.t0 > REST_LIMIT_S:
                self.vanish()

    # ---- clicks
    def _click(self, _event=None):
        return self.click()

    def click(self):
        """The cursor was clicked: a dashing one is caught and falls, a resting one is won."""
        if self.state == "dash":
            self.state = "fall"
            self.vel = [max(-260.0, min(260.0, self.vel[0] * 0.3)), 0.0]
            self.last = time.perf_counter()
            return "caught"
        if self.state == "rest":
            self.vanish()
            self.on_caught()
            return "won"
        return ""

    def vanish(self):
        self._stop()
        self.state = "none"
        top, self.top = self.top, None
        if top is not None:
            try:
                top.destroy()
            except tk.TclError:
                pass
