import os, sys, tempfile, time, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t")
from pathlib import Path
from toolbox_app import emu_engine as ee
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
T = Path(tempfile.mkdtemp())

def dirrec(name, lba, size, flags=0):
    nm = name.encode()
    rec = bytearray(33 + len(nm)); rec[0] = len(rec) + (len(rec) % 2) ; rec = rec + b"\0" * (rec[0] - len(rec))
    rec[2:6] = lba.to_bytes(4, "little"); rec[10:14] = size.to_bytes(4, "little"); rec[25] = flags
    rec[32] = len(nm); rec[33:33 + len(nm)] = nm
    return bytes(rec)

def make_disc(path, cnf, sector=2048, off=0, extra_files=()):
    """A minimal ISO9660 disc: sector 16 PVD, root dir at 18, SYSTEM.CNF at 20."""
    sectors = {}
    pvd = bytearray(2048); pvd[0] = 1; pvd[1:6] = b"CD001"
    root = dirrec(".", 18, 2048, 2) + dirrec("..", 18, 2048, 2)
    files = []
    if cnf is not None:
        files.append(("SYSTEM.CNF;1", 20, cnf.encode()))
    for i, (n, data) in enumerate(extra_files):
        files.append((n, 21 + i, data))
    for n, lba, data in files:
        root += dirrec(n, lba, len(data))
        sectors[lba] = data
    pvd[156:156 + 34] = dirrec(".", 18, 2048, 2)[:34]
    pvd[158:162] = (18).to_bytes(4, "little"); pvd[166:170] = (2048).to_bytes(4, "little")
    sectors[16] = bytes(pvd); sectors[18] = root
    last = max(sectors)
    with open(path, "wb") as f:
        for lba in range(last + 1):
            data = sectors.get(lba, b"")
            buf = bytearray(sector)
            buf[off:off + len(data)] = data[:2048]
            f.write(buf)

cnf = "BOOT = cdrom:\\SLUS_005.94;1\r\nTCB = 4\r\nEVENT = 10\r\nSTACK = 801FFF00\r\n"
make_disc(T / "a.iso", cnf)
check("reads the serial from a plain 2048-byte disc", ee.disc_serial(T / "a.iso") == "SLUS-00594", ee.disc_serial(T / "a.iso"))
make_disc(T / "b.bin", cnf, 2352, 24)
check("reads a raw 2352-byte MODE2 .bin", ee.ps1_serial(T / "b.bin") == "SLUS-00594")
make_disc(T / "c.bin", "BOOT = cdrom:SCES_012.34;1\n", 2352, 16)
check("reads a raw MODE1 .bin and a European serial", ee.ps1_serial(T / "c.bin") == "SCES-01234")
make_disc(T / "d.bin", "BOOT=cdrom:\\SCUS_941.63;1\n")
check("BOOT without spaces", ee.ps1_serial(T / "d.bin") == "SCUS-94163")
make_disc(T / "e.bin", None, extra_files=[("SLPS_003.77;1", b"x" * 10)])
check("no SYSTEM.CNF: the boot file's name", ee.ps1_serial(T / "e.bin") == "SLPS-00377")
make_disc(T / "ps2.iso", "BOOT2 = cdrom0:\\SLUS_200.62;1\nVER = 1.00\n")
check("a PS2 disc (BOOT2) gives its serial too", ee.disc_serial(T / "ps2.iso") == "SLUS-20062", ee.disc_serial(T / "ps2.iso"))
(T / "junk.bin").write_bytes(b"\0" * 5000)
check("junk file: no serial, no crash", ee.ps1_serial(T / "junk.bin") is None)
check("a missing file: no crash", ee.ps1_serial(T / "nope.bin") is None)

(T / "g.cue").write_text('FILE "b.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')
check(".cue follows its .bin", ee.ps1_serial(T / "g.cue") == "SLUS-00594")
(T / "h.cue").write_text('FILE gone.bin BINARY\n')
check(".cue with a missing .bin: no crash", ee.ps1_serial(T / "h.cue") is None)
(T / "m.m3u").write_text("# disc list\ng.cue\n")
check(".m3u uses its first disc", ee.ps1_serial(T / "m.m3u") == "SLUS-00594")
check("serial in a file name (chd)", ee.ps1_serial(T / "Crash Bandicoot [SCUS-94900].chd") == "SCUS-94900")
check("serial in a file name (underscore form)", ee.serial_from_name("Game SLES_005.45.chd") == "SLES-00545")
check("no serial in a plain name", ee.serial_from_name("Crash Bandicoot (USA).chd") is None)
check("title key like the libretro names", ee.ps1_title_key("Tom & Jerry: The Game") == "Tom _ Jerry_ The Game")
chd = T / "Crash Bandicoot (USA).chd"
check("art key falls back to the title", ee.ps1_art_key(chd, "Crash Bandicoot (USA)") == ("ps1_Crash Bandicoot (USA)", None))
check("art key is the serial when known", ee.ps1_art_key(T / "g.cue", "x") == ("SLUS-00594", "SLUS-00594"))

# presets / launch command
d = ee.KNOWN_EMULATORS["duckstation"]
check("DuckStation preset", ".cue" in d["exts"] and ".chd" in d["exts"] and "-batch" in d["args"])
cmd = ee.build_command("C:/ds/duckstation-qt-x64-ReleaseLTCG.exe", d["args"], "D:/games/Crash.cue")
check("launch command", cmd == ["C:/ds/duckstation-qt-x64-ReleaseLTCG.exe", "-batch", "--", "D:/games/Crash.cue"], cmd)
check("PS1 emulators are recognised", ee.is_ps1_emulator("duckstation", {"label": "DuckStation (PS1)"}) and ee.is_ps1_emulator("x", {"label": "ePSXe"}))
check("others are not", not ee.is_ps1_emulator("dolphin", {"label": "Dolphin", "exe": "C:/dolphin.exe"}))

# DuckStation's own covers folder
ds = T / "ds"; (ds / "covers").mkdir(parents=True); (ds / "portable.txt").write_text("")
(ds / "covers" / "SLUS-00594.jpg").write_bytes(b"x")
check("finds a cover by serial in a portable DuckStation", ee.duckstation_cover(ds / "duckstation.exe", "SLUS-00594", "t") == ds / "covers" / "SLUS-00594.jpg")
(ds / "covers" / "My Game.png").write_bytes(b"x")
check("or by title", ee.duckstation_cover(ds / "duckstation.exe", None, "My Game") == ds / "covers" / "My Game.png")
check("none when absent", ee.duckstation_cover(ds / "duckstation.exe", "SLUS-1", "zzz") is None)

# download: serial source first, then the title source, misses remembered, offline not remembered
ee.ART_FOLDER = T / "art"; ee.MISSING_ART_FILE = ee.ART_FOLDER / "_missing.json"
import urllib.error, io
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108020000009077" "53de0000000c4944415408d763f8cfc0c00000030101002b680a910000000049454e44ae426082")
class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False
calls = []
def opener_ok(url, timeout=0):
    calls.append(url)
    if "psx-covers" in url: raise urllib.error.HTTPError(url, 404, "nf", {}, None)
    return Resp(PNG)
p = ee.fetch_ps1_cover("SLUS-00594", "SLUS-00594", "Crash (USA)", opener=opener_ok)
check("falls back to the title source when the serial isn't known", p is not None and p.is_file() and len(calls) == 2 and "Named_Boxarts/Crash%20%28USA%29.png" in calls[1].replace("(", "%28").replace(")", "%29"), calls)
calls.clear()
check("second call is served from the cache, no network", ee.fetch_ps1_cover("SLUS-00594", "SLUS-00594", "Crash (USA)", opener=opener_ok) == p and not calls)
def opener_404(url, timeout=0):
    calls.append(url); raise urllib.error.HTTPError(url, 404, "nf", {}, None)
calls.clear()
check("nobody has it: None", ee.fetch_ps1_cover("ps1_zz", None, "zz", opener=opener_404) is None and len(calls) == 1)
calls.clear()
check("and it isn't asked again right away", ee.fetch_ps1_cover("ps1_zz", None, "zz", opener=opener_404) is None and not calls)
def opener_off(url, timeout=0):
    calls.append(url); raise OSError("offline")
calls.clear()
check("offline: None", ee.fetch_ps1_cover("ps1_off", None, "off", opener=opener_off) is None)
calls.clear()
check("offline isn't remembered as missing", ee.fetch_ps1_cover("ps1_off", None, "off", opener=opener_ok) is not None and calls)

print("FAILS:", fails); sys.exit(1 if fails else 0)
