"""V31: barcode/QR contents in viewer/paint + the OCR tab in the File editors."""
import os, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import Image, ImageDraw, ImageFont
from toolbox_app import qr_engine as qe, ocr_engine, codeview
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
bad = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: bad.append(n)
D = tempfile.mkdtemp() + "/"
root = tk.Tk(); root.geometry("1000x700+0+0")
def pump(s):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.006)
qr = qe.make_code("https://example.com/hello"); qr.save(D + "qr.png")
# OCR engine
im = Image.new("RGB", (700, 160), "white"); d = ImageDraw.Draw(im)
f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 48)
d.text((20, 40), "Hello Toolbox OCR", font=f, fill="black"); im.save(D + "txt.png")
check("an engine exists here", ocr_engine.engines() == ["tesseract"], ocr_engine.engines())
t = ocr_engine.recognize(im)
check("recognises the words", "Toolbox" in t and "Hello" in t, t)
check("clean trims blank lines", ocr_engine.clean("\n\na\n\n\n\nb \n\n") == "a\n\nb")
try: ocr_engine.recognize(Image.new("RGB", (5, 5)))
except ocr_engine.OcrError: check("tiny picture refused", True)
else: check("tiny picture refused", False)
# codeview scan
got = []
codeview.scan_async(root, Image.open(D + "qr.png"), got.append)
for _ in range(100):
    pump(.1)
    if got: break
check("scan_async finds the QR", got and got[0] and got[0][0]["text"] == "https://example.com/hello", got)
# viewer badge
from toolbox_app import viewer as V
V.use_palette()
top = tk.Toplevel(root); top.geometry("800x600+0+0")
app = V.Viewer(top, D + "qr.png"); top.update()
app.open(D + "qr.png")
for _ in range(100):
    pump(.1)
    if app.codes: break
check("viewer found the code", bool(app.codes))
check("badge drawn", bool(app.canvas.find_withtag("nav")) and app.codes_box()[2] > 0)
class E: x = app.codes_box()[0] + 5; y = 20
app.on_press(E); check("press on the badge arms it", app._press == ("codes", None), app._press)
shown = []
codeview.show = lambda parent, codes: shown.append(codes)
app.on_release(E); check("release shows the codes", len(shown) == 1)
app.open(D + "txt.png")
for _ in range(60):
    pump(.1)
    if app.img is not None and app.path.endswith("txt.png"): break
pump(.8)
check("no badge on a picture without codes", app.codes == [])
top.destroy()
# paint
from toolbox_app.tools.paint import PaintTool
ptop = tk.Toplevel(root); ptop.geometry("1000x700+0+0")
p = PaintTool(ptop, lambda: None); p.pack(fill="both", expand=True); ptop.update()
p.open_path(D + "qr.png")
for _ in range(80):
    pump(.1)
    if "1 code" in p.codes_btn.cget("text"): break
check("paint button counts the code", "1 code" in p.codes_btn.cget("text"), p.codes_btn.cget("text"))
p.read_codes(); pump(.5)
for _ in range(60):
    pump(.1)
    if shown[1:]: break
check("paint Read codes shows them", len(shown) == 2)
ptop.destroy()
# OCR tab
from toolbox_app.tools.pdfeditor import PdfEditorTool
etop = tk.Toplevel(root); etop.geometry("1000x700+0+0")
ed = PdfEditorTool(etop, lambda: None); ed.pack(fill="both", expand=True); etop.update()
check("OCR tab exists", str(ed.ocr_tab) in ed.nb.tabs())
ed.open_path(D + "txt.png")
for _ in range(120):
    pump(.1)
    if ed.ocr.contents().strip(): break
check("picture opened in the editors goes to the OCR tab", ed.nb.select() == str(ed.ocr_tab))
check("text appears", "Toolbox" in ed.ocr.contents(), ed.ocr.contents())
ed.open_path(D + "qr.png")
for _ in range(120):
    pump(.1)
    if ed.ocr.codes: break
check("QR picture shows a codes button", ed.ocr.codes and str(ed.ocr.codes_btn.cget("state")) == "normal")
# PDF with text layer + scanned pdf
import pymupdf
doc = pymupdf.open(); pg = doc.new_page(); pg.insert_text((72, 100), "This page has a real text layer inside it.")
doc.save(D + "t.pdf"); doc.close()
im.save(D + "scan.pdf", "PDF")
ed.open_path(D + "t.pdf")
for _ in range(60):
    pump(.1)
    if ed.doc is not None: break
ed.ocr.read_open_pdf()
for _ in range(100):
    pump(.1)
    if ed.ocr.contents().strip() and not ed.ocr.busy and "text layer" in ed.ocr.contents(): break
check("PDF text layer read", "text layer" in ed.ocr.contents(), ed.ocr.contents())
ed.ocr.read_path(D + "scan.pdf")
for _ in range(150):
    pump(.1)
    if "Toolbox" in ed.ocr.contents() and not ed.ocr.busy: break
check("scanned PDF is OCR'd", "Toolbox" in ed.ocr.contents(), ed.ocr.contents())
ed.ocr.send_to_text(); pump(.5)
check("send to Text tab", ed.nb.select() == str(ed.txt_tab) and "Toolbox" in ed.txt._text().get("1.0", "end"))
etop.destroy()
print("FAILS:", bad); sys.exit(1 if bad else 0)
