import os, sys, tempfile, io, threading, tarfile, zipfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from PIL import Image, ImageCms
from toolbox_app import compress_engine as ce
from toolbox_app.core import Cancelled
assert ce.engines() == {"png": True, "jpeg": True}, ce.engines()
d = Path(tempfile.mkdtemp())
def gradient(size=(300, 200), alpha=False):
    im = Image.new("RGBA" if alpha else "RGB", size)
    px = im.load()
    for x in range(size[0]):
        for y in range(size[1]):
            px[x, y] = ((x * 3) % 256, (y * 5) % 256, (x + y) % 256) + ((200,) if alpha else ())
    return im
# ---- PNG: smaller, identical, all efforts, alpha, palette
png = d / "a.png"; gradient().save(png, compress_level=1)
for eff in ("quick", "balanced", "max"):
    r = ce.compress_picture(png, where="folder", out_dir=d / f"o_{eff}", effort=eff)
    assert r["status"] == "ok" and r["after"] < r["before"], (eff, r)
    assert Image.open(r["dst"]).tobytes() == Image.open(png).tobytes()
    print(eff, r["before"], "->", r["after"])
png_a = d / "alpha.png"; gradient(alpha=True).save(png_a, compress_level=1)
r = ce.compress_picture(png_a, where="suffix"); assert r["status"] == "ok" and r["dst"].name == "alpha_min.png" and Image.open(r["dst"]).mode == "RGBA"
assert Image.open(r["dst"]).tobytes() == Image.open(png_a).tobytes()
pal = d / "pal.png"; Image.new("RGB", (100, 100), (10, 20, 30)).convert("P").save(pal, compress_level=0); r = ce.compress_picture(pal, where="suffix"); assert r["status"] == "ok"
# already-optimal: no gain, nothing written
again = ce.compress_picture(Path(r["dst"]), where="suffix"); print(again["status"], again["note"]); assert again["status"] in ("nogain", "ok")
# ---- replace in place
rep = d / "rep.png"; gradient().save(rep, compress_level=1); orig = Image.open(rep).tobytes(); size0 = rep.stat().st_size
r = ce.compress_picture(rep, where="replace"); assert r["dst"] == rep and rep.stat().st_size < size0 and Image.open(rep).tobytes() == orig
assert not list(d.glob("*.tbtmp"))
# ---- JPEG: lossless, EXIF + ICC kept, or EXIF stripped but ICC kept
icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
exif = Image.Exif(); exif[0x010F] = "TestCam"
jpg = d / "p.jpg"; gradient().save(jpg, "JPEG", quality=92, icc_profile=icc, exif=exif.tobytes(), optimize=False)
r = ce.compress_picture(jpg, where="folder", out_dir=d / "oj")
assert r["status"] == "ok" and r["after"] < r["before"], r
o = Image.open(r["dst"]); assert o.tobytes() == Image.open(jpg).tobytes(); assert o.info.get("icc_profile") and o.getexif().get(0x010F) == "TestCam"
r2 = ce.compress_picture(jpg, where="folder", out_dir=d / "oj2", keep_meta=False)
o2 = Image.open(r2["dst"]); assert o2.tobytes() == Image.open(jpg).tobytes() and o2.info.get("icc_profile") == icc and not o2.getexif().get(0x010F), o2.info.keys()
print("jpeg", r["before"], "->", r["after"], "stripped ->", r2["after"])
# ---- BMP / TIFF become PNG (original kept), webp option
bmp = d / "b.bmp"; gradient().save(bmp); r = ce.compress_picture(bmp, where="suffix")
assert r["status"] == "ok" and r["dst"].suffix == ".png" and bmp.exists() and Image.open(r["dst"]).tobytes() == Image.open(bmp).tobytes(), r
tif = d / "t.tiff"; gradient(alpha=True).save(tif); r = ce.compress_picture(tif, where="replace"); assert r["dst"].suffix == ".png" and tif.exists() and "original kept" in r["note"]
w = d / "w.png"; Image.new("RGB", (400, 400), (50, 60, 70)).save(w, compress_level=1)
r = ce.compress_picture(w, where="suffix", webp=True); print("webp option ->", r["dst"].name, r["after"]); assert r["status"] == "ok" and Image.open(r["dst"]).tobytes() == Image.open(w).tobytes()
# ---- skips
ap = d / "anim.png"; frames = [Image.new("RGB", (20, 20), c) for c in ("red", "blue")]; frames[0].save(ap, save_all=True, append_images=frames[1:])
assert ce.compress_picture(ap)["status"] == "skipped"
wp = d / "x.webp"; Image.new("RGB", (20, 20), "red").save(wp, "WEBP"); assert ce.compress_picture(wp)["status"] == "skipped"
junk = d / "junk.png"; junk.write_bytes(b"nope")
try: ce.compress_picture(junk); raise SystemExit("junk")
except ce.CompressError as e: assert "open" in str(e)
# ---- a "smaller" result that changes pixels is rejected
real_opt = ce.optimize_png
ce.optimize_png = lambda data, effort="balanced", strip=False: (lambda b: (Image.new("RGB", (300, 200), "red").save(b, "PNG"), b.getvalue())[1])(io.BytesIO())
r = ce.compress_picture(png, where="folder", out_dir=d / "bad"); assert r["status"] == "nogain" and "changed the pixels" in r["note"] and not (d / "bad").exists(), r
ce.optimize_png = real_opt
# ---- archives
tree = d / "tree"; (tree / "sub").mkdir(parents=True); (tree / "a.txt").write_text("hello " * 5000); (tree / "sub" / "b.bin").write_bytes(os.urandom(5000)); (tree / "empty").mkdir()
loose = d / "loose.csv"; loose.write_text("x,y\n" * 3000)
prog = []
n, orig, packed = ce.pack_archive([tree, loose], d / "out" / "pack.zip", "zip", lambda a, b: prog.append((a, b)))
assert n == 3 and packed < orig and prog[-1][0] == prog[-1][1]
with zipfile.ZipFile(d / "out" / "pack.zip") as z: names = sorted(z.namelist()); print(names); assert "tree/sub/b.bin" in names and "loose.csv" in names and "tree/empty/" in names
n, orig, packed2 = ce.pack_archive([tree, loose], d / "out" / "pack.tar.xz", "tarxz")
with tarfile.open(d / "out" / "pack.tar.xz") as t: assert "tree/a.txt" in t.getnames()
print("zip", packed, "tar.xz", packed2, "of", orig)
assert ce.archive_name([loose], "zip") == "loose.zip" and ce.archive_name([tree], "tarxz") == "tree.tar.xz" and ce.archive_name([tree, loose], "zip") == "files.zip"
ev = threading.Event(); ev.set()
try: ce.pack_archive([tree], d / "out" / "c.zip", "zip", cancel=ev); raise SystemExit("cancel")
except Cancelled: assert not (d / "out" / "c.zip").exists() and not list((d / "out").glob("*.tbtmp"))
try: ce.pack_archive([d / "nothing_here"], d / "out" / "n.zip"); raise SystemExit("empty")
except ce.CompressError: pass
assert [p.name for p in ce.list_pictures(d, recursive=False)][:2] == sorted([p.name for p in ce.list_pictures(d, recursive=False)], key=str.lower)[:2]
print("COMPRESS ENGINE OK")
