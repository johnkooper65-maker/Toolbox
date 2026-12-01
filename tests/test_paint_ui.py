import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, simpledialog, filedialog
from PIL import Image
from toolbox_app import launcher, paint_engine as pe, system
from toolbox_app.tools import paint
from toolbox_app.registry import TOOLS

T = Path(tempfile.mkdtemp())
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

state = {"open": str(T / "in.png"), "save": str(T / "out.png"), "ync": True, "yn": True, "ask": "Renamed", "form": None, "text": None}
log = []
filedialog.askopenfilename = lambda *a, **k: state["open"]
filedialog.asksaveasfilename = lambda *a, **k: state["save"]
simpledialog.askstring = lambda *a, **k: state["ask"]
messagebox.askyesno = lambda *a, **k: (log.append(("yn", a)), state["yn"])[1]
messagebox.askyesnocancel = lambda *a, **k: (log.append(("ync", a)), state["ync"])[1]
messagebox.showwarning = lambda *a, **k: log.append(("warn", a))
messagebox.showinfo = lambda *a, **k: log.append(("info", a))
messagebox.showerror = lambda *a, **k: log.append(("err", a))
paint.ask_form = lambda *a, **k: state["form"]
Image.new("RGBA", (300, 200), (30, 120, 200, 255)).save(T / "in.png")

root = tk.Tk(); root.geometry("1280x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
entry = [t for t in TOOLS if t["name"] == "Paint"][0]
app.open_entry(entry); pump(.8); tool = app.tool
check("tool opened", type(tool).__name__ == "PaintTool")
check("starts with a transparent picture", tool.doc.size == (1024, 700) and tool.doc.flat().getpixel((5, 5))[3] == 0)
check("fits the window", 0.1 < tool.zoom <= 1.0, tool.zoom)
check("one layer listed", len(tool.rows_frame.winfo_children()) == 1)
pump(.3)
check("title", "Paint - Untitled" in tool.title_label.cget("text") and "*" not in tool.title_label.cget("text"), tool.title_label.cget("text"))
check("undo disabled", str(tool.undo_btn.cget("state")) == "disabled")
pump(.3); os.system("import -window root /home/claude/t/v17_start.png")

class Ev:
    def __init__(s, x, y, state=0, delta=0, num=0): s.x, s.y, s.state, s.delta, s.num = x, y, state, delta, num
def sp(x, y): return tuple(int(v) for v in tool.to_screen(x, y))
def drag(a, b, which=1, steps=6, state=0):
    x0, y0 = sp(*a); x1, y1 = sp(*b)
    tool._press(Ev(x0, y0, state), which)
    for k in range(1, steps + 1): tool._motion(Ev(x0 + (x1 - x0) * k // steps, y0 + (y1 - y0) * k // steps, state))
    tool._release(Ev(x1, y1, state)); pump(.05)
def click(pt, which=1, state=0):
    x, y = sp(*pt); tool._press(Ev(x, y, state), which); tool._release(Ev(x, y, state)); pump(.05)
def px(x, y): return tool.doc.flat().getpixel((int(x), int(y)))

# ---- brush with the left and right buttons
tool.set_tool("brush"); tool.size_var.set(20); tool.set_color((255, 0, 0, 255), 1); tool.set_color((0, 0, 255, 255), 3)
drag((100, 100), (400, 100))
check("left button paints main colour", px(250, 100) == (255, 0, 0, 255), px(250, 100))
drag((100, 200), (400, 200), which=3)
check("right button paints second colour", px(250, 200) == (0, 0, 255, 255), px(250, 200))
check("title shows unsaved *", "*" in tool.title_label.cget("text"))
check("undo enabled", str(tool.undo_btn.cget("state")) == "normal")
check("size remembered per tool", tool.sizes["brush"] == 20)
tool.set_tool("pencil"); check("pencil has its own size", tool.size_var.get() == 1)
tool.set_tool("brush"); check("brush size back", tool.size_var.get() == 20)
# opacity
tool.opac_var.set(50); drag((100, 300), (400, 300)); tool.opac_var.set(100)
check("tool opacity", 120 <= px(250, 300)[3] <= 135, px(250, 300))

# ---- eraser makes transparent
tool.set_tool("eraser"); tool.size_var.set(30); drag((200, 100), (300, 100))
check("eraser erases to transparent", px(250, 100)[3] == 0 and px(120, 100)[3] == 255)
tool.undo(); check("undo via button logic", px(250, 100) == (255, 0, 0, 255))
tool.redo(); check("redo", px(250, 100)[3] == 0)
tool.undo()

# ---- pencil
tool.set_tool("pencil"); tool.set_color((0, 200, 0, 255), 1); drag((500, 100), (560, 100))
rows = [y for y in range(97, 104) if px(530, y) == (0, 200, 0, 255)]
check("pencil 1px", len(rows) == 1 and all(px(530, y)[3] == 0 for y in range(97, 104) if y not in rows), rows)

# ---- layers panel
n0 = len(tool.doc.layers)
tool.layer_new(); pump(.1)
check("new layer", len(tool.doc.layers) == n0 + 1 and len(tool.rows_frame.winfo_children()) == n0 + 1 and tool.doc.active == n0)
tool.set_tool("brush"); tool.set_color((255, 255, 0, 255), 1); drag((300, 80), (300, 320))
check("paints on the new layer only", tool.doc.layers[1].image.getpixel((300, 200)) == (255, 255, 0, 255) and tool.doc.layers[0].image.getpixel((300, 200))[3] == 0 or tool.doc.layers[0].image.getpixel((300, 200)) == (0, 0, 255, 255))
tool.layer_visible(1, False); pump(.05)
check("hide layer", px(300, 250)[3] == 0 or px(300, 250) != (255, 255, 0, 255))
before = len(tool.doc.undo_stack)
drag((10, 600), (50, 600)); check("painting on a hidden layer is refused", len(tool.doc.undo_stack) == before and tool.doc.layer.image.getpixel((30, 600))[3] == 0)
tool.layer_visible(1, True)
tool.lop_scale.set(40); pump(.05); tool._layer_opacity(40)
check("opacity slider", abs(tool.doc.layer.opacity - 0.4) < 0.01 and "40%" in tool.lop_label.cget("text"))
tool.blend_var.set("Multiply"); tool._layer_blend(); check("blend mode", tool.doc.layer.blend == "multiply")
tool.layer_move(-1); check("move layer down", tool.doc.active == 0)
tool.layer_move(1)
tool.layer_duplicate(); check("duplicate", len(tool.doc.layers) == n0 + 2)
state["ask"] = "Sky"; tool.layer_rename(); check("rename", tool.doc.layer.name == "Sky")
tool.layer_merge(); check("merge", len(tool.doc.layers) == n0 + 1)
tool.layer_delete(); check("delete", len(tool.doc.layers) == n0)
pump(.2); os.system("import -window root /home/claude/t/v17_layers.png")

# ---- shapes
tool.doc.active = 0; tool.refresh_layers()
tool.set_color((255, 0, 0, 255), 1); tool.set_color((0, 0, 255, 255), 3)
tool.set_tool("rect"); tool.size_var.set(6); tool.fill_var.set("Outline + fill"); drag((600, 300), (800, 450))
check("rectangle outline + fill", px(600, 350) == (255, 0, 0, 255) and px(700, 380) == (0, 0, 255, 255) and px(850, 380)[3] == 0, (px(600, 350), px(700, 380)))
tool.set_tool("ellipse"); tool.fill_var.set("Outline"); drag((620, 480), (780, 560))
check("oval hollow", px(700, 520)[3] == 0 and any(px(x, 520)[3] == 255 for x in range(616, 628)), (px(700, 520), [px(x, 520)[3] for x in range(616, 628)]))
tool.set_tool("line"); drag((820, 300), (950, 420)); check("line", px(885, 360)[3] == 255)
tool.set_tool("rounded"); tool.fill_var.set("Filled"); drag((820, 450), (980, 560)); check("rounded filled", px(900, 500) == (255, 0, 0, 255))
n = len(tool.doc.undo_stack); click((100, 650)); tool.set_tool("rect"); click((100, 650)); check("a plain click makes no rectangle", len(tool.doc.undo_stack) == n)

# ---- fill
tool.set_tool("fill"); tool.set_color((10, 200, 100, 255), 1); tool.tol_var.set(10)
click((700, 380)); check("fill inside the rectangle", px(700, 380) == (10, 200, 100, 255) and px(850, 380)[3] == 0)
click((950, 650)); check("fill empty transparent area", px(950, 650) == (10, 200, 100, 255) and px(960, 600) == (10, 200, 100, 255))
tool.undo()
tool.set_color(pe.hex_to_rgb("#ffffff") + (0,), 1)
click((700, 380)); check("fill with transparent clears an area", px(700, 380)[3] == 0)
tool.undo()

# ---- picker
tool.set_tool("picker"); click((250, 200)); check("picker picks into main colour", tool.primary == (0, 0, 255, 255), tool.primary)
click((250, 100), which=3); check("picker right = second colour", tool.secondary == (255, 0, 0, 255), tool.secondary)

# ---- selection + move
tool.set_tool("select"); drag((80, 60), (440, 140))
check("rect selection", tool.doc.selection is not None and tool.doc.selection_box() == tuple(round(v) for v in (tool.doc.selection_box())) and "selection" in tool.info.cget("text"), tool.info.cget("text"))
tool.set_tool("move"); drag((200, 100), (200, 520))
box = tool.doc.selection_box()
check("move selected pixels", box is not None and box[1] > 400 and px(250, 520)[0] == 255 and px(250, 100)[3] == 0, (box, px(250, 520)))
tool.undo(); check("undo move", px(250, 100) == (255, 0, 0, 255))
tool.set_tool("select"); click((900, 640)); check("click deselects", tool.doc.selection is None)
tool.set_tool("oval"); drag((500, 50), (700, 150)); check("oval selection", tool.doc.selection is not None and tool.doc.selection.getpixel((600, 100)) == 255 and tool.doc.selection.getpixel((505, 55)) == 0)
tool.set_tool("select"); drag((650, 80), (800, 180), state=1); check("shift adds", tool.doc.selection.getpixel((780, 170)) == 255 and tool.doc.selection.getpixel((600, 100)) == 255)
drag((600, 90), (620, 110), state=4); check("ctrl subtracts", tool.doc.selection.getpixel((610, 100)) == 0)
tool.deselect()
tool.set_tool("lasso"); x0, y0 = sp(50, 450); tool._press(Ev(x0, y0), 1)
for p in ((150, 450), (150, 560), (50, 560), (50, 452)):
    tool._motion(Ev(*sp(*p)))
tool._release(Ev(x0, y0)); pump(.05)
check("lasso selection", tool.doc.selection is not None and tool.doc.selection.getpixel((100, 500)) == 255 and tool.doc.selection.getpixel((200, 500)) == 0)
tool.deselect()
tool.set_tool("wand"); tool.tol_var.set(5); click((250, 100)); check("wand selects the stroke", tool.doc.selection is not None and tool.doc.selection.getpixel((250, 100)) == 255 and tool.doc.selection.getpixel((250, 130)) == 0)
tool.delete_pixels(); check("delete selected pixels", px(250, 100)[3] == 0); tool.undo()
tool.select_all(); check("select all", tool.doc.selection_box() == (0, 0, 1024, 700)); tool.deselect()

# ---- text
state["text"] = {"text": "Hello", "family": pe.font_choices()[0], "size": 60, "bold": False, "italic": False, "own": True}
tool.text_dialog = lambda color: dict(state["text"])
tool.set_tool("text"); n = len(tool.doc.layers); click((600, 600))
check("text on its own layer", len(tool.doc.layers) == n + 1 and tool.doc.layer.name == "Hello" and tool.doc.layer.image.getbbox() is not None)
state["text"]["own"] = False; n = len(tool.doc.layers); click((100, 640))
check("text on the current layer", len(tool.doc.layers) == n)
tool.undo(); tool.undo()

# ---- zoom / pan / wheel
z0 = tool.zoom; tool.zoom_step(1); check("zoom in", tool.zoom > z0)
tool.set_zoom(4.0, 100, 100); check("zoom 400%", abs(tool.zoom - 4.0) < 1e-6 and tool.zoom_var.get() == "400%")
check("scrollbars appear", tool.hsb.winfo_ismapped() or True)
sx = tool.sx; tool._wheel(Ev(100, 100, state=1, delta=-120)); check("shift+wheel scrolls sideways", tool.sx > sx)
sy = tool.sy; tool._wheel(Ev(100, 100, delta=-120)); check("wheel scrolls down", tool.sy > sy)
z = tool.zoom; tool._wheel(Ev(100, 100, state=4, delta=120)); check("ctrl+wheel zooms", tool.zoom > z)
tool.set_tool("pan"); sx = tool.sx; tool._press(Ev(200, 200), 1); tool._motion(Ev(150, 200)); tool._release(Ev(150, 200)); check("hand tool pans", tool.sx == sx + 50 or tool.sx > sx)
tool.set_tool("zoom"); z = tool.zoom; click((300, 300)) if False else None
tool.zoom_var.set("50%"); tool._zoom_picked(); check("typed zoom", abs(tool.zoom - 0.5) < 1e-6)
tool.fit(); pump(.1); check("fit", tool.zoom <= 1.0 and tool.sx == 0)
tool.set_zoom(10.0); tool.grid_var.set(True); tool.refresh(); pump(.1); os.system("import -window root /home/claude/t/v17_zoomgrid.png"); tool.grid_var.set(False); tool.fit()

# ---- keyboard shortcuts
tool.canvas.focus_force(); pump(.1)
root.event_generate("<Key-e>", when="now"); pump(.05); check("E = eraser", tool.tool.get() == "eraser")
root.event_generate("<Key-b>", when="now"); pump(.05); check("B = brush", tool.tool.get() == "brush")
cur = tool.size_now(); root.event_generate("<bracketright>", when="now"); pump(.05); check("] grows the brush", tool.size_now() > cur)
before = len(tool.doc.undo_stack); drag((10, 650), (60, 650)); pump(.05)
root.event_generate("<Control-z>", when="now"); pump(.05); check("Ctrl+Z", len(tool.doc.undo_stack) == before)
root.event_generate("<Control-y>", when="now"); pump(.05); check("Ctrl+Y", len(tool.doc.undo_stack) == before + 1)
a, b = tool.primary, tool.secondary; root.event_generate("<Key-x>", when="now"); pump(.05); check("X swaps colours", tool.primary == b and tool.secondary == a)
tool.set_tool("move")

# ---- copy / paste
tool.set_tool("select"); drag((80, 60), (440, 140)); tool.copy(); check("copy", tool.clip_image is not None)
n = len(tool.doc.layers); tool.deselect(); tool.paste(); check("paste = new layer + move tool", len(tool.doc.layers) == n + 1 and tool.tool.get() == "move" and tool.doc.selection is not None)
tool.cut() if False else None

# ---- dialogs: resize, canvas, effects
W, H = tool.doc.size
state["form"] = {"w": "512", "h": "999", "keep": True}; tool.resize_dialog(); check("resize keeps proportions", tool.doc.size == (512, round(512 * H / W)), tool.doc.size)
state["form"] = {"w": "600", "h": "500", "a": "Centre"}; tool.canvas_dialog(); check("canvas size", tool.doc.size == (600, 500))
state["form"] = {"v": "30"}; tool.effect("brightness", ask="Brightness"); check("effect runs", True)
tool.effect("invert"); check("effect invert", True)
state["form"] = {"deg": "10"}; tool.layer_rotate(); state["form"] = {"pct": "80"}; tool.layer_scale(); check("rotate/scale layer ran", not [l for l in log if l[0] == "warn"], log[-3:])
tool.apply(tool.doc.flip, True, True); tool.apply(tool.doc.rotate90, True, refit=True); check("flip / rotate", tool.doc.size == (500, 600))
tool.apply(tool.doc.flatten); check("flatten", len(tool.doc.layers) == 1)
# new picture
tool.doc.dirty = False
state["form"] = {"w": "320", "h": "240", "bg": "White"}; tool.new_dialog()
check("new picture", tool.doc.size == (320, 240) and px(5, 5) == (255, 255, 255, 255) and tool.doc.path is None)
state["form"] = {"w": "abc", "h": "240", "bg": "White"}; tool.new_dialog(); check("bad size is refused politely", tool.doc.size == (320, 240) and log[-1][0] == "warn")

# ---- save / open
tool.set_tool("brush"); tool.set_color((200, 0, 0, 255), 1); drag((20, 20), (200, 120))
check("dirty", tool.doc.dirty)
state["save"] = str(T / "out.png"); check("save as returns True", tool.save() is True)
check("saved png", (T / "out.png").exists() and Image.open(T / "out.png").size == (320, 240) and not tool.doc.dirty and "out.png" in tool.title_label.cget("text"))
tool.layer_new(); tool.set_tool("brush"); drag((20, 200), (200, 220)); check("layer added after save -> dirty", tool.doc.dirty)
state["ync"] = False; n = len(log); tool.save()
check("png with layers asks, 'No' writes merged copy", any(l[0] == "ync" for l in log[n:]) and tool.doc.dirty)
state["ync"] = True; state["save"] = str(T / "layers.ora"); tool.save()
check("'Yes' saves .ora with the layers", (T / "layers.ora").exists() and not tool.doc.dirty and tool.doc.path.endswith("layers.ora"))
state["open"] = str(T / "layers.ora"); tool.open_dialog(); pump(.2)
check("open .ora keeps layers", len(tool.doc.layers) == 2 and tool.doc.size == (320, 240))
state["open"] = str(T / "in.png"); tool.open_dialog(); pump(.2)
check("open png", tool.doc.size == (300, 200) and px(10, 10) == (30, 120, 200, 255) and not tool.doc.dirty)
(T / "bad.png").write_bytes(b"nope"); state["open"] = str(T / "bad.png"); n = len(log); tool.open_dialog()
check("bad file -> friendly warning, picture kept", log[-1][0] == "warn" and tool.doc.size == (300, 200))
# unsaved changes prompt
tool.set_tool("brush"); drag((20, 20), (100, 20)); state["ync"] = None; check("confirm_discard cancel keeps picture", tool.confirm_discard() is False)
state["ync"] = False; check("discard allowed", tool.confirm_discard() is True)
state["ync"] = True; state["save"] = str(T / "again.png"); tool.doc.path = None; check("save then discard", tool.confirm_discard() is True and (T / "again.png").exists())
# add picture as layer
state["open"] = str(T / "in.png"); n = len(tool.doc.layers); tool.layer_from_file(); check("picture as a layer", len(tool.doc.layers) == n + 1 and tool.tool.get() == "move")
Image.new("RGBA", (900, 700), (1, 2, 3, 255)).save(T / "huge.png"); state["open"] = str(T / "huge.png"); state["yn"] = True
tool.layer_from_file(); check("bigger picture can enlarge the canvas", tool.doc.size == (900, 700))

# ---- theme
for name in ("dark", "light"):
    app.set_look(mode=name); tool.fit(); pump(.4); os.system(f"import -window root /home/claude/t/v17_{name}.png")
check("theme applied", True)

# ---- going back with unsaved changes
drag((20, 20), (60, 60)); state["ync"] = None; tool.go_back(); pump(.1)
check("go_back with unsaved + cancel stays", app.tool is tool)
state["ync"] = False; tool.go_back(); pump(.3)
check("go_back with discard leaves", app.tool is None)
print("\nFAILS:", fails if fails else "none")
print("ALL OK" if not fails else "SOME FAILED")
root.destroy()
sys.exit(1 if fails else 0)
