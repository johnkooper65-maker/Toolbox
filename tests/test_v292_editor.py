import os,sys,tempfile,time
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import viewer as V, texteditor as TE
V.use_palette()
bad=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ")+n+(" "+str(x) if x and not c else ""))
    if not c: bad.append(n)
messagebox.showinfo=lambda *a,**k:None
messagebox.askyesno=lambda *a,**k:True
messagebox.askyesnocancel=lambda *a,**k:True
D=tempfile.mkdtemp()+"/"
open(D+"a.txt","w").write("one\n"); open(D+"b.txt","w").write("two\n")
root=tk.Tk(); root.geometry("1000x700+0+0")
errs=[]
root.report_callback_exception=lambda *a: errs.append(a[1])
app=V.Viewer(root,D+"a.txt")
def pump(s,cond=None):
    e=time.time()+s
    while time.time()<e:
        root.update(); time.sleep(.006)
        if cond and cond(): return True
    return bool(cond and cond())
root.update(); app.open(D+"a.txt"); pump(.4); ed=app.view
# --- the crash: no selection + Copy/Cut/Paste/index sel, then a real mainloop run
t=ed.cur.text; t.focus_force(); root.update()
for ev in ("<<Copy>>","<<Cut>>","<<Clear>>"):
    t.event_generate(ev)
try: t.index("sel.first")
except tk.TclError: pass
root.after(150, root.quit)
try: root.mainloop(); ml=True
except Exception as e: ml=False; print("mainloop raised",e)
check("no-selection Copy/Cut/Clear don't crash mainloop", ml and not errs, errs)
# --- two files -> two tabs
app.open_extra(D+"b.txt"); pump(.3)
check("second text file opens in a second tab", len(ed.docs)==2 and [d.name for d in ed.docs]==["a.txt","b.txt"], [d.name for d in ed.docs])
# --- autosave default on, saves file after a pause
check("autosave is on by default", ed.autosave and ed.var_autosave.get())
d=ed.cur; d.text.insert("end-1c","three\n"); pump(.3)
check("modified right after typing", d.modified)
ok=pump(3.0, lambda: not d.modified)
check("autosaved to disk after pausing", ok and open(D+"b.txt").read()=="two\nthree\n", open(D+"b.txt").read())
# external change: no overwrite
open(D+"b.txt","w").write("EXTERNAL\n"); os.utime(D+"b.txt",(time.time()+5,time.time()+5))
d.text.insert("end-1c","four\n"); pump(2.4)
check("never overwrites a file changed on disk", open(D+"b.txt").read()=="EXTERNAL\n" and d.modified)
# toggle off
d2=ed.docs[0]; ed.select(d2); ed.var_autosave.set(False); ed.toggle_autosave()
d2.text.insert("end-1c","x\n"); pump(2.4)
check("autosave off => stays modified", d2.modified and open(D+"a.txt").read()=="one\n")
ed.var_autosave.set(True); ed.toggle_autosave()
check("turning it on saves pending changes", pump(3.0, lambda: not d2.modified) and open(D+"a.txt").read()=="one\nx\n")
check("setting persisted", TE.EditorView._load_cfg(ed).get("autosave") is True)
# close flushes
d2.text.insert("end-1c","y\n"); ed.close_tab(d2)
check("closing a tab flushes autosave", open(D+"a.txt").read()=="one\nx\ny\n")
print("FAILED:",bad if bad else "none"); print("ALL OK" if not bad else "")
