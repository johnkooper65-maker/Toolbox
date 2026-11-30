import os, sys, time, json, tempfile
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
tmp = Path(tempfile.mkdtemp()); ee.ART_FOLDER = tmp / "art"
lib_dir = tmp / "lib"; roms = tmp / "roms"; roms.mkdir()
lib = ee.Library(lib_dir)
lib.add_emulator("dolphin", "Dolphin (GC/Wii)", exe=str(tmp / "d.exe"), exts=[".iso"])
lib.add_emulator("snes", "Snes9x", exe=str(tmp / "s.exe"), exts=[".sfc"])
for n, e, eid in (("Mario Kart Wii", ".iso", "dolphin"), ("Metroid Prime", ".iso", "dolphin"), ("Super Metroid", ".sfc", "snes"), ("Zelda", ".sfc", "snes")):
    p = roms / (n + e); p.write_bytes(b"x" * 10); lib.add_game(eid, str(p))
lib.save()
et.EmuTool.library_factory = staticmethod(lambda: ee.Library(lib_dir))
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.4)
app.open_entry(next(e for e in app.all_tools() if e["name"] == "EmuTool")); pump(.5)
tool = app.tool; g = tool.grid_widget
tool.show_all_games(); pump(.3)
def shown(): return sorted(x["title"] for s in g.sections for x in s["games"])
check("all four games", len(shown()) == 4, shown())
tool.search_var.set("metroid"); pump(.2)
check("search finds games in both emulators", shown() == ["Metroid Prime", "Super Metroid"], shown())
check("sections with no match are hidden", len(g.sections) == 2 and all("match" in s["label"] for s in g.sections), [s["label"] for s in g.sections])
tool.search_var.set("super metroid"); pump(.2)
check("several words", shown() == ["Super Metroid"] and len(g.sections) == 1, shown())
tool.search_var.set("zz"); pump(.2)
check("no match message", not g.sections and "zz" in g.empty_text, g.empty_text)
# inside one emulator
tool.clear_search(); pump(.1)
tool.selected = "snes"; tool.refresh_games(); tool.search_var.set("zel"); pump(.2)
check("search inside one emulator", shown() == ["Zelda"], shown())
tool.search.focus_force(); root.update(); tool.search.event_generate("<Escape>"); pump(.2)
check("Esc clears it", tool.search_var.get() == "" and len(shown()) == 2)
g.focus_force(); root.update(); g.event_generate("<Control-f>"); pump(.1)
check("Ctrl+F focuses the search box", root.focus_get() is tool.search, root.focus_get())
root.destroy()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S): {fails}")
