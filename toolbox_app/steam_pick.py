"""The logic behind the 'Random pick' tab of Steam VS Keys (no windows in here, so it can be tested on its own):
reading what Steam shows on a public profile (games with hours / last played, achievements), the weighting and
the random choice, and the texts shown for the picked game.

Steam has no key-less official API for playtime, so this reads the same public pages a browser sees.  Everything
that can't be read comes back as None (never an exception) and the tab then says why."""
import html as _html
import json
import math
import random
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime

MODES = [
    ("random", "Completely random"),
    ("less", "Favour games I've played less"),
    ("unplayed", "Only games I haven't played"),
]
MODE_LABELS = dict(MODES)
DEFAULT_BIAS = 60                   # 0 - 100, how strongly "less played" wins (only used by the 'less' mode)
MIN_WEIGHT = 0.002                  # even a much played game stays possible in the 'less' mode

SOURCES = [("library", "My library"), ("wishlist", "My wishlist")]
SOURCE_LABELS = dict(SOURCES)
# things that sit in a Steam library but aren't games you'd want picked
_NOT_GAMES = re.compile(r"dedicated server|soundtrack|\bsdk\b|authoring tools|test server|\bartbook\b", re.I)

LIBRARY_PRIVATE = ("Your library can't be read: this profile's game details are private, so there is nothing to pick "
                   "from. In Steam: Profile > Edit Profile > Privacy Settings > set 'Game details' to Public, then "
                   "press Reload profile.")

LIBRARY_UNREADABLE = ("Toolbox couldn't read your library. The page Steam sent didn't contain the list, even though that "
                      "can happen with a public profile. Paste a free Steam Web API key in the box above (it makes this reliable), "
                      "or press \u201cCopy details\u201d and send them to the developer.")

PRIVATE_NOTE = ("Playtime, last played and achievements couldn't be read. If your game details are private, set 'Game "
                "details' to Public in Steam (Profile > Edit Profile > Privacy Settings); otherwise add a Steam Web "
                "API key in Settings > Your data.")


# ================================================================ reading Steam's pages
def _hours(value):
    """'1,234.5' / 12.5 / '12' -> float hours (None if it isn't a number)."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace(",", "").replace(" ", "").strip()
    try:
        return float(text)
    except ValueError:
        return None


def _game_entry(g):
    """One game of the profile's list -> {"hours": float, "last": unix time or 0}. Handles both spellings Steam uses."""
    try:
        appid = int(g.get("appid", g.get("appID")))
    except (TypeError, ValueError):
        return None, None
    hours = _hours(g.get("hours_forever"))
    if hours is None and g.get("playtime_forever") is not None:       # minutes
        minutes = _hours(g.get("playtime_forever"))
        hours = None if minutes is None else minutes / 60
    if hours is None:
        hours = _hours(g.get("hoursOnRecord"))
    last = g.get("last_played", g.get("rtime_last_played", 0))
    try:
        last = int(last or 0)
    except (TypeError, ValueError):
        last = 0
    return appid, {"hours": round(hours or 0.0, 1), "last": last, "name": g.get("name") or ""}


def _find_game_lists(obj):
    """Every list of dicts that have an 'appid' anywhere inside parsed JSON (Steam has moved the list around before)."""
    found = []
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj) and any(("appid" in x or "appID" in x) for x in obj):
            found.append(obj)
        else:
            for x in obj:
                found += _find_game_lists(x)
    elif isinstance(obj, dict):
        for v in obj.values():
            found += _find_game_lists(v)
    return found


def _json_candidates(text):
    """Pieces of the page that could hold the games list as JSON: data-* attributes, '"rgGames": [...]' and
    'var rgGames = [...]' in scripts."""
    for m in re.finditer(r"""data-[\w-]+\s*=\s*(["'])(.*?)\1""", text, re.S):
        val = m.group(2)
        if "appid" in val or "rgGames" in val:
            yield _html.unescape(val)
    dec = json.JSONDecoder()
    for m in re.finditer(r'"?rgGames"?\s*[:=]\s*(?=\[)', text):
        try:
            obj, _end = dec.raw_decode(text, m.end())
            yield obj
        except ValueError:
            continue


def parse_games_page(text):
    """The HTML of steamcommunity.com/profiles/<id>/games/?tab=all -> {appid: {"hours", "last", "name"}},
    or None when the list isn't there (private profile / private game details / a page that has no list)."""
    if not text:
        return None
    for cand in _json_candidates(text):
        try:
            data = json.loads(cand) if isinstance(cand, str) else cand
        except ValueError:
            continue
        lists = _find_game_lists(data)
        if not lists and isinstance(data, dict) and isinstance(data.get("rgGames"), list):
            lists = [data["rgGames"]]                         # an empty list is a (very small) readable library
        if not lists:
            continue
        out = {}
        for g in max(lists, key=len):
            if isinstance(g, dict):
                appid, entry = _game_entry(g)
                if appid is not None:
                    out[appid] = entry
        return out
    return None


def looks_private(text):
    """Does the page say the profile (or its game list) is private?"""
    return bool(text) and bool(re.search(r"profile_private_info|This profile is private|profile is private", text, re.I))


def page_facts(text, status=None):
    """A short, harmless description of a page (no personal data) for the 'copy details' button."""
    if text is None:
        return f"status {status}: no page"
    title = re.search(r"<title>(.*?)</title>", text, re.S | re.I)
    attrs = sorted(set(re.findall(r"\b(data-[\w-]+)\s*=", text)))[:25]
    marks = [w for w in ("rgGames", "data-profile-gameslist", "gameslist_config", "profile_private_info", "appid",
                         "hours_forever", "playtime_forever", "login", "g_steamID") if w in text]
    return (f"status {status}, {len(text)} chars, title={(title.group(1).strip()[:80] if title else None)!r}, "
            f"markers={marks}, data-attributes={attrs}")


def parse_owned_api(data):
    """IPlayerService/GetOwnedGames JSON -> same shape as parse_games_page, or None (empty 'response' = private)."""
    try:
        games = (data.get("response") or {}).get("games")
    except AttributeError:
        return None
    if not isinstance(games, list):
        return None
    out = {}
    for g in games:
        try:
            appid = int(g["appid"])
        except (KeyError, TypeError, ValueError):
            continue
        out[appid] = {"hours": round((g.get("playtime_forever") or 0) / 60, 1),
                      "last": int(g.get("rtime_last_played") or 0), "name": g.get("name") or ""}
    return out


def parse_achievements_api(data):
    """ISteamUserStats/GetPlayerAchievements JSON -> (earned, total); (0, 0) = no achievements; None = not readable."""
    try:
        ps = data.get("playerstats") or {}
    except AttributeError:
        return None
    if ps.get("success") is False:
        msg = str(ps.get("error", "")).lower()
        return (0, 0) if "no stats" in msg or "no achievements" in msg or "not have stats" in msg else None
    items = ps.get("achievements")
    if items is None:
        return (0, 0) if ps.get("success") else None
    return sum(1 for a in items if a.get("achieved") in (1, True, "1")), len(items)


def parse_games_xml(text):
    """The older ...?xml=1 list (hours only, no 'last played') -> same shape as parse_games_page, or None."""
    if not text:
        return None
    try:
        root = ET.fromstring(text.strip())
    except ET.ParseError:
        return None
    if root.find("error") is not None or root.tag != "gamesList":
        return None
    games = root.find("games")
    if games is None:
        return None
    out = {}
    for g in games.findall("game"):
        appid, entry = _game_entry({"appid": g.findtext("appID"), "hoursOnRecord": g.findtext("hoursOnRecord"),
                                    "name": g.findtext("name")})
        if appid is not None:
            out[appid] = entry
    return out


def parse_achievements_xml(text):
    """.../stats/<appid>/?xml=1 -> (earned, total).  (0, 0) = the game has no achievements.  None = not readable."""
    if not text:
        return None
    try:
        root = ET.fromstring(text.strip())
    except ET.ParseError:
        return None
    if root.tag != "playerstats" or root.find("error") is not None:
        return None
    ach = root.find("achievements")
    if ach is None:
        return (0, 0) if root.find("game") is not None else None
    items = ach.findall("achievement")
    return sum(1 for a in items if a.get("closed") == "1"), len(items)


def parse_achievements_html(text):
    """.../stats/<appid>/achievements page: 'X of Y (Z%) achievements earned' -> (earned, total), or None."""
    if not text:
        return None
    m = re.search(r"(\d[\d,]*)\s+of\s+(\d[\d,]*)\s*\(\s*\d+\s*%\s*\)\s+achievements", text, re.I)
    if m:
        return int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))
    if re.search(r"no\s+achievements|does not have any achievements|no stats", text, re.I):
        return (0, 0)
    return None


# ================================================================ choosing
def weight_for(mode, bias, hours):
    """How likely a game is to be picked. hours None = playtime unknown (counts as unplayed)."""
    hours = hours or 0.0
    if mode == "unplayed":
        return 1.0 if hours < 0.05 else 0.0
    if mode == "less":
        strength = max(0, min(100, bias)) / 100
        return max(MIN_WEIGHT, math.exp(-strength * hours / 5.0))
    return 1.0


def weights(appids, played, mode, bias):
    """One weight per appid. `played` = {appid: {"hours": ...}} or None when the profile isn't readable."""
    if played is None:
        mode = "random"
    return [weight_for(mode, bias, (played or {}).get(a, {}).get("hours")) for a in appids]


def pick(appids, played, mode, bias, avoid=(), rng=random):
    """The random game. Never `avoid`s a game (e.g. the previous pick or ones skipped this round) while others remain.
    Returns None when nothing can be picked (empty list / nobody unplayed)."""
    avoid = set(avoid)
    pool = [a for a in appids if a not in avoid] or list(appids)
    if not pool:
        return None
    w = weights(pool, played, mode, bias)
    if sum(w) <= 0:
        return None
    return rng.choices(pool, weights=w, k=1)[0]


def library_pool(played):
    """The appids of the games in a readable library (tools, servers and soundtracks left out)."""
    return [a for a, e in (played or {}).items() if not _NOT_GAMES.search(e.get("name") or "")]


def reel_strip(appids, winner, length=40, win_index=33, rng=random):
    """The cards that scroll past: random wishlist games with the winner at `win_index`; no game twice in a row
    (as far as the wishlist is big enough)."""
    others = [a for a in appids if a != winner] or [winner]
    strip = []
    for i in range(length):
        if i == win_index:
            strip.append(winner)
            continue
        choice = rng.choice(others)
        for _ in range(6):
            nearby = {strip[-1]} if strip else set()
            if i + 1 == win_index:
                nearby.add(winner)
            if choice not in nearby or len(others) < 3:
                break
            choice = rng.choice(others)
        strip.append(choice)
    return strip


# ================================================================ texts
def hours_text(hours):
    if hours is None:
        return "—"
    if hours < 0.05:
        return "Not played yet"
    if hours < 1:
        return f"{round(hours * 60)} min"
    return f"{hours:,.1f} h".replace(".0 h", " h")


def last_played_text(last, now=None):
    if not last:
        return "—"
    now = now or time.time()
    when = datetime.fromtimestamp(last)
    days = int((now - last) // 86400)
    if days <= 0:
        ago = "today"
    elif days == 1:
        ago = "yesterday"
    elif days < 60:
        ago = f"{days} days ago"
    elif days < 730:
        ago = f"{days // 30} months ago"
    else:
        ago = f"{days // 365} years ago"
    return f"{when.day} {when.strftime('%b %Y')} ({ago})"


def achievements_text(result):
    if result is None:
        return "—"
    earned, total = result
    if not total:
        return "This game has no achievements"
    return f"{earned} of {total}  ({round(earned * 100 / total)}%)"


def describe(played, appid, readable_ok=True):
    """The three profile lines for one game: (hours, last played, achievements-needed?).
    `played` None = not readable at all."""
    if played is None:
        return None
    entry = played.get(appid)
    if entry is None:
        return {"hours": "Not played yet", "last": "—", "owned": False}
    return {"hours": hours_text(entry["hours"]), "last": last_played_text(entry["last"]), "owned": True}
