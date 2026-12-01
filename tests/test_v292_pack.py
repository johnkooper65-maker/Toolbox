import os,sys,tempfile,time,threading,tarfile,zipfile,subprocess
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import winintegration as wi, compress_engine as ce, quickpack as qp
bad=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ")+n+(" "+str(x) if x and not c else ""))
    if not c: bad.append(n)

class Key:
    def __init__(s, path): s.path = path
    def __enter__(s): return s
    def __exit__(s, *a): return False
class FakeW:
    HKEY_CURRENT_USER = "HKCU"; REG_SZ = 1; REG_NONE = 0; KEY_SET_VALUE = 2
    def __init__(s): s.keys = {}
    def CreateKey(s, hive, path):
        parts = path.lower().split("\\")
        for i in range(1, len(parts) + 1): s.keys.setdefault("\\".join(parts[:i]), {})
        return Key(path)
    def OpenKey(s, hive, path, *a):
        if path.lower() not in s.keys: raise FileNotFoundError(path)
        return Key(path)
    def SetValueEx(s, k, name, _r, t, v): s.keys[k.path.lower()][name] = v
    def QueryValueEx(s, k, name):
        d = s.keys[k.path.lower()]
        if name not in d: raise FileNotFoundError(name)
        return d[name], 1
    def DeleteValue(s, k, name):
        d = s.keys[k.path.lower()]
        if name not in d: raise FileNotFoundError(name)
        del d[name]
    def EnumKey(s, k, i):
        pre = k.path.lower() + "\\"
        kids = sorted({p[len(pre):].split("\\")[0] for p in s.keys if p.startswith(pre)})
        if i >= len(kids): raise OSError("done")
        return kids[i]
    def DeleteKey(s, hive, path):
        pre = path.lower() + "\\"
        if path.lower() not in s.keys: raise FileNotFoundError(path)
        if any(p.startswith(pre) for p in s.keys): raise OSError("has subkeys")
        del s.keys[path.lower()]

w=FakeW()
wi.IS_WIN=True
# ---- registry
check("formats match the engine", [f for f,_ in wi.COMPRESS_FORMATS]==[k for k,_ in ce.ARCHIVES] and set(ce.ARCHIVE_EXT)=={f for f,_ in wi.COMPRESS_FORMATS})
st0=wi.context_menu_state(w); check("off at first", st0=="off", st0)
wi.install_context_menu(w, lambda: None)
check("on after install", wi.context_menu_state(w)=="on", wi.context_menu_state(w))
base=wi.CLASSES+"*\\shell\\"+wi.COMPRESS_VERB
check("cascading menu for files", w.keys[base.lower()].get("SubCommands")=="" and w.keys[base.lower()]["MUIVerb"]=="Archive with Toolbox")
check("also on folders", (wi.CLASSES+"Directory\\shell\\"+wi.COMPRESS_VERB).lower() in w.keys)
cmds=[v for k,v in w.keys.items() if k.startswith(base.lower()+"\\shell\\") and k.endswith("\\command")]
check("six commands with --compress and %1", len(cmds)==6 and all("--compress" in c[""] and c[""].endswith('"%1"') for c in cmds), cmds)
check("zip + 7z + targz commands", any("--compress zip " in c[""] for c in cmds) and any("--compress 7z " in c[""] for c in cmds) and any("--compress targz " in c[""] for c in cmds))
# an older install (menu but no compress) is seen as stale -> refreshed
wi._delete_own_compress(w)
check("a v29.1 install is 'stale' (gets refreshed)", wi.context_menu_state(w)=="stale", wi.context_menu_state(w))
wi.install_context_menu(w, lambda: None); check("refresh brings it back", wi.context_menu_state(w)=="on")
wi.remove_context_menu(w, lambda: None)
check("removed completely", wi.context_menu_state(w)=="off" and not any(wi.COMPRESS_VERB.lower() in k for k in w.keys), [k for k in w.keys if wi.COMPRESS_VERB.lower() in k][:3])
# ---- argument parsing
check("compress_arg", qp.compress_arg(["m","--compress","7z","C:/x/a.txt"])[0]=="7z" and qp.compress_arg(["m","--compress","7z"])==(None,None) and qp.compress_arg(["m"])==(None,None))
# ---- group collection: three Toolbox processes (threads here) -> one list
D=Path(tempfile.mkdtemp()); (D/"folder/sub").mkdir(parents=True)
for n in ("a.txt","b.txt","folder/sub/c.txt"): (D/n).write_text(n*50)
lock=D/"t.lock"; got={}
def start(name):
    got[name]=qp.collect("zip", str(D/name), lock_file=lock, idle=0.5, max_wait=4)
ths=[threading.Thread(target=start,args=(n,)) for n in ("a.txt","b.txt","folder")]
ths[0].start(); time.sleep(0.25); ths[1].start(); ths[2].start()
for t in ths: t.join(10)
prim=[v for v in got.values() if v is not None]
check("one process collects all three", len(prim)==1 and sorted(os.path.basename(p) for p in prim[0])==["a.txt","b.txt","folder"] and sum(v is None for v in got.values())==2, got)
check("a lone item is its own group", qp.collect("zip", str(D/"a.txt"), lock_file=D/"t2.lock", idle=0.3, max_wait=3)==[str(D/"a.txt")])
# ---- destination naming
check("single file name", qp.destination([str(D/"a.txt")], "7z").name=="a.7z")
check("single folder name", qp.destination([str(D/"folder")], "targz").name=="folder.tar.gz")
check("several items -> parent folder name", qp.destination([str(D/"a.txt"),str(D/"b.txt")], "zip").name==D.name+".zip")
(D/"a.zip").write_bytes(b"x"); check("never overwrites", qp.destination([str(D/"a.txt")], "zip").name=="a (2).zip")
# ---- end to end through the real window (process started like Explorer does)
env=dict(os.environ); env["DISPLAY"]=os.environ.get("DISPLAY", ":99")
for fmt,ext in (("7z",".7z"),("targz",".tar.gz"),("zip",".zip")):
    D2=Path(tempfile.mkdtemp()); (D2/"keep").mkdir(); (D2/"keep/x.txt").write_text("hello "*100); (D2/"solo.txt").write_text("solo")
    e=dict(env); e["HOME"]=tempfile.mkdtemp()
    r=subprocess.run([sys.executable,"/home/claude/stage/toolbox/main.py","--compress",fmt,str(D2/"keep")],env=e,timeout=60,capture_output=True,text=True)
    out=D2/("keep"+ext)
    ok=out.exists()
    names=[]
    if ok:
        if fmt=="zip": names=zipfile.ZipFile(out).namelist()
        elif fmt=="targz": names=tarfile.open(out).getnames()
        else:
            import py7zr; names=py7zr.SevenZipFile(out).getnames()
    check(f"{fmt}: a folder becomes keep{ext} with its files", ok and any(n.endswith("x.txt") for n in names) and r.returncode==0, (r.returncode, r.stderr[-300:], names))
print("FAILED:",bad if bad else "none"); print("ALL OK" if not bad else "")
