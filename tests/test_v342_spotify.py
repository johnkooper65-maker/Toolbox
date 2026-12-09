import os, sys
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import spotify, menuwidgets as mw
fails = 0
def check(name, ok, *info):
    global fails
    print(("ok   " if ok else "FAIL ") + name, *([] if ok else info))
    if not ok: fails += 1

class Host:
    kept = {}
    stopwatch = None
class Tool:                                           # a MP3 Player that is playing
    class player: frames = [1]; playing = True
    class queue:
        @staticmethod
        def current(): return "/x/a.mp3"
    class library: tracks = {"/x/a.mp3": {"title": "Local", "artist": "Me"}}
    now_path = "/x/a.mp3"

def run(sp_state, mp3=None):
    spotify.state = lambda *a, **k: sp_state
    spotify.art_path = lambda *a, **k: ""
    h = Host()
    h.kept = {"MP3 Player": mp3} if mp3 else {}
    h._tool_alive = lambda t: True
    return mw.content(h, "nowplaying")

base = {"running": True, "hwnd": 1, "last_title": "Endless Misery", "last_artist": "Ridiculon"}
c = run(dict(base, playing=True, title="Endless Misery", artist="Ridiculon"))
check("Spotify playing: its controls", c["buttons"][1] == ("⏸", "sp_play") and "Spotify" in c["title"])
c = run(dict(base, playing=False, title="", artist=""))
check("Spotify paused: still the Spotify widget, with a play button and the song named",
      "Spotify" in c["title"] and c["buttons"][1] == ("▶", "sp_play") and c["big"] == "Endless Misery" and "paused" in c["rows"][0], c)
c = run(dict(base, playing=False, title="", artist="", last_title="", last_artist=""))
check("Spotify paused with no known song", c["big"] == "Spotify" and c["buttons"][1][1] == "sp_play")
c = run({"running": False, "playing": False, "title": "", "artist": "", "hwnd": 0, "last_title": "", "last_artist": ""})
check("Spotify not running and no MP3 Player: the MP3 Player's own widget", c["buttons"] == [("Open MP3 Player", "open")])
c = run({"running": False, "playing": False, "title": "", "artist": "", "hwnd": 0, "last_title": "", "last_artist": ""}, Tool)
check("Spotify not running: the MP3 Player's song", c["big"] == "Local" and c["buttons"][1][1] == "play")
c = run(dict(base, playing=False, title="", artist=""), Tool)
check("Spotify paused but the MP3 Player is really playing: the MP3 Player", c["big"] == "Local")
print("fails", fails)
sys.exit(1 if fails else 0)
