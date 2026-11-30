"""Reminders: the data and the clock part (no window code).

Saved in the settings file under "reminders", a list of
    {"id", "title", "link", "due": "YYYY-MM-DD" or "YYYY-MM-DD HH:MM", "has_time", "open_link",
     "fired" (it has been announced), "read" (the person marked it as read), "created",
     "sound" (a song picked in the MP3 Player that plays when it goes off, until it is read)}.

A reminder is due when the computer's date/time has reached it (or passed it: Toolbox was closed at the time).
Date-only reminders are due from the start of that day. The Scheduler checks every few seconds, but only while
Toolbox is running; reminders that came due while it was closed are announced at the next start.
"""
import os
import re
import secrets
import threading
import webbrowser
from datetime import date, datetime, timedelta

from toolbox_app import notify
from toolbox_app.core import load_config, save_config

KEY = "reminders"
MAX_BATCH = 3                    # more reminders than this coming due at once: one summary, no links opened
MAX_TITLE = 120
MAX_LINK = 1000
MAX_REMINDERS = 500
_DATE_FORMS = [
    (re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$"), "ymd"),
    (re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$"), "dmy"),
]


# ------------------------------------------------------------------ reading what the person typed
def parse_date(text):
    """'2026-12-01', '1-12-2026', '1/12/2026' or '1.12.2026' (day first when the year is last) -> date, or None."""
    text = str(text or "").strip()
    for rx, order in _DATE_FORMS:
        m = rx.match(text)
        if m:
            a, b, c = (int(x) for x in m.groups())
            y, mo, d = (a, b, c) if order == "ymd" else (c, b, a)
            try:
                return date(y, mo, d)
            except ValueError:
                return None
    return None


def parse_time(text):
    """'14:30', '9:05', '14.30' or '1430' -> (hour, minute), or None."""
    text = str(text or "").strip()
    m = re.match(r"^(\d{1,2})[:.](\d{2})$", text) or re.match(r"^(\d{2})(\d{2})$", text)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return (h, mi) if 0 <= h <= 23 and 0 <= mi <= 59 else None


def normalize_link(text):
    """What to store for a link the person typed: a full http(s) address, '' for nothing, or None when it isn't one."""
    text = str(text or "").strip()
    if not text:
        return ""
    if len(text) > MAX_LINK or re.search(r"\s", text):
        return None
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", text):
        return text if text.lower().startswith(("http://", "https://")) else None
    if re.match(r"^[^/\s]+\.[^/\s.]{2,}(/.*)?$", text):              # 'example.com/page' -> https://example.com/page
        return "https://" + text
    return None


def link_host(link):
    m = re.match(r"^https?://([^/?#]+)", str(link or ""), re.I)
    return m.group(1) if m else ""


# ------------------------------------------------------------------ the list in the settings file
def _clean(r):
    if not isinstance(r, dict) or not r.get("id") or not isinstance(r.get("due"), str):
        return None
    return {"id": str(r["id"]), "title": str(r.get("title") or "")[:MAX_TITLE], "link": str(r.get("link") or ""),
            "due": r["due"], "has_time": bool(r.get("has_time")), "open_link": bool(r.get("open_link", True)),
            "fired": bool(r.get("fired")), "read": bool(r.get("read")), "created": str(r.get("created") or ""),
            "sound": str(r.get("sound") or "")[:MAX_LINK]}


def load():
    raw = load_config().get(KEY)
    out = [c for c in (_clean(r) for r in raw) if c and due_datetime(c)] if isinstance(raw, list) else []
    return out


def save(items):
    save_config({KEY: items})


def due_datetime(r):
    try:
        if r.get("has_time"):
            return datetime.strptime(r["due"], "%Y-%m-%d %H:%M")
        return datetime.strptime(r["due"][:10], "%Y-%m-%d")
    except (ValueError, TypeError, KeyError):
        return None


def make(title, link, day, hm, open_link=True, now=None, sound=""):
    """A new reminder dict. day = date, hm = (h, m) or None. Raises ValueError with a message for the person."""
    title = " ".join(str(title or "").split())[:MAX_TITLE]
    link = normalize_link(link)
    if link is None:
        raise ValueError("That doesn't look like a web link. Use something like https://example.com")
    if not title and not link:
        raise ValueError("Give the reminder a subject, a link, or both.")
    if not isinstance(day, date):
        raise ValueError("Pick a date.")
    now = now or datetime.now()
    due = datetime(day.year, day.month, day.day, hm[0], hm[1]) if hm else datetime(day.year, day.month, day.day)
    return {"id": secrets.token_hex(6), "title": title, "link": link,
            "due": due.strftime("%Y-%m-%d %H:%M") if hm else due.strftime("%Y-%m-%d"), "has_time": bool(hm),
            "open_link": bool(open_link) and bool(link), "fired": False, "read": False,
            "created": now.isoformat(timespec="seconds"), "sound": str(sound or "")[:MAX_LINK]}


def add(r):
    items = load()
    if len(items) >= MAX_REMINDERS:
        raise ValueError("That's a lot of reminders. Delete some old ones first.")
    items.append(r)
    save(items)
    return r


def replace(r):
    """Store an edited reminder. Moving it to a new date makes it upcoming (and unread) again."""
    items = load()
    for i, old in enumerate(items):
        if old["id"] == r["id"]:
            if (old["due"], old["has_time"]) != (r["due"], r["has_time"]):
                r["fired"], r["read"] = False, False
                ALARM.stop(r["id"])
            else:
                r["fired"], r["read"] = old["fired"], old["read"]
            items[i] = r
            save(items)
            return r
    return None


def delete(rid):
    items = load()
    kept = [r for r in items if r["id"] != rid]
    if len(kept) != len(items):
        save(kept)
        ALARM.stop(rid)                                # a deleted reminder must not keep ringing
        return True
    return False


def mark_read(rid, read=True):
    items = load()
    for r in items:
        if r["id"] == rid and r["read"] != read:
            r["read"] = read
            save(items)
            if read:
                ALARM.stop(rid)                        # read: its sound ends
            return True
    return False


def mark_all_read():
    items = load()
    changed = False
    for r in items:
        if r["fired"] and not r["read"]:
            r["read"] = True
            changed = True
    if changed:
        save(items)
        ALARM.stop()
    return changed


def is_unread(r):
    return bool(r.get("fired")) and not r.get("read")


def unread_count():
    return sum(1 for r in load() if is_unread(r))


def is_due(r, now=None):
    d = due_datetime(r)
    return d is not None and d <= (now or datetime.now())


def sort_key(r):
    d = due_datetime(r) or datetime.max
    if is_unread(r):
        return (0, d)
    if not r.get("fired"):
        return (1, d)
    return (2, datetime.max - (d - datetime.min))        # finished ones: newest first


def when_text(r, now=None):
    """'26 Nov 2026 14:30' / '26 Nov 2026'."""
    d = due_datetime(r)
    if d is None:
        return ""
    return d.strftime("%d %b %Y %H:%M" if r.get("has_time") else "%d %b %Y")


def status_text(r, now=None):
    now = now or datetime.now()
    d = due_datetime(r)
    if d is None:
        return ""
    if r.get("fired"):
        return "Due" if not r.get("read") else "Done"
    if not r.get("has_time"):
        days = (d.date() - now.date()).days
        return "Today" if days == 0 else ("Tomorrow" if days == 1 else f"In {days} days")
    left = d - now
    if left < timedelta(minutes=1):
        return "Now"
    if left < timedelta(hours=1):
        return f"In {int(left.total_seconds() // 60)} min"
    if left < timedelta(days=1) and d.date() == now.date():
        return f"Today {d:%H:%M}"
    days = (d.date() - now.date()).days
    return f"Tomorrow {d:%H:%M}" if days == 1 else f"In {days} days"


# ------------------------------------------------------------------ the sound of a reminder
class AlarmSound:
    """Plays the song chosen for a reminder when it goes off, and stops it as soon as the reminder is read (or deleted,
    or after MAX_SECONDS, so a forgotten one never plays all day)."""
    MAX_SECONDS = 180
    player_factory = None                              # tests replace this; None = the MP3 Player's own player

    def __init__(self):
        self.rid = None
        self.player = None
        self._gen = 0
        self._lock = threading.Lock()

    def playing(self, rid=None):
        return self.rid is not None and (rid is None or rid == self.rid)

    def start(self, rid, path):
        """Start `path` for reminder `rid` (one reminder's sound at a time: a new one replaces the old). True if tried."""
        path = str(path or "")
        if not path or not os.path.isfile(path):
            return False
        self.stop()
        with self._lock:
            self._gen += 1
            gen = self._gen
            self.rid = rid
        threading.Thread(target=self._run, args=(gen, rid, path), daemon=True).start()
        timer = threading.Timer(self.MAX_SECONDS, lambda: self._stop_gen(gen))
        timer.daemon = True
        timer.start()
        return True

    def _run(self, gen, rid, path):
        try:
            if self.player_factory is not None:
                player = self.player_factory()
            else:
                from toolbox_app import mp3_engine
                player = mp3_engine.Player()
            player.on_error = lambda msg: None
            player.load(path)
        except Exception:                              # noqa: BLE001 - no sound system: the reminder still shows
            self._stop_gen(gen)
            return
        with self._lock:
            if gen != self._gen:                       # it was read while the song was still loading
                stale = True
            else:
                stale = False
                self.player = player
        if stale:
            try:
                player.close()
            except Exception:                          # noqa: BLE001
                pass
            return
        player.on_finished = lambda: self._stop_gen(gen)
        player.play()

    def _stop_gen(self, gen):
        with self._lock:
            if gen != self._gen:
                return
        self.stop()

    def stop(self, rid=None):
        """Stop the sound (of one reminder, or whatever is playing)."""
        with self._lock:
            if self.rid is None or (rid is not None and rid != self.rid):
                return False
            player, self.player, self.rid = self.player, None, None
            self._gen += 1
        if player is not None:
            try:
                player.stop()
                player.close()
            except Exception:                          # noqa: BLE001
                pass
        return True


ALARM = AlarmSound()


# ------------------------------------------------------------------ announcing
class Scheduler:
    """Looks for reminders that came due and announces them. `check()` is called every few seconds by the launcher."""

    def __init__(self, now=datetime.now, open_url=webbrowser.open, on_change=None, sound=None):
        self.sound = sound if sound is not None else ALARM
        self.now = now
        self.open_url = open_url
        self.on_change = on_change

    def check(self):
        items = load()
        now = self.now()
        due = [r for r in items if not r["fired"] and is_due(r, now)]
        if not due:
            return []
        due.sort(key=lambda r: due_datetime(r))
        batch = len(due) <= MAX_BATCH
        for r in due:
            r["fired"] = True
        save(items)                                    # first remember it, then announce: never twice
        if batch:
            for r in due:
                self._announce(r)
        else:
            notify.send("Reminders", f"{len(due)} reminders are due. Open Reminders to see them.")
        if self.on_change:
            self.on_change()
        return due

    def _announce(self, r):
        opened = False
        if r["link"] and r["open_link"]:
            try:
                self.open_url(r["link"])
                opened = True
            except Exception:       # noqa: BLE001 - no browser: the notification still has the link
                opened = False
        if r.get("sound"):
            self.sound.start(r["id"], r["sound"])
        title = r["title"] or link_host(r["link"]) or "Reminder"
        body = "Reminder for " + when_text(r)
        if r["link"] and not opened:
            body += " - click to open the link"
        notify.send(title, body, url="" if opened else r["link"])
