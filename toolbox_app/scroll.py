"""Scrolling helpers: a frame that gets a scrollbar when its content doesn't fit, plus one shared
mouse-wheel handler (so the wheel scrolls whatever scrollable area is under the pointer)."""
import time
import tkinter as tk
from tkinter import ttk

# Widgets that scroll themselves with the wheel (or must not be scrolled past): leave them alone
SELF_SCROLLING = {"Text", "Listbox", "Treeview", "TCombobox", "TSpinbox", "Spinbox", "Scale", "TScale"}


class _Canvas(tk.Canvas):
    """A canvas the theme code can recolor."""

    def recolor(self, pal):
        self.configure(bg=pal["bg"])


WHEEL_PX = 60            # pixels for one click of a mouse wheel
_ACC = {}                # widget id -> [leftover wheel movement, time of the last event]  (for widgets that scroll in steps)


def wheel_delta(event):
    """How far the wheel turned, in Windows units (120 = one click of a mouse wheel; touchpads send many small ones)."""
    if getattr(event, "num", 0) == 4:
        return 120
    if getattr(event, "num", 0) == 5:
        return -120
    return getattr(event, "delta", 0)


def canvas_scroll_px(canvas, px):
    """Scroll a canvas up / down by `px` pixels, never past either end.  True when the canvas can scroll at all (a swipe
    that reaches the end is used up there: it neither jitters nor passes on to the page behind)."""
    try:
        x0, y0, x1, y1 = (float(v) for v in str(canvas.cget("scrollregion")).split())
    except ValueError:
        return False
    total, view = y1 - y0, canvas.winfo_height()
    if total <= view + 1:
        return False
    top = canvas.canvasy(0)
    new = max(y0, min(y1 - view, top + px))
    if round(new) != round(top):
        canvas.yview_moveto((new - y0) / total)
    return True


def scroll_batched(canvas, px):
    """Like canvas_scroll_px, but the movement of all the wheel events that arrive within a few milliseconds is added up
    and applied once - a touchpad sends hundreds a second, and redrawing for each one is what makes it stutter."""
    try:
        x0, y0, x1, y1 = (float(v) for v in str(canvas.cget("scrollregion")).split())
    except ValueError:
        return False
    if (y1 - y0) <= canvas.winfo_height() + 1:
        return False
    st = canvas.__dict__.setdefault("_wheel_batch", {"px": 0.0, "job": None})
    st["px"] += px
    if st["job"] is None:
        def flush():
            st["job"] = None
            amount, st["px"] = st["px"], 0.0
            try:
                canvas_scroll_px(canvas, amount)
            except tk.TclError:
                pass
        st["job"] = canvas.after(8, flush)
    return True


def install_wheel(widget):
    """Make the mouse wheel scroll the ScrollFrame / ToolGrid under the pointer (installed once)."""
    root = widget._root()
    if getattr(root, "_wheel_installed", False):
        return
    root._wheel_installed = True

    def handler(event):
        try:
            w = root.winfo_containing(event.x_root, event.y_root)
        except (tk.TclError, KeyError):
            return
        d = wheel_delta(event)
        if not d:
            return
        first = True
        while w is not None:
            if first and w.winfo_class() in SELF_SCROLLING:
                return
            first = False
            by_px = getattr(w, "scroll_px", None)
            if by_px is not None:                              # smooth: moves in proportion to how far the wheel / fingers moved
                notch = w.wheel_notch() if hasattr(w, "wheel_notch") else WHEEL_PX
                if by_px(-d / 120.0 * notch):
                    return
            else:
                scroll = getattr(w, "scroll_by", None)
                if scroll is not None:                         # steps: one per 'click', small movements are added up
                    now = time.perf_counter()
                    acc, at = _ACC.get(id(w), (0.0, 0.0))
                    if now - at > 0.35:
                        acc = 0.0
                        n = 1 if d > 0 else -1                 # a new gesture starts with one step straight away
                    else:
                        acc += d
                        n = int(acc / 120)
                        if n == 0:
                            _ACC[id(w)] = (acc, now)
                            return
                        acc -= n * 120
                    _ACC[id(w)] = (acc, now)
                    if scroll(-3 * (1 if n > 0 else -1) * min(abs(n), 5)):
                        return
            w = w.master

    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind_all(seq, handler, add="+")


class ScrollFrame(tk.Frame):
    """Put widgets in `.inner`. When they need more height than there is, a scrollbar appears."""

    def __init__(self, parent):
        super().__init__(parent)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.canvas = _Canvas(self, highlightthickness=0, bd=0, yscrollincrement=1)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vsb.grid(row=0, column=1, sticky="ns")
        self.vsb.grid_remove()
        self.inner = tk.Frame(self.canvas)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._sync)
        self.canvas.bind("<Configure>", self._sync)
        self._need = 0
        self._watch_job = self.after(250, self._watch)
        install_wheel(self)

    def _watch(self):
        """The content can grow (a hidden part is shown, a text wraps to another line) without its on-screen size
        changing, because it is pinned to the window: notice that and make room / show the scrollbar."""
        try:
            if self.inner.winfo_reqheight() != self._need:
                self._sync()
            self._watch_job = self.after(250, self._watch)
        except tk.TclError:
            self._watch_job = None

    def destroy(self):
        if getattr(self, "_watch_job", None):
            try:
                self.after_cancel(self._watch_job)
            except tk.TclError:
                pass
            self._watch_job = None
        super().destroy()

    def _sync(self, event=None):
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        need = self.inner.winfo_reqheight()
        self._need = need
        h = max(height, need)
        self.canvas.itemconfigure(self._win, width=width, height=h)
        self.canvas.configure(scrollregion=(0, 0, width, h))
        show = need > height + 1
        if show and not self.vsb.winfo_ismapped():
            self.vsb.grid()
        elif not show and self.vsb.winfo_ismapped():
            self.vsb.grid_remove()
            self.canvas.yview_moveto(0)

    def fit_request(self, extra_width=0):
        """Ask for the content's natural size (used by windows that size themselves to their content)."""
        self.update_idletasks()
        self.canvas.configure(width=self.inner.winfo_reqwidth() + extra_width, height=self.inner.winfo_reqheight())

    def fit_dialog(self, dlg, margin=150, min_room=220):
        """Size a pop-up window that holds this ScrollFrame next to other things (a title, a row of buttons): the list is
        as tall as its content, but never so tall that the window no longer fits on the screen - then it scrolls.
        Call it once everything is built (before the window is placed)."""
        dlg.update_idletasks()
        need = self.inner.winfo_reqheight()
        self.canvas.configure(width=self.inner.winfo_reqwidth(), height=need)
        dlg.update_idletasks()
        extra = max(0, dlg.winfo_reqheight() - need)                 # everything in the window that is not the list
        room = max(min_room, dlg.winfo_screenheight() - margin - extra)
        if need > room:
            self.canvas.configure(width=self.inner.winfo_reqwidth() + self.vsb.winfo_reqwidth(), height=room)
        dlg.update_idletasks()
        return need > room

    def scroll_by(self, units):
        if not self.vsb.winfo_ismapped():
            return False
        self.canvas.yview_scroll(units * 20, "units")             # (a unit is one pixel)
        return True

    def scroll_px(self, px):
        return self.vsb.winfo_ismapped() and scroll_batched(self.canvas, px)
