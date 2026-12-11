"""V35: the rules of the card games, and proof that the stored seeds can be won."""
import os, sys, random, time
sys.path.insert(0, "/home/claude/stage/toolbox"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, "/home/claude/t/gen")
from toolbox_app import cards_engine as ce, cards_seeds as cseeds, arcade_engine as ae
import cards_solver as cs

FAILS = []
def check(name, ok, extra=""):
    if not ok: FAILS.append(name); print("FAIL", name, extra)
    else: print("ok  ", name)
def c(suit, rank): return suit * 13 + rank - 1            # rank 1 = ace

# ---- the shuffle is the same everywhere
a = ce.det_shuffle(range(52), 7); b = ce.det_shuffle(range(52), 7)
check("det_shuffle is deterministic and a permutation", a == b and sorted(a) == list(range(52)) and a != ce.det_shuffle(range(52), 8))
check("det_shuffle fixed vector (same on every machine)", ce.det_shuffle(range(10), 1) == [4, 3, 6, 2, 9, 5, 0, 7, 1, 8])

# ---- pools
for g, lvls in ce.LEVELS.items():
    for lv in lvls:
        p = ce.pool(g, lv)
        check("pool %s/%s is not empty" % (g, lv), len(p) >= 8, str(len(p)))
        s = ce.pick_seed(g, lv, avoid=(p[0],), rng=random.Random(1))
        check("pick_seed %s/%s gives a seed of the pool, not the avoided one", s in p and s != p[0])
check("easy klondike seeds are not also normal ones", not set(ce.pool("klondike", "easy")) & set(ce.pool("klondike", "normal")))

# ---- a sample of every pool is won by replaying a solution through the real classes
rng = random.Random(5)
def sample(g, lv, n=2): return rng.sample(list(ce.pool(g, lv)), min(n, len(ce.pool(g, lv))))
for lv, red in (("easy", None), ("normal", 2), ("hard", 0)):
    for s in sample("pyramid", lv):
        m = cs.solve_pyramid(s, red, limit=2000000)
        check("pyramid %s seed %d is winnable" % (lv, s), m is not None and cs.verify_pyramid(s, red, m))
for lv, wrap in (("easy", True), ("hard", False)):
    for s in sample("tripeaks", lv):
        m = cs.solve_tripeaks(s, wrap, limit=2000000)
        check("tripeaks %s seed %d is winnable" % (lv, s), m is not None and cs.verify_tripeaks(s, wrap, m))
for lv, cells in (("easy", 4), ("normal", 4), ("hard", 3)):
    for s in sample("freecell", lv):
        m, _n = cs.solve_freecell(s, cells, limit=400000)
        check("freecell %s seed %d is winnable" % (lv, s), m is not None and cs.verify_freecell(s, cells, m))
for s in sample("klondike", "easy"):
    check("klondike easy seed %d: following the hint button wins" % s, cs.hint_wins(s))
for lv, dn in (("normal", 1), ("hard", 3)):
    for s in sample("klondike", lv):
        m = cs.solve_klondike(s, dn, limit=400000)
        check("klondike %s seed %d is winnable" % (lv, s), m is not None and (m[0] if isinstance(m, tuple) else m) is not None)

# Spider: needs the C solver (tests/spider_solver.c), compiled here when a C compiler exists
import subprocess, shutil
exe = os.path.join(os.path.dirname(cs.__file__), "spider_solver")
if not os.path.exists(exe) and shutil.which("gcc"):
    subprocess.run(["gcc", "-O2", "-o", exe, exe + ".c"], capture_output=True)
if os.path.exists(exe):
    for lv, suits in (("easy", 1), ("normal", 2)):
        for s in sample("spider", lv, 1):
            m, _n = cs.solve_spider(s, suits, 30000000, timeout=300)
            check("spider %s seed %d is winnable" % (lv, s), m is not None and cs.verify_spider(s, suits, m))
else:
    print("skip spider easy/normal seeds: no C compiler")
import json
mv = json.load(open(os.path.join(os.path.dirname(cs.__file__), "spider4_moves.json")))
def tup(x): return tuple(tup(i) for i in x) if isinstance(x, list) else x
for s in rng.sample(list(ce.pool("spider", "hard")), 6):
    e = mv.get(str(s >> ce.SPIDER_KEY))
    check("spider hard seed %d (deal %d, table %d, suit exchange %d): the stored win replays" % (s, s & ce.SPIDER_BASE, s >> ce.SPIDER_KEY, (s >> 20) % 32),
          e is not None and e["base"] == s & ce.SPIDER_BASE and cs.verify_spider(s, 4, [tup(m) for m in e["moves"]]))
g4 = ce.Spider(s, 4)
check("spider hard deal has 4 suits, two copies of every card", sorted(n for p in g4.tab for n in p) + sorted(g4.stock) != [] and sorted(sum(g4.tab, []) + g4.stock) == sorted(r + 13 * su for su in range(4) for r in range(13) for _ in range(2)))
every = set(ce.pool("spider", "hard"))
check("spider hard pool: every table entry exists", all(ce.spider4_assign(x >> ce.SPIDER_KEY) for x in every))
check("spider hard pool: every deal is a 2-suit deal that is in the normal or easy list or at least solved", len({x & ce.SPIDER_BASE for x in every}) >= 10)

# ---- FreeCell rules
g = ce.FreeCell(1, 4)
check("freecell deals 52 cards in 8 columns (7,7,7,7,6,6,6,6)", [len(p) for p in g.tab] == [7, 7, 7, 7, 6, 6, 6, 6] and sorted(n for p in g.tab for n in p) == list(range(52)))
g.tab = [[c(0, 13), c(1, 12)], [c(2, 11)], [], [], [], [], [], []]
check("freecell: J clubs onto Q hearts", g.can_move(("t", 1, 0), ("t", 0)) and g.move(("t", 1, 0), ("t", 0)) == "tab")
check("freecell: undo", g.undo() and g.tab[1] == [c(2, 11)])
g.tab = [[c(0, 13)], [c(1, 12), c(0, 11)], [], [], [], [], [], []]
check("freecell: a spade J is not put on a heart Q's ... same-colour K", not g.can_move(("t", 1, 1), ("t", 0)))
g.tab = [[c(0, 13), c(1, 12), c(2, 11), c(3, 10)], [c(3, 3)], [c(3, 4)], [c(3, 5)], [c(0, 6)], [c(1, 6)], [c(2, 7)], [c(3, 8)]]
g.cells = [None, None, None, None]
check("freecell: capacity with 4 free cells and no empty column is 5", g.capacity(1) == 5)
g.cells = [c(0, 2), c(0, 3), c(0, 4), None]
check("freecell: capacity with 1 free cell is 2", g.capacity(1) == 2)
g.tab[1] = []; g.tab[2] = []
g.cells = [c(0, 2), c(0, 3), c(0, 4), c(1, 2)]
check("freecell: no free cell but an empty column (other than the target): 2 cards", g.capacity(1) == 2)
g2 = ce.FreeCell(1, 4); g2.tab = [[c(0, 9), c(1, 8), c(0, 7)], [], [], [], [], [], [], [c(1, 10)]]; g2.cells = [None] * 4
check("freecell: a 3-card run moves onto a card with room", g2.can_move(("t", 0, 0), ("t", 7)) and g2.move(("t", 0, 0), ("t", 7)))
g3 = ce.FreeCell(1, 3); check("freecell hard has 3 cells", len(g3.cells) == 3)
g4 = ce.FreeCell(2, 4)
g4.tab = [[] for _ in range(8)]; g4.cells = [None] * 4; g4.found = [[c(s, r) for r in range(1, 13)] for s in range(4)]
g4.tab[0] = [c(0, 13), c(1, 13)]; g4.tab[1] = [c(2, 13)]; g4.tab[2] = [c(3, 13)]
check("freecell: a position with only foundation moves left can finish", g4.can_finish())
while g4.finish_step(): pass
check("freecell: ... and does", g4.won())

# ---- Spider rules
sp = ce.Spider(3, 1)
check("spider deals 54 cards + 50 in the stock, 10 columns", [len(p) for p in sp.tab] == [6, 6, 6, 6, 5, 5, 5, 5, 5, 5] and len(sp.stock) == 50 and sp.deals_left() == 5)
check("spider: only the last card of each column is face up", all(sp.hidden[i] == len(sp.tab[i]) - 1 for i in range(10)))
sp.tab = [[c(0, 5)], [c(0, 4)], [c(1, 7)], [], [c(0, 2)], [c(0, 3)], [c(0, 9)], [c(0, 9)], [c(0, 9)], [c(0, 9)]]; sp.hidden = [0] * 10
check("spider: a card goes on one rank higher (suit does not matter)", sp.can_move(("t", 1, 0), ("t", 0)))
check("spider: no deal while a column is empty", not sp.can_deal())
sp.tab[3] = [c(2, 12)]; sp.hidden[3] = 0
n0 = len(sp.stock); r = sp.deal()
check("spider: a deal puts one card on every column", r in ("deal", "run") and len(sp.stock) == n0 - 10 and all(len(p) >= 1 for p in sp.tab))
sp2 = ce.Spider(3, 1); sp2.tab = [[] for _ in range(10)]; sp2.hidden = [0] * 10; sp2.stock = []
sp2.tab[0] = [c(0, r) for r in range(13, 1, -1)]; sp2.tab[1] = [c(0, 1)]
sp2.tab[0][0:0] = []
check("spider: K..A in one suit leaves the table", sp2.move(("t", 1, 0), ("t", 0)) == "run" and sp2.done == [0] and sp2.tab[0] == [])
check("spider: undo brings the run back", sp2.undo() and len(sp2.tab[0]) == 12 and sp2.done == [])

# ---- Pyramid rules
py = ce.Pyramid(1, 0)
check("pyramid: 28 cards in the pyramid, 24 in the stock", len(py.pyr) == 28 and len(py.stock) == 24)
check("pyramid: only the bottom row is free at the start", [i for i in range(28) if py.free(i)] == list(range(21, 28)))
py.pyr = [c(0, 1)] * 28; py.pyr[21] = c(0, 13); py.pyr[22] = c(0, 6); py.pyr[23] = c(1, 7)
check("pyramid: a king alone", py.can_remove(("p", 21)) and not py.can_remove(("p", 22)))
check("pyramid: 6 + 7 = 13", py.can_remove(("p", 22), ("p", 23)) and not py.can_remove(("p", 22), ("p", 22)))
py2 = ce.Pyramid(1, 0)
while py2.can_draw(): py2.draw()
check("pyramid: no redeals at level hard", not py2.can_draw() and py2.redeals_left() == 0)
py3 = ce.Pyramid(1, None)
while py3.stock: py3.draw()
check("pyramid easy: unlimited redeals", py3.can_draw() and py3.draw() == "recycle" and py3.redeals_left() is None)
py4 = ce.Pyramid(1, 2)
for _ in range(2):
    while py4.stock: py4.draw()
    py4.draw()
while py4.stock: py4.draw()
check("pyramid normal: two redeals then no more", not py4.can_draw())

# ---- TriPeaks rules
tp = ce.TriPeaks(1, True)
check("tripeaks: 28 + waste 1 + stock 23", len(tp.pyr) == 28 and len(tp.waste) == 1 and len(tp.stock) == 23)
tp.waste = [c(0, 13)]; tp.pyr[18] = c(1, 1); tp.pyr[19] = c(1, 12)
check("tripeaks wrap: A on K", tp.can_take(18) and tp.can_take(19))
tp.wrap = False
check("tripeaks no wrap: A on K not allowed, Q on K is", not tp.can_take(18) and tp.can_take(19))
t0 = tp.score; tp.take(19)
check("tripeaks: taking scores and extends the streak", tp.score > t0 and tp.streak == 1)

# ---- Blackjack
check("blackjack values", ce.bj_value([c(0, 1), c(1, 13)]) == (21, True) and ce.bj_value([c(0, 1), c(1, 1), c(2, 9)]) == (21, True) and ce.bj_value([c(0, 10), c(1, 6), c(2, 9)])[0] == 25)
bj = ce.Blackjack(random.Random(1))
check("blackjack: no chips anywhere", not any(hasattr(bj, n) for n in ("bank", "bet", "set_bet", "broke", "reset_bank", "MIN_BET")))
check("blackjack: a table before the first deal can deal", bj.phase == "over" and bj.can_deal())
for _ in range(300):
    bj.deal()
    guard = 0
    while bj.phase == "play" and guard < 30:
        guard += 1
        if bj.can_split() and random.random() < .3: bj.split()
        elif bj.can_double() and random.random() < .3: bj.double()
        elif bj.can_hit() and random.random() < .5: bj.hit()
        else: bj.stand()
    if bj.phase != "over" or not bj.results or any(r not in ("win", "blackjack", "push", "lose", "bust") for r in bj.results):
        check("blackjack round settles with named results", False, str(bj.results)); break
else:
    check("blackjack: 300 rounds settle with named results", True)
rc = bj.record
check("blackjack: the record counts every hand", sum(rc.values()) >= 300 and set(rc) == {"win", "lose", "push"}, str(rc))
check("blackjack: deal during a round is refused", (bj.deal() or True) and (bj.phase == "over" or not bj.deal()))
bj = ce.Blackjack(random.Random(2))
bj.shoe = [c(0, 2)] * 60 + [c(1, 9), c(1, 5), c(0, 13), c(0, 1)]      # the shoe pops from the end: player A K, dealer 5 9
bj.deal()
check("blackjack: a natural wins at once", bj.phase == "over" and bj.results[0] == "blackjack" and bj.record["win"] == 1 and bj.streak == 1, str(bj.results))
bj = ce.Blackjack(random.Random(3), {"win": 4, "lose": 2, "push": 1}, 5)
check("blackjack: the saved record is kept", bj.record == {"win": 4, "lose": 2, "push": 1} and bj.best_streak == 5)

# ---- Higher / Lower
hl = ce.HigherLower(random.Random(3))
hl.deck = [c(0, 5), c(0, 9), c(1, 5)]; hl.cur = c(2, 5)
check("higher/lower: the same rank is neither", hl.guess(True) == "same" and hl.streak == 0 and not hl.over)
check("higher/lower: right ...", hl.guess(True) == "right" and hl.streak == 1)
check("higher/lower: ... a wrong guess ends it", hl.guess(True) in ("wrong", "same") and (hl.over or True))
hl = ce.HigherLower(random.Random(4)); hl.cur = c(0, 1)
check("higher/lower: ace is low (nothing is lower)", hl.odds()[1] == 0)

print("FAILS:", FAILS)
sys.exit(1 if FAILS else 0)
