"""SFTP (secure file transfer over SSH) - the engine behind the SFTP tool.  No windows in here.

  * Host keys are remembered the first time you connect (you are shown the fingerprint and must accept it); if a
    server's key ever changes you are warned instead of silently connecting.
  * Passwords are never written to disk.  A private key file is only remembered as a path.
  * Uploads / downloads go through their own channel, so browsing stays smooth while files are moving, and every
    file is written under a temporary name first, so a cancelled or broken transfer never leaves a half-file
    behind under the real name.
"""
import base64
import hashlib
import json
import os
import posixpath
import socket
import stat as stat_mod
import time
from collections import namedtuple
from pathlib import Path

from toolbox_app.core import DATA_DIR, Cancelled, lazy_import

paramiko = lazy_import("paramiko", required=True)

POLICIES = [("rename", "Keep both (add a number)"), ("overwrite", "Replace the old file"), ("skip", "Skip it")]
PART = ".tbpart"
CHUNK = 64 * 1024
KNOWN_HOSTS = DATA_DIR / "sftp_known_hosts.json"

Entry = namedtuple("Entry", "name is_dir size mtime is_link")


class SftpError(Exception):
    """A problem with a message that is fine to show to the user."""


class HostKeyChanged(SftpError):
    def __init__(self, host, port, message):
        super().__init__(message)
        self.host, self.port = host, port


def fingerprint(key):
    digest = hashlib.sha256(key.asbytes()).digest()
    return "SHA256:" + base64.b64encode(digest).decode().rstrip("=")


def _hostid(host, port):
    return f"[{host}]:{port}" if int(port) != 22 else host


def load_known():
    try:
        data = json.loads(Path(KNOWN_HOSTS).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_known(data):
    Path(KNOWN_HOSTS).parent.mkdir(parents=True, exist_ok=True)
    Path(KNOWN_HOSTS).write_text(json.dumps(data, indent=1), encoding="utf-8")


def forget_host(host, port=22):
    data = load_known()
    if data.pop(_hostid(host, port), None) is not None:
        _save_known(data)


def human(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def clean_name(name):
    """A file name that is safe to use on this computer when it comes from a server."""
    name = name.replace("\\", "_").replace("/", "_")
    if name in ("", ".", ".."):
        raise SftpError("The server sent a strange file name, so I didn't use it.")
    return name


def load_key(path, passphrase=""):
    """Read a private key file (Ed25519, ECDSA or RSA), with its passphrase if it has one."""
    if not Path(path).is_file():
        raise SftpError("I can't find that key file.")
    needs = False
    for name in ("Ed25519Key", "ECDSAKey", "RSAKey"):
        cls = getattr(paramiko, name, None)
        if cls is None:
            continue
        try:
            return cls.from_private_key_file(str(path), password=passphrase or None)
        except paramiko.PasswordRequiredException:
            needs = True
        except (paramiko.SSHException, ValueError, OSError):
            continue
    if needs:
        raise SftpError("That key file is protected: type its passphrase in the password box.")
    raise SftpError("That doesn't look like a private key file (or the passphrase is wrong).")


_POLICY_CLASS = []


def _AskPolicy(host, port, confirm):  # noqa: N802 - kept the old class-like name
    """Host-key policy that asks the person to accept an unknown server (built lazily: needs paramiko)."""
    if not _POLICY_CLASS:
        class AskPolicy(paramiko.MissingHostKeyPolicy):
            def __init__(self, host, port, confirm):
                self.host, self.port, self.confirm = host, port, confirm

            def missing_host_key(self, client, hostname, key):
                fp = fingerprint(key)
                if not self.confirm(self.host, self.port, key.get_name(), fp):
                    raise SftpError("Not connected: you didn't accept this server's fingerprint.")
                data = load_known()
                data[_hostid(self.host, self.port)] = {"type": key.get_name(), "key": key.get_base64(),
                                                       "fingerprint": fp}
                _save_known(data)
        _POLICY_CLASS.append(AskPolicy)
    return _POLICY_CLASS[0](host, port, confirm)


class Session:
    """One connection to one server."""

    def __init__(self):
        self.client = None
        self.sftp = None
        self.host = self.user = ""
        self.port = 22

    # ------------------------------------------------------------------ connect
    def connect(self, host, user, password="", port=22, key_file="", passphrase="", confirm=None, timeout=15):
        host = (host or "").strip()
        user = (user or "").strip()
        if not host:
            raise SftpError("Type the server's address first.")
        if not user:
            raise SftpError("Type your user name for that server.")
        try:
            port = int(port)
            if not 0 < port < 65536:
                raise ValueError
        except (TypeError, ValueError):
            raise SftpError("The port must be a number (usually 22).") from None
        client = paramiko.SSHClient()
        known = load_known().get(_hostid(host, port))
        if known:
            try:
                key = {"ssh-ed25519": paramiko.Ed25519Key, "ssh-rsa": paramiko.RSAKey,
                       "ecdsa-sha2-nistp256": paramiko.ECDSAKey, "ecdsa-sha2-nistp384": paramiko.ECDSAKey,
                       "ecdsa-sha2-nistp521": paramiko.ECDSAKey}[known["type"]](data=base64.b64decode(known["key"]))
                client.get_host_keys().add(_hostid(host, port), known["type"], key)
            except Exception:                          # noqa: BLE001 - a damaged entry: treat the host as new
                pass
        client.set_missing_host_key_policy(_AskPolicy(host, port, confirm or (lambda *a: False)))
        kwargs = dict(hostname=host, port=port, username=user, timeout=timeout, banner_timeout=timeout,
                      auth_timeout=timeout, allow_agent=False, look_for_keys=False)
        if key_file:
            kwargs["pkey"] = load_key(key_file, passphrase)
        if password:
            kwargs["password"] = password
        elif not key_file:
            raise SftpError("Type your password (or choose a key file).")
        if key_file:
            kwargs.pop("password", None)               # with a key file the box holds the key's passphrase
        try:
            client.connect(**kwargs)
        except SftpError:
            client.close()
            raise
        except paramiko.BadHostKeyException as exc:
            client.close()
            raise HostKeyChanged(host, port,
                                 f"WARNING: {host} is presenting a different identity than the one you accepted before.\n\n"
                                 "That can mean the server was reinstalled - or that someone is intercepting the "
                                 "connection. Only continue if you know why it changed.\n\n"
                                 f"Saved:  {load_known().get(_hostid(host, port), {}).get('fingerprint', '?')}\n"
                                 f"Now:    {fingerprint(exc.key)}") from None
        except paramiko.AuthenticationException:
            client.close()
            raise SftpError("The server didn't accept that user name and password (or key).") from None
        except socket.gaierror:
            client.close()
            raise SftpError(f"I can't find a server called {host}. Check the address.") from None
        except (socket.timeout, TimeoutError):
            client.close()
            raise SftpError("The server didn't answer in time. Check the address and port, and that you're online.") from None
        except paramiko.ssh_exception.NoValidConnectionsError as exc:
            client.close()
            if any(isinstance(e, ConnectionRefusedError) for e in exc.errors.values()):
                raise SftpError(f"{host} refused the connection on port {port}. Is an SSH/SFTP server running there?") from None
            raise SftpError(f"I couldn't reach {host} on port {port}. Check the address and your internet connection.") from None
        except ConnectionRefusedError:
            client.close()
            raise SftpError(f"{host} refused the connection on port {port}. Is an SSH/SFTP server running there?") from None
        except paramiko.SSHException as exc:
            client.close()
            text = str(exc)
            if "not a valid" in text or "q must be exactly" in text or "Unable to parse" in text:
                text = "That doesn't look like a private key file (or the passphrase is wrong)."
            raise SftpError(f"Couldn't set up a secure connection ({text}).") from None
        except OSError as exc:
            client.close()
            raise SftpError(f"Couldn't connect ({exc.strerror or exc}).") from None
        try:
            tr = client.get_transport()
            tr.set_keepalive(30)
            self.sftp = client.open_sftp()
        except Exception as exc:                       # noqa: BLE001
            client.close()
            raise SftpError(f"Connected, but the server doesn't offer file transfer (SFTP): {exc}") from None
        self.client, self.host, self.user, self.port = client, host, user, port
        return self.sftp.normalize(".")

    @property
    def connected(self):
        tr = self.client.get_transport() if self.client else None
        return bool(tr and tr.is_active())

    def close(self):
        try:
            if self.sftp:
                self.sftp.close()
        except Exception:                              # noqa: BLE001
            pass
        try:
            if self.client:
                self.client.close()
        except Exception:                              # noqa: BLE001
            pass
        self.client = self.sftp = None

    def open_channel(self):
        return self.client.open_sftp()

    # ------------------------------------------------------------------ browsing
    def normalize(self, path):
        try:
            return self.sftp.normalize(path or ".")
        except (IOError, OSError):
            raise SftpError("That folder doesn't exist on the server.") from None

    def listdir(self, path, ch=None):
        """(normalised path, [Entry]) - folders first, then by name."""
        ch = ch or self.sftp
        try:
            path = ch.normalize(path or ".")
            attrs = ch.listdir_attr(path)
        except PermissionError:
            raise SftpError("You don't have permission to open that folder.") from None
        except (IOError, OSError) as exc:
            raise SftpError(f"Can't open that folder ({exc.strerror or exc}).") from None
        out = []
        for a in attrs:
            mode = a.st_mode or 0
            link = stat_mod.S_ISLNK(mode)
            is_dir = stat_mod.S_ISDIR(mode)
            if link:
                try:
                    is_dir = stat_mod.S_ISDIR(ch.stat(posixpath.join(path, a.filename)).st_mode or 0)
                except (IOError, OSError):
                    is_dir = False
            out.append(Entry(a.filename, is_dir, a.st_size or 0, a.st_mtime or 0, link))
        out.sort(key=lambda e: (not e.is_dir, e.name.lower()))
        return path, out

    def mkdir(self, path):
        try:
            self.sftp.mkdir(path)
        except (IOError, OSError) as exc:
            raise SftpError(f"Couldn't create the folder ({exc.strerror or exc}).") from None

    def rename(self, old, new):
        try:
            self.sftp.rename(old, new)
        except (IOError, OSError) as exc:
            raise SftpError(f"Couldn't rename it ({exc.strerror or exc}).") from None

    def delete(self, path, is_dir):
        """Delete a file or a whole folder (with everything in it)."""
        try:
            if is_dir:
                self._rmtree(path)
            else:
                self.sftp.remove(path)
        except SftpError:
            raise
        except (IOError, OSError) as exc:
            raise SftpError(f"Couldn't delete it ({exc.strerror or exc}).") from None

    def _rmtree(self, path):
        for a in self.sftp.listdir_attr(path):
            child = posixpath.join(path, a.filename)
            if stat_mod.S_ISDIR(a.st_mode or 0):
                self._rmtree(child)
            else:
                self.sftp.remove(child)
        self.sftp.rmdir(path)


# ---------------------------------------------------------------------- planning
Item = namedtuple("Item", "path rel is_dir size mtime")      # path: source (local Path or remote str)


def plan_local(paths):
    """Files and folders to upload: top-level names are kept, folders keep their structure."""
    items = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            items.append(Item(p, p.name, True, 0, 0))
            for root, dirs, files in os.walk(p):
                dirs.sort()
                for d in dirs:
                    q = Path(root) / d
                    items.append(Item(q, (Path(p.name) / q.relative_to(p)).as_posix(), True, 0, 0))
                for f in sorted(files):
                    q = Path(root) / f
                    try:
                        st = q.stat()
                    except OSError:
                        continue
                    items.append(Item(q, (Path(p.name) / q.relative_to(p)).as_posix(), False, st.st_size, st.st_mtime))
        elif p.is_file():
            st = p.stat()
            items.append(Item(p, p.name, False, st.st_size, st.st_mtime))
    return items


def plan_remote(ch, session, entries):
    """entries: [(remote path, Entry)] chosen by the user -> files and folders to download."""
    items = []

    def walk(path, rel):
        for a in ch.listdir_attr(path):
            name = clean_name(a.filename)
            mode = a.st_mode or 0
            child, crel = posixpath.join(path, a.filename), f"{rel}/{name}"
            if stat_mod.S_ISLNK(mode):
                continue                                # links inside folders are skipped (could loop forever)
            if stat_mod.S_ISDIR(mode):
                items.append(Item(child, crel, True, 0, 0))
                walk(child, crel)
            else:
                items.append(Item(child, crel, False, a.st_size or 0, a.st_mtime or 0))

    for path, e in entries:
        name = clean_name(e.name)
        if e.is_dir:
            items.append(Item(path, name, True, 0, 0))
            walk(path, name)
        else:
            items.append(Item(path, name, False, e.size, e.mtime))
    return items


# ---------------------------------------------------------------------- transfers
def _remote_exists(ch, path):
    try:
        ch.stat(path)
        return True
    except (IOError, OSError):
        return False


def _unique_remote(ch, path):
    stem, ext = posixpath.splitext(path)
    n = 2
    while _remote_exists(ch, path):
        path = f"{stem} ({n}){ext}"
        n += 1
    return path


def _unique_local(path):
    path = Path(path)
    n = 2
    while path.exists():
        path = path.with_name(f"{path.stem} ({n}){path.suffix}")
        n += 1
    return path


class _Meter:
    def __init__(self, total, on_bytes):
        self.total, self.done, self.on_bytes, self._last = total, 0, on_bytes, 0.0

    def add(self, n, force=False):
        self.done += n
        now = time.time()
        if self.on_bytes and (force or now - self._last >= 0.1):
            self._last = now
            self.on_bytes(self.done, self.total)


def upload(session, local_paths, remote_dir, policy="rename", on_file=None, on_bytes=None, cancel=None):
    """Upload files / folders into remote_dir.  Returns {"files", "bytes", "skipped", "failed": [(name, why)]}."""
    items = plan_local(local_paths)
    ch = session.open_channel()
    result = {"files": 0, "bytes": 0, "skipped": 0, "failed": []}
    files = [i for i in items if not i.is_dir]
    meter = _Meter(sum(i.size for i in files), on_bytes)
    try:
        index = 0
        for it in items:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            target = posixpath.join(remote_dir, it.rel)
            if it.is_dir:
                try:
                    if not _remote_exists(ch, target):
                        ch.mkdir(target)
                except (IOError, OSError) as exc:
                    result["failed"].append((it.rel, f"couldn't create the folder ({exc.strerror or exc})"))
                continue
            index += 1
            if on_file:
                on_file(it.rel, index, len(files), it.size)
            try:
                if _remote_exists(ch, target):
                    if policy == "skip":
                        result["skipped"] += 1
                        meter.add(it.size, True)
                        continue
                    if policy == "rename":
                        target = _unique_remote(ch, target)
                _put(ch, it, target, meter, cancel)
                result["files"] += 1
                result["bytes"] += it.size
            except Cancelled:
                raise
            except (IOError, OSError, paramiko.SSHException, EOFError) as exc:
                result["failed"].append((it.rel, _why(exc)))
                if not session.connected:
                    raise SftpError("The connection to the server was lost.") from None
        meter.add(0, True)
    finally:
        try:
            ch.close()
        except Exception:                              # noqa: BLE001
            pass
    return result


def _why(exc):
    if isinstance(exc, PermissionError):
        return "no permission"
    if isinstance(exc, FileNotFoundError):
        return "not found"
    return getattr(exc, "strerror", None) or str(exc) or exc.__class__.__name__


def _put(ch, it, target, meter, cancel):
    part = target + PART
    sent = 0
    try:
        with open(it.path, "rb") as src, ch.open(part, "wb") as dst:
            dst.set_pipelined(True)
            while True:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                chunk = src.read(CHUNK)
                if not chunk:
                    break
                dst.write(chunk)
                sent += len(chunk)
                meter.add(len(chunk))
        if ch.stat(part).st_size != sent:
            raise IOError("the server stored a different size than was sent")
        try:
            ch.posix_rename(part, target)
        except (IOError, OSError):
            if _remote_exists(ch, target):
                ch.remove(target)
            ch.rename(part, target)
        try:
            ch.utime(target, (int(time.time()), int(it.mtime)))
        except (IOError, OSError):
            pass
    except BaseException:
        try:
            ch.remove(part)
        except Exception:                              # noqa: BLE001
            pass
        raise


def download(session, entries, local_dir, policy="rename", on_file=None, on_bytes=None, cancel=None):
    """entries: [(remote path, Entry)] -> files in local_dir.  Same result format as upload()."""
    ch = session.open_channel()
    result = {"files": 0, "bytes": 0, "skipped": 0, "failed": []}
    local_dir = Path(local_dir)
    try:
        items = plan_remote(ch, session, entries)
        files = [i for i in items if not i.is_dir]
        meter = _Meter(sum(i.size for i in files), on_bytes)
        index = 0
        for it in items:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            target = local_dir.joinpath(*it.rel.split("/"))
            if it.is_dir:
                try:
                    target.mkdir(parents=True, exist_ok=True)
                except OSError as exc:
                    result["failed"].append((it.rel, f"couldn't create the folder ({exc.strerror or exc})"))
                continue
            index += 1
            if on_file:
                on_file(it.rel, index, len(files), it.size)
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    if policy == "skip":
                        result["skipped"] += 1
                        meter.add(it.size, True)
                        continue
                    if policy == "rename":
                        target = _unique_local(target)
                _get(ch, it, target, meter, cancel)
                result["files"] += 1
                result["bytes"] += it.size
            except Cancelled:
                raise
            except (IOError, OSError, paramiko.SSHException, EOFError) as exc:
                result["failed"].append((it.rel, _why(exc)))
                if not session.connected:
                    raise SftpError("The connection to the server was lost.") from None
        meter.add(0, True)
    finally:
        try:
            ch.close()
        except Exception:                              # noqa: BLE001
            pass
    return result


def _get(ch, it, target, meter, cancel):
    part = target.with_name(target.name + PART)
    got = 0
    try:
        with ch.open(it.path, "rb") as src, open(part, "wb") as dst:
            src.prefetch()
            while True:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                chunk = src.read(CHUNK)
                if not chunk:
                    break
                dst.write(chunk)
                got += len(chunk)
                meter.add(len(chunk))
        if got != it.size:
            raise IOError("the file ended early (size changed or connection dropped)")
        os.replace(part, target)
        try:
            os.utime(target, (time.time(), it.mtime))
        except OSError:
            pass
    except BaseException:
        try:
            part.unlink()
        except OSError:
            pass
        raise


# ---------------------------------------------------------------------- this computer
def local_list(path):
    """(path, [Entry]) for a folder on this computer; '' lists the drives on Windows."""
    if not path:
        if os.name == "nt":
            import string
            drives = [f"{c}:\\" for c in string.ascii_uppercase if os.path.exists(f"{c}:\\")]
            return "", [Entry(d, True, 0, 0, False) for d in drives]
        path = "/"
    p = Path(path)
    if not p.is_dir():
        raise SftpError("That folder doesn't exist on this computer.")
    out = []
    try:
        with os.scandir(p) as it:
            for e in it:
                try:
                    st = e.stat()
                    is_dir = e.is_dir()
                except OSError:
                    continue
                out.append(Entry(e.name, is_dir, 0 if is_dir else st.st_size, st.st_mtime, e.is_symlink()))
    except PermissionError:
        raise SftpError("You don't have permission to open that folder.") from None
    except OSError as exc:
        raise SftpError(f"Can't open that folder ({exc.strerror or exc}).") from None
    out.sort(key=lambda e: (not e.is_dir, e.name.lower()))
    return str(p), out
