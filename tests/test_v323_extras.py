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

# ---------------- profiles (Deadlock)
dl = tmp / "Deadlock"; (dl / "game/citadel").mkdir(parents=True)
(dl / "game/citadel/gameinfo.gi").write_text('"GameInfo"\n{\n\tFileSystem\n\t{\n\t\tSearchPaths\n\t\t{\n\t\t\tGame\t\t\t\tcitadel\n\t\t}\n\t}\n}\n')
D = me.Deadlock(dl, tmp / "dl.json")
for i, n in enumerate(("Alpha", "Beta", "Gamma"), 1):
    D.install(i, n, zipf(tmp / f"{n}.zip", {"x.vpk": n * 10}), "1")
check("no profiles at first", mx.profile_names(D) == [])
check("a name is needed", raises(lambda: mx.save_profile(D, "  "), "name"))
D.set_enabled(2, False)
check("save returns the cleaned name", mx.save_profile(D, "  Only   A and C ") == "Only A and C")
check("listed and counted", mx.profile_names(D) == ["Only A and C"] and mx.profile_info(D, "Only A and C")["count"] == 3 and mx.profile_info(D, "Only A and C")["on"] == 2)
D.set_enabled(2, True); D.set_enabled(1, False)
mx.save_profile(D, "alpha off")
rep = mx.apply_profile(D, "Only A and C")
st = {m["id"]: m["enabled"] for m in D.installed()}
check("apply switches mods to the saved state", st == {"1": True, "2": False, "3": True}, st)
check("report names what changed", rep["on"] == ["Alpha"] and rep["off"] == ["Beta"] and not rep["failed"], rep)
check("profile file names really renamed", (D.addons / "pak02_dir.vpk.disabled").exists() and (D.addons / "pak01_dir.vpk").exists())
D2 = me.Deadlock(dl, tmp / "dl.json")
check("profiles survive a restart and the mods in the file too", mx.profile_names(D2) == ["alpha off", "Only A and C"] and len(D2.installed()) == 3)
# a mod added afterwards is left alone; a removed mod is reported
D.install(4, "Delta", zipf(tmp / "d.zip", {"d.vpk": "dd"}), "1")
D.remove(3)
rep = mx.apply_profile(D, "Only A and C")
check("added later: left; removed: reported missing", rep["left"] == ["Delta"] and rep["missing"] == ["Gamma"], rep)
check("applying twice changes nothing", not rep["on"] and not rep["off"])
check("report text", "Only A and C" in mx.profile_report_text("Only A and C", rep) and "Gamma" in mx.profile_report_text("Only A and C", rep) and "1 mod added after" in mx.profile_report_text("Only A and C", rep))
mx.delete_profile(D, "alpha off")
check("delete", mx.profile_names(D) == ["Only A and C"] and raises(lambda: mx.delete_profile(D, "alpha off"), "does not exist"))
check("apply unknown", raises(lambda: mx.apply_profile(D, "nope"), "does not exist"))
check("the mod list is kept next to the profiles", len(D2.store.mods) == 3)  # (before the removal above)
empty = me.Deadlock(dl, tmp / "empty.json")
check("saving with no mods is refused", raises(lambda: mx.save_profile(empty, "x"), "no mods"))

# ---------------- profiles with options (CrossWorlds / Bluestar)
cw = tmp / "CW"; (cw / "UNION/Content/Paks").mkdir(parents=True); (cw / "UNION/Content/Paks/pakchunk0.pak").write_text("g")
C = me.CrossWorlds(cw, tmp / "cw.json")
INI = "[Main]\nName = Skins\n[Config:Color]\nType = SelectOne\nOptions = Red, Blue\n[Files]\nM/Red = Color.Red\nM/Blue = Color.Blue\n"
C.install("s", "Skins", zipf(tmp / "s.zip", {"mod.ini": INI, "M/Red.pak": "r", "M/Blue.pak": "b"}))
C.set_options("s", {"Color": ["Blue"]})
mx.save_profile(C, "blue")
C.set_options("s", {"Color": ["Red"]}); C.set_enabled("s", False)
rep = mx.apply_profile(C, "blue")
check("profile restores picked options and on/off", C.option_groups("s")[0]["selected"] == ["Blue"] and C.installed()[0]["enabled"] and rep["options"] == ["Skins"] and rep["on"] == ["Skins"], rep)
check("the options file lives in the right place", (cw / "UNION/Content/Paks/~mods/Skins/M/Blue.pak").exists())

# ---------------- dependencies (r2modman)
prof = tmp / "profiles/Default"; prof.mkdir(parents=True)
R = me.R2Profile(prof); R.loader = "bepinex"
def pkg(name, deps=(), ver="1.0.0"): return {"full_name": f"Own-{name}", "namespace": "Own", "name": name, "version": ver, "dependencies": list(deps), "description": "d", "website": ""}
R.install_package(pkg("Main", ["Own-Lib-1.0.0", "BepInEx-BepInExPack-5.4.2100", "Other-Extra-2.0.0"]), zipf(tmp / "m.zip", {"manifest.json": "{}", "Main.dll": "m"}))
m = R.store.get("Own-Main")
check("dep_key", mx.dep_key("Own-Lib-1.0.0") == "Own-Lib" and mx.dep_key("junk") == "")
check("missing deps lists the ones not installed (loader not counted)", mx.missing_deps(R, m) == ["Own-Lib", "Other-Extra"], mx.missing_deps(R, m))
R.install_package(pkg("Lib"), zipf(tmp / "l.zip", {"manifest.json": "{}", "Lib.dll": "l"}))
check("after installing one, only the other is missing", mx.missing_deps(R, m) == ["Other-Extra"])
check("case does not matter", mx.missing_deps(R, {**m, "dependencies": ["own-lib-1.0.0"]}) == [])
check("a foreign mod has no missing deps", mx.missing_deps(R, {"foreign": True, "dependencies": ["A-B-1.0.0"]}) == [])
check("dependents", mx.dependents(R, "Own-Lib") == ["Main"] and mx.dependents(R, "Own-Main") == [], mx.dependents(R, "Own-Lib"))
check("text", mx.missing_text(["A-One", "B-Two"]) == "One, Two" and "and 2 more" in mx.missing_text([f"A-N{i}" for i in range(6)]))

# ---------------- clean-up finder
fol = D.addons
(fol / "pak77_dir.vpk").write_text("stray")
(fol / "notes.txt").write_text("hi")
(fol / "pak02_dir.vpk.disabled")           # (owned by Beta, already there)
orph = {r for r, _s, _p in mx.find_orphans(D)}
check("orphans: files no mod owns", orph == {"pak77_dir.vpk", "notes.txt"}, orph)
check("orphans: a switched-off owned file is not an orphan", "pak02_dir.vpk.disabled" not in orph)
(fol / ".toolbox-managed.json").write_text("{}")
check("orphans: the manager's own marker files are ignored", ".toolbox-managed.json" not in {r for r, _s, _p in mx.find_orphans(D)})
check("orphans: managers without a folder give nothing", mx.find_orphans(R) == [])
fol2, owned = C.scan_folder()
(fol2 / "Stray.pak").write_text("s")
check("orphans in ~mods", {r for r, _s, _p in mx.find_orphans(C)} == {"Stray.pak"})
# missing
os.remove(fol / "pak04_dir.vpk")
check("missing: files gone", [m["name"] for m in mx.find_missing(D)] == ["Delta"], mx.find_missing(D))
D.remove(4)
# duplicates by name and by identical files
D.install(10, "Cool Skin v1.2", zipf(tmp / "c1.zip", {"c.vpk": "SAME" * 100}), "1.2")
D.install(11, "Cool Skin", zipf(tmp / "c2.zip", {"c.vpk": "SAME" * 100}), "1.0")
D.install(12, "Renamed", zipf(tmp / "c3.zip", {"c.vpk": "SAME" * 100}), "1")
D.install(13, "Different", zipf(tmp / "c4.zip", {"c.vpk": "OTHER" * 100}), "1")
g = mx.find_duplicates(D)
names = sorted(sorted(m["name"] for m in x["mods"]) for x in g)
check("duplicates: same name (version words ignored)", any(set(["Cool Skin", "Cool Skin v1.2"]) <= set(n) for n in names), names)
check("duplicates: identical files under another name", any("Renamed" in n for n in names), names)
check("duplicates: different mod not listed", not any("Different" in n for n in names), names)
check("normalizing names", mx._norm_name("Cool Skin (Already installed) v1.2.3") == mx._norm_name("cool-skin") == "coolskin")
os.remove(fol / D.store.get(13)["files"][0])
f = mx.findings(D)
kinds = {x["kind"] for x in f}
check("findings: all kinds", kinds == {"orphan", "missing", "duplicate"}, kinds)
check("findings carry what the window needs", all("title" in x and "detail" in x for x in f))
# big files: end differs
bigA = tmp / "A.bin"; bigB = tmp / "B.bin"
bigA.write_bytes(b"x" * (3 << 20) + b"A"); bigB.write_bytes(b"x" * (3 << 20) + b"B")
check("fingerprint differs when only the end differs", mx._fingerprint(bigA) != mx._fingerprint(bigB))

# ---------------- clock
t = [100.0]
c = mx.InstallClock(now=lambda: t[0])
check("no guess before anything runs", c.eta() is None and c.wait_estimate([5]) is None and c.pct() == 0)
c.start(10_000_000)
t[0] += 5; c.tick(10)
check("eta from progress: 10% in 5s -> 45s left", abs(c.eta() - 45) < 0.01, c.eta())
t[0] += 5; c.tick(50)
check("eta follows the recent speed", abs(c.eta() - 10.0) < 0.01, c.eta())
t[0] += 1; c.tick(100)
check("done = 0", c.eta() == 0.0)
c.finish()
check("speed learned (bytes/s)", c.speed > 0 and abs(c.speed - 10_000_000 / 11) < 1, c.speed)
check("estimate for waiting mods with known sizes", abs(c.wait_estimate([5_000_000, 5_000_000]) - 10_000_000 / c.speed) < 0.01)
check("unknown size -> uses the average time", abs(c.wait_estimate([0, 1]) - 2 * c.avg_secs) < 0.01)
check("nothing waiting = 0", c.wait_estimate([]) == 0.0)
check("tick without start is ignored", mx.InstallClock().tick(5) is None)
c.start(0); t[0] += 4; c.tick(0)
check("no progress yet: unknown", c.eta() is None)
check("fmt_eta", mx.fmt_eta(None) == "" and mx.fmt_eta(3) == "a few seconds" and mx.fmt_eta(30) == "under a minute" and mx.fmt_eta(300) == "about 5 min" and mx.fmt_eta(3600) == "about 1 h" and mx.fmt_eta(5400) == "about 1 h 30 min", [mx.fmt_eta(x) for x in (3, 30, 300, 3600, 5400)])
# ---------------- quarantine and settings
stray = fol / "pak77_dir.vpk"
new = mx.quarantine(D, stray)
check("stray file moved out of the folder, content kept", not stray.exists() and new.read_text() == "stray" and "stray files" in str(new), new)
(fol / "pak77_dir.vpk").write_text("again")
new2 = mx.quarantine(D, fol / "pak77_dir.vpk")
check("a second file with the same name does not overwrite", new2 != new and new.read_text() == "stray" and new2.read_text() == "again")
check("missing_deps: names about to be installed count as there", mx.missing_deps(R, m, also=["Other-Extra"]) == [])
check("missing_deps: a manager without installed_names gives nothing", mx.missing_deps(D, {"dependencies": ["A-B-1.0.0"]}) == [])
mx.BACKUPS_ON = False
D.install(13, "Different", zipf(tmp / "c5.zip", {"c.vpk": "NEW" * 100}), "2")
check("the setting switches backups off", not mx.has_backup(D, 13))
mx.BACKUPS_ON = True
D.install(13, "Different", zipf(tmp / "c6.zip", {"c.vpk": "NEWER" * 100}), "3")
check("and on", mx.has_backup(D, 13))
# a removed mod can still be brought back from a backup made before removing
mx.backup_mod(D, 13, "before removing", force=True)
D.remove(13)
mx.restore_backup(D, 13)
check("restoring a removed mod works", D.store.get(13) is not None and D.store.get(13)["version"] == "3" and (fol / D.store.get(13)["files"][0]).read_text() == "NEWER" * 100)
# ---------------- small files are copied (edited in place later), big ones may be linked
small = tmp / "small.ini"; small.write_text("a=1")
mx._copy_in(small, tmp / "kept" / "small.ini")
small.write_text("a=2")
check("a small file is a real copy: editing the original does not change the kept one", (tmp / "kept" / "small.ini").read_text() == "a=1")
big = tmp / "big.pak"; big.write_bytes(b"x" * (mx.LINK_MIN_BYTES + 10))
mx._copy_in(big, tmp / "kept" / "big.pak")
check("a big file is kept with the right size (linked or copied)", (tmp / "kept" / "big.pak").stat().st_size == big.stat().st_size)
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
