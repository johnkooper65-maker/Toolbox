"""The House (36.3): a prestige line in the style of the Roblox tycoons. You buy Bricks with credits, and every brick makes your income a bit bigger.
The price of a brick goes up exponentially. When the house is big enough you Renovate: the bricks go (and the price starts from the beginning), you get
Alpha coins for them. Alpha coins are never lost. You spend them on the Alpha tree: more power for the four Arcade games, more Alpha, cheaper
bricks, a lot of income (those cost a lot) and cosmetics for the Toolbox and the slot machine. No Tk in here."""
import math

BRICK_BASE = 5e5                     # credits for the first brick
BRICK_GROWTH = 1.32                  # every brick costs this much more than the one before
BRICK_INCOME = 0.02                  # every brick: income +2% (a Renovation resets them)
FLOOR = 10                           # bricks in a floor (the picture grows a floor at a time)
MIN_BRICKS = 20                      # the fewest bricks that a Renovation needs
ALPHA_EXP = 1.35
UNLOCK_TOKENS = 25                   # Clover tokens earned in all that open the House


def brick_cost(n, cheaper=0.0):
    """Credits for the next brick when n are built."""
    return BRICK_BASE * BRICK_GROWTH ** n * max(0.25, 1.0 - cheaper)


def bricks_affordable(credits, n, cheaper=0.0, cap=10 ** 5):
    """(how many bricks credits can buy in a row, what they cost) starting at n bricks."""
    k, total = 0, 0.0
    while k < cap:
        c = brick_cost(n + k, cheaper)
        if total + c > credits:
            break
        total += c
        k += 1
    return k, total


# ---- the Alpha tree: (id, group, name, max level, first price in Alpha coins, price growth, effect key, value per level, text)
TREE = (
    # the Arcade
    ("a_power", "Arcade", "Arcade power", 20, 2, 1.45, "game_power", 0.25, "Every Arcade game pays {p}% more Chips."),
    ("a_speed", "Arcade", "Arcade speed", 15, 3, 1.5, "game_speed", 0.10, "Every Arcade game plays {p}% faster."),
    ("a_jack", "Arcade", "Big reward hunter", 10, 5, 1.6, "game_jackpot", 0.003, "{p}% more chance of a big reward in every Arcade round."),
    ("a_cash", "Arcade", "Chip banker", 15, 4, 1.5, "game_cash", 0.15, "Chips are worth {p}% more when cashed in."),
    ("a_pusher", "Arcade", "Pusher boost", 10, 3, 1.5, "g_pusher", 0.30, "The Coin pusher pays {p}% more."),
    ("a_plinko", "Arcade", "Plinko boost", 10, 3, 1.5, "g_plinko", 0.30, "Plinko pays {p}% more."),
    ("a_keno", "Arcade", "Keno boost", 10, 3, 1.5, "g_keno", 0.30, "Keno pays {p}% more."),
    ("a_mines", "Arcade", "Mines boost", 10, 3, 1.5, "g_mines", 0.30, "Mines pays {p}% more."),
    # the House
    ("h_gain", "House", "Alpha magnet", 20, 2, 1.5, "alpha_gain", 0.20, "A Renovation gives {p}% more Alpha coins."),
    ("h_cheap", "House", "Cheaper bricks", 15, 3, 1.5, "brick_cheap", 0.04, "Bricks cost {p}% less (up to 75% in all)."),
    ("h_mortar", "House", "Mortar", 20, 3, 1.45, "brick_power", 0.005, "Every brick makes the income {p}% bigger (on top of the 2%)."),
    ("h_found", "House", "Foundation", 10, 6, 1.6, "start_bricks", 5, "A new house starts with {v} bricks already built."),
    ("h_auto", "House", "Bricklayer", 3, 20, 5.0, "autobuild", 1, "A bricklayer buys bricks for you, as often as the credits allow (level 1: one brick at a time, then 5, then 25)."),
    # a lot of income (these are dear)
    ("c_roof1", "Income", "Gold-plated roof I", 1, 25, 1.0, "income", 1.0, "Income +100%."),
    ("c_roof2", "Income", "Gold-plated roof II", 1, 250, 1.0, "income", 2.0, "Income +200%."),
    ("c_roof3", "Income", "Gold-plated roof III", 1, 2500, 1.0, "income", 4.0, "Income +400%."),
    ("c_roof4", "Income", "Gold-plated roof IV", 1, 25000, 1.0, "income", 9.0, "Income +900%."),
    ("c_roof5", "Income", "Platinum roof", 1, 250000, 1.0, "income", 24.0, "Income +2,400%."),
    ("c_roof6", "Income", "Diamond roof", 1, 2.5e6, 1.0, "income", 99.0, "Income +9,900%."),
    ("c_roof7", "Income", "Cosmic roof", 1, 2.5e7, 1.0, "income", 499.0, "Income +49,900%."),
    ("c_roof8", "Income", "Roof of the world", 1, 2.5e8, 1.0, "income", 2499.0, "Income +249,900%."),
)
TREE_BY_ID = {t[0]: t for t in TREE}
GROUPS = ("Arcade", "House", "Income", "Cosmetics")


# ---- cosmetics (Alpha coins): id -> (name, price, what it is, unlock id for slots_meta.UNLOCKS / skin id)
COSMETICS = (
    ("cos_skin_brick", "Brickwork machine skin", 20, "A slot machine skin: red bricks and white mortar.", "skin:brick"),
    ("cos_skin_alpha", "Alpha machine skin", 120, "A slot machine skin in the colours of the Alpha coin.", "skin:alpha"),
    ("cos_trail_alpha", "Alpha sparks cursor trail", 40, "Little alphas follow your mouse in the whole Toolbox.", "su_trail_alpha"),
    ("cos_trail_brick", "Brick dust cursor trail", 15, "Red dust follows your mouse in the whole Toolbox.", "su_trail_brick"),
    ("cos_scheme_brick", "Brick colours for the Toolbox", 30, "A warm brick-red colour scheme for the whole Toolbox.", "su_scheme_brick"),
    ("cos_scheme_alpha", "Alpha colours for the Toolbox", 200, "A deep gold colour scheme for the whole Toolbox.", "su_scheme_alpha"),
    ("cos_felt_brick", "Brickwork felt for the card games", 25, "A table colour for the card games.", "su_felt_brick"),
    ("cos_back_alpha", "Alpha card back", 60, "A card back for the card games.", "su_back_alpha"),
)
COSMETIC_BY_ID = {c[0]: c for c in COSMETICS}


def tree_cost(tid, level):
    t = TREE_BY_ID[tid]
    return max(1, int(round(t[4] * t[5] ** level)))


def tree_text(tid):
    t = TREE_BY_ID[tid]
    return t[8].format(p="%g" % round(t[7] * 100, 3), v="%g" % t[7])


class House:
    def __init__(self):
        self.unlocked = False
        self.bricks = 0
        self.bricks_total = 0
        self.best_bricks = 0
        self.alpha = 0
        self.alpha_total = 0
        self.renovations = 0
        self.levels = {}                                   # Alpha tree id -> level
        self.cosmetics = set()
        self.build_acc = 0.0

    # ---- numbers
    def lv(self, tid):
        return self.levels.get(tid, 0)

    def total(self, key):
        return sum(self.lv(t[0]) * t[7] for t in TREE if t[6] == key)

    def cheaper(self):
        return min(0.75, self.total("brick_cheap"))

    def cost(self, extra=0):
        return brick_cost(self.bricks + extra, self.cheaper())

    def income_mult(self):
        """What the House does to the income (x)."""
        return (1.0 + (BRICK_INCOME + self.total("brick_power")) * self.bricks) * (1.0 + self.total("income"))

    def floors(self):
        return self.bricks // FLOOR

    def alpha_gain(self):
        if self.bricks < MIN_BRICKS:
            return 0
        return max(1, int((self.bricks / float(MIN_BRICKS)) ** ALPHA_EXP * (1.0 + self.total("alpha_gain"))))

    def arcade_bonus(self):
        """What the Alpha tree gives the Arcade: {"power", "speed", "jackpot", "games": {game: extra}, "cash"}."""
        return {"power": 1.0 + self.total("game_power"), "speed": self.total("game_speed"), "jackpot": self.total("game_jackpot"), "cash": self.total("game_cash"),
                "games": {g: self.total("g_" + g) for g in ("pusher", "plinko", "keno", "mines")}}

    # ---- bricks
    def can_build(self, credits, n=1):
        k, total = bricks_affordable(credits, self.bricks, self.cheaper(), n)
        return k >= n

    def build(self, credits, n=1):
        """Buy up to n bricks (n = 0: as many as the credits allow). Returns (bricks bought, credits spent)."""
        cap = n if n > 0 else 10 ** 5
        k, total = bricks_affordable(credits, self.bricks, self.cheaper(), cap)
        if k <= 0:
            return 0, 0.0
        self.bricks += k
        self.bricks_total += k
        self.best_bricks = max(self.best_bricks, self.bricks)
        return k, total

    def autobuild_count(self):
        return {0: 0, 1: 1, 2: 5, 3: 25}.get(self.lv("h_auto"), 0)

    # ---- renovating
    def can_renovate(self):
        return self.bricks >= MIN_BRICKS

    def renovate(self):
        """Start the house again for Alpha coins. Returns the coins."""
        g = self.alpha_gain()
        if g <= 0:
            return 0
        self.alpha += g
        self.alpha_total += g
        self.renovations += 1
        self.bricks = int(self.total("start_bricks"))
        return g

    # ---- the Alpha tree
    def can_buy(self, tid):
        t = TREE_BY_ID.get(tid)
        return t is not None and self.lv(tid) < t[3] and self.alpha >= tree_cost(tid, self.lv(tid))

    def buy(self, tid):
        if not self.can_buy(tid):
            return None
        c = tree_cost(tid, self.lv(tid))
        self.alpha -= c
        self.levels[tid] = self.lv(tid) + 1
        if tid == "h_found" and self.bricks < int(self.total("start_bricks")):
            self.bricks = int(self.total("start_bricks"))
        return c

    def can_buy_cosmetic(self, cid):
        c = COSMETIC_BY_ID.get(cid)
        return c is not None and cid not in self.cosmetics and self.alpha >= c[2]

    def buy_cosmetic(self, cid):
        if not self.can_buy_cosmetic(cid):
            return None
        self.alpha -= COSMETIC_BY_ID[cid][2]
        self.cosmetics.add(cid)
        return COSMETIC_BY_ID[cid][2]

    def cosmetic_ids(self):
        """The unlock ids (slots_meta) of the cosmetics that were bought."""
        return {COSMETIC_BY_ID[c][4] for c in self.cosmetics if c in COSMETIC_BY_ID}

    # ---- saving
    def to_dict(self):
        return {"unlocked": self.unlocked, "bricks": self.bricks, "bricks_total": self.bricks_total, "best_bricks": self.best_bricks, "alpha": self.alpha,
                "alpha_total": self.alpha_total, "renovations": self.renovations, "levels": dict(self.levels), "cosmetics": sorted(self.cosmetics)}

    def load(self, d):
        if not isinstance(d, dict):
            return

        def num(v, top=10 ** 15):
            return max(0, min(top, int(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf") else 0
        self.unlocked = d.get("unlocked") is True or self.unlocked
        self.bricks, self.bricks_total, self.best_bricks = num(d.get("bricks"), 10 ** 5), num(d.get("bricks_total")), num(d.get("best_bricks"), 10 ** 5)
        self.best_bricks = max(self.best_bricks, self.bricks)
        self.alpha, self.alpha_total, self.renovations = num(d.get("alpha")), max(num(d.get("alpha_total")), num(d.get("alpha"))), num(d.get("renovations"))
        lv = d.get("levels")
        self.levels = {k: min(TREE_BY_ID[k][3], num(v, 99)) for k, v in lv.items() if k in TREE_BY_ID and num(v, 99) > 0} if isinstance(lv, dict) else {}
        cs = d.get("cosmetics")
        self.cosmetics = {c for c in cs if isinstance(c, str) and c in COSMETIC_BY_ID} if isinstance(cs, list) else set()
