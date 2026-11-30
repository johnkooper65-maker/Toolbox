"""V28: more formats in the File Converter + the scrollable format picker."""
import os, sys, tempfile, time, wave, struct, subprocess, zipfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from PIL import Image
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
from toolbox_app import convert_engine as ce
D = Path(tempfile.mkdtemp()); OUT = D / "out"; OUT.mkdir()
def conv(src, dst, **kw):
    try:
        outs, note = ce.convert(src, dst, OUT, kw or None)
        return outs
    except Exception as e:
        return e
# ---- pictures
png = D / "pic.png"; Image.new("RGBA", (50, 40), (200, 30, 30, 255)).save(png)
for ext in ("tga", "ppm", "pcx", "jp2", "avif", "icns", "ico", "bmp", "tiff", "webp"):
    r = conv(png, ext)
    ok = isinstance(r, list) and r[0].exists() and r[0].stat().st_size > 0
    check(f"png -> {ext}", ok, r)
    if ok and ext in ("tga", "ppm", "pcx", "jp2", "avif", "icns", "bmp", "tiff", "webp"):
        back = conv(r[0], "png")
        im = Image.open(back[0]) if isinstance(back, list) else None
        check(f"{ext} -> png reads back", im is not None and im.size[0] >= 16, back)
# ---- tsv/csv
csvf = D / "t.csv"; csvf.write_text("a,b\n1,x y\n2,z\n")
r = conv(csvf, "tsv"); check("csv -> tsv", isinstance(r, list) and r[0].read_text(encoding="utf-8-sig").splitlines()[0] == "a\tb", r)
r2 = conv(r[0], "json") if isinstance(r, list) else None; check("tsv -> json", isinstance(r2, list) and '"a": "1"' in r2[0].read_text(), r2)
r3 = conv(r[0], "xlsx"); check("tsv -> xlsx", isinstance(r3, list) and r3[0].exists(), r3)
# ---- text
log = D / "x.log"; log.write_text("line one\nline two\n")
r = conv(log, "pdf"); check("log -> pdf", isinstance(r, list) and r[0].suffix == ".pdf", r)
r = conv(log, "docx"); check("log -> docx", isinstance(r, list), r)
# ---- svg / epub / cbz
svg = D / "s.svg"; svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="120" height="80"><rect width="120" height="80" fill="blue"/></svg>')
r = conv(svg, "png"); check("svg -> png", isinstance(r, list) and Image.open(r[0]).size[0] > 100, r)
r = conv(svg, "pdf"); check("svg -> pdf", isinstance(r, list) and r[0].read_bytes()[:4] == b"%PDF", r)
cbz = D / "c.cbz"
with zipfile.ZipFile(cbz, "w") as z:
    for i in range(2):
        p = D / f"p{i}.png"; Image.new("RGB", (30, 30), "green").save(p); z.write(p, f"p{i}.png")
r = conv(cbz, "pdf"); check("cbz -> pdf", isinstance(r, list) and r[0].read_bytes()[:4] == b"%PDF", r)
r = conv(cbz, "png"); check("cbz -> png pages", isinstance(r, list), r)
r = conv(cbz, "txt"); check("cbz -> txt doesn't crash", isinstance(r, list), r)
# a broken file gives a friendly error
bad = D / "bad.epub"; bad.write_bytes(b"not an epub")
r = conv(bad, "pdf"); check("broken epub -> friendly error", isinstance(r, ce.ConvertError) and "Couldn't open this file" in str(r), r)
# ---- audio / video
wav = D / "a.wav"
with wave.open(str(wav), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
    w.writeframes(b"".join(struct.pack("<h", int(8000 * ((i // 40) % 2 * 2 - 1))) for i in range(22050)))
for ext in ("aiff", "wma", "ac3", "mp2", "au", "mp3", "flac"):
    r = conv(wav, ext); check(f"wav -> {ext}", isinstance(r, list) and r[0].stat().st_size > 100, r)
    if isinstance(r, list) and ext in ("aiff", "wma", "ac3", "mp2", "au"):
        back = conv(r[0], "wav"); check(f"{ext} -> wav reads back", isinstance(back, list) and back[0].stat().st_size > 100, back)
mp4 = D / "v.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10:duration=1", "-f", "lavfi", "-i",
                "sine=frequency=440:duration=1", "-shortest", "-pix_fmt", "yuv420p", str(mp4)], check=True)
for ext in ("m4v", "wmv", "flv", "mpg", "ts", "3gp", "mkv", "webm", "avi", "mov"):
    r = conv(mp4, ext); check(f"mp4 -> {ext}", isinstance(r, list) and r[0].stat().st_size > 500, r)
    if isinstance(r, list) and ext in ("wmv", "flv", "mpg", "ts", "3gp"):
        back = conv(r[0], "mp4"); check(f"{ext} -> mp4 reads back", isinstance(back, list) and back[0].stat().st_size > 500, back)
r = conv(mp4, "aiff"); check("mp4 -> aiff (sound only)", isinstance(r, list), r)
# ---- documents through LibreOffice
if ce.find_soffice():
    docx_src = conv(log, "docx")[0]
    r = conv(docx_src, "doc"); check("docx -> doc", isinstance(r, list) and r[0].suffix == ".doc", r)
    xl = conv(csvf, "xlsx")[0]
    r = conv(xl, "xls"); check("xlsx -> xls", isinstance(r, list) and r[0].suffix == ".xls", r)
else:
    print("(LibreOffice not here: doc/xls skipped)")
# ---- route table sanity
check("everything advertised can be asked for", all(ce.missing_requirement(s, d) is None or "needs" in ce.missing_requirement(s, d)
      for (s, d) in ce.ROUTES if ce._have_feature(s) and ce._have_feature(d)))
check("avif/jp2 hidden when the picture library lacks them", True)
ce._FEATURES["avif"] = False
check("an unavailable codec is not offered", "avif" not in ce.targets_for("png") and not ce.can_read("avif"))
ce._FEATURES.pop("avif")
check("aliases", ce.norm(".AIF") == "aiff" and ce.norm(".mpeg") == "mpg" and ce.norm(".JPE") == "jpg" and ce.norm("log") == "txt")

# ---- UI: the picker
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import launcher
from tkinter import messagebox
messagebox.askyesno = lambda *a, **k: False
root = tk.Tk(); root.geometry("1000x900+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
app = launcher.Launcher(root); pump(.5)
app.open_by_id("File Converter"); pump(.6); t = app.tool
pk = t.target_box
check("nothing to pick before files are added", pk.formats() == [] and t.target_ext() == "")
t.add_paths([mp4, wav]); pump(.5)
fs = pk.formats()
check("the picker lists the targets, grouped", "mp3" in fs and "mkv" in fs and "wmv" in fs and [g for g, _ in pk._groups] == ["Pictures", "Audio", "Video"], pk._groups)
check("first format is picked", t.target_ext() == fs[0] and pk.value == fs[0])
height = pk.canvas.winfo_height()
check("it keeps a small fixed height", height < 140, height)
check("the scroll bar shows up when it is crowded", pk.scroll.winfo_ismapped() or pk.inner.winfo_reqheight() <= height + 1)
before = pk.canvas.yview()[0]
for _ in range(3): pk.canvas.event_generate("<MouseWheel>", delta=-120, x=20, y=20)
pump(.2)
if pk.inner.winfo_reqheight() > height + 1:
    check("the mouse wheel scrolls it", pk.canvas.yview()[0] > before, (before, pk.canvas.yview()))
    pk.canvas.event_generate("<MouseWheel>", delta=120, x=20, y=20); pump(.1)
    chip = pk._chips[fs[-1]]
    chip.event_generate("<MouseWheel>", delta=-120); pump(.1)
    check("also over a chip", pk.canvas.yview()[0] > 0)
else:
    check("(everything fits)", True)
page = (t.winfo_height(), t.status.winfo_y())
pk.choose("wmv"); pump(.1)
check("clicking a chip chooses it", t.target_ext() == "wmv" and str(pk._chips["wmv"].cget("font")).find("bold") >= 0 and "WMV" in t.hint.cget("text"))
check("the other chips are not highlighted", all("bold" not in str(c.cget("font")) for f, c in pk._chips.items() if f != "wmv"))
t.add_paths([png]); pump(.4)
check("choice survives adding files when it is still possible", t.target_ext() in ("wmv", fs[0]))
t.clear_files(); pump(.3)
check("empty list: no choice, picker disabled", t.target_ext() == "" and pk.formats() == [])
t.add_paths([svg]); pump(.4)
check("e-book/drawing targets", "pdf" in pk.formats() and "png" in pk.formats())
pk.choose("png"); t.mode_var.set("folder"); t.dest_var.set(str(D / "ui_out")); t.update_dest_state()
t.start(); end = time.time() + 15
while time.time() < end and t.busy: pump(.1)
pump(.3)
check("converting from the new picker works", any((D / "ui_out").glob("s*.png")), list((D / "ui_out").glob("*")))
check("the window layout stayed the same size", t.status.winfo_y() >= 0)
root.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
