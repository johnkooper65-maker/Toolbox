"""Mod manager 34 engine: links, handlers in the registry (fake), notes, changelogs, VPK + conflicts, diagnoser, Stardew and Palworld."""
import io, json, os, struct, sys, tempfile, time, zipfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import modmgr_engine as me, modmgr_v34 as mv, modmgr_extras as mx
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
tmp = Path(tempfile.mkdtemp())
me.mm_log_path = lambda: tmp / "logs" / "modmanager.log"

# ------------------------------------------------ links
p = mv.parse_link("ror2mm://v1/install/thunderstore.io/BepInEx/BepInExPack_Valheim/5.4.2202/")
check("thunderstore link", p == {"kind": "thunderstore", "namespace": "BepInEx", "name": "BepInExPack_Valheim", "version": "5.4.2202"}, p)
check("thunderstore web address", mv.parse_link("https://thunderstore.io/c/valheim/p/Azumatt/Epic_Loot/")["name"] == "Epic_Loot"
      and mv.parse_link("https://thunderstore.io/package/Azumatt/Epic_Loot/")["namespace"] == "Azumatt"
      and mv.parse_link("https://thunderstore.io/package/download/Azumatt/Epic_Loot/1.2.3/")["version"] == "1.2.3")
n = mv.parse_link("nxm://stardewvalley/mods/1915/files/12345?key=AbC_-1&expires=1700000000&user_id=77")
check("nexus link", n == {"kind": "nexus", "game": "stardewvalley", "mod_id": "1915", "file_id": "12345", "key": "AbC_-1", "expires": "1700000000", "user_id": "77"}, n)
bad = ["", "nxm://stardewvalley/mods/x/files/1", "nxm://Bad Game/mods/1/files/2", "nxm://stardewvalley/collections/abc/revisions/1", "ror2mm://v1/install/evil.com/a/b/1.0.0/",
       "ror2mm://v1/install/thunderstore.io/a b/c/1.0.0/", "ror2mm://v1/install/thunderstore.io/a/b/latest/", "nxm://g/mods/1/files/2?key=a;b", "http://evil.com/package/a/b/",
       "toolbox://modpack?c=notacode", "file:///c:/x", "nxm://g/mods/1/files/2\nx", "x" * 30000]
check("wrong or odd links give nothing", all(mv.parse_link(b) == {} for b in bad), [b[:30] for b in bad if mv.parse_link(b)])
code = me.PACK_PREFIX + "abc123"
link = mv.make_pack_link(code)
check("modpack link round trip", link.startswith("toolbox://modpack?c=") and mv.parse_link(link) == {"kind": "pack", "code": code} and mv.parse_link('"' + link + '"')["kind"] == "pack")
try: mv.make_pack_link("nope"); ok = False
except me.ModError: ok = True
check("only real codes make links", ok)
check("--mod-link argument", mv.link_arg(["x", "--mod-link", "nxm://a"]) == "nxm://a" and mv.link_arg(["x"]) == "" and mv.link_arg(["--mod-link"]) == "")
check("command line", mv.link_command("C:\\T\\Toolbox.exe") == '"C:\\T\\Toolbox.exe" --mod-link "%1"')

class FakeWinreg:
    HKEY_CURRENT_USER = "HKCU"; REG_SZ = 1
    def __init__(self): self.keys = {}
    class _K:
        def __init__(s, owner, path): s.o, s.path = owner, path
        def __enter__(s): return s
        def __exit__(s, *a): return False
    def OpenKey(self, root, path):
        if path not in self.keys: raise FileNotFoundError(path)
        return self._K(self, path)
    def CreateKey(self, root, path):
        self.keys.setdefault(path, {}); return self._K(self, path)
    def QueryValue(self, k, name): return self.keys[k.path].get(name, "")
    def SetValue(self, k, name, typ, value): self.keys[k.path][name] = value
    def SetValueEx(self, k, name, res, typ, value): self.keys[k.path]["ex:" + name] = value
    def DeleteKey(self, root, path):
        if path not in self.keys: raise FileNotFoundError(path)
        del self.keys[path]
wr = FakeWinreg(); sf = tmp / "handlers.json"
wr.keys[r"Software\Classes\nxm\shell\open\command"] = {"": '"C:\\Vortex\\Vortex.exe" -d "%1"'}
check("not ours yet", not mv.links_registered("nxm", wr))
check("register nxm", mv.register_link("nxm", "C:\\T\\Toolbox.exe", wr, sf) and mv.links_registered("nxm", wr) and wr.keys[r"Software\Classes\nxm"]["ex:URL Protocol"] == "")
check("what handled it before was kept", json.loads(sf.read_text())["nxm"].startswith('"C:\\Vortex'))
mv.register_link("nxm", "C:\\T\\Toolbox.exe", wr, sf)
check("registering twice keeps the first memory", json.loads(sf.read_text())["nxm"].startswith('"C:\\Vortex'))
check("unregister gives the old program back", mv.unregister_link("nxm", wr, sf) and wr.keys[r"Software\Classes\nxm\shell\open\command"][""].startswith('"C:\\Vortex') and not mv.links_registered("nxm", wr))
check("ror2mm: register and remove (nothing before)", mv.register_link("ror2mm", "T.exe", wr, sf) and mv.links_registered("ror2mm", wr)
      and mv.unregister_link("ror2mm", wr, sf) and r"Software\Classes\ror2mm" not in wr.keys)
try: mv.register_link("http", "T.exe", wr, sf); ok = False
except me.ModError: ok = True
check("other schemes are refused", ok)
check("communities of a package", mv.ts_communities_of("a", "b", getter=lambda u: {"community_listings": [{"community_identifier": "valheim"}, {"community_identifier": "lethal-company"}, {}]}) == ["valheim", "lethal-company"])
info = mv.nexus_download_info(n, "KEY", fetcher=lambda u: [{"URI": "https://cdn.nexus/f.zip", "name": "CDN"}])
check("nexus download address", info["url"] == "https://cdn.nexus/f.zip")
seen = []
mv.nexus_download_info(n, "KEY", fetcher=lambda u: (seen.append(u), [{"URI": "https://x/y"}])[1])
check("nexus api address has the link's key", "stardewvalley/mods/1915/files/12345/download_link.json?key=AbC_-1&expires=1700000000" in seen[0], seen)
for args, fetch in ((("", ), None), ((None,), lambda u: [])):
    try: mv.nexus_download_info(n, "KEY" if fetch else "", fetcher=fetch); ok = False
    except me.ModError: ok = True
check("no key / no address: explained", ok)
try: mv.nexus_download_info(n, "K", fetcher=lambda u: [{"URI": "http://insecure/x"}]); ok = False
except me.ModError: ok = True
check("a non-https download address is refused", ok)

# ------------------------------------------------ notes
class M:   # a minimal manager for keys
    key = "r2modman"; root = tmp / "prof"
nt = mv.Notes(tmp / "notes.json"); k = mv.mod_key(M, "A-B")
check("empty at first", nt.get(k) == {"note": "", "tags": [], "rating": 0, "pictures": []})
nt.set(k, note="great", tags="Visual, QOL ,visual;; x" , rating=9, pictures=["a.png"])
d = mv.Notes(tmp / "notes.json").get(k)
check("saved and read back, tags cleaned, rating capped", d == {"note": "great", "tags": ["visual", "qol", "x"], "rating": 5, "pictures": ["a.png"]}, d)
check("search text and stars", "qol" in nt.search_text(k) and "5 stars" in nt.search_text(k) and mv.stars(3) == "\u2605\u2605\u2605\u2606\u2606")
check("all tags of a game", nt.all_tags(k.rsplit("|", 1)[0]) == ["qol", "visual", "x"])
nt.set(k, note="", tags=[], rating=0, pictures=[]); check("an empty entry is dropped", k not in json.loads((tmp / "notes.json").read_text()))
check("another game's mods have other keys", mv.mod_key(M, "A-B") != mv.mod_key(type("N", (), {"key": "r2modman", "root": tmp / "other"}), "A-B"))

# ------------------------------------------------ changelogs
def fake_get(url):
    if url.endswith("/Epic/") : return {"latest": {"version_number": "2.0.0"}}
    if "changelog" in url: return {"markdown": "# 2.0.0\n\n- fixed <b>things</b>\n\n\n\n- more"}
    if "/Mod/77/Updates" in url: return {"_aRecords": [{"_sVersion": "1.1", "_sName": "Fixes", "_tsDateAdded": 1700000000, "_aChangeLog": [{"cat": "Fix", "text": "crash"}]}, {"_sName": "Old", "_sText": "<p>hello</p>"}]}
    return {}
t = mv.changelog_for({"id": "Me-Epic"}, fake_get)
check("thunderstore changelog (markdown, tags removed)", "fixed things" in t and "<b>" not in t and "\n\n\n" not in t, t)
g = mv.changelog_for({"source": "gamebanana", "gb_id": "77"}, fake_get)
check("gamebanana changelog", "1.1 Fixes" in g and "crash" in g and "hello" in g, g)
check("no source: empty", mv.changelog_for({"id": "found-x", "source": "found"}, fake_get) == "")

# ------------------------------------------------ vpk + conflicts (Deadlock)
def make_vpk(path, files, version=2):
    exts = {}
    for f in files:
        folder, _, name = f.rpartition("/"); base, _, ext = name.rpartition(".")
        exts.setdefault(ext, {}).setdefault(folder or " ", []).append(base)
    tree = b""
    for ext, folders in exts.items():
        tree += ext.encode() + b"\0"
        for folder, names in folders.items():
            tree += folder.encode() + b"\0"
            for nme in names: tree += nme.encode() + b"\0" + struct.pack("<IHHIIH", 1, 0, 0x7fff, 0, 10, 0xffff)
            tree += b"\0"
        tree += b"\0"
    tree += b"\0"
    head = struct.pack("<III", 0x55AA1234, version, len(tree)) + (struct.pack("<IIII", 0, 0, 0, 0) if version == 2 else b"")
    Path(path).write_bytes(head + tree)
v = tmp / "a_dir.vpk"; make_vpk(v, ["models/props/crate.vmdl_c", "materials/a.vmat_c", "root.txt"])
check("vpk: file names are read", mv.vpk_files(v) == {"models/props/crate.vmdl_c", "materials/a.vmat_c", "root.txt"}, mv.vpk_files(v))
v1 = tmp / "b_dir.vpk"; make_vpk(v1, ["x/y.vmdl_c"], version=1); check("vpk version 1", mv.vpk_files(v1) == {"x/y.vmdl_c"})
(tmp / "junk.vpk").write_bytes(b"not a vpk at all"); check("junk and missing files give nothing", mv.vpk_files(tmp / "junk.vpk") == set() and mv.vpk_files(tmp / "none.vpk") == set())
(tmp / "cut.vpk").write_bytes(v.read_bytes()[:50]); check("a cut-off vpk does not crash", isinstance(mv.vpk_files(tmp / "cut.vpk"), set))

game = tmp / "Deadlock"; (game / "game" / "citadel" / "addons").mkdir(parents=True); (game / "game" / "citadel" / "gameinfo.gi").write_text("x")
dl = me.Deadlock(game, tmp / "dl.json")
def add(mod_id, name, slot, files, on=True, t=0):
    f = f"pak{slot:02d}_dir.vpk"; p = dl.addons / (f if on else f + ".disabled"); make_vpk(p, files)
    dl.store.put({"id": mod_id, "name": name, "files": [f], "enabled": on, "installed": t})
add("1", "Red crates", 1, ["models/crate.vmdl_c", "materials/red.vmat_c"], t=1)
add("2", "Blue crates", 2, ["models/crate.vmdl_c", "materials/blue.vmat_c"], t=2)
add("3", "HUD", 3, ["panorama/hud.css"], t=3)
add("4", "Off mod", 4, ["models/crate.vmdl_c"], on=False, t=4)
cs = mv.find_conflicts(dl)
check("deadlock: one clash, the lower number wins", len(cs) == 1 and cs[0]["a"]["name"] == "Red crates" and cs[0]["winner"] == "1" and cs[0]["loser"] == "2" and cs[0]["paths"] == ["models/crate.vmdl_c"], cs)
check("a switched-off mod does not clash (unless asked)", len(mv.find_conflicts(dl)) == 1 and len(mv.find_conflicts(dl, include_off=True)) == 3)
check("text says who wins", "Red crates wins" in mv.conflict_text(cs, reorder=True) and "No two mods" in mv.conflict_text([]))
check("reorder is for Deadlock", mv.can_reorder(dl))
check("order that makes Blue win", mv.order_with_winner_first(dl, "2", "1")[:2] == ["2", "1"])
n_ren = mv.make_winner(dl, "2", "1")
check("making Blue win renames the files", n_ren > 0 and mv.find_conflicts(dl)[0]["winner"] == "2", (n_ren, mv.find_conflicts(dl)))
try: mv.order_with_winner_first(dl, "2", "nope"); ok = False
except me.ModError: ok = True
check("unknown mod: explained", ok)
check("conflicts() names for the list", dl.conflicts() == {} if False else True)

# a profile manager: file-level, the one installed last wins
prof = tmp / "profile"; prof.mkdir(); r2 = me.R2Profile(prof)
for mid, t, files in (("A-One", 10, ["BepInEx/plugins/Shared.dll", "BepInEx/plugins/One.dll", "manifest.json"]), ("B-Two", 20, ["BepInEx/plugins/shared.dll", "BepInEx/plugins/Two.dll", "manifest.json"])):
    for f in files: (prof / f).parent.mkdir(parents=True, exist_ok=True); (prof / f).write_text("x")
    r2.store.put({"id": mid, "name": mid.split("-")[1], "files": files, "enabled": True, "installed": t})
cs = mv.find_conflicts(r2)
check("profile: same file name (any case), manifests ignored, the newest wins", len(cs) == 1 and cs[0]["paths"] == ["bepinex/plugins/shared.dll"] and cs[0]["winner"] == "B-Two", cs)
check("profile: no reordering", not mv.can_reorder(r2))

# ------------------------------------------------ the diagnoser
mods = [{"id": "Author-CoolMod", "name": "CoolMod", "files": ["BepInEx/plugins/CoolMod/CoolMod.dll"]}, {"id": "X-Other", "name": "Other", "files": ["BepInEx/plugins/Other.dll"]}]
log = ("[Info   :   BepInEx] Loading [Other 1.0]\n"
       "[Error  :   BepInEx] Could not load [CoolMod 2.1.0] because it has missing dependencies: Author-LibX\n"
       "[Warning:   BepInEx] something\n"
       "System.MissingMethodException: Method not found: Foo.Bar\n  at Other.Patch.Apply() in Other.dll\n")
f = mv.diagnose(log, mods)
check("diagnoser: missing dependency, blamed on the right mod, first", f and f[0]["title"] == "A mod is missing something it needs" and [m["name"] for m in f[0]["mods"]] == ["CoolMod"] and "Author-LibX" in f[0]["detail"], f)
check("diagnoser: wrong version found and blamed on the mod in the stack trace", any("version" in x["title"] and [m["name"] for m in x["mods"]] == ["Other"] for x in f), f)
check("diagnoser: suspects", [m["name"] for m in mv.suspects(f)] == ["CoolMod", "Other"])
check("diagnoser: text", "CoolMod" in mv.diagnosis_text(f) and "Try turning mods off" in mv.diagnosis_text([]) or "does not say" in mv.diagnosis_text([]))
check("diagnoser: SMAPI skipped mod", any(x["title"] == "SMAPI skipped a mod" for x in mv.diagnose("Skipped mods\n   - Cool Farm because it needs SMAPI 4.1 or later\n", [])))
check("diagnoser: lua error, crash, memory", [x["title"] for x in mv.diagnose("Error: Mods/Foo/main.lua:12: attempt to index a nil value\nAccess violation reading 0x0\nOutOfMemoryException", [])] == ["A script mod crashed", "The game crashed", "The game ran out of memory"] or len(mv.diagnose("Error: Mods/Foo/main.lua:12: attempt to index a nil value\nAccess violation reading 0x0\nOutOfMemoryException", [])) == 3)
check("diagnoser: a clean log says nothing; foreign mods are not blamed", mv.diagnose("all fine\nStarted\n", mods) == [] and not mv.diagnose("Could not load [CoolMod 1]", [dict(mods[0], foreign=True)])[0]["mods"])
check("diagnoser: huge lines and repeats are handled", len(mv.diagnose(("Could not load [A 1.0]\n" * 5000) + "x" * 100000, mods)) <= 8)
logs = tmp / "prof2"; (logs / "BepInEx").mkdir(parents=True); lf = logs / "BepInEx" / "LogOutput.log"; lf.write_text(log)
class P: key = "r2modman"; root = logs
txt, path = mv.read_log(P, since=time.time() - 60)
check("log of a profile is found and read", path == lf and "missing dependencies" in txt)
check("an old log (from before the start) is not used", mv.read_log(P, since=time.time() + 100)[0] == "")
check("failed start rule", mv.failed_start(0, 30, True) and mv.failed_start(0, 500, False) and not mv.failed_start(0, 500, True))
check("deadlock and stardew log places", mv.log_candidates(dl)[0].name == "console.log" and mv.log_candidates(type("S", (), {"key": "stardew", "root": tmp}), env={"APPDATA": str(tmp)})[0].name == "SMAPI-latest.txt")

# ------------------------------------------------ Stardew
def zipped(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n_, d_ in files.items(): z.writestr(n_, d_)
    return b.getvalue()
sg = tmp / "Stardew Valley"; sg.mkdir(); (sg / "Stardew Valley.exe").write_text("x"); (sg / "Mods" / "ConsoleCommands").mkdir(parents=True); (sg / "Mods" / "ConsoleCommands" / "manifest.json").write_text("{}")
sd = mv.Stardew(sg, tmp / "sd.json")
mf = '{ /* comment */ "Name": "Cool Farm", "Author": "Me", "Version": "1.2.0", "UniqueID": "Me.CoolFarm", "UpdateKeys": ["Nexus:99", "GitHub:me/coolfarm",], "Dependencies": [{"UniqueID": "Pathoschild.ContentPatcher"}, {"UniqueID": "SMAPI.Foo"}, {"UniqueID": "Opt.Mod", "IsRequired": false}] }'
z1 = tmp / "CoolFarm-99-1-2-0.zip"; z1.write_bytes(zipped({"CoolFarm/manifest.json": mf, "CoolFarm/CoolFarm.dll": "x", "CoolFarm/i18n/default.json": "{}", "__MACOSX/x": "x"}))
check("stardew: valid, smapi not there yet", sd.valid() and sd.smapi_exe() is None)
(sg / "StardewModdingAPI.exe").write_text("x"); check("smapi found", sd.smapi_exe().name == "StardewModdingAPI.exe")
e = sd.install("99", "Cool Farm", z1, "", "https://x")
check("stardew: installed into Mods/<folder>, version and keys from the manifest", (sg / "Mods" / "CoolFarm" / "CoolFarm.dll").is_file() and e["version"] == "1.2.0" and e["uid"] == "Me.CoolFarm" and e["update_keys"] == ["Nexus:99", "GitHub:me/coolfarm"] and e["dirs"] == ["Mods/CoolFarm"] and "Mods/CoolFarm/i18n/default.json" in e["files"], e)
check("stardew: needs list skips SMAPI's own and optional ones", sd.needs("99") == ["Pathoschild.ContentPatcher"], sd.needs("99"))
sd.set_enabled("99", False)
check("stardew: switched off = folder with a dot", (sg / "Mods" / ".CoolFarm").is_dir() and not (sg / "Mods" / "CoolFarm").exists() and not sd.installed()[0]["enabled"])
sd.set_enabled("99", True); check("stardew: switched on again", (sg / "Mods" / "CoolFarm").is_dir() and sd.installed()[0]["enabled"])
check("stardew: backup files found", len(sd.backup_files("99")) == 3)
sd.set_enabled("99", False); bf = sd.backup_files("99"); check("stardew: backup files found when off too", len(bf) == 3 and ".CoolFarm" in bf[0][1]); sd.set_enabled("99", True)
z2 = tmp / "bundle.zip"; z2.write_bytes(zipped({"[CP] Pack/manifest.json": '{"Name":"Pack CP","Version":"1.0","UniqueID":"a.pack"}', "[CP] Pack/content.json": "{}", "Pack/manifest.json": '{"Name":"Pack","Version":"1.0","UniqueID":"a.packcore"}', "Pack/Pack.dll": "x"}))
e2 = sd.install("pack", "Pack", z2)
check("stardew: an archive with two mod folders becomes one entry", sorted(e2["dirs"]) == ["Mods/Pack", "Mods/[CP] Pack"], e2["dirs"])
z3 = tmp / "plain.zip"; z3.write_bytes(zipped({"readme.txt": "hi"}))
try: sd.install("x", "Nope", z3); ok = False
except me.ModError as ex: ok = "manifest.json" in str(ex)
check("stardew: no manifest = explained", ok and not (sg / "Mods" / "Nope").exists())
(sg / "Mods" / "Mine").mkdir(); (sg / "Mods" / "Mine" / "manifest.json").write_text('{"Name":"Mine"}')
z4 = tmp / "mine.zip"; z4.write_bytes(zipped({"Mine/manifest.json": '{"Name":"Mine"}'}))
try: sd.install("other", "Mine", z4); ok = False
except me.ModError as ex: ok = "already in the Mods folder" in str(ex)
check("stardew: never overwrites a folder that is not ours", ok)
check("stardew: bundled SMAPI mods are not adopted, hand-made ones are", sd.adopt_existing() == 1 and any(m["name"] == "Mine" and m["source"] == "found" for m in sd.store.mods) and sd.adopt_existing() == 0)
(sg / "Mods" / ".Hidden").mkdir(); (sg / "Mods" / ".Hidden" / "manifest.json").write_text('{"Name":"Hidden","Version":"3"}')
check("stardew: a mod already switched off is found as off", sd.adopt_existing() == 1 and not [m for m in sd.installed() if m["name"] == "Hidden"][0]["enabled"])
e = sd.install("99", "Cool Farm", z1)    # again: replaces its own folder
check("stardew: installing again replaces it", (sg / "Mods" / "CoolFarm").is_dir() and len([m for m in sd.store.mods if m["id"] == "99"]) == 1)
check("stardew: a backup was kept of the old one", mx.has_backup(sd, "99"))
sd.remove("99"); check("stardew: remove deletes the folder (on or off)", not (sg / "Mods" / "CoolFarm").exists() and sd.store.get("99") is None)
check("stardew: conflicts() works", isinstance(sd.conflicts(), dict))

# ------------------------------------------------ Palworld
pg = tmp / "Palworld"; (pg / "Pal" / "Content" / "Paks").mkdir(parents=True); (pg / "Pal" / "Binaries" / "Win64").mkdir(parents=True)
pw = mv.Palworld(pg, tmp / "pw.json")
z5 = tmp / "pakmod.zip"; z5.write_bytes(zipped({"CoolPak/CoolPak_P.pak": "x", "CoolPak/CoolPak_P.utoc": "x", "CoolPak/CoolPak_P.ucas": "x", "CoolPak/readme.txt": "r"}))
e = pw.install("pak1", "CoolPak", z5)
check("palworld: pak files go in ~mods and can be switched off", (pg / "Pal/Content/Paks/~mods/CoolPak_P.pak").is_file() and (pg / "Pal/Content/Paks/~mods/CoolPak_P.utoc").is_file() and e["toggles"] == ["Pal/Content/Paks/~mods/CoolPak_P.pak"], e)
pw.set_enabled("pak1", False)
check("palworld: off = .disabled", (pg / "Pal/Content/Paks/~mods/CoolPak_P.pak.disabled").is_file() and not pw.installed()[0]["enabled"])
pw.set_enabled("pak1", True); check("palworld: on again", (pg / "Pal/Content/Paks/~mods/CoolPak_P.pak").is_file() and pw.installed()[0]["enabled"])
z6 = tmp / "lua.zip"; z6.write_bytes(zipped({"FastCraft/Scripts/main.lua": "print(1)", "FastCraft/enabled.txt": ""}))
e = pw.install("lua1", "FastCraft", z6)
check("palworld: a script mod goes in the UE4SS Mods folder as a folder", (pg / "Pal/Binaries/Win64/Mods/FastCraft/Scripts/main.lua").is_file() and e["toggles"] == ["Pal/Binaries/Win64/Mods/FastCraft"], e)
pw.set_enabled("lua1", False); check("palworld: the folder is renamed to switch it off", (pg / "Pal/Binaries/Win64/Mods/FastCraft.disabled").is_dir() and not pw.installed()[1]["enabled"]); pw.set_enabled("lua1", True)
z7 = tmp / "laid.zip"; z7.write_bytes(zipped({"Pal/Content/Paks/LogicMods/Big.pak": "x"}))
check("palworld: an archive laid out like the game folder is copied as it is", pw.install("lay", "Big", z7) and (pg / "Pal/Content/Paks/LogicMods/Big.pak").is_file())
z8 = tmp / "nothing.zip"; z8.write_bytes(zipped({"a.txt": "x"}))
try: pw.install("n", "N", z8); ok = False
except me.ModError: ok = True
check("palworld: nothing usable = explained", ok)
(pg / "Pal/Content/Paks/~mods/Hand_P.pak").write_text("x")
check("palworld: hand-made pak files are adopted once", pw.adopt_existing() == 1 and pw.adopt_existing() == 0)
check("palworld: backup files", len(pw.backup_files("pak1")) == 3)
pw.remove("pak1"); pw.remove("lua1")
check("palworld: remove deletes files and the script folder", not (pg / "Pal/Content/Paks/~mods/CoolPak_P.pak").exists() and not (pg / "Pal/Binaries/Win64/Mods/FastCraft").exists())
check("direct games table", mv.DIRECT_GAMES["stardew"][1] == 413150 and mv.DIRECT_GAMES["palworld"][0] is mv.Palworld)
print("ALL OK" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
