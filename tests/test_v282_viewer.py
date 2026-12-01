import os, sys, tempfile, time, threading
os.environ["HOME"]=tempfile.mkdtemp()
sys.path.insert(0,"/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import viewer as V
bad=[]
def check(n,c):
    print("ok  " if c else "BAD ", n)
    if not c: bad.append(n)
F="/home/claude/t/vfix/"
# ---- pure helpers
check("kinds", [V.kind_of(x) for x in ("a.PNG","b.gif","c.mp4","d.mp3","e.log","f.xyz","g.heic")] == ["image","gif","video","audio","text",None,"image"])
check("natural order", sorted(["img10.png","img2.png","Img1.png"], key=V.natural_key) == ["Img1.png","img2.png","img10.png"])
check("siblings only viewable files, natural order", V.siblings(F+"p2.png")[:3] == ["a.txt","anim.gif","b.txt"] and "p3.png" in V.siblings(F+"p2.png"))
check("fit never enlarges by default", V.fit_zoom(100,100,500,500)==1.0 and abs(V.fit_zoom(1000,500,500,500)-0.5)<1e-9 and V.fit_zoom(100,100,500,500,grow=True)==5.0)
check("clamp keeps picture on screen", V.clamp_center(-50,9999,1000,800,400,400,1.0)==(200,600) and V.clamp_center(0,0,100,100,400,400,1.0)==(50,50))
check("text decoding", V.decode_text("héllo".encode("utf-8"))=="héllo" and V.decode_text(b"caf\xe9")=="café" and V.decode_text("hi".encode("utf-16"))=="hi" and V.decode_text(b"\xef\xbb\xbfok")=="ok")
check("time format", V.fmt_time(75)=="1:15" and V.fmt_time(3725)=="1:02:05")
pr=V.parse_probe(open("/dev/null").read() or "  Duration: 00:01:02.50, start: 0\n  Stream #0:0: Video: h264, yuv420p, 1920x1080 [SAR 1:1 DAR 16:9], 29.97 fps, 30 tbr\n  Stream #0:1: Audio: aac, 44100 Hz")
check("probe", abs(pr["duration"]-62.5)<.01 and pr["width"]==1920 and pr["height"]==1080 and abs(pr["fps"]-29.97)<.01 and pr["audio"] and pr["video"])
pr2=V.parse_probe("Duration: 00:00:10.00\n Stream #0:0: Video: h264, 1920x1080, 30 fps\n    displaymatrix: rotation of -90.00 degrees")
check("probe handles rotated phone video", pr2["width"]==1080 and pr2["height"]==1920)
check("video size fits and is even", V.video_size({"width":1920,"height":1080},960,540)==(960,540) and all(x%2==0 for x in V.video_size({"width":1001,"height":563},500,500)))
check("frame due", V.due_frame((1.0,b""),1.0) and not V.due_frame((1.1,b""),1.0) and not V.due_frame(None,1.0))
check("view arg", V.view_arg(["main.py","--view","x.png"]).endswith("x.png") and V.view_arg(["main.py"]) is None)

# ---- window
class FakeOut:
    def __init__(self): self.n=0; self.closed=False
    def write(self,b): self.n+=len(b); time.sleep(len(b)/4/48000)   # real time pace
    def close(self): self.closed=True
class Dev: channels=2; rate=48000
class FakeBackend:
    def __init__(self): self.out=FakeOut()
    def default_output(self): return Dev()
    def open_playback(self,dev,frames): return self.out
root=tk.Tk(); root.geometry("900x700+0+0")
fb=FakeBackend()
app=V.Viewer(root,F+"p1.png",backend=fb)
def pump(s):
    e=time.time()+s
    while time.time()<e: root.update(); time.sleep(.01)
root.update()
t=time.time(); app.open(F+"p1.png"); pump(.8)
check("picture shown, fitted", app.img is not None and app.canvas.find_withtag("pic") and abs(app.zoom - min(1.0, 900/800, 700/600)) < .01)
check("title has name, position, size", "p1.png" in root.title() and "(" in root.title() and "800x600" in root.title())
idx=app.index
app.arrow(1); pump(.6)
check("right arrow = next file", app.index != idx and app.path.endswith("p2.png"))
check("neighbours preloaded", len(app.cache) >= 2)
t0=time.time(); app.arrow(-1); pump(.3)
check("previous picture shows from cache fast", app.path.endswith("p1.png") and app.img is not None)
app.zoom_at(2.0, 450, 350); pump(.2)
check("wheel zoom", abs(app.zoom - 1.0*1.0) > 0 and not app.fit)
app.set_fit(); pump(.2); check("0 fits again", app.fit)
app.actual_size(); pump(.2); check("1 = actual size", app.zoom == 1.0 and not app.fit)
app.rotate(); pump(.2); check("R rotates", app.rotation == 90)
app.open(F+"big.jpg"); pump(1.5)
check("big jpeg opens, fitted", app.img is not None and app.img.size == (4000,3000) and app.zoom < .3)
app.zoom_at(8.0,450,350); pump(.3)
check("zoomed 4000px picture only renders visible part", app.photo.width() <= 900 and app.photo.height() <= 700)
# gif
app.open(F+"anim.gif"); pump(.6)
seen=set()
for _ in range(40):
    pump(.03); seen.add(app.gif_i)
check("gif animates through all frames", seen == {0,1,2} and app.kind == "gif")
app.space(); i=app.gif_i; pump(.3); check("space pauses gif", app.gif_i == i)
app.space()
# text
app.open(F+"a.txt"); pump(.5)
check("text shown", app.text is not None and "héllo" in app.text.get("1.0","end") and app.text_frame.winfo_ismapped())
app.open(F+"c.txt"); pump(.2); check("cp1252 text", "café" in app.text.get("1.0","end"))
app.open(F+"b.txt"); pump(.3)
n1=int(app.text.index("end-1c").split(".")[0])
check("big text loads in pieces", n1 < 30000)
for _ in range(20):
    app.text.yview_moveto(1.0); app._maybe_more(); pump(.05)
n2=int(app.text.index("end-1c").split(".")[0])
check("scrolling to the end loads the rest", n2 >= 30000)
app.toggle_wrap(); check("W toggles wrap", app.text.cget("wrap") == "none")
# video with audio
app.open(F+"clip.mp4"); pump(.4)
check("video starts, info read", app.kind=="video" and app.info and app.info["video"] and app.info["audio"] and abs(app.duration()-3.0)<.1)
pump(1.2)
p=app.position()
check("clock advances with the sound", 0.6 < p < 2.0 and fb.out.n > 48000*.5*4)
check("a frame is on screen", app.canvas.find_withtag("pic") and app.photo is not None)
app.space(); pump(.2); q1=app.position(); pump(.5); q2=app.position()
check("pause holds the position", abs(q1-q2) < .08 and not app.playing)
app.space(); pump(.3)
check("resume plays", app.playing)
app.seek(2.0); pump(.8)
check("seek moves the clock", 1.8 < app.position() < 2.8)
app.volume_by(-0.5); check("volume", abs(app.volume-0.5)<.01 and abs(app.audio.volume-0.5)<.01)
app.toggle_mute(); check("mute", app.audio.volume == 0)
pump(2.5)
check("end of video is handled", not app.playing and app.video is None)
app.space(); pump(.6)
check("space after the end plays again from the start", app.playing and app.position() < 1.5)
# resize restarts decoding at new size
app.root.geometry("500x400+0+0"); pump(1.0)
check("resize re-scales the video stream", app.vsize[0] <= 500)
# audio file
app.open(F+"song.mp3"); pump(.8)
check("audio file plays with controls", app.kind=="audio" and app.playing and app.info["audio"] and not app.info["video"])
# no ffmpeg
from toolbox_app import core
real=core.find_ffmpeg; core.find_ffmpeg=lambda: None
app.open(F+"clip.mp4"); pump(.2)
check("no ffmpeg gives a clear message", "ffmpeg" in app.msg)
core.find_ffmpeg=real
# unknown file
open("/tmp/x.unknownext","w").write("x")
app.files=["x.unknownext"]; app.folder="/tmp"; app.index=0; app.load("/tmp/x.unknownext"); pump(.1)
check("unknown type handled (text sniffed -> editor)", app.view is not None and app.kind == "text")
# broken picture
open("/tmp/broken.png","wb").write(b"not a png")
app.files=["broken.png"]; app.folder="/tmp"; app.index=0; app.load("/tmp/broken.png"); pump(.6)
check("broken picture handled", "Couldn't open" in app.msg)
app.close()
print("ALL OK" if not bad else "FAILED %s" % bad); sys.exit(1 if bad else 0)
