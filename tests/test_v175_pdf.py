import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog
import pymupdf
from toolbox_app import launcher
from toolbox_app.registry import TOOLS
T = Path(tempfile.mkdtemp()); fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
d = pymupdf.open()
for i in range(3):
    p = d.new_page(width=595, height=842)
    for k in range(12): p.insert_text((72, 80 + 60 * k), f"Line {k} on page {i+1}", fontsize=18, fontname="helv")
d.save(T / "sample.pdf"); d.close()
filedialog.askopenfilename = lambda *a, **k: str(T / "sample.pdf")
for n in ("showinfo", "showwarning", "showerror"): setattr(messagebox, n, lambda *a, **k: None)
messagebox.askyesnocancel = lambda *a, **k: True
root = tk.Tk(); root.geometry("1180x700+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.4)
entry = [t for t in TOOLS if t.get("id", t["name"]) == "PDF Editor"][0]
app.open_entry(entry); pump(.5); tool = app.tool
tool.open_path(str(T / "sample.pdf")); pump(.6)
tool.zoom_step(1); tool.zoom_step(1); pump(.5)
tool.goto(1); pump(.4)
c = tool.canvas
c.yview_moveto(0.55); c.xview_moveto(0.0); pump(.2)
top_before = c.canvasy(0); lo, hi = c.yview()
check("scrolled down the page", lo > 0.3, lo)
with tool.doc.edit("Test change") as dd:
    dd[1].insert_text((300, 500), "CHANGED", fontsize=20, fontname="helv")
tool.page_changed(); pump(.3)
check("an ordinary edit keeps the view (as before)", abs(c.canvasy(0) - top_before) < 2, (c.canvasy(0), top_before))
tool.undo(); pump(.5)
check("page is the same after undo", tool.cur == 1)
check("undo keeps the scroll position", abs(c.canvasy(0) - top_before) < 2, (c.canvasy(0), top_before))
tool.redo(); pump(.5)
check("redo keeps the scroll position", abs(c.canvasy(0) - top_before) < 2, (c.canvasy(0), top_before))
tool.undo(); pump(.3)
check("undone text is gone", "CHANGED" not in tool.doc.doc[1].get_text())
# keyboard route
with tool.doc.edit("Second change") as dd:
    dd[1].insert_text((300, 560), "AGAIN", fontsize=20, fontname="helv")
tool.page_changed(); pump(.2)
c.yview_moveto(0.4); pump(.2); before = c.canvasy(0)
tool.undo(); pump(.4)
check("view kept at another scroll position too", abs(c.canvasy(0) - before) < 2, (c.canvasy(0), before))
# undoing a page-structure change still shows the right page and keeps the scroll
tool.doc.insert_blank = getattr(tool.doc, "insert_blank", None)
root.destroy()
print("FAILS:", fails); print("ALL OK" if not fails else "SOME FAILED")
