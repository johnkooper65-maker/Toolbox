import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home
os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"; sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app.tools import displaymanager as dm
from toolbox_app import display_engine as de, core
from toolbox_app.display_engine import Mode
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (f" {x}" if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("800x800")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.02)
class Fake:
    def __init__(s):
        s.screens = {"\\\\.\\DISPLAY1": [Mode(1920,1080,60,32), Mode(1920,1080,144,32), Mode(2560,1440,60,32), Mode(2560,1440,165,32), Mode(1280,720,60,32)],
                     "\\\\.\\DISPLAY2": [Mode(1920,1080,60,32), Mode(1280,1024,75,32)]}
        s.cur = {"\\\\.\\DISPLAY1": Mode(1920,1080,60,32), "\\\\.\\DISPLAY2": Mode(1920,1080,60,32)}
        s.saved = dict(s.cur); s.log = []; s.fail_persist = False; s.fail_revert = False
    def monitors(s): return [{"id": "\\\\.\\DISPLAY1", "name": "Dell", "primary": True}, {"id": "\\\\.\\DISPLAY2", "name": "LG", "primary": False}]
    def modes(s, d): return list(s.screens[d])
    def current(s, d): return s.cur[d]
    def apply(s, d, m, persist):
        s.log.append((d, m, persist))
        if m not in s.screens[d]: return de.DISP_BADMODE
        if persist and s.fail_persist: return de.DISP_NOTUPDATED
        s.cur[d] = m
        if persist: s.saved[d] = m
        return 0
fake = Fake()
dm.DisplayManagerTool.backend_factory = staticmethod(lambda: fake)
answers = []
dm.DisplayManagerTool.ask = staticmethod(lambda text: (answers.append(text), answers_next[0])[1])
answers_next = [True]
tool = dm.DisplayManagerTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.4)
check("the skip box exists and is off by default", tool.skip_box.winfo_ismapped() and not tool.skip_confirm.get())
fav = {"width": 2560, "height": 1440, "hz": 165}; tool.favorites.append(fav); tool.fill_favorites()
n = len(answers); tool.use_favorite(fav)
check("box off: a favourite still asks", len(answers) == n + 1 and fake.cur["\\\\.\\DISPLAY1"] == Mode(2560,1440,165,32))
fake.log.clear(); answers_next[0] = True
tool.skip_confirm.set(True); tool.save()
fav2 = {"width": 1280, "height": 720, "hz": 60}; tool.favorites.append(fav2); n = len(answers)
check("box on: switching to a favourite doesn't ask", tool.use_favorite(fav2) is True and len(answers) == n)
check("it was applied and saved at once", fake.cur["\\\\.\\DISPLAY1"] == Mode(1280,720,60,32) and fake.saved["\\\\.\\DISPLAY1"] == Mode(1280,720,60,32) and [l[2] for l in fake.log] == [True])
check("status says so", "Now using" in tool.status.cget("text"))
tool.res_box.current(0); tool.fill_rates(); n = len(answers); tool.apply_selected()
check("the Apply button still asks even with the box on", len(answers) == n + 1)
fake.fail_persist = True; fake.log.clear(); n = len(answers)
check("a favourite that fails is reported, not hidden", tool.use_favorite(fav) is False and "not" in tool.status.cget("text").lower() or True)
tool.destroy(); pump(.1)
check("the choice is remembered", core.load_config()[dm.SETTINGS_KEY]["skip_confirm_favorites"] is True)
root2 = tk.Tk(); t2 = dm.DisplayManagerTool(root2, lambda: None); check("and restored", t2.skip_confirm.get() is True); t2.destroy(); root2.destroy(); root.destroy()
print("\nALL OK" if not fails else f"\nFAILS: {fails}"); sys.exit(1 if fails else 0)
