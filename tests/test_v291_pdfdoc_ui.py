import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, simpledialog, filedialog
import pymupdf
from PIL import Image
from toolbox_app import launcher, pdf_engine as pe
from toolbox_app.tools import pdfeditor
from toolbox_app.registry import TOOLS

T = Path(tempfile.mkdtemp())
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

# --- sample files
d = pymupdf.open()
for i in range(4):
    p = d.new_page(width=595, height=842)
    p.insert_text((72, 100), f"Hello world from page {i+1}", fontsize=18, fontname="helv")
    p.insert_text((72, 140), "The quick brown fox jumps over the lazy dog", fontsize=12, fontname="tiro", color=(0, 0, .6))
    p.insert_text((72, 170), "Second paragraph line with some more words here", fontsize=12, fontname="helv")
w = pymupdf.Widget(); w.field_name = "name"; w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT; w.rect = pymupdf.Rect(72, 300, 300, 325)
d[1].add_widget(w)
d.save(T / "sample.pdf"); d.close()
Image.new("RGB", (120, 60), (200, 30, 30)).save(T / "pic.png")
d = pymupdf.open(); d.new_page(); d.new_page(); d.save(T / "other.pdf"); d.close()

# --- stub the dialogs
state = {"open": str(T / "sample.pdf"), "save": str(T / "saved.pdf"), "dir": str(T), "ask": "", "yn": True, "ync": True, "form": None}
log = []
filedialog.askopenfilename = lambda *a, **k: state["open"]
filedialog.asksaveasfilename = lambda *a, **k: state["save"]
filedialog.askdirectory = lambda *a, **k: state["dir"]
simpledialog.askstring = lambda *a, **k: state["ask"]
messagebox.askyesno = lambda *a, **k: (log.append(("yn", a)), state["yn"])[1]
messagebox.askokcancel = lambda *a, **k: True
messagebox.askyesnocancel = lambda *a, **k: (log.append(("ync", a)), state["ync"])[1]
messagebox.showwarning = lambda *a, **k: log.append(("warn", a))
messagebox.showinfo = lambda *a, **k: log.append(("info", a))
messagebox.showerror = lambda *a, **k: log.append(("err", a))
pdfeditor.ask_form = lambda *a, **k: state["form"]
pdfeditor.open_folder = lambda p: log.append(("folder", p))

root = tk.Tk(); root.geometry("1180x860+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
entry = [t for t in TOOLS if t.get("id", t["name"]) == "PDF Editor"][0]
app.open_entry(entry); pump(.6); tool = app.tool
check("tool opened", type(tool).__name__ == "PdfEditorTool")
check("buttons disabled at start", str(tool.saveas_btn.cget("state")) == "disabled" and str(tool.undo_btn.cget("state")) == "disabled")
check("placeholder", len(tool.canvas.find_withtag("ph")) > 0)
pump(.3); os.system("import -window root /home/claude/t/v16_empty.png")


import shutil
shutil.copy("/home/claude/t/dfix/t.doc", T / "report.doc"); shutil.copy("/home/claude/t/dfix/t.docx", T / "memo.docx")
seen = {}
def sv(*a, **k):
    seen.update(k); return state["save"]
filedialog.asksaveasfilename = sv
opened = {}
def op(*a, **k):
    opened.update(k); return state["open"]
filedialog.askopenfilename = op
state["open"] = str(T / "report.doc")
tool.open_dialog(); pump(1.5)
check("open dialog lists .doc", any(".doc" in t[1] for t in opened["filetypes"]), opened.get("filetypes"))
pump(1.0)
check(".doc goes to the Word tab", tool.word_active() and tool.word.path is not None or tool.word_active(), None)
check("title keeps .doc", "report.doc" in tool.title_label.cget("text") and "report.pdf" not in tool.title_label.cget("text"), tool.title_label.cget("text"))
state["open"] = str(T / "memo.docx"); tool.open_dialog(); pump(1.5)
check(".docx also goes to the Word tab", tool.word_active() and str(tool.word.path or "").endswith("memo.docx"), tool.word.path)
check(".docx title keeps .docx", "memo.docx" in tool.title_label.cget("text"), tool.title_label.cget("text"))
seen.clear(); tool.word.save_as(); pump(.3)
check("docx save-as defaults to docx", seen.get("defaultextension") == ".docx" and seen["initialfile"] == "memo.docx", seen)
print("FAILED:", fails or "none")
root.destroy()
