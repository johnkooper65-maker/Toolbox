import os, sys, tempfile, time, json
from pathlib import Path
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["APPDATA"] = str(Path(home) / "AppData" / "Roaming")
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import emu_engine as ee, emu_extras as x
from toolbox_app.core import save_config
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (f" {extra}" if extra and not c else ""))
    if not c: fails.append(n)
H = Path(home)
def mk(path, size=10, data=None):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if data is not None else b"\0" * size); return path
exe = mk(H / "emu" / "duckstation.exe")
emu = {"label": "DuckStation (PS1)", "exe": str(exe)}
# ---- BIOS
r = x.check_bios("ps1", emu)
check("PS1 without a BIOS is missing", r.status == "missing" and not r.ok and r.searched, r.status)
check("it says where it looked", any(str(p).endswith("bios") for p in r.searched))
mk(H / "Documents" / "DuckStation" / "bios" / "scph5501.bin", 512 * 1024)
r = x.check_bios("ps1", emu)
check("PS1 with a BIOS is ok", r.status == "ok" and r.ok and r.found[0].name == "scph5501.bin", r.status)
os.remove(H / "Documents" / "DuckStation" / "bios" / "scph5501.bin")
mk(H / "Documents" / "DuckStation" / "bios" / "scph1001.bin", 1000)
r = x.check_bios("ps1", emu)
check("a BIOS of the wrong size is flagged", r.status == "damaged" and r.problems and not r.ok, (r.status, r.problems))
check("report line", r.line().startswith("CHECK:"))
check("consoles without a BIOS give nothing", x.check_bios("snes", {}) is None and x.check_bios("n64", {}) is None)
# portable PS2 next to the program
pexe = mk(H / "pcsx2" / "pcsx2.exe"); mk(H / "pcsx2" / "portable.ini")
mk(H / "pcsx2" / "bios" / "scph70012.bin", 4 * 1024 * 1024)
r = x.check_bios("ps2", {"exe": str(pexe), "label": "PCSX2"})
check("portable PS2 BIOS found", r.status == "ok", r.status)
# DS: all three, optional
mexe = mk(H / "melon" / "melonDS.exe")
r = x.check_bios("nds", {"exe": str(mexe), "label": "melonDS"})
check("DS BIOS is optional when missing", r.status == "optional" and r.ok, r.status)
mk(H / "melon" / "bios7.bin", 16384); mk(H / "melon" / "bios9.bin", 4096)
r = x.check_bios("nds", {"exe": str(mexe), "label": "melonDS"})
check("DS with two of three files stays not-complete", r.status == "optional", r.status)
mk(H / "melon" / "firmware.bin", 262144)
r = x.check_bios("nds", {"exe": str(mexe), "label": "melonDS"})
check("DS complete", r.status == "ok" and len(r.found) == 3, r.status)
mk(H / "melon" / "firmware.bin", 100)
r = x.check_bios("nds", {"exe": str(mexe), "label": "melonDS"})
check("DS firmware wrong size flagged", r.status == "damaged", r.status)
# switch keys
yexe = mk(H / "yuzu" / "yuzu.exe")
r = x.check_bios("switch", {"exe": str(yexe), "label": "Yuzu"})
check("Switch keys missing", r.status == "missing")
mk(Path(os.environ["APPDATA"]) / "yuzu" / "keys" / "prod.keys", 50)
r = x.check_bios("switch", {"exe": str(yexe), "label": "Yuzu"})
check("Switch keys found in AppData", r.status == "ok", r.status)
rex = mk(H / "ryu" / "Ryujinx.exe")
r = x.check_bios("switch", {"exe": str(rex), "label": "Ryujinx (Switch)"})
check("Ryujinx looks in its own folder", r.status == "missing" and any("Ryujinx" in str(p) or "ryu" in str(p) for p in r.searched))
# PS3 firmware dir
rp = mk(H / "rpcs3" / "rpcs3.exe")
check("PS3 firmware missing", x.check_bios("ps3", {"exe": str(rp), "label": "RPCS3"}).status == "missing")
mk(H / "rpcs3" / "dev_flash" / "sys" / "x.sprx", 5)
check("PS3 firmware found", x.check_bios("ps3", {"exe": str(rp), "label": "RPCS3"}).status == "ok")
# library
class Lib:
    pass
lib = Lib(); lib.emulators = {"duckstation": emu, "snes9x": {"label": "Snes9x", "exe": ""}, "melonds": {"label": "melonDS", "exe": str(mexe)}}
lib.games = {"a.cue": {"path": "a.cue", "emulator": "duckstation", "title": "A"}, "b.sfc": {"path": "b.sfc", "emulator": "snes9x", "title": "B"},
             "c.nds": {"path": "c.nds", "emulator": "melonds", "title": "C"}, "a2.cue": {"path": "a2.cue", "emulator": "duckstation", "title": "A2"}}
reps = x.check_library(lib)
check("library check: one report per console, worst first", [r.console for r in reps] == ["nds", "ps1"] and reps[0].status == "damaged", [(r.console, r.status) for r in reps])
reps2 = x.check_emulators(lib)
check("emulator check skips consoles without BIOS", sorted(r.console for r in reps2) == ["nds", "ps1"] and all(hasattr(r, "emulator") for r in reps2))

# ---- save states
game = {"path": str(H / "games" / "Crash Bandicoot SLUS-00594.cue"), "title": "Crash Bandicoot", "emulator": "duckstation"}
mk(game["path"], 50)
sd = H / "Documents" / "DuckStation" / "savestates"
a = mk(sd / "SLUS-00594_1.sav", 100); b = mk(sd / "SLUS-00594_2.sav", 120); mk(sd / "SLUS-00001_1.sav", 9)
os.utime(a, (time.time() - 500, time.time() - 500))
st = x.find_states(game, emu)
check("DuckStation states of this game only, newest first", [s.path.name for s in st] == ["SLUS-00594_2.sav", "SLUS-00594_1.sav"], [s.path.name for s in st])
check("slot numbers", [s.slot for s in st] == ["2", "1"], [s.slot for s in st])
lab = st[0].label()
check("label has slot, date, size", lab[0] == "Slot 2" and len(lab[1]) == 16 and "B" in lab[2], lab)
# mGBA next to the ROM
rom = mk(H / "gba" / "Metroid.gba", 100)
mk(H / "gba" / "Metroid.ss1", 30); mk(H / "gba" / "Metroid.ss3", 31); mk(H / "gba" / "Other.ss1", 5)
g2 = {"path": str(rom), "title": "Metroid", "emulator": "mgba"}
st = x.find_states(g2, {"label": "mGBA", "exe": ""})
check("states next to the ROM", sorted(s.path.name for s in st) == ["Metroid.ss1", "Metroid.ss3"], [s.path.name for s in st])
mk(H / "gba" / "Metroid.000", 3)
check("snes9x style numbered state matches", "Metroid.000" in [s.path.name for s in x.find_states(g2, {"label": "x", "exe": ""})])
# Dolphin by game id
iso = mk(H / "gc" / "Melee.iso", data=b"GALE01" + b"\0" * 1000)
dd = H / "dolphin" / "User" / "StateSaves"
mk(dd / "GALE01.s01", 200); mk(dd / "GALE01.s02", 210); mk(dd / "GALE02.s01", 9)
dexe = mk(H / "dolphin" / "Dolphin.exe")
g3 = {"path": str(iso), "title": "Melee", "emulator": "dolphin"}
st = x.find_states(g3, {"label": "Dolphin", "exe": str(dexe)})
check("Dolphin states by game id", sorted(s.path.name for s in st) == ["GALE01.s01", "GALE01.s02"], [s.path.name for s in st])
# backups
x.STATES_FOLDER = H / "backups"
back = x.backup_state(game, st[0] if False else x.find_states(game, emu)[0])
check("backup is a copy in Toolbox's folder", back.is_file() and back.read_bytes() == b"\0" * 120 and str(back).startswith(str(H / "backups")), back)
back2 = x.backup_state(game, x.find_states(game, emu)[0])
check("a second backup never overwrites", back2 != back and back2.is_file())
lst = x.list_backups(game)
check("backups are listed with the original name", len(lst) == 2 and lst[0][1] == "SLUS-00594_2.sav", lst)
target = sd / "SLUS-00594_2.sav"; target.write_bytes(b"changed")
kept = x.restore_backup(back, target)
check("restore puts the old content back", target.read_bytes() == b"\0" * 120)
check("the file it replaced is kept", kept is not None and kept.read_bytes() == b"changed" and kept.name.endswith(".replaced"))
try: x.restore_backup(H / "nope", target); check("restoring a missing backup refused", False)
except ee.EmuError: check("restoring a missing backup refused", True)
check("delete backup", x.delete_backup(back) and not back.exists() and len(x.list_backups(game)) >= 1)
# ---- IGDB
calls = []
class R:
    def __init__(s, code, data=None, content=b""): s.status_code = code; s._d = data; s.content = content
    def json(s): return s._d
def http(method, url, **kw):
    calls.append((method, url))
    if "oauth2/token" in url: return R(200, {"access_token": "tok", "expires_in": 3600})
    if url.endswith("/games"):
        assert kw["headers"]["Authorization"] == "Bearer tok" and kw["headers"]["Client-ID"] == "cid"
        assert 'search "Super Mario World"' in kw["data"]
        return R(200, [{"name": "Super Mario World 2", "cover": {"image_id": "bad"}}, {"name": "Super Mario World", "cover": {"image_id": "co1abc"}}, {"name": "x"}])
    if "images.igdb.com" in url: return R(200, content=b"JPEGDATA" if "co1abc" in url else b"")
    return R(404)
x._token.update(value="", until=0, **{"for": ""})
data = x.igdb_cover("Super Mario World (USA)", "cid", "sec", http)
check("IGDB picks the exact name and downloads its cover", data == b"JPEGDATA", calls)
n = len(calls); x.igdb_cover("Super Mario World", "cid", "sec", http)
check("the token is reused", sum("oauth2" in u for _m, u in calls) == 1)
check("no keys -> nothing, no network", x.fetch_igdb_cover("c_snes_test", "Super Mario World", http=lambda *a, **k: 1/0) is None)
save_config({"igdb_client_id": "cid", "igdb_client_secret": "sec"})
ee.ART_FOLDER = H / "art"
p = x.fetch_igdb_cover("c_snes_test", "Super Mario World", http)
check("fetch saves the cover in the art cache", p is not None and p.is_file() and p.read_bytes() == b"JPEGDATA", p)
check("a cached cover is not fetched again", x.fetch_igdb_cover("c_snes_test", "Whatever", http=lambda *a, **k: 1/0) == p)
def badkeys(method, url, **kw): return R(401, {})
x._token.update(value="", until=0, **{"for": ""})
check("wrong keys never raise from fetch", x.fetch_igdb_cover("c_snes_other", "Zelda", badkeys) is None)
try: x.igdb_cover("Zelda", "cid", "sec", badkeys); check("wrong keys raise EmuError from igdb_cover", False)
except ee.EmuError: check("wrong keys raise EmuError from igdb_cover", True)
# the hook in the console cover lookup: libretro finds nothing -> IGDB is tried
import urllib.error
def no_art(url, timeout=0): raise urllib.error.HTTPError(url, 404, "nf", {}, None)
ee.libretro_names = lambda system, opener=None: []
ee.ART_FOLDER = H / "art2"; ee.MISSING_ART_FILE = ee.ART_FOLDER / "_missing.json"
x._token.update(value="", until=0, **{"for": ""})
orig = x._http_default; x._http_default = http
got = ee.fetch_console_cover(ee.console_art_key("snes", "Super Mario World"), ["snes"], "Super Mario World", opener=no_art)
check("console cover falls back to IGDB", got is not None and got.read_bytes() == b"JPEGDATA", got)
x._http_default = orig
print("FAILS", fails) if fails else print("ALL OK")
