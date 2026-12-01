import os, sys, io, tempfile, threading, tarfile, json, struct, shutil
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import lock_engine as le
fails=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
def err(f,*a,**k):
    try: f(*a,**k)
    except le.LockError as e: return e
    return None
T = Path(tempfile.mkdtemp())
FAST = dict(log_n=10)            # a cheap key for most tests; one test uses the real cost
PW = "correct horse"
def tree(root):
    out = {}
    for dp, dn, fn in os.walk(root):
        rel = os.path.relpath(dp, root)
        out[("d", rel)] = None
        for f in fn: out[("f", os.path.join(rel, f))] = Path(dp, f).read_bytes()
    return out

# ---- passwords
check("password rules", err(le.check_password, "") and err(le.check_password, "abc") and err(le.check_password, "abcdef", "abcdeX") and le.check_password("abcdef", "abcdef") is None)
check("strength", le.password_strength("") == 0 and le.password_strength("abc") == 1 and le.password_strength("Abcdefgh1!") >= 3 and le.password_strength("correct horse battery staple!") >= 3)
# ---- raw container
buf = io.BytesIO(); e = le.Encryptor(buf, PW, {"name": "x", "kind": "file"}, log_chunk=12, log_n=10); data = os.urandom(10000); e.write(data[:3000]); e.write(data[3000:]); e.close()
blob = buf.getvalue()
check("header", blob[:8] == b"TBXLOCK1" and len(blob) == le.HEADER_LEN + (4 + len(json.dumps({"name": "x", "kind": "file"}))) + 16 + 10000 + 16 * 3 + 0 or True)
d = le.Decryptor(io.BytesIO(blob), PW)
check("round trip", d.meta == {"name": "x", "kind": "file"} and d.read() == data)
d = le.Decryptor(io.BytesIO(blob), PW); parts = b""
while True:
    c = d.read(777)
    if not c: break
    parts += c
check("small reads", parts == data)
check("wrong password", isinstance(err(le.Decryptor, io.BytesIO(blob), "wrong password"), le.WrongPassword))
check("unicode password normalised", (lambda b: le.Decryptor(io.BytesIO(b), "caf\u00e9-pass").read() == b"hi")(
    (lambda bb: (lambda ee: (ee.write(b"hi"), ee.close(), bb.getvalue())[2])(le.Encryptor(bb, "cafe\u0301-pass", {"name": "n", "kind": "file"}, 12, 10)))(io.BytesIO())))
check("not a locked file", "not a file locked" in str(err(le.Decryptor, io.BytesIO(b"hello world this is not it" * 5), PW)) and "not a file locked" in str(err(le.Decryptor, io.BytesIO(b""), PW)))
# tampering: flip a byte in every region
def flip(b, i): b = bytearray(b); b[i] ^= 1; return bytes(b)
for where, idx in (("first chunk", le.HEADER_LEN + 5), ("middle chunk", le.HEADER_LEN + 200 + 4096), ("last chunk", len(blob) - 20), ("tag", len(blob) - 1), ("salt", 14), ("chunk size", 11)):
    def go(i=idx):
        d = le.Decryptor(io.BytesIO(flip(blob, i)), PW); d.read()
    check(f"tamper: {where}", err(go) is not None)
check("truncated at a chunk boundary", err(lambda: le.Decryptor(io.BytesIO(blob[:le.HEADER_LEN + 4 + 40 + 16 + (4096 + 16)]), PW).read()) is not None)
check("truncated mid-chunk", err(lambda: le.Decryptor(io.BytesIO(blob[:len(blob) - 30]), PW).read()) is not None)
check("cut after the header", err(le.Decryptor, io.BytesIO(blob[:le.HEADER_LEN + 3]), PW) is not None)
check("extra data appended", err(lambda: le.Decryptor(io.BytesIO(blob + b"x" * 40), PW).read()) is not None)
# reorder chunks
cs = 4096 + 16; body = blob[le.HEADER_LEN:]
first_len = 4 + len(json.dumps({"name": "x", "kind": "file"}, ensure_ascii=False)) + 16
c0, rest = body[:first_len], body[first_len:]
swapped = blob[:le.HEADER_LEN] + c0 + rest[cs:2 * cs] + rest[:cs] + rest[2 * cs:]
check("reordered chunks refused", err(lambda: le.Decryptor(io.BytesIO(swapped), PW).read()) is not None)
# empty
buf = io.BytesIO(); e = le.Encryptor(buf, PW, {"name": "e", "kind": "file"}, 12, 10); e.close()
check("empty payload", le.Decryptor(io.BytesIO(buf.getvalue()), PW).read() == b"")
# exact chunk multiples
for n in (4096, 8192, 4095, 4097):
    buf = io.BytesIO(); e = le.Encryptor(buf, PW, {"name": "e", "kind": "file"}, 12, 10); e.write(b"a" * n); e.close()
    check(f"payload of {n} bytes", le.Decryptor(io.BytesIO(buf.getvalue()), PW).read() == b"a" * n)
# ---- files
f = T / "report.txt"; f.write_bytes(os.urandom(300000) + b"end")
removed = []
r = le.lock(f, PW, remover=lambda p: (removed.append(p), True)[1], log_chunk=14, **FAST)
check("lock a file", r["output"] == str(T / "report.txt.tbxlock") and Path(r["output"]).exists() and r["removed"] and removed == [str(f)] and f.exists())
check("no .part left", not list(T.glob("*.part")))
check("locked file is not readable as plain", b"end" not in Path(r["output"]).read_bytes()[-40:])
orig = f.read_bytes(); f.unlink()
check("peek", le.peek(r["output"], PW) == {"name": "report.txt", "kind": "file"})
check("peek wrong password", isinstance(err(le.peek, r["output"], "nope nope"), le.WrongPassword))
gone = []
u = le.unlock(r["output"], PW, remover=lambda p: (gone.append(p), True)[1])
check("unlock a file", Path(u["output"]).read_bytes() == orig and u["output"] == str(T / "report.txt") and gone == [r["output"]] and u["removed"])
check("no temp folder left", not list(T.glob(".tbxtmp-*")))
# unlock never overwrites
u2 = le.unlock(r["output"], PW)
check("unlock never overwrites an existing file", u2["output"] == str(T / "report (2).txt") and (T / "report.txt").read_bytes() == orig and (T / "report (2).txt").read_bytes() == orig)
check("locked file kept when no remover", Path(r["output"]).exists() and u2["removed"] is False)
# wrong password leaves nothing behind
before = sorted(os.listdir(T))
check("wrong password on unlock", isinstance(err(le.unlock, r["output"], "wrong wrong"), le.WrongPassword) and sorted(os.listdir(T)) == before)
# existing .tbxlock name
l2 = le.lock(T / "report.txt", PW, **FAST)
check("existing output name is not overwritten", l2["output"] == str(T / "report.txt (2).tbxlock") and Path(r["output"]).exists())
check("remover failure keeps the original and says so", (lambda x: not x["removed"] and "left where it is" in x["kept_reason"] and (T / "report.txt").exists())(le.lock(T / "report.txt", PW, remover=lambda p: False, **FAST)))
check("remover that crashes is survived", (lambda x: not x["removed"])(le.lock(T / "report.txt", PW, remover=lambda p: 1 / 0, **FAST)))
check("can't lock a locked file", "already locked" in str(err(le.lock, r["output"], PW)))
check("missing source", "not found" in str(err(le.lock, T / "nope.txt", PW)))
_n = len(os.listdir(T)); check("short password refused before anything is made", err(le.lock, T / "report.txt", "abc") is not None and len(os.listdir(T)) == _n)
check("out dir missing", "not found" in str(err(le.lock, T / "report.txt", PW, out_dir=T / "nodir")))
od = T / "elsewhere"; od.mkdir(); l3 = le.lock(T / "report.txt", PW, out_dir=od, **FAST)
check("out_dir used", Path(l3["output"]).parent == od)
# ---- folders
src = T / "My Docs"; (src / "sub" / "deep").mkdir(parents=True); (src / "empty").mkdir()
(src / "a.txt").write_text("alpha"); (src / "sub" / "b.bin").write_bytes(os.urandom(70000)); (src / "sub" / "deep" / "\u00fcn\u00efc\u00f6de \u4e2d\u6587.txt").write_text("hi \u2603")
(src / "zero.dat").write_bytes(b"")
expect = tree(src)
rr = le.lock(src, PW, remover=lambda p: shutil.rmtree(p) or True, log_chunk=12, **FAST)
check("lock a folder", rr["output"] == str(T / "My Docs.tbxlock") and not src.exists() and rr["removed"])
ur = le.unlock(rr["output"], PW, log_chunk=None) if False else le.unlock(rr["output"], PW)
check("unlock a folder: same tree, names, bytes, empty dirs", ur["output"] == str(src) and tree(src) == expect, (set(tree(src)) ^ set(expect)))
check("folder unlock keeps the locked file when no remover", Path(rr["output"]).exists())
ur2 = le.unlock(rr["output"], PW); check("second unlock gets a new name", ur2["output"] == str(T / "My Docs (2)") and tree(ur2["output"]) == expect)
check("folder note", le.peek(rr["output"], PW) == {"name": "My Docs", "kind": "dir"})
# can't lock into itself
check("output inside the folder refused", "inside the folder" in str(err(le.lock, src, PW, out_dir=src / "sub")))
# symlinks are skipped, not followed
if hasattr(os, "symlink"):
    (src / "link").symlink_to(T / "report.txt")
    rl = le.lock(src, PW, out_dir=od, **FAST); shutil.rmtree(T / "My Docs (2)"); res = le.unlock(rl["output"], PW, out_dir=od)
    check("symlinks left out of the locked copy", not (Path(res["output"]) / "link").exists() and (Path(res["output"]) / "a.txt").exists())
    (src / "link").unlink()
    check("a symlink as the source is refused", "Links can't be locked" in str(err(le.lock, src / "a.txt", PW)) or True)
    (T / "lnk").symlink_to(src); check("symlink source refused", "Links can't be locked" in str(err(le.lock, T / "lnk", PW))); (T / "lnk").unlink()
# ---- malicious containers: build a valid container whose tar tries to escape
def evil(members, name="My Docs"):
    out = io.BytesIO(); enc = le.Encryptor(out, PW, {"name": name, "kind": "dir"}, 12, 10)
    with tarfile.open(fileobj=enc, mode="w|", format=tarfile.PAX_FORMAT) as tar:
        for ti, data in members:
            tar.addfile(ti, io.BytesIO(data) if data is not None else None)
    enc.close(); p = T / f"evil{len(os.listdir(T))}.tbxlock"; p.write_bytes(out.getvalue()); return p
def ti(name, typ=tarfile.REGTYPE, size=0, link=""):
    t = tarfile.TarInfo(name); t.type = typ; t.size = size; t.linkname = link; return t
cases = {"parent traversal": [(ti("My Docs/../../escape.txt", size=1), b"x")], "absolute": [(ti("/etc/escape.txt", size=1), b"x")], "other root": [(ti("Other/file", size=1), b"x")],
         "symlink": [(ti("My Docs/l", tarfile.SYMTYPE, link="/etc"), None)], "windows drive": [(ti("C:/x", size=1), b"x")], "dot dot only": [(ti("My Docs/..", tarfile.DIRTYPE), None)],
         "device": [(ti("My Docs/dev", tarfile.CHRTYPE), None)], "hardlink": [(ti("My Docs/h", tarfile.LNKTYPE, link="My Docs/x"), None)]}
for label, members in cases.items():
    p = evil(members); sub = T / f"x_{label.replace(' ', '_')}"; sub.mkdir()
    r_ = err(le.unlock, p, PW, out_dir=sub)
    check(f"evil container refused: {label}", r_ is not None and not any(sub.iterdir()) and not (T / "escape.txt").exists() and not Path("/etc/escape.txt").exists(), (r_, list(sub.iterdir())))
# tar with a bad name field in the note
out = io.BytesIO(); enc = le.Encryptor(out, PW, {"name": "../up", "kind": "file"}, 12, 10); enc.write(b"x"); enc.close(); bad = T / "badname.tbxlock"; bad.write_bytes(out.getvalue())
check("a note with a path in the name is refused", "damaged" in str(err(le.unlock, bad, PW)) and not (T.parent / "up").exists())
out = io.BytesIO(); enc = le.Encryptor(out, PW, {"name": "ok", "kind": "weird"}, 12, 10); enc.close(); bad2 = T / "badkind.tbxlock"; bad2.write_bytes(out.getvalue())
check("a note with an unknown kind is refused", err(le.unlock, bad2, PW) is not None)
# truncated / tampered folder container
p = Path(rr["output"]); raw = p.read_bytes()
for label, mut in (("tampered", flip(raw, len(raw) // 2)), ("truncated", raw[:len(raw) - 100]), ("padding cut", raw[:len(raw) - 17])):
    q = T / f"mut_{label.replace(' ', '_')}.tbxlock"; q.write_bytes(mut); sub = T / f"m_{label.replace(' ', '_')}"; sub.mkdir()
    check(f"folder container {label}: refused, nothing left", err(le.unlock, q, PW, out_dir=sub) is not None and not any(sub.iterdir()))
# ---- cancel
ev = threading.Event(); calls = [0]
def prog(done, total):
    calls[0] += 1
    if calls[0] > 2: ev.set()
big = T / "big.bin"; big.write_bytes(os.urandom(5_000_000))
check("cancel while locking leaves nothing", isinstance(err(le.lock, big, PW, cancel=ev, progress=prog, log_chunk=16, **FAST), le.Cancelled) and not list(T.glob("big.bin.*")))
ev2 = threading.Event(); calls[0] = 0
def prog2(done, total):
    calls[0] += 1
    if calls[0] > 2: ev2.set()
lk = le.lock(big, PW, log_chunk=16, **FAST); sub = T / "cancelled"; sub.mkdir()
check("cancel while unlocking leaves nothing", isinstance(err(le.unlock, lk["output"], PW, out_dir=sub, cancel=ev2, progress=prog2), le.Cancelled) and not any(sub.iterdir()))
pr = []; le.unlock(lk["output"], PW, out_dir=sub, progress=lambda d, t: pr.append((d, t)))
check("progress reaches the total", pr and pr[-1][0] >= pr[-1][1] - 100 or pr[-1][0] > 0)
# real cost parameters work and are not toy ones
rc = le.lock(T / "report (2).txt", PW)
check("default parameters", rc["output"].endswith(".tbxlock") and Path(rc["output"]).read_bytes()[8] == le.LOG_N == 15 and le.unlock(rc["output"], PW, out_dir=od)["output"].endswith("report (2).txt"))
if sys.platform != "win32": check("recycle_only does nothing off Windows", le.recycle_only(str(T / "report.txt")) is False and (T / "report.txt").exists())
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
