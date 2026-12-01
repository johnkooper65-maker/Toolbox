import os; os.environ["TOOLBOX_NO_KEYS_WINDOW"]="1"
import sys, tempfile, time, shutil, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog
import docx
from toolbox_app import launcher, wordmodel as wm, wordedit, word_engine as W, core
from toolbox_app.registry import TOOLS
core.DATA_DIR = Path(tempfile.mkdtemp())
T = Path(tempfile.mkdtemp()); fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
log=[]
messagebox.showerror = lambda *a, **k: log.append(("err", a))
messagebox.askyesnocancel = lambda *a, **k: True
state={"save":""}
filedialog.asksaveasfilename=lambda *a,**k: state["save"]
# the 'converted' docx
d = docx.Document(); d.add_heading("Converted title", 1); p = d.add_paragraph("Body "); r = p.add_run("bolded"); r.bold = True
SRC_DOCX = T / "converted.docx"; d.save(SRC_DOCX)
DOC = T / "old.doc"; DOC.write_bytes(b"\xd0\xcf\x11\xe0" + b"x" * 100)
calls = {"text": 0, "conv": 0, "out": 0}
gate = threading.Event()
def fake_text(path):
    calls["text"] += 1; return ["Converted title", "Body bolded"]
def fake_conv(path, work):
    calls["conv"] += 1; gate.wait(5)
    out = Path(work) / "x.docx"; shutil.copyfile(SRC_DOCX, out); return out
def fake_convert(src, dst, fmt=None):
    calls["out"] += 1; shutil.copyfile(src, dst); return dst
W.doc_text = fake_text; W.doc_to_docx = fake_conv; W.convert = fake_convert
root = tk.Tk(); root.geometry("1100x800+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.5)
entry = [t for t in TOOLS if t.get("id", t["name"]) == "PDF Editor"][0]
app.open_entry(entry); pump(.6); tool = app.tool; w = tool.word
t0 = time.time(); tool.open_file(str(DOC)); dt = time.time() - t0
check("opens at once (text first)", dt < 1.0 and "Converted title" in w.t.get("1.0", "end-1c"), dt)
check("Word tab active", tool.word_active())
check("read-only while the layout loads", str(w.t.cget("state")) == "disabled" and w._readonly)
check("message says it is loading", "loading" in w.status.cget("text").lower(), w.status.cget("text"))
w.t.configure(state="normal") if False else None
check("save disabled while loading", w.save() is False)
gate.set(); pump(1.2)
check("formatting arrived: editable now", not w._readonly and str(w.t.cget("state")) == "normal")
b = w.t.search("bolded", "1.0")
check("bold from the converted file", "b" in w.t.tag_names(b), w.t.tag_names(b))
check("heading style", any(t.startswith("st:Heading") for t in w.t.tag_names("1.0")))
check("opened as .doc", w.src_format == "doc" and w.path == DOC)
check("conversion ran once", calls["conv"] == 1)
# second open is instant and doesn't convert again
tool.open_file(str(DOC)); pump(.3)
check("second opening uses the saved copy (no new conversion)", calls["conv"] == 1 and not w._readonly and "bolded" in w.t.get("1.0", "end-1c"), calls)
# edit and save back as .doc
w.rc("mark", "set", "insert", "end-1c"); root.tk.call("tk::TextInsert", str(w.t), "!"); pump(.2)
check("dirty", w.dirty)
check("Save writes .doc via the converter", w.save() and calls["out"] == 1 and w.path == DOC and not w.dirty, calls)
# save as docx
state["save"] = str(T / "new.docx")
check("Save as .docx", w.save_as() and (T / "new.docx").exists() and w.src_format == "docx")
check("saved docx has the typed text", "Body bolded!" in "\n".join(p.text for p in docx.Document(T / "new.docx").paragraphs))
# conversion failure with text available: editable text-only
DOC2 = T / "broken.doc"; DOC2.write_bytes(b"\xd0\xcf\x11\xe0" + b"y" * 100)
def bad_conv(path, work): raise W.WordError("no Word here")
W.doc_to_docx = bad_conv
tool.open_file(str(DOC2)); pump(1.0)
check("text-only fallback is editable", not w._readonly and "Converted title" in w.t.get("1.0", "end-1c"))
check("text-only says why", "Only the text" in w.status.cget("text"), w.status.cget("text"))
check("text-only has no path (Save asks where)", w.path is None)
state["save"] = str(T / "textonly.docx")
root.tk.call("tk::TextInsert", str(w.t), "q"); pump(.2)
check("text-only saves as docx", w.save() and (T / "textonly.docx").exists())
# nothing readable at all
def no_text(path): raise W.WordError("bad")
W.doc_text = no_text
DOC3 = T / "weird.doc"; DOC3.write_bytes(b"{\\rtf1 hello}")
tool.open_file(str(DOC3)); pump(.8)
check("failure shows an error and leaves the editor usable", any(l[0] == "err" for l in log) and not w._readonly, log)
# a .doc that is really a docx
shutil.copyfile(SRC_DOCX, T / "disguised.doc")
tool.open_file(str(T / "disguised.doc")); pump(.5)
check("docx named .doc opens directly", "bolded" in w.t.get("1.0", "end-1c") and not w._readonly)
print("FAILED:", fails) if fails else print("ALL OK")
root.destroy(); sys.exit(1 if fails else 0)
