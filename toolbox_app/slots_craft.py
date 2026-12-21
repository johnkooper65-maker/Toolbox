"""Crafting for the slot machine (36.2): trinkets built from garden materials. No tkinter in here.

The Workbench node of the Crafting branch (it grows out of the Greenhouse) opens the Crafting page. 30 trinkets in five rarities, every one with its own
effect (some come with a price to pay). Three of them can be worn at a time. A trinket is made once; it takes time, garden materials and, for the epic
and legendary ones, Fish coins. Later nodes of the branch open the rarer trinkets, make crafting faster and cheaper and make worn trinkets stronger."""
import time

from toolbox_app import slots_garden as sg

MAX_WORN = 3
TIER_NAMES = {1: "Common", 2: "Uncommon", 3: "Rare", 4: "Epic", 5: "Legendary"}
TIER_COLORS = {1: "#c8d0dc", 2: "#7dff8a", 3: "#5ec8ff", 4: "#c58bff", 5: "#ffb23a"}
CRAFT_SECONDS = {1: 60, 2: 240, 3: 900, 4: 2700, 5: 7200}          # at normal speed
CRAFT_COINS = {1: 0, 2: 0, 3: 0, 4: 1500, 5: 15000}                # Fish coins (epic and legendary trinkets)
MAIN_COUNT = {1: 3, 2: 4, 3: 5, 4: 5, 5: 6}                        # garden materials of the trinket's own tier
SIDE_COUNT = {1: 2, 2: 2, 3: 3, 4: 3, 5: 4}                        # and of the tier below
OFFLINE_CAP = 12 * 3600

# (id, name, tier, icon kind, colour, {effect key: value}, what it does)
# The effect keys are the ones of slots_upgrades.bonus() and prestige_bonus(); a negative value is the price of the trinket (it is not made stronger).
TRINKETS = (
    ("lucky_penny", "Lucky penny", 1, "coin", "#e8b93a", {"win_pct": 0.04}, "Every win pays 4% more."),
    ("copper_ring", "Copper ring", 1, "ring", "#d9824a", {"income_pct": 0.05}, "Income +5%."),
    ("rabbit_foot", "Rabbit's foot", 1, "paw", "#c8b8a8", {"lucky": 0.03}, "3% more chance to double a win."),
    ("piggy_charm", "Piggy charm", 1, "pig", "#ff9ac8", {"interest": 0.00005}, "Interest: +0.005% of your credits a second."),
    ("cherry_pit", "Cherry pit", 1, "seed", "#d62828", {"cherry": 2}, "Two cherries pay 2 times more."),
    ("pocket_watch", "Pocket watch", 1, "watch", "#e0e0f0", {"pu_time": 0.15}, "Power-ups last 15% longer."),
    ("silver_clover", "Silver clover", 2, "clover", "#dfe6f2", {"sym_fruit": 0.15}, "Clovers, oranges, lemons and cherries pay 15% more."),
    ("bell_clapper", "Bell clapper", 2, "bell", "#f5c542", {"sym_bell": 0.25}, "Bells pay 25% more."),
    ("loaded_die", "Loaded die", 2, "die", "#ffffff", {"pity_early": 1}, "The soft pity luck boost starts after one dead spin instead of two."),
    ("coupon_book", "Coupon book", 2, "book", "#7bd88f", {"discount": 0.05}, "Every upgrade costs 5% less."),
    ("safety_net", "Safety net", 2, "net", "#9ad0ff", {"cashback": 0.04}, "4% more of a lost bet comes back."),
    ("brass_compass", "Brass compass", 2, "compass", "#d8a040", {"pu_rate": 0.20}, "Power-up orbs show up 20% more often."),
    ("gold_tooth", "Gold tooth", 3, "tooth", "#ffd23f", {"sym_seven": 0.30}, "Sevens pay 30% more."),
    ("magnet_ring", "Magnet ring", 3, "magnet", "#e03a4a", {"token_pct": 0.10}, "Ascending gives 10% more Clover tokens."),
    ("sand_timer", "Sand timer", 3, "hourglass", "#e8d090", {"offline_pct": 0.25}, "Income while the Toolbox is closed +25%."),
    ("combo_cube", "Combo cube", 3, "cube", "#ff7ad9", {"combo": 0.04}, "Two or more winning patterns in one spin: the whole spin pays 4% more."),
    ("green_glove", "Green glove", 3, "glove", "#5fbf5a", {"garden_speed": 0.25, "garden_yield": 0.15}, "The garden grows 25% faster and harvests are 15% bigger."),
    ("anglers_hook", "Angler's hook", 3, "hook", "#4aa3ff", {"fish_luck": 0.30, "fish_coin": 0.20}, "Rare fish are 30% more likely and fish sell for 20% more."),
    ("bankers_pen", "Banker's pen", 3, "pen", "#a0a8c0", {"loan_ease": 0.30}, "Loans: 30% more spins to pay back, and less interest."),
    ("diamond_eye", "Diamond eye", 4, "eye", "#aef0ff", {"sym_diamond": 0.50}, "Diamonds pay 50% more."),
    ("jackpot_jar", "Jackpot jar", 4, "jar", "#ffe14a", {"jackpot": 0.015}, "1.5% more chance that a win pays 5 times as much."),
    ("orb_whistle", "Orb whistle", 4, "whistle", "#ffb020", {"pu_power": 0.30}, "Power-ups are 30% stronger."),
    ("high_rollers_chip", "High roller's chip", 4, "chip", "#c8202f", {"betshare": 0.25, "jackpot": 0.005}, "You can bet 25% more of your credits, and a win has 0.5% more chance to pay 5 times as much."),
    ("phoenix_feather", "Phoenix feather", 4, "feather", "#ff7a2a", {"refund": 0.04, "comeback": 0.01}, "Every bet gives 4% back, and every lost spin in a row adds 1% to your next win."),
    ("collectors_lens", "Collector's lens", 4, "lens", "#d0b0ff", {"collector": 0.0008}, "Income +0.08% for every upgrade you own."),
    ("midas_glove", "Midas glove", 5, "glove", "#ffd23f", {"win_pct": 0.30, "income_pct": -0.10}, "Every win pays 30% more, but your income is 10% lower."),
    ("chrono_locket", "Chrono locket", 5, "locket", "#8ad0ff", {"free_spin": 0.02, "pu_time": 0.25}, "2% chance that a spin costs nothing, and power-ups last 25% longer."),
    ("void_heart", "Void heart", 5, "heart", "#8a4cff", {"income_pct": 0.60, "pity_pct": -0.50}, "Income +60%, but the soft pity luck boost is 50% weaker."),
    ("fate_dice", "Fate dice", 5, "dice2", "#ff6bd0", {"pity_early": 1, "pity_pct": 0.50, "streak": 0.01}, "The luck boost starts after one dead spin and is 50% stronger, and every win in a row adds 1% to the next."),
    ("clover_crown", "Crown of clover", 5, "crown", "#7dff8a", {"token_pct": 0.25, "win_pct": 0.10, "per_ascension": 0.005}, "10% more on every win, 25% more Clover tokens, and income +0.5% for every ascension."),
)
TRINKET = {t[0]: t for t in TRINKETS}
IDS = tuple(t[0] for t in TRINKETS)
INDEX = {tid: i for i, tid in enumerate(IDS)}


def tier_of(tid):
    return TRINKET[tid][2]


def effects_of(tid, power=0.0):
    """The effects of a trinket worn with `power` (0.25 = 25% stronger; a price stays as it is)."""
    return {k: (v * (1.0 + power) if v > 0 else v) for k, v in TRINKET[tid][5].items()}


def recipe(tid):
    """{"mats": {crop id: count}, "coins": Fish coins} to craft a trinket (before the savings of the Spare parts node)."""
    i = INDEX[tid]
    t = tier_of(tid)
    ids = sg.by_tier(t)
    main = ids[(i * 5 + 1) % len(ids)]
    low = sg.by_tier(max(1, t - 1))
    side = low[(i * 3 + 2) % len(low)]
    if side == main:
        side = low[(low.index(side) + 1) % len(low)]
    return {"mats": {main: MAIN_COUNT[t], side: SIDE_COUNT[t]}, "coins": CRAFT_COINS[t]}


def cost_of(tid, save=0.0):
    """The recipe with `save` (0.15 = 15% fewer materials) taken off the materials (never under 1 of each)."""
    r = recipe(tid)
    return {"mats": {c: max(1, int(round(n * (1.0 - save)))) for c, n in r["mats"].items()}, "coins": r["coins"]}


def seconds_of(tid, speed=0.0):
    return CRAFT_SECONDS[tier_of(tid)] / (1.0 + speed)


def text_of(tid):
    return TRINKET[tid][6]


class Crafting:
    def __init__(self):
        self.unlocked = False                        # the Workbench was bought once (kept for ever, like the garden)
        self.crafted = set()
        self.worn = []                               # the ids of the trinkets that are worn (at most MAX_WORN)
        self.job = None                              # None or {"id", "left", "total"}
        self.events = []                             # strings for the screen
        self.made = 0

    # ---- what the prestige web allows
    def tier_open(self, tid, craft_tier):
        return tier_of(tid) <= craft_tier

    def can_start(self, tid, craft_tier, garden, fish, save=0.0):
        """Everything is there: the trinket is not made yet, nothing else is being made, its rarity is open, and the materials and Fish coins are in the stock."""
        if tid not in TRINKET or tid in self.crafted or self.job is not None or not self.tier_open(tid, craft_tier):
            return False
        c = cost_of(tid, save)
        return garden.has(c["mats"]) and (fish is None or fish.coins >= c["coins"]) and (fish is not None or c["coins"] == 0)

    def start(self, tid, craft_tier, garden, fish, speed=0.0, save=0.0):
        if not self.can_start(tid, craft_tier, garden, fish, save):
            return False
        c = cost_of(tid, save)
        garden.spend(c["mats"])
        if c["coins"] and fish is not None:
            fish.coins -= c["coins"]
        secs = seconds_of(tid, speed)
        self.job = {"id": tid, "left": secs, "total": secs}
        return True

    def tick(self, dt, speed=0.0):
        """Let the job go on. Returns the id of a trinket that was finished now (or None)."""
        if self.job is None:
            return None
        self.job["left"] -= dt
        if self.job["left"] <= 0:
            tid = self.job["id"]
            self.job = None
            self.crafted.add(tid)
            self.made += 1
            if len(self.worn) < MAX_WORN:
                self.worn.append(tid)                # (the first ones are put on by themselves)
            self.events.append("Crafted: %s" % TRINKET[tid][1])
            return tid
        return None

    def catch_up(self, secs):
        secs = max(0.0, min(float(secs), OFFLINE_CAP))
        return self.tick(secs) if secs > 0 else None

    def progress(self):
        return 0.0 if self.job is None else max(0.0, min(1.0, 1.0 - self.job["left"] / max(1e-6, self.job["total"])))

    # ---- wearing
    def wear(self, tid):
        """Put a trinket on. Returns True when it is worn now (false when the three places are taken, or it is not made yet)."""
        if tid not in self.crafted or tid in self.worn or len(self.worn) >= MAX_WORN:
            return False
        self.worn.append(tid)
        return True

    def remove(self, tid):
        if tid in self.worn:
            self.worn.remove(tid)
            return True
        return False

    def swap(self, old, new):
        """Take `old` off and put `new` on in its place."""
        if old in self.worn and new in self.crafted and new not in self.worn:
            self.worn[self.worn.index(old)] = new
            return True
        return False

    def bonus(self, power=0.0):
        """The effects of everything that is worn, added up: {key: value}."""
        out = {}
        for tid in self.worn:
            for k, v in effects_of(tid, power).items():
                out[k] = out.get(k, 0.0) + v
        return out

    # ---- saving
    def to_dict(self):
        return {"unlocked": self.unlocked, "crafted": sorted(self.crafted), "worn": list(self.worn), "job": dict(self.job) if self.job else None,
                "made": self.made, "at": time.time()}

    def load(self, data):
        if not isinstance(data, dict):
            return
        self.unlocked = data.get("unlocked") is True
        c = data.get("crafted")
        self.crafted = {x for x in c if x in TRINKET} if isinstance(c, list) else set()
        w = data.get("worn")
        self.worn = []
        if isinstance(w, list):
            for x in w:
                if x in self.crafted and x not in self.worn and len(self.worn) < MAX_WORN:
                    self.worn.append(x)
        j = data.get("job")
        self.job = None
        if isinstance(j, dict) and j.get("id") in TRINKET and j["id"] not in self.crafted:
            tot = j.get("total", seconds_of(j["id"]))
            left = j.get("left", tot)
            ok = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v == v
            tot = float(tot) if ok(tot) and tot > 0 else seconds_of(j["id"])
            left = float(left) if ok(left) else tot
            self.job = {"id": j["id"], "left": max(0.0, min(tot, left)), "total": tot}
        m = data.get("made", 0)
        self.made = max(0, int(m)) if isinstance(m, (int, float)) and not isinstance(m, bool) and m == m else 0
