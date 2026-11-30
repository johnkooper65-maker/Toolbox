"""A small screen effect: a fade between two looks of a widget (grid <-> list).

The rule that keeps them smooth: the thing that changes is never visible while it changes. A veil goes over the
widget FIRST (looking exactly like what was there), the change is made underneath it, the new look is painted while
nobody can see it, and only then does the animation start. Nothing is photographed after the change on the way
in - on Windows and macOS the veil is a borderless, see-through window whose opacity is simply animated, so
the new look is the real, live widget.

Nothing here may ever get in the way: if something fails (no PIL, a window that can't be photographed...) the change
is simply made without the effect."""
import sys
import time
import tkinter as tk

ENABLED = True              # tests that look at pixels or click right away can switch the effects off
OVERLAY = sys.platform in ("win32", "darwin")   # the veil is a transparent window (smooth); elsewhere a label
FADE_OUT_MS = 120           # the old look fades out ...
FADE_IN_MS = 170            # ... then the new one fades in
TICK_MS = 8
MIN_SIZE = 60


def _rgb(widget, color):
    try:
        r, g, b = widget.winfo_rgb(color)
        return r // 256, g // 256, b // 256
    except tk.TclError:
        return 22, 24, 29


def _smooth(p):
    return p * p * (3 - 2 * p)


def _out(p):
    return 1 - (1 - p) ** 3


def grab(widget, region=None):
    """A PIL picture of what `widget` (or the `region` = (x, y, w, h) of the screen) shows now, or None."""
    try:
        from PIL import Image, ImageGrab
        widget.update_idletasks()
        if region is None:
            if not widget.winfo_viewable():
                return None
            x, y, w, h = widget.winfo_rootx(), widget.winfo_rooty(), widget.winfo_width(), widget.winfo_height()
        else:
            x, y, w, h = region
        if w < MIN_SIZE or h < MIN_SIZE:
            return None
        im = ImageGrab.grab(bbox=(x, y, x + w, y + h)).convert("RGB")
        if im.size != (w, h):
            im = im.resize((w, h), Image.BILINEAR)
        return im
    except Exception:                                       # noqa: BLE001 - no picture, no effect
        return None


# ------------------------------------------------------------------------------------------ bookkeeping
class _Effect:
    """What is running on a widget right now: its pending timer and the veil(s) to take away at the end.
    on_cancel runs when the effect is cut short (so a change that was still waiting is never lost)."""

    def __init__(self, widget):
        self.widget = widget
        self.job = None
        self.parts = []
        self.on_cancel = None
        self.alive = True

    def later(self, ms, fn):
        self.job = self.widget.after(ms, fn)

    def cancel(self):
        if not self.alive:
            return
        self.alive = False
        if self.job is not None:
            try:
                self.widget.after_cancel(self.job)
            except (tk.TclError, ValueError):
                pass
            self.job = None
        pending, self.on_cancel = self.on_cancel, None
        if pending is not None:
            try:
                pending()
            except tk.TclError:
                pass
        for part in self.parts:
            try:
                part.destroy()
            except tk.TclError:
                pass
        self.parts = []
        if getattr(self.widget, "_fx", None) is self:
            self.widget._fx = None


def _stop(widget):
    eff = getattr(widget, "_fx", None)
    if eff is not None:
        eff.cancel()
    widget._fx = None


def cancel(widget):
    _stop(widget)


def _animate(eff, duration_ms, tick, done, ease=_smooth):
    """Calls tick(0..1) for duration_ms (time based, so a slow frame never makes it drag), then done()."""
    t0 = time.perf_counter()

    def step():
        if not eff.alive:
            return
        p = min(1.0, (time.perf_counter() - t0) * 1000.0 / max(1, duration_ms))
        try:
            tick(ease(p))
        except tk.TclError:
            eff.cancel()
            return
        if p >= 1.0:
            done()
        else:
            eff.later(TICK_MS, step)

    step()


# ------------------------------------------------------------------------------------------ veils
def _make_passive(top):
    """Windows: the veil never takes the keyboard focus and lets mouse clicks fall through to what is under it."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.GetAncestor.restype = wintypes.HWND
        hwnd = user32.GetAncestor(wintypes.HWND(top.winfo_id()), 2)
        get, put = user32.GetWindowLongPtrW, user32.SetWindowLongPtrW
        get.argtypes, get.restype = [wintypes.HWND, ctypes.c_int], ctypes.c_ssize_t
        put.argtypes, put.restype = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t], ctypes.c_ssize_t
        style = get(hwnd, -20)                                              # GWL_EXSTYLE
        put(hwnd, -20, style | 0x08000000 | 0x00000020 | 0x00080000)        # NOACTIVATE | TRANSPARENT | LAYERED
    except Exception:                                                        # noqa: BLE001
        pass


def _set_alpha(top, value):
    try:
        top.attributes("-alpha", max(0.0, min(1.0, value)))
    except tk.TclError:
        pass


def _window_veil(widget, rect, color):
    """A borderless window exactly over `rect` = (x, y, w, h) (screen pixels), fully see-through to begin with."""
    top = tk.Toplevel(widget.winfo_toplevel())
    top.withdraw()
    top.overrideredirect(True)
    top.configure(bg=color, bd=0, highlightthickness=0)
    x, y, w, h = rect
    top.geometry(f"{w}x{h}+{x}+{y}")
    _set_alpha(top, 0.0)
    top.deiconify()
    top.update_idletasks()
    _make_passive(top)
    top.lift()
    return top


def _hex(rgb):
    return "#%02x%02x%02x" % rgb


# ------------------------------------------------------------------------------------------ fade
def fade_change(widget, change, bg=None):
    """Runs change() (which switches `widget` to its other look) with a fade: the old look fades out to the
    background, the new one fades in. `change` always runs, effect or not - and it runs while the veil hides it."""
    _stop(widget)
    try:
        usable = ENABLED and widget.winfo_viewable() and widget.winfo_width() >= MIN_SIZE \
            and widget.winfo_height() >= MIN_SIZE
    except tk.TclError:
        usable = False
    if not usable:
        change()
        return
    color = _hex(_rgb(widget, bg or widget.cget("bg")))
    if OVERLAY:
        if _fade_window(widget, change, color):
            return
    elif _fade_label(widget, change, color):
        return
    change()


def _fade_window(widget, change, color):
    """The veil is a see-through window over the widget: opacity up (the old look disappears), change underneath,
    opacity down (the real, live new look appears)."""
    rect = (widget.winfo_rootx(), widget.winfo_rooty(), widget.winfo_width(), widget.winfo_height())
    eff = _Effect(widget)
    try:
        veil = _window_veil(widget, rect, color)
    except tk.TclError:
        return False
    eff.parts.append(veil)
    widget._fx = eff
    state = {"changed": False}

    def do_change():
        if not state["changed"]:
            state["changed"] = True
            change()

    eff.on_cancel = do_change
    focus = None
    try:
        focus = widget.focus_get()
    except (tk.TclError, KeyError):
        pass

    def middle():
        do_change()
        try:
            widget.update()                    # the new look is painted now, hidden behind the veil
        except tk.TclError:
            eff.cancel()
            return
        if not eff.alive:
            return
        _animate(eff, FADE_IN_MS, lambda p: _set_alpha(veil, 1.0 - p), finish)

    def finish():
        eff.cancel()
        if focus is not None:
            try:
                focus.focus_set()
            except tk.TclError:
                pass

    _animate(eff, FADE_OUT_MS, lambda p: _set_alpha(veil, p), middle)
    return True


def _fade_label(widget, change, color):
    """Where windows can't be see-through: a label with the old picture, faded into the background colour; the
    change is made behind it and it is lifted away."""
    before = grab(widget)
    if before is None:
        return False
    try:
        from PIL import Image, ImageTk
    except Exception:                                       # noqa: BLE001
        return False
    eff = _Effect(widget)
    bgc = Image.new("RGB", before.size, _rgb(widget, color))
    cover = tk.Label(widget, bd=0, highlightthickness=0, padx=0, pady=0)
    cover.place(x=0, y=0, relwidth=1, relheight=1)
    cover.lift()
    eff.parts.append(cover)
    widget._fx = eff
    state = {"changed": False, "photo": None}

    def do_change():
        if not state["changed"]:
            state["changed"] = True
            change()

    eff.on_cancel = do_change

    def show(p):
        state["photo"] = ImageTk.PhotoImage(Image.blend(before, bgc, p))
        cover.configure(image=state["photo"])

    def middle():
        do_change()
        try:
            widget.update()
        except tk.TclError:
            pass
        eff.cancel()

    _animate(eff, FADE_OUT_MS, show, middle)
    return True
