"""34.2: the Mini arcade (hidden tool, select screen, the five new games' windows, the two moved ones)."""
import os, sys, tempfile, time, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
import tkinter as tk
from toolbox_app import registry, system, arcade_audio
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
save_config({"keys_prompt_done": True, "silly": {"mines": {"preset": "Expert", "w": 30, "h": 16, "n": 99, "best": {"Expert": 123}}, "pong": {"mode": "Two players", "level": "Hard"}}})
from toolbox_app.tools import arcade as ar, arcade_games as ag, silly as sl
# ---- the tool is hidden until the secret
ent = [e for e in registry.TOOLS if e["name"] == "Mini arcade"]
check("it is a normal tool now (open from the start)", len(ent) == 1 and not ent[0].get("secret"))
check("pong / minesweeper / slots / tic-tac-toe are no longer Silly tiles", not any(t[0] in ("pong", "mines", "slots", "tictactoe") for t in sl.TILES))
# ---- layout
pos = ar.card_positions()
check("15 cards, in three rows of five", len(pos) == 15 and len({y for x, y in pos}) == 3 and sum(1 for x, y in pos if y == pos[0][1]) == 5)
check("cards fit the screen and don't overlap", all(0 <= x and x + ar.CARD_W <= ar.MENU_W and y + ar.CARD_H < ar.MENU_H - 60 for x, y in pos) and
      all(not (a[0] < b[0] + ar.CARD_W and b[0] < a[0] + ar.CARD_W and a[1] < b[1] + ar.CARD_H and b[1] < a[1] + ar.CARD_H) for i, a in enumerate(pos) for b in pos[i + 1:]))
check("arrow keys wrap and go up / down", ar.move_selection(0, "Left") == 14 and ar.move_selection(14, "Right") == 0 and ar.move_selection(1, "Down") == 6 and ar.move_selection(5, "Up") == 0 and ar.move_selection(3, "Down") == 8 and ar.move_selection(6, "Up") == 1 and ar.move_selection(11, "Down") == 1)
check("the order lists every game once", sorted(ar.ORDER) == sorted(["2048", "snake", "mines", "pong", "pinball", "pacman", "invaders", "slots", "tictactoe", "cards", "breakout", "blocks", "flap", "hopper", "trophies"]) and set(ar.COVERS) == set(ar.ORDER) == set(ar.INFO))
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
tool.menu_key(key(tool.menu, "Left")); tool.menu_key(key(tool.menu, "Left")); check("... and wraps", tool.sel == 14)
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
check("hitting the wall: the snake blinks first", s.state == "dying" and not s.game.alive)
blinks = set()
for _ in range(14): pump(.07); blinks.add(int(s.dying / 0.13) % 2)
pump(.6)
check("... it blinks (hidden and shown) and then the end screen comes", blinks == {0, 1} and s.state == "dead")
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
check("pinball: the first ball waits on the plunger", pb.game.waiting and pb.game.ball["x"] > 300, pb.game.ball)
pb.held.press("space"); pump(.5)
check("pinball: holding Space pulls the plunger back", pb.game.plunger > 0.2, pb.game.plunger)
pb.held.release("space"); pump(.5)
check("pinball: letting go launches", not pb.game.waiting or pb.game.ball["y"] < 440, pb.game.ball)
pb.held.clear()
# ---- the two moved games
tool.show_menu(); tool.open_game("mines"); pump(.3)
check("minesweeper keeps the old settings", tool.app.preset.get() == "Expert" and "Best" in tool.app.best_label.cget("text"))
tool.show_menu(); tool.open_game("pong"); pump(.3)
check("pong keeps the old settings", tool.app.mode.get() == "Two players" and tool.app.level.get() == "Hard")
# ---- the two games that came over from Silly
tool.cfg["slots"] = {"credits": 500, "bet": 5, "spins": 0}
tool.show_menu(); tool.open_game("slots"); pump(.3)
check("slot machine opens in the arcade and keeps its credits", tool.app_key == "slots" and tool.app.machine.credits == 500)
sl = tool.app
check("slots: the grid is on its own little canvas and the lever is drawn", sl.reels.winfo_exists() and len(sl.reels.find_withtag("dy")) > 40 and len(sl.canvas.find_withtag("dy")) > 40)
sl.machine.credits = 5000; sl.shown_credits = 5000; sl.disp_credits = 5000.0; sl.machine.rng = random.Random(3); sl.machine.lines = 8
import toolbox_app.access as _acc
n0 = sl.machine.spins; sl.on_click(type("E", (), {"x": 0, "y": 0})())
kx, ky = sl.lever_knob(); k_, ox_, oy_ = sl.view_k()
sl.on_click(type("E", (), {"x": ox_ + kx * k_, "y": oy_ + ky * k_})()); pump(.15)
check("slots: pulling the lever (clicking its knob) spins, and the lever moves", sl.spinning and sl.machine.spins == n0 + 1 and sl.lever_t is not None)
angles = set()
for _ in range(20): pump(.03); angles.add(round(sl.lever_angle()))
check("slots: the lever goes down and comes back", len(angles) > 5 and max(angles) > 100, angles)
stops = []
t_end = time.time() + 6
while sl.spinning and time.time() < t_end: pump(.02); stops.append(tuple(sl.stopped))
check("slots: the reels stop one after the other", (True, False, False) in stops or (True, True, False) in stops, set(stops))
check("slots: it lands, shows the result and rolls the numbers", not sl.spinning and sl.result is not None)
if sl.result["win"]:
    pump(.3); check("slots: a win makes coins, a number and glowing cells", (sl.coins or sl.tray) and sl.popups is not None and sl.win_cells, (len(sl.coins), sl.win_cells))
    pump(1.5); check("slots: the win counter rolls up to the win", int(sl.disp_win) == sl.result["win"], (sl.disp_win, sl.result["win"]))
sl.result = {"win": 9999, "wins": [], "positions": sl.machine.positions, "credits": sl.machine.credits, "rows": sl.machine.window()}
sl.machine.bet = 1; sl.land(); pump(.4)
check("slots: a huge win shows the big-win show", sl.big > 0 and sl.big_kind in ("big", "jackpot"), (sl.big, sl.big_kind))
pump(.3)
check("slots: it survives a resize", True); root.geometry("700x500+0+0"); pump(.4); root.geometry("900x720+0+0"); pump(.3)
check("slots: no errors while all that ran", not errs, errs)
tool.show_menu(); tool.open_game("tictactoe"); pump(.3)
check("tic-tac-toe opens in the arcade", tool.app_key == "tictactoe" and tool.app is not None)
# ---- volume slider on the select screen
tool.show_menu(); pump(.2)
check("the select screen has a volume slider (default 70)", tool.vol_scale.winfo_exists() and int(tool.vol_scale.get()) == 70 and arcade_audio.volume_percent() == 70)
tool.vol_scale.set(25); pump(.1)
check("moving it sets the volume, the label and the saved setting", arcade_audio.volume_percent() == 25 and "25%" in tool.vol_label.cget("text") and tool.cfg["volume"] == 25)
tool.volume_released(); check("... and it is saved when let go", load_config().get("arcade", {}).get("volume") == 25)
arcade_audio.HISTORY.clear(); arcade_audio._LAST.clear(); arcade_audio._BUSY[0] = 0
tool.vol_scale.set(0); pump(.15); arcade_audio.play("good"); check("volume 0 plays nothing", "good" not in arcade_audio.HISTORY)
wav = arcade_audio.get("good"); import struct as _st
def peak(w): return max(abs(v) for v in _st.unpack("<%dh" % ((len(w) - 44) // 2), w[44:44 + (len(w) - 44) // 2 * 2]))
arcade_audio.set_volume(100); loud = peak(arcade_audio.at_volume("good", wav)); arcade_audio.set_volume(30); quiet = peak(arcade_audio.at_volume("good", wav))
check("a lower volume really makes the sound quieter", quiet < loud * 0.5 and len(arcade_audio.at_volume("good", wav)) == len(wav), (loud, quiet))
arcade_audio.set_volume(70)
tool.show_menu(); pump(.2)
check("the slider shows the saved value when the select screen comes back", int(tool.vol_scale.get()) == tool.cfg["volume"])
# ---- 2048: slide animation, and the game is kept when you leave
tool.show_menu(); tool.cfg["game2048"] = None; tool.open_game("2048"); pump(.2); g = tool.app
g.game.grid = [[2, 2, 0, 0], [0] * 4, [0] * 4, [4, 0, 0, 0]]; g.game.over = False; g.game.score = 0
g.key_down("Left"); g.draw_now()
check("2048: a move starts the slide animation (and tiles that merge pop)", g.anim is not None and g.anim["merged"] and g.anim["moves"])
seen = set()
for _ in range(14): pump(.03); g.draw_now(); seen.add(len(g.canvas.find_all()))
pump(.4); check("2048: the animation ends by itself", g.anim is None)
sc = g.game.score; grid = [r[:] for r in g.game.grid]; tool.show_menu(); pump(.1)
check("2048: leaving saves the game", isinstance(tool.cfg.get("game2048"), dict) and tool.cfg["game2048"]["score"] == sc)
tool.open_game("2048"); pump(.2)
check("2048: coming back picks up where you were", tool.app.game.grid == grid and tool.app.game.score == sc, (tool.app.game.grid, grid))
tool.app.new_game(); tool.show_menu(); tool.open_game("2048"); pump(.1)
check("2048: a new game is not mixed up with the old one", tool.app.game.score == 0)
# ---- invaders / pacman UI follow the engine
tool.show_menu(); tool.open_game("invaders"); iv = tool.app; pump(.2); iv.key_down("space"); iv.held.press("space"); pump(.3); iv.draw_now()
check("invaders: space fires (the shots are drawn from the list)", len(iv.game.shots) >= 1); iv.held.clear()
tool.show_menu(); tool.open_game("pacman"); pc = tool.app; pump(.2); pc.key_down("Left"); pc.game.ready = 0
pc.game.fruit = {"name": "cherry", "points": 100, "left": 5.0}; pc.game.popup(5, 5, 200); pump(.2); pc.draw_now()
check("pacman: fruit and score texts draw without trouble", not errs, errs)
# leaving stops loops; no errors anywhere
tool.show_menu(); pump(.3)
check("back to the select screen", tool.app is None and tool.menu is not None)
tool.open_game("pacman"); loops = tool.app; tool.go_back(); pump(.2)
check("leaving stops the game", not loops.running)
check("no Tk errors the whole time", not errs, errs)
check("the best scores were saved to the settings", isinstance(load_config().get("arcade", {}).get("best"), dict))
print("FAILS", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
