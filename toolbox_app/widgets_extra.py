"""The data behind the menu widgets added in 34.2: calendar, Steam game, battery and power plan, downloads, countdowns,
quote / fact of the day, dice and coin. No windows in here: every function takes what it needs (a folder, a runner, a clock)
so it can be tested on its own. menuwidgets.py turns these into widget content."""
import calendar
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from toolbox_app.core import DATA_DIR, load_config, log_error, save_config

IS_WIN = sys.platform.startswith("win")
NO_WINDOW = 0x08000000 if IS_WIN else 0
WEEKDAYS = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")


def _cfg_list(key):
    raw = load_config().get(key)
    return raw if isinstance(raw, list) else []


# ================================================================================ calendar
def month_grid(year, month, marked=(), today=None):
    """Weeks of the month as [[(day number or 0, has an event, is today)]] (Monday first)."""
    marked = set(marked)
    today = today or date.today()
    weeks = []
    for week in calendar.Calendar(firstweekday=0).monthdatescalendar(year, month):
        weeks.append([(d.day, d.day in marked, d == today) if d.month == month else (0, False, False) for d in week])
    return weeks


def month_title(year, month):
    return f"{calendar.month_name[month]} {year}"


def shift_month(year, month, by):
    n = year * 12 + (month - 1) + by
    return n // 12, n % 12 + 1


# ================================================================================ countdowns (game releases, birthdays ...)
COUNTDOWN_KEY = "countdowns"
MAX_COUNTDOWNS = 30


def parse_day(text):
    """A date typed as 2027-03-14, 14-03-2027, 14/03/2027 or 14.03.2027; None when it is not one."""
    t = str(text or "").strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    return None


def countdowns():
    out = []
    for r in _cfg_list(COUNTDOWN_KEY):
        if isinstance(r, dict) and r.get("name") and parse_day(r.get("date")):
            out.append({"name": str(r["name"])[:60], "date": str(r["date"]), "yearly": bool(r.get("yearly"))})
    return out[:MAX_COUNTDOWNS]


def save_countdowns(items):
    save_config({COUNTDOWN_KEY: [dict(i) for i in items[:MAX_COUNTDOWNS]]})


def add_countdown(name, day_text, yearly=False):
    """Returns the saved entry, or None when the name is empty or the date is not understood."""
    name = " ".join(str(name or "").split())
    day = parse_day(day_text)
    if not name or day is None:
        return None
    items = countdowns()
    if len(items) >= MAX_COUNTDOWNS:
        return None
    entry = {"name": name[:60], "date": day.isoformat(), "yearly": bool(yearly)}
    items.append(entry)
    save_countdowns(items)
    return entry


def remove_countdown(index):
    items = countdowns()
    if 0 <= index < len(items):
        del items[index]
        save_countdowns(items)
        return True
    return False


def target_day(entry, today=None):
    """The day the countdown runs to: the date itself, or (every year) its next turn."""
    today = today or date.today()
    day = parse_day(entry["date"])
    if day is None or not entry.get("yearly"):
        return day
    for year in (today.year, today.year + 1):
        try:
            cand = day.replace(year=year)
        except ValueError:                                   # 29 February in a year without one
            cand = date(year, 3, 1)
        if cand >= today:
            return cand
    return day


def days_left(entry, today=None):
    today = today or date.today()
    day = target_day(entry, today)
    return None if day is None else (day - today).days


def countdown_text(days):
    if days is None:
        return ""
    if days == 0:
        return "today!"
    if days == 1:
        return "tomorrow"
    if days == -1:
        return "yesterday"
    if days < 0:
        return f"{-days} days ago"
    return f"{days} days"


def countdown_rows(today=None, limit=6):
    """[(text, days)] soonest first; ones that already passed (and do not repeat) are listed after the coming ones."""
    today = today or date.today()
    rows = []
    for e in countdowns():
        d = days_left(e, today)
        rows.append((d if d >= 0 else 10 ** 6 - d, e["name"], d))
    rows.sort()
    return [(f"{name}   {countdown_text(d)}", d) for _k, name, d in rows[:limit]]


def countdown_days_in_month(year, month, today=None):
    out = set()
    for e in countdowns():
        d = target_day(e, today or date(year, month, 1))
        if d and d.year == year and d.month == month:
            out.add(d.day)
        elif d and e.get("yearly") and d.month == month:
            out.add(d.day)
    return out


# ================================================================================ Steam: the game being played
class SteamSession:
    """Remembers when the current game started (Steam only says which game runs, not for how long)."""

    def __init__(self, clock=time.time):
        self.clock = clock
        self.appid = 0
        self.since = 0.0

    def update(self, appid):
        """Returns (appid, seconds in this game); appid 0 when no game runs."""
        appid = int(appid or 0)
        now = self.clock()
        if appid != self.appid:
            if self.appid:
                save_config({"steam_last": {"appid": self.appid, "seconds": int(now - self.since), "at": int(now)}})
            self.appid, self.since = appid, now
        return appid, (now - self.since) if appid else 0.0


STEAM = SteamSession()


def _reg_value(path, name):
    if not IS_WIN:
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def steam_running_appid(reader=_reg_value):
    """The id of the Steam game running now (0 when none, or when Steam is not there)."""
    v = reader(r"Software\Valve\Steam", "RunningAppID")
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def steam_root(reader=_reg_value):
    p = reader(r"Software\Valve\Steam", "SteamPath")
    return str(p) if p else ""


def library_folders(root):
    """Steam library folders: the main one plus the ones named in libraryfolders.vdf."""
    out = [os.path.join(root, "steamapps")] if root else []
    vdf = os.path.join(root, "steamapps", "libraryfolders.vdf") if root else ""
    try:
        text = Path(vdf).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for m in re.finditer(r'"path"\s+"([^"]+)"', text):
        p = os.path.join(m.group(1).replace("\\\\", "\\"), "steamapps")
        if p not in out:
            out.append(p)
    return out


def app_name(appid, root):
    """The game's name from its appmanifest file, or 'Game <id>' when it is not found."""
    for lib in library_folders(root):
        try:
            text = Path(lib, f"appmanifest_{int(appid)}.acf").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = re.search(r'"name"\s+"([^"]+)"', text)
        if m:
            return m.group(1)
    return f"Game {appid}"


def duration_text(seconds):
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m = rem // 60
    if h:
        return f"{h} h {m:02d} min"
    return f"{m} min" if m else f"{seconds} s"


def steam_now(session=STEAM, reader=_reg_value):
    """{"playing", "name", "seconds", "appid", "last"} for the widget."""
    appid, secs = session.update(steam_running_appid(reader))
    out = {"playing": bool(appid), "name": "", "seconds": secs, "appid": appid, "last": ""}
    if appid:
        out["name"] = app_name(appid, steam_root(reader))
    else:
        last = load_config().get("steam_last")
        if isinstance(last, dict) and last.get("appid"):
            out["last"] = f"Last: {app_name(last['appid'], steam_root(reader))}  ({duration_text(last.get('seconds', 0))})"
    return out


# ================================================================================ battery and power plan
def battery_status(reader=None):
    """{"has_battery", "percent", "plugged", "charging", "seconds_left"} (Windows: GetSystemPowerStatus). None when unknown."""
    if reader is not None:
        return reader()
    if not IS_WIN:
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class SPS(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte), ("BatteryLifePercent", ctypes.c_ubyte),
                        ("SystemStatusFlag", ctypes.c_ubyte), ("BatteryLifeTime", wintypes.DWORD),
                        ("BatteryFullLifeTime", wintypes.DWORD)]
        s = SPS()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
            return None
        return parse_power_status(s.ACLineStatus, s.BatteryFlag, s.BatteryLifePercent, s.BatteryLifeTime)
    except Exception:                                        # noqa: BLE001
        return None


def parse_power_status(ac, flag, percent, life):
    has = flag not in (128, 255)                              # 128 = no battery, 255 = unknown
    out = {"has_battery": has, "percent": percent if 0 <= percent <= 100 else None, "plugged": ac == 1,
           "charging": bool(flag & 8) if flag != 255 else False,
           "seconds_left": int(life) if life not in (0xFFFFFFFF, 4294967295) and life >= 0 else None}
    return out


def _powercfg(*args, runner=None):
    if runner is not None:
        return runner(args)
    try:
        r = subprocess.run(("powercfg",) + tuple(args), capture_output=True, text=True, timeout=8, creationflags=NO_WINDOW)
        return r.stdout or ""
    except (OSError, subprocess.SubprocessError):
        return ""


def parse_plans(text):
    """[(guid, name, active)] from the output of `powercfg /list`."""
    out = []
    for m in re.finditer(r"GUID:\s*([0-9a-fA-F-]{36})\s*\(([^)]*)\)\s*(\*)?", text or ""):
        out.append((m.group(1).lower(), m.group(2).strip(), bool(m.group(3))))
    return out


def power_plans(runner=None):
    if not IS_WIN and runner is None:
        return []
    return parse_plans(_powercfg("/list", runner=runner))


def set_plan(guid, runner=None):
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", str(guid)):
        return False
    _powercfg("/setactive", str(guid), runner=runner)
    return True


def next_plan(plans):
    """The plan after the active one (they are cycled with one button)."""
    if len(plans) < 2:
        return None
    for i, (_g, _n, active) in enumerate(plans):
        if active:
            return plans[(i + 1) % len(plans)]
    return plans[0]


class PowerCache:
    """Battery and plans, read in a thread (powercfg takes a moment); the widget shows the last answer."""

    def __init__(self, battery=battery_status, plans=power_plans, every=8.0):
        self.battery, self.plans_fn, self.every = battery, plans, every
        self.data = {"battery": None, "plans": []}
        self.at = 0.0
        self.busy = False

    def want(self, now=None, wait=False):
        now = time.time() if now is None else now
        if self.busy or now - self.at < self.every:
            return
        self.busy = True
        self.at = now

        def work():
            try:
                self.data = {"battery": self.battery(), "plans": self.plans_fn()}
            except Exception:                                # noqa: BLE001
                log_error()
            finally:
                self.busy = False
        t = threading.Thread(target=work, daemon=True)
        t.start()
        if wait:
            t.join()

    def refresh_soon(self):
        self.at = 0.0


POWER = PowerCache()


def power_rows(data):
    """(big text, [rows]) for the battery widget."""
    b = data.get("battery")
    plans = data.get("plans") or []
    active = next((n for _g, n, a in plans if a), "")
    rows = []
    if b is None:
        big = "Power"
    elif not b["has_battery"]:
        big = "No battery"
        rows.append("Plugged in (desktop PC)" if b["plugged"] else "Mains power")
    else:
        big = f"{b['percent']}%" if b["percent"] is not None else "Battery"
        if b["charging"]:
            rows.append("Charging")
        elif b["plugged"]:
            rows.append("Plugged in")
        else:
            left = b["seconds_left"]
            rows.append("On battery" + (f", {duration_text(left)} left" if left else ""))
    if active:
        rows.append(f"Plan: {active}")
    return big, rows


# ================================================================================ downloads
PARTIAL = (".crdownload", ".part", ".tmp", ".download", ".partial", ".opdownload")


def downloads_folder():
    custom = load_config().get("downloads_widget_folder")
    if custom and os.path.isdir(str(custom)):
        return str(custom)
    return str(Path.home() / "Downloads")


def latest_files(folder, n=5):
    """The newest n finished files of a folder (not folders, not hidden or half-downloaded ones): [(path, mtime, size)]."""
    out = []
    try:
        with os.scandir(folder) as it:
            for e in it:
                try:
                    if not e.is_file() or e.name.startswith(".") or e.name.lower().endswith(PARTIAL) or e.name.lower() == "desktop.ini":
                        continue
                    st = e.stat()
                except OSError:
                    continue
                out.append((e.path, st.st_mtime, st.st_size))
    except OSError:
        return []
    out.sort(key=lambda r: -r[1])
    return out[:n]


def age_text(mtime, now=None):
    d = max(0, (now if now is not None else time.time()) - mtime)
    if d < 60:
        return "just now"
    if d < 3600:
        return f"{int(d // 60)} min ago"
    if d < 86400:
        return f"{int(d // 3600)} h ago"
    return f"{int(d // 86400)} d ago"


def size_text(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0
    return ""


# ================================================================================ quote / fact of the day
QUOTE_URL = "https://zenquotes.io/api/today"                         # no key needed
FACT_URL = "https://uselessfacts.jsph.pl/api/v2/facts/today?language=en"
CACHE_FILE = "daily_quote.json"
FALLBACK_QUOTES = (
    ("The only way to do great work is to love what you do.", "Steve Jobs"),
    ("It always seems impossible until it's done.", "Nelson Mandela"),
    ("Well done is better than well said.", "Benjamin Franklin"),
    ("Whether you think you can or you think you can't, you're right.", "Henry Ford"),
    ("Simplicity is the ultimate sophistication.", "Leonardo da Vinci"),
    ("Do what you can, with what you have, where you are.", "Theodore Roosevelt"),
    ("A smooth sea never made a skilled sailor.", "Franklin D. Roosevelt"),
)
FALLBACK_FACTS = (
    "Honey never spoils: jars found in ancient tombs were still fine to eat.",
    "Octopuses have three hearts and blue blood.",
    "A day on Venus is longer than its year.",
    "Bananas are berries, but strawberries are not.",
    "The shortest war in history lasted about 40 minutes.",
    "Wombat droppings are cube-shaped.",
    "There are more possible chess games than atoms in the observable universe.",
)


def parse_quote(text):
    """(quote, author) from the quote service's answer, or None."""
    try:
        data = json.loads(text)
        item = data[0] if isinstance(data, list) else data
        q, a = str(item.get("q") or "").strip(), str(item.get("a") or "").strip()
        return (q, a) if q else None
    except (ValueError, AttributeError, IndexError, TypeError):
        return None


def parse_fact(text):
    try:
        data = json.loads(text)
        t = str(data.get("text") or "").strip()
        return t or None
    except (ValueError, AttributeError, TypeError):
        return None


def fallback(kind, today=None):
    """Something to show when the site cannot be reached: one per day, the same all day."""
    n = (today or date.today()).toordinal()
    if kind == "fact":
        return FALLBACK_FACTS[n % len(FALLBACK_FACTS)], ""
    return FALLBACK_QUOTES[n % len(FALLBACK_QUOTES)]


def _fetch(url, timeout=8):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "Toolbox", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:                  # noqa: S310 - a fixed https address
        return r.read(200_000).decode("utf-8", "replace")


class DailyText:
    """The quote / the fact of today. Read from the site once per day (in a thread) and kept in DATA_DIR/daily_quote.json."""

    def __init__(self, fetch=_fetch, today=date.today, path=None):
        self.fetch, self.today = fetch, today
        self.path = path or os.path.join(DATA_DIR, CACHE_FILE)
        self.busy = {}
        self.failed_at = {}

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _store(self, kind, day, text, author):
        d = self._load()
        d[kind] = {"day": day, "text": text, "author": author}
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(d, f)
        except OSError:
            pass

    def get(self, kind, now=None, wait=False):
        """(text, author, live?) for today. Starts a read when today's is not stored yet."""
        day = self.today().isoformat()
        hit = self._load().get(kind)
        if isinstance(hit, dict) and hit.get("day") == day and hit.get("text"):
            return hit["text"], hit.get("author", ""), True
        now = time.time() if now is None else now
        if not self.busy.get(kind) and now - self.failed_at.get(kind, 0) > 600:
            self.busy[kind] = True

            def work():
                try:
                    if kind == "fact":
                        text, author = parse_fact(self.fetch(FACT_URL)), ""
                    else:
                        got = parse_quote(self.fetch(QUOTE_URL))
                        text, author = got if got else (None, "")
                    if text:
                        self._store(kind, day, text, author)
                    else:
                        self.failed_at[kind] = now
                except Exception:                            # noqa: BLE001 - offline: the stored lines are shown
                    self.failed_at[kind] = now
                finally:
                    self.busy[kind] = False
            t = threading.Thread(target=work, daemon=True)
            t.start()
            if wait:
                t.join()
                hit = self._load().get(kind)
                if isinstance(hit, dict) and hit.get("day") == day and hit.get("text"):
                    return hit["text"], hit.get("author", ""), True
        text, author = fallback(kind, self.today())
        return text, author, False


DAILY = DailyText()


def wrap_words(text, width):
    """Cut text into lines of at most `width` characters, on spaces."""
    words, lines, cur = str(text or "").split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines


# ================================================================================ dice and coin
DICE = (6, 20, 100)


class Rolls:
    """What the dice / coin widget shows: the last throw. Lives on the menu (not saved)."""

    def __init__(self, rng=random):
        self.rng = rng
        self.big = "Roll!"
        self.rows = ["Roll a die or flip a coin."]
        self.history = []

    def roll(self, sides):
        sides = sides if sides in DICE else 6
        n = self.rng.randint(1, sides)
        self._set(str(n), f"d{sides}")
        return n

    def flip(self):
        side = self.rng.choice(("Heads", "Tails"))
        self._set(side, "coin")
        return side

    def _set(self, value, what):
        self.history = (self.history + [f"{what}: {value}"])[-5:]
        self.big = value
        before = list(reversed(self.history[:-1]))[:3]
        self.rows = [what] + (["Before: " + "   ".join(before)] if before else [])


ROLLS = Rolls()
