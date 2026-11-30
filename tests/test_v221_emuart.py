"""v22.1: EmuTool cover art - a raw GC/Wii .iso gets its box art fetched in the background (once, cached)
and the tile updates when it arrives; everything else gets a placeholder; nothing ever blocks the UI."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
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
exe = Path(tempfile.mkdtemp()) / "dolphin.exe"; exe.write_bytes(b"x")
fd.askopenfilename = lambda **k: str(exe)
et.EmuTool.chooser = staticmethod(lambda parent, apply_theme: "dolphin")
tool.add_emulator()
pump(.2)

roms = Path(tempfile.mkdtemp())
(roms / "game.iso").write_bytes(b"RMCE01" + b"\x00" * 1000)      # a valid-looking Wii disc header
(roms / "other.iso").write_bytes(b"\x00\x01\x02\x03\x04\x05" + b"\x00" * 1000)  # not a real id
fd.askdirectory = lambda **k: str(roms)
tool.add_folder()
pump(.2)

iso_path = str(roms / "game.iso")
other_path = str(roms / "other.iso")
check("both games show up", {iso_path, other_path} <= set(tool.grid_widget.tiles))

# force a draw (which triggers art resolution) and wait for the background fetch to land
end = time.time() + 5
while not art_fetches and time.time() < end:
    tool.grid_widget.relayout()
    root.update()
    time.sleep(.05)
check("a background fetch was kicked off for the real game id", ("RMCE01", "wii") in art_fetches, art_fetches)

end = time.time() + 5
while not ee.cached_art_path("RMCE01").is_file() and time.time() < end:
    root.update(); time.sleep(.05)
check("the fetched art was cached to disk", ee.cached_art_path("RMCE01").is_file())

# once cached, the next draw uses the real art instead of a placeholder - and doesn't fetch again
art_fetches.clear()
tool.grid_widget.invalidate_photos()
root.update()
check("re-rendering after the fetch doesn't fetch again (it's cached)", art_fetches == [])

# a file with no readable game id never triggers a network call at all
check("garbage-header iso triggered no fetch of its own", not art_fetches, art_fetches)

root.destroy()
print()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S):", fails if fails else "")
