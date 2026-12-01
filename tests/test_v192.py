import os, sys, tempfile, time, types
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, about, clock, killswitch as ks, ytmeta
from toolbox_app.registry import TOOLS
from toolbox_app.tools import youtube as y
from toolbox_app.core import load_config, save_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
messagebox.showinfo = lambda *a, **k: None
ks.check_async = lambda *a, **k: None
root = tk.Tk(); root.geometry("1000x800+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
def find(w, cls, text=None):
    out = []
    for c in w.winfo_children():
        if isinstance(c, cls) and (text is None or str(c.cget("text")) == text): out.append(c)
        out += find(c, cls, text)
    return out
def click(w, x=None, y_=None):
    kw = {} if x is None else {"x": x, "y": y_}
    w.event_generate("<ButtonPress-1>", **kw); w.event_generate("<ButtonRelease-1>", **kw)
pump(.6)
check("version 20.2.1", bool(__import__("re").fullmatch(r"\d+\.\d+(\.\d+)?", about.VERSION)))

# ------------------------------------------------------------ clock click area
box, c, bar = app.clock_box, app.clock_label, app.clock_box.master
bw, barw = box.winfo_width(), bar.winfo_width()
vl, tb = app.version_label, app._jobs_btn
check("the click area is small now (not the whole bar)", bw < 250 and bw < barw * 0.3, (bw, barw))
check("it still sits between the version and the buttons", vl.winfo_x() + vl.winfo_width() <= box.winfo_x() and box.winfo_x() + bw <= tb.winfo_x())
mid = vl.winfo_x() + vl.winfo_width() + (tb.winfo_x() - vl.winfo_x() - vl.winfo_width()) // 2
check("and is centred in the free space", abs((box.winfo_x() + bw // 2) - mid) < 30, (box.winfo_x() + bw // 2, mid))
x0 = bar.winfo_rootx()
def click_bar_at(rel_x):                     # a click on the bar at some x (what the widget under it gets)
    rx, ry = bar.winfo_rootx() + rel_x, bar.winfo_rooty() + bar.winfo_height() // 2
    w = root.winfo_containing(rx, ry)
    return w
for rel in (vl.winfo_x() + vl.winfo_width() + 12, box.winfo_x() - 15, box.winfo_x() + bw + 15, tb.winfo_x() - 12):
    w = click_bar_at(rel)
    check(f"clicking the bar {rel}px from the left is NOT on the clock", w not in (c, box.hint, box) , w)
w = click_bar_at(box.winfo_x() + bw // 2)
check("clicking the clock itself is", w in (c, box.hint), w)
click(c); pump(.4)
check("the clock still opens the stopwatch with a single click", app._stopwatch.alive())
app._stopwatch.close(); pump(.1)
w1 = c.winfo_reqwidth()
c._now = lambda: time.struct_time((2026, 1, 1, 11, 11, 11, 3, 1, 0)); c._shown = None; c._update_text(); pump(.1); wa = c.winfo_reqwidth()
c._now = lambda: time.struct_time((2026, 1, 1, 20, 8, 5, 3, 1, 0)); c._shown = None; c._update_text(); pump(.1); wb = c.winfo_reqwidth()
check("the clock doesn't change width while the digits change", w1 == wa == wb, (w1, wa, wb))
check("the click area is only slightly wider than the clock text", c.winfo_reqwidth() < 160)
os.system("import -window root -crop 1000x110+0+0 /home/claude/t/v192_header.png")
click(box.hint); pump(.3); app._stopwatch.close(); pump(.1)       # second open -> hint gone
pump(.2); w2 = box.winfo_width()
check("once the hint is gone the click area is just the clock", not box.hint.winfo_manager() and w2 < bw and w2 <= c.winfo_reqwidth() + 4, (w2, bw))
os.system("import -window root -crop 1000x110+0+0 /home/claude/t/v192_header2.png")

# ------------------------------------------------------------ SoundCloud
e = [t for t in TOOLS if t["name"] == "YT to MP3/4"][0]
check("tool description mentions SoundCloud", "soundcloud" in e["desc"].lower() and "youtube" in e["desc"].lower(), e["desc"])
app.open_entry(e); pump(.5); t = app.tool
texts = [str(l.cget("text")) for l in find(t, tk.Label)]
check("inside the tool it says SoundCloud too", any("YouTube or SoundCloud" in x for x in texts), texts[:3])
check("is_soundcloud", all(y.is_soundcloud(u) for u in ("https://soundcloud.com/a/b", "http://m.soundcloud.com/a/b", "https://on.soundcloud.com/AbC", "https://snd.sc/x", "https://www.soundcloud.com/a/sets/b")) and not any(y.is_soundcloud(u) for u in ("https://youtube.com/watch?v=1", "https://notsoundcloud.com/a", "https://evil.example/soundcloud.com", "", None)))
from yt_dlp.extractor import gen_extractors
for u in ("https://soundcloud.com/artist/track", "https://soundcloud.com/artist/sets/album"):
    check(f"yt-dlp has an extractor for {u}", any(x.IE_NAME.startswith("soundcloud") for x in gen_extractors() if x.suitable(u) and x.IE_NAME != "generic"))
# short links
import urllib.request
class R:
    def __init__(s, u): s.u = u
    def geturl(s): return s.u
    def __enter__(s): return s
    def __exit__(s, *a): return False
real = urllib.request.urlopen
urllib.request.urlopen = lambda req, timeout=0: R("https://soundcloud.com/artist/track-name")
check("short links are followed to the real page", y.resolve_link("https://on.soundcloud.com/AbCd") == "https://soundcloud.com/artist/track-name")
check("normal links are left alone", y.resolve_link("https://soundcloud.com/a/b") == "https://soundcloud.com/a/b" and y.resolve_link("https://youtu.be/xyz") == "https://youtu.be/xyz")
urllib.request.urlopen = lambda req, timeout=0: R("https://evil.example/phish")
check("a redirect to somewhere else is ignored", y.resolve_link("https://on.soundcloud.com/AbCd") == "https://on.soundcloud.com/AbCd")
def boom(req, timeout=0): raise OSError("offline")
urllib.request.urlopen = boom
check("offline: the original link is kept", y.resolve_link("https://on.soundcloud.com/AbCd") == "https://on.soundcloud.com/AbCd")
urllib.request.urlopen = real
# the tool with a fake yt-dlp
calls = []
class FakeYDL:
    def __init__(self, opts): self.opts = opts
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def extract_info(self, url, download=True):
        calls.append((url, download, self.opts)); return {"title": "Some Track", "duration": 125}
y.yt_dlp = types.SimpleNamespace(YoutubeDL=FakeYDL)
ytmeta.attach = lambda *a, **k: None
t.url_box.insert("1.0", "https://soundcloud.com/artist/some-track"); t.schedule_check(); pump(1.6)
check("a SoundCloud link is checked like a YouTube one (title + length shown)", "Some Track" in t.vid_label.cget("text") and "2:05" in t.vid_label.cget("text"), t.vid_label.cget("text"))
check("start/end times unlocked for it", str(t.start_entry.cget("state")) == "normal")
dest = tempfile.mkdtemp(); calls.clear()
t.cancel.clear()
t.worker(["https://soundcloud.com/artist/some-track"], "mp3", "192 kbps (recommended)", False, __import__("pathlib").Path(dest), "ffmpeg", None, None); pump(.4)
url, dl, opts = calls[-1]
check("MP3 from SoundCloud: audio only, converted to mp3", dl and opts["format"] == "bestaudio/best" and any(p["key"] == "FFmpegExtractAudio" for p in opts["postprocessors"]))
check("log shows the track as done", "Some Track" in t.log.get("1.0", "end") and "1 succeeded" in t.log.get("1.0", "end"))
calls.clear(); t.log.config(state="normal"); t.log.delete("1.0", "end"); t.log.config(state="disabled")
t.worker(["https://soundcloud.com/artist/some-track", "https://www.youtube.com/watch?v=abc"], "mp4", "1080p", False, __import__("pathlib").Path(dest), "ffmpeg", None, None); pump(.4)
sc, yt = calls[-2][2], calls[-1][2]
check("MP4 chosen + SoundCloud link: saved as MP3 with a note", sc["format"] == "bestaudio/best" and "merge_output_format" not in sc and "saved as MP3" in t.log.get("1.0", "end"))
check("MP4 + YouTube link is unchanged", yt.get("merge_output_format") == "mp4" and "bestaudio/best" != yt["format"])
check("the right URLs were used", calls[-2][0].endswith("some-track") and "youtube.com" in calls[-1][0])
app.show_menu(); pump(.2)
print("FAILS:", fails); sys.exit(1 if fails else 0)
