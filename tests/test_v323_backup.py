import os, sys, tempfile, zipfile, time, json
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import modmgr_engine as me
from toolbox_app import modmgr_extras as mx
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
tmp = Path(tempfile.mkdtemp())
def zipf(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for n, c in files.items(): z.writestr(n, c)
    return path
def raises(fn, text=""):
    try: fn()
    except me.ModError as e: return text.lower() in str(e).lower()
    return False

# ================= Deadlock
dl = tmp / "Deadlock"; (dl / "game/citadel").mkdir(parents=True)
(dl / "game/citadel/gameinfo.gi").write_text('"GameInfo"\n{\n\tFileSystem\n\t{\n\t\tSearchPaths\n\t\t{\n\t\t\tGame\t\t\t\tcitadel\n\t\t}\n\t}\n}\n')
D = me.Deadlock(dl, tmp / "dl.json")
D.install(7, "Skin", zipf(tmp / "a1.zip", {"s.vpk": "ONE"}), "1.0")
check("a first install keeps no backup (nothing was replaced)", not mx.has_backup(D, 7))
D.install(7, "Skin", zipf(tmp / "a2.zip", {"s.vpk": "TWO"}), "1.1")
b = mx.list_backups(D, 7)
check("an update keeps the old version", len(b) == 1 and b[0]["version"] == "1.0" and b[0]["name"] == "Skin", b)
check("the new version is installed", (D.addons / "pak01_dir.vpk").read_text() == "TWO")
check("backup describes itself", "1.0" in mx.describe_backup(b[0]))
e = mx.restore_backup(D, 7)
check("rollback puts the old file and entry back", (D.addons / "pak01_dir.vpk").read_text() == "ONE" and D.store.get(7)["version"] == "1.0" and e["version"] == "1.0")
b = mx.list_backups(D, 7)
check("rollback keeps the version it replaced (can be undone)", len(b) == 1 and b[0]["version"] == "1.1", b)
mx.restore_backup(D, 7)
check("going forward again works", (D.addons / "pak01_dir.vpk").read_text() == "TWO" and D.store.get(7)["version"] == "1.1")
# a switched-off mod is backed up and comes back (as switched-off file)
D.set_enabled(7, False)
D.install(7, "Skin", zipf(tmp / "a3.zip", {"s.vpk": "THREE"}), "1.2")
b = mx.list_backups(D, 7)
check("switched-off files are kept too", len(b) >= 1 and any("1.1" == x["version"] for x in b), [x["version"] for x in b])
# only two backups are kept
for i in range(4):
    D.install(7, "Skin", zipf(tmp / f"b{i}.zip", {"s.vpk": f"V{i}"}), f"2.{i}")
check("only the newest two are kept", len(mx.list_backups(D, 7)) == mx.BACKUP_KEEP, len(mx.list_backups(D, 7)))
check("newest first", mx.list_backups(D, 7)[0]["version"] == "2.2", [x["version"] for x in mx.list_backups(D, 7)])
# slot taken by something else -> refused, nothing lost
D.install(8, "Other", zipf(tmp / "o.zip", {"o.vpk": "OTHER"}), "1")
cur = (D.addons / "pak01_dir.vpk").read_text()
D.remove(7)
D.install(9, "Third", zipf(tmp / "t.zip", {"t.vpk": "THIRD"}), "1")           # takes the freed slot
files9 = D.store.get(9)["files"]
check("test setup: the freed slot is reused", files9 == ["pak01_dir.vpk"], files9)
check("rollback is refused when its file name is used by another mod now", raises(lambda: mx.restore_backup(D, 7), "another mod") or not mx.has_backup(D, 7))
check("the other mod is untouched", (D.addons / "pak01_dir.vpk").read_text() == "THIRD")
# keep_backups = False
D.keep_backups = False
D.install(9, "Third", zipf(tmp / "t2.zip", {"t.vpk": "T2"}), "2")
check("backups can be switched off", not mx.has_backup(D, 9))
D.keep_backups = True
mx.forget_backups(D, 8)
check("forget removes the folder", not mx.has_backup(D, 8))
check("nothing to go back to is a clear error", raises(lambda: mx.restore_backup(D, 8), "no earlier version"))
# foreign mods (not installed by the manager) are never backed up
D.store.put({"id": "f1", "name": "Foreign", "files": ["pak50_dir.vpk"], "foreign": True, "enabled": True})
(D.addons / "pak50_dir.vpk").write_text("F")
check("foreign entries are not backed up", mx.backup_mod(D, "f1", "x") is None)
# a broken meta file does not crash the list
bad = mx.backup_base(D) / "9" / "20000101-000000"; bad.mkdir(parents=True); (bad / "meta.json").write_text("{not json")
check("a broken backup is skipped", all(x["dir"] != bad for x in mx.list_backups(D, 9)))
# incomplete backup refused
bk = mx.list_backups(D, 9)
if bk:
    first = bk[0]; fn = first["dir"] / "files" / "0"
    if fn.exists(): fn.unlink()
    check("an incomplete backup is refused", raises(lambda: mx.restore_backup(D, 9, first), "incomplete"))

# ================= CrossWorlds with Bluestar options
cw = tmp / "CW"; (cw / "UNION/Content/Paks").mkdir(parents=True); (cw / "UNION/Content/Paks/pakchunk0.pak").write_text("g")
C = me.CrossWorlds(cw, tmp / "cw.json")
INI = "[Main]\nName = Skins\nVersion = 1\n[Config:Color]\nType = SelectOne\nOptions = Red, Blue\n[Files]\nM/Red = Color.Red\nM/Blue = Color.Blue\n"
def bs(ver, tag):
    f = {"mod.ini": INI.replace("Version = 1", f"Version = {ver}"), "base.pak": "base" + tag}
    for n in ("Red", "Blue"): f[f"M/{n}.pak"] = n + tag
    return f
C.install("s", "Skins", zipf(tmp / "s1.zip", bs("1", "A")))
C.set_options("s", {"Color": ["Blue"]})
C.install("s", "Skins", zipf(tmp / "s2.zip", bs("2", "B")))
MD = cw / "UNION/Content/Paks/~mods"
check("cw: update keeps a backup with both live and aside files", mx.has_backup(C, "s") and mx.list_backups(C, "s")[0]["version"] == "1")
bm = mx.list_backups(C, "s")[0]["meta"]
check("cw: stash files saved as 'stash' area", any(f["area"] == "stash" for f in bm["files"]) and any(f["area"] == "root" for f in bm["files"]), bm["files"])
mx.restore_backup(C, "s")
check("cw: rollback restores version, live files, stash and selection",
      C.store.get("s")["version"] == "1" and (MD / "Skins/M/Blue.pak").read_text() == "BlueA" and (C._stash("s") / "M/Red.pak").read_text() == "RedA"
      and C.option_groups("s")[0]["selected"] == ["Blue"], (C.store.get("s").get("version"), C.option_groups("s")))
C.set_options("s", {"Color": ["Red"]})
check("cw: options still work after a rollback", (MD / "Skins/M/Red.pak").read_text() == "RedA" and (C._stash("s") / "M/Blue.pak").exists())
# scan_folder
fol, owned = C.scan_folder()
check("cw: scan_folder gives ~mods and owned names", fol == MD and "Skins/base.pak" in owned, owned)

# ================= r2modman (BepInEx)
prof = tmp / "profiles/Default"; prof.mkdir(parents=True)
R = me.R2Profile(prof); R.loader = "bepinex"
def pkg(ver): return {"full_name": "Own-Mod", "namespace": "Own", "name": "Mod", "version": ver, "dependencies": ["Lib-Core-1.0.0"], "description": "d", "website": ""}
R.install_package(pkg("1.0.0"), zipf(tmp / "r1.zip", {"manifest.json": "{}", "Mod.dll": "v1"}))
R.install_package(pkg("1.1.0"), zipf(tmp / "r2.zip", {"manifest.json": "{}", "Mod.dll": "v2"}))
bl = mx.list_backups(R, "Own-Mod")
check("r2: update keeps a backup", len(bl) == 1 and bl[0]["version"] == "1.0.0", bl)
check("r2: backup has the yml line", bl and bl[0]["meta"].get("extra", {}).get("yml", {}).get("name") == "Own-Mod", bl and bl[0]["meta"].get("extra"))
mx.restore_backup(R, "Own-Mod")
dll = [p for p in prof.rglob("Mod.dll")]
check("r2: rollback puts the old dll back", len(dll) == 1 and dll[0].read_text() == "v1" and R.store.get("Own-Mod")["version"] == "1.0.0", dll)
yml = [m for m in R._yml() if m.get("name") == "Own-Mod"]
check("r2: mods.yml has exactly one line for it, version restored", len(yml) == 1 and yml[0].get("versionNumber") == {"major": 1, "minor": 0, "patch": 0}, yml)
# switched off plugin (.old)
R.set_enabled("Own-Mod", False)
R.install_package(pkg("1.2.0"), zipf(tmp / "r3.zip", {"manifest.json": "{}", "Mod.dll": "v3"}))
check("r2: a switched-off mod is backed up", any(x["version"] == "1.0.0" for x in mx.list_backups(R, "Own-Mod")))
# lovely folder mod
p2 = tmp / "profiles/Lovely"; p2.mkdir(parents=True)
L = me.R2Profile(p2); L.loader = "lovely"
L.install("lm", "CoolMod", zipf(tmp / "l1.zip", {"main.lua": "one", "sub/x.lua": "x"}), version="1")
L.install("lm", "CoolMod", zipf(tmp / "l2.zip", {"main.lua": "two", "sub/y.lua": "y"}), version="2")
check("lovely: update keeps backup with the whole folder", mx.has_backup(L, "lm") and len(mx.list_backups(L, "lm")[0]["meta"]["files"]) == 2)
mx.restore_backup(L, "lm")
d = p2 / "mods" / "CoolMod"
check("lovely: rollback restores the folder and drops the new files", (d / "main.lua").read_text() == "one" and (d / "sub/x.lua").exists() and not (d / "sub/y.lua").exists(), sorted(str(x) for x in d.rglob("*")))
# too big
old = mx.BACKUP_MAX_BYTES; mx.BACKUP_MAX_BYTES = 1
check("a mod over the size limit is not backed up", mx.backup_mod(L, "lm", "x") is None)
mx.BACKUP_MAX_BYTES = old
# scan
fol, owned = R.scan_folder() if hasattr(R, "scan_folder") else (None, None)
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
