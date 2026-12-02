import os, sys, tempfile
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
from PIL import Image
from toolbox_app import collage_engine as ce
fails = []
def check(c, m, extra=""):
    if not c: fails.append(m); print("FAIL", m, extra)
def raises(fn, *a, **k):
    try: fn(*a, **k)
    except ce.CollageError as e: return str(e)
    return None
# normalize
o = ce.normalize({}); check((o["width"], o["height"]) == (1080, 1080) and o["layout"] == "grid", "defaults", o)
o = ce.normalize({"size": "1920x1080"}); check((o["width"], o["height"]) == (1920, 1080), "preset size")
o = ce.normalize({"size": "custom", "width": "640", "height": "480"}); check((o["width"], o["height"]) == (640, 480), "custom size")
check(raises(ce.normalize, {"size": "custom", "width": "x", "height": 5}), "text size refused")
check(raises(ce.normalize, {"size": "custom", "width": 10, "height": 500}), "tiny refused")
check(raises(ce.normalize, {"size": "custom", "width": 8000, "height": 8000}), "too many pixels refused")
check(raises(ce.normalize, {"layout": "spiral"}), "unknown layout refused")
check(raises(ce.normalize, {"format": "GIF"}), "gif refused")
check(raises(ce.normalize, {"spacing": 500}), "spacing too big refused")
check(raises(ce.normalize, {"columns": 20}), "columns too many refused")
check(raises(ce.normalize, {"background": "notacolour"}), "bad colour refused")
check(raises(ce.normalize, {"quality": 0}), "quality refused")
check(ce.normalize({"format": "JPEG", "transparent": True})["transparent"] is False, "jpeg can't be see-through")
# rects
def inside(rects, w, h, m):
    return all(x >= m and y >= m and x + rw <= w - m and y + rh <= h - m and rw > 0 and rh > 0 for x, y, rw, rh in rects)
def overlap(rects):
    for i, a in enumerate(rects):
        for b in rects[i + 1:]:
            if a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]: return True
    return False
for layout in ("grid", "row", "column", "big_left", "big_top"):
    for n in (1, 2, 3, 4, 5, 7, 9, 12, 36):
        for sp, mg in ((0, 0), (10, 20), (3, 7)):
            r = ce.cell_rects(layout, n, 1000, 700, sp, mg)
            check(len(r) == n and inside(r, 1000, 700, mg) and not overlap(r), f"rects {layout} n={n} sp={sp}", (len(r), r[:3]))
# exact fill: row of 4, no spacing
r = ce.cell_rects("row", 4, 1000, 100, 0, 0); check(r == [(0, 0, 250, 100), (250, 0, 250, 100), (500, 0, 250, 100), (750, 0, 250, 100)], "row exact", r)
r = ce.cell_rects("row", 3, 1000, 100, 10, 0); check(r[-1][0] + r[-1][2] == 1000 and r[1][0] - (r[0][0] + r[0][2]) == 10, "row spacing, fills width", r)
r = ce.cell_rects("grid", 4, 1000, 1000, 0, 0, columns=2); check(r == [(0, 0, 500, 500), (500, 0, 500, 500), (0, 500, 500, 500), (500, 500, 500, 500)], "grid 2x2", r)
r = ce.cell_rects("grid", 5, 900, 600, 0, 0, columns=3)
check(len(r) == 5 and r[3][0] == 150 and r[4][0] == 450 and r[3][1] == 300, "short last row centred", r)
r = ce.cell_rects("big_left", 4, 1000, 600, 0, 0); check(r[0] == (0, 0, 600, 600) and all(c[0] == 600 and c[2] == 400 for c in r[1:]) and sum(c[3] for c in r[1:]) == 600, "big left", r)
r = ce.cell_rects("big_top", 4, 1000, 600, 0, 0); check(r[0] == (0, 0, 1000, 360) and all(c[1] == 360 and c[3] == 240 for c in r[1:]), "big top", r)
r = ce.cell_rects("big_left", 2, 1000, 600, 0, 0); check(r[0][2] == 500 and r[1][2] == 500, "two pictures split in half", r)
r = ce.cell_rects("big_left", 1, 1000, 600, 5, 5); check(r == [(5, 5, 990, 590)], "one picture", r)
check(ce.cell_rects("grid", 0, 100, 100) == [], "none")
check(raises(ce.cell_rects, "grid", 4, 100, 100, 99, 0), "spacing too big for the canvas explained")
check(raises(ce.cell_rects, "grid", 4, 100, 100, 0, 49), "margin too big explained")
# best columns follows the picture shape
check(ce.best_columns(4, 1000, 1000, 1.0) == 2, "4 squares in a square: 2 cols")
check(ce.best_columns(3, 3000, 1000, 1.0) == 3, "wide canvas: one row")
check(ce.best_columns(3, 1000, 3000, 1.0) == 1, "tall canvas: one column")
check(ce.best_columns(1, 100, 100) == 1, "one")
# render
def pic(color, size=(200, 100)): return Image.new("RGBA", size, color + (255,))
pics = [pic((255, 0, 0)), pic((0, 255, 0)), pic((0, 0, 255)), pic((255, 255, 0))]
o = ce.normalize({"size": "custom", "width": 400, "height": 400, "spacing": 0, "margin": 0, "layout": "grid", "columns": 2, "background": "#000000"})
im = ce.render(pics, o)
check(im.size == (400, 400) and im.getpixel((100, 100))[:3] == (255, 0, 0) and im.getpixel((300, 100))[:3] == (0, 255, 0) and im.getpixel((100, 300))[:3] == (0, 0, 255) and im.getpixel((300, 300))[:3] == (255, 255, 0), "2x2 colours in order", [im.getpixel(p) for p in ((100, 100), (300, 100), (100, 300), (300, 300))])
o = ce.normalize({"size": "custom", "width": 400, "height": 400, "spacing": 20, "margin": 30, "layout": "grid", "columns": 2, "background": "#112233"})
im = ce.render(pics, o)
check(im.getpixel((5, 5))[:3] == (0x11, 0x22, 0x33) and im.getpixel((200, 200))[:3] == (0x11, 0x22, 0x33) and im.getpixel((100, 100))[:3] == (255, 0, 0), "margin and gap show background", (im.getpixel((5, 5)), im.getpixel((200, 200))))
o = ce.normalize({"size": "custom", "width": 400, "height": 400, "spacing": 20, "margin": 30, "transparent": True, "columns": 2})
im = ce.render(pics, o); check(im.getpixel((5, 5))[3] == 0 and im.getpixel((100, 100))[3] == 255, "transparent background")
# fit shows whole picture
o = ce.normalize({"size": "custom", "width": 200, "height": 200, "spacing": 0, "margin": 0, "layout": "row", "fit": "fit", "background": "#ffffff"})
im = ce.render([pic((255, 0, 0), (200, 100))], o); check(im.getpixel((100, 5))[:3] == (255, 255, 255) and im.getpixel((100, 100))[:3] == (255, 0, 0), "fit leaves empty space")
o["fit"] = "fill"; im = ce.render([pic((255, 0, 0), (200, 100))], o); check(im.getpixel((100, 5))[:3] == (255, 0, 0), "fill covers")
# fill crops the centre of a two-colour picture
two = Image.new("RGBA", (300, 100), (255, 0, 0, 255)); two.paste((0, 0, 255, 255), (100, 0, 200, 100))
o = ce.normalize({"size": "custom", "width": 100, "height": 100, "spacing": 0, "margin": 0, "layout": "row"})
im = ce.render([two], o); check(im.getpixel((50, 50))[:3] == (0, 0, 255), "fill keeps the centre", im.getpixel((50, 50)))
# corners and border
o = ce.normalize({"size": "custom", "width": 100, "height": 100, "spacing": 0, "margin": 0, "layout": "row", "radius": 30, "background": "#ffffff", "transparent": True})
im = ce.render([pic((255, 0, 0))], o); check(im.getpixel((0, 0))[3] == 0 and im.getpixel((50, 50))[3] == 255 and im.getpixel((50, 0))[3] == 255, "rounded corners cut", (im.getpixel((0, 0)), im.getpixel((50, 0))))
o = ce.normalize({"size": "custom", "width": 100, "height": 100, "spacing": 0, "margin": 10, "layout": "row", "border": 5, "border_color": "#00ff00", "background": "#ffffff"})
im = ce.render([pic((255, 0, 0))], o)
check(im.getpixel((12, 50))[:3] == (0, 255, 0) and im.getpixel((50, 50))[:3] == (255, 0, 0) and im.getpixel((5, 50))[:3] == (255, 255, 255), "border drawn inside the picture", (im.getpixel((12, 50)), im.getpixel((50, 50))))
# scale for preview
o = ce.normalize({"size": "custom", "width": 1000, "height": 500, "spacing": 20, "margin": 40})
im = ce.render(pics, o, scale=0.25); check(im.size == (250, 125), "preview scale", im.size)
# errors
check(raises(ce.render, [], o), "no pictures explained")
check(raises(ce.render, [pic((0, 0, 0))] * 37, o), "too many explained")
# save + load
d = Path(tempfile.mkdtemp()); p1 = d / "a.png"; Image.new("RGB", (80, 60), (10, 20, 30)).save(p1)
ex = Image.Exif(); ex[0x0112] = 6; Image.new("RGB", (200, 100), (1, 2, 3)).save(d / "r.jpg", exif=ex)
check(ce.load_picture(d / "r.jpg").size == (100, 200), "load turns upright")
check(ce.load_picture(p1, max_side=40).size == (40, 30), "load shrinks for preview")
(d / "bad.png").write_bytes(b"junk"); check(raises(ce.load_picture, d / "bad.png"), "bad picture explained")
o = ce.normalize({"size": "custom", "width": 300, "height": 200, "format": "JPEG", "quality": 80})
out = ce.save([ce.load_picture(p1), ce.load_picture(d / "r.jpg")], o, d / "o" / ("c" + ce.extension(o)))
check(out.exists() and Image.open(out).format == "JPEG" and Image.open(out).size == (300, 200), "save jpeg")
o = ce.normalize({"size": "custom", "width": 300, "height": 200, "format": "PNG", "transparent": True})
out = ce.save([ce.load_picture(p1)], o, d / "c.png"); check(Image.open(out).mode == "RGBA" and Image.open(out).getpixel((0, 0))[3] == 0, "save png transparent")
check(not list(d.rglob("*.tbtmp")), "no temp files")
# gif first frame
gif = d / "g.gif"; fr = [Image.new("RGB", (20, 20), (i * 60, 0, 0)) for i in range(3)]; fr[0].save(gif, save_all=True, append_images=fr[1:], duration=50, loop=0)
check(ce.load_picture(gif).size == (20, 20), "gif first frame")
sub = d / "s"; sub.mkdir(); (sub / "x.jpg").write_bytes((d / "r.jpg").read_bytes()); (sub / "y.txt").write_text("a")
check([p.name for p in ce.list_pictures(sub)] == ["x.jpg"], "list")
print("FAILS:", fails)
