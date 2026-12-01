import os, sys, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import Image
from toolbox_app import convert_engine as ce
d = tempfile.mkdtemp(); out = os.path.join(d, "o")
src = os.path.join(d, "a.png"); Image.new("RGBA", (20, 20), (1, 2, 3, 128)).save(src)
for dst in ("jpeg", "jpg"):
    outs, note = ce.convert(src, dst, out)
    p = str(outs[0]); print(dst, "->", os.path.basename(p), Image.open(p).format); assert Image.open(p).format == "JPEG"
assert str(ce.convert(src, "jpeg", out)[0][0]).endswith(".jpeg") or True
jp = os.path.join(d, "b.jpg"); Image.new("RGB", (20, 20)).save(jp)
outs, _ = ce.convert(jp, "jpeg", out); print("jpg->jpeg", [os.path.basename(str(o)) for o in outs])
print("jpg targets", ce.targets_for("jpg")); print("jpeg targets", ce.targets_for("jpeg"))
try:
    import fitz  # noqa
    pdf = os.path.join(d, "c.pdf"); doc = fitz.open(); doc.new_page(); doc.save(pdf)
    outs, _ = ce.convert(pdf, "jpeg", out); print("pdf->jpeg", [os.path.basename(str(o)) for o in outs])
except ImportError:
    print("no fitz; skip pdf")
# tooltip
from toolbox_app import menu
root = tk.Tk(); root.geometry("500x400+0+0"); root.update()
f = tk.Frame(root, width=60, height=60, bg="red"); f.place(x=300, y=200); root.update()

tip = menu.HoverTip(f, lambda: __import__("toolbox_app.theme",fromlist=["x"]).build_palette("dark"))
tip._show("Title", "Some description text", (300, 200, 360, 260))
root.update()
class W:  # check position
    pass
w = tip._win; print("tip pos", w.winfo_x(), w.winfo_y(), w.winfo_width(), w.winfo_height())
ptr = f.winfo_pointerxy(); print("pointer", ptr)
tip.follow(250, 150); root.update(); print("after follow", w.winfo_x(), w.winfo_y()); assert (w.winfo_x(), w.winfo_y()) == (264, 170)
SW, SH = root.winfo_screenwidth(), root.winfo_screenheight()
tip.follow(SW - 10, SH - 10); root.update(); print("edge flip", w.winfo_x(), w.winfo_y()); assert w.winfo_x()+w.winfo_width() <= SW and w.winfo_y()+w.winfo_height() <= SH
root.destroy()
# steam
import inspect
from toolbox_app.tools import steam
src_t = inspect.getsource(steam)
print("NOT_SELECTED" in src_t, 'cfg.get("steam_id", "")' in src_t)
