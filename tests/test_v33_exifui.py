"""33.0: the EXIF tool."""
import os, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from pathlib import Path
from PIL import Image
from toolbox_app import launcher, killswitch as ks, registry, exif_engine as xe
from toolbox_app.tools import exifviewer as ev
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1100x950+0+0")
app = launcher.Launcher(root)
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
def pump_until(f, t=20):
    e = time.time() + t
    while time.time() < e and not f(): root.update(); time.sleep(.02)
    return f()
pump(.8)
d = Path(tempfile.mkdtemp())
def mk(name, gps=True):
    ex = Image.Exif(); ex[0x010F] = "Canon"; ex[0x0110] = "EOS"; ex[0x0112] = 1
    ex.get_ifd(0x8769)[0x9003] = "2024:01:02 03:04:05"
    if gps:
        g = ex.get_ifd(0x8825); g[1] = "N"; g[2] = (52.0, 22.0, 12.0); g[3] = "E"; g[4] = (4.0, 53.0, 24.0)
    Image.new("RGB", (80, 60), (10, 200, 90)).save(d / name, exif=ex); return d / name
a, b = mk("a.jpg"), mk("b.jpg", gps=False)
Image.new("RGB", (20, 20)).save(d / "w.webp"); (d / "t.txt").write_text("x")
check("a tab of Image tools", any(e["name"] == "Image tools" for e in registry.TOOLS) and "exif" in registry.TAB_ENTRIES["Image tools"] and registry.MOVED_TOOLS["EXIF tool"] == ("Image tools", "exif") and list(registry.TAB_ENTRIES["AI Upscaler"]) == ["upscale", "compress"])
check("opens", app.open_by_id("Image tools") is True and app._opened_tool.TITLE == "Image tools" and app._opened_tool.exif.TITLE == "EXIF tool")
tool = app._opened_tool.exif; app._opened_tool.select_tab("exif"); pump(.4)
check("adds pictures only", tool.add_paths([a, b, d / "w.webp", d / "t.txt"]) == 3 and len(tool.items) == 3)
pump(.3)
check("first is selected and shown", tool.selected_items()[0]["path"] == a)
check("the list says what each contains", [tool.tree.item(i, "values")[1] for i in tool.tree.get_children()][:2] == ["location, camera, date", "camera, date"], [tool.tree.item(i, "values")[1] for i in tool.tree.get_children()])
check("banner mentions the place", "where it was taken" in tool.banner.cget("text") and "52.37" in tool.banner.cget("text"), tool.banner.cget("text"))
check("detail groups listed", {tool.details.item(g, "text") for g in tool.details.get_children()} >= {"Location", "Camera and lens"})
check("map buttons shown for a located picture", tool.map_row.winfo_ismapped())
urls = []; ev.ExifTool.open_url = staticmethod(lambda u: urls.append(u))
check("map link opens", tool.show_map() and "openstreetmap" in urls[0])
check("copy position", tool.copy_position() and tool.clipboard_get().startswith("52.37"))
tool.tree.selection_set(tool.items[1]["id"]); pump(.2)
check("no map for a picture without a place", not tool.map_row.winfo_ismapped() and "where it was taken" not in tool.banner.cget("text"))
# remove location from selected, copy next to it
tool.tree.selection_set(tool.items[0]["id"]); pump(.2)
check("defaults: location only", tool.loc_var.get() and not tool.cam_var.get() and not tool.all_var.get())
check("start", tool.start(False) is True and tool.busy)
check("finishes", pump_until(lambda: not tool.busy))
clean = d / "a_clean.jpg"
check("a clean copy exists, the original keeps its info", clean.exists() and not xe.read(clean)["has_location"] and xe.read(a)["has_location"] and xe.read(clean)["has_camera"])
check("row text", tool.tree.item(tool.items[0]["id"], "values")[2].startswith("Removed: location"), tool.tree.item(tool.items[0]["id"], "values"))
# everything from all: webp skipped
tool.all_var.set(True); tool.options_changed()
check("single options are greyed with Everything", str(tool.checks[0].cget("state")) == "disabled")
tool.start(True); pump_until(lambda: not tool.busy)
check("both jpegs cleaned", xe.read(d / "a_clean (2).jpg")["has_any"] is False or not xe.read(d / "a_clean (2).jpg")["has_camera"])
check("the status mentions the webp that can't change", "1 can't be changed" in tool.status.cget("text"), tool.status.cget("text"))
# replace needs a yes
tool.all_var.set(False); tool.loc_var.set(True); tool.where_var.set("replace"); tool.options_changed()
asked = []; ev.ExifTool.confirm = staticmethod(lambda t, x, p: (asked.append(x), False)[1])
tool.tree.selection_set(tool.items[0]["id"]); pump(.1)
check("replace asks first; no keeps the file", tool.start(False) is False and asked and xe.read(a)["has_location"])
ev.ExifTool.confirm = staticmethod(lambda t, x, p: True)
check("replace with yes", tool.start(False) is True and pump_until(lambda: not tool.busy) and not xe.read(a)["has_location"])
check("the row shows the new state", "location" not in tool.tree.item(tool.items[0]["id"], "values")[1])
# nothing ticked
tool.loc_var.set(False); tool.options_changed()
check("nothing ticked is refused", tool.start(True) is False and "Tick" in tool.status.cget("text"))
# webp only
tool.loc_var.set(True); tool.tree.selection_set(tool.items[2]["id"]); pump(.1)
check("webp alone is refused", tool.start(False) is False and "only JPEG and PNG" in tool.status.cget("text"), tool.status.cget("text"))
# folder
tool.where_var.set("folder"); tool.dest_var.set(str(d / "o")); tool.options_changed(); tool.tree.selection_set(tool.items[1]["id"]); pump(.1)
check("folder output", tool.start(False) and pump_until(lambda: not tool.busy) and (d / "o" / "b_clean.jpg").exists())
check("settings saved", load_config()["exiftool"]["where"] == "folder")
root.destroy(); print("FAILS:", fails); sys.exit(1 if fails else 0)
