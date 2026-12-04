"""Mod manager: browse mods, download them and manage what is installed, for three games.

No window code. What it talks to:
  GameBanana   (Deadlock, Sonic Racing: CrossWorlds)  https://gamebanana.com/apiv11  - search, details, files
  Thunderstore (r2modman's games: Risk of Rain 2, Lethal Company, Valheim, ...)      - search, packages, dependencies

What is installed where (everything the manager puts in a game is written down in its own list, so it can be switched off
and taken out again without touching anything else):
  Deadlock       .vpk files go to  <Deadlock>/game/citadel/addons/  as pak01_dir.vpk, pak02_dir.vpk ...; the game only loads them
                 when game/citadel/gameinfo.gi has the line `Game citadel/addons` (added once, the original kept next to it).
                 A game update can put gameinfo.gi back: "Repair" adds the line again.
  CrossWorlds    .pak (.ucas, .utoc, .sig) files go to  <game>/.../Content/Paks/~mods/  (the usual place for Unreal Engine mods;
                 not checked against a real install, see the tool's note).
  r2modman       packages are unpacked into one of r2modman's own profiles with BepInEx's folder rules, and written into the
                 profile's mods.yml, so r2modman lists them as well.
`fetch` and `download` are module-level so tests can replace them; nothing here needs a network except those two.
"""
import base64
import json
import os
import re
import zlib
import shutil
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from html import unescape
from pathlib import Path

USER_AGENT = "ToolboxApp (https://github.com/johnkooper65-maker/Toolbox; mod manager)"
GB = "https://gamebanana.com/apiv11"
TS = "https://thunderstore.io"
DEADLOCK_GB, DEADLOCK_STEAM = 20948, 1422450
CROSSWORLDS_GB, CROSSWORLDS_STEAM = 21640, 2486820
GB_SORTS = (("Most downloaded", "Generic_MostDownloaded"), ("Most liked", "Generic_MostLiked"),
            ("Most viewed", "Generic_MostViewed"), ("Newest", "Generic_Newest"), ("Recently updated", "Generic_LatestModified"))
TS_SORTS = (("Most downloaded", "most-downloaded"), ("Top rated", "top-rated"), ("Newest", "newest"),
            ("Recently updated", "last-updated"))
PER_PAGE = 20
MAX_DOWNLOAD = 2 * 1024 ** 3
MOD_NOTE = {"deadlock": "Mods are .vpk files. The manager numbers them pak01_dir.vpk, pak02_dir.vpk... in the game's addons "
                        "folder and makes sure the game reads that folder.",
            "crossworlds": "Mods that are .pak files are placed in the game's Paks/~mods folder. If a mod does not show "
                           "up in the game, the Log button shows where its files were put. Mods with a mod.ini (Blue Star Manager "
                           "style) get an options window; the text changes in them are not applied yet."}


class ModError(Exception):
    """A problem with words a person can act on."""


# ================================================================== the network (replaceable in tests)
def default_fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json, */*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(64 * 1024 * 1024)
    except urllib.error.HTTPError as e:
        raise ModError(f"The site answered with an error ({e.code}). Try again in a moment.") from e
    except (urllib.error.URLError, OSError) as e:
        raise ModError("Could not reach the site. Check your internet connection.") from e


def default_download(url, dest, progress=None, stop=None):
    """Save a file; progress(done, total) is called now and then and stop() returning True cancels."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    try:
        with urllib.request.urlopen(req, timeout=30) as r, open(tmp, "wb") as out:
            total = int(r.headers.get("Content-Length") or 0)
            if total > MAX_DOWNLOAD:
                raise ModError("That file is too big to download here.")
            done = 0
            while True:
                if stop and stop():
                    raise ModError("Cancelled.")
                block = r.read(256 * 1024)
                if not block:
                    break
                out.write(block)
                done += len(block)
                if done > MAX_DOWNLOAD:
                    raise ModError("That file is too big to download here.")
                if progress:
                    progress(done, total)
            if total and done != total:                           # the connection dropped: a short file must never pass as the download
                raise ModError("The download was cut off before the end. Try again.")
        tmp.replace(dest)
    except ModError:
        raise
    except (urllib.error.URLError, OSError) as e:
        raise ModError("The download failed. Check your internet connection and try again.") from e
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    return dest


fetch = default_fetch
download = default_download


def get_json(url):
    try:
        return json.loads(fetch(url).decode("utf-8", "replace"))
    except ValueError:
        raise ModError("The site answered with something that is not a mod list.") from None


def html_to_text(html):
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>", "\n", html or "")
    s = re.sub(r"(?i)<li[^>]*>", "• ", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = unescape(s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def human_size(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def safe_name(s):
    return re.sub(r"[^A-Za-z0-9._ -]+", "_", str(s or "")).strip(" .") or "mod"


# ================================================================== GameBanana
def gb_browse(game_id, page=1, query="", sort="Generic_MostDownloaded"):
    """{"total": n, "items": [...]} - a page of mods of one game."""
    page = max(1, int(page))
    if query.strip():
        url = (f"{GB}/Util/Search/Results?_sModelName=Mod&_idGameRow={int(game_id)}&_sOrder=best_match"
               f"&_sSearchString={urllib.parse.quote(query.strip())}&_nPage={page}&_nPerpage={PER_PAGE}")
    else:
        url = (f"{GB}/Mod/Index?_nPerpage={PER_PAGE}&_nPage={page}&_aFilters%5BGeneric_Game%5D={int(game_id)}"
               f"&_sSort={urllib.parse.quote(sort)}")
    data = get_json(url)
    items = []
    for r in data.get("_aRecords") or []:
        if not isinstance(r, dict) or "_idRow" not in r:
            continue
        thumb = ""
        imgs = ((r.get("_aPreviewMedia") or {}).get("_aImages") or [])
        if imgs:
            im = imgs[0]
            thumb = f"{im.get('_sBaseUrl', '')}/{im.get('_sFile220') or im.get('_sFile100') or im.get('_sFile', '')}"
        items.append({"id": r["_idRow"], "name": str(r.get("_sName") or "?"), "author": str((r.get("_aSubmitter") or {}).get("_sName") or ""),
                      "likes": r.get("_nLikeCount") or 0, "views": r.get("_nViewCount") or 0,
                      "updated": r.get("_tsDateModified") or r.get("_tsDateAdded") or 0, "thumb": thumb,
                      "url": r.get("_sProfileUrl") or f"https://gamebanana.com/mods/{r['_idRow']}",
                      "category": str((r.get("_aRootCategory") or {}).get("_sName") or "")})
    total = int((data.get("_aMetadata") or {}).get("_nRecordCount") or len(items))
    return {"total": total, "items": items, "pages": max(1, -(-total // PER_PAGE))}


LL = "https://www.loverslab.com"


# ================================================================== the mod manager log (like viewer.log)
MM_LOG_LIMIT = 200_000


def mm_log_path():
    from toolbox_app.core import DATA_DIR
    return Path(DATA_DIR) / "modmanager.log"


def redact(text):
    """A text without anything private: sign-in keys, cookies, e-mail addresses and tokens."""
    text = re.sub(r"(csrfKey=)[^&\"'\s<>]+", r"\1(removed)", str(text))
    text = re.sub(r"((?:ips4_[A-Za-z_]+|session|token|auth|password|passwd|pass)['\"]?\s*[=:]\s*['\"]?)[^&\"'\s;<>]{4,}", r"\1(removed)", text, flags=re.I)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "(e-mail removed)", text)
    return text


def mm_log(text):
    """Write a line to modmanager.log (installs, updates, queue, failures, timings). Never raises, never logs private data."""
    try:
        path = mm_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.stat().st_size > MM_LOG_LIMIT:                # keep the newest half
            path.write_text(path.read_text(encoding="utf-8", errors="replace")[-MM_LOG_LIMIT // 2:], encoding="utf-8")
        with open(path, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + redact(text).rstrip() + "\n")
    except Exception:                                                           # noqa: BLE001 - a log must never be the problem
        pass


def mm_dump(name, html, limit=300_000):
    """Keep the raw text of a page that could not be understood (private parts removed), so it can be looked at afterwards.
    Returns the path, or None."""
    try:
        from toolbox_app.core import DATA_DIR
        path = Path(DATA_DIR) / ("modmanager." + safe_name(name))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(redact(html)[:limit], encoding="utf-8")
        return path
    except Exception:                                                           # noqa: BLE001
        return None


def ll_browse(query, page=1):
    """LoversLab files that match a search (18+). LoversLab only lets signed-in members download, so these are for browsing."""
    query = (query or "").strip()
    if not query:
        return {"total": 0, "items": [], "pages": 1}
    page = max(1, int(page))
    html = fetch(f"{LL}/search/?q={urllib.parse.quote(query)}&type=downloads_file&quick=1&page={page}").decode("utf-8", "replace")
    items, seen = [], set()
    for chunk in html.split("ipsStreamItem_title")[1:]:
        m = re.search(r"href=['\"](https://www\.loverslab\.com/files/file/(\d+)-[^'\"]*)['\"][^>]*>\s*([^<]+?)\s*</a>", chunk)
        if not m or m.group(2) in seen:
            continue
        seen.add(m.group(2))
        ver = re.search(r"Version ([^<]{1,30})<", chunk)
        dl = re.search(r"([\d,]+) downloads", chunk)
        snip = re.search(r"data-findTerm>\s*(.*?)\s*</div>", chunk, re.S)
        auth = re.search(r"title=\"Go to ([^\"]+?)'s profile\"", chunk)
        cat = re.search(r"/files/category/[^'\"]*['\"]>([^<]+)</a>", chunk)
        thumb = re.search(r"<img src='(https://static\.loverslab\.com/[^']+)'", chunk)
        items.append({"id": "ll" + m.group(2), "name": html_to_text(m.group(3)) or "?", "author": "LoversLab" + (f" / {html_to_text(auth.group(1))}" if auth else ""),
                      "likes": int(dl.group(1).replace(",", "")) if dl else "", "updated": 0, "thumb": thumb.group(1) if thumb else "",
                      "url": m.group(1), "category": html_to_text(cat.group(1)) if cat else "", "source": "loverslab",
                      "version": ver.group(1).strip() if ver else "", "description": html_to_text(snip.group(1))[:3000] if snip else ""})
    if not items:                                      # a listing in the other layout (file lists, the forums index)
        items = ll_listing_items(html)
    more = "rel=\"next\"" in html
    return {"total": len(items), "items": items, "pages": page + 1 if more else page}


def ll_listing_items(html):
    """LoversLab files from a page that lists them as rows (class ipsDataItem): the forums index, category and file lists."""
    items, seen = [], set()
    parts = (html or "").split("ipsDataItem_main")
    for before, chunk in zip(parts, parts[1:]):
        m = re.search(r"<a href=['\"](https://www\.loverslab\.com/files/file/(\d+)-[^'\"]*)['\"][^>]*class=['\"]ipsDataItem_title['\"][^>]*>\s*([^<]+?)\s*</a>", chunk)
        if not m or m.group(2) in seen:
            continue
        seen.add(m.group(2))
        auth = re.search(r"title=[\"']Go to ([^\"']+?)(?:&#0?39;|')s profile", chunk)
        dl = re.search(r"title='Downloads'[^>]*>.*?</i>\s*([\d,]+)", chunk, re.S)
        cat = re.search(r"/files/category/[^'\"]*['\"][^>]*>([^<]+)</a>", chunk)
        thumbs = re.findall(r"<img src='(https://static\.loverslab\.com/[^']+)'", before[-1500:])      # the picture sits in front of the row's text
        items.append({"id": "ll" + m.group(2), "name": html_to_text(m.group(3)) or "?",
                      "author": "LoversLab" + (f" / {html_to_text(auth.group(1))}" if auth else ""),
                      "likes": int(dl.group(1).replace(",", "")) if dl else "", "updated": 0, "thumb": thumbs[-1] if thumbs else "",
                      "url": m.group(1), "category": html_to_text(cat.group(1)) if cat else "", "source": "loverslab",
                      "version": "", "description": ""})
    return items


_GENERIC = {"the", "of", "and", "a", "an", "for", "game", "racing", "edition", "simulator", "online", "mod", "mods", "remastered"}


def game_words(name):
    """The words that make a game's name specific ("Sonic Racing: CrossWorlds" -> sonic, crossworlds)."""
    words = [w for w in re.findall(r"[a-z0-9]+", str(name).lower()) if w not in _GENERIC]
    return words or re.findall(r"[a-z0-9]+", str(name).lower())


def ll_relevant(item, game_name):
    """True when a LoversLab file is really about this game. LoversLab searches every game at once, so a search for
    "CrossWorlds outfit" also brings up Sims 4 outfits; those are dropped here. Needs every distinctive word of the game's name
    in the file's name, description or category."""
    words = game_words(game_name)
    if not words:
        return True
    text = _norm(" ".join(str(item.get(k) or "") for k in ("name", "description", "category")))
    return all(w in text for w in words)


def item_source(item, default):
    return item.get("source") or default


def _cats(item):
    return [c.strip().lower() for c in str(item.get("category") or "").split(",") if c.strip()]


def filter_items(items, source="", category="", default_source=""):
    """Keep the items of one source and/or one category ("" keeps everything)."""
    return [it for it in items if (not source or item_source(it, default_source) == source)
            and (not category or category.lower() in _cats(it))]


def categories_of(items):
    cats = {}
    for it in items:
        for c in str(it.get("category") or "").split(","):
            if c.strip():
                cats.setdefault(c.strip().lower(), c.strip())
    return sorted(cats.values(), key=str.lower)


def gb_details(mod_id):
    d = get_json(f"{GB}/Mod/{int(mod_id)}/ProfilePage")
    files = []
    for f in d.get("_aFiles") or []:
        if isinstance(f, dict) and f.get("_sDownloadUrl"):
            files.append({"id": f.get("_idRow"), "name": str(f.get("_sFile") or "file"), "size": int(f.get("_nFilesize") or 0),
                          "url": f["_sDownloadUrl"], "description": str(f.get("_sDescription") or ""),
                          "has_exe": bool(f.get("_bContainsExe"))})
    images = []
    for im in ((d.get("_aPreviewMedia") or {}).get("_aImages") or []):
        if isinstance(im, dict) and im.get("_sBaseUrl") and im.get("_sFile"):
            images.append(f"{im['_sBaseUrl']}/{im['_sFile']}")
    return {"id": d.get("_idRow", mod_id), "name": str(d.get("_sName") or "?"), "author": str((d.get("_aSubmitter") or {}).get("_sName") or ""),
            "version": str(d.get("_sVersion") or ""), "text": html_to_text(d.get("_sText") or d.get("_sDescription") or ""),
            "downloads": d.get("_nDownloadCount") or 0, "likes": d.get("_nLikeCount") or 0, "images": images[:8],
            "category": str((d.get("_aRootCategory") or {}).get("_sName") or ""), "updated": d.get("_tsDateUpdated") or 0,
            "url": d.get("_sProfileUrl") or f"https://gamebanana.com/mods/{mod_id}", "files": files}


# ================================================================== Thunderstore
def ts_communities():
    """[(identifier, name)] of every game Thunderstore has mods for."""
    out, url = [], f"{TS}/api/experimental/community/"
    for _ in range(10):
        data = get_json(url)
        out += [(c["identifier"], c.get("name") or c["identifier"]) for c in data.get("results") or [] if c.get("identifier")]
        url = (data.get("pagination") or {}).get("next_link")
        if not url:
            break
    return sorted(out, key=lambda c: c[1].lower())


def ts_browse(community, page=1, query="", ordering="most-downloaded"):
    url = (f"{TS}/api/cyberstorm/listing/{urllib.parse.quote(community)}/?page={max(1, int(page))}&ordering={ordering}"
           f"&deprecated=False&nsfw=False")
    if query.strip():
        url += "&q=" + urllib.parse.quote(query.strip())
    data = get_json(url)
    items = []
    for r in data.get("results") or []:
        if not isinstance(r, dict) or not r.get("name"):
            continue
        items.append({"id": f"{r.get('namespace')}/{r['name']}", "namespace": r.get("namespace") or "", "name": r["name"],
                      "author": r.get("namespace") or "", "description": str(r.get("description") or ""),
                      "downloads": r.get("download_count") or 0, "likes": r.get("rating_count") or 0,
                      "updated": r.get("last_updated") or "", "thumb": r.get("icon_url") or "",
                      "category": ", ".join(c.get("name", "") for c in r.get("categories") or []),
                      "size": r.get("size") or 0})
    total = int(data.get("count") or len(items))
    per = max(1, len(items)) if len(items) else PER_PAGE
    return {"total": total, "items": items, "pages": max(1, -(-total // max(per, 1))) if page == 1 else max(page, -(-total // max(per, 1)))}


def ts_package(namespace, name, version=None):
    """The package's latest version, or the exact `version` when it is given (and still there)."""
    base = f"{TS}/api/experimental/package/{urllib.parse.quote(namespace)}/{urllib.parse.quote(name)}/"
    if version:
        try:
            v = get_json(base + urllib.parse.quote(version) + "/")
            if isinstance(v, dict) and v.get("download_url"):
                return {"namespace": namespace, "name": name, "full_name": f"{namespace}-{name}",
                        "version": str(v.get("version_number") or version), "description": str(v.get("description") or ""),
                        "download_url": v["download_url"], "dependencies": list(v.get("dependencies") or []),
                        "icon": v.get("icon") or "", "website": v.get("website_url") or "", "downloads": 0}
        except ModError:
            pass                                   # that version is gone: the latest one is used
    d = get_json(base)
    latest = d.get("latest") or {}
    if not latest.get("download_url"):
        raise ModError(f"{namespace}-{name} has no download.")
    return {"namespace": namespace, "name": name, "full_name": f"{namespace}-{name}", "version": str(latest.get("version_number") or "0.0.0"),
            "description": str(latest.get("description") or ""), "download_url": latest["download_url"],
            "dependencies": list(latest.get("dependencies") or []), "icon": latest.get("icon") or "",
            "website": latest.get("website_url") or d.get("package_url") or "", "downloads": d.get("total_downloads") or 0}


def split_dep(dep):
    """'Owner-Name-1.2.3' -> (owner, name, version)."""
    m = re.match(r"^(.+?)-(.+)-(\d+\.\d+\.\d+)$", dep or "")
    if not m:
        raise ModError(f"Cannot read the dependency {dep!r}.")
    return m.group(1), m.group(2), m.group(3)


def ts_resolve(namespace, name, have=(), limit=60, version=None):
    """The packages to install for one mod: its dependencies first, the mod last. `have` = 'Owner-Name' already there.
    `version` pins the mod itself (its dependencies are always the latest versions)."""
    order, seen = [], set(have)

    def visit(ns, nm, depth=0):
        key = f"{ns}-{nm}"
        if key in seen or len(order) > limit:
            return
        seen.add(key)
        pkg = ts_package(ns, nm, version if depth == 0 else None)
        for dep in pkg["dependencies"]:
            try:
                o, n, _ = split_dep(dep)
            except ModError:
                continue
            visit(o, n, depth + 1)
        order.append(pkg)

    visit(namespace, name)
    return order


# ================================================================== which games exist, and which are on this PC
ECOSYSTEM_URL = f"{TS}/api/experimental/schema/dev/latest/"
SUPPORTED_LOADERS = ("bepinex", "lovely")


def loader_supported(loader):
    """Games whose Thunderstore packages the manager can install: BepInEx games and Lovely games (Balatro)."""
    return not (loader or "").strip() or loose_kind(loader) in ("bepinex", "lovely")


def parse_ecosystem(data):
    """Thunderstore's list of games -> [{"id","name","steam_ids","folder","steam_folder","loader"}] for the games r2modman
    handles. `folder` is the name r2modman gives the game's folder in its data directory."""
    out = []
    for gid, g in (data.get("games") or {}).items():
        if not isinstance(g, dict):
            continue
        entries = [e for e in g.get("r2modman") or [] if isinstance(e, dict)]
        if not entries:
            continue
        e = entries[0]
        ids = []
        for dist in list(e.get("distributions") or []) + list(g.get("distributions") or []):
            if isinstance(dist, dict) and dist.get("platform") == "steam" and str(dist.get("identifier", "")).isdigit():
                if dist["identifier"] not in ids:
                    ids.append(dist["identifier"])
        out.append({"id": g.get("label") or gid, "name": str((g.get("meta") or {}).get("displayName") or gid),
                    "steam_ids": ids, "folder": str(e.get("internalFolderName") or ""),
                    "steam_folder": str(e.get("steamFolderName") or ""), "loader": str(e.get("packageLoader") or "")})
    return sorted(out, key=lambda x: x["name"].lower())


def load_ecosystem(cache_file, max_age=7 * 86400):
    """The games list, from a copy kept on this computer (refreshed after a week, or kept when the site cannot be reached)."""
    cache = Path(cache_file)
    try:
        if cache.exists() and time.time() - cache.stat().st_mtime < max_age:
            games = parse_ecosystem(json.loads(cache.read_text(encoding="utf-8")))
            if games:
                return games
    except (OSError, ValueError):
        pass
    try:
        raw = fetch(ECOSYSTEM_URL, 60) if fetch is not default_fetch else default_fetch(ECOSYSTEM_URL, 60)
        data = json.loads(raw.decode("utf-8", "replace"))
        games = parse_ecosystem(data)
        if games:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"games": {g["id"]: {"label": g["id"], "meta": {"displayName": g["name"]},
                                                              "r2modman": [{"internalFolderName": g["folder"], "steamFolderName": g["steam_folder"],
                                                                            "packageLoader": g["loader"],
                                                                            "distributions": [{"platform": "steam", "identifier": i} for i in g["steam_ids"]]}]}
                                         for g in games}}), encoding="utf-8")
            return games
    except (ModError, ValueError, OSError):
        pass
    try:
        return parse_ecosystem(json.loads(cache.read_text(encoding="utf-8")))     # an old copy is better than none
    except (OSError, ValueError):
        raise ModError("The list of games could not be loaded. Check your internet connection.") from None


def steam_apps(roots=None):
    """{appid: install folder} of every Steam game installed in any library on this PC."""
    out = {}
    for root in roots if roots is not None else steam_roots():
        steamapps = Path(root) / "steamapps"
        try:
            manifests = list(steamapps.glob("appmanifest_*.acf"))
        except OSError:
            continue
        for mf in manifests:
            m = re.match(r"appmanifest_(\d+)\.acf$", mf.name)
            if not m:
                continue
            try:
                text = mf.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            d = re.search(r'"installdir"\s+"([^"]+)"', text)
            if d and (steamapps / "common" / d.group(1)).is_dir():
                out[m.group(1)] = steamapps / "common" / d.group(1)
    return out


def mark_installed(games, apps):
    """Adds "steam_path" (the game's folder, or None) and "on_pc" to every game of parse_ecosystem()."""
    for g in games:
        g["steam_path"] = next((apps[i] for i in g["steam_ids"] if i in apps), None)
        g["on_pc"] = g["steam_path"] is not None
    return games


# ================================================================== the game folders
def steam_roots():
    """Steam's library folders (the ones with a steamapps folder), found from the registry or the usual places."""
    bases = []
    try:
        import winreg
        for hive, sub, val in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                               (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(hive, sub) as k:
                    bases.append(Path(winreg.QueryValueEx(k, val)[0]))
            except OSError:
                continue
    except ImportError:
        pass
    for p in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam", "~/.steam/steam", "~/.local/share/Steam"):
        bases.append(Path(os.path.expanduser(p)))
    roots = []
    for b in bases:
        if (b / "steamapps").is_dir() and b not in roots:
            roots.append(b)
        vdf = b / "steamapps" / "libraryfolders.vdf"
        try:
            text = vdf.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in re.finditer(r'"path"\s+"([^"]+)"', text):
            p = Path(m.group(1).replace("\\\\", "\\"))
            if (p / "steamapps").is_dir() and p not in roots:
                roots.append(p)
    return roots


def find_steam_game(appid, roots=None):
    """The install folder of a Steam game (from its appmanifest), or None."""
    for root in roots if roots is not None else steam_roots():
        manifest = Path(root) / "steamapps" / f"appmanifest_{appid}.acf"
        try:
            text = manifest.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        m = re.search(r'"installdir"\s+"([^"]+)"', text)
        if m:
            d = Path(root) / "steamapps" / "common" / m.group(1)
            if d.is_dir():
                return d
    return None


# ================================================================== what the manager installed (its own list)
class Store:
    """The list of installed mods of one game, kept as JSON. [{"id","name","version","files":[relative paths],"enabled",...}]"""

    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()              # an install (worker thread) and the window both write the list
        self.mods = []
        self.extra = {}                            # other things kept in the file (the names the person removed from the found list)
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data.get("mods"), list):
                self.mods = [m for m in data["mods"] if isinstance(m, dict) and m.get("id") is not None]
            self.extra = {k: v for k, v in data.items() if k != "mods"}
        except (OSError, ValueError, AttributeError):
            pass

    def save(self):
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(json.dumps({**self.extra, "mods": self.mods}, indent=1), encoding="utf-8")
            tmp.replace(self.path)

    def get(self, mod_id):
        return next((m for m in self.mods if str(m["id"]) == str(mod_id)), None)

    def put(self, mod):
        with self.lock:
            old = self.get(mod["id"])
            if old:
                self.mods[self.mods.index(old)] = mod
            else:
                self.mods.append(mod)
            self.save()

    def drop(self, mod_id):
        with self.lock:
            self.mods = [m for m in self.mods if str(m["id"]) != str(mod_id)]
            self.save()


ARCHIVE_EXTS = (".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".tbz", ".tbz2", ".txz", ".lzma", ".zipx", ".cbz", ".cbr")


def is_archive(path):
    """True for a file the manager can unpack: judged by what is inside it first, then by its ending."""
    from toolbox_app import archive_engine
    try:
        if archive_engine.sniff(str(path)) is not None:
            return True
    except Exception:                             # noqa: BLE001 - unreadable: the ending decides
        pass
    return Path(path).suffix.lower() in ARCHIVE_EXTS


def _unpack_archive(archive, dest, cancel=None):
    from toolbox_app import archive_engine
    try:
        arc = archive_engine.open_archive(str(archive))
    except archive_engine.PasswordRequired as e:
        raise ModError("This archive is protected with a password. Unpack it yourself and import the folder instead.") from e
    except Exception as e:                        # noqa: BLE001 - every kind of broken archive
        why = str(e) if isinstance(e, archive_engine.ArchiveError) and str(e) else ""
        raise ModError("This file is not an archive the manager can open." + (f" ({why})" if why else "")) from e
    try:
        arc.extract(None, str(dest), cancel=cancel)
    except ModError:
        raise
    except archive_engine.PasswordRequired as e:
        raise ModError("This archive is protected with a password. Unpack it yourself and import the folder instead.") from e
    except Exception as e:                        # noqa: BLE001
        if cancel is not None and getattr(cancel, "is_set", lambda: False)():
            raise
        raise ModError("The download could not be unpacked. It may be damaged.") from e
    finally:
        close = getattr(arc, "close", None)
        if close:
            try:
                close()
            except Exception:                     # noqa: BLE001
                pass


def _put(src, dst):
    """Move a file of the install's own temp folder to its place: instant on one drive, copy and delete across drives."""
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(src, dst)
    except OSError:
        shutil.copy2(src, dst)
        try:
            os.unlink(src)
        except OSError:
            pass


def _move_tree(src, dst):
    """Every file under `src` moved into `dst` (the same folders, files of the same name are replaced)."""
    src, dst = Path(src), Path(dst)
    for dirpath, _dirs, names in os.walk(src):
        rel = Path(dirpath).relative_to(src)
        for n in names:
            _put(Path(dirpath) / n, dst / rel / n)


_NOT_ARCHIVE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".dds", ".tga", ".ico", ".lua", ".txt", ".json", ".toml", ".md", ".ini",
                     ".cfg", ".ogg", ".wav", ".mp3", ".flac", ".mp4", ".webm", ".mkv", ".ttf", ".otf", ".fnt", ".glsl", ".fs", ".vs", ".dll",
                     ".pdf", ".html", ".htm", ".xml", ".yml", ".yaml", ".csv", ".log", ".vpk", ".pak", ".ucas", ".utoc", ".sig", ".uasset",
                     ".uexp", ".ubulk", ".jar", ".pyc", ".py", ".cs", ".js", ".bat", ".lnk", ".url", ".rtf", ".nfo", ".atlas", ".psd", ".svg"}


def _plausible_archive(p):
    """Cheap test for the 'archive in an archive' check: the file ending rules out the usual mod files without opening them."""
    ext = Path(p).suffix.lower()
    if ext in ARCHIVE_EXTS:
        return True
    return ext not in _NOT_ARCHIVE_EXTS and is_archive(p)


def extract(src, dest, cancel=None, _depth=0, consume=False):
    """Put what a mod comes in into the (new, empty) folder `dest`: an archive (zip / rar / 7z / tar ...) is unpacked, a folder is
    copied, a single loose file (.vpk, .pak, .dll ...) is copied. An archive that holds nothing but more archives is unpacked
    again (two levels at most)."""
    src, dest = Path(src), Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    try:
        if src.is_dir():
            if consume:                                           # a folder the manager made itself: its files are moved, not copied
                _move_tree(src, dest)
            else:
                shutil.copytree(src, dest, dirs_exist_ok=True)
            return
    except OSError as e:
        raise ModError("That folder could not be read.") from e
    if not src.is_file():
        raise ModError("That file or folder was not found.")
    if not is_archive(src):
        try:
            shutil.copy2(src, dest / src.name)
        except OSError as e:
            raise ModError("That file could not be read.") from e
        return
    _unpack_archive(src, dest, cancel)
    while _depth < 2:
        found = [p for p in dest.rglob("*") if p.is_file()]
        inner = [p for p in found if _plausible_archive(p)]
        # An archive inside the archive is the real download when everything else next to it is only a readme, a picture ...
        # (LoversLab mods often come as "Mod.zip + Instructions.txt + preview.jpg"). An archive among real mod files is part of
        # the mod and stays as it is.
        if not inner or any(p not in inner and not is_doc_file(p) for p in found):
            break
        several = {a.parent: 0 for a in inner}
        for a in inner:
            several[a.parent] += 1
        for a in inner:
            target = a.parent if several[a.parent] == 1 else a.parent / safe_name(a.stem)    # two archives side by side: each in its own folder
            _unpack_archive(a, target, cancel)
            try:
                a.unlink()
            except OSError:
                pass
        _depth += 1


def pick_files(files, choice):
    """The file dicts a person picked: `choice` is one index or a list of indexes (-1 / out of range = the first file)."""
    idx = choice if isinstance(choice, (list, tuple)) else [choice]
    out = []
    for i in idx:
        f = files[i if isinstance(i, int) and 0 <= i < len(files) else 0]
        if f not in out:
            out.append(f)
    return out


def scaled_progress(progress, index, count):
    """progress(done, total) for the `index`-th of `count` downloads, so the bar runs once over all of them."""
    if progress is None or count <= 1:
        return progress

    def part(done, total):
        if total:
            progress(index * 100 + min(100, done * 100 // total), count * 100)
    return part


def parallel_progress(progress, count):
    """One progress(done, total) for each of `count` downloads that run at the same time: the bar shows their average."""
    if progress is None or count < 1:
        return [None] * max(count, 0)
    lock = threading.Lock()
    pct = [0] * count

    def make(i):
        def part(done, total):
            if not total:
                return
            with lock:
                pct[i] = min(100, done * 100 // total)
                avg = sum(pct) // count
            progress(avg, 100)
        return part
    return [make(i) for i in range(count)]


def run_parallel(tasks, workers=3):
    """Run the functions `workers` at a time and return their results in order. The first error is raised once the running ones
    are done (the ones that had not started are dropped)."""
    tasks = list(tasks)
    if len(tasks) <= 1:
        return [t() for t in tasks]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=max(1, min(workers, len(tasks)))) as pool:
        futures = [pool.submit(t) for t in tasks]
        out, err = [], None
        for f in futures:
            try:
                out.append(f.result())
            except BaseException as e:                             # noqa: BLE001 - re-raised below
                if err is None:
                    err = e
                    for g in futures:
                        g.cancel()
        if err is not None:
            raise err
        return out


def merge_extract(paths, dest, separate=False, cancel=None):
    """Unpack several downloads that belong to ONE mod into the folder `dest`. Each is unpacked on its own first (so an archive in an
    archive is handled for each), then put together: into the same folders (the files of the later ones are added to the folders
    of the earlier ones), or, with `separate`, each in a folder named after its file (when files of the same name could clash,
    like several pak01_dir.vpk). Returns dest."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for p in paths:
        p = Path(p)
        part = Path(tempfile.mkdtemp(prefix="modmgr_part_", dir=dest.parent))      # next to dest: the files are moved over, not copied
        try:
            extract(p, part, cancel)
            target = dest / safe_name(p.stem) if separate else dest
            _move_tree(part, target)
        except OSError as e:
            raise ModError("The files could not be put together.") from e
        finally:
            shutil.rmtree(part, ignore_errors=True)
    return dest


DOC_EXTS = {".txt", ".md", ".rtf", ".pdf", ".url", ".html", ".htm", ".nfo", ".lnk", ".doc", ".docx", ".odt", ".png", ".jpg", ".jpeg",
            ".gif", ".webp", ".bmp", ".ico"}
DOC_NAMES = {"readme", "license", "licence", "changelog", "credits", "notes", "instructions", "install", "manifest.json"}      # names without an ending


def is_doc_file(path):
    """A readme, a picture, a link ... : what comes in a download next to the mod but is not the mod."""
    p = Path(path)
    return p.suffix.lower() in DOC_EXTS or p.name.lower() in DOC_NAMES      # (install.lua is a mod file; a file called "install" is not)


def _files_with(root, suffixes):
    out = []
    for dirpath, _dirs, names in os.walk(root):
        for n in names:
            if n.lower().endswith(suffixes):
                out.append(Path(dirpath) / n)
    return sorted(out)


def _off(path):
    return path.with_name(path.name + ".disabled")


# ---- settings files of a mod (edited in the Toolbox itself)
CONFIG_EXTS = {".ini", ".cfg", ".conf", ".config", ".json", ".toml", ".yaml", ".yml", ".xml", ".properties"}
CONFIG_TXT_WORDS = ("config", "setting", "option", "preference")          # a .txt is a settings file only when its name says so
CONFIG_MAX = 1_000_000


def is_config_file(path):
    """A settings file of a mod: .ini / .cfg / .json ... (and a .txt called config / settings ...); never a readme or a disabled file."""
    p = Path(path)
    n = p.name.lower()
    if n in DOC_NAMES or n.endswith(".disabled") or n.startswith("."):
        return False
    ext = p.suffix.lower()
    return ext in CONFIG_EXTS or (ext == ".txt" and any(w in n for w in CONFIG_TXT_WORDS))


def _config_of(name, stem):
    """True when a settings file called `name` belongs to the pak files called `stem` (same name, or the name plus _config / .settings ...)."""
    n, st = Path(name).stem.lower(), stem.lower()
    return bool(st) and (n == st or (n.startswith(st) and n[len(st)] in "_.- "))


def read_config_text(path):
    """(text, how) of a settings file. `how` keeps what is needed to write it back the same way (byte order mark, encoding, line ends)."""
    p = Path(path)
    try:
        if p.stat().st_size > CONFIG_MAX:
            raise ModError("This file is too big to edit here. Open it in a text editor instead.")
        raw = p.read_bytes()
    except OSError as e:
        raise ModError("The settings file could not be read.") from e
    how = {"bom": False, "enc": "utf-8", "crlf": False}
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        how["enc"] = "utf-16"
        try:
            text = raw.decode("utf-16")
        except UnicodeDecodeError as e:
            raise ModError("This is not a text file.") from e
    else:
        if raw.startswith(b"\xef\xbb\xbf"):
            how["bom"], raw = True, raw[3:]
        if b"\x00" in raw[:4096]:
            raise ModError("This is not a text file, so it cannot be edited here.")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            how["enc"] = "latin-1"                                  # (an older file in the PC's own code page: every byte reads, and writes back the same)
            text = raw.decode("latin-1")
    how["crlf"] = text.count("\r\n") * 2 > text.count("\n") > 0
    return text.replace("\r\n", "\n"), how


def write_config_text(path, text, how):
    """Write a settings file back the way it was read (same encoding, byte order mark and line ends). Done through a temp file, so a failed write leaves the file as it was."""
    p = Path(path)
    data = text.replace("\r\n", "\n")
    if how.get("crlf"):
        data = data.replace("\n", "\r\n")
    try:
        raw = data.encode(how.get("enc", "utf-8"))
    except UnicodeEncodeError as e:
        raise ModError("The text has a character this file's encoding cannot hold.") from e
    if how.get("bom") and how.get("enc", "utf-8") == "utf-8":
        raw = b"\xef\xbb\xbf" + raw
    tmp = p.with_name(".toolbox-tmp-" + p.name)
    try:
        tmp.write_bytes(raw)
        os.replace(tmp, p)
    except OSError as e:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise ModError("The file could not be saved. Close the game and try again.") from e


def _keep_old_version(mgr, mod_id):
    """Before a mod that is installed is replaced (an update, or the same mod installed again): its files are kept for a rollback."""
    if mgr.store.get(mod_id):
        from toolbox_app import modmgr_extras
        modmgr_extras.backup_mod(mgr, mod_id, "before an update")


# ================================================================== Deadlock

# ---- the names of mods that Deadlock Mod Manager (the official one) put in the addons folder. It keeps them in its own files
# (a .dmm.json next to the .vpk files, and a state file in its app-data folder). Their layout is not documented well, so they are
# read loosely: any object that lists .vpk files and has a name is taken, and a name kept apart under the same id is joined to it.
_NAME_KEYS = ("name", "title", "modname", "mod_name", "displayname", "display_name", "remotename", "_sname")
_ID_KEYS = ("remoteid", "remote_id", "modid", "mod_id", "submissionid", "id", "gamebananaid", "providerid", "provider_id")
_SKIP_LIST_KEYS = ("original", "disabled", "parked", "backup")
_GENERIC_KEYS = ("mods", "localmods", "local_mods", "profiles", "state", "data", "files", "entries", "manifest", "items", "installed", "library")


def _vpk_base(text):
    """'dir\\pak03_dir.vpk(.disabled)' -> 'pak03_dir.vpk'; anything else -> None."""
    if not isinstance(text, str):
        return None
    m = PAK_RE.match(text.replace("\\", "/").rsplit("/", 1)[-1].strip())
    return f"pak{m.group(1)}_dir.vpk" if m else None


def _clean_mod_name(value):
    if not isinstance(value, str):
        return ""
    v = re.sub(r"\s+", " ", value).strip()
    if not v or len(v) > 200 or v.lower().endswith((".vpk", ".disabled", ".zip", ".7z", ".rar")):
        return ""
    return v


def read_manager_names(documents):
    """From parsed JSON documents (in order of trust) -> {pakNN_dir.vpk: (mod name, group number)}. Files that one mod owns share the
    group number. A file named by two documents keeps the first name. Never raises."""
    entries, id_names = [], {}

    def walk(node, parent_key, depth):
        if depth > 14:
            return
        if isinstance(node, dict):
            low = {str(k).lower(): v for k, v in node.items()}
            name = next((c for c in (_clean_mod_name(low.get(k)) for k in _NAME_KEYS) if c), "")
            ids = {str(low[k]) for k in _ID_KEYS if isinstance(low.get(k), (str, int)) and not isinstance(low.get(k), bool) and str(low[k])}
            if isinstance(parent_key, str) and parent_key and parent_key.lower() not in _GENERIC_KEYS:
                ids.add(parent_key)
            files = []
            for k, v in node.items():
                if any(w in str(k).lower() for w in _SKIP_LIST_KEYS):
                    continue
                if isinstance(v, list):
                    files += [b for b in (_vpk_base(x) for x in v) if b]
                elif isinstance(v, dict) and v and all(_vpk_base(x) for x in v):      # {"pak01_dir.vpk": {...}}
                    files += [_vpk_base(x) for x in v]
            if name:
                for i in ids:
                    id_names.setdefault(i, name)
            if files:
                entries.append({"files": files, "name": name, "ids": ids})
            for k, v in node.items():
                if isinstance(v, str) and len(v) > 2 and v[0] in "{[" and v[-1] in "}]":      # (a stored value that is JSON text itself)
                    try:
                        v = json.loads(v)
                    except ValueError:
                        continue
                if isinstance(v, (dict, list)):
                    walk(v, k if isinstance(k, str) else None, depth + 1)
        elif isinstance(node, list):
            for v in node:
                if isinstance(v, (dict, list)):
                    walk(v, None, depth + 1)

    found = []
    for doc in documents:
        try:
            walk(doc, None, 0)
        except RecursionError:
            continue
        found.append(list(entries))
        entries.clear()
    out, gid = {}, 0
    for doc_entries in found:                                  # (a name kept in one document can belong to a file list in another)
        for e in doc_entries:
            name = e["name"] or next((id_names[i] for i in sorted(e["ids"]) if i in id_names), "")
            if not name:
                continue
            gid += 1
            for f in e["files"]:
                out.setdefault(f, (name, gid))
    return out


def _json_documents(paths, limit=12, max_bytes=24 << 20):
    docs = []
    for p in paths:
        if len(docs) >= limit:
            break
        try:
            if p.is_file() and p.stat().st_size <= max_bytes:
                docs.append(json.loads(p.read_text(encoding="utf-8-sig", errors="replace")))
        except (OSError, ValueError):
            continue
    return docs


def manager_data_dirs():
    """Folders where Deadlock Mod Manager keeps its own data (Windows app data, or the Linux user folders)."""
    roots = []
    for var in ("APPDATA", "LOCALAPPDATA"):
        if os.environ.get(var):
            roots.append(Path(os.environ[var]))
    home = Path(os.path.expanduser("~"))
    roots += [home / ".local" / "share", home / ".config"]
    out = []
    for r in roots:
        try:
            for d in r.iterdir():
                n = d.name.lower().replace("_", "-")
                if d.is_dir() and ("deadlock" in n and "mod" in n and "manager" in n or "stormix" in n):
                    out.append(d)
        except OSError:
            continue
    return out

GAMEINFO_LINE = "Game\t\t\t\tcitadel/addons"
_ADDONS_RE = re.compile(r"^\s*Game\s+citadel/addons\s*$", re.I | re.M)
_CORE_RE = re.compile(r"^([ \t]*)Game[ \t]+citadel[ \t]*\r?$", re.I | re.M)
PAK_RE = re.compile(r"^pak(\d\d)_dir\.vpk(\.disabled)?$", re.I)


class Deadlock:
    key = "deadlock"

    def __init__(self, game_dir, store_path):
        self.root = Path(game_dir)
        self.store = Store(store_path)

    @property
    def addons(self):
        return self.root / "game" / "citadel" / "addons"

    @property
    def gameinfo(self):
        return self.root / "game" / "citadel" / "gameinfo.gi"

    def valid(self):
        return self.gameinfo.is_file()

    def patched(self):
        try:
            return bool(_ADDONS_RE.search(self.gameinfo.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            return False

    def patch_gameinfo(self):
        """Add `Game citadel/addons` to gameinfo.gi (once; the original is kept as gameinfo.gi.toolbox-backup)."""
        gi = self.gameinfo
        try:
            text = gi.read_bytes().decode("utf-8")
        except (OSError, UnicodeError) as e:
            raise ModError("Deadlock's gameinfo.gi could not be read. Is the game folder right?") from e
        if _ADDONS_RE.search(text):
            return False
        m = _CORE_RE.search(text)
        if not m:
            raise ModError("Deadlock's gameinfo.gi looks different from what the manager knows, so it was left alone.")
        backup = gi.with_name(gi.name + ".toolbox-backup")
        try:
            if not backup.exists():
                shutil.copy2(gi, backup)
            nl = "\r\n" if "\r\n" in text else "\n"
            new = text[:m.start()] + m.group(1) + GAMEINFO_LINE.replace("\n", nl) + nl + text[m.start():]
            gi.write_bytes(new.encode("utf-8"))
        except OSError as e:
            raise ModError("gameinfo.gi could not be changed (is Deadlock running? close it and try again).") from e
        return True

    def free_slots(self):
        used = set()
        try:
            for p in self.addons.iterdir():
                m = PAK_RE.match(p.name)
                if m:
                    used.add(int(m.group(1)))
        except OSError:
            pass
        return [n for n in range(1, 100) if n not in used]

    def install(self, mod_id, name, archive, version="", url="", extra=None, consume=False):
        """Put the .vpk files of a downloaded mod in the game. Returns the list entry."""
        if not self.valid():
            raise ModError("This is not Deadlock's folder (game/citadel/gameinfo.gi is missing).")
        tmp = Path(tempfile.mkdtemp(prefix="modmgr_"))
        try:
            extract(archive, tmp, consume=consume)
            vpks = _files_with(tmp, (".vpk",))
            if not vpks:
                raise ModError("This mod has no .vpk file in it, so it is not a Deadlock add-on the manager can install.")
            from toolbox_app import modmgr_extras
            modmgr_extras.recover_order(self)              # (a load-order change that was cut short is finished first: it owns slots)
            slots = self.free_slots()
            if len(slots) < len(vpks):
                raise ModError("The addons folder is full (99 mods).")
            self.addons.mkdir(parents=True, exist_ok=True)
            _keep_old_version(self, mod_id)
            self.remove(mod_id, quiet=True)
            slots = self.free_slots()
            files = []
            for src, n in zip(vpks, slots):
                dst = self.addons / f"pak{n:02d}_dir.vpk"
                _put(src, dst)
                files.append(dst.name)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        patched = self.patch_gameinfo()
        entry = {"id": str(mod_id), "name": name, "version": version, "url": url, "files": files, "enabled": True,
                 "installed": int(time.time())}
        entry.update(extra or {})
        self.store.put(entry)
        entry["patched_now"] = patched
        return entry

    def backup_files(self, mod_id):
        """[(area, path relative to the game folder, Path)] of the files of one mod that exist now (switched on or off)."""
        out = []
        for f in (self.store.get(mod_id) or {}).get("files", []):
            for p in (self.addons / f, _off(self.addons / f)):
                if p.exists():
                    out.append(("root", p.relative_to(self.root).as_posix(), p))
        return out

    def scan_folder(self):
        """(the folder the manager owns, the names in it that belong to mods in the list)"""
        owned = {str(f).replace("\\", "/") for m in self.store.mods for f in m.get("files", [])}
        return self.addons, owned

    def official_names(self):
        """{pakNN_dir.vpk: (mod name, group)} for mods that the official Deadlock Mod Manager installed: read from its .dmm.json files
        in the addons folder first, then from its own data folder. {} when nothing could be read."""
        try:
            paths = []
            try:
                for f in sorted(os.listdir(self.addons)):                 # (only the main folder: other profile folders hold other files)
                    if f.lower().endswith(".json") and "dmm" in f.lower() and "conflict" not in f.lower():
                        paths.append(self.addons / f)
            except OSError:
                pass
            data = []
            for d in manager_data_dirs():
                try:
                    data += sorted(d.glob("*.json")) + sorted(d.glob("*/*.json"))
                except OSError:
                    continue
            names = read_manager_names(_json_documents(paths) + _json_documents(data))      # (one reading: a name may sit in another file)
            return names
        except Exception as e:                                           # (a name is a nicety: never let it stop the list)
            mm_log(f"official manager names: {e}")
            return {}

    def adopt_existing(self):
        """Mods already in the addons folder that this manager did not put there (copied by hand, or by another tool) are added to
        the list, so they can be switched off and removed here. Mods that Deadlock Mod Manager installed come with its names.
        Returns how many were added."""
        if not self.valid() or not self.addons.is_dir():
            return 0
        from toolbox_app import modmgr_extras
        try:
            modmgr_extras.recover_order(self)
        except ModError as e:
            mm_log(f"load order: {e}")
        known = {f for m in self.store.mods for f in m.get("files", [])}
        found = {}
        try:
            names = sorted(os.listdir(self.addons))
        except OSError:
            return 0
        for n in names:
            m = PAK_RE.match(n)
            if not m:
                continue
            base = f"pak{m.group(1)}_dir.vpk"
            if base in known:
                continue
            found[base] = found.get(base, False) or not m.group(2)
        labels = self.official_names() if (found or any(m.get("source") == "found" for m in self.store.mods)) else {}
        renamed = False
        for m in self.store.mods:                                          # (added earlier without a name: give it one now)
            if m.get("source") == "found" and str(m.get("name", "")).endswith("(already installed)"):
                lab = [labels[f] for f in m.get("files", []) if f in labels]
                if lab and len(lab) == len(m.get("files", [])) and len({g for _, g in lab}) == 1:
                    m["name"] = lab[0][0]
                    renamed = True
        groups, order = {}, []
        for base in found:
            key = labels[base][1] if base in labels else ("file", base)
            if key not in groups:
                groups[key] = []
                order.append(key)
            groups[key].append(base)
        for key in order:
            files = groups[key]
            try:
                when = max(int((self.addons / f).stat().st_mtime) if (self.addons / f).exists() else int(time.time()) for f in files)
            except OSError:
                when = int(time.time())
            name = labels[files[0]][0] if files[0] in labels else f"{files[0]} (already installed)"
            self.store.mods.append({"id": f"found-{files[0]}", "name": name, "version": "", "url": "", "files": files,
                                    "enabled": any(found[f] for f in files), "source": "found", "installed": when})
        if found or renamed:
            self.store.save()
        return len(order)

    def installed(self):
        out = []
        for m in self.store.mods:
            present = [f for f in m.get("files", []) if (self.addons / f).exists() or _off(self.addons / f).exists()]
            m = dict(m)
            m["enabled"] = any((self.addons / f).exists() for f in present)
            m["missing"] = not present
            out.append(m)
        return out

    def set_enabled(self, mod_id, on):
        m = self.store.get(mod_id)
        if not m:
            raise ModError("That mod is not in the list.")
        for f in m.get("files", []):
            p = self.addons / f
            try:
                if on and _off(p).exists() and not p.exists():
                    _off(p).rename(p)
                elif not on and p.exists():
                    p.rename(_off(p))
            except OSError as e:
                raise ModError("The file could not be renamed. Close Deadlock and try again.") from e
        m["enabled"] = bool(on)
        self.store.save()

    def remove(self, mod_id, quiet=False):
        m = self.store.get(mod_id)
        if not m:
            if quiet:
                return
            raise ModError("That mod is not in the list.")
        for f in m.get("files", []):
            for p in (self.addons / f, _off(self.addons / f)):
                try:
                    p.unlink()
                except FileNotFoundError:
                    pass
                except OSError as e:
                    raise ModError("A file of this mod could not be deleted. Close Deadlock and try again.") from e
        self.store.drop(mod_id)


# ================================================================== Sonic Racing: CrossWorlds
# ---- Blue Star Manager style mods for CrossWorlds: a mod.ini with options the person picks (colour, character ...)
BS_EXTS = (".pak", ".ucas", ".utoc", ".sig")


def parse_mod_ini(text):
    """Read a Blue Star mod.ini. Returns {"main": {name, author, version, description, type}, "groups": [{"name", "type"
    ("SelectOne"/"SelectMultiple"), "description", "options"}], "files": [(path, "Group.Option")]}. Never raises: what cannot be
    read is left out."""
    main, groups, files, cur, sect = {}, [], [], None, ""
    for raw in str(text or "").lstrip("\ufeff").splitlines():
        line = raw.strip()
        if not line or line[0] in ";#":
            continue
        if line.startswith("[") and line.endswith("]"):
            sect = line[1:-1].strip()
            cur = None
            if sect.lower().startswith("config:") and sect[7:].strip():
                cur = {"name": sect[7:].strip(), "type": "SelectOne", "description": "", "options": []}
                groups.append(cur)
            continue
        if "=" not in line:
            continue
        key, val = (x.strip() for x in line.split("=", 1))
        low = sect.lower()
        if low == "main":
            main[key.lower()] = val
        elif cur is not None:
            k = key.lower()
            if k == "type":
                cur["type"] = "SelectMultiple" if val.lower().replace(" ", "") == "selectmultiple" else "SelectOne"
            elif k == "description":
                cur["description"] = val
            elif k == "options":
                for o in val.split(","):
                    o = o.strip()
                    if o and o not in cur["options"]:
                        cur["options"].append(o)
        elif low == "files" and key:
            files.append((key.replace("\\", "/").strip("/"), val))
    return {"main": main, "groups": groups, "files": files}


def _ini_text(path):
    raw = Path(path).read_bytes()[:CONFIG_MAX]
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def find_mod_ini(root):
    """The mod.ini nearest the top of an extracted mod, or None."""
    found = [p for p in _files_with(root, (".ini",)) if p.name.lower() == "mod.ini"]
    return min(found, key=lambda p: len(p.relative_to(root).parts)) if found else None


def bs_resolve(info, value):
    """[(group, option)] a [Files] value points at ("Character.Classic"; several can be given with commas). Unknown ones are skipped."""
    out = []
    for part in str(value).split(","):
        part = part.strip()
        for g in info["groups"]:
            pre = g["name"] + "."
            if part.lower().startswith(pre.lower()):
                opt = next((o for o in g["options"] if o.lower() == part[len(pre):].strip().lower()), None)
                if opt:
                    out.append((g["name"], opt))
                break
    return out


def bs_default_selection(groups, usable):
    """What is picked at the start: the first option of every pick-one group (that has files), nothing in pick-several groups."""
    sel = {}
    for g in groups:
        if g["type"] == "SelectOne":
            first = next((o for o in g["options"] if (g["name"], o) in usable), None)
            if first:
                sel[g["name"]] = [first]
    return sel


def bs_clean_selection(groups, selection):
    """A selection with only real groups/options, one option for a pick-one group."""
    out = {}
    for g in groups:
        want = [o for o in (selection or {}).get(g["name"], []) if o in g["options"]]
        if g["type"] == "SelectOne":
            want = want[:1]
        if want:
            out[g["name"]] = want
    return out


class CrossWorlds:
    key = "crossworlds"
    PAK_SUFFIXES = (".pak", ".ucas", ".utoc", ".sig")

    def __init__(self, game_dir, store_path):
        self.root = Path(game_dir)
        self.store = Store(store_path)

    _paks = None

    def paks_dir(self):
        """<game>/.../Content/Paks, found by looking for the folder of the game's own .pak files."""
        if self._paks is not None and self._paks.is_dir():
            return self._paks
        best = None
        for dirpath, dirs, names in os.walk(self.root):
            depth = len(Path(dirpath).relative_to(self.root).parts)
            if depth > 6:
                dirs[:] = []
                continue
            if Path(dirpath).name.lower() == "paks" and Path(dirpath).parent.name.lower() == "content":
                best = Path(dirpath)
                break
        self._paks = best
        return best

    def valid(self):
        return self.paks_dir() is not None

    @property
    def mods_dir(self):
        p = self.paks_dir()
        return (p / "~mods") if p else None

    def install(self, mod_id, name, archive, version="", url="", extra=None, consume=False):
        base = self.paks_dir()
        if base is None:
            raise ModError("This is not the CrossWorlds folder (no Content/Paks folder was found in it).")
        tmp = Path(tempfile.mkdtemp(prefix="modmgr_"))
        try:
            extract(archive, tmp, consume=consume)
            ini = find_mod_ini(tmp)
            if ini is not None:
                return self._install_bluestar(mod_id, name, tmp, ini, version, url, extra)
            files = _files_with(tmp, self.PAK_SUFFIXES)
            if not any(f.suffix.lower() == ".pak" for f in files):
                raise ModError("This mod has no .pak file in it, so the manager does not know where it goes.")
            self._check_free(mod_id, [f.name for f in files])
            cfgs = [f for f in _files_with(tmp, tuple(CONFIG_EXTS) + (".txt",)) if is_config_file(f) and f.stat().st_size <= CONFIG_MAX]
            old = self.store.get(mod_id) or {}
            kept = set(old.get("configs", []))                          # (an update keeps the settings the person made)
            _keep_old_version(self, mod_id)
            self.remove(mod_id, quiet=True, keep_config=True)
            dest = base / "~mods"
            dest.mkdir(exist_ok=True)
            names, got, skipped = [], [], []
            for f in files:
                target = dest / f.name
                if target.exists() and not any(target.name in m.get("files", []) for m in self.store.mods):
                    raise ModError(f"A file called {f.name} is already in ~mods and is not from this manager.")
                _put(f, target)
                names.append(f.name)
            for f in cfgs:
                target = dest / f.name
                if f.name in got:
                    continue
                if target.exists():
                    if f.name in kept:                                  # the person's own settings stay; the new default is kept for "Restore original"
                        got.append(f.name)
                        self._keep_original(mod_id, f.name, f)
                    else:
                        skipped.append(f.name)
                    continue
                _put(f, target)
                got.append(f.name)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        entry = {"id": str(mod_id), "name": name, "version": version, "url": url, "files": names, "enabled": True,
                 "installed": int(time.time())}
        if got:
            entry["configs"] = got
        if skipped:
            entry["note"] = "Not copied (a file with that name is already in ~mods): " + ", ".join(skipped) + "."
        entry.update(extra or {})
        self.store.put(entry)
        return entry

    def backup_files(self, mod_id):
        """[(area, path, Path)] of everything of one mod that exists now: its files and settings in ~mods (switched on or off) and
        the parts of its options that are switched off (kept next to the manager's data)."""
        m = self.store.get(mod_id) or {}
        d = self.mods_dir
        out = []
        if d is not None:
            for f in list(m.get("files", [])) + list(m.get("configs", [])):
                for p in (d / f, _off(d / f)):
                    if p.exists():
                        out.append(("root", p.relative_to(self.root).as_posix(), p))
        stash = self._stash(mod_id)
        if stash.is_dir():
            for dirpath, _dirs, names in os.walk(stash):
                for n in names:
                    p = Path(dirpath) / n
                    out.append(("stash", p.relative_to(stash).as_posix(), p))
        return out

    def scan_folder(self):
        """(~mods, the names in it that belong to mods in the list: files and settings)"""
        owned = set()
        for m in self.store.mods:
            owned |= {str(f).replace("\\", "/") for f in list(m.get("files", [])) + list(m.get("configs", []))}
        return self.mods_dir, owned

    # ---- who owns a file name in ~mods (two mods cannot use the same file)
    def owner_of(self, rel, skip_id=None):
        """The installed mod (from this list) that has the file `rel` below ~mods, or None."""
        low = str(rel).replace("\\", "/").lower()
        for m in self.store.mods:
            if skip_id is not None and str(m.get("id")) == str(skip_id):
                continue
            if any(str(f).replace("\\", "/").lower() == low for f in m.get("files", [])):
                return m
        return None

    def _check_free(self, mod_id, rels):
        """Refuse before anything is changed when a file of the new mod is already used by another mod, or by a file that is
        not from this manager."""
        d = self.mods_dir
        for rel in rels:
            other = self.owner_of(rel, skip_id=mod_id)
            if other is not None:
                raise ModError(f"The file {rel} is already used by the mod \"{other.get('name', other.get('id'))}\". Two mods cannot "
                               "use the same file: remove or turn off that mod first.")
            if d is not None and ((d / rel).exists() or _off(d / rel).exists()) and self.owner_of(rel) is None:
                raise ModError(f"A file called {rel} is already in ~mods and is not from this manager.")

    def conflicts(self):
        """{mod id: [names of the other mods it shares a file name with]} for the installed list (empty when all is well)."""
        by_file = {}
        for m in self.store.mods:
            for f in m.get("files", []):
                by_file.setdefault(str(f).replace("\\", "/").lower(), []).append(m)
        out = {}
        for mods in by_file.values():
            if len(mods) > 1:
                for m in mods:
                    names = out.setdefault(str(m["id"]), [])
                    for o in mods:
                        n = str(o.get("name") or o.get("id"))
                        if o is not m and n not in names:
                            names.append(n)
        return out

    # ---- mods with a mod.ini (options)
    def _stash(self, mod_id):
        """Where the parts of a mod that are switched off are kept (moved, not copied: no space is used twice)."""
        return self.store.path.parent / "option_files" / self.key / safe_name(str(mod_id))

    def _install_bluestar(self, mod_id, name, tmp, ini, version, url, extra):
        base = self.paks_dir()
        info = parse_mod_ini(_ini_text(ini))
        main = info["main"]
        if main.get("type", "").lower() == "logicmod":
            raise ModError("This mod is a UE4SS \"LogicMod\". The manager cannot install those yet.")
        root = ini.parent
        sets = {}                                                        # base path (no extension) -> [file paths relative to the mod]
        for f in _files_with(root, BS_EXTS):
            rel = f.relative_to(root).as_posix()
            sets.setdefault(rel[:-len(f.suffix)], []).append(rel)
        if not any(r.lower().endswith(".pak") for fs in sets.values() for r in fs):
            raise ModError("This mod has no .pak file in it, so the manager does not know where it goes.")
        lower = {b.lower(): b for b in sets}
        mapping, unsupported = {}, []                                    # base -> [(group, option)]
        for key, val in info["files"]:
            if key.lower().endswith(".json"):
                unsupported.append(key)
                continue
            k = key[:-len(Path(key).suffix)] if Path(key).suffix.lower() in BS_EXTS else key
            hit = [lower[k.lower()]] if k.lower() in lower else [b for b in sets if b.lower().startswith(k.lower() + "/")]
            for b in hit:
                for pair in bs_resolve(info, val):
                    if pair not in mapping.setdefault(b, []):
                        mapping[b].append(pair)
        if (root / "mod.json").is_file():
            unsupported.append("mod.json")
        usable = {pair for pairs in mapping.values() for pair in pairs}
        old = self.store.get(mod_id) or {}
        sel = bs_default_selection(info["groups"], usable)
        prev = (old.get("bluestar") or {}).get("selection")
        if prev:                                                         # an update keeps what the person picked
            sel = {**sel, **bs_clean_selection(info["groups"], prev)}
        folder = safe_name(main.get("name") or name) or safe_name(str(mod_id))
        oldfolder = (old.get("bluestar") or {}).get("folder")
        dest = base / "~mods" / folder
        if dest.exists() and oldfolder != folder:
            folder = f"{folder}-{safe_name(str(mod_id))}"
            dest = base / "~mods" / folder

        picked = {(g, o) for g, os_ in sel.items() for o in os_}

        def active(b):
            return b not in mapping or any(pair in picked for pair in mapping[b])
        newfiles = [f"{folder}/{r}" for b, fs in sets.items() if active(b) for r in fs]
        self._check_free(mod_id, newfiles)
        _keep_old_version(self, mod_id)
        self.remove(mod_id, quiet=True, keep_config=True)
        stash = self._stash(mod_id)
        shutil.rmtree(stash, ignore_errors=True)
        for b, fs in sets.items():
            for r in fs:
                _put(root / r, (dest if active(b) else stash) / r)
        entry = {"id": str(mod_id), "name": main.get("name") or name, "version": main.get("version") or version, "url": url,
                 "files": newfiles, "enabled": True, "installed": int(time.time()),
                 "bluestar": {"folder": folder, "groups": info["groups"], "sets": sets,
                              "map": {b: [list(x) for x in v] for b, v in mapping.items()}, "selection": sel}}
        if main.get("author"):
            entry["author"] = main["author"]
        if main.get("description"):
            entry["description"] = main["description"]
        if unsupported:
            entry["note"] = ("Text changes (" + ", ".join(unsupported[:4]) + ") are not applied: the manager cannot do that yet.")
        entry.update(extra or {})
        self.store.put(entry)
        return entry

    def option_groups(self, mod_id):
        """[{"name","type","description","options","selected":[...]}] of a mod with options, or [] for a mod without."""
        m = self.store.get(mod_id) or {}
        bs = m.get("bluestar") or {}
        return [{**g, "selected": list(bs.get("selection", {}).get(g["name"], []))} for g in bs.get("groups", []) if g.get("options")]

    def set_options(self, mod_id, selection):
        """Pick the options of a mod (selection = {group: [options]}): the files of the picked ones are put into ~mods, the others are
        taken out (kept next to the manager's data, so picking them again needs no download)."""
        m = self.store.get(mod_id)
        d = self.mods_dir
        bs = (m or {}).get("bluestar")
        if not m or d is None or not bs or not any(g.get("options") for g in bs.get("groups", [])):
            raise ModError("That mod has no options.")
        sel = bs_clean_selection(bs["groups"], selection)
        picked = {(g, o) for g, os_ in sel.items() for o in os_}
        mapping = {b: [tuple(x) for x in v] for b, v in bs.get("map", {}).items()}
        stash = self._stash(mod_id)
        on = m.get("enabled", True)
        files = []
        try:
            for b, rels in bs["sets"].items():
                want = b not in mapping or any(pair in picked for pair in mapping[b])
                for r in rels:
                    live, off, kept = d / bs["folder"] / r, _off(d / bs["folder"] / r), stash / r
                    if want:
                        if not (live.exists() or off.exists()):
                            if not kept.is_file():
                                raise ModError(f"The file {r} of this mod is missing. Install the mod again.")
                            _put(kept, live if on else off)
                        files.append(f"{bs['folder']}/{r}")
                    else:
                        for p in (live, off):
                            if p.exists():
                                _put(p, kept)
        except OSError as e:
            raise ModError("A file could not be moved. Close the game and try again.") from e
        with self.store.lock:
            m["files"] = files
            bs["selection"] = sel
            self.store.save()
        return sel

    # ---- the mod's settings files (edited in the Toolbox)
    def _originals(self, mod_id):
        return self.store.path.parent / "config_originals" / self.key / safe_name(str(mod_id))

    def _keep_original(self, mod_id, rel, src):
        try:
            d = self._originals(mod_id)
            d.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, d / safe_name(rel.replace("/", "__")))
        except OSError:
            pass

    def config_files(self, mod_id):
        """The settings files of an installed mod, as paths below ~mods: the ones that came with it, plus what is next to its files
        (in the mod's own folder, or with the same name as its .pak). Nothing is listed for a mod that has none."""
        m = self.store.get(mod_id)
        d = self.mods_dir
        if not m or d is None or not d.is_dir():
            return []
        found = []

        def add(rel):
            rel = str(rel).replace("\\", "/")
            if rel not in found and is_config_file(rel) and (d / rel).is_file():
                found.append(rel)
        for rel in m.get("configs", []):
            add(rel)
        parts = [Path(f).parts for f in m.get("files", [])]
        tops = {x[0] for x in parts if len(x) > 1}
        if parts and len(tops) == 1 and all(len(x) > 1 for x in parts):      # a mod that is a folder: everything settings-like in it
            top = next(iter(tops))
            for dirpath, dirs, names in os.walk(d / top):
                if len(Path(dirpath).relative_to(d).parts) > 4:
                    dirs[:] = []
                    continue
                for n in sorted(names):
                    add((Path(dirpath) / n).relative_to(d).as_posix())
        else:                                                             # loose files: settings called like the .pak
            stems = {Path(f).stem for f in m.get("files", []) if Path(f).suffix.lower() == ".pak"}
            try:
                names = sorted(os.listdir(d))
            except OSError:
                names = []
            for n in names:
                if is_config_file(n) and any(_config_of(n, st) for st in stems):
                    add(n)
        return sorted(found, key=str.lower)

    def config_path(self, mod_id, rel):
        rel = str(rel).replace("\\", "/")
        if rel not in self.config_files(mod_id):
            raise ModError("That is not a settings file of this mod.")
        return self.mods_dir / rel

    def read_config(self, mod_id, rel):
        return read_config_text(self.config_path(mod_id, rel))

    def write_config(self, mod_id, rel, text, how):
        path = self.config_path(mod_id, rel)
        d = self._originals(mod_id)
        keep = d / safe_name(rel.replace("/", "__"))
        if not keep.exists():                                             # the file as it came, kept once, for "Restore original"
            self._keep_original(mod_id, rel, path)
        write_config_text(path, text, how)

    def config_original(self, mod_id, rel):
        """The text of the file as it was before the first change made here, or None."""
        keep = self._originals(mod_id) / safe_name(str(rel).replace("/", "__"))
        if not keep.is_file():
            return None
        try:
            return read_config_text(keep)[0]
        except ModError:
            return None

    def adopt_existing(self):
        """Mods already in ~mods that this manager did not put there are added to the list (a mod = the files with the same name,
        or one folder). Returns how many mods were added."""
        d = self.mods_dir
        if d is None or not d.is_dir():
            return 0
        known = {f for m in self.store.mods for f in m.get("files", [])}
        groups = {}
        for dirpath, _dirs, names in os.walk(d):
            for n in sorted(names):
                full = Path(dirpath) / n
                rel = full.relative_to(d)
                on = True
                base = rel
                if n.lower().endswith(".disabled"):
                    base, on = rel.with_name(n[:-9]), False
                if base.suffix.lower() not in self.PAK_SUFFIXES:
                    continue
                key = base.parts[0] if len(base.parts) > 1 else base.stem
                posix = base.as_posix()
                if posix in known:
                    continue
                g = groups.setdefault(key, {"files": [], "on": False})
                if posix not in g["files"]:
                    g["files"].append(posix)
                g["on"] = g["on"] or on
        added = 0
        for key, g in groups.items():
            mod_id = f"found-{key}"
            old = self.store.get(mod_id)
            if old:
                old["files"] = sorted(set(old.get("files", [])) | set(g["files"]))
                continue
            self.store.mods.append({"id": mod_id, "name": f"{key} (already installed)", "version": "", "url": "", "files": sorted(g["files"]),
                                    "enabled": g["on"], "source": "found", "installed": int(time.time())})
            added += 1
        if groups:
            self.store.save()
        return added

    def installed(self):
        d = self.mods_dir
        out = []
        for m in self.store.mods:
            on = d is not None and any((d / f).exists() for f in m.get("files", []))
            off = d is not None and any(_off(d / f).exists() for f in m.get("files", []))
            m = dict(m)
            if m.get("bluestar") and not m.get("files"):               # every option is switched off: the mod is still there
                m["enabled"] = bool(m.get("enabled", True))
                m["missing"] = False
                out.append(m)
                continue
            m["enabled"] = on
            m["missing"] = not (on or off)
            out.append(m)
        return out

    def set_enabled(self, mod_id, on):
        m = self.store.get(mod_id)
        d = self.mods_dir
        if not m or d is None:
            raise ModError("That mod is not in the list.")
        for f in m.get("files", []):
            p = d / f
            try:
                if on and _off(p).exists() and not p.exists():
                    _off(p).rename(p)
                elif not on and p.exists():
                    p.rename(_off(p))
            except OSError as e:
                raise ModError("The file could not be renamed. Close the game and try again.") from e
        m["enabled"] = bool(on)
        self.store.save()

    def remove(self, mod_id, quiet=False, keep_config=False):
        m = self.store.get(mod_id)
        d = self.mods_dir
        if not m:
            if quiet:
                return
            raise ModError("That mod is not in the list.")
        for f in m.get("files", []) + ([] if keep_config else list(m.get("configs", []))):
            for p in ((d / f, _off(d / f)) if d else ()):
                try:
                    p.unlink()
                except FileNotFoundError:
                    pass
                except OSError as e:
                    raise ModError("A file of this mod could not be deleted. Close the game and try again.") from e
        if not keep_config:
            shutil.rmtree(self._originals(mod_id), ignore_errors=True)
        bs = m.get("bluestar")
        if bs:
            shutil.rmtree(self._stash(mod_id), ignore_errors=True)
            top = d / bs.get("folder", "") if d and bs.get("folder") else None
            if top and top.is_dir():                                      # the mod's folder goes when nothing of anyone is left in it
                for dirpath, _dirs, _names in os.walk(top, topdown=False):
                    try:
                        os.rmdir(dirpath)
                    except OSError:
                        pass
        self.store.drop(mod_id)


# ================================================================== r2modman (Thunderstore games)
def r2_data_dir():
    """r2modman's own folder (%APPDATA%/r2modmanPlus-local)."""
    for base in (os.environ.get("APPDATA"), os.path.expanduser("~/.config")):
        if base and (Path(base) / "r2modmanPlus-local").is_dir():
            return Path(base) / "r2modmanPlus-local"
    return None


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def r2_game_folders(data_dir=None):
    d = data_dir or r2_data_dir()
    if d is None:
        return []
    try:
        return sorted(p for p in Path(d).iterdir() if (p / "profiles").is_dir())
    except OSError:
        return []


def r2_profiles(game_folder):
    try:
        return sorted(p.name for p in (Path(game_folder) / "profiles").iterdir() if p.is_dir())
    except OSError:
        return []


def match_game_folder(community, name, folders):
    """Which r2modman game folder belongs to a Thunderstore community (r2modman names them like 'RiskOfRain2')."""
    wanted = {_norm(community), _norm(name)}
    for f in folders:
        if _norm(f.name) in wanted:
            return f
    return None


# The file BepInEx starts from, by kind of game: Mono games (BepInEx 5 and 6 Mono), IL2CPP games (BepInEx 6 for IL2CPP, e.g. Megabonk)
# and .NET games. The first one found in the profile's BepInEx/core folder is used.
BEPINEX_ENTRY = ("BepInEx.Preloader.dll", "BepInEx.Unity.IL2CPP.dll", "BepInEx.Unity.Mono.dll", "BepInEx.NET.CoreCLR.dll",
                 "BepInEx.NET.Framework.dll", "BepInEx.Preloader.Unity.dll")


def bepinex_entry(profile_dir):
    """The BepInEx start file of a profile (case does not matter), or None when the profile has no BepInEx yet."""
    core = Path(profile_dir) / "BepInEx" / "core"
    try:
        have = {p.name.lower(): p for p in core.iterdir() if p.is_file()}
    except OSError:
        return None
    for name in BEPINEX_ENTRY:
        if name.lower() in have:
            return have[name.lower()]
    return None


def r2_prepare_launch(game_dir, profile_dir):
    """Get a game ready to start with a profile's mods, the way r2modman does: the BepInEx loader files of the profile are
    copied next to the game's exe and the start options name the profile's own BepInEx. IL2CPP games also get their 'dotnet'
    folder named. Returns the start options."""
    game, prof = Path(game_dir), Path(profile_dir)
    pre = bepinex_entry(prof)
    if not game.is_dir():
        raise ModError("The game's folder was not found.")
    if pre is None:
        raise ModError("This profile has no BepInEx loader yet. Install a mod first; the loader comes with it.")
    dll = prof / "winhttp.dll"
    if not dll.is_file() and not (game / "winhttp.dll").is_file():
        raise ModError("The loader's winhttp.dll is missing from this profile. Install the BepInExPack for this game.")
    for name in ("winhttp.dll", "doorstop_config.ini", ".doorstop_version"):
        src = prof / name
        if src.is_file():
            try:
                shutil.copy2(src, game / name)
            except OSError:
                raise ModError(f"{name} could not be copied into the game's folder (is the game running?).")
    args = ["--doorstop-enabled", "true", "--doorstop-target-assembly", str(pre)]
    dotnet = prof / "dotnet"
    if "il2cpp" in pre.name.lower() or (dotnet / "coreclr.dll").is_file():
        if (dotnet / "coreclr.dll").is_file():
            args += ["--doorstop-clr-corlib-dir", str(dotnet), "--doorstop-clr-runtime-coreclr-path", str(dotnet / "coreclr.dll")]
    return args


def steam_launch_url(appid, args):
    """steam://run/<id>//<options>/ - Steam starts the game with those start options."""
    return f"steam://run/{int(appid)}//" + urllib.parse.quote(" ".join(f'"{a}"' if " " in a else a for a in args), safe="") + "/"


def lovely_prepare_launch(game_dir, profile_dir):
    """Get a Lovely game (Balatro) ready to start: the Lovely loader (winmm.dll) of the profile is copied next to the game's exe
    (a Lovely that is already there is used as it is). Lovely always reads the game's own mods folder (%AppData%/Balatro/Mods;
    it has no start option for another one), so the profile's mods are copied there by R2Profile.lovely_sync. Returns the start
    options (none)."""
    game, prof = Path(game_dir), Path(profile_dir)
    if not game.is_dir():
        raise ModError("The game's folder was not found.")
    src = next((prof / n for n in LOVELY_DLLS if (prof / n).is_file()), None)
    have = next((n for n in LOVELY_DLLS if (game / n).is_file()), None)
    if src is None and have is None:
        raise LovelyMissing("Lovely, the mod loader of this game, is not installed yet.")
    final = have
    if src is not None:
        try:
            shutil.copy2(src, game / src.name)
        except OSError:
            raise ModError(f"{src.name} could not be copied into the game's folder (is the game running?).") from None
        final = src.name
    old = game / "version.dll"                                      # Lovely refuses to start when an old copy sits next to the new one
    if final.lower() != "version.dll" and old.is_file():
        try:
            old.replace(game / "version.dll.old")
        except OSError:
            raise ModError("An old Lovely file (version.dll) is in the game's folder and could not be moved away. "
                           "Close the game and try again.") from None
    return []


def lovely_mods_target(names, appdata=None):
    """The folder Lovely reads mods from: %AppData%/<game>/Mods (made when it is not there yet)."""
    base = appdata if appdata is not None else os.environ.get("APPDATA", "")
    if not base:
        raise ModError("The game's mods folder (%AppData%) was not found on this PC.")
    existing = lovely_default_dirs(names, base)
    if existing:
        return existing[0]
    name = next((str(n) for n in names if n), "")
    if not name:
        raise ModError("The game's name is not known, so its mods folder cannot be found.")
    target = Path(base) / name / "Mods"
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise ModError(f"The mods folder {target} could not be made.") from None
    return target


class LovelyMissing(ModError):
    """The profile (and the game) has no Lovely loader yet."""


def lovely_default_dirs(names, appdata=None):
    """Where Lovely looks for mods when it is not told otherwise: %AppData%/<game>/Mods. Only folders that exist."""
    base = appdata if appdata is not None else os.environ.get("APPDATA", "")
    if not base:
        return []
    out = []
    for n in dict.fromkeys(str(x) for x in names if x):
        d = Path(base) / n / "Mods"
        if d.is_dir() and d not in out:
            out.append(d)
    return out


# --- starting a game through Steam, watching it, stopping it
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def steam_exe():
    """Steam's own program (steam.exe), or None."""
    cands = []
    try:
        import winreg
        for hive, sub, val in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamExe"),
                               (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                               (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(hive, sub) as k:
                    v = winreg.QueryValueEx(k, val)[0]
            except OSError:
                continue
            cands.append(Path(v) if val == "SteamExe" else Path(v) / "steam.exe")
    except ImportError:
        pass
    cands += [Path(r"C:\Program Files (x86)\Steam\steam.exe"), Path(r"C:\Program Files\Steam\steam.exe")]
    return next((str(c) for c in cands if c.is_file()), None)


def _quote_arg(a):
    a = str(a)
    return f'"{a}"' if (" " in a or not a) and not a.startswith('"') else a


def start_steam_game(appid, args=(), exe=None, popen=None, opener=None):
    """Ask Steam to start a game, with start options. steam.exe -applaunch is what r2modman does and tells Steam directly (a
    steam:// link goes through the browser and may be lost). Without steam.exe the steam:// link is used. Returns "steam.exe" or
    "link"."""
    import subprocess
    exe = steam_exe() if exe is None else exe
    if exe:
        cmd = f'"{exe}" -applaunch {int(appid)}' + "".join(" " + _quote_arg(a) for a in args)
        try:
            (popen or subprocess.Popen)(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        close_fds=True, creationflags=NO_WINDOW)
            return "steam.exe"
        except OSError:
            pass
    if opener is None:
        import webbrowser
        opener = webbrowser.open
    opener(f"steam://run/{int(appid)}" + (("//" + urllib.parse.quote(" ".join(_quote_arg(a) for a in args), safe="") + "/") if args else ""))
    return "link"


def game_pids(game_dir, psutil_mod=None):
    """The programs running from inside a game's folder: [pid, ...]; None when this PC's processes can't be looked at."""
    if psutil_mod is None:
        try:
            import psutil as psutil_mod
        except ImportError:
            return None
    base = os.path.normcase(os.path.abspath(str(game_dir))).rstrip("\\/") + os.sep
    me = os.getpid()
    out = []
    try:
        for p in psutil_mod.process_iter(["pid", "exe"]):
            try:
                exe = p.info.get("exe") or ""
                if exe and p.info["pid"] != me and os.path.normcase(os.path.abspath(exe)).startswith(base):
                    out.append(p.info["pid"])
            except Exception:                                       # noqa: BLE001 - one process we may not look at
                continue
    except Exception:                                               # noqa: BLE001
        return None
    return out


def kill_pids(pids, psutil_mod=None, wait=3.0):
    """Stop these programs and what they started: asks nicely, then forces. Returns how many programs were stopped."""
    if psutil_mod is None:
        import psutil as psutil_mod
    procs = []
    for pid in pids:
        try:
            p = psutil_mod.Process(pid)
            procs.append(p)
            procs += p.children(recursive=True)
        except Exception:                                           # noqa: BLE001 - already gone
            continue
    for p in procs:
        try:
            p.terminate()
        except Exception:                                           # noqa: BLE001
            pass
    try:
        _gone, alive = psutil_mod.wait_procs(procs, timeout=wait)
    except Exception:                                               # noqa: BLE001
        alive = procs
    for p in alive:
        try:
            p.kill()
        except Exception:                                           # noqa: BLE001
            pass
    return len(procs)


# --- the tiny YAML r2modman uses for mods.yml (a list of mods; no other YAML is needed)
def _q(v):
    return json.dumps(v, ensure_ascii=False)


def dump_mods_yml(mods):
    lines = []
    for m in mods:
        v = m.get("versionNumber") or {}
        lines += [f"- manifestVersion: {int(m.get('manifestVersion', 1))}", f"  name: {_q(m['name'])}",
                  f"  authorName: {_q(m.get('authorName', ''))}", f"  websiteUrl: {_q(m.get('websiteUrl', ''))}",
                  f"  displayName: {_q(m.get('displayName', ''))}", f"  description: {_q(m.get('description', ''))}",
                  f"  gameVersion: {_q(m.get('gameVersion', '0'))}", f"  networkMode: {_q(m.get('networkMode', 'both'))}",
                  f"  packageType: {_q(m.get('packageType', 'other'))}", f"  installMode: {_q(m.get('installMode', 'managed'))}",
                  f"  installedAtTime: {int(m.get('installedAtTime', 0))}"]
        for key in ("loaders", "dependencies", "incompatibilities", "optionalDependencies"):
            items = m.get(key) or []
            if items:
                lines.append(f"  {key}:")
                lines += [f"    - {_q(x)}" for x in items]
            else:
                lines.append(f"  {key}: []")
        lines += ["  versionNumber:", f"    major: {int(v.get('major', 0))}", f"    minor: {int(v.get('minor', 0))}",
                  f"    patch: {int(v.get('patch', 0))}", f"  enabled: {'true' if m.get('enabled', True) else 'false'}",
                  f"  icon: {_q(m.get('icon', ''))}"]
    return "\n".join(lines) + ("\n" if lines else "")


def _scalar(s):
    s = s.strip()
    if s in ("[]", ""):
        return [] if s == "[]" else ""
    if s[0] in "\"'":
        try:
            return json.loads(s) if s[0] == '"' else s[1:-1].replace("''", "'")
        except ValueError:
            return s.strip("\"'")
    if s in ("true", "false"):
        return s == "true"
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    return s


def parse_mods_yml(text):
    """The mods of a mods.yml as dicts; None when it is not in a shape this reader knows (then it is left alone)."""
    mods, cur, sub = [], None, None
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        if indent == 0:
            if not line.startswith("- "):
                return None
            cur, sub = {}, None
            mods.append(cur)
            line, indent = line[2:], 2
        if cur is None:
            return None
        if line.startswith("- ") and sub is not None and indent >= 2:
            if not isinstance(cur.get(sub), list):
                cur[sub] = []
            cur[sub].append(_scalar(line[2:]))
            continue
        if ":" not in line:
            return None
        key, _, val = line.partition(":")
        key = key.strip()
        if indent >= 4 and sub is not None and isinstance(cur.get(sub), dict):
            cur[sub][key] = _scalar(val)
            continue
        if val.strip() == "":
            sub = key
            cur[key] = {} if key == "versionNumber" else []
        else:
            sub = None
            cur[key] = _scalar(val)
    return mods


def _ver(s):
    p = [int(x) for x in re.findall(r"\d+", s or "")][:3]
    p += [0] * (3 - len(p))
    return {"major": p[0], "minor": p[1], "patch": p[2]}


JUNK_ROOT = {"manifest.json", "icon.png", "readme.md", "changelog.md", "license", "license.txt", "license.md"}
BEPINEX_DIRS = {"plugins", "patchers", "monomod", "core"}


def _copy(src, dst, written, base, move=False):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if move:
        _put(src, dst)
    else:
        shutil.copy2(src, dst)
    written.append(str(dst.relative_to(base)).replace("\\", "/"))


def place_package(pkg_dir, profile, full_name):
    """Copy an unpacked Thunderstore package into a profile with BepInEx's folder rules. Returns the relative paths written.
    - the BepInEx pack itself (a folder 'BepInExPack*' inside the zip) goes to the profile's root
    - plugins / patchers / monomod / core folders go to BepInEx/<folder>/<Owner-Name>/...
    - config goes to BepInEx/config, anything else loose at the top goes to BepInEx/plugins/<Owner-Name>/"""
    pkg_dir, profile = Path(pkg_dir), Path(profile)
    written = []
    entries = [p for p in pkg_dir.iterdir()]
    pack = next((p for p in entries if p.is_dir() and p.name.lower().startswith("bepinexpack")), None)
    if pack is not None:
        for f in sorted(pack.rglob("*")):
            if f.is_file():
                _copy(f, profile / f.relative_to(pack), written, profile)
        return written
    for p in sorted(entries):
        low = p.name.lower()
        if p.is_file():
            if low in JUNK_ROOT:
                continue
            _copy(p, profile / "BepInEx" / "plugins" / full_name / p.name, written, profile)
        elif low == "bepinex":
            for f in sorted(p.rglob("*")):
                if f.is_file():
                    _copy(f, profile / "BepInEx" / f.relative_to(p), written, profile)
        elif low in BEPINEX_DIRS:
            for f in sorted(p.rglob("*")):
                if f.is_file():
                    _copy(f, profile / "BepInEx" / low / full_name / f.relative_to(p), written, profile)
        elif low == "config":
            for f in sorted(p.rglob("*")):
                if f.is_file():
                    _copy(f, profile / "BepInEx" / "config" / f.relative_to(p), written, profile)
        else:
            for f in sorted(p.rglob("*")):
                if f.is_file():
                    _copy(f, profile / "BepInEx" / "plugins" / full_name / p.name / f.relative_to(p), written, profile)
    return written


LOVELY_ROOT_DIRS = {"lovely", "assets", "localization", "lib", "src", "data", "core", "lua"}
_JUNK_NAMES = {"__macosx", ".ds_store", "thumbs.db", "desktop.ini"}


def loose_kind(loader):
    """How a game of Thunderstore loads mods that did not come from Thunderstore: "bepinex", "lovely", or "other" (every other
    loader; LOADER_LAYOUT says where its files go)."""
    low = (loader or "").strip().lower()
    if "lovely" in low:
        return "lovely"
    return "bepinex" if low in ("", "bepinex") else "other"


# Where mods go for the other loaders. "roots": top-level folders that mean the archive is already laid out for the loader (the
# value is the folder they are put under); "loose": where files go that have no such folder; "per_mod": give them a folder of
# their own there. These are each loader's usual layouts; an unknown loader gets mods/<name>/.
LOADER_LAYOUT = {
    "melonloader": {"roots": {"mods": "", "plugins": "", "userdata": "", "userlibs": "", "melonloader": ""}, "loose": "Mods", "per_mod": False},
    "northstar": {"roots": {"mods": "R2Northstar", "plugins": "R2Northstar", "r2northstar": ""}, "loose": "R2Northstar/mods", "per_mod": True},
    "godotml": {"roots": {"gdweave": ""}, "loose": "GDWeave/mods", "per_mod": True},
    "gdweave": {"roots": {"gdweave": ""}, "loose": "GDWeave/mods", "per_mod": True},
    "returnofmodding": {"roots": {"plugins": "", "plugins_data": "", "config": ""}, "loose": "plugins", "per_mod": True},
    "shimloader": {"roots": {"shimloader": "", "ue4ss": ""}, "loose": "shimloader/mod", "per_mod": True},
}
DEFAULT_LAYOUT = {"roots": {}, "loose": "mods", "per_mod": True}


def layout_for(loader):
    low = (loader or "").strip().lower()
    for key, lay in LOADER_LAYOUT.items():
        if key in low:
            return lay
    return DEFAULT_LAYOUT


def _unwrap(root, stop):
    """Go into the folder that holds only one folder (a zip is often one folder around the real content)."""
    root = Path(root)
    for _ in range(4):
        items = [p for p in root.iterdir() if p.name.lower() not in _JUNK_NAMES]
        if len(items) == 1 and items[0].is_dir() and not stop(items[0].name.lower()):
            root = items[0]
        else:
            break
    return root


def _looks_like_lovely_mod(d):
    """A folder that is a mod itself: it has lua / toml / json files, or one of the folders a Lovely mod has, right inside."""
    try:
        for p in Path(d).iterdir():
            if p.is_file() and p.suffix.lower() in (".lua", ".toml") or (p.is_file() and p.suffix.lower() == ".json" and p.name.lower() != "manifest.json"):
                return True
            if p.is_dir() and p.name.lower() in LOVELY_ROOT_DIRS:
                return True
    except OSError:
        pass
    return False


def lovely_groups(pkg_dir, name, _depth=0):
    """Which folders of an unpacked Lovely / Steamodded mod go into the profile's mods folder: [(folder name, source folder)].
    One mod usually is one folder; an archive may also hold several mod folders side by side. A readme or a picture next to the
    mod folder is left out, and a folder that only wraps the real mod folder (Mod v1.2/Mod/...) is looked into."""
    root = Path(pkg_dir)
    items = [p for p in root.iterdir() if p.name.lower() not in _JUNK_NAMES]
    if len(items) == 1 and items[0].is_dir() and items[0].name.lower() == "mods":     # the zip already has the Mods folder
        root = items[0]
        items = [p for p in root.iterdir() if p.name.lower() not in _JUNK_NAMES]
    if not items:
        raise ModError("Nothing was found in that to install.")
    dirs = sorted((p for p in items if p.is_dir()), key=lambda p: p.name.lower())
    files = [p for p in items if p.is_file()]
    real = [f for f in files if not is_doc_file(f)]
    if real or not dirs or any(d.name.lower() in LOVELY_ROOT_DIRS for d in dirs):
        return [(safe_name(name), root)]                  # the mod's files sit loose: they get a folder of their own
    groups = []
    for d in dirs:
        has_dirs = any(x.is_dir() for x in d.iterdir()) if d.is_dir() else False
        if not _looks_like_lovely_mod(d) and has_dirs and _depth < 3:     # a wrapper: the mod is inside
            try:
                groups += lovely_groups(d, d.name, _depth + 1)
                continue
            except ModError:
                pass
        groups.append((d.name, d))
    return groups


def place_lovely(groups, profile, move=False):
    """Copy the groups of lovely_groups into <profile>/mods/<folder>. Returns (relative file paths, relative folders)."""
    profile = Path(profile)
    written, dirs = [], []
    for folder, src in groups:
        rel = f"mods/{folder}"
        dirs.append(rel)
        for f in sorted(Path(src).rglob("*")):
            if f.is_file() and f.name.lower() not in _JUNK_NAMES and "__macosx" not in [x.lower() for x in f.parts]:
                _copy(f, profile / "mods" / folder / f.relative_to(src), written, profile, move=move)
    return written, dirs


LOVELY_DLLS = ("winmm.dll", "version.dll", "dwmapi.dll")            # the file Lovely loads as (0.10 and later: winmm.dll)
LOVELY_SKIP_DIRS = {"lovely", "__macosx"}                           # Lovely's own logs and dumps live in the mods folder


def _lovely_files(root):
    root = Path(root)
    for f in sorted(root.rglob("*")):
        if f.is_file() and f.name.lower() not in _JUNK_NAMES and "__macosx" not in [x.lower() for x in f.parts]:
            yield f


def place_lovely_package(pkg_dir, profile, full_name):
    """A Thunderstore package for a Lovely game (Balatro), the way r2modman does it: the Lovely loader itself (the package that
    holds winmm.dll) goes to the top of the profile; every other mod goes in its own folder, <profile>/mods/<Owner-Name>/.
    Returns (relative files, relative folders, True when it was the loader)."""
    root, profile = Path(pkg_dir), Path(profile)
    items = [p for p in root.iterdir() if p.name.lower() not in _JUNK_NAMES]
    written = []
    if any(p.is_file() and p.name.lower() in LOVELY_DLLS for p in items):
        for f in _lovely_files(root):
            if f.parent == root and f.name.lower() in JUNK_ROOT:
                continue
            _copy(f, profile / f.relative_to(root), written, profile)
        return written, [], True
    src = root
    dirs = [p for p in items if p.is_dir()]
    loose = [p for p in items if p.is_file() and p.name.lower() not in JUNK_ROOT]
    if len(dirs) == 1 and not loose and dirs[0].name.lower() not in LOVELY_ROOT_DIRS:
        src = dirs[0]                                               # the zip wraps the mod in one more folder
    for f in _lovely_files(src):
        _copy(f, profile / "mods" / full_name / f.relative_to(src), written, profile)
    if not written:
        raise ModError("Nothing was found in that package to install.")
    return written, [f"mods/{full_name}"], False


def place_loose_bepinex(pkg_dir, profile, name):
    """A mod that is not a Thunderstore package, for a BepInEx game: the same folder rules as a package."""
    root = _unwrap(pkg_dir, lambda n: n in BEPINEX_DIRS or n in ("config", "bepinex") or n.startswith("bepinexpack"))
    return place_package(root, profile, safe_name(name))


def place_layout(pkg_dir, profile, name, loader):
    """Put an unpacked mod into a profile for a loader that is neither BepInEx nor Lovely (see LOADER_LAYOUT)."""
    lay = layout_for(loader)
    roots = lay["roots"]
    top = _unwrap(pkg_dir, lambda n: n in roots)
    entries = [p for p in sorted(top.iterdir()) if p.name.lower() not in _JUNK_NAMES]
    written = []
    structured = any(p.is_dir() and p.name.lower() in roots for p in entries)
    loose_base = Path(lay["loose"]) / (safe_name(name) if lay["per_mod"] else "")
    for p in entries:
        low = p.name.lower()
        if p.is_file():                       # everything is kept: a manifest.json can be the mod's own (GDWeave reads one)
            _copy(p, Path(profile) / loose_base / p.name, written, Path(profile))
        elif structured and low in roots:
            base = Path(roots[low])
            for f in sorted(p.rglob("*")):
                if f.is_file():
                    _copy(f, Path(profile) / base / p.name / f.relative_to(p), written, Path(profile))
        else:
            for f in sorted(p.rglob("*")):
                if f.is_file():
                    _copy(f, Path(profile) / loose_base / p.name / f.relative_to(p), written, Path(profile))
    return written


class R2Profile:
    """One r2modman profile folder, with the manager's own list (toolbox_mods.json) beside r2modman's mods.yml."""
    key = "r2modman"

    def __init__(self, profile_dir):
        self.root = Path(profile_dir)
        self.store = Store(self.root / "toolbox_mods.json")

    def valid(self):
        return self.root.is_dir()

    def _yml(self):
        f = self.root / "mods.yml"
        try:
            return parse_mods_yml(f.read_text(encoding="utf-8")) if f.exists() else []
        except OSError:
            return None

    def _write_yml(self, mods):
        if mods is None:
            return False
        try:
            (self.root / "mods.yml").write_text(dump_mods_yml(mods), encoding="utf-8", newline="\n")
        except OSError:
            return False
        return True

    def installed_names(self):
        names = {m["id"] for m in self.store.mods}
        names |= {m.get("name") for m in (self._yml() or []) if m.get("name")}
        return names

    def install_package(self, pkg, archive, cache_icon=None):
        """Install one resolved package (ts_package) from its downloaded zip."""
        if not self.root.is_dir():
            raise ModError("That profile folder does not exist.")
        tmp = Path(tempfile.mkdtemp(prefix="modmgr_"))
        try:
            extract(archive, tmp)
            _keep_old_version(self, pkg["full_name"])
            self.remove(pkg["full_name"], quiet=True)
            lovely = loose_kind(self.loader) == "lovely"
            if lovely:
                files, dirs, is_loader = place_lovely_package(tmp, self.root, pkg["full_name"])
            else:
                files, dirs, is_loader = place_package(tmp, self.root, pkg["full_name"]), [], False
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        entry = {"id": pkg["full_name"], "name": pkg["name"], "version": pkg["version"], "url": pkg.get("website", ""),
                 "files": files, "enabled": True, "dependencies": pkg.get("dependencies", []), "installed": int(time.time()),
                 "namespace": pkg["namespace"], "author": pkg["namespace"], "text": str(pkg.get("description") or "")[:4000]}
        if dirs:
            entry["dirs"] = dirs
        if lovely:
            entry["kind"] = "lovely"
        if is_loader:
            entry["loader_pkg"] = True
        if str(pkg.get("icon") or "").startswith("http"):
            entry["thumb"] = pkg["icon"]
        self.store.put(entry)
        mods = self._yml()
        if mods is not None:
            mods = [m for m in mods if m.get("name") != pkg["full_name"]]
            mods.append({"manifestVersion": 1, "name": pkg["full_name"], "authorName": pkg["namespace"],
                         "websiteUrl": pkg.get("website", ""), "displayName": pkg["name"], "description": pkg.get("description", ""),
                         "gameVersion": "0", "networkMode": "both", "packageType": "other", "installMode": "managed",
                         "installedAtTime": int(time.time() * 1000), "loaders": [], "dependencies": pkg.get("dependencies", []),
                         "incompatibilities": [], "optionalDependencies": [], "versionNumber": _ver(pkg["version"]),
                         "enabled": True, "icon": cache_icon or ""})
            self._write_yml(mods)
        return entry

    loader = ""                                         # the game's mod loader; the tab sets it (loose_kind says what is supported)

    def install(self, mod_id, name, archive, version="", url="", extra=None, consume=False):
        """Put a mod that did not come from Thunderstore (a LoversLab download, or something the user made or downloaded) in the
        profile: an archive is unpacked, a folder or a file is used as it is. Lovely games get <profile>/mods/<mod>/, BepInEx
        games get the BepInEx folders. Returns the list entry (with a "note" when something looked odd)."""
        if not self.root.is_dir():
            raise ModError("That profile folder does not exist.")
        kind = loose_kind(self.loader)
        mod_id = str(mod_id)
        tmp = Path(tempfile.mkdtemp(prefix="modmgr_"))
        note = ""
        try:
            extract(archive, tmp, consume=consume)
            old = self.store.get(mod_id) or {}
            if kind == "lovely":
                groups = lovely_groups(tmp, name)
                for folder, _src in groups:
                    if (self.root / "mods" / folder).exists() and f"mods/{folder}" not in old.get("dirs", []):
                        raise ModError(f"A folder called {folder} is already in this profile's mods folder. Remove it first, "
                                       "or import this under another name.")
                _keep_old_version(self, mod_id)
                self.remove(mod_id, quiet=True)
                files, dirs = place_lovely(groups, self.root, move=True)       # tmp holds the manager's own unpacked copy
            else:
                _keep_old_version(self, mod_id)
                self.remove(mod_id, quiet=True)
                if kind == "bepinex":
                    files, dirs = place_loose_bepinex(tmp, self.root, name), []
                else:
                    files, dirs = place_layout(tmp, self.root, name, self.loader), []
                if files and kind == "bepinex" and not any(f.lower().endswith((".dll", ".mm")) for f in files):
                    note = "It has no .dll plugin in it, so it may not be a mod for this game's loader."
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        if not files:
            raise ModError("Nothing was found in that to install.")
        entry = {"id": mod_id, "name": name, "version": version, "url": url, "files": files, "dirs": dirs, "enabled": True,
                 "dependencies": [], "installed": int(time.time()), "kind": kind}
        entry.update(extra or {})
        self.store.put(entry)
        entry["note"] = note
        return entry

    def backup_files(self, mod_id):
        """[(area, path relative to the profile folder, Path)] of the files of one mod that exist now (a plugin switched off is a
        file ending in .old; a Lovely mod is its folders)."""
        m = self.store.get(mod_id) or {}
        seen, out = set(), []

        def add(p):
            if p.is_file() and p not in seen:
                seen.add(p)
                out.append(("root", p.relative_to(self.root).as_posix(), p))
        for f in m.get("files", []):
            add(self.root / f)
            add(Path(str(self.root / f) + ".old"))
        for d in m.get("dirs", []):
            top = self.root / d
            if top.is_dir():
                for dirpath, _dirs, names in os.walk(top):
                    for n in names:
                        add(Path(dirpath) / n)
        return out

    def backup_extra(self, mod_id):
        """r2modman's own line about the mod (mods.yml), so going back puts that back too."""
        return {"yml": next((y for y in (self._yml() or []) if y.get("name") == mod_id), None)}

    def restore_extra(self, mod_id, extra):
        y = (extra or {}).get("yml")
        mods = self._yml()
        if y and mods is not None:
            self._write_yml([m for m in mods if m.get("name") != mod_id] + [y])

    MANAGED_FILE = ".toolbox-managed.json"

    @classmethod
    def _managed_folders(cls, target):
        try:
            data = json.loads((Path(target) / cls.MANAGED_FILE).read_text(encoding="utf-8")).get("folders", {})
            return {str(k): list(v) for k, v in data.items()}
        except (OSError, ValueError, AttributeError):
            return {}

    def lovely_sync(self, target):
        """Make the game's own mods folder (where Lovely looks) hold this profile's mods: new and changed files are copied there,
        and what an earlier sync put there that the profile no longer has is removed. Folders the Toolbox did not put there
        (mods the person added by hand) are never touched; a folder of the same name that differs is left as it is and named in
        the result. Returns {"copied": files copied, "removed": [folder names], "conflicts": [folder names]}."""
        target = Path(target)
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise ModError(f"The mods folder {target} could not be made.") from None
        mf = target / self.MANAGED_FILE
        folders = self._managed_folders(target)
        src_root = self.root / "mods"
        try:
            wanted = {d.name: d for d in sorted(src_root.iterdir(), key=lambda d: d.name.lower())
                      if d.is_dir() and d.name.lower() not in LOVELY_SKIP_DIRS and not d.name.startswith(".")} if src_root.is_dir() else {}
        except OSError:
            wanted = {}
        mine = {Path(m["copied_from"]).name for m in self.store.mods if m.get("copied_from")}     # copies of mods that were in the game's folder
        report = {"copied": 0, "removed": [], "conflicts": []}

        def files_of(d):
            return {str(f.relative_to(d)).replace("\\", "/"): f for f in sorted(Path(d).rglob("*")) if f.is_file()}

        try:
            for name in [n for n in folders if n not in wanted]:                    # the profile no longer has it
                for rel in folders[name]:
                    try:
                        (target / name / rel).unlink()
                    except FileNotFoundError:
                        pass
                for dirpath, _dn, _fn in sorted(os.walk(target / name), key=lambda x: -len(x[0])):
                    try:
                        os.rmdir(dirpath)                                           # only the folders that are empty now
                    except OSError:
                        pass
                report["removed"].append(name)
                del folders[name]
            for name, d in wanted.items():
                dest = target / name
                src_files = files_of(d)
                if dest.exists() and name not in folders:                          # not put there by an earlier sync: the person's own
                    if name not in mine:                                           # (a copy of one of those was made into the profile when it was found)
                        there = files_of(dest)
                        if not (there.keys() == src_files.keys()
                                and all(there[k].stat().st_size == src_files[k].stat().st_size for k in there)):
                            report["conflicts"].append(name)
                    continue
                for rel, f in src_files.items():
                    df = dest / rel
                    if not df.exists() or df.stat().st_size != f.stat().st_size or int(df.stat().st_mtime) != int(f.stat().st_mtime):
                        df.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(f, df)
                        report["copied"] += 1
                for rel in folders.get(name, []):                                   # a file the profile no longer has
                    if rel not in src_files:
                        try:
                            (dest / rel).unlink()
                        except FileNotFoundError:
                            pass
                folders[name] = sorted(src_files)
            mf.write_text(json.dumps({"folders": folders}, indent=1), encoding="utf-8")
        except OSError as e:
            raise ModError(f"The mods could not be copied into {target} ({e.strerror or e}). Close the game and try again.") from None
        return report

    def adopt_existing(self, extra_dirs=()):
        """Mods that are in the profile (or, for a Lovely game, in the game's default mods folder) but were not put there by this
        manager are added to the list, so they show up and can be switched off and removed here. A Lovely mod from a default
        folder in `extra_dirs` (%AppData%/Balatro/Mods) is COPIED into the profile, because the game is started with the profile's
        mods folder. A mod removed here is not found again. Returns how many were added."""
        if not self.root.is_dir():
            return 0
        kind = loose_kind(self.loader)
        ignored = {str(i).lower() for i in self.store.extra.get("ignored", [])}
        yml_names = {str(m.get("name") or "").lower() for m in (self._yml() or [])}
        found = []
        if kind == "lovely":
            known = {Path(d).name.lower() for m in self.store.mods for d in m.get("dirs", [])} | yml_names | ignored
            mods = self.root / "mods"
            try:
                here = sorted((d for d in mods.iterdir() if d.is_dir()), key=lambda d: d.name.lower()) if mods.is_dir() else []
            except OSError:
                here = []
            for d in here:
                low = d.name.lower()
                if low in known or low in LOVELY_SKIP_DIRS or low.startswith("."):
                    continue
                known.add(low)
                found.append((d, False))
            for base in extra_dirs:
                try:
                    there = sorted((d for d in Path(base).iterdir() if d.is_dir()), key=lambda d: d.name.lower())
                except OSError:
                    continue
                pushed = {n.lower() for n in self._managed_folders(base)}      # put there by lovely_sync: ours, not "already installed" mods
                for d in there:
                    low = d.name.lower()
                    if low in pushed or low in known or low in LOVELY_SKIP_DIRS or low.startswith(".") or (mods / d.name).exists():
                        continue
                    known.add(low)
                    found.append((d, True))
            for d, copy in found:
                dest = mods / d.name
                try:
                    if copy:
                        shutil.copytree(d, dest)
                    files = sorted(str(f.relative_to(self.root)).replace("\\", "/") for f in dest.rglob("*") if f.is_file())
                    when = int(dest.stat().st_mtime)
                except OSError:
                    continue
                self.store.mods.append({"id": f"found-{d.name}", "name": f"{d.name} (already installed)", "version": "", "url": "",
                                        "files": files, "dirs": [f"mods/{d.name}"], "enabled": True, "source": "found",
                                        "installed": when, "kind": "lovely", **({"copied_from": str(d)} if copy else {})})
        elif kind == "bepinex":
            plugins = self.root / "BepInEx" / "plugins"
            claimed = {Path(f).parts[2].lower() for m in self.store.mods for f in m.get("files", [])
                       if len(Path(f).parts) > 2 and Path(f).parts[:2] == ("BepInEx", "plugins")} | yml_names | ignored
            try:
                entries = sorted(plugins.iterdir(), key=lambda x: x.name.lower()) if plugins.is_dir() else []
            except OSError:
                entries = []
            for e in entries:
                name = e.name[:-4] if e.name.lower().endswith(".old") else e.name
                if name.lower() in claimed or name.lower().startswith("."):
                    continue
                if e.is_file() and not name.lower().endswith(".dll"):
                    continue
                claimed.add(name.lower())
                try:
                    if e.is_dir():
                        rels = [str(f.relative_to(self.root)).replace("\\", "/") for f in e.rglob("*") if f.is_file()]
                    else:
                        rels = [str(e.relative_to(self.root)).replace("\\", "/")]
                    when = int(e.stat().st_mtime)
                except OSError:
                    continue
                rels = sorted({r[:-4] if r.lower().endswith(".dll.old") else r for r in rels})
                if not rels:
                    continue
                on = any((self.root / r).exists() for r in rels if r.lower().endswith((".dll", ".mm"))) or \
                    not any(r.lower().endswith((".dll", ".mm")) for r in rels)
                self.store.mods.append({"id": f"found-{name}", "name": f"{name} (already installed)", "version": "", "url": "",
                                        "files": rels, "enabled": on, "source": "found", "installed": when, "kind": "bepinex"})
                found.append((e, False))
        if found:
            self.store.save()
        return len(found)

    def installed(self):
        out = []
        yml = {m.get("name"): m for m in (self._yml() or [])}
        seen = set()
        for m in self.store.mods:
            seen.add(m["id"])
            if m.get("dirs"):                                       # a Lovely mod: switched off by a .lovelyignore file in its folder
                folders = [self.root / d for d in m["dirs"] if (self.root / d).is_dir()]
                m = dict(m)
                m["enabled"] = bool(folders) and not any((d / ".lovelyignore").exists() for d in folders)
                m["missing"] = not folders
                out.append(m)
                continue
            files = [self.root / f for f in m.get("files", [])]
            switchable = [f for f in files if f.suffix.lower() in (".dll", ".mm")]
            on = any(f.exists() for f in (switchable or files))
            off = any(Path(str(f) + ".old").exists() for f in switchable)
            m = dict(m)
            m["enabled"] = on
            m["missing"] = not (on or off)
            out.append(m)
        for name, y in yml.items():                     # mods that r2modman itself installed
            if name in seen:
                continue
            v = y.get("versionNumber") or {}
            out.append({"id": name, "name": y.get("displayName") or name, "version": f"{v.get('major', 0)}.{v.get('minor', 0)}.{v.get('patch', 0)}",
                        "files": [], "enabled": bool(y.get("enabled", True)), "missing": False, "foreign": True,
                        "namespace": y.get("authorName") or str(name).split("-", 1)[0]})
        return out

    def set_enabled(self, mod_id, on):
        m = self.store.get(mod_id)
        if not m:
            raise ModError("That mod was installed by r2modman. Switch it on or off in r2modman.")
        for d in m.get("dirs", []):
            ignore = self.root / d / ".lovelyignore"
            try:
                if on:
                    ignore.unlink(missing_ok=True)
                elif (self.root / d).is_dir():
                    ignore.write_text("", encoding="utf-8")
            except OSError as e:
                raise ModError("A file could not be changed. Close the game and try again.") from e
        if not m.get("dirs") and not any(Path(f).suffix.lower() in (".dll", ".mm") for f in m.get("files", [])):
            raise ModError("The manager cannot switch this mod off (it has no plugin file to switch). Remove it instead.")
        for f in ([] if m.get("dirs") else m.get("files", [])):      # a Lovely mod is switched by its folder, never by renaming files
            p = self.root / f
            old = Path(str(p) + ".old")
            try:
                if p.suffix.lower() in (".dll", ".mm"):     # BepInEx skips files ending in .old: the way r2modman switches mods off
                    if on and old.exists() and not p.exists():
                        old.rename(p)
                    elif not on and p.exists():
                        p.rename(old)
            except OSError as e:
                raise ModError("A file could not be renamed. Close the game and try again.") from e
        m["enabled"] = bool(on)
        self.store.save()
        mods = self._yml()
        if mods is not None:
            for y in mods:
                if y.get("name") == m["id"]:
                    y["enabled"] = bool(on)
            self._write_yml(mods)

    def remove(self, mod_id, quiet=False):
        m = self.store.get(mod_id)
        if not m:
            if quiet:
                return
            raise ModError("That mod was installed by r2modman. Remove it in r2modman.")
        for d in m.get("dirs", []):
            try:
                (self.root / d / ".lovelyignore").unlink(missing_ok=True)
            except OSError:
                pass
        for f in m.get("files", []):
            p = self.root / f
            for q in (p, Path(str(p) + ".old")):
                try:
                    q.unlink()
                except FileNotFoundError:
                    pass
                except OSError as e:
                    raise ModError("A file of this mod could not be deleted. Close the game and try again.") from e
            parent = p.parent
            while parent != self.root and parent.is_dir() and not any(parent.iterdir()):
                try:
                    parent.rmdir()
                except OSError:
                    break
                parent = parent.parent
        if m.get("source") == "found" and str(mod_id).startswith("found-"):      # removed on purpose: it must not be found again
            ignored = self.store.extra.setdefault("ignored", [])
            key = str(mod_id)[len("found-"):]
            if key.lower() not in [str(x).lower() for x in ignored]:
                ignored.append(key)
        self.store.drop(mod_id)
        mods = self._yml()
        if mods is not None:
            self._write_yml([y for y in mods if y.get("name") != mod_id])


# ================================================================== importing what the user already has
def import_name(paths):
    """A starting name for an imported mod: the file or folder name without its ending."""
    paths = [Path(p) for p in paths]
    if not paths:
        return "Imported mod"
    first = paths[0]
    base = first.name if first.is_dir() else first.stem
    if base.lower().endswith(".tar"):
        base = base[:-4]
    base = base.strip() or "Imported mod"
    return base if len(paths) == 1 else f"{base} (+{len(paths) - 1})"


def import_mod(mgr, paths, name=None):
    """Install mods the user downloaded or made: any mix of archives, folders and loose files. Several paths make ONE mod.
    Works with every manager (Deadlock, CrossWorlds, a Thunderstore profile). Returns a sentence to show."""
    paths = [Path(p) for p in (paths or [])]
    if not paths:
        raise ModError("Nothing was picked.")
    for p in paths:
        if not p.exists():
            raise ModError(f"{p.name} was not found.")
    name = (name or "").strip()[:80] or import_name(paths)
    mod_id = "import-" + safe_name(name).lower().replace(" ", "-")
    tmp = None
    try:
        if len(paths) == 1:
            src = paths[0]
        else:
            tmp = Path(tempfile.mkdtemp(prefix="modmgr_imp_"))
            for p in paths:
                extract(p, tmp)
            src = tmp
        entry = mgr.install(mod_id, name, src, "", "", extra={"source": "imported"})
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)
    text = f"{name} was imported."
    if entry.get("patched_now"):
        text += " The game was set up to read mods (gameinfo.gi)."
    if entry.get("note"):
        text += " " + entry["note"]
    return text


# ================================================================== what a mod window shows
def info_extra(detail):
    """What is kept in the installed list about a mod when it is installed, so its info window has something to show even with
    no network: creator, description, pictures, category, counts."""
    out = {}
    for k in ("author", "category"):
        if detail.get(k):
            out[k] = str(detail[k])[:120]
    if detail.get("text"):
        out["text"] = str(detail["text"])[:4000]
    if str(detail.get("thumb") or "").startswith(("http://", "https://")):
        out["thumb"] = str(detail["thumb"])
    imgs = [u for u in (detail.get("images") or []) if isinstance(u, str) and u.startswith(("http://", "https://"))][:8]
    if imgs:
        out["images"] = imgs
    for k in ("downloads", "likes"):
        try:
            if int(detail.get(k) or 0):
                out[k] = int(detail[k])
        except (TypeError, ValueError):
            pass
    if isinstance(detail.get("updated"), (int, float)) and detail["updated"] > 0:
        out["remote_updated"] = int(detail["updated"])           # the site's own "last updated" time, to see later if there is a newer one
    return out


def fetch_mod_info(entry):
    """Fresh details of an installed mod from where it came from (GameBanana, Thunderstore). Returns {} for other mods.
    Network work: call it from a worker thread."""
    entry = entry or {}
    try:
        if entry.get("source") == "modrinth" and entry.get("project_id"):
            from toolbox_app import mc_engine
            d = mc_engine.mr_project(entry["project_id"])
            return {"text": d["description"], "images": d["images"], "downloads": d["downloads"], "likes": d["likes"], "url": d["url"],
                    "thumb": d["icon"]}
        if entry.get("source") == "gamebanana" and str(entry.get("gb_id") or "").isdigit():
            d = gb_details(entry["gb_id"])
            return {"author": d["author"], "text": d["text"], "images": d["images"], "downloads": d["downloads"], "likes": d["likes"],
                    "category": d["category"], "url": d["url"], "latest": d["version"]}
        full = str(entry.get("id") or "")
        if "-" in full and not entry.get("source") and not full.startswith(("import-", "found-")):
            ns, name = full.split("-", 1)
            d = ts_package(ns, name)
            return {"author": ns, "text": d["description"], "thumb": d["icon"], "downloads": d["downloads"], "url": d["website"] or
                    f"https://thunderstore.io/package/{ns}/{name}/", "latest": d["version"]}
    except ModError:
        return {}
    return {}


# ================================================================== update checks
def compare_versions(latest, installed):
    """"newer" (the site has a newer one), "same", or "different" (cannot be ordered, but they are not the same text)."""
    a, b = str(latest or "").strip(), str(installed or "").strip()
    na = [int(x) for x in re.findall(r"\d+", a)]
    nb = [int(x) for x in re.findall(r"\d+", b)]
    if na and nb:
        width = max(len(na), len(nb))
        na, nb = na + [0] * (width - len(na)), nb + [0] * (width - len(nb))
        return "newer" if na > nb else "same"                       # an older number on the site is not an update
    return "same" if a.lower() == b.lower() else "different"


def ll_page_jsonld(html):
    """The JSON-LD blocks of a LoversLab (Invision) page as a list of dicts (a page without any gives [])."""
    out = []
    for raw in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", html or "", re.S | re.I):
        try:
            d = json.loads(raw.strip(), strict=False)
        except ValueError:
            continue
        out.extend(x for x in (d if isinstance(d, list) else [d]) if isinstance(x, dict))
    return out


def ll_page_version(html):
    """The newest version a LoversLab file page names: the "What's New in Version" marker, else the JSON-LD
    softwareVersion, else the first "Version N" in the text. "" when the page says none."""
    html = html or ""
    m = re.search(r"data-role=['\"]versionTitle['\"][^>]*>\s*([^<]{1,30}?)\s*<", html)
    if m:
        return m.group(1).strip()
    for d in ll_page_jsonld(html):
        v = str(d.get("softwareVersion") or "").strip()
        if v:
            return v[:30]
    m = (re.search(r"data-role=['\"]versionNumber['\"][^>]*>\s*([^<]{1,30}?)\s*<", html)
         or re.search(r"Version\s+(\d[^<\s]{0,20})", html))
    return m.group(1).strip() if m else ""


def ll_page_info(html):
    """Details from a LoversLab file page's JSON-LD: {"version","size","updated","notes","images"} (missing ones are "" / [])."""
    info = {"version": ll_page_version(html), "size": "", "updated": "", "notes": "", "images": []}
    for d in ll_page_jsonld(html):
        if not (d.get("softwareVersion") or d.get("fileSize") or d.get("screenshot")):
            continue
        info["size"] = str(d.get("fileSize") or info["size"])
        info["updated"] = str(d.get("dateModified") or info["updated"])
        info["notes"] = str(d.get("releaseNotes") or info["notes"])
        shots = d.get("screenshot") or []
        for x in (shots if isinstance(shots, list) else [shots]):
            u = x.get("url") if isinstance(x, dict) else x
            if isinstance(u, str) and u.startswith("http") and u not in info["images"]:
                info["images"].append(u)
        break
    return info


def check_update(entry, ll_text=None):
    """Does the page a mod came from list a newer version than the installed one? Returns
    {"state": "update" | "ok" | "unknown" | "error" | "skip", "latest": text, "url": page}. Network work: use a worker thread.
    ll_text(url) -> page html for LoversLab files (the signed-in session is kept by the window, not here)."""
    entry = entry or {}
    src = entry.get("source") or ""
    inst = str(entry.get("version") or "").strip()
    try:
        if src == "gamebanana" and str(entry.get("gb_id") or "").isdigit():
            d = gb_details(entry["gb_id"])
            latest = str(d.get("version") or "").strip()
            if latest and inst:
                state = "update" if compare_versions(latest, inst) != "same" else "ok"
            elif d.get("updated"):
                base = entry.get("remote_updated") or entry.get("installed") or 0
                state = "update" if d["updated"] > base else "ok"
            else:
                state = "unknown"
            return {"state": state, "latest": latest or (date_label(d["updated"]) if d.get("updated") else ""), "url": d.get("url", "")}
        if src == "modrinth":
            from toolbox_app import mc_engine
            return mc_engine.check_update(entry)
        if src == "loverslab":
            if ll_text is None or not entry.get("url"):
                return {"state": "unknown", "latest": "", "url": entry.get("url", "")}
            html = ll_text(entry["url"])
            latest = ll_page_version(html)
            if not latest or not inst:
                return {"state": "unknown", "latest": latest, "url": entry["url"]}
            return {"state": "update" if compare_versions(latest, inst) != "same" else "ok", "latest": latest, "url": entry["url"]}
        full = str(entry.get("id") or "")
        if not src and "-" in full and not full.startswith(("import-", "found-")):       # a Thunderstore package: Owner-Name
            ns, name = full.split("-", 1)
            d = ts_package(ns, name)
            latest = str(d.get("version") or "")
            if not inst:
                return {"state": "unknown", "latest": latest, "url": d.get("website", "")}
            return {"state": "update" if compare_versions(latest, inst) == "newer" else "ok", "latest": latest, "url": d.get("website", "")}
    except ModError:
        return {"state": "error", "latest": "", "url": entry.get("url", "")}
    except Exception:                                  # noqa: BLE001 - a page that cannot be read is "could not check", never a crash
        return {"state": "error", "latest": "", "url": entry.get("url", "")}
    return {"state": "skip", "latest": "", "url": ""}


def date_label(ts):
    try:
        return time.strftime("%Y-%m-%d", time.localtime(float(ts)))
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


# ================================================================== modpacks: a list of mods that can be shared as a file or as a code
PACK_PREFIX = "TBMP1:"
PACK_KINDS = ("deadlock", "crossworlds", "thunderstore", "modrinth")
MAX_PACK_BYTES = 2 * 1024 * 1024
_NUM = re.compile(r"^\d{1,12}$")
_TS_PART = re.compile(r"^[A-Za-z0-9_.]{1,100}$")
_VER = re.compile(r"^\d{1,6}\.\d{1,6}\.\d{1,6}$")


def _clean_text(v, limit=200):
    return re.sub(r"[\x00-\x1f\x7f]", " ", str(v or ""))[:limit].strip()


def make_pack(kind, name, mods, game_id="", game_name="", mgr=None):
    """A pack from the mods of one game (the entries of a manager's installed() list). `kind` is one of PACK_KINDS. With the manager `mgr`,
    the options a person picked in a mod and its settings files go into the pack too."""
    if kind not in PACK_KINDS:
        raise ModError("Unknown kind of modpack.")
    if kind == "modrinth":
        from toolbox_app import mc_engine
        return mc_engine.make_pack(name, mods, mgr)
    out = []
    for m in mods:
        if m.get("missing"):
            continue
        if kind == "thunderstore":
            ns = m.get("namespace") or str(m["id"]).split("-", 1)[0]
            nm = m.get("name") if m.get("name") and not m.get("foreign") else str(m["id"]).split("-", 1)[-1]
            out.append({"source": "thunderstore", "namespace": ns, "name": nm, "version": m.get("version", ""),
                        "enabled": bool(m.get("enabled", True))})
        else:
            gid = m.get("gb_id") or m.get("id")
            item = {"source": "gamebanana", "id": str(gid), "name": m.get("name", ""), "version": m.get("version", ""),
                    "file": m.get("file", ""), "enabled": bool(m.get("enabled", True))}
            item.update(_pack_extras(mgr, m))
            out.append(item)
    return {"toolbox_modpack": 1, "kind": kind, "name": _clean_text(name, 80) or "Modpack", "game_id": _clean_text(game_id, 80),
            "game_name": _clean_text(game_name, 120), "created": int(time.time()), "mods": out}


PACK_SETTING_MAX = 64 * 1024            # one settings file in a pack
PACK_SETTINGS_FILES = 8                 # settings files per mod
_REL = re.compile(r"^[^\x00-\x1f\\:*?\"<>|]{1,200}$")


def _pack_extras(mgr, m):
    """{"options": {...}, "settings": {file: text}} of one installed mod for a pack (only what exists; nothing for a manager without them)."""
    out = {}
    if mgr is None or m.get("foreign"):
        return out
    try:
        if hasattr(mgr, "option_groups"):
            opts = {g["name"]: list(g["selected"]) for g in mgr.option_groups(m["id"])}
            if opts:
                out["options"] = opts
        if hasattr(mgr, "config_files"):
            files = {}
            for rel in mgr.config_files(m["id"])[:PACK_SETTINGS_FILES]:
                text, _how = mgr.read_config(m["id"], rel)
                if len(text) <= PACK_SETTING_MAX:
                    files[rel] = text
            if files:
                out["settings"] = files
    except (ModError, OSError):
        pass
    return out


def _clean_extras(m):
    """The options and settings of a pack entry from someone else, cleaned: plain text only, sizes capped, paths that stay inside the mod."""
    out = {}
    opts = m.get("options")
    if isinstance(opts, dict):
        clean = {}
        for g, lst in list(opts.items())[:40]:
            if isinstance(g, str) and isinstance(lst, list):
                clean[_clean_text(g, 80)] = [_clean_text(o, 80) for o in lst[:60] if isinstance(o, str)]
        if clean:
            out["options"] = clean
    sets = m.get("settings")
    if isinstance(sets, dict):
        clean = {}
        for rel, text in list(sets.items())[:PACK_SETTINGS_FILES]:
            if isinstance(rel, str) and isinstance(text, str) and _REL.match(rel) and ".." not in rel.split("/") and not rel.startswith("/") \
                    and len(text) <= PACK_SETTING_MAX and "\x00" not in text:
                clean[rel] = text
        if clean:
            out["settings"] = clean
    return out


_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def is_r2_code(text):
    return bool(_UUID.match((text or "").strip()))


def parse_r2x(text):
    """(profile name, [mods]) from the export.r2x of an r2modman profile (a small YAML file)."""
    name, mods, cur, sect = "", [], None, ""
    for raw in text.replace("\r", "").split("\n"):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not raw.startswith((" ", "-")):
            key, _, val = line.partition(":")
            sect = key.strip()
            if sect == "profileName":
                name = val.strip().strip("'\"")
            continue
        if sect != "mods":
            continue
        if line.startswith("- "):
            cur = {"version": {}}
            mods.append(cur)
            line = line[2:]
        if cur is None or ":" not in line:
            continue
        k, _, v = line.partition(":")
        k, v = k.strip(), v.strip().strip("'\"")
        if k in ("major", "minor", "patch"):
            cur["version"][k] = v
        elif k in ("name", "enabled"):
            cur[k] = v
    out = []
    for m in mods:
        full = m.get("name", "")
        if "-" not in full:
            continue
        ns, nm = full.split("-", 1)
        v = m["version"]
        out.append({"source": "thunderstore", "namespace": ns, "name": nm,
                    "version": ".".join(str(v.get(x, "0")) for x in ("major", "minor", "patch")),
                    "enabled": m.get("enabled", "true").lower() != "false"})
    return name, out


def r2_profile_to_pack(text, game_id="", game_name=""):
    """A Toolbox modpack from an r2modman profile code (the code shown by r2modman's Export > Copy profile code) or the
    text of an exported profile."""
    import base64
    import io
    import zipfile
    text = (text or "").strip()
    if is_r2_code(text):
        raw = fetch(f"https://thunderstore.io/api/experimental/legacyprofile/get/{text}/").decode("utf-8", "replace").strip()
    else:
        raw = text
    if raw.startswith("#r2modman"):
        raw = raw[len("#r2modman"):]
    try:
        blob = base64.b64decode("".join(raw.split()), validate=False)
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            member = next(n for n in z.namelist() if n.endswith("export.r2x"))
            info = z.getinfo(member)
            if info.file_size > 2_000_000:
                raise ModError("This profile code is too large.")
            body = z.read(member).decode("utf-8", "replace")
    except (ValueError, StopIteration, zipfile.BadZipFile, KeyError):
        raise ModError("This is not an r2modman profile code.") from None
    name, mods = parse_r2x(body)
    if not mods:
        raise ModError("This r2modman profile has no mods in it.")
    pack = {"toolbox_modpack": 1, "kind": "thunderstore", "name": name or "r2modman profile", "game_id": game_id,
            "game_name": game_name, "created": int(time.time()), "mods": mods}
    return validate_pack(pack)


def validate_pack(data):
    """The pack, cleaned up. Anything that is not exactly what a pack looks like is refused: a pack from someone else may
    only name mods on GameBanana or Thunderstore by their id, never an address."""
    if not isinstance(data, dict) or data.get("toolbox_modpack") != 1:
        raise ModError("This is not a Toolbox modpack.")
    kind = data.get("kind")
    if kind not in PACK_KINDS:
        raise ModError("This modpack is for a game this version of the mod manager does not know.")
    mods = data.get("mods")
    if not isinstance(mods, list) or len(mods) > 500:
        raise ModError("This modpack has no mod list, or an unreasonably long one.")
    if kind == "modrinth":                                      # Minecraft: mods named by Modrinth / CurseForge id (mc_engine checks them)
        from toolbox_app import mc_engine
        return {"toolbox_modpack": 1, "kind": kind, "name": _clean_text(data.get("name"), 80) or "Modpack",
                "game_id": "minecraft", "game_name": "Minecraft",
                "created": int(data.get("created") or 0) if str(data.get("created") or 0).isdigit() else 0,
                "mods": mc_engine.validate_entries(mods), **mc_engine.pack_fields(data)}
    clean = []
    for m in mods:
        if not isinstance(m, dict):
            raise ModError("This modpack has a broken entry.")
        if kind == "thunderstore":
            if m.get("source") != "thunderstore" or not _TS_PART.match(str(m.get("namespace", ""))) or not _TS_PART.match(str(m.get("name", ""))):
                raise ModError("This modpack has an entry that is not a Thunderstore mod.")
            ver = str(m.get("version") or "")
            clean.append({"source": "thunderstore", "namespace": m["namespace"], "name": m["name"],
                          "version": ver if _VER.match(ver) else "", "enabled": m.get("enabled") is not False})
        else:
            if m.get("source") != "gamebanana" or not _NUM.match(str(m.get("id", ""))):
                raise ModError("This modpack has an entry that is not a GameBanana mod.")
            clean.append({"source": "gamebanana", "id": str(m["id"]), "name": _clean_text(m.get("name")) or f"Mod {m['id']}",
                          "version": _clean_text(m.get("version"), 40), "file": _clean_text(m.get("file"), 200),
                          "enabled": m.get("enabled") is not False, **_clean_extras(m)})
    return {"toolbox_modpack": 1, "kind": kind, "name": _clean_text(data.get("name"), 80) or "Modpack",
            "game_id": _clean_text(data.get("game_id"), 80), "game_name": _clean_text(data.get("game_name"), 120),
            "created": int(data.get("created") or 0) if str(data.get("created") or 0).isdigit() else 0, "mods": clean}


def pack_to_code(pack):
    """The pack as one piece of text: compressed JSON in URL-safe base64 behind a short marker."""
    raw = json.dumps(pack, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    body = base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii").rstrip("=")
    return PACK_PREFIX + body


def code_to_pack(text):
    """The pack inside a code (pasted with or without the marker, with line breaks or spaces in it). Raises ModError."""
    t = re.sub(r"\s+", "", str(text or ""))
    if t.startswith(PACK_PREFIX):
        t = t[len(PACK_PREFIX):]
    t = t.rstrip("=")
    if not t:
        raise ModError("Paste a modpack code first.")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", t):
        raise ModError("That is not a modpack code (it has characters a code never has).")
    try:
        comp = base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))
        d = zlib.decompressobj()
        raw = d.decompress(comp, MAX_PACK_BYTES + 1)
        if len(raw) > MAX_PACK_BYTES or d.unconsumed_tail:
            raise ModError("That code is far too big to be a modpack.")
        data = json.loads(raw.decode("utf-8"))
    except ModError:
        raise
    except (ValueError, zlib.error, UnicodeError):
        raise ModError("That code is damaged or incomplete. Copy it again, all of it.") from None
    return validate_pack(data)


def pack_to_file(pack, path):
    try:
        Path(path).write_text(json.dumps(pack, indent=1, ensure_ascii=False), encoding="utf-8")
    except OSError as e:
        raise ModError("The file could not be saved.") from e


def pack_from_file(path):
    try:
        p = Path(path)
        if p.stat().st_size > MAX_PACK_BYTES:
            raise ModError("That file is far too big to be a modpack.")
        text = p.read_text(encoding="utf-8-sig")
    except OSError as e:
        raise ModError("The file could not be read.") from e
    except UnicodeError:
        raise ModError("This is not a Toolbox modpack.") from None
    t = text.strip()
    if t.startswith(PACK_PREFIX):                              # a file that holds a code
        return code_to_pack(t)
    try:
        return validate_pack(json.loads(t))
    except ValueError:
        raise ModError("This is not a Toolbox modpack.") from None


def _apply_pack_extras(mgr, mod_id, m):
    """Put the options and settings of a pack entry into the mod just installed. Returns a few words for the report."""
    done = []
    try:
        if m.get("options") and hasattr(mgr, "set_options"):
            mgr.set_options(mod_id, m["options"])
            done.append("options")
    except ModError:
        pass
    if m.get("settings") and hasattr(mgr, "write_config"):
        n = 0
        for rel, text in m["settings"].items():
            try:
                _old, how = mgr.read_config(mod_id, rel)                  # (only files the mod itself has as settings are accepted here)
                mgr.write_config(mod_id, rel, text, how)
                n += 1
            except (ModError, OSError):
                continue
        if n:
            done.append("settings")
    return " (" + " and ".join(done) + " applied)" if done else ""


def install_pack(pack, mgr, cache_dir, say=None, progress=None):
    """Download and install every mod of a pack into `mgr` (a Deadlock, CrossWorlds or R2Profile). One mod that fails (taken
    down, no file...) does not stop the rest. Returns [{"name", "ok", "message"}]."""
    pack = validate_pack(pack)
    if pack["kind"] == "modrinth":
        from toolbox_app import mc_engine
        return mc_engine.install_pack(pack, mgr, cache_dir, say, progress)
    cache = Path(cache_dir)
    report = []
    seen_ts = set(mgr.installed_names()) if hasattr(mgr, "installed_names") else set()
    total = len(pack["mods"])
    for i, m in enumerate(pack["mods"], 1):
        label = m.get("name") or f"{m.get('namespace')}-{m.get('name')}"
        if say:
            say(f"({i}/{total}) {label}...")
        try:
            if m["source"] == "gamebanana":
                d = gb_details(m["id"])
                files = d["files"]
                if not files:
                    raise ModError("The mod has no file to download any more.")
                f = next((x for x in files if x["name"] == m.get("file")), files[0])
                dest = cache / "cache" / getattr(mgr, "key", "game") / f"{d['id']}_{safe_name(f['name'])}"
                download(f["url"], dest, progress)
                mgr.install(d["id"], d["name"], dest, d["version"], d["url"],
                            extra={"source": "gamebanana", "gb_id": str(d["id"]), "file": f["name"]})
                mod_id = str(d["id"])
            else:
                order = ts_resolve(m["namespace"], m["name"], have=seen_ts, version=m.get("version") or None)
                for pkg in order:
                    dest = cache / "cache" / "r2modman" / f"{pkg['full_name']}-{pkg['version']}.zip"
                    download(pkg["download_url"], dest, progress)
                    mgr.install_package(pkg, dest)
                    seen_ts.add(pkg["full_name"])
                mod_id = f"{m['namespace']}-{m['name']}"
            extra_note = _apply_pack_extras(mgr, mod_id, m)
            if not m.get("enabled", True):
                try:
                    mgr.set_enabled(mod_id, False)
                except ModError:
                    pass
            report.append({"name": label, "ok": True, "message": "installed" + extra_note})
        except ModError as e:
            report.append({"name": label, "ok": False, "message": str(e)})
    return report
