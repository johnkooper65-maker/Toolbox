"""Ren'Py save files: reading them, changing plain values (numbers, true/false, text) and writing them back.

A Ren'Py save is a zip file with the game's state in a Python 'pickle' called `log`. A pickle can run code when it is
loaded, so Toolbox never loads it: it only reads the pickle's instructions (with pickletools) and builds a tree of what
is in it. A value is changed by replacing just the bytes of that one value; everything else in the file stays exactly
as it was, so objects Toolbox doesn't understand are not damaged.

Only the pickle formats Ren'Py writes (protocol 2, no 'frames') can be edited. Anything else can still be looked at."""
import io
import os
import pickletools
import struct
import tempfile
import zipfile
from pathlib import Path

LOG_NAME = "log"


class RenpySaveError(Exception):
    pass


class Node:
    """One thing in the pickle. `kind`: int float bool none str bytes tuple list dict set global obj ref."""
    __slots__ = ("kind", "value", "start", "end", "items", "state", "cls", "args", "enc", "refs", "target", "memo",
                 "origin", "memo_end")

    def __init__(self, kind, value=None, start=0, end=0):
        self.kind, self.value, self.start, self.end = kind, value, start, end
        self.items = []             # list: [node]; dict / obj dict part: [(key node, value node)]; set: [node]
        self.state = None
        self.cls = None
        self.args = None
        self.enc = None             # the opcode a text value was written with (so the new one is written the same way)
        self.refs = 0               # how many times other places point at this value through the memo
        self.target = None          # for 'ref': the node it points at
        self.memo = None
        self.memo_end = None        # where the instruction that remembers this value ends
        self.origin = None

    @property
    def scalar(self):
        return self.kind in ("int", "float", "bool", "str", "ref") and (self.kind != "ref" or self.target.kind in
                                                                        ("int", "float", "bool", "str"))

    def resolved(self):
        return self.target if self.kind == "ref" else self


def _label_of(node):
    node = node.resolved()
    if node.kind in ("str", "int", "float", "bool"):
        return str(node.value)
    if node.kind == "none":
        return "None"
    if node.kind == "global":
        return node.value
    return f"<{node.kind}>"


class Scan:
    """The tree of one pickle: `root`, plus `editable` (False when the file uses something that makes patching
    unsafe) and `why` (the reason)."""

    def __init__(self, data):
        self.data = bytes(data)
        self.root = None
        self.editable = True
        self.why = ""
        self.ops = 0
        self._build()

    # ---- reading the instructions
    def _build(self):
        data = self.data
        try:
            ops = list(pickletools.genops(data))
        except Exception as e:                            # noqa: BLE001
            raise RenpySaveError(f"The save's data can't be read ({e.__class__.__name__}).") from None
        self.ops = len(ops)
        stack, marks, memo = [], [], {}
        last_memo = [0]
        n_ops = len(ops)

        def end_of(i):
            return ops[i + 1][2] if i + 1 < n_ops else len(data)

        def pop_mark():
            m = marks.pop()
            items = stack[m:]
            del stack[m:]
            return items

        for i, (op, arg, pos) in enumerate(ops):
            name, end = op.name, end_of(i)
            if name == "PROTO":
                if arg != 2:
                    self._no(f"it uses pickle protocol {arg} (Ren'Py saves use 2)")
            elif name == "FRAME":
                self._no("it uses pickle frames")
            elif name in ("BININT", "BININT1", "BININT2", "INT", "LONG", "LONG1", "LONG4"):
                if name == "INT" and arg in (True, False):
                    stack.append(Node("bool", bool(arg), pos, end))
                else:
                    node = Node("int", int(arg), pos, end)
                    node.enc = name
                    stack.append(node)
            elif name in ("BINFLOAT", "FLOAT"):
                node = Node("float", float(arg), pos, end)
                node.enc = name
                stack.append(node)
            elif name in ("NEWTRUE", "NEWFALSE"):
                stack.append(Node("bool", name == "NEWTRUE", pos, end))
            elif name == "NONE":
                stack.append(Node("none", None, pos, end))
            elif name in ("STRING", "BINSTRING", "SHORT_BINSTRING"):
                node = Node("str", arg.decode("latin-1") if isinstance(arg, bytes) else str(arg), pos, end)
                node.enc = name
                stack.append(node)
            elif name in ("UNICODE", "BINUNICODE", "SHORT_BINUNICODE", "BINUNICODE8"):
                node = Node("str", arg, pos, end)
                node.enc = name
                stack.append(node)
            elif name in ("BINBYTES", "SHORT_BINBYTES", "BINBYTES8", "BYTEARRAY8"):
                stack.append(Node("bytes", bytes(arg), pos, end))
            elif name == "EMPTY_LIST":
                stack.append(Node("list", None, pos, end))
            elif name == "EMPTY_DICT":
                stack.append(Node("dict", None, pos, end))
            elif name == "EMPTY_TUPLE":
                stack.append(Node("tuple", None, pos, end))
            elif name == "EMPTY_SET":
                stack.append(Node("set", None, pos, end))
            elif name == "MARK":
                marks.append(len(stack))
            elif name in ("TUPLE", "LIST", "FROZENSET"):
                items = pop_mark()
                node = Node({"TUPLE": "tuple", "LIST": "list", "FROZENSET": "set"}[name], None, pos, end)
                node.items = items
                stack.append(node)
            elif name in ("TUPLE1", "TUPLE2", "TUPLE3"):
                k = int(name[-1])
                items = stack[-k:]
                del stack[-k:]
                node = Node("tuple", None, pos, end)
                node.items = items
                stack.append(node)
            elif name == "DICT":
                items = pop_mark()
                node = Node("dict", None, pos, end)
                node.items = list(zip(items[0::2], items[1::2]))
                stack.append(node)
            elif name == "APPEND":
                v = stack.pop()
                self._container(stack[-1]).items.append(v)
            elif name == "APPENDS":
                items = pop_mark()
                self._container(stack[-1]).items.extend(items)
            elif name == "ADDITEMS":
                items = pop_mark()
                self._container(stack[-1]).items.extend(items)
            elif name == "SETITEM":
                v, k = stack.pop(), stack.pop()
                self._container(stack[-1]).items.append((k, v))
            elif name == "SETITEMS":
                items = pop_mark()
                self._container(stack[-1]).items.extend(zip(items[0::2], items[1::2]))
            elif name == "GLOBAL":
                mod, _, nm = str(arg).partition(" ")
                node = Node("global", f"{mod}.{nm}", pos, end)
                stack.append(node)
            elif name == "STACK_GLOBAL":
                nm, mod = stack.pop(), stack.pop()
                stack.append(Node("global", f"{mod.resolved().value}.{nm.resolved().value}", pos, end))
            elif name == "REDUCE":
                a, f = stack.pop(), stack.pop()
                node = Node("obj", None, pos, end)
                node.cls, node.args = f, a
                stack.append(node)
            elif name == "NEWOBJ":
                a, c = stack.pop(), stack.pop()
                node = Node("obj", None, pos, end)
                node.cls, node.args = c, a
                stack.append(node)
            elif name == "NEWOBJ_EX":
                kw, a, c = stack.pop(), stack.pop(), stack.pop()
                node = Node("obj", None, pos, end)
                node.cls, node.args = c, a
                stack.append(node)
            elif name in ("INST", "OBJ"):
                if name == "INST":
                    items = pop_mark()
                    mod, _, nm = str(arg).partition(" ")
                    cls = Node("global", f"{mod}.{nm}", pos, end)
                else:
                    items = pop_mark()
                    cls, items = items[0], items[1:]
                node = Node("obj", None, pos, end)
                node.cls = cls
                node.args = Node("tuple", None, pos, end)
                node.args.items = items
                stack.append(node)
            elif name == "BUILD":
                st = stack.pop()
                obj = stack[-1]
                if obj.kind not in ("obj", "dict", "list", "tuple", "set", "global"):
                    obj = obj.resolved()
                obj.state = st
            elif name in ("PUT", "BINPUT", "LONG_BINPUT"):
                if stack:
                    stack[-1].memo = arg
                    stack[-1].memo_end = end
                    memo[arg] = stack[-1]
            elif name == "MEMOIZE":
                if stack:
                    stack[-1].memo = last_memo[0]
                    stack[-1].memo_end = end
                    memo[last_memo[0]] = stack[-1]
                    last_memo[0] += 1
            elif name in ("GET", "BINGET", "LONG_BINGET"):
                target = memo.get(arg if not isinstance(arg, str) else int(arg))
                if target is None:
                    raise RenpySaveError("The save's data refers to something that isn't there (it is damaged).")
                target.refs += 1
                node = Node("ref", None, pos, end)
                node.target = target
                stack.append(node)
            elif name == "POP":
                stack.pop()
            elif name == "POP_MARK":
                pop_mark()
            elif name == "DUP":
                stack.append(stack[-1])
            elif name == "STOP":
                break
            else:
                self._no(f"it uses an instruction Toolbox doesn't handle ({name})")
                break
        if len(stack) < 1:
            raise RenpySaveError("The save's data is empty.")
        self.root = stack[-1]

    def _container(self, node):
        return node.resolved()

    def _no(self, why):
        self.editable = False
        if not self.why:
            self.why = why

    # ---- looking at it
    def children(self, node):
        """[(label, child node)] for showing a node in a tree."""
        node = node.resolved()
        out = []
        if node.kind == "dict":
            out = [(_label_of(k), v) for k, v in node.items]
        elif node.kind in ("list", "tuple", "set"):
            out = [(str(i), v) for i, v in enumerate(node.items)]
        elif node.kind == "obj":
            if node.state is not None:
                st = node.state.resolved()
                if st.kind == "dict":
                    out.extend((_label_of(k), v) for k, v in st.items)
                elif st.kind == "tuple" and st.items:
                    for i, v in enumerate(st.items):
                        vr = v.resolved()
                        if vr.kind == "dict":
                            out.extend((_label_of(k), vv) for k, vv in vr.items)
                        elif vr.kind != "none":
                            out.append((f"state{i}", v))
                else:
                    out.append(("state", node.state))
            if node.items:
                if node.kind == "obj" and node.items and isinstance(node.items[0], tuple):
                    out.extend((_label_of(k), v) for k, v in node.items)
                else:
                    out.extend((str(i), v) for i, v in enumerate(node.items))
            if node.args is not None and node.args.resolved().kind == "tuple":
                for i, v in enumerate(node.args.resolved().items):
                    out.append((f"arg{i}", v))
        return out

    def describe(self, node):
        node = node.resolved()
        k = node.kind
        if k == "str":
            return repr(node.value) if len(node.value) <= 80 else repr(node.value[:77] + "...")
        if k in ("int", "float", "bool"):
            return str(node.value)
        if k == "none":
            return "None"
        if k == "bytes":
            return f"bytes({len(node.value)})"
        if k == "global":
            return node.value
        if k == "obj":
            return _label_of(node.cls) if node.cls is not None else "object"
        n = len(self.children(node))
        return f"{k} ({n} item{'s' if n != 1 else ''})"

    # ---- changing values
    def can_patch(self, node, new):
        """None when `node` can be set to `new`, otherwise the reason it can't."""
        if not self.editable:
            return f"This save can only be looked at: {self.why}."
        target = node.resolved()
        if target.kind == "bool":
            return None if isinstance(new, bool) else "Pick true or false."
        if target.kind == "int":
            if isinstance(new, bool) or not isinstance(new, int):
                return "That needs a whole number."
            return None
        if target.kind == "float":
            return None if isinstance(new, (int, float)) and not isinstance(new, bool) else "That needs a number."
        if target.kind == "str":
            if not isinstance(new, str):
                return "That needs text."
            return None
        return "Only numbers, true/false and text can be changed."


def _encode(node, new):
    """The bytes that write `new` in place of the value `node` (same style as the original)."""
    t = node.resolved()
    if t.kind == "bool":
        return b"\x88" if new else b"\x89"
    if t.kind == "int":
        v = int(new)
        if 0 <= v < 256:
            return b"K" + bytes([v])
        if 0 <= v < 65536:
            return b"M" + struct.pack("<H", v)
        if -2 ** 31 <= v < 2 ** 31:
            return b"J" + struct.pack("<i", v)
        raw = v.to_bytes((v.bit_length() + 8) // 8, "little", signed=True)
        if len(raw) < 256:
            return b"\x8a" + bytes([len(raw)]) + raw
        return b"\x8b" + struct.pack("<i", len(raw)) + raw
    if t.kind == "float":
        return b"G" + struct.pack(">d", float(new))
    if t.kind == "str":
        enc = t.enc if node.kind != "ref" else None
        if enc in ("SHORT_BINSTRING", "BINSTRING", "STRING"):
            raw = str(new).encode("latin-1", "replace") if all(ord(c) < 256 for c in str(new)) else None
            if raw is not None and len(raw) < 256:
                return b"U" + bytes([len(raw)]) + raw
            if raw is not None:
                return b"T" + struct.pack("<i", len(raw)) + raw
        raw = str(new).encode("utf-8", "surrogatepass")
        return b"X" + struct.pack("<I", len(raw)) + raw
    raise RenpySaveError("That value can't be changed.")


def patched(scan, changes):
    """The pickle's bytes with `changes` ([(node, new value)]) applied."""
    edits = []
    for node, new in changes:
        why = scan.can_patch(node, new)
        if why:
            raise RenpySaveError(why)
        new_bytes = _encode(node, new)
        if node.kind != "ref" and node.refs and node.memo_end:
            # other places in the save point at this text: keep the old text remembered (so they keep it) and
            # drop it from the stack before the new text is put in this one place
            edits.append((node.start, node.memo_end, scan.data[node.start:node.memo_end] + b"0" + new_bytes))
        else:
            # a reference (a 'get' of a remembered value) is replaced by the new value written out in full
            edits.append((node.start, node.end, new_bytes))
    edits.sort(key=lambda e: e[0], reverse=True)
    out = bytearray(scan.data)
    seen = set()
    for start, end, new in edits:
        if start in seen:
            continue
        seen.add(start)
        out[start:end] = new
    return bytes(out)


# ---------- the zip file ----------
class RenpySave:
    """A Ren'Py save file: its zip members and the scanned `log`."""

    def __init__(self, path):
        self.path = Path(path)
        self.members = []                    # [(ZipInfo, bytes)]
        self.log_index = None
        self.scan = None
        self._read()

    def _read(self):
        try:
            with zipfile.ZipFile(self.path) as z:
                for info in z.infolist():
                    self.members.append((info, z.read(info)))
        except zipfile.BadZipFile:
            raise RenpySaveError("This isn't a Ren'Py save file (it is not a zip file), or it is damaged.") from None
        except OSError as e:
            raise RenpySaveError(f"The file can't be read ({e.strerror or e.__class__.__name__}).") from None
        for i, (info, _data) in enumerate(self.members):
            if info.filename == LOG_NAME:
                self.log_index = i
        if self.log_index is None:
            raise RenpySaveError("This zip file has no game data in it ('log'), so it isn't a Ren'Py save.")
        self.scan = Scan(self.members[self.log_index][1])

    @property
    def names(self):
        return [info.filename for info, _d in self.members]

    def extra_info(self):
        for info, data in self.members:
            if info.filename == "extra_info":
                try:
                    return data.decode("utf-8", "replace")
                except Exception:                                     # noqa: BLE001
                    return ""
        return ""

    def renpy_version(self):
        for info, data in self.members:
            if info.filename == "renpy_version":
                return data.decode("utf-8", "replace").strip()
        return ""

    def has_signature(self):
        return "signatures" in self.names

    def write(self, target, changes):
        """Write the save with `changes` ([(node, new value)]) to `target`, the other members untouched. The new file
        is built beside the target first and moved into place, so a failure never leaves half a save."""
        new_log = patched(self.scan, changes) if changes else self.members[self.log_index][1]
        target = Path(target)
        fd, tmp = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=str(target.parent))
        os.close(fd)
        try:
            with zipfile.ZipFile(tmp, "w") as z:
                for i, (info, data) in enumerate(self.members):
                    zi = zipfile.ZipInfo(info.filename, info.date_time)
                    zi.compress_type = info.compress_type
                    zi.external_attr = info.external_attr
                    zi.comment = info.comment
                    zi.create_system = info.create_system
                    z.writestr(zi, new_log if i == self.log_index else data)
            # the result must read back and scan cleanly before it replaces anything
            check = RenpySave(tmp)
            if check.scan.ops == 0:
                raise RenpySaveError("The new file could not be read back.")
            os.replace(tmp, target)
        except RenpySaveError:
            _silent_remove(tmp)
            raise
        except OSError as e:
            _silent_remove(tmp)
            raise RenpySaveError(f"The file couldn't be written ({e.strerror or e.__class__.__name__}).") from None
        return new_log


def _silent_remove(p):
    try:
        os.remove(p)
    except OSError:
        pass


# ---------- helpers for the editor tab ----------
def variables(scan):
    """[(name, node)] for the game's own variables: the plain values in the first dictionary of the save whose keys look
    like 'store.name' (Ren'Py keeps every variable there)."""
    root = scan.root.resolved()
    cands = [root]
    if root.kind == "tuple":
        cands = list(root.items) + cands
    for c in cands:
        c = c.resolved()
        if c.kind != "dict":
            continue
        out = []
        for k, v in c.items:
            key = _label_of(k)
            if not key.startswith("store."):
                continue
            if v.resolved().kind in ("int", "float", "bool", "str"):
                out.append((key[len("store."):], v))
        if out:
            return out
    return []


def is_internal(name):
    """Ren'Py's own variables (start with an underscore, or are part of its tools)."""
    first = name.split(".")[-1] if name else name
    return first.startswith("_") or name.startswith(("config.", "preferences.", "persistent.", "renpy.", "audio.",
                                                       "gui.", "style.", "layout.", "director.", "achievement.", "updater."))


def find_nodes(scan, text, limit=500):
    """[(path, node)] of the plain values whose path or value contains `text` (for the 'All data' search)."""
    text = text.lower()
    out = []
    seen = set()

    def walk(node, path, depth):
        if len(out) >= limit or depth > 40:
            return
        node = node.resolved()
        if id(node) in seen and node.kind not in ("int", "float", "bool", "str"):
            return
        seen.add(id(node))
        for label, child in scan.children(node):
            p = path + [label]
            c = child.resolved()
            if c.kind in ("int", "float", "bool", "str"):
                if text in ".".join(p).lower() or text in str(c.value).lower():
                    out.append((p, child))
            else:
                walk(child, p, depth + 1)
    walk(scan.root, [], 0)
    return out


def parse_value(kind, text):
    """Turn what was typed into a value of the same kind, or raise ValueError with a plain message."""
    text = text.strip()
    if kind == "bool":
        low = text.lower()
        if low in ("true", "1", "yes", "on"):
            return True
        if low in ("false", "0", "no", "off"):
            return False
        raise ValueError("Type true or false.")
    if kind == "int":
        try:
            return int(text.replace(",", "").replace("_", ""), 0) if text.lower().startswith(("0x", "-0x")) else int(
                text.replace(",", "").replace("_", ""))
        except ValueError:
            raise ValueError("Type a whole number.") from None
    if kind == "float":
        try:
            v = float(text.replace(",", "."))
        except ValueError:
            raise ValueError("Type a number.") from None
        if v != v or v in (float("inf"), float("-inf")):
            raise ValueError("Type a normal number.")
        return v
    return text
