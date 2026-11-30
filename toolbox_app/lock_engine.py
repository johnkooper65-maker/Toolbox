"""Password-protect a file or a whole folder (.tbxlock).

Format (all numbers big-endian):
    magic "TBXLOCK1" | 1 byte log2(scrypt N) | 1 byte r | 1 byte p | 1 byte log2(chunk size) | 16 bytes salt |
    8 bytes nonce prefix | then chunks.
Every chunk is AES-256-GCM (key = scrypt(password, salt)); chunk i uses nonce prefix + i (4 bytes) and the header,
the chunk number and a "last chunk" flag as authenticated data, so a wrong password, a changed byte, a missing chunk,
a reordered chunk or a cut-off file are all noticed. The data starts with a small JSON note (the original name, and whether
it was a file or a folder); the file or folder data follows. A folder is stored as a tar stream.

Locking never destroys anything until the new file has been read back and checked: `lock()` verifies its output, and
only then asks `remover` to remove the original (the tool passes one that uses the Recycle Bin).
"""
import json
import os
import re
import secrets
import shutil
import struct
import tarfile
import tempfile
import unicodedata
from pathlib import Path

MAGIC = b"TBXLOCK1"
EXT = ".tbxlock"
LOG_N, R, P = 15, 8, 1
LOG_CHUNK = 20                       # 1 MiB
TAG = 16
HEADER_LEN = len(MAGIC) + 4 + 16 + 8
MIN_PASSWORD = 6
MAX_META = 64 * 1024
MAX_MEMBERS = 500000


class LockError(Exception):
    pass


class WrongPassword(LockError):
    pass


class Cancelled(LockError):
    pass


def _crypto():
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    except ImportError as e:
        raise LockError("The encryption component is missing from this copy of Toolbox.") from e
    return InvalidTag, AESGCM, Scrypt


def check_password(password, confirm=None):
    if not password:
        raise LockError("Type a password.")
    if len(password) < MIN_PASSWORD:
        raise LockError(f"Use at least {MIN_PASSWORD} characters for the password.")
    if confirm is not None and password != confirm:
        raise LockError("The two passwords are not the same.")


def password_strength(password):
    """0 (empty) .. 4 (strong): length and variety, for the little meter."""
    if not password:
        return 0
    score = (len(password) >= 8) + (len(password) >= 12) + (bool(re.search(r"[a-z]", password)) and
                                                           bool(re.search(r"[A-Z0-9]", password))) \
        + bool(re.search(r"[^A-Za-z0-9]", password))
    return max(1, min(4, score))


def derive_key(password, salt, log_n=LOG_N, r=R, p=P):
    _tag, _aes, Scrypt = _crypto()
    return Scrypt(salt=salt, length=32, n=1 << log_n, r=r, p=p).derive(
        unicodedata.normalize("NFC", password).encode("utf-8"))


def _nonce(prefix, i):
    return prefix + struct.pack(">I", i)


def _aad(header, i, last):
    return header + struct.pack(">I", i) + (b"\x01" if last else b"\x00")


class Encryptor:
    """A file-like writer: bytes go in, the encrypted container goes to `out`."""

    def __init__(self, out, password, meta, log_chunk=LOG_CHUNK, log_n=LOG_N):
        _tag, AESGCM, _s = _crypto()
        self.out = out
        self.chunk = 1 << log_chunk
        salt, self.prefix = secrets.token_bytes(16), secrets.token_bytes(8)
        self.header = MAGIC + bytes([log_n, R, P, log_chunk]) + salt + self.prefix
        self.aes = AESGCM(derive_key(password, salt, log_n))
        self.buf = bytearray()
        self.i = 0
        self.closed = False
        out.write(self.header)
        raw = json.dumps(meta, ensure_ascii=False).encode("utf-8")
        if len(raw) > MAX_META or len(raw) + 4 > self.chunk:
            raise LockError("The name is too long.")
        self.write(struct.pack(">I", len(raw)) + raw)                  # the note starts the data stream

    def _emit(self, data, last):
        self.out.write(self.aes.encrypt(_nonce(self.prefix, self.i), bytes(data), _aad(self.header, self.i, last)))
        self.i += 1

    def write(self, data):
        if self.closed:
            raise LockError("internal: write after close")
        self.buf += data
        while len(self.buf) > self.chunk:                  # keep at least one byte back: the last chunk is special
            self._emit(self.buf[:self.chunk], last=False)
            del self.buf[:self.chunk]
        return len(data)

    def close(self):
        if not self.closed:
            self._emit(self.buf, last=True)
            self.buf = bytearray()
            self.closed = True

    def flush(self):
        pass


class Decryptor:
    """A file-like reader over an encrypted container. Raises WrongPassword / LockError on any problem."""

    def __init__(self, src, password):
        InvalidTag, AESGCM, _s = _crypto()
        self.InvalidTag = InvalidTag
        self.src = src
        head = src.read(HEADER_LEN)
        if len(head) < HEADER_LEN or head[:len(MAGIC)] != MAGIC:
            raise LockError("This is not a file locked by Toolbox.")
        log_n, r, p, log_chunk = head[8], head[9], head[10], head[11]
        if not (10 <= log_n <= 20 and 1 <= r <= 16 and 1 <= p <= 4 and 12 <= log_chunk <= 26):
            raise LockError("This locked file is damaged.")
        self.header = head
        self.chunk = 1 << log_chunk
        salt, self.prefix = head[12:28], head[28:36]
        self.aes = AESGCM(derive_key(password, salt, log_n, r, p))
        self.i = 0
        self.pending = None
        self.eof = False
        self.buf = bytearray()
        self.pending = self._read_ct()
        first = self._next_plain()                          # chunk 0: also tells a wrong password at once
        if first is None or len(first) < 4:
            raise LockError("This locked file is damaged.")
        n = struct.unpack(">I", first[:4])[0]
        if n > MAX_META or len(first) < 4 + n:
            raise LockError("This locked file is damaged.")
        try:
            self.meta = json.loads(first[4:4 + n].decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise LockError("This locked file is damaged.") from None
        self.buf += first[4 + n:]

    def _read_ct(self):
        want = self.chunk + TAG
        data = b""
        while len(data) < want:                              # a stream may hand over less than asked for
            part = self.src.read(want - len(data))
            if not part:
                break
            data += part
        return data if data else None

    def _next_plain(self):
        """Decrypt the next chunk; None at the end."""
        if self.pending is None:
            return None
        cur = self.pending
        nxt = self._read_ct()
        last = nxt is None
        if len(cur) < TAG:
            raise LockError("The locked file is cut short or damaged.")
        try:
            plain = self.aes.decrypt(_nonce(self.prefix, self.i), cur, _aad(self.header, self.i, last))
        except self.InvalidTag:
            if self.i == 0:
                raise WrongPassword("The password is wrong, or this file is damaged.") from None
            raise LockError("The locked file is damaged or has been changed, so it can't be opened safely.") from None
        self.i += 1
        self.pending = nxt
        return plain

    def read(self, n=-1):
        if n is None or n < 0:
            while not self.eof:
                self._fill()
            out, self.buf = bytes(self.buf), bytearray()
            return out
        while len(self.buf) < n and not self.eof:
            self._fill()
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def _fill(self):
        plain = self._next_plain()
        if plain is None:
            self.eof = True
        else:
            self.buf += plain


# ------------------------------------------------------------------------------------------------ folders <-> tar
class _Counting:
    def __init__(self, inner, cancel, progress, total):
        self.inner, self.cancel, self.progress, self.total, self.done = inner, cancel, progress, total, 0

    def write(self, data):
        if self.cancel is not None and self.cancel.is_set():
            raise Cancelled("Stopped.")
        self.inner.write(data)
        self.done += len(data)
        if self.progress:
            self.progress(self.done, self.total)
        return len(data)


def _tree_size(path):
    total = 0
    for dp, _dn, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(dp, f))
            except OSError:
                pass
    return total


def _unique_name(parent, name):
    p = Path(parent) / name
    if not p.exists():
        return p
    stem, suffix = os.path.splitext(name)
    n = 2
    while True:
        cand = Path(parent) / f"{stem} ({n}){suffix}"
        if not cand.exists():
            return cand
        n += 1


def lock(source, password, out_dir=None, remover=None, cancel=None, progress=None, log_chunk=LOG_CHUNK, log_n=LOG_N):
    """Lock a file or folder into `<name>.tbxlock` next to it (or in out_dir). When the new file has been read back
    and checked, `remover(source)` is called to take the original away (pass None to keep it). Returns
    {"output", "removed": bool, "kept_reason": str}."""
    check_password(password)
    src = Path(source)
    if not src.exists():
        raise LockError("That file or folder was not found.")
    if src.is_symlink():
        raise LockError("Links can't be locked. Pick the real file or folder.")
    if src.suffix.lower() == EXT:
        raise LockError("That one is already locked.")
    kind = "dir" if src.is_dir() else "file"
    out_dir = Path(out_dir) if out_dir else src.parent
    if not out_dir.is_dir():
        raise LockError("The place to save the locked file was not found.")
    target = _unique_name(out_dir, src.name + EXT)
    if kind == "dir":
        try:
            if out_dir.resolve().is_relative_to(src.resolve()):
                raise LockError("The locked file can't be saved inside the folder it is locking.")
        except AttributeError:                                   # Python < 3.9
            pass
    total = _tree_size(src) if kind == "dir" else src.stat().st_size
    tmp = target.with_name(target.name + ".part")
    try:
        with open(tmp, "wb") as raw:
            enc = Encryptor(raw, password, {"name": src.name, "kind": kind}, log_chunk, log_n)
            sink = _Counting(enc, cancel, progress, total)
            if kind == "file":
                with open(src, "rb") as f:
                    while True:
                        block = f.read(1 << 20)
                        if not block:
                            break
                        sink.write(block)
            else:
                with tarfile.open(fileobj=sink, mode="w|", format=tarfile.PAX_FORMAT) as tar:
                    _add_tree(tar, src)
            enc.close()
        verify(tmp, password, cancel=cancel)
        os.replace(tmp, target)
    except BaseException:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise
    removed, why = False, ""
    if remover is not None:
        try:
            removed = bool(remover(str(src)))
        except Exception:                                        # noqa: BLE001
            removed = False
        if not removed:
            why = "The original could not be moved to the Recycle Bin, so it was left where it is."
    return {"output": str(target), "removed": removed, "kept_reason": why}


def _anonymous(info):
    """Do not store who owns the files."""
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    return info


def _add_tree(tar, root):
    """Add a folder to the tar: regular files and folders only (links are skipped, never followed)."""
    base = Path(root).name
    count = 0
    tar.add(str(root), arcname=base, recursive=False, filter=_anonymous)
    for dp, dn, files in os.walk(root):
        dn.sort()
        rel = os.path.relpath(dp, root)
        for d in dn:
            full = os.path.join(dp, d)
            if os.path.islink(full):
                continue
            tar.add(full, arcname="/".join([base] + ([] if rel == "." else rel.split(os.sep)) + [d]), recursive=False, filter=_anonymous)
        for f in sorted(files):
            full = os.path.join(dp, f)
            if os.path.islink(full) or not os.path.isfile(full):
                continue
            count += 1
            if count > MAX_MEMBERS:
                raise LockError("That folder holds too many files.")
            tar.add(full, arcname="/".join([base] + ([] if rel == "." else rel.split(os.sep)) + [f]), recursive=False, filter=_anonymous)


def verify(path, password, cancel=None):
    """Read the whole locked file and check every chunk. Returns the note (name, kind)."""
    with open(path, "rb") as f:
        dec = Decryptor(f, password)
        while True:
            if cancel is not None and cancel.is_set():
                raise Cancelled("Stopped.")
            block = dec.read(1 << 20)
            if not block:
                break
        return dec.meta


def peek(path, password):
    """The note of a locked file (name and kind) after checking the password."""
    with open(path, "rb") as f:
        return Decryptor(f, password).meta


def _safe_member(member, name):
    """Only plain files and folders inside the original folder are accepted; returns the path parts."""
    if not (member.isfile() or member.isdir()):
        raise LockError("This locked file contains something that is not a plain file or folder, so it was not opened.")
    text = member.name.replace("\\", "/")
    parts = [p for p in text.split("/") if p != ""]
    if text.startswith("/") or re.match(r"^[A-Za-z]:", text) or not parts or any(p in (".", "..") for p in parts) \
            or parts[0] != name:
        raise LockError("This locked file has names that are not safe, so it was not opened.")
    if os.name == "nt" and any(c in p for p in parts for c in '<>:"|?*\0'):
        raise LockError("This locked file has names Windows can't use, so it was not opened.")
    return parts


def unlock(locked, password, out_dir=None, remover=None, cancel=None, progress=None):
    """Open a .tbxlock file next to it (or in out_dir) under its original name (never over an existing item: a
    number is added instead). The locked file is only removed (through `remover`) after everything has been
    restored and checked. Returns {"output", "removed", "kept_reason"}."""
    src = Path(locked)
    if not src.is_file():
        raise LockError("That locked file was not found.")
    out_dir = Path(out_dir) if out_dir else src.parent
    if not out_dir.is_dir():
        raise LockError("The place to open it in was not found.")
    total = src.stat().st_size
    tmpdir = Path(tempfile.mkdtemp(prefix=".tbxtmp-", dir=str(out_dir)))
    try:
        with open(src, "rb") as raw:
            dec = Decryptor(raw, password)
            meta = dec.meta
            name = meta.get("name")
            kind = meta.get("kind")
            if not isinstance(name, str) or not name or kind not in ("file", "dir") or name in (".", "..") \
                    or "/" in name or "\\" in name or "\0" in name:
                raise LockError("This locked file is damaged.")
            if kind == "file":
                dest = tmpdir / name
                with open(dest, "wb") as f:
                    done = 0
                    while True:
                        if cancel is not None and cancel.is_set():
                            raise Cancelled("Stopped.")
                        block = dec.read(1 << 20)
                        if not block:
                            break
                        f.write(block)
                        done += len(block)
                        if progress:
                            progress(done, total)
            else:
                _extract_tar(dec, tmpdir, name, cancel, progress, total)
            while dec.read(1 << 20):                              # read to the very end: this checks every chunk
                if cancel is not None and cancel.is_set():
                    raise Cancelled("Stopped.")
        if not (tmpdir / name).exists():
            raise LockError("This locked file is empty or damaged.")
        final = _unique_name(out_dir, name)
        os.replace(tmpdir / name, final)
    except BaseException:
        shutil.rmtree(tmpdir, ignore_errors=True)
        raise
    shutil.rmtree(tmpdir, ignore_errors=True)
    removed, why = False, ""
    if remover is not None:
        try:
            removed = bool(remover(str(src)))
        except Exception:                                        # noqa: BLE001
            removed = False
        if not removed:
            why = "The locked file could not be moved to the Recycle Bin, so it was left where it is."
    return {"output": str(final), "removed": removed, "kept_reason": why}


def _extract_tar(dec, tmpdir, name, cancel, progress, total):
    count, done = 0, 0
    try:
        tar = tarfile.open(fileobj=dec, mode="r|")
    except tarfile.TarError:
        raise LockError("This locked file is damaged.") from None
    with tar:
        try:
            for member in tar:
                if cancel is not None and cancel.is_set():
                    raise Cancelled("Stopped.")
                count += 1
                if count > MAX_MEMBERS:
                    raise LockError("This locked file holds too many files.")
                parts = _safe_member(member, name)
                dest = tmpdir.joinpath(*parts)
                if member.isdir():
                    dest.mkdir(parents=True, exist_ok=True)
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                with open(dest, "wb") as out:
                    f = tar.extractfile(member)
                    while True:
                        block = f.read(1 << 20)
                        if not block:
                            break
                        out.write(block)
                        done += len(block)
                        if progress:
                            progress(done, total)
                try:
                    os.utime(dest, (member.mtime, member.mtime))
                except OSError:
                    pass
        except tarfile.TarError:
            raise LockError("This locked file is damaged.") from None
        except EOFError:
            raise LockError("The locked file is cut short or damaged.") from None
    (tmpdir / name).mkdir(exist_ok=True)


def recycle_only(path):
    """Remover for the tool: the Recycle Bin on Windows. Anywhere else it does nothing (False), so nothing is ever
    deleted for good."""
    from toolbox_app import core
    import sys
    if not sys.platform.startswith("win"):
        return False
    return bool(core._recycle(path))
