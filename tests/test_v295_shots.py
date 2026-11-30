import os, sys, tempfile
os.environ["HOME"] = tempfile.mkdtemp(); sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import theme, gamewindows as gw
from PIL import Image
root = tk.Tk(); fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
for mode, scheme, accent in (("light", "Default", None), ("dark", "Default", "#e11d48"), ("light", "Default", "#16a34a"), ("dark", "Ocean", None)):
    pal = theme.build_palette(mode, scheme, accent) if hasattr(theme, "build_palette") else theme.PALETTES[mode]
    theme.apply_theme_tree(root, pal)
    d = Path(tempfile.mkdtemp()); g = d / "G.exe"; g.write_text("x"); fl = []
    for i in range(3):
        f = d / f"s{i}.png"; Image.new("RGB", (300, 200), (i * 80, 10, 10)).save(f); fl.append(f)
    class S:
        def list(self, p): return fl
        def delete(self, p, f): pass
    w = gw.ShotsWindow(root, {"path": str(g), "title": "G"}, shots=S()); root.update()
    tag = f"{mode}/{scheme}/{accent}"
    c0, c1 = w.cells[fl[0]], w.cells[fl[1]]
    check(tag + ": nothing picked, all plain", all(c.cget("bg") == pal["bg"] for c in w.cells.values()))
    w.select(fl[1]); root.update()
    check(tag + ": picked one uses the accent", c1.cget("bg") == pal["accent"] and c1.cget("fg") == pal["accent_fg"], (c1.cget("bg"), pal["accent"]))
    check(tag + ": the others stay plain", c0.cget("bg") == pal["bg"] and w.cells[fl[2]].cget("bg") == pal["bg"])
    w.select(fl[2]); root.update(); check(tag + ": moving the pick moves the colour", c1.cget("bg") == pal["bg"] and w.cells[fl[2]].cget("bg") == pal["accent"])
    w.refresh(); root.update(); check(tag + ": still accent after refresh", w.cells[fl[2]].cget("bg") == pal["accent"])
    theme.apply_theme_tree(w, pal); w.paint_selection(); check(tag + ": and after a re-theme", w.cells[fl[2]].cget("bg") == pal["accent"])
    w.destroy()
print("FAILED:", fails) if fails else print("ALL OK")
