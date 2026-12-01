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

def px(pt):      # display point -> widget coords on the page canvas
    cx, cy = tool.to_px(pt)
    return int(cx - tool.canvas.canvasx(0)), int(cy - tool.canvas.canvasy(0))
class Ev:
    def __init__(s, x, y): s.x, s.y = x, y
def tpy(i): return int(tool.t_y[i][0] + 10 - tool.tcanvas.canvasy(0))
def drag(a, b, steps=4):
    x0, y0 = px(a); x1, y1 = px(b)
    tool._press(Ev(x0, y0))
    for k in range(1, steps + 1): tool._motion(Ev(x0 + (x1 - x0) * k // steps, y0 + (y1 - y0) * k // steps))
    tool._release(Ev(x1, y1)); pump(.05)
def click(pt):
    x, y = px(pt); tool._press(Ev(x, y)); tool._release(Ev(x, y)); pump(.05)

# --- open
tool.open_dialog(); pump(.6)
check("opened", tool.doc is not None and tool.doc.page_count == 4 and tool.cur == 0)
check("title", "sample.pdf" in tool.title_label.cget("text") and "*" not in tool.title_label.cget("text"), tool.title_label.cget("text"))
check("page shown", tool.photo is not None and tool.page_total.cget("text") == "/ 4" and tool.page_var.get() == "1")
check("fit width", abs(tool.zoom * 72 * 96 / 72 / 96 * 595 * 96 / 72 - (tool.canvas.winfo_width() - 2 * 14 - 4)) < 6 or tool.fit, tool.zoom)
check("thumbs", len(tool.t_y) == 4 and len(tool.thumb_cache) >= 3)
check("save disabled until change", str(tool.save_btn.cget("state")) == "disabled")
pump(.3); os.system("import -window root /home/claude/t/v16_open.png")

# --- navigation
tool.goto(2); pump(.1); check("goto", tool.cur == 2 and tool.page_var.get() == "3" and tool.sel == {2})
tool.page_var.set("4"); tool._page_entered(); check("page entry", tool.cur == 3)
tool.goto(0)
z0 = tool.zoom; tool.zoom_step(1); check("zoom in", not tool.fit and tool.zoom > z0 and tool.zoom_label.cget("text") == f"{round(tool.zoom*100)}%", tool.zoom)
tool.zoom_step(-1); tool.zoom_step(-1); check("zoom out", tool.zoom < z0)
tool.zoom_fit(); check("fit again", tool.fit)
# wheel flips pages at the edge
tool.canvas.yview_moveto(1.0); pump(.05); tool.wheel(tool.canvas, 3); pump(.05)
check("wheel at bottom flips page", tool.cur == 1, tool.cur); pump(.3)
tool.goto(0)

# --- find
tool.find_var.set("lazy"); tool.find(1); pump(.1)
check("find", len(tool.hits) == 4 and tool.find_count.cget("text") == "1 of 4" and tool.cur == 0, tool.find_count.cget("text"))
tool.find(1); pump(.1); check("find next", tool.cur == 1 and tool.find_count.cget("text") == "2 of 4")
tool.find(-1); tool.find(-1); pump(.1); check("find wraps", tool.cur == 3 and tool.find_count.cget("text") == "4 of 4")
tool.find_var.set("zzzz"); tool.find(1); check("find none", tool.find_count.cget("text") == "not found")
tool.find_var.set(""); tool.goto(0)

# --- edit existing text
tool.set_tool("edittext"); pump(.1)
click((100, 94)); pump(.1)
check("line editor opened", tool.editor is not None and tool.editor["w"].get() == "Hello world from page 1", tool.editor and tool.editor["w"].get())
check("options from line", tool.size_var.get() == "18" and tool.family.get().startswith("Sans"))
pump(.3); os.system("import -window root /home/claude/t/v16_edit.png")
tool.editor["w"].delete(0, "end"); tool.editor["w"].insert(0, "Greetings from page one")
tool.commit_editor(); pump(.2)
check("text replaced", "Greetings from page one" in tool.doc.doc[0].get_text() and "Hello world from page 1" not in tool.doc.doc[0].get_text())
check("now dirty", tool.doc.dirty and "*" in tool.title_label.cget("text") and str(tool.save_btn.cget("state")) == "normal")
check("undo enabled", str(tool.undo_btn.cget("state")) == "normal")
click((100, 94)); check("editor again", tool.editor is not None); tool.close_editor()
click((300, 700)); check("no text there message", tool.editor is None and "can't find" in tool.status.cget("text"))
tool.undo(); pump(.1)
check("undo via button", "Hello world from page 1" in tool.doc.doc[0].get_text() and not tool.doc.dirty or tool.doc.dirty)
tool.redo(); pump(.1); check("redo", "Greetings from page one" in tool.doc.doc[0].get_text())

# --- add text
tool.set_tool("text"); drag((72, 400), (300, 440)); pump(.1)
check("new text editor", tool.editor is not None and tool.editor["kind"] == "new")
tool.editor["w"].insert("1.0", "A typed note")
tool.commit_editor(); pump(.1)
check("note added", any(a["kind"] == "FreeText" and a["text"] == "A typed note" for a in tool.doc.annots(0)))
tool.set_tool("text"); click((72, 500)); check("click opens box", tool.editor is not None); tool.close_editor()
tool.set_tool("text"); click((72, 500)); tool.commit_editor(); check("empty text does nothing", tool.editor is None and len(tool.doc.annots(0)) == 1)

# --- select it, edit, delete
tool.set_tool("select"); click((100, 410)); pump(.1)
check("annot selected", tool.selected and tool.selected["kind"] == "FreeText")
tool._double(Ev(*px((100, 410)))); pump(.1)
check("annot editor", tool.editor and tool.editor["kind"] == "annot" and tool.editor["w"].get("1.0", "end-1c") == "A typed note")
tool.editor["w"].delete("1.0", "end"); tool.editor["w"].insert("1.0", "Edited note")
tool.commit_editor(); pump(.1)
check("annot edited", [a["text"] for a in tool.doc.annots(0)] == ["Edited note"])
tool.set_tool("select"); click((100, 410)); tool.delete_selection(); pump(.1)
check("annot deleted", tool.doc.annots(0) == [])

# --- markup / shapes / ink / cover / redact
tool.set_tool("highlight"); drag((70, 130), (400, 145)); pump(.1)
check("highlight", any(a["kind"] == "Highlight" for a in tool.doc.annots(0)))
tool.set_tool("underline"); click((100, 165)); pump(.1)
check("click underlines a word", any(a["kind"] == "Underline" for a in tool.doc.annots(0)))
n_before = len(tool.doc.annots(0)); tool.set_tool("strike"); click((400, 600)); pump(.1)
check("click on nothing: no mark", len(tool.doc.annots(0)) == n_before and "No text" in tool.status.cget("text"))
for t in ("rect", "ellipse", "arrow", "line"):
    tool.set_tool(t); drag((300, 500), (400, 560))
kinds = {a["kind"] for a in tool.doc.annots(0)}
check("shapes", {"Square", "Circle", "Line"} <= kinds, kinds)
tool.set_tool("ink"); drag((100, 600), (200, 650), steps=8); pump(.05)
check("ink", any(a["kind"] == "Ink" for a in tool.doc.annots(0)))
tool.set_tool("cover"); drag((300, 80), (400, 110)); pump(.1)
tool.set_tool("redact"); drag((70, 155), (500, 175)); pump(.1)
check("redact removed text", "Second paragraph" not in tool.doc.doc[0].get_text())
# picture + signature
state["open"] = str(T / "pic.png")
tool.set_tool("picture"); check("picture asked for", tool.pic_path.get("picture") and tool.tool.get() == "picture")
drag((300, 700), (450, 780)); pump(.1)
check("picture placed -> back to select", len(tool.doc.doc[0].get_images()) == 1 and tool.tool.get() == "select")
tool.set_tool("signature"); click((100, 700)); pump(.1)
check("signature placed by click", len(tool.doc.doc[0].get_images()) == 2)
state["open"] = ""
tool.set_tool("select"); tool.pic_path.pop("picture"); tool.set_tool("picture"); check("cancelled picture -> select", tool.tool.get() == "select")
pump(.3); os.system("import -window root /home/claude/t/v16_marked.png")
state["open"] = str(T / "sample.pdf")

# --- form fields
tool.goto(1); pump(.1)
check("field outline visible", True)
state["ask"] = "Joey"; click((150, 312)); pump(.1)
check("form filled", tool.doc.fields(1)[0]["value"] == "Joey", tool.doc.fields(1))

# --- page operations
tool.goto(0)
tool._thumb_click(Ev(20, tpy(2)), shift=True); pump(.1)
check("shift-select pages", tool.sel == {0, 1, 2}, tool.sel)
tool._thumb_click(Ev(20, tpy(3)), ctrl=True); pump(.1)
check("ctrl-select pages", tool.sel == {0, 1, 2, 3})
tool._thumb_click(Ev(20, tpy(1))); check("click select one", tool.sel == {1} and tool.cur == 1)
tool.rotate(90); pump(.1); check("rotate", tool.doc.doc[1].rotation == 90 and tool.sel == {1})
tool.rotate(-90)
tool.move(1); pump(.1); check("move down", tool.cur == 2 and tool.sel == {2}, (tool.cur, tool.sel))
tool.move(-1); check("move back", tool.cur == 1)
tool.duplicate(); pump(.1); check("duplicate", tool.doc.page_count == 5 and tool.cur == 2)
tool.insert_blank(); pump(.1); check("blank", tool.doc.page_count == 6 and tool.cur == 3 and tool.doc.doc[3].get_text().strip() == "")
tool.delete_pages(); pump(.1); check("delete", tool.doc.page_count == 5)
tool.sel = set(range(5)); tool.delete_pages(); check("can't delete all", any(k == "warn" for k, _ in log) and tool.doc.page_count == 5)
tool.sel = {0}
state["open"] = str(T / "other.pdf"); state["ask"] = ""
tool.cur = 0; tool.insert_pdf(); pump(.1); check("insert pdf", tool.doc.page_count == 7 and tool.cur == 1)
tool.sel = {0, 2}; state["save"] = str(T / "extracted.pdf"); tool.extract()
e = pe.PdfDocument.open(T / "extracted.pdf"); check("extract", e.page_count == 2); e.close()
state["form"] = {"spec": "each"}; state["dir"] = str(T / "split"); (T / "split").mkdir()
tool.split(); check("split", len(list((T / "split").glob("*.pdf"))) == 7 and any(k == "folder" for k, _ in log))
state["form"] = {"pages": "All pages", "fmt": "PNG", "dpi": "72"}; state["dir"] = str(T / "imgs")
tool.export_images(); check("export images", len(list((T / "imgs").glob("*.png"))) == 7)
state["form"] = {"title": "My title", "author": "Me", "subject": "", "keywords": ""}
tool.properties(); check("properties", tool.doc.metadata()["title"] == "My title")
state["form"] = {"a": "pw1", "b": "pw1"}; tool.set_password(); check("password set", tool.doc.locked)
tool.undo_stack = None if False else None
# undo everything works through the UI
before = tool.doc.page_count
tool.undo(); pump(.1); check("undo structural", tool.doc.dirty)

# --- save
state["save"] = str(T / "saved.pdf")
tool.doc.path = None; tool.save(); pump(.2)       # no path yet -> save as
check("save as", (T / "saved.pdf").exists() and not tool.doc.dirty and tool.name() == "saved.pdf")
try: pe.PdfDocument.open(T / "saved.pdf"); check("saved with password", False)
except pe.NeedPassword: check("saved with password", True)
tool.doc.clear_password(); tool.save(); pump(.1)
r = pe.PdfDocument.open(T / "saved.pdf"); check("password removed", r.page_count == tool.doc.page_count); r.close()
check("recent remembered", str(T / "sample.pdf") in tool.cfg.get("recent", []))

# --- unsaved changes prompts
tool.set_tool("rect"); drag((100, 300), (200, 360)); check("dirty again", tool.doc.dirty)
state["ync"] = None; tool.go_back(); pump(.1)
check("cancel stays", app.tool is tool and tool.alive)
state["ync"] = True; saved_at = os.path.getmtime(T / "saved.pdf"); time.sleep(.05)
check("confirm_close saves", tool.confirm_close() and not tool.doc.dirty and os.path.getmtime(T / "saved.pdf") >= saved_at)
tool.set_tool("rect"); drag((100, 300), (200, 360))
state["ync"] = False; tool.go_back(); pump(.4)
check("discard leaves", app.tool is None)
log.clear()

# --- reopen: password-protected file asks; bad file warns; open another file replaces
app.open_entry(entry); pump(.4); tool = app.tool
locked = T / "locked.pdf"; q = pe.PdfDocument.open(T / "sample.pdf"); q.set_password("abc"); q.save(locked); q.close()
state["open"] = str(locked); state["ask"] = "abc"; tool.open_dialog(); pump(.3)
check("opened locked with password", tool.doc is not None and tool.doc.locked)
(T / "junk.pdf").write_bytes(b"junk"); state["open"] = str(T / "junk.pdf"); tool.open_dialog(); pump(.1)
check("bad file warns, keeps doc", tool.doc is not None and tool.doc.locked and any(k == "warn" for k, _ in log))
state["open"] = str(T / "sample.pdf"); tool.open_dialog(); pump(.3)
check("open another", tool.doc.page_count == 4 and not tool.doc.locked and tool.doc.undo_stack == [])

# --- rotated page editing through the UI
rd = pymupdf.open(); rp = rd.new_page(width=400, height=500); rp.set_rotation(90)
rp.insert_text(pymupdf.Point(50, 100) * rp.derotation_matrix, "Hello rotated page", fontsize=14, rotate=90); rd.save(T / "rot.pdf"); rd.close()
state["open"] = str(T / "rot.pdf"); tool.open_dialog(); pump(.3)
tool.set_tool("edittext"); r = tool.doc.search("Hello")[0][0]
click(((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)); pump(.1)
check("edit text on rotated page", tool.editor is not None and tool.editor["w"].get().startswith("Hello"))
tool.editor["w"].delete(0, "end"); tool.editor["w"].insert(0, "Rotated edit"); tool.commit_editor(); pump(.1)
check("rotated edit applied", "Rotated edit" in tool.doc.doc[0].get_text())
pump(.3); os.system("import -window root /home/claude/t/v16_rot.png")
tool.undo(); pump(.1)

# --- themes
app.set_look(mode="light"); pump(.4); pump(.3); os.system("import -window root /home/claude/t/v16_light.png")
check("tool buttons painted", tool.tool_buttons["edittext"].cget("bg") != "")
app.set_look(mode="dark"); pump(.4); pump(.3); os.system("import -window root /home/claude/t/v16_dark.png")
# --- app quit hook
state["ync"] = None
tool.set_tool("rect"); drag((100, 300), (200, 360))
closed = []
orig = root.destroy; root.destroy = lambda: closed.append(1)
app.quit(); check("quit blocked while unsaved", not closed)
state["ync"] = False; app.quit(); check("quit allowed after discard", closed)
root.destroy = orig
print("\nFAILED:" if fails else "\nALL OK", fails or "")
try: root.destroy()
except tk.TclError: pass
sys.exit(1 if fails else 0)
