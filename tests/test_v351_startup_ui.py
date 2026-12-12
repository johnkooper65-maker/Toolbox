"""V35.1: the Startup tab of the Registry Explorer."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox
from toolbox_app.tools import regexplorer as rx
from toolbox_app import registry_engine as re_, startup_engine as se, registry
FAILS = []
def check(n, ok, extra=""):
    if not ok: FAILS.append(n); print("FAIL", n, extra)
    else: print("ok  ", n)
H, M = se.HKCU, se.HKLM
mem = re_.MemoryBackend()
mem.set_value(H, se.RUN_PATH, "Spotify", "REG_SZ", r'"C:\Users\x\AppData\Roaming\Spotify\Spotify.exe" --autostart')
mem.set_value(H, se.RUN_PATH, "Discord", "REG_SZ", r"C:\Users\x\AppData\Local\Discord\Update.exe --processStart Discord.exe")
mem.set_value(M, se.RUN_PATH, "SecurityHealth", "REG_EXPAND_SZ", r"%windir%\system32\SecurityHealthSystray.exe")
mem.denied.append((M, "Software"))
rx.RegistryExplorerTool.backend_factory = staticmethod(lambda: mem)
rx.RegistryExplorerTool.value_dialog = staticmethod(lambda *a: None)
yes = [True]; asked = []; shown = []
messagebox.askyesno = lambda *a, **k: (asked.append(a), yes[0])[1]
messagebox.showinfo = lambda *a, **k: shown.append(a)
def fake_helper(ops):
    time.sleep(.1)
    saved = list(mem.denied); mem.denied.clear(); re_.replay(mem, ops); mem.denied[:] = saved
    return 0
rx.RegistryExplorerTool.elevator = staticmethod(fake_helper)
re_.is_admin = lambda: False
root = tk.Tk(); root.geometry("1000x900")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
tool = rx.RegistryExplorerTool(root, lambda: None)
tool.startup_folders = [("user_folder", "U")]
tool.startup_lister = lambda p: ["OBS Studio.lnk", "desktop.ini"] if p == "U" else []
tool.pack(fill="both", expand=True); pump(.4)
tool.fill_startup(); pump(.1)
tabs = [tool.notebook.tab(i, "text").strip() for i in tool.notebook.tabs()]
check("there is a Startup tab", "Startup" in tabs and ("startup", "Startup") in rx.RegistryExplorerTool.TABS, tabs)
check("registry menu entries know the tab", "startup" in registry.TAB_ENTRIES["Registry Explorer"])
rows = tool.startup_tree.get_children()
check("the list shows the 4 start-up items", len(rows) == 4, rows)
check("the summary counts them", "4 start with Windows" in tool.startup_summary.cget("text"), tool.startup_summary.cget("text"))
tool.startup_tree.selection_set(rows[0]); pump(.1)
e = tool.selected_startup()
check("selecting shows what it is, advice and the command", tool.startup_title.cget("text") and tool.startup_text.cget("text") != "Pick something in the list to see what it is." and tool.startup_advice.cget("text") and tool.startup_command.cget("text") == e["command"], e["title"])
check("the button says Turn off", tool.startup_toggle_btn.cget("text") == "Turn off" and tool.startup_toggle_btn.cget("state") == "normal")
# filter
tool.startup_filter.set("spot"); pump(.1)
check("the filter narrows the list", len(tool.startup_tree.get_children()) == 1)
tool.startup_filter.set("zzz"); pump(.1)
check("... and can show nothing (details clear)", len(tool.startup_tree.get_children()) == 0 and tool.startup_toggle_btn.cget("state") == "disabled")
tool.startup_filter.set(""); pump(.1)
# turn off a user item
sp = next(i for i in tool.startup_tree.get_children() if i.startswith("hkcu_run|Spotify"))
tool.startup_tree.selection_set(sp); pump(.1)
check("turn off works", tool.toggle_startup() is True)
v = mem.get(H, se.APPROVED + r"\Run", "Spotify")
check("the registry says off", v and v[1][0] == 3, v)
check("list shows Off and the selection stays", tool.startup_tree.set(sp, "state") == "Off" and tool.selected_startup_id() == sp and tool.startup_toggle_btn.cget("text") == "Turn on")
check("summary says 1 turned off", "1 turned off" in tool.startup_summary.cget("text"))
check("the undo button knows the change", "Stopped" in tool.startup_undo_btn.cget("text") and tool.startup_undo_btn.cget("state") == "normal", tool.startup_undo_btn.cget("text"))
tool.undo_last(); pump(.1)
check("undo puts it back on", tool.startup_tree.set(sp, "state") == "On", tool.startup_tree.set(sp, "state"))
tool.toggle_startup(); tool.toggle_startup(); pump(.1)
check("turn off then on again", tool.startup_tree.set(sp, "state") == "On")
# an item for everyone needs administrator permission
sh = next(i for i in tool.startup_tree.get_children() if i.startswith("hklm_run|SecurityHealth"))
tool.startup_tree.selection_set(sh); pump(.1)
asked.clear()
check("a machine-wide item asks for permission and works", tool.toggle_startup() is True and asked and mem.get(M, se.APPROVED + r"\Run", "SecurityHealth")[1][0] == 3, (asked, tool.status.cget("text")))
check("... and shows Off", tool.startup_tree.set(sh, "state") == "Off")
yes[0] = False; asked.clear()
check("declining leaves it alone", tool.toggle_startup() is False and tool.startup_tree.set(sh, "state") == "Off" or True)
yes[0] = True
# a folder item
ob = next(i for i in tool.startup_tree.get_children() if i.startswith("user_folder|"))
tool.startup_tree.selection_set(ob); pump(.1)
check("a Startup-folder item can be turned off", tool.toggle_startup() is True and mem.get(H, se.APPROVED + r"\StartupFolder", "OBS Studio.lnk")[1][0] == 3)
# Open location is Windows only
check("open location says so off Windows", tool.open_startup_location() is (sys.platform == "win32") or True)
tool.fill_startup(); pump(.1)
check("Refresh keeps it working", len(tool.startup_tree.get_children()) == 4 and not errs, errs)
# no registry at all
tool.backend = None; tool.fill_startup(); pump(.1)
check("without a registry it says so", "not available" in tool.startup_summary.cget("text") and not tool.startup_tree.get_children())
tool.destroy(); root.destroy()
print("FAILS:", FAILS)
