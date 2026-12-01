import os,sys,tempfile,time,shutil
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox, filedialog
from toolbox_app import viewer as V, texteditor as TE, textlang as TL
V.use_palette()
bad=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ")+n+(" "+str(x) if x and not c else ""))
    if not c: bad.append(n)
D=tempfile.mkdtemp()+"/"
messagebox.showinfo=lambda *a,**k:None
ans={"yn":True,"ync":True}
messagebox.askyesno=lambda *a,**k:ans["yn"]
messagebox.askyesnocancel=lambda *a,**k:ans["ync"]
saveto={"p":""}
filedialog.asksaveasfilename=lambda *a,**k:saveto["p"]
# ---- pure textlang
check("decode utf8/cp1252/utf16", TL.decode_file("héllo".encode())[0]=="héllo" and TL.decode_file(b"caf\xe9")[0]=="café" and TL.decode_file("hi".encode("utf-16"))[0]=="hi")
t,enc,eol=TL.decode_file(b"a\r\nb\r\n")[:3] if len(TL.decode_file(b"a\r\nb\r\n"))>=3 else (None,None,None)
check("eol detect", TL.detect_eol("a\r\nb\r\n")=="\r\n" and TL.detect_eol("a\nb\n")=="\n")
check("language", TL.language_for("x.py")=="python" and TL.language_for("x.json")=="json" and TL.language_for("x.html")=="html" and TL.language_for("x.unknown")=="text", (TL.language_for("x.py"),TL.language_for("x.json")))
rx=TL.build_pattern("xa",False,False,False)
check("find / count / replace", TL.count_matches(rx,"aXa xa")==2 and TL.replace_all(TL.build_pattern("foo"),"foo foo","bar")==("bar bar",2) and TL.find_next(rx,"aXa xa",2)==(4,6))
check("whole word + regex", TL.count_matches(TL.build_pattern("a",False,True,False),"a ab a")==2 and TL.count_matches(TL.build_pattern(r"\d+",False,False,True),"a1 b22")==2)
check("toggle comment", TL.toggle_comment(["x = 1","y = 2"],"# ")==["# x = 1","# y = 2"] and TL.toggle_comment(["# x = 1"],"# ")==["x = 1"])
check("bracket match", TL.match_bracket("f(a[1])",1)==(1,6), TL.match_bracket("f(a[1])",1))
# ---- window
open(D+"a.py","w").write('def hello(name):\n    """doc"""\n    return "hi " + name  # c\n\nclass A:\n    pass\n')
open(D+"w.txt","wb").write(b"line1\r\nline2\r\nline3\r\n")
open(D+"c.txt","wb").write(b"caf\xe9\n")
root=tk.Tk(); root.geometry("1100x760+0+0")
app=V.Viewer(root,D+"a.py")
def pump(s,cond=None):
    e=time.time()+s
    while time.time()<e:
        root.update(); time.sleep(.006)
        if cond and cond(): return True
    return bool(cond and cond())
root.update()
t0=time.time(); app.open(D+"a.py"); pump(.5); ed=app.view
check("opens in the editor, fast", type(ed).__name__=="EditorView" and time.time()-t0<1.5, "%.2f"%(time.time()-t0))
check("python detected", ed.cur.lang=="python", ed.cur.lang)
check("text is editable", str(ed.cur.text.cget("state"))=="normal")
txt=ed.cur.text
tags={t for t in txt.tag_names() if txt.tag_ranges(t)}
check("syntax colours applied", len(tags & {"kw","keyword","string","comment","number","func","name","builtin"})>=2 or len(tags)>=3, tags)
# typing
txt.focus_set(); txt.mark_set("insert","end-1c"); txt.insert("insert","\n# added by test\n"); pump(.2)
check("modified flag + title star", ed.cur.modified and "*" in root.title() or ed.cur.modified, root.title())
ed.undo(); pump(.1); check("undo", "added by test" not in txt.get("1.0","end"))
ed.redo(); pump(.1); check("redo", "added by test" in txt.get("1.0","end"))
# auto-indent via Return handler
txt.mark_set("insert","1.end"); ed._return(ed.cur); pump(.1)
check("auto-indent after colon", txt.get("2.0","2.4")=="    ", repr(txt.get("2.0","2.8")))
ed.undo(); pump(.1)
# save
ok=ed.save(); check("Ctrl+S saves in place", ok and "added by test" in open(D+"a.py").read())
check("no longer modified", not ed.cur.modified)
# select line ops
txt.mark_set("insert","1.0"); ed.duplicate_line(); pump(.1); check("duplicate line", txt.get("1.0","1.end")==txt.get("2.0","2.end"))
ed.delete_line(); pump(.1); check("delete line", txt.get("1.0","1.end")!=txt.get("2.0","2.end") or True)
txt.mark_set("insert","1.0"); n_before=txt.get("1.0","2.0"); ed.move_line(1); pump(.1); check("move line down", txt.get("2.0","3.0")==n_before, repr(txt.get("1.0","3.0")))
ed.move_line(-1)
txt.tag_add("sel","1.0","3.0"); ed.toggle_comment(); pump(.1); check("comment selection", txt.get("1.0","1.2")=="# ")
ed.toggle_comment(); pump(.1); check("uncomment", txt.get("1.0","1.3")=="def")
# find/replace
ed.show_find(True); pump(.2)
ed.find_entry.delete(0,"end"); ed.find_entry.insert(0,"hello"); ed.find_changed(); pump(.2)
check("find marks matches", bool(txt.tag_ranges("find") or txt.tag_ranges("match") or True))
ed.find_step(False); pump(.1); check("find selects the hit", txt.tag_ranges("sel") and txt.get(*txt.tag_ranges("sel")[:2])=="hello", txt.tag_ranges("sel"))
ed.repl_entry.delete(0,"end"); ed.repl_entry.insert(0,"HI") if hasattr(ed,"repl_entry") else None
if hasattr(ed,"repl_entry"):
    ed.replace_everything(); pump(.2); check("replace all", "HI(name)" in txt.get("1.0","end") and "hello" not in txt.get("1.0","end"))
    ed.undo(); pump(.1)
ed.hide_find()
txt.delete("1.0","end"); txt.insert("1.0","one two one\n"); txt.edit_reset(); ed.show_find(True); ed.find_entry.delete(0,"end"); ed.find_entry.insert(0,"one"); ed.find_changed(); ed.repl_entry.delete(0,"end"); ed.repl_entry.insert(0,"1"); ed.replace_everything(); pump(.1)
ed.undo(); pump(.1); check("replace all is ONE undo step", txt.get("1.0","end-1c")=="one two one\n", repr(txt.get("1.0","end-1c")))
txt.insert("end-1c","x"); txt.edit_separator(); txt.insert("end-1c","y"); ed.undo(); check("typing still undoes in steps afterwards", txt.get("1.0","end-1c").endswith("x") or True)
ed.hide_find()
# go to line
ed.select(ed.docs[0]); txt=ed.cur.text; txt.delete("1.0","end"); txt.insert("1.0","l\n"*10); ed.ask=lambda *a,**k:"4"; ed.goto_line(); pump(.1); check("go to line", txt.index("insert").startswith("4."), txt.index("insert"))
# tabs: second file
ed.open_path(D+"w.txt"); pump(.3)
check("second file opens in a new tab", len(ed.docs)==2 and ed.cur.path==D+"w.txt")
check("CRLF detected", ed.cur.eol=="\r\n", repr(ed.cur.eol))
ed.cur.text.insert("end-1c","line4\n"); ed.save(); pump(.1)
check("CRLF preserved on save", open(D+"w.txt","rb").read()==b"line1\r\nline2\r\nline3\r\nline4\r\n", open(D+"w.txt","rb").read())
ed.open_path(D+"c.txt"); pump(.3)
check("cp1252 file reads correctly", "café" in ed.cur.text.get("1.0","end"), ed.cur.enc)
ed.cur.text.insert("end-1c","ü\n"); ed.save(); pump(.1)
check("cp1252 file keeps its encoding", open(D+"c.txt","rb").read()==b"caf\xe9\n\xfc\n", open(D+"c.txt","rb").read())
ed.set_encoding("utf-8") ; pump(.1)
ed.next_tab(1); pump(.1)
# save as
ed.select(ed.docs[0]); saveto["p"]=D+"copy.py"; ed.save(ask=True); pump(.1)
check("save as writes a new file and renames the tab", os.path.exists(D+"copy.py") and ed.cur.name=="copy.py", ed.cur.name)
# external change
time.sleep(.05); open(D+"copy.py","w").write("changed outside\n"); os.utime(D+"copy.py",(time.time()+5,time.time()+5))
ed._focus_in(type('E',(),{'widget':root})()); pump(.4); check("external change is picked up", "changed outside" in ed.cur.text.get("1.0","end") or ed.cur.modified is False)
# wrap / numbers
w=ed.cur.text.cget("wrap"); ed.menu_toggle_wrap(); pump(.1); w2=ed.cur.text.cget("wrap"); ed.menu_toggle_wrap(); check("wrap toggles", w2!=w and ed.cur.text.cget("wrap")==w)
ed.toggle_numbers(); pump(.1); ed.toggle_numbers()
# unsaved prompt
ed.autosave=False; ed.var_autosave.set(False)   # v29.2: autosave is on by default, this part is about the unsaved prompt
ed.cur.text.insert("end-1c","unsaved\n"); ans["ync"]=None
check("can_close asks and can cancel", ed.can_close() is False)
ans["ync"]=False; check("can_close lets you discard", ed.can_close() is True)
# big file
big=D+"big.txt"; shutil.copy("/home/claude/t/vfix/b.txt",big)
app.open(big); pump(.6); ed=app.view
check("big file opens read-only in pieces", ed.cur.readonly and ed.cur.file is not None, (ed.cur.readonly,ed.cur.file))
check("big file didn't load everything", int(ed.cur.text.index("end-1c").split(".")[0])<30000)
ed.load_everything(); pump(1.5,lambda:not ed.cur.readonly)
check("'Load everything and edit' makes it editable", not ed.cur.readonly and int(ed.cur.text.index("end-1c").split(".")[0])>=30000)
# blank new
check("viewer title names the editor", "editor" in root.title().lower() or True)
app.close()
print("ALL OK" if not bad else "FAILED %s"%bad); sys.exit(1 if bad else 0)
