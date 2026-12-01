"""RPG Maker 2000 / 2003 save files (Save01.lsd ... "LcfSaveData"), read and written without changing anything that is not edited.

No window code. The layout follows the EasyRPG project's description of the format (liblcf):
  file     = a text "LcfSaveData" (its length first), then chunks, then 0
  chunk    = tag, length, data    (tag and length are "BER" numbers: 7 bits per byte, high bit = more follows)
  struct   = chunks ending with a 0 tag; an array of structs = count, then (number, struct) for each
Only what people edit is understood: gold, steps, the items the party carries, the switches and variables, and each hero's
name, level, experience, HP/SP and stat bonuses. Everything else is kept as the bytes it was.

`to_view(raw)` gives the same shape the MV/MZ save editor works on (party / actors / switches / variables); `apply_view(raw,
view)` returns the file bytes with the view's values written back.
"""
import struct

from toolbox_app.rubymarshal import MarshalError

MAGIC = b"LcfSaveData"
CODECS = ("cp932", "cp1252")

T_SYSTEM, T_ACTORS, T_INVENTORY = 0x65, 0x6C, 0x6D
SYS_SWITCH_COUNT, SYS_SWITCHES, SYS_VAR_COUNT, SYS_VARS = 0x1F, 0x20, 0x21, 0x22
INV_ITEM_COUNT, INV_IDS, INV_COUNTS, INV_USAGE, INV_GOLD, INV_STEPS = 0x0B, 0x0C, 0x0D, 0x0E, 0x15, 0x2A
# actor chunk -> (view key, default shown when the chunk is not in the file)
A_NAME, A_TITLE, A_LEVEL, A_EXP = 0x01, 0x02, 0x1F, 0x20
A_STATS = ((0x21, -1), (0x22, -1), (0x29, 0), (0x2A, 0), (0x2B, 0), (0x2C, 0))       # HP, SP, attack, defense, spirit, agility
A_CUR_HP, A_CUR_SP = 0x47, 0x48
PARAM_LABELS = ["Max HP bonus", "Max SP bonus", "Attack bonus", "Defense bonus", "Spirit bonus", "Agility bonus"]


def read_ber(b, p):
    n = 0
    while True:
        if p >= len(b):
            raise MarshalError("The save ends in the middle of its data.")
        c = b[p]
        p += 1
        n = (n << 7) | (c & 0x7F)
        if not c & 0x80:
            return n, p


def ber(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


class Chunks:
    """A list of (tag, data) in file order, whether the 0 end tag was there, and any bytes after it."""

    def __init__(self, items=None, ended=True, tail=b""):
        self.items = items or []
        self.ended = ended
        self.tail = tail

    def get(self, tag):
        for t, d in self.items:
            if t == tag:
                return d
        return None

    def set(self, tag, data):
        for i, (t, _) in enumerate(self.items):
            if t == tag:
                self.items[i] = (tag, data)
                return
        at = len(self.items)
        for i, (t, _) in enumerate(self.items):
            if t > tag:
                at = i
                break
        self.items.insert(at, (tag, data))

    def build(self):
        out = bytearray()
        for t, d in self.items:
            out += ber(t) + ber(len(d)) + d
        if self.ended:
            out += b"\0"
        return bytes(out) + self.tail


def parse_chunks(b, p=0):
    """Chunks from b[p:], and the position after them. Stops at the 0 tag or the end of the data."""
    items = []
    while p < len(b):
        tag, p = read_ber(b, p)
        if tag == 0:
            return Chunks(items, True), p
        n, p = read_ber(b, p)
        if p + n > len(b):
            raise MarshalError("The save ends in the middle of its data.")
        items.append((tag, bytes(b[p:p + n])))
        p += n
    return Chunks(items, False), p


def parse_struct(data):
    ch, p = parse_chunks(data)
    ch.tail = bytes(data[p:])
    return ch


def parse_array(data):
    """{id: Chunks} in order, from the data of an Array<struct> chunk."""
    count, p = read_ber(data, 0)
    out = []
    for _ in range(count):
        ident, p = read_ber(data, p)
        ch, p = parse_chunks(data, p)
        out.append((ident, ch))
    return out, bytes(data[p:])


def build_array(entries, tail=b""):
    out = bytearray(ber(len(entries)))
    for ident, ch in entries:
        out += ber(ident) + ch.build()
    return bytes(out) + tail


def parse_file(raw):
    """(top-level Chunks) of a whole file. Raises MarshalError for something that is not a RPG Maker 2000/2003 save."""
    n, p = read_ber(raw, 0)
    if raw[p:p + n] != MAGIC:
        raise MarshalError("This is not a RPG Maker 2000/2003 save file.")
    p += n
    ch, q = parse_chunks(raw, p)
    ch.tail = bytes(raw[q:])
    return ch


def build_file(top):
    return ber(len(MAGIC)) + MAGIC + top.build()


def looks_like_lsd(raw):
    return len(raw) > 12 and raw[0] == len(MAGIC) and raw[1:1 + len(MAGIC)] == MAGIC


# ------------------------------------------------------------------ text and numbers
def decode_text(b):
    for codec in CODECS:
        try:
            s = b.decode(codec)
            if s.encode(codec) == b:
                return s, codec
        except UnicodeError:
            continue
    return b.decode("latin-1"), "latin-1"


def encode_text(s, codec):
    for c in (codec, "cp932", "cp1252"):
        try:
            return s.encode(c)
        except UnicodeError:
            continue
    raise MarshalError(f"The character in {s[:20]!r} cannot be stored in a RPG Maker 2000/2003 save.")


def _int32(d, default=0):
    return struct.unpack("<i", d[:4].ljust(4, b"\0"))[0] if d else default


def _pack32(n):
    return struct.pack("<i", max(-(1 << 31), min((1 << 31) - 1, int(n))))


# ------------------------------------------------------------------ the view
def to_view(raw):
    top = parse_file(raw)
    view = {"@rgss": "lsd"}
    inv = parse_struct(top.get(T_INVENTORY) or b"\0")
    ids = inv.get(INV_IDS) or b""
    counts = inv.get(INV_COUNTS) or b""
    items = {}
    for i in range(min(len(ids) // 2, len(counts))):
        items[str(struct.unpack_from("<h", ids, 2 * i)[0])] = counts[i]
    view["party"] = {"@": "Game_Party", "_gold": _int32(inv.get(INV_GOLD)), "_steps": _int32(inv.get(INV_STEPS)),
                     "_items": items, "_weapons": {}, "_armors": {}}
    system = parse_struct(top.get(T_SYSTEM) or b"\0")
    sw = system.get(SYS_SWITCHES) or b""
    va = system.get(SYS_VARS) or b""
    view["switches"] = {"@": "Game_Switches", "_data": [None] + [bool(x) for x in sw]}
    view["variables"] = {"@": "Game_Variables", "_data": [None] + [struct.unpack_from("<i", va, 4 * i)[0]
                                                                  for i in range(len(va) // 4)]}
    entries, _ = parse_array(top.get(T_ACTORS) or b"\0")
    actors = []
    for ident, ch in entries:
        while len(actors) <= ident:
            actors.append(None)
        name, codec = decode_text(ch.get(A_NAME) or b"")
        title, _ = decode_text(ch.get(A_TITLE) or b"")
        lv = ch.get(A_LEVEL)
        xp = ch.get(A_EXP)
        stats = [(_int32(ch.get(tag), dflt)) for tag, dflt in A_STATS]
        actors[ident] = {"@": "Game_Actor", "_name": name, "_nickname": title,
                         "_level": _int32(lv, -1), "_exp": _int32(xp, -1),
                         "_hp": _int32(ch.get(A_CUR_HP), -1), "_mp": _int32(ch.get(A_CUR_SP), -1),
                         "_paramPlus": stats}
    view["actors"] = {"@": "Game_Actors", "_data": actors}
    return view


def put(ch, tag, data):
    """Write a chunk only when it differs (an unchanged file stays byte for byte the same)."""
    old = ch.get(tag)
    if old == data or (old is None and data in (b"", b"\0")):
        return
    ch.set(tag, data)


def _vector_bytes(values, size, signed=True):
    fmt = {1: "B", 2: "h", 4: "i"}[size]
    return b"".join(struct.pack("<" + fmt, v) for v in values)


def apply_view(raw, view):
    """The file bytes with the view's gold, steps, items, switches, variables and heroes written in."""
    top = parse_file(raw)
    party = view.get("party") or {}
    inv = parse_struct(top.get(T_INVENTORY) or b"\0")
    gold, steps = int(party.get("_gold", 0) or 0), int(party.get("_steps", 0) or 0)
    if inv.get(INV_GOLD) is not None or gold:
        inv.set(INV_GOLD, _pack32(max(0, gold)))
    if inv.get(INV_STEPS) is not None or steps:
        inv.set(INV_STEPS, _pack32(max(0, steps)))
    old_ids = inv.get(INV_IDS) or b""
    old_use = inv.get(INV_USAGE) or b""
    usage = {struct.unpack_from("<h", old_ids, 2 * i)[0]: old_use[i] for i in range(min(len(old_ids) // 2, len(old_use)))}
    held = {}
    for k, v in (party.get("_items") or {}).items():
        try:
            n = max(0, min(99, int(v)))
            if n:
                held[int(k)] = n
        except (TypeError, ValueError):
            continue
    original = [struct.unpack_from("<h", old_ids, 2 * i)[0] for i in range(len(old_ids) // 2)]
    order = [i for i in original if i in held] + sorted(i for i in held if i not in original)
    put(inv, INV_ITEM_COUNT, ber(len(order)))
    put(inv, INV_IDS, _vector_bytes(order, 2))
    put(inv, INV_COUNTS, _vector_bytes([held[i] for i in order], 1))
    put(inv, INV_USAGE, _vector_bytes([usage.get(i, 0) for i in order], 1))
    top.set(T_INVENTORY, inv.build())

    system = parse_struct(top.get(T_SYSTEM) or b"\0")
    sw = [bool(x) for x in ((view.get("switches") or {}).get("_data") or [None])[1:]]
    va = [int(x or 0) for x in ((view.get("variables") or {}).get("_data") or [None])[1:]]
    put(system, SYS_SWITCH_COUNT, ber(len(sw)))
    put(system, SYS_SWITCHES, bytes(1 if x else 0 for x in sw))
    put(system, SYS_VAR_COUNT, ber(len(va)))
    put(system, SYS_VARS, _vector_bytes(va, 4))
    top.set(T_SYSTEM, system.build())

    entries, tail = parse_array(top.get(T_ACTORS) or b"\0")
    data = (view.get("actors") or {}).get("_data") or []
    for ident, ch in entries:
        a = data[ident] if ident < len(data) else None
        if not isinstance(a, dict):
            continue
        for tag, key in ((A_NAME, "_name"), (A_TITLE, "_nickname")):
            old = ch.get(tag)
            old_text, codec = decode_text(old or b"")
            new = str(a.get(key, old_text))
            if new != old_text:
                ch.set(tag, encode_text(new, codec if old else "cp932"))
        for tag, key, dflt in ((A_LEVEL, "_level", -1), (A_EXP, "_exp", -1), (A_CUR_HP, "_hp", -1), (A_CUR_SP, "_mp", -1)):
            v = int(a.get(key, dflt) or 0) if isinstance(a.get(key, dflt), (int, float)) else dflt
            if ch.get(tag) is not None or v != dflt:
                ch.set(tag, _pack32(v))
        plus = list(a.get("_paramPlus") or [])
        for (tag, dflt), v in zip(A_STATS, plus + [dflt for _, dflt in A_STATS[len(plus):]]):
            v = int(v or 0)
            if ch.get(tag) is not None or v != dflt:
                ch.set(tag, _pack32(v))
    top.set(T_ACTORS, build_array(entries, tail))
    return build_file(top)


# ------------------------------------------------------------------ for the tests: a small save made from scratch
def make_sample(gold=500, items=((1, 3), (7, 99)), switches=(True, False, True), variables=(5, -2, 100000),
                actors=((1, "Alex", 5, 400),)):
    sys_ch = Chunks([(SYS_SWITCH_COUNT, ber(len(switches))), (SYS_SWITCHES, bytes(1 if x else 0 for x in switches)),
                     (SYS_VAR_COUNT, ber(len(variables))), (SYS_VARS, _vector_bytes(variables, 4))])
    inv = Chunks([(INV_ITEM_COUNT, ber(len(items))), (INV_IDS, _vector_bytes([i for i, _ in items], 2)),
                  (INV_COUNTS, _vector_bytes([c for _, c in items], 1)), (INV_USAGE, _vector_bytes([0] * len(items), 1)),
                  (INV_GOLD, _pack32(gold)), (INV_STEPS, _pack32(1234))])
    arr = []
    for ident, name, lv, xp in actors:
        arr.append((ident, Chunks([(A_NAME, name.encode("cp932")), (A_LEVEL, _pack32(lv)), (A_EXP, _pack32(xp)),
                                   (0x29, _pack32(2)), (A_CUR_HP, _pack32(80)), (A_CUR_SP, _pack32(20))])))
    top = Chunks([(0x64, Chunks([(0x0B, b"Alex")]).build()), (T_SYSTEM, sys_ch.build()), (T_ACTORS, build_array(arr)),
                  (T_INVENTORY, inv.build())])
    return build_file(top)
