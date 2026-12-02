import os as _o, sys as _s
if not _o.path.exists("/tmp/models/u2netp.onnx"):
    print("SKIP needs the background-removal models in /tmp/models (they are not on this machine)"); _s.exit(0)
"""33.0: the Background remover tool."""
import os, sys, tempfile, time, shutil
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from pathlib import Path
from PIL import Image, ImageDraw
from toolbox_app import launcher, killswitch as ks, registry, bgremove_engine as be, core
from toolbox_app.tools import bgremover as bg
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
eng = Path(tempfile.mkdtemp()); be.ENGINE_ROOT = eng
root = tk.Tk(); root.geometry("1100x900+0+0")
app = launcher.Launcher(root)
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
def pump_until(f, t=30):
    e = time.time() + t
    while time.time() < e and not f(): root.update(); time.sleep(.02)
    return f()
pump(.8)
d = Path(tempfile.mkdtemp())
def pic(name):
    img = Image.new("RGB", (400, 300), (235, 235, 235)); dr = ImageDraw.Draw(img)
    dr.ellipse([120, 60, 280, 240], fill=(200, 30, 40), outline=(90, 0, 0), width=6)
    dr.ellipse([165, 110, 195, 140], fill=(255, 255, 255)); dr.ellipse([205, 110, 235, 140], fill=(255, 255, 255))
    img.save(d / name); return d / name
a, b = pic("a.png"), pic("b.png"); (d / "note.txt").write_text("x")
e = next((x for x in registry.TOOLS if x["name"] == "Background remover"), None)
e = next((x for x in registry.TOOLS if x["name"] == "Image tools"), None)
check("it is a tab of Image tools (not of the upscaler)", e is not None and "bgremove" in registry.TAB_ENTRIES["Image tools"] and "Background remover" not in str(registry.TAB_ENTRIES.get("AI Upscaler", {})))
check("upscaler still has just its two tabs", list(registry.TAB_ENTRIES["AI Upscaler"]) == ["upscale", "compress"])
check("opens", app.open_by_id("Image tools") is True and app._opened_tool.bgremove.TITLE == "Background remover")
tool = app._opened_tool.bgremove; app._opened_tool.select_tab("bgremove"); pump(.4)
check("engine not there yet", not be.installed("quick") and "Not downloaded" in tool.engine_label.cget("text") and str(tool.go_btn.cget("state")) == "disabled")
check("pictures only are added", tool.add_paths([a, b, d / "note.txt", d]) == 2 and len(tool.items) == 2)
check("the first one is selected", tool.selected_item() is not None)
# download with a fake installer that copies the real model
calls = []
def fake_install(key, progress=None, cancel=None, **kw):
    calls.append(key); src = Path("/tmp/models") / be.MODEL_BY_KEY[key][2]
    progress(1, 2); time.sleep(.05); shutil.copy(src, be.model_path(key)); progress(2, 2)
bg.BackgroundRemoverTool.installer = staticmethod(fake_install)
check("download starts", tool.download() is True and tool.downloading)
check("download finishes", pump_until(lambda: not tool.downloading and be.installed("quick")))
check("engine label says ready, button says Remove", "Ready" in tool.engine_label.cget("text") and tool.dl_btn.cget("text") == "Remove")
check("start is possible now", str(tool.go_btn.cget("state")) == "normal")
check("the preview appears", pump_until(lambda: (str(a), "quick") in tool.cache and tool._photo is not None, 30), tool.preview_note.cget("text"))
check("preview note explains", "Left" in tool.preview_note.cget("text"))
# sliders re-draw from the cached mask (no new network run)
before = tool._photo
tool.cut_var.set(0.8); tool.sliders_changed(); pump(.2)
check("sliders redraw", tool._photo is not None and tool._photo is not before)
check("sliders are saved", load_config()["bgremover"]["cutoff"] == 0.8)
# run
out = d / "out"
tool.where_var.set("folder"); tool.dest_var.set(str(out)); tool.update_state()
check("run starts", tool.start() is True and tool.busy and str(tool.cancel_btn.cget("state")) == "normal")
check("run finishes", pump_until(lambda: not tool.busy, 60))
check("two cutouts written", sorted(p.name for p in out.glob("*")) == ["a_cutout.png", "b_cutout.png"], [p.name for p in out.glob("*")])
im = Image.open(out / "a_cutout.png"); check("cutout is transparent", im.mode == "RGBA" and im.getchannel("A").getpixel((5, 5)) < 40 and im.getchannel("A").getpixel((200, 150)) > 200)
check("rows say done", all(i["status"].startswith("Done") for i in tool.items), [i["status"] for i in tool.items])
check("the originals are untouched", Image.open(a).size == (400, 300) and not list(d.glob("*_cutout*")))
# send to Paint
sent = []
core.paint_sender = lambda p: sent.append(p) or True
tool.tree.selection_set(tool.items[0]["id"]); pump(.2)
check("send to Paint is enabled for a finished cutout", str(tool.paint_btn.cget("state")) == "normal")
check("send to Paint passes the cutout", tool.send_to_paint() is True and sent == [str(out / "a_cutout.png")], sent)
# flat colour + trim
tool.flat_var.set(True); tool.color = "#00ff00"; tool.flat_changed(); tool.trim_var.set(True); tool.where_var.set("suffix"); tool.update_state()
tool.items = tool.items[:1]; tool.start(); pump_until(lambda: not tool.busy, 60)
flat = d / "a_cutout.png"
check("flat + trimmed file", flat.exists() and Image.open(flat).mode == "RGB" and Image.open(flat).width < 400, flat.exists())
# cancel
tool.items = [dict(id=str(900 + i), path=a, status="", result=None) for i in range(1)]
for i in tool.tree.get_children(): tool.tree.delete(i)
for it in tool.items: tool.tree.insert("", "end", iid=it["id"], values=(it["path"].name, ""))
orig = be.process_file
def slow(*a_, cancel=None, **k):
    for _ in range(100):
        if cancel.is_set(): raise core.Cancelled()
        time.sleep(.02)
    return orig(*a_, cancel=cancel, **k)
be.process_file = slow
tool.start(); pump(.3); tool.cancel_job(); check("cancel works", pump_until(lambda: not tool.busy, 10) and tool.status.cget("text") == "Cancelled.", tool.status.cget("text"))
be.process_file = orig
# remove engine
bg.BackgroundRemoverTool.confirm = staticmethod(lambda t, x, p: True)
check("remove engine", tool.remove_engine() and not be.installed("quick") and str(tool.go_btn.cget("state")) == "disabled")
# the build has no runtime
be.runtime_problem = lambda: "no runtime"
tool.refresh_engine(); check("no runtime is reported", "Not available" in tool.engine_label.cget("text") and tool.status.cget("text") == "no runtime")
root.destroy(); print("FAILS:", fails); sys.exit(1 if fails else 0)
