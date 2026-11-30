import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import core
core.DATA_DIR = Path(tempfile.mkdtemp())
from toolbox_app.tools.malwarechecker import MalwareCheckerTool
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("900x900+0+0")
def pump(t=.3):
    e = time.time() + t
    while time.time() < e: root.update(); time.sleep(.02)
def make():
    t = MalwareCheckerTool(root, lambda: None); t.pack(fill="both", expand=True); pump(.4); return t
t = make(); nb = t._tab_notebook
check("normal order first", t.current_tab_order() == ["scan", "quarantine"] and t.selected_tab_id() == "scan")
# real mouse drag with generated events: grab 'Scan' and drop on the right half of 'Quarantine'
y = 12
nb.event_generate("<ButtonPress-1>", x=30, y=y); pump(.1)
for x in range(30, 300, 6):
    nb.event_generate("<B1-Motion>", x=x, y=y); pump(.02)
nb.event_generate("<ButtonRelease-1>", x=300, y=y); pump(.2)
check("dragging moved the tab", t.current_tab_order() == ["quarantine", "scan"], t.current_tab_order())
check("order saved", t.saved_tab_order() == ["quarantine", "scan"])
t.destroy(); pump(.1)
t2 = make()
check("reopens in the saved order and on the first tab", t2.current_tab_order() == ["quarantine", "scan"] and t2.selected_tab_id() == "quarantine", (t2.current_tab_order(), t2.selected_tab_id()))
# a plain click does not reorder
nb = t2._tab_notebook
nb.event_generate("<ButtonPress-1>", x=120, y=12); nb.event_generate("<ButtonRelease-1>", x=120, y=12); pump(.2)
check("a click selects without moving", t2.current_tab_order() == ["quarantine", "scan"] and t2.selected_tab_id() == "scan")
t2.reset_tab_order(); pump(.1)
check("reset restores the normal order", t2.current_tab_order() == ["scan", "quarantine"] and t2.saved_tab_order() == [])
# unknown / new tabs go to the end
t2.save_tab_order(["quarantine", "gone"]); t2.destroy(); t3 = make()
check("unknown ids ignored, rest appended", t3.current_tab_order() == ["quarantine", "scan"])
# only-tab mode ignores the drag and keeps its tab
t3.destroy(); t4 = make(); t4.show_only_tab("scan"); t4.apply_tab_order(); pump(.1)
check("single-tab mode keeps its own tab", t4.selected_tab_id() == "scan")
print("ALL OK" if not fails else fails)
root.destroy()
