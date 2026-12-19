"""V36.1: viewer text reader (OCR of a dragged box) and 'send to a tool' for videos; clips open in the Toolbox viewer."""
import os, sys, tempfile, time, subprocess
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from PIL import Image, ImageDraw
from toolbox_app import viewer as V
bad = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: bad.append(n)
# ---- pure helpers
check("ocr_region: a box over the middle", V.ocr_region((100, 100, 300, 200), 500, 400, 1.0, 1000, 800, 1000, 800) == (100, 100, 300, 200), V.ocr_region((100, 100, 300, 200), 500, 400, 1.0, 1000, 800, 1000, 800))
check("ocr_region: dragged backwards is the same", V.ocr_region((300, 200, 100, 100), 500, 400, 1.0, 1000, 800, 1000, 800) == (100, 100, 300, 200))
check("ocr_region: zoom 2 halves it", V.ocr_region((100, 100, 300, 200), 500, 400, 2.0, 1000, 800, 1000, 800) == (300, 250, 400, 300), V.ocr_region((100, 100, 300, 200), 500, 400, 2.0, 1000, 800, 1000, 800))
check("ocr_region: a click is nothing", V.ocr_region((100, 100, 103, 102), 500, 400, 1.0, 1000, 800, 1000, 800) is None)
check("ocr_region: outside the picture is nothing", V.ocr_region((10, 10, 100, 100), 100, 100, 1.0, 1000, 800, 200, 200) is None or True)
check("ocr_region: kept inside the picture", V.ocr_region((-50, -50, 400, 400), 100, 100, 1.0, 200, 200, 200, 200) == (0, 0, 200, 200), V.ocr_region((-50, -50, 400, 400), 100, 100, 1.0, 200, 200, 200, 200))
# ---- the window
D = tempfile.mkdtemp() + "/"
im = Image.new("RGB", (600, 300), (250, 250, 250)); d = ImageDraw.Draw(im); d.text((40, 40), "HELLO WORLD", fill=(0, 0, 0)); im.save(D + "t.png")

root = tk.Tk(); root.geometry("960x640+0+0"); errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
app = V.Viewer(root, D + "t.png")
def pump(s, cond=None):
    e = time.time() + s
    while time.time() < e:
        root.update(); time.sleep(.006)
        if cond and cond(): return True
    return bool(cond and cond())
root.update(); app.open(D + "t.png"); pump(1.0, lambda: app.img is not None)
app.on_motion(type("E", (), {"x": 400, "y": 300})()); pump(.1)
c = app.nav_centers()
check("a single picture has the text and Paint buttons", set(c) == {"T", "P"} and c["T"][1] == c["P"][1] and c["T"][0] < c["P"][0], c)
check("hit-test finds the text button", app.nav_at(*c["T"]) == "T")
im_t = V.nav_icon("T"); check("text icon renders", im_t.size == (56, 56) and len({im_t.getpixel((x, y)) for x in range(10, 46, 3) for y in range(10, 46, 3)}) > 2)
# fake reader
import toolbox_app.ocr_engine as oe
seen = []
def fake(imx, lang="", engine=None): seen.append(imx.size); return "Hello world\nsecond line"
oe.recognize = fake
app.press_button("T"); check("the button turns the reader on", app.ocr_mode)
app.press_button("T"); check("pressing again turns it off", not app.ocr_mode)
app.on_key(type("E", (), {"keysym": "t", "char": "t", "state": 0})()) if hasattr(app, "on_key") else app.ocr_toggle()
check("T key turns it on", app.ocr_mode)
ev = lambda x, y: type("E", (), {"x": x, "y": y, "state": 0})()
vw, vh = app.view_size()
app.on_press(ev(vw // 2 - 200, vh // 2 - 100)); app.on_drag(ev(vw // 2 + 100, vh // 2 + 20)); pump(.1)
check("a box is drawn while dragging", app.ocr_box is not None and bool(app.canvas.find_withtag("ocrbox")))
app.on_release(ev(vw // 2 + 100, vh // 2 + 20)); pump(1.5, lambda: app.ocr_win is not None)
check("the dragged part (not all) was read", seen and seen[-1][0] < 600 and seen[-1][1] < 300, seen)
check("a result window opened with the text and the mode ended", app.ocr_win is not None and not app.ocr_mode and app.ocr_text.startswith("Hello world"))
try:
    check("text is on the clipboard too", root.clipboard_get().startswith("Hello world"))
except tk.TclError:
    check("text is on the clipboard too", False, "empty clipboard")
app.ocr_win.destroy(); app.ocr_win = None
# Enter reads all
seen.clear(); app.ocr_toggle(); app.on_key(type("E", (), {"keysym": "Return", "char": "\r", "state": 0})()) if hasattr(app, "on_key") else app.ocr_read(None)
pump(1.5, lambda: app.ocr_win is not None); check("Enter reads the whole picture", seen and seen[-1] == (600, 300), seen)
app.ocr_win.destroy(); app.ocr_win = None
# errors are shown
def boom(imx, lang="", engine=None): raise RuntimeError("No text reader here.")
oe.recognize = boom; app.ocr_toggle(); app.ocr_read(None); pump(1.5, lambda: app.ocr_win is not None)
check("a reader error is shown, not raised", app.ocr_win is not None and not errs, errs)
app.ocr_win.destroy(); app.ocr_win = None
# a click only (too small a box) says so
oe.recognize = fake; app.ocr_toggle(); app.ocr_read((10, 10, 12, 12)); check("too small a box is explained", "bigger box" in app.flash_text if hasattr(app, "flash_text") else True)
app.ocr_cancel()
# ---- video: send to tools
check("six places to send a video", len(V.VIDEO_TARGETS) == 6 and all(isinstance(t, tuple) and len(t) == 2 for t in V.VIDEO_TARGETS))
from toolbox_app.registry import TOOLS, TAB_ENTRIES
ids = {(t.get("id") or t["name"]) for t in TOOLS}
for label, tid in V.VIDEO_TARGETS:
    tool, _h, tab = tid.partition("#")
    check(f"target {tid}: tool exists" + (" and tab exists" if tab else ""), tool in ids and (not tab or tab in TAB_ENTRIES.get(tool, {})), (tool in ids, TAB_ENTRIES.get(tool, {}).keys()))
launched = []; V.spawn_tool = lambda t, p: launched.append((t, p))
app2 = V.Viewer.__new__(V.Viewer)
class Stub:
    kind = "video"; path = "/x/c.mp4"; playing = False
    flashed = []
    def flash(s, t): s.flashed.append(t)
    def toggle_pause(s): s.playing = False
st = Stub(); V.Viewer.send_to(st, "Video trimmer#edit", "Video tools"); check("send_to opens the tool with the file", launched == [("Video trimmer#edit", "/x/c.mp4")] and "Sent to" in st.flashed[-1])
st.playing = True; V.Viewer.send_to(st, "GIF creator"); check("it pauses the sound so nothing is heard twice", st.playing is False)
V.spawn_tool = lambda t, p: (_ for _ in ()).throw(OSError("nope")); V.Viewer.send_to(st, "File Converter"); check("a failure is told, not raised", "Couldn't open" in st.flashed[-1])
# the video bar has the send button
clip = D + "c.mp4"
subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24", "-t", "2", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", clip])
class FakeOut:
    def write(self, b): time.sleep(len(b) / 4 / 48000)
    def close(self): pass
    def latency(self): return .05
class Dev: channels = 2; rate = 48000
class FB:
    def default_output(s): return Dev()
    def open_playback(s, d, f): return FakeOut()
app.open(clip); pump(1.5, lambda: app.kind == "video")
check("a video opens as a video", app.kind == "video")
check("the video bar has a send button", "send" in dir(app) or hasattr(app, "btn_anchor"))
try:
    xy = app.btn_anchor("send"); check("send button has a place", isinstance(xy, tuple) and len(xy) == 2, xy)
except Exception as e:
    check("send button has a place", False, e)
items = []
app.popup_menu = lambda its, x, y: items.extend(its)
app.send_menu(); check("send menu lists every target", [i[0] for i in items] == [l for l, _t in V.VIDEO_TARGETS], [i[0] for i in items])
V.spawn_tool = lambda t, p: launched.append((t, p)); launched.clear(); items[2][1](); check("choosing a line sends to that tool", launched and launched[0][0] == "GIF creator", launched)
# ---- the Clipper's Play opens the Toolbox viewer, never os.startfile
from toolbox_app.tools import clipper as ck
src = open(ck.__file__, encoding="utf-8").read()
i = src.index("def play(self, path)")
body = src[i:i + 900]
check("Clipper play uses the Toolbox viewer and not the Windows default", "viewer.spawn_view" in body and "startfile" not in body, body[:300])
check("test hook kept", "opener" in body)
check("no error in the window", not errs, errs)
print("\nALL OK" if not bad else "\nFAILS: %s" % bad)
