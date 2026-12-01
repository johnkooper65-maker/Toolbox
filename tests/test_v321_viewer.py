import os, sys, tempfile, time, threading, queue
home=tempfile.mkdtemp(); os.environ["HOME"]=home; sys.path.insert(0,"/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from toolbox_app import core, viewer as V
core.DATA_DIR=Path(tempfile.mkdtemp())
bad=[]
def check(n,c,x=""):
    print("ok  " if c else "BAD ",n,"" if c else x)
    if not c: bad.append(n)
class FakeOut:
    def write(self,b): time.sleep(len(b)/4/48000)
    def close(self): pass
    def latency(self): return .05
class Dev: channels=2; rate=48000
class FB:
    def default_output(s): return Dev()
    def open_playback(s,d,f): return FakeOut()
def pump(root,s):
    e=time.time()+s
    while time.time()<e: root.update(); time.sleep(.004)
# a 60 s clip made here
clip=str(Path(tempfile.mkdtemp())/"c.mp4")
os.system(f"ffmpeg -v error -f lavfi -i testsrc2=size=640x360:rate=24 -f lavfi -i sine=frequency=440 -t 60 -pix_fmt yuv420p -c:v libx264 -preset ultrafast -c:a aac {clip}")
# --- 1 log helper
V.log("hello"); check("log writes viewer.log", "hello" in V.log_path().read_text())
V.LOG_LIMIT=300
for i in range(30): V.log("x"*40)
check("log stays small", V.log_path().stat().st_size < 1200, V.log_path().stat().st_size)
V.LOG_LIMIT=200_000
V.install_crash_log(); check("crash log installed (faulthandler writes to viewer.log)", V._FAULT_FILE is not None)
# --- 2 plays normally and ends normally
root=tk.Tk(); root.geometry("900x600+0+0"); errs=[]
root.report_callback_exception=lambda *a: errs.append(a)
app=V.Viewer(root,clip,backend=FB()); root.update(); app.open(clip); pump(root,3)
check("plays", app.playing and app.position()>1.5, app.position())
# --- 3 stream that dies early: retried once, then a message (not a silent end, not a close)
real=V.VideoStream
calls=[]
class Dying(real):
    def __init__(self,*a,**k):
        calls.append(k.get("tolerant",False)); super().__init__(*a,**k)
    def _run(self):
        # deliver only a few frames then end, with an error
        for i in range(8):
            try: self.frames.put((self.start+i/self.fps, b"\0"*(self.w*self.h*3)),timeout=1)
            except Exception: pass
        self.err="Invalid data found when processing input"
        self.frames.put(None)
V.VideoStream=Dying
app.seek(10); pump(root,4)
check("first early end is retried from there, in tolerant mode", calls[:2]==[False,True], calls)
pump(root,3)
check("after a second stop it pauses with a message instead of closing", app.playing is False and bool(app.canvas.find_withtag("stopmsg")) and root.winfo_exists())
check("the reason was logged", "Video stopped at" in V.log_path().read_text() and "Invalid data" in V.log_path().read_text())
V.VideoStream=real
app.toggle_pause(); pump(root,2)
check("pressing play afterwards works again and clears the message", app.playing and not app.canvas.find_withtag("stopmsg"))
# --- 4 an exception in a frame doesn't stop the viewer
orig=app.paint_video; boom={"n":0}
def bad_paint(data):
    boom["n"]+=1
    if boom["n"]<4: raise ValueError("bad frame")
    return orig(data)
app.paint_video=bad_paint; pump(root,3)
check("a failing frame is logged and playing carries on", boom["n"]>=4 and app.playing and "bad frame" in V.log_path().read_text(), boom)
app.paint_video=orig
# --- 5 normal end of a file is still an end
app.seek(app.duration()-2); pump(root,6)
check("a normal end is still an end (not treated as a stop)", not app.playing and not app.canvas.find_withtag("stopmsg"), (app.playing, app.position()))
print("errors in tk callbacks:",len(errs)); check("no tk errors", not errs)
print("\nBAD:",bad if bad else "none"); sys.exit(1 if bad else 0)
