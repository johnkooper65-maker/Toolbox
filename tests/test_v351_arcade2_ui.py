"""V35.1: the screens of Breakout, Blocks, Flap and Hopper inside the arcade (keys, loop, cheat, achievements, resize)."""
import os, sys, time, tempfile
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app import arcade_achievements as aa
from toolbox_app.tools import arcade as ar
FAILS = []
def check(n, ok, extra=""):
    if not ok: FAILS.append(n); print("FAIL", n, extra)
    else: print("ok  ", n)
root = tk.Tk(); root.geometry("1000x800+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5); tool.fast = True
def stat(g, k): return aa.stat(tool.ach, g, k)

# ---------------- Breakout
tool.open_game("breakout"); pump(.4); a = tool.app
check("breakout opens in the ready state", a.state == "ready" and a.ID == "breakout")
a.key_down("space"); pump(.2)
check("space launches", a.state == "play" and not a.game.stuck)
for _ in range(200):                                         # autopilot for a few seconds
    g = a.game
    a.held.keys.clear()
    if g.bx > g.px + 4: a.held.keys["Right"] = time.perf_counter() + 1
    elif g.bx < g.px - 4: a.held.keys["Left"] = time.perf_counter() + 1
    pump(.03)
    if a.state != "play": break
check("it plays and counts bricks", stat("breakout", "bricks") > 0 or a.game.score > 0, a.game.score)
a.key_down("p") if False else None
a.game.lives = 1; a.game.bx, a.game.by, a.game.bvx, a.game.bvy = 5, a.game.H - 2, 0, 400; a.game.stuck = False; pump(.6)
check("losing the last ball ends the game and saves the score", a.state == "dead" and stat("breakout", "score") >= a.game.score)
a.key_down("space"); check("space plays again", a.state == "ready" and a.game.score == 0)
plain = a.game.width(); a.cheating = True; a.restart(); check("cheat: wide paddle", a.game.width() > plain, (plain, a.game.width())); a.cheating = False

# ---------------- Blocks
tool.open_game("blocks"); pump(.4); a = tool.app
check("blocks opens", a.state == "ready" and a.ID == "blocks")
a.key_down("space"); check("space starts", a.state == "play")
for k in ("Left", "Right", "Up", "z", "c", "Down"):
    a.key_down(k); pump(.05)
for _ in range(6):
    a.key_down("space"); pump(.05)                            # hard drops
check("hard drops lock pieces and add score", a.game.score > 0)
for _ in range(60):
    a.key_down("Left" if a.game.piece and a.game.piece["x"] > 0 else "Right"); a.key_down("space"); pump(.02)
    if a.state == "dead": break
check("a stack to the top ends the game", a.state == "dead" and stat("blocks", "score") > 0, a.state)
a.key_down("space"); check("space restarts", a.state == "ready" and a.game.score == 0)
a.key_down("space"); a.paused = True; pump(.2); a.paused = False
check("pausing is harmless", not errs, errs)

# ---------------- Flap
tool.open_game("flap"); pump(.4); a = tool.app
check("flap opens", a.state == "ready" and a.ID == "flap")
a.key_down("space"); check("first flap starts", a.state == "play" and stat("flap", "flaps") == 1)
for _ in range(5): a.key_down("space")
check("flaps are counted", stat("flap", "flaps") >= 5)
pump(2.5)
check("the chick falls to the ground and the game ends", a.state == "dead", a.state)
a.key_down("space"); check("space again restarts", a.state == "ready")
plain = a.game.gap; a.cheating = True; a.restart(); check("cheat: gap gets wider", a.game.gap > plain, (plain, a.game.gap)); a.cheating = False

# ---------------- Hopper
tool.open_game("hopper"); pump(.4); a = tool.app
check("hopper opens", a.state == "ready" and a.ID == "hopper")
a.key_down("space") if hasattr(a, "key_down") else None
for k in ("Up", "Up", "Left", "Right", "Down", "w", "a", "d"):
    a.key_down(k); pump(.08)
pump(.5)
check("hopper plays without errors", not errs, errs)

# ---------------- resize + menu again
for sz in ("500x420", "1400x900", "320x300", "1000x800"):
    root.geometry(sz); pump(.4)
check("all of it survives any window size", not errs, errs)
tool.show_menu(); pump(.3)
check("menu back", not errs, errs)
root.destroy()
print("FAILS:", FAILS)
