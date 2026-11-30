"""Quarantine: a folder where files that Malware Checker flagged are kept so they can't do any harm.

A flagged file is MOVED here (it leaves its old place), renamed to <id>.qrt so Windows has no program to open it
with, marked read-only and (on Windows) given a "nobody may run this" permission. Nothing in here can be started,
changed or opened by accident. The person then picks one of three things for each file:
  - Restore it (and not block it again): it goes back to where it came from, and Toolbox remembers its fingerprint so the
    same file is not quarantined a second time;
  - Delete it for good;
  - Look for copies of it on the PC (Explorer Tools > Duplicate Finder).

Settings: config key "quarantine" = {"auto": True}  (move detected files here by themselves; on by default).
Data: DATA_DIR/quarantine/<id>.qrt, DATA_DIR/quarantine/index.json, DATA_DIR/quarantine_allowed.json."""
import json
import os
import shutil
import stat
import subprocess
import sys
import time
import uuid
from pathlib import Path

from toolbox_app import core
from toolbox_app import malware_engine as me

KEY = "quarantine"
EXT = ".qrt"
INDEX_NAME = "index.json"
README_NAME = "READ ME - quarantined files.txt"
README = ("Files in this folder were flagged by Toolbox's Malware Checker and moved here so they can't harm anything.\n"
          "They are renamed, read-only and blocked from running. Use Toolbox > Malware Checker > Quarantine to restore,\n"
          "delete or look for copies of a file. Please don't open or rename files here by hand.\n")
FINDINGS_KEPT = 8
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class QuarantineError(Exception):
    pass


def folder():
    return core.DATA_DIR / "quarantine"


def index_path():
    return folder() / INDEX_NAME


def allowed_path():
    return core.DATA_DIR / "quarantine_allowed.json"


# ------------------------------------------------------------------------------ settings
def auto_on():
    cfg = core.load_config().get(KEY, {})
    cfg = cfg if isinstance(cfg, dict) else {}
    return bool(cfg.get("auto", True))


def _cfg():
    cfg = core.load_config().get(KEY, {})
    return dict(cfg) if isinstance(cfg, dict) else {}


def set_auto(on):
    cfg = _cfg()
    cfg["auto"] = bool(on)
    core.save_config({KEY: cfg})


EXPIRE_MAX_DAYS = 3650


def expire_days():
    """After how many days quarantined files are deleted by themselves (0 = never, the default)."""
    try:
        return max(0, min(EXPIRE_MAX_DAYS, int(_cfg().get("expire_days", 0))))
    except (TypeError, ValueError):
        return 0


def set_expire_days(days):
    cfg = _cfg()
    try:
        cfg["expire_days"] = max(0, min(EXPIRE_MAX_DAYS, int(days)))
    except (TypeError, ValueError):
        cfg["expire_days"] = 0
    core.save_config({KEY: cfg})
    return cfg["expire_days"]


def detected(verdict):
    """Does this scan verdict count as 'detected' (suspicious or malicious)?"""
    return me.RANK.get(verdict, -1) >= me.RANK[me.SUSPICIOUS]


# ------------------------------------------------------------------------------ locking a file
def _windows():
    return sys.platform.startswith("win")


def run_command(args):
    """Runs a helper program (icacls / attrib). Tests replace this."""
    return subprocess.run(args, capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)


def lock_file(path):
    """Read-only, and on Windows hidden and not allowed to run. Best effort: a failure never loses the file."""
    path = str(path)
    try:
        os.chmod(path, stat.S_IREAD)
    except OSError:
        pass
    if _windows():
        for args in (["icacls", path, "/deny", "*S-1-1-0:(X)"], ["attrib", "+R", "+H", path]):
            try:
                run_command(args)
            except (OSError, subprocess.SubprocessError):
                pass


def unlock_file(path):
    """Undo lock_file so the file can be moved or deleted."""
    path = str(path)
    if _windows():
        for args in (["attrib", "-R", "-H", path], ["icacls", path, "/remove:d", "*S-1-1-0"]):
            try:
                run_command(args)
            except (OSError, subprocess.SubprocessError):
                pass
    try:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    except OSError:
        pass


# ------------------------------------------------------------------------------ the list
def _load_json(path, default):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return data


def _save_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def entries():
    """The quarantined files, newest first: [{id, name, orig_path, size, sha256, verdict, label, reason, when, source,
    findings}] (only those whose file is still in the folder)."""
    data = _load_json(index_path(), [])
    out = []
    for e in data if isinstance(data, list) else []:
        if isinstance(e, dict) and e.get("id") and (folder() / (str(e["id"]) + EXT)).exists():
            out.append(e)
    out.sort(key=lambda e: e.get("when", 0), reverse=True)
    return out


def _save_entries(items):
    _save_json(index_path(), items)


def get(entry_id):
    return next((e for e in entries() if e["id"] == entry_id), None)


def file_of(entry):
    """Where the quarantined file is kept (the .qrt file)."""
    return folder() / (str(entry["id"]) + EXT)


def lookup_by_file(path):
    """The entry for a file inside the quarantine folder (by its .qrt name), or None."""
    p = Path(str(path))
    try:
        if p.parent.resolve() != folder().resolve():
            return None
    except OSError:
        return None
    return get(p.stem)


# ------------------------------------------------------------------------------ the "don't block it" list
def _allow_data():
    data = _load_json(allowed_path(), {})
    data = data if isinstance(data, dict) else {}
    return {"sha256": [str(x).lower() for x in data.get("sha256", []) if isinstance(x, str)],
            "paths": [str(x) for x in data.get("paths", []) if isinstance(x, str)]}


def is_allowed(sha256="", path=""):
    data = _allow_data()
    if sha256 and sha256.lower() in data["sha256"]:
        return True
    return bool(path) and os.path.normcase(str(path)) in {os.path.normcase(p) for p in data["paths"]}


def allow(sha256="", path=""):
    data = _allow_data()
    if sha256 and sha256.lower() not in data["sha256"]:
        data["sha256"].append(sha256.lower())
    if path and os.path.normcase(str(path)) not in {os.path.normcase(p) for p in data["paths"]}:
        data["paths"].append(str(path))
    _save_json(allowed_path(), data)


def forget_allowed(sha256="", path=""):
    data = _allow_data()
    data["sha256"] = [h for h in data["sha256"] if h != sha256.lower()]
    data["paths"] = [p for p in data["paths"] if os.path.normcase(p) != os.path.normcase(str(path))]
    _save_json(allowed_path(), data)


# ------------------------------------------------------------------------------ moving files in and out
def _move(src, dst):
    try:
        os.replace(src, dst)
    except OSError:
        shutil.copy2(src, dst)                           # another drive: copy first, remove the original only when it worked
        try:
            os.remove(src)
        except OSError as e:
            try:
                os.remove(dst)
            except OSError:
                pass
            raise QuarantineError(f"The file is in use or protected, so it could not be moved ({e.strerror or e}).") from e


def _result_findings(res):
    out = []
    for f in res.get("findings", []) or []:
        if isinstance(f, dict) and (f.get("points") or f.get("sev") in ("high", "medium")):
            out.append(str(f.get("text", ""))[:200])
    return out[:FINDINGS_KEPT]


def detection_info(res):
    """Which scanner caught a file and what it found: ([{"scanner", "detail"}], main scanner name).
    Windows Defender and VirusTotal are named when they flagged it; otherwise it was Toolbox's own checks."""
    out = []
    d = res.get("defender") or {}
    if d.get("state") == "threat":
        for t in d.get("threats", []) or []:
            out.append({"scanner": "Windows Defender", "detail": str(t)[:200]})
    v = res.get("vt") or {}
    if v.get("state") == "known" and (v.get("malicious") or v.get("suspicious")):
        total = sum(int(v.get(k, 0) or 0) for k in ("malicious", "suspicious", "harmless", "undetected"))
        names = ", ".join(str(n) for n in (v.get("names") or [])[:4])
        out.append({"scanner": "VirusTotal", "detail": f"{v.get('malicious', 0)} malicious and {v.get('suspicious', 0)} "
                                                       f"suspicious out of {total} engines" + (f" ({names})" if names else "")})
    for f in res.get("findings", []) or []:
        if isinstance(f, dict) and f.get("source", "built-in") == "built-in" and (f.get("points") or 0) > 0:
            out.append({"scanner": "Toolbox built-in checks", "detail": str(f.get("text", ""))[:200]})
    if not out and res.get("reason"):
        out.append({"scanner": "Toolbox built-in checks", "detail": str(res["reason"])[:200]})
    return out[:FINDINGS_KEPT], (out[0]["scanner"] if out else "")


def details_of(entry):
    """Everything known about why an entry is here, with entries written by older versions filled in from their reason
    text: {"scanner", "detections": [{"scanner","detail"}], "when", "source"}."""
    dets = entry.get("detections")
    scanner = entry.get("scanner", "")
    if not dets:
        reason = str(entry.get("reason", ""))
        if reason.startswith("Windows Defender"):
            scanner = scanner or "Windows Defender"
        elif "VirusTotal" in reason:
            scanner = scanner or "VirusTotal"
        else:
            scanner = scanner or "Toolbox built-in checks"
        dets = [{"scanner": scanner, "detail": reason}] if reason else []
        dets += [{"scanner": "Toolbox built-in checks", "detail": t} for t in entry.get("findings", []) or []]
    return {"scanner": scanner or (dets[0]["scanner"] if dets else ""), "detections": dets,
            "when": entry.get("when", 0), "source": entry.get("source", "scan")}


def expires_at(entry, days=None):
    """When this file will be deleted automatically (a timestamp), or None when auto-delete is off."""
    days = expire_days() if days is None else days
    return (entry.get("when", 0) + days * 86400) if days else None


def purge_expired(now=None):
    """Delete the quarantined files that are older than the chosen number of days. Returns how many went."""
    days = expire_days()
    if not days:
        return 0
    now = time.time() if now is None else now
    gone = 0
    for e in entries():
        if expires_at(e, days) <= now:
            try:
                if delete(e["id"]):
                    gone += 1
            except QuarantineError:
                continue
    return gone


SOURCE_NAMES = {"scan": "a scan", "downloads": "the Downloads watch", "workflow": "a workflow", "sorter": "the Downloads sorter"}
EXPORT_FIELDS = ("File name", "Original location", "Size (bytes)", "SHA-256", "Result", "Reason", "Scanner",
                 "Detections", "Quarantined on", "Found by", "Auto-delete on")


def report_rows(items=None):
    rows = []
    for e in (entries() if items is None else items):
        d = details_of(e)
        exp = expires_at(e)
        rows.append({
            "File name": e.get("name", ""), "Original location": e.get("orig_path", ""),
            "Size (bytes)": int(e.get("size", 0) or 0), "SHA-256": e.get("sha256", ""),
            "Result": e.get("label", ""), "Reason": e.get("reason", ""), "Scanner": d["scanner"],
            "Detections": "; ".join(f"{x['scanner']}: {x['detail']}" for x in d["detections"]),
            "Quarantined on": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e.get("when") or 0)),
            "Found by": SOURCE_NAMES.get(d["source"], str(d["source"])),
            "Auto-delete on": time.strftime("%Y-%m-%d", time.localtime(exp)) if exp else ""})
    return rows


def export_report(path, items=None):
    """Write a report of the quarantined files: .csv (opens in Excel), .json, or anything else as plain text.
    Returns the number of files in it. Raises QuarantineError when the file can't be written."""
    import csv
    import io
    rows = report_rows(items)
    path = Path(path)
    ext = path.suffix.lower()
    try:
        if ext == ".json":
            path.write_text(json.dumps({"made": time.strftime("%Y-%m-%d %H:%M:%S"), "files": rows}, indent=1,
                                       ensure_ascii=False), encoding="utf-8")
        elif ext == ".csv":
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=list(EXPORT_FIELDS))
            w.writeheader()
            w.writerows(rows)
            path.write_text(buf.getvalue(), encoding="utf-8-sig", newline="")      # BOM: Excel reads the accents right
        else:
            lines = [f"Toolbox quarantine report - {time.strftime('%Y-%m-%d %H:%M')} - {len(rows)} file(s)", ""]
            for r in rows:
                lines += [f"{r['File name']}"] + [f"  {k}: {r[k]}" for k in EXPORT_FIELDS[1:] if r[k] != ""] + [""]
            path.write_text("\n".join(lines), encoding="utf-8")
    except OSError as e:
        raise QuarantineError(f"The report could not be saved ({e.strerror or e}).") from e
    return len(rows)


def quarantine(res, source="scan"):
    """Move the file a scan result is about into quarantine. Returns the new entry. Raises QuarantineError."""
    src = Path(str(res["path"]))
    if not src.is_file():
        raise QuarantineError("The file is no longer there.")
    try:
        if src.parent.resolve() == folder().resolve():
            raise QuarantineError("That file is already in quarantine.")
    except OSError:
        pass
    sha = str(res.get("sha256") or "")
    if not sha:
        try:
            sha = me.sha256_of(src)
        except Exception:                                # noqa: BLE001
            sha = ""
    base = folder()
    try:
        base.mkdir(parents=True, exist_ok=True)
        readme = base / README_NAME
        if not readme.exists():
            readme.write_text(README, encoding="utf-8")
    except OSError as e:
        raise QuarantineError(f"The quarantine folder could not be made ({e.strerror or e}).") from e
    entry_id = uuid.uuid4().hex[:12]
    dst = base / (entry_id + EXT)
    try:
        size = src.stat().st_size
    except OSError:
        size = int(res.get("size", 0) or 0)
    _move(str(src), str(dst))
    lock_file(dst)
    detections, scanner = detection_info(res)
    entry = {"id": entry_id, "name": src.name, "orig_path": str(src), "size": size, "sha256": sha,
             "verdict": res.get("verdict", me.SUSPICIOUS), "label": res.get("label", ""), "reason": res.get("reason", ""),
             "when": time.time(), "source": source, "findings": _result_findings(res),
             "scanner": scanner, "detections": detections}
    items = _load_json(index_path(), [])
    items = items if isinstance(items, list) else []
    items.append(entry)
    _save_entries(items)
    return entry


def _free_name(directory, name):
    target = Path(directory) / name
    if not target.exists():
        return target
    stem, ext = os.path.splitext(name)
    n = 1
    while True:
        cand = Path(directory) / (f"{stem} (restored{'' if n == 1 else ' ' + str(n)}){ext}")
        if not cand.exists():
            return cand
        n += 1


def restore(entry_id, directory=None, dont_block=True):
    """Put a file back (at its old place, or in `directory`) and, by default, never quarantine that file again.
    Returns the path it now has."""
    entry = get(entry_id)
    if entry is None:
        raise QuarantineError("That file is not in quarantine any more.")
    src = file_of(entry)
    if directory:
        target_dir = Path(directory)
    else:
        target_dir = Path(entry["orig_path"]).parent
    if not target_dir.is_dir():
        raise QuarantineError("The folder it came from is gone. Choose a folder to put it in.")
    target = _free_name(target_dir, entry["name"])
    unlock_file(src)
    try:
        _move(str(src), str(target))
    except (QuarantineError, OSError) as e:
        lock_file(src)
        raise QuarantineError(str(e)) from e
    if dont_block:
        allow(entry.get("sha256", ""), str(target))
    items = [e for e in _load_json(index_path(), []) if isinstance(e, dict) and e.get("id") != entry_id]
    _save_entries(items)
    return target


def delete(entry_id):
    """Delete a quarantined file for good."""
    entry = get(entry_id)
    items = [e for e in _load_json(index_path(), []) if isinstance(e, dict) and e.get("id") != entry_id]
    if entry is None:
        _save_entries(items)
        return False
    src = file_of(entry)
    unlock_file(src)
    try:
        os.remove(src)
    except OSError as e:
        lock_file(src)
        raise QuarantineError(f"The file could not be deleted ({e.strerror or e}).") from e
    _save_entries(items)
    return True


def clear_missing():
    """Forget index lines whose file is gone (somebody removed it by hand)."""
    keep = entries()
    _save_entries(keep)
    return len(keep)
