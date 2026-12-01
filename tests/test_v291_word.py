import os, sys, tempfile, shutil, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import winintegration as wi, filetypes as ft, core, pdf_engine as pe, word_engine as W
core.DATA_DIR = Path(tempfile.mkdtemp())
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)

class Key:
    def __init__(s, path): s.path = path
    def __enter__(s): return s
    def __exit__(s, *a): return False
class FakeW:
    HKEY_CURRENT_USER = "HKCU"; REG_SZ = 1; REG_NONE = 0; KEY_SET_VALUE = 2
    def __init__(s): s.keys = {}
    def CreateKey(s, hive, path):
        parts = path.lower().split("\\")
        for i in range(1, len(parts) + 1): s.keys.setdefault("\\".join(parts[:i]), {})
        return Key(path)
    def OpenKey(s, hive, path, *a):
        if path.lower() not in s.keys: raise FileNotFoundError(path)
        return Key(path)
    def SetValueEx(s, k, name, _r, t, v): s.keys[k.path.lower()][name] = v
    def QueryValueEx(s, k, name):
        d = s.keys[k.path.lower()]
        if name not in d: raise FileNotFoundError(name)
        return d[name], 1
    def DeleteValue(s, k, name):
        d = s.keys[k.path.lower()]
        if name not in d: raise FileNotFoundError(name)
        del d[name]
    def EnumKey(s, k, i):
        pre = k.path.lower() + "\\"
        kids = sorted({p[len(pre):].split("\\")[0] for p in s.keys if p.startswith(pre)})
        if i >= len(kids): raise OSError("done")
        return kids[i]
    def DeleteKey(s, hive, path):
        pre = path.lower() + "\\"
        if path.lower() not in s.keys: raise FileNotFoundError(path)
        if any(p.startswith(pre) for p in s.keys): raise OSError("has subkeys")
        del s.keys[path.lower()]

w = FakeW()
# ---- registration
check(".doc belongs to the Word group", ft.group_of("a.doc") == "docx" and ft.group_of("a.DOCX") == "docx")
check("archives have a group", ft.group_of("x.rar") == "archive" and ft.group_of("x.7z") == "archive" and ft.GROUPS["archive"][3] == "view")
check("archive group is in Settings order", "archive" in ft.ORDER)
check("jar/apk/exe never taken over", not {".jar", ".apk", ".exe", ".msi", ".bat"} & set(ft.GROUPS["archive"][2]))
check("word menu covers .doc", ".doc" in wi.GROUPS["word"][0] and ".doc" not in wi.SCAN_ONLY)
p = ft.ensure_icon("archive"); check("archive icon is drawn", p and os.path.getsize(p) > 500)
st = wi.register_group("archive", w, lambda: None)
check("archive registers", st in ("registered", "partial") and any(k.endswith(".zip\\openwithprogids") for k in w.keys), st)
check("archive opens in viewer", "--view" in w.keys["software\\classes\\toolbox.archive\\shell\\open\\command"][""])
st = wi.register_group("docx", w, lambda: None)
check(".doc listed for Toolbox.Docx", ".doc\\openwithprogids" in " ".join(k.replace("software\\classes\\", "") + "\\" for k in w.keys) or any(k.endswith("\\.doc\\openwithprogids") for k in w.keys))
wi.unregister_group("archive", w, lambda: None)
check("archive unregisters", not any("toolbox.archive" in k for k in w.keys))
# ---- Open with > Toolbox for every file
check("open-with off at first", wi.open_with_state(w) == "none")
wi.install_open_with(w, lambda: None)
check("open-with installed", wi.open_with_state(w) == "on")
name = wi.open_with_name().lower()
check("open-with list entry on all files", ("software\\classes\\*\\openwithlist\\" + name) in w.keys)
check("open-with command views the file", "--view" in w.keys["software\\classes\\applications\\" + name + "\\shell\\open\\command"][""])
wi.install_context_menu(w, lambda: None)
check("context menu still on", wi.context_menu_state(w) == "on")
wi.remove_context_menu(w, lambda: None)
check("removing menu removes open-with", wi.open_with_state(w) == "none" and not any("openwithlist" in k and name in k for k in w.keys))
# ---- reading .doc
doc = "/home/claude/t/dfix/t.doc"
paras = W.doc_text(doc)
check("doc text read directly", paras[0] == "Quarterly report" and "café ünïcode" in paras[1] and "First paragraph." in paras[1], paras)
check("tab kept", "tab\there" in paras[2])
check("table rows split", paras[3] == "a\tb" and paras[4] == "c\td", paras)
try:
    W.doc_text("/home/claude/t/dfix/t.docx"); check("docx is not a doc", False)
except W.WordError: check("docx is not a doc", True)
bad = tempfile.mkdtemp() + "/bad.doc"; open(bad, "wb").write(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600)
try: W.doc_text(bad); check("damaged doc raises", False)
except Exception as e: check("damaged doc raises WordError", isinstance(e, W.WordError), type(e))
# ---- opening in the PDF engine
t = time.time(); d = pe.PdfDocument.open(doc); dt = time.time() - t
check(".doc opens (conversion)", d.page_count >= 1 and "Quarterly report" in d.doc[0].get_text(), d.doc[0].get_text()[:80])
check(".doc keeps its own name", d.suggested.name == "t.doc" and d.format == "doc", (d.suggested, d.format))
d.close()
d = pe.PdfDocument.open("/home/claude/t/dfix/t.docx")
check(".docx keeps its own name", d.suggested.name == "t.docx" and d.format == "docx")
d.close()
# without Word / LibreOffice: own reader
real = W.find_soffice; W.find_soffice = lambda: None
d = pe.PdfDocument.open(doc)
txt = d.doc[0].get_text()
check("fallback reader shows the text", "Quarterly report" in txt and "First paragraph" in txt, txt[:100])
check("fallback tells the person", "plain text" in d.notice, d.notice)
d.close()
W.find_soffice = real
# epub still becomes .pdf
d = pe.PdfDocument.open("/home/claude/t/dfix/t.epub"); check("epub suggests .pdf", d.suggested.name == "t.pdf" and d.format == "pdf"); d.close()
# ---- saving
d = pe.PdfDocument.open("/home/claude/t/dfix/t.docx")
out = Path(tempfile.mkdtemp())
n = d.save(out / "o.docx"); check("save as docx", (out / "o.docx").stat().st_size == n and n > 1000)
import zipfile; check("docx is a zip with document.xml", "word/document.xml" in zipfile.ZipFile(out / "o.docx").namelist())
check("path follows the save", d.path == out / "o.docx" and d.format == "docx" and not d.dirty)
d2 = pe.PdfDocument.open(out / "o.docx"); check("saved docx reopens", d2.page_count >= 1 and "Quarterly" in d2.doc[0].get_text() or d2.page_count >= 1); d2.close()
n = d.save(out / "o.doc"); check("save as doc", (out / "o.doc").read_bytes()[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", n)
d3 = pe.PdfDocument.open(out / "o.doc"); check("saved doc reopens", d3.page_count >= 1); d3.close()
n = d.save(out / "o.pdf"); check("save as pdf", (out / "o.pdf").read_bytes()[:5] == b"%PDF-" and d.format == "pdf")
W.find_soffice = lambda: None
try: d.save(out / "o2.doc"); check("doc save without tools explains", False)
except pe.PdfError as e: check("doc save without tools explains", "docx or PDF" in str(e), e)
W.find_soffice = real
# locked pdf -> docx
d.close()
src = pe.pymupdf.open(); pg = src.new_page(); pg.insert_text((72, 72), "secret text")
pdfb = src.tobytes(encryption=pe.pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw"); (out / "lock.pdf").write_bytes(pdfb)
dl = pe.PdfDocument.open(out / "lock.pdf", "pw"); dl.save(out / "lock.docx")
import docx as pydocx
check("locked pdf saves to docx", "secret text" in " ".join(p.text for p in pydocx.Document(str(out / "lock.docx")).paragraphs))
print("FAILED:", fails or "none")
