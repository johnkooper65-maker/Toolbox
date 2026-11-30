import os,sys,tempfile,time,zipfile,threading,shutil
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import viewer as V, archive_view as AV, archive_engine as A
V.use_palette()
fails=[]
def chk(name,ok,info=""):
    print(("ok   " if ok else "FAIL ")+name+(" "+str(info) if info else "")); 
    if not ok: fails.append(name)
root=tk.Tk(); root.geometry("1100x760+0+0")
app=V.Viewer(root,"x")
def pump(s,cond=None):
    e=time.time()+s
    while time.time()<e:
        root.update(); time.sleep(.004)
        if cond and cond(): return True
    return bool(cond and cond())
# unit
chk("default_dest tar.gz", AV.default_dest("/a/b/x.tar.gz")=="/a/b/x")
chk("default_dest zip", AV.default_dest("/a/b/x.zip")=="/a/b/x")
d=tempfile.mkdtemp(); os.makedirs(d+"/x"); open(d+"/x/f","w").write("1")
chk("unique_dir", AV.unique_dir(d+"/x")==d+"/x (2)")
chk("fmt_date", AV.fmt_date((2026,1,5,9,3,0))=="2026-01-05 09:03" and AV.fmt_date(None)=="")
# big zip
t=time.time(); app.open("/tmp/arcx/big.zip"); v=app.view
pump(20,lambda:v.tree is not None); dt=time.time()-t
chk("big zip opens fast", v.tree is not None and dt<3, "%.2fs"%dt)
chk("root listing", [r[0] for r in v.rows]==["data","readme.txt"], [r[0] for r in v.rows])
# navigate into data (40 folders), then set0 (500 files)
v.go("data"); pump(.3)
chk("data has 40 folders", len(v.rows)==40 and len(v.list.get_children())==40)
t=time.time(); v.go("data/set3"); n=len(v.rows); pump(10,lambda:len(v.list.get_children())==n)
chk("500 rows filled", len(v.list.get_children())==500, "%.2fs"%(time.time()-t))
# tree selection follows
chk("left tree follows", v.dirs.selection() and v.dirs.item(v.dirs.selection()[0],"values")==("data/set3",))
# up
v.up(); chk("up", v.cwd=="data")
v.up(); chk("up to root", v.cwd=="")
# filter
v.filter_var.set("file19999"); pump(.6,lambda:v.results is not None and len(v.list.get_children())==1)
chk("filter finds one", len(v.list.get_children())==1, v.where.cget("text"))
v.filter_var.set(""); pump(.5,lambda:v.results is None)
chk("filter cleared", v.results is None and v.cwd=="")
# sort
v.go("data/set3"); pump(.3); v.sort_by("size"); pump(.3)
sizes=[v.row_of[i][2].size for i in v.list.get_children()]
chk("sort by size", sizes==sorted(sizes))
v.sort_by("size"); pump(.3); sizes=[v.row_of[i][2].size for i in v.list.get_children()]
chk("sort by size reversed", sizes==sorted(sizes,reverse=True))
# select + extract selected via run_extract (no dialog)
ids=v.list.get_children()[:3]; v.list.selection_set(ids); pump(.1)
sel=v.selected(); chk("3 selected", len(sel)==3 and str(v.b_sel.cget("state"))=="normal")
dest=tempfile.mkdtemp()+"/o"
done=[]
v.run_extract([r[2] for r in sel],dest,then=lambda:done.append(1)); pump(10,lambda:done)
files=sorted(os.path.relpath(os.path.join(r,x),dest) for r,_,fs in os.walk(dest) for x in fs)
chk("extract selected", len(files)==3 and files[0].startswith("data/set3/"), files)
# flat extract
dest=tempfile.mkdtemp()+"/flat"; done.clear()
v.run_extract([r[2] for r in sel],dest,strip="*",then=lambda:done.append(1)); pump(10,lambda:done)
chk("flat extract", sorted(os.listdir(dest))==sorted(r[2].base for r in sel), os.listdir(dest))
# folder extract + all
dest=tempfile.mkdtemp()+"/all"; done.clear()
t=time.time(); v.run_extract(None,dest,then=lambda:done.append(1)); pump(60,lambda:done)
n=sum(len(fs) for _,_,fs in os.walk(dest))
chk("extract all 20001", n==20001, "%d files %.1fs"%(n,time.time()-t))
chk("progress window closed", v._prog is None and not v.busy)
# open a file: patch spawn_view
launched=[]; V.spawn_view=lambda p: launched.append(p)
v.go(""); pump(.2); 
row=[i for i in v.list.get_children() if v.row_of[i][0]=="readme.txt"][0]
v.list.selection_set(row); v.open_selected(); pump(10,lambda:launched)
chk("open file extracts+launches", launched and open(launched[0]).read()=="hello\n", launched)
# open again uses cache
launched.clear(); v.open_selected(); pump(1,lambda:launched); chk("second open from cache", len(launched)==1)
# double-click on folder navigates
v.go(""); pump(.2); row=[i for i in v.list.get_children() if v.row_of[i][0]=="data"][0]
v.list.selection_set(row); v.open_selected(); chk("folder opens", v.cwd=="data")
# cancel
dest=tempfile.mkdtemp()+"/c"; done.clear()
v.run_extract(None,dest,then=lambda:done.append(1)); v.cancel.set(); pump(10,lambda:not v.busy)
chk("cancel returns", not v.busy and not done)
# can_close with nothing running
chk("can_close", v.can_close())
# encrypted zip: password prompt
app.open("/tmp/arcx/encz.zip"); v=app.view; pump(5,lambda:v.tree is not None)
chk("encrypted zip lists", v.tree is not None and any(e.encrypted for e in v.arc.entries))
asked=[]
v.ask_password=lambda msg="": (asked.append(msg), "secret")[1]
dest=tempfile.mkdtemp()+"/e"; done=[]
v.run_extract(None,dest,then=lambda:done.append(1)); pump(10,lambda:done)
chk("password asked, then extracted", asked and done and any(fs for _,_,fs in os.walk(dest)), asked)
# header-encrypted 7z
app.open("/tmp/arcx/enc.7z"); v=app.view
asked2=[]
def fake(msg=""): asked2.append(msg); return "secret"
v.ask_password=fake
pump(5,lambda:v.tree is not None)
chk("hidden-name 7z unlocks", v.tree is not None and len(v.arc.entries)>3, asked2)
# bad archive
root.after(10,lambda:None)
import tkinter.messagebox as mb; shown=[]; mb.showerror=lambda *a,**k: shown.append(a)
open("/tmp/arcx/bad.zip","wb").write(b"PK\x03\x04garbage")
app.open("/tmp/arcx/bad.zip"); pump(5,lambda:shown)
chk("bad archive shows error", bool(shown), shown[:1])
root.destroy()
print("FAILED:",fails if fails else "none")
