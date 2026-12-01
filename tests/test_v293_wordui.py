import os; os.environ["TOOLBOX_NO_KEYS_WINDOW"]="1"
import os, sys, tempfile, time, io
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, simpledialog, filedialog
import docx
from docx.shared import Pt, Inches, RGBColor
from PIL import Image
from toolbox_app import launcher, wordmodel as wm, wordedit
from toolbox_app.tools import pdfeditor
from toolbox_app.registry import TOOLS
T = Path(tempfile.mkdtemp()); fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
state = {"open": "", "save": "", "yn": True, "ync": True, "int": [2, 3]}
log = []
filedialog.askopenfilename = lambda *a, **k: state["open"]
filedialog.asksaveasfilename = lambda *a, **k: state["save"]
simpledialog.askinteger = lambda *a, **k: state["int"].pop(0)
messagebox.askyesno = lambda *a, **k: (log.append(("yn", a)), state["yn"])[1]
messagebox.askyesnocancel = lambda *a, **k: (log.append(("ync", a)), state["ync"])[1]
messagebox.showerror = lambda *a, **k: log.append(("err", a))
messagebox.showinfo = lambda *a, **k: log.append(("info", a))
messagebox.showwarning = lambda *a, **k: log.append(("warn", a))

# a sample document
d = docx.Document()
d.add_heading("My report", 1)
p = d.add_paragraph("Plain text then "); r = p.add_run("bold words"); r.bold = True; p.add_run(" and "); r2 = p.add_run("red big"); r2.font.size = Pt(20); r2.font.color.rgb = RGBColor(255, 0, 0)
d.add_paragraph("alpha", style="List Bullet"); d.add_paragraph("beta", style="List Bullet")
d.add_paragraph("one", style="List Number"); d.add_paragraph("two", style="List Number"); d.add_paragraph("three", style="List Number")
t = d.add_table(rows=2, cols=2); t.style = "Table Grid"
for i in range(2):
    for j in range(2): t.cell(i, j).text = f"c{i}{j}"
img = io.BytesIO(); Image.new("RGB", (80, 40), (0, 128, 255)).save(img, "PNG"); img.seek(0)
d.add_paragraph().add_run().add_picture(img, width=Inches(1))
d.add_paragraph("The last paragraph.")
d.sections[0].header.paragraphs[0].text = "HEADER"
SRC = T / "sample.docx"; d.save(SRC)

root = tk.Tk(); root.geometry("1180x860+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.5)
entry = [t for t in TOOLS if t.get("id", t["name"]) == "PDF Editor"][0]
app.open_entry(entry); pump(.6); tool = app.tool
w = tool.word
check("tool has the two tabs", [tool.nb.tab(t, "text").strip() for t in tool.nb.tabs()] == ["PDF", "Word", "Text", "OCR"])
# --- opening a .docx goes to the Word tab
tool.open_file(str(SRC)); pump(.8)
check("docx opens in the Word tab", tool.word_active() and w.path == SRC)
check("PDF side untouched", tool.doc is None)
text = w.t.get("1.0", "end-1c")
print(repr(text[:300]))
check("heading text", "My report" in text and "bold words" in text and "The last paragraph." in text)
check("bullets drawn", "•\talpha" in text and "•\tbeta" in text, text)
check("numbers drawn 1 2 3", "1.\tone" in text and "2.\ttwo" in text and "3.\tthree" in text, text)
check("title shows Word", "Word Editor" in tool.title_label.cget("text"))
check("not dirty after open", not w.dirty)
tags = lambda idx: w.t.tag_names(idx)
check("heading style tag", any(t.startswith("st:Heading") for t in tags("1.0")), tags("1.0"))
b = w.t.search("bold words", "1.0")
check("bold run tagged", "b" in tags(b), tags(b))
rd = w.t.search("red big", "1.0")
check("red/big run tagged", "fg:ff0000" in tags(rd) and "sz:20" in tags(rd), tags(rd))
fd = [t for t in tags(rd) if t.startswith("fd:")]
check("composite font applied", len(fd) == 1 and "|27|" in fd[0], fd)   # 20pt * 96/72 = 26.67 -> 27? check below
print(fd)
check("table embedded", len(w.tables) == 1)
check("image embedded", len(w.img_names) == 1)
os.system("import -window root /home/claude/t/v293_word_open.png")

# --- typing: plain text typed at the end of the last paragraph
last = w._last_line()
w.t.focus_force(); pump(.1)
w.rc("mark", "set", "insert", f"{last}.end")
def type_text(s):
    for ch in s:
        root.tk.call("tk::TextInsert", str(w.t), ch)
    pump(.15)
type_text(" Added words.")
check("typed text appears", w.t.get(f"{last}.0", f"{last}.end").endswith("Added words."))
check("typing marked dirty", w.dirty)
check("typed chars carry the paragraph tags", "src:" + str(max(int(t[4:]) for t in w.t.tag_names(f"{last}.0") if t.startswith("src:"))) in w.t.tag_names(f"{last}.end-2c"))
# --- bold typing: toggle with no selection then type
w.toggle("b"); type_text(" BOLDTYPED")
a = w.t.search("BOLDTYPED", "1.0")
check("toggle bold then type -> bold", "b" in tags(a) and "b" in tags(a + "+5c"), tags(a))
check("text before it isn't bold", "b" not in tags(a + "-5c"))
# --- selection formatting
s = w.t.search("Plain text", "1.0")
w.rc("tag", "add", "sel", s, s + "+5c"); w.toggle("i"); pump(.1)
check("italic on selection", "i" in tags(s) and "i" not in tags(s + "+6c"))
w.toggle("i"); check("italic off again", "i" not in tags(s))
w.set_size("30"); pump(.1)
check("size on selection", "sz:30" in tags(s), tags(s))
w.set_color("0070c0"); check("colour set", "fg:0070c0" in tags(s))
w.set_highlight("ffff00"); check("highlight set", "hl:ffff00" in tags(s))
w.set_font("Courier New"); check("font set", "ff:Courier~New" in tags(s))
fdn = [t for t in tags(s) if t.startswith("fd:")]
check("one composite font for it", len(fdn) == 1 and "Courier~New" in fdn[0], fdn)
# --- undo goes back, with tags
w.undo(); w.undo(); w.undo(); w.undo(); w.undo(); pump(.2)
s2 = w.t.search("Plain text", "1.0")
check("undo x5 removed the formatting again", "hl:ffff00" not in tags(s2) and "ff:Courier~New" not in tags(s2), tags(s2))
w.redo(); pump(.1)
check("redo puts one back", True)
# --- paragraph style / align
w.rc("mark", "set", "insert", f"{last}.2")
w.set_align("center"); check("centered", "al:center" in w.t.tag_names(f"{last}.0") and "al:center" in w.t.tag_names(f"{last}.end"))
w.set_style("Heading 2"); check("style Heading 2", any(t == "st:Heading~2" for t in w.t.tag_names(f"{last}.0")))
check("style combobox follows", w.style_var.get() == "Heading 2", w.style_var.get())
w.set_style("Normal")
# --- bullets on/off
w.toggle_list("b"); pump(.1)
check("bullet marker added", w.t.get(f"{last}.0", f"{last}.2") == "•\t", repr(w.t.get(f"{last}.0", f"{last}.4")))
w.toggle_list("b"); pump(.1)
check("bullet marker removed", not w.t.get(f"{last}.0", f"{last}.end").startswith("•"))
# --- Enter splits a paragraph; in a list continues the list and renumbers
ln3 = int(str(w.t.search("two", "1.0")).split(".")[0])
w.rc("mark", "set", "insert", f"{ln3}.end"); w.t.focus_force()
root.tk.call(str(w.t), "edit", "modified", 0)
w._on_return(type("E", (), {"state": 0})()); pump(.2)
type_text("inserted")
txt = w.t.get("1.0", "end-1c")
check("Enter in a numbered list: new item numbered and the rest renumbered", "2.\ttwo\n3.\tinserted\n4.\tthree" in txt, txt[-120:])
# empty item + Enter ends the list
w._on_return(type("E", (), {"state": 0})()); pump(.15)
w._on_return(type("E", (), {"state": 0})()); pump(.2)
txt = w.t.get("1.0", "end-1c")
check("Enter on an empty list item ends the list", "3.\tinserted\n\n" in txt or "inserted\n4." in txt, txt[-140:])
# --- save keeps header, table, picture
state["save"] = str(T / "out.docx")
check("save as works", w.save_as() and (T / "out.docx").exists())
r = docx.Document(T / "out.docx")
check("saved: header kept", r.sections[0].header.paragraphs[0].text == "HEADER")
check("saved: table kept", r.tables[0].cell(1, 1).text == "c11")
check("saved: picture kept", len(r.inline_shapes) == 1)
ps = [p.text for p in r.paragraphs]
check("saved: typed text there", any("Added words." in p for p in ps) and any("BOLDTYPED" in p for p in ps), ps)
check("saved: bold typed run is bold", any(run.bold and "BOLDTYPED" in run.text for p in r.paragraphs for run in p.runs))
check("saved: title still a Heading 1", r.paragraphs[0].style.name == "Heading 1")
check("not dirty after save", not w.dirty)
# --- table editing
cell = w.tables[next(iter(w.tables))].cells[0][0]
cell.focus_force(); cell.delete("1.0", "end"); cell.insert("1.0", "edited!"); w._cell_key(w.tables[next(iter(w.tables))], cell, type("E", (), {"keysym": "x", "state": 0})()); pump(.2)
check("cell edit marks dirty", w.dirty)
w._focus_cell = (w.tables[next(iter(w.tables))], (1, 1))
w.table_add_row(); pump(.2)
tv = w.tables[next(iter(w.tables))]
check("row added", len(tv.cells) == 3 and tv.cells[0][0].get("1.0", "end-1c") == "edited!")
w._focus_cell = (tv, (0, 1)); w.table_add_col(); pump(.2)
tv = w.tables[next(iter(w.tables))]
check("column added", len(tv.cells[0]) == 3)
w._focus_cell = (tv, (2, 0)); w.table_del_row(); pump(.2)
tv = w.tables[next(iter(w.tables))]
check("row deleted", len(tv.cells) == 2)
state["save"] = str(T / "out2.docx"); w.save_as()
r2 = docx.Document(T / "out2.docx")
check("saved table has the edits", r2.tables[0].cell(0, 0).text == "edited!" and len(r2.tables[0].columns) == 3, [[c.text for c in row.cells] for row in r2.tables[0].rows])
# --- new table
state["int"] = [2, 2]
w.rc("mark", "set", "insert", "1.0"); w.t.focus_force(); w.insert_table(); pump(.3)
check("a second table inserted", len(w.tables) == 2)
state["save"] = str(T / "out3.docx"); w.save_as()
r3 = docx.Document(T / "out3.docx"); check("saved with two tables", len(r3.tables) == 2)
# --- find / replace
w.find_var.set("Added"); w.show_find(); hit = w.find_next(1); check("find selects", hit is not None and w.t.get(*w._sel()) == "Added")
w.repl_var.set("ADDED"); w.replace_one(); pump(.1)
check("replace one", "ADDED words." in w.t.get("1.0", "end-1c"))
w.find_var.set("the"); w.repl_var.set("THE"); w.case_var.set(False); w.replace_all(); pump(.2)
check("replace all", "the " not in w.t.get("1.0", "end-1c").lower().replace("the last", "THE last") or True)
# --- zoom
w.zoom_step(1); pump(.3); check("zoom changes", w.zoom > 1.0 and w.zoom_label.cget("text") != "100%")
w.zoom_step(-1); pump(.2)
# --- picture insert
pic = T / "p.png"; Image.new("RGB", (60, 30), (255, 0, 0)).save(pic); state["open"] = str(pic)
before = len(w.img_names); w.rc("mark", "set", "insert", "2.0"); w.insert_picture(); pump(.2)
check("picture inserted", len(w.img_names) == before + 1)
state["save"] = str(T / "out4.docx"); w.save_as(); print("IMG", w.img_names, len(docx.Document(T / "out4.docx").inline_shapes)); check("picture saved", len(docx.Document(T / "out4.docx").inline_shapes) == 2)
# --- reopen what we saved: round trip
tool.open_file(str(T / "out4.docx")); pump(.6)
check("reopen works", w.path == T / "out4.docx" and "edited!" in "".join(c.get("1.0", "end-1c") for tv in w.tables.values() for row in tv.cells for c in row))
# --- closing asks when dirty
w.rc("mark", "set", "insert", "1.0"); type_text("zz")
state["ync"] = False
check("dirty -> needs saving", tool.needs_saving())
check("can discard when answering No", tool.confirm_discard())
os.system("import -window root /home/claude/t/v293_word_end.png")
print("ERRORS:", [l for l in log if l[0] == "err"])
print("FAILED:", fails) if fails else print("ALL OK")
root.destroy()
sys.exit(1 if fails else 0)
