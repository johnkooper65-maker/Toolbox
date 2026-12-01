"""Ruby's Marshal format (version 4.8), enough to read and write RPG Maker XP / VX / VX Ace save files losslessly.

No window code. Three layers:
  loads_all(bytes)  -> [Ruby values], every one a separate Marshal.dump (a save file is a few of them, one after the other)
  dumps(value)      -> bytes, the reverse
  to_json(...) / from_json(...)  -> the same data as plain Python dicts/lists, in the shape the MV/MZ save editor already
                      uses (an object's @gold becomes "_gold", the class name is "@", a hash with number keys is a dict
                      with the numbers as text). Objects the game reaches twice carry "@c": id and later "@r": id, as in MV.
Anything this module does not understand raises MarshalError with words a person can read, so a save is never half-written.
"""
import base64
import re
import struct


class MarshalError(Exception):
    pass


class RSym(str):
    """A Ruby symbol."""


class RStr:
    def __init__(self, raw=b"", ivars=None):
        self.raw = raw
        self.ivars = ivars if ivars is not None else []          # [(RSym, value)] such as E=true or encoding="Windows-31J"
        self.klass = None
        self.ext = []


class RArray(list):
    klass = None
    ext = ()


class RHash:
    def __init__(self):
        self.pairs = []                                          # [(key, value)]
        self.default = None
        self.has_default = False
        self.klass = None
        self.ext = []


class RObject:
    def __init__(self, cls):
        self.cls = cls
        self.ivars = []                                          # [(RSym "@name", value)]
        self.ext = []


class RStruct:
    def __init__(self, cls):
        self.cls = cls
        self.members = []
        self.ext = []


class RUserDef:
    def __init__(self, cls, raw):
        self.cls = cls
        self.raw = raw
        self.ivars = []
        self.ext = []


class RUserMarshal:
    def __init__(self, cls):
        self.cls = cls
        self.value = None
        self.ext = []


class RClassRef:
    def __init__(self, kind, name):
        self.kind = kind                                         # "c" class, "m" module, "M" old-style either
        self.name = name


class RRegexp:
    def __init__(self, raw, opts):
        self.raw = raw
        self.opts = opts
        self.ivars = []


# ================================================================== reading
class _Reader:
    def __init__(self, data, pos=0):
        self.d = data
        self.p = pos
        self.syms = []
        self.objs = []
        self.linked = set()

    def byte(self):
        if self.p >= len(self.d):
            raise MarshalError("The save ends in the middle of its data.")
        b = self.d[self.p]
        self.p += 1
        return b

    def take(self, n):
        if n < 0 or self.p + n > len(self.d):
            raise MarshalError("The save ends in the middle of its data.")
        out = self.d[self.p:self.p + n]
        self.p += n
        return out

    def long(self):
        c = self.byte()
        if c > 127:
            c -= 256
        if c == 0:
            return 0
        if 5 <= c <= 127:
            return c - 5
        if -128 <= c <= -5:
            return c + 5
        if c > 0:
            return int.from_bytes(self.take(c), "little")
        n = -c
        return int.from_bytes(self.take(n), "little") - (1 << (8 * n))

    def symbol(self):
        t = chr(self.byte())
        if t == ":":
            name = RSym(self.take(self.long()).decode("utf-8", "surrogateescape"))
            self.syms.append(name)
            return name
        if t == ";":
            i = self.long()
            if not 0 <= i < len(self.syms):
                raise MarshalError("The save has a broken symbol reference.")
            return self.syms[i]
        raise MarshalError("The save has an unexpected piece of data where a name should be.")

    def reg(self, obj):
        self.objs.append(obj)
        return obj

    def ivar_pairs(self):
        out = []
        for _ in range(self.long()):
            k = self.symbol()
            out.append((k, self.read()))
        return out

    def read(self):
        t = chr(self.byte())
        if t == "0":
            return None
        if t == "T":
            return True
        if t == "F":
            return False
        if t == "i":
            return self.long()
        if t in ":;":
            self.p -= 1
            return self.symbol()
        if t == "@":
            i = self.long()
            if not 0 <= i < len(self.objs):
                raise MarshalError("The save has a broken object reference.")
            self.linked.add(i)
            return self.objs[i]
        if t == "I":
            obj = self.read()
            pairs = self.ivar_pairs()
            if isinstance(obj, (RStr, RUserDef, RRegexp)):
                obj.ivars.extend(pairs)
            elif isinstance(obj, (RArray, RHash)):
                pass
            else:
                raise MarshalError("The save has extra data on something that cannot carry it.")
            return obj
        if t == '"':
            return self.reg(RStr(self.take(self.long())))
        if t == "f":
            s = self.take(self.long()).split(b"\0")[0].decode("ascii", "replace")
            if s == "inf":
                v = float("inf")
            elif s == "-inf":
                v = float("-inf")
            elif s == "nan":
                v = float("nan")
            else:
                try:
                    v = float(s)
                except ValueError:
                    raise MarshalError("The save has a number that cannot be read.") from None
            return self.reg(v)
        if t == "l":
            sign = chr(self.byte())
            n = self.long()
            v = int.from_bytes(self.take(2 * n), "little")
            return self.reg(-v if sign == "-" else v)
        if t == "[":
            arr = self.reg(RArray())
            for _ in range(self.long()):
                arr.append(self.read())
            return arr
        if t in "{}":
            h = self.reg(RHash())
            for _ in range(self.long()):
                k = self.read()
                h.pairs.append((k, self.read()))
            if t == "}":
                h.default = self.read()
                h.has_default = True
            return h
        if t == "o":
            name = self.symbol()
            obj = self.reg(RObject(name))
            obj.ivars = self.ivar_pairs()
            return obj
        if t == "S":
            name = self.symbol()
            obj = self.reg(RStruct(name))
            for _ in range(self.long()):
                k = self.symbol()
                obj.members.append((k, self.read()))
            return obj
        if t == "u":
            name = self.symbol()
            return self.reg(RUserDef(name, self.take(self.long())))
        if t == "U":
            name = self.symbol()
            obj = self.reg(RUserMarshal(name))
            obj.value = self.read()
            return obj
        if t == "e":
            mod = self.symbol()
            obj = self.read()
            if not hasattr(obj, "ext") or isinstance(obj, RArray):
                raise MarshalError("The save uses a Ruby feature this editor does not support.")
            obj.ext = list(obj.ext) + [mod]
            return obj
        if t == "C":
            name = self.symbol()
            obj = self.read()
            if not hasattr(obj, "klass"):
                raise MarshalError("The save uses a Ruby feature this editor does not support.")
            obj.klass = name
            return obj
        if t in "cmM":
            return self.reg(RClassRef(t, self.take(self.long()).decode("utf-8", "replace")))
        if t == "/":
            raw = self.take(self.long())
            return self.reg(RRegexp(raw, self.byte()))
        raise MarshalError(f"The save has data of a kind this editor does not know (type {t!r}).")


def loads_all(data):
    """Every Marshal.dump in the bytes, in order -> [(value, set of ids of objects linked more than once)].
    The second item is a set of id(obj) for objects that the data points at from more than one place."""
    out = []
    pos = 0
    n = len(data)
    if n < 2:
        raise MarshalError("This save file is empty.")
    while pos < n:
        if data[pos:pos + 2] != b"\x04\x08":
            if not data[pos:].strip(b"\0"):
                break                                            # padding at the end
            raise MarshalError("This is not a RPG Maker XP/VX/VX Ace save (it does not have Ruby's data header).")
        r = _Reader(data, pos + 2)
        try:
            value = r.read()
        except RecursionError:
            raise MarshalError("The save is nested too deeply to read.") from None
        out.append((value, {id(r.objs[i]) for i in r.linked}))
        pos = r.p
    return out


# ================================================================== writing
def _w_long(n):
    if n == 0:
        return b"\0"
    if 0 < n < 123:
        return bytes([n + 5])
    if -124 < n < 0:
        return bytes([(n - 5) & 0xFF])
    buf = bytearray()
    x = n
    for _ in range(4):
        buf.append(x & 0xFF)
        x >>= 8
        if x == 0 and n > 0:
            break
        if x == -1 and n < 0:
            break
    return bytes([len(buf) if n > 0 else (256 - len(buf))]) + bytes(buf)


class _Writer:
    def __init__(self):
        self.out = bytearray(b"\x04\x08")
        self.syms = {}
        self.memo = {}
        self.slots = 0

    def sym(self, name):
        i = self.syms.get(name)
        if i is not None:
            self.out += b";" + _w_long(i)
            return
        self.syms[name] = len(self.syms)
        raw = str(name).encode("utf-8", "surrogateescape")
        self.out += b":" + _w_long(len(raw)) + raw

    def slot(self, obj):
        self.memo[id(obj)] = self.slots
        self.slots += 1

    def link(self, obj):
        i = self.memo.get(id(obj))
        if i is None:
            return False
        self.out += b"@" + _w_long(i)
        return True

    def prefix(self, obj, ivars):
        if ivars:
            self.out += b"I"
        for m in getattr(obj, "ext", ()):
            self.out += b"e"
            self.sym(m)
        if getattr(obj, "klass", None):
            self.out += b"C"
            self.sym(obj.klass)

    def ivars(self, pairs):
        self.out += _w_long(len(pairs))
        for k, v in pairs:
            self.sym(k)
            self.write(v)

    def write(self, v):
        o = self.out
        if v is None:
            o += b"0"
        elif v is True:
            o += b"T"
        elif v is False:
            o += b"F"
        elif isinstance(v, RSym):
            self.sym(v)
        elif isinstance(v, int):
            if -(1 << 30) <= v < (1 << 30):
                o += b"i" + _w_long(v)
            else:
                self.slots += 1
                mag = abs(v)
                raw = mag.to_bytes((mag.bit_length() + 15) // 16 * 2 or 2, "little")
                o += b"l" + (b"+" if v >= 0 else b"-") + _w_long(len(raw) // 2) + raw
        elif isinstance(v, float):
            self.slots += 1
            if v != v:
                s = b"nan"
            elif v == float("inf"):
                s = b"inf"
            elif v == float("-inf"):
                s = b"-inf"
            else:
                s = repr(v).encode("ascii")
                if s.endswith(b".0"):
                    s = s[:-2]
            o += b"f" + _w_long(len(s)) + s
        elif self.link(v):
            return
        elif isinstance(v, RStr):
            self.slot(v)
            self.prefix(v, v.ivars)
            o += b'"' + _w_long(len(v.raw)) + v.raw
            if v.ivars:
                self.ivars(v.ivars)
        elif isinstance(v, RArray):
            self.slot(v)
            self.prefix(v, False)
            o += b"[" + _w_long(len(v))
            for x in v:
                self.write(x)
        elif isinstance(v, RHash):
            self.slot(v)
            self.prefix(v, False)
            o += (b"}" if v.has_default else b"{") + _w_long(len(v.pairs))
            for k, x in v.pairs:
                self.write(k)
                self.write(x)
            if v.has_default:
                self.write(v.default)
        elif isinstance(v, RObject):
            self.slot(v)
            self.prefix(v, False)
            o += b"o"
            self.sym(v.cls)
            self.ivars(v.ivars)
        elif isinstance(v, RStruct):
            self.slot(v)
            self.prefix(v, False)
            o += b"S"
            self.sym(v.cls)
            o += _w_long(len(v.members))
            for k, x in v.members:
                self.sym(k)
                self.write(x)
        elif isinstance(v, RUserDef):
            self.slot(v)
            self.prefix(v, v.ivars)
            o += b"u"
            self.sym(v.cls)
            o += _w_long(len(v.raw)) + v.raw
            if v.ivars:
                self.ivars(v.ivars)
        elif isinstance(v, RUserMarshal):
            self.slot(v)
            self.prefix(v, False)
            o += b"U"
            self.sym(v.cls)
            self.write(v.value)
        elif isinstance(v, RClassRef):
            self.slot(v)
            raw = v.name.encode("utf-8")
            o += v.kind.encode("ascii") + _w_long(len(raw)) + raw
        elif isinstance(v, RRegexp):
            self.slot(v)
            if v.ivars:
                o += b"I"
            o += b"/" + _w_long(len(v.raw)) + v.raw + bytes([v.opts])
            if v.ivars:
                self.ivars(v.ivars)
        else:
            raise MarshalError(f"Cannot write a value of type {type(v).__name__}.")


def dumps(value):
    w = _Writer()
    w.write(value)
    return bytes(w.out)


# ================================================================== to / from plain Python data
_CODECS = {"windows-31j": "cp932", "shift_jis": "shift_jis", "utf-8": "utf-8", "us-ascii": "ascii", "euc-jp": "euc_jp",
           "windows-1252": "cp1252", "iso-8859-1": "latin-1", "gbk": "gbk", "big5": "big5", "euc-kr": "euc_kr"}
_INT_KEY = re.compile(r"^-?\d+$")


def _enc_name(rs):
    for k, v in rs.ivars:
        if k == "encoding" and isinstance(v, RStr):
            return v.raw.decode("ascii", "replace")
    return None


def _children(v):
    if isinstance(v, RArray):
        return list(v)
    if isinstance(v, RHash):
        return [x for kv in v.pairs for x in kv] + ([v.default] if v.has_default else [])
    if isinstance(v, RObject):
        return [x for _, x in v.ivars]
    if isinstance(v, RStruct):
        return [x for _, x in v.members]
    if isinstance(v, RUserMarshal):
        return [v.value]
    if isinstance(v, (RStr, RUserDef)):
        return [x for _, x in v.ivars]
    return []


def scan(values):
    """(ivar_style, codec) for a save: Ruby 1.9+ strings (VX Ace) carry their encoding; Ruby 1.8 strings (XP, VX) are bare
    bytes, read as UTF-8 when they all are, else as Japanese Windows text, else as Western Windows text."""
    ivar_style = False
    bare = []
    seen = set()
    stack = list(values)
    while stack:
        v = stack.pop()
        if id(v) in seen:
            continue
        seen.add(id(v))
        if isinstance(v, RStr):
            if v.ivars:
                ivar_style = True
            else:
                bare.append(v.raw)
        stack.extend(_children(v))
    codec = "utf-8"
    for c in ("utf-8", "cp932", "cp1252"):
        try:
            if all(r.decode(c).encode(c) == r for r in bare):
                codec = c
                break
        except UnicodeError:
            continue
    else:
        codec = "latin-1"
    return ivar_style, codec


class Converter:
    """One conversion of one Marshal.dump to plain data."""

    def __init__(self, linked, ivar_style=True, codec="utf-8"):
        self.linked = linked
        self.seen = {}
        self.next_id = 1
        self.ivar_style = ivar_style
        self.codec = codec

    def _text(self, rs):
        """(text, encoding tag) -- tag None means the file's usual one. text None: keep the bytes."""
        enc = _enc_name(rs)
        e = [x for k, x in rs.ivars if k == "E"]
        if enc:
            codec = _CODECS.get(enc.lower())
            tag = enc
        elif e:
            codec, tag = ("utf-8", None) if e[0] else ("ascii", "US-ASCII")
        elif not self.ivar_style:
            codec, tag = self.codec, None
        else:
            return None, None
        try:
            text = rs.raw.decode(codec)
            if text.encode(codec) == rs.raw:
                return text, tag
        except (UnicodeError, LookupError, TypeError):
            pass
        return None, None

    def convert(self, v):
        if v is None or isinstance(v, (bool, int)):
            return v
        if isinstance(v, RSym):
            return {"@sym": str(v)}
        if isinstance(v, float):
            if v != v:
                return {"@f": "nan"}
            if v in (float("inf"), float("-inf")):
                return {"@f": "inf" if v > 0 else "-inf"}
            return v
        key = id(v)
        shared = key in self.linked
        if shared and key in self.seen:
            return {"@r": self.seen[key]}
        tag = {}
        if shared:
            self.seen[key] = self.next_id
            tag["@c"] = self.next_id
            self.next_id += 1
        extra = {}
        if getattr(v, "klass", None):
            extra["@klass"] = v.klass
        if getattr(v, "ext", None):
            extra["@ext"] = [str(m) for m in v.ext]
        if isinstance(v, RStr):
            text, enc = self._text(v)
            other = [(k, x) for k, x in v.ivars if k not in ("E", "encoding")]
            if text is not None and not other and not extra:
                if enc is None and not shared:
                    return text
                out = dict(tag)
                out["@s"] = text
                if enc:
                    out["@enc"] = enc
                return out
            out = dict(tag)
            out["@bin"] = base64.b64encode(v.raw).decode("ascii")
            out.update(extra)
            if v.ivars:
                out["@iv"] = [[str(k), self.convert(x)] for k, x in v.ivars]
            return out
        if isinstance(v, RArray):
            lst = [self.convert(x) for x in v]
            if tag or extra:
                out = dict(tag)
                out["@a"] = lst
                out.update(extra)
                return out
            return lst
        if isinstance(v, RHash):
            out = dict(tag)
            keys = [k for k, _ in v.pairs]
            if all(isinstance(k, int) and not isinstance(k, bool) and abs(k) < (1 << 30) for k in keys):
                for k, x in v.pairs:
                    out[str(k)] = self.convert(x)
            elif keys and all(isinstance(k, RSym) for k in keys):
                out["@sk"] = True
                for k, x in v.pairs:
                    out[str(k)] = self.convert(x)
            else:
                out["@h"] = [[self.convert(k), self.convert(x)] for k, x in v.pairs]
            if v.has_default:
                out["@d"] = self.convert(v.default)
            out.update(extra)
            return out
        if isinstance(v, RObject):
            out = dict(tag)
            out["@"] = str(v.cls)
            for k, x in v.ivars:
                name = str(k)
                out["_" + name[1:] if name.startswith("@") else "@iv:" + name] = self.convert(x)
            out.update(extra)
            return out
        if isinstance(v, RStruct):
            out = dict(tag)
            out["@struct"] = str(v.cls)
            out["@m"] = {str(k): self.convert(x) for k, x in v.members}
            out.update(extra)
            return out
        if isinstance(v, RUserDef):
            out = dict(tag)
            out["@u"] = str(v.cls)
            out["@b64"] = base64.b64encode(v.raw).decode("ascii")
            if v.ivars:
                out["@iv"] = [[str(k), self.convert(x)] for k, x in v.ivars]
            out.update(extra)
            return out
        if isinstance(v, RUserMarshal):
            out = dict(tag)
            out["@U"] = str(v.cls)
            out["@v"] = self.convert(v.value)
            out.update(extra)
            return out
        if isinstance(v, RClassRef):
            return {"@cls": v.name, "@k": v.kind}
        if isinstance(v, RRegexp):
            return {"@re": base64.b64encode(v.raw).decode("ascii"), "@opts": v.opts}
        raise MarshalError("Cannot convert this value.")


class Builder:
    """The reverse of Converter."""

    def __init__(self, codec=None, ivar_style=True):
        self.refs = {}
        self.ivar_style = ivar_style            # Ruby 1.9+ strings carry E=true; Ruby 1.8 (XP, VX) strings are bare bytes
        self.codec = codec or "utf-8"

    def string(self, text, enc=None):
        if enc and self.ivar_style:
            if enc == "US-ASCII":
                return RStr(text.encode("ascii", "replace"), [(RSym("E"), False)])
            codec = _CODECS.get(enc.lower(), "utf-8")
            return RStr(text.encode(codec, "replace"), [(RSym("encoding"), RStr(enc.encode("ascii"), []))])
        if self.ivar_style:
            return RStr(text.encode("utf-8"), [(RSym("E"), True)])
        try:
            return RStr(text.encode(self.codec))
        except UnicodeError:
            raise MarshalError("A text in this save has a character the game's own text format cannot hold: "
                               f"{text[:30]!r}.") from None

    def _share(self, d, obj):
        cid = d.get("@c")
        if cid is not None:
            self.refs[cid] = obj
        return obj

    def build(self, j):
        if j is None or isinstance(j, (bool, int, float)):
            return j
        if isinstance(j, str):
            return self.string(j)
        if isinstance(j, list):
            return RArray(self.build(x) for x in j)
        if not isinstance(j, dict):
            raise MarshalError("Cannot turn this value back into save data.")
        if "@r" in j:
            if j["@r"] not in self.refs:
                raise MarshalError("The save refers to an object that is missing.")
            return self.refs[j["@r"]]
        if "@sym" in j:
            return RSym(j["@sym"])
        if "@f" in j:
            return float(j["@f"])
        if "@cls" in j:
            return RClassRef(j.get("@k", "c"), j["@cls"])
        if "@re" in j:
            return RRegexp(base64.b64decode(j["@re"]), int(j.get("@opts", 0)))
        extras = {"klass": j.get("@klass"), "ext": [RSym(m) for m in j.get("@ext", [])]}

        def dress(obj):
            if extras["klass"]:
                obj.klass = RSym(extras["klass"])
            if extras["ext"]:
                obj.ext = list(extras["ext"])
            return self._share(j, obj)

        if "@s" in j:
            return dress(self.string(j["@s"], j.get("@enc")))
        if "@bin" in j:
            s = RStr(base64.b64decode(j["@bin"]))
            s.ivars = [(RSym(k), self.build(x)) for k, x in j.get("@iv", [])]
            return dress(s)
        if "@a" in j:
            arr = dress(RArray())
            arr.extend(self.build(x) for x in j["@a"])
            return arr
        if "@u" in j:
            u = dress(RUserDef(RSym(j["@u"]), base64.b64decode(j.get("@b64", ""))))
            u.ivars = [(RSym(k), self.build(x)) for k, x in j.get("@iv", [])]
            return u
        if "@U" in j:
            u = dress(RUserMarshal(RSym(j["@U"])))
            u.value = self.build(j.get("@v"))
            return u
        if "@struct" in j:
            s = dress(RStruct(RSym(j["@struct"])))
            s.members = [(RSym(k), self.build(x)) for k, x in j.get("@m", {}).items()]
            return s
        if "@" in j:
            o = dress(RObject(RSym(j["@"])))
            for k, x in j.items():
                if k.startswith("_"):
                    o.ivars.append((RSym("@" + k[1:]), self.build(x)))
                elif k.startswith("@iv:"):
                    o.ivars.append((RSym(k[4:]), self.build(x)))
            return o
        h = dress(RHash())
        if "@d" in j:
            h.has_default = True
            h.default = self.build(j["@d"])
        if "@h" in j:
            h.pairs = [(self.build(k), self.build(x)) for k, x in j["@h"]]
        elif j.get("@sk"):
            h.pairs = [(RSym(k), self.build(x)) for k, x in j.items() if not k.startswith("@")]
        else:
            for k, x in j.items():
                if k.startswith("@"):
                    continue
                if not _INT_KEY.match(k):
                    raise MarshalError(f"A table in this save has an entry named {k!r}, which is not a number.")
                h.pairs.append((int(k), self.build(x)))
        return h
