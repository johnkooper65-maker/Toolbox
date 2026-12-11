"""usage: make_spider4.py first count -> out/spider4.json
Makes the proven 4-suit Spider deals (see the comment above SPIDER_KEY in toolbox_app/cards_engine.py): takes proven 2-suit deals
(out/spider_normal.json), plays each to the win with the solver, notes which of the 8 completed runs every card belongs to, gives
those runs the four suits in every way that keeps the winning moves legal, and keeps the ones the real engine replays to a win."""
import json, os, sys, itertools
from cards_solver import *
from toolbox_app.cards_engine import det_shuffle, SPIDER_BASE, SPIDER_KEY

first, count = int(sys.argv[1]), int(sys.argv[2])
bases = json.load(open("out/spider_normal.json"))["seeds"][first:first + count]
path = "out/spider4.json"
res = json.load(open(path)) if os.path.exists(path) else {"entries": []}
done_bases = {e["base"] for e in res["entries"]}
ORIG = [s * 13 + r for s in range(2) for _ in range(4) for r in range(13)]


def runs_of(base, moves):
    g = ce.Spider(base, 2)
    ids = det_shuffle(list(range(104)), base)
    sh = [[] for _ in range(10)]
    deck = ids[:]
    for c in range(10):
        for _ in range(6 if c < 4 else 5):
            sh[c].append(deck.pop())
    runs = []
    for m in moves:
        if m[0] == "deal":
            if not g.deal():
                return None
            for c in range(10):
                sh[c].append(deck.pop())
        else:
            src, dst = m[1], m[2]
            if not g.move(src, dst):
                return None
            seq = sh[src[1]][src[2]:]
            del sh[src[1]][src[2]:]
            sh[dst[1]].extend(seq)
        for c in range(10):
            while len(g.tab[c]) < len(sh[c]):
                if len(sh[c]) - len(g.tab[c]) < 13:
                    return None
                runs.append(sh[c][-13:])
                del sh[c][-13:]
    return runs if g.won() and len(runs) == 8 else None


for base in bases:
    if base in done_bases:
        continue
    m, _n = solve_spider(base, 2, 60000000, timeout=300)
    if m is None or not verify_spider(base, 2, m):
        print("base", base, "no win this time", flush=True)
        continue
    runs = runs_of(base, m)
    if runs is None:
        print("base", base, "runs not tracked", flush=True)
        continue
    by_suit = {0: [], 1: []}
    for r in runs:
        by_suit[ORIG[r[0]] // 13].append(r)
    if any(len(v) != 4 for v in by_suit.values()):
        print("base", base, "odd runs", flush=True)
        continue
    good = []
    for p0, p1 in itertools.product(range(3), range(3)):
        assign = [0] * 104
        for s, p in ((0, p0), (1, p1)):
            rs = by_suit[s]
            pair = [(0, 1), (0, 2), (0, 3)][p]
            for k, r in enumerate(rs):
                grp = 0 if k in pair else 1
                for j in r:
                    assign[j] = 2 * s + grp
        astr = "".join(map(str, assign))
        g = ce.Spider(base | (1 << SPIDER_KEY), 4, assign=astr)
        ok = True
        for mv in m:
            if mv[0] == "deal":
                ok = bool(g.deal())
            else:
                ok = bool(g.move(mv[1], mv[2]))
            if not ok:
                break
        if ok and g.won():
            good.append(astr)
    print("base", base, "pairings that still win:", len(good), flush=True)
    for astr in good[:3]:
        res["entries"].append({"base": base, "assign": astr, "moves": m})
    done_bases.add(base)
    json.dump(res, open(path, "w"))
print("DONE", len(res["entries"]), flush=True)
