import os as _o, sys as _s, shutil as _sh
if not _sh.which("genisoimage"):
    print("SKIP needs the genisoimage program to build test disc images (not on this machine)"); _s.exit(0)
import os, sys, tempfile, subprocess, hashlib, shutil, io
os.environ["HOME"] = tempfile.mkdtemp(); sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import archive_engine as ae, iso_engine as ie
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
W = tempfile.mkdtemp(); S = W + "/src"
os.makedirs(S + "/sub/deep/er"); os.makedirs(S + "/Long Name Folder"); os.makedirs(S + "/d1/d2/d3/d4/d5/d6/d7/d8/d9")
big = os.urandom(3_500_000)
open(S + "/a.txt", "w").write("hello"); open(S + "/big.bin", "wb").write(big); open(S + "/sub/deep/er/f.txt", "w").write("deep")
open(S + "/Long Name Folder/Ünï cödé.txt", "w").write("x"); open(S + "/empty.dat", "w").close(); open(S + "/d1/d2/d3/d4/d5/d6/d7/d8/d9/n.txt", "w").write("nine")
os.symlink("a.txt", S + "/link.txt")
def mk(name, *flags):
    subprocess.run(["genisoimage", "-quiet", "-input-charset", "utf-8", "-o", f"{W}/{name}.iso", *flags, S], check=True, capture_output=True)
    return f"{W}/{name}.iso"
rr, jol, udf, plain = mk("rr", "-J", "-R"), mk("jol", "-J"), mk("udf", "-udf"), mk("plain")
def names(a): return sorted(e.name for e in a.entries if not e.is_dir)
for label, path, expect, want in (("Rock Ridge + Joliet", rr, "ISO 9660 + Rock Ridge", "Long Name Folder/Ünï cödé.txt"), ("Joliet", jol, "Joliet", "Long Name Folder/Ünï cödé.txt"),
                                  ("UDF", udf, "UDF", "Long Name Folder/Ünï cödé.txt"), ("plain ISO 9660", plain, "ISO 9660", "A.TXT")):
    a = ae.open_archive(path)
    check(label + ": opened by the pure reader", isinstance(a, ae.IsoArchive) and expect in a.comment, a.comment)
    check(label + ": names", want in names(a) and "sub/deep/er/f.txt" in names(a) or want in names(a) and "SUB/DEEP/ER/F.TXT" in names(a), names(a))
    big_e = next(e for e in a.entries if e.base.lower() == "big.bin")
    check(label + ": big file intact", big_e.size == len(big) and a.read(big_e) == big)
    small = next(e for e in a.entries if e.base.lower() == "a.txt"); check(label + ": small file", a.read(small) == b"hello")
    emp = next(e for e in a.entries if e.base.lower() == "empty.dat"); check(label + ": empty file", a.read(emp) == b"" and emp.size == 0)
    check(label + ": folders are listed", any(e.is_dir and e.name.lower() == "sub/deep" for e in a.entries))
    check(label + ": dates", any(e.mtime for e in a.entries if not e.is_dir))
a = ae.open_archive(rr)
check("deep folders (past the 8 levels of plain ISO) are found", "d1/d2/d3/d4/d5/d6/d7/d8/d9/n.txt" in names(a) and a.read(next(e for e in a.entries if e.base == "n.txt")) == b"nine")
check("symbolic links are left out", "link.txt" not in names(a))
f = a.open_entry(next(e for e in a.entries if e.base == "big.bin"))
f.seek(2_000_000); check("seek + read", f.read(10) == big[2_000_000:2_000_010] and f.tell() == 2_000_010)
f.seek(-5, 2); check("read the tail", f.read(100) == big[-5:] and f.read(10) == b""); f.seek(0); check("read in chunks", b"".join(iter(lambda: f.read(1 << 20), b"")) == big); f.close()
dest = W + "/out"; n = a.extract(None, dest)
check("extract everything", n == 6 and open(dest + "/big.bin", "rb").read() == big and open(dest + "/Long Name Folder/Ünï cödé.txt").read() == "x" and os.path.isdir(dest + "/d1/d2"), n)
d2 = W + "/out2"; a.extract([e for e in a.entries if e.name == "sub"], d2); check("extract a folder", open(d2 + "/sub/deep/er/f.txt").read() == "deep")
d3 = W + "/out3"; prog = []; a.extract([next(e for e in a.entries if e.base == "big.bin")], d3, progress=lambda d, t, n: prog.append((d, t))); check("progress reported", prog and prog[-1][0] == prog[-1][1])
import threading
ev = threading.Event(); ev.set()
try: a.extract(None, W + "/out4", cancel=ev); check("cancel", False)
except ae.Cancelled: check("cancel", True)
# bad images
raw = open(rr, "rb").read()
open(W + "/cut.iso", "wb").write(raw[:40 * 2048])
try: a2 = ae.open_archive(W + "/cut.iso"); check("cut-short image: no crash", True)
except ae.ArchiveError: check("cut-short image: clean error", True)
open(W + "/junk.iso", "wb").write(os.urandom(200000))
try: ae.open_archive(W + "/junk.iso"); check("random bytes refused", False)
except ae.ArchiveError as e: check("random bytes refused", True)
open(W + "/zero.iso", "wb").close()
try: ae.open_archive(W + "/zero.iso"); check("empty file refused", False)
except ae.ArchiveError: check("empty file refused", True)
bad = bytearray(raw); pvd = 16 * 2048
bad[pvd + 156 + 2:pvd + 156 + 6] = (10**8).to_bytes(4, "little")                 # the root folder points past the end
open(W + "/badroot1.iso", "wb").write(bytes(bad))
check("one damaged folder tree: the other one is used", [e.name for e in ae.open_archive(W + "/badroot1.iso").entries if not e.is_dir][:1] == ["a.txt"])
bad[pvd + 2048 + 156 + 2:pvd + 2048 + 156 + 6] = (10**8).to_bytes(4, "little")     # ... and the Joliet one too
open(W + "/badroot.iso", "wb").write(bytes(bad))
try: ae.open_archive(W + "/badroot.iso"); check("root folder outside the image: clean error", False)
except ae.ArchiveError: check("root folder outside the image: clean error", True)
check("no extra .iso tool needed", ie.is_iso(rr) and not ie.is_iso(W + "/junk.iso") and not ie.is_iso(W + "/zero.iso") and not ie.is_iso(W + "/nope.iso"))
check("an .img of the same kind", isinstance(ae.open_archive(shutil.copy(rr, W + "/disc.img")), ae.IsoArchive))
check("a zip is still a zip", isinstance(ae.open_archive(shutil.make_archive(W + "/z", "zip", S)), ae.ZipArchive))
# the viewer
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import viewer as V
check("the viewer opens iso as an archive", V.detect_kind(rr) == "archive")
print("FAILS:", fails); sys.exit(1 if fails else 0)
