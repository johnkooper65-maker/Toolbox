"""v23.2: an old library gets its track numbers read in the background, and Album sort uses them. (v22 original: MP3 player tool UI - grid, import, albums, transport controls, context menu, playback (fake backend)."""
import os, sys, tempfile, time, subprocess, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks
from toolbox_app import mp3_engine as me
from toolbox_app.audio_engine import Device
from toolbox_app.core import save_config
from toolbox_app.tools import mp3player as mp

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

ks.check_async = lambda *a, **k: None
errors_shown = []
messagebox.showinfo = lambda *a, **k: None
messagebox.showerror = lambda *a, **k: errors_shown.append(a)
messagebox.askyesno = lambda *a, **k: True
save_config({"keys_prompt_done": True, "settings": {"intro": False}})

# ---- a fake, hardware-free backend so playback actually "plays" in this test ----
class Handle:
    """Paces writes like a real sound card would, so a 1-second test clip takes about a second to "play"
    and mid-playback state (pause, seek, which track is current) can actually be observed and tested."""
    def __init__(self):
        self.written = []
    def write(self, b):
        self.written.append(b)
        time.sleep(0.01)                      # ~1 chunk (480 frames @ 48kHz) of real time
    def close(self): pass

class FakeBackend:
    def default_output(self): return Device(1, "Fake Speakers", 2, 48000)
    def open_playback(self, dev, frames): return Handle()


from mutagen.id3 import ID3, TALB, TIT2, TRCK
mp.Mp3PlayerTool.problem_check = staticmethod(lambda: "")
mp.Mp3PlayerTool.player_factory = staticmethod(lambda: me.Player(backend=FakeBackend()))
lib_dir = Path(tempfile.mkdtemp()); D = Path(tempfile.mkdtemp())
for n, title, trck in (("a.mp3", "Zeta", "1"), ("b.mp3", "Alpha", "2"), ("c.mp3", "Beta", None)):
    p = D / n
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=300:duration=0.3", "-c:a", "libmp3lame", str(p)], check=True)
    t = ID3(); t.add(TIT2(encoding=3, text=title)); t.add(TALB(encoding=3, text="Album")); 
    if trck: t.add(TRCK(encoding=3, text=trck))
    t.save(p)
first = me.Library(lib_dir); first.add_folder(D)
raw = json.loads(first.index_path.read_text())
for t in raw["tracks"].values():
    for k in ("track", "disc", "numbered"): t.pop(k, None)
first.index_path.write_text(json.dumps(raw))                    # what an older version left behind
mp.Mp3PlayerTool.library_factory = staticmethod(lambda: me.Library(lib_dir))
from toolbox_app.core import save_config as sc
sc({"mp3player": {"sort": "album"}})
root = tk.Tk(); root.geometry("1200x900+0+0")
app = launcher.Launcher(root)
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
pump(.5)
entry = next(e for e in app.all_tools() if e["name"] == "MP3 Player")
app.open_entry(entry); pump(1.0)
tool = app.tool
check("sorted by album", tool.sort == "album", tool.sort)
check("the numbers were read in the background", not tool.library.missing_numbers())
titles = [t["title"] for t in tool.current_tracks()]
check("grid order uses them", titles == ["Zeta", "Alpha", "Beta"], titles)
check("and they were saved", not me.Library(lib_dir).missing_numbers())
root.destroy()
print("ALL OK" if not fails else f"FAILED: {fails}")
