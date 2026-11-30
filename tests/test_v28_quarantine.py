"""V28: Malware Checker quarantine (engine, auto-quarantine after scans and from the Downloads watch, the tab)."""
import os, sys, tempfile, time, stat
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks
ks.check_async = lambda *a, **k: None
from toolbox_app import quarantine_engine as qe, malware_engine as me, dlwatch as dw, dlsort, core, notify
sent = []
notify.set_backend(lambda t, b, u: (sent.append((t, b)) or (True, "")))
from toolbox_app import system
system.set_setting("notifications", True)

def res_for(path, verdict=me.MALICIOUS, label="Malicious", reason="a known trojan", sha="abc123"):
    return {"path": str(path), "name": Path(path).name, "size": Path(path).stat().st_size if Path(path).exists() else 0, "sha256": sha, "verdict": verdict,
            "label": label, "reason": reason, "checked": ["built-in checks"], "notes": [], "defender": None, "vt": None, "seconds": 0, "findings": [{"points": 50, "sev": "high", "text": "Runs hidden PowerShell"}, {"points": 0, "sev": "info", "text": "fine"}]}

work = Path(tempfile.mkdtemp())
# ---- the engine
check("auto-quarantine is on by default", qe.auto_on() is True)
check("only suspicious and malicious count as detected", qe.detected(me.MALICIOUS) and qe.detected(me.SUSPICIOUS) and not qe.detected(me.CAUTION) and not qe.detected(me.CLEAN) and not qe.detected(me.ERROR))
bad = work / "invoice.pdf.exe"; bad.write_bytes(b"MZ evil")
entry = qe.quarantine(res_for(bad))
check("the file left its old place", not bad.exists())
kept = qe.file_of(entry)
check("it sits in the quarantine folder under an inert name", kept.exists() and kept.suffix == ".qrt" and kept.parent == qe.folder())
check("read-only", not (kept.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)))
check("entry has the details", entry["name"] == "invoice.pdf.exe" and entry["orig_path"] == str(bad) and entry["sha256"] == "abc123" and entry["findings"] == ["Runs hidden PowerShell"], entry)
check("listed", [e["id"] for e in qe.entries()] == [entry["id"]] and qe.get(entry["id"])["label"] == "Malicious")
check("found by its file", qe.lookup_by_file(kept)["id"] == entry["id"] and qe.lookup_by_file(bad) is None)
check("a readme explains the folder", (qe.folder() / qe.README_NAME).exists())
try:
    qe.quarantine(res_for(bad)); check("a missing file is refused", False)
except qe.QuarantineError:
    check("a missing file is refused", True)
# windows hardening commands
calls = []
qe._windows = lambda: True
qe.run_command = lambda args: calls.append(list(args))
f2 = work / "x.bin"; f2.write_bytes(b"1")
e2 = qe.quarantine(res_for(f2, sha="s2"))
check("windows: execute denied + read-only/hidden", any(c[0] == "icacls" and "/deny" in c for c in calls) and any(c[0] == "attrib" and "+R" in c for c in calls), calls)
calls.clear(); qe.unlock_file(qe.file_of(e2))
check("windows: unlock undoes both", any(c[0] == "icacls" and "/remove:d" in c for c in calls) and any(c[0] == "attrib" and "-R" in c for c in calls), calls)
qe._windows = lambda: False
# delete
check("delete removes the file for good", qe.delete(e2["id"]) is True and not qe.file_of(e2).exists() and qe.get(e2["id"]) is None)
# restore
target = qe.restore(entry["id"])
check("restore puts it back where it was", target == bad and bad.read_bytes() == b"MZ evil" and qe.get(entry["id"]) is None)
check("and it is now allowed (not blocked again)", qe.is_allowed("abc123", str(bad)) and qe.is_allowed("ABC123") and not qe.is_allowed("zzz"))
bad.write_bytes(b"MZ evil")
e3 = qe.quarantine(res_for(bad, sha="s3"))
bad.write_bytes(b"another file with the same name")
r3 = qe.restore(e3["id"])
check("a name already used is not overwritten", r3 != bad and "restored" in r3.name and bad.read_bytes().startswith(b"another"), r3)
gone = work / "gone"; gone.mkdir(); g = gone / "a.exe"; g.write_bytes(b"Q")
e4 = qe.quarantine(res_for(g, sha="s4")); g.parent.rmdir()
try:
    qe.restore(e4["id"]); check("folder gone: asks for another folder", False)
except qe.QuarantineError as e:
    check("folder gone: asks for another folder", "Choose a folder" in str(e))
other = Path(tempfile.mkdtemp())
check("restore to a chosen folder", qe.restore(e4["id"], directory=other) == other / "a.exe")

# ---- act_on (Downloads watch): detected -> quarantine unless allowed / switched off
wf = Path(tempfile.mkdtemp()); dlsort.set_settings(on=False)
p1 = wf / "evil.exe"; p1.write_bytes(b"E1")
act = dw.act_on(res_for(p1, sha="h1"), str(wf))
check("watch: detected file is quarantined", act["action"] == "quarantined" and not p1.exists() and qe.get(act["qid"]) is not None, act)
p2 = wf / "meh.dll"; p2.write_bytes(b"E2")
act = dw.act_on(res_for(p2, me.CAUTION, "A few things to check", "odd", "h2"), str(wf))
check("watch: 'a few things to check' stays put", act["action"] == "" and p2.exists())
qe.allow("h3"); p3 = wf / "tool.exe"; p3.write_bytes(b"E3")
act = dw.act_on(res_for(p3, sha="h3"), str(wf))
check("watch: a file you chose not to block stays", act["action"] == "" and p3.exists())
qe.set_auto(False); p4 = wf / "off.exe"; p4.write_bytes(b"E4")
act = dw.act_on(res_for(p4, sha="h4"), str(wf))
check("auto off: nothing moves", act["action"] == "" and p4.exists()); qe.set_auto(True)
# deliver: warned + toast says quarantined, history keeps the action
root = tk.Tk(); root.geometry("900x900+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
warn = []
w = dw.Watcher(root, on_warn=lambda e: warn.append(e))
p5 = wf / "evil2.exe"; p5.write_bytes(b"E5"); r5 = res_for(p5, sha="h5"); a5 = dw.act_on(r5, str(wf))
out = w.deliver([(r5, 1.0, a5)])
check("deliver: warns, even with the sorter off", len(out) == 1 and out[0]["action"] == "quarantined" and warn)
check("deliver: the toast mentions quarantine", any("quarantine" in b for t, b in sent), sent)
hist = dw.load_state()["history"]
check("history remembers it was quarantined", hist[-1].get("action") == "quarantined" and hist[-1].get("qid") == a5["qid"])
# warning window
opened = []
win = dw.WarningWindow(root, out, show_in_folder=lambda p: None, open_in_checker=lambda p: opened.append(("checker", p)),
                       open_quarantine=lambda: opened.append("quarantine"))
pump(.2)
check("window says it was quarantined", "quarantine" in win.why.cget("text").lower() and win.checker_btn.cget("text") == "Open Quarantine")
win.open_checker(); check("the button opens the quarantine", opened == ["quarantine"], opened)
win.destroy()

for _e in qe.entries(): qe.delete(_e["id"])        # start the tool part with an empty quarantine
# ---- the Malware Checker tool: tabs, auto-quarantine after a scan, restore / delete / find similar
from toolbox_app import launcher
from toolbox_app.registry import TOOLS
from toolbox_app.tools.malwarechecker import MalwareCheckerTool as M
def fake_scan(path, **kw):
    n = Path(path).name
    if n.startswith("bad"):
        return res_for(path, sha="u-" + n)
    return {"path": str(path), "name": n, "size": 1, "sha256": "c-" + n, "verdict": me.CLEAN, "label": "No threats found", "reason": "",
            "findings": [], "defender": None, "vt": None, "checked": [], "notes": [], "seconds": 0}
M.scan_func = staticmethod(fake_scan)
M.vt_key_func = staticmethod(lambda: "")
answers = {"ok": True}
asked = []
M.confirm = staticmethod(lambda title, text, parent: (asked.append((title, text)), answers["ok"])[1])
app = launcher.Launcher(root); pump(.5)
entry_ = [t for t in TOOLS if t["name"] == "Malware Checker"][0]
app.open_entry(entry_); pump(.4); tool = app.tool
check("two tabs: Scan and Quarantine", list(tool._tab_frames) == ["scan", "quarantine"])
sd = Path(tempfile.mkdtemp()); (sd / "bad1.exe").write_bytes(b"B1"); (sd / "good.txt").write_bytes(b"G")
tool.add_paths([sd / "bad1.exe", sd / "good.txt"]); tool.start()
end = time.time() + 8
while time.time() < end and tool.busy: pump(.1)
check("a detected file was moved to quarantine, a clean one left alone", not (sd / "bad1.exe").exists() and (sd / "good.txt").exists())
rows = {tool.tree.set(i, "file"): tool.tree.set(i, "verdict") for i in tool.tree.get_children()}
check("the row says quarantined", "quarantined" in rows["bad1.exe"] and "quarantined" not in rows["good.txt"], rows)
check("summary says how many", "1 moved to Quarantine" in tool._last_summary, tool._last_summary)
pump(.2)
ids = tool.q_tree.get_children()
check("the quarantine tab lists it", len(ids) == 1 and tool.q_tree.item(ids[0], "values")[1] == "bad1.exe")
tool.q_tree.selection_set(ids[0]); pump(.1)
txt = tool.q_details.get("1.0", "end")
check("details show why", "Runs hidden PowerShell" in txt and "bad1.exe" in txt and "a known trojan" in txt, txt)
tool.tree.selection_set(tool.tree.get_children()[0]); tool.show_details()
# find similar goes to Explorer Tools
seen = []
app.open_file_in_tool = lambda eid, path: (seen.append((eid, path)), True)[1]
tool.q_tree.selection_set(ids[0]); check("find similar hands the file to Explorer Tools", tool.find_similar() and seen[0][0] == "Explorer Tools" and seen[0][1].endswith(".qrt"), seen)
# restore: declined, then accepted
answers["ok"] = False
check("restore asks first and can be declined", tool.restore_selected() is False and not (sd / "bad1.exe").exists() and "flagged" in asked[-1][1] and "completely sure" in asked[-1][1])
answers["ok"] = True
check("restore puts it back", tool.restore_selected() is True and (sd / "bad1.exe").exists() and tool.q_tree.get_children() == ())
check("restored file is not blocked on the next scan", qe.is_allowed("u-bad1.exe", str(sd / "bad1.exe")))
tool.clear_files(); tool.add_paths([sd / "bad1.exe"]); tool.start()
end = time.time() + 8
while time.time() < end and tool.busy: pump(.1)
check("scanning it again doesn't quarantine it again", (sd / "bad1.exe").exists() and qe.entries() == [], qe.entries())
# delete
(sd / "bad2.exe").write_bytes(b"B2"); tool.clear_files(); tool.add_paths([sd / "bad2.exe"]); tool.start()
end = time.time() + 8
while time.time() < end and tool.busy: pump(.1)
pump(.2); ids = tool.q_tree.get_children(); tool.q_tree.selection_set(ids[0]); pump(.1)
answers["ok"] = False; check("delete can be declined", tool.delete_selected() is False and len(qe.entries()) == 1)
answers["ok"] = True; check("delete removes it for good", tool.delete_selected() is True and qe.entries() == [] and not (sd / "bad2.exe").exists())
# switch
tool.auto_var.set(False); tool._auto_changed()
check("the switch is saved", qe.auto_on() is False)
(sd / "bad3.exe").write_bytes(b"B3"); tool.clear_files(); tool.add_paths([sd / "bad3.exe"]); tool.start()
end = time.time() + 8
while time.time() < end and tool.busy: pump(.1)
check("switched off: the file stays", (sd / "bad3.exe").exists() and qe.entries() == [])
# the launcher can jump to the tab
app.go_back() if hasattr(app, "go_back") else None
ok_ = app.open_tool_tab("Malware Checker", "quarantine"); pump(.3)
t2 = app.tool
check("open_tool_tab selects the Quarantine tab", ok_ and t2._tab_notebook.select() == str(t2._tab_frames["quarantine"]))
root.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
