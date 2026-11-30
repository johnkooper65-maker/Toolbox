import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
import toolbox_app.killswitch as ks
ks.check_async = lambda *a, **k: None
from toolbox_app import windowstate as ws, launcher
from toolbox_app.core import load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
M1 = (0, 0, 1920, 1040); M2 = (1920, 0, 3840, 1040); ML = (-1280, 0, 0, 1024)
# ---- fit
check("same place on the same screen", ws.fit({"x": 100, "y": 80, "w": 800, "h": 700}, [M1, M2]) == (100, 80, 800, 700))
check("second screen kept", ws.fit({"x": 2200, "y": 50, "w": 900, "h": 600}, [M1, M2]) == (2200, 50, 900, 600))
r = ws.fit({"x": 2200, "y": 50, "w": 900, "h": 600}, [M1])
check("second screen unplugged -> centred on the main one", r == (510, 220, 900, 600), r)
r = ws.fit({"x": -1200, "y": 100, "w": 800, "h": 600}, [M1])
check("left screen unplugged", M1[0] <= r[0] and r[0] + r[2] <= M1[2] and r[1] >= 0, r)
r = ws.fit({"x": 1800, "y": 900, "w": 800, "h": 700}, [M1])
check("hanging off the edge is pulled back in", r[0] + r[2] <= 1920 and r[1] + r[3] <= 1040, r)
r = ws.fit({"x": 0, "y": 0, "w": 3000, "h": 2000}, [M1])
check("too big is shrunk to the screen", r[2] <= 1920 and r[3] <= 1040, r)
r = ws.fit({"x": -32000, "y": -32000, "w": 800, "h": 600}, [M1, M2])
check("minimized coordinates are rescued", r[0] >= 0 and r[1] >= 0, r)
r = ws.fit({"x": 1850, "y": 20, "w": 800, "h": 600}, [M1, M2])
check("spanning two screens stays on the larger part", r[0] >= 1850 - 1 and ws.on_a_screen(r, [M1, M2]), r)
r = ws.fit({"x": 1000, "y": 1030, "w": 800, "h": 600}, [M1])
check("title bar below the screen is rescued", r[1] + 48 <= 1040, r)
check("negative-origin screen works", ws.fit({"x": -1000, "y": 50, "w": 700, "h": 500}, [M1, ML]) == (-1000, 50, 700, 500))
check("nothing saved -> centred default", ws.fit(None, [M1], default_size=(820, 790)) == (550, 125, 820, 790))
# ---- store / load / keeper
check("nothing stored at first", ws.load() is None)
ws.store(120, 90, 1000, 700, False)
check("stored", ws.load() == {"x": 120, "y": 90, "w": 1000, "h": 700, "zoomed": False})
cfg = load_config(); cfg["window"] = {"x": "bad"}
from toolbox_app.core import save_config; save_config({"window": {"x": "bad"}})
check("garbage is ignored", ws.load() is None)
ws.store(300, 200, 1000, 700, False)
root = tk.Tk(); root.geometry("820x790+10+10")
def pump(t=.3):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
app = launcher.Launcher(root)
app.window_keeper.mons = lambda: [(0, 0, 1600, 1200)]
pump(.3)
used = app.window_keeper.restore(); pump(.3)
check("launcher restores the saved rectangle", used == (300, 200, 1000, 700) and root.winfo_width() == 1000, (used, root.geometry()))
root.geometry("900x800+50+40"); pump(1.0)
d = ws.load()
check("moving/resizing is saved after a moment", d["w"] == 900 and d["h"] == 800 and d["x"] == 50 and d["y"] == 40, d)
app.on_close() if False else None
root.geometry("700x650+700+300"); app.window_keeper.save_now()
check("save_now stores immediately", ws.load()["w"] == 700)
# maximized flag survives
ws.store(10, 10, 800, 600, True)
k = ws.Keeper(root, mons=lambda: [(0, 0, 1600, 1200)]); k.restore()
check("zoomed flag read", k.zoomed is True)
ws.store(-5000, 100, 800, 600, False)
k.restore(); pump(.2)
check("off-screen saved spot ends up on a real screen", 0 <= root.winfo_x() <= 800, root.geometry())
print("ALL OK" if not fails else fails)
root.destroy()
