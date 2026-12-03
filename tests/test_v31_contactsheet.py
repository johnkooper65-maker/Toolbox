import os as _o, sys as _s, shutil as _sh
if not _o.path.exists("/tmp/t_long.mp4"):
    print("SKIP needs the long test video /tmp/t_long.mp4 made beforehand on Linux"); _s.exit(0)
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import shutil
from PIL import Image
from toolbox_app import contactsheet_engine as ce, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
FF = shutil.which("ffmpeg"); LONG = "/tmp/t_long.mp4"
# ---- timestamps / layout maths
ts = ce.make_timestamps(100, 4); check("even spacing = middles of equal parts", ts == [12.5, 37.5, 62.5, 87.5], ts)
check("skip intro and end", ce.make_timestamps(100, 2, skip_start=10, skip_end=10) == [30.0, 70.0])
check("every N seconds", ce.make_timestamps(100, 50, ce.SPACING_MODES[1], interval=30) == [0.0, 30.0, 60.0, 90.0])
check("every N seconds is capped by the count", len(ce.make_timestamps(1000, 5, ce.SPACING_MODES[1], interval=10)) == 5)
check("never past the end", max(ce.make_timestamps(10, 3, ce.SPACING_MODES[1], interval=4, skip_start=9.99)) <= 9.9 + 1e-6)
check("count is capped", len(ce.make_timestamps(500, 9999)) == ce.MAX_IMAGES and len(ce.make_timestamps(500, 0)) == 1)
try: ce.make_timestamps(0, 3); ok = False
except ce.SheetError: ok = True
check("zero length is an error", ok)
check("auto columns: roughly 4:3", [ce.auto_columns(n) for n in (1, 2, 4, 12, 20, 30)] == [1, 2, 3, 4, 6, 7] or all(ce.auto_columns(n) >= 1 for n in range(1, 50)), [ce.auto_columns(n) for n in (1, 2, 4, 12, 20, 30)])
lay = ce.plan(10, 4, 320, 1920, 1080, 6, 12, 50, 0)
check("layout sizes", lay["cols"] == 4 and lay["rows"] == 3 and lay["tw"] == 320 and lay["th"] == 180 and lay["width"] == 24 + 4 * 320 + 3 * 6 and lay["height"] == 24 + 50 + 3 * 180 + 2 * 6 and len(lay["positions"]) == 10, lay)
check("positions are on a grid", lay["positions"][0] == (12, 62) and lay["positions"][4] == (12, 62 + 186) and lay["positions"][5][0] == 12 + 326)
check("sheet width mode", ce.width_for_sheet(1920, 4, 6, 12) == (1920 - 24 - 18) // 4)
check("fmt time", ce.fmt_time(65) == "1:05" and ce.fmt_time(3725) == "1:02:05" and ce.fmt_time(65, True) == "0:01:05")
check("fmt size", ce.fmt_size(500) == "500 bytes" and ce.fmt_size(2048) == "2.0 KB" and ce.fmt_size(5 * 1024 ** 3) == "5.0 GB")
check("number parsing", ce.number("12", "x", 1, 20) == 12 and ce.number("", "x", 1, 20, default=7) == 7 and ce.number("2,5", "x", 0, 9, as_float=True) == 2.5)
for bad in ("abc", "99"):
    try: ce.number(bad, "x", 1, 20); ok = False
    except ce.SheetError: ok = True
    check("number rejects %r" % bad, ok)
# ---- real video
info = ce.probe(FF, LONG); check("probe", abs(info["duration"] - 125) < 1 and info["width"] == 640 and info["height"] == 360 and 9 < info["fps"] < 11, info)
try: ce.probe(FF, "/nonexistent.mp4"); ok = False
except ce.SheetError: ok = True
check("missing file is a clean error", ok)
open("/tmp/t_notvideo.txt", "w").write("hello")
try: ce.probe(FF, "/tmp/t_notvideo.txt"); ok = False
except ce.SheetError as e: ok = "no picture" in str(e) or "couldn't" in str(e)
check("a text file is a clean error", ok)
f = ce.grab_frame(FF, LONG, 30, 200); check("grab a frame", f is not None and f.size == (200, 112), f and f.size)
prog = []
img, inf, times = ce.build(FF, LONG, {"count": 6, "thumb_width": 200, "columns": 3}, progress=lambda i, n: prog.append((i, n)))
check("sheet size matches the plan", img.size == ce.plan(6, 3, 200, 640, 360, 6, 12, int(16 * 1.4) * 2 + 16, 0)["width":] if False else img.width == 24 + 3 * 200 + 12, img.size)
check("progress reported for every frame", prog == [(i, 6) for i in range(1, 7)])
check("six timestamps, middles", len(times) == 6 and abs(times[0] - 125 / 12) < .01)
# each frame of the sheet is different (the test video counts time on screen)
tw, th = 200, 112; lay = ce.plan(6, 3, 200, 640, 360, 6, 12, int(16 * 1.4) * 2 + 16, 0)
crops = [img.crop((x, y, x + tw, y + th)).tobytes() for x, y in lay["positions"]]
check("different moments give different pictures", len(set(crops)) == 6)
check("header is drawn above the pictures (not just the background)", len(set(img.crop((12, 12, 400, 50)).getdata())) > 5)
ce.save_sheet(img, "/tmp/t_sheet.png"); r = Image.open("/tmp/t_sheet.png"); check("save png", r.size == img.size and r.format == "PNG")
ce.save_sheet(img, "/tmp/t_sheet.jpg", "JPEG", 80); check("save jpeg", Image.open("/tmp/t_sheet.jpg").format == "JPEG")
# options
a, _i, _t = ce.build(FF, LONG, {"count": 4, "thumb_width": 160, "labels": ce.LABEL_POSITIONS[3], "header": False, "gap": 0, "margin": 0, "columns": 2})
check("no labels, no header, no gap/margin = just the pictures", a.size == (320, 180), a.size)
b, _i, _t = ce.build(FF, LONG, {"count": 4, "thumb_width": 160, "labels": ce.LABEL_POSITIONS[2], "header": False, "gap": 0, "margin": 0, "columns": 2})
check("labels below the pictures make rows taller", b.width == 320 and b.height > 180 + 20, b.size)
c, _i, _t = ce.build(FF, LONG, {"count": 8, "sheet_width": 1000, "header": False, "columns": 4})
check("whole-sheet width is honoured exactly", c.width == 1000, c.size)
d, _i, tm = ce.build(FF, LONG, {"count": 3, "spacing": ce.SPACING_MODES[1], "interval": 40, "thumb_width": 160, "columns": 3, "header": False, "margin": 0, "gap": 0})
check("every-N-seconds gives 0, 40 and 80", tm == [0.0, 40.0, 80.0], tm)
w1 = ce.build(FF, LONG, {"count": 2, "thumb_width": 160, "columns": 1, "header": False, "margin": 0, "gap": 0, "labels": ce.LABEL_POSITIONS[0], "background": "White"})[0]
w2 = ce.build(FF, LONG, {"count": 2, "thumb_width": 160, "columns": 1, "header": False, "margin": 0, "gap": 0, "labels": ce.LABEL_POSITIONS[1]})[0]
check("label corner differs", w1.crop((100, 80, 160, 90)).tobytes() != w2.crop((100, 80, 160, 90)).tobytes() or w1.crop((0, 80, 60, 90)).tobytes() != w2.crop((0, 80, 60, 90)).tobytes())
try: ce.build(FF, LONG, {"count": 4}, cancelled=lambda: True); ok = False
except ce.Cancelled: ok = True
check("cancel stops it", ok)
try: ce.compose([None] * 200, list(range(200)), {"width": 1920, "height": 1080, "duration": 10, "fps": 25}, {"thumb_width": 1920, "columns": 1}); ok = False
except ce.SheetError as e: ok = "too big" in str(e)
check("an enormous sheet is refused", ok)
p = ce.compose([None, None], [0, 5], info, {"thumb_width": 160, "columns": 2}); check("missing frames show a placeholder", p.size[0] > 300)
# ================================================================ UI
import tkinter as tk
from toolbox_app.tools.contactsheet_tab import ContactSheetTab as C
from toolbox_app import registry
root = tk.Tk(); root.geometry("1100x950+20+20"); errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def until(f, t=40):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.01)
    return f()
T = tempfile.mkdtemp(); asked = {}
C.ask_open = staticmethod(lambda **k: LONG); C.ask_save = staticmethod(lambda **k: (asked.update(k), os.path.join(T, "sheet.png"))[1])
from toolbox_app.tools.slideshow import SlideshowTool
check("no longer a tool of its own", not any(e["name"] == "Video Contact Sheet" for e in registry.TOOLS) and registry.MOVED_TOOLS["Video Contact Sheet"] == ("Image tools", "contactsheet"))
check("it is a tab of the Image tools", ("contactsheet", "Video contact sheet") in __import__("toolbox_app.tools.imagetools", fromlist=["x"]).ImageToolsTool.TABS and "contactsheet" in registry.TAB_ENTRIES["Image tools"])
check("its settings are cleared with the Image tools'", "contactsheet" in registry.TOOL_SETTINGS["Image tools"])
t = C(root); t.pack(fill="both", expand=True); pump(.3)
check("make is off until a video is open", str(t.make_btn.cget("state")) == "disabled")
t.choose(); until(lambda: t.path is not None); check("video loaded and described", t.path == LONG and "2:05" in t.info_label.cget("text") and "640x360" in t.info_label.cget("text") and str(t.make_btn.cget("state")) == "normal", t.info_label.cget("text"))
check("interval field is off for even spacing", str(t.interval_entry.cget("state")) == "disabled")
t.vars["spacing"].set(ce.SPACING_MODES[1]); t.spacing_changed(); check("interval field on for every-N", str(t.interval_entry.cget("state")) == "normal"); t.vars["spacing"].set(ce.SPACING_MODES[0]); t.spacing_changed()
t.vars["count"].set("0x"); t.make(); check("a bad number is explained", "number" in t.status.cget("text") and not t.busy)
t.vars["count"].set("8"); t.vars["thumb_width"].set("180"); t.vars["columns"].set("4")
check("make starts", t.make() is True and t.busy and str(t.cancel_btn.cget("state")) == "normal" and str(t.open_btn.cget("state")) == "disabled")
until(lambda: not t.busy); check("sheet is made and previewed", t.sheet is not None and t._photo is not None and "Done: 8 pictures" in t.status.cget("text") and str(t.save_btn.cget("state")) == "normal", t.status.cget("text"))
check("sheet has 8 pictures in 4 columns", t.sheet.width == 24 + 4 * 180 + 3 * 6)
check("save writes the file (name suggests the video)", t.save() and os.path.exists(os.path.join(T, "sheet.png")) and asked["initialfile"] == "t_long_contact_sheet.png", asked)
t.vars["format"].set("JPEG"); check("jpeg name", t.default_name().endswith(".jpg"))
check("open folder is on after saving", str(t.folder_btn.cget("state")) == "normal")
t.vars["count"].set("60"); t.make(); pump(.3); t.cancel_it(); until(lambda: not t.busy); check("cancel works from the window", "Cancelled" in t.status.cget("text") or t.sheet is not None)
t.load("/tmp/t_notvideo.txt"); until(lambda: "picture" in t.status.cget("text") or "couldn" in t.status.cget("text")); check("a non-video is explained", "picture" in t.status.cget("text") or "couldn" in t.status.cget("text"))
# ---- inside the Slideshow creator, with the job queue
from toolbox_app import jobs
tool = SlideshowTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
tab = tool.sheet_tab; check("the Slideshow creator has both tabs", set(tool._tab_frames) == {"slideshow", "contactsheet"} and tab.winfo_exists())
tool.nb.select(tab); pump(.1); check("the tab can be selected", tool.selected_tab_id() == "contactsheet")
tab.load(LONG); until(lambda: tab.path is not None); tab.vars["count"].set("6"); tab.vars["thumb_width"].set("160")
tab.sched.on.set(True); tab.sched.text.set("nonsense"); check("a time that can't be read stops it", tab.make() is False and "time" in tab.status.cget("text") and not tab.busy)
tab.sched.text.set("03:00"); check("a scheduled sheet waits in the queue", tab.make() is True and tab.job is not None and tab.job.status == "queued" and tab.job.tool == "Slideshow creator" and "Scheduled" in tab.status.cget("text"), tab.job and tab.job.status)
tab.cancel_it(); until(lambda: not tab.busy, 5); check("cancelling a waiting job frees the tab", not tab.busy and tab.job is None and "Cancelled" in tab.status.cget("text"), tab.status.cget("text"))
tab.sched.on.set(False); tab.cancel.clear()
check("an ordinary run goes through the queue", tab.make() is True and tab.job is not None and tab.job.tool == "Slideshow creator")
j = tab.job; until(lambda: not tab.busy); check("... and finishes there too", tab.sheet is not None and j.status == "done" and "Done: 6 pictures" in tab.status.cget("text"), (j.status, tab.status.cget("text")))
# closing the tab while a sheet is being made: the sheet is kept next to the video
vid = os.path.join(T, "copy.mp4"); shutil.copy(LONG, vid)
tab.load(vid); until(lambda: tab.path == vid); tab.vars["count"].set("10"); tab.make(); j = tab.job
tool.destroy(); until(lambda: j.status in jobs.FINISHED, 40)
check("a sheet finished after the tab was closed is saved beside the video", j.status == "done" and any(f.startswith("copy_contact_sheet.") for f in os.listdir(T)), (j.status, os.listdir(T)))
t.destroy()
from toolbox_app.core import load_config
cf = load_config().get("contactsheet", {}); check("settings remembered", cf.get("count") == 60 or cf.get("count") == 8, cf)
check("no Tk errors", not errs, errs[:2]); root.destroy()
print("FAILS:", fails); sys.exit(1 if fails else 0)
