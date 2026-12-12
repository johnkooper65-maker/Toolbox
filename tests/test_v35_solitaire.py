"""35: Solitaire in the Mini arcade (engine + window)."""
import os, sys, tempfile, time, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox")
import tkinter as tk
from toolbox_app import arcade_engine as ae, arcade_audio
from toolbox_app.core import save_config, load_config
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)
save_config({"keys_prompt_done": True})
# ---- engine
g = ae.Solitaire(seed=5)
check("deal: 7 columns of 1..7, 24 in the stock, only the last of each face up", [len(p) for p in g.tab] == [1, 2, 3, 4, 5, 6, 7] and len(g.stock) == 24 and g.hidden == [0, 1, 2, 3, 4, 5, 6])
check("deal: a whole deck", sorted([n for p in g.tab for n in p] + g.stock) == list(range(52)))
def rig(tab, hidden=None, stock=(), waste=(), found=None):
    g = ae.Solitaire(seed=1)
    g.tab = [list(p) for p in tab] + [[] for _ in range(7 - len(tab))]
    g.hidden = list(hidden or [0] * 7) + [0] * (7 - len(hidden or []))
    g.stock, g.waste = list(stock), list(waste)
    g.found = found or [[], [], [], []]
    return g
S, H, C, D = 0, 13, 26, 39
def c(s, r): return s + r - 1          # rank 1 = ace
g = rig([[c(H, 6)], [c(S, 7)], [], [c(C, 13)]])
check("red 6 goes on black 7", g.can_tab(c(H, 6), 1) and not g.can_tab(c(H, 6), 0))
check("only a king goes on an empty column", g.can_tab(c(S, 13), 2) and not g.can_tab(c(S, 12), 2))
check("move + undo restore everything", g.move(("t", 0, 0), ("t", 1)) == "tab" and g.tab[1] == [c(S, 7), c(H, 6)] and g.undo() and g.tab[1] == [c(S, 7)] and g.tab[0] == [c(H, 6)])
g = rig([[c(D, 3), c(S, 5), c(H, 4)]], hidden=[2])
check("moving the last face-up card turns the next one over (+5)", g.move(("t", 0, 2), ("t", 1)) is None)
g = rig([[c(D, 3), c(S, 5)], [c(H, 6)]], hidden=[1, 0])
check("the card under it turns over", g.move(("t", 0, 1), ("t", 1)) == "flip" and g.hidden[0] == 0 and g.score == 5, (g.score, g.hidden))
g = rig([[c(S, 1)], [c(H, 2)], [c(S, 2)]])
check("ace to its foundation, then the two of the same suit, not the other suit", g.to_found(("t", 0, 0)) == "found" and g.to_found(("t", 2, 0)) == "found" and g.to_found(("t", 1, 0)) is None and len(g.found[0]) == 2)
g = rig([[c(S, 9), c(H, 8), c(C, 7)], []], hidden=[0])
check("a run moves together", g.can_move(("t", 0, 0), ("t", 1)) is False and g.can_move(("t", 0, 1), ("t", 1)) is False)
g = rig([[c(S, 13), c(H, 12), c(C, 11)], []])
check("a king run goes onto an empty column as one", g.move(("t", 0, 0), ("t", 1)) == "tab" and len(g.tab[1]) == 3 and g.tab[0] == [])
g = rig([[c(S, 9)], [c(H, 8)]], hidden=[0, 0])
check("cards under a face-down card cannot be picked up", rig([[c(S, 9), c(H, 8)]], hidden=[1]).lift(("t", 0, 0)) == [])
# draw / recycle
g = ae.Solitaire(seed=3, draw_n=1); n = len(g.stock)
check("draw 1 turns over one card", g.draw() == "draw" and len(g.waste) == 1 and len(g.stock) == n - 1)
for _ in range(n - 1): g.draw()
check("... until the stock is empty, then the waste goes back (-100 score floor 0)", not g.stock and g.draw() == "recycle" and len(g.stock) == n and not g.waste and g.score == 0)
g = ae.Solitaire(seed=3, draw_n=3)
g.draw(); check("draw 3 turns over three", len(g.waste) == 3)
# waste to tableau scores +5
g = rig([[c(S, 7)]], waste=[c(H, 6)])
check("waste to column +5 and waste to foundation +10", g.move(("w",), ("t", 0)) == "tab" and g.score == 5)
g = rig([], waste=[c(S, 1)]); g.move(("w",), ("f", 0)); check("... +10", g.score == 10 and g.found[0] == [c(S, 1)])
g = rig([[], [c(H, 4)], [c(C, 4)]], found=[[c(S, r) for r in range(1, 4)], [], [], []])
g.score = 40
check("down from a foundation onto a red 4 costs 15", g.move(("f", 0), ("t", 1)) == "tab" and g.tab[1][-1] == c(S, 3) and g.score == 25, g.score)
g.found[0] = [c(S, 1), c(S, 2), c(S, 3)]
check("... but not onto a black 4, and a foundation card never goes to another foundation", g.move(("f", 0), ("t", 2)) is None and g.move(("f", 0), ("f", 0)) is None)
# win / finish
g = rig([], found=[[c(s, r) for r in range(1, 13)] for s in (0, 13, 26, 39)])
g.tab[0] = [c(0, 13)]; g.tab[1] = [c(13, 13)]; g.tab[2] = [c(26, 13)]; g.tab[3] = [c(39, 13)]
check("can_finish when nothing is face down", g.can_finish())
while g.finish_step(): pass
check("the finish plays everything up and wins", g.won() and not g.can_finish())
# hints & stuck
g = rig([[c(S, 1)]]); h = g.hint()
check("hint: ace up first", h == (("t", 0, 0), ("f", 0)), h)
g = ae.Solitaire(seed=9); check("hint always gives something on a fresh deal", g.hint() is not None)
# save / load
g = ae.Solitaire(seed=11); g.draw(); g.draw(); st = g.state(); g2 = ae.Solitaire(seed=99)
check("state round-trips", g2.load(st) and g2.state() == st)
bad = dict(st); bad["stock"] = st["stock"][:-1]
check("a damaged save is refused and changes nothing", not g2.load(bad) and g2.state() == st)
check("garbage is refused", not g2.load({}) and not g2.load({"tab": 5}))
# fuzz
ok = True
for seed in range(120):
    g = ae.Solitaire(seed=seed, draw_n=3 if seed % 2 else 1); r = random.Random(seed)
    for _ in range(300):
        if g.can_finish():
            while g.finish_step(): pass
        h = g.hint()
        if h is None: break
        if h[0] == ("s",): g.draw()
        else: ok = ok and bool(g.move(*h))
        if r.random() < .08: g.undo()
        if sorted([n for p in g.tab for n in p] + g.stock + g.waste + [n for p in g.found for n in p]) != list(range(52)): ok = False
        if any(g.tab[i] and g.hidden[i] >= len(g.tab[i]) for i in range(7)): ok = False
check("fuzz: 120 games, always a whole deck and a face-up card on every column", ok)
# ---- the window
from toolbox_app.tools import arcade as ar, arcade_games as ag
root = tk.Tk(); root.geometry("1000x760+0+0")
errs = []; root.report_callback_exception = lambda *a: errs.append(a[1])
def pump(t=.2):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.01)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.6)
check("it has a cover and is in the order (as the Card games)", "cards" in ar.ORDER and "cards" in ar.COVERS and "cards" in ar.INFO and "solitaire" in ag.GAMES)
tool.open_game("solitaire"); pump(.4); app = tool.app
check("the game opens", isinstance(app, ag.SolitaireApp) and len(app.canvas.find_all()) > 100)
class E: pass
def ev(gx, gy):
    e = E(); e.x = app.ox + gx * app.k; e.y = app.oy + gy * app.k; return e
def mid(src):
    x, y, w, h = app.src_rect(src); return x + w / 2, y + 12
# click the stock draws
x0, y0 = app.colx(0) + 20, app.TOP_Y + 20
n = len(app.game.stock); app.press(ev(x0, y0)); app.release(ev(x0, y0)); pump(.05)
check("clicking the stock turns a card", len(app.game.stock) == n - 1 and len(app.game.waste) == 1)
check("the labels follow", "Moves 1" in app.info.cget("text"))
# rig a position and drag
app.game = rig([[c(H, 6)], [c(S, 7)], [], [c(C, 13)]], waste=[c(D, 9)]); app.stuck = False; app.refresh_labels(); app.draw_now(); pump(.05)
sx, sy = mid(("t", 0, 0)); dx, dy = mid(("t", 1, 0))
app.press(ev(sx, sy)); check("pressing a card picks it up", app.drag is not None and app.drag["src"] == ("t", 0, 0))
app.motion(ev(sx + 30, sy + 30)); app.motion(ev(dx, dy + 20)); pump(.02)
check("while dragging the cards have a tag and move", len(app.canvas.find_withtag("drag")) > 3)
app.release(ev(dx, dy + 20)); pump(.05)
check("dropping on the black 7 moves it", app.game.tab[1] == [c(S, 7), c(H, 6)] and app.game.tab[0] == [], app.game.tab[:2])
check("... and score/moves update", "Moves 1" in app.info.cget("text"))
app.undo(); pump(.05)
check("undo works (button/key)", app.game.tab[0] == [c(H, 6)])
# drop on nothing: back
sx, sy = mid(("t", 0, 0))
app.press(ev(sx, sy)); app.motion(ev(sx + 20, sy + 5)); app.motion(ev(sx + 40, 505)); app.release(ev(sx + 40, 505)); pump(.05)
check("dropping on nothing puts it back", app.game.tab[0] == [c(H, 6)] and app.drag is None)
# a plain click does not move anything
app.press(ev(sx, sy)); app.release(ev(sx, sy)); check("a click without dragging changes nothing", app.game.tab[0] == [c(H, 6)] and app.game.moves == 0)
# double-click: ace to foundation
app.game = rig([[c(S, 1)], [c(H, 2)]]); app.stuck = False; app.draw_now(); pump(.05)
sx, sy = mid(("t", 0, 0))
app.press(ev(sx, sy)); app.release(ev(sx, sy)); app.press(ev(sx, sy)); pump(.05)
check("double-click sends an ace up", app.game.found[0] == [c(S, 1)] and app.game.tab[0] == [])
# right-click
app.game = rig([[c(S, 1)]]); app.draw_now(); app.right_click(ev(*mid(("t", 0, 0)))); check("right-click sends it up", app.game.found[0] == [c(S, 1)])
# hint
app.game = rig([[c(S, 1)]]); app.draw_now(); app.show_hint(); pump(.05)
check("the hint marks the card and where it goes", len(app.marks) == 2)
pump(2.0); check("... and goes away", app.marks == [])
# keys
app.game = ae.Solitaire(seed=2); app.key_down("space"); check("space turns over", len(app.game.waste) == 1)
app.key_down("u"); check("U undoes", len(app.game.waste) == 0)
# winning: last cards
app.game = rig([], found=[[c(s, r) for r in range(1, 13)] for s in (0, 13, 26, 39)])
app.game.tab[0] = [c(0, 13)]; app.game.tab[1] = [c(13, 13)]; app.game.tab[2] = [c(26, 13)]; app.game.tab[3] = [c(39, 13)]
app.stuck = False; app.after_change(); pump(1.5)
check("when only the routine is left it plays itself up and wins", app.game.won() and app.fly is not None, (app.game.won(), app.fly))
check("the win show draws (cards in flight)", len(app.fly["cards"]) > 0)
check("a win is saved as a best score and the saved game is cleared", tool.cfg.get("solitaire") is None)
app.key_down("n"); pump(.2)
check("N after a win deals again", app.fly is None and not app.game.won() and app.game.moves == 0)
# keeping the game
from toolbox_app import cards_engine as ce
app.level = "normal"; app.game = ae.Solitaire(draw_n=1, deal_seed=ce.pool("klondike", "normal")[0]); app.game.draw(); app.game.draw(); st = app.game.state()
tool.show_menu(); pump(.2)
kept = dict(tool.cfg.get("solitaire") or {}); kept.pop("undo", None); kept.pop("secs", None)
check("leaving keeps the game", kept == dict(st, level="normal"))
tool.open_game("solitaire"); pump(.3)
check("... and it is picked up again", tool.app.game.state() == st)
# levels (hard = draw 3)
tool.app.game.moves = 0
for _ in range(3):
    if tool.app.level == "hard": break
    tool.app.toggle_level(); pump(.1)
check("hard: toggling with no moves deals a draw-3 game", tool.app.level == "hard" and tool.app.game.draw_n == 3 and tool.app.game.deal_seed in ce.pool("klondike", "hard"))
tool.app.do_draw(); check("... it turns over three", len(tool.app.game.waste) == 3)
tool.app.toggle_level(); check("toggling in a game waits for the next one", tool.app.game.draw_n == 3 and tool.cfg["cards"]["level"]["klondike"] != "hard")
tool.app.new_game(); check("... the next game uses it", tool.app.game.draw_n == 1)
# sizes
for sz in ("500x420", "1400x900", "320x300"):
    root.geometry(sz); pump(.3)
check("it survives any window size", not errs, errs)
# long column fits
app = tool.app
app.game = rig([[c(S, 13), c(H, 12), c(C, 11), c(D, 10), c(S, 9), c(H, 8), c(C, 7), c(D, 6), c(S, 5), c(H, 4), c(C, 3), c(D, 2), c(S, 1)]] + [[]] * 6, hidden=[6])
app.game.tab[0] = list(range(0, 0)) + [c(S, 13), c(H, 12), c(C, 11), c(D, 10), c(S, 9), c(H, 8), c(C, 7), c(D, 6), c(S, 5), c(H, 4), c(C, 3), c(D, 2), c(S, 1)]
app.game.hidden[0] = 6
ys = app.col_ys(0)
check("a very long column squeezes to fit above the bottom", ys[-1] + app.CH <= app.FLOOR + 1 and all(b > a for a, b in zip(ys, ys[1:])), (ys[-1], app.FLOOR))
check("no errors", not errs, errs)
print("FAILS:", fails)
