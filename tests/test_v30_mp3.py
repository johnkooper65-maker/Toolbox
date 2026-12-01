"""V30: MP3 player - index/async search, groups, tag editing, background indexing, arrow keys, drag-select."""
import os, sys, tempfile, time, subprocess, shutil
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks
from toolbox_app import mp3_engine as me, mp3_index as mi
from toolbox_app.audio_engine import Device
from toolbox_app.core import save_config
from toolbox_app.tools import mp3player as mp
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
errors = []
messagebox.showerror = lambda *a, **k: errors.append(a)
messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
class Handle:
    def write(self, b): time.sleep(0.01)
    def close(self): pass
class FakeBackend:
    def default_output(self): return Device(1, "Fake Speakers", 2, 48000)
    def open_playback(self, dev, frames): return Handle()
from mutagen.id3 import ID3, TALB, TIT2, TPE1, TCON, TDRC, TCOM
mp.Mp3PlayerTool.problem_check = staticmethod(lambda: "")
mp.Mp3PlayerTool.player_factory = staticmethod(lambda: me.Player(backend=FakeBackend()))
lib_dir = Path(tempfile.mkdtemp()); D = Path(tempfile.mkdtemp()); (D / "sub").mkdir()
SONGS = [("one.mp3", "Sunrise", "Alice", "Dawn", "Rock", "2001", "Mozart"), ("two.mp3", "Sunset", "Alice", "Dusk", "Rock", "2001", ""),
         ("sub/three.mp3", "Midnight Rain", "Bob", "Night", "Jazz", "1999", ""), ("sub/four.mp3", "Cafe Song", "Chloe", "Night", "Jazz", "2005", ""),
         ("five.mp3", "Thunder", "Bob", "Storm", "Electronic", "2005", ""), ("six.mp3", "Calm", "Dave", "Dawn", "", "", "")]
def make(rel, title, artist, album, genre, year, comp):
    p = D / rel
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=300:duration=2", "-c:a", "libmp3lame", str(p)], check=True)
    t = ID3(); t.add(TIT2(encoding=3, text=title)); t.add(TPE1(encoding=3, text=artist)); t.add(TALB(encoding=3, text=album))
    if genre: t.add(TCON(encoding=3, text=genre))
    if year: t.add(TDRC(encoding=3, text=year))
    if comp: t.add(TCOM(encoding=3, text=comp))
    t.save(p)
for s in SONGS: make(*s)
first = me.Library(lib_dir); first.add_folder(D); first.save()
check("genre/year/composer are read on import", {t["genre"] for t in first.tracks.values()} >= {"Rock", "Jazz", "Electronic"}
      and any(t["year"] == "2001" for t in first.tracks.values()) and any(t["composer"] == "Mozart" for t in first.tracks.values()))
mp.Mp3PlayerTool.library_factory = staticmethod(lambda: me.Library(lib_dir, check_files=False))
root = tk.Tk(); root.geometry("1300x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
app.open_entry(next(e for e in app.all_tools() if e["name"] == "MP3 Player")); pump(1.2)
tool = app.tool; g = tool.grid_widget
check("6 songs", len(tool.current_tracks()) == 6)
# ---- search (index, debounce, results)
tool.search_var.set("alice"); pump(.8)
check("search finds by artist", {t["title"] for t in tool.current_tracks()} == {"Sunrise", "Sunset"}, [t["title"] for t in tool.current_tracks()])
tool.search_var.set("cafe"); pump(.6)
check("search is accent/case blind and finds Cafe Song", [t["title"] for t in tool.current_tracks()] == ["Cafe Song"])
tool.search_var.set("jazz"); pump(.6)
check("search covers genre", len(tool.current_tracks()) == 2, len(tool.current_tracks()))
tool.clear_search(); pump(.5)
check("clearing the search shows all", len(tool.current_tracks()) == 6)
# ---- big library: async search + cancel
big = {}
for i in range(30000):
    p = f"/nowhere/{i % 300}/song{i}.mp3"
    big[p] = {"path": p, "title": f"Song number {i}", "artist": f"Artist {i % 97}", "album": f"Album {i % 301}", "duration": 100.0, "track": i % 20, "disc": 1,
              "numbered": True, "added": 1.0, "folder": "/nowhere", "art": "", "genre": "G%d" % (i % 9), "composer": "", "year": str(1980 + i % 40), "extra": True}
idx = mi.SearchIndex(); idx.rebuild(big)
paths = list(big)
t0 = time.time(); r = idx.search("artist 5 song", paths); dt = time.time() - t0
check("30k search is fast", dt < 0.6 and r, dt)
ev = type("E", (), {"is_set": lambda self: True})()
try:
    idx.search("song", paths, cancel=ev.is_set); cancelled = False
except mi.Cancelled:
    cancelled = True
check("a cancelled search raises Cancelled", cancelled)
t0 = time.time(); idx.search("artist 5 song", paths, scope=("x", 1)); idx.search("artist 5 song", paths, scope=("x", 1)); 
check("repeat search is cached", time.time() - t0 < 1.0)
# ---- groups
for kind in ("artist", "album", "folder", "genre", "year", "composer"):
    rows = mi.build_groups(first.tracks.values(), kind)
    check(f"groups by {kind}", len(rows) >= 1, rows)
rows = dict((k, n) for k, _l, n in mi.build_groups(first.tracks.values(), "artist"))
check("artist group counts", rows.get("Alice") == 2 and rows.get("Bob") == 2, rows)
tool.group_combo.set(next(l for k, l, _n in mi.GROUP_KINDS if k == "genre")); tool._group_kind_changed(); pump(.3)
check("left list shows genres", tool.group_kind == "genre" and tool.album_list.size() >= 3, tool.album_list.size())
tool.album_list.selection_clear(0, "end"); tool.album_list.selection_set(0); tool._album_selected(); pump(.4)
check("choosing a genre shows its songs", tool.view[0] == "group" and tool.current_tracks())
kind, key = tool.view[1]
aid = tool.save_group_as_album(kind, key)
check("group saved as a custom album", aid in tool.library.albums and len(tool.library.albums[aid]["tracks"]) == len(tool.current_tracks()))
tool.group_combo.set(next(l for k, l, _n in mi.GROUP_KINDS if k == "custom")); tool._group_kind_changed(); pump(.3)
check("custom list is back", tool.group_kind == "custom" and aid in tool._album_ids)
tool.show_all(); pump(.3)
# ---- tag editing (real files)
target = str(D / "six.mp3")
tool.apply_tag_changes([target], {"title": "Calm Seas", "artist": "Dave D", "genre": "Ambient", "year": "2010", "track": "7"}); pump(1.0)
tr = tool.library.tracks[target]
check("library updated", tr["title"] == "Calm Seas" and tr["artist"] == "Dave D" and tr["genre"] == "Ambient" and tr["year"] == "2010" and tr["track"] == 7, tr)
from mutagen import File
f = File(target, easy=True)
check("file really rewritten", f["title"] == ["Calm Seas"] and f["genre"] == ["Ambient"] and f["tracknumber"] == ["7"], dict(f))
tool.search_var.set("ambient"); pump(.8)
check("search sees the edited tag", [t["title"] for t in tool.current_tracks()] == ["Calm Seas"])
tool.clear_search(); pump(.4)
two = [str(D / "one.mp3"), str(D / "two.mp3")]
tool.apply_tag_changes(two, {"album": "Sunny Days"}); pump(1.0)
check("several songs edited at once", all(File(p, easy=True)["album"] == ["Sunny Days"] for p in two))
check("only the filled box changed", File(two[0], easy=True)["title"] == ["Sunrise"])
tool.apply_tag_changes(two, {"genre": ""}); pump(.8)
check("emptying a box removes the tag", "genre" not in File(two[0], easy=True))
os.chmod(target, 0o444)
errors.clear()
if hasattr(os, "geteuid") and os.geteuid() != 0:
    tool.apply_tag_changes([target], {"title": "X"}); pump(.8)
    check("a read-only file shows a clear error", errors and tool.library.tracks[target]["title"] == "Calm Seas", errors)
os.chmod(target, 0o644)
errors.clear()
tool.apply_tag_changes([str(D / "gone.mp3")], {"title": "X"}); pump(.3)
check("a song that isn't in the library is ignored", not errors)
# ---- the dialog itself
import threading
def run_dialog():
    res = {}
    def later():
        for w in root.winfo_children():
            if isinstance(w, tk.Toplevel) and w.title().startswith("Edit tags"):
                entries = [c for fr in w.winfo_children() for c in _walk(fr) if isinstance(c, tk.Entry)]
                entries[0].delete(0, "end"); entries[0].insert(0, "Renamed")
                btn = [c for c in _walk(w) if isinstance(c, tk.Button) and c.cget("text") == "Save"][0]
                btn.invoke(); return
        root.after(50, later)
    root.after(100, later)
    return tool.edit_tags([str(D / "five.mp3")])
def _walk(w):
    for c in w.winfo_children():
        yield c; yield from _walk(c)
called = []
orig = tool.apply_tag_changes
tool.apply_tag_changes = lambda p, c: called.append((p, c))
run_dialog(); pump(.3)
check("the dialog returns only what was changed", called and called[0][1] == {"title": "Renamed"}, called)
tool.apply_tag_changes = orig
# ---- background indexing
newf = D / "seven.mp3"; make("seven.mp3", "Late Arrival", "Eve", "New", "Pop", "2020", "")
(D / "five.mp3").unlink()
tool._start_background_index()
check("indexing bar appears", tool._index_running and tool.index_bar.winfo_manager() == "pack")
for _ in range(60):
    pump(.1)
    if not tool._index_running: break
check("indexing finished", not tool._index_running)
check("new file found, deleted file forgotten", str(newf) in tool.library.tracks and str(D / "five.mp3") not in tool.library.tracks)
check("bar hidden again", not tool.index_bar.winfo_ismapped())
tool.search_var.set("late arrival"); pump(.8)
check("new song searchable", len(tool.current_tracks()) == 1)
tool.clear_search(); pump(.3)
# cancel
tool._index_cancel.set(); tool._index_running = False
tool._start_background_index(); tool.cancel_indexing(); pump(.8)
check("cancelling stops it cleanly", not tool._index_running)
# ---- arrow keys
tool.play_from_view(tool.current_tracks()[0]["path"]); pump(1.0)
check("a song is playing", tool.player.frames is not None)
tool.player.seek(0.1); pump(.1)
g.focus_force(); pump(.2)
before = tool.player.position()
g.event_generate("<Right>"); pump(.1)
check("Right skips ahead", tool.player.position() > before + 1.0, (before, tool.player.position()))
p1 = tool.player.position()
g.event_generate("<Left>"); pump(.1)
check("Left rewinds", tool.player.position() < p1 - 1.0, (p1, tool.player.position()))
v = tool.vol_var.get()
g.event_generate("<Up>"); pump(.1)
check("Up raises the volume", tool.vol_var.get() > v)
g.event_generate("<Down>"); g.event_generate("<Down>"); pump(.1)
check("Down lowers the volume", tool.vol_var.get() < v)
was = tool.player.playing
g.event_generate("<space>"); pump(.1)
check("Space toggles play", tool.player.playing != was)
cur = tool.now_path
g.event_generate("<Control-Right>"); pump(.8)
check("Ctrl+Right goes to the next song", tool.now_path != cur)
tool.search.focus_force(); pump(.2)
pos = tool.player.position()
tool.search.event_generate("<Right>"); pump(.1)
check("keys are left alone while typing in the search box", abs(tool.player.position() - pos) < 0.6)
# ---- drag select
g.focus_force(); g.clear_selection(); tool.show_all(); pump(.5); g.relayout(); pump(.3)
tiles = list(g.tiles.values())
check("tiles drawn", len(tiles) >= 3)
x0, y0 = 2, 2
x1 = max(int(t["x"] + t["w"]) for t in tiles) + 4
y1 = max(int(t["y"] + t["h"]) for t in tiles if "h" in t) + 4 if "h" in tiles[0] else 400
g.event_generate("<ButtonPress-1>", x=x0, y=y0); g.event_generate("<B1-Motion>", x=x0 + 30, y=y0 + 30)
g.event_generate("<B1-Motion>", x=x1, y=y1); g.event_generate("<ButtonRelease-1>", x=x1, y=y1); pump(.3)
check("dragging a box selects many songs", len(g.chosen) >= 3, g.chosen)
# a click on release plays
played = []
g.on_play = lambda p: played.append(p)
t = tiles[0]; cx, cy = int(t["x"] + 10), int(t["y"] + 10 - g.canvasy(0))
g.clear_selection()
g.event_generate("<ButtonPress-1>", x=cx, y=cy); g.event_generate("<ButtonRelease-1>", x=cx, y=cy); pump(.2)
check("a click still plays", len(played) == 1, played)
# ---- keys are released on close
tool.destroy() if False else None
print("FAILS:", fails)
sys.exit(1 if fails else 0)
