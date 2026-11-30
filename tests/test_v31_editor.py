"""V31: sideways scrolling in the text editor."""
import os, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import viewer as V, texteditor as TE
V.use_palette()
bad = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: bad.append(n)
D = tempfile.mkdtemp() + "/"
open(D + "long.txt", "w").write(("word " * 800) + "\nshort\n")
root = tk.Tk(); root.geometry("900x600+0+0")
app = V.Viewer(root, D + "long.txt")
def pump(s):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.006)
root.update(); app.open(D + "long.txt"); pump(1.0); print(app.kind)
for _ in range(80):
    pump(.1)
    if app.view is not None and app.view.cur is not None: break
ed = app.view; t = ed.cur.text
check("starts wrapped", ed.wrap and str(t.cget("wrap")) == "word")
t.focus_force(); root.update()
t.event_generate("<Shift-MouseWheel>", delta=-120, x=20, y=20); pump(.3)
check("Shift + wheel turns wrapping off so the long line can scroll", not ed.wrap and str(t.cget("wrap")) == "none")
check("and the sideways bar is there", ed.cur.hbar.winfo_ismapped())
before = t.xview()[0]
t.event_generate("<Shift-MouseWheel>", delta=-120, x=20, y=20); pump(.3)
check("it scrolled to the right", t.xview()[0] > before, (before, t.xview()[0]))
t.event_generate("<Shift-MouseWheel>", delta=120, x=20, y=20); pump(.2)
check("and back to the left", t.xview()[0] < 0.01 + before + 0.2)
print("FAILS:", bad); sys.exit(1 if bad else 0)
