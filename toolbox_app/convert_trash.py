"""The converter's "delete the original after converting" safety net.

An original is not erased: it is moved into a holding folder and can be put back for 15 minutes. After that it is
deleted for good the next time anything calls purge_expired() (the launcher does that every minute and on start).
Everything is a plain file plus one small manifest, so a crash never loses a file silently: an item whose manifest is
missing is left alone."""
import json
import shutil
import time
import uuid
from pathlib import Path

from toolbox_app import core

HOLD_SECONDS = 15 * 60
MANIFEST = "manifest.json"


def root():
    d = Path(core.DATA_DIR) / "convert_holding"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _items(now=None):
    out = []
    for d in sorted(root().iterdir()):
        mf = d / MANIFEST
        if not d.is_dir() or not mf.is_file():
            continue
        try:
            info = json.loads(mf.read_text(encoding="utf-8"))
            out.append((d, info))
        except (OSError, ValueError):
            continue
    return out


def hold(path, now=None):
    """Move `path` into the holding folder. Returns the item id, or None if it could not be moved."""
    path = Path(path)
    if not path.is_file():
        return None
    now = time.time() if now is None else now
    iid = uuid.uuid4().hex[:12]
    d = root() / iid
    try:
        d.mkdir()
        shutil.move(str(path), str(d / path.name))
        (d / MANIFEST).write_text(json.dumps({"id": iid, "name": path.name, "from": str(path), "at": now,
                                              "until": now + HOLD_SECONDS}), encoding="utf-8")
    except OSError:
        shutil.rmtree(d, ignore_errors=True)
        return None
    return iid


def pending(now=None):
    """[{id, name, from, at, until, left}] for items that can still be restored (soonest first)."""
    now = time.time() if now is None else now
    rows = []
    for _d, info in _items():
        left = info.get("until", 0) - now
        if left > 0:
            rows.append(dict(info, left=int(left)))
    return sorted(rows, key=lambda r: r["until"])


def restore(iid, now=None):
    """Put an original back where it was (next to a clashing file if needed). Returns the restored Path or None."""
    now = time.time() if now is None else now
    for d, info in _items():
        if info.get("id") != iid:
            continue
        src = d / info["name"]
        if not src.is_file():
            return None
        dest = Path(info["from"])
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                dest = dest.with_name(f"{dest.stem} (restored){dest.suffix}")
            shutil.move(str(src), str(dest))
        except OSError:
            return None
        shutil.rmtree(d, ignore_errors=True)
        return dest
    return None


def restore_all(ids=None, now=None):
    n = 0
    for row in pending(now):
        if ids is None or row["id"] in ids:
            if restore(row["id"], now):
                n += 1
    return n


def purge_expired(now=None):
    """Delete (for good) everything whose 15 minutes are over. Returns how many items went."""
    now = time.time() if now is None else now
    gone = 0
    for d, info in _items():
        if info.get("until", 0) <= now:
            shutil.rmtree(d, ignore_errors=True)
            gone += 1
    return gone
