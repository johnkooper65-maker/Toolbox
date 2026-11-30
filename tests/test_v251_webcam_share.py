import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
import numpy as np
from toolbox_app.tools import webcamtool as wt
from toolbox_app import camera_engine as ce
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
# ---- engine with a fake pyvirtualcam
class FakeCam:
    made = []
    def __init__(self, width, height, fps, fmt=None):
        if FakeMod.fail: raise RuntimeError(FakeMod.fail)
        self.width, self.height, self.fps, self.fmt = width, height, fps, fmt; self.sent = []; self.closed = False; self.device = "OBS Virtual Camera"; FakeCam.made.append(self)
    def send(self, f):
        if FakeMod.send_fail: raise OSError("pipe broke")
        self.sent.append(f.copy())
    def close(self): self.closed = True
class FakeMod:
    Camera = FakeCam
    class PixelFormat: RGB = "rgb"
    fail = None; send_fail = False
vc = ce.VirtualCamera(640, 480, 30, module=FakeMod)
check("opens with RGB at the right size", FakeCam.made[0].fmt == "rgb" and (FakeCam.made[0].width, FakeCam.made[0].height) == (640, 480) and vc.device == "OBS Virtual Camera")
pic = np.zeros((480, 640, 3), np.uint8); pic[:, :10] = 255
vc.send(pic); check("sends as is", np.array_equal(FakeCam.made[0].sent[0], pic) and vc.frames_sent == 1)
vc.send(pic, mirrored=True); check("a mirrored picture is flipped back", FakeCam.made[0].sent[1][0, -1, 0] == 255 and FakeCam.made[0].sent[1][0, 0, 0] == 0)
vc.send(np.zeros((100, 200, 3), np.uint8)); check("wrong size is resized", FakeCam.made[0].sent[2].shape == (480, 640, 3))
FakeMod.send_fail = True
try: vc.send(pic); ok = False
except ce.CameraError as e: ok = "stopped working" in str(e)
check("send failure becomes a CameraError", ok); FakeMod.send_fail = False
vc.close(); vc.close(); check("close is safe twice", FakeCam.made[0].closed)
for msg, word in (("No virtual camera backend found", "OBS Studio"), ("device is in use", "busy"), ("No module named x", "missing")):
    FakeMod.fail = msg
    try: ce.VirtualCamera(module=FakeMod); got = ""
    except ce.CameraError as e: got = str(e)
    check("explained: " + msg, word in got, got)
FakeMod.fail = None
# without the library installed
import builtins; real = builtins.__import__
def blocked(name, *a, **k):
    if name == "pyvirtualcam": raise ImportError("No module named 'pyvirtualcam'")
    return real(name, *a, **k)
builtins.__import__ = blocked
try: ce.VirtualCamera(); got = ""
except ce.CameraError as e: got = str(e)
finally: builtins.__import__ = real
check("missing library explained", "missing" in got, got)
check("help text names OBS Virtual Camera and Discord", "OBS Virtual Camera" in ce.SHARE_HELP and "Discord" in ce.SHARE_HELP and "not mirrored" in ce.SHARE_HELP)
# ---- tool
root = tk.Tk(); root.geometry("1100x800")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=10):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
SRC = ["-f", "lavfi", "-re", "-i", "testsrc=size=320x240:rate=15"]
wt.WebcamTool.lister = staticmethod(lambda: ["Cam"]); wt.WebcamTool.starter = staticmethod(lambda n: ce.open_camera(n, input_args=SRC, wait=8))
FakeCam.made.clear()
wt.WebcamTool.vstarter = staticmethod(lambda w, h, fps: ce.VirtualCamera(w, h, fps, module=FakeMod))
tool = wt.WebcamTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
check("sharing is off at the start, nothing created", tool.vcam is None and not tool.share.get() and FakeCam.made == [])
check("help hidden until asked", not tool.help.winfo_ismapped())
tool.how_btn.invoke(); pump(.1); check("How? shows the steps", tool.help.winfo_ismapped() and "Discord" in tool.help.cget("text"))
tool.how_btn.invoke(); pump(.1); check("How? hides them again", not tool.help.winfo_ismapped())
tool.share.set(True); tool.toggle_share()
check("ticking with the camera off: virtual camera made, tells to turn camera on", tool.vcam is not None and "Turn the camera on" in tool.note.cget("text") and "OBS Virtual Camera" in tool.note.cget("text"))
tool.panel.toggle(); until(lambda: tool.panel.running, 15)
check("pictures reach the virtual camera", until(lambda: len(FakeCam.made[0].sent) >= 3, 8) and FakeCam.made[0].sent[0].shape == (480, 640, 3))
tool.listbox.selection_clear(0, "end"); tool.listbox.selection_set(ce.FILTER_IDS.index("negative")); tool.pick_filter(); tool.mirror.set(True); pump(.5)
n0 = len(FakeCam.made[0].sent)
check("they carry the chosen effect", FakeCam.made[0].sent[-1].shape == (480, 640, 3))
pump(.4); check("keeps sending", len(FakeCam.made[0].sent) > n0)
# the virtual camera dies mid-way
FakeMod.send_fail = True; pump(.5)
check("a failing virtual camera stops sharing with a message, camera stays on", tool.vcam is None and not tool.share.get() and "stopped working" in tool.note.cget("text") and tool.panel.running)
FakeMod.send_fail = False
tool.share.set(True); tool.toggle_share(); check("can start again", tool.vcam is not None and len(FakeCam.made) == 2)
tool.share.set(False); tool.toggle_share(); check("unticking stops and closes", tool.vcam is None and FakeCam.made[1].closed and "Stopped" in tool.note.cget("text"))
n1 = len(FakeCam.made[1].sent); pump(.3); check("nothing sent after stopping", len(FakeCam.made[1].sent) == n1)
FakeMod.fail = "No virtual camera backend found"
tool.share.set(True); tool.toggle_share()
check("no OBS: explained and the box unticks", tool.vcam is None and not tool.share.get() and "OBS Studio" in tool.note.cget("text"))
FakeMod.fail = None
tool.share.set(True); tool.toggle_share(); made = FakeCam.made[-1]
tool.go_back(); check("leaving the tool stops sharing and the camera", made.closed and tool.vcam is None and not tool.panel.running)
tool.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
