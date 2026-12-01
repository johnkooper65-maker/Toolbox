import os, sys, tempfile, threading, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
import paramiko
from sftp_stub import Server
from toolbox_app import sftp_engine as se
from toolbox_app.core import Cancelled
root = Path(tempfile.mkdtemp()); (root / "docs").mkdir(); (root / "docs" / "a.txt").write_text("hello"); (root / "b.bin").write_bytes(os.urandom(300_000))
(root / "denied").mkdir()
srv = Server(root); P = srv.port
asked = []
def accept(h, p, t, fp): asked.append((h, p, t, fp)); return True
# --- connect: new host asks for the fingerprint and remembers it
s = se.Session(); home_dir = s.connect("127.0.0.1", "joey", "pw", P, confirm=accept)
assert asked and asked[0][3].startswith("SHA256:") and home_dir == "/", (asked, home_dir)
assert s.connected and se.load_known()[f"[127.0.0.1]:{P}"]["fingerprint"] == asked[0][3]
path, ents = s.listdir("/"); print([(e.name, e.is_dir, e.size) for e in ents])
assert [e.name for e in ents] == ["denied", "docs", "b.bin"] and ents[1].is_dir and not ents[2].is_dir and ents[2].size == 300_000
assert s.listdir("docs")[0] == "/docs"
s.close(); assert not s.connected
# --- second connect: known host, no prompt
asked.clear(); s = se.Session(); s.connect("127.0.0.1", "joey", "pw", P, confirm=lambda *a: (_ for _ in ()).throw(AssertionError("asked again"))); assert not asked
s.close()
# --- declined fingerprint
se.forget_host("127.0.0.1", P)
try: se.Session().connect("127.0.0.1", "joey", "pw", P, confirm=lambda *a: False); raise SystemExit("accepted?")
except se.SftpError as e: assert "didn't accept this server's fingerprint" in str(e), e
assert f"[127.0.0.1]:{P}" not in se.load_known()
# --- wrong password / empty fields / bad port / refused / unknown host
for args, want in ((("127.0.0.1", "joey", "nope", P), "user name and password"), (("127.0.0.1", "", "pw", P), "user name"), (("", "joey", "pw", P), "address"),
                   (("127.0.0.1", "joey", "pw", "abc"), "port must be a number"), (("127.0.0.1", "joey", "", P), "password"),
                   (("127.0.0.1", "joey", "pw", 9), "refused"), (("no-such-host.invalid", "joey", "pw", 22), "can't find")):
    try: se.Session().connect(*args, confirm=accept); raise SystemExit(f"no error for {args}")
    except se.SftpError as e: assert want in str(e), (args, e)
# --- changed host key => loud warning (new server, same address and port)
se.forget_host("127.0.0.1", P); s = se.Session(); s.connect("127.0.0.1", "joey", "pw", P, confirm=accept); s.close()
srv.stop(); srv = Server(root); old_port = P
data = se.load_known(); data[f"[127.0.0.1]:{srv.port}"] = data.pop(f"[127.0.0.1]:{old_port}"); se._save_known(data); P = srv.port
try: se.Session().connect("127.0.0.1", "joey", "pw", P, confirm=accept); raise SystemExit("changed key accepted")
except se.HostKeyChanged as e: assert "different identity" in str(e) and "Saved:" in str(e) and e.host == "127.0.0.1"
se.forget_host("127.0.0.1", P)
# --- key file login (with and without passphrase)
key = paramiko.RSAKey.generate(2048); kf = Path(tempfile.mkdtemp()) / "id_rsa"; key.write_private_key_file(str(kf))
kf2 = kf.with_name("id_enc"); key.write_private_key_file(str(kf2), password="secret")
srv.stop(); srv = Server(root, pubkey=key); P = srv.port
s = se.Session(); s.connect("127.0.0.1", "joey", "", P, key_file=kf, confirm=accept); s.close()
try: se.Session().connect("127.0.0.1", "joey", "", P, key_file=kf2, confirm=accept); raise SystemExit("enc key w/o pass")
except se.SftpError as e: print(e); assert "passphrase" in str(e)
s = se.Session(); s.connect("127.0.0.1", "joey", "", P, key_file=kf2, passphrase="secret", confirm=accept); s.close()
try: se.Session().connect("127.0.0.1", "joey", "", P, key_file=root / "b.bin", confirm=accept); raise SystemExit("junk key")
except se.SftpError as e: print(e)
# --- upload: file + folder tree, progress, conflicts
s = se.Session(); s.connect("127.0.0.1", "joey", "pw", P, confirm=accept)
src = Path(tempfile.mkdtemp()); (src / "tree" / "sub").mkdir(parents=True); (src / "tree" / "x.txt").write_text("xx"); (src / "tree" / "sub" / "y.bin").write_bytes(os.urandom(200_000)); (src / "tree" / "empty").mkdir()
(src / "one.dat").write_bytes(os.urandom(150_000)); os.utime(src / "one.dat", (1_600_000_000, 1_600_000_000))
(root / "up").mkdir()
files, bytes_ = [], []
r = se.upload(s, [src / "tree", src / "one.dat"], "/up", "rename", lambda *a: files.append(a), lambda d, t: bytes_.append((d, t)))
assert r == {"files": 3, "bytes": 350_002, "skipped": 0, "failed": []}, r
assert (root / "up" / "tree" / "sub" / "y.bin").read_bytes() == (src / "tree" / "sub" / "y.bin").read_bytes() and (root / "up" / "tree" / "empty").is_dir()
assert int((root / "up" / "one.dat").stat().st_mtime) == 1_600_000_000
assert bytes_[-1] == (350_002, 350_002) and [f[1:3] for f in files] == [(1, 3), (2, 3), (3, 3)], files
assert not list(root.rglob("*.tbpart"))
r = se.upload(s, [src / "one.dat"], "/up", "rename"); assert r["files"] == 1 and (root / "up" / "one (2).dat").exists()
(src / "one.dat").write_bytes(b"new"); r = se.upload(s, [src / "one.dat"], "/up", "overwrite"); assert (root / "up" / "one.dat").read_bytes() == b"new" and not list(root.rglob("*.tbpart"))
r = se.upload(s, [src / "one.dat"], "/up", "skip"); assert r["skipped"] == 1 and r["files"] == 0
# --- upload failure on one file is reported, the rest continue
(src / "ok.txt").write_text("ok"); (src / "denied").mkdir(); (src / "denied" / "f.txt").write_text("f"); (src / "denied" / "g.txt").write_text("g")
r = se.upload(s, [src / "denied", src / "ok.txt"], "/up", "rename")
print("denied-case:", r); assert r["files"] == 1 and len(r["failed"]) == 2 and all("no permission" in w for _, w in r["failed"]) and (root / "up" / "ok.txt").exists()
assert not list(root.rglob("*.tbpart"))
# --- download: folder tree and file, policies
dl = Path(tempfile.mkdtemp())
p, ents = s.listdir("/up"); tree = [(f"/up/{e.name}", e) for e in ents if e.name in ("tree",)]
prog = []
r = se.download(s, tree, dl, "rename", None, lambda d, t: prog.append((d, t))); assert r["files"] == 2 and r["failed"] == [], r
assert (dl / "tree" / "sub" / "y.bin").read_bytes() == (root / "up" / "tree" / "sub" / "y.bin").read_bytes() and (dl / "tree" / "empty").is_dir() and prog[-1][0] == prog[-1][1] == 200_002
r = se.download(s, tree, dl, "rename"); assert (dl / "tree" / "x (2).txt").exists()
r = se.download(s, tree, dl, "skip"); assert r["skipped"] == 2
(root / "up" / "tree" / "x.txt").write_text("changed"); r = se.download(s, tree, dl, "overwrite"); assert (dl / "tree" / "x.txt").read_text() == "changed"
assert not list(dl.rglob("*.tbpart"))
# --- cancel mid-transfer leaves no part file
srv.stop(); srv = Server(root, pubkey=key, slow=0.01); P = srv.port; s.close()
s = se.Session(); s.connect("127.0.0.1", "joey", "pw", P, confirm=accept)
ev = threading.Event(); big = src / "big.bin"; big.write_bytes(os.urandom(3_000_000))
t0 = time.time()
try: se.upload(s, [big], "/up", "rename", on_bytes=lambda d, t: ev.set() if d > 500_000 else None, cancel=ev); raise SystemExit("not cancelled")
except Cancelled: pass
assert not list(root.rglob("*.tbpart")) and not (root / "up" / "big.bin").exists(), list(root.rglob("big*")); print("cancel upload took", round(time.time() - t0, 2))
ev.clear()
try: se.download(s, [("/b.bin", se.Entry("b.bin", False, 300_000, 0, False))] , dl, "rename", on_bytes=lambda d, t: ev.set() if d > 100_000 else None, cancel=ev); raise SystemExit("not cancelled")
except Cancelled: pass
assert not list(dl.glob("*.tbpart")) and not (dl / "b.bin").exists()
# --- browsing ops
s.mkdir("/up/newdir"); assert (root / "up" / "newdir").is_dir()
try: s.mkdir("/up/newdir"); raise SystemExit("dup mkdir")
except se.SftpError as e: print(e)
s.rename("/up/newdir", "/up/renamed"); assert (root / "up" / "renamed").is_dir()
try: s.rename("/up/renamed", "/up/tree"); raise SystemExit("rename onto existing")
except se.SftpError as e: print(e)
s.delete("/up/tree", True); assert not (root / "up" / "tree").exists()
s.delete("/up/one.dat", False); assert not (root / "up" / "one.dat").exists()
try: s.listdir("/nope"); raise SystemExit("listdir nope")
except se.SftpError as e: print(e)
try: s.normalize("/nope/zzz")
except se.SftpError as e: print("normalize", e)
# --- connection lost during transfer
srv.drop_clients(); time.sleep(.3)
try: se.upload(s, [src / "ok.txt"], "/up", "rename"); raise SystemExit("lost not detected")
except (se.SftpError, EOFError, OSError, paramiko.SSHException) as e: print("lost:", e.__class__.__name__, e)
assert not s.connected
# --- local listing + names
p, ents = se.local_list(str(src)); assert ents[0].is_dir and ents[0].name in ("denied", "tree")
try: se.local_list(str(src / "nothing")); raise SystemExit("local nothing")
except se.SftpError: pass
for bad in ("", ".", "..", "/", "\\"):
    try: se.clean_name(bad) if bad in ("", ".", "..") else None
    except se.SftpError: pass
assert se.clean_name("a/b\\c") == "a_b_c" and se.human(1536) == "1.5 KB"
print("SFTP ENGINE OK")
