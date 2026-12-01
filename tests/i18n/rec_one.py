import os, sys, tempfile, time, json
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import killswitch as ks, launcher, i18n, registry
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
from tkinter import messagebox
for n in ("showinfo", "showwarning", "showerror", "askyesno", "askokcancel"):
    setattr(messagebox, n, lambda *a, **k: False)
rec = i18n.start_recording()
root = tk.Tk(); root.geometry("1250x900+0+0")
app = launcher.Launcher(root)
def pump(t):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
pump(.5)
eid = sys.argv[1]
entry = next(e for e in registry.TOOLS if e.get("id", e["name"]) == eid)
try:
    app.open_entry(entry); pump(1.2)
    tabs = registry.TAB_ENTRIES.get(eid) or {}
    for k in tabs:
        try:
            app.open_tool_tab(eid, k); pump(.6)
        except Exception as e:
            print("tab err", k, e, file=sys.stderr)
except Exception as e:
    print("open err", e, file=sys.stderr)
json.dump(sorted(rec), open(sys.argv[2], "w"))
os._exit(0)
