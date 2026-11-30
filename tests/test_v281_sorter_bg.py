"""The Downloads sorter runs from the launcher, with no tool open (Explorer Tools is only its settings page)."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
import toolbox_app.killswitch as ks
ks.check_async = lambda *a, **k: None
from toolbox_app import dlsort, dlwatch as dw, malware_engine as me, launcher
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
def fake_scan(path, **kw):
    return {"path": str(path), "name": Path(path).name, "size": 1, "sha256": "s", "verdict": me.CLEAN, "label": "No threats found",
            "reason": "", "findings": [], "checked": [], "notes": [], "defender": None, "vt": None, "seconds": 0}
dw.Watcher.scan_func = staticmethod(fake_scan)
wf = Path(tempfile.mkdtemp()); dw.set_settings(on=False, folder=str(wf)); root = tk.Tk(); root.geometry("900x700+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.5); dlsort.set_settings(on=True); time.sleep(.2)
check("no tool is open", app.tool is None)
p = wf / "pic.png"; p.write_bytes(b"x"); time.sleep(.1)
w = app.dlwatch
w.start(); 
for _ in range(80):
    w.check_now(); pump(.3)
    if (wf / "Images" / "pic.png").exists(): break
check("file sorted into Images with the launcher alone", (wf / "Images" / "pic.png").exists() and not p.exists())
print("ALL OK" if not fails else fails)
root.destroy()
