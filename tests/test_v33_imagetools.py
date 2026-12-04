"""33.0: Image tools = Background remover + EXIF + Collage + Batch as tabs of one tool; previews take the theme colour."""
import os, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from pathlib import Path
from PIL import Image
from toolbox_app import launcher, killswitch as ks, registry, core, bgremove_engine as be, menu
from toolbox_app.core import save_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1100x900+0+0")
app = launcher.Launcher(root)
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
pump(.8)
# --- registry: one tile, the old four are gone from the menu but still answer
names = [t["name"] for t in registry.TOOLS]
check("one 'Image tools' tile", names.count("Image tools") == 1)
check("the four old tiles are gone", not any(n in names for n in ("Background remover", "EXIF tool", "Collage maker", "Batch image tools")))
check("their ids still lead to the right tab", registry.MOVED_TOOLS["Background remover"] == ("Image tools", "bgremove") and registry.MOVED_TOOLS["EXIF tool"] == ("Image tools", "exif") and registry.MOVED_TOOLS["Collage maker"] == ("Image tools", "collage") and registry.MOVED_TOOLS["Batch image tools"] == ("Image tools", "batch"))
check("tab tiles for 'show tabs as separate tools'", list(registry.TAB_ENTRIES["Image tools"]) == ["bgremove", "exif", "collage", "batch", "slideshow", "contactsheet", "watermark", "caption", "pdf"] and all(e["icon"] in menu.ICON_GLYPHS for e in registry.TAB_ENTRIES["Image tools"].values()))
check("settings that belong to it", set(registry.TOOL_SETTINGS["Image tools"]) == {"bgremover", "exiftool", "imgbatch", "collage", "contactsheet", "imgwatermark", "imgcaption", "imgpdf"})
# --- the window
check("opens", app.open_by_id("Image tools") is True and app._opened_tool.TITLE == "Image tools")
t = app._opened_tool; pump(.5)
check("nine tabs, in order", [x for x, _ in t.TABS] == ["bgremove", "exif", "collage", "batch", "slideshow", "contactsheet", "watermark", "caption", "pdf"] and list(t._tab_frames) == ["bgremove", "exif", "collage", "batch", "slideshow", "contactsheet", "watermark", "caption", "pdf"])
check("no second Back button inside a tab", not any(p.top_bar.winfo_manager() for p in t.panels()))
for tid in ("exif", "collage", "batch", "bgremove"):
    t.select_tab(tid); pump(.2)
    check("tab %s is shown" % tid, t.nb.nametowidget(t.nb.select()) is t._tab_frames[tid])
# the old ids open the right tab
for old, tab in (("EXIF tool", "exif"), ("Collage maker", "collage"), ("Batch image tools", "batch"), ("Background remover", "bgremove")):
    check("old id %s -> tab %s" % (old, tab), app.open_by_id(old) is True and app._opened_tool.nb.nametowidget(app._opened_tool.nb.select()) is app._opened_tool._tab_frames[tab])
t = app._opened_tool
# --- pictures sent to the tool land in the tab that is open
d = Path(tempfile.mkdtemp()); a = d / "a.png"; Image.new("RGB", (200, 150), (200, 30, 40)).save(a)
t.select_tab("batch"); pump(.2)
check("a picture sent here goes to the open tab", t.open_file(str(a)) and len(t.batch.items) == 1 and not t.collage.items)
check("... or to the tab that was asked for", t.open_file_in_tab(str(a), "exif") and len(t.exif.items) == 1 and t.nb.nametowidget(t.nb.select()) is t.exif)
# --- the previews take the theme (no white boxes) and the cutout is drawn
pump(.3)
for name, panel in (("bgremove", t.bgremove), ("collage", t.collage), ("batch", t.batch)):
    cv = panel.canvas
    check("%s preview is a themed canvas" % name, isinstance(cv, core.PreviewCanvas))
    check("%s preview is not the system's light grey" % name, core.widget_bg_hex(cv) not in ("#d9d9d9", "#f0f0f0", "#efefef", "#ffffff"), core.widget_bg_hex(cv))
check("a canvas colour is always readable by Pillow", all(Image.new("RGB", (1, 1), core.widget_bg_hex(p.canvas)) for p in (t.bgremove, t.collage, t.batch)))
check("colour names become #rrggbb", core.widget_bg_hex(tk.Canvas(root, bg="white")) == "#ffffff" and core.widget_bg_hex(tk.Canvas(root, bg="#102030")) == "#102030")
class Odd:
    def winfo_rgb(self, c): raise tk.TclError("bad color")
    def cget(self, k): return "systembuttonface"
check("an unreadable colour falls back to a dark one", core.widget_bg_hex(Odd()) == "#202020")
# the cutout preview: fake mask in place of the network, then draw (this is where the Windows colour name used to break it)
br = t.bgremove; t.select_tab("bgremove"); pump(.2)
be.installed = lambda key, root=None: True; be.runtime_problem = lambda: ""
br.add_paths([str(a)]); pump(.2)
thumb = Image.open(a).convert("RGB"); mask = Image.new("L", thumb.size, 255)
br.cache[(str(a), br.model_key())] = (thumb, mask)
br.canvas.config(bg="systembuttonface") if sys.platform == "win32" else None
br.tree.selection_set(br.items[0]["id"]); pump(.3)
check("the cutout preview is drawn and says so", br._photo is not None and "cutout" in br.preview_note.cget("text"), br.preview_note.cget("text"))
print("FAILS:", fails)
root.destroy()
sys.exit(1 if fails else 0)
