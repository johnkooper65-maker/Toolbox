"""v23.3: a big existing DuckStation library must not freeze EmuTool."""
import os, sys, time, json, tempfile, threading
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + ("" if c else f"  {extra}"))
    if not c: fails.append(n)
from toolbox_app import emu_engine as ee, launcher
from toolbox_app.tools import emutool as et

tmp = Path(tempfile.mkdtemp())
ee.ART_FOLDER = tmp / "art"; ee.MISSING_ART_FILE = tmp / "art" / "_missing.json"
lib_dir = tmp / "lib"; lib_dir.mkdir()
roms = tmp / "roms"; roms.mkdir()
exe = tmp / "duckstation.exe"; exe.write_bytes(b"x")

# an OLD library (no "grouped" flag): 300 discs, 4 tracks each, one entry per track, plus a few that vanished
games = {}
for n in range(300):
    for t in range(1, 5):
        p = roms / f"Game {n:03d} (Track {t}).bin"; p.write_bytes(b"\0" * 64)
        games[str(p)] = {"path": str(p), "emulator": "duckstation", "title": p.stem, "folder": str(roms), "size": 64}
games[str(roms / "gone.bin")] = {"path": str(roms / "gone.bin"), "emulator": "duckstation", "title": "gone", "folder": "", "size": 5}
(lib_dir / "library.json").write_text(json.dumps({"emulators": {"duckstation": {"label": "DuckStation (PS1)", "exe": str(exe), "args": "-batch --", "exts": [".bin", ".cue"]}}, "games": games}), encoding="utf-8")

# make every disc touch painfully slow, like a sleeping network drive
slow = {"n": 0}
real_key, real_group, real_isfile = ee.ps1_art_key, ee.group_tracks, Path.is_file
def slow_key(path, title):
    slow["n"] += 1; time.sleep(0.05); return real_key(path, title)
def slow_group(paths):
    time.sleep(0.5); return real_group(paths)
ee.ps1_art_key = slow_key; ee.group_tracks = slow_group

# loading itself touches no game file
t0 = time.time(); lib = ee.Library(lib_dir, defer=True); dt = time.time() - t0
check("deferred load is instant and keeps every saved entry", dt < 1 and len(lib.games) == 1201 and lib.needs_maintenance, (dt, len(lib.games)))
plan = lib.maintenance_plan()
check("plan finds the missing file", plan["missing"] == [str(roms / "gone.bin")], plan["missing"][:3])
check("plan does not touch the library", len(lib.games) == 1201)
lib.apply_maintenance(plan)
check("applying it regroups 1200 tracks into 300 discs and drops the missing one", len(lib.games) == 300, len(lib.games))
check("and saves the 'grouped' flag", json.loads((lib_dir / "library.json").read_text())["grouped"] == ee.GROUP_VERSION)

# the tool: opening is quick even though upkeep is slow
(lib_dir / "library.json").write_text(json.dumps({"emulators": {"duckstation": {"label": "DuckStation (PS1)", "exe": str(exe), "args": "-batch --", "exts": [".bin", ".cue"]}}, "games": games}), encoding="utf-8")
PNG_1PX = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108020000009077"
                        "53de0000000c4944415408d763f8cfc0c00000030101002b680a910000000049454e44ae426082")
def fake_ps1(key, serial, title):
    time.sleep(0.05); ee.ART_FOLDER.mkdir(parents=True, exist_ok=True)
    d = ee.cached_art_path(key); d.write_bytes(PNG_1PX); return d
et.EmuTool.fetch_ps1_art = staticmethod(fake_ps1)
et.EmuTool.library_factory = staticmethod(lambda: ee.Library(lib_dir, defer=True))
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.4)
entry = next(e for e in app.all_tools() if e["name"] == "EmuTool")
t0 = time.time(); app.open_entry(entry); root.update(); dt = time.time() - t0
check("opening EmuTool returns at once", dt < 1.0, dt)
tool = app.tool

# the UI keeps answering while the upkeep + covers run: measure the longest gap between event-loop turns
tool.show_all_games()
worst, end = 0, time.time() + 6
last = time.time()
while time.time() < end:
    root.update(); now = time.time(); worst = max(worst, now - last); last = now; time.sleep(.005)
    if len(tool.library.games) == 300 and not tool._ps1_queue.qsize(): break
check("the window never stalls (longest gap < 0.4s)", worst < 0.4, worst)
pump(1.0)
check("upkeep finished: 300 discs, and the grid draws some", len(tool.library.games) == 300 and len(tool.grid_widget.tiles) > 0, (len(tool.library.games), len(tool.grid_widget.tiles)))
# scroll to draw a lot of tiles at once
for y in (0, .3, .6, 1.0):
    tool.grid_widget.yview("moveto", y); worst = 0; last = time.time()
    for _ in range(40): root.update(); now = time.time(); worst = max(worst, now - last); last = now; time.sleep(.005)
    check(f"scrolling to {y}: no stall", worst < 0.4, worst)
pump(2.0)
check("covers arrived for the discs that were drawn", sum(1 for i in tool._ps1_info.values() if i.get("file")) > 0, len(tool._ps1_info))
# a disc that raises doesn't kill the worker or the tool
ee.ps1_art_key = lambda p, t: (_ for _ in ()).throw(OSError("boom"))
g = dict(next(iter(tool.library.games.values()))); g["path"] += ".x"
tool._ps1_queue.put(g); tool._ensure_ps1_workers(); pump(.6)
check("a failing disc is survived", tool._ps1_info.get(g["path"]) == {"file": None} and tool.alive)
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S): {fails}")
