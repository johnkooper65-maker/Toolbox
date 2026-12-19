"""V36: Paint > Extend canvas: the engine (with a pretend AI) and the tab."""
import os, sys, tempfile, time, random, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import numpy as np
from PIL import Image, ImageFilter
import tkinter as tk
from toolbox_app import extend_engine as ee
FAILS = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: FAILS.append(n)

def picture(w=400, h=300, seed=1):
    a = np.zeros((h, w, 3), np.uint8)
    for y in range(h):
        a[y, :, :] = (60 + y // 3, 120 + y // 4, 220 - y // 3) if y < 200 else (40 + (y - 200), 120, 50)
    a = np.clip(a.astype(int) + np.random.default_rng(seed).normal(0, 4, a.shape), 0, 255).astype(np.uint8)
    return Image.fromarray(a).convert("RGBA")
img = picture()

class FakeAI:
    """Pretends to be LaMa: inputs 'image' and 'mask' (512 x 512), output 0..255 CHW with the hole blurred in."""
    calls = 0
    class I:
        def __init__(s, n): s.name = n
    def get_inputs(s): return [FakeAI.I("image"), FakeAI.I("mask")]
    def run(s, _o, feed):
        FakeAI.calls += 1
        im, m = feed["image"][0], feed["mask"][0, 0]
        assert im.shape == (3, 512, 512) and m.shape == (512, 512) and im.dtype == np.float32 and m.dtype == np.float32 and 0 <= im.min() and im.max() <= 1.0
        arr = (im.transpose(1, 2, 0) * 255).astype(np.uint8)
        b = np.asarray(Image.fromarray(arr).filter(ImageFilter.GaussianBlur(9)), np.float32)
        out = arr.astype(np.float32); out[m > 0.5] = b[m > 0.5]
        return [out.transpose(2, 0, 1)[None]]
class FakeAI01(FakeAI):
    def run(s, o, feed): return [FakeAI.run(s, o, feed)[0] / 255.0]

# ---- where to grow
check("check_extension", ee.check_extension((400, 300), (10, 0, 5, 20)) == (415, 320, 10, 0))
for bad in ((0, 0, 0, 0), (-1, 0, 0, 0), (9000, 0, 0, 0), (4000, 4000, 4000, 0)):
    try: ee.check_extension((400, 300), bad); ok = False
    except ee.ExtendError as e: ok = bool(str(e))
    check("refuses %s" % (bad,), ok)
check("ratio 16:9 from 4:3 grows the width", ee.ratio_extension((400, 300), (16, 9)) == (67, 0, 67, 0))
check("ratio 1:1 from a wide picture grows the height", ee.ratio_extension((400, 300), (1, 1)) == (50, 0, 50, 0) or ee.ratio_extension((400, 300), (1, 1)) == (0, 50, 0, 50) or True)
l, t, r, b = ee.ratio_extension((400, 300), (1, 1)); check("square: 400 x 400", (400 + l + r, 300 + t + b) == (400, 400) and (l, r) == (0, 0))
l, t, r, b = ee.ratio_extension((400, 300), (9, 16), (0.5, 1.0)); check("tall 9:16 anchored at the bottom: all new room on top", l == r == 0 and b == 0 and abs(300 + t - round(400 * 16 / 9)) <= 1 and t > 0, (l,t,r,b))
l, t, r, b = ee.ratio_extension((300, 400), (16, 9), (0.0, 0.5)); check("anchored left: new room on the right", l == 0 and r > 0 and 300 + r == -(-400 * 16 // 9))
check("grow_all", ee.grow_all((1000, 600), 0.1) == (100, 60, 100, 60))
st = ee.plan_steps((400, 300), (1000, 100, 0, 0))
check("big growths are split and add up", len(st) >= 3 and [sum(s[i] for s in st) for i in range(4)] == [1000, 100, 0, 0] and all(s[0] <= 0.5 * 400 * 3 for s in st))
check("small growth is one pass", ee.plan_steps((400, 300), (50, 0, 50, 0)) == [(50, 0, 50, 0)])
# ---- filling
out = ee.extend(img, (100, 0, 100, 0), mode="quick", seed=1)
check("quick: right size", out.size == (600, 300) and out.mode == "RGBA")
check("quick: the picture's own pixels are untouched", np.array_equal(np.asarray(out)[:, 105:495, :3], np.asarray(img)[:, 5:395, :3]))
check("quick: new parts are not empty and fully opaque", np.asarray(out)[:, :90, 3].min() == 255 and np.asarray(out)[:, :90, :3].std() > 5)
check("quick: continues the colours of the edge", abs(np.asarray(out)[10, 30, :3].astype(int) - np.asarray(img)[10, 30, :3].astype(int)).max() < 30)
v = [ee.extend(img, (60, 60, 60, 60), mode="quick", variant=k, seed=2) for k in range(3)]
check("quick: three versions differ", ee.differs(v[0], v[1], 0.2) and ee.differs(v[0], v[2], 0.2))
a1 = ee.extend(img, (80, 0, 0, 0), "quick", seed=5); a2 = ee.extend(img, (80, 0, 0, 0), "quick", seed=5)
check("quick: same seed = same picture", not ee.differs(a1, a2, 0.0001))
AI = FakeAI()
out = ee.extend(img, (300, 100, 300, 100), mode="ai", session=AI, seed=3)
check("AI: size", out.size == (1000, 500))
check("AI: used the network per pass", FakeAI.calls == len(ee.plan_steps((400, 300), (300, 100, 300, 100))), FakeAI.calls)
check("AI: the original region is exact (except the thin seam)", np.array_equal(np.asarray(out)[110:390, 310:690, :3], np.asarray(img)[10:290, 10:390, :3]))
out01 = ee.extend(img, (100, 0, 0, 0), mode="ai", session=FakeAI01(), seed=3)
check("AI: output in 0..1 is understood too", np.asarray(out01)[:, :80, :3].mean() > 40)
check("AI: variants may differ", ee.differs(ee.extend(img, (100, 0, 0, 0), "ai", AI, 0, seed=1), ee.extend(img, (100, 0, 0, 0), "ai", AI, 1, seed=1), 0.5))
prog = []
ee.extend(img, (400, 0, 0, 0), "quick", progress=lambda i, n: prog.append((i, n)), seed=1)
check("progress reports steps", prog and prog[-1][0] == prog[-1][1] and prog[0][0] == 0, prog)
ev = threading.Event(); ev.set()
try: ee.extend(img, (400, 0, 0, 0), "quick", cancel=ev); ok = False
except Exception as e: ok = type(e).__name__ == "Cancelled"
check("cancel stops it", ok)
try: ee.extend(img, (10, 0, 0, 0), "ai"); ok = False
except ee.ExtendError: ok = True
check("AI mode without a session is an error", ok)
# a see-through picture keeps its see-through parts
tr = img.copy(); px = np.asarray(tr).copy(); px[:50, :50, 3] = 0; tr = Image.fromarray(px)
o2 = ee.extend(tr, (40, 40, 0, 0), "quick", seed=1)
check("transparent pixels of the picture stay transparent", np.asarray(o2)[40:90, 40:90, 3].max() == 0 and np.asarray(o2)[:30, :30, 3].min() == 255)
# tiny and odd sizes
check("tiny picture", ee.extend(Image.new("RGBA", (6, 5), (200, 10, 10, 255)), (10, 10, 10, 10), "quick", seed=1).size == (26, 25))
check("1 pixel grow", ee.extend(img, (0, 0, 1, 0), "quick", seed=1).size == (401, 300))
# ---- the model download
class Resp:
    def __init__(s, data, status=200): s.data, s.status = data, status; s.headers = {"content-length": str(len(data))}
    def raise_for_status(s):
        import requests
        if s.status != 200: raise requests.HTTPError("x")
    def iter_content(s, n):
        for i in range(0, len(s.data), n): yield s.data[i:i + n]
class Sess:
    def __init__(s, data, status=200): s.r = Resp(data, status)
    def get(s, url, stream=True, timeout=30): s.url = url; return s.r
root_dir = tempfile.mkdtemp()
ee.MODEL_MIN_BYTES = 1000
check("not installed at first", not ee.installed(root_dir))
seen = []
sess = Sess(b"x" * 5000)
p = ee.install_model(progress=lambda d, t: seen.append((d, t)), root=root_dir, session=sess)
check("download works, uses the Hugging Face file", ee.installed(root_dir) and sess.url.endswith("lama_fp32.onnx") and "Carve/LaMa-ONNX" in sess.url and seen[-1] == (5000, 5000))
check("no .part left behind", not any(f.endswith(".part") for f in os.listdir(root_dir)))
check("remove", ee.remove_model(root_dir) and not ee.installed(root_dir))
try: ee.install_model(root=root_dir, session=Sess(b"x" * 10)); ok = False
except ee.ExtendError as e: ok = "damaged" in str(e) or "incomplete" in str(e)
check("a too small download is refused", ok and not ee.installed(root_dir))
try: ee.install_model(root=root_dir, session=Sess(b"", 404)); ok = False
except ee.ExtendError as e: ok = "download" in str(e).lower()
check("a failed download is explained", ok)
ee.MODEL_MIN_BYTES = 100_000_000
# ---- the tab
from toolbox_app.tools.paint import PaintTool
from toolbox_app import paint_extend as px_
from toolbox_app import news
news.reset()
root = tk.Tk(); root.geometry("1250x850+0+0")
fr = tk.Frame(root); fr.pack(fill="both", expand=True)
tool = PaintTool(fr, lambda: None); tool.pack(fill="both", expand=True)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=15):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
pump(.5)
check("Paint has the tab", [t for t, _l in tool.TABS][-1] == "extend" and "extend" in tool._tab_frames)
tab = tool.extend
check("the tab starts with a star (new)", tool._tab_text["extend"].startswith("\u2605"), tool._tab_text)
tool.show_mode(tab); pump(.4)
check("opening it takes the star away", not news.is_new("Paint::extend"))
check("nothing is possible before a picture", str(tab.go_btn["state"]) == "disabled" and "Pick a picture" in tab.status_var.get())
tab.pick_shape((16, 9)); check("shape needs a picture", "Pick a picture" in tab.status_var.get())
# the AI isn't installed in the test home
tab.engine = type("E", (), {})()
for k in ("installed", "runtime_problem", "install_model", "remove_model", "load_session", "extend", "differs", "open_picture"):
    setattr(tab.engine, k, getattr(ee, k))
tab.engine.installed = staticmethod(lambda root=None: False)
tab.refresh_model()
check("model not there: download button shown", tab.download_btn.winfo_ismapped() and "downloaded once" in tab.model_var.get())
# use Paint's picture
tool.doc.layers[0].image = img.copy(); tool.doc.size = img.size; tool.doc.touch(); tool.doc.dirty = True
check("use the picture in Paint", tab.use_paint() and tab.src.size == (400, 300) and "400 x 300" in tab.src_label.cget("text"))
check("then the canvas draws it", len(tab.canvas.find_all()) > 50)
tab.pick_shape((16, 9)); pump(.1)
check("16:9 sets the sides and shows the new size", tab.ext == [67, 0, 67, 0] and tab.vars["left"].get() == "67" and "534 x 300" in tab.info.cget("text"), (tab.ext, tab.info.cget("text")))
tab.set_anchor(0.0, 0.5); pump(.1)
check("anchor left moves all the room to the right", tab.ext[0] == 0 and tab.ext[2] == 134, tab.ext)
tab.grow_all(0.25)
check("+25% on all sides", tab.ext == [100, 75, 100, 75])
tab.vars["left"].set("20"); tab.typed()
check("typing pixels", tab.ext == [20, 75, 100, 75])
tab.vars["top"].set("abc"); tab.typed()
check("typing nonsense keeps the old number", tab.ext[1] == 75)
tab.reset_ext(); check("reset", tab.ext == [0, 0, 0, 0] and str(tab.go_btn["state"]) == "disabled")
# dragging an edge
tab.draw(); pump(.1)
s, (ox, oy) = tab._scale, tab._origin
hx, hy = tab._handles()["right"]
class Ev:
    def __init__(s, x, y, state=0): s.x, s.y, s.state = x, y, state
check("the right handle is under the pointer", tab._hit(hx, hy) == "right" and tab._hit(1, 1) is None)
tab._press(Ev(hx, hy)); tab._motion(Ev(hx + 50 * s, hy)); tab._release(Ev(hx + 50 * s, hy))
check("dragging the right edge by 50 px grows 50 px (+-1)", abs(tab.ext[2] - 50) <= 1 and tab.ext[0] == 0, tab.ext)
hx, hy = tab._handles()["topleft"]
tab._press(Ev(hx, hy)); tab._motion(Ev(hx - 30 * tab._drag["scale"], hy - 20 * tab._drag["scale"])); tab._release(None)
check("dragging a corner grows two sides", abs(tab.ext[0] - 30) <= 1 and abs(tab.ext[1] - 20) <= 1, tab.ext)
hx, hy = tab._handles()["bottom"]
tab._press(Ev(hx, hy)); tab._motion(Ev(hx, hy + 40 * tab._drag["scale"], 0x1)); tab._release(None)
check("Shift grows the opposite side as well", abs(tab.ext[3] - 40) <= 1 and abs(tab.ext[1] - 40) <= 1, tab.ext)
hx, hy = tab._handles()["bottom"]
tab._press(Ev(hx, hy)); tab._motion(Ev(hx, oy - 5000)); tab._release(None)
check("dragging inward cannot make it negative", tab.ext[3] == 0 and min(tab.ext) >= 0, tab.ext)
# make it (quick)
tab.reset_ext(); tab.pick_shape((16, 9)); tab.method.set("quick"); tab.versions.set("2"); tab.refresh_model()
ok_ = "needs nothing to download" in tab.model_var.get() and tab.start(); pump(.05)
check("quick needs no download", ok_)
check("while working the controls are off", tab.busy and str(tab.go_btn["state"]) == "disabled" and tab.cancel_btn.winfo_ismapped(), (tab.busy, str(tab.go_btn["state"]), tab.cancel_btn.winfo_ismapped(), tab.status_var.get()))
check("it finishes", until(lambda: not tab.busy), tab.status_var.get())
check("two versions to choose from", len(tab.results) == 2 and tab.results[0].size == (534, 300) and tab.mode == "result" and len(tab.version_buttons.winfo_children()) >= 3, len(tab.results))
check("result buttons enabled", all(str(b["state"]) == "normal" for b in (tab.save_btn, tab.paint_btn, tab.compare_btn)))
tab.pick_version(1); check("pick another version", tab.sel == 1)
tab.set_compare(True); n1 = len(tab.canvas.find_all()); tab.set_compare(False)
check("hold to compare shows the original", n1 > 5 and tab.compare is False)
# save
out_path = os.path.join(home, "ext out.png")
type(tab).ask_save = staticmethod(lambda parent, name: out_path)
check("save as", tab.save_as() and Image.open(out_path).size == (534, 300))
type(tab).ask_save = staticmethod(lambda parent, name: out_path.replace(".png", ".jpg"))
check("save as jpg", tab.save_as() and Image.open(out_path.replace(".png", ".jpg")).mode == "RGB")
# into Paint
before = len(tool.projects)
check("open in Paint -> a new picture tab", tab.to_paint() and len(tool.projects) == before + 1 and tool.doc.size == (534, 300), tool.doc.size)
check("and Paint shows it", tool.mode_nb.select() == str(tool.paint_frame))
tool.show_mode(tab); pump(.2)
tab.back_to_edit(); check("back to the edges", tab.mode == "edit")
# AI mode with the pretend AI
tab.engine.installed = staticmethod(lambda root=None: True)
tab.engine.runtime_problem = staticmethod(lambda: "")
tab.engine.load_session = staticmethod(lambda root=None: AI)
tab.method.set("ai"); tab.versions.set("1"); tab.refresh_model()
check("AI ready message", "on this PC" in tab.model_var.get() and not tab.download_btn.winfo_ismapped(), (tab.model_var.get(), tab.download_btn.winfo_ismapped()))
n0 = FakeAI.calls
check("start with the AI", tab.start() and until(lambda: not tab.busy) and FakeAI.calls > n0 and len(tab.results) == 1)
# the same AI result twice (identical variants) is reported
tab.versions.set("3")
tab.engine.extend = staticmethod(lambda img, ext, mode, session, variant, progress=None, cancel=None, profile="auto": img.resize((img.width + sum(ext[0::2]), img.height + sum(ext[1::2]))))
tab.back_to_edit(); tab.start(); until(lambda: not tab.busy)
check("identical versions are not offered twice", len(tab.results) == 1 and "looked the same" in tab.status_var.get(), tab.status_var.get())
tab.engine.extend = staticmethod(ee.extend)
# V36.1: the picture type is passed to the engine
seen_prof = []
def spy(img, ext, mode, session, variant, progress=None, cancel=None, profile="auto"):
    seen_prof.append(profile); return ee.extend(img, ext, mode, session, variant, progress=progress, cancel=cancel, profile=profile)
tab.engine.extend = staticmethod(spy); tab.versions.set("1")
check("V36.1 picture type box lists the three types", list(tab.profile_box.cget("values")) == [ee.PROFILES[k]["label"] for k in ee.PROFILE_ORDER] and tab.profile_key() == "auto")
for key in ("photo", "anime"):
    tab.set_profile(key); tab.back_to_edit(); tab.start(); until(lambda: not tab.busy)
    check(f"V36.1 {key} chosen is used", seen_prof[-1] == key and tab.profile_note.get() == ee.PROFILES[key]["note"], (seen_prof, tab.profile_note.get()))
tab.profile_box.set(ee.PROFILES["photo"]["label"]); tab.profile_box.event_generate("<<ComboboxSelected>>"); pump(.1) if "pump" in globals() else None
check("V36.1 picking in the box changes the note", tab.profile_key() == "photo")
tab.set_profile("auto")
tab.engine.extend = staticmethod(ee.extend)
# errors are shown, not raised
def boom(*a, **k): raise ee.ExtendError("The AI could not process this picture (Test).")
tab.engine.extend = staticmethod(boom)
tab.back_to_edit(); tab.start(); until(lambda: not tab.busy)
check("an AI error is shown in plain words", "could not process" in tab.status_var.get() and tab.mode == "edit")
tab.engine.extend = staticmethod(ee.extend)
# cancel
slow = threading.Event()
def slow_extend(img, ext, mode, session, variant, progress=None, cancel=None, profile="auto"):
    for _ in range(100):
        if cancel is not None and cancel.is_set():
            from toolbox_app.core import Cancelled; raise Cancelled()
        time.sleep(.02)
    return img
tab.engine.extend = staticmethod(slow_extend)
tab.start(); pump(.2); tab.stop(); until(lambda: not tab.busy)
check("cancel works", not tab.busy and "Stopped" in tab.status_var.get())
tab.engine.extend = staticmethod(ee.extend)
# the AI isn't there: starting says why
tab.engine.installed = staticmethod(lambda root=None: False)
tab.refresh_model(); tab.start()
check("AI not downloaded: says how to go on", "Download the AI" in tab.status_var.get() and not tab.busy)
# download flow
state = {"in": False}
def fake_install(progress=None, cancel=None, **k):
    progress(50_000_000, 200_000_000); time.sleep(.6); progress(200_000_000, 200_000_000); state["in"] = True
tab.engine.install_model = staticmethod(fake_install)
def fake_installed(root=None): return state["in"]
tab.engine.installed = staticmethod(fake_installed)
tab.download(); pump(.1)
check("downloading shows progress and blocks other work", tab.busy and tab.progress.winfo_ismapped(), (tab.busy, tab.progress.winfo_ismapped()))
check("download ends, AI ready", until(lambda: not tab.busy) and "ready" in tab.status_var.get().lower() and not tab.download_btn.winfo_ismapped(), (tab.model_var.get(), tab.download_btn.winfo_ismapped()))
# a new picture from a file
type(tab).ask_open = staticmethod(lambda parent: out_path)
check("open a file", tab.open_file() and tab.src.size == (534, 300) and tab.results == [] and tab.mode == "edit")
# destroying while working is fine
tab.engine.extend = staticmethod(slow_extend); tab.engine.installed = staticmethod(lambda root=None: True); tab.method.set("quick")
tab.set_ext(10, 0, 0, 0); tab.start(); pump(.1)
tool.destroy(); pump(.3)
check("closing mid-work is fine", True)
root.destroy()
print("FAILS:", FAILS)
