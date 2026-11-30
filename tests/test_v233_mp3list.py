"""v23.3: MP3 Player search bar + Ctrl+click / Ctrl+A multiselect."""
import os, sys, tempfile, time, subprocess
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks
from toolbox_app import mp3_engine as me
from toolbox_app.audio_engine import Device
from toolbox_app.core import save_config, search_match
from toolbox_app.tools import mp3player as mp
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
asked = []
messagebox.showinfo = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: (asked.append(a), True)[1]
save_config({"keys_prompt_done": True, "settings": {"intro": False}})

class Handle:
    def write(self, b): time.sleep(0.01)
    def close(self): pass
class FakeBackend:
    def default_output(self): return Device(1, "Fake Speakers", 2, 48000)
    def open_playback(self, dev, frames): return Handle()
from mutagen.id3 import ID3, TALB, TIT2, TPE1
mp.Mp3PlayerTool.problem_check = staticmethod(lambda: "")
mp.Mp3PlayerTool.player_factory = staticmethod(lambda: me.Player(backend=FakeBackend()))
lib_dir = Path(tempfile.mkdtemp()); D = Path(tempfile.mkdtemp())
SONGS = [("one.mp3", "Sunrise", "Alice", "Dawn"), ("two.mp3", "Sunset", "Alice", "Dusk"), ("three.mp3", "Midnight Rain", "Bob", "Night"),
         ("four.mp3", "Café Song", "Chloé", "Night"), ("five.mp3", "Thunder", "Bob", "Storm"), ("six.mp3", "Calm", "Dave", "Dawn")]
for n, title, artist, album in SONGS:
    p = D / n
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=300:duration=0.3", "-c:a", "libmp3lame", str(p)], check=True)
    t = ID3(); t.add(TIT2(encoding=3, text=title)); t.add(TPE1(encoding=3, text=artist)); t.add(TALB(encoding=3, text=album)); t.save(p)
first = me.Library(lib_dir); first.add_folder(D)
first.create_album("Mine") if hasattr(first, "create_album") else None
mp.Mp3PlayerTool.library_factory = staticmethod(lambda: me.Library(lib_dir))
root = tk.Tk(); root.geometry("1300x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
app.open_entry(next(e for e in app.all_tools() if e["name"] == "MP3 Player")); pump(1.0)
tool = app.tool; g = tool.grid_widget
check("6 songs", len(tool.current_tracks()) == 6)
order = [t["path"] for t in tool.current_tracks()]
# ---- list layout + zoom
check("starts as grid", not g.listing and "List" in tool.layout_btn.cget("text"))
tool.toggle_layout(); pump(1.2)
check("list on", g.listing and "Grid" in tool.layout_btn.cget("text"))
from toolbox_app.core import load_config
check("saved", load_config().get("mp3player", {}).get("layout") == "list", load_config().get("mp3player"))
g.relayout(); pump(.2)
xs = {t["x"] for t in g.tiles.values()}
check("one column of wide rows", len(xs) == 1 and all(t["w"] > 400 for t in g.tiles.values()), xs)
h0 = next(iter(g.tiles.values()))["h"]; z0 = g.zoom
g.event_generate("<Control-MouseWheel>", delta=120, x=40, y=40); pump(.2)
check("Ctrl+wheel zooms in", g.zoom > z0 and next(iter(g.tiles.values()))["h"] > h0, g.zoom)
check("zoom saved", abs(load_config()["mp3player"]["zoom"] - g.zoom) < 1e-6)
for _ in range(40): g.event_generate("<Control-Button-4>", x=40, y=40)
pump(.2); check("zoom cap", g.zoom == g.ZOOM_MAX, g.zoom)
g.set_zoom(1.0)
# click a row plays it
t = g.tiles[order[1]]; x = int(t["x"] + 30); y = int(t["y"] + t["h"] / 2 - g.canvasy(0))
played = []; tool.play_from_view = lambda p: played.append(p); g.on_play = tool.play_from_view
g.event_generate("<ButtonPress-1>", x=x, y=y); g.event_generate("<ButtonRelease-1>", x=x, y=y); pump(.1)
check("clicking a row plays it", played == [order[1]], played)
tool.toggle_layout(); pump(1.2); g.relayout(); pump(.2)
check("back to grid", not g.listing and len({t["x"] for t in g.tiles.values()}) > 1)
# ---- delete menus
menus = []
mp.popup = lambda m, x, y: menus.append(m)
def labels(m): return [m.entrycget(i, "label") for i in range(m.index("end") + 1) if m.type(i) == "command"]
tool._track_menu(order[0], 5, 5)
check("single menu has both new items", "Delete from Toolbox (keeps it on PC)" in labels(menus[-1]) and "Delete from PC" in labels(menus[-1]), labels(menus[-1]))
check("the old Remove from library is replaced", "Remove from library" not in labels(menus[-1]))
tool._tracks_menu(order[:2], 5, 5)
check("multi menu has both new items", "Delete from PC" in labels(menus[-1]) and "Delete from Toolbox (keeps them on PC)" in labels(menus[-1]), labels(menus[-1]))
# delete from toolbox keeps files
tool.delete_from_toolbox([order[0]]); pump(.2)
check("gone from the library, file stays", order[0] not in tool.library.tracks and os.path.exists(order[0]))
# delete from PC: double confirm
asked.clear(); answers = [True, False]
messagebox.askyesno = lambda *a, **k: (asked.append(a[0]), answers.pop(0))[1]
r = tool.delete_from_pc([order[1]])
check("asked twice, second No cancels", len(asked) == 2 and r == [] and os.path.exists(order[1]) and order[1] in tool.library.tracks, asked)
asked.clear(); answers = [False]
tool.delete_from_pc([order[1]])
check("first No cancels", len(asked) == 1 and os.path.exists(order[1]))
asked.clear(); answers = [True, True]
r = tool.delete_from_pc(order[1:3]); pump(.2)
check("Yes+Yes: files and entries gone", r == order[1:3] and not any(os.path.exists(p) for p in order[1:3]) and not any(p in tool.library.tracks for p in order[1:3]), r)
check("the rest untouched", all(os.path.exists(p) for p in order[3:]) and len(tool.current_tracks()) == 3)
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S): {fails}")
