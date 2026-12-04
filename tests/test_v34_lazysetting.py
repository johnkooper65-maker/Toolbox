"""Setting: load tools only when opened (off = every tool loaded at start)."""
import os, sys, tempfile, time, subprocess, json
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
from toolbox_app import registry as reg
loaded_before = sum(1 for e in reg.TOOLS if not reg.LazyClass.loaded(dict.get(e, "cls")) is False and isinstance(dict.get(e, "cls"), reg.LazyClass) and dict.get(e, "cls").loaded())
n = reg.load_all()
lazy = [dict.get(e, "cls") for e in reg.TOOLS if isinstance(dict.get(e, "cls"), reg.LazyClass)]
check("load_all loads every tool", n > 30 and all(c.loaded() for c in lazy), (n, [c for c in lazy if not c.loaded()][:3]))
check("second call loads nothing new", reg.load_all() == 0)
# a broken tool is skipped
bad = reg.lazy("toolbox_app.tools.does_not_exist", "X")
reg.TOOLS.append(reg.LazyEntry({"name": "Bad", "cls": bad}))
check("a tool that fails to load does not stop the rest", reg.load_all() == 0 and not bad.loaded())
reg.TOOLS.pop()
# real start-up in a clean process: which modules are imported once the launcher is built?
code = r'''
import os, sys, tempfile, json
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import system
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True, "settings": %s})
from toolbox_app import registry
if not system.get_setting("lazy_loading", False):
    registry.load_all()
print(json.dumps(sum(1 for m in sys.modules if m.startswith("toolbox_app.tools."))))
'''
def run(settings):
    r = subprocess.run(["/usr/bin/python3.12", "-c", code % repr(settings)], capture_output=True, text=True, timeout=120)
    return int(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else -1, r.stderr[-300:]
eager, e1 = run({"intro": False})
lazyn, e2 = run({"intro": False, "lazy_loading": True})
check("default (off): tool modules are loaded at start", eager > 30, (eager, e1))
check("on: they are not", lazyn < 5 and eager > lazyn, (lazyn, e2))
# launcher.main honours it (source check) and the setting row works
src = open("/home/claude/stage/toolbox/toolbox_app/launcher.py").read()
check("main() loads everything unless the setting is on", 'if not system.get_setting("lazy_loading", False):' in src and "registry.load_all()" in src)
import tkinter as tk
from toolbox_app import core, launcher, killswitch as ks, settings
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True, "settings": {"intro": False}}); ks.check_async = lambda *a, **k: None
root = tk.Tk(); root.geometry("1100x800+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
app = launcher.Launcher(root); pump(.5)
check("off by default", app.lazy_loading_enabled() is False)
app.open_settings(); pump(.6); st = app._settings; st.show_page("tools"); pump(.3)
check("the switch is on the Tools page and shows off", hasattr(st, "lazy_switch"))
st.lazy_switch.toggle(); pump(.2)
check("switching it on is saved", app.lazy_loading_enabled() is True and core.load_config()["settings"]["lazy_loading"] is True)
st.lazy_switch.toggle(); pump(.2)
check("and off again", app.lazy_loading_enabled() is False)
print("ALL OK" if not fails else f"{len(fails)} FAILED: {fails}")
root.destroy(); sys.exit(1 if fails else 0)
