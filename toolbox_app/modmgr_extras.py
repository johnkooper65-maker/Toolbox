"""Mod manager extras (32.3): backups with one-click rollback, profiles (named sets of switched-on mods and options),
dependency checks, the clean-up finder (orphan files, missing files, duplicate mods) and the install clock (size + time left).

Everything here works on a manager object of modmgr_engine (Deadlock, CrossWorlds, R2Profile) and never touches Tk."""
import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path

from toolbox_app import modmgr_engine as me
from toolbox_app.modmgr_engine import ModError, safe_name

# ------------------------------------------------------------------ backups
BACKUP_KEEP = 2                              # earlier versions kept for each mod
BACKUP_MAX_BYTES = 3 * 1024 ** 3             # a mod bigger than this is not backed up (the log says so)
BACKUPS_ON = True                            # the setting "keep a backup before an update" (the Installed page sets it); a manager can override it


def backup_base(mgr):
    """<data folder>/modmanager/backups/<manager>/<short name of the game folder>/ (one place for all managers: a profile folder of
    r2modman is not a place to leave extra folders in)."""
    tag = hashlib.sha1(str(Path(mgr.root)).lower().encode("utf-8", "replace")).hexdigest()[:10]
    return me.mm_log_path().parent / "modmanager" / "backups" / mgr.key / tag


LINK_MIN_BYTES = 4 * 1024 * 1024             # smaller files are copied: a settings file stays in the game and is edited in place


def _copy_in(src, dst):
    """A hard link for a big file when the disk allows it (instant, no space used), else a copy. Small files (settings that the
    person edits in place) are always copied, so a later edit does not reach the kept version."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        if src.stat().st_size >= LINK_MIN_BYTES:
            os.link(src, dst)
            return
    except OSError:
        pass
    shutil.copy2(src, dst)


def _target(mgr, mod_id, area, rel):
    if area == "stash" and hasattr(mgr, "_stash"):
        return mgr._stash(mod_id) / rel
    return Path(mgr.root) / rel


def backup_mod(mgr, mod_id, reason="", force=False, prune=True):
    """Keep what is installed of one mod (its files and its list entry) before something replaces it. Returns the backup folder,
    or None when there was nothing to keep, backups are switched off or the mod is too big. Never raises."""
    if not force and not getattr(mgr, "keep_backups", BACKUPS_ON):
        return None
    try:
        entry = mgr.store.get(mod_id)
        if not entry or entry.get("foreign") or not hasattr(mgr, "backup_files"):
            return None
        items = [(a, r, p) for a, r, p in mgr.backup_files(mod_id) if p.is_file()]
        if not items:
            return None
        total = sum(p.stat().st_size for _a, _r, p in items)
        if total > BACKUP_MAX_BYTES:
            me.mm_log(f"no backup of {entry.get('name')}: {me.human_size(total)} is too big")
            return None
        base = backup_base(mgr) / safe_name(str(mod_id))
        t_ns = time.time_ns()
        d = base / f"{time.strftime('%Y%m%d-%H%M%S')}-{t_ns % 10 ** 9:09d}"
        while d.exists():
            t_ns += 1
            d = base / f"{time.strftime('%Y%m%d-%H%M%S')}-{t_ns % 10 ** 9:09d}"
        for i, (_a, _r, p) in enumerate(items):
            _copy_in(p, d / "files" / str(i))
        meta = {"id": str(mod_id), "name": entry.get("name", ""), "version": entry.get("version", ""), "when": int(time.time()), "t": t_ns,
                "reason": reason, "size": total, "entry": json.loads(json.dumps(entry)),
                "files": [{"i": i, "area": a, "rel": r} for i, (a, r, _p) in enumerate(items)]}
        if hasattr(mgr, "backup_extra"):
            meta["extra"] = mgr.backup_extra(mod_id)
        (d / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    except (OSError, ValueError, TypeError) as e:
        try:
            shutil.rmtree(d, ignore_errors=True)
        except (NameError, OSError):
            pass
        me.mm_log(f"backup of {mod_id} failed: {e}")
        return None
    me.mm_log(f"backup kept: {entry.get('name')} {entry.get('version', '')} ({reason or 'before a change'}, {me.human_size(total)})")
    if prune:
        prune_backups(mgr, mod_id)
    return d


def list_backups(mgr, mod_id):
    """The kept earlier versions of one mod, newest first: [{"dir","when","version","name","reason","size"}]."""
    base = backup_base(mgr) / safe_name(str(mod_id))
    out = []
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return []
    for n in names:
        try:
            meta = json.loads((base / n / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({"dir": base / n, "when": int(meta.get("when", 0)), "version": meta.get("version", ""), "name": meta.get("name", ""),
                    "reason": meta.get("reason", ""), "size": int(meta.get("size", 0)), "meta": meta,
                    "t": int(meta.get("t") or int(meta.get("when", 0)) * 10 ** 9)})
    out.sort(key=lambda b: (b["t"], str(b["dir"])), reverse=True)
    return out


def has_backup(mgr, mod_id):
    return bool(list_backups(mgr, mod_id))


def prune_backups(mgr, mod_id, keep=None):
    keep = BACKUP_KEEP if keep is None else keep
    for b in list_backups(mgr, mod_id)[keep:]:
        shutil.rmtree(b["dir"], ignore_errors=True)


def forget_backups(mgr, mod_id):
    shutil.rmtree(backup_base(mgr) / safe_name(str(mod_id)), ignore_errors=True)


def restore_backup(mgr, mod_id, which=None):
    """Go back to a kept version (the newest unless `which` = a list_backups item). What is installed now is kept the same way,
    so going back can be undone. Returns the restored list entry."""
    found = list_backups(mgr, mod_id)
    b = which or (found[0] if found else None)
    if b is None:
        raise ModError("There is no earlier version of this mod to go back to.")
    meta = b["meta"]
    for f in meta.get("files", []):
        if not (b["dir"] / "files" / str(f["i"])).is_file():
            raise ModError("The saved copy of this mod is incomplete, so it cannot be put back.")
    mine = set()
    if mgr.store.get(mod_id) and hasattr(mgr, "backup_files"):
        mine = {Path(p) for _a, _r, p in mgr.backup_files(mod_id)}
    for f in meta.get("files", []):                         # a file name that something else took in the meantime is not overwritten
        target = _target(mgr, mod_id, f["area"], f["rel"])
        if target.exists() and target not in mine and f["area"] != "stash":
            raise ModError(f"The file {target.name} is used by another mod now, so the earlier version cannot be put back.")
    if mgr.store.get(mod_id):
        backup_mod(mgr, mod_id, "before going back", force=True, prune=False)
        mgr.remove(mod_id, quiet=True)
    try:
        for f in meta.get("files", []):
            target = _target(mgr, mod_id, f["area"], f["rel"])
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(b["dir"] / "files" / str(f["i"]), target)
    except OSError as e:
        raise ModError("A file could not be put back. Close the game and try again (the version that was installed is kept: "
                       "you can go back to it).") from e
    mgr.store.put(meta["entry"])
    if hasattr(mgr, "restore_extra"):
        mgr.restore_extra(mod_id, meta.get("extra") or {})
    shutil.rmtree(b["dir"], ignore_errors=True)               # it is the installed version again
    prune_backups(mgr, mod_id)
    me.mm_log(f"went back to {meta.get('name')} {meta.get('version', '')}")
    return meta["entry"]


def describe_backup(b):
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(b["when"])) if b["when"] else "earlier"
    ver = f"version {b['version']}" if b["version"] else "the earlier version"
    return f"{ver}, kept {when}"


# ------------------------------------------------------------------ profiles
def _clean_profile_name(name):
    return re.sub(r"\s+", " ", str(name or "")).strip()[:40]


def profile_names(mgr):
    return sorted((mgr.store.extra.get("profiles") or {}), key=str.lower)


def profile_info(mgr, name):
    p = (mgr.store.extra.get("profiles") or {}).get(name)
    if not p:
        return None
    mods = p.get("mods", {})
    return {"saved": int(p.get("saved", 0)), "count": len(mods), "on": sum(1 for m in mods.values() if m.get("enabled"))}


def save_profile(mgr, name):
    """Remember which mods are switched on, and the options picked, under a name (an existing name is replaced)."""
    name = _clean_profile_name(name)
    if not name:
        raise ModError("Give the profile a name.")
    mods = {}
    for m in mgr.installed():
        if m.get("foreign") or m.get("missing"):
            continue
        rec = {"name": m.get("name", str(m["id"])), "enabled": bool(m.get("enabled"))}
        if hasattr(mgr, "option_groups"):
            try:
                groups = mgr.option_groups(m["id"])
            except (ModError, OSError):
                groups = []
            if groups:
                rec["options"] = {g["name"]: list(g.get("selected", [])) for g in groups}
        mods[str(m["id"])] = rec
    if not mods:
        raise ModError("There are no mods in the list to save.")
    with mgr.store.lock:
        mgr.store.extra.setdefault("profiles", {})[name] = {"saved": int(time.time()), "mods": mods}
        mgr.store.save()
    return name


def delete_profile(mgr, name):
    with mgr.store.lock:
        profiles = mgr.store.extra.get("profiles") or {}
        if name not in profiles:
            raise ModError("That profile does not exist.")
        del profiles[name]
        mgr.store.save()


def apply_profile(mgr, name):
    """Switch the mods to what the profile says. Returns {"on","off","options","failed":[(name, why)],"missing":[names no longer
    installed],"left":[names that were installed after the profile was saved: left as they are]}."""
    p = (mgr.store.extra.get("profiles") or {}).get(name)
    if not p:
        raise ModError("That profile does not exist.")
    rec = p.get("mods", {})
    report = {"on": [], "off": [], "options": [], "failed": [], "missing": [], "left": []}
    now = {str(m["id"]): m for m in mgr.installed() if not m.get("foreign")}
    for mod_id, r in rec.items():
        m = now.get(mod_id)
        if m is None or m.get("missing"):
            report["missing"].append(r.get("name", mod_id))
            continue
        try:
            if r.get("options") and hasattr(mgr, "set_options"):
                have = {g["name"]: list(g.get("selected", [])) for g in mgr.option_groups(mod_id)}
                if have != {k: list(v) for k, v in r["options"].items()}:
                    mgr.set_options(mod_id, r["options"])
                    report["options"].append(m["name"])
            if bool(m.get("enabled")) != bool(r.get("enabled")):
                mgr.set_enabled(mod_id, bool(r.get("enabled")))
                report["on" if r.get("enabled") else "off"].append(m["name"])
        except (ModError, OSError) as e:
            report["failed"].append((m.get("name", mod_id), str(e)))
    report["left"] = [m["name"] for k, m in now.items() if k not in rec]
    me.mm_log(f"profile {name!r} applied: {len(report['on'])} on, {len(report['off'])} off, {len(report['failed'])} failed")
    return report


def profile_report_text(name, rep):
    parts = [f"Profile \"{name}\": {len(rep['on'])} switched on, {len(rep['off'])} switched off"
             + (f", options changed for {len(rep['options'])}" if rep["options"] else "") + "."]
    if rep["failed"]:
        parts.append("Could not change: " + "; ".join(f"{n} ({w})" for n, w in rep["failed"][:3]) + ".")
    if rep["missing"]:
        parts.append(f"Not installed any more: {', '.join(rep['missing'][:4])}" + (" ..." if len(rep["missing"]) > 4 else "") + ".")
    if rep["left"]:
        parts.append(f"{len(rep['left'])} mod{'s' if len(rep['left']) != 1 else ''} added after it was saved " + ("were" if len(rep["left"]) != 1 else "was") + " left as they are.")
    return " ".join(parts)


# ------------------------------------------------------------------ dependencies (Thunderstore)
_LOADER_WORDS = ("bepinexpack", "lovely")           # the mod loader is put in place by its own step, it is not listed as a mod


def dep_key(dep):
    try:
        owner, name, _v = me.split_dep(dep)
    except ModError:
        return ""
    return f"{owner}-{name}"


def missing_deps(mgr, m, also=()):
    """The packages ('Owner-Name') a mod needs that are not installed. Loaders are not counted. `also` = names about to be installed."""
    if m.get("foreign") or not m.get("dependencies") or not hasattr(mgr, "installed_names"):
        return []
    have = {str(x).lower() for x in mgr.installed_names()} | {str(x).lower() for x in also}
    out = []
    for dep in m.get("dependencies", []):
        key = dep_key(dep)
        if not key or key.lower() in have or any(w in key.lower() for w in _LOADER_WORDS):
            continue
        if key not in out:
            out.append(key)
    return out


def dependents(mgr, mod_id):
    """The installed mods that list this one as something they need."""
    key = str(mod_id).lower()
    out = []
    for m in mgr.installed():
        if str(m["id"]).lower() == key or m.get("foreign"):
            continue
        if any(dep_key(d).lower() == key for d in m.get("dependencies", [])):
            out.append(m["name"])
    return out


def missing_text(keys):
    names = [k.split("-", 1)[1] if "-" in k else k for k in keys]
    return ", ".join(names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")


# ------------------------------------------------------------------ the clean-up finder
def _norm_name(name):
    s = str(name or "").lower()
    s = re.sub(r"\(already installed\)", "", s)
    s = re.sub(r"\b(v|ver|version)?\s*\d+(\.\d+)+\b", "", s)
    return re.sub(r"[^a-z0-9]+", "", s)


def _fingerprint(path):
    """Size plus a hash of the start and the end of the file: equal files give equal prints (big files are not read whole)."""
    size = path.stat().st_size
    h = hashlib.md5()
    with open(path, "rb") as f:
        h.update(f.read(1 << 20))
        if size > (2 << 20):
            f.seek(-(1 << 20), os.SEEK_END)
            h.update(f.read(1 << 20))
    return size, h.hexdigest()


def find_orphans(mgr):
    """Files in the game's mod folder that no mod in the list owns: [(relative name, size, Path)]. Only for managers that own a whole
    folder (Deadlock's addons, CrossWorlds' ~mods)."""
    if not hasattr(mgr, "scan_folder"):
        return []
    folder, owned = mgr.scan_folder()
    if folder is None or not Path(folder).is_dir():
        return []
    owned = {o.lower() for o in owned}
    out = []
    for dirpath, _dirs, names in os.walk(folder):
        for n in sorted(names):
            full = Path(dirpath) / n
            rel = full.relative_to(folder).as_posix()
            base = rel[:-9] if rel.lower().endswith(".disabled") else rel
            if rel.lower() in owned or base.lower() in owned or n.startswith(".toolbox-"):
                continue
            try:
                out.append((rel, full.stat().st_size, full))
            except OSError:
                continue
    return out


def quarantine(mgr, path):
    """Move a stray file out of the game's mod folder to a folder of its own (nothing is deleted: it can be put back by hand).
    Returns the new place."""
    path = Path(path)
    folder, _owned = mgr.scan_folder()
    rel = path.relative_to(folder)
    dest = backup_base(mgr).parent.parent / "stray files" / mgr.key / rel
    n = 1
    while dest.exists():
        n += 1
        dest = dest.with_name(f"{rel.name}.{n}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.move(str(path), str(dest))
    except OSError as e:
        raise ModError(f"{rel.name} could not be moved. Close the game and try again.") from e
    me.mm_log(f"stray file moved out of the mod folder: {rel.as_posix()} -> {dest}")
    return dest


def find_missing(mgr):
    """Mods in the list whose files are all gone from the game folder."""
    return [m for m in mgr.installed() if m.get("missing") and not m.get("foreign")]


def find_duplicates(mgr):
    """Groups of mods that look like the same mod installed twice (often from two sites): [{"why", "mods": [entries]}]."""
    mods = [m for m in mgr.installed() if not m.get("foreign")]
    groups, used = [], set()
    by_name = {}
    for m in mods:
        key = _norm_name(m.get("name"))
        if key:
            by_name.setdefault(key, []).append(m)
    for ms in by_name.values():
        if len(ms) > 1:
            groups.append({"why": "same name", "mods": ms})
            used.update(str(m["id"]) for m in ms)
    prints = {}
    for m in mods:
        for p in _files_of(mgr, m):
            try:
                prints.setdefault(_fingerprint(p), set()).add(str(m["id"]))
            except OSError:
                continue
    by_id = {str(m["id"]): m for m in mods}
    seen = set()
    for ids in prints.values():
        ids = frozenset(ids)
        if len(ids) < 2 or ids in seen or ids <= used:
            continue
        seen.add(ids)
        groups.append({"why": "identical files", "mods": [by_id[i] for i in sorted(ids)]})
    return groups


def _files_of(mgr, m):
    try:
        return [p for _a, _r, p in mgr.backup_files(m["id"]) if p.is_file() and _a == "root"] if hasattr(mgr, "backup_files") else []
    except (ModError, OSError):
        return []


def findings(mgr):
    """Everything the clean-up window lists: [{"kind": "orphan"|"missing"|"duplicate", "title", "detail", ...}]"""
    out = []
    for rel, size, path in find_orphans(mgr):
        out.append({"kind": "orphan", "title": rel, "detail": f"not part of any mod in the list ({me.human_size(size)})", "path": path})
    for m in find_missing(mgr):
        out.append({"kind": "missing", "title": m["name"], "detail": "its files are gone from the game folder", "id": m["id"]})
    for g in find_duplicates(mgr):
        for m in g["mods"]:
            others = ", ".join(o["name"] for o in g["mods"] if o is not m)
            out.append({"kind": "duplicate", "title": m["name"], "detail": f"{g['why']} as {others}", "id": m["id"],
                        "source": m.get("source") or ("loverslab" if "loverslab" in str(m.get("url", "")) else "")})
    return out


# ------------------------------------------------------------------ install clock: size and time left
def fmt_eta(seconds):
    if seconds is None:
        return ""
    s = int(seconds)
    if s < 10:
        return "a few seconds"
    if s < 60:
        return "under a minute"
    if s < 3600:
        return f"about {round(s / 60)} min"
    h, m = divmod(round(s / 60), 60)
    return f"about {h} h {m} min" if m else f"about {h} h"


class InstallClock:
    """Learns how fast installs go from the progress of the one that runs, and says how long the rest will take."""

    def __init__(self, now=time.time):
        self.now = now
        self.t0 = None
        self.bytes = 0
        self.samples = []
        self.speed = 0.0              # bytes per second, over the installs so far (smoothed)
        self.avg_secs = 0.0           # average time of an install so far (smoothed)

    def start(self, nbytes=0):
        self.t0, self.bytes, self.samples = self.now(), int(nbytes or 0), [(self.now(), 0.0)]

    def tick(self, pct):
        if self.t0 is None:
            return
        self.samples = (self.samples + [(self.now(), float(pct))])[-12:]

    def pct(self):
        return self.samples[-1][1] if self.samples else 0.0

    def eta(self):
        """Seconds until the running install is done, or None while it is too early to tell."""
        if self.t0 is None or len(self.samples) < 2:
            return None
        (t1, p1), (t2, p2) = self.samples[0], self.samples[-1]
        if p2 >= 100:
            return 0.0
        if p2 <= p1 or t2 <= t1:
            return None
        return (100.0 - p2) / ((p2 - p1) / (t2 - t1))

    def abort(self):
        """The install stopped without finishing (it failed or was cancelled): nothing is learned from it."""
        self.t0, self.samples = None, []

    def finish(self):
        if self.t0 is None:
            return
        took = max(self.now() - self.t0, 0.001)
        self.avg_secs = took if not self.avg_secs else 0.6 * self.avg_secs + 0.4 * took
        if self.bytes > 0:
            sp = self.bytes / took
            self.speed = sp if not self.speed else 0.6 * self.speed + 0.4 * sp
        self.t0, self.samples = None, []

    def wait_estimate(self, sizes):
        """Seconds the waiting mods (a list of their sizes in bytes, 0 = unknown) will take, or None when there is no guess yet."""
        if not sizes:
            return 0.0
        if self.speed > 0 and all(sizes):
            return sum(sizes) / self.speed
        if self.avg_secs > 0:
            return self.avg_secs * len(sizes)
        return None
