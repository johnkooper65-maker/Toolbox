"""Jump to a time in a video or song: click the time on the play bar, type where to go ("1:23", "1:02:03", "90")."""
import re
from tkinter import simpledialog

from toolbox_app import i18n

_PARTS = re.compile(r"^(?:(\d+)h)?\s*(?:(\d+)m)?\s*(?:(\d+(?:\.\d+)?)s?)?$")


def parse_time(text):
    """"1:23" -> 83.0, "1:02:03" -> 3723.0, "90" -> 90.0, "1h2m3s" -> 3723.0; None when it isn't a time."""
    text = str(text or "").strip().lower().replace(",", ".")
    if not text:
        return None
    if ":" in text:
        bits = text.split(":")
        if len(bits) > 3 or not all(re.fullmatch(r"\d+(?:\.\d+)?", b) for b in bits):
            return None
        total = 0.0
        for b in bits:
            total = total * 60 + float(b)
        return total
    m = _PARTS.match(text)
    if not m or not any(m.groups()):
        return None
    h, mi, s = m.groups()
    return int(h or 0) * 3600 + int(mi or 0) * 60 + float(s or 0)


def ask(parent, current, duration):
    """Ask where to jump to. Returns the seconds (kept inside the length) or None when cancelled."""
    from toolbox_app.viewer import fmt_time
    while True:
        text = simpledialog.askstring(i18n.t("Jump to time"),
                                      i18n.t("Go to (for example 1:23 or 1:02:03). Now at {} of {}.").format(fmt_time(current), fmt_time(duration)),
                                      parent=parent)
        if text is None:
            return None
        seconds = parse_time(text)
        if seconds is not None:
            return max(0.0, min(float(duration), seconds)) if duration else seconds
