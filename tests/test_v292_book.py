import os, sys, tempfile, time
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.tools.bookreader import BookReaderTool
from toolbox_app import book_engine as be
import toolbox_app.tools.bookreader as br
from PIL import Image
bad=[]
def check(n,c):
    print("ok  " if c else "FAIL", n)
    if not c: bad.append(n)
root=tk.Tk(); root.geometry("1100x760+0+0")
def pump(s):
    e=time.time()+s
    while time.time()<e: root.update(); time.sleep(.005)
t=BookReaderTool(root, lambda: None); t.pack(fill="both", expand=True); pump(.5)
t.open_book("/home/claude/t/vfix/long.epub"); pump(3)
check("open", t.book is not None and t.double)

# --- crease: the two spine strips are mirror images and the centre line is soft
sl=be.spine_shade(300,400,"left",.34); sr=be.spine_shade(300,400,"right",.34)
al=list(sl.getchannel("A").crop((0,0,sl.width,1)).getdata()); ar=list(sr.getchannel("A").crop((0,0,sr.width,1)).getdata())
check("spine strips mirror", al==ar[::-1] and ar[0]==max(ar) and ar[-1]<=2)
check("crease is soft (5px)", be._crease(400).width==5)

# --- one turn: items appear, then vanish, and the landed spread is the cached composite
sizes=[]
t.turn(1); pump(.12)
check("flip items while turning", t.anim is not None and len(t.canvas.find_withtag("flip"))==2)
check("leaf is visible", t.canvas.itemcget(t.anim["leaf"],"state")=="normal")
pump(.6)
check("landed, no leftovers", t.anim is None and not t.canvas.find_withtag("flip") and t.spread_i==1)
# --- a burst of turns all land, in order, with no stopping in between
i0=t.spread_i
t.turn(1); pump(.05); t.turn(1); pump(.05); t.turn(1); pump(.05)
check("queued turns remembered", t.queued==i0+3)
t0=time.time()
while (t.anim is not None or t.queued is not None) and time.time()-t0<3: pump(.02)
check("burst lands on +3", t.spread_i==i0+3 and t.anim is None and t.queued is None)
check("burst shorter than 3 slow turns", time.time()-t0 < 0.28*3)
t.turn(-1); t.turn(-1); pump(1.0)
check("back twice", t.spread_i==i0+1)
# cancel a queued turn by turning the other way
t.turn(1); pump(.03); t.turn(1); t.turn(-1); pump(.9)
check("opposite turn cancels the queued one", t.spread_i==i0+2 and t.queued is None)
# queue is capped
t.goto_page(0); pump(.6)
t.turn(1)
for _ in range(10): t.turn(1)
pump(.01); check("queue capped", t.queued is not None and t.queued-t.spread_i<=br.MAX_QUEUED)
t0=time.time()
while (t.anim is not None or t.queued is not None) and time.time()-t0<4: pump(.02)
check("capped burst lands", t.anim is None and t.spread_i==1+br.MAX_QUEUED)
# --- jumping (slider / contents) during a turn stops it cleanly
t.goto_page(10); pump(.5)
t.turn(1); pump(.05); t.goto_page(90); pump(.5)
check("jump during turn", 90 in t.spread_list[t.spread_i] and t.anim is None and t.queued is None and not t.canvas.find_withtag("flip"))
# --- theme / resize / font during a turn must not leave anything behind
t.turn(1); pump(.05); t.cycle_theme(); pump(.4)
check("theme during turn", t.anim is None and not t.canvas.find_withtag("flip"))
t.turn(1); pump(.05); root.geometry("1000x700+0+0"); pump(.8)
check("resize during turn", t.anim is None and not t.canvas.find_withtag("flip") and t.photo is not None)
root.geometry("1100x760+0+0"); pump(.6)
# --- wheel burst
ev=type("E",(),dict(x=300,y=100,delta=-120,state=0))
base=t.spread_i
for _ in range(3):
    t._wheel_at=0; t.on_wheel(ev); pump(.05)
t0=time.time()
while (t.anim is not None or t.queued is not None) and time.time()-t0<3: pump(.02)
check("wheel burst turns 3", t.spread_i==base+3)

# --- real frame pacing: record the gaps between frames of a normal turn
gaps=[]; orig=t._turn_frame; last=[None]
def spy():
    n=time.perf_counter()
    if last[0] is not None: gaps.append((n-last[0])*1000)
    last[0]=n; orig()
t._turn_frame=spy
t.turn(1)
while t.anim is not None: pump(.002)
t._turn_frame=orig
check(f"smooth: {len(gaps)} frames, worst gap {max(gaps):.0f} ms", len(gaps)>=8 and max(gaps)<45)

# --- a slow computer: every frame costs 70 ms. The turn still ends on time and the quality drops.
real=be.FlipAnimator.frame; fas=[]
def slow(self,tt):
    fas.append(self); time.sleep(.07); return real(self,tt)
be.FlipAnimator.frame=slow
t0=time.time(); t.turn(1)
while t.anim is not None and time.time()-t0<3: pump(.002)
el=time.time()-t0
be.FlipAnimator.frame=real
check(f"slow machine: turn ended in {el*1000:.0f} ms", t.anim is None and el<.7)
check("slow machine: detail dropped", fas and fas[-1].quality>=1)
# --- the spread cache: going back to a spread just seen is a cache hit
t.turn(-1); pump(.7)
n=len(t._spread_cache); k=list(t._spread_cache.keys())
check("cache bounded", n<=4)
# --- prefetch fills neighbours when idle
t.goto_page(40); pump(.6); pump(.8)
idx={k[0] for k in t._spread_cache}
check("neighbours prefetched", t.spread_i+1 in idx and t.spread_i-1 in idx)
# --- flip_frame wrapper still gives a full picture and both directions work
L=t.book.render_page(10,400,"paper"); R=t.book.render_page(11,400,"paper")
for fwd in (True,False):
    for tt in (0,.2,.5,.8,1):
        im=be.flip_frame((900,600),L,R,R,L,tt,fwd,"paper")
        assert im.size==(900,600)
check("flip_frame wrapper", True)
fa=be.FlipAnimator((900,600),L,R,R,L,True,"paper")
for q in (0,1,2):
    fa.quality=q
    for tt in (0,.01,.25,.5,.75,.99,1):
        leaf,sh=fa.frame(tt)
        assert leaf is None or leaf[0].mode=="RGBA"
check("all quality levels give pictures", True)
fa.quality=0; fa.tune(80); fa.tune(80); check("tune lowers quality after two slow frames", fa.quality==1)
fa.tune(5); fa.tune(80); check("one slow frame alone does not", fa.quality==1)
print("ALL OK" if not bad else f"FAILED {bad}")
root.destroy()
