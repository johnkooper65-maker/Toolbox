"""33.0: Lossless compress > Fit under a size limit (Discord) kind."""
import os, sys, tempfile, time, subprocess, shutil
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from pathlib import Path
from toolbox_app.tools.compress_tab import CompressTab, KINDS
from toolbox_app import sizetarget_engine as st
from toolbox_app.core import load_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("1000x900+0+0")
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
def pump_until(f, t=40):
    e = time.time() + t
    while time.time() < e and not f(): root.update(); time.sleep(.02)
    return f()
d = Path(tempfile.mkdtemp())
def ff(*a): subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *a], check=True)
v1 = d / "one.mp4"; ff("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=12", "-f", "lavfi", "-i", "sine=duration=12", "-c:v", "libx264", "-b:v", "2500k", "-c:a", "aac", "-shortest", str(v1))
v2 = d / "two.mp4"; ff("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=8", "-c:v", "libx264", "-b:v", "1500k", str(v2))
tiny = d / "tiny.mp4"; ff("-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10:duration=2", "-c:v", "libx264", "-b:v", "50k", str(tiny))
png = d / "pic.png"; ff("-f", "lavfi", "-i", "testsrc2=size=64x64:duration=1", "-frames:v", "1", str(png))
tab = CompressTab(root); tab.pack(fill="both", expand=True); pump(.3)
check("the kind exists", any(k == "target" for k, _ in KINDS))
tab.kind_var.set(next(t for k, t in KINDS if k == "target")); tab.update_state(); pump(.2)
check("target row shown, others hidden", tab.tgt_row.winfo_ismapped() and not tab.pic_row.winfo_ismapped() and not tab.arc_row.winfo_ismapped() and tab.tgt_info.winfo_ismapped())
check("replace is not offered", dict(tab.where_radios)["replace"].cget("state") == "disabled")
tab.add_paths([v1, v2, tiny, png, d]); pump(.2)
check("only videos, gifs and sounds are added (no picture, no folder)", sorted(i["path"].name for i in tab.items) == ["one.mp4", "tiny.mp4", "two.mp4"], [i["path"].name for i in tab.items])
check("default size is 10", tab.target_mb() == 10)
tab.mb_var.set("abc"); check("a bad size is refused", tab.target_mb() is None)
tab.mb_var.set("0.01"); check("too small refused", tab.target_mb() is None)
tab.mb_var.set("2.5"); check("a custom size works", tab.target_mb() == 2.5)
# plan text for the selected file
tab.tree.selection_set(next(i["id"] for i in tab.items if i["path"].name == "one.mp4")); pump(.1)
tab.mb_var.set("1"); tab.plan_selected()
check("the plan is shown", pump_until(lambda: "->" in tab.plan_label.cget("text"), 15), tab.plan_label.cget("text"))
check("it names the picture size and quality", "kbps" in tab.plan_label.cget("text") and "Quality" in tab.plan_label.cget("text"))
tab.tree.selection_set(next(i["id"] for i in tab.items if i["path"].name == "tiny.mp4")); pump(.1); tab.plan_selected()
check("a file under the limit says so", pump_until(lambda: "left as it is" in tab.plan_label.cget("text"), 15), tab.plan_label.cget("text"))
# preview
tab.tree.selection_set(next(i["id"] for i in tab.items if i["path"].name == "one.mp4")); pump(.1)
check("preview starts", tab.start_preview() is True)
check("preview pictures appear", pump_until(lambda: len(tab._photos) == 2, 30), tab.before_img.cget("text"))
check("the temp folder is cleaned", tab._preview_dir is None)
# run
out = d / "out"
tab.where_var.set("folder"); tab.dest_var.set(str(out)); tab.mb_var.set("0.4"); tab.update_state()
tab.mode_var.set(next(t for k, t in st.MODES if k == "length"))
import tkinter.messagebox as mb
mb.showinfo = lambda *a, **k: None
tab.start()
check("busy", tab.busy)
check("finishes", pump_until(lambda: not tab.busy, 90))
check("results fit and are named", sorted(p.name for p in out.glob("*")) == ["one_0.4MB.mp4", "two_0.4MB.mp4"] and all(p.stat().st_size <= 0.4 * 2**20 for p in out.glob("*")), [(p.name, p.stat().st_size) for p in out.glob("*")])
rows = {tab.tree.item(i, "values")[0]: tab.tree.item(i, "values") for i in tab.tree.get_children()}
check("the table says Fits / Left alone", rows["one.mp4"][3].startswith("Fits") and rows["tiny.mp4"][3].startswith("Left alone"), rows)
check("originals untouched", v1.stat().st_size > 500000 and v2.exists())
check("settings saved", load_config()["compress"]["target_mb"] == 0.4 and load_config()["compress"]["kind"] == "target")
# audio only
tab.clear_files(); tab.add_paths([v1]); tab.audio_var.set(True); tab.mb_var.set("0.15"); tab.start()
check("audio only finishes", pump_until(lambda: not tab.busy, 60))
check("an m4a was made", any(p.suffix == ".m4a" and p.stat().st_size <= 0.15 * 2**20 for p in out.glob("*")), [p.name for p in out.glob("*")])
# bad size blocks start
tab.audio_var.set(False); tab.mb_var.set("zz"); n = len(list(out.glob("*"))); tab.start()
check("a bad size doesn't start", not tab.busy and len(list(out.glob("*"))) == n)
# the other kinds still work
tab.kind_var.set(next(t for k, t in KINDS if k == "pictures")); tab.update_state(); pump(.2)
check("switching back shows the picture row", tab.pic_row.winfo_ismapped() and not tab.tgt_row.winfo_ismapped() and not tab.tgt_info.winfo_ismapped())
check("replace is back for pictures", dict(tab.where_radios)["replace"].cget("state") == "normal")
tab.kind_var.set(next(t for k, t in KINDS if k == "archive")); tab.update_state(); pump(.2)
check("archive row shown", tab.arc_row.winfo_ismapped() and not tab.pic_row.winfo_ismapped())
root.destroy(); print("FAILS:", fails); sys.exit(1 if fails else 0)
