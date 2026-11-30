import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.tools import scheduler as sc
from toolbox_app import sched_engine as se, registry
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("900x800")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def T(name, folder="\\", state="Ready", ms=False, enabled=True, prog="C:\\a.exe"):
    return {"path": folder + name, "name": name, "folder": folder, "state": state, "enabled": enabled, "author": "", "description": "",
            "user": "me", "highest": False, "next": "", "last": "", "result": "", "program": prog, "args": "", "start_in": "",
            "actions": 1, "when": "Every day at 09:00", "microsoft": ms}
class Fake:
    def __init__(s):
        s.tasks = [T("Backup"), T("Update", "\\Microsoft\\Windows\\", ms=True), T("Mine", "\\Toolbox\\"), T("Off", state="Disabled", enabled=False)]
        s.log = []; s.need_admin = False
    def list(s): return list(s.tasks)
    def _gate(s, admin):
        if s.need_admin and not admin: raise se.NeedsAdmin("needs")
    def create(s, spec, as_admin=False):
        s._gate(as_admin); s.log.append(("create", spec["name"], as_admin)); s.tasks.append(T(spec["name"], "\\Toolbox\\"))
    def delete(s, path, as_admin=False):
        s._gate(as_admin); s.log.append(("delete", path, as_admin)); s.tasks = [t for t in s.tasks if t["path"] != path]
    def set_enabled(s, path, on, as_admin=False):
        s._gate(as_admin); s.log.append(("enable", path, on, as_admin))
    def run_now(s, path, as_admin=False): s.log.append(("run", path, as_admin))
    def stop(s, path, as_admin=False): pass
fake = Fake()
sc.SchedulerTool.scheduler_factory = staticmethod(lambda: fake)
asked = []; answer = [True]
sc.SchedulerTool.confirm = staticmethod(lambda title, text, parent: (asked.append((title, text)), answer[0])[1])
sc.SchedulerTool.opener = staticmethod(lambda: asked.append(("open", "")))
sc.SchedulerTool.program_picker = staticmethod(lambda parent: "C:\\Tools\\thing.exe")
tool = sc.SchedulerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.8)
check("registered in the menu", any(e["name"] == "Event Scheduler" for e in registry.TOOLS))
check("listed all four", len(tool.shown) == 4, len(tool.shown))
tool.hide_ms.set(True); tool.filters_changed(); check("hide Microsoft tasks", len(tool.shown) == 3)
tool.hide_ms.set(False); tool.mine_only.set(True); tool.filters_changed(); check("only mine", len(tool.shown) == 1)
tool.mine_only.set(False); tool.filters_changed()
tool.search_var.set("backup"); check("search", len(tool.shown) == 1 and tool.selected() is None)
tool.search_var.set(""); 
tool.tree.selection_set("0"); pump(.1); check("detail shows program", "C:\\a.exe" in tool.detail.cget("text"))
check("buttons enabled on selection", str(tool.del_btn.cget("state")) == "normal")
tool.tree.selection_set([k for k, t in tool.shown.items() if not t["enabled"]][0]); pump(.1)
check("toggle says Turn on for a disabled task", tool.toggle_btn.cget("text") == "Turn on")
tool.toggle_selected(); pump(.6); check("enabled", fake.log[-1][0] == "enable" and fake.log[-1][2] is True, fake.log)
# run
tool.tree.selection_set("0"); tool.run_selected(); pump(.6); check("run now", fake.log[-1][0] == "run")
# delete: warning for Microsoft tasks, and cancel keeps it
ms = [k for k, t in tool.shown.items() if t["microsoft"]][0]; tool.tree.selection_set(ms); pump(.1)
answer[0] = False; n = len(fake.log); tool.delete_selected(); pump(.3)
check("delete asks and cancel does nothing", len(fake.log) == n and "Windows' own tasks" in asked[-1][1])
answer[0] = True; tool.delete_selected(); pump(.8)
check("delete went through", fake.log[-1][0] == "delete" and len(tool.tasks) == 3, fake.log)
# admin retry
fake.need_admin = True
tool.tree.selection_set([k for k, t in tool.shown.items() if t["name"] == "Backup"][0]); pump(.1)
tool.delete_selected(); pump(1.2)
check("admin ask then retry with permission", fake.log[-1] == ("delete", "\\Backup", True), fake.log[-1])
fake.need_admin = True; answer[0] = True
asked.clear(); calls = [0]
orig = sc.SchedulerTool.confirm
def deny(title, text, parent):
    calls[0] += 1; return "Administrator" not in title
sc.SchedulerTool.confirm = staticmethod(deny)
tool.tree.selection_set(tool.tree.get_children()[0]); pump(.1); n = len(fake.log)
tool.run_selected(); pump(.6)
check("run needs no admin gate in the fake", fake.log[-1][0] == "run")
tool.toggle_selected(); pump(.8)
check("declining the admin ask changes nothing", fake.log[-1][0] == "run" and "Cancelled" in tool.status.cget("text"), tool.status.cget("text"))
sc.SchedulerTool.confirm = orig; fake.need_admin = False
# new task dialog
dlg = tool.new_task(); pump(.3)
check("dialog opens once", tool.new_task() is dlg)
dlg.when.set("Every week"); dlg.when_changed(); pump(.1)
check("weekly shows the day boxes", dlg.week_row.winfo_ismapped())
dlg.when.set("Once"); dlg.when_changed(); pump(.1)
check("once shows the date", dlg.date_row.winfo_ismapped() and not dlg.week_row.winfo_ismapped())
dlg.browse(); check("browse fills program, name and folder", dlg.program.get().endswith("thing.exe") and dlg.name.get() == "thing" and dlg.start_in.get() == "C:\\Tools")
dlg.when.set("Every day"); dlg.when_changed(); dlg.time.set("25:99"); check("bad time is refused", dlg.submit() is False and dlg.message.cget("text"))
dlg.time.set("08:30"); dlg.name.set("Mine"); check("duplicate name refused", dlg.submit() is False and "already" in dlg.message.cget("text"))
dlg.name.set("Morning thing"); ok = dlg.submit(); pump(1)
check("task created", ok and fake.log[-1][:2] == ("create", "Morning thing"), fake.log[-1])
check("list refreshed with it", any(t["name"] == "Morning thing" for t in tool.tasks))
check("dialog closed", not dlg.winfo_exists())
tool.open_windows(); check("opens Windows' scheduler", asked[-1][0] == "open")
tool.go_back(); pump(.1)
print("ALL OK" if not fails else f"FAILS: {fails}")
