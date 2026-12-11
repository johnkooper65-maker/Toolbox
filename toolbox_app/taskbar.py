"""The Windows taskbar and the main menu: with an auto-hiding (or very tall) taskbar the bar slides up over the bottom of the Toolbox
window, and the search bar and the + button, which sit at the bottom, were hidden behind it. The menu asks how much of its bottom edge the
taskbar covers (or would cover when it slides up) and lifts those two by that much, up to a limit so a window that was dragged far below
the taskbar does not squash the menu."""
import sys
import time

EDGE_BOTTOM = 3                                   # the taskbar's edge numbers: 0 left, 1 top, 2 right, 3 bottom
HIDDEN_THICKNESS = 48                             # what an auto-hiding taskbar is thick when it slides up (96 dpi), the sliver left on screen is nothing
AIR = 8                                           # a little room between the bar and the taskbar
LIMIT_FRACTION = 0.34                             # the lift never takes more than this share of the menu's height ...
LIMIT_THICK = 2.5                                 # ... nor more than this many times the taskbar's thickness
STEP = 8                                          # the lift changes in steps of this many pixels (no redraw for every pixel of a window drag)
_cache = {"t": 0.0, "v": None}


def lift(view, bar, autohide=False, scale=1.0):
    """How many pixels of the menu's bottom (view = its screen box (left, top, right, bottom)) the bottom taskbar covers.
    bar = (edge, (left, top, right, bottom)) or None. 0 when it does not reach the menu, or sits at another edge."""
    if not bar or not view:
        return 0
    edge, (bl, bt, br, bb) = bar
    if edge != EDGE_BOTTOM:
        return 0
    left, top, right, bottom = view
    if right <= bl or left >= br or bottom <= top:
        return 0                                  # another screen / nothing to draw on
    thick = max(0, bb - bt)
    if autohide:
        thick = max(thick, round(HIDDEN_THICKNESS * max(1.0, scale)))
    bar_top = bb - thick
    if bottom <= bar_top:
        return 0
    over = bottom - bar_top + AIR
    limit = max(STEP, min(int((bottom - top) * LIMIT_FRACTION), int(thick * LIMIT_THICK)))
    got = min(over, limit)
    return int(-(-got // STEP) * STEP) if got > 0 else 0          # up to the next step


def read():
    """(edge, (left, top, right, bottom), autohide) of the Windows taskbar, or None (not Windows / it cannot be asked). Remembered a second."""
    if not sys.platform.startswith("win"):
        return None
    now = time.time()
    if now - _cache["t"] < 1.0:
        return _cache["v"]
    value = None
    try:
        import ctypes
        from ctypes import wintypes

        class AppBarData(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uCallbackMessage", wintypes.UINT),
                        ("uEdge", wintypes.UINT), ("rc", wintypes.RECT), ("lParam", wintypes.LPARAM)]
        shell = ctypes.windll.shell32
        shell.SHAppBarMessage.argtypes = [wintypes.DWORD, ctypes.POINTER(AppBarData)]
        shell.SHAppBarMessage.restype = ctypes.c_size_t
        data = AppBarData()
        data.cbSize = ctypes.sizeof(AppBarData)
        state = shell.SHAppBarMessage(4, ctypes.byref(data))               # ABM_GETSTATE: bit 1 = auto-hide
        if shell.SHAppBarMessage(5, ctypes.byref(data)):                   # ABM_GETTASKBARPOS
            r = data.rc
            value = (int(data.uEdge), (r.left, r.top, r.right, r.bottom), bool(state & 1))
    except Exception:                                                      # noqa: BLE001 - never stop the menu over this
        value = None
    _cache["t"], _cache["v"] = now, value
    return value


def inset_for(view, scale=1.0, probe=None):
    """lift() for the real taskbar (probe: a stand-in for read(), for tests)."""
    info = (probe or read)()
    if not info:
        return 0
    edge, rect, autohide = info
    return lift(view, (edge, rect), autohide, scale)
