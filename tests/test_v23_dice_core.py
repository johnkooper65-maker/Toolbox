"""v23: dice_engine - notation parsing, rolling (incl. advantage), coins, history, pips."""
import random, sys
sys.path.insert(0, "/home/claude/stage/toolbox")
from toolbox_app import dice_engine as de

fails = []
def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

class Seq:
    """rng that returns known numbers"""
    def __init__(self, *vals): self.vals = list(vals)
    def randint(self, a, b):
        v = self.vals.pop(0); assert a <= v <= b, (a, b, v); return v

check("parse 2d6+3", de.parse_notation("2d6+3") == (2, 6, 3))
check("parse d20", de.parse_notation("d20") == (1, 20, 0))
check("parse uppercase with spaces", de.parse_notation(" 4D8 - 1 ") == (4, 8, -1))
check("parse 20d100", de.parse_notation("20d100") == (20, 100, 0))
for bad in ("", "abc", "2d", "d", "0d6", "51d6", "1d1", "1d1001", "2d6+1000", "2d6++3", "2x6", None):
    try:
        de.parse_notation(bad); check("bad notation rejected: %r" % (bad,), False)
    except de.DiceError:
        check("bad notation rejected: %r" % (bad,), True)

r = de.roll(3, 6, 2, rng=Seq(4, 6, 1))
check("roll values", r.rolls == [4, 6, 1], r.rolls)
check("roll total with modifier", r.total == 13 and r.subtotal == 11)
check("roll label", r.label == "3d6+2")
check("roll breakdown", r.breakdown == "4 + 6 + 1 + 2", r.breakdown)
check("roll summary", r.summary() == "3d6+2: 13   [4 + 6 + 1 + 2]", r.summary())
r = de.roll(1, 20, rng=Seq(17))
check("single die summary is short", r.summary() == "1d20: 17", r.summary())
r = de.roll(2, 8, -3, rng=Seq(1, 2))
check("negative modifier", r.total == 0 and r.breakdown == "1 + 2 - 3", (r.total, r.breakdown))

a = de.roll(1, 20, mode=de.ADVANTAGE, rng=Seq(5, 14))
check("advantage keeps the higher", a.total == 14 and a.dropped == 0, (a.total, a.dropped))
a = de.roll(1, 20, mode=de.ADVANTAGE, rng=Seq(18, 3))
check("advantage first higher", a.total == 18 and a.dropped == 1)
d = de.roll(1, 20, 2, mode=de.DISADVANTAGE, rng=Seq(5, 14))
check("disadvantage keeps the lower + modifier", d.total == 7 and d.dropped == 1, (d.total, d.dropped))
check("advantage label", "advantage" in a.label)
check("advantage breakdown marks the dropped die", de.roll(1, 20, mode=de.ADVANTAGE, rng=Seq(5, 14)).breakdown == "(5) | 14")
m = de.roll(2, 20, mode=de.ADVANTAGE, rng=Seq(5, 14))
check("advantage ignored for more than one die", len(m.rolls) == 2 and m.dropped is None and m.total == 19)

for _ in range(2000):
    x = de.roll(5, 12)
    assert all(1 <= v <= 12 for v in x.rolls)
check("real rng stays in range", True)
seen = {de.roll(1, 6).total for _ in range(400)}
check("real rng produces every face of a d6", seen == {1, 2, 3, 4, 5, 6}, seen)
check("d2 allowed, d1 refused", de.roll(1, 2).total in (1, 2))
for args in ((0, 6), (51, 6), (1, 1), (1, 1001), (1, 6, 1000), ("2", 6)):
    try:
        de.roll(*args); check("roll refuses %r" % (args,), False)
    except de.DiceError:
        check("roll refuses %r" % (args,), True)

f = de.flip(4, rng=Seq(0, 1, 1, 0))
check("flip faces", f == ["Heads", "Tails", "Tails", "Heads"], f)
check("coin summary many", de.coin_summary(f) == "2 heads, 2 tails   [H, T, T, H]", de.coin_summary(f))
check("coin summary one", de.coin_summary(["Tails"]) == "Tails")
c = [de.flip(1)[0] for _ in range(300)]
check("both sides come up", set(c) == {"Heads", "Tails"})
for n in (0, 101, "3"):
    try:
        de.flip(n); check("flip refuses %r" % (n,), False)
    except de.DiceError:
        check("flip refuses %r" % (n,), True)

h = de.History(limit=3)
for i in range(5): h.add(str(i))
check("history newest first and capped", h.items == ["4", "3", "2"], h.items)
h.clear(); check("history clears", h.items == [])

check("pips: counts match", all(len(de.pip_positions(n)) == n for n in range(1, 7)))
check("pips: none for other sizes", de.pip_positions(7) == [] and de.pip_positions(0) == [])
check("pips: within the 3x3 grid", all(0 <= c <= 2 and 0 <= r <= 2 for n in range(1, 7) for c, r in de.pip_positions(n)))
check("pips: faces are symmetric", all({(2 - c, 2 - r) for c, r in de.pip_positions(n)} == set(de.pip_positions(n)) for n in range(1, 7)))

print("\nFAILED: %s" % fails if fails else "\nALL OK")
sys.exit(1 if fails else 0)
