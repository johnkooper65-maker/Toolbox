"""33.2: the Slideshow creator (and the Video contact sheet that lived with it) are tabs of the Image tools."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox
from PIL import Image
from toolbox_app import launcher, killswitch as ks, registry, menu
from toolbox_app.tools.imagetools import ImageToolsTool
from toolbox_app.tools.slideshow import SlideshowTool
from toolbox_app.core import save_config

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1100x850+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.8)
png = os.path.join(home, "p.png"); Image.new("RGB", (40, 30), "red").save(png)

# ---- the registry
check("no tile of its own any more", not any("lideshow" in e["name"] for e in registry.TOOLS) and app.entry_by_id("Slideshow Maker") is None)
check("the old ids lead to the Image tools",
      registry.MOVED_TOOLS["Slideshow Maker"] == ("Image tools", "slideshow") and registry.MOVED_TOOLS["Video Contact Sheet"] == ("Image tools", "contactsheet"))
check("the Image tools tile says what it holds", "slideshow" in registry.TOOLS[[e["name"] for e in registry.TOOLS].index("Image tools")]["desc"].lower())
check("'Slideshow Maker' is not a tab group of its own", "Slideshow Maker" not in registry.TAB_ENTRIES and "Slideshow Maker" not in registry.TOOL_SETTINGS)
names = [e["name"] for e in registry.expand_tab_entries(registry.TOOLS)]
check("with the tabs shown as tools, both are still listed", "Slideshow creator" in names and "Video Contact Sheet" in names)
check("their tiles have pictures", all(registry.TAB_ENTRIES["Image tools"][t]["icon"] in menu.ICON_GLYPHS for t in ("slideshow", "contactsheet")))

# ---- the tool
app.open_by_id("Image tools"); pump(.6)
t = app.tool
check("Image tools has the two new tabs, after the others", [x for x, _ in t.TABS][-5:-3] == ["slideshow", "contactsheet"] and list(t._tab_frames)[-5:-3] == ["slideshow", "contactsheet"])
check("the slideshow tab is the slideshow without a second row of tabs", isinstance(t.slideshow, SlideshowTool) and t.slideshow.nb is None and t.slideshow.sheet_tab is None)
check("it has its controls", t.slideshow.go_btn.winfo_exists() and t.slideshow.listbox.winfo_exists())
t.select_tab("slideshow"); pump(.2)
check("the tab can be selected", t.selected_tab_id() == "slideshow" and t.current_panel() is t.slideshow)
t.slideshow.files.append(png); t.slideshow.refresh(); pump(.1)
t.select_tab("contactsheet"); pump(.2)
check("so can the contact sheet", t.selected_tab_id() == "contactsheet" and t.current_panel() is t.contactsheet)
check("the contact sheet is the real one", t.contactsheet.sheet.winfo_exists() and hasattr(t.contactsheet.sheet, "make_btn"))
check("a picture sent while on the contact sheet is simply refused", t.open_file(png) is False and t.open_files([png]) is False)
check("nothing is working", not t.is_working())
t.select_tab("slideshow"); pump(.1)
check("the slideshow keeps its pictures when tabs change", t.slideshow.files == [png])
check("open_file_in_tab sends a picture to the slideshow", t.open_file_in_tab(os.path.join(home, "q.png"), "slideshow") and len(t.slideshow.files) == 2)
app.show_menu(); pump(.3)

# ---- old ids and the right-click menu
check("the old Slideshow id opens the slideshow tab", app.open_by_id("Slideshow Maker") and app.tool.TITLE == "Image tools" and app.tool.selected_tab_id() == "slideshow")
app.show_menu(); pump(.3)
check("the old contact sheet id opens its tab", app.open_by_id("Video Contact Sheet") and app.tool.selected_tab_id() == "contactsheet")
app.show_menu(); pump(.3)
check("'Open with Slideshow creator' (right-click on pictures) lands in the slideshow", app.open_file_in_tool("Slideshow Maker", png) and app.tool.selected_tab_id() == "slideshow" and png in app.tool.slideshow.files)
app.show_menu(); pump(.3)
pic2 = os.path.join(home, "r.png"); Image.new("RGB", (20, 20), "blue").save(pic2)
check("several pictures at once", app.open_files_in_tool("Slideshow Maker", [png, pic2]) and app.tool.selected_tab_id() == "slideshow" and pic2 in app.tool.slideshow.files)
app.show_menu(); pump(.3)
# a tab tile opens the tool on that tab
ent = next(e for e in registry.expand_tab_entries(registry.TOOLS) if e["name"] == "Slideshow creator")
check("a tab tile knows its tool and tab", ent.get("tab") == "slideshow" or ent["id"].endswith("::slideshow"), ent.get("id"))

# ---- the standalone class still works (the old way, with its own two tabs)
s = SlideshowTool(root, lambda: None); s.pack(fill="both", expand=True); pump(.3)
check("SlideshowTool on its own still has both tabs", s.nb is not None and set(s._tab_frames) == {"slideshow", "contactsheet"})
s.destroy()
print("FAILS:", fails)
root.destroy()
sys.exit(1 if fails else 0)
