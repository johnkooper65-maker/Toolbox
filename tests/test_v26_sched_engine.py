import os, sys, json, tempfile, datetime as dt
sys.path.insert(0, "/home/claude/stage/toolbox")
import xml.etree.ElementTree as ET
from toolbox_app import sched_engine as se
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
NOW = dt.datetime(2026, 11, 27, 10, 0)
RAW = [
 {"Path": "\\Microsoft\\Windows\\Defrag\\", "Name": "ScheduledDefrag", "State": 3, "Author": "Microsoft", "Description": "Defrag", "User": "SYSTEM", "RunLevel": "Highest",
  "Next": "2026-12-02T03:00:00", "Last": "2026-11-25T03:00:01", "Result": 0, "Actions": [{"Exe": "%windir%\\system32\\defrag.exe", "Args": "-c -h", "Dir": ""}],
  "Triggers": [{"Type": "MSFT_TaskWeeklyTrigger", "Start": "2026-01-01T03:00:00", "Enabled": True, "Every": "", "Days": 2 | 8, "DaysInterval": 0, "WeeksInterval": 1, "Months": 0, "Delay": ""}]},
 {"Path": "\\", "Name": "Backup photos", "State": 1, "Author": "joey", "Description": "", "User": "PC\\joey", "RunLevel": "Limited", "Next": "", "Last": "", "Result": 267011,
  "Actions": [{"Exe": "C:\\b.bat", "Args": "", "Dir": "C:\\"}], "Triggers": [{"Type": "MSFT_TaskDailyTrigger", "Start": "2026-11-01T22:30:00", "Enabled": True, "Every": "PT1H30M", "Days": 0, "DaysInterval": 2, "WeeksInterval": 0, "Months": 0, "Delay": ""}]},
 {"Path": "\\", "Name": "Hand", "State": 4, "Author": "", "Description": "", "User": "", "RunLevel": "Limited", "Next": "", "Last": "2026-11-27T09:00:00", "Result": 2147942402, "Actions": [], "Triggers": []},
 {"Path": "\\Toolbox", "Name": "Once", "State": 3, "Author": "", "Description": "", "User": "", "RunLevel": "Limited", "Next": "2026-12-01T08:00:00", "Last": "", "Result": 0,
  "Actions": {"Exe": "x.exe", "Args": "", "Dir": ""}, "Triggers": {"Type": "MSFT_TaskTimeTrigger", "Start": "2026-12-01T08:00:00", "Enabled": False, "Every": "", "Days": 0, "DaysInterval": 0, "WeeksInterval": 0, "Months": 0, "Delay": ""}},
 {"Name": ""}, "junk"]
tasks = se.parse_tasks("\ufeff" + json.dumps(RAW))
check("junk entries skipped, others kept and sorted", [t["name"] for t in tasks] == ["Backup photos", "Hand", "ScheduledDefrag", "Once"], [t["name"] for t in tasks])
t = {x["name"]: x for x in tasks}
check("full path and folder", t["Once"]["path"] == "\\Toolbox\\Once" and t["Backup photos"]["path"] == "\\Backup photos" and t["ScheduledDefrag"]["folder"] == "\\Microsoft\\Windows\\Defrag\\")
check("microsoft flag", t["ScheduledDefrag"]["microsoft"] and not t["Hand"]["microsoft"])
check("states", t["Backup photos"]["state"] == "Disabled" and not t["Backup photos"]["enabled"] and t["Hand"]["state"] == "Running" and t["Once"]["enabled"])
check("weekly summary", t["ScheduledDefrag"]["when"] == "Every week on Mon, Wed at 03:00", t["ScheduledDefrag"]["when"])
check("daily every 2 days with repetition", t["Backup photos"]["when"] == "Every 2 days at 22:30, then every 1 hour 30 minutes", t["Backup photos"]["when"])
check("no trigger", t["Hand"]["when"] == "Only when started by hand")
check("single trigger object and disabled trigger", t["Once"]["when"] == "Once on 2026-12-01 at 08:00 (this trigger is off)" and t["Once"]["program"] == "x.exe", t["Once"]["when"])
check("times prettified", t["ScheduledDefrag"]["next"] == "2026-12-02 03:00" and t["Backup photos"]["next"] == "")
check("results", t["ScheduledDefrag"]["result"] == "Finished fine" and t["Backup photos"]["result"] == "Has not run yet" and t["Hand"]["result"] == "The program was not found")
check("program args start in", t["ScheduledDefrag"]["program"].endswith("defrag.exe") and t["ScheduledDefrag"]["args"] == "-c -h" and t["Backup photos"]["start_in"] == "C:\\")
check("highest flag", t["ScheduledDefrag"]["highest"] and not t["Hand"]["highest"])
check("empty and bad input", se.parse_tasks("") == [] and se.parse_tasks("[]") == [])
try: se.parse_tasks("{nope"); ok = False
except se.SchedError: ok = True
check("garbage is an error", ok)
check("unknown result is hex", se.describe_result(0x80070005 & 0xFFFFFFFF) == "Code 0x80070005")
# validation
G = dict(name="Reminder", program="C:\\x.exe", when="daily", time="9:30")
check("good spec", se.check_spec(G, NOW) == "")
for patch, word in (({"name": ""}, "name"), ({"name": "a/b"}, "can't contain"), ({"program": " "}, "program"), ({"when": "never"}, "when"), ({"time": "25:00"}, "time"),
                    ({"when": "once", "date": "2026-13-01"}, "date"), ({"when": "once", "date": "2026-11-26"}, "passed"), ({"when": "weekly", "days": []}, "day of the week"),
                    ({"when": "monthly", "day_of_month": "32"}, "1 to 31"), ({"when": "repeat", "every": "0"}, "between"), ({"when": "repeat", "every": "abc"}, "number")):
    check(f"rejects {list(patch.values())[0]!r}", word in se.check_spec({**G, **patch}, NOW), se.check_spec({**G, **patch}, NOW))
check("logon needs no time", se.check_spec({**G, "when": "logon", "time": ""}, NOW) == "")
# XML
def parse(spec, **kw):
    x = se.build_xml(spec, NOW, user="PC\\joey", **kw); return ET.fromstring(x.split("?>", 1)[1].strip()), x
NS = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"
r, x = parse(G)
check("daily trigger", r.find(f".//{NS}ScheduleByDay/{NS}DaysInterval").text == "1" and r.find(f".//{NS}StartBoundary").text == "2026-11-27T09:30:00")
check("action", r.find(f".//{NS}Exec/{NS}Command").text == "C:\\x.exe" and r.find(f".//{NS}Arguments") is None)
check("principal: this user, normal rights", r.find(f".//{NS}UserId").text == "PC\\joey" and r.find(f".//{NS}RunLevel").text == "LeastPrivilege")
check("settings", r.find(f".//{NS}StartWhenAvailable").text == "true" and r.find(f".//{NS}WakeToRun").text == "false" and r.find(f".//{NS}DisallowStartIfOnBatteries").text == "false")
r, _ = parse({**G, "when": "weekly", "days": [0, 4]}); check("weekly days", [e.tag.replace(NS, "") for e in r.find(f".//{NS}DaysOfWeek")] == ["Monday", "Friday"])
r, _ = parse({**G, "when": "monthly", "day_of_month": "15"}); check("monthly", r.find(f".//{NS}Day").text == "15" and len(r.find(f".//{NS}Months")) == 12)
r, _ = parse({**G, "when": "once", "date": "2026-12-24", "time": "18:05"}); check("once", r.find(f".//{NS}TimeTrigger/{NS}StartBoundary").text == "2026-12-24T18:05:00")
r, _ = parse({**G, "when": "repeat", "every": "90"}); check("repeat 90 minutes", r.find(f".//{NS}Interval").text == "PT1H30M")
r, _ = parse({**G, "when": "repeat", "every": "5"}); check("repeat 5 minutes", r.find(f".//{NS}Interval").text == "PT5M")
r, _ = parse({**G, "when": "repeat", "every": "2880"}); check("repeat 2 days", r.find(f".//{NS}Interval").text == "P2D")
r, _ = parse({**G, "when": "logon"}); check("logon", r.find(f".//{NS}LogonTrigger") is not None)
r, _ = parse({**G, "when": "startup"}); check("startup", r.find(f".//{NS}BootTrigger") is not None)
r, _ = parse({**G, "highest": True, "wake": True, "catch_up": False, "args": "-a \"b\" & <c>", "start_in": "C:\\w", "description": "Hi <&>"})
check("highest, wake, no catch-up, escaped text", r.find(f".//{NS}RunLevel").text == "HighestAvailable" and r.find(f".//{NS}WakeToRun").text == "true" and r.find(f".//{NS}StartWhenAvailable").text == "false"
      and r.find(f".//{NS}Arguments").text == "-a \"b\" & <c>" and r.find(f".//{NS}WorkingDirectory").text == "C:\\w" and r.find(f".//{NS}Description").text == "Hi <&>")
check("needs-admin guess", se.spec_needs_admin({"highest": True}) and se.spec_needs_admin({"when": "startup"}) and not se.spec_needs_admin(G))
# scheduler with a fake system
log = []
class Sys:
    def __init__(s): s.mode = "ok"; s.denied_once = True
    def run(s, argv):
        log.append(list(argv))
        if argv[0].startswith("powershell"): return 0, json.dumps(RAW[:3]), ""
        if s.mode == "denied": return 1, "", "ERROR: Access is denied."
        if s.mode == "missing": return 1, "", "ERROR: The system cannot find the file specified."
        if argv[1] == "/Create":
            with open(argv[argv.index("/XML") + 1], "rb") as f: s.xml = f.read()
        return 0, "SUCCESS", ""
    def elevate(s, argv):
        log.append(["ELEV"] + list(argv)); return 0 if s.mode != "elev_fail" else 1
fs = Sys(); sch = se.Scheduler(fs.run, fs.elevate)
check("list", [x["name"] for x in sch.list()] == ["Backup photos", "Hand", "ScheduledDefrag"] and log[-1][0].startswith("powershell") and "-NoProfile" in log[-1])
p = sch.create({**G, "name": " Reminder "}, now=NOW)
check("create names the task in the Toolbox folder and hands over a UTF-16 xml", p == "\\Toolbox\\Reminder" and log[-1][:3] == ["schtasks.exe", "/Create", "/TN"] and log[-1][3] == "\\Toolbox\\Reminder" and log[-1][-1] == "/F" and fs.xml[:2] == b"\xff\xfe")
check("the xml file is cleaned up", not os.path.exists(log[-1][log[-1].index("/XML") + 1]))
sch.delete("\\Toolbox\\Reminder"); check("delete", log[-1] == ["schtasks.exe", "/Delete", "/TN", "\\Toolbox\\Reminder", "/F"])
sch.delete("Name only"); check("a path without a slash gets one", log[-1][3] == "\\Name only")
sch.set_enabled("\\a", False); check("disable", log[-1][-1] == "/DISABLE"); sch.set_enabled("\\a", True); check("enable", log[-1][-1] == "/ENABLE")
sch.run_now("\\a"); check("run now", log[-1][1] == "/Run"); sch.stop("\\a"); check("stop", log[-1][1] == "/End")
fs.mode = "denied"
try: sch.delete("\\Microsoft\\x"); ok = False
except se.NeedsAdmin: ok = True
check("access denied becomes NeedsAdmin", ok)
n = len(log); sch.delete("\\Microsoft\\x", as_admin=True); check("as_admin goes through the elevator", log[n][0] == "ELEV" and log[n][1:3] == ["schtasks.exe", "/Delete"] and len(log) == n + 1)
fs.mode = "elev_fail"
try: sch.delete("\\x", as_admin=True); ok = False
except se.SchedError as e: ok = "administrator" in str(e)
check("elevated failure explained", ok)
fs.mode = "missing"
try: sch.delete("\\nope"); ok = False
except se.SchedError as e: ok = str(e).startswith("The system cannot find") and not isinstance(e, se.NeedsAdmin)
check("other errors keep Windows' sentence", ok)
fs.mode = "ok"
n = len(log)
try: sch.create({**G, "program": ""}); ok = False
except se.SchedError as e: ok = "program" in str(e)
check("invalid spec never reaches schtasks", ok and len(log) == n)
check("denied detection in other languages", se.is_denied(1, "FOUT: Toegang geweigerd.") and se.is_denied(5, "x 0x80070005") and not se.is_denied(0, "access is denied"))
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
