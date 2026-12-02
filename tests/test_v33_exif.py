import os, sys, tempfile
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
from PIL import Image, ImageDraw, PngImagePlugin
from toolbox_app import exif_engine as xe
fails = []
def check(c, m, extra=""):
    if not c: fails.append(m); print("FAIL", m, extra)
d = Path(tempfile.mkdtemp())
img = Image.new("RGB", (240, 160), (30, 90, 160)); dr = ImageDraw.Draw(img)
for i in range(0, 240, 8): dr.line([(i, 0), (240 - i, 160)], fill=(255 - i, i, 128))
def exif_obj():
    ex = Image.Exif()
    ex[0x010F] = "Canon"; ex[0x0110] = "EOS R5"; ex[0x0131] = "Firmware 1.2"; ex[0x0112] = 6; ex[0x013B] = "Joe"
    sub = ex.get_ifd(0x8769)
    sub[0x9003] = "2024:01:02 03:04:05"; sub[0xA434] = "RF 24-70mm"; sub[0xA431] = "SERIAL123"; sub[0x829A] = 0.01; sub[0x8827] = 400
    gps = ex.get_ifd(0x8825)
    gps[1] = "N"; gps[2] = (52.0, 22.0, 12.0); gps[3] = "E"; gps[4] = (4.0, 53.0, 24.0)
    return ex
jp = d / "photo.jpg"; img.save(jp, quality=90, exif=exif_obj())
r = xe.read(jp)
check(r["format"] == "JPEG" and r["editable"] and r["has_location"] and r["has_camera"] and r["has_date"] and r["has_any"], "read flags", r)
check(r["gps"] and abs(r["gps"][0] - 52.37) < .01 and abs(r["gps"][1] - 4.89) < .01, "gps decimal", r["gps"])
groups = r["groups"]
check(set(groups) >= {"Location", "Camera and lens", "Date and time", "How it was shot", "Picture"}, "groups", list(groups))
check(("Make", "Canon") in groups["Camera and lens"] and ("Model", "EOS R5") in groups["Camera and lens"], "camera rows")
check(any(l == "Position" for l, v in groups["Location"]), "position row")
check("openstreetmap.org" in xe.osm_link(r["gps"]) and "52.37" in xe.osm_link(r["gps"]), "map link")
# location only
o1 = xe.strip_file(jp, location=True, where="folder", out_dir=d / "o")
rr = xe.read(o1["dst"])
check(not rr["has_location"] and rr["has_camera"] and rr["has_date"], "location only: camera and date stay", rr["groups"].keys())
check(xe.same_pixels(jp, o1["dst"]), "pixels identical")
check(o1["dst"].read_bytes()[2:] != b"" and o1["removed"] == ["location"], "removed list", o1["removed"])
# the picture data is byte-for-byte the same (everything after the info blocks)
a, b = jp.read_bytes(), o1["dst"].read_bytes()
check(a[a.index(b"\xff\xda"):] == b[b.index(b"\xff\xda"):], "scan data copied untouched")
# camera
o2 = xe.strip_file(jp, location=False, camera=True, where="folder", out_dir=d / "o")
r2 = xe.read(o2["dst"])
check(r2["has_location"] and not r2["has_camera"] and r2["has_date"], "camera only", r2["groups"].keys())
check("Make" not in [l for l, _ in r2["groups"].get("Camera and lens", [])] and "LensModel" not in [l for l, _ in r2["groups"].get("Camera and lens", [])], "no make/lens rows")
check(any(l == "Orientation" and v == "6" for l, v in r2["groups"]["Picture"]), "orientation kept", r2["groups"]["Picture"])
# date
o3 = xe.strip_file(jp, location=False, date=True, where="folder", out_dir=d / "o")
r3 = xe.read(o3["dst"]); check(not r3["has_date"] and r3["has_camera"] and r3["has_location"], "date only")
check(any(l == "ExposureTime" for g in r3["groups"].values() for l, _ in g), "shot settings stay")
# everything
o4 = xe.strip_file(jp, everything=True, where="folder", out_dir=d / "o")
r4 = xe.read(o4["dst"])
check(not r4["has_location"] and not r4["has_camera"] and not r4["has_date"], "everything", r4["groups"].keys())
check(any(l == "Orientation" for l, v in r4["groups"]["Picture"]), "orientation still kept with everything")
check(xe.same_pixels(jp, o4["dst"]) and set(o4["removed"]) == {"location", "camera and lens", "date and time"}, "everything: pixels same, removed list", o4["removed"])
check(o4["after"] < o4["before"], "smaller")
# default naming next to the original, no overwrite
o5 = xe.strip_file(jp, location=True); o6 = xe.strip_file(jp, location=True)
check(o5["dst"].name == "photo_clean.jpg" and o6["dst"].name == "photo_clean (2).jpg" and jp.exists(), "naming", (o5["dst"].name, o6["dst"].name))
# replace
cp = d / "rep.jpg"; cp.write_bytes(jp.read_bytes())
o7 = xe.strip_file(cp, location=True, where="replace"); check(o7["dst"] == cp and not xe.read(cp)["has_location"] and not list(d.glob("*.tbtmp")), "replace in place")
# XMP / comment / IPTC removal inside a JPEG
raw = jp.read_bytes()
xmp = b"http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta>gps 52.1</x:xmpmeta>"
seg = b"\xff\xe1" + (len(xmp) + 2).to_bytes(2, "big") + xmp
com = b"\xff\xfe" + (len(b"secret note") + 2).to_bytes(2, "big") + b"secret note"
dirty = d / "dirty.jpg"; dirty.write_bytes(raw[:2] + seg + com + raw[2:])
od = xe.strip_file(dirty, location=True, where="folder", out_dir=d / "o")
check(b"xmpmeta" not in od["dst"].read_bytes() and b"secret note" not in od["dst"].read_bytes(), "xmp and comments go too")
check(xe.same_pixels(dirty, od["dst"]), "still same pixels")
# PNG
ex = exif_obj()
pi = PngImagePlugin.PngInfo(); pi.add_text("Software", "SomeEditor"); pi.add_text("Comment", "taken at home")
png = d / "p.png"; img.save(png, exif=ex, pnginfo=pi)
rp = xe.read(png)
check(rp["format"] == "PNG" and rp["editable"] and rp["has_location"], "png read", rp["groups"].keys())
p1 = xe.strip_file(png, location=True, where="folder", out_dir=d / "o")
rp1 = xe.read(p1["dst"]); check(not rp1["has_location"] and rp1["has_camera"], "png location removed, camera stays", rp1["groups"].keys())
check(b"taken at home" not in p1["dst"].read_bytes() and xe.same_pixels(png, p1["dst"]), "png text removed, pixels same")
p2 = xe.strip_file(png, everything=True, where="folder", out_dir=d / "o")
rp2 = xe.read(p2["dst"])
check(not rp2["has_camera"] and not rp2["has_location"] and not rp2["has_date"] and b"SomeEditor" not in p2["dst"].read_bytes() and xe.same_pixels(png, p2["dst"]), "png everything")
# a PNG with transparency keeps it
tr = Image.new("RGBA", (50, 50), (255, 0, 0, 0)); tr.putpixel((5, 5), (0, 255, 0, 255)); tp = d / "t.png"; tr.save(tp, exif=exif_obj())
tp2 = xe.strip_file(tp, location=True, where="folder", out_dir=d / "o"); check(xe.same_pixels(tp, tp2["dst"]) and Image.open(tp2["dst"]).mode == "RGBA", "png alpha kept")
# nothing to change / refused
check(xe.read(xe.strip_file(Image.new("RGB", (4, 4)).save(d / "plain.jpg") or d / "plain.jpg", location=True)["dst"])["has_any"] is False, "a picture without info works")
try: xe.strip_file(jp); xe.strip_file(jp, location=False); check(False, "nothing ticked")
except xe.ExifError: pass
wp = d / "w.webp"; img.save(wp)
rw = xe.read(wp); check(rw["format"] == "WEBP" and not rw["editable"], "webp can be read, not changed")
try: xe.strip_file(wp, location=True); check(False, "webp refused")
except xe.ExifError as e: check("JPEG and PNG" in str(e), "message")
(d / "bad.jpg").write_bytes(b"not a jpeg")
try: xe.read(d / "bad.jpg"); check(False, "bad read")
except xe.ExifError: pass
try: xe.strip_file(d / "bad.jpg", location=True); check(False, "bad strip")
except xe.ExifError: pass
try: xe.strip_file(d / "gone.jpg", location=True); check(False, "missing")
except xe.ExifError: pass
check(not list(d.rglob("*.tbtmp")), "no temp files")
check(sorted(p.name for p in xe.list_pictures(d, editable_only=True) if p.parent == d)[:2] == ["bad.jpg", "dirty.jpg"], "list")
print("FAILED" if fails else "OK exif", len(fails)); sys.exit(1 if fails else 0)
