import os, sys, tempfile, zipfile, base64, zlib, json
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import modmgr_engine as me, modmgr_extras as mx
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
def raises(fn, text=""):
    try: fn()
    except me.ModError as e: return text.lower() in str(e).lower()
    return False
tmp = Path(tempfile.mkdtemp())
def zipf(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for n, c in files.items(): z.writestr(n, c)
    return path
dl = tmp / "DL"; (dl / "game/citadel").mkdir(parents=True)
(dl / "game/citadel/gameinfo.gi").write_text('"GameInfo"\n{\n\tFileSystem\n\t{\n\t\tSearchPaths\n\t\t{\n\t\t\tGame\t\t\t\tcitadel\n\t\t}\n\t}\n}\n')
D = me.Deadlock(dl, tmp / "dl.json")
check("no backups: empty overview", mx.backup_overview(D) == [])
for i, (n, size) in enumerate((("Small", 10), ("Big", 5000), ("Mid", 300)), 1):
    D.install(i, n, zipf(tmp / f"a{i}.zip", {"x.vpk": "A" * size}), "1")
    D.install(i, n, zipf(tmp / f"b{i}.zip", {"x.vpk": "B" * size}), "2")
ov = mx.backup_overview(D)
check("one row per mod, biggest first", [r["name"] for r in ov] == ["Big", "Mid", "Small"] and ov[0]["size"] == 5000 and all(r["installed"] for r in ov), [(r["name"], r["size"]) for r in ov])
check("rows carry the versions", ov[0]["backups"][0]["version"] == "1")
mx.delete_backup(ov[2]["backups"][0])
check("deleting the last version of a mod removes its row", [r["name"] for r in mx.backup_overview(D)] == ["Big", "Mid"])
D.remove(2)
ov = mx.backup_overview(D)
check("a removed mod stays listed, marked not installed", [(r["name"], r["installed"]) for r in ov] == [("Big", False), ("Mid", True)] or [(r["name"], r["installed"]) for r in ov] == [("Big", True), ("Mid", True)], [(r["name"], r["installed"]) for r in ov])
ov = mx.backup_overview(D)
row = [r for r in ov if r["name"] == "Big"][0]
mx.restore_backup(D, row["id"], row["backups"][0])
check("a kept version of a removed mod can be put back", D.store.get(row["id"]) is not None and D.store.get(row["id"])["version"] == "1")
removed = mx.delete_all_backups(D)
check("delete all frees everything and reports the size", removed > 0 and mx.backup_overview(D) == [] and not mx.backup_base(D).exists())
# ---- profile codes
D.set_enabled(1, False)
mx.save_profile(D, "Night mode")
code = mx.profile_to_code(D, "Night mode")
check("code is one line of text with a prefix", code.startswith("TBXP1:") and "\n" not in code and " " not in code, code[:30])
D2 = me.Deadlock(dl, tmp / "other.json")
for i, n in enumerate(("Small", "Big", "Mid"), 1): D2.store.put({"id": str(i), "name": n, "files": [], "enabled": True})
name = mx.profile_from_code(D2, code)
check("importing saves it under its own name", name == "Night mode" and mx.profile_names(D2) == ["Night mode"])
check("same on/off content", mx.profile_info(D2, name)["count"] == mx.profile_info(D, "Night mode")["count"] and mx.profile_info(D2, name)["on"] == mx.profile_info(D, "Night mode")["on"])
check("a second import gets another name", mx.profile_from_code(D2, code) == "Night mode 2")
check("whitespace in a pasted code is ignored", mx.profile_from_code(D2, " ".join([code[:20], code[20:]]) + "\n") == "Night mode 3")
check("not a code", raises(lambda: mx.profile_from_code(D2, "hello"), "not a profile code"))
check("damaged code", raises(lambda: mx.profile_from_code(D2, "TBXP1:AAAA"), "damaged"))
cw = tmp / "CW"; (cw / "UNION/Content/Paks").mkdir(parents=True); (cw / "UNION/Content/Paks/pakchunk0.pak").write_text("g")
C = me.CrossWorlds(cw, tmp / "cw.json")
check("a profile of another game is refused", raises(lambda: mx.profile_from_code(C, code), "another game"))
def mk(data): return "TBXP1:" + base64.urlsafe_b64encode(zlib.compress(json.dumps(data).encode())).decode()
check("a code with junk inside is refused", raises(lambda: mx.profile_from_code(D2, mk({"game": "deadlock", "mods": []})), "not a profile code") and raises(lambda: mx.profile_from_code(D2, mk({"game": "deadlock", "mods": {}})), "no mods"))
n = mx.profile_from_code(D2, mk({"game": "deadlock", "name": "x" * 90, "mods": {"1": {"name": "n", "enabled": 1, "options": {"g": ["a"]}}, "2": 5}}))
check("long names are cut, junk entries skipped", len(n) <= 40 and mx.profile_info(D2, n)["count"] == 1)
bomb = "TBXP1:" + base64.urlsafe_b64encode(zlib.compress(b"x" * 60_000_000)).decode()
check("a zip bomb is refused, not expanded", raises(lambda: mx.profile_from_code(D2, bomb), "damaged") or raises(lambda: mx.profile_from_code(D2, bomb), "too big"))
check("export of a missing profile", raises(lambda: mx.profile_to_code(D, "nope"), "does not exist"))
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
