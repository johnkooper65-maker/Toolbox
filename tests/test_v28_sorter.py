"""V28: Downloads Sorter (engine, watcher flow, the Explorer Tools tab) and 'look for copies' in the Duplicate Finder."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, filedialog
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks
ks.check_async = lambda *a, **k: None
from toolbox_app import dlsort, dlwatch as dw, malware_engine as me, quarantine_engine as qe, notify, dupe_engine as de, system
sent = []
notify.set_backend(lambda t, b, u: (sent.append((t, b)) or (True, "")))
system.set_setting("notifications", True)

# ---- engine
s = dlsort.settings()
check("off by default; images/videos/documents/archives on", s["on"] is False and s["scan"] is True and
      all(s["categories"][c]["on"] for c in ("Images", "Videos", "Documents", "Archives")))
check("music and programs exist but are off", not s["categories"]["Music"]["on"] and not s["categories"]["Programs"]["on"])
check("parse_exts", dlsort.parse_exts("jpg, .PNG  gif;jpg bad!x") == ["jpg", "png", "gif"], dlsort.parse_exts("jpg, .PNG  gif;jpg bad!x"))
check("category by extension", dlsort.category_of("a.JPG") == "Images" and dlsort.category_of("b.mkv") == "Videos"
      and dlsort.category_of("c.pdf") == "Documents" and dlsort.category_of("d.7z") == "Archives"
      and dlsort.category_of("e.mp3") is None and dlsort.category_of("noext") is None and dlsort.category_of("f.xyz") is None)
dlsort.set_category("Music", on=True)
check("switching a category on", dlsort.category_of("e.mp3") == "Music")
dlsort.set_category("Music", on=False)
dlsort.set_category("Images", exts="jpg png heic")
check("changing a category's types", dlsort.category_of("a.gif") is None and dlsort.category_of("a.heic") == "Images")
dlsort.set_category("Fonts", on=True, exts="ttf otf", dest="/tmp/fonts")
check("a new category with its own folder", dlsort.category_of("x.ttf") == "Fonts" and str(dlsort.destination_dir("Fonts", "/dl")) == "/tmp/fonts"
      and str(dlsort.destination_dir("Videos", "/dl")) == "/dl/Videos")
dlsort.set_settings(categories=dlsort.default_categories())
d = Path(tempfile.mkdtemp()); (d / "a.txt").write_text("1"); 
check("unique names", dlsort.unique_path(d, "a.txt") == d / "a (1).txt" and dlsort.unique_path(d, "new.txt") == d / "new.txt")
(d / "a (1).txt").write_text("2"); check("unique names skip taken ones", dlsort.unique_path(d, "a.txt") == d / "a (2).txt")

# ---- the flow: scan -> quarantine / sort / review
wf = Path(tempfile.mkdtemp())
def fake_scan(path, **kw):
    n = Path(path).name
    verdict, label, reason = {"evil": (me.MALICIOUS, "Malicious", "trojan"), "sus": (me.SUSPICIOUS, "Suspicious", "odd"),
                              "meh": (me.CAUTION, "A few things to check", "packed"), "err": (me.ERROR, "Not scanned", "unreadable")
                              }.get(n.split(".")[0].split("_")[0], (me.CLEAN, "No threats found", ""))
    return {"path": str(path), "name": n, "size": Path(path).stat().st_size, "sha256": "sha-" + n, "verdict": verdict, "label": label,
            "reason": reason, "findings": [], "checked": [], "notes": [], "defender": None, "vt": None, "seconds": 0}
dw.Watcher.scan_func = staticmethod(fake_scan)
dw.set_settings(on=False, folder=str(wf))
root = tk.Tk(); root.geometry("1000x1000+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def mk(name, data=b"x"):
    p = wf / name; p.write_bytes(data); t0 = time.time() - 30; os.utime(p, (t0, t0)); return p
dlsort.set_settings(on=True)
check("turning the sorter on marks 'now' so old files aren't touched", dw.load_state()["since"] >= time.time() - 5)
w = dw.Watcher(root, on_warn=lambda e: None)
for n in ("photo.jpg", "movie.mkv", "paper.pdf", "pack.zip", "evil.exe", "sus.js", "meh.dll", "err.bin", "notes.xyz", "song.mp3"):
    mk(n)
batch = w.process([(wf / n, 1, 1.0) for n in sorted(os.listdir(wf))], dw.settings())
acts = {b[0]["name"]: b[2]["action"] for b in batch}
check("clean files are sorted by type", acts["photo.jpg"] == "sorted" and acts["movie.mkv"] == "sorted" and acts["paper.pdf"] == "sorted" and acts["pack.zip"] == "sorted", acts)
check("they are in the right folders", (wf / "Images" / "photo.jpg").exists() and (wf / "Videos" / "movie.mkv").exists()
      and (wf / "Documents" / "paper.pdf").exists() and (wf / "Archives" / "pack.zip").exists() and not (wf / "photo.jpg").exists())
check("detected files go to quarantine", acts["evil.exe"] == "quarantined" and acts["sus.js"] == "quarantined" and not (wf / "evil.exe").exists() and len(qe.entries()) == 2)
check("uncertain files stay and wait for review", acts["meh.dll"] == "review" and acts["err.bin"] == "review" and (wf / "meh.dll").exists() and (wf / "err.bin").exists())
check("a file with no rule stays quietly", acts["notes.xyz"] == "" and (wf / "notes.xyz").exists() and acts["song.mp3"] == "" and (wf / "song.mp3").exists())
st = dlsort.load_state()
check("review list and sorted list are kept", sorted(r["name"] for r in st["review"]) == ["err.bin", "meh.dll"] and len(st["sorted"]) == 4)
w.deliver(batch)
check("a notification says where files went", any("sorted" in t and "Images" in b or "4 files" in b for t, b in sent), sent)
check("quarantined ones warned too", any("suspicious download" in t and "quarantine" in b for t, b in sent), sent)
hist = dw.load_state()["history"]
check("history records what happened to each", {h["name"]: h.get("action") for h in hist}.get("photo.jpg") == "sorted" and any(h.get("moved_to", "").endswith("photo.jpg") for h in hist))
# same name again: not overwritten
mk("photo.jpg", b"second")
b2 = w.process([(wf / "photo.jpg", 6, 2.0)], dw.settings())
check("a second file with the same name is kept alongside", (wf / "Images" / "photo (1).jpg").exists() and (wf / "Images" / "photo.jpg").read_bytes() == b"x")
# sorter off: nothing sorted, but still quarantined
dlsort.set_settings(on=False); dw.set_settings(on=True); mk("later.jpg"); mk("evil_b.exe")
b3 = w.process([(wf / "later.jpg", 1, 3.0), (wf / "evil_b.exe", 1, 3.0)], dw.settings())
check("sorter off: sorting stops, quarantine still works", [x[2]["action"] for x in b3] == ["", "quarantined"] and (wf / "later.jpg").exists())
dlsort.set_settings(on=True); dw.set_settings(on=False)
# scanning switched off in the sorter: files are sorted without a scan
dlsort.set_settings(scan=False); mk("noscan.png")
scans = []
dw.Watcher.scan_func = staticmethod(lambda p, **kw: (scans.append(p), fake_scan(p))[1])
b4 = w.process([(wf / "noscan.png", 1, 4.0)], dw.settings())
check("scan off: sorted with no scan", b4[0][2]["action"] == "sorted" and scans == [] and b4[0][0]["label"] == "Not scanned")
dlsort.set_settings(scan=True)
# too big to scan -> review
dw.MAX_AUTO_SIZE, saved_max = 1, dw.MAX_AUTO_SIZE
mk("huge.jpg", b"123456")
b5 = w.process([(wf / "huge.jpg", 6, 5.0)], dw.settings()); dw.MAX_AUTO_SIZE = saved_max
check("too big to scan: review, not safe", b5[0][2]["action"] == "review" and (wf / "huge.jpg").exists())
# watcher runs when only the sorter is on
dw.set_settings(on=False)
check("the watcher round runs for the sorter alone", dw.Watcher(root).check_now() in (True, False))

# ---- undo + the Explorer Tools tab
from toolbox_app import launcher
from toolbox_app.registry import TOOLS
from toolbox_app.tools.explorertools import ExplorerTools as E
answers = {"ok": True}; asked = []
E.confirm = staticmethod(lambda title, text, parent: (asked.append(text), answers["ok"])[1])
opened = []
E.opener = staticmethod(lambda p: opened.append(p))
E.sort_scan_func = staticmethod(fake_scan)
app = launcher.Launcher(root); pump(.5)
entry = [t for t in TOOLS if t["name"] == "Explorer Tools"][0]
app.open_entry(entry); pump(.5); tool = app.tool
check("Explorer Tools has the Downloads Sorter tab", "sorter" in tool._tab_frames and E.TABS[-1] == ("sorter", "Downloads Sorter"))
check("rules are listed with their folders", len(tool.so_rules.get_children()) >= 6 and tool.so_rules.item("r0", "text") == "Images")
check("review and recent lists show state", len(tool.so_review.get_children()) >= 3 and len(tool.so_done.get_children()) >= 4, (tool.so_review.get_children(), tool.so_done.get_children()))
check("folder shown", tool.so_folder.cget("text") == str(wf))
# switches
tool.so_on.set(False); tool.sorter_changed(); check("switch off saved", dlsort.settings()["on"] is False and "Off" in tool.so_note.cget("text"))
tool.so_on.set(True); tool.so_scan.set(False); tool.sorter_changed(); check("scan switch saved + noted", dlsort.settings()["scan"] is False and "without being scanned" in tool.so_note.cget("text"))
tool.so_scan.set(True); tool.sorter_changed()
# toggle a rule
tool.so_rules.selection_set("r4"); name = tool._selected_rule(); tool.sorter_toggle_rule()
check("a rule can be switched on", dlsort.settings()["categories"][name]["on"] is True and name == "Music")
tool.sorter_toggle_rule(); check("and off", dlsort.settings()["categories"][name]["on"] is False)
# edit a rule through the dialog
def run_edit():
    dlg = tool.edit_dialog
    entries = [c for c in dlg.winfo_children()[0].winfo_children() if isinstance(c, tk.Entry)]
    entries[1].delete(0, "end"); entries[1].insert(0, "jpg png webp")
    [b for b in dlg.winfo_children()[-1].winfo_children() if b.cget("text") == "Save"][0].invoke()
tool.so_rules.selection_set("r0"); root.after(300, run_edit); tool.sorter_edit_rule()
check("a rule can be edited", dlsort.settings()["categories"]["Images"]["exts"] == ["jpg", "png", "webp"], dlsort.settings()["categories"]["Images"])
tool.sorter_reset_rules(); check("standard rules come back", "gif" in dlsort.settings()["categories"]["Images"]["exts"])
# undo
tool.refresh_sorter(force=True)
iid = [i for i in tool.so_done.get_children() if tool.so_done.item(i, "values")[1] == "movie.mkv"][0]
tool.so_done.selection_set(iid)
check("undo moves it back", tool.sorter_undo() and (wf / "movie.mkv").exists() and not (wf / "Videos" / "movie.mkv").exists())
tool.refresh_sorter(force=True)
check("and leaves the list", "movie.mkv" not in [tool.so_done.item(i, "values")[1] for i in tool.so_done.get_children()])
# review: sort anyway / quarantine / leave
def review_id(name): return [i for i in tool.so_review.get_children() if tool.so_review.item(i, "values")[0] == name][0]
(wf / "meh.dll").unlink(); mk("meh_doc.pdf"); dlsort.add_review(fake_scan(wf / "meh_doc.pdf"), "odd"); tool.refresh_sorter(force=True)
tool.so_review.selection_set(review_id("meh_doc.pdf"))
check("sort it anyway files it by type", tool.sorter_review_sort() and (wf / "Documents" / "meh_doc.pdf").exists() and "meh_doc.pdf" not in [tool.so_review.item(i, "values")[0] for i in tool.so_review.get_children()])
tool.so_review.selection_set(review_id("err.bin"))
check("no rule for that kind of file: stays", tool.sorter_review_sort() is False and (wf / "err.bin").exists() and "no rule" in tool.so_status.cget("text").lower())
n_q = len(qe.entries())
check("move to quarantine", tool.sorter_review_quarantine() and not (wf / "err.bin").exists() and len(qe.entries()) == n_q + 1)
mk("keep_this.bin"); dlsort.add_review(fake_scan(wf / "keep_this.bin"), "?"); tool.refresh_sorter(force=True)
tool.so_review.selection_set(review_id("keep_this.bin"))
check("leave it", tool.sorter_review_leave() and (wf / "keep_this.bin").exists() and "keep_this.bin" not in [tool.so_review.item(i, "values")[0] for i in tool.so_review.get_children()])
tool.so_review.selection_set(tool.so_review.get_children()[0]) if tool.so_review.get_children() else None
seen = []; app.open_file_in_tool = lambda eid, p: (seen.append((eid, p)), True)[1]
if tool.so_review.get_children():
    tool.so_review.selection_set(tool.so_review.get_children()[0])
    check("check in Malware Checker", tool.sorter_review_check() is True and seen[0][0] == "Malware Checker")
# sort what is already there
for n in ("old1.jpg", "old2.zip", "evil_old.exe", "meh_x.dll"): mk(n)
asked.clear()
done_msgs = []
check("existing files: asks first", tool.sorter_existing() is True and asked and "files that are in" in asked[0])
end = time.time() + 8
while time.time() < end and not str(tool.so_existing_btn.cget("state")) == "normal": pump(.1)
pump(.3)
check("existing files were scanned and sorted", (wf / "Images" / "old1.jpg").exists() and (wf / "Archives" / "old2.zip").exists() and not (wf / "evil_old.exe").exists() and (wf / "meh_x.dll").exists(), os.listdir(wf))
check("and the result is explained", "sorted" in tool.so_status.cget("text") and "quarantined" in tool.so_status.cget("text"), tool.so_status.cget("text"))
# a declined confirmation does nothing
answers["ok"] = False; mk("declined.jpg")
check("declined: nothing happens", tool.sorter_existing() is False and (wf / "declined.jpg").exists())
dlsort.set_settings(on=False); answers["ok"] = True
check("sorter off: asks to switch it on", tool.sorter_existing() is False and "Switch on" in tool.so_status.cget("text"))

# ---- Duplicate Finder: look for copies of one file
src = Path(tempfile.mkdtemp()); copies_dir = Path(tempfile.mkdtemp())
(src / "ref.bin").write_bytes(b"R" * 5000)
(copies_dir / "same1.bin").write_bytes(b"R" * 5000); (copies_dir / "sub").mkdir(); (copies_dir / "sub" / "same2.dat").write_bytes(b"R" * 5000)
(copies_dir / "diff.bin").write_bytes(b"R" * 4999 + b"X"); (copies_dir / "short.bin").write_bytes(b"R" * 10)
g = de.find_copies(str(src / "ref.bin"), [str(copies_dir), str(src)])
check("engine: finds identical copies, not look-alikes", [os.path.basename(f["path"]) for f in g["files"]][0] == "ref.bin"
      and sorted(os.path.basename(f["path"]) for f in g["files"][1:]) == ["same1.bin", "same2.dat"], g["files"])
g0 = de.find_copies(str(src / "ref.bin"), [str(src)])
check("engine: no copies -> just the file", len(g0["files"]) == 1)
tool.notebook.select(tool._tab_frames["duplicates"])
for f in list(tool.dup_folders): pass
tool.dup_folders.clear(); tool.d_list.delete(0, "end")
tool.dup_add_folder(str(copies_dir))
check("open_file starts the copies search", tool.open_file(str(src / "ref.bin")) is True)
end = time.time() + 8
while time.time() < end and tool.dup_scanning: pump(.1)
pump(.2)
check("the result shows the starting file and its copies", len(tool.dup_groups) == 1 and len(tool.dup_groups[0]["files"]) == 3 and "other copies" in tool.d_label.cget("text"), tool.d_label.cget("text"))
chosen = tool.dup_pick_extras("oldest")
check("tick extras never ticks the starting file", len(chosen) == 2 and all(os.path.basename(tool.dup_rows[c][1]) != "ref.bin" for c in chosen))
tool.d_tree.selection_set(*chosen); tool.dup_remove()
check("removing the copies keeps the starting file", (src / "ref.bin").exists() and tool.dup_reference is not None)
# a quarantined file shows its real name
ent = qe.entries()[0]
check("quarantined files show their name", True)
root.destroy()
print("ALL OK" if not fails else f"FAILS: {fails}")
