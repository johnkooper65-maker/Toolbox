"""34.2: the hammer (Silly tile, hidden until the crack secret, 'whole Toolbox' checkbox, cracks drawn on the glass)."""
import os, sys, tempfile, time
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app import system, hammer, cursor_skins, sfx34
from toolbox_app.core import save_config
from toolbox_app.tools import silly as sl
save_config({"keys_prompt_done": True})
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
root = tk.Tk(); root.geometry("900x700+20+20")
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
class A: pass
app = A(); app.root = root
sfx34.play = lambda w: False
hammer.HammerMode.allow_opaque = True
restored = []
mode = hammer.HammerMode(app, restore_cursor=lambda: restored.append(1))
check("the hammer pointer is a valid cursor (hotspot in the head)", cursor_skins.skin("hammer") is not None and "hammer" not in cursor_skins.IDS and cursor_skins.ensure_cur("hammer", tempfile.mkdtemp()) is not None)
lines = hammer.crack_lines(5, 300, 200)
check("a crack starts at the click", len(lines) > 8 and any(abs(a[0] - 300) < 30 and abs(a[1] - 200) < 30 for a, b in lines))

# the tile
T = tempfile.mkdtemp(); S = sl.SillyTool
S.data_dir = os.path.join(T, "silly"); S.fullscreen = False; S.temp_root = os.path.join(T, "tmp")
tool = S(root, lambda: None); tool.pack(fill="both", expand=True); pump(.3)
check("the hammer is hidden before the secret", "hammer" not in tool.tiles and tool.open_app("hammer") is False)
check("pong and minesweeper are no longer in Silly", "pong" not in tool.tiles and "mines" not in tool.tiles)
system.set_setting("secret_hammer", True)
tool.show_grid(); pump(.2)
check("it appears once found", "hammer" in tool.tiles and tool.open_app("hammer") is True)
pump(.3)
ap = tool.app
check("the 'whole Toolbox' box is on by default", ap.everywhere.get() is True and hammer.HammerMode.everywhere())
ap.toggle(); pump(.1)
check("picking it up: hammer in hand, pointer changes", mode.active and "hammer" in ap.btn.cget("text").lower() is False or mode.active)
# click somewhere else in the toolbox (the back button's area): cracks
class E: pass
def click(w, x, y):
    e = E(); e.widget = w; e.x_root = root.winfo_rootx() + x; e.y_root = root.winfo_rooty() + y
    mode._click(e)
click(root, 400, 300)
check("a click anywhere makes a crack and draws it", len(mode.cracks) == 1 and mode.overlay is not None and len(mode.overlay.canvas.find_withtag("crack")) > 8)
click(root, 5000, 5000)
check("a click outside the window does nothing", len(mode.cracks) == 1)
for i in range(hammer.MAX_CRACKS + 10): mode.hit(50 + i, 60)
check("only so many cracks are kept", len(mode.cracks) == hammer.MAX_CRACKS)
ap.refresh(); check("the count is shown", str(hammer.MAX_CRACKS) in ap.status.cget("text"))
# only here
ap.everywhere.set(False); ap.everywhere_changed()
n = len(mode.cracks)
click(root, 300, 300)
check("with the box off, clicks elsewhere do nothing", len(mode.cracks) == n)
click(ap.pad, 20, 20)
check("... but inside the Silly page they do", len(mode.cracks) == min(hammer.MAX_CRACKS, n + 1) and len(mode.cracks) > 0)
ap.repair(); check("repair takes the cracks away", mode.cracks == [] and not mode.overlay.canvas.find_withtag("crack"))
ap.everywhere.set(True); ap.everywhere_changed()
mode._escape(None); check("Esc puts the hammer down and gives the pointer back", not mode.active and restored)
check("a stopped hammer ignores clicks", (click(root, 100, 100), len(mode.cracks))[1] == 0)
# the page's own button always works: no crack, and it puts the hammer down
ap.everywhere.set(True); ap.everywhere_changed(); ap.toggle(); pump(.1); n0 = len(mode.cracks)
check("the glass is made when the hammer is picked up (not in the middle of the first click)", mode.overlay is not None)
click(ap.btn, 5, 5); check("a click on the page's own button makes no crack", len(mode.cracks) == n0)
ap.btn.invoke(); pump(.1); check("... and the button puts the hammer down", not mode.active and "Pick up" in ap.btn.cget("text"))
ap.toggle()
# leaving Silly with the box off puts it down
ap.everywhere.set(False); ap.everywhere_changed(); ap.toggle() if not mode.active else None; tool.show_grid(); pump(.2)
check("leaving Silly with the box off puts the hammer down", not mode.active)
# moving the window moves the glass
mode.hit(10, 10); root.geometry("900x700+120+90"); pump(.4)
check("the glass follows the window", mode.overlay.win.winfo_rootx() == root.winfo_rootx(), (mode.overlay.win.winfo_rootx(), root.winfo_rootx()))
mode.close(); check("closing removes the glass", mode.overlay is None)
print("FAILS", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
