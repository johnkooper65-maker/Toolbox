import os, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import core
core.DATA_DIR = Path(tempfile.mkdtemp())
from toolbox_app import convert_trash as ct
import tkinter as tk
from tkinter import messagebox
from PIL import Image
messagebox.askyesno = lambda *a, **k: False; messagebox.showinfo = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
T = Path(tempfile.mkdtemp())
f = T / "a.txt"; f.write_text("hi")
now = 1000.0
iid = ct.hold(f, now)
check("hold moves the file", iid and not f.exists())
check("pending lists it with time left", ct.pending(now + 60)[0]["left"] == 840)
check("not purged before 15 min", ct.purge_expired(now + 899) == 0 and ct.pending(now + 899))
f.write_text("new")
r = ct.restore(iid, now + 100)
check("restore avoids overwriting", r and r.name == "a (restored).txt" and r.read_text() == "hi" and f.read_text() == "new")
check("nothing pending after restore", not ct.pending(now + 100))
g = T / "b.txt"; g.write_text("x"); ct.hold(g, now)
check("purged after 15 min", ct.purge_expired(now + 901) == 1 and not ct.pending(now) and not any(ct.root().iterdir()))
check("missing file refused", ct.hold(T / "none.txt") is None)
# UI
from toolbox_app.tools.converter import ConverterTool
root = tk.Tk(); root.geometry("820x900")
def pump(t=.5):
    e = time.time() + t
    while time.time() < e: root.update(); time.sleep(.02)
tool = ConverterTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
img = T / "p.png"; Image.new("RGB", (30, 30), "red").save(img)
tool.add_paths([img]); pump(.3)
tool.target_box.choose("jpg"); pump(.2)
tool.delete_var.set(True)
import toolbox_app.tools.converter as C
C.messagebox.askyesno = lambda *a, **k: False
tool.start()
for _ in range(100):
    pump(.1)
    if not tool.busy: break
check("converted file exists", (T / "p.jpg").exists())
check("original removed", not img.exists())
check("undo bar shown", tool.undo_bar.winfo_ismapped(), tool.undo_label.cget("text"))
tool.restore_originals(); pump(.3)
check("original back", img.exists())
check("undo bar hidden", not tool.undo_bar.winfo_ismapped())
# off by default keeps originals
tool.delete_var.set(False); (T / "p.jpg").unlink(); tool.start()
for _ in range(100):
    pump(.1)
    if not tool.busy: break
check("keeps original when off", img.exists())
print("ALL OK" if not fails else fails)
root.destroy()
