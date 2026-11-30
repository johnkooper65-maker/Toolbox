import sys, os, tempfile, io
sys.path.insert(0, "/home/claude/stage/toolbox")
import pymupdf
from PIL import Image
from toolbox_app import pdf_engine as pe

T = tempfile.mkdtemp()
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if extra and not cond else ""))
    if not cond: fails.append(name)

def make(path, pages=3, rot=0, text="Hello world from page"):
    d = pymupdf.open()
    for i in range(pages):
        p = d.new_page(width=400, height=500)
        if rot: p.set_rotation(rot)
        dm = p.derotation_matrix
        for (x, y), s, size, fn, col in (((50, 100), f"{text} {i+1}", 14, "helv", (0, 0, 0)),
                                         ((50, 140), "Second line of text here", 11, "tiro", (0, 0, 1))):
            p.insert_text(pymupdf.Point(x, y) * dm, s, fontsize=size, fontname=fn, color=col, rotate=p.rotation)
    d.save(path); d.close()
    return path

def text_of(doc, i): return doc.doc[i].get_text()

# parse_ranges
check("ranges basic", pe.parse_ranges("1-3, 5", 6) == [0, 1, 2, 4])
check("ranges open end", pe.parse_ranges("4-", 6) == [3, 4, 5])
check("ranges open start", pe.parse_ranges("-2", 6) == [0, 1])
check("ranges reversed", pe.parse_ranges("3-1", 6) == [0, 1, 2])
for bad in ("", "x", "9", "0"):
    try: pe.parse_ranges(bad, 6); check("ranges bad " + repr(bad), False)
    except pe.PdfError: check("ranges bad " + repr(bad), True)

# open / password / bad files
src = make(f"{T}/a.pdf")
d = pe.PdfDocument.open(src)
check("open", d.page_count == 3 and not d.dirty)
open(f"{T}/bad.pdf", "wb").write(b"not a pdf")
try: pe.PdfDocument.open(f"{T}/bad.pdf"); check("bad file", False)
except pe.PdfError: check("bad file", True)
try: pe.PdfDocument.open(f"{T}/nope.pdf"); check("missing file", False)
except pe.PdfError: check("missing file", True)

# save with password, reopen
d.set_password("secret")
d.save(f"{T}/locked.pdf")
try: pe.PdfDocument.open(f"{T}/locked.pdf"); check("locked needs pw", False)
except pe.NeedPassword: check("locked needs pw", True)
try: pe.PdfDocument.open(f"{T}/locked.pdf", "wrong"); check("wrong pw", False)
except pe.NeedPassword: check("wrong pw", True)
l = pe.PdfDocument.open(f"{T}/locked.pdf", "secret")
check("right pw", l.page_count == 3 and l.locked)
l.save(f"{T}/still_locked.pdf")
try: pe.PdfDocument.open(f"{T}/still_locked.pdf"); check("keeps pw on save", False)
except pe.NeedPassword: check("keeps pw on save", True)
l.clear_password(); l.save(f"{T}/unlocked.pdf")
u = pe.PdfDocument.open(f"{T}/unlocked.pdf")
check("remove pw", u.page_count == 3 and not u.locked)
u.close(); l.close(); d.close()

# undo / redo
d = pe.PdfDocument.open(src)
d.rotate_pages([0], 90)
check("rotate", d.doc[0].rotation == 90 and d.dirty and d.can_undo)
d.undo(); check("undo rotate", d.doc[0].rotation == 0 and not d.can_undo and d.can_redo)
d.redo(); check("redo rotate", d.doc[0].rotation == 90)
d.undo()
# failed edit leaves doc untouched
n_before = len(d.undo_stack)
try: d.add_text(0, (10, 10, 100, 40), "   "); check("empty text", False)
except pe.PdfError: check("empty text", True)
check("failed edit no snapshot", len(d.undo_stack) == n_before)
try:
    with d.edit("boom") as doc:
        doc[0].set_rotation(180); raise ValueError("x")
except ValueError: pass
check("exception rolls back", d.doc[0].rotation == 0 and len(d.undo_stack) == n_before)

# render / search
im = d.render(0, 1.5)
check("render size", im.size == (600, 750), im.size)
s = d.search("Second line")
check("search", sorted(s) == [0, 1, 2] and len(s[0]) == 1)
check("search none", d.search("zzzqq") == {})
d.close()

# everything over all rotations
for rot in (0, 90, 180, 270):
    p = make(f"{T}/r{rot}.pdf", 1, rot)
    d = pe.PdfDocument.open(p)
    W, H = d.page_size(0)
    check(f"[{rot}] display size", (W, H) == ((400, 500) if rot in (0, 180) else (500, 400)), (W, H))
    # find the first line in display space
    s = d.search("Hello world")
    r = s[0][0]
    cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
    line = d.line_at(0, (cx, cy))
    check(f"[{rot}] line_at", line is not None and line["text"].startswith("Hello world") and abs(line["size"] - 14) < 0.6, line and (line["text"], line["size"]))
    # replace line
    d.replace_line(0, line, "Changed text 42")
    t = d.doc[0].get_text()
    check(f"[{rot}] replace removed old", "Hello world" not in t and "Changed text 42" in t and "Second line" in t, repr(t))
    # replaced text lies at the same display position
    s2 = d.search("Changed text")
    r2 = s2[0][0]
    check(f"[{rot}] replace position", abs(r2[0] - r[0]) < 3 and abs(r2[1] - r[1]) < 4, (r, r2))
    # text direction: upright means words come out horizontally in display space
    pix = d.render(0, 1)
    # add text annot
    xref = d.add_text(0, (60, 200, 250, 240), "Typed note", size=16, color="red")
    an = d.annots(0)
    check(f"[{rot}] add_text annot", len(an) == 1 and an[0]["kind"] == "FreeText" and an[0]["text"] == "Typed note", an)
    ar = an[0]["rect"]
    check(f"[{rot}] add_text position", abs(ar[0] - 60) < 2 and abs(ar[1] - 200) < 2, ar)
    hit = d.annot_at(0, (ar[0] + 5, ar[1] + 5))
    check(f"[{rot}] annot_at", hit and hit["xref"] == xref)
    d.edit_text_annot(0, xref, "Typed note edited with more words so that it wraps onto lines")
    an = d.annots(0)
    check(f"[{rot}] edit annot", len(an) == 1 and "edited" in an[0]["text"], an)
    d.delete_annot(0, xref)
    check(f"[{rot}] delete annot", d.annots(0) == [])
    # markup
    w = d.search("Second line")[0][0]
    n = d.add_markup(0, (w[0] - 2, w[1] - 2, w[2] + 2, w[3] + 2), "highlight")
    check(f"[{rot}] highlight", n >= 2 and any(a["kind"] == "Highlight" for a in d.annots(0)), n)
    for k in ("underline", "strikeout", "squiggly"):
        d.add_markup(0, (w[0] - 2, w[1] - 2, w[2] + 2, w[3] + 2), k)
    check(f"[{rot}] markups", {"Underline", "StrikeOut", "Squiggly"} <= {a["kind"] for a in d.annots(0)})
    # shapes
    for k in pe.SHAPES:
        d.add_shape(0, k, (30, 300), (150, 360), color="blue", width=3)
    d.add_shape(0, "rect", (160, 300), (240, 360), fill="yellow")
    kinds = {a["kind"] for a in d.annots(0)}
    check(f"[{rot}] shapes", {"Square", "Circle", "Line"} <= kinds, kinds)
    try: d.add_shape(0, "rect", (10, 10), (11, 11)); check(f"[{rot}] tiny shape", False)
    except pe.PdfError: check(f"[{rot}] tiny shape", True)
    d.add_ink(0, [(10, 10), (30, 40), (60, 20), (90, 50)], color="green")
    check(f"[{rot}] ink", any(a["kind"] == "Ink" for a in d.annots(0)))
    # image: red square, upright test via asymmetric picture
    pic = f"{T}/pic.png"
    im = Image.new("RGB", (80, 40), "white")
    for x in range(40): 
        for y in range(40): im.putpixel((x, y), (255, 0, 0))     # left half red
    im.save(pic)
    d.add_image(0, (200, 250, 390, 390), pic)
    # check on a render: left half of picture red, right half white, at display coords (keep aspect -> 200x100)
    ren = d.render(0, 1)
    red = ren.getpixel((220, 290)); wh = ren.getpixel((370, 290))
    check(f"[{rot}] image upright", red[0] > 200 and red[1] < 60 and wh[1] > 200, (red, wh))
    # whiteout and redact
    w = d.search("Changed text")[0][0]
    d.cover(0, w)
    # redact the second line
    w2 = d.search("Second line")[0][0]
    d.redact(0, (w2[0] - 1, w2[1] - 1, w2[2] + 1, w2[3] + 1))
    t = d.doc[0].get_text()
    check(f"[{rot}] redact removes text", "Second line" not in t, repr(t))
    d.save(f"{T}/out{rot}.pdf")
    d.close()
    chk = pymupdf.open(f"{T}/out{rot}.pdf")
    check(f"[{rot}] saved reopens", chk.page_count == 1 and chk[0].rotation == rot)
    chk.close()

# colored/filled background replacement
dd = pymupdf.open(); p = dd.new_page(width=300, height=200)
p.draw_rect(p.rect, color=None, fill=(0.8, 0.9, 1.0))
p.insert_text((30, 60), "Blue background text", fontsize=13)
dd.save(f"{T}/bg.pdf"); dd.close()
d = pe.PdfDocument.open(f"{T}/bg.pdf")
r = d.search("Blue background")[0][0]
line = d.line_at(0, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2))
d.replace_line(0, line, "New words")
ren = d.render(0, 2)
# where old text was, away from new (new is shorter) the background should be clean
px = ren.getpixel((int((r[2] - 10) * 2), int((r[1] + r[3]) / 2 * 2)))
check("bg preserved", abs(px[0] - 204) < 12 and abs(px[1] - 230) < 12 and abs(px[2] - 255) < 12, px)
d.close()

# non-Latin text
d = pe.PdfDocument.open(src)
if pe.unicode_font():
    d.add_text(0, (50, 300, 300, 340), "Привет мир ✓", size=14)
    check("unicode text added", "Привет" in d.doc[0].get_text(), d.doc[0].get_text())
    r = d.search("Hello")[0][0]
    line = d.line_at(0, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2))
    d.replace_line(0, line, "Zażółć gęślą")
    check("unicode replace", "Zażółć" in d.doc[0].get_text())
    d.add_text(0, (50, 360, 300, 380), "Żółw", family="unicode", bold=True)
else:
    print("skip unicode (no font)")
d.close()
d = pe.PdfDocument.open(src)
check("latin1 accents ok", pe.fits_latin("café ñ") and not pe.fits_latin("Привет"))
d.add_text(0, (50, 300, 300, 340), "café ñ")
check("accent annot", d.annots(0)[0]["text"] == "café ñ")
d.close()

# pages
d = pe.PdfDocument.open(make(f"{T}/p5.pdf", 5))
def order(doc): return [int(doc.doc[i].get_text().split()[-1]) for i in range(doc.page_count)]
# page text last word per page is "here" for 2nd line... use first-line numbers
def nums(doc):
    out = []
    for i in range(doc.page_count):
        for l in doc.doc[i].get_text().splitlines():
            if l.startswith("Hello"): out.append(int(l.split()[-1]))
    return out
check("start order", nums(d) == [1, 2, 3, 4, 5])
d.delete_pages([1, 3]); check("delete", nums(d) == [1, 3, 5])
try: d.delete_pages([0, 1, 2]); check("delete all", False)
except pe.PdfError: check("delete all", True)
d.undo(); check("undo delete", nums(d) == [1, 2, 3, 4, 5])
new = d.move_pages([2], -1); check("move up", nums(d) == [1, 3, 2, 4, 5] and new == [1], (nums(d), new))
new = d.move_pages([0], -1); check("move up at edge", nums(d) == [1, 3, 2, 4, 5] and new == [0])
new = d.move_pages([1, 2], 1); check("move block down", nums(d) == [1, 4, 3, 2, 5] and new == [2, 3], (nums(d), new))
d.duplicate_pages([0]); check("duplicate", nums(d) == [1, 1, 4, 3, 2, 5])
d.insert_blank(0); check("blank", d.page_count == 7 and d.doc[1].get_text().strip() == "")
d.insert_blank(-1); check("blank start", d.page_count == 8 and d.doc[0].get_text().strip() == "")
other = make(f"{T}/o.pdf", 3, text="Other doc page")
n = d.insert_pdf(other, 0, "2-3"); check("insert pdf", n == 2 and "Other doc page 2" in d.doc[1].get_text() and "Other doc page 3" in d.doc[2].get_text())
check("insert pdf all", d.insert_pdf(other, d.page_count - 1) == 3)
d.close()

d = pe.PdfDocument.open(make(f"{T}/p6.pdf", 6))
d.extract([4, 1], f"{T}/ex.pdf"); e = pe.PdfDocument.open(f"{T}/ex.pdf")
check("extract", nums(e) == [2, 5]); e.close()
fs = d.split("each", T, "s_each"); check("split each", len(fs) == 6 and all(f.exists() for f in fs))
fs = d.split("every 4", T, "s_ev"); check("split every", len(fs) == 2)
x = pe.PdfDocument.open(fs[1]); check("split every content", x.page_count == 2); x.close()
fs = d.split("1-2, 3, 4-", T, "s_rg"); check("split ranges", [pe.PdfDocument.open(f).page_count for f in fs] == [2, 1, 3])
fs2 = d.split("1-2, 3, 4-", T, "s_rg"); check("split no overwrite", all(a != b for a, b in zip(fs, fs2)))
for bad in ("every x", "every 0", "99"):
    try: d.split(bad, T, "bad"); check("split bad " + bad, False)
    except pe.PdfError: check("split bad " + bad, True)
imgs = d.export_images([0, 2], f"{T}/imgs", "pg", 100, "jpg")
check("export jpg", len(imgs) == 2 and Image.open(imgs[0]).size == (556, 695), Image.open(imgs[0]).size)
imgs = d.export_images([0], f"{T}/imgs", "pg", 72, "png"); check("export png", imgs[0].suffix == ".png")
d.set_metadata("T", "A", "S", "K"); check("metadata", d.metadata() == {"title": "T", "author": "A", "subject": "S", "keywords": "K"})
d.save(f"{T}/meta.pdf"); m = pe.PdfDocument.open(f"{T}/meta.pdf"); check("metadata saved", m.metadata()["author"] == "A"); m.close()
d.close()

# merge
n = pe.merge([f"{T}/p5.pdf", f"{T}/o.pdf", f"{T}/p6.pdf"], f"{T}/merged.pdf"); check("merge", n == 14)
try: pe.merge([f"{T}/p5.pdf"], f"{T}/m2.pdf"); check("merge one", False)
except pe.PdfError: check("merge one", True)
try: pe.merge([f"{T}/p5.pdf", f"{T}/locked.pdf"], f"{T}/m3.pdf"); check("merge locked", False)
except pe.PdfError: check("merge locked", True)
try: pe.merge([f"{T}/p5.pdf", f"{T}/bad.pdf"], f"{T}/m3.pdf"); check("merge bad", False)
except pe.PdfError: check("merge bad", True)

# forms
dd = pymupdf.open(); p = dd.new_page()
w = pymupdf.Widget(); w.field_name = "name"; w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT; w.rect = pymupdf.Rect(50, 50, 250, 80); w.field_value = ""
p.add_widget(w)
w = pymupdf.Widget(); w.field_name = "agree"; w.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX; w.rect = pymupdf.Rect(50, 100, 70, 120)
p.add_widget(w)
w = pymupdf.Widget(); w.field_name = "pick"; w.field_type = pymupdf.PDF_WIDGET_TYPE_COMBOBOX; w.rect = pymupdf.Rect(50, 140, 250, 170); w.choice_values = ["a", "b", "c"]
p.add_widget(w)
dd.save(f"{T}/form.pdf"); dd.close()
d = pe.PdfDocument.open(f"{T}/form.pdf")
fl = d.fields(0); check("fields found", sorted(f["name"] for f in fl) == ["agree", "name", "pick"], fl)
f = d.field_at(0, (100, 60)); check("field_at", f and f["name"] == "name")
d.set_field(0, f["xref"], "Joey")
ck = [f for f in d.fields(0) if f["name"] == "agree"][0]
d.set_field(0, ck["xref"], True)
cb = [f for f in d.fields(0) if f["name"] == "pick"][0]
d.set_field(0, cb["xref"], "b")
vals = {f["name"]: f["value"] for f in d.fields(0)}
check("fields set", vals["name"] == "Joey" and vals["agree"] not in ("Off", "", False, None) and vals["pick"] == "b", vals)
d.save(f"{T}/form2.pdf"); d.close()
d = pe.PdfDocument.open(f"{T}/form2.pdf"); vals = {f["name"]: f["value"] for f in d.fields(0)}
check("fields persisted", vals["name"] == "Joey" and vals["pick"] == "b", vals); d.close()

# transparent signature
sig = Image.new("RGB", (100, 50), "white")
for x in range(10, 90): sig.putpixel((x, 25), (0, 0, 0))
sig.save(f"{T}/sig.png")
d = pe.PdfDocument.open(src)
d.add_image(0, (50, 300, 250, 400), f"{T}/sig.png", clear_white=True)
ren = d.render(0, 1)
check("signature transparent", ren.getpixel((60, 312))[0] > 240 and ren.getpixel((150, 350))[0] < 80)
try: d.add_image(0, (1, 1, 50, 50), f"{T}/bad.pdf"); check("bad picture", False)
except pe.PdfError: check("bad picture", True)
d.close()

check("human", pe.human(500) == "500 B" and pe.human(2048) == "2.0 KB")
print("\nFAILED:" if fails else "\nALL OK", fails or "")
sys.exit(1 if fails else 0)
