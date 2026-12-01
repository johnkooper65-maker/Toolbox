import os, sys, tempfile, threading, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import core, pagedl, jobs
core.DATA_DIR = Path(tempfile.mkdtemp())
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
notes = []
jobs.QUEUE = jobs.JobQueue(parallel=1, notifier=lambda t, b: notes.append((t, b)))
jobs.QUEUE.store_path = None
class FakeYDL:
    gate = threading.Event(); mode = "ok"
    def __init__(self, opts): self.opts = opts
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def extract_info(self, url, download=True):
        hooks = self.opts.get("progress_hooks") or []
        for h in hooks:
            h({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100})
        FakeYDL.gate.wait(5)
        if FakeYDL.mode == "fail": raise RuntimeError("ERROR: Unsupported URL")
        for h in hooks:
            h({"status": "downloading", "downloaded_bytes": 100, "total_bytes": 100}); h({"status": "finished"})
        return {"title": "Real Title"}
class FakeYT:
    YoutubeDL = FakeYDL
core.find_ffmpeg = lambda: "/usr/bin/ffmpeg"
dest = Path(tempfile.mkdtemp())
res = []
page = {"site": "YouTube", "url": "https://www.youtube.com/watch?v=abc", "title": "My video"}
j = pagedl.run_as_job(page, "mp4", lambda ok, m, f: res.append((ok, m, f)), tool="Tray download", ytdlp=FakeYT, dest=dest)
time.sleep(.5)
snap = jobs.QUEUE.snapshot()
check("the tray download is in the job list", len(snap) == 1 and snap[0].tool == "Tray download" and snap[0].title == "Download MP4: My video", [(x.tool, x.title) for x in snap])
check("it is active and shows progress", snap[0].status == "active" and snap[0].progress == 50.0 and "Downloading 50%" in snap[0].message, (snap[0].status, snap[0].progress, snap[0].message))
check("it counts as live (tray says Jobs: 1 running)", jobs.QUEUE.live_count() == 1)
# a second one waits its turn (parallel = 1)
res2 = []
j2 = pagedl.run_as_job({"site": "Vimeo", "url": "https://vimeo.com/1", "title": "Second"}, "mp3", lambda ok, m, f: res2.append((ok, m, f)), tool="Browser extension", ytdlp=FakeYT, dest=dest)
time.sleep(.3)
check("a second download waits in the queue", j2.status == "queued" and j.status == "active", (j.status, j2.status))
FakeYDL.gate.set(); time.sleep(1.2)
check("both finish: done with the saved folder", j.status == "done" and j2.status == "done" and j.result_path == str(dest) and "Saved to" in j.message, (j.status, j2.status, j.result_path, j.message))
check("the caller still hears how it went", res and res[0][0] is True and res[0][1] == "Real Title" and res2 and res2[0][0], (res, res2))
check("the queue itself sends no second notification", notes == [], notes)
check("progress is 100 when done", j.progress == 100.0)
# failure
FakeYDL.gate.set(); FakeYDL.mode = "fail"
res3 = []
j3 = pagedl.run_as_job(page, "mp4", lambda ok, m, f: res3.append((ok, m)), tool="Tray download", ytdlp=FakeYT, dest=dest)
time.sleep(1)
check("a failed download shows as failed with the reason", j3.status == "failed" and j3.error and res3 and res3[0][0] is False, (j3.status, j3.error))
check("the failure is not announced twice", notes == [], notes)
r = jobs.QUEUE.retry(j3)
check("Retry works and stays quiet", r is not None and r.quiet, r)
time.sleep(.8)
# cancel while active
FakeYDL.gate.clear(); FakeYDL.mode = "ok"
res4 = []
j4 = pagedl.run_as_job(page, "mp4", lambda ok, m, f: res4.append((ok, m)), tool="Tray download", ytdlp=FakeYT, dest=dest)
time.sleep(.4)
check("cancelling an active tray download", jobs.QUEUE.cancel_job(j4) and j4.cancel.is_set())
FakeYDL.gate.set(); time.sleep(1)
check("it ends as cancelled", j4.status == "cancelled", (j4.status, j4.message))
# queued cancel
FakeYDL.gate.clear()
a = pagedl.run_as_job(page, "mp4", lambda *x: None, tool="Tray download", ytdlp=FakeYT, dest=dest)
b = pagedl.run_as_job(page, "mp3", lambda *x: None, tool="Tray download", ytdlp=FakeYT, dest=dest)
time.sleep(.3)
check("a waiting one can be cancelled in the list", jobs.QUEUE.cancel_job(b) and b.status == "cancelled")
FakeYDL.gate.set(); time.sleep(.8)
# adult site is private (not saved to disk)
FakeYDL.gate.set()
p = pagedl.run_as_job({"site": "Pornhub", "url": "https://pornhub.com/view_video.php?viewkey=1", "title": "x"}, "mp4", lambda *x: None, tool="Tray download", ytdlp=FakeYT, dest=dest)
check("an 18+ site's download is private", p.private is True)
check("a normal one is not", j.private is False)
# the report helper does nothing outside a job
jobs.report(10, "x")
check("report() outside a job is harmless", True)
print("\nFAILS:", fails if fails else "none"); sys.exit(1 if fails else 0)
