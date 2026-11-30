import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import dlwatch as dw, malware_engine as me, core, notify
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
folder = Path(tempfile.mkdtemp())
sent = []
notify.set_backend(lambda t, b, u: (sent.append((t, b)) or (True, "")))
core.save_config({"notifications": True})
from toolbox_app import system
system.set_setting("notifications", True)
from toolbox_app import quarantine_engine as _qe
_qe.set_auto(False)          # V28 moves detected files to quarantine by default; these tests are about the watch itself

# ---- settings
s = dw.settings()
check("off by default, Downloads folder", s["on"] is False and s["folder"].endswith("Downloads") and s["caution"] is False, s)
before = time.time()
dw.set_settings(on=True, folder=str(folder))
st = dw.load_state()
check("turning on records now", st["since"] >= before - 1 and dw.settings()["on"] and dw.settings()["folder"] == str(folder))
dw.set_settings(caution=True); check("caution stored", dw.settings()["caution"] is True and dw.settings()["on"])
dw.set_settings(caution=False)

# ---- finding new files
check("temp names ignored", all(dw.is_ignored(n) for n in ("a.crdownload", "b.part", "c.TMP", "~$doc.docx", ".hidden", "desktop.ini")))
check("normal names kept", not dw.is_ignored("setup.exe") and not dw.is_ignored("photo.jpg"))
old = folder / "old.exe"; old.write_bytes(b"x"); os.utime(old, (time.time() - 5000, time.time() - 5000))
(folder / "new.exe").write_bytes(b"MZ"); (folder / "big.part").write_bytes(b"x")
sub = folder / "extracted"; sub.mkdir(); (sub / "inner.bat").write_text("echo")
found = dw.list_new(str(folder), time.time() - 100)
names = sorted(p.name for p, _s, _m in found)
check("new files and files in new folders, not old/temp", names == ["inner.bat", "new.exe"], names)
check("missing folder is fine", dw.list_new(str(folder / "nope"), 0) == [])

# ---- tracker settle logic
tr = dw.Tracker()
p = folder / "new.exe"; sz, mt = p.stat().st_size, p.stat().st_mtime
now = mt + 10
check("first look: not ready", tr.ready([(p, sz, mt)], now) == [])
check("second look unchanged: ready", [x[0] for x in tr.ready([(p, sz, mt)], now + 5)] == [p])
tr.done(p, mt)
check("scanned once only", tr.ready([(p, sz, mt)], now + 10) == [] and tr.ready([(p, sz, mt)], now + 15) == [])
tr2 = dw.Tracker(); tr2.ready([(p, sz, mt)], now)
check("still growing: waits", tr2.ready([(p, sz + 100, mt + 1)], now + 5) == [] and [x[0] for x in tr2.ready([(p, sz + 100, mt + 1)], now + 10)] == [p])
tr3 = dw.Tracker()
check("just written: waits", tr3.ready([(p, sz, mt)], mt + 0.5) == [] and tr3.ready([(p, sz, mt)], mt + 1.0) == [])
many = [(folder / f"f{i}.bin", 1, 100.0 + i) for i in range(40)]
tr4 = dw.Tracker(); tr4.ready(many, 1000.0)
check("burst limited per round, oldest first", [m[2] for m in tr4.ready(many, 1001.0)] == [100.0 + i for i in range(dw.MAX_PER_ROUND)])
check("should_warn levels", dw.should_warn(me.MALICIOUS, False) and dw.should_warn(me.SUSPICIOUS, False) and not dw.should_warn(me.CAUTION, False)
      and dw.should_warn(me.CAUTION, True) and not dw.should_warn(me.CLEAN, True) and not dw.should_warn(me.ERROR, True))

# ---- state file
state = dw.load_state(); state["history"] = [{"path": "a", "name": "a"}] * 3 + ["junk", {"nopath": 1}]
dw.save_state(state)
check("state loads clean", len(dw.load_state()["history"]) == 3)
state["history"] = [{"path": f"p{i}", "name": f"p{i}"} for i in range(80)]; dw.save_state(state)
check("history capped", len(dw.load_state()["history"]) == dw.HISTORY_MAX)
dw.clear_history(); check("history cleared", dw.load_state()["history"] == [])
Path(dw.state_path()).write_text("{broken"); check("broken state file is ignored", dw.load_state()["history"] == [])

# ---- the watcher end to end
root = tk.Tk(); root.geometry("500x400")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=15):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
verdicts = {"evil.exe": me.MALICIOUS, "meh.dll": me.CAUTION, "fine.txt": me.CLEAN, "sus.js": me.SUSPICIOUS}
scanned = []
def fake_scan(path, **kw):
    scanned.append(Path(path).name)
    v = verdicts.get(Path(path).name, me.CLEAN)
    if Path(path).name == "boom.bin": raise RuntimeError("x")
    return {"path": str(path), "name": Path(path).name, "size": 5, "verdict": v, "label": me.LABELS[v], "reason": "test reason" if v != me.CLEAN else "", "findings": [], "notes": [], "sha256": "", "checked": ["x"], "defender": None, "vt": None, "score": 0, "seconds": 0}
dw.Watcher.scan_func = staticmethod(fake_scan)
watch = tempfile.mkdtemp(); dw.set_settings(on=True, folder=watch, caution=False)
warnings = []
w = dw.Watcher(root, on_warn=lambda e: warnings.append(e), tick_ms=100)
w.start()
time.sleep(0.05)
for n in ("evil.exe", "meh.dll", "fine.txt", "sus.js", "boom.bin"):
    Path(watch, n).write_bytes(b"data")
Path(watch, "growing.crdownload").write_bytes(b"x")
# the files must be older than the settle time to count as finished
for n in os.listdir(watch):
    t0 = time.time() - 10; os.utime(Path(watch, n), (t0, t0))
dw.set_settings(on=True)   # no change of folder: since stays
st = dw.load_state(); st["since"] = time.time() - 60; dw.save_state(st)
check("all four scanned", until(lambda: len(set(scanned)) >= 5), scanned)
check("temp file not scanned", "growing.crdownload" not in scanned)
check("each file scanned once", len(scanned) == len(set(scanned)), scanned)
pump(.5)
hist = dw.load_state()["history"]
check("history has the results", sorted(h["name"] for h in hist) == ["evil.exe", "fine.txt", "meh.dll", "sus.js"], [h["name"] for h in hist])
check("warned for malicious and suspicious only", sorted(e["name"] for batch in warnings for e in batch) == ["evil.exe", "sus.js"], warnings)
check("a toast was sent", any("suspicious download" in t for t, _b in sent), sent)
check("a failing scan doesn't repeat", scanned.count("boom.bin") == 1)
n_before = len(scanned); pump(.8); check("nothing rescanned later", len(scanned) == n_before)
# a second watcher (restart) must not rescan what the state file knows
w.stop(); scanned.clear()
w2 = dw.Watcher(root, on_warn=lambda e: None, tick_ms=100); w2.start(); pump(1.0)
check("restart doesn't rescan", [n for n in scanned if n != "boom.bin"] == [], scanned)
w2.stop()
# off: nothing happens
dw.set_settings(on=False); scanned.clear()
Path(watch, "late.exe").write_bytes(b"x"); t0 = time.time() - 10; os.utime(Path(watch, "late.exe"), (t0, t0))
w3 = dw.Watcher(root, tick_ms=100); w3.start(); pump(.8)
check("off: nothing scanned", scanned == [])
w3.stop()
# large files are not scanned automatically
dw.set_settings(on=True)
st = dw.load_state(); st["since"] = time.time() - 60; dw.save_state(st)
class Big(dw.Tracker): pass
batch = [({"path": "big.iso", "name": "big.iso", "size": 5 * 1024 ** 3, "verdict": me.ERROR, "label": "Not scanned", "reason": "x"}, 1.0)]
w4 = dw.Watcher(root, on_warn=lambda e: warnings.append(e)); n = len(warnings)
check("errors never warn", w4.deliver(batch) == [] and len(warnings) == n)
check("empty batch ok", w4.deliver([]) == [])

# ---- warning window
opened, shown = [], []
win = dw.WarningWindow(root, [{"path": "/x/a.exe", "name": "a.exe", "label": "MALICIOUS", "reason": "bad"}],
                       show_in_folder=lambda p: shown.append(str(p)), open_in_checker=lambda p: opened.append(p))
pump(.2)
check("window one file", "something suspicious" in win.head.cget("text") and win.listbox.size() == 1)
win.add([{"path": "/x/b.js", "name": "b.js", "label": "Suspicious", "reason": "odd"}]); pump(.1)
check("window gets more", "2 suspicious" in win.head.cget("text") and win.selected()["name"] == "b.js" and "odd" in win.why.cget("text"))
win.open_checker(); win.open_folder()
check("buttons call back", opened == ["/x/b.js"] and shown == [str(Path("/x"))], (opened, shown))
win.destroy()

# ---- Malware Checker UI
from toolbox_app.tools.malwarechecker import MalwareCheckerTool as M
import toolbox_app.tools.malwarechecker as mod
from tkinter import filedialog
dw.set_settings(on=False, folder=watch, caution=False)
st = dw.load_state(); st["history"] = [{"path": str(Path(watch, "evil.exe")), "name": "evil.exe", "verdict": me.MALICIOUS, "label": "MALICIOUS",
                                       "reason": "bad", "when": time.time(), "mtime": 1.0, "warned": True}]; dw.save_state(st)
M.vt_key_func = staticmethod(lambda: "")
scanres = []
def ui_scan(path, **kw):
    scanres.append(Path(path).name); return fake_scan(path, **kw)
M.scan_func = staticmethod(ui_scan)
tool = M(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
check("watch card exists and is off", tool.watch_var.get() is False and "Off" in tool.watch_note.cget("text"))
check("history shown", len(tool.dl_tree.get_children()) == 1 and tool.dl_tree.item("0", "values")[1] == "evil.exe")
tool.watch_var.set(True); tool.watch_changed()
check("switch saved", dw.settings()["on"] is True and "Watching" in tool.watch_note.cget("text"))
tool.caution_var.set(True); tool.watch_changed(); check("caution saved", dw.settings()["caution"] is True)
filedialog.askdirectory = lambda **kw: str(folder)
tool.change_watch_folder(); check("folder changed", dw.settings()["folder"] == str(folder) and tool.watch_folder.cget("text") == str(folder))
tool.dl_tree.selection_set("0"); check("add history item to list", tool.add_history_item() and any(i["path"].name == "evil.exe" for i in tool.items))
tool.clear_files()
tool.dl_tree.selection_set("0"); Path(watch, "evil.exe").unlink(); tool.add_history_item()
check("missing file is explained", "no longer there" in tool.status.cget("text"))
tool.clear_watch_history(); check("history cleared in the UI", tool.dl_tree.get_children() == () and dw.load_state()["history"] == [])
# right-click "Scan this": opening a file scans it at once
f = Path(tempfile.mkdtemp(), "fine.txt"); f.write_text("hi")
tool.open_file(str(f))
check("scan started on its own", until(lambda: "fine.txt" in scanres and not tool.busy), scanres)
check("result shown", list(tool.results.values())[0]["verdict"] == me.CLEAN)
tool.destroy(); root.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
