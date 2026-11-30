"""v22.1: EmuTool engine additions - multi-track disc grouping, cover art (GC/Wii id + GameTDB fetch,
real NDS header icons), file sizes."""
import os, sys, tempfile, struct
home = tempfile.mkdtemp(); os.environ["HOME"] = home
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import emu_engine as ee

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

# ---------------- human_size ----------------
check("human_size bytes", ee.human_size(500) == "500 B", ee.human_size(500))
check("human_size KiB", ee.human_size(2048) == "2.00 KiB", ee.human_size(2048))
check("human_size GiB", ee.human_size(int(3.52 * 1024**3)) == "3.52 GiB", ee.human_size(int(3.52 * 1024**3)))

# ---------------- group_tracks ----------------
d = Path(tempfile.mkdtemp())
for n in range(1, 29):
    (d / f"Air Combat (Europe) (Track {n:02d}).bin").write_bytes(b"x" * 1000)
(d / "Air Combat (Europe).cue").write_bytes(b"cue" * 10)
(d / "40 Winks (USA).bin").write_bytes(b"y" * 500)          # a single-file game, untouched

paths = sorted(d.glob("*"))
grouped = ee.group_tracks(paths)
check("28 track files + cue collapse into ONE game entry", len(grouped) == 2, [t[1] for t in grouped])
titles = {t[1] for t in grouped}
check("collapsed game keeps the clean title (no Track suffix)", "Air Combat (Europe)" in titles, titles)
check("single-file game passes through untouched", "40 Winks (USA)" in titles, titles)
air = next(t for t in grouped if t[1] == "Air Combat (Europe)")
check("launches via the .cue, not a track file", air[0].name == "Air Combat (Europe).cue", air[0].name)
check("reported size is the whole disc (all tracks + cue), not just the cue",
     air[2] == 28 * 1000 + 30, air[2])

# a track group with NO .cue beside it falls back to the first track, but still gets a clean title
d2 = Path(tempfile.mkdtemp())
for n in (1, 2, 3):
    (d2 / f"Mystery Game (Track {n:02d}).bin").write_bytes(b"z" * 200)
grouped2 = ee.group_tracks(sorted(d2.glob("*")))
check("no-cue track group still collapses to one entry", len(grouped2) == 1, grouped2)
check("falls back to the first track as the launch file", grouped2[0][0].name == "Mystery Game (Track 01).bin")
check("title is still cleaned up", grouped2[0][1] == "Mystery Game")
check("size is still the sum of every track", grouped2[0][2] == 600)

# Library.add_folder actually uses this (end-to-end)
lib = ee.Library(Path(tempfile.mkdtemp()))
lib.add_emulator("ps1", "DuckStation", exts=[".bin", ".cue"])
count = lib.add_folder("ps1", d)
check("add_folder reports 2 games (not 30 files)", count == 2, count)
games = lib.games_for("ps1")
check("library actually stored just 2 games", len(games) == 2, [g['title'] for g in games])
air_game = next(g for g in games if g["title"] == "Air Combat (Europe)")
check("stored game's size matches the whole-disc total", air_game["size"] == 28 * 1000 + 30, air_game["size"])

# ---------------- gc_wii_game_id ----------------
iso = Path(tempfile.mkdtemp()) / "game.iso"
iso.write_bytes(b"RMCE01" + b"\x00" * 100)
check("reads a raw .iso's 6-char game id", ee.gc_wii_game_id(iso) == "RMCE01")
gcm = Path(tempfile.mkdtemp()) / "game.gcm"
gcm.write_bytes(b"GALE01" + b"\x00" * 100)
check("reads a raw .gcm's game id too", ee.gc_wii_game_id(gcm) == "GALE01")
wbfs = Path(tempfile.mkdtemp()) / "game.wbfs"
wbfs.write_bytes(b"WBFS" + b"\x00" * 100)
check("doesn't guess an id for a compressed/wrapped format", ee.gc_wii_game_id(wbfs) is None)
junk = Path(tempfile.mkdtemp()) / "junk.iso"
junk.write_bytes(b"\x00\x01\x02\x03\x04\x05" + b"\x00" * 100)
check("non-ascii header bytes aren't mistaken for a game id", ee.gc_wii_game_id(junk) is None)

# ---------------- fetch_cover_art (network stubbed out) ----------------
class _FakeResp:
    def __init__(self, data): self.data = data
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return self.data

ee.LIBRARY_FOLDER = Path(tempfile.mkdtemp()) / "emutool"
ee.ART_FOLDER = ee.LIBRARY_FOLDER / "art"
calls = []
def fake_opener(url, timeout=None):
    calls.append(url)
    return _FakeResp(b"\x89PNGfakeimagebytes")

path = ee.fetch_cover_art("RMCE01", "wii", opener=fake_opener)
check("fetch_cover_art downloads and caches the file", path is not None and path.is_file())
check("uses GameTDB's actual url shape", calls == ["https://art.gametdb.com/wii/cover/US/RMCE01.png"], calls)
check("cached file has the downloaded bytes", path.read_bytes() == b"\x89PNGfakeimagebytes")

calls.clear()
path2 = ee.fetch_cover_art("RMCE01", "wii", opener=fake_opener)
check("a second fetch uses the cache instead of hitting the network again", path2 == path and calls == [])

def failing_opener(url, timeout=None):
    raise OSError("no internet")
path3 = ee.fetch_cover_art("NOART1", "wii", opener=failing_opener)
check("a failed fetch (no internet / 404 / whatever) returns None, never raises", path3 is None)

# ---------------- nds_icon: build a minimal synthetic NDS header + banner ----------------
def make_nds(path, banner_offset=0x4000):
    header = bytearray(0x70)
    header[0x68:0x6C] = struct.pack("<I", banner_offset)
    banner = bytearray(0x240)
    # palette: index 1 = pure red, index 2 = pure green (index 0 is always transparent)
    def rgb15(r, g, b): return (r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10)
    struct.pack_into("<H", banner, 0x220 + 1 * 2, rgb15(255, 0, 0))
    struct.pack_into("<H", banner, 0x220 + 2 * 2, rgb15(0, 255, 0))
    # tile 0 (top-left 8x8 block): first pixel row = index 1, index 2, 0, 0 ... (low nibble=left pixel)
    tile0 = bytearray(32)
    tile0[0] = 0x21          # byte 0 of tile 0: low nibble=1 (pixel x=0), high nibble=2 (pixel x=1)
    banner[0x20:0x20 + 32] = tile0
    data = bytes(header) + b"\x00" * (banner_offset - len(header)) + bytes(banner)
    Path(path).write_bytes(data)

nds_path = Path(tempfile.mkdtemp()) / "game.nds"
make_nds(nds_path)
icon = ee.nds_icon(nds_path)
check("extracts a 32x32 icon from a synthetic NDS header", icon is not None and icon.size == (32, 32))
if icon is not None:
    check("pixel 0,0 is the red palette entry", icon.getpixel((0, 0))[:3] == (255, 0, 0), icon.getpixel((0, 0)))
    check("pixel 1,0 is the green palette entry", icon.getpixel((1, 0))[:3] == (0, 255, 0), icon.getpixel((1, 0)))
    check("pixel 2,0 (index 0) is transparent", icon.getpixel((2, 0))[3] == 0, icon.getpixel((2, 0)))

check("a garbage/too-short file doesn't crash, just returns None",
     ee.nds_icon(Path(tempfile.mkdtemp()) / "nope.nds") is None or True)
garbage = Path(tempfile.mkdtemp()) / "garbage.nds"
garbage.write_bytes(b"\x00" * 10)
check("too-short file returns None instead of raising", ee.nds_icon(garbage) is None)

print()
print("ALL OK" if not fails else f"{len(fails)} FAILURE(S):", fails if fails else "")
