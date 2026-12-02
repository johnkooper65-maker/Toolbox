import os, sys, tempfile, time, threading
HOME = tempfile.mkdtemp(); os.environ["HOME"] = HOME
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from toolbox_app import diskuse_engine as de

fails = []
def check(c, m):
    if not c: fails.append(m); print("FAIL", m)

root = tempfile.mkdtemp()
def mk(rel, size, age_days=0):
    p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f: f.write(b"x" * size)
    if age_days:
        t = time.time() - age_days * 86400; os.utime(p, (t, t))
    return p
mk("a/big.bin", 5000); mk("a/small.txt", 10); mk("b/movie.mp4", 3000, 400); mk("b/sub/deep.dat", 700)
mk("Downloads/setup.exe", 2000); mk("Downloads/x/inner.msi", 1500); mk("Downloads/notes.txt", 5)
mk("old.log", 100, 500)
os.symlink(os.path.join(root, "a"), os.path.join(root, "link_to_a"))
total = 5000 + 10 + 3000 + 700 + 2000 + 1500 + 5 + 100

s = de.scan(root)
check(s.bytes == total, f"bytes {s.bytes} != {total}")
check(s.root.size == total, "root size")
check(s.files == 8, f"files {s.files}")
check(s.links == 1, "link skipped")
a = s.find_dir(os.path.join(root, "a"))
check(a and a.size == 5010 and a.count == 2, "dir a")
check(s.find_dir(os.path.join(root, "b", "sub")).size == 700, "deep dir")
check(s.find_dir("/nonexistent/zz") is None, "find outside")
items = de.folder_items(s.root)
check([i.size for i in items] == sorted([i.size for i in items], reverse=True), "sorted")
check(items[0].name == "a", "biggest is a")
check(any(i.kind == "file" and i.name == "old.log" for i in items), "file item")
bg = de.filter_items(s, "biggest"); check(bg[0].size == 5000, "biggest filter")
check([i.name for i in de.filter_items(s, "videos")] == ["movie.mp4"], "videos")
check({i.name for i in de.filter_items(s, "old")} == {"movie.mp4", "old.log"}, "old filter")
check({i.name for i in de.filter_items(s, "installers")} == {"setup.exe", "inner.msi"}, "installers")
try: de.filter_items(s, "zzz"); check(False, "unknown filter")
except de.DiskUseError: pass

# many files -> other lump
big = os.path.join(root, "many")
os.makedirs(big)
for i in range(de.FILES_PER_DIR + 25):
    with open(os.path.join(big, f"f{i}"), "wb") as f: f.write(b"y" * (i + 1))
s2 = de.scan(root)
m = s2.find_dir(big)
exp = sum(range(1, de.FILES_PER_DIR + 26))
check(m.size == exp and m.count == de.FILES_PER_DIR + 25, "many totals")
check(m.other_count == 25 and len(m.top) == de.FILES_PER_DIR, "other lump")
check(m.top[0][0] == de.FILES_PER_DIR + 25, "top is biggest")
check(any(i.kind == "other" for i in de.folder_items(m)), "other item")

# forget
before = s2.bytes
check(s2.forget(os.path.join(root, "b")), "forget dir")
check(s2.bytes == before - 3700 and s2.root.size == before - 3700, "forget subtracts")
check(all("movie.mp4" not in p[1] for p in s2.pool), "pool cleaned")
check(s2.find_dir(os.path.join(root, "b")) is None, "dir gone")
check(s2.forget(os.path.join(root, "old.log")), "forget file")
check(s2.bytes == before - 3800, "file subtracted")
check(s2.forget(os.path.join(big, "f0"), size=1), "forget file in other lump")
check(not s2.forget("/elsewhere/file"), "forget outside")
check(s2.forget(os.path.join(root, "Downloads", "setup.exe")) and len(de.filter_items(s2, "installers")) == 1, "installer forgotten")

# cancel / errors / progress
ev = threading.Event(); ev.set()
for i in range(500): open(os.path.join(root, "a", f"z{i}"), "w").close()
try: de.scan(root, cancel=ev); check(False, "cancel")
except de.Cancelled: pass
try: de.scan(os.path.join(root, "nope")); check(False, "missing")
except de.DiskUseError: pass
calls = []
de.scan(root, progress=lambda f, b, p: calls.append(f))
check(calls and calls[-1] > 0, "progress final call")

# unreadable dir
if hasattr(os, "geteuid") and os.geteuid() != 0:
    bad = os.path.join(root, "locked"); os.makedirs(bad); os.chmod(bad, 0)
    s3 = de.scan(root); check(s3.unreadable == 1, "unreadable counted"); os.chmod(bad, 0o700)

# squarify
sizes = [6, 6, 4, 3, 2, 2, 1]
r = de.squarify(sizes, 0, 0, 600, 400)
check(len(r) == len(sizes), "rect count")
area = sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in r)
check(abs(area - 240000) < 1, f"area {area}")
for (x0, y0, x1, y1), sz in zip(r, sizes):
    check(x0 >= -1e-6 and y0 >= -1e-6 and x1 <= 600 + 1e-6 and y1 <= 400 + 1e-6, "inside box")
    check(abs((x1 - x0) * (y1 - y0) - sz / 24 * 240000) < 1, "proportional")
for i in range(len(r)):
    for j in range(i + 1, len(r)):
        a_, b_ = r[i], r[j]
        ox = min(a_[2], b_[2]) - max(a_[0], b_[0]); oy = min(a_[3], b_[3]) - max(a_[1], b_[1])
        check(not (ox > 1e-6 and oy > 1e-6), f"overlap {i},{j}")
check(de.squarify([], 0, 0, 10, 10) == [], "empty")
check(de.squarify([0, 0], 0, 0, 10, 10) == [(0, 0, 0, 0)] * 2, "zero total")
z = de.squarify([5, 0, 3], 0, 0, 100, 100); check(z[1][0] == z[1][2] or z[1][1] == z[1][3], "zero size empty rect")
check(len(de.squarify([1], 0, 0, 50, 50)) == 1 and de.squarify([1], 0, 0, 50, 50)[0] == (0, 0, 50, 50), "single fills box")
# block_items
its = [de.Item("file", f"f{i}", "", 1000 // (i + 1)) for i in range(100)]
bl = de.block_items(its, max_blocks=10)
check(len(bl) == 11 and bl[-1].kind == "lump" and sum(b.size for b in bl) == sum(i.size for i in its), "block lump")
# protected / remove
check(de.protected("/") != "", "root protected")
check(de.protected(root, scan_root=root) != "", "scan root protected")
check(de.protected(os.path.expanduser("~")) != "", "home protected")
check(de.protected(os.path.join(root, "a")) == "", "normal dir allowed")
pf = os.path.join(root, "gone.txt"); open(pf, "w").write("x")
check(de.remove_path(pf) and not os.path.exists(pf), "remove file")
dd = os.path.join(root, "rmdir"); os.makedirs(os.path.join(dd, "q")); open(os.path.join(dd, "q", "f"), "w").write("x")
check(de.remove_path(dd) and not os.path.exists(dd), "remove dir")
check(de.remove_path(os.path.join(root, "never")), "missing counts as gone")
lk = os.path.join(root, "link_to_a")
check(de.remove_path(lk) and not os.path.lexists(lk) and os.path.exists(os.path.join(root, "a", "big.bin")), "link removed, target kept")
print("FAILED" if fails else "OK diskuse", len(fails))
sys.exit(1 if fails else 0)
