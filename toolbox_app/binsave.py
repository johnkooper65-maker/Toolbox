"""Wolf RPG saves (.sav) and other plain binary saves: find a number, compare two saves and change a number.

Wolf RPG Editor's save format is not documented and differs between versions, so Toolbox doesn't pretend to know where
the gold is. It works the way a memory-search tool does: look for the number you can see in the game (4-byte, then
2-byte whole numbers), save again after it changed and compare, and change the value you found. A save that is
compressed or encrypted shows no readable numbers; the tab says so instead of guessing."""
import struct

WIDTHS = {1: "B", 2: "<H", 4: "<I"}
SIGNED = {1: "b", 2: "<h", 4: "<i"}


class BinError(Exception):
    pass


def read_int(data, offset, width=4, signed=True):
    if offset < 0 or offset + width > len(data):
        raise BinError("That position is outside the file.")
    fmt = (SIGNED if signed else WIDTHS)[width]
    return struct.unpack_from(fmt, data, offset)[0]


def int_range(width, signed=True):
    bits = width * 8
    return (-(1 << (bits - 1)), (1 << (bits - 1)) - 1) if signed else (0, (1 << bits) - 1)


def encode_int(value, width=4):
    lo, hi = int_range(width, True)
    ulo, uhi = int_range(width, False)
    if not (lo <= value <= hi or ulo <= value <= uhi):
        raise BinError(f"A {width}-byte number must be between {lo} and {uhi}.")
    return (value & ((1 << (width * 8)) - 1)).to_bytes(width, "little")


def find_int(data, value, width=4, limit=5000, aligned=False):
    """Every position where the whole number `value` is stored (little endian)."""
    try:
        needle = encode_int(value, width)
    except BinError:
        return []
    out, start = [], 0
    while len(out) < limit:
        i = data.find(needle, start)
        if i < 0:
            break
        if not aligned or i % width == 0:
            out.append(i)
        start = i + 1
    return out


def narrow(data, positions, value, width=4):
    """The positions (from an earlier search) that now hold `value`."""
    try:
        needle = encode_int(value, width)
    except BinError:
        return []
    return [p for p in positions if bytes(data[p:p + width]) == needle]


def diff_ints(a, b, width=4, limit=5000, aligned=True):
    """[(position, old, new)] for the whole numbers that differ between two saves of (nearly) the same size."""
    n = min(len(a), len(b))
    out = []
    step = width if aligned else 1
    for i in range(0, n - width + 1, step):
        if a[i:i + width] != b[i:i + width]:
            out.append((i, read_int(a, i, width), read_int(b, i, width)))
            if len(out) >= limit:
                break
    return out


def set_int(data, offset, value, width=4):
    """Write `value` at `offset` in the bytearray `data`."""
    if offset < 0 or offset + width > len(data):
        raise BinError("That position is outside the file.")
    data[offset:offset + width] = encode_int(value, width)


def hex_rows(data, start=0, rows=32, per=16):
    out = []
    for r in range(rows):
        off = start + r * per
        if off >= len(data):
            break
        chunk = bytes(data[off:off + per])
        hexpart = " ".join(f"{b:02X}" for b in chunk).ljust(per * 3 - 1)
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        out.append(f"{off:08X}  {hexpart}  {text}")
    return out


def readable_ratio(data, sample=65536):
    """0..1: how much of the start of the file is made of small repeating/zero bytes. Compressed or encrypted data is
    close to random, so the value is low and the editor warns that numbers can't be found in it."""
    chunk = bytes(data[:sample])
    if not chunk:
        return 1.0
    counts = [0] * 256
    for b in chunk:
        counts[b] += 1
    import math
    ent = -sum(c / len(chunk) * math.log2(c / len(chunk)) for c in counts if c)
    return max(0.0, min(1.0, 1 - ent / 8))
