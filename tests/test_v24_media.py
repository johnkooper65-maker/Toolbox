"""v24: the lossless compressor handles GIFs and MP4s (they stay GIFs / MP4s, never go into a ZIP)."""
import os, sys, tempfile, subprocess, threading, time, io
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from PIL import Image, ImageDraw, ImageSequence
from toolbox_app import compress_engine as ce
from toolbox_app.core import Cancelled, find_ffmpeg
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {extra}"))
    if not c: fails.append(n)
d = Path(tempfile.mkdtemp())
FF = find_ffmpeg()
check("ffmpeg is available", bool(FF))
def ff(*a): subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", *a], check=True)

# ---------------------------------------------------------------- GIF
def make_gif(path, n=24, size=(200, 150), alpha=False):
    frames = []
    for i in range(n):
        im = Image.new("RGBA" if alpha else "RGB", size, (0, 0, 0, 0) if alpha else (30, 60, 90))
        dr = ImageDraw.Draw(im)
        dr.rectangle([i * 5, 20, i * 5 + 30, 50], fill=(250, 200, 20) + ((255,) if alpha else ()))
        dr.ellipse([100, 70, 140, 110], fill=(200, 30, 30) + ((255,) if alpha else ()))
        for k in range(0, size[0], 8):                          # a gradient-ish background that costs bytes
            dr.line([k, 0, k, size[1]], fill=(30 + k % 60, 60, 90 + k % 50) + ((255,) if alpha else ()))
        frames.append(im)
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=[60] * (n - 2) + [300, 300], loop=0,
                   optimize=False, disposal=2 if alpha else 0)
g = d / "a.gif"; make_gif(g)
def timeline(p):
    return ce._gif_timeline(Path(p))
r = ce.compress_gif(g, where="folder", out_dir=d / "o")
check("a GIF gets smaller", r["status"] == "ok" and r["after"] < r["before"], r)
check("...and is a GIF (not a ZIP)", r["dst"].suffix == ".gif" and r["dst"].read_bytes()[:3] == b"GIF")
check("every frame and its timing is identical", timeline(r["dst"]) == timeline(g))
check("loop setting kept", Image.open(r["dst"]).info.get("loop") == 0)
print("   gif", r["before"], "->", r["after"])
ga = d / "alpha.gif"; make_gif(ga, alpha=True)
r2 = ce.compress_gif(ga, where="suffix")
check("a transparent GIF: either smaller and identical, or left alone", r2["status"] == "nogain" or (r2["status"] == "ok" and timeline(r2["dst"]) == timeline(ga)), r2)
check("suffix naming", r2["dst"] is None or r2["dst"].name == "alpha_min.gif")
# nothing smaller -> nothing written
before = sorted(p.name for p in d.iterdir())
r3 = ce.compress_gif(r["dst"], where="suffix")
check("an already tight GIF is left alone, nothing written", r3["status"] == "nogain" and sorted(p.name for p in d.iterdir()) == before, r3)
# the safety net: a candidate that changes a frame is thrown away
orig = ce._gif_encode
def bad(frames, durations, *a, **k):          # a candidate that loses a frame
    return orig(frames[:3] + frames[4:], durations[:3] + durations[4:], *a, **k)
ce._gif_encode = bad
r4 = ce.compress_gif(g, where="suffix")
ce._gif_encode = orig
check("a version that loses a frame is refused", r4["status"] == "nogain" and "changed a frame" in r4["note"] and not (d / "a_min.gif").exists(), r4)
# replace
gr = d / "rep.gif"; gr.write_bytes(g.read_bytes())
r5 = ce.compress_gif(gr, where="replace")
check("replace overwrites the original with the smaller GIF", r5["status"] == "ok" and r5["dst"] == gr and gr.stat().st_size == r5["after"] and timeline(gr) == timeline(g))
check("no temp files left", not [p for p in d.rglob("*") if "tbtmp" in p.name])
# not a gif
bad_gif = d / "no.gif"; bad_gif.write_bytes(b"not a gif")
try: ce.compress_gif(bad_gif); check("a broken GIF gives a message", False)
except ce.CompressError as e: check("a broken GIF gives a message", "GIF" in str(e))
# a still (1 frame) GIF
one = d / "one.gif"; Image.new("RGB", (50, 50), (1, 2, 3)).save(one, optimize=False); r6 = ce.compress_gif(one)
check("a one-frame GIF is handled", r6["status"] in ("ok", "nogain"))

# ---------------------------------------------------------------- MP4
src = d / "t.mp4"
ff("-f", "lavfi", "-i", "testsrc=duration=3:size=320x240:rate=25", "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
   "-c:v", "libx264", "-crf", "28", "-c:a", "aac", "-metadata", "comment=" + "x" * 6000, "-metadata", "title=hello", str(src))
rm = ce.compress_video(src, where="folder", out_dir=d / "v1", keep_meta=False)
check("an MP4 with metadata gets smaller, losslessly", rm["status"] == "ok" and rm["after"] < rm["before"] and rm["lossless"], rm)
check("...it is an MP4, not a ZIP", rm["dst"].suffix == ".mp4" and rm["dst"].read_bytes()[4:8] == b"ftyp")
check("the video and sound streams are bit for bit the same", ce._stream_hashes(rm["dst"]) == ce._stream_hashes(src))
check("the metadata is gone", b"xxxxxxxxxx" not in rm["dst"].read_bytes())
print("   mp4", rm["before"], "->", rm["after"])
rk = ce.compress_video(src, where="suffix", keep_meta=True)
check("keeping the metadata: nothing to gain, left alone", rk["status"] == "nogain" and not (d / "t_min.mp4").exists(), rk)
# the safety net on streams
orig_h = ce._stream_hashes
calls = []
ce._stream_hashes = lambda p, cancel=None: (calls.append(1) or [f"{len(calls)}"])
rs = ce.compress_video(src, where="suffix", keep_meta=False)
ce._stream_hashes = orig_h
check("a copy whose streams differ is refused", rs["status"] == "nogain" and "changed the streams" in rs["note"] and not (d / "t_min.mp4").exists(), rs)
# re-encode: a fat source shrinks a lot, is flagged as not lossless
fat = d / "fat.mp4"
ff("-f", "lavfi", "-i", "testsrc2=duration=2:size=320x240:rate=25", "-c:v", "libx264", "-crf", "8", "-preset", "veryfast", str(fat))
rl = ce.compress_video(fat, where="suffix", keep_meta=True)
check("lossless mode leaves a fat but tight stream alone (can't shrink without changing it)", rl["status"] == "nogain", rl)
re_ = ce.compress_video(fat, where="suffix", reencode=True, effort="quick")
check("re-encode: much smaller and flagged as not bit-exact", re_["status"] == "ok" and re_["after"] < re_["before"] * 0.8 and re_["lossless"] is False and "not bit-exact" in re_["note"], re_)
check("...it still plays: same length", abs(ce.video_duration(re_["dst"]) - ce.video_duration(fat)) < 0.3)
# cancel
ev = threading.Event(); ev.set()
try: ce.compress_video(fat, reencode=True, cancel=ev); check("cancel stops it", False)
except Cancelled: check("cancel stops it", True)
check("cancel leaves no temp files", not [p for p in d.rglob("*") if "tbtmp" in p.name])
# progress is reported
prog = []; ce.compress_video(fat, where="folder", out_dir=d / "pv", reencode=True, effort="quick", progress=prog.append)
check("progress goes up to the end", prog and max(prog) > 0.9 and prog == sorted(prog), prog[:5])
# dispatch + listing
check("compress_media sends GIFs and MP4s to the right place", ce.compress_media(g, where="folder", out_dir=d / "o2")["dst"].suffix == ".gif")
try: ce.compress_media(d / "x.png"); check("other types refused", False)
except ce.CompressError: check("other types refused", True)
(d / "sub").mkdir(); (d / "sub" / "z.MP4").write_bytes(b"x")
check("list_media finds gif/mp4 (any case), skips temp files", [p.name for p in ce.list_media(d / "sub")] == ["z.MP4"] and ".gif" in ce.MEDIA_EXTS)

# ---------------------------------------------------------------- the tab
import tkinter as tk
from toolbox_app.tools.compress_tab import CompressTab, KINDS
root = tk.Tk(); root.geometry("900x800")
tab = CompressTab(root); tab.pack(fill="both", expand=True)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
check("the kind list has the new entry", any(k == "media" for k, _ in KINDS))
tab.kind_var.set(next(t for k, t in KINDS if k == "media")); tab.update_state(); pump(.2)
check("media mode: the re-encode box shows, the WebP box is gone", tab.reenc_chk.winfo_ismapped() and not tab.webp_chk.winfo_ismapped())
check("'replace' is allowed (same format)", str(tab.where_radios[1][1].cget("state")) == "normal")
work = Path(tempfile.mkdtemp()); (work / "x.gif").write_bytes(g.read_bytes()); (work / "y.mp4").write_bytes(src.read_bytes()); Image.new("RGB", (9, 9)).save(work / "p.png"); (work / "n.txt").write_text("hi")
tab.add_paths([work / "x.gif", work / "y.mp4", work / "p.png", work / "n.txt"])
check("only GIFs and MP4s are added", [i["path"].name for i in tab.items] == ["x.gif", "y.mp4"])
tab.meta_var.set(False); tab.where_var.set("suffix")
tab.start(); pump(12)
rows = {tab.tree.item(i, "values")[0]: tab.tree.item(i, "values") for i in tab.tree.get_children()}
check("the GIF row says smaller", "smaller" in rows["x.gif"][3], rows)
check("the MP4 row says smaller and 'bit for bit'", "smaller" in rows["y.mp4"][3] and "bit for bit" in rows["y.mp4"][3], rows["y.mp4"])
check("the files stayed GIF / MP4 next to the originals, no ZIP", (work / "x_min.gif").exists() and (work / "y_min.mp4").exists() and not list(work.glob("*.zip")) and not list(work.glob("*.xz")))
check("status line sums it up", "Done" in tab.status.cget("text") and "->" in tab.status.cget("text"), tab.status.cget("text"))
check("not busy afterwards", not tab.busy and str(tab.go_btn.cget("state")) == "normal")
tab.reenc_var.set(True); tab.save_settings()
from toolbox_app.core import load_config
check("the re-encode choice is remembered", load_config()["compress"]["reencode"] is True and load_config()["compress"]["kind"] == "media")
# back to pictures: the boxes switch back
tab.kind_var.set(next(t for k, t in KINDS if k == "pictures")); tab.update_state(); pump(.1)
check("pictures mode: WebP box back, re-encode box gone", tab.webp_chk.winfo_ismapped() and not tab.reenc_chk.winfo_ismapped())
tab.destroy(); root.destroy()
print("\nFAILED:", fails) if fails else print("\nALL OK")
sys.exit(1 if fails else 0)
