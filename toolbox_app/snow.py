"""Snow that falls behind the tiles of the menu (December, or whenever it is switched on)."""
import random
import time
import tkinter as tk

from toolbox_app import theme

FLAKES = 55
FRAME_MS = 45


class Snow:
    """Flakes drawn on the menu's canvas under everything else. `host` says whether snow is wanted (host.snow_active())."""

    def __init__(self, grid, rng=None):
        self.grid = grid
        self.rng = rng or random.Random()
        self.flakes = []                                      # [item, x, y, speed, drift, phase]
        self.job = None
        self.last = time.perf_counter()

    def wanted(self):
        host = self.grid.host
        try:
            return bool(host.snow_active()) and not theme.REDUCE_MOTION
        except AttributeError:
            return False

    def attach(self):
        """Called after the menu was drawn: (re)create the flakes behind the tiles and keep them falling."""
        self.flakes = []
        c = self.grid.canvas
        try:
            c.delete("snow")
        except tk.TclError:
            return
        if not self.wanted():
            self.stop()
            return
        w, h = max(100, c.winfo_width()), max(100, c.winfo_height())
        top = c.canvasy(0)
        pal = self.grid.host.pal
        colour = "#ffffff" if theme.luminance(pal["bg"]) < .6 else "#8aa4c8"      # white on dark, bluish grey on light
        for _ in range(FLAKES):
            x, y = self.rng.uniform(0, w), self.rng.uniform(0, h)
            r = self.rng.choice((1.5, 2, 2.5, 3, 4))
            item = c.create_oval(x - r, top + y - r, x + r, top + y + r, fill=colour, outline="", tags="snow")
            self.flakes.append([item, x, y, r * 12 + self.rng.uniform(8, 20), self.rng.uniform(-8, 8), self.rng.uniform(0, 6.28), r])
        c.tag_lower("snow")
        bg = getattr(self.grid, "_bg_item", None)
        if bg is not None:
            c.tag_lower(bg)                                    # the wallpaper stays under the snow
        self.last = time.perf_counter()
        if self.job is None:
            self.job = c.after(FRAME_MS, self.step)

    def stop(self):
        c = self.grid.canvas
        if self.job is not None:
            try:
                c.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None

    def step(self):
        self.job = None
        c = self.grid.canvas
        try:
            if not self.flakes or not self.wanted():
                c.delete("snow")
                self.flakes = []
                return
            now = time.perf_counter()
            dt = min(0.2, now - self.last)
            self.last = now
            if c.winfo_viewable() and not self.grid.secret.busy():
                w, h = max(100, c.winfo_width()), max(100, c.winfo_height())
                top = c.canvasy(0)
                import math
                for f in self.flakes:
                    f[2] += f[3] * dt
                    f[5] += dt
                    f[1] += (f[4] + math.sin(f[5]) * 10) * dt
                    if f[2] > h + 6:
                        f[2], f[1] = -6, self.rng.uniform(0, w)
                    if f[1] < -6:
                        f[1] = w + 6
                    elif f[1] > w + 6:
                        f[1] = -6
                    r = f[6]
                    c.coords(f[0], f[1] - r, top + f[2] - r, f[1] + r, top + f[2] + r)
            self.job = c.after(FRAME_MS, self.step)
        except tk.TclError:
            self.flakes = []
