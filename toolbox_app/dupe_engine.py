"""Duplicate File Finder: find files that are exactly the same, even when the names differ.

Files are compared in three cheap-to-expensive steps so a big folder stays fast: the size, then a hash of the start
(and end) of the file, then a hash of the whole file. Only files that survive all three are called duplicates."""
import hashlib
import os

SKIP_FOLDERS = {"$recycle.bin", "system volume information", "$windows.~bt", "$windows.~ws"}
PARTIAL = 64 * 1024
CHUNK = 1024 * 1024
HIDDEN_ATTR = 0x2                                      # FILE_ATTRIBUTE_HIDDEN


class Cancelled(Exception):
    pass


def _check(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled()


def _hidden(entry, name):
    if name.startswith("."):
        return True
    try:
        return bool(getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0) & HIDDEN_ATTR)
    except OSError:
        return False


def walk_files(folders, min_size=1, hidden=False, cancel=None, progress=None):
    """{size: [(path, mtime)]} for every normal file under `folders` that is at least `min_size` bytes.
    Links are not followed, and a file seen twice (the same folder given twice, a hard link) counts once."""
    by_size = {}
    seen_ids = set()
    seen_dirs = set()
    count = 0
    stack = []
    for f in folders:
        p = os.path.abspath(str(f or "").strip().strip('"'))
        if os.path.isdir(p):
            stack.append(p)
    while stack:
        _check(cancel)
        folder = stack.pop()
        key = os.path.normcase(folder)
        if key in seen_dirs:
            continue
        seen_dirs.add(key)
        try:
            it = os.scandir(folder)
        except OSError:
            continue
        with it:
            for entry in it:
                try:
                    name = entry.name
                    if entry.is_symlink():
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if name.lower() in SKIP_FOLDERS or (not hidden and _hidden(entry, name)):
                            continue
                        stack.append(entry.path)
                        continue
                    if not entry.is_file(follow_symlinks=False) or (not hidden and _hidden(entry, name)):
                        continue
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if st.st_size < max(1, int(min_size)):
                    continue
                if st.st_ino:
                    ident = (st.st_dev, st.st_ino)
                    if ident in seen_ids:
                        continue
                    seen_ids.add(ident)
                by_size.setdefault(st.st_size, []).append((entry.path, st.st_mtime))
                count += 1
        if progress and count % 200 < 5:
            progress("listing", count, 0)
    return by_size


def _hash(path, size, cancel, whole):
    h = hashlib.blake2b(digest_size=20)
    with open(path, "rb") as f:
        if whole:
            while True:
                _check(cancel)
                block = f.read(CHUNK)
                if not block:
                    break
                h.update(block)
        else:
            h.update(f.read(PARTIAL))
            if size > 2 * PARTIAL:
                f.seek(-PARTIAL, os.SEEK_END)
                h.update(f.read(PARTIAL))
    return h.hexdigest()


def _split(files, size, cancel, whole, progress, stage, counter):
    """Group `files` [(path, mtime)] by hash: [(hash, files)]; groups of one are dropped."""
    groups = {}
    for path, mtime in files:
        _check(cancel)
        try:
            digest = _hash(path, size, cancel, whole)
        except OSError:
            continue
        finally:
            counter[0] += 1
            if progress and (counter[0] % 10 == 0 or whole):
                progress(stage, counter[0], counter[1])
        groups.setdefault(digest, []).append((path, mtime))
    return [(d, g) for d, g in groups.items() if len(g) > 1]


def scan(folders, min_size=1, hidden=False, cancel=None, progress=None):
    """Duplicate groups under `folders`: [{"size", "hash", "files": [{"path", "mtime"}]}], the groups wasting the most
    space first. `progress(stage, done, total)` is called now and then; set `cancel` (an Event) to stop - Cancelled is
    raised."""
    by_size = walk_files(folders, min_size, hidden, cancel, progress)
    candidates = {s: f for s, f in by_size.items() if len(f) > 1}
    total = sum(len(f) for f in candidates.values())
    out = []
    quick = [0, total]
    survivors = []
    for size, files in candidates.items():
        for _d, g in _split(files, size, cancel, False, progress, "checking", quick):
            survivors.append((size, g))
    full = [0, sum(len(g) for _s, g in survivors)]
    for size, files in survivors:
        for digest, g in _split(files, size, cancel, True, progress, "comparing", full):
            out.append({"size": size, "hash": digest,
                        "files": [{"path": p, "mtime": m} for p, m in sorted(g, key=lambda x: x[1])]})
    out.sort(key=lambda g: g["size"] * (len(g["files"]) - 1), reverse=True)
    return out


def find_copies(reference, folders, hidden=True, cancel=None, progress=None):
    """Every file under `folders` that is exactly the same as the `reference` file (which may itself be anywhere).
    Returns {"size", "hash", "reference", "files": [{"path", "mtime"}]} with the reference first and its copies after it
    (oldest first); "files" has just the reference when there are no copies."""
    ref = os.path.abspath(str(reference))
    st = os.stat(ref)
    size = st.st_size
    ref_hash = _hash(ref, size, cancel, True) if size else ""
    copies = []
    if size:
        by_size = walk_files(folders, size, hidden, cancel, progress)
        todo = [(p, m) for p, m in by_size.get(size, []) if os.path.normcase(os.path.abspath(p)) != os.path.normcase(ref)]
        for i, (path, mtime) in enumerate(todo, 1):
            _check(cancel)
            try:
                if _hash(path, size, cancel, False) != _hash(ref, size, cancel, False):
                    continue
                if _hash(path, size, cancel, True) == ref_hash:
                    copies.append((path, mtime))
            except OSError:
                continue
            finally:
                if progress and (i % 10 == 0 or i == len(todo)):
                    progress("comparing", i, len(todo))
    files = [{"path": ref, "mtime": st.st_mtime}] + [{"path": p, "mtime": m} for p, m in sorted(copies, key=lambda x: x[1])]
    return {"size": size, "hash": ref_hash, "reference": ref, "files": files}


def wasted(group):
    """Bytes that could be freed by keeping only one copy."""
    return group["size"] * (len(group["files"]) - 1)


def extras(group, keep="oldest"):
    """The paths to remove from `group` so one copy stays: the oldest ('oldest'), the newest ('newest') or the first
    one listed ('first')."""
    files = group["files"]
    if keep == "newest":
        keeper = max(range(len(files)), key=lambda i: files[i]["mtime"])
    elif keep == "first":
        keeper = 0
    else:
        keeper = min(range(len(files)), key=lambda i: files[i]["mtime"])
    return [f["path"] for i, f in enumerate(files) if i != keeper]


def check_removal(groups, paths):
    """None when removing `paths` still leaves one copy in every group; otherwise the group (1-based number) that
    would lose all its copies."""
    chosen = {os.path.normcase(p) for p in paths}
    for n, g in enumerate(groups, 1):
        if g["files"] and all(os.path.normcase(f["path"]) in chosen for f in g["files"]):
            return n
    return None


def format_size(n):
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024.0
