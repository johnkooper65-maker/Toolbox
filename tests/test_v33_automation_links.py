"""V33: the "Run when..." buttons of Workflow, Macros and the Event Scheduler open the Automation Hub with a ready step."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import launcher, automation as au, workflow_engine as we
from toolbox_app.registry import TOOLS
from toolbox_app.tools import automation as at, scheduler as sc
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
messagebox.askyesno = lambda *a, **k: True; messagebox.showinfo = lambda *a, **k: None
class Fake:
    def list(s): return [{"path": "\\Backup", "name": "Backup", "folder": "\\", "state": "Ready", "enabled": True, "author": "", "description": "", "user": "me",
                          "highest": False, "next": "", "last": "", "result": "", "program": "C:\\a.exe", "args": "", "start_in": "", "actions": 1,
                          "when": "Every day", "microsoft": False}]
sc.SchedulerTool.scheduler_factory = staticmethod(lambda: Fake())
root = tk.Tk(); root.geometry("1400x900+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
def entry(name): return [t for t in TOOLS if t["name"] == name][0]

# Workflow
app.open_entry(entry("Automation Hub")); pump(.8); app.tool.select_tab("workflow"); pump(.4)
wf = app.tool.workflow
name = wf.wf["name"]
wf.when_btn.invoke(); pump(.8)
hub = app.tool
check("workflow: the Hub switched to the Rules tab", hub.nb.nametowidget(hub.nb.select()) is hub.tab_rules)
check("workflow: hub opened with a run-workflow step", isinstance(hub, at.AutomationTool) and hub.cur and hub.cur["actions"][0]["type"] == "run_workflow"
      and hub.cur["actions"][0]["params"]["name"] == name and hub.cur["name"] == "Run " + name, getattr(hub, "cur", None))
check("rule saved, switched off", au.load_rules()[0]["enabled"] is False and au.load_rules()[0]["actions"][0]["params"]["name"] == name)

# Event Scheduler
app.open_entry(entry("Event Scheduler")); pump(1.0)
st = app.tool
told = []
st.info = lambda t, x, p: told.append(x)
st.selected = lambda: None
st.when_btn.invoke(); pump(.2)
check("scheduler: nothing picked says so", told and "Pick a task" in told[-1] and app.tool is st)
st.selected = lambda: Fake().list()[0]
st.when_btn.invoke(); pump(.8)
hub = app.tool
check("scheduler: hub opened with a run-task step", isinstance(hub, at.AutomationTool) and hub.cur["actions"][0]["type"] == "run_task"
      and hub.cur["actions"][0]["params"]["name"] == "Backup", getattr(hub, "cur", None) and hub.cur["actions"])
check("two rules now", len(au.load_rules()) == 2)

# Macros (Auto Clicker tool, Macros tab)
from toolbox_app import core
cfg = core.load_config(); cfg["macros"] = {"items": [{"name": "Hello", "steps": [{"t": "wait", "ms": 10}]}], "selected": 0}; core.save_config(cfg)
app.open_entry([t for t in TOOLS if t.get("cls").__name__ == "AutoKeyTool"][0]); pump(1.0)
tool = app.tool
panel = tool.macros
from toolbox_app.tools.macro_panel import ClickPanel
check("macro panel has the button, click recorder panel does not", hasattr(panel, "when_btn") and ClickPanel.HUB_RUN is False)
panel.when_btn.invoke(); pump(.8)
hub = app.tool
check("macros: hub opened with a run-macro step", isinstance(hub, at.AutomationTool) and hub.cur["actions"][0]["type"] == "run_macro"
      and hub.cur["actions"][0]["params"]["name"] == "Hello" and not au.problems(hub.cur) == ["x"], getattr(hub, "cur", None))
check("three rules", len(au.load_rules()) == 3)
# the action finds the macro by its name
cap = []
au.run_macro = lambda n, c: cap.append(n) or "done"
res = au.execute(hub.cur, {"type": "manual", "files": [], "vars": {}})
check("the rule plays the macro", res["ok"] and cap == ["Hello"], res)
root.destroy()
print("\nALL OK" if not fails else "\nFAILED: %s" % fails)
sys.exit(1 if fails else 0)
