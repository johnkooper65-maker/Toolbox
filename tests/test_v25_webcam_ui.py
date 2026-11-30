import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
import numpy as np
from PIL import Image
from toolbox_app.tools import webcamtool as wt
from toolbox_app import camera_engine as ce, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("1100x800")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=10):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
SRC = ["-f", "lavfi", "-re", "-i", "testsrc=size=320x240:rate=15"]
state = {"cams": ["Integrated Camera", "Logitech QuickCam"], "err": None, "started": [], "listed": 0}
def lister():
    state["listed"] += 1
    if state["err"] == "list": raise ce.CameraError("No camera was found. Is it plugged in and switched on?")
    return list(state["cams"])
def starter(name):
    state["started"].append(name)
    if state["err"] == "start": raise ce.CameraError("The camera is being used by another program. Close it there and try again.")
    return ce.open_camera(name, input_args=SRC, wait=8)
saved = {"path": None}
wt.WebcamTool.lister = staticmethod(lister); wt.WebcamTool.starter = staticmethod(starter)
wt.WebcamTool.saver = staticmethod(lambda parent: saved["path"])
tool = wt.WebcamTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
p = tool.panel
check("camera is OFF at start, nothing listed or opened", not p.running and state["listed"] == 0 and state["started"] == [] and p.button.cget("text") == "Turn camera on" and "stays off" in p.status.cget("text"))
check("31 effects listed", tool.listbox.size() == len(ce.FILTERS) >= 30 and tool.filter_id == "normal")
check("saving with no picture is refused politely", tool.save_picture() is False and "Turn the camera on first" in tool.note.cget("text"))
p.toggle(); check("pressing the button starts it", until(lambda: p.running, 15) and state["started"] == ["Integrated Camera"] and p.button.cget("text") == "Turn camera off")
check("two cameras: picker appears", p.combo.winfo_ismapped() and list(p.combo.cget("values")) == state["cams"])
check("pictures arrive", until(lambda: p.photo is not None and tool.last_output is not None, 8) and tool.last_output.shape == (480, 640, 3))
# filter choice
idx = ce.FILTER_IDS.index("negative"); tool.listbox.selection_clear(0, "end"); tool.listbox.selection_set(idx); tool.pick_filter(); pump(.6)
raw = ce.to_array(p.stream.latest() or b"\0" * 640 * 480 * 3) if False else None
check("filter applied", tool.filter_id == "negative")
tool.mirror.set(False); tool.bright.set(0); pump(.5); a = tool.last_output.copy()
tool.listbox.selection_clear(0, "end"); tool.listbox.selection_set(0); tool.pick_filter(); pump(.5)
b = tool.last_output
check("negative looks different from normal", abs(float(a.mean()) - float(b.mean())) > 1 or not np.array_equal(a, b))
tool.bright.set(60); pump(.5); c = tool.last_output; tool.bright.set(0); pump(.4); d = tool.last_output
check("brightness slider works live", c.mean() > d.mean() + 10, (c.mean(), d.mean()))
tool.saturation.set(0); pump(.5); g = tool.last_output; check("colour slider: zero is grey", np.abs(g[..., 0].astype(int) - g[..., 1]).max() <= 1); tool.reset_sliders(); check("reset sliders", tool.bright.get() == 0 and tool.contrast.get() == 1.0 and tool.saturation.get() == 1.0)
# every filter works on live pictures without killing the camera
for fid in ce.FILTER_IDS:
    tool.filter_id = fid; tool.ctx = ce.Context(); pump(.12)
check("every filter ran live and the camera is still on", p.running and p.stream.alive)
tool.filter_id = "normal"
# snapshot
out = os.path.join(home, "snap.png"); saved["path"] = out
check("save picture", tool.save_picture() is True and os.path.exists(out) and Image.open(out).size == (640, 480) and "Saved" in tool.note.cget("text"))
saved["path"] = os.path.join(home, "snap.jpg"); check("save as jpg", tool.save_picture() and Image.open(saved["path"]).format == "JPEG")
saved["path"] = os.path.join(home, "noext"); check("no extension gets .png", tool.save_picture() and os.path.exists(saved["path"] + ".png"))
saved["path"] = "";  check("cancelled save dialog", tool.save_picture() is False)
saved["path"] = os.path.join(home, "nodir", "x.png"); check("unwritable place explained", tool.save_picture() is False and "couldn't be saved" in tool.note.cget("text"))
# switch camera
p.camera_var.set("Logitech QuickCam"); p.switch(); check("switching restarts on the other camera", until(lambda: p.running and state["started"][-1] == "Logitech QuickCam", 15) and p.last_camera == "Logitech QuickCam")
# turn off
p.toggle(); check("off", not p.running and p.button.cget("text") == "Turn camera on" and "off" in p.canvas.itemcget(p.text, "text"))
check("the picture is gone from the screen", p.canvas.itemcget(p.image_item, "image") == "")
# errors
state["err"] = "start"; p.toggle(); until(lambda: not p.starting, 10)
check("busy camera explained, still off", not p.running and "another program" in p.status.cget("text") and p.button.cget("text") == "Turn camera on" and str(p.button.cget("state")) == "normal")
state["err"] = "list"; p.toggle(); until(lambda: not p.starting, 10); check("no camera explained", "plugged in" in p.status.cget("text") and not p.running)
state["err"] = None; state["cams"] = ["Only Cam"]; p.toggle(); until(lambda: p.running, 15)
check("one camera: no picker", p.running and not p.combo.winfo_ismapped())
# camera vanishes
p.stream.proc.kill(); check("unplugged camera is noticed", until(lambda: not p.running, 5) and "stopped" in p.status.cget("text") or "another" in p.status.cget("text") or not p.running)
# closed while starting
state["cams"] = ["Slow"]; real = state["started"]
def slow_start(name):
    time.sleep(1.0); return ce.open_camera(name, input_args=SRC, wait=8)
wt.WebcamTool.starter = staticmethod(slow_start)
p.toggle(); check("starting", p.starting and p.button.cget("text") == "Cancel"); p.toggle()
check("cancelling while it starts", not p.starting and not p.running and p.button.cget("text") == "Turn camera on")
pump(2.5); check("the late camera is stopped, not turned on", not p.running and p.stream is None)
# settings
tool.filter_id = "sepia"; tool.mirror.set(False); tool.bright.set(25); p.last_camera = "Only Cam"; tool.save()
cfg = core.load_config()["webcam"]
check("settings saved", cfg["filter"] == "sepia" and cfg["mirror"] is False and cfg["brightness"] == 25 and cfg["camera"] == "Only Cam")
tool.destroy(); pump(.2)
wt.WebcamTool.starter = staticmethod(starter)
t2 = wt.WebcamTool(root, lambda: None); t2.pack(); pump(.3)
check("settings restored, camera still off", t2.filter_id == "sepia" and t2.mirror.get() is False and t2.bright.get() == 25 and not t2.panel.running and t2.listbox.curselection() == (ce.FILTER_IDS.index("sepia"),) and t2.panel.last_camera == "Only Cam")
check("camera is never started on its own", len(state["started"]) >= 1 and not t2.panel.running)
state["cams"] = ["Other", "Only Cam"]; t2.panel.toggle(); until(lambda: t2.panel.running, 15)
check("remembered camera is picked when it exists", state["started"][-1] == "Only Cam")
t2.go_back(); check("leaving the tool turns the camera off", not t2.panel.running)
t2.destroy()
import subprocess
left = subprocess.run("pgrep -f '[t]estsrc=size=320x240' | wc -l", shell=True, capture_output=True, text=True).stdout.strip()
check("no ffmpeg left running", left == "0", left)
root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
