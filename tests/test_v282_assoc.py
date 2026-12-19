import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from pathlib import Path
from toolbox_app import winintegration as wi, system, launcher, settings, filetypes as ft, core, pdf_engine as pe
from PIL import Image
messagebox.showinfo = lambda *a, **k: None
core.DATA_DIR = Path(tempfile.mkdtemp())
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
exec(open("/home/claude/t/test_v26_winint.py").read().split("class Key:")[1].split("w = FakeW()")[0].join(["class Key:", ""]) if False else "")
# a small fake registry (same idea as test_v26_winint)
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
UC = lambda ext: wi.USER_CHOICE_FMT.format(ext=ext).lower()
# ---- the kinds of file
check("kinds are told apart", ft.group_of("a.PNG") == "image" and ft.group_of("a.gif") == "gif" and ft.group_of("x.mkv") == "video"
      and ft.group_of("a.mp3") == "audio" and ft.group_of("a.log") == "text" and ft.group_of("a.pdf") == "pdf"
      and ft.group_of("a.epub") == "epub" and ft.group_of("a.docx") == "docx" and ft.group_of("a.zip") == "archive" and ft.group_of("a.xyz") is None)
check("scripts and web pages are never taken over", not {".bat", ".cmd", ".ps1", ".js", ".html", ".htm", ".py", ".vbs", ".exe", ".reg"} & set(ft.TEXT_ASSOC))
check("no extension in two kinds", len([e for g in ft.GROUPS.values() for e in g[2]]) == len({e for g in ft.GROUPS.values() for e in g[2]}))
# ---- icons
cols = {}
for gid in ft.GROUPS:
    p = ft.ensure_icon(gid)
    im = Image.open(p)
    cols[gid] = ft.make_icon(gid, 64).getpixel((20, 14))
    sizes = im.info.get("sizes") or im.ico.sizes()
    check(f"icon for {gid} is a real multi-size .ico", p.endswith(".ico") and len(sizes) >= 5 and (16, 16) in sizes and (256, 256) in sizes, sizes)
check("every kind has a different colour", len(set(cols.values())) == len(cols), cols)
check("pdf is red, video is orange, audio is blue", cols["pdf"][0] > 180 and cols["pdf"][1] < 90 and cols["video"][0] > 200 and 100 < cols["video"][1] < 170 and cols["audio"][2] > 200)
t1 = ft.icon_path("pdf").stat().st_mtime; ft.ensure_icon("pdf"); check("icons are drawn once, then reused", ft.icon_path("pdf").stat().st_mtime == t1)
# ---- registering
check("all none at first", set(wi.groups_state(w).values()) == {"none"})
keys = dict(wi.group_keys("video"))
cmd = keys["Software\\Classes\\Toolbox.Video\\shell\\open\\command"][""]
check("video opens with the viewer, no launcher", "--view" in cmd and cmd.endswith('"%1"') and "--tool" not in cmd, cmd)
check("video icon is its own .ico", keys["Software\\Classes\\Toolbox.Video\\DefaultIcon"][""].endswith("video-v1.ico"))
check("pdf and docx open in the PDF editor, epub in the Book reader", all('--tool "%s"' % tool in dict(wi.group_keys(g))[f"Software\\Classes\\{ft.progid(g)}\\shell\\open\\command"][""] for g, tool in (("pdf", "PDF Editor"), ("epub", "Book reader"), ("docx", "PDF Editor"))))
check("every video extension is listed", all(f"Software\\Classes\\{e}\\OpenWithProgids" in keys for e in ft.VIDEO_ASSOC))
check("register video -> registered", wi.register_group("video", w, lambda: None) == "registered")
check("the capabilities list the extensions", w.keys["software\\toolbox\\capabilities\\fileassociations"][".mp4"] == "Toolbox.Video" and w.keys["software\\registeredapplications"]["Toolbox"])
for e in ft.VIDEO_ASSOC[:3]: w.keys[UC(e)] = {"ProgId": "Toolbox.Video"}
check("some chosen -> partial", wi.group_state("video", w) == "partial")
for e in ft.VIDEO_ASSOC: w.keys[UC(e)] = {"ProgId": "Toolbox.Video"}
check("all chosen -> default", wi.group_state("video", w) == "default")
w.keys["software\\classes\\toolbox.video\\shell\\open\\command"][""] = "old"
check("old command -> stale", wi.group_state("video", w) == "stale")
st = wi.register_groups(None, w, lambda: None)
check("register all", set(st) == set(ft.ORDER) and all(v in ("registered", "default") for v in st.values()), st)
check("pdf state helper still works", wi.pdf_state(w) == "registered")
check("unregister one leaves the others and the app entry", wi.unregister_group("gif", w, lambda: None) == "none"
      and wi.group_state("video", w) != "none" and "software\\toolbox" in w.keys and ".gif" not in w.keys["software\\toolbox\\capabilities\\fileassociations"])
wi.unregister_groups(None, w, lambda: None)
check("unregister all removes every key of ours", not [k for k in w.keys if "toolbox." in k] and "software\\toolbox" not in w.keys and "toolbox" not in w.keys.get("software\\registeredapplications", {}), [k for k in w.keys if "toolbox" in k][:4])
# ---- right-click menu
check("epub gets Read in Book reader, docx Open with PDF editor", wi.items_for(".epub") == ("viewer", "book", "pdf", "malware") and wi.items_for(".docx") == ("viewer", "pdf", "malware"))
# ---- Settings page
class FakeWin:
    IS_WIN = True
    def __init__(s): s.log = []; s.st = {g: "none" for g in ft.ORDER}; s.system = system; s.opened = True
    def context_menu_state(s): return "off"
    def install_context_menu(s): pass
    def remove_context_menu(s): pass
    def pdf_state(s): return s.st["pdf"]
    def register_pdf(s): s.log.append("register pdf"); s.st["pdf"] = "registered"
    def unregister_pdf(s): s.st["pdf"] = "none"
    def groups_state(s): return dict(s.st)
    def register_group(s, g): s.log.append("register " + g); s.st[g] = "registered"
    def register_groups(s, gs): s.log.append("register all"); [s.st.__setitem__(g, "registered") for g in gs]
    def unregister_group(s, g): s.log.append("unregister " + g); s.st[g] = "none"
    def unregister_groups(s): s.log.append("unregister all"); [s.st.__setitem__(g, "none") for g in s.st]
    def open_default_apps(s): s.log.append("settings"); return s.opened
fw = FakeWin(); settings.SettingsWindow.winint = fw; wi.IS_WIN = True
system.lock_assoc_state = lambda *a, **k: "none"
root = tk.Tk(); root.geometry("900x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.6); app.open_settings(); pump(.4); sw = app._settings; sw.show_page("windows"); pump(.4)
check("a row per kind (not PDF: it has its own card)", set(sw.type_rows) == {"image", "gif", "video", "audio", "text", "epub", "docx", "archive"})
check("rows name their file types", "Videos" in sw.type_rows["video"][0].cget("text") and "mp4" in sw.type_rows["video"][0].cget("text"))
check("each row has an icon", all(g in sw._type_icons for g in sw.type_rows))
sw.make_type_default("video"); check("button registers and opens Windows' page", fw.log[-2:] == ["register video", "settings"] and sw.type_rows["video"][1].cget("text") == "Open Windows' default apps", fw.log)
check("the others are untouched", fw.st["gif"] == "none")
fw.st["video"] = "default"; sw.refresh_windows(); check("default shows 'Stop using Toolbox'", sw.type_rows["video"][1].cget("text") == "Stop using Toolbox")
sw.make_type_default("video"); check("pressing it again unregisters", fw.log[-1] == "unregister video")
sw.make_all_types_default(); check("set up all", fw.log[-2:] == ["register all", "settings"] and set(fw.st.values()) == {"registered"})
sw.remove_all_types(); check("remove all", fw.log[-1] == "unregister all" and set(fw.st.values()) == {"none"})
fw.opened = False; sw.make_type_default("text"); check("if Windows' page can't open it says where to go", "Settings > Apps > Default apps" in sw.win_msg.cget("text"))
root.destroy()
# ---- PDF editor: EPUB and Word
for f, pages in (("dfix/t.docx", 2), ("dfix/t.epub", 2)):
    d = pe.PdfDocument.open("/home/claude/t/" + f)
    check(f"{f} opens as a PDF", d.page_count >= pages and d.path is None and d.suggested.name == ("t.docx" if f.endswith(".docx") else "t.pdf") and not d.dirty)
    out = os.path.join(home, "out.pdf"); d.save(out)
    check(f"{f} can be saved as a real PDF", pe.PdfDocument.open(out).page_count == d.page_count)
d = pe.PdfDocument.open("/home/claude/t/dfix/t.docx")
check("docx keeps text, table and picture", "Big Title" in d.doc[0].get_text() and sum(len(d.doc[i].get_images()) for i in range(d.page_count)) >= 1)
open(os.path.join(home, "bad.docx"), "wb").write(b"not a docx")
try: pe.PdfDocument.open(os.path.join(home, "bad.docx")); ok = False
except pe.PdfError as e: ok = "Word" in str(e)
check("a broken Word file gives a clear message", ok)
open(os.path.join(home, "bad.epub"), "wb").write(b"not an epub")
try: pe.PdfDocument.open(os.path.join(home, "bad.epub")); ok = False
except pe.PdfError as e: ok = "book" in str(e)
check("a broken book gives a clear message", ok)
# the editor tool itself
root = tk.Tk(); root.geometry("1100x800+0+0")
from toolbox_app.tools.pdfeditor import PdfEditorTool
tool = PdfEditorTool(root, lambda: None); tool.pack(fill="both", expand=True)
def pump2(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump2(.5)
tool.open_path("/home/claude/t/dfix/t.epub"); pump2(.8)
check("the PDF editor shows an EPUB", tool.doc is not None and tool.doc.page_count >= 2 and tool.name() == "t.pdf")  # (the engine still can; the Book reader is where books open)
tool.open_path("/home/claude/t/dfix/t.docx"); pump2(.8)
check("... and a Word file goes to the Word tab (its own editor), leaving the open book alone", tool.nb.select() == str(tool.word_tab) and tool.word.path is not None and tool.word.path.name == "t.docx" and tool.doc is not None and tool.doc.source.name == "t.epub")
root.destroy()
print("ALL OK" if not fails else f"FAILED: {fails}")
sys.exit(1 if fails else 0)
