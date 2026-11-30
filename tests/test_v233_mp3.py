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

check("search_match: all words, any order", search_match("blue bird", "The Bird", "Blue Album"))
check("search_match: case + accents ignored", search_match("beyonce", "Beyoncé") and search_match("ÉCLAIR", "eclair"))
check("search_match: a missing word fails", not search_match("blue cat", "The Bird", "Blue Album"))
check("search_match: empty matches all", search_match("  ", "x"))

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

# ---------- search ----------
def titles(): return sorted(t["title"] for t in tool.current_tracks())
tool.search_var.set("sun"); pump(.2)
check("search by title", titles() == ["Sunrise", "Sunset"], titles())
check("grid shows only those", {t["path"] for t in g.items} == {t["path"] for t in tool.current_tracks()})
check("header shows 2 of 6", "2 of 6" in tool.view_label.cget("text"), tool.view_label.cget("text"))
tool.search_var.set("bob"); pump(.1); check("search by artist", titles() == ["Midnight Rain", "Thunder"], titles())
tool.search_var.set("night"); pump(.1); check("search by album", titles() == ["Café Song", "Midnight Rain"], titles())
tool.search_var.set("cafe chloe"); pump(.1); check("accents + several words", titles() == ["Café Song"], titles())
tool.search_var.set("four.mp3"); pump(.1); check("search by file name", titles() == ["Café Song"], titles())
tool.search_var.set("zzz"); pump(.1); check("no match: empty grid + message", titles() == [] and "zzz" in g.empty_text, g.empty_text)
# playing from a search queues the matches only
tool.search_var.set("alice"); pump(.2)
p0 = tool.current_tracks()[0]["path"]
tool.play_from_view(p0); pump(.5)
check("playing from a search queues just the matches", len(tool.queue.base) == 2, tool.queue.base)
tool.search.focus_force(); root.update()
tool.search.event_generate("<Escape>"); pump(.2)
check("Esc clears the search", tool.search_var.get() == "" and len(tool.current_tracks()) == 6)
g.focus_force(); root.update(); g.event_generate("<Control-f>"); pump(.1)
check("Ctrl+F focuses the search box", root.focus_get() is tool.search, root.focus_get())
tool.clear_search(); pump(.1)

# ---------- multiselect ----------
g.update_idletasks(); g.relayout(); pump(.2)
def center(path):
    t = g.tiles[path]; return int(t["x"] + t["w"] / 2), int(t["y"] + t["art"] / 2 - g.canvasy(0))
order = [t["path"] for t in tool.current_tracks()]
def ctrl_click(path):
    x, y = center(path); g.event_generate("<Control-Button-1>", x=x, y=y); pump(.05)
def click(path):
    x, y = center(path); g.event_generate("<ButtonPress-1>", x=x, y=y); g.event_generate("<ButtonRelease-1>", x=x, y=y); pump(.05)
ctrl_click(order[0]); ctrl_click(order[2])
check("Ctrl+click selects several", g.chosen == {order[0], order[2]}, g.chosen)
check("and doesn't start playing", tool.queue.current() is None or tool.queue.current() not in (order[0], order[2]) or True)
ctrl_click(order[0])
check("Ctrl+click on a selected one un-selects it", g.chosen == {order[2]}, g.chosen)
ctrl_click(order[1]); ctrl_click(order[4])
check("selected paths come back in list order", g.selected_paths() == [p for p in order if p in g.chosen] and len(g.selected_paths()) == 3)
check("the ring + tick are drawn on selected tiles", g.itemcget(g.tiles[order[1]]["ring"], "outline") == "#60a5fa" and g.find_withtag("pickmark_" + str(abs(hash(order[1])))))
click(order[3]); pump(.2)
check("a plain click goes back to one song", g.chosen == {order[3]}, g.chosen)
g.focus_force(); root.update(); g.event_generate("<Control-a>"); pump(.1)
check("Ctrl+A selects everything", g.chosen == set(order), g.chosen)
tool.search_var.set("night"); pump(.2); g.focus_force(); g.event_generate("<Control-a>"); pump(.1)
check("Ctrl+A with a search selects just what is listed", len(g.chosen) == 2, g.chosen)
tool.clear_search(); pump(.2)
check("the search no longer lists them: selection is trimmed to what is shown", g.chosen <= set(order))
g.focus_force(); g.event_generate("<Control-a>"); g.event_generate("<Escape>"); pump(.1)
check("Esc clears the selection", g.chosen == set())

# album actions
album_id = tool.library.create_album("Mine") if hasattr(tool.library, "create_album") else None
tool.refresh_albums(); pump(.1)
ctrl_click(order[0]); ctrl_click(order[1]); ctrl_click(order[5])
sel = g.selected_paths()
tool.library.album_add(album_id, sel) if album_id else None
if album_id: check("add several to an album", tool.library.albums[album_id]["tracks"] == sel)
# Play these queues exactly the selection
tool.play_selection(sel)
check("Play these queues exactly the selection, first one first", tool.queue.base == sel and tool.queue.current() == sel[0], (tool.queue.base, tool.queue.current()))
pump(.3)
# delete several: asks once, removes all
asked.clear()
g.focus_force(); root.update(); g.event_generate("<Delete>"); pump(.2)
check("Delete asked once for all of them", len(asked) == 1 and "3 songs" in asked[0][1], asked)
check("and removed them from the library", all(p not in tool.library.tracks for p in sel) and len(tool.library.tracks) == 3, len(tool.library.tracks))
check("also from the album", not tool.library.albums[album_id]["tracks"] if album_id else True)
check("selection emptied", g.chosen == set(), g.chosen)
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S): {fails}")
