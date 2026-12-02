import os as _o, sys as _s, shutil as _sh
if not _sh.which("genisoimage"):
    print("SKIP needs the genisoimage program to build a test disc image (not on this machine)"); _s.exit(0)
import os,sys,tempfile,time,zipfile,threading,shutil
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import viewer as V, archive_view as AV, archive_engine as A, fileclip
V.use_palette()
bad=[]
def chk(n,c,x=""):
    print(("ok   " if c else "FAIL ")+n+(" "+str(x) if x and not c else ""))
    if not c: bad.append(n)
D=tempfile.mkdtemp()+"/"
import subprocess as _sp
_src=D+"src"
for _n,_t in (("readme.txt","hello\n"),("docs/a.txt","AAA"),("docs/b.txt","BBB"),("docs/deep/c.txt","CCC"),("other/d.txt","DDD")):
    os.makedirs(os.path.dirname(os.path.join(_src,_n)),exist_ok=True); open(os.path.join(_src,_n),"w").write(_t)
_sp.run(["genisoimage","-quiet","-J","-R","-o",D+"t.iso",_src],check=True,capture_output=True)
root=tk.Tk(); root.geometry("1100x760+0+0")
errs=[]; root.report_callback_exception=lambda *a: errs.append(a[1])
app=V.Viewer(root,"x")
def pump(s,cond=None):
    e=time.time()+s
    while time.time()<e:
        root.update(); time.sleep(.004)
        if cond and cond(): return True
    return bool(cond and cond())
app.open(D+"t.iso"); v=app.view; pump(5,lambda:v.tree is not None)
copied=[]; fileclip.copy_files=lambda paths,hwnd=0: (copied.append(list(paths)), True)[1]
def select(names):
    ids=[i for i in v.list.get_children() if v.row_of[i][0] in names]
    v.list.selection_set(ids)
# count real extractions
calls=[]; orig=v.arc.extract
def counting(entries,dest,*a,**k):
    calls.append(dest); return orig(entries,dest,*a,**k)
v.arc.extract=counting
v.go(""); pump(.3); select({"readme.txt","docs"})
chk("nothing is unpacked the moment you select", not calls)
ok=pump(5,lambda: v._ready_for(v._key(v._sel_entries())) is not None)
chk("a moment later the selection is ready (quietly, in the background)", ok and len(calls)==1, calls)
n=len(calls)
# copy now: instant, no new unpacking, nothing busy
t0=time.perf_counter(); v.copy_selected(); dt=time.perf_counter()-t0
chk("Ctrl+C on a ready selection is instant and unpacks nothing", copied and len(calls)==n and dt<0.2 and not v.busy, (dt,len(calls),n))
chk("clipboard has the real items", sorted(os.path.basename(p) for p in copied[0])==["docs","readme.txt"])
chk("folders inside kept", open(os.path.join([p for p in copied[0] if p.endswith("docs")][0],"deep","c.txt")).read()=="CCC")
# drag init: also instant & reuses
import tkinterdnd2
t0=time.perf_counter(); r=v._drag_init(None); dt=time.perf_counter()-t0
chk("drag-out on a ready selection is instant, no new unpacking", isinstance(r,tuple) and len(calls)==n and dt<0.2, (r,dt))
chk("drag hands over the same files", sorted(os.path.basename(p) for p in r[2])==["docs","readme.txt"])
# Extract selected from the ready files
out=tempfile.mkdtemp()+"/o"
v.extract_dialog  # exists
sel=v._sel_entries(); st=v._ready_for(v._key(sel))
done=[]; v._extract_from_stage(st,out,True,lambda: done.append(1)); pump(5,lambda:done)
chk("Extract selected from ready files keeps folders", done and open(out+"/docs/deep/c.txt").read()=="CCC" and open(out+"/readme.txt").read()=="hello\n" and len(calls)==n)
out2=tempfile.mkdtemp()+"/o2"; done.clear(); v._extract_from_stage(st,out2,False,lambda: done.append(1)); pump(5,lambda:done)
chk("...and without folders", done and os.path.exists(out2+"/docs") and os.path.exists(out2+"/readme.txt"))
# a different selection cancels / replaces; unused ones are capped
for names in ({"docs"},{"readme.txt"},{"other"}):
    v.go(""); pump(.1); select(names); pump(3,lambda: v._ready_for(v._key(v._sel_entries())) is not None)
unused=[k for k,x in v._ready.items() if not x["used"]]
chk("unused ready selections are capped", len(unused)<=AV.STAGE_KEEP_UNUSED, unused)
# copy right away (before it is ready): works, waits for the background job
copied.clear(); v.go(""); pump(.1); select({"readme.txt"}); v.copy_selected()
ok=pump(8,lambda:copied)
chk("copy before it is ready still works", ok and os.path.basename(copied[0][0])=="readme.txt")
# big selection is not staged ahead of time
AV.STAGE_MAX=1
v._ready.clear(); calls.clear(); select({"docs"}); pump(1.0)
chk("over the size limit: nothing unpacked ahead of time", not calls and not v._pre)
AV.STAGE_MAX=400_000_000
# changing selection quickly: cancel and move on, never two readers at once
v.go(""); pump(.1); calls.clear(); v._ready.clear()
select({"docs"}); pump(.35); select({"other"}); ok=pump(6,lambda: v._ready_for(v._key(v._sel_entries())) is not None)
chk("selection changed mid-way: the new one is ready", ok)
# any other use of the archive stops the background job first (double-click open)
select({"readme.txt"}); pump(.3)
v.open_entry(v.arc.entries[[e.name for e in v.arc.entries].index("readme.txt")]); pump(5)
chk("opening a file works while staging", not v.busy and not errs, errs)
# closing the viewer removes scratch that nobody used and leaves used ones
used_dirs=[x["dest"] for x in v._ready.values() if x["used"]]; unused_dirs=[x["dest"] for x in v._ready.values() if not x["used"]]
v.destroy()
chk("close: unused scratch removed, used kept", all(not os.path.exists(d) for d in unused_dirs) and all(os.path.exists(d) for d in used_dirs))
chk("no errors", not errs, errs)
print("FAILED:",bad or "none")
root.destroy()
