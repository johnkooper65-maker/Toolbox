"""Fake Modrinth for the Minecraft tests (generated from test_v33_minecraft.py's network part)."""
import hashlib, io, json, urllib.parse, zipfile
from pathlib import Path
from toolbox_app import mc_engine as mc, modmgr_engine as me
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

