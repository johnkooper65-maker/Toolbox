"""SpicyChat: the real launcher, the real password prompt: typing the code opens the hidden tool, and it stays open after a restart."""
import os, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from pathlib import Path
from toolbox_app import core, launcher, achievements, killswitch as ks, system
from toolbox_app.core import save_config
from toolbox_app.registry import TOOLS
core.DATA_DIR = Path(tempfile.mkdtemp())
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("1250x900+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(a)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
app = launcher.Launcher(root); pump(.5)
entry = [e for e in TOOLS if e["name"] == "SpicyChat"][0]
check("the tool is hidden at first", not app.adult_allowed(entry) and entry not in app.ordered_tools())
def type_code(code):
    def go():
        dlg = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
        entries = []
        def walk(w):
            for c in w.winfo_children():
                if isinstance(c, tk.Entry): entries.append(c)
                walk(c)
        walk(dlg); entries[0].insert(0, code); entries[0].event_generate("<Return>")
    root.after(250, go)
type_code("Sp1cy"); r = ks.ask_password(root, app.apply_theme); pump(.6)
check("the prompt returns False for the code (no admin window)", r is False)
check("the code opens the tool and it appears in the menu", app.adult_allowed(entry) and entry in app.ordered_tools() and system.get_setting("secret_spicychat", False))
check("the other hidden tool is still closed", not system.get_setting("secret_cyoc", False))
check("the setting is saved", core.load_config()["settings"].get("secret_spicychat") is True)
icon = app.tool_icon(entry)
check("the tile has a picture", icon is not None)
check("no Tk callback raised", not errs, errs[:2])
root.destroy()
print("FAILS:", fails)
sys.exit(1 if fails else 0)
