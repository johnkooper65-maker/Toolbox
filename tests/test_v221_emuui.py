"""v22.1: EmuTool UI - cover-art grid (not a flat list), "All games" aggregate view, section headers with
counts/sizes, per-tile Info/Launch/Delete, multi-track disc grouping end-to-end, add/edit/remove emulators."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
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
errors_shown, infos_shown = [], []
messagebox.showinfo = lambda title, msg, **k: infos_shown.append((title, msg))
messagebox.showerror = lambda *a, **k: errors_shown.append(a)
messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})

lib_dir = Path(tempfile.mkdtemp())
et.EmuTool.library_factory = staticmethod(lambda: ee.Library(lib_dir))
et.EmuTool.fetch_art = staticmethod(lambda gid, console: None)   # no real network calls in tests

launched = []
import subprocess as _sp
_sp.Popen = lambda cmd, *a, **k: launched.append(cmd)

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
check("empty library shows the placeholder message", tool.selected is None)
check("grid shows no tiles yet", len(tool.grid_widget.tiles) == 0)

# ---- add a known-preset emulator (VisualBoyAdvance) ----
roms = Path(tempfile.mkdtemp())
exe = Path(tempfile.mkdtemp()) / "vba.exe"
exe.write_bytes(b"x")

import tkinter.filedialog as fd
fd.askopenfilename = lambda **k: str(exe)
et.EmuTool.chooser = staticmethod(lambda parent, apply_theme: "vba")
tool.add_emulator()
pump(.2)
check("preset emulator added to the sidebar", tool.emu_list.get(0, "end") == ("VisualBoyAdvance",))
check("adding the first emulator switches to it directly", tool.selected != tool.ALL)
check("preset emulator got its exe path", tool.library.emulators[tool.selected]["exe"] == str(exe))
check("preset emulator got its default extensions", tool.library.emulators[tool.selected]["exts"] == [".gba", ".gb", ".gbc"])
vba_id = tool.selected

# ---- import a folder of games ----
(roms / "Pokemon.gba").write_bytes(b"x" * 1000)
(roms / "Zelda.gba").write_bytes(b"x" * 2000)
(roms / "notes.txt").write_bytes(b"x")
fd.askdirectory = lambda **k: str(roms)
tool.add_folder()
pump(.2)
check("games from the folder appear as tiles", set(tool.grid_widget.tiles) ==
     {str(roms / "Pokemon.gba"), str(roms / "Zelda.gba")})
check("non-matching files were skipped", not any("notes" in p for p in tool.grid_widget.tiles))
check("imported folder is listed in the sidebar", tool.folder_list.get(0, "end") == (str(roms),))
check("section header shows the right count and total size",
     tool.grid_widget.sections[0]["label"] == "VisualBoyAdvance Games: 2 found (2.93 KiB)",
     tool.grid_widget.sections[0]["label"])

# ---- add a single file via "+ Add files" ----
standalone = Path(tempfile.mkdtemp()) / "Standalone.gba"
standalone.write_bytes(b"x" * 500)
fd.askopenfilenames = lambda **k: (str(standalone),)
tool.add_files()
pump(.2)
check("individually-added file appears as a tile", str(standalone) in tool.grid_widget.tiles)

# ---- launching: clicking a tile, the launch icon, and the right-click menu all do the same thing ----
tool._grid_action(str(roms / "Pokemon.gba"), "tile")
check("clicking a tile's artwork launches it", launched and launched[-1][-1] == str(roms / "Pokemon.gba"), launched)
tool._grid_action(str(roms / "Zelda.gba"), "launch")
check("the launch icon launches it too", launched[-1][-1] == str(roms / "Zelda.gba"))
check("both launches used the right emulator", all(c[0] == str(exe) for c in launched))

# the info icon shows details without launching or deleting anything
before_launch_count = len(launched)
tool._grid_action(str(standalone), "info")
check("the info icon shows a dialog", len(infos_shown) == 1)
check("info mentions the emulator and the file path", "VisualBoyAdvance" in infos_shown[0][1]
     and str(standalone) in infos_shown[0][1], infos_shown)
check("info doesn't launch or delete anything", len(launched) == before_launch_count
     and str(standalone) in tool.grid_widget.tiles)

# launching with a bad exe path shows an error instead of crashing
tool.library.set_emulator_path(vba_id, "")
tool._grid_action(str(standalone), "launch")
check("launching with no exe path shows an error dialog", len(errors_shown) == 1, errors_shown)
tool.library.set_emulator_path(vba_id, str(exe))

# the delete icon removes a game (after confirming) without touching the file itself
tool._grid_action(str(standalone), "delete")
pump(.1)
check("the delete icon removes it from the grid", str(standalone) not in tool.grid_widget.tiles)
check("...but not from disk", standalone.is_file())

# ---- edit launch options / file types / rename ----
et.ask_name = lambda *a, **k: "--fullscreen"
tool.edit_emulator_args(vba_id)
check("launch options saved", tool.library.emulators[vba_id]["args"] == "--fullscreen")

et.ask_name = lambda *a, **k: ".gba"
tool.edit_emulator_exts(vba_id)
check("file types saved", tool.library.emulators[vba_id]["exts"] == [".gba"])

et.ask_name = lambda *a, **k: "My GBA"
tool.rename_emulator(vba_id)
check("emulator renamed", tool.library.emulators[vba_id]["label"] == "My GBA")
check("renamed emulator shown in the sidebar", "My GBA" in tool.emu_list.get(0, "end"))

# ---- add a second (custom) emulator with a multi-track PS1-style dump ----
exe2 = Path(tempfile.mkdtemp()) / "duckstation"
exe2.write_bytes(b"x")
fd.askopenfilename = lambda **k: str(exe2)
calls = iter(["DuckStation", ".bin .cue"])
et.ask_name = lambda *a, **k: next(calls)
et.EmuTool.chooser = staticmethod(lambda parent, apply_theme: "_other_")
tool.add_emulator()
pump(.2)
duck_id = next(e for e in tool.library.emulators if tool.library.emulators[e]["label"] == "DuckStation")
check("custom emulator added and selected", tool.selected == duck_id)

ps1 = Path(tempfile.mkdtemp())
for n in range(1, 6):
    (ps1 / f"Air Combat (Europe) (Track {n:02d}).bin").write_bytes(b"a" * 1000)
(ps1 / "Air Combat (Europe).cue").write_bytes(b"cue")
(ps1 / "40 Winks (USA).bin").write_bytes(b"b" * 300)
fd.askdirectory = lambda **k: str(ps1)
tool.add_folder()
pump(.2)
check("the 5 track files + cue collapse into ONE tile, not six",
     len(tool.grid_widget.tiles) == 2, list(tool.grid_widget.tiles))
titles = {tool.library.games[p]["title"] for p in tool.grid_widget.tiles}
check("the collapsed game keeps its clean title", "Air Combat (Europe)" in titles, titles)
air_path = next(p for p in tool.grid_widget.tiles if tool.library.games[p]["title"] == "Air Combat (Europe)")
check("the collapsed tile launches via the .cue file", air_path.endswith(".cue"), air_path)
tool._grid_action(air_path, "launch")
check("launching the collapsed game uses DuckStation", launched[-1][0] == str(exe2) and launched[-1][-1] == air_path)

# ---- "All games" shows every emulator as its own section ----
tool.show_all_games()
pump(.2)
check("All games view selected", tool.selected == tool.ALL)
check("add buttons are disabled in the combined view", str(tool.add_folder_btn.cget("state")) == "disabled")
labels = [s["label"] for s in tool.grid_widget.sections]
check("All games shows one section per emulator", len(labels) == 2, labels)
check("sections are headed by emulator name and count", any(l.startswith("My GBA Games:") for l in labels)
     and any(l.startswith("DuckStation Games:") for l in labels), labels)
check("every game from every emulator is present at once",
     len(tool.grid_widget.tiles) >= 3, len(tool.grid_widget.tiles))

# going back to a single emulator still works correctly afterwards
tool.emu_list.selection_clear(0, "end")
tool.emu_list.selection_set(0)
tool._emulator_selected()
pump(.1)
check("picking a specific emulator again narrows back down to just its games",
     all(tool.library.games[p]["emulator"] == tool.selected for p in tool.grid_widget.tiles))

# ---- remove a folder, then an emulator ----
tool.emu_list.selection_clear(0, "end")
idx = list(tool.library.sorted_emulator_ids()).index(duck_id)
tool.emu_list.selection_set(idx)
tool._emulator_selected()
pump(.1)
tool.folder_list.selection_set(0)
tool.remove_folder()
pump(.1)
check("removing the imported folder clears its games", len(tool.grid_widget.tiles) == 0)
check("folder list is empty again", tool.folder_list.size() == 0)

tool.remove_emulator(duck_id)
pump(.1)
check("remove_emulator removes it from the library", duck_id not in tool.library.emulators)
check("sidebar updated after removing an emulator", "DuckStation" not in tool.emu_list.get(0, "end"))
check("the other emulator is unaffected", len(tool.library.emulators) == 1)

print()
print("errors shown during the run:", [e for e in errors_shown][1:])  # ignore the expected bad-exe one above
check("no unexpected error dialogs popped up", len(errors_shown) == 1)
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S):", fails if fails else "")
