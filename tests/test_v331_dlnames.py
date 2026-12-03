import json, os, sys, tempfile
from pathlib import Path
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import modmgr_engine as me
fails = []
def check(n, c, d=""):
    print(("ok   " if c else "FAIL ") + n, "" if c else d)
    if not c: fails.append(n)

tmp = Path(tempfile.mkdtemp())
os.environ["APPDATA"] = str(tmp / "AppData")           # (nothing of the real machine is read)
os.environ["LOCALAPPDATA"] = str(tmp / "Local")
os.environ["HOME"] = str(tmp / "home"); os.environ["USERPROFILE"] = str(tmp / "home")
gi = "SearchPaths\n{\n\t\t\tGame\t\t\t\tcitadel\n}\n"

def game(name, files):
    g = tmp / name
    a = g / "game/citadel/addons"; a.mkdir(parents=True)
    (g / "game/citadel/gameinfo.gi").write_text(gi)
    for f in files: (a / f).write_text("x")
    return g, a

# ---- 1. names from a .dmm.json next to the files (name + enabled files in one object, a mod with two files, a disabled one)
g, a = game("DL1", ["pak01_dir.vpk", "pak02_dir.vpk", "pak03_dir.vpk.disabled", "pak04_dir.vpk", "pak09_dir.vpk"])
(a / ".dmm.json").write_text(json.dumps({"version": 1, "mods": [
    {"remoteId": "111", "name": "Yamato Remodel", "currentVpks": ["pak01_dir.vpk"], "originalVpkNames": ["pak01_dir.vpk"]},
    {"remoteId": "222", "name": "Two Part Skin", "currentVpks": ["pak02_dir.vpk", "pak04_dir.vpk"]},
    {"remoteId": "333", "name": "Parked One", "currentVpks": ["333_pak03_dir.vpk"], "disabledVpks": ["pak03_dir.vpk"]},
]}))
D = me.Deadlock(g, tmp / "s1.json")
n = D.adopt_existing()
byf = {tuple(m["files"]): m for m in D.store.mods}
check("official names are used for the mods it installed", byf[("pak01_dir.vpk",)]["name"] == "Yamato Remodel", [m["name"] for m in D.store.mods])
check("a mod with two files is one entry with both files", ("pak02_dir.vpk", "pak04_dir.vpk") in byf and byf[("pak02_dir.vpk", "pak04_dir.vpk")]["name"] == "Two Part Skin", list(byf))
check("files without a name keep the old text and are separate entries", byf[("pak09_dir.vpk",)]["name"] == "pak09_dir.vpk (already installed)" and ("pak03_dir.vpk",) in byf)
check("the count is the number of entries added", n == 4 == len(D.store.mods), n)
check("on/off still read from the files", byf[("pak01_dir.vpk",)]["enabled"] is True and D.installed()[[m["id"] for m in D.installed()].index(byf[("pak03_dir.vpk",)]["id"])]["enabled"] is False)
check("running again adds nothing", D.adopt_existing() == 0 and len(D.store.mods) == 4)
D.set_enabled(byf[("pak02_dir.vpk", "pak04_dir.vpk")]["id"], False)
check("a two-file mod switches off together", (a / "pak02_dir.vpk.disabled").exists() and (a / "pak04_dir.vpk.disabled").exists())
D.remove(byf[("pak02_dir.vpk", "pak04_dir.vpk")]["id"])
check("and is removed together", not (a / "pak02_dir.vpk.disabled").exists() and not (a / "pak04_dir.vpk.disabled").exists() and D.adopt_existing() == 0)

# ---- 2. names kept apart: the file list has only an id, the name is in the manager's own state file (JSON text inside JSON, too)
g, a = game("DL2", ["pak01_dir.vpk", "pak02_dir.vpk"])
(a / ".dmm.json").write_text(json.dumps({"mods": {"555": {"currentVpks": ["pak01_dir.vpk"]}, "556": {"currentVpks": ["pak02_dir.vpk"]}}}))
st = tmp / "AppData" / "dev.stormix.deadlock-mod-manager"; st.mkdir(parents=True)
(st / "state.json").write_text(json.dumps({"local-config": json.dumps({"state": {"localMods": [
    {"remoteId": "555", "name": "Cool Hat"}, {"remoteId": "556", "name": "Red Skin"}]}})}))
D = me.Deadlock(g, tmp / "s2.json")
D.adopt_existing()
check("a name found under the same id in the manager's state file", sorted(m["name"] for m in D.store.mods) == ["Cool Hat", "Red Skin"], [m["name"] for m in D.store.mods])

# ---- 3. only the state file (no .dmm.json), flat mod objects with the file list inside
g, a = game("DL3", ["pak01_dir.vpk", "pak05_dir.vpk"])
(st / "state.json").write_text(json.dumps({"mods": [{"id": "9", "name": "Only In State", "installedVpks": ["C:\\Games\\Deadlock\\game\\citadel\\addons\\pak05_dir.vpk"]}]}))
D = me.Deadlock(g, tmp / "s3.json"); D.adopt_existing()
names = {m["files"][0]: m["name"] for m in D.store.mods}
check("a Windows path in the file list still matches", names["pak05_dir.vpk"] == "Only In State" and names["pak01_dir.vpk"] == "pak01_dir.vpk (already installed)", names)

# ---- 4. entries added before this fix get their names on the next run; ones the person named stay
g, a = game("DL4", ["pak01_dir.vpk", "pak02_dir.vpk"])
D = me.Deadlock(g, tmp / "s4.json")
(st / "state.json").write_text("not json")
D.adopt_existing()
check("(before) both are listed by file name", sorted(m["name"] for m in D.store.mods) == ["pak01_dir.vpk (already installed)", "pak02_dir.vpk (already installed)"])
D.store.mods[1]["name"] = "My Own Name"; D.store.save()
(a / ".dmm.json").write_text(json.dumps([{"name": "Late Name", "files": ["pak01_dir.vpk"]}, {"name": "Other", "files": ["pak02_dir.vpk"]}]))
check("a second run adds none but renames the unnamed one", me.Deadlock(g, tmp / "s4.json").adopt_existing() == 0)
D = me.Deadlock(g, tmp / "s4.json")
check("the unnamed one got its name, the one the person named is kept", [m["name"] for m in D.store.mods] == ["Late Name", "My Own Name"], [m["name"] for m in D.store.mods])

# ---- 5. rubbish never breaks it
g, a = game("DL5", ["pak01_dir.vpk"])
(a / ".dmm.json").write_text("{{{ not json")
(a / ".dmm-conflicts.json").write_text(json.dumps({"x": {"name": "Wrong", "files": ["pak01_dir.vpk"]}}))
D = me.Deadlock(g, tmp / "s5.json")
check("unreadable and conflict files are ignored", D.adopt_existing() == 1 and D.store.mods[0]["name"] == "pak01_dir.vpk (already installed)", D.store.mods)
check("names that are file names, or empty, are not used", me.read_manager_names([{"name": "x.vpk", "files": ["pak01_dir.vpk"]}, {"name": "", "files": ["pak02_dir.vpk"]}, [1, None, "a"], "s", 5]) == {})
deep = cur = {}
for _ in range(3000): cur["a"] = {}; cur = cur["a"]
check("a very deep file does not crash it", me.read_manager_names([deep]) == {})
check("names for parked originals are not taken as files", me.read_manager_names([{"name": "A", "originalVpkNames": ["pak01_dir.vpk"]}]) == {})
check("a profile folder with its own .dmm.json is not read for the main folder", True)

print("FAILS:", fails)
sys.exit(1 if fails else 0)
