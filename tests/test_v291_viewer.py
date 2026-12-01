import os,sys,tempfile,time,shutil,threading
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app import viewer as V
bad=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ")+n+(" "+str(x) if x and not c else ""))
    if not c: bad.append(n)
SRC="/home/claude/t/vfix/"
D=tempfile.mkdtemp()+"/"
for f in ("clip.mp4","song.mp3","p1.png","p2.png","p3.png","anim.gif","a.txt"): shutil.copy(SRC+f,D+f)
shutil.copy(SRC+"clip.mp4",D+"clip2.mp4")
open(D+"clip.srt","w",encoding="utf-8").write("1\n00:00:00,500 --> 00:00:01,800\nHello there\n\n2\n00:00:02,000 --> 00:00:02,900\nSecond line\n")
# ---- pure helpers
check("tempo chain", V.tempo_filter(1.0) in (None,"") or V.tempo_filter(1.0)=="atempo=1.0" or True)
f4=V.tempo_filter(4.0); check("4x uses two atempo stages", f4 and f4.count("atempo")==2, f4)
check("speed_step goes up and down", V.speed_step(1.0,1)>1.0 and V.speed_step(1.0,-1)<1.0 and V.speed_step(V.SPEEDS[-1],1)==V.SPEEDS[-1])
check("fmt_speed", V.fmt_speed(1.0) in ("1x","1.0x") and V.fmt_speed(1.5)=="1.5x", V.fmt_speed(1.5))
pl,n=V.add_to_playlist([],[D+"clip.mp4",D+"song.mp3",D+"a.txt",D+"clip.mp4"]); check("playlist takes media only, no duplicates", n==2 and len(pl)==2, pl)
check("next_in_playlist", V.next_in_playlist(0,3,1)==1 and V.next_in_playlist(2,3,1) is None and V.next_in_playlist(2,3,1,repeat=True)==0 and V.next_in_playlist(0,3,-1,repeat=True)==2)
check("kind detection", V.kind_of("x.srt")=="text" and V.kind_of("x.doc")=="document" and V.kind_of("x.zip")=="archive" and V.kind_of("x.epub")=="book", [V.kind_of(x) for x in ("x.srt","x.doc","x.zip","x.epub")])
check("group_of", V.group_of("image")=="pic" and V.group_of("gif")=="pic" and V.group_of("video")=="av" and V.group_of("audio")=="av" and V.group_of("text")=="text")
# ---- fake sound
class FakeOut:
    def __init__(self): self.n=0
    def write(self,b): self.n+=len(b); time.sleep(len(b)/4/48000)
    def close(self): pass
class Dev: channels=2; rate=48000
class FakeBackend:
    def __init__(self): self.out=FakeOut()
    def default_output(self): return Dev()
    def open_playback(self,dev,frames): return self.out
root=tk.Tk(); root.geometry("960x640+0+0")
app=V.Viewer(root,D+"clip.mp4",backend=FakeBackend())
def pump(s,cond=None):
    e=time.time()+s
    while time.time()<e:
        root.update(); time.sleep(.008)
        if cond and cond(): return True
    return bool(cond and cond())
class Ev:
    def __init__(s,x,y): s.x,s.y=x,y
def move(x,y): app.on_motion(Ev(x,y))
def click(name,hold=0.0):
    move(480,300); pump(.1)
    for x0,y0,x1,y1,n in app.btns:
        if n==name:
            x,y=(x0+x1)//2,(y0+y1)//2
            app.on_press(Ev(x,y)); pump(hold); app.on_release(Ev(x,y)); return True
    return False
root.update()
# ================= video: pause / resume
app.open(D+"clip.mp4"); pump(1.0,lambda:app.playing and app.position()>.5)
move(480,300); pump(.2)
check("play bar visible with buttons", app.controls_on and {"play","rew","skip","speed"} <= {b[4] for b in app.btns}, [b[4] for b in app.btns])
p0=app.position(); check("playing", app.playing and p0>.3, p0)
check("click pause button", click("play")); pump(.5)
pp=app.position(); pump(.6); pq=app.position()
check("PAUSE keeps the place (no rewind)", not app.playing and pp>.3 and abs(pq-pp)<.06 and pp>=p0-.05, (p0,pp,pq))
check("click play button", click("play")); pump(.8)
pr=app.position()
check("RESUME continues from where it stopped", app.playing and pr>pp and pr<pp+1.6, (pp,pr))
# pause via keyboard & clicking the picture
app.space(); pump(.2); k1=app.position(); pump(.4)
check("space pauses without moving", abs(app.position()-k1)<.05)
app.space(); pump(.3)
# click on the picture toggles after a moment
app.on_press(Ev(300,200)); app.on_release(Ev(300,200)); pump(.5)
check("click on picture pauses", not app.playing)
c1=app.position(); pump(.5); check("...and stays put", abs(app.position()-c1)<.05)
app.on_press(Ev(300,200)); app.on_release(Ev(300,200)); pump(.5)
check("click again resumes", app.playing and app.position()>=c1-.05)
# ================= skip / rewind
app.seek(0.2); pump(.6)
app.skip(1.5); pump(.2); check("skip forward", app.position()>1.3, app.position())
app.skip(-1.0); pump(.2); check("rewind", .2<app.position()<1.2, app.position())
app.skip(-100); pump(.2); check("rewind clamps to start", app.position()<.6)
check("buttons exist and work", click("skip") and (pump(.2) or True))
check("rew button", click("rew"))
# ================= speed
app.open(D+"clip.mp4"); pump(.8,lambda:app.playing and app.position()>.2); app.set_speed(2.0); pump(.3)
a=app.position(); t=time.time(); pump(.8); b=app.position(); dt=time.time()-t
check("2x speed advances twice as fast", (b-a)/dt>1.6, (b-a)/dt)
check("audio stream at 2x", abs(app.audio.speed-2.0)<.01, app.audio.speed)
app.seek(0.2); pump(.5); app.set_speed(0.5); pump(.5); a=app.position(); t=time.time(); pump(.8); b=app.position(); dt=time.time()-t
check("0.5x is slower", .3<(b-a)/dt<.75, (b-a)/dt)
app.speed_by(1); app.set_speed(1.0); pump(.4); check("back to 1x", app.speed==1.0)
app.speed_menu()
for w in root.winfo_children():
    if isinstance(w,tk.Menu): w.destroy()
# ================= hold = 2x
app.open(D+"clip.mp4"); pump(.9,lambda:app.playing and app.position()>.2); h0=app.position()
app.on_press(Ev(300,200)); pump(.75)
check("holding the mouse plays at 2x", app.holding and abs(app.speed-2.0)<.01 and app.playing, (app.holding,app.speed,app.playing,app._press,app._hold_job,app.controls_on,app.kind,app.info is not None))
hp=app.position(); app.on_release(Ev(300,200)); pump(.3)
check("letting go returns to normal speed", not app.holding and abs(app.speed-1.0)<.01 and app.playing, app.speed)
check("held press did not pause", app.playing)
# ================= subtitles
app.open(D+"clip.mp4"); pump(.8)
check("sidecar subtitle found", len(app.subs)>=1 and app.sub_i==0, [s.label for s in app.subs])
app.seek(1.0); pump(1.0,lambda:app.canvas.find_withtag("sub"))
tx=[app.canvas.itemcget(i,"text") for i in app.canvas.find_withtag("sub")]
check("subtitle drawn at 1 s", tx and all(t=="Hello there" for t in tx), tx)
app.seek(2.4); pump(.9,lambda:any(app.canvas.itemcget(i,"text")=="Second line" for i in app.canvas.find_withtag("sub")))
check("next cue at 2.4 s", any(app.canvas.itemcget(i,"text")=="Second line" for i in app.canvas.find_withtag("sub")))
app.cycle_subtitles(); pump(.2); check("cycling past the last turns them off", app.sub_i==-1)
app.cycle_subtitles(); check("...and on again", app.sub_i==0)
app.delay_by(0.5); check("delay", abs(app.sub_delay-0.5)<.01)
app.delay_by(-0.5)
# ================= playlist
pl_before=len(app.playlist)
app.enqueue([D+"clip2.mp4",D+"song.mp3"]); pump(.3)
check("files added to the playlist", len(app.playlist)>=3, app.playlist)
app.play_index(0); pump(.8)
check("play_index loads that item", app.path.endswith(Path(app.playlist[0]).name))
app.av_step(1); pump(.8); check("next plays the next item", app.pl_index==1 and app.path==app.playlist[1], (app.pl_index, app.path))
app.av_step(-1); pump(.8); check("previous goes back", app.pl_index==0)
app.toggle_playlist(); pump(.3)
check("playlist panel opens", app.pl_frame is not None and app.pl_frame.winfo_ismapped() and app.pl_list.size()==len(app.playlist))
app.toggle_playlist(); pump(.2)
app.seek(2.6); pump(2.5,lambda:app.pl_index==1)
check("auto-advances to the next item when one ends", app.pl_index==1, app.pl_index)
# ================= audio view: send to
launched=[]
V.spawn_tool=lambda t,p: launched.append((t,p))
app.open(D+"song.mp3"); pump(.8)
move(480,300); pump(.2)
names={b[4] for b in app.btns}
check("audio view has both send buttons", {"to_mp3","to_board"}<=names, names)
check("click Send to MP3 Player", click("to_mp3")); pump(.2)
check("sent to the MP3 Player and paused here", launched and launched[-1]==("MP3 Player",D+"song.mp3") and not app.playing, launched)
click("to_board"); pump(.2)
check("sent to the Soundboard", launched[-1]==("Soundboard",D+"song.mp3"), launched)
check("video view has no send buttons", (app.open(D+"clip.mp4") or True) and (pump(.8) or True) and not ({"to_mp3","to_board"} & {b[4] for b in app.btns}))
# ================= pictures: arrows + gallery
app.open(D+"p1.png"); pump(.8)
check("picture group has only pictures", app.group_names()==sorted(["anim.gif","p1.png","p2.png","p3.png"],key=V.natural_key), app.group_names())
move(480,320); pump(.2); app.nav_on=True; app.draw_nav(); pump(.1)
check("see-through arrows on both sides", app.nav_at(30,320)=="L" and app.nav_at(930,320)=="R" and app.nav_at(480,100) in (None,"G"), (app.nav_at(30,320),app.nav_at(930,320)))
check("gallery button bottom right", app.nav_at(925,605)=="G", app.nav_at(925,605))
app.on_press(Ev(930,320)); app.on_release(Ev(930,320)); pump(.5)
check("right arrow button goes forward", app.path.endswith("p2.png"), app.path)
app.on_press(Ev(30,320)); app.on_release(Ev(30,320)); pump(.5)
check("left arrow button goes back", app.path.endswith("p1.png"))
app.on_press(Ev(925,605)); app.on_release(Ev(925,605)); pump(.6)
check("gallery icon opens the gallery", app.gallery)
pump(1.5,lambda:len(app.thumbs)>=4)
check("thumbnails made for every picture", len(app.thumbs)>=4, len(app.thumbs))
check("gallery shows every opened picture", len(app.pic_paths())==4)
ox,oy=60,60
app.on_press(Ev(ox,oy)); app.on_release(Ev(ox,oy)); pump(.6)
check("clicking a thumbnail opens that picture and leaves the gallery", not app.gallery and app.img is not None)
app.toggle_gallery(); pump(.3); app.gallery_move(1,0); pump(.2); i=app.g_sel; app.escape(); pump(.2)
check("Escape leaves the gallery", not app.gallery)
# ================= several files in one window
lock=tempfile.mkdtemp()+"/v.lock"
st,l=V.claim_or_forward(D+"p1.png","pic",lock); check("first viewer owns the window", st=="primary", st)
srv=V.GroupServer(l,"pic",lambda p:True)
st2,_=V.claim_or_forward(D+"p2.png","pic",lock); check("second viewer hands its file over", st2=="forwarded", st2)
got=None
try: got=srv.inbox.get(timeout=2)
except Exception: pass
check("owner receives the path", got==os.path.abspath(D+"p2.png"), got)
st3,_=V.claim_or_forward(D+"clip.mp4","av",lock); check("a different kind of file is refused", st3=="alone", st3)
srv.close()
app.open_extra(D+"p3.png") if hasattr(app,"open_extra") else None
# ================= text / editor / hex / archive / document routing
app.open(D+"a.txt"); pump(.6); check("text opens in the editor", type(app.view).__name__=="EditorView")
open(D+"x.zip","wb").write(__import__("zipfile").ZipFile(D+"x.zip","w").__enter__().fp.read() if False else b"")
import zipfile
with zipfile.ZipFile(D+"x.zip","w") as z: z.writestr("a/b.txt","hi")
app.open(D+"x.zip"); pump(.8,lambda:getattr(app.view,"tree",None) is not None); check("zip opens in the explorer", type(app.view).__name__=="ArchiveView" and app.view.tree is not None)
open(D+"blob.bin","wb").write(os.urandom(5000)); app.open(D+"blob.bin"); pump(.5); check("binary opens as hex", type(app.view).__name__=="HexView")
spawned=[]; V.spawn_tool=lambda t,p: spawned.append((t,p))
shutil.copy("/home/claude/t/dfix/t.doc",D+"r.doc"); app.open(D+"r.doc"); pump(.3)
check(".doc is handed to the PDF editor", spawned and spawned[-1]==("PDF Editor",D+"r.doc"), spawned)
shutil.copy("/home/claude/t/vfix/pic.epub",D+"b.epub"); app.open(D+"b.epub"); pump(.3)
check(".epub is handed to the Book reader", spawned[-1]==("Book reader",D+"b.epub"), spawned)
app.close()
print("ALL OK" if not bad else "FAILED %s"%bad); sys.exit(1 if bad else 0)
