"""33.0: Minecraft mods (Modrinth) in the Mod manager. Engine with a fake Modrinth / CurseForge, then the window."""
import hashlib, io, json, os, sys, tempfile, time, urllib.parse, zipfile
os.environ["HOME"] = tempfile.mkdtemp(); os.environ["USERPROFILE"] = os.environ["HOME"]; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from pathlib import Path
from toolbox_app import core, mc_engine as mc, modmgr_engine as me, modmgr_extras as mx
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
tmp = Path(tempfile.mkdtemp())
core.DATA_DIR = tmp / "data"

def jar(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, c in files.items(): z.writestr(n, c)
    return b.getvalue()
def sha1(b): return hashlib.sha1(b).hexdigest()

JARS = {
    "alpha-1.0.jar": jar({"fabric.mod.json": json.dumps({"id": "alpha", "name": "Alpha Mod", "version": "1.0"})}),
    "alpha-1.1.jar": jar({"fabric.mod.json": json.dumps({"id": "alpha", "name": "Alpha Mod", "version": "1.1"})}),
    "lib-2.0.jar": jar({"fabric.mod.json": json.dumps({"id": "libmod", "name": "Lib Mod", "version": "2.0"})}),
    "beta-0.9.jar": jar({"fabric.mod.json": json.dumps({"id": "beta", "name": "Beta Mod", "version": "0.9"})}),
    "forgeonly-1.jar": jar({"META-INF/mods.toml": 'modLoader="javafml"\n[[mods]]\nmodId="forgeonly"\nversion="1"\ndisplayName="Forge Only"\n'}),
    "gamma-3.jar": jar({"fabric.mod.json": json.dumps({"id": "gamma", "name": "Gamma", "version": "3"})}),
}
def ver(vid, pid, number, fname, loaders=("fabric",), gv=("1.20.1",), vtype="release", date="2024-01-01T00:00:00Z", deps=()):
    return {"id": vid, "project_id": pid, "version_number": number, "name": number, "version_type": vtype, "date_published": date,
            "game_versions": list(gv), "loaders": list(loaders), "dependencies": [dict(d) for d in deps],
            "files": [{"url": f"https://cdn.modrinth.com/data/{pid}/{fname}", "filename": fname, "primary": True, "size": len(JARS[fname]),
                       "hashes": {"sha1": sha1(JARS[fname])}}]}
PROJECTS = {
    "ALPHA001": {"id": "ALPHA001", "slug": "alpha", "title": "Alpha Mod", "description": "The first mod.", "body": "long", "downloads": 500, "followers": 7,
                 "icon_url": "https://cdn.modrinth.com/i.png", "gallery": [{"url": "https://cdn.modrinth.com/g1.png"}], "loaders": ["fabric", "quilt"],
                 "game_versions": ["1.20.1"], "license": {"id": "MIT"}, "updated": "2024-02-01"},
    "LIBMOD01": {"id": "LIBMOD01", "slug": "libmod", "title": "Lib Mod", "description": "A library.", "body": "", "downloads": 900, "followers": 3,
                 "loaders": ["fabric"], "game_versions": ["1.20.1"]},
    "BETA0001": {"id": "BETA0001", "slug": "beta", "title": "Beta Mod", "description": "Needs a mod that has no 1.20.1 version.", "body": "", "downloads": 10,
                 "followers": 1, "loaders": ["fabric"], "game_versions": ["1.20.1"]},
    "FORGE001": {"id": "FORGE001", "slug": "forgeonly", "title": "Forge Only", "description": "forge", "body": "", "downloads": 5, "followers": 0,
                 "loaders": ["forge"], "game_versions": ["1.20.1"]},
    "GAMMA001": {"id": "GAMMA001", "slug": "gamma", "title": "Gamma", "description": "g", "body": "", "downloads": 5, "followers": 0,
                 "loaders": ["fabric"], "game_versions": ["1.20.1"]},
    "MISSING1": {"id": "MISSING1", "slug": "missing", "title": "Missing Lib", "description": "m", "body": "", "downloads": 1, "followers": 0,
                 "loaders": ["fabric"], "game_versions": ["1.19.2"]},
}
VERSIONS = {
    "ALPHA001": [ver("ALPHAV10", "ALPHA001", "1.0", "alpha-1.0.jar", deps=[{"project_id": "LIBMOD01", "dependency_type": "required"},
                                                                          {"project_id": "GAMMA001", "dependency_type": "optional"}]),
                 ver("ALPHAV11", "ALPHA001", "1.1", "alpha-1.1.jar", date="2024-03-01T00:00:00Z", deps=[{"project_id": "LIBMOD01", "dependency_type": "required"}]),
                 ver("ALPHAB12", "ALPHA001", "1.2-beta", "alpha-1.1.jar", vtype="beta", date="2024-04-01T00:00:00Z")],
    "LIBMOD01": [ver("LIBV20", "LIBMOD01", "2.0", "lib-2.0.jar")],
    "BETA0001": [ver("BETAV09", "BETA0001", "0.9", "beta-0.9.jar", deps=[{"project_id": "MISSING1", "dependency_type": "required"}])],
    "FORGE001": [ver("FORGEV1", "FORGE001", "1", "forgeonly-1.jar", loaders=("forge",))],
    "GAMMA001": [ver("GAMMAV3", "GAMMA001", "3", "gamma-3.jar")],
    "MISSING1": [ver("MISSV1", "MISSING1", "1", "lib-2.0.jar", gv=("1.19.2",))],
}
# a version of Alpha that only the Alpha update test sees (switched on later)
HIDE_ALPHA_11 = [True]
requests = []
def fake_fetch(url, timeout=30):
    requests.append(url)
    u = urllib.parse.urlparse(url); q = urllib.parse.parse_qs(u.query); path = u.path
    if not u.netloc.endswith("modrinth.com"): raise me.ModError("offline: " + url)
    if path == "/v2/search":
        facets = json.loads(q["facets"][0])
        flat = [x for g in facets for x in g]
        hits = []
        for p in PROJECTS.values():
            if any(f"categories:{l}" in flat for l in p["loaders"]) or not any(f.startswith("categories:") for f in flat):
                hits.append({"project_id": p["id"], "slug": p["slug"], "title": p["title"], "author": "dev", "description": p["description"],
                             "downloads": p["downloads"], "follows": p["followers"], "date_modified": "2024-01-01", "icon_url": "", "display_categories": ["fabric", "utility"], "categories": ["fabric", "utility"]})
        return json.dumps({"hits": hits, "total_hits": 45, "offset": 0, "limit": 20}).encode()
    if path == "/v2/tag/game_version":
        return json.dumps([{"version": "1.20.1", "version_type": "release", "date": "2023-06-12"}, {"version": "24w01a", "version_type": "snapshot", "date": "2024-01-03"},
                           {"version": "1.21", "version_type": "release", "date": "2024-06-13"}]).encode()
    parts = path.split("/")
    if len(parts) == 4 and parts[2] == "project":
        if parts[3] in PROJECTS: return json.dumps(PROJECTS[parts[3]]).encode()
        raise me.ModError("Modrinth has no such mod.")
    if len(parts) == 5 and parts[2] == "project" and parts[4] == "version":
        loaders = json.loads(q.get("loaders", ["[]"])[0]); gvs = json.loads(q.get("game_versions", ["[]"])[0])
        out = [v for v in VERSIONS.get(parts[3], []) if (not loaders or set(loaders) & set(v["loaders"])) and (not gvs or set(gvs) & set(v["game_versions"]))]
        if HIDE_ALPHA_11[0]: out = [v for v in out if v["id"] not in ("ALPHAV11", "ALPHAB12")]
        return json.dumps(out).encode()
    if len(parts) == 4 and parts[2] == "version":
        for vs in VERSIONS.values():
            for v in vs:
                if v["id"] == parts[3]: return json.dumps(v).encode()
        raise me.ModError("nope")
    raise me.ModError("unexpected " + url)
me.fetch = fake_fetch
downloads = []
CORRUPT = []
def fake_download(url, dest, progress=None, stop=None):
    downloads.append(url)
    name = url.rsplit("/", 1)[1]
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    data = JARS[name] if name not in CORRUPT else b"damaged"
    Path(dest).write_bytes(data)
    if progress: progress(len(data), len(data))
me.download = fake_download
posted = []
def fake_post(url, payload, timeout=30):
    posted.append((url, payload))
    return {}
mc.post_json = fake_post

# ---------------- browsing
check("quilt profiles also see fabric mods", mc.compatible_loaders("quilt") == ["quilt", "fabric"] and mc.compatible_loaders("forge") == ["forge"])
check("facets ask for the loader and the game version", "categories:neoforge" in mc._facets("neoforge", "1.21") and "versions:1.21" in mc._facets("neoforge", "1.21"))
check("quilt facets include fabric", '"categories:quilt","categories:fabric"' in mc._facets("quilt", "1.20.1"))
page = mc.mr_browse("fabric", "1.20.1", 2, "x", "downloads")
check("a page: items, total, pages", len(page["items"]) == 5 and page["total"] == 45 and page["pages"] == 3, page["pages"])
check("the request is the second page of 20", "offset=20" in requests[-1] and "limit=20" in requests[-1] and "query=x" in requests[-1], requests[-1])
check("items have the keys the browser shows", {"id", "name", "author", "description", "downloads", "likes", "updated", "thumb", "category", "size"} <= set(page["items"][0]), page["items"][0])
check("the loader names are not shown as categories", "fabric" not in page["items"][0]["category"] and "utility" in page["items"][0]["category"])
check("game versions: releases only, newest first", mc.mr_game_versions() == ["1.21", "1.20.1"] and "24w01a" in mc.mr_game_versions(False))
pr = mc.mr_project("ALPHA001")
check("project details", pr["name"] == "Alpha Mod" and pr["url"].endswith("/mod/alpha") and pr["images"] == ["https://cdn.modrinth.com/g1.png"] and pr["license"] == "MIT", pr)
try: mc.mr_project("../etc"); check("a bad id is refused", False)
except me.ModError: check("a bad id is refused", True)

# ---------------- versions and what a mod needs
HIDE_ALPHA_11[0] = False
vs = mc.mr_versions("ALPHA001", "fabric", "1.20.1")
check("releases first, newer before older, betas last", [v["id"] for v in vs] == ["ALPHAV11", "ALPHAV10", "ALPHAB12"], [v["id"] for v in vs])
check("a version has its file with a hash", vs[0]["file"]["sha1"] == sha1(JARS["alpha-1.1.jar"]) and vs[0]["file"]["filename"] == "alpha-1.1.jar")
check("a loader that has nothing gives no versions", mc.mr_versions("FORGE001", "fabric", "1.20.1") == [])
try: mc.mr_best("FORGE001", "fabric", "1.20.1"); check("no version for the profile says so", False)
except me.ModError as e: check("no version for the profile says so", "Fabric 1.20.1" in str(e), e)
order = mc.mr_resolve("ALPHA001", "fabric", "1.20.1")
check("what it needs comes first, optional ones are not added", [v["project_id"] for v in order] == ["LIBMOD01", "ALPHA001"], [v["project_id"] for v in order])
check("what is there already is not asked for again", [v["project_id"] for v in mc.mr_resolve("ALPHA001", "fabric", "1.20.1", have={"LIBMOD01"})] == ["ALPHA001"])
check("missing_needs names what is missing", mc.missing_needs("ALPHA001", "fabric", "1.20.1") == [("LIBMOD01", "Lib Mod")])
try: mc.mr_resolve("BETA0001", "fabric", "1.20.1"); check("a needed mod without a version stops with its name", False)
except me.ModError as e: check("a needed mod without a version stops with its name", "Missing Lib" in str(e) and "Fabric 1.20.1" in str(e), e)

# ---------------- jars
base = tmp / "profiles"
for name, files, want in (("f", {"fabric.mod.json": '{"id":"x","name":"X","version":"1"}'}, ("x", "fabric")),
                          ("q", {"quilt.mod.json": '{"quilt_loader":{"id":"qq","version":"2","metadata":{"name":"QQ"}}}'}, ("qq", "quilt")),
                          ("n", {"META-INF/neoforge.mods.toml": '[[mods]]\nmodId="nn"\nversion="3"\ndisplayName="NN"\n'}, ("nn", "neoforge")),
                          ("o", {"META-INF/mods.toml": '[[mods]]\nmodId="oo"\nversion="${file.jarVersion}"\n', "META-INF/MANIFEST.MF": "Implementation-Version: 4.5\n"}, ("oo", "forge"))):
    p = tmp / f"{name}.jar"; p.write_bytes(jar(files)); i = mc.jar_info(p)
    check(f"jar info: {want[1]}", (i.get("id"), i.get("loader")) == want, i)
check("the forge version placeholder is read from the manifest", mc.jar_info(tmp / "o.jar")["version"] == "4.5")
(tmp / "bad.jar").write_bytes(b"not a zip")
check("a broken jar says nothing", mc.jar_info(tmp / "bad.jar") == {})

# ---------------- profiles
check("names are cleaned", mc.clean_profile_name("  my / pack:<1>  ") == "my pack1")
root = mc.create_profile(base, "Test pack", "fabric", "1.20.1")
check("the profile has its own mods folder and file", (root / "mods").is_dir() and mc.read_profile(root)["loader"] == "fabric")
for args, label in (((base, "Test pack", "fabric", "1.20.1"), "a name that exists"), ((base, "", "fabric", "1.20.1"), "no name"),
                    ((base, "x", "optifine", "1.20.1"), "an unknown loader"), ((base, "y", "fabric", ""), "no version"), ((base, "z", "fabric", "1.20.1; rm"), "a bad version")):
    try: mc.create_profile(*args); check(f"refused: {label}", False)
    except me.ModError: check(f"refused: {label}", True)
check("profiles are listed", [d.name for d in mc.profile_dirs(base)] == ["Test pack"])
check("a free name is found", mc.unique_profile_name(base, "Test pack") == "Test pack 2")
mgr = mc.MCProfile(root)
check("the manager knows its loader and version", mgr.loader == "fabric" and mgr.mc_version == "1.20.1" and mgr.label() == "Fabric 1.20.1" and mgr.valid())
HIDE_ALPHA_11[0] = True

# ---------------- installing
names = mc.install_mod(mgr, "ALPHA001", tmp / "cache")
check("the mod and what it needs were installed, needs first", names == ["Lib Mod", "Alpha Mod"], names)
check("both jars are in the profile's mods folder", sorted(p.name for p in (root / "mods").iterdir()) == ["alpha-1.0.jar", "lib-2.0.jar"])
alpha = mgr.store.get("mr-ALPHA001")
check("the list entry keeps where it came from", alpha["source"] == "modrinth" and alpha["project_id"] == "ALPHA001" and alpha["version_id"] == "ALPHAV10" and alpha["version"] == "1.0"
      and alpha["loader"] == "fabric" and alpha["mc_version"] == "1.20.1" and alpha["dependencies"] == ["mr-LIBMOD01-0.0.0"], alpha)
check("the needs check sees the library as installed", mx.missing_deps(mgr, alpha) == [])
check("a project id is known", mgr.project_ids() == {"ALPHA001", "LIBMOD01"})
check("the second install does not download the library again", mc.mr_resolve("ALPHA001", "fabric", "1.20.1", have=mgr.project_ids() - {"ALPHA001"})[0]["project_id"] == "ALPHA001")
mgr.remove("mr-LIBMOD01")
check("without the library the needs check names it", mx.missing_deps(mgr, mgr.store.get("mr-ALPHA001")) == ["mr-LIBMOD01"], mx.missing_deps(mgr, mgr.store.get("mr-ALPHA001")))
mc.install_mod(mgr, "LIBMOD01", tmp / "cache")
# a damaged download is refused and nothing is left behind
CORRUPT.append("gamma-3.jar")
import shutil; shutil.rmtree(tmp / "cache", ignore_errors=True)
try: mc.install_mod(mgr, "GAMMA001", tmp / "cache"); check("a damaged download is refused", False)
except me.ModError as e: check("a damaged download is refused", "does not match" in str(e), e)
check("nothing of it is in the profile", not (root / "mods" / "gamma-3.jar").exists() and mgr.store.get("mr-GAMMA001") is None and not list((tmp / "cache").rglob("gamma-3.jar")))
CORRUPT.clear()

# ---------------- switching, removing, kept versions, stray files
mgr.set_enabled("mr-ALPHA001", False)
check("switched off = the jar ends in .disabled", (root / "mods" / "alpha-1.0.jar.disabled").exists() and not (root / "mods" / "alpha-1.0.jar").exists()
      and [m for m in mgr.installed() if m["id"] == "mr-ALPHA001"][0]["enabled"] is False)
mgr.set_enabled("mr-ALPHA001", True)
check("switched on again", (root / "mods" / "alpha-1.0.jar").exists() and not (root / "mods" / "alpha-1.0.jar.disabled").exists())
(root / "mods" / "stray.jar").write_bytes(JARS["gamma-3.jar"])
orph = mx.find_orphans(mgr)
check("a jar nobody owns is found by the clean-up", [o[0] for o in orph] == ["stray.jar"], orph)
check("it is listed when adopted, with its real name", mgr.adopt_existing() == 1 and mgr.store.get("found-stray.jar")["name"] == "Gamma" and mx.find_orphans(mgr) == [])
mgr.remove("found-stray.jar")
check("removing it deletes the file and it is not found again", not (root / "mods" / "stray.jar").exists() and mgr.adopt_existing() == 0)
# update
check("up to date at first", mc.check_update(mgr.store.get("mr-ALPHA001"))["state"] == "ok")
HIDE_ALPHA_11[0] = False
check("the update check sees 1.1", mc.check_update(mgr.store.get("mr-ALPHA001")) == {"state": "update", "latest": "1.1", "url": mgr.store.get("mr-ALPHA001")["url"]})
check("the shared check sends a Modrinth mod here", me.check_update(mgr.store.get("mr-ALPHA001"))["state"] == "update")
mgr.set_enabled("mr-ALPHA001", False)
lib_downloads = downloads.count("https://cdn.modrinth.com/data/LIBMOD01/lib-2.0.jar")
mc.install_mod(mgr, "ALPHA001", tmp / "cache", enabled=False)
check("the update replaced the jar and kept it switched off", (root / "mods" / "alpha-1.1.jar.disabled").exists() and not list((root / "mods").glob("alpha-1.0*"))
      and mgr.store.get("mr-ALPHA001")["version"] == "1.1" and mgr.store.get("mr-ALPHA001")["enabled"] is False)
check("the old version was kept for going back", [b["meta"]["version"] for b in mx.list_backups(mgr, "mr-ALPHA001")] == ["1.0"], mx.list_backups(mgr, "mr-ALPHA001"))
check("the needs were not downloaded again", downloads.count("https://cdn.modrinth.com/data/LIBMOD01/lib-2.0.jar") == lib_downloads)
mgr.set_enabled("mr-ALPHA001", True)
check("up to date after updating", mc.check_update(mgr.store.get("mr-ALPHA001"))["state"] == "ok")
mx.restore_backup(mgr, "mr-ALPHA001")
check("going back puts 1.0 back (as it was kept: switched off)", mgr.store.get("mr-ALPHA001")["version"] == "1.0" and (root / "mods" / "alpha-1.0.jar.disabled").exists()
      and not list((root / "mods").glob("alpha-1.1*")))
mgr.set_enabled("mr-ALPHA001", True)
# mods from a file
jf = tmp / "mine.jar"; jf.write_bytes(jar({"META-INF/mods.toml": '[[mods]]\nmodId="mine"\nversion="1"\ndisplayName="Mine"\n'}))
e = me.import_mod(mgr, [jf], "Mine")
check("an imported jar is listed; a loader that does not fit is mentioned", "was imported" in e and "Forge" in e and "Fabric" in e and mgr.store.get("import-mine")["files"] == ["mods/mine.jar"], e)
zf = tmp / "two.zip"; zf.write_bytes(jar({"a/one.jar": JARS["gamma-3.jar"], "readme.txt": "x"}))
me.import_mod(mgr, [zf], "Two")
check("a zip with a jar in it is unpacked", (root / "mods" / "one.jar").exists())
try: me.import_mod(mgr, [tmp / "bad.jar"], "Bad"); check("not a jar: still put in (it is a .jar by name)", (root / "mods" / "bad.jar").exists())
except me.ModError: check("not a jar: still put in (it is a .jar by name)", False)
txt = tmp / "notes.zip"; txt.write_bytes(jar({"readme.txt": "x"}))
try: me.import_mod(mgr, [txt], "Nothing"); check("a zip without a jar is refused", False)
except me.ModError as e: check("a zip without a jar is refused", "no .jar" in str(e), e)
# copy to a launcher folder
dst = tmp / "launcher_mods"; dst.mkdir(); (dst / "alpha-1.0.jar").write_text("theirs")
mgr.set_enabled("import-two", True)
copied, skipped = mgr.copy_enabled_to(dst)
check("switched-on mods are copied, what is there is left alone", skipped == 1 and (dst / "alpha-1.0.jar").read_text() == "theirs" and (dst / "lib-2.0.jar").exists() and copied >= 2, (copied, skipped))
mgr.set_enabled("import-two", False)
copied2, _ = mgr.copy_enabled_to(tmp / "other")
check("switched-off mods are not copied", not (tmp / "other" / "one.jar").exists() and not list((tmp / "other").glob("*.disabled")))

# ---------------- modpacks
installed = [m for m in mgr.installed() if not m.get("missing")]
pack = mc.make_pack("Test pack", installed, mgr)
check("a pack names Modrinth mods by id, with loader and version", pack["kind"] == "modrinth" and pack["loader"] == "fabric" and pack["mc_version"] == "1.20.1"
      and {m["project_id"] for m in pack["mods"]} == {"ALPHA001", "LIBMOD01"} and all(m["source"] == "modrinth" for m in pack["mods"]), pack)
check("mods that did not come from Modrinth are not in the pack", all(m["source"] == "modrinth" for m in pack["mods"]))
check("me.make_pack hands the kind to mc_engine", me.make_pack("modrinth", "P", installed, mgr=mgr)["mods"] == pack["mods"] and "modrinth" in me.PACK_KINDS)
code = me.pack_to_code(pack)
back = me.code_to_pack(code)
check("the code round trip keeps the loader, version and mods", back["kind"] == "modrinth" and back["loader"] == "fabric" and back["mc_version"] == "1.20.1" and len(back["mods"]) == 2, back)
pf = tmp / "p.toolboxpack"; me.pack_to_file(pack, pf)
check("the file round trip works", me.pack_from_file(pf)["mods"] == back["mods"])
def refused(mods, label):
    try: me.validate_pack({"toolbox_modpack": 1, "kind": "modrinth", "name": "x", "mods": mods}); check(label, False)
    except me.ModError: check(label, True)
refused([{"source": "modrinth", "project_id": "../../x"}], "a bad project id is refused")
refused([{"source": "modrinth", "project_id": "A" * 100}], "a very long project id is refused")
refused([{"source": "curseforge", "project_id": "abc", "file_id": "1"}], "a CurseForge entry needs numbers")
refused([{"source": "url", "url": "https://evil.example.com/a.jar", "sha1": "a" * 40}], "a download address on an unknown host is refused")
refused([{"source": "url", "url": "http://cdn.modrinth.com/a.jar", "sha1": "a" * 40}], "a plain http address is refused")
refused([{"source": "url", "url": "https://cdn.modrinth.com/a.jar", "sha1": "zz"}], "a file without a fingerprint is refused")
refused([{"source": "gamebanana", "id": "5"}], "another site's entry is refused")
refused(["x"], "a broken entry is refused")
okp = me.validate_pack({"toolbox_modpack": 1, "kind": "modrinth", "name": "x", "loader": "nope", "mc_version": "1.20.1; evil", "mods": []})
check("an unknown loader and a strange version are dropped", okp["loader"] == "" and okp["mc_version"] == "", okp)
# install the pack into a second profile
root2 = mc.create_profile(base, "Friend", "fabric", "1.20.1"); m2 = mc.MCProfile(root2)
mc_posts = len(posted)
rep = me.install_pack(back, m2, tmp / "cache2")
check("every mod of the pack was installed", all(r["ok"] for r in rep) and {x["id"] for x in m2.store.mods} == {"mr-ALPHA001", "mr-LIBMOD01"}, rep)
check("the pinned version is the one that was installed", m2.store.get("mr-ALPHA001")["version_id"] == "ALPHAV10")
off_pack = dict(back, mods=[dict(m, enabled=(m["project_id"] != "LIBMOD01")) for m in back["mods"]])
root3 = mc.create_profile(base, "Friend2", "fabric", "1.20.1"); m3 = mc.MCProfile(root3)
rep3 = me.install_pack(off_pack, m3, tmp / "cache2")
check("a mod that was off in the pack is off here", m3.store.get("mr-LIBMOD01")["enabled"] is False and (root3 / "mods" / "lib-2.0.jar.disabled").exists(), rep3)
# CurseForge
cf_calls = []
def fake_cf(path, key, timeout=30):
    cf_calls.append((path, key))
    if path == "/mods/111/files/222":
        return {"data": {"fileName": "gamma-3.jar", "displayName": "Gamma 3", "downloadUrl": "https://edge.forgecdn.net/files/222/gamma-3.jar", "fileLength": 10,
                         "hashes": [{"algo": 1, "value": sha1(JARS["gamma-3.jar"])}]}}
    if path == "/mods/111":
        return {"data": {"name": "Gamma From CF"}}
    raise me.ModError("CurseForge does not have that file any more.")
mc.cf_fetch = fake_cf
cfpack = me.validate_pack({"toolbox_modpack": 1, "kind": "modrinth", "name": "CF", "loader": "fabric", "mc_version": "1.20.1",
                           "mods": [{"source": "curseforge", "project_id": 111, "file_id": 222}]})
root4 = mc.create_profile(base, "CF profile", "fabric", "1.20.1"); m4 = mc.MCProfile(root4)
rep4 = me.install_pack(cfpack, m4, tmp / "cache4")
check("without a key a CurseForge mod is not installed and says why", not rep4[0]["ok"] and "API key" in rep4[0]["message"], rep4)
save_config({"curseforge_key": "KEY123"})
rep4 = me.install_pack(cfpack, m4, tmp / "cache4")
check("with a key it is installed", rep4[0]["ok"] and m4.store.get("cf-111")["source"] == "curseforge" and (root4 / "mods" / "gamma-3.jar").exists(), rep4)
check("the key goes to CurseForge in a header, not into the address", all(c[1] == "KEY123" and "KEY123" not in c[0] for c in cf_calls), cf_calls)
check("a CurseForge mod is named by its project name", m4.store.get("cf-111")["name"] == "Gamma From CF")
cfe = mc.make_pack("x", m4.installed(), m4)["mods"]
check("a CurseForge mod goes into a new pack by its ids", len(cfe) == 1 and (cfe[0]["source"], cfe[0]["project_id"], cfe[0]["file_id"], cfe[0]["name"]) == ("curseforge", 111, 222, "Gamma From CF"), cfe)
# a CurseForge export zip
cfz = tmp / "cf.zip"
cfz.write_bytes(jar({"manifest.json": json.dumps({"manifestType": "minecraftModpack", "name": "My CF Pack", "minecraft": {"version": "1.20.1",
                     "modLoaders": [{"id": "forge-47.2.0", "primary": True}]}, "files": [{"projectID": 111, "fileID": 222, "required": True}, {"projectID": "x", "fileID": 1}]})}))
cp = me.validate_pack(mc.parse_curseforge_zip(cfz))
check("a CurseForge export becomes a pack (loader, version, the mods with numeric ids)", cp["loader"] == "forge" and cp["mc_version"] == "1.20.1" and cp["name"] == "My CF Pack"
      and cp["mods"][0]["project_id"] == 111 and len(cp["mods"]) == 1, cp)
try: mc.parse_curseforge_zip(tmp / "mine.jar"); check("a zip that is not an export is refused", False)
except me.ModError: check("a zip that is not an export is refused", True)
# a Modrinth .mrpack
mrp = tmp / "p.mrpack"
good = {"path": "mods/gamma-3.jar", "hashes": {"sha1": sha1(JARS["gamma-3.jar"])}, "downloads": ["https://cdn.modrinth.com/data/GAMMA001/gamma-3.jar"], "env": {"client": "required"}}
mrp.write_bytes(jar({"modrinth.index.json": json.dumps({"formatVersion": 1, "game": "minecraft", "name": "MR Pack", "dependencies": {"minecraft": "1.20.1", "fabric-loader": "0.15"},
        "files": [good, dict(good, path="mods/evil.jar", downloads=["https://evil.example.com/e.jar"]), dict(good, path="config/x.json"), dict(good, path="mods/serveronly.jar", env={"client": "unsupported"})]})}))
mp = me.validate_pack(mc.parse_mrpack(mrp))
check("a .mrpack becomes a pack with only the checkable client mods", mp["loader"] == "fabric" and mp["mc_version"] == "1.20.1" and [m["filename"] for m in mp["mods"]] == ["gamma-3.jar"], mp)
root5 = mc.create_profile(base, "MR profile", "fabric", "1.20.1"); m5 = mc.MCProfile(root5)
mc.post_json = lambda url, payload, timeout=30: {sha1(JARS["gamma-3.jar"]): VERSIONS["GAMMA001"][0]}
rep5 = me.install_pack(mp, m5, tmp / "cache5")
check("a file Modrinth knows by its fingerprint becomes a normal Modrinth mod", rep5[0]["ok"] and m5.store.get("mr-GAMMA001") is not None, rep5)
mc.post_json = lambda url, payload, timeout=30: {}
root6 = mc.create_profile(base, "MR profile 2", "fabric", "1.20.1"); m6 = mc.MCProfile(root6)
rep6 = me.install_pack(mp, m6, tmp / "cache6")
check("an unknown file is installed as it is", rep6[0]["ok"] and (root6 / "mods" / "gamma-3.jar").exists() and m6.store.mods[0]["source"] == "pack", rep6)
CORRUPT.append("gamma-3.jar")
root7 = mc.create_profile(base, "MR profile 3", "fabric", "1.20.1"); m7 = mc.MCProfile(root7)
rep7 = me.install_pack(mp, m7, tmp / "cache7")
check("a pack file with a wrong fingerprint is refused", not rep7[0]["ok"] and not list((root7 / "mods").iterdir()), rep7)
CORRUPT.clear()
# the other pack kinds are untouched
check("the other kinds still validate as before", me.validate_pack({"toolbox_modpack": 1, "kind": "thunderstore", "name": "t", "mods": [{"source": "thunderstore", "namespace": "A", "name": "B", "version": "1.0.0"}]})["mods"][0]["name"] == "B")
check("the CurseForge key slot exists in Settings > Your data", any(k["cfg"] == "curseforge_key" for k in __import__("toolbox_app.apikeys", fromlist=["KEYS"]).KEYS))

print("\nFAILED:" if fails else "\nALL OK", fails or "")
sys.exit(1 if fails else 0)
