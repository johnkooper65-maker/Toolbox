"""v23.2: discs stored as several files are one game - every way of adding them, and libraries made earlier."""
import os, sys, tempfile, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import emu_engine as ee
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
def mk(d, name, size=10, text=None):
    d.mkdir(parents=True, exist_ok=True); p = d / name
    if text is None: p.write_bytes(b"x" * size)
    else: p.write_text(text)
    return p
R = Path(tempfile.mkdtemp())

# the case from the tester: 36 track files, no .cue
air = R / "Air Combat (Europe)"
for i in range(1, 37): mk(air, f"Air Combat (Europe) (Track {i:02d}).bin", 100)
g = ee.group_tracks(ee.scan_folder(R, [".bin"]))
check("36 tracks, no cue: one game, first track launches", len(g) == 1 and g[0][1] == "Air Combat (Europe)" and g[0][0].name.endswith("(Track 01).bin") and g[0][2] == 3600, g)
# with a cue that lists them
mk(air, "Air Combat (Europe).cue", text="".join(f'FILE "Air Combat (Europe) (Track {i:02d}).bin" BINARY\n' for i in range(1, 37)))
for exts in ([".bin"], [".cue"], [".cue", ".bin"]):
    g = ee.group_tracks(ee.scan_folder(R, exts))
    check(f"with its cue, exts {exts}: one game, the cue launches", len(g) == 1 and g[0][0].suffix == ".cue" and g[0][1] == "Air Combat (Europe)", g)
check("size counts the tracks", g[0][2] > 3600)
# a cue whose tracks have unrelated names
odd = R / "odd"; mk(odd, "disc.bin", 50); mk(odd, "audio1.bin", 20); mk(odd, "Weird Game.cue", text='FILE "disc.bin" BINARY\nFILE audio1.bin BINARY\n')
g = ee.group_tracks(ee.scan_folder(odd, [".bin", ".cue"]))
check("a cue owns the files it lists, whatever they are called", len(g) == 1 and g[0][1] == "Weird Game" and g[0][2] >= 70, g)
# single bin + cue: one entry, not two
one = R / "one"; mk(one, "Spyro.bin", 40); mk(one, "Spyro.cue", text='FILE "Spyro.bin" BINARY\n')
g = ee.group_tracks(ee.scan_folder(one, [".bin", ".cue"]))
check("single .bin + .cue is one game", len(g) == 1 and g[0][0].name == "Spyro.cue", g)
# other spellings
sp = R / "spell"
for n in ("Game X - Track 01.bin", "Game X - Track 02.bin", "Game Y [Track 1].bin", "Game Y [Track 2].bin", "Game Z_Track_01.bin", "Game Z_Track_02.bin"): mk(sp, n)
mk(sp, "Mega Track 2.bin")                       # a game with 'Track' in its name: stays alone
g = ee.group_tracks(ee.scan_folder(sp, [".bin"]))
check("looser spellings group when there are several", sorted(t for _p, t, _s in g) == ["Game X", "Game Y", "Game Z", "Mega Track 2"], g)
# different folders don't mix; a plain game is untouched
mk(R / "a", "Same (Track 01).bin"); mk(R / "b", "Same (Track 01).bin"); mk(R / "c", "Plain Game.iso")
g = ee.group_tracks(ee.scan_folder(R / "a", [".bin"]) + ee.scan_folder(R / "b", [".bin"]) + ee.scan_folder(R / "c", [".iso"]))
check("two folders = two games, plain game stays", len(g) == 3, g)

# add_files groups too
lib = ee.Library(Path(tempfile.mkdtemp())); lib.add_emulator("ds", "DuckStation", exts=[".bin", ".cue"])
n = lib.add_files("ds", [str(p) for p in sorted(air.glob("*.bin"))])
check("'+ Add files' with all the tracks: one game", n == 1 and len(lib.games) == 1, list(lib.games))
lib.add_files("ds", [str(one / "Spyro.bin"), str(one / "Spyro.cue")])
check("bin + cue picked together: one game", len([g for g in lib.games.values() if "Spyro" in g["title"]]) == 1)

# an old library with one entry per track is fixed once, on load
d = Path(tempfile.mkdtemp())
old = ee.Library(d); old.add_emulator("ds", "DuckStation", exts=[".bin"])
for p in sorted(air.glob("*.bin")): old.add_game("ds", str(p), source_folder=str(R))
old.add_game("ds", str(one / "Spyro.bin"), source_folder=str(R)); old.add_game("ds", str(c := R / "c" / "Plain Game.iso"), source_folder=str(R / "c"))
raw = {"emulators": old.emulators, "games": old.games}                      # as an older version saved it (no "grouped")
(d / "library.json").write_text(json.dumps(raw))
new = ee.Library(d)
titles = sorted(g["title"] for g in new.games.values())
check("old library regrouped on load", titles == ["Air Combat (Europe)", "Plain Game", "Spyro"], titles)
check("the folder is kept", all(g["folder"] for g in new.games.values()))
check("saved, so it happens once", json.loads((d / "library.json").read_text()).get("grouped") == ee.GROUP_VERSION)
again = ee.Library(d)
check("second load changes nothing", sorted(again.games) == sorted(new.games))
check("an empty/new library isn't touched", ee.Library(Path(tempfile.mkdtemp())).games == {})
print("FAILS:", fails); sys.exit(1 if fails else 0)
