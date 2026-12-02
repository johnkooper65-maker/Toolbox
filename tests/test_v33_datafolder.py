"""33.0: Settings > Your data > Data folder: engine in portable.py (pick a folder, copy, use as it is, go back, start-up, last changes)."""
import os, sys, json, tempfile, time
from pathlib import Path
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from toolbox_app import portable as P
FAILS = []
def check(name, ok, extra=""):
    print(("ok   " if ok else "FAIL ") + name + ((" " + str(extra)) if (extra and not ok) else ""))
    if not ok: FAILS.append(name)
def mk(p, text="x", mtime=None):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding="utf-8")
    if mtime: os.utime(p, (mtime, mtime))
def jread(p): return json.loads(Path(p).read_text(encoding="utf-8"))

home = Path(tempfile.mkdtemp()); stick = Path(tempfile.mkdtemp()); base = Path(tempfile.mkdtemp())
ddata, dcfg = P.default_paths(home)
mk(ddata / "icons" / "a.png", "PNGDATA"); mk(ddata / "bg.json", json.dumps({"path": str(ddata / "icons" / "a.png")}))
for name in ("rollback", "spicychat_web", "quarantine"): mk(ddata / name / "f.bin", "PC-BOUND")
mk(ddata / "error.log", "log")
for name in ("rvc", "engines", "modmanager"): mk(ddata / name / "sub" / "big.bin", "H" * 1000)
dcfg.write_text(json.dumps({"settings": {"dark": True, "autostart": True}, "icon": str(ddata / "icons" / "a.png"), "keys": {"x": "1"}}))

check("no choice yet: the user folder is used", P.regular_paths(home) == (ddata, dcfg) and P.read_location(home) == {})
loc = P.resolve(base=base, home=home)
check("resolve: the user folder", loc.data_dir == ddata and loc.config_path == dcfg and not loc.portable and not loc.note)

# ---- folder_for / folder_state
check("a plain folder gets a ToolboxData folder inside", P.folder_for(stick) == stick / "ToolboxData")
check("a folder called ToolboxData is used itself", P.folder_for(stick / "ToolboxData") == stick / "ToolboxData")
st = P.folder_state(stick, home)
check("state of an empty folder", st["error"] == "" and not st["has_data"] and not st["same"] and st["root"] == stick / "ToolboxData")
check("state: folder that does not exist", P.folder_state(stick / "nope", home)["error"] != "")
check("state: nothing picked", P.folder_state("", home)["error"] != "")
check("state: a folder inside the current data folder is refused", P.folder_state(ddata / "icons", home)["error"] != "")
check("state: the user folder itself is fine (ToolboxData goes inside it)", P.folder_state(home, home)["error"] == "" and P.folder_state(home, home)["root"] == home / "ToolboxData")

# ---- estimate / heavy
nf, nb = P.estimate(False, home); nf2, nb2 = P.estimate(True, home)
check("estimate leaves out PC-bound and big downloads", nf == 2 and nb2 - nb == 3000 and nf2 == 5, (nf, nb, nf2, nb2))
check("heavy_present lists the big downloads with sizes", sorted(P.heavy_present(home)) == [("engines", 1000), ("modmanager", 1000), ("rvc", 1000)], P.heavy_present(home))
# ---- change_folder: copy
rep = P.change_folder(stick, home=home, clock=lambda: 5000.0)
root = stick / "ToolboxData"; cdata, ccfg = P.custom_paths(root)
check("copied the files", (cdata / "icons" / "a.png").read_text() == "PNGDATA" and rep.files >= 2, rep.files)
cfg = jread(ccfg)
check("copied the settings", cfg["settings"]["dark"] is True and cfg["keys"] == {"x": "1"})
check("paths inside the data are pointed at the new place", cfg["icon"] == str(cdata / "icons" / "a.png") and
      jread(cdata / "bg.json")["path"] == str(cdata / "icons" / "a.png"), (cfg["icon"], jread(cdata / "bg.json")))
check("PC-bound things were not copied", not any((cdata / n).exists() for n in ("rollback", "spicychat_web", "quarantine", "error.log")))
check("big downloads were not copied by default", not any((cdata / n).exists() for n in ("rvc", "engines", "modmanager")))
check("the old data is still there (nothing moved or deleted)", (ddata / "icons" / "a.png").exists() and dcfg.exists())
check("the choice is saved", P.read_location(home)["folder"] == str(root) and P.read_location(home)["since"] == 5000.0)
check("regular_paths follows the choice", P.regular_paths(home) == (cdata, ccfg))
check("state file written", jread(cdata / P.STATE_NAME)["data_dir"] == str(cdata))
try: P.change_folder(stick, home=home); check("same folder again is refused", False)
except P.PortableError as e: check("same folder again is refused", "already" in str(e))
check("a restart is needed while the run uses the old place", P.pending_folder_restart(ddata, home=home, base=base))
check("no restart once the run uses it", not P.pending_folder_restart(cdata, home=home, base=base))

# with_heavy copies the big downloads too (but never the PC-bound ones)
tgt = Path(tempfile.mkdtemp()); home7 = Path(tempfile.mkdtemp()); d7, c7 = P.default_paths(home7)
for name in ("rollback", "spicychat_web", "quarantine"): mk(d7 / name / "f.bin", "PC-BOUND")
mk(d7 / "error.log", "log")
for name in ("rvc", "engines", "modmanager"): mk(d7 / name / "sub" / "big.bin", "H" * 1000)
c7.write_text("{}")
P.change_folder(tgt, home=home7, with_heavy=True); tdata_h = P.custom_paths(tgt / "ToolboxData")[0]
check("with_heavy copies the big downloads", all((tdata_h / n / "sub" / "big.bin").exists() for n in ("rvc", "engines", "modmanager")))
check("with_heavy still leaves the PC-bound things", not any((tdata_h / n).exists() for n in ("rollback", "spicychat_web", "quarantine", "error.log")))
# ---- start-up
loc = P.resolve(base=base, home=home)
check("resolve: the picked folder", loc.data_dir == cdata and loc.config_path == ccfg and not loc.portable and not loc.note)
# unplugged: this PC's data with a note, the choice stays
gone = stick.with_name(stick.name + "_gone"); stick.rename(gone)
loc = P.resolve(base=base, home=home)
check("unreachable folder: the user folder and a note", loc.data_dir == ddata and "can't be reached" in loc.note and not loc.portable, loc.note)
check("... and the choice is kept", P.read_location(home)["folder"] == str(root))
check("... no restart is asked for then", not P.pending_folder_restart(ddata, home=home, base=base))
gone.rename(stick)
# the stick got another drive letter: paths in the data follow
moved = Path(tempfile.mkdtemp()) / "ToolboxData"
import shutil; shutil.copytree(root, moved)
json.dump({"folder": str(moved), "since": 1.0, "from": ""}, open(P.location_file(home), "w"))
loc = P.resolve(base=base, home=home)
mdata, mcfg = P.custom_paths(moved)
check("a moved folder: paths follow it", jread(mcfg)["icon"] == str(mdata / "icons" / "a.png") and
      jread(mdata / "bg.json")["path"] == str(mdata / "icons" / "a.png"), jread(mcfg)["icon"])
json.dump({"folder": str(root), "since": 5000.0, "from": ""}, open(P.location_file(home), "w"))

# ---- portable mode wins while it is on, and the flag file is untouched by all this
P.flag_path(base).write_text("{}")
loc = P.resolve(base=base, home=home)
check("portable mode wins over the picked folder", loc.portable and loc.data_dir == P.portable_paths(base)[0])
check("no folder restart is asked while portable is on", not P.pending_folder_restart(ddata, home=home, base=base))
P.flag_path(base).unlink()

# ---- an existing Toolbox folder (the second PC)
home2 = Path(tempfile.mkdtemp()); d2, c2 = P.default_paths(home2)
mk(d2 / "icons" / "mine.png", "MINE"); mk(d2 / "shared.txt", "from pc2", mtime=time.time())
c2.write_text(json.dumps({"settings": {"dark": False, "lang": "nl"}, "only_here": 1}))
old = time.time() - 1000
mk(cdata / "shared.txt", "from pc1", mtime=old - 5000)
st = P.folder_state(stick, home2)
check("an existing Toolbox folder is recognised and used as it is (not nested)", st["has_data"] and st["root"] == root, st)
# merge: only what is missing
rep = P.change_folder(stick, mode="merge", home=home2)
check("merge adds only what the folder lacks", (cdata / "icons" / "mine.png").read_text() == "MINE" and
      (cdata / "shared.txt").read_text() == "from pc1")
c = jread(ccfg)
check("merge keeps the folder's own settings", c["settings"]["dark"] is True and "lang" not in c["settings"])
check("merge adds missing top-level settings", c.get("only_here") == 1)
P.reset_folder(home2) if P.read_location(home2) else None
# use: nothing is copied
home3 = Path(tempfile.mkdtemp()); d3, c3 = P.default_paths(home3); mk(d3 / "pc3only.txt", "3")
rep = P.change_folder(stick, mode="use", home=home3)
check("use copies nothing", not (cdata / "pc3only.txt").exists() and rep.files == 0 and rep.settings == 0)
check("use still saves the choice", P.read_location(home3)["folder"] == str(root))
# copy: newer files from this PC go over older ones there
home4 = Path(tempfile.mkdtemp()); d4, c4 = P.default_paths(home4)
mk(d4 / "shared.txt", "newer from pc4", mtime=time.time()); c4.write_text(json.dumps({"settings": {"dark": False}}))
os.utime(cdata / "shared.txt", (old, old))
rep = P.change_folder(stick, mode="copy", home=home4)
check("copy: this PC's newer file replaces the older one there", (cdata / "shared.txt").read_text() == "newer from pc4")
try: P.change_folder(stick, mode="bogus", home=home4); check("unknown mode refused", False)
except P.PortableError: check("unknown mode refused", True)

# ---- last changes of a run that started before the pick (finish)
home5 = Path(tempfile.mkdtemp()); d5, c5 = P.default_paths(home5); mk(d5 / "a.txt", "1"); c5.write_text("{}")
target = Path(tempfile.mkdtemp())
t0 = time.time()
P.change_folder(target, home=home5, clock=lambda: t0 + 10)         # picked "during this run" (after _STARTED)
P._STARTED = t0 - 5
(P.custom_paths(target / "ToolboxData")[0] / "a.txt").write_text("EDITED IN THE FOLDER")
mk(d5 / "late.txt", "changed after the pick", mtime=t0 + 20)
r = P.finish(False, d5, c5, base=base, home=home5)
tdata = P.custom_paths(target / "ToolboxData")[0]
check("finish copies what changed after the pick", (tdata / "late.txt").exists() and r is not None and r.files >= 1)
check("finish: a file that did not change after the pick is left alone", (tdata / "a.txt").read_text() == "EDITED IN THE FOLDER")
# a run that already uses the folder does nothing
check("finish: nothing to do when the run uses the picked folder", P.finish(False, tdata, P.custom_paths(target / "ToolboxData")[1], base=base, home=home5) is None)
# reset: copy back and forget
mk(tdata / "from_folder.txt", "made in the folder", mtime=time.time() + 5)
rep = P.reset_folder(home5)
check("reset copies back what changed", (d5 / "from_folder.txt").exists())
check("reset forgets the choice", P.read_location(home5) == {} and not P.location_file(home5).exists())
try: P.reset_folder(home5); check("reset without a choice is refused", False)
except P.PortableError: check("reset without a choice is refused", True)
# the choice removed during the run: what the run changed in the folder goes to the user folder
home6 = Path(tempfile.mkdtemp()); d6, c6 = P.default_paths(home6); mk(d6 / "x.txt", "1"); c6.write_text("{}")
t6 = Path(tempfile.mkdtemp()); P.change_folder(t6, home=home6, clock=lambda: 1.0)
tdata6, tcfg6 = P.custom_paths(t6 / "ToolboxData")
P._STARTED = time.time() - 50
mk(tdata6 / "during_run.txt", "edit", mtime=time.time())
P.location_file(home6).unlink()
r = P.finish(False, tdata6, tcfg6, base=base, home=home6)
check("finish after the choice was removed copies the run's changes to the user folder", (d6 / "during_run.txt").exists())
# a damaged location file counts as no choice
mk(P.location_file(home6), "{{not json")
check("a damaged location file is ignored", P.read_location(home6) == {} and P.regular_paths(home6) == P.default_paths(home6))
mk(P.location_file(home6), json.dumps({"folder": 5}))
check("a location file with a wrong type is ignored", P.read_location(home6) == {})
print("FAILS:", FAILS)
sys.exit(1 if FAILS else 0)
