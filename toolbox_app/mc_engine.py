"""Minecraft mods for the Mod manager: Modrinth (browse, install with what a mod needs, update), profiles that each have their
own mods folder and their own loader (Fabric, Forge, NeoForge, Quilt) and game version, and modpacks as a file or a code
(Toolbox packs, Modrinth .mrpack files and CurseForge exports can be imported).

No window code. The manager object (`MCProfile`) has the same shape as the other managers (store, installed(), set_enabled(),
remove(), backup_files(), scan_folder()), so the profiles, kept versions, clean-up and dependency parts of the Mod manager work
on it as they are.

What is where:
  <profiles folder>/<profile>/profile.json       {"name", "loader", "mc_version", "created", "loader_version", "memory_mb", "java_args"}
  <profiles folder>/<profile>/mods/              the mod .jar files (a mod that is switched off ends in .jar.disabled)
  <profiles folder>/<profile>/toolbox_mods.json  the manager's own list of what it installed

Mods are listed under the id "mr-<Modrinth project id>"; what a mod needs is written as "mr-<id>-0.0.0", the same shape
Thunderstore's needs have, so the 'what it needs' checks work without changes.
`me.fetch`, `me.download`, `post_json` and `cf_fetch` are module-level so tests can replace them."""
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from toolbox_app import modmgr_engine as me
from toolbox_app.modmgr_engine import ModError

MR = "https://api.modrinth.com/v2"
CF = "https://api.curseforge.com/v1"
CF_MINECRAFT = 432
CF_MODS_CLASS = 6
MR_SITE = "https://modrinth.com"
LOADERS = (("Fabric", "fabric"), ("Forge", "forge"), ("NeoForge", "neoforge"), ("Quilt", "quilt"))
LOADER_KEYS = tuple(k for _n, k in LOADERS)
MR_SORTS = (("Most downloaded", "downloads"), ("Relevance", "relevance"), ("Most followed", "follows"), ("Newest", "newest"),
            ("Recently updated", "updated"))
PER_PAGE = 20
MOD_FOLDER = "mods"
OFF_SUFFIX = ".disabled"
PROFILE_FILE = "profile.json"
MAX_JAR = 512 * 1024 * 1024
ID_PREFIX = "mr-"
DEP_VERSION = "0.0.0"
VERSION_TYPE_RANK = {"release": 0, "beta": 1, "alpha": 2}
ALLOWED_PACK_HOSTS = ("cdn.modrinth.com", "github.com", "raw.githubusercontent.com", "gitlab.com", "edge.forgecdn.net", "mediafilez.forgecdn.net")
_PID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_MC_VERSION = re.compile(r"^[0-9A-Za-z._+-]{1,30}$")
_NUM = re.compile(r"^\d{1,12}$")
_SHA1 = re.compile(r"^[0-9a-f]{40}$")


# ================================================================== the network (replaceable in tests)
def default_post_json(url, payload, timeout=30):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"User-Agent": me.USER_AGENT, "Content-Type": "application/json",
                                                           "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read(16 * 1024 * 1024).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise ModError(f"The site answered with an error ({e.code}). Try again in a moment.") from e
    except (urllib.error.URLError, OSError) as e:
        raise ModError("Could not reach the site. Check your internet connection.") from e
    except ValueError:
        raise ModError("The site answered with something unexpected.") from None


def default_cf_fetch(path, key, timeout=30):
    req = urllib.request.Request(CF + path, headers={"User-Agent": me.USER_AGENT, "Accept": "application/json", "x-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read(16 * 1024 * 1024).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise ModError("CurseForge did not accept the API key. Check it in Settings > Your data.") from e
        if e.code == 404:
            raise ModError("CurseForge does not have that file any more.") from e
        raise ModError(f"CurseForge answered with an error ({e.code}). Try again in a moment.") from e
    except (urllib.error.URLError, OSError) as e:
        raise ModError("Could not reach CurseForge. Check your internet connection.") from e
    except ValueError:
        raise ModError("CurseForge answered with something unexpected.") from None


post_json = default_post_json
cf_fetch = default_cf_fetch


def mr_json(path, **params):
    q = {k: v for k, v in params.items() if v not in (None, "")}
    url = MR + path + ("?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote) if q else "")
    return me.get_json(url)


# ================================================================== loaders and game versions
def loader_label(key):
    return next((n for n, k in LOADERS if k == key), key or "")


def compatible_loaders(loader):
    """The loaders whose mods work in a profile of `loader`: Quilt runs Fabric mods too."""
    return [loader, "fabric"] if loader == "quilt" else [loader]


def mr_game_versions(releases_only=True):
    """['1.21.4', '1.21.3', ...] newest first."""
    data = mr_json("/tag/game_version")
    if not isinstance(data, list):
        raise ModError("Modrinth did not list the game versions.")
    rows = [d for d in data if isinstance(d, dict) and d.get("version") and (not releases_only or d.get("version_type") == "release")]
    rows.sort(key=lambda d: str(d.get("date") or ""), reverse=True)
    return [d["version"] for d in rows]


# ================================================================== browsing
def _facets(loader, mc_version, project_type="mod"):
    f = [[f"project_type:{project_type}"]]
    if loader:
        f.append([f"categories:{k}" for k in compatible_loaders(loader)])
    if mc_version:
        f.append([f"versions:{mc_version}"])
    return json.dumps(f, separators=(",", ":"))


def mr_browse(loader, mc_version, page=1, query="", sort="downloads"):
    """One page of Modrinth mods for a loader and game version, in the shape the Mod manager's browser shows."""
    page = max(1, int(page))
    data = mr_json("/search", query=query.strip(), facets=_facets(loader, mc_version), index=sort if sort in {s for _n, s in MR_SORTS} else "downloads",
                   offset=(page - 1) * PER_PAGE, limit=PER_PAGE)
    items = []
    for r in data.get("hits") or []:
        if not isinstance(r, dict) or not r.get("project_id"):
            continue
        cats = [c for c in (r.get("display_categories") or r.get("categories") or []) if c not in LOADER_KEYS]
        items.append({"id": r["project_id"], "namespace": "", "name": r.get("title") or r.get("slug") or r["project_id"],
                      "author": r.get("author") or "", "description": str(r.get("description") or ""),
                      "downloads": r.get("downloads") or 0, "likes": r.get("follows") or 0, "updated": r.get("date_modified") or "",
                      "thumb": r.get("icon_url") or "", "category": ", ".join(cats), "size": 0, "slug": r.get("slug") or ""})
    total = int(data.get("total_hits") or len(items))
    return {"total": total, "items": items, "pages": max(1, -(-total // PER_PAGE))}


def mr_project(pid):
    """What the details panel shows for one project."""
    if not _PID.match(str(pid)):
        raise ModError("That is not a Modrinth mod.")
    d = mr_json(f"/project/{urllib.parse.quote(str(pid))}")
    if not isinstance(d, dict) or not d.get("id"):
        raise ModError("Modrinth has no such mod.")
    slug = d.get("slug") or d["id"]
    gallery = [g.get("url") for g in (d.get("gallery") or []) if isinstance(g, dict) and str(g.get("url") or "").startswith("http")]
    return {"id": d["id"], "name": d.get("title") or slug, "description": str(d.get("description") or ""), "body": str(d.get("body") or ""),
            "url": f"{MR_SITE}/mod/{slug}", "downloads": d.get("downloads") or 0, "likes": d.get("followers") or 0,
            "icon": d.get("icon_url") or "", "images": gallery[:12], "loaders": list(d.get("loaders") or []),
            "versions": list(d.get("game_versions") or []), "client_side": d.get("client_side") or "", "server_side": d.get("server_side") or "",
            "license": (d.get("license") or {}).get("id", "") if isinstance(d.get("license"), dict) else "",
            "updated": d.get("updated") or ""}


# ================================================================== versions of a mod
def _jar_file(files):
    jars = [f for f in files if isinstance(f, dict) and str(f.get("filename", "")).lower().endswith(".jar") and f.get("url")]
    if not jars:
        return None
    return next((f for f in jars if f.get("primary")), jars[0])


def norm_version(v):
    """A Modrinth version in the shape this module works with (None when it has no .jar to install)."""
    if not isinstance(v, dict) or not v.get("id") or not v.get("project_id"):
        return None
    f = _jar_file(v.get("files") or [])
    if f is None:
        return None
    deps = []
    for d in v.get("dependencies") or []:
        if isinstance(d, dict) and d.get("dependency_type") in ("required", "incompatible", "optional", "embedded"):
            deps.append({"project_id": d.get("project_id") or "", "version_id": d.get("version_id") or "", "type": d["dependency_type"]})
    return {"id": v["id"], "project_id": v["project_id"], "version": str(v.get("version_number") or v.get("name") or "?"),
            "name": str(v.get("name") or ""), "type": v.get("version_type") or "release", "date": str(v.get("date_published") or ""),
            "game_versions": list(v.get("game_versions") or []), "loaders": list(v.get("loaders") or []),
            "file": {"url": f["url"], "filename": os.path.basename(str(f["filename"])), "size": int(f.get("size") or 0),
                     "sha1": str((f.get("hashes") or {}).get("sha1") or "").lower(), "sha512": str((f.get("hashes") or {}).get("sha512") or "").lower()},
            "dependencies": deps}


def mr_versions(pid, loader, mc_version):
    """The versions of a project for a loader and game version, best first (releases before betas, newer before older)."""
    if not _PID.match(str(pid)):
        raise ModError("That is not a Modrinth mod.")
    params = {}
    if loader:
        params["loaders"] = json.dumps(compatible_loaders(loader), separators=(",", ":"))
    if mc_version:
        params["game_versions"] = json.dumps([mc_version], separators=(",", ":"))
    data = mr_json(f"/project/{urllib.parse.quote(str(pid))}/version", **params)
    out = [n for n in (norm_version(v) for v in (data if isinstance(data, list) else [])) if n]
    # a loader of its own is preferred over the one it can borrow (Quilt: quilt before fabric)
    pref = {k: i for i, k in enumerate(compatible_loaders(loader))} if loader else {}
    out.sort(key=lambda v: (VERSION_TYPE_RANK.get(v["type"], 3), min([pref.get(l, 9) for l in v["loaders"]] or [9]), _neg(v["date"])))
    return out


def _neg(date):
    """Sort key that puts later dates first for strings."""
    return tuple(-ord(c) for c in date[:25])


def mr_best(pid, loader, mc_version):
    vs = mr_versions(pid, loader, mc_version)
    if not vs:
        where = f"{loader_label(loader)} {mc_version}".strip()
        raise ModError(f"This mod has no version for {where}." if where else "This mod has no version to install.")
    return vs[0]


def mr_version(version_id):
    if not _PID.match(str(version_id)):
        raise ModError("That is not a Modrinth version.")
    n = norm_version(mr_json(f"/version/{urllib.parse.quote(str(version_id))}"))
    if n is None:
        raise ModError("That version has no file to install.")
    return n


def dep_string(project_id):
    return f"{ID_PREFIX}{project_id}-{DEP_VERSION}"


def mr_resolve(pid, loader, mc_version, have=(), limit=60, version_id=None):
    """What to install for one mod: the versions of what it needs first, the mod last. `have` = project ids that are there already.
    Only needed mods are added (not the optional ones); a mod that has no version for the profile stops the install with words."""
    order, seen = [], {str(h) for h in have}

    def visit(project_id, pinned=None, depth=0):
        if project_id in seen or len(order) > limit:
            return
        seen.add(project_id)
        try:
            v = mr_version(pinned) if pinned else mr_best(project_id, loader, mc_version)
        except ModError:
            if depth == 0:
                raise
            name = project_id
            try:
                name = mr_project(project_id)["name"]
            except ModError:
                pass
            raise ModError(f"{name} is needed, but it has no version for {loader_label(loader)} {mc_version}.") from None
        for d in v["dependencies"]:
            if d["type"] == "required" and d["project_id"]:
                visit(d["project_id"], d["version_id"] or None, depth + 1)
        order.append(v)
    visit(pid, version_id)
    return order


def missing_needs(pid, loader, mc_version, have=()):
    """[(project id, name)] of the mods this one needs that are not installed (for the question before the install)."""
    out = []
    for v in mr_resolve(pid, loader, mc_version, have=have)[:-1]:
        try:
            name = mr_project(v["project_id"])["name"]
        except ModError:
            name = v["project_id"]
        out.append((v["project_id"], name))
    return out


# ================================================================== reading a jar
def _read_zip_member(z, name, limit=512 * 1024):
    try:
        with z.open(name) as f:
            return f.read(limit)
    except (KeyError, OSError, RuntimeError):
        return None


def jar_info(path):
    """{"id","name","version","loader"} of a mod .jar (read from the file the loader reads), or {} when it says nothing."""
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if "fabric.mod.json" in names:
                d = json.loads((_read_zip_member(z, "fabric.mod.json") or b"{}").decode("utf-8-sig", "replace"), strict=False)
                return {"id": str(d.get("id") or ""), "name": str(d.get("name") or d.get("id") or ""), "version": str(d.get("version") or ""), "loader": "fabric"}
            if "quilt.mod.json" in names:
                d = json.loads((_read_zip_member(z, "quilt.mod.json") or b"{}").decode("utf-8-sig", "replace"), strict=False)
                q = d.get("quilt_loader") or {}
                meta = q.get("metadata") or {}
                return {"id": str(q.get("id") or ""), "name": str(meta.get("name") or q.get("id") or ""), "version": str(q.get("version") or ""), "loader": "quilt"}
            for member, loader in (("META-INF/neoforge.mods.toml", "neoforge"), ("META-INF/mods.toml", "forge")):
                if member in names:
                    text = (_read_zip_member(z, member) or b"").decode("utf-8", "replace")
                    info = _toml_mod(text)
                    if info.get("version", "").startswith("${"):
                        info["version"] = _manifest_version(z)
                    info["loader"] = loader
                    return info
    except (zipfile.BadZipFile, OSError, ValueError):
        pass
    return {}


def _manifest_version(z):
    raw = _read_zip_member(z, "META-INF/MANIFEST.MF")
    if raw:
        m = re.search(r"(?mi)^Implementation-Version:\s*(\S+)", raw.decode("utf-8", "replace"))
        if m:
            return m.group(1)
    return ""


def _toml_mod(text):
    try:
        import tomllib
        d = tomllib.loads(text)
        mods = d.get("mods") or []
        m = mods[0] if mods and isinstance(mods[0], dict) else {}
        return {"id": str(m.get("modId") or ""), "name": str(m.get("displayName") or m.get("modId") or ""), "version": str(m.get("version") or "")}
    except Exception:                                    # noqa: BLE001 - a toml this module cannot read: look for the fields by hand
        def field(k):
            mm = re.search(rf'(?m)^\s*{k}\s*=\s*"([^"]*)"', text)
            return mm.group(1) if mm else ""
        return {"id": field("modId"), "name": field("displayName") or field("modId"), "version": field("version")}


def file_sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ================================================================== profiles
def clean_profile_name(name):
    return re.sub(r"\s+", " ", re.sub(r"[^\w .()+-]", "", str(name or ""), flags=re.UNICODE)).strip()[:40]


def profile_dirs(base):
    base = Path(base)
    try:
        return sorted((d for d in base.iterdir() if (d / PROFILE_FILE).is_file()), key=lambda d: d.name.lower())
    except OSError:
        return []


def read_profile(root):
    try:
        d = json.loads((Path(root) / PROFILE_FILE).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def create_profile(base, name, loader, mc_version, loader_version=""):
    """A new profile folder with its own mods folder. Returns its Path. Raises ModError (the name is taken, a loader that is not known...)."""
    name = clean_profile_name(name)
    if not name:
        raise ModError("Give the profile a name.")
    if loader not in LOADER_KEYS:
        raise ModError("Pick a mod loader: Fabric, Forge, NeoForge or Quilt.")
    if not _MC_VERSION.match(str(mc_version or "")):
        raise ModError("Pick the Minecraft version.")
    root = Path(base) / name
    if root.exists():
        raise ModError("A profile with that name already exists.")
    try:
        (root / MOD_FOLDER).mkdir(parents=True)
        meta = {"name": name, "loader": loader, "mc_version": mc_version, "created": int(time.time())}
        if str(loader_version or "").strip():
            meta["loader_version"] = str(loader_version).strip()[:40]
        (root / PROFILE_FILE).write_text(json.dumps(meta, indent=1), encoding="utf-8")
    except OSError as e:
        raise ModError("The profile folder could not be created.") from e
    return root


def set_profile_values(root, **values):
    """Change what profile.json says (loader_version, memory_mb, java_args). A value of None removes the key."""
    meta = read_profile(root)
    if not meta:
        raise ModError("The profile could not be read.")
    for k, v in values.items():
        if v is None:
            meta.pop(k, None)
        else:
            meta[k] = v
    try:
        (Path(root) / PROFILE_FILE).write_text(json.dumps(meta, indent=1), encoding="utf-8")
    except OSError as e:
        raise ModError("The profile could not be saved.") from e


def unique_profile_name(base, wanted):
    name = clean_profile_name(wanted) or "Profile"
    out, n = name, 2
    while (Path(base) / out).exists():
        out = f"{name[:36]} {n}"
        n += 1
    return out


class MCProfile:
    """One Minecraft profile: a folder with its own mods folder, loader and game version."""
    key = "minecraft"

    def __init__(self, root):
        self.root = Path(root)
        self.mods_dir = self.root / MOD_FOLDER
        self.store = me.Store(self.root / "toolbox_mods.json")
        meta = read_profile(self.root)
        self.name = str(meta.get("name") or self.root.name)
        self.loader = meta.get("loader") if meta.get("loader") in LOADER_KEYS else ""
        self.mc_version = str(meta.get("mc_version") or "")
        self.loader_version = str(meta.get("loader_version") or "")
        self.memory_mb = meta.get("memory_mb") if isinstance(meta.get("memory_mb"), int) else 0
        self.java_args = str(meta.get("java_args") or "")

    def valid(self):
        return self.root.is_dir() and bool(self.loader)

    def label(self):
        return f"{loader_label(self.loader)} {self.mc_version}".strip() + (f" ({self.loader_version})" if self.loader_version else "")

    # -- what is in it
    def installed_names(self):
        names = {str(m["id"]) for m in self.store.mods}
        names |= {f"{ID_PREFIX}{m['project_id']}" for m in self.store.mods if m.get("project_id")}
        return names

    def project_ids(self):
        return {str(m["project_id"]) for m in self.store.mods if m.get("project_id")}

    def _jar(self, rel):
        return self.root / rel

    def installed(self):
        out = []
        for m in self.store.mods:
            files = [self._jar(f) for f in m.get("files", [])]
            on = any(f.exists() for f in files)
            off = any(Path(str(f) + OFF_SUFFIX).exists() for f in files)
            e = dict(m)
            e["enabled"] = on
            e["missing"] = not (on or off)
            out.append(e)
        return out

    def scan_folder(self):
        """(the mods folder, the file names that belong to a mod in the list): the clean-up finds the other files."""
        owned = set()
        for m in self.store.mods:
            for f in m.get("files", []):
                owned.add(Path(f).relative_to(MOD_FOLDER).as_posix() if f.startswith(MOD_FOLDER + "/") else Path(f).name)
        return self.mods_dir, owned

    # -- installing
    def _put_jar(self, src, filename):
        self.mods_dir.mkdir(parents=True, exist_ok=True)
        name = os.path.basename(filename) or "mod.jar"
        if not name.lower().endswith(".jar"):
            name += ".jar"
        dst = self.mods_dir / name
        n = 2
        while dst.exists() or Path(str(dst) + OFF_SUFFIX).exists():
            dst = self.mods_dir / f"{Path(name).stem} ({n}){Path(name).suffix}"
            n += 1
        shutil.copy2(src, dst)
        return dst

    def install_version(self, project, version, jar_path, enabled=True):
        """Put a downloaded jar of a Modrinth version in the mods folder and write it in the list. `project` = {"id","name",...}
        (what mr_project gives; only "name" is needed). Replaces an older version of the same mod."""
        if not self.root.is_dir():
            raise ModError("That profile folder does not exist.")
        mod_id = f"{ID_PREFIX}{version['project_id']}"
        old = self.store.get(mod_id)
        sha = file_sha1(jar_path)
        if version["file"].get("sha1") and sha != version["file"]["sha1"]:
            raise ModError("The downloaded file does not match the one Modrinth lists (it was damaged on the way). Try again.")
        if old:
            if old.get("version_id") != version["id"]:
                me._keep_old_version(self, mod_id)             # (the old jar is kept for "Go back to earlier version")
            self.remove(mod_id, quiet=True)
        dst = self._put_jar(jar_path, version["file"]["filename"])
        entry = {"id": mod_id, "name": project.get("name") or mod_id, "version": version["version"], "files": [f"{MOD_FOLDER}/{dst.name}"],
                 "enabled": True, "dependencies": [dep_string(d["project_id"]) for d in version["dependencies"] if d["type"] == "required" and d["project_id"]],
                 "installed": int(time.time()), "source": "modrinth", "project_id": version["project_id"], "version_id": version["id"],
                 "sha1": sha, "loader": self.loader, "mc_version": self.mc_version, "url": project.get("url", ""),
                 "author": project.get("author", ""), "text": str(project.get("description") or "")[:4000]}
        if str(project.get("icon") or "").startswith("http"):
            entry["thumb"] = project["icon"]
        if old:
            for k in ("thumb", "author", "text"):
                if k not in entry and old.get(k):
                    entry[k] = old[k]
        self.store.put(entry)
        if not enabled:
            self.set_enabled(mod_id, False)
        return entry

    def install(self, mod_id, name, archive, version="", url="", extra=None, consume=False):
        """A mod the person has as a file (a .jar, or a .zip with jars in it, or a folder of jars): put in the mods folder as it is."""
        if not self.root.is_dir():
            raise ModError("That profile folder does not exist.")
        src = Path(archive)
        tmp = Path(tempfile.mkdtemp(prefix="modmgr_"))
        try:
            jars = []
            if src.is_dir():
                jars = [p for p in sorted(src.rglob("*.jar")) if p.is_file()]
            elif src.suffix.lower() == ".jar":
                jars = [src]
            else:
                me.extract(src, tmp, consume=consume)
                jars = [p for p in sorted(tmp.rglob("*.jar")) if p.is_file()]
            if not jars:
                raise ModError("There is no .jar file in that, so it is not a Minecraft mod.")
            mod_id = str(mod_id)
            me._keep_old_version(self, mod_id)
            self.remove(mod_id, quiet=True)
            files = []
            for j in jars:
                files.append(f"{MOD_FOLDER}/{self._put_jar(j, j.name).name}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        info = jar_info(self.root / files[0])
        note = ""
        if info.get("loader") and info["loader"] != self.loader and not (self.loader == "quilt" and info["loader"] == "fabric"):
            note = f"This looks like a {loader_label(info['loader'])} mod, and this profile uses {loader_label(self.loader)}."
        entry = {"id": mod_id, "name": name or info.get("name") or mod_id, "version": version or info.get("version", ""), "url": url, "files": files,
                 "enabled": True, "dependencies": [], "installed": int(time.time()), "kind": "jar"}
        entry.update(extra or {})
        self.store.put(entry)
        entry["note"] = note
        return entry

    def adopt_existing(self, extra_dirs=()):
        """Jars that are in the mods folder and not in the list (put there by hand, or by a launcher) are listed, so they can be switched and kept."""
        known = set()
        for m in self.store.mods:
            for f in m.get("files", []):
                known.add(Path(f).name.lower())
        ignored = {str(x).lower() for x in self.store.extra.get("ignored", [])}
        found = 0
        try:
            names = sorted(os.listdir(self.mods_dir))
        except OSError:
            return 0
        for n in names:
            base = n[:-len(OFF_SUFFIX)] if n.lower().endswith(OFF_SUFFIX) else n
            if not base.lower().endswith(".jar") or base.lower() in known or base.lower() in ignored:
                continue
            p = self.mods_dir / n
            if not p.is_file():
                continue
            info = jar_info(p)
            stem = Path(base).stem
            entry = {"id": f"found-{base}", "name": info.get("name") or stem, "version": info.get("version", ""), "files": [f"{MOD_FOLDER}/{base}"],
                     "enabled": not n.lower().endswith(OFF_SUFFIX), "dependencies": [], "installed": int(time.time()), "source": "found", "kind": "jar"}
            self.store.mods.append(entry)
            known.add(base.lower())
            found += 1
        if found:
            self.store.save()
        return found

    # -- switching and removing
    def set_enabled(self, mod_id, on):
        m = self.store.get(mod_id)
        if not m:
            raise ModError("That mod is not in the list.")
        for f in m.get("files", []):
            p = self._jar(f)
            off = Path(str(p) + OFF_SUFFIX)
            try:
                if on and off.exists() and not p.exists():
                    off.rename(p)
                elif not on and p.exists():
                    if off.exists():
                        off.unlink()
                    p.rename(off)
            except OSError as e:
                raise ModError("A file could not be renamed. Close the game and try again.") from e
        m["enabled"] = bool(on)
        self.store.save()

    def remove(self, mod_id, quiet=False):
        m = self.store.get(mod_id)
        if not m:
            if quiet:
                return
            raise ModError("That mod is not in the list.")
        for f in m.get("files", []):
            p = self._jar(f)
            for q in (p, Path(str(p) + OFF_SUFFIX)):
                try:
                    q.unlink()
                except FileNotFoundError:
                    pass
                except OSError as e:
                    raise ModError("A file of this mod could not be deleted. Close the game and try again.") from e
        if m.get("source") == "found" and str(mod_id).startswith("found-"):
            ignored = self.store.extra.setdefault("ignored", [])
            key = str(mod_id)[len("found-"):]
            if key.lower() not in [str(x).lower() for x in ignored]:
                ignored.append(key)
        self.store.drop(mod_id)

    def backup_files(self, mod_id):
        """[(area, path relative to the profile folder, Path)] of the mod's files that exist now (a switched-off jar ends in .disabled)."""
        m = self.store.get(mod_id) or {}
        out, seen = [], set()
        for f in m.get("files", []):
            for p in (self._jar(f), Path(str(self._jar(f)) + OFF_SUFFIX)):
                if p.is_file() and p not in seen:
                    seen.add(p)
                    out.append(("root", p.relative_to(self.root).as_posix(), p))
        return out

    def copy_enabled_to(self, folder):
        """Copy the switched-on jars to another folder (a launcher's mods folder). Nothing is deleted or overwritten there:
        a file that is already there is skipped. Returns (copied, skipped)."""
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        copied = skipped = 0
        for m in self.installed():
            if not m.get("enabled") or m.get("missing"):
                continue
            for f in m.get("files", []):
                src = self._jar(f)
                dst = folder / src.name
                if dst.exists():
                    skipped += 1
                    continue
                shutil.copy2(src, dst)
                copied += 1
        return copied, skipped


# ================================================================== updates
def check_update(entry):
    """{"state": "update" | "ok" | "unknown" | "error", "latest": text, "url": page} for an installed Modrinth mod."""
    try:
        pid = entry.get("project_id")
        if not pid:
            return {"state": "unknown", "latest": "", "url": entry.get("url", "")}
        v = mr_best(pid, entry.get("loader", ""), entry.get("mc_version", ""))
        if v["id"] == entry.get("version_id"):
            return {"state": "ok", "latest": v["version"], "url": entry.get("url", "")}
        if entry.get("sha1") and v["file"].get("sha1") == entry["sha1"]:
            return {"state": "ok", "latest": v["version"], "url": entry.get("url", "")}
        newer = me.compare_versions(v["version"], entry.get("version", ""))
        return {"state": "ok" if newer == "same" else "update", "latest": v["version"], "url": entry.get("url", "")}
    except ModError as e:
        if "no version" in str(e):
            return {"state": "unknown", "latest": "", "url": entry.get("url", "")}
        return {"state": "error", "latest": "", "url": entry.get("url", "")}
    except Exception:                                    # noqa: BLE001
        return {"state": "error", "latest": "", "url": entry.get("url", "")}


# ================================================================== downloading
def download_version(version, cache_dir, progress=None, stop=None):
    """Download a version's jar into the cache; returns the path. The file is checked against the hash Modrinth lists."""
    f = version["file"]
    if f["size"] and f["size"] > MAX_JAR:
        raise ModError("That file is too big to download here.")
    dest = Path(cache_dir) / "cache" / "minecraft" / version["project_id"] / version["id"] / re.sub(r"[^\w.+() -]", "_", f["filename"])
    if dest.is_file() and (not f["sha1"] or file_sha1(dest) == f["sha1"]):
        if progress:
            progress(1, 1)
        return dest
    me.download(f["url"], dest, progress)
    if f["sha1"] and file_sha1(dest) != f["sha1"]:
        try:
            dest.unlink()
        except OSError:
            pass
        raise ModError("The downloaded file does not match the one Modrinth lists (it was damaged on the way). Try again.")
    return dest


def install_mod(mgr, project_id, cache_dir, progress=None, say=None, version_id=None, enabled=True):
    """Install a Modrinth mod and what it needs into a profile. Returns the names that were installed (the mod last)."""
    have = set(mgr.project_ids()) - {str(project_id)}          # (the mod itself is installed again; what it needs is kept)
    order = mr_resolve(project_id, mgr.loader, mgr.mc_version, have=have, version_id=version_id)
    names = []
    for i, v in enumerate(order, 1):
        try:
            project = mr_project(v["project_id"])
        except ModError:
            project = {"name": v["project_id"], "url": f"{MR_SITE}/mod/{v['project_id']}"}
        if say:
            say(f"Downloading {project['name']} ({i}/{len(order)})...")
        path = download_version(v, cache_dir, progress)
        mgr.install_version(project, v, path, enabled=enabled or v["project_id"] != project_id)
        names.append(project["name"])
    return names


# ================================================================== modpacks: Toolbox packs, CurseForge exports, Modrinth .mrpack
def pack_entries(mods):
    """The entries of a Toolbox pack from the installed list (only mods that came from Modrinth or CurseForge are named by id)."""
    out = []
    for m in mods:
        if m.get("missing") or m.get("foreign"):
            continue
        if m.get("source") == "modrinth" and m.get("project_id"):
            out.append({"source": "modrinth", "project_id": m["project_id"], "version_id": m.get("version_id", ""), "name": m.get("name", ""),
                        "version": m.get("version", ""), "enabled": bool(m.get("enabled", True))})
        elif m.get("source") == "curseforge" and m.get("cf_project"):
            out.append({"source": "curseforge", "project_id": int(m["cf_project"]), "file_id": int(m.get("cf_file") or 0), "name": m.get("name", ""),
                        "version": m.get("version", ""), "enabled": bool(m.get("enabled", True))})
    return out


def make_pack(name, mods, mgr=None):
    """A Toolbox modpack of kind "modrinth" from the installed list of a profile (with its loader and game version)."""
    entries = pack_entries(mods)
    if not entries:
        raise ModError("None of the mods in this profile came from Modrinth or CurseForge, so there is nothing to put in a pack.")
    return {"toolbox_modpack": 1, "kind": "modrinth", "name": _clean(name, 80) or "Minecraft pack", "game_id": "minecraft", "game_name": "Minecraft",
            "created": int(time.time()), "loader": getattr(mgr, "loader", ""), "mc_version": getattr(mgr, "mc_version", ""), "mods": entries}


def _clean(v, limit=200):
    return re.sub(r"[\x00-\x1f\x7f]", " ", str(v or ""))[:limit].strip()


def validate_entries(mods):
    """The entries of a pack from someone else, cleaned: only ids (and, from a .mrpack the person opened, a download address on a known host)."""
    clean = []
    for m in mods:
        if not isinstance(m, dict):
            raise ModError("This modpack has a broken entry.")
        src = m.get("source")
        if src == "modrinth":
            if not _PID.match(str(m.get("project_id", ""))):
                raise ModError("This modpack has an entry that is not a Modrinth mod.")
            vid = str(m.get("version_id") or "")
            clean.append({"source": "modrinth", "project_id": str(m["project_id"]), "version_id": vid if _PID.match(vid) else "",
                          "name": _clean(m.get("name"), 100) or str(m["project_id"]), "version": _clean(m.get("version"), 40), "enabled": m.get("enabled") is not False})
        elif src == "curseforge":
            if not _NUM.match(str(m.get("project_id", ""))) or not _NUM.match(str(m.get("file_id", ""))):
                raise ModError("This modpack has an entry that is not a CurseForge mod.")
            clean.append({"source": "curseforge", "project_id": int(m["project_id"]), "file_id": int(m["file_id"]),
                          "name": _clean(m.get("name"), 100) or f"CurseForge {m['project_id']}", "version": _clean(m.get("version"), 40),
                          "enabled": m.get("enabled") is not False})
        elif src == "url":
            url, sha = str(m.get("url") or ""), str(m.get("sha1") or "").lower()
            host = urllib.parse.urlparse(url).hostname or ""
            if not url.startswith("https://") or host not in ALLOWED_PACK_HOSTS or not _SHA1.match(sha):
                raise ModError("This modpack has a file that cannot be checked, so it is not downloaded.")
            clean.append({"source": "url", "url": url, "sha1": sha, "filename": os.path.basename(_clean(m.get("filename"), 150)) or "mod.jar",
                          "name": _clean(m.get("name"), 100) or os.path.basename(url), "version": "", "enabled": True})
        else:
            raise ModError("This modpack has an entry that is not a Minecraft mod.")
    return clean


def pack_fields(data):
    loader = str(data.get("loader") or "")
    ver = str(data.get("mc_version") or "")
    return {"loader": loader if loader in LOADER_KEYS else "", "mc_version": ver if _MC_VERSION.match(ver) else ""}


def pack_label(m):
    return m.get("name") or m.get("project_id") or m.get("filename") or "mod"


def parse_curseforge_zip(path):
    """A CurseForge export (.zip with a manifest.json) as a Toolbox pack (the mods are named by CurseForge ids)."""
    try:
        with zipfile.ZipFile(path) as z:
            raw = _read_zip_member(z, "manifest.json", 4 * 1024 * 1024)
    except (zipfile.BadZipFile, OSError):
        raise ModError("That file is not a CurseForge export.") from None
    try:
        d = json.loads((raw or b"").decode("utf-8-sig", "replace"))
    except ValueError:
        raise ModError("That file is not a CurseForge export.") from None
    if not isinstance(d, dict) or d.get("manifestType") != "minecraftModpack" or not isinstance(d.get("files"), list):
        raise ModError("That file is not a CurseForge modpack export.")
    mc = d.get("minecraft") or {}
    loader, loader_ver = "", ""
    for ml in mc.get("modLoaders") or []:
        lid = str((ml or {}).get("id") or "")
        head = lid.split("-", 1)[0].lower()
        if head in LOADER_KEYS and ((ml or {}).get("primary") or not loader):
            loader, loader_ver = head, lid.split("-", 1)[-1]
    mods = []
    for f in d["files"]:
        if isinstance(f, dict) and _NUM.match(str(f.get("projectID", ""))) and _NUM.match(str(f.get("fileID", ""))):
            mods.append({"source": "curseforge", "project_id": int(f["projectID"]), "file_id": int(f["fileID"]), "name": "", "version": "", "enabled": True})
    pack = {"toolbox_modpack": 1, "kind": "modrinth", "name": _clean(d.get("name"), 80) or "CurseForge pack", "game_id": "minecraft",
            "game_name": "Minecraft", "created": 0, "loader": loader, "mc_version": _clean(mc.get("version"), 30), "mods": mods,
            "note": "curseforge", "loader_version": _clean(loader_ver, 30)}
    return pack


def parse_mrpack(path):
    """A Modrinth .mrpack as a Toolbox pack (each mod file is named by its address and hash)."""
    try:
        with zipfile.ZipFile(path) as z:
            raw = _read_zip_member(z, "modrinth.index.json", 8 * 1024 * 1024)
    except (zipfile.BadZipFile, OSError):
        raise ModError("That file is not a Modrinth modpack.") from None
    try:
        d = json.loads((raw or b"").decode("utf-8-sig", "replace"))
    except ValueError:
        raise ModError("That file is not a Modrinth modpack.") from None
    if not isinstance(d, dict) or not isinstance(d.get("files"), list):
        raise ModError("That file is not a Modrinth modpack.")
    deps = d.get("dependencies") or {}
    loader = next((k for k in LOADER_KEYS if f"{k}-loader" in deps or k in deps), "")
    mods = []
    for f in d["files"]:
        if not isinstance(f, dict) or not str(f.get("path", "")).startswith("mods/") or not str(f.get("path", "")).lower().endswith(".jar"):
            continue
        env = f.get("env") or {}
        if env.get("client") == "unsupported":
            continue
        sha = str((f.get("hashes") or {}).get("sha1") or "").lower()
        urls = [u for u in (f.get("downloads") or []) if isinstance(u, str) and (urllib.parse.urlparse(u).hostname or "") in ALLOWED_PACK_HOSTS]
        if sha and urls:
            mods.append({"source": "url", "url": urls[0], "sha1": sha, "filename": os.path.basename(f["path"]), "name": Path(f["path"]).stem, "enabled": True})
    return {"toolbox_modpack": 1, "kind": "modrinth", "name": _clean(d.get("name"), 80) or "Modrinth pack", "game_id": "minecraft",
            "game_name": "Minecraft", "created": 0, "loader": loader, "mc_version": _clean(deps.get("minecraft"), 30), "mods": mods}


def cf_key():
    from toolbox_app.core import load_config
    return str(load_config().get("curseforge_key", "") or "").strip()


def cf_file_info(project_id, file_id, key):
    """{"url","filename","name","version","size","sha1"} of a CurseForge file. CurseForge hides the address of some mods; when the
    address is missing the public one the site builds from the file id is tried."""
    d = (cf_fetch(f"/mods/{int(project_id)}/files/{int(file_id)}", key) or {}).get("data") or {}
    fn = os.path.basename(str(d.get("fileName") or ""))
    if not fn:
        raise ModError("CurseForge does not list that file.")
    url = d.get("downloadUrl") or f"https://edge.forgecdn.net/files/{int(file_id) // 1000}/{int(file_id) % 1000}/{urllib.parse.quote(fn)}"
    sha = ""
    for h in d.get("hashes") or []:
        if isinstance(h, dict) and h.get("algo") == 1:
            sha = str(h.get("value") or "").lower()
    return {"url": url, "filename": fn, "name": str(d.get("displayName") or fn), "size": int(d.get("fileLength") or 0), "sha1": sha}


def cf_mod_name(project_id, key):
    try:
        return str(((cf_fetch(f"/mods/{int(project_id)}", key) or {}).get("data") or {}).get("name") or "")
    except ModError:
        return ""


def _download_to(url, dest, sha1, progress):
    me.download(url, dest, progress)
    if sha1 and file_sha1(dest) != sha1:
        try:
            Path(dest).unlink()
        except OSError:
            pass
        raise ModError("The downloaded file does not match its fingerprint. Try again.")
    return dest


def install_pack(pack, mgr, cache_dir, say=None, progress=None):
    """Download and install every mod of a pack into a profile. One mod that fails does not stop the rest.
    Returns [{"name", "ok", "message"}]."""
    cache = Path(cache_dir)
    report = []
    have = set(mgr.project_ids())
    total = len(pack["mods"])
    key = None
    for i, m in enumerate(pack["mods"], 1):
        label = pack_label(m)
        if say:
            say(f"({i}/{total}) {label}...")
        try:
            if m["source"] == "modrinth":
                names = install_mod(mgr, m["project_id"], cache, progress, say=None, version_id=m.get("version_id") or None, enabled=m.get("enabled", True))
                have = set(mgr.project_ids())
                msg = "installed" + (f" (and {len(names) - 1} it needs)" if len(names) > 1 else "")
            elif m["source"] == "curseforge":
                key = key or cf_key()
                if not key:
                    raise ModError("This pack comes from CurseForge. Put your free CurseForge API key in Settings > Your data first.")
                info = cf_file_info(m["project_id"], m["file_id"], key)
                dest = cache / "cache" / "minecraft" / "curseforge" / f"{m['project_id']}-{m['file_id']}" / re.sub(r"[^\w.+() -]", "_", info["filename"])
                _download_to(info["url"], dest, info["sha1"], progress)
                name = cf_mod_name(m["project_id"], key) or info["name"]
                mgr.install(f"cf-{m['project_id']}", name, dest, "", f"https://www.curseforge.com/minecraft/mc-mods/{m['project_id']}",
                            extra={"source": "curseforge", "cf_project": str(m["project_id"]), "cf_file": str(m["file_id"]), "file": info["filename"]})
                msg = "installed"
            else:
                dest = cache / "cache" / "minecraft" / "url" / m["sha1"] / re.sub(r"[^\w.+() -]", "_", m["filename"])
                _download_to(m["url"], dest, m["sha1"], progress)
                found = _lookup_by_hash(m["sha1"])
                if found is not None:                                      # a file Modrinth knows becomes a normal Modrinth mod (it can be updated)
                    project, version = found
                    mgr.install_version(project, version, dest, enabled=m.get("enabled", True))
                else:
                    mgr.install(f"url-{m['sha1'][:12]}", m.get("name") or m["filename"], dest, "", "", extra={"source": "pack", "file": m["filename"]})
                msg = "installed"
            if not m.get("enabled", True) and m["source"] != "url":
                try:
                    mod_id = f"{ID_PREFIX}{m['project_id']}" if m["source"] == "modrinth" else f"cf-{m['project_id']}"
                    mgr.set_enabled(mod_id, False)
                except ModError:
                    pass
            report.append({"name": label, "ok": True, "message": msg})
        except ModError as e:
            report.append({"name": label, "ok": False, "message": str(e)})
    return report


def _lookup_by_hash(sha1):
    """(project, version) for a file Modrinth has (looked up by its fingerprint), or None."""
    try:
        data = post_json(f"{MR}/version_files", {"hashes": [sha1], "algorithm": "sha1"})
        v = norm_version((data or {}).get(sha1))
        if v is None:
            return None
        return mr_project(v["project_id"]), v
    except ModError:
        return None
