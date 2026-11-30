import os, sys, tempfile, time, sqlite3, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import core, pagedl
core.DATA_DIR = Path(tempfile.mkdtemp())
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
# ---- the media list from Windows
check("one playing item", pagedl.parse_media('{"title":"Song","artist":"A","app":"Chrome"}') == [{"title": "Song", "artist": "A", "app": "Chrome"}])
check("a list, empty titles dropped", len(pagedl.parse_media('[{"title":"x","artist":null,"app":"a"},{"title":" ","app":"b"},5]')) == 1)
check("nothing / junk", pagedl.parse_media("") == [] and pagedl.parse_media("[]") == [] and pagedl.parse_media("oops") == [] and pagedl.parse_media(None) == [])
check("without Windows nothing is playing", pagedl.playing_media() == [] and pagedl.browser_windows() == [])
# ---- titles
check("the playing title is found inside the window title", pagedl.same_title("Cool Song", "Cool Song - YouTube - Google Chrome") and pagedl.same_title("cool  SONG", "Cool Song – Vimeo"))
check("a different title doesn't match", not pagedl.same_title("Cool Song", "Other thing - Google Chrome") and not pagedl.same_title("", "x") and not pagedl.same_title("ab", "abc"))
check("a page title cut short still matches", pagedl.same_title("A very long video title that goes on and on - extended cut", "A very long video title that goes on"))
check("playable: any web page, video pages of known sites only", pagedl.is_playable_page("https://example.com/watch/12") and pagedl.is_playable_page("https://www.youtube.com/watch?v=1")
      and not pagedl.is_playable_page("https://www.youtube.com/") and not pagedl.is_playable_page("file:///c:/a.mp4") and not pagedl.is_playable_page("") and not pagedl.is_playable_page("chrome://settings"))
check("site labels", pagedl.page_label("https://www.twitter.com/x") == "twitter.com" and pagedl.page_label("https://youtu.be/1") == "YouTube" and pagedl.page_label("https://media.example.org/a") == "media.example.org")
# ---- firefox tabs in the background
d = {"windows": [{"selected": 1, "tabs": [{"index": 1, "entries": [{"url": "https://front.example/", "title": "Front"}]},
                                         {"index": 2, "entries": [{"url": "https://old.example/", "title": "Old"}, {"url": "https://cdn.example/clip/9", "title": "Funny Clip 9"}]},
                                         {"entries": []}]}]}
check("every tab of a session, on the entry it shows", pagedl.session_tabs(d) == [("https://front.example/", "Front"), ("https://cdn.example/clip/9", "Funny Clip 9")], pagedl.session_tabs(d))
check("no windows / junk", pagedl.session_tabs(None) == [] and pagedl.session_tabs({"windows": [{"tabs": [{"index": "x", "entries": [{"url": "u"}]}]}]}) == [])
# ---- chromium history
base = Path(tempfile.mkdtemp()); prof = base / "Google" / "Chrome" / "User Data" / "Default"; prof.mkdir(parents=True)
con = sqlite3.connect(prof / "History"); con.execute("create table urls(id integer primary key, url text, title text, last_visit_time integer)")
def chrome_time(ago): return int((time.time() - ago + 11644473600) * 1000000)
con.executemany("insert into urls(url,title,last_visit_time) values(?,?,?)", [
    ("https://video.example/watch/1", "Night Drive mix - Video Example", chrome_time(60)),
    ("https://video.example/watch/0", "Night Drive mix (old copy)", chrome_time(60 * 60 * 5)),
    ("https://other.example/", "Something else", chrome_time(30))]); con.commit(); con.close()
check("the history copy is read while the file stays", pagedl.chromium_history_url("chrome.exe", "Night Drive mix", base=base) == "https://video.example/watch/1" and (prof / "History").exists())
check("old visits and other titles are ignored", pagedl.chromium_history_url("chrome.exe", "Night Drive mix (old", base=base) == "" and pagedl.chromium_history_url("chrome.exe", "Nope nope", base=base) == "" and pagedl.chromium_history_url("chrome.exe", "", base=base) == "")
check("an unknown browser has no history", pagedl.chromium_history_url("firefox.exe", "Night Drive mix", base=base) == "" and pagedl.chromium_history_url("chrome.exe", "Night", base=Path(tempfile.mkdtemp())) == "")
(prof / "History").write_bytes(b"not a database"); check("a broken history file is skipped", pagedl.chromium_history_url("chrome.exe", "Night Drive mix", base=base) == "")
# ---- the reader with media playing
now = [1000.0]
st = {"media": [], "fg": (5, "explorer.exe", "Taskbar"),
      "wins": [(1, "chrome.exe", "Night Drive mix - Video Example - Google Chrome"), (2, "firefox.exe", "Docs - Mozilla Firefox")],
      "bar": {1: "video.example/watch/1", 2: "docs.example/page"}, "tabs": {}, "hist": {}}
calls = {"media": 0, "bar": [], "tabs": [], "hist": []}
def media(): calls["media"] += 1; return st["media"]
def bar(h): calls["bar"].append(h); return st["bar"].get(h, "")
def tabs(t): calls["tabs"].append(t); return st["tabs"].get(t, "")
def hist(exe, t): calls["hist"].append((exe, t)); return st["hist"].get(t, "")
def mk(): return pagedl.Reader(foreground=lambda: st["fg"], address=bar, fallback=lambda e, t: "", media=media, windows=lambda: st["wins"], history=hist, tabs=tabs, clock=lambda: now[0])
r = mk()
check("nothing playing and no browser in front: keep", r() == ("keep", None))
st["media"] = [{"title": "Night Drive mix", "artist": "", "app": "Chrome"}]; now[0] += 7
k, p = r()
check("a playing page on an unknown site is offered, found through its window", k == "page" and p["url"] == "https://video.example/watch/1" and p["site"] == "video.example" and p["title"] == "Night Drive mix" and p["playing"], (k, p))
check("only the window of that title was read", calls["bar"] == [1], calls["bar"])
now[0] += 2; r(); check("the address is remembered, not re-read, and the media list is not asked every call", calls["bar"] == [1] and calls["media"] == 2, calls)
now[0] += 7; r(); check("asked again after a few seconds, still no re-read", calls["media"] == 3 and calls["bar"] == [1])
# in front: a different page of the same browser does not hide what plays in the background
st["fg"] = (2, "firefox.exe", "Docs - Mozilla Firefox"); now[0] += 7
check("playing in the background beats the page in front", r()[1]["url"] == "https://video.example/watch/1")
# stopped
st["media"] = []; now[0] += 7; r2 = r()
check("when it stops, the page in front decides again", r2 == ("none", None), r2)
# background tab: not in any window title -> firefox session, then history
st["media"] = [{"title": "Hidden Tab Video", "artist": "", "app": "x"}]; st["tabs"] = {"Hidden Tab Video": "https://cdn.example/clip/9"}; now[0] += 7
k, p = r(); check("a video in a background Firefox tab is found from the session", k == "page" and p["url"] == "https://cdn.example/clip/9" and calls["tabs"] == ["Hidden Tab Video"], (k, p))
st["media"] = [{"title": "Chrome Back Tab", "artist": "", "app": "x"}]; st["tabs"] = {}; st["hist"] = {"Chrome Back Tab": "https://back.example/v/2"}; now[0] += 7
k, p = r(); check("a video in a background Chrome tab is found from the history", k == "page" and p["url"] == "https://back.example/v/2" and calls["hist"] == [("chrome.exe", "Chrome Back Tab")], (k, p, calls["hist"]))
# can't tell: try again later, not every call
st["media"] = [{"title": "Mystery", "artist": "", "app": "x"}]; before = len(calls["tabs"]); now[0] += 7
check("a title with no address is no page", r()[0] in ("keep", "none"))
now[0] += 7; r(); check("and it isn't searched again straight away", len(calls["tabs"]) == before + 1)
now[0] += 25; st["tabs"] = {"Mystery": "https://later.example/m"}; k, p = r()
check("but after a while it is, and may be found now", k == "page" and p["url"] == "https://later.example/m")
# not a browser thing (a music app playing): no window matches, nothing found
st["media"] = [{"title": "Spotify Track", "artist": "", "app": "Spotify"}]; st["tabs"] = {}; st["hist"] = {}; now[0] += 7
check("a desktop player is ignored", r()[0] in ("keep", "none"))
# known site while playing: only video pages count
st["wins"] = [(1, "msedge.exe", "Home - YouTube - Microsoft Edge")]; st["bar"] = {1: "youtube.com/"}; st["media"] = [{"title": "Home", "artist": "", "app": "x"}]; now[0] += 30
check("a known site's front page is not offered even while 'playing'", r()[0] in ("keep", "none"))
# paused on the page that was playing
st["wins"] = [(1, "chrome.exe", "Cool Mix - Video Example - Google Chrome")]; st["bar"] = {1: "video.example/watch/5"}; st["media"] = [{"title": "Cool Mix", "artist": "", "app": "x"}]; now[0] += 7
k, p = r(); check("found", k == "page" and p["url"] == "https://video.example/watch/5")
st["media"] = []; st["fg"] = (1, "chrome.exe", "Cool Mix - Video Example - Google Chrome"); now[0] += 7
k, p = r(); check("paused on that page: the page stays offered", k == "page" and p["url"] == "https://video.example/watch/5", (k, p))
st["bar"][1] = "elsewhere.example/home"; st["fg"] = (1, "chrome.exe", "Elsewhere - Google Chrome"); now[0] += 7
check("leaving it clears the page", r() == ("none", None))
# errors never escape
bad = pagedl.Reader(foreground=lambda: (1, "chrome.exe", "T - Google Chrome"), address=lambda h: "", media=lambda: 1 / 0, windows=lambda: [], clock=lambda: now[0])
check("a broken media lookup is harmless", bad()[0] == "none")
# ---- the tray lines for a generic site, and the download itself
items = pagedl.menu_items({"url": "https://video.example/watch/1", "site": "video.example", "title": "Night Drive mix"})
check("generic sites offer MP4 and MP3", items[0] == ("video.example: Night Drive mix", None) and items[1][1] == [("MP4", "dl:mp4"), ("MP3", "dl:mp3")], items)
class FakeYDL:
    seen = []
    def __init__(self, opts): self.o = opts; FakeYDL.seen.append(opts)
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def extract_info(self, url, download=True): return {"title": "Got it"}
class FakeYT: YoutubeDL = FakeYDL
dest = Path(tempfile.mkdtemp())
ok, msg, folder = pagedl.download({"url": "https://video.example/watch/1", "site": "video.example", "title": "t"}, "mp4", ytdlp=FakeYT, ffmpeg="ffmpeg", dest=dest)
check("a generic page downloads like any other", ok and msg == "Got it" and folder == str(dest) and FakeYDL.seen[0]["merge_output_format"] == "mp4", (ok, msg))
print("FAILS:", fails); sys.exit(1 if fails else 0)
