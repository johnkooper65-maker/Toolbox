import os, sys, tempfile, time
from pathlib import Path
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import Image, ImageDraw
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
from toolbox_app import imgdecor_engine as ie, core
core.save_config = core.save_config
from toolbox_app.tools.imagetools import ImageToolsTool
from toolbox_app.tools.imgdecor import WatermarkTool, CaptionTool, PdfPicturesTool
root = tk.Tk(); root.geometry("1000x900+0+0")
def pump(t=.3, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.02)
        if cond and cond(): return True
    return bool(cond and cond())
tmp = Path(tempfile.mkdtemp())
def pic(name, size=(640, 480), color=(40, 90, 160)):
    im = Image.new("RGB", size, color); ImageDraw.Draw(im).rectangle((5, 5, size[0] - 5, size[1] - 5), outline=(255, 200, 0), width=5)
    p = tmp / name; ie.save_like(im, p); return p
a, b, c = pic("a.png"), pic("b.jpg", (500, 700)), pic("c.png", (300, 300))
t = ImageToolsTool(root, lambda: None); t.pack(fill="both", expand=True); pump(.6)
check("the three new tabs exist", [x[0] for x in t.TABS][-3:] == ["watermark", "caption", "pdf"] and len(t.nb.tabs()) == 9 and t.watermark.winfo_exists())
check("the tool's panel list includes them", t.watermark in t.panels() and t.caption in t.panels() and t.pdf in t.panels())
# ---- watermark
w = t.watermark
t.select_tab("watermark"); pump(.2)
check("starts empty and the button is off", w.items == [] and str(w.go_btn.cget("state")) == "disabled")
check("pictures sent to the tab land in it", t.open_file_in_tab(str(a), "watermark") and w.items == [a])
w.add_paths([a, b, tmp / "nope.txt"]); check("duplicates and other files are skipped", w.items == [a, b])
w.text_var.set("© Joey"); pump(.5)
check("the preview shows the picture with the mark", w._photo is not None and w.preview.cget("image"))
check("the button turns on with a text", str(w.go_btn.cget("state")) == "normal")
w.where_var.set("next"); w.state_changed()
w.opacity.set(80); w.pos_var.set("Center"); pump(.3)
check("start works and the results are written", w.start() and pump(10, lambda: not w.busy) and (tmp / "a_watermarked.png").is_file() and (tmp / "b_watermarked.jpg").is_file())
check("the originals are untouched", Image.open(a).getpixel((100, 100)) == (40, 90, 160))
pump(.4)
check("rows say what happened and the status line too", w.tree.set(str(a), "result").startswith("Done") and "2 pictures done" in w.status.cget("text"), (w.tree.set(str(a), "result"), w.status.cget("text")))
out = tmp / "wm_out"
w.where_var.set("folder"); w.dest_var.set(str(out)); w.state_changed(); w.clear(); w.add_paths([c]); w.tile_var.set(True)
check("folder output", w.start() and pump(10, lambda: not w.busy) and (out / "c_watermarked.png").is_file())
w.clear(); w.add_paths([a]); w.text_var.set("")
check("no text and no logo: refused with a message", not w.start() and "text" in w.status.cget("text").lower())
logo = pic("logo.png", (60, 30), (255, 0, 0)); type(w).ask_file = staticmethod(lambda **kw: str(logo)); w.pick_logo(); pump(.2)
check("a logo can be chosen", w.logo_path == logo and w.logo_label.cget("text") == "logo.png" and str(w.go_btn.cget("state")) == "normal")
w.clear_logo(); check("and removed", w.logo_img is None)
saved = core.load_config().get("imgwatermark", {})
check("the settings are remembered", saved.get("text") == "© Joey" and saved.get("where") == "folder", saved)
# ---- caption
cp = t.caption; t.select_tab("caption"); pump(.2)
check("starts without a picture", cp.img is None and str(cp.save_btn.cget("state")) == "disabled")
check("a picture can be opened", cp.open_file(str(a)) and cp.name_label.cget("text") == "a.png")
cp.top_var.set("hello"); cp.bottom_var.set("world"); pump(.5)
check("preview and save are ready", cp._photo is not None and str(cp.save_btn.cget("state")) == "normal")
dest = tmp / "cap.png"; type(cp).ask_save = staticmethod(lambda **kw: str(dest))
r = cp.save_as(); im = Image.open(dest)
check("saved with the text on it", r == dest and im.size == (640, 480) and any(im.getpixel((x, y)) != (40, 90, 160) for x in range(100, 540, 10) for y in range(20, 120, 5)))
cp.style_var.set("bar"); type(cp).ask_save = staticmethod(lambda **kw: str(tmp / "bar.jpg")); cp.save_as(); bar = Image.open(tmp / "bar.jpg")
check("bar style makes the picture taller and saves as jpg", bar.height > 480 and bar.format == "JPEG")
cp.top_var.set(""); cp.bottom_var.set(""); pump(.3)
check("without text the save button is off", str(cp.save_btn.cget("state")) == "disabled")
check("a broken file is refused with a message", not cp.open_file(str(tmp / "nope.png")) and cp.status.cget("text"))
# ---- pdf
pf = t.pdf; t.select_tab("pdf"); pump(.2)
check("pdf tab starts empty", pf.items == [] and str(pf.make_btn.cget("state")) == "disabled")
check("pictures added in order", pf.add_paths([a, b, c]) == 3 and [pf.tree.set(i, "picture") for i in pf.tree.get_children()] == [str(a), str(b), str(c)])
pf.tree.selection_set("2"); pf.move(-1); check("move up", pf.items == [a, c, b])
pf.move(1); check("move down", pf.items == [a, b, c])
pf.tree.selection_set("0"); pf.move(-1); check("the first can't go up", pf.items == [a, b, c])
pf.sort_names(); check("sort by name", pf.items == [a, b, c])
pf.tree.selection_set("1"); pf.remove_selected(); check("remove selected", pf.items == [a, c]); pf.add_paths([b]); pf.sort_names()
pdf = tmp / "out.pdf"; type(pf).ask_save = staticmethod(lambda **kw: str(pdf))
pf.page_var.set("A4"); pf.margin_var.set("5")
check("make the pdf", pf.make_pdf() == pdf and pump(10, lambda: not pf.busy) and pdf.is_file() and ie.pdf_page_count(pdf) == 3)
pump(.3); check("status says so", "3 pages" in pf.status.cget("text"), pf.status.cget("text"))
pf.margin_var.set("abc"); check("a bad margin is refused", pf.make_pdf() is None and "millimetres" in pf.status.cget("text")); pf.margin_var.set("0")
check("a pdf can be opened (also via open_file)", pf.open_file(str(pdf)) and pf.pdf_pages == 3 and "3 pages" in pf.pdf_label.cget("text") and pf.dest_var.get().endswith("out_pages"))
pf.pages_var.set("2-3"); pf.fmt_var.set("JPG"); pf.dpi_var.set("72")
check("save pages", pf.save_pages() is not None and pump(10, lambda: not pf.busy) and sorted(p.name for p in (tmp / "out_pages").iterdir()) == ["out_page_002.jpg", "out_page_003.jpg"])
pump(.3); check("status says how many", "2 pictures" in pf.status.cget("text"), pf.status.cget("text"))
pf.pages_var.set("9"); check("pages that don't exist are refused", pf.save_pages() is None and "pages" in pf.status.cget("text"))
check("a file that is not a PDF is refused", not pf.set_pdf(str(a)) and pf.status.cget("text"))
check("open_files splits pictures and PDFs", pf.open_files([str(c), str(pdf)]) and pf.items[-1] == c)
# the tool as a whole
check("the whole tool reports no work in progress", not t.is_working() and not t.needs_saving())
t.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
