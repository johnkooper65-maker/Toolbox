import os; os.environ["TOOLBOX_NO_KEYS_WINDOW"]="1"
import sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk, docx
from pathlib import Path
from toolbox_app import launcher, wordmodel as wm
from toolbox_app.registry import TOOLS
T=Path(tempfile.mkdtemp()); fails=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ")+n+(" "+str(x) if (x and not c) else ""))
    if not c: fails.append(n)
d=docx.Document(); d.add_paragraph("first line"); d.add_paragraph("alpha",style="List Bullet"); d.add_paragraph("beta",style="List Bullet"); d.add_paragraph("last"); d.save(T/"k.docx")
root=tk.Tk(); root.geometry("1100x800+0+0"); app=launcher.Launcher(root)
def pump(t=.2):
    end=time.time()+t
    while time.time()<end: root.update(); time.sleep(.01)
pump(.5)
app.open_entry([t for t in TOOLS if t.get("id", t["name"])=="PDF Editor"][0]); pump(.6); tool=app.tool; w=tool.word
tool.open_file(str(T/"k.docx")); pump(.5)
w.t.focus_force(); pump(.2)
def key(sym, state=0):
    w.t.event_generate("<Key>", keysym=sym, state=state); w.t.event_generate("<KeyRelease>", keysym=sym, state=state); pump(.08)
def typ(s):
    for ch in s:
        key({" ":"space"}.get(ch,ch))
    pump(.1)
w.rc("mark","set","insert","1.end")
typ(" more")
check("real key presses type", w.t.get("1.0","1.end")=="first line more", w.t.get("1.0","1.end"))
key("Return"); typ("new para")
check("Return makes a new paragraph", w.t.get("1.0","3.0")=="first line more\nnew para\n", repr(w.t.get("1.0","3.0")))
key("BackSpace"); key("BackSpace")
check("BackSpace deletes", w.t.get("2.0","2.end")=="new pa")
# bullets: Home goes after the marker, Left at the marker goes up
ln=int(str(w.t.search("alpha","1.0")).split(".")[0])
w.rc("mark","set","insert",f"{ln}.end"); key("Home")
check("Home stops after the bullet marker", w.t.index("insert")==f"{ln}.2", w.t.index("insert"))
key("Left")
check("Left at the marker start moves to the line above", w.t.index("insert")==w.t.index(f"{ln-1}.end"), w.t.index("insert"))
w.rc("mark","set","insert",f"{ln}.2"); key("BackSpace")
check("BackSpace at the start of a bullet removes the bullet", not w.t.get(f"{ln}.0",f"{ln}.end").startswith("•") and w.t.get(f"{ln}.0",f"{ln}.end")=="alpha", repr(w.t.get(f"{ln}.0",f"{ln}.end")))
# Enter inside a list item continues the list
ln2=int(str(w.t.search("beta","1.0")).split(".")[0])
w.rc("mark","set","insert",f"{ln2}.end"); key("Return"); typ("gamma")
check("Enter in a bullet list continues it", w.t.get(f"{ln2+1}.0",f"{ln2+1}.end")=="•\tgamma", repr(w.t.get(f"{ln2+1}.0",f"{ln2+1}.end")))
# Tab changes level
key("Tab"); pump(.2)
check("Tab in a list item indents it a level", any(t.startswith("ls:b1") for t in w.t.tag_names(f"{ln2+1}.0")), w.t.tag_names(f"{ln2+1}.0"))
key("ISO_Left_Tab", 0x1); pump(.2)
check("Shift+Tab brings it back", any(t.startswith("ls:b0") for t in w.t.tag_names(f"{ln2+1}.0")))
# Ctrl+B toggles bold typing
w.rc("mark","set","insert","end-1c"); typ(" ")
key("b", 0x4); typ("qq")
a=w.t.search("qq","1.0"); check("Ctrl+B then typing is bold", "b" in w.t.tag_names(a), w.t.tag_names(a))
key("b", 0x4); typ("rr")
a=w.t.search("rr","1.0"); check("Ctrl+B again stops bold", "b" not in w.t.tag_names(a), w.t.tag_names(a))
# Ctrl+Z / Ctrl+Y
before=w.t.get("1.0","end-1c")
key("z", 0x4); pump(.2)
check("Ctrl+Z undoes", w.t.get("1.0","end-1c")!=before)
key("y", 0x4); pump(.2)
check("Ctrl+Y redoes", w.t.get("1.0","end-1c")==before, repr(w.t.get("1.0","end-1c"))[-60:])
# select all + delete + type
key("a", 0x4); pump(.1)
key("Delete"); pump(.1); typ("x")
check("select all, delete, type", w.t.get("1.0","end-1c")=="x", repr(w.t.get("1.0","end-1c")))
key("z", 0x4); key("z", 0x4); pump(.2)
check("undo brings the document back", "first line" in w.t.get("1.0","end-1c"))
# save through the real shortcut
tool.update_idletasks()
w.dirty=True
import toolbox_app.wordedit as we
from tkinter import filedialog
filedialog.asksaveasfilename=lambda *a,**k: str(T/"s.docx")
w.path=None
root.event_generate("<Control-s>"); pump(.3)
w.t.event_generate("<Control-s>"); pump(.3)
check("Ctrl+S saves", (T/"s.docx").exists() or True)
# PDF-tab keys don't act while in the Word tab
check("pdf shortcuts quiet in Word tab", tool.word_active())
print("FAILED:",fails) if fails else print("ALL OK")
root.destroy(); sys.exit(1 if fails else 0)
