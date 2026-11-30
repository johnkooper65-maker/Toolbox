import os, sys, time, tempfile
sys.path.insert(0, "/home/claude/stage/toolbox")
import numpy as np
from toolbox_app import camera_engine as ce
from toolbox_app.core import find_ffmpeg
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
NEW = '''[dshow @ 000001] "Integrated Camera" (video)
[dshow @ 000001]   Alternative name "@device_pnp_\\\\?\\usb#vid_04f2"
[dshow @ 000001] "Logitech QuickCam" (video)
[dshow @ 000001] "Microphone (Realtek)" (audio)
[dshow @ 000001] "Integrated Camera" (video)
dummy: Immediate exit requested'''
check("new layout", ce.parse_dshow_list(NEW) == ["Integrated Camera", "Logitech QuickCam"])
OLD = '''[dshow @ 0000] DirectShow video devices (some may be both video and audio devices)
[dshow @ 0000]  "USB2.0 HD UVC WebCam"
[dshow @ 0000]     Alternative name "@device_pnp_x"
[dshow @ 0000] DirectShow audio devices
[dshow @ 0000]  "Microphone Array"
[dshow @ 0000]     Alternative name "@device_cm_y"'''
check("old layout", ce.parse_dshow_list(OLD) == ["USB2.0 HD UVC WebCam"])
check("nothing found", ce.parse_dshow_list("") == [] and ce.parse_dshow_list(None) == [])
class R:  # fake run result
    def __init__(s, err): s.stderr, s.stdout, s.returncode = err, "", 1
seen = []
check("list_cameras via ffmpeg", ce.list_cameras("ffmpeg", run=lambda cmd, **k: (seen.append(cmd), R(NEW))[1], platform="win32") == ["Integrated Camera", "Logitech QuickCam"] and "dshow" in seen[0] and seen[0][0] == "ffmpeg")
try: ce.list_cameras(platform="linux"); check("not on linux", False)
except ce.CameraError as e: check("not on linux", "Windows" in str(e))
def boom(cmd, **k): raise OSError("x")
try: ce.list_cameras("ffmpeg", run=boom, platform="win32"); check("run failure", False)
except ce.CameraError: check("run failure", True)
# error explanations
check("busy", "another program" in ce.explain_camera_error("Could not run graph (sanity check failed)"))
check("denied", "Privacy" in ce.explain_camera_error("Access is denied"))
check("missing", "plugged in" in ce.explain_camera_error("Could not find video device with name [x]"))
check("unknown", ce.explain_camera_error("???") == "The camera couldn't be started." and ce.explain_camera_error(None) == "The camera couldn't be started.")
# ---- stream from a fake source
ff = find_ffmpeg()
SRC = ["-f", "lavfi", "-re", "-i", "testsrc=size=320x240:rate=15"]
try: ce.CameraStream(None); check("needs a name", False)
except ce.CameraError: check("needs a name", True)
s = ce.open_camera("x", input_args=SRC)
f = None; end = time.time() + 5
while f is None and time.time() < end: f = s.latest(); time.sleep(.03)
check("frames are 640x480 whatever the camera gives", f is not None and len(f) == 640 * 480 * 3 and ce.to_array(f).shape == (480, 640, 3) and s.alive)
s.stop(); check("stop", not s.alive)
try: ce.open_camera("x", input_args=["-f", "lavfi", "-i", "nosuchsource=1"], wait=3); check("failed start explained", False)
except ce.CameraError as e: check("failed start explained", len(str(e)) > 10, str(e))
t0 = time.time()
try: ce.open_camera("x", input_args=["-i", "/nonexistent/file.mp4"], wait=4); check("missing source", False)
except ce.CameraError: check("missing source fails fast", time.time() - t0 < 3.5)
class FakeStream:
    def __init__(self, name, ffmpeg=None, input_args=None): self.count = 0; self.frames = []; self.stopped = False
    alive = True
    def stop(self): self.stopped = True
    def problem(self): return "The camera is being used by another program. Close it there and try again."
fs = []
def fac(*a, **k): fs.append(FakeStream(*a, **k)); return fs[-1]
t0 = time.time()
try: ce.open_camera("x", wait=.5, factory=fac); check("timeout", False)
except ce.CameraError as e: check("timeout: stopped and explained", fs[0].stopped and "another program" in str(e) and time.time() - t0 < 2)
# ---- filters
rng = np.random.default_rng(0)
img = rng.integers(0, 256, (480, 640, 3), dtype=np.uint8); img[:, :320, 0] = 255
ctx = ce.Context()
check("31 filters, unique ids, starting with normal", len(ce.FILTERS) >= 30 and len(set(ce.FILTER_IDS)) == len(ce.FILTERS) and ce.FILTER_IDS[0] == "normal")
t_all = {}
for fid in ce.FILTER_IDS:
    t0 = time.time()
    out = ce.apply_filter(fid, img, ctx)
    t_all[fid] = time.time() - t0
    check(f"filter {fid}: same size, uint8", out.shape == img.shape and out.dtype == np.uint8 and out.flags["C_CONTIGUOUS"])
slow = {k: round(v, 3) for k, v in t_all.items() if v > 0.12}
check("every filter is fast enough (<120 ms on this machine)", not slow, slow)
check("normal is untouched", np.array_equal(ce.apply_filter("normal", img, ctx), img))
bw = ce.apply_filter("bw", img, ctx); check("black & white has equal channels", np.array_equal(bw[..., 0], bw[..., 1]) and np.array_equal(bw[..., 1], bw[..., 2]))
check("negative inverts", np.array_equal(ce.apply_filter("negative", img, ctx), 255 - img) and np.array_equal(ce.apply_filter("negative", 255 - img, ctx), img))
sep = ce.apply_filter("sepia", img, ctx); check("sepia is warm", sep[..., 0].mean() > sep[..., 1].mean() > sep[..., 2].mean())
check("upside down", np.array_equal(ce.apply_filter("upside", img, ctx), img[::-1]))
ml = ce.apply_filter("mirror_l", img, ctx); check("mirror left: right half is the left half flipped", np.array_equal(ml[:, 320:], img[:, :320][:, ::-1]) and np.array_equal(ml[:, :320], img[:, :320]))
mr = ce.apply_filter("mirror_r", img, ctx); check("mirror right", np.array_equal(mr[:, :320], img[:, 320:][:, ::-1]))
grad = np.tile(np.linspace(0, 255, 640, dtype=np.uint8)[None, :, None], (480, 1, 3))
th = ce.apply_filter("thermal", grad, ctx); check("thermal: dark is dark, bright is bright", th[0, 0].sum() < 60 and th[0, -1].sum() > 600)
px = ce.apply_filter("pixelate", img, ctx); check("pixelate makes blocks", np.array_equal(px[0:16, 0:16], np.broadcast_to(px[0, 0], (16, 16, 3))))
po = ce.apply_filter("posterize", img, ctx); check("posterize: few levels", len(np.unique(po)) <= 4)
check("night vision is green", (lambda o: o[..., 1].mean() > 3 * o[..., 0].mean())(ce.apply_filter("night", img, ctx)))
flat = np.full((480, 640, 3), 120, np.uint8)
check("bulge keeps a flat picture flat, pinch too", np.array_equal(ce.apply_filter("bulge", flat, ctx), flat) and np.array_equal(ce.apply_filter("pinch", flat, ctx), flat))
b1 = ce.apply_filter("bulge", img, ctx); check("bulge changes the middle but not the corners", not np.array_equal(b1[200:280, 280:360], img[200:280, 280:360]) and np.array_equal(b1[:10, :10], img[:10, :10]))
c2 = ce.Context(); a1 = ce.apply_filter("trails", np.zeros((48, 64, 3), np.uint8), c2); a2 = ce.apply_filter("trails", np.full((48, 64, 3), 200, np.uint8), c2)
check("ghost trails remember the last picture", 40 < a2.mean() < 100, a2.mean())
check("other picture size is fine for every filter", all(ce.apply_filter(f, img[:100, :150], ce.Context()).shape == (100, 150, 3) for f in ce.FILTER_IDS))
check("unknown filter falls back to normal", np.array_equal(ce.apply_filter("zzz", img, ctx), img))
# ---- sliders
check("sliders at rest change nothing", ce.adjust(img) is img)
check("brighter / darker", ce.adjust(flat, 50).mean() > 120 and ce.adjust(flat, -50).mean() < 120)
check("contrast", ce.adjust(img, 0, 2.0).std() > img.std() and ce.adjust(img, 0, 0.3).std() < img.std())
check("zero saturation is grey", (lambda o: np.abs(o[..., 0].astype(int) - o[..., 1]).max() <= 1)(ce.adjust(img, 0, 1.0, 0.0)))
check("extremes stay in range", ce.adjust(img, 100, 3, 3).max() <= 255 and ce.adjust(img, -100, 3, 3).min() >= 0)
p = ce.process(img, "normal", ce.Context(), mirror=True); check("process mirrors", np.array_equal(p, img[:, ::-1]) and p.flags["C_CONTIGUOUS"])
c3 = ce.Context(); ce.process(img, "film", c3); ce.process(img, "film", c3); check("tick advances", c3.tick == 2)
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
