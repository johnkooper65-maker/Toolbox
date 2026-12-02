"""33.0: the Batch image tools tool."""
import os, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from pathlib import Path
from PIL import Image
from toolbox_app import launcher, killswitch as ks, registry, imgbatch_engine as ie, menu
from toolbox_app.tools import imgbatch as ib
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1100x1000+0+0")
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
for n, sz in (("a.jpg", (400, 300)), ("b.png", (300, 300)), ("c.jpg", (200, 400))):
    Image.new("RGB", sz, (200, 90, 10)).save(d / n)
(d / "t.txt").write_text("x")
ent = next(e for e in registry.TOOLS if e["name"] == "Image tools")
check("tile of Image tools, icon exists", ent["icon"] in menu.ICON_GLYPHS and "imgbatch" in registry.TOOL_SETTINGS["Image tools"])
check("a tab of Image tools, not of another tool", "batch" in registry.TAB_ENTRIES["Image tools"] and "imgbatch" not in registry.TAB_ENTRIES.get("AI Upscaler", {}))
check("opens", app.open_by_id("Image tools") is True and app._opened_tool.batch.TITLE == "Batch image tools")
tool = app._opened_tool.batch; app._opened_tool.select_tab("batch"); pump(.4)
check("nothing to process yet: button off", str(tool.go_btn.cget("state")) == "disabled")
check("adds pictures only", tool.add_paths([d / "a.jpg", d / "b.png", d / "c.jpg", d / "t.txt"]) == 3 and len(tool.items) == 3)
check("add twice ignored", tool.add_paths([d / "a.jpg"]) == 0)
pump(.3)
check("first picked", tool.selected_item() is not None and tool.selected_item()["path"].name == "a.jpg")
check("go enabled", str(tool.go_btn.cget("state")) == "normal")
# nothing on
tool.start(); check("no steps: explained, nothing started", "at least one step" in tool.status.cget("text") and not tool.busy, tool.status.cget("text"))
# crop controls
check("ratio box off when crop off", str(tool.ratio_box.cget("state")) == "disabled")
tool.crop_var.set(True); tool.options_changed(); pump(.1)
check("ratio box on", str(tool.ratio_box.cget("state")) == "readonly" and str(tool.rw_entry.cget("state")) == "disabled")
tool.ratio_box.set("custom"); tool.options_changed()
check("custom entries on", str(tool.rw_entry.cget("state")) == "normal")
tool.rw_var.set("x"); tool.start(); check("bad custom ratio explained", "ratio" in tool.status.cget("text").lower(), tool.status.cget("text"))
tool.ratio_box.set("1:1"); tool.options_changed()
# resize controls
tool.resize_var.set(True); tool.mode_box.set("Percent of the size"); tool.options_changed()
check("percent shows percent only", str(tool.percent_entry.cget("state")) == "normal" and str(tool.width_entry.cget("state")) == "disabled")
tool.mode_box.set("Fit inside width x height"); tool.options_changed()
check("fit shows width and height", str(tool.width_entry.cget("state")) == "normal" and str(tool.height_entry.cget("state")) == "normal" and str(tool.percent_entry.cget("state")) == "disabled")
tool.width_var.set("100"); tool.height_var.set("100")
tool.format_box.set("PNG"); tool.options_changed()
check("quality off for png", str(tool.quality_scale.cget("state")) == "disabled" and str(tool.target_entry.cget("state")) == "disabled")
tool.format_box.set("JPEG"); tool.options_changed()
check("quality on for jpeg", str(tool.quality_scale.cget("state")) == "normal")
# preview
pump_until(lambda: "pixels" in tool.preview_note.cget("text"))
check("preview shows size", "100 x 100 pixels" in tool.preview_note.cget("text"), tool.preview_note.cget("text"))
# run
tool.where_var.set("folder"); out = d / "out"; tool.dest_var.set(str(out)); tool.options_changed(preview=False)
tool.start()
check("busy", tool.busy and str(tool.go_btn.cget("state")) == "disabled" and str(tool.cancel_btn.cget("state")) == "normal")
check("finishes", pump_until(lambda: not tool.busy, 30), tool.status.cget("text"))
files = sorted(p.name for p in out.iterdir()) if out.exists() else []
check("three outputs", files == ["a_edit.jpg", "b_edit.jpg", "c_edit.jpg"] or len(files) == 3, files)
check("sizes right", all(Image.open(out / f).size == (100, 100) for f in files), [Image.open(out / f).size for f in files])
check("status says done", "Done: 3 of 3" in tool.status.cget("text"), tool.status.cget("text"))
check("rows show result", all(i["status"].startswith("Done") and i["result"] for i in tool.items), [i["status"] for i in tool.items])
check("originals untouched", Image.open(d / "a.jpg").size == (400, 300))
# settings saved
cfg = load_config().get("imgbatch", {})
check("settings saved", cfg.get("crop") is True and cfg.get("ratio") == "1:1" and cfg.get("where") == "folder" and cfg.get("format") == "JPEG", cfg)
# replace asks first
declined = []
ib.BatchImageTool.confirm = staticmethod(lambda t, x, p: declined.append(t) or False)
tool.where_var.set("replace"); tool.options_changed(preview=False); tool.start()
check("replace asked and refused: nothing ran", declined and not tool.busy and Image.open(d / "a.jpg").size == (400, 300), declined)
ib.BatchImageTool.confirm = staticmethod(lambda t, x, p: True)
tool.where_var.set("suffix"); tool.suffix_var.set("_small"); tool.options_changed(preview=False)
# bad pictures keep going; cancel
(d / "bad.jpg").write_bytes(b"junk"); tool.add_paths([d / "bad.jpg"])
tool.start(); check("runs with a bad one", pump_until(lambda: not tool.busy, 30))
bad = next(i for i in tool.items if i["path"].name == "bad.jpg")
check("bad one explained, others done", "can't open" in bad["status"] and sum(i["status"].startswith("Done") for i in tool.items) == 3, [i["status"] for i in tool.items])
check("suffix used", (d / "a_small.jpg").exists())
# cancel
tool.start(); tool.cancel_job(); pump_until(lambda: not tool.busy, 30)
check("cancel returns to idle", not tool.busy and str(tool.go_btn.cget("state")) == "normal")
# open_files hook, remove, clear
check("open_files hook", tool.open_files([d / "b.png"]) is False)
tool.tree.selection_set(tool.items[0]["id"]); tool.remove_selected(); check("remove selected", len(tool.items) == 3)
tool.clear(); check("clear", not tool.items and str(tool.go_btn.cget("state")) == "disabled")
# settings reload
app.open_menu() if hasattr(app, "open_menu") else None
pump(.3)
check("reopen keeps the settings", app.open_by_id("Batch image tools") is True and app._opened_tool.batch.ratio_box.get() == "1:1" and app._opened_tool.batch.format_box.get() == "JPEG")
print("FAILS:", fails)
root.destroy()
