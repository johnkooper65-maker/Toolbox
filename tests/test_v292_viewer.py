import os,sys,tempfile,time,shutil
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import viewer as V
bad=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ")+n+(" "+str(x) if x and not c else ""))
    if not c: bad.append(n)
from PIL import Image
D=tempfile.mkdtemp()+"/"
for i in range(60): Image.new("RGB",(300,200),(i*4%255,90,160)).save(D+"p%02d.png"%i)
Image.new("RGB",(300,200),(9,9,9)).save(D+"single.bmp")
D2=tempfile.mkdtemp()+"/"; Image.new("RGB",(300,200),(9,200,9)).save(D2+"only.png")
root=tk.Tk(); root.geometry("960x640+0+0")
errs=[]; root.report_callback_exception=lambda *a: errs.append(a[1])
app=V.Viewer(root,D+"p00.png")
def pump(s,cond=None):
    e=time.time()+s
    while time.time()<e:
        root.update(); time.sleep(.006)
        if cond and cond(): return True
    return bool(cond and cond())
root.update(); app.open(D+"p00.png"); pump(1.0,lambda:app.img is not None)
launched=[]; V.spawn_tool=lambda t,p: launched.append((t,p))
# --- Paint button
app.on_motion(type("E",(),{"x":400,"y":300})()); pump(.1)
c=app.nav_centers()
check("Paint button next to the gallery button (bottom right)", set(c)=={"L","R","G","P","T"} and c["P"][1]==c["G"][1] and c["P"][0]<c["G"][0], c)
check("hit-test finds Paint", app.nav_at(*c["P"])=="P")
app.open_in_paint(); check("opens this picture in Paint", launched==[("Paint",app.path)], launched)
launched.clear(); app.press_button("P"); check("press_button P does it too", len(launched)==1)
# real click through the mouse handlers
launched.clear()
ev=lambda x,y: type("E",(),{"x":x,"y":y,"state":0})()
app.on_press(ev(*c["P"])); app.on_release(ev(*c["P"])); check("click on the logo opens Paint", len(launched)==1, launched)
img=V.nav_icon("P"); check("logo icon renders with colour (not a blank circle)", img.size==(56,56) and len({img.getpixel((x,y)) for x in range(10,46,3) for y in range(10,46,3)})>4)
# single picture: only Paint
app.open(D2+"only.png"); pump(1.0,lambda:app.img is not None and app.path.endswith("only.png"))
c1=app.nav_centers(); check("a single picture still gets the Paint button (no arrows)", set(c1)=={"P","T"}, c1)
app.nav_on=True; app.draw_nav(); check("drawn", len(app.canvas.find_withtag("nav"))==2)
# --- gallery scrolling
app.open(D+"p00.png"); pump(1.0,lambda:app.img is not None and app.path.endswith("p00.png"))
app.open_gallery(); pump(.4)
check("gallery open with 60 pictures", app.gallery and len(app.pic_paths())==61, len(app.pic_paths()))
w,h,cols,rows=app.gallery_geometry(61); total=rows*V.CELL_H; view_h=h-V.GALLERY_TOP
check("list is taller than the window (so it must scroll)", total>view_h, (total,view_h))
s0=app.g_scroll
class W: pass
e=W(); e.delta=-120; e.x=e.y=200
root.event_generate("<MouseWheel>", delta=-120, x=200, y=200) if False else None
app.on_wheel(e); pump(.1); check("wheel down scrolls", app.g_scroll>s0, (s0,app.g_scroll))
s1=app.g_scroll; e.delta=120; app.on_wheel(e); pump(.1); check("wheel up scrolls back", app.g_scroll<s1)
# the real event, delivered to the window (Windows sends the wheel to the focused window)
s2=app.g_scroll; root.focus_force(); root.update()
root.event_generate("<MouseWheel>", delta=-120); pump(.1); check("wheel event on the window itself scrolls", app.g_scroll>s2, (s2,app.g_scroll))
s3=app.g_scroll; app.canvas.event_generate("<Button-5>"); pump(.1); check("Linux wheel button too", app.g_scroll>s3)
e.delta=-30; sA=app.g_scroll; app.on_wheel(e); check("small touchpad steps scroll a little", 0<app.g_scroll-sA<V.CELL_H*0.3, app.g_scroll-sA)
for _ in range(80): app.gallery_scroll_by(5000)
check("cannot scroll past the end", app.g_scroll==total-view_h or app.g_scroll==max(0,total-view_h), (app.g_scroll,total-view_h))
app.gallery_scroll_by(-10**7); check("nor above the top", app.g_scroll==0)
# scroll thumb
bar=app.gallery_bar(w,h,rows); check("scroll thumb exists at the right edge", bar and bar[0]>=w-14 and bar[2]<=w, bar)
app.draw_gallery(); check("thumb is drawn", len(app.canvas.find_withtag("g"))>10)
app.on_press(ev(w-6, V.GALLERY_TOP+300)); pump(.1)
mid=app.g_scroll; check("clicking the bar jumps there", 0<mid<total-view_h, mid)
app.on_drag(ev(w-6, h-6)); pump(.1); check("dragging the thumb to the bottom reaches the end", app.g_scroll>=total-view_h-2, (app.g_scroll,total-view_h))
app.on_release(ev(w-6,h-6)); check("bar press did not open a picture", app.gallery)
# keys
app.gallery_ends(False); app.gallery_page(1); pump(.1); check("PageDown scrolls a page", app.g_scroll>=view_h-V.CELL_H-1 and app.g_sel>0, (app.g_scroll,app.g_sel))
app.gallery_ends(True); pump(.1); check("End goes to the last picture", app.g_sel==60 and app.g_scroll>0)
app.gallery_ends(False); pump(.1); check("Home goes to the first", app.g_sel==0 and app.g_scroll==0)
app.gallery_move(0,1); check("Down moves a row", app.g_sel==cols, app.g_sel)
# Escape still works
app.escape(); pump(.2); check("Escape leaves the gallery", not app.gallery)
check("no stray exceptions", not errs, errs)
print("FAILED:",bad if bad else "none"); print("ALL OK" if not bad else "")
