"""Registry Explorer engine: reading and changing the Windows registry safely.

Everything goes through a backend with these methods (WinBackend for the real registry, MemoryBackend for tests):
    subkeys(hive, path) -> [name]          values(hive, path) -> [(name, type, data)]
    get(hive, path, name) -> (type, data) or None
    key_exists(hive, path) -> bool         create_key(hive, path)
    set_value(hive, path, name, type, data) (creates the key if needed)
    delete_value(hive, path, name)         delete_key(hive, path)        (only an empty key)
Types are the strings in TYPES. Data is str (SZ, EXPAND_SZ), list of str (MULTI_SZ), int (DWORD, QWORD), bytes
(BINARY, NONE). The default value of a key has the name "".

All changes made by the tool go through `Changer`, which writes an undo journal first, so every change can be taken
back, including a deleted key with everything below it.
"""
import re
import sys
import time

HIVES = ["HKEY_CLASSES_ROOT", "HKEY_CURRENT_USER", "HKEY_LOCAL_MACHINE", "HKEY_USERS", "HKEY_CURRENT_CONFIG"]
HIVE_SHORT = {"HKCR": "HKEY_CLASSES_ROOT", "HKCU": "HKEY_CURRENT_USER", "HKLM": "HKEY_LOCAL_MACHINE",
              "HKU": "HKEY_USERS", "HKCC": "HKEY_CURRENT_CONFIG"}
TYPES = ["REG_SZ", "REG_EXPAND_SZ", "REG_MULTI_SZ", "REG_DWORD", "REG_QWORD", "REG_BINARY", "REG_NONE"]
SEARCH_LIMIT = 500
SNAPSHOT_LIMIT = 3000            # keys + values a delete may remember for undo
JOURNAL_GROUPS = 40
MAX_NAME = 16383


class RegError(Exception):
    pass


class RegDenied(RegError):
    pass


class RegMissing(RegError):
    pass


# ------------------------------------------------------------------------------------------------ addresses
def split_path(path):
    return [p for p in (path or "").replace("/", "\\").split("\\") if p]


def join_path(*parts):
    out = []
    for p in parts:
        out.extend(split_path(p))
    return "\\".join(out)


def parse_address(text):
    """'HKCU\\Software\\X' or 'Computer\\HKEY_CURRENT_USER\\Software\\X' -> (hive, path). RegError if no hive."""
    parts = split_path((text or "").strip().strip('"'))
    if parts and parts[0].lower() == "computer":
        parts = parts[1:]
    if not parts:
        raise RegError("Type a registry address, for example HKEY_CURRENT_USER\\Software.")
    head = parts[0].upper()
    hive = HIVE_SHORT.get(head) or (head if head in HIVES else None)
    if hive is None:
        raise RegError(f"'{parts[0]}' is not a registry root. Start with HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE "
                       "or one of the other roots.")
    return hive, "\\".join(parts[1:])


def format_address(hive, path):
    return hive + ("\\" + path if path else "")


def parent_of(hive, path):
    parts = split_path(path)
    return (hive, "\\".join(parts[:-1])) if parts else None


def depth(path):
    return len(split_path(path))


def protected_key(hive, path):
    """Keys too important to delete: the roots, the first levels under them, and Microsoft's own branches. A
    program's own key (HKCU\\Software\\SomeProgram) is fine."""
    parts = [p.lower() for p in split_path(path)]
    if not parts:
        return True
    if hive == "HKEY_CLASSES_ROOT":
        return False
    if hive == "HKEY_CURRENT_USER":
        return len(parts) <= 1 or (len(parts) == 2 and parts[1] in ("microsoft", "classes", "policies", "wow6432node"))
    return len(parts) <= 2


# ------------------------------------------------------------------------------------------------ values as text
def type_name(code):
    names = {0: "REG_NONE", 1: "REG_SZ", 2: "REG_EXPAND_SZ", 3: "REG_BINARY", 4: "REG_DWORD", 7: "REG_MULTI_SZ",
             11: "REG_QWORD"}
    return names.get(code, f"REG_UNKNOWN({code})")


def hex_bytes(data, limit=None):
    data = bytes(data)
    shown = data if limit is None else data[:limit]
    text = " ".join(f"{b:02x}" for b in shown)
    return text + (" ..." if limit is not None and len(data) > limit else "")


def format_value(vtype, data, limit=80):
    """What the value list shows."""
    if vtype in ("REG_SZ", "REG_EXPAND_SZ"):
        return str(data)
    if vtype == "REG_MULTI_SZ":
        return " | ".join(data)
    if vtype == "REG_DWORD":
        return f"0x{int(data) & 0xFFFFFFFF:08x} ({int(data) & 0xFFFFFFFF})"
    if vtype == "REG_QWORD":
        return f"0x{int(data) & 0xFFFFFFFFFFFFFFFF:016x} ({int(data) & 0xFFFFFFFFFFFFFFFF})"
    return hex_bytes(data, limit // 3) if data else "(empty)"


def edit_text(vtype, data):
    """The text shown in the edit box."""
    if vtype in ("REG_SZ", "REG_EXPAND_SZ"):
        return str(data)
    if vtype == "REG_MULTI_SZ":
        return "\n".join(data)
    if vtype in ("REG_DWORD", "REG_QWORD"):
        return str(int(data))
    return hex_bytes(data)


def parse_value(vtype, text):
    """Turn what a person typed into data of the right type; RegError says what is wrong."""
    if vtype not in TYPES:
        raise RegError("Pick a value type.")
    if vtype in ("REG_SZ", "REG_EXPAND_SZ"):
        return text
    if vtype == "REG_MULTI_SZ":
        lines = text.replace("\r\n", "\n").split("\n")
        while lines and lines[-1] == "":
            lines.pop()
        if any(l == "" for l in lines):
            raise RegError("A multi-line value can't contain empty lines.")
        return lines
    if vtype in ("REG_DWORD", "REG_QWORD"):
        bits = 32 if vtype == "REG_DWORD" else 64
        t = text.strip().replace("_", "")
        try:
            n = int(t, 16) if t.lower().startswith("0x") else int(t, 10)
        except ValueError:
            raise RegError("Type a whole number (like 1 or 0x1F).") from None
        if not 0 <= n < (1 << bits):
            raise RegError(f"That number doesn't fit: it must be between 0 and {(1 << bits) - 1}.")
        return n
    t = re.sub(r"[\s,]+", "", text.strip().replace("0x", ""))
    if not re.fullmatch(r"([0-9a-fA-F]{2})*", t):
        raise RegError("Binary data is pairs of hex digits, like: 0a ff 10.")
    return bytes.fromhex(t)


def default_data(vtype):
    return {"REG_SZ": "", "REG_EXPAND_SZ": "", "REG_MULTI_SZ": [], "REG_DWORD": 0, "REG_QWORD": 0}.get(vtype, b"")


def check_name(name):
    if len(name) > MAX_NAME:
        raise RegError("That name is too long.")
    if "\0" in name:
        raise RegError("A name can't contain that character.")


def check_key_name(name):
    if not name or not name.strip():
        raise RegError("Type a name for the key.")
    if "\\" in name or "/" in name:
        raise RegError("A key name can't contain a backslash.")
    if len(name) > 255 or "\0" in name:
        raise RegError("That name is not allowed.")


def encode(vtype, data):
    """JSON-safe form of a value, for the undo journal."""
    if isinstance(data, (bytes, bytearray)):
        return {"t": vtype, "x": bytes(data).hex()}
    if isinstance(data, list):
        return {"t": vtype, "d": list(data)}
    return {"t": vtype, "d": data}


def decode(obj):
    if not isinstance(obj, dict) or obj.get("t") not in TYPES:
        raise RegError("A saved registry value is damaged.")
    if "x" in obj:
        return obj["t"], bytes.fromhex(obj["x"])
    return obj["t"], obj.get("d")


# ------------------------------------------------------------------------------------------------ memory backend
class MemoryBackend:
    """A registry that lives in memory (case-insensitive like the real one). Used by the tests."""

    def __init__(self):
        self.root = {h: self._node() for h in HIVES}
        self.denied = []                  # (hive, path-prefix) that refuse changes

    @staticmethod
    def _node():
        return {"keys": {}, "values": {}}      # keys: lower -> (name, node); values: lower -> (name, type, data)

    def _find(self, hive, path, create=False):
        node = self.root[hive]
        for part in split_path(path):
            hit = node["keys"].get(part.lower())
            if hit is None:
                if not create:
                    raise RegMissing("That key does not exist.")
                hit = (part, self._node())
                node["keys"][part.lower()] = hit
            node = hit[1]
        return node

    def _check_write(self, hive, path):
        for h, prefix in self.denied:
            if h == hive and [p.lower() for p in split_path(path)][:len(split_path(prefix))] == \
                    [p.lower() for p in split_path(prefix)]:
                raise RegDenied("Access is denied.")

    def key_exists(self, hive, path):
        try:
            self._find(hive, path)
            return True
        except RegMissing:
            return False

    def subkeys(self, hive, path):
        return sorted((n for n, _ in self._find(hive, path)["keys"].values()), key=str.lower)

    def values(self, hive, path):
        return sorted(((n, t, d) for n, t, d in self._find(hive, path)["values"].values()), key=lambda v: v[0].lower())

    def get(self, hive, path, name):
        try:
            v = self._find(hive, path)["values"].get(name.lower())
        except RegMissing:
            return None
        return (v[1], v[2]) if v else None

    def create_key(self, hive, path):
        self._check_write(hive, path)
        self._find(hive, path, create=True)

    def set_value(self, hive, path, name, vtype, data):
        self._check_write(hive, path)
        node = self._find(hive, path, create=True)
        node["values"][name.lower()] = (name, vtype, data)

    def delete_value(self, hive, path, name):
        self._check_write(hive, path)
        node = self._find(hive, path)
        if name.lower() not in node["values"]:
            raise RegMissing("That value does not exist.")
        del node["values"][name.lower()]

    def delete_key(self, hive, path):
        self._check_write(hive, path)
        parts = split_path(path)
        if not parts:
            raise RegError("A root can't be deleted.")
        node = self._find(hive, "\\".join(parts[:-1]))
        hit = node["keys"].get(parts[-1].lower())
        if hit is None:
            raise RegMissing("That key does not exist.")
        if hit[1]["keys"]:
            raise RegError("The key still has keys below it.")
        del node["keys"][parts[-1].lower()]


# ------------------------------------------------------------------------------------------------ Windows backend
class WinBackend:
    """The real registry through winreg (64-bit view)."""

    def __init__(self):
        if sys.platform != "win32":
            raise RegError("The Registry Explorer only works on Windows.")
        import winreg
        self.w = winreg
        self.hkeys = {"HKEY_CLASSES_ROOT": winreg.HKEY_CLASSES_ROOT, "HKEY_CURRENT_USER": winreg.HKEY_CURRENT_USER,
                      "HKEY_LOCAL_MACHINE": winreg.HKEY_LOCAL_MACHINE, "HKEY_USERS": winreg.HKEY_USERS,
                      "HKEY_CURRENT_CONFIG": winreg.HKEY_CURRENT_CONFIG}
        self.view = winreg.KEY_WOW64_64KEY
        self.type_codes = {"REG_NONE": winreg.REG_NONE, "REG_SZ": winreg.REG_SZ, "REG_EXPAND_SZ": winreg.REG_EXPAND_SZ,
                           "REG_BINARY": winreg.REG_BINARY, "REG_DWORD": winreg.REG_DWORD,
                           "REG_MULTI_SZ": winreg.REG_MULTI_SZ, "REG_QWORD": winreg.REG_QWORD}

    def _open(self, hive, path, access=None):
        w = self.w
        try:
            return w.OpenKey(self.hkeys[hive], path, 0, (access if access is not None else w.KEY_READ) | self.view)
        except FileNotFoundError:
            raise RegMissing("That key does not exist.") from None
        except PermissionError:
            raise RegDenied("Windows does not allow reading this key.") from None
        except OSError as e:
            raise RegError(f"Windows could not open the key ({e.winerror if hasattr(e, 'winerror') else e}).") from None

    def key_exists(self, hive, path):
        try:
            with self._open(hive, path):
                return True
        except RegMissing:
            return False
        except RegDenied:
            return True

    def subkeys(self, hive, path):
        w = self.w
        out = []
        with self._open(hive, path) as k:
            n = w.QueryInfoKey(k)[0]
            for i in range(n):
                try:
                    out.append(w.EnumKey(k, i))
                except OSError:
                    break
        return sorted(out, key=str.lower)

    def values(self, hive, path):
        w = self.w
        out = []
        with self._open(hive, path) as k:
            n = w.QueryInfoKey(k)[1]
            for i in range(n):
                try:
                    name, data, code = w.EnumValue(k, i)
                except OSError:
                    break
                out.append((name, type_name(code), self._norm(type_name(code), data)))
        return sorted(out, key=lambda v: v[0].lower())

    @staticmethod
    def _norm(vtype, data):
        if vtype in ("REG_BINARY", "REG_NONE"):
            return bytes(data) if data is not None else b""
        if vtype == "REG_MULTI_SZ":
            return list(data or [])
        return data

    def get(self, hive, path, name):
        w = self.w
        try:
            with self._open(hive, path) as k:
                data, code = w.QueryValueEx(k, name)
        except FileNotFoundError:
            return None
        except RegMissing:
            return None
        t = type_name(code)
        return t, self._norm(t, data)

    def create_key(self, hive, path):
        w = self.w
        try:
            w.CreateKeyEx(self.hkeys[hive], path, 0, w.KEY_WRITE | self.view).Close()
        except PermissionError:
            raise RegDenied("Windows does not allow changes here. Try running Toolbox as administrator.") from None
        except OSError as e:
            raise RegError(f"Windows could not create the key ({e}).") from None

    def set_value(self, hive, path, name, vtype, data):
        w = self.w
        code = self.type_codes[vtype]
        try:
            with w.CreateKeyEx(self.hkeys[hive], path, 0, w.KEY_SET_VALUE | w.KEY_CREATE_SUB_KEY | self.view) as k:
                w.SetValueEx(k, name, 0, code, data)
        except PermissionError:
            raise RegDenied("Windows does not allow changes here. Try running Toolbox as administrator.") from None
        except OSError as e:
            raise RegError(f"Windows could not save the value ({e}).") from None

    def delete_value(self, hive, path, name):
        w = self.w
        try:
            with self._open(hive, path, w.KEY_SET_VALUE) as k:
                w.DeleteValue(k, name)
        except FileNotFoundError:
            raise RegMissing("That value does not exist.") from None
        except PermissionError:
            raise RegDenied("Windows does not allow changes here. Try running Toolbox as administrator.") from None

    def delete_key(self, hive, path):
        try:
            self.w.DeleteKeyEx(self.hkeys[hive], path, self.view, 0)
        except FileNotFoundError:
            raise RegMissing("That key does not exist.") from None
        except PermissionError:
            raise RegDenied("Windows does not allow changes here. Try running Toolbox as administrator.") from None
        except OSError as e:
            raise RegError(f"Windows could not delete the key ({e}).") from None


def default_backend():
    return WinBackend()


def is_admin():
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:                                            # noqa: BLE001
        return False


# ------------------------------------------------------------------------------------------------ snapshots
def snapshot(backend, hive, path, limit=SNAPSHOT_LIMIT):
    """Everything under a key as nested data, or None if it is bigger than `limit` items."""
    count = [0]

    def walk(p):
        node = {"values": [], "keys": {}}
        for name, t, d in backend.values(hive, p):
            count[0] += 1
            node["values"].append([name, encode(t, d)])
        for sub in backend.subkeys(hive, p):
            count[0] += 1
            if count[0] > limit:
                raise OverflowError
            node["keys"][sub] = walk(join_path(p, sub))
        if count[0] > limit:
            raise OverflowError
        return node
    try:
        return walk(path)
    except OverflowError:
        return None


def restore(backend, hive, path, snap):
    backend.create_key(hive, path)
    for name, enc in snap["values"]:
        t, d = decode(enc)
        backend.set_value(hive, path, name, t, d)
    for sub, node in snap["keys"].items():
        restore(backend, hive, join_path(path, sub), node)


def remove_tree(backend, hive, path):
    for sub in backend.subkeys(hive, path):
        remove_tree(backend, hive, join_path(path, sub))
    backend.delete_key(hive, path)


# ------------------------------------------------------------------------------------------------ the undo journal
class Changer:
    """Makes changes and remembers how to undo them. `journal` is a list of groups, newest last:
    {"label", "time", "steps": [step, ...]}; a step is {"op": "set"/"delkey", ...} (see _undo_step)."""

    def __init__(self, backend, journal=None):
        self.backend = backend
        self.journal = journal if journal is not None else []
        self._group = None

    def begin(self, label):
        self._group = {"label": label, "time": time.time(), "steps": []}

    def end(self):
        g, self._group = self._group, None
        if g and g["steps"]:
            self.journal.append(g)
            del self.journal[:-JOURNAL_GROUPS]
        return g

    def adopt(self, group):
        """Add a group that was worked out elsewhere (an administrator helper made the change) to the journal."""
        if group and group.get("steps"):
            self.journal.append(group)
            del self.journal[:-JOURNAL_GROUPS]

    def _record(self, step):
        if self._group is None:
            raise RegError("internal: change made outside a group")
        self._group["steps"].append(step)

    def _missing_keys(self, hive, path):
        """The levels of `path` that do not exist yet (shallowest first)."""
        parts, out = split_path(path), []
        for i in range(1, len(parts) + 1):
            p = "\\".join(parts[:i])
            if not self.backend.key_exists(hive, p):
                out.append(p)
        return out

    def run(self, label, fn):
        """Run fn(changer) as one undoable group. If it fails half-way what was done is undone."""
        self.begin(label)
        try:
            fn(self)
        except Exception:
            g, self._group = self._group, None
            if g:
                self._undo_steps(g["steps"], quiet=True)
            raise
        return self.end()

    # ---- the changes
    def set_value(self, hive, path, name, vtype, data):
        check_name(name)
        old = self.backend.get(hive, path, name)
        created = self._missing_keys(hive, path)
        self.backend.set_value(hive, path, name, vtype, data)
        self._record({"op": "value", "hive": hive, "path": path, "name": name,
                      "old": encode(*old) if old else None, "created": created})

    def delete_value(self, hive, path, name):
        old = self.backend.get(hive, path, name)
        if old is None:
            return False
        self.backend.delete_value(hive, path, name)
        self._record({"op": "value", "hive": hive, "path": path, "name": name, "old": encode(*old), "created": [],
                      "deleted": True})
        return True

    def create_key(self, hive, path):
        created = self._missing_keys(hive, path)
        if not created:
            return False
        self.backend.create_key(hive, path)
        self._record({"op": "keys", "hive": hive, "created": created})
        return True

    def delete_key(self, hive, path):
        if protected_key(hive, path):
            raise RegError("That key is too important to delete.")
        if not self.backend.key_exists(hive, path):
            return False
        snap = snapshot(self.backend, hive, path)
        if snap is None:
            raise RegError("That key holds too much to delete safely, because the change could not be undone.")
        remove_tree(self.backend, hive, path)
        self._record({"op": "delkey", "hive": hive, "path": path, "snap": snap})
        return True

    # ---- undoing
    def _undo_step(self, step):
        b, hive = self.backend, step["hive"]
        if step["op"] == "value":
            path, name = step["path"], step["name"]
            if step["old"] is None:
                try:
                    b.delete_value(hive, path, name)
                except RegMissing:
                    pass
            else:
                t, d = decode(step["old"])
                b.set_value(hive, path, name, t, d)
            for p in reversed(step.get("created") or []):               # keys this change made, if still empty
                try:
                    if not b.subkeys(hive, p) and not b.values(hive, p):
                        b.delete_key(hive, p)
                except RegError:
                    pass
        elif step["op"] == "keys":
            for p in reversed(step["created"]):
                try:
                    if not b.subkeys(hive, p) and not b.values(hive, p):
                        b.delete_key(hive, p)
                except RegError:
                    pass
        elif step["op"] == "delkey":
            restore(b, hive, step["path"], step["snap"])

    def _undo_steps(self, steps, quiet=False):
        problems, denied = [], False
        for step in reversed(steps):
            try:
                self._undo_step(step)
            except RegDenied as e:
                denied = True
                problems.append(str(e))
            except RegError as e:
                problems.append(str(e))
        if problems and not quiet:
            raise (RegDenied if denied else RegError)("Not everything could be undone: " + problems[0])

    def can_undo(self):
        return bool(self.journal)

    def last_label(self):
        return self.journal[-1]["label"] if self.journal else ""

    def undo(self):
        """Take back the newest group. Returns its label."""
        if not self.journal:
            raise RegError("There is nothing to undo.")
        group = self.journal[-1]
        self._undo_steps(group["steps"])
        self.journal.pop()
        return group["label"]


# ------------------------------------------------------------------------------------------------ administrator helper
# A change Windows refuses is worked out first without making it (RecordingBackend notes what it would do), then
# those writes are handed to a second copy of Toolbox started with "Run as administrator" (Windows shows its normal
# permission question). The helper has no window: it makes the changes, undoes them again if one fails, and reports
# how it went through its exit code. The list of writes travels on the command line, never in a file, so nothing
# else can change it between the permission question and the work.
ELEVATED_FLAG = "--toolbox-elevated-registry"
JOB_LIMIT = 1800                  # characters of job text that fit safely on a command line
EXIT_OK, EXIT_BAD_JOB, EXIT_DENIED, EXIT_FAILED, EXIT_NOT_ADMIN, EXIT_TIMEOUT = 0, 2, 3, 4, 5, 6
ELEVATION_MESSAGES = {
    EXIT_BAD_JOB: "The helper could not read what to change.",
    EXIT_DENIED: "Windows does not allow this change, even with administrator permission.",
    EXIT_FAILED: "The change could not be made, even with administrator permission. Nothing was changed.",
    EXIT_NOT_ADMIN: "Windows did not give the helper administrator permission. Nothing was changed.",
    EXIT_TIMEOUT: "The helper took too long, so Toolbox stopped waiting. It may still finish; press Refresh to check.",
}


class ElevationDeclined(RegError):
    pass


class RecordingBackend:
    """Reads the real registry, but only writes down the changes it is asked to make."""

    def __init__(self, real):
        self.real = real
        self.ops = []

    def __getattr__(self, name):                 # key_exists, subkeys, values, get ...
        return getattr(self.real, name)

    def create_key(self, hive, path):
        self.ops.append({"o": "k", "h": hive, "p": path})

    def set_value(self, hive, path, name, vtype, data):
        self.ops.append({"o": "s", "h": hive, "p": path, "n": name, "v": encode(vtype, data)})

    def delete_value(self, hive, path, name):
        self.ops.append({"o": "d", "h": hive, "p": path, "n": name})

    def delete_key(self, hive, path):
        self.ops.append({"o": "r", "h": hive, "p": path})


def _text(x, limit=MAX_NAME * 4):
    return isinstance(x, str) and len(x) <= limit


def check_ops(ops):
    """The list of writes if it is well formed (raises RegError if not): the helper runs with full rights, so it
    accepts nothing but plain registry writes."""
    if not isinstance(ops, list) or not ops or len(ops) > 400:
        raise RegError("bad job")
    for op in ops:
        if not isinstance(op, dict) or op.get("o") not in ("k", "s", "d", "r"):
            raise RegError("bad job")
        if op.get("h") not in HIVES or not _text(op.get("p")):
            raise RegError("bad job")
        if op["o"] in ("s", "d") and not _text(op.get("n"), MAX_NAME):
            raise RegError("bad job")
        if op["o"] == "s":
            t, _ = decode(op.get("v"))
    return ops


def encode_job(ops):
    """Short text for the command line: the writes as JSON, compressed."""
    import base64
    import json
    import zlib
    raw = json.dumps(check_ops(ops), separators=(",", ":")).encode("utf-8")
    text = base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode("ascii")
    if len(text) > JOB_LIMIT:
        raise RegError("This change is too big to hand to the helper.")
    return text


def decode_job(text):
    import base64
    import json
    import zlib
    try:
        packed = base64.urlsafe_b64decode(str(text).encode("ascii"))
        d = zlib.decompressobj()
        raw = d.decompress(packed, 1_000_000)
        if d.unconsumed_tail:
            raise RegError("bad job")
        return check_ops(json.loads(raw.decode("utf-8")))
    except RegError:
        raise
    except Exception:                                            # noqa: BLE001
        raise RegError("bad job") from None


def retarget_hkcu(ops, sid):
    """Writes under HKEY_CURRENT_USER, rewritten to HKEY_USERS\\<sid>: if somebody else's administrator account
    approves the permission question, the change still lands in the hive of the person using Toolbox."""
    if not sid:
        return [dict(o) for o in ops]
    out = []
    for o in ops:
        o = dict(o)
        if o["h"] == "HKEY_CURRENT_USER":
            o["h"], o["p"] = "HKEY_USERS", join_path(sid, o["p"])
        out.append(o)
    return out


def current_user_sid(run=None):
    """The SID of the signed-in user ('' if it can't be told)."""
    import subprocess
    run = run or subprocess.run
    try:
        out = run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=10).stdout
    except Exception:                                            # noqa: BLE001
        return ""
    m = re.search(r'"(S-1-[0-9-]+)"', out or "")
    return m.group(1) if m else ""


def _missing_levels(backend, hive, path):
    parts, out = split_path(path), []
    for i in range(1, len(parts) + 1):
        p = "\\".join(parts[:i])
        if not backend.key_exists(hive, p):
            out.append(p)
    return out


def replay(backend, ops):
    """Make the writes. If one fails, the ones already made are taken back and the error is raised again."""
    undo = []

    def roll_back():
        for step in reversed(undo):
            kind, hive, path = step[0], step[1], step[2]
            try:
                if kind == "s":
                    _, _, _, name, old, made = step
                    if old is None:
                        try:
                            backend.delete_value(hive, path, name)
                        except RegMissing:
                            pass
                    else:
                        backend.set_value(hive, path, name, old[0], old[1])
                    made_keys = made
                elif kind == "d":
                    backend.set_value(hive, path, step[3], step[4][0], step[4][1])
                    made_keys = []
                elif kind == "k":
                    made_keys = step[3]
                else:                                            # "r": the key came back empty
                    backend.create_key(hive, path)
                    made_keys = []
                for p in reversed(made_keys):
                    if not backend.subkeys(hive, p) and not backend.values(hive, p):
                        backend.delete_key(hive, p)
            except RegError:
                pass

    try:
        for op in ops:
            hive, path, kind = op["h"], op["p"], op["o"]
            if kind == "s":
                t, d = decode(op["v"])
                old, made = backend.get(hive, path, op["n"]), _missing_levels(backend, hive, path)
                backend.set_value(hive, path, op["n"], t, d)
                undo.append(("s", hive, path, op["n"], old, made))
            elif kind == "d":
                old = backend.get(hive, path, op["n"])
                if old is None:
                    continue
                backend.delete_value(hive, path, op["n"])
                undo.append(("d", hive, path, op["n"], old))
            elif kind == "k":
                made = _missing_levels(backend, hive, path)
                backend.create_key(hive, path)
                undo.append(("k", hive, path, made))
            else:
                if not backend.key_exists(hive, path):
                    continue
                backend.delete_key(hive, path)
                undo.append(("r", hive, path))
    except Exception:
        roll_back()
        raise


def elevated_main(job, backend_factory=None, admin_check=None):
    """What the helper does (called from main.py). Returns the exit code."""
    try:
        ops = decode_job(job)
    except RegError:
        return EXIT_BAD_JOB
    if not (admin_check or is_admin)():
        return EXIT_NOT_ADMIN
    try:
        replay((backend_factory or default_backend)(), ops)
    except RegDenied:
        return EXIT_DENIED
    except Exception:                                            # noqa: BLE001
        return EXIT_FAILED
    return EXIT_OK


def helper_command(frozen=None, executable=None, script_root=None):
    """(program, [arguments before the job text]) that starts this app's helper."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    exe = executable or sys.executable
    if frozen:
        return exe, [ELEVATED_FLAG]
    import os
    root = script_root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = ("import sys; sys.path.insert(0, %r); from toolbox_app.registry_engine import elevated_main; "
            "sys.exit(elevated_main(sys.argv[1]))" % root)
    return exe, ["-c", code]


def run_elevated(ops, launcher=None, sid=None):
    """Ask Windows for administrator permission and make `ops` there. Returns the helper's exit code, or raises
    ElevationDeclined if the person said no. `launcher(program, args, job)` is replaced in tests."""
    ops = retarget_hkcu(ops, current_user_sid() if sid is None else sid)
    job = encode_job(ops)
    program, args = helper_command()
    return (launcher or _shell_runas)(program, args, job)


def _shell_runas(program, args, job, wait_seconds=180):
    if sys.platform != "win32":
        raise RegError("Administrator permission is only available on Windows.")
    import ctypes
    import subprocess

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint32), ("fMask", ctypes.c_ulong), ("hwnd", ctypes.c_void_p),
                    ("lpVerb", ctypes.c_wchar_p), ("lpFile", ctypes.c_wchar_p), ("lpParameters", ctypes.c_wchar_p),
                    ("lpDirectory", ctypes.c_wchar_p), ("nShow", ctypes.c_int), ("hInstApp", ctypes.c_void_p),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", ctypes.c_wchar_p), ("hkeyClass", ctypes.c_void_p),
                    ("dwHotKey", ctypes.c_uint32), ("hIconOrMonitor", ctypes.c_void_p), ("hProcess", ctypes.c_void_p)]

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = ctypes.c_int
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.WaitForSingleObject.restype = ctypes.c_uint32
    kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    kernel32.GetExitCodeProcess.restype = ctypes.c_int
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
    info.fMask = 0x40 | 0x400                         # keep the process handle, no error pop-ups of its own
    info.lpVerb = "runas"
    info.lpFile = program
    info.lpParameters = subprocess.list2cmdline(list(args) + [job])
    info.nShow = 0
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        if ctypes.get_last_error() == 1223:           # ERROR_CANCELLED: the person pressed No
            raise ElevationDeclined("Cancelled.")
        raise RegError("Windows could not start the administrator helper.")
    handle = info.hProcess
    if not handle:
        raise RegError("Windows could not start the administrator helper.")
    try:
        if kernel32.WaitForSingleObject(handle, int(wait_seconds * 1000)) != 0:
            return EXIT_TIMEOUT
        code = ctypes.c_uint32(EXIT_FAILED)
        kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        return int(code.value)
    finally:
        kernel32.CloseHandle(handle)


def elevated_error(code):
    return ELEVATION_MESSAGES.get(code, "The change could not be made.")


# ------------------------------------------------------------------------------------------------ .reg export
def _reg_str(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _value_line(name, vtype, data):
    label = "@" if name == "" else _reg_str(name)
    head = label + "="
    if vtype == "REG_SZ":
        return head + _reg_str(data)
    if vtype == "REG_DWORD":
        return head + f"dword:{int(data) & 0xFFFFFFFF:08x}"
    codes = {"REG_BINARY": "hex:", "REG_NONE": "hex(0):", "REG_EXPAND_SZ": "hex(2):", "REG_MULTI_SZ": "hex(7):",
             "REG_QWORD": "hex(b):"}
    if vtype == "REG_EXPAND_SZ":
        raw = (str(data) + "\0").encode("utf-16-le")
    elif vtype == "REG_MULTI_SZ":
        raw = ("".join(s + "\0" for s in data) + "\0").encode("utf-16-le")
    elif vtype == "REG_QWORD":
        raw = (int(data) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little")
    else:
        raw = bytes(data)
    first = head + codes[vtype]
    items = [f"{b:02x}" for b in raw]
    lines, cur = [], first
    for i, it in enumerate(items):
        piece = it + ("," if i < len(items) - 1 else "")
        if len(cur) + len(piece) > 77 and cur.strip():
            lines.append(cur + "\\")
            cur = "  "
        cur += piece
    lines.append(cur)
    return "\n".join(lines)


def to_reg(backend, hive, path, max_keys=20000):
    """The key and everything below it as .reg file text (regedit's format; save it as UTF-16 with a BOM)."""
    out = ["Windows Registry Editor Version 5.00", ""]
    count = [0]

    def walk(p):
        count[0] += 1
        if count[0] > max_keys:
            raise RegError("That key has too many keys below it to export.")
        out.append("[" + format_address(hive, p) + "]")
        for name, t, d in backend.values(hive, p):
            out.append(_value_line(name, t, d))
        out.append("")
        for sub in backend.subkeys(hive, p):
            walk(join_path(p, sub))
    walk(path)
    return "\n".join(out) + "\n"


def write_reg_file(text, target):
    with open(target, "wb") as f:
        f.write(b"\xff\xfe" + text.replace("\n", "\r\n").encode("utf-16-le"))


# ------------------------------------------------------------------------------------------------ searching
def search(backend, hive, path, text, keys=True, names=True, data=True, cancel=None, limit=SEARCH_LIMIT,
           max_visits=200000):
    """Find keys / value names / value data containing `text` below a key. Yields (hive, path, name_or_None, type, data).
    Stops after `limit` hits or when `cancel` is set. Keys it cannot read are skipped."""
    needle = text.lower()
    hits = [0]
    visited = [0]
    stack = [path]
    while stack:
        if cancel is not None and cancel.is_set():
            return
        p = stack.pop()
        visited[0] += 1
        if visited[0] > max_visits:
            return
        try:
            subs = backend.subkeys(hive, p)
            vals = backend.values(hive, p)
        except RegError:
            continue
        if keys and p and needle in split_path(p)[-1].lower():
            hits[0] += 1
            yield (hive, p, None, None, None)
        for name, t, d in vals:
            hit = (names and needle in (name or "(default)").lower()) or \
                  (data and t in ("REG_SZ", "REG_EXPAND_SZ", "REG_MULTI_SZ") and
                   needle in (d if isinstance(d, str) else "\n".join(d)).lower())
            if hit:
                hits[0] += 1
                yield (hive, p, name, t, d)
        if hits[0] >= limit:
            return
        stack.extend(join_path(p, s) for s in reversed(subs))


# ------------------------------------------------------------------------------------------------ quick access
HANDY_PLACES = [
    ("Programs that start with Windows (you)", "HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run"),
    ("Programs that start with Windows (everyone)",
     "HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run"),
    ("Installed programs", "HKEY_LOCAL_MACHINE\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall"),
    ("File Explorer settings", "HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced"),
    ("Your environment variables", "HKEY_CURRENT_USER\\Environment"),
    ("System environment variables",
     "HKEY_LOCAL_MACHINE\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Environment"),
    ("Services", "HKEY_LOCAL_MACHINE\\SYSTEM\\CurrentControlSet\\Services"),
    ("Policies (you)", "HKEY_CURRENT_USER\\Software\\Policies"),
]
RECENT_MAX = 12
FREQUENT_MAX = 8
VISITS_MAX = 300


class QuickAccess:
    """Favourites you pin, plus the places you open most and last (counted as you browse)."""

    def __init__(self, data=None):
        data = data if isinstance(data, dict) else {}
        self.favorites = [p for p in data.get("favorites", []) if isinstance(p, str) and p]
        visits = data.get("visits", {})
        self.visits = {k: v for k, v in visits.items() if isinstance(k, str) and isinstance(v, dict)
                       and isinstance(v.get("n"), int) and isinstance(v.get("t"), (int, float))} \
            if isinstance(visits, dict) else {}

    @staticmethod
    def key_of(hive, path):
        return format_address(hive, path)

    def visit(self, hive, path, now=None):
        if not path and hive not in HIVES:
            return
        if depth(path) < 1:
            return                                   # the roots themselves are not worth remembering
        k = self.key_of(hive, path)
        v = self.visits.get(k, {"n": 0, "t": 0})
        self.visits[k] = {"n": v["n"] + 1, "t": now if now is not None else time.time()}
        if len(self.visits) > VISITS_MAX:            # forget the least useful ones
            keep = sorted(self.visits.items(), key=lambda kv: (kv[1]["n"], kv[1]["t"]), reverse=True)[:VISITS_MAX]
            self.visits = dict(keep)

    def frequent(self, n=FREQUENT_MAX):
        items = [(k, v) for k, v in self.visits.items() if v["n"] >= 2]
        items.sort(key=lambda kv: (kv[1]["n"], kv[1]["t"]), reverse=True)
        return [k for k, _ in items[:n]]

    def recent(self, n=RECENT_MAX):
        items = sorted(self.visits.items(), key=lambda kv: kv[1]["t"], reverse=True)
        return [k for k, _ in items[:n]]

    def toggle_favorite(self, address):
        if address in self.favorites:
            self.favorites.remove(address)
            return False
        self.favorites.append(address)
        return True

    def to_dict(self):
        return {"favorites": self.favorites, "visits": self.visits}


# ------------------------------------------------------------------------------------------------ quick fixes
ADV = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced"
CDM = "Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager"
SEARCH_KEY = "Software\\Microsoft\\Windows\\CurrentVersion\\Search"
HKCU = "HKEY_CURRENT_USER"
DESKTOP_ICONS = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\HideDesktopIcons\\NewStartPanel"
CLSID_MENU = "Software\\Classes\\CLSID\\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}"
# The Windows 11 update of November 2026 (KB5132061) also needs this second key; without that update it does nothing.
CLSID_MENU2 = "Software\\Classes\\CLSID\\{51668040-5e31-4023-bbe3-149163bd80f1}"


def _dw(path, name, on, off=None):
    """A DWORD setting under HKCU: value when the fix is on, and when off (None = remove the value)."""
    return {"hive": HKCU, "path": path, "name": name, "type": "REG_DWORD", "on": on, "off": off}


def _adv(name, on, off=None):
    return _dw(ADV, name, on, off)


def _tips(on=0, off=1):
    return [_dw(CDM, n, on, off) for n in
            ("SystemPaneSuggestionsEnabled", "SubscribedContent-338388Enabled", "SubscribedContent-338389Enabled",
             "SubscribedContent-353694Enabled", "SubscribedContent-353696Enabled", "SubscribedContent-310093Enabled",
             "SubscribedContent-338387Enabled", "SoftLandingEnabled", "RotatingLockScreenOverlayEnabled")] + \
           [_adv("ShowSyncProviderNotifications", on, off)]


# restart: "explorer" = restart File Explorer; "signout" = sign out and back in; None = nothing needed
QUICK_FIXES = [
    {"id": "bing", "title": "Turn off Bing web results in Start search", "restart": "explorer",
     "desc": "Searching from the Start menu only looks at your computer, instead of also showing web results.",
     "ops": [{"hive": HKCU, "path": "Software\\Policies\\Microsoft\\Windows\\Explorer", "name": "DisableSearchBoxSuggestions",
              "type": "REG_DWORD", "on": 1, "off": None},
             _dw(SEARCH_KEY, "BingSearchEnabled", 0), _dw(SEARCH_KEY, "CortanaConsent", 0)]},
    {"id": "classic_menu", "title": "Classic right-click menu (Windows 11)", "restart": "explorer",
     "desc": "Brings back the full right-click menu, so you don't have to press \"Show more options\" first. Sets both "
             "keys that the latest Windows 11 updates need. Press \"Restart File Explorer\" afterwards.",
     "ops": [{"hive": HKCU, "path": CLSID_MENU + "\\InprocServer32", "name": "", "type": "REG_SZ", "on": "", "off": None,
              "delete_key": CLSID_MENU},
             {"hive": HKCU, "path": CLSID_MENU2 + "\\InprocServer32", "name": "", "type": "REG_SZ", "on": "", "off": None,
              "delete_key": CLSID_MENU2}]},
    {"id": "extensions", "title": "Show file extensions", "restart": "explorer",
     "desc": "Shows .txt, .png, .exe and so on after every file name.", "ops": [_adv("HideFileExt", 0, 1)]},
    {"id": "hidden", "title": "Show hidden files and folders", "restart": "explorer",
     "desc": "Shows files and folders that are marked as hidden.", "ops": [_adv("Hidden", 1, 2)]},
    {"id": "fullpath", "title": "Show the full path in File Explorer's title bar", "restart": "explorer",
     "desc": "Shows the whole folder path at the top of the window.",
     "ops": [_dw("Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\CabinetState", "FullPath", 1)]},
    {"id": "this_pc", "title": "Open File Explorer on This PC", "restart": "explorer",
     "desc": "File Explorer starts on This PC (your drives) instead of Home or Quick access.",
     "ops": [_adv("LaunchTo", 1)]},
    {"id": "no_recent", "title": "Stop listing recent and frequent files", "restart": "explorer",
     "desc": "File Explorer no longer shows recently used files and frequent folders.",
     "ops": [_dw("Software\\Microsoft\\Windows\\CurrentVersion\\Explorer", "ShowRecent", 0, 1),
             _dw("Software\\Microsoft\\Windows\\CurrentVersion\\Explorer", "ShowFrequent", 0, 1)]},
    {"id": "no_ads", "title": "Turn off tips, suggestions and ads", "restart": "signout",
     "desc": "Stops Windows showing suggested apps, tips and promotions in Start, Settings and the lock screen.",
     "ops": _tips()},
    {"id": "no_highlights", "title": "Turn off search highlights", "restart": "explorer",
     "desc": "Removes the little pictures and daily doodles from the search box.",
     "ops": [_dw("Software\\Microsoft\\Windows\\CurrentVersion\\SearchSettings", "IsDynamicSearchBoxEnabled", 0, 1)]},
    {"id": "clock_seconds", "title": "Show seconds in the taskbar clock", "restart": "explorer",
     "desc": "The clock in the corner of the taskbar counts seconds.", "ops": [_adv("ShowSecondsInSystemClock", 1, 0)]},
    {"id": "no_widgets", "title": "Hide the Widgets button", "restart": "explorer",
     "desc": "Removes the Widgets button from the taskbar.", "ops": [_adv("TaskbarDa", 0, 1)]},
    {"id": "no_taskview", "title": "Hide the Task View button", "restart": "explorer",
     "desc": "Removes the Task View button from the taskbar.", "ops": [_adv("ShowTaskViewButton", 0, 1)]},
    {"id": "no_chat", "title": "Hide the Chat (Teams) button", "restart": "explorer",
     "desc": "Removes the Chat button from the taskbar.", "ops": [_adv("TaskbarMn", 0, 1)]},
    {"id": "taskbar_left", "title": "Align the taskbar to the left (Windows 11)", "restart": "explorer",
     "desc": "Puts the Start button and the icons on the left, like older Windows.", "ops": [_adv("TaskbarAl", 0, 1)]},
    {"id": "no_snap_flyout", "title": "Turn off the Snap layouts pop-up (Windows 11)", "restart": "explorer",
     "desc": "Stops the layout picker appearing when you point at a window's maximise button.",
     "ops": [_adv("EnableSnapAssistFlyout", 0, 1)]},
    {"id": "no_shake", "title": "Turn off \"shake to minimise\"", "restart": "explorer",
     "desc": "Shaking a window with the mouse no longer minimises all the others.", "ops": [_adv("DisallowShaking", 1)]},
    # ---- added in V26
    {"id": "no_copilot_button", "title": "Hide the Copilot button", "restart": "explorer",
     "desc": "Removes the Copilot button from the taskbar.", "ops": [_adv("ShowCopilotButton", 0, 1)]},
    {"id": "no_copilot", "title": "Turn off Windows Copilot", "restart": "signout",
     "desc": "Tells Windows not to start Copilot at all.",
     "ops": [_dw("Software\\Policies\\Microsoft\\Windows\\WindowsCopilot", "TurnOffWindowsCopilot", 1)]},
    {"id": "no_ai_analysis", "title": "Turn off Windows AI snapshots (Recall)", "restart": "signout",
     "desc": "Stops Windows saving snapshots of your screen for its AI features, on PCs that have them.",
     "ops": [_dw("Software\\Policies\\Microsoft\\Windows\\WindowsAI", "DisableAIDataAnalysis", 1)]},
    {"id": "hide_taskbar_search", "title": "Hide the search box on the taskbar", "restart": "explorer",
     "desc": "Removes the search box (or icon) from the taskbar. The Windows key still searches.",
     "ops": [_dw(SEARCH_KEY, "SearchboxTaskbarMode", 0, 2)]},
    {"id": "dark_mode", "title": "Dark mode for Windows and apps", "restart": None,
     "desc": "Uses the dark colours in Windows and in apps that follow the setting.",
     "ops": [_dw("Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize", "AppsUseLightTheme", 0, 1),
             _dw("Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize", "SystemUsesLightTheme", 0, 1)]},
    {"id": "no_transparency", "title": "Turn off transparency effects", "restart": None,
     "desc": "Windows, Start and the taskbar are solid instead of see-through (a little faster on old PCs).",
     "ops": [_dw("Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize", "EnableTransparency", 0, 1)]},
    {"id": "fast_menus", "title": "Faster menus", "restart": "signout",
     "desc": "Menus open without the short delay.",
     "ops": [{"hive": HKCU, "path": "Control Panel\\Desktop", "name": "MenuShowDelay", "type": "REG_SZ", "on": "0", "off": "400"}]},
    {"id": "desktop_this_pc", "title": "Show This PC on the desktop", "restart": "explorer",
     "desc": "Puts the This PC icon on your desktop.",
     "ops": [_dw(DESKTOP_ICONS, "{20D04FE0-3AEA-1069-A2D8-08002B30309D}", 0, 1)]},
    {"id": "desktop_user_files", "title": "Show your personal folder on the desktop", "restart": "explorer",
     "desc": "Puts the icon for your user folder (documents, pictures...) on the desktop.",
     "ops": [_dw(DESKTOP_ICONS, "{59031a47-3f72-44a7-89c5-5595fe6b30ee}", 0, 1)]},
    {"id": "desktop_network", "title": "Show Network on the desktop", "restart": "explorer",
     "desc": "Puts the Network icon on your desktop.",
     "ops": [_dw(DESKTOP_ICONS, "{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}", 0, 1)]},
    {"id": "protected_files", "title": "Show protected system files", "restart": "explorer",
     "desc": "Also shows the files Windows hides most carefully. Only for people who know what they are looking for.",
     "ops": [_adv("ShowSuperHidden", 1, 0)]},
    {"id": "no_thumbnails", "title": "Always show icons, never thumbnails", "restart": "explorer",
     "desc": "File Explorer shows plain file icons instead of small previews of pictures and videos.",
     "ops": [_adv("IconsOnly", 1, 0)]},
    {"id": "separate_windows", "title": "Open each folder in its own process", "restart": "explorer",
     "desc": "A folder that hangs no longer takes the other File Explorer windows with it.",
     "ops": [_adv("SeparateProcess", 1, 0)]},
    {"id": "checkboxes", "title": "Tick boxes to select files", "restart": "explorer",
     "desc": "Every file gets a small tick box so you can select several without holding Ctrl.",
     "ops": [_adv("AutoCheckSelect", 1, 0)]},
    {"id": "no_group_taskbar", "title": "Never combine taskbar buttons", "restart": "explorer",
     "desc": "Every open window gets its own button on the taskbar, even from the same program.",
     "ops": [_adv("TaskbarGlomLevel", 2, 0)]},
    {"id": "no_recent_start", "title": "Stop showing recently opened items in Start", "restart": "explorer",
     "desc": "Start, jump lists and File Explorer no longer remember what you opened lately.",
     "ops": [_adv("Start_TrackDocs", 0, 1), _adv("Start_TrackProgs", 0, 1)]},
    {"id": "no_ad_id", "title": "Turn off the advertising ID", "restart": None,
     "desc": "Apps can no longer use your advertising ID to show you ads based on what you do.",
     "ops": [_dw("Software\\Microsoft\\Windows\\CurrentVersion\\AdvertisingInfo", "Enabled", 0, 1)]},
    {"id": "no_language_list", "title": "Don't let websites read your language list", "restart": None,
     "desc": "Websites can't peek at the languages you have installed to tailor what they show.",
     "ops": [_dw("Control Panel\\International\\User Profile", "HttpAcceptLanguageOptOut", 1)]},
    {"id": "no_game_bar", "title": "Turn off the Xbox Game Bar and game recording", "restart": "signout",
     "desc": "No more Game Bar pop-ups when you press Win+G or a controller button, and no background recording.",
     "ops": [_dw("Software\\Microsoft\\Windows\\CurrentVersion\\GameDVR", "AppCaptureEnabled", 0, 1),
             _dw("System\\GameConfigStore", "GameDVR_Enabled", 0, 1)]},
    {"id": "no_sticky_prompt", "title": "Stop the Sticky Keys pop-up", "restart": None,
     "desc": "Pressing Shift five times in a row (in a game, say) no longer opens the Sticky Keys question. "
             "The same for Filter Keys and Toggle Keys.",
     "ops": [{"hive": HKCU, "path": "Control Panel\\Accessibility\\StickyKeys", "name": "Flags", "type": "REG_SZ", "on": "506", "off": "510"},
             {"hive": HKCU, "path": "Control Panel\\Accessibility\\Keyboard Response", "name": "Flags", "type": "REG_SZ", "on": "122", "off": "126"},
             {"hive": HKCU, "path": "Control Panel\\Accessibility\\ToggleKeys", "name": "Flags", "type": "REG_SZ", "on": "58", "off": "62"}]},
    {"id": "raw_mouse", "title": "Turn off mouse acceleration", "restart": "signout",
     "desc": "The pointer moves the same distance for the same mouse movement (\"Enhance pointer precision\" off). Good for games.",
     "ops": [{"hive": HKCU, "path": "Control Panel\\Mouse", "name": "MouseSpeed", "type": "REG_SZ", "on": "0", "off": "1"},
             {"hive": HKCU, "path": "Control Panel\\Mouse", "name": "MouseThreshold1", "type": "REG_SZ", "on": "0", "off": "6"},
             {"hive": HKCU, "path": "Control Panel\\Mouse", "name": "MouseThreshold2", "type": "REG_SZ", "on": "0", "off": "10"}]},
    {"id": "no_snap_assist", "title": "Turn off window snapping suggestions", "restart": "explorer",
     "desc": "After snapping a window to a side, Windows stops offering the other open windows to fill the rest.",
     "ops": [_adv("SnapAssist", 0, 1)]},
    {"id": "no_lockscreen_bg", "title": "Lock screen: no 'fun facts' and tips", "restart": "signout",
     "desc": "Removes the extra tips and tricks that appear over the lock screen picture.",
     "ops": [_dw(CDM, "RotatingLockScreenOverlayEnabled", 0, 1), _dw(CDM, "SubscribedContent-338387Enabled", 0, 1)]},
]
FIX_BY_ID = {f["id"]: f for f in QUICK_FIXES}


def fix_state(backend, fix):
    """'on' when every setting of the fix is applied, 'off' when none is, 'partly' otherwise."""
    on = 0
    for op in fix["ops"]:
        try:
            got = backend.get(op["hive"], op["path"], op["name"]) if backend.key_exists(op["hive"], op["path"]) else None
        except RegError:
            got = None
        if got is not None and got[0] == op["type"] and got[1] == op["on"]:
            on += 1
    return "on" if on == len(fix["ops"]) else "off" if on == 0 else "partly"


def apply_fix_ops(changer, fix, turn_on):
    """The changes of a quick fix, made through `changer` (which must have a group open)."""
    for op in fix["ops"]:
        if turn_on:
            changer.set_value(op["hive"], op["path"], op["name"], op["type"], op["on"])
        elif op.get("delete_key"):
            if changer.backend.key_exists(op["hive"], op["delete_key"]):
                changer.delete_key(op["hive"], op["delete_key"])
        elif op["off"] is None:
            if changer.backend.key_exists(op["hive"], op["path"]):
                changer.delete_value(op["hive"], op["path"], op["name"])
        else:
            changer.set_value(op["hive"], op["path"], op["name"], op["type"], op["off"])


def fix_label(fix, turn_on):
    return ("Turned on: " if turn_on else "Turned off: ") + fix["title"]


def apply_fix(changer, fix, turn_on):
    """Turn a quick fix on or off as one undoable change."""
    return changer.run(fix_label(fix, turn_on), lambda c: apply_fix_ops(c, fix, turn_on))
