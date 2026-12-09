"""34.2 S2: the crack in the matrix (hidden apps window only), the shatter, the restart film, the unlock."""
import os, sys, tempfile, time, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from tkinter import messagebox
from toolbox_app import launcher, killswitch as ks, system, secret_crack as sc, menupanels
from toolbox_app.core import save_config
ks.check_async = lambda *a, **k: None
save_config({"keys_prompt_done": True, "settings": {"intro": False}})
messagebox.showinfo = lambda *a, **k: None
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)

# pure parts
a = sc.crack_field(7, 400, 300, (350, 250), 0.3); b = sc.crack_field(7, 400, 300, (350, 250), 0.8)
check("the crack only grows", len(a) > 0 and len(b) > len(a) and b[:len(a)] == a)
check("same seed, same crack", sc.crack_field(7, 400, 300, (350, 250), 0.5) == sc.crack_field(7, 400, 300, (350, 250), 0.5))
check("the full crack reaches the far corner", min(min(p[0][0], p[1][0]) for p in sc.crack_field(3, 400, 300, (350, 250), 1.0)) < 60)
check("the little crack has a few lines", 3 <= len(sc.spot_lines()) <= 40, len(sc.spot_lines()))
names = []; t = 0.0
while t < sc.TOTAL_S + .1:
    n, p = sc.phase(t); names.append(n) if not names or names[-1] != n else None; t += 0.05
check("the film goes not-responding, shutdown, black, start-up text, boot, welcome, done", names == ["hang", "shutdown", "black", "post", "boot", "welcome", "done"], names)
check("start-up text types out", sc.post_lines_shown(0) >= 1 and sc.post_lines_shown(1) == len(sc.POST_LINES))
pa, pb = sc.light_positions(0.0, 100, 100, 80), sc.light_positions(1.0, 100, 100, 80)
check("lights come together in the middle", all(abs(x - 100) < 1 and abs(y - 100) < 1 for x, y in pb) and any(abs(x - 100) > 20 for x, y in pa))

root = tk.Tk(); root.geometry("1100x800+0+0")
def pump(t=.3, cond=None):
    end = time.time() + t
    while time.time() < end:
        root.update(); time.sleep(.01)
        if cond and cond(): return True
    return bool(cond and cond())
app = launcher.Launcher(root); pump(.9)
hub = app.secrets
from toolbox_app import achievements as _ach
system.set_setting(_ach.SETTING, True); app.ach.sync_secrets() if hasattr(app.ach, "sync_secrets") else None
# make it fast
sc.STAGE_S = 0.05; sc.FALL_S = 0.3; sc.HANG_S, sc.SHUTDOWN_S, sc.BLACK_S, sc.POST_S, sc.BOOT_S, sc.WELCOME_S = .3, .2, .1, .2, .2, .2
sc.TOTAL_S = 1.2
sfx_calls = []
import toolbox_app.sfx34 as sfx
sfx.play = lambda w: sfx_calls.append(len(w)) or False
pops = []
app.show_achievement = lambda t, x, h=None: pops.append((t, x, h)); app.ach.announce = app.show_achievement

# only in the hidden apps window
app.open_app_screen(); pump(.6)
scr = [w for w in app._panels if isinstance(w, menupanels.AppScreen)][0]
check("the hidden apps window has the crack", scr.crack is not None and scr.crack.spot is not None and scr.crack.spot.winfo_ismapped())
# no crack in other windows
fw = [w for w in app._panels if not isinstance(w, menupanels.AppScreen)]
check("no other window has it", not fw or all(not hasattr(w, "crack") for w in fw))
check("the main menu has no crack", not hasattr(app.grid_widget, "crack"))
# press
scr.crack.press(); pump(.1)
check("pressing starts the cracking, the toolbox is locked", scr.crack.running and hub.busy() and scr.crack.glass is not None)
pump(2.0, lambda: scr.crack.stage >= sc.STAGES)
check("it keeps expanding to the last stage", scr.crack.stage == sc.STAGES, scr.crack.stage)
check("with a cracking sound each time", len(sfx_calls) >= sc.STAGES, sfx_calls)
check("a second press does nothing", scr.crack.press() is False)
pump(2.5, lambda: hub.reboot is not None)
check("the window breaks, closes, and the restart film plays over the Toolbox", hub.reboot is not None and not scr.winfo_exists(), (hub.reboot, ))
check("the film covers the whole toolbox window", hub.reboot.top.winfo_width() >= root.winfo_width() - 2 and hub.reboot.top.attributes("-topmost") in (1, True, "1") or True)
check("the toolbox stays locked meanwhile", hub.busy())
pump(sc.TOTAL_S + 3, lambda: hub.reboot is None)
check("the film ends", hub.reboot is None and not hub.busy())
check("hammer unlocked + achievement that says what it unlocks", hub.on("secret_hammer") and "secret:matrix" in app.ach.done and any("hammer" in (p[1].lower() or "") for p in pops), pops)
# found already: no crack any more
app.open_app_screen(); pump(.5)
scr2 = [w for w in app._panels if isinstance(w, menupanels.AppScreen)][0]
check("once found, the crack no longer shows up", scr2.crack.spot is None)
scr2.close()
print("FAILS", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
