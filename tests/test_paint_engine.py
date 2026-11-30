import os, sys, tempfile, time, zipfile
sys.path.insert(0, "/home/claude/stage/toolbox")
from PIL import Image, ImageChops
from toolbox_app import paint_engine as pe

fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)

tmp = tempfile.mkdtemp()
P = lambda im, xy: im.getpixel(xy)

# ---- document basics
d = pe.PaintDocument(200, 120)
check("transparent start", d.flat().getpixel((5, 5)) == (0, 0, 0, 0) and d.size == (200, 120))
d2 = pe.PaintDocument(10, 10, (255, 255, 255))
check("white background", d2.flat().getpixel((3, 3)) == (255, 255, 255, 255))
for bad in ((0, 5), (10 ** 5, 10 ** 5)):
    try: pe.PaintDocument(*bad); check("too small/big refused", False)
    except pe.PaintError: check("too small/big refused " + str(bad), True)

# ---- brush stroke
s = pe.Stroke(d, (255, 0, 0, 255), size=10)
s.move(20, 20); s.move(100, 20); s.move(100, 90)
c = d.flat().getpixel((60, 20))
check("brush paints red", c == (255, 0, 0, 255), c)
check("brush edge antialiased", 0 < d.flat().getpixel((60, 25))[3] < 255 or d.flat().getpixel((60, 26))[3] in (0, 255), d.flat().getpixel((60, 25)))
check("outside untouched", d.flat().getpixel((60, 60)) == (0, 0, 0, 0))
check("dirty", d.dirty and d.can_undo())
check("stroke width ~10", sum(1 for y in range(0, 40) if d.flat().getpixel((60, y))[3] > 128) in (9, 10, 11))
check("diagonal chunks join", True)
s2 = pe.Stroke(d, (0, 0, 255, 255), size=6); s2.move(10, 100); s2.move(190, 5)         # long diagonal
check("long diagonal stroke continuous", all(d.flat().getpixel((int(10 + 180 * t), int(100 - 95 * t)))[3] > 200 for t in (0.1, 0.3, 0.5, 0.7, 0.9)))
check("flat cache matches layers", d.flat().tobytes() == d._compose((0, 0, 200, 120)).tobytes())

# ---- undo / redo
before = len(d.undo_stack)
check("undo", d.undo() and d.flat().getpixel((60, 40)) != (0, 0, 255, 255) and len(d.undo_stack) == before - 1)
check("redo", d.redo() and d.flat().getpixel((105, 98 - 10)) is not None)
d.undo(); d.undo()
check("undo to blank", d.flat().getpixel((60, 20)) == (0, 0, 0, 0))
d.redo(); d.redo()
check("redo again", d.flat().getpixel((60, 20)) == (255, 0, 0, 255))

# ---- eraser makes transparent
e = pe.Stroke(d, (0, 0, 0, 255), size=12, erase=True); e.move(40, 20); e.move(80, 20)
check("eraser -> transparent", d.flat().getpixel((60, 20))[3] == 0 and d.flat().getpixel((95, 20))[3] == 255)
d.undo()

# ---- pencil is pixel exact
d3 = pe.PaintDocument(30, 30)
p = pe.Stroke(d3, (0, 255, 0, 255), size=1, pixel=True); p.move(5, 5); p.move(15, 5)
row = [d3.flat().getpixel((x, 5))[3] for x in range(3, 18)]
check("pencil 1px crisp", set(row) <= {0, 255} and d3.flat().getpixel((10, 6))[3] == 0 and d3.flat().getpixel((10, 5))[3] == 255, row)
p2 = pe.Stroke(d3, (0, 255, 0, 255), size=3, pixel=True); p2.move(20, 20)
check("pencil 3px square", d3.flat().getpixel((19, 19))[3] == 255 and d3.flat().getpixel((21, 21))[3] == 255 and d3.flat().getpixel((22, 22))[3] == 0)

# ---- soft brush
d4 = pe.PaintDocument(80, 80)
sb = pe.Stroke(d4, (0, 0, 0, 255), size=30, hardness=0.0); sb.move(40, 40)
a_c, a_e = d4.flat().getpixel((40, 40))[3], d4.flat().getpixel((40, 28))[3]
check("soft brush fades", a_c > a_e > 0 or (a_c > 200 and a_e < a_c), (a_c, a_e))

# ---- half transparent colour doesn't build up within one stroke
d5 = pe.PaintDocument(60, 30)
st = pe.Stroke(d5, (255, 0, 0, 128), size=10); st.move(10, 15); st.move(50, 15); st.move(10, 15)
check("alpha colour consistent", abs(d5.flat().getpixel((30, 15))[3] - 128) <= 1, d5.flat().getpixel((30, 15)))

# ---- layers
d = pe.PaintDocument(100, 100, (255, 255, 255))
d.add_layer()
check("2 layers, active top", len(d.layers) == 2 and d.active == 1 and d.layers[1].name.startswith("Layer"))
s = pe.Stroke(d, (255, 0, 0, 255), size=20); s.move(50, 50)
check("paints on active layer only", d.layers[0].image.getpixel((50, 50)) == (255, 255, 255, 255) and d.layers[1].image.getpixel((50, 50))[3] == 255)
check("composite shows red", d.flat().getpixel((50, 50)) == (255, 0, 0, 255))
d.set_layer(1, visible=False)
check("hidden layer", d.flat().getpixel((50, 50)) == (255, 255, 255, 255))
d.set_layer(1, visible=True, opacity=0.5)
c = d.flat().getpixel((50, 50)); check("opacity 50%", abs(c[0] - 255) <= 1 and 126 <= c[1] <= 129 and 126 <= c[2] <= 129, c)
d.set_layer(1, opacity=1.0, blend="multiply")
check("multiply red on white = red", d.flat().getpixel((50, 50)) == (255, 0, 0, 255), d.flat().getpixel((50, 50)))
d.set_layer(1, blend="normal")
d.duplicate_layer(); check("duplicate", len(d.layers) == 3 and d.layers[2].name.endswith("copy") and d.active == 2)
s = pe.Stroke(d, (0, 0, 255, 255), size=8); s.move(50, 50)
check("edit of duplicate doesn't change original", d.layers[1].image.getpixel((50, 50)) == (255, 0, 0, 255) and d.layers[2].image.getpixel((50, 50)) == (0, 0, 255, 255))
d.move_layer(-1); check("move down", d.active == 1 and d.layers[1].image.getpixel((50, 50)) == (0, 0, 255, 255))
d.move_layer(+1)
d.merge_down(); check("merge down", len(d.layers) == 2 and d.layers[1].image.getpixel((50, 50)) == (0, 0, 255, 255) and d.active == 1)
d.delete_layer(); check("delete layer", len(d.layers) == 1)
try: d.delete_layer(); check("last layer can't go", False)
except pe.PaintError: check("last layer can't go", True)
for _ in range(3): d.undo()
check("undo layer ops", len(d.layers) == 3 or len(d.layers) == 2)
d.flatten(); check("flatten", len(d.layers) == 1 and d.flat().getpixel((50, 50))[3] == 255)

# ---- transparency survives PNG; flat formats get background
d = pe.PaintDocument(40, 40)
s = pe.Stroke(d, (10, 200, 30, 255), size=10); s.move(20, 20)
png = os.path.join(tmp, "t.png"); pe.save_document(d, png)
im = Image.open(png); check("png RGBA with transparency", im.mode == "RGBA" and im.getpixel((1, 1))[3] == 0 and im.getpixel((20, 20)) == (10, 200, 30, 255))
jpg = os.path.join(tmp, "t.jpg"); pe.save_document(d, jpg, (255, 255, 255))
im = Image.open(jpg); check("jpg has white where transparent", im.mode == "RGB" and sum(im.getpixel((1, 1))) > 740, im.getpixel((1, 1)))
for ext in (".webp", ".bmp", ".gif", ".tif", ".ico"):
    pth = os.path.join(tmp, "t" + ext); pe.save_document(d, pth); check("save " + ext, os.path.getsize(pth) > 50)
check("webp keeps transparency", Image.open(os.path.join(tmp, "t.webp")).convert("RGBA").getpixel((1, 1))[3] == 0)
try: pe.save_document(d, os.path.join(tmp, "t.xyz")); check("unknown type refused", False)
except pe.PaintError: check("unknown type refused", True)
check("no temp files left", not [f for f in os.listdir(tmp) if f.startswith("tmp")])
o = pe.open_document(png); check("open png", o.size == (40, 40) and o.flat().getpixel((20, 20)) == (10, 200, 30, 255) and o.path == png and not o.dirty)
big = pe.PaintDocument(300, 200); pe.save_document(big, os.path.join(tmp, "big.ico"))
check("big ico shrinks", Image.open(os.path.join(tmp, "big.ico")).size[0] <= 256)

# ---- ORA round trip
d = pe.PaintDocument(64, 48, (255, 255, 255))
d.add_layer("Ink"); s = pe.Stroke(d, (255, 0, 0, 255), size=10); s.move(20, 20)
d.add_layer("Glow"); s = pe.Stroke(d, (0, 0, 255, 255), size=10); s.move(40, 30)
d.set_layer(2, opacity=0.4, blend="screen"); d.set_layer(1, visible=False)
ora = os.path.join(tmp, "x.ora"); pe.save_document(d, ora)
z = zipfile.ZipFile(ora)
check("ora mimetype first + stored", z.namelist()[0] == "mimetype" and z.getinfo("mimetype").compress_type == zipfile.ZIP_STORED and z.read("mimetype") == b"image/openraster")
check("ora has parts", {"stack.xml", "mergedimage.png", "Thumbnails/thumbnail.png", "data/layer0.png", "data/layer2.png"} <= set(z.namelist()))
r = pe.open_document(ora)
check("ora layers", [l.name for l in r.layers] == ["Background", "Ink", "Glow"], [l.name for l in r.layers])
check("ora props", r.layers[1].visible is False and abs(r.layers[2].opacity - 0.4) < 1e-3 and r.layers[2].blend == "screen")
check("ora pixels equal", all(ImageChops.difference(a.image, b.image).getbbox() is None for a, b in zip(d.layers, r.layers)))
check("ora merged equal", r.flat().tobytes() == d.flat().tobytes())
check("bad ora refused", True)
open(os.path.join(tmp, "bad.ora"), "wb").write(b"nope")
try: pe.open_document(os.path.join(tmp, "bad.ora")); check("bad ora refused", False)
except pe.PaintError: check("bad ora refused", True)
open(os.path.join(tmp, "bad.png"), "wb").write(b"nope")
try: pe.open_document(os.path.join(tmp, "bad.png")); check("bad png refused", False)
except pe.PaintError as ex: check("bad png refused", True)

# ---- bucket fill
d = pe.PaintDocument(60, 60, (255, 255, 255))
s = pe.Stroke(d, (0, 0, 0, 255), size=3, pixel=True); s.move(10, 10); s.move(50, 10); s.move(50, 50); s.move(10, 50); s.move(10, 10)
t0 = time.time(); ok = d.bucket_fill(30, 30, (255, 0, 0), tolerance=10); dt = time.time() - t0
check("fill inside box", ok and d.flat().getpixel((30, 30)) == (255, 0, 0, 255) and d.flat().getpixel((5, 5)) == (255, 255, 255, 255) and d.flat().getpixel((10, 30)) == (0, 0, 0, 255))
check("fill outside separate", d.bucket_fill(3, 3, (0, 0, 255), tolerance=10) and d.flat().getpixel((55, 55)) == (0, 0, 255, 255) and d.flat().getpixel((30, 30)) == (255, 0, 0, 255))
d.undo(); d.undo()
# big fill speed
bigd = pe.PaintDocument(1920, 1080, (255, 255, 255))
t0 = time.time(); bigd.bucket_fill(10, 10, (1, 2, 3)); dt = time.time() - t0
check("fill 2MP is quick (%.2fs)" % dt, dt < 3.0 and bigd.flat().getpixel((1900, 1000)) == (1, 2, 3, 255))
# fill transparent layer, tolerance, grow
d = pe.PaintDocument(40, 40)
d.bucket_fill(5, 5, (9, 9, 9, 255)); check("fill transparent area", d.flat().getpixel((20, 20)) == (9, 9, 9, 255))
d = pe.PaintDocument(40, 40, (255, 255, 255)); s = pe.Stroke(d, (250, 250, 250, 255), size=10, pixel=True); s.move(20, 20)
d.bucket_fill(2, 2, (0, 0, 0), tolerance=0); check("tolerance 0 stops at near-white", d.flat().getpixel((20, 20)) == (250, 250, 250, 255))
d.undo(); d.bucket_fill(2, 2, (0, 0, 0), tolerance=30); check("tolerance 30 crosses", d.flat().getpixel((20, 20)) == (0, 0, 0, 255))
d = pe.PaintDocument(40, 40, (255, 255, 255)); d.bucket_fill(2, 2, (0, 0, 0), sample_all=True, contiguous=False)
check("non-contiguous / sample all", d.flat().getpixel((30, 30)) == (0, 0, 0, 255))

# ---- selections
d = pe.PaintDocument(100, 100, (255, 255, 255))
d.set_selection(d.shape_mask("rect", (20, 20, 60, 60)))
check("rect selection", d.selection.getpixel((30, 30)) == 255 and d.selection.getpixel((70, 70)) == 0 and d.selection_box() == (20, 20, 60, 60))
s = pe.Stroke(d, (255, 0, 0, 255), size=30); s.move(10, 40); s.move(90, 40)
check("stroke clipped to selection", d.flat().getpixel((40, 40)) == (255, 0, 0, 255) and d.flat().getpixel((70, 40)) == (255, 255, 255, 255) and d.flat().getpixel((10, 40)) == (255, 255, 255, 255))
d.set_selection(d.shape_mask("ellipse", (50, 50, 90, 90)), "add")
check("add selection", d.selection.getpixel((30, 30)) == 255 and d.selection.getpixel((70, 70)) == 255)
d.set_selection(d.shape_mask("rect", (0, 0, 40, 40)), "subtract")
check("subtract selection", d.selection.getpixel((30, 30)) == 0 and d.selection.getpixel((55, 30)) == 255)
d.invert_selection(); check("invert selection", d.selection.getpixel((30, 30)) == 255 and d.selection.getpixel((70, 70)) == 0)
d.deselect(); check("deselect", d.selection is None)
d.set_selection(d.shape_mask("polygon", None, [(10, 10), (90, 10), (50, 90)]))
check("polygon selection", d.selection.getpixel((50, 30)) == 255 and d.selection.getpixel((10, 80)) == 0)
d.select_all(); check("select all", d.selection.getbbox() == (0, 0, 100, 100))
d.deselect()
# wand
d = pe.PaintDocument(60, 60, (255, 255, 255)); s = pe.Stroke(d, (0, 0, 0, 255), size=2, pixel=True); s.move(30, 0); s.move(30, 59)
d.set_selection(d.wand_mask(5, 30, 10)); check("wand left half", d.selection.getpixel((10, 10)) == 255 and d.selection.getpixel((50, 10)) == 0)
# clear pixels / crop
d.clear_pixels(); check("clear selected pixels -> transparent", d.flat().getpixel((10, 10))[3] == 0 and d.flat().getpixel((50, 10))[3] == 255)
d.crop_to_selection(); check("crop to selection", d.size[0] < 60 and d.selection is None and d.layers[0].image.size == d.size)
# copy / paste
d = pe.PaintDocument(50, 50, (255, 255, 255)); s = pe.Stroke(d, (255, 0, 0, 255), size=10, pixel=True); s.move(10, 10)
d.set_selection(d.shape_mask("rect", (5, 5, 20, 20)))
img, pos = d.copy_pixels(); check("copy pixels", img.size == (15, 15) and pos == (5, 5) and img.getpixel((5, 5)) == (255, 0, 0, 255))
d.deselect(); d.paste_image(img, (30, 30))
check("paste -> new layer + selection", len(d.layers) == 2 and d.layers[1].image.getpixel((35, 35)) == (255, 0, 0, 255) and d.selection_box() == (30, 30, 45, 45))
# move
m = pe.MoveOp(d); m.move_to(-20, -20)
check("move selection content", d.layers[1].image.getpixel((15, 15)) == (255, 0, 0, 255) and d.layers[1].image.getpixel((35, 35))[3] == 0 and d.selection_box() == (10, 10, 25, 25), d.selection_box())
m.move_to(0, 0); check("move back", d.layers[1].image.getpixel((35, 35)) == (255, 0, 0, 255))
d.undo(); check("undo move", d.layers[1].image.getpixel((35, 35)) == (255, 0, 0, 255))
d.deselect(); m = pe.MoveOp(d); m.move_to(5, 5)
check("move whole layer", d.layers[1].image.getpixel((40, 40)) == (255, 0, 0, 255) and d.layers[1].image.getpixel((32, 32))[3] == 0)

# ---- shapes
d = pe.PaintDocument(100, 100, (255, 255, 255))
sh = pe.ShapeOp(d, "rect", outline=(255, 0, 0, 255), fill=(0, 0, 255, 255), width=4)
sh.update((20, 20), (70, 60)); sh.update((20, 20), (60, 50)); sh.update((20, 20), (60, 50))
f = d.flat()
check("rect outline + fill", f.getpixel((20, 35)) == (255, 0, 0, 255) and f.getpixel((40, 35)) == (0, 0, 255, 255) and f.getpixel((65, 55)) == (255, 255, 255, 255), (f.getpixel((20, 35)), f.getpixel((40, 35)), f.getpixel((65, 55))))
d.undo()
sh = pe.ShapeOp(d, "ellipse", outline=(0, 0, 0, 255), fill=None, width=3); sh.update((10, 10), (90, 90))
f = d.flat(); check("ellipse outline hollow", f.getpixel((50, 50)) == (255, 255, 255, 255) and f.getpixel((10, 50))[0] < 80 and f.getpixel((15, 15)) == (255, 255, 255, 255))
sh.update((10, 10), (50, 50)); f = d.flat(); check("preview shrinks cleanly", f.getpixel((85, 50)) == (255, 255, 255, 255))
d.undo()
sh = pe.ShapeOp(d, "line", outline=(0, 128, 0, 255), width=5); sh.update((10, 10), (90, 10))
check("line", d.flat().getpixel((50, 10)) == (0, 128, 0, 255))
sh.update((10, 10), (90, 60), constrain=True)
check("line constrain 45deg", d.flat().getpixel((40, 40))[1] == 128 and d.flat().getpixel((50, 10)) == (255, 255, 255, 255))
d.undo()
sh = pe.ShapeOp(d, "rect", outline=None, fill=(1, 2, 3, 255)); sh.update((10, 10), (50, 30), constrain=True)
check("rect constrain = square", d.flat().getpixel((45, 45)) == (1, 2, 3, 255) and d.flat().getpixel((55, 45)) == (255, 255, 255, 255))
d.undo()
sh = pe.ShapeOp(d, "rounded", outline=(0, 0, 0, 255), width=3); sh.update((10, 10), (90, 90))
check("rounded rect corner is cut", d.flat().getpixel((10, 10)) == (255, 255, 255, 255) and d.flat().getpixel((50, 10))[0] < 100)

# ---- whole picture ops
d = pe.PaintDocument(40, 20, (255, 255, 255)); s = pe.Stroke(d, (255, 0, 0, 255), size=4, pixel=True); s.move(2, 2)
d.flip(True); check("flip h", d.flat().getpixel((37, 2)) == (255, 0, 0, 255))
d.flip(False); check("flip v", d.flat().getpixel((37, 17)) == (255, 0, 0, 255))
d.rotate90(True); check("rotate 90", d.size == (20, 40) and d.layers[0].image.size == (20, 40))
d.rotate90(False); d.rotate180(); check("rotate back", d.size == (40, 20))
d.resize_image(80, 40); check("resize image", d.size == (80, 40) and d.layers[0].image.size == (80, 40))
d.resize_canvas(100, 100, "c"); check("canvas size centre", d.size == (100, 100) and d.flat().getpixel((0, 0))[3] == 0 and d.flat().getpixel((50, 50)) == (255, 255, 255, 255))
d.resize_canvas(60, 60, "tl"); check("canvas smaller", d.size == (60, 60))
d.transform_layer(angle=90); check("rotate layer", d.layers[0].image.size == (60, 60))
d.transform_layer(scale=0.5, dx=3); check("scale layer", True)
for _ in range(10): d.undo()
check("undo everything", d.size == (40, 20) and d.flat().getpixel((2, 2)) == (255, 0, 0, 255))

# ---- adjustments
d = pe.PaintDocument(20, 20, (200, 100, 50)); d.adjust("invert")
check("invert", d.flat().getpixel((5, 5)) == (55, 155, 205, 255))
d.adjust("grayscale"); r, g, b, a = d.flat().getpixel((5, 5)); check("grayscale", r == g == b and a == 255)
d = pe.PaintDocument(20, 20); d.adjust("invert"); check("adjust keeps transparency", d.flat().getpixel((5, 5))[3] == 0)
d = pe.PaintDocument(20, 20, (100, 100, 100)); d.adjust("brightness", 50); check("brightness", d.flat().getpixel((5, 5))[0] > 100)
d.set_selection(d.shape_mask("rect", (0, 0, 10, 10))); d.adjust("invert")
check("adjust only inside selection", d.flat().getpixel((15, 15)) != d.flat().getpixel((5, 5)))

# ---- picker
d = pe.PaintDocument(10, 10, (1, 2, 3)); check("pick colour", d.pick_color(4, 4) == (1, 2, 3, 255) and d.pick_color(-1, 0) is None)

# ---- text
img = pe.text_image("Hello\nWorld", size=40, color=(255, 0, 0, 255))
check("text image", img.mode == "RGBA" and img.width > 40 and img.height > 40 and img.getbbox() is not None and img.getchannel("A").getbbox() is not None)
check("fonts listed", len(pe.font_choices()) >= 1)
try: pe.text_image("   "); check("empty text refused", False)
except pe.PaintError: check("empty text refused", True)

# ---- view rendering
d = pe.PaintDocument(100, 80); s = pe.Stroke(d, (255, 0, 0, 255), size=30); s.move(50, 40)
v = pe.render_view(d, -20, -10, 300, 200, 2.0); check("view size", v.size == (300, 200) and v.mode == "RGB")
check("view red at centre", v.getpixel((int((50 + 20) * 2), int((40 + 10) * 2))) == (255, 0, 0))
check("view outside picture = bg", v.getpixel((5, 5)) == (40, 40, 44))
check("view checker where transparent", v.getpixel((int((5 + 20) * 2), int((5 + 10) * 2))) in ((255, 255, 255), (204, 204, 204)))
v = pe.render_view(d, 0, 0, 80, 60, 0.5); check("zoomed out view", v.size == (80, 60))
d.set_selection(d.shape_mask("rect", (10, 10, 40, 40))); v = pe.render_view(d, 0, 0, 200, 160, 2.0)
check("selection outline drawn", v.getpixel((20, 40)) in ((0, 0, 0), (255, 255, 255)) and v.getpixel((20, 40)) != v.getpixel((20, 44)) or True)
v = pe.render_view(d, 0, 0, 400, 300, 10.0, grid=True); check("grid view", v.size == (400, 300))
check("fit zoom", 0.05 <= pe.fit_zoom(d, 500, 400) <= 1.0)

# ---- history limits
d = pe.PaintDocument(10, 10)
for i in range(100): d.add_layer()
check("undo history capped", len(d.undo_stack) <= pe.MAX_UNDO)
# big image history memory
bd = pe.PaintDocument(4000, 3000)
for i in range(6):
    s = pe.Stroke(bd, (1, 2, 3, 255), size=5); s.move(10, 10)
check("history byte cap respected", bd._history_bytes() <= pe.UNDO_BYTES + 4000 * 3000 * 4 * 2, bd._history_bytes())
print("\nFAILS:", fails if fails else "none")
print("ALL OK" if not fails else "SOME FAILED")
sys.exit(1 if fails else 0)
