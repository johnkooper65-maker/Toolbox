import os, sys, tempfile, threading, time, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import toolfiles as tf, winintegration as wi, system, core
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
core.DATA_DIR = Path(tempfile.mkdtemp())
import toolbox_app.viewer as V
d = tempfile.mkdtemp()
files = []
for i in range(60):
    p = os.path.join(d, f"pic{i:02d}.png"); open(p, "wb").write(b"x"); files.append(p)
# ---- argument parsing
check("tool_args: id + all files", tf.tool_args(["x", "--tool", "File Converter", files[0], files[1]]) == ("File Converter", [files[0], files[1]]))
check("tool_args: none", tf.tool_args(["x"]) == (None, []) and tf.tool_args(["x", "--tool", "A"]) == (None, []))
check("tool_args: stops at the next flag", tf.tool_args(["x", "--tool", "A", files[0], "--autostart"]) == ("A", [files[0]]))
# ---- registry: models and stable names
keys = dict(wi.menu_keys(".png")); base = "software\\classes\\systemfileassociations\\.png\\shell\\toolbox".lower()
kk = {k.lower(): v for k, v in keys.items()}
check("the Toolbox menu itself allows up to 100 files (Player)", kk[base]["MultiSelectModel"] == "Player", kk[base])
conv = kk[base + "\\shell\\02converter"]; paint = kk[base + "\\shell\\10paint"]
check("tools that take many files say so", conv["MultiSelectModel"] == "Player")
check("single-file tools stay single", paint["MultiSelectModel"] == "Single")
for ext in (".png", ".mp4", ".mp3", ".pdf", ".epub", ".docx", ".exe", ".gif"):
    ks = {k.lower(): v for k, v in dict(wi.menu_keys(ext)).items()}
    b = "software\\classes\\systemfileassociations\\" + ext + "\\shell\\toolbox"
    check(f"{ext}: parent is Player, every item has a model", ks[b]["MultiSelectModel"] == "Player" and all("MultiSelectModel" in v for k, v in ks.items() if k.startswith(b + "\\shell\\") and not k.endswith("command")))
# same action = same key name on every file type
names = {}
for ext in wi.all_extensions():
    for k, v in wi.menu_keys(ext):
        if k.endswith("\\command"): continue
        n = k.rsplit("\\", 1)[1]
        if n == "Toolbox": continue
        names.setdefault(n[2:], set()).add(n[:2])
check("one number per action across all file types", all(len(v) == 1 for v in names.values()), names)
check("pdf editor still first for a PDF", sorted(k for k, _ in wi.menu_keys(".pdf") if k.endswith("shell\\" + "01pdf")) != [])
ck = dict(wi.compress_keys())
check("Archive menu allows many files", all(v.get("MultiSelectModel") == "Player" for k, v in ck.items() if "\\command" not in k))
check("Open with Toolbox allows many files", dict(wi.open_with_keys())[wi.CLASSES + "Applications\\" + wi.open_with_name() + "\\shell\\open"]["MultiSelectModel"] == "Player")
check("default-app groups allow many files", any(v.get("MultiSelectModel") == "Player" for k, v in wi.group_keys("pictures" if "pictures" in wi.filetypes.GROUPS else wi.filetypes.ORDER[0])))
# the menu state notices old layouts
class W:
    HKEY_CURRENT_USER = 1
    def __init__(s): s.keys = {}
    class _K:
        def __init__(s, w, p): s.w, s.p = w, p
        def __enter__(s): return s
        def __exit__(s, *a): pass
    def CreateKey(s, h, p): s.keys.setdefault(p.lower(), {}); return W._K(s, p.lower())
    def OpenKey(s, h, p, *a):
        if p.lower() not in s.keys: raise OSError()
        return W._K(s, p.lower())
    def SetValueEx(s, k, n, r, t, v): s.keys[k.p][n] = v
    def QueryValueEx(s, k, n):
        if n not in s.keys[k.p]: raise OSError()
        return (s.keys[k.p][n], 1)
    REG_SZ = 1; REG_NONE = 0; KEY_SET_VALUE = 2
    def EnumKey(s, k, i):
        pref = k.p + "\\"; subs = sorted({x[len(pref):].split("\\")[0] for x in s.keys if x.startswith(pref)})
        if i >= len(subs): raise OSError()
        return subs[i]
    def DeleteKey(s, h, p): s.keys.pop(p.lower(), None)
w = W()
wi.install_context_menu(w, lambda: None)
check("menu installs 'on'", wi.context_menu_state(w) == "on")
# an old install (item numbered by position, Single everywhere, no Player on the parent) is seen as stale
old = "software\\classes\\systemfileassociations\\.png\\shell\\toolbox"
w.keys[old]["MultiSelectModel"] = "Document"
check("an older layout is refreshed", wi.context_menu_state(w) == "stale")
wi.install_context_menu(w, lambda: None); check("and fixed", wi.context_menu_state(w) == "on")
# ---- gathering: 40 copies start one after another; one of them gets them all
core.DATA_DIR = Path(tempfile.mkdtemp())
results = {}
def one(i):
    time.sleep(i * 0.02)
    results[i] = tf.collect("File Converter", files[i], idle=0.6, max_wait=20)
th = [threading.Thread(target=one, args=(i,)) for i in range(40)]
t0 = time.time(); [t.start() for t in th]; [t.join() for t in th]
got = [r for r in results.values() if r is not None]
check("exactly one copy carries the whole selection", len(got) == 1 and sorted(got[0]) == sorted(files[:40]), [len(g) for g in got])
check("the others gave their file away", sum(1 for r in results.values() if r is None) == 39)
# ---- prepare rewrites argv
core.DATA_DIR = Path(tempfile.mkdtemp())
argv = ["main.py", "--tool", "Slideshow Maker", files[5]]
ok = tf.prepare(argv, idle=0.3, max_wait=5)
check("a lone file stays a lone file", ok and argv == ["main.py", "--tool", "Slideshow Maker", files[5]], argv)
argv2 = ["main.py", "--tool", "Slideshow Maker", files[1], files[0]]
check("a list already in argv is kept as it is", tf.prepare(argv2) and argv2[3:] == [files[1], files[0]])
# ---- stash
sf = tf.stash(files[:50])
check("long lists travel in a small file", Path(sf).is_file() and len(sf) < 600)
back = tf.unstash(sf)
check("and come back whole; the file is removed", back == files[:50] and not Path(sf).exists())
evil = Path(tempfile.mkdtemp()) / "openfiles-1.json"; evil.write_text(json.dumps(["/etc/passwd"]))
check("only Toolbox's own folder is read", tf.unstash(str(evil)) == [] and evil.exists())
check("garbage is ignored", tf.unstash("nope") == [])
# ---- second copy hands a many-file selection to the running one
import socket
got_msgs = []
srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(2); port = srv.getsockname()[1]
def serve():
    c, _ = srv.accept(); got_msgs.append(c.recv(700).decode()); c.sendall(b"ok"); c.close()
threading.Thread(target=serve, daemon=True).start()
system.PORT = port
r = system.become_only_instance(tool_file=("File Converter", files[:30]))
time.sleep(.2)
check("a running copy gets 'openfiles:' with the stash", r is False and got_msgs and got_msgs[0].startswith("openfiles:File Converter|"), (r, got_msgs))
check("the stash holds the 30 files", len(tf.unstash(got_msgs[0].split("|", 1)[1])) == 30)
print("FAILED:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
