"""v22.1: EmuTool's game grid doesn't freeze with a big library either (same virtualization as the MP3
player), and GC/Wii cover art is fetched once in the background and cached, never blocking the UI."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from toolbox_app import emu_engine as ee
from toolbox_app.tools.emutool import GameGrid, _placeholder_game_art

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

root = tk.Tk(); root.geometry("1000x700+0+0")
frame = tk.Frame(root); frame.pack(fill="both", expand=True)

def dumb_resolver(game, size):
    from PIL import ImageTk
    return ImageTk.PhotoImage(_placeholder_game_art(size, "#5b4bd6"))

grid = GameGrid(frame, on_action=lambda p, z: None, on_menu=lambda p, x, y: None, art_resolver=dumb_resolver)
grid.pack(fill="both", expand=True)
root.update()

N = 3000
games = [{"path": f"/games/g{i:05d}.iso", "title": f"Game {i}", "size": 700_000_000, "emulator": "dolphin"}
        for i in range(N)]
sections = [{"label": f"Dolphin Games: {N} found (2.00 TiB)", "games": games}]

t0 = time.time()
grid.set_sections(sections)
root.update()
elapsed = time.time() - t0
print(f"laid out {N} games and rendered the first screen in {elapsed:.3f}s")
check(f"a {N}-game library renders its first screen in well under a second", elapsed < 1.0, elapsed)
check("only a small window of tiles was actually drawn", 0 < len(grid.tiles) < 60, len(grid.tiles))

grid.yview_moveto(1.0)
root.update()
check("the last game is reachable by scrolling to the end", games[-1]["path"] in grid.tiles)
check("still only a small window drawn at the bottom too", 0 < len(grid.tiles) < 60, len(grid.tiles))

# multiple sections lay out correctly and each keeps its own games
grid.yview_moveto(0)
sections2 = [
    {"label": "Wii Games: 2 found (1.00 GiB)", "games": [
        {"path": "/w/a.iso", "title": "A", "size": 500_000_000, "emulator": "dolphin"},
        {"path": "/w/b.iso", "title": "B", "size": 500_000_000, "emulator": "dolphin"},
    ]},
    {"label": "GameCube Games: 1 found (300 MiB)", "games": [
        {"path": "/g/c.iso", "title": "C", "size": 300_000_000, "emulator": "dolphin"},
    ]},
]
grid.set_sections(sections2)
root.update()
check("both section headers are shown", sum(1 for item in grid._layout if item[0] == "header") == 2)
check("all 3 games across both sections are drawn (small library, nothing virtualized away)",
     len(grid.tiles) == 3, len(grid.tiles))

root.destroy()
print()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S):", fails if fails else "")
