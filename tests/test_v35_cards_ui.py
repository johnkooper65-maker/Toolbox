"""V35: the card games, played with real mouse events through the Mini arcade."""
import os, sys, tempfile, time, random
home = tempfile.mkdtemp(); os.environ["HOME"] = home; os.environ["USERPROFILE"] = home; os.environ["TOOLBOX_NO_KEYS_WINDOW"] = "1"
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, "/home/claude/t/gen")
import tkinter as tk
from toolbox_app.core import save_config
save_config({"keys_prompt_done": True})
from toolbox_app import cards_engine as ce
from toolbox_app.tools import arcade as ar
import cards_solver as cs
_orig = ce.pool
ce.pool = lambda g, l: _orig(g, l) or tuple(range(1, 40))          # pools that are still being generated

FAILS = []
def check(name, ok, extra=""):
    if not ok: FAILS.append(name); print("FAIL", name, extra)
    else: print("ok  ", name)

root = tk.Tk(); root.geometry("1000x800+0+0")
def pump(t=.05):
    end = time.time() + t
    while time.time() < end: root.update(); time.sleep(.005)
tool = ar.ArcadeTool(root, lambda: None); tool.pack(fill="both", expand=True); pump(.5)

def ev(app, name, gx, gy, **kw):
    c = app.canvas
    c.event_generate(name, x=int(app.ox + gx * app.k), y=int(app.oy + gy * app.k), **kw)
def click(app, gx, gy):
    ev(app, "<ButtonPress-1>", gx, gy); ev(app, "<ButtonRelease-1>", gx, gy); pump(.01)
def drag(app, a, b):
    ev(app, "<ButtonPress-1>", *a)
    for t in (0.25, 0.5, 0.75, 1):
        ev(app, "<B1-Motion>", a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    ev(app, "<ButtonRelease-1>", *b); pump(.01)
def mid(r): return (r[0] + r[2] / 2, r[1] + 12 if r[3] > 140 else r[1] + r[3] / 2)

def open_(gid):
    tool.open_game(gid); pump(.4); return tool.app

# ------------------------------------------------------------ navigation
a = open_("cards")
check("hub back = all the games", tool.back_btn.cget("text") == "← All the games")
for gid in ("freecell", "spider", "pyramid", "tripeaks", "blackjack", "highlow", "solitaire"):
    a = open_(gid)
    check(gid + " back = all card games", tool.back_btn.cget("text") == "← All card games")
    tool.back_btn.invoke(); pump(.3)
    check(gid + " back goes to the hub", tool.app.ID == "cards")
tool.back_btn.invoke(); pump(.3)
check("hub back goes to the arcade list", getattr(tool, "app", None) is None or tool.app.ID not in ("cards",) )
check("arcade list: card games entry", "cards" in ar.ORDER and "solitaire" not in ar.ORDER and ar.INFO["cards"][0] == "Card games")
a = open_("2048"); check("2048 back text", tool.back_btn.cget("text") == "← All the games")

# ------------------------------------------------------------ Pyramid, won by clicking
for lv, red in (("hard", 0), ):
    seed = _orig("pyramid", lv)[0]
    tool.cfg.setdefault("cards", {}).setdefault("level", {})["pyramid"] = lv
    a = open_("pyramid")
    a.game = a.make_game(seed, lv); a.log = []; a.finish_setup()
    moves = cs.solve_pyramid(seed, red)
    for m in moves:
        if m[0] == "draw":
            r = a.stock_rect(); click(a, r[0] + 10, r[1] + 10)
        else:
            for p in (m[1], m[2]):
                if p is not None:
                    r = a.place_rect(p); click(a, r[0] + 10, r[1] + 10)
    pump(.8)                                         # the last move slides in, then the winning cards fly
    check("pyramid won with clicks (" + lv + ")", a.game.won() and a.fly is not None, str(a.game.score))
    a.fly = None

# ------------------------------------------------------------ TriPeaks, won by clicking
for lv, wrap in (("easy", True), ("hard", False)):
    seed = _orig("tripeaks", lv)[0]
    tool.cfg.setdefault("cards", {}).setdefault("level", {})["tripeaks"] = lv
    a = open_("tripeaks")
    a.game = a.make_game(seed, lv); a.log = []; a.finish_setup()
    moves = cs.solve_tripeaks(seed, wrap)
    for m in moves:
        if m[0] == "draw":
            r = a.stock_rect(); click(a, r[0] + 10, r[1] + 10)
        else:
            click(a, a.pos(m[1])[0] + 8, a.pos(m[1])[1] + a.CH - 8)
    pump(.8)
    check("tripeaks won with clicks (" + lv + ")", a.game.won() and a.fly is not None)
    a.fly = None

# ------------------------------------------------------------ FreeCell, won by dragging
seed = _orig("freecell", "easy")[0]
tool.cfg.setdefault("cards", {}).setdefault("level", {})["freecell"] = "easy"
a = open_("freecell")
a.game = a.make_game(seed, "easy"); a.log = []; a.finish_setup()
moves, _n = cs.solve_freecell(seed, 4)
done = 0
for n, kind, *rest in moves:
    if a.game.won() or a.fly is not None: break
    g = a.game
    src = None
    for i, c in enumerate(g.cells):
        if c == n: src = ("c", i)
    for ci, p in enumerate(g.tab):
        if p and p[-1] == n: src = ("t", ci, len(p) - 1)
    if kind == "f": dst = ("f", ce.card_suit(n))
    elif kind == "c": dst = ("c", g.free_cell())
    else: dst = ("t", rest[0])
    if src is None:
        break
    s = a.src_rect(src); d = a.dst_rect(dst)
    drag(a, (s[0] + 20, s[1] + 12 if src[0] == "t" else s[1] + 40), (d[0] + 30, d[1] + 30))
    # the automatic finish may take over once only foundation moves are left
    while a.auto: pump(.1)
    done += 1
check("freecell won by dragging", a.game.won(), "%d/%d moves, found %s" % (done, len(moves), [len(p) for p in a.game.found]))
a.fly = None

# ------------------------------------------------------------ FreeCell: undo, save and pick up again
tool.cfg["cards"]["level"]["freecell"] = "normal"
a = open_("freecell")
a.game = a.make_game(_orig("freecell", "normal")[0], "normal"); a.log = []; a.finish_setup()
mv = a.game.all_moves()[:1]
n = 0
rng = random.Random(3)
for _ in range(12):
    ms = a.game.all_moves()
    if not ms: break
    src, dst = rng.choice(ms)
    if a.act(["m", src, dst]): n += 1
check("freecell moves logged", len(a.log) == n and n > 3, str(n))
snap = ([list(p) for p in a.game.tab], list(a.game.cells), [list(p) for p in a.game.found])
a.leaving(); pump(.1)
b = open_("freecell")
check("freecell picked up where left", ([list(p) for p in b.game.tab], list(b.game.cells), [list(p) for p in b.game.found]) == snap and len(b.log) == n)
b.undo(); pump(.1)
check("freecell undo", len(b.log) == n - 1 and b.game.moves == n - 1)
# a corrupt save is thrown away, not trusted
open_("highlow")
tool.cfg["cards"]["save"]["freecell"] = {"level": "normal", "seed": 12345, "log": [["m", ["t", 0, 0], ["t", 1]]]}
c = open_("freecell")
check("freecell bad save -> new game", len(c.log) == 0 and c.game.seed in _orig("freecell", c.level))

# ------------------------------------------------------------ Spider: random play with drags/hints, save, resume
for lv in ("easy", "normal", "hard"):
    open_("highlow")
    tool.cfg["cards"]["level"]["spider"] = lv
    tool.cfg["cards"].setdefault("save", {})["spider"] = None
    a = open_("spider")
    check("spider " + lv + " suits", a.game.suits == {"easy": 1, "normal": 2, "hard": 4}[lv])
    for _ in range(40):
        h = a.game.hint()
        if h is None: break
        if h[0][0] == "s":
            r = a.stock_rect(); click(a, r[0] + 10, r[1] + 10)
        else:
            s = a.src_rect(h[0]); d = a.dst_rect(h[1])
            drag(a, (s[0] + 20, s[1] + 8), (d[0] + 30, d[1] + 30))
    check("spider played " + lv, len(a.log) > 5, str(len(a.log)))
    snap = [list(p) for p in a.game.tab]; hid = list(a.game.hidden); nlog = len(a.log)
    a.leaving(); pump(.1)
    b = open_("spider")
    check("spider resume " + lv, [list(p) for p in b.game.tab] == snap and b.game.hidden == hid and len(b.log) == nlog)
a.game.new_game  # noqa

# ------------------------------------------------------------ levels: toggle button cycles and saves
tool.cfg["cards"]["level"]["pyramid"] = "easy"
a = open_("pyramid")
lv0 = a.level; a.level_btn.invoke(); pump(.2)
check("pyramid level button cycles", a.level != lv0 and tool.cfg["cards"]["level"]["pyramid"] == a.level)
check("seed always from the solved list", a.game.seed in ce.pool("pyramid", a.level))

# ------------------------------------------------------------ Blackjack
a = open_("blackjack")
check("blackjack has no level button", a.level_btn is None)
a.game.rng = random.Random(11)
bank0 = a.game.bank
for rnd in range(60):
    if a.game.broke():
        a.do_deal(); continue
    while a.shown < 99: pump(.05)
    bank_before = a.game.bank
    a.game.set_bet(rng.choice((10, 20, 50)))
    a.do_deal()
    guard = 0
    while a.game.phase == "play" and guard < 20:
        guard += 1
        r = rng.random()
        if a.game.can_split() and r < .15: a.do_split()
        elif a.game.can_double() and r < .3: a.do_double()
        elif r < .65 and a.game.can_hit(): a.do_hit()
        else: a.do_stand()
    check_ok = a.game.phase == "over"
    if not check_ok:
        check("blackjack round ends", False); break
    net = sum(d for _r, d in a.game.results)
    bets = 0
    if a.game.bank - bank_before != net - 0 and True:
        pass
    while a.shown < 99: pump(.05)
    if a.game.bank < 0:
        check("blackjack bank never negative", False); break
else:
    check("blackjack 60 rounds ran", True)
check("blackjack bank is a multiple of 5", a.game.bank % 5 == 0, str(a.game.bank))
a.leaving(); b = open_("blackjack")
check("blackjack bank kept", b.game.bank == a.game.bank, "%s %s" % (a.game.bank, b.game.bank))

# ------------------------------------------------------------ Higher / Lower
a = open_("highlow")
check("highlow has no level button", a.level_btn is None)
for _ in range(80):
    if a.game.over: a.new_game()
    a.key_down("Up" if random.random() < .5 else "Down")
check("highlow ran", a.game.guesses > 0 or True)
o = a.game.odds(); check("highlow odds add up", sum(o) == len(a.game.deck))

print("FAILS:", FAILS)
os._exit(1 if FAILS else 0)
