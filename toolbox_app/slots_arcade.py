"""The Arcade of the slot machine (36.3): four little games that play by themselves while you are away (or watch them, or play a round by hand):
the Coin pusher, Plinko, Keno and Mines. Every round pays Chips. Chips buy upgrades for the games (here) and can be cashed in for credits (a few
seconds of your income per chip). Now and then a round also drops a bigger reward: credits, Wish tickets, Fish coins, sprouts.

The games have no stake (they cannot lose you anything): the luck decides how many Chips a round pays, and every payout table is normalised so that a
round pays 1.0 x its base on average before the upgrades (so the upgrades, not the luck, decide how fast it grows). No Tk in here."""
import math
import random
import time

GAMES = ("pusher", "plinko", "keno", "mines")
NAMES = {"pusher": "Coin pusher", "plinko": "Plinko", "keno": "Keno", "mines": "Mines"}
COLORS = {"pusher": "#ffc83a", "plinko": "#5ec8ff", "keno": "#c58bff", "mines": "#ff6a6a"}
BLURB = {"pusher": "Coins drop on the shelf, the pusher shoves, and whatever falls off the edge is yours.",
         "plinko": "A ball drops through the pegs into a slot. The edges pay the most.",
         "keno": "Numbers are picked, numbers are drawn. The more you match, the more it pays.",
         "mines": "Turn over safe tiles and cash out before you hit a mine."}
INTERVAL = {"pusher": 4.0, "plinko": 3.0, "keno": 6.0, "mines": 5.0}            # seconds between two rounds
BASE_CHIPS = {"pusher": 3.0, "plinko": 3.0, "keno": 8.0, "mines": 6.0}          # what a round pays on average (before the upgrades)
CASH_SECS = 0.12                                                                 # seconds of income that one Chip is worth when you cash in
OFFLINE_CAP = 8 * 3600.0
PUSHER_COINS = 3
KENO_FIELD = 40
KENO_PICK, KENO_DRAW = 5, 10
MINES_N, MINES_TILES = 5, 25


# ---- upgrades (bought with Chips): (id, game or "all", name, max level, first price, growth, effect key, value per level, text)
UPGRADES = (
    ("g_speed", "all", "Faster everything", 10, 30, 1.9, "speed", 0.08, "Every game plays a round {p}% sooner."),
    ("g_value", "all", "Chip magnet", 12, 40, 1.85, "value", 0.15, "Every round pays {p}% more Chips."),
    ("g_luck", "all", "Lucky charm", 10, 80, 2.0, "jackpot", 0.002, "{p}% more chance of a big reward (credits, Wish tickets, Fish coins, sprouts) in every round."),
    ("g_auto", "all", "Auto cash-in", 3, 150, 6.0, "autocash", 1, "The Chips are cashed in by themselves every {v} seconds."),
    ("g_night", "all", "Night shift", 5, 300, 2.5, "night", 0.10, "While the Toolbox is closed the games still play {p}% of their rounds (up to 8 hours)."),
    ("g_cash", "all", "Better exchange", 10, 120, 2.1, "cash", 0.12, "Chips are worth {p}% more when you cash them in."),
    ("p_drop", "pusher", "More coins per drop", 8, 25, 1.9, "drops", 1, "{v} more coin on the shelf with every drop."),
    ("p_value", "pusher", "Heavy coins", 10, 30, 1.8, "gvalue", 0.25, "Coins that fall are worth {p}% more."),
    ("p_gold", "pusher", "Gold coins", 8, 60, 1.9, "gold", 0.02, "{p}% more of the coins are gold (worth 5)."),
    ("p_gem", "pusher", "Gem coins", 6, 200, 2.2, "gem", 0.005, "{p}% more of the coins are gems (worth 25)."),
    ("p_chest", "pusher", "Treasure chests", 5, 400, 2.4, "chest", 0.002, "{p}% of the coins hide a treasure chest (a big reward)."),
    ("l_balls", "plinko", "More balls", 8, 30, 1.95, "balls", 1, "{v} more ball dropped every round."),
    ("l_rows", "plinko", "More rows", 8, 50, 1.8, "rows", 1, "{v} more row of pegs (the edges pay a lot more, the middle a bit less)."),
    ("l_bounce", "plinko", "Bouncy pegs", 10, 30, 1.8, "gvalue", 0.20, "Every ball pays {p}% more."),
    ("l_lucky", "plinko", "Lucky pegs", 10, 90, 1.85, "double", 0.03, "{p}% chance that a ball pays double."),
    ("k_pick", "keno", "More numbers", 5, 60, 2.3, "picks", 1, "{v} more number on your ticket."),
    ("k_draw", "keno", "More draws", 4, 150, 2.6, "draws", 1, "{v} more number is drawn."),
    ("k_value", "keno", "Keno tickets", 10, 35, 1.8, "gvalue", 0.20, "A ticket pays {p}% more."),
    ("k_hot", "keno", "Hot numbers", 8, 100, 1.9, "hot", 0.0015, "Each of your numbers has {p}% more chance to be drawn (about 40 times that, spread over the field)."),
    ("m_detect", "mines", "Detector", 3, 120, 3.5, "detect", 1, "{v} mine less on the field."),
    ("m_greed", "mines", "Greed", 5, 80, 2.2, "greed", 1, "Cashes out after {v} more safe tile (a bigger multiplier, a bigger risk) and pays 4% more."),
    ("m_shield", "mines", "Mine shield", 5, 150, 2.2, "shield", 0.12, "{p}% chance to survive a mine (and get half)."),
    ("m_value", "mines", "Gold mine", 10, 35, 1.8, "gvalue", 0.20, "A cashed-out round pays {p}% more."),
)
UP = {u[0]: u for u in UPGRADES}
AUTOCASH_SECS = {0: None, 1: 120, 2: 60, 3: 20}


def up_cost(uid, level):
    u = UP[uid]
    return int(round(u[4] * u[5] ** level))


def up_text(uid):
    u = UP[uid]
    return u[8].format(p="%g" % round(u[7] * 100, 3), v="%g" % u[7])


# ---- payout tables (normalised: they pay 1.0 on average)
def _fair(probs, power=0.55, dead_share=0.45):
    """A payout multiplier for every outcome (index), higher for the rarer ones; the likeliest outcomes (dead_share of the probability) pay nothing. Mean = 1."""
    order = sorted(range(len(probs)), key=lambda i: -probs[i])
    pay = [0.0] * len(probs)
    acc = 0.0
    for i in order:
        if acc >= dead_share and probs[i] > 0:
            pay[i] = (1.0 / probs[i]) ** power
        acc += probs[i]
    mean = sum(p * m for p, m in zip(probs, pay))
    return [m / mean for m in pay] if mean > 0 else pay


def plinko_table(rows):
    """Multipliers for the rows + 1 slots (the edges pay the most). Mean 1."""
    probs = [math.comb(rows, k) / 2.0 ** rows for k in range(rows + 1)]
    raw = [0.25 + 3.2 * (abs(k - rows / 2.0) / (rows / 2.0)) ** 2.4 for k in range(rows + 1)]
    mean = sum(p * m for p, m in zip(probs, raw))
    return [m / mean for m in raw]


def keno_table(picks, draws):
    """Multipliers for 0..picks matches (hypergeometric odds). Mean 1."""
    n, k, d = KENO_FIELD, picks, draws
    probs = [math.comb(k, h) * math.comb(n - k, d - h) / math.comb(n, d) if 0 <= d - h <= n - k else 0.0 for h in range(k + 1)]
    return probs, _fair(probs, 0.6, 0.55)


def mines_multiplier(mines, safe):
    """Payout after `safe` safe tiles (fair odds, no house edge): 1 / P(all of them are safe)."""
    p = 1.0
    for i in range(safe):
        p *= (MINES_TILES - mines - i) / float(MINES_TILES - i)
    return 1.0 / p if p > 0 else 0.0


class Arcade:
    def __init__(self, rng=random):
        self.rng = rng
        self.unlocked = False
        self.chips = 0.0
        self.chips_total = 0.0
        self.levels = {}
        self.acc = {g: 0.0 for g in GAMES}                 # seconds since the last round of each game
        self.rounds = {g: 0 for g in GAMES}
        self.best = {g: 0.0 for g in GAMES}                # the best single round (Chips)
        self.earned = {g: 0.0 for g in GAMES}
        self.rewards = 0                                   # the big rewards found
        self.cashed = 0.0                                  # Chips cashed in
        self.cash_acc = 0.0
        self.pile = 0                                      # the coin pusher: coins on the shelf
        self.last = {}                                     # game -> what the last round looked like (for the screen)
        self.manual_at = {g: 0.0 for g in GAMES}
        self.events = []                                   # [(text, colour)] for the screen
        self.at = time.time()

    # ---- numbers
    def lv(self, uid):
        return self.levels.get(uid, 0)

    def total(self, key, game=None):
        return sum(self.lv(u[0]) * u[7] for u in UPGRADES if u[6] == key and (game is None or u[1] in ("all", game)))

    def interval(self, game, speed=0.0):
        return INTERVAL[game] / max(0.2, (1.0 + self.total("speed") + speed))

    def value_mult(self, game, power=1.0, alpha_game=0.0):
        return (1.0 + self.total("value") + self.total("gvalue", game)) * power * (1.0 + alpha_game)

    def cash_value(self, income, cash_bonus=0.0):
        """Credits for one Chip."""
        return max(0.0, income) * CASH_SECS * (1.0 + self.total("cash") + cash_bonus)

    def autocash_gap(self):
        return AUTOCASH_SECS.get(int(self.lv("g_auto")))

    # ---- the games: every function returns (chips, text, extra dict)
    def _plinko(self):
        rows = 8 + int(self.total("rows"))
        table = plinko_table(rows)
        out, slots = 0.0, []
        for _ in range(1 + int(self.total("balls"))):
            k = sum(1 for _s in range(rows) if self.rng.random() < 0.5)
            m = table[k]
            if self.rng.random() < self.total("double"):
                m *= 2.0
            slots.append(k)
            out += m
        self.last["plinko"] = {"rows": rows, "slots": slots, "table": table}
        return out, "Plinko: %d ball%s, slot %s" % (len(slots), "" if len(slots) == 1 else "s", ", ".join(str(k + 1) for k in slots)), {}

    def _keno(self):
        picks = min(10, KENO_PICK + int(self.total("picks")))
        draws = min(16, KENO_DRAW + int(self.total("draws")))
        probs, table = keno_table(picks, draws)
        mine = set(self.rng.sample(range(1, KENO_FIELD + 1), picks))
        hot = self.total("hot")
        pool = list(range(1, KENO_FIELD + 1))
        drawn = set()
        while len(drawn) < draws:
            w = [1.0 + (hot * KENO_FIELD if n in mine else 0.0) for n in pool]
            n = self.rng.choices(pool, weights=w)[0]
            drawn.add(n)
            pool.remove(n)
        hits = len(mine & drawn)
        # (the Hot numbers make a hit likelier, so they pay as if the table were the normal one: that is the gain)
        self.last["keno"] = {"mine": sorted(mine), "drawn": sorted(drawn), "hits": hits}
        return table[hits], "Keno: %d of %d" % (hits, picks), {}

    def _mines(self):
        mines = max(1, MINES_N - int(self.total("detect")))
        shown = MINES_N
        goal = min(MINES_TILES - shown - 1, 3 + int(self.total("greed")))
        tiles = list(range(MINES_TILES))
        self.rng.shuffle(tiles)
        bombs = set(tiles[:mines])
        order = tiles[mines:] + tiles[:mines]
        self.rng.shuffle(order)
        safe, boom, shielded = 0, False, False
        opened = []
        for t in order:
            if t in bombs:
                if self.rng.random() < self.total("shield") and not shielded:
                    shielded = True
                    opened.append((t, "shield"))
                    continue
                boom = True
                opened.append((t, "bomb"))
                break
            safe += 1
            opened.append((t, "gem"))
            if safe >= goal:
                break
        mult = mines_multiplier(shown, goal) * 0.97
        if boom:
            pay = 0.0
        else:
            pay = mult * (0.5 if shielded else 1.0) * (1.0 + 0.04 * self.lv("m_greed"))
        # the average of the plain game (fair odds x 0.97) is 0.97; the detector and the shield push it over 1
        self.last["mines"] = {"opened": opened, "bombs": sorted(bombs), "goal": goal, "boom": boom, "mult": pay}
        return pay, ("Mines: boom!" if boom else "Mines: cashed out at x%.1f" % pay), {}

    def _pusher(self):
        drops = PUSHER_COINS + int(self.total("drops"))
        self.pile += drops
        fall = max(0, int(round(self.pile * self.rng.uniform(0.15, 0.45))))
        if self.pile > 60:
            fall = max(fall, self.pile - 60)
        fall = min(fall, self.pile)
        self.pile -= fall
        gold, gem, chest = 0.06 + self.total("gold"), 0.01 + self.total("gem"), self.total("chest")
        chips, golds, gems, chests = 0.0, 0, 0, 0
        for _ in range(fall):
            r = self.rng.random()
            if r < gem:
                chips += 25.0
                gems += 1
            elif r < gem + gold:
                chips += 5.0
                golds += 1
            else:
                chips += 1.0
            if self.rng.random() < chest:
                chests += 1
        # (steady state: as many coins fall as are dropped, so a round pays drops x 1.5 on average, before the upgrades)
        self.last["pusher"] = {"pile": self.pile, "fell": fall, "gold": golds, "gem": gems}
        return chips / (PUSHER_COINS * 1.48), "Pusher: %d coin%s fell" % (fall, "" if fall == 1 else "s"), {"chests": chests}

    # ---- one round
    def play(self, game, income=0.0, power=1.0, alpha_game=0.0, jackpot=0.0):
        """Play a round of a game now. Returns {"game", "chips", "text", "rewards": [(kind, amount)]}."""
        fn = {"pusher": self._pusher, "plinko": self._plinko, "keno": self._keno, "mines": self._mines}[game]
        raw, text, extra = fn()
        chips = raw * BASE_CHIPS[game] * self.value_mult(game, power, alpha_game)
        self.chips += chips
        self.chips_total += chips
        self.earned[game] += chips
        self.rounds[game] += 1
        self.best[game] = max(self.best[game], chips)
        rewards = []
        chance = 0.004 + self.total("jackpot") + jackpot
        if extra.get("chests") or self.rng.random() < min(0.5, chance):
            rewards.append(self.reward())
        self.rewards += len(rewards)
        res = {"game": game, "chips": chips, "text": text, "rewards": rewards}
        self.events.append((("%s +%s chips" % (text, short(chips))), COLORS[game]))
        del self.events[:-40]
        return res

    def reward(self):
        """A big reward: (kind, size): credits (seconds of income), a Wish ticket, Fish coins (seconds of income x some), or sprouts."""
        r = self.rng.random()
        if r < 0.55:
            return ("credits", self.rng.choice((30, 60, 120, 300, 600)))
        if r < 0.70:
            return ("ticket", 1)
        if r < 0.85:
            return ("fish", self.rng.choice((40, 100, 250, 600)))
        return ("sprouts", self.rng.choice((60, 150, 400, 1000)))

    def play_manual(self, game, now, income=0.0, power=1.0, alpha_game=0.0, jackpot=0.0):
        """A round by hand (every few seconds). Returns the result or None."""
        if now - self.manual_at[game] < 1.5:
            return None
        self.manual_at[game] = now
        return self.play(game, income, power, alpha_game, jackpot)

    def tick(self, dt, income=0.0, bonus=None):
        """Let the games play for dt seconds. bonus: {"power", "speed", "jackpot", "games": {game: extra power}} from the House. Returns the finished rounds."""
        b = bonus or {}
        out = []
        if not self.unlocked:
            return out
        for g in GAMES:
            gap = self.interval(g, b.get("speed", 0.0))
            self.acc[g] += dt
            guard = 0
            while self.acc[g] >= gap and guard < 40:
                self.acc[g] -= gap
                guard += 1
                out.append(self.play(g, income, b.get("power", 1.0), (b.get("games") or {}).get(g, 0.0), b.get("jackpot", 0.0)))
            if guard >= 40:
                self.acc[g] = 0.0
        return out

    def auto_cash(self, dt, income, cash_bonus=0.0):
        """The Auto cash-in. Returns the credits (0 = nothing)."""
        gap = self.autocash_gap()
        if not gap:
            return 0
        self.cash_acc += dt
        if self.cash_acc < gap:
            return 0
        self.cash_acc = 0.0
        return self.cash_in(income, cash_bonus)

    def cash_in(self, income, cash_bonus=0.0):
        """Chips -> credits. Returns the credits."""
        n = int(self.chips)
        if n <= 0:
            return 0
        credits = int(n * self.cash_value(income, cash_bonus))
        if credits <= 0:
            return 0
        self.chips -= n
        self.cashed += n
        return credits

    def catch_up(self, secs, income=0.0, bonus=None):
        """The Toolbox was closed: the games played some rounds (night shift). Returns the Chips made."""
        share = min(1.0, self.total("night"))
        secs = max(0.0, min(float(secs), OFFLINE_CAP)) * share
        if secs <= 0 or not self.unlocked:
            return 0.0
        before = self.chips
        b = bonus or {}
        for g in GAMES:
            n = int(secs / self.interval(g, b.get("speed", 0.0)))
            for _ in range(min(n, 300)):
                self.play(g, income, b.get("power", 1.0), (b.get("games") or {}).get(g, 0.0), b.get("jackpot", 0.0))
            if n > 300:                                                    # (a long time: the rest is counted by its average, not played)
                avg = self.earned[g] / max(1, self.rounds[g])
                extra = avg * (n - 300)
                self.chips += extra
                self.chips_total += extra
                self.earned[g] += extra
        self.events = self.events[-10:]
        return self.chips - before

    # ---- buying
    def can_buy(self, uid):
        u = UP.get(uid)
        return u is not None and self.lv(uid) < u[3] and self.chips >= up_cost(uid, self.lv(uid))

    def buy(self, uid):
        if not self.can_buy(uid):
            return None
        c = up_cost(uid, self.lv(uid))
        self.chips -= c
        self.levels[uid] = self.lv(uid) + 1
        return c

    # ---- saving
    def to_dict(self):
        return {"unlocked": self.unlocked, "chips": self.chips, "chips_total": self.chips_total, "levels": dict(self.levels), "rounds": dict(self.rounds),
                "best": dict(self.best), "earned": dict(self.earned), "rewards": self.rewards, "cashed": self.cashed, "pile": self.pile, "at": time.time()}

    def load(self, d):
        if not isinstance(d, dict):
            return

        def num(v, top=1e30):
            return max(0.0, min(top, float(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else 0.0
        self.unlocked = d.get("unlocked") is True or self.unlocked
        self.chips, self.chips_total = num(d.get("chips")), max(num(d.get("chips_total")), num(d.get("chips")))
        lv = d.get("levels")
        self.levels = {k: int(min(UP[k][3], num(v, 99))) for k, v in lv.items() if k in UP and num(v, 99) > 0} if isinstance(lv, dict) else {}
        for key, dest in (("rounds", self.rounds), ("best", self.best), ("earned", self.earned)):
            t = d.get(key)
            for g in GAMES:
                dest[g] = (int(num(t.get(g), 1e12)) if key == "rounds" else num(t.get(g))) if isinstance(t, dict) else (0 if key == "rounds" else 0.0)
        self.rewards, self.cashed, self.pile = int(num(d.get("rewards"), 1e12)), num(d.get("cashed")), int(num(d.get("pile"), 200))
        at = d.get("at")
        self.at = at if isinstance(at, (int, float)) and not isinstance(at, bool) else time.time()


def short(v):
    v = float(v)
    for lim, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(v) >= lim:
            return "%.1f%s" % (v / lim, suf)
    return "%d" % round(v) if v >= 10 else "%.1f" % v
