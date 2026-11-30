"""The maths behind the Dice & Coin tool (no windows in here, so it can be tested on its own).

Rolls use the operating system's random source, which is as fair as a computer gets. Everything that needs
randomness takes an optional `rng` so the tests can feed it known numbers."""
import re
import secrets

MAX_DICE = 50
MIN_SIDES, MAX_SIDES = 2, 1000
MAX_MODIFIER = 999
MAX_COINS = 100
MAX_HISTORY = 60
PRESET_SIDES = (4, 6, 8, 10, 12, 20, 100)
NORMAL, ADVANTAGE, DISADVANTAGE = "normal", "advantage", "disadvantage"
HEADS, TAILS = "Heads", "Tails"

_NOTATION = re.compile(r"^\s*(\d{0,2})\s*[dD]\s*(\d{1,4})\s*(?:([+-])\s*(\d{1,3}))?\s*$")

_SYSTEM_RNG = secrets.SystemRandom()


class DiceError(ValueError):
    """The roll asked for something that can't be rolled (too many dice, a 1-sided die ...)."""


def parse_notation(text):
    """'2d6+3' -> (2, 6, 3). 'd20' -> (1, 20, 0). Raises DiceError with a plain message for anything else."""
    m = _NOTATION.match(text or "")
    if not m:
        raise DiceError("Type a roll like 2d6+3, d20 or 4d8-1.")
    count = int(m.group(1)) if m.group(1) else 1
    sides = int(m.group(2))
    mod = int(m.group(4)) if m.group(4) else 0
    if m.group(3) == "-":
        mod = -mod
    check_roll(count, sides, mod)
    return count, sides, mod


def check_roll(count, sides, modifier=0):
    if not isinstance(count, int) or not 1 <= count <= MAX_DICE:
        raise DiceError(f"Roll between 1 and {MAX_DICE} dice at a time.")
    if not isinstance(sides, int) or not MIN_SIDES <= sides <= MAX_SIDES:
        raise DiceError(f"A die needs between {MIN_SIDES} and {MAX_SIDES} sides.")
    if not isinstance(modifier, int) or abs(modifier) > MAX_MODIFIER:
        raise DiceError(f"The modifier can be at most {MAX_MODIFIER} up or down.")


def notation(count, sides, modifier=0):
    text = f"{count}d{sides}"
    if modifier:
        text += f"{modifier:+d}"
    return text


class RollResult:
    """One finished roll: the dice, which of them counted, and the total."""

    def __init__(self, count, sides, modifier, rolls, mode=NORMAL, dropped=None):
        self.count, self.sides, self.modifier = count, sides, modifier
        self.rolls = list(rolls)                 # what every die showed (for advantage: both d20s)
        self.mode = mode
        self.dropped = dropped                   # index of the d20 that did not count, or None
        counted = [r for i, r in enumerate(self.rolls) if i != dropped]
        self.subtotal = sum(counted)
        self.total = self.subtotal + modifier

    @property
    def label(self):
        text = notation(self.count, self.sides, self.modifier)
        if self.mode == ADVANTAGE:
            text += " with advantage"
        elif self.mode == DISADVANTAGE:
            text += " with disadvantage"
        return text

    @property
    def breakdown(self):
        """'4 + 6 + 2 + 3' (and the modifier) - the part in brackets next to the total."""
        parts = []
        for i, r in enumerate(self.rolls):
            parts.append(f"({r})" if i == self.dropped else str(r))
        text = " + ".join(parts) if self.dropped is None else " | ".join(parts)
        if self.modifier:
            text += f" {'+' if self.modifier > 0 else '-'} {abs(self.modifier)}"
        return text

    def summary(self):
        if len(self.rolls) == 1 and not self.modifier:
            return f"{self.label}: {self.total}"
        return f"{self.label}: {self.total}   [{self.breakdown}]"


def roll(count, sides, modifier=0, mode=NORMAL, rng=None):
    """Roll `count` dice with `sides` sides. `mode` only matters for a single die: advantage rolls it twice and
    keeps the higher, disadvantage keeps the lower."""
    check_roll(count, sides, modifier)
    rng = rng or _SYSTEM_RNG
    if mode in (ADVANTAGE, DISADVANTAGE) and count == 1:
        a, b = rng.randint(1, sides), rng.randint(1, sides)
        keep_first = a >= b if mode == ADVANTAGE else a <= b
        return RollResult(1, sides, modifier, [a, b], mode, dropped=1 if keep_first else 0)
    return RollResult(count, sides, modifier, [rng.randint(1, sides) for _ in range(count)])


def flip(count=1, rng=None):
    """Flip `count` coins -> a list of 'Heads' / 'Tails'."""
    if not isinstance(count, int) or not 1 <= count <= MAX_COINS:
        raise DiceError(f"Flip between 1 and {MAX_COINS} coins at a time.")
    rng = rng or _SYSTEM_RNG
    return [HEADS if rng.randint(0, 1) == 0 else TAILS for _ in range(count)]


def coin_summary(flips):
    heads = flips.count(HEADS)
    tails = len(flips) - heads
    if len(flips) == 1:
        return flips[0]
    return f"{heads} heads, {tails} tails   [{', '.join(f[0] for f in flips)}]"


class History:
    """The most recent rolls, newest first."""

    def __init__(self, limit=MAX_HISTORY):
        self.limit = limit
        self.items = []

    def add(self, text):
        self.items.insert(0, text)
        del self.items[self.limit:]

    def clear(self):
        self.items.clear()


def pip_positions(n):
    """Where the dots of a die face with `n` pips go, as (column, row) with 0, 1, 2 - or [] above 6."""
    layouts = {
        1: [(1, 1)],
        2: [(0, 0), (2, 2)],
        3: [(0, 0), (1, 1), (2, 2)],
        4: [(0, 0), (2, 0), (0, 2), (2, 2)],
        5: [(0, 0), (2, 0), (1, 1), (0, 2), (2, 2)],
        6: [(0, 0), (2, 0), (0, 1), (2, 1), (0, 2), (2, 2)],
    }
    return layouts.get(n, [])
