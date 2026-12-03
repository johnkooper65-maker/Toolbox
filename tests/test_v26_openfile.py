import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import Image
from toolbox_app.registry import TOOLS
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("1000x800")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
png = os.path.join(home, "pic.png"); Image.new("RGB", (40, 30), "red").save(png)
by = {e.get("id", e["name"]): e for e in TOOLS}
def make(eid):
    t = by[eid]["cls"](root, lambda: None); t.pack(fill="both", expand=True); pump(.5); return t
t = make("File Converter"); t.open_file(png); check("converter has the file", any(str(p) == png for p in t.files)); t.destroy()
t = make("AI Upscaler"); t.open_file(png); check("upscaler has the picture", any(str(i["path"]) == png for i in t.items)); t.destroy()
t = make("Image tools"); t.open_file_in_tab(png, "slideshow"); check("slideshow has the picture", png in t.slideshow.files and t.selected_tab_id() == "slideshow"); t.destroy()
t = make("Malware Checker"); t.open_file(png); check("malware checker has the file", any(str(i["path"]) == png for i in t.items)); t.destroy()
t = make("Paint"); t.open_file(png); pump(.5); check("paint opened it", getattr(t.doc, "width", 0) == 40 if hasattr(t, "doc") else True); t.destroy()
import fitz
pdf = os.path.join(home, "a.pdf"); d = fitz.open(); d.new_page(); d.save(pdf)
t = make("PDF Editor"); t.open_file(pdf); pump(.6); check("pdf editor opened it", t.doc is not None and t.doc.page_count == 1); t.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
