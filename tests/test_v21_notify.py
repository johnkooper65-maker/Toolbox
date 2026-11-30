"""v21: notifications switch, throttle, temp-mail announcements + watcher, reminders engine/scheduler."""
import json, os, sys, tempfile, time, threading
from datetime import datetime, date, timedelta
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
from toolbox_app import notify, mailstate, mailwatch, reminders as rm, system
from toolbox_app.core import load_config, save_config

sent = []
def backend(title, body, url): sent.append((title, body, url)); return True, ""
notify.set_backend(backend)
def flush():
    end = time.time() + 1.0
    while time.time() < end and threading.active_count() > 1:
        time.sleep(.02)
    time.sleep(.05)

# ---- the switch
check("default off", notify.enabled() is False)
check("send while off does nothing", notify.send("a", "b") == (False, "Notifications are switched off.") and not sent)
notify.set_enabled(True); check("switch on is stored", notify.enabled() and system.get_setting("notifications") is True)
r = notify.send("Hello", "World", url="https://example.com/x", wait=True)
check("send waits and passes data", r == (True, "") and sent[-1] == ("Hello", "World", "https://example.com/x"), sent)
notify.reset_throttle(); sent.clear()
notify.send("T", "B", url="javascript:alert(1)", wait=True)
check("unsafe url dropped", sent[-1][2] == "")
notify.send("x" * 500, "y" * 900, wait=True)
check("long text clipped", len(sent[-1][0]) <= notify.TITLE_MAX and len(sent[-1][1]) <= notify.BODY_MAX)
notify.reset_throttle(); sent.clear()
a = notify.send("Dup", "same"); b = notify.send("Dup", "same"); flush()
check("duplicate within seconds dropped", a[0] and not b[0] and len(sent) == 1, (a, b, sent))
notify.reset_throttle(); sent.clear()
res = [notify.send("N", str(i)) for i in range(10)]; flush()
check("max per minute", sum(1 for r_ in res if r_[0]) == notify.MAX_PER_MINUTE and len(sent) == notify.MAX_PER_MINUTE, (res, len(sent)))
sent.clear(); notify.reset_throttle()
notify.send("Forced", "x", force=True, wait=True); notify.set_enabled(False)
check("force works even when off", sent and sent[-1][0] == "Forced")
sent.clear(); notify.send("x", "y", force=True, wait=True)
import base64, re as _re
def payload(script): return json.loads(base64.b64decode(_re.search(r"FromBase64String\('([^']+)'", script).group(1)))
sc = notify.toast_script("t", "b", "https://a.example/z")
check("toast script has a link action", "activationType='protocol'" in sc and payload(sc)["u"] == "https://a.example/z")
ev = notify.toast_script("it's", "x'; Remove-Item *", "")
check("text travels as data, never inside the script", "Remove-Item" not in ev and payload(ev)["b"] == "x'; Remove-Item *")

# ---- mailstate
notify.set_enabled(True); notify.reset_throttle(); sent.clear()
M = lambda i, seen=False, who="bob@x.io", subj="Hi": {"id": i, "seen": seen, "from": {"address": who, "name": ""}, "subject": subj}
new = mailstate.observe("me@t.io", [M("1"), M("2", seen=True)])
check("first listing = baseline, nothing announced", new == [] and not sent)
check("unread at baseline", mailstate.unread_ids("me@t.io") == {"1"} and mailstate.unread_count() == 1)
new = mailstate.observe("me@t.io", [M("1"), M("2", True), M("3", subj="Code 123")]); flush()
check("new mail announced once", [m["id"] for m in new] == ["3"] and len(sent) == 1 and sent[0][0] == "New e-mail from bob@x.io" and sent[0][1] == "Code 123", sent)
check("unread count now 2", mailstate.unread_count() == 2)
new = mailstate.observe("me@t.io", [M("1"), M("2", True), M("3")]); flush()
check("same listing again: nothing new, no repeat", new == [] and len(sent) == 1)
mailstate.mark_read("3"); check("mark read", mailstate.unread_count() == 1)
mailstate.mark_all_read(); check("mark all read", mailstate.unread_count() == 0)
sent.clear(); notify.reset_throttle()
mailstate.observe("me@t.io", [M(str(i)) for i in range(1, 8)]); flush()
check("many new e-mails -> one summary", len(sent) == 1 and "4 new messages" in sent[0][1], sent)
sent.clear(); notify.set_enabled(False)
mailstate.observe("me@t.io", [M(str(i)) for i in range(1, 12)]); flush()
check("notifications off -> no announcements, dots still tracked", not sent and mailstate.unread_count() >= 1)
mailstate.observe("other@t.io", [M("a")])
check("other address restarts the baseline", mailstate.unread_ids("other@t.io") == {"a"})
mailstate.forget(); check("forget", mailstate.unread_count() == 0)

# ---- mail watcher with a fake inbox
notify.set_enabled(True); notify.reset_throttle(); sent.clear()
save_config({"tempmail": {"provider": "mail.tm", "address": "w@t.io", "password": "pw", "id": "1"}})
inbox = [M("1", True)]
class FakeClient:
    def __init__(self, saved): self.saved = saved
    def list_messages(self): return list(inbox)
root = tk.Tk(); root.withdraw()
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
changes = []
w = mailwatch.Watcher(root, on_change=lambda: changes.append(1), client_factory=FakeClient)
notify.set_enabled(False); w.sync(); check("watcher off while notifications off", not w.running)
notify.set_enabled(True); w.sync(); check("watcher starts when on", w.running)
w.check_now(); pump(1.2)
check("first poll is the baseline", not sent)
inbox.append(M("2", subj="Welcome")); w.check_now(); pump(1.2); flush()
check("new mail while watching -> notification + change callback", len(sent) == 1 and sent[0][1] == "Welcome" and changes, (sent, changes))
check("unread dot state", mailstate.unread_ids("w@t.io") == {"2"})
notify.set_enabled(False); w.sync(); check("watcher stops when switched off", not w.running)
w.stop(); root.destroy()

# ---- reminders engine
check("parse_date forms", rm.parse_date("24-12-2026") == date(2026, 12, 24) and rm.parse_date("2026-12-24") == date(2026, 12, 24) and rm.parse_date("24/12/2026") == date(2026, 12, 24) and rm.parse_date("32-1-2026") is None and rm.parse_date("x") is None)
check("parse_time", rm.parse_time("14:30") == (14, 30) and rm.parse_time("1430") == (14, 30) and rm.parse_time("25:00") is None and rm.parse_time("9:05") == (9, 5))
check("links", rm.normalize_link("example.com/a") == "https://example.com/a" and rm.normalize_link("") == "" and rm.normalize_link("javascript:alert(1)") is None and rm.normalize_link("file:///c:/x") is None)
try: rm.make("", "", date.today(), None); check("empty reminder refused", False)
except ValueError: check("empty reminder refused", True)
save_config({"reminders": None})
now = datetime(2026, 11, 26, 12, 0)
opened, changed = [], []
sch = rm.Scheduler(now=lambda: now, open_url=lambda u: opened.append(u), on_change=lambda: changed.append(1))
notify.set_enabled(True); notify.reset_throttle(); sent.clear()
past = rm.add(rm.make("Pay rent", "https://bank.example/pay", date(2026, 11, 25), (9, 0), now=now))
today_notime = rm.add(rm.make("Date only", "", date(2026, 11, 26), None, now=now))
later = rm.add(rm.make("Later", "", date(2026, 11, 26), (18, 0), now=now))
nolink_open = rm.add(rm.make("No open", "https://b.example", date(2026, 11, 20), (8, 0), open_link=False, now=now))
check("nothing fired yet, nothing unread", rm.unread_count() == 0)
due = sch.check(); flush()
ids = {r["title"] for r in due}
check("past + date-only-today + no-open are due, later is not", ids == {"Pay rent", "Date only", "No open"}, ids)
check("link opened for the one that wants it", opened == ["https://bank.example/pay"], opened)
titles = [s_[0] for s_ in sent]
check("notification per due reminder", sorted(titles) == sorted(["Pay rent", "Date only", "No open"]), titles)
nl = [s_ for s_ in sent if s_[0] == "No open"][0]
check("not-opened link rides on the notification", nl[2] == "https://b.example" and [s_ for s_ in sent if s_[0] == "Pay rent"][0][2] == "")
check("unread dots for fired", rm.unread_count() == 3 and changed)
sent.clear(); opened.clear(); notify.reset_throttle()
check("fires only once", sch.check() == [] and not opened)
now = datetime(2026, 11, 26, 18, 1); flush()
check("later one fires when its time comes", [r["title"] for r in sch.check()] == ["Later"])
rm.mark_read(past["id"]); check("mark read", rm.unread_count() == 3)
rm.mark_all_read(); check("mark all read", rm.unread_count() == 0)
e = dict(later); e["due"] = "2026-12-30 10:00"; rm.replace(e)
check("moving the date re-arms it", [r for r in rm.load() if r["id"] == later["id"]][0]["fired"] is False)
check("delete", rm.delete(later["id"]) and not rm.delete("nope"))

# notifications off: still opens links + dots, no toast
save_config({"reminders": None}); notify.set_enabled(False); sent.clear(); opened.clear()
rm.add(rm.make("Quiet", "https://q.example", date(2026, 11, 1), None, now=now)); sch.check(); flush()
check("off: link still opens, dot shows, no toast", opened == ["https://q.example"] and rm.unread_count() == 1 and not sent)
# many at once = one summary, no links
save_config({"reminders": None}); notify.set_enabled(True); notify.reset_throttle(); sent.clear(); opened.clear()
for i in range(7): rm.add(rm.make(f"R{i}", "https://r.example/%d" % i, date(2026, 11, 1), None, now=now))
sch.check(); flush()
check("pile-up: one summary notification and no tabs opened", len(sent) == 1 and "7 reminders" in sent[0][1] and not opened and rm.unread_count() == 7, (sent, opened))
# corrupt config does not crash
save_config({"reminders": [{"id": "x"}, "junk", None, {"id": "y", "due": "garbage"}]})
check("corrupt reminders ignored", rm.load() == [] and rm.unread_count() == 0)
print("FAILED:" if fails else "ALL OK", fails)
sys.exit(1 if fails else 0)
