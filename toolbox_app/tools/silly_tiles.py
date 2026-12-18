"""The Silly tool's grid: 4 wide, every thing a picture tile (drawn here with shapes, no picture files), with its name and a line about it.
`Tile` stands in for the button the old list had (text / config / cget / invoke), so the rest of the Silly tool did not have to change."""
import math
import tkinter as tk

from toolbox_app import dpi, news

UI = "Segoe UI"
W, PIC_H, NAME_H, DESC_H = 184, 92, 26, 54
H = PIC_H + NAME_H + DESC_H


def shade(color, f):
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * f))) for v in (r, g, b))


# ---- the pictures: each is drawn around (cx, cy) inside a box of about 120 x 76
def _fireplace(c, cx, cy):
    c.create_rectangle(cx - 44, cy + 22, cx + 44, cy + 34, fill="#6b4226", outline="")
    c.create_rectangle(cx - 36, cy + 14, cx + 36, cy + 24, fill="#8a5a33", outline="")
    for dx, h, col in ((-22, 34, "#ff7a1a"), (0, 48, "#ff9d2e"), (22, 30, "#ff7a1a")):
        c.create_polygon(cx + dx - 14, cy + 18, cx + dx, cy + 18 - h, cx + dx + 14, cy + 18, smooth=True, fill=col, outline="")
    c.create_polygon(cx - 8, cy + 18, cx, cy - 6, cx + 8, cy + 18, smooth=True, fill="#ffe066", outline="")


def _snow(c, cx, cy):
    for a in range(0, 180, 60):
        r = math.radians(a)
        c.create_line(cx - 34 * math.cos(r), cy - 34 * math.sin(r), cx + 34 * math.cos(r), cy + 34 * math.sin(r), fill="#ffffff", width=4)
    for dx, dy in ((-44, -22), (46, -14), (-40, 26), (44, 28), (4, -38)):
        c.create_oval(cx + dx - 4, cy + dy - 4, cx + dx + 4, cy + dy + 4, fill="#ffffff", outline="")


def _quake(c, cx, cy):
    c.create_polygon(cx - 56, cy - 2, cx - 22, cy + 10, cx - 6, cy - 6, cx + 16, cy + 8, cx + 56, cy - 4, cx + 56, cy + 34, cx - 56, cy + 34, fill="#6e5a46", outline="")
    c.create_line(cx - 30, cy - 30, cx - 14, cy - 12, cx - 24, cy - 2, cx - 8, cy + 22, fill="#ffe066", width=3)
    for dx in (-52, 50):
        c.create_line(cx + dx, cy - 30, cx + dx, cy - 8, fill="#ffffff", width=2)


def _fact(c, cx, cy):
    c.create_oval(cx - 26, cy - 34, cx + 26, cy + 18, fill="#ffe066", outline="#fff6b0", width=3)
    c.create_rectangle(cx - 12, cy + 18, cx + 12, cy + 34, fill="#9aa4ad", outline="")
    c.create_text(cx, cy - 8, text="?", fill="#7a5a00", font=(UI, -40, "bold"))


def _ball(c, cx, cy):
    c.create_oval(cx - 36, cy - 36, cx + 36, cy + 36, fill="#14141c", outline="#4a4a66", width=3)
    c.create_oval(cx - 14, cy - 22, cx + 14, cy + 6, fill="#ffffff", outline="")
    c.create_text(cx, cy - 8, text="8", fill="#14141c", font=(UI, -26, "bold"))


def _spinner(c, cx, cy):
    for k in range(3):
        a = math.radians(90 + k * 120)
        x, y = cx + 26 * math.cos(a), cy - 26 * math.sin(a)
        c.create_line(cx, cy, x, y, fill="#cfd8de", width=10, capstyle="round")
        c.create_oval(x - 15, y - 15, x + 15, y + 15, fill=("#ff5a5a", "#4ac8ff", "#ffe94a")[k], outline="#ffffff", width=2)
    c.create_oval(cx - 9, cy - 9, cx + 9, cy + 9, fill="#ffffff", outline="#9aa4ad", width=2)


def _update(c, cx, cy):
    for i, (dx, dy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
        x = cx + (4 if dx > 0 else -34)
        y = cy - 34 + (36 if dy > 0 else 0) - 6
        c.create_rectangle(x, y, x + 30, y + 30, fill="#2f9bff", outline="")
    c.create_rectangle(cx - 44, cy + 28, cx + 44, cy + 36, fill="#12304f", outline="#6ab8ff")
    c.create_rectangle(cx - 44, cy + 28, cx + 14, cy + 36, fill="#6ab8ff", outline="")


def _wiki(c, cx, cy):
    c.create_oval(cx - 36, cy - 36, cx + 36, cy + 36, fill="#2c6ea8", outline="#ffffff", width=3)
    c.create_oval(cx - 16, cy - 36, cx + 16, cy + 36, outline="#ffffff", width=2)
    c.create_line(cx - 36, cy, cx + 36, cy, fill="#ffffff", width=2)
    c.create_line(cx - 31, cy - 18, cx + 31, cy - 18, fill="#ffffff")
    c.create_line(cx - 31, cy + 18, cx + 31, cy + 18, fill="#ffffff")


def _useless(c, cx, cy):
    c.create_oval(cx - 42, cy - 8, cx + 42, cy + 34, fill="#7a1a1a", outline="")
    c.create_oval(cx - 40, cy - 22, cx + 40, cy + 22, fill="#e03a3a", outline="#ff8a8a", width=3)
    c.create_oval(cx - 22, cy - 18, cx + 6, cy - 4, fill="#ff9a9a", outline="")


def _confetti(c, cx, cy):
    c.create_polygon(cx - 40, cy + 34, cx - 10, cy - 4, cx + 6, cy + 10, fill="#ff9d2e", outline="#ffe0b0", width=2)
    cols = ("#ff5a5a", "#4ac8ff", "#ffe94a", "#6bff6b", "#ff6bd0", "#a06bff")
    for i in range(14):
        a = math.radians(-70 + i * 9)
        r = 26 + (i * 17) % 30
        x, y = cx - 6 + r * math.cos(a) * 1.3 + 14, cy - 2 + r * math.sin(a)
        c.create_rectangle(x - 3, y - 3, x + 3, y + 3, fill=cols[i % 6], outline="")


def _gif(c, cx, cy):
    c.create_rectangle(cx - 44, cy - 28, cx + 44, cy + 28, fill="#1b2a3a", outline="#6ab8ff", width=3)
    c.create_text(cx, cy, text="GIF", fill="#ffffff", font=(UI, -30, "bold"))
    c.create_polygon(cx + 20, cy - 24, cx + 40, cy - 24, cx + 40, cy - 8, fill="#ffe94a", outline="")


def _wheel(c, cx, cy):
    cols = ("#ff5a5a", "#ffb03a", "#ffe94a", "#6bff6b", "#4ac8ff", "#a06bff")
    for i, col in enumerate(cols):
        c.create_arc(cx - 36, cy - 36, cx + 36, cy + 36, start=i * 60, extent=60, fill=col, outline="#ffffff", width=2)
    c.create_oval(cx - 7, cy - 7, cx + 7, cy + 7, fill="#ffffff", outline="")
    c.create_polygon(cx + 34, cy - 6, cx + 50, cy, cx + 34, cy + 6, fill="#ffffff", outline="")


def _r34(c, cx, cy):
    c.create_oval(cx - 34, cy - 34, cx + 34, cy + 34, fill="#b3202a", outline="#ffffff", width=3)
    c.create_text(cx, cy, text="18+", fill="#ffffff", font=(UI, -28, "bold"))


def _hacker(c, cx, cy):
    c.create_rectangle(cx - 50, cy - 34, cx + 50, cy + 34, fill="#020a04", outline="#1fa84a", width=2)
    for r in range(5):
        for k in range(7):
            if (r * 7 + k * 3) % 5:
                c.create_text(cx - 40 + k * 13, cy - 24 + r * 12, text="01"[(r + k) % 2], fill="#2bff6a" if r % 2 else "#1fa84a", font=("Courier New", -11, "bold"))


def _typing(c, cx, cy):
    for r, n in enumerate((6, 5, 4)):
        for k in range(n):
            x = cx - n * 9 + k * 18 + 1
            y = cy - 28 + r * 20
            c.create_rectangle(x, y, x + 15, y + 15, fill="#e8ecef", outline="#9aa4ad")
    c.create_rectangle(cx - 30, cy + 32, cx + 30, cy + 44, fill="#e8ecef", outline="#9aa4ad")


def _aim(c, cx, cy):
    c.create_oval(cx - 22, cy - 22, cx + 22, cy + 22, fill="#0c4a6e", outline="#38bdf8", width=4)
    c.create_oval(cx - 40, cy - 40, cx + 40, cy + 40, outline="#ffffff", width=2)
    c.create_text(cx, cy, text="1", fill="#ffffff", font=(UI, -22, "bold"))
    for dx, dy in ((-62, -22), (58, 20)):
        c.create_oval(cx + dx - 9, cy + dy - 9, cx + dx + 9, cy + dy + 9, outline="#7dd3fc", width=2)


def _dualsense(c, cx, cy):
    c.create_polygon(cx - 50, cy + 6, cx - 38, cy - 24, cx + 38, cy - 24, cx + 50, cy + 6, cx + 40, cy + 30, cx + 16, cy + 10, cx - 16, cy + 10, cx - 40, cy + 30, fill="#f2f2f5", outline="#9aa4ad", width=2, smooth=False)
    c.create_rectangle(cx - 18, cy - 20, cx + 18, cy - 2, fill="#2b2b36", outline="#6a6a80")
    c.create_oval(cx - 34, cy + 6, cx - 24, cy + 16, fill="#2b2b36", outline="")
    c.create_oval(cx + 24, cy + 6, cx + 34, cy + 16, fill="#2b2b36", outline="")


def _achievements(c, cx, cy):
    c.create_polygon(cx - 26, cy - 34, cx + 26, cy - 34, cx + 20, cy + 4, cx + 8, cy + 14, cx - 8, cy + 14, cx - 20, cy + 4, fill="#ffd23a", outline="#fff1a8", width=2)
    c.create_arc(cx - 42, cy - 30, cx - 14, cy - 4, start=90, extent=180, style="arc", outline="#ffd23a", width=4)
    c.create_arc(cx + 14, cy - 30, cx + 42, cy - 4, start=-90, extent=180, style="arc", outline="#ffd23a", width=4)
    c.create_rectangle(cx - 5, cy + 14, cx + 5, cy + 28, fill="#c98f10", outline="")
    c.create_rectangle(cx - 20, cy + 28, cx + 20, cy + 36, fill="#c98f10", outline="")
    c.create_text(cx, cy - 12, text="★", fill="#ffffff", font=("Segoe UI Symbol", -22, "bold"))


def _hammer(c, cx, cy):
    c.create_line(cx - 30, cy + 34, cx + 10, cy - 6, fill="#8a5a33", width=9, capstyle="round")
    c.create_polygon(cx - 2, cy - 30, cx + 40, cy - 2, cx + 30, cy + 12, cx - 12, cy - 16, fill="#9aa4ad", outline="#e8ecef", width=2)
    c.create_line(cx + 40, cy + 24, cx + 28, cy + 14, cx + 34, cy + 6, cx + 22, cy - 6, fill="#ffffff", width=2)


def _fallback(c, cx, cy):
    c.create_text(cx, cy, text="★", fill="#ffd23a", font=("Segoe UI Symbol", -56, "bold"))


ICONS = {"fireplace": (_fireplace, "#7a2a14"), "snow": (_snow, "#2a4f86"), "quake": (_quake, "#4a3a2a"), "fact": (_fact, "#3a2a6b"),
         "ball": (_ball, "#2b2f6b"), "spinner": (_spinner, "#17666b"), "update": (_update, "#0f4f9a"), "wiki": (_wiki, "#33414f"),
         "useless": (_useless, "#5a2a2a"), "confetti": (_confetti, "#6b2a6b"), "gif": (_gif, "#26303a"), "wheel": (_wheel, "#3a2a55"),
         "r34": (_r34, "#4a1a22"), "hacker": (_hacker, "#0a1f10"), "typing": (_typing, "#34414f"), "aim": (_aim, "#0c2a44"), "dualsense": (_dualsense, "#27386b"),
         "achievements": (_achievements, "#5a4a1a"), "hammer": (_hammer, "#3f3a36")}


class Tile(tk.Canvas):
    """One picture tile. It looks after its own drawing and behaves like the Button the grid used to have."""

    def __init__(self, parent, key, name, desc, command):
        icon, color = ICONS.get(key, (_fallback, "#33414f"))
        super().__init__(parent, width=dpi.px(W), height=dpi.px(H), highlightthickness=0, bd=0, bg=shade(color, 0.6), cursor="hand2")
        self._own_bg = True
        self.key, self.name, self.desc, self.color, self.icon, self.command, self.hot = key, name, desc, color, icon, command, False
        self.bind("<Button-1>", lambda e: self.invoke())
        self.bind("<Enter>", lambda e: self.set_hot(True))
        self.bind("<Leave>", lambda e: self.set_hot(False))
        self.draw()

    # a Button's text / invoke, so tests and the snow switch keep working
    def configure(self, cnf=None, **kw):
        if "text" in kw:
            self.name = kw.pop("text")
            self.draw()
        if cnf is not None or kw:
            return super().configure(cnf, **kw) if cnf is not None else super().configure(**kw)
        return None

    config = configure

    def cget(self, key):
        return self.name if key == "text" else super().cget(key)

    def invoke(self):
        return self.command()

    def set_hot(self, hot):
        self.hot = hot
        self.draw()

    def draw(self):
        try:
            self.delete("all")
        except tk.TclError:
            return
        base = shade(self.color, 1.2 if self.hot else 1.0)
        self.create_rectangle(0, 0, W, PIC_H, fill=base, outline="")
        self.create_rectangle(0, PIC_H * 0.6, W, PIC_H, fill=shade(base, 0.88), outline="")
        self.icon(self, W / 2, PIC_H / 2 + 2)
        self.create_rectangle(0, PIC_H, W, H, fill=shade(self.color, 0.42), outline="")
        self.create_text(8, PIC_H + NAME_H / 2, text=self.name, anchor="w", fill="#ffffff", font=(UI, -14, "bold"), width=W - 12)
        self.create_text(8, PIC_H + NAME_H + 2, text=self.desc, anchor="nw", fill="#cfd8de", font=(UI, -11), width=W - 14)
        self.create_rectangle(1, 1, W - 1, H - 1, outline="#ffd23a" if self.hot else shade(self.color, 0.85), width=3 if self.hot else 1)
        self.draw_news()
        dpi.scale_canvas(self)

    def draw_news(self):
        """The blue star of a thing that is new in this update, until it has been opened once (see news.py)."""
        key = "Silly/" + self.key
        if not news.is_new(key):
            return
        news.draw_star(self, 17, 17, 22, tags=("newstar",))
        if getattr(self, "_news_tip", None) is None:
            self._news_tip = news.Tip(self, lambda k=key: news.tip_for(k) if news.is_new(k) else "")
            self.tag_bind("newstar", "<Enter>", lambda e: self._news_tip.schedule(e.x_root, e.y_root))
            self.tag_bind("newstar", "<Leave>", lambda e: self._news_tip.cancel())
