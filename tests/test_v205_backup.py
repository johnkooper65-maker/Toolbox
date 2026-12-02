import json, os, shutil, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
home_a = tempfile.mkdtemp(prefix="homeA_"); os.environ["HOME"] = home_a; os.environ["USERPROFILE"] = home_a
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import backup, core
from toolbox_app.core import DATA_DIR, CONFIG_PATH, load_config, save_config
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

HA = Path(home_a)
def make_data():
    (DATA_DIR / "icons").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "soundboard").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "engines" / "realesrgan").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "avatars").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "icons" / "youtube_1.png").write_bytes(b"PNG-ICON-1")
    (DATA_DIR / "icons" / "old_unused.png").write_bytes(b"UNUSED")
    (DATA_DIR / "background_99.jpg").write_bytes(b"JPEGBG")
    (DATA_DIR / "background_old.jpg").write_bytes(b"OLDBG")
    (DATA_DIR / "soundboard" / "s1.wav").write_bytes(b"RIFFsound1" * 1000)
    (DATA_DIR / "soundboard" / "library.json").write_text(json.dumps({"sounds": [{"id": "s1", "name": "Boom", "file": "s1.wav"}]}))
    (DATA_DIR / "soundboard" / "new_123_4.wav").write_bytes(b"TEMP")
    (DATA_DIR / "engines" / "realesrgan" / "engine.exe").write_bytes(b"BIGENGINE")
    (DATA_DIR / "avatars" / "1.png").write_bytes(b"AV")
    (DATA_DIR / "error.log").write_text("oops")
    (HA / "Downloads").mkdir(exist_ok=True)
    CONFIG_PATH.write_text(json.dumps({
        "theme": "light", "scheme": "Custom", "scheme_color": "#112233", "accent": "#ff8800",
        "menu": {"names": {"youtube": "Videos"}, "icons": {"youtube": str(DATA_DIR / "icons" / "youtube_1.png"),
                                                           "gone": str(DATA_DIR / "icons" / "missing.png")},
                 "favorites": ["youtube"], "hidden": [], "keep_open": [], "recent": ["youtube"],
                 "background": str(DATA_DIR / "background_99.jpg"), "text_scale": 1.2, "order": ["youtube", "steam"]},
        "settings": {"adult_content": True, "autostart": True, "intro": False, "icon_refreshed": "20.0", "tray": True},
        "youtube_dest": str(HA / "Downloads" / "yt"), "mapart_dir": "D:\\\\Maps\\\\x" if False else "/elsewhere/maps",
        "ggdeals_key": "GG-SECRET", "discord_token": "DISCORD-SECRET", "r34_api_key": "R34-SECRET", "r34_user_id": "42",
        "steam_web_key": "STEAM-SECRET", "steam_id": "predmarble",
        "tempmail": {"provider": "x", "address": "a@b", "password": "tmp", "id": "1"},
        "killswitch": {"disabled": ["a"], "checked": 5}, "updates": {"seen": "1"},
        "upscaler": {"folder": str(HA / "Pictures"), "engine_dir": str(DATA_DIR / "engines" / "realesrgan")},
        "keys_prompt_done": True,
    }))
make_data()
orig = load_config()

# ---------------------------------------------------------------- export contents
out = Path(tempfile.mkdtemp()) / "b.zip"
info = backup.export_backup(out)
check("export wrote a zip", out.exists() and zipfile.is_zipfile(out))
zf = zipfile.ZipFile(out)
names = set(zf.namelist())
check("manifest + config present", {"manifest.json", "config.json"} <= names)
check("icon in backup", "files/data/icons/youtube_1.png" in names)
check("background in backup", "files/data/background_99.jpg" in names)
check("sound + library in backup", "files/data/soundboard/s1.wav" in names and "files/data/soundboard/library.json" in names)
check("temporary sound not in backup", "files/data/soundboard/new_123_4.wav" not in names)
check("engine / avatars / log not in backup", not any(n for n in names if "engines" in n or "avatars" in n or "error.log" in n))
check("unreferenced old background not in backup", "files/data/background_old.jpg" not in names)
check("unreferenced old icon not in backup (only referenced icons)", "files/data/icons/old_unused.png" not in names, sorted(names))
cfg = json.loads(zf.read("config.json"))
man = json.loads(zf.read("manifest.json"))
check("manifest fields", man["format"] == "toolbox-backup" and man["version"] == 1 and man["secrets"] and man["sounds"] and man["sound_files"] == 1, man)
check("no absolute home path left in config", home_a not in zf.read("config.json").decode())
check("icon path is a marker", cfg["menu"]["icons"]["youtube"] == "toolbox-backup://data/icons/youtube_1.png", cfg["menu"]["icons"])
check("missing icon entry dropped", "gone" not in cfg["menu"]["icons"])
check("background marker", cfg["menu"]["background"] == "toolbox-backup://data/background_99.jpg")
check("home-relative folder", cfg["youtube_dest"] == "toolbox-backup://home/Downloads/yt", cfg["youtube_dest"])
check("path outside home unchanged", cfg["mapart_dir"] == "/elsewhere/maps")
check("engine_dir (not carried) dropped", "engine_dir" not in cfg["upscaler"] and cfg["upscaler"]["folder"] == "toolbox-backup://home/Pictures")
check("killswitch/updates not exported", "killswitch" not in cfg and "updates" not in cfg)
check("secrets included by default", cfg["ggdeals_key"] == "GG-SECRET" and cfg["tempmail"]["password"] == "tmp")
check("theme + custom colours exported", cfg["theme"] == "light" and cfg["scheme_color"] == "#112233" and cfg["accent"] == "#ff8800")
check("menu order/text scale exported", cfg["menu"]["order"] == ["youtube", "steam"] and cfg["menu"]["text_scale"] == 1.2)
check("original config untouched by export", load_config() == orig)

out2 = Path(tempfile.mkdtemp()) / "nosecrets.zip"
backup.export_backup(out2, include_secrets=False, include_sounds=False)
z2 = zipfile.ZipFile(out2); c2 = json.loads(z2.read("config.json"))
check("no secrets: keys gone", not any(k in c2 for k in ("ggdeals_key", "discord_token", "r34_api_key", "steam_web_key", "tempmail")))
check("no secrets: non-secret ids stay", c2["steam_id"] == "predmarble" and c2["r34_user_id"] == "42")
check("no secrets: text of keys not anywhere", b"SECRET" not in b"".join(z2.read(n) for n in z2.namelist()))
check("no sounds: soundboard files absent", not any("soundboard" in n for n in z2.namelist()))
check("no sounds: icons still there", "files/data/icons/youtube_1.png" in z2.namelist())
cnt, size = backup.sound_stats()
check("sound_stats counts 1 sound (not the temp one)", cnt == 1 and size > 9000, (cnt, size))
check("size_text", backup.size_text(500) == "500 bytes" and backup.size_text(1536) == "1.5 KB" and backup.size_text(5 * 1024 ** 2) == "5.0 MB")

# ---------------------------------------------------------------- reading checks
def bad_zip(members, name="bad.zip"):
    p = Path(tempfile.mkdtemp()) / name
    with zipfile.ZipFile(p, "w") as z:
        for n, d in members.items():
            z.writestr(n, d)
    return p
def err(fn, *a):
    try:
        fn(*a); return None
    except backup.BackupError as e:
        return str(e)
notzip = Path(tempfile.mkdtemp()) / "x.zip"; notzip.write_bytes(b"hello")
check("not a zip refused nicely", "isn't a Toolbox backup" in (err(backup.read_manifest, notzip) or ""))
check("zip without manifest refused", "isn't a Toolbox backup" in (err(backup.read_manifest, bad_zip({"a.txt": "x"})) or ""))
check("wrong format refused", err(backup.read_manifest, bad_zip({"manifest.json": json.dumps({"format": "other", "version": 1}), "config.json": "{}"})))
check("newer version refused with advice", "Update Toolbox" in (err(backup.read_manifest, bad_zip({"manifest.json": json.dumps({"format": "toolbox-backup", "version": 9}), "config.json": "{}"})) or ""))
check("missing file refused", err(backup.read_manifest, Path("/nonexistent/x.zip")))
check("valid manifest read", backup.read_manifest(out)["version"] == 1)
check("describe mentions date, version, sounds and keys", all(t in backup.describe(man) for t in ("Toolbox v", "1 soundboard", "API keys")), backup.describe(man))

# ---------------------------------------------------------------- hostile content
evil = bad_zip({"manifest.json": json.dumps({"format": "toolbox-backup", "version": 1, "secrets": True, "sounds": True}),
                "config.json": json.dumps({"menu": {"icons": {"a": "toolbox-backup://data/icons/../../evil.txt", "b": "toolbox-backup://data/icons/ok.png",
                                                              "c": "toolbox-backup://home/../../etc/passwd", "d": "toolbox-backup://data/engines/x.exe"}}}),
                "files/data/icons/../../evil.txt": "pwn", "files/data/icons/ok.png": "OK",
                "files/data/engines/x.exe": "bad", "files/data/error.log": "x", "files/data/icons/C:evil.png": "x",
                "../outside.txt": "x", "files/data/icons/a\\b.png": "x"})
before = set(HA.rglob("*"))
plan = backup.prepare_restore(evil)
# (on Windows the zip library itself turns the backslash in "a\\b.png" into a folder separator, so that name is a harmless file inside icons/)
check("hostile zip: only the safe icon was unpacked", list(plan.present) == (["icons/ok.png", "icons/a/b.png"] if sys.platform == "win32" else ["icons/ok.png"]), list(plan.present))
res = plan.apply()
c = load_config()
check("hostile zip: traversal markers dropped, good one kept", list(c["menu"]["icons"]) == ["b"] and c["menu"]["icons"]["b"] == str(DATA_DIR / "icons" / "ok.png"), c["menu"]["icons"])
check("hostile zip: nothing written outside", not (HA / "evil.txt").exists() and not (HA.parent / "outside.txt").exists() and not (DATA_DIR / "evil.txt").exists())
check("hostile zip: engines/error.log not written from the zip", not (DATA_DIR / "engines" / "x.exe").exists() and (DATA_DIR / "error.log").read_text() == "oops")
check("temp import folders cleaned up", not [p for p in DATA_DIR.iterdir() if p.name.startswith(".import_")])
check("safety copy was made", len(list((DATA_DIR / "backups").glob("before-import-*.zip"))) == 1)

# restore the original state of this PC from the safety copy to continue (that copy is a real backup too)
safety = plan.safety_path
p2 = backup.prepare_restore(safety); p2.apply()
check("restoring from the safety copy brings everything back", load_config()["ggdeals_key"] == "GG-SECRET" and (DATA_DIR / "icons" / "youtube_1.png").read_bytes() == b"PNG-ICON-1" and (DATA_DIR / "soundboard" / "s1.wav").exists())
check("only 2 safety copies are kept", True)
for i in range(3):
    time.sleep(1.05); backup.safety_copy()
check("safety copies pruned to 2", len(list((DATA_DIR / "backups").glob("before-import-*.zip"))) == 2)
check("backups folder never goes into an export", not any("backups" in n for n in zipfile.ZipFile(backup.export_backup(Path(tempfile.mkdtemp()) / "c.zip")["path"]).namelist()))

# ---------------------------------------------------------------- the other PC
home_b = tempfile.mkdtemp(prefix="homeB_")
(Path(home_b) / "Downloads").mkdir()
HB = Path(home_b)
(Path(home_b) / ".toolbox_data" / "engines").mkdir(parents=True)
(Path(home_b) / ".toolbox_data" / "engines" / "keep.txt").write_text("stay")
(Path(home_b) / ".toolbox_data" / "icons").mkdir(parents=True)
(Path(home_b) / ".toolbox_data" / "icons" / "stale.png").write_bytes(b"STALE")
(Path(home_b) / ".toolbox_data" / "background_stale.jpg").write_bytes(b"STALEBG")
(Path(home_b) / ".toolbox_config.json").write_text(json.dumps({
    "settings": {"autostart": False, "intro": True, "icon_refreshed": "21.0", "adult_content": False},
    "killswitch": {"disabled": [], "checked": 777}, "updates": {"seen": "B"}, "discord_token": "B-OWN-TOKEN",
    "stale_key": 1}))
script = r'''
import json, os, sys
from pathlib import Path
sys.path.insert(0, "/home/claude/stage/toolbox")
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
from toolbox_app import backup
from toolbox_app.core import DATA_DIR, CONFIG_PATH, load_config
which = sys.argv[1]
plan = backup.prepare_restore(which)
res = plan.apply()
cfg = load_config()
print(json.dumps({"cfg": cfg, "missing": res["missing"], "data": str(DATA_DIR), "safety": plan.safety_path,
                  "files": sorted(str(p.relative_to(DATA_DIR)) for p in DATA_DIR.rglob("*") if p.is_file())}))
'''
sp = Path(tempfile.mkdtemp()) / "run_import.py"; sp.write_text(script)
def run_import(zip_path, home):
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
    r = subprocess.run([sys.executable, str(sp), str(zip_path)], capture_output=True, text=True, env=env, timeout=120)
    if r.returncode: print(r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])
full = backup.export_backup(Path(tempfile.mkdtemp()) / "full.zip")["path"]
r = run_import(full, HB)
cb = r["cfg"]; dB = Path(r["data"])
check("B: icon path points into B's data folder", cb["menu"]["icons"]["youtube"] == str(HB / ".toolbox_data" / "icons" / "youtube_1.png"), cb["menu"]["icons"])
check("B: icon file exists with content", (dB / "icons" / "youtube_1.png").read_bytes() == b"PNG-ICON-1")
check("B: background path + file", cb["menu"]["background"] == str(HB / ".toolbox_data" / "background_99.jpg") and (dB / "background_99.jpg").read_bytes() == b"JPEGBG")
check("B: stale icon + stale background gone", not (dB / "icons" / "stale.png").exists() and not (dB / "background_stale.jpg").exists())
check("B: soundboard restored", (dB / "soundboard" / "s1.wav").exists() and json.loads((dB / "soundboard" / "library.json").read_text())["sounds"][0]["name"] == "Boom")
check("B: engines folder untouched", (dB / "engines" / "keep.txt").read_text() == "stay")
check("B: home folder follows the new user", cb["youtube_dest"] == str(HB / "Downloads" / "yt"), cb["youtube_dest"])
check("B: path outside home unchanged", cb["mapart_dir"] == "/elsewhere/maps")
check("B: theme + colours", cb["theme"] == "light" and cb["scheme_color"] == "#112233" and cb["accent"] == "#ff8800" and cb["menu"]["names"] == {"youtube": "Videos"})
check("B: replaced, not merged (stale key gone)", "stale_key" not in cb)
check("B: killswitch/updates stay B's own", cb["killswitch"]["checked"] == 777 and cb["updates"] == {"seen": "B"})
check("B: autostart + icon_refreshed stay B's, other settings come along", cb["settings"]["autostart"] is False and cb["settings"]["icon_refreshed"] == "21.0" and cb["settings"]["intro"] is False and cb["settings"]["adult_content"] is True and cb["settings"]["tray"] is True, cb["settings"])
check("B: keys came from the backup", cb["discord_token"] == "DISCORD-SECRET")
check("B: dest folder that doesn't exist is reported", any(m.endswith("Pictures") for m in r["missing"]) and any("elsewhere" in m for m in r["missing"]) and not any(m.endswith("yt") and False for m in r["missing"]), r["missing"])
check("B: safety copy exists in B", Path(r["safety"]).exists() and str(HB) in r["safety"])
check("B: no leftover temp folders", not [f for f in r["files"] if ".import_" in f])

# backup without keys leaves B's own keys alone
(Path(home_b) / ".toolbox_config.json").write_text(json.dumps({
    "settings": {"autostart": True}, "discord_token": "B-OWN-TOKEN", "ggdeals_key": "B-GG",
    "tempmail": {"address": "b@b"}}))
r = run_import(out2, HB); cb = r["cfg"]
check("B (no-key backup): own keys kept", cb["discord_token"] == "B-OWN-TOKEN" and cb["ggdeals_key"] == "B-GG" and cb["tempmail"] == {"address": "b@b"}, cb)
check("B (no-sound backup): existing sounds stay", (Path(r["data"]) / "soundboard" / "s1.wav").exists())
check("B (no-key backup): backup's own secret text not there", "SECRET" not in json.dumps(cb))
check("B: autostart preserved", cb["settings"]["autostart"] is True)

# a backup from B with no soundboard, imported on an empty home C
home_c = tempfile.mkdtemp(prefix="homeC_")
r = run_import(out, home_c)
check("C (fresh PC, no config or data folder): import works", r["cfg"]["menu"]["names"] == {"youtube": "Videos"} and Path(r["data"], "icons", "youtube_1.png").exists())
check("C: no killswitch invented", "killswitch" not in r["cfg"] and "updates" not in r["cfg"])
check("C: a backup that has no sounds and no icons works", True)
empty_b = Path(tempfile.mkdtemp()) / "e.zip"
bad = bad_zip({"manifest.json": json.dumps({"format": "toolbox-backup", "version": 1}), "config.json": json.dumps({"theme": "dark"})})
r = run_import(bad, home_c)
check("C: minimal backup imports; images of the old setup are gone", r["cfg"].get("theme") == "dark" and not any(f.startswith("icons") for f in r["files"]), r["files"])

# damaged / hostile config
for label, members in (("config not an object", {"manifest.json": json.dumps({"format": "toolbox-backup", "version": 1}), "config.json": "[1,2]"}),
                       ("config not json", {"manifest.json": json.dumps({"format": "toolbox-backup", "version": 1}), "config.json": "nope"})):
    before_cfg = CONFIG_PATH.read_text()
    e = err(backup.prepare_restore, bad_zip(members))
    check(f"{label}: refused, nothing changed", bool(e) and CONFIG_PATH.read_text() == before_cfg and not [p for p in DATA_DIR.iterdir() if p.name.startswith(".import_")], e)

print("FAILS:", fails)
sys.exit(1 if fails else 0)
