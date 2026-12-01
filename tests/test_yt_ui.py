import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import launcher
from toolbox_app.registry import TOOLS
root = tk.Tk(); root.geometry("900x900+0+0"); app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.4)
e = [t for t in TOOLS if t["name"] == "YT to MP3/4"][0]; app.open_entry(e); pump(.5); t = app.tool
print([ (n, getattr(t, n).get()) for n in ("meta_var","guess_var","cover_var","square_var")])
assert all(getattr(t, n).get() for n in ("meta_var","guess_var","cover_var"))
t.fmt_var.set("MP4") if hasattr(t, "fmt_var") else None
t.update_qualities() if hasattr(t, "update_qualities") else None; pump(.2)
print("cover state on mp4:", str(t.cover_chk.cget("state")) if hasattr(t, "cover_chk") else "?")
os.system("import -window root /home/claude/t/v15_yt.png")
print("OK")
