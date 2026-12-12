"""Sharp rendering on 4K / high-DPI screens.

Without this Windows draws Toolbox at normal size and then stretches the picture (blurry on a 4K monitor).
`enable()` tells Windows that Toolbox draws itself at the real pixel size, and then every size written in pixels
(spacing, wrap widths, the start-up window, tile sizes ...) is multiplied by `SCALE` so the layout keeps the same
proportions as the text, which Tk already scales by itself.

On a normal screen SCALE is 1.0 and nothing in here changes anything."""
import os
import sys
import tkinter as tk

SCALE = 1.0                    # real pixels per "96 dpi pixel" (2.0 on a 4K screen with Windows scaling at 200%)
ENABLED = False                # Toolbox was switched to sharp rendering this run
_INSTALLED = False
_ORIG = {}

ENV_SCALE = "TOOLBOX_UI_SCALE"        # for tests / troubleshooting: force a scale (1 - 4)
SETTING_KEY = "sharp_ui"              # Settings > Size & text switch (restart needed); on by default
MIN_SCALE, MAX_SCALE = 1.0, 4.0


def _is_windows():
    return sys.platform.startswith("win")


def system_dpi():
    """The dpi Windows uses for the whole screen (96 = 100%), or 96 when it cannot be read."""
    if not _is_windows():
        return 96
    try:
        import ctypes
        user32 = ctypes.windll.user32
        try:
            dpi = int(user32.GetDpiForSystem())
            if dpi > 0:
                return dpi
        except (AttributeError, OSError):
            pass
        hdc = user32.GetDC(0)
        try:
            return int(ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)) or 96          # LOGPIXELSX
        finally:
            user32.ReleaseDC(0, hdc)
    except Exception:                                    # noqa: BLE001 - never stop Toolbox from starting
        return 96


def _declare_aware():
    """Tell Windows Toolbox handles the screen's real pixels itself (system-wide dpi: the same on every monitor)."""
    import ctypes
    try:
        if ctypes.windll.shcore.SetProcessDpiAwareness(1) in (0, -2147024891):     # ok / already set
            return True
    except (AttributeError, OSError):
        pass
    try:
        return bool(ctypes.windll.user32.SetProcessDPIAware())
    except (AttributeError, OSError):
        return False


def enable(on=True):
    """Call once, before the first window is made. Returns the scale in use."""
    global SCALE, ENABLED
    forced = os.environ.get(ENV_SCALE, "").strip()
    if forced:
        try:
            SCALE = max(MIN_SCALE, min(MAX_SCALE, float(forced)))
        except ValueError:
            SCALE = 1.0
        ENABLED = SCALE > 1.0
        return SCALE
    SCALE, ENABLED = 1.0, False
    if on and _is_windows():
        try:
            if _declare_aware():
                SCALE = max(MIN_SCALE, min(MAX_SCALE, system_dpi() / 96.0))
                ENABLED = True
        except Exception:                                # noqa: BLE001
            SCALE, ENABLED = 1.0, False
    return SCALE


def setting_on(config=None):
    """Is sharp rendering switched on (the default)?"""
    try:
        if config is None:
            from toolbox_app.core import load_config
            config = load_config()
        return bool((config.get("settings") or {}).get(SETTING_KEY, True))
    except Exception:                                    # noqa: BLE001
        return True


def px(value):
    """A size written for a 100% screen, as real pixels on this one."""
    if SCALE == 1.0:
        return value
    return int(round(value * SCALE))


def scale_canvas(canvas):
    """A canvas that was drawn for a 100% screen, made as big as this one: positions, line widths, wrap widths and the pixel
    font sizes (negative sizes) of everything on it are multiplied by SCALE. Point sizes already follow Tk's own scaling."""
    if SCALE == 1.0:
        return
    try:
        items = canvas.find_all()
        canvas.scale("all", 0, 0, SCALE, SCALE)
        for item in items:
            kind = canvas.type(item)
            if kind == "text":
                try:
                    font = canvas.itemcget(item, "font")
                    parts = canvas.tk.splitlist(font)
                    if len(parts) >= 2 and int(parts[1]) < 0:
                        parts = list(parts)
                        parts[1] = str(int(round(int(parts[1]) * SCALE)))
                        canvas.itemconfigure(item, font=tuple(parts))
                    w = float(canvas.itemcget(item, "width") or 0)
                    if w:
                        canvas.itemconfigure(item, width=int(round(w * SCALE)))
                except (tk.TclError, ValueError):
                    pass
            elif kind in ("line", "rectangle", "oval", "polygon", "arc"):
                try:
                    w = float(canvas.itemcget(item, "width") or 0)
                    if w > 0:
                        canvas.itemconfigure(item, width=max(1, int(round(w * SCALE))))
                except (tk.TclError, ValueError):
                    pass
    except tk.TclError:
        pass


def apply(root):
    """After the first window exists: make Tk's point sizes follow the same scale."""
    if SCALE <= 1.0 or not ENABLED:
        return
    forced = os.environ.get(ENV_SCALE, "").strip()
    if forced or not _is_windows():
        try:
            root.tk.call("tk", "scaling", SCALE * 96.0 / 72.0)         # Windows does this itself; tests ask for it
        except tk.TclError:
            pass
    install()


# ------------------------------------------------------------------------------ pixel options of widgets
_PIXEL_PAIRS = ("padx", "pady", "ipadx", "ipady")             # always pixels (widget options and pack / grid options)
_BOX_CLASSES = ("Frame", "Toplevel", "Labelframe", "LabelFrame", "Scrollbar")      # width / height are pixels there
_NEVER = ("Canvas",)                                                # drawn at fixed coordinates: keeps its own size


def _scale_value(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return int(round(v * SCALE)) if v else v
    if isinstance(v, (tuple, list)) and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
        return type(v)(int(round(x * SCALE)) if x else x for x in v) if isinstance(v, tuple) else \
            [int(round(x * SCALE)) if x else x for x in v]
    return v


def _scaled_dict(widget, cnf, kw=None):
    """cnf / kw with the pixel options multiplied. Returns (cnf, kw)."""
    names = type(widget).__mro__
    is_scale = any(c.__name__ == "Scale" for c in names)
    box = any(c.__name__ in _BOX_CLASSES for c in names) and not any(c.__name__ in _NEVER for c in names)

    def fix(d):
        if not isinstance(d, dict) or not d:
            return d
        out = dict(d)
        for key in _PIXEL_PAIRS + ("wraplength",):
            if key in out:
                out[key] = _scale_value(out[key])
        if is_scale:
            for key in ("length", "sliderlength"):
                if key in out:
                    out[key] = _scale_value(out[key])
        if box:
            for key in ("width", "height"):
                if key in out:
                    out[key] = _scale_value(out[key])
        return out
    return fix(cnf), fix(kw)


def install():
    """Multiply the pixel options of every widget made from now on (padding, wrap widths, frame sizes)."""
    global _INSTALLED
    if _INSTALLED or SCALE <= 1.0:
        return
    _INSTALLED = True
    base_init = tk.BaseWidget.__init__
    base_cfg = tk.Misc._configure
    _ORIG.update({"init": base_init, "cfg": base_cfg, "pack": tk.Pack.pack_configure,
                  "grid": tk.Grid.grid_configure})

    def init(self, master, widgetName, cnf={}, kw={}, extra=()):          # noqa: B006 - mirrors tkinter
        if not type(self).__module__.startswith("tkinter.ttk"):
            cnf, kw = _scaled_dict(self, cnf, kw)
        base_init(self, master, widgetName, cnf, kw, extra)

    def configure(self, cmd, cnf, kw):
        if cmd == "configure" and isinstance(self, tk.BaseWidget) and not type(self).__module__.startswith("tkinter.ttk"):
            cnf, kw = _scaled_dict(self, cnf, kw)
        return base_cfg(self, cmd, cnf, kw)

    def pack(self, cnf={}, **kw):                                         # noqa: B006
        cnf, kw = _scaled_dict(self, cnf, kw)
        return _ORIG["pack"](self, cnf, **kw)

    def grid(self, cnf={}, **kw):                                         # noqa: B006
        cnf, kw = _scaled_dict(self, cnf, kw)
        return _ORIG["grid"](self, cnf, **kw)

    from tkinter import ttk
    base_column = ttk.Treeview.column
    _ORIG["column"] = base_column

    def column(self, column, option=None, **kw):                           # noqa: B006
        if option is None and ("width" in kw or "minwidth" in kw):         # a column width written for a 100% screen
            kw = dict(kw)
            for key in ("width", "minwidth"):
                if isinstance(kw.get(key), (int, float)) and kw[key]:
                    kw[key] = int(round(kw[key] * SCALE))
        return base_column(self, column, option, **kw)

    ttk.Treeview.column = column
    tk.BaseWidget.__init__ = init
    tk.Misc._configure = configure
    tk.Pack.pack_configure = tk.Pack.pack = pack
    tk.Grid.grid_configure = tk.Grid.grid = grid


def uninstall():
    """Undo install() (tests)."""
    global _INSTALLED
    if not _INSTALLED:
        return
    from tkinter import ttk
    if "column" in _ORIG:
        ttk.Treeview.column = _ORIG["column"]
    tk.BaseWidget.__init__ = _ORIG["init"]
    tk.Misc._configure = _ORIG["cfg"]
    tk.Pack.pack_configure = tk.Pack.pack = _ORIG["pack"]
    tk.Grid.grid_configure = tk.Grid.grid = _ORIG["grid"]
    _ORIG.clear()
    _INSTALLED = False


# ------------------------------------------------------------------------------ the real screen
def primary_resolution(root=None):
    """(width, height) of the main monitor in real pixels, whatever Windows scaling is set."""
    if _is_windows():
        try:
            import ctypes
            from ctypes import wintypes

            class DEVMODE(ctypes.Structure):
                _fields_ = [("dmDeviceName", ctypes.c_wchar * 32), ("dmSpecVersion", wintypes.WORD),
                            ("dmDriverVersion", wintypes.WORD), ("dmSize", wintypes.WORD),
                            ("dmDriverExtra", wintypes.WORD), ("dmFields", wintypes.DWORD),
                            ("dmPositionX", ctypes.c_long), ("dmPositionY", ctypes.c_long),
                            ("dmDisplayOrientation", wintypes.DWORD), ("dmDisplayFixedOutput", wintypes.DWORD),
                            ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short),
                            ("dmYResolution", ctypes.c_short), ("dmTTOption", ctypes.c_short),
                            ("dmCollate", ctypes.c_short), ("dmFormName", ctypes.c_wchar * 32),
                            ("dmLogPixels", wintypes.WORD), ("dmBitsPerPel", wintypes.DWORD),
                            ("dmPelsWidth", wintypes.DWORD), ("dmPelsHeight", wintypes.DWORD),
                            ("dmDisplayFlags", wintypes.DWORD), ("dmDisplayFrequency", wintypes.DWORD),
                            ("dmICMMethod", wintypes.DWORD), ("dmICMIntent", wintypes.DWORD),
                            ("dmMediaType", wintypes.DWORD), ("dmDitherType", wintypes.DWORD),
                            ("dmReserved1", wintypes.DWORD), ("dmReserved2", wintypes.DWORD),
                            ("dmPanningWidth", wintypes.DWORD), ("dmPanningHeight", wintypes.DWORD)]
            dm = DEVMODE()
            dm.dmSize = ctypes.sizeof(DEVMODE)
            if ctypes.windll.user32.EnumDisplaySettingsW(None, -1, ctypes.byref(dm)) and dm.dmPelsWidth:
                return int(dm.dmPelsWidth), int(dm.dmPelsHeight)
        except Exception:                                # noqa: BLE001
            pass
    if root is not None:
        try:
            return int(root.winfo_screenwidth() * max(1.0, SCALE if not ENABLED else 1.0)), \
                int(root.winfo_screenheight() * max(1.0, SCALE if not ENABLED else 1.0))
        except tk.TclError:
            pass
    return 1920, 1080


def is_4k(width, height):
    """A 4K-class monitor (3840 x 2160 or bigger; about four times the pixels of a 1080p one)."""
    return width * height >= 7_000_000
