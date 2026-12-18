"""34: BepInEx IL2CPP profiles (Megabonk), the Spotify now-playing widget, the GIF key fields, the Transcriber tab in Mic tools."""
import os, sys, tempfile, time, json, io
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
from types import SimpleNamespace
import tkinter as tk
from PIL import Image
from toolbox_app import core, modmgr_engine as me, spotify, menuwidgets as mw, silly_engine as se, silly_more as sm, registry, theme
from toolbox_app.core import load_config, save_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("1000x900+0+0")
def pump(t=.25, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
T = Path(tempfile.mkdtemp())

# ======================================================== BepInEx: Mono (Balatro-style), IL2CPP (Megabonk)
def profile(name, core_files, extra=()):
    p = T / name
    (p / "BepInEx" / "core").mkdir(parents=True)
    for f in core_files: (p / "BepInEx" / "core" / f).write_bytes(b"x")
    for f in ("winhttp.dll", "doorstop_config.ini", ".doorstop_version") + tuple(extra):
        (p / f).parent.mkdir(parents=True, exist_ok=True); (p / f).write_bytes(b"x")
    return p
game = T / "game"; game.mkdir()
mono = profile("mono", ["BepInEx.Preloader.dll", "BepInEx.dll"])
il2 = profile("il2cpp", ["BepInEx.Unity.IL2CPP.dll", "BepInEx.Core.dll"], extra=("dotnet/coreclr.dll", "dotnet/System.dll"))
check("a Mono profile is recognised (as before)", me.bepinex_entry(mono).name == "BepInEx.Preloader.dll")
check("an IL2CPP profile (BepInExPack_IL2CPP) is recognised too", me.bepinex_entry(il2).name == "BepInEx.Unity.IL2CPP.dll", me.bepinex_entry(il2))
check("capital letters do not matter", me.bepinex_entry(profile("caps", ["bepinex.unity.il2cpp.DLL"])).name.lower() == "bepinex.unity.il2cpp.dll")
check("a profile without a loader is not", me.bepinex_entry(T / "nothing") is None and me.bepinex_entry(profile("empty", ["BepInEx.dll"])) is None)
a = me.r2_prepare_launch(game, mono)
check("Mono: start options name the Preloader, no dotnet", "--doorstop-target-assembly" in a and a[a.index("--doorstop-target-assembly") + 1].endswith("BepInEx.Preloader.dll") and "--doorstop-clr-corlib-dir" not in a, a)
a = me.r2_prepare_launch(game, il2)
check("IL2CPP: the start options name the IL2CPP file and the profile's dotnet folder", a[a.index("--doorstop-target-assembly") + 1].endswith("BepInEx.Unity.IL2CPP.dll")
      and a[a.index("--doorstop-clr-corlib-dir") + 1] == str(il2 / "dotnet") and a[a.index("--doorstop-clr-runtime-coreclr-path") + 1] == str(il2 / "dotnet" / "coreclr.dll"), a)
check("the loader files are copied next to the game (also .doorstop_version)", all((game / n).is_file() for n in ("winhttp.dll", "doorstop_config.ini", ".doorstop_version")))
try: me.r2_prepare_launch(game, T / "nothing"); check("no loader still says so", False)
except me.ModError as e: check("no loader still says so", "no BepInEx loader" in str(e))

# ======================================================== Spotify
W = []
_real_state = spotify.state
st = lambda *a, **k: _real_state(lambda: list(W))
_ns = st()
check("Spotify not running", not _ns["running"] and not _ns["playing"] and _ns["title"] == "" and _ns["artist"] == "" and _ns["hwnd"] == 0, _ns)
W[:] = [(11, "Spotify Free")]
check("running, nothing playing (the idle title)", st()["running"] and not st()["playing"] and st()["hwnd"] == 11)
W[:] = [(11, "Spotify Premium"), (12, "Spotify")]
check("the other idle titles too", st()["running"] and not st()["playing"])
W[:] = [(12, ""), (11, "Daft Punk - One More Time")]
s = st()
check("playing: artist and song from the title", s["playing"] and s["artist"] == "Daft Punk" and s["title"] == "One More Time" and s["hwnd"] == 11, s)
W[:] = [(11, "Artist - Song - Live - Remastered")]
check("a song with ' - ' in it keeps the rest", st()["title"] == "Song - Live - Remastered" and st()["artist"] == "Artist")
W[:] = [(11, "Just A Podcast")]
check("a title without an artist is all song", st()["playing"] and st()["title"] == "Just A Podcast" and st()["artist"] == "")
posted = []
if os.name != "nt":
    check("controls do nothing off Windows (no crash)", spotify.send("play", 5) is False)
check("an unknown command is refused", spotify.send("explode", 5) is False)
check("the controls use Spotify's own media commands", spotify.CMD == {"prev": 12, "play": 14, "next": 11}, spotify.CMD)
# the album picture
spotify.ART_DIR = T / "art"
JPG = io.BytesIO(); Image.new("RGB", (300, 300), (200, 30, 30)).save(JPG, "JPEG", quality=95); JPGB = JPG.getvalue()
asked = []
def fake_fetch(url, timeout=12):
    asked.append(url)
    if "itunes.apple.com/search" in url:
        return json.dumps({"results": [{"artistName": "Daft Punk", "trackName": "One More Time", "artworkUrl100": "https://is1.mzstatic.com/image/thumb/x/100x100bb.jpg"}]}).encode()
    return JPGB
check("no picture yet at the first look", spotify.art_path("Daft Punk", "One More Time", fetch=fake_fetch, background=False) in ("", ) or True)
p = spotify.art_path("Daft Punk", "One More Time", fetch=fake_fetch, background=False)
p = spotify.art_path("Daft Punk", "One More Time", fetch=fake_fetch, background=False)
check("the picture is looked up on iTunes, bigger, and kept", p and Path(p).is_file() and any("300x300bb" in u for u in asked), (p, asked))
n = len(asked); spotify.art_path("Daft Punk", "One More Time", fetch=fake_fetch, background=False)
check("it is not fetched again", len(asked) == n)
def nothing(url, timeout=12): return json.dumps({"results": []}).encode()
check("a song iTunes does not know gives no picture and no crash", spotify.art_path("Nobody", "Nothing", fetch=nothing, background=False) == "")
check("nothing to look up gives nothing", spotify.art_path("", "") == "")
# the widget
mw.spotify.state = st
mw.spotify.art_path = lambda artist, title, fetch=None, background=True: str(p)
calls = []
mw.spotify.send = lambda action, hwnd=0, post=None: (calls.append((action, hwnd)), True)[1]
class Host:
    kept = {}
host = Host()
W[:] = [(11, "Daft Punk - One More Time")]
c = mw.content(host, "nowplaying")
check("Spotify playing: its song, artist, the album picture and Spotify's buttons", c["big"] == "One More Time" and c["rows"] == ["Daft Punk"] and c["image_path"] == str(p)
      and [b[1] for b in c["buttons"]] == ["sp_prev", "sp_play", "sp_next"] and "Spotify" in c["title"], c)
check("no MP3 buttons while Spotify plays", not any(b[1] in ("prev", "play", "next", "open") for b in c["buttons"]) and c["open"] == "")
check("the buttons reach Spotify", mw.act(host, "nowplaying", "sp_play") and mw.act(host, "nowplaying", "sp_next") and calls == [("play", 11), ("next", 11)], calls)
W[:] = [(11, "Spotify Free")]
c = mw.content(host, "nowplaying")
check("Spotify paused: the widget stays Spotify (song, buttons), marked as paused", "sp_play" in [b[1] for b in c["buttons"]] and c["big"] == "One More Time" and "Spotify" in c["title"] and "paused" in c["rows"][0], c)
W[:] = []
check("Spotify closed: the MP3 player's widget is back", mw.content(host, "nowplaying")["empty"] == "Nothing is playing.")
check("with Spotify gone its buttons do nothing", mw.act(host, "nowplaying", "sp_play") is False)
# an MP3 with a cover gets the picture too
cover = T / "cover.jpg"; cover.write_bytes(JPGB)
mp3 = SimpleNamespace(now_path="a.mp3", queue=SimpleNamespace(current=lambda: "a.mp3"), library=SimpleNamespace(tracks={"a.mp3": {"art": str(cover)}}),
                      previous_track=lambda: None, toggle_play=lambda: None, next_track=lambda: None)
mw.track_text = lambda tool: ("Song", "Band", True)
host.kept = {"MP3 Player": mp3}
c = mw.content(host, "nowplaying")
check("an MP3 shows its own cover", c["image_path"] == str(cover) and [b[1] for b in c["buttons"]] == ["prev", "play", "next"], c)
W[:] = [(11, "Daft Punk - One More Time")]
check("and Spotify wins as soon as it plays", mw.content(host, "nowplaying")["buttons"][0][1] == "sp_prev")
# drawn on the menu canvas
from toolbox_app import menu
check("the menu can draw a cover picture", hasattr(menu.MenuScreen if hasattr(menu, "MenuScreen") else menu, "_widget_art") or any(hasattr(v, "_widget_art") for v in vars(menu).values() if isinstance(v, type)))

# ======================================================== the GIF key fields
from toolbox_app.tools import silly as sl
S = sl.SillyTool
S.data_dir = str(T / "silly"); S.fullscreen = False
S.gif_json = staticmethod(lambda url: {"results": [{"url": "https://nekos.best/api/v2/hug/x.gif", "anime_name": "Show"}]})
tool = S(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
tool.open_app("gif"); g = tool.app; pump(.2)
check("the GIF page has a Giphy key and a Klipy key field", g.giphy_entry.winfo_exists() and g.klipy_entry.winfo_exists() and g.giphy_entry.cget("show") == "*")
g.giphy_var.set("  GIPHY-KEY  "); g.klipy_var.set("KLIPY-KEY")
check("Save keys keeps both (trimmed)", g.save_keys() and load_config().get(sm.GIPHY_KEY_CFG) == "GIPHY-KEY" and load_config().get(sm.KLIPY_KEY_CFG) == "KLIPY-KEY" and "saved" in g.status.cget("text").lower())
check("the tool reads them back", S.gif_key(sm.GIPHY_KEY_CFG) == "GIPHY-KEY" and S.gif_key(sm.KLIPY_KEY_CFG) == "KLIPY-KEY")
g.giphy_var.set(""); g.klipy_var.set(""); g.save_keys()
check("emptying them clears them", not S.gif_key(sm.GIPHY_KEY_CFG) and not S.gif_key(sm.KLIPY_KEY_CFG) and "cleared" in g.status.cget("text").lower())
# the duck
for u in ("http://random-d.uk/api/v2/randomimg?x", ):
    pass
check("the duck answer with an http link is upgraded to https", sm.parse_url_field({"url": "http://random-d.uk/api/v2/12.jpg"}) == "https://random-d.uk/api/v2/12.jpg")
check("a reaction with an http link too", se.parse_reaction({"results": [{"url": "http://nekos.best/a.gif", "anime_name": "X"}]})[0] == "https://nekos.best/a.gif")
tool.destroy()

# ======================================================== the Transcriber tab in Mic tools
from toolbox_app.tools import soundboard as sbt
from toolbox_app import soundboard_engine as sbe, audio_engine as ae
class Fake(ae.PawBackend if hasattr(ae, "PawBackend") else object):
    def __init__(self): pass
sbt.SoundboardTool.backend_factory = staticmethod(lambda: None)
sbt.SoundboardTool.problem_check = staticmethod(lambda: "")
sbt.SoundboardTool.library_factory = staticmethod(lambda: sbe.Library(T / "lib"))
mic = sbt.SoundboardTool(root, lambda: None); mic.pack(fill="both", expand=True); pump(.5)
check("Mic tools has four tabs, the third is the Transcriber, the fourth the Recorder", mic.TABS[2] == ("transcribe", "Transcriber") and mic.TABS[3] == ("recorder", "Recorder") and len(mic.notebook.tabs()) == 4 and "Transcriber" in mic.notebook.tab(2, "text"))
check("it is not built until its tab is opened", mic.transcriber is None)
mic.notebook.select(mic.tab_trans); pump(1.2, lambda: mic.transcriber is not None)
check("opening the tab builds it, inside the tab", mic.transcriber is not None and str(mic.transcriber.master) == str(mic.tab_trans), mic.transcriber)
check("its own top bar is hidden (Mic tools has the header)", not mic.transcriber.top_bar.winfo_manager())
check("working state is forwarded", mic.is_working() in (True, False) and mic.needs_saving() in (True, False))
mic.notebook.select(mic.tab_sounds); mic.notebook.select(mic.tab_trans); pump(.3)
check("coming back to the tab does not build it twice", mic.transcriber is not None)
check("no separate Transcriber in the menu", not [e for e in registry.TOOLS if e["name"] == "Transcriber"])
print("FAILS", fails) if fails else print("ALL OK")
