import json, os, sys, tempfile
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import spotify, mediasession as ms, menuwidgets as mw
fails = 0
def check(name, ok, *info):
    global fails
    print(("ok   " if ok else "FAIL ") + name, *([] if ok else info))
    if not ok: fails += 1

# friendly names
for app, want in (("chrome.exe", "Chrome"), ("MSEdge", "Edge"), ("Microsoft.ZuneMusic_8wekyb3d8bbwe!Microsoft.ZuneMusic", "Media Player"),
                  ("VLC.exe", "VLC"), ("SomeCoolPlayer.exe", "SomeCoolPlayer"), ("", "Media"), ("Foo.Bar_1234!App", "Bar")):
    check("name of " + repr(app), ms.friendly_app(app) == want, ms.friendly_app(app))
# parsing
art = tempfile.mktemp(suffix=".img"); open(art, "wb").write(b"x" * 600)
raw = json.dumps([{"app": "chrome.exe", "artist": "Chan", "title": "A video", "album": "", "status": "Paused", "art": ""},
                  {"app": "Spotify.exe", "artist": "x", "title": "y", "status": "Playing"},
                  {"app": "vlc.exe", "artist": "", "title": "Film.mkv", "status": "Playing", "art": art},
                  {"app": "foo.exe", "artist": "", "title": "", "status": "Playing"},
                  {"app": "bar.exe", "artist": "A", "title": "T", "status": "Closed"}])
rows = ms.parse(raw)
check("parse: spotify, empty and closed sessions are left out; playing first", [r["name"] for r in rows] == ["VLC", "Chrome"], rows)
check("parse: art only when the file is there", rows[0]["art"] == art and rows[1]["art"] == "")
check("parse: garbage is []", ms.parse("nope") == [] and ms.parse("") == [] and ms.parse(None) == [] and ms.parse("{}") == [])
check("a single object (PowerShell unwraps one-item lists) works", len(ms.parse(json.dumps({"app": "vlc.exe", "title": "T", "status": "Playing"}))) == 1)
# caching / asking
calls = []
def runner():
    calls.append(1); return ms.parse(raw)
ms.reset()
check("first call asks and answers", ms.best(runner, now=100.0)["name"] == "VLC" and len(calls) == 1)
check("asked again only after a few seconds", ms.best(runner, now=101.0) and len(calls) == 1)
ms.best(runner, now=104.0); check("... then asked again", len(calls) == 2)
check("an old answer is not used", ms.sessions(lambda: (_ for _ in ()).throw(OSError("x")), now=200.0) == [] )
check("off Windows nothing is asked", (ms.reset(), ms.best())[1] is None)

# the widget
class Host:
    kept = {}
    stopwatch = None
class Tool:
    class player: frames = [1]; playing = True
    class queue:
        @staticmethod
        def current(): return "/x/a.mp3"
    class library: tracks = {"/x/a.mp3": {"title": "Local", "artist": "Me"}}
    now_path = "/x/a.mp3"
def run(sp_state, other=None, mp3=None):
    spotify.state = lambda *a, **k: sp_state
    spotify.art_path = lambda *a, **k: ""
    mw.mediasession.best = lambda *a, **k: other
    h = Host(); h.kept = {"MP3 Player": mp3} if mp3 else {}; h._tool_alive = lambda t: True
    return mw.content(h, "nowplaying")
off = {"running": False, "playing": False, "title": "", "artist": "", "hwnd": 0, "last_title": "", "last_artist": ""}
base = {"running": True, "hwnd": 1, "last_title": "Endless Misery", "last_artist": "Ridiculon"}
vid = {"app": "chrome.exe", "name": "Chrome", "title": "A video about cats", "artist": "Cat Channel", "album": "", "playing": True, "paused": False, "art": art}
c = run(off, vid)
check("other program playing: named, with its media buttons and picture", "Chrome" in c["title"] and c["big"] == "A video about cats" and c["rows"] == ["Cat Channel"]
      and [b[1] for b in c["buttons"]] == ["md_prev", "md_play", "md_next"] and c["buttons"][1][0] == "⏸" and c["image_path"] == art and c["open"] == "", c)
c = run(off, dict(vid, playing=False, paused=True))
check("other program paused (nothing else): shown as paused with a play button", c["buttons"][1][0] == "▶" and "paused" in c["rows"][0] and "Chrome" in c["title"], c)
c = run(off, dict(vid, artist=""))
check("a video with no artist: no empty row", c["rows"] == [], c)
c = run(off, vid, Tool)
check("the MP3 Player playing wins over another program", c["big"] == "Local" and c["buttons"][1][1] == "play", c)
c = run(dict(base, playing=True, title="Endless Misery", artist="Ridiculon"), vid)
check("Spotify playing wins", "Spotify" in c["title"] and c["buttons"][1][1] == "sp_play", c)
c = run(dict(base, playing=False, title="", artist=""), vid)
check("Spotify paused, another program really playing: that program", "Chrome" in c["title"] and c["buttons"][1][1] == "md_play", c)
c = run(dict(base, playing=False, title="", artist=""), dict(vid, playing=False, paused=True))
check("Spotify paused, another paused too: stays Spotify", "Spotify" in c["title"] and c["buttons"][1][1] == "sp_play", c)
c = run(off, None)
check("nothing playing: the old empty widget", c["buttons"] == [("Open MP3 Player", "open")] and c["open"] == "MP3 Player", c)
# the button
sent = []
spotify.send = lambda action, hwnd=0, post=None: (sent.append((action, hwnd)), True)[1]
check("md_play sends the play-pause media key", mw.act(Host(), "nowplaying", "md_play") is True and sent == [("play", 0)], sent)
print("FAILS:", fails)
