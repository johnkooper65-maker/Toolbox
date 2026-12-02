"""EXIF engine: read what is written inside a picture (camera, settings, date, GPS location) and remove parts of it.

Removing is done on the file itself, not by saving the picture again: for a JPEG only the info blocks are rewritten and the
picture data is copied over untouched; for a PNG only the info chunks are dropped. So the picture stays exactly the same,
and that is checked (the result is decoded and compared pixel by pixel with the original) before the new file is kept.
JPEG and PNG can be changed; other kinds of picture can be read but not changed here.
No windows in here, so it can be tested on its own."""
import os
import struct
import zlib
from pathlib import Path

from PIL import ExifTags, Image

from toolbox_app.core import unique_path

READ_EXTS = (".jpg", ".jpeg", ".jfif", ".png", ".webp", ".tif", ".tiff", ".heic", ".heif")
EDIT_EXTS = (".jpg", ".jpeg", ".jfif", ".png")
EXIF_IFD, GPS_IFD = 0x8769, 0x8825
ORIENTATION = 0x0112
# what each option takes out
CAMERA_TAGS = {0x010F, 0x0110, 0x0131, 0x013B, 0x013C, 0x927C, 0xA420, 0xA430, 0xA431, 0xA432, 0xA433, 0xA434, 0xA435,
               0xA404, 0xC62F, 0xC62E, 0x9286}
DATE_TAGS = {0x0132, 0x9003, 0x9004, 0x9010, 0x9011, 0x9012, 0x9290, 0x9291, 0x9292}
GROUP_OF = {}
for _t in (0x010F, 0x0110, 0x0131, 0x013B, 0x013C, 0xA431, 0xA433, 0xA434, 0xA435, 0xA432, 0xA430, 0xC62F, 0x927C):
    GROUP_OF[_t] = "Camera and lens"
for _t in (0x9003, 0x9004, 0x0132, 0x9010, 0x9011, 0x9012, 0x9290, 0x9291, 0x9292):
    GROUP_OF[_t] = "Date and time"
for _t in (0x829A, 0x829D, 0x8827, 0x920A, 0x9209, 0x9204, 0x9207, 0x9208, 0xA402, 0xA403, 0x9202, 0x9201, 0x9203, 0xA406,
           0xA408, 0xA409, 0xA40A, 0xA401, 0xA407, 0x8822, 0x9205, 0x9206, 0xA217, 0xA20E, 0xA20F, 0xA210, 0xA405, 0xA40C):
    GROUP_OF[_t] = "How it was shot"
GROUP_ORDER = ("Location", "Camera and lens", "Date and time", "How it was shot", "Picture", "Other")


class ExifError(Exception):
    """A problem that is worth showing to the person as it is written."""


# ---------------------------------------------------------------------------------------------- reading
def _fmt(value):
    if isinstance(value, bytes):
        text = value.split(b"\x00")[0]
        try:
            s = text.decode("utf-8")
            if s and s.isprintable():
                return s
        except UnicodeDecodeError:
            pass
        return f"({len(value)} bytes of data)"
    if isinstance(value, (tuple, list)):
        return ", ".join(_fmt(v) for v in value)
    if hasattr(value, "numerator") and hasattr(value, "denominator"):
        try:
            f = float(value)
        except (ZeroDivisionError, ValueError):
            return str(value)
        return f"{f:.6g}"
    return str(value).strip("\x00 ")


def _dms(parts, ref):
    try:
        d, m, s = (float(x) for x in parts)
    except (TypeError, ValueError):
        return None
    v = d + m / 60 + s / 3600
    return -v if str(ref).upper() in ("S", "W") else v


def read(path):
    """What is inside the picture: {"path", "format", "size": (w, h), "editable", "groups": {name: [(label, value)]},
    "gps": (lat, lon) or None, "has_location", "has_camera", "has_date", "has_any"}. Raises ExifError."""
    path = Path(path)
    try:
        try:
            from pillow_heif import register_heif_opener
            register_heif_opener()
        except Exception:                                   # noqa: BLE001
            pass
        im = Image.open(path)
        im.load()
    except Exception as exc:                                # noqa: BLE001
        raise ExifError("I can't open that picture.") from exc
    out = {"path": str(path), "format": im.format or path.suffix.lstrip(".").upper(), "size": im.size,
           "editable": path.suffix.lower() in EDIT_EXTS and (im.format in ("JPEG", "PNG")), "groups": {g: [] for g in GROUP_ORDER},
           "gps": None, "has_location": False, "has_camera": False, "has_date": False, "has_any": False}
    out["groups"]["Picture"].append(("Size", f"{im.width} x {im.height} pixels"))
    out["groups"]["Picture"].append(("File size", f"{path.stat().st_size:,} bytes"))
    ex = im.getexif()
    names = ExifTags.TAGS
    def put(tag, value, group=None):
        label = names.get(tag, f"Tag 0x{tag:04X}")
        out["groups"][group or GROUP_OF.get(tag, "Other")].append((label, _fmt(value)))
    for tag, value in ex.items():
        if tag in (EXIF_IFD, GPS_IFD, 0xA005):
            continue
        put(tag, value, "Picture" if tag in (0x0112, 0x011A, 0x011B, 0x0128, 0x0213, 0x8773) else None)
    try:
        sub = ex.get_ifd(EXIF_IFD)
    except Exception:                                       # noqa: BLE001
        sub = {}
    for tag, value in sub.items():
        if tag in (0xA005,):
            continue
        put(tag, value, "Picture" if tag in (0xA001, 0xA002, 0xA003, 0x9101, 0x9000, 0xA000) else None)
    try:
        gps = ex.get_ifd(GPS_IFD)
    except Exception:                                       # noqa: BLE001
        gps = {}
    if gps:
        out["has_location"] = True
        for tag, value in gps.items():
            out["groups"]["Location"].append((ExifTags.GPSTAGS.get(tag, f"Tag 0x{tag:04X}"), _fmt(value)))
        lat = _dms(gps.get(2), gps.get(1)) if gps.get(2) else None
        lon = _dms(gps.get(4), gps.get(3)) if gps.get(4) else None
        if lat is not None and lon is not None:
            out["gps"] = (round(lat, 6), round(lon, 6))
            out["groups"]["Location"].insert(0, ("Position", f"{lat:.6f}, {lon:.6f}"))
    for key, text in sorted(im.info.items(), key=lambda kv: str(kv[0])):
        if isinstance(key, str) and key not in ("exif", "icc_profile", "dpi", "jfif", "jfif_version", "jfif_unit",
                                               "jfif_density", "progressive", "progression", "adobe", "adobe_transform",
                                               "photoshop", "transparency", "gamma", "srgb", "chromaticity", "interlace",
                                               "loop", "duration", "background", "version", "extension", "timestamp",
                                               "aspect", "compression", "dpi", "xmp"):
            if isinstance(text, (str, bytes)) and text:
                out["groups"]["Other"].append((key, _fmt(text)[:300]))
        elif key == "xmp" and text:
            out["groups"]["Other"].append(("XMP info", f"{len(text)} bytes (can hold camera, location and edit history)"))
    tags = set(ex.keys()) | set(sub.keys())
    out["has_camera"] = bool(tags & CAMERA_TAGS)
    out["has_date"] = bool(tags & DATE_TAGS)
    out["groups"] = {g: rows for g, rows in out["groups"].items() if rows}
    out["has_any"] = bool(out["has_location"] or out["has_camera"] or out["has_date"] or tags - {ORIENTATION}
                          or out["groups"].get("Other"))
    return out


def osm_link(gps):
    return f"https://www.openstreetmap.org/?mlat={gps[0]}&mlon={gps[1]}#map=15/{gps[0]}/{gps[1]}"


# ---------------------------------------------------------------------------------------------- changing the info
def clean_exif(exif, location=False, camera=False, date=False, everything=False):
    """A new Exif object without the chosen parts. The way the picture is turned (Orientation) always stays, so it is
    still shown the right way up."""
    new = Image.Exif()
    if everything:
        if exif.get(ORIENTATION):
            new[ORIENTATION] = exif[ORIENTATION]
        return new
    drop = set()
    if camera:
        drop |= CAMERA_TAGS
    if date:
        drop |= DATE_TAGS
    for tag, value in exif.items():
        if tag in (EXIF_IFD, GPS_IFD) or tag in drop:
            continue
        new[tag] = value
    try:
        sub = exif.get_ifd(EXIF_IFD)
    except Exception:                                       # noqa: BLE001
        sub = {}
    kept = {t: v for t, v in sub.items() if t not in drop}
    if kept:
        target = new.get_ifd(EXIF_IFD)
        target.update(kept)
        new[EXIF_IFD] = target
    if not location:
        try:
            gps = exif.get_ifd(GPS_IFD)
        except Exception:                                   # noqa: BLE001
            gps = {}
        if gps:
            target = new.get_ifd(GPS_IFD)
            target.update(gps)
            new[GPS_IFD] = target
    return new


def _jpeg_strip(data, location, camera, date, everything):
    if not data.startswith(b"\xff\xd8"):
        raise ExifError("That isn't a JPEG file.")
    out = [b"\xff\xd8"]
    pos = 2
    n = len(data)
    wrote_exif = False
    while pos + 4 <= n:
        if data[pos] != 0xFF:
            break
        marker = data[pos + 1]
        if marker == 0xFF:
            pos += 1
            continue
        if marker == 0xDA:                                    # start of the picture data: copy everything from here
            break
        if marker in (0x01,) or 0xD0 <= marker <= 0xD9:
            out.append(data[pos:pos + 2])
            pos += 2
            continue
        length = struct.unpack(">H", data[pos + 2:pos + 4])[0]
        seg = data[pos:pos + 2 + length]
        body = seg[4:]
        pos += 2 + length
        if marker == 0xE1 and body.startswith(b"Exif\x00\x00"):
            ex = Image.Exif()
            ex.load(body)
            new = clean_exif(ex, location, camera, date, everything)
            blob = new.tobytes() if len(new) or new.get_ifd(EXIF_IFD) or new.get_ifd(GPS_IFD) else b""
            if blob:
                if len(blob) + 2 > 0xFFFF:
                    raise ExifError("The info block is too big to rewrite.")
                out.append(b"\xff\xe1" + struct.pack(">H", len(blob) + 2) + blob)
                wrote_exif = True
            continue
        if marker == 0xE1 and body.startswith(b"http://ns.adobe.com/xap/1.0/"):
            continue                                          # XMP can repeat the location and camera: it goes too
        if marker == 0xED and body.startswith(b"Photoshop 3.0"):
            continue                                          # IPTC / Photoshop info (captions, places, names)
        if marker == 0xFE:                                    # comments
            continue
        out.append(seg)
    out.append(data[pos:])
    if not wrote_exif and not everything:
        pass
    return b"".join(out)


def _png_chunks(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ExifError("That isn't a PNG file.")
    pos = 8
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        ctype = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        yield ctype, body
        pos += 12 + length
        if ctype == b"IEND":
            break


def _png_chunk(ctype, body):
    return struct.pack(">I", len(body)) + ctype + body + struct.pack(">I", zlib.crc32(ctype + body) & 0xFFFFFFFF)


def _png_strip(data, location, camera, date, everything):
    out = [b"\x89PNG\r\n\x1a\n"]
    for ctype, body in _png_chunks(data):
        if ctype in (b"tEXt", b"zTXt", b"iTXt"):
            continue                                          # text notes (software, comments, XMP)
        if ctype == b"eXIf":
            ex = Image.Exif()
            ex.load(body)
            new = clean_exif(ex, location, camera, date, everything)
            blob = new.tobytes()[6:] if (len(new) or new.get_ifd(EXIF_IFD) or new.get_ifd(GPS_IFD)) else b""
            if blob:
                out.append(_png_chunk(b"eXIf", blob))
            continue
        out.append(_png_chunk(ctype, body))
    return b"".join(out)


def same_pixels(a, b):
    """True when two picture files show exactly the same pixels."""
    try:
        with Image.open(a) as x, Image.open(b) as y:
            x.load()
            y.load()
            if x.size != y.size:
                return False
            return x.convert("RGBA").tobytes() == y.convert("RGBA").tobytes()
    except Exception:                                         # noqa: BLE001
        return False


def strip_bytes(data, kind, location=False, camera=False, date=False, everything=False):
    if kind == "JPEG":
        return _jpeg_strip(data, location, camera, date, everything)
    if kind == "PNG":
        return _png_strip(data, location, camera, date, everything)
    raise ExifError("Only JPEG and PNG pictures can be changed here.")


def output_path(src, where="suffix", out_dir=None):
    src = Path(src)
    if where == "replace":
        return src
    if where == "folder" and out_dir:
        return unique_path(Path(out_dir), src.stem + "_clean", src.suffix)
    return unique_path(src.parent, src.stem + "_clean", src.suffix)


def strip_file(src, *, location=True, camera=False, date=False, everything=False, where="suffix", out_dir=None):
    """Remove the chosen parts of the info from a picture file. Returns {"dst", "before", "after", "removed": [...]}.
    The picture itself is not touched (checked). Raises ExifError."""
    src = Path(src)
    if not (location or camera or date or everything):
        raise ExifError("Tick what to remove first.")
    if not src.is_file():
        raise ExifError("The file is no longer there.")
    data = src.read_bytes()
    kind = "JPEG" if data[:2] == b"\xff\xd8" else "PNG" if data[:8] == b"\x89PNG\r\n\x1a\n" else None
    if kind is None:
        raise ExifError("Only JPEG and PNG pictures can be changed here.")
    before = read(src)
    new = strip_bytes(data, kind, location, camera, date, everything)
    dst = output_path(src, where, out_dir)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tbtmp")
    try:
        tmp.write_bytes(new)
        if not same_pixels(src, tmp):
            raise ExifError("The picture would have changed, so nothing was written.")
        check = read(tmp)
        if (location or everything) and check["has_location"]:
            raise ExifError("The location is still in the file, so nothing was written.")
        os.replace(tmp, dst)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    removed = []
    if before["has_location"] and (location or everything):
        removed.append("location")
    if before["has_camera"] and (camera or everything):
        removed.append("camera and lens")
    if before["has_date"] and (date or everything):
        removed.append("date and time")
    return {"dst": dst, "before": len(data), "after": dst.stat().st_size, "removed": removed}


def list_pictures(folder, editable_only=False):
    exts = EDIT_EXTS if editable_only else READ_EXTS
    return sorted(p for p in Path(folder).rglob("*") if p.is_file() and p.suffix.lower() in exts)
