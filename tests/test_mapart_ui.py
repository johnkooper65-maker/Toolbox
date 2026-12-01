import os, sys, time, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from tkinter import filedialog
from PIL import Image, ImageDraw
import nbtlib
from toolbox_app import launcher
from toolbox_app.registry import TOOLS
root = tk.Tk(); root.geometry("900x860+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(cond, t=15):
    end = time.time() + t
    while time.time() < end and not cond(): root.update(); time.sleep(.02)
    pump(.1)
# a picture
d = Path(tempfile.mkdtemp()); pic = d / "sunset.png"
im = Image.new("RGB", (600, 300)); dr = ImageDraw.Draw(im)
for y in range(300): dr.line([(0, y), (600, y)], fill=(255, 120 - y // 4, 40 + y // 3))
dr.ellipse([220, 80, 380, 240], fill=(255, 240, 120)); dr.rectangle([0, 230, 600, 300], fill=(20, 40, 90)); im.save(pic)

mc = [t for t in TOOLS if t["name"] == "Minecraft tools"][0]
app.open_entry(mc); pump(.6)
tool = app.tool; tabs = [tool.nb.tab(i, "text").strip() for i in range(tool.nb.index("end"))]
print(tabs); assert tabs == ["Server info", "Skin downloader", "Nether coordinates", "Map art", "Crash analyser"]
tool.nb.select(tool.map_tab); pump(.3)
tab = tool.map_tab
assert tab.art is None and str(tab.save_btn.cget("state")) == "disabled"
assert tab.load_picture(str(pic)); until(lambda: tab.art is not None)
print("layout suggested:", tab.w_var.get(), "x", tab.h_var.get(), "|", tab.info.cget("text").replace("\n", " | "))
assert (tab.w_var.get(), tab.h_var.get()) == ("2", "1") and tab.art.width == 256 and tab.art.height == 128
assert str(tab.save_btn.cget("state")) == "normal"
os.system("import -window root /home/claude/t/v133_mapart_flat.png")
# staircase + options
tab.stair_var.set(True); tab.changed(); gen_before = tab.art
until(lambda: tab.art is not gen_before); assert tab.art.staircase and tab.art.max_height() <= 128
print("stair:", tab.info.cget("text").replace("\n", " | "))
tab.dither_var.set(False); tab.fit_var.set("Crop to fill"); tab.changed(now=True); b = tab.art; until(lambda: tab.art is not b)
tab.adjust["brightness"].set(130); b = tab.art; until(lambda: tab.art is not b)
# presets / custom colours
tab.preset_var.set("All colours (creative)"); tab.pick_preset(); tab.changed(now=True); b = tab.art; until(lambda: tab.art is not b)
assert len(tab.ids) == 60
tab.ids = [1, 3, 29]; tab.preset_var.set("Custom"); tab.changed(now=True); b = tab.art; until(lambda: tab.art is not b)
assert {tab.art.palette[i][0] for i in set(tab.art.indices)} <= {1, 3, 29}; print("custom colours OK")
tab.ids = list(__import__("toolbox_app.mapart", fromlist=["x"]).PRESETS["Survival-friendly (no rare / Nether blocks)"]); tab.stair_var.set(True); tab.changed(now=True); b = tab.art; until(lambda: tab.art is not b)
os.system("import -window root /home/claude/t/v133_mapart_stair.png")
# a stale answer is dropped: bump sizes quickly
tab.w_var.set("3"); tab.w_var.set("2"); tab.changed(now=True); until(lambda: tab.art.width == 256 and "Converting" not in tab.status.cget("text"))
# save build (mock the file dialog)
target = d / "out.nbt"
filedialog.asksaveasfilename = lambda **k: str(target)
import toolbox_app.tools.mapart_tab as mt; mt.open_folder = lambda p: None
tab.save_build(); until(lambda: tab.busy is False and target.exists())
f = nbtlib.load(target); print("saved", target.stat().st_size, "bytes; size", [int(v) for v in f["size"]]); assert [int(v) for v in f["size"]][0] == 256
assert "Saved 1 file" in tab.status.cget("text")
tab.fmt_var.set("WorldEdit schematic (.schem)"); target = d / "out2.schem"; tab.split_var.set(True)
tab.save_build(); until(lambda: tab.busy is False and (d / "out2_map_1x1.schem").exists())
assert (d / "out2_map_2x1.schem").exists() and "Saved 2 files" in tab.status.cget("text"); print("split schem OK")
# png + materials
filedialog.asksaveasfilename = lambda **k: str(d / "p.png"); tab.save_png(); assert Image.open(d / "p.png").size == (256, 128)
tab.show_materials(); pump(.4)
wins = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel) and w.title() == "Materials"]; assert wins
os.system("import -window root /home/claude/t/v133_materials.png"); wins[0].destroy()
# bad file
assert not tab.load_picture(str(d / "nope.png")) and "Couldn't open" in tab.status.cget("text")
# colour dialog opens and returns a choice
import toolbox_app.tools.mapart_tab as mt2
orig = mt2.ColourDialog
class Auto(orig):
    def __init__(self, parent, selected, apply_theme):
        self.result = None
        import tkinter as tk2
        self.dlg = None
        self.result = [1, 2, 3]
mt2.ColourDialog = Auto; tab.choose_colours(); assert tab.ids == [1, 2, 3] and tab.preset_var.get() == "Custom"; mt2.ColourDialog = orig
# real dialog renders
dlg_holder = {}
def open_real():
    tab2 = tab
    orig_wait = tk.Toplevel.wait_window
    tk.Toplevel.wait_window = lambda self, *a: dlg_holder.setdefault("w", self)
    try: orig(root, {1, 2}, app.apply_theme)
    finally: tk.Toplevel.wait_window = orig_wait
open_real(); pump(.4); os.system("import -window root /home/claude/t/v133_colours.png"); dlg_holder["w"].destroy()
# leaving the tool is clean
tool.go_back(); pump(.3); print("MAPART UI OK")
