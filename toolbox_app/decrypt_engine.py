"""Decryptor engine: the common text ciphers and encodings, each one both ways, plus a guesser that tries the ones
that need no key and ranks what comes out. No windows in here.

Every cipher is a Cipher(id, name, group, params, encode, decode, help). `params` lists the settings it needs:
(key, label, kind, default[, choices]) with kind "int", "text" or "choice". encode/decode take (text, **settings).
Anything that can't work raises DecryptError with a plain sentence."""
import base64
import binascii
import html
import math
import re
import urllib.parse
from collections import Counter, namedtuple

A = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


class DecryptError(Exception):
    """The text can't be turned this way (with a message for the person)."""


Cipher = namedtuple("Cipher", "id name group params encode decode help")


# ================================================================ small helpers
def _int(value, name, lo=None, hi=None, default=None):
    if value is None or str(value).strip() == "":
        if default is not None:
            return default
        raise DecryptError("%s needs a number." % name)
    try:
        n = int(float(str(value).strip().replace(",", ".")))
    except ValueError:
        raise DecryptError("%s must be a whole number." % name) from None
    if lo is not None and n < lo:
        raise DecryptError("%s must be at least %d." % (name, lo))
    if hi is not None and n > hi:
        raise DecryptError("%s can be at most %d." % (name, hi))
    return n


def _key_letters(key, name="The key"):
    k = "".join(ch for ch in str(key or "").upper() if ch in A)
    if not k:
        raise DecryptError("%s needs some letters (A-Z)." % name)
    return k


def _shift_letter(ch, k):
    if "a" <= ch <= "z":
        return chr((ord(ch) - 97 + k) % 26 + 97)
    if "A" <= ch <= "Z":
        return chr((ord(ch) - 65 + k) % 26 + 65)
    return ch


def _gcd(a, b):
    while b:
        a, b = b, a % b
    return a


# ================================================================ letter ciphers
def caesar(text, shift=3, decode=False):
    k = _int(shift, "The shift", default=3) % 26
    return "".join(_shift_letter(c, -k if decode else k) for c in text)


def rot13(text, decode=False):
    return "".join(_shift_letter(c, 13) for c in text)


def rot5(text, decode=False):
    return "".join(chr((ord(c) - 48 + 5) % 10 + 48) if "0" <= c <= "9" else c for c in text)


def rot18(text, decode=False):
    return rot5(rot13(text))


def rot47(text, decode=False):
    return "".join(chr(33 + (ord(c) - 33 + 47) % 94) if 33 <= ord(c) <= 126 else c for c in text)


def atbash(text, decode=False):
    out = []
    for c in text:
        if "a" <= c <= "z":
            out.append(chr(122 - (ord(c) - 97)))
        elif "A" <= c <= "Z":
            out.append(chr(90 - (ord(c) - 65)))
        else:
            out.append(c)
    return "".join(out)


def vigenere(text, key="KEY", decode=False):
    k = [ord(c) - 65 for c in _key_letters(key)]
    out, i = [], 0
    for c in text:
        if c.isascii() and c.isalpha():
            out.append(_shift_letter(c, -k[i % len(k)] if decode else k[i % len(k)]))
            i += 1
        else:
            out.append(c)
    return "".join(out)


def beaufort(text, key="KEY", decode=False):
    k = [ord(c) - 65 for c in _key_letters(key)]
    out, i = [], 0
    for c in text:
        if c.isascii() and c.isalpha():
            base = 65 if c.isupper() else 97
            out.append(chr((k[i % len(k)] - (ord(c) - base)) % 26 + base))
            i += 1
        else:
            out.append(c)
    return "".join(out)


def autokey(text, key="KEY", decode=False):
    k = [ord(c) - 65 for c in _key_letters(key)]
    out, stream_pos = [], 0
    plain_letters = []
    for c in text:
        if not (c.isascii() and c.isalpha()):
            out.append(c)
            continue
        if stream_pos < len(k):
            shift = k[stream_pos]
        else:
            shift = plain_letters[stream_pos - len(k)]
        if decode:
            p = _shift_letter(c, -shift)
            plain_letters.append(ord(p.upper()) - 65)
            out.append(p)
        else:
            plain_letters.append(ord(c.upper()) - 65)
            out.append(_shift_letter(c, shift))
        stream_pos += 1
    return "".join(out)


def affine(text, a=5, b=8, decode=False):
    a, b = _int(a, "A", default=5), _int(b, "B", default=8)
    if _gcd(a % 26, 26) != 1:
        raise DecryptError("A must have no common factor with 26 (try 1, 3, 5, 7, 9, 11, 15, 17, 19, 21, 23 or 25).")
    inv = pow(a % 26, -1, 26)
    out = []
    for c in text:
        if c.isascii() and c.isalpha():
            base = 65 if c.isupper() else 97
            x = ord(c) - base
            out.append(chr(((inv * (x - b)) if decode else (a * x + b)) % 26 + base))
        else:
            out.append(c)
    return "".join(out)


def substitution(text, key=A[::-1], decode=False):
    k = "".join(ch for ch in str(key).upper() if ch in A)
    if len(k) != 26 or len(set(k)) != 26:
        raise DecryptError("The key must be all 26 letters A-Z, each once, in the order you want them to replace A-Z.")
    src, dst = (k, A) if decode else (A, k)
    table = {}
    for s, d in zip(src, dst):
        table[s] = d
        table[s.lower()] = d.lower()
    return "".join(table.get(c, c) for c in text)


def railfence(text, rails=3, decode=False):
    n = _int(rails, "The number of rails", lo=2, hi=200, default=3)
    size = len(text)
    if size <= n:
        return text
    pattern = []
    row, step = 0, 1
    for _ in range(size):
        pattern.append(row)
        if row == 0:
            step = 1
        elif row == n - 1:
            step = -1
        row += step
    order = sorted(range(size), key=lambda i: (pattern[i], i))          # positions in the order they are read off
    if not decode:
        return "".join(text[i] for i in order)
    out = [""] * size
    for pos, i in enumerate(order):
        out[i] = text[pos]
    return "".join(out)


def columnar(text, key="ZEBRA", decode=False):
    k = _key_letters(key)
    cols = len(k)
    if cols < 2:
        raise DecryptError("The key needs at least two letters.")
    order = sorted(range(cols), key=lambda i: (k[i], i))
    size = len(text)
    full, extra = divmod(size, cols)
    lengths = [full + (1 if c < extra else 0) for c in range(cols)]
    if not decode:
        return "".join(text[c::cols] for c in order)
    out = [""] * size
    pos = 0
    for c in order:
        for j in range(lengths[c]):
            out[c + j * cols] = text[pos]
            pos += 1
    return "".join(out)


def _playfair_square(key):
    seen, square = set(), []
    for ch in (_key_letters(key) + A).replace("J", "I"):
        if ch not in seen:
            seen.add(ch)
            square.append(ch)
    return square


def playfair(text, key="PLAYFAIR EXAMPLE", decode=False):
    """Letters only (J counts as I). Encrypting puts an X between double letters and at the end when needed;
    decrypting leaves those X in place."""
    sq = _playfair_square(key)
    pos = {ch: divmod(i, 5) for i, ch in enumerate(sq)}
    letters = [c for c in text.upper().replace("J", "I") if c in A]
    if not letters:
        raise DecryptError("There are no letters to work on.")
    pairs, i = [], 0
    if decode:
        if len(letters) % 2:
            raise DecryptError("An encrypted Playfair text has an even number of letters.")
        pairs = [(letters[j], letters[j + 1]) for j in range(0, len(letters), 2)]
    else:
        while i < len(letters):
            a = letters[i]
            b = letters[i + 1] if i + 1 < len(letters) else "X"
            if a == b:
                pairs.append((a, "X" if a != "X" else "Q"))
                i += 1
            else:
                pairs.append((a, b))
                i += 2
    d = -1 if decode else 1
    out = []
    for a, b in pairs:
        (ra, ca), (rb, cb) = pos[a], pos[b]
        if ra == rb:
            out += [sq[ra * 5 + (ca + d) % 5], sq[rb * 5 + (cb + d) % 5]]
        elif ca == cb:
            out += [sq[((ra + d) % 5) * 5 + ca], sq[((rb + d) % 5) * 5 + cb]]
        else:
            out += [sq[ra * 5 + cb], sq[rb * 5 + ca]]
    return "".join(out)


def xor_cipher(text, key="key", decode=False):
    """XOR with a repeating key. Encrypted text is shown as hex."""
    k = str(key or "").encode("utf-8")
    if not k:
        raise DecryptError("The key can't be empty.")
    if decode:
        raw = _hex_bytes(text)
        data = bytes(b ^ k[i % len(k)] for i, b in enumerate(raw))
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            raise DecryptError("That key doesn't give readable text.") from None
    raw = text.encode("utf-8")
    return "".join("%02x" % (b ^ k[i % len(k)]) for i, b in enumerate(raw))


# ================================================================ letters as numbers / symbols
MORSE = {"A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.", "G": "--.", "H": "....", "I": "..",
         "J": ".---", "K": "-.-", "L": ".-..", "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
         "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-", "Y": "-.--", "Z": "--..",
         "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-", "5": ".....", "6": "-....", "7": "--...",
         "8": "---..", "9": "----.", ".": ".-.-.-", ",": "--..--", "?": "..--..", "'": ".----.", "!": "-.-.--",
         "/": "-..-.", "(": "-.--.", ")": "-.--.-", "&": ".-...", ":": "---...", ";": "-.-.-.", "=": "-...-",
         "+": ".-.-.", "-": "-....-", "_": "..--.-", '"': ".-..-.", "$": "...-..-", "@": ".--.-."}
MORSE_BACK = {v: k for k, v in MORSE.items()}


def morse(text, decode=False):
    if not decode:
        words = []
        for word in text.upper().split():
            codes = [MORSE[c] for c in word if c in MORSE]
            if codes:
                words.append(" ".join(codes))
        return " / ".join(words)
    out = []
    for word in re.split(r"\s*(?:/|\|)\s*|\s{3,}", text.strip()):
        letters = []
        for code in word.split():
            code = code.replace("\u2022", ".").replace("\u2013", "-").replace("_", "-")
            if code not in MORSE_BACK:
                raise DecryptError("'%s' isn't Morse code." % code[:12])
            letters.append(MORSE_BACK[code])
        out.append("".join(letters))
    return " ".join(w for w in out if w)


def a1z26(text, decode=False):
    if not decode:
        words = []
        for word in text.upper().split():
            nums = [str(ord(c) - 64) for c in word if c in A]
            if nums:
                words.append("-".join(nums))
        return " / ".join(words)
    out = []
    for word in re.split(r"\s*/\s*|\s{2,}", text.strip()):
        letters = []
        for n in re.findall(r"\d+", word):
            v = int(n)
            if not 1 <= v <= 26:
                raise DecryptError("%d isn't between 1 and 26." % v)
            letters.append(chr(64 + v))
        out.append("".join(letters))
    return " ".join(w for w in out if w)


NATO = {"A": "Alfa", "B": "Bravo", "C": "Charlie", "D": "Delta", "E": "Echo", "F": "Foxtrot", "G": "Golf", "H": "Hotel",
        "I": "India", "J": "Juliett", "K": "Kilo", "L": "Lima", "M": "Mike", "N": "November", "O": "Oscar", "P": "Papa",
        "Q": "Quebec", "R": "Romeo", "S": "Sierra", "T": "Tango", "U": "Uniform", "V": "Victor", "W": "Whiskey",
        "X": "X-ray", "Y": "Yankee", "Z": "Zulu", "0": "Zero", "1": "One", "2": "Two", "3": "Three", "4": "Four",
        "5": "Five", "6": "Six", "7": "Seven", "8": "Eight", "9": "Nine"}
NATO_BACK = {v.lower(): k for k, v in NATO.items()}
NATO_BACK.update({"alpha": "A", "juliet": "J", "xray": "X"})


def nato(text, decode=False):
    if not decode:
        words = []
        for word in text.upper().split():
            names = [NATO[c] for c in word if c in NATO]
            if names:
                words.append(" ".join(names))
        return " / ".join(words)
    out = []
    for word in re.split(r"\s*/\s*", text.strip()):
        letters = []
        for name in word.split():
            low = name.lower().strip(",.")
            if low not in NATO_BACK:
                raise DecryptError("'%s' isn't in the phonetic alphabet." % name[:14])
            letters.append(NATO_BACK[low])
        out.append("".join(letters))
    return " ".join(w for w in out if w)


GRID = "ABCDEFGHIKLMNOPQRSTUVWXYZ"                      # 5x5 without J (I and J share a square)


def polybius(text, decode=False):
    if not decode:
        words = []
        for word in text.upper().replace("J", "I").split():
            codes = ["%d%d" % (GRID.index(c) // 5 + 1, GRID.index(c) % 5 + 1) for c in word if c in GRID]
            if codes:
                words.append(" ".join(codes))
        return " / ".join(words)
    out = []
    for word in re.split(r"\s*/\s*", text.strip()):
        letters = []
        for code in word.split():
            if not re.fullmatch(r"[1-5][1-5]", code):
                raise DecryptError("'%s' isn't a Polybius pair (two digits, 1-5)." % code[:8])
            letters.append(GRID[(int(code[0]) - 1) * 5 + int(code[1]) - 1])
        out.append("".join(letters))
    return " ".join(w for w in out if w)


TAP_GRID = "ABCDEFGHIJLMNOPQRSTUVWXYZ"                  # C and K share a square


def tap_code(text, decode=False):
    if not decode:
        words = []
        for word in text.upper().replace("K", "C").split():
            codes = []
            for c in word:
                if c in TAP_GRID:
                    i = TAP_GRID.index(c)
                    codes.append("." * (i // 5 + 1) + " " + "." * (i % 5 + 1))
            if codes:
                words.append(" / ".join(codes))
        return "  //  ".join(words)
    out = []
    for word in re.split(r"\s*//\s*", text.strip()):
        letters = []
        for pair in re.split(r"\s*/\s*", word.strip()):
            parts = pair.split()
            if len(parts) != 2 or not all(set(p) <= {"."} and 1 <= len(p) <= 5 for p in parts):
                raise DecryptError("Tap code needs groups of 1-5 dots like '.. ...' (row, column).")
            letters.append(TAP_GRID[(len(parts[0]) - 1) * 5 + len(parts[1]) - 1])
        out.append("".join(letters))
    return " ".join(w for w in out if w)


def bacon(text, decode=False):
    if not decode:
        words = []
        for word in text.upper().split():
            codes = ["".join("B" if (ord(c) - 65) >> (4 - i) & 1 else "A" for i in range(5)) for c in word if c in A]
            if codes:
                words.append(" ".join(codes))
        return " / ".join(words)
    out = []
    for word in re.split(r"\s*/\s*", text.strip()):
        letters = []
        chunks = word.split()
        if len(chunks) == 1 and len(chunks[0]) > 5:
            s = chunks[0]
            chunks = [s[i:i + 5] for i in range(0, len(s), 5)]
        for code in chunks:
            code = code.upper().replace("0", "A").replace("1", "B")
            if not re.fullmatch(r"[AB]{5}", code):
                raise DecryptError("'%s' isn't a Bacon group (five letters A or B)." % code[:8])
            v = int(code.replace("A", "0").replace("B", "1"), 2)
            if v > 25:
                raise DecryptError("'%s' is out of range." % code)
            letters.append(A[v])
        out.append("".join(letters))
    return " ".join(w for w in out if w)


LEET = {"a": "4", "b": "8", "e": "3", "g": "6", "i": "1", "l": "1", "o": "0", "s": "5", "t": "7", "z": "2"}
LEET_BACK = {"4": "a", "8": "b", "3": "e", "6": "g", "1": "i", "0": "o", "5": "s", "7": "t", "2": "z", "@": "a", "$": "s",
             "!": "i", "|": "l"}


def leet(text, decode=False):
    if not decode:
        return "".join(LEET.get(c.lower(), c) for c in text)
    return "".join(LEET_BACK.get(c, c) for c in text)


def reverse_text(text, decode=False):
    return text[::-1]


def reverse_words(text, decode=False):
    return " ".join(w[::-1] for w in text.split(" "))


FLIP = dict(zip("abcdefghijklmnopqrstuvwxyz", "\u0250q\u0254p\u01ddf\u0183\u0265\u1d09\u027e\u029e\u05df\u026fuodb\u0279s\u0287n\u028c\u028dx\u028ez"))
FLIP.update(dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "\u2200q\u0186p\u018e\u2132\u05e4HI\u017f\u029e\u02e5WNO\u0500Q\u0279S\u2534\u2229\u039bMX\u2144Z")))
FLIP.update({"1": "\u0196", "2": "\u1105", "3": "\u0190", "4": "\u3123", "5": "\u03da", "6": "9", "7": "\u3125", "8": "8", "9": "6",
             "0": "0", ".": "\u02d9", ",": "'", "?": "\u00bf", "!": "\u00a1", "'": ",", "(": ")", ")": "(", "[": "]", "]": "[",
             "{": "}", "}": "{", "<": ">", ">": "<", "_": "\u203e", "&": "\u214b"})
FLIP_BACK = {}
for _k, _v in FLIP.items():
    FLIP_BACK.setdefault(_v, _k)


def upside_down(text, decode=False):
    table = FLIP_BACK if decode else FLIP
    return "".join(table.get(c, c) for c in reversed(text))


# ================================================================ fancy unicode letters
def _style(first_upper, first_lower, digits=None):
    return {"upper": first_upper, "lower": first_lower, "digits": digits}


FANCY = {
    "Fullwidth": {"upper": 0xFF21, "lower": 0xFF41, "digit": 0xFF10},
    "Bold": {"upper": 0x1D400, "lower": 0x1D41A, "digit": 0x1D7CE},
    "Italic": {"upper": 0x1D434, "lower": 0x1D44E, "digit": None},
    "Bold italic": {"upper": 0x1D468, "lower": 0x1D482, "digit": None},
    "Script": {"upper": 0x1D49C, "lower": 0x1D4B6, "digit": None},
    "Fraktur": {"upper": 0x1D504, "lower": 0x1D51E, "digit": None},
    "Double-struck": {"upper": 0x1D538, "lower": 0x1D552, "digit": 0x1D7D8},
    "Monospace": {"upper": 0x1D670, "lower": 0x1D68A, "digit": 0x1D7F6},
    "Circled": {"upper": 0x24B6, "lower": 0x24D0, "digit": None},
}
_FANCY_HOLES = {"Italic": {"h": 0x210E}, "Script": {"B": 0x212C, "E": 0x2130, "F": 0x2131, "H": 0x210B, "I": 0x2110, "L": 0x2112,
                                                       "M": 0x2133, "R": 0x211B, "e": 0x212F, "g": 0x210A, "o": 0x2134},
                "Fraktur": {"C": 0x212D, "H": 0x210C, "I": 0x2111, "R": 0x211C, "Z": 0x2128},
                "Double-struck": {"C": 0x2102, "H": 0x210D, "N": 0x2115, "P": 0x2119, "Q": 0x211A, "R": 0x211D, "Z": 0x2124}}


def _fancy_map(style):
    spec = FANCY[style]
    table = {}
    for i, c in enumerate(A):
        table[c] = chr(spec["upper"] + i)
        table[c.lower()] = chr(spec["lower"] + i)
    if spec["digit"]:
        for i in range(10):
            table[str(i)] = chr(spec["digit"] + i)
    for ch, cp in _FANCY_HOLES.get(style, {}).items():
        table[ch] = chr(cp)
    if style == "Circled":
        table.update({str(i): chr(0x2460 + i - 1) for i in range(1, 10)})
        table["0"] = "\u24ea"
    if style == "Fullwidth":
        for code in range(0x21, 0x7F):
            table.setdefault(chr(code), chr(code + 0xFEE0))
        table[" "] = "\u3000"
    return table


def fancy(text, style="Fullwidth", decode=False):
    if style not in FANCY:
        raise DecryptError("Pick one of the styles.")
    table = _fancy_map(style)
    if decode:
        table = {v: k for k, v in table.items()}
    return "".join(table.get(c, c) for c in text)


# ================================================================ encodings
def _clean_b64(text):
    t = re.sub(r"\s+", "", text)
    return t + "=" * (-len(t) % 4)


def _utf8(data, what="text"):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise DecryptError("That doesn't decode to readable %s." % what) from None


def b64(text, decode=False):
    if not decode:
        return base64.b64encode(text.encode("utf-8")).decode("ascii")
    t = _clean_b64(text).replace("-", "+").replace("_", "/")
    if not re.fullmatch(r"[A-Za-z0-9+/]*={0,2}", t):
        raise DecryptError("That isn't valid Base64.")
    try:
        return _utf8(base64.b64decode(t))
    except (binascii.Error, ValueError):
        raise DecryptError("That isn't valid Base64.") from None


def b64url(text, decode=False):
    if not decode:
        return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")
    return b64(text, True)


def b32(text, decode=False):
    if not decode:
        return base64.b32encode(text.encode("utf-8")).decode("ascii")
    t = re.sub(r"\s+", "", text).upper()
    t += "=" * (-len(t) % 8)
    try:
        return _utf8(base64.b32decode(t))
    except (binascii.Error, ValueError):
        raise DecryptError("That isn't valid Base32.") from None


def _hex_bytes(text):
    t = re.sub(r"(?i)0x|\\x|[\s,:;-]", "", text)
    if not t or len(t) % 2 or not re.fullmatch(r"[0-9a-fA-F]+", t):
        raise DecryptError("That isn't valid hex (pairs of 0-9 and A-F).")
    return bytes.fromhex(t)


def hexa(text, decode=False):
    if not decode:
        return " ".join("%02x" % b for b in text.encode("utf-8"))
    return _utf8(_hex_bytes(text))


def b85(text, decode=False):
    if not decode:
        return base64.b85encode(text.encode("utf-8")).decode("ascii")
    try:
        return _utf8(base64.b85decode(re.sub(r"\s+", "", text)))
    except (ValueError, binascii.Error):
        raise DecryptError("That isn't valid Base85.") from None


def a85(text, decode=False):
    if not decode:
        return base64.a85encode(text.encode("utf-8")).decode("ascii")
    try:
        return _utf8(base64.a85decode(text.strip()))
    except (ValueError, binascii.Error):
        raise DecryptError("That isn't valid Ascii85.") from None


B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58(text, decode=False):
    if not decode:
        data = text.encode("utf-8")
        n = int.from_bytes(data, "big")
        out = ""
        while n:
            n, r = divmod(n, 58)
            out = B58[r] + out
        pad = len(data) - len(data.lstrip(b"\0"))
        return "1" * pad + out
    t = text.strip()
    if not t or any(c not in B58 for c in t):
        raise DecryptError("That isn't valid Base58.")
    n = 0
    for c in t:
        n = n * 58 + B58.index(c)
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    return _utf8(b"\0" * (len(t) - len(t.lstrip("1"))) + raw)


def url_text(text, decode=False):
    return urllib.parse.unquote_plus(text) if decode else urllib.parse.quote(text, safe="")


def html_text(text, decode=False):
    if decode:
        return html.unescape(text)
    return "".join(c if c.isascii() and c not in "<>&\"'" else "&#%d;" % ord(c) for c in text)


def _groups(text, base, width, label):
    chunks = text.split()
    if len(chunks) == 1 and base == 2 and len(chunks[0]) % 8 == 0:
        s = chunks[0]
        chunks = [s[i:i + 8] for i in range(0, len(s), 8)]
    try:
        return bytes(int(c, base) for c in chunks)
    except ValueError:
        raise DecryptError("That isn't valid %s." % label) from None


def binary(text, decode=False):
    if not decode:
        return " ".join("{:08b}".format(b) for b in text.encode("utf-8"))
    try:
        return _utf8(_groups(text, 2, 8, "binary"))
    except ValueError:
        raise DecryptError("Binary numbers must be 0-255 (eight digits).") from None


def octal(text, decode=False):
    if not decode:
        return " ".join("%03o" % b for b in text.encode("utf-8"))
    try:
        return _utf8(_groups(text, 8, 3, "octal"))
    except ValueError:
        raise DecryptError("Octal numbers must be 0-377.") from None


def decimal(text, decode=False):
    if not decode:
        return " ".join(str(b) for b in text.encode("utf-8"))
    try:
        return _utf8(_groups(text, 10, 3, "decimal bytes"))
    except ValueError:
        raise DecryptError("Decimal bytes must be 0-255.") from None


def unicode_escape(text, decode=False):
    if not decode:
        out = []
        for c in text:
            cp = ord(c)
            if cp > 0xFFFF:
                cp -= 0x10000
                out.append("\\u%04x\\u%04x" % (0xD800 + (cp >> 10), 0xDC00 + (cp & 0x3FF)))
            else:
                out.append("\\u%04x" % cp)
        return "".join(out)

    def sub(m):
        s = m.group(0)
        if s.startswith("\\u{"):
            return chr(int(s[3:-1], 16))
        if s[1] == "U":
            return chr(int(s[2:], 16))
        return chr(int(s[2:], 16))
    t = re.sub(r"\\u\{[0-9a-fA-F]{1,6}\}|\\U[0-9a-fA-F]{8}|\\u[0-9a-fA-F]{4}|\\x[0-9a-fA-F]{2}", sub, text)
    try:
        return t.encode("utf-16", "surrogatepass").decode("utf-16")             # joins surrogate pairs
    except UnicodeError:
        raise DecryptError("Those Unicode escapes don't make valid text.") from None


def code_points(text, decode=False):
    if not decode:
        return " ".join("U+%04X" % ord(c) for c in text)
    found = re.findall(r"(?i)(?:U\+|0x|&#x)?([0-9a-f]{1,6})", text)
    if not found or not re.fullmatch(r"(?i)(?:\s*(?:U\+|0x|&#x)?[0-9a-f]{1,6};?\s*)+", text):
        raise DecryptError("Write the code points like U+0048 U+0069.")
    try:
        return "".join(chr(int(h, 16)) for h in found)
    except (ValueError, OverflowError):
        raise DecryptError("A code point is out of range.") from None


def punycode(text, decode=False):
    try:
        if decode:
            return text.strip().encode("ascii").decode("idna") if text.strip().lower().startswith("xn--") or "." in text \
                else text.strip().encode("ascii").decode("punycode")
        return text.encode("punycode").decode("ascii")
    except (UnicodeError, ValueError):
        raise DecryptError("That isn't valid Punycode.") from None


def quoted_printable(text, decode=False):
    import quopri
    if decode:
        return _utf8(quopri.decodestring(text.encode("ascii", "replace")))
    return quopri.encodestring(text.encode("utf-8")).decode("ascii")


def braille(text, decode=False):
    table = dict(zip("abcdefghijklmnopqrstuvwxyz", "\u2801\u2803\u2809\u2819\u2811\u280b\u281b\u2813\u280a\u281a\u2805\u2807\u280d\u281d\u2815\u280f\u281f\u2817\u280e\u281e\u2825\u2827\u283a\u282d\u283d\u2835"))
    table.update({" ": "\u2800"})
    if decode:
        table = {v: k for k, v in table.items()}
    return "".join(table.get(c.lower() if not decode else c, c) for c in text)


# ================================================================ the list
def _simple(fn):
    return lambda text, **kw: fn(text, decode=False)


def _simple_back(fn):
    return lambda text, **kw: fn(text, decode=True)


def _keyed(fn):
    return (lambda text, **kw: fn(text, decode=False, **kw)), (lambda text, **kw: fn(text, decode=True, **kw))


def _mk(cid, name, group, fn, params=(), help=""):
    if params:
        enc, dec = _keyed(fn)
    else:
        enc, dec = _simple(fn), _simple_back(fn)
    return Cipher(cid, name, group, tuple(params), enc, dec, help)


CIPHERS = [
    _mk("caesar", "Caesar cipher", "Classic", caesar, [("shift", "Shift (1-25)", "int", 3)],
        "Moves every letter along the alphabet. Shift 13 is ROT13."),
    _mk("rot13", "ROT13", "Classic", rot13, help="Caesar with shift 13: the same step encrypts and decrypts."),
    _mk("rot5", "ROT5 (digits)", "Classic", rot5, help="Rotates the digits 0-9 by 5."),
    _mk("rot18", "ROT18", "Classic", rot18, help="ROT13 for letters and ROT5 for digits."),
    _mk("rot47", "ROT47", "Classic", rot47, help="Rotates every printable ASCII symbol, not just letters."),
    _mk("atbash", "Atbash", "Classic", atbash, help="The alphabet reversed: A becomes Z, B becomes Y..."),
    _mk("vigenere", "Vigen\u00e8re", "Classic", vigenere, [("key", "Key word", "text", "KEY")],
        "A Caesar cipher whose shift changes with every letter of the key word."),
    _mk("beaufort", "Beaufort", "Classic", beaufort, [("key", "Key word", "text", "KEY")],
        "Like Vigen\u00e8re but reversed; the same step encrypts and decrypts."),
    _mk("autokey", "Autokey", "Classic", autokey, [("key", "Key word", "text", "KEY")],
        "Vigen\u00e8re that continues with the message itself as the key."),
    _mk("affine", "Affine", "Classic", affine, [("a", "A (odd, not 13)", "int", 5), ("b", "B (0-25)", "int", 8)],
        "Each letter x becomes (A\u00d7x + B) mod 26."),
    _mk("substitution", "Substitution (own alphabet)", "Classic", substitution,
        [("key", "26 letters replacing A-Z", "text", "ZYXWVUTSRQPONMLKJIHGFEDCBA")],
        "You give the 26 letters that replace A to Z."),
    _mk("railfence", "Rail fence", "Transposition", railfence, [("rails", "Rails (2-200)", "int", 3)],
        "Writes the text in a zig-zag over some rails and reads it row by row."),
    _mk("columnar", "Columnar transposition", "Transposition", columnar, [("key", "Key word", "text", "ZEBRA")],
        "Writes the text in rows under the key word and reads the columns in the key's alphabetical order."),
    _mk("playfair", "Playfair", "Classic", playfair, [("key", "Key word", "text", "PLAYFAIR EXAMPLE")],
        "Encrypts letter pairs with a 5\u00d75 square (J = I). Letters only; padding X is left in when decrypting."),
    _mk("xor", "XOR (shown as hex)", "Classic", xor_cipher, [("key", "Key", "text", "key")],
        "XORs every byte with a repeating key. The encrypted text is written as hex."),
    _mk("morse", "Morse code", "Symbols", morse, help="Dots and dashes. Words are separated by ' / '."),
    _mk("a1z26", "A1Z26 (letters as numbers)", "Symbols", a1z26, help="A=1 ... Z=26."),
    _mk("nato", "NATO phonetic alphabet", "Symbols", nato, help="Alfa Bravo Charlie..."),
    _mk("polybius", "Polybius square", "Symbols", polybius, help="Each letter becomes its row and column (J = I)."),
    _mk("tap", "Tap code", "Symbols", tap_code, help="Row taps then column taps (C and K share a square)."),
    _mk("bacon", "Bacon cipher", "Symbols", bacon, help="Each letter becomes five A/B symbols."),
    _mk("leet", "Leetspeak", "Symbols", leet, help="Swaps letters for look-alike digits (decoding is a best guess)."),
    _mk("reverse", "Reverse text", "Symbols", reverse_text, help="Backwards."),
    _mk("reversewords", "Reverse each word", "Symbols", reverse_words, help="Every word backwards, in the same order."),
    _mk("upside", "Upside-down text", "Symbols", upside_down, help="Turns the text over."),
    _mk("braille", "Braille letters", "Symbols", braille, help="Unicode Braille patterns for a-z."),
    _mk("fancy", "Fancy Unicode letters", "Unicode", fancy,
        [("style", "Style", "choice", "Fullwidth", tuple(FANCY))], "Letters from other Unicode alphabets (bold, script, circled...)."),
    _mk("uescape", "Unicode escapes (\\u0041)", "Unicode", unicode_escape,
        help="\\uXXXX for every character (emoji as surrogate pairs). Also reads \\U0001F600, \\u{1F600} and \\xHH."),
    _mk("codepoints", "Unicode code points (U+0041)", "Unicode", code_points, help="U+0048 U+0069 ..."),
    _mk("punycode", "Punycode", "Unicode", punycode, help="How international domain names are written (xn--...)."),
    _mk("html", "HTML entities", "Encoding", html_text, help="&#233; &amp; &lt; ... Reads named entities too."),
    _mk("url", "URL encoding", "Encoding", url_text, help="%20 and friends."),
    _mk("base64", "Base64", "Encoding", b64, help="Also reads the URL-safe form."),
    _mk("base64url", "Base64 (URL-safe)", "Encoding", b64url, help="Base64 with - and _ and no padding."),
    _mk("base32", "Base32", "Encoding", b32),
    _mk("base58", "Base58", "Encoding", b58, help="The Bitcoin alphabet."),
    _mk("base85", "Base85", "Encoding", b85),
    _mk("ascii85", "Ascii85", "Encoding", a85),
    _mk("hex", "Hex (Base16)", "Encoding", hexa, help="Bytes as pairs of hex digits. Reads 0x.., \\x.. and spaced input."),
    _mk("binary", "Binary", "Encoding", binary, help="Bytes as eight 0/1 digits."),
    _mk("octal", "Octal", "Encoding", octal, help="Bytes as octal numbers."),
    _mk("decimal", "Decimal (ASCII codes)", "Encoding", decimal, help="Bytes as numbers 0-255."),
    _mk("qp", "Quoted-printable", "Encoding", quoted_printable, help="=C3=A9 style, used in e-mail."),
]
BY_ID = {c.id: c for c in CIPHERS}
GROUPS = ("Classic", "Transposition", "Symbols", "Unicode", "Encoding")


def cipher_by_name(name):
    for c in CIPHERS:
        if c.name == name or c.id == name:
            return c
    return None


def settings_for(cipher, given=None):
    """The settings of `cipher` filled from `given` ({key: value}) with its defaults for what is missing."""
    given = given or {}
    out = {}
    for p in cipher.params:
        out[p[0]] = given.get(p[0], p[3]) if str(given.get(p[0], "")).strip() != "" else p[3]
    return out


def run(cipher, text, decode, given=None):
    """Encrypt or decrypt `text` with `cipher`; raises DecryptError."""
    if isinstance(cipher, str):
        cipher = BY_ID[cipher]
    if text == "":
        return ""
    st = settings_for(cipher, given)
    try:
        return (cipher.decode if decode else cipher.encode)(text, **st)
    except DecryptError:
        raise
    except (ValueError, IndexError, KeyError, OverflowError, UnicodeError, binascii.Error) as e:
        raise DecryptError("That text doesn't work with %s." % cipher.name) from e


# ================================================================ guessing
ENGLISH = {"e": 12.7, "t": 9.06, "a": 8.17, "o": 7.51, "i": 6.97, "n": 6.75, "s": 6.33, "h": 6.09, "r": 5.99, "d": 4.25,
           "l": 4.03, "c": 2.78, "u": 2.76, "m": 2.41, "w": 2.36, "f": 2.23, "g": 2.02, "y": 1.97, "p": 1.93, "b": 1.49,
           "v": 0.98, "k": 0.77, "j": 0.15, "x": 0.15, "q": 0.1, "z": 0.07}
COMMON = frozenset("the be to of and a in that have i it for not on with he as you do at this but his by from they we say her "
                   "she or an will my one all would there their what so up out if about who get which go me when make can "
                   "like time no just him know take people into year your good some could them see other than then now "
                   "look only come its over think also back after use two how our work first well way even new want because "
                   "any these give day most us is are was were hello world secret message password".split())


def score(text):
    """How much `text` looks like normal readable text (0 = noise, 1 = very likely): printable characters, letter
    frequencies and common words."""
    if not text:
        return 0.0
    n = len(text)
    printable = sum(1 for c in text if c.isprintable() or c in "\n\t") / n
    if printable < 0.9:
        return printable * 0.2
    letters = [c for c in text.lower() if c in ENGLISH]
    if len(letters) < 3:
        return printable * 0.15
    counts = Counter(letters)
    total = len(letters)
    chi = sum((counts.get(c, 0) / total * 100 - f) ** 2 / f for c, f in ENGLISH.items())
    freq = 1.0 / (1.0 + chi / 60.0)
    words = re.findall(r"[a-z']+", text.lower())
    hits = sum(1 for w in words if w in COMMON)
    common = min(1.0, hits / max(1, len(words)) * 2.2) if words else 0.0
    spaces = text.count(" ") / n
    spacing = 1.0 if 0.08 <= spaces <= 0.30 else 0.5
    alpha_share = len(letters) / n
    return max(0.0, min(1.0, (0.45 * freq + 0.4 * common + 0.15 * spacing) * min(1.0, alpha_share * 1.6) * printable))


KEYLESS = ("base64", "base64url", "base32", "base58", "base85", "ascii85", "hex", "binary", "octal", "decimal", "url", "html",
           "qp", "uescape", "codepoints", "punycode", "morse", "a1z26", "nato", "polybius", "tap", "bacon", "braille",
           "rot13", "rot47", "rot5", "atbash", "leet", "reverse", "reversewords", "upside")


def crack_caesar(text):
    """All 25 shifts as [(shift, text, score)], best first."""
    out = []
    for k in range(1, 26):
        t = caesar(text, k, decode=True)
        out.append((k, t, score(t)))
    return sorted(out, key=lambda x: -x[2])


def guess(text, limit=8, depth=2):
    """Try every keyless decoding (and Caesar shifts, and one more layer on top of the best of those) and return the
    likeliest readings as [(how, text, score)], best first. `how` says what was undone, e.g. 'Base64 -> ROT13'."""
    text = text.strip("\n") if text else ""
    if not text.strip():
        return []
    found = {}

    def add(how, out):
        if out and out != text and out not in found:
            found[out] = (how, out, score(out))

    layer = [("", text)]
    for level in range(max(1, depth)):
        nxt = []
        for how, current in layer:
            for cid in KEYLESS:
                c = BY_ID[cid]
                try:
                    out = c.decode(current, **settings_for(c))
                except (DecryptError, ValueError, IndexError, KeyError, OverflowError, UnicodeError, binascii.Error):
                    continue
                if not out or out == current:
                    continue
                label = (how + " -> " if how else "") + c.name
                add(label, out)
                if score(out) < 0.55 and cid not in ("rot13", "rot47", "rot5", "atbash", "reverse", "reversewords", "leet", "upside", "braille"):
                    nxt.append((label, out))
            for k, t, s in crack_caesar(current)[:3]:
                label = (how + " -> " if how else "") + "Caesar (shift %d)" % k
                add(label, t)
        layer = nxt[:12]
        if not layer:
            break
    ranked = sorted(found.values(), key=lambda x: -x[2])
    return ranked[:limit]
