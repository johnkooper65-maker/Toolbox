"""A thick red box (yellow when the look of Toolbox is mostly red) around an API key box that is still empty, so
nobody has to wonder where the key goes. It disappears as soon as something is typed."""
from toolbox_app import theme


def refresh(entry):
    """Draw or remove the box according to the entry's current text."""
    try:
        empty = not str(entry.get()).strip()
        entry._attention = empty
        if empty:
            theme.paint_attention(entry)
        else:
            pal = theme.LAST_PAL
            entry.configure(highlightthickness=1, highlightbackground=pal.get("border", "#cccccc"),
                            highlightcolor=pal.get("accent", "#2563eb"))
    except Exception:                                # noqa: BLE001 - the entry may be gone already
        pass


def watch(entry, var=None):
    """Keep the box in step with the text in `entry` (or in the StringVar behind it). Returns the entry."""
    var = var if var is not None else entry.cget("textvariable") and entry.getvar(entry.cget("textvariable"))
    try:
        if hasattr(var, "trace_add"):
            var.trace_add("write", lambda *a: refresh(entry))
        else:
            entry.bind("<KeyRelease>", lambda e: refresh(entry), add="+")
    except Exception:                                # noqa: BLE001
        pass
    entry.bind("<FocusOut>", lambda e: refresh(entry), add="+")
    refresh(entry)
    return entry
