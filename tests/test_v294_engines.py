"""V29.4: engine detection, per-engine saves, library engine field."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["APPDATA"] = home + "/AppData"
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
import toolbox_app.killswitch as ks; ks.check_async = lambda *a, **k: None
from toolbox_app import gameengines as ge, rpgm_library as rl

root = Path(tempfile.mkdtemp())
def exe(folder, name="Game.exe", data=b"MZ"):
    folder.mkdir(parents=True, exist_ok=True); p = folder / name; p.write_bytes(data); return p
def fake(folder, kind):
    f = Path(folder)
    if kind == "renpy":
        (f/"renpy").mkdir(parents=True); (f/"game"/"saves").mkdir(parents=True); (f/"lib").mkdir()
    elif kind == "wolf": (f/"Data"/"BasicData").mkdir(parents=True)
    elif kind == "wolfpack": f.mkdir(parents=True, exist_ok=True); (f/"Data.wolf").write_bytes(b"x")
    elif kind == "unity": (f/"Hero_Data"/"Managed").mkdir(parents=True)
    elif kind == "unreal":
        (f/"Engine").mkdir(parents=True); (f/"Hero"/"Binaries"/"Win64").mkdir(parents=True)
    elif kind == "godot": f.mkdir(parents=True, exist_ok=True); (f/"Hero.pck").write_bytes(b"x")
    elif kind == "rpgm": (f/"www"/"save").mkdir(parents=True)
    elif kind == "mv_old": (f/"js").mkdir(parents=True); (f/"data").mkdir()

g = {}
for kind in ("renpy", "wolf", "unity", "godot", "rpgm"):
    d = root / f"{kind}_game"; fake(d, kind); g[kind] = exe(d, "Hero.exe" if kind in ("unity","godot") else "Game.exe")
d = root / "wolfp"; fake(d, "wolfpack"); g["wolfp"] = exe(d)
d = root / "Unreal Hero"; fake(d, "unreal"); g["unreal"] = exe(d, "Hero.exe"); g["unreal_ship"] = exe(d/"Hero"/"Binaries"/"Win64", "Hero-Win64-Shipping.exe")
d = root / "plain"; g["other"] = exe(d, "thing.exe")
d = root / "mvjs"; fake(d, "mv_old"); g["mvjs"] = exe(d)
# a godot exe with the pck inside it
d = root / "embed"; g["embed"] = exe(d, "Emb.exe", b"MZ" + b"\0" * 20 + b"GDPC")

want = {"renpy": ge.RENPY, "wolf": ge.WOLF, "wolfp": ge.WOLF, "unity": ge.UNITY, "godot": ge.GODOT, "rpgm": ge.RPGM,
        "unreal": ge.UNREAL, "unreal_ship": ge.UNREAL, "other": ge.OTHER, "mvjs": ge.RPGM, "embed": ge.GODOT}
for k, v in want.items():
    check(f"detect {k} -> {v}", ge.detect(g[k]) == v, ge.detect(g[k]))
check("unreal root from the shipping exe", ge.game_root(g["unreal_ship"]) == root / "Unreal Hero")
check("helpers are not the game", ge.is_helper("unins000.exe") and ge.is_helper("UnityCrashHandler64.exe") and not ge.is_helper("Hero.exe"))
# a Ren'Py game that also has a 'data' folder and 'js' is still Ren'Py
(root/"renpy_game"/"data").mkdir(); (root/"renpy_game"/"js").mkdir()
check("most specific engine wins", ge.detect(g["renpy"]) == ge.RENPY)

# program picking
d = root / "multi"; fake(d, "unity"); exe(d, "unins000.exe"); exe(d, "UnityCrashHandler64.exe"); exe(d, "Hero.exe", b"M" * 500)
check("pick_program skips helpers", ge.pick_program(d, ge.UNITY).name == "Hero.exe")
found = dict(ge.find_games(root))
check("find_games finds every engine's game", {Path(p).name for p in found} >= {"Hero.exe", "Game.exe"} and found[str(g["renpy"])] == ge.RENPY
      and found[str(g["unity"])] == ge.UNITY and found[str(g["godot"])] == ge.GODOT and found[str(g["wolf"])] == ge.WOLF, found)
check("plain folders are not games", str(g["other"]) not in found)
check("unreal root program picked, not the shipping one", found.get(str(g["unreal"])) == ge.UNREAL and str(g["unreal_ship"]) not in found)

# saves
def touch(p, age=0):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b"x"); t = time.time() - age; os.utime(p, (t, t)); return p
touch(root/"renpy_game"/"game"/"saves"/"1-1-LT1.save", 100); touch(root/"renpy_game"/"game"/"saves"/"auto-1-LT1.save", 10)
touch(root/"renpy_game"/"game"/"saves"/"persistent"); touch(root/"renpy_game"/"game"/"saves"/"x.rpgsave")
touch(root/"wolf_game"/"Save"/"SaveData01.sav"); touch(root/"wolf_game"/"Save"/"readme.txt")
touch(root/"rpgm_game"/"www"/"save"/"file1.rpgsave"); touch(root/"rpgm_game"/"www"/"save"/"global.rpgsave"); touch(root/"rpgm_game"/"www"/"save"/"a.save")
check("renpy saves: only .save, newest first", [s["name"] for s in ge.saves_of(g["renpy"])] == ["auto-1-LT1.save", "1-1-LT1.save"])
check("wolf saves: only .sav", [s["name"] for s in ge.saves_of(g["wolf"])] == ["SaveData01.sav"])
check("rpgm saves: not global, not .save", [s["name"] for s in ge.saves_of(g["rpgm"])] == ["file1.rpgsave"])
check("engines without an editor list no saves", ge.saves_of(g["unity"]) == [] and ge.saves_of(g["godot"]) == [])
# forcing the engine never leaks another kind of file
check("a renpy-engine lookup in an rpgm folder finds nothing", ge.saves_of(g["rpgm"], ge.RENPY) == [])
check("an rpgm-engine lookup in the renpy folder finds nothing", ge.saves_of(g["renpy"], ge.RPGM) == [])
# Ren'Py: save_directory from options.rpy and the APPDATA folder
(root/"renpy_game"/"game"/"options.rpy").write_text('define config.save_directory = "Hero-1700000000"\n')
ad = Path(os.environ["APPDATA"]) / "RenPy" / "Hero-1700000000"; touch(ad / "2-3-LT1.save", 1)
names = [s["name"] for s in ge.saves_of(g["renpy"])]
check("renpy: the %APPDATA%/RenPy folder is searched", names[0] == "2-3-LT1.save" and len(names) == 3, names)
# user folder
extra = root / "custom"; touch(extra / "9-9-LT1.save", 2000)
check("a chosen save folder is added", "9-9-LT1.save" in [s["name"] for s in ge.saves_of(g["renpy"], extra=[str(extra)])])

# library
lib = rl.Library(folder=Path(tempfile.mkdtemp()))
n = lib.add_folder(root)
check("add_folder adds every engine", n >= 8 and lib.engine_of(g["renpy"]) == ge.RENPY and lib.engine_of(g["unity"]) == ge.UNITY, n)
check("engines_present is ordered", lib.engines_present() == [e for e in ge.ORDER if e in lib.engines_present()] and ge.RENPY in lib.engines_present())
check("listing filters by engine", {x["path"] for x in lib.listing(engine=ge.RENPY)} == {str(g["renpy"])})
check("library saves follow the engine", [s["name"] for s in lib.saves_for(g["rpgm"])] == ["file1.rpgsave"] and [s["name"] for s in lib.saves_for(g["wolf"])] == ["SaveData01.sav"])
lib.add_game(g["other"]); check("any .exe can be added by hand (engine 'other')", lib.engine_of(g["other"]) == ge.OTHER)
lib.set_save_folders(g["renpy"], [str(extra)])
check("save folders are remembered", "9-9-LT1.save" in [s["name"] for s in lib.saves_for(g["renpy"])] and rl.Library(folder=lib.folder).save_folders(g["renpy"]) == [str(extra)])
# older lists (no engine field) are RPG Maker games
import json
old = Path(tempfile.mkdtemp()); (old / "library.json").write_text(json.dumps({"games": {str(g["rpgm"]): {"title": "Old"}}}))
check("an older list defaults to RPG Maker", rl.Library(folder=old).engine_of(g["rpgm"]) == ge.RPGM)
print("ALL OK" if not fails else f"FAILED: {fails}")
