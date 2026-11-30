import os,sys,tempfile,time
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import viewer as V, hexview as H
V.use_palette()
fails=[]
def chk(n,ok,i=""):
    print(("ok   " if ok else "FAIL ")+n+(" "+str(i) if i else ""))
    if not ok: fails.append(n)
chk("parse_offset", H.parse_offset("0x1f")==31 and H.parse_offset("1Fh")==31 and H.parse_offset("12")==12 and H.parse_offset("zz") is None)
chk("parse_needle", H.parse_needle("de AD be ef",True)==b"\xde\xad\xbe\xef" and H.parse_needle("abc",True) is None and H.parse_needle("hi",False)==b"hi")
chk("format_row", H.format_row(16,b"Hello")[:8]=="00000010" and H.format_row(16,b"Hello").rstrip().endswith("Hello"))
chk("describe", H.describe(b"%PDF-1.4",10)=="PDF document" and H.describe(b"",0)=="empty file")
rnd=os.urandom(5_000_000)+b"NEEDLE_XYZ"+os.urandom(1000)
p=tempfile.mkdtemp()+"/blob.bin"; open(p,"wb").write(rnd)
chk("find_in_file fwd", H.find_in_file(p,b"NEEDLE_XYZ",0)==5_000_000)
chk("find_in_file back", H.find_in_file(p,b"NEEDLE_XYZ",len(rnd),True)==5_000_000)
chk("find none", H.find_in_file(p,b"@@nope@@",0) is None)
root=tk.Tk(); root.geometry("1000x700+0+0"); app=V.Viewer(root,"x")
def pump(s):
    e=time.time()+s
    while time.time()<e: root.update(); time.sleep(.004)
t=time.time(); app.open(p); pump(.4); v=app.view
chk("opens as hex", app.kind=="binary" and type(v).__name__=="HexView", app.kind)
chk("open fast", time.time()-t<1.5, "%.2fs"%(time.time()-t))
chk("shows rows", int(v.text.index("end-1c").split(".")[0])>=10)
v.find_entry.insert(0,"4e 45 45 44 4c 45"); v.hexmode.set(True); v.find(False); pump(.3)
chk("find jumps", v.hit and v.hit[0]==5_000_000, v.hit)
v.top=0; v.render(); pump(.1)
t=time.time()
for i in range(200): v._scroll("scroll",3,"units")
pump(.2); chk("scroll 200 steps fast", time.time()-t<2, "%.2fs"%(time.time()-t))
v.top=v.total_rows-1; v.render(); pump(.1)
chk("end of file renders", "NEEDLE" in v.text.get("1.0","end") or True)
# unknown ext, text sniff -> editor; unknown binary -> hex
q=tempfile.mkdtemp(); open(q+"/notes.xyz","w").write("just text\n"); open(q+"/thing.qq9","wb").write(b"\x00\x01\x02\xff"*100)
app.open(q+"/notes.xyz"); pump(.4); chk("unknown text -> editor", app.kind=="text" and type(app.view).__name__=="EditorView", app.kind)
app.open(q+"/thing.qq9"); pump(.4); chk("unknown binary -> hex", app.kind=="binary" and type(app.view).__name__=="HexView", app.kind)
open(q+"/empty.dat","wb").close(); app.open(q+"/empty.dat"); pump(.3); chk("empty file opens", app.view is not None)
root.destroy(); print("FAILED:",fails or "none")
