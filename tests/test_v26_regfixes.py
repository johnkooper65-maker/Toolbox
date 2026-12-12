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

tool = rx.RegistryExplorerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
tabs = [tool.notebook.tab(i, "text").strip() for i in tool.notebook.tabs()]
check("Quick fixes is the first tab, Registry the second, Startup the third", tabs == ["Quick fixes", "Registry", "Startup"], tabs)
check("the Quick fixes tab is the one showing", tool.notebook.index(tool.notebook.select()) == 0)
check("at least 35 quick fixes now, each with a row", len(re_.QUICK_FIXES) >= 35 and len(tool.fix_rows) == len(re_.QUICK_FIXES))
check("all of them listed", tool.filter_fixes() == len(re_.QUICK_FIXES))
tool.fix_filter.set("mouse"); pump(.1)
vis = [i for i, c in tool.fix_cards.items() if c.winfo_manager()]
check("filter shows only matches", "raw_mouse" in vis and "bing" not in vis and 0 < len(vis) < 6, vis)
tool.fix_filter.set("zzzz"); pump(.1); check("nothing matches: nothing shown", not [i for i, c in tool.fix_cards.items() if c.winfo_manager()])
tool.fix_filter.set("copilot"); pump(.1); check("two words / partial", len([i for i, c in tool.fix_cards.items() if c.winfo_manager()]) >= 2)
tool.fix_filter.set(""); pump(.1)
order = [i for i in re_.QUICK_FIXES]
packed = [c for c in tool.fix_holder.pack_slaves()]
check("clearing the filter restores all rows in the original order", len(packed) == len(re_.QUICK_FIXES) and packed == [tool.fix_cards[f["id"]] for f in re_.QUICK_FIXES])
for fid in ("dark_mode", "raw_mouse", "no_sticky_prompt", "desktop_this_pc", "no_copilot"):
    check(f"{fid} on and off", tool.toggle_fix(fid) and tool.fix_rows[fid]["state"].cget("text") == "On" and tool.toggle_fix(fid) and tool.fix_rows[fid]["state"].cget("text") == "Off")
tool.toggle_fix("raw_mouse"); check("mouse values are strings", mem.get("HKEY_CURRENT_USER", "Control Panel\\Mouse", "MouseSpeed") == ("REG_SZ", "0"))
tool.undo_last(); check("undo puts the mouse back", tool.fix_rows["raw_mouse"]["state"].cget("text") == "Off")
tool.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
