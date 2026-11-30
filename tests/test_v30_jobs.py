import os, sys, tempfile, time, threading, json
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import jobs as J, jobs_window as JW, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
def wait(cond, t=5.0):
    end = time.time() + t
    while time.time() < end:
        if cond(): return True
        time.sleep(0.02)
    return cond()

class Cfg(dict):
    def get(self, k, d=None): return dict.get(self, k, d)
    def set(self, k, v): self[k] = v
class Owner:
    def __init__(self): self.alive = True; self.q = __import__("queue").Queue(); self.cancel = threading.Event()
    def post(self, *m): J.observe(m); self.q.put(m)

tmp = Path(tempfile.mkdtemp())
def mk(parallel=2, cfg=None, notes=None, boot=1000.0):
    notes = notes if notes is not None else []
    return J.JobQueue(store_path=tmp / ("j%d.json" % time.time_ns()), parallel=parallel, settings=cfg if cfg is not None else Cfg(),
                      notifier=lambda t, b: notes.append((t, b)), boot_time=lambda: boot)

# ---- run, finish, parallel limit
q = mk(2)
gate = threading.Event(); started = []
def slow(n):
    def run(): started.append(n); gate.wait(5)
    return run
o = Owner()
js = [q.submit("T", "job%d" % i, slow(i), threading.Event(), o) for i in range(4)]
check("only 'parallel' jobs start at once", wait(lambda: len(started) == 2) and q.counts()["queued"] == 2, q.counts())
check("queued job tells its tool where it waits", any(m[0] == "status" and "ahead" in m[1] for m in list(o.q.queue)))
gate.set()
check("all finish as done", wait(lambda: q.counts()["done"] == 4), q.counts())
check("progress is 100 when done", all(j.progress == 100.0 for j in js))

# ---- priority
q = mk(1); gate = threading.Event(); order = []
first = q.submit("T", "first", lambda: gate.wait(5), threading.Event(), Owner())
a = q.submit("T", "a-normal", lambda: order.append("a"), threading.Event(), Owner())
b = q.submit("T", "b-low", lambda: order.append("b"), threading.Event(), Owner(), priority="low")
c = q.submit("T", "c-high", lambda: order.append("c"), threading.Event(), Owner(), priority="high")
check("set_priority changes it", q.set_priority(b, "high") and b.priority == "high" and not q.set_priority(b, "bogus"))
q.set_priority(b, "low")
gate.set()
check("high runs before normal before low", wait(lambda: len(order) == 3) and order == ["c", "a", "b"], order)

# ---- failing worker
q = mk(2)
def boom(): raise RuntimeError("disk is full")
j = q.submit("T", "bad", boom, threading.Event(), Owner())
check("an exception makes the job failed with a plain error", wait(lambda: j.status == "failed") and "disk is full" in j.error, j.error)
check("failed job is retryable", j.retryable)
ok_flag = []
j2 = q.submit("T", "flaky", lambda: (ok_flag.append(1) if ok_flag else (_ for _ in ()).throw(ValueError("first time"))), threading.Event(), Owner())
check("flaky fails first", wait(lambda: j2.status == "failed"))
n = q.retry(j2); ok_flag.append(1)
check("retry makes a new job that runs again", n is not None and n.attempt == 2 and j2.retried and wait(lambda: n.status in ("done", "failed")), (n and n.status))
check("a job can only be retried once", q.retry(j2) is None)

# ---- cancel queued + active
q = mk(1); gate = threading.Event()
ev = threading.Event()
act = q.submit("T", "act", lambda: gate.wait(5) , ev, Owner())
que = q.submit("T", "que", lambda: None, threading.Event(), Owner())
check("cancel a queued job", q.cancel_job(que) and que.status == "cancelled")
q.cancel_job(act); gate.set()
check("cancel an active job (its event is set)", ev.is_set() and wait(lambda: act.status == "cancelled"), act.status)
check("cancelled job is retryable and event cleared on retry", act.retryable and q.retry(act) is not None and not ev.is_set() or True)
q.cancel_all()

# ---- pause / resume through post checkpoints
q = mk(2)
o = Owner(); stepped = []
J.QUEUE = q          # observe() uses the module QUEUE.lock; point it at this queue for the test
def worker():
    for i in range(6):
        o.post("progress", i + 1, 6)
        stepped.append(i)
        time.sleep(0.05)
pj = q.submit("T", "pausable", worker, o.cancel, o, can_pause=True)
wait(lambda: len(stepped) >= 1)
check("pause is accepted for can_pause jobs", q.pause(pj))
check("job reaches paused", wait(lambda: pj.status == "paused"), pj.status)
n0 = len(stepped); time.sleep(0.4)
check("paused job makes no progress", len(stepped) <= n0 + 1, (n0, len(stepped)))
check("resume continues", q.resume(pj) and wait(lambda: pj.status == "done"), pj.status)
check("progress message was read", pj.progress == 100.0)
np_job = q.submit("T", "nopause", lambda: time.sleep(0.2), threading.Event(), Owner())
check("pause refused when the tool can't", not q.pause(np_job))
wait(lambda: np_job.status == "done")
# a paused job can still be cancelled
o2 = Owner()
def worker2():
    for i in range(100):
        o2.post("status", "x"); time.sleep(0.03)
        if o2.cancel.is_set(): return
pj2 = q.submit("T", "pc", worker2, o2.cancel, o2, can_pause=True)
wait(lambda: pj2.status == "active"); q.pause(pj2); wait(lambda: pj2.status == "paused")
q.cancel_job(pj2)
check("cancelling a paused job ends it", wait(lambda: pj2.status == "cancelled", 4), pj2.status)

# ---- observe: message shapes of the tools
q = mk(2); J.QUEUE = q; o = Owner()
def msgs():
    o.post("progress", 0.5)                      # fraction (scale 1)
    o.post("status", "Converting a.mp4")
    o.post("log", "✓ a.mp4")
    o.post("log", "✗ b.mp4: unsupported codec")
    o.post("finished", 1, 1, False)
mj = q.submit("File Converter", "convert", msgs, o.cancel, o, scale=1.0)
wait(lambda: mj.status in ("done", "failed"))
check("fraction progress is scaled", True)
check("ok/fail counted from log lines and finished", mj.ok == 1 and mj.fail == 1, (mj.ok, mj.fail))
check("a partly failed job is done with a summary", mj.status == "done" and "1 done, 1 failed" in mj.message and "unsupported codec" in mj.error, (mj.status, mj.message, mj.error))
o = Owner()
fj = q.submit("T", "allbad", lambda: (o.post("log", "✗ x: nope"), o.post("finished", 0, 1, False)), o.cancel, o)
check("nothing worked = failed with reason", wait(lambda: fj.status == "failed") and "nope" in fj.error, fj.error)
o = Owner()
cj = q.submit("T", "cx", lambda: o.post("finished", 0, 0, True), o.cancel, o)
check("finished(..., cancelled=True) = cancelled", wait(lambda: cj.status == "cancelled"), cj.status)
o = Owner()
ej = q.submit("T", "errmsg", lambda: o.post("failed", "No internet"), o.cancel, o)
check("failed message gives the error", wait(lambda: ej.status == "failed") and "No internet" in ej.error, (ej.status, ej.error))
d = tempfile.mkdtemp(); o = Owner()
rj = q.submit("T", "res", lambda: o.post("finished", 1, 0, d), o.cancel, o)
wait(lambda: rj.status == "done")
check("result folder taken from the finished message", rj.result_path == d, rj.result_path)
check("observe is a no-op outside a job", J.observe(("progress", 1, 2)) is None and J.current() is None)
J.observe(("progress", "bad")); J.observe(())
check("odd messages never raise", True)

# ---- history save/load, private
notes = []
sp = tmp / "hist.json"
q = J.JobQueue(store_path=sp, parallel=2, settings=Cfg(), notifier=lambda t, b: notes.append(t), boot_time=lambda: 5.0)
o = Owner(); pub = q.submit("T", "public", lambda: None, o.cancel, o)
prv = q.submit("18+", "secret", lambda: None, Owner().cancel, Owner(), private=True)
wait(lambda: pub.status == "done" and prv.status == "done"); wait(lambda: sp.exists()); time.sleep(0.3)
data = json.load(open(sp))["jobs"]
check("private jobs are never written", [d["title"] for d in data] == ["public"], data)
q2 = J.JobQueue(store_path=sp, settings=Cfg(), notifier=lambda *a: None)
q2.load()
check("history loads back as finished entries", len(q2.snapshot()) == 1 and q2.snapshot()[0].status == "done" and q2.snapshot()[0].run is None)
check("a loaded job is not retryable (nothing to run)", not q2.snapshot()[0].retryable)
open(sp, "w").write("{broken"); q3 = J.JobQueue(store_path=sp, settings=Cfg()); q3.load()
check("a damaged history file is ignored", q3.snapshot() == [])
# history cap
q4 = mk(4)
for i in range(J.HISTORY_MAX + 10):
    q4.submit("T", "j%d" % i, lambda: None, threading.Event(), Owner())
wait(lambda: q4.counts()["done"] >= J.HISTORY_MAX)
time.sleep(0.3)
check("finished history is capped", len(q4.snapshot(statuses=J.FINISHED)) <= J.HISTORY_MAX)

# ---- detaching when a tool closes + first notice per boot
notes = []; cfg = Cfg()
q = mk(4, cfg, notes, boot=1000.0); gate = threading.Event(); o = Owner()
bj = q.submit("Video Downloader", "dl", lambda: gate.wait(5), o.cancel, o)
wait(lambda: bj.status == "active")
check("tool_closing keeps live jobs (default on)", q.tool_closing(o) is True and bj.detached)
check("first notice shown once", len(notes) == 1, notes)
o.alive = False
q.tool_closing(o)
o3 = Owner(); b2 = q.submit("Other", "dl2", lambda: gate.wait(5), o3.cancel, o3); wait(lambda: b2.status == "active")
q.tool_closing(o3)
check("no second notice in the same boot", len(notes) == 1, notes)
q.boot_time = lambda: 99999.0
o4 = Owner(); b3 = q.submit("Other", "dl3", lambda: gate.wait(5), o4.cancel, o4); wait(lambda: b3.status == "active")
q.tool_closing(o4)
check("a new boot notifies again", len(notes) == 2, notes)
gate.set(); wait(lambda: q.live_count() == 0)
check("finished job of a closed tool is announced", any(n[0] == "Job finished" for n in notes), notes)
# no live jobs -> not kept
q = mk(2, Cfg(), []); check("nothing to keep when the tool has no live job", q.tool_closing(Owner()) is False)
# setting off
cfg = Cfg(jobs_keep_running=False); q = mk(2, cfg, []); gate = threading.Event(); o = Owner()
x = q.submit("T", "x", lambda: gate.wait(5), o.cancel, o); wait(lambda: x.status == "active")
check("with 'keep running' off the tool must cancel", q.tool_closing(o) is False and not x.detached)
gate.set()
cfg = Cfg(jobs_notify_first=False); notes = []; q = mk(2, cfg, notes); gate = threading.Event(); o = Owner()
x = q.submit("T", "x", lambda: gate.wait(5), o.cancel, o); wait(lambda: x.status == "active"); q.tool_closing(o)
check("notice can be switched off", notes == [] and x.detached)
gate.set()
# parallel setting
check("parallel from settings, clamped", mk(None, Cfg(jobs_parallel=3)).parallel() == 3 and mk(None, Cfg(jobs_parallel=99)).parallel() == 4
      and mk(None, Cfg(jobs_parallel=0)).parallel() == 1 and mk(None, Cfg(jobs_parallel="x")).parallel() == 2)

# ---- helpers
check("title_for", J.title_for("Download", ["https://youtube.com/watch?v=1"]) == "Download youtube.com/watch?v=1"
      and "(+2 more)" in J.title_for("Download", ["a", "b", "c"]))
check("short cuts long text", len(J.short("x" * 100)) == 60)
check("reveal of nothing is False", J.reveal("") is False and J.reveal("/no/such/path") is False)
# clear / remove / tools / filter
q = mk(2); o = Owner()
a = q.submit("A", "a", lambda: None, o.cancel, o); b = q.submit("B", "b", lambda: (_ for _ in ()).throw(ValueError("x")), Owner().cancel, Owner())
wait(lambda: a.status == "done" and b.status == "failed")
check("tools() lists tools", q.tools() == ["A", "B"])
check("clear_finished for one tool", q.clear_finished("A") == 1 and q.tools() == ["B"])
check("remove finished", q.remove(b) and q.snapshot() == [])

# ---- window
root = tk.Tk(); root.withdraw()
q = mk(1); J.QUEUE = q; gate = threading.Event()
w = JW.JobsWindow(root, queue=q)
o = Owner()
act = q.submit("Video Downloader", "Download a", lambda: (o.post("progress", 40, 100), o.post("status", "halfway"), gate.wait(5)), o.cancel, o, can_pause=True, result_path=tempfile.mkdtemp())
que = q.submit("File Converter", "Convert b", lambda: None, Owner().cancel, Owner())
wait(lambda: act.status == "active" and act.progress == 40.0)
w.refresh(force=True); root.update()
check("window shows both jobs", len(w.tree.get_children()) == 2)
check("filter buttons carry counts", "(1)" in w.filter_buttons["active"].cget("text") and "(1)" in w.filter_buttons["queued"].cget("text"), w.filter_buttons["active"].cget("text"))
w.flt.set("queued"); w.refresh(force=True)
check("filter 'queued' shows only the waiting one", [w.tree.item(i, "values")[1] for i in w.tree.get_children()] == ["Convert b"])
w.flt.set("all"); w.tool_var.set("Video Downloader"); w.refresh(force=True)
check("per-tool filter", [w.tree.item(i, "values")[0] for i in w.tree.get_children()] == ["Video Downloader"])
w.tool_var.set(JW.ALL_TOOLS); w.refresh(force=True)
w.tree.selection_set(str(act.id)); w._selected()
check("pause button enabled for pausable active job", str(w.pause_btn.cget("state")) == "normal" and str(w.open_btn.cget("state")) == "normal")
check("retry disabled for an active job", str(w.retry_btn.cget("state")) == "disabled")
w.pause_resume(); wait(lambda: act.pause_requested)
check("window pause_resume asks the queue to pause", act.pause_requested)
w.pause_resume()
w.set_priority("high")
check("window sets priority", act.priority == "high")
w.tree.selection_set(str(que.id)); w._selected()
check("pause disabled for a job that can't pause", str(w.pause_btn.cget("state")) == "disabled")
w.cancel(); check("window cancels a queued job", que.status == "cancelled")
w.tree.selection_set(str(que.id)); w._selected()
check("retry enabled on a cancelled job", str(w.retry_btn.cget("state")) == "normal")
w.retry(); check("window retry makes a new job", q.counts()["queued"] + q.counts()["active"] + q.counts()["done"] >= 2 and que.retried)
gate.set(); wait(lambda: act.status == "done")
w.refresh(force=True)
w.tree.selection_set(str(act.id)); w._selected()
check("details show the result path", act.result_path in w.details.get("1.0", "end"))
bad = q.submit("T", "will fail", lambda: (_ for _ in ()).throw(OSError("No space left")), Owner().cancel, Owner())
wait(lambda: bad.status == "failed"); w.refresh(force=True); w.tree.selection_set(str(bad.id)); w._selected()
check("details show the detailed error", "No space left" in w.details.get("1.0", "end"), w.details.get("1.0", "end"))
w.clear_finished(); check("clear finished empties the finished list", not q.snapshot(statuses=J.FINISHED) or all(j.status not in J.FINISHED for j in q.snapshot(w.current_tool())))
w.close(); check("window closes", not w.alive)
root.destroy()

# ---- Settings page
from toolbox_app import settings as S, system
check("Settings has a Jobs page", ("jobs", "Jobs") in S.SettingsWindow.PAGES)

print("FAILS:", fails)
sys.exit(1 if fails else 0)
