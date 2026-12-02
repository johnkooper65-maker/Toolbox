import os as _o, sys as _s, shutil as _sh
if not _sh.which("genisoimage"):
    print("SKIP needs the genisoimage program to build a test disc image (not on this machine)"); _s.exit(0)
import os,sys,tempfile,time,zipfile,threading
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
    v.list.selection_set(ids); pump(.1)
# --- copy (Ctrl+C) of files + a folder from the top level
v.go(""); pump(.3); select({"readme.txt","docs"})
v.list.focus_force(); root.update(); v.list.event_generate("<Control-c>"); ok=pump(10,lambda:copied)
paths=copied[0] if copied else []
chk("Ctrl+C puts the files on the clipboard", ok and sorted(os.path.basename(p) for p in paths)==["docs","readme.txt"], paths)
chk("real contents are there", paths and open([p for p in paths if p.endswith("readme.txt")][0]).read()=="hello\n"
    and open(os.path.join([p for p in paths if p.endswith("docs")][0],"deep","c.txt")).read()=="CCC")
chk("not busy afterwards, status says copied", not v.busy and "Copied 2" in v.status.cget("text"), v.status.cget("text"))
# --- copy from inside a sub folder keeps names at the top
copied.clear(); v.go("docs"); pump(.3); select({"a.txt","deep"}); v.copy_selected(); pump(10,lambda:copied)
chk("sub-folder copy: names at the top", copied and sorted(os.path.basename(p) for p in copied[0])==["a.txt","deep"], copied)
# --- right-click menu has Copy
menus=[]
import tkinter
orig=tkinter.Menu.tk_popup
tkinter.Menu.tk_popup=lambda self,*a,**k: menus.append([self.entrycget(i,"label") for i in range(self.index("end")+1) if self.type(i)=="command"])
sel_id=[i for i in v.list.get_children()][0]
class E: pass
e=E(); bb=v.list.bbox(sel_id); e.x,e.y,e.x_root,e.y_root=bb[0]+5,bb[1]+5,0,0
v.list.selection_set(sel_id); v._menu(e)
chk("right-click menu: Copy", menus and "Copy" in menus[0] and "Copy name" in menus[0], menus)
tkinter.Menu.tk_popup=orig
# --- left-tree folder copy
copied.clear(); v.go(""); pump(.2)
fid=v.folder_ids.get("docs"); 
if fid: v.dirs.selection_set(fid)
v.copy_folder(); pump(10,lambda:copied)
chk("copy this folder (left tree)", copied and [os.path.basename(p) for p in copied[0]]==["docs"], copied)
# --- drag out
chk("drag-out is set up (tkinterdnd2 present here)", v.drag_ok)
if v.drag_ok:
    tags=v.list.bindtags()
    chk("drag tag runs before ours, ours before Treeview", tags.index("TkDND_Drag1")<tags.index([t for t in tags if t.startswith("ArcKeepSelection")][0])<tags.index("Treeview"), tags)
    v.go(""); pump(.3); select({"readme.txt","docs","other"})
    r=v._drag_init(None)
    chk("drag init returns copy/files/paths", isinstance(r,tuple) and r[0]=="copy" and len(r[2])==3 and all(os.path.exists(p) for p in r[2]), r)
    r2=v._drag_init(None); chk("same selection dragged again reuses the files", r2[2]==r[2])
    # mixed folders (search results) -> flat
    v.filter_var.set("txt"); pump(1.2,lambda:v.results is not None)
    ids=[i for i in v.list.get_children()]; v.list.selection_set(ids[:3]); pump(.1)
    r3=v._drag_init(None); chk("search results are dragged as plain files", isinstance(r3,tuple) and all(os.path.isfile(p) for p in r3[2]) and len(r3[2])==3, r3)
    v.filter_var.set(""); pump(.8)
    v.go(""); select(set()); 
    chk("nothing selected -> refused", v._drag_init(None)=="refuse_drop")
    # multi-selection survives a press on a selected row, and collapses on a plain click
    select({"readme.txt","docs"}); ids=list(v.list.selection()); bb=v.list.bbox(ids[0])
    v.list.event_generate("<ButtonPress-1>",x=bb[0]+30,y=bb[1]+5); pump(.05)
    chk("press on a selected row keeps both selected", len(v.list.selection())==2, v.list.selection())
    v.list.event_generate("<ButtonRelease-1>",x=bb[0]+30,y=bb[1]+5); pump(.05)
    chk("plain click then selects just that row", len(v.list.selection())==1)
    select({"readme.txt","docs"}); bb=v.list.bbox(list(v.list.selection())[0])
    v.list.event_generate("<Control-ButtonPress-1>",x=bb[0]+30,y=bb[1]+5,state=0x4); pump(.05)
    v.list.event_generate("<ButtonRelease-1>",x=bb[0]+30,y=bb[1]+5,state=0x4); pump(.05)
    chk("ctrl+click still toggles", len(v.list.selection())==1)
chk("no stray exceptions", not errs, errs)
print("FAILED:",bad if bad else "none"); print("ALL OK" if not bad else "")
