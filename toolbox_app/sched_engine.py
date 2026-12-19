"""Event Scheduler engine: read, add, remove, switch on/off and start Windows scheduled tasks. No windows in here.

Reading goes through PowerShell (Get-ScheduledTask gives the same answers in every language). Making a task writes a
Task Scheduler XML file and hands it to schtasks.exe (so dates never depend on the PC's date format). Everything that
touches the system goes through `runner`, which tests replace."""
import datetime as _dt
import getpass
import json
import os
import re
import subprocess
import sys
import tempfile
from xml.sax.saxutils import escape

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FOLDER = "\\Toolbox\\"                                        # tasks made here live in their own Task Scheduler folder
BAD_NAME_CHARS = '\\/:*?"<>|'
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WHENS = [("once", "Once"), ("daily", "Every day"), ("weekly", "Every week"), ("monthly", "Every month"),
         ("repeat", "Again and again (every few minutes or hours)"), ("logon", "When I sign in"),
         ("startup", "When the computer starts (needs administrator permission)")]
WHEN_IDS = [w for w, _n in WHENS]
PLACEHOLDER = re.compile("\u00ab[^\u00bb]*\u00bb")                # a template's "fill this in" part, e.g. «folder to back up»


class SchedError(Exception):
    pass


class NeedsAdmin(SchedError):
    """Windows said "access denied": only an administrator may do this."""


class Declined(SchedError):
    """The person pressed No on the Windows permission window."""


# ------------------------------------------------------------------------------------------------ running things
def _decode(raw):
    if isinstance(raw, str):
        return raw
    for enc in ("utf-8-sig", "oem", "mbcs"):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def run_command(argv, timeout=90):
    """Run a program without a window. Returns (exit code, output, errors)."""
    try:
        p = subprocess.run(argv, capture_output=True, timeout=timeout, creationflags=_NO_WINDOW)
    except FileNotFoundError as e:
        raise SchedError("Windows' task tools could not be found on this computer.") from e
    except subprocess.TimeoutExpired as e:
        raise SchedError("Windows took too long to answer.") from e
    except OSError as e:
        raise SchedError("Windows' task tools could not be started.") from e
    return p.returncode, _decode(p.stdout), _decode(p.stderr)


def run_elevated(argv, wait=120):
    """Run `argv` with administrator permission (Windows asks the person). Returns the exit code."""
    if sys.platform != "win32":
        raise SchedError("Administrator permission is only available on Windows.")
    from toolbox_app import registry_engine as re_
    try:
        return re_._shell_runas(argv[0], argv[1:-1], argv[-1], wait)
    except re_.ElevationDeclined as e:
        raise Declined("Cancelled.") from e
    except re_.RegError as e:
        raise SchedError(str(e)) from e


def is_denied(code, text):
    low = (text or "").lower()
    return code != 0 and ("access is denied" in low or "access denied" in low or "0x80070005" in low or
                          "toegang geweigerd" in low or "zugriff" in low or "accès refusé" in low)


# ------------------------------------------------------------------------------------------------ reading tasks
LIST_SCRIPT = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'SilentlyContinue'
function T($v) { if ($v -is [datetime] -and $v.Year -gt 1999) { $v.ToString('s') } else { '' } }
$tasks = @(Get-ScheduledTask)
$info = @{}
foreach ($i in @($tasks | Get-ScheduledTaskInfo)) { $info[$i.TaskPath + $i.TaskName] = $i }
$out = foreach ($t in $tasks) {
  $i = $info[$t.TaskPath + $t.TaskName]
  [pscustomobject]@{
    Path = [string]$t.TaskPath; Name = [string]$t.TaskName; State = [int]$t.State
    Author = [string]$t.Author; Description = [string]$t.Description
    User = [string]$t.Principal.UserId; RunLevel = [string]$t.Principal.RunLevel
    Next = (T $i.NextRunTime); Last = (T $i.LastRunTime); Result = [int64]$i.LastTaskResult
    Actions = @($t.Actions | ForEach-Object { [pscustomobject]@{ Exe = [string]$_.Execute; Args = [string]$_.Arguments; Dir = [string]$_.WorkingDirectory } })
    Triggers = @($t.Triggers | ForEach-Object { [pscustomobject]@{
        Type = [string]$_.CimClass.CimClassName; Start = [string]$_.StartBoundary; Enabled = [bool]$_.Enabled
        Every = [string]$_.Repetition.Interval; Days = [int]$_.DaysOfWeek; DaysInterval = [int]$_.DaysInterval
        WeeksInterval = [int]$_.WeeksInterval; Months = [int]$_.MonthsOfYear; Delay = [string]$_.Delay } })
  }
}
ConvertTo-Json -InputObject @($out) -Depth 5 -Compress
"""

STATES = {0: "Unknown", 1: "Disabled", 2: "Waiting", 3: "Ready", 4: "Running"}
RESULTS = {0: "Finished fine", 1: "Finished with an error", 267008: "Ready to run", 267009: "Running now",
           267010: "Switched off", 267011: "Has not run yet", 267012: "Has no more runs", 267013: "No start time set",
           267014: "Stopped by someone", 267015: "No more runs", 2147750687: "Already running",
           2147942402: "The program was not found", 3221225786: "Stopped"}
_TYPE_NAMES = {"MSFT_TaskTimeTrigger": "once", "MSFT_TaskDailyTrigger": "daily", "MSFT_TaskWeeklyTrigger": "weekly",
               "MSFT_TaskMonthlyTrigger": "monthly", "MSFT_TaskMonthlyDOWTrigger": "monthly",
               "MSFT_TaskLogonTrigger": "logon", "MSFT_TaskBootTrigger": "startup", "MSFT_TaskIdleTrigger": "idle",
               "MSFT_TaskEventTrigger": "event", "MSFT_TaskRegistrationTrigger": "created",
               "MSFT_TaskSessionStateChangeTrigger": "session"}
_DAY_BITS = [(2, "Mon"), (4, "Tue"), (8, "Wed"), (16, "Thu"), (32, "Fri"), (64, "Sat"), (1, "Sun")]


def _iso_duration(text):
    """'PT30M' -> 'every 30 minutes'. '' when there is none."""
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", text or "")
    if not m or not any(m.groups()):
        return ""
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    parts = [f"{n} {u}{'s' if n != 1 else ''}" for n, u in ((d, "day"), (h, "hour"), (mi, "minute"), (s, "second")) if n]
    return "every " + " ".join(parts)


def _hhmm(start):
    m = re.search(r"T(\d\d:\d\d)", start or "")
    return m.group(1) if m else ""


def _date(start):
    m = re.match(r"(\d{4}-\d\d-\d\d)", start or "")
    return m.group(1) if m else ""


def summarize_trigger(t):
    kind = _TYPE_NAMES.get(t.get("Type", ""), "other")
    at = _hhmm(t.get("Start"))
    when = {"once": f"Once on {_date(t.get('Start'))} at {at}".strip(),
            "daily": ("Every day" if int(t.get("DaysInterval") or 1) <= 1 else f"Every {t['DaysInterval']} days") + (f" at {at}" if at else ""),
            "monthly": "Every month" + (f" at {at}" if at else ""),
            "logon": "When someone signs in", "startup": "When the computer starts", "idle": "When the computer is idle",
            "event": "When something happens (an event)", "created": "When the task is made",
            "session": "When you lock, unlock or connect"}.get(kind, "Another kind of trigger")
    if kind == "weekly":
        names = [n for bit, n in _DAY_BITS if int(t.get("Days") or 0) & bit]
        every = int(t.get("WeeksInterval") or 1)
        when = ("Every week" if every <= 1 else f"Every {every} weeks") + (" on " + ", ".join(names) if names else "") + \
               (f" at {at}" if at else "")
    rep = _iso_duration(t.get("Every"))
    if rep:
        when += f", then {rep}"
    if t.get("Enabled") is False:
        when += " (this trigger is off)"
    return when


def describe_result(code):
    code = int(code or 0) & 0xFFFFFFFF
    if code in RESULTS:
        return RESULTS[code]
    return f"Code 0x{code:X}"


def _list(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def parse_tasks(text):
    """The JSON the list script printed -> a list of task dicts. Raises SchedError when it makes no sense."""
    text = (text or "").strip().lstrip("\ufeff")
    if not text:
        return []
    try:
        data = json.loads(text)
    except ValueError as e:
        raise SchedError("Windows' answer about the tasks could not be understood.") from e
    out = []
    for raw in _list(data):
        if not isinstance(raw, dict) or not raw.get("Name"):
            continue
        folder = str(raw.get("Path") or "\\")
        if not folder.endswith("\\"):
            folder += "\\"
        actions = [a for a in _list(raw.get("Actions")) if isinstance(a, dict)]
        triggers = [t for t in _list(raw.get("Triggers")) if isinstance(t, dict)]
        state = int(raw.get("State") or 0)
        first = actions[0] if actions else {}
        out.append({
            "path": folder + str(raw["Name"]), "name": str(raw["Name"]), "folder": folder,
            "state": STATES.get(state, "Unknown"), "enabled": state != 1,
            "author": str(raw.get("Author") or ""), "description": str(raw.get("Description") or ""),
            "user": str(raw.get("User") or ""), "highest": str(raw.get("RunLevel") or "").lower().startswith("highest"),
            "next": _pretty_time(raw.get("Next")), "last": _pretty_time(raw.get("Last")),
            "result": describe_result(raw.get("Result")) if raw.get("Last") else "Has not run yet",
            "last_raw": (str(raw.get("Last") or "")[:16]).replace(" ", "T"),
            "result_code": (int(raw.get("Result") or 0) & 0xFFFFFFFF) if raw.get("Last") else None,
            "program": str(first.get("Exe") or ""), "args": str(first.get("Args") or ""), "start_in": str(first.get("Dir") or ""),
            "actions": len(actions), "when": "; ".join(summarize_trigger(t) for t in triggers) or "Only when started by hand",
            "microsoft": folder.lower().startswith("\\microsoft\\"),
        })
    out.sort(key=lambda t: (t["folder"].lower(), t["name"].lower()))
    return out


def _pretty_time(iso):
    m = re.match(r"(\d{4}-\d\d-\d\d)T(\d\d:\d\d)", iso or "")
    return f"{m.group(1)} {m.group(2)}" if m else ""



# ------------------------------------------------------------------------------------------------ templates
def toolbox_exe():
    """The Toolbox program itself when this is the installed app; '' when it runs from the source code."""
    return sys.executable if getattr(sys, "frozen", False) else ""


_PS = "powershell.exe"
_PS_ARGS = "-NoProfile -WindowStyle Hidden -Command "


def templates():
    """Ready-made tasks for the New task window: [{"id", "name", "note", "spec"}]. The spec has the same fields as the
    window. A part between \u00ab \u00bb must be replaced by the person before the task can be made."""
    return [
        {"id": "temp", "name": "Clean the temporary files every week",
         "note": "Deletes what is in your temporary files folder every Sunday at 12:00. Files that are in use are skipped.",
         "spec": {"name": "Clean temporary files", "program": _PS,
                  "args": _PS_ARGS + '"Remove-Item $env:TEMP\\* -Recurse -Force -ErrorAction SilentlyContinue"',
                  "when": "weekly", "time": "12:00", "days": [6]}},
        {"id": "recycle", "name": "Empty the Recycle Bin every month",
         "note": "Empties the Recycle Bin on the first day of every month at 10:00. Anything in it is gone for good.",
         "spec": {"name": "Empty the Recycle Bin", "program": _PS,
                  "args": _PS_ARGS + '"Clear-RecycleBin -Force -ErrorAction SilentlyContinue"',
                  "when": "monthly", "time": "10:00", "day_of_month": 1}},
        {"id": "toolbox", "name": "Start Toolbox when I sign in",
         "note": "Opens Toolbox every time you sign in to Windows." + (
             "" if toolbox_exe() else " Press Browse and choose Toolbox.exe (this copy runs from the source code)."),
         "spec": {"name": "Start Toolbox", "program": toolbox_exe(), "args": "", "when": "logon", "time": "09:00"}},
        {"id": "workflow", "name": "Run one of my Workflows every night",
         "note": "Runs a Toolbox workflow at 03:00 even when Toolbox is closed (for example convert or compress what "
                 "is in a folder). Replace the part between \u00ab \u00bb in Extra options with the workflow's name." + (
             "" if toolbox_exe() else " Press Browse and choose Toolbox.exe (this copy runs from the source code)."),
         "spec": {"name": "Run a workflow", "program": toolbox_exe(), "args": '--workflow "\u00abworkflow name\u00bb"',
                  "when": "daily", "time": "03:00"}},
        {"id": "break", "name": "Remind me to take a break every hour",
         "note": "Shows a small message every hour: stand up, stretch, look away from the screen.",
         "spec": {"name": "Break reminder", "program": _PS,
                  "args": _PS_ARGS + "\"Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show("
                                     "'Time for a short break: stand up, stretch and look away from the screen.','Break reminder')\"",
                  "when": "repeat", "time": "09:00", "every": 60}},
        {"id": "shutdown", "name": "Shut the computer down every night",
         "note": "Starts a shutdown every day at 23:30 with a two minute warning. Type shutdown /a in a command window "
                 "to cancel it when it warns you.",
         "spec": {"name": "Nightly shutdown", "program": "shutdown.exe",
                  "args": '/s /t 120 /c "Toolbox: this computer shuts down in 2 minutes. Type shutdown /a to cancel."',
                  "when": "daily", "time": "23:30"}},
        {"id": "backup", "name": "Back up a folder every day",
         "note": "Copies a folder to another place every day at 20:00 (new and changed files only; nothing is deleted "
                 "from the copy). Replace the two parts between \u00ab \u00bb in Extra options.",
         "spec": {"name": "Back up a folder", "program": "robocopy.exe",
                  "args": '"\u00abfolder to back up\u00bb" "\u00abwhere to put the copy\u00bb" /E /XO /R:1 /W:1',
                  "when": "daily", "time": "20:00"}},
        {"id": "website", "name": "Open a website every weekday morning",
         "note": "Opens a web page in your browser at 09:00 on weekdays. Replace the part between \u00ab \u00bb in Extra options.",
         "spec": {"name": "Open a website", "program": "explorer.exe", "args": "\u00abwebsite address, like https://example.com\u00bb",
                  "when": "weekly", "time": "09:00", "days": [0, 1, 2, 3, 4]}},
    ]


def template_by_id(tid):
    for t in templates():
        if t["id"] == tid:
            return t
    return None


# ------------------------------------------------------------------------------------------------ run history
HISTORY_LOG = "Microsoft-Windows-TaskScheduler/Operational"
HISTORY_LIMIT = 800
HISTORY_SCRIPT = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'SilentlyContinue'
$log = Get-WinEvent -ListLog 'Microsoft-Windows-TaskScheduler/Operational'
$on = [bool]($log -and $log.IsEnabled)
$ev = @()
if ($on) {
  $ev = @(Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-TaskScheduler/Operational'; Id = 100,103,111,201,202 } -MaxEvents __LIMIT__ |
    ForEach-Object { [pscustomobject]@{ When = $_.TimeCreated.ToString('s'); Id = [int]$_.Id
      Props = @($_.Properties | ForEach-Object { [string]$_.Value }) } })
}
ConvertTo-Json -InputObject ([pscustomobject]@{ Enabled = $on; Events = $ev }) -Depth 4 -Compress
"""
_EVENT_KINDS = {100: "started", 201: "finished", 202: "failed", 103: "not started", 111: "stopped"}
KIND_TEXT = {"started": "Started", "finished": "Finished", "failed": "Failed", "not started": "Could not start",
             "stopped": "Stopped before it finished", "ran": "Ran"}


def parse_history(text):
    """The JSON the history script printed -> (log switched on?, [record]). A record is {"when" "YYYY-MM-DD HH:MM:SS",
    "task" (path), "kind", "result" (int or None)}, the newest first."""
    text = (text or "").strip().lstrip("\ufeff")
    if not text:
        return False, []
    try:
        data = json.loads(text)
    except ValueError as e:
        raise SchedError("Windows' answer about the history could not be understood.") from e
    if not isinstance(data, dict):
        return False, []
    out = []
    for ev in _list(data.get("Events")):
        if not isinstance(ev, dict):
            continue
        kind = _EVENT_KINDS.get(int(ev.get("Id") or 0))
        props = [str(p) for p in _list(ev.get("Props"))]
        if not kind or not props:
            continue
        result = None
        if kind in ("finished", "failed"):
            for p in reversed(props[1:]):
                if re.fullmatch(r"-?\d+", p.strip()):
                    result = int(p) & 0xFFFFFFFF
                    break
        when = str(ev.get("When") or "").replace("T", " ")[:19]
        out.append({"when": when, "task": props[0], "kind": kind, "result": result})
    out.sort(key=lambda r: r["when"], reverse=True)
    return bool(data.get("Enabled")), out


def record_text(rec):
    text = KIND_TEXT.get(rec["kind"], rec["kind"])
    if rec.get("result") is not None and rec["kind"] in ("finished", "failed", "ran"):
        text = describe_result(rec["result"]) if rec["kind"] != "failed" else "Failed: " + describe_result(rec["result"])
    return text


def record_is_problem(rec):
    if rec["kind"] in ("failed", "not started", "stopped"):
        return True
    return rec.get("result") not in (None, 0)


# What a result code means, and what to try. {code: (what happened, what to do)}
_WHY = {
    1: ("The program ran but ended with an error (exit code 1).", "Run the program by hand with the same arguments and read what it says."),
    2147942402: ("Windows could not find the program the task starts.", "The program was moved, renamed or deleted, or its path is wrong. Edit the task and pick the program again."),
    2147942667: ("The folder the task starts in does not exist.", "Edit the task and fix \"Start in\", or make the folder again."),
    2147942405: ("Windows refused access (access denied).", "The task's user is not allowed to run the program or to open its files. Try \"Run with highest privileges\" or another user."),
    2147750687: ("The task was told to start while it was still running from the last time.", "Make the run shorter, or space the triggers further apart."),
    2147943645: ("The task needs somebody to be signed in, and nobody was.", "Set the task to \"Run whether the user is logged on or not\", or only run it when you are signed in."),
    2147943726: ("Windows could not sign in as the task's user (wrong or changed password).", "Edit the task and enter the password again."),
    2147946720: ("The request was refused by the operator or administrator.", "Run the task as an administrator, or ask whoever manages this PC."),
    267014: ("Somebody (or something) stopped the task before it finished.", "If that was not you, check the task's time limit in its settings."),
    3221225786: ("The program was closed from outside while it was running (the console window was closed or Ctrl+C was used).", "Let the task finish, or make the program quit on its own."),
    3221225477: ("The program crashed (memory access violation).", "Update or reinstall the program; run it by hand to see if it crashes there too."),
    3221225781: ("The program could not start because a DLL it needs is missing.", "Reinstall the program or its runtime (for example the Visual C++ redistributable)."),
    3221225794: ("The program could not start because something it needs failed to start.", "Reinstall the program or its runtime, then try again."),
}


def explain_record(rec, task=None):
    """Why a line of the history counts as a problem, in plain words: what Windows reported, what it usually means and what
    to try. '' for a line that is fine. `task` (the task's own details) adds the program that was meant to start."""
    if not rec or not record_is_problem(rec):
        return ""
    kind, code = rec.get("kind"), rec.get("result")
    lines = []
    if kind == "not started":
        lines.append("Flagged because Windows could not start the task (Task Scheduler event 103).")
        lines.append("Windows does not say exactly why. The usual causes: the program or folder is gone, the user is not signed in, or the password changed.")
    elif kind == "stopped":
        lines.append("Flagged because the task was stopped before it finished (Task Scheduler event 111).")
        lines.append("Either somebody stopped it, or it ran longer than the time limit in its settings.")
    elif kind == "failed":
        lines.append("Flagged because Windows reported the run as failed (Task Scheduler event 202).")
    else:
        lines.append("Flagged because the task ended with a result other than 0 (0 means all went well).")
    if code is not None and code != 0:
        why = _WHY.get(int(code))
        lines.append(f"Result: {describe_result(code)}  (code 0x{int(code):X}, {int(code)}).")
        if why:
            lines.append(why[0])
            lines.append("What to try: " + why[1])
        elif int(code) < 0x10000:
            lines.append(f"The program itself ended with exit code {int(code)}. What that means is up to the program: run it by hand and read what it prints.")
        else:
            lines.append("Windows has no plain-words meaning for this code. Searching for the code number often finds it.")
    if task and task.get("program"):
        lines.append("The task starts: " + (task["program"] + (" " + task["args"] if task.get("args") else "")).strip())
    return "\n".join(lines)


class HistoryNotes:
    """Toolbox's own short notes about when each task last ran (kept in a small file). Windows' own history is switched
    off on most PCs, so every time the task list is read, a task whose 'last run' changed gets a line here."""
    LIMIT = 1500

    def __init__(self, path):
        self.path = path
        self.data = {"seen": {}, "records": []}
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                self.data["seen"] = {str(k): str(v) for k, v in (raw.get("seen") or {}).items()}
                self.data["records"] = [r for r in (raw.get("records") or []) if isinstance(r, dict) and r.get("task")]
        except (OSError, ValueError):
            pass

    def observe(self, tasks):
        """Note every task of ours (not Windows' own, which are too many) that ran since the last look; the first look
        notes each task's most recent run. Returns the number of new lines."""
        new = 0
        seen = self.data["seen"]
        for t in tasks:
            if t.get("microsoft"):
                continue
            last = t.get("last_raw") or ""
            if not last or seen.get(t["path"]) == last:
                continue
            seen[t["path"]] = last
            self.data["records"].append({"when": last + ":00", "task": t["path"], "kind": "ran",
                                         "result": t.get("result_code")})
            new += 1
        if new:
            self.data["records"] = self.data["records"][-self.LIMIT:]
            self.save()
        return new

    def records(self):
        out = []
        for r in self.data["records"]:
            out.append({"when": str(r.get("when") or "").replace("T", " ")[:19], "task": str(r["task"]), "kind": "ran",
                        "result": r.get("result")})
        return out

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f)
            os.replace(tmp, self.path)
        except OSError:
            pass


def merge_history(events, notes):
    """Windows' events plus Toolbox's own notes, newest first. A note is dropped when Windows has an event for the same
    task within two minutes (it would only repeat it)."""
    def when(r):
        try:
            return _dt.datetime.fromisoformat(r["when"])
        except ValueError:
            return None
    by_task = {}
    for e in events:
        w = when(e)
        if w:
            by_task.setdefault(e["task"].lower(), []).append(w)
    out = list(events)
    for n in notes:
        w = when(n)
        if w is None:
            continue
        if any(abs((w - x).total_seconds()) <= 120 for x in by_task.get(n["task"].lower(), [])):
            continue
        out.append(n)
    out.sort(key=lambda r: r["when"], reverse=True)
    return out


# ------------------------------------------------------------------------------------------------ making tasks
def valid_time(text):
    m = re.fullmatch(r"\s*(\d{1,2})[:.](\d\d)\s*", text or "")
    return bool(m and int(m.group(1)) < 24 and int(m.group(2)) < 60)


def norm_time(text):
    m = re.fullmatch(r"\s*(\d{1,2})[:.](\d\d)\s*", text)
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def valid_date(text):
    try:
        _dt.date.fromisoformat((text or "").strip())
        return True
    except ValueError:
        return False


def check_name(name):
    name = (name or "").strip()
    if not name:
        return "Give the task a name."
    if len(name) > 150:
        return "That name is too long."
    if any(c in name for c in BAD_NAME_CHARS):
        return "A task name can't contain any of these: " + " ".join(BAD_NAME_CHARS)
    return ""


def check_spec(spec, now=None):
    """'' when the spec can be turned into a task, else a sentence saying what to fix."""
    bad = check_name(spec.get("name"))
    if bad:
        return bad
    if not (spec.get("program") or "").strip():
        return "Choose the program (or script) the task should start."
    for key in ("program", "args", "start_in"):
        if PLACEHOLDER.search(spec.get(key) or ""):
            return "Replace the parts between \u00ab \u00bb with your own folder or address first."
    when = spec.get("when")
    if when not in WHEN_IDS:
        return "Choose when the task should run."
    if when in ("once", "daily", "weekly", "monthly", "repeat") and not valid_time(spec.get("time")):
        return "Type the time like 09:30 (hours and minutes)."
    if when == "once":
        if not valid_date(spec.get("date")):
            return "Type the date like 2026-12-31 (year-month-day)."
        start = _dt.datetime.fromisoformat(spec["date"].strip() + "T" + norm_time(spec["time"]) + ":00")
        if start <= (now or _dt.datetime.now()):
            return "That moment has already passed. Pick a time in the future."
    if when == "weekly" and not spec.get("days"):
        return "Tick at least one day of the week."
    if when == "monthly":
        try:
            d = int(spec.get("day_of_month"))
        except (TypeError, ValueError):
            return "Type the day of the month (1 to 31)."
        if not 1 <= d <= 31:
            return "Type the day of the month (1 to 31)."
    if when == "repeat":
        try:
            n = int(spec.get("every"))
        except (TypeError, ValueError):
            return "Type how often it should repeat, as a number."
        if not 1 <= n <= 24 * 60 * 30:
            return "Type a repeat time between 1 minute and 30 days."
    return ""


def _duration(minutes):
    minutes = int(minutes)
    d, rest = divmod(minutes, 1440)
    h, m = divmod(rest, 60)
    out = "P" + (f"{d}D" if d else "")
    if h or m or not d:
        out += "T" + (f"{h}H" if h else "") + (f"{m}M" if m or not h else "")
    return out


def current_user():
    dom = os.environ.get("USERDOMAIN") or os.environ.get("COMPUTERNAME") or ""
    try:
        name = getpass.getuser()
    except Exception:                                            # noqa: BLE001
        name = os.environ.get("USERNAME", "")
    return f"{dom}\\{name}" if dom and name else name


def build_xml(spec, now=None, user=None):
    """The Task Scheduler XML for `spec` (a dict, see check_spec). Raises SchedError if the spec is not valid."""
    bad = check_spec(spec, now)
    if bad:
        raise SchedError(bad)
    now = now or _dt.datetime.now()
    when = spec["when"]
    t = norm_time(spec["time"]) if spec.get("time") and valid_time(spec.get("time")) else now.strftime("%H:%M")
    day = (spec.get("date") or "").strip() if valid_date(spec.get("date")) else now.date().isoformat()
    start = f"{day}T{t}:00"
    if when == "once":
        trig = f"<TimeTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled></TimeTrigger>"
    elif when == "daily":
        trig = (f"<CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
                "<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>")
    elif when == "weekly":
        days = "".join(f"<{DAYS[i]} />" for i in sorted(set(int(i) for i in spec["days"])))
        trig = (f"<CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
                f"<ScheduleByWeek><DaysOfWeek>{days}</DaysOfWeek><WeeksInterval>1</WeeksInterval></ScheduleByWeek>"
                "</CalendarTrigger>")
    elif when == "monthly":
        months = "".join(f"<{m} />" for m in ("January", "February", "March", "April", "May", "June", "July",
                                              "August", "September", "October", "November", "December"))
        trig = (f"<CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
                f"<ScheduleByMonth><DaysOfMonth><Day>{int(spec['day_of_month'])}</Day></DaysOfMonth>"
                f"<Months>{months}</Months></ScheduleByMonth></CalendarTrigger>")
    elif when == "repeat":
        trig = (f"<TimeTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>"
                f"<Repetition><Interval>{_duration(spec['every'])}</Interval></Repetition></TimeTrigger>")
    elif when == "logon":
        trig = "<LogonTrigger><Enabled>true</Enabled></LogonTrigger>"
    else:
        trig = "<BootTrigger><Enabled>true</Enabled></BootTrigger>"
    user = user if user is not None else current_user()
    principal = ("<Principal id=\"Author\">" + (f"<UserId>{escape(user)}</UserId>" if user else "") +
                 "<LogonType>InteractiveToken</LogonType>"
                 f"<RunLevel>{'HighestAvailable' if spec.get('highest') else 'LeastPrivilege'}</RunLevel></Principal>")
    action = ("<Exec><Command>" + escape(spec["program"].strip()) + "</Command>" +
              (f"<Arguments>{escape(spec['args'].strip())}</Arguments>" if (spec.get("args") or "").strip() else "") +
              (f"<WorkingDirectory>{escape(spec['start_in'].strip())}</WorkingDirectory>" if (spec.get("start_in") or "").strip() else "") +
              "</Exec>")
    desc = escape((spec.get("description") or "").strip() or "Made with Toolbox")
    return ('<?xml version="1.0" encoding="UTF-16"?>\n'
            '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">'
            f"<RegistrationInfo><Description>{desc}</Description></RegistrationInfo>"
            f"<Triggers>{trig}</Triggers><Principals>{principal}</Principals>"
            "<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>"
            "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>"
            "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>"
            f"<StartWhenAvailable>{'true' if spec.get('catch_up', True) else 'false'}</StartWhenAvailable>"
            f"<WakeToRun>{'true' if spec.get('wake') else 'false'}</WakeToRun>"
            "<AllowStartOnDemand>true</AllowStartOnDemand><Enabled>true</Enabled>"
            "<ExecutionTimeLimit>PT0S</ExecutionTimeLimit></Settings>"
            f'<Actions Context="Author">{action}</Actions></Task>')


def spec_needs_admin(spec):
    return bool(spec.get("highest")) or spec.get("when") == "startup"


# ------------------------------------------------------------------------------------------------ the scheduler
class Scheduler:
    """Everything the tool does to scheduled tasks. `runner(argv)` -> (code, out, err); `elevator(argv)` -> code."""

    def __init__(self, runner=None, elevator=None, xml_dir=None):
        self.runner = runner or run_command
        self.elevator = elevator or run_elevated
        self.xml_dir = xml_dir

    def list(self):
        code, out, err = self.runner(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", LIST_SCRIPT])
        if code != 0 and not out.strip():
            raise SchedError("The task list could not be read" + (": " + err.strip()[:160] if err.strip() else "."))
        return parse_tasks(out)

    def _tn(self, path):
        path = path if path.startswith("\\") else "\\" + path
        return path

    def _schtasks(self, argv, as_admin=False):
        """Run schtasks. Raises NeedsAdmin when Windows says access is denied and as_admin is False."""
        full = ["schtasks.exe"] + argv
        if as_admin:
            code = self.elevator(full)
            if code != 0:
                raise SchedError("Windows could not do that, even with administrator permission.")
            return
        code, out, err = self.runner(full)
        if code == 0:
            return
        text = (err or out).strip()
        if is_denied(code, text):
            raise NeedsAdmin("Windows only lets an administrator do this.")
        raise SchedError(_clean_error(text))

    def create(self, spec, as_admin=False, now=None):
        xml = build_xml(spec, now)
        folder = self.xml_dir or tempfile.gettempdir()
        path = os.path.join(folder, f"toolbox-task-{os.getpid()}-{abs(hash(spec['name'])) % 100000}.xml")
        with open(path, "w", encoding="utf-16") as f:
            f.write(xml)
        try:
            self._schtasks(["/Create", "/TN", FOLDER + spec["name"].strip(), "/XML", path, "/F"], as_admin)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
        return FOLDER + spec["name"].strip()

    def history(self):
        """(Windows' history switched on?, records) from the Task Scheduler event log."""
        code, out, err = self.runner(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                                      HISTORY_SCRIPT.replace("__LIMIT__", str(HISTORY_LIMIT))])
        if code != 0 and not out.strip():
            raise SchedError("The history could not be read" + (": " + err.strip()[:160] if err.strip() else "."))
        return parse_history(out)

    def set_history_enabled(self, on, as_admin=False):
        """Switch Windows' task history on (or off). Needs an administrator."""
        argv = ["wevtutil.exe", "sl", HISTORY_LOG, "/e:" + ("true" if on else "false")]
        if as_admin:
            if self.elevator(argv) != 0:
                raise SchedError("Windows could not change the history, even with administrator permission.")
            return
        code, out, err = self.runner(argv)
        if code == 0:
            return
        text = (err or out).strip()
        if is_denied(code, text) or "privilege" in text.lower():
            raise NeedsAdmin("Windows only lets an administrator do this.")
        raise SchedError(_clean_error(text))

    def delete(self, path, as_admin=False):
        self._schtasks(["/Delete", "/TN", self._tn(path), "/F"], as_admin)

    def set_enabled(self, path, on, as_admin=False):
        self._schtasks(["/Change", "/TN", self._tn(path), "/ENABLE" if on else "/DISABLE"], as_admin)

    def run_now(self, path, as_admin=False):
        self._schtasks(["/Run", "/TN", self._tn(path)], as_admin)

    def stop(self, path, as_admin=False):
        self._schtasks(["/End", "/TN", self._tn(path)], as_admin)


def _clean_error(text):
    text = re.sub(r"^(ERROR|FOUT|FEHLER)\s*:\s*", "", (text or "").strip(), flags=re.I)
    return (text.splitlines()[0] if text else "Windows could not do that.")[:200]
