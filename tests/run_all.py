"""Runs every tests/test*.py in its own process and writes a summary (works on Windows and Linux).

  python tests/run_all.py                run everything, always exit 0 (report only)
  python tests/run_all.py --strict       exit 1 when a test fails that is not listed in tests/known_failures.txt
  python tests/run_all.py test_v31_sql   run just the tests whose name contains this
A test passes when it exits with code 0 and prints no line starting with "FAIL ".
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TIMEOUT = int(os.environ.get("TEST_TIMEOUT", "240"))
WORKERS = int(os.environ.get("TEST_WORKERS", "2"))


def _children(pid):
    try:
        import psutil
        return psutil.Process(pid).children(recursive=True)
    except Exception:                                              # noqa: BLE001 - psutil missing or the process is gone
        return []


def _kill_tree(procs):
    for p in procs:
        try:
            p.kill()
        except Exception:                                          # noqa: BLE001
            pass


def run_one(path):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT), str(HERE / "_ci"), env.get("PYTHONPATH", "")])   # (_ci: a missing screenshot program must not end a test)
    env["PYTHONIOENCODING"] = "utf-8"
    env["TOOLBOX_NO_KEYS_WINDOW"] = "1"
    home = tempfile.mkdtemp(prefix="tbhome_")                     # every test gets its own empty profile
    env["HOME"] = env["USERPROFILE"] = home
    start = time.time()
    seen = {}                                                      # programs the test started: pid -> (name, command line)
    leftovers = []
    # The output goes to a file, not a pipe: a program the test started and left running would keep a pipe open, and the run
    # would wait for it until the time limit even though the test itself had ended.
    with tempfile.TemporaryFile() as outf:
        proc = subprocess.Popen([sys.executable, "-X", "utf8", str(path)], cwd=str(HERE), env=env, stdout=outf,
                                stderr=subprocess.STDOUT)
        timed_out = False
        while True:
            try:
                proc.wait(timeout=0.5)
                break
            except subprocess.TimeoutExpired:
                for c in _children(proc.pid):
                    try:
                        seen[c.pid] = (c.name(), " ".join(c.cmdline())[:160], c)
                    except Exception:                              # noqa: BLE001
                        pass
                if time.time() - start > TIMEOUT:
                    timed_out = True
                    _kill_tree(_children(proc.pid))
                    proc.kill()
                    proc.wait()
                    break
        for pid, (name, cmd, c) in seen.items():
            try:
                if c.is_running():
                    leftovers.append(f"{name}: {cmd}")
                    c.kill()
            except Exception:                                      # noqa: BLE001
                pass
        outf.seek(0)
        out = outf.read().decode("utf-8", "replace")
    rc = -9 if timed_out else proc.returncode
    if timed_out:
        out += "\nTIMEOUT"
    fails = [ln.strip() for ln in out.splitlines() if ln.startswith("FAIL ")]
    lines = out.strip().splitlines()
    tail = "\n".join(lines[-60:] if timed_out else lines[-12:])
    res = {"test": path.name, "rc": rc, "fails": fails, "seconds": round(time.time() - start, 1),
           "ok": rc == 0 and not fails, "tail": tail}
    if leftovers:
        res["left_running"] = leftovers
    return res


def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")          # (the Windows console is cp1252: a symbol in the summary must not end the run)
    except (AttributeError, OSError):
        pass
    strict = "--strict" in argv
    words = [a for a in argv if not a.startswith("--")]
    tests = sorted(p for p in HERE.glob("test*.py") if not words or any(w in p.name for w in words))
    known = set()
    kf = HERE / "known_failures.txt"
    if kf.exists():
        known = {ln.split("#")[0].strip() for ln in kf.read_text(encoding="utf-8").splitlines() if ln.split("#")[0].strip()}
    print(f"Running {len(tests)} tests with {WORKERS} workers ...", flush=True)
    results = []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for res in pool.map(run_one, tests):
            results.append(res)
            print(("ok    " if res["ok"] else "FAIL  ") + res["test"] + f"  ({res['seconds']}s)", flush=True)
    bad = [r for r in results if not r["ok"]]
    new = [r for r in bad if r["test"] not in known]
    fixed = sorted(known - {r["test"] for r in bad})
    (HERE / "report.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    lines = [f"## Windows test run: {len(results) - len(bad)} of {len(results)} tests passed", ""]
    if new:
        lines += [f"### New failures ({len(new)})", ""]
        for r in new:
            lines += [f"**{r['test']}** (exit {r['rc']})", "```", *(r["fails"][:6] or [r["tail"]]), "```"]
    if bad and not new:
        lines += ["Every failure is one that is already listed in `known_failures.txt`.", ""]
    left = [r for r in results if r.get("left_running")]
    if left:
        lines += ["### Tests that left a program running (it was closed by the run)", ""]
        for r in left:
            lines += [f"- {r['test']}: " + "; ".join(r["left_running"][:3])]
        lines += [""]
    if fixed:
        lines += ["### Listed as failing but passing now (remove from known_failures.txt)", "", *[f"- {t}" for t in fixed], ""]
    text = "\n".join(lines)
    print("\n" + text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text + "\n")
    return 1 if (strict and new) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
