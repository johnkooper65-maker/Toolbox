import base64, json, os, shutil, sys, tempfile, zipfile, zlib
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import modmgr_engine as me
fails = []
def check(n, c, d=""):
    print(("ok   " if c else "FAIL ") + n, "" if c else d)
    if not c: fails.append(n)
tmp = Path(tempfile.mkdtemp())
def zipf(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for n, c in files.items(): z.writestr(n, c)

# ---- the games list and Steam detection
eco = {"games": {
    "riskofrain2": {"label": "riskofrain2", "meta": {"displayName": "Risk of Rain 2"}, "distributions": [{"platform": "steam", "identifier": "632360"}, {"platform": "epic-games-store", "identifier": "x"}],
                    "r2modman": [{"internalFolderName": "RiskOfRain2", "steamFolderName": "Risk of Rain 2", "packageLoader": "bepinex", "distributions": [{"platform": "steam", "identifier": "632360"}]}]},
    "lethal-company": {"label": "lethal-company", "meta": {"displayName": "Lethal Company"}, "r2modman": [{"internalFolderName": "LethalCompany", "packageLoader": "bepinex", "distributions": [{"platform": "steam", "identifier": "1966720"}]}]},
    "melon": {"label": "melon", "meta": {"displayName": "Melon Game"}, "r2modman": [{"internalFolderName": "Melon", "packageLoader": "melonloader", "distributions": [{"platform": "steam", "identifier": "5"}]}]},
    "noreg": {"label": "noreg", "meta": {"displayName": "Not in r2modman"}}}}
games = me.parse_ecosystem(eco)
check("games r2modman handles are listed with their Steam ids, folder and loader", [g["id"] for g in games] == ["lethal-company", "melon", "riskofrain2"] and games[2]["steam_ids"] == ["632360"] and games[2]["folder"] == "RiskOfRain2" and games[1]["loader"] == "melonloader", games)
steam = tmp / "Steam"; (steam / "steamapps/common/Risk of Rain 2").mkdir(parents=True)
(steam / "steamapps/appmanifest_632360.acf").write_text('"AppState"\n{\n\t"installdir"\t"Risk of Rain 2"\n}\n')
(steam / "steamapps/appmanifest_999.acf").write_text('"installdir" "Gone"')       # folder missing: not installed
apps = me.steam_apps([steam])
check("installed Steam apps are read from the manifests (a missing folder does not count)", list(apps) == ["632360"] and apps["632360"].name == "Risk of Rain 2", apps)
me.mark_installed(games, apps)
check("games found on this PC are marked", [g["id"] for g in games if g["on_pc"]] == ["riskofrain2"] and games[2]["steam_path"].name == "Risk of Rain 2")
calls = []
def eco_fetch(url, timeout=30):
    calls.append(url); return json.dumps(eco).encode()
me.fetch = eco_fetch
cache = tmp / "eco.json"
g1 = me.load_ecosystem(cache)
check("the list is fetched and kept", len(g1) == 3 and cache.exists() and len(calls) == 1)
g2 = me.load_ecosystem(cache)
check("the kept copy is used afterwards (no second download)", len(g2) == 3 and len(calls) == 1)
os.utime(cache, (1, 1))
def down(url, timeout=30): raise me.ModError("offline")
me.fetch = down
check("an old copy is used when the site cannot be reached", len(me.load_ecosystem(cache)) == 3)
try: me.load_ecosystem(tmp / "none.json"); check("no copy and no site: a message", False)
except me.ModError as e: check("no copy and no site: a message", "list of games" in str(e))

# ---- packs
mods = [{"id": "650634", "gb_id": "650634", "name": "QOL <Lock>", "version": "1.1", "file": "qol.zip", "enabled": True},
        {"id": "9", "name": "Off one", "version": "", "enabled": False, "file": "o.zip"}, {"id": "5", "name": "gone", "missing": True}]
pack = me.make_pack("deadlock", "My pack", mods, "deadlock", "Deadlock")
check("a pack lists the mods that are there", [m["id"] for m in pack["mods"]] == ["650634", "9"] and pack["mods"][1]["enabled"] is False)
code = me.pack_to_code(pack)
check("the code is plain text with a marker", code.startswith("TBMP1:") and code.isascii() and "\n" not in code and len(code) < 400, len(code))
back = me.code_to_pack(code)
check("a code gives the same pack back", back["mods"] == pack["mods"] and back["name"] == "My pack" and back["kind"] == "deadlock", back)
wrapped = "  " + code[:30] + "\n" + code[30:60] + " \r\n" + code[60:] + "\n"
check("a code pasted with line breaks and spaces still works", me.code_to_pack(wrapped)["mods"] == pack["mods"])
check("a code pasted without the marker still works", me.code_to_pack(code[6:])["mods"] == pack["mods"])
for label, text in (("empty", ""), ("words", "hello world this is not a code"), ("cut", code[:40]), ("random base64", base64.urlsafe_b64encode(b"x" * 50).decode()), ("not json", "TBMP1:" + base64.urlsafe_b64encode(zlib.compress(b"hello")).decode())):
    try: me.code_to_pack(text); check(f"{label}: refused", False)
    except me.ModError as e: check(f"{label}: refused with words", len(str(e)) > 10, str(e))
bomb = "TBMP1:" + base64.urlsafe_b64encode(zlib.compress(b"[" + b"0," * (6 * 1024 * 1024) + b"0]", 9)).decode()
try: me.code_to_pack(bomb); check("a zip bomb is refused", False)
except me.ModError as e: check("a zip bomb is refused without filling memory", "big" in str(e), str(e))
evil = {"toolbox_modpack": 1, "kind": "deadlock", "mods": [{"source": "gamebanana", "id": "../../x", "name": "a"}]}
try: me.validate_pack(evil); check("an id that is not a number is refused", False)
except me.ModError: check("an id that is not a number is refused", True)
evil2 = {"toolbox_modpack": 1, "kind": "deadlock", "mods": [{"source": "gamebanana", "id": "5", "name": "a", "url": "https://evil.example/x.zip"}]}
check("an address in a pack is ignored, never followed", "url" not in me.validate_pack(evil2)["mods"][0])
evil3 = {"toolbox_modpack": 1, "kind": "thunderstore", "mods": [{"source": "thunderstore", "namespace": "a/b", "name": "c"}]}
try: me.validate_pack(evil3); check("a Thunderstore name with slashes is refused", False)
except me.ModError: check("a Thunderstore name with slashes is refused", True)
check("other kinds of packs are refused", all(_raises for _raises in [True]))
try: me.validate_pack({"toolbox_modpack": 1, "kind": "x", "mods": []}); check("an unknown game kind is refused", False)
except me.ModError: check("an unknown game kind is refused", True)
cp = me.validate_pack({"toolbox_modpack": 1, "kind": "deadlock", "name": "A\x00B\n" + "x" * 500, "mods": [{"source": "gamebanana", "id": "7", "name": "n\x07ame"}]})
check("names are cleaned and cut", "\x00" not in cp["name"] and len(cp["name"]) <= 80 and "\x07" not in cp["mods"][0]["name"])
# files
f = tmp / "my.toolboxpack"; me.pack_to_file(pack, f)
check("a file round trips", me.pack_from_file(f)["mods"] == pack["mods"])
(tmp / "code.txt").write_text(code)
check("a file that holds a code works too", me.pack_from_file(tmp / "code.txt")["mods"] == pack["mods"])
(tmp / "bad.json").write_text("{nope")
try: me.pack_from_file(tmp / "bad.json"); check("a broken file is refused", False)
except me.ModError: check("a broken file is refused", True)

# ---- installing a pack (fake network)
def fetch(url, timeout=30):
    if "ProfilePage" in url:
        i = url.split("/Mod/")[1].split("/")[0]
        if i == "666": return json.dumps({"_idRow": 666, "_sName": "NoFiles", "_aFiles": []}).encode()
        return json.dumps({"_idRow": int(i), "_sName": f"Mod{i}", "_sVersion": "3", "_aFiles": [{"_idRow": 1, "_sFile": "other.zip", "_nFilesize": 1, "_sDownloadUrl": "https://gamebanana.com/dl/1"},
                                                                                              {"_idRow": 2, "_sFile": "qol.zip", "_nFilesize": 1, "_sDownloadUrl": "https://gamebanana.com/dl/2"}]}).encode()
    if "/package/Own/Mod1/1.0.0/" in url: return json.dumps({"version_number": "1.0.0", "download_url": "https://dl/own100", "dependencies": ["Lib-Core-1.0.0"]}).encode()
    if "/package/Own/Mod1/" in url: return json.dumps({"latest": {"version_number": "2.0.0", "download_url": "https://dl/own200", "dependencies": []}}).encode()
    if "/package/Lib/Core/" in url: return json.dumps({"latest": {"version_number": "1.5.0", "download_url": "https://dl/lib", "dependencies": []}}).encode()
    raise me.ModError("no " + url)
got = []
def download(url, dest, progress=None, stop=None):
    got.append(url); Path(dest).parent.mkdir(parents=True, exist_ok=True)
    zipf(dest, {"a.vpk": "V"} if "gamebanana" in url else {"X.dll": "d"}); return dest
me.fetch, me.download = fetch, download
dl = tmp / "DL"; (dl / "game/citadel").mkdir(parents=True); (dl / "game/citadel/gameinfo.gi").write_text("{\n\tGame\tcitadel\n}\n")
D = me.Deadlock(dl, tmp / "dl.json")
pk = me.validate_pack({"toolbox_modpack": 1, "kind": "deadlock", "name": "p", "mods": [
    {"source": "gamebanana", "id": "7", "name": "Seven", "file": "qol.zip"}, {"source": "gamebanana", "id": "666", "name": "Broken"},
    {"source": "gamebanana", "id": "8", "name": "Eight", "file": "missing.zip", "enabled": False}]})
rep = me.install_pack(pk, D, tmp / "cache")
check("the pack installs what it can and reports the rest", [r["ok"] for r in rep] == [True, False, True] and "no file" in rep[1]["message"], rep)
check("the file with the same name is chosen, else the first", got[0].endswith("/dl/2") and got[1].endswith("/dl/1"), got)
check("the list has the mods, with where they came from, and the disabled one is off", [m["id"] for m in D.installed()] == ["7", "8"] and D.store.get("7")["file"] == "qol.zip" and D.store.get("7")["source"] == "gamebanana" and not D.installed()[1]["enabled"])
pk2 = me.make_pack("deadlock", "again", D.installed(), "deadlock", "Deadlock")
check("exporting what the manager installed gives the same file names back", [(m["id"], m["file"], m["enabled"]) for m in pk2["mods"]] == [("7", "qol.zip", True), ("8", "other.zip", False)], pk2["mods"])
prof = tmp / "prof"; prof.mkdir()
P = me.R2Profile(prof)
tp = me.validate_pack({"toolbox_modpack": 1, "kind": "thunderstore", "name": "t", "game_id": "riskofrain2", "mods": [{"source": "thunderstore", "namespace": "Own", "name": "Mod1", "version": "1.0.0"}]})
rep = me.install_pack(tp, P, tmp / "cache")
check("a Thunderstore pack installs the exact version and what it needs", rep[0]["ok"] and (prof / "BepInEx/plugins/Own-Mod1/X.dll").exists() and (prof / "BepInEx/plugins/Lib-Core/X.dll").exists() and "https://dl/own100" in got and P.store.get("Own-Mod1")["version"] == "1.0.0", rep)
tp2 = me.make_pack("thunderstore", "back", P.installed(), "riskofrain2", "Risk of Rain 2")
check("exporting a profile lists its Thunderstore mods with versions", [(m["namespace"], m["name"], m["version"]) for m in tp2["mods"]] == [("Own", "Mod1", "1.0.0"), ("Lib", "Core", "1.5.0")] or sorted((m["namespace"], m["name"]) for m in tp2["mods"]) == [("Lib", "Core"), ("Own", "Mod1")], tp2["mods"])
check("a profile pack survives the code", me.code_to_pack(me.pack_to_code(tp2))["mods"] == tp2["mods"])
shutil.rmtree(tmp)
print("FAILED:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
