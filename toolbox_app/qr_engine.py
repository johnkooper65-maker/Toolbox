"""Read QR codes and barcodes from pictures (and live camera pictures) with the zxing-cpp reader."""
import re

import numpy as np

MAX_SIDE = 4000


class ScanError(Exception):
    pass


def _zx():
    try:
        import zxingcpp
        return zxingcpp
    except ImportError as e:
        raise ScanError("The barcode reader is missing from this copy of Toolbox. Run build.bat again (it installs "
                        "zxing-cpp).") from e


def _result(b):
    p = b.position
    pts = [(int(q.x), int(q.y)) for q in (p.top_left, p.top_right, p.bottom_right, p.bottom_left)]
    fmt = getattr(b.format, "name", str(b.format))
    text = b.text
    return {"text": text, "format": str(b.format), "format_id": fmt, "points": pts,
            "kind": classify(text, fmt)}


def classify(text, format_id=""):
    t = (text or "").strip()
    low = t.lower()
    if re.match(r"https?://\S+$", t, re.I):
        return "link"
    if low.startswith("wifi:"):
        return "wifi"
    if low.startswith("mailto:") or re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", t):
        return "email"
    if low.startswith("tel:") or re.fullmatch(r"\+?[\d\s().-]{7,20}", t) and format_id not in _PRODUCT:
        return "phone"
    if low.startswith(("sms:", "smsto:")):
        return "sms"
    if low.startswith("geo:"):
        return "location"
    if low.startswith("begin:vcard") or low.startswith("mecard:"):
        return "contact"
    if format_id in _PRODUCT:
        return "product"
    return "text"


_PRODUCT = {"EAN13", "EAN8", "UPCA", "UPCE", "ISBN", "EANUPC", "DataBar", "DataBarExpanded", "DataBarLimited", "Code128",
            "Code39", "Code93", "Codabar", "ITF"}


def _unescape(s):
    return re.sub(r"\\(.)", r"\1", s)


def parse_wifi(text):
    """{ssid, password, security, hidden} from a WIFI:T:WPA;S:name;P:pass;; code, or None."""
    if not (text or "").upper().startswith("WIFI:"):
        return None
    body = text[5:]
    fields = {}
    for m in re.finditer(r"([A-Za-z]):((?:\\.|[^;\\])*);", body):
        fields[m.group(1).upper()] = _unescape(m.group(2))
    if "S" not in fields:
        return None
    sec = fields.get("T", "") or "none"
    return {"ssid": fields["S"], "password": fields.get("P", ""), "security": "none" if sec.lower() == "nopass" else sec,
            "hidden": fields.get("H", "").lower() == "true"}


def safe_link(text):
    """True only for ordinary web links (so nothing odd is ever opened from a code)."""
    return bool(re.match(r"https?://[^\s]+$", (text or "").strip(), re.I))


def describe(r):
    """A one line description for the result list."""
    k = r["kind"]
    if k == "wifi":
        w = parse_wifi(r["text"])
        if w:
            return f"Wi-Fi network \"{w['ssid']}\"" + (f" ({w['security']})" if w["security"] != "none" else " (open)")
    return {"link": "Web link", "email": "Email address", "phone": "Phone number", "sms": "Text message",
            "location": "Location", "contact": "Contact card", "product": "Product / barcode"}.get(k, "Text")


def _variants(im):
    """The picture, then easier versions of it (when the first look finds nothing)."""
    from PIL import Image, ImageOps
    yield im
    g = ImageOps.autocontrast(im.convert("L"))
    yield g
    w, h = im.size
    if max(w, h) < 900:
        yield g.resize((w * 2, h * 2), Image.LANCZOS)
    if max(w, h) > 1600:
        s = 1200 / max(w, h)
        yield g.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
    yield g.point(lambda v: 255 if v > 128 else 0)


def scan_image(im, thorough=True):
    """Every code found in a PIL image (or a path): [{text, format, format_id, points, kind}]."""
    from PIL import Image
    zx = _zx()
    if isinstance(im, (str, bytes)) or hasattr(im, "__fspath__"):
        try:
            im = Image.open(im)
            im.load()
        except Exception as e:                                   # noqa: BLE001
            raise ScanError("That file couldn't be opened as a picture.") from e
    if max(im.size) > MAX_SIDE:
        s = MAX_SIDE / max(im.size)
        im = im.resize((max(1, int(im.size[0] * s)), max(1, int(im.size[1] * s))))
    im = im.convert("RGB")
    for v in (_variants(im) if thorough else [im]):
        try:
            found = zx.read_barcodes(np.asarray(v))
        except Exception:                                        # noqa: BLE001
            found = []
        if found:
            out, seen = [], set()
            for b in found:
                r = _result(b)
                key = (r["text"], r["format_id"])
                if key not in seen:
                    seen.add(key)
                    out.append(r)
            return out
    return []


def scan_array(arr):
    """Quick single look at a camera picture (H x W x 3 uint8)."""
    zx = _zx()
    try:
        found = zx.read_barcodes(arr)
    except Exception:                                            # noqa: BLE001
        return []
    out, seen = [], set()
    for b in found:
        r = _result(b)
        if (r["text"], r["format_id"]) not in seen:
            seen.add((r["text"], r["format_id"]))
            out.append(r)
    return out


def make_code(text, kind="QRCode", size=300):
    """A picture of a code (used by the tests, and handy for trying the scanner)."""
    zx = _zx()
    fmt = getattr(zx.BarcodeFormat, kind)
    from PIL import Image
    im = Image.fromarray(np.array(zx.write_barcode(fmt, text, width=size, height=size if kind == "QRCode" else size // 2)))
    return im.convert("RGB")


def draw_boxes(im, results, colour=(255, 64, 64)):
    from PIL import ImageDraw
    out = im.copy()
    d = ImageDraw.Draw(out)
    for r in results:
        pts = r["points"] + [r["points"][0]]
        d.line(pts, fill=colour, width=max(2, im.size[0] // 200))
    return out


# ------------------------------------------------------------------------------------------------ making codes
# (label shown to the person, zxing-cpp format name, short hint about what the code can hold)
GENERATE_KINDS = (
    ("QR code (any text or link)", "QRCode", "Any text, a web link, a Wi-Fi code..."),
    ("Code 128 barcode (any text)", "Code128", "Letters, numbers and symbols"),
    ("EAN-13 barcode (shop products)", "EAN13", "12 or 13 digits"),
    ("EAN-8 barcode (small products)", "EAN8", "7 or 8 digits"),
    ("UPC-A barcode (US products)", "UPCA", "11 or 12 digits"),
    ("Code 39 barcode", "Code39", "Capital letters, digits, space and - . $ / + %"),
    ("ITF barcode (boxes)", "ITF", "An even number of digits"),
    ("Codabar", "Codabar", "Digits and - $ : / . +, starting and ending with A, B, C or D"),
    ("Data Matrix (tiny square)", "DataMatrix", "Any text"),
    ("Aztec code", "Aztec", "Any text"),
    ("PDF417 (tall stacked code)", "PDF417", "Any text"),
)
KIND_IDS = tuple(k for _l, k, _h in GENERATE_KINDS)
_LINEAR = {"Code128", "EAN13", "EAN8", "UPCA", "Code39", "ITF", "Codabar"}
MAX_TEXT = 2000


def wifi_text(ssid, password="", security="WPA", hidden=False):
    """The text a Wi-Fi QR code carries, so a phone camera offers to join the network."""
    esc = lambda v: re.sub(r"([\\;,:\"])", r"\\\1", str(v))   # noqa: E731
    sec = "nopass" if not password else ("WEP" if security == "WEP" else "WPA")
    return f"WIFI:T:{sec};S:{esc(ssid)};" + (f"P:{esc(password)};" if password else "") + ("H:true;" if hidden else "") + ";"


def check_text(kind, text):
    """'' when `text` can be made into a `kind` code, otherwise a sentence saying what is wrong."""
    if kind not in KIND_IDS:
        return "That kind of code isn't available."
    if not text or not str(text).strip():
        return "Type what the code should say first."
    text = str(text)
    if len(text) > MAX_TEXT:
        return f"That is too long for a code (the most is about {MAX_TEXT} characters)."
    digits = text.isdigit()
    if kind == "EAN13" and not (digits and len(text) in (12, 13)):
        return "An EAN-13 barcode needs exactly 12 or 13 digits (numbers only)."
    if kind == "EAN8" and not (digits and len(text) in (7, 8)):
        return "An EAN-8 barcode needs exactly 7 or 8 digits (numbers only)."
    if kind == "UPCA" and not (digits and len(text) in (11, 12)):
        return "A UPC-A barcode needs exactly 11 or 12 digits (numbers only)."
    if kind == "ITF" and not (digits and len(text) % 2 == 0):
        return "An ITF barcode needs an even number of digits (numbers only)."
    if kind == "Code39" and not re.fullmatch(r"[A-Za-z0-9 .$/+%-]+", text):
        return "Code 39 can only hold letters, digits, space and - . $ / + %."
    if kind == "Codabar" and not re.fullmatch(r"[A-Da-d][0-9$:/.+-]*[A-Da-d]", text):
        return "Codabar must start and end with A, B, C or D, with digits and - $ : / . + in between."
    if kind == "Code128":
        try:
            text.encode("latin-1")
        except UnicodeEncodeError:
            return "Code 128 can't hold those characters. Use a QR code for emoji and other alphabets."
    return ""


def _render(zx, fmt, text, scale, hrt):
    if hasattr(zx, "create_barcode") and hasattr(zx, "write_barcode_to_image"):
        bc = zx.create_barcode(text, fmt)
        return np.array(zx.write_barcode_to_image(bc, scale=scale, add_hrt=hrt, add_quiet_zones=True))
    import warnings
    with warnings.catch_warnings():                              # older zxing-cpp only has the older function
        warnings.simplefilter("ignore")
        a = np.array(zx.write_barcode(fmt, text, width=0, height=0))
    return np.kron(a, np.ones((scale, scale), dtype=a.dtype)) if scale > 1 else a


def generate(text, kind="QRCode", target=360):
    """A PIL picture of the code (black on white, with the quiet border scanners need). Raises ScanError with a plain
    sentence when the text doesn't suit the kind of code."""
    from PIL import Image
    problem = check_text(kind, text)
    if problem:
        raise ScanError(problem)
    zx = _zx()
    fmt = getattr(zx.BarcodeFormat, kind)
    text = str(text)
    try:
        first = _render(zx, fmt, text, 1, kind in _LINEAR)
        scale = max(1, min(24, round(target / max(1, first.shape[1]))))
        if kind in _LINEAR:
            scale = max(scale, 2)
        arr = _render(zx, fmt, text, scale, kind in _LINEAR) if scale > 1 else first
    except ScanError:
        raise
    except Exception as e:                                       # noqa: BLE001
        raise ScanError("That text can't be made into this kind of code. Try another kind (a QR code takes anything).") from e
    im = Image.fromarray(arr).convert("RGB")
    return im
