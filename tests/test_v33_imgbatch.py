import os, sys, tempfile
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
from PIL import Image, ImageDraw
from toolbox_app import imgbatch_engine as ie
from toolbox_app.core import Cancelled
import threading
fails = []
def check(c, m, extra=""):
    if not c: fails.append(m); print("FAIL", m, extra)
def raises(fn, *a, **k):
    try: fn(*a, **k)
    except ie.BatchError as e: return str(e)
    return None
d = Path(tempfile.mkdtemp())
img = Image.new("RGB", (400, 300), (30, 90, 160)); dr = ImageDraw.Draw(img)
for i in range(0, 400, 10): dr.line([(i, 0), (400 - i, 300)], fill=(255 - i // 2, i // 2, 128))
dr.rectangle([0, 0, 40, 300], fill=(255, 0, 0)); dr.rectangle([360, 0, 400, 300], fill=(0, 255, 0))   # left red, right green
jp = d / "a.jpg"; img.save(jp, quality=95)
# normalize
check(raises(ie.normalize, {}) is not None, "nothing switched on refused")
o = ie.normalize({"crop": True, "ratio": "1:1"}); check(o["ratio_w"] == 1 and o["ratio_h"] == 1, "1:1 ratio", o)
check(raises(ie.normalize, {"crop": True, "ratio": "custom", "ratio_w": "x", "ratio_h": 2}), "custom text refused")
check(raises(ie.normalize, {"crop": True, "ratio": "custom", "ratio_w": 0, "ratio_h": 2}), "custom zero refused")
o = ie.normalize({"crop": True, "ratio": "custom", "ratio_w": "5", "ratio_h": "4"}); check((o["ratio_w"], o["ratio_h"]) == (5, 4), "custom ok")
check(raises(ie.normalize, {"resize": True, "mode": "percent", "percent": 0}), "percent 0 refused")
check(raises(ie.normalize, {"resize": True, "mode": "fit", "width": 0, "height": 10}), "width 0 refused")
check(raises(ie.normalize, {"resize": True, "mode": "fit", "width": 999999, "height": 10}), "huge refused")
check(raises(ie.normalize, {"resize": True, "mode": "height", "width": "abc", "height": 10}), "text width refused")
check(raises(ie.normalize, {"format": "JPEG", "quality": 0}), "quality 0 refused")
check(raises(ie.normalize, {"format": "JPEG", "target_kb": 2}), "target 2KB refused")
check(raises(ie.normalize, {"format": "XYZ"}), "bad format refused")
o = ie.normalize({"format": "PNG", "suffix": 'a/b:"c'}); check(o["suffix"] == "abc", "suffix sanitized", o["suffix"])
# crop
im = Image.open(jp)
c = ie.crop_to_ratio(im, 1, 1); check(c.size == (300, 300), "1:1 crop of 400x300", c.size)
c = ie.crop_to_ratio(im, 16, 9); check(c.size == (400, 225), "16:9", c.size)
c = ie.crop_to_ratio(im, 9, 16); check(c.size[1] == 300 and abs(c.size[0] - 169) <= 1, "9:16", c.size)
c = ie.crop_to_ratio(im, 1, 1, "left"); px = c.getpixel((5, 150)); check(px[0] > 200 and px[1] < 60, "left anchor keeps the red edge", px)
c = ie.crop_to_ratio(im, 1, 1, "right"); px = c.getpixel((c.width - 5, 150)); check(px[1] > 200 and px[0] < 60, "right anchor keeps the green edge", px)
c = ie.crop_to_ratio(im, 4, 3); check(c.size == (400, 300), "same ratio unchanged")
c = ie.crop_to_ratio(im.rotate(90, expand=True), 1, 1, "top"); check(c.size == (300, 300), "portrait top")
# new_size
base = dict(ie.DEFAULTS, resize=True)
check(ie.new_size((400, 300), dict(base, mode="percent", percent=50)) == (200, 150), "50%")
check(ie.new_size((400, 300), dict(base, mode="percent", percent=200)) == (800, 600), "200%")
check(ie.new_size((400, 300), dict(base, mode="fit", width=200, height=200)) == (200, 150), "fit")
check(ie.new_size((400, 300), dict(base, mode="fit", width=2000, height=2000)) == (400, 300), "fit no upscale")
check(ie.new_size((400, 300), dict(base, mode="fit", width=800, height=800, upscale=True)) == (800, 600), "fit upscale")
check(ie.new_size((400, 300), dict(base, mode="width", width=100)) == (100, 75), "width")
check(ie.new_size((400, 300), dict(base, mode="height", height=60)) == (80, 60), "height")
check(ie.new_size((400, 300), dict(base, mode="width", width=1000)) == (400, 300), "width no upscale")
check(ie.new_size((400, 300), dict(base, mode="fill", width=50, height=50)) == (50, 50), "fill")
check(raises(ie.new_size, (20000, 20000), dict(base, mode="percent", percent=1000)), "too big after resize refused")
# process: crop + resize + convert
o = ie.normalize({"crop": True, "ratio": "1:1", "resize": True, "mode": "fit", "width": 100, "height": 100, "format": "PNG"})
r = ie.process_file(jp, o); out = Image.open(r["dst"])
check(r["dst"].name == "a_edit.png" and out.size == (100, 100) and out.format == "PNG", "crop+resize+png", (r["dst"].name, out.size, out.format))
check(jp.exists() and Image.open(jp).size == (400, 300), "original untouched")
r2 = ie.process_file(jp, o); check(r2["dst"] != r["dst"] and r2["dst"].exists() and r["dst"].exists(), "second run does not overwrite", r2["dst"].name)
# fill
o = ie.normalize({"resize": True, "mode": "fill", "width": 64, "height": 64})
r = ie.process_file(jp, o); check(Image.open(r["dst"]).size == (64, 64), "fill 64x64")
# formats
for fmt, ext, name in (("WEBP", ".webp", "WEBP"), ("BMP", ".bmp", "BMP"), ("TIFF", ".tif", "TIFF"), ("JPEG", ".jpg", "JPEG"), ("PNG", ".png", "PNG")):
    o = ie.normalize({"format": fmt, "where": "folder", "out_dir": str(d / "fmt")})
    r = ie.process_file(jp, o); check(r["dst"].suffix == ext and Image.open(r["dst"]).format == name, f"convert {fmt}", r["dst"].name)
check(len(list((d / "fmt").iterdir())) == 5, "folder gets 5 files")
# keep format
png = d / "b.png"; img.save(png)
o = ie.normalize({"resize": True, "mode": "percent", "percent": 25})
r = ie.process_file(png, o); check(Image.open(r["dst"]).format == "PNG" and Image.open(r["dst"]).size == (100, 75), "keep png")
r = ie.process_file(jp, o); check(Image.open(r["dst"]).format == "JPEG" and Image.open(r["dst"]).size == (100, 75), "keep jpeg")
# transparency to jpeg -> white
tr = d / "t.png"; Image.new("RGBA", (30, 30), (0, 0, 0, 0)).save(tr)
o = ie.normalize({"format": "JPEG"}); r = ie.process_file(tr, o)
check(Image.open(r["dst"]).convert("RGB").getpixel((5, 5))[0] > 240, "transparent becomes white")
o = ie.normalize({"format": "JPEG", "background": "#000000"}); r = ie.process_file(tr, o)
check(Image.open(r["dst"]).convert("RGB").getpixel((5, 5))[0] < 15, "transparent becomes chosen colour")
o = ie.normalize({"format": "PNG", "resize": True, "mode": "percent", "percent": 100}); r = ie.process_file(tr, o)
check(Image.open(r["dst"]).mode == "RGBA" and Image.open(r["dst"]).getpixel((5, 5))[3] == 0, "png keeps transparency")
# exif orientation applied + exif kept
ex = Image.Exif(); ex[0x0112] = 6; ex[0x010F] = "Canon"
ori = d / "o.jpg"; Image.new("RGB", (200, 100), (10, 200, 10)).save(ori, exif=ex)
o = ie.normalize({"resize": True, "mode": "percent", "percent": 50}); r = ie.process_file(ori, o)
out = Image.open(r["dst"]); check(out.size == (50, 100), "turned upright (portrait) before resizing", out.size)
check(out.getexif().get(0x0112, 1) == 1, "orientation reset", out.getexif().get(0x0112))
check(out.getexif().get(0x010F) == "Canon", "camera info kept")
o = ie.normalize({"resize": True, "mode": "percent", "percent": 50, "keep_info": False}); r = ie.process_file(ori, o)
check(not Image.open(r["dst"]).getexif().get(0x010F), "info dropped when asked")
# target size
big = d / "big.jpg"; Image.effect_noise((1200, 900), 60).convert("RGB").save(big, quality=95)
raw = big.stat().st_size
o = ie.normalize({"format": "JPEG", "quality": 95, "target_kb": 200}); r = ie.process_file(big, o)
check(r["after"] <= 200 * 1024 and r["after"] > 60 * 1024, "target 200 KB met and not wasteful", (raw, r["after"], r["quality"]))
check(r["dst"].stat().st_size == r["after"], "size reported matches file")
o = ie.normalize({"format": "JPEG", "quality": 95, "target_kb": 5000}); r = ie.process_file(big, o)
check(r["after"] <= 5000 * 1024 and r["quality"] == 95, "already under target keeps quality", r["quality"])
o = ie.normalize({"format": "WEBP", "quality": 90, "target_kb": 500}); r = ie.process_file(big, o)
check(r["after"] <= 500 * 1024 and Image.open(r["dst"]).format == "WEBP", "webp target", r["after"])
o = ie.normalize({"format": "JPEG", "quality": 90, "target_kb": 5}); msg = raises(ie.process_file, big, o)
check(msg and "KB" in msg, "impossible target explained", msg)
check(not list(d.glob("*.tbtmp")), "no temp files left")
# replace
rp = d / "rep.jpg"; img.save(rp, quality=95); before = rp.stat().st_size
o = ie.normalize({"resize": True, "mode": "percent", "percent": 50, "where": "replace"}); r = ie.process_file(rp, o)
check(r["dst"] == rp and Image.open(rp).size == (200, 150) and rp.stat().st_size != before, "replace overwrites")
rp2 = d / "rep2.png"; img.save(rp2)
o = ie.normalize({"format": "JPEG", "where": "replace"}); r = ie.process_file(rp2, o)
check(r["dst"].suffix == ".jpg" and rp2.exists(), "replace with other format makes new file, keeps old")
# errors
bad = d / "bad.jpg"; bad.write_bytes(b"not a picture")
check(raises(ie.process_file, bad, ie.normalize({"format": "PNG"})), "bad picture explained")
check(raises(ie.process_file, d / "nope.jpg", ie.normalize({"format": "PNG"})), "missing picture explained")
ev = threading.Event(); ev.set()
try: ie.process_file(jp, ie.normalize({"format": "PNG"}), cancel=ev); check(False, "cancel raises")
except Cancelled: pass
# preview + list
shown, size, px = ie.preview(jp, ie.normalize({"crop": True, "ratio": "16:9", "format": "JPEG", "quality": 50}), 100)
check(max(shown.size) <= 100 and px == (400, 225) and size > 0, "preview", (shown.size, size, px))
sub = d / "sub"; sub.mkdir(); (sub / "x.png").write_bytes(png.read_bytes()); (sub / "y.txt").write_text("hi")
names = [p.name for p in ie.list_pictures(d)]
check("x.png" in names and "y.txt" not in names and "a.jpg" in names, "list_pictures recursive", names)
# animated gif refused
gif = d / "g.gif"; fr = [Image.new("RGB", (20, 20), (i * 40, 0, 0)) for i in range(4)]; fr[0].save(gif, save_all=True, append_images=fr[1:], duration=50, loop=0)
check(raises(ie.process_file, gif, ie.normalize({"resize": True, "mode": "percent", "percent": 50})), "animated gif refused")
print("FAILS:", fails)
