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
        self.size = (0, 0)
        self.colour = None

    def wanted(self):
        host = self.grid.host
        try:
            return bool(host.snow_active()) and not theme.REDUCE_MOTION
        except AttributeError:
            return False

    def attach(self):
        """Called after the menu was drawn. The flakes that are already falling stay exactly where they are (a click or a
        selection redraws the menu, and the snow must not jump or change); only flakes the redraw wiped from the canvas are
        drawn again at the same place, and new ones are made when snow starts or the window changes size a lot."""
        c = self.grid.canvas
        if not self.wanted():
            try:
                c.delete("snow")
            except tk.TclError:
                pass
            self.flakes = []
            self.stop()
            return
        try:
            w, h = max(100, c.winfo_width()), max(100, c.winfo_height())
            top = c.canvasy(0)
            pal = self.grid.host.pal
            colour = "#ffffff" if theme.luminance(pal["bg"]) < .6 else "#8aa4c8"      # white on dark, bluish grey on light
            if self.flakes and (abs(w - self.size[0]) > self.size[0] * .25 or abs(h - self.size[1]) > self.size[1] * .25):
                c.delete("snow")                                # the window changed a lot: start the snow again
                self.flakes = []
            if not self.flakes:
                for _ in range(FLAKES):
                    x, y = self.rng.uniform(0, w), self.rng.uniform(0, h)
                    r = self.rng.choice((1.5, 2, 2.5, 3, 4))
                    self.flakes.append([None, x, y, r * 12 + self.rng.uniform(8, 20), self.rng.uniform(-8, 8), self.rng.uniform(0, 6.28), r])
                self.size = (w, h)
            for f in self.flakes:
                r = f[6]
                if f[0] is None or not c.type(f[0]):
                    f[0] = c.create_oval(f[1] - r, top + f[2] - r, f[1] + r, top + f[2] + r, fill=colour, outline="", tags="snow")
                elif self.colour != colour:
                    c.itemconfigure(f[0], fill=colour)
            self.colour = colour
            c.tag_lower("snow")
            bg = getattr(self.grid, "_bg_item", None)
            if bg is not None:
                c.tag_lower(bg)                                    # the wallpaper stays under the snow
        except tk.TclError:
            return
        if self.job is None:
            self.last = time.perf_counter()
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
