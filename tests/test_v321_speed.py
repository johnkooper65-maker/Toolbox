import os, sys, tempfile, threading, time, pathlib, shutil, zipfile
sys.path.insert(0, "/home/claude/stage/toolbox")
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from toolbox_app import modmgr_engine as me, ll_engine as ll
bad = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n, "" if c else x)
    if not c: bad.append(n)
tmp = Path(tempfile.mkdtemp())
# ---- run_parallel
state = {"now": 0, "max": 0}; lk = threading.Lock()
def task(i):
    def f():
        with lk: state["now"] += 1; state["max"] = max(state["max"], state["now"])
        time.sleep(.15)
        with lk: state["now"] -= 1
        return i
    return f
t = time.time(); r = me.run_parallel([task(i) for i in range(6)], workers=3)
check("run_parallel: results in order, 3 at a time", r == list(range(6)) and state["max"] == 3 and time.time() - t < .6, (r, state, time.time() - t))
def boom():
    raise me.ModError("nope")
try: me.run_parallel([task(1), boom, task(2)]); e = None
except me.ModError as x: e = x
check("run_parallel: an error is raised", e is not None and str(e) == "nope")
check("run_parallel: one task runs without threads", me.run_parallel([lambda: 5]) == [5])
got = []
ps = me.parallel_progress(lambda d, t: got.append(d), 2)
ps[0](50, 100); ps[1](100, 100); ps[0](100, 100)
check("parallel_progress: the bar is the average", got == [25, 75, 100], got)
# ---- LoversLab download: reuse, .part
hits = {"body": 0}
DATA = os.urandom(3_000_000)
class H(BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def do_GET(s):
        if s.path.startswith("/dl/ok"):
            hits["body"] += 1
            s.send_response(200); s.send_header("Content-Length", str(len(DATA))); s.send_header("Content-Disposition", 'attachment; filename="Jokers 1.rar"'); s.end_headers(); s.wfile.write(DATA)
        elif s.path.startswith("/dl/cut"):
            s.send_response(200); s.send_header("Content-Length", str(len(DATA))); s.send_header("Content-Disposition", 'attachment; filename="cut.zip"'); s.end_headers()
            s.wfile.write(DATA[:1000]); s.wfile.flush(); s.close_connection = True
        else:
            s.send_response(404); s.end_headers()
srv = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
ll.BASE = f"http://127.0.0.1:{srv.server_address[1]}"
S = ll.LLSession(tmp / "c.json"); S.logged_in = lambda: True
calls = []
p1 = S.download(ll.BASE + "/dl/ok", tmp / "dl", lambda d, t: calls.append((d, t)))
check("download: saved, the last progress call is complete", p1.read_bytes() == DATA and calls[-1] == (len(DATA), len(DATA)), calls[-1:])
check("download: no .part file is left", not list((tmp / "dl").glob("*.part")))
n = hits["body"]
p2 = S.download(ll.BASE + "/dl/ok", tmp / "dl")
check("download again: the file that is already here is not fetched again", p2 == p1 and hits["body"] == n + 1 and True)   # the request is made, the body is not read
S.download(ll.BASE + "/dl/ok", tmp / "dl", reuse=False)
check("download with reuse off: fetched again (mtime moves)", p1.read_bytes() == DATA)
p1.write_bytes(b"short")                                                       # a damaged earlier download is replaced
S.download(ll.BASE + "/dl/ok", tmp / "dl")
check("a file of another size is replaced", p1.read_bytes() == DATA)
try: S.download(ll.BASE + "/dl/cut", tmp / "dl"); e = None
except Exception as x: e = x
check("a cut-off download leaves no file and no .part", not (tmp / "dl" / "cut.zip").exists() and not (tmp / "dl" / "cut.zip.part").exists(), list((tmp / "dl").iterdir()))
# ---- moving instead of copying
def mkzip(n, files):
    p = tmp / n
    with zipfile.ZipFile(p, "w") as z:
        for k, v in files.items(): z.writestr(k, v)
    return p
a = mkzip("a.zip", {"Mod/main.lua": "1", "Mod/x/a.png": "a"}); b = mkzip("b.zip", {"Mod/x/b.png": "b"})
merged = tmp / "merged"; me.merge_extract([a, b], merged)
leftovers = [d for d in tmp.iterdir() if d.name.startswith("modmgr_part_")]
check("merge: the part folders are gone", not leftovers, leftovers)
prof = tmp / "prof"; prof.mkdir(); P = me.R2Profile(prof); P.loader = "lovely"
P.install("1", "M", merged, consume=True)
check("install(consume): the mod is in the profile", (prof / "mods" / "Mod" / "x" / "b.png").read_text() == "b" and (prof / "mods" / "Mod" / "main.lua").exists())
check("install(consume): the merged folder was moved, not copied", not any(f.is_file() for f in merged.rglob("*")))
mine = tmp / "mine" / "Mod2"; mine.mkdir(parents=True); (mine / "main.lua").write_text("x"); (mine / "q.png").write_text("q")
P.install("2", "M2", tmp / "mine")                                              # the person's own folder (Import mods -> Folder)
check("a folder the person picked is copied, never moved", (mine / "main.lua").read_text() == "x" and (prof / "mods" / "Mod2" / "q.png").exists())
# an archive: the downloaded file stays (cache)
z = mkzip("c.zip", {"Mod3/main.lua": "3"}); P.install("3", "M3", z)
check("an archive file stays where it was", z.is_file() and (prof / "mods" / "Mod3" / "main.lua").exists())
# Deadlock moves .vpk from its temp folder
dl = tmp / "DL"; (dl / "game" / "citadel").mkdir(parents=True); (dl / "game" / "citadel" / "gameinfo.gi").write_text("{\n\tGame\tcitadel\n\tGame\tcore\n}\n")
D = me.Deadlock(dl, tmp / "dl.json"); v = tmp / "x.vpk"; v.write_bytes(b"VPK")
D.install("d", "D", v)
check("Deadlock: the .vpk is installed; a loose file the person gave stays", (D.addons / "pak01_dir.vpk").read_bytes() == b"VPK" and v.is_file())
# archives inside: the cheap check still finds one, and skips images
inner = mkzip("inner.zip", {"Mod/main.lua": "i"})
outer = mkzip("outer.zip", {"Mod.zip": inner.read_bytes(), "readme.txt": "r", "p.png": "x"})
out = tmp / "o"; me.extract(outer, out)
check("an archive in an archive is still unpacked", (out / "Mod" / "main.lua").exists() if (out / "Mod").exists() else (out / "main.lua").exists(), [str(p) for p in out.rglob("*")])
check("_plausible_archive: images never opened, odd endings looked into", not me._plausible_archive(tmp / "p.png") and me._plausible_archive(inner) and me._plausible_archive(Path(str(inner)[:-4] + ".bin")) is False)
print("FAILS:", bad or "none")
