"""v22.1: MP3 player grid doesn't freeze with a big library - only the tiles on screen are actually drawn
(generated images + canvas items), and scrolling (wheel or the new scrollbar) brings the rest into view."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.tools.mp3player import TrackGrid

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

root = tk.Tk(); root.geometry("1000x700+0+0")
frame = tk.Frame(root); frame.pack(fill="both", expand=True)
grid = TrackGrid(frame, on_play=lambda p: None, on_menu=lambda p, x, y: None)
grid.pack(fill="both", expand=True)
root.update()

N = 4000
tracks = [{"path": f"/music/track{i:05d}.mp3", "title": f"Track {i}", "artist": "Nobody", "duration": 180}
         for i in range(N)]

t0 = time.time()
grid.set_items(tracks)
root.update()
elapsed = time.time() - t0
print(f"laid out {N} tracks and rendered the first screen in {elapsed:.3f}s")
check(f"a {N}-track library renders its first screen in well under a second", elapsed < 1.0, elapsed)
check("the layout was computed for every track", len(grid._layout) == N)
check("but only a small window of tiles was actually drawn", 0 < len(grid.tiles) < 80, len(grid.tiles))
check("canvas item count stays small too (not one draw per song)", len(grid.find_all()) < 400, len(grid.find_all()))

# scrolling brings new tiles into view without redrawing the whole library each time
first_window = set(grid.tiles)
grid.scroll_by(60)          # ~1200px down
root.update()
check("scrolling changes which tiles are drawn", set(grid.tiles) != first_window)
check("still only drawing a small window after scrolling", 0 < len(grid.tiles) < 80, len(grid.tiles))

# jump straight to the bottom (what the scrollbar thumb lets you do) and render stays small + correct
t1 = time.time()
grid.yview_moveto(1.0)
root.update()
elapsed2 = time.time() - t1
check("jumping to the end of a big library is still fast", elapsed2 < 1.0, elapsed2)
check("the last track is among the tiles drawn at the bottom", tracks[-1]["path"] in grid.tiles)

# a tile scrolled back into view redraws correctly (no stale/leftover canvas items) and can be clicked
grid.yview_moveto(0)
root.update()
check("scrolling back to the top shows the first track again", tracks[0]["path"] in grid.tiles)
clicked = []
grid.on_play = lambda p: clicked.append(p)
t = grid.tiles[tracks[0]["path"]]
grid.event_generate("<Button-1>", x=t["ax"] + 5, y=t["y"] + 5, warp=True)
grid.event_generate("<ButtonRelease-1>", x=t["ax"] + 5, y=t["y"] + 5)
root.update()
check("a redrawn tile is still clickable", clicked == [tracks[0]["path"]], clicked)

root.destroy()
print()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S):", fails if fails else "")
