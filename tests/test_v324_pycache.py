"""Running main.py from the source keeps the compiled files out of the project folder."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
src = Path("/home/claude/stage/toolbox")
work = Path(tempfile.mkdtemp()) / "proj"
shutil.copytree(src, work, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "vendor"))
home = Path(tempfile.mkdtemp())
env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), LOCALAPPDATA=str(home / "Local"))
env.pop("PYTHONPYCACHEPREFIX", None); env.pop("PYTHONDONTWRITEBYTECODE", None)
# what main.py does first, then import the package the way the app does
code = ("import runpy,sys\nsrc=open('main.py').read().split('if len(sys.argv) >= 3')[0]\nexec(src)\n"
        "import toolbox_app.about, toolbox_app.modmgr_extras\nprint(sys.pycache_prefix)")
r = subprocess.run([sys.executable, "-c", code], cwd=work, env=env, capture_output=True, text=True)
prefix = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
check("the prefix is set to a folder in the user's profile", prefix and Path(prefix).is_dir() and str(home) in prefix, (prefix, r.stderr[-300:]))
check("no __pycache__ inside the project folder", not list(work.rglob("__pycache__")), [str(p) for p in work.rglob("__pycache__")][:3])
check("the compiled files went to the prefix folder", any(Path(prefix).rglob("*.pyc")))
# an explicit setting is respected
env2 = dict(env, PYTHONPYCACHEPREFIX=str(home / "mine"))
r2 = subprocess.run([sys.executable, "-c", code], cwd=work, env=env2, capture_output=True, text=True)
check("PYTHONPYCACHEPREFIX still wins", r2.stdout.strip().splitlines()[-1] == str(home / "mine"), r2.stdout)
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
