"""Reading and unpacking archives for the quick viewer's explorer: zip (and jar / apk / cbz ...), tar (and .tar.gz / .bz2 / .xz),
a single .gz / .bz2 / .xz file, rar, 7z, iso disc images (ISO 9660 / Joliet / Rock Ridge / UDF, read directly, never mounted) -
and with 7-Zip or Windows' own tar.exe (bsdtar) also cab, wim, cpio, lzh, zst and anything else those know. No windows in here.

    arc = open_archive(path)          # raises ArchiveError (or PasswordRequired)
    arc.entries                       # [Entry]
    arc.extract(entries_or_None, dest, progress=fn, cancel=threading.Event())
"""
import bisect
import bz2
import gzip
import io
import lzma
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import threading
import time
import zipfile
import zlib
from pathlib import Path

from toolbox_app import iso_engine

NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0


_OPENING_PASSWORD = None          # set by open_archive while a reader is being built (file names hidden behind a password)


class ArchiveError(Exception):
    pass


class PasswordRequired(ArchiveError):
    pass


class Cancelled(ArchiveError):
    pass


class ToolMissing(ArchiveError):
    pass


class Entry:
    __slots__ = ("name", "is_dir", "size", "packed", "mtime", "encrypted", "ref", "crc")

    def __init__(self, name, is_dir=False, size=0, packed=None, mtime=None, encrypted=False, ref=None, crc=None):
        name = name.replace("\\", "/")
        while name.startswith("./"):
            name = name[2:]
        self.name = "" if name == "." else name.strip("/")
        self.is_dir = is_dir
        self.size = size or 0
        self.packed = packed
        self.mtime = mtime                    # a time.struct_time-like tuple or None
        self.encrypted = encrypted
        self.ref = ref
        self.crc = crc

    @property
    def base(self):
        return self.name.rsplit("/", 1)[-1]

    @property
    def parent(self):
        return self.name.rsplit("/", 1)[0] if "/" in self.name else ""


def safe_join(dest, name):
    """dest/name, refusing anything that would land outside dest ('../x', '/etc/x', 'C:\\x'). None if unsafe."""
    name = name.replace("\\", "/")
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts) or re.match(r"^[A-Za-z]:", parts[0]):
        return None
    clean = [re.sub(r'[<>:"|?*\x00-\x1f]', "_", p).rstrip(" .") or "_" for p in parts] if os.name == "nt" else parts
    target = os.path.normpath(os.path.join(dest, *clean))
    root = os.path.normpath(dest)
    if os.path.commonpath([root, target]) != root:
        return None
    return target


def fmt_size(n):
    n = float(n or 0)
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{int(n):,} bytes" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024


def natural_key(name):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


# ------------------------------------------------------------------------------------------ the folder tree
class Tree:
    """The entries of an archive as folders: listdir('a/b') -> [Entry] directly inside (missing folders are made up)."""

    def __init__(self, entries):
        self.dirs = {"": {}}
        self.files = {}
        self.by_name = {}
        self._sorted = None                   # (names, entries) of the files in name order, built when first needed
        self.pos = {}                         # name -> place in the archive (a solid archive unpacks fastest in its own order)
        for i, e in enumerate(entries):
            if not e.name:
                continue
            self.by_name[e.name] = e
            self.pos[e.name] = i
            parts = e.name.split("/")
            for i in range(1, len(parts)):
                parent = "/".join(parts[:i - 1])
                folder = "/".join(parts[:i])
                self.dirs.setdefault(parent, {})
                self.dirs[parent].setdefault(parts[i - 1], None)
                self.dirs.setdefault(folder, {})
            parent = e.parent
            self.dirs.setdefault(parent, {})
            if e.is_dir:
                self.dirs[parent][e.base] = e
                self.dirs.setdefault(e.name, {})
            else:
                self.files.setdefault(parent, []).append(e)

    def folders(self, path):
        """Sorted [(name, Entry or None)] of the folders directly inside `path`."""
        items = self.dirs.get(path, {})
        return sorted(items.items(), key=lambda kv: natural_key(kv[0]))

    def listdir(self, path):
        """[(name, is_dir, Entry or None)] folders first, then files, each in natural order."""
        out = [(n, True, e) for n, e in self.folders(path)]
        out += [(e.base, False, e) for e in sorted(self.files.get(path, []), key=lambda x: natural_key(x.base))]
        return out

    def folder_size(self, path):
        total = n = 0
        prefix = path + "/" if path else ""
        for name, e in self.by_name.items():
            if not e.is_dir and (not path or name.startswith(prefix)):
                total += e.size
                n += 1
        return n, total

    def under(self, path):
        """All file entries inside a folder (and its subfolders). A sorted list + bisect: picking many folders of a
        big archive is not one scan of every entry per folder."""
        if self._sorted is None:
            pairs = sorted(((n, e) for n, e in self.by_name.items() if not e.is_dir), key=lambda p: p[0])
            self._sorted = ([p[0] for p in pairs], [p[1] for p in pairs])
        names, ents = self._sorted
        if not path:
            return list(ents)
        lo = bisect.bisect_left(names, path + "/")
        hi = bisect.bisect_left(names, path + "0")            # "0" is the character right after "/"
        return ents[lo:hi]

    def search(self, text, limit=5000):
        t = text.lower()
        out = []
        for name, e in self.by_name.items():
            if t in name.lower():
                out.append(e)
                if len(out) >= limit:
                    break
        return sorted(out, key=lambda e: natural_key(e.name))


# ------------------------------------------------------------------------------------------ external tools
def bundled_unrar(windows=None, roots=None):
    """The UnRAR.exe that comes inside Toolbox itself (the 'vendor' folder, put into the installer by the build), so RAR files
    unpack on a PC that has no 7-Zip or WinRAR. None off Windows or when the file isn't there."""
    if windows is None:
        windows = os.name == "nt"
    if not windows:
        return None
    if roots is None:
        roots = []
        if getattr(sys, "frozen", False):
            if getattr(sys, "_MEIPASS", None):
                roots.append(Path(sys._MEIPASS))
            roots.append(Path(sys.executable).parent)
        roots.append(Path(__file__).resolve().parent.parent)
    for r in roots:
        for sub in ("vendor", "tools", "_internal/vendor"):
            f = Path(r) / sub / "UnRAR.exe"
            if f.is_file():
                return str(f)
    return None


def find_tool(kind):
    """Path of UnRAR ('unrar': the one inside Toolbox first), or 7-Zip ('7z') or bsdtar ('tar') if the PC has one."""
    if kind == "unrar":
        own = bundled_unrar()
        if own:
            return own
    names = {"7z": ("7z", "7za", "7zr", "7zz"), "tar": ("bsdtar", "tar"), "unrar": ("unrar", "UnRAR")}[kind]
    here = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
    extra = []
    if os.name == "nt":
        pf = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
              os.environ.get("LOCALAPPDATA", "")]
        if kind == "7z":
            extra += [os.path.join(p, "7-Zip", "7z.exe") for p in pf if p] + [str(here / "tools" / "7z.exe"), str(here / "7z.exe")]
        elif kind == "unrar":
            extra += [os.path.join(p, "WinRAR", "UnRAR.exe") for p in pf if p] + [str(here / "tools" / "UnRAR.exe")]
        else:
            extra += [os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "tar.exe")]
    for n in names:
        p = shutil.which(n)
        if p:
            if kind == "tar" and not _is_bsdtar(p):
                continue
            return p
    for p in extra:
        if p and os.path.isfile(p):
            return p
    return None


_BSDTAR = {}


def _is_bsdtar(path):
    if path not in _BSDTAR:
        try:
            out = subprocess.run([path, "--version"], capture_output=True, timeout=10, creationflags=NO_WINDOW)
            _BSDTAR[path] = b"bsdtar" in (out.stdout + out.stderr).lower() or b"libarchive" in (out.stdout + out.stderr).lower()
        except Exception:                                         # noqa: BLE001
            _BSDTAR[path] = False
    return _BSDTAR[path]


def _run(cmd, cancel=None, timeout=None, tick=None):
    """Run a command (no window); stop it when `cancel` is set. `tick()` is called about 4 times a second while it runs
    (for a progress bar). -> (returncode, stdout bytes, stderr bytes)."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    out = {}

    def reader():
        out["o"], out["e"] = p.communicate()
    th = threading.Thread(target=reader, daemon=True)
    th.start()
    t0 = time.time()
    n = 0
    while th.is_alive():
        th.join(0.1)
        n += 1
        if tick is not None and n % 3 == 0:
            try:
                tick()
            except Exception:                                     # noqa: BLE001 - a progress bar must never break unpacking
                pass
        if cancel is not None and cancel.is_set():
            p.kill()
            th.join(2)
            raise Cancelled("Stopped")
        if timeout and time.time() - t0 > timeout:
            p.kill()
            raise ArchiveError("That took too long")
    return p.returncode, out.get("o", b""), out.get("e", b"")


ZIP_FAST_METHODS = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2)


def zip_fast_ok(info):
    """Members the parallel unpacker handles itself (not encrypted; stored, deflate or bzip2)."""
    return not (info.flag_bits & 0x1) and info.compress_type in ZIP_FAST_METHODS


def zip_member_to(raw, info, out, check, count):
    """Write one zip member to `out`, reading the zip file through the open file `raw` (so threads don't share a file position).
    check() raises to stop; count(n) is told how many bytes went out. Verifies the CRC-32 like zipfile does."""
    raw.seek(info.header_offset)
    head = raw.read(30)
    if len(head) != 30 or head[:4] != b"PK\x03\x04":
        raise zipfile.BadZipFile("Bad magic number for file header")
    nlen, elen = struct.unpack("<HH", head[26:30])
    raw.seek(info.header_offset + 30 + nlen + elen)
    left = info.compress_size
    method = info.compress_type
    dec = zlib.decompressobj(-15) if method == zipfile.ZIP_DEFLATED else (bz2.BZ2Decompressor() if method == zipfile.ZIP_BZIP2 else None)
    crc = 0

    def put(data):
        nonlocal crc
        if data:
            crc = zlib.crc32(data, crc)
            out.write(data)
            count(len(data))
    while left > 0:
        check()
        data = raw.read(min(left, 1 << 20))
        if not data:
            raise zipfile.BadZipFile("Truncated zip file")
        left -= len(data)
        if method == zipfile.ZIP_DEFLATED:
            while data:                                           # bounded output per step: a zip bomb can't eat the memory
                put(dec.decompress(data, 1 << 23))
                data = dec.unconsumed_tail
        elif dec is not None:
            put(dec.decompress(data))
        else:
            put(data)
    if method == zipfile.ZIP_DEFLATED:
        put(dec.flush())
    if (crc & 0xFFFFFFFF) != info.CRC:
        raise zipfile.BadZipFile(f"Bad CRC-32 for file {info.filename!r}")


def parallel_workers(nfiles, nbytes):
    """How many threads to unpack with: 1 for a file or two, up to 4 for a real pile of them."""
    if nfiles < 2 or os.environ.get("TOOLBOX_NO_PARALLEL"):
        return 1
    if nfiles < 4 and nbytes < (8 << 20):
        return 1
    return max(1, min(4, os.cpu_count() or 1, nfiles))


# ------------------------------------------------------------------------------------------ base class
class Archive:
    kind = "archive"

    def __init__(self, path):
        self.path = str(path)
        self.entries = []
        self.password = _OPENING_PASSWORD
        self.comment = ""

    def close(self):
        pass

    def tree(self):
        """The folder tree of this archive, built once."""
        t = getattr(self, "_tree_cache", None)
        if t is None or getattr(self, "_tree_len", -1) != len(self.entries):
            t = self._tree_cache = Tree(self.entries)
            self._tree_len = len(self.entries)
        return t

    def want(self, entries):
        """The file entries to unpack: the chosen ones (folders expand to what is inside them), or everything."""
        files = [e for e in self.entries if not e.is_dir]
        if entries is None:
            return files, [e for e in self.entries if e.is_dir]
        chosen = {}
        folders = []
        tree = self.tree()
        for e in entries:
            if e.is_dir:
                folders.append(e)
                for f in tree.under(e.name):
                    chosen[f.name] = f
            else:
                chosen[e.name] = e
        pos = tree.pos
        return sorted(chosen.values(), key=lambda f: pos.get(f.name, 0)), folders

    def extract(self, entries, dest, progress=None, cancel=None, strip=None):
        """Unpack `entries` (None = all) into `dest`. progress(done_bytes, total_bytes, name). -> number of files written.
        `strip` = a folder path to leave off the front of the names (for 'extract this folder here')."""
        files, folders = self.want(entries)
        total = sum(e.size for e in files) or 1
        done = 0
        count = 0
        os.makedirs(dest, exist_ok=True)
        for d in folders:
            t = safe_join(dest, _strip(d.name, strip))
            if t:
                os.makedirs(t, exist_ok=True)
        for e in files:
            if cancel is not None and cancel.is_set():
                raise Cancelled("Stopped")
            target = safe_join(dest, _strip(e.name, strip))
            if target is None:
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if progress:
                progress(done, total, e.name)
            self._extract_one(e, target, lambda n: progress and progress(done + n, total, e.name), cancel)
            done += e.size
            count += 1
        if progress:
            progress(total, total, "")
        return count

    def _extract_one(self, entry, target, step, cancel):
        with self.open_entry(entry) as src, open(target, "wb") as out:
            n = 0
            while True:
                if cancel is not None and cancel.is_set():
                    out.close()
                    try:
                        os.remove(target)
                    except OSError:
                        pass
                    raise Cancelled("Stopped")
                buf = src.read(1 << 20)
                if not buf:
                    break
                out.write(buf)
                n += len(buf)
                step(n)

    def open_entry(self, entry):
        raise ArchiveError("Can't read single files of this kind of archive")

    def read(self, entry, limit=None):
        with self.open_entry(entry) as f:
            return f.read(limit) if limit else f.read()


def _strip(name, strip):
    if strip and name.startswith(strip + "/"):
        return name[len(strip) + 1:]
    return name


def _mtime(t):
    try:
        return tuple(t[:6])
    except Exception:                                             # noqa: BLE001
        return None


# ------------------------------------------------------------------------------------------ zip
class ZipArchive(Archive):
    kind = "zip"

    def __init__(self, path):
        super().__init__(path)
        try:
            self.zf = zipfile.ZipFile(path)
        except zipfile.BadZipFile as e:
            raise ArchiveError(f"This isn't a valid zip file ({e})")
        self.comment = (self.zf.comment or b"").decode("utf-8", "replace")
        for i in self.zf.infolist():
            name = i.filename
            if i.flag_bits & 0x800 == 0 and any(ord(c) > 127 for c in name):
                try:                                               # many tools write UTF-8 names without saying so
                    name = name.encode("cp437").decode("utf-8")
                except UnicodeError:
                    pass
            self.entries.append(Entry(name, i.is_dir(), i.file_size, i.compress_size, _mtime(i.date_time),
                                      bool(i.flag_bits & 1), i, i.CRC))

    def open_entry(self, entry):
        info = entry.ref
        if info.flag_bits & 1 and not self.password:
            raise PasswordRequired("This file is protected with a password")
        try:
            return self.zf.open(info, pwd=self.password.encode("utf-8") if self.password else None)
        except RuntimeError as e:
            if "password" in str(e).lower():
                raise PasswordRequired("Wrong password" if self.password else "This file is protected with a password")
            raise ArchiveError(str(e))
        except NotImplementedError as e:
            raise ArchiveError(f"This zip uses a method Toolbox can't unpack ({e})")

    def _extract_one(self, entry, target, step, cancel):
        try:
            super()._extract_one(entry, target, step, cancel)
        except (zipfile.BadZipFile, RuntimeError) as e:
            if "password" in str(e).lower():
                raise PasswordRequired("Wrong password")
            raise ArchiveError(str(e))

    def extract(self, entries, dest, progress=None, cancel=None, strip=None):
        """Several files at once on several threads (zlib lets go of the GIL, and creating files is mostly waiting on the
        disk / virus scanner, so this is much faster than one after another). One file or a tiny selection: the plain way."""
        files, folders = self.want(entries)
        total = sum(e.size for e in files) or 1
        workers = parallel_workers(len(files), total)
        if workers < 2 or not all(zip_fast_ok(e.ref) for e in files):
            return super().extract(entries, dest, progress, cancel, strip)
        os.makedirs(dest, exist_ok=True)
        for d in folders:
            t = safe_join(dest, _strip(d.name, strip))
            if t:
                os.makedirs(t, exist_ok=True)
        jobs, made = [], set()
        for e in files:
            target = safe_join(dest, _strip(e.name, strip))
            if target is None:
                continue
            folder = os.path.dirname(target)
            if folder not in made:
                os.makedirs(folder, exist_ok=True)
                made.add(folder)
            jobs.append((e, target))
        jobs.sort(key=lambda j: -j[0].size)                       # the big ones first: the threads finish together
        lock = threading.Lock()
        state = {"done": 0, "err": None, "next": 0}
        def stop_now():
            if state["err"] is not None or (cancel is not None and cancel.is_set()):
                raise Cancelled("Stopped")

        def count(n, name):
            with lock:
                state["done"] += n
                if progress:
                    progress(state["done"], total, name)

        def work():
            try:
                raw = open(self.path, "rb")                       # each thread reads the file on its own: no shared position
            except OSError as ex:
                with lock:
                    state["err"] = state["err"] or ArchiveError(f"Couldn't read the zip ({ex})")
                return
            with raw:
                while True:
                    with lock:
                        if state["err"] is not None or (cancel is not None and cancel.is_set()) or state["next"] >= len(jobs):
                            return
                        e, target = jobs[state["next"]]
                        state["next"] += 1
                    try:
                        with open(target, "wb") as out:
                            zip_member_to(raw, e.ref, out, stop_now, lambda n, name=e.name: count(n, name))
                    except BaseException as ex:                   # noqa: BLE001
                        try:
                            os.remove(target)
                        except OSError:
                            pass
                        if isinstance(ex, zipfile.BadZipFile):
                            ex = ArchiveError(str(ex))
                        with lock:
                            if state["err"] is None or isinstance(state["err"], Cancelled):
                                state["err"] = ex
                        return

        threads = [threading.Thread(target=work, daemon=True) for _ in range(workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        if cancel is not None and cancel.is_set():
            raise Cancelled("Stopped")
        if state["err"] is not None:
            raise state["err"]
        if progress:
            progress(total, total, "")
        return len(jobs)

    def close(self):
        self.zf.close()


# ------------------------------------------------------------------------------------------ tar and single compressed files
class TarArchive(Archive):
    kind = "tar"

    def __init__(self, path):
        super().__init__(path)
        try:
            self.tf = tarfile.open(path, "r:*")
        except (tarfile.TarError, OSError, EOFError) as e:
            raise ArchiveError(f"This isn't a readable tar file ({e})")
        for m in self.tf:                                          # (streams through it once: the member list)
            if (m.isdir() or m.isfile()) and m.name not in (".", "./"):
                self.entries.append(Entry(m.name, m.isdir(), m.size, None, _mtime(time.localtime(m.mtime)), False, m))

    def open_entry(self, entry):
        f = self.tf.extractfile(entry.ref)
        if f is None:
            raise ArchiveError("Can't read this item")
        return f

    def close(self):
        self.tf.close()


class SingleArchive(Archive):
    """name.txt.gz / .bz2 / .xz / .lzma: one file inside."""
    kind = "single"

    def __init__(self, path):
        super().__init__(path)
        p = Path(path)
        self.opener = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open, ".lzma": lzma.open}.get(p.suffix.lower())
        if self.opener is None:
            raise ArchiveError("Unknown compression")
        inner = p.stem if p.stem else "file"
        size = 0
        if p.suffix.lower() == ".gz":
            try:
                with open(path, "rb") as f:
                    f.seek(-4, 2)
                    size = int.from_bytes(f.read(4), "little")
            except OSError:
                pass
        self.entries.append(Entry(inner, False, size, p.stat().st_size, _mtime(time.localtime(p.stat().st_mtime)), False, None))

    def open_entry(self, entry):
        return self.opener(self.path, "rb")


class IsoArchive(Archive):
    """A disc image (ISO 9660 with Joliet / Rock Ridge, or UDF) read straight from the file - nothing is mounted."""
    kind = "iso"

    def __init__(self, path):
        super().__init__(path)
        try:
            items, self.label = iso_engine.open_image(path)
        except iso_engine.IsoError as e:
            raise ArchiveError(str(e)) from None
        self.comment = "Disc image (%s)" % self.label
        for i in items:
            self.entries.append(Entry(i.name, i.is_dir, i.size, None, i.mtime, False, i.extents))

    def open_entry(self, entry):
        if entry.is_dir or entry.ref is None:
            raise ArchiveError("That is a folder")
        if entry.ref and entry.ref[0][0] == "inline":
            return io.BytesIO(entry.ref[0][1])
        return iso_engine.ExtentFile(self.path, entry.ref, entry.size)


# ------------------------------------------------------------------------------------------ rar (listing in pure Python)
def _setup_rarfile():
    import rarfile
    rarfile.PATH_SEP = "/"
    tool = find_tool("unrar")
    if tool:
        rarfile.UNRAR_TOOL = tool
    sevenz = find_tool("7z")
    if sevenz:
        rarfile.SEVENZIP_TOOL = sevenz
    bsd = find_tool("tar")
    if bsd:
        rarfile.BSDTAR_TOOL = bsd
    return rarfile


class RarArchive(Archive):
    kind = "rar"

    def __init__(self, path):
        super().__init__(path)
        try:
            rarfile = _setup_rarfile()
        except ImportError:
            raise ArchiveError("rarfile isn't available")
        self.rarfile = rarfile
        try:
            self.rf = rarfile.RarFile(path)
        except rarfile.NeedFirstVolume:
            raise ArchiveError("This is a later part of a split RAR. Open the first part (.part1.rar or .rar) instead.")
        except rarfile.PasswordRequired:
            raise PasswordRequired("This RAR hides even its file names behind a password")
        except (rarfile.Error, OSError) as e:
            raise ArchiveError(f"This isn't a readable RAR file ({e})")
        self.comment = self.rf.comment or ""
        for i in self.rf.infolist():
            self.entries.append(Entry(i.filename, i.is_dir(), i.file_size, i.compress_size, _mtime(i.date_time),
                                      i.needs_password(), i, getattr(i, "CRC", None)))

    def open_entry(self, entry):
        rarfile = self.rarfile
        info = entry.ref
        if info.needs_password() and not self.password:
            raise PasswordRequired("This file is protected with a password")
        try:
            return self.rf.open(info, pwd=self.password)
        except rarfile.PasswordRequired:
            raise PasswordRequired("This file is protected with a password")
        except rarfile.RarCannotExec:
            raise ToolMissing()
        except rarfile.BadRarFile as e:
            raise PasswordRequired("Wrong password") if self.password else ArchiveError(str(e))
        except rarfile.Error as e:
            raise ArchiveError(str(e))

    def _extract_one(self, entry, target, step, cancel):
        try:
            super()._extract_one(entry, target, step, cancel)
        except self.rarfile.RarCannotExec:
            raise ToolMissing()
        except self.rarfile.PasswordRequired:
            raise PasswordRequired("This file is protected with a password")
        except self.rarfile.Error as e:
            raise ArchiveError(str(e))

    def extract(self, entries, dest, progress=None, cancel=None, strip=None):
        files, _folders = self.want(entries)
        if len(files) >= 2 and not os.environ.get("TOOLBOX_NO_RAR_BATCH"):
            # One unpacker run for the whole selection. File by file starts UnRAR once per file, and in a solid RAR every
            # one of those runs has to read through everything in front of its file again.
            try:
                done = self._batch(entries, files, dest, progress, cancel, strip)
                if done is not None:
                    return done
            except (PasswordRequired, Cancelled):
                raise
            except Exception:                                      # noqa: BLE001 - anything odd: the file-by-file way below
                pass
        try:
            return super().extract(entries, dest, progress, cancel, strip)
        except (PasswordRequired, Cancelled):
            raise
        except ArchiveError as first:                              # unrar missing or too old for this RAR: try 7-Zip / tar
            ext = ExternalArchive.for_extract(self.path, self.entries, self.password)
            if ext is None:
                if isinstance(first, ToolMissing):
                    raise ArchiveError("This RAR could not be unpacked: Toolbox's own RAR unpacker (vendor\\UnRAR.exe) was not found. "
                                       "Reinstall Toolbox, or copy that file next to Toolbox.exe.")
                raise
            return ext.extract(entries, dest, progress, cancel, strip)

    def close(self):
        self.rf.close()

    def _batch(self, entries, files, dest, progress, cancel, strip):
        """All of `files` with one UnRAR run (or one 7-Zip run). None when that isn't possible here."""
        unrar = find_tool("unrar")
        if unrar is None:
            ext = ExternalArchive.for_extract(self.path, self.entries, self.password)
            if ext is None or ext.tool[0] != "7z":
                return None
            return ext.extract(entries, dest, progress, cancel, strip)
        if any(c in e.name for e in files for c in "*?"):          # names UnRAR would read as masks
            return None
        import tempfile
        os.makedirs(dest, exist_ok=True)
        tmp = tempfile.mkdtemp(prefix=".tbx", dir=dest) if strip else None
        root = tmp or dest
        wanted = [(e, safe_join(root, e.name)) for e in files]
        if any(t is None for _e, t in wanted):
            wanted = [(e, t) for e, t in wanted if t is not None]
        total = sum(e.size for e, _t in wanted) or 1
        if progress:
            progress(0, total, "Unpacking...")
        names = [e.name.replace("/", os.sep) for e, _t in wanted]
        batches, cur, size = [], [], 0
        for n in names:
            if cur and size + len(n) + 3 > 24000:                  # Windows allows about 32,000 characters on a command line
                batches.append(cur)
                cur, size = [], 0
            cur.append(n)
            size += len(n) + 3
        batches.append(cur)

        def tick():
            if progress:
                got = 0
                for _e, t in wanted:
                    try:
                        got += os.path.getsize(t)
                    except OSError:
                        pass
                progress(min(got, total), total, "Unpacking...")
        try:
            for b in batches:
                cmd = [unrar, "x", "-y", "-o+", "-idq", "-p" + (self.password or "-"), self.path] + b + [root.rstrip("\\/") + os.sep]
                rc, out, err = _run(cmd, cancel=cancel, tick=tick)
                msg = (out + err).decode("utf-8", "replace")
                if rc != 0:
                    if re.search(r"password|encrypted", msg, re.I) and any(e.encrypted for e, _t in wanted):
                        raise PasswordRequired("Wrong password" if self.password else "This RAR is protected with a password")
                    return None
            for _e, t in wanted:
                if not os.path.isfile(t):                          # UnRAR "succeeded" but a file isn't there: do it the careful way
                    return None
            if strip:
                for e, t in wanted:
                    target = safe_join(dest, _strip(e.name, strip))
                    if target is None:
                        continue
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    if os.path.exists(target):
                        os.remove(target)
                    shutil.move(t, target)
            if progress:
                progress(total, total, "")
            return len(wanted)
        finally:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------------------------------ 7z (pure Python when py7zr is there)
class SevenZipArchive(Archive):
    kind = "7z"

    def __init__(self, path):
        super().__init__(path)
        try:
            import py7zr
        except ImportError:
            raise ArchiveError("py7zr isn't available")
        self.py7zr = py7zr
        try:
            self.sz = py7zr.SevenZipFile(path, "r", password=self.password or None)
        except (py7zr.exceptions.PasswordRequired, py7zr.exceptions.Bad7zFile) as e:
            if isinstance(e, py7zr.exceptions.PasswordRequired) or self.password:
                raise PasswordRequired("Wrong password" if self.password else "This 7z hides even its file names behind a password")
            raise ArchiveError(f"Toolbox's own 7z reader couldn't open this ({e})")
        except Exception as e:                                    # noqa: BLE001
            raise ArchiveError(f"Toolbox's own 7z reader couldn't open this ({e})")
        self.encrypted = self.sz.needs_password()
        for i in self.sz.list():
            self.entries.append(Entry(i.filename, i.is_directory, i.uncompressed, i.compressed, _mtime(i.creationtime.timetuple()) if i.creationtime else None,
                                      self.encrypted, i, i.crc32))

    def extract(self, entries, dest, progress=None, cancel=None, strip=None):
        py7zr = self.py7zr
        if self.encrypted and not self.password:
            raise PasswordRequired("This 7z is protected with a password")
        files, folders = self.want(entries)
        if not files and entries is not None:
            return 0
        total = sum(e.size for e in files) or 1
        os.makedirs(dest, exist_ok=True)
        for d in folders:
            t = safe_join(dest, _strip(d.name, strip))
            if t:
                os.makedirs(t, exist_ok=True)
        wanted = {e.name for e in files}
        state = {"done": 0, "cur": None, "name": "", "open": None}

        class Out(py7zr.io.Py7zIO):
            def __init__(self, name):
                self.f = None
                n = name.replace("\\", "/")
                d = dest.replace("\\", "/").rstrip("/") + "/"
                if n.startswith(d):                                # py7zr hands over the full target path
                    n = n[len(d):]
                n = n.strip("/")
                if state["open"] is not None:
                    state["open"].close()
                state["open"] = self
                self.path = None
                target = safe_join(dest, _strip(n, strip)) if n in wanted else None
                if target:
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    self.f = open(target, "wb")
                    self.path = target
                    state["cur"], state["name"] = target, n
                    if progress:
                        progress(state["done"], total, n)

            def write(self, s):
                if cancel is not None and cancel.is_set():
                    raise Cancelled("Stopped")
                if self.f is not None:
                    self.f.write(s)
                    state["done"] += len(s)
                return len(s)

            def read(self, size=None):
                return b""

            def seek(self, offset, whence=0):
                return 0

            def flush(self):
                pass

            def size(self):
                return self.f.tell() if self.f else 0

            def close(self):
                if self.f is not None:
                    self.f.close()
                    self.f = None
                    state["cur"] = None
                    if progress:
                        progress(state["done"], total, state["name"])

        class Factory(py7zr.io.WriterFactory):
            def create(self, filename):
                return Out(filename)
        try:
            try:
                self.sz.close()
            except Exception:                                      # noqa: BLE001 - a failed earlier run leaves it half shut
                pass
            self.sz = py7zr.SevenZipFile(self.path, "r", password=self.password or None)
            self.sz.extract(path=dest, targets=None if entries is None else sorted(wanted), factory=Factory())
            if state["open"] is not None:
                state["open"].close()
        except Exception as e:                                    # noqa: BLE001
            o = state["open"]
            partial = o.path if o is not None and o.f is not None else None
            if o is not None:
                o.close()
            if partial:
                try:
                    os.remove(partial)
                except OSError:
                    pass
            if isinstance(e, Cancelled) or (cancel is not None and cancel.is_set()):
                raise Cancelled("Stopped")
            if isinstance(e, py7zr.exceptions.PasswordRequired):
                raise PasswordRequired("Wrong password" if self.password else "This 7z is protected with a password")
            if self.encrypted and self.password:                   # py7zr reports a wrong password as corrupt data
                raise PasswordRequired("Wrong password")
            raise ArchiveError(f"Couldn't unpack this 7z ({e})")
        return len(files)

    def close(self):
        try:
            self.sz.close()
        except Exception:                                         # noqa: BLE001
            pass


# ------------------------------------------------------------------------------------------ anything else, through 7-Zip or bsdtar
_TAR_LINE = re.compile(r"^(?P<mode>[-dlcbpsh][rwxsStT\-]{9})[+@.]?\s+\d+\s+(?P<owner>.+?)\s+(?P<size>\d+)\s+"
                       r"(?P<date>[A-Z][a-z]{2}\s+\d{1,2}\s+(?:\d{1,2}:\d{2}|\d{4}))\s(?P<name>.+)$")


def parse_bsdtar_list(text):
    """Entries from `bsdtar -tvf` output (permissions, owner, size, date, name)."""
    out = []
    for line in text.splitlines():
        m = _TAR_LINE.match(line.rstrip("\r"))
        if not m:
            continue
        name = m.group("name")
        if m.group("mode")[0] == "l" and " -> " in name:
            name = name.split(" -> ")[0]
        if m.group("mode")[0] == "h" and " link to " in name:
            name = name.split(" link to ")[0]
        d = m.group("mode")[0] == "d"
        out.append(Entry(name.rstrip("/"), d, int(m.group("size")) if not d else 0))
    return out


def parse_7z_list(text):
    """Entries from `7z l -slt` output (blocks of 'Key = value' lines after the '----------' line)."""
    entries = []
    block = {}
    in_list = False
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if line.startswith("----------"):
            in_list = True
            continue
        if not in_list:
            continue
        if not line.strip():
            _add_7z(entries, block)
            block = {}
            continue
        if " = " in line:
            k, v = line.split(" = ", 1)
            block[k.strip()] = v
    _add_7z(entries, block)
    return entries


def _add_7z(entries, b):
    if not b or "Path" not in b:
        return
    attr = b.get("Attributes", "")
    is_dir = b.get("Folder", "-") == "+" or attr.startswith("D") or "D_" in attr[:3]
    size = int(b["Size"]) if b.get("Size", "").isdigit() else 0
    packed = int(b["Packed Size"]) if b.get("Packed Size", "").isdigit() else None
    mt = None
    m = re.match(r"(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)", b.get("Modified", ""))
    if m:
        mt = tuple(int(x) for x in m.groups())
    entries.append(Entry(b["Path"], is_dir, size, packed, mt, b.get("Encrypted", "-") == "+", None, b.get("CRC")))


class ExternalArchive(Archive):
    kind = "external"

    def __init__(self, path):
        super().__init__(path)
        self.tool = self._pick_tool()
        if self.tool is None:
            raise ArchiveError("To open this kind of archive Toolbox needs 7-Zip (7-zip.org), or Windows 10/11's built-in tar.exe.")
        self.entries = self._list()
        if not self.entries:
            raise ArchiveError("Nothing could be read from this file (is it damaged, or not an archive?)")

    @classmethod
    def for_extract(cls, path, entries, password):
        """An external unpacker for a file another reader has already listed (None if the PC has no 7-Zip / bsdtar)."""
        self = cls.__new__(cls)
        Archive.__init__(self, path)
        self.entries, self.password = entries, password
        self.tool = self._pick_tool()
        return self if self.tool else None

    def _pick_tool(self):
        t = find_tool("7z")
        if t:
            return ("7z", t)
        t = find_tool("tar")
        return ("tar", t) if t else None

    def _list(self):
        kind, exe = self.tool
        if kind == "7z":
            rc, out, err = _run([exe, "l", "-slt", "-ba" if False else "-y", "-p" + (self.password or ""), self.path], timeout=120)
            text = out.decode("utf-8", "replace")
            ents = parse_7z_list(text)
            if not ents and (b"password" in (out + err).lower() or b"Wrong password" in (out + err)):
                raise PasswordRequired("This archive is protected with a password")
            if ents and any(e.encrypted for e in ents) and not self.password:
                pass
            return ents
        rc, out, err = _run([exe, "-tvf", self.path], timeout=120)
        ents = parse_bsdtar_list(out.decode("utf-8", "replace"))
        if not ents and rc != 0:
            raise ArchiveError((err.decode("utf-8", "replace").strip() or "Couldn't read this archive")[:300])
        return ents

    def extract(self, entries, dest, progress=None, cancel=None, strip=None):
        kind, exe = self.tool
        files, folders = self.want(entries)
        os.makedirs(dest, exist_ok=True)
        if progress:
            progress(0, 1, "Unpacking...")
        names = None if entries is None else [e.name for e in (files + folders)]
        if strip:
            return self._staged(files, folders, dest, progress, cancel, strip)
        if kind == "7z":
            cmd = [exe, "x", "-y", "-aoa", f"-o{dest}", "-p" + (self.password or ""), self.path] + (names or [])
        else:
            cmd = [exe, "-xf", self.path, "-C", dest] + (names or [])
        rc, out, err = _run(cmd, cancel=cancel)
        msg = (out + err).decode("utf-8", "replace")
        if rc != 0:
            if any(e.encrypted for e in files) and re.search(r"password|encrypted", msg, re.I):
                raise PasswordRequired("Wrong password" if self.password else "This archive is protected with a password")
            errs = [l.strip() for l in msg.splitlines() if l.strip().lower().startswith(("error", "can not", "cannot", "unsupported"))]
            raise ArchiveError("; ".join(errs[:3])[:300] or "Couldn't unpack this archive")
        if progress:
            progress(1, 1, "")
        return len(files)

    def _staged(self, files, folders, dest, progress, cancel, strip):
        import tempfile
        with tempfile.TemporaryDirectory(prefix="tbx") as tmp:
            self.extract([e for e in files], tmp, progress, cancel)
            for e in files:
                src = safe_join(tmp, e.name)
                target = safe_join(dest, _strip(e.name, strip))
                if src and target and os.path.isfile(src):
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    shutil.move(src, target)
        return len(files)

    def open_entry(self, entry):
        import io
        import tempfile
        with tempfile.TemporaryDirectory(prefix="tbx") as tmp:
            self.extract([entry], tmp)
            p = safe_join(tmp, entry.name)
            with open(p, "rb") as f:
                return io.BytesIO(f.read())


# ------------------------------------------------------------------------------------------ choosing
def sniff(path):
    try:
        with open(path, "rb") as f:
            head = f.read(600)
    except OSError as e:
        raise ArchiveError(f"Couldn't read the file ({e})")
    if head.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        return "zip"
    if head.startswith(b"Rar!\x1a\x07"):
        return "rar"
    if head.startswith(b"7z\xbc\xaf\x27\x1c"):
        return "7z"
    if head[257:262] == b"ustar":
        return "tar"
    if head.startswith(b"\x1f\x8b"):
        return "gz"
    if head.startswith(b"BZh"):
        return "bz2"
    if head.startswith(b"\xfd7zXZ\x00"):
        return "xz"
    return None


def open_archive(path, password=None):
    """The right reader for this file (by what is inside it, then its extension). Raises ArchiveError."""
    path = str(path)
    kind = sniff(path)
    ext = Path(path).suffix.lower()
    order = []
    if kind == "zip" or (kind is None and ext in (".zip", ".jar", ".war", ".apk", ".xpi", ".cbz", ".zipx", ".mcpack", ".mcaddon", ".mcworld")):
        order = [ZipArchive, ExternalArchive]
    elif kind == "rar" or ext in (".rar", ".cbr"):
        order = [RarArchive, ExternalArchive]
    elif kind == "7z" or ext == ".7z":
        order = [SevenZipArchive, ExternalArchive]
    elif kind in ("gz", "bz2", "xz") or ext in (".tgz", ".tbz", ".tbz2", ".txz", ".gz", ".bz2", ".xz", ".lzma", ".tar"):
        tar_like = kind == "tar" or ext in (".tgz", ".tbz", ".tbz2", ".txz", ".tar") or tarfile_is(path)
        order = [TarArchive, ExternalArchive] if tar_like else [SingleArchive, ExternalArchive]
    elif kind == "tar":
        order = [TarArchive, ExternalArchive]
    elif ext in (".iso", ".img", ".udf") or iso_engine.is_iso(path):
        order = [IsoArchive, ExternalArchive]
    else:
        order = [ExternalArchive]
    if password and kind == "rar" or (password and ext in (".rar", ".cbr")):
        order = [ExternalArchive, RarArchive]                     # a RAR with hidden names: 7-Zip can be given the password
    global _OPENING_PASSWORD
    _OPENING_PASSWORD = password
    last = None
    try:
        for cls in order:
            try:
                arc = cls(path)
                arc.password = password
                return arc
            except PasswordRequired:
                raise
            except ArchiveError as e:
                last = e
                continue
    finally:
        _OPENING_PASSWORD = None
    raise last or ArchiveError("This kind of archive isn't supported")


def tarfile_is(path):
    try:
        return tarfile.is_tarfile(path)
    except (OSError, EOFError, tarfile.TarError):
        return False
