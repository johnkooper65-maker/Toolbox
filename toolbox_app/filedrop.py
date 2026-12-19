"""Drop files from Explorer onto a window.

Uses the tkdnd add-on that comes with tkinterdnd2 (build.bat includes it). Without it nothing breaks: dropping simply does nothing and
the normal buttons still work.

    filedrop.register(widget, on_drop, tree=True)      # on_drop(paths, widget, x_root, y_root)
"""
import os
import tkinter as tk

SKIP = ()                                              # widget classes that are left alone (none at the moment)


def ready(widget):
    """True when this window can take dropped files (loads tkdnd into its Tcl the first time)."""
    root = widget._root()
    state = getattr(root, "_tbx_dnd", None)
    if state is not None:
        return state
    try:
        from tkinterdnd2 import TkinterDnD
        TkinterDnD._require(root)
        state = True
    except Exception:                                  # noqa: BLE001 - no tkinterdnd2 / no tkdnd for this platform
        state = False
    try:
        root._tbx_dnd = state
    except AttributeError:
        pass
    return state


def parse(widget, data):
    """The paths in what Explorer dropped. tkdnd hands them over as a Tcl list: {C:/a b/c.mp4} D:/d.mp4"""
    try:
        parts = widget.tk.splitlist(data)
    except tk.TclError:
        parts = str(data).split()
    return [os.path.normpath(p) for p in parts if p and os.path.exists(p)]


def _widgets(widget, tree):
    out = [widget]
    if tree:
        stack = list(widget.winfo_children())
        while stack:
            w = stack.pop()
            out.append(w)
            stack.extend(w.winfo_children())
    return out


def register(widget, on_drop, on_enter=None, on_leave=None, tree=False):
    """Make `widget` (and with tree=True everything inside it) take dropped files. Returns True when dropping is available.
    Calling it again for the same widgets just swaps the callbacks (so it can be repeated after the window's contents change)."""
    if not ready(widget):
        return False
    from tkinterdnd2 import DND_FILES

    for w in _widgets(widget, tree):
        if w.winfo_class() in SKIP:
            continue
        first = getattr(w, "_tbx_drop", None) is None
        w._tbx_drop = (on_drop, on_enter, on_leave)
        if not first:
            continue

        def drop(event, w=w):
            cb = w._tbx_drop
            if cb[2]:
                _safe(cb[2], w)
            paths = parse(w, getattr(event, "data", ""))
            if paths and cb[0]:
                _safe(cb[0], paths, w, getattr(event, "x_root", 0), getattr(event, "y_root", 0))
            return "copy"

        def enter(event, w=w):
            cb = w._tbx_drop
            if cb[1]:
                _safe(cb[1], w)
            return "copy"

        def leave(event, w=w):
            cb = w._tbx_drop
            if cb[2]:
                _safe(cb[2], w)
            return "copy"

        try:
            w.drop_target_register(DND_FILES)
            w.dnd_bind("<<Drop>>", drop)
            w.dnd_bind("<<DropEnter>>", enter)
            w.dnd_bind("<<DropLeave>>", leave)
        except Exception:                              # noqa: BLE001 - one odd widget must not stop the rest
            w._tbx_drop = None
    return True


def _safe(fn, *a):
    try:
        fn(*a)
    except Exception:                                  # noqa: BLE001 - a drop must never crash the window
        from toolbox_app.core import log_error
        log_error()
