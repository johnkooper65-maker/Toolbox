import os, sys, tempfile, time, threading
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import jobs as J, jobs_schedule as JS
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
def wait(cond, t=6.0):
    end = time.time() + t
    while time.time() < end:
        if cond(): return True
        time.sleep(0.02)
    return cond()
class Cfg(dict):
    def get(self, k, d=None): return dict.get(self, k, d)
    def set(self, k, v): self[k] = v
tmp = Path(tempfile.mkdtemp())
q = J.JobQueue(store_path=tmp / "j.json", parallel=1, settings=Cfg(), notifier=lambda t, b: None, boot_time=lambda: 1.0)
# clock parsing
now = time.mktime((2026, 11, 30, 10, 0, 0, 0, 0, -1))
def hm(t): return time.strftime("%Y-%m-%d %H:%M", time.localtime(t))
check("3am is tomorrow", hm(JS.parse_clock("3am", now)) == "2026-12-01 03:00", hm(JS.parse_clock("3am", now)))
check("15:30 is today", hm(JS.parse_clock("15:30", now)) == "2026-11-30 15:30")
check("9:30 pm", hm(JS.parse_clock("9:30 pm", now)) == "2026-11-30 21:30")
check("12am is midnight", hm(JS.parse_clock("12am", now)) == "2026-12-01 00:00")
check("junk refused", all(JS.parse_clock(x) is None for x in ("", "25:00", "3:99", "abc", "13pm", "0am")))
# scheduled job waits
ran = []
j = q.submit("T", "later", lambda: ran.append(1), threading.Event(), None, start_at=time.time() + 1.2)
time.sleep(0.5)
check("a scheduled job waits", j.status == "queued" and not ran and "Starts at" in j.message, (j.status, j.message))
other = q.submit("T", "now", lambda: ran.append(2), threading.Event(), None)
check("others are not held up by it", wait(lambda: 2 in ran))
check("scheduled job runs at its time", wait(lambda: j.status == "done", 5), j.status)
check("message cleared", j.message == "" or j.status == "done")
# tracked job does not take a slot
t = q.track("SFTP", "Share x", on_cancel=lambda: ended.append(1))
ended = []
done = []
k = q.submit("T", "after", lambda: done.append(1), threading.Event(), None)
check("a tracked job leaves room for real work", wait(lambda: done) and t.status == "active")
check("tracked job is live and cancel-able", t.live and q.cancel_job(t) and ended == [1] and t.status == "cancelled", (t.status, ended))
t2 = q.track("SFTP", "Share y", on_cancel=lambda: None)
q.end_tracked(t2, "done", "bye")
check("end_tracked finishes it", t2.status == "done" and t2.message == "bye" and t2.progress == 100.0)
q.end_tracked(t2, "failed")
check("ending twice changes nothing", t2.status == "done")
# file server tab
from toolbox_app.tools import fileserver_tab as FT
root = tk.Tk()
class FakeTool(tk.Frame): pass
tool = FakeTool(root)
folder = tempfile.mkdtemp()
FT.save_config({FT.SETTINGS_KEY: {"folder": folder}})
J.QUEUE = q; FT.jobs.QUEUE = q
tab = FT.FileServerTab(tool, tool); tab.pack()
tab.addresses = staticmethod(lambda: ["127.0.0.1"])
tab.folder.set(folder); tab.port.set("0")
check("share starts", tab.start())
live = [x for x in q.snapshot(statuses=J.LIVE) if x.tool == "SFTP"]
check("share is a job", len(live) == 1 and live[0].title.startswith("Share "), live)
q.cancel_job(live[0]); root.update()
check("cancelling the job stops the share", tab.server is None and live[0].status == "cancelled", (tab.server, live[0].status))
tab.start(); live = [x for x in q.snapshot(statuses=J.LIVE) if x.tool == "SFTP"]
tab.stop(); check("Stop ends the job as done", live[0].status == "done", live[0].status)
tab.start(); live = [x for x in q.snapshot(statuses=J.LIVE) if x.tool == "SFTP"]
tab.destroy(); check("closing the tab ends the job", live[0].status == "done", live[0].status)
print("FAILS:", fails); sys.exit(1 if fails else 0)
