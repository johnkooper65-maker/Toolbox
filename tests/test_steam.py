import os, sys, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.tools import steam
root = tk.Tk(); root.geometry("800x700"); root.update()
import inspect
cls = [c for n, c in inspect.getmembers(steam, inspect.isclass) if hasattr(c, "start") and c.__module__ == steam.__name__][0]
t = cls(root, lambda: None) if len(inspect.signature(cls.__init__).parameters) > 2 else cls(root)
root.update()
print("default user:", repr(t.steam_var.get()), "| currency:", t.region_var.get())
assert t.steam_var.get() == "" and t.region_var.get() == "Not selected"
t.steam_var.set("someone"); t.start(); root.update(); print("status:", t.status.cget("text")); assert "currency" in t.status.cget("text").lower() and not t.busy
