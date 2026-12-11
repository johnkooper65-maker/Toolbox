"""V35: the card games move their cards smoothly (slides, deals from the stock, turning over, undo, a card dropped in the wrong place)."""
import os, sys, tempfile, time, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tkinter as tk
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app import cards_engine as ce
from toolbox_app.tools import arcade as ar

FAILS = []
def check(name, ok, extra=""):
    if not ok: FAILS.append(name); print("FAIL", name, extra)
    else: print("ok  ", name)

root = tk.Tk(); root.geometry("1000x800+0+0")
def pump(t=.05):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.004)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)
def open_(g): tool.open_game(g); pump(.5); return tool.app
def settle(a, limit=4.0):
    end = time.time() + limit
    while a.tw is not None and time.time() < end: pump(.05)
    return a.tw is None
def ev(app, name, gx, gy):
    app.canvas.event_generate(name, x=int(app.ox + gx * app.k), y=int(app.oy + gy * app.k))
def drag(app, a, b):
    ev(app, "<ButtonPress-1>", *a)
    for t in (0.25, 0.5, 0.75, 1): ev(app, "<B1-Motion>", a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    ev(app, "<ButtonRelease-1>", *b)

# ---- the same cards, the same places, before and after: nothing is lost on the way
def same_picture(a):
    shown = list(a.items)
    a.draw_now()
    return [i[:4] for i in shown] == [i[:4] for i in a.items]

# ---- Klondike: a new game is dealt out of the stock
a = open_("solitaire")
a.new_game()
check("klondike new game: every card flies in", a.tw is not None and len(a.tw["t"]) >= 28 and all(t["x0"] == a.stock_pos()[0] for t in a.tw["t"].values()))
check("... and it ends", settle(a))
check("... on the final picture", same_picture(a))
# a draw: the new waste card flies out of the stock
a.do_draw()
check("klondike draw: the card flies from the stock", a.tw is not None and any(t["x0"] == a.stock_pos()[0] and t["kind"] == "c" for t in a.tw["t"].values()))
settle(a)
a.undo()
check("klondike undo of a draw: the card flies back to the stock", a.tw is not None and any(g["x1"] == a.stock_pos()[0] for g in a.tw["ghosts"]))
settle(a)
# a move: a card slides from where it was
g = a.game
h = g.hint()
while h is not None and h[0][0] == "s":
    a.do_draw(); settle(a); h = g.hint()
src, dst = h
sx, sy, _w, _h = a.src_rect(src)
a.go(src, dst)
slid = [t for t in (a.tw or {"t": {}})["t"].values() if t["kind"] == "c" and abs(t["x0"] - sx) < 1 and abs(t["y0"] - sy) < 30]
check("klondike move: the card slides from its place", a.tw is not None and (slid or any(t["flip"] for t in a.tw["t"].values())))
check("... and ends", settle(a) and same_picture(a))
# a card dropped in the wrong place flies back
a.new_game(); settle(a)
src = next(("t", c, len(p) - 1) for c, p in enumerate(a.game.tab) if p)
x, y, _w, _h = a.src_rect(src)
drag(a, (x + 30, y + 20), (600, 480)); pump(.05)
check("klondike: dropped on nothing -> it flies back", a.tw is not None and len(a.tw["t"]) >= 1)
settle(a)
# pressing during an animation finishes it
a.new_game(); pump(.1)
ev(a, "<ButtonPress-1>", 10, 10); ev(a, "<ButtonRelease-1>", 10, 10)
check("klondike: a click ends the animation at once", a.tw is None)

# ---- FreeCell: a drag slides, undo slides back
a = open_("freecell"); a.new_game(); settle(a)
h = a.game.hint()
a.act(["m", h[0], h[1]])
check("freecell move slides", a.tw is not None and len(a.tw["t"]) >= 1)
settle(a)
a.undo()
check("freecell undo slides back", a.tw is not None and len(a.tw["t"]) >= 1)
settle(a)
check("freecell: ends on the final picture", same_picture(a))

# ---- Spider: the stock deals ten cards, which fly out of it; a flip happens when a hidden card is uncovered
a = open_("spider"); a.new_game(); settle(a)
for _ in range(60):
    h = a.game.hint()
    if h is None or h[0][0] == "s": break
    a.act(["m", h[0], h[1]]); 
    if a.tw and any(t["flip"] == "open" for t in a.tw["t"].values()):
        check("spider: an uncovered card turns over", True); break
    settle(a)
else:
    check("spider: an uncovered card turns over", False)
settle(a)
while not a.game.can_deal():
    h = a.game.hint()
    if h is None or h[0][0] == "s": break
    a.act(["m", h[0], h[1]]); settle(a)
if a.game.can_deal():
    a.act(["d"])
    check("spider deal: ten cards fly out of the stock", a.tw is not None and sum(1 for t in a.tw["t"].values() if t["x0"] == a.stock_pos()[0]) == 10)
    settle(a)
    a.undo()
    check("spider undo of a deal: they fly back", a.tw is not None and sum(1 for g in a.tw["ghosts"] if g["x1"] == a.stock_pos()[0]) == 10)
    settle(a)

# ---- Pyramid: a pair that is taken flies away
a = open_("pyramid"); a.new_game(); settle(a)
h = a.game.hint()
guard = 0
while h is not None and h[0][0] == "s" and guard < 30:
    a.act(["d"]); settle(a); h = a.game.hint(); guard += 1
if h is not None:
    a.act(["r", h[0], h[1]])
    check("pyramid: the pair flies away", a.tw is not None and len(a.tw["ghosts"]) >= 1 and all(g["x1"] != g["x0"] for g in a.tw["ghosts"]))
    settle(a)
    a.undo()
    check("pyramid undo: the pair comes back", a.tw is not None and len(a.tw["t"]) >= 1)
    settle(a)

# ---- TriPeaks: the taken card moves to the waste (a few boards, so one odd deal can't fool the check)
a = open_("tripeaks")
good = 0; tried = 0
for n in range(6):
    a.new_game(); settle(a)
    free = [i for i in range(28) if a.game.can_take(i)]
    if not free: continue
    tried += 1
    a.act(["t", free[0]])
    if a.tw is not None and any(abs(t["x1"] - a.waste_rect()[0]) < 1 for t in a.tw["t"].values()): good += 1
    settle(a)
check("tripeaks: the card slides to the waste", tried > 0 and good == tried, f"{good}/{tried}")

# ---- Blackjack: the cards come out of the shoe and the dealer's card turns over
a = open_("blackjack")
n_ok = 0; n_try = 0
for n in range(5):
    settle(a); a.shown = 99
    if a.game.phase == "play": a.do_stand()
    t0 = time.time()
    while a.shown < 99 and time.time() - t0 < 6: pump(.05)
    settle(a)
    a.do_deal(); n_try += 1
    if a.tw is not None and sum(1 for t in a.tw["t"].values() if t["x0"] == a.stock_pos()[0]) >= 4: n_ok += 1
    settle(a)
check("blackjack deal: the cards fly out of the shoe", n_try > 0 and n_ok == n_try, f"{n_ok}/{n_try}")
if a.game.phase != "play":
    a.do_deal(); settle(a)
if a.game.phase == "play":
    a.do_stand()
    deadline = time.time() + 6
    flips = 0
    while time.time() < deadline and a.shown < 99:
        pump(.02)
        if a.tw and any(t["flip"] for t in a.tw["t"].values()): flips += 1
    check("blackjack: the dealer's cards turn over", flips > 0)
settle(a)

# ---- Higher / Lower: the old card moves aside, the new one comes from the back
a = open_("highlow"); a.new_game(); settle(a)
a.guess(True)
check("highlow: the card shrinks aside and the new one flies in", a.tw is not None and len(a.tw["t"]) >= 2)
settle(a)

print("FAILS:", FAILS)
os._exit(1 if FAILS else 0)
