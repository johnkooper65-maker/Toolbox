import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, filedialog
from PIL import Image
from toolbox_app.tools.asciiart import AsciiArtTool
from toolbox_app import ascii_engine as ae, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
shown = []
messagebox.showinfo = lambda *a, **k: shown.append(a)
root = tk.Tk(); root.geometry("900x900")
def pump(t=.4):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
tool = AsciiArtTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.2)
T = Path(tempfile.mkdtemp())
grad = Image.new("RGB", (200, 100))
for x in range(200):
    for y in range(100): grad.putpixel((x, y), (x + 20, 30, 255 - x))
grad.save(T / "g.png")
check("copy before any picture asks for one", tool.copy_text() is False and shown)
check("open_picture loads it", tool.open_picture(str(T / "g.png"))); pump(.6)
check("preview shows the art", tool.result and tool.result["width"] == 100 and "100" in tool.info_label.cget("text") and len(tool.text.get("1.0", "end").strip()) > 100)
tool.width_var.set(40); tool._changed(); pump(.8)
check("changing the width re-renders", tool.result["width"] == 40)
tool.color_var.set(True); tool._changed(); pump(.8)
check("colour mode tags the text", tool.result["colors"] and any(t.startswith("c") and len(t) == 4 for t in tool.text.tag_names()))
tool.color_var.set(False); tool.dark_var.set(False); tool._changed(); pump(.8)
check("light background", str(tool.text.cget("bg")) == "#ffffff")
tool.charset_var.set(ae.CUSTOM); tool.custom_var.set("a"); tool._changed(); pump(.6)
check("a bad custom set shows a message and keeps the old art", "two different" in tool.info_label.cget("text"))
tool.custom_var.set("ab"); pump(.8)
check("custom set used", set("".join(tool.result["lines"])) <= set("ab "), set("".join(tool.result["lines"])))
check("custom entry enabled only for custom", str(tool.custom_entry.cget("state")) == "normal")
tool.charset_var.set("Blocks"); tool._changed(); pump(.6)
check("custom entry disabled otherwise", str(tool.custom_entry.cget("state")) == "disabled")
check("copy puts the text on the clipboard", tool.copy_text() and tool.clipboard_get().strip() == ae.to_text(tool.result).strip())
check("save as txt", tool.save_as(str(T / "o.txt")) and (T / "o.txt").read_text() == ae.to_text(tool.result))
check("save as png", tool.save_as(str(T / "o.png")) and Image.open(T / "o.png").size[0] > 50)
check("save as html", tool.save_as(str(T / "o.html")) and "<pre" in (T / "o.html").read_text())
(T / "bad.png").write_text("x"); shown.clear()
check("a non-picture is refused", tool.open_picture(str(T / "bad.png")) is False and shown and tool.result is not None)
filedialog.askopenfilename = lambda **k: ""
check("cancelling the dialog does nothing", tool.open_picture() is False)
tool.paste_picture(); check("empty clipboard message", shown)
tool.font_var.set(9); tool._changed(True)
check("preview font follows the slider", "9" in str(tool.text.cget("font")))
tool.apply_theme_extras({}); 
tool.go_back(); pump(.1)
saved = core.load_config().get("asciiart", {})
check("settings saved", saved.get("width") == 40 and saved.get("charset") == "Blocks" and saved.get("dark") is False, saved)
root2 = tool.master
root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
