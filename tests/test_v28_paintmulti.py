"""V28: Paint with several pictures open + cut/copy between them."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog
from PIL import Image
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import launcher, paint_engine as pe
from toolbox_app.registry import TOOLS
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
T = Path(tempfile.mkdtemp())
log = []
ans = {"ync": True}
messagebox.showinfo = lambda *a, **k: log.append(("info", a))
messagebox.showwarning = lambda *a, **k: log.append(("warn", a))
messagebox.askyesno = lambda *a, **k: True
messagebox.askyesnocancel = lambda *a, **k: ans["ync"]
Image.new("RGBA", (50, 40), (10, 200, 10, 255)).save(T / "a.png")
Image.new("RGBA", (60, 30), (200, 10, 10, 255)).save(T / "b.png")
root = tk.Tk(); root.geometry("1280x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
app.open_entry([t for t in TOOLS if t["name"] == "Paint"][0]); pump(.8); tool = app.tool

check("starts with one picture", len(tool.projects) == 1 and tool.cur == 0)
tool.open_path(str(T / "a.png")); pump(.2)
check("empty untouched picture is replaced", len(tool.projects) == 1 and tool.doc.path.endswith("a.png"))
tool.open_path(str(T / "b.png")); pump(.2)
check("second file opens in a new tab", len(tool.projects) == 2 and tool.cur == 1 and tool.doc.path.endswith("b.png"))
tool.open_path(str(T / "a.png")); pump(.2)
check("already open file just switches", len(tool.projects) == 2 and tool.cur == 0)
tabs = [w for fr in tool.tabbar.winfo_children() for w in fr.winfo_children()]
check("tab buttons drawn", len(tabs) >= 4, len(tabs))

# draw on a, switch, view state kept
tool.set_zoom(2.0); pump(.1)
da = tool.doc
da.select_rect = None
tool.doc.set_selection(tool.doc.shape_mask("rect", (5, 5, 25, 25)), "replace")
tool.switch_project(1); pump(.1)
check("switch shows other picture", tool.doc.path.endswith("b.png") and tool.cur == 1)
tool.switch_project(0); pump(.1)
check("view and selection kept per picture", abs(tool.zoom - 2.0) < 1e-6 and tool.doc.selection_box() == (5, 5, 25, 25), (tool.zoom, tool.doc.selection_box()))

# copy to other
nb = len(tool.projects[1]["doc"].layers)
check("send copy", tool.send_to(1, cut=False)); pump(.1)
check("lands in target, target is shown", tool.cur == 1 and len(tool.doc.layers) == nb + 1 and tool.doc.dirty)
src = tool.projects[0]["doc"]
check("source untouched by copy", src.layer.image.getpixel((10, 10)) == (10, 200, 10, 255))
check("pasted pixels are green", tool.doc.layer.image.getpixel((10, 10)) == (10, 200, 10, 255), tool.doc.layer.image.getpixel((10, 10)))
# cut
tool.switch_project(0); pump(.1)
check("send cut", tool.send_to(1, cut=True)); pump(.1)
check("cut cleared source", src.layer.image.getpixel((10, 10))[3] == 0 and src.layer.image.getpixel((40, 35)) == (10, 200, 10, 255))
check("cut landed in target", len(tool.projects[1]["doc"].layers) == nb + 2)
# undo in target only undoes target
tool.undo(); pump(.1)
check("undo is per picture", len(tool.doc.layers) == nb + 1 and src.layer.image.getpixel((10, 10))[3] == 0)

# menus
tool.switch_project(0); pump(.1)
m = tool.copy_to_menu; m.configure(postcommand=lambda: None); tool._fill_send_menu(m, False)
check("menu lists the other picture", m.index("end") == 0 and "b.png" in m.entrycget(0, "label"), m.entrycget(0, "label"))
# right-click on a selector tool -> popup
shown = []
tool.selection_popup = lambda e: shown.append(e)
tool.set_tool("select", say=False); pump(.1)
class Ev:
    def __init__(s, x, y, state=0): s.x, s.y, s.state, s.x_root, s.y_root = x, y, state, x, y
tool._press(Ev(100, 100), 3)
check("right-click with a selection tool opens the menu", len(shown) == 1 and tool.op is None)
tool.set_tool("brush", say=False); tool._press(Ev(100, 100), 3); tool._release(Ev(100, 100))
check("right-click with the brush still paints", len(shown) == 1)

# new picture -> new tab
import tkinter.simpledialog as sd
import toolbox_app.tools.paint as paintmod
paintmod.ask_form = lambda *a, **k: {"w": "30", "h": "20", "bg": "White"}
tool.new_dialog(); pump(.2)
check("New makes a new tab", len(tool.projects) == 3 and tool.cur == 2 and tool.doc.size == (30, 20))

# closing: dirty prompts
tool.doc.paste_image(Image.new("RGBA", (5, 5), (0, 0, 0, 255)), (1, 1))
check("needs saving", tool.needs_saving())
ans["ync"] = None
check("cancel keeps it open", tool.close_project(2) is False and len(tool.projects) == 3)
ans["ync"] = False
check("don't save closes it", tool.close_project(2) and len(tool.projects) == 2)
check("tab strip follows", len([w for fr in tool.tabbar.winfo_children() for w in fr.winfo_children()]) >= 4)
# close all but one
tool.close_others(0); pump(.1)
check("close others", len(tool.projects) == 1 and tool.doc.path.endswith("a.png") or len(tool.projects) == 1)
# last one closes into an empty picture
tool.projects[0]["doc"].dirty = False
tool.close_project(0); pump(.1)
check("closing the last picture leaves an empty one", len(tool.projects) == 1 and tool.doc.path is None)
# full flow with many tabs
for i in range(14):
    tool.add_project(pe.PaintDocument(10, 10))
check("limit on open pictures", len(tool.projects) == tool.MAX_PROJECTS, len(tool.projects))
# save_for_close saves dirty ones
tool.projects[1]["doc"].dirty = True
saved = []
tool.save = lambda: (saved.append(tool.cur), setattr(tool.doc, "dirty", False), True)[2]
ans["ync"] = True
check("save_for_close walks dirty pictures", tool.save_for_close() and saved == [1], saved)
check("confirm_discard clean", tool.confirm_discard())
root.destroy()
print("ALL OK" if not fails else f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
