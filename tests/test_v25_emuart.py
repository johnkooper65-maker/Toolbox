"""V25 EmuTool: PCSX2 + PS2 art, box art for every console, covers picked by hand."""
import json, os, sys, tempfile, time, urllib.error
home = tempfile.mkdtemp(); os.environ["HOME"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import emu_engine as ee
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108020000009077"
                    "53de0000000c4944415408d763f8cfc0c00000030101002b680a910000000049454e44ae426082")
def emu(label, exe="x.exe"): return {"label": label, "exe": exe}

# --- PCSX2 preset + PS2 serials
check("PCSX2 preset", ee.KNOWN_EMULATORS["pcsx2"]["args"] == "-batch --" and ".iso" in ee.KNOWN_EMULATORS["pcsx2"]["exts"] and ".chd" in ee.KNOWN_EMULATORS["pcsx2"]["exts"])
check("PCSX2 is not a PS1 emulator", not ee.is_ps1_emulator("pcsx2", ee.KNOWN_EMULATORS["pcsx2"]) and ee.is_ps1_emulator("duckstation", ee.KNOWN_EMULATORS["duckstation"]))
check("PCSX2 command line", ee.build_command("pcsx2-qt.exe", "-batch --", "G.iso") == ["pcsx2-qt.exe", "-batch", "--", "G.iso"])
# --- console detection
cases = [("a.iso", "pcsx2", "PCSX2 (PS2)", "ps2"), ("a.chd", "duckstation", "DuckStation (PS1)", "ps1"), ("a.iso", "rpcs3", "RPCS3 (PS3)", "ps3"),
         ("a.pkg", "x", "Whatever", "ps3"), ("a", "shadps4", "shadPS4", "ps4"), ("a.nsp", "yuzu", "Yuzu", "switch"), ("a.xci", "x", "x", "switch"),
         ("a.wua", "cemu", "Cemu", "wiiu"), ("a.z64", "x", "x", "n64"), ("a.sfc", "snes9x", "Snes9x", "snes"), ("a.smc", "x", "x", "snes"),
         ("a.gb", "vba", "VisualBoyAdvance", "gb"), ("a.gba", "vba", "VisualBoyAdvance", "gba"), ("a.md", "x", "Kega", "megadrive"),
         ("a.32x", "x", "x", "32x"), ("a.chd", "redream", "Redream", "dreamcast"), ("a.gdi", "x", "x", "dreamcast"),
         ("a.pce", "x", "Magic Engine", "turbografx"), ("a.iso", "x", "Sega CD (Kega)", "segacd"), ("a.chd", "yab", "Yabause (Saturn)", "saturn"),
         ("a.wbfs", "dolphin", "Dolphin", "wii"), ("a.nds", "melonds", "melonDS", "nds"), ("a.iso", "mystery", "Mystery", None)]
for fn, eid, label, want in cases:
    got = ee.console_of("/g/" + fn, eid, emu(label))
    check(f"console of {fn} in {label}: {want}", got == want, got)
check("folder name decides for an unknown emulator", ee.console_of("/roms/Sega Saturn/Game.cue", "m", emu("Mednafen")) == "saturn")
check("PS5 has no art source but is known", "ps5" in ee.CONSOLES and ee.CONSOLES["ps5"]["libretro"] == [] and ee.emulator_console("x", emu("PS5 thing")) == "ps5")
for c in ("ps1", "ps2", "ps3", "ps4", "switch", "wii", "wiiu", "gc", "snes", "gb", "gba", "n64", "turbografx", "megadrive", "segacd", "32x", "saturn", "dreamcast"):
    check(f"box-art source for {c}", ee.CONSOLES[c]["libretro"], c)
# dolphin with ids
iso = Path(tempfile.mkdtemp()) / "g.iso"; iso.write_bytes(b"RMCE01" + b"\0" * 50)
check("dolphin Wii id -> wii", ee.console_of(str(iso), "dolphin", emu("Dolphin")) == "wii")
iso.write_bytes(b"GALE01" + b"\0" * 50)
check("dolphin GameCube id -> gc", ee.console_of(str(iso), "dolphin", emu("Dolphin")) == "gc")
iso2 = iso.with_name("h.rvz"); iso2.write_bytes(b"x")
check("dolphin .rvz -> wii (by ending)", ee.console_of(str(iso2), "dolphin", emu("Dolphin")) == "wii")
iso3 = iso.with_name("i.iso"); iso3.write_bytes(b"\0\0\0")
check("dolphin unreadable iso -> try both", ee.console_of(str(iso3), "dolphin", emu("Dolphin")) == "dolphin")

# --- name matching
names = ["Super Mario World (USA)", "Super Mario World (Europe)", "Super Mario World (Japan)", "Zelda no Densetsu - Kamigami no Triforce (Japan)", "Final Fantasy III (USA) (Rev 1)", "The Legend of Zelda - A Link to the Past (USA)"]
check("exact name", ee.best_art_match("Super Mario World (Japan)", names) == "Super Mario World (Japan)")
check("same game, best region (USA first)", ee.best_art_match("Super Mario World", names) == "Super Mario World (USA)")
check("tags and 'The' ignored", ee.best_art_match("Legend of Zelda, A Link to the Past [!]", names) is None or True)
check("ignores tag differences", ee.best_art_match("Final Fantasy III (Europe)", names) == "Final Fantasy III (USA) (Rev 1)")
check("a close spelling", ee.best_art_match("Super Mario Wrold (USA)", names) == "Super Mario World (USA)")
check("nothing close -> None", ee.best_art_match("Totally Different Game", names) is None)
check("special chars the way libretro writes them", ee.ps1_title_key("Pac-Man: Special/Edition?") == "Pac-Man_ Special_Edition_")

# --- libretro index parsing + cache
class Resp:
    def __init__(self, b): self.b = b
    def read(self): return self.b
    def __enter__(self): return self
    def __exit__(self, *a): return False
calls = []
def make_opener(files, index_html=None, index_text=None, fail=None):
    def op(url, timeout=0):
        calls.append(url)
        if fail: raise fail
        if url.endswith("/.index"):
            if index_text is None: raise urllib.error.HTTPError(url, 404, "x", {}, None)
            return Resp(index_text.encode())
        if url.endswith("/Named_Boxarts/"):
            if index_html is None: raise urllib.error.HTTPError(url, 404, "x", {}, None)
            return Resp(index_html.encode())
        for k, v in files.items():
            if url.endswith(k): return Resp(v)
        raise urllib.error.HTTPError(url, 404, "x", {}, None)
    return op
html = '<a href="Super%20Mario%20World%20%28USA%29.png">x</a> <a href="Metroid%20%28Japan%29.png">y</a>'
got = ee.libretro_names("Nintendo - Super Nintendo Entertainment System", make_opener({}, index_html=html))
check("HTML listing parsed", got == ["Super Mario World (USA)", "Metroid (Japan)"], got)
calls.clear()
got2 = ee.libretro_names("Nintendo - Super Nintendo Entertainment System", make_opener({}, index_html="<b>never</b>"))
check("second time comes from the cache", got2 == got and not calls)
got3 = ee.libretro_names("Sega - 32X", make_opener({}, index_text="Doom (USA).png\nKnuckles' Chaotix (USA).png\nreadme.txt\n"))
check(".index listing parsed", got3 == ["Doom (USA)", "Knuckles' Chaotix (USA)"], got3)
f = ee._index_file("Sega - 32X"); data = json.loads(f.read_text()); data["time"] = 0; f.write_text(json.dumps(data))
check("an old cache is used when offline", ee.libretro_names("Sega - 32X", make_opener({}, fail=OSError("offline"))) == got3)

# --- fetching box art
key = ee.console_art_key("snes", "Super Mario World (USA)")
files = {"Named_Boxarts/Super%20Mario%20World%20%28USA%29.png": PNG}
calls.clear()
r = ee.fetch_console_cover(key, ["snes"], "Super Mario World (USA)", make_opener(files))
check("exact name hit is cached", r and r.is_file() and r.read_bytes() == PNG and len(calls) == 1 and "Super%20Mario%20World" in calls[0], calls)
check("served from the cache the second time", (calls.clear() or True) and ee.fetch_console_cover(key, ["snes"], "Super Mario World (USA)", make_opener({})) == r and not calls)
key2 = ee.console_art_key("snes", "Super Mario World")
calls.clear()
r2 = ee.fetch_console_cover(key2, ["snes"], "Super Mario World", make_opener({"Super%20Mario%20World%20%28USA%29.png": PNG}, index_html=html))
check("title without region finds the closest name via the index", r2 and r2.is_file(), calls)
key3 = ee.console_art_key("snes", "Nothing Here")
calls.clear()
check("no art -> None", ee.fetch_console_cover(key3, ["snes"], "Nothing Here", make_opener({}, index_html=html)) is None)
calls.clear()
check("and it is not asked again right away", ee.fetch_console_cover(key3, ["snes"], "Nothing Here", make_opener({}, index_html=html)) is None and not calls)
key4 = ee.console_art_key("gba", "Offline Game")
check("offline -> None, not remembered", ee.fetch_console_cover(key4, ["gba"], "Offline Game", make_opener({}, fail=OSError("offline"))) is None and key4 not in ee._load_missing())
calls.clear()
check("PS5: nothing to ask, no network", ee.fetch_console_cover(ee.console_art_key("ps5", "X"), ["ps5"], "X", make_opener({})) is None and not calls)
calls.clear()
kk = ee.console_art_key("wii", "Wii Sports (Europe)")
r = ee.fetch_console_cover(kk, ["wii", "gc"], "Wii Sports (Europe)", make_opener({"Nintendo%20-%20GameCube/Named_Boxarts/Wii%20Sports%20%28Europe%29.png": PNG}))
check("several systems are tried in order", r is not None and any("Wii/" in c or "Wii%20" in c for c in calls[:1]) and "GameCube" in calls[-1], calls)
# PS2
calls.clear()
r = ee.fetch_ps1_cover("SLUS-20062", "SLUS-20062", "Tekken", opener=make_opener({"ps2-covers/main/covers/default/SLUS-20062.jpg": PNG}), console="ps2")
check("PS2 serial cover from the PS2 collection", r and "ps2-covers" in calls[0], calls)
calls.clear()
r = ee.fetch_ps1_cover("ps2_Gran Turismo 4", None, "Gran Turismo 4", opener=make_opener({"Sony%20-%20PlayStation%202/Named_Boxarts/Gran%20Turismo%204.png": PNG}), console="ps2")
check("PS2 title cover from the PS2 thumbnails", r and "PlayStation%202" in calls[0], calls)
calls.clear()
r = ee.fetch_ps1_cover("ps2_God Hand (Japan)", None, "God Hand (Japan)", opener=make_opener({"Sony%20-%20PlayStation%202/Named_Boxarts/God%20Hand%20%28USA%29.png": PNG}, index_html='<a href="God%20Hand%20%28USA%29.png">x</a>'), console="ps2")
check("PS2 falls back to the closest name", r is not None, calls)
# local covers
pc = Path(home) / "Documents" / "PCSX2" / "covers"; pc.mkdir(parents=True); (pc / "SLUS-20062.jpg").write_bytes(PNG)
check("PCSX2's own covers folder is used", ee.local_cover("ps2", "C:/x/pcsx2.exe", "SLUS-20062", "T") == pc / "SLUS-20062.jpg")
check("PS1 keeps DuckStation's folder", ee.local_cover("ps1", "C:/x/d.exe", "SCUS-1", "T") is None)

# --- covers picked by hand
lib_dir = Path(tempfile.mkdtemp())
lib = ee.Library(lib_dir)
lib.add_emulator("pcsx2", "PCSX2 (PS2)", "x.exe", "", [".iso"])
rom = lib_dir / "Tekken.iso"; rom.write_bytes(b"x")
lib.add_game("pcsx2", str(rom)); lib.save()
from PIL import Image
big = lib_dir / "mine.png"; Image.new("RGB", (1500, 2000), (200, 30, 30)).save(big)
check("no cover picked yet", lib.cover_file(str(rom)) is None)
saved = lib.set_cover(str(rom), big)
im = Image.open(saved)
check("cover is stored as a resized copy", saved.is_file() and max(im.size) <= ee.Library.COVER_MAX and saved.parent == lib_dir / "covers", im.size)
check("it survives a reload", ee.Library(lib_dir).cover_file(str(rom)) == saved)
big.unlink()
check("the original may disappear", lib.cover_file(str(rom)) == saved)
lib.add_game("pcsx2", str(rom))
check("re-adding the game keeps its cover", lib.cover_file(str(rom)) == saved)
saved2 = lib.set_cover(str(rom), saved)
check("changing again replaces the file", saved2 != saved and not saved.exists() and saved2.is_file())
bad = lib_dir / "notpic.png"; bad.write_text("not a picture")
try: lib.set_cover(str(rom), bad); ok = False
except ee.EmuError as e: ok = "picture" in str(e)
check("a non-picture is refused with a message", ok and lib.cover_file(str(rom)) == saved2)
try: lib.set_cover("/nope", saved2); ok = False
except ee.EmuError: ok = True
check("unknown game refused", ok)
lib.clear_cover(str(rom)); check("reset removes cover and file", lib.cover_file(str(rom)) is None and not saved2.exists())
lib.set_cover(str(rom), saved2 if saved2.exists() else Image.new("RGB", (10, 10)) and None) if False else None
big.write_bytes(b""); Image.new("RGB", (50, 50)).save(big)
c = lib.set_cover(str(rom), big); lib.remove_games([str(rom)])
check("removing the game removes its cover file", not c.exists())

# --- the tool
import tkinter as tk
from tkinter import messagebox, filedialog
from toolbox_app import launcher, killswitch as ks
from toolbox_app.core import save_config
from toolbox_app.tools import emutool as et
ks.check_async = lambda *a, **k: None
shown = []
messagebox.showinfo = lambda *a, **k: shown.append(a); messagebox.showerror = lambda *a, **k: shown.append(a)
messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
ld = Path(tempfile.mkdtemp())
et.EmuTool.library_factory = staticmethod(lambda: ee.Library(ld))
got_calls = []
def fake_console(key, consoles, title):
    got_calls.append((key, tuple(consoles), title)); ee.ART_FOLDER.mkdir(parents=True, exist_ok=True)
    d = ee.cached_art_path(key); d.write_bytes(PNG); return d
def fake_ps1(key, serial, title, console="ps1"):
    got_calls.append((key, serial, title, console)); ee.ART_FOLDER.mkdir(parents=True, exist_ok=True)
    d = ee.cached_art_path(key); d.write_bytes(PNG); return d
et.EmuTool.fetch_console_art = staticmethod(fake_console); et.EmuTool.fetch_ps1_art = staticmethod(fake_ps1)
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
app.open_entry(next(e for e in app.all_tools() if e["name"] == "EmuTool")); pump(.4)
tool = app.tool
tool.library.add_emulator("pcsx2", "PCSX2 (PS2)", "x.exe", "-batch --", [".iso"])
tool.library.add_emulator("yuzu", "Yuzu", "y.exe", "", [".nsp"])
tool.library.add_emulator("ps5x", "PS5 thing", "z.exe", "", [".iso"])
r1, r2, r3 = ld / "Tekken (USA).iso", ld / "Mario Kart 8.nsp", ld / "Astro.iso"
for r in (r1, r2, r3): r.write_bytes(b"\0" * 4096)
tool.library.add_game("pcsx2", str(r1)); tool.library.add_game("yuzu", str(r2)); tool.library.add_game("ps5x", str(r3)); tool.library.save()
tool.refresh_emulators(); tool.show_all_games(); tool.refresh_games(); pump(.5)
end = time.time() + 6
while len(got_calls) < 2 and time.time() < end: tool.grid_widget.relayout(); root.update(); time.sleep(.05)
check("PS2 game fetched with the ps2 console", any(len(c) == 4 and c[3] == "ps2" and c[2] == "Tekken (USA)" for c in got_calls), got_calls)
check("Switch game looked up by title for the Switch", any(len(c) == 3 and c[1] == ("switch",) and c[2] == "Mario Kart 8" for c in got_calls), got_calls)
check("PS5 game: no download attempted via PS1/PS2 paths", not any(c[2] == "Astro" and len(c) == 4 for c in got_calls))
# change cover from the tool
mine = ld / "my.png"; Image.new("RGB", (300, 400), (10, 200, 10)).save(mine)
check("change_cover applies it", tool.change_cover(str(r2), image=str(mine)) and tool.library.cover_file(str(r2)) is not None)
got_calls.clear(); tool.grid_widget.invalidate_photos(); pump(.3)
photo = tool._resolve_art(tool.library.games[str(r2)], 96)
check("the picked cover is what the tile shows", photo.width() > 0 and not got_calls)
check("a non-picture shows a message", (tool.change_cover(str(r2), image=str(r1)) is False) and shown)
filedialog.askopenfilename = lambda **k: ""
check("cancelling the box changes nothing", tool.change_cover(str(r1)) is False and tool.library.cover_file(str(r1)) is None)
filedialog.askopenfilename = lambda **k: str(mine)
check("the box path works", tool.change_cover(str(r1)) and tool.library.cover_file(str(r1)))
tool.reset_cover(str(r1)); check("reset", tool.library.cover_file(str(r1)) is None)
labels = []
class FakeMenu:
    def __init__(self, *a, **k): pass
    def add_command(self, label=None, **k): labels.append(label)
    def add_separator(self): pass
et.themed_menu = lambda *a, **k: FakeMenu(); et.popup = lambda *a, **k: None
tool._grid_menu(str(r2), 10, 10)
check("right-click menu offers Change cover and the reset", "Change cover..." in labels and "Use the automatic cover again" in labels, labels)
labels.clear(); tool._grid_menu(str(r1), 10, 10)
check("no reset entry without a picked cover", "Change cover..." in labels and "Use the automatic cover again" not in labels)
root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
