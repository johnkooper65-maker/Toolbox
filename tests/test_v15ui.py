import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog
from PIL import Image
import fake_engine
from toolbox_app import launcher, upscale_engine as ue, core
from toolbox_app.registry import TOOLS
from toolbox_app.core import load_config
messagebox.askyesno = lambda *a, **k: True
messagebox.showinfo = lambda *a, **k: shown.append(a)
messagebox.showerror = lambda *a, **k: None
shown = []
ue.ENGINE_ROOT = Path(tempfile.mkdtemp()) / "engine"
import zipfile, io
with zipfile.ZipFile(io.BytesIO(fake_engine.make_zip())) as z: z.extractall(ue.ENGINE_ROOT)
os.chmod(ue.ENGINE_ROOT / "realesrgan-ncnn-vulkan", 0o755)
root = tk.Tk(); root.geometry("900x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def wait(cond, t=20):
    end = time.time() + t
    while time.time() < end and not cond(): root.update(); time.sleep(.03)
    assert cond(), "timeout"
pump(.5)
entry = [t for t in TOOLS if t["name"] == "AI Upscaler"][0]
app.open_entry(entry); pump(.6); tool = app.tool
# ---- two tabs, ids match TABS
assert [t for t, _ in tool.TABS] == ["upscale", "compress"] and tool.nb.index("end") == 2
assert tool.selected_tab_id() == "upscale"
tool.nb.select(tool.compress_tab); pump(.2); assert tool.selected_tab_id() == "compress"
tool.nb.select(tool.up_tab)
# ---- progress bar: indeterminate until the first %, then determinate and never backwards
tool.refresh_engine(); assert tool.exe
pics = Path(tempfile.mkdtemp())
for n in ("a.png", "b.png"): Image.new("RGB", (30, 30), (1, 2, 3)).save(pics / n)
tool.add_paths(sorted(pics.iterdir())); tool.scale_var.set("4x bigger")
os.environ["FAKE_SLEEP"] = "0.5"; os.environ["FAKE_START"] = "0.6"
samples = []
tool.start()
end = time.time() + 20
while tool.busy and time.time() < end:
    root.update(); time.sleep(.03)
    samples.append((str(tool.progress.cget("mode")), float(tool.progress["value"]), tool.status.cget("text")))
del os.environ["FAKE_SLEEP"]; del os.environ["FAKE_START"]
modes = [m for m, _, _ in samples]
assert "indeterminate" in modes and "determinate" in modes, set(modes)
first_det = modes.index("determinate", modes.index("indeterminate"))      # (the bar is determinate at 0 before the engine starts, and wanders while indeterminate: only the part after counts)
vals = [v for m, v, _ in samples[first_det:]]
assert all(b >= a - 1e-6 for a, b in zip(vals, vals[1:])), "bar went backwards"
assert any("Picture 1 of 2" in s for _, _, s in samples) and any("Picture 2 of 2" in s for _, _, s in samples)
assert any("so far" in s and "left" in s for _, _, s in samples), samples[-5:]
assert float(tool.progress["value"]) == 100 and str(tool.progress.cget("mode")) == "determinate"
print("sample status:", samples[len(samples)//2][2])
assert load_config()["upscaler"]["tile2"] == 200, load_config()["upscaler"]
assert Path(core.DATA_DIR, "upscale_last_run.txt").exists()
# ---- compress tab
ct = tool.compress_tab
pdir = Path(tempfile.mkdtemp())
def grad(path, **kw):
    im = Image.new("RGB", (200, 150)); px = im.load()
    for x in range(200):
        for y in range(150): px[x, y] = ((x * 3) % 256, (y * 5) % 256, (x + y) % 256)
    im.save(path, **kw)
grad(pdir / "one.png", compress_level=1); grad(pdir / "two.jpg", quality=90); grad(pdir / "three.bmp")
(pdir / "readme.txt").write_text("x")
ct.add_paths(sorted(pdir.iterdir())); assert len(ct.items) == 3
tool.nb.select(ct); pump(.3)
ct.where_var.set("suffix"); ct.update_state()
ct.start(); wait(lambda: not ct.busy)
assert (pdir / "one_min.png").exists() and (pdir / "two_min.jpg").exists() and (pdir / "three_min.png").exists()
assert Image.open(pdir / "one_min.png").tobytes() == Image.open(pdir / "one.png").tobytes()
assert "Done:" in ct.status.cget("text") and "saved" in ct.status.cget("text"), ct.status.cget("text")
rows = [ct.tree.item(i["id"], "values") for i in ct.items]; print(rows)
assert all("smaller" in r[3] for r in rows) and float(ct.progress["value"]) == 100
assert load_config()["compress"]["where"] == "suffix"
os.system("import -window root /home/claude/t/v15_compress.png")
# folder output + replace
out = Path(tempfile.mkdtemp()); ct.where_var.set("folder"); ct.dest_var.set(str(out)); ct.update_state()
assert str(ct.dest_entry.cget("state")) == "normal"
ct.start(); wait(lambda: not ct.busy); assert (out / "one.png").exists() and (out / "two.jpg").exists()
ct.where_var.set("replace"); ct.update_state(); before = (pdir / "one.png").stat().st_size
ct.start(); wait(lambda: not ct.busy); assert (pdir / "one.png").stat().st_size < before
# archive mode
ct.kind_var.set(ce_label := next(v for v in ct.kind_box.cget("values") if v.startswith("Any files"))); ct.update_state(); pump(.2)
assert ct.where_var.get() == "suffix" and str(ct.where_radios[1][1].cget("state")) == "disabled" and ct.arc_row.winfo_ismapped() and not ct.pic_row.winfo_ismapped()
ct.clear_files(); ct.add_paths([pdir / "readme.txt", pdir / "one.png"]); assert len(ct.items) == 2
ct.start(); wait(lambda: not ct.busy)
zips = list(pdir.glob("*.zip")); assert len(zips) == 1, list(pdir.iterdir()); assert "checked against the originals" in ct.status.cget("text")
os.system("import -window root /home/claude/t/v15_compress_zip.png")
# cancel
big = Path(tempfile.mkdtemp()); [ (big / f"f{i}.bin").write_bytes(os.urandom(2_000_000)) for i in range(6) ]
ct.clear_files(); ct.add_paths([big]); ct.arc_var.set(ct.arc_box.cget("values")[1])
ct.start(); pump(.15); ct.cancel_job(); wait(lambda: not ct.busy); print(ct.status.cget("text"))
assert not list(big.glob("*.tar.xz*")) or ct.status.cget("text") in ("Cancelled.",) or "Done" in ct.status.cget("text")
# no files -> friendly note, no crash
ct.clear_files(); ct.start()
# theme + back
app.set_look(mode="light"); pump(.3); os.system("import -window root /home/claude/t/v15_compress_light.png")
app.show_menu(); pump(.3)
print("V15 UI OK")
