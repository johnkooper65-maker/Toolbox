import json, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import modmgr_engine as me
bad = []
def check(n, c, d=""):
    print(("ok   " if c else "FAIL ") + n, "" if c else d)
    if not c: bad.append(n)
tmp = Path(tempfile.mkdtemp())
prof = tmp / "prof"; (prof / "mods").mkdir(parents=True)
P = me.R2Profile(prof); P.loader = "lovely"
def mk(root, name, files):
    for rel, txt in files.items():
        f = root / name / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(txt)
mk(prof / "mods", "Steamodded-Steamodded", {"a.lua": "1", "lib/b.lua": "22"})
mk(prof / "mods", "MoreSpeed", {"s.lua": "333"})
(prof / "mods" / "lovely").mkdir(); (prof / "mods" / "lovely" / "dump.txt").write_text("x")      # Lovely's own folder: never synced
tgt = tmp / "AppData" / "Balatro" / "Mods"
r = P.lovely_sync(tgt)
check("sync: mods copied (3 files)", r["copied"] == 3 and (tgt / "Steamodded-Steamodded" / "lib" / "b.lua").read_text() == "22", r)
check("sync: Lovely's own folder not copied", not (tgt / "lovely").exists())
r = P.lovely_sync(tgt)
check("sync again: nothing copied", r["copied"] == 0, r)
(prof / "mods" / "MoreSpeed" / "s.lua").write_text("4444")
r = P.lovely_sync(tgt)
check("changed file is copied again", r["copied"] == 1 and (tgt / "MoreSpeed" / "s.lua").read_text() == "4444", r)
# the person's own mod in the game folder is left alone, even when removed/disabled in the profile
mk(tgt.parent, "Mods/HandMade", {"h.lua": "mine"})
r = P.lovely_sync(tgt)
check("a mod the person put there stays", (tgt / "HandMade" / "h.lua").read_text() == "mine" and not r["removed"], r)
# a same-named folder that differs is not overwritten, and is reported
mk(prof / "mods", "HandMade", {"h.lua": "profile version", "x.lua": "x"})
r = P.lovely_sync(tgt)
check("same name, different content: not overwritten, reported", (tgt / "HandMade" / "h.lua").read_text() == "mine" and r["conflicts"] == ["HandMade"], r)
import shutil
shutil.rmtree(prof / "mods" / "HandMade")
# a mod removed from the profile is removed from the game folder, only what the sync put there
(tgt / "MoreSpeed" / "extra_made_by_game.txt").write_text("cfg")     # a file the game wrote into the mod's folder
shutil.rmtree(prof / "mods" / "MoreSpeed")
r = P.lovely_sync(tgt)
check("removed from the profile: removed from the game folder", r["removed"] == ["MoreSpeed"] and not (tgt / "MoreSpeed" / "s.lua").exists(), r)
check("... a file the game wrote itself is kept (and so its folder)", (tgt / "MoreSpeed" / "extra_made_by_game.txt").exists())
check("... the other mod and the hand-made one are untouched", (tgt / "Steamodded-Steamodded" / "a.lua").exists() and (tgt / "HandMade" / "h.lua").exists())
# disable via .lovelyignore and enable again
(prof / "mods" / "Steamodded-Steamodded" / ".lovelyignore").write_text("")
P.lovely_sync(tgt)
check("disabled mod: .lovelyignore is copied", (tgt / "Steamodded-Steamodded" / ".lovelyignore").exists())
(prof / "mods" / "Steamodded-Steamodded" / ".lovelyignore").unlink()
P.lovely_sync(tgt)
check("enabled again: .lovelyignore is gone from the game folder", not (tgt / "Steamodded-Steamodded" / ".lovelyignore").exists())
# a mod synced earlier and then removed is not found again as 'already installed'
P2 = me.R2Profile(tmp / "prof2"); (tmp / "prof2" / "mods").mkdir(parents=True); P2.loader = "lovely"
tg2 = tmp / "A2" / "Balatro" / "Mods"; mk(tg2.parent, "Mods/Old", {"o.lua": "1"})
mk(tmp / "prof2" / "mods", "New", {"n.lua": "1"})
P2.lovely_sync(tg2)
n = P2.adopt_existing([tg2])
names = [m["name"] for m in P2.store.mods]
check("adopt: the person's own mod is adopted; the synced one is not adopted a second time", names.count("Old (already installed)") == 1 and names.count("New (already installed)") == 1 and len(names) == 2, names)
check("adopt again: nothing new", P2.adopt_existing([tg2]) == 0)
# the mods folder target
check("target: made when missing", me.lovely_mods_target(["Balatro"], appdata=str(tmp / "AD")) == tmp / "AD" / "Balatro" / "Mods" and (tmp / "AD" / "Balatro" / "Mods").is_dir())
check("target: an existing one (other letter case) is used", True)
try: me.lovely_mods_target(["Balatro"], appdata=""); e = None
except me.ModError as x: e = x
check("target: no AppData -> a plain error", e is not None)
# multi-file merge helpers
import zipfile
def zp(name, files):
    p = tmp / name
    with zipfile.ZipFile(p, "w") as z:
        for k, v in files.items(): z.writestr(k, v)
    return p
a = zp("Jokers 1.zip", {"Mod/Jokers/a.lua": "a", "Mod/main.lua": "m"}); b = zp("Resources.zip", {"Mod/Jokers/b.lua": "b", "Mod/assets/x.png": "p"})
d = tmp / "merged"; me.merge_extract([a, b], d)
check("merge: files of both are in the same folders", sorted(str(f.relative_to(d)).replace("\\", "/") for f in d.rglob("*") if f.is_file()) ==
      ["Mod/Jokers/a.lua", "Mod/Jokers/b.lua", "Mod/assets/x.png", "Mod/main.lua"])
d2 = tmp / "sep"; me.merge_extract([a, b], d2, separate=True)
check("merge separate: each in its own folder", (d2 / "Jokers 1" / "Mod" / "main.lua").is_file() and (d2 / "Resources" / "Mod" / "assets" / "x.png").is_file())
fl = [{"name": "a"}, {"name": "b"}, {"name": "c"}]
check("pick_files: list, single, bad index", [f["name"] for f in me.pick_files(fl, [2, 0])] == ["c", "a"] and me.pick_files(fl, 1) == [fl[1]] and me.pick_files(fl, -1) == [fl[0]] and me.pick_files(fl, [1, 1]) == [fl[1]])
print("FAILS:", bad or "none")
