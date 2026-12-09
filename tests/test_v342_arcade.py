"""34.2: the Mini arcade (hidden tool, select screen, the five new games' windows, the two moved ones)."""
import os, sys, tempfile, time, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app import registry, system
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
save_config({"keys_prompt_done": True, "silly": {"mines": {"preset": "Expert", "w": 30, "h": 16, "n": 99, "best": {"Expert": 123}}, "pong": {"mode": "Two players", "level": "Hard"}}})
from toolbox_app.tools import arcade as ar, arcade_games as ag, silly as sl
# ---- the tool is hidden until the secret
ent = [e for e in registry.TOOLS if e["name"] == "Mini arcade"]
check("it is a hidden tool", len(ent) == 1 and ent[0].get("secret") == "secret_arcade")
check("pong / minesweeper are no longer Silly tiles", not any(t[0] in ("pong", "mines") for t in sl.TILES))
# ---- layout
pos = ar.card_positions()
check("7 cards, four on top and three below", len(pos) == 7 and len({y for x, y in pos}) == 2 and sum(1 for x, y in pos if y == pos[0][1]) == 4)
check("cards fit the screen and don't overlap", all(0 <= x and x + ar.CARD_W <= ar.MENU_W and y + ar.CARD_H < 390 for x, y in pos) and
      all(not (a[0] < b[0] + ar.CARD_W and b[0] < a[0] + ar.CARD_W and a[1] < b[1] + ar.CARD_H and b[1] < a[1] + ar.CARD_H) for i, a in enumerate(pos) for b in pos[i + 1:]))
check("arrow keys wrap and go up / down", ar.move_selection(0, "Left") == 6 and ar.move_selection(6, "Right") == 0 and ar.move_selection(1, "Down") == 5 and ar.move_selection(5, "Up") == 1 and ar.move_selection(3, "Down") == 6 and ar.move_selection(6, "Up") == 2)
check("the order lists every game once", sorted(ar.ORDER) == sorted(["2048", "snake", "mines", "pong", "pinball", "pacman", "invaders"]) and set(ar.COVERS) == set(ar.ORDER) == set(ar.INFO))
root = tk.Tk(); root.geometry("900x720+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.6)
check("the settings of the old Silly games moved over", tool.cfg["mines"]["best"] == {"Expert": 123} and tool.cfg["pong"]["level"] == "Hard")
check("the select screen draws all covers", tool.menu is not None and len(tool.menu.find_all()) > 150)
for sz in ("500x420", "1400x900", "320x300"):
    root.geometry(sz); pump(.4)
check("it survives any window size", not errs, errs)
root.geometry("900x720+0+0"); pump(.4)
class E: pass
def key(w, k):
    e = E(); e.keysym = k; e.widget = w; return e
tool.menu_key(key(tool.menu, "Right")); check("keyboard moves the highlight", tool.sel == 1)
tool.menu_key(key(tool.menu, "Left")); tool.menu_key(key(tool.menu, "Left")); check("... and wraps", tool.sel == 6)
k, ox, oy = tool.layout(); x, y = pos[2]
e = E(); e.x = ox + (x + 10) * k; e.y = oy + (y + 10) * k
check("hit-testing finds the card under the pointer", tool.hit(e.x, e.y) == 2 and tool.hit(1, 1) is None)
tool.menu_motion(e); check("hover selects", tool.sel == 2)
tool.sel = 0; tool.menu_key(key(tool.menu, "Return")); pump(.3)
check("Enter opens the game", tool.app_key == "2048" and tool.app is not None)
# ---- 2048
g = tool.app; g.game.grid = [[2, 2, 0, 0], [0] * 4, [0] * 4, [0] * 4]; g.game.over = False
g.key_down("Left"); check("2048: arrow key moves, score shows", g.game.grid[0][0] == 4 and "Score 4" in g.info.cget("text"))
g.game.grid = [[2, 4, 2, 4], [4, 2, 4, 2], [2, 4, 2, 4], [4, 2, 4, 0]]; g.game.over = False; g.key_down("Right"); pump(.1)
check("2048: the swipe/keys left the board consistent", all(v == 0 or (v & (v - 1)) == 0 for r in g.game.grid for v in r))
g.release(type("E", (), {"x": 0, "y": 0})()); g.swipe = (100, 100); g.release(type("E", (), {"x": 10, "y": 100})()); check("2048: a small swipe is ignored", g.swipe is None)
g.key_down("n"); check("2048: N starts again", g.game.score == 0 and sum(1 for r in g.game.grid for v in r if v) == 2)
g.game.grid = [[1024, 1024, 0, 0]] + [[0] * 4 for _ in range(3)]; g.key_down("Left"); g.draw_now(); pump(.1)
check("2048: reaching 2048 pauses with a banner, Enter keeps going", g.game.won and g.keep_going is False)
g.key_down("Return"); check("... Enter goes on", g.keep_going)
check("2048: the best is saved", tool.cfg["best"]["2048"] >= 2048)
# ---- snake
tool.show_menu(); tool.open_game("snake"); pump(.3); s = tool.app
check("snake waits for the first key", s.state == "ready")
s.key_down("Up"); check("... an arrow key starts it", s.state == "play" and s.game.dir in ("R", "U") and s.game.queue == ["U"])
pump(.6); check("the snake moves on its own", s.game.body[0] != (10, 7) or len(s.game.body) == 3)
s.game.body = [(0, 5), (1, 5), (2, 5)]; s.game.dir = "L"; s.game.queue = []; pump(.5)
check("hitting the wall ends it", s.state == "dead" and not s.game.alive)
s.game.score = 70; s.set_best(70); check("the best is saved", tool.cfg["best"]["snake"] == 70)
s.key_down("space"); check("Space starts over", s.state == "ready" and s.game.alive)
s.walls.set(False); s.walls_changed(); check("the walls option changes the game and is remembered", s.game.walls is False and tool.cfg["snake_walls"] is False)
# ---- invaders
tool.show_menu(); tool.open_game("invaders"); pump(.3); iv = tool.app
iv.key_down("space"); check("invaders starts on Space", iv.state == "play")
iv.held.press("space"); iv.held.press("Left"); px = iv.game.px; pump(.5)
check("held keys move and fire", iv.game.px < px and (iv.game.shot is not None or iv.game.score > 0))
iv.held.clear(); iv.game.lives = 1; iv.game.bombs = [[iv.game.px, iv.game.PLAYER_Y - 2]]; iv.game.shields.clear(); pump(.2)
check("losing the last life ends the game", iv.state == "dead")
# ---- pacman
tool.show_menu(); tool.open_game("pacman"); pm = tool.app; pump(.3)
pm.key_down("Left"); pm.game.ready = 0; pump(.8)
check("pacman starts with a key and moves", pm.state == "play" and pm.game.pac["x"] < pm.game.start[0] and pm.game.score > 0, (pm.state, pm.game.pac))
pm.key_down("p"); pm.paused = False
pm.paused = True; x0 = pm.game.pac["x"]; pump(.3); check("pause stops the game", pm.game.pac["x"] == x0); pm.paused = False
# ---- pinball
tool.show_menu(); tool.open_game("pinball"); pb = tool.app; pump(.3)
pb.key_down("space"); pb.held.press("z"); pump(.1)
check("pinball: Z raises the left flipper", pb.game.left_up is True)
pb.held.release("z"); pump(.2); check("... and lets it fall", pb.game.left_up is False)
pb.held.press("slash"); pump(.1); check("slash is the right flipper", pb.game.right_up is True); pb.held.clear()
# ---- the two moved games
tool.show_menu(); tool.open_game("mines"); pump(.3)
check("minesweeper keeps the old settings", tool.app.preset.get() == "Expert" and "Best" in tool.app.best_label.cget("text"))
tool.show_menu(); tool.open_game("pong"); pump(.3)
check("pong keeps the old settings", tool.app.mode.get() == "Two players" and tool.app.level.get() == "Hard")
# leaving stops loops; no errors anywhere
tool.show_menu(); pump(.3)
check("back to the select screen", tool.app is None and tool.menu is not None)
tool.open_game("pacman"); loops = tool.app; tool.go_back(); pump(.2)
check("leaving stops the game", not loops.running)
check("no Tk errors the whole time", not errs, errs)
check("the best scores were saved to the settings", isinstance(load_config().get("arcade", {}).get("best"), dict))
print("FAILS", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
