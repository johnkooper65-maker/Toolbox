"""RPG Maker MV / MZ save files: reading, writing and the handful of values people usually want to change.

No window code here. What the files are:
  MV   .rpgsave    the game's JSON, compressed with LZString and written as base64 text
  MZ   .rmmzsave   the game's JSON, compressed with zlib (pako) and written as base64 text
The JSON is the game's own object dump (JsonEx): objects can carry "@" (class name), "@c" (an id) and "@r"
(a reference to the object with that id), arrays can be wrapped as {"@c": id, "@a": [...]}. Everything here
leaves those markers alone, so a save that is read and written again is the same save.

  XP / VX / VX Ace   .rxdata / .rvdata / .rvdata2   Ruby's Marshal format (see rubymarshal.py): turned into the same kind of
                     data as MV's, with an object's @gold as "_gold", and written back the way it was read
  2000 / 2003       .lsd                              the LCF format (see lcf.py): gold, steps, items, switches, variables
                     and the heroes' main values
"""
import base64
import binascii
import json
import re
import zlib
from struct import error as struct_error
from pathlib import Path

from toolbox_app import lcf
from toolbox_app import rubymarshal as rm

PARAM_NAMES = ["Max HP", "Max MP", "Attack", "Defense", "M. Attack", "M. Defense", "Agility", "Luck"]
FORMAT_LABELS = {"mv": "RPG Maker MV (.rpgsave)", "mz": "RPG Maker MZ (.rmmzsave)",
                 "mzbin": "RPG Maker MZ (.rmmzsave)", "json": "plain JSON",
                 "xp": "RPG Maker XP (.rxdata)", "vx": "RPG Maker VX (.rvdata)", "vxa": "RPG Maker VX Ace (.rvdata2)",
                 "lsd": "RPG Maker 2000/2003 (.lsd)"}
LEGACY_EXT = {".rxdata": "xp", ".rvdata": "vx", ".rvdata2": "vxa", ".lsd": "lsd"}
SAVE_EXTENSIONS = (".rpgsave", ".rmmzsave", ".json", ".rxdata", ".rvdata", ".rvdata2", ".lsd")
BINARY_FORMATS = ("xp", "vx", "vxa", "lsd")
PART_NAMES = {"Game_Party": "party", "Game_Actors": "actors", "Game_Switches": "switches", "Game_Variables": "variables",
              "Game_SelfSwitches": "selfSwitches", "Game_System": "system", "Game_Map": "map", "Game_Player": "player",
              "Game_Screen": "screen", "Game_Troop": "troop", "Game_Message": "message", "Game_Timer": "timer"}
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
        if raw[:2] == b"\x04\x08" or lcf.looks_like_lsd(raw):
            return decode_legacy(raw, "")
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


# ================================================================== XP / VX / VX Ace / 2000 / 2003
class SaveData(dict):
    """The data of a save; `raw` keeps the original bytes of a 2000/2003 file, which is edited in place."""
    raw = b""


def top(data):
    """Where party / actors / switches / variables are: in the data itself, or (VX Ace) inside its 'contents' hash."""
    inner = data.get("contents") if isinstance(data, dict) else None
    if isinstance(inner, dict) and inner.get("@sk"):
        return inner
    return data


def decode_legacy(raw, ext):
    """Bytes of an XP / VX / VX Ace / 2000 / 2003 save -> (data, format). Raises SaveError."""
    kind = LEGACY_EXT.get(ext.lower())
    try:
        if kind == "lsd" or lcf.looks_like_lsd(raw):
            data = SaveData(lcf.to_view(raw))
            data.raw = bytes(raw)
            return data, "lsd"
        parts = rm.loads_all(raw)
    except rm.MarshalError as e:
        raise SaveError(str(e)) from e
    except (struct_error, IndexError, ValueError, RecursionError):
        raise SaveError("This save is damaged, or it is not a RPG Maker save.") from None
    style, codec = rm.scan([v for v, _ in parts])
    data = SaveData()
    used = set()
    order = []
    for i, (value, linked) in enumerate(parts):
        j = rm.Converter(linked, style, codec).convert(value)
        name = None
        if isinstance(j, dict):
            name = PART_NAMES.get(j.get("@"))
            if name is None and j.get("@sk"):
                name = "contents" if {"party", "actors", "switches"} & set(j) else "header"
        name = name or f"part{i}"
        base, n = name, 2
        while name in used:
            name, n = f"{base}{n}", n + 1
        used.add(name)
        order.append(name)
        data[name] = j
    if kind is None:
        kind = "vxa" if isinstance(data.get("contents"), dict) else "xp"
    data["@rgss"], data["@style"], data["@codec"], data["@order"] = kind, style, codec, order
    return data, kind


def sync_party_copies(data):
    """XP keeps its own copy of each party member inside the party: the editable values are copied there from the
    character list, so the game sees the same hero in both places."""
    t = top(data)
    party_node = t.get("party") if isinstance(t, dict) else None
    members = party_node.get("_actors") if isinstance(party_node, dict) else None
    members = as_list(members) or []
    by_id = {}
    for _, a in actors(data):
        if "_actor_id" in a:
            by_id[a["_actor_id"]] = a
    for m in members:
        src = by_id.get(m.get("_actor_id")) if isinstance(m, dict) else None
        if src is None or src is m:
            continue
        for key in EDITABLE_ACTOR_KEYS:
            if key in src:
                m[key] = src[key]


EDITABLE_ACTOR_KEYS = ("_name", "_nickname", "_level", "_exp", "_hp", "_mp", "_sp", "_tp", "_maxhp_plus", "_maxmp_plus",
                       "_maxsp_plus", "_atk_plus", "_def_plus", "_spi_plus", "_agi_plus", "_str_plus", "_dex_plus",
                       "_int_plus", "_param_plus")


def encode_legacy(data, fmt):
    """-> the bytes of the file."""
    try:
        if fmt == "lsd":
            return lcf.apply_view(data.raw, data)
        sync_party_copies(data)
        style, codec = bool(data.get("@style", True)), data.get("@codec", "utf-8")
        out = b""
        for name in data.get("@order", []):
            out += rm.dumps(rm.Builder(codec, style).build(data[name]))
        return out
    except rm.MarshalError as e:
        raise SaveError(str(e)) from e


def load_file(path):
    path = Path(path)
    try:
        size = path.stat().st_size
        if size > MAX_FILE_BYTES:
            raise SaveError("That file is far too big to be a save file.")
        raw = path.read_bytes()
    except OSError as e:
        raise SaveError(f"The file could not be read ({e.strerror or e.__class__.__name__}).") from e
    if path.suffix.lower() in LEGACY_EXT or raw[:2] == b"\x04\x08" or lcf.looks_like_lsd(raw):
        return decode_legacy(raw, path.suffix)
    return decode_save(raw)


def save_file(path, data, fmt, backup=True):
    """Write the save. The first time, the original is kept next to it as '<name>.bak'. Returns the backup path
    (or None)."""
    path = Path(path)
    payload = encode_legacy(data, fmt) if fmt in BINARY_FORMATS else encode_save(data, fmt).encode("utf-8")
    kept = None
    try:
        if backup and path.exists():
            kept = path.with_name(path.name + ".bak")
            if not kept.exists():                # never overwrite the very first original
                kept.write_bytes(path.read_bytes())
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(payload)      # bytes: no newline changes on Windows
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
    node = top(data).get(key) if isinstance(data, dict) else None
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
    p = top(data).get("party")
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


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def actor_exp(actor):
    """(exp value, key in the _exp table) of the actor's current class. XP / VX / 2000 / 2003 keep one number (key '')."""
    table = actor.get("_exp")
    if _number(table):
        return table, ""
    if not isinstance(table, dict):
        return 0, None
    key = str(actor.get("_classId", actor.get("_class_id", "")))
    if key not in table:
        digits = [k for k in table if k.isdigit()]
        key = digits[0] if digits else None
    return (table.get(key, 0) if key else 0), key


def set_actor_exp(actor, value):
    table = actor.get("_exp")
    if _number(table) or "_exp" in actor and table is None:
        actor["_exp"] = int(value)
        return
    if not isinstance(table, dict):
        table = actor["_exp"] = {}
    _, key = actor_exp(actor)
    table[key or str(actor.get("_classId", actor.get("_class_id", 1)))] = int(value)


XP_PARAMS = [("Max HP bonus", "_maxhp_plus"), ("Max SP bonus", "_maxsp_plus"), ("Strength bonus", "_str_plus"),
             ("Dexterity bonus", "_dex_plus"), ("Agility bonus", "_agi_plus"), ("Intelligence bonus", "_int_plus")]
VX_PARAMS = [("Max HP bonus", "_maxhp_plus"), ("Max MP bonus", "_maxmp_plus"), ("Attack bonus", "_atk_plus"),
             ("Defense bonus", "_def_plus"), ("Spirit bonus", "_spi_plus"), ("Agility bonus", "_agi_plus")]


def param_defs(actor):
    """[(label, key, list index or None)] of the permanent stat bonuses this kind of actor has."""
    if not isinstance(actor, dict):
        return [(n, "_paramPlus", i) for i, n in enumerate(PARAM_NAMES)]
    lst = as_list(actor.get("_paramPlus"))
    if lst is not None and len(lst) == len(lcf.PARAM_LABELS):
        return [(n, "_paramPlus", i) for i, n in enumerate(lcf.PARAM_LABELS)]
    if "_param_plus" in actor:
        return [(n, "_param_plus", i) for i, n in enumerate(PARAM_NAMES)]
    if "_maxsp_plus" in actor:
        return [(n, k, None) for n, k in XP_PARAMS]
    if "_maxhp_plus" in actor:
        return [(n, k, None) for n, k in VX_PARAMS]
    return [(n, "_paramPlus", i) for i, n in enumerate(PARAM_NAMES)]


def param_names(actor):
    return [n for n, _, _ in param_defs(actor)]


def param_plus(actor):
    """The permanent stat bonuses of the actor, in the order of param_names()."""
    out = []
    for _, key, idx in param_defs(actor):
        if idx is None:
            v = actor.get(key, 0)
        else:
            lst = as_list(actor.get(key)) or []
            v = lst[idx] if idx < len(lst) else 0
        out.append(v if _number(v) else 0)
    return out


def set_param_plus(actor, index, value):
    defs = param_defs(actor)
    if index >= len(defs):
        return
    _, key, idx = defs[index]
    if idx is None:
        actor[key] = int(value)
        return
    lst = as_list(actor.get(key))
    if lst is None:
        lst = actor[key] = [0] * len(defs)
    while len(lst) <= idx:
        lst.append(0)
    lst[idx] = int(value)


def actor_key(actor, what):
    """The key of 'hp' / 'mp' / 'tp' in this actor, or None when this game has no such value (XP calls MP 'SP')."""
    names = {"hp": ("_hp",), "mp": ("_mp", "_sp"), "tp": ("_tp",)}[what]
    return next((k for k in names if k in actor), None)


def flags(data, key):
    """The list behind data['switches'] / data['variables'] (the position is the id; index 0 is unused)."""
    lst = as_list(_obj(data, key).get("_data"))
    return lst if lst is not None else []


def set_flag(data, key, flag_id, value):
    holder = top(data).get(key)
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
        for sub in ("data", "www/data", "Data"):
            d = base / sub
            if (d / "System.json").is_file() or any((d / ("System" + e)).is_file() for e in (".rvdata2", ".rvdata", ".rxdata")):
                return d
    return None


def _ruby_file(d, stem):
    for e in (".rvdata2", ".rvdata", ".rxdata"):
        if (d / (stem + e)).is_file():
            return d / (stem + e)
    return None


def _rstr(v):
    if isinstance(v, rm.RStr):
        for c in ("utf-8", "cp932", "cp1252"):
            try:
                return v.raw.decode(c)
            except UnicodeError:
                continue
    return ""


def _ruby_names(d, stem):
    f = _ruby_file(d, stem)
    if f is None:
        return {}
    try:
        parts = rm.loads_all(f.read_bytes())
    except (OSError, rm.MarshalError, struct_error, ValueError, RecursionError):
        return {}
    arr = parts[0][0] if parts else None
    out = {}
    if isinstance(arr, rm.RArray):
        for i, e in enumerate(arr):
            if isinstance(e, rm.RObject):
                out[i] = next((_rstr(x) for k, x in e.ivars if k == "@name"), "")
    return out


def _ruby_system_names(d):
    f = _ruby_file(d, "System")
    out = {"switches": {}, "variables": {}}
    if f is None:
        return out
    try:
        system = rm.loads_all(f.read_bytes())[0][0]
    except (OSError, rm.MarshalError, struct_error, ValueError, IndexError, RecursionError):
        return out
    if isinstance(system, rm.RObject):
        for k, x in system.ivars:
            key = {"@switches": "switches", "@variables": "variables"}.get(str(k))
            if key and isinstance(x, rm.RArray):
                out[key] = {i: _rstr(n) for i, n in enumerate(x) if isinstance(n, rm.RStr) and n.raw}
    return out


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
    if not (d / "System.json").is_file() and _ruby_file(d, "System"):           # XP / VX / VX Ace
        out = {k: _ruby_names(d, stem) for k, stem in (("items", "Items"), ("weapons", "Weapons"), ("armors", "Armors"),
                                                       ("actors", "Actors"))}
        out.update(_ruby_system_names(d))
        return out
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
