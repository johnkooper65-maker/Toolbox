"""v22: MP3 player engine - library (import/tags/art/albums), playlist controller (shuffle/repeat), player."""
import os, sys, tempfile, time, subprocess
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import mp3_engine as me
from toolbox_app.audio_engine import Device

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

# ---------------- make two real (short, silent-ish) mp3 files with ID3 tags + cover art ----------------
import mutagen
from mutagen.id3 import ID3, APIC, TALB, TIT2, TPE1

music_dir = Path(tempfile.mkdtemp())

def make_mp3(name, freq, seconds, title, artist, album, with_art):
    path = music_dir / name
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds}",
                    "-c:a", "libmp3lame", str(path)], check=True)
    tags = ID3()
    tags.add(TIT2(encoding=3, text=title))
    tags.add(TPE1(encoding=3, text=artist))
    tags.add(TALB(encoding=3, text=album))
    if with_art:
        # a tiny valid PNG (1x1 red pixel)
        png = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108020000009077"
                            "53de0000000c4944415408d763f8cfc0c00000030101002b680a910000000049454e44ae426082")
        tags.add(APIC(encoding=3, mime="image/png", type=3, desc="cover", data=png))
    tags.save(path)
    return path

p1 = make_mp3("01 - First Song.mp3", 440, 1, "First Song", "Band A", "Album One", True)
p2 = make_mp3("02 - Second Song.mp3", 660, 1, "Second Song", "Band B", "Album Two", False)
sub = music_dir / "subfolder"; sub.mkdir()
p3 = make_mp3("subfolder/03 - Third Song.mp3", 880, 1, "Third Song", "Band A", "Album One", False)

# ---------------- tags & art ----------------
tags = me.read_tags(p1)
check("reads title", tags["title"] == "First Song", tags)
check("reads artist", tags["artist"] == "Band A", tags)
check("reads album", tags["album"] == "Album One", tags)
check("reads duration ~1s", 0.5 < tags["duration"] < 2.5, tags["duration"])

no_tag_file = music_dir / "plain.mp3"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=1",
                "-c:a", "libmp3lame", str(no_tag_file)], check=True)
tags2 = me.read_tags(no_tag_file)
check("untagged file falls back to filename", tags2["title"] == "plain", tags2)
check("untagged file has no artist", tags2["artist"] == "")

art_dest = Path(tempfile.mkdtemp()) / "art.jpg"
check("extracts embedded art", me.extract_art(p1, art_dest) is True and art_dest.is_file())
check("no art when there is none", me.extract_art(p2, Path(tempfile.mkdtemp()) / "x.jpg") is False)

# ---------------- library: import, sort, albums, remove ----------------
lib_folder = Path(tempfile.mkdtemp())
lib = me.Library(lib_folder)
added = lib.add_folder(music_dir)
check("imports every audio file under the folder", len(added) == 4, len(added))
check("library has 4 tracks", len(lib.tracks) == 4, len(lib.tracks))
check("folder remembered", str(music_dir) in lib.folders)
check("re-adding the same folder adds nothing new", len(lib.add_folder(music_dir)) == 0)
t1 = lib.tracks[str(p1)]
check("imported track has art cached on disk", bool(t1["art"]) and Path(t1["art"]).is_file())
check("imported track keeps its folder", t1["folder"] == str(music_dir))

by_alpha = [t["title"] for t in lib.all_tracks("alpha")]
check("alpha sort", by_alpha == sorted(by_alpha, key=str.lower), by_alpha)
by_artist = lib.all_tracks("artist")
check("artist sort groups same artist together", [t["artist"] for t in by_artist] == sorted(t["artist"] for t in by_artist))
by_date = lib.all_tracks("date")
check("date sort is most-recent-first", by_date[0]["added"] >= by_date[-1]["added"])

# persistence: reload from disk
lib2 = me.Library(lib_folder)
check("reloaded library has the same tracks", set(lib2.tracks) == set(lib.tracks))
check("reloaded library keeps the folder list", lib2.folders == lib.folders)

# albums
aid = lib2.create_album("My Mix")
check("album created", aid in lib2.albums and lib2.albums[aid]["name"] == "My Mix")
lib2.album_add(aid, [str(p1), str(p2), "not/a/real/path.mp3"])
check("album only keeps real tracks", lib2.albums[aid]["tracks"] == [str(p1), str(p2)])
check("album_tracks resolves to track dicts", [t["path"] for t in lib2.album_tracks(aid)] == [str(p1), str(p2)])
lib2.album_remove(aid, str(p1))
check("album_remove works", lib2.albums[aid]["tracks"] == [str(p2)])
lib2.rename_album(aid, "Renamed")
check("album renamed", lib2.albums[aid]["name"] == "Renamed")

lib3 = me.Library(lib_folder)
check("albums persist across reload", aid in lib3.albums and lib3.albums[aid]["name"] == "Renamed")

lib3.delete_album(aid)
check("album deleted", aid not in lib3.albums)

# remove a track: forgotten everywhere, art file cleaned up
aid2 = lib3.create_album("Another")
lib3.album_add(aid2, [str(p2)])
art_path = lib3.tracks[str(p1)]["art"]
lib3.remove_track(str(p1))
check("removed track gone from tracks", str(p1) not in lib3.tracks)
check("removed track's cached art deleted", not Path(art_path).exists())
lib3.remove_track(str(p2))
check("removing a track also drops it from any album", lib3.albums[aid2]["tracks"] == [])

before = len(lib3.tracks)
lib3.remove_folder(str(music_dir))
check("remove_folder drops every track imported from it", len(lib3.tracks) < before and all(
    t["folder"] != str(music_dir) for t in lib3.tracks.values()))
check("remove_folder forgets the folder itself", str(music_dir) not in lib3.folders)

# ---------------- playlist controller ----------------
pc = me.PlaylistController()
check("empty controller has no current track", pc.current() is None)
pc.set_list(["a", "b", "c"])
check("set_list starts at the first track", pc.current() == "a")
check("next advances", pc.next() == "b")
check("next advances again", pc.next() == "c")
check("manual next past the end wraps to the start (repeat off)", pc.next() == "a")
pc.set_list(["a", "b", "c"], start_path="b")
check("set_list can start on a specific track", pc.current() == "b")
check("previous wraps backwards", pc.previous() == "a")
pc.set_repeat("all")
pc.set_list(["a", "b", "c"])
pc.next(); pc.next()
check("repeat-all: natural end at the last track wraps to the first", pc.next(natural_end=True) == "a")
pc.set_repeat("off")
pc.set_list(["a", "b", "c"])
pc.next(); pc.next()
check("repeat-off: natural end at the last track stops (None)", pc.next(natural_end=True) is None)
check("current() is None once the queue has run out", pc.current() is None)
pc.set_repeat("one")
pc.set_list(["a", "b", "c"], start_path="b")
check("repeat-one: natural end replays the same track", pc.next(natural_end=True) == "b")
check("repeat-one: a manual skip still advances", pc.next(natural_end=False) == "c")
check("cycle_repeat goes one -> off", pc.cycle_repeat() == "off")
check("cycle_repeat goes off -> all", pc.cycle_repeat() == "all")
check("cycle_repeat goes all -> one", pc.cycle_repeat() == "one")

pc2 = me.PlaylistController()
pc2.set_list(["a", "b", "c", "d", "e"])
pc2.set_shuffle(True)
check("shuffle keeps the current track in place when turned on", pc2.current() == "a")
check("shuffle uses every track exactly once", sorted(pc2.order) == ["a", "b", "c", "d", "e"])
seen = set()
for _ in range(20):
    p = me.PlaylistController()
    p.set_list(["a", "b", "c", "d", "e", "f", "g", "h"])
    p.set_shuffle(True)
    seen.add(tuple(p.order))
check("shuffle actually reorders across runs (not the same order every time)", len(seen) > 1)

pc3 = me.PlaylistController()
pc3.play_at("nope")
check("play_at on an empty/unknown queue does nothing bad", pc3.current() is None)
pc3.set_list(["x", "y", "z"])
check("play_at jumps to the clicked track", pc3.play_at("z") == "z" and pc3.current() == "z")

# ---------------- player: decode, position, pause, seek, finish, errors (fake backend) ----------------
class Handle:
    """Paces writes like a real sound card would (blocks roughly as long as the chunk takes to play) -
    without that, a fake backend "plays" a whole track in a few milliseconds and pause/seek can't be tested."""
    def __init__(self):
        self.written = []
        self.closed = False
    def write(self, b):
        self.written.append(b)
        time.sleep(0.01)                      # ~1 chunk (480 frames @ 48kHz) of real time
    def close(self):
        self.closed = True

class FakeBackend:
    def __init__(self, fail_open=False):
        self.fail_open = fail_open
        self.handle = None
    def default_output(self):
        return Device(1, "Fake Speakers", 2, 48000)
    def open_playback(self, dev, frames):
        if self.fail_open:
            raise OSError("no device")
        self.handle = Handle()
        return self.handle

short_mp3 = make_mp3("short.mp3", 440, 1, "Short", "A", "B", False)
fb = FakeBackend()
player = me.Player(backend=fb)
player.load(str(short_mp3))
check("load decodes a real duration", 0.5 < player.duration < 2.5, player.duration)
check("position starts at 0", player.position() == 0)

finished = []
player.on_finished = lambda: finished.append(True)
player.play()
check("playing flag set", player.playing is True)
end = time.time() + 5
while player.playing and time.time() < end:
    time.sleep(0.05)
check("track finished on its own", finished == [True])
check("fake speakers received audio", fb.handle is not None and len(fb.handle.written) > 0)
check("output handle closed after playback", fb.handle.closed is True)

player2 = me.Player(backend=FakeBackend())
player2.load(str(short_mp3))
player2.pause()                               # starts paused (not playing) until play() is called
player2.play()
time.sleep(0.1)
player2.pause()
pos_after_pause = player2.position()
time.sleep(0.2)
check("paused playback doesn't advance", abs(player2.position() - pos_after_pause) < 0.01)
player2.seek(0.8)
check("seek moves the position", abs(player2.position() - 0.8) < 0.02)
player2.stop()
check("stop resets position to 0", player2.position() == 0)
check("stop clears playing", player2.playing is False)

errors = []
player3 = me.Player(backend=FakeBackend(fail_open=True))
player3.on_error = lambda msg: errors.append(msg)
player3.load(str(short_mp3))
player3.play()
end = time.time() + 3
while not errors and time.time() < end:
    time.sleep(0.05)
check("a backend that can't open speakers reports an error", len(errors) == 1 and "speakers" in errors[0])

vol_player = me.Player(backend=FakeBackend())
vol_player.set_volume(2.0)
check("volume is clamped to a sane max", vol_player.volume <= 1.5)
vol_player.set_volume(-1)
check("volume can't go negative", vol_player.volume == 0)

print("\nALL OK" if not fails else f"\n{len(fails)} FAILURE(S):", fails)
sys.exit(1 if fails else 0)
