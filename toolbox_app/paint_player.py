"""Two small widgets shared by Paint's Animation and Sprite sheet tabs: a preview that plays frames, and a strip of
frame thumbnails."""
import tkinter as tk

from PIL import Image, ImageTk

from toolbox_app import paint_engine as pe
from toolbox_app import theme


def _pal(widget):
    return getattr(widget, "pal", None) or theme.LAST_PAL or theme.PALETTES["light"]


def fitted(img, w, h, bg_square=8):
    """The picture scaled to fit into w x h (whole-number zoom when enlarging) on the transparency squares."""
    w, h = max(8, w), max(8, h)
    s = min(w / img.width, h / img.height)
    s = max(1, int(s)) if s >= 1 else s
    nw, nh = max(1, round(img.width * s)), max(1, round(img.height * s))
    scaled = img.resize((nw, nh), Image.NEAREST if s >= 1 else Image.LANCZOS)
    bg = pe.checkerboard(nw, nh, bg_square).convert("RGBA")
    return Image.alpha_composite(bg, scaled)


class FramePlayer(tk.Frame):
    """Shows one frame, or plays all of them at `fps`."""

    def __init__(self, parent, count, image, fps=lambda: 12, loop=lambda: True):
        super().__init__(parent)
        self.count, self.image, self.fps, self.loop = count, image, fps, loop
        self.pos, self.playing, self._job, self._photo = 0, False, None, None
        self.canvas = tk.Canvas(self, width=320, height=240, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.show(self.pos))
        self.item = self.canvas.create_image(0, 0, anchor="center")
        self.canvas.configure(bg=_pal(self)["surface"])

    def recolor(self, pal):
        self.canvas.configure(bg=pal["surface"])

    def show(self, i):
        n = self.count()
        self.pos = max(0, min(i, n - 1)) if n else 0
        if not n:
            self.canvas.itemconfigure(self.item, image="")
            return
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w < 10 or h < 10:
            return
        try:
            self._photo = ImageTk.PhotoImage(fitted(self.image(self.pos), w - 8, h - 8))
        except (OSError, ValueError, tk.TclError):
            return
        self.canvas.itemconfigure(self.item, image=self._photo)
        self.canvas.coords(self.item, w // 2, h // 2)

    def play(self, start=0):
        if self.playing or not self.count():
            return False
        self.playing, self.pos = True, start if 0 <= start < self.count() else 0
        self._tick()
        return True

    def _tick(self):
        self._job = None
        if not self.playing:
            return
        n = self.count()
        if not n:
            self.stop()
            return
        self.show(self.pos)
        nxt = self.pos + 1
        if nxt >= n:
            if not self.loop():
                self.playing = False
                self.on_finished()
                return
            nxt = 0
        self.pos = nxt
        self._job = self.after(max(15, int(1000 / max(1, self.fps()))), self._tick)

    def on_finished(self):
        """Overridden by the owner (the Play button goes back to saying Play)."""

    def stop(self):
        self.playing = False
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def destroy(self):
        self.stop()
        super().destroy()


class FrameStrip(tk.Frame):
    """Thumbnails in a row. Click selects (Ctrl/Shift for several when `multi`), double-click opens."""
    CELL, THUMB = 92, 72

    def __init__(self, parent, multi=False, height=118):
        super().__init__(parent)
        self.multi = multi
        self.items = []                              # [(image, label)]
        self.selected, self.anchor = [], None
        self.on_select = self.on_open = lambda: None
        self._photos = {}
        self.canvas = tk.Canvas(self, height=height, highlightthickness=0, bd=0)
        self.sb = tk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=self.sb.set)
        self.canvas.pack(fill="x")
        self.sb.pack(fill="x")
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<Double-Button-1>", self._double)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind(seq, self._wheel)
        self.canvas.configure(bg=_pal(self)["surface"])

    def recolor(self, pal):
        self.canvas.configure(bg=pal["surface"])
        self.redraw()

    def _wheel(self, e):
        step = -1 if (getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0) else 1
        self.canvas.xview_scroll(step * 3, "units")

    def set_items(self, items, selected=None):
        self.items = list(items)
        n = len(self.items)
        self.selected = [i for i in (selected if selected is not None else self.selected) if 0 <= i < n]
        self.redraw()

    def index_at(self, x):
        i = int(self.canvas.canvasx(x) // self.CELL)
        return i if 0 <= i < len(self.items) else None

    def _click(self, e):
        self.canvas.focus_set()
        i = self.index_at(e.x)
        if i is None:
            return
        if self.multi and e.state & 0x4:                             # Ctrl: add / remove one
            self.selected = sorted(set(self.selected) ^ {i})
        elif self.multi and e.state & 0x1 and self.anchor is not None:   # Shift: a range
            a, b = sorted((self.anchor, i))
            self.selected = list(range(a, b + 1))
        else:
            self.selected = [i]
        if not (self.multi and e.state & 0x1):
            self.anchor = i
        self.redraw()
        self.on_select()

    def _double(self, e):
        i = self.index_at(e.x)
        if i is not None:
            self.selected, self.anchor = [i], i
            self.redraw()
            self.on_open()

    def select(self, i, notify=True):
        if 0 <= i < len(self.items):
            self.selected, self.anchor = [i], i
            self.redraw()
            self.ensure_visible(i)
            if notify:
                self.on_select()

    def ensure_visible(self, i):
        total = max(1, len(self.items) * self.CELL)
        w = max(1, self.canvas.winfo_width())
        left, right = self.canvas.canvasx(0), self.canvas.canvasx(0) + w
        x0, x1 = i * self.CELL, (i + 1) * self.CELL
        if x0 < left:
            self.canvas.xview_moveto(x0 / total)
        elif x1 > right:
            self.canvas.xview_moveto((x1 - w) / total)

    def redraw(self):
        pal = _pal(self)
        c = self.canvas
        c.delete("all")
        self._photos = {}
        for i, (img, label) in enumerate(self.items):
            x0 = i * self.CELL
            on = i in self.selected
            c.create_rectangle(x0 + 2, 2, x0 + self.CELL - 2, self.CELL + 22, fill=pal["accent"] if on else pal["surface"],
                               outline=pal["accent"] if on else pal["border"])
            if img is not None:
                th = fitted(img, self.THUMB, self.THUMB, 6)
                photo = ImageTk.PhotoImage(th)
                self._photos[i] = photo
                c.create_image(x0 + self.CELL // 2, 6 + self.THUMB // 2, image=photo)
            c.create_text(x0 + self.CELL // 2, self.THUMB + 16, text=label, fill=pal["accent_fg"] if on else pal["fg"],
                          font=("Segoe UI", 9))
        c.configure(scrollregion=(0, 0, max(1, len(self.items)) * self.CELL, 1))
