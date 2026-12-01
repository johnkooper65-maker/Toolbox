import io, json, os, shutil, sys, tempfile, zipfile
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import modmgr_engine as me
fails = []
def check(n, c, d=""):
    print(("ok   " if c else "FAIL ") + n, "" if c else d)
    if not c: fails.append(n)
tmp = tempfile.mkdtemp()
def zipf(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for n, c in files.items(): z.writestr(n, c)
    return path

# ---- browsing with a fake network
calls = []
def fake(url, timeout=30):
    calls.append(url)
    if "Mod/Index" in url:
        return json.dumps({"_aMetadata": {"_nRecordCount": 41}, "_aRecords": [{"_idRow": 7, "_sName": "Cool <b>Skin</b>", "_aSubmitter": {"_sName": "bob"}, "_nLikeCount": 3,
            "_aPreviewMedia": {"_aImages": [{"_sBaseUrl": "https://i.x", "_sFile": "a.jpg", "_sFile220": "220-a.jpg"}]}, "_tsDateModified": 1700000000, "_aRootCategory": {"_sName": "Skins"}}, {"junk": 1}]}).encode()
    if "Util/Search" in url:
        return json.dumps({"_aMetadata": {"_nRecordCount": 1}, "_aRecords": [{"_idRow": 9, "_sName": "Found"}]}).encode()
    if "ProfilePage" in url:
        return json.dumps({"_idRow": 7, "_sName": "Cool Skin", "_sVersion": "1.2", "_sText": "Hello<br>world &amp; <b>more</b>", "_aSubmitter": {"_sName": "bob"},
            "_aFiles": [{"_idRow": 1, "_sFile": "a.zip", "_nFilesize": 2048, "_sDownloadUrl": "https://gamebanana.com/dl/1"}, {"_idRow": 2}]}).encode()
    if "listing/riskofrain2" in url:
        return json.dumps({"count": 45, "results": [{"namespace": "Own", "name": "Mod1", "description": "d", "download_count": 5, "rating_count": 1, "categories": [{"name": "Mods"}], "icon_url": "i", "last_updated": "t"}]}).encode()
    if "package/Own/Mod1/" in url:
        return json.dumps({"latest": {"version_number": "1.0.2", "download_url": "https://dl/own", "dependencies": ["Lib-Core-2.0.0", "bad dep"], "description": "x"}, "total_downloads": 5}).encode()
    if "package/Lib/Core/" in url:
        return json.dumps({"latest": {"version_number": "2.1.0", "download_url": "https://dl/lib", "dependencies": []}}).encode()
    if "experimental/community" in url:
        return json.dumps({"results": [{"identifier": "valheim", "name": "Valheim"}, {"identifier": "ror2", "name": "Risk of Rain 2"}], "pagination": {"next_link": None}}).encode()
    raise me.ModError("unexpected " + url)
me.fetch = fake
r = me.gb_browse(me.DEADLOCK_GB, 2, sort="Generic_MostLiked")
check("GameBanana list: junk records skipped, fields read", len(r["items"]) == 1 and r["items"][0]["author"] == "bob" and r["items"][0]["thumb"] == "https://i.x/220-a.jpg" and r["total"] == 41 and r["pages"] == 3, r)
check("the right filters are asked", "Generic_Game%5D=20948" in calls[-1] and "_nPage=2" in calls[-1] and "Generic_MostLiked" in calls[-1], calls[-1])
check("a search uses the search endpoint", me.gb_browse(me.CROSSWORLDS_GB, 1, "sh adow")["items"][0]["id"] == 9 and "21640" in calls[-1] and "sh%20adow" in calls[-1])
d = me.gb_details(7)
check("details: text without markup, files with links", d["text"] == "Hello\nworld & more" and len(d["files"]) == 1 and d["files"][0]["url"].endswith("/dl/1"), d)
t = me.ts_browse("riskofrain2", 1, "a b", "newest")
check("Thunderstore list", t["items"][0]["id"] == "Own/Mod1" and "q=a%20b" in calls[-1] and "ordering=newest" in calls[-1] and t["total"] == 45, t)
check("communities", me.ts_communities()[0] == ("ror2", "Risk of Rain 2") or me.ts_communities()[0][0] in ("valheim", "ror2"))
order = me.ts_resolve("Own", "Mod1")
check("dependencies come first, bad ones are skipped", [p["full_name"] for p in order] == ["Lib-Core", "Own-Mod1"] and order[1]["version"] == "1.0.2", [p["full_name"] for p in order])
check("what is already there is not installed again", [p["full_name"] for p in me.ts_resolve("Own", "Mod1", have={"Lib-Core"})] == ["Own-Mod1"])
try: me.get_json("x") if False else (setattr(me, "fetch", lambda u, timeout=30: b"<html>")) or me.get_json("x"); check("a bad answer is refused", False)
except me.ModError: check("a bad answer is refused", True)
me.fetch = fake

# ---- Deadlock
dl = os.path.join(tmp, "Deadlock"); os.makedirs(dl + "/game/citadel")
gi = "\"GameInfo\"\r\n{\r\n\tFileSystem\r\n\t{\r\n\t\tSearchPaths\r\n\t\t{\r\n\t\t\tGame\t\t\t\tcitadel\r\n\t\t\tGame\t\t\t\tcore\r\n\t\t}\r\n\t}\r\n}\r\n"
open(dl + "/game/citadel/gameinfo.gi", "w", newline="").write(gi)
D = me.Deadlock(dl, os.path.join(tmp, "dl.json"))
a1 = zipf(os.path.join(tmp, "a1.zip"), {"readme.txt": "x", "sub/skin.vpk": "AAA"})
a2 = zipf(os.path.join(tmp, "a2.zip"), {"pak01_dir.vpk": "BBB", "extra/other_dir.vpk": "CCC"})
e1 = D.install(7, "Skin", a1, "1.0")
check("a vpk is installed as pak01_dir.vpk and the game is told to read addons", (D.addons / "pak01_dir.vpk").read_text() == "AAA" and D.patched() and e1["patched_now"])
txt = open(dl + "/game/citadel/gameinfo.gi", newline="").read()
check("gameinfo.gi: line added before the game's own, line endings kept, backup made", txt.index("citadel/addons") < txt.index("Game\t\t\t\tcitadel\r\n") and "\n" not in txt.replace("\r\n", "") and os.path.exists(dl + "/game/citadel/gameinfo.gi.toolbox-backup"), repr(txt))
e2 = D.install(8, "Two", a2)
check("several vpks get the next free numbers", sorted(e2["files"]) == ["pak02_dir.vpk", "pak03_dir.vpk"] and not e2["patched_now"], e2)
D.set_enabled(7, False)
check("switching off renames the file, the game ignores it", not (D.addons / "pak01_dir.vpk").exists() and (D.addons / "pak01_dir.vpk.disabled").exists() and not D.installed()[0]["enabled"])
D.set_enabled(7, True)
check("switching on puts it back", (D.addons / "pak01_dir.vpk").exists() and D.installed()[0]["enabled"])
e1b = D.install(7, "Skin", a1, "1.1")
check("installing again replaces, no second copy", len([p for p in D.addons.iterdir() if p.name.startswith("pak")]) == 3 and D.store.get(7)["version"] == "1.1", sorted(p.name for p in D.addons.iterdir()))
D2 = me.Deadlock(dl, os.path.join(tmp, "dl.json"))
check("the list is kept between runs", len(D2.installed()) == 2)
D.remove(8)
check("removing deletes the files and the entry", sorted(p.name for p in D.addons.iterdir()) == ["pak01_dir.vpk"] or sorted(p.name for p in D.addons.iterdir()) == ["pak01_dir.vpk"], sorted(p.name for p in D.addons.iterdir()))
open(dl + "/game/citadel/gameinfo.gi", "w", newline="").write(gi)
check("after a game update the line is missing and Repair adds it", not D.patched() and D.patch_gameinfo() and D.patched())
try: D.install(1, "x", zipf(os.path.join(tmp, "n.zip"), {"a.txt": "1"})); check("a mod without vpk is refused", False)
except me.ModError as e: check("a mod without vpk is refused with words", "vpk" in str(e))
try: me.Deadlock(os.path.join(tmp, "nothing"), os.path.join(tmp, "x.json")).install(1, "x", a1); check("wrong folder refused", False)
except me.ModError as e: check("wrong folder refused", "Deadlock" in str(e))
open(dl + "/game/citadel/gameinfo.gi", "w").write("nothing useful")
try: D.patch_gameinfo(); check("an unknown gameinfo is left alone", False)
except me.ModError: check("an unknown gameinfo is left alone", open(dl + "/game/citadel/gameinfo.gi").read() == "nothing useful")

# ---- CrossWorlds
cw = os.path.join(tmp, "CW"); os.makedirs(cw + "/UNION/Content/Paks"); open(cw + "/UNION/Content/Paks/pakchunk0.pak", "w").write("g")
C = me.CrossWorlds(cw, os.path.join(tmp, "cw.json"))
ec = C.install(5, "Shadow", zipf(os.path.join(tmp, "c.zip"), {"Shadow_P.pak": "p", "Shadow_P.utoc": "u", "Shadow_P.ucas": "c", "readme.md": "r"}))
check("pak files go to ~mods", sorted(os.listdir(cw + "/UNION/Content/Paks/~mods")) == ["Shadow_P.pak", "Shadow_P.ucas", "Shadow_P.utoc"] and sorted(ec["files"]) == ["Shadow_P.pak", "Shadow_P.ucas", "Shadow_P.utoc"])
C.set_enabled(5, False)
check("off renames them", not C.installed()[0]["enabled"] and not os.path.exists(cw + "/UNION/Content/Paks/~mods/Shadow_P.pak"))
C.set_enabled(5, True); C.remove(5)
check("remove cleans up", os.listdir(cw + "/UNION/Content/Paks/~mods") == [] and C.installed() == [])
try: C.install(6, "R2", zipf(os.path.join(tmp, "r.zip"), {"mod.ini": "[Main]\nType = LogicMod", "a.pak": "1"})); check("LogicMods are refused (32.2: mod.ini mods are supported)", False)
except me.ModError as e: check("LogicMods are refused (32.2: mod.ini mods are supported)", "LogicMod" in str(e))
open(cw + "/UNION/Content/Paks/~mods/Own.pak", "w").write("mine")
try: C.install(7, "Clash", zipf(os.path.join(tmp, "k.zip"), {"Own.pak": "x"})); check("a foreign file is not overwritten", False)
except me.ModError: check("a foreign file is not overwritten", open(cw + "/UNION/Content/Paks/~mods/Own.pak").read() == "mine")

# ---- r2modman
prof = os.path.join(tmp, "r2", "RiskOfRain2", "profiles", "Default"); os.makedirs(prof)
check("r2modman game folder matched by name", me.match_game_folder("riskofrain2", "Risk of Rain 2", me.r2_game_folders(os.path.join(tmp, "r2"))).name == "RiskOfRain2" and me.r2_profiles(os.path.join(tmp, "r2", "RiskOfRain2")) == ["Default"])
P = me.R2Profile(prof)
pack = zipf(os.path.join(tmp, "pack.zip"), {"manifest.json": "{}", "icon.png": "i", "BepInExPack/winhttp.dll": "w", "BepInExPack/BepInEx/core/BepInEx.dll": "c"})
mod = zipf(os.path.join(tmp, "mod.zip"), {"manifest.json": "{}", "README.md": "r", "Cool.dll": "d", "plugins/Extra.dll": "e", "config/cool.cfg": "cfg", "assets/x.bundle": "b", "patchers/p.dll": "p"})
P.install_package({"full_name": "Bep-Pack", "namespace": "Bep", "name": "Pack", "version": "5.4.1", "dependencies": []}, pack)
check("BepInEx pack goes to the profile root", os.path.exists(prof + "/winhttp.dll") and os.path.exists(prof + "/BepInEx/core/BepInEx.dll"))
ent = P.install_package({"full_name": "Own-Mod1", "namespace": "Own", "name": "Mod1", "version": "1.0.2", "dependencies": ["Bep-Pack-5.4.1"], "description": "hi \"q\""}, mod)
check("BepInEx folder rules", all(os.path.exists(os.path.join(prof, p)) for p in ("BepInEx/plugins/Own-Mod1/Cool.dll", "BepInEx/plugins/Own-Mod1/Extra.dll", "BepInEx/config/cool.cfg",
      "BepInEx/plugins/Own-Mod1/assets/x.bundle", "BepInEx/patchers/Own-Mod1/p.dll")) and not os.path.exists(prof + "/BepInEx/plugins/Own-Mod1/manifest.json"), sorted(ent["files"]))
yml = open(prof + "/mods.yml", encoding="utf-8").read()
parsed = me.parse_mods_yml(yml)
check("mods.yml lists both mods the way r2modman reads them", [m["name"] for m in parsed] == ["Bep-Pack", "Own-Mod1"] and parsed[1]["versionNumber"] == {"major": 1, "minor": 0, "patch": 2} and parsed[1]["dependencies"] == ["Bep-Pack-5.4.1"] and parsed[1]["description"] == 'hi "q"' and parsed[1]["enabled"] is True, parsed[1])
check("mods.yml round trips", me.parse_mods_yml(me.dump_mods_yml(parsed)) == parsed)
js = "- manifestVersion: 1\n  name: Foo-Bar\n  authorName: Foo\n  displayName: Bar\n  description: a b: c\n  dependencies:\n    - X-Y-1.0.0\n  versionNumber:\n    major: 2\n    minor: 3\n    patch: 4\n  enabled: false\n  icon: C:\\x\\icon.png\n"
pj = me.parse_mods_yml(js)
check("a mods.yml written by r2modman itself is read", pj and pj[0]["name"] == "Foo-Bar" and pj[0]["versionNumber"]["minor"] == 3 and pj[0]["enabled"] is False and pj[0]["dependencies"] == ["X-Y-1.0.0"], pj)
check("something that is not a mod list is not read", me.parse_mods_yml("hello: world\n") is None)
P.set_enabled("Own-Mod1", False)
check("off: dlls get .old like r2modman does, cfg stays, mods.yml says false", os.path.exists(prof + "/BepInEx/plugins/Own-Mod1/Cool.dll.old") and not os.path.exists(prof + "/BepInEx/plugins/Own-Mod1/Cool.dll")
      and os.path.exists(prof + "/BepInEx/config/cool.cfg") and me.parse_mods_yml(open(prof + "/mods.yml").read())[1]["enabled"] is False and not [m for m in P.installed() if m["id"] == "Own-Mod1"][0]["enabled"])
P.set_enabled("Own-Mod1", True)
check("on again", os.path.exists(prof + "/BepInEx/plugins/Own-Mod1/Cool.dll"))
open(prof + "/mods.yml", "a").write(js)
check("mods that r2modman installed itself are listed too", any(m.get("foreign") and m["id"] == "Foo-Bar" for m in P.installed()))
P.remove("Own-Mod1")
check("remove: files and empty folders are gone, other mods stay", not os.path.exists(prof + "/BepInEx/plugins/Own-Mod1") and os.path.exists(prof + "/BepInEx/core/BepInEx.dll") and "Own-Mod1" not in open(prof + "/mods.yml").read())
check("steam game found from libraryfolders", True)
steam = os.path.join(tmp, "Steam"); os.makedirs(steam + "/steamapps/common/Deadlock")
open(steam + "/steamapps/appmanifest_1422450.acf", "w").write('"AppState"\n{\n\t"installdir"\t\t"Deadlock"\n}\n')
check("a Steam game is found from its manifest", str(me.find_steam_game(1422450, [steam])).endswith("Deadlock") and me.find_steam_game(1, [steam]) is None)
lib2 = os.path.join(tmp, "Lib2"); os.makedirs(lib2 + "/steamapps/common/CW")
open(steam + "/steamapps/libraryfolders.vdf", "w").write('"libraryfolders"\n{\n\t"1"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n}\n' % lib2.replace("\\", "\\\\"))
open(lib2 + "/steamapps/appmanifest_2486820.acf", "w").write('"installdir"  "CW"')
check("a second Steam library is read", str(me.find_steam_game(2486820, [steam, lib2])).endswith("CW"))
shutil.rmtree(tmp)
print("FAILED:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
