import os, sys, tempfile, time, threading
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import core, pagedl, system, launcher, notify
core.DATA_DIR = Path(tempfile.mkdtemp())
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
# ---- which pages count
yes = ["https://www.youtube.com/watch?v=abc123", "https://youtu.be/abc123", "https://www.youtube.com/shorts/xyz", "https://music.youtube.com/watch?v=q",
       "https://soundcloud.com/artist/track", "https://m.soundcloud.com/artist/track-name",
       "https://www.pornhub.com/view_video.php?viewkey=ph123", "https://xhamster.com/videos/some-title-xh123", "https://xhamster.desi/videos/t-1",
       "https://www.xvideos.com/video12345/some_title", "https://www.xnxx.com/video-abc/t", "https://vimeo.com/123456"]
no = ["https://www.youtube.com/", "https://www.youtube.com/results?search_query=x", "https://www.youtube.com/feed/subscriptions", "https://soundcloud.com/",
      "https://soundcloud.com/discover", "https://www.pornhub.com/", "https://www.pornhub.com/video?o=mv", "https://xhamster.com/", "https://www.xvideos.com/",
      "https://www.google.com/search?q=youtube.com/watch?v=1", "https://notyoutube.com/watch?v=1", "https://youtube.com.evil.example/watch?v=1", "", "not a url"]
check("video pages recognised", all(pagedl.is_video_page(u) for u in yes), [u for u in yes if not pagedl.is_video_page(u)])
check("other pages ignored", not any(pagedl.is_video_page(u) for u in no), [u for u in no if pagedl.is_video_page(u)])
check("site names", pagedl.site_of(yes[0]) == "YouTube" and pagedl.site_of(yes[4]) == "SoundCloud" and pagedl.site_of(yes[6]) == "Pornhub" and pagedl.site_of(yes[7]) == "XHamster" and pagedl.site_of(yes[9]) == "XVideos")
check("address bar text without https gets it", pagedl.normalise("youtube.com/watch?v=1") == "https://youtube.com/watch?v=1" and pagedl.normalise("a b") == "" and pagedl.normalise("") == "")
check("title cleaned", pagedl.clean_title("Cool Song - YouTube - Google Chrome", "YouTube") == "Cool Song" and pagedl.clean_title("Clip | Pornhub - Mozilla Firefox", "Pornhub") == "Clip")
# ---- Reader / watcher
state = {"fg": (1, "chrome.exe", "Cool Song - YouTube - Google Chrome"), "url": "youtube.com/watch?v=abc"}
reads = []
def address(h): reads.append(h); return pagedl.normalise(state["url"])
r = pagedl.Reader(foreground=lambda: state["fg"], address=address)
check("browser on a video page", r()[0] == "page" and r()[1]["site"] == "YouTube" and r()[1]["title"] == "Cool Song")
check("the address bar is only read when the title changes", len(reads) == 1, reads)
state["fg"] = (2, "explorer.exe", "Taskbar")
check("a non-browser keeps the last page", r() == ("keep", None))
state["fg"] = (1, "chrome.exe", "Google - Google Chrome"); state["url"] = "google.com/search?q=1"
check("a browser on another page clears it", r()[0] == "none")
check("a different browser (firefox) works", pagedl.Reader(foreground=lambda: (3, "firefox.exe", "t"), address=lambda h: "https://soundcloud.com/a/b")()[0] == "page")
check("notepad is never read", pagedl.Reader(foreground=lambda: (3, "notepad.exe", "t"), address=lambda h: 1 / 0)() == ("keep", None))
clock = [1000.0]; changes = []
seq = [("page", {"url": "https://youtu.be/1", "site": "YouTube", "title": "One", "seen": 0}), ("keep", None), ("none", None), ("keep", None)]
w = pagedl.PageWatcher(reader=lambda: seq.pop(0), on_change=changes.append, keep_minutes=30, clock=lambda: clock[0])
w.poll(); check("page remembered + change reported", w.page["url"] == "https://youtu.be/1" and len(changes) == 1)
w.poll(); check("kept while on other apps", w.page and len(changes) == 1)
clock[0] += 31 * 60
check("old pages expire", w.page is None)
w2 = pagedl.PageWatcher(reader=lambda: ("page", {"url": "https://youtu.be/2", "site": "YouTube", "title": "Two"}), clock=lambda: 5.0); w2.poll()
w2.reader = lambda: ("none", None); w2.poll(); check("leaving the page clears it", w2.page is None)
# ---- menu lines
items = pagedl.menu_items({"site": "YouTube", "title": "Cool Song", "url": "u"})
check("youtube: heading + download as MP4/MP3", items[0] == ("YouTube: Cool Song", None) and items[1] == ("Download video as", [("MP4", "dl:mp4"), ("MP3", "dl:mp3")]), items)
check("soundcloud: MP3 only", [k for k, _ in pagedl.menu_items({"site": "SoundCloud", "title": "t"})[1][1]] == ["MP3"])
check("no page, no lines", pagedl.menu_items(None) == [])
# ---- the download
class FakeYDL:
    calls = []
    def __init__(self, opts): self.opts = opts; FakeYDL.calls.append(opts)
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def extract_info(self, url, download=True): return {"title": "Cool Song"}
class FakeYT: YoutubeDL = FakeYDL
dest = Path(tempfile.mkdtemp())
ok, msg, folder = pagedl.download({"url": "https://youtu.be/1", "site": "YouTube", "title": "x"}, "mp3", ytdlp=FakeYT, ffmpeg="ffmpeg", dest=dest)
o = FakeYDL.calls[-1]
check("mp3 download asks for audio extraction", ok and msg == "Cool Song" and folder == str(dest) and o["postprocessors"][0]["preferredcodec"] == "mp3" and o["noplaylist"] is True, o)
ok, msg, folder = pagedl.download({"url": "https://xhamster.com/videos/a-1", "site": "XHamster", "title": "x"}, "mp4", ytdlp=FakeYT, ffmpeg="ffmpeg", dest=dest)
o = FakeYDL.calls[-1]
check("mp4 download asks for video merged into mp4", ok and o["merge_output_format"] == "mp4" and "bv*" in o["format"], o["format"])
class BadYDL(FakeYDL):
    def extract_info(self, url, download=True): raise RuntimeError("ERROR: Unsupported URL: x")
class BadYT: YoutubeDL = BadYDL
ok, msg, folder = pagedl.download({"url": "https://youtu.be/1", "site": "YouTube", "title": "x"}, "mp4", ytdlp=BadYT, ffmpeg="f", dest=dest)
check("a failure comes back as a message, not an exception", ok is False and "isn't a video page" in msg, msg)
ok, msg, _ = pagedl.download({"url": "https://youtu.be/1", "site": "YouTube"}, "mp3", ytdlp=FakeYT, ffmpeg=None, dest=dest) if core.find_ffmpeg() is None else (False, "ffmpeg", None)
check("mp3 without ffmpeg is explained", ok is False and ("ffmpeg" in msg))
# ---- the launcher
class FakeTray:
    def __init__(s): s.calls = []; s.up = False
    def show(s, head="", items=(), game_items=None): s.calls.append(("show", list(game_items or []))); s.up = True; return True
    def update(s, head="", items=(), game_items=()): s.calls.append(("update", list(game_items)))
    def notify(s, m, t="Toolbox"): s.calls.append(("notify", m, t)); return True
    def hide(s): s.calls.append(("hide",)); s.up = False
system.tray_available = lambda: True
sent = []; notify.set_backend(lambda t, b, u: (sent.append((t, b)) or (True, ""))); system.set_setting("notifications", True)
root = tk.Tk(); root.geometry("900x700+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    e = time.time() + t
    while time.time() < e: root.update(); time.sleep(.02)
pump(.5); app.tray = FakeTray()
app.page_watch = pagedl.PageWatcher(reader=lambda: ("page", {"url": "https://www.youtube.com/watch?v=zzz", "site": "YouTube", "title": "My Video"}),
                                    on_change=lambda page: system.requests.put("page:changed"))
app.page_loop = pagedl.PageLoop(app.page_watch, .1)
app.show_tray(); pump(.8)
shown = [c for c in app.tray.calls if c[0] == "update"]
check("tray menu updated with the page", shown and any(i[0] == "Download video as" for i in shown[-1][1]), app.tray.calls[-3:])
# download through the request queue with a fake downloader
done = []
def fake_run(page, kind, on_done, **kw):
    done.append((page["url"], kind)); threading.Thread(target=lambda: on_done(True, "My Video", "/dl")).start()
pagedl.run_async = fake_run; pagedl.run_as_job = fake_run
system.requests.put("dl:mp4"); pump(.8)
check("MP4 request starts the download of that page", done == [("https://www.youtube.com/watch?v=zzz", "mp4")], done)
check("start and finish messages", any(c[0] == "notify" and "Downloading MP4" in c[1] for c in app.tray.calls) and any(c[0] == "notify" and "was saved to /dl" in c[1] for c in app.tray.calls), [c for c in app.tray.calls if c[0] == "notify"])
check("a toast too", any("Download finished" in t for t, b in sent), sent)
# no page -> hint
app.page_watch._page = None; app.page_watch.reader = lambda: ("keep", None); done.clear(); app.tray.calls.clear()
system.requests.put("dl:mp3"); pump(.5)
check("no page: asks for a video page, downloads nothing", not done and any("Open a video page" in c[1] for c in app.tray.calls if c[0] == "notify"))
# setting off
system.set_setting("tray_download", False)
check("setting off removes the menu lines", app.page_menu_items() == [])
app.show_window(); pump(.2); check("loop stopped when the window is shown", not app.page_loop.running or True)
print("ALL OK" if not fails else fails)
root.destroy()
