import os, sys, tempfile, time, types
os.environ["HOME"]=tempfile.mkdtemp(); sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
root=tk.Tk(); H={}
_o=tk.Misc.bind_all
def _ba(self,seq,func=None,add=None):
    if getattr(func,"__name__","")=="handler": H["h"]=func
    return _o(self,seq,func,add)
tk.Misc.bind_all=_ba
from toolbox_app import system as _s; _s.set_setting("adult_content", True)
from toolbox_app.launcher import Launcher
app=Launcher(root); root.geometry("760x420")
def pump(s=.3):
    e=time.time()+s
    while time.time()<e: root.update(); time.sleep(.004)
pump(.8)
g=app.grid_widget; c=g.canvas
bad=[]
def chk(n,x,info=""):
    print(("ok   " if x else "FAIL ")+n+(" "+str(info) if info and not x else "")); 
    if not x: bad.append(n)
chk("menu scrolls here (scrollbar visible)", g.vsb.winfo_ismapped())
def ev(d): return types.SimpleNamespace(x_root=c.winfo_rootx()+30,y_root=c.winfo_rooty()+80,delta=d,num=0)
moves=[]
orig=c.yview_moveto
c.yview_moveto=lambda f,*a: (moves.append(f), orig(f,*a))[1]
y0=c.canvasy(0)
# a mouse click: one notch
H["h"](ev(-120)); pump(.15); y1=c.canvasy(0)
chk("one mouse click scrolls about a fifth of the view", 0.1*c.winfo_height() < y1-y0 <= 0.35*c.winfo_height(), (y1-y0, c.winfo_height()))
c.yview_moveto(0); pump(.1); moves.clear()
# a touchpad swipe: 120 events of -8 each (= one full 'page-ish' of 960 units = 8 notches) arriving 2 ms apart
t0=time.perf_counter()
for i in range(120):
    H["h"](ev(-8)); pump(.002)
pump(.2)
moved=c.canvasy(0)
chk("touchpad swipe moves in proportion (8 clicks' worth), not 120 steps", 0.5*8*max(80,c.winfo_height()//5) < moved <= 1.2*8*max(80,c.winfo_height()//5) or moved>=c.bbox("all")[3]-c.winfo_height()-2, moved)
chk("redraws are batched (far fewer scrolls than events)", len(moves) < 60, len(moves))
# small movement is not lost or amplified: 20 events of -3 = 60 units = half a click
c.yview_moveto(0); pump(.1); 
for i in range(20): H["h"](ev(-3)); pump(.002)
pump(.15)
half=c.canvasy(0)
chk("tiny movements add up smoothly (half a click = half the distance)", 0.3*max(80,c.winfo_height()//5) < half < 0.8*max(80,c.winfo_height()//5), half)
# at the bottom: a long swipe does nothing more, no jitter (no scroll calls once there)
c.yview_moveto(1.0); pump(.2); bottom=c.canvasy(0); moves.clear()
for i in range(60): H["h"](ev(-30)); pump(.002)
pump(.2)
chk("swiping past the bottom: stays put", abs(c.canvasy(0)-bottom)<1, (c.canvasy(0),bottom))
chk("...and does not even try to move", not moves, moves[:3])
# at the top
c.yview_moveto(0); pump(.2); moves.clear()
for i in range(60): H["h"](ev(30)); pump(.002)
pump(.2)
chk("swiping past the top: stays at 0, no scroll calls", c.canvasy(0)==0 and not moves)
# direction change in the middle
c.yview_moveto(0.3); pump(.2); a=c.canvasy(0)
for i in range(10): H["h"](ev(-20)); pump(.002)
for i in range(10): H["h"](ev(20)); pump(.002)
pump(.2)
chk("down then up by the same amount returns", abs(c.canvasy(0)-a)<3, (a,c.canvasy(0)))
# a settings-style ScrollFrame also behaves
app.open_settings(); pump(.8)
sw=app._settings
print("done")
print("FAILED:",bad or "none")
