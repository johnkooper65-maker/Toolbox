"""The "Toolbox by Pred" title, one label per letter, so the letters can be coloured (a secret, then Settings > Appearance).

Pressing a letter gives it a random colour. When every letter has had one, the title does a little rainbow and the secret is done.
The colours are kept in the settings: title_colors {"0": "#rrggbb"} (the letter's number, left to right) and title_found [numbers]."""
import colorsys
import math
import random
import time
import tkinter as tk

from toolbox_app import system

WORDS = ("Toolbox", "by", "Pred")
LETTER_COUNT = sum(len(w) for w in WORDS)              # 13
COLORS_KEY = "title_colors"
FOUND_KEY = "title_found"
RAINBOW_S = 2.6


def hexcolor(h, s=0.85, v=1.0):
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


def random_color(rng=random, avoid=None):
    """A bright random colour (not the same as `avoid`)."""
    for _ in range(8):
        c = hexcolor(rng.random(), rng.uniform(0.6, 0.95), rng.uniform(0.85, 1.0))
        if c != avoid:
            return c
    return c


def rainbow_color(i, t):
    """The colour of letter i at t seconds into the rainbow: a wave of hues running along the title."""
    return hexcolor(t * 0.9 - i / LETTER_COUNT)


def load_colors():
    raw = system.get_setting(COLORS_KEY, {})
    out = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            try:
                i = int(k)
            except (TypeError, ValueError):
                continue
            if 0 <= i < LETTER_COUNT and isinstance(v, str) and len(v) == 7 and v[0] == "#":
                out[i] = v
    return out


def save_colors(colors):
    system.set_setting(COLORS_KEY, {str(i): c for i, c in sorted(colors.items())})


def found_letters():
    raw = system.get_setting(FOUND_KEY, [])
    return {int(i) for i in raw if isinstance(i, int) and 0 <= i < LETTER_COUNT} if isinstance(raw, list) else set()


_BARS = []                                            # every title bar that exists (the small one in the corner and the big one)


def logo_changed():
    """The Daily challenge's rainbow logo was switched on or off (or just won): every title bar looks at the setting again."""
    for bar in list(_BARS):
        try:
            if bar.winfo_exists():
                bar.logo_sync()
            else:
                _BARS.remove(bar)
        except tk.TclError:
            if bar in _BARS:
                _BARS.remove(bar)


def all_found():
    return len(found_letters()) >= LETTER_COUNT


class TitleBar(tk.Frame):
    """The title: 'Toolbox' big, 'by Pred' a bit smaller and lower, every letter a label of its own."""

    def __init__(self, parent, hub, sizes=(20, 15), rng=random, **kw):
        super().__init__(parent, **kw)
        self.hub = hub
        self.rng = rng
        self.labels = []
        self.job = None
        self.rainbow_on = False
        self.logo_job = None
        self.colors = load_colors()
        n = 0
        groups = (("Toolbox",), ("by", "Pred"))
        for gi, words in enumerate(groups):
            box = tk.Frame(self)
            if gi == 0:
                box.pack(side="left")
            else:
                box.pack(side="left", padx=(7, 0), anchor="s", pady=(0, 2))
            for wi, word in enumerate(words):
                if wi:
                    tk.Label(box, text=" ", font=("Segoe UI", sizes[gi], "bold"), padx=0, pady=0, bd=0).pack(side="left")
                for ch in word:
                    lb = tk.Label(box, text=ch, font=("Segoe UI", sizes[gi], "bold"), padx=0, pady=0, bd=0)
                    lb.pack(side="left")
                    lb._letter = n
                    lb.bind("<Button-1>", lambda e, i=n: self.pressed(i))
                    self.labels.append(lb)
                    n += 1
        self.paint()
        _BARS.append(self)
        self.logo_sync()

    # ---- colours
    def paint(self, override=None):
        for i, lb in enumerate(self.labels):
            color = (override or {}).get(i) or self.colors.get(i)
            lb._fg_override = color
            try:
                if color:
                    lb.configure(fg=color)
            except tk.TclError:
                return

    def reload(self):
        """Settings changed the colours."""
        self.colors = load_colors()
        self.paint()
        try:
            self.hub.app.apply_theme(self)
        except Exception:                                    # noqa: BLE001
            pass

    # ---- the Daily challenge reward: the title shimmers in every colour, all the time
    def logo_sync(self):
        """Start or stop the shimmer (the reward must be won and switched on; not with reduced motion)."""
        try:
            from toolbox_app import access, daily_store
            want = daily_store.logo_rgb_on() and not access.reduce_motion()
        except Exception:                                    # noqa: BLE001
            want = False
        if want and self.logo_job is None:
            self.logo_tick()
        elif not want:
            if self.logo_job is not None:
                try:
                    self.after_cancel(self.logo_job)
                except tk.TclError:
                    pass
                self.logo_job = None
            if not self.rainbow_on:
                self.reload()                                # back to the colours the player chose (or the theme's own)

    def logo_tick(self):
        self.logo_job = None
        try:
            if not self.winfo_exists():
                return
            if not self.rainbow_on and self.winfo_ismapped():
                t = time.time()
                self.paint({i: rainbow_color(i, t * 0.35) for i in range(len(self.labels))})
            self.logo_job = self.after(90 if self.winfo_ismapped() else 250, self.logo_tick)
        except tk.TclError:
            self.logo_job = None

    # ---- the secret
    def pressed(self, i):
        if self.rainbow_on:
            return
        self.colors[i] = random_color(self.rng, self.colors.get(i))
        save_colors(self.colors)
        found = found_letters()
        found.add(i)
        system.set_setting(FOUND_KEY, sorted(found))
        self.paint()
        if len(found) >= LETTER_COUNT and (not self.hub.on("secret_title_colours") or self.hub.again("title")):
            self.hub.clear_again("title")
            self.start_rainbow(unlock=True)

    def start_rainbow(self, unlock=False):
        if self.rainbow_on:
            return
        self.rainbow_on = True
        self.t0 = time.perf_counter()
        self.unlock_after = unlock
        self._tick()

    def _tick(self):
        self.job = None
        t = time.perf_counter() - self.t0
        try:
            if t >= RAINBOW_S:
                self.rainbow_on = False
                self.paint()
                if self.unlock_after:
                    self.hub.unlock("secret_title_colours", "colour")
                return
            self.paint({i: rainbow_color(i, t) for i in range(len(self.labels))})
            self.job = self.after(33, self._tick)
        except tk.TclError:
            self.rainbow_on = False
