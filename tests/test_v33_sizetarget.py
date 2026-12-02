import os, sys, tempfile, subprocess, shutil
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
from toolbox_app import sizetarget_engine as se, compress_engine as ce
fails = []
def check(c, m, extra=""):
    if not c: fails.append(m); print("FAIL", m, extra)
FF = shutil.which("ffmpeg")
d = Path(tempfile.mkdtemp())
def ff(*a): subprocess.run([FF, "-y", "-loglevel", "error", *a], check=True)
vid = d / "clip.mp4"
ff("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=20", "-f", "lavfi", "-i", "sine=frequency=440:duration=20",
   "-c:v", "libx264", "-b:v", "2500k", "-c:a", "aac", "-b:a", "128k", "-shortest", str(vid))
silent = d / "silent.mp4"
ff("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=6", "-c:v", "libx264", str(silent))
snd = d / "song.wav"; ff("-f", "lavfi", "-i", "sine=frequency=330:duration=60", str(snd))
gif = d / "anim.gif"; ff("-f", "lavfi", "-i", "testsrc2=size=480x270:rate=15:duration=6", str(gif))

# probe
i = se.probe(vid)
check(i["kind"] == "video" and abs(i["duration"] - 20) < .5 and i["width"] == 1280 and i["height"] == 720 and i["has_audio"] and abs(i["fps"] - 30) < .5, "probe video", i)
check(not se.probe(silent)["has_audio"], "silent video")
check(se.probe(snd)["kind"] == "audio" and not se.probe(snd)["has_video"], "probe sound")
check(se.probe(gif)["kind"] == "gif", "probe gif")
try: se.probe(d / "missing.mp4"); check(False, "missing")
except ce.CompressError: pass
(d / "junk.mp4").write_bytes(b"not a video at all")
try: se.probe(d / "junk.mp4"); check(False, "junk")
except ce.CompressError: pass

# pure maths
base = {"duration": 100.0, "width": 1920, "height": 1080, "fps": 30.0, "has_audio": True, "size": 500 * 2**20, "kind": "video"}
p = se.plan(base, 10)
check(p["feasible"] and p["video_kbps"] > 0 and p["height"] < 1080 and p["scaled"], "100 s of 1080p into 10 MB gets scaled down", p)
total = (p["video_kbps"] + p["audio_kbps"]) * 1000 / 8 * 100
check(total <= 10 * 2**20 * se.SAFETY + 1, "bitrate budget fits", (total, 10 * 2**20))
check(p["estimate"] <= 10 * 2**20, "estimate under the limit")
p50 = se.plan(base, 50); check(p50["video_kbps"] > p["video_kbps"] and p50["height"] >= p["height"], "bigger limit, better picture")
short = dict(base, duration=10.0); ps = se.plan(short, 25)
check(ps["height"] == 1080 and not ps["scaled"] and ps["quality"] in ("great", "good"), "short clip keeps its size", ps)
long_ = dict(base, duration=7200.0)
check(se.plan(long_, 10)["feasible"] is False, "two hours into 10 MB is refused")
pq = se.plan(dict(base, duration=600.0), 10, "quality")
check(pq["feasible"] and pq["cut"] and 1 <= pq["duration_out"] < 600 and pq["height"] == 1080, "quality mode cuts the end", pq)
check(((pq["video_kbps"] + pq["audio_kbps"]) * 1000 / 8 * pq["duration_out"]) <= 10 * 2**20 * se.SAFETY + 1, "quality mode still fits")
pq2 = se.plan(short, 50, "quality"); check(not pq2["cut"], "quality mode: nothing cut when it fits")
check(se.plan(dict(base, has_audio=False), 10)["audio_kbps"] == 0, "no audio, no audio bitrate")
a = se.plan({"duration": 600.0, "width": 0, "height": 0, "fps": 0, "has_audio": True, "size": 90 * 2**20, "kind": "audio"}, 10)
check(a["kind"] == "audio" and a["feasible"] and 32 <= a["audio_kbps"] <= 256, "audio plan", a)
a2 = se.plan({"duration": 7200.0, "width": 0, "height": 0, "fps": 0, "has_audio": True, "size": 900 * 2**20, "kind": "audio"}, 10)
check(not a2["feasible"], "audio too long refused")
a3 = se.plan({"duration": 7200.0, "width": 0, "height": 0, "fps": 0, "has_audio": True, "size": 900 * 2**20, "kind": "audio"}, 10, "quality")
check(a3["feasible"] and a3["cut"], "audio quality mode cuts")
check("->" in se.describe(base, p) and "MB" in se.describe(base, p), "describe text")
check(se.describe(base, se.plan(long_, 10)) == se.plan(long_, 10)["note"], "describe shows the problem")

# real encodes
for mb in (1, 0.5):
    out = se.fit_video(vid, mb, where="folder", out_dir=d / f"o{mb}")
    check(out["status"] == "ok" and out["dst"].stat().st_size <= mb * 2**20, f"video fits {mb} MB", out)
    pr = se.probe(out["dst"]); check(abs(pr["duration"] - 20) < 1.0 and pr["has_audio"], "whole length kept, sound kept", pr)
    check(not list((d / f"o{mb}").glob("*.tbtmp*")), "no temp files left")
check(vid.exists() and vid.stat().st_size > 1 * 2**20, "original untouched")
res = se.fit(vid, 10)
check(res["status"] == "skipped" and "under" in res["note"], "already under the limit is left alone", res)
# quality mode cuts
q = se.fit_video(vid, 0.6, mode="quality", where="folder", out_dir=d / "q")
pq_ = se.probe(q["dst"])
check(q["status"] == "ok" and q["dst"].stat().st_size <= 0.6 * 2**20 and pq_["duration"] < 19 and pq_["height"] == 720, "quality mode cuts and keeps the size", (q, pq_))
# silent video
s2 = se.fit(silent, 0.1, where="folder", out_dir=d / "s")
check(s2["status"] == "ok" and not se.probe(s2["dst"])["has_audio"] and s2["dst"].stat().st_size <= .1 * 2**20, "silent video", s2)
# audio only from a video, and from a sound
au = se.fit(vid, 0.2, audio_only=True, where="folder", out_dir=d / "a")
check(au["status"] == "ok" and au["dst"].suffix == ".m4a" and au["dst"].stat().st_size <= .2 * 2**20 and not se.probe(au["dst"])["has_video"], "audio only", au)
check(abs(se.probe(au["dst"])["duration"] - 20) < 1, "audio length kept")
au2 = se.fit(snd, 0.3, where="folder", out_dir=d / "a")
check(au2["status"] == "ok" and au2["dst"].stat().st_size <= .3 * 2**20 and au2["dst"] != au["dst"], "sound file", au2)
try: se.fit(silent, 1, audio_only=True); check(False, "no audio in a silent video")
except ce.CompressError: pass
# gif
g = se.fit(gif, 0.05, where="folder", out_dir=d / "g")
check(g["status"] in ("ok", "failed"), "gif returns", g)
if g["status"] == "ok": check(g["dst"].suffix == ".gif" and g["dst"].stat().st_size <= .05 * 2**20, "gif fits", g)
gq = se.fit(gif, 0.05, mode="quality", where="folder", out_dir=d / "g2")
check(gq["status"] in ("ok", "failed"), "gif quality returns", gq)
if gq["status"] == "ok": check(gq["dst"].stat().st_size <= .05 * 2**20, "gif quality fits")
g0 = se.fit(gif, 50); check(g0["status"] == "skipped", "gif already small")
# too long
try: se.fit_video(vid, 0.001); check(False, "tiny target refused")
except ce.CompressError: pass
# next to original naming
n = se.fit(vid, 1); check(n["dst"].parent == d and n["dst"].name == "clip_1MB.mp4", "named next to the original", n["dst"])
n2 = se.fit(vid, 1); check(n2["dst"].name != n["dst"].name, "a second run doesn't overwrite")
# cancel
import threading
ev = threading.Event(); ev.set()
try: se.fit(vid, 0.4, cancel=ev); check(False, "cancel")
except ce.Cancelled: pass
check(not list(d.glob("*.tbtmp*")), "cancel leaves no temp")
# preview
b, a_, pp = se.preview(vid, 1, workdir=d / "prev")
check(b.exists() and a_.exists() and b.stat().st_size > 0 and a_.stat().st_size > 0, "preview pictures")
try: se.preview(snd, 1); check(False, "preview of sound")
except ce.CompressError: pass
print("FAILED" if fails else "OK sizetarget", len(fails)); sys.exit(1 if fails else 0)
