"""Solvers for the deals of the card games (a development tool: it is not part of the program).
Each solve_* function plays a deal to the end and returns the list of moves, or None when it did not find a win within the node limit.
verify_* replays those moves through the real rules in toolbox_app/cards_engine.py (and arcade_engine.Solitaire), so a deal only counts as
winnable when the game's own rules accept every move and end with a win."""
import heapq
import os
import sys
import threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))      # the toolbox folder (this file lives in tests/)
sys.path.insert(0, "/home/claude/stage/toolbox")
sys.setrecursionlimit(1000000)
from toolbox_app import arcade_engine as ae
from toolbox_app import cards_engine as ce
from toolbox_app.arcade_engine import card_rank, card_suit, card_red


# ============================================================================================ Pyramid
CM = []
for _i in range(28):
    _m = 0
    for _k in ce.Pyramid.children(_i):
        _m |= 1 << _k
    CM.append(_m)


def solve_pyramid(seed, redeals, limit=400000):
    g = ce.Pyramid(seed, redeals)
    val = [card_rank(n) + 1 for n in g.pyr]
    seen = set()
    nodes = [0]

    def free_list(mask):
        return [i for i in range(28) if not (mask >> i) & 1 and (mask & CM[i]) == CM[i]]

    def rec(mask, stock, waste, passes):
        if mask == (1 << 28) - 1:
            return []
        key = (mask, stock, waste, passes if redeals is not None else 0)
        if key in seen:
            return None
        seen.add(key)
        nodes[0] += 1
        if nodes[0] > limit:
            raise TimeoutError
        fl = free_list(mask)
        wt = waste[-1] if waste else None
        wv = (card_rank(wt) + 1) if wt is not None else None
        # kings alone
        for i in fl:
            if val[i] == 13:
                r = rec(mask | 1 << i, stock, waste, passes)
                if r is not None:
                    return [("rm", ("p", i), None)] + r
        if wv == 13:
            r = rec(mask, stock, waste[:-1], passes)
            if r is not None:
                return [("rm", ("w",), None)] + r
        # pairs in the pyramid
        for a in range(len(fl)):
            for b in range(a + 1, len(fl)):
                if val[fl[a]] + val[fl[b]] == 13:
                    r = rec(mask | 1 << fl[a] | 1 << fl[b], stock, waste, passes)
                    if r is not None:
                        return [("rm", ("p", fl[a]), ("p", fl[b]))] + r
        # waste with the pyramid
        if wv is not None:
            for i in fl:
                if val[i] + wv == 13:
                    r = rec(mask | 1 << i, stock, waste[:-1], passes)
                    if r is not None:
                        return [("rm", ("p", i), ("w",))] + r
        # the card under the top one of the waste (V35.1: both can be played)
        if len(waste) >= 2:
            w2 = card_rank(waste[-2]) + 1
            if w2 == 13:
                r = rec(mask, stock, waste[:-2] + waste[-1:], passes)
                if r is not None:
                    return [("rm", ("w2",), None)] + r
            if wv is not None and w2 + wv == 13:
                r = rec(mask, stock, waste[:-2], passes)
                if r is not None:
                    return [("rm", ("w",), ("w2",))] + r
            for i in fl:
                if val[i] + w2 == 13:
                    r = rec(mask | 1 << i, stock, waste[:-2] + waste[-1:], passes)
                    if r is not None:
                        return [("rm", ("p", i), ("w2",))] + r
        # draw
        if stock:
            r = rec(mask, stock[:-1], waste + (stock[-1],), passes)
            if r is not None:
                return [("draw",)] + r
        elif waste and (redeals is None or passes < redeals):
            r = rec(mask, tuple(waste[::-1]), (), passes + 1)
            if r is not None:
                return [("draw",)] + r
        return None

    try:
        return rec(0, tuple(g.stock), (), 0)
    except TimeoutError:
        return None


def verify_pyramid(seed, redeals, moves):
    g = ce.Pyramid(seed, redeals)
    for m in moves:
        if m[0] == "draw":
            if not g.draw():
                return False
        elif not g.remove(m[1], m[2]):
            return False
    return g.won()


# ============================================================================================ TriPeaks
def solve_tripeaks(seed, wrap, limit=400000):
    g = ce.TriPeaks(seed, wrap)
    rk = [card_rank(n) for n in g.pyr]
    cm = []
    for i in range(28):
        m = 0
        for k in ce.TRI_COVER[i]:
            m |= 1 << k
        cm.append(m)
    seen = set()
    nodes = [0]

    def near(a, b):
        d = abs(a - b)
        return d == 1 or (wrap and d == 12)

    def rec(mask, stock, top):
        if mask == (1 << 28) - 1:
            return []
        key = (mask, len(stock), top)
        if key in seen:
            return None
        seen.add(key)
        nodes[0] += 1
        if nodes[0] > limit:
            raise TimeoutError
        takes = [i for i in range(28) if not (mask >> i) & 1 and (mask & cm[i]) == cm[i] and near(rk[i], top)]
        for i in takes:
            r = rec(mask | 1 << i, stock, rk[i])
            if r is not None:
                return [("take", i)] + r
        if stock:
            r = rec(mask, stock[:-1], card_rank(stock[-1]))
            if r is not None:
                return [("draw",)] + r
        return None

    try:
        return rec(0, tuple(g.stock), card_rank(g.waste[-1]))
    except TimeoutError:
        return None


def verify_tripeaks(seed, wrap, moves):
    g = ce.TriPeaks(seed, wrap)
    for m in moves:
        if m[0] == "draw":
            if not g.draw():
                return False
        elif not g.take(m[1]):
            return False
    return g.won()


# ============================================================================================ FreeCell
def solve_freecell(seed, cells, limit=60000, weight=2.0):
    g = ce.FreeCell(seed, cells)
    tab0 = tuple(tuple(p) for p in g.tab)
    R = [n % 13 for n in range(52)]
    S = [n // 13 for n in range(52)]
    RED = [(n // 13) in (1, 3) for n in range(52)]

    def settle(tab, cl, found):
        """Safe cards go up at once. -> (tab, cl, found, [moves])"""
        out = []
        moved = True
        while moved:
            moved = False
            for n in cl:
                r = R[n]
                if found[S[n]] == r and (r <= 1 or all(found[s] >= r for s in ((0, 2) if RED[n] else (1, 3)))):
                    cl = tuple(x for x in cl if x != n)
                    f = list(found); f[S[n]] += 1; found = tuple(f)
                    out.append((n, "f"))
                    moved = True
                    break
            if moved:
                continue
            for ci, p in enumerate(tab):
                if not p:
                    continue
                n = p[-1]
                r = R[n]
                if found[S[n]] == r and (r <= 1 or all(found[s] >= r for s in ((0, 2) if RED[n] else (1, 3)))):
                    t = list(tab); t[ci] = p[:-1]; tab = tuple(t)
                    f = list(found); f[S[n]] += 1; found = tuple(f)
                    out.append((n, "f"))
                    moved = True
                    break
        return tab, cl, found, out

    def h(tab, cl, found):
        v = (52 - sum(found)) + len(cl)
        for p in tab:
            mn = 99
            for n in p:
                if R[n] > mn:
                    v += 2
                else:
                    mn = R[n]
        # the next cards for each foundation, how deeply they are buried
        for s in range(4):
            need = found[s]
            if need >= 13:
                continue
            nn = s * 13 + need
            for p in tab:
                if nn in p:
                    v += len(p) - 1 - p.index(nn)
        return v

    start = settle(tab0, (), (0, 0, 0, 0))
    tab, cl, found, pre = start
    heap = []
    cnt = 0
    seen = set()
    parent = {}
    key0 = (tuple(sorted(tab)), cl, found)
    heapq.heappush(heap, (h(tab, cl, found) * weight, 0, cnt, tab, cl, found, None))
    parents = {}
    nodes = 0
    while heap:
        _, depth, _, tab, cl, found, par = heapq.heappop(heap)
        key = (tuple(sorted(tab)), tuple(sorted(cl)), found)
        if key in seen:
            continue
        seen.add(key)
        nodes += 1
        if sum(found) == 52:
            # rebuild the move list
            moves = []
            node = par
            # par is a linked tuple (prev, moves)
            cur = ("x", par)
            seq = []
            p = par
            while p is not None:
                seq.append(p[1])
                p = p[0]
            moves = list(pre)
            for ms in reversed(seq):
                moves.extend(ms)
            return moves, nodes
        if nodes > limit:
            return None, nodes
        free = cells - len(cl)
        empty_done = False
        # sources: column tops and cells
        srcs = []
        for ci, p in enumerate(tab):
            if p:
                srcs.append((p[-1], ci))
        for n in cl:
            srcs.append((n, -1))
        for n, ci in srcs:
            # to a column
            for dj, q in enumerate(tab):
                if dj == ci:
                    continue
                if q:
                    top = q[-1]
                    if not (RED[top] != RED[n] and R[top] == R[n] + 1):
                        continue
                else:
                    if ci >= 0 and len(tab[ci]) == 1:
                        continue                                # a lone card to an empty column: nothing changes
                    if empty_done:
                        continue
                    empty_done = True
                t = list(tab)
                if ci >= 0:
                    t[ci] = tab[ci][:-1]
                t[dj] = q + (n,)
                ncl = cl if ci >= 0 else tuple(x for x in cl if x != n)
                nt, ncl2, nf, auto = settle(tuple(t), ncl, found)
                mv = [(n, "t", dj)] + auto
                heapq.heappush(heap, (h(nt, ncl2, nf) * weight + depth + 1, depth + 1, cnt := cnt + 1, nt, ncl2, nf, (par, mv)))
            # to a cell
            if ci >= 0 and free > 0:
                t = list(tab); t[ci] = tab[ci][:-1]
                nt, ncl2, nf, auto = settle(tuple(t), cl + (n,), found)
                mv = [(n, "c")] + auto
                heapq.heappush(heap, (h(nt, ncl2, nf) * weight + depth + 1, depth + 1, cnt := cnt + 1, nt, ncl2, nf, (par, mv)))
            # to the foundation (not safe ones)
            if found[S[n]] == R[n]:
                if ci >= 0:
                    t = list(tab); t[ci] = tab[ci][:-1]; ncl = cl
                else:
                    t = list(tab); ncl = tuple(x for x in cl if x != n)
                f = list(found); f[S[n]] += 1
                nt, ncl2, nf, auto = settle(tuple(t), ncl, tuple(f))
                mv = [(n, "f")] + auto
                heapq.heappush(heap, (h(nt, ncl2, nf) * weight + depth + 1, depth + 1, cnt := cnt + 1, nt, ncl2, nf, (par, mv)))
    return None, nodes


def verify_freecell(seed, cells, moves):
    g = ce.FreeCell(seed, cells)
    for n, kind, *rest in moves:
        src = None
        for i, c in enumerate(g.cells):
            if c == n:
                src = ("c", i)
        for ci, p in enumerate(g.tab):
            if p and p[-1] == n:
                src = ("t", ci, len(p) - 1)
        if src is None:
            return False
        if kind == "f":
            dst = ("f", card_suit(n))
        elif kind == "c":
            dst = ("c", g.free_cell())
        else:
            dst = ("t", rest[0])
        if dst[0] == "c" and dst[1] is None:
            return False
        if not g.move(src, dst):
            return False
    return g.won()


# ============================================================================================ Klondike
def solve_klondike(seed, draw_n, limit=120000):
    g = ae.Solitaire(draw_n=draw_n, deal_seed=seed)
    R = [n % 13 for n in range(52)]
    S = [n // 13 for n in range(52)]
    RED = [(n // 13) in (1, 3) for n in range(52)]
    seen = set()
    nodes = [0]

    def safe(n, found):
        r = R[n]
        return r <= 1 or all(found[s] >= r for s in ((0, 2) if RED[n] else (1, 3)))

    def rec(tab, hid, stock, waste, found):
        if sum(found) == 52:
            return []
        key = (tab, hid, stock, waste, found)
        if key in seen:
            return None
        seen.add(key)
        nodes[0] += 1
        if nodes[0] > limit:
            raise TimeoutError
        pre = []
        # safe cards up, at once
        changed = True
        tab_l = list(tab); hid_l = list(hid); waste_l = waste; found_l = list(found)
        while changed:
            changed = False
            if waste_l and found_l[S[waste_l[-1]]] == R[waste_l[-1]] and safe(waste_l[-1], found_l):
                n = waste_l[-1]
                pre.append(("move", ("w",), ("f", S[n])))
                waste_l = waste_l[:-1]
                found_l[S[n]] += 1
                changed = True
                continue
            for c in range(7):
                p = tab_l[c]
                if p and found_l[S[p[-1]]] == R[p[-1]] and safe(p[-1], found_l) and len(p) > hid_l[c]:
                    n = p[-1]
                    pre.append(("move", ("t", c, len(p) - 1), ("f", S[n])))
                    tab_l[c] = p[:-1]
                    found_l[S[n]] += 1
                    if tab_l[c] and hid_l[c] >= len(tab_l[c]):
                        hid_l[c] = len(tab_l[c]) - 1
                    changed = True
                    break
        tab, hid, waste, found = tuple(tab_l), tuple(hid_l), waste_l, tuple(found_l)
        if sum(found) == 52:
            return pre
        moves = []
        # moves in the columns that turn a card over
        for c in range(7):
            p = tab[c]
            if not p:
                continue
            i = hid[c]
            if i >= len(p):
                continue
            n = p[i]
            for d in range(7):
                if d == c:
                    continue
                q = tab[d]
                ok = (R[n] == 12) if not q else (RED[q[-1]] != RED[n] and R[q[-1]] == R[n] + 1)
                if ok and not (not q and i == 0):
                    moves.append((0 if i > 0 else 2, ("t", c, i), ("t", d)))
        # up
        for c in range(7):
            p = tab[c]
            if p and len(p) > hid[c] and found[S[p[-1]]] == R[p[-1]]:
                moves.append((1, ("t", c, len(p) - 1), ("f", S[p[-1]])))
        if waste and found[S[waste[-1]]] == R[waste[-1]]:
            moves.append((1, ("w",), ("f", S[waste[-1]])))
        # waste onto a column
        if waste:
            n = waste[-1]
            for d in range(7):
                q = tab[d]
                ok = (R[n] == 12) if not q else (RED[q[-1]] != RED[n] and R[q[-1]] == R[n] + 1)
                if ok:
                    moves.append((3, ("w",), ("t", d)))
        # other column moves (a run onto a card)
        for c in range(7):
            p = tab[c]
            for i in range(hid[c] + 1, len(p)):
                n = p[i]
                if RED[p[i - 1]] != RED[n] and R[p[i - 1]] == R[n] + 1:
                    pass
                for d in range(7):
                    if d == c:
                        continue
                    q = tab[d]
                    if q and RED[q[-1]] != RED[n] and R[q[-1]] == R[n] + 1:
                        # only if it helps: it is not already sitting on a card it fits
                        if not (RED[p[i - 1]] != RED[n] and R[p[i - 1]] == R[n] + 1):
                            moves.append((4, ("t", c, i), ("t", d)))
        moves.sort(key=lambda m: m[0])
        for _, src, dst in moves:
            ntab = list(tab); nhid = list(hid); nwaste = waste; nfound = list(found)
            if src[0] == "w":
                n = waste[-1]
                nwaste = waste[:-1]
                cards = (n,)
            else:
                c, i = src[1], src[2]
                cards = tab[c][i:]
                ntab[c] = tab[c][:i]
                if ntab[c] and nhid[c] >= len(ntab[c]):
                    nhid[c] = len(ntab[c]) - 1
            if dst[0] == "f":
                nfound[dst[1]] += 1
            else:
                ntab[dst[1]] = tab[dst[1]] + tuple(cards)
            r = rec(tuple(ntab), tuple(nhid), stock, nwaste, tuple(nfound))
            if r is not None:
                return pre + [("move", src, dst)] + r
        # draw
        if stock or waste:
            if stock:
                k = min(draw_n, len(stock))
                nstock = stock[:len(stock) - k]
                nwaste = waste + tuple(reversed(stock[len(stock) - k:]))
            else:
                nstock = tuple(reversed(waste))
                nwaste = ()
            r = rec(tab, hid, nstock, nwaste, found)
            if r is not None:
                return pre + [("draw",)] + r
        return None

    tab = tuple(tuple(p) for p in g.tab)
    hid = tuple(g.hidden)
    try:
        r = rec(tab, hid, tuple(g.stock), (), (0, 0, 0, 0))
    except TimeoutError:
        return None, nodes[0]
    return r, nodes[0]


def verify_klondike(seed, draw_n, moves):
    g = ae.Solitaire(draw_n=draw_n, deal_seed=seed)
    for m in moves:
        if m[0] == "draw":
            if not g.draw():
                return False
        elif not g.move(m[1], m[2]):
            return False
    return g.won()


def hint_wins(seed, max_moves=400):
    """The easy kind of deal: just doing what Solitaire.hint() says (draw 1) wins it."""
    g = ae.Solitaire(draw_n=1, deal_seed=seed)
    seen = set()
    for _ in range(max_moves):
        if g.won():
            return True
        h = g.hint()
        if h is None:
            return False
        key = (tuple(map(tuple, g.tab)), tuple(g.stock), tuple(g.waste), g.recycles)
        if key in seen and h[0] == ("s",):
            pass
        seen.add(key)
        if h[0] == ("s",):
            if g.recycles > 3:
                return False
            if not g.draw():
                return False
        else:
            if g.can_finish():
                while g.finish_step():
                    pass
                return g.won()
            if not g.move(h[0], h[1]):
                return False
    return g.won()


# ============================================================================================ Spider (the search is in spider_solver.c)
import os
import subprocess


def solve_spider(seed, suits, limit=20000000, timeout=300):
    g = ce.Spider(seed, suits)
    lines = [str(limit)]
    for c in range(10):
        lines.append("%d %d %s" % (g.hidden[c], len(g.tab[c]), " ".join(map(str, g.tab[c]))))
    lines.append(" ".join(map(str, g.stock[::-1])))                  # in the order they are dealt
    exe = os.path.join(os.path.dirname(os.path.abspath(__file__)), "spider_solver")
    try:
        out = subprocess.run(["bash", "-c", "ulimit -s unlimited; " + exe], input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=timeout).stdout.splitlines()
    except subprocess.TimeoutExpired:
        return None, -1
    if not out or out[0][0] != "W":
        return None, int(out[0].split()[1]) if out else -1
    moves = []
    for ln in out[1:]:
        p = ln.split()
        moves.append(("deal",) if p[0] == "D" else ("move", ("t", int(p[1]), int(p[2])), ("t", int(p[3]))))
    return moves, int(out[0].split()[1])


def verify_spider(seed, suits, moves):
    g = ce.Spider(seed, suits)
    for m in moves:
        if m[0] == "deal":
            if not g.deal():
                return False
        elif not g.move(m[1], m[2]):
            return False
    return g.won()
