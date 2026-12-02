import os, sys, tempfile, time, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app.tools import explorertools as et
from toolbox_app import dupe_engine as de
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
T = Path(tempfile.mkdtemp())
for d in "abc": (T / d).mkdir()
(T / "a/x.txt").write_text("hello world " * 100); (T / "b/y.txt").write_text("hello world " * 100); (T / "c/z.dat").write_text("hello world " * 100)
(T / "a/o.txt").write_text("other " * 200)
big = os.urandom(300000); (T / "a/big").write_bytes(big); (T / "b/big2").write_bytes(big)
alt = bytearray(big); alt[200000] ^= 0xFF; (T / "c/big3").write_bytes(bytes(alt))       # same size and ends, differs inside
(T / "a/tiny1").write_text("x"); (T / "b/tiny2").write_text("x")
(T / "a/.hid1").write_text("h" * 50); (T / "b/.hid2").write_text("h" * 50)
os.utime(T / "a/x.txt", (1000, 1000)); os.utime(T / "b/y.txt", (2000, 2000)); os.utime(T / "c/z.dat", (3000, 3000))
try:
    os.link(T / "a/x.txt", T / "a/hard.txt"); os.symlink(T / "a/x.txt", T / "a/sym")
    links = True
except OSError:
    links = False
# ---- engine
g = de.scan([T], min_size=1)
sizes = sorted(x["size"] for x in g)
paths = {Path(f["path"]).name for x in g for f in x["files"]}
named = lambda x: {("x.txt" if Path(f["path"]).name == "hard.txt" else Path(f["path"]).name) for f in x["files"]}      # (a hard link is one file: whichever of the two names is found first is the one listed)
check("groups found", len(g) == 3 or len(g) == 2, [Path(f["path"]).name for x in g for f in x["files"]])
check("three identical texts grouped", any({"x.txt", "y.txt", "z.dat"} == named(x) and len(x["files"]) == 3 for x in g), paths)
check("identical big files grouped, the one that differs inside is not", any({"big", "big2"} == {Path(f["path"]).name for f in x["files"]} for x in g) and "big3" not in paths, paths)
check("hard link and symlink are not extra copies", ("hard.txt" in paths) != ("x.txt" in paths) and "sym" not in paths)
check("hidden skipped by default", ".hid1" not in paths)
g2 = de.scan([T], min_size=1, hidden=True)
check("hidden included on request", any(".hid1" in {Path(f["path"]).name for f in x["files"]} for x in g2))
g3 = de.scan([T], min_size=100)
check("smallest size filter", all(x["size"] >= 100 for x in g3) and not any("tiny1" in {Path(f["path"]).name for f in x["files"]} for x in g3))
check("same folder given twice counts once", len(de.scan([T, T / "a"], min_size=1)) == len(g))
check("biggest waste first", [de.wasted(x) for x in g] == sorted([de.wasted(x) for x in g], reverse=True))
grp = [x for x in g if len(x["files"]) == 3][0]
check("files sorted oldest first", [Path(f["path"]).name for f in grp["files"]] == ["x.txt", "y.txt", "z.dat"])
check("extras keep oldest", [Path(p).name for p in de.extras(grp, "oldest")] == ["y.txt", "z.dat"])
check("extras keep newest", [Path(p).name for p in de.extras(grp, "newest")] == ["x.txt", "y.txt"])
check("removing all copies is caught", de.check_removal(g, [f["path"] for f in grp["files"]]) is not None)
check("leaving one copy is fine", de.check_removal(g, de.extras(grp)) is None)
ev = threading.Event(); ev.set()
try: de.scan([T], cancel=ev); check("cancel stops the scan", False)
except de.Cancelled: check("cancel stops the scan", True)
check("missing folder gives nothing", de.scan([T / "nope"]) == [])
# ---- UI
root = tk.Tk(); root.geometry("1000x950")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=15):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
asked = []; answer = {"v": True}
et.ExplorerTools.confirm = staticmethod(lambda title, text, parent: (asked.append((title, text)), answer["v"])[1])
opened = []; et.ExplorerTools.opener = staticmethod(lambda p: opened.append(p))
removed = []
def remover(p):
    removed.append(p); os.remove(p); return True
et.ExplorerTools.remover = staticmethod(remover)
tool = et.ExplorerTools(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
check("scan needs a folder", tool.start_dup_scan() is False and "Add at least one folder" in tool.d_label.cget("text"))
check("bad folder refused", tool.dup_add_folder(str(T / "nope")) is False)
check("folder added", tool.dup_add_folder(str(T)) is True and tool.d_list.size() == 1)
check("same folder not added twice", tool.dup_add_folder(str(T)) is False and tool.d_list.size() == 1)
tool.d_min.set("1"); 
check("scan starts", tool.start_dup_scan() is True and tool.d_btn.cget("text") == "Stop")
check("results listed", until(lambda: not tool.dup_scanning) and len(tool.dup_groups) >= 2)
check("button back", tool.d_btn.cget("text") == "Find duplicates")
check("group rows with children", len(tool.d_tree.get_children()) == len(tool.dup_groups) and len(tool.d_tree.get_children("g1")) >= 2)
check("summary says what can be freed", "could be freed" in tool.d_label.cget("text"), tool.d_label.cget("text"))
tool.d_tree.selection_set(list(tool.dup_rows)); pump(.1)
check("selecting every copy is refused", tool.dup_remove() is False and "Leave at least one copy" in tool.d_label.cget("text") and removed == [])
tool.d_tree.selection_set([]); check("nothing selected is refused", tool.dup_remove() is False)
picked = tool.dup_pick_extras("oldest")
check("extras ticked", len(picked) == sum(len(x["files"]) - 1 for x in tool.dup_groups))
answer["v"] = False; check("declining removes nothing", tool.dup_remove() is False and removed == [])
answer["v"] = True
n_before = len(removed)
check("removal done", tool.dup_remove() is True and len(removed) == len(picked), removed)
check("oldest copies stayed", (T / "a/x.txt").exists() and not (T / "b/y.txt").exists() and not (T / "c/z.dat").exists())
check("big pair keeps one", (T / "a/big").exists() != (T / "b/big2").exists() or ((T / "a/big").exists() and (T / "b/big2").exists() is False) )
check("list refreshed, nothing left", tool.dup_groups == [] and "No duplicates" in tool.d_label.cget("text") or "Moved" in tool.d_label.cget("text"), tool.d_label.cget("text"))
tool.dup_show_groups(de.scan([T], min_size=1)); 
check("show in folder with nothing selected says so", tool.dup_show() is False)
# fake scanner and failure to move
def fake(folders, min_size=1, hidden=False, cancel=None, progress=None):
    progress("listing", 5, 0); progress("checking", 1, 2); progress("comparing", 1, 2)
    return [{"size": 10, "hash": "h", "files": [{"path": str(T / "a/q1"), "mtime": 1}, {"path": str(T / "a/q2"), "mtime": 2}]}]
et.ExplorerTools.duplicate_scan = staticmethod(fake)
(T / "a/q1").write_text("0123456789"); (T / "a/q2").write_text("0123456789")
tool.start_dup_scan(); until(lambda: not tool.dup_scanning); pump(.1)
check("fake result shown", len(tool.dup_groups) == 1)
et.ExplorerTools.remover = staticmethod(lambda p: False)
tool.dup_pick_extras("newest"); tool.dup_remove()
check("failure to move is reported", "could not be moved" in tool.d_label.cget("text"), tool.d_label.cget("text"))
tool.d_tree.selection_set(["f1_0"]); check("show in folder", tool.dup_show() is True and opened[-1] == str(T / "a"))
check("copy path", tool.dup_copy() is True and tool.clipboard_get() == str(T / "a/q1"))
tool.go_back()
print("\nALL OK" if not fails else "\nFAILS: %s" % fails)
