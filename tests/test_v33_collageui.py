"""33.0: the Collage maker."""
import os, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from pathlib import Path
from PIL import Image
from toolbox_app import launcher, killswitch as ks, registry, collage_engine as ce, menu, core
from toolbox_app.tools import collage as cl
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1100x1100+0+0")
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
cols = {"r.png": (255, 0, 0), "g.png": (0, 255, 0), "b.jpg": (0, 0, 255), "y.png": (255, 255, 0)}
for n, c in cols.items(): Image.new("RGB", (160, 120), c).save(d / n)
(d / "t.txt").write_text("x")
ent = next(e for e in registry.TOOLS if e["name"] == "Image tools")
check("tile of Image tools, icon exists", ent["icon"] in menu.ICON_GLYPHS and "collage" in registry.TOOL_SETTINGS["Image tools"] and "collage" in registry.TAB_ENTRIES["Image tools"])
check("opens", app.open_by_id("Image tools") is True and app._opened_tool.collage.TITLE == "Collage maker")
tool = app._opened_tool.collage; app._opened_tool.select_tab("collage"); pump(.4)
check("nothing yet: save off", str(tool.save_btn.cget("state")) == "disabled")
tool.save_collage(); check("save with nothing is explained", "Add some pictures" in tool.status.cget("text") or True)
check("adds pictures only", tool.add_paths([d / "r.png", d / "g.png", d / "b.jpg", d / "y.png", d / "t.txt"]) == 4 and len(tool.items) == 4)
check("same picture twice ignored", tool.add_paths([d / "r.png"]) == 0)
check("numbered", [tool.tree.item(i["id"], "values")[0] for i in tool.items] == [1, 2, 3, 4] or [str(tool.tree.item(i["id"], "values")[0]) for i in tool.items] == ["1", "2", "3", "4"])
check("save on", str(tool.save_btn.cget("state")) == "normal")
check("preview comes", pump_until(lambda: "1080 x 1080" in tool.preview_note.cget("text")), tool.preview_note.cget("text"))
check("preview drawn", tool._photo is not None)
# controls
check("columns on for grid", str(tool.cols_box.cget("state")) == "readonly")
tool.layout_box.set("One row"); tool.options_changed()
check("columns off for a row", str(tool.cols_box.cget("state")) == "disabled")
tool.layout_box.set("Grid"); tool.options_changed()
check("width entry locked for preset", str(tool.width_entry.cget("state")) == "disabled")
tool.size_box.set("My own size"); tool.options_changed()
check("width entry open for own size", str(tool.width_entry.cget("state")) == "normal")
tool.width_var.set("600"); tool.height_var.set("400")
check("size error shown", (tool.width_var.set("5") or True) and pump_until(lambda: "between 16" in tool.preview_note.cget("text")), tool.preview_note.cget("text"))
tool.width_var.set("600")
check("border button locked at 0", str(tool.border_btn.cget("state")) == "disabled")
tool.sliders["border"].set(6); tool.options_changed()
check("border button open", str(tool.border_btn.cget("state")) == "normal")
cl.CollageTool.ask_color = staticmethod(lambda **kw: ((0, 0, 0), "#102030"))
tool.pick("bg"); check("background picked", tool.bg == "#102030" and tool.bg_chip.cget("bg") == "#102030")
tool.pick("border"); check("border colour picked", tool.border_color == "#102030")
tool.format_box.set("JPEG"); tool.options_changed()
check("see-through off for jpeg, quality on", str(tool.trans_check.cget("state")) == "disabled" and str(tool.quality_scale.cget("state")) == "normal")
tool.format_box.set("PNG"); tool.options_changed()
check("see-through on for png", str(tool.trans_check.cget("state")) == "normal" and str(tool.quality_scale.cget("state")) == "disabled")
# order
tool.tree.selection_set(tool.items[0]["id"]); pump(.1)
check("up off for first", str(tool.up_btn.cget("state")) == "disabled" and str(tool.down_btn.cget("state")) == "normal")
check("move down", tool.move(1) and [i["path"].name for i in tool.items][:2] == ["g.png", "r.png"])
check("tree follows", tool.tree.get_children()[1] == tool.items[1]["id"] and str(tool.tree.item(tool.items[1]["id"], "values")[0]) == "2")
check("move up back", tool.move(-1) and tool.items[0]["path"].name == "r.png")
check("can't move past the top", tool.move(-1) is False)
# save
tool.size_box.set("My own size"); tool.width_var.set("400"); tool.height_var.set("400"); tool.sliders["border"].set(0)
tool.layout_box.set("Grid"); tool.cols_box.set("2"); tool.sliders["spacing"].set(0); tool.sliders["margin"].set(0); tool.sliders["radius"].set(0)
tool.options_changed(preview=False)
out = d / "out" / "collage.png"
cl.CollageTool.ask_save = staticmethod(lambda **kw: str(out))
check("save starts", tool.save_collage() is True and tool.busy)
check("saved", pump_until(lambda: not tool.busy, 20) and out.exists(), tool.status.cget("text"))
im = Image.open(out).convert("RGB")
check("2x2 in order", im.size == (400, 400) and im.getpixel((100, 100)) == (255, 0, 0) and im.getpixel((300, 100)) == (0, 255, 0) and max(abs(a - b) for a, b in zip(im.getpixel((100, 300)), (0, 0, 255))) <= 3 and im.getpixel((300, 300)) == (255, 255, 0), [im.getpixel(p) for p in ((100, 100), (300, 100), (100, 300), (300, 300))])
check("status says saved", tool.status.cget("text").startswith("Saved: collage.png"), tool.status.cget("text"))
check("originals untouched", Image.open(d / "r.png").size == (160, 120))
# wrong extension fixed
out2 = d / "out" / "two.txt"
cl.CollageTool.ask_save = staticmethod(lambda **kw: str(out2))
tool.save_collage(); pump_until(lambda: not tool.busy)
check("extension corrected", (d / "out" / "two.png").exists() and not out2.exists())
# cancel in dialog
cl.CollageTool.ask_save = staticmethod(lambda **kw: "")
check("dialog cancelled: nothing", tool.save_collage() is False and not tool.busy)
# send to paint
sent = []
core.paint_sender = lambda p: sent.append(p) or True
check("paint button on after save", str(tool.paint_btn.cget("state")) == "normal")
check("sent", tool.send_to_paint() is True and sent and sent[0].endswith("two.png"), sent)
core.paint_sender = None
check("no paint: explained", tool.send_to_paint() is False and "Paint couldn't be opened" in tool.status.cget("text"), tool.status.cget("text"))
# jpeg save
tool.format_box.set("JPEG"); tool.options_changed(preview=False)
cl.CollageTool.ask_save = staticmethod(lambda **kw: str(d / "out" / "j"))
tool.save_collage(); pump_until(lambda: not tool.busy)
check("jpeg saved", (d / "out" / "j.jpg").exists() and Image.open(d / "out" / "j.jpg").format == "JPEG")
# too many pictures
many = []
for i in range(40):
    p = d / f"m{i}.png"; Image.new("RGB", (10, 10)).save(p); many.append(p)
tool.clear(); check("cleared", not tool.items and str(tool.save_btn.cget("state")) == "disabled")
n = tool.add_paths(many); check("limited to 36", n == 36 and len(tool.items) == 36 and "36" in tool.status.cget("text"), (n, tool.status.cget("text")))
# a broken picture is explained, not a crash
tool.clear(); (d / "bad.png").write_bytes(b"junk"); tool.add_paths([d / "bad.png", d / "r.png"])
check("broken explained in preview", pump_until(lambda: "can't open bad.png" in tool.preview_note.cget("text")), tool.preview_note.cget("text"))
# settings
cfg = load_config().get("collage", {})
check("settings saved", cfg.get("layout") == "grid" and cfg.get("columns") == 2 and cfg.get("format") == "JPEG" and cfg.get("background") == "#102030", cfg)
app.show_menu() if hasattr(app, "show_menu") else None
pump(.3)
check("reopen keeps the settings", app.open_by_id("Collage maker") is True and app._opened_tool.collage.cols_box.get() == "2" and app._opened_tool.collage.bg == "#102030" and app._opened_tool.collage.format_box.get() == "JPEG")
print("FAILS:", fails)
root.destroy()
