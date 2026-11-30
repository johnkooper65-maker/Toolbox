"""Advanced Search: find files by name, extension, size, date and what is written inside them."""
import fnmatch
import os
import re
import time
import zipfile
from datetime import datetime, timedelta

RESULT_LIMIT = 5000
MAX_TEXT_BYTES = 100 * 1024 * 1024         # bigger files are not read for text
MAX_DOC_BYTES = 40 * 1024 * 1024
SNIPPET = 140
OFFICE_EXTS = (".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp")
SIZE_UNITS = {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3, "tb": 1024 ** 4, "": 1}


class SearchError(Exception):
    pass


def parse_size(text):
    """'10', '10 MB', '1.5gb' -> bytes (None if empty)."""
    t = (text or "").strip().lower().replace(",", ".")
    if not t:
        return None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(b|kb|mb|gb|tb|k|m|g|t)?", t)
    if not m:
        raise SearchError("Sizes look like 500 KB, 10 MB or 2 GB.")
    unit = (m.group(2) or "")
    unit = {"k": "kb", "m": "mb", "g": "gb", "t": "tb"}.get(unit, unit)
    return int(float(m.group(1)) * SIZE_UNITS[unit])


def parse_date(text, end_of_day=False):
    """'2024-05-17' (or 17-05-2024, 17/05/2024) -> a Unix time; None if empty."""
    t = (text or "").strip()
    if not t:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            d = datetime.strptime(t, fmt)
            if end_of_day:
                d += timedelta(days=1) - timedelta(seconds=1)
            return d.timestamp()
        except ValueError:
            continue
    raise SearchError("Dates look like 2024-05-17.")


def parse_exts(text):
    """'txt, .PDF; jpg' -> {'.txt', '.pdf', '.jpg'}"""
    out = set()
    for part in re.split(r"[,\s;]+", (text or "").strip().lower()):
        part = part.strip().lstrip("*")
        if part:
            out.add(part if part.startswith(".") else "." + part)
    return out


def format_size(n):
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024.0


class Query:
    def __init__(self, root, name="", exts="", min_size="", max_size="", after="", before="", contains="", regex=False,
                 case=False, hidden=False, subfolders=True, in_documents=False, folders=False):
        self.root = os.path.abspath(str(root or "").strip().strip('"'))
        if not os.path.isdir(self.root):
            raise SearchError("The folder to search in was not found.")
        self.name = (name or "").strip()
        self.exts = parse_exts(exts)
        self.min_size, self.max_size = parse_size(min_size), parse_size(max_size)
        if self.min_size is not None and self.max_size is not None and self.min_size > self.max_size:
            raise SearchError("The smallest size is bigger than the biggest size.")
        self.after, self.before = parse_date(after), parse_date(before, end_of_day=True)
        if self.after is not None and self.before is not None and self.after > self.before:
            raise SearchError("The first date is after the last date.")
        self.contains = contains or ""
        self.regex, self.case, self.hidden = bool(regex), bool(case), bool(hidden)
        self.subfolders, self.in_documents, self.folders = bool(subfolders), bool(in_documents), bool(folders)
        self.pattern = None
        if self.contains:
            try:
                flags = 0 if self.case else re.IGNORECASE
                self.pattern = re.compile(self.contains if self.regex else re.escape(self.contains), flags)
            except re.error as e:
                raise SearchError(f"That search pattern is not valid ({e}).") from None
        if self.folders and (self.contains or self.exts or self.min_size is not None or self.max_size is not None):
            raise SearchError("Folders can only be searched by name and date.")
        if not any((self.name, self.exts, self.min_size is not None, self.max_size is not None, self.after is not None,
                    self.before is not None, self.contains)):
            raise SearchError("Type at least one thing to look for: a name, extension, size, date or text.")

    def name_ok(self, fname):
        if not self.name:
            return True
        if any(c in self.name for c in "*?["):
            return fnmatch.fnmatch(fname.lower(), self.name.lower())
        return self.name.lower() in fname.lower()


def _hidden(path, name):
    if name.startswith("."):
        return True
    if os.name == "nt":
        try:
            import ctypes
            attrs = ctypes.windll.kernel32.GetFileAttributesW(path)
            return attrs != -1 and bool(attrs & 2)
        except Exception:                                        # noqa: BLE001
            return False
    return False


def _is_text(head):
    if b"\0" in head:
        return head[:2] in (b"\xff\xfe", b"\xfe\xff")           # UTF-16 text has NULs but starts with a BOM
    return True


def _decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="ignore")
    if raw[:3] == b"\xef\xbb\xbf":
        return raw[3:].decode("utf-8", errors="ignore")
    return raw.decode("utf-8", errors="ignore")


def _snippet(line, m):
    line = line.strip()
    if len(line) <= SNIPPET:
        return line
    start = max(0, m.start() - SNIPPET // 3)
    return ("\u2026" if start else "") + line[start:start + SNIPPET] + "\u2026"


def search_text_file(path, pattern, cancel=None):
    """(line number, snippet) of the first line matching, or None. Reads in pieces, so big files are fine."""
    try:
        with open(path, "rb") as f:
            head = f.read(8192)
            if not _is_text(head):
                return None
            f.seek(0)
            utf16 = head[:2] in (b"\xff\xfe", b"\xfe\xff")
            if utf16:
                text = _decode(f.read(MAX_TEXT_BYTES))
                lines = iter(text.splitlines())
            else:
                lines = (_decode(l) for l in f)
            for n, line in enumerate(lines, 1):
                if cancel is not None and cancel.is_set() and n % 2000 == 0:
                    return None
                m = pattern.search(line)
                if m:
                    return n, _snippet(line, m)
    except OSError:
        return None
    return None


_TAGS = re.compile(r"<[^>]+>")


def extract_document_text(path):
    """Text of an Office file (docx/xlsx/pptx/odt...) or a PDF; '' when it can't be read."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".pdf":
            import fitz
            with fitz.open(path) as doc:
                return "\n".join(page.get_text() for page in doc)
        if ext in OFFICE_EXTS:
            parts = []
            with zipfile.ZipFile(path) as z:
                for info in z.infolist():
                    n = info.filename.lower()
                    if n.endswith(".xml") and (n.startswith(("word/", "xl/", "ppt/")) or n == "content.xml") \
                            and info.file_size < 50 * 1024 * 1024:
                        parts.append(_TAGS.sub(" ", z.read(info).decode("utf-8", errors="ignore")))
            return "\n".join(parts)
    except Exception:                                            # noqa: BLE001 - damaged, protected, odd
        return ""
    return ""


def _doc_hit(path, pattern):
    text = extract_document_text(path)
    for n, line in enumerate(text.splitlines(), 1):
        m = pattern.search(line)
        if m:
            return n, _snippet(line, m)
    return None


def search(q, cancel=None, progress=None, limit=RESULT_LIMIT):
    """Yields {path, name, size, mtime, line, snippet, is_dir} for every match. Stops at `limit` or when cancelled.
    progress(scanned_files, found, folder) is called now and then."""
    scanned, found = 0, 0
    last = 0.0
    stack = [q.root]
    while stack:
        if cancel is not None and cancel.is_set():
            return
        folder = stack.pop()
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        subdirs = []
        for e in entries:
            if cancel is not None and cancel.is_set():
                return
            try:
                if not q.hidden and _hidden(e.path, e.name):
                    continue
                if e.is_symlink():
                    continue
                if e.is_dir(follow_symlinks=False):
                    if q.subfolders:
                        subdirs.append(e.path)
                    if q.folders and q.name_ok(e.name):
                        st = e.stat(follow_symlinks=False)
                        if (q.after is None or st.st_mtime >= q.after) and (q.before is None or st.st_mtime <= q.before):
                            found += 1
                            yield {"path": e.path, "name": e.name, "size": 0, "mtime": st.st_mtime, "line": 0,
                                   "snippet": "", "is_dir": True}
                    continue
                if q.folders or not e.is_file(follow_symlinks=False):
                    continue
                scanned += 1
                st = e.stat(follow_symlinks=False)
            except OSError:
                continue
            ext = os.path.splitext(e.name)[1].lower()
            if (q.exts and ext not in q.exts) or not q.name_ok(e.name):
                continue
            if (q.min_size is not None and st.st_size < q.min_size) or (q.max_size is not None and st.st_size > q.max_size):
                continue
            if (q.after is not None and st.st_mtime < q.after) or (q.before is not None and st.st_mtime > q.before):
                continue
            line, snippet = 0, ""
            if q.pattern is not None:
                hit = None
                if ext in OFFICE_EXTS + (".pdf",) and q.in_documents:
                    if st.st_size <= MAX_DOC_BYTES:
                        hit = _doc_hit(e.path, q.pattern)
                elif st.st_size <= MAX_TEXT_BYTES:
                    hit = search_text_file(e.path, q.pattern, cancel)
                if hit is None:
                    continue
                line, snippet = hit
            found += 1
            yield {"path": e.path, "name": e.name, "size": st.st_size, "mtime": st.st_mtime, "line": line,
                   "snippet": snippet, "is_dir": False}
            if found >= limit:
                return
            if progress and time.time() - last > 0.2:
                last = time.time()
                progress(scanned, found, folder)
        stack.extend(reversed(subdirs))
        if progress and time.time() - last > 0.2:
            last = time.time()
            progress(scanned, found, folder)
    if progress:
        progress(scanned, found, "")
