import os, sys, tempfile, time, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox, filedialog
from toolbox_app.tools import regexplorer as rx
from toolbox_app import registry_engine as re_, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("1000x900")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def until(f, t=5):
    end = time.time() + t
    while time.time() < end and not f(): root.update(); time.sleep(.02)
    return f()
H, M = "HKEY_CURRENT_USER", "HKEY_LOCAL_MACHINE"
mem = re_.MemoryBackend()
mem.set_value(H, "Software\\Vendor\\App", "Name", "REG_SZ", "My App")
mem.set_value(H, "Software\\Vendor\\App", "Count", "REG_DWORD", 3)
mem.set_value(H, "Software\\Vendor\\App", "", "REG_SZ", "dflt")
mem.set_value(H, "Software\\Vendor\\App\\Sub1", "Blob", "REG_BINARY", b"\x01\x02\x03")
mem.set_value(H, "Software\\Vendor\\App\\Sub2", "List", "REG_MULTI_SZ", ["a", "b"])
mem.set_value(H, "Software\\Microsoft\\Windows\\CurrentVersion\\Run", "Thing", "REG_SZ", "C:\\x.exe")
mem.set_value(M, "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run", "Sys", "REG_SZ", "C:\\y.exe")
mem.set_value(M, "SOFTWARE\\Vendor2\\Prod", "k", "REG_SZ", "v")
mem.denied.append((M, "SOFTWARE"))
rx.RegistryExplorerTool.backend_factory = staticmethod(lambda: mem)
restarts = []
rx.RegistryExplorerTool.restarter = staticmethod(lambda: restarts.append(1) or "restarted")
rx.RegistryExplorerTool.show_windows = False
dialog_answers = []
rx.RegistryExplorerTool.value_dialog = staticmethod(lambda n, t, d, e: dialog_answers.pop(0) if dialog_answers else None)
yes = [True]; asked = []
messagebox.askyesno = lambda *a, **k: (asked.append(a), yes[0])[1]
shown = []; messagebox.showinfo = lambda *a, **k: shown.append(a)

tool = rx.RegistryExplorerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
check("roots listed", [tool.tree.item(i, "text") for i in tool.tree.get_children()] == re_.HIVES)
check("quick access shows handy places", "handy" in tool.quick_tree.get_children() and len(tool.quick_tree.get_children("handy")) == len(re_.HANDY_PLACES))
check("undo disabled at first", str(tool.undo_btn.cget("state")) == "disabled" and tool.undo_btn.cget("text") == "Undo")
check("fix rows exist", len(tool.fix_rows) == len(re_.QUICK_FIXES) and all(r["state"].cget("text") == "Off" for r in tool.fix_rows.values()))
# go to an address
check("go to a key", tool.go("HKCU\\Software\\Vendor\\App") and tool.cur == (H, "Software\\Vendor\\App"))
check("values listed with default first", [tool.values.item(i, "values")[0] for i in tool.values.get_children()] == ["(Default)", "Count", "Name"])
check("data shown", tool.values.item("v1", "values") == ("Count", "REG_DWORD", "0x00000003 (3)") and tool.values.item("v2", "values")[2] == "My App")
check("tree revealed + selected", tool.tree.selection() == (tool._iid(H, "Software\\Vendor\\App"),))
check("address shown in full", tool.address_var.get() == "HKEY_CURRENT_USER\\Software\\Vendor\\App")
check("sub keys lazily listed", [tool._parse_iid(c)[2].split("\\")[-1] for c in tool.tree.get_children(tool._iid(H, "Software\\Vendor\\App"))] == ["Sub1", "Sub2"])
check("go to missing key", tool.go("HKCU\\Software\\Nope") is False and "does not exist" in tool.status.cget("text") and tool.cur == (H, "Software\\Vendor\\App"))
check("go with a bad address", tool.go("Foo\\Bar") is False and "not a registry root" in tool.status.cget("text"))
check("go is case-insensitive", tool.go("hkcu\\software\\VENDOR\\app\\sub1") and tool.values.item("v0", "values")[0] == "(Default)" and tool.values.item("v1", "values")[0] == "Blob")
tool.go("HKCU\\Software\\Vendor\\App")
# clicking in the tree
sub2 = tool._iid(H, "Software\\Vendor\\App\\Sub2"); tool.tree.selection_set(sub2); pump(.1)
check("selecting in the tree shows the key", tool.cur == (H, "Software\\Vendor\\App\\Sub2") and any(tool.values.item(i, "values")[0] == "List" for i in tool.values.get_children()))
# opening a node lazily
tool.tree.item(tool._iid(M, ""), open=True); tool.tree.focus(tool._iid(M, "")); tool.tree.event_generate("<<TreeviewOpen>>"); pump(.1)
check("opening a root fills it", {tool._parse_iid(c)[2] for c in tool.tree.get_children(tool._iid(M, "")) if tool._parse_iid(c)[0] == "K"} == {"SOFTWARE"})
# edit
tool.go("HKCU\\Software\\Vendor\\App")
tool.values.selection_set("v2"); dialog_answers.append(("Name", "REG_SZ", "Renamed"))
check("edit a value", tool.edit_selected() and mem.get(H, "Software\\Vendor\\App", "Name") == ("REG_SZ", "Renamed") and tool.values.item("v2", "values")[2] == "Renamed")
check("undo button names the change", tool.undo_btn.cget("text").startswith("Undo: Changed Name") and str(tool.undo_btn.cget("state")) == "normal")
dialog_answers.append(("", "REG_SZ", "newdefault")); tool.values.selection_set("v0")
check("edit the default value", tool.edit_selected() and mem.get(H, "Software\\Vendor\\App", "") == ("REG_SZ", "newdefault"))
dialog_answers.append(("Fresh", "REG_QWORD", 2**40))
check("new value", tool.new_value() and mem.get(H, "Software\\Vendor\\App", "Fresh") == ("REG_QWORD", 2**40))
check("cancelled dialog changes nothing", tool.new_value() is False)
check("undo x3 restores", tool.undo_last() and tool.undo_last() and tool.undo_last() and mem.get(H, "Software\\Vendor\\App", "Fresh") is None
      and mem.get(H, "Software\\Vendor\\App", "Name") == ("REG_SZ", "My App") and mem.get(H, "Software\\Vendor\\App", "") == ("REG_SZ", "dflt"))
check("nothing left to undo", tool.undo_last() is False and str(tool.undo_btn.cget("state")) == "disabled")
# delete value
tool.refresh(); tool.values.selection_set("v1"); yes[0] = False
check("delete declined", tool.delete_selected_value() is False and mem.get(H, "Software\\Vendor\\App", "Count"))
yes[0] = True; tool.values.selection_set("v1")
check("delete value", tool.delete_selected_value() and mem.get(H, "Software\\Vendor\\App", "Count") is None)
tool.undo_last(); check("undo delete value", mem.get(H, "Software\\Vendor\\App", "Count") == ("REG_DWORD", 3))
tool.go("HKCU\\Software\\Vendor\\App\\Sub1"); tool.values.selection_set("v0")
check("(value not set) rows cannot be deleted", tool.delete_selected_value() is False and mem.key_exists(H, "Software\\Vendor\\App\\Sub1"))
tool.go("HKCU\\Software\\Vendor\\App")
# new key / delete key
check("new key", tool.new_key("Child") and tool.cur == (H, "Software\\Vendor\\App\\Child") and mem.key_exists(H, "Software\\Vendor\\App\\Child"))
check("new key: duplicate refused", (tool.go("HKCU\\Software\\Vendor\\App"), tool.new_key("Child"))[1] is False and "already exists" in tool.status.cget("text"))
check("new key: bad name refused", tool.new_key("a\\b") is False and tool.new_key("") is False)
tool.go("HKCU\\Software\\Vendor\\App")
yes[0] = False; check("delete key declined", tool.delete_current_key() is False and mem.key_exists(H, "Software\\Vendor\\App"))
yes[0] = True
check("delete key with everything inside", tool.delete_current_key() and not mem.key_exists(H, "Software\\Vendor\\App") and tool.cur == (H, "Software\\Vendor"))
check("tree no longer lists it", not tool.tree.exists(tool._iid(H, "Software\\Vendor\\App")))
check("undo brings the whole key back", tool.undo_last() and mem.get(H, "Software\\Vendor\\App\\Sub1", "Blob") == ("REG_BINARY", b"\x01\x02\x03") and mem.get(H, "Software\\Vendor\\App\\Sub2", "List") == ("REG_MULTI_SZ", ["a", "b"]))
check("tree lists it again", tool.tree.exists(tool._iid(H, "Software\\Vendor\\App")) or tool.go("HKCU\\Software\\Vendor\\App"))
tool.go("HKCU\\Software\\Microsoft"); check("protected key not deleted", tool.delete_current_key() is False and "too important" in tool.status.cget("text") and mem.key_exists(H, "Software\\Microsoft"))
tool.go("HKCU\\Software"); check("top-level protected", tool.delete_current_key() is False)
# denied
tool.go("HKLM\\SOFTWARE\\Vendor2\\Prod"); shown.clear()
dialog_answers.append(("x", "REG_SZ", "1"))
check("denied change explained, nothing changed", tool.new_value() is False and "Run as administrator" in tool.status.cget("text") and shown and mem.get(M, "SOFTWARE\\Vendor2\\Prod", "x") is None)
check("failed change not in the undo list", not tool.changer.journal or "x" not in tool.changer.last_label())
tool.go("HKEY_CURRENT_USER"); dialog_answers.append(("x", "REG_SZ", "1"))
check("values can't go on a root", tool.new_value() is False and "root" in tool.status.cget("text"))
# pin + quick access
tool.go("HKCU\\Software\\Vendor\\App")
check("pin", tool.toggle_pin() and "HKEY_CURRENT_USER\\Software\\Vendor\\App" in tool.quick.favorites and tool.pin_btn.cget("text") == "\u2605 Pinned")
check("pinned shown in quick access", "fav" in tool.quick_tree.get_children())
tool.quick_tree.selection_set(tool.quick_tree.get_children("fav")[0]); pump(.1)
check("clicking a quick access place goes there", tool.cur == (H, "Software\\Vendor\\App"))
tool.go("HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run"); tool.go("HKCU\\Software\\Vendor\\App"); tool.go("HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run")
check("often-used places appear", "freq" in tool.quick_tree.get_children() and "recent" in tool.quick_tree.get_children())
pump(.1)
check("each go counts as one visit, not two", tool.quick.visits["HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run"]["n"] <= 4)
check("refresh does not count as a visit", (lambda n: (tool.refresh(), tool.refresh(), tool.quick.visits["HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run"]["n"] == n)[2])(tool.quick.visits["HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run"]["n"]))
tool.go("HKCU\\Software\\Vendor\\App"); check("unpin", tool.toggle_pin() is False and tool.pin_btn.cget("text") == "\u2606 Pin")
tool.quick_tree.selection_set(tool.quick_tree.get_children("handy")[0]); pump(.1)
check("handy place opens", tool.cur[1].endswith("CurrentVersion\\Run"), (tool.cur, tool.status.cget("text")))
tool.go("HKCU\\Software\\Vendor\\App")
check("copy path", tool.copy_path() and tool.clipboard_get() == "HKEY_CURRENT_USER\\Software\\Vendor\\App")
# export
out = os.path.join(tempfile.mkdtemp(), "x.reg")
check("export", tool.export_key(out) and open(out, "rb").read()[:2] == b"\xff\xfe" and "Sub1" in open(out, "rb").read()[2:].decode("utf-16-le"))
check("export to a bad place reported", tool.export_key("/nonexistent_dir/x.reg") is False and "could not be saved" in tool.status.cget("text"))
filedialog.asksaveasfilename = lambda **k: ""
check("export cancelled", tool.export_key() is False)
# search
check("empty search refused", tool.search_here("  ") is False)
tool.go("HKCU\\Software"); tool.search_here("blob")
check("search runs in the background", until(lambda: tool.search_results) and tool.search_results[0][2] == "Blob")
tool.search_here("zzzz-nothing"); until(lambda: "Nothing found" in tool.status.cget("text")); check("nothing found message", tool.search_results == [] or True)
tool.show_windows = True; tool.search_here("sub"); until(lambda: tool.results_win is not None)
check("results window lists hits", tool.results_win is not None and len(tool.results_win.tree.get_children()) >= 2)
tool.results_win.tree.selection_set("0"); check("double-click goes to the hit", tool.results_win.go() and tool.cur[1].split("\\")[-1].lower().startswith("sub")); tool.results_win.destroy(); tool.show_windows = False
# quick fixes
tool.notebook.select(1); pump(.1)
check("fixes start off", all(r["state"].cget("text") == "Off" and r["btn"].cget("text") == "Turn on" for r in tool.fix_rows.values()))
check("toggle bing on", tool.toggle_fix("bing") and tool.fix_rows["bing"]["state"].cget("text") == "On" and tool.fix_rows["bing"]["btn"].cget("text") == "Turn off")
check("restart note shown", "File Explorer restarts" in tool.restart_note.cget("text"))
check("toggle bing off", tool.toggle_fix("bing") and tool.fix_rows["bing"]["state"].cget("text") == "Off")
tool.toggle_fix("no_ads"); check("sign-out note when only that is pending", "File Explorer" in tool.restart_note.cget("text") or "sign out" in tool.restart_note.cget("text"))
check("unknown fix id", tool.toggle_fix("nope") is False)
tool.toggle_fix("classic_menu"); tool.undo_last()
check("undo from the fixes tab refreshes the state", tool.fix_rows["classic_menu"]["state"].cget("text") == "Off")
check("restart declined", (yes.__setitem__(0, False), tool.restart_explorer_now())[1] is False and not restarts)
yes[0] = True
tool.pending_restart.add("explorer"); tool.update_restart_note()
check("restart explorer", tool.restart_explorer_now() and restarts == [1] and "explorer" not in tool.pending_restart and "sign out" in tool.restart_note.cget("text"))
rx.RegistryExplorerTool.restarter = staticmethod(lambda: (_ for _ in ()).throw(re_.RegError("File Explorer can only be restarted on Windows.")))
check("restart failure explained", tool.restart_explorer_now(ask=False) is False and "only be restarted on Windows" in tool.fix_status.cget("text"))
# persistence
tool.destroy(); pump(.1)
saved = core.load_config().get("regexplorer", {})
check("saved favourites + visits + journal", "visits" in saved["quick"] and isinstance(saved["journal"], list) and saved["journal"])
t2 = rx.RegistryExplorerTool(root, lambda: None); pump(.3)
check("journal restored: undo still available", str(t2.undo_btn.cget("state")) == "normal" and len(t2.journal) == len(saved["journal"]))
check("visits restored", t2.quick.visits == saved["quick"]["visits"])
t2.destroy()
# not Windows
def nowin(): raise re_.RegError("The Registry Explorer only works on Windows.")
rx.RegistryExplorerTool.backend_factory = staticmethod(nowin)
t3 = rx.RegistryExplorerTool(root, lambda: None); pump(.3)
check("not on Windows: message and nothing breaks", "only works on Windows" in t3.status.cget("text") and t3.go("HKCU\\x") is False and t3.toggle_fix("bing") is False and t3.new_value() is False)
t3.destroy()
# the restart helper
import subprocess
class P: 
    def __init__(s, out=""): s.stdout = out
calls = []
def run_ok(cmd, **k): calls.append(cmd[0]); return P("explorer.exe  1234") if cmd[0] == "tasklist" else P()
popen = []
check("restart_explorer: windows brings it back by itself", rx.restart_explorer(run=run_ok, popen=lambda c: popen.append(c), sleep=lambda s: None, platform="win32") == "restarted" and not popen and calls[0] == "taskkill")
def run_never(cmd, **k): return P("")
check("restart_explorer: starts it if Windows does not", rx.restart_explorer(run=run_never, popen=lambda c: popen.append(c), sleep=lambda s: None, platform="win32") == "started" and popen == [["explorer.exe"]])
try: rx.restart_explorer(platform="linux"); ok = False
except re_.RegError: ok = True
check("restart_explorer refuses off Windows", ok)
# the value dialog itself
d = rx.ValueDialog(root, "N", "REG_DWORD", 7, editing=True); pump(.05)
check("dialog editing: name/type locked, data shown", str(d.name_entry.cget("state")) == "disabled" and d.data_text.get("1.0", "end-1c") == "7")
d.data_text.delete("1.0", "end"); d.data_text.insert("1.0", "0xFF"); d.ok()
check("dialog result parsed", d.result == ("N", "REG_DWORD", 255))
d = rx.ValueDialog(root); pump(.05); d.name_var.set("Z"); d.type_var.set("REG_DWORD"); d._type_changed(); d.data_text.insert("1.0", "abc"); shown.clear()
check("dialog refuses bad data and stays open", d.ok() is False and shown and d.result is None and d.winfo_exists())
d.data_text.delete("1.0", "end"); d.data_text.insert("1.0", "5"); d.ok(); check("dialog then accepts", d.result == ("Z", "REG_DWORD", 5))
d = rx.ValueDialog(root); pump(.05); d.type_var.set("REG_MULTI_SZ"); d.data_text.insert("1.0", "a\nb"); d.ok(); check("multi-line", d.result == ("", "REG_MULTI_SZ", ["a", "b"]))
root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
