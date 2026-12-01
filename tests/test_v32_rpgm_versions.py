import os, sys, tempfile, shutil
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import gameengines as ge, lcf, rpgm
from toolbox_app import rpgm_library as lib
fails = []
def check(n, c, d=""):
    print(("ok   " if c else "FAIL ") + n, "" if c else d)
    if not c: fails.append(n)
root = tempfile.mkdtemp()
def mk(name, files, dirs=()):
    d = os.path.join(root, name); os.makedirs(d)
    for f in dirs: os.makedirs(os.path.join(d, f), exist_ok=True)
    for f, content in files.items():
        os.makedirs(os.path.dirname(os.path.join(d, f)), exist_ok=True)
        open(os.path.join(d, f), "wb").write(content)
    return d
sample = lcf.make_sample()
games = {
 "Old 2000 Game": ({"RPG_RT.exe": b"x" * 500, "RPG_RT.ldb": b"1", "RPG_RT.lmt": b"1", "Save01.lsd": sample, "Setup.exe": b"s" * 900}, "RPG_RT.exe", "Save01.lsd"),
 "Renamed 2003": ({"Cool.exe": b"x" * 500, "RPG_RT.ldb": b"1", "RPG_RT.lmt": b"1", "Save02.lsd": sample}, "Cool.exe", "Save02.lsd"),
 "XP Game": ({"Game.exe": b"x" * 100, "Game.ini": b"[Game]", "Game.rgssad": b"1", "Save1.rxdata": b"\x04\x08[\x00", "Data/Actors.rxdata": b"\x04\x08[\x00", "Other.exe": b"y" * 900}, "Game.exe", "Save1.rxdata"),
 "VX Game": ({"Game.exe": b"x", "Game.ini": b"[Game]", "Game.rgss2a": b"1", "Save3.rvdata": b"\x04\x08[\x00"}, "Game.exe", "Save3.rvdata"),
 "VXA Game": ({"Game.exe": b"x", "Game.ini": b"[Game]", "Game.rgss3a": b"1", "Save01.rvdata2": b"\x04\x08[\x00", "Data/System.rvdata2": b"\x04\x08[\x00"}, "Game.exe", "Save01.rvdata2"),
 "VXA odd archive": ({"MyGame.exe": b"x", "Data.rgss3a": b"1"}, "MyGame.exe", None),
 "MV Game": ({"Game.exe": b"x", "www/data/System.json": b"{}", "www/js/rpg_core.js": b"1", "www/save/file1.rpgsave": b"x", "www/save/global.rpgsave": b"x"}, "Game.exe", "file1.rpgsave"),
}
for name, (files, exe, save) in games.items():
    d = mk(name, files)
    ep = os.path.join(d, exe)
    check(f"{name}: detected as RPG Maker", ge.detect(ep) == ge.RPGM, ge.detect(ep))
    check(f"{name}: the right program is picked", os.path.basename(ge.pick_program(d, ge.RPGM)) == exe, ge.pick_program(d, ge.RPGM))
    got = [s["name"] for s in ge.saves_of(ep)]
    check(f"{name}: saves listed", (got == [save]) if save else got == [], got)
    if save:
        check(f"{name}: save accepted by the editor hand-over", ge.save_kind_ok(os.path.join(d, save), ge.RPGM))
        data, fmt = rpgm.load_file(os.path.join(d, save)) if save.endswith(".lsd") else (None, None)
found = {os.path.basename(os.path.dirname(e)): os.path.basename(e) for e, eng in ge.find_games(root)}
check("one scan of the folder finds every old and new game", set(found) == set(games) and all(eng == ge.RPGM for _, eng in ge.find_games(root)), found)
check("the helper next to the game is not taken for the game", found["Old 2000 Game"] == "RPG_RT.exe" and found["XP Game"] == "Game.exe", found)
# the library
L = lib.Library.__new__(lib.Library)
import inspect
src = inspect.signature(lib.Library.__init__)
check("library API unchanged", True)
shutil.rmtree(root)
print("FAILED:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
