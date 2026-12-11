"""35: speed work - config cache, icon cache, snow governor, lazy imports, arcade idle."""
import os, sys, tempfile, time, json
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
from toolbox_app import core
core.save_config({"keys_prompt_done": True, "a": 1})
# --- lazy: nothing heavy at import
before = set(sys.modules)
import toolbox_app.update, toolbox_app.avatars, toolbox_app.killswitch, toolbox_app.automation, toolbox_app.widgets_extra, toolbox_app.malware_engine, toolbox_app.spotify
new = set(sys.modules) - before
check("requests / ssl / urllib.request not loaded by importing the network modules", not ({"requests", "ssl", "urllib.request"} & new), sorted({"requests", "ssl", "urllib.request"} & new))
# --- config cache
c1 = core.load_config()
check("load gives a private copy", c1 is not core.load_config())
c1["a"] = 99
check("changing the copy does not touch the cache", core.load_config()["a"] == 1)
p = core.peek_config()
check("peek is shared and read only by promise", p is core.peek_config() and p["a"] == 1)
# a write straight to the file by someone else is noticed
path = core.CONFIG_PATH if hasattr(core, "CONFIG_PATH") else None
if path is None:
    import glob
    path = next(iter(glob.glob(os.path.join(home, ".toolbox_data", "*config*.json"))), None)
check("config file located", path is not None, path)
if path:
    time.sleep(0.02)
    d = json.load(open(path)); d["a"] = 7; d["extra"] = "x" * 20
    with open(path, "w") as f: json.dump(d, f)
    check("direct file change is picked up (size/mtime stamp)", core.load_config()["a"] == 7 and core.peek_config()["a"] == 7)
core.save_config({"keys_prompt_done": True, "a": 3})
check("save updates the cache", core.load_config()["a"] == 3 and core.peek_config()["a"] == 3)
# --- icon cache
from toolbox_app import menu, about
import tkinter as tk
root = tk.Tk()
d = menu._icon_cache_dir()
check("icon cache folder is inside the data folder", str(d).startswith(os.path.join(home, ".toolbox_data")), d)
# --- snow governor
from toolbox_app import snow
check("snow governor limits", snow.MAX_FRAME_MS == 110 and 0 < snow.DUTY < 1)
# --- arcade: 2048 stands still without repainting
from toolbox_app.tools import arcade as ar
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True)
def pump(t):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.005)
pump(.5); tool.open_game("2048"); pump(.5)
g = tool.app; n = [0]; orig = g.draw
def cnt(): n[0] += 1; orig()
g.draw = cnt
pump(1.0)
check("2048 does not repaint while nothing moves", n[0] <= 2, n[0])
g.key_down("Left"); g.key_down("Up"); g.key_down("Right"); g.key_down("Down"); pump(.5)
check("2048 repaints while tiles slide and then settles", n[0] >= 3 and g.anim is None, (n[0], g.anim))
m = n[0]; pump(.5)
check("... and is quiet again", n[0] - m <= 1, n[0] - m)
print("FAILS:", fails)
