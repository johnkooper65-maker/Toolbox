"""v23.2: sorting by album puts an album's songs in track-number order (when the files carry one)."""
import os, sys, tempfile, time, subprocess, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from toolbox_app import mp3_engine as me
from mutagen.id3 import ID3, TALB, TIT2, TRCK, TPOS
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

check("tag_number understands 3, 03, 3/12 and nothing", [me.tag_number(x) for x in ("3", "03", "3/12", "", None, "x")] == [3, 3, 3, 0, 0, 0])
D = Path(tempfile.mkdtemp())
def make(name, title, album, trck=None, tpos=None):
    p = D / name
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=300:duration=0.3", "-c:a", "libmp3lame", str(p)], check=True)
    t = ID3(); t.add(TIT2(encoding=3, text=title)); t.add(TALB(encoding=3, text=album))
    if trck: t.add(TRCK(encoding=3, text=trck))
    if tpos: t.add(TPOS(encoding=3, text=tpos))
    t.save(p); return p
make("a.mp3", "Zebra", "Album One", "1/4")
make("b.mp3", "Apple", "Album One", "3")
make("c.mp3", "Mango", "Album One", "2/4")
make("d.mp3", "Banana", "Album One")                  # no number
make("e.mp3", "Cherry", "Album One")                  # no number
make("f.mp3", "Solo B", "Album Two")
make("g.mp3", "Solo A", "Album Two")
make("h.mp3", "Disc2 Track1", "Album Three", "1/2", "2/2")
make("i.mp3", "Disc1 Track2", "Album Three", "2/2", "1/2")
make("j.mp3", "Disc1 Track1", "Album Three", "1/2", "1/2")
lib = me.Library(Path(tempfile.mkdtemp()))
lib.add_folder(D)
order = [t["title"] for t in lib.all_tracks("album")]
print(order)
check("numbered songs first, in track order, then the rest A-Z", order[:5] == ["Zebra", "Mango", "Apple", "Banana", "Cherry"], order)
check("albums with no numbers at all stay alphabetical", order[8:10] == ["Solo A", "Solo B"], order)
check("a multi-disc album goes disc by disc", order[5:8] == ["Disc1 Track1", "Disc1 Track2", "Disc2 Track1"], order)
check("tracks remember their number", {t["title"]: t["track"] for t in lib.tracks.values()}["Apple"] == 3)

# libraries saved by an older version have no numbers: they are read once, later
raw = json.loads(lib.index_path.read_text())
for t in raw["tracks"].values():
    for k in ("track", "disc", "numbered"): t.pop(k, None)
lib.index_path.write_text(json.dumps(raw))
lib2 = me.Library(Path(os.path.dirname(lib.index_path)))
check("an old library is detected", len(lib2.missing_numbers()) == 10)
check("before reading, nothing is in track order but nothing breaks", len(lib2.all_tracks("album")) == 10)
check("fill_numbers reads them", lib2.fill_numbers() == 10 and not lib2.missing_numbers())
check("and the sort is right afterwards", [t["title"] for t in lib2.all_tracks("album")][:3] == ["Zebra", "Mango", "Apple"])
lib2.save(); lib3 = me.Library(Path(os.path.dirname(lib.index_path)))
check("saved with the library", not lib3.missing_numbers() and {t["title"]: t["track"] for t in lib3.tracks.values()}["Mango"] == 2)
# other sorts untouched
check("alphabetical sort unchanged", [t["title"] for t in lib.all_tracks("alpha")][:2] == ["Apple", "Banana"])
print("FAILS:", fails); sys.exit(1 if fails else 0)
