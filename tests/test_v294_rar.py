import os as _o, sys as _s, shutil as _sh
if not _o.path.isdir("/tmp/rr/rarfile-4.5/test/files"):
    print("SKIP needs the rarfile test files under /tmp/rr (Linux-side fixtures)"); _s.exit(0)
import os, sys, tempfile, shutil, glob, hashlib
os.environ["HOME"] = tempfile.mkdtemp(); sys.path.insert(0, "/home/claude/stage/toolbox")
os.environ["PATH"] = "/tmp/shim:" + os.environ["PATH"]
from toolbox_app import archive_engine as A
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if (x and not c) else ""))
    if not c: fails.append(n)
def th(root):
    out = {}
    for r, d, f in os.walk(root):
        for n in f:
            p = os.path.join(r, n); out[os.path.relpath(p, root).replace("\\", "/")] = hashlib.md5(open(p, "rb").read()).hexdigest()
    return out
F = "/tmp/rr/rarfile-4.5/test/files/"
open("/tmp/shim/calls.log", "w").close()
for name in ("rar3-subdirs.rar", "rar5-subdirs.rar"):
    arc = A.open_archive(F + name)
    check(f"{name}: is a RarArchive", isinstance(arc, A.RarArchive))
    a = tempfile.mkdtemp(); b = tempfile.mkdtemp()
    open("/tmp/shim/calls.log", "w").close()
    n1 = arc.extract(None, a)
    calls = open("/tmp/shim/calls.log").read().count("batch")
    import subprocess
    subprocess.run(["7z", "x", "-y", "-o" + b, F + name], capture_output=True)
    check(f"{name}: one batch run for everything", calls == 1, calls)
    check(f"{name}: same files as 7-Zip itself", th(a) == th(b) and len(th(a)) >= 2, (sorted(th(a)), sorted(th(b))))
    # selection + strip
    fl = [e for e in arc.entries if not e.is_dir]
    one_dir = fl[0].parent
    sel = [e for e in fl if e.parent == one_dir]
    c = tempfile.mkdtemp(); arc.extract(sel, c, strip=one_dir or None)
    got = sorted(os.listdir(c))
    check(f"{name}: strip leaves files at the top", got == sorted(e.base for e in sel), got)
    check(f"{name}: no temp folder left behind", not any(x.startswith(".tbx") for x in os.listdir(c)), os.listdir(c))
# a failing unrar falls back to the old way
open("/tmp/shim/unrar.bak", "w").write(open("/tmp/shim/unrar").read())
open("/tmp/shim/unrar", "w").write("#!/bin/bash\nexit 7\n")
arc = A.open_archive(F + "rar5-subdirs.rar"); a = tempfile.mkdtemp()
try:
    n = arc.extract(None, a)
except A.ArchiveError as e:
    n = None                                                       # (the file-by-file way needs a real UnRAR, which this machine lacks)
check("a failing unrar does not leave a half result claiming success", n in (None, 4))
open("/tmp/shim/unrar", "w").write(open("/tmp/shim/unrar.bak").read())
print("FAILED:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
