"""RetroAchievements for EmuTool: look up any public profile and follow its progress.

RetroAchievements has no key-less API: reading a profile needs a (free) Web API key from the person's own
RetroAchievements settings page. The profile that is looked up can be anybody's public one - yours or a friend's.
Nothing here touches the user interface; every function can be tested with a fake `opener`."""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from toolbox_app.core import DATA_DIR

API = "https://retroachievements.org/API/"
MEDIA = "https://media.retroachievements.org"
SITE = "https://retroachievements.org"
KEY_PAGE = SITE + "/controlpanel.php"
IMAGE_FOLDER = DATA_DIR / "emutool" / "ra"
TIMEOUT = 15
PAGE = 500                     # games per request (the API's own maximum)
MAX_PAGES = 4                  # 2000 games is plenty for a progress list
USER_AGENT = "Toolbox-EmuTool/1.0"


class RAError(Exception):
    """A problem worded for the person using the tool."""


# ---------------------------------------------------------------- what the person typed
def clean_user(text):
    """A username from what was typed: the name itself, '@name', or a link to the profile
    (https://retroachievements.org/user/Name)."""
    text = (text or "").strip()
    m = re.search(r"retroachievements\.org/(?:user|u)/([^/?#\s]+)", text, re.I)
    if m:
        text = urllib.parse.unquote(m.group(1))
    text = text.lstrip("@").strip()
    return text if re.fullmatch(r"[A-Za-z0-9_.\-]{2,40}", text) else ""


def clean_key(text):
    """The Web API key from what was pasted (a stray 'y=' or quotes are dropped)."""
    text = (text or "").strip().strip("\"'")
    m = re.search(r"(?:^|[?&])y=([A-Za-z0-9]+)", text)
    if m:
        text = m.group(1)
    return text if re.fullmatch(r"[A-Za-z0-9]{16,64}", text) else ""


# ---------------------------------------------------------------- talking to the site
def _get_json(endpoint, params, opener=None):
    url = API + endpoint + "?" + urllib.parse.urlencode(params)
    opener = opener or urllib.request.urlopen
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener(req, timeout=TIMEOUT) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise RAError("RetroAchievements didn't accept that Web API key. Copy it again from your "
                          "RetroAchievements settings page.") from None
        if e.code == 404:
            raise RAError("RetroAchievements doesn't know that user.") from None
        if e.code == 429:
            raise RAError("RetroAchievements says that's too many requests. Wait a minute and try again.") from None
        raise RAError(f"RetroAchievements answered with an error ({e.code}). Try again later.") from None
    except (urllib.error.URLError, OSError, TimeoutError):
        raise RAError("Couldn't reach RetroAchievements. Check your internet connection.") from None
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        raise RAError("RetroAchievements sent something unreadable. Try again later.") from None
    if isinstance(data, dict) and (data.get("Error") or (data.get("message") and len(data) <= 2)):
        text = str(data.get("Error") or data.get("message"))
        if "unauth" in text.lower() or "key" in text.lower():
            raise RAError("RetroAchievements didn't accept that Web API key. Copy it again from your "
                          "RetroAchievements settings page.")
        raise RAError(text[:200])
    return data


def _g(d, *names, default=None):
    """First of these keys that is in `d` (the API answers PascalCase, its own client libraries camelCase)."""
    if isinstance(d, dict):
        for n in names:
            if n in d and d[n] is not None:
                return d[n]
    return default


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def image_url(rel):
    """Full address of a picture from a path the API gives ('/Images/068578.png', '/UserPic/x.png'), or from a badge
    name."""
    if not rel:
        return ""
    rel = str(rel)
    if rel.startswith("http"):
        return rel
    if not rel.startswith("/"):
        rel = f"/Badge/{rel}.png"
    return MEDIA + rel


# ---------------------------------------------------------------- the profile
def fetch_summary(user, key, opener=None):
    data = _get_json("API_GetUserSummary.php", {"u": user, "y": key, "g": 10, "a": 12}, opener)
    if not isinstance(data, dict) or not _g(data, "User", "user"):
        raise RAError("RetroAchievements doesn't know that user.")
    awarded = _g(data, "Awarded", "awarded", default={}) or {}
    recent_games = []
    for g in _g(data, "RecentlyPlayed", "recentlyPlayed", default=[]) or []:
        gid = _int(_g(g, "GameID", "gameId"))
        a = awarded.get(str(gid)) or awarded.get(gid) or {}
        recent_games.append({
            "id": gid, "title": _g(g, "Title", "title", default="?"), "console": _g(g, "ConsoleName", "consoleName", default=""),
            "icon": _g(g, "ImageIcon", "imageIcon", default=""), "played": _g(g, "LastPlayed", "lastPlayed", default=""),
            "total": _int(_g(g, "AchievementsTotal", "achievementsTotal", default=_g(a, "NumPossibleAchievements"))),
            "earned": _int(_g(a, "NumAchieved", "numAchieved")), "hardcore": _int(_g(a, "NumAchievedHardcore", "numAchievedHardcore")),
        })
    achievements = []
    recent = _g(data, "RecentAchievements", "recentAchievements", default={}) or {}
    for per_game in (recent.values() if isinstance(recent, dict) else []):
        for a in (per_game.values() if isinstance(per_game, dict) else []):
            achievements.append({
                "id": _int(_g(a, "ID", "id")), "game_id": _int(_g(a, "GameID", "gameId")),
                "game": _g(a, "GameTitle", "gameTitle", default=""), "title": _g(a, "Title", "title", default="?"),
                "desc": _g(a, "Description", "description", default=""), "points": _int(_g(a, "Points", "points")),
                "badge": _g(a, "BadgeName", "badgeName", default=""), "date": _g(a, "DateAwarded", "dateAwarded", default=""),
                "hardcore": bool(_int(_g(a, "HardcoreAchieved", "hardcoreAchieved"))),
            })
    achievements.sort(key=lambda a: a["date"], reverse=True)
    last = _g(data, "LastGame", "lastGame", default={}) or {}
    return {
        "user": _g(data, "User", "user"), "ulid": _g(data, "ULID", "ulid", default=""),
        "since": _g(data, "MemberSince", "memberSince", default=""),
        "points": _int(_g(data, "TotalPoints", "totalPoints")), "softcore": _int(_g(data, "TotalSoftcorePoints", "totalSoftcorePoints")),
        "true_points": _int(_g(data, "TotalTruePoints", "totalTruePoints")),
        "rank": _int(_g(data, "Rank", "rank")), "ranked": _int(_g(data, "TotalRanked", "totalRanked")),
        "pic": _g(data, "UserPic", "userPic", default=""), "status": _g(data, "Status", "status", default=""),
        "presence": _g(data, "RichPresenceMsg", "richPresenceMsg", default="") or "",
        "last_game": _g(last, "Title", "title", default=""), "last_console": _g(last, "ConsoleName", "consoleName", default=""),
        "recent_games": recent_games, "achievements": achievements,
    }


def fetch_progress(user, key, opener=None):
    """Every game the user has earned something in, newest first, plus totals."""
    games, offset, total = [], 0, None
    for _ in range(MAX_PAGES):
        data = _get_json("API_GetUserCompletionProgress.php", {"u": user, "y": key, "c": PAGE, "o": offset}, opener)
        rows = _g(data, "Results", "results", default=[]) or []
        total = _int(_g(data, "Total", "total"), len(rows))
        for r in rows:
            games.append({
                "id": _int(_g(r, "GameID", "gameId")), "title": _g(r, "Title", "title", default="?"),
                "console": _g(r, "ConsoleName", "consoleName", default=""), "icon": _g(r, "ImageIcon", "imageIcon", default=""),
                "max": _int(_g(r, "MaxPossible", "maxPossible")), "earned": _int(_g(r, "NumAwarded", "numAwarded")),
                "hardcore": _int(_g(r, "NumAwardedHardcore", "numAwardedHardcore")),
                "last": _g(r, "MostRecentAwardedDate", "mostRecentAwardedDate", default="") or "",
                "award": _g(r, "HighestAwardKind", "highestAwardKind", default="") or "",
            })
        offset += len(rows)
        if not rows or offset >= (total or 0):
            break
    games.sort(key=lambda g: g["last"], reverse=True)
    return games


def totals(games):
    """What the progress list adds up to."""
    t = {"games": 0, "earned": 0, "possible": 0, "mastered": 0, "completed": 0, "beaten": 0}
    for g in games:
        if g["earned"] <= 0 and not g["award"]:
            continue
        t["games"] += 1
        t["earned"] += g["earned"]
        t["possible"] += g["max"]
        kind = g["award"]
        if kind == "mastered":
            t["mastered"] += 1
        elif kind == "completed":
            t["completed"] += 1
        elif kind.startswith("beaten"):
            t["beaten"] += 1
    return t


def fetch_profile(user, key, opener=None):
    """The summary and the progress list of one user, as one dictionary. Raises RAError."""
    user, key = clean_user(user), clean_key(key)
    if not user:
        raise RAError("Type the RetroAchievements username (or paste the link to the profile).")
    if not key:
        raise RAError("Paste your RetroAchievements Web API key first (the button next to it shows where to find it).")
    profile = fetch_summary(user, key, opener)
    try:
        games = fetch_progress(user, key, opener)
    except RAError as e:
        if "Web API key" in str(e) or "too many" in str(e):
            raise
        games = []                                          # the profile alone is still worth showing
    profile["games"] = games
    profile["totals"] = totals(games)
    by_id = {g["id"]: g for g in games}
    for g in profile["recent_games"]:                       # the progress list knows how far each one is
        known = by_id.get(g["id"])
        if known:
            g["earned"], g["hardcore"] = known["earned"], known["hardcore"]
            g["total"] = g["total"] or known["max"]
            g["award"] = known["award"]
    profile["fetched"] = time.time()
    return profile


# ---------------------------------------------------------------- progress since the last visit
def snapshot(profile):
    t = profile.get("totals") or {}
    return {"t": int(profile.get("fetched") or time.time()), "points": profile["points"], "true_points": profile["true_points"],
            "earned": t.get("earned", 0), "mastered": t.get("mastered", 0), "games": t.get("games", 0)}


def changes_since(old, profile):
    """Words for what is new since `old` (a snapshot): '+85 points, +6 achievements'. Empty when nothing changed or
    there is nothing to compare with."""
    if not isinstance(old, dict):
        return ""
    now = snapshot(profile)
    parts = []
    for field, singular, plural in (("points", "point", "points"), ("earned", "achievement", "achievements"),
                                    ("mastered", "game mastered", "games mastered"), ("games", "new game", "new games")):
        diff = now[field] - _int(old.get(field))
        if diff > 0:
            parts.append(f"+{diff:,} {singular if diff == 1 else plural}")
    return ", ".join(parts)


def ago(seconds):
    """'3 minutes ago', '2 days ago'."""
    seconds = max(0, int(seconds))
    for size, unit in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= size:
            n = seconds // size
            return f"{n} {unit}{'' if n == 1 else 's'} ago"
    return "just now"


# ---------------------------------------------------------------- pictures
def image_path(rel):
    url = image_url(rel)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", url.replace(MEDIA, "").lstrip("/"))
    return IMAGE_FOLDER / name


def fetch_image(rel, opener=None):
    """Downloads one picture (avatar, game icon, badge) once and keeps it. Returns the file or None; never raises."""
    url = image_url(rel)
    if not url:
        return None
    dest = image_path(rel)
    if dest.is_file():
        return dest
    opener = opener or urllib.request.urlopen
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with opener(req, timeout=8) as resp:
            data = resp.read()
        if not data:
            return None
        IMAGE_FOLDER.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(dest)
        return dest
    except Exception:                                       # noqa: BLE001 - no picture is fine, the row just has none
        return None
