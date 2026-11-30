"""Remember where the main window was (screen, position, size, maximized) and put it back on the next start.

The saved spot is checked against the screens that are connected *now*: when the screen it was on has been unplugged
(or the resolution got smaller) the window would open somewhere nobody can reach, so it is moved onto a real screen
instead (the one it overlapped most, else the main screen), shrunk to fit and kept fully visible.

Config key "window" = {"x", "y", "w", "h", "zoomed"}.  Pure functions (`fit`) take the screen list as an argument so
they can be tested without any screen."""
import sys
import tkinter as tk

from toolbox_app.core import load_config, save_config

KEY = "window"
SAVE_DELAY_MS = 600
MIN_VISIBLE = (120, 48)                  # at least this much of the title bar must be on a screen
_WIN = sys.platform.startswith("win")


def monitors(root=None):
    """[(left, top, right, bottom)] of the working area (no taskbar) of every connected screen; the main screen first."""
    found = []
    if _WIN:
        try:
            import ctypes
            from ctypes import wintypes

            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                            ("dwFlags", wintypes.DWORD)]

            rows = []

            def callback(handle, _dc, _rect, _data):
                info = MONITORINFO()
                info.cbSize = ctypes.sizeof(MONITORINFO)
                if ctypes.windll.user32.GetMonitorInfoW(handle, ctypes.byref(info)):
                    w = info.rcWork
                    rows.append((bool(info.dwFlags & 1), (w.left, w.top, w.right, w.bottom)))
                return True

            proto = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                       wintypes.LPARAM)
            ctypes.windll.user32.EnumDisplayMonitors(None, None, proto(callback), 0)
            rows.sort(key=lambda r: not r[0])                # the main screen (flag 1) first
            found = [r for _p, r in rows]
        except Exception:                                    # noqa: BLE001
            found = []
    if not found and root is not None:
        try:
            x, y = root.winfo_vrootx(), root.winfo_vrooty()
            w, h = root.winfo_vrootwidth() or root.winfo_screenwidth(), root.winfo_vrootheight() or root.winfo_screenheight()
            found = [(x, y, x + w, y + h)]
        except tk.TclError:
            found = [(0, 0, 1920, 1080)]
    return found or [(0, 0, 1920, 1080)]


def _overlap(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h)


def on_a_screen(rect, mons):
    """True if enough of the title bar (top strip of `rect`) is on a connected screen to grab it with the mouse."""
    x, y, w, h = rect
    strip = (x, y, x + w, y + min(h, MIN_VISIBLE[1]))
    for m in mons:
        ox = min(strip[2], m[2]) - max(strip[0], m[0])
        oy = min(strip[3], m[3]) - max(strip[1], m[1])
        if ox >= min(MIN_VISIBLE[0], w) and oy >= min(MIN_VISIBLE[1], strip[3] - strip[1]):
            return True
    return False


def fit(saved, mons, min_size=(300, 200), default_size=None):
    """(x, y, w, h) for the window. `saved` = {"x","y","w","h"} or None. Always lands fully on one of `mons`."""
    mons = list(mons) or [(0, 0, 1920, 1080)]
    main = mons[0]
    if not saved:
        w, h = default_size or (820, 790)
        saved = {"x": main[0] + (main[2] - main[0] - w) // 2, "y": main[1] + (main[3] - main[1] - h) // 2, "w": w, "h": h}
    w, h = int(saved["w"]), int(saved["h"])
    x, y = int(saved["x"]), int(saved["y"])
    rect = (x, y, x + w, y + h)
    if on_a_screen((x, y, w, h), mons):
        home = max(mons, key=lambda m: _overlap(rect, m))      # the screen it was (mostly) on
        centre = False
    else:
        home, centre = main, True                              # its screen is gone: use the main one
    mw, mh = home[2] - home[0], home[3] - home[1]
    w = max(min(min_size[0], mw), min(w, mw))
    h = max(min(min_size[1], mh), min(h, mh))
    if centre:
        x, y = home[0] + (mw - w) // 2, home[1] + (mh - h) // 2
    x = max(home[0], min(x, home[2] - w))
    y = max(home[1], min(y, home[3] - h))
    return x, y, w, h


def load():
    data = load_config().get(KEY)
    if not isinstance(data, dict):
        return None
    try:
        out = {k: int(data[k]) for k in ("x", "y", "w", "h")}
    except (KeyError, TypeError, ValueError):
        return None
    if out["w"] < 100 or out["h"] < 100:
        return None
    out["zoomed"] = bool(data.get("zoomed", False))
    return out


def store(x, y, w, h, zoomed=False):
    save_config({KEY: {"x": int(x), "y": int(y), "w": int(w), "h": int(h), "zoomed": bool(zoomed)}})


def current(root):
    """(x, y, w, h, zoomed) of a shown window, or None when it can't be read (hidden / minimized)."""
    try:
        state = root.state()
        if state in ("iconic", "withdrawn"):
            return None
        root.update_idletasks()
        zoomed = state == "zoomed"
        if zoomed:
            return None if load() is None else (*[load()[k] for k in ("x", "y", "w", "h")], True)
        x, y, w, h = root.winfo_x(), root.winfo_y(), root.winfo_width(), root.winfo_height()
        if x < -10000 or y < -10000 or w < 100 or h < 100:
            return None
        return x, y, w, h, False
    except tk.TclError:
        return None


class Keeper:
    """Saves the window's place a moment after it stops moving, and restores it at the start."""

    def __init__(self, root, min_size=(300, 200), default_size=(820, 790), mons=None):
        self.root = root
        self.min_size = min_size
        self.default_size = default_size
        self.mons = mons or (lambda: monitors(root))
        self._job = None
        self._off = False

    def restore(self):
        """Put the window where it was. Returns the (x, y, w, h) used, or None when nothing was saved."""
        saved = load()
        if saved is None:
            return None
        x, y, w, h = fit(saved, self.mons(), self.min_size, self.default_size)
        try:
            self.root.geometry(f"{w}x{h}+{x}+{y}")
        except tk.TclError:
            return None
        self.zoomed = saved["zoomed"]
        return x, y, w, h

    def apply_zoom(self):
        """Call once the window is shown: maximize it again if that is how it was closed."""
        if getattr(self, "zoomed", False):
            self.zoomed = False                                # only once: later the person decides
            try:
                self.root.state("zoomed")
            except tk.TclError:
                pass

    def watch(self):
        self.root.bind("<Configure>", self._changed, add="+")

    def _changed(self, event):
        if event.widget is not self.root or self._off:
            return
        if self._job is not None:
            try:
                self.root.after_cancel(self._job)
            except tk.TclError:
                pass
        try:
            self._job = self.root.after(SAVE_DELAY_MS, self.save_now)
        except tk.TclError:
            self._job = None

    def save_now(self):
        self._job = None
        try:
            state = self.root.state()
        except tk.TclError:
            return False
        if state == "zoomed":                                  # keep the normal rectangle, remember it was maximized
            old = load()
            if old:
                store(old["x"], old["y"], old["w"], old["h"], True)
                return True
            return False
        cur = current(self.root)
        if cur is None:
            return False
        store(*cur)
        return True

    def stop(self):
        self._off = True
        if self._job is not None:
            try:
                self.root.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
