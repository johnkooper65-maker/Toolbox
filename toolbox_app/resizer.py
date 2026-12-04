"""Drag the edge of a picture, a text box or a list to make it bigger or smaller - like the edge of a Windows window.

    resizer.make_resizable(canvas, key="silly.ball", min_size=(200, 200))

There is no button: move the mouse to the right edge, the bottom edge or the corner and the pointer turns into a
resize arrow; press and drag. A picture that sits in the middle of the window grows on both sides, so the edge
follows the pointer. Double-click an edge to go back to the original size. The size is remembered.
Only the directions the layout leaves free can be dragged (a box that already fills the window's width keeps its
width and can still be made taller).

With wheel=True the picture can also be scaled with Ctrl + mouse wheel (up = bigger, down = smaller, same shape)."""
import sys
import tkinter as tk
import tkinter.font as tkfont

from toolbox_app import dpi

EDGE = 7                       # how close to the edge (real pixels, scaled on 4K screens) the pointer must be
CONFIG_KEY = "ui_sizes"
_WIN = sys.platform.startswith("win")
CURSORS = {
    "e": "size_we" if _WIN else "sb_h_double_arrow",
    "w": "size_we" if _WIN else "sb_h_double_arrow",
    "s": "size_ns" if _WIN else "sb_v_double_arrow",
    "se": "size_nw_se" if _WIN else "bottom_right_corner",
    "sw": "size_ne_sw" if _WIN else "bottom_left_corner",
}


def _stored():
    from toolbox_app.core import load_config
    data = load_config().get(CONFIG_KEY, {})
    return data if isinstance(data, dict) else {}


def remembered(key):
    """(width, height) saved for `key`, or None."""
    value = _stored().get(key)
    if isinstance(value, (list, tuple)) and len(value) == 2 and all(isinstance(v, int) and v > 0 for v in value):
        return int(value[0]), int(value[1])
    return None


def remember(key, size):
    from toolbox_app.core import save_config
    data = dict(_stored())
    data[key] = [int(size[0]), int(size[1])]
    save_config({CONFIG_KEY: data})


def forget(key):
    from toolbox_app.core import save_config
    data = dict(_stored())
    data.pop(key, None)
    save_config({CONFIG_KEY: data})


class Resizer:
    WHEEL_STEP = 1.1

    def __init__(self, widget, key=None, min_size=(120, 80), max_size=None, on_resize=None, default=None,
                 horizontal=None, vertical=None, wheel=False):
        self.w = widget
        self.key = key
        self.min = (max(40, dpi.px(min_size[0])), max(30, dpi.px(min_size[1])))
        self.max = max_size
        self.on_resize = on_resize
        self.force = {"h": horizontal, "v": vertical}            # None = decide from the layout
        self.drag = None
        self.default = default
        self._unit = None
        self.tag = f"Resizer{id(widget)}"
        widget._resizer = self
        widget.bindtags((self.tag,) + tuple(widget.bindtags()))
        for seq, fn in (("<Motion>", self._motion), ("<ButtonPress-1>", self._press), ("<B1-Motion>", self._drag),
                        ("<ButtonRelease-1>", self._release), ("<Double-Button-1>", self._reset),
                        ("<Leave>", self._leave)):
            widget.bind_class(self.tag, seq, fn)
        if wheel:
            for seq, direction in (("<Control-MouseWheel>", None), ("<Control-Button-4>", 1), ("<Control-Button-5>", -1)):
                widget.bind_class(self.tag, seq, (lambda e, d=direction: self._wheel(e, d)))
        widget.bind("<Destroy>", self._gone, add="+")
        self._cursor_set = False
        if key:
            saved = remembered(key)
            if saved:
                self.set_size(*saved, notify=False)

    # ------------------------------------------------------------ what can be dragged
    def _layout(self):
        """(horizontal ok, vertical ok, centered) from how the widget is placed in its parent."""
        h = v = True
        centered = False
        try:
            mgr = self.w.winfo_manager()
            if mgr == "pack":
                info = self.w.pack_info()
                fill, expand = str(info.get("fill", "none")), bool(int(str(info.get("expand", 0))))
                if fill in ("x", "both"):
                    h = False
                if fill in ("y", "both") and expand:
                    v = False
                if info.get("side") in ("top", "bottom") and str(info.get("anchor", "center")) == "center":
                    centered = True
            elif mgr == "grid":
                sticky = str(self.w.grid_info().get("sticky", ""))
                if "w" in sticky and "e" in sticky:
                    h = False
                if "n" in sticky and "s" in sticky:
                    v = False
            elif mgr == "place":
                pass
        except tk.TclError:
            pass
        if self.force["h"] is not None:
            h = self.force["h"]
        if self.force["v"] is not None:
            v = self.force["v"]
        return h, v, centered

    def hit(self, x, y):
        """Which edge the pointer (x, y inside the widget) is on: '', 'e', 'w', 's', 'se' or 'sw'."""
        try:
            width, height = self.w.winfo_width(), self.w.winfo_height()
        except tk.TclError:
            return ""
        margin = dpi.px(EDGE)
        h_ok, v_ok, centered = self._layout()
        east = h_ok and x >= width - margin
        west = h_ok and centered and x <= margin
        south = v_ok and y >= height - margin
        if south and east:
            return "se"
        if south and west:
            return "sw"
        if east:
            return "e"
        if west:
            return "w"
        if south:
            return "s"
        return ""

    # ------------------------------------------------------------ the mouse
    def _set_cursor(self, edge):
        try:
            if edge:
                self.w.configure(cursor=CURSORS[edge])
                self._cursor_set = True
            elif self._cursor_set:
                self.w.configure(cursor=getattr(self.w, "_resizer_cursor", ""))
                self._cursor_set = False
        except tk.TclError:
            pass

    def _motion(self, e):
        if self.drag is None:
            self._set_cursor(self.hit(e.x, e.y))

    def _leave(self, e):
        if self.drag is None:
            self._set_cursor("")

    def _press(self, e):
        edge = self.hit(e.x, e.y)
        if not edge:
            return None
        self.w.update_idletasks()
        h_ok, v_ok, centered = self._layout()
        self.drag = {"edge": edge, "x": e.x_root, "y": e.y_root, "w": self.w.winfo_width(), "h": self.w.winfo_height(),
                     "centered": centered}
        try:
            self.w.grab_set()
        except tk.TclError:
            pass
        return "break"                                           # the picture's own click handling must not start

    def _drag(self, e):
        d = self.drag
        if d is None:
            return None
        dx, dy = e.x_root - d["x"], e.y_root - d["y"]
        width, height = d["w"], d["h"]
        edge = d["edge"]
        if "e" in edge:
            width += dx * (2 if d["centered"] else 1)
        if "w" in edge:
            width -= dx * 2
        if "s" in edge:
            height += dy
        self.set_size(width, height)
        return "break"

    def _release(self, e):
        d, self.drag = self.drag, None
        if d is None:
            return None
        try:
            self.w.grab_release()
        except tk.TclError:
            pass
        if self.key:
            size = self.size()
            if size:
                remember(self.key, size)
        self._set_cursor(self.hit(e.x, e.y))
        return "break"

    def _reset(self, e):
        edge = self.hit(e.x, e.y)
        if not edge:
            return None
        self.reset()
        return "break"

    def _wheel(self, e, direction=None):
        """Ctrl + wheel over the picture: scale it, keeping its shape (a direction of None means "read e.delta")."""
        if direction is None:
            direction = 1 if getattr(e, "delta", 0) > 0 else -1
        size = self.size()
        if not size or self.drag is not None:
            return "break"
        k = self.WHEEL_STEP if direction > 0 else 1 / self.WHEEL_STEP
        width, height = size
        new_w, new_h = int(round(width * k)), int(round(height * k))
        if new_w == width and new_h == height:
            new_w, new_h = width + direction, height + direction
        self.set_size(new_w, new_h)
        if self.key:
            now = self.size()
            if now:
                remember(self.key, now)
        return "break"

    def _gone(self, e):
        if e.widget is self.w:
            try:
                self.w.grab_release()
            except tk.TclError:
                pass

    # ------------------------------------------------------------ sizes
    def _units(self):
        """(pixels per unit across, pixels per unit down) for widgets measured in characters / rows."""
        cls = self.w.winfo_class()
        if cls in ("Text", "Listbox", "Entry", "Spinbox"):
            try:
                font = tkfont.Font(root=self.w, font=self.w.cget("font"))
                return max(1, font.measure("0")), max(1, font.metrics("linespace")), "chars"
            except tk.TclError:
                return 8, 16, "chars"
        if cls == "Treeview":
            try:
                from tkinter import ttk
                row = ttk.Style(self.w).lookup("Treeview", "rowheight") or 24
                return 1, max(8, int(row)), "rows"
            except tk.TclError:
                return 1, 24, "rows"
        return 1, 1, "px"

    def _int(self, option):
        try:
            return int(float(str(self.w.cget(option))))
        except (tk.TclError, ValueError):
            return 0

    def size(self):
        try:
            return self.w.winfo_width(), self.w.winfo_height()
        except tk.TclError:
            return None

    def _limit(self, width, height):
        width, height = max(self.min[0], width), max(self.min[1], height)
        try:
            top = self.w.winfo_toplevel()
            max_w = self.max[0] if self.max else max(self.min[0], top.winfo_width() - dpi.px(24))
            max_h = self.max[1] if self.max else max(self.min[1], top.winfo_screenheight())
        except tk.TclError:
            max_w, max_h = (self.max or (4000, 4000))
        return min(width, max_w), min(height, max_h)

    def set_size(self, width, height, notify=True):
        """Make the widget `width` x `height` pixels (within the limits)."""
        width, height = self._limit(int(width), int(height))
        h_ok, v_ok, _centered = self._layout() if self.w.winfo_ismapped() else (True, True, False)
        cw, ch, kind = self._units()
        try:
            if kind == "px":
                border = 2 * (self._int("highlightthickness") + self._int("borderwidth"))     # the box's size counts them
                opts = {}
                if h_ok:
                    opts["width"] = max(1, width - border)
                if v_ok:
                    opts["height"] = max(1, height - border)
                self.w.configure(**opts)
            elif kind == "chars":
                opts = {}
                if h_ok:
                    opts["width"] = max(4, width // cw)
                if v_ok:
                    opts["height"] = max(2, height // ch)
                self.w.configure(**opts)
            else:                                                  # a table: rows
                if v_ok:
                    self.w.configure(height=max(2, height // ch))
        except tk.TclError:
            return False
        if notify and self.on_resize:
            try:
                self.w.update_idletasks()
                self.on_resize(width, height)
            except tk.TclError:
                pass
        return True

    def reset(self):
        if self.key:
            forget(self.key)
        if self.default:
            self.set_size(*self.default)


def make_resizable(widget, key=None, min_size=(120, 80), max_size=None, on_resize=None, default=None,
                   horizontal=None, vertical=None, wheel=False):
    """Let the person drag the edges of `widget` (see the module text). Returns the Resizer.
    `default` = (width, height) the double-click goes back to; `on_resize(w, h)` is called while dragging."""
    if getattr(widget, "_resizer", None) is not None:
        return widget._resizer
    if default is None:
        try:
            widget.update_idletasks()
            default = (widget.winfo_reqwidth(), widget.winfo_reqheight())
        except tk.TclError:
            default = None
    return Resizer(widget, key=key, min_size=min_size, max_size=max_size, on_resize=on_resize, default=default,
                   horizontal=horizontal, vertical=vertical, wheel=wheel)
