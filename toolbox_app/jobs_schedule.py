"""A small "Start at ..." box for the tools that give work to the job queue ("convert these at 3am")."""
import re
import time
import tkinter as tk


def parse_clock(text, now=None):
    """The next time the clock shows `text` ('3am', '03:00', '3:30 pm', '15:45'): a time.time() value, or None."""
    m = re.fullmatch(r"\s*(\d{1,2})(?:[:.](\d{2}))?\s*([ap]\.?m\.?)?\s*", (text or "").lower())
    if not m:
        return None
    hour, minute, ampm = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "")[:1]
    if minute > 59:
        return None
    if ampm:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if ampm == "p" else 0)
    elif hour > 23:
        return None
    now = time.time() if now is None else now
    lt = time.localtime(now)
    target = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hour, minute, 0, 0, 0, -1))
    if target <= now:
        target = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + 1, hour, minute, 0, 0, 0, -1))
    return target


def describe(when):
    return "Scheduled for " + time.strftime("%H:%M", time.localtime(when)) + " (Toolbox must be running then - it can sit in the tray). " \
           "See the Jobs window."


class ScheduleBox(tk.Frame):
    """[ ] Start at [03:00]   - tick it, type a time, then press the tool's own start button."""

    def __init__(self, parent):
        super().__init__(parent)
        self.on = tk.BooleanVar(value=False)
        self.text = tk.StringVar(value="03:00")
        self.check = tk.Checkbutton(self, text="Start at", variable=self.on)
        self.check.pack(side="left")
        self.entry = tk.Entry(self, textvariable=self.text, width=7)
        self.entry.pack(side="left", padx=(2, 0))

    def read(self, status=None):
        """(ok, start_at): start_at is None when the box is not ticked. A time that can't be read is reported on `status`."""
        if not self.on.get():
            return True, None
        when = parse_clock(self.text.get())
        if when is None:
            if status is not None:
                status.config(text="I couldn't read that time. Try 03:00, 3am or 9:30 pm.")
            return False, None
        return True, when
