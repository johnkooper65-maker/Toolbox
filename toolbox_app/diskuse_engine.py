"""Disk analyzer engine (Explorer Tools > Disk analyzer): where the space went.

`scan(root)` walks a drive or folder once and keeps, for every folder, its total size, how many files are in it and
its biggest files (a folder with thousands of small files keeps the rest as one "other files" lump, so a whole drive
fits in memory). Besides the tree it keeps the biggest files of the whole scan and the installers lying in a Downloads
folder, which is what the filters ("biggest files", "not touched for a year", "videos", "installers") are made from.
`squarify` lays sizes out as a treemap. Links and junctions are never followed, and nothing here deletes anything: the
screen asks first, and `remove` / `forget` only update what was scanned.

No screen code in here: the tab and the tests use these functions."""
import heapq
import itertools
import os
import time

FILES_PER_DIR = 40                 # the biggest files kept for every folder
POOL_SIZE = 3000                   # the biggest files kept for the whole scan
INSTALLER_MAX = 2000
VIDEO_EXT = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".mpg", ".mpeg", ".ts", ".3gp"}
INSTALLER_EXT = {".exe", ".msi", ".msix", ".msixbundle", ".appx", ".appxbundle", ".iso", ".dmg", ".pkg", ".apk"}
FILTERS = (("folder", "This folder"), ("biggest", "Biggest files"), ("old", "Not touched for a year"),
           ("videos", "Videos"), ("installers", "Installers left in Downloads"), ("duplicates", "Copies of the same file"))
OLD_DAYS = 365
FILTER_LIMIT = 300


class Cancelled(Exception):
    pass


class DiskUseError(Exception):
    """A problem that is worth showing to the person as it is written."""


class Dir:
    """One folder of a scan."""
    __slots__ = ("name", "path", "parent", "dirs", "size", "count", "top", "other_size", "other_count",
                 "in_downloads", "unreadable")

    def __init__(self, name, path, parent=None):
        self.name, self.path, self.parent = name, path, parent
        self.dirs = []
        self.size = 0                      # everything below, in bytes
        self.count = 0                     # files below
        self.top = []                      # [(size, name, mtime)] the biggest files directly in this folder
        self.other_size = 0                # the rest of the files directly in this folder
        self.other_count = 0
        self.in_downloads = bool(parent and parent.in_downloads) or name.lower() == "downloads"
        self.unreadable = False


class Item:
    """One block / row on screen: a folder, a file, or the lump of the smaller files of a folder."""
    __slots__ = ("kind", "name", "path", "size", "count", "mtime", "ref")

    def __init__(self, kind, name, path, size, count=1, mtime=0.0, ref=None):
        self.kind, self.name, self.path, self.size, self.count, self.mtime, self.ref = kind, name, path, size, count, mtime, ref


class Scan:
    """The result of `scan`."""

    def __init__(self, root_path):
        self.root = Dir(os.path.basename(root_path.rstrip("\\/")) or root_path, root_path)
        self.pool = []                     # [(size, path, mtime)] the biggest files, biggest first (after finish())
        self.installers = []               # [(size, path, mtime)]
        self.files = 0
        self.bytes = 0
        self.unreadable = 0                # folders that could not be read (no permission)
        self.links = 0                     # links and junctions that were skipped
        self.seconds = 0.0
        self.when = time.time()

    # ---- looking things up
    def find_dir(self, path):
        """The Dir at `path` (None when it is not part of this scan)."""
        node = self.root
        try:
            rel = os.path.relpath(os.path.abspath(path), os.path.abspath(self.root.path))
        except ValueError:                 # Windows: the path is on another drive than the scan
            return None
        if rel == ".":
            return node
        if rel.startswith(".."):
            return None
        for part in rel.split(os.sep):
            nxt = next((d for d in node.dirs if os.path.normcase(d.name) == os.path.normcase(part)), None)
            if nxt is None:
                return None
            node = nxt
        return node

    # ---- keeping the numbers right after something was removed on disk
    def _subtract(self, node, size, count):
        while node is not None:
            node.size = max(0, node.size - size)
            node.count = max(0, node.count - count)
            node = node.parent
        self.bytes = max(0, self.bytes - size)
        self.files = max(0, self.files - count)

    def forget(self, path, size=None):
        """A file or folder was removed or moved away: take it out of the numbers. `size` is what the file had (needed
        for a file that is only part of a folder's "other files"). Returns True when something was taken out."""
        path = os.path.abspath(path)
        key = os.path.normcase(path)
        node = self.find_dir(path)
        if node is not None and node.parent is not None:
            node.parent.dirs.remove(node)
            self._subtract(node.parent, node.size, node.count)
            self.pool = [p for p in self.pool if not os.path.normcase(p[1]).startswith(key + os.sep)]
            self.installers = [p for p in self.installers if not os.path.normcase(p[1]).startswith(key + os.sep)]
            return True
        parent = self.find_dir(os.path.dirname(path))
        if parent is None:
            return False
        name = os.path.basename(path)
        hit = next((t for t in parent.top if os.path.normcase(t[1]) == os.path.normcase(name)), None)
        if hit is not None:
            parent.top.remove(hit)
            self._subtract(parent, hit[0], 1)
        elif size is not None and parent.other_count > 0:
            parent.other_size = max(0, parent.other_size - size)
            parent.other_count -= 1
            self._subtract(parent, size, 1)
        else:
            return False
        self.pool = [p for p in self.pool if os.path.normcase(p[1]) != key]
        self.installers = [p for p in self.installers if os.path.normcase(p[1]) != key]
        return True


def _is_link(entry):
    try:
        if entry.is_symlink():
            return True
        junction = getattr(entry, "is_junction", None)
        return bool(junction and junction())
    except OSError:
        return True


def scan(root, cancel=None, progress=None, clock=time.time):
    """Walk `root` and measure it. `progress(files, bytes, folder)` is called now and then; `cancel` is an Event: set it
    and Cancelled is raised. Raises DiskUseError when `root` is not a folder."""
    root = os.path.abspath(str(root or "").strip().strip('"'))
    if not os.path.isdir(root):
        raise DiskUseError("That folder does not exist.")
    t0 = clock()
    result = Scan(root)
    pool, installers = [], []               # min-heaps of (size, counter, path, mtime)
    counter = itertools.count()
    stack = [result.root]
    order = []
    seen = 0
    last_report = clock()
    while stack:
        node = stack.pop()
        order.append(node)
        try:
            it = os.scandir(node.path)
        except OSError:
            node.unreadable = True
            result.unreadable += 1
            continue
        files = []
        with it:
            for entry in it:
                seen += 1
                if seen % 400 == 0:
                    if cancel is not None and cancel.is_set():
                        raise Cancelled("Stopped.")
                    if progress is not None and clock() - last_report > 0.15:
                        last_report = clock()
                        progress(result.files, result.bytes, node.path)
                try:
                    if _is_link(entry):
                        result.links += 1
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        child = Dir(entry.name, entry.path, node)
                        node.dirs.append(child)
                        stack.append(child)
                        continue
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                size, mtime = st.st_size, st.st_mtime
                result.files += 1
                result.bytes += size
                node.count += 1
                node.size += size
                files.append((size, entry.name, mtime))
                if len(pool) < POOL_SIZE or size > pool[0][0]:
                    item = (size, next(counter), entry.path, mtime)
                    if len(pool) < POOL_SIZE:
                        heapq.heappush(pool, item)
                    else:
                        heapq.heapreplace(pool, item)
                if node.in_downloads and os.path.splitext(entry.name)[1].lower() in INSTALLER_EXT:
                    item = (size, next(counter), entry.path, mtime)
                    if len(installers) < INSTALLER_MAX:
                        heapq.heappush(installers, item)
                    elif size > installers[0][0]:
                        heapq.heapreplace(installers, item)
        if len(files) > FILES_PER_DIR:
            files.sort(key=lambda f: f[0], reverse=True)
            node.top = files[:FILES_PER_DIR]
            rest = files[FILES_PER_DIR:]
            node.other_size = sum(f[0] for f in rest)
            node.other_count = len(rest)
        else:
            node.top = sorted(files, key=lambda f: f[0], reverse=True)
    for node in reversed(order):            # children before parents: add every folder's total to its parent
        if node.parent is not None:
            node.parent.size += node.size
            node.parent.count += node.count
    result.pool = [(s, p, m) for s, _c, p, m in sorted(pool, reverse=True)]
    result.installers = [(s, p, m) for s, _c, p, m in sorted(installers, reverse=True)]
    result.seconds = clock() - t0
    result.when = clock()
    if progress is not None:
        progress(result.files, result.bytes, root)
    return result


# ---------------------------------------------------------------------------------------------- what is shown
def folder_items(node):
    """The blocks / rows of one folder, biggest first: its subfolders, its biggest files, and one lump for the rest."""
    items = [Item("dir", d.name, d.path, d.size, d.count, 0.0, d) for d in node.dirs if d.size > 0 or d.count > 0]
    for size, name, mtime in node.top:
        items.append(Item("file", name, os.path.join(node.path, name), size, 1, mtime))
    if node.other_count:
        items.append(Item("other", f"{node.other_count} smaller files", node.path, node.other_size, node.other_count))
    items.sort(key=lambda i: i.size, reverse=True)
    return items


def _file_items(rows, limit=FILTER_LIMIT):
    return [Item("file", os.path.basename(p), p, s, 1, m) for s, p, m in rows[:limit]]


def filter_items(result, kind, now=None, old_days=OLD_DAYS):
    """The files a filter shows, biggest first. kind: biggest / old / videos / installers."""
    now = time.time() if now is None else now
    pool = result.pool
    if kind == "biggest":
        return _file_items(pool)
    if kind == "old":
        cutoff = now - old_days * 86400
        return _file_items([r for r in pool if r[2] < cutoff])
    if kind == "videos":
        return _file_items([r for r in pool if os.path.splitext(r[1])[1].lower() in VIDEO_EXT])
    if kind == "installers":
        return _file_items(result.installers)
    raise DiskUseError("Unknown filter.")


def drives():
    """Roots of the drives on this PC ("C:\\", "D:\\" ...), or "/" where there are no drive letters."""
    if os.name != "nt":
        return ["/"]
    out = []
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{letter}:\\"
        if os.path.exists(root):
            out.append(root)
    return out


def usage(path):
    """(used, total) bytes of the disk `path` is on, or None."""
    try:
        import shutil
        u = shutil.disk_usage(path)
        return u.used, u.total
    except OSError:
        return None


def download_folder():
    from pathlib import Path
    p = Path.home() / "Downloads"
    return str(p) if p.is_dir() else ""


# ---------------------------------------------------------------------------------------------- treemap
def squarify(sizes, x, y, w, h):
    """Rectangles (x0, y0, x1, y1) for `sizes` (biggest first), filling the box (x, y, w, h), in the same order. The
    squarified algorithm: rows are laid along the shorter side while that makes the blocks squarer. Zero sizes get an
    empty rectangle."""
    n = len(sizes)
    rects = [None] * n
    total = float(sum(max(0, s) for s in sizes))
    if n == 0:
        return rects
    if total <= 0 or w <= 0 or h <= 0:
        return [(x, y, x, y)] * n
    scale = (w * h) / total
    areas = [max(0, s) * scale for s in sizes]
    i = 0
    cx, cy, cw, ch = float(x), float(y), float(w), float(h)
    while i < n:
        side = min(cw, ch)
        row = [i]
        worst = _worst([areas[i]], side)
        j = i + 1
        while j < n:
            trial = _worst([areas[k] for k in row] + [areas[j]], side)
            if trial > worst and areas[j] > 0:
                break
            row.append(j)
            worst = trial
            j += 1
        row_area = sum(areas[k] for k in row)
        if cw >= ch:                         # a column on the left
            col_w = row_area / ch if ch else 0
            yy = cy
            for k in row:
                bh = areas[k] / col_w if col_w else 0
                rects[k] = (cx, yy, cx + col_w, yy + bh)
                yy += bh
            cx += col_w
            cw -= col_w
        else:                                # a row on top
            row_h = row_area / cw if cw else 0
            xx = cx
            for k in row:
                bw = areas[k] / row_h if row_h else 0
                rects[k] = (xx, cy, xx + bw, cy + row_h)
                xx += bw
            cy += row_h
            ch -= row_h
        i = j
    return rects


def _worst(areas, side):
    s = sum(areas)
    if s <= 0 or side <= 0:
        return float("inf")
    return max(max(side * side * a / (s * s), (s * s) / (side * side * a)) for a in areas if a > 0) if any(a > 0 for a in areas) else float("inf")


def block_items(items, max_blocks=60, min_share=0.004):
    """The items worth a block of their own, plus (when some are left) one "smaller items" lump: [(Item, ...)]. The
    items must be biggest first."""
    total = sum(i.size for i in items) or 1
    shown, rest = [], []
    for item in items:
        if len(shown) < max_blocks and item.size / total >= min_share:
            shown.append(item)
        else:
            rest.append(item)
    if rest:
        size = sum(i.size for i in rest)
        count = sum(i.count for i in rest)
        if size > 0:
            shown.append(Item("lump", f"{len(rest)} smaller items", "", size, count))
    return shown


# ---------------------------------------------------------------------------------------------- removing
def protected(path, scan_root=None):
    """Why `path` must never be removed from this screen ("" when it may be). Drives, the Windows folder, Program
    Files, the profile folders and the folder that was scanned are all kept out of reach of a stray click."""
    p = os.path.abspath(str(path or ""))
    norm = os.path.normcase(p).rstrip("\\/") or os.sep
    if os.path.dirname(p) == p:
        return "That is a whole drive."
    if scan_root and os.path.normcase(os.path.abspath(scan_root)).rstrip("\\/") == norm:
        return "That is the folder that was scanned. Open it and pick something inside."
    keep = []
    for env in ("SystemRoot", "windir", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "USERPROFILE", "APPDATA",
                "LOCALAPPDATA", "SystemDrive"):
        v = os.environ.get(env)
        if v:
            keep.append(v + ("\\" if env == "SystemDrive" else ""))
    keep.append(os.path.expanduser("~"))
    for k in keep:
        if os.path.normcase(os.path.abspath(k)).rstrip("\\/") == norm:
            return "Windows and your account need that folder."
    for env in ("SystemRoot", "windir", "ProgramFiles", "ProgramFiles(x86)"):
        v = os.environ.get(env)
        if v:
            base = os.path.normcase(os.path.abspath(v)).rstrip("\\/") + os.sep
            if (norm + os.sep).startswith(base):
                return "That is part of Windows or an installed program."
    parts = os.path.normcase(p).replace("\\", "/").split("/")
    if "system volume information" in parts or "$recycle.bin" in parts:
        return "Windows keeps that folder for itself."
    return ""


def remove_path(path):
    """Take a file or folder off the PC: the Recycle Bin on Windows (so it can be brought back), a plain delete
    elsewhere. Returns True when it is gone. Links are removed as links, never followed."""
    import shutil
    from toolbox_app import core
    path = str(path)
    if not os.path.lexists(path):
        return True
    if os.path.islink(path) or os.path.isfile(path):
        done, _failed = core.fs_delete([path])
        return bool(done)
    if os.name == "nt":
        return bool(core._recycle(path))
    try:
        shutil.rmtree(path)
        return True
    except OSError:
        return False
