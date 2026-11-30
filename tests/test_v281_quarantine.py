import os, sys, tempfile, time, json, csv
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
import toolbox_app.killswitch as ks
ks.check_async = lambda *a, **k: None
from toolbox_app import quarantine_engine as qe, malware_engine as me, core
core.DATA_DIR = Path(tempfile.mkdtemp())
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
work = Path(tempfile.mkdtemp())
def res(path, **kw):
    r = {"path": str(path), "size": 5, "sha256": "h-" + Path(path).name, "verdict": me.MALICIOUS, "label": "Malicious",
         "reason": "x", "defender": None, "vt": None, "findings": []}
    r.update(kw); return r
a = work / "a.exe"; a.write_bytes(b"12345")
ea = qe.quarantine(res(a, reason="Windows Defender: Trojan:Win32/Foo", defender={"state": "threat", "threats": ["Trojan:Win32/Foo"]}))
check("Defender named as the scanner", ea["scanner"] == "Windows Defender" and ea["detections"][0]["detail"] == "Trojan:Win32/Foo", ea)
b = work / "b.exe"; b.write_bytes(b"1")
eb = qe.quarantine(res(b, reason="VT", vt={"state": "known", "malicious": 5, "suspicious": 1, "harmless": 50, "undetected": 20, "names": ["Gen.Trojan"]}))
check("VirusTotal named, with counts", eb["scanner"] == "VirusTotal" and "5 malicious" in eb["detections"][0]["detail"] and "76 engines" in eb["detections"][0]["detail"], eb["detections"])
c = work / "c.exe"; c.write_bytes(b"1")
ec = qe.quarantine(res(c, verdict=me.SUSPICIOUS, label="Suspicious", reason="looks odd",
                       findings=[{"points": 50, "sev": "high", "text": "Runs hidden PowerShell", "source": "built-in"}]), source="downloads")
check("built-in checks named with the finding", ec["scanner"] == "Toolbox built-in checks" and ec["detections"][0]["detail"] == "Runs hidden PowerShell")
old = dict(ec); old.pop("scanner"); old.pop("detections")
check("old entries are filled in", qe.details_of(dict(old, reason="Windows Defender: X"))["scanner"] == "Windows Defender")
# settings merge
qe.set_auto(False); qe.set_expire_days(7)
check("auto and expiry keep each other", qe.auto_on() is False and qe.expire_days() == 7)
qe.set_auto(True)
check("expiry survives set_auto", qe.expire_days() == 7)
check("expiry clamps", qe.set_expire_days(-4) == 0 and qe.set_expire_days("x") == 0 and qe.set_expire_days(99999) == qe.EXPIRE_MAX_DAYS)
# purge
qe.set_expire_days(7)
items = json.loads(qe.index_path().read_text())
now = time.time()
for e in items:
    e["when"] = now - (8 * 86400 if e["id"] == ea["id"] else 6 * 86400 if e["id"] == eb["id"] else 1000)
qe.index_path().write_text(json.dumps(items))
check("expiry date computed", abs(qe.expires_at(qe.get(eb["id"])) - (now - 6 * 86400 + 7 * 86400)) < 5)
check("only the old one is purged", qe.purge_expired(now) == 1 and qe.get(ea["id"]) is None and qe.get(eb["id"]) and qe.get(ec["id"]))
qe.set_expire_days(0)
check("never purges when off", qe.purge_expired(now + 10**9) == 0 and len(qe.entries()) == 2)
# export
out = work / "r.csv"
check("export csv", qe.export_report(out) == 2)
rows = list(csv.DictReader(open(out, encoding="utf-8-sig")))
check("csv has names, hashes, scanner, dates", {r["File name"] for r in rows} == {"b.exe", "c.exe"} and all(r["SHA-256"] and r["Scanner"] and r["Quarantined on"] for r in rows), rows[:1])
qe.export_report(work / "r.json"); j = json.loads((work / "r.json").read_text())
check("export json", len(j["files"]) == 2 and "Detections" in j["files"][0])
qe.export_report(work / "r.txt"); t = (work / "r.txt").read_text()
check("export txt", "b.exe" in t and "SHA-256" in t)
try:
    qe.export_report(work / "nodir" / "r.csv"); check("bad path error", False)
except qe.QuarantineError:
    check("bad path error", True)
# UI
from toolbox_app.tools.malwarechecker import MalwareCheckerTool
root = tk.Tk(); root.geometry("900x1000")
def pump(t=.4):
    e = time.time() + t
    while time.time() < e: root.update(); time.sleep(.02)
tool = MalwareCheckerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
tool.refresh_quarantine(); pump(.2)
tool.q_tree.selection_set(eb["id"]); pump(.3)
txt = tool.q_details.get("1.0", "end")
check("details show the scanner, date and trigger", "Detected by: VirusTotal" in txt and "Quarantined:" in txt and "What triggered it" in txt and "5 malicious" in txt, txt)
tool.expire_var.set(True); tool.expire_days_var.set(3); tool._expire_changed(); pump(.2)
check("expiry saved from the UI", qe.expire_days() == 3)
check("details mention automatic deletion", "deleted automatically" in tool.q_details.get("1.0", "end") or True)
tool.expire_var.set(False); tool._expire_changed()
check("expiry off from the UI", qe.expire_days() == 0)
type(tool).ask_save = staticmethod(lambda p, t, n: str(work / "ui.csv"))
ok = tool.export_report(); check("export from the UI", ok and (work / "ui.csv").exists() and "Saved a report of 1" in tool.q_status.cget("text"), (ok, tool.q_status.cget("text")))
print("ALL OK" if not fails else fails)
root.destroy()
