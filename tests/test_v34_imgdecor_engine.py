import os, sys, tempfile
from pathlib import Path
sys.path.insert(0, "/home/claude/stage/toolbox")
from PIL import Image, ImageDraw
from toolbox_app import imgdecor_engine as e
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
tmp = Path(tempfile.mkdtemp())
def pic(name, size=(800, 600), color=(40, 90, 160), mode="RGB"):
    im = Image.new(mode, size, color + ((255,) if mode == "RGBA" else ()))
    d = ImageDraw.Draw(im); d.rectangle((50, 50, size[0] - 50, size[1] - 50), outline=(255, 200, 0), width=6)
    p = tmp / name; e.save_like(im, p); return p
src = pic("a.png"); img = e.open_picture(src)
def diff(a, b): return sum(1 for x, y in zip(a.convert("RGB").getdata(), b.convert("RGB").getdata()) if x != y)
# watermark
w = e.apply_watermark(img, text="© Joey", position="Bottom right", opacity=1, size_pct=30)
check("same size, same mode", w.size == img.size and w.mode == "RGB")
check("it changed the picture, but only in the corner", 0 < diff(img, w) and diff(img.crop((0, 0, 400, 300)), w.crop((0, 0, 400, 300))) == 0)
box = w.getbbox()
a = Image.new("RGB", img.size); a.paste(Image.new("RGB", img.size, (255, 255, 255)), mask=Image.eval(Image.merge("L", [Image.new("L", img.size)]) , lambda v: v)) if False else None
ys = [y for y in range(0, 600, 4) if any(w.getpixel((x, y)) != img.getpixel((x, y)) for x in range(0, 800, 4))]
xs = [x for x in range(0, 800, 4) if any(w.getpixel((x, y)) != img.getpixel((x, y)) for y in range(0, 600, 4))]
check("bottom right corner", min(ys) > 400 and min(xs) > 450 and max(ys) > 540, (min(xs), max(xs), min(ys), max(ys)))
for pos in e.POSITIONS:
    r = e.apply_watermark(img, text="WM", position=pos, opacity=1, size_pct=20)
    cx = [x for x in range(0, 800, 4) if any(r.getpixel((x, y)) != img.getpixel((x, y)) for y in range(0, 600, 4))]
    cy = [y for y in range(0, 600, 4) if any(r.getpixel((x, y)) != img.getpixel((x, y)) for x in range(0, 800, 4))]
    mx, my = (min(cx) + max(cx)) / 2, (min(cy) + max(cy)) / 2
    ok = (mx < 300 if "left" in pos.lower() else mx > 500 if "right" in pos.lower() else 300 < mx < 500) and (my < 200 if "top" in pos.lower() else my > 400 if "bottom" in pos.lower() else 200 < my < 400)
    check(f"position {pos}", ok, (mx, my))
half = e.apply_watermark(img, text="WM", opacity=0.3, position="Center", size_pct=40); full = e.apply_watermark(img, text="WM", opacity=1, position="Center", size_pct=40)
check("lower opacity changes the pixels less", diff(img, half) > 0 and sum(abs(a - b) for p, q in zip(img.getdata(), half.getdata()) for a, b in zip(p, q)) < sum(abs(a - b) for p, q in zip(img.getdata(), full.getdata()) for a, b in zip(p, q)))
t = e.apply_watermark(img, text="TOP SECRET", tile=True, angle=30, opacity=.4)
check("tiled mark covers the whole picture", diff(img.crop((0, 0, 200, 150)), t.crop((0, 0, 200, 150))) > 0 and diff(img.crop((600, 450, 800, 600)), t.crop((600, 450, 800, 600))) > 0)
logo = Image.new("RGBA", (100, 50), (255, 0, 0, 255))
l = e.apply_watermark(img, logo=logo, position="Top left", size_pct=20, opacity=1)
check("a logo is placed and scaled to the width asked", l.getpixel((40, 30))[0] > 200 and l.getpixel((40, 30))[2] < 80)
lt = e.apply_watermark(img, text="hi", logo=logo, position="Top left", size_pct=20, opacity=1)
check("logo and text together", lt.size == img.size and diff(l, lt) > 0)
try: e.apply_watermark(img, text="  "); ok = False
except e.DecorError: ok = True
check("no text and no logo is refused", ok)
rgba = e.open_picture(pic("t.png", mode="RGBA")); check("transparency kept", e.apply_watermark(rgba, text="x").mode == "RGBA")
wf = e.watermark_file(src, text="x"); check("file output next to the original, original untouched", wf.name == "a_watermarked.png" and wf.is_file() and e.watermark_file(src, text="x").name == "a_watermarked (2).png")
jp = pic("j.jpg"); out = e.watermark_file(jp, out_dir=tmp / "out", text="x"); check("jpeg stays jpeg, in the folder asked", out.suffix == ".jpg" and out.parent == tmp / "out")
bad = tmp / "bad.png"; bad.write_bytes(b"not a picture")
try: e.open_picture(bad); ok = False
except e.DecorError as ex: ok = "bad.png" in str(ex)
check("a broken picture gives a clear error", ok)
# caption
c = e.caption_image(img, top="one does not simply", bottom="walk into mordor", style="meme")
check("meme keeps the size and puts text at top and bottom only", c.size == img.size and diff(img.crop((0, 230, 800, 370)), c.crop((0, 230, 800, 370))) == 0 and diff(img.crop((0, 0, 800, 150)), c.crop((0, 0, 800, 150))) > 0 and diff(img.crop((0, 450, 800, 600)), c.crop((0, 450, 800, 600))) > 0)
c1 = e.caption_image(img, top="only top"); check("only the top text", diff(img.crop((0, 450, 800, 600)), c1.crop((0, 450, 800, 600))) == 0)
long = e.caption_image(img, top="a very long caption " * 12); check("a long text still fits (shrinks and wraps)", long.size == img.size)
b = e.caption_image(img, top="above", bottom="below", style="bar")
check("bar style adds bands and keeps the picture whole", b.width == 800 and b.height > 600 and b.getpixel((5, 5)) == (255, 255, 255) and b.crop((0, b.height - 5, 800, b.height)).getcolors()[0][1] == (255, 255, 255))
bt = e.caption_image(img, bottom="only below", style="bar"); check("one band only", 600 < bt.height < b.height)
try: e.caption_image(img, top=" "); ok = False
except e.DecorError: ok = True
check("no text is refused", ok)
# pdf
pics = [pic("p1.png", (800, 600)), pic("p2.jpg", (600, 900)), pic("p3.png", (500, 500), mode="RGBA")]
prog = []
pdf = e.images_to_pdf(pics, tmp / "o.pdf", progress=prog.append)
import pymupdf as fitz
d = fitz.open(str(pdf)); check("a page per picture, page = picture", d.page_count == 3 and abs(d[0].rect.width - 800 * 72 / 150) < 1 and abs(d[1].rect.height - 900 * 72 / 150) < 1 and prog[-1] == 1, [p.rect for p in d]); d.close()
pdf2 = e.images_to_pdf(pics, tmp / "a4.pdf", page="A4", margin_mm=10)
d = fitz.open(str(pdf2)); check("A4: landscape picture gets a landscape page, portrait a portrait page", d[0].rect.width > d[0].rect.height and d[1].rect.height > d[1].rect.width and abs(d[1].rect.width - 595.28) < 1); d.close()
try: e.images_to_pdf([], tmp / "x.pdf"); ok = False
except e.DecorError: ok = True
check("no pictures is refused", ok)
try: e.images_to_pdf([pics[0]], tmp / "x.pdf", cancelled=lambda: True); ok = False
except e.DecorError as ex: ok = "Stopped" in str(ex)
check("it can be stopped", ok)
check("page count", e.pdf_page_count(pdf) == 3)
files = e.pdf_to_images(pdf, tmp / "pages", fmt="png", dpi=72)
check("pages become pictures", [f.name for f in files] == ["o_page_001.png", "o_page_002.png", "o_page_003.png"] and Image.open(files[0]).size[0] in range(380, 390), [f.name for f in files])
files = e.pdf_to_images(pdf, tmp / "pages2", fmt="jpg", dpi=100, pages=[2, 3]); check("only the pages asked, as JPEG", [f.name for f in files] == ["o_page_002.jpg", "o_page_003.jpg"])
check("page ranges", e.parse_pages("1-3, 5", 6) == [1, 2, 3, 5] and e.parse_pages("", 3) == [1, 2, 3] and e.parse_pages("9, 2", 4) == [2] and e.parse_pages("3-1", 5) == [1, 2, 3])
for bad_text in ("x", "1-"):
    try: e.parse_pages(bad_text, 5); ok = False
    except e.DecorError: ok = True
    check(f"'{bad_text}' is refused", ok)
try: e.parse_pages("9", 5); ok = False
except e.DecorError as ex: ok = "5 pages" in str(ex)
check("pages that do not exist are refused", ok)
junk = tmp / "j.pdf"; junk.write_bytes(b"nope")
try: e.pdf_page_count(junk); ok = False
except e.DecorError: ok = True
check("a file that is not a PDF is refused", ok)
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
