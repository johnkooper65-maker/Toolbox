"""Cleanup engine (Explorer Tools > Cleanup): the leftovers Windows keeps and never tidies up - temporary files, old
Windows update downloads, crash dumps, error reports, thumbnail caches and so on.

`scan()` only measures: for every kind of leftover it reports how many files and how many bytes it holds. `clean()` then
removes what the person ticked, and only that. Safety rules that hold for every kind:
  - only the folders listed in `categories()` are ever touched, and nothing outside them (every path is checked again
    right before it is removed, so a link or junction can't lead out of the folder),
  - links and junctions are never followed (they are skipped, not deleted),
  - recent files are left alone ("a program may still be using it"): for the temp folders anything changed in the last
    day, and files that are in use simply stay (they are counted as "skipped"),
  - the folders themselves stay; only what is inside goes,
  - the folders that need administrator rights are skipped (and say so) when Toolbox isn't running as administrator.
No screen code in here: the tab and the tests use these functions."""
import fnmatch
import os
import subprocess
import time

HOUR = 3600
DAY = 86400


class Cancelled(Exception):
    pass


class Category:
    """One kind of leftover: where it lives, how recent files are treated, whether it needs administrator rights."""

    def __init__(self, cid, name, desc, paths, admin=False, min_age=0, patterns=None, services=(), recommended=True,
                 warning=""):
        self.id, self.name, self.desc = cid, name, desc
        self.paths = [p for p in paths if p]
        self.admin = admin
        self.min_age = min_age                  # seconds: files changed more recently than this are left alone
        self.patterns = patterns                # only files whose name matches one of these (None = everything inside)
        self.services = tuple(services)         # Windows services to stop while cleaning (and start again after)
        self.recommended = recommended          # ticked by default
        self.warning = warning


def _join(env, key, *parts):
    base = env.get(key)
    return os.path.join(base, *parts) if base else ""


def categories(env=None):
    """The kinds of leftover this PC can have. `env` is the environment (tests give their own folders)."""
    env = os.environ if env is None else env
    root = env.get("SystemRoot") or env.get("windir") or ""
    local = env.get("LOCALAPPDATA", "")
    data = env.get("ProgramData", "")
    temp = env.get("TEMP") or env.get("TMP") or ""
    cats = [
        Category("user_temp", "Temporary files (your account)",
                 "Files programs left in your TEMP folder. Anything changed in the last day is kept in case it is in use.",
                 [temp], min_age=DAY),
        Category("win_temp", "Temporary files (Windows)", "Files in the Windows Temp folder. Needs administrator rights.",
                 [os.path.join(root, "Temp") if root else ""], admin=True, min_age=DAY),
        Category("win_update", "Old Windows Update downloads",
                 "Update files Windows keeps in SoftwareDistribution after installing them. Windows downloads again what it "
                 "still needs. Needs administrator rights.",
                 [os.path.join(root, "SoftwareDistribution", "Download") if root else ""], admin=True,
                 services=("wuauserv", "bits")),
        Category("delivery_opt", "Delivery Optimization cache",
                 "Update pieces Windows keeps to share with other PCs. Needs administrator rights.",
                 [os.path.join(root, "ServiceProfiles", "NetworkService", "AppData", "Local", "Microsoft", "Windows",
                               "DeliveryOptimization", "Cache") if root else ""], admin=True,
                 services=("DoSvc",)),
        Category("thumbs", "Thumbnail cache",
                 "Pictures of your files that Explorer saved. They are made again when needed.",
                 [os.path.join(local, "Microsoft", "Windows", "Explorer") if local else ""], patterns=["thumbcache_*.db", "iconcache_*.db"],
                 min_age=HOUR),
        Category("crash_dumps", "Crash dumps",
                 "Memory dumps programs and Windows wrote after a crash. Only useful to someone fixing the crash.",
                 [os.path.join(local, "CrashDumps") if local else "", os.path.join(root, "Minidump") if root else ""]),
        Category("wer", "Windows error reports",
                 "Reports about crashes that were queued or kept to be sent to Microsoft.",
                 [os.path.join(data, "Microsoft", "Windows", "WER", "ReportArchive") if data else "",
                  os.path.join(data, "Microsoft", "Windows", "WER", "ReportQueue") if data else "",
                  os.path.join(local, "Microsoft", "Windows", "WER", "ReportArchive") if local else ""], admin=False),
        Category("win_logs", "Windows setup and update logs",
                 "Old log files from Windows setup and updates. Needs administrator rights.",
                 [os.path.join(root, "Logs", "CBS") if root else "", os.path.join(root, "Panther") if root else ""],
                 admin=True, patterns=["*.log", "*.cab", "*.etl"], min_age=7 * DAY, recommended=False),
    ]
    return [c for c in cats if c.paths]


def by_id(cid, env=None):
    return next((c for c in categories(env) if c.id == cid), None)


def is_admin():
    try:
        from toolbox_app import registry_engine
        return bool(registry_engine.is_admin())
    except Exception:                                   # noqa: BLE001
        return False


# ---------------------------------------------------------------------------------------------- walking
def _is_link(path):
    try:
        if os.path.islink(path):
            return True
        junction = getattr(os.path, "isjunction", None)
        return bool(junction and junction(path))
    except OSError:
        return True


def _inside(path, root):
    """True when `path` really is below `root` (symlinks resolved), never `root` itself."""
    try:
        a = os.path.normcase(os.path.realpath(path))
        b = os.path.normcase(os.path.realpath(root))
        return a != b and os.path.commonpath([a, b]) == b
    except (ValueError, OSError):
        return False


def _matches(name, patterns):
    return patterns is None or any(fnmatch.fnmatch(name.lower(), p.lower()) for p in patterns)


def _walk(root, cat, now, cancel=None):
    """Yield (path, size, is_old_enough, is_dir) for every file in `root` that belongs to the category, and the
    folders below it (children first is not needed here: clean() handles folders after their files)."""
    stack = [root]
    while stack:
        cur = stack.pop()
        if cancel is not None and cancel.is_set():
            raise Cancelled("Stopped.")
        try:
            it = os.scandir(cur)
        except OSError:
            continue
        with it:
            entries = list(it)                  # read the folder first: files are removed while it is walked
        for entry in entries:
            try:
                if _is_link(entry.path):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    stack.append(entry.path)
                    yield entry.path, 0, True, True
                    continue
                st = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if not _matches(entry.name, cat.patterns):
                continue
            yield entry.path, st.st_size, (now - st.st_mtime) >= cat.min_age, False


def scan(ids=None, env=None, cancel=None, progress=None, now=None, admin=None):
    """Measure the leftovers. Returns {category id: {"category", "files", "bytes", "skipped_recent", "needs_admin",
    "missing"}}. Nothing is removed. `ids` limits it to some categories."""
    now = time.time() if now is None else now
    admin = is_admin() if admin is None else admin
    out = {}
    for cat in categories(env):
        if ids is not None and cat.id not in ids:
            continue
        info = {"category": cat, "files": 0, "bytes": 0, "skipped_recent": 0, "needs_admin": cat.admin and not admin,
                "missing": True}
        for root in cat.paths:
            if not os.path.isdir(root):
                continue
            info["missing"] = False
            for path, size, old_enough, is_dir in _walk(root, cat, now, cancel):
                if is_dir:
                    continue
                if old_enough:
                    info["files"] += 1
                    info["bytes"] += size
                else:
                    info["skipped_recent"] += 1
            if progress is not None:
                progress(cat.id, info["files"], info["bytes"])
        out[cat.id] = info
    return out


# ---------------------------------------------------------------------------------------------- cleaning
def _service_state(name, runner):
    try:
        r = runner(["sc", "query", name])
        text = (r.stdout or "") if hasattr(r, "stdout") else str(r)
        return "RUNNING" in text.upper()
    except Exception:                                   # noqa: BLE001
        return False


def _default_runner(args):
    return subprocess.run(args, capture_output=True, text=True, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _remove_file(path):
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    os.remove(path)


def clean_category(cat, now=None, cancel=None, progress=None, admin=None, runner=None):
    """Remove what belongs to one category. Returns {"freed", "removed", "skipped", "failed_paths"}. A category that
    needs administrator rights isn't touched without them."""
    now = time.time() if now is None else now
    admin = is_admin() if admin is None else admin
    runner = runner or _default_runner
    res = {"freed": 0, "removed": 0, "skipped": 0, "needs_admin": False, "failed_paths": []}
    if cat.admin and not admin:
        res["needs_admin"] = True
        return res
    stopped = []
    for svc in cat.services:                             # stop what holds the files; start it again afterwards
        if _service_state(svc, runner):
            try:
                runner(["net", "stop", svc])
                stopped.append(svc)
            except Exception:                           # noqa: BLE001
                pass
    try:
        for root in cat.paths:
            if not os.path.isdir(root):
                continue
            dirs = []
            for path, size, old_enough, is_dir in _walk(root, cat, now, cancel):
                if is_dir:
                    dirs.append(path)
                    continue
                if not old_enough:
                    res["skipped"] += 1
                    continue
                if not _inside(path, root) or _is_link(path):
                    res["skipped"] += 1
                    continue
                try:
                    _remove_file(path)
                except OSError:
                    res["skipped"] += 1                  # in use or no permission: it stays
                    res["failed_paths"].append(path)
                    continue
                res["freed"] += size
                res["removed"] += 1
                if progress is not None and res["removed"] % 50 == 0:
                    progress(cat.id, res["removed"], res["freed"])
            if cat.patterns is None:                     # tidy up the folders that are empty now (never the root itself)
                for d in sorted(dirs, key=len, reverse=True):
                    if _inside(d, root) and not _is_link(d):
                        try:
                            os.rmdir(d)
                        except OSError:
                            pass
    finally:
        for svc in stopped:
            try:
                runner(["net", "start", svc])
            except Exception:                           # noqa: BLE001
                pass
    return res


def clean(ids, env=None, cancel=None, progress=None, now=None, admin=None, runner=None):
    """Clean the ticked categories. Returns {"freed", "removed", "skipped", "by_category": {id: result}, "needs_admin": [ids]}."""
    wanted = set(ids or ())
    total = {"freed": 0, "removed": 0, "skipped": 0, "by_category": {}, "needs_admin": []}
    for cat in categories(env):
        if cat.id not in wanted:
            continue
        r = clean_category(cat, now=now, cancel=cancel, progress=progress, admin=admin, runner=runner)
        total["by_category"][cat.id] = r
        total["freed"] += r["freed"]
        total["removed"] += r["removed"]
        total["skipped"] += r["skipped"]
        if r["needs_admin"]:
            total["needs_admin"].append(cat.id)
    return total


# ---------------------------------------------------------------------------------------------- as administrator
# "Clean as administrator": Toolbox keeps running as it is; only the cleaning is done by a windowless helper that Windows
# starts after the person said Yes to its permission prompt. The helper is the same program with a flag (see main.py).
ELEVATED_FLAG = "--toolbox-elevated-cleanup"
EXIT_OK, EXIT_BAD_JOB, EXIT_FAILED, EXIT_NOT_ADMIN, EXIT_TIMEOUT = 0, 2, 4, 5, 6
ELEVATED_MESSAGES = {
    EXIT_BAD_JOB: "The helper could not read what to clean. Nothing was deleted.",
    EXIT_FAILED: "The cleanup could not finish, even with administrator permission.",
    EXIT_NOT_ADMIN: "Windows did not give the helper administrator permission. Nothing was deleted.",
    EXIT_TIMEOUT: "The helper is taking very long, so Toolbox stopped waiting. It may still finish: press Scan later.",
}
RESULT_PREFIX = "toolbox_cleanup_"


def encode_job(ids, out_path):
    import base64
    import json
    return base64.urlsafe_b64encode(json.dumps({"ids": list(ids), "out": out_path}).encode("utf-8")).decode("ascii")


def decode_job(text):
    """(ids, out path) from the helper's argument, or None when it is not a job."""
    import base64
    import json
    try:
        data = json.loads(base64.urlsafe_b64decode(str(text).encode("ascii")).decode("utf-8"))
        ids, out = data["ids"], data["out"]
    except Exception:                                   # noqa: BLE001
        return None
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids) or not isinstance(out, str):
        return None
    return ids, out


def _result_path_ok(path, tempdir=None):
    """The helper only writes its answer into the TEMP folder, to a file named like ours (it has administrator rights)."""
    import tempfile
    tempdir = tempdir or tempfile.gettempdir()
    folder = os.path.normcase(os.path.abspath(os.path.dirname(path)))
    return (folder == os.path.normcase(os.path.abspath(tempdir)) and os.path.basename(path).startswith(RESULT_PREFIX)
            and path.lower().endswith(".json"))


def elevated_main(job, admin_check=None, cleaner=None, env=None, tempdir=None):
    """What the helper does (called from main.py). Returns the exit code."""
    import json
    decoded = decode_job(job)
    if decoded is None:
        return EXIT_BAD_JOB
    ids, out = decoded
    known = {c.id for c in categories(env)}
    ids = [i for i in ids if i in known]
    if not ids:
        return EXIT_BAD_JOB
    if not (admin_check or is_admin)():
        return EXIT_NOT_ADMIN
    try:
        res = (cleaner or clean)(ids, env=env, admin=True)
    except Exception:                                   # noqa: BLE001
        return EXIT_FAILED
    try:
        if _result_path_ok(out, tempdir):
            slim = {"freed": res["freed"], "removed": res["removed"], "skipped": res["skipped"]}
            with open(out, "w", encoding="utf-8") as f:
                json.dump(slim, f)
    except Exception:                                   # noqa: BLE001 - the answer is a nicety, the cleaning is done
        pass
    return EXIT_OK


def helper_command(frozen=None, executable=None, script_root=None):
    """(program, [arguments before the job text]) that starts the helper."""
    import sys
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    exe = executable or sys.executable
    if frozen:
        return exe, [ELEVATED_FLAG]
    root = script_root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = ("import sys; sys.path.insert(0, %r); from toolbox_app.cleanup_engine import elevated_main; "
            "sys.exit(elevated_main(sys.argv[1]))" % root)
    return exe, ["-c", code]


def run_elevated(ids, launcher=None, tempdir=None):
    """Ask Windows for administrator permission and clean `ids` there. Returns (exit code, result or None); raises
    registry_engine.ElevationDeclined when the person said No. `launcher(program, args, job)` is replaced in tests."""
    import json
    import tempfile
    from toolbox_app import registry_engine
    folder = tempdir or tempfile.gettempdir()
    out = os.path.join(folder, "%s%d.json" % (RESULT_PREFIX, os.getpid()))
    try:
        os.remove(out)
    except OSError:
        pass
    program, args = helper_command()
    run = launcher or (lambda p, a, j: registry_engine._shell_runas(p, a, j, wait_seconds=1800))
    code = run(program, args, encode_job(ids, out))
    result = None
    try:
        with open(out, encoding="utf-8") as f:
            result = json.load(f)
    except (OSError, ValueError):
        result = None
    try:
        os.remove(out)
    except OSError:
        pass
    return code, result


# ---------------------------------------------------------------------------------------------- the Recycle Bin
def recycle_bin_size():
    """(items, bytes) in the Recycle Bin, or None where that can't be read (not Windows)."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class SHQUERYRBINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_longlong), ("i64NumItems", ctypes.c_longlong)]
        info = SHQUERYRBINFO()
        info.cbSize = ctypes.sizeof(info)
        if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) != 0:
            return None
        return int(info.i64NumItems), int(info.i64Size)
    except Exception:                                   # noqa: BLE001
        return None


def empty_recycle_bin():
    """Empty the Recycle Bin (Windows). True on success. Only called after the person confirmed."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        flags = 0x1 | 0x2 | 0x4                         # no confirmation, no progress window, no sound
        return ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, flags) in (0, -2147418113)
    except Exception:                                   # noqa: BLE001
        return False
