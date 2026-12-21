"""The cursor trail (a Daily challenge reward): little sparkles follow the pointer around the Toolbox window.

Each sparkle is a tiny borderless window with a see-through background that the mouse and keyboard pass through (so it can never be clicked
by mistake), put where the pointer was a moment ago. They fade out a moment after the pointer stops. Windows only (elsewhere nothing is
drawn); the positions are worked out in `trail_points`, which can be tested without a screen."""
import math
import sys
import time
import tkinter as tk

from toolbox_app import access, daily_store

COUNT = 9                                      # sparkles at most
LIFE_S = 0.42                                  # how long a sparkle lives
TICK_MS = 24
MIN_MOVE = 5                                   # the pointer must have moved this far (pixels) for a new sparkle
TRANSPARENT = "#010203"                        # the colour that is see-through


def trail_points(history, now, life=LIFE_S, count=COUNT):
    """Where the sparkles are: [(x, y, age fraction 0..1, number)] for the pointer positions in `history` ([(time, x, y, number)]) that are still
    alive, newest first. The number of a position stays the same while it fades, so its glyph and colour do not flicker."""
    out = []
    for k, h in reversed(list(enumerate(history))):
        t, x, y = h[0], h[1], h[2]
        age = (now - t) / life
        if 0 <= age < 1:
            out.append((x, y, age, h[3] if len(h) > 3 else k))
        if len(out) >= count:
            break
    return out


def sparkle_color(colors, i, age):
    """The colour of sparkle i at this age: the style's colours in turn, fading towards the (see-through) background."""
    base = colors[i % len(colors)]
    mix = max(0.0, min(1.0, age)) ** 1.5
    bg = (1, 2, 3)
    rgb = tuple(int(int(base[k:k + 2], 16) * (1 - mix) + bg[j] * mix) for j, k in enumerate((1, 3, 5)))
    return "#%02x%02x%02x" % rgb


class CursorTrail:
    def __init__(self, root):
        self.root = root
        self.history = []
        self.job = None
        self.wins = []
        self.last_xy = None
        self.count = 0
        self.style = ("✦", ("#ffe94a",))
        self.on = False

    # ---- on / off
    def sync(self):
        """Look at the settings: start or stop the trail."""
        want = bool(sys.platform.startswith("win")) and daily_store.trail_on() and not access.reduce_motion()
        if want and not self.on:
            self.on = True
            self.tick()
        elif not want and self.on:
            self.stop()
        if want:
            key, (name, _r, glyphs, colors) = daily_store.trail_style()
            self.style = (tuple(glyphs), tuple(colors))

    def stop(self):
        self.on = False
        if self.job is not None:
            try:
                self.root.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        for w in self.wins:
            try:
                w.destroy()
            except tk.TclError:
                pass
        self.wins = []
        self.history = []

    # ---- the sparkles
    def _make(self):
        top = tk.Toplevel(self.root)
        top.overrideredirect(True)
        try:
            top.attributes("-topmost", True)
            top.attributes("-transparentcolor", TRANSPARENT)
        except tk.TclError:
            pass
        lb = tk.Label(top, text="", bg=TRANSPARENT, fg="#ffffff", bd=0, padx=0, pady=0, font=("Segoe UI Symbol", 13, "bold"))
        lb.pack()
        top.withdraw()
        try:
            top.update_idletasks()
            self._click_through(top)
        except tk.TclError:
            pass
        top._label = lb
        return top

    @staticmethod
    def _click_through(top):
        """Make the little window pass the mouse through and never take the keyboard (Windows)."""
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(top.winfo_id()) or top.winfo_id()
            GWL_EXSTYLE, LAYERED, TRANSP, NOACT, TOOL = -20, 0x80000, 0x20, 0x08000000, 0x80
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | LAYERED | TRANSP | NOACT | TOOL)
        except Exception:                                    # noqa: BLE001
            pass

    def _over_toolbox(self, x, y):
        """Is the pointer over one of the Toolbox's windows (the main one, Settings, the Customization hub, a tool)? The sparkles are never drawn over other programs."""
        try:
            if self.root.state() == "iconic":
                return False
            return self.root.winfo_containing(x, y) is not None
        except (tk.TclError, KeyError):
            return False

    def tick(self):
        self.job = None
        if not self.on:
            return
        try:
            now = time.perf_counter()
            x, y = self.root.winfo_pointerxy()
            inside = self._over_toolbox(x, y)
            if inside and (self.last_xy is None or math.hypot(x - self.last_xy[0], y - self.last_xy[1]) >= MIN_MOVE):
                self.count += 1
                self.history.append((now, x, y, self.count))
                self.last_xy = (x, y)
            self.history = self.history[-60:]
            pts = trail_points(self.history, now)
            while len(self.wins) < min(COUNT, len(pts)):
                self.wins.append(self._make())
            glyphs, colors = self.style
            for i, win in enumerate(self.wins):
                if i < len(pts):
                    px, py, age, num = pts[i]
                    lb = win._label
                    lb.config(text=glyphs[num % len(glyphs)], fg=sparkle_color(colors, num, age))
                    win.geometry("+%d+%d" % (px + 12 + int(6 * math.sin(num * 1.7)), py + 14 + int(6 * math.cos(num * 2.3)) + int(age * 8)))
                    win.deiconify()
                else:
                    win.withdraw()
            self.job = self.root.after(TICK_MS, self.tick)
        except tk.TclError:
            self.on = False


def sync(launcher):
    """Start / stop / restyle the trail after a reward or a setting changed."""
    trail = getattr(launcher, "cursor_trail", None)
    if trail is None:
        trail = launcher.cursor_trail = CursorTrail(launcher.root)
    trail.sync()
    return trail
