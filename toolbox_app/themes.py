"""Extra theme features: share a theme as a file, switch between light and dark by itself, a theme for each season and the
December snow. Everything here is plain logic (no windows) so it can be tested on its own."""
import json
import re
import sys
from datetime import date, datetime

from toolbox_app.theme import PALETTES, SCHEMES, valid_color

FILE_KIND = "toolbox-theme"
FILE_EXT = ".toolboxtheme"
AUTO_MODES = ("off", "time", "windows")
SNOW_MODES = ("december", "always", "off")
SEASONS = ("winter", "spring", "summer", "autumn")
SEASON_LABELS = {"winter": "Winter (Dec - Feb)", "spring": "Spring (Mar - May)", "summer": "Summer (Jun - Aug)",
                 "autumn": "Autumn (Sep - Nov)"}
DEFAULT_SEASON_SCHEMES = {"winter": "Ocean", "spring": "Forest", "summer": "Sunset", "autumn": "Berry"}
DEFAULT_LIGHT_FROM, DEFAULT_DARK_FROM = "07:00", "19:00"


# ---------------------------------------------------------------- sharing a theme
def export_look(name, mode, scheme, accent, scheme_color):
    """The theme as a dict that can be saved as a .toolboxtheme file."""
    return {"kind": FILE_KIND, "version": 1, "name": str(name or "My theme")[:40], "mode": mode, "scheme": scheme,
            "accent": accent or "", "scheme_color": scheme_color or ""}


def save_look(path, look):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(look, f, indent=2)


def read_look(path):
    """Read and check a theme file. Returns {name, mode, scheme, accent, scheme_color} or raises ValueError with a sentence
    for the person."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        raise ValueError("That file could not be read as a theme.") from None
    return clean_look(data)


def clean_look(data):
    if not isinstance(data, dict) or data.get("kind") != FILE_KIND:
        raise ValueError("That is not a Toolbox theme file.")
    mode = data.get("mode")
    scheme = data.get("scheme")
    color = data.get("scheme_color") or ""
    accent = data.get("accent") or ""
    if mode not in PALETTES:
        raise ValueError("The theme file has an unknown light/dark mode.")
    if scheme not in SCHEMES and scheme != "Custom":
        raise ValueError("The theme file uses a colour scheme this version doesn't have.")
    if scheme == "Custom" and not valid_color(color):
        raise ValueError("The theme file's own colour is not valid.")
    if color and not valid_color(color):
        color = ""
    if accent and not valid_color(accent):
        accent = ""
    name = re.sub(r"\s+", " ", str(data.get("name") or "Imported theme")).strip()[:40] or "Imported theme"
    return {"name": name, "mode": mode, "scheme": scheme, "accent": accent.lower(), "scheme_color": color.lower()}


# ---------------------------------------------------------------- light / dark by itself
def parse_clock(text, default):
    """'7:30' / '07:30' -> minutes after midnight; bad text -> the default's value."""
    m = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", str(text or ""))
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
        return int(m.group(1)) * 60 + int(m.group(2))
    return parse_clock(default, "00:00") if default != "00:00" else 0


def mode_by_time(now, light_from=DEFAULT_LIGHT_FROM, dark_from=DEFAULT_DARK_FROM):
    """'light' from `light_from` until `dark_from`, else 'dark'."""
    start, end = parse_clock(light_from, DEFAULT_LIGHT_FROM), parse_clock(dark_from, DEFAULT_DARK_FROM)
    minute = now.hour * 60 + now.minute
    if start == end:
        return "dark"
    inside = start <= minute < end if start < end else (minute >= start or minute < end)
    return "light" if inside else "dark"


def windows_mode():
    """'dark' or 'light' as Windows' own app setting says, None when it can't be read (not Windows)."""
    if not sys.platform.startswith("win"):
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            value, _kind = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return "light" if int(value) else "dark"
    except Exception:                                        # noqa: BLE001
        return None


def auto_mode(setting, now=None, light_from=DEFAULT_LIGHT_FROM, dark_from=DEFAULT_DARK_FROM, windows=windows_mode):
    """Which mode the automatic switch wants right now: 'light', 'dark' or None (switch is off / can't tell)."""
    if setting == "time":
        return mode_by_time(now or datetime.now(), light_from, dark_from)
    if setting == "windows":
        return windows()
    return None


# ---------------------------------------------------------------- seasons and snow
def season_of(day=None, southern=False):
    month = (day or date.today()).month
    north = "winter" if month in (12, 1, 2) else "spring" if month in (3, 4, 5) else "summer" if month in (6, 7, 8) else "autumn"
    if not southern:
        return north
    return {"winter": "summer", "summer": "winter", "spring": "autumn", "autumn": "spring"}[north]


def season_schemes(saved):
    """The colour scheme of every season: the saved choices (checked) over the defaults."""
    out = dict(DEFAULT_SEASON_SCHEMES)
    if isinstance(saved, dict):
        for s in SEASONS:
            if saved.get(s) in SCHEMES:
                out[s] = saved[s]
    return out


def scheme_for_day(enabled, saved, day=None):
    """The scheme the seasons switch wants today, or None when it is off."""
    if not enabled:
        return None
    return season_schemes(saved)[season_of(day)]


def snow_active(setting, day=None):
    day = day or date.today()
    if setting == "always":
        return True
    if setting == "off":
        return False
    return day.month == 12                                   # "december" (the default)
