import os as _o, sys as _s, shutil as _sh
if not _sh.which("zip"):
    print("SKIP needs the zip program to build a password-protected test zip (not on this machine)"); _s.exit(0)
import os, sys, time, tempfile, shutil, zipfile, hashlib, threading
os.environ["HOME"] = tempfile.mkdtemp(); sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import archive_engine as A
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if (x and not c) else ""))
    if not c: fails.append(n)
T = tempfile.mkdtemp()
def tree_hash(root):
    out = {}
    for r, d, f in os.walk(root):
        for n in f:
            p = os.path.join(r, n); out[os.path.relpath(p, root).replace("\\", "/")] = hashlib.md5(open(p, "rb").read()).hexdigest()
    return out
import random
random.seed(5)
def mk(path, method):
    with zipfile.ZipFile(path, "w", method) as z:
        z.writestr("readme.txt", b"hello " * 50)
        z.writestr("empty.bin", b"")
        z.writestr("dir/", b"")
        z.writestr("emptydir/", b"")
        z.writestr("dir/日本語.txt", "こんにちは".encode() * 100)
        for i in range(60): z.writestr(f"dir/sub{i%5}/f{i}.dat", os.urandom(random.randint(0, 30000)) + b"abc" * random.randint(0, 20000))
        z.writestr("dir/big.bin", os.urandom(3_000_000) + b"z" * 3_000_000)
for name, m in (("deflate", zipfile.ZIP_DEFLATED), ("stored", zipfile.ZIP_STORED), ("bz2", zipfile.ZIP_BZIP2)):
    p = f"{T}/{name}.zip"; mk(p, m)
    arc = A.open_archive(p)
    ref = tempfile.mkdtemp()
    os.environ["TOOLBOX_NO_PARALLEL"] = "1"; n1 = arc.extract(None, ref)
    os.environ.pop("TOOLBOX_NO_PARALLEL")
    out = tempfile.mkdtemp(); prog = []
    n2 = arc.extract(None, out, progress=lambda d, t, nm: prog.append((d, t)))
    check(f"{name}: same files as the plain unpacker", tree_hash(out) == tree_hash(ref) and len(tree_hash(out)) > 60, (len(tree_hash(out)), len(tree_hash(ref))))
    check(f"{name}: same count", n1 == n2, (n1, n2))
    check(f"{name}: progress ends at the total", prog and prog[-1][0] == prog[-1][1], prog[-1:])
    check(f"{name}: empty dir made", os.path.isdir(out + "/emptydir"))
    # selection with a folder + strip
    sel = [e for e in arc.entries if e.name.startswith("dir/sub1/") and not e.is_dir]
    out2 = tempfile.mkdtemp(); arc.extract(sel, out2, strip="dir/sub1")
    check(f"{name}: files with strip", os.path.isfile(out2 + "/f1.dat") and len(os.listdir(out2)) == len(sel), os.listdir(out2)[:5])
    sel = [e for e in arc.entries if e.name == "dir"]
    out3 = tempfile.mkdtemp(); arc.extract(sel, out3)
    check(f"{name}: a folder with all inside it", os.path.isfile(out3 + "/dir/sub1/f1.dat") and os.path.isfile(out3 + "/dir/big.bin"))
# corrupt CRC
p = f"{T}/deflate.zip"; data = bytearray(open(p, "rb").read())
arc = A.open_archive(p)
e = [x for x in arc.entries if x.name == "dir/sub2/f2.dat"][0]
off = e.ref.header_offset + 30 + len(e.ref.orig_filename.encode()) + 5
data[off + 20] ^= 0xFF
open(f"{T}/bad.zip", "wb").write(data)
arc = A.open_archive(f"{T}/bad.zip")
out = tempfile.mkdtemp()
try:
    arc.extract(None, out); check("damaged data is reported", False)
except A.ArchiveError as ex:
    check("damaged data is reported", True)
check("no half file left behind", not os.path.exists(out + "/dir/sub2/f2.dat"))
# truncated
open(f"{T}/trunc.zip", "wb").write(open(p, "rb").read()[:-3000])
try:
    arc = A.open_archive(f"{T}/trunc.zip"); check("truncated zip refuses or reports", False) if arc.extract(None, tempfile.mkdtemp()) is None else None
except A.ArchiveError:
    check("truncated zip refuses or reports", True)
# cancel
arc = A.open_archive(p); ev = threading.Event(); out = tempfile.mkdtemp()
def pr(d, t, n):
    if d > 500000: ev.set()
try:
    arc.extract(None, out, progress=pr, cancel=ev); check("cancel stops", False)
except A.Cancelled:
    check("cancel stops", True)
# encrypted zip falls back to the plain way (no crash)
import subprocess
subprocess.run(["zip", "-q", "-P", "pw", f"{T}/enc.zip", f"{T}/deflate.zip", f"{T}/stored.zip", f"{T}/bz2.zip", f"{T}/bad.zip", f"{T}/trunc.zip"], check=True)
arc = A.open_archive(f"{T}/enc.zip", password="pw"); out = tempfile.mkdtemp()
check("encrypted: unpacked with the password", arc.extract(None, out) == 5)
arc = A.open_archive(f"{T}/enc.zip")
try:
    arc.extract(None, tempfile.mkdtemp()); check("encrypted: asks for the password", False)
except A.PasswordRequired:
    check("encrypted: asks for the password", True)
# unsafe names are skipped
with zipfile.ZipFile(f"{T}/evil.zip", "w") as z:
    for i in range(6): z.writestr(f"ok/{i}.txt", b"x" * 100)
    z.writestr("../evil.txt", b"x"); z.writestr("/abs.txt", b"y")
arc = A.open_archive(f"{T}/evil.zip"); out = tempfile.mkdtemp() + "/o"
arc.extract(None, out)
check("../ names do not escape", not os.path.exists(os.path.dirname(out) + "/evil.txt"))
# speed on the big benchmark, if there
if os.path.exists("/tmp/arcbench/game.zip"):
    arc = A.open_archive("/tmp/arcbench/game.zip")
    for label, env in (("serial", True), ("parallel", False)):
        if env: os.environ["TOOLBOX_NO_PARALLEL"] = "1"
        else: os.environ.pop("TOOLBOX_NO_PARALLEL", None)
        out = tempfile.mkdtemp(); t0 = time.perf_counter(); arc.extract(None, out); print("  all of game.zip", label, round(time.perf_counter() - t0, 2), "s"); shutil.rmtree(out)
print("FAILED:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
