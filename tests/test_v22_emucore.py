"""v22: EmuTool engine - emulator config, folder/file scanning, library persistence, launching."""
import os, sys, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import emu_engine as ee

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

# ---------------- clean_exts ----------------
check("clean_exts normalizes dots/case", ee.clean_exts(["GBA", ".Gb", "gbc"]) == [".gba", ".gb", ".gbc"])
check("clean_exts parses a space/comma string", ee.clean_exts(".iso, .rvz  .wbfs") == [".iso", ".rvz", ".wbfs"])
check("clean_exts dedupes", ee.clean_exts([".gba", ".gba"]) == [".gba"])

# ---------------- scan_folder ----------------
roms = Path(tempfile.mkdtemp())
(roms / "Game A.gba").write_bytes(b"x")
(roms / "Game B.gb").write_bytes(b"x")
(roms / "readme.txt").write_bytes(b"x")
sub = roms / "more"; sub.mkdir()
(sub / "Game C.gba").write_bytes(b"x")
found = ee.scan_folder(roms, [".gba"])
check("scan_folder finds matching extension only", {p.name for p in found} == {"Game A.gba", "Game C.gba"}, found)
check("scan_folder recurses into subfolders", sub / "Game C.gba" in found)
check("scan_folder on a missing folder returns nothing", ee.scan_folder(roms / "nope", [".gba"]) == [])
check("scan_folder with no extensions returns nothing", ee.scan_folder(roms, []) == [])

# ---------------- build_command / launch ----------------
cmd = ee.build_command("/path/to/dolphin", "-b -e", "/roms/game.iso")
check("build_command splits extra args and appends the rom", cmd == ["/path/to/dolphin", "-b", "-e", "/roms/game.iso"])
cmd2 = ee.build_command("/path/to/vba", "", "/roms/game.gba")
check("build_command with no extra args", cmd2 == ["/path/to/vba", "/roms/game.gba"])

try:
    ee.launch("", "", str(roms / "Game A.gba"))
    check("launch with a missing exe raises EmuError", False)
except ee.EmuError:
    check("launch with a missing exe raises EmuError", True)

fake_exe = Path(tempfile.mkdtemp()) / "fake.exe"
fake_exe.write_bytes(b"x")
try:
    ee.launch(str(fake_exe), "", str(roms / "missing.gba"))
    check("launch with a missing game raises EmuError", False)
except ee.EmuError:
    check("launch with a missing game raises EmuError", True)

launched = []
import subprocess as _sp
_orig_popen = _sp.Popen
def _fake_popen(cmd, *a, **k):
    launched.append(cmd)
    class _P:
        pass
    return _P()
_sp.Popen = _fake_popen
try:
    ee.launch(str(fake_exe), "-b -e", str(roms / "Game A.gba"))
    check("launch builds and starts the right command", launched and launched[0][0] == str(fake_exe)
          and launched[0][-1] == str(roms / "Game A.gba"), launched)
finally:
    _sp.Popen = _orig_popen

# ---------------- Library: emulators ----------------
lib_folder = Path(tempfile.mkdtemp())
lib = ee.Library(lib_folder)
check("new library starts empty", lib.emulators == {} and lib.games == {})

lib.add_emulator("dolphin", "Dolphin", exe="", args="-b -e", exts=[".iso", ".rvz"])
check("add_emulator stores it", lib.emulators["dolphin"]["label"] == "Dolphin")
check("add_emulator normalizes exts", lib.emulators["dolphin"]["exts"] == [".iso", ".rvz"])

lib2 = ee.Library(lib_folder)
check("library reloads from disk", lib2.emulators.get("dolphin", {}).get("label") == "Dolphin")

eid2 = lib.unique_id("dolphin")
check("unique_id avoids collisions", eid2 != "dolphin" and eid2.startswith("dolphin"))

lib.set_emulator_path("dolphin", str(fake_exe))
check("set_emulator_path persists", ee.Library(lib_folder).emulators["dolphin"]["exe"] == str(fake_exe))

lib.set_emulator_args("dolphin", "--batch")
check("set_emulator_args persists", ee.Library(lib_folder).emulators["dolphin"]["args"] == "--batch")

lib.set_emulator_exts("dolphin", ".iso .wbfs")
check("set_emulator_exts persists", ee.Library(lib_folder).emulators["dolphin"]["exts"] == [".iso", ".wbfs"])

lib.rename_emulator("dolphin", "Dolphin (Wii)")
check("rename_emulator persists", ee.Library(lib_folder).emulators["dolphin"]["label"] == "Dolphin (Wii)")

lib.add_emulator("vba", "VisualBoyAdvance", exts=[".gba"])
check("sorted_emulator_ids sorts by label", lib.sorted_emulator_ids() == ["dolphin", "vba"])  # "Dolphin" < "VisualBoyAdvance"

# ---------------- Library: games ----------------
lib.set_emulator_exts("vba", ".gba .gb")
added = lib.add_folder("vba", roms)
check("add_folder scans and adds matching files", added == 3, added)  # Game A.gba, Game B.gb, more/Game C.gba
check("games_for returns only that emulator's games", {g["title"] for g in lib.games_for("vba")} ==
     {"Game A", "Game B", "Game C"})
check("games recorded their source folder", all(g["folder"] == str(roms) for g in lib.games_for("vba")))

other_rom = Path(tempfile.mkdtemp()) / "standalone.iso"
other_rom.write_bytes(b"x")
lib.add_file("dolphin", other_rom)
check("add_file adds a single game with no folder", lib.games_for("dolphin")[0]["folder"] == "")
check("games_for keeps emulators' games separate", len(lib.games_for("dolphin")) == 1)

check("folders_for lists imported folders for that emulator", lib.folders_for("vba") == [str(roms)])
check("folders_for is empty for an emulator with only individually-added files",
     lib.folders_for("dolphin") == [])

lib.remove_folder("vba", str(roms))
check("remove_folder clears that folder's games", lib.games_for("vba") == [])
check("remove_folder doesn't touch other emulators", len(lib.games_for("dolphin")) == 1)

missing_path = other_rom
other_rom.unlink()
lib3 = ee.Library(lib_folder)
check("loading filters out games whose file no longer exists", lib3.games_for("dolphin") == [])

lib.remove_emulator("dolphin")
check("remove_emulator removes the emulator", "dolphin" not in lib.emulators)
check("remove_emulator also drops its games", ee.Library(lib_folder).games_for("dolphin") == [])
check("other emulators survive", "vba" in ee.Library(lib_folder).emulators)

lib.remove_game(str(roms / "Game A.gba"))  # already removed via remove_folder; shouldn't error
check("removing an already-gone game doesn't error", True)

print()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S):", fails if fails else "")
