"""Workspace display mode: the main menu as a little desktop.

Tools open as windows you can move, resize, snap to the screen edges, minimise to a dock, maximise and restore. You
can have several tools open at once (even the same tool twice), and several workspaces (General, Gaming, ...), each
remembering which tools were open and where their windows were. Which tools were open is saved and comes back the next
time Toolbox starts - what was inside them (work in progress) does not.

The pure helpers at the top (snapping, clamping, saved state) have no window in them, so they are easy to test."""
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox

from toolbox_app import dpi
from toolbox_app.core import load_config, log_error, save_config
from toolbox_app.theme import PALETTES

STATE_KEY = "workspace"
PRESETS = ("General", "Gaming", "Media editing", "File management", "Networking")
MAX_SPACES = 12
MAX_WINDOWS = 30
NAME_MAX = 28
SNAP_EDGE = 14          # how close (px) the pointer must be to the desktop edge to snap
SNAP_CORNER = 90        # ... and how near a corner counts as that corner
MIN_W, MIN_H = 360, 240
ZONES = ("left", "right", "max", "tl", "tr", "bl", "br")


# ====================================================================== pure helpers
def snap_for(px, py, dw, dh, edge=SNAP_EDGE, corner=SNAP_CORNER):
    """Which snap zone the pointer is in (desktop coordinates): left / right / max (top edge) / a corner, or None."""
    if dw <= 0 or dh <= 0:
        return None
    left, right = px <= edge, px >= dw - 1 - edge
    top, bottom = py <= edge, py >= dh - 1 - edge
    near_l, near_r = px <= corner, px >= dw - 1 - corner
    near_t, near_b = py <= corner, py >= dh - 1 - corner
    if (left and near_t) or (top and near_l):
        return "tl"
    if (right and near_t) or (top and near_r):
        return "tr"
    if (left and near_b) or (bottom and near_l):
        return "bl"
    if (right and near_b) or (bottom and near_r):
        return "br"
    if left:
        return "left"
    if right:
        return "right"
    if top:
        return "max"
    return None


def snap_rect(zone, dw, dh):
    """(x, y, w, h) a window takes when it snaps into `zone`."""
    hw, hh = dw // 2, dh // 2
    return {
        "left": (0, 0, hw, dh), "right": (hw, 0, dw - hw, dh), "max": (0, 0, dw, dh),
        "tl": (0, 0, hw, hh), "tr": (hw, 0, dw - hw, hh),
        "bl": (0, hh, hw, dh - hh), "br": (hw, hh, dw - hw, dh - hh),
    }.get(zone, (0, 0, dw, dh))


def clamp_rect(rect, dw, dh, min_w=MIN_W, min_h=MIN_H, grab=110, bar=34):
    """Keep a window usable: not smaller than the minimum, not bigger than the desktop, and always with a piece of its
    title bar on the desktop so it can be dragged back."""
    x, y, w, h = [int(v) for v in rect]
    min_w, min_h = min(min_w, max(dw, 120)), min(min_h, max(dh, 120))
    w, h = max(min_w, min(w, dw)), max(min_h, min(h, dh))
    x = max(grab - w, min(x, dw - grab))
    y = max(0, min(y, max(0, dh - bar)))
    return x, y, w, h


def cascade_rect(index, dw, dh):
    """Where the n-th new window goes: a bit smaller than the desktop, each one a little lower and further right."""
    w = max(MIN_W, min(int(dw * 0.62), 1100))
    h = max(MIN_H, min(int(dh * 0.74), 820))
    step = (index % 8) * 30
    x = min(24 + step, max(0, dw - w))
    y = min(18 + step, max(0, dh - h))
    return clamp_rect((x, y, w, h), dw, dh)


def clean_name(text, taken=()):
    """A workspace name: trimmed, not empty, not too long and not the same as another one (case aside)."""
    name = " ".join(str(text or "").split())[:NAME_MAX].strip()
    if not name:
        return ""
    low = {t.lower() for t in taken}
    if name.lower() not in low:
        return name
    n = 2
    while f"{name[:NAME_MAX - 4]} {n}".lower() in low:
        n += 1
    return f"{name[:NAME_MAX - 4]} {n}"


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def clean_window(raw):
    """One saved window, made safe; None when it is not usable."""
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not raw["id"]:
        return None
    state = raw.get("state") if raw.get("state") in ("normal", "max", "min") else "normal"
    prev = raw.get("prev") if raw.get("prev") in ("normal", "max") else "normal"
    snap = raw.get("snap") if raw.get("snap") in ZONES and raw.get("snap") != "max" else None
    return {"id": raw["id"], "x": _int(raw.get("x"), 30), "y": _int(raw.get("y"), 20),
            "w": max(120, _int(raw.get("w"), 700)), "h": max(120, _int(raw.get("h"), 500)),
            "state": state, "prev": prev, "snap": snap}


def clean_state(raw):
    """The saved workspace data, made safe: at least one workspace, unique names, sane windows."""
    spaces, seen = [], set()
    items = raw.get("spaces") if isinstance(raw, dict) else None
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or len(spaces) >= MAX_SPACES:
            continue
        name = clean_name(item.get("name"), seen)
        if not name:
            continue
        seen.add(name.lower())
        wins = [w for w in (clean_window(x) for x in (item.get("windows") if isinstance(item.get("windows"), list) else []))
                if w is not None][:MAX_WINDOWS]
        bg = item.get("bg")
        spaces.append({"name": name, "windows": wins, "bg": bg if isinstance(bg, str) and bg else None})
    if not spaces:
        spaces = [{"name": PRESETS[0], "windows": [], "bg": None}]
    active = raw.get("active") if isinstance(raw, dict) else None
    names = [s["name"] for s in spaces]
    return {"active": active if active in names else names[0], "spaces": spaces,
            "bg_init": bool(isinstance(raw, dict) and raw.get("bg_init"))}


def load_state():
    return clean_state(load_config().get(STATE_KEY))


def save_state(state):
    save_config({STATE_KEY: state})


# ====================================================================== little canvas widgets
def _fit_text(font, text, width):
    if width <= 0:
        return ""
    if font.measure(text) <= width:
        return text
    while text and font.measure(text + "…") > width:
        text = text[:-1]
    return (text + "…") if text else ""


class ChipBar(tk.Canvas):
    """A row of buttons ("chips") drawn on a canvas, so the theme can colour them: the workspace tabs and the dock.
    Items: dict(key, text, icon=None, active=False, dim=False, flat=False)."""
    GAP = 6

    def __init__(self, parent, height=34, fit=False):
        super().__init__(parent, height=dpi.px(height), highlightthickness=0, bd=0)
        self._own_bg = True
        self.pal = dict(PALETTES["dark"])
        self.configure(bg=self.pal["bg"])
        self.items, self._rects, self._hover = [], [], None
        self.on_click = self.on_menu = None
        self.fit = fit                               # True: the bar is only as wide as its chips (the workspace tabs)
        self.font = tkfont.Font(family="Segoe UI", size=10)
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        self.bind("<Button-1>", lambda e: self._fire(self.on_click, e))
        self.bind("<Button-3>", lambda e: self._fire(self.on_menu, e))

    def recolor(self, pal):
        self.pal = pal
        self.configure(bg=pal["bg"])
        self.redraw()

    def needed_width(self):
        pad, icon_w, gap = dpi.px(12), dpi.px(24), dpi.px(self.GAP)
        total = gap
        for it in self.items:
            total += pad * 2 + self.font.measure(it["text"]) + (icon_w if it.get("icon") is not None else 0) + gap
        return total

    def set_items(self, items):
        self.items = list(items)
        if self.fit:
            self.configure(width=self.needed_width())
        self.redraw()

    def key_rect(self, key):
        for k, rect in self._rects:
            if k == key:
                return rect
        return None

    def _hit(self, x, y):
        for k, (x0, y0, x1, y1) in self._rects:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return k
        return None

    def _motion(self, e):
        self._set_hover(self._hit(e.x, e.y))

    def _set_hover(self, key):
        if key != self._hover:
            self._hover = key
            self.redraw()

    def _fire(self, fn, e):
        key = self._hit(e.x, e.y)
        if key is not None and fn is not None:
            fn(key, e)

    def redraw(self):
        self.delete("all")
        self._rects = []
        pal, W, H = self.pal, max(self.winfo_width(), 1), max(self.winfo_height(), 1)
        pad, icon_w, gap = dpi.px(12), dpi.px(24), dpi.px(self.GAP)
        wants = []
        for it in self.items:
            w = pad * 2 + self.font.measure(it["text"]) + (icon_w if it.get("icon") is not None else 0)
            wants.append(w)
        total = sum(wants) + gap * max(0, len(wants) - 1) + gap
        scale = 1.0
        if total > W and wants:                     # too many to fit: every chip gets a little narrower
            fixed = sum(w for it, w in zip(self.items, wants) if it.get("keep"))     # e.g. "+ Open tool" stays whole
            room = W - gap * len(wants) - gap - fixed
            scale = max(0.3, room / max(1, sum(wants) - fixed))
        x = gap
        top, bot = dpi.px(4), H - dpi.px(4)
        for it, want in zip(self.items, wants):
            w = want if (scale >= 1.0 or it.get("keep")) else max(dpi.px(54), int(want * scale))
            hover = self._hover == it["key"]
            tab_on = bool(it.get("tab") and it.get("active"))
            if tab_on:                                  # a workspace tab: lit text and a line, so it isn't mistaken for a window
                fill, fg = pal["surface"], pal["accent"]
            elif it.get("active"):
                fill, fg = pal["accent"], pal["accent_fg"]
            elif it.get("flat"):
                fill, fg = (pal["button_hover"] if hover else pal["surface"]), pal["fg"]
            else:
                fill, fg = (pal["button_hover"] if hover else pal["button"]), (pal["muted"] if it.get("dim") else pal["fg"])
            self.create_rectangle(x, top, x + w, bot, fill=fill,
                                  outline=pal["accent"] if tab_on else (pal["border"] if not it.get("active") else fill))
            if tab_on:
                self.create_line(x, bot - 1, x + w, bot - 1, fill=pal["accent"], width=dpi.px(2))
            tx = x + pad
            if it.get("icon") is not None:
                self.create_image(x + pad - dpi.px(2), H // 2, image=it["icon"], anchor="w")
                tx += icon_w
            label = _fit_text(self.font, it["text"], x + w - pad - tx)
            self.create_text(tx, H // 2, text=label, anchor="w", fill=fg, font=self.font)
            self._rects.append((it["key"], (x, top, x + w, bot)))
            x += w + gap
        self.create_line(0, H - 1, W, H - 1, fill=pal["border"])


class TitleBar(tk.Canvas):
    """The top of a window: the tool's icon and name, minimise / maximise / close. Dragging it moves the window."""
    H = 30

    def __init__(self, parent, win):
        super().__init__(parent, height=dpi.px(self.H), highlightthickness=0, bd=0, cursor="arrow")
        self._own_bg = True
        self.win = win
        self.pal = dict(PALETTES["dark"])
        self.font = tkfont.Font(family="Segoe UI", size=10, weight="bold")
        self.sym = tkfont.Font(family="Segoe UI Symbol", size=11)
        self._hover = None
        self._btn = {}
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", lambda e: win.view.drag_move(win, e))
        self.bind("<ButtonRelease-1>", lambda e: win.view.drag_end(win, e))
        self.bind("<Double-Button-1>", self._double)
        self.bind("<Button-3>", lambda e: win.view.window_menu(win, e.x_root, e.y_root))

    def recolor(self, pal):
        self.pal = pal
        self.redraw()

    def _button_at(self, x):
        for name, (x0, x1) in self._btn.items():
            if x0 <= x < x1:
                return name
        return None

    def _motion(self, e):
        self._set_hover(self._button_at(e.x))

    def _set_hover(self, name):
        if name != self._hover:
            self._hover = name
            self.redraw()

    def _press(self, e):
        name = self._button_at(e.x)
        if name == "close":
            self.win.view.close(self.win)
        elif name == "min":
            self.win.view.minimize(self.win)
        elif name == "max":
            self.win.view.toggle_maximize(self.win)
        else:
            self.win.view.activate(self.win)
            self.win.view.drag_start(self.win, e)

    def _double(self, e):
        if self._button_at(e.x) is None:
            self.win.view.toggle_maximize(self.win)

    def redraw(self):
        self.delete("all")
        pal, win = self.pal, self.win
        W, H = max(self.winfo_width(), 1), max(self.winfo_height(), 1)
        active = win.view.active_window() is win
        bg = pal["surface"] if active else pal["bg"]
        self.configure(bg=bg)
        self.create_rectangle(0, 0, W, H, fill=bg, outline="")
        x = dpi.px(8)
        icon = win.icon
        if icon is not None:
            self.create_image(x, H // 2, image=icon, anchor="w")
            x += dpi.px(26)
        bw = dpi.px(40)
        right = W
        self._btn = {}
        for name, glyph in (("close", "✕"), ("max", "❐" if win.state == "max" else "☐"), ("min", "–")):
            x0 = right - bw
            self._btn[name] = (x0, right)
            if self._hover == name:
                self.create_rectangle(x0, 0, right, H, outline="",
                                      fill="#c42b1c" if name == "close" else pal["button_hover"])
            fg = "#ffffff" if (self._hover == name and name == "close") else (pal["fg"] if active else pal["muted"])
            self.create_text((x0 + right) // 2, H // 2, text=glyph, fill=fg, font=self.sym)
            right = x0
        label = _fit_text(self.font, win.title, right - x - dpi.px(8))
        self.create_text(x, H // 2, text=label, anchor="w", font=self.font, fill=pal["fg"] if active else pal["muted"])
        self.create_line(0, H - 1, W, H - 1, fill=pal["border"])


class Outline:
    """The snap preview: a frame drawn with four thin bars in the accent colour."""
    T = 3

    def __init__(self):
        self.bars, self.desk, self.color = [], None, "#4f8cff"

    def show(self, desk, rect, color):
        x, y, w, h = rect
        t = self.T
        self.color = color
        if self.desk is not desk or not self.bars:
            self.hide()
            self.desk = desk
            self.bars = [tk.Frame(desk, bg=color) for _ in range(4)]
        geo = ((x, y, w, t), (x, y + h - t, w, t), (x, y, t, h), (x + w - t, y, t, h))
        for bar, (bx, by, bw, bh) in zip(self.bars, geo):
            bar.configure(bg=color)
            bar.place(x=bx, y=by, width=max(1, bw), height=max(1, bh))
            bar.lift()

    def hide(self):
        for bar in self.bars:
            try:
                bar.destroy()
            except tk.TclError:
                pass
        self.bars, self.desk = [], None

    @property
    def visible(self):
        return bool(self.bars)


# ====================================================================== a window on the desktop
class Win(tk.Frame):
    """One tool in its own window: title bar on top, the tool underneath, a border you can grab to resize."""
    B = 5                       # border width (the resize handle)

    def __init__(self, view, space, entry, data):
        super().__init__(space.desk, bd=0, highlightthickness=1)
        self.view, self.space, self.entry = view, space, entry
        self.eid = data["id"]
        self.rect = [data["x"], data["y"], data["w"], data["h"]]
        self.state, self.prev, self.snap = data["state"], data["prev"], data["snap"]
        self.tool = None
        self.icon = None
        self._edge, self._rs = None, None
        launcher = view.launcher
        self.title = launcher.title_for(entry)
        try:
            ic = launcher.tool_icon(entry, dpi.px(18))
            self.icon = getattr(ic, "frames", [ic])[0] if ic is not None else None
        except Exception:                                    # noqa: BLE001 - an icon is a nicety
            self.icon = None
        b = dpi.px(self.B)
        self.titlebar = TitleBar(self, self)
        self.titlebar.pal = launcher.pal
        self.titlebar.pack(fill="x", padx=b, pady=(b, 0))
        self.content = tk.Frame(self)
        self.content.pack(fill="both", expand=True, padx=b, pady=(0, b))
        self.paint(launcher.pal)
        for seq, fn in (("<Motion>", self._edge_motion), ("<ButtonPress-1>", self._edge_press),
                        ("<B1-Motion>", self._edge_drag), ("<ButtonRelease-1>", self._edge_release),
                        ("<Leave>", lambda e: self.configure(cursor=""))):
            self.bind(seq, fn)
        self.tool = entry["cls"](self.content, on_back=lambda: self.view.close(self, ask=False))
        self.tool.in_workspace = True
        self.tool.workspace_active = False
        if entry.get("tab"):
            self.tool.show_only_tab(entry["tab"])
        self.tool.pack(fill="both", expand=True)
        try:                                                 # the window has its own title bar and close button
            self.tool.top_bar.pack_forget()
        except (AttributeError, tk.TclError):
            pass

    def paint(self, pal):
        """Colours of the frame around the tool (the tool itself is themed by the launcher)."""
        self.configure(bg=pal["bg"], highlightbackground=self.view._border_for(self), highlightcolor=self.view._border_for(self))
        self.content.configure(bg=pal["bg"])

    # ---- geometry
    def shown_rect(self, dw, dh):
        """Where the window is on a desktop of this size (a maximised or snapped one fills its place)."""
        if self.state == "max" or (self.state == "min" and self.prev == "max"):
            return (0, 0, dw, dh)
        if self.snap:
            return snap_rect(self.snap, dw, dh)
        return clamp_rect(self.rect, dw, dh)

    def layout(self, dw, dh):
        if self.state == "min":
            self.place_forget()
            return
        x, y, w, h = self.shown_rect(dw, dh)
        self.place(x=x, y=y, width=w, height=h)

    # ---- the border: grab it to resize
    def _region(self, e):
        b, w, h = dpi.px(self.B) + 2, self.winfo_width(), self.winfo_height()
        c = dpi.px(16)
        left, right, top, bottom = e.x < b, e.x >= w - b, e.y < b, e.y >= h - b
        if e.x < c and e.y < c or e.x >= w - c and e.y >= h - c:
            if (left or top) and e.x < c and e.y < c:
                return "nw"
            if (right or bottom) and e.x >= w - c and e.y >= h - c:
                return "se"
        if e.x >= w - c and e.y < c and (right or top):
            return "ne"
        if e.x < c and e.y >= h - c and (left or bottom):
            return "sw"
        if left:
            return "w"
        if right:
            return "e"
        if top:
            return "n"
        if bottom:
            return "s"
        return None

    if sys.platform.startswith("win"):
        CURSORS = {"n": "size_ns", "s": "size_ns", "e": "size_we", "w": "size_we",
                   "nw": "size_nw_se", "se": "size_nw_se", "ne": "size_ne_sw", "sw": "size_ne_sw"}
    else:
        CURSORS = {"n": "sb_v_double_arrow", "s": "sb_v_double_arrow", "e": "sb_h_double_arrow", "w": "sb_h_double_arrow",
                   "nw": "top_left_corner", "se": "bottom_right_corner", "ne": "top_right_corner", "sw": "bottom_left_corner"}

    def _edge_motion(self, e):
        region = None if self.state == "max" else self._region(e)
        self.configure(cursor=self.CURSORS.get(region, ""))

    def _edge_press(self, e):
        self.view.activate(self)
        region = None if self.state == "max" else self._region(e)
        if region:
            dw, dh = self.view.desk_size()
            self._edge = region
            self._rs = (e.x_root, e.y_root, list(self.shown_rect(dw, dh)))

    def _edge_drag(self, e):
        if not self._edge or not self._rs:
            return
        x0, y0, (rx, ry, rw, rh) = self._rs
        dx, dy = e.x_root - x0, e.y_root - y0
        dw, dh = self.view.desk_size()
        mw, mh = min(dpi.px(MIN_W), dw), min(dpi.px(MIN_H), dh)
        r = self._edge
        x, y, w, h = rx, ry, rw, rh
        if "e" in r:
            w = max(mw, rw + dx)
        if "s" in r:
            h = max(mh, rh + dy)
        if "w" in r:
            w = max(mw, rw - dx)
            x = rx + rw - w
        if "n" in r:
            h = max(mh, rh - dy)
            y = max(0, ry + rh - h)
            h = ry + rh - y if y == 0 else h
        self.snap = None
        if self.state == "max":
            self.state = "normal"
        self.rect = [x, y, w, h]
        self.layout(dw, dh)

    def _edge_release(self, _e):
        if self._edge:
            self._edge = self._rs = None
            self.view.changed()
            self.view.layout_one(self)


# ====================================================================== a workspace (one desktop)
class Space:
    def __init__(self, parent, name, wins, bg=None):
        self.name = name
        self.bg = bg                         # this workspace's wallpaper (a picture file Toolbox stored), or None
        self.data = list(wins)               # saved windows, until the workspace is opened
        self.loaded = False
        self.wins = []                       # the windows, in the order they were opened (the dock keeps that order)
        self.z = []                          # the same windows, bottom to top as they are stacked on the desktop
        self.desk = tk.Frame(parent)
        self.desk._desk = True
        self.wall = tk.Label(self.desk, bd=0, highlightthickness=0)   # the wallpaper: always the lowest thing on the desktop
        self.wall_key = None
        self.wall_photo = None
        self.hint = tk.Label(self.desk, text="Nothing open in this workspace yet.\nPress “+ Open tool” below, "
                                             "or double-click here.\n\nDrag a title bar to move a window, and to a screen edge or "
                                             "corner to snap it.\nRight-click a title bar or a dock button for more.", font=("Segoe UI", 12), justify="center")
        self.hint.place(relx=0.5, rely=0.45, anchor="center")
        self.wall.place(x=0, y=0, relwidth=1, relheight=1)
        self.wall.lower()


# ====================================================================== wallpapers
_SOURCE = {}                                   # path -> PIL picture (the last few), so resizing the window stays quick


def _wall_source(path):
    from PIL import Image
    img = _SOURCE.get(path)
    if img is None:
        with Image.open(path) as im:
            img = im.convert("RGB")
        if len(_SOURCE) > 6:
            _SOURCE.pop(next(iter(_SOURCE)))
        _SOURCE[path] = img
    return img


def wall_photo(path, w, h):
    """The wallpaper scaled to cover w x h (None when the file can't be read)."""
    try:
        from PIL import ImageOps, ImageTk
        img = ImageOps.fit(_wall_source(path), (max(1, w), max(1, h)))
        return ImageTk.PhotoImage(img)
    except Exception:                                        # noqa: BLE001 - a missing or broken picture: plain desktop
        return None


def still_picture(src):
    """A picture file for the workspace to store: pictures as they are; for a GIF its first frame, for a video a frame
    from the start. Returns (path, is_temporary)."""
    import os
    import subprocess
    import tempfile
    from toolbox_app import media
    if not media.is_animated_file(src):
        return src, False
    fd, tmp = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    if str(src).lower().endswith(".gif"):
        from PIL import Image
        with Image.open(src) as im:
            im.seek(0)
            im.convert("RGB").save(tmp, "PNG")
        return tmp, True
    ff = media._need_ffmpeg()
    r = subprocess.run([ff, "-y", "-v", "error", "-i", str(src), "-frames:v", "1", tmp], capture_output=True, text=True,
                       errors="replace", timeout=120, creationflags=media.NO_WINDOW)
    if r.returncode != 0 or not os.path.getsize(tmp):
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise RuntimeError("Couldn't read that video: " + media._last_error_line(r.stderr))
    return tmp, True


def used_wallpapers(view=None):
    """Every picture file a workspace uses (from the open desktop, or the saved layout)."""
    if view is not None:
        return {s.bg for s in view.spaces if s.bg}
    return {s.get("bg") for s in load_state()["spaces"] if s.get("bg")}


# ====================================================================== the tool picker
class Picker(tk.Frame):
    """The "Open tool" list: type to search, click (or Enter) to open."""
    ROW = 34

    def __init__(self, view, entries):
        super().__init__(view, highlightthickness=1)
        self._card = False
        self.view = view
        self.all = list(entries)
        self.shown = list(entries)
        self.sel = 0
        self.var = tk.StringVar()
        self.entry = tk.Entry(self, textvariable=self.var, font=("Segoe UI", 11))
        self.entry.pack(fill="x", padx=8, pady=(8, 4))
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0)
        self.canvas._own_bg = True
        self.sb = tk.Scrollbar(self, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y", pady=(0, 8))
        self.canvas.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=(0, 8))
        self.pal = dict(PALETTES["dark"])
        self.font = tkfont.Font(family="Segoe UI", size=10)
        self.canvas.recolor = self.recolor
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<Motion>", self._motion)
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.canvas.bind("<Button-4>", lambda e: self.canvas.yview_scroll(-1, "units"))
        self.canvas.bind("<Button-5>", lambda e: self.canvas.yview_scroll(1, "units"))
        self.var.trace_add("write", lambda *_: self.refilter())
        self.entry.bind("<Return>", lambda e: self.open_selected())
        self.entry.bind("<Escape>", lambda e: self.view.close_picker())
        self.entry.bind("<Down>", lambda e: self.move(1))
        self.entry.bind("<Up>", lambda e: self.move(-1))
        self.canvas.configure(yscrollincrement=dpi.px(self.ROW))

    def recolor(self, pal):
        self.pal = pal
        self.configure(highlightbackground=pal["border"], highlightcolor=pal["border"], bg=pal["surface"])
        self.canvas.configure(bg=pal["surface"])
        self.draw()

    def refilter(self):
        q = self.var.get().strip().lower()
        self.shown = [e for e in self.all if q in self.view.launcher.title_for(e).lower()
                      or q in e.get("desc", "").lower()] if q else list(self.all)
        self.sel = 0
        self.canvas.yview_moveto(0)
        self.draw()

    def move(self, step):
        if self.shown:
            self.sel = (self.sel + step) % len(self.shown)
            self.draw()
            row, view_h = dpi.px(self.ROW), max(1, self.canvas.winfo_height())
            top, bot = self.sel * row, (self.sel + 1) * row
            first = self.canvas.canvasy(0)
            if top < first:
                self.canvas.yview_moveto(top / max(1, len(self.shown) * row))
            elif bot > first + view_h:
                self.canvas.yview_moveto((bot - view_h) / max(1, len(self.shown) * row))
        return "break"

    def _row_at(self, y):
        i = int(self.canvas.canvasy(y) // dpi.px(self.ROW))
        return i if 0 <= i < len(self.shown) else None

    def _motion(self, e):
        i = self._row_at(e.y)
        if i is not None and i != self.sel:
            self.sel = i
            self.draw()

    def _click(self, e):
        i = self._row_at(e.y)
        if i is not None:
            self.sel = i
            self.open_selected()

    def open_selected(self):
        if self.shown:
            entry = self.shown[self.sel]
            self.view.close_picker()
            self.view.open_entry(entry)
        return "break"

    def draw(self):
        c, pal, row = self.canvas, self.pal, dpi.px(self.ROW)
        c.delete("all")
        W = max(c.winfo_width(), 1)
        launcher = self.view.launcher
        for i, entry in enumerate(self.shown):
            y = i * row
            if i == self.sel:
                c.create_rectangle(0, y, W, y + row, fill=pal["select"], outline="")
            icon = None
            try:
                ic = launcher.tool_icon(entry, dpi.px(22))
                icon = getattr(ic, "frames", [ic])[0] if ic is not None else None
            except Exception:                                # noqa: BLE001
                icon = None
            if icon is not None:
                c.create_image(dpi.px(10), y + row // 2, image=icon, anchor="w")
                c._keep = getattr(c, "_keep", [])
                if icon not in c._keep:
                    c._keep.append(icon)
            star = "★ " if launcher.is_favorite(entry) else ""
            c.create_text(dpi.px(42), y + row // 2, text=star + launcher.title_for(entry), anchor="w",
                          fill=pal["fg"], font=self.font)
        if not self.shown:
            c.create_text(dpi.px(12), dpi.px(20), text="No tool matches.", anchor="w", fill=pal["muted"], font=self.font)
        c.configure(scrollregion=(0, 0, W, max(len(self.shown) * row, 1)))


# ====================================================================== the whole view
class WorkspaceView(tk.Frame):
    """The workspace: workspace tabs on top, the desktop in the middle, the dock at the bottom."""
    SAVE_AFTER_MS = 600

    def __init__(self, root, launcher):
        super().__init__(root)
        self.launcher = launcher
        self.root = root
        self.canvas = self                       # the fade effect wants something to look at
        self.state = load_state()
        self.outline = Outline()
        self.picker = None
        self._drag = None
        self._save_job = None
        self._ready = False
        self._pending = []
        self._active = None
        self.tabs = None                          # the workspace tabs and the dock live in the taskbar (attach_bars)
        self.dock = None
        self.body = tk.Frame(self)                # the desktops sit in here, one at a time
        self.body.pack(fill="both", expand=True)
        self.spaces = [Space(self.body, s["name"], s["windows"], s.get("bg")) for s in self.state["spaces"]]
        self._bg_init = self.state.get("bg_init", False)
        if not self._bg_init:                    # the first time: the desktop starts with the menu's own background
            self._bg_init = True
            menu_bg = getattr(launcher, "custom", {}).get("background")
            if menu_bg and not any(sp.bg for sp in self.spaces) and self._still_ok(menu_bg):
                for sp in self.spaces:
                    sp.bg = menu_bg
        self.current = next((s for s in self.spaces if s.name == self.state["active"]), self.spaces[0])
        for space in self.spaces:
            self._watch_desk(space)
        self._wall_job = None
        self._click_bind = root.bind("<ButtonPress-1>", self._global_click, add="+")
        self._show_current()
        self.refresh_chips()
        self.restyle(launcher.pal)

    # ---------------------------------------------------------------- basics
    def attach_bars(self, parent):
        """(Re)build the workspace tabs and the dock inside `parent` (the launcher's taskbar). Returns (tabs, dock)."""
        for name in ("tabs", "dock"):
            old = getattr(self, name, None)
            if old is not None:
                try:
                    old.destroy()
                except tk.TclError:
                    pass
        self.tabs = ChipBar(parent, height=34, fit=True)
        self.tabs.on_click = self._space_click
        self.tabs.on_menu = self._space_menu
        self.dock = ChipBar(parent, height=34)
        self.dock.on_click = self._dock_click
        self.dock.on_menu = self._dock_menu
        self.refresh_chips()
        self.restyle(self.launcher.pal)
        return self.tabs, self.dock

    def _bars_alive(self):
        try:
            return self.tabs is not None and self.dock is not None and self.tabs.winfo_exists() and self.dock.winfo_exists()
        except tk.TclError:
            return False

    def desk_size(self):
        d = self.current.desk
        return max(d.winfo_width(), 1), max(d.winfo_height(), 1)

    def active_window(self):
        return getattr(self, "_active", None)

    def windows(self, loaded_only=True):
        return [w for s in self.spaces for w in s.wins]

    def all_tools(self):
        return [w.tool for w in self.windows() if w.tool is not None]

    def destroy(self):
        try:
            self.root.unbind("<ButtonPress-1>", self._click_bind)
        except tk.TclError:
            pass
        if self._save_job is not None:
            try:
                self.after_cancel(self._save_job)
            except tk.TclError:
                pass
        super().destroy()

    # ---------------------------------------------------------------- saving
    def snapshot(self):
        spaces = []
        for s in self.spaces:
            if s.loaded:
                wins = [{"id": w.eid, "x": w.rect[0], "y": w.rect[1], "w": w.rect[2], "h": w.rect[3],
                         "state": w.state, "prev": w.prev, "snap": w.snap} for w in s.z]
            else:
                wins = [dict(w) for w in s.data]
            spaces.append({"name": s.name, "windows": wins, "bg": s.bg})
        return {"active": self.current.name, "spaces": spaces, "bg_init": self._bg_init}

    def changed(self):
        """Something about the layout changed: save it soon (once things settle)."""
        if self._save_job is not None:
            try:
                self.after_cancel(self._save_job)
            except tk.TclError:
                pass
        try:
            self._save_job = self.after(self.SAVE_AFTER_MS, self.save_now)
        except tk.TclError:
            self._save_job = None

    def save_now(self):
        if self._save_job is not None:
            try:
                self.after_cancel(self._save_job)
            except tk.TclError:
                pass
            self._save_job = None
        try:
            save_state(self.snapshot())
        except Exception:                                    # noqa: BLE001 - saving the layout must never break anything
            log_error()

    # ---------------------------------------------------------------- the desktops
    def _show_current(self):
        for s in self.spaces:
            if s is not self.current:
                s.desk.pack_forget()
        self.current.desk.pack(fill="both", expand=True)

    def _watch_desk(self, space):
        space.desk.bind("<Configure>", lambda e, s=space: self._desk_resized(s, e), add="+")
        for w in (space.desk, space.wall, space.hint):          # right-click: desktop menu; double-click: open a tool
            w.bind("<Button-3>", lambda e: self.desktop_menu(e.x_root, e.y_root), add="+")
            w.bind("<Double-Button-1>", lambda e: self.after_idle(self.open_picker), add="+")   # after this click: _global_click closes the picker for clicks outside it

    def _desk_resized(self, space, e):
        if space is self.current:
            self._wall_soon()
        if space is not self.current or e.width < 100 or e.height < 100:
            return
        if not self._ready:
            self._ready = True
            self.after_idle(self._first_load)
        else:
            self.relayout()

    def _first_load(self):
        try:
            self.update_idletasks()
            self._load_space(self.current)
            self.relayout()
            pending, self._pending = self._pending, []
            for entry, data in pending:
                self.open_entry(entry, data)
        except tk.TclError:
            pass

    def _ensure_ready(self):
        """True once the desktop has a real size (before that, opening a window would have nothing to measure)."""
        if self._ready:
            return True
        try:
            self.update_idletasks()
            if self.body.winfo_width() >= 100 and self.body.winfo_height() >= 100:
                self._ready = True
                return True
        except tk.TclError:
            pass
        return False

    def _load_space(self, space):
        """Open the windows a workspace was saved with (the first time it is shown)."""
        if space.loaded:
            return
        space.loaded = True
        for data in space.data:
            entry = self.launcher.entry_by_id(data["id"])
            if entry is None or self.launcher.is_disabled(entry) or not self.launcher.adult_allowed(entry):
                continue
            self._make_window(space, entry, data)
        space.data = []
        for w in space.wins:
            if w.state == "min":
                w.layout(*self.desk_size())
        self._pick_active(space)
        self.refresh_chips()
        self._update_hint()

    def _pick_active(self, space):
        top = next((w for w in reversed(space.z) if w.state != "min"), None)
        if space is self.current:
            self._set_active(top)

    def relayout(self):
        dw, dh = self.desk_size()
        for w in self.current.wins:
            w.layout(dw, dh)
        self._update_hint()

    def layout_one(self, win):
        win.layout(*self.desk_size())
        win.titlebar.redraw()

    def _update_hint(self):
        for s in self.spaces:
            if s is self.current and not any(w.state != "min" for w in s.wins):
                s.hint.place(relx=0.5, rely=0.45, anchor="center")
            else:
                s.hint.place_forget()

    def switch_to(self, name):
        space = next((s for s in self.spaces if s.name == name), None)
        if space is None or space is self.current:
            return False
        self.close_picker()
        self.outline.hide()
        self.current = space
        self._show_current()
        self.update_idletasks()
        self.paint_wall(space)
        self._load_space(space)
        self.relayout()
        self._set_active(next((w for w in reversed(space.z) if w.state != "min"), None))
        self.refresh_chips()
        self.changed()
        return True

    # ---------------------------------------------------------------- opening, closing
    def open_entry(self, entry, data=None):
        """Open a tool in a new window of the current workspace (the same tool again is fine). Returns the window."""
        if not self._ensure_ready():
            self._pending.append((entry, data))                # the desktop is not on screen yet: it opens in a moment
            return None
        space = self.current
        if not space.loaded:
            self._load_space(space)
        if len(space.wins) >= MAX_WINDOWS:
            messagebox.showinfo("Workspace", "That is a lot of windows already. Close one first.", parent=self.root)
            return None
        dw, dh = self.desk_size()
        if data is None:
            x, y, w, h = cascade_rect(len(space.wins), dw, dh)
            data = {"id": entry.get("id", entry["name"]), "x": x, "y": y, "w": w, "h": h,
                    "state": "normal", "prev": "normal", "snap": None}
        win = self._make_window(space, entry, data)
        if win is None:
            return None
        win.layout(dw, dh)
        self.activate(win)
        self._update_hint()
        self.refresh_chips()
        self.changed()
        self.launcher.note_workspace_open(entry, win.tool)
        return win

    def _make_window(self, space, entry, data):
        try:
            win = Win(self, space, entry, data)
        except Exception:                                    # noqa: BLE001 - one broken tool must not break the desktop
            log_error()
            return None
        space.wins.append(win)
        space.z.append(win)
        try:
            self.launcher.setup_workspace_tool(win.tool, entry)
        except Exception:                                    # noqa: BLE001
            log_error()
        return win

    def close(self, win, ask=True):
        """Close a window. A tool with unsaved work asks first; False if the person said no."""
        tool = win.tool
        if ask and tool is not None:
            confirm = getattr(tool, "confirm_close", None)
            if confirm is not None:
                self.activate(win)
                try:
                    if not confirm():
                        return False
                except Exception:                            # noqa: BLE001
                    pass
        return self._destroy_window(win)

    def _destroy_window(self, win):
        space = win.space
        tool = win.tool
        if tool is not None:
            try:
                tool.stop_work() if hasattr(tool, "stop_work") else tool.cancel.set()
                tool.alive = False
            except AttributeError:
                pass
        if win in space.wins:
            space.wins.remove(win)
        if win in space.z:
            space.z.remove(win)
        if self.active_window() is win:
            self._active = None
        try:
            win.destroy()
        except tk.TclError:
            pass
        if space is self.current:
            self._set_active(next((w for w in reversed(space.z) if w.state != "min"), None))
        self._update_hint()
        self.refresh_chips()
        self.changed()
        return True

    def close_all(self, space=None, ask=True):
        space = space or self.current
        for win in list(space.wins):
            if not self.close(win, ask=ask):
                return False
        return True

    def confirm_all(self):
        """On quitting: every open tool with unsaved work gets asked. False if somebody said cancel."""
        for space in self.spaces:
            for win in list(space.wins):
                confirm = getattr(win.tool, "confirm_close", None)
                if confirm is None:
                    continue
                if space is not self.current:
                    self.switch_to(space.name)
                self.restore(win)
                try:
                    if not confirm():
                        return False
                except Exception:                            # noqa: BLE001
                    pass
        return True

    # ---------------------------------------------------------------- focus and stacking
    def _set_active(self, win):
        old = self.active_window()
        self._active = win
        for w in self.windows():
            if w.tool is not None:
                w.tool.workspace_active = (w is win)
        for w in {old, win}:
            if w is not None:
                try:
                    w.titlebar.redraw()
                    w.paint(self.launcher.pal)
                except tk.TclError:
                    pass
        self.refresh_dock()

    def _border_for(self, win):
        pal = self.launcher.pal
        return pal["accent"] if self.active_window() is win else pal["border"]

    def activate(self, win):
        if win is None or win.space is not self.current:
            return
        if win.state == "min":
            self.restore(win)
            return
        if win in win.space.z:
            win.space.z.remove(win)
            win.space.z.append(win)
        win.lift()
        changed_active = self.active_window() is not win
        self._set_active(win)
        if changed_active:
            self.changed()
        try:
            focus = win.focus_get()
            if focus is None or not str(focus).startswith(str(win)):
                win.content.focus_set()
        except (tk.TclError, KeyError):
            pass

    def _global_click(self, event):
        w = event.widget
        if isinstance(w, str):
            return None
        if self.picker is not None:
            inside = False
            node = w
            while node is not None:
                if node is self.picker or node is self.dock:
                    inside = True
                    break
                node = getattr(node, "master", None)
            if not inside:
                self.close_picker()
        node = w
        while node is not None:
            if isinstance(node, Win):
                if node.space is self.current and self.active_window() is not node and node.state != "min":
                    self.activate(node)
                return None
            node = getattr(node, "master", None)
        return None

    # ---------------------------------------------------------------- minimise, maximise, snap
    def minimize(self, win):
        if win.state == "min":
            return
        win.prev = "max" if win.state == "max" else "normal"
        win.state = "min"
        win.layout(*self.desk_size())
        if self.active_window() is win:
            self._set_active(next((w for w in reversed(win.space.z) if w.state != "min"), None))
        self._update_hint()
        self.refresh_chips()
        self.changed()

    def restore(self, win):
        """Bring a minimised window back (or just to the front)."""
        if win.space is not self.current:
            self.switch_to(win.space.name)
        if win.state == "min":
            win.state = "max" if win.prev == "max" else "normal"
            win.layout(*self.desk_size())
        self.activate(win)
        self._update_hint()
        self.refresh_chips()
        self.changed()

    def toggle_maximize(self, win):
        if win.state == "max":
            win.state = "normal"
        else:
            win.state, win.snap = "max", None
        self.layout_one(win)
        self.activate(win)
        self.changed()

    def snap_window(self, win, zone):
        if zone == "max":
            win.state = "max"
        else:
            win.state, win.snap = "normal", zone
        self.layout_one(win)
        self.activate(win)
        self.changed()

    def unsnap(self, win):
        win.state, win.snap = "normal", None
        self.layout_one(win)
        self.changed()

    def minimize_all(self):
        for w in list(self.current.wins):
            self.minimize(w)

    def show_all(self):
        for w in list(self.current.wins):
            if w.state == "min":
                w.state = "max" if w.prev == "max" else "normal"
                w.layout(*self.desk_size())
        self._set_active(self.current.z[-1] if self.current.z else None)
        self._update_hint()
        self.refresh_chips()
        self.changed()

    # ---------------------------------------------------------------- dragging windows (and snapping)
    def drag_start(self, win, e):
        dw, dh = self.desk_size()
        x, y, w, h = win.shown_rect(dw, dh)
        desk = self.current.desk
        px, py = e.x_root - desk.winfo_rootx(), e.y_root - desk.winfo_rooty()
        self._drag = {"win": win, "px": px, "py": py, "off": (px - x, py - y), "frac": (px - x) / max(1, w),
                      "moved": False, "zone": None, "tb_y": e.y}

    def drag_move(self, win, e):
        d = self._drag
        if not d or d["win"] is not win:
            return
        desk = self.current.desk
        dw, dh = self.desk_size()
        px, py = e.x_root - desk.winfo_rootx(), e.y_root - desk.winfo_rooty()
        if not d["moved"]:
            if abs(px - d["px"]) < 4 and abs(py - d["py"]) < 4:
                return
            d["moved"] = True
            if win.state == "max" or win.snap:                 # pulled off an edge: it gets its own size back
                win.state, win.snap = "normal", None
                w = clamp_rect(win.rect, dw, dh)[2]
                d["off"] = (int(d["frac"] * w), d["tb_y"] + dpi.px(Win.B))
        x, y = px - d["off"][0], py - d["off"][1]
        w, h = win.rect[2], win.rect[3]
        win.rect = list(clamp_rect((x, y, w, h), dw, dh))
        win.layout(dw, dh)
        zone = snap_for(px, py, dw, dh)
        if zone != d["zone"]:
            d["zone"] = zone
            if zone:
                self.outline.show(desk, snap_rect(zone, dw, dh), self.launcher.pal["accent"])
            else:
                self.outline.hide()
        win.lift()

    def drag_end(self, win, e):
        d, self._drag = self._drag, None
        self.outline.hide()
        if not d or d["win"] is not win or not d["moved"]:
            return
        if d["zone"]:
            self.snap_window(win, d["zone"])
        else:
            self.layout_one(win)
            self.changed()

    # ---------------------------------------------------------------- menus
    def window_menu(self, win, x, y):
        from toolbox_app.menu import popup, themed_menu
        m = themed_menu(self.root, self.launcher.pal)
        if win.state == "max" or win.snap:
            m.add_command(label="Restore", command=lambda: self.unsnap(win))
        else:
            m.add_command(label="Maximize", command=lambda: self.toggle_maximize(win))
        m.add_command(label="Minimize", command=lambda: self.minimize(win))
        sub = themed_menu(m, self.launcher.pal)
        for label, zone in (("Left half", "left"), ("Right half", "right"), ("Top left", "tl"), ("Top right", "tr"),
                            ("Bottom left", "bl"), ("Bottom right", "br")):
            sub.add_command(label=label, command=lambda z=zone: self.snap_window(win, z))
        m.add_cascade(label="Snap to", menu=sub)
        m.add_separator()
        m.add_command(label="Close", command=lambda: self.close(win))
        popup(m, x, y)

    def desktop_menu(self, x, y):
        from toolbox_app.menu import popup, themed_menu
        m = themed_menu(self.root, self.launcher.pal)
        m.add_command(label="Open a tool…", command=self.open_picker)
        self.wallpaper_menu(m, self.current)
        if self.current.wins:
            m.add_separator()
            m.add_command(label="Minimize all windows", command=self.minimize_all)
            m.add_command(label="Show all windows", command=self.show_all)
            m.add_command(label="Close all windows", command=lambda: self.close_all())
        popup(m, x, y)

    def _space_menu(self, key, e):
        from toolbox_app.menu import popup, themed_menu
        if key == "+":
            return
        m = themed_menu(self.root, self.launcher.pal)
        m.add_command(label="Rename…", command=lambda: self.rename_space(key))
        space = next((sp for sp in self.spaces if sp.name == key), None)
        if space is not None:
            self.wallpaper_menu(m, space)
        m.add_command(label="Move left", command=lambda: self.move_space(key, -1))
        m.add_command(label="Move right", command=lambda: self.move_space(key, 1))
        m.add_separator()
        m.add_command(label="Delete this workspace", command=lambda: self.delete_space(key),
                      state="normal" if len(self.spaces) > 1 else "disabled")
        popup(m, e.x_root, e.y_root)

    def _space_click(self, key, e):
        if key == "+":
            self.new_space_menu(e.x_root, self.tabs.winfo_rooty())
        else:
            self.switch_to(key)

    def new_space_menu(self, x, y):
        from toolbox_app.menu import popup, themed_menu
        taken = {s.name.lower() for s in self.spaces}
        m = themed_menu(self.root, self.launcher.pal)
        for name in PRESETS:
            if name.lower() not in taken:
                m.add_command(label=name, command=lambda n=name: self.add_space(n))
        if m.index("end") is not None:
            m.add_separator()
        m.add_command(label="Your own name…", command=lambda: self.add_space(None))
        popup(m, x, y)

    # ---------------------------------------------------------------- wallpapers
    @staticmethod
    def _still_ok(path):
        import os
        return bool(path) and os.path.isfile(path) and not str(path).lower().endswith((".mp4", ".m4v", ".mov", ".webm", ".mkv"))

    def _wall_soon(self):
        """Repaint the wallpaper once the desktop has stopped changing size."""
        if self._wall_job is not None:
            try:
                self.after_cancel(self._wall_job)
            except tk.TclError:
                pass
        try:
            self._wall_job = self.after(60, self.paint_wall)
        except tk.TclError:
            self._wall_job = None

    def paint_wall(self, space=None):
        self._wall_job = None
        for sp in ([space] if space is not None else [self.current]):
            try:
                w, h = sp.desk.winfo_width(), sp.desk.winfo_height()
                if not sp.bg or w < 20 or h < 20 or not self._still_ok(sp.bg):
                    sp.wall.place_forget()
                    sp.wall_key = None
                    sp.wall_photo = None
                    continue
                key = (sp.bg, w, h)
                if key != sp.wall_key:
                    photo = wall_photo(sp.bg, w, h)
                    if photo is None:
                        sp.wall.place_forget()
                        sp.wall_key = None
                        continue
                    sp.wall_photo, sp.wall_key = photo, key
                    sp.wall.configure(image=photo)
                sp.wall.place(x=0, y=0, relwidth=1, relheight=1)
                sp.wall.lower()
            except tk.TclError:
                pass

    def _release(self, path):
        """A wallpaper file nobody uses any more (not a workspace, not the menu) is deleted."""
        from toolbox_app.menu import delete_quietly
        if path and path not in used_wallpapers(self) and path != getattr(self.launcher, "custom", {}).get("background"):
            delete_quietly(path)

    def set_wallpaper(self, space, path, everywhere=False):
        """Use a picture (GIF, video: its first frame) as this workspace's wallpaper. Raises when it can't be read."""
        from toolbox_app.menu import store_background
        shown, temp = still_picture(path)
        try:
            stored = store_background(shown)
        finally:
            if temp:
                import os
                try:
                    os.remove(shown)
                except OSError:
                    pass
        targets = self.spaces if everywhere else [space]
        old = {t.bg for t in targets}
        for t in targets:
            t.bg = stored
        for t in targets:
            self.paint_wall(t)
        for o in old:
            if o != stored:
                self._release(o)
        self.changed()
        return stored

    def share_wallpaper(self, space, everywhere=True):
        """Give every workspace this workspace's wallpaper."""
        old = {t.bg for t in self.spaces}
        for t in self.spaces:
            t.bg = space.bg
            self.paint_wall(t)
        for o in old:
            self._release(o)
        self.changed()

    def remove_wallpaper(self, space):
        old, space.bg = space.bg, None
        self.paint_wall(space)
        self._release(old)
        self.changed()

    def choose_wallpaper(self, space):
        from tkinter import filedialog
        from toolbox_app.menu import IMAGE_FILETYPES
        path = filedialog.askopenfilename(parent=self.root, title=f"Wallpaper for {space.name}", filetypes=IMAGE_FILETYPES)
        if path:
            self._try_wallpaper(space, path)

    def random_wallpaper(self, space):
        from toolbox_app import pictures
        folder = self.launcher.random_folder() if hasattr(self.launcher, "random_folder") else pictures.pictures_folder()
        path = pictures.pick_random(folder) if folder else None
        if path is None:
            messagebox.showinfo("Wallpaper", "I couldn't find any pictures in the folder Surprise me picks from.", parent=self.root)
            return
        self._try_wallpaper(space, path)

    def _try_wallpaper(self, space, path):
        try:
            self.set_wallpaper(space, path)
        except Exception as e:                               # noqa: BLE001
            messagebox.showerror("Wallpaper", f"Couldn't use that file as a wallpaper:\n{e}", parent=self.root)

    def wallpaper_menu(self, parent_menu, space):
        from toolbox_app.menu import themed_menu
        sub = themed_menu(parent_menu, self.launcher.pal)
        sub.add_command(label="Choose picture…", command=lambda: self.choose_wallpaper(space))
        sub.add_command(label="\U0001F3B2 Surprise me - a random picture", command=lambda: self.random_wallpaper(space))
        sub.add_command(label="Use this wallpaper in every workspace", command=lambda: self.share_wallpaper(space),
                        state="normal" if space.bg and len(self.spaces) > 1 else "disabled")
        sub.add_command(label="Remove wallpaper", command=lambda: self.remove_wallpaper(space),
                        state="normal" if space.bg else "disabled")
        parent_menu.add_cascade(label=f"Wallpaper of \u201c{space.name}\u201d", menu=sub)

    def sync_menu_background(self):
        """Going back to the grid or list view: the menu takes the first workspace's wallpaper. The workspaces keep their
        own wallpapers (and everything else) for when you come back."""
        first = self.spaces[0].bg if self.spaces else None
        if not first or not self._still_ok(first):
            return False
        custom = self.launcher.custom
        old = custom.get("background")
        if old == first:
            return False
        custom["background"] = first
        self.launcher._bg_loaded = (None, None)
        if old and old not in used_wallpapers(self):
            from toolbox_app.menu import delete_quietly
            delete_quietly(old)
        return True

    # ---------------------------------------------------------------- workspaces
    def add_space(self, name=None):
        if len(self.spaces) >= MAX_SPACES:
            messagebox.showinfo("Workspace", "That is the most workspaces there can be.", parent=self.root)
            return None
        if name is None:
            from toolbox_app.menu import ask_name
            name = ask_name(self.root, "New workspace", "Name this workspace:", "", self.launcher.apply_theme)
            if not name:
                return None
        name = clean_name(name, [s.name for s in self.spaces])
        if not name:
            return None
        space = Space(self.body, name, [], self.current.bg)       # a new workspace starts with the wallpaper you are looking at
        self._watch_desk(space)
        space.loaded = True
        self.spaces.append(space)
        self.restyle(self.launcher.pal)                          # paint it like the others at once (never the plain default white)
        self.switch_to(name)
        self.refresh_chips()
        self.changed()
        return space

    def rename_space(self, key, new=None):
        space = next((s for s in self.spaces if s.name == key), None)
        if space is None:
            return False
        if new is None:
            from toolbox_app.menu import ask_name
            new = ask_name(self.root, "Rename workspace", "New name:", space.name, self.launcher.apply_theme)
            if not new:
                return False
        new = clean_name(new, [s.name for s in self.spaces if s is not space])
        if not new:
            return False
        space.name = new
        self.refresh_chips()
        self.changed()
        return True

    def move_space(self, key, step):
        i = next((n for n, s in enumerate(self.spaces) if s.name == key), None)
        if i is None or not 0 <= i + step < len(self.spaces):
            return False
        self.spaces[i], self.spaces[i + step] = self.spaces[i + step], self.spaces[i]
        self.refresh_chips()
        self.changed()
        return True

    def delete_space(self, key, ask=True):
        space = next((s for s in self.spaces if s.name == key), None)
        if space is None or len(self.spaces) < 2:
            return False
        if ask and (space.wins or space.data):
            if space is not self.current:
                self.switch_to(space.name)
            if not messagebox.askyesno("Delete workspace",
                                       f"Delete the workspace “{space.name}”? The tools open in it will be closed.",
                                       parent=self.root):
                return False
        if space.wins and not self.close_all(space, ask=ask):
            return False
        if space is self.current:
            other = next(s for s in self.spaces if s is not space)
            self.switch_to(other.name)
        self.spaces.remove(space)
        try:
            space.desk.destroy()
        except tk.TclError:
            pass
        self._release(space.bg)
        self.refresh_chips()
        self.changed()
        return True

    # ---------------------------------------------------------------- the picker
    def open_picker(self):
        if self.picker is not None:
            self.close_picker()
            return
        launcher = self.launcher
        entries = [e for e in launcher.ordered_tools() if not launcher.is_disabled(e) and not launcher.is_hidden(e)]
        entries.sort(key=lambda e: 0 if launcher.is_favorite(e) else 1)
        self.picker = Picker(self, entries)
        w, h = dpi.px(330), min(dpi.px(460), max(dpi.px(200), self.winfo_height() - dpi.px(110)))
        self.picker.place(x=dpi.px(8), y=max(0, self.winfo_height() - h - 4), width=w, height=h)
        self.picker.lift()
        self.launcher.apply_theme(self.picker)
        self.picker.recolor(self.launcher.pal)
        self.picker.entry.focus_set()

    def close_picker(self):
        if self.picker is not None:
            try:
                self.picker.destroy()
            except tk.TclError:
                pass
            self.picker = None

    # ---------------------------------------------------------------- the dock and workspace tabs
    def refresh_chips(self):
        if not self._bars_alive():
            return
        items = [{"key": s.name, "text": s.name, "active": s is self.current, "tab": True, "flat": True}
                 for s in self.spaces]
        items.append({"key": "+", "text": "＋", "flat": True})
        self.tabs.set_items(items)
        self.refresh_dock()

    def refresh_dock(self):
        if not self._bars_alive():
            return
        items = [{"key": "open", "text": "＋  Open tool", "flat": True, "keep": True}]
        for n, w in enumerate(self.current.wins):
            items.append({"key": n, "text": w.title, "icon": w.icon,
                          "active": self.active_window() is w and w.state != "min", "dim": w.state == "min"})
        self.dock.set_items(items)

    def _dock_click(self, key, e):
        if key == "open":
            self.open_picker()
            return
        wins = self.current.wins
        if isinstance(key, int) and 0 <= key < len(wins):
            win = wins[key]
            if win.state == "min":
                self.restore(win)
            elif self.active_window() is win:
                self.minimize(win)
            else:
                self.activate(win)

    def _dock_menu(self, key, e):
        wins = self.current.wins
        if isinstance(key, int) and 0 <= key < len(wins):
            self.window_menu(wins[key], e.x_root, e.y_root)

    # ---------------------------------------------------------------- theme and misc hooks
    def restyle(self, pal=None):
        pal = pal or self.launcher.pal
        try:
            self.configure(bg=pal["bg"])
            self.body.configure(bg=pal["bg"])
            for s in self.spaces:
                s.desk.configure(bg=pal["surface"])
                s.wall.configure(bg=pal["surface"])
                s.hint.configure(bg=pal["surface"], fg=pal["muted"])
                for w in s.wins:
                    w.paint(pal)
                    w.titlebar.recolor(pal)
            if self._bars_alive():
                self.tabs.recolor(pal)
                self.dock.recolor(pal)
            if self.picker is not None:
                self.picker.recolor(pal)
            if self.outline.visible:
                for bar in self.outline.bars:
                    bar.configure(bg=pal["accent"])
        except tk.TclError:
            pass

    def redraw(self, animate=False):
        """The menu was told to repaint (names, pictures, theme): refresh the titles and the dock."""
        for w in self.windows():
            title = self.launcher.title_for(w.entry)
            if title != w.title:
                w.title = title
                w.titlebar.redraw()
        self.refresh_chips()

    def clear_search(self):
        return None

    def clear_selection(self):
        return None

    def focus_search(self, char=None):
        return None

    def apply_killswitch(self):
        """Tools switched off by the maintainer close; single tabs switched off are greyed out."""
        for w in list(self.windows()):
            if self.launcher.is_disabled(w.entry):
                self._destroy_window(w)
            else:
                self.launcher.setup_workspace_tool(w.tool, w.entry)

    def entries_open(self):
        return [w.eid for w in self.current.wins]
