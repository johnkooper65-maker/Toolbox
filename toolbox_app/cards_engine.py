"""The rules of the Mini arcade's card games (no Tk in here, so it can be tested without a window):
FreeCell, Spider, Pyramid, TriPeaks, Blackjack and Higher / Lower. (Klondike is Solitaire in arcade_engine.py.)

A card is a number 0-51 like everywhere in the arcade: suit = n // 13 (spades, hearts, clubs, diamonds), rank = n % 13 (0 = ace).

DEALS THAT CAN BE WON. Every game with a deal (Klondike, FreeCell, Spider, Pyramid, TriPeaks) is dealt from a seed number, and the seed
decides the whole deal: det_shuffle() is the same on every computer and every Python version. cards_seeds.py holds lists of seeds
that a solver played to the end (the solving program is tests/cards_solver.py; it replays each win through THESE classes, so a
seed in the list really is a deal that can be won under the rules written here). pick_seed() chooses from those lists - a game is
never dealt a seed that nobody has proved winnable.
"""
import random

from toolbox_app.arcade_engine import card_red, card_rank, card_suit

M64 = (1 << 64) - 1


def det_shuffle(items, seed):
    """The list in an order decided only by `seed` (the same on every computer; Python's own shuffle may change between versions)."""
    items = list(items)
    s = (int(seed) * 0x9E3779B97F4A7C15 + 0x1234567) & M64
    for i in range(len(items) - 1, 0, -1):
        s = (s + 0x9E3779B97F4A7C15) & M64
        z = s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
        z ^= z >> 31
        j = z % (i + 1)
        items[i], items[j] = items[j], items[i]
    return items


# ============================================================================================ levels and seeds
LEVELS = {
    "klondike": ("easy", "normal", "hard"),
    "freecell": ("easy", "normal", "hard"),
    "spider": ("easy", "normal", "hard"),
    "pyramid": ("easy", "normal", "hard"),
    "tripeaks": ("easy", "hard"),
}
LEVEL_TEXT = {
    "klondike": {"easy": "Easy: draw 1, a game the hints can win", "normal": "Normal: draw 1", "hard": "Hard: draw 3"},
    "freecell": {"easy": "Easy: 4 free cells, a short win", "normal": "Normal: 4 free cells", "hard": "Hard: only 3 free cells"},
    "spider": {"easy": "Easy: 1 suit", "normal": "Normal: 2 suits", "hard": "Hard: 4 suits"},
    "pyramid": {"easy": "Easy: go through the stock as often as you like", "normal": "Normal: 3 times through the stock",
                "hard": "Hard: the stock only once"},
    "tripeaks": {"easy": "Easy: a king goes with an ace", "hard": "Hard: no wrapping round"},
}


def level_info(game, level):
    """The rules a level stands for."""
    if level not in LEVELS[game]:
        level = LEVELS[game][0] if game == "tripeaks" else "normal"
    if game == "klondike":
        return {"draw_n": 3 if level == "hard" else 1}
    if game == "freecell":
        return {"cells": 3 if level == "hard" else 4}
    if game == "spider":
        return {"suits": {"easy": 1, "normal": 2, "hard": 4}[level]}
    if game == "pyramid":
        return {"redeals": {"easy": None, "normal": 2, "hard": 0}[level]}
    if game == "tripeaks":
        return {"wrap": level == "easy"}
    return {}


def pool(game, level):
    """The seeds that are known to be winnable for this game and level."""
    try:
        from toolbox_app import cards_seeds
        return tuple(cards_seeds.POOLS.get(game, {}).get(level, ()))
    except ImportError:
        return ()


def levels(game):
    """The levels of a game that have deals to play (all of them, unless a pool is still empty)."""
    return tuple(lv for lv in LEVELS[game] if pool(game, lv)) or LEVELS[game]


def pick_seed(game, level, avoid=(), rng=None):
    """A seed (a deal) that is known to be winnable, not one of `avoid` when there is a choice."""
    seeds = pool(game, level)
    if not seeds:
        raise LookupError("no winnable deals known for %s / %s" % (game, level))
    rng = rng or random
    if game == "spider":                                   # not the same proven deal again with only the suits exchanged
        skip = {a & SPIDER_BASE for a in avoid if isinstance(a, int)}
        fresh = [s for s in seeds if (s & SPIDER_BASE) not in skip]
        return rng.choice(fresh or list(seeds))
    fresh = [s for s in seeds if s not in avoid]
    return rng.choice(fresh or list(seeds))


# ============================================================================================ FreeCell
class FreeCell:
    """Eight columns, free cells (4, or 3 on hard), four foundations built up from the ace. All 52 cards are dealt face up.
    Places: ("t", column, index) a card (and the ones under it) in a column, ("c", i) a free cell, ("f", suit) a foundation."""
    COLS = 8

    def __init__(self, seed=1, cells=4):
        self.new_game(seed, cells)

    def new_game(self, seed=None, cells=None):
        if cells:
            self.ncells = int(cells)
        self.seed = 1 if seed is None else int(seed)
        deck = det_shuffle(range(52), self.seed)
        self.tab = [[] for _ in range(self.COLS)]
        for i, n in enumerate(deck):
            self.tab[i % self.COLS].append(n)
        self.cells = [None] * self.ncells
        self.found = [[], [], [], []]
        self.moves = 0
        self.history = []

    # ---- the rules
    @staticmethod
    def fits(top, n):
        """n may be put on top (a card of the opposite colour, one rank lower)."""
        return card_red(top) != card_red(n) and card_rank(top) == card_rank(n) + 1

    def capacity(self, dst_col):
        free = sum(1 for c in self.cells if c is None)
        empty = sum(1 for i, p in enumerate(self.tab) if not p and i != dst_col)
        return (free + 1) * (2 ** empty)

    def lift(self, src):
        kind = src[0]
        if kind == "c":
            n = self.cells[src[1]]
            return [] if n is None else [n]
        if kind == "t":
            col, idx = src[1], src[2]
            pile = self.tab[col]
            if not (0 <= idx < len(pile)):
                return []
            seq = pile[idx:]
            for a, b in zip(seq, seq[1:]):
                if not self.fits(a, b):
                    return []
            return seq
        return []

    def can_found(self, n):
        return len(self.found[card_suit(n)]) == card_rank(n)

    def can_move(self, src, dst):
        cards = self.lift(src)
        if not cards:
            return False
        if dst[0] == "f":
            return len(cards) == 1 and card_suit(cards[0]) == dst[1] and self.can_found(cards[0])
        if dst[0] == "c":
            return len(cards) == 1 and src[0] == "t" and self.cells[dst[1]] is None
        if dst[0] == "t":
            if src[0] == "t" and src[1] == dst[1]:
                return False
            pile = self.tab[dst[1]]
            if pile and not self.fits(pile[-1], cards[0]):
                return False
            return len(cards) <= self.capacity(dst[1])
        return False

    def won(self):
        return all(len(p) == 13 for p in self.found)

    # ---- doing things
    def _snap(self):
        return ([p[:] for p in self.tab], self.cells[:], [p[:] for p in self.found], self.moves)

    def undo(self):
        if not self.history:
            return False
        self.tab, self.cells, self.found, self.moves = self.history.pop()
        return True

    def move(self, src, dst):
        """Returns "found", "cell" or "tab", or None when it is not allowed."""
        if not self.can_move(src, dst):
            return None
        self.history.append(self._snap())
        del self.history[:-400]
        cards = self.lift(src)
        if src[0] == "c":
            self.cells[src[1]] = None
        else:
            del self.tab[src[1]][src[2]:]
        if dst[0] == "f":
            self.found[dst[1]].extend(cards)
        elif dst[0] == "c":
            self.cells[dst[1]] = cards[0]
        else:
            self.tab[dst[1]].extend(cards)
        self.moves += 1
        return {"f": "found", "c": "cell", "t": "tab"}[dst[0]]

    def free_cell(self):
        for i, c in enumerate(self.cells):
            if c is None:
                return i
        return None

    def tops(self):
        """Every card that can go to a foundation straight away: [(src, card)]."""
        out = []
        for i, c in enumerate(self.cells):
            if c is not None:
                out.append((("c", i), c))
        for col, pile in enumerate(self.tab):
            if pile:
                out.append((("t", col, len(pile) - 1), pile[-1]))
        return out

    def to_found(self, src):
        cards = self.lift(src)
        if len(cards) == 1 and self.can_found(cards[0]):
            return self.move(src, ("f", card_suit(cards[0])))
        return None

    def safe_up(self):
        """A card that can go up without ever being needed again on the tableau (aces, twos, or both opposite-colour cards one lower
        are up already): the source, or None."""
        for src, n in self.tops():
            if not self.can_found(n):
                continue
            r = card_rank(n)
            if r <= 1:
                return src
            opp = (0, 2) if card_red(n) else (1, 3)
            if all(len(self.found[s]) >= r for s in opp):
                return src
        return None

    def finish_step(self):
        """Send one card up (any that fits): the source, or None."""
        for src, n in self.tops():
            if self.can_found(n):
                self.to_found(src)
                return src
        return None

    def can_finish(self):
        """True when every card can be sent up one after the other without any other move."""
        tab = [p[:] for p in self.tab]
        cells = self.cells[:]
        found = [len(p) for p in self.found]
        moved = True
        while moved:
            moved = False
            for i, c in enumerate(cells):
                if c is not None and found[card_suit(c)] == card_rank(c):
                    found[card_suit(c)] += 1
                    cells[i] = None
                    moved = True
            for p in tab:
                while p and found[card_suit(p[-1])] == card_rank(p[-1]):
                    found[card_suit(p[-1])] += 1
                    p.pop()
                    moved = True
        return sum(found) == 52

    def all_moves(self):
        """[(src, dst)] of every legal move (a column's whole run, and for a column also the single card)."""
        out = []
        sources = [("c", i) for i, c in enumerate(self.cells) if c is not None]
        for col, pile in enumerate(self.tab):
            for idx in range(len(pile)):
                if self.lift(("t", col, idx)):
                    sources.append(("t", col, idx))
        dests = [("f", s) for s in range(4)] + [("t", c) for c in range(self.COLS)]
        cell = self.free_cell()
        if cell is not None:
            dests.append(("c", cell))
        for src in sources:
            for dst in dests:
                if self.can_move(src, dst):
                    out.append((src, dst))
        return out

    def stuck(self):
        return not self.won() and not self.all_moves()

    def hint(self):
        """A sensible move (src, dst) or None: up first, then a move onto another card, then out of a cell, then into a cell."""
        best, best_score = None, -1
        for src, dst in self.all_moves():
            cards = self.lift(src)
            score = 0
            if dst[0] == "f":
                score = 100
            elif dst[0] == "t" and self.tab[dst[1]]:
                score = 60 + len(cards)
                if src[0] == "t" and src[2] > 0 and self.fits(self.tab[src[1]][src[2] - 1], cards[0]):
                    score = 5                                           # it already sits on a card it fits: no use moving it
            elif dst[0] == "t":
                score = 25 if src[0] == "c" else (8 if src[2] > 0 else 0)
            elif dst[0] == "c":
                score = 10 if src[0] == "t" and src[2] == len(self.tab[src[1]]) - 1 else 0
            if score > best_score:
                best, best_score = (src, dst), score
        return best if best_score > 0 else None


# ============================================================================================ Spider
# A random deal of 4-suit Spider is very hard to prove winnable, so the 4-suit deals of the game are made from deals that were proven winnable with
# 2 suits: the winning play of such a deal builds 8 runs; giving the cards of those runs the four suits (two runs per suit) turns it into a
# 4-suit deal, and the same winning moves still work (the program that makes them checks that by replaying every one through this class).
# The seed of a 4-suit deal: bits 0-19 = the number of the 2-suit deal, bits 20-24 = which suit is which (SUIT_PERMS: exchanging the four suits
# among themselves gives a game that plays exactly the same), bits 25 and up = the number of the table entry in cards_seeds.SPIDER4 that says
# which suit each card gets (0 = no table: a plain random 4-suit deal, not proven).
SPIDER_SHIFT = 20
SPIDER_BASE = (1 << SPIDER_SHIFT) - 1
SPIDER_KEY = 25
SUIT_PERMS = [p for p in __import__("itertools").permutations(range(4))]


def spider4_assign(key):
    """The 104 digits (suit of every card, by its place in the 2-suit deck) of table entry `key`, or None."""
    try:
        from toolbox_app import cards_seeds
        return cards_seeds.SPIDER4.get(key)
    except (ImportError, AttributeError):
        return None


class Spider:
    """Ten columns, 104 cards (1, 2 or 4 suits), eight runs from king down to ace to build. Cards of the same suit, one rank apart, move together;
    any card goes onto a card one rank higher. The stock deals one card on every column (not while a column is empty).
    Places: ("t", column, index), ("s",) the stock."""
    COLS = 10

    def __init__(self, seed=1, suits=1, assign=None):
        self.new_game(seed, suits, assign)

    def new_game(self, seed=None, suits=None, assign=None):
        if suits:
            self.suits = int(suits)
        self.seed = 1 if seed is None else int(seed)
        base = self.seed & SPIDER_BASE
        if self.suits == 4:
            assign = assign or spider4_assign(self.seed >> SPIDER_KEY)
        if self.suits == 4 and assign:                      # the 2-suit deal of `base` with the suits of the cards given by the table
            orig = [s * 13 + r for s in range(2) for _ in range(4) for r in range(13)]
            deck = [int(assign[j]) * 13 + orig[j] % 13 for j in det_shuffle(list(range(104)), base)]
        else:
            copies = 8 // self.suits
            deck = [s * 13 + r for s in range(self.suits) for _ in range(copies) for r in range(13)]
            deck = det_shuffle(deck, base)
        if self.suits == 4:
            perm = SUIT_PERMS[(self.seed >> SPIDER_SHIFT) % 32 % len(SUIT_PERMS)]
            deck = [perm[n // 13] * 13 + n % 13 for n in deck]
        self.tab = [[] for _ in range(self.COLS)]
        for c in range(self.COLS):
            for _ in range(6 if c < 4 else 5):
                self.tab[c].append(deck.pop())
        self.hidden = [len(p) - 1 for p in self.tab]
        self.stock = deck                                   # 50 cards = five deals; the top is the last
        self.done = []                                      # the suits of the runs that were completed
        self.score = 500
        self.moves = 0
        self.history = []

    def deals_left(self):
        return len(self.stock) // self.COLS

    # ---- the rules
    def face_up(self, col, idx):
        return 0 <= col < self.COLS and self.hidden[col] <= idx < len(self.tab[col])

    def lift(self, src):
        if src[0] != "t" or not self.face_up(src[1], src[2]):
            return []
        seq = self.tab[src[1]][src[2]:]
        for a, b in zip(seq, seq[1:]):
            if card_suit(a) != card_suit(b) or card_rank(a) != card_rank(b) + 1:
                return []
        return seq

    def can_move(self, src, dst):
        cards = self.lift(src)
        if not cards or dst[0] != "t" or src[1] == dst[1]:
            return False
        pile = self.tab[dst[1]]
        return not pile or card_rank(pile[-1]) == card_rank(cards[0]) + 1

    def won(self):
        return len(self.done) == 8

    def can_deal(self):
        return bool(self.stock) and all(self.tab)

    # ---- doing things
    def _snap(self):
        return ([p[:] for p in self.tab], self.hidden[:], self.stock[:], self.done[:], self.score, self.moves)

    def undo(self):
        if not self.history:
            return False
        self.tab, self.hidden, self.stock, self.done, self.score, self.moves = self.history.pop()
        return True

    def _settle(self, col):
        """A finished run (king ... ace of one suit) at the end of a column leaves the table; the card under it turns over. -> True if one went."""
        pile = self.tab[col]
        if len(pile) < 13 or len(pile) - 13 < self.hidden[col]:
            return False
        run = pile[-13:]
        if any(card_suit(n) != card_suit(run[0]) or card_rank(n) != 12 - i for i, n in enumerate(run)):
            return False
        del pile[-13:]
        self.done.append(card_suit(run[0]))
        self.score += 100
        if pile and self.hidden[col] >= len(pile):
            self.hidden[col] = len(pile) - 1
        return True

    def move(self, src, dst):
        """Returns "run" (a run was completed), "flip" (a card was turned over), "tab", or None."""
        if not self.can_move(src, dst):
            return None
        self.history.append(self._snap())
        del self.history[:-400]
        cards = self.lift(src)
        del self.tab[src[1]][src[2]:]
        self.tab[dst[1]].extend(cards)
        flipped = False
        col = src[1]
        if self.tab[col] and self.hidden[col] >= len(self.tab[col]):
            self.hidden[col] = len(self.tab[col]) - 1
            flipped = True
        ran = self._settle(dst[1])
        self.score = max(0, self.score - 1)
        self.moves += 1
        return "run" if ran else ("flip" if flipped else "tab")

    def deal(self):
        """Deal a card on every column. Returns "deal" / "run" or None (nothing left, or a column is empty)."""
        if not self.can_deal():
            return None
        self.history.append(self._snap())
        del self.history[:-400]
        for c in range(self.COLS):
            self.tab[c].append(self.stock.pop())
        ran = False
        for c in range(self.COLS):
            ran = self._settle(c) or ran
        self.score = max(0, self.score - 1)
        self.moves += 1
        return "run" if ran else "deal"

    def all_moves(self):
        """[(src, dst)]: for every pair of columns the one move that can be made (the run starts at the card one rank under the target)."""
        out = []
        for a in range(self.COLS):
            pile = self.tab[a]
            for idx in range(self.hidden[a], len(pile)):
                if not self.lift(("t", a, idx)):
                    continue
                first = pile[idx]
                for b in range(self.COLS):
                    if b != a and self.can_move(("t", a, idx), ("t", b)):
                        if not self.tab[b] and idx == self.hidden[a]:
                            continue                                # a whole face-up pile to another empty column: pointless
                        out.append((("t", a, idx), ("t", b)))
        return out

    def stuck(self):
        return not self.can_deal() and not self.all_moves()

    def hint(self):
        """A sensible move: (src, dst), or (("s",), None) to deal, or None."""
        best, best_score = None, -1
        for src, dst in self.all_moves():
            a, idx = src[1], src[2]
            cards = self.lift(src)
            pile_b = self.tab[dst[1]]
            score = 1
            if pile_b and card_suit(pile_b[-1]) == card_suit(cards[0]):
                score += 50 + len(cards)                            # builds a run of one suit
            elif pile_b:
                score += 10
            if idx == self.hidden[a] and idx > 0:
                score += 30                                         # turns a card over
            elif idx == 0 and idx >= self.hidden[a]:
                score += 20                                         # empties a column
            if idx > self.hidden[a] and card_suit(self.tab[a][idx - 1]) == card_suit(cards[0]) and card_rank(self.tab[a][idx - 1]) == card_rank(cards[0]) + 1:
                score -= 40                                         # it would break a run apart
            if not pile_b:
                score -= 15
            if score > best_score:
                best, best_score = (src, dst), score
        if best is not None and best_score >= 11:
            return best
        if self.can_deal():
            return (("s",), None)
        return best


# ============================================================================================ Pyramid
PYR_ROWS = 7


def pyr_index(r, c):
    return r * (r + 1) // 2 + c


def _pyr_covers():
    """For every pyramid place: the set of places that lie on top of it (the cards below it that have to go first)."""
    out = {}
    for i in range(27, -1, -1):
        kids = Pyramid.children(i)
        s = set(kids)
        for k in kids:
            s |= out[k]
        out[i] = s
    return out


class Pyramid:
    """28 cards in a pyramid, a stock of 24. Take away two uncovered cards that add up to 13 (ace 1 ... queen 12), or a king on its own. The top card
    of the waste counts as uncovered too, and so does the card turned over before it. `redeals`: how many times the waste may go back under the
    stock (None = as often as you like).
    Places: ("p", index) a pyramid card, ("w",) the top of the waste, ("w2",) the card under the top one."""

    def __init__(self, seed=1, redeals=None):
        self.new_game(seed, redeals, True)

    def new_game(self, seed=None, redeals=-1, _first=False):
        if redeals != -1:
            self.redeals = redeals
        self.seed = 1 if seed is None else int(seed)
        deck = det_shuffle(range(52), self.seed)
        self.pyr = deck[:28]
        self.gone = [False] * 28
        self.stock = deck[28:][::-1]                          # the next card is the last one
        self.waste = []
        self.passes = 0
        self.score = 0
        self.moves = 0
        self.history = []

    @staticmethod
    def children(i):
        r = 0
        while (r + 1) * (r + 2) // 2 <= i:
            r += 1
        c = i - r * (r + 1) // 2
        if r >= PYR_ROWS - 1:
            return ()
        return (pyr_index(r + 1, c), pyr_index(r + 1, c + 1))

    def free(self, i):
        return not self.gone[i] and all(self.gone[k] for k in self.children(i))

    @staticmethod
    def value(n):
        return card_rank(n) + 1

    def card_at(self, place):
        if place[0] == "p":
            return self.pyr[place[1]] if 0 <= place[1] < 28 and self.free(place[1]) else None
        if place[0] == "w2":
            return self.waste[-2] if len(self.waste) >= 2 else None
        return self.waste[-1] if self.waste else None

    def can_remove(self, a, b=None):
        ca = self.card_at(a)
        if ca is None:
            return False
        if b is None:
            return self.value(ca) == 13
        cb = self.card_at(b)
        if cb is None or a == b:
            return False
        return self.value(ca) + self.value(cb) == 13

    def won(self):
        return all(self.gone)

    def redeals_left(self):
        return None if self.redeals is None else max(0, self.redeals - self.passes)

    def can_draw(self):
        if self.stock:
            return True
        return bool(self.waste) and (self.redeals is None or self.passes < self.redeals)

    def _snap(self):
        return (self.gone[:], self.stock[:], self.waste[:], self.passes, self.score, self.moves)

    def undo(self):
        if not self.history:
            return False
        self.gone, self.stock, self.waste, self.passes, self.score, self.moves = self.history.pop()
        return True

    def remove(self, a, b=None):
        if not self.can_remove(a, b):
            return False
        self.history.append(self._snap())
        out = []                                              # places in the waste that leave (counted from its end)
        for p in (a, b):
            if p is None:
                continue
            if p[0] == "p":
                self.gone[p[1]] = True
            else:
                out.append(len(self.waste) - (2 if p[0] == "w2" else 1))
            self.score += 10
        for k in sorted(out, reverse=True):
            del self.waste[k]
        self.moves += 1
        if self.won():
            self.score += 100
        return True

    def draw(self):
        """"draw", "recycle" or None."""
        if not self.can_draw():
            return None
        self.history.append(self._snap())
        self.moves += 1
        if self.stock:
            self.waste.append(self.stock.pop())
            return "draw"
        self.stock = self.waste[::-1]
        self.waste = []
        self.passes += 1
        return "recycle"

    def places(self):
        out = [("p", i) for i in range(28) if self.free(i)]
        if self.waste:
            out.append(("w",))
        if len(self.waste) >= 2:
            out.append(("w2",))
        return out

    def all_moves(self):
        """[(a, b)] every legal removal (b None = a king alone)."""
        pl = self.places()
        out = []
        for i, a in enumerate(pl):
            if self.can_remove(a):
                out.append((a, None))
            for b in pl[i + 1:]:
                if self.can_remove(a, b):
                    out.append((a, b))
        return out

    def dead_cards(self):
        """Pyramid cards that can never be taken away any more: no card of the value they need is left that is not on top of them or under them
        (a card can only go with a card that is free at the same time). A deal that was won from the start never has one; after a wrong
        order of play it can."""
        cov = PYR_COVERS
        loose = {self.value(n) for n in self.stock} | {self.value(n) for n in self.waste}
        out = []
        for i in range(28):
            if self.gone[i]:
                continue
            v = self.value(self.pyr[i])
            if v == 13 or (13 - v) in loose:
                continue
            if not any(j != i and not self.gone[j] and self.value(self.pyr[j]) == 13 - v and j not in cov[i] and i not in cov[j]
                       for j in range(28)):
                out.append(i)
        return out

    def dead_end(self):
        """True when the deal can no longer be cleared (there is a dead card), even if there are still moves or redeals left."""
        return not self.won() and bool(self.dead_cards())

    def stuck(self):
        return not self.won() and not self.can_draw() and not self.all_moves()

    def hint(self):
        """(a, b) to remove, or (("s",), None) to draw, or None."""
        moves = self.all_moves()
        if moves:
            moves.sort(key=lambda m: (m[1] is not None and m[1][0][0] == "w") + (m[0][0][0] == "w"))   # pyramid-only pairs first
            return moves[0]
        if self.can_draw():
            return (("s",), None)
        return None


PYR_COVERS = _pyr_covers()


# ============================================================================================ TriPeaks
def _tri_cover():
    cover = {}
    for p in range(3):
        for j in range(2):
            cover[p] = (3 + 2 * p, 4 + 2 * p)
            cover[3 + 2 * p + j] = (9 + 3 * p + j, 10 + 3 * p + j)
        for j in range(3):
            cover[9 + 3 * p + j] = (18 + 3 * p + j, 19 + 3 * p + j)
    for i in range(18, 28):
        cover[i] = ()
    return cover


TRI_COVER = _tri_cover()


class TriPeaks:
    """Three peaks of 28 cards in all, a stock of 23 and one card in the waste. Take an uncovered card that is one rank above or below
    the waste's top card; it becomes the new top. With `wrap` a king and an ace count as neighbours. Clear all the peaks to win.
    Places: ("p", index), ("s",) the stock."""

    def __init__(self, seed=1, wrap=True):
        self.new_game(seed, wrap)

    def new_game(self, seed=None, wrap=None):
        if wrap is not None:
            self.wrap = bool(wrap)
        self.seed = 1 if seed is None else int(seed)
        deck = det_shuffle(range(52), self.seed)
        self.pyr = deck[:28]
        self.gone = [False] * 28
        rest = deck[28:]
        self.waste = [rest.pop()]
        self.stock = rest                                   # 23 cards, the next is the last
        self.streak = 0
        self.best_streak = 0
        self.score = 0
        self.moves = 0
        self.history = []

    def free(self, i):
        return not self.gone[i] and all(self.gone[k] for k in TRI_COVER[i])

    def near(self, a, b):
        d = abs(card_rank(a) - card_rank(b))
        return d == 1 or (self.wrap and d == 12)

    def can_take(self, i):
        return 0 <= i < 28 and self.free(i) and self.near(self.pyr[i], self.waste[-1])

    def won(self):
        return all(self.gone)

    def _snap(self):
        return (self.gone[:], self.stock[:], self.waste[:], self.streak, self.best_streak, self.score, self.moves)

    def undo(self):
        if not self.history:
            return False
        self.gone, self.stock, self.waste, self.streak, self.best_streak, self.score, self.moves = self.history.pop()
        return True

    def take(self, i):
        if not self.can_take(i):
            return False
        self.history.append(self._snap())
        self.gone[i] = True
        self.waste.append(self.pyr[i])
        self.streak += 1
        self.best_streak = max(self.best_streak, self.streak)
        self.score += 10 * self.streak
        self.moves += 1
        if self.won():
            self.score += 150
        return True

    def can_draw(self):
        return bool(self.stock)

    def draw(self):
        if not self.stock:
            return None
        self.history.append(self._snap())
        self.waste.append(self.stock.pop())
        self.streak = 0
        self.score = max(0, self.score - 5)
        self.moves += 1
        return "draw"

    def takes(self):
        return [i for i in range(28) if self.can_take(i)]

    def stuck(self):
        return not self.won() and not self.stock and not self.takes()

    def hint(self):
        """The pyramid index to take, or "s" for the stock, or None."""
        t = self.takes()
        if t:
            return t[0]
        return "s" if self.stock else None


# ============================================================================================ Blackjack
def bj_value(cards):
    """(best total, soft?) of a hand of cards."""
    total, aces = 0, 0
    for n in cards:
        r = card_rank(n)
        if r == 0:
            aces += 1
            total += 11
        else:
            total += min(10, r + 1)
    while total > 21 and aces:
        total -= 10
        aces -= 1
    return total, aces > 0


class Blackjack:
    """A table for one, played for the fun of it - no chips, no bank, no bets: a shoe of six decks, the dealer stands on every 17, double down on two
    cards, split a pair once. phase: "play" or "over" (the round is settled, `results` says how each hand went: "win", "blackjack", "push", "lose",
    "bust"). `record` counts the rounds' results, `streak` / `best_streak` the rounds in a row that were not lost."""
    DECKS = 6

    def __init__(self, rng=None, record=None, best_streak=0):
        self.rng = rng or random.Random()
        self.shoe = []
        self.phase = "over"
        self.hands = []
        self.dealer = []
        self.active = 0
        self.results = []
        self.reshuffled = False
        self.rounds = 0
        rec = record if isinstance(record, dict) else {}
        self.record = {k: int(rec.get(k, 0) or 0) for k in ("win", "lose", "push")}
        self.streak = 0
        self.best_streak = int(best_streak or 0)

    def _shuffle(self):
        self.shoe = list(range(52)) * self.DECKS
        self.rng.shuffle(self.shoe)
        self.reshuffled = True

    def _take(self):
        if not self.shoe:
            self._shuffle()
        return self.shoe.pop()

    def can_deal(self):
        return self.phase != "play"

    def deal(self):
        """Start a round. Returns False when one is being played."""
        if not self.can_deal():
            return False
        self.reshuffled = False
        if len(self.shoe) < 52:
            self._shuffle()
        self.hands = [{"cards": [self._take(), self._take()], "done": False, "doubled": False, "split": False}]
        self.dealer = [self._take(), self._take()]
        self.active = 0
        self.results = []
        self.phase = "play"
        self.rounds += 1
        player_bj = bj_value(self.hands[0]["cards"])[0] == 21
        dealer_bj = bj_value(self.dealer)[0] == 21
        if player_bj or dealer_bj:
            self.hands[0]["done"] = True
            self._settle(natural=True)
        return True

    def hand(self):
        return self.hands[self.active]

    def can_hit(self):
        return self.phase == "play" and not self.hand()["done"]

    def can_double(self):
        h = self.hand() if self.phase == "play" else None
        return bool(h) and not h["done"] and len(h["cards"]) == 2

    def can_split(self):
        h = self.hand() if self.phase == "play" else None
        return bool(h) and not h["done"] and len(self.hands) == 1 and len(h["cards"]) == 2 and \
            card_rank(h["cards"][0]) == card_rank(h["cards"][1])

    def hit(self):
        if not self.can_hit():
            return False
        h = self.hand()
        h["cards"].append(self._take())
        if bj_value(h["cards"])[0] >= 21:
            h["done"] = True
            self._next()
        return True

    def stand(self):
        if not self.can_hit():
            return False
        self.hand()["done"] = True
        self._next()
        return True

    def double(self):
        """Double down: one more card, and that is the hand."""
        if not self.can_double():
            return False
        h = self.hand()
        h["doubled"] = True
        h["cards"].append(self._take())
        h["done"] = True
        self._next()
        return True

    def split(self):
        if not self.can_split():
            return False
        h = self.hands[0]
        second = {"cards": [h["cards"].pop()], "done": False, "doubled": False, "split": True}
        h["split"] = True
        h["cards"].append(self._take())
        second["cards"].append(self._take())
        self.hands.append(second)
        for x in self.hands:                                     # a hand that is 21 straight away has nothing to ask
            if bj_value(x["cards"])[0] >= 21:
                x["done"] = True
        self.active = 0
        self._next(start=True)
        return True

    def _next(self, start=False):
        """Go on to the next hand that still has to be played; after the last one the dealer plays."""
        i = self.active if (start or not self.hands[self.active]["done"]) else self.active + 1
        while i < len(self.hands) and self.hands[i]["done"]:
            i += 1
        if i < len(self.hands):
            self.active = i
            return
        self.active = len(self.hands) - 1
        self._settle()

    def dealer_play(self):
        if all(bj_value(h["cards"])[0] > 21 for h in self.hands):
            return
        while bj_value(self.dealer)[0] < 17:
            self.dealer.append(self._take())

    def _settle(self, natural=False):
        if not natural:
            self.dealer_play()
        dv = bj_value(self.dealer)[0]
        dealer_bj = len(self.dealer) == 2 and dv == 21
        self.results = []
        for h in self.hands:
            pv = bj_value(h["cards"])[0]
            player_bj = len(h["cards"]) == 2 and pv == 21 and not h["split"]
            if player_bj and dealer_bj:
                res = "push"
            elif player_bj:
                res = "blackjack"
            elif dealer_bj:
                res = "lose"
            elif pv > 21:
                res = "bust"
            elif dv > 21 or pv > dv:
                res = "win"
            elif pv == dv:
                res = "push"
            else:
                res = "lose"
            self.results.append(res)
        for res in self.results:                                 # the record counts every hand
            self.record["win" if res in ("win", "blackjack") else "push" if res == "push" else "lose"] += 1
        if any(r in ("win", "blackjack") for r in self.results) and not any(r in ("lose", "bust") for r in self.results):
            self.streak += 1
        elif any(r in ("lose", "bust") for r in self.results) and not any(r in ("win", "blackjack") for r in self.results):
            self.streak = 0
        self.best_streak = max(self.best_streak, self.streak)
        self.phase = "over"


# ============================================================================================ Higher / Lower
class HigherLower:
    """Is the next card higher or lower than this one (ace low, king high)? Keep going as long as you are right. The same rank counts as neither:
    the card is just turned over. One wrong guess ends the run."""

    def __init__(self, rng=None, best=0):
        self.rng = rng or random.Random()
        self.best = int(best)
        self.new_game()

    def new_game(self):
        self.deck = list(range(52))
        self.rng.shuffle(self.deck)
        self.cur = self.deck.pop()
        self.streak = 0
        self.over = False
        self.last = None                                      # the card that was just turned over
        self.guesses = 0

    def odds(self):
        """(cards left that are higher, lower, the same rank) than the one shown."""
        r = card_rank(self.cur)
        hi = sum(1 for n in self.deck if card_rank(n) > r)
        lo = sum(1 for n in self.deck if card_rank(n) < r)
        return hi, lo, len(self.deck) - hi - lo

    def guess(self, higher):
        """Returns "right", "wrong" or "same"."""
        if self.over:
            return None
        if not self.deck:                                     # the whole pack was used: shuffle it again (not the shown card)
            self.deck = [n for n in range(52) if n != self.cur]
            self.rng.shuffle(self.deck)
        nxt = self.deck.pop()
        prev = self.cur
        self.last, self.cur = prev, nxt
        self.guesses += 1
        a, b = card_rank(prev), card_rank(nxt)
        if a == b:
            return "same"
        if (b > a) == bool(higher):
            self.streak += 1
            self.best = max(self.best, self.streak)
            return "right"
        self.over = True
        return "wrong"
