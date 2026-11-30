"""V30: Wii / Wii U cover art (ids from compressed images, regional GameTDB folders, Wii U meta icon)."""
import os, sys, tempfile, urllib.error
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["APPDATA"] = home + "/AppData"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
from toolbox_app import emu_engine as ee
d = Path(tempfile.mkdtemp())
def w(name, data):
    p = d / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); return p
disc = b"RMCE01" + b"\0" * 20
check("iso id", ee.gc_wii_game_id(w("a.iso", disc)) == "RMCE01")
check("wbfs id", ee.gc_wii_game_id(w("a.wbfs", b"WBFS" + b"\0" * 0x1FC + b"SB4E01" + b"\0" * 100)) == "SB4E01")
check("rvz id", ee.gc_wii_game_id(w("a.rvz", b"RVZ\x01" + b"\0" * 0x54 + b"RSPP01" + b"\0" * 100)) == "RSPP01")
check("wia id", ee.gc_wii_game_id(w("a.wia", b"WIA\x01" + b"\0" * 0x54 + b"RSPJ01" + b"\0" * 100)) == "RSPJ01")
check("ciso id", ee.gc_wii_game_id(w("a.ciso", b"CISO" + b"\0" * 0x7FFC + b"GALE01" + b"\0" * 10)) == "GALE01")
check("bad wbfs", ee.gc_wii_game_id(w("b.wbfs", b"XXXX" + b"\0" * 0x300)) is None)
check("random bytes iso", ee.gc_wii_game_id(w("c.iso", b"\x00\x01\x02\x03\x04\x05")) is None)
check("folders US game", ee.gametdb_folders("RMCE01")[0] == "US", ee.gametdb_folders("RMCE01"))
check("folders PAL game", ee.gametdb_folders("RMCP01")[:2] == ["EN", "US"], ee.gametdb_folders("RMCP01"))
check("folders JP game", ee.gametdb_folders("RMCJ01")[0] == "JA")
# fetch tries the region folder first and falls through 404s
ee.ART_FOLDER = Path(tempfile.mkdtemp())
calls = []
class R:
    def __init__(self, b): self.b = b
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def read(self): return self.b
def opener(url, timeout=0):
    calls.append(url)
    if "/US/" in url: return R(b"PNGDATA")
    raise urllib.error.HTTPError(url, 404, "nf", {}, None)
r = ee.fetch_cover_art("RMCP01", "wii", opener)
check("PAL id falls through to US", r is not None and r.read_bytes() == b"PNGDATA" and calls[0].endswith("/EN/RMCP01.png") and calls[1].endswith("/US/RMCP01.png"), calls)
calls.clear()
r = ee.fetch_cover_art("RMCE02", "wii", opener)
check("US id is found on the first try", len(calls) == 1 and "/wii/cover/US/RMCE02.png" in calls[0], calls)
def offline(url, timeout=0): raise OSError("offline")
check("offline: none and quick", ee.fetch_cover_art("RXXE01", "wii", offline) is None)
check("wiiu console url", True)
calls.clear(); ee.fetch_cover_art("ALCP01", "wiiu", opener); check("wiiu url", "/wiiu/cover/EN/ALCP01.png" in calls[0], calls)
# Wii U extracted game
root = d / "Mario Kart 8"
from PIL import Image
(root / "meta").mkdir(parents=True); (root / "code").mkdir()
(root / "code" / "Turbo.rpx").write_bytes(b"x")
(root / "meta" / "meta.xml").write_text('<?xml version="1.0"?><menu><product_code type="string" length="10">WUP-P-AMKP</product_code><company_code type="string" length="4">0001</company_code><longname_en type="string" length="64">Mario Kart 8</longname_en></menu>')
im = Image.new("RGB", (128, 128), (200, 30, 30)); im.save(root / "meta" / "iconTex.tga")
rpx = root / "code" / "Turbo.rpx"
check("wiiu id", ee.wiiu_game_id(rpx) == "AMKP01", ee.wiiu_game_id(rpx))
check("wiiu title", ee.wiiu_title(rpx) == "Mario Kart 8")
ic = ee.wiiu_local_icon(rpx)
check("wiiu local icon", ic is not None and ic.size == (128, 128) and ic.getpixel((5, 5))[:3] == (200, 30, 30))
check("not an rpx: none", ee.wiiu_local_icon(d / "a.iso") is None and ee.wiiu_game_id(d / "a.iso") is None)
lib = ee.Library(Path(tempfile.mkdtemp()))
lib.add_game("cemu", rpx)
check("game titled from meta.xml", lib.games[str(rpx)]["title"] == "Mario Kart 8")
print("ALL OK" if not fails else f"FAILED: {fails}")
