"""34.3: Minesweeper keeps a game that is going (save & quit, or just leaving), with the time so far; the timer waits while it is away."""
import os, sys, tempfile, time, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import games_engine as ge
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
# ---- the board
b = ge.Board(30, 16, 99, random.Random(5)); b.reveal(15, 8); b.toggle_flag(0, 0); b.reveal(2, 2)
d = b.state_data()
import json; d = json.loads(json.dumps(d))
c = ge.Board.from_state(d)
check("a saved board comes back the same", c is not None and c.mine == b.mine and c.state == b.state and c.count == b.count and c.opened == b.opened and c.placed and (c.w, c.h, c.mines) == (30, 16, 99))
check("... and plays on", c.reveal(*next((x, y) for y in range(16) for x in range(30) if c.state[c.idx(x, y)] == ge.HIDDEN and not c.mine[c.idx(x, y)])) is not None and not c.lost)
check("a game that was lost is not carried on", ge.Board.from_state(dict(d, cells="".join("1" if i in d["mine"] else "0" for i in range(480)))) is None)
check("garbage is refused", all(ge.Board.from_state(x) is None for x in (None, {}, dict(d, cells="12"), dict(d, mine=[1, 2]), dict(d, w=3), dict(d, cells="9" * 480), dict(d, placed=False), "x")))
big = ge.Board(50, 40, 400, random.Random(1)); big.reveal(25, 20)
check("the biggest board round-trips", ge.Board.from_state(json.loads(json.dumps(big.state_data()))).state == big.state)
# ---- the game window
from toolbox_app.tools import arcade as ar
root = tk.Tk(); root.geometry("900x720+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
class E: pass
def click(g, x, y, what="open"):
    e = E(); e.x = g.org[0] + x * g.cell + 2; e.y = g.org[1] + y * g.cell + 2; g.click(e, what)
save_config({"keys_prompt_done": True})
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
tool.open_game("mines"); pump(.3)
g = tool.app
g.preset.set("Expert"); g.preset_changed(); pump(.2)
check("expert board", (g.board.w, g.board.h) == (30, 16))
g.board.rng = random.Random(3)
click(g, 15, 8); pump(.4)
check("the clock runs after the first move", g.started is not None)
g.started -= 100                                                  # pretend 100 s have passed
click(g, 0, 0, "flag"); pump(.3)
opened = sum(1 for v in g.board.state if v == ge.OPEN); flags = g.board.flags
g.save_and_quit(); pump(.3)
saved = load_config().get("arcade", {}) if False else tool.cfg["mines"]
check("Save & quit goes back to the list of games", tool.app is None)
check("the game and its time are kept", isinstance(saved.get("save"), dict) and 99 <= saved["save"]["elapsed"] <= 104, saved.get("save", {}).get("elapsed"))
time.sleep(1.2)                                                   # time away must not count
tool.open_game("mines"); pump(.4)
g = tool.app
check("the same game is back: size, opened cells and flags", (g.board.w, g.board.h) == (30, 16) and sum(1 for v in g.board.state if v == ge.OPEN) == opened and g.board.flags == flags and g.preset.get() == "Expert")
check("the timer waits (shows the saved time, not running)", g.started is None and 99 <= g.elapsed <= 104 and "Time: %d" % g.elapsed == g.time_label.cget("text"))
pump(.6); check("... and still waits", g.started is None and g.elapsed <= 104)
nxt = next((x, y) for y in range(16) for x in range(30) if g.board.state[g.board.idx(x, y)] == ge.HIDDEN and not g.board.mine[g.board.idx(x, y)])
click(g, *nxt); pump(.3)
check("the first move after it carries the time on from where it was", g.started is not None and 99 <= g.played() <= 106 and g.status.cget("text") == "", g.played())
# leaving by "back" keeps it too, a new game forgets it
tool.show_menu(); pump(.3)
check("leaving with the back button keeps the game", isinstance(tool.cfg["mines"].get("save"), dict))
tool.open_game("mines"); pump(.3); g = tool.app
g.new_game(); pump(.2)
tool.show_menu(); pump(.3)
check("a new game that was not started keeps nothing", "save" not in tool.cfg["mines"])
# a finished game is not kept
tool.open_game("mines"); pump(.3); g = tool.app
g.board.rng = random.Random(2); click(g, 4, 4); pump(.2)
mine = next((x, y) for y in range(g.board.h) for x in range(g.board.w) if g.board.mine[g.board.idx(x, y)])
click(g, *mine); pump(.2)
check("lost", g.board.lost)
tool.show_menu(); pump(.3)
check("a lost game is not kept", "save" not in tool.cfg["mines"])
# a broken save is ignored
tool.cfg["mines"] = {"preset": "Beginner", "w": 9, "h": 9, "n": 10, "best": {}, "save": {"board": {"w": 9}, "elapsed": "x"}}
tool.open_game("mines"); pump(.3); g = tool.app
check("a broken save starts a normal game", g.board is not None and not g.board.placed and g.started is None)
# it really reaches the disk: a brand-new tool picks the game up
tool.show_menu(); pump(.2)
tool.cfg["mines"] = {"preset": "Expert", "w": 30, "h": 16, "n": 99, "best": {}}
tool.open_game("mines"); pump(.3); g = tool.app; g.board.rng = random.Random(9); click(g, 15, 8); pump(.2); g.save_and_quit(); pump(.2)
tool.destroy(); pump(.2)
tool2 = ar.ArcadeTool(root, lambda: None); tool2.pack(fill="both", expand=True); pump(.4)
tool2.open_game("mines"); pump(.3); g2 = tool2.app
check("a new window finds the saved game on disk", g2.board.placed and g2.board.opened > 0 and (g2.board.w, g2.board.h) == (30, 16))
check("no errors", not errs, errs)
print("FAILS:", fails)
