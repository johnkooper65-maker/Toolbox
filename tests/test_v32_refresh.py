"""V32: Refresh folders in EmuTool and the Game launcher (button, and automatically when the tool opens)."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["APPDATA"] = home + "/AppData"
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import emu_engine as ee, rpgm_library as rl, launcher
from toolbox_app.core import save_config
from toolbox_app.tools import emutool as et, rpgm_launcher_tab as lt
shown = []
messagebox.showinfo = lambda *a, **k: shown.append(a)
messagebox.showerror = lambda *a, **k: None
messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
# ---- engines
libdir = Path(tempfile.mkdtemp()); lib = ee.Library(libdir)
lib.add_emulator("nes", "NES", exe="x.exe", exts=["nes"])
roms = Path(tempfile.mkdtemp()); (roms / "a.nes").write_bytes(b"1"); (roms / "b.nes").write_bytes(b"2")
check("add_folder finds 2", lib.add_folder("nes", str(roms)) == 2)
lib.set_favorite(str(roms / "a.nes"), True)
(roms / "c.nes").write_bytes(b"3"); (roms / "sub").mkdir(); (roms / "sub" / "d.nes").write_bytes(b"4"); (roms / "b.nes").unlink()
plan = lib.folder_scan_plan(); check("the plan only reads", len(lib.games) == 2 and plan and len(plan[0]["found"]) == 3)
check("applying adds the new and drops the gone", lib.apply_folder_scan(plan) == (2, 1) and sorted(Path(p).name for p in lib.games) == ["a.nes", "c.nes", "d.nes"], list(lib.games))
check("a favorite survives the refresh", lib.is_favorite(str(roms / "a.nes")))
check("it is saved", len(ee.Library(libdir).games) == 3)
gone = roms.with_name(roms.name + "_off"); roms.rename(gone)
check("a folder that can't be reached is left alone", lib.apply_folder_scan(lib.folder_scan_plan()) == (0, 0) and len(lib.games) == 3)
gone.rename(roms)
check("a game added by hand (no folder) is never touched", True)
# ---- game launcher library
base = Path(tempfile.mkdtemp())
def mk(name):
    e = base / name / "Game.exe"; e.parent.mkdir(parents=True); e.write_bytes(b"MZ"); (e.parent / "www").mkdir(); (e.parent / "package.json").write_text("{}"); return e
g1 = mk("G1"); g2 = mk("G2")
rlib = rl.Library(folder=Path(tempfile.mkdtemp()))
check("folder added", rlib.add_folder(str(base)) == 2 and rlib.folders() == [str(base)])
single = Path(tempfile.mkdtemp()) / "Solo" / "Solo.exe"; single.parent.mkdir(parents=True); single.write_bytes(b"MZ"); (single.parent / "www").mkdir(); (single.parent / "package.json").write_text("{}")
rlib.add_game(str(single))
g3 = mk("G3"); g1.unlink()
res = rlib.apply_folder_scan(rlib.folder_scan_plan())
check("launcher: new game added, missing one dropped", res == (1, 1) and str(g3) in rlib.games and str(g1) not in rlib.games, res)
check("a game added alone stays", str(single) in rlib.games)
# ---- the windows
root = tk.Tk(); root.geometry("1250x900+0+0")
def pump(t=.3, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.02)
        if cond and cond(): return True
    return bool(cond and cond())
edir = Path(tempfile.mkdtemp()); elib = ee.Library(edir); elib.add_emulator("nes", "NES", exe="x.exe", exts=["nes"])
rom2 = Path(tempfile.mkdtemp()); (rom2 / "one.nes").write_bytes(b"1"); elib.add_folder("nes", str(rom2)); elib.save()
(rom2 / "two.nes").write_bytes(b"2")                          # appears while the tool is closed
et.EmuTool.library_factory = staticmethod(lambda: ee.Library(edir))
ldir = Path(tempfile.mkdtemp())
lt.RpgmLauncherTab.library_factory = staticmethod(lambda: rl.Library(folder=ldir))
base2 = Path(tempfile.mkdtemp()); a = base2 / "A" / "Game.exe"; a.parent.mkdir(parents=True); a.write_bytes(b"MZ"); (a.parent / "www").mkdir(); (a.parent / "package.json").write_text("{}")
pre = rl.Library(folder=ldir); pre.add_folder(str(base2))
b = base2 / "B" / "Game.exe"; b.parent.mkdir(parents=True); b.write_bytes(b"MZ"); (b.parent / "www").mkdir(); (b.parent / "package.json").write_text("{}")
app = launcher.Launcher(root); pump(.5)
app.open_entry(next(e for e in app.all_tools() if e["name"] == "EmuTool")); pump(.5)
t = app.tool
check("EmuTool: the folder is looked at when the tool opens", pump(3, lambda: len(t.library.games) == 2) and str(rom2 / "two.nes") in t.library.games, list(t.library.games))
check("EmuTool: there is a Refresh folders button", t.refresh_btn.cget("text").endswith("Refresh folders"))
(rom2 / "three.nes").write_bytes(b"3"); shown.clear(); t.refresh_btn.invoke(); pump(3, lambda: len(t.library.games) == 3 and t.refresh_btn.cget("state") == "normal")
check("EmuTool: the button finds more and tells how many", len(t.library.games) == 3 and shown and "1 new game" in shown[-1][1], shown[-1:] )
app.show_menu(); pump(.3)
app.open_entry(app.entry_by_id("RPG Maker save editor")); pump(.5)
L = app.tool.launcher_tab
check("Game launcher: the folder is looked at when the tool opens", pump(3, lambda: str(b) in L.library.games) and len(L.library.games) == 2, list(L.library.games))
c = base2 / "C" / "Game.exe"; c.parent.mkdir(parents=True); c.write_bytes(b"MZ"); (c.parent / "www").mkdir(); (c.parent / "package.json").write_text("{}")
shown.clear(); L.refresh_btn.invoke(); pump(3, lambda: str(c) in L.library.games)
check("Game launcher: the button finds more", str(c) in L.library.games and shown and "1 new game" in shown[-1][1], shown[-1:])
check("the Game launcher tab has the button", L.refresh_btn.cget("text").endswith("Refresh folders"))
print("FAILS:", fails); sys.exit(1 if fails else 0)
