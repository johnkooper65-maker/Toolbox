"""The Shrine of the slot machine (36.2): a gacha with divine blessings. No tkinter in here.

Wish tickets are found rarely: in a big win, in a treasure chest of the fishing minigame and when harvesting crops. One ticket is one wish. A wish gives a
blessing of 1 to 5 stars (the rates and the pity work like in Genshin Impact: a soft pity that makes the 5-star more and more likely, a hard pity at 80 wishes
and a 4-star or better at least every 10 wishes). Every blessing has a good effect AND a price (a drawback). 

There is no inventory: a blessing only exists in one of your places (one at first; the Shrine nodes of the prestige web give a second and a third). What a wish gives
has to be put in a place (it replaces what is there) or it is left behind, so the other places can keep your good blessings while you wish for better ones. A
blessing in a place can be switched on and off (its price goes away when it is off). A wish for the blessing that is in a place already makes that one stronger
(up to level 6), and gives tickets back once it is at the top. The codex lists all 50 blessings. Everything in here is kept through ascensions and transcends."""
import random

MAX_SLOTS = 3
MAX_LEVEL = 6
LEVEL_STEP = 0.20                       # every level above 1 makes the good effect 20% stronger (the price stays)
PENALTY_FLOOR = -0.80                   # the effects of all the blessings together never go lower than this per effect key (nothing ever stops completely)
STAR_NAMES = {1: "1 star", 2: "2 stars", 3: "3 stars", 4: "4 stars", 5: "5 stars"}
STAR_COLORS = {1: "#aeb8c6", 2: "#7dff8a", 3: "#5ec8ff", 4: "#c58bff", 5: "#ffb23a"}
RATES = {5: 0.006, 4: 0.051, 3: 0.200, 2: 0.343, 1: 0.400}      # the base chance of every wish (they add up to 1)
SOFT_PITY = 66                          # from this wish on the chance of a 5-star climbs by 6% per wish
SOFT_STEP = 0.06
HARD_PITY = 80
FOUR_PITY = 10                          # a 4-star or better at least every 10 wishes
BACK_TICKETS = {1: 0, 2: 0, 3: 0, 4: 1, 5: 3}            # tickets given back when the blessing is at the top level already
HISTORY = 40

# where tickets come from: (a win of this many times the total bet or more -> chance). The nodes of the Shrine make all of them likelier.
WIN_CHANCES = ((120, 0.20), (60, 0.08), (30, 0.03))            # (win divided by the total bet, chance of a ticket): a win of 30 times the bet or more may give one
HARVEST_CHANCE = 0.012                  # per harvested plant
CHEST_CHANCE = 0.14                     # per cast of the fishing minigame (the chest shows up while the fish fights)

# (id, name, stars, icon kind, colour, {effect key: value}, flavour). The effect keys are those of slots_upgrades.bonus() / prestige_bonus() (and breed_speed);
# a positive value is the blessing and a negative value is its price (it is not made stronger by levels).
BLESSINGS = (
    ("dawn_penny", "Penny of dawn", 1, "coin", "#e8b93a", {"income_pct": 0.10, "win_pct": -0.03}, "Income is up; the wins are a touch smaller."),
    ("sprout_whisper", "Sprout's whisper", 1, "sprout", "#7bd66b", {"garden_speed": 0.15, "garden_yield": -0.05}, "Plants grow faster; harvests shrink a little."),
    ("lazy_river", "Lazy river", 1, "fish", "#4aa3ff", {"fish_coin": 0.10, "fish_speed": -0.05}, "Fish sell for more; they bite more slowly."),
    ("sticky_fingers", "Sticky fingers", 1, "bag", "#d9a066", {"discount": 0.03, "income_pct": -0.03}, "Upgrades are cheaper; the income is lower."),
    ("heavy_purse", "Heavy purse", 1, "bag", "#ffd23f", {"win_pct": 0.05, "pu_rate": -0.05}, "Wins pay more; orbs show up less."),
    ("tinkers_nod", "Tinker's nod", 1, "anvil", "#c8d0dc", {"craft_speed": 0.15, "craft_save": -0.05}, "Crafting is quicker; it needs more materials."),
    ("dusty_compass", "Dusty compass", 1, "compass", "#e0b060", {"fish_luck": 0.10, "fish_coin": -0.05}, "Rare fish are likelier; fish sell for less."),
    ("quiet_hour", "Quiet hour", 1, "hourglass", "#9fd4e4", {"pu_time": 0.20, "pu_rate": -0.08}, "Power-ups last longer; orbs are rarer."),
    ("harvest_hymn", "Harvest hymn", 2, "wheat", "#e8c24a", {"garden_yield": 0.25, "garden_speed": -0.10}, "Bigger harvests from slower plants."),
    ("gamblers_grace", "Gambler's grace", 2, "dice", "#ffffff", {"win_pct": 0.10, "income_pct": -0.06}, "Wins pay a lot more; the income drops."),
    ("tide_caller", "Tide caller", 2, "wave", "#4ac8ff", {"fish_speed": 0.20, "fish_luck": -0.10}, "Fish bite sooner; the rare ones hide."),
    ("frugal_spirit", "Frugal spirit", 2, "anvil", "#9ad45a", {"craft_save": 0.15, "craft_speed": -0.10}, "Crafting saves materials but takes longer."),
    ("orb_whisperer", "Orb whisperer", 2, "orb", "#ffb020", {"pu_rate": 0.25, "win_pct": -0.04}, "Orbs show up often; wins shrink a little."),
    ("merchants_smile", "Merchant's smile", 2, "bag", "#3ddc84", {"discount": 0.05, "token_pct": -0.05}, "Upgrades are cheaper; fewer Clover tokens."),
    ("patient_seed", "Patient seed", 2, "sprout", "#7bd88f", {"breed_speed": 0.30, "garden_speed": -0.10}, "Crossbreeding is quicker; plants grow slower."),
    ("verdant_pact", "Verdant pact", 3, "wheat", "#5fbf5a", {"garden_speed": 0.50, "breed_speed": -0.30}, "Plants grow much faster; crossbreeding takes longer."),
    ("golden_hours", "Golden hours", 3, "coin", "#ffd23f", {"income_pct": 0.35, "win_pct": -0.10}, "A lot more income; the wins pay less."),
    ("deep_sea_oath", "Deep sea oath", 3, "fish", "#2f8fd8", {"fish_luck": 0.40, "fish_speed": -0.20}, "Rare fish come up; the bites are slow."),
    ("spark_of_frenzy", "Spark of frenzy", 3, "orb", "#ff7a3a", {"pu_power": 0.30, "pu_time": -0.15}, "Power-ups are stronger and shorter."),
    ("masters_patience", "Master's patience", 3, "anvil", "#d9a066", {"craft_speed": 0.40, "garden_yield": -0.15}, "Crafting flies; the harvests shrink."),
    ("clover_covenant", "Clover covenant", 3, "clover", "#5adf6a", {"token_pct": 0.20, "income_pct": -0.10}, "More Clover tokens; the income drops."),
    ("pearl_tithe", "Pearl tithe", 4, "pearl", "#e6f2ff", {"fish_coin": 0.70, "fish_luck": -0.25}, "Fish sell for a fortune; the rare ones turn shy."),
    ("overgrowth", "Overgrowth", 4, "wheat", "#3fa84a", {"garden_yield": 0.75, "garden_speed": -0.25}, "Huge harvests, but the plants take their time."),
    ("grand_ledger", "Grand ledger", 4, "book", "#ff6b6b", {"win_pct": 0.50, "income_pct": -0.20}, "Wins pay half again; the income drops."),
    ("chronos_loop", "Chronos loop", 4, "hourglass", "#b8a0ff", {"pu_time": 0.80, "pu_power": -0.20}, "Power-ups last much longer and hit softer."),
    ("bountiful_moon", "Bountiful moon", 4, "moon", "#cfd8ff", {"breed_speed": 0.80, "garden_yield": -0.25}, "Crossbreeding rushes along; harvests are smaller."),
    ("verdant_sovereign", "Verdant sovereign", 5, "crown", "#6fe05a", {"garden_speed": 1.00, "breed_speed": -0.50}, "Plants grow twice as fast; crossbreeding takes twice as long."),
    ("tycoons_halo", "Tycoon's halo", 5, "halo", "#ffd23f", {"income_pct": 1.20, "win_pct": -0.30}, "More than double the income; the wins are a lot smaller."),
    ("leviathans_favor", "Leviathan's favour", 5, "fish", "#1f6fd8", {"fish_luck": 1.00, "fish_coin": 0.50, "fish_speed": -0.40}, "The deep gives its best; it is slow to bite."),
    ("starweaver", "Starweaver", 5, "star", "#ffb23a", {"token_pct": 1.00, "win_pct": -0.30}, "Twice the Clover tokens; wins pay a lot less."),
    # 36.3: ten more blessings
    ("pocket_lint", "Pocket lint", 1, "bag", "#a0a0a8", {"cashback": 0.05, "win_pct": -0.02}, "More of a lost bet comes back; wins shrink a touch."),
    ("calm_waters", "Calm waters", 1, "wave", "#8ad0ff", {"fish_market": 0.10, "fish_luck": -0.05}, "Stocks sell for more; the rare fish are shy."),
    ("tickle_of_rain", "Tickle of rain", 2, "sprout", "#7bd0ff", {"garden_mut": 0.06, "garden_speed": -0.08}, "Rarer seeds turn up; the plants take a little longer."),
    ("moth_to_flame", "Moth to a flame", 2, "book", "#ff9ad0", {"gacha_ticket": 0.30, "income_pct": -0.05}, "Wish tickets turn up often; the income dips."),
    ("smiths_song", "Smith's song", 2, "anvil", "#ffb070", {"craft_speed": 0.25, "pu_time": -0.10}, "Crafting is quicker; power-ups are shorter."),
    ("wheel_of_fortune", "Wheel of fortune", 3, "dice", "#ffffff", {"lucky_mult": 0.60, "lucky": -0.03}, "A lucky double pays much more, but it happens less often."),
    ("gilded_cage", "Gilded cage", 3, "coin", "#ffd23f", {"big_win": 0.30, "win_pct": -0.08}, "Really big wins pay more; the small ones shrink."),
    ("silver_tide", "Silver tide", 4, "fish", "#c0e0ff", {"fish_auto": 0.60, "fish_coin": -0.20}, "The auto-fisher is much faster; fish sell for less."),
    ("emerald_dream", "Emerald dream", 4, "wheat", "#3adf8a", {"garden_mut": 0.20, "garden_yield": -0.20}, "Rarer seeds are everywhere; harvests are smaller."),
    ("crown_of_ages", "Crown of ages", 5, "crown", "#ffe14a", {"free_win": 1.00, "jackpot": 0.02, "income_pct": -0.25}, "Free spins pay double and jackpots are likelier; the income drops."),
    ("penny_jar", "Penny jar", 1, "coin", "#e8b93a", {"lose_secs": 0.30, "win_pct": -0.03}, "A dead spin pays a little of your income; wins are a touch smaller."),
    ("green_thumb", "Green thumb", 1, "sprout", "#7bd66b", {"garden_yield": 0.10, "fish_speed": -0.05}, "Harvests are 10% bigger; fish bite a little slower."),
    ("lucky_cast", "Lucky cast", 1, "fish", "#6fc0ff", {"fish_luck": 0.10, "garden_speed": -0.05}, "Rare fish are 10% likelier; the garden grows a little slower."),
    ("bronze_star", "Bronze star", 2, "star", "#c08040", {"income_pct": 0.20, "pu_rate": -0.08}, "Income +20%; orbs are rarer."),
    ("sea_legs", "Sea legs", 2, "wave", "#4aa3ff", {"fish_speed": 0.12, "fish_coin": 0.10, "win_pct": -0.04}, "Fish bite 12% sooner and sell for 10% more; wins are a bit smaller."),
    ("fertile_dawn", "Fertile dawn", 2, "wheat", "#e8d070", {"garden_speed": 0.20, "garden_mut": 0.04, "craft_save": -0.05}, "The garden grows 20% faster; rarer seeds are a bit likelier; crafting needs more materials."),
    ("gamblers_halo", "Gambler's halo", 3, "halo", "#fff0a0", {"big_win": 0.25, "lucky_mult": 0.2, "income_pct": -0.08}, "Big wins pay 25% more and lucky doubles pay 20% more; the income is lower."),
    ("smiths_blessing", "Smith's blessing", 3, "anvil", "#ff9a60", {"trinket_power": 0.20, "craft_speed": 0.20, "fish_coin": -0.08}, "Worn trinkets are 20% stronger and crafting is 20% faster; fish sell for less."),
    ("moonlit_nets", "Moonlit nets", 4, "moon", "#8aa0ff", {"fish_offline": 0.40, "fish_auto": 0.30, "garden_yield": -0.10}, "The night net catches much more and the auto-fisher is faster; harvests shrink."),
    ("everbloom", "Everbloom", 4, "orb", "#ff9ad0", {"garden_yield": 0.40, "garden_speed": 0.30, "fish_luck": -0.15}, "Harvests are 40% bigger and the garden grows 30% faster; rare fish are rarer."),
)
BLESSING = {b[0]: b for b in BLESSINGS}
BY_STAR = {s: [b[0] for b in BLESSINGS if b[2] == s] for s in range(1, 6)}
EFFECT_NAMES = {"income_pct": "Income", "win_pct": "Win payouts", "token_pct": "Clover tokens", "garden_speed": "Plant growth", "garden_yield": "Harvest size",
                "breed_speed": "Crossbreeding speed", "craft_speed": "Crafting speed", "craft_save": "Crafting savings", "fish_luck": "Rare fish luck",
                "fish_coin": "Fish prices", "fish_speed": "Fish bite speed", "discount": "Upgrade discount", "pu_rate": "Orb rate", "pu_time": "Power-up time",
                "pu_power": "Power-up strength", "cashback": "Cashback", "fish_market": "Stock prices", "garden_mut": "Rare seed chance", "gacha_ticket": "Wish tickets",
                "lucky_mult": "Lucky double payout", "lucky": "Lucky double chance", "big_win": "Big win payouts", "fish_auto": "Auto-fisher speed", "free_win": "Free spin payouts",
                "jackpot": "Jackpot chance", "lose_secs": "Dead spin payout", "trinket_power": "Trinket strength", "fish_offline": "Night net"}


def name(bid):
    return BLESSING[bid][1]


def stars(bid):
    return BLESSING[bid][2]


def effects_of(bid, level=1, power=0.0):
    """{key: value} of one blessing at that level: the good effects are made stronger by the level and by `power`, the prices stay as they are."""
    mult = (1.0 + LEVEL_STEP * (max(1, min(MAX_LEVEL, level)) - 1)) * (1.0 + power)
    return {k: (v * mult if v > 0 else v) for k, v in BLESSING[bid][5].items()}


def effect_text(key, value):
    """"+25% Plant growth" (or "-10% ...")."""
    if key == "breed_speed" and value < 0:
        return "Crossbreeding takes %s as long" % ("%.2g times" % (1.0 / (1.0 + value)))
    if key == "garden_speed" and value >= 0.995:
        return "Plants grow %.2g times as fast" % (1.0 + value)
    return "%s%d%% %s" % ("+" if value >= 0 else "-", round(abs(value) * 100), EFFECT_NAMES[key])


def text_of(bid, level=1, power=0.0):
    """(the good lines, the price lines) of a blessing as short texts."""
    good, bad = [], []
    for k, v in effects_of(bid, level, power).items():
        (good if v > 0 else bad).append(effect_text(k, v))
    return good, bad


def ticket_chance(win_over_bet):
    """The chance of a wish ticket from a win of that many times the total bet."""
    for need, ch in WIN_CHANCES:
        if win_over_bet >= need:
            return ch
    return 0.0


class Gacha:
    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.unlocked = False
        self.tickets = 0
        self.found = 0                       # tickets found in all (not the ones given back)
        self.sources = {"win": 0, "chest": 0, "harvest": 0, "back": 0, "gift": 0}
        self.pulls = 0
        self.pity5 = 0                       # wishes since the last 5-star
        self.pity4 = 0                       # wishes since the last 4-star or better
        self.slots = [None] * MAX_SLOTS      # the blessing in every place: the only place a blessing exists
        self.levels = {}                     # id -> level (1..MAX_LEVEL) of the blessings that sit in a place
        self.off = set()                     # blessings in a place that are switched off
        self.pending = []                    # what the last wishes gave, waiting to be put in a place: [{"id", "stars"}]
        self.seen = set()                    # the blessings that were ever wished for (the codex marks them)
        self.five = 0
        self.four = 0

    # ---- tickets
    def add_tickets(self, n, source="gift"):
        n = max(0, int(n))
        self.tickets += n
        if source != "back":
            self.found += n
        self.sources[source] = self.sources.get(source, 0) + n
        return n

    def roll_win(self, win, bet, mult=1.0):
        """A win may give a ticket (the bigger the win, the likelier). Returns the tickets given (0 or 1)."""
        if bet <= 0 or win <= 0:
            return 0
        ch = ticket_chance(win / bet) * mult
        if ch > 0 and self.rng.random() < min(0.9, ch):
            return self.add_tickets(1, "win")
        return 0

    def roll_harvest(self, mult=1.0):
        if self.rng.random() < min(0.5, HARVEST_CHANCE * mult):
            return self.add_tickets(1, "harvest")
        return 0

    def chest_appears(self, mult=1.0):
        return self.rng.random() < min(0.6, CHEST_CHANCE * mult)

    # ---- the wish
    def rate5(self, pity_nodes=0, rate_bonus=0.0):
        """The chance that the next wish gives a 5-star."""
        n = self.pity5 + 1
        if n >= HARD_PITY:
            return 1.0
        soft = SOFT_PITY - pity_nodes
        ch = RATES[5] * (1.0 + rate_bonus)
        if n >= soft:
            ch += SOFT_STEP * (n - soft + 1)
        return min(1.0, ch)

    def roll_star(self, pity_nodes=0, rate_bonus=0.0):
        r5 = self.rate5(pity_nodes, rate_bonus)
        x = self.rng.random()
        if x < r5:
            return 5
        if self.pity4 + 1 >= FOUR_PITY:
            return 4
        x = (x - r5) / max(1e-9, 1.0 - r5)                       # (a fresh roll within what is left: the other rates keep their shares)
        left = 1.0 - RATES[5]
        acc = 0.0
        for s in (4, 3, 2, 1):
            acc += RATES[s] / left
            if x < acc:
                return s
        return 1

    def can_wish(self, n=1):
        return self.unlocked and self.tickets >= n >= 1

    def wish(self, pity_nodes=0, rate_bonus=0.0, free_chance=0.0):
        """One wish. Returns {'id', 'stars', 'held', 'level', 'back', 'free'} or None without a ticket. A blessing that sits in a place already is made
        stronger at once ('held'); any other one waits in `pending` until it is put in a place."""
        if not self.can_wish():
            return None
        free = free_chance > 0 and self.rng.random() < free_chance
        if not free:
            self.tickets -= 1
        s = self.roll_star(pity_nodes, rate_bonus)
        self.pulls += 1
        self.pity5 = 0 if s == 5 else self.pity5 + 1
        self.pity4 = 0 if s >= 4 else self.pity4 + 1
        self.five += s == 5
        self.four += s == 4
        bid = self.rng.choice(BY_STAR[s])
        self.seen.add(bid)
        held = bid in self.levels
        back = 0
        level = 1
        if held:
            if self.levels[bid] < MAX_LEVEL:
                self.levels[bid] += 1
            else:
                back = BACK_TICKETS[s]
                if back:
                    self.add_tickets(back, "back")
            level = self.levels[bid]
        else:
            self.pending.append({"id": bid, "stars": s})
        return {"id": bid, "stars": s, "held": held, "level": level, "back": back, "free": free}

    def wish_many(self, n, **kw):
        """Wish n times (fewer when the tickets run out). The blessings of the wishes before are left behind."""
        self.pending = []
        out = []
        for _ in range(n):
            r = self.wish(**kw)
            if r is None:
                break
            out.append(r)
        return out

    # ---- the places
    def places(self, slots_open):
        return max(1, min(MAX_SLOTS, int(slots_open)))

    def take(self, pi, i, slots_open):
        """Put what a wish gave (pending[pi]) in a place: whatever was in that place is gone for good. Returns the id that was replaced (or "" for an empty
        place), or None when it cannot be done."""
        if not (0 <= pi < len(self.pending)) or not (0 <= i < self.places(slots_open)):
            return None
        bid = self.pending[pi]["id"]
        if bid in self.levels:                                   # (it sits in a place already: that one gets stronger)
            self.levels[bid] = min(MAX_LEVEL, self.levels[bid] + 1)
            del self.pending[pi]
            return ""
        old = self.slots[i] or ""
        if old:
            self.levels.pop(old, None)
            self.off.discard(old)
        self.slots[i] = bid
        self.levels[bid] = 1
        self.off.discard(bid)
        del self.pending[pi]
        return old

    def release(self, i):
        """Let the blessing in a place go (it is gone for good)."""
        if 0 <= i < MAX_SLOTS and self.slots[i] is not None:
            bid = self.slots[i]
            self.levels.pop(bid, None)
            self.off.discard(bid)
            self.slots[i] = None
            return bid
        return None

    def leave_pending(self):
        self.pending = []

    def toggle(self, i):
        """Switch the blessing in a place on or off. Returns True when it is on now (None for an empty place)."""
        bid = self.slots[i] if 0 <= i < MAX_SLOTS else None
        if bid is None:
            return None
        if bid in self.off:
            self.off.discard(bid)
            return True
        self.off.add(bid)
        return False

    def is_on(self, i):
        bid = self.slots[i]
        return bid is not None and bid not in self.off

    def active(self, slots_open):
        """The ids of the blessings that are in an open place and switched on."""
        return [self.slots[i] for i in range(self.places(slots_open)) if self.slots[i] is not None and self.slots[i] not in self.off]

    def bonus(self, slots_open, power=0.0):
        """The effects of everything that is on, added up (and never lower than PENALTY_FLOOR for one key): {key: value}."""
        out = {}
        for bid in self.active(slots_open):
            for k, v in effects_of(bid, self.levels.get(bid, 1), power).items():
                out[k] = out.get(k, 0.0) + v
        return {k: max(PENALTY_FLOOR, v) for k, v in out.items()}

    # ---- saving
    def to_dict(self):
        return {"unlocked": self.unlocked, "tickets": self.tickets, "found": self.found, "sources": dict(self.sources), "pulls": self.pulls,
                "pity5": self.pity5, "pity4": self.pity4, "slots": list(self.slots), "levels": dict(self.levels), "off": sorted(self.off),
                "pending": [dict(p) for p in self.pending], "seen": sorted(self.seen), "five": self.five, "four": self.four}

    def load(self, data):
        if not isinstance(data, dict):
            return

        def num(k, hi=10 ** 9):
            v = data.get(k)
            return max(0, min(hi, v)) if isinstance(v, int) and not isinstance(v, bool) else 0

        self.unlocked = data.get("unlocked") is True
        self.tickets, self.found, self.pulls = num("tickets"), num("found"), num("pulls")
        self.pity5, self.pity4 = num("pity5", HARD_PITY), num("pity4", FOUR_PITY)
        self.five, self.four = num("five"), num("four")
        src = data.get("sources")
        self.sources = {k: (max(0, int(src[k])) if isinstance(src, dict) and isinstance(src.get(k), int) and not isinstance(src.get(k), bool) else 0)
                        for k in ("win", "chest", "harvest", "back", "gift")}
        sl, lv = data.get("slots"), data.get("levels")
        self.slots = [None] * MAX_SLOTS
        self.levels = {}
        if isinstance(sl, list):
            for i, v in enumerate(sl[:MAX_SLOTS]):
                if isinstance(v, str) and v in BLESSING and v not in self.slots:
                    self.slots[i] = v
                    n = lv.get(v) if isinstance(lv, dict) else 1
                    self.levels[v] = max(1, min(MAX_LEVEL, n)) if isinstance(n, int) and not isinstance(n, bool) else 1
        off = data.get("off")
        self.off = {x for x in off if x in self.levels} if isinstance(off, list) else set()
        pend = data.get("pending")
        self.pending = []
        if isinstance(pend, list):
            for p in pend[:10]:
                if isinstance(p, dict) and p.get("id") in BLESSING:
                    self.pending.append({"id": p["id"], "stars": BLESSING[p["id"]][2]})
        seen = data.get("seen")
        self.seen = {x for x in seen if x in BLESSING} if isinstance(seen, list) else set()
        self.seen |= set(self.levels)
