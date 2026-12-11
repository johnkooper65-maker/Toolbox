"""V36: the Silly tool is a grid of picture tiles, 4 wide."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app.tools import silly as sl, silly_tiles as st
FAILS = []
def check(n, ok, x=""):
    print(("ok   " if ok else "FAIL ") + n + (" " + str(x) if x and not ok else ""))
    if not ok: FAILS.append(n)
root = tk.Tk(); root.geometry("1000x860+0+0")
def pump(t=.05):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.005)
sl.SillyTool.allow_opaque_overlay = True
tool = sl.SillyTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
tiles = tool.tiles
cols = {int(t.grid_info()["column"]) for t in tiles.values()}
rows = sorted({int(t.grid_info()["row"]) for t in tiles.values()})
check("4 columns", cols == {0, 1, 2, 3}, cols)
check("rows fill 4 at a time", len(rows) == -(-len(tiles) // 4), rows)
check("every tile has a picture (a drawn icon, not the fallback)", all(t.icon is not st._fallback for t in tiles.values()), [k for k, t in tiles.items() if t.icon is st._fallback])
check("every tile has items drawn", all(len(t.find_all()) > 8 for t in tiles.values()))
check("all the icons exist for every tile of the list", all(k in st.ICONS for k, _n, _d in sl.TILES))
t = tiles["useless"]; t.event_generate("<Button-1>", x=40, y=40); pump(.3)
check("clicking a tile opens the thing", tool.app_key == "useless")
tool.back_btn.invoke(); pump(.3)
check("Back shows the grid again", tool.app is None and "useless" in tool.tiles)
check("the name can be read and changed (the snow switch)", tool.tiles["snow"].cget("text") == "Desktop Snowfall")
tool.open_app("snow"); pump(.2)
check("snow switch relabels the tile", "ON" in tool.tiles["snow"].cget("text"))
tool.open_app("snow"); pump(.2)
print("FAILS:", FAILS); sys.exit(1 if FAILS else 0)
