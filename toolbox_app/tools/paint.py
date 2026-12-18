"""Paint: draw and edit pictures like Windows Paint, but with layers and transparent backgrounds.
The real work is in toolbox_app/paint_engine.py; this file is the window."""
import io
import math
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageTk

from toolbox_app import paint_engine as pe
from toolbox_app import codeview, paint_icons
from toolbox_app.paint_anim import AnimationTab
from toolbox_app.paint_extend import ExtendTab
from toolbox_app.paint_sprites import SpriteTab
from toolbox_app import dpi, theme
from toolbox_app.core import BaseTool, load_config, log_error, save_config
from toolbox_app.tools.pdfeditor import ask_form

SETTINGS_KEY = "paint"
PAD = 24                                   # space around the picture in the view
ZOOMS = [5, 10, 12.5, 25, 33, 50, 66, 100, 150, 200, 300, 400, 600, 800, 1200, 1600, 3200]
TRANSPARENT = (0, 0, 0, 0)
BASIC = ["#000000", "#7f7f7f", "#880015", "#ed1c24", "#ff7f27", "#fff200", "#22b14c", "#00a2e8", "#3f48cc", "#a349a4"]
LIGHT = ["#ffffff", "#c3c3c3", "#b97a57", "#ffaec9", "#ffc90e", "#efe4b0", "#b5e61d", "#99d9ea", "#7092be", "#c8bfe7"]
SW = 16                                    # swatch size in the palette
COLS = 11

# id, label, hint
TOOLS = [
    ("pencil", "Pencil", "Draw hard, pixel-sharp lines. Left button = main colour, right button = second colour. Shift = straight line from the last point."),
    ("brush", "Brush", "Paint with a round brush (soft or hard). Left button = main colour, right button = second colour. Shift = straight line from the last point."),
    ("eraser", "Eraser", "Rub out to transparent - no background colour needed. Opacity decides how much is removed."),
    ("fill", "Fill", "Click an area to fill it. Tolerance = how different the colours may be. Fill with the transparent swatch to make an area see-through."),
    ("picker", "Picker", "Click to pick up a colour from the picture. Left button = main colour, right button = second colour."),
    ("text", "Text", "Click where the text should start. It goes on its own layer, so you can move it with the Move tool."),
    ("line", "Line", "Drag to draw a straight line. Hold Shift for 45-degree angles."),
    ("rect", "Rectangle", "Drag to draw a rectangle. Hold Shift for a square. Outline = main colour, fill = second colour."),
    ("rounded", "Rounded box", "Drag to draw a rectangle with round corners. Hold Shift for a square."),
    ("ellipse", "Oval", "Drag to draw an oval. Hold Shift for a circle."),
    ("select", "Select box", "Drag a rectangle to select. Shift = add to the selection, Ctrl = take away. Click to deselect."),
    ("oval", "Select oval", "Drag an oval to select. Shift = add, Ctrl = take away."),
    ("lasso", "Lasso", "Draw around what you want to select. Shift = add, Ctrl = take away."),
    ("wand", "Magic wand", "Click to select an area of similar colour. Shift = add, Ctrl = take away."),
    ("move", "Move", "Drag to move the selected pixels - or the whole layer when nothing is selected."),
    ("zoom", "Zoom", "Click to zoom in, right-click to zoom out. (Ctrl + mouse wheel also zooms.)"),
    ("pan", "Hand", "Drag to scroll around the picture. (Holding Space or the middle mouse button does this with any tool.)"),
]
HINTS = {t[0]: t[2] for t in TOOLS}
KEYS = {"p": "pencil", "b": "brush", "e": "eraser", "g": "fill", "i": "picker", "t": "text", "l": "line", "r": "rect",
        "o": "ellipse", "m": "select", "w": "wand", "v": "move", "z": "zoom", "h": "pan"}
PAINT_TOOLS = {"pencil", "brush", "eraser", "fill", "text", "line", "rect", "rounded", "ellipse", "move"}
SIZE_TOOLS = {"pencil", "brush", "eraser", "line", "rect", "rounded", "ellipse"}
DEFAULT_SIZES = {"pencil": 1, "brush": 10, "eraser": 20, "line": 3, "rect": 3, "rounded": 3, "ellipse": 3}
SHAPES = {"line", "rect", "rounded", "ellipse"}
SELECTORS = {"select", "oval", "lasso", "wand"}
FILL_MODES = ["Outline", "Filled", "Outline + fill"]
SEL_MODES = [("New", "replace"), ("Add", "add"), ("Subtract", "subtract"), ("Intersect", "intersect")]
ANCHORS = [("Top left", "tl"), ("Top", "tc"), ("Top right", "tr"), ("Left", "cl"), ("Centre", "c"), ("Right", "cr"),
           ("Bottom left", "bl"), ("Bottom", "bc"), ("Bottom right", "br")]
PIXEL_MAX = 64                              # pixel art mode is made for pictures up to 64 x 64
PIXEL_MIN_ZOOM = 8.0                        # the pixel grid needs at least this zoom to be drawn
LOCK_DEFAULT = "Shift"
ICON_PX = 26                                # size of the pictures on the tool buttons
TOOL_COLUMNS = 4
CURSORS = {"pencil": "pencil", "brush": "crosshair", "eraser": "crosshair", "fill": "crosshair", "picker": "crosshair",
           "text": "xterm", "move": "fleur", "pan": "hand2", "zoom": "crosshair"}


class _PaintCanvas(tk.Canvas):
    """The drawing area; follows the theme and swallows the mouse wheel (the tool handles it)."""
    _own_bg = True

    def __init__(self, parent, tool, **kw):
        super().__init__(parent, **kw)
        self.tool = tool

    def recolor(self, pal):
        self.configure(bg=theme.mix(pal["bg"], pal["fg"], 0.10))

    def scroll_by(self, n):
        return True


class _SmallCanvas(tk.Canvas):
    _own_bg = True

    def __init__(self, parent, tool, draw, **kw):
        super().__init__(parent, **kw)
        self.tool, self._draw = tool, draw

    def recolor(self, pal):
        self.configure(bg=pal["bg"])
        self._draw()


class _Tip:
    """A small themed hint that shows when the mouse rests on a widget."""

    def __init__(self, widget, get_text, get_pal, delay=450):
        self.widget, self.get_text, self.get_pal, self.delay = widget, get_text, get_pal, delay
        self.job, self.win = None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _enter(self, _e=None):
        self._hide()
        self.job = self.widget.after(self.delay, self._show)

    def _show(self):
        self.job = None
        try:
            if not self.widget.winfo_exists():
                return
            pal = self.get_pal()
            self.win = tk.Toplevel(self.widget)
            self.win.wm_overrideredirect(True)
            tk.Label(self.win, text=self.get_text(), bg=pal["surface"], fg=pal["fg"], padx=7, pady=3,
                     highlightthickness=1, highlightbackground=pal["border"], font=("Segoe UI", 9)).pack()
            self.win.update_idletasks()
            x = self.widget.winfo_rootx() + self.widget.winfo_width() // 2 - self.win.winfo_reqwidth() // 2
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
            self.win.geometry(f"+{max(0, x)}+{y}")
        except tk.TclError:
            self.win = None

    def _hide(self, _e=None):
        if self.job is not None:
            try:
                self.widget.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None


def _norm_key(keysym):
    """Left / right versions of Shift, Ctrl and Alt count as one key."""
    for base in ("Shift", "Control", "Alt"):
        if keysym.startswith(base + "_"):
            return base
    return keysym


# ---------------------------------------------------------------------------------------------- system clipboard
def _clip_seq():
    """A number that changes whenever anything is copied (Windows only; None elsewhere)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        return int(ctypes.windll.user32.GetClipboardSequenceNumber())
    except Exception:                        # noqa: BLE001
        return None


def _clip_set_image(img, hwnd=None):
    """Put a picture on the Windows clipboard (as a bitmap and as PNG so transparency survives).
    Returns the clipboard sequence number on success, else None."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        user32.SetClipboardData.restype = wintypes.HANDLE
        user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
        png = io.BytesIO()
        img.save(png, "PNG")
        flat = Image.new("RGB", img.size, (255, 255, 255))
        flat.paste(img, (0, 0), img)
        bmp = io.BytesIO()
        flat.save(bmp, "BMP")
        dib = bmp.getvalue()[14:]

        def put(fmt, data):
            handle = kernel32.GlobalAlloc(0x0042, len(data))
            ptr = kernel32.GlobalLock(handle)
            ctypes.memmove(ptr, data, len(data))
            kernel32.GlobalUnlock(handle)
            user32.SetClipboardData(fmt, handle)
        owner = wintypes.HWND(hwnd) if hwnd else user32.GetForegroundWindow()
        if not user32.OpenClipboard(owner):
            return None
        try:
            user32.EmptyClipboard()
            put(8, dib)                                                  # CF_DIB
            put(user32.RegisterClipboardFormatW("PNG"), png.getvalue())
        finally:
            user32.CloseClipboard()
        return int(user32.GetClipboardSequenceNumber())
    except Exception:                        # noqa: BLE001 - copying must never crash the tool
        log_error()
        return None


def _clip_get_image():
    """A picture from the system clipboard (or the first picture file that was copied), else None."""
    try:
        from PIL import ImageGrab
        got = ImageGrab.grabclipboard()
    except Exception:                        # noqa: BLE001 - no clipboard support here
        return None
    if isinstance(got, Image.Image):
        return got.convert("RGBA")
    if isinstance(got, (list, tuple)):
        for name in got:
            try:
                with Image.open(name) as im:
                    return im.convert("RGBA")
            except Exception:                # noqa: BLE001
                continue
    return None


class PaintTool(BaseTool):
    TITLE = "Paint"
    TABS = [("paint", "Paint"), ("sprites", "Sprite sheet"), ("anim", "Animation"), ("extend", "Extend canvas")]
    _CLIP = {"image": None, "seq": None}           # the copied pixels are shared by every Paint window / picture

    @property
    def clip_image(self):
        return PaintTool._CLIP["image"]

    @clip_image.setter
    def clip_image(self, value):
        PaintTool._CLIP["image"] = value

    @property
    def clip_seq(self):
        return PaintTool._CLIP["seq"]

    @clip_seq.setter
    def clip_seq(self, value):
        PaintTool._CLIP["seq"] = value

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.pal = theme.PALETTES["light"]
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.doc = pe.PaintDocument(1024, 700)
        self.projects = [{"doc": self.doc, "zoom": None, "sx": 0.0, "sy": 0.0}]     # every open picture ("project")
        self.cur = 0
        self.primary, self.secondary = (0, 0, 0, 255), (255, 255, 255, 255)
        self.custom = [c for c in self.cfg.get("custom", []) if isinstance(c, str)][:COLS]
        self.tool = tk.StringVar(value="brush")
        self.sizes = dict(DEFAULT_SIZES)
        self.sizes.update({k: v for k, v in self.cfg.get("sizes", {}).items() if k in DEFAULT_SIZES and isinstance(v, int)})
        self.size_var, self.hard_var, self.opac_var = tk.IntVar(value=10), tk.IntVar(value=100), tk.IntVar(value=100)
        self.aa_var, self.fill_var = tk.BooleanVar(value=True), tk.StringVar(value=FILL_MODES[0])
        self.tol_var, self.all_var = tk.IntVar(value=15), tk.BooleanVar(value=False)
        self.contig_var, self.grow_var = tk.BooleanVar(value=True), tk.IntVar(value=0)
        self.selmode_var = tk.StringVar(value=SEL_MODES[0][0])
        self.grid_var = tk.BooleanVar(value=bool(self.cfg.get("grid", False)))
        self.ref = None                                   # the reference picture (not part of the drawing), see paint_engine.Reference
        self.ref_show_var = tk.BooleanVar(value=True)
        self.ref_edit_var = tk.BooleanVar(value=False)    # on: dragging moves the reference and the wheel resizes it
        self.ref_above_var = tk.BooleanVar(value=bool(self.cfg.get("ref_above", True)))
        try:
            self.ref_opacity_var = tk.IntVar(value=max(5, min(100, int(self.cfg.get("ref_opacity", 40)))))
        except (TypeError, ValueError):
            self.ref_opacity_var = tk.IntVar(value=40)
        self.pixel_var = tk.BooleanVar(value=False)       # pixel art mode (always starts switched off)
        self.lock_key = _norm_key(str(self.cfg.get("pixel_lock", LOCK_DEFAULT) or LOCK_DEFAULT))
        self._keys_down = {}                              # keys held right now (for the straight-line key)
        self._key_again = set()
        self._lock = None                                 # the axis lock of the stroke being drawn
        self._saved_grid = None
        self._pixel_ok_size = None                        # a big picture the person already said "go on" for
        self._pixel_size_seen = None
        self._tool_icons = {}
        self._tips = []
        self.zoom, self.sx, self.sy = 1.0, 0.0, 0.0
        self.photo = None
        self.op = None                     # what the mouse is doing right now
        self.last_pt = None
        self.pan_from = None
        self.space = False
        self._draw_job = None
        self._key_ids = []
        self._thumbs = {}
        self._slider_undo = False
        self._updating = False
        self._view_after = None
        self._build()
        self._bind_keys()
        self.set_tool("brush", say=False)
        self.after(60, self.fit)
        self.after(120, self.update_title)
        self.changed()

    # ------------------------------------------------------------------ building the window
    def _menubutton(self, parent, text):
        mb = tk.Menubutton(parent, text=text, relief="flat", padx=10, pady=3, cursor="hand2")
        menu = tk.Menu(mb, tearoff=0)
        mb.configure(menu=menu)
        mb.pack(side="left", padx=(0, 4))
        self._menubuttons.append(mb)
        self._menus.append(menu)
        return menu

    def _build(self):
        self.mode_nb = ttk.Notebook(self.body)
        self.mode_nb.pack(fill="both", expand=True)
        self.paint_frame = b = tk.Frame(self.mode_nb)
        self.mode_nb.add(b, text="  Paint  ")
        self.sprites = SpriteTab(self.mode_nb, self)
        self.mode_nb.add(self.sprites, text="  Sprite sheet  ")
        self.animation = AnimationTab(self.mode_nb, self)
        self.mode_nb.add(self.animation, text="  Animation  ")
        self.extend = ExtendTab(self.mode_nb, self)
        self.mode_nb.add(self.extend, text="  Extend canvas  ")
        self.register_tabs(self.mode_nb, [("paint", b), ("sprites", self.sprites), ("anim", self.animation), ("extend", self.extend)])
        self._menubuttons, self._menus = [], []
        bar = tk.Frame(b)
        bar.pack(fill="x", padx=10, pady=(8, 0))
        self.file_menu = self._menubutton(bar, "File  ▾")
        self.edit_menu = self._menubutton(bar, "Edit  ▾")
        self.image_menu = self._menubutton(bar, "Image  ▾")
        self.layer_menu = self._menubutton(bar, "Layer  ▾")
        self.fx_menu = self._menubutton(bar, "Effects  ▾")
        self.ref_menu = self._menubutton(bar, "Reference  ▾")
        tk.Frame(bar, width=8).pack(side="left")
        self.save_btn = tk.Button(bar, text="Save", width=6, font=("Segoe UI", 10, "bold"), command=self.save)
        self.undo_btn = tk.Button(bar, text="Undo", width=6, command=self.undo)
        self.redo_btn = tk.Button(bar, text="Redo", width=6, command=self.redo)
        for w in (self.save_btn, self.undo_btn, self.redo_btn):
            w.pack(side="left", padx=(0, 4))
        tk.Checkbutton(bar, text="Pixel grid", variable=self.grid_var, command=self._grid_changed).pack(side="left", padx=(8, 0))
        self._fill_menus()

        # options of the chosen tool
        self.opt = tk.Frame(b)
        self.opt.pack(fill="x", padx=10, pady=(8, 0))
        self._build_options()

        self.tabbar = tk.Frame(b)
        self.tabbar.pack(fill="x", padx=10, pady=(8, 0))
        main = tk.Frame(b)
        main.pack(fill="both", expand=True, padx=10, pady=(8, 0))
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)
        # left: tools + colours
        left = tk.Frame(main)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        self.tool_buttons = {}
        grid = tk.Frame(left)
        grid.pack(anchor="n")
        keys_of = {tool: key.upper() for key, tool in KEYS.items()}
        for i, (tid, label, _h) in enumerate(TOOLS):
            btn = tk.Button(grid, text="", width=dpi.px(ICON_PX + 8), height=dpi.px(ICON_PX + 6), compound="center", padx=0, pady=0,
                            command=lambda t=tid: self.set_tool(t))
            btn.grid(row=i // TOOL_COLUMNS, column=i % TOOL_COLUMNS, padx=1, pady=1, sticky="we")
            self.tool_buttons[tid] = btn
            btn.configure(width=dpi.px(ICON_PX + 8), height=dpi.px(ICON_PX + 6))
            self._tips.append(_Tip(btn, lambda t=tid, l=label, k=keys_of.get(tid): f"{l}" + (f"   ({k})" if k else ""),
                                   lambda: self.pal))
        self.tool_name = tk.Label(left, text="", anchor="w", font=("Segoe UI", 9, "bold"))
        self.tool_name.pack(fill="x", pady=(4, 0))
        self.pixel_check = tk.Checkbutton(left, text="Pixel art mode", variable=self.pixel_var, command=self._pixel_toggled,
                                          font=("Segoe UI", 9, "bold"), anchor="w")
        self.pixel_check.pack(fill="x")
        self._tips.append(_Tip(self.pixel_check, lambda: "Paints exactly one pixel at a time, with the pixel grid on "
                               "(for pictures up to 64 x 64)", lambda: self.pal))
        tk.Label(left, text="Colours", anchor="w", font=("Segoe UI", 9, "bold")).pack(fill="x", pady=(10, 2))
        self.colorbox = _SmallCanvas(left, self, self._draw_colors, width=dpi.px(COLS * SW), height=dpi.px(50), highlightthickness=0, bd=0)
        self.colorbox.pack(anchor="w")
        self.colorbox.bind("<Button-1>", self._colorbox_click)
        self.palette = _SmallCanvas(left, self, self._draw_palette, width=dpi.px(COLS * SW), height=dpi.px(3 * SW + 4), highlightthickness=0, bd=0)
        self.palette.pack(anchor="w", pady=(4, 0))
        self.palette.bind("<Button-1>", lambda e: self._palette_click(e, 1))
        self.palette.bind("<Button-3>", lambda e: self._palette_click(e, 3))
        tk.Label(left, text="Left click = main colour\nRight click = second colour", anchor="w", justify="left",
                 fg="#666666", font=("Segoe UI", 8)).pack(fill="x", pady=(4, 0))

        # centre: the picture
        centre = tk.Frame(main)
        centre.grid(row=0, column=1, sticky="nsew")
        centre.rowconfigure(0, weight=1)
        centre.columnconfigure(0, weight=1)
        self.canvas = _PaintCanvas(centre, self, width=300, height=360, highlightthickness=0, bd=0, cursor="crosshair")
        self.vsb = ttk.Scrollbar(centre, orient="vertical", command=self._yview)
        self.hsb = ttk.Scrollbar(centre, orient="horizontal", command=self._xview)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vsb.grid(row=0, column=1, sticky="ns")
        self.hsb.grid(row=1, column=0, sticky="we")
        zoom = tk.Frame(centre)
        zoom.grid(row=2, column=0, columnspan=2, sticky="we", pady=(6, 0))
        tk.Button(zoom, text="-", width=2, command=lambda: self.zoom_step(-1)).pack(side="left")
        self.zoom_var = tk.StringVar(value="100%")
        self.zoom_box = ttk.Combobox(zoom, textvariable=self.zoom_var, width=7, values=[f"{z:g}%" for z in ZOOMS])
        self.zoom_box.pack(side="left", padx=3)
        self.zoom_box.bind("<<ComboboxSelected>>", self._zoom_picked)
        self.zoom_box.bind("<Return>", self._zoom_picked)
        tk.Button(zoom, text="+", width=2, command=lambda: self.zoom_step(1)).pack(side="left")
        tk.Button(zoom, text="Fit", width=3, command=self.fit).pack(side="left", padx=(6, 0))
        tk.Button(zoom, text="100%", width=4, command=lambda: self.set_zoom(1.0)).pack(side="left", padx=(4, 0))
        self._view_item = self.canvas.create_image(0, 0, anchor="nw")
        self._cursor_item = self.canvas.create_oval(0, 0, 0, 0, outline="#ffffff", state="hidden")
        self._cursor_item2 = self.canvas.create_oval(0, 0, 0, 0, outline="#000000", state="hidden")
        self._pix_item = self.canvas.create_rectangle(0, 0, 0, 0, outline="#ffffff", width=2, state="hidden")
        self._pix_item2 = self.canvas.create_rectangle(0, 0, 0, 0, outline="#000000", width=1, state="hidden")
        c = self.canvas
        c.bind("<ButtonPress-1>", lambda e: self._press(e, 1))
        c.bind("<ButtonPress-3>", lambda e: self._press(e, 3))
        c.bind("<ButtonPress-2>", lambda e: self._press(e, 2))
        c.bind("<B1-Motion>", self._motion)
        c.bind("<B3-Motion>", self._motion)
        c.bind("<B2-Motion>", self._motion)
        c.bind("<ButtonRelease-1>", self._release)
        c.bind("<ButtonRelease-3>", self._release)
        c.bind("<ButtonRelease-2>", self._release)
        c.bind("<Motion>", self._hover)
        c.bind("<Leave>", self._leave)
        c.bind("<Configure>", lambda e: self.refresh())
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>", "<Control-MouseWheel>", "<Shift-MouseWheel>",
                    "<Control-Button-4>", "<Control-Button-5>", "<Shift-Button-4>", "<Shift-Button-5>"):
            c.bind(seq, self._wheel)

        # right: layers
        right = tk.Frame(main, width=196)
        right.grid(row=0, column=2, sticky="ns", padx=(8, 0))
        right.grid_propagate(False)
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        tk.Label(right, text="Layers", anchor="w", font=("Segoe UI", 10, "bold")).grid(row=0, column=0, columnspan=2, sticky="we")
        self.lcanvas = _SmallCanvas(right, self, lambda: None, highlightthickness=0, bd=0, width=160)
        self.lsb = ttk.Scrollbar(right, orient="vertical", command=self.lcanvas.yview)
        self.lcanvas.configure(yscrollcommand=self.lsb.set)
        self.lcanvas.grid(row=1, column=0, sticky="nsew")
        self.lsb.grid(row=1, column=1, sticky="ns")
        self.rows_frame = tk.Frame(self.lcanvas)
        self._rows_win = self.lcanvas.create_window(0, 0, window=self.rows_frame, anchor="nw")
        self.rows_frame.bind("<Configure>", lambda e: self.lcanvas.configure(scrollregion=self.lcanvas.bbox("all")))
        self.lcanvas.bind("<Configure>", lambda e: self.lcanvas.itemconfigure(self._rows_win, width=e.width))
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.lcanvas.bind(seq, self._layers_wheel)
        lb = tk.Frame(right)
        lb.grid(row=2, column=0, columnspan=2, sticky="we", pady=(6, 0))
        for i, (text, cmd) in enumerate((("+ New", self.layer_new), ("Copy", self.layer_duplicate), ("Delete", self.layer_delete),
                                         ("▲ Up", lambda: self.layer_move(1)), ("▼ Down", lambda: self.layer_move(-1)),
                                         ("Merge", self.layer_merge))):
            tk.Button(lb, text=text, command=cmd).grid(row=i // 3, column=i % 3, sticky="we", padx=1, pady=1)
        for c in range(3):
            lb.columnconfigure(c, weight=1, uniform="lb")
        props = tk.Frame(right)
        props.grid(row=3, column=0, columnspan=2, sticky="we", pady=(6, 0))
        tk.Label(props, text="Opacity", anchor="w").grid(row=0, column=0, sticky="w")
        self.lop_var = tk.IntVar(value=100)
        self.lop_scale = tk.Scale(props, from_=0, to=100, orient="horizontal", variable=self.lop_var, showvalue=False,
                                  command=self._layer_opacity, length=110)
        self.lop_scale.grid(row=0, column=1, sticky="we", padx=4)
        self.lop_scale.bind("<ButtonPress-1>", lambda e: self._slider_start())
        self.lop_scale.bind("<ButtonRelease-1>", lambda e: self._slider_end())
        self.lop_label = tk.Label(props, text="100%", width=5, anchor="e")
        self.lop_label.grid(row=0, column=2)
        tk.Label(props, text="Blend", anchor="w").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.blend_var = tk.StringVar(value="Normal")
        self.blend_box = ttk.Combobox(props, textvariable=self.blend_var, state="readonly", width=12,
                                      values=[label for _k, label in pe.BLENDS])
        self.blend_box.grid(row=1, column=1, columnspan=2, sticky="we", padx=4, pady=(4, 0))
        self.blend_box.bind("<<ComboboxSelected>>", self._layer_blend)
        props.columnconfigure(1, weight=1)

        # status bar
        st = tk.Frame(b)
        st.pack(fill="x", padx=10, pady=(6, 8))
        self.status = tk.Label(st, anchor="w", justify="left", fg="#555555", wraplength=620)
        self.status.pack(side="left", fill="x", expand=True)
        self.info = tk.Label(st, anchor="e", fg="#555555")
        self.info.pack(side="right")
        self.codes_btn = tk.Button(st, text="\u25a6 Read codes", command=self.read_codes, relief="groove")
        self.codes_btn.pack(side="right", padx=(0, 8))
        st.bind("<Configure>", lambda e: self.status.configure(wraplength=max(200, e.width - 260)))

    def _build_options(self):
        o = self.opt
        self.g = {}

        def group(name):
            f = tk.Frame(o)
            self.g[name] = f
            return f

        f = group("size")
        self.size_label = tk.Label(f, text="Size:")
        self.size_label.pack(side="left")
        tk.Spinbox(f, from_=1, to=500, width=4, textvariable=self.size_var).pack(side="left", padx=(4, 10))
        f = group("hard")
        tk.Label(f, text="Hardness:").pack(side="left")
        tk.Scale(f, from_=0, to=100, orient="horizontal", variable=self.hard_var, showvalue=True, length=100).pack(side="left", padx=(4, 10))
        f = group("opac")
        tk.Label(f, text="Opacity:").pack(side="left")
        tk.Scale(f, from_=1, to=100, orient="horizontal", variable=self.opac_var, showvalue=True, length=100).pack(side="left", padx=(4, 10))
        f = group("aa")
        tk.Checkbutton(f, text="Smooth edges", variable=self.aa_var).pack(side="left", padx=(0, 10))
        f = group("fillmode")
        tk.Label(f, text="Shape:").pack(side="left")
        ttk.Combobox(f, textvariable=self.fill_var, values=FILL_MODES, state="readonly", width=13).pack(side="left", padx=(4, 10))
        f = group("tol")
        tk.Label(f, text="Tolerance:").pack(side="left")
        tk.Scale(f, from_=0, to=100, orient="horizontal", variable=self.tol_var, showvalue=True, length=100).pack(side="left", padx=(4, 10))
        f = group("all")
        tk.Checkbutton(f, text="All layers", variable=self.all_var).pack(side="left", padx=(0, 10))
        f = group("contig")
        tk.Checkbutton(f, text="Touching only", variable=self.contig_var).pack(side="left", padx=(0, 10))
        f = group("grow")
        tk.Label(f, text="Grow:").pack(side="left")
        tk.Spinbox(f, from_=0, to=20, width=3, textvariable=self.grow_var).pack(side="left", padx=(4, 10))
        f = group("selmode")
        tk.Label(f, text="Selection:").pack(side="left")
        ttk.Combobox(f, textvariable=self.selmode_var, values=[n for n, _ in SEL_MODES], state="readonly", width=10).pack(side="left", padx=(4, 10))
        self.size_var.trace_add("write", lambda *a: self._size_changed())

    def _fill_menus(self):
        f = self.file_menu
        f.add_command(label="New...        Ctrl+N", command=self.new_dialog)
        f.add_command(label="Open...       Ctrl+O", command=self.open_dialog)
        f.add_command(label="Close this picture   Ctrl+W", command=self.close_project)
        f.add_separator()
        f.add_command(label="Save          Ctrl+S", command=self.save)
        f.add_command(label="Save as...    Ctrl+Shift+S", command=self.save_as)
        f.add_separator()
        f.add_command(label="Add a picture as a new layer...", command=self.layer_from_file)
        e = self.edit_menu
        e.add_command(label="Undo          Ctrl+Z", command=self.undo)
        e.add_command(label="Redo          Ctrl+Y", command=self.redo)
        e.add_separator()
        e.add_command(label="Cut           Ctrl+X", command=self.cut)
        e.add_command(label="Copy          Ctrl+C", command=self.copy)
        e.add_command(label="Copy merged   Ctrl+Shift+C", command=lambda: self.copy(merged=True))
        e.add_command(label="Paste         Ctrl+V", command=self.paste)
        e.add_command(label="Delete selected pixels   Del", command=self.delete_pixels)
        e.add_separator()
        self.copy_to_menu = tk.Menu(e, tearoff=0, postcommand=lambda: self._fill_send_menu(self.copy_to_menu, False))
        self.cut_to_menu = tk.Menu(e, tearoff=0, postcommand=lambda: self._fill_send_menu(self.cut_to_menu, True))
        self._menus += [self.copy_to_menu, self.cut_to_menu]
        e.add_cascade(label="Copy to another open picture", menu=self.copy_to_menu)
        e.add_cascade(label="Cut to another open picture", menu=self.cut_to_menu)
        e.add_separator()
        e.add_command(label="Select all    Ctrl+A", command=self.select_all)
        e.add_command(label="Deselect      Ctrl+D", command=self.deselect)
        e.add_command(label="Invert selection  Ctrl+I", command=self.invert_selection)
        e.add_command(label="Crop to selection", command=self.crop_selection)
        i = self.image_menu
        i.add_command(label="Resize picture...", command=self.resize_dialog)
        i.add_command(label="Canvas size...", command=self.canvas_dialog)
        i.add_separator()
        i.add_command(label="Flip horizontal", command=lambda: self.apply(self.doc.flip, True, True))
        i.add_command(label="Flip vertical", command=lambda: self.apply(self.doc.flip, False, True))
        i.add_command(label="Rotate 90° right", command=lambda: self.apply(self.doc.rotate90, True, refit=True))
        i.add_command(label="Rotate 90° left", command=lambda: self.apply(self.doc.rotate90, False, refit=True))
        i.add_command(label="Rotate 180°", command=lambda: self.apply(self.doc.rotate180, True))
        i.add_separator()
        i.add_command(label="Flatten (merge all layers)", command=lambda: self.apply(self.doc.flatten))
        i.add_separator()
        i.add_command(label="Pixel art: straight-line key...", command=self.choose_lock_key)
        ly = self.layer_menu
        ly.add_command(label="New layer", command=self.layer_new)
        ly.add_command(label="Duplicate layer", command=self.layer_duplicate)
        ly.add_command(label="Delete layer", command=self.layer_delete)
        ly.add_command(label="Merge down", command=self.layer_merge)
        ly.add_command(label="Clear layer", command=lambda: self.apply(self.doc.clear_layer))
        ly.add_separator()
        ly.add_command(label="Rename...", command=self.layer_rename)
        ly.add_command(label="Move up", command=lambda: self.layer_move(1))
        ly.add_command(label="Move down", command=lambda: self.layer_move(-1))
        ly.add_separator()
        ly.add_command(label="Flip layer horizontal", command=lambda: self.apply(self.doc.flip, True, False))
        ly.add_command(label="Flip layer vertical", command=lambda: self.apply(self.doc.flip, False, False))
        ly.add_command(label="Rotate layer...", command=self.layer_rotate)
        ly.add_command(label="Scale layer...", command=self.layer_scale)
        self._fill_reference_menu()
        fx = self.fx_menu
        fx.add_command(label="Invert colours", command=lambda: self.effect("invert"))
        fx.add_command(label="Black and white", command=lambda: self.effect("grayscale"))
        fx.add_command(label="Sepia", command=lambda: self.effect("sepia"))
        fx.add_separator()
        fx.add_command(label="Brightness...", command=lambda: self.effect("brightness", ask="Brightness (-100 to 100)"))
        fx.add_command(label="Contrast...", command=lambda: self.effect("contrast", ask="Contrast (-100 to 100)"))
        fx.add_command(label="Colour strength...", command=lambda: self.effect("saturation", ask="Colour strength (-100 to 100)"))

    # ------------------------------------------------------------------ the reference picture
    def _fill_reference_menu(self):
        m = self.ref_menu
        m.add_command(label="Load a reference picture...", command=self.ref_load)
        m.add_command(label="Paste a reference from the clipboard", command=self.ref_paste)
        m.add_separator()
        m.add_checkbutton(label="Show the reference", variable=self.ref_show_var, command=self.ref_changed)
        m.add_checkbutton(label="Move and resize it (drag, mouse wheel)", variable=self.ref_edit_var, command=self.ref_edit_changed)
        m.add_separator()
        op = tk.Menu(m, tearoff=0)
        for pct in (10, 20, 30, 40, 50, 60, 70, 80, 90, 100):
            op.add_radiobutton(label=f"{pct}%", value=pct, variable=self.ref_opacity_var, command=self.ref_changed)
        m.add_cascade(label="How faded it is", menu=op)
        self._menus.append(op)
        m.add_radiobutton(label="Show it above my drawing (like tracing paper)", value=True, variable=self.ref_above_var,
                          command=self.ref_changed)
        m.add_radiobutton(label="Show it behind my drawing", value=False, variable=self.ref_above_var, command=self.ref_changed)
        m.add_separator()
        m.add_command(label="Fit to the canvas", command=lambda: self.ref_place("fit"))
        m.add_command(label="Actual size (100%)", command=lambda: self.ref_place("actual"))
        m.add_command(label="Flip horizontally", command=self.ref_flip)
        m.add_separator()
        m.add_command(label="Remove the reference", command=self.ref_remove)
        self.ref_menu_last = m.index("end")
        self._ref_menu_state()

    def _ref_menu_state(self):
        """The reference items only work when there is a reference."""
        on = self.ref is not None
        for i in range(self.ref_menu_last + 1):
            try:
                kind = self.ref_menu.type(i)
                label = self.ref_menu.entrycget(i, "label") if kind != "separator" else ""
            except tk.TclError:
                continue
            if kind == "separator" or label.startswith(("Load", "Paste")):
                continue
            self.ref_menu.entryconfigure(i, state="normal" if on else "disabled")

    def ref_set(self, ref, name):
        ref.opacity = max(0.05, min(1.0, self.ref_opacity_var.get() / 100.0))
        ref.above = bool(self.ref_above_var.get())
        ref.fit(*self.doc.size)
        self.ref = ref
        self.ref_show_var.set(True)
        self.ref_changed()
        self.say(f"Reference: {name}. It is only for looking at - it isn't part of your drawing and is never saved. "
                 "Use the Reference menu to fade, move or resize it.")

    def ref_load(self):
        path = filedialog.askopenfilename(parent=self, title="Choose a reference picture", initialdir=self.last_dir(),
                                          filetypes=pe.OPEN_TYPES)
        if path:
            return self.ref_open(path)
        return False

    def ref_open(self, path):
        try:
            ref = pe.load_reference(path)
        except pe.PaintError as exc:
            messagebox.showwarning("Paint", str(exc), parent=self)
            return False
        except Exception:                                 # noqa: BLE001 - a broken picture file
            messagebox.showwarning("Paint", "That picture could not be opened.", parent=self)
            return False
        self.ref_set(ref, Path(path).name)
        return True

    def ref_paste(self):
        img = _clip_get_image()
        if img is None and self.clip_image is not None:
            img = self.clip_image[0]
        if img is None:
            self.say("There is no picture on the clipboard.")
            return False
        self.ref_set(pe.Reference(img, "clipboard"), "from the clipboard")
        return True

    def ref_changed(self):
        """The reference's look changed (shown, faded, above/behind): apply it, remember the taste and redraw."""
        self._ref_menu_state()
        if self.ref is not None:
            self.ref.visible = bool(self.ref_show_var.get())
            self.ref.opacity = max(0.05, min(1.0, self.ref_opacity_var.get() / 100.0))
            self.ref.above = bool(self.ref_above_var.get())
        self.remember(ref_opacity=int(self.ref_opacity_var.get()), ref_above=bool(self.ref_above_var.get()))
        self.refresh()

    def ref_edit_changed(self):
        if self.ref is None:
            self.ref_edit_var.set(False)
            return
        self.say("Drag to move the reference, use the mouse wheel to make it bigger or smaller. "
                 "Switch this off to draw again." if self.ref_edit_var.get() else "")

    def ref_place(self, how):
        if self.ref is None:
            return
        (self.ref.fit if how == "fit" else self.ref.actual_size)(*self.doc.size)
        self.refresh()

    def ref_flip(self):
        if self.ref is not None:
            self.ref.flip()
            self.refresh()

    def ref_remove(self):
        self.ref = None
        self.ref_edit_var.set(False)
        self._ref_menu_state()
        self.refresh()
        self.say("Reference removed.")

    # ------------------------------------------------------------------ theme
    def apply_theme_extras(self, pal):
        self.pal = pal
        for m in self._menus:
            m.configure(bg=pal["surface"], fg=pal["fg"], activebackground=pal["accent"], activeforeground=pal["accent_fg"],
                        bd=0, relief="flat")
        for mb in self._menubuttons:
            mb.configure(bg=pal["button"], fg=pal["fg"], activebackground=pal["button_hover"], activeforeground=pal["fg"], bd=0)
        self._tool_icons = {}
        self._paint_tools()
        self.sprites.recolor(pal)
        self.animation.recolor(pal)
        self.extend.apply_theme(pal)
        self.canvas.recolor(pal)
        self.colorbox.recolor(pal)
        self.palette.recolor(pal)
        self.lcanvas.configure(bg=pal["surface"])
        self.rows_frame.configure(bg=pal["surface"])
        self._thumbs = {}
        self._tabs_refresh()
        self.refresh_layers()
        self.refresh()

    def _view_bg(self):
        try:
            c = theme.mix(self.pal["bg"], self.pal["fg"], 0.10)
            return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
        except (KeyError, ValueError):
            return (40, 40, 44)

    def _icon_for(self, tid, selected):
        """The picture on a tool button: dark lines on a light button, light lines on the highlighted one."""
        pal = self.pal
        fg = pal["accent_fg"] if selected else pal["fg"]
        hi = pal["accent_fg"] if selected else pal["accent"]
        key = (tid, fg, hi)
        if key not in self._tool_icons:
            try:
                self._tool_icons[key] = ImageTk.PhotoImage(paint_icons.tool_icon(tid, dpi.px(ICON_PX), fg, hi))
            except Exception:                       # noqa: BLE001 - a missing picture must never stop the tool
                self._tool_icons[key] = None
        return self._tool_icons[key]

    def _paint_tools(self):
        pal = self.pal
        for tid, btn in self.tool_buttons.items():
            on = tid == self.tool.get()
            btn._base_bg = pal["accent"] if on else pal["button"]
            btn._hover_bg = pal["accent_hover"] if on else pal["button_hover"]
            icon = self._icon_for(tid, on)
            btn.configure(bg=btn._base_bg, fg=pal["accent_fg"] if on else pal["fg"], activebackground=btn._hover_bg,
                          activeforeground=pal["accent_fg"] if on else pal["fg"], relief="flat", bd=0, cursor="hand2",
                          image=icon or "", text="" if icon else dict((t[0], t[1]) for t in TOOLS)[tid][:3],
                          width=dpi.px(ICON_PX + 10) if icon else 4, height=dpi.px(ICON_PX + 8) if icon else 2)
        try:
            self.tool_name.configure(text=dict((t[0], t[1]) for t in TOOLS)[self.tool.get()])
        except (tk.TclError, KeyError):
            pass

    # ------------------------------------------------------------------ tools and options
    def set_tool(self, tid, say=True):
        self.commit_pending()
        self.tool.set(tid)
        if tid in SIZE_TOOLS:
            self._updating = True
            self.size_var.set(self.sizes[tid])
            self._updating = False
        self._paint_tools()
        show = []
        pixel = self.pixel_var.get()
        if tid in SIZE_TOOLS and not pixel:           # in pixel art mode every tool is exactly one pixel wide
            show.append("size")
            self.size_label.configure(text="Width:" if tid in SHAPES else "Size:")
        if tid in ("brush", "eraser") and not pixel:
            show.append("hard")
        if tid in ("pencil", "brush", "eraser", "fill", "line", "rect", "rounded", "ellipse"):
            show.append("opac")
        if tid in ("brush", "eraser", "line", "rect", "rounded", "ellipse") and not pixel:
            show.append("aa")
        if tid in ("rect", "rounded", "ellipse"):
            show.append("fillmode")
        if tid in ("fill", "wand"):
            show += ["tol", "contig"]
        if tid in ("fill", "wand"):
            show.append("all")
        if tid == "fill":
            show.append("grow")
        if tid in SELECTORS:
            show.append("selmode")
        for name, frame in self.g.items():
            frame.pack_forget()
        for name in show:
            self.g[name].pack(side="left")
        self.canvas.configure(cursor=CURSORS.get(tid, "crosshair"))
        self._hide_cursor()
        if say:
            self.say(HINTS[tid])

    def _size_changed(self):
        if self._updating:
            return
        t = self.tool.get()
        if t in SIZE_TOOLS:
            try:
                v = int(self.size_var.get())
            except (tk.TclError, ValueError):
                return
            self.sizes[t] = max(1, min(500, v))

    def size_now(self):
        try:
            return max(1, min(500, int(self.size_var.get())))
        except (tk.TclError, ValueError):
            return self.sizes.get(self.tool.get(), 8)

    def _paint_color(self, rgba):
        a = round(rgba[3] * self._opacity() / 100.0)
        return (rgba[0], rgba[1], rgba[2], a)

    def _opacity(self):
        try:
            return max(1, min(100, int(self.opac_var.get())))
        except (tk.TclError, ValueError):
            return 100

    # ------------------------------------------------------------------ colours
    def _draw_colors(self):
        c = self.colorbox
        c.delete("all")
        pal = self.pal
        for (x, y, rgba, tag) in ((26, 14, self.secondary, "sec"), (4, 4, self.primary, "pri")):
            self._swatch(c, x, y, x + 32, y + 32, rgba, outline=pal["fg"] if tag == "pri" else pal["border"])
        c.create_text(66, 12, text="Main", anchor="w", fill=pal["fg"], font=("Segoe UI", 8))
        c.create_text(66, 28, text="Second", anchor="w", fill=pal["fg"], font=("Segoe UI", 8))
        c.create_text(COLS * SW - 2, 42, text="⇄ swap (X)", anchor="e", fill=pal["link"], font=("Segoe UI", 8), tags=("swap",))
        dpi.scale_canvas(c)

    def _swatch(self, c, x0, y0, x1, y1, rgba, outline="#888888"):
        if rgba[3] == 0:                                     # transparent: little checker
            c.create_rectangle(x0, y0, x1, y1, fill="#ffffff", outline=outline)
            mx, my = (x0 + x1) // 2, (y0 + y1) // 2
            c.create_rectangle(x0 + 1, y0 + 1, mx, my, fill="#cccccc", outline="")
            c.create_rectangle(mx, my, x1, y1, fill="#cccccc", outline="")
            c.create_rectangle(x0, y0, x1, y1, outline=outline)
        else:
            c.create_rectangle(x0, y0, x1, y1, fill=pe.rgb_to_hex(rgba), outline=outline)

    def _palette_colors(self):
        rows = [[pe.hex_to_rgb(h) + (255,) for h in BASIC] + [TRANSPARENT],
                [pe.hex_to_rgb(h) + (255,) for h in LIGHT] + [None],
                [pe.hex_to_rgb(h) + (255,) for h in self.custom] + [None] * (COLS - len(self.custom))]
        return rows

    def _draw_palette(self):
        c = self.palette
        c.delete("all")
        pal = self.pal
        for r, row in enumerate(self._palette_colors()):
            for i, rgba in enumerate(row):
                x, y = i * SW + 1, r * SW + 2
                if rgba is None:
                    c.create_rectangle(x, y, x + SW - 3, y + SW - 3, fill=pal["button"], outline=pal["border"])
                    if r == 1:
                        c.create_text(x + (SW - 3) / 2, y + (SW - 3) / 2, text="+", fill=pal["fg"])
                else:
                    self._swatch(c, x, y, x + SW - 3, y + SW - 3, rgba, outline=pal["border"])
                    if rgba == self.primary:
                        c.create_rectangle(x - 1, y - 1, x + SW - 2, y + SW - 2, outline=pal["fg"], width=2)
        dpi.scale_canvas(c)

    def _palette_click(self, e, which):
        col, row = int(e.x / dpi.SCALE) // SW, (int(e.y / dpi.SCALE) - 2) // SW
        if not (0 <= col < COLS and 0 <= row < 3):
            return
        rgba = self._palette_colors()[row][col]
        if rgba is None:
            if row == 1:
                self.choose_color(which)
            return
        self.set_color(rgba, which)

    def _colorbox_click(self, e):
        items = self.colorbox.find_withtag("current")
        if items and "swap" in self.colorbox.gettags(items[0]):
            self.primary, self.secondary = self.secondary, self.primary
            self._colors_changed()
        elif 4 <= e.x / dpi.SCALE <= 36 and 4 <= e.y / dpi.SCALE <= 36:
            self.choose_color(1)
        elif 26 <= e.x / dpi.SCALE <= 58 and 14 <= e.y / dpi.SCALE <= 46:
            self.choose_color(3)

    def choose_color(self, which=1):
        cur = self.primary if which == 1 else self.secondary
        got = colorchooser.askcolor(color=pe.rgb_to_hex(cur), parent=self, title="Choose a colour")
        if not got or got[1] is None:
            return
        rgba = pe.hex_to_rgb(got[1]) + (255,)
        if rgba[:3] not in [c[:3] for c in self._palette_colors()[0] + self._palette_colors()[1] if c]:
            hx = got[1].lower()
            if hx not in self.custom:
                self.custom = ([hx] + self.custom)[:COLS]
                self.remember(custom=self.custom)
        self.set_color(rgba, which)

    def set_color(self, rgba, which=1):
        if which == 1:
            self.primary = tuple(rgba)
        else:
            self.secondary = tuple(rgba)
        self._colors_changed()

    def _colors_changed(self):
        self._draw_colors()
        self._draw_palette()

    # ------------------------------------------------------------------ the view
    def _geom(self):
        vw, vh = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        z = self.zoom
        W, H = self.doc.size
        cw, ch = W * z + 2 * PAD, H * z + 2 * PAD
        if cw <= vw:
            ix0, self.sx = -((vw - W * z) / 2) / z, 0.0
        else:
            self.sx = max(0.0, min(self.sx, cw - vw))
            ix0 = (self.sx - PAD) / z
        if ch <= vh:
            iy0, self.sy = -((vh - H * z) / 2) / z, 0.0
        else:
            self.sy = max(0.0, min(self.sy, ch - vh))
            iy0 = (self.sy - PAD) / z
        return ix0, iy0, vw, vh, cw, ch

    def refresh(self):
        if self._draw_job is None:
            self._draw_job = self.after(10, self._draw)

    def _draw(self):
        self._draw_job = None
        if not self.alive or not self.winfo_exists():
            return
        try:
            ix0, iy0, vw, vh, cw, ch = self._geom()
            view = pe.render_view(self.doc, ix0, iy0, vw, vh, self.zoom, self._view_bg(),
                                  self.grid_var.get() or self.pixel_var.get(), reference=self.ref)
            self.photo = ImageTk.PhotoImage(view)
            self.canvas.itemconfigure(self._view_item, image=self.photo)
            self.canvas.tag_lower(self._view_item)
            self._scrollbars(cw, ch, vw, vh)
        except tk.TclError:
            pass

    def _scrollbars(self, cw, ch, vw, vh):
        if cw > vw:
            self.hsb.set(self.sx / cw, (self.sx + vw) / cw)
            self.hsb.grid()
        else:
            self.hsb.grid_remove()
        if ch > vh:
            self.vsb.set(self.sy / ch, (self.sy + vh) / ch)
            self.vsb.grid()
        else:
            self.vsb.grid_remove()

    def _xview(self, *a):
        ix0, iy0, vw, vh, cw, ch = self._geom()
        if a[0] == "moveto":
            self.sx = float(a[1]) * cw
        elif a[0] == "scroll":
            self.sx += int(a[1]) * (40 if a[2] == "units" else vw * 0.9)
        self.refresh()

    def _yview(self, *a):
        ix0, iy0, vw, vh, cw, ch = self._geom()
        if a[0] == "moveto":
            self.sy = float(a[1]) * ch
        elif a[0] == "scroll":
            self.sy += int(a[1]) * (40 if a[2] == "units" else vh * 0.9)
        self.refresh()

    def to_image(self, ex, ey):
        ix0, iy0 = self._geom()[:2]
        return ix0 + ex / self.zoom, iy0 + ey / self.zoom

    def to_screen(self, x, y):
        ix0, iy0 = self._geom()[:2]
        return (x - ix0) * self.zoom, (y - iy0) * self.zoom

    def set_zoom(self, z, ex=None, ey=None):
        z = max(pe.MIN_ZOOM, min(pe.MAX_ZOOM, z))
        ix0, iy0, vw, vh, cw, ch = self._geom()
        if ex is None:
            ex, ey = vw / 2, vh / 2
        px, py = ix0 + ex / self.zoom, iy0 + ey / self.zoom
        self.zoom = z
        self.sx = (px - ex / z) * z + PAD
        self.sy = (py - ey / z) * z + PAD
        self.zoom_var.set(self._pct(z))
        self.refresh()
        self._info()

    def zoom_step(self, direction, ex=None, ey=None):
        pct = self.zoom * 100
        if direction > 0:
            nxt = next((z for z in ZOOMS if z > pct + 0.01), ZOOMS[-1])
        else:
            nxt = next((z for z in reversed(ZOOMS) if z < pct - 0.01), ZOOMS[0])
        self.set_zoom(nxt / 100.0, ex, ey)

    def _zoom_picked(self, _e=None):
        try:
            v = float(self.zoom_var.get().strip().rstrip("%"))
        except ValueError:
            self.zoom_var.set(self._pct(self.zoom))
            return
        self.set_zoom(max(1.0, v) / 100.0)

    def fit(self):
        vw, vh = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        if vw < 40 or vh < 40:
            self.after(80, self.fit)
            return
        self.zoom = pe.fit_zoom(self.doc, vw, vh, margin=2 * PAD + 2)
        self.sx = self.sy = 0.0
        self.zoom_var.set(self._pct(self.zoom))
        self.refresh()
        self._info()

    @staticmethod
    def _pct(z):
        v = z * 100
        return f"{v:.0f}%" if v >= 10 else f"{v:.1f}%"

    def _grid_changed(self):
        self.remember(grid=bool(self.grid_var.get()))
        self.refresh()

    def _wheel(self, e):
        delta = getattr(e, "delta", 0)
        up = e.num == 4 or delta > 0
        if self.ref is not None and self.ref_edit_var.get() and not e.state & 0x4:
            px, py = self.to_image(e.x, e.y)
            self.ref.zoom_about(px, py, 1.1 if up else 1 / 1.1)
            self.refresh()
            return "break"
        if e.state & 0x4:
            self.zoom_step(1 if up else -1, e.x, e.y)
        elif e.state & 0x1:
            self.sx += (-60 if up else 60)
            self.refresh()
        else:
            self.sy += (-60 if up else 60)
            self.refresh()
        return "break"

    def _layers_wheel(self, e):
        up = e.num == 4 or getattr(e, "delta", 0) > 0
        self.lcanvas.yview_scroll(-2 if up else 2, "units")
        return "break"

    # ------------------------------------------------------------------ mouse
    def _hide_cursor(self):
        for it in (self._cursor_item, self._cursor_item2, self._pix_item, self._pix_item2):
            self.canvas.itemconfigure(it, state="hidden")

    def _show_cursor(self, ex, ey):
        t = self.tool.get()
        if self.pixel_var.get() and t in ("pencil", "brush", "eraser", "fill", "picker", "line", "rect", "rounded", "ellipse") \
                and self.pan_from is None:
            x, y = self.to_image(ex, ey)                      # outline the one pixel the next click will change
            W, H = self.doc.size
            px, py = math.floor(x), math.floor(y)
            for it in (self._cursor_item, self._cursor_item2):
                self.canvas.itemconfigure(it, state="hidden")
            if 0 <= px < W and 0 <= py < H:
                x0, y0 = self.to_screen(px, py)
                x1, y1 = self.to_screen(px + 1, py + 1)
                for it, grow in ((self._pix_item, 0), (self._pix_item2, 1)):
                    self.canvas.coords(it, x0 - grow, y0 - grow, x1 + grow, y1 + grow)
                    self.canvas.itemconfigure(it, state="normal")
                    self.canvas.tag_raise(it)
            else:
                self._hide_cursor()
            return
        for it in (self._pix_item, self._pix_item2):
            self.canvas.itemconfigure(it, state="hidden")
        if t not in ("brush", "eraser") or self.pan_from is not None:
            self._hide_cursor()
            return
        r = max(2.0, self.size_now() * self.zoom / 2)
        for it, grow in ((self._cursor_item, 0), (self._cursor_item2, 1)):
            self.canvas.coords(it, ex - r - grow, ey - r - grow, ex + r + grow, ey + r + grow)
            self.canvas.itemconfigure(it, state="normal")
            self.canvas.tag_raise(it)

    def _hover(self, e):
        x, y = self.to_image(e.x, e.y)
        self._info((x, y))
        if self.op is None:
            self._show_cursor(e.x, e.y)

    def _leave(self, _e=None):
        self._hide_cursor()
        self._info()

    def _mods(self, e):
        return bool(e.state & 0x1), bool(e.state & 0x4)

    def _press(self, e, which):
        self.canvas.focus_set()
        self.commit_pending()
        t = self.tool.get()
        if which == 2 or self.space or t == "pan":
            self.pan_from = (e.x, e.y, self.sx, self.sy)
            self.canvas.configure(cursor="fleur")
            self._hide_cursor()
            return
        if which == 3 and t in SELECTORS | {"move"}:
            self.selection_popup(e)
            return
        x, y = self.to_image(e.x, e.y)
        if self.ref is not None and self.ref_edit_var.get() and which == 1:
            self.op = {"kind": "refmove", "from": (x, y), "pos": (self.ref.x, self.ref.y)}
            self.canvas.configure(cursor="fleur")
            return
        shift, ctrl = self._mods(e)
        main = self.primary if which == 1 else self.secondary
        alt = self.secondary if which == 1 else self.primary
        doc = self.doc
        if t in PAINT_TOOLS and t != "move" and not doc.layer.visible:
            self.say("This layer is hidden. Show it first (tick the box in the Layers panel) to paint on it.")
            return
        try:
            pixel = self.pixel_var.get()
            if t in ("pencil", "brush", "eraser"):
                size = 1 if pixel else self.size_now()
                self._lock = None
                if pixel:
                    # hard, whole pixels only: nothing is smoothed, so no colour can bleed into the pixels next to it
                    if t == "eraser":
                        st = pe.Stroke(doc, (0, 0, 0, round(2.55 * self._opacity())), 1, erase=True, pixel=True)
                    else:
                        st = pe.Stroke(doc, self._paint_color(main), 1, pixel=True)
                    x, y = math.floor(x) + 0.5, math.floor(y) + 0.5
                    if self._lock_down(e):
                        if self.last_pt is not None:        # key held at the click: a straight line from the last point
                            x, y = self._locked_point(e, x, y)
                            st.move(*self.last_pt)
                        else:                               # key held when starting: lock the direction from here on
                            self._lock = {"a": (math.floor(x), math.floor(y)), "axis": None}
                elif t == "pencil":
                    st = pe.Stroke(doc, self._paint_color(main), size, pixel=True)
                elif t == "brush":
                    st = pe.Stroke(doc, self._paint_color(main), size, hardness=self.hard_var.get() / 100.0,
                                   antialias=self.aa_var.get())
                else:
                    st = pe.Stroke(doc, (0, 0, 0, round(2.55 * self._opacity())), size, erase=True,
                                   hardness=self.hard_var.get() / 100.0, antialias=self.aa_var.get())
                if shift and self.last_pt is not None and not pixel:
                    st.move(*self.last_pt)
                st.move(x, y)
                self.last_pt = (x, y)
                self.op = {"kind": "stroke", "stroke": st}
                self.refresh()
            elif t in SHAPES:
                mode = self.fill_var.get()
                if t == "line" or mode == "Outline":
                    outline, fill = self._paint_color(main), None
                elif mode == "Filled":
                    outline, fill = None, self._paint_color(main)
                else:
                    outline, fill = self._paint_color(main), self._paint_color(alt)
                sh = pe.ShapeOp(doc, t, outline, fill, 1 if pixel else self.size_now(),
                                False if pixel else self.aa_var.get())
                p0 = (x, y) if t == "line" else (round(x), round(y))
                self.op = {"kind": "shape", "shape": sh, "p0": p0, "moved": False}
            elif t == "fill":
                self.busy()
                try:
                    ok = doc.bucket_fill(math.floor(x), math.floor(y), self._paint_color(main), round(self.tol_var.get() * 2.55),
                                         self.all_var.get(), self.contig_var.get(), self.grow_var.get())
                finally:
                    self.busy(False)
                if ok:
                    self.changed()
                else:
                    self.say("Nothing to fill there (outside the picture or the selection).")
            elif t == "picker":
                c = doc.pick_color(math.floor(x), math.floor(y), merged=True)
                if c is not None:
                    self.set_color(c, 1 if which == 1 else 3)
                    self.say(f"Picked {pe.rgb_to_hex(c)}" + ("  (transparent)" if c[3] == 0 else ""))
            elif t == "text":
                self.text_at(x, y, main)
            elif t in ("select", "oval"):
                self.op = {"kind": "rubber", "shape": "rect" if t == "select" else "ellipse", "p0": (x, y), "p1": (x, y),
                           "mods": self._mods(e), "item": None}
            elif t == "lasso":
                self.op = {"kind": "lasso", "pts": [(x, y)], "mods": self._mods(e), "item": None}
            elif t == "wand":
                mask = doc.wand_mask(math.floor(x), math.floor(y), round(self.tol_var.get() * 2.55), self.all_var.get(),
                                     self.contig_var.get())
                doc.set_selection(mask, self._sel_mode(self._mods(e)))
                self.changed()
            elif t == "move":
                if doc.selection is None and not doc.layer.visible:
                    self.say("This layer is hidden.")
                    return
                self.op = {"kind": "move", "mv": pe.MoveOp(doc), "p0": (x, y), "moved": False}
            elif t == "zoom":
                self.zoom_step(1 if which == 1 else -1, e.x, e.y)
        except pe.PaintError as exc:
            messagebox.showwarning("Paint", str(exc), parent=self)
        except Exception as exc:                        # noqa: BLE001
            log_error()
            messagebox.showwarning("Paint", f"Something went wrong: {exc}", parent=self)
            self.op = None

    # ------------------------------------------------------------------ pixel art mode
    def _pixel_too_big(self):
        W, H = self.doc.size
        return W > PIXEL_MAX or H > PIXEL_MAX

    def _pixel_warning(self, turning_on=True):
        """The picture is bigger than 64 x 64: say so. True = the person wants to go on anyway (their choice)."""
        W, H = self.doc.size
        ask = "Switch pixel art mode on anyway?" if turning_on else "Keep pixel art mode on anyway?"
        return messagebox.askyesno(
            "Pixel art mode",
            f"Pixel art mode is made for small pictures, up to {PIXEL_MAX} x {PIXEL_MAX} pixels.\n\n"
            f"This picture is {W} x {H} pixels. On a canvas this big every pixel is tiny, the pixel grid is hard to use "
            f"and the picture may feel slow or awkward to draw on.\n\n"
            f"You can still go on, but then it is at your own risk: Paint will do what you ask and won't try to "
            f"fix the result.\n\n{ask}", icon="warning", default="no", parent=self)

    def _pixel_toggled(self):
        """The 'Pixel art mode' tick box was clicked."""
        self.commit_pending()
        if self.pixel_var.get():
            if self._pixel_too_big():
                if not self._pixel_warning(True):
                    self.pixel_var.set(False)
                    return
                self._pixel_ok_size = self.doc.size
            self._pixel_enter()
        else:
            self._pixel_leave()

    def _pixel_enter(self):
        self._pixel_size_seen = self.doc.size
        self._saved_grid = self.grid_var.get()
        self.grid_var.set(True)
        W, H = self.doc.size
        vw, vh = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        self.zoom = max(PIXEL_MIN_ZOOM, pe.fit_zoom(self.doc, vw, vh, margin=2 * PAD + 2)) if not self._pixel_too_big() \
            else max(self.zoom, PIXEL_MIN_ZOOM)
        self.sx = self.sy = 0.0
        self.zoom_var.set(self._pct(self.zoom))
        self.set_tool(self.tool.get(), say=False)
        self.refresh()
        self._info()
        self.say(f"Pixel art mode: every click paints exactly one pixel, with no smoothing. "
                 f"Hold {self.lock_label()} while drawing to keep to a straight horizontal or vertical line.")

    def _pixel_leave(self):
        if self._saved_grid is not None:
            self.grid_var.set(self._saved_grid)
            self._saved_grid = None
        self._pixel_ok_size = None
        self.set_tool(self.tool.get(), say=False)
        self.refresh()
        self.say("Pixel art mode is off.")

    def _pixel_resized(self):
        """A new / opened / resized picture while pixel art mode is on: zoom in so the pixel grid shows, and warn
        again if the picture is too big for it."""
        if not self.pixel_var.get() or self.doc.size == self._pixel_size_seen:
            return
        self._pixel_size_seen = self.doc.size
        self._pixel_check_after_resize()
        if self.pixel_var.get():
            self.zoom = max(self.zoom, PIXEL_MIN_ZOOM) if self._pixel_too_big() else \
                max(PIXEL_MIN_ZOOM, self.zoom)
            self.zoom_var.set(self._pct(self.zoom))
            self.refresh()

    def _pixel_check_after_resize(self):
        """The picture changed size (new / open / resize) while pixel art mode is on: warn again if it's too big now."""
        if not self.pixel_var.get():
            return
        if self._pixel_too_big():
            if self._pixel_ok_size == self.doc.size:
                return
            if self._pixel_warning(False):
                self._pixel_ok_size = self.doc.size
            else:
                self.pixel_var.set(False)
                self._pixel_leave()
        else:
            self._pixel_ok_size = None

    def lock_label(self):
        return {"Shift": "Shift", "Control": "Ctrl", "Alt": "Alt"}.get(self.lock_key, self.lock_key.upper()
                                                                      if len(self.lock_key) == 1 else self.lock_key)

    def _lock_down(self, e=None):
        """Is the straight-line key held right now?"""
        key = self.lock_key
        if key in self._keys_down:
            return True
        state = getattr(e, "state", 0) if e is not None else 0
        if key == "Shift":
            return bool(state & 0x1)
        if key == "Control":
            return bool(state & 0x4)
        if key == "Alt":
            return bool(state & (0x20000 if sys.platform.startswith("win") else 0x8))
        return False

    def _locked_point(self, e, x, y):
        """Pixel art: while the straight-line key is held the pen can only move sideways or up and down, so a
        straight line is easy. The first move decides which way; letting go of the key frees the pen again."""
        if not self._lock_down(e):
            self._lock = None
            return math.floor(x) + 0.5, math.floor(y) + 0.5
        px, py = math.floor(x), math.floor(y)
        if self._lock is None:
            lp = self.last_pt
            self._lock = {"a": (math.floor(lp[0]), math.floor(lp[1])) if lp else (px, py), "axis": None}
        ax, ay = self._lock["a"]
        if self._lock["axis"] is None and (px != ax or py != ay):
            self._lock["axis"] = "h" if abs(px - ax) >= abs(py - ay) else "v"
        axis = self._lock["axis"]
        if axis == "h":
            py = ay
        elif axis == "v":
            px = ax
        else:
            px, py = ax, ay
        return px + 0.5, py + 0.5

    def _key_down(self, e):
        key = _norm_key(e.keysym)
        self._keys_down[key] = True
        self._key_again.add(key)            # pressed again right after a "release" = just the keyboard repeating

    def _key_up(self, e):
        key = _norm_key(e.keysym)
        self._key_again.discard(key)

        def drop():
            if key not in self._key_again:
                self._keys_down.pop(key, None)
        self.after(25, drop)

    def _keys_cleared(self, _e=None):
        self._keys_down.clear()
        self._key_again.clear()

    def choose_lock_key(self):
        """A small window that waits for the key the person wants to use for straight lines."""
        top = tk.Toplevel(self)
        top.title("Straight-line key")
        top.transient(self.winfo_toplevel())
        top.resizable(False, False)
        pal = self.pal
        box = tk.Frame(top, padx=18, pady=14)
        box.pack()
        tk.Label(box, text="Hold this key while drawing in pixel art mode to keep to a straight line.",
                 wraplength=300, justify="left").pack(anchor="w")
        shown = tk.Label(box, text=f"Now: {self.lock_label()}", font=("Segoe UI", 14, "bold"))
        shown.pack(pady=(10, 4))
        tk.Label(box, text="Press the key you want to use…   (Esc = cancel)", fg="#666666").pack()
        chosen = {"key": None}

        def pressed(ev):
            if ev.keysym == "Escape":
                top.destroy()
                return "break"
            key = _norm_key(ev.keysym)
            blocked = {"space", "Return", "Tab", "BackSpace", "Delete", "Caps_Lock", "Num_Lock", "Scroll_Lock", "Win_L",
                       "Win_R", "Super_L", "Super_R", "Menu", "Up", "Down", "Left", "Right", "bracketleft", "bracketright",
                       "x", "Meta_L", "Meta_R"}
            if key in blocked or key in KEYS:
                shown.configure(text="That key already does something")
                return "break"
            chosen["key"] = key
            shown.configure(text=f"Now: {key if len(key) > 1 else key.upper()}".replace("Control", "Ctrl"))
            return "break"

        def accept():
            if chosen["key"]:
                self.lock_key = chosen["key"]
                self.remember(pixel_lock=self.lock_key)
                self.say(f"Straight-line key: {self.lock_label()}")
            top.destroy()

        top.bind("<KeyPress>", pressed)
        row = tk.Frame(box)
        row.pack(pady=(12, 0))
        tk.Button(row, text="Use this key", width=12, command=accept).pack(side="left", padx=4)
        tk.Button(row, text="Shift (default)", width=14,
                  command=lambda: (chosen.update(key=LOCK_DEFAULT), accept())).pack(side="left", padx=4)
        tk.Button(row, text="Cancel", width=8, command=top.destroy).pack(side="left", padx=4)
        theme.apply_theme_tree(top, pal)
        top.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - top.winfo_reqwidth()) // 2
        y = self.winfo_rooty() + 120
        top.geometry(f"+{max(0, x)}+{max(0, y)}")
        top.focus_force()
        top.grab_set()
        self.wait_window(top)

    def _sel_mode(self, mods):
        shift, ctrl = mods
        if ctrl:
            return "subtract"
        if shift:
            return "add"
        return dict(SEL_MODES).get(self.selmode_var.get(), "replace")

    def _motion(self, e):
        x, y = self.to_image(e.x, e.y)
        self._info((x, y))
        if self.pan_from is not None:
            x0, y0, sx0, sy0 = self.pan_from
            self.sx, self.sy = sx0 - (e.x - x0), sy0 - (e.y - y0)
            self.refresh()
            return
        op = self.op
        if op is None:
            return
        if op["kind"] == "refmove":
            if self.ref is not None:
                self.ref.x = op["pos"][0] + (x - op["from"][0])
                self.ref.y = op["pos"][1] + (y - op["from"][1])
                self.refresh()
            return
        try:
            kind = op["kind"]
            if kind == "stroke":
                if self.pixel_var.get():
                    x, y = self._locked_point(e, x, y)
                op["stroke"].move(x, y)
                self.last_pt = (x, y)
                self.refresh()
            elif kind == "shape":
                p = (x, y) if self.tool.get() == "line" else (round(x), round(y))
                op["moved"] = op["moved"] or p != op["p0"]
                op["shape"].update(op["p0"], p, constrain=bool(e.state & 0x1))
                self.refresh()
                self.say(f"{abs(p[0] - op['p0'][0]):.0f} x {abs(p[1] - op['p0'][1]):.0f} px")
            elif kind == "rubber":
                op["p1"] = (x, y)
                self._draw_rubber(op)
            elif kind == "lasso":
                last = op["pts"][-1]
                if math.hypot(x - last[0], y - last[1]) * self.zoom >= 2:
                    op["pts"].append((x, y))
                    self._draw_lasso(op)
            elif kind == "move":
                dx, dy = x - op["p0"][0], y - op["p0"][1]
                op["moved"] = op["moved"] or abs(dx) >= 1 or abs(dy) >= 1
                op["mv"].move_to(dx, dy)
                self.refresh()
                if len(self.projects) > 1:                     # over another picture's tab: dropping copies it there
                    hit = self._tab_under(e.x_root, e.y_root)
                    self._tab_hot(hit if hit != self.cur else None)
        except Exception:                           # noqa: BLE001
            log_error()

    def _release(self, e):
        if self.pan_from is not None:
            self.pan_from = None
            self.canvas.configure(cursor=CURSORS.get(self.tool.get(), "crosshair"))
            return
        op, self.op = self.op, None
        if op is None:
            return
        if op["kind"] == "refmove":
            self.canvas.configure(cursor=CURSORS.get(self.tool.get(), "crosshair"))
            return
        try:
            kind = op["kind"]
            if kind == "stroke":
                self._lock = None
                self.changed()
            elif kind == "shape":
                if not op["moved"]:
                    self.doc.cancel_edit()
                    self.refresh()
                else:
                    self.changed()
            elif kind == "rubber":
                self._clear_overlay(op)
                x0, y0 = op["p0"]
                x1, y1 = op["p1"]
                box = (round(min(x0, x1)), round(min(y0, y1)), round(max(x0, x1)), round(max(y0, y1)))
                if abs(x1 - x0) * self.zoom < 3 and abs(y1 - y0) * self.zoom < 3:
                    if self._sel_mode(op["mods"]) == "replace":
                        self.doc.deselect()
                else:
                    self.doc.set_selection(self.doc.shape_mask(op["shape"], box), self._sel_mode(op["mods"]))
                self.changed()
            elif kind == "lasso":
                self._clear_overlay(op)
                if len(op["pts"]) >= 3:
                    self.doc.set_selection(self.doc.shape_mask("polygon", None, op["pts"]), self._sel_mode(op["mods"]))
                elif self._sel_mode(op["mods"]) == "replace":
                    self.doc.deselect()
                self.changed()
            elif kind == "move":
                hit = None
                if op["moved"] and e is not None and len(self.projects) > 1:
                    hit = self._tab_under(e.x_root, e.y_root)
                    self._tab_hot(None)
                if hit is not None and hit != self.cur:        # dropped on another picture's tab: copy it there instead
                    self.doc.cancel_edit()
                    self.refresh()
                    self.send_to(hit, cut=False)
                elif not op["moved"]:
                    self.doc.cancel_edit()
                    self.refresh()
                else:
                    self.changed()
        except pe.PaintError as exc:
            messagebox.showwarning("Paint", str(exc), parent=self)
        except Exception as exc:                        # noqa: BLE001
            log_error()
            messagebox.showwarning("Paint", f"Something went wrong: {exc}", parent=self)

    def _clear_overlay(self, op):
        if op.get("item") is not None:
            self.canvas.delete(op["item"])
            op["item"] = None

    def _draw_rubber(self, op):
        self._clear_overlay(op)
        sx0, sy0 = self.to_screen(*op["p0"])
        sx1, sy1 = self.to_screen(*op["p1"])
        make = self.canvas.create_rectangle if op["shape"] == "rect" else self.canvas.create_oval
        op["item"] = make(sx0, sy0, sx1, sy1, outline="#ffffff", dash=(4, 4), width=2)
        self.say(f"Selection: {abs(op['p1'][0] - op['p0'][0]):.0f} x {abs(op['p1'][1] - op['p0'][1]):.0f} px")

    def _draw_lasso(self, op):
        self._clear_overlay(op)
        pts = [c for p in op["pts"] for c in self.to_screen(*p)]
        if len(pts) >= 4:
            op["item"] = self.canvas.create_line(*pts, fill="#ffffff", dash=(4, 4), width=2)

    def commit_pending(self):
        """Finish whatever the mouse was in the middle of (used when something else interrupts, e.g. a shortcut)."""
        if self.op is not None:
            try:
                self._release(None)
            except Exception:                       # noqa: BLE001
                self.op = None
        self.pan_from = None

    # ------------------------------------------------------------------ text
    def text_at(self, x, y, color):
        got = self.text_dialog(color)
        if not got:
            return
        try:
            img = pe.text_image(got["text"], got["family"], got["size"], got["bold"], got["italic"], self._paint_color(color))
            pos = (round(x), round(y))
            if got["own"]:
                name = got["text"].strip().splitlines()[0][:24] or "Text"
                self.doc.layer_from_picture(img, pos, name)
            else:
                self.doc.stamp(img, pos)
        except pe.PaintError as exc:
            messagebox.showwarning("Paint", str(exc), parent=self)
            return
        self.changed()
        self.say("Text added." + (" It is on its own layer - use the Move tool to move it." if got["own"] else ""))

    def text_dialog(self, color):
        top = tk.Toplevel(self)
        top.title("Add text")
        top.transient(self.winfo_toplevel())
        top.resizable(False, False)
        result = {}
        body = tk.Frame(top)
        body.pack(fill="both", expand=True, padx=14, pady=12)
        txt = tk.Text(body, width=44, height=4, wrap="word", font=("Segoe UI", 11))
        txt.grid(row=0, column=0, columnspan=4, sticky="we")
        fams = pe.font_choices()
        fam = tk.StringVar(value=self.cfg.get("font", fams[0]) if self.cfg.get("font") in fams else fams[0])
        size = tk.IntVar(value=int(self.cfg.get("font_size", 48)))
        bold, italic, own = tk.BooleanVar(value=bool(self.cfg.get("bold", False))), tk.BooleanVar(), tk.BooleanVar(value=True)
        tk.Label(body, text="Font:").grid(row=1, column=0, sticky="w", pady=(8, 0))
        ttk.Combobox(body, textvariable=fam, values=fams, state="readonly", width=18).grid(row=1, column=1, sticky="w", pady=(8, 0))
        tk.Label(body, text="Size:").grid(row=1, column=2, sticky="e", pady=(8, 0))
        tk.Spinbox(body, from_=4, to=800, width=5, textvariable=size).grid(row=1, column=3, sticky="w", padx=4, pady=(8, 0))
        opts = tk.Frame(body)
        opts.grid(row=2, column=0, columnspan=4, sticky="w", pady=(6, 0))
        tk.Checkbutton(opts, text="Bold", variable=bold).pack(side="left")
        tk.Checkbutton(opts, text="Italic", variable=italic).pack(side="left", padx=(0, 12))
        tk.Checkbutton(opts, text="Put it on its own layer", variable=own).pack(side="left")
        prev = tk.Label(body, text="", anchor="center", relief="flat")
        prev.grid(row=3, column=0, columnspan=4, sticky="we", pady=(10, 0))
        holder = {}

        def update(*_):
            try:
                n = max(4, min(800, int(size.get())))
                im = pe.text_image(txt.get("1.0", "end").rstrip("\n") or " ", fam.get(), n, bold.get(), italic.get(), color)
            except (pe.PaintError, tk.TclError, ValueError):
                prev.configure(image="", text="(type your text)")
                holder.pop("p", None)
                return
            im.thumbnail((420, 120), Image.LANCZOS)
            bgc = pe.checkerboard(im.width + 12, im.height + 12, 6)
            out = bgc.copy()
            out.paste(im, (6, 6), im)
            holder["p"] = ImageTk.PhotoImage(out)
            prev.configure(image=holder["p"], text="")

        def accept(_e=None):
            value = txt.get("1.0", "end").rstrip("\n")
            if not value.strip():
                return
            try:
                n = max(4, min(800, int(size.get())))
            except (tk.TclError, ValueError):
                n = 48
            result.update(text=value, family=fam.get(), size=n, bold=bold.get(), italic=italic.get(), own=own.get())
            self.remember(font=fam.get(), font_size=n, bold=bool(bold.get()))
            top.destroy()

        bar = tk.Frame(top)
        bar.pack(fill="x", padx=14, pady=(0, 12))
        tk.Button(bar, text="Add text", width=12, font=("Segoe UI", 10, "bold"), command=accept).pack(side="right")
        tk.Button(bar, text="Cancel", width=10, command=top.destroy).pack(side="right", padx=8)
        top.bind("<Escape>", lambda e: top.destroy())
        top.bind("<Control-Return>", accept)
        txt.bind("<KeyRelease>", update)
        for v in (fam, size, bold, italic):
            v.trace_add("write", update)
        theme.apply_theme_tree(top, self.pal)
        update()
        top.update_idletasks()
        try:
            root = self.winfo_toplevel()
            top.geometry(f"+{root.winfo_rootx() + max(20, (root.winfo_width() - top.winfo_reqwidth()) // 2)}"
                         f"+{root.winfo_rooty() + 60}")
        except tk.TclError:
            pass
        top.grab_set()
        txt.focus_set()
        self.wait_window(top)
        return dict(result) if result else None

    # ------------------------------------------------------------------ layers panel
    def refresh_layers(self):
        doc = self.doc
        pal = self.pal
        for w in self.rows_frame.winfo_children():
            w.destroy()
        keep = {}
        for i in reversed(range(len(doc.layers))):
            layer = doc.layers[i]
            sel = i == doc.active
            bg = pal["accent"] if sel else pal["surface"]
            fg = pal["accent_fg"] if sel else pal["fg"]
            row = tk.Frame(self.rows_frame, bg=bg, highlightthickness=1, highlightbackground=pal["border"])
            row.pack(fill="x", pady=1)
            var = tk.BooleanVar(value=layer.visible)
            cb = tk.Checkbutton(row, variable=var, bg=bg, fg=pal["fg"], activebackground=bg, activeforeground=pal["fg"],
                                selectcolor=pal["surface"], bd=0, highlightthickness=0, command=lambda i=i, v=var: self.layer_visible(i, v.get()))
            cb.pack(side="left")
            key = (id(layer.image), pal["surface"])
            cached = self._thumbs.get(key)
            if cached is not None and cached[0] is layer.image and not sel:
                ph = cached[1]
            else:
                ph = ImageTk.PhotoImage(layer.thumb(36))
            keep[key] = (layer.image, ph)
            th = tk.Label(row, image=ph, bg=bg, bd=0)
            th.pack(side="left", padx=2, pady=2)
            extra = []
            if layer.opacity < 1:
                extra.append(f"{round(layer.opacity * 100)}%")
            if layer.blend != "normal":
                extra.append(dict(pe.BLENDS)[layer.blend])
            text = layer.name + (("\n" + " · ".join(extra)) if extra else "")
            nm = tk.Label(row, text=text, bg=bg, fg=fg, anchor="w", justify="left", font=("Segoe UI", 9))
            nm.pack(side="left", fill="x", expand=True, padx=4)
            for w in (row, th, nm):
                w.bind("<Button-1>", lambda e, i=i: self.layer_select(i))
                w.bind("<Double-Button-1>", lambda e, i=i: (self.layer_select(i), self.layer_rename()))
                w.bind("<Button-3>", lambda e, i=i: self._layer_popup(e, i))
                for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                    w.bind(seq, self._layers_wheel)
        self._thumbs = keep
        self._sync_layer_props()

    def _sync_layer_props(self):
        layer = self.doc.layer
        self._updating = True
        self.lop_var.set(round(layer.opacity * 100))
        self.lop_label.configure(text=f"{round(layer.opacity * 100)}%")
        self.blend_var.set(dict(pe.BLENDS)[layer.blend])
        self._updating = False

    def _layer_popup(self, e, i):
        self.layer_select(i)
        m = tk.Menu(self, tearoff=0, bg=self.pal["surface"], fg=self.pal["fg"], activebackground=self.pal["accent"],
                    activeforeground=self.pal["accent_fg"], bd=0)
        for label, cmd in (("Rename...", self.layer_rename), ("Duplicate", self.layer_duplicate), ("Merge down", self.layer_merge),
                           ("Delete", self.layer_delete)):
            m.add_command(label=label, command=cmd)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def layer_select(self, i):
        self.commit_pending()
        if 0 <= i < len(self.doc.layers) and i != self.doc.active:
            self.doc.active = i
            self.refresh_layers()

    def layer_visible(self, i, on):
        self.commit_pending()
        self.doc.set_layer(i, visible=bool(on))
        self.changed()

    def layer_new(self):
        self.commit_pending()
        self.doc.add_layer(index=self.doc.active + 1)
        self.changed()

    def layer_duplicate(self):
        self.commit_pending()
        self.doc.duplicate_layer()
        self.changed()

    def layer_delete(self):
        self.apply(self.doc.delete_layer)

    def layer_merge(self):
        self.apply(self.doc.merge_down)

    def layer_move(self, delta):
        self.commit_pending()
        if self.doc.move_layer(delta):
            self.changed()

    def layer_rename(self):
        name = simpledialog.askstring("Rename layer", "Name of the layer:", initialvalue=self.doc.layer.name, parent=self)
        if name and name.strip():
            self.doc.set_layer(self.doc.active, name=name.strip()[:60])
            self.changed()

    def _slider_start(self):
        self.commit_pending()
        self.doc.push_undo()
        self._slider_undo = True

    def _slider_end(self):
        self._slider_undo = False
        self.changed()

    def _layer_opacity(self, value):
        if self._updating:
            return
        v = max(0, min(100, int(float(value))))
        self.lop_label.configure(text=f"{v}%")
        if not self._slider_undo:                       # keyboard / programmatic change: its own undo step
            self.doc.push_undo()
        self.doc.layer.opacity = v / 100.0
        self.doc.touch(None)
        self.refresh()
        if not self._slider_undo:
            self.changed(layers=True)

    def _layer_blend(self, _e=None):
        label = self.blend_var.get()
        key = next((k for k, name in pe.BLENDS if name == label), "normal")
        self.doc.set_layer(self.doc.active, blend=key)
        self.changed()

    # ------------------------------------------------------------------ keeping everything up to date
    def changed(self, layers=True):
        """The picture was changed: redraw and refresh the panels."""
        if not self.alive:
            return
        self.refresh()
        if layers:
            self.refresh_layers()
        self.undo_btn.configure(state="normal" if self.doc.can_undo() else "disabled")
        self.redo_btn.configure(state="normal" if self.doc.can_redo() else "disabled")
        self.update_title()
        self._info()

    def update_title(self):
        t = f"Paint - {self.doc.name()}{' *' if self.doc.dirty else ''}"
        self._tabs_refresh()
        if hasattr(self, "save_btn"):
            self.save_btn.configure(text="Send" if self.projects[self.cur].get("link") else "Save")
        try:
            self.title_label.configure(text=t)
            self.winfo_toplevel().title(f"Toolbox - {t}")
        except tk.TclError:
            pass

    def _info(self, pos=None):
        W, H = self.doc.size
        parts = []
        if pos is not None and 0 <= pos[0] < W and 0 <= pos[1] < H:
            parts.append(f"x {int(pos[0])}  y {int(pos[1])}")
        box = self.doc.selection_box()
        if box:
            parts.append(f"selection {box[2] - box[0]} x {box[3] - box[1]}")
        parts.append(f"{W} x {H} px")
        parts.append(self._pct(self.zoom))
        try:
            self.info.configure(text="    ".join(parts))
        except tk.TclError:
            pass

    def say(self, text):
        try:
            self.status.configure(text=text)
        except tk.TclError:
            pass

    def busy(self, on=True):
        try:
            self.winfo_toplevel().configure(cursor="watch" if on else "")
            self.update_idletasks()
        except tk.TclError:
            pass

    def remember(self, **kw):
        self.cfg.update(kw)
        self.cfg["sizes"] = dict(self.sizes)
        save_config({SETTINGS_KEY: self.cfg})

    def last_dir(self):
        d = self.cfg.get("dir")
        return d if d and Path(d).is_dir() else str(Path.home())

    def apply(self, fn, *args, refit=False):
        """Run an engine change and refresh; shows friendly messages instead of crashing."""
        self.commit_pending()
        try:
            fn(*args)
        except pe.PaintError as exc:
            messagebox.showwarning("Paint", str(exc), parent=self)
            return False
        except Exception as exc:                        # noqa: BLE001
            log_error()
            messagebox.showwarning("Paint", f"Something went wrong: {exc}", parent=self)
            return False
        if refit:
            self.fit()
        self._pixel_resized()
        self.changed()
        return True

    # ------------------------------------------------------------------ file
    def confirm_discard(self):
        """True when it's fine to close Paint (every unsaved picture was saved, or the user doesn't care)."""
        self.commit_pending()
        for i in range(len(self.projects)):
            if self.projects[i]["doc"].dirty:
                self.switch_project(i)
                if not self._confirm_project(i):
                    return False
        return self.animation.confirm_discard() and self.sprites.confirm_discard(closing=True)

    confirm_close = confirm_discard

    def _confirm_project(self, i):
        """One picture: True when it can be closed (saved or thrown away on purpose)."""
        doc = self.projects[i]["doc"]
        if not doc.dirty:
            return True
        ans = messagebox.askyesnocancel("Unsaved changes", f"Save your changes to {doc.name()} first?", parent=self)
        if ans is None:
            return False
        return self.save() if ans else True

    def needs_saving(self):
        return any(p["doc"].dirty for p in getattr(self, "projects", [])) or (
            hasattr(self, "animation") and self.animation.needs_saving())

    def save_for_close(self):
        if not self.needs_saving():
            return True
        self.commit_pending()
        for i in range(len(self.projects)):
            if self.projects[i]["doc"].dirty:
                self.switch_project(i)
                if not (self.save() and not self.doc.dirty):
                    return False
        return self.animation.save_for_close()

    def go_back(self):
        if self.keep_alive:                 # "keep this tool open" is on: just show the menu, nothing is closed
            self.on_back()
            return
        if not self.confirm_discard():
            return
        self._unbind_keys()
        super().go_back()

    def destroy(self):
        self._unbind_keys()
        self.alive = False
        if self._draw_job is not None:
            try:
                self.after_cancel(self._draw_job)
            except tk.TclError:
                pass
        super().destroy()

    def _set_doc(self, doc):
        """Show `doc` as the picture of the current tab."""
        self.projects[self.cur]["doc"] = doc
        self._load_project(self.cur, fit=True)

    # ------------------------------------------------------------------ several pictures at once
    MAX_PROJECTS = 12

    def _load_project(self, i, fit=False):
        p = self.projects[i]
        self.cur = i
        self.doc = p["doc"]
        if hasattr(self, "codes_btn"):
            self.codes_btn.configure(text="\u25a6 Read codes")
        self.op = None
        self.last_pt = None
        self._lock = None
        self._thumbs = {}
        if fit or p["zoom"] is None:
            self.fit()
        else:
            self.zoom, self.sx, self.sy = p["zoom"], p["sx"], p["sy"]
            self.zoom_var.set(self._pct(self.zoom))
        self._pixel_resized()
        self.changed()

    def _stash_view(self):
        p = self.projects[self.cur]
        p["zoom"], p["sx"], p["sy"] = self.zoom, self.sx, self.sy

    def switch_project(self, i):
        if not (0 <= i < len(self.projects)) or i == self.cur:
            return
        self.commit_pending()
        self._stash_view()
        self._load_project(i)

    def next_project(self, step=1):
        if len(self.projects) > 1:
            self.switch_project((self.cur + step) % len(self.projects))

    def add_project(self, doc):
        """A new tab for `doc`; False (with a message) when too many pictures are open."""
        if len(self.projects) >= self.MAX_PROJECTS:
            messagebox.showinfo("Paint", f"{self.MAX_PROJECTS} pictures are open already - close one first.", parent=self)
            return False
        self.commit_pending()
        self._stash_view()
        self.projects.append({"doc": doc, "zoom": None, "sx": 0.0, "sy": 0.0})
        self._load_project(len(self.projects) - 1, fit=True)
        return True

    def _is_blank(self, doc):
        return not doc.dirty and not doc.path and not doc.can_undo() and len(doc.layers) == 1

    def close_project(self, i=None):
        i = self.cur if i is None else i
        if not (0 <= i < len(self.projects)):
            return False
        if i != self.cur:
            self.switch_project(i)
        self.commit_pending()
        if not self._confirm_project(i):
            return False
        if len(self.projects) == 1:                    # the last one: start again with an empty picture
            self.projects[0] = {"doc": pe.PaintDocument(1024, 700), "zoom": None, "sx": 0.0, "sy": 0.0}
            self._load_project(0, fit=True)
            return True
        del self.projects[i]
        self._load_project(min(i, len(self.projects) - 1))
        return True

    def close_others(self, keep):
        doc = self.projects[keep]["doc"]
        for p in [p for p in self.projects if p["doc"] is not doc]:
            if not self.close_project(self.projects.index(p)):
                break
        self.switch_project(next((n for n, p in enumerate(self.projects) if p["doc"] is doc), 0))

    def _tabs_refresh(self):
        tb = getattr(self, "tabbar", None)
        if tb is None:
            return
        try:
            for w in tb.winfo_children():
                w.destroy()
            self._tab_widgets, self._tab_main, self._hot_tab = {}, {}, None
            for i, p in enumerate(self.projects):
                active = i == self.cur
                d = p["doc"]
                label = (d.name() + (" *" if d.dirty else ""))
                if len(label) > 22:
                    label = label[:20] + "…"
                fr = tk.Frame(tb)
                fr.pack(side="left", padx=(0, 3))
                b = tk.Button(fr, text=label, padx=8, pady=2, font=("Segoe UI", 9, "bold" if active else "normal"),
                              command=lambda i=i: self.switch_project(i))
                b.pack(side="left")
                x = tk.Button(fr, text="✕", padx=4, pady=2, font=("Segoe UI", 8), command=lambda i=i: self.close_project(i))
                x.pack(side="left", padx=(1, 0))
                self._tab_widgets.update({fr: i, b: i, x: i})
                self._tab_main[i] = b
                b.bind("<ButtonPress-1>", lambda e, i=i: self._tab_press(e, i), add="+")
                b.bind("<B1-Motion>", lambda e, i=i: self._tab_motion_drag(e, i), add="+")
                b.bind("<ButtonRelease-1>", lambda e, i=i: self._tab_drop(e, i), add="+")
                for w in (b, x):
                    theme._style_button(w, self.pal)
                    w.bind("<Button-3>", lambda e, i=i: self._tab_popup(e, i), add="+")
                    w.bind("<ButtonRelease-2>", lambda e, i=i: self.close_project(i), add="+")
            b = tk.Button(tb, text="+", padx=8, pady=2, command=self.new_dialog)
            b.pack(side="left")
            theme._style_button(b, self.pal)
        except tk.TclError:
            pass

    def _tab_popup(self, e, i):
        m = tk.Menu(self, tearoff=0, bg=self.pal["surface"], fg=self.pal["fg"], activebackground=self.pal["accent"],
                    activeforeground=self.pal["accent_fg"], bd=0)
        m.add_command(label="Save", command=lambda: (self.switch_project(i), self.save()))
        m.add_command(label="Save as...", command=lambda: (self.switch_project(i), self.save_as()))
        m.add_separator()
        m.add_command(label="Close", command=lambda: self.close_project(i))
        m.add_command(label="Close the other pictures", command=lambda: self.close_others(i),
                      state="normal" if len(self.projects) > 1 else "disabled")
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    # ----- moving pixels between open pictures
    def _others(self):
        return [(i, p["doc"]) for i, p in enumerate(self.projects) if i != self.cur]

    def _fill_send_menu(self, menu, cut):
        menu.delete(0, "end")
        others = self._others()
        if not others:
            menu.add_command(label="(open another picture first)", state="disabled")
            return
        for i, d in others:
            menu.add_command(label=f"{i + 1}.  {d.name()}", command=lambda i=i: self.send_to(i, cut))

    def send_to(self, target, cut=False):
        """Copy (or cut) the selected pixels - the whole layer when nothing is selected - into another open picture."""
        if not (0 <= target < len(self.projects)) or target == self.cur:
            return False
        self.commit_pending()
        try:
            img, pos = self.doc.copy_pixels(False)
        except Exception as exc:                        # noqa: BLE001
            self.say(f"Could not copy: {exc}")
            return False
        return self._deliver(target, img, pos, cut=cut)

    def drag_picture_to(self, source, target):
        """A picture tab was dropped on another one: put the whole picture (all visible layers, transparency kept) on a
        new layer of the other picture."""
        if not (0 <= source < len(self.projects) and 0 <= target < len(self.projects)) or source == target:
            return False
        self.commit_pending()
        try:
            img = self.projects[source]["doc"].flat().convert("RGBA")
        except Exception as exc:                        # noqa: BLE001
            self.say(f"Could not copy: {exc}")
            return False
        return self._deliver(target, img, (0, 0))

    def _deliver(self, target, img, pos, cut=False):
        if img.getchannel("A").getbbox() is None:
            self.say("There is nothing to copy there (the selected part is empty).")
            return False
        src = self.doc
        tdoc = self.projects[target]["doc"]
        W, H = tdoc.size
        if img.width > W or img.height > H:
            if not messagebox.askyesno("Bigger than the picture", f"This is bigger than {tdoc.name()}.\n\nMake that canvas bigger to fit it?", parent=self):
                return False
            try:
                self.switch_project(target)
                self.apply(self.doc.resize_canvas, max(W, img.width), max(H, img.height), "tl", refit=True)
                self.switch_project(self.projects.index(next(p for p in self.projects if p["doc"] is src)))
            except StopIteration:
                return False
        try:
            tdoc.paste_image(img, (max(0, min(pos[0], tdoc.width - 1)), max(0, min(pos[1], tdoc.height - 1))))
        except pe.PaintError as exc:
            messagebox.showwarning("Paint", str(exc), parent=self)
            return False
        self.clip_image = (img, pos)
        name = tdoc.name()
        if cut:
            self.delete_pixels()
        self.switch_project(target)
        self.set_tool("move", say=False)
        self.say(f"{'Cut' if cut else 'Copied'} {img.width} x {img.height} px to {name} (on a new layer - drag it with the Move tool).")
        return True

    # ----- dragging onto the picture tabs
    def _tab_under(self, xroot, yroot):
        """Index of the picture tab under the screen point, or None."""
        try:
            w = self.winfo_containing(int(xroot), int(yroot))
        except (tk.TclError, KeyError):
            return None
        reg = getattr(self, "_tab_widgets", {})
        while w is not None:
            if w in reg:
                return reg[w]
            if w is self:
                break
            w = getattr(w, "master", None)
        return None

    def _tab_hot(self, idx):
        """Light up the tab a drag would land on (None = none)."""
        old = getattr(self, "_hot_tab", None)
        if old == idx:
            return
        self._hot_tab = idx
        for i, btn in getattr(self, "_tab_main", {}).items():
            try:
                if i == idx:
                    btn.configure(bg=self.pal["accent"], fg=self.pal["accent_fg"])
                elif i == old:
                    theme._style_button(btn, self.pal)
            except tk.TclError:
                pass

    def _tab_press(self, e, i):
        self._tabdrag = {"i": i, "x": e.x_root, "y": e.y_root, "on": False}

    def _tab_motion_drag(self, e, i):
        d = getattr(self, "_tabdrag", None)
        if not d or d["i"] != i:
            return None
        if not d["on"] and abs(e.x_root - d["x"]) + abs(e.y_root - d["y"]) < 8:
            return None
        d["on"] = True
        hit = self._tab_under(e.x_root, e.y_root)
        self._tab_hot(hit if hit is not None and hit != i else None)
        try:
            e.widget.configure(cursor="plus" if hit not in (None, i) else "hand2")
        except tk.TclError:
            pass
        return "break"

    def _tab_drop(self, e, i):
        d, self._tabdrag = getattr(self, "_tabdrag", None), None
        if not d or not d["on"]:
            return None
        self._tab_hot(None)
        try:
            e.widget.configure(cursor="")
        except tk.TclError:
            pass
        hit = self._tab_under(e.x_root, e.y_root)
        if hit is not None and hit != i:
            self.drag_picture_to(i, hit)
        return "break"

    def selection_popup(self, e):
        """Right-click menu of the selection / move tools."""
        pal = self.pal
        m = tk.Menu(self, tearoff=0, bg=pal["surface"], fg=pal["fg"], activebackground=pal["accent"],
                    activeforeground=pal["accent_fg"], bd=0)
        m.add_command(label="Cut", command=self.cut)
        m.add_command(label="Copy", command=self.copy)
        m.add_command(label="Paste", command=self.paste)
        m.add_command(label="Delete", command=self.delete_pixels)
        m.add_separator()
        others = self._others()
        for label, cut in (("Copy to", False), ("Cut to", True)):
            sub = tk.Menu(m, tearoff=0, bg=pal["surface"], fg=pal["fg"], activebackground=pal["accent"],
                          activeforeground=pal["accent_fg"], bd=0)
            self._fill_send_menu(sub, cut)
            m.add_cascade(label=f"{label} another open picture", menu=sub, state="normal" if others else "disabled")
        m.add_separator()
        m.add_command(label="Select all", command=self.select_all)
        m.add_command(label="Deselect", command=self.deselect)
        self._last_popup = m
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def new_dialog(self):
        got = ask_form(self, "New picture", [
            ("w", "entry", "Width (pixels):", self.cfg.get("new_w", 1024), None),
            ("h", "entry", "Height (pixels):", self.cfg.get("new_h", 700), None),
            ("bg", "combo", "Background:", self.cfg.get("new_bg", "Transparent"),
             ["Transparent", "White", "Black", "Main colour", "Second colour"]),
            ("note", "note", "A transparent background shows as a grey/white checkerboard and is kept when you save as PNG, WebP or ICO.", "", None),
        ], ok="Create", pal=self.pal)
        if not got:
            return
        try:
            w, h = int(float(got["w"])), int(float(got["h"]))
            bg = {"Transparent": None, "White": (255, 255, 255), "Black": (0, 0, 0),
                  "Main colour": self.primary, "Second colour": self.secondary}[got["bg"]]
            doc = pe.PaintDocument(w, h, bg)
        except ValueError:
            messagebox.showwarning("Paint", "Please type the width and height as whole numbers.", parent=self)
            return
        except pe.PaintError as exc:
            messagebox.showwarning("Paint", str(exc), parent=self)
            return
        self.remember(new_w=w, new_h=h, new_bg=got["bg"])
        if self._is_blank(self.doc) and len(self.projects) == 1:
            self._set_doc(doc)
        elif not self.add_project(doc):
            return
        self.say(f"New picture {w} x {h}.")

    def open_dialog(self):
        path = filedialog.askopenfilename(parent=self, title="Open a picture", initialdir=self.last_dir(), filetypes=pe.OPEN_TYPES)
        if path:
            self.open_path(path)

    def open_file(self, path):
        """From Explorer's right-click Toolbox menu."""
        return self.open_path(path)

    def import_cutout(self, path):
        """A picture from another tool (a background cutout): it becomes the picture when Paint's is still empty, else a
        new layer on top, transparent parts staying transparent. True when it is in."""
        try:
            doc = pe.open_document(path)
        except pe.PaintError as exc:
            messagebox.showwarning("Paint", str(exc), parent=self)
            return False
        except Exception:                               # noqa: BLE001
            log_error()
            return False
        imported = self.__dict__.setdefault("_imported_docs", set())
        if self._is_blank(self.doc) and id(self.doc) not in imported:
            self._set_doc(doc)
            imported.add(id(doc))
            self.say(f"{Path(path).name} is open.")
            return True
        before = len(self.doc.layers)
        self.put_picture(doc.merged_image(), (0, 0), Path(path).stem)
        return len(self.doc.layers) > before

    def open_path(self, path):
        try:
            same = os.path.normcase(os.path.abspath(path))
            for i, p in enumerate(self.projects):
                if p["doc"].path and os.path.normcase(os.path.abspath(p["doc"].path)) == same:
                    self.switch_project(i)
                    self.say(f"{Path(path).name} is open already.")
                    return
        except (OSError, ValueError):
            pass
        self.busy()
        try:
            doc = pe.open_document(path)
        except pe.PaintError as exc:
            self.busy(False)
            messagebox.showwarning("Paint", str(exc), parent=self)
            return
        except Exception as exc:                        # noqa: BLE001
            self.busy(False)
            log_error()
            messagebox.showwarning("Paint", f"Could not open this picture: {exc}", parent=self)
            return
        self.busy(False)
        self.remember(dir=str(Path(path).parent))
        if self._is_blank(self.doc):
            self._set_doc(doc)                          # an untouched empty picture is simply replaced
        elif not self.add_project(doc):
            return
        self.say(f"Opened {Path(path).name} ({doc.width} x {doc.height}, {len(doc.layers)} layer{'s' if len(doc.layers) != 1 else ''}).")
        self.read_codes(quiet=True)

    def read_codes(self, quiet=False):
        """Look for QR codes / barcodes in the picture; quiet = only show the count on the button (no window)."""
        doc = self.doc

        def done(codes):
            if doc is not self.doc:
                return
            self.codes_btn.configure(text=f"\u25a6 {codeview.label(len(codes)).replace(' found', '')}" if codes else "\u25a6 Read codes")
            if codes and not quiet:
                codeview.show(self, codes)
            elif not codes and not quiet:
                self.say("No QR code or barcode found in this picture.")
        try:
            img = doc.merged_image()
        except Exception:                                   # noqa: BLE001
            return
        codeview.scan_async(self, img, done, thorough=not quiet)

    # ------------------------------------------------------------------ pictures drawn for the Animation / Sprite sheet tabs
    def paint_active(self):
        """True while the Paint tab (not Sprite sheet / Animation) is showing: the drawing keys only work there."""
        try:
            return self.mode_nb.select() == str(self.paint_frame)
        except (AttributeError, tk.TclError):
            return True

    def show_mode(self, tab):
        try:
            self.mode_nb.select(tab)
        except tk.TclError:
            pass

    def open_linked(self, title, size, layers, deliver, what, back=None):
        """Open a new picture tab for another tab of Paint. `layers` = [(name, picture, opacity, is_guide)] bottom first;
        the last one that is not a guide is drawn on. Guides (the faded last frame ...) are for tracing only: saving
        (Send / Ctrl+S) merges everything else and gives it to `deliver(picture)`, which returns True when it took it."""
        try:
            doc = pe.PaintDocument(*size)
        except pe.PaintError as exc:
            messagebox.showwarning("Paint", str(exc), parent=self)
            return False
        doc.layers = []
        for name, img, opacity, _guide in layers:
            img = img.convert("RGBA")
            if img.size != doc.size:
                canvas = Image.new("RGBA", doc.size, (0, 0, 0, 0))
                canvas.paste(img, (0, 0))
                img = canvas
            doc.layers.append(pe.Layer(name, img.copy(), True, opacity))
        doc.active = max([i for i, l in enumerate(layers) if not l[3]] or [0])
        doc.title = title
        if not self.add_project(doc):
            return False
        self.projects[self.cur]["link"] = {"deliver": deliver, "what": what, "back": back,
                                          "guides": {l[0] for l in layers if l[3]}}
        self.show_mode(self.paint_frame)
        self.update_title()
        self.say("%s - press Send (Ctrl+S) to put it back into the %s. The faded layers are only there to trace." % (title, what)
                 if any(l[3] for l in layers) else "%s - press Send (Ctrl+S) to put it back into the %s." % (title, what))
        return True

    def _send_linked(self, link):
        self.commit_pending()
        doc = self.doc
        img = doc.merged_without(link["guides"])
        if not link["deliver"](img):
            return False
        doc.dirty = False
        self.close_project(self.cur)
        return True

    def save(self):
        doc = self.doc
        link = self.projects[self.cur].get("link")
        if link:
            return self._send_linked(link)
        if not doc.path:
            return self.save_as()
        ext = Path(doc.path).suffix.lower()
        if len(doc.layers) > 1 and ext != ".ora":
            ans = messagebox.askyesnocancel(
                "Several layers",
                f"This picture has {len(doc.layers)} layers, and a {ext.lstrip('.').upper() or 'plain'} file can't keep them.\n\n"
                "Yes = save as a layered picture (.ora)\nNo = save the merged picture to the file anyway", parent=self)
            if ans is None:
                return False
            if ans:
                return self.save_as(force_ext=".ora")
            return self._write(doc.path, adopt=False)
        return self._write(doc.path)

    def save_as(self, force_ext=None):
        doc = self.doc
        base = Path(doc.path).stem if doc.path else "picture"
        ext = force_ext or (".ora" if len(doc.layers) > 1 else ".png")
        types = [t for t in pe.SAVE_TYPES if t[1] == f"*{ext}"] + [t for t in pe.SAVE_TYPES if t[1] != f"*{ext}"]
        path = filedialog.asksaveasfilename(parent=self, title="Save the picture", initialdir=self.last_dir(),
                                            initialfile=base + ext, defaultextension=ext, filetypes=types)
        if not path:
            return False
        e = Path(path).suffix.lower()
        adopt = e == ".ora" or len(doc.layers) == 1
        return self._write(path, adopt=adopt)

    def _write(self, path, adopt=True):
        self.commit_pending()
        self.busy()
        try:
            pe.save_document(self.doc, path, (255, 255, 255), adopt=adopt)
        except pe.PaintError as exc:
            self.busy(False)
            messagebox.showwarning("Paint", str(exc), parent=self)
            return False
        except Exception as exc:                        # noqa: BLE001
            self.busy(False)
            log_error()
            messagebox.showwarning("Paint", f"Could not save: {exc}", parent=self)
            return False
        self.busy(False)
        self.remember(dir=str(Path(path).parent))
        ext = Path(path).suffix.lower()
        note = ""
        if ext in pe.FLAT_ONLY:
            note = "  (transparent areas became white)"
        elif not adopt:
            note = "  (merged copy - your layers are still in the open picture; save as .ora to keep them)"
        self.say(f"Saved {Path(path).name}{note}")
        self.changed()
        return True

    def layer_from_file(self):
        path = filedialog.askopenfilename(parent=self, title="Add a picture as a layer", initialdir=self.last_dir(),
                                          filetypes=[t for t in pe.OPEN_TYPES if t[1] != "*.ora"])
        if not path:
            return
        try:
            other = pe.open_document(path)
        except pe.PaintError as exc:
            messagebox.showwarning("Paint", str(exc), parent=self)
            return
        self.put_picture(other.merged_image(), (0, 0), Path(path).stem)

    def put_picture(self, img, pos, name=None):
        """A picture on its own new layer (the canvas can grow to fit it)."""
        self.commit_pending()
        W, H = self.doc.size
        if img.width > W or img.height > H:
            if messagebox.askyesno("Bigger than the picture", "This picture is bigger than the canvas.\n\nMake the canvas bigger to fit it?", parent=self):
                self.apply(self.doc.resize_canvas, max(W, img.width), max(H, img.height), "tl", refit=True)
        try:
            self.doc.layer_from_picture(img, pos, name)
        except pe.PaintError as exc:
            messagebox.showwarning("Paint", str(exc), parent=self)
            return
        self.set_tool("move", say=False)
        self.changed()
        self.say("Added as a new layer - use the Move tool to position it.")

    # ------------------------------------------------------------------ edit
    def undo(self):
        self.commit_pending()
        if self.doc.undo():
            self.changed()
            self.say("Undone.")

    def redo(self):
        self.commit_pending()
        if self.doc.redo():
            self.changed()
            self.say("Redone.")

    def copy(self, merged=False):
        self.commit_pending()
        try:
            img, pos = self.doc.copy_pixels(merged)
        except Exception as exc:                        # noqa: BLE001
            self.say(f"Could not copy: {exc}")
            return False
        if img.getchannel("A").getbbox() is None:
            self.say("There is nothing to copy there (the selected part is empty).")
            return False
        self.clip_image = (img, pos)
        self.clip_seq = _clip_set_image(img, int(self.winfo_id()))
        self.say(f"Copied {img.width} x {img.height} px.")
        return True

    def cut(self):
        if self.copy():
            self.delete_pixels()

    def paste(self):
        self.commit_pending()
        internal = self.clip_image is not None and (self.clip_seq is None or _clip_seq() == self.clip_seq)
        if internal:
            img = self.clip_image[0]                    # our own copy keeps its transparency exactly
        else:
            img = _clip_get_image()
            if img is None and self.clip_image is not None:
                img = self.clip_image[0]
        if img is None:
            self.say("There is no picture on the clipboard.")
            return
        ix0, iy0 = self._geom()[:2]
        pos = (max(0, min(round(ix0) + 10, self.doc.width - 1)), max(0, min(round(iy0) + 10, self.doc.height - 1)))
        W, H = self.doc.size
        if img.width > W or img.height > H:
            if messagebox.askyesno("Bigger than the picture", "The pasted picture is bigger than the canvas.\n\nMake the canvas bigger to fit it?", parent=self):
                self.apply(self.doc.resize_canvas, max(W, img.width), max(H, img.height), "tl", refit=True)
        self.doc.paste_image(img, pos)
        self.set_tool("move", say=False)
        self.changed()
        self.say("Pasted on a new layer - drag it with the Move tool.")

    def delete_pixels(self):
        self.apply(self.doc.clear_pixels)

    def select_all(self):
        self.apply(self.doc.select_all)

    def deselect(self):
        self.apply(self.doc.deselect)

    def invert_selection(self):
        self.apply(self.doc.invert_selection)

    def crop_selection(self):
        self.apply(self.doc.crop_to_selection, refit=True)

    # ------------------------------------------------------------------ image / layer / effects dialogs
    def resize_dialog(self):
        W, H = self.doc.size
        got = ask_form(self, "Resize picture", [
            ("w", "entry", "Width (pixels):", W, None), ("h", "entry", "Height (pixels):", H, None),
            ("keep", "check", "Keep the proportions (the height follows the width)", True, None),
            ("note", "note", "This scales every layer. To add or remove empty space instead, use Canvas size.", "", None),
        ], ok="Resize", pal=self.pal)
        if not got:
            return
        try:
            w, h = int(float(got["w"])), int(float(got["h"]))
            if got["keep"]:
                if w != W:
                    h = max(1, round(w * H / W))
                else:
                    w = max(1, round(h * W / H))
        except ValueError:
            messagebox.showwarning("Paint", "Please type the size as whole numbers.", parent=self)
            return
        self.apply(self.doc.resize_image, w, h, refit=True)

    def canvas_dialog(self):
        W, H = self.doc.size
        got = ask_form(self, "Canvas size", [
            ("w", "entry", "Width (pixels):", W, None), ("h", "entry", "Height (pixels):", H, None),
            ("a", "combo", "Keep the picture at:", "Top left", [n for n, _ in ANCHORS]),
            ("note", "note", "Bigger = new empty (transparent) space. Smaller = the edges are cut off.", "", None),
        ], ok="OK", pal=self.pal)
        if not got:
            return
        try:
            w, h = int(float(got["w"])), int(float(got["h"]))
        except ValueError:
            messagebox.showwarning("Paint", "Please type the size as whole numbers.", parent=self)
            return
        self.apply(self.doc.resize_canvas, w, h, dict(ANCHORS)[got["a"]], refit=True)

    def layer_rotate(self):
        got = ask_form(self, "Rotate layer", [("deg", "entry", "Degrees (clockwise):", "15", None)], ok="Rotate", pal=self.pal)
        if got:
            try:
                self.apply(self.doc.transform_layer, float(got["deg"]), 1.0)
            except ValueError:
                messagebox.showwarning("Paint", "Please type a number.", parent=self)

    def layer_scale(self):
        got = ask_form(self, "Scale layer", [("pct", "entry", "Size in percent:", "50", None)], ok="Scale", pal=self.pal)
        if got:
            try:
                pct = float(got["pct"])
                if pct <= 0 or pct > 1000:
                    raise ValueError
                self.apply(self.doc.transform_layer, 0.0, pct / 100.0)
            except ValueError:
                messagebox.showwarning("Paint", "Please type a percentage between 1 and 1000.", parent=self)

    def effect(self, kind, ask=None):
        amount = 0.0
        if ask:
            got = ask_form(self, "Effect", [("v", "entry", ask + ":", "20", None)], ok="Apply", pal=self.pal)
            if not got:
                return
            try:
                amount = float(got["v"])
            except ValueError:
                messagebox.showwarning("Paint", "Please type a number.", parent=self)
                return
        self.apply(self.doc.adjust, kind, amount)

    # ------------------------------------------------------------------ keys
    def _bind_keys(self):
        top = self.winfo_toplevel()

        def typing():
            try:
                return top.focus_get().winfo_class() in ("Entry", "Text", "TEntry", "Spinbox", "TCombobox", "TSpinbox")
            except (AttributeError, KeyError, tk.TclError):
                return False

        def bind(seq, fn, always=False):
            def run(e):
                if not self.winfo_exists() or not self.winfo_ismapped() or not self.is_foreground() or not self.paint_active():
                    return None
                if not always and typing():
                    return None
                fn()
                return "break"
            self._key_ids.append((seq, top.bind(seq, run, add="+")))

        bind("<Control-n>", self.new_dialog, True)
        bind("<Control-o>", self.open_dialog, True)
        bind("<Control-w>", self.close_project, True)
        bind("<Control-Tab>", lambda: self.next_project(1), True)
        bind("<Control-Shift-Tab>", lambda: self.next_project(-1), True)
        bind("<Control-s>", self.save, True)
        bind("<Control-Shift-S>", self.save_as, True)
        bind("<Control-z>", self.undo)
        bind("<Control-y>", self.redo)
        bind("<Control-Shift-Z>", self.redo)
        bind("<Control-c>", self.copy)
        bind("<Control-Shift-C>", lambda: self.copy(merged=True))
        bind("<Control-x>", self.cut)
        bind("<Control-v>", self.paste)
        bind("<Control-a>", self.select_all)
        bind("<Control-d>", self.deselect)
        bind("<Control-i>", self.invert_selection)
        bind("<Delete>", self.delete_pixels)
        bind("<Escape>", self._escape)
        bind("<bracketleft>", lambda: self._bump_size(-1))
        bind("<bracketright>", lambda: self._bump_size(1))
        bind("<Control-plus>", lambda: self.zoom_step(1))
        bind("<Control-equal>", lambda: self.zoom_step(1))
        bind("<Control-minus>", lambda: self.zoom_step(-1))
        bind("<Control-0>", self.fit)
        bind("<x>", self._swap_colors)
        for key, tool in KEYS.items():
            bind(f"<Key-{key}>", lambda t=tool: self.set_tool(t))
        for seq, fn in (("<KeyPress>", self._key_down), ("<KeyRelease>", self._key_up), ("<FocusOut>", self._keys_cleared)):
            self._key_ids.append((seq, top.bind(seq, fn, add="+")))
        self._key_ids.append(("<KeyPress-space>", top.bind("<KeyPress-space>", self._space_down, add="+")))
        self._key_ids.append(("<KeyRelease-space>", top.bind("<KeyRelease-space>", self._space_up, add="+")))

    def _space_down(self, e):
        try:
            typing = self.winfo_toplevel().focus_get().winfo_class() in ("Entry", "Text", "TEntry", "Spinbox", "TCombobox", "TSpinbox")
        except (AttributeError, KeyError, tk.TclError):
            typing = False
        if self.winfo_ismapped() and not typing and self.is_foreground() and self.paint_active():
            self.space = True

    def _space_up(self, _e):
        self.space = False

    def _unbind_keys(self):
        try:
            top = self.winfo_toplevel()
            for seq, fid in self._key_ids:
                top.unbind(seq, fid)
        except tk.TclError:
            pass
        self._key_ids = []

    def _escape(self):
        if self.op is not None:
            self.commit_pending()
        elif self.doc.selection is not None:
            self.deselect()

    def _bump_size(self, d):
        t = self.tool.get()
        if t in SIZE_TOOLS:
            cur = self.size_now()
            step = 1 if cur < 10 else (2 if cur < 30 else 5)
            self.size_var.set(max(1, min(500, cur + d * step)))

    def _swap_colors(self):
        self.primary, self.secondary = self.secondary, self.primary
        self._colors_changed()
