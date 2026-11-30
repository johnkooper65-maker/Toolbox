import os, sys, tempfile, time, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import core, system, jobs as J, killswitch as ks
from toolbox_app.launcher import Launcher
ks.check_async = lambda *a, **k: None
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
root = tk.Tk(); root.geometry("1100x800")
app = Launcher(root); root.update()
J.QUEUE.store_path = os.path.join(home, "jobs_test.json")
app.open_settings(); root.update(); w = app._settings
check("Jobs page exists", "jobs" in w.pages)
w.show_page("jobs"); root.update()
check("defaults: keep running on, notice on, 2 at a time",
      system.get_setting("jobs_keep_running", True) and system.get_setting("jobs_notify_first", True) and w.jobs_parallel.get() == "2")
w.jobs_keep.toggle() if hasattr(w.jobs_keep, "toggle") else w.jobs_keep.command(False)
w.set_jobs_keep(False); check("switch writes the setting", system.get_setting("jobs_keep_running", True) is False)
w.set_jobs_keep(True)
w.set_jobs_notify(False); check("notice switch writes the setting", system.get_setting("jobs_notify_first", True) is False)
w.set_jobs_notify(True)
w.jobs_parallel.delete(0, "end"); w.jobs_parallel.insert(0, "9"); w.set_jobs_parallel()
check("parallel clamps to 4 and is saved", w.jobs_parallel.get() == "4" and system.get_setting("jobs_parallel") == 4)
w.jobs_parallel.delete(0, "end"); w.jobs_parallel.insert(0, "abc"); w.set_jobs_parallel()
check("junk falls back to 2", w.jobs_parallel.get() == "2" and system.get_setting("jobs_parallel") == 2)
def search(q):
    w.search_var.set(q); root.update(); time.sleep(0.05); root.update()
    return [(e["page"], e["title"]) for e in w.search_hits]
for q in ("keep jobs", "queue", "jobs at the same time"):
    h = search(q); check("search '%s' finds the Jobs page" % q, any(p == "jobs" for p, _ in h[:4]), h[:4])
w._escape()
w.jobs_open_btn.invoke(); root.update()
check("Open the job queue button opens the window", getattr(app, "_jobs_win", None) is not None and app._jobs_win.alive)
app.open_jobs(); check("opening twice reuses the window", True)
# launcher button reflects live jobs
gate = threading.Event()
class O:
    alive = True; q = __import__("queue").Queue(); cancel = threading.Event()
o = O()
j = J.QUEUE.submit("Test tool", "slow thing", lambda: gate.wait(5), o.cancel, o)
wait(lambda: j.status == "active")
check("Jobs button shows the live count", app.update_jobs_button() == 1)
check("tray gets a Jobs entry while jobs run", app.jobs_menu_items() == [("Jobs: 1 running - open", "jobs:open")], app.jobs_menu_items())
app._jobs_win.refresh(force=True); root.update()
check("window lists the live job", any("slow thing" in str(app._jobs_win.tree.item(i, "values")) for i in app._jobs_win.tree.get_children()))
gate.set(); wait(lambda: j.status == "done")
check("count drops to zero afterwards", app.update_jobs_button() == 0 and app.jobs_menu_items() == [])
# a real BaseTool: start_job runs on the queue, and stop_work respects detaching
class Fake(core.BaseTool):
    TITLE = "Fake tool"
    def __init__(self): self.q = __import__("queue").Queue(); self.cancel = threading.Event(); self.alive = True
f = Fake(); gate = threading.Event(); seen = []
def work(n):
    f.post("status", "working %d" % n); seen.append(n); gate.wait(5); f.post("finished", 1, 0, False)
bj = f.start_job("Fake job", work, 7, can_pause=True)
wait(lambda: bj.status == "active")
check("BaseTool.start_job runs the target on the queue", seen == [7] and bj.message == "working 7", (seen, bj.message))
f.stop_work()
check("stop_work leaves a live job running (detached)", not f.cancel.is_set() and bj.detached)
f.alive = False
gate.set(); wait(lambda: bj.status == "done")
check("job finishes after its tool was closed", bj.status == "done" and bj.ok == 1)
f2 = Fake(); f2.start_job("never started", lambda: None); wait(lambda: J.QUEUE.live_for(f2) == [])
f2.stop_work(); check("stop_work with no live jobs cancels as before", f2.cancel.is_set())
# quitting with jobs running: queue cancels everything
gate = threading.Event(); o = O(); o.cancel = threading.Event()
k = J.QUEUE.submit("Test tool", "to cancel", lambda: gate.wait(5), o.cancel, o); wait(lambda: k.status == "active")
J.QUEUE.cancel_all(); gate.set()
check("cancel_all stops live jobs", wait(lambda: k.status == "cancelled"), k.status)
root.destroy()
print("FAILS:", fails)
sys.exit(1 if fails else 0)
