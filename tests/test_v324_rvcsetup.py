"""RVC set-up from inside Toolbox: the safety check for voice files, installing the engine (fake downloads and programs),
searching and downloading voices (fake Hugging Face). Nothing real is downloaded or started."""
import io, json, os, pickle, sys, tempfile, threading, time, zipfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import http.server
from pathlib import Path
from toolbox_app import rvc_setup as rs

fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)

base = Path(tempfile.mkdtemp()) / "rvc"
rs.BASE_OVERRIDE = str(base); rs.PY_REL = "python.exe"
def zip_bytes(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in files.items(): z.writestr(n, d)
    return b.getvalue()
def ckpt(pk): return zip_bytes({"m/data.pkl": pk, "m/data/0": b"\0" * 64})
PLAIN = ckpt(b"\x80\x02ctorch._utils\n_rebuild_tensor_v2\nq\x00)Rq\x01.")
PLAIN_DICT = ckpt(pickle.dumps({"weight": {"a": [1, 2.5]}, "config": [1, 2, 3], "f0": 1, "version": "v2"}, protocol=2))
class Evil:
    def __reduce__(self): return (os.system, ("echo bad > " + os.path.join(home, "pwned"),))
EVIL = ckpt(pickle.dumps(Evil(), protocol=2)); EVIL4 = ckpt(pickle.dumps(Evil(), protocol=4))
TORCHLOAD = ckpt(b"\x80\x02ctorch\nload\nq\x00)Rq\x01.")
MEMO_TRICK = ckpt(b"\x80\x02ctorch._utils\n_rebuild_tensor_v2\nq\x00cposix\nsystem\nq\x01.")        # a safe name first, then an unsafe one
tmp = Path(tempfile.mkdtemp())
def scan(data, name="m.pth"):
    p = tmp / name; p.write_bytes(data); return rs.scan_checkpoint(p)

# ---------------------------------------------------------------- the safety check
check("a plain model file is accepted", scan(PLAIN) == "" and scan(PLAIN_DICT) == "")
for label, data in (("os.system", EVIL), ("os.system (protocol 4)", EVIL4), ("torch.load", TORCHLOAD), ("a name used after a safe one", MEMO_TRICK)):
    why = scan(data); check(f"a file calling {label} is refused", "program call" in why, why)
check("... and nothing of it was run", not os.path.exists(os.path.join(home, "pwned")))
check("a file that is not a zip (old format) is refused", "old kind" in scan(b"\x80\x02}q\x00."))
check("a zip without a pickle is refused", "does not look" in scan(zip_bytes({"a.txt": b"x"})))
check("a broken pickle is refused", "could not be read" in scan(ckpt(b"\x80\x02garbage")))
check("a missing file is refused", "could not be read" in rs.scan_checkpoint(tmp / "nope.pth") or "old kind" in rs.scan_checkpoint(tmp / "nope.pth"))

# ---------------------------------------------------------------- paths and helpers
check("python lives under the data folder's rvc/python", rs.python_path() == base / "python" / "python.exe" and rs.voices_dir() == base / "voices")
env = rs.child_env()
check("the engine's environment is private (no user site, own HF cache, no PYTHONPATH)", env["PYTHONNOUSERSITE"] == "1" and env["HF_HOME"] == str(base / "hf") and "PYTHONPATH" not in env)
check("not installed at first", not rs.is_installed() and rs.engine_info() == {})
for why, tail in (("space", ["OSError: [Errno 28] No space left on device"]), ("version", ["ERROR: No matching distribution found for x"]),
                  ("net", ["urllib3.exceptions.ReadTimeoutError: timed out"]), ("perm", ["PermissionError: [WinError 5] Access is denied"]), ("other", ["boom happened"])):
    msg = rs.explain_pip_failure(tail)
    check(f"pip failure explained: {why}", {"space": "disk space", "version": "64-bit", "net": "interrupted", "perm": "refused to write", "other": "boom happened"}[why] in msg, msg)

# ---------------------------------------------------------------- unpacking the Python package
nupkg = tmp / "py.nupkg"; nupkg.write_bytes(zip_bytes({"tools/python.exe": b"MZ", "tools/Lib/os.py": b"#", "tools/Lib/site-packages/pip/__init__.py": b"#", "[Content_Types].xml": b"x", "python.nuspec": b"x"}))
d = tmp / "py"; rs.extract_python(nupkg, d)
check("only tools/ is unpacked, without the prefix", (d / "python.exe").read_bytes() == b"MZ" and (d / "Lib" / "os.py").exists() and not (d / "python.nuspec").exists() and not (d / "[Content_Types].xml").exists())
bad = tmp / "bad.nupkg"; bad.write_bytes(zip_bytes({"tools/python.exe": b"MZ", "tools/../../escaped.txt": b"x"}))
try: rs.extract_python(bad, tmp / "py2"); ok = False
except rs.SetupError as e: ok = "outside" in str(e)
check("a package with a path leading outside its folder is refused", ok and not (tmp / "escaped.txt").exists())
nope = tmp / "nopy.nupkg"; nope.write_bytes(zip_bytes({"tools/readme.txt": b"x"}))
try: rs.extract_python(nope, tmp / "py3"); ok = False
except rs.SetupError as e: ok = "python.exe" in str(e)
check("a package without python.exe is refused", ok)
junk = tmp / "junk.nupkg"; junk.write_bytes(b"not a zip" * 100)
try: rs.extract_python(junk, tmp / "py4"); ok = False
except rs.SetupError as e: ok = "damaged" in str(e)
check("a damaged package is explained", ok)

# ---------------------------------------------------------------- download_file against a local server
FILES = {"/a.bin": b"x" * 5000, "/empty": b"", "/big": b"y" * 3000}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path in FILES:
            body = FILES[self.path]; self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        else: self.send_response(404); self.end_headers()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); BASE = f"http://127.0.0.1:{srv.server_address[1]}"
threading.Thread(target=srv.serve_forever, daemon=True).start()
try: rs.download_file(BASE + "/a.bin", tmp / "x"); ok = False
except rs.SetupError as e: ok = "secure" in str(e)
check("a plain http address is refused", ok)
rs.SECURE_PREFIXES = ("https://", BASE)
seen = []
p = rs.download_file(BASE + "/a.bin", tmp / "dl" / "a.bin", progress=lambda d, t: seen.append((d, t)))
check("a file downloads with progress", p.stat().st_size == 5000 and seen and seen[-1] == (5000, 5000))
for url, frag, kw in (("/empty", "empty", {}), ("/nothere", "404", {}), ("/big", "bigger", {"max_bytes": 1000})):
    try: rs.download_file(BASE + url, tmp / "z", **kw); ok = False
    except rs.SetupError as e: ok = frag in str(e)
    check(f"download {url}: explained", ok)
try: rs.download_file(BASE + "/a.bin", tmp / "c", cancelled=lambda: True); ok = False
except rs.SetupError as e: ok = "Cancelled" in str(e)
check("a download can be cancelled", ok)
try: rs.download_file("https://127.0.0.1:1/x", tmp / "n"); ok = False
except rs.SetupError as e: ok = "Couldn't download" in str(e)
check("no connection is explained", ok)

# ---------------------------------------------------------------- installing the engine (fake download, fake programs)
log = {"cmds": [], "downloads": []}
def fake_download(url, dst, progress=None, cancelled=None, max_bytes=0, timeout=0):
    log["downloads"].append(url); dst = Path(dst); dst.parent.mkdir(parents=True, exist_ok=True)
    if progress: progress(10, 20); progress(20, 20)
    dst.write_bytes(nupkg.read_bytes() if url == rs.NUGET_PYTHON else (PLAIN if url == rs.RMVPE_URL else b"?" * 2000))
    return dst
state = {"pip_rc": 0, "pip_tail": [], "warm_ok": True, "version": "3 11", "cuda": True, "pipver_rc": 0}
def fake_run(cmd, on_line=None, cancelled=None, cwd=None, env=None, timeout=0):
    log["cmds"].append(cmd)
    if cancelled and cancelled(): raise rs.SetupError("Cancelled.")
    j = " ".join(map(str, cmd))
    if "sys.version_info" in j: return 0, [state["version"]]
    if j.endswith("pip --version"): return state["pipver_rc"], ["pip 24.0"]
    if "ensurepip" in j: return 0, []
    if " install " in j:
        for line in ("Collecting infer_rvc_python", "Downloading torch-2.1.0-cp311-win_amd64.whl (190.0 MB)", "Collecting numpy", "Installing collected packages: a, b"):
            if on_line: on_line(line)
        return state["pip_rc"], state["pip_tail"] or ["Successfully installed x"]
    if "--warmup" in j: return (0, ["WARMUP-OK"]) if state["warm_ok"] else (1, ["ImportError: DLL load failed"])
    if "torch.cuda" in j: return 0, ["CUDA True" if state["cuda"] else "CUDA False"]
    return 0, []
prog = []
def progress(f, t): prog.append((f, t))
res = rs.install_engine(progress, base=base, download=fake_download, run=fake_run, machine_ok=True)
check("install: the Python package is downloaded from NuGet and the pitch model after the engine", log["downloads"] == [rs.NUGET_PYTHON, rs.RMVPE_URL], log["downloads"])
pips = [c for c in log["cmds"] if "install" in c]
check("install: one pip run for the engine, no graphics-card index", len(pips) == 1 and pips[0][-1] == rs.PACKAGE and "--index-url" not in pips[0], pips)
check("install: setuptools (with pkg_resources, which the engine imports) is installed in the same run", "setuptools<81" in pips[0] and pips[0].index("setuptools<81") < pips[0].index(rs.PACKAGE), pips[0])
check("install: pip is the private Python's and never writes to a user site", str(rs.python_path(base)) == pips[0][0] and "--no-warn-script-location" in pips[0])
check("install: it is finished: marker, runner, pitch model, Python", rs.is_installed(base) and rs.runner_path(base).is_file() and rs.rmvpe_path(base).is_file() and rs.python_path(base).is_file())
fr = [f for f, _t in prog if f is not None]
fr = [round(f, 3) for f in fr]
check("install: progress only grows and ends at 100%", fr == sorted(fr) and fr[-1] == 1.0 and any(0.1 < f < 0.9 for f in fr), fr[:6])
check("install: the text names what is happening", any(t and "Python" in t for _f, t in prog) and any(t and "torch" in t for _f, t in prog) and any(t and "pitch" in t for _f, t in prog))
check("install: the warm-up ran in the engine's folder and the result is remembered", rs.engine_info(base).get("gpu_build") is False and res == {"gpu_build": False, "cuda_works": False})
check("install: the runner is the real one", rs.runner_path(base).read_text(encoding="utf-8") == rs.RUNNER and "BaseLoader" in rs.RUNNER)
# a second run starts from what is there
log["cmds"].clear(); log["downloads"].clear()
rs.install_engine(progress, base=base, download=fake_download, run=fake_run, machine_ok=True)
check("install again: Python and the pitch model are not downloaded twice", log["downloads"] == [], log["downloads"])
# graphics card
shutil_dirs = [base / "python", base / "engine.json", base / "rmvpe.pt"]
rs.remove_engine(base)
(base / "voices").mkdir(parents=True, exist_ok=True); (base / "voices" / "keep.pth").write_bytes(b"v")
check("remove: the engine is gone, the voices stay", not rs.is_installed(base) and not (base / "python").exists() and not (base / "hf").exists() and (base / "voices" / "keep.pth").exists())
log["cmds"].clear(); log["downloads"].clear()
res = rs.install_engine(progress, gpu=True, base=base, download=fake_download, run=fake_run, machine_ok=True)
pips = [c for c in log["cmds"] if "install" in c]
check("install with a graphics card: torch from the CUDA index first, then the engine", len(pips) == 2 and "--index-url" in pips[0] and pips[0][pips[0].index("--index-url") + 1] == rs.GPU_INDEX and "torch" in pips[0] and pips[1][-1] == rs.PACKAGE, pips)
check("... and it is remembered that CUDA works", res == {"gpu_build": True, "cuda_works": True} and rs.engine_info(base)["cuda_works"] is True)
state["cuda"] = False; rs.remove_engine(base)
res = rs.install_engine(progress, gpu=True, base=base, download=fake_download, run=fake_run, machine_ok=True)
check("a graphics-card install on a PC without a usable card says so", res["cuda_works"] is False and "processor will be used" in prog[-1][1], prog[-1])
# failures
rs.remove_engine(base)
state.update(pip_rc=1, pip_tail=["ERROR: Could not find a version that satisfies"])
try: rs.install_engine(progress, base=base, download=fake_download, run=fake_run, machine_ok=True); ok = False
except rs.SetupError as e: ok = "64-bit" in str(e)
check("a pip failure is explained and nothing is marked installed", ok and not rs.is_installed(base))
state.update(pip_rc=0, pip_tail=[], warm_ok=False)
try: rs.install_engine(progress, base=base, download=fake_download, run=fake_run, machine_ok=True); ok = False
except rs.SetupError as e: ok = "does not start" in str(e) and "DLL" in str(e)
check("an engine that does not start is reported with its last line", ok and not rs.is_installed(base))
state.update(warm_ok=True, version="3 13")
rs.remove_engine(base)
try: rs.install_engine(progress, base=base, download=fake_download, run=fake_run, machine_ok=True); ok = False
except rs.SetupError as e: ok = "does not start" in str(e) or "Python" in str(e)
check("a Python of the wrong version is refused", ok)
state.update(version="3 11")
try: rs.install_engine(progress, base=base, download=fake_download, run=fake_run, machine_ok=False); ok = False
except rs.SetupError as e: ok = "64-bit" in str(e)
check("a 32-bit Windows is refused up front", ok)
rs.remove_engine(base)
try: rs.install_engine(progress, cancelled=lambda: True, base=base, download=fake_download, run=fake_run, machine_ok=True); ok = False
except rs.SetupError as e: ok = "Cancelled" in str(e)
check("cancelling stops the install", ok and not rs.is_installed(base))
def evil_download(url, dst, **kw):
    dst = Path(dst); dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(nupkg.read_bytes() if url == rs.NUGET_PYTHON else EVIL); return dst
rs.remove_engine(base)
try: rs.install_engine(progress, base=base, download=evil_download, run=fake_run, machine_ok=True); ok = False
except rs.SetupError as e: ok = "pitch model was refused" in str(e)
check("a pitch model that fails the safety check is refused", ok and not rs.rmvpe_path(base).exists() and not rs.is_installed(base))

# ---------------------------------------------------------------- v34: the numpy 1.x / 2.x mix-up ("numpy.dtype size changed")
ABI = "ValueError: numpy.dtype size changed, may indicate binary incompatibility. Expected 96 from C header, got 88 from PyObject"
check("v34: the numpy mix-up is recognised", rs.is_numpy_abi_problem(ABI) and rs.is_numpy_abi_problem("A module that was compiled using NumPy 1.x cannot be run in NumPy 2.0")
      and not rs.is_numpy_abi_problem("ImportError: DLL load failed") and not rs.is_numpy_abi_problem("binary incompatibility in some other thing"))
check("v34: the engine install pins numpy below 2 in the same pip run", rs.NUMPY_PIN in rs.HELPERS and rs.NUMPY_PIN == "numpy>=1.26,<2")
rs.remove_engine(base)
log["cmds"].clear(); state.update(warm_ok=True, version="3 11", pip_rc=0, pip_tail=[])
res = rs.install_engine(progress, base=base, download=fake_download, run=fake_run, machine_ok=True)
check("v34: numpy<2 is on the engine's pip command line", any(rs.NUMPY_PIN in c for c in log["cmds"] if " install " in " ".join(map(str, c))), log["cmds"][:5])
# a first start that fails with the mix-up is repaired (numpy back below 2) and tried again
rs.remove_engine(base); log["cmds"].clear()
seq = {"warm": 0, "installs": 0}
def abi_run(cmd, on_line=None, cancelled=None, cwd=None, env=None, timeout=0):
    j = " ".join(map(str, cmd))
    if "--warmup" in j:
        log["cmds"].append(cmd); seq["warm"] += 1
        return (1, [ABI]) if seq["warm"] == 1 else (0, ["WARMUP-OK"])
    if " install " in j:
        seq["installs"] += 1
    return fake_run(cmd, on_line=on_line, cancelled=cancelled, cwd=cwd, env=env, timeout=timeout)
res = rs.install_engine(progress, base=base, download=fake_download, run=abi_run, machine_ok=True)
check("v34: a numpy mix-up at the first start is repaired once and the engine then installs", seq["warm"] == 2 and seq["installs"] == 2 and rs.is_installed(base), seq)
# when the light repair is not enough, the compiled parts are reinstalled too
rs.remove_engine(base)
seq.update(warm=0, installs=0); cmds = []
def abi_run2(cmd, on_line=None, cancelled=None, cwd=None, env=None, timeout=0):
    j = " ".join(map(str, cmd)); cmds.append(j)
    if "--warmup" in j:
        seq["warm"] += 1
        return (1, [ABI]) if seq["warm"] < 3 else (0, ["WARMUP-OK"])
    return fake_run(cmd, on_line=on_line, cancelled=cancelled, cwd=cwd, env=env, timeout=timeout)
rs.install_engine(progress, base=base, download=fake_download, run=abi_run2, machine_ok=True)
check("v34: the second repair reinstalls the compiled packages", seq["warm"] == 3 and any("--force-reinstall" in c and "pyworld" in c for c in cmds) and rs.is_installed(base), seq)
# still broken after both repairs: the person gets the last line
rs.remove_engine(base)
def abi_run3(cmd, on_line=None, cancelled=None, cwd=None, env=None, timeout=0):
    j = " ".join(map(str, cmd))
    if "--warmup" in j: return 1, [ABI]
    return fake_run(cmd, on_line=on_line, cancelled=cancelled, cwd=cwd, env=env, timeout=timeout)
try: rs.install_engine(progress, base=base, download=fake_download, run=abi_run3, machine_ok=True); ok = False
except rs.SetupError as e: ok = "does not start" in str(e) and "dtype size changed" in str(e)
check("v34: a mix-up that cannot be repaired is reported and nothing is marked installed", ok and not rs.is_installed(base))
rs.remove_engine(base)

# ---------------------------------------------------------------- searching voices (fake Hugging Face)
def zeros(n): return n * 1024 * 1024
REPOS = [{"id": "alice/MarioVoices"}, {"id": "bob/Luigi-RVC"}, {"id": "bad id with spaces"}, {"id": "carol/empty"}]
INFO = {"alice/MarioVoices": {"siblings": [
            {"rfilename": "README.md", "size": 100}, {"rfilename": "Mario Dream.zip", "size": zeros(58)}, {"rfilename": "tiny.zip", "size": 2000},
            {"rfilename": "huge.zip", "size": zeros(900)}, {"rfilename": "G_23333.pth", "size": zeros(60)}, {"rfilename": "pretrained/f0G40k.pth", "size": zeros(60)},
            {"rfilename": "luigi/luigi.pth", "size": zeros(55)}, {"rfilename": "luigi/luigi.index", "size": zeros(30)}, {"rfilename": "rmvpe.pt", "size": zeros(180)}]},
        "bob/Luigi-RVC": {"siblings": [{"rfilename": "Luigi_v2.pth", "size": zeros(60)}, {"rfilename": "train/D_1000.pth", "size": zeros(100)}]},
        "carol/empty": {"siblings": []}}
asked = []
def fake_json(url, timeout=30):
    asked.append(url)
    if "/api/models?" in url: return REPOS
    repo = url.split("/api/models/")[1].split("?")[0]
    if repo not in INFO: raise rs.SetupError("missing")
    return INFO[repo]
vs = rs.search_voices("mario", get_json=fake_json)
names = sorted(v.name for v in vs)
check("search: zip and pth voices of the matching repos, training files and tiny/huge files left out", names == ["Luigi_v2", "Mario Dream", "luigi"], names)
check("search: the request asks for 'mario rvc' sorted by downloads, with file sizes", "search=mario+rvc" in asked[0] and "sort=downloads" in asked[0] and any("blobs=true" in a for a in asked[1:]), asked[:2])
lu = next(v for v in vs if v.name == "luigi")
check("search: a .pth is paired with the .index of its folder, and the author is the repo owner", lu.index == "luigi/luigi.index" and lu.author == "alice" and lu.size == zeros(55), lu)
check("search: repo ids with odd characters are not asked for", not any("bad id" in a or "bad%20id" in a for a in asked))
try: rs.search_voices("x", get_json=lambda u, timeout=30: {"oops": 1}); ok = False
except rs.SetupError as e: ok = "unexpected" in str(e)
check("search: an unexpected answer is an error", ok)
def boom(u, timeout=30): raise rs.SetupError("Couldn't reach the voice library (x).")
try: rs.search_voices("x", get_json=boom); ok = False
except rs.SetupError as e: ok = "Couldn't reach" in str(e)
check("search: no connection is explained", ok)

# ---------------------------------------------------------------- downloading voices
def make_dl(content):
    def dl(url, dst, progress=None, cancelled=None, max_bytes=0, timeout=0):
        Path(dst).parent.mkdir(parents=True, exist_ok=True); Path(dst).write_bytes(content(url));
        if progress: progress(5, 10); progress(10, 10)
        return Path(dst)
    return dl
good_zip = zip_bytes({"Mario Dream/mario.pth": PLAIN, "Mario Dream/added_mario.index": b"i" * 50, "readme.txt": b"hi", "__MACOSX/._mario.pth": b"x", "G_100.pth": PLAIN, "../../escape.pth": PLAIN})
v_zip = rs.OnlineVoice("alice/MarioVoices", "Mario Dream.zip", "Mario Dream", zeros(58), "alice", "")
root = Path(tempfile.mkdtemp()); got = []
added = rs.download_voice(v_zip, root, progress=lambda d, t: got.append((d, t)), download=make_dl(lambda u: good_zip))
folder = root / "alice_MarioVoices" / "Mario Dream"
check("voice zip: the .pth and .index are kept in a folder named after the voice", sorted(p.name for p in folder.iterdir()) == ["added_mario.index", "escape.pth", "mario.pth"], sorted(p.name for p in folder.iterdir()))
check("voice zip: training files, readmes and mac junk are left out, the path of every file is cut to its name (nothing escapes)", not (root.parent / "escape.pth").exists() and not (folder / "readme.txt").exists() and not (folder / "G_100.pth").exists())
check("voice zip: the pth files that were added are returned and progress was reported", {p.name for p in added} == {"mario.pth", "escape.pth"} and got and got[-1] == (10, 10), added)
# the .pth is picked up by the RVC provider
from toolbox_app import character_engine as ce
check("the provider lists the downloaded voice, with its index", [v.name for v in ce.Rvc(root).voices()][0] in ("escape", "mario") and "with index" in next(v for v in ce.Rvc(root).voices("mario") if v.name == "mario").detail)
mixed = zip_bytes({"a/good.pth": PLAIN, "a/evil.pth": EVIL, "a/x.index": b"i"})
r2 = Path(tempfile.mkdtemp())
added = rs.download_voice(rs.OnlineVoice("u/r", "mix.zip", "mix", 1, "u", ""), r2, download=make_dl(lambda u: mixed))
check("voice zip: a voice that fails the check is deleted, the good one stays", [p.name for p in added] == ["good.pth"] and not (r2 / "u_r" / "mix" / "evil.pth").exists())
try: rs.download_voice(rs.OnlineVoice("u/e", "e.zip", "e", 1, "u", ""), r2, download=make_dl(lambda u: zip_bytes({"e.pth": EVIL})));  ok = False
except rs.SetupError as e: ok = "refused and deleted" in str(e)
check("voice zip: when every voice fails the check it is an error and the folder is removed", ok and not (r2 / "u_e" / "e").exists())
try: rs.download_voice(rs.OnlineVoice("u/n", "n.zip", "n", 1, "u", ""), r2, download=make_dl(lambda u: zip_bytes({"readme.txt": b"x"}))); ok = False
except rs.SetupError as e: ok = "no voice model" in str(e).lower()
check("voice zip: a zip without a voice is explained", ok)
try: rs.download_voice(rs.OnlineVoice("u/b", "b.zip", "b", 1, "u", ""), r2, download=make_dl(lambda u: b"not a zip at all" * 50)); ok = False
except rs.SetupError as e: ok = "damaged" in str(e)
check("voice zip: a damaged zip is explained", ok)
urls = []
def dl_pth(url, dst, **kw):
    urls.append(url); Path(dst).parent.mkdir(parents=True, exist_ok=True); Path(dst).write_bytes(PLAIN if url.endswith(".pth") else b"i" * 40); return Path(dst)
added = rs.download_voice(lu, r2, download=dl_pth)
check("a single .pth is downloaded with its .index from the right addresses", [p.name for p in added] == ["luigi.pth"] and (r2 / "alice_MarioVoices" / "luigi" / "luigi.index").exists()
      and urls == ["https://huggingface.co/alice/MarioVoices/resolve/main/luigi/luigi.pth", "https://huggingface.co/alice/MarioVoices/resolve/main/luigi/luigi.index"], urls)
try: rs.download_voice(rs.OnlineVoice("u/p", "p.pth", "p", 1, "u", ""), r2, download=make_dl(lambda u: EVIL)); ok = False
except rs.SetupError as e: ok = "refused and deleted" in str(e)
check("a single .pth that fails the check is refused", ok and not list((r2 / "u_p").rglob("*.pth")) if (r2 / "u_p").exists() else ok)
def cancel_dl(url, dst, **kw): raise rs.SetupError("Cancelled.")
try: rs.download_voice(rs.OnlineVoice("u/c", "c.zip", "c", 1, "u", ""), r2, download=cancel_dl); ok = False
except rs.SetupError as e: ok = "Cancelled" in str(e)
check("cancelling a voice download leaves no folder behind", ok and not (r2 / "u_c").exists())

srv.shutdown()
print("FAILS:", fails)
sys.exit(1 if fails else 0)
