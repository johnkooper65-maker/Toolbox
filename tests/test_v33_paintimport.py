import os, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from pathlib import Path
from PIL import Image
from toolbox_app import launcher, killswitch as ks, core
from toolbox_app.core import save_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
pump(.8)
d = Path(tempfile.mkdtemp())
cut = Image.new("RGBA", (120, 80), (0, 0, 0, 0)); cut.paste((255, 0, 0, 255), (20, 20, 100, 60)); cut.save(d / "c.png")
check("the hook is wired by the launcher", core.paint_sender is not None)
check("Paint opens and takes the cutout as the picture", core.send_to_paint(d / "c.png") is True and app._opened_tool.TITLE == "Paint")
paint = app._opened_tool; pump(.4)
check("size and transparency kept", paint.doc.size == (120, 80) and paint.doc.merged_image().getpixel((2, 2))[3] == 0 and paint.doc.merged_image().getpixel((60, 40))[3] == 255, paint.doc.size)
n = len(paint.doc.layers)
r = paint.import_cutout(str(d / "c.png"))
check("a second cutout on a picture that has content becomes a layer", r is True and len(paint.doc.layers) == n + 1, len(paint.doc.layers))
ok = core.send_to_paint(d / "c.png"); pump(.3)
check("sending again from the menu still works", ok is True and app._opened_tool.TITLE == "Paint")
check("a missing file is refused", core.send_to_paint(d / "none.png") is False)
core.paint_sender = None
check("no hook: false", core.send_to_paint(d / "c.png") is False)
root.destroy(); print("FAILS:", fails); sys.exit(1 if fails else 0)
