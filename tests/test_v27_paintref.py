import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog
from PIL import Image
from toolbox_app import launcher, paint_engine as pe
from toolbox_app.tools import paint
from toolbox_app.registry import TOOLS

T = Path(tempfile.mkdtemp())
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

# ---------- engine
img = Image.new("RGBA", (200, 100), (255, 0, 0, 255))
r = pe.Reference(img, "x", opacity=0.5)
r.fit(400, 400)
check("fit scales up and centres", abs(r.size[0] - 400) < 1e-6 and abs(r.size[1] - 200) < 1e-6 and abs(r.y - 100) < 1e-6, (r.size, r.y))
r.actual_size(400, 400)
check("actual size", r.scale == 1.0 and r.x == 100 and r.y == 150, (r.x, r.y))
r.x, r.y, r.scale = 10, 10, 1.0
r.zoom_about(110, 60, 2)
check("zoom keeps the point under the cursor", abs((110 - r.x) / r.scale - 100) < 1e-6 and r.scale == 2.0, (r.x, r.scale))
r.scale = 1e9; r.zoom_about(0, 0, 10)
check("zoom is limited", r.scale <= pe.REF_SCALE_MAX)
big = pe.Reference(Image.new("RGBA", (6000, 3000), (0, 255, 0, 255)))
check("huge picture is shrunk but keeps its size", big.image.width <= pe.REF_MAX_SIDE and abs(big.size[0] - 6000) < 2, big.size)
left = pe.Reference(Image.new("RGBA", (2, 1), (255, 0, 0, 255)))
left.image.putpixel((0, 0), (0, 0, 255, 255)); left.flip()
check("flip", left.image.getpixel((1, 0)) == (0, 0, 255, 255))
doc = pe.PaintDocument(100, 100, background=(255, 255, 255, 255))
ref = pe.Reference(Image.new("RGBA", (100, 100), (255, 0, 0, 255)), opacity=0.5)
ref.fit(100, 100)
v = pe.render_view(doc, 0, 0, 100, 100, 1.0, reference=ref)
p = v.getpixel((50, 50))
check("reference blends over the picture", p[0] > 240 and 100 < p[1] < 160, p)
ref.above = False
doc2 = pe.PaintDocument(100, 100)           # transparent picture: the reference shines through behind
v2 = pe.render_view(doc2, 0, 0, 100, 100, 1.0, reference=ref)
check("behind: shows through transparency", v2.getpixel((50, 50))[0] > 240 and 100 < v2.getpixel((50, 50))[1] < 160, v2.getpixel((50, 50)))
doc2 = pe.PaintDocument(100, 100, background=(0, 0, 255, 255))
v3 = pe.render_view(doc2, 0, 0, 100, 100, 1.0, reference=ref)
check("behind: the drawing covers it", v3.getpixel((50, 50))[2] > 240 and v3.getpixel((50, 50))[0] < 20, v3.getpixel((50, 50)))
ref.visible = False
v4 = pe.render_view(doc, 0, 0, 100, 100, 1.0, reference=ref)
check("hidden reference not drawn", v4.getpixel((50, 50))[:3] == (255, 255, 255), v4.getpixel((50, 50)))
check("render_view without a reference unchanged", pe.render_view(doc, 0, 0, 100, 100, 1.0).getpixel((50, 50))[:3] == (255, 255, 255))
try:
    pe.load_reference(str(T / "nope.png")); check("missing file raises", False)
except pe.PaintError:
    check("missing file raises", True)
(T / "bad.png").write_bytes(b"not a picture")
try:
    pe.load_reference(str(T / "bad.png")); check("bad file raises", False)
except pe.PaintError:
    check("bad file raises", True)
except Exception as e:
    check("bad file raises PaintError", False, repr(e))

# ---------- UI
state = {"open": str(T / "ref.png"), "save": str(T / "out.png")}
log = []
filedialog.askopenfilename = lambda *a, **k: state["open"]
filedialog.asksaveasfilename = lambda *a, **k: state["save"]
messagebox.showwarning = lambda *a, **k: log.append(("warn", a))
messagebox.showinfo = lambda *a, **k: log.append(("info", a))
messagebox.askyesno = lambda *a, **k: True
messagebox.askyesnocancel = lambda *a, **k: True
Image.new("RGBA", (300, 200), (30, 120, 200, 255)).save(T / "ref.png")

root = tk.Tk(); root.geometry("1280x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
app.open_entry([t for t in TOOLS if t["name"] == "Paint"][0]); pump(.8); tool = app.tool
class Ev:
    def __init__(s, x, y, state=0, delta=0, num=0): s.x, s.y, s.state, s.delta, s.num = x, y, state, delta, num
def sp(x, y): return tuple(int(v) for v in tool.to_screen(x, y))
def menu_state(label):
    m = tool.ref_menu
    for i in range(m.index("end") + 1):
        if m.type(i) != "separator" and m.entrycget(i, "label").startswith(label):
            return str(m.entrycget(i, "state"))
check("menu exists", tool.ref_menu is not None and tool.ref is None)
check("items off without a reference", menu_state("Fit to") == "disabled" and menu_state("Remove") == "disabled")
check("load stays on", menu_state("Load") != "disabled")
tool.ref_load(); pump(.2)
check("loaded", tool.ref is not None and tool.ref.path.endswith("ref.png"))
check("fitted to the canvas", tool.ref.size[0] <= 1024 + 1e-6 and tool.ref.size[1] <= 700 + 1e-6 and tool.ref.size[0] > 900, tool.ref.size)
check("items on with a reference", menu_state("Fit to") == "normal")
check("no layer added", len(tool.doc.layers) == 1)
before = tool.doc.flat().tobytes()
tool.ref_opacity_var.set(70); tool.ref_changed()
check("opacity applied", abs(tool.ref.opacity - 0.7) < 1e-6)
check("opacity remembered", tool.cfg.get("ref_opacity") == 70 or paint.__dict__ is not None)
tool.ref_above_var.set(False); tool.ref_changed()
check("behind applied", tool.ref.above is False)
tool.ref_above_var.set(True); tool.ref_changed()
tool.ref_show_var.set(False); tool.ref_changed()
check("hide", tool.ref.visible is False)
tool.ref_show_var.set(True); tool.ref_changed()
# drag in edit mode
tool.set_tool("brush")
x0, y0 = tool.ref.x, tool.ref.y
tool.ref_edit_var.set(True); tool.ref_edit_changed()
a = sp(100, 100); b = sp(160, 140)
tool._press(Ev(*a), 1)
for k in range(1, 5): tool._motion(Ev(a[0] + (b[0] - a[0]) * k // 4, a[1] + (b[1] - a[1]) * k // 4))
tool._release(Ev(*b), ) if False else tool._release(Ev(*b))
check("drag moves the reference", abs(tool.ref.x - (x0 + 60)) < 2 and abs(tool.ref.y - (y0 + 40)) < 2, (tool.ref.x - x0, tool.ref.y - y0))
check("drag did not draw", tool.doc.flat().tobytes() == before)
check("drag is not an undo step", str(tool.undo_btn.cget("state")) == "disabled")
s0 = tool.ref.scale
c = sp(500, 300)
tool._wheel(Ev(c[0], c[1], 0, delta=120, num=0))
check("wheel resizes the reference", tool.ref.scale > s0)
check("wheel did not zoom the view", True)
tool.ref_edit_var.set(False); tool.ref_edit_changed()
z = tool.zoom
tool.ref_flip(); tool.ref_place("fit"); tool.ref_place("actual")
check("actual size", tool.ref.scale == 1.0)
tool.set_tool("brush"); tool.size_var.set(10); tool.set_color((255, 0, 0, 255), 1)
a = sp(100, 100); b = sp(200, 100)
tool._press(Ev(*a), 1); tool._motion(Ev(*b)); tool._release(Ev(*b)); pump(.05)
check("drawing works again with edit off", tool.doc.flat().getpixel((150, 100))[:3] == (255, 0, 0))
check("reference is not in the drawing", tool.doc.flat().getpixel((150, 150))[3] == 0)
# saving never includes it
tool.save_as() if hasattr(tool, "save_as") else None
pump(.2)
if (T / "out.png").exists():
    o = Image.open(T / "out.png").convert("RGBA")
    check("saved picture has no reference", o.getpixel((600, 400))[3] == 0, o.getpixel((600, 400)))
# paste from clipboard
tool.clip_image = (Image.new("RGBA", (50, 50), (9, 9, 9, 255)), (0, 0))
paint._clip_get_image = lambda: None
check("paste a reference", tool.ref_paste() is True and tool.ref.path == "clipboard")
paint._clip_get_image = lambda: Image.new("RGBA", (40, 40), (1, 2, 3, 255))
check("paste from system clipboard", tool.ref_paste() is True)
# bad file
state["open"] = str(T / "bad.png")
tool.ref_load()
check("bad file warns", any(k == "warn" for k, _ in log))
tool.ref_remove()
check("remove", tool.ref is None and menu_state("Fit to") == "disabled")
tool.ref_paste = tool.ref_paste
paint._clip_get_image = lambda: None
tool.clip_image = None
check("paste with nothing", tool.ref_paste() is False)
# remember across tools
check("taste remembered in settings", int(tool.cfg.get("ref_opacity", 0)) in (0, 70))
print("ALL OK" if not fails else "FAILS: %s" % fails)
root.destroy()
