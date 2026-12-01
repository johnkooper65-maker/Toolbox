"""RAR files are unpacked with the UnRAR.exe that ships inside Toolbox (on Windows) and give the same files as the reference list."""
import hashlib, json, os, sys, tempfile
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import archive_engine as A
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
HERE = Path(__file__).resolve().parent
expected = json.loads((HERE / "fixtures" / "rar" / "expected.json").read_text(encoding="utf-8"))
def th(root):
    out = {}
    for r, _d, f in os.walk(root):
        for n in f:
            p = os.path.join(r, n)
            out[os.path.relpath(p, root).replace("\\", "/")] = hashlib.md5(open(p, "rb").read()).hexdigest()
    return out
bundled = A.bundled_unrar()
if sys.platform == "win32":
    check("Windows: the bundled UnRAR.exe is found", bundled is not None and os.path.isfile(bundled), bundled)
    check("Windows: it is the tool used for RAR files", A.find_tool("unrar") == bundled, A.find_tool("unrar"))
else:
    check("not Windows: nothing is bundled", bundled is None)
for name in ("rar3-subdirs.rar", "rar5-subdirs.rar"):
    arc = A.open_archive(str(HERE / "fixtures" / "rar" / name))
    check(f"{name}: is a RAR archive", isinstance(arc, A.RarArchive))
    out = tempfile.mkdtemp()
    arc.extract(None, out)
    got = th(out)
    check(f"{name}: all files come out the same", got == expected, (sorted(got), sorted(expected)))
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
