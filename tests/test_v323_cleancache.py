import os, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, "/home/claude/stage/toolbox")
import clean_cache as cc
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
root = Path(tempfile.mkdtemp())
(root / "toolbox_app/tools/__pycache__").mkdir(parents=True); (root / "toolbox_app/__pycache__").mkdir()
for p in ("main.py", "toolbox_app/a.py", "toolbox_app/tools/b.py", "release_notes.txt"):
    (root / p).write_text("x")
for p in ("toolbox_app/__pycache__/a.cpython-312.pyc", "toolbox_app/tools/__pycache__/b.cpython-312.pyc", "toolbox_app/tools/__pycache__/c.cpython-312.pyc", "stray.pyc"):
    (root / p).write_bytes(b"0" * 1000)
b, a, n, freed = cc.clean(root, dry_run=True)
check("dry run counts and changes nothing", (b, a, n) == (8, 8, 2) and freed == 4000 and (root / "stray.pyc").exists(), (b, a, n, freed))
b, a, n, freed = cc.clean(root)
check("cache folders and loose .pyc are gone", (b, a, n) == (8, 4, 2) and not (root / "stray.pyc").exists() and not list(root.rglob("__pycache__")), (b, a, n))
check("real files are untouched", all((root / p).exists() for p in ("main.py", "toolbox_app/a.py", "toolbox_app/tools/b.py", "release_notes.txt")))
r = subprocess.run([sys.executable, "/home/claude/stage/toolbox/clean_cache.py", str(root), "--dry-run"], capture_output=True, text=True)
check("runs as a script", r.returncode == 0 and "Nothing was changed" in r.stdout, r.stdout + r.stderr)
r = subprocess.run([sys.executable, "/home/claude/stage/toolbox/clean_cache.py", str(root / "nope")], capture_output=True, text=True)
check("a wrong folder gives a clear message", r.returncode != 0 and "not a folder" in (r.stdout + r.stderr))
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
