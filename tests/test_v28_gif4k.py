"""V28: the GIF creator's size warning is higher on a 4K monitor."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks
ks.check_async = lambda *a, **k: None
from toolbox_app import launcher, gif_engine as ge
from toolbox_app.tools import gifcreator as gc
from toolbox_app.registry import TOOLS

w1, m1 = ge.limits(1920, 1080); w4, m4 = ge.limits(3840, 2160)
check("1080p keeps the old limits", (w1, m1) == (ge.WARN_BYTES, ge.MAX_BYTES))
check("4K limits are 4x", (w4, m4) == (ge.WARN_BYTES * 4, ge.MAX_BYTES * 4))
check("1440p is not 4K", ge.limits(2560, 1440) == (w1, m1))
check("ultrawide 5K counts as 4K class", ge.limits(5120, 2880)[0] == w4)

log = []
messagebox.askyesno = lambda *a, **k: (log.append(("yn", a)), False)[1]
messagebox.showwarning = lambda *a, **k: log.append(("warn", a))
messagebox.showinfo = lambda *a, **k: log.append(("info", a))
root = tk.Tk(); root.geometry("900x860+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.6)
entry = [t for t in TOOLS if t.get("id") == "GIF creator"][0]
app.open_entry(entry); pump(.5); capture = app.tool; tool = capture.gif; capture.nb.select(tool)
# a full-screen 4K recording: 3840 x 2160, 10 fps, 20 s, full size -> ~4.7 GB? use a size between 600 MB and 2.4 GB
tool.region = (0, 0, 1920, 1080); tool.v_seconds.set("20"); tool.v_fps.set("10"); tool.v_size.set("Full size")
est = ge.estimate_bytes(1920, 1080, 10, 20)
check("test recording is between the two warning sizes", ge.WARN_BYTES < est < ge.WARN_BYTES * 4, est)
gc.GifCreatorTool.monitor_size = staticmethod(lambda r: (1920, 1080))
log.clear(); tool.start_recording()
check("1080p screen: the warning is asked", any(k == "yn" for k, _ in log))
gc.GifCreatorTool.monitor_size = staticmethod(lambda r: (3840, 2160))
log.clear(); tool._update_note(); tool.start_recording(); pump(.2)
check("4K screen: no warning for the same recording", not any(k == "yn" for k, _ in log), log[:2])
tool.phase = "idle"
# still refused when really too much, even on 4K
tool.region = (0, 0, 7680, 4320); tool.v_seconds.set("300"); tool.v_fps.set("30"); log.clear(); tool.start_recording()
check("absurdly big is still refused on 4K", any(k == "warn" for k, _ in log))
print("ALL OK" if not fails else f"FAILS: {fails}")
