import os, sys, time, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import launcher, system, about
print("version", about.VERSION); assert bool(__import__("re").fullmatch(r"\d+\.\d+(\.\d+)?", about.VERSION))
root = tk.Tk(); launcher.set_window_icon(root); root.update()
print("window icons set:", len(root._toolbox_icons), [i.width() for i in root._toolbox_icons])
# icon cache refresh is a no-op off Windows and remembers the version
system.refresh_icon_cache_once("16.1"); assert system.get_setting("icon_refreshed", "") == "16.1"
print("V13 OK")
