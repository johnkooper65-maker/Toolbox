"""The grid of voices in the Voice changer tab: every voice is a picture tile (like the game tiles in EmuTool). Click one to use
it, click its star to keep it at the front, right-click to rename it or give it your own picture. Voices without a picture get a
drawn one (a colour and a wave that belong to the voice's name)."""
import hashlib
import os
import time
import tkinter as tk

from toolbox_app import theme

TILE_W, TILE_H, PIC_H, GAP, PAD = 116, 140, 96, 10, 10
PICTURE_SIDE = 192                                    # saved pictures are cropped square and shrunk to this
_COVERS = {}


def _hue_rgb(h, s, v):
    import colorsys
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return int(r * 255), int(g * 255), int(b * 255)


def cover(key, size=(TILE_W, PIC_H)):
    """A drawn picture for a voice: a colour fade and a wave, both from the name, so the same voice always looks the same."""
    ck = (key, size)
    img = _COVERS.get(ck)
    if img is not None:
        return img
    from PIL import Image, ImageDraw
    import math
    digest = hashlib.md5(key.encode("utf-8")).digest()
    hue = digest[0] / 255.0
    w, h = size
    img = Image.new("RGB", size)
    top, bottom = _hue_rgb(hue, 0.55, 0.95), _hue_rgb(hue + 0.12, 0.8, 0.55)
    px = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        px.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    freq = 1.5 + digest[1] / 255.0 * 4.5
    amp = 0.18 + digest[2] / 255.0 * 0.22
    wob = digest[3] / 255.0 * 3.0
    pts = []
    for x in range(0, w + 1, 2):
        t = x / w
        env = math.sin(math.pi * t) ** 0.8
        y = h / 2 + math.sin(t * freq * 2 * math.pi + wob) * h * amp * env + math.sin(t * freq * 5.1) * h * 0.04 * env
        pts.append((x, y))
    px.line(pts, fill=(255, 255, 255), width=3)
    _COVERS[ck] = img
    return img


def import_picture(source, folder, key):
    """Copy a picture the person chose into `folder` (square, 192 px) so it keeps working if the original moves.
    Returns the new file's path. Raises OSError / ValueError when the file isn't a picture."""
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(source) as im:
            im.load()
            im = im.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as e:
        raise ValueError("That file isn't a picture Toolbox can read.") from e
    side = min(im.size)
    left, top = (im.width - side) // 2, (im.height - side) // 2
    im = im.crop((left, top, left + side, top + side)).resize((PICTURE_SIDE, PICTURE_SIDE), Image.LANCZOS)
    os.makedirs(folder, exist_ok=True)
    name = hashlib.sha1(("%s%d" % (key, time.time_ns())).encode("utf-8")).hexdigest()[:16] + ".png"
    path = os.path.join(folder, name)
    im.save(path, "PNG")
    return path


def tile_picture(item, size=(TILE_W, PIC_H)):
    """The PIL picture for a tile: their own picture if it can still be read, else the drawn one."""
    path = item.get("picture")
    if path and os.path.isfile(path):
        try:
            from PIL import Image
            with Image.open(path) as im:
                im.load()
                im = im.convert("RGB")
            ratio = size[0] / size[1]                                  # crop the middle to the tile's shape
            nw, nh = (im.width, int(im.width / ratio)) if im.width / im.height < ratio else (int(im.height * ratio), im.height)
            left, top = (im.width - nw) // 2, (im.height - nh) // 2
            im = im.crop((left, top, left + nw, top + nh))
            return im.resize(size)
        except (OSError, ValueError):
            pass
    return cover(item["key"], size)


class VoiceGrid(tk.Canvas):
    """on_pick(key): a tile was clicked. on_fav(key): its star was clicked. on_menu(key, x_root, y_root): right-click."""

    def __init__(self, parent, on_pick, on_fav, on_menu, height=300):
        super().__init__(parent, highlightthickness=0, bd=0, height=height, yscrollincrement=20)
        self.on_pick, self.on_fav, self.on_menu = on_pick, on_fav, on_menu
        self.items, self.current = [], ""
        self.tiles = {}                                  # key -> (x, y)
        self.hover = None
        self.bg, self.fg = "#16181d", "#e6e8eb"
        self.accent = "#3b82f6"
        self._photos = {}
        self._content_h = 0
        self.bind("<Configure>", lambda e: self.relayout())
        self.bind("<Button-1>", self._click)
        self.bind("<Button-3>", self._menu)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        from toolbox_app.scroll import install_wheel
        install_wheel(self)

    def recolor(self, pal):
        self.bg, self.fg, self.accent = pal["bg"], pal["fg"], pal["accent"]
        self.configure(bg=pal["bg"])
        self.relayout()

    def set_items(self, items, current=""):
        self.items, self.current = list(items), current
        self.relayout()

    def set_current(self, key):
        if key != self.current:
            self.current = key
            self.relayout()

    # ---- drawing
    def relayout(self):
        width = self.winfo_width()
        if width < 40:
            return
        top = self.canvasy(0)
        self.delete("all")
        self.tiles = {}
        self._photos = {}
        if not self.items:
            self._content_h = 0
            self.configure(scrollregion=(0, 0, width, 1))
            return
        from PIL import ImageTk
        cols = max(1, (width - 2 * PAD + GAP) // (TILE_W + GAP))
        left = max(PAD, (width - (cols * TILE_W + (cols - 1) * GAP)) // 2)
        for n, it in enumerate(self.items):
            x, y = left + (n % cols) * (TILE_W + GAP), PAD + (n // cols) * (TILE_H + GAP)
            self.tiles[it["key"]] = (x, y)
            photo = ImageTk.PhotoImage(tile_picture(it))
            self._photos[it["key"]] = photo
            self.create_image(x, y, image=photo, anchor="nw")
            picked = it["key"] == self.current
            self.create_rectangle(x, y, x + TILE_W, y + TILE_H, outline=self.accent if picked else self.bg, width=3 if picked else 1)
            self.create_text(x + TILE_W // 2, y + PIC_H + 22, text=it["name"], fill=self.fg, width=TILE_W - 8,
                             font=theme.fnt(9, "bold" if picked else "normal"), justify="center")
            self.create_text(x + TILE_W - 15, y + 15, text="★" if it["fav"] else "☆", fill="#ffd54a" if it["fav"] else "#ffffff",
                             font=theme.fnt(14))
        rows = (len(self.items) + cols - 1) // cols
        self._content_h = PAD * 2 + rows * TILE_H + (rows - 1) * GAP
        h = max(self._content_h, self.winfo_height())
        self.configure(scrollregion=(0, 0, width, h))
        self.yview_moveto(min(1.0, top / h) if h else 0)

    # ---- mouse
    def hit(self, event):
        """(key, on_the_star) of the tile under the pointer, or (None, False)."""
        cx, cy = self.canvasx(event.x), self.canvasy(event.y)
        for key, (x, y) in self.tiles.items():
            if x <= cx <= x + TILE_W and y <= cy <= y + TILE_H:
                return key, (cx > x + TILE_W - 32 and cy < y + 32)
        return None, False

    def _click(self, event):
        key, star = self.hit(event)
        if key is not None:
            (self.on_fav if star else self.on_pick)(key)

    def _menu(self, event):
        key, _ = self.hit(event)
        if key is not None:
            self.on_menu(key, event.x_root, event.y_root)

    def _motion(self, event):
        key, _ = self.hit(event)
        self._set_hover(key)

    def _set_hover(self, key):
        if key != self.hover:
            self.hover = key
            self.configure(cursor="hand2" if key else "")

    # ---- scrolling
    def scroll_by(self, units):
        if self._content_h <= self.winfo_height():
            return False
        self.yview_scroll(units, "units")
        return True
