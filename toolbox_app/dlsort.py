"""Downloads sorter: tidies new downloads into Images / Videos / Documents / Archives (and more) folders.

The flow for every new file (the same watcher as the Downloads watch, see dlwatch.py):
  1. a new file appears in the Downloads folder and has finished downloading;
  2. Malware Checker scans it;
  3. a clearly bad result goes to quarantine (see quarantine_engine.py);
  4. "No threats found": Toolbox looks at the extension and moves the file into the matching folder, and a
     notification says where it went;
  5. anything uncertain (a few things to check, could not be scanned, too big to scan) is NOT moved and NOT treated as
     safe: it waits in the "Needs your review" list until the person decides.

Settings: config key "downloadsorter" = {"on", "scan", "categories": {name: {"on", "exts", "dest"}}}.
The folder that is watched is the Downloads watch's folder (dlwatch.settings()["folder"]).
State (what was sorted - so it can be undone - and what needs review): DATA_DIR/downloadsort.json."""
import json
import os
import shutil
import threading
import time
from pathlib import Path

from toolbox_app import core
from toolbox_app.core import load_config, save_config

KEY = "downloadsorter"
LOCK = threading.RLock()            # the watcher's helper thread and the tool's buttons both change the state file
HISTORY_MAX = 60
REVIEW_MAX = 60

# name -> (extensions, switched on by default)
DEFAULT_CATEGORIES = {
    "Images": ("jpg jpeg png gif bmp webp tif tiff heic heif svg ico avif", True),
    "Videos": ("mp4 mkv avi mov wmv webm flv m4v mpg mpeg 3gp", True),
    "Documents": ("pdf doc docx xls xlsx ppt pptx txt rtf odt ods odp csv md epub", True),
    "Archives": ("zip rar 7z tar gz tgz bz2 xz iso", True),
    "Music": ("mp3 wav flac ogg m4a aac opus wma", False),
    "Programs": ("exe msi msix apk", False),
}


def parse_exts(text):
    """'jpg, .PNG  gif' -> ['jpg', 'png', 'gif'] (no dots, lower case, no repeats)."""
    out = []
    for part in str(text or "").replace(",", " ").replace(";", " ").split():
        e = part.strip().lstrip(".").lower()
        if e and e.isalnum() and e not in out:
            out.append(e)
    return out


def default_categories():
    return {name: {"on": on, "exts": parse_exts(exts), "dest": ""} for name, (exts, on) in DEFAULT_CATEGORIES.items()}


def settings():
    cfg = load_config().get(KEY, {})
    cfg = cfg if isinstance(cfg, dict) else {}
    cats = default_categories()
    saved = cfg.get("categories", {})
    if isinstance(saved, dict):
        for name, c in saved.items():
            if not isinstance(c, dict):
                continue
            base = cats.setdefault(str(name), {"on": True, "exts": [], "dest": ""})
            if "on" in c:
                base["on"] = bool(c["on"])
            if isinstance(c.get("exts"), list):
                base["exts"] = parse_exts(" ".join(str(x) for x in c["exts"]))
            if isinstance(c.get("dest"), str):
                base["dest"] = c["dest"].strip()
    return {"on": bool(cfg.get("on", False)), "scan": bool(cfg.get("scan", True)), "categories": cats}


def set_settings(on=None, scan=None, categories=None):
    cur = settings()
    if on and not cur["on"]:
        from toolbox_app import dlwatch
        if not dlwatch.settings()["on"]:
            dlwatch.mark_now()                           # only files that arrive from now on are sorted automatically
    new = {"on": cur["on"] if on is None else bool(on), "scan": cur["scan"] if scan is None else bool(scan),
           "categories": cur["categories"] if categories is None else categories}
    save_config({KEY: new})
    return new


def set_category(name, on=None, exts=None, dest=None):
    cur = settings()
    c = cur["categories"].setdefault(name, {"on": True, "exts": [], "dest": ""})
    if on is not None:
        c["on"] = bool(on)
    if exts is not None:
        c["exts"] = parse_exts(exts) if isinstance(exts, str) else parse_exts(" ".join(exts))
    if dest is not None:
        c["dest"] = str(dest).strip()
    return set_settings(categories=cur["categories"])


def category_of(filename, cfg=None):
    """The category a file belongs to by its extension (only switched-on categories), or None."""
    cfg = cfg or settings()
    ext = os.path.splitext(filename)[1].lstrip(".").lower()
    if not ext:
        return None
    for name, c in cfg["categories"].items():
        if c["on"] and ext in c["exts"]:
            return name
    return None


def destination_dir(category, watch_folder, cfg=None):
    """Where files of this category go: the category's own folder if one was chosen, else a subfolder of the
    watched folder named like the category."""
    cfg = cfg or settings()
    custom = cfg["categories"].get(category, {}).get("dest", "")
    return Path(custom) if custom else Path(watch_folder) / category


def unique_path(directory, name):
    target = Path(directory) / name
    if not target.exists():
        return target
    stem, ext = os.path.splitext(name)
    n = 1
    while True:
        cand = Path(directory) / f"{stem} ({n}){ext}"
        if not cand.exists():
            return cand
        n += 1


def move_file(src, directory):
    """Move a file into `directory` (made if needed; a name already used gets ' (1)'). Returns the new path.
    Raises OSError when it cannot be moved (the file is in use ...)."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = unique_path(directory, Path(src).name)
    try:
        os.replace(str(src), str(target))
    except OSError:
        shutil.copy2(str(src), str(target))
        try:
            os.remove(str(src))
        except OSError:
            try:
                os.remove(str(target))
            except OSError:
                pass
            raise
    return target


# ------------------------------------------------------------------------------ state
def _locked(fn):
    def run(*a, **k):
        with LOCK:
            return fn(*a, **k)
    run.__name__, run.__doc__ = fn.__name__, fn.__doc__
    return run


def state_path():
    return core.DATA_DIR / "downloadsort.json"


def load_state():
    try:
        data = json.loads(state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}

    def clean(items, need):
        return [i for i in (items if isinstance(items, list) else []) if isinstance(i, dict) and all(i.get(k) for k in need)]
    return {"sorted": clean(data.get("sorted"), ("src", "dst"))[-HISTORY_MAX:],
            "review": clean(data.get("review"), ("path",))[-REVIEW_MAX:]}


def save_state(state):
    try:
        core.DATA_DIR.mkdir(parents=True, exist_ok=True)
        out = {"sorted": state.get("sorted", [])[-HISTORY_MAX:], "review": state.get("review", [])[-REVIEW_MAX:]}
        tmp = state_path().with_suffix(".tmp")
        tmp.write_text(json.dumps(out), encoding="utf-8")
        os.replace(tmp, state_path())
    except OSError:
        pass


@_locked
def record_sorted(src, dst, category, name=None):
    state = load_state()
    state["sorted"].append({"name": name or Path(dst).name, "src": str(src), "dst": str(dst), "category": category,
                            "when": time.time()})
    save_state(state)


@_locked
def add_review(res, why="", mtime=None):
    """Remember a file that needs the person's decision (replaces an older line for the same path)."""
    state = load_state()
    state["review"] = [r for r in state["review"] if os.path.normcase(r["path"]) != os.path.normcase(str(res["path"]))]
    state["review"].append({"path": str(res["path"]), "name": res.get("name") or Path(str(res["path"])).name,
                            "verdict": res.get("verdict", ""), "label": res.get("label", ""),
                            "reason": why or res.get("reason", ""), "when": time.time(), "mtime": mtime})
    save_state(state)


@_locked
def drop_review(path):
    state = load_state()
    state["review"] = [r for r in state["review"] if os.path.normcase(r["path"]) != os.path.normcase(str(path))]
    save_state(state)


@_locked
def undo(dst):
    """Move a sorted file back to where it came from. Returns the path it has now. Raises OSError if it cannot."""
    state = load_state()
    line = next((s for s in reversed(state["sorted"]) if os.path.normcase(s["dst"]) == os.path.normcase(str(dst))), None)
    if line is None:
        raise OSError("That move is not in the list any more.")
    if not os.path.isfile(line["dst"]):
        raise OSError("The file is no longer where it was sorted to.")
    back = move_file(line["dst"], Path(line["src"]).parent)
    state["sorted"] = [s for s in state["sorted"] if s is not line and s != line]
    save_state(state)
    return back


@_locked
def clear_history():
    state = load_state()
    state["sorted"] = []
    save_state(state)
