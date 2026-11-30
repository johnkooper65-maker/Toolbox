import os, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from PIL import Image
from toolbox_app.tools.asciiart import AsciiArtTool
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("900x1100")
def pump(t=.4):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
tool = AsciiArtTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
h0 = tool.text.winfo_height()
root.geometry("900x1150"); pump(.5)
h1 = tool.text.winfo_height()
check("result grows with the window", h1 > h0 + 30, (h0, h1))
# grip drag
class E: pass
e = E(); e.y_root = 500; tool._grip_press(e)
e2 = E(); e2.y_root = 800; tool._grip_drag(e2); tool._grip_release(e2); pump(.5)
h2 = tool.text.winfo_height()
check("grip makes it taller", h2 > h1 + 100, (h1, h2))
check("grip content still reachable (page scrolls)", tool.body.winfo_reqheight() >= h2 if hasattr(tool,'body') else True)
print("ALL OK" if not fails else fails)
root.destroy()
