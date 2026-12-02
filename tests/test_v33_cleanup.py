import os, sys, tempfile, time, threading
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from toolbox_app import cleanup_engine as ce
fails = []
def check(c, m, extra=""):
    if not c: fails.append(m); print("FAIL", m, extra)
base = tempfile.mkdtemp()
env = {"TEMP": os.path.join(base, "temp"), "SystemRoot": os.path.join(base, "win"), "LOCALAPPDATA": os.path.join(base, "local"),
       "ProgramData": os.path.join(base, "pd")}
def mk(p, size, age_h=100):
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(b"x" * size)
    t = time.time() - age_h * 3600; os.utime(p, (t, t)); return p
t = env["TEMP"]
mk(os.path.join(t, "old1.tmp"), 1000); mk(os.path.join(t, "sub", "old2.tmp"), 2000); mk(os.path.join(t, "fresh.tmp"), 500, age_h=1)
mk(os.path.join(t, "sub2", "inner", "o.tmp"), 300)
wu = os.path.join(env["SystemRoot"], "SoftwareDistribution", "Download"); mk(os.path.join(wu, "a.cab"), 4000); mk(os.path.join(wu, "x", "b.dat"), 100)
mk(os.path.join(env["LOCALAPPDATA"], "Microsoft", "Windows", "Explorer", "thumbcache_256.db"), 700)
mk(os.path.join(env["LOCALAPPDATA"], "Microsoft", "Windows", "Explorer", "keepme.txt"), 50)
mk(os.path.join(env["LOCALAPPDATA"], "CrashDumps", "app.dmp"), 9000, age_h=1)
outside = os.path.join(base, "outside"); mk(os.path.join(outside, "precious.txt"), 10)
os.symlink(outside, os.path.join(t, "linkdir"))
os.symlink(os.path.join(outside, "precious.txt"), os.path.join(t, "linkfile"))

cats = ce.categories(env)
ids = [c.id for c in cats]
check({"user_temp", "win_temp", "win_update", "thumbs", "crash_dumps", "wer"} <= set(ids), "categories exist", ids)
check(all(c.name and c.desc and c.paths for c in cats), "every category has a name, text and paths")
check(ce.categories({}) == [], "no categories without a base folder")

s = ce.scan(env=env, admin=False)
check(s["user_temp"]["files"] == 3 and s["user_temp"]["bytes"] == 3300, "user temp numbers", s["user_temp"])
check(s["user_temp"]["skipped_recent"] == 1, "recent skipped")
check(s["win_update"]["needs_admin"] is True and s["win_update"]["bytes"] == 4100, "needs admin shown", s["win_update"])
check(s["win_temp"]["missing"] is True, "missing folder")
check(s["thumbs"]["files"] == 1 and s["thumbs"]["bytes"] == 700, "thumb pattern only")
check(s["crash_dumps"]["files"] == 1 and s["crash_dumps"]["bytes"] == 9000 and s["crash_dumps"]["skipped_recent"] == 0, "crash dumps have no age limit")
check(os.path.exists(os.path.join(t, "old1.tmp")), "scan removes nothing")
s2 = ce.scan(ids=["thumbs"], env=env, admin=True); check(list(s2) == ["thumbs"], "ids limit")

# clean without admin: update download is not touched
calls = []
r = ce.clean(["user_temp", "win_update"], env=env, admin=False, runner=lambda a: calls.append(a))
check(r["needs_admin"] == ["win_update"] and os.path.exists(os.path.join(wu, "a.cab")), "admin category untouched without admin")
check(not os.path.exists(os.path.join(t, "old1.tmp")) and not os.path.exists(os.path.join(t, "sub", "old2.tmp")), "old temp removed")
check(os.path.exists(os.path.join(t, "fresh.tmp")), "fresh temp kept")
check(os.path.exists(os.path.join(outside, "precious.txt")), "files behind links are never touched")
check(os.path.islink(os.path.join(t, "linkdir")) and os.path.islink(os.path.join(t, "linkfile")), "links left alone")
check(os.path.isdir(t), "the folder itself stays")
check(not os.path.exists(os.path.join(t, "sub")) and not os.path.exists(os.path.join(t, "sub2")), "empty folders tidied")
check(r["freed"] == 3300 and r["by_category"]["user_temp"]["removed"] == 3, "freed bytes", r)
check(calls == [], "no service commands without admin")

# with admin: services are stopped and started again
class R:
    def __init__(s, out=""): s.stdout = out
log = []
def runner(a):
    log.append(a)
    if a[:2] == ["sc", "query"]: return R("STATE : 4 RUNNING" if a[2] == "wuauserv" else "STATE : 1 STOPPED")
    return R()
r = ce.clean(["win_update"], env=env, admin=True, runner=runner)
check(not os.path.exists(os.path.join(wu, "a.cab")) and os.path.isdir(wu) and not os.path.exists(os.path.join(wu, "x")), "update downloads removed, folder stays")
check(["net", "stop", "wuauserv"] in log and ["net", "start", "wuauserv"] in log and ["net", "stop", "bits"] not in log, "services", log)
check(log.index(["net", "stop", "wuauserv"]) < log.index(["net", "start", "wuauserv"]), "stop before start")
check(r["freed"] == 4100, "freed update bytes", r)

# thumbs: only matching files go
r = ce.clean(["thumbs"], env=env, admin=False)
check(not os.path.exists(os.path.join(env["LOCALAPPDATA"], "Microsoft", "Windows", "Explorer", "thumbcache_256.db"))
      and os.path.exists(os.path.join(env["LOCALAPPDATA"], "Microsoft", "Windows", "Explorer", "keepme.txt")), "pattern respected")
# a failing remove is skipped, not fatal
mk(os.path.join(t, "locked.tmp"), 10)
orig = ce._remove_file
def bad(p): raise PermissionError("in use")
ce._remove_file = bad
r = ce.clean(["user_temp"], env=env, admin=False); ce._remove_file = orig
check(r["skipped"] >= 1 and r["freed"] == 0 and os.path.exists(os.path.join(t, "locked.tmp")), "failure skipped", r)
check(r["by_category"]["user_temp"]["failed_paths"], "failed paths reported")
# cancel
ev = threading.Event(); ev.set()
try: ce.scan(env=env, cancel=ev, admin=True); check(False, "cancel raised")
except ce.Cancelled: pass
# unknown ids ignored
check(ce.clean(["nothing"], env=env)["removed"] == 0, "unknown id")
check(ce.by_id("thumbs", env).patterns and ce.by_id("zz", env) is None, "by_id")
if sys.platform != "win32": check(ce.recycle_bin_size() is None and ce.empty_recycle_bin() is False, "recycle bin calls are Windows only")
print("FAILED" if fails else "OK cleanup", len(fails)); sys.exit(1 if fails else 0)
