"""V36.1: every 'send to' target of the viewer opens through the launcher with a video."""
import os, sys, tempfile, time, subprocess
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import launcher, viewer as V
bad = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: bad.append(n)
shown = []; messagebox.showinfo = lambda *a, **k: shown.append(a)
clip = tempfile.mkdtemp() + "/c.mp4"
subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24", "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", clip])
root = tk.Tk(); root.geometry("1300x850+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
for label, tid in V.VIDEO_TARGETS:
    shown.clear()
    ok = app.open_file_in_tool(tid, clip); pump(.6)
    check(f"{tid}: opens with the clip", ok is True and not shown, (ok, shown))
    try: app.go_home() if hasattr(app, "go_home") else app.show_menu()
    except Exception: pass
    pump(.2)
print("\nALL OK" if not bad else "\nFAILS: %s" % bad)
