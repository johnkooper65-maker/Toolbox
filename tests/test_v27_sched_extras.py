import os, sys, tempfile, time, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
import xml.etree.ElementTree as ET
from toolbox_app.tools import scheduler as sc
from toolbox_app import sched_engine as se, registry
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
# ---------------- engine: templates
ts = se.templates()
check("eight templates", len(ts) == 8 and len({t["id"] for t in ts}) == 8)
for t in ts:
    sp = dict(t["spec"]); sp.setdefault("days", [0])
    ph = bool(se.PLACEHOLDER.search(sp.get("args", "")))
    if not sp.get("program"): sp["program"] = "C:\\Toolbox.exe"
    bad = se.check_spec(sp)
    check(f"template {t['id']}: placeholder blocks, others valid", (bad != "") == ph, bad)
    sp2 = {k: (se.PLACEHOLDER.sub(lambda m: "C:\\x", v) if isinstance(v, str) else v) for k, v in sp.items()}
    x = se.build_xml(sp2, user="PC\\me"); ET.fromstring(x.split("?>", 1)[1])
    check(f"template {t['id']}: makes valid task XML", "<Exec>" in x)
check("template ids resolve", se.template_by_id("temp")["spec"]["when"] == "weekly" and se.template_by_id("nope") is None)
# ---------------- engine: history parsing
raw = json.dumps({"Enabled": True, "Events": [
    {"When": "2026-11-27T10:00:00", "Id": 100, "Props": ["\\Toolbox\\Backup", "PC\\me", "{guid}"]},
    {"When": "2026-11-27T10:00:05", "Id": 201, "Props": ["\\Toolbox\\Backup", "{guid}", "C:\\robocopy.exe", "0"]},
    {"When": "2026-11-27T11:00:05", "Id": 201, "Props": ["\\Toolbox\\Backup", "{guid}", "C:\\robocopy.exe", "2147942402"]},
    {"When": "2026-11-27T12:00:00", "Id": 103, "Props": ["\\Toolbox\\Nope", "x"]},
    {"When": "2026-11-27T12:30:00", "Id": 999, "Props": ["\\Other"]},
    {"When": "2026-11-27T13:00:00", "Id": 111, "Props": ["\\Toolbox\\Backup"]}]})
on, recs = se.parse_history(raw)
check("history on", on is True)
check("unknown events ignored, newest first", [r["kind"] for r in recs] == ["stopped", "not started", "finished", "finished", "started"], [r["kind"] for r in recs])
check("result codes read", recs[2]["result"] == 2147942402 and recs[3]["result"] == 0)
check("texts", se.record_text(recs[3]) == "Finished fine" and "was not found" in se.record_text(recs[2]) and se.record_text(recs[0]).startswith("Stopped"))
check("problems flagged", [se.record_is_problem(r) for r in recs] == [True, True, True, False, False])
check("off log", se.parse_history(json.dumps({"Enabled": False, "Events": []})) == (False, []))
try: se.parse_history("garbage"); check("garbage refused", False)
except se.SchedError: check("garbage refused", True)
# ---------------- engine: own notes + merge
notes_path = os.path.join(home, "notes.json")
n = se.HistoryNotes(notes_path)
tasks = [{"path": "\\Toolbox\\A", "last_raw": "2026-11-27T09:00", "result_code": 0, "microsoft": False},
         {"path": "\\Microsoft\\X", "last_raw": "2026-11-27T09:00", "result_code": 0, "microsoft": True},
         {"path": "\\Toolbox\\B", "last_raw": "", "result_code": None, "microsoft": False}]
check("first look notes our tasks that have run", n.observe(tasks) == 1 and len(n.records()) == 1)
check("nothing new the second time", n.observe(tasks) == 0)
tasks[0]["last_raw"] = "2026-11-27T10:00"; tasks[0]["result_code"] = 1
check("a new run is noted", n.observe(tasks) == 1 and n.records()[-1]["result"] == 1)
check("notes survive a restart", len(se.HistoryNotes(notes_path).records()) == 2)
merged = se.merge_history(recs, [{"when": "2026-11-27 10:00:20", "task": "\\Toolbox\\Backup", "kind": "ran", "result": 0},
                                 {"when": "2026-11-27 08:00:00", "task": "\\Toolbox\\Backup", "kind": "ran", "result": 0}])
check("a note that repeats an event is dropped, others kept", len(merged) == len(recs) + 1 and merged[-1]["when"].startswith("2026-11-27 08"), len(merged))
# ---------------- engine: Scheduler.history / set_history_enabled through a fake runner
calls = []
def runner(argv):
    calls.append(argv)
    if argv[0] == "wevtutil.exe": return (5, "", "Access is denied.")
    return (0, raw, "")
sch = se.Scheduler(runner=runner, elevator=lambda argv: (calls.append(("elev",) + tuple(argv)), 0)[1])
on, recs2 = sch.history(); check("Scheduler.history parses", on and len(recs2) == 5 and "Get-WinEvent" in calls[-1][-1])
try: sch.set_history_enabled(True); check("enabling needs admin", False)
except se.NeedsAdmin: check("enabling needs admin", True)
sch.set_history_enabled(True, as_admin=True); check("elevated enable", calls[-1][0] == "elev" and "/e:true" in calls[-1])
# ---------------- tab entries
check("registry has the two tabs", set(registry.TAB_ENTRIES["Event Scheduler"]) == {"tasks", "history"} and [t[0] for t in sc.SchedulerTool.TABS] == ["tasks", "history"])
# ---------------- UI
root = tk.Tk(); root.geometry("1000x850")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
def T(name, folder="\\Toolbox\\", last="", code=None):
    return {"path": folder + name, "name": name, "folder": folder, "state": "Ready", "enabled": True, "author": "", "description": "",
            "user": "me", "highest": False, "next": "", "last": last.replace("T", " "), "result": "", "program": "C:\\a.exe", "args": "", "start_in": "",
            "actions": 1, "when": "Every day", "microsoft": folder.lower().startswith("\\microsoft"), "last_raw": last, "result_code": code}
class Fake:
    def __init__(s):
        s.tasks = [T("Backup", last="2026-11-27T09:00", code=0), T("Mine"), T("Win", "\\Microsoft\\Windows\\", last="2026-11-27T08:00", code=0)]
        s.log = []; s.enabled = False; s.need_admin = True; s.hist_calls = 0
    def list(s): return list(s.tasks)
    def create(s, spec, as_admin=False): s.log.append(("create", spec, as_admin)); s.tasks.append(T(spec["name"]))
    def delete(s, *a, **k): pass
    def set_enabled(s, *a, **k): pass
    def run_now(s, *a, **k): pass
    def stop(s, *a, **k): pass
    def history(s):
        s.hist_calls += 1
        ev = [{"when": "2026-11-27 10:00:05", "task": "\\Toolbox\\Backup", "kind": "finished", "result": 0},
              {"when": "2026-11-27 11:00:05", "task": "\\Toolbox\\Backup", "kind": "failed", "result": 2147942402},
              {"when": "2026-11-27 07:00:00", "task": "\\Microsoft\\Windows\\Win", "kind": "finished", "result": 0}] if s.enabled else []
        return s.enabled, ev
    def set_history_enabled(s, on, as_admin=False):
        if s.need_admin and not as_admin: raise se.NeedsAdmin("x")
        s.enabled = on; s.log.append(("history", on, as_admin))
fake = Fake()
sc.SchedulerTool.scheduler_factory = staticmethod(lambda: fake)
sc.SchedulerTool.notes_factory = staticmethod(lambda: se.HistoryNotes(os.path.join(home, "ui_notes.json")))
asked = []; answer = [True]
sc.SchedulerTool.confirm = staticmethod(lambda title, text, parent: (asked.append((title, text)), answer[0])[1])
sc.SchedulerTool.program_picker = staticmethod(lambda parent: "C:\\Tools\\thing.exe")
tool = sc.SchedulerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.8)
check("two tabs", len(tool.notebook.tabs()) == 2 and tool.notebook.tab(tool.notebook.tabs()[1], "text").strip() == "Run history")
check("task list still works", len(tool.shown) == 3)
check("history not read until the tab opens", fake.hist_calls == 0)
tool.notebook.select(tool.tab_history); pump(.8)
check("opening the tab reads the history", fake.hist_calls == 1 and tool.h_loaded)
check("windows history off: notice shown with the button", tool.h_info.winfo_ismapped() and "not keeping a history" in tool.h_info_label.cget("text"))
rows = [tool.h_tree.item(i, "values") for i in tool.h_tree.get_children()]
check("Toolbox's own note of the Backup run is listed", len(rows) == 1 and rows[0][1] == "Backup" and rows[0][2] == "Finished fine", rows)
check("Windows' own tasks hidden by default", not any(r[1] == "Win" for r in rows))
# turn it on: asks for admin, then reloads
n_asked = len(asked)
tool.enable_history(); pump(1.0)
check("asked about administrator then did it", len(asked) == n_asked + 1 and fake.log[-1] == ("history", True, True), (asked[-1:], fake.log))
tool.load_history(); pump(.8)
rows = [tool.h_tree.item(i, "values") for i in tool.h_tree.get_children()]
check("notice gone once Windows keeps history", not tool.h_info.winfo_ismapped())
check("events listed newest first with the right text", [r[2] for r in rows][:2] == ["Failed: The program was not found", "Finished fine"], rows)
check("the 09:00 note stays (before Windows kept history), nothing is doubled", len(rows) == 3, rows)
tags = [tool.h_tree.item(i, "tags") for i in tool.h_tree.get_children()]
check("failed run is marked as a problem", tags[0] == ("problem",) or "problem" in tags[0], tags)
tool.h_problems.set(True); tool.fill_history()
check("only problems", len(tool.h_tree.get_children()) == 1)
tool.h_problems.set(False); tool.fill_history()

# ---- V36.1: clicking a flagged line says why
ch = tool.h_tree.get_children()[0]
tool.h_tree.selection_set(ch); pump(.2)
why = tool.h_why.cget("text")
check("V36.1 clicking a problem shows why it was flagged", "Flagged because" in why and "could not find the program" in why and "What to try" in why and "0x80070002" in why, why)
check("V36.1 problem text is red", tool.h_why.cget("fg") == "#d9534f")
ok_item = [i for i in tool.h_tree.get_children() if "problem" not in tool.h_tree.item(i, "tags")][0]
tool.h_tree.selection_set(ok_item); pump(.2)
check("V36.1 a fine line says so", "Nothing wrong" in tool.h_why.cget("text"))
check("V36.1 explain_record engine", "event 103" in se.explain_record({"kind":"not started","result":None,"task":"x","when":"w"}) and "exit code 7" in se.explain_record({"kind":"ran","result":7,"task":"x","when":"w"}) and se.explain_record({"kind":"ran","result":0,"task":"x","when":"w"}) == "")
check("V36.1 code table matches describe", all(se.describe_result(c) for c in se._WHY))
from PIL import ImageGrab
tool.h_tree.selection_set(tool.h_tree.get_children()[0]); pump(.3)
tool.h_problems.set(True); tool.fill_history()

tool.h_problems.set(False); tool.h_hide_ms.set(False); tool.history_filters_changed()
check("show Windows' own tasks", len(tool.h_tree.get_children()) == 4)
tool.h_task.set("\\Toolbox\\Backup"); tool.fill_history()
check("filter by task", len(tool.h_tree.get_children()) == 3)
check("task box lists the tasks", "\\Toolbox\\Backup" in tool.h_task_box.cget("values"))
# ---------------- new task window with templates
tool.notebook.select(tool.tab_tasks); pump(.1)
d = tool.new_task(); pump(.3)
check("window has the template box", d.template_box.winfo_exists() and d.template.get().startswith("Blank"))
vals = list(d.template_box.cget("values")); check("blank + 8 templates", len(vals) == 9, len(vals))
d.template.set("Clean the temporary files every week"); d.template_changed(); pump(.1)
check("template filled the window", d.name.get() == "Clean temporary files" and d.program.get() == "powershell.exe" and "Remove-Item" in d.args.get() and d.when.get() == "Every week" and d.time.get() == "12:00" and [i for i, v in enumerate(d.days) if v.get()] == [6])
check("note shown", "Sunday" in d.template_note.cget("text"))
d.template.set("Remind me to take a break every hour"); d.template_changed(); pump(.1)
check("repeat template: every 1 hours", d.when.get().startswith("Again and again") and d.every.get() == "1" and d.unit.get() == "hours")
d.template.set("Back up a folder every day"); d.template_changed(); pump(.1)
check("placeholder template refuses to be made", d.submit() is False and "Replace the parts" in d.message.cget("text"), d.message.cget("text"))
d.args.set('"C:\\Docs" "D:\\Backup" /E'); check("after filling it in it is made", d.submit() is True); pump(.8)
check("task created from the template", fake.log[-1][0] == "create" and fake.log[-1][1]["program"] == "robocopy.exe" and fake.log[-1][1]["when"] == "daily", fake.log[-1])
d2 = tool.new_task(); pump(.3); d2.template.set("Shut the computer down every night"); d2.template_changed(); pump(.1)
d2.template.set(sc.BLANK_TEMPLATE); d2.template_changed(); pump(.1)
check("blank clears the window again", d2.name.get() == "" and d2.program.get() == "" and d2.args.get() == "")
d2.destroy()
tool.go_back()
print("\nALL OK" if not fails else "\nFAILS: %s" % fails)
