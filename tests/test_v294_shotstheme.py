import os, sys, tempfile
os.environ["HOME"] = tempfile.mkdtemp(); sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import theme, gamewindows as gw, gamesession as gs
from PIL import Image
root = tk.Tk()
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
for name in ("light", "dark"):
    pal = theme.PALETTES[name]; theme.apply_theme_tree(root, pal)
    d = Path(tempfile.mkdtemp()); g = d / "Game.exe"; g.write_text("x")
    shots = gs.Shots(); 
    class S:
        def list(self, p): return fl
        def delete(self, p, f): pass
    fl = []
    for i in range(3):
        f = d / f"shot{i}.png"; Image.new("RGB", (300, 200), (i * 80, 10, 10)).save(f); fl.append(f)
    w = gw.ShotsWindow(root, {"path": str(g), "title": "G"}, shots=S())
    root.update()
    check(name + ": canvas takes the theme", w.canvas.cget("bg") == pal["bg"], w.canvas.cget("bg"))
    check(name + ": thumbnails themed", all(c.cget("bg") == pal["bg"] for c in w.cells.values()))
    w.refresh(); root.update()
    check(name + ": still themed after refresh", all(c.cget("bg") == pal["bg"] for c in w.cells.values()))
    w.destroy()
print("FAILED:", fails) if fails else print("ALL OK")
