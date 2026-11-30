"""v22: MP3 player tool UI - grid, import, albums, transport controls, context menu, playback (fake backend)."""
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
from toolbox_app.core import save_config
from toolbox_app.tools import mp3player as mp

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

ks.check_async = lambda *a, **k: None
errors_shown = []
messagebox.showinfo = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: errors_shown.append(a)
messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})

# ---- a fake, hardware-free backend so playback actually "plays" in this test ----
class Handle:
    """Paces writes like a real sound card would, so a 1-second test clip takes about a second to "play"
    and mid-playback state (pause, seek, which track is current) can actually be observed and tested."""
    def __init__(self):
        self.written = []
    def write(self, b):
        self.written.append(b)
        time.sleep(0.01)                      # ~1 chunk (480 frames @ 48kHz) of real time
    def close(self): pass

class FakeBackend:
    def default_output(self): return Device(1, "Fake Speakers", 2, 48000)
    def open_playback(self, dev, frames): return Handle()

mp.Mp3PlayerTool.problem_check = staticmethod(lambda: "")
mp.Mp3PlayerTool.player_factory = staticmethod(lambda: me.Player(backend=FakeBackend()))
lib_dir = Path(tempfile.mkdtemp())
mp.Mp3PlayerTool.library_factory = staticmethod(lambda: me.Library(lib_dir))

root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)

entry = next(e for e in app.all_tools() if e["name"] == "MP3 Player")
app.open_entry(entry)
pump(.4)
tool = app.tool
check("no sound-system warning shown", not tool.problem)
check("starts on the All songs view", tool.view == ("all", None))
check("empty library shows no tiles", len(tool.grid_widget.items) == 0)

# ---- make some real audio files and import a folder ----
music_dir = Path(tempfile.mkdtemp())
def make_song(name, freq, seconds=1):
    path = music_dir / name
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds}",
                    "-c:a", "libmp3lame", str(path)], check=True)
    return path

s1 = make_song("Alpha.mp3", 440)
s2 = make_song("Beta.mp3", 550)
s3 = make_song("Gamma.mp3", 660)

tool.library.add_folder(music_dir)                 # import directly (threaded import tested separately below)
tool.refresh_grid()
tool.refresh_folders()
pump(.2)
check("tiles appear after importing a folder", len(tool.grid_widget.items) == 3, len(tool.grid_widget.items))
check("imported folder is listed in the sidebar", tool.folder_list.size() == 1)

# threaded "Add files" path (exercises the background-thread + message-queue import)
s4 = make_song("Delta.mp3", 770)
import tkinter.filedialog as fd
fd.askopenfilenames = lambda **k: (str(s4),)
tool.add_files()
end = time.time() + 5
while len(tool.library.tracks) < 4 and time.time() < end:
    root.update(); time.sleep(.05)
pump(.3)
check("Add files imports in the background and refreshes the grid", len(tool.grid_widget.items) == 4,
     len(tool.grid_widget.items))

# ---- sorting ----
tool.sort_var.set("Title (A-Z)")
tool._sort_changed()
pump(.1)
titles = [t["title"] for t in tool.grid_widget.items]
check("sorting by title re-sorts the grid", titles == sorted(titles, key=str.lower), titles)

# ---- albums ----
mp.ask_name = lambda *a, **k: "Favorites"
tool.new_album()
pump(.2)
check("new album appears in the sidebar", tool.album_list.get(0, "end") == ("Favorites",))
check("switched to the new (empty) album view", tool.view[0] == "album" and len(tool.grid_widget.items) == 0)
aid = tool.view[1]
path1 = next(t["path"] for t in tool.library.tracks.values() if t["title"] == "Alpha")
tool.library.album_add(aid, [path1])
tool.refresh_grid()
pump(.1)
check("track added to the album shows up", len(tool.grid_widget.items) == 1 and tool.grid_widget.items[0]["path"] == path1)

mp.ask_name = lambda *a, **k: "Favs renamed"
tool.rename_album(aid)
check("album renamed", tool.library.albums[aid]["name"] == "Favs renamed")

tool.show_all()
pump(.1)
check("All songs view is back to all 4 tracks", len(tool.grid_widget.items) == 4)

tool.delete_album(aid)
check("album removed from the library", aid not in tool.library.albums)
check("album removed from the sidebar", tool.album_list.size() == 0)

# ---- playback: click a tile to play, pause/resume, seek, next/previous, shuffle, repeat ----
all_paths = [t["path"] for t in tool.library.all_tracks(tool.sort)]
tool.play_from_view(all_paths[0])
end = time.time() + 5
while tool.player.loaded_path is None and time.time() < end:
    root.update(); time.sleep(.05)
pump(.3)
check("clicking a track loads and plays it", tool.player.loaded_path == all_paths[0], tool.player.loaded_path)
check("now-playing title is shown", tool.now_title.cget("text") != "Nothing playing")
check("play button shows pause once playing", tool.play_btn.cget("text") == "⏸")
check("the playing tile is marked on the grid", tool.grid_widget.now_playing == all_paths[0])

tool.toggle_play()
pump(.1)
check("toggle_play pauses", tool.player.playing is False)
check("play button shows play again", tool.play_btn.cget("text") == "▶")
tool.toggle_play()
pump(.1)
check("toggle_play resumes", tool.player.playing is True)

tool.player.seek(0.5)
pump(.1)
check("seek moved the position", tool.player.position() > 0.3)

tool.next_track()
end = time.time() + 5
while tool.player.loaded_path == all_paths[0] and time.time() < end:
    root.update(); time.sleep(.05)
pump(.2)
check("next_track advances the queue", tool.player.loaded_path == all_paths[1], tool.player.loaded_path)
tool.previous_track()
end = time.time() + 5
while tool.player.loaded_path == all_paths[1] and time.time() < end:
    root.update(); time.sleep(.05)
check("previous_track goes back", tool.player.loaded_path == all_paths[0], tool.player.loaded_path)

tool.toggle_shuffle()
check("shuffle toggled on", tool.queue.shuffle is True)
check("shuffle button looks pressed", tool.shuffle_btn.cget("relief") == "sunken")
tool.toggle_shuffle()
check("shuffle toggled back off", tool.queue.shuffle is False)

check("repeat starts off", tool.queue.repeat == "off")
tool.cycle_repeat()
check("repeat cycles to all", tool.queue.repeat == "all")
tool.cycle_repeat()
check("repeat cycles to one", tool.queue.repeat == "one")
check("repeat-one shows the single-track icon", tool.repeat_btn.cget("text") == "\U0001F502")

# volume + persistence into settings-style config
tool.vol_var.set(40)
tool._volume_changed()
check("volume control reaches the player", abs(tool.player.volume - 0.4) < 0.01)
from toolbox_app.core import load_config
check("volume/shuffle/repeat saved to config", load_config().get(mp.CONFIG_KEY, {}).get("repeat") == "one")

# ---- auto-advance when a track finishes naturally ----
while tool.queue.repeat != "off":                             # cycle back to "off" regardless of start point
    tool.cycle_repeat()
tool.queue.set_list(all_paths, start_path=all_paths[-1])     # last track: nothing to auto-advance to
tool._load_and_play(tool.queue.current())
end = time.time() + 5
# Wait for the real "started" message to be delivered (not just loaded_path set) so it can't land
# AFTER our synthetic "finished" message below and stomp now_playing back to a real path.
while tool.grid_widget.now_playing != all_paths[-1] and time.time() < end:
    root.update(); time.sleep(.05)
tool.handle_message(("finished",))
pump(.1)
check("finishing the last track with repeat off clears now-playing", tool.grid_widget.now_playing is None)

# ---- remove from library / remove folder ----
tool.library.remove_track(all_paths[0])
tool.refresh_grid()
pump(.1)
check("removed track no longer appears", all(t["path"] != all_paths[0] for t in tool.grid_widget.items))

tool.library.remove_folder(str(music_dir))
tool.refresh_grid(); tool.refresh_folders()
pump(.1)
# Delta.mp3 was added individually (via "Add files", not folder import) so it isn't touched by remove_folder
check("removing the imported folder clears its songs (but not individually-added ones)",
     len(tool.library.tracks) == 1 and next(iter(tool.library.tracks.values()))["title"] == "Delta",
     list(tool.library.tracks))
check("folder list is empty again", tool.folder_list.size() == 0)

app.show_menu()
pump(.2)
print("errors shown during the run:", errors_shown)
check("no unexpected error dialogs popped up", errors_shown == [], errors_shown)

print("\nALL OK" if not fails else f"\n{len(fails)} FAILURE(S):", fails)
sys.exit(1 if fails else 0)
