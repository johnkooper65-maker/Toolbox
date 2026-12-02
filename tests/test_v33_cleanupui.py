"""33.0: Explorer Tools > Cleanup tab."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
base = tempfile.mkdtemp()
os.environ["TEMP"] = os.path.join(base, "temp"); os.environ["TMP"] = os.environ["TEMP"]
os.environ["LOCALAPPDATA"] = os.path.join(base, "local"); os.environ["SystemRoot"] = os.path.join(base, "win"); os.environ["ProgramData"] = os.path.join(base, "pd")
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app import launcher, killswitch as ks, registry, cleanup_engine as ce
from toolbox_app.tools import cleanuptab as ct, explorertools as et
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
def mk(p, size, age_h=100):
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(b"x" * size)
    t = time.time() - age_h * 3600; os.utime(p, (t, t))
t = os.environ["TEMP"]; mk(os.path.join(t, "a.tmp"), 4000); mk(os.path.join(t, "b", "c.tmp"), 1000); mk(os.path.join(t, "new.tmp"), 7, age_h=1)
wu = os.path.join(os.environ["SystemRoot"], "SoftwareDistribution", "Download"); mk(os.path.join(wu, "u.cab"), 9000)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1100x850+0+0")
app = launcher.Launcher(root)
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
def pump_until(f, t=10):
    e = time.time() + t
    while time.time() < e and not f(): root.update(); time.sleep(.02)
    return f()
pump(.8)
check("tab listed", ("cleanup", "Cleanup") in et.ExplorerTools.TABS and "cleanup" in registry.TAB_ENTRIES["Explorer Tools"])
check("its saved setting is cleared with Explorer Tools' settings", "cleanup" in registry.TOOL_SETTINGS["Explorer Tools"])
ct.CleanupTab.admin_check = staticmethod(lambda: False)
ct.CleanupTab.bin_size = staticmethod(lambda: (3, 5000))
emptied = []; ct.CleanupTab.bin_emptier = staticmethod(lambda: emptied.append(1) or True)
app.open_tool_tab("Explorer Tools", "cleanup"); pump(.4)
tool = app._opened_tool; tab = tool.cleanup_tab
check("selected tab is Cleanup", tool.selected_tab_id() == "cleanup" and isinstance(tab, ct.CleanupTab))
check("the lines are listed", tab.tree.exists("user_temp") and tab.tree.exists("win_update"))
check("recommended ones are ticked, optional ones not", "user_temp" in tab.ticked and "win_logs" not in tab.ticked)
check("Clean is disabled before a scan", str(tab.clean_btn.cget("state")) == "disabled")
check("Recycle Bin line shows", "3 items" in tab.bin_label.cget("text"))
check("a clean before scanning is refused", tab.clean_ticked() is False)
check("scan runs", tab.start_scan() and tab.busy)
check("scan finishes", pump_until(lambda: not tab.busy and tab.found))
check("the sizes show", tab.tree.set("user_temp", "size") == "4.9 KB" and tab.tree.set("user_temp", "files") == "2", (tab.tree.set("user_temp", "size"), tab.tree.set("user_temp", "files")))
check("recent file is mentioned", "1 recent" in tab.tree.set("user_temp", "note"))
check("admin line says so", "administrator" in tab.tree.set("win_update", "note"))
check("nothing removed by scanning", os.path.exists(os.path.join(t, "a.tmp")))
check("Clean enabled now", str(tab.clean_btn.cget("state")) == "normal")
check("the admin line is not offered for cleaning when not admin", all(c.id != "win_update" for c in tab.runnable()))
# untick / tick
tab.toggle("user_temp"); check("unticking works", "user_temp" not in tab.ticked and str(tab.clean_btn.cget("state")) == "disabled")
check("the choice is saved", "user_temp" not in load_config()["cleanup"]["ticked"])
tab.toggle("user_temp")
asked = []
ct.CleanupTab.confirm = staticmethod(lambda title, text, parent: (asked.append(text), False)[1])
check("declined: nothing deleted", tab.clean_ticked() is False and os.path.exists(os.path.join(t, "a.tmp")) and "4.9 KB" in asked[0] and "Temporary files (your account)" in asked[0], asked)
ct.CleanupTab.confirm = staticmethod(lambda title, text, parent: True)
check("confirmed clean starts", tab.clean_ticked() is True and tab.busy)
check("cleaning finishes (and rescans)", pump_until(lambda: not tab.busy and tab.status.cget("text").startswith(("0", "No", "Freed")) is not None) and pump_until(lambda: not os.path.exists(os.path.join(t, "a.tmp"))))
pump_until(lambda: not tab.busy)
check("old removed, recent kept, folder kept", not os.path.exists(os.path.join(t, "a.tmp")) and not os.path.exists(os.path.join(t, "b")) and os.path.exists(os.path.join(t, "new.tmp")) and os.path.isdir(t))
check("admin folder untouched", os.path.exists(os.path.join(wu, "u.cab")))
check("after the rescan nothing old is left", tab.found["user_temp"]["files"] == 0)
# as admin
ct.CleanupTab.admin_check = staticmethod(lambda: True)
tab.start_scan(); pump_until(lambda: not tab.busy and tab.found); pump(.2)
check("admin line becomes cleanable", any(c.id == "win_update" for c in tab.runnable()) and "administrator" not in tab.tree.set("win_update", "note"), tab.tree.set("win_update", "note"))
# recycle bin
asked.clear(); ct.CleanupTab.confirm = staticmethod(lambda title, text, parent: (asked.append(text), False)[1])
check("bin: declined does nothing", tab.empty_bin() is False and not emptied and "can't be undone" in asked[0])
ct.CleanupTab.confirm = staticmethod(lambda title, text, parent: True)
check("bin: confirmed empties", tab.empty_bin() is True and emptied)
# stop during scan, leaving
def slow(cancel=None, progress=None, admin=None):
    for _ in range(300):
        if cancel.is_set(): raise ce.Cancelled("Stopped.")
        time.sleep(.02)
    return {}
ct.CleanupTab.scanner = staticmethod(slow)
tab.start_scan(); pump(.3); ev = tab.cancel
tab.toggle_scan(); check("Stop cancels", ev.is_set()); pump_until(lambda: not tab.busy)
check("says stopped", tab.status.cget("text") == "Stopped.", tab.status.cget("text"))
tab.start_scan(); pump(.3); ev = tab.cancel
tool.go_back(); pump(.3)
check("leaving cancels the scan", ev.is_set())
app.open_tool_tab("Explorer Tools", "cleanup"); pump(.3); tool = app._opened_tool
tool.apply_locks({"cleanup": "Fixing"}); pump(.1)
check("the tab can be locked", tool._tab_locks.get("cleanup") == "Fixing")
root.destroy(); print("FAILS:", fails); sys.exit(1 if fails else 0)
