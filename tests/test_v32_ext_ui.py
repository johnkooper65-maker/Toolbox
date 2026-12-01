import sys, time, tkinter as tk
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import launcher, extbridge
from toolbox_app.registry import TOOLS
f = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n, "" if c else extra); (c or f.append(n))
root = tk.Tk(); root.geometry("1000x800+0+0")
app = launcher.Launcher(root)
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
pump(.5)
e = [t for t in TOOLS if t["name"] == "Browser extension"][0]
app.open_entry(e); pump(.8); t = app.tool
check("the tool opens", t.TITLE == "Browser extension")
t.on_var.set(True); t.toggled(); pump(.3)
check("switching on starts the server", extbridge.CURRENT.running and "On" in t.status.cget("text"), t.status.cget("text"))
t.show_code(); check("a pairing code is shown", len(t.code_label.cget("text")) == 6)
check("the tool list is shared with the extension", isinstance(extbridge.CURRENT.snapshot["items"], list))
t.add_to("Brave", "chrome", "brave://extensions", "/nonexistent/brave")
txt = t.steps.get("1.0", "end")
check("steps are shown with the folder", "Load unpacked" in txt and "chrome" in txt)

import subprocess as _sp
from toolbox_app import extfiles as _ef
calls = []
_ef.browser_running = lambda exe: False
_ef.make_shortcut = lambda link, exe, folder: calls.append(("lnk", link)) or True
_real_popen = _sp.Popen
_sp.Popen = lambda args, *a, **k: calls.append(("run", args))
t.auto_install("Brave", "chrome", "brave://extensions", "C:/brave.exe")
run = [c for c in calls if c[0] == "run"]
check("Install starts the browser with the extension loaded", run and run[0][1][1].startswith("--load-extension=") and run[0][1][2] == "brave://extensions", calls)
import json as _j, pathlib as _p
fold = _p.Path(run[0][1][1].split("=", 1)[1])
code = _j.loads((fold / "pair.json").read_text())["code"]
check("a pairing code is written next to the extension and is live", len(code) == 6 and extbridge.CURRENT.pair_code == code)
check("a shortcut is made for the next start", any(c[0] == "lnk" for c in calls))
_ef.browser_running = lambda exe: True; calls.clear()
t.auto_install("Brave", "chrome", "brave://extensions", "C:/brave.exe")
check("an open browser is not touched, the person is told to close it", not [c for c in calls if c[0] == "run"] and "Close it" in t.steps.get("1.0", "end"))
_ef.browser_running = lambda exe: False
t.auto_install("Google Chrome", "chrome", "chrome://extensions", "C:/chrome.exe")
check("Chrome gets the steps and the reason", "137" in t.steps.get("1.0", "end") and "Load unpacked" in t.steps.get("1.0", "end"))
_sp.Popen = _real_popen
t.on_var.set(False); t.toggled(); pump(.2)
check("switching off stops it", not extbridge.CURRENT.running)
t.go_back(); pump(.2); root.destroy(); sys.exit(1 if f else 0)
