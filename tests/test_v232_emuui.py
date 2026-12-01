"""v23.2: PS1 cover art in EmuTool. (v22.1 original: EmuTool cover art - a raw GC/Wii .iso gets its box art fetched in the background (once, cached)
and the tile updates when it arrives; everything else gets a placeholder; nothing ever blocks the UI."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
import tkinter.filedialog as fd
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks
from toolbox_app import emu_engine as ee
from toolbox_app.core import save_config
from toolbox_app.tools import emutool as et

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

ks.check_async = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})

lib_dir = Path(tempfile.mkdtemp())
et.EmuTool.library_factory = staticmethod(lambda: ee.Library(lib_dir))

# a tiny real PNG, so PIL can actually open the "downloaded" cover
PNG_1PX = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108020000009077"
                        "53de0000000c4944415408d763f8cfc0c00000030101002b680a910000000049454e44ae426082")

art_fetches = []
def fake_fetch(gid, console):
    art_fetches.append((gid, console))
    ee.ART_FOLDER.mkdir(parents=True, exist_ok=True)
    dest = ee.cached_art_path(gid)
    if console == "wii":                 # succeeds on the first ("wii") try
        dest.write_bytes(PNG_1PX)
        return dest
    return None
ps1_calls = []
def fake_ps1(key, serial, title):
    ps1_calls.append((key, serial, title))
    ee.ART_FOLDER.mkdir(parents=True, exist_ok=True)
    dest = ee.cached_art_path(key); dest.write_bytes(PNG_1PX); return dest
et.EmuTool.fetch_ps1_art = staticmethod(fake_ps1)
et.EmuTool.fetch_art = staticmethod(fake_fetch)

import subprocess as _sp
_sp.Popen = lambda *a, **k: None

root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)

entry = next(e for e in app.all_tools() if e["name"] == "EmuTool")
app.open_entry(entry)
pump(.4)
tool = app.tool

import tkinter.filedialog as fd
exe = Path(tempfile.mkdtemp()) / "duckstation.exe"; exe.write_bytes(b"x")
fd.askopenfilename = lambda **k: str(exe)
et.EmuTool.chooser = staticmethod(lambda parent, apply_theme: "duckstation")
tool.add_emulator()
pump(.2)


import importlib.util, types
spec = importlib.util.spec_from_file_location("t232", "/home/claude/t/test_v232_emu.py")
# reuse the disc builder from the engine test without running its checks
src2 = open("/home/claude/t/test_v232_emu.py").read()
ns = {"Path": Path}
exec(src2[src2.index("def dirrec"):src2.index("cnf = ")], ns)
make_disc = ns["make_disc"]

roms = Path(tempfile.mkdtemp())
make_disc(roms / "Crash.bin", "BOOT = cdrom:\\SCUS_949.00;1\n", 2352, 24)
(roms / "Crash.cue").write_text('FILE "Crash.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')
(roms / "Spyro (USA).chd").write_bytes(b"MComprHD" + b"\0" * 100)
fd.askdirectory = lambda **k: str(roms)
tool.add_folder(); pump(.2)
paths = set(tool.grid_widget.tiles)
check("cue and chd are listed (the bin the cue points to isn't a separate game)", str(roms / "Crash.cue") in paths and str(roms / "Spyro (USA).chd") in paths and str(roms / "Crash.bin") not in paths, paths)
end = time.time() + 5
while len(ps1_calls) < 2 and time.time() < end:
    tool.grid_widget.relayout(); root.update(); time.sleep(.05)
keys = {c[0]: c for c in ps1_calls}
check("the disc's serial was used as the cover key", any(c[1] == "SCUS-94900" for c in ps1_calls), ps1_calls)
check("the chd fell back to its title", any(c[1] is None and c[2] == "Spyro (USA)" for c in ps1_calls), ps1_calls)
check("art is cached", all(ee.cached_art_path(c[0]).is_file() for c in ps1_calls))
ps1_calls.clear(); tool.grid_widget.invalidate_photos(); root.update(); pump(.3)
check("no second download once cached", ps1_calls == [], ps1_calls)
check("nothing was asked for GameTDB", art_fetches == [], art_fetches)
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S): {fails}")
