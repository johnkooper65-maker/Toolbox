"""36: Cleanup > 'Clean as administrator...' (engine helper + tab)."""
import os, sys, tempfile, time, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
base = tempfile.mkdtemp()
os.environ["TEMP"] = os.path.join(base, "temp"); os.environ["TMP"] = os.environ["TEMP"]
os.environ["LOCALAPPDATA"] = os.path.join(base, "local"); os.environ["SystemRoot"] = os.path.join(base, "win"); os.environ["ProgramData"] = os.path.join(base, "pd")
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app import launcher, killswitch as ks, cleanup_engine as ce, registry_engine as re_
from toolbox_app.tools import cleanuptab as ct
from toolbox_app.core import save_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
def mk(p, size, age_h=100):
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(b"x" * size)
    t = time.time() - age_h * 3600; os.utime(p, (t, t))

# ---------------- engine
ids = ["user_temp", "win_update"]; out = os.path.join(tempfile.gettempdir(), "toolbox_cleanup_1.json")
check("a job round-trips", ce.decode_job(ce.encode_job(ids, out)) == (ids, out))
check("junk is not a job", ce.decode_job("???") is None and ce.decode_job(ce.encode_job([1], out)) is None)
env = {"TEMP": os.path.join(base, "e_temp"), "SystemRoot": os.path.join(base, "e_win"), "LOCALAPPDATA": os.path.join(base, "e_local"), "ProgramData": os.path.join(base, "e_pd")}
mk(os.path.join(env["TEMP"], "a.tmp"), 4000); mk(os.path.join(env["SystemRoot"], "SoftwareDistribution", "Download", "u.cab"), 9000)
mk(os.path.join(env["SystemRoot"], "Temp", "w.tmp"), 500)
tdir = tempfile.mkdtemp(); res_path = os.path.join(tdir, "toolbox_cleanup_9.json")
job = ce.encode_job(["user_temp", "win_update", "nonsense"], res_path)
check("without administrator rights the helper refuses and deletes nothing", ce.elevated_main(job, admin_check=lambda: False, env=env, tempdir=tdir) == ce.EXIT_NOT_ADMIN
      and os.path.exists(os.path.join(env["TEMP"], "a.tmp")))
check("a bad job is refused", ce.elevated_main("zzz", admin_check=lambda: True, env=env) == ce.EXIT_BAD_JOB
      and ce.elevated_main(ce.encode_job(["nonsense"], res_path), admin_check=lambda: True, env=env) == ce.EXIT_BAD_JOB)
code = ce.elevated_main(job, admin_check=lambda: True, env=env, tempdir=tdir)
check("with them it cleans, admin-only lines included", code == ce.EXIT_OK and not os.path.exists(os.path.join(env["TEMP"], "a.tmp"))
      and not os.path.exists(os.path.join(env["SystemRoot"], "SoftwareDistribution", "Download", "u.cab")))
check("it leaves the Windows Temp line alone when not asked for", os.path.exists(os.path.join(env["SystemRoot"], "Temp", "w.tmp")))
r = json.load(open(res_path)); check("and writes what it did", r["removed"] == 2 and r["freed"] == 13000, r)
elsewhere = os.path.join(base, "somewhere", "toolbox_cleanup_9.json"); os.makedirs(os.path.dirname(elsewhere))
mk(os.path.join(env["TEMP"], "b.tmp"), 10)
ce.elevated_main(ce.encode_job(["user_temp"], elsewhere), admin_check=lambda: True, env=env, tempdir=tdir)
check("the helper never writes its answer outside the TEMP folder", not os.path.exists(elsewhere))
bad_name = os.path.join(tdir, "evil.json")
ce.elevated_main(ce.encode_job(["user_temp"], bad_name), admin_check=lambda: True, env=env, tempdir=tdir)
check("nor a file with another name", not os.path.exists(bad_name))
check("a crash in the cleaning gives the failed code", ce.elevated_main(job, admin_check=lambda: True, env=env, tempdir=tdir, cleaner=lambda *a, **k: 1 / 0) == ce.EXIT_FAILED)
prog, args = ce.helper_command(frozen=True, executable="C:\\T\\Toolbox.exe"); check("frozen helper command", (prog, args) == ("C:\\T\\Toolbox.exe", ["--toolbox-elevated-cleanup"]))
prog, args = ce.helper_command(frozen=False, executable="python", script_root="/x"); check("source helper command", prog == "python" and args[0] == "-c" and "cleanup_engine" in args[1])
seen = []
def fake_launcher(program, a, jobtext):
    seen.append((program, a, jobtext)); i, o = ce.decode_job(jobtext)
    json.dump({"freed": 1234, "removed": 3, "skipped": 1}, open(o, "w")); return 0
code, res = ce.run_elevated(["user_temp"], launcher=fake_launcher, tempdir=tdir)
check("run_elevated hands the job over and reads the answer", code == 0 and res == {"freed": 1234, "removed": 3, "skipped": 1} and seen[0][2], (code, res))
check("and removes its answer file", not [f for f in os.listdir(tdir) if f.startswith("toolbox_cleanup_") and f != "toolbox_cleanup_9.json"])
def declined(*a): raise re_.ElevationDeclined("Cancelled.")
try: ce.run_elevated(["user_temp"], launcher=declined, tempdir=tdir); got = None
except re_.ElevationDeclined: got = "declined"
check("saying No to Windows raises ElevationDeclined", got == "declined")
check("main.py hands the flag to the helper", "--toolbox-elevated-cleanup" in open(os.path.join(os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"), "main.py")).read())

# ---------------- the tab
t = os.environ["TEMP"]; mk(os.path.join(t, "a.tmp"), 4000)
wu = os.path.join(os.environ["SystemRoot"], "SoftwareDistribution", "Download"); mk(os.path.join(wu, "u.cab"), 9000)
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("1100x850+0+0")
app = launcher.Launcher(root)
def pump(s=.3):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
def pump_until(f, tt=10):
    e = time.time() + tt
    while time.time() < e and not f(): root.update(); time.sleep(.02)
    return f()
pump(.8)
ct.CleanupTab.admin_check = staticmethod(lambda: False)
ct.CleanupTab.bin_size = staticmethod(lambda: (0, 0))
ct.CleanupTab.can_elevate = staticmethod(lambda: True)
calls = []
ct.CleanupTab.elevator = staticmethod(lambda ids: (calls.append(list(ids)), (0, {"freed": 13000, "removed": 2, "skipped": 0}))[1])
app.open_tool_tab("Explorer Tools", "cleanup"); pump(.4)
tab = app._opened_tool.cleanup_tab
check("the button exists, disabled before a scan", tab.admin_btn.cget("text") == "Clean as administrator..." and str(tab.admin_btn.cget("state")) == "disabled")
check("pressing it before a scan is refused", tab.clean_as_admin() is False and calls == [])
tab.start_scan(); check("scan finishes", pump_until(lambda: not tab.busy and tab.found))
tab.ticked.add("win_update"); tab.update_buttons()
check("after a scan the button is on, and the admin-only line counts for it (not for the normal button)",
      str(tab.admin_btn.cget("state")) == "normal" and any(c.id == "win_update" for c in tab.runnable_admin()) and all(c.id != "win_update" for c in tab.runnable()))
asked = []
ct.CleanupTab.confirm = staticmethod(lambda title, text, parent: (asked.append(text), False)[1])
check("declining the question does nothing", tab.clean_as_admin() is False and calls == [] and "administrator" in asked[0] and "Windows will ask" in asked[0] and "Old Windows Update downloads" in asked[0], asked)
ct.CleanupTab.confirm = staticmethod(lambda title, text, parent: True)
check("confirming starts the helper with the ticked lines, admin-only ones included", tab.clean_as_admin() is True and tab.busy)
check("it is done", pump_until(lambda: calls and not tab.busy))
check("the helper got the right ids", calls and "win_update" in calls[0] and "user_temp" in calls[0], calls)
pump_until(lambda: "leftovers found" in tab.status.cget("text"))
check("the result is shown in front of the new scan", "Freed 12.7 KB (2 files) as administrator" in tab.status.cget("text") and "leftovers found" in tab.status.cget("text"), tab.status.cget("text"))
# declined at the Windows prompt
def decl(ids): raise re_.ElevationDeclined("Cancelled.")
ct.CleanupTab.elevator = staticmethod(decl)
tab.ticked.add("win_update"); tab.update_buttons()
tab.clean_as_admin(); pump_until(lambda: not tab.busy)
pump_until(lambda: "leftovers found" in tab.status.cget("text") or "Cancelled" in tab.status.cget("text"))
check("No at the Windows prompt: nothing is deleted and it says so", "Cancelled" in tab.status.cget("text") and os.path.exists(os.path.join(t, "a.tmp")), tab.status.cget("text"))
# helper failures
ct.CleanupTab.elevator = staticmethod(lambda ids: (ce.EXIT_NOT_ADMIN, None))
tab.update_buttons(); tab.clean_as_admin(); pump_until(lambda: not tab.busy)
check("a helper without rights is explained", "did not give the helper administrator permission" in tab.status.cget("text") or "Windows did not give" in tab.status.cget("text"), tab.status.cget("text"))
ct.CleanupTab.elevator = staticmethod(lambda ids: (0, None))
pump_until(lambda: not tab.busy); tab.update_buttons(); tab.clean_as_admin(); pump_until(lambda: not tab.busy)
check("an answer without details still says it was cleaned", "administrator" in tab.status.cget("text").lower(), tab.status.cget("text"))
# already administrator: nothing to ask
ct.CleanupTab.admin_check = staticmethod(lambda: True)
pump_until(lambda: not tab.busy); tab.start_scan(); pump_until(lambda: not tab.busy and tab.found)
check("already administrator: the button says so and is off, and the normal button covers the admin lines",
      tab.admin_btn.cget("text") == "Running as administrator" and str(tab.admin_btn.cget("state")) == "disabled" and any(c.id == "win_update" for c in tab.runnable()))
check("and pressing it does nothing", tab.clean_as_admin() is False)
root.destroy(); print("FAILS:", fails); sys.exit(1 if fails else 0)
