import os as _o, sys as _s, shutil as _sh
if not _o.path.exists("/bin/sleep"):
    print("SKIP copies /bin/sleep to make a fake browser program"); _s.exit(0)
import os, shutil, subprocess, sys, tempfile, time
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
import psutil
from toolbox_app import launcher, extfiles, killswitch as ks
from toolbox_app.registry import TOOLS
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ks.check_async = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
tmp = tempfile.mkdtemp()
def fake(name):
    p = os.path.join(tmp, name); shutil.copy("/bin/sleep", p); os.chmod(p, 0o755); return p
brave, opera, gx = fake("brave"), fake("opera_a"), fake("opera_b")
procs = [subprocess.Popen([brave, "300"]) for _ in range(3)] + [subprocess.Popen([opera, "300"]), subprocess.Popen([gx, "300"])]
time.sleep(.3)
check("pids are found per exact program file", len(extfiles.browser_pids(brave)) == 3 and len(extfiles.browser_pids(opera)) == 1 and len(extfiles.browser_pids(gx)) == 1)
check("nothing running: empty list", extfiles.browser_pids(os.path.join(tmp, "nothing")) == [] and extfiles.kill_browser(os.path.join(tmp, "nothing")) == 0)
class NoPs:
    @staticmethod
    def process_iter(a): raise OSError("no")
check("a PC that cannot be looked at gives None, not a crash", extfiles.browser_pids(brave, NoPs) is None and extfiles.kill_browser(brave, NoPs) is None)
root = tk.Tk(); root.geometry("1000x800+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.5)
app.open_entry([t for t in TOOLS if t["name"] == "Browser extension"][0]); pump(.8); t = app.tool
extfiles.find_browsers = lambda *a, **k: [("Brave", "chrome", "brave://extensions", brave), ("Opera", "chrome", "opera://extensions", opera), ("Opera GX", "chrome", "opera://extensions", gx), ("Firefox", "firefox", "about:debugging", "/nonexistent/firefox")]
t.fill_browsers(); pump(.2)
btns = [w.cget("text") for row in t.list.winfo_children() for w in row.winfo_children() if isinstance(w, tk.Button)]
check("every browser row has a Close button next to Install", [b for b in btns if b.startswith("Close ")] == ["Close Brave", "Close Opera", "Close Opera GX", "Close Firefox"], btns)
asked = []
ans = [False]
messagebox.askyesno = lambda title, msg, **k: (asked.append(title), ans[0])[1]
t.close_browser("Brave", brave); pump(.2)
check("asks first; 'no' leaves the browser running", asked == ["Close Brave"] and len(extfiles.browser_pids(brave)) == 3)
ans[0] = True
t.close_browser("Brave", brave); pump(.5)
for p in procs[:3]: p.poll()
check("Close stops every program of that browser", extfiles.browser_pids(brave) == [] and all(p.returncode is not None for p in procs[:3]))
check("the message says what to do next", 'Press "Install in Brave"' in t.steps.get("1.0", "end"), t.steps.get("1.0", "end"))
check("another browser with the same program name is left alone", len(extfiles.browser_pids(opera)) == 1 and len(extfiles.browser_pids(gx)) == 1 and procs[3].poll() is None and procs[4].poll() is None)
asked.clear()
t.close_browser("Brave", brave); pump(.2)
check("a browser that is not running: told so, not asked", "is not running" in t.steps.get("1.0", "end") and not asked)
t.close_browser("Opera GX", gx); pump(.3)
check("Opera GX closes without closing Opera", extfiles.browser_pids(gx) == [] and len(extfiles.browser_pids(opera)) == 1)
t.close_browser("Firefox", "/nonexistent/firefox"); pump(.1)
check("a browser that is not there is not running", "not running" in t.steps.get("1.0", "end"))
# the Install message points at the button
extfiles.browser_running = lambda exe: True
t.auto_install("Brave", "chrome", "brave://extensions", brave); pump(.1)
check("the 'it is open' message names the Close button", 'Close Brave' in t.steps.get("1.0", "end"))
for p in procs: p.kill()
root.destroy()
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
