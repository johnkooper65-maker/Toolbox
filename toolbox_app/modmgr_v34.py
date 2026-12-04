"""Mod manager 34: Thunderstore / Nexus / modpack links, the conflict finder, notes + tags + ratings, changelogs, the update watch,
the launch-failure diagnoser and the managers of Stardew Valley (SMAPI) and Palworld.

Everything here is plain logic (no windows). The tabs in tools/modmanager.py use it."""
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from toolbox_app import modmgr_engine as me
from toolbox_app.modmgr_engine import ModError, Store, safe_name


def data_dir():
    return me.mm_log_path().parent / "modmanager"


# ================================================================== links
LINK_SCHEMES = ("ror2mm", "nxm")                   # the two web-site schemes Toolbox can take over (toolbox:// is always Toolbox's)
_GAME_RE = re.compile(r"^[a-z0-9_\-]{1,60}$")
_KEY_RE = re.compile(r"^[A-Za-z0-9_\-=%.]{1,300}$")
PACK_LINK = "toolbox://modpack"


def make_pack_link(code):
    """A toolbox:// link that opens a modpack code in the Mod manager (the person who clicks it needs Toolbox)."""
    code = str(code or "").strip()
    if not code.startswith(me.PACK_PREFIX):
        raise ModError("That is not a modpack code.")
    return f"{PACK_LINK}?c={urllib.parse.quote(code, safe='')}"


def parse_link(text):
    """What a link asks for: {"kind": "thunderstore", "namespace", "name", "version"}, {"kind": "nexus", "game", "mod_id", "file_id",
    "key", "expires", "user_id"}, {"kind": "pack", "code"} or {} when it is none of these (or looks wrong)."""
    t = str(text or "").strip().strip('"').strip()
    if not t or len(t) > 20000 or any(ord(c) < 32 for c in t):
        return {}
    low = t.lower()
    try:
        parts = urllib.parse.urlsplit(t)
    except ValueError:
        return {}
    segs = [urllib.parse.unquote(p) for p in parts.path.split("/") if p]
    if low.startswith("ror2mm://"):                     # ror2mm://v1/install/thunderstore.io/Namespace/Name/1.2.3/
        if len(segs) >= 5 and segs[0] == "install" and segs[1].lower() == "thunderstore.io":
            ns, name, ver = segs[2], segs[3], segs[4]
            if me._TS_PART.match(ns) and me._TS_PART.match(name) and me._VER.match(ver):
                return {"kind": "thunderstore", "namespace": ns, "name": name, "version": ver}
        return {}
    if parts.scheme in ("http", "https") and parts.netloc.lower() in ("thunderstore.io", "www.thunderstore.io"):
        if len(segs) >= 4 and segs[0] == "package" and segs[1] == "download":           # /package/download/NS/NAME/VER/
            ns, name, ver = segs[2], segs[3], segs[4] if len(segs) > 4 else ""
            if me._TS_PART.match(ns) and me._TS_PART.match(name):
                return {"kind": "thunderstore", "namespace": ns, "name": name, "version": ver if me._VER.match(ver) else ""}
        if len(segs) >= 5 and segs[0] == "c" and segs[2] == "p":                          # /c/<community>/p/NS/NAME/
            if me._TS_PART.match(segs[3]) and me._TS_PART.match(segs[4]):
                return {"kind": "thunderstore", "namespace": segs[3], "name": segs[4], "version": ""}
        if len(segs) >= 3 and segs[0] == "package" and me._TS_PART.match(segs[1]) and me._TS_PART.match(segs[2]):
            return {"kind": "thunderstore", "namespace": segs[1], "name": segs[2], "version": ""}
        return {}
    if low.startswith("nxm://"):                        # nxm://stardewvalley/mods/1915/files/12345?key=..&expires=..&user_id=..
        game = parts.netloc.lower()
        if _GAME_RE.match(game) and len(segs) == 4 and segs[0] == "mods" and segs[2] == "files" and segs[1].isdigit() and segs[3].isdigit():
            q = urllib.parse.parse_qs(parts.query)
            key = (q.get("key") or [""])[0]
            exp = (q.get("expires") or [""])[0]
            if (key and not _KEY_RE.match(key)) or (exp and not exp.isdigit()):
                return {}
            return {"kind": "nexus", "game": game, "mod_id": segs[1], "file_id": segs[3], "key": key, "expires": exp,
                    "user_id": (q.get("user_id") or [""])[0] if (q.get("user_id") or [""])[0].isdigit() else ""}
        return {}
    if low.startswith("toolbox://modpack"):
        code = (urllib.parse.parse_qs(parts.query).get("c") or [""])[0]
        if code.startswith(me.PACK_PREFIX) and len(code) <= me.MAX_PACK_BYTES * 2:
            return {"kind": "pack", "code": code}
        return {}
    return {}


def link_arg(argv):
    """The link after --mod-link in the program's arguments, or ''."""
    try:
        i = list(argv).index("--mod-link")
    except ValueError:
        return ""
    return str(argv[i + 1]).strip() if i + 1 < len(argv) else ""


def link_command(exe=None):
    """What Windows runs for a link: the Toolbox .exe, or pythonw + main.py when running from the source."""
    if exe:
        return '"%s" --mod-link "%%1"' % exe
    from toolbox_app import system
    target, args = system.app_launch_parts()
    return '"%s" %s--mod-link "%%1"' % (target, args + " " if args else "")


def _key_path(scheme):
    return r"Software\Classes\%s" % scheme


def links_registered(scheme, winreg_mod=None):
    """Is this scheme handled by this Toolbox now?"""
    try:
        wr = winreg_mod or __import__("winreg")
        with wr.OpenKey(wr.HKEY_CURRENT_USER, _key_path(scheme) + r"\shell\open\command") as k:
            return "--mod-link" in str(wr.QueryValue(k, ""))
    except (OSError, ImportError, AttributeError):
        return False


def register_link(scheme, exe=None, winreg_mod=None, state_file=None):
    """Make links of this scheme (ror2mm / nxm) open in Toolbox (this user only). What opened them before is remembered, so
    unregister_link can give it back. True when it was done."""
    if scheme not in LINK_SCHEMES:
        raise ModError("Unknown kind of link.")
    wr = winreg_mod
    if wr is None:
        if not sys.platform.startswith("win"):
            return False
        wr = __import__("winreg")
    state_file = Path(state_file) if state_file else data_dir() / "link_handlers.json"
    try:
        prev = ""
        try:
            with wr.OpenKey(wr.HKEY_CURRENT_USER, _key_path(scheme) + r"\shell\open\command") as k:
                prev = str(wr.QueryValue(k, ""))
        except OSError:
            prev = ""
        if "--mod-link" not in prev:
            saved = _read_json(state_file, {})
            saved[scheme] = prev
            _write_json(state_file, saved)
        with wr.CreateKey(wr.HKEY_CURRENT_USER, _key_path(scheme)) as k:
            wr.SetValue(k, "", wr.REG_SZ, "URL:%s" % ("Nexus Mods link" if scheme == "nxm" else "Thunderstore link"))
            wr.SetValueEx(k, "URL Protocol", 0, wr.REG_SZ, "")
        with wr.CreateKey(wr.HKEY_CURRENT_USER, _key_path(scheme) + r"\shell\open\command") as k:
            wr.SetValue(k, "", wr.REG_SZ, link_command(exe))
        return True
    except OSError:
        return False


def unregister_link(scheme, winreg_mod=None, state_file=None):
    """Stop taking this scheme: what handled it before comes back (or the entry is removed when nothing did)."""
    wr = winreg_mod
    if wr is None:
        if not sys.platform.startswith("win"):
            return False
        wr = __import__("winreg")
    state_file = Path(state_file) if state_file else data_dir() / "link_handlers.json"
    saved = _read_json(state_file, {})
    prev = str(saved.get(scheme) or "")
    try:
        if prev:
            with wr.CreateKey(wr.HKEY_CURRENT_USER, _key_path(scheme) + r"\shell\open\command") as k:
                wr.SetValue(k, "", wr.REG_SZ, prev)
        else:
            for sub in (r"\shell\open\command", r"\shell\open", r"\shell", ""):
                try:
                    wr.DeleteKey(wr.HKEY_CURRENT_USER, _key_path(scheme) + sub)
                except OSError:
                    pass
        saved.pop(scheme, None)
        _write_json(state_file, saved)
        return True
    except OSError:
        return False


def ts_communities_of(namespace, name, getter=None):
    """The Thunderstore communities (games) a package is listed in."""
    data = (getter or me.get_json)(f"{me.TS}/api/experimental/package/{namespace}/{name}/")
    out = []
    for c in (data.get("community_listings") or []) if isinstance(data, dict) else []:
        if isinstance(c, dict) and c.get("community_identifier"):
            out.append(str(c["community_identifier"]))
    return out


NEXUS_API = "https://api.nexusmods.com/v1"
NEXUS_GAMES = {"stardewvalley": "stardew", "palworld": "palworld"}       # Nexus game name -> the tab that can install for it


def nexus_download_info(link, api_key, fetcher=None):
    """The download address Nexus gives for a "Mod Manager Download" link: {"url", "name"}. Needs the person's own Nexus API key."""
    if not api_key:
        raise ModError("Add your Nexus Mods API key first (Settings > Your data), then press Mod Manager Download on the site again.")
    q = {}
    if link.get("key") and link.get("expires"):
        q = {"key": link["key"], "expires": link["expires"]}
    url = f"{NEXUS_API}/games/{link['game']}/mods/{link['mod_id']}/files/{link['file_id']}/download_link.json"
    if q:
        url += "?" + urllib.parse.urlencode(q)
    if fetcher is None:
        def fetcher(u):
            req = urllib.request.Request(u, headers={"apikey": api_key, "User-Agent": me.USER_AGENT, "Accept": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return json.loads(r.read(1 << 20).decode("utf-8", "replace"))
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    raise ModError("Nexus Mods did not accept the download. The link may have expired (press Mod Manager Download "
                                   "again), or your API key is wrong, or the file needs a Nexus Premium account.") from e
                raise ModError(f"Nexus Mods answered with an error ({e.code}).") from e
            except (urllib.error.URLError, OSError, ValueError) as e:
                raise ModError("Could not reach Nexus Mods.") from e
    data = fetcher(url)
    first = data[0] if isinstance(data, list) and data else None
    if not isinstance(first, dict) or not str(first.get("URI", "")).startswith("https://"):
        raise ModError("Nexus Mods did not give a download address.")
    return {"url": first["URI"], "name": str(first.get("name") or "")}


# ================================================================== small JSON helpers
def _read_json(path, default):
    try:
        v = json.loads(Path(path).read_text(encoding="utf-8"))
        return v if isinstance(v, type(default)) else default
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(path)


# ================================================================== notes, tags, ratings and own pictures
def mod_key(mgr, mod_id):
    tag = hashlib.sha1(str(Path(mgr.root)).lower().encode("utf-8", "replace")).hexdigest()[:8]
    return f"{mgr.key}|{tag}|{mod_id}"


class Notes:
    """What the person wrote about each mod: a note, tags, a rating of 1-5 stars and their own pictures (paths)."""
    MAX_NOTE, MAX_TAGS, MAX_TAG, MAX_PICS = 4000, 12, 30, 12

    def __init__(self, path=None):
        self.path = Path(path) if path else data_dir() / "notes.json"
        self.data = _read_json(self.path, {})

    def get(self, key):
        d = self.data.get(key) or {}
        return {"note": str(d.get("note") or ""), "tags": list(d.get("tags") or []), "rating": int(d.get("rating") or 0),
                "pictures": list(d.get("pictures") or [])}

    @staticmethod
    def clean_tags(tags):
        if isinstance(tags, str):
            tags = re.split(r"[,;\n]", tags)
        out = []
        for t in tags:
            t = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f]", " ", str(t))).strip().lower()[:Notes.MAX_TAG]
            if t and t not in out:
                out.append(t)
        return out[:Notes.MAX_TAGS]

    def set(self, key, note=None, tags=None, rating=None, pictures=None):
        d = self.get(key)
        if note is not None:
            d["note"] = str(note)[:self.MAX_NOTE]
        if tags is not None:
            d["tags"] = self.clean_tags(tags)
        if rating is not None:
            d["rating"] = max(0, min(5, int(rating)))
        if pictures is not None:
            d["pictures"] = [str(p) for p in pictures][:self.MAX_PICS]
        if d == {"note": "", "tags": [], "rating": 0, "pictures": []}:
            self.data.pop(key, None)
        else:
            self.data[key] = d
        _write_json(self.path, self.data)
        return d

    def forget(self, key):
        if self.data.pop(key, None) is not None:
            _write_json(self.path, self.data)

    def search_text(self, key):
        d = self.get(key)
        return " ".join([d["note"], " ".join(d["tags"]), ("%d stars" % d["rating"]) if d["rating"] else ""]).lower()

    def all_tags(self, prefix):
        seen = []
        for k, d in self.data.items():
            if k.startswith(prefix):
                for t in d.get("tags") or []:
                    if t not in seen:
                        seen.append(t)
        return sorted(seen)


def stars(n):
    n = max(0, min(5, int(n or 0)))
    return "★" * n + "☆" * (5 - n)


# ================================================================== changelogs
def _plain(text, limit=12000):
    text = re.sub(r"<[^>]+>", "", str(text or ""))
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:limit]


def ts_changelog(namespace, name, version="", getter=None):
    get = getter or me.get_json
    if not version:
        version = str((get(f"{me.TS}/api/experimental/package/{namespace}/{name}/").get("latest") or {}).get("version_number") or "")
    if not version:
        return ""
    data = get(f"{me.TS}/api/experimental/package/{namespace}/{name}/{version}/changelog/")
    return _plain((data or {}).get("markdown") if isinstance(data, dict) else "")


def gb_changelog(mod_id, getter=None, limit=12):
    data = (getter or me.get_json)(f"{me.GB}/Mod/{int(mod_id)}/Updates?_nPage=1&_nPerpage={limit}")
    out = []
    for r in (data.get("_aRecords") if isinstance(data, dict) else None) or []:
        if not isinstance(r, dict):
            continue
        head = " ".join(x for x in (str(r.get("_sVersion") or ""), str(r.get("_sName") or "")) if x).strip() or "Update"
        when = me.date_label(r["_tsDateAdded"]) if isinstance(r.get("_tsDateAdded"), (int, float)) else ""
        lines = [f"{head}" + (f"  ({when})" if when else "")]
        for c in r.get("_aChangeLog") or []:
            if isinstance(c, dict) and c.get("text"):
                lines.append(f"  - {str(c.get('cat') or '').strip()}: {c['text']}".replace(": ", ": ", 1) if c.get("cat") else f"  - {c['text']}")
        if len(lines) == 1 and r.get("_sText"):
            lines.append("  " + _plain(r["_sText"], 600))
        out.append("\n".join(lines))
    return _plain("\n\n".join(out))


def changelog_for(entry, getter=None):
    """The change history of an installed mod from the site it came from ("" when the site has none)."""
    entry = entry or {}
    try:
        if entry.get("source") == "gamebanana" and str(entry.get("gb_id") or "").isdigit():
            return gb_changelog(entry["gb_id"], getter)
        full = str(entry.get("id") or "")
        if not entry.get("source") and "-" in full and not full.startswith(("import-", "found-")):
            ns, name = full.split("-", 1)
            return ts_changelog(ns, name, "", getter)
    except ModError:
        return ""
    return ""


# ================================================================== conflicts
def vpk_files(path, limit=200000):
    """The names of the files inside a Source 2 .vpk (the *_dir.vpk file lists them all). An empty set when it can't be read."""
    try:
        with open(path, "rb") as f:
            head = f.read(28)
            if len(head) < 12 or struct.unpack("<I", head[:4])[0] != 0x55AA1234:
                return set()
            ver = struct.unpack("<I", head[4:8])[0]
            tree = struct.unpack("<I", head[8:12])[0]
            if ver not in (1, 2) or tree <= 0 or tree > 256 * 1024 * 1024:
                return set()
            f.seek(12 if ver == 1 else 28)
            data = f.read(tree)
    except OSError:
        return set()
    pos, out = 0, set()

    def string():
        nonlocal pos
        end = data.find(b"\0", pos)
        if end < 0:
            raise ValueError
        s = data[pos:end].decode("utf-8", "replace")
        pos = end + 1
        return s
    try:
        while True:
            ext = string()
            if not ext:
                break
            while True:
                folder = string()
                if not folder:
                    break
                while True:
                    name = string()
                    if not name:
                        break
                    pos += 18 + struct.unpack("<H", data[pos + 4:pos + 6])[0]       # CRC, preload size, archive, offset, length, end mark; + preload bytes
                    full = folder.strip()
                    path_s = (f"{full}/" if full else "") + name.strip() + ("." + ext.strip() if ext.strip() else "")
                    out.add(path_s.lower())
                    if len(out) >= limit:
                        return out
    except (ValueError, struct.error, IndexError):
        pass
    return out


_SKIP_PATH = re.compile(r"(^|/)(manifest\.json|icon\.png|readme(\.[a-z]+)?|license(\.[a-z]+)?|changelog(\.[a-z]+)?|thumbs\.db|desktop\.ini)$", re.I)


def mod_paths(mgr, m):
    """The things a mod puts in the game that another mod could also put there, as lower-case relative paths."""
    out = set()
    if getattr(mgr, "key", "") == "deadlock":
        for f in m.get("files") or []:
            for p in (mgr.addons / f, me._off(mgr.addons / f)):
                if p.is_file():
                    out |= vpk_files(p)
                    break
        return out
    for f in m.get("files") or []:
        rel = str(f).replace("\\", "/").lower()
        if rel.endswith((".old", ".disabled")):
            rel = rel.rsplit(".", 1)[0]
        if not _SKIP_PATH.search(rel):
            out.add(rel)
    return out


def _winner_rank(mgr, mods):
    """{mod id: rank}: the lowest rank wins. Deadlock reads its pak files in number order (first = wins, the same as the load-order
    window); everywhere else the mod that was installed last has put its file there last."""
    if getattr(mgr, "key", "") == "deadlock":
        from toolbox_app import modmgr_extras
        return {r["id"]: i for i, r in enumerate(modmgr_extras.load_order(mgr))}
    order = sorted(mods, key=lambda m: -(m.get("installed") or 0))
    return {str(m["id"]): i for i, m in enumerate(order)}


def find_conflicts(mgr, include_off=False):
    """Mods that put the same thing in the game. [{"a": mod, "b": mod, "paths": [...], "winner": id, "loser": id}] (one entry per pair),
    biggest clash first. A mod that is switched off does not clash unless include_off."""
    mods = [m for m in mgr.installed() if not m.get("foreign") and not m.get("missing") and (include_off or m.get("enabled", True))]
    owners = {}
    for m in mods:
        for p in mod_paths(mgr, m):
            owners.setdefault(p, []).append(m)
    rank = _winner_rank(mgr, mods)
    pairs = {}
    for p, ms in owners.items():
        if len(ms) < 2:
            continue
        ms = sorted(ms, key=lambda m: rank.get(str(m["id"]), 10 ** 6))
        for i in range(len(ms)):
            for j in range(i + 1, len(ms)):
                key = (str(ms[i]["id"]), str(ms[j]["id"]))
                e = pairs.setdefault(key, {"a": ms[i], "b": ms[j], "paths": [], "winner": key[0], "loser": key[1]})
                e["paths"].append(p)
    out = list(pairs.values())
    for e in out:
        e["paths"].sort()
    out.sort(key=lambda e: (-len(e["paths"]), str(e["a"].get("name"))))
    return out


def can_reorder(mgr):
    return getattr(mgr, "key", "") == "deadlock"


def order_with_winner_first(mgr, winner_id, loser_id):
    """The load order (ids, first = wins) in which `winner_id` is read before `loser_id` (Deadlock). Everything else keeps its place."""
    from toolbox_app import modmgr_extras
    ids = [r["id"] for r in modmgr_extras.load_order(mgr)]
    winner_id, loser_id = str(winner_id), str(loser_id)
    if winner_id not in ids or loser_id not in ids:
        raise ModError("One of the mods has no place in the load order (its files are not all there).")
    ids.remove(winner_id)
    ids.insert(ids.index(loser_id), winner_id)
    return ids


def make_winner(mgr, winner_id, loser_id):
    """Put the winner before the loser in Deadlock's load order. Returns the number of files renamed."""
    from toolbox_app import modmgr_extras
    return modmgr_extras.apply_order(mgr, order_with_winner_first(mgr, winner_id, loser_id))


def conflict_text(conflicts, reorder=False):
    if not conflicts:
        return "No two mods put the same thing in the game."
    lines = []
    for e in conflicts:
        n = len(e["paths"])
        ex = ", ".join(e["paths"][:3]) + (" ..." if n > 3 else "")
        lines.append(f"{e['a'].get('name')} and {e['b'].get('name')} both change {n} thing{'s' if n != 1 else ''} ({ex}). "
                     f"{e['a'].get('name')} wins." + ("" if reorder else " (The one installed last wins.)"))
    return "\n\n".join(lines)


# ================================================================== the launch-failure diagnoser
LOG_TAIL = 400_000


def _newest(paths):
    best, when = None, -1.0
    for p in paths:
        try:
            if p.is_file() and p.stat().st_mtime > when:
                best, when = p, p.stat().st_mtime
        except OSError:
            continue
    return best


def _unreal_logs(local=None):
    base = Path(local or os.environ.get("LOCALAPPDATA") or "")
    out = []
    try:
        for d in base.iterdir():
            out += list((d / "Saved" / "Logs").glob("*.log")) if (d / "Saved" / "Logs").is_dir() else []
    except OSError:
        pass
    return out


def log_candidates(mgr, env=None):
    """Where the game and its mod loader write what went wrong, for this manager. [Path, ...] (some may not exist)."""
    env = env if env is not None else os.environ
    root, key = Path(mgr.root), getattr(mgr, "key", "")
    appdata = Path(env.get("APPDATA") or "")
    local = env.get("LOCALAPPDATA") or ""
    if key == "deadlock":
        return [root / "game" / "citadel" / "console.log", root / "game" / "bin" / "win64" / "console.log"]
    if key == "stardew":
        return [appdata / "StardewValley" / "ErrorLogs" / "SMAPI-latest.txt", appdata / "StardewValley" / "ErrorLogs" / "SMAPI-crash.txt"]
    if key == "palworld":
        return [root / "Pal" / "Binaries" / "Win64" / "UE4SS.log", root / "Pal" / "Binaries" / "Win64" / "ue4ss" / "UE4SS.log"] + _unreal_logs(local)
    if key == "crossworlds":
        return _unreal_logs(local)
    if key == "r2modman":
        lovely = list((root / "mods" / "lovely" / "log").glob("*.log")) if (root / "mods" / "lovely" / "log").is_dir() else []
        return [root / "BepInEx" / "LogOutput.log", root / "MelonLoader" / "Latest.log", root / "BepInEx" / "ErrorLog.log"] + lovely
    return []


def read_log(mgr, since=0.0, env=None):
    """(text, path) of the newest log of the game, only when it was written after `since` (the time the game was started)."""
    p = _newest(log_candidates(mgr, env))
    if p is None:
        return "", None
    try:
        if p.stat().st_mtime < since:
            return "", p
        size = p.stat().st_size
        with open(p, "rb") as f:
            if size > LOG_TAIL:
                f.seek(size - LOG_TAIL)
            return f.read().decode("utf-8", "replace"), p
    except OSError:
        return "", p


def _tokens(m):
    toks = set()
    name = str(m.get("name") or "")
    full = str(m.get("id") or "")
    for t in (name, name.replace(" ", ""), full.split("-", 1)[-1], full, str(m.get("uid") or "")):
        t = t.strip().lower()
        if len(t) >= 4:
            toks.add(t)
    for f in m.get("files") or []:
        stem = Path(str(f)).stem.lower()
        if len(stem) >= 5 and not stem.startswith("pak"):
            toks.add(stem)
        for part in str(f).replace("\\", "/").split("/"):
            part = part.lstrip(".").lower()
            if len(part) >= 5 and "." not in part and part not in ("plugins", "config", "patchers", "mods", "scripts"):
                toks.add(part)
    return toks


def _blame(text, mods):
    low = text.lower()
    return [m for m in mods if any(t in low for t in _tokens(m))]


# (pattern, title, explanation); the pattern is searched in every log line (case does not matter)
_RULES = [
    (r"could not load \[(?P<who>[^\]]+)\] because it has missing dependencies: (?P<what>.+)", "A mod is missing something it needs",
     "{who} needs {what}, and that is not installed. Install it (or turn {who} off)."),
    (r"(could not load|failed to load|error loading) (plugin )?\[(?P<who>[^\]]+)\]", "A mod could not be loaded",
     "{who} could not be loaded. It may be made for a different version of the game or of its mod loader."),
    (r"could not load file or assembly '(?P<what>[^',]+)", "A file a mod needs is missing",
     "A mod needs '{what}'. That is usually another mod it depends on, or the mod is for a different game version."),
    (r"(missingmethodexception|missingfieldexception|typeloadexception|reflectiontypeloadexception|methodaccessexception)", "A mod does not match the game's version",
     "A mod was made for another version of the game (or of a mod it builds on), so part of it does not exist here. Update it, or turn it off."),
    (r"^\s*-?\s*(?P<who>[^:\n]{3,80}?) because (?P<what>(it |its |a |requires |needs |this |the ).{3,200})$", "SMAPI skipped a mod",
     "SMAPI did not load {who} because {what}"),
    (r"(?P<who>[^\n]{3,60}) (requires|needs) (smapi|stardew valley|a newer version of smapi) (?P<what>[^\n]{0,60})", "A mod needs a newer SMAPI or game",
     "{who} needs a different version of SMAPI or the game ({what}). Update SMAPI, or update/remove the mod."),
    (r"(failed to (mount|load|open)|unable to (load|mount|open)|cannot open|corrupt).{0,60}\.(vpk|pak)\b", "A mod's file is broken",
     "The game could not read a mod file (.vpk / .pak). It may be damaged or from another game version. Reinstall or remove that mod."),
    (r"(?P<what>attempt to (index|call|compare|perform arithmetic on|concatenate) [^\n]{3,80})", "A script mod crashed",
     "A Lua mod crashed ({what}). It is usually out of date for the game or for another mod."),
    (r"failed to (load|start) (lua )?mod", "A script mod could not start",
     "A UE4SS script mod did not start. It may be for another game version, or its framework is missing."),
    (r"(access violation|segmentation fault|stack overflow|fatal error|unhandled exception)", "The game crashed",
     "The game crashed hard. If it started after adding mods, turn off the newest ones first."),
    (r"(out of memory|outofmemoryexception|bad_alloc)", "The game ran out of memory",
     "The game ran out of memory. Close other programs, or turn off big texture / model mods."),
]
_COMPILED = [(re.compile(p, re.I), t, e) for p, t, e in _RULES]


def diagnose(text, mods=(), limit=8):
    """Read a game log and say what went wrong in plain words. [{"title","detail","mods":[installed mod dicts],"line"}], the most
    specific first. The mods named are the installed ones whose name / file names appear in the line or just under it."""
    lines = str(text or "").replace("\r", "").split("\n")
    mods = [m for m in mods if not m.get("foreign")]
    found, seen = [], set()
    for i, line in enumerate(lines):
        if len(line) > 1000:
            line = line[:1000]
        for n, (rx, title, tmpl) in enumerate(_COMPILED):
            mt = rx.search(line)
            if not mt:
                continue
            g = {k: (v or "").strip() for k, v in mt.groupdict().items()}
            g.setdefault("who", "A mod")
            g.setdefault("what", "something")
            context = " ".join(lines[i:i + 8])
            who = _blame(g["who"] if g["who"] != "A mod" else context, mods)
            if not who and g["who"] == "A mod":
                who = []
            detail = tmpl.format(who=g["who"] or "A mod", what=g["what"])
            key = (title, tuple(str(m["id"]) for m in who), g["who"], g["what"])
            if key in seen:
                break
            seen.add(key)
            found.append({"title": title, "detail": detail, "mods": who, "line": line.strip()[:300], "rank": n, "at": i})
            break
    found.sort(key=lambda f: (0 if f["mods"] else 1, f["rank"] if f["rank"] < 9 else 9, f["at"]))
    return found[:limit]


def diagnosis_text(findings):
    if not findings:
        return ("The game's log does not say what went wrong. Try turning mods off (the newest ones first) until it starts, or "
                "use a profile with fewer mods.")
    out = []
    for f in findings:
        names = ", ".join(str(m.get("name")) for m in f["mods"])
        out.append(f"{f['title']}" + (f" ({names})" if names else "") + f"\n{f['detail']}")
    return "\n\n".join(out)


def suspects(findings):
    """The installed mods the findings point at (each once), in the order they were found."""
    out, seen = [], set()
    for f in findings:
        for m in f["mods"]:
            if str(m["id"]) not in seen:
                seen.add(str(m["id"]))
                out.append(m)
    return out


def failed_start(started, ended, waited_for_process, quick=120.0):
    """Did the game stop so early (or never appear) that a log should be looked at?"""
    return (not waited_for_process) or (ended - started) < quick


# ================================================================== games that are managed in their own folder: Stardew Valley and Palworld
MANIFEST = "manifest.json"
STARDEW_STEAM, PALWORLD_STEAM = 413150, 1623730


def _copy_tree(src, dst, written, base):
    for f in sorted(Path(src).rglob("*")):
        if f.is_file():
            target = Path(dst) / f.relative_to(src)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, target)
            written.append(target.relative_to(base).as_posix())


def _manifest(folder):
    for n in (MANIFEST, "Manifest.json"):
        p = Path(folder) / n
        if p.is_file():
            try:
                text = p.read_text(encoding="utf-8-sig", errors="replace")
                text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)                                  # SMAPI manifests may hold comments
                text = re.sub(r"(?m)^\s*//.*$", "", text)
                text = re.sub(r",(\s*[}\]])", r"\1", text)                                        # ... and trailing commas
                data = json.loads(text)
                return data if isinstance(data, dict) else {}
            except (OSError, ValueError):
                return {}
    return {}


class _Direct:
    """A game whose mods go into the game's own folder. The base: the list, backups and conflict names."""
    key = ""
    name = ""

    def __init__(self, game_dir, store_path):
        self.root = Path(game_dir)
        self.store = Store(store_path)

    def valid(self):
        raise NotImplementedError

    def conflicts(self):
        out = {}
        try:
            for e in find_conflicts(self):
                for me_, other in ((e["a"], e["b"]), (e["b"], e["a"])):
                    names = out.setdefault(str(me_["id"]), [])
                    if str(other.get("name")) not in names:
                        names.append(str(other.get("name")))
        except (OSError, ModError):
            pass
        return out

    def installed_names(self):
        return {str(m["id"]) for m in self.store.mods}

    def scan_folder(self):
        owned = {str(f).replace("\\", "/") for m in self.store.mods for f in m.get("files", [])}
        return self.root, owned

    def backup_extra(self, mod_id):
        return {}


class Stardew(_Direct):
    """Stardew Valley with SMAPI: every mod is a folder (with a manifest.json) in <game>/Mods. SMAPI skips folders whose name starts
    with a dot, so that is how a mod is switched off."""
    key = "stardew"
    name = "Stardew Valley"
    BUNDLED = {"consolecommands", "errorhandler", "savebackup"}          # the mods SMAPI itself brings

    @property
    def mods_dir(self):
        return self.root / "Mods"

    def valid(self):
        return any((self.root / n).is_file() for n in ("Stardew Valley.exe", "StardewValley.exe", "StardewValley", "Stardew Valley"))

    def smapi_exe(self):
        for n in ("StardewModdingAPI.exe", "StardewModdingAPI"):
            if (self.root / n).is_file():
                return self.root / n
        return None

    @staticmethod
    def find_mod_dirs(top, depth=5):
        """Folders of an unpacked download that hold a manifest.json (the outermost ones). [(path, folder name)]; a manifest at the very top
        gives the top folder itself with the name ''."""
        top = Path(top)
        if (top / MANIFEST).is_file() or (top / "Manifest.json").is_file():
            return [(top, "")]
        out = []

        def walk(d, level):
            if level > depth:
                return
            try:
                kids = sorted(p for p in d.iterdir() if p.is_dir() and p.name.lower() != "__macosx")
            except OSError:
                return
            for k in kids:
                if (k / MANIFEST).is_file() or (k / "Manifest.json").is_file():
                    out.append((k, k.name))
                else:
                    walk(k, level + 1)
        walk(top, 1)
        return out

    def _on(self, folder):
        return self.mods_dir / folder

    def _off_dir(self, folder):
        return self.mods_dir / ("." + folder)

    def install(self, mod_id, name, archive, version="", url="", extra=None, consume=False):
        if not self.valid():
            raise ModError("That is not the Stardew Valley folder (the game's program is not in it).")
        mod_id = str(mod_id)
        tmp = Path(tempfile.mkdtemp(prefix="modmgr_"))
        try:
            me.extract(archive, tmp, consume=consume)
            found = self.find_mod_dirs(tmp)
            if not found:
                raise ModError("This does not look like a Stardew Valley mod: no manifest.json was found in it. SMAPI mods always have one.")
            old = self.store.get(mod_id) or {}
            mine = set(old.get("dirs") or [])
            plan = []
            for src, folder in found:
                folder = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", folder or name).strip(" .") or "mod"       # (the folder's own name is kept: "[CP] Pack" stays)
                if folder.lower() in self.BUNDLED:
                    continue
                for d in (self._on(folder), self._off_dir(folder)):
                    if d.exists() and f"Mods/{folder}" not in mine:
                        raise ModError(f"A folder called {folder} is already in the Mods folder and is not from this manager. Remove it "
                                       "first, or import this mod under another name.")
                plan.append((src, folder))
            if not plan:
                raise ModError("Only SMAPI's own mods were found in that.")
            me._keep_old_version(self, mod_id)
            self.remove(mod_id, quiet=True)
            files, dirs, first = [], [], {}
            for src, folder in plan:
                _copy_tree(src, self._on(folder), files, self.root)
                dirs.append(f"Mods/{folder}")
                first = first or _manifest(src)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        entry = {"id": mod_id, "name": name or str(first.get("Name") or mod_id), "version": version or str(first.get("Version") or ""),
                 "url": url, "files": files, "dirs": dirs, "enabled": True, "installed": int(time.time()), "kind": "smapi",
                 "uid": str(first.get("UniqueID") or ""), "update_keys": [str(k) for k in (first.get("UpdateKeys") or []) if isinstance(k, str)][:6],
                 "author": str(first.get("Author") or "")}
        entry.update(extra or {})
        self.store.put(entry)
        return entry

    def _dir_state(self, rel):
        folder = rel.split("/", 1)[1] if "/" in rel else rel
        if self._on(folder).is_dir():
            return "on", self._on(folder)
        if self._off_dir(folder).is_dir():
            return "off", self._off_dir(folder)
        return "missing", None

    def installed(self):
        out = []
        for m in self.store.mods:
            states = [self._dir_state(d)[0] for d in m.get("dirs") or []]
            m = dict(m)
            m["enabled"] = "on" in states
            m["missing"] = bool(states) and all(s == "missing" for s in states)
            out.append(m)
        return out

    def set_enabled(self, mod_id, on):
        m = self.store.get(mod_id)
        if not m:
            raise ModError("That mod is not in the list.")
        for rel in m.get("dirs") or []:
            folder = rel.split("/", 1)[1]
            a, b = (self._off_dir(folder), self._on(folder)) if on else (self._on(folder), self._off_dir(folder))
            try:
                if a.is_dir() and not b.exists():
                    a.rename(b)
            except OSError as e:
                raise ModError("The folder could not be renamed. Close the game and try again.") from e
        m["enabled"] = bool(on)
        self.store.save()

    def remove(self, mod_id, quiet=False):
        m = self.store.get(mod_id)
        if not m:
            if quiet:
                return
            raise ModError("That mod is not in the list.")
        for rel in m.get("dirs") or []:
            folder = rel.split("/", 1)[1]
            for d in (self._on(folder), self._off_dir(folder)):
                try:
                    if d.is_dir():
                        shutil.rmtree(d)
                except OSError as e:
                    raise ModError("A folder of this mod could not be deleted. Close the game and try again.") from e
        self.store.drop(mod_id)

    def backup_files(self, mod_id):
        out = []
        for rel in (self.store.get(mod_id) or {}).get("dirs") or []:
            _s, d = self._dir_state(rel)
            if d is not None:
                for f in sorted(d.rglob("*")):
                    if f.is_file():
                        out.append(("root", f.relative_to(self.root).as_posix(), f))
        return out

    def adopt_existing(self):
        """Mods already in the Mods folder (put there by hand, or by another tool) are added to the list. Returns how many."""
        if not self.mods_dir.is_dir():
            return 0
        known = {d for m in self.store.mods for d in (m.get("dirs") or [])}
        added = 0
        for d in sorted(self.mods_dir.iterdir()):
            if not d.is_dir():
                continue
            on = not d.name.startswith(".")
            folder = d.name.lstrip(".")
            if f"Mods/{folder}" in known or folder.lower() in self.BUNDLED or not (_manifest(d) or (d / MANIFEST).is_file()):
                continue
            man = _manifest(d)
            files = [f.relative_to(self.root).as_posix() for f in sorted(d.rglob("*")) if f.is_file()]
            self.store.mods.append({"id": f"found-{folder}", "name": str(man.get("Name") or folder), "version": str(man.get("Version") or ""),
                                    "url": "", "files": files, "dirs": [f"Mods/{folder}"], "enabled": on, "source": "found", "kind": "smapi",
                                    "uid": str(man.get("UniqueID") or ""), "author": str(man.get("Author") or ""),
                                    "update_keys": [str(k) for k in (man.get("UpdateKeys") or []) if isinstance(k, str)][:6],
                                    "installed": int(d.stat().st_mtime)})
            added += 1
        if added:
            self.store.save()
        return added

    def needs(self, mod_id):
        """The UniqueIDs a mod's manifest says it needs that no installed mod has (and that are not SMAPI's own)."""
        m = self.store.get(mod_id) or {}
        have = {str(x.get("uid") or "").lower() for x in self.store.mods}
        out = []
        for rel in m.get("dirs") or []:
            _s, d = self._dir_state(rel)
            for dep in (_manifest(d).get("Dependencies") or []) if d else []:
                if isinstance(dep, dict) and dep.get("UniqueID") and dep.get("IsRequired", True) is not False:
                    uid = str(dep["UniqueID"])
                    if uid.lower() not in have and not uid.lower().startswith("smapi.") and uid not in out:
                        out.append(uid)
        return out


class Palworld(_Direct):
    """Palworld: .pak mods go in Pal/Content/Paks/~mods (and LogicMods), script mods in the UE4SS Mods folder. Switching a mod off
    renames its files / folder to end in .disabled."""
    key = "palworld"
    name = "Palworld"
    PAK_EXTS = (".pak", ".ucas", ".utoc", ".sig")

    def valid(self):
        return (self.root / "Pal" / "Content").is_dir() or (self.root / "Pal" / "Binaries").is_dir() or (self.root / "Palworld.exe").is_file()

    @property
    def win64(self):
        return self.root / "Pal" / "Binaries" / "Win64"

    @property
    def paks(self):
        return self.root / "Pal" / "Content" / "Paks"

    @property
    def ue4ss_mods(self):
        return (self.win64 / "ue4ss" / "Mods") if (self.win64 / "ue4ss").is_dir() else (self.win64 / "Mods")

    def ue4ss_installed(self):
        return any((self.win64 / n).is_file() for n in ("UE4SS.dll", "ue4ss/UE4SS.dll", "dwmapi.dll")) and (
            (self.win64 / "ue4ss").is_dir() or (self.win64 / "Mods").is_dir())

    @staticmethod
    def _is_script_mod(d):
        return (d / "Scripts").is_dir() or (d / "dlls").is_dir() or (d / "enabled.txt").is_file() or (d / "main.lua").is_file()

    def plan(self, top):
        """Where the files of an unpacked mod go: [(source file, destination relative to the game folder, toggle)]. toggle is the
        path (relative to the game folder) that is renamed to switch the mod off."""
        top = Path(top)
        top = me._unwrap(top, lambda n: n in ("pal", "ue4ss", "mods", "logicmods", "~mods", "paks", "binaries", "content", "scripts"))
        plan = []
        if (top / "Pal").is_dir():                                      # laid out like the game folder: copied as it is
            for f in sorted((top / "Pal").rglob("*")):
                if f.is_file():
                    plan.append((f, ("Pal/" + f.relative_to(top / "Pal").as_posix()), None))
            return plan
        for f in sorted(top.rglob("*")):
            if not f.is_file() or f.name.lower() in me.JUNK_ROOT and f.parent == top:
                continue
            rel = f.relative_to(top)
            parts = [p.lower() for p in rel.parts]
            if f.suffix.lower() in self.PAK_EXTS:
                where = "LogicMods" if "logicmods" in parts else "~mods"
                plan.append((f, f"Pal/Content/Paks/{where}/{f.name}", f"Pal/Content/Paks/{where}/{f.name}" if f.suffix.lower() == ".pak" else None))
        pak_toggles = {d for _s, d, t in plan if t}
        for d in sorted(p for p in top.rglob("*") if p.is_dir()):
            if self._is_script_mod(d) and not any(x in ("scripts", "dlls") for x in [q.name.lower() for q in d.relative_to(top).parents] + [d.name.lower()][:0]):
                if d.name.lower() in ("scripts", "dlls"):
                    continue
                base = f"{self.ue4ss_mods.relative_to(self.root).as_posix()}/{d.name}"
                for f in sorted(d.rglob("*")):
                    if f.is_file():
                        plan.append((f, f"{base}/{f.relative_to(d).as_posix()}", base))
        if not plan and any(f.is_file() and f.suffix.lower() in (".lua",) for f in top.rglob("*")):
            base = f"{self.ue4ss_mods.relative_to(self.root).as_posix()}/{safe_name(top.name or 'mod')}"
            for f in sorted(top.rglob("*")):
                if f.is_file():
                    plan.append((f, f"{base}/{f.relative_to(top).as_posix()}", base))
        del pak_toggles
        return plan

    def install(self, mod_id, name, archive, version="", url="", extra=None, consume=False):
        if not self.valid():
            raise ModError("That is not the Palworld folder.")
        mod_id = str(mod_id)
        tmp = Path(tempfile.mkdtemp(prefix="modmgr_"))
        try:
            me.extract(archive, tmp, consume=consume)
            plan = self.plan(tmp)
            if not plan:
                raise ModError("Nothing in that fits Palworld: no .pak file and no script mod (a folder with Scripts) was found.")
            old = self.store.get(mod_id) or {}
            mine = set(old.get("files") or [])
            for _s, dest, _t in plan:
                for p in (self.root / dest, me._off(self.root / dest)):
                    if p.exists() and dest not in mine:
                        raise ModError(f"A file called {Path(dest).name} is already in the game and is not from this manager. Remove it first.")
            me._keep_old_version(self, mod_id)
            self.remove(mod_id, quiet=True)
            files, toggles = [], []
            for src, dest, tog in plan:
                target = self.root / dest
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target)
                files.append(dest)
                if tog and tog not in toggles:
                    toggles.append(tog)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        entry = {"id": mod_id, "name": name, "version": version, "url": url, "files": files, "toggles": toggles, "enabled": True,
                 "installed": int(time.time()), "kind": "palworld"}
        entry.update(extra or {})
        self.store.put(entry)
        if not toggles:
            entry["note"] = "Its files were put in the game, but it cannot be switched off from here."
        return entry

    def _state(self, rel):
        p = self.root / rel
        if p.exists():
            return "on", p
        if me._off(p).exists():
            return "off", me._off(p)
        return "missing", None

    def installed(self):
        out = []
        for m in self.store.mods:
            tog = m.get("toggles") or []
            states = [self._state(t)[0] for t in tog] or [self._state(f)[0] for f in (m.get("files") or [])[:1]]
            m = dict(m)
            m["enabled"] = "on" in states if tog else any(self._state(f)[0] == "on" for f in m.get("files") or [])
            m["missing"] = bool(states) and all(s == "missing" for s in states)
            out.append(m)
        return out

    def set_enabled(self, mod_id, on):
        m = self.store.get(mod_id)
        if not m:
            raise ModError("That mod is not in the list.")
        for rel in m.get("toggles") or []:
            p = self.root / rel
            try:
                if on and me._off(p).exists() and not p.exists():
                    me._off(p).rename(p)
                elif not on and p.exists():
                    p.rename(me._off(p))
            except OSError as e:
                raise ModError("It could not be renamed. Close Palworld and try again.") from e
        m["enabled"] = bool(on)
        self.store.save()

    def remove(self, mod_id, quiet=False):
        m = self.store.get(mod_id)
        if not m:
            if quiet:
                return
            raise ModError("That mod is not in the list.")
        for rel in list(m.get("toggles") or []) + list(m.get("files") or []):
            for p in (self.root / rel, me._off(self.root / rel)):
                try:
                    if p.is_dir():
                        shutil.rmtree(p)
                    elif p.exists():
                        p.unlink()
                except OSError as e:
                    raise ModError("A file of this mod could not be deleted. Close Palworld and try again.") from e
        for d in {(self.root / rel).parent for rel in m.get("files") or []}:         # empty folders the mod leaves behind
            try:
                d.rmdir()
            except OSError:
                pass
        self.store.drop(mod_id)

    def backup_files(self, mod_id):
        out = []
        for f in (self.store.get(mod_id) or {}).get("files") or []:
            for p in (self.root / f, me._off(self.root / f)):
                if p.is_file():
                    out.append(("root", p.relative_to(self.root).as_posix(), p))
                    break
        return out

    def adopt_existing(self):
        known = {f for m in self.store.mods for f in m.get("files", [])}
        added = 0
        for d in (self.paks / "~mods", self.paks / "LogicMods"):
            if not d.is_dir():
                continue
            groups = {}
            for f in sorted(d.iterdir()):
                if f.is_file() and f.name.lower().replace(".disabled", "").endswith(self.PAK_EXTS):
                    rel = f.relative_to(self.root).as_posix()
                    base = rel[:-len(".disabled")] if rel.endswith(".disabled") else rel
                    if base in known:
                        continue
                    stem = Path(base).with_suffix("").as_posix()
                    groups.setdefault(stem, []).append((base, f))
            for stem, items in groups.items():
                paks = [b for b, _f in items if b.lower().endswith(".pak")]
                on = any(not str(f).endswith(".disabled") for _b, f in items)
                self.store.mods.append({"id": f"found-{Path(stem).name}", "name": Path(stem).name, "version": "", "url": "",
                                        "files": [b for b, _f in items], "toggles": paks, "enabled": on, "source": "found", "kind": "palworld",
                                        "installed": int(max(f.stat().st_mtime for _b, f in items))})
                added += 1
        if added:
            self.store.save()
        return added


DIRECT_GAMES = {"stardew": (Stardew, STARDEW_STEAM), "palworld": (Palworld, PALWORLD_STEAM)}


# ================================================================== the update watch (a check when Toolbox starts)
WATCH_MAX = 12
WATCH_EVERY_HOURS = 12


def watch_path():
    return data_dir() / "watch.json"


def _watch_state():
    st = _read_json(watch_path(), {})
    st.setdefault("managers", [])
    st.setdefault("notified", {})
    st.setdefault("pending", [])
    return st


def remember_manager(mgr, label=""):
    """Note that this manager (a game folder / profile with a list of mods) exists, so the start-up check can look at its mods."""
    try:
        rec = {"key": mgr.key, "root": str(mgr.root), "store": str(mgr.store.path), "label": str(label or getattr(mgr, "name", "") or mgr.key)}
    except AttributeError:
        return False
    if rec["key"] not in ("deadlock", "crossworlds", "r2modman", "stardew", "palworld"):
        return False
    st = _watch_state()
    old = [r for r in st["managers"] if not (r.get("key") == rec["key"] and r.get("root") == rec["root"])]
    if len(old) == len(st["managers"]) - 1 and any(r.get("key") == rec["key"] and r.get("root") == rec["root"] and r.get("label") == rec["label"]
                                                  for r in st["managers"]):
        return True                                            # already noted (no need to write the file again)
    st["managers"] = ([rec] + old)[:WATCH_MAX]
    _write_json(watch_path(), st)
    return True


def build_manager(rec):
    try:
        root, store = Path(rec["root"]), rec.get("store") or ""
        if not root.is_dir():
            return None
        key = rec.get("key")
        if key == "deadlock":
            return me.Deadlock(root, store)
        if key == "crossworlds":
            return me.CrossWorlds(root, store)
        if key == "r2modman":
            return me.R2Profile(root)
        if key in DIRECT_GAMES:
            return DIRECT_GAMES[key][0](root, store)
    except (OSError, KeyError, TypeError):
        pass
    return None


def smapi_update(entry, getter=None):
    """A SMAPI mod whose manifest has a "GitHub:owner/repo" update key: is there a newer release? Same answer shape as me.check_update."""
    get = getter or me.get_json
    inst = str(entry.get("version") or "").strip()
    for key in entry.get("update_keys") or []:
        mt = re.match(r"^github:\s*([A-Za-z0-9_.\-]+)/([A-Za-z0-9_.\-]+)\s*(@.*)?$", str(key), re.I)
        if not mt:
            continue
        try:
            data = get(f"https://api.github.com/repos/{mt.group(1)}/{mt.group(2)}/releases/latest")
        except ModError:
            return {"state": "error", "latest": "", "url": ""}
        latest = str((data or {}).get("tag_name") or "").lstrip("vV").strip() if isinstance(data, dict) else ""
        url = str((data or {}).get("html_url") or "") if isinstance(data, dict) else ""
        if not latest or not inst:
            return {"state": "unknown", "latest": latest, "url": url}
        return {"state": "update" if me.compare_versions(latest, inst) == "newer" else "ok", "latest": latest, "url": url}
    return {"state": "skip", "latest": "", "url": ""}


def check_entry(entry, getter=None):
    if entry.get("kind") == "smapi" and entry.get("update_keys"):
        return smapi_update(entry, getter)
    return me.check_update(entry)


def check_watched(now=None, force=False, min_hours=WATCH_EVERY_HOURS, check=None):
    """Look at the mods of the managers that were used before and return the NEW updates: [{"key","label","id","name","installed","latest",
    "url"}]. Does nothing (returns []) when it ran less than min_hours ago, unless force. An update is reported once per version."""
    now = time.time() if now is None else now
    st = _watch_state()
    if not force and now - float(st.get("last") or 0) < min_hours * 3600:
        return []
    st["last"] = now
    check = check or check_entry
    found = []
    for rec in st["managers"]:
        mgr = build_manager(rec)
        if mgr is None:
            continue
        for m in list(mgr.store.mods):
            if m.get("foreign") or m.get("source") in ("found", "imported"):
                continue
            try:
                r = check(dict(m))
            except Exception:                                  # noqa: BLE001 - one mod that can't be checked must not stop the rest
                continue
            if r.get("state") != "update":
                continue
            nk = f"{rec['key']}|{rec['root']}|{m['id']}"
            if st["notified"].get(nk) == r.get("latest"):
                continue
            st["notified"][nk] = r.get("latest")
            found.append({"key": rec["key"], "label": rec.get("label", ""), "id": str(m["id"]), "name": str(m.get("name") or m["id"]),
                          "installed": str(m.get("version") or ""), "latest": str(r.get("latest") or ""), "url": r.get("url", "")})
    st["pending"] = (found + [p for p in st.get("pending", []) if (p.get("key"), p.get("id")) not in {(f["key"], f["id"]) for f in found}])[:60]
    _write_json(watch_path(), st)
    return found


def pending_updates():
    return _watch_state().get("pending", [])


def clear_pending(key=None, mod_id=None):
    st = _watch_state()
    if key is None:
        st["pending"] = []
    else:
        st["pending"] = [p for p in st["pending"] if not (p.get("key") == key and (mod_id is None or p.get("id") == mod_id))]
    _write_json(watch_path(), st)


def update_notice(items):
    """(title, text) for the notification about new updates."""
    n = len(items)
    names = ", ".join(i["name"] for i in items[:3]) + (f" and {n - 3} more" if n > 3 else "")
    return (f"{n} mod update{'s' if n != 1 else ''} found", f"{names}. Open the Mod manager to update.")


LINK_MAX = 6000                  # longest modpack link that is offered (chat apps and some programs cut longer ones)
