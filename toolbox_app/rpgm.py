"""RPG Maker MV / MZ save files: reading, writing and the handful of values people usually want to change.

No window code here. What the files are:
  MV   .rpgsave    the game's JSON, compressed with LZString and written as base64 text
  MZ   .rmmzsave   the game's JSON, compressed with zlib (pako) and written as base64 text
The JSON is the game's own object dump (JsonEx): objects can carry "@" (class name), "@c" (an id) and "@r"
(a reference to the object with that id), arrays can be wrapped as {"@c": id, "@a": [...]}. Everything here
leaves those markers alone, so a save that is read and written again is the same save.

Older RPG Maker versions (XP, VX, VX Ace: .rxdata / .rvdata / .rvdata2) use Ruby's binary format and are
not supported; load_file() says so instead of failing in a confusing way.
"""
import base64
import binascii
import json
import re
import zlib
from pathlib import Path

PARAM_NAMES = ["Max HP", "Max MP", "Attack", "Defense", "M. Attack", "M. Defense", "Agility", "Luck"]
FORMAT_LABELS = {"mv": "RPG Maker MV (.rpgsave)", "mz": "RPG Maker MZ (.rmmzsave)",
                 "mzbin": "RPG Maker MZ (.rmmzsave)", "json": "plain JSON"}
SAVE_EXTENSIONS = (".rpgsave", ".rmmzsave", ".json")
MAX_FILE_BYTES = 200 * 1024 * 1024


class SaveError(Exception):
    """A problem with a readable message."""


# ================================================================== LZString (compressToBase64 / decompressFromBase64)
_B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="
_B64_REV = {ch: i for i, ch in enumerate(_B64)}


def _units(text):
    """The text as UTF-16 code units (one 1-character string each), the way JavaScript sees it."""
    raw = text.encode("utf-16-le", "surrogatepass")
    return [chr(raw[i] | (raw[i + 1] << 8)) for i in range(0, len(raw), 2)]


def _from_units(units):
    raw = b"".join((ord(u)).to_bytes(2, "little") for u in units)
    return raw.decode("utf-16-le", "surrogatepass")


def lz_compress_to_base64(text):
    """LZString.compressToBase64"""
    if text is None:
        return ""
    bits_per_char = 6
    dictionary, to_create = {}, set()
    w = ""
    enlarge_in, dict_size, num_bits = 2, 3, 2
    out = []
    val, pos = 0, 0

    def put(value, nbits):
        nonlocal val, pos
        for _ in range(nbits):
            val = (val << 1) | (value & 1)
            if pos == bits_per_char - 1:
                pos = 0
                out.append(_B64[val])
                val = 0
            else:
                pos += 1
            value >>= 1

    def put_raw(bit_value, nbits):
        """Write `bit_value` (0 or 1) `nbits` times (the header of a new character)."""
        nonlocal val, pos
        for _ in range(nbits):
            val = (val << 1) | bit_value
            if pos == bits_per_char - 1:
                pos = 0
                out.append(_B64[val])
                val = 0
            else:
                pos += 1

    def emit_word(word):
        nonlocal enlarge_in, num_bits
        if word in to_create:
            code = ord(word[0])
            if code < 256:
                put_raw(0, num_bits)
                put(code, 8)
            else:
                put_raw(1, 1)
                put_raw(0, num_bits - 1)
                put(code, 16)
            enlarge_in -= 1
            if enlarge_in == 0:
                enlarge_in = 1 << num_bits
                num_bits += 1
            to_create.discard(word)
        else:
            put(dictionary[word], num_bits)
        enlarge_in -= 1
        if enlarge_in == 0:
            enlarge_in = 1 << num_bits
            num_bits += 1

    for c in _units(text):
        if c not in dictionary:
            dictionary[c] = dict_size
            dict_size += 1
            to_create.add(c)
        wc = w + c
        if wc in dictionary:
            w = wc
        else:
            emit_word(w)
            dictionary[wc] = dict_size
            dict_size += 1
            w = c
    if w != "":
        emit_word(w)
    put(2, num_bits)                                   # end of stream
    while True:                                        # flush the last character
        val <<= 1
        if pos == bits_per_char - 1:
            out.append(_B64[val])
            break
        pos += 1
    res = "".join(out)
    return res + "=" * ((4 - len(res) % 4) % 4)


def lz_decompress_from_base64(text):
    """LZString.decompressFromBase64 (None when the text isn't LZString data)."""
    if text is None:
        return ""
    if text == "":
        return None
    text = text.replace(" ", "+")
    length = len(text)
    reset = 32

    def get(index):
        return _B64_REV.get(text[index], 0) if index < length else 0

    dictionary = {0: "\0", 1: "\0", 2: "\0"}
    enlarge_in, dict_size, num_bits = 4, 4, 3
    result = []
    data_val, data_pos, data_index = get(0), reset, 1

    def read(nbits):
        nonlocal data_val, data_pos, data_index
        bits, power = 0, 1
        for _ in range(nbits):
            resb = data_val & data_pos
            data_pos >>= 1
            if data_pos == 0:
                data_pos = reset
                data_val = get(data_index)
                data_index += 1
            if resb > 0:
                bits |= power
            power <<= 1
        return bits

    first = read(2)
    if first == 0:
        c = chr(read(8))
    elif first == 1:
        c = chr(read(16))
    else:
        return ""
    dictionary[3] = c
    w = c
    result.append(c)
    while True:
        if data_index > length:
            return ""
        code = read(num_bits)
        if code == 0:
            dictionary[dict_size] = chr(read(8))
            dict_size += 1
            code = dict_size - 1
            enlarge_in -= 1
        elif code == 1:
            dictionary[dict_size] = chr(read(16))
            dict_size += 1
            code = dict_size - 1
            enlarge_in -= 1
        elif code == 2:
            return _from_units("".join(result))
        if enlarge_in == 0:
            enlarge_in = 1 << num_bits
            num_bits += 1
        if code in dictionary:
            entry = dictionary[code]
        elif code == dict_size:
            entry = w + w[0]
        else:
            return None
        result.append(entry)
        dictionary[dict_size] = w + entry[0]
        dict_size += 1
        enlarge_in -= 1
        w = entry
        if enlarge_in == 0:
            enlarge_in = 1 << num_bits
            num_bits += 1


# ================================================================== reading and writing a save
def _dump(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def decode_save(raw):
    """The bytes (or text) of a save file -> (data, format). Raises SaveError."""
    if isinstance(raw, bytes):
        if raw[:2] == b"\x04\x08":
            raise SaveError("This is an older RPG Maker save (XP, VX or VX Ace). Only RPG Maker MV and MZ "
                            "saves (.rpgsave, .rmmzsave) can be edited here.")
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise SaveError("This doesn't look like an RPG Maker MV/MZ save file.") from None
    else:
        text = raw
    if text[:1] == "x" and text[1:2] in ("\x01", "\x5e", "\x9c", "\xda"):
        # MZ on a PC: the zlib stream written as a "binary string" (every byte 0-255 saved as one UTF-8 character)
        try:
            return json.loads(zlib.decompress(text.encode("latin-1")).decode("utf-8")), "mzbin"
        except (UnicodeEncodeError, zlib.error, ValueError, UnicodeDecodeError):
            pass
    text = text.strip()
    if not text:
        raise SaveError("This save file is empty.")
    if text[0] in "{[":
        try:
            return json.loads(text), "json"
        except ValueError:
            raise SaveError("This file looks like JSON but is damaged.") from None
    squeezed = re.sub(r"\s+", "", text)
    try:                                                       # MZ: base64 of a zlib stream
        blob = base64.b64decode(squeezed, validate=True)
        if blob[:1] == b"\x78":
            return json.loads(zlib.decompress(blob).decode("utf-8")), "mz"
    except (binascii.Error, zlib.error, ValueError, UnicodeDecodeError):
        pass
    try:                                                       # MV: LZString
        plain = lz_decompress_from_base64(squeezed)
        if plain:
            return json.loads(plain), "mv"
    except (ValueError, IndexError, KeyError, OverflowError):
        pass
    raise SaveError("This isn't an RPG Maker MV/MZ save file, or it is damaged.")


def encode_save(data, fmt):
    """data -> the text to write to the file, in the format it was read in."""
    text = _dump(data)
    if fmt == "mz":
        return base64.b64encode(zlib.compress(text.encode("utf-8"), 1)).decode("ascii")
    if fmt == "mzbin":                                         # one character per byte, as MZ writes it on a PC
        return zlib.compress(text.encode("utf-8"), 1).decode("latin-1")
    if fmt == "mv":
        return lz_compress_to_base64(text)
    return text


def load_file(path):
    path = Path(path)
    try:
        size = path.stat().st_size
        if size > MAX_FILE_BYTES:
            raise SaveError("That file is far too big to be a save file.")
        raw = path.read_bytes()
    except OSError as e:
        raise SaveError(f"The file could not be read ({e.strerror or e.__class__.__name__}).") from e
    if path.suffix.lower() in (".rxdata", ".rvdata", ".rvdata2"):
        raise SaveError("This is an older RPG Maker save (XP, VX or VX Ace). Only RPG Maker MV and MZ "
                        "saves (.rpgsave, .rmmzsave) can be edited here.")
    return decode_save(raw)


def save_file(path, data, fmt, backup=True):
    """Write the save. The first time, the original is kept next to it as '<name>.bak'. Returns the backup path
    (or None)."""
    path = Path(path)
    text = encode_save(data, fmt)
    kept = None
    try:
        if backup and path.exists():
            kept = path.with_name(path.name + ".bak")
            if not kept.exists():                # never overwrite the very first original
                kept.write_bytes(path.read_bytes())
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(text.encode("utf-8"))      # bytes: no newline changes on Windows
        tmp.replace(path)
    except OSError as e:
        raise SaveError(f"The file could not be saved ({e.strerror or e.__class__.__name__}).") from e
    return kept


# ================================================================== handles on the game's objects
def as_list(node):
    """The real list inside a node that is either a plain list or {"@c": id, "@a": [...]}. None when it isn't."""
    if isinstance(node, list):
        return node
    if isinstance(node, dict) and isinstance(node.get("@a"), list):
        return node["@a"]
    return None


def _obj(data, key):
    node = data.get(key) if isinstance(data, dict) else None
    return node if isinstance(node, dict) else {}


def party(data):
    return _obj(data, "party")


def get_number(node, key, default=0):
    value = node.get(key, default) if isinstance(node, dict) else default
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else default


def inventory(data, kind):
    """[(id, count)] sorted by id; kind is 'items', 'weapons' or 'armors'."""
    box = party(data).get("_" + kind)
    out = []
    if isinstance(box, dict):
        for key, value in box.items():
            if key.isdigit() and isinstance(value, (int, float)) and not isinstance(value, bool):
                out.append((int(key), int(value)))
    return sorted(out)


def set_inventory(data, kind, item_id, count):
    """Set how many of one item/weapon/armor the party carries (0 or less removes it, like the game does)."""
    p = data.get("party")
    if not isinstance(p, dict):
        raise SaveError("This save has no party in it.")
    box = p.get("_" + kind)
    if not isinstance(box, dict):
        box = p["_" + kind] = {}
    key = str(int(item_id))
    if int(count) <= 0:
        box.pop(key, None)
    else:
        box[key] = int(count)


def actors(data):
    """[(actor id, actor dict)] for every actor that exists in the save."""
    lst = as_list(_obj(data, "actors").get("_data"))
    out = []
    for i, a in enumerate(lst or []):
        if isinstance(a, dict) and "_name" in a:
            out.append((i, a))
    return out


def actor_exp(actor):
    """(exp value, key in the _exp table) of the actor's current class."""
    table = actor.get("_exp")
    if not isinstance(table, dict):
        return 0, None
    key = str(actor.get("_classId", ""))
    if key not in table:
        digits = [k for k in table if k.isdigit()]
        key = digits[0] if digits else None
    return (table.get(key, 0) if key else 0), key


def set_actor_exp(actor, value):
    table = actor.get("_exp")
    if not isinstance(table, dict):
        table = actor["_exp"] = {}
    _, key = actor_exp(actor)
    table[key or str(actor.get("_classId", 1))] = int(value)


def param_plus(actor):
    """The 8 permanent stat bonuses (Max HP, Max MP, Attack, Defense, M. Attack, M. Defense, Agility, Luck)."""
    lst = as_list(actor.get("_paramPlus"))
    values = list(lst or [])
    values += [0] * (8 - len(values))
    return [v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0 for v in values[:8]]


def set_param_plus(actor, index, value):
    lst = as_list(actor.get("_paramPlus"))
    if lst is None:
        lst = actor["_paramPlus"] = [0] * 8
    while len(lst) < 8:
        lst.append(0)
    lst[index] = int(value)


def flags(data, key):
    """The list behind data['switches'] / data['variables'] (the position is the id; index 0 is unused)."""
    lst = as_list(_obj(data, key).get("_data"))
    return lst if lst is not None else []


def set_flag(data, key, flag_id, value):
    holder = data.get(key)
    if not isinstance(holder, dict):
        raise SaveError(f"This save has no {key} in it.")
    lst = as_list(holder.get("_data"))
    if lst is None:
        lst = holder["_data"] = []
    while len(lst) <= flag_id:
        lst.append(None)
    lst[flag_id] = value


def parse_value(text, like=None):
    """What the person typed -> a value for a switch/variable/tree entry. Numbers become numbers, true/false and null
    work, anything else stays text. `like` is the old value: a text stays text even when it looks like a number."""
    s = str(text).strip()
    if isinstance(like, str):
        return str(text)
    low = s.lower()
    if low in ("true", "on", "yes"):
        return True
    if low in ("false", "off", "no"):
        return False
    if low in ("null", "none", ""):
        return None
    try:
        return int(s)
    except ValueError:
        pass
    try:
        value = float(s)
        if value == value and abs(value) != float("inf"):
            return value
    except ValueError:
        pass
    if s[:1] in "[{\"":
        try:
            return json.loads(s)
        except ValueError:
            pass
    return str(text)


# ================================================================== names from the game's data folder (optional)
def find_data_dir(save_path):
    """The game's 'data' folder next to a save file (MV: www/data, MZ: data), or None."""
    p = Path(save_path).resolve().parent
    for base in (p.parent, p, p.parent.parent):
        for sub in ("data", "www/data"):
            if (base / sub / "System.json").is_file():
                return base / sub
    return None


def _names(path, key="name"):
    try:
        arr = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    if not isinstance(arr, list):
        return {}
    return {i: str(e.get(key) or "") for i, e in enumerate(arr) if isinstance(e, dict)}


def load_names(data_dir):
    """{'items': {id: name}, 'weapons': ..., 'armors': ..., 'actors': ..., 'switches': ..., 'variables': ...}"""
    d = Path(data_dir)
    out = {"items": _names(d / "Items.json"), "weapons": _names(d / "Weapons.json"),
           "armors": _names(d / "Armors.json"), "actors": _names(d / "Actors.json"),
           "switches": {}, "variables": {}}
    try:
        system = json.loads((d / "System.json").read_text(encoding="utf-8-sig"))
        for key in ("switches", "variables"):
            out[key] = {i: str(n) for i, n in enumerate(system.get(key) or []) if n}
    except (OSError, ValueError, AttributeError):
        pass
    return out


# ================================================================== the whole tree (for the 'All data' tab)
def children(node):
    """[(label, key, child)] of a dict or list, in file order (the markers like @c are shown too)."""
    if isinstance(node, dict):
        return [(str(k), k, v) for k, v in node.items()]
    if isinstance(node, list):
        return [(str(i), i, v) for i, v in enumerate(node)]
    return []


def is_container(node):
    return isinstance(node, (dict, list))


def summary(node):
    """A short text for a value in the tree."""
    if isinstance(node, dict):
        cls = node.get("@")
        return f"{{{len(node)}}}" + (f"  {cls}" if isinstance(cls, str) else "")
    if isinstance(node, list):
        return f"[{len(node)}]"
    if node is None:
        return "null"
    if isinstance(node, bool):
        return "true" if node else "false"
    if isinstance(node, str):
        return node if len(node) <= 200 else node[:197] + "..."
    return str(node)


def search(node, needle, path=(), limit=500):
    """Paths (tuples of keys) of every entry whose key or value contains `needle` (case-insensitive)."""
    needle = needle.lower()
    found = []
    stack = [(path, node)]
    while stack and len(found) < limit:
        p, n = stack.pop()
        items = children(n)
        for label, key, child in reversed(items):
            cp = p + (key,)
            if needle in label.lower() or (not is_container(child) and needle in summary(child).lower()):
                found.append(cp)
            if is_container(child):
                stack.append((cp, child))
    found.sort(key=lambda t: [str(x).zfill(8) if isinstance(x, int) else str(x) for x in t])
    return found[:limit]


def get_path(node, path):
    for key in path:
        node = node[key]
    return node


def set_path(root, path, value):
    parent = get_path(root, path[:-1])
    parent[path[-1]] = value


def delete_path(root, path):
    parent = get_path(root, path[:-1])
    if isinstance(parent, list):
        del parent[path[-1]]
    else:
        parent.pop(path[-1], None)
