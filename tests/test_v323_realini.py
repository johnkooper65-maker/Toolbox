"""A real Blue Star mod.ini (Murder Drones Character Pack #1: backslash paths, an option called Disabled that has no files)."""
import os, sys, tempfile, zipfile
os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import modmgr_engine as me
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
ini = Path(__file__).resolve().parent.joinpath("fixtures", "murder_drones_mod.ini").read_bytes()
info = me.parse_mod_ini(ini.decode("utf-8-sig"))
tmp = Path(tempfile.mkdtemp())
check("parsed: 3 groups, 24 files, backslashes read as folders", len(info["groups"]) == 3 and len(info["files"]) == 24 and info["files"][0][0] == "Uzi Doorman/mod_P.pak", info["files"][:1])
z = tmp / "m.zip"
with zipfile.ZipFile(z, "w") as f:
    f.writestr("mod.ini", ini)
    for k, _ in info["files"]: f.writestr(k, k)
cw = tmp / "CW"; (cw / "UNION/Content/Paks").mkdir(parents=True); (cw / "UNION/Content/Paks/pakchunk0.pak").write_text("g")
C = me.CrossWorlds(cw, tmp / "cw.json")
e = C.install("md", "x", z)
MD = cw / "UNION/Content/Paks/~mods"
live = lambda: sorted(p.relative_to(MD).as_posix().split("/", 1)[1] for p in MD.rglob("*") if p.is_file())
check("name, version, creator from the ini", (e["name"], e["version"], e["author"]) == ("Murder Drones Character Pack #1", "1.0", "SonicProGaming"), e)
check("first option of each group is on", live() == [f"{d}/mod_P.{x}" for d in ("Serial Designation N", "Serial Designation V", "Uzi Doorman") for x in ("pak", "ucas", "utoc")], live())
C.set_options("md", {"Uzi Doorman": ["UziCyn Over AI Blaze"], "Serial Designation N": ["Disabled"], "Serial Designation V": ["Over AI Rouge"]})
check("picked options on, 'Disabled' puts nothing in the game", live() == [f"{d}/mod_P.{x}" for d in ("Serial Designation V (AI)", "UziCyn Doorman (AI)") for x in ("pak", "ucas", "utoc")], live())
check("selection kept", [g["selected"] for g in C.option_groups("md")] == [["UziCyn Over AI Blaze"], ["Disabled"], ["Over AI Rouge"]])
C.install("md", "x", z)
check("an update keeps the picks", [g["selected"] for g in C.option_groups("md")] == [["UziCyn Over AI Blaze"], ["Disabled"], ["Over AI Rouge"]])
C.remove("md")
check("remove leaves nothing", not any(MD.rglob("*")) if MD.exists() else True)
print("FAILS:", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
