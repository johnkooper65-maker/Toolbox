"""V30.1: the Achievements tab of Silly only exists while the super secret setting is on."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import achievements as A, system, killswitch as ks
from toolbox_app.core import save_config
from toolbox_app.tools import silly
fails = []
def check(n, c, extra=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(extra) if (extra and not c) else ""))
    if not c: fails.append(n)
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
root = tk.Tk(); root.geometry("900x700+0+0")
def pump(s=.2):
    e = time.time() + s
    while time.time() < e: root.update(); time.sleep(.02)
silly.SillyTool.data_dir = os.path.join(home, "silly")
system.set_setting(A.SETTING, False)
tool = silly.SillyTool(root, lambda: None); tool.pack(fill="both", expand=True); pump()
check("off: no Achievements tile", "achievements" not in tool.tiles and "fireplace" in tool.tiles, list(tool.tiles))
check("off: it cannot be opened either", tool.open_app("achievements") is False and tool.app is None)
A.set_enabled(True); pump()
check("switching on while Silly is open adds the tile", "achievements" in tool.tiles)
check("on: it opens", tool.open_app("achievements") is True and tool.app_key == "achievements")
A.set_enabled(False); pump()
check("switching off while the tab is open closes it", tool.app is None and "achievements" not in tool.tiles, (tool.app_key,))
check("setting really off", system.get_setting(A.SETTING, True) is False)
tool.destroy(); pump()
check("listener removed on close", not A.LISTENERS, A.LISTENERS)
print("FAILS:", fails); sys.exit(1 if fails else 0)
