"""EmuTool: register your emulators once (Yuzu, Dolphin, VisualBoyAdvance, melonDS, Snes9x, or any other
one), point each at the games you have, and launch a game straight into its emulator from one hub. Games
are shown as a grid of cover-art tiles, grouped by emulator, the way a game-library manager would."""
import queue
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import emu_engine as ee
from toolbox_app import emu_extras as xe
from toolbox_app import emu_extras_ui as xui
from toolbox_app import fx
from toolbox_app import gamesession as gs
from toolbox_app import gamewindows as gw
from toolbox_app import ra_engine as ra
from toolbox_app import theme
from toolbox_app.core import (BaseTool, bind_delete, confirm_pc_delete, focus_when_idle, fs_delete, load_config,
                              open_folder, save_config, search_match)
from toolbox_app.menu import ask_name, popup, rounded_mask, themed_menu
from toolbox_app.rubberband import RubberBand
from toolbox_app.scroll import install_wheel
from toolbox_app.theme import PALETTES

ART_COLORS = ["#5b4bd6", "#0e7c66", "#db2777", "#2f6fdb", "#c62828", "#15803d", "#b45309", "#6d3fd1"]


def _choose_emulator(parent, apply_theme):
    """A small themed picker: known emulators, or 'Other'. Returns a preset key (or "_other_"), or None."""
    top = parent.winfo_toplevel()
    dlg = tk.Toplevel(top)
    dlg.title("Add emulator")
    dlg.transient(top)
    dlg.resizable(False, False)
    body = tk.Frame(dlg)
    body.pack(padx=18, pady=16)
    tk.Label(body, text="Which emulator do you want to add?", anchor="w", justify="left",
             font=("Segoe UI", 10, "bold")).pack(fill="x")
    options = [(eid, e["label"]) for eid, e in ee.KNOWN_EMULATORS.items()] + [("_other_", ee.CUSTOM_LABEL)]
    box = tk.Listbox(body, activestyle="none", font=("Segoe UI", 10), height=len(options), width=28,
                     exportselection=False)
    for _eid, label in options:
        box.insert("end", label)
    box.selection_set(0)
    box.pack(pady=(10, 12))
    result = {"value": None}

    def ok(event=None):
        sel = box.curselection()
        result["value"] = options[sel[0]][0] if sel else None
        dlg.destroy()

    def cancel(event=None):
        dlg.destroy()

    box.bind("<Double-1>", ok)
    row = tk.Frame(body)
    row.pack(fill="x")
    tk.Button(row, text="Next", width=10, font=("Segoe UI", 10, "bold"), command=ok).pack(side="right")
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
    box.focus_set()
    top.wait_window(dlg)
    return result["value"]


# ================================================================ cover art (placeholders + real art)
def _resample():
    from PIL import Image
    return getattr(Image, "Resampling", Image).LANCZOS


def _art_color(path):
    h = 0
    for ch in str(path):
        h = (h * 31 + ord(ch)) & 0xFFFFFF
    return ART_COLORS[h % len(ART_COLORS)]


def _fit_rounded(im, size):
    from PIL import ImageChops, ImageOps
    im = ImageOps.fit(im.convert("RGBA"), (size, size), _resample())
    mask = rounded_mask(size)
    im.putalpha(ImageChops.multiply(im.getchannel("A"), mask))
    return im


def _load_cover(path, size):
    """A cached cover-art file (already downloaded) as a rounded square PIL image, or None."""
    from PIL import Image
    try:
        with Image.open(path) as im:
            return _fit_rounded(im, size)
    except Exception:          # noqa: BLE001 - a corrupt/partial cache file shouldn't crash the UI
        return None


def display_title(title):
    """The name to print on a cover-less tile. File extensions and a trailing "(Track 01)" / "[Track 1]" are dropped,
    because they say how the disc is stored, not what the game is. Anything else is left alone - a game that really
    has Track, Disc or a number in its name keeps it ("Track & Field", "Mega Track 2", "Final Fantasy VII (Disc 1)")."""
    text = str(title or "").strip()
    stem, dot, ext = text.rpartition(".")
    if dot and stem and ext.lower() in ee.DISC_EXTENSIONS:
        text = stem.strip()
    text = re.sub(r"\s*[\(\[]\s*track\s*\d+\s*[\)\]]\s*$", "", text, flags=re.I).strip()
    return text or str(title or "").strip()


def _wrap_words(draw, text, font, width, max_lines):
    """`text` broken into at most max_lines lines no wider than `width` (the last line gets "..." when cut)."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and draw.textlength(last + "...", font=font) > width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "..."
    out = []
    for line in lines:                                        # a single very long word is cut to fit
        while len(line) > 1 and draw.textlength(line, font=font) > width:
            line = line[:-1]
        out.append(line)
    return out


def _placeholder_game_art(size, color, title=None):
    """A rounded tile in `color` for games with no cover art: the game's name in big letters, or, with no name, a
    simple cartridge/disc glyph."""
    from PIL import Image, ImageColor, ImageDraw
    S = size * 4
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rgb = ImageColor.getrgb(color)
    d.rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * .18), fill=rgb)
    name = display_title(title) if title else ""
    if name:
        from toolbox_app.menu import _load_font
        pad = int(S * .09)
        width = S - 2 * pad
        for px in range(int(S * .17), int(S * .07), -max(2, S // 80)):     # the biggest letters that still fit
            font = _load_font(px)
            lines = _wrap_words(d, name, font, width, 5)
            line_h = int(px * 1.18)
            if len(lines) * line_h <= S - 2 * pad and all(d.textlength(l, font=font) <= width for l in lines) \
                    and not lines[-1].endswith("..."):
                break
        else:
            font = _load_font(int(S * .08))
            lines = _wrap_words(d, name, font, width, 6)
            line_h = int(int(S * .08) * 1.18)
        y = (S - len(lines) * line_h) // 2
        for line in lines:
            w = d.textlength(line, font=font)
            d.text(((S - w) / 2, y), line, font=font, fill="white")
            y += line_h
        return im.resize((size, size), _resample())
    d.rounded_rectangle([S * .26, S * .20, S * .74, S * .76], radius=int(S * .07), fill="white")
    d.rectangle([S * .40, S * .20, S * .60, S * .33], fill=rgb)
    for cy in (S * .46, S * .57, S * .68):
        d.ellipse([S * .44, cy - S * .025, S * .56, cy + S * .025], fill=rgb)
    return im.resize((size, size), _resample())


# ================================================================ the grid of game tiles
class GameGrid(tk.Canvas):
    """Games as cover-art tiles (or, in the list layout, rows), grouped into labeled sections (one per emulator).
    Like the MP3 player's track grid, only tiles actually on screen are drawn - a cover image is the expensive part
    to produce, so a library of thousands of games renders its first screen instantly and stays smooth to scroll."""
    TILE_W, TILE_H, ART, GAP, PAD, HEADER_H, BTN_H = 150, 214, 112, 14, 16, 30, 24
    ROW_H = 58
    ZOOM_MIN, ZOOM_MAX, ZOOM_STEP = 0.6, 2.0, 1.12

    def __init__(self, parent, on_action, on_menu, art_resolver):
        super().__init__(parent, highlightthickness=0, bd=0, height=360, yscrollincrement=20)
        self.on_action, self.on_menu, self.art_resolver = on_action, on_menu, art_resolver
        self.sections = []
        self.tiles = {}
        self.hover = None
        self.selected = None                       # the tile last clicked (the Delete key acts on it)
        self.chosen = set()                        # every selected tile (Ctrl+click adds / removes, Ctrl+A takes all)
        self.on_delete = None                      # called with a game path when Delete is pressed
        self.on_delete_many = None                 # called with a list of game paths
        self.on_menu_many = None                   # called with (paths, x_root, y_root)
        self.is_favorite = lambda path: False      # the tool says which games are favorites (they get a star)
        self.sub_text = lambda game: ee.human_size(game.get("size") or 0)    # the small line under a game's name
        self.on_zoom = None
        self.listing = False
        self.zoom = 1.0
        self.empty_text = "No games here yet - add a folder or some files to get started."
        self.fg = "#9aa0a6"
        self.fg_main = "#ffffff"
        self._photos = {}
        self._content_h = 0
        self._layout = []
        self._sb = None
        self._pending = None                       # (path, zone) of a press on a tile: it acts when the button comes up
        self._band = RubberBand(self, self._band_hits, self._band_select, accent=lambda: "#60a5fa")
        self.configure(yscrollcommand=self._on_scroll)
        self.bind("<Configure>", lambda e: self.relayout())
        self.bind("<Button-1>", self._click)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Control-Button-1>", self._ctrl_click)
        self.bind("<Button-3>", self._menu)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        self.bind("<Control-a>", self._select_all)
        self.bind("<Control-A>", self._select_all)
        self.bind("<Escape>", lambda e: self.clear_selection())
        for seq in ("<Control-MouseWheel>", "<Control-Button-4>", "<Control-Button-5>"):
            self.bind(seq, self._on_zoom)
        bind_delete(self, self._delete_key)
        focus_when_idle(self)
        install_wheel(self)

    def attach_scrollbar(self, sb):
        self._sb = sb

    def _on_scroll(self, lo, hi):
        if self._sb is not None:
            self._sb.set(lo, hi)
        self._render_visible()

    def recolor(self, pal):
        self.fg = pal["muted"]
        self.fg_main = pal["fg"]
        self.configure(bg=pal["bg"])
        self.relayout()

    # ---- zoom and layout ----
    def _on_zoom(self, event):
        up = getattr(event, "num", 0) == 4 or getattr(event, "delta", 0) > 0
        self.set_zoom(self.zoom * (self.ZOOM_STEP if up else 1 / self.ZOOM_STEP))
        return "break"

    def set_zoom(self, zoom, notify=True):
        zoom = round(max(self.ZOOM_MIN, min(self.ZOOM_MAX, float(zoom))), 3)
        if zoom == self.zoom:
            return
        self.zoom = zoom
        self._photos = {}
        self.relayout()
        if notify and self.on_zoom is not None:
            self.on_zoom(zoom)

    def set_listing(self, on):
        self.listing = bool(on)
        self.yview_moveto(0)
        self._photos = {}
        self.relayout()

    def set_sections(self, sections, empty_text=None):
        """`sections` is a list of {"label": str, "games": [game dict, ...]}."""
        self.sections = sections
        if empty_text is not None:
            self.empty_text = empty_text
        shown = {g["path"] for sec in sections for g in sec["games"]}
        if self.selected not in shown:
            self.selected = None
        self.chosen &= shown                       # a game that is no longer listed (search, delete) is unselected
        self._photos = {}
        self.relayout()

    def invalidate_photos(self):
        """Cover art finished downloading for something - forget cached images so it gets picked up."""
        self._photos = {}
        self.relayout()

    def _tile_size(self):
        k = max(0.8, min(1.4, theme.TEXT_SCALE)) * self.zoom
        if self.listing:
            h = max(34, int(self.ROW_H * k))
            return max(160, self.winfo_width() - 2 * self.PAD), h, h - 10
        return int(self.TILE_W * k), int(self.TILE_H * k), int(self.ART * k)

    def relayout(self):
        """Works out where every header and tile GOES (cheap arithmetic only); _render_visible() draws
        just the ones on screen."""
        width = self.winfo_width()
        if width < 40:
            return
        top = self.canvasy(0)
        self.delete("all")
        self.tiles = {}
        self._layout = []
        self._tw, self._th, self._art = self._tile_size()
        total_games = sum(len(s["games"]) for s in self.sections)
        if not total_games:
            self.create_text(width // 2, 60, text=self.empty_text, fill=self.fg, font=theme.fnt(11),
                             justify="center", width=max(220, width - 80))
            self._content_h = 0
            self.configure(scrollregion=(0, 0, width, 1))
            return
        tw, th = self._tw, self._th
        gap = 4 if self.listing else self.GAP
        cols = 1 if self.listing else max(1, (width - 2 * self.PAD + self.GAP) // (tw + self.GAP))
        left = self.PAD if self.listing else max(self.PAD, (width - (cols * tw + (cols - 1) * self.GAP)) // 2)
        y = self.PAD
        for section in self.sections:
            games = section["games"]
            if not games:
                continue
            self._layout.append(("header", section["label"], y))
            y += self.HEADER_H
            for n, g in enumerate(games):
                x = left + (n % cols) * (tw + self.GAP)
                gy = y + (n // cols) * (th + gap)
                self._layout.append(("tile", g, x, gy))
            rows = (len(games) + cols - 1) // cols
            y += rows * th + (rows - 1) * gap + self.PAD
        self._content_h = y
        h = max(self._content_h, self.winfo_height())
        self.configure(scrollregion=(0, 0, width, h))
        self.yview_moveto(min(1.0, top / h) if h else 0)
        self._render_visible()

    def _render_visible(self):
        if not self._layout:
            return
        tw, th = self._tw, self._th
        top = self.canvasy(0) - th
        bottom = self.canvasy(0) + max(self.winfo_height(), 1) + th
        self.delete("tile")
        self.delete("header")
        self.tiles = {}
        for item in self._layout:
            if item[0] == "header":
                _, text, y = item
                if y + self.HEADER_H < top or y > bottom:
                    continue
                self.create_text(self.PAD, y + self.HEADER_H // 2, text=text, fill=self.fg_main, anchor="w",
                                 font=theme.fnt(11, "bold"), tags=("header",))
            else:
                _, g, x, y = item
                if y + th < top or y > bottom:
                    continue
                self._draw_tile(g, x, y, tw, th)

    def _photo(self, game, art):
        key = (game["path"], art)
        photo = self._photos.get(key)
        if photo is None:
            photo = self.art_resolver(game, art)
            self._photos[key] = photo
        return photo

    def _star(self, x, y):
        self.create_text(x + 1, y + 1, text="\u2605", fill="#000000", font=theme.fnt(13, "bold"), tags=("tile",))
        self.create_text(x, y, text="\u2605", fill="#fbbf24", font=theme.fnt(13, "bold"), tags=("tile",))

    def _draw_tile(self, game, x, y, tw, th):
        if self.listing:
            return self._draw_row(game, x, y, tw, th)
        path = game["path"]
        art = self._art
        photo = self._photo(game, art)
        ax = x + (tw - art) // 2
        img = self.create_image(ax, y, image=photo, anchor="nw", tags=("tile",))
        title = self.create_text(x + tw // 2, y + art + 9, text=game["title"], fill=self.fg_main, width=tw - 10,
                                 font=theme.fnt(9, "bold"), justify="center", tags=("tile",))
        size_id = self.create_text(x + tw // 2, y + art + 25, text=self.sub_text(game),
                                   fill=self.fg, font=theme.fnt(8), justify="center", tags=("tile",))
        by = y + th - self.BTN_H
        bw = tw // 3
        icons = ((bw // 2, "ⓘ"), (bw + bw // 2, "▶"), (2 * bw + bw // 2, "\U0001F5D1"))
        icon_ids = []
        for cx_off, glyph in icons:
            icon_ids.append(self.create_text(x + cx_off, by + self.BTN_H // 2, text=glyph, fill=self.fg,
                                             font=theme.fnt(12), tags=("tile",)))
        ring = self.create_rectangle(ax - 3, y - 3, ax + art + 3, y + art + 3, outline="", width=3,
                                     tags=("tile",))
        if self.is_favorite(path):
            self._star(ax + 13, y + 13)
        self.tiles[path] = {"x": x, "y": y, "w": tw, "h": th, "art": art, "ax": ax, "ay": y, "by": by, "bw": bw,
                            "img": img, "ring": ring, "title": title, "size": size_id, "icons": icon_ids,
                            "kind": "tile"}
        self._style(path)

    def _draw_row(self, game, x, y, w, h):
        """List layout: cover on the left, name and size, then the three buttons at the right."""
        path = game["path"]
        art = self._art
        photo = self._photo(game, art)
        ax = x + 6
        img = self.create_image(ax, y + 5, image=photo, anchor="nw", tags=("tile",))
        bw = max(30, h - 6)
        tx = ax + art + 12
        title = self.create_text(tx, y + h * 0.36, text=game["title"], fill=self.fg_main, anchor="w",
                                 width=max(80, w - art - 3 * bw - 40), font=theme.fnt(10, "bold"), tags=("tile",))
        size_id = self.create_text(tx, y + h * 0.72, text=self.sub_text(game), fill=self.fg,
                                   anchor="w", font=theme.fnt(9), tags=("tile",))
        bx = x + w - 3 * bw - 6
        icon_ids = []
        for n, glyph in enumerate(("ⓘ", "▶", "\U0001F5D1")):
            icon_ids.append(self.create_text(bx + n * bw + bw // 2, y + h // 2, text=glyph, fill=self.fg,
                                             font=theme.fnt(12), tags=("tile",)))
        ring = self.create_rectangle(x + 1, y + 1, x + w - 1, y + h - 1, outline="", width=2, tags=("tile",))
        if self.is_favorite(path):
            self._star(ax + 11, y + 15)
        self.tiles[path] = {"x": x, "y": y, "w": w, "h": h, "art": art, "ax": ax, "ay": y + 5, "bx": bx, "bw": bw,
                            "img": img, "ring": ring, "title": title, "size": size_id, "icons": icon_ids,
                            "kind": "row"}
        self._style(path)

    def _hit(self, event):
        cx, cy = self.canvasx(event.x), self.canvasy(event.y)
        for path, t in self.tiles.items():
            if t["x"] <= cx <= t["x"] + t["w"] and t["y"] <= cy <= t["y"] + t["h"]:
                if t["kind"] == "row":
                    if cx >= t["bx"]:
                        return path, ("info", "launch", "delete")[min(2, int((cx - t["bx"]) // t["bw"]))]
                    return path, "tile"
                if t["by"] <= cy <= t["by"] + self.BTN_H:
                    col = min(2, int((cx - t["x"]) // t["bw"]))
                    return path, ("info", "launch", "delete")[col]
                return path, "tile"
        return None, None

    # ---- selection ----
    def _many(self):
        return len(self.chosen) > 1

    def _ring_color(self, path):
        if path in self.chosen and self._many():
            return "#60a5fa"
        return "#e5e7eb" if path == self.selected else self.fg if path == self.hover else ""

    def _style(self, path):
        t = self.tiles.get(path) if path else None
        if t is None:
            return
        self.itemconfigure(t["ring"], outline=self._ring_color(path))
        tag = "pickmark_" + str(abs(hash(path)))
        self.delete(tag)
        if path in self.chosen and self._many():
            self.create_text(t["ax"] + t["art"] - 12, t["ay"] + 12, text="\u2713", fill="#60a5fa",
                             font=theme.fnt(13, "bold"), tags=(tag, "tile"))

    def _restyle(self, paths):
        for p in paths:
            self._style(p)

    def _select(self, path):
        """Make `path` the only selected tile."""
        before = set(self.chosen) | {self.selected}
        self.selected = path
        self.chosen = {path} if path is not None else set()
        self._restyle(before | {path})

    def clear_selection(self):
        before = set(self.chosen) | {self.selected}
        self.selected, self.chosen = None, set()
        self._restyle(before)
        return "break"

    def _ctrl_click(self, event):
        path, _zone = self._hit(event)
        if path is None:
            return "break"
        before = set(self.chosen) | {self.selected}
        if path in self.chosen:
            self.chosen.discard(path)
            if self.selected == path:
                self.selected = next(iter(self.chosen), None)
        else:
            self.chosen.add(path)
            self.selected = path
        self._restyle(before | {path})
        self.focus_set()
        return "break"

    def _select_all(self, _event=None):
        before = set(self.chosen) | {self.selected}
        self.chosen = {g["path"] for sec in self.sections for g in sec["games"]}
        if self.selected not in self.chosen:
            self.selected = next(iter(self.chosen), None)
        self._restyle(before | self.chosen)
        return "break"

    def selected_paths(self):
        """The selected games in the order they are listed."""
        return [g["path"] for sec in self.sections for g in sec["games"] if g["path"] in self.chosen]

    def _click(self, event):
        if event.state & 0x0004:                   # Ctrl is handled by _ctrl_click
            return
        path, zone = self._hit(event)
        self._pending = None
        if path is not None:
            self._select(path)
            if zone == "tile":
                # A plain click opens the game when the button comes up; pulling a box from here selects games instead.
                self._pending = (path, zone)
                self._band.press(event)
            else:
                self.on_action(path, zone)         # the little buttons (info / launch / delete) act at once
        else:
            self.clear_selection()
            self._band.press(event)

    def _band_hits(self, x0, y0, x1, y1):
        tw, th = self._tw, self._th
        return {item[1]["path"] for item in self._layout if item[0] == "tile"
                and item[2] <= x1 and item[2] + tw >= x0 and item[3] <= y1 and item[3] + th >= y0}

    def _band_select(self, paths):
        before = set(self.chosen) | {self.selected}
        self.chosen = set(paths)
        if self.selected not in self.chosen:
            self.selected = next(iter(self.chosen), None)
        self._restyle(before | self.chosen)

    def _drag(self, event):
        if self._band.start is not None and self._band.motion(event):
            self._pending = None                   # it became a box: no game is opened
            return "break"

    def _release(self, event):
        if self._band.release(event):
            self._pending = None
            self.focus_set()
            return "break"
        pending, self._pending = self._pending, None
        if pending is not None:
            self.on_action(*pending)

    def _menu(self, event):
        path, _zone = self._hit(event)
        if path is None:
            return
        if path in self.chosen and self._many() and self.on_menu_many is not None:
            self.on_menu_many(self.selected_paths(), event.x_root, event.y_root)
            return
        self._select(path)
        self.on_menu(path, event.x_root, event.y_root)

    def _delete_key(self):
        """Delete acts on every selected game, or else the tile under the pointer, or the one last clicked."""
        if self._many() and self.on_delete_many is not None:
            self.on_delete_many(self.selected_paths())
            return
        target = self.hover if self.hover in self.tiles else self.selected
        if target is not None and self.on_delete is not None:
            self.on_delete(target)

    def _motion(self, event):
        path, _zone = self._hit(event)
        self._set_hover(path)
        self.configure(cursor="hand2" if path else "")

    def _set_hover(self, path):
        if path == self.hover:
            return
        old, self.hover = self.hover, path
        for p in (old, path):
            t = self.tiles.get(p) if p else None
            if t is not None:
                self.itemconfigure(t["ring"], outline=self._ring_color(p))

    def scroll_by(self, units):
        if self._content_h <= self.winfo_height():
            return False
        self.yview_scroll(units, "units")
        return True


# ================================================================ the tool
class EmuTool(BaseTool):
    TITLE = "EmuTool"
    ALL = "_all_"
    # Tests (and nothing else) replace these:
    library_factory = staticmethod(lambda: ee.Library(defer=True))
    chooser = staticmethod(_choose_emulator)
    fetch_art = staticmethod(ee.fetch_cover_art)
    fetch_ps1_art = staticmethod(ee.fetch_ps1_cover)
    fetch_console_art = staticmethod(ee.fetch_console_cover)
    ra_fetch = staticmethod(ra.fetch_profile)
    ra_image = staticmethod(ra.fetch_image)
    TABS = [("games", "Games"), ("ra", "RetroAchievements")]

    def __init__(self, parent, on_back, host_nb=None):
        """`host_nb`: a notebook of another tool (the Game launcher, when 'Combine the Game launcher and EmuTool' is
        on). Then EmuTool has no page of its own: its Games and RetroAchievements tabs are added to that notebook
        (ids 'emutool' and 'emu_ra') and the host tool registers them."""
        super().__init__(parent, on_back)
        self.host_nb = host_nb
        self.pal = None
        self.library = self.library_factory()
        self.selected = None           # an emulator id, self.ALL, or None
        self._fetching = set()         # game ids with a cover-art download already in flight
        self._ps1_info = {}            # game path -> {"key","serial","file"}; filled in by the cover workers
        self._ps1_queue = queue.Queue()
        self._ps1_seen = set()         # game paths already handed to a worker
        self._art_dirty = False        # an art_ready message is waiting to be turned into one redraw
        self._refreshing = False
        self._build_ui()
        self.refresh_emulators()
        self.start_polling()
        self._start_maintenance()
        self.after(400, lambda: self.alive and self.refresh_folders(quiet=True))      # the folders are looked at every time the tool opens

    # ---------- theme ----------
    def apply_theme_extras(self, pal):
        self.pal = pal
        if self.host_nb is None:                       # embedded: the host's own theme pass already covers the tabs
            self._theme(self)
        self.grid_widget.recolor(pal)

    def _theme(self, widget):
        theme.apply_theme_tree(widget, self.pal or PALETTES["dark"])

    # ---------- layout ----------
    def _build_ui(self):
        from toolbox_app.tools.ra_tab import RetroAchievementsTab
        embedded = self.host_nb is not None
        nb = self.host_nb if embedded else ttk.Notebook(self.body)
        if not embedded:
            nb.pack(fill="both", expand=True)
        games_tab = tk.Frame(nb)
        self.ra_tab = RetroAchievementsTab(nb, self)
        nb.add(games_tab, text="  EmuTool  " if embedded else "  Games  ")
        nb.add(self.ra_tab, text="  RetroAchievements  ")
        self.notebook = nb
        if embedded:
            self.embedded_tabs = [("emutool", games_tab), ("emu_ra", self.ra_tab)]
        else:
            self.register_tabs(nb, [("games", games_tab), ("ra", self.ra_tab)])
        nb.bind("<<NotebookTabChanged>>", self._tab_shown, add="+")
        b = games_tab
        top = tk.Frame(b)
        top.pack(fill="x", padx=10, pady=(10, 0))
        tk.Button(top, text="+ Add emulator", font=("Segoe UI", 10), command=self.add_emulator).pack(side="left")
        self.bios_btn = tk.Button(top, text="BIOS check", font=("Segoe UI", 10), command=self.open_bios_check)
        self.bios_btn.pack(side="left", padx=(8, 0))

        split = tk.Frame(b)
        split.pack(fill="both", expand=True, padx=10, pady=10)

        side = tk.Frame(split, width=200)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        self.all_btn = tk.Button(side, text="\U0001F3AE  All games", font=("Segoe UI", 10, "bold"), anchor="w",
                                 command=self.show_all_games)
        self.all_btn.pack(fill="x")
        hdr = tk.Frame(side)
        hdr.pack(fill="x", pady=(16, 2))
        tk.Label(hdr, text="Your emulators", font=("Segoe UI", 9, "bold")).pack(side="left")
        self.emu_list = tk.Listbox(side, activestyle="none", font=("Segoe UI", 10), height=8,
                                   exportselection=False)
        self.emu_list.pack(fill="both", expand=True)
        self.emu_list.bind("<<ListboxSelect>>", self._emulator_selected)
        self.emu_list.bind("<Button-3>", self._emulator_menu)
        bind_delete(self.emu_list, self._delete_selected_emulator)
        tk.Frame(side, height=16).pack()
        tk.Label(side, text="Imported folders", font=("Segoe UI", 9, "bold"), anchor="w").pack(fill="x")
        self.folder_list = tk.Listbox(side, activestyle="none", font=("Segoe UI", 9), height=5,
                                      exportselection=False)
        self.folder_list.pack(fill="x")
        bind_delete(self.folder_list, self.remove_folder)
        tk.Button(side, text="Remove folder", font=("Segoe UI", 9), command=self.remove_folder).pack(
            fill="x", pady=(4, 0))

        main = tk.Frame(split)
        main.pack(side="left", fill="both", expand=True, padx=(12, 0))
        toolbar = tk.Frame(main)
        toolbar.pack(fill="x")
        self.view_label = tk.Label(toolbar, text="Pick or add an emulator to get started",
                                   font=("Segoe UI", 12, "bold"), anchor="w")
        self.view_label.pack(side="left")
        self.add_folder_btn = tk.Button(toolbar, text="+ Add folder", font=("Segoe UI", 9),
                                        command=self.add_folder, state="disabled")
        self.add_folder_btn.pack(side="right")
        self.add_files_btn = tk.Button(toolbar, text="+ Add files", font=("Segoe UI", 9),
                                       command=self.add_files, state="disabled")
        self.add_files_btn.pack(side="right", padx=(0, 6))
        self.refresh_btn = tk.Button(toolbar, text="\u21bb Refresh folders", font=("Segoe UI", 9),
                                     command=self.refresh_folders)
        self.refresh_btn.pack(side="right", padx=(0, 6))

        find = tk.Frame(main)
        find.pack(fill="x", pady=(6, 0))
        tk.Label(find, text="Search:", font=("Segoe UI", 9)).pack(side="left")
        self.search_var = tk.StringVar()
        self.search = tk.Entry(find, textvariable=self.search_var, width=30, font=("Segoe UI", 10))
        self.search.pack(side="left", padx=(6, 4), ipady=2)
        self.search_clear = tk.Button(find, text="\u2715", font=("Segoe UI", 9), width=2, command=self.clear_search)
        self.search_clear.pack(side="left")
        self.search_var.trace_add("write", lambda *a: self.refresh_games())
        self.search.bind("<Escape>", lambda e: (self.clear_search(), "break")[1])
        self.favs_only = bool(self._cfg().get("favs_only"))
        self.fav_btn = tk.Button(find, font=("Segoe UI", 9), padx=8, command=self.toggle_favs_only)
        self.fav_btn.pack(side="right")
        self.layout_btn = tk.Button(find, text="", font=("Segoe UI", 9), padx=8, command=self.toggle_layout)
        self.layout_btn.pack(side="right", padx=(0, 6))
        modes = [m for m, _l in ee.SORT_MODES]
        self.sort_mode = self._cfg().get("sort") if self._cfg().get("sort") in modes else "alpha"
        self.sort_btn = tk.Button(find, text="", font=("Segoe UI", 9), padx=8, command=self.cycle_sort)
        self.sort_btn.pack(side="right", padx=(0, 6))
        self._update_sort_button()
        self._update_fav_button()

        grid_box = tk.Frame(main)
        grid_box.pack(fill="both", expand=True, pady=(8, 0))
        self.grid_widget = GameGrid(grid_box, on_action=self._grid_action, on_menu=self._grid_menu,
                                    art_resolver=self._resolve_art)
        self.grid_widget.on_delete = self._delete_game_path
        self.grid_widget.on_delete_many = self._delete_games
        self.grid_widget.on_menu_many = self._games_menu
        self.grid_widget.is_favorite = self.library.is_favorite
        self.grid_widget.sub_text = self._sub_text
        self.grid_widget.listing = self._cfg().get("layout") == "list"
        try:
            self.grid_widget.zoom = max(GameGrid.ZOOM_MIN, min(GameGrid.ZOOM_MAX, float(self._cfg().get("zoom", 1.0))))
        except (TypeError, ValueError):
            pass
        self.grid_widget.on_zoom = self._zoom_changed
        self._update_layout_button()
        grid_sb = ttk.Scrollbar(grid_box, orient="vertical")
        self.grid_widget.attach_scrollbar(grid_sb)
        grid_sb.configure(command=self.grid_widget.yview)
        grid_sb.pack(side="right", fill="y")
        self.grid_widget.pack(side="left", fill="both", expand=True)

        def focus_search(_e=None):                      # Ctrl+F
            self.search.focus_set()
            self.search.select_range(0, "end")
            return "break"
        for widget in (self.grid_widget, self.search):
            widget.bind("<Control-f>", focus_search)
            widget.bind("<Control-F>", focus_search)

    # ---------- remembered view settings (the RetroAchievements tab shares the same config entry) ----------
    def _cfg(self):
        cfg = load_config().get("emutool")
        return cfg if isinstance(cfg, dict) else {}

    def _cfg_save(self, **changes):
        cfg = dict(self._cfg())
        cfg.update(changes)
        save_config({"emutool": cfg})

    def _update_sort_button(self):
        self.sort_btn.config(text="Sort: " + dict(ee.SORT_MODES)[self.sort_mode])

    def cycle_sort(self):
        modes = [m for m, _l in ee.SORT_MODES]
        self.sort_mode = modes[(modes.index(self.sort_mode) + 1) % len(modes)]
        self._cfg_save(sort=self.sort_mode)
        self._update_sort_button()
        self.refresh_games()

    def _sub_text(self, game):
        """The small line under a game's name: its size, and how long it has been played."""
        text = ee.human_size(game.get("size") or 0)
        played = ee.format_playtime(self.library.play_log.get(game["path"])["played"])
        return f"{text}  \u00b7  {played}" if played else text

    def _update_layout_button(self):
        self.layout_btn.configure(text="\u25A6  Grid view" if self.grid_widget.listing else "\u2630  List view")

    def toggle_layout(self):
        def change():
            on = not self.grid_widget.listing
            self._cfg_save(layout="list" if on else "grid")
            self.grid_widget.set_listing(on)
            self._update_layout_button()

        fx.fade_change(self.grid_widget, change, bg=(self.pal or PALETTES["dark"])["bg"])

    def _zoom_changed(self, zoom):
        self._cfg_save(zoom=zoom)

    def _update_fav_button(self):
        self.fav_btn.configure(text="\u2605  Favorites only" if not self.favs_only else "\u2605  Showing favorites")
        self.fav_btn.configure(relief="sunken" if self.favs_only else "raised")

    def toggle_favs_only(self):
        self.favs_only = not self.favs_only
        self._cfg_save(favs_only=self.favs_only)
        self._update_fav_button()
        self.refresh_games()

    def _tab_shown(self, _e=None):
        if self.host_nb is not None:
            try:
                shown = str(self.host_nb.select()) == str(self.ra_tab)
            except tk.TclError:
                return
        else:
            shown = self.selected_tab_id() == "ra"
        if shown:
            self.ra_tab.first_visit()

    # ---------- emulators ----------
    def refresh_emulators(self):
        self.emu_list.delete(0, "end")
        self._emu_ids = self.library.sorted_emulator_ids()
        for eid in self._emu_ids:
            self.emu_list.insert("end", self.library.emulators[eid]["label"])
        if self.selected == self.ALL:
            pass
        elif self.selected in self._emu_ids:
            self.emu_list.selection_set(self._emu_ids.index(self.selected))
        elif self._emu_ids:
            self.selected = self.ALL
        else:
            self.selected = None
        self.refresh_games()

    def show_all_games(self):
        self.selected = self.ALL
        self.emu_list.selection_clear(0, "end")
        self.refresh_games()

    def _emulator_selected(self, _event=None):
        sel = self.emu_list.curselection()
        if not sel:
            return
        self.selected = self._emu_ids[sel[0]]
        self.refresh_games()

    def add_emulator(self):
        preset = self.chooser(self, self._theme)
        if preset is None:
            return
        if preset == "_other_":
            label = ask_name(self, "Add emulator", "Name this emulator:", "", self._theme,
                             hint="e.g. RetroArch, PCSX2, Cemu, DuckStation - whatever you use.")
            if not label:
                return
            exts_text = ask_name(self, "File types", f"Which file types do {label} games use?",
                                 "", self._theme,
                                 hint="Separate several with a space, e.g. .bin .cue .chd . Leave empty to "
                                      "pick games one at a time with \"+ Add files\" instead.")
            exts = ee.clean_exts(exts_text or "")
            eid = self.library.unique_id(label.lower().replace(" ", "_") or "emulator")
            self.library.add_emulator(eid, label, exts=exts)
        else:
            preset_info = ee.KNOWN_EMULATORS[preset]
            eid = self.library.unique_id(preset)
            self.library.add_emulator(eid, preset_info["label"], args=preset_info["args"],
                                      exts=preset_info["exts"])
        exe = filedialog.askopenfilename(parent=self, title=f"Locate {self.library.emulators[eid]['label']}")
        if exe:
            self.library.set_emulator_path(eid, exe)
        self.selected = eid
        self.refresh_emulators()

    def _emulator_menu(self, event):
        index = self.emu_list.nearest(event.y)
        if index < 0 or index >= len(self._emu_ids):
            return
        eid = self._emu_ids[index]
        self.emu_list.selection_clear(0, "end")
        self.emu_list.selection_set(index)
        self.selected = eid
        self.refresh_games()
        menu = themed_menu(self, self.pal or PALETTES["dark"])
        menu.add_command(label="Set program path...", command=lambda: self.set_emulator_path(eid))
        menu.add_command(label="Edit launch options...", command=lambda: self.edit_emulator_args(eid))
        menu.add_command(label="Edit file types...", command=lambda: self.edit_emulator_exts(eid))
        menu.add_command(label="Check BIOS / key files...", command=self.open_bios_check)
        menu.add_command(label="Rename...", command=lambda: self.rename_emulator(eid))
        menu.add_separator()
        menu.add_command(label="Remove emulator", command=lambda: self.remove_emulator(eid))
        popup(menu, event.x_root, event.y_root)

    def set_emulator_path(self, eid):
        exe = filedialog.askopenfilename(parent=self, title="Locate the emulator's program")
        if exe:
            self.library.set_emulator_path(eid, exe)

    def edit_emulator_args(self, eid):
        current = self.library.emulators[eid]["args"]
        args = ask_name(self, "Launch options", "Extra command-line options before the game (optional):",
                        current, self._theme, hint="Most emulators don't need this - leave it empty unless "
                                                   "you know you need a flag like Dolphin's \"-b -e\".")
        if args is not None:
            self.library.set_emulator_args(eid, args)

    def edit_emulator_exts(self, eid):
        current = " ".join(self.library.emulators[eid]["exts"])
        exts = ask_name(self, "File types", "Which file types do these games use?", current, self._theme,
                        hint="Separate several with a space, e.g. .gba .gb .gbc")
        if exts is not None:
            self.library.set_emulator_exts(eid, exts)

    def rename_emulator(self, eid):
        current = self.library.emulators[eid]["label"]
        name = ask_name(self, "Rename emulator", "New name:", current, self._theme)
        if name:
            self.library.rename_emulator(eid, name)
            self.refresh_emulators()

    def _delete_selected_emulator(self):
        sel = self.emu_list.curselection()
        if sel and sel[0] < len(self._emu_ids):
            self.remove_emulator(self._emu_ids[sel[0]])

    def _delete_game_path(self, path):
        game = self.library.games.get(path)
        if game is not None:
            self._delete_game(game)

    def remove_emulator(self, eid):
        label = self.library.emulators[eid]["label"]
        if messagebox.askyesno("Remove emulator", f"Remove {label} and its game list? This won't delete any "
                                                   "game or emulator files on disk.", parent=self):
            self.library.remove_emulator(eid)
            if self.selected == eid:
                self.selected = None
            self.refresh_emulators()

    # ---------- games view ----------
    def search_text(self):
        return self.search_var.get().strip()

    def clear_search(self):
        self.search_var.set("")
        self.grid_widget.focus_set()

    def _section_for(self, eid):
        games = self.library.games_for(eid, sort=self.sort_mode)
        label = self.library.emulators[eid]["label"]
        total = self.library.total_size_for(eid)
        query = self.search_text()
        if self.favs_only:
            favs = [g for g in games if g.get("favorite")]
            if query:
                favs = [g for g in favs if search_match(query, g["title"], Path(g["path"]).name)]
            return {"label": f"{label} favorites: {len(favs)} of {len(games)}", "games": favs}
        if query:
            shown = [g for g in games if search_match(query, g["title"], Path(g["path"]).name)]
            plural = "s" if len(games) != 1 else ""
            return {"label": f"{label} Game{plural}: {len(shown)} of {len(games)} match", "games": shown}
        plural = "s" if len(games) != 1 else ""
        played = ee.format_playtime(self.library.play_log.total(g["path"] for g in games))
        extra = f", {played} played" if played else ""
        return {"label": f"{label} Game{plural}: {len(games)} found ({ee.human_size(total)}{extra})", "games": games}

    def _sections_for_view(self, eids, empty_text):
        """The sections to draw: with a search, only the ones that have a match."""
        sections = [self._section_for(eid) for eid in eids]
        query = self.search_text()
        if self.favs_only:
            sections = [s for s in sections if s["games"]]
            empty_text = ("No favorites match your search." if query else
                          "No favorite games yet - right-click a game and choose \"Add to favorites\".")
        elif query:
            sections = [s for s in sections if s["games"]]
            empty_text = f"No games match \"{query}\"."
        return sections, empty_text

    def refresh_games(self):
        self.folder_list.delete(0, "end")
        if self.selected is None:
            self.view_label.configure(text="Pick or add an emulator to get started")
            self.add_folder_btn.configure(state="disabled")
            self.add_files_btn.configure(state="disabled")
            self.grid_widget.set_sections([], empty_text="Add an emulator (top-left) to get started.")
            return
        if self.selected == self.ALL:
            self.view_label.configure(text="All games")
            self.add_folder_btn.configure(state="disabled")
            self.add_files_btn.configure(state="disabled")
            sections, empty = self._sections_for_view(self._emu_ids, "No games in any emulator yet - pick one and "
                                                                      "add a folder or some files.")
            self.grid_widget.set_sections(sections, empty_text=empty)
            return
        eid = self.selected
        self.view_label.configure(text=self.library.emulators[eid]["label"])
        self.add_folder_btn.configure(state="normal")
        self.add_files_btn.configure(state="normal")
        sections, empty = self._sections_for_view([eid], "No games here yet - add a folder or some files to get "
                                                         "started.")
        self.grid_widget.set_sections(sections, empty_text=empty)
        for f in self.library.folders_for(eid):
            self.folder_list.insert("end", f)

    def refresh_folders(self, quiet=False):
        """Looks in every added folder again: new games appear, games whose file is gone disappear. Runs while the
        window stays usable; `quiet` (the automatic one when the tool opens) says nothing unless something changed."""
        if self._refreshing or not any(self.library.folders_for(e) for e in self.library.emulators):
            return False
        self._refreshing = True
        self.refresh_btn.configure(text="\u21bb Refreshing...", state="disabled")

        def done(plan, err):
            self._refreshing = False
            self.refresh_btn.configure(text="\u21bb Refresh folders", state="normal")
            if err is not None or plan is None:
                return
            added, removed = self.library.apply_folder_scan(plan)
            if added or removed:
                self.refresh_emulators()
            if not quiet:
                messagebox.showinfo("Refresh folders", f"{added} new game{'s' if added != 1 else ''} found, "
                                                       f"{removed} removed (their files are gone).", parent=self)
        self.background(self.library.folder_scan_plan, done)
        return True

    def add_folder(self):
        if self.selected is None or self.selected == self.ALL:
            return
        if not self.library.emulators[self.selected]["exts"]:
            messagebox.showinfo("Add folder", "This emulator has no file types set yet - set them from the "
                                              "right-click menu first, or use \"+ Add files\" to pick games "
                                              "one at a time.", parent=self)
            return
        folder = filedialog.askdirectory(parent=self)
        if not folder:
            return
        count = self.library.add_folder(self.selected, folder)
        self.refresh_games()
        if count == 0:
            messagebox.showinfo("Add folder", "No matching game files were found in that folder.", parent=self)

    def add_files(self):
        if self.selected is None or self.selected == self.ALL:
            return
        paths = filedialog.askopenfilenames(parent=self)
        if not paths:
            return
        self.library.add_files(self.selected, paths)
        self.refresh_games()

    def remove_folder(self):
        if self.selected is None or self.selected == self.ALL:
            return
        sel = self.folder_list.curselection()
        if not sel:
            return
        folder = self.folder_list.get(sel[0])
        self.library.remove_folder(self.selected, folder)
        self.refresh_games()

    # ---------- per-tile actions ----------
    def _grid_action(self, path, zone):
        game = self.library.games.get(path)
        if game is None:
            return
        if zone in ("tile", "launch"):
            self._launch_game(game)
        elif zone == "info":
            self._show_info(game)
        elif zone == "delete":
            self._delete_game(game)

    def _grid_menu(self, path, x, y):
        game = self.library.games.get(path)
        if game is None:
            return
        fav = self.library.is_favorite(path)
        menu = themed_menu(self, self.pal or PALETTES["dark"])
        menu.add_command(label="Launch", command=lambda: self._launch_game(game))
        menu.add_command(label="Info", command=lambda: self._show_info(game))
        menu.add_command(label="Remove from favorites" if fav else "Add to favorites",
                         command=lambda: self.set_favorites([path], not fav))
        menu.add_command(label="Show in folder", command=lambda: open_folder(str(Path(path).parent)))
        nn, ns = gs.Notes().count(path), gs.Shots().count(path)
        menu.add_command(label="Notes..." + (f" ({nn})" if nn else ""), command=lambda: self.open_notes(game))
        menu.add_command(label="Screenshots..." + (f" ({ns})" if ns else ""), command=lambda: self.open_shots(game))
        if self.library.play_log.get(path)["played"]:
            menu.add_command(label="Reset playtime", command=lambda: self.reset_playtime(path))
        try:
            nst = len(xe.find_states(game, self.library.emulators.get(game.get("emulator"))))
        except Exception:                                     # noqa: BLE001 - never block the menu for this
            nst = 0
        menu.add_command(label="Save states..." + (f" ({nst})" if nst else ""), command=lambda: self.open_states(game))
        menu.add_separator()
        menu.add_command(label="Change cover...", command=lambda: self.change_cover(path))
        if self.library.cover_file(path) is not None:
            menu.add_command(label="Use the automatic cover again", command=lambda: self.reset_cover(path))
        menu.add_separator()
        menu.add_command(label="Delete from Toolbox (keeps it on PC)",
                         command=lambda: self.delete_from_toolbox([path]))
        menu.add_command(label="Delete from PC", command=lambda: self.delete_from_pc([path]))
        popup(menu, x, y)

    def _games_menu(self, paths, x, y):
        """Right-click on several selected games."""
        paths = [p for p in paths if p in self.library.games]
        if not paths:
            return
        all_fav = all(self.library.is_favorite(p) for p in paths)
        menu = themed_menu(self, self.pal or PALETTES["dark"])
        menu.add_command(label=f"{len(paths)} games selected", state="disabled")
        menu.add_separator()
        menu.add_command(label="Remove from favorites" if all_fav else "Add to favorites",
                         command=lambda: self.set_favorites(paths, not all_fav))
        menu.add_separator()
        menu.add_command(label="Delete from Toolbox (keeps them on PC)",
                         command=lambda: self.delete_from_toolbox(paths))
        menu.add_command(label="Delete from PC", command=lambda: self.delete_from_pc(paths))
        menu.add_command(label="Clear selection", command=self.grid_widget.clear_selection)
        popup(menu, x, y)

    def change_cover(self, path, image=None):
        """Pick a picture for this game's tile (the file box is skipped when `image` is given, for the tests)."""
        game = self.library.games.get(path)
        if game is None:
            return False
        if image is None:
            image = filedialog.askopenfilename(
                parent=self, title=f"Choose a cover for {game['title']}",
                filetypes=[("Pictures", "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff"), ("All files", "*.*")])
            if not image:
                return False
        try:
            self.library.set_cover(path, image)
        except ee.EmuError as e:
            messagebox.showinfo("EmuTool", str(e), parent=self)
            return False
        self.grid_widget.invalidate_photos()
        return True

    def reset_cover(self, path):
        self.library.clear_cover(path)
        self.grid_widget.invalidate_photos()

    def set_favorites(self, paths, on):
        for p in paths:
            self.library.set_favorite(p, on)
        self.refresh_games()

    def _delete_games(self, paths):
        self.delete_from_toolbox(paths, confirm=True)

    def delete_from_toolbox(self, paths, confirm=None):
        """Right-click > Delete from Toolbox: the games leave the library; every file stays on the PC."""
        paths = [p for p in paths if p in self.library.games]
        if not paths:
            return
        if confirm is None:
            confirm = len(paths) > 1
        if confirm and not messagebox.askyesno(
                "Delete from Toolbox", f"Remove {len(paths)} games from the Toolbox? The files themselves stay on "
                                       "your computer.", default="no", parent=self):
            return
        self.library.remove_games(paths)
        self.refresh_games()

    def delete_from_pc(self, paths):
        """Right-click > Delete from PC: asks twice, then deletes every file of the game(s) (Recycle Bin on
        Windows) and removes them from the Toolbox. Returns the games that were deleted."""
        paths = [p for p in paths if p in self.library.games]
        if not paths:
            return []
        files = {p: self.library.game_files(p) for p in paths}
        total = sum(len(f) for f in files.values())
        what = (f"\"{self.library.games[paths[0]]['title']}\"" if len(paths) == 1 else f"{len(paths)} games")
        if not confirm_pc_delete(self, what, count_files=total):
            return []
        gone, problems = [], []
        for p in paths:
            done, failed = fs_delete(files[p])
            if failed:
                problems.append(self.library.games[p]["title"])
            else:
                gone.append(p)
        if gone:
            self.library.remove_games(gone)
        self.refresh_games()
        if problems:
            messagebox.showerror("Delete from PC", "Couldn't delete all the files of: " + ", ".join(problems[:5]) +
                                 ("..." if len(problems) > 5 else "") + "\nThey are still in the Toolbox.",
                                 parent=self)
        return gone

    def _launch_game(self, game):
        emu = self.library.emulators.get(game["emulator"])
        if emu is None:
            return
        try:
            proc = ee.launch(emu["exe"], emu["args"], game["path"])
        except ee.EmuError as e:
            messagebox.showerror("EmuTool", str(e), parent=self)
            return
        # the time the emulator stays open is counted as time played (it keeps counting if this tool is closed)
        ee.track_async(proc, game["path"], self.library.play_log, on_done=lambda path, secs: self.post("played", path, secs))
        hook = getattr(self.winfo_toplevel(), "toolbox_launcher", None)
        if hook is not None and hasattr(hook, "game_started"):        # Toolbox waits in the tray while the game runs
            hook.game_started(proc, game, self.library, on_change=self._game_changed)

    def _game_changed(self):
        """A favorite / picture changed from the tray while the game was running."""
        try:
            self.grid_widget.invalidate_photos()
            self.refresh_games()
        except tk.TclError:
            pass

    def open_bios_check(self):
        return xui.BiosWindow(self)

    def open_states(self, game):
        return xui.StatesWindow(self, game)

    def open_notes(self, game):
        return gw.NotesWindow(self, game, on_change=self._game_changed)

    def open_shots(self, game):
        return gw.ShotsWindow(self, game, library=self.library, on_change=self._game_changed)

    def reset_playtime(self, path, confirm=None):
        game = self.library.games.get(path)
        title = game["title"] if game else Path(path).stem
        ask = confirm or (lambda: messagebox.askyesno("Reset playtime", f"Set the playtime of \"{title}\" back to zero?",
                                                         parent=self))
        if not ask():
            return False
        self.library.play_log.reset(path)
        self.grid_widget.relayout()
        return True

    def _show_info(self, game):
        emu = self.library.emulators.get(game["emulator"])
        label = emu["label"] if emu else game["emulator"]
        play = self.library.play_log.get(game["path"])
        played = (f"Played: {ee.format_playtime(play['played'])} in {play['launches']} "
                  f"{'launch' if play['launches'] == 1 else 'launches'} (last played {ee.format_last(play['last'])})\n"
                  if play["played"] else "Played: not yet\n")
        nn, ns = gs.Notes().count(game["path"]), gs.Shots().count(game["path"])
        messagebox.showinfo(game["title"],
                            f"Emulator: {label}\nSize: {ee.human_size(game.get('size') or 0)}\n{played}"
                            f"Notes: {nn}    Screenshots: {ns}\nFile: {game['path']}", parent=self)

    def _delete_game(self, game):
        if messagebox.askyesno("Remove game", f"Remove \"{game['title']}\" from the library? This won't "
                                              "delete the file itself.", parent=self):
            self.library.remove_game(game["path"])
            self.refresh_games()

    # ---------- cover art ----------
    def _resolve_art(self, game, size):
        from PIL import ImageTk
        path, ext = game["path"], Path(game["path"]).suffix.lower()
        im = None
        picked = self.library.cover_file(path)               # a cover the person chose always wins
        if picked is not None:
            try:
                im = _load_cover(picked, size)
            except Exception:                                 # noqa: BLE001 - a damaged copy: fall back to the usual art
                im = None
        console = self._game_console(game)
        if im is not None:
            pass
        elif console in ("dolphin", "wii", "gc") and ee.gc_wii_game_id(path):
            gid = ee.gc_wii_game_id(path)                    # .iso/.gcm/.wbfs/.rvz/.wia/.ciso: the id sits in the header
            cached = ee.cached_art_path(gid)
            if cached.is_file():
                im = _load_cover(cached, size)
            elif gid not in self._fetching:
                self._fetching.add(gid)
                threading.Thread(target=self._fetch_art_job, args=(gid, ("wii", "gc")), daemon=True).start()
            if im is None:
                im = self._console_cover(game, size)         # no GameTDB art (yet): the title lookup may have it
        elif console == "wiiu" and ext == ".rpx":
            icon = ee.wiiu_local_icon(path)                  # the game's own icon from its meta folder: no network
            if icon is not None:
                from PIL import Image
                side = min(icon.size)
                icon = icon.crop(((icon.width - side) // 2, (icon.height - side) // 2,
                                  (icon.width + side) // 2, (icon.height + side) // 2))
                im = _fit_rounded(icon.resize((size, size), Image.LANCZOS), size)
            gid = None if im is not None else ee.wiiu_game_id(path)
            if gid:
                cached = ee.cached_art_path(gid)
                if cached.is_file():
                    im = _load_cover(cached, size)
                elif gid not in self._fetching:
                    self._fetching.add(gid)
                    threading.Thread(target=self._fetch_art_job, args=(gid, ("wiiu",)), daemon=True).start()
            if im is None:
                im = self._console_cover(game, size)
        elif ext in (".nds", ".srl"):
            icon = ee.nds_icon(path)
            if icon is not None:
                from PIL import Image
                im = _fit_rounded(icon.resize((size, size), Image.NEAREST), size)
        elif console is not None:
            im = self._ps1_cover(game, size)                 # PS1 / PS2 / every other console: looked up by a worker
        if im is None:
            im = _placeholder_game_art(size, _art_color(path), game.get("title"))
        return ImageTk.PhotoImage(im)

    def _game_console(self, game):
        emu = self.library.emulators.get(game.get("emulator"))
        return ee.console_of(game["path"], game.get("emulator", ""), emu)

    def _is_ps1(self, game):
        emu = self.library.emulators.get(game.get("emulator"))
        return ee.is_ps1_emulator(game.get("emulator", ""), emu)

    def _console_cover(self, game, size):
        """Box art found by title for any console; same worker queue as the PlayStation covers."""
        return self._ps1_cover(game, size)

    def _ps1_cover(self, game, size):
        """Cover for a PlayStation 1 / 2 game or a game of any other console. Never waits for the disk or the
        network: the first time a game is drawn it is queued for a worker (which reads the disc, looks in the
        emulator's covers folder and the download cache, and downloads when needed); the tile shows a placeholder
        until the worker says art_ready."""
        path = game["path"]
        info = self._ps1_info.get(path)
        if info is None:
            if path not in self._ps1_seen:
                self._ps1_seen.add(path)
                self._ps1_queue.put(dict(game))
                self._ensure_ps1_workers()
            return None
        if info.get("file") is None:
            return None
        try:
            return _load_cover(info["file"], size)
        except Exception:                                  # noqa: BLE001 - a bad image file is just a placeholder
            return None

    PS1_WORKERS = 3

    def _ensure_ps1_workers(self):
        alive = [t for t in getattr(self, "_ps1_threads", []) if t.is_alive()]
        while len(alive) < self.PS1_WORKERS:
            t = threading.Thread(target=self._ps1_worker, daemon=True)
            t.start()
            alive.append(t)
        self._ps1_threads = alive

    def _ps1_worker(self):
        while self.alive:
            try:
                game = self._ps1_queue.get(timeout=2)
            except queue.Empty:
                return                                      # idle: the next draw starts a new one
            try:
                self._ps1_job(game)
            except Exception:                               # noqa: BLE001 - one odd disc mustn't stop the rest
                self._ps1_info[game["path"]] = {"file": None}

    def _ps1_job(self, game):
        path, title = game["path"], game["title"]
        if path.lower().endswith(".rpx"):
            title = ee.wiiu_title(path) or title            # Wii U: "Turbo.rpx" is not the game's name
        emu = self.library.emulators.get(game.get("emulator")) or {}
        console = self._game_console(game)
        if console in ("ps1", "ps2"):
            key, serial = ee.ps1_art_key(path, title) if console == "ps1" else ee.ps1_art_key(path, title, console)
            file = ee.local_cover(console, emu.get("exe", ""), serial, title)
        else:
            key, serial = ee.console_art_key(console, title), None
            file = None
        if file is None:
            cached = ee.cached_art_path(key)
            file = cached if cached.is_file() else None
        self._ps1_info[path] = {"key": key, "serial": serial, "file": file}
        if file is not None:
            self.post("art_ready", key)
            return
        if key in self._fetching:                           # another game with the same cover is already on it
            return
        self._fetching.add(key)
        try:
            if console == "ps2":
                self.fetch_ps1_art(key, serial, title, console="ps2")
            elif console == "ps1":
                self.fetch_ps1_art(key, serial, title)
            else:
                group = ["wii", "gc"] if console == "dolphin" else [console]
                self.fetch_console_art(key, group, title)
        finally:
            self._fetching.discard(key)
        cached = ee.cached_art_path(key)
        if cached.is_file():
            self._ps1_info[path]["file"] = cached
        self.post("art_ready", key)

    # ---------- library upkeep (off the UI thread) ----------
    def _start_maintenance(self):
        """Checks the saved games' files and regroups old disc entries on a worker thread, so even a huge
        library on a slow drive opens at once."""
        if not getattr(self.library, "needs_maintenance", False):
            return

        def done(plan, err):
            if err is not None or plan is None:
                return
            if self.library.apply_maintenance(plan):
                self.refresh_emulators()

        self.background(self.library.maintenance_plan, done)

    def _fetch_art_job(self, gid, consoles=("wii", "gc")):
        for console in consoles:
            if self.fetch_art(gid, console) is not None:
                break
        self._fetching.discard(gid)
        self.post("art_ready", gid)

    def _art_refresh(self):
        self._art_dirty = False
        if self.alive:
            self.grid_widget.invalidate_photos()

    # ---------- background messages ----------
    def handle_message(self, msg):
        if msg[0] == "played":                       # an emulator was closed: show the new playtime
            self.refresh_games()
            return
        if msg[0] == "ra_image":
            self.ra_tab.image_ready(msg[1])
            return
        if msg[0] == "art_ready":
            # Many covers can arrive in a burst; redraw once for all of them
            if not self._art_dirty:
                self._art_dirty = True
                self.after(150, self._art_refresh)
