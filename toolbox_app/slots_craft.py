"""Crafting for the slot machine (36.2): trinkets built from garden materials. No tkinter in here.

The Workbench node of the Crafting branch (it grows out of the Greenhouse) opens the Crafting page. 30 trinkets in five rarities, every one with its own
effect (some come with a price to pay). Three of them can be worn at a time. A trinket is made once; it takes time, garden materials and, for the epic
and legendary ones, Fish coins. Later nodes of the branch open the rarer trinkets, make crafting faster and cheaper and make worn trinkets stronger."""
import time

from toolbox_app import slots_garden as sg

MAX_WORN = 3                                                       # places for worn trinkets at the start (36.3: the Artisan arm of the prestige web gives two more)
WORN_CAP = 5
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
OLD_TRINKETS = 30                                                  # the first 30 keep the garden materials they always needed (36.3 added 20 more)
TRINKETS = TRINKETS + (
    ("tip_cup", "Tip cup", 1, "jar", "#d9a066", {"lose_secs": 0.25}, "A spin that wins nothing still pays 0.25 seconds of your income."),
    ("gardeners_thimble", "Gardener's thimble", 1, "ring", "#7bd66b", {"garden_mut": 0.02}, "Harvests have 2% more chance of a seed of a rarer crop."),
    ("fishing_float", "Fishing float", 1, "net", "#6fc0ff", {"fish_speed": 0.05}, "Fish bite 5% sooner."),
    ("ticket_stub", "Ticket stub", 1, "book", "#ff9ad0", {"gacha_ticket": 0.10}, "Wish tickets turn up 10% more often."),
    ("salty_nut", "Salty bar nut", 2, "seed", "#c8a070", {"bar_secs": 0.5}, "Every winning pattern of BARs also pays 0.5 seconds of your income."),
    ("minnow_charm", "Minnow charm", 2, "hook", "#9ad0ff", {"fish_market": 0.05, "fish_coin": 0.05}, "Stocks sell for 5% more and fish sell for 5% more."),
    ("mossy_stone", "Mossy stone", 2, "cube", "#7ab870", {"garden_speed": 0.15}, "The garden grows 15% faster."),
    ("grease_pot", "Grease pot", 2, "jar", "#a0a0b0", {"craft_speed": 0.15}, "Crafting is 15% faster."),
    ("free_pass", "Free pass", 2, "pen", "#e8d070", {"free_win": 0.10}, "Wins from free spins pay 10% more."),
    ("diamond_dust", "Diamond dust", 3, "lens", "#aef0ff", {"diamond_secs": 1.0}, "Every winning pattern of diamonds also pays 1 second of your income."),
    ("iron_horseshoe", "Iron horseshoe", 3, "magnet", "#c0c8d8", {"big_win": 0.10, "win_pct": 0.03}, "Wins of 25 times the bet or more pay 10% more, and every win pays 3% more."),
    ("lucky_sock", "Lucky sock", 3, "glove", "#e8e0c0", {"fish_luck": 0.20, "fish_speed": 0.10}, "Rare fish are 20% more likely and fish bite 10% sooner."),
    ("seed_pouch", "Seed pouch", 3, "jar", "#c8a060", {"garden_mut": 0.05, "garden_yield": 0.10}, "Harvests are 10% bigger and have 5% more chance of a rarer seed."),
    ("tiny_anvil", "Tiny anvil", 3, "cube", "#8a96a6", {"craft_save": 0.10, "craft_speed": 0.10}, "Crafting uses 10% fewer materials and is 10% faster."),
    ("gamblers_gambit", "Gambler's gambit", 4, "coin", "#ff6b6b", {"lucky_mult": 0.5, "lucky": 0.03}, "A lucky double pays 50% more than double, and has 3% more chance to happen."),
    ("wishing_wand", "Wishing wand", 4, "feather", "#ffe08a", {"gacha_ticket": 0.35}, "Wish tickets turn up 35% more often."),
    ("captains_compass", "Captain's compass", 4, "compass", "#4aa3ff", {"fish_coin": 0.35, "fish_luck": 0.20, "fish_speed": 0.10}, "Fish sell for 35% more, rare fish are 20% more likely and fish bite 10% sooner."),
    ("greenhouse_lantern", "Greenhouse lantern", 4, "lens", "#9aff9a", {"garden_speed": 0.30, "garden_yield": 0.20, "garden_mut": 0.06}, "The garden grows 30% faster, harvests are 20% bigger and have 6% more chance of a rarer seed."),
    ("chaos_orb", "Chaos orb", 5, "eye", "#ff4aa0", {"big_win": 0.40, "jackpot": 0.01, "pity_pct": -0.30}, "Wins of 25 times the bet or more pay 40% more, and a win has 1% more chance to pay 5 times as much, but the soft pity luck boost is 30% weaker."),
    ("tycoons_ledger", "Tycoon's ledger", 5, "book", "#ffd23f", {"collector": 0.0012, "industry": 0.003, "discount": -0.05}, "Income +0.12% for every upgrade you own and +0.3% for every generator, but upgrades cost 5% more."),
)
TRINKETS = TRINKETS + (
    ("brass_knuckle", "Brass knuckle", 1, "glove", "#d0b060", {"big_win": 0.08}, "Wins of 25 times the bet or more pay 8% more."),
    ("wheat_sheaf", "Wheat sheaf", 1, "seed", "#e8d070", {"garden_yield": 0.08}, "Harvests are 8% bigger."),
    ("old_bobber", "Old bobber", 1, "net", "#ff8a6a", {"fish_coin": 0.08}, "Fish sell for 8% more."),
    ("brass_watch", "Brass watch", 1, "watch", "#c0c8d8", {"income_pct": 0.06}, "Income +6%."),
    ("snow_globe", "Snow globe", 2, "lens", "#bfe8ff", {"garden_speed": 0.12, "garden_yield": 0.06}, "The garden grows 12% faster and harvests are 6% bigger."),
    ("harbour_bell", "Harbour bell", 2, "bell", "#ffd070", {"fish_auto": 0.15}, "The auto-fisher is 15% faster."),
    ("wish_whistle", "Wish whistle", 2, "whistle", "#ff9ad0", {"gacha_ticket": 0.18}, "Wish tickets turn up 18% more often."),
    ("tinkers_tape", "Tinker's tape", 2, "pen", "#a0a0b0", {"craft_save": 0.04, "craft_speed": 0.08}, "Trinkets need 4% fewer materials and crafting is 8% faster."),
    ("golden_molar", "Golden molar", 3, "tooth", "#ffd23f", {"jackpot_mult": 0.5, "lucky_mult": 0.1}, "Jackpots pay half a bet more, lucky doubles pay 10% more."),
    ("tide_chart", "Tide chart", 3, "book", "#7ad0ff", {"fish_luck": 0.20, "fish_offline": 0.10}, "Rare fish are 20% likelier and the night net catches 10% more."),
    ("scarecrows_hat", "Scarecrow's hat", 3, "crown", "#d0a060", {"garden_mut": 0.05, "garden_speed": 0.10}, "Rarer seeds 5% likelier and the garden grows 10% faster."),
    ("loaded_dice", "Loaded dice", 3, "die", "#ff6a6a", {"free_win": 0.20, "win_pct": 0.04}, "Free spins pay 20% more and every win pays 4% more."),
    ("vault_key", "Vault key", 4, "locket", "#ffe14a", {"interest": 0.00005, "token_pct": 0.05}, "A little interest every second and 5% more Clover tokens."),
    ("kraken_tooth", "Kraken tooth", 4, "tooth", "#8a6aff", {"fish_coin": 0.30, "fish_auto": 0.20}, "Fish sell for 30% more and the auto-fisher is 20% faster."),
    ("golden_trowel", "Golden trowel", 4, "pen", "#ffd23f", {"garden_yield": 0.30, "garden_speed": 0.15}, "Harvests are 30% bigger and the garden grows 15% faster."),
    ("orb_lamp", "Orb lamp", 4, "lens", "#ff9a60", {"pu_rate": 0.25, "pu_time": 0.15}, "Power-ups show up 25% more often and last 15% longer."),
    ("mint_press", "Mint press", 5, "coin", "#ffd23f", {"income_pct": 0.50, "win_pct": 0.05}, "Income +50% and every win pays 5% more."),
    ("worlds_seed", "World's seed", 5, "seed", "#3adf8a", {"garden_yield": 0.50, "garden_mut": 0.10, "garden_speed": 0.20}, "Harvests are 50% bigger, rarer seeds 10% likelier and the garden grows 20% faster."),
    ("abyss_lantern", "Abyss lantern", 5, "lens", "#4aa3ff", {"fish_luck": 0.50, "fish_coin": 0.25, "fish_offline": 0.20}, "Rare fish are 50% likelier, fish sell for 25% more and the night net catches 20% more."),
    ("fortunes_wheel", "Fortune's wheel", 5, "chip", "#ff4aa0", {"big_win": 0.30, "jackpot": 0.01, "lucky": 0.02}, "Big wins pay 30% more, jackpots and lucky doubles come a little more often."),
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
    ids = sg.by_tier(t) if i >= OLD_TRINKETS else sg.by_tier_base(t)
    main = ids[(i * 5 + 1) % len(ids)]
    low = sg.by_tier(max(1, t - 1)) if i >= OLD_TRINKETS else sg.by_tier_base(max(1, t - 1))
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
        self.worn = []                               # the ids of the trinkets that are worn (at most max_worn)
        self.max_worn = MAX_WORN                     # set from the prestige web (3 to WORN_CAP)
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
            if len(self.worn) < self.max_worn:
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
        if tid not in self.crafted or tid in self.worn or len(self.worn) >= self.max_worn:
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
                if x in self.crafted and x not in self.worn and len(self.worn) < WORN_CAP:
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
