"""V30 small items: updater temp cleanup, open in main menu."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["APPDATA"] = home + "/AppData"
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import update, launcher, system
from toolbox_app.core import save_config
messagebox.showinfo = lambda *a, **k: None; messagebox.askyesno = lambda *a, **k: True

# ---- updater temp files
t = Path(tempfile.mkdtemp())
for n in ("toolbox_update_aaa", "toolbox_update_bbb", "toolbox_uninstall_ccc", "other_dir"):
    (t / n).mkdir(); (t / n / "Toolbox Setup.exe").write_bytes(b"x" * 1000)
(t / "toolbox_update_file").write_text("not a folder")
r = update.cleanup_temp(keep=[t / "toolbox_update_bbb"], temp=t)
check("old installers removed", not (t / "toolbox_update_aaa").exists() and not (t / "toolbox_uninstall_ccc").exists())
check("kept folder and others stay", (t / "toolbox_update_bbb").exists() and (t / "other_dir").exists() and (t / "toolbox_update_file").exists())
check("count and bytes", r == (2, 2000), r)
check("missing temp folder is fine", update.cleanup_temp(temp=t / "nope") == (0, 0))
# a failing download removes its folder
tmp = Path(tempfile.mkdtemp()); orig = tempfile.mkdtemp
tempfile.mkdtemp = lambda prefix="": orig(prefix=prefix, dir=tmp)
class Info: sha256 = ""; asset_url = "http://x"; size = 1; tag = "v1"
def boom(info, path, progress, cancelled): raise update.UpdateError("boom")
update._download_once = boom; update.time.sleep = lambda s: None
try: update.download(Info, lambda *a: None, lambda: False)
except update.UpdateError: pass
check("failed download leaves no folder", not any(tmp.iterdir()), list(tmp.iterdir()))
def cancel(info, path, progress, cancelled): raise update.UpdateError("cancelled")
update._download_once = cancel
try: update.download(Info, lambda *a: None, lambda: True)
except update.UpdateError as e: check("cancel message kept", str(e) == "cancelled")
check("cancelled download leaves no folder", not any(tmp.iterdir()))
tempfile.mkdtemp = orig

# ---- open in the main menu
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1000x700")
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.004)
app = launcher.Launcher(root); pump(.5)
check("on by default", app.open_in_menu_enabled())
app.open_entry(app.entry_by_id("Dice & Coin")); pump(.5)
tool = app.tool
check("tool on screen", tool is not None)
root.withdraw(); pump(.2)
app.show_window(); pump(.3)
check("plain show_window keeps the tool", app.tool is tool)
root.withdraw(); pump(.2)
app.show_window(to_menu=True); pump(.5)
check("reopened from tray: main menu", app.tool is None, app.tool)
check("the tool keeps running behind the menu", "Dice & Coin" in app.kept and app.kept["Dice & Coin"] is tool and tool.winfo_exists())
app.open_entry(app.entry_by_id("Dice & Coin")); pump(.4)
check("and comes back as it was", app.tool is tool)
system.set_setting("open_in_menu", False)
root.withdraw(); pump(.2); app.show_window(to_menu=True); pump(.3)
check("setting off: stays in the tool", app.tool is tool)
system.set_setting("open_in_menu", True)
root.deiconify(); pump(.2); app.show_window(to_menu=True); pump(.3)
check("window was already visible: nothing changes", app.tool is tool)
app.show_menu(); pump(.3)
app.show_menu(); app.open_entry(app.entry_by_id("Dice & Coin")); pump(.4)
orig = type(app).layout
type(app).layout = property(lambda self: "workspace")
check("workspace: no return", app.return_to_menu() is False and app.tool is not None)
type(app).layout = orig
print("ALL OK" if not fails else f"FAILED: {fails}")
root.destroy()
