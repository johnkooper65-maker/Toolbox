"""Dynamic MP3 player: import folders/files, browse your music with cover art, build your own albums
(playlists), and play with shuffle, repeat, skip and rewind - like Spotify's transport bar, just local."""
import os
import queue
import sys
import threading
import tkinter as tk
from collections import OrderedDict
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import mp3_engine as me
from toolbox_app import mp3_extras as mx
from toolbox_app import mp3_extras_ui as mxu
from toolbox_app import mp3_index as mi
from toolbox_app import theme, timejump
from toolbox_app import fx
from toolbox_app.core import (BaseTool, bind_delete, confirm_pc_delete, focus_when_idle, fs_delete, load_config,
                              log_error, open_folder, save_config)
from toolbox_app.menu import ask_name, popup, rounded_mask, themed_menu
from toolbox_app.rubberband import RubberBand
from toolbox_app.scroll import install_wheel
from toolbox_app.theme import PALETTES

CONFIG_KEY = "mp3player"
SORT_LABELS = [("folder", "Imported folder"), ("date", "Date added"), ("alpha", "Title (A-Z)"),
               ("artist", "Artist"), ("album", "Album")]
NOTE_COLORS = ["#5b4bd6", "#0e7c66", "#db2777", "#2f6fdb", "#c62828", "#15803d", "#b45309", "#6d3fd1"]


def _resample():
    from PIL import Image
    return getattr(Image, "Resampling", Image).LANCZOS


def _art_color(path):
    h = 0
    for ch in str(path):
        h = (h * 31 + ord(ch)) & 0xFFFFFF
    return NOTE_COLORS[h % len(NOTE_COLORS)]


def _placeholder_art(size, color):
    """A rounded tile in `color` with a simple music note, for tracks without cover art."""
    from PIL import Image, ImageColor, ImageDraw
    S = size * 4
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * .18), fill=ImageColor.getrgb(color))
    w = .06 * S
    for x in (.38, .64):
        d.ellipse([(x - .1) * S, .64 * S, (x + .08) * S, .80 * S], fill="white")
        d.rectangle([(x + .08) * S - w, .30 * S, (x + .08) * S, .72 * S], fill="white")
    d.polygon([(.34 * S, .30 * S), (.34 * S, .40 * S), (.74 * S, .35 * S), (.74 * S, .25 * S)], fill="white")
    return im.resize((size, size), _resample())


def _load_art(path, size):
    """The track's cover art (if it has one) as a rounded square PIL image, or None."""
    from PIL import Image, ImageChops, ImageOps
    if not path or not Path(path).is_file():
        return None
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGBA")
            im = ImageOps.fit(im, (size, size), _resample())
    except Exception:                                        # noqa: BLE001 - a broken picture shouldn't crash the UI
        return None
    mask = rounded_mask(size)
    im.putalpha(ImageChops.multiply(im.getchannel("A"), mask))
    return im


def _tile_image(track, size):
    from PIL import ImageTk
    im = _load_art(track.get("art"), size) if track else None
    if im is None:
        im = _placeholder_art(size, _art_color((track or {}).get("path", "")))
    return ImageTk.PhotoImage(im)


# ================================================================ the grid of track tiles
class TrackGrid(tk.Canvas):
    """Your music as picture tiles: click to play, right-click for the menu. Modeled on the soundboard's
    tile grid, with cover art instead of flat colour."""
    TILE_W, TILE_H, ART, GAP, PAD = 140, 168, 108, 14, 16

    def __init__(self, parent, on_play, on_menu):
        super().__init__(parent, highlightthickness=0, bd=0, height=320, yscrollincrement=20)
        self.on_play, self.on_menu = on_play, on_menu
        self.items = []
        self._index = {}                           # path -> position in items (for reveal)
        self.now_playing = None
        self.tiles = {}
        self.hover = None
        self.selected = None                       # the tile last clicked (the Delete key acts on it)
        self.chosen = set()                        # every selected tile (Ctrl+click adds / removes, Ctrl+A takes all)
        self.on_delete = None                      # called with a track path when Delete is pressed
        self.on_delete_many = None                 # called with a list of paths when Delete is pressed on several
        self.on_menu_many = None                   # called with (paths, x_root, y_root) for a right-click on several
        self.empty_text = "No songs here yet - add a folder or some files to get started."
        self.fg = "#9aa0a6"
        self.fg_main = "#ffffff"
        self.listing = False                       # True: one song per row instead of picture tiles
        self.zoom = 1.0                            # Ctrl + wheel
        self.on_zoom = None                        # called with the new zoom so the tool can remember it
        self._photos = OrderedDict()               # (path, size) -> PhotoImage (a reference so Tk doesn't drop it; bounded)
        self._holders = {}                         # size -> {color: PhotoImage} placeholders, shared by all songs
        self._art_wanted = set()                   # (path, size) being loaded in the background
        self._art_failed = set()
        self._art_jobs = queue.Queue()
        self._art_done = queue.Queue()
        self._art_thread = None
        self._art_poll = None
        self._content_h = 0
        self._cols, self._left, self._rowh = 1, self.PAD, 1
        self._tw = self._th = self._art = 1
        self._sb = None
        self._band = RubberBand(self, self._hits_in, self._band_select, accent=lambda: self.accent)
        self._pending = None                       # the tile pressed (it plays when the button comes up without a drag)
        self.accent = "#3b82f6"
        self.configure(yscrollcommand=self._on_scroll)   # always on, so scrolling re-renders even with no
                                                          # attached scrollbar (wheel-only use, tests, etc.)
        self.bind("<Configure>", lambda e: self.relayout())
        self.bind("<ButtonPress-1>", self._press_evt)
        self.bind("<B1-Motion>", self._drag_evt)
        self.bind("<ButtonRelease-1>", self._release_evt)
        self.bind("<Control-Button-1>", self._ctrl_click)
        for seq in ("<Control-MouseWheel>", "<Control-Button-4>", "<Control-Button-5>"):
            self.bind(seq, self._on_zoom)
        self.bind("<Button-3>", self._menu)
        self.bind("<Control-a>", self._select_all)
        self.bind("<Control-A>", self._select_all)
        self.bind("<Escape>", lambda e: self.clear_selection())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        install_wheel(self)
        bind_delete(self, self._delete_key)
        focus_when_idle(self)

    def attach_scrollbar(self, sb):
        """Hook up an external ttk.Scrollbar so dragging it moves the grid too."""
        self._sb = sb

    def _on_scroll(self, lo, hi):
        if self._sb is not None:
            self._sb.set(lo, hi)
        self._render_visible()

    ZOOM_MIN, ZOOM_MAX, ZOOM_STEP = 0.6, 2.0, 1.12

    def _on_zoom(self, event):
        """Ctrl + wheel: bigger / smaller tiles (or rows)."""
        up = getattr(event, "num", 0) == 4 or getattr(event, "delta", 0) > 0
        self.set_zoom(self.zoom * (self.ZOOM_STEP if up else 1 / self.ZOOM_STEP))
        return "break"

    def set_zoom(self, zoom, notify=True):
        zoom = round(max(self.ZOOM_MIN, min(self.ZOOM_MAX, float(zoom))), 3)
        if zoom == self.zoom:
            return
        self.zoom = zoom
        self.relayout()
        if notify and self.on_zoom is not None:
            self.on_zoom(zoom)

    def set_listing(self, on):
        self.listing = bool(on)
        self.yview_moveto(0)
        self.relayout()

    def recolor(self, pal):
        self.fg = pal["muted"]
        self.fg_main = pal["fg"]
        self.accent = pal.get("accent", self.accent)
        self.configure(bg=pal["bg"])
        self.relayout()

    def set_items(self, items, empty_text=None):
        self.items = list(items)
        if empty_text is not None:
            self.empty_text = empty_text
        shown = {t.get("path") for t in self.items}
        if self.selected not in shown:
            self.selected = None
        self.chosen &= shown                        # a song that is no longer listed (search, delete) is unselected
        self._index = {t.get("path"): i for i, t in enumerate(self.items)}
        self.relayout()

    def set_now_playing(self, path):
        if path == self.now_playing:
            return
        old, self.now_playing = self.now_playing, path
        for p in (old, path):
            if p in self.tiles:
                self._style_tile(p)

    ROW_H = 54

    def _tile_size(self):
        k = max(0.8, min(1.6, theme.TEXT_SCALE)) * self.zoom
        if self.listing:
            h = max(30, int(self.ROW_H * k))
            return max(100, self.winfo_width() - 2 * self.PAD), h, h - 10
        return int(self.TILE_W * k), int(self.TILE_H * k), int(self.ART * k)

    class _Layout:
        """The (track, x, y) of every item, worked out on demand - nothing is stored per song."""

        def __init__(self, grid):
            self.g = grid

        def __len__(self):
            return len(self.g.items)

        def __getitem__(self, n):
            g = self.g
            return g.items[n], *g._pos(n)

        def __iter__(self):
            for n in range(len(self)):
                yield self[n]

        def __bool__(self):
            return bool(self.g.items)

    @property
    def _layout(self):
        return TrackGrid._Layout(self)

    def _pos(self, n):
        x = self._left + (n % self._cols) * (self._tw + self.GAP)
        y = self.PAD + (n // self._cols) * self._rowh
        return x, y

    def relayout(self):
        """Works out the geometry (a few numbers - positions are computed when needed, not stored per song) and draws
        only what is on screen. Cheap however many songs there are."""
        width = self.winfo_width()
        if width < 40:
            return
        top = self.canvasy(0)
        self.delete("all")
        self.tiles = {}
        self._band.cancel()
        self._tw, self._th, self._art = self._tile_size()
        if not self.items:
            self.create_text(width // 2, 60, text=self.empty_text, fill=self.fg, font=theme.fnt(11),
                             justify="center", width=max(220, width - 80))
            self._content_h = 0
            self.configure(scrollregion=(0, 0, width, 1))
            return
        tw, th = self._tw, self._th
        gap_y = 4 if self.listing else self.GAP
        self._cols = 1 if self.listing else max(1, (width - 2 * self.PAD + self.GAP) // (tw + self.GAP))
        self._left = self.PAD if self.listing else max(
            self.PAD, (width - (self._cols * tw + (self._cols - 1) * self.GAP)) // 2)
        self._rowh = th + gap_y
        rows = (len(self.items) + self._cols - 1) // self._cols
        self._content_h = self.PAD * 2 + rows * th + (rows - 1) * gap_y
        h = max(self._content_h, self.winfo_height())
        self.configure(scrollregion=(0, 0, width, h))
        self.yview_moveto(min(1.0, top / h) if h else 0)
        self._render_visible()

    def _render_visible(self):
        """Draws only the tiles currently on screen (plus a one-row buffer above/below so scrolling doesn't pop).
        The first and last visible row are worked out with arithmetic, so a library of 100 000 songs costs the same
        as one of 100."""
        if not self.items:
            return
        tw, th, art = self._tw, self._th, self._art
        top = self.canvasy(0) - th
        bottom = self.canvasy(0) + max(self.winfo_height(), 1) + th
        first = max(0, int((top - self.PAD) // self._rowh)) * self._cols
        last = min(len(self.items), (int((bottom - self.PAD) // self._rowh) + 1) * self._cols)
        self.delete("tile")
        self.tiles = {}
        for n in range(first, last):
            x, y = self._pos(n)
            self._draw_tile(self.items[n], x, y, tw, th, art)
        self._band_to_front()

    def _band_to_front(self):
        if self._band.active:
            self.tag_raise("rubberband")

    # ---- cover pictures: a placeholder at once, the real picture loaded in the background when it is on screen
    PHOTO_LIMIT = 700

    def _holder(self, track, size):
        color = _art_color(track.get("path", ""))
        by = self._holders.setdefault(size, {})
        photo = by.get(color)
        if photo is None:
            from PIL import ImageTk
            photo = by[color] = ImageTk.PhotoImage(_placeholder_art(size, color))
        return photo

    def _photo(self, track, art):
        path = track["path"]
        key = (path, art)
        photo = self._photos.get(key)
        if photo is not None:
            self._photos.move_to_end(key)
            return photo
        if track.get("art") and key not in self._art_failed:
            if key not in self._art_wanted:
                self._art_wanted.add(key)
                self._art_jobs.put((key, track["art"], art))
                self._start_art_thread()
        return self._holder(track, art)

    def _start_art_thread(self):
        if self._art_thread is None or not self._art_thread.is_alive():
            self._art_thread = threading.Thread(target=self._art_worker, daemon=True)
            self._art_thread.start()
        if self._art_poll is None:
            self._art_poll = self.after(30, self._poll_art)

    def _art_worker(self):
        while True:
            try:
                key, file, size = self._art_jobs.get(timeout=2.0)
            except queue.Empty:
                return
            try:
                im = _load_art(file, size)
            except Exception:                              # noqa: BLE001
                im = None
            self._art_done.put((key, im))

    def _poll_art(self):
        self._art_poll = None
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        from PIL import ImageTk
        for _ in range(6):                                  # a few pictures per tick keeps scrolling smooth
            try:
                key, im = self._art_done.get_nowait()
            except queue.Empty:
                break
            self._art_wanted.discard(key)
            if im is None:
                self._art_failed.add(key)
                continue
            photo = ImageTk.PhotoImage(im)
            self._photos[key] = photo
            while len(self._photos) > self.PHOTO_LIMIT:
                self._photos.popitem(last=False)
            tile = self.tiles.get(key[0])
            if tile is not None and tile.get("img") is not None and tile.get("art") == key[1]:
                self.itemconfigure(tile["img"], image=photo)
        if self._art_wanted or not self._art_done.empty() or not self._art_jobs.empty():
            self._art_poll = self.after(30, self._poll_art)

    def _draw_row(self, track, x, y, w, h, art):
        """List layout: a small cover on the left, the title and the artist / album next to it, the length at the right."""
        path = track["path"]
        photo = self._photo(track, art)
        ax = x + 6
        img = self.create_image(ax, y + 5, image=photo, anchor="nw", tags=("tile",))
        tx = ax + art + 12
        self.create_text(tx, y + h * 0.34, text=track["title"], fill=self.fg_main, anchor="w", width=max(60, w - art - 120),
                         font=theme.fnt(10, "bold"), tags=("tile",))
        sub = " \u00b7 ".join(x_ for x_ in (track.get("artist"), track.get("album")) if x_)
        if sub:
            self.create_text(tx, y + h * 0.70, text=sub, fill=self.fg, anchor="w", width=max(60, w - art - 120),
                             font=theme.fnt(9), tags=("tile",))
        if track.get("duration"):
            self.create_text(x + w - 10, y + h / 2, text=me.mmss(track["duration"]), fill=self.fg, anchor="e",
                             font=theme.fnt(9), tags=("tile",))
        ring = self.create_rectangle(x + 1, y + 1, x + w - 1, y + h - 1, outline="", width=2, tags=("tile",))
        self.tiles[path] = {"x": x, "y": y, "w": w, "h": h, "art": art, "ax": ax, "img": img, "ring": ring,
                            "title": None, "sub": None, "dur": None, "ay": y + 5}
        self._style_tile(path)

    def _draw_tile(self, track, x, y, tw, th, art):
        if self.listing:
            return self._draw_row(track, x, y, tw, th, art)
        path = track["path"]
        photo = self._photo(track, art)
        ax = x + (tw - art) // 2
        img = self.create_image(ax, y, image=photo, anchor="nw", tags=("tile",))
        title = self.create_text(x + tw // 2, y + art + 10, text=track["title"], fill=self.fg_main,
                                 width=tw - 10, font=theme.fnt(10, "bold"), justify="center", tags=("tile",))
        sub = track.get("artist") or track.get("album") or ""
        sub_id = None
        if sub:
            sub_id = self.create_text(x + tw // 2, y + art + 28, text=sub, fill=self.fg, width=tw - 10,
                                      font=theme.fnt(9), justify="center", tags=("tile",))
        dur_id = None
        if track.get("duration"):
            dur_id = self.create_text(ax + art - 5, y + art - 7, text=me.mmss(track["duration"]), fill="#ffffff",
                                      anchor="se", font=theme.fnt(8), tags=("tile",))
        ring = self.create_rectangle(ax - 3, y - 3, ax + art + 3, y + art + 3, outline="", width=3, tags=("tile",))
        self.tiles[path] = {"x": x, "y": y, "w": tw, "h": th, "art": art, "ax": ax, "img": img, "ring": ring,
                            "title": title, "sub": sub_id, "dur": dur_id}
        self._style_tile(path)

    def _style_tile(self, path):
        t = self.tiles.get(path)
        if t is None:
            return
        playing = path == self.now_playing
        hover = path == self.hover
        chosen = path in self.chosen and len(self.chosen) > 1
        outline = (theme.PALETTES["dark"]["accent"] if playing else "#60a5fa" if chosen
                   else "#e5e7eb" if path == self.selected
                   else "#9aa0a6" if hover else "")
        self.itemconfigure(t["ring"], outline=outline)
        self.delete("pickmark_" + str(abs(hash(path))))
        if chosen:
            self.create_text(t["ax"] + t["art"] - 12, t.get("ay", t["y"]) + 12, text="\u2713", fill="#60a5fa",
                             font=theme.fnt(12, "bold"), tags=("pickmark_" + str(abs(hash(path))), "tile"))
        self.delete("playmark_" + str(abs(hash(path))))
        if playing:
            tag = "playmark_" + str(abs(hash(path)))
            self.create_text(t["ax"] + 12, t.get("ay", t["y"]) + 12, text="▶", fill="#ffffff", font=theme.fnt(11),
                             tags=(tag, "tile"))

    def _hit(self, event):
        cx, cy = self.canvasx(event.x), self.canvasy(event.y)
        for path, t in self.tiles.items():
            if t["x"] <= cx <= t["x"] + t["w"] and t["y"] <= cy <= t["y"] + t["h"]:
                return path
        return None

    def _restyle(self, paths):
        for p in paths:
            if p is not None and p in self.tiles:
                self._style_tile(p)

    def _select(self, path):
        """Make `path` the only selected tile."""
        before = set(self.chosen) | {self.selected}
        self.selected = path
        self.chosen = {path} if path is not None else set()
        self._restyle(before | {path})

    def reveal(self, path):
        """Select a song and scroll so it is on screen."""
        self.update_idletasks()
        n = self._index.get(path)
        if n is None:
            return False
        _x, y = self._pos(n)
        self._select(path)
        total = max(self._content_h, 1)
        self.yview_moveto(max(0.0, min(1.0, (y - self._th) / total)))
        self._render_visible()
        self._restyle({path})
        return True

    def clear_selection(self):
        before = set(self.chosen) | {self.selected}
        self.selected, self.chosen = None, set()
        self._restyle(before)
        return "break"

    def _click(self, event):
        """A plain click on a song plays it; a click on empty space clears the selection."""
        if event.state & 0x0004:                    # Ctrl is handled by _ctrl_click
            return
        path = self._hit(event)
        if path is not None:
            self._select(path)
            self.on_play(path)
        else:
            self.clear_selection()

    # ---- press / drag / release: a click plays, a drag pulls a selection rectangle
    def _press_evt(self, event):
        self.focus_set()
        self._pending = self._hit(event)
        self._band.press(event)
        if self._pending is not None:
            self._select(self._pending)

    def _drag_evt(self, event):
        if self._band.motion(event):
            self._pending = None
            return "break"

    def _release_evt(self, event):
        if self._band.release(event):
            self._pending = None
            return "break"
        path, self._pending = self._pending, None
        if event.state & 0x0004:
            return
        if path is not None and path == self._hit(event):
            self._select(path)
            self.on_play(path)
        elif path is None:
            self.clear_selection()

    def _hits_in(self, x0, y0, x1, y1):
        """The paths of the songs that touch this box (canvas coordinates) - only the rows it covers are looked at."""
        if not self.items:
            return set()
        tw, th = self._tw, self._th
        r0 = max(0, int((y0 - self.PAD) // self._rowh))
        r1 = int((y1 - self.PAD) // self._rowh)
        out = set()
        for r in range(r0, r1 + 1):
            ry = self.PAD + r * self._rowh
            if ry + th < y0 or ry > y1:
                continue
            for c in range(self._cols):
                n = r * self._cols + c
                if n >= len(self.items):
                    break
                x = self._left + c * (tw + self.GAP)
                if x + tw < x0 or x > x1:
                    continue
                out.add(self.items[n]["path"])
        return out

    def _band_select(self, paths):
        """The rectangle covers these songs now: they are the selection."""
        before = set(self.chosen) | {self.selected}
        self.chosen = set(paths)
        if self.selected not in self.chosen:
            first = next((t["path"] for t in self.items if t["path"] in self.chosen), None) if len(self.chosen) < 5000 else None
            self.selected = first
        self._restyle(before | self.chosen)

    def _ctrl_click(self, event):
        """Ctrl+click: add the song to the selection, or take it out again. Nothing starts playing. Dragging from
        here adds the songs inside the rectangle to the selection."""
        path = self._hit(event)
        self._pending = None
        if path is None:
            self._band.press(event, additive=True, base=self.chosen)
            return "break"
        before = set(self.chosen) | {self.selected}
        if path in self.chosen:
            self.chosen.discard(path)
            self.selected = next(iter(self.chosen), None) if self.selected == path else self.selected
        else:
            self.chosen.add(path)
            self.selected = path
        self._restyle(before | {path})
        self._band.press(event, additive=True, base=self.chosen)
        self.focus_set()
        return "break"

    def _select_all(self, _event=None):
        """Ctrl+A: every song that is listed (what the search lets through)."""
        before = set(self.chosen) | {self.selected}
        self.chosen = {t["path"] for t in self.items}
        if self.selected not in self.chosen:
            self.selected = next(iter(self.chosen), None)
        self._restyle(before | self.chosen)
        return "break"

    def selected_paths(self):
        """The selected songs in the order they are listed."""
        return [t["path"] for t in self.items if t["path"] in self.chosen]

    def _menu(self, event):
        path = self._hit(event)
        if path is None:
            return
        if path in self.chosen and len(self.chosen) > 1 and self.on_menu_many is not None:
            self.on_menu_many(self.selected_paths(), event.x_root, event.y_root)
            return
        self._select(path)
        self.on_menu(path, event.x_root, event.y_root)

    def _delete_key(self):
        """Delete acts on every selected song, or else the tile under the pointer, or the one last clicked."""
        if len(self.chosen) > 1 and self.on_delete_many is not None:
            self.on_delete_many(self.selected_paths())
            return
        target = self.hover if self.hover in self.tiles else self.selected
        if target is not None and self.on_delete is not None:
            self.on_delete(target)

    def _motion(self, event):
        path = self._hit(event)
        self._set_hover(path)
        self.configure(cursor="hand2" if path else "")

    def _set_hover(self, path):
        if path == self.hover:
            return
        old, self.hover = self.hover, path
        for p in (old, path):
            if p is not None and p in self.tiles:
                self._style_tile(p)

    def scroll_by(self, units):
        if self._content_h <= self.winfo_height():
            return False
        self.yview_scroll(units, "units")
        return True


# ================================================================ tag editor dialog
def ask_tags(parent, title, initial, apply_theme, mixed=(), note=""):
    """A small themed form with one box per tag. `initial` maps field -> text; fields in `mixed` differ between the
    chosen songs (their box starts empty and only changes the songs when something is typed in it). Returns
    {field: text} for the fields the person changed, or None when cancelled."""
    top = parent.winfo_toplevel()
    dlg = tk.Toplevel(top)
    dlg.title(title)
    dlg.transient(top)
    dlg.resizable(False, False)
    body = tk.Frame(dlg)
    body.pack(padx=18, pady=16)
    if note:
        tk.Label(body, text=note, anchor="w", justify="left", wraplength=380).pack(fill="x", pady=(0, 8))
    form = tk.Frame(body)
    form.pack(fill="x")
    vars_ = {}
    first = None
    for row, (key, label) in enumerate(mi.EDIT_FIELDS):
        if key not in initial:
            continue
        tk.Label(form, text=label, anchor="w", width=13).grid(row=row, column=0, sticky="w", pady=3)
        var = tk.StringVar(value="" if key in mixed else initial[key])
        entry = tk.Entry(form, textvariable=var, width=34, font=("Segoe UI", 10))
        entry.grid(row=row, column=1, pady=3, ipady=2)
        if key in mixed:
            tk.Label(form, text="(different)", fg="#888888", font=("Segoe UI", 8)).grid(row=row, column=2, padx=(6, 0))
        vars_[key] = var
        first = first or entry
        entry.bind("<Return>", lambda e: ok())
    result = {"value": None}

    def ok(event=None):
        changed = {}
        for key, var in vars_.items():
            text = var.get().strip()
            if key in mixed:
                if text:
                    changed[key] = text
            elif text != initial[key].strip():
                changed[key] = text
        result["value"] = changed
        dlg.destroy()

    def cancel(event=None):
        dlg.destroy()

    row = tk.Frame(body)
    row.pack(fill="x", pady=(14, 0))
    tk.Button(row, text="Save", width=10, font=("Segoe UI", 10, "bold"), command=ok).pack(side="right")
    tk.Button(row, text="Cancel", width=10, command=cancel).pack(side="right", padx=(0, 8))
    dlg.bind("<Escape>", cancel)
    apply_theme(dlg)
    dlg.update_idletasks()
    x = top.winfo_rootx() + (top.winfo_width() - dlg.winfo_reqwidth()) // 2
    y = top.winfo_rooty() + (top.winfo_height() - dlg.winfo_reqheight()) // 3
    dlg.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    try:
        dlg.grab_set()
    except tk.TclError:
        pass
    if first is not None:
        first.focus_set()
    top.wait_window(dlg)
    return result["value"]


# ================================================================ the tool
class Mp3PlayerTool(BaseTool):
    TITLE = "MP3 Player"
    # Tests (and nothing else) replace these:
    library_factory = staticmethod(lambda: me.Library(check_files=False))      # files are checked later, in the background
    player_factory = staticmethod(lambda: me.Player())
    problem_check = staticmethod(me.playback_problem)
    lyrics_get = None                                        # replaced in tests: how the lyrics service is asked
    lyrics_cache_dir = None
    media_listener_factory = None                            # replaced in tests: what listens for the media keys
    force_media_keys = False                                 # (media keys are only listened for on Windows, unless a test says so)
    SLEEP_CHOICES = (15, 30, 45, 60, 90)
    CROSSFADE_CHOICES = (2, 4, 6, 8, 10, 12)

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.pal = None
        self.library = self.library_factory()
        self.index = mi.SearchIndex()                       # one ready-made text per song: a search never reads a file
        self.index.rebuild(self.library.tracks)
        self._indexed_version = self.library.version
        self._search_token = 0                              # a newer search (or Escape) makes the running one stop
        self._search_job = None                             # the pending (debounced) search
        self._search_results = queue.Queue()
        self._search_poll = None
        self.searching = False
        self._index_cancel = threading.Event()              # Cancel on the "Indexing your music" bar
        self._index_running = False
        self.group_kind = "custom"                          # which albums the left list shows (Settings of the list: by artist, genre ...)
        self._group_ids = []
        self.player = self.player_factory()
        self.player.on_finished = lambda: self.post("finished")
        self.player.on_error = lambda msg: self.post("error", msg)
        self.player.on_crossfaded = lambda path: self.post("crossfaded", path)
        self.queue = me.PlaylistController()
        cfg = load_config().get(CONFIG_KEY)
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.queue.set_shuffle(bool(self.cfg.get("shuffle")))
        self.queue.set_repeat(self.cfg.get("repeat", "off"))
        self.player.set_volume(float(self.cfg.get("volume", 0.8)))
        self._apply_audio_settings()
        self.sort = self.cfg.get("sort", "folder") if self.cfg.get("sort") in me.SORTS else "folder"
        self.view = ("all", None)
        self.pick_cb = None
        self.up_next = []                                    # the "Add to queue" list: songs that play before the album goes on
        self.now_path = None                                 # the song that is really playing (may come from the queue)
        self.sleep = mx.SleepTimer()
        self.lyrics_panel = self.eq_window = self.mini = self.media = None
        self._lyrics_token = 0
        self._prepared_for = None                            # the song a crossfade was prepared from
        self._extras_id = None
        self._sleep_fading = False
        self._reveal = None
        self._seeking = False
        self._tick_id = None
        self.problem = self.problem_check()
        self._build_ui()
        self.refresh_albums()
        self.refresh_folders()
        self.refresh_grid()
        self.start_polling()
        self._tick()
        self._extras_tick()
        self._start_media_keys()
        self._bind_keys()
        self.after(400, self._start_background_index)       # the library is checked and completed without blocking the window

    # ---------- keyboard ----------
    SEEK_STEP = 5                                            # seconds a Left / Right press skips or rewinds
    VOLUME_STEP = 5                                          # percent an Up / Down press changes the volume
    _TYPING = (tk.Entry, tk.Text, ttk.Entry, ttk.Combobox, tk.Spinbox, tk.Listbox)

    def _bind_keys(self):
        """Left / Right rewind and skip 5 s, Ctrl+Left / Ctrl+Right go to the previous / next song, Up / Down change
        the volume and Space plays or pauses (only while the player is shown and nobody is typing)."""
        top = self.winfo_toplevel()
        self._key_ids = []
        for seq, fn in (("<Left>", lambda: self.seek_by(-self.SEEK_STEP)),
                        ("<Right>", lambda: self.seek_by(self.SEEK_STEP)),
                        ("<Control-Left>", self.previous_track), ("<Control-Right>", self.next_track),
                        ("<Up>", lambda: self.volume_by(self.VOLUME_STEP)),
                        ("<Down>", lambda: self.volume_by(-self.VOLUME_STEP)),
                        ("<space>", self.toggle_play)):
            handler = self._key_handler(fn)
            self._key_ids.append((seq, top.bind(seq, handler, add="+"), top))

    def _key_handler(self, fn):
        def handle(event):
            if not self.keys_active(event.widget):
                return None
            if event.keysym == "space" and isinstance(event.widget, (tk.Button, ttk.Button, tk.Checkbutton)):
                return None                                  # Space presses the focused button itself
            fn()
            return "break"
        return handle

    def keys_active(self, widget=None):
        """True when the arrow keys belong to the player: it is on screen and the focus is not in a text box."""
        try:
            if not self.alive or not self.winfo_viewable():
                return False
            if widget is None:
                widget = self.focus_get()
            if isinstance(widget, self._TYPING):
                return False
            if isinstance(widget, (ttk.Scale, ttk.Scrollbar, ttk.Notebook, tk.Scale)):
                return False
            return str(widget).startswith(str(self))
        except (tk.TclError, KeyError):
            return False

    def seek_by(self, seconds):
        if self.player.frames is None:
            return
        track = self.library.tracks.get(self.now_path or self.queue.current())
        length = float(track["duration"]) if track else 0.0
        now = self.player.position()
        target = max(0.0, now + seconds)
        if length:
            target = min(target, max(0.0, length - 0.2))
        self.player.seek(target)
        self.seek_var.set(target)
        self.elapsed_lbl.configure(text=me.mmss(target))

    def jump_to_time(self):
        """Click on a time next to the seek bar: ask where to go in the song and go there."""
        if self.player.frames is None:
            return
        track = self.library.tracks.get(self.now_path or self.queue.current())
        length = float(track["duration"]) if track else 0.0
        seconds = timejump.ask(self, self.player.position(), length)
        if seconds is not None:
            self.seek_by(seconds - self.player.position())

    def volume_by(self, percent):
        value = max(0, min(100, self.vol_var.get() + percent))
        self.vol_var.set(value)
        self._volume_changed()

    # ---------- background indexing ----------
    INDEX_BATCH = 40

    def _start_background_index(self):
        """Check the library in the background: forget songs whose file is gone, read songs that appeared in the
        imported folders and fill in tags older versions never read. The window stays usable the whole time."""
        if not self.alive or self._index_running:
            return
        lib = self.library
        known = set(lib.tracks)
        folders = list(lib.folders)
        pending = [p for p, t in lib.tracks.items() if not t.get("numbered") or not t.get("extra")]
        self._index_running = True
        self._index_cancel.clear()
        self._index_done = {"added": 0, "gone": 0, "filled": 0}
        self._show_index_bar("Looking through your music...")
        cancel = self._index_cancel.is_set

        def job():
            try:
                gone = []
                for i, p in enumerate(known):
                    if i % 400 == 0 and cancel():
                        break
                    if not os.path.isfile(p):
                        gone.append(p)
                if gone:
                    self.post("index_gone", gone)
                found = []
                for folder in folders:
                    if cancel():
                        break
                    found.extend((str(p), folder) for p in me.scan_folder(folder) if str(p) not in known)
                for i in range(0, len(found), self.INDEX_BATCH):
                    if cancel():
                        break
                    chunk = [lib.make_track(p, folder) for p, folder in found[i:i + self.INDEX_BATCH]]
                    self.post("index_new", chunk, len(found))
                    self.post("progress", i + len(chunk), len(found))
                    self.post("status", "Adding new songs...")
                for i in range(0, len(pending), self.INDEX_BATCH):
                    if cancel():
                        break
                    gone_set = set(gone)
                    chunk = [(p, me.read_tags(p)) for p in pending[i:i + self.INDEX_BATCH] if p not in gone_set]
                    self.post("index_fill", chunk, len(pending))
                    self.post("progress", i + len(chunk), len(pending))
                    self.post("status", "Reading song details...")
            except Exception as e:                           # noqa: BLE001 - indexing must never take the tool down
                self.post("index_error", str(e))
            self.post("index_done", cancel())
        self.start_job("Look through the music library", job, extra=(self._index_cancel,))

    def _show_index_bar(self, text):
        if getattr(self, "index_bar", None) is None:
            self.index_bar = tk.Frame(self._main_frame)
            self.index_label = tk.Label(self.index_bar, text="", font=("Segoe UI", 9), anchor="w")
            self.index_label.pack(side="left", padx=8, pady=3)
            tk.Button(self.index_bar, text="Cancel", font=("Segoe UI", 8), command=self.cancel_indexing
                      ).pack(side="right", padx=8, pady=2)
            self._theme(self.index_bar)
        self.index_label.configure(text=text)
        if not self.index_bar.winfo_ismapped():
            self.index_bar.pack(fill="x", before=self._grid_box)

    def _hide_index_bar(self):
        bar = getattr(self, "index_bar", None)
        if bar is not None:
            bar.pack_forget()

    def cancel_indexing(self):
        self._index_cancel.set()

    def _index_gone(self, paths):
        paths = [p for p in paths if p in self.library.tracks]
        if paths:
            self.library.remove_tracks(paths)
            self._index_done["gone"] += len(paths)
            self._library_changed(regroup=True)

    def _index_new(self, tracks, total):
        added = self.library.add_tracks(tracks)
        self._index_done["added"] += added
        if added:
            self.index_label.configure(text=f"Adding new songs... {self._index_done['added']} of {total}")
            self._library_changed(regroup=False)

    def _index_fill(self, chunk, total):
        for path, tags in chunk:
            t = self.library.tracks.get(path)
            if t is None:
                continue
            t["track"], t["disc"], t["numbered"] = tags["track"], tags["disc"], True
            t["genre"], t["composer"], t["year"], t["extra"] = tags["genre"], tags["composer"], tags["year"], True
            self._index_done["filled"] += 1
        if chunk:
            self.library.changed()
            self.index_label.configure(text=f"Reading song details... {self._index_done['filled']} of {total}")

    def _index_finished(self, cancelled):
        self._index_running = False
        self._hide_index_bar()
        done = self._index_done
        if done["added"] or done["gone"] or done["filled"]:
            self.library.save()
            self._library_changed(regroup=True)

    def _library_changed(self, regroup=True):
        """The songs changed behind the scenes: the lists catch up without moving what the person is looking at."""
        self._sync_index()
        if regroup:
            self.refresh_albums()
        self.refresh_folders()
        self.refresh_grid()

    # ---------- theme ----------
    def apply_theme_extras(self, pal):
        self.pal = pal
        self.grid_widget.recolor(pal)
        self._theme(self)
        self._update_play_button()

    def _theme(self, widget):
        theme.apply_theme_tree(widget, self.pal or PALETTES["dark"])

    # ---------- layout ----------
    def _build_ui(self):
        b = self.body
        if self.problem:
            tk.Label(b, text=self.problem, font=("Segoe UI", 9), fg="#b42318", anchor="w", justify="left",
                     wraplength=720).pack(fill="x", padx=10, pady=(10, 0))
        self.pick_bar = tk.Frame(b)                          # shown only while a tool asks for a song
        self.pick_label = tk.Label(self.pick_bar, text="", font=("Segoe UI", 10, "bold"), anchor="w", justify="left",
                                   wraplength=560)
        self.pick_label.pack(side="left", padx=10, pady=8)
        self.pick_cancel = tk.Button(self.pick_bar, text="Cancel", command=lambda: self.finish_pick(None))
        self.pick_cancel.pack(side="right", padx=10)
        top = self.top_row = tk.Frame(b)
        top.pack(fill="x", padx=10, pady=(10, 0))
        tk.Button(top, text="+ Add folder", font=("Segoe UI", 10), command=self.add_folder).pack(side="left")
        tk.Button(top, text="+ Add files", font=("Segoe UI", 10), command=self.add_files).pack(side="left", padx=(8, 0))
        tk.Label(top, text="Sort by:", font=("Segoe UI", 9)).pack(side="left", padx=(20, 6))
        self.sort_var = tk.StringVar(value=dict(SORT_LABELS)[self.sort])
        combo = ttk.Combobox(top, textvariable=self.sort_var, values=[lbl for _, lbl in SORT_LABELS],
                             state="readonly", width=16)
        combo.pack(side="left")
        combo.bind("<<ComboboxSelected>>", self._sort_changed)
        self.layout_btn = tk.Button(top, text="", font=("Segoe UI", 9), padx=8, command=self.toggle_layout)
        self.layout_btn.pack(side="left", padx=(12, 0))
        self.search_var = tk.StringVar()
        self.search_clear = tk.Button(top, text="\u2715", font=("Segoe UI", 9), width=2, command=self.clear_search)
        self.search_clear.pack(side="right")
        self.search = tk.Entry(top, textvariable=self.search_var, width=26, font=("Segoe UI", 10))
        self.search.pack(side="right", ipady=2, padx=(0, 4))
        tk.Label(top, text="Search:", font=("Segoe UI", 9)).pack(side="right", padx=(12, 6))
        self.search_var.trace_add("write", lambda *a: self._search_changed())
        self.search.bind("<Escape>", lambda e: (self.clear_search(), "break")[1])

        split = tk.Frame(b)
        split.pack(fill="both", expand=True, padx=10, pady=10)

        side = tk.Frame(split, width=190)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        self.all_btn = tk.Button(side, text="\U0001F3b5  All songs", font=("Segoe UI", 10, "bold"), anchor="w",
                                 command=self.show_all)
        self.all_btn.pack(fill="x")
        hdr = tk.Frame(side)
        hdr.pack(fill="x", pady=(16, 2))
        tk.Label(hdr, text="Albums by", font=("Segoe UI", 9, "bold")).pack(side="left")
        self.new_album_btn = tk.Button(hdr, text="+", font=("Segoe UI", 9, "bold"), width=2, command=self.new_album)
        self.new_album_btn.pack(side="right")
        self.group_var = tk.StringVar(value=dict((k, l) for k, l, _n in mi.GROUP_KINDS)["custom"])
        self.group_combo = ttk.Combobox(side, textvariable=self.group_var, state="readonly",
                                        values=[l for _k, l, _n in mi.GROUP_KINDS])
        self.group_combo.pack(fill="x", pady=(0, 4))
        self.group_combo.bind("<<ComboboxSelected>>", self._group_kind_changed)
        self.album_list = tk.Listbox(side, activestyle="none", font=("Segoe UI", 10), height=8,
                                     exportselection=False)
        self.album_list.pack(fill="both", expand=True)
        self.album_list.bind("<<ListboxSelect>>", self._album_selected)
        self.album_list.bind("<Button-3>", self._album_menu)
        bind_delete(self.album_list, self._delete_selected_album)
        tk.Frame(side, height=16).pack()
        tk.Label(side, text="Imported folders", font=("Segoe UI", 9, "bold"), anchor="w").pack(fill="x")
        self.folder_list = tk.Listbox(side, activestyle="none", font=("Segoe UI", 9), height=5,
                                      exportselection=False)
        self.folder_list.pack(fill="x")
        bind_delete(self.folder_list, self.remove_folder)
        tk.Button(side, text="Remove folder", font=("Segoe UI", 9), command=self.remove_folder).pack(
            fill="x", pady=(4, 0))

        self.queue_panel = tk.Frame(split, width=240)           # the "Up next" list, shown with the Queue button
        self.queue_panel.pack_propagate(False)
        qh = tk.Frame(self.queue_panel)
        qh.pack(fill="x")
        tk.Label(qh, text="Up next", font=("Segoe UI", 11, "bold"), anchor="w").pack(side="left")
        tk.Button(qh, text="Clear", font=("Segoe UI", 9), command=self.clear_queue).pack(side="right")
        self.queue_list = tk.Listbox(self.queue_panel, activestyle="none", font=("Segoe UI", 10), exportselection=False,
                                     selectmode="extended")
        self.queue_list.pack(fill="both", expand=True, pady=(6, 0))
        self.queue_list.bind("<Double-1>", lambda e: self.play_queue_item())
        bind_delete(self.queue_list, self.remove_from_queue)
        qb = tk.Frame(self.queue_panel)
        qb.pack(fill="x", pady=(6, 0))
        tk.Button(qb, text="Up", font=("Segoe UI", 9), width=5, command=lambda: self.move_in_queue(-1)).pack(side="left")
        tk.Button(qb, text="Down", font=("Segoe UI", 9), width=5, command=lambda: self.move_in_queue(1)).pack(side="left", padx=4)
        tk.Button(qb, text="Remove", font=("Segoe UI", 9), command=self.remove_from_queue).pack(side="right")
        self.queue_hint = tk.Label(self.queue_panel, text="Right-click a song and choose Add to queue.",
                                   font=("Segoe UI", 8), anchor="w", justify="left", wraplength=220, fg="#888888")
        self.queue_hint.pack(fill="x", pady=(6, 0))
        self.queue_shown = False

        main = self._main_frame = tk.Frame(split)
        main.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.view_label = tk.Label(main, text="All songs", font=("Segoe UI", 12, "bold"), anchor="w")
        self.view_label.pack(fill="x")
        grid_box = self._grid_box = tk.Frame(main)
        grid_box.pack(fill="both", expand=True, pady=(6, 0))
        self.grid_widget = TrackGrid(grid_box, on_play=self.play_from_view, on_menu=self._track_menu)
        self.grid_widget.listing = self.cfg.get("layout") == "list"
        try:
            self.grid_widget.zoom = max(0.6, min(2.0, float(self.cfg.get("zoom", 1.0))))
        except (TypeError, ValueError):
            pass
        self.grid_widget.on_zoom = self._zoom_changed
        self._update_layout_button()
        self.grid_widget.on_delete = self._delete_track
        self.grid_widget.on_delete_many = self._delete_tracks
        self.grid_widget.on_menu_many = self._tracks_menu
        grid_sb = ttk.Scrollbar(grid_box, orient="vertical")
        self.grid_widget.attach_scrollbar(grid_sb)
        grid_sb.configure(command=self.grid_widget.yview)
        grid_sb.pack(side="right", fill="y")
        self.grid_widget.pack(side="left", fill="both", expand=True)
        self._split = split
        self.bind_all_search_key()

        self._build_transport()

    def _build_transport(self):
        bar = tk.Frame(self.body)
        bar.pack(fill="x", side="bottom", padx=10, pady=10)
        now = tk.Frame(bar)
        now.pack(side="left")
        self.now_art = tk.Label(now)
        self.now_art.pack(side="left")
        text = tk.Frame(now)
        text.pack(side="left", padx=(10, 0))
        self.now_title = tk.Label(text, text="Nothing playing", font=("Segoe UI", 10, "bold"), anchor="w")
        self.now_title.pack(fill="x")
        self.now_artist = tk.Label(text, text="", font=("Segoe UI", 9), anchor="w")
        self.now_artist.pack(fill="x")

        mid = tk.Frame(bar)
        mid.pack(side="left", fill="x", expand=True, padx=20)
        controls = tk.Frame(mid)
        controls.pack()
        self.shuffle_btn = tk.Button(controls, text="\U0001F500", font=("Segoe UI Symbol", 11), width=3,
                                     command=self.toggle_shuffle)
        self.shuffle_btn.pack(side="left")
        tk.Button(controls, text="⏮", font=("Segoe UI Symbol", 13), width=3,
                 command=self.previous_track).pack(side="left", padx=4)
        self.play_btn = tk.Button(controls, text="▶", font=("Segoe UI Symbol", 13), width=3,
                                  command=self.toggle_play)
        self.play_btn.pack(side="left", padx=4)
        tk.Button(controls, text="⏭", font=("Segoe UI Symbol", 13), width=3,
                 command=self.next_track).pack(side="left", padx=4)
        self.repeat_btn = tk.Button(controls, text="\U0001F501", font=("Segoe UI Symbol", 11), width=3,
                                    command=self.cycle_repeat)
        self.repeat_btn.pack(side="left")

        seek_row = tk.Frame(mid)
        seek_row.pack(fill="x", pady=(6, 0))
        self.elapsed_lbl = tk.Label(seek_row, text="0:00", font=("Segoe UI", 8), width=5)
        self.elapsed_lbl.pack(side="left")
        self.seek_var = tk.DoubleVar(value=0)
        self.seek_scale = ttk.Scale(seek_row, from_=0, to=100, variable=self.seek_var, orient="horizontal")
        self.seek_scale.pack(side="left", fill="x", expand=True, padx=6)
        self.seek_scale.bind("<Button-1>", lambda e: setattr(self, "_seeking", True))
        self.seek_scale.bind("<ButtonRelease-1>", self._seek_released)
        self.total_lbl = tk.Label(seek_row, text="0:00", font=("Segoe UI", 8), width=5)
        self.total_lbl.pack(side="left")
        for lbl in (self.elapsed_lbl, self.total_lbl):               # click a time to type where to jump to
            lbl.configure(cursor="hand2")
            lbl.bind("<Button-1>", lambda e: self.jump_to_time())

        vol = tk.Frame(bar)
        vol.pack(side="right")
        self.sleep_lbl = tk.Label(vol, text="", font=("Segoe UI", 8))
        self.sleep_lbl.pack(side="left", padx=(0, 8))
        self.lyrics_btn = tk.Button(vol, text="Lyrics", font=("Segoe UI", 9), padx=8, command=self.toggle_lyrics_panel)
        self.lyrics_btn.pack(side="left", padx=(0, 6))
        self.queue_btn = tk.Button(vol, text="Queue", font=("Segoe UI", 9), padx=8, command=self.toggle_queue_panel)
        self.queue_btn.pack(side="left", padx=(0, 6))
        self.more_btn = tk.Menubutton(vol, text="More \u25be", font=("Segoe UI", 9), padx=8, relief="raised")
        self.more_menu = themed_menu(self.more_btn, self.pal or PALETTES["dark"])
        self.more_menu.configure(postcommand=self._fill_more_menu)
        self.more_btn.configure(menu=self.more_menu)
        self.more_btn.pack(side="left", padx=(0, 12))
        tk.Label(vol, text="\U0001F50A", font=("Segoe UI Symbol", 11)).pack(side="left")
        self.vol_var = tk.DoubleVar(value=float(self.cfg.get("volume", 0.8)) * 100)
        vol_scale = ttk.Scale(vol, from_=0, to=100, variable=self.vol_var, orient="horizontal", length=100,
                              command=self._volume_changed)
        vol_scale.pack(side="left")
        self._update_play_button()
        self._update_mode_buttons()

    # ---------- library / view ----------
    def _sort_label_to_key(self, label):
        for key, lbl in SORT_LABELS:
            if lbl == label:
                return key
        return "folder"

    def _sort_changed(self, _event=None):
        self.sort = self._sort_label_to_key(self.sort_var.get())
        self.cfg["sort"] = self.sort
        save_config({CONFIG_KEY: self.cfg})
        self.refresh_grid()

    # ---------- grid / list layout and zoom ----------
    def _update_layout_button(self):
        self.layout_btn.configure(text="\u25A6  Grid view" if self.grid_widget.listing else "\u2630  List view")

    def toggle_layout(self):
        def change():
            on = self.cfg.get("layout") != "list"
            self.cfg["layout"] = "list" if on else "grid"
            save_config({CONFIG_KEY: self.cfg})
            self.grid_widget.set_listing(on)
            self._update_layout_button()

        fx.fade_change(self.grid_widget, change, bg=(self.pal or PALETTES["dark"])["bg"])

    def _zoom_changed(self, zoom):
        self.cfg["zoom"] = zoom
        save_config({CONFIG_KEY: self.cfg})

    def bind_all_search_key(self):
        """Ctrl+F jumps to the search box."""
        def focus(_e=None):
            self.search.focus_set()
            self.search.select_range(0, "end")
            return "break"
        for widget in (self.grid_widget, self.search):
            widget.bind("<Control-f>", focus)
            widget.bind("<Control-F>", focus)

    def clear_search(self):
        self._cancel_search()
        self.search_var.set("")
        self.grid_widget.focus_set()

    def search_text(self):
        return self.search_var.get().strip()

    SYNC_LIMIT = 3000                                       # up to this many songs a search is answered at once
    DEBOUNCE_MS = 140                                       # bigger libraries wait for a pause in the typing

    def _sync_index(self):
        """Bring the search index up to date with the library (songs added or removed since it was built)."""
        if self.library.version == self._indexed_version and len(self.index) == len(self.library.tracks):
            return
        have, want = self.index.hay.keys(), self.library.tracks.keys()
        new = want - have
        gone = have - want
        if new:
            self.index.update_many(self.library.tracks[p] for p in new)
        if gone:
            self.index.remove_many(gone)
        self._indexed_version = self.library.version

    def _scope(self):
        kind, aid = self.view
        return (kind, aid if kind != "group" else tuple(aid), self.sort, self.library.version)

    def view_tracks(self):
        """Every track of the open view, ignoring the search."""
        kind, aid = self.view
        if kind == "album":
            return self.library.album_tracks(aid)
        if kind == "group":
            gkind, key = aid
            return mi.group_tracks(self.library.all_tracks(self.sort), gkind, key)
        return self.library.all_tracks(self.sort)

    def _match(self, query, tracks, cancel=None):
        """The tracks that match the query, in the same order (uses the index and its cache)."""
        self._sync_index()
        paths = [t["path"] for t in tracks]
        found = self.index.search(query, paths, cancel=cancel, scope=(self._scope(), hash(tuple(paths))))
        lib = self.library.tracks
        return [lib[p] for p in found if p in lib]

    def current_tracks(self):
        """What is on screen: the open view, narrowed by the search box (title, artist, album, genre, composer, year
        or file name). Playing from here queues exactly these."""
        tracks = self.view_tracks()
        query = self.search_text()
        if not query:
            return tracks
        return self._match(query, tracks)

    # ---- searching without holding the window up: debounced, in the background, cancellable
    def _cancel_search(self):
        self._search_token += 1                              # whatever is running notices and stops
        if self._search_job is not None:
            try:
                self.after_cancel(self._search_job)
            except tk.TclError:
                pass
            self._search_job = None
        self.searching = False

    def _search_changed(self):
        self._cancel_search()
        if not self.alive:
            return
        if len(self.library.tracks) <= self.SYNC_LIMIT or not self.search_text():
            self.refresh_grid()
            return
        self.searching = True
        self.view_label.configure(text=self._view_title() + "  \u2013  searching...")
        self._search_job = self.after(self.DEBOUNCE_MS, self._start_search)

    def _start_search(self):
        self._search_job = None
        token = self._search_token
        query = self.search_text()
        if not query:
            self.searching = False
            self.refresh_grid()
            return
        tracks = self.view_tracks()
        self._sync_index()
        paths = [t["path"] for t in tracks]
        scope, index = (self._scope(), hash(tuple(paths))), self.index

        def work():
            try:
                found = index.search(query, paths, cancel=lambda: token != self._search_token, scope=scope)
            except mi.Cancelled:
                return
            self._search_results.put((token, found))
        threading.Thread(target=work, daemon=True).start()
        if self._search_poll is None:
            self._search_poll = self.after(15, self._poll_search)

    def _poll_search(self):
        self._search_poll = None
        if not self.alive:
            return
        got = None
        while True:
            try:
                got = self._search_results.get_nowait()
            except queue.Empty:
                break
        if got is not None and got[0] == self._search_token:
            self.searching = False
            lib = self.library.tracks
            self.refresh_grid(matched=[lib[p] for p in got[1] if p in lib])
        if self.searching:
            self._search_poll = self.after(20, self._poll_search)

    def _view_title(self):
        kind, aid = self.view
        if kind == "all":
            return "All songs"
        if kind == "group":
            gkind, key = aid
            return mi.group_label(gkind, key)
        return self.library.albums.get(aid, {}).get("name", "Album")

    def refresh_grid(self, matched=None):
        query = self.search_text()
        tracks = matched if matched is not None else self.current_tracks()
        kind, aid = self.view
        name = self._view_title()
        total = len(self.view_tracks()) if query else len(tracks)
        self.view_label.configure(text=f"{name} ({len(tracks)} of {total})" if query else f"{name} ({len(tracks)})")
        empty = ("No songs here yet - add a folder or some files to get started." if kind == "all" else
                "This album is empty - right-click a song in All songs to add it." if kind == "album" else
                "No songs here.")
        if query and total:
            empty = f"No songs match \"{query}\"."
        self.grid_widget.set_items(tracks, empty_text=empty)
        self.grid_widget.set_now_playing(self.now_path or self.queue.current())
        if hasattr(self, "queue_list"):
            self.refresh_queue()

    def show_all(self):
        self.view = ("all", None)
        self.album_list.selection_clear(0, "end")
        self.refresh_grid()

    def _group_kind_changed(self, _event=None):
        label = self.group_var.get()
        self.group_kind = next((k for k, l, _n in mi.GROUP_KINDS if l == label), "custom")
        self.new_album_btn.configure(state="normal" if self.group_kind == "custom" else "disabled")
        self.view = ("all", None)
        self.refresh_albums()
        self.refresh_grid()

    def refresh_albums(self):
        """The left list: your own albums, or the albums made from the artist / album name / folder / genre / year /
        composer tags (the same songs, grouped by that tag)."""
        self.album_list.delete(0, "end")
        if self.group_kind == "custom":
            self._album_ids = sorted(self.library.albums, key=lambda a: self.library.albums[a]["created"])
            self._group_ids = list(self._album_ids)
            for aid in self._album_ids:
                self.album_list.insert("end", self.library.albums[aid]["name"])
            if self.view[0] == "album" and self.view[1] in self._album_ids:
                self.album_list.selection_set(self._album_ids.index(self.view[1]))
            return
        self._album_ids = []
        rows = mi.build_groups(self.library.tracks.values(), self.group_kind)
        self._group_ids = [k for k, _l, _n in rows]
        for _k, label, n in rows:
            self.album_list.insert("end", f"{label}  ({n})")
        if self.view[0] == "group" and self.view[1][0] == self.group_kind and self.view[1][1] in self._group_ids:
            self.album_list.selection_set(self._group_ids.index(self.view[1][1]))

    def _album_selected(self, _event=None):
        sel = self.album_list.curselection()
        if not sel:
            return
        if self.group_kind == "custom":
            self.view = ("album", self._group_ids[sel[0]])
        else:
            self.view = ("group", (self.group_kind, self._group_ids[sel[0]]))
        self.refresh_grid()

    def save_group_as_album(self, kind, key):
        """Turn a group (an artist, a genre, a year ...) into one of your own albums."""
        tracks = mi.group_tracks(self.library.all_tracks(self.sort), kind, key)
        if not tracks:
            return None
        aid = self.library.create_album(mi.group_label(kind, key)[:60])
        self.library.album_add(aid, [t["path"] for t in tracks])
        return aid

    def refresh_folders(self):
        self.folder_list.delete(0, "end")
        for f in self.library.folders:
            self.folder_list.insert("end", f)

    # ---------- importing ----------
    def add_folder(self):
        folder = filedialog.askdirectory(parent=self)
        if not folder:
            return
        self._run_import(lambda: self.library.add_folder(folder))

    def add_files(self):
        paths = filedialog.askopenfilenames(parent=self, filetypes=[("Audio files", " ".join(
            "*" + e for e in sorted(me.AUDIO_EXT))), ("All files", "*.*")])
        if not paths:
            return
        self._run_import(lambda: [self.library.add_file(p) for p in paths] and self.library.save())

    def reveal(self, path):
        """Scroll to a song, select it and say it was added."""
        self.grid_widget.reveal(path)
        self.view_label.config(text="All songs  -  added: " + os.path.basename(path))

    def _run_import(self, work):
        import threading

        def job():
            try:
                work()
            except Exception as e:                            # noqa: BLE001
                self.post("import_error", str(e))
                return
            self.post("imported")
        threading.Thread(target=job, daemon=True).start()

    def remove_folder(self):
        sel = self.folder_list.curselection()
        if not sel:
            return
        folder = self.folder_list.get(sel[0])
        if messagebox.askyesno("Remove folder", f"Forget \"{folder}\" and every song imported from it?",
                               icon="warning", default="no", parent=self):
            self.library.remove_folder(folder)
            self.refresh_folders()
            self.refresh_grid()

    # ---------- albums ----------
    def new_album(self):
        name = ask_name(self, "New album", "Name of the new album:", "My album", self._theme, hint="Up to 60 characters.")
        if name:
            aid = self.library.create_album(name)
            self.refresh_albums()
            self.view = ("album", aid)
            self.album_list.selection_set(self._album_ids.index(aid))
            self.refresh_grid()

    def custom_album_ids(self):
        return sorted(self.library.albums, key=lambda a: self.library.albums[a]["created"])

    def _album_menu(self, event):
        index = self.album_list.nearest(event.y)
        if index < 0 or index >= len(self._group_ids):
            return
        self.album_list.selection_clear(0, "end")
        self.album_list.selection_set(index)
        self._album_selected()
        m = themed_menu(self, self.pal or PALETTES["dark"])
        if self.group_kind == "custom":
            aid = self._group_ids[index]
            m.add_command(label="Rename album", command=lambda: self.rename_album(aid))
            m.add_command(label="Delete album", command=lambda: self.delete_album(aid))
        else:
            kind, key = self.group_kind, self._group_ids[index]
            paths = [t["path"] for t in mi.group_tracks(self.library.all_tracks(self.sort), kind, key)]
            m.add_command(label="Play these", command=lambda: self.play_selection(paths))
            m.add_command(label="Add to queue", command=lambda: self.add_to_queue(paths))
            m.add_command(label="Save as one of my albums", command=lambda: self._save_group_clicked(kind, key))
        popup(m, event.x_root, event.y_root)

    def _save_group_clicked(self, kind, key):
        aid = self.save_group_as_album(kind, key)
        if aid is not None:
            self.view_label.configure(text=f"Saved as the album \"{self.library.albums[aid]['name']}\" "
                                           f"(see Albums by > Custom albums)")

    def _delete_selected_album(self):
        sel = self.album_list.curselection()
        if self.group_kind == "custom" and sel and sel[0] < len(self._album_ids):
            self.delete_album(self._album_ids[sel[0]])

    def _delete_track(self, path):
        """The Delete key on a song: in an album it leaves the album, in All songs it leaves the library."""
        track = self.library.tracks.get(path)
        if track is None:
            return
        if self.view[0] == "album":
            self.library.album_remove(self.view[1], path)
            self.refresh_grid()
            return
        title = track.get("title") or Path(path).stem
        if messagebox.askyesno("Remove song", f"Remove \"{title}\" from your library? The file itself stays on "
                               "your computer.", default="no", parent=self):
            self.library.remove_track(path)
            self._after_removal()

    def _delete_tracks(self, paths):
        """The Delete key with several songs selected: in an album they leave the album, in All songs the library."""
        paths = [p for p in paths if p in self.library.tracks]
        if not paths:
            return
        if self.view[0] == "album":
            self.library.album_remove_many(self.view[1], paths)
            self.refresh_grid()
            return
        if messagebox.askyesno("Remove songs", f"Remove {len(paths)} songs from your library? The files themselves "
                                               "stay on your computer.", default="no", parent=self):
            self.library.remove_tracks(paths)
            self._after_removal()

    def _after_removal(self):
        if self.group_kind != "custom":
            self.refresh_albums()
        self.refresh_grid()

    def delete_from_toolbox(self, paths):
        """Right-click > Delete from Toolbox: the songs leave the library (and every album); the files stay."""
        paths = [p for p in paths if p in self.library.tracks]
        if not paths:
            return
        if len(paths) > 1 and not messagebox.askyesno(
                "Delete from Toolbox", f"Remove {len(paths)} songs from the Toolbox? The files themselves stay on "
                                       "your computer.", default="no", parent=self):
            return
        self.library.remove_tracks(paths)
        self._after_removal()

    def delete_from_pc(self, paths):
        """Right-click > Delete from PC: asks twice, then deletes the files (Recycle Bin on Windows) and removes
        the songs from the Toolbox. Returns the list of paths that were deleted."""
        paths = [p for p in paths if p in self.library.tracks]
        if not paths:
            return []
        if len(paths) == 1:
            what = f"the song \"{self.library.tracks[paths[0]].get('title') or Path(paths[0]).stem}\""
        else:
            what = f"{len(paths)} songs"
        if not confirm_pc_delete(self, what):
            return []
        done, failed = fs_delete(paths)
        if done:
            self.library.remove_tracks(done)
        self._after_removal()
        if failed:
            messagebox.showerror("Delete from PC", "Couldn't delete " + (
                Path(failed[0]).name if len(failed) == 1 else f"{len(failed)} files") + " (is it open in another "
                "program?). It was kept in the Toolbox.", parent=self)
        return done

    def rename_album(self, aid):
        current = self.library.albums.get(aid, {}).get("name", "")
        name = ask_name(self, "Rename album", "New name for this album:", current, self._theme, hint="Up to 60 characters.")
        if name:
            self.library.rename_album(aid, name)
            self.refresh_albums()
            self.refresh_grid()

    def delete_album(self, aid):
        name = self.library.albums.get(aid, {}).get("name", "this album")
        if messagebox.askyesno("Delete album", f"Delete \"{name}\"? The songs stay in your library.",
                               icon="warning", default="no", parent=self):
            self.library.delete_album(aid)
            if self.view == ("album", aid):
                self.show_all()
            else:
                self.refresh_albums()

    # ---------- editing tags ----------
    def _tag_values(self, track):
        out = {"title": track.get("title") or "", "artist": track.get("artist") or "", "album": track.get("album") or "",
               "genre": track.get("genre") or "", "composer": track.get("composer") or "",
               "year": str(track.get("year") or ""),
               "track": str(track["track"]) if track.get("track") else "", "disc": str(track["disc"]) if track.get("disc") else ""}
        return out

    def edit_tags(self, paths):
        """Right-click > Edit tags: one form for one song, or for several (only the boxes you fill in change them)."""
        paths = [p for p in paths if p in self.library.tracks]
        if not paths:
            return
        tracks = [self.library.tracks[p] for p in paths]
        values = [self._tag_values(t) for t in tracks]
        if len(paths) == 1:
            initial, mixed, note = values[0], (), Path(paths[0]).name
            title = "Edit tags"
        else:
            initial = {k: values[0][k] for k in values[0] if k not in ("title", "track")}
            mixed = tuple(k for k in initial if len({v[k] for v in values}) > 1)
            note = f"{len(paths)} songs. Boxes you leave alone stay as they are; fill one in to set it for all."
            title = f"Edit tags ({len(paths)} songs)"
        changes = ask_tags(self, title, initial, self._theme, mixed=mixed, note=note)
        if changes:
            self.apply_tag_changes(paths, changes)

    def apply_tag_changes(self, paths, changes):
        """Write `changes` into the files (on a worker thread) and then into the library, the search index and the lists."""
        paths = [p for p in paths if p in self.library.tracks]
        if not paths or not changes:
            return
        self.view_label.configure(text=f"Saving tags of {len(paths)} song{'s' if len(paths) != 1 else ''}...")

        def work():
            ok, failed = [], []
            for p in paths:
                try:
                    mi.write_tags(p, changes)
                    ok.append(p)
                except mi.TagError as e:
                    failed.append((p, str(e)))
            return ok, failed

        def done(result, error):
            if error is not None:
                messagebox.showerror("Edit tags", f"The tags couldn't be saved ({error}).", parent=self)
                self.refresh_grid()
                return
            ok, failed = result
            self.tags_saved(ok, changes)
            if failed:
                extra = f"\n\n(and {len(failed) - 1} more)" if len(failed) > 1 else ""
                messagebox.showerror("Edit tags", f"{len(ok)} of {len(paths)} songs saved.\n\n{failed[0][1]}{extra}",
                                     parent=self)
        self.background(work, done)

    def tags_saved(self, paths, changes):
        """The files were written: bring the library, the search index and the lists up to date."""
        for p in paths:
            t = self.library.tracks.get(p)
            if t is not None:
                mi.apply_to_track(t, changes)
        if paths:
            self.library.changed()
            self.library.save()
            self.index.update_many(self.library.tracks[p] for p in paths if p in self.library.tracks)
            self._indexed_version = self.library.version
            self.refresh_albums()
        self.refresh_grid()
        if self.now_path in paths:
            self._refresh_now_playing()

    # ---------- track context menu ----------
    def _track_menu(self, path, x, y):
        track = self.library.tracks.get(path)
        if track is None:
            return
        m = themed_menu(self, self.pal or PALETTES["dark"])
        m.add_command(label="Play now", command=lambda: self.play_from_view(path))
        m.add_command(label="Add to queue", command=lambda: self.add_to_queue([path]))
        m.add_command(label="Play next", command=lambda: self.add_to_queue([path], front=True))
        sub = themed_menu(self, self.pal or PALETTES["dark"])
        custom = self.custom_album_ids()
        for aid in custom:
            sub.add_command(label=self.library.albums[aid]["name"],
                            command=lambda a=aid: self.library.album_add(a, [path]))
        if custom:
            m.add_cascade(label="Add to album", menu=sub)
        if self.view[0] == "album":
            m.add_command(label="Remove from this album",
                          command=lambda: (self.library.album_remove(self.view[1], path), self.refresh_grid()))
        m.add_separator()
        m.add_command(label="Edit tags...", command=lambda: self.edit_tags([path]))
        m.add_command(label="Show in folder", command=lambda: open_folder(str(Path(path).parent)))
        m.add_command(label="Delete from Toolbox (keeps it on PC)",
                      command=lambda: self.delete_from_toolbox([path]))
        m.add_command(label="Delete from PC", command=lambda: self.delete_from_pc([path]))
        popup(m, x, y)

    def _tracks_menu(self, paths, x, y):
        """Right-click on several selected songs."""
        m = themed_menu(self, self.pal or PALETTES["dark"])
        m.add_command(label=f"{len(paths)} songs selected", state="disabled")
        m.add_separator()
        m.add_command(label="Play these", command=lambda: self.play_selection(paths))
        m.add_command(label="Add to queue", command=lambda: self.add_to_queue(paths))
        m.add_command(label="Play next", command=lambda: self.add_to_queue(paths, front=True))
        custom = self.custom_album_ids()
        if custom:
            sub = themed_menu(self, self.pal or PALETTES["dark"])
            for aid in custom:
                sub.add_command(label=self.library.albums[aid]["name"],
                                command=lambda a=aid: self.library.album_add(a, paths))
            m.add_cascade(label="Add to album", menu=sub)
        if self.view[0] == "album":
            m.add_command(label="Remove from this album", command=lambda: self._delete_tracks(paths))
        m.add_separator()
        m.add_command(label=f"Edit tags for {len(paths)} songs...", command=lambda: self.edit_tags(paths))
        m.add_command(label="Delete from Toolbox (keeps them on PC)",
                      command=lambda: self.delete_from_toolbox(paths))
        m.add_command(label="Delete from PC", command=lambda: self.delete_from_pc(paths))
        m.add_command(label="Clear selection", command=self.grid_widget.clear_selection)
        popup(m, x, y)

    # ---------- the queue ("Up next") ----------
    def add_to_queue(self, paths, front=False):
        """Songs that play after the current one, before the album/list carries on. `front` puts them first."""
        paths = [p for p in paths if p in self.library.tracks]
        if not paths:
            return False
        if front:
            self.up_next[:0] = paths
        else:
            self.up_next.extend(paths)
        self.refresh_queue()
        if not self.queue_shown:
            self.toggle_queue_panel()
        return True

    def _prune_queue(self):
        self.up_next = [p for p in self.up_next if p in self.library.tracks]

    def refresh_queue(self):
        self._prune_queue()
        self.queue_list.delete(0, "end")
        for p in self.up_next:
            t = self.library.tracks.get(p, {})
            title = t.get("title") or Path(p).stem
            self.queue_list.insert("end", f"{title} - {t['artist']}" if t.get("artist") else title)
        n = len(self.up_next)
        self.queue_btn.configure(text=f"Queue ({n})" if n else "Queue")
        self.queue_hint.configure(text="" if n else "Right-click a song and choose Add to queue.")

    def toggle_queue_panel(self):
        if self.queue_shown:
            self.queue_panel.pack_forget()
        else:
            self.queue_panel.pack(side="right", fill="y", padx=(12, 0), before=self._main_frame)
            self._theme(self.queue_panel)
        self.queue_shown = not self.queue_shown
        self.refresh_queue()

    def clear_queue(self):
        self.up_next = []
        self.refresh_queue()

    def remove_from_queue(self):
        idx = set(self.queue_list.curselection())
        if not idx:
            return
        self.up_next = [p for i, p in enumerate(self.up_next) if i not in idx]
        self.refresh_queue()

    def move_in_queue(self, step):
        idx = sorted(self.queue_list.curselection())
        if not idx:
            return
        order = list(self.up_next)
        rng = idx if step < 0 else reversed(idx)
        moved = []
        for i in rng:
            j = i + step
            if 0 <= j < len(order) and j not in idx:
                order[i], order[j] = order[j], order[i]
                moved.append(j)
            else:
                moved.append(i)
        self.up_next = order
        self.refresh_queue()
        for j in moved:
            self.queue_list.selection_set(j)

    def play_queue_item(self):
        """Double-click on a queued song: play it now (it leaves the queue, the rest stays)."""
        sel = self.queue_list.curselection()
        if not sel or sel[0] >= len(self.up_next):
            return
        path = self.up_next.pop(sel[0])
        self.refresh_queue()
        self._load_and_play(path)

    def _next_from_queue(self):
        """The next queued song that still exists, taken off the list; None when the queue is empty."""
        self._prune_queue()
        if not self.up_next:
            return None
        path = self.up_next.pop(0)
        self.refresh_queue()
        return path

    def play_selection(self, paths):
        """Queue just the selected songs (in the order they are listed) and start the first."""
        paths = [p for p in paths if p in self.library.tracks]
        if paths and self.pick_cb is not None:
            self.finish_pick(paths[0])
            return
        if paths:
            self.queue.set_list(paths, start_path=paths[0])
            self._load_and_play(self.queue.current())

    # ---------- choosing a song for another tool ----------
    def begin_pick(self, callback, purpose="this"):
        """'Choose a song' mode: clicking a song hands it to `callback(path)` instead of playing it; Cancel hands None."""
        self.pick_cb = callback
        self.pick_label.config(text=f"Click the song you want to use for {purpose}.")
        self.pick_bar.pack(fill="x", padx=10, pady=(10, 0), before=self.top_row)
        self._theme(self.pick_bar)
        return True

    def end_pick(self):
        self.pick_cb = None
        self.pick_bar.pack_forget()

    def finish_pick(self, path):
        cb, self.pick_cb = self.pick_cb, None
        self.pick_bar.pack_forget()
        if cb is not None:
            cb(path)

    def receive_files(self, paths):
        """Songs sent from another tool (the YouTube / SoundCloud converter): add them to the library and show them."""
        paths = [str(p) for p in paths if os.path.isfile(str(p))]
        if not paths:
            return False
        self._reveal = paths[0]
        self._run_import(lambda: [self.library.add_file(p) for p in paths] and self.library.save())
        return True

    def open_files(self, paths):
        """Many songs from the right-click menu: all of them are added."""
        songs = [p for p in paths if os.path.splitext(str(p))[1].lower() in me.AUDIO_EXT]
        return bool(songs) and self.receive_files(songs)

    def open_file(self, path):
        """From Explorer's right-click Toolbox menu: add this song to the library and show it."""
        if os.path.splitext(str(path))[1].lower() not in me.AUDIO_EXT:
            return False
        return self.receive_files([path])

    # ---------- playback ----------
    def play_from_view(self, path):
        if self.pick_cb is not None:                         # choosing a song for another tool: don't play, hand it over
            self.finish_pick(path)
            return
        tracks = self.current_tracks()
        self.queue.set_list([t["path"] for t in tracks], start_path=path)
        self._load_and_play(self.queue.current())

    def _load_and_play(self, path):
        if path is None:
            return
        self.now_path = path
        self._prepared_for = None
        if self.problem:
            messagebox.showerror("MP3 Player", self.problem, parent=self)
            return
        import threading

        def job():
            try:
                self.player.load(path)
            except me.PlayerError as e:
                self.post("error", str(e))
                return
            self.player.play()
            self.post("started", path)
        threading.Thread(target=job, daemon=True).start()

    def toggle_play(self):
        if self.player.frames is None:
            queued = self._next_from_queue()
            if queued:
                self._load_and_play(queued)
                return
            tracks = self.current_tracks()
            if tracks:
                self.play_from_view(tracks[0]["path"])
            return
        if self.player.playing:
            self.player.pause()
        else:
            self.player.play()
        self._update_play_button()

    def previous_track(self):
        path = self.queue.previous()
        if path:
            self._load_and_play(path)

    def next_track(self):
        path = self._next_from_queue() or self.queue.next(natural_end=False)
        if path:
            self._load_and_play(path)

    def toggle_shuffle(self):
        self.queue.set_shuffle(not self.queue.shuffle)
        self.cfg["shuffle"] = self.queue.shuffle
        save_config({CONFIG_KEY: self.cfg})
        self._update_mode_buttons()

    def cycle_repeat(self):
        self.queue.cycle_repeat()
        self.cfg["repeat"] = self.queue.repeat
        save_config({CONFIG_KEY: self.cfg})
        self._update_mode_buttons()

    def _volume_changed(self, _value=None):
        v = self.vol_var.get() / 100
        self.player.set_volume(v)
        self.cfg["volume"] = v
        save_config({CONFIG_KEY: self.cfg})

    def _seek_released(self, _event=None):
        self._seeking = False
        if self.player.frames is not None:
            self.player.seek(self.seek_var.get())

    def _update_play_button(self):
        self.play_btn.configure(text="⏸" if self.player.playing else "▶")

    def _update_mode_buttons(self):
        self.shuffle_btn.configure(relief="sunken" if self.queue.shuffle else "raised")
        labels = {"off": "\U0001F501", "all": "\U0001F501", "one": "\U0001F502"}
        self.repeat_btn.configure(text=labels[self.queue.repeat],
                                  relief="sunken" if self.queue.repeat != "off" else "raised")

    def _refresh_now_playing(self):
        track = self.library.tracks.get(self.now_path or self.queue.current())
        if track is None:
            self.now_title.configure(text="Nothing playing")
            self.now_artist.configure(text="")
            self.now_art.configure(image="")
            self.total_lbl.configure(text="0:00")
            return
        self._now_photo = _tile_image(track, 48)
        self.now_art.configure(image=self._now_photo)
        self.now_title.configure(text=track["title"])
        self.now_artist.configure(text=track.get("artist") or "")
        self.total_lbl.configure(text=me.mmss(track["duration"]))
        self.seek_scale.configure(to=max(1, track["duration"]))

    # ---------- extras: lyrics, equalizer, sleep timer, crossfade, mini player, media keys ----------
    def save_cfg(self):
        try:
            save_config({CONFIG_KEY: self.cfg})
        except Exception:                                    # noqa: BLE001
            log_error()

    def _apply_audio_settings(self):
        """What was set up last time: the equalizer and the crossfade."""
        eq = getattr(self.player, "eq", None)
        saved = self.cfg.get("eq")
        if eq is not None and isinstance(saved, dict):
            eq.set_gains(saved.get("gains", [0] * 10))
            eq.set_enabled(bool(saved.get("enabled", True)))
        if hasattr(self.player, "set_crossfade"):
            try:
                self.player.set_crossfade(float(self.cfg.get("crossfade", 0)))
            except (TypeError, ValueError):
                pass

    def seek_to(self, seconds):
        if self.player.frames is not None:
            self.player.seek(max(0.0, float(seconds)))

    # lyrics
    def toggle_lyrics_panel(self):
        if self.lyrics_panel is not None:
            self._lyrics_token += 1
            self.lyrics_panel.pack_forget()
            self.lyrics_panel.destroy()
            self.lyrics_panel = None
            self.lyrics_btn.configure(relief="raised")
            return
        self.lyrics_panel = mxu.LyricsPanel(self)
        self.lyrics_panel.pack(side="right", fill="y", padx=(12, 0), before=self._main_frame)
        self._theme(self.lyrics_panel)
        self.lyrics_btn.configure(relief="sunken")
        self.load_lyrics()

    def load_lyrics(self):
        panel = self.lyrics_panel
        if panel is None:
            return
        path = self.now_path or self.queue.current()
        track = self.library.tracks.get(path)
        self._lyrics_token += 1
        token = self._lyrics_token
        if not track:
            panel.set_note("Play a song to see its lyrics.")
            return
        panel.set_note("Looking for the lyrics...")
        online = bool(self.cfg.get("lyrics_online", True))
        cls = type(self)

        def work():
            return mx.find_lyrics(path, track.get("artist") or "", track.get("title") or "", track.get("album") or "",
                                  track.get("duration") or 0, online=online, cache_dir=cls.lyrics_cache_dir, get=cls.lyrics_get)

        def done(result, error):
            if token != self._lyrics_token or self.lyrics_panel is None:
                return
            if error is not None:
                self.lyrics_panel.set_note("Couldn't get the lyrics.")
                return
            lyr, message = result
            if lyr:
                self.lyrics_panel.set_lyrics(lyr)
            else:
                self.lyrics_panel.set_note(message or "No lyrics were found for this song.")

        self.background(work, done)

    # equalizer
    def open_eq(self):
        if getattr(self.player, "eq", None) is None:
            return None
        if self.eq_window is not None and self.eq_window.winfo_exists():
            self.eq_window.lift()
            return self.eq_window
        self.eq_window = mxu.EqWindow(self)
        return self.eq_window

    # mini player
    def toggle_mini(self):
        if self.mini is not None:
            self.close_mini()
        else:
            self.mini = mxu.MiniPlayer(self)

    def close_mini(self):
        mini, self.mini = self.mini, None
        if mini is not None:
            try:
                mini.destroy()
            except tk.TclError:
                pass

    # sleep timer
    def set_sleep(self, minutes):
        if getattr(self.player, "cancel_next", None):
            self.player.cancel_next()
        self.sleep.start(minutes)
        self._sleep_step()

    def sleep_at_track_end(self):
        self.sleep.start_at_track_end()
        if getattr(self.player, "cancel_next", None):
            self.player.cancel_next()                        # no fading over to the next song
        self._sleep_step()

    def cancel_sleep(self):
        self.sleep.cancel()
        self._sleep_step()

    def _set_fade(self, value):
        try:
            self.player.fade = value
        except AttributeError:
            pass

    def _sleep_step(self):
        t = self.sleep
        if not t.active():
            if self._sleep_fading:
                self._set_fade(1.0)
                self._sleep_fading = False
            self.sleep_lbl.configure(text="")
            return
        self.sleep_lbl.configure(text="Sleep: " + t.label())
        if t.end is None:
            return
        fade = t.fade()
        if fade < 1.0 or self._sleep_fading:
            self._set_fade(fade)
            self._sleep_fading = True
        if t.due():
            self.player.pause()
            t.cancel()
            self._set_fade(1.0)
            self._sleep_fading = False
            self.sleep_lbl.configure(text="")
            self._update_play_button()

    # crossfade
    def set_crossfade_seconds(self, seconds):
        self.cfg["crossfade"] = float(seconds)
        self.save_cfg()
        if hasattr(self.player, "set_crossfade"):
            self.player.set_crossfade(seconds)
        if not seconds and getattr(self.player, "cancel_next", None):
            self.player.cancel_next()
        self._prepared_for = None

    def _peek_next_path(self):
        if self.queue.repeat == "one" and self.now_path:
            return self.now_path
        self._prune_queue()
        if self.up_next:
            return self.up_next[0]
        return self.queue.peek_next()

    def _crossfade_step(self):
        seconds = getattr(self.player, "crossfade", 0) or 0
        if seconds <= 0 or not self.player.playing or self.player.frames is None or self.sleep.at_track_end:
            return
        if self.now_path is None or self._prepared_for == self.now_path:
            return
        left = float(getattr(self.player, "duration", 0)) - self.player.position()
        if left <= seconds + 15:
            self._prepared_for = self.now_path
            nxt = self._peek_next_path()
            if nxt and nxt in self.library.tracks:
                self.player.prepare_next(nxt)

    def _crossfaded(self, path):
        """The music faded over to `path` by itself: bring the list, the queue and the labels along."""
        self._prepared_for = None
        if self.up_next and self.up_next[0] == path:
            self.up_next.pop(0)
            self.refresh_queue()
        elif self.queue.repeat != "one":
            self.queue.play_at(path)
        self.now_path = path
        self.grid_widget.set_now_playing(path)
        self._refresh_now_playing()
        self._update_play_button()
        self.load_lyrics()
        if self.sleep.at_track_end:
            self.player.pause()
            self.cancel_sleep()
            self._update_play_button()

    # media keys
    def _start_media_keys(self):
        cls = type(self)
        self.media = mx.MediaKeys(lambda action: self.post("media", action), listener_factory=cls.media_listener_factory)
        if not self.cfg.get("media_keys", True):
            return
        if not (sys.platform.startswith("win") or cls.force_media_keys):
            return
        self.after(300, self._media_keys_on)

    def _media_keys_on(self):
        if self.alive and self.media is not None and self.cfg.get("media_keys", True):
            self.media.start()

    def toggle_media_keys(self):
        on = not self.cfg.get("media_keys", True)
        self.cfg["media_keys"] = on
        self.save_cfg()
        if on:
            self._media_keys_on()
        elif self.media is not None:
            self.media.stop()

    def _media_key(self, action):
        if action == "toggle":
            self.toggle_play()
        elif action == "next":
            self.next_track()
        elif action == "previous":
            self.previous_track()
        elif action == "stop" and self.player.playing:
            self.player.pause()
            self._update_play_button()

    # the timer that drives them
    def _extras_tick(self):
        if not self.alive:
            return
        try:
            pos = self.player.position() if self.player.frames is not None else 0.0
            if self.lyrics_panel is not None:
                self.lyrics_panel.follow(pos)
            if self.mini is not None:
                self.mini.refresh()
            self._sleep_step()
            self._crossfade_step()
        except Exception:                                    # noqa: BLE001 - a hiccup here must never stop the music
            log_error()
        self._extras_id = self.after(200, self._extras_tick)

    def _stop_extras(self):
        if self._extras_id:
            try:
                self.after_cancel(self._extras_id)
            except tk.TclError:
                pass
        self._extras_id = None
        if self.media is not None:
            self.media.stop()
        self.close_mini()
        if self.eq_window is not None:
            try:
                self.eq_window.destroy()
            except tk.TclError:
                pass
            self.eq_window = None

    def _fill_more_menu(self):
        m = self.more_menu
        m.delete(0, "end")
        has_eq = getattr(self.player, "eq", None) is not None
        m.add_command(label="Equalizer...", command=self.open_eq, state="normal" if has_eq else "disabled")
        m.add_command(label=("Close the mini player" if self.mini is not None else "Mini player (stays on top)"),
                      command=self.toggle_mini)
        sleep = themed_menu(m, self.pal or PALETTES["dark"])
        sleep.add_command(label=("\u2713 " if not self.sleep.active() else "    ") + "Off", command=self.cancel_sleep)
        for minutes in self.SLEEP_CHOICES:
            sleep.add_command(label=f"    {minutes} minutes", command=lambda n=minutes: self.set_sleep(n))
        sleep.add_command(label=("\u2713 " if self.sleep.at_track_end else "    ") + "After this song", command=self.sleep_at_track_end)
        m.add_cascade(label="Sleep timer", menu=sleep)
        fade = themed_menu(m, self.pal or PALETTES["dark"])
        current = float(self.cfg.get("crossfade", 0) or 0)
        fade.add_command(label=("\u2713 " if not current else "    ") + "Off", command=lambda: self.set_crossfade_seconds(0))
        for seconds in self.CROSSFADE_CHOICES:
            fade.add_command(label=("\u2713 " if current == seconds else "    ") + f"{seconds} seconds",
                             command=lambda n=seconds: self.set_crossfade_seconds(n))
        m.add_cascade(label="Crossfade", menu=fade)
        m.add_separator()
        m.add_command(label=("\u2713 " if self.cfg.get("media_keys", True) else "    ") + "Use the keyboard's media keys",
                      command=self.toggle_media_keys, state="normal" if self.media is not None and self.media.available() else "disabled")

    # ---------- background messages ----------
    def handle_message(self, msg):
        kind = msg[0]
        if kind == "imported":
            if self._reveal and self.search_var.get():
                self.search_var.set("")
            self.show_all()
            self.refresh_folders()
            if self._reveal:
                self.reveal(self._reveal)
                self._reveal = None
        elif kind == "import_error":
            messagebox.showerror("Add music", msg[1], parent=self)
        elif kind == "index_gone":
            self._index_gone(msg[1])
        elif kind == "index_new":
            self._index_new(msg[1], msg[2])
        elif kind == "index_fill":
            self._index_fill(msg[1], msg[2])
        elif kind == "index_error":
            self._index_done["error"] = msg[1]
        elif kind == "index_done":
            self._index_finished(msg[1])
        elif kind == "started":
            self.grid_widget.set_now_playing(msg[1])
            self._refresh_now_playing()
            self._update_play_button()
            self.load_lyrics()
        elif kind == "crossfaded":
            self._crossfaded(msg[1])
        elif kind == "media":
            self._media_key(msg[1])
        elif kind == "error":
            messagebox.showerror("MP3 Player", msg[1], parent=self)
            self._update_play_button()
        elif kind == "finished":
            if self.sleep.at_track_end:                       # "stop after this song"
                self.cancel_sleep()
                self._update_play_button()
                return
            if self.queue.repeat == "one" and self.now_path and self.now_path in self.library.tracks:
                nxt = self.now_path                          # repeat one: the same song again, queued or not
            else:
                nxt = self._next_from_queue() or self.queue.next(natural_end=True)
            if nxt:
                self._load_and_play(nxt)
            else:
                self.now_path = None
                self.grid_widget.set_now_playing(None)
                self._update_play_button()

    def _tick(self):
        if not self.alive:
            return
        if self.player.frames is not None and not self._seeking:
            self.seek_var.set(self.player.position())
            self.elapsed_lbl.configure(text=me.mmss(self.player.position()))
        self._tick_id = self.after(300, self._tick)

    def destroy(self):
        self._index_cancel.set()
        self._cancel_search()
        self._stop_extras()
        for seq, funcid, widget in getattr(self, "_key_ids", []):
            try:
                widget.unbind(seq, funcid)
            except tk.TclError:
                pass
        if self._tick_id:
            try:
                self.after_cancel(self._tick_id)
            except tk.TclError:
                pass
        self.player.close()
        super().destroy()
