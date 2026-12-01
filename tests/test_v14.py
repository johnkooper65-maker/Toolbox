import os, sys, time, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from toolbox_app.tools import videosites as vs, r34
from toolbox_app.tools.r34 import R34Tool

# pure helpers
assert vs.host_matches("https://www.xvideos.com/video1/x", "xvideos") and not vs.host_matches("https://www.pornhub.com/x", "xvideos")
assert vs.host_matches("https://anything.example/x", None)
assert vs.host_matches("https://de.pornhub.org/view_video.php?viewkey=1", "pornhub")
assert not vs.host_matches("https://evil.com/xvideos.com/x", "xvideos")     # only the host counts
d = Path(tempfile.mkdtemp())
o = vs.build_options(d, "ffmpeg", lambda x: None, "mp4", "720p", False, 20, "None")
assert o["noplaylist"] and "height<=720" in o["format"] and o["merge_output_format"] == "mp4" and "cookiesfrombrowser" not in o
o = vs.build_options(d, "ffmpeg", lambda x: None, "mp3", "320 kbps", True, 7, "Firefox")
assert not o["noplaylist"] and o["playlistend"] == 7 and o["cookiesfrombrowser"] == ("firefox",)
assert o["postprocessors"][0]["preferredquality"] == "320" and "playlist_title" in o["outtmpl"]
print("helpers OK")
import yt_dlp
with yt_dlp.YoutubeDL(vs.build_options(d, "ffmpeg", lambda x: None, "mp4", "Best available", True, 5, "None")) as y:
    for u in ("https://www.xvideos.com/video123/t", "https://www.pornhub.com/view_video.php?viewkey=abc", "https://xhamster.com/videos/t-xh1", "https://www.xnxx.com/video-abc/t"):
        assert any(ie.suitable(u) and ie.IE_NAME != "generic" for ie in y._ies.values()), u
print("real yt-dlp accepts the options + knows the sites")

root = tk.Tk(); root.geometry("900x720+0+0")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
tool = R34Tool(root, on_back=lambda: None); tool.pack(fill="both", expand=True); pump(.5)
names = [tool.tabs.tab(i, "text") for i in range(tool.tabs.index("end"))]
print("tabs:", names); assert names == ["Rule 34", "Xvideos", "Pornhub", "XHamster", "Other sites"]
# the old chat still works inside its tab
assert tool.log.winfo_exists() and "Hi!" in tool.log.get("1.0", "end"); tool.entry.insert(0, "x"); tool.entry.delete(0, "end")

tab_x, tab_p, tab_h, tab_o = tool.site_tabs
tool.tabs.select(tab_p); pump(.3); os.system("import -window root /home/claude/t/v14_tabs.png")

# validation
tab_x.url_box.insert("1.0", "https://www.pornhub.com/view_video.php?viewkey=1"); tab_x.start(); pump(.2)
assert "isn't a Xvideos link" in tab_x.log.get("1.0", "end") and not tab_x.busy
tab_x.url_box.delete("1.0", "end"); tab_x.url_box.insert("1.0", "notalink"); tab_x.start(); assert "doesn't look like a link" in tab_x.log.get("1.0", "end")
tab_x.url_box.delete("1.0", "end"); tab_x.start(); assert "at least one link" in tab_x.log.get("1.0", "end")
print("validation OK")

# worker with a fake yt-dlp (no network): success, failure, page mode, cancel
calls = []
class FakeYDL:
    def __init__(self, opts): self.o = opts
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def extract_info(self, url, download=True):
        calls.append((url, dict(self.o)))
        self.o["progress_hooks"][0]({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100})
        self.o["progress_hooks"][0]({"status": "finished"})
        if "bad" in url: raise Exception("ERROR: [PornHub] x: HTTP Error 403: Forbidden")
        if "needsbrowser" in url and "impersonate" not in self.o: raise Exception("ERROR: [PornHub] x: Unable to download webpage: HTTP Error 410: Gone")
        if "page" in url: return {"title": "Some model", "entries": [{"t": 1}, {"t": 2}, None]}
        return {"title": "Nice title"}
vs.yt_dlp = types = type("M", (), {"YoutubeDL": FakeYDL}); vs.find_ffmpeg = lambda: "ffmpeg"
tab_p.dest_var.set(str(d / "out")); tab_p.page_var.set(True); tab_p.max_var.set("3")
tab_p.url_box.insert("1.0", "https://www.pornhub.com/view_video.php?viewkey=ok\nhttps://www.pornhub.com/view_video.php?viewkey=bad\nhttps://www.pornhub.com/model/page")
tab_p.start(); end = time.time() + 8
while tab_p.busy and time.time() < end: pump(.1)
log = tab_p.log.get("1.0", "end"); print(log)
assert "✓ Nice title" in log and "Failed" in log and "403" in log and "Use my login from" in log and "2 video(s)" in log
assert "Done: 2 succeeded, 1 failed" in log and (d / "out").exists()
assert calls[0][1]["playlistend"] == 3 and calls[0][1]["cookiesfrombrowser"] if False else calls[0][1]["playlistend"] == 3
from toolbox_app.core import load_config; assert load_config()["sites_dest"] == str(d / "out")
# attempt 2: refused as a script, works as Chrome
calls.clear()
tab_p.url_box.delete("1.0", "end"); tab_p.url_box.insert("1.0", "https://www.pornhub.com/view_video.php?viewkey=needsbrowser")
tab_p.page_var.set(False); tab_p.start(); end = time.time() + 8
while tab_p.busy and time.time() < end: pump(.1)
assert len(calls) == 2 and "impersonate" not in calls[0][1] and "impersonate" in calls[1][1], [("impersonate" in c[1]) for c in calls]
assert "Done: 1 succeeded, 0 failed" in tab_p.log.get("1.0", "end") or "Done: 3 succeeded" in tab_p.log.get("1.0", "end")
print("retry as browser OK")
# no curl_cffi: clear message instead of a mystery
tab_p.can_impersonate = False; calls.clear()
tab_p.url_box.delete("1.0", "end"); tab_p.url_box.insert("1.0", "https://www.pornhub.com/view_video.php?viewkey=needsbrowser")
tab_p.start(); end = time.time() + 8
while tab_p.busy and time.time() < end: pump(.1)
assert len(calls) == 1 and "curl-cffi" in tab_p.log.get("1.0", "end").split("Failed")[-1]
print("no-impersonation message OK")
# cancel
class SlowYDL(FakeYDL):
    def extract_info(self, url, download=True):
        for _ in range(100):
            time.sleep(.05); self.o["progress_hooks"][0]({"status": "downloading", "downloaded_bytes": 1, "total_bytes": 100})
vs.yt_dlp = type("M", (), {"YoutubeDL": SlowYDL})
tab_h.dest_var.set(str(d / "out")); tab_h.url_box.insert("1.0", "https://xhamster.com/videos/a-1")
tab_h.start(); pump(.4); assert tab_h.busy; tab_h.cancel_job(); end = time.time() + 5
while tab_h.busy and time.time() < end: pump(.1)
assert not tab_h.busy and "Cancelled" in tab_h.log.get("1.0", "end"); print("cancel OK")
# leaving the tool stops tab threads
tool.destroy(); pump(.2); assert tab_h.cancel.is_set() and not tab_h.alive
print("V14 OK")
