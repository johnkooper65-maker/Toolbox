"""What the widgets on the main menu show, and what their buttons do. A widget is described as plain data - a title, a few
rows of text, some buttons - and the menu draws it, so this module has no windows and can be tested on its own.

content(host, kind, now) -> {"title", "big", "rows", "empty", "buttons": [(label, action)], "tools": [(entry, action)], "open": tool id}
act(host, kind, action)  -> runs a button (play / pause, start the stopwatch, open a tool ...)"""
import os
import threading
import time
from datetime import datetime, timedelta

from toolbox_app import jobs, menulayout as ml, spotify
from toolbox_app.core import load_config, log_error

WISHLIST_KEY = "wishlist_deals"


def entry_id(entry):
    return entry.get("id", entry["name"])

EVENT_ROWS = 6
JOB_ROWS = 6
RECENT_SHOWN = 4
TASK_REFRESH_S = 300


def clip(text, n):
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[:max(1, n - 1)].rstrip() + "…"


def mmss(seconds):
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


# ---------------------------------------------------------------- the stopwatch lives on the host
class Stopwatch:
    def __init__(self):
        self.base = 0.0
        self.started = None

    def running(self):
        return self.started is not None

    def elapsed(self, now=None):
        now = time.monotonic() if now is None else now
        return self.base + ((now - self.started) if self.started is not None else 0.0)

    def toggle(self, now=None):
        now = time.monotonic() if now is None else now
        if self.started is None:
            self.started = now
        else:
            self.base += now - self.started
            self.started = None

    def reset(self):
        self.base, self.started = 0.0, None


# ---------------------------------------------------------------- scheduled tasks (Windows Task Scheduler), read off the UI thread
class TaskCache:
    """The next runs of the Toolbox's own scheduled tasks. Reading them takes a moment, so it is done in a thread and
    the widget shows the last answer."""

    def __init__(self, loader=None):
        self.loader = loader
        self.rows = []                       # [(datetime, title)]
        self.at = 0.0
        self.busy = False

    def want(self, now=None):
        now = time.time() if now is None else now
        if self.loader is None or self.busy or now - self.at < TASK_REFRESH_S:
            return
        self.busy = True
        self.at = now

        def work():
            try:
                self.rows = [(when, title) for when, title in self.loader() if isinstance(when, datetime)]
            except Exception:                  # noqa: BLE001
                log_error()
            finally:
                self.busy = False
        threading.Thread(target=work, daemon=True).start()


def scheduler_loader():
    """The function TaskCache calls to read the next runs of the Toolbox's own tasks - Windows only (None elsewhere)."""
    import sys
    if not sys.platform.startswith("win"):
        return None

    def load():
        from toolbox_app import sched_engine as se
        rows = []
        for t in se.Scheduler().list():
            if t.get("folder") != se.FOLDER or not t.get("enabled"):
                continue
            try:
                rows.append((datetime.strptime(t.get("next") or "", "%Y-%m-%d %H:%M"), t["name"]))
            except ValueError:
                continue
        return rows
    return load


# ---------------------------------------------------------------- reading the data
def upcoming_events(host, now=None, tasks=None):
    """[(when text, title)] of the next reminders and tasks, soonest first."""
    from toolbox_app import reminders as rem
    now = now or datetime.now()
    rows = []
    try:
        for r in cached("reminders", 5.0, rem.load):
            d = rem.due_datetime(r)
            if d is None or r.get("fired"):
                continue
            rows.append((d, r.get("title") or r.get("link") or "Reminder", "Reminder"))
    except Exception:                          # noqa: BLE001
        log_error()
    for when, title in (tasks or []):
        rows.append((when, title, "Task"))
    rows = [r for r in rows if r[0] >= now - timedelta(minutes=1)]
    rows.sort(key=lambda r: r[0])
    out = []
    for d, title, _kind in rows[:EVENT_ROWS]:
        days = (d.date() - now.date()).days
        if days == 0:
            text = f"Today {d:%H:%M}" if (d.hour or d.minute) else "Today"
        elif days == 1:
            text = f"Tomorrow {d:%H:%M}" if (d.hour or d.minute) else "Tomorrow"
        else:
            text = f"{d:%d %b}" + (f" {d:%H:%M}" if (d.hour or d.minute) else "")
        out.append((text, clip(title, 38)))
    return out


_CACHE = {}


def cached(key, ttl, fn):
    """fn()'s answer, reused for `ttl` seconds (the widgets repaint every second; the settings file is not read that often)."""
    now = time.monotonic()
    hit = _CACHE.get(key)
    if hit is not None and now - hit[0] < ttl:
        return hit[1]
    value = fn()
    _CACHE[key] = (now, value)
    return value


def wishlist_deals():
    return cached("wishlist", 5.0, _wishlist_deals)


def _wishlist_deals():
    raw = load_config().get(WISHLIST_KEY)
    out = []
    for r in raw if isinstance(raw, list) else []:
        if isinstance(r, dict) and r.get("name"):
            out.append({"name": str(r["name"]), "steam": str(r.get("steam", "")), "key": str(r.get("key", "")),
                        "pct": int(r["pct"]) if isinstance(r.get("pct"), (int, float)) else 0})
    return out[:6]


def live_jobs():
    return jobs.QUEUE.snapshot(statuses=jobs.LIVE)


def job_line(j):
    title = "Private job" if getattr(j, "private", False) else clip(j.title, 30)
    if j.status == "active":
        return f"{title}  {int(j.progress)}%" if isinstance(j.progress, (int, float)) else f"{title}  working"
    return f"{title}  ({'paused' if j.status == 'paused' else 'waiting'})"


def now_playing(host):
    """The MP3 Player when it is still running behind the menu, else None."""
    tool = getattr(host, "kept", {}).get("MP3 Player")
    if tool is None:
        return None
    alive = getattr(host, "_tool_alive", None)
    try:
        return tool if (alive is None or alive(tool)) else None
    except Exception:                          # noqa: BLE001
        return None


def track_text(tool):
    """(title, artist, playing) for what the MP3 Player has loaded; ('', '', False) when nothing is."""
    try:
        path = getattr(tool, "now_path", None) or tool.queue.current()
        if not path or tool.player.frames is None:
            return "", "", False
        tr = tool.library.tracks.get(path) or {}
        title = tr.get("title") or os.path.splitext(os.path.basename(path))[0]
        return str(title), str(tr.get("artist") or ""), bool(tool.player.playing)
    except Exception:                          # noqa: BLE001
        return "", "", False


def track_art(tool):
    """The cover picture file of the song the MP3 Player has loaded, or ''."""
    try:
        path = getattr(tool, "now_path", None) or tool.queue.current()
        art = (tool.library.tracks.get(path) or {}).get("art")
        return str(art) if art and os.path.isfile(art) else ""
    except Exception:                          # noqa: BLE001
        return ""


# ---------------------------------------------------------------- the content of each widget
def content(host, kind, now=None):
    now = now or datetime.now()
    title = ml.WIDGET_KINDS[kind][0]
    c = {"title": title, "big": "", "rows": [], "empty": "", "buttons": [], "tools": [], "open": "", "image_path": ""}
    if kind == "clock":
        sw = host.stopwatch
        c["big"] = now.strftime("%H:%M:%S")
        c["rows"] = [f"Stopwatch  {mmss(sw.elapsed())}"]
        c["buttons"] = [("Stop" if sw.running() else "Start", "sw_toggle"), ("Reset", "sw_reset")]
    elif kind == "nowplaying":
        sp = spotify.state()
        if sp["playing"]:                       # Spotify is playing: its controls, and the MP3 controls stay away until it pauses
            c["title"] = title + " - Spotify"
            c["big"] = clip(sp["title"], 26)
            c["rows"] = [clip(sp["artist"], 34)] if sp["artist"] else []
            c["buttons"] = [("⏮", "sp_prev"), ("⏸", "sp_play"), ("⏭", "sp_next")]
            c["image_path"] = spotify.art_path(sp["artist"], sp["title"])
            c["open"] = ""
            return c
        tool = now_playing(host)
        name, artist, playing = track_text(tool) if tool is not None else ("", "", False)
        if name:
            c["big"] = clip(name, 26)
            c["rows"] = [clip(artist, 34)] if artist else []
            c["buttons"] = [("⏮", "prev"), ("⏸" if playing else "▶", "play"), ("⏭", "next")]
            c["image_path"] = track_art(tool)
        else:
            c["empty"] = "Nothing is playing."
            c["buttons"] = [("Open MP3 Player", "open")]
        c["open"] = "MP3 Player"
    elif kind == "wishlist":
        deals = wishlist_deals()
        c["rows"] = [f"{clip(d['name'], 24)}  {d['key']}" + (f"  ({d['pct']}% off)" if d["pct"] else "") for d in deals[:8]]
        c["empty"] = "No deals saved yet. Load your wishlist in Steam VS Keys."
        c["open"] = "Steam Wishlist Prices"
    elif kind == "events":
        rows = upcoming_events(host, now, getattr(host, "task_cache", None).rows if getattr(host, "task_cache", None) else None)
        c["rows"] = [f"{w}   {t}" for w, t in rows]
        c["empty"] = "Nothing coming up."
        c["open"] = "Reminders"
    elif kind == "jobs":
        live = live_jobs()
        c["rows"] = [job_line(j) for j in live[:JOB_ROWS]]
        if len(live) > JOB_ROWS:
            c["rows"].append(f"+ {len(live) - JOB_ROWS} more")
        c["empty"] = "No jobs running."
        c["open"] = "@jobs"
    elif kind == "recent":
        by_id = {entry_id(e): e for e in host.tool_entries()}
        shown = [by_id[eid] for eid in host.custom.get("recent", []) if eid in by_id and host.adult_allowed(by_id[eid])
                 and not host.is_disabled(by_id[eid])][:RECENT_SHOWN]
        c["tools"] = [(e, "open:" + entry_id(e)) for e in shown]
        c["empty"] = "Open a tool and it shows up here."
    return c


def act(host, kind, action):
    """A button on a widget. Returns True when it did something."""
    if action == "sw_toggle":
        host.stopwatch.toggle()
        return True
    if action == "sw_reset":
        host.stopwatch.reset()
        return True
    if kind == "nowplaying" and action in ("sp_prev", "sp_play", "sp_next"):
        sp = spotify.state()
        if not sp["running"]:
            return False
        return spotify.send(action[3:], sp["hwnd"])
    if kind == "nowplaying" and action in ("prev", "play", "next"):
        tool = now_playing(host)
        if tool is None:
            return False
        try:
            {"prev": tool.previous_track, "play": tool.toggle_play, "next": tool.next_track}[action]()
        except Exception:                      # noqa: BLE001
            log_error()
            return False
        return True
    if action == "open":
        return open_related(host, kind)
    if action.startswith("open:"):
        eid = action[5:]
        for e in host.tool_entries():
            if entry_id(e) == eid:
                host.open_entry(e)
                return True
    return False


def open_related(host, kind):
    """Click on a widget (not on one of its buttons): open the tool it belongs to."""
    target = ml.WIDGET_KINDS.get(kind) and content_target(kind)
    if not target:
        return False
    if target == "@jobs":
        host.open_jobs()
        return True
    for e in host.tool_entries():
        if entry_id(e) == target:
            host.open_entry(e)
            return True
    return False


def content_target(kind):
    return {"nowplaying": "MP3 Player", "wishlist": "Steam Wishlist Prices", "events": "Reminders", "jobs": "@jobs"}.get(kind, "")
