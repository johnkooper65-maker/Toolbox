"""v23.1: 'Surprise me' - a random picture from the Pictures library as the menu background."""
import os, sys, tempfile, time, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["XDG_CONFIG_HOME"] = os.path.join(home, ".config")
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
from PIL import Image
from toolbox_app import pictures
fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

def mk(path, size, color=(200, 30, 30), fmt=None):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, fmt)

# ---- folder lookup
check("no folder at all -> None", pictures.pictures_folder() is None)
(Path(home) / "Pictures").mkdir()
check("default ~/Pictures found", pictures.pictures_folder() == Path(home) / "Pictures")
other = Path(home) / "D_drive" / "My Photos"; other.mkdir(parents=True)
os.makedirs(os.environ["XDG_CONFIG_HOME"], exist_ok=True)
Path(os.environ["XDG_CONFIG_HOME"], "user-dirs.dirs").write_text('XDG_PICTURES_DIR="$HOME/D_drive/My Photos"\n')
check("the library location the system has set wins over ~/Pictures", pictures.pictures_folder() == other, pictures.pictures_folder())
Path(os.environ["XDG_CONFIG_HOME"], "user-dirs.dirs").write_text('XDG_PICTURES_DIR="$HOME/gone"\n')
check("a set-but-missing folder falls back", pictures.pictures_folder() == Path(home) / "Pictures")

# ---- listing and picking
lib = Path(home) / "Pictures"
mk(lib / "big1.jpg", (1920, 1080)); mk(lib / "holiday" / "big2.png", (1600, 900), fmt="PNG")
mk(lib / "holiday" / "deep" / "big3.webp", (2000, 1200), fmt="WEBP")
mk(lib / "icon.png", (64, 64), fmt="PNG"); mk(lib / "thumb.jpg", (200, 150))
mk(lib / ".hidden" / "secret.jpg", (1920, 1080)); mk(lib / "$RECYCLE" / "bin.jpg", (1920, 1080))
(lib / "anim.gif").write_bytes(b"GIF89a")                      # not picked (still pictures only)
(lib / "notes.txt").write_text("x"); (lib / "broken.jpg").write_bytes(b"not a picture")
files = {os.path.relpath(p, lib).replace("\\", "/") for p in pictures.list_pictures(lib)}
check("lists still pictures, also in sub folders", {"big1.jpg", "holiday/big2.png", "holiday/deep/big3.webp", "icon.png", "thumb.jpg", "broken.jpg"} <= files, files)
check("hidden and system folders skipped", not any("hidden" in f or "RECYCLE" in f for f in files))
check("gif and text skipped", "anim.gif" not in files and "notes.txt" not in files)
picked = {os.path.relpath(pictures.pick_random(lib, random.Random(s)), lib).replace("\\", "/") for s in range(60)}
check("only big pictures are picked", picked <= {"big1.jpg", "holiday/big2.png", "holiday/deep/big3.webp"}, picked)
check("all of them come up", len(picked) == 3, picked)
check("deterministic with a seed", pictures.pick_random(lib, random.Random(7)) == pictures.pick_random(lib, random.Random(7)))
# only small pictures: still gives one (the biggest)
small = Path(home) / "small"; mk(small / "a.jpg", (100, 100)); mk(small / "b.jpg", (300, 200))
check("only small ones: the biggest is used", pictures.pick_random(small).endswith("b.jpg"))
empty = Path(home) / "empty"; empty.mkdir()
check("empty folder -> None", pictures.pick_random(empty) is None)
check("no folder -> None", pictures.pick_random(Path(home) / "nope") is None)
# depth and size limits
deep = Path(home) / "deepLib"; mk(deep / "a" / "b" / "c" / "d" / "e" / "f" / "g" / "x.jpg", (1920, 1080)); mk(deep / "top.jpg", (1920, 1080))
check("very deep folders are not followed", [os.path.basename(p) for p in pictures.list_pictures(deep)] == ["top.jpg"])
check("limit of files", len(pictures.list_pictures(lib, limit=2)) == 2)
# offline (OneDrive not downloaded) files skipped
import os as _os
real_stat = _os.stat
class FakeStat:
    def __init__(self, st): self._st = st; self.st_file_attributes = 0x400000
    def __getattr__(self, n): return getattr(self._st, n)
_os.stat = lambda p, *a, **k: FakeStat(real_stat(p, *a, **k)) if str(p).endswith("big1.jpg") else real_stat(p, *a, **k)
names = {os.path.basename(p) for p in pictures.list_pictures(lib)}
_os.stat = real_stat
check("not-downloaded OneDrive files skipped", "big1.jpg" not in names and "big2.png" in names, names)

# ---- the launcher
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks
from toolbox_app.core import save_config, load_config, DATA_DIR
ks.check_async = lambda *a, **k: None
shown = []
messagebox.showinfo = lambda *a, **k: shown.append(a)
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("900x700+0+0")
app = launcher.Launcher(root)
def pump(t=.25):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
pump(.5)
popped = []
launcher.popup = lambda m, x, y: popped.append(m)
app.background_menu(); m = popped[-1]
labels = [m.entrycget(i, "label") for i in range(m.index("end") + 1)]
check("menu has the Surprise me entry", any("Surprise me" in l for l in labels), labels)
check("it sits between Choose and Remove", labels.index(next(l for l in labels if "Surprise" in l)) == 1)
pictures.pictures_folder = lambda: lib
app.random_background()
t_end = time.time() + 10
while time.time() < t_end and not app.custom.get("background"): pump(.1)
bg = app.custom.get("background")
check("background was set", bool(bg) and os.path.isfile(bg), bg)
check("copy lives in the Toolbox data folder", bg and os.path.abspath(bg).startswith(os.path.abspath(str(DATA_DIR))))
im = Image.open(bg); check("it is a real picture", im.size[0] > 100)
check("original untouched", (lib / "big1.jpg").exists() and (lib / "holiday" / "big2.png").exists())
check("saved", load_config()["menu"]["background"] == bg)
pump(.3)
check("menu shows it", app.background_source() is not None and app.background_source()[0] == "image")
old = bg
app.random_background()
t_end = time.time() + 10
while time.time() < t_end and app.custom.get("background") == old: pump(.1)
pump(.3)
new = app.custom.get("background")
check("again gives a new background (old copy removed)", new and (new != old) and not os.path.exists(old) and os.path.isfile(new), (old, new))
# no pictures
pictures.pictures_folder = lambda: empty
before = app.custom.get("background"); shown.clear()
app.random_background(); pump(1.0)
check("empty library: friendly message, background kept", len(shown) == 1 and "no pictures" in str(shown[0]).lower() and app.custom.get("background") == before, shown)
pictures.pictures_folder = lambda: None; shown.clear()
app.random_background(); pump(.2)
check("no Pictures folder: friendly message", len(shown) == 1 and "Pictures folder" in str(shown[0]))
print("FAILS:", fails); sys.exit(1 if fails else 0)
