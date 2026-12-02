import os, sys, tempfile, time, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app.tools import explorertools as et
from toolbox_app import core, unlock_engine as ue, lock_engine as le, filesearch_engine as fs
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("1000x950")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=15):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
T = Path(tempfile.mkdtemp())
(T / "a.txt").write_text("hello needle\nbye"); (T / "sub").mkdir(); (T / "sub" / "b.log").write_text("nothing")
# ---- fakes
asked = []; answer = {"v": True}
et.ExplorerTools.confirm = staticmethod(lambda title, text, parent: (asked.append((title, text)), answer["v"])[1])
opened = []; et.ExplorerTools.opener = staticmethod(lambda p: opened.append(p))
def holder(pid, name, can=True, kind="app", why=""):
    return {"pid": pid, "name": name, "exe": "", "exe_name": name, "kind": kind, "note": "", "restartable": True, "can_close": can, "why_not": why}
H = {"list": [holder(10, "notepad.exe"), holder(20, "svchost.exe", False, "critical", "This is part of Windows. Closing it could crash the computer, so Toolbox won't.")], "err": None}
def finder(path):
    if H["err"]: raise H["err"]
    return {"path": path, "holders": list(H["list"]), "truncated": False}
closed = []; close_res = {"v": "closed", "err": None}
def closer(h, force=False):
    if close_res["err"]: raise close_res["err"]
    closed.append((h["pid"], force)); H["list"] = [x for x in H["list"] if x["pid"] != h["pid"]]; return close_res["v"]
et.ExplorerTools.finder = staticmethod(finder); et.ExplorerTools.closer = staticmethod(closer)
tool = et.ExplorerTools(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
check("seven tabs", [t[0] for t in tool.TABS] == ["unlocker", "search", "encryptor", "duplicates", "sorter", "diskanalyzer", "cleanup"] and len(tool.notebook.tabs()) == 7)
# ---- unlocker
tool.u_path.set(""); check("scan needs a path", tool.scan() is False and "Pick a file" in tool.u_status.cget("text"))
tool.u_path.set(str(T / "a.txt")); check("scan starts", tool.scan() is True)
check("holders listed", until(lambda: len(tool.u_tree.get_children()) == 2) and tool.u_tree.set("0", "name") == "notepad.exe" and tool.u_tree.set("1", "kind") == "Windows")
check("buttons off until picked", str(tool.close_btn.cget("state")) == "disabled" and str(tool.force_btn.cget("state")) == "disabled")
tool.u_tree.selection_set("1"); pump(.1)
check("Windows part: buttons stay off and reason shown", str(tool.close_btn.cget("state")) == "disabled" and "part of Windows" in tool.u_status.cget("text"))
check("closing it is refused without calling closer", tool.close_selected(False) is False and closed == [])
tool.u_tree.selection_set("0"); pump(.1)
check("normal program: buttons on", str(tool.close_btn.cget("state")) == "normal" and str(tool.force_btn.cget("state")) == "normal")
answer["v"] = False; check("declined confirm closes nothing", tool.close_selected(True) is False and closed == [] and asked[-1][0] == "Force close" and "lost" in asked[-1][1])
answer["v"] = True; check("polite close", tool.close_selected(False) is True and closed == [(10, False)] and asked[-1][0] == "Close")
check("rescans afterwards", until(lambda: len(tool.u_tree.get_children()) == 1) and "using it" in tool.u_status.cget("text"))
tool.u_tree.selection_set("0"); pump(.1)
close_res["err"] = ue.UnlockError("That program did not close."); H["list"].append(holder(30, "word.exe")); tool.scan(); until(lambda: len(tool.u_tree.get_children()) == 2)
tool.u_tree.selection_set([c for c in tool.u_tree.get_children() if tool.holders[c]["pid"] == 30][0]); pump(.1)
check("close error shown", tool.close_selected(False) is False and "did not close" in tool.u_status.cget("text"))
close_res["err"] = None; close_res["v"] = "gone"
tool.close_selected(True); check("force passed through, already-gone wording", closed[-1] == (30, True) and "already closed" in tool.u_status.cget("text"))
until(lambda: not tool.scanning, 3)
H["list"] = []; tool.scan(); until(lambda: "Nothing is using it" in tool.u_status.cget("text"))
check("nothing found message", "Nothing is using it" in tool.u_status.cget("text") and tool.u_tree.get_children() == ())
H["err"] = ue.UnlockError("That file or folder was not found."); tool.scan(); until(lambda: not tool.scanning)
check("engine error shown", "not found" in tool.u_status.cget("text"))
H["err"] = RuntimeError("boom"); tool.scan(); until(lambda: not tool.scanning)
check("unexpected error is friendly", "could not check" in tool.u_status.cget("text") and "boom" not in tool.u_status.cget("text"))
H["err"] = None
check("scan ignored while scanning", (setattr(tool, "scanning", True), tool.scan())[1] is False and not setattr(tool, "scanning", False))
# ---- search
tool.s_vars["root"].set(str(T)); tool.s_vars["text"].set("needle")
check("search finds", tool.start_search() and until(lambda: not tool.searching) and len(tool.s_tree.get_children()) == 1 and tool.s_tree.set("0", "name") == "a.txt" and "line 1" in tool.s_tree.set("0", "found"), tool.s_label.cget("text"))
check("summary", "1 found" in tool.s_label.cget("text"), tool.s_label.cget("text"))
tool.s_vars["text"].set("zzzz"); tool.start_search(); until(lambda: not tool.searching)
check("nothing found", tool.s_tree.get_children() == () and "Nothing found" in tool.s_label.cget("text"))
tool.s_vars["text"].set(""); tool.s_vars["exts"].set("log"); tool.start_search(); until(lambda: not tool.searching)
check("by extension, in a subfolder", [tool.s_tree.set(i, "name") for i in tool.s_tree.get_children()] == ["b.log"] and tool.s_tree.set("0", "size") == "7 bytes")
tool.s_vars["exts"].set(""); tool.s_vars["name"].set("SUB"); tool.s_flags["folders"].set(True); tool.start_search(); until(lambda: not tool.searching)
check("folders only", [tool.s_tree.set(i, "found") for i in tool.s_tree.get_children()] == ["folder"])
tool.s_flags["folders"].set(False); tool.s_vars["name"].set(""); tool.s_vars["exts"].set("")
tool.s_label.config(text=""); check("empty search is explained, not run", tool.start_search() is False and "at least one" in tool.s_label.cget("text"))
tool.s_vars["text"].set("("); tool.s_flags["regex"].set(True); check("bad pattern explained", tool.start_search() is False and "not valid" in tool.s_label.cget("text"))
tool.s_flags["regex"].set(False); tool.s_vars["text"].set("needle"); tool.s_vars["min"].set("big"); check("bad size explained", tool.start_search() is False and "Sizes look like" in tool.s_label.cget("text")); tool.s_vars["min"].set("")
tool.s_vars["root"].set(str(T / "nope")); check("missing folder explained", tool.start_search() is False and "not found" in tool.s_label.cget("text")); tool.s_vars["root"].set(str(T))
tool.s_vars["text"].set("needle"); tool.start_search(); until(lambda: not tool.searching)
tool.s_tree.selection_set("0"); check("copy path", tool.copy_path() and tool.clipboard_get() == str(T / "a.txt"))
check("show in folder opens the containing folder", tool.show_selected() and opened[-1] == str(T))
tool.s_tree.selection_remove(tool.s_tree.selection()); check("nothing picked", tool.copy_path() is False and tool.show_selected() is False)
# stop mid-search with a slow searcher
def slow(q, cancel=None, progress=None, limit=0):
    for i in range(1000):
        if cancel.is_set(): return
        time.sleep(.01)
        yield {"path": str(T / f"f{i}"), "name": f"f{i}", "size": 1, "mtime": 0, "line": 0, "snippet": "", "is_dir": False}
real = et.ExplorerTools.searcher; et.ExplorerTools.searcher = staticmethod(slow)
tool.start_search(); until(lambda: len(tool.s_tree.get_children()) > 0, 5); check("shows results as they arrive", tool.searching and len(tool.s_tree.get_children()) > 0 and tool.search_btn.cget("text") == "Stop")
n0 = len(tool.s_tree.get_children()); check("second start ignored", tool.start_search() is False)
tool.toggle_search(); check("stop works", until(lambda: not tool.searching) and "Stopped" in tool.s_label.cget("text") and tool.search_btn.cget("text") == "Search", tool.s_label.cget("text"))
def broken(q, **k):
    raise OSError("disk gone"); yield
et.ExplorerTools.searcher = staticmethod(broken); tool.start_search(); until(lambda: not tool.searching)
check("search failure is friendly", "problem" in tool.s_label.cget("text") and tool.search_btn.cget("text") == "Search")
et.ExplorerTools.searcher = real
# ---- encryptor
(T / "secret.txt").write_text("top secret")
tool.e_path.set(str(T / "secret.txt")); pump(.1)
check("lock mode", tool.e_btn.cget("text") == "Lock" and str(tool.pw2_entry.cget("state")) == "normal" and "original" in tool.remove_check.cget("text"))
tool.e_pw.set(""); check("needs password", tool.run_crypto() is False and "Type a password" in tool.e_status.cget("text"))
tool.e_pw.set("abc"); tool.e_pw2.set("abc"); check("short password", tool.run_crypto() is False and "at least" in tool.e_status.cget("text"))
tool.e_pw.set("correct horse"); tool.e_pw2.set("different"); check("mismatch", tool.run_crypto() is False and "not the same" in tool.e_status.cget("text"))
check("strength meter", tool.strength_label.cget("text") in ("Good", "Strong", "Okay") and float(tool.strength.cget("value")) >= 2)
tool.e_pw.set("a"); check("weak label", tool.strength_label.cget("text") == "Weak"); tool.e_pw.set("")
check("meter empty", tool.strength_label.cget("text") == "" and float(tool.strength.cget("value")) == 0)
tool.show_pw.set(True); tool._e_show(); check("show password", tool.pw_entry.cget("show") == ""); tool.show_pw.set(False); tool._e_show(); check("hide password", tool.pw_entry.cget("show") != "")
tool.e_path.set(str(T / "missing.txt")); check("missing path", tool.run_crypto() is False and "Pick the file" in tool.e_status.cget("text")); tool.e_path.set(str(T / "secret.txt"))
# fast KDF for the test: wrap engine with low cost
orig_lock, orig_unlock = le.lock, le.unlock
removed = []
et.ExplorerTools.locker = staticmethod(lambda *a, **k: orig_lock(*a, log_n=10, **k))
et.ExplorerTools.remover = staticmethod(lambda p: (removed.append(p), os.remove(p) if os.path.isfile(p) else None)[0] or True)
tool.e_pw.set("correct horse"); tool.e_pw2.set("correct horse"); tool.remove_var.set(False)
check("lock without removal needs no confirm", (asked.clear(), tool.run_crypto())[1] is True and until(lambda: not tool.working) and (T / "secret.txt.tbxlock").exists() and (T / "secret.txt").exists() and asked == [] and removed == [])
check("status, fields cleared, path now the locked file", "Locked:" in tool.e_status.cget("text") and tool.e_pw.get() == "" and tool.e_pw2.get() == "" and tool.e_path.get().endswith(".tbxlock"), tool.e_status.cget("text"))
check("unlock mode shown", tool.e_btn.cget("text") == "Unlock" and str(tool.pw2_entry.cget("state")) == "disabled" and "locked file" in tool.remove_check.cget("text"))
(T / "secret.txt").unlink()
tool.e_pw.set("wrong password"); check("wrong password message", tool.run_crypto() is True and until(lambda: not tool.working) and "wrong" in tool.e_status.cget("text") and not (T / "secret.txt").exists(), tool.e_status.cget("text"))
tool.e_pw.set(""); check("unlock needs password", tool.run_crypto() is False and "Type the password" in tool.e_status.cget("text"))
tool.e_pw.set("correct horse"); check("unlock works", tool.run_crypto() is True and until(lambda: not tool.working) and (T / "secret.txt").read_text() == "top secret" and "Opened:" in tool.e_status.cget("text"), tool.e_status.cget("text"))
# lock with removal: confirm first
answer["v"] = False; tool.e_path.set(str(T / "sub")); tool.e_pw.set("correct horse"); tool.e_pw2.set("correct horse"); tool.remove_var.set(True)
check("removal asks first, declined does nothing", (asked.clear(), tool.run_crypto())[1] is False and "Recycle Bin" in asked[0][1] and not (T / "sub.tbxlock").exists())
answer["v"] = True; check("folder lock + original removed", tool.run_crypto() is True and until(lambda: not tool.working) and (T / "sub.tbxlock").exists() and removed[-1] == str(T / "sub") and "Recycle Bin" in tool.e_status.cget("text"), tool.e_status.cget("text"))
# remover failing -> original kept and said so
et.ExplorerTools.remover = staticmethod(lambda p: False)
(T / "keep.txt").write_text("k"); tool.e_path.set(str(T / "keep.txt")); tool.e_pw.set("correct horse"); tool.e_pw2.set("correct horse")
tool.run_crypto(); until(lambda: not tool.working)
check("original kept when it can't be recycled", (T / "keep.txt").exists() and "left where it is" in tool.e_status.cget("text"), tool.e_status.cget("text"))
# cancel
def slow_lock(src, pw, remover=None, cancel=None, progress=None):
    for i in range(500):
        if cancel.is_set(): raise le.Cancelled("Stopped.")
        progress(i, 500); time.sleep(.01)
    return {"output": "x", "removed": False, "kept_reason": ""}
et.ExplorerTools.locker = staticmethod(slow_lock)
(T / "c.txt").write_text("c"); tool.e_path.set(str(T / "c.txt")); tool.e_pw.set("correct horse"); tool.e_pw2.set("correct horse"); tool.remove_var.set(False)
tool.run_crypto(); pump(.3)
check("busy state and progress", tool.working and str(tool.e_btn.cget("state")) == "disabled" and str(tool.e_cancel.cget("state")) == "normal" and float(tool.e_progress.cget("value")) > 0)
check("second run ignored", tool.run_crypto() is False)
tool.stop_crypto(); check("stop", until(lambda: not tool.working) and "Stopped" in tool.e_status.cget("text") and str(tool.e_btn.cget("state")) == "normal" and str(tool.e_cancel.cget("state")) == "disabled")
et.ExplorerTools.locker = staticmethod(lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
tool.run_crypto(); until(lambda: not tool.working); check("unexpected error is friendly", "did not work" in tool.e_status.cget("text") and "boom" not in tool.e_status.cget("text"))
# ---- settings
tool.s_flags["hidden"].set(True); tool.remove_var.set(False); tool.save()
cfg = core.load_config().get("explorertools", {})
check("settings saved, no password anywhere", cfg.get("hidden") is True and cfg.get("remove_original") is False and "correct horse" not in str(core.load_config()))
tool.destroy()
t2 = et.ExplorerTools(root, lambda: None); pump(.2)
check("settings restored", t2.s_flags["hidden"].get() is True and t2.remove_var.get() is False)
t2.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
