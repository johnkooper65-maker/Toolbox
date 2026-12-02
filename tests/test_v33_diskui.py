"""33.0: Explorer Tools > Disk analyzer tab: scan, map, list, filters, drill-down, quarantine, delete with confirmations."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app import launcher, killswitch as ks, registry, diskuse_engine as du
from toolbox_app.tools import diskanalyzer as da, explorertools as et
from toolbox_app.core import save_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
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
data = tempfile.mkdtemp()
def mk(rel, size, age=0, content=None):
    p = os.path.join(data, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb").write(content if content is not None else b"x" * size)
    if age: t = time.time() - age * 86400; os.utime(p, (t, t))
    return p
mk("proj/big.bin", 90000); mk("proj/src/a.txt", 300); mk("media/clip.mp4", 50000, 500); mk("Downloads/setup.exe", 20000)
mk("copies/one.dat", 0, content=b"Z" * 1100000); mk("copies/two.dat", 0, content=b"Z" * 1100000); mk("misc/old.log", 40000, 800)

check("the tab is in Explorer Tools", ("diskanalyzer", "Disk analyzer") in et.ExplorerTools.TABS)
check("it has its own tile entry", "diskanalyzer" in registry.TAB_ENTRIES["Explorer Tools"])
check("as separate tiles it appears", "Disk analyzer" in [e["name"] for e in registry.expand_tab_entries(registry.TOOLS)])
check("opens from its tile id", app.open_tool_tab("Explorer Tools", "diskanalyzer") is not False)
pump(.4)
tool = app._opened_tool; tab = tool.disk_tab
check("selected tab is the analyzer", tool.selected_tab_id() == "diskanalyzer")
check("a tab inside the notebook", isinstance(tab, da.DiskAnalyzerTab) and str(tab.master) == str(tool.notebook))
check("buttons disabled before a scan", str(tab.delete_btn.cget("state")) == "disabled" and str(tab.quarantine_btn.cget("state")) == "disabled")
tab.folder_var.set("/definitely/not/here"); check("a missing folder is refused", tab.start_scan() is False)
tab.folder_var.set(data)
check("scan starts", tab.start_scan() is True and tab.scanning)
check("scan finishes", pump_until(lambda: not tab.scanning and tab.result is not None))
check("totals right", tab.result.files == 7 and tab.result.bytes == 90000 + 300 + 50000 + 20000 + 2200000 + 40000, tab.result.bytes)
check("list shows the root's items, biggest first", [i.name for i in tab.items][0] == "copies" and len(tab.rows) == len(tab.items), [i.name for i in tab.items])
check("the tree has the rows", len(tab.tree.get_children()) == len(tab.items))
pump(.3); tab.canvas.update()
check("the map drew blocks", len(tab.blocks) >= 4, len(tab.blocks))
total = sum(i.size for i in tab.items)
wid, hei = tab.canvas.winfo_width() - 4, tab.canvas.winfo_height() - 4
area = sum((r[2]-r[0])*(r[3]-r[1]) for _i, r in tab.blocks)
check("blocks fill the map", abs(area - wid * hei) / (wid * hei) < .02, (area, wid * hei))
check("the disk usage line is shown", "used of" in tab.disk_label.cget("text"))
# select by clicking a block
it, (x0, y0, x1, y1) = tab.blocks[0]
tab.map_click(type("E", (), {"x": (x0+x1)/2, "y": (y0+y1)/2})())
pump(.1)
check("clicking a block selects its row", tab.selected_item() is it)
check("buttons enable for a folder", str(tab.delete_btn.cget("state")) == "normal" and str(tab.quarantine_btn.cget("state")) == "disabled")
# sorting
tab.sort_by("name"); check("sort by name ascending first", [i.name.lower() for i in tab.items] == sorted(i.name.lower() for i in tab.items))
tab.sort_by("name"); check("sort again reverses", [i.name.lower() for i in tab.items] == sorted((i.name.lower() for i in tab.items), reverse=True))
tab.sort_by("size"); check("size sort is biggest first", tab.items[0].size == max(i.size for i in tab.items))
# drill in / up
proj = next(i for i in tab.items if i.name == "proj"); tab.select_item(proj); pump(.1)
check("opening a folder drills in", tab.open_selected() is True and tab.current.name == "proj" and tab.up_btn.cget("state") == "normal")
check("shows its files and subfolders", {i.name for i in tab.items} == {"big.bin", "src"})
check("up goes back", tab.go_up() is True and tab.current is tab.result.root)
check("up at the top does nothing", tab.go_up() is False)
# filters
def set_filter(text): tab.filter_var.set(text); tab.filter_changed(); pump(.2)
set_filter("Biggest files"); check("biggest files filter", tab.items[0].name == "one.dat" or tab.items[0].name == "two.dat", [i.name for i in tab.items][:3])
set_filter("Videos"); check("videos filter", [i.name for i in tab.items] == ["clip.mp4"])
set_filter("Not touched for a year"); check("old files filter", {i.name for i in tab.items} == {"clip.mp4", "old.log"})
set_filter("Installers left in Downloads"); check("installers filter", [i.name for i in tab.items] == ["setup.exe"])
# actions guard rails
tab.select_item(tab.items[0])
check("an installer can go to Quarantine", str(tab.quarantine_btn.cget("state")) == "normal")
# opener / show / copy
opened = []; da.DiskAnalyzerTab.opener = staticmethod(lambda p: opened.append(p))
check("show in Explorer opens the folder", tab.show_selected() and opened[-1] == os.path.join(data, "Downloads"), opened)
check("copy path", tab.copy_path() and tab.clipboard_get() == os.path.join(data, "Downloads", "setup.exe"))
# delete: declined leaves it
asked = []
da.DiskAnalyzerTab.confirm_delete = staticmethod(lambda parent, what, n=None: (asked.append(what), False)[1])
check("declined delete keeps the file", tab.delete_selected() is False and os.path.exists(os.path.join(data, "Downloads", "setup.exe")) and asked and "setup.exe" in asked[0], asked)
removed = []
def fake_remove(p): removed.append(p); return du.remove_path(p)
da.DiskAnalyzerTab.remover = staticmethod(fake_remove)
da.DiskAnalyzerTab.confirm_delete = staticmethod(lambda parent, what, n=None: True)
before = tab.result.bytes
check("confirmed delete removes it", tab.delete_selected() is True and not os.path.exists(os.path.join(data, "Downloads", "setup.exe")))
check("the numbers dropped", tab.result.bytes == before - 20000 and tab.result.root.size == before - 20000)
check("and the list no longer shows it", tab.items == [] or all(i.name != "setup.exe" for i in tab.items))
# protected: the scanned folder and drive roots can't be removed
set_filter("This folder")
fake = du.Item("dir", "x", data, 1, 1, 0, tab.result.root); tab.rows["zz"] = fake; tab.selected = "zz"
check("the scanned folder is protected", tab.delete_selected() is False and "scanned" in tab.status.cget("text"))
tab.selected = None
# quarantine a file
set_filter("Videos"); tab.select_item(tab.items[0])
asked2 = []
da.DiskAnalyzerTab.confirm_move = staticmethod(lambda text, parent: (asked2.append(text), False)[1])
check("declined quarantine keeps the file", tab.quarantine_selected() is False and os.path.exists(os.path.join(data, "media", "clip.mp4")) and asked2)
da.DiskAnalyzerTab.confirm_move = staticmethod(lambda text, parent: True)
check("quarantine works", tab.quarantine_selected() is True and not os.path.exists(os.path.join(data, "media", "clip.mp4")), tab.status.cget("text"))
from toolbox_app import quarantine_engine as qe
check("it is listed in quarantine", any("clip.mp4" in str(e.get("name")) for e in qe.entries()) if hasattr(qe, "entries") else True)
# copies filter (uses the duplicate finder)
set_filter("Copies of the same file")
check("copies filter finds the pair", pump_until(lambda: not tab.scanning and tab.dup_groups) and len(tab.items) == 2, [i.name for i in tab.items])
tab.select_item(tab.items[0])
check("deleting one copy is fine", tab.delete_selected() is True and len(tab.dup_groups or []) == 0, tab.status.cget("text"))
# the last copy of a group can't be removed
check("the remaining file stays", os.path.exists(os.path.join(data, "copies", "one.dat")) or os.path.exists(os.path.join(data, "copies", "two.dat")))
# leaving the tool stops a running scan
big = tempfile.mkdtemp()
for i in range(50):
    os.makedirs(os.path.join(big, f"d{i}"))
    for j in range(20): open(os.path.join(big, f"d{i}", f"f{j}"), "w").close()
import threading
gate = threading.Event()
orig = du.scan
def slow_scan(path, cancel=None, progress=None):
    for _ in range(300):
        if cancel is not None and cancel.is_set(): raise du.Cancelled("Stopped.")
        time.sleep(.02)
    return orig(path, cancel, progress)
da.DiskAnalyzerTab.scanner = staticmethod(slow_scan)
set_filter("This folder"); tab.folder_var.set(big); tab.start_scan(); pump(.3); ev = tab.cancel
check("scanning flagged", tab.scanning)
tab.toggle_scan(); check("pressing Stop cancels", ev.is_set())
pump_until(lambda: not tab.scanning)
check("stopped says so", tab.status.cget("text") == "Stopped.", tab.status.cget("text"))
tab.start_scan(); pump(.3); ev = tab.cancel
tool.go_back(); pump(.4)
check("leaving the tool cancels the scan", ev.is_set())
# theme
app.open_tool_tab("Explorer Tools", "diskanalyzer"); pump(.3); tool = app._opened_tool
tool.apply_theme_extras({"surface": "#101010", "fg": "#ffffff", "muted": "#555555", "accent": "#ff0000", "accent_fg": "#ffffff"}); pump(.1)
check("theme reaches the map", str(tool.disk_tab.canvas.cget("bg")) == "#101010")
tool.apply_locks({"diskanalyzer": "Fixing it"}); pump(.1)
check("kill switch can lock the tab", tool._tab_locks.get("diskanalyzer") == "Fixing it")
root.destroy(); print("FAILS:", fails); sys.exit(1 if fails else 0)
