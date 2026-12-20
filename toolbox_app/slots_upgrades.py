"""The upgrades and the prestige web of the incremental slot machine (no Tk in here, so it can be tested without a window).

Regular upgrades: UPGRADES is a list of one-time purchases, sorted by price, from 60 credits up to the last one for 999 sextillion
(999,000,000,000,000,000,000,000). They come in chains ("families"): tier 2 of a family can be bought only after tier 1. Each upgrade has an
`effect` = (key, value); bonus(owned) adds them all up.

Prestige: the player ascends (everything is reset) and gets Clover tokens from the credits earned in all runs (tokens_for). The tokens are spent
on the nodes of a spider web (NODES): a node can be bought when it is next to one that is owned (the centre is owned for free). Their effects are
permanent. prestige_bonus(nodes) adds them up."""
import math
import random

PRICE_TOP = 999 * 10 ** 69                                  # the price of the last upgrade: 999 duovigintillion (the Omega machine)


def _r2(x):
    """A price with two significant digits (1234567 -> 1200000)."""
    x = int(x)
    n = len(str(x))
    step = 10 ** (n - 2) if n > 2 else 1
    return int(round(x / float(step)) * step)


def roman(n):
    out = ""
    for v, s in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= v:
            out += s
            n -= v
    return out


# the names of the big numbers: (size, word, short form)
BIG = ((1e75, "quattuorvigintillion", "Qav"), (1e72, "trevigintillion", "Tvg"), (1e69, "duovigintillion", "Dvg"), (1e66, "unvigintillion", "Uvg"),
       (1e63, "vigintillion", "Vg"), (1e60, "novemdecillion", "Nod"), (1e57, "octodecillion", "Ocd"), (1e54, "septendecillion", "Spd"),
       (1e51, "sexdecillion", "Sxd"), (1e48, "quindecillion", "Qid"), (1e45, "quattuordecillion", "Qad"), (1e42, "tredecillion", "Td"),
       (1e39, "duodecillion", "Dd"), (1e36, "undecillion", "Ud"), (1e33, "decillion", "Dc"), (1e30, "nonillion", "No"), (1e27, "octillion", "Oc"),
       (1e24, "septillion", "Sp"), (1e21, "sextillion", "Sx"), (1e18, "quintillion", "Qi"), (1e15, "quadrillion", "Qa"), (1e12, "trillion", "T"),
       (1e9, "billion", "B"), (1e6, "million", "M"))
WORDS = tuple((b[0], b[1]) for b in BIG)
UNITS = tuple((b[0], b[2]) for b in BIG)


def fmt(n):
    """A number in words for the text of the upgrades: 1,234 / 5.6 million / 3.2 sextillion."""
    n = float(n)
    for size, word in WORDS:
        if abs(n) >= size:
            v = n / size
            return ("%g %s" % (round(v, 2), word)) if v < 1000 else "%g %s" % (round(v, 0), word)
    return format(int(round(n)), ",") if n >= 100 or n == int(n) else ("%g" % round(n, 2))


def short_number(n):
    """A number for small displays: whole up to 99,999,999, then 123.4M, 1.23B, 4.5T, 1.2Qa, 3.4Qi, 5.6Sx, 7.8Sp, 9.1Oc ... 2.3Dvg (1e78 and up: 1.00e+78)."""
    n = int(n)
    if abs(n) < 10 ** 8:
        return "%d" % n
    if abs(n) >= 10 ** 78:
        return "%.2e" % n
    for size, unit in UNITS:
        if abs(n) >= size * 0.99995:
            v = n / size
            return ("%.1f%s" if v >= 99.95 else "%.2f%s") % (v, unit)
    return "%d" % n


# ================================================================ regular upgrades
# generators: (name, icon). 8 tiers each, the price grows x3 a tier, the first price of a family is 63 times the one of the family before
# (60, 3,800, 238,000, ...). A tier pays back its price in `payback` seconds, and every family pays back 2 times slower than the one before.
GENERATORS = (
    ("Coin press", "press"), ("Clover farm", "clover"), ("Diamond mine", "gem"), ("Casino floor", "casino"), ("Slot fleet", "fleet"),
    ("Reel factory", "cog"), ("Vault", "vault"), ("Mint", "mint"), ("Bank", "bank"), ("Galaxy casino", "galaxy"), ("Time machine", "clock"),
)
GEN_TIERS = 8
GEN_GROWTH = 3.0
GEN_START = 60
GEN_STEP = 63.0
GEN_PAYBACK = 30.0
GEN_SLOWER = 2.0

# Beyond: 50 more tiers of money (1 septillion up to 800 duovigintillion). Five chains of 10 income buildings; every tier is a price step of about x9.5, and
# the chains take turns (tier n of the 50 belongs to chain n % 5).
BEYOND = (("Black hole", "galaxy"), ("Dimension farm", "orb"), ("Reality bank", "bank"), ("Multiverse casino", "casino"), ("Infinity engine", "spiral"))
BEYOND_TIERS = 10
BEYOND_FIRST = 1e24
BEYOND_STEP = 0.978                                         # the price of tier n of the 50: first x 10^(n x step)
BEYOND_PAYBACK = 90.0                                       # seconds a tier takes to pay itself back (a little more for every tier)

# the other families: (key, name, icon, tiers, first price, price growth, effect key, value per tier, text of one tier)
FAMILIES = (
    ("refill", "Friendly banker", "hand", 6, 90, 3.0, "loan_ease", 0.1, "Loans: {p}% more spins to pay back, and less interest"),
    ("payout", "Fatter payouts", "star", 10, 300, 5.0, "win_pct", 0.015, "Every win pays {p}% more"),
    ("cherry", "Cherry bonus", "cherry", 5, 500, 6.0, "cherry", 1, "Two cherries pay x{v} more"),
    ("cashback", "Cashback", "back", 5, 1500, 8.0, "cashback", 0.02, "{p}% more of a lost bet comes back"),
    ("lucky", "Lucky spin", "dice", 5, 10000, 8.0, "lucky", 0.01, "{p}% more chance to double a win"),
    ("stakes", "Higher stakes", "chip", 5, 5000, 10.0, "betshare", 0.05, "Bet {p}% more of your credits"),
    ("interest", "Interest", "percent", 12, 2000, 6.5, "interest", 0.0001, "Interest: {r}% of your credits every second"),
    ("lever", "Spin bonus", "lever", 8, 800, 7.0, "spin_secs", 0.5, "Every spin also pays {v} seconds of your income"),
    ("market", "Marketing", "megaphone", 12, 5000, 9.0, "income_pct", 0.25, "Income +{p}%"),
    ("franchise", "Franchise", "building", 8, 1e10, 12.0, "income_pct", 1.0, "Income +{p}%"),
    ("brand", "Global brand", "globe", 6, 1e17, 20.0, "income_pct", 4.0, "Income +{p}%"),
)


# 20 more kinds of upgrades, 12 tiers each, from cheap to very expensive (first price, last price, value per tier). The price steps by a constant factor.
#           key        name              icon        tiers first   last    effect key      value  text of one tier
NEW_FAMILIES = (
    ("sdiamond", "Diamond cut", "gem2", 12, 400, 8e20, "sym_diamond", 0.01, "Diamonds pay {p}% more"),
    ("sseven", "Lucky sevens", "seven", 12, 900, 2e21, "sym_seven", 0.01, "Sevens pay {p}% more"),
    ("sbar", "BAR tender", "bar", 12, 1500, 5e21, "sym_bar", 0.0125, "BARs pay {p}% more"),
    ("sbell", "Bell ringer", "bell", 12, 2500, 1e21, "sym_bell", 0.0125, "Bells pay {p}% more"),
    ("sfruit", "Fruit basket", "orange", 12, 150, 3e20, "sym_fruit", 0.0125, "Clovers, oranges, lemons and cherries pay {p}% more"),
    ("combo", "Combo master", "link", 12, 20000, 9e21, "combo", 0.006, "Two or more winning patterns in one spin: the whole spin pays {p}% more"),
    ("streak", "Hot streak", "flame", 12, 6000, 4e21, "streak", 0.002, "Every win in a row adds {p}% to the next win (up to 10 in a row)"),
    ("comeback", "Comeback", "loop", 12, 7000, 6e21, "comeback", 0.002, "Every lost spin in a row adds {p}% to the next win (up to 10 in a row)"),
    ("freespin", "Free spins", "ticket", 12, 30000, 2e22, "free_spin", 0.0015, "{p}% chance that a spin costs nothing"),
    ("jackpot", "Jackpot chance", "crown", 12, 50000, 3e22, "jackpot", 0.0006, "{p}% chance that a win pays 5 times as much"),
    ("haggler", "Haggler", "tag", 12, 2e4, 7e22, "discount", 0.04, "Every upgrade costs {p}% less"),
    ("tokenmag", "Token magnet", "magnet", 12, 3e6, 9e22, "token_pct", 0.04, "Ascending gives {p}% more Clover tokens"),
    ("puradar", "Power-up radar", "orb", 12, 1200, 5e20, "pu_rate", 0.15, "Power-ups show up {p}% more often"),
    ("pubattery", "Power-up battery", "hourglass", 12, 8000, 4e21, "pu_time", 0.10, "Power-ups last {p}% longer"),
    ("pucore", "Power-up core", "bolt", 12, 90000, 2e22, "pu_power", 0.10, "Power-ups are {p}% stronger"),
    ("collector", "Collector", "book", 12, 3000, 6e21, "collector", 0.001, "Income +{p}% for every upgrade you own"),
    ("industry", "Industry", "factory", 12, 5e4, 8e21, "industry", 0.004, "Income +{p}% for every generator you own"),
    ("refund", "Bet insurance", "umbrella", 12, 15000, 2e21, "refund", 0.005, "Every bet gives {p}% of itself back"),
    ("nightowl", "Night owl", "moon", 12, 1e5, 9e22, "offline_pct", 0.05, "Income while the Toolbox is closed +{p}% (it makes 8 hours of it)"),
    ("overclock", "Overclock", "spiral", 12, 1e7, 9e22, "per_ascension", 0.01, "Income +{p}% for every time you ascended"),
)


# New symbols for the reels (upgrades): (symbol, upgrade name, icon, price, text). Every one has to be bought after the one before it.
SYMBOL_UPGRADES = (
    ("star", "Star symbol", "star", 4000, "A Star joins the reels: three in a row pay 350 times the bet on that pattern."),
    ("horseshoe", "Horseshoe symbol", "horseshoe", 3e6, "A Horseshoe joins the reels: three in a row pay 850 times the bet."),
    ("heart", "Heart symbol", "heart", 2e9, "A Heart joins the reels: three in a row pay 1,000 times the bet."),
    ("crown", "Crown symbol", "crown", 1.5e13, "A Crown joins the reels: three in a row pay 5,200 times the bet."),
)


def _describe(text, v):
    return text.format(v=fmt(v), p=("%g" % round(v * 100, 2)), r=("%g" % round(v * 100, 3)))


def _build():
    ups = []
    for i, (name, icon) in enumerate(GENERATORS):
        first = GEN_START * GEN_STEP ** i
        payback = GEN_PAYBACK * GEN_SLOWER ** i
        prev = None
        for t in range(GEN_TIERS):
            cost = _r2(first * GEN_GROWTH ** t)
            gain = cost / payback
            gain = float("%.3g" % gain) if gain < 10 else float(_r2(gain))
            uid = "gen%d_%d" % (i, t + 1)
            ups.append({"id": uid, "family": "gen%d" % i, "tier": t + 1, "name": "%s %s" % (name, roman(t + 1)), "icon": icon, "kind": "gen",
                        "cost": cost, "effect": ("income_flat", gain), "requires": prev,
                        "desc": "Makes %s credits every second." % fmt(gain)})
            prev = uid
    for f, (name, icon) in enumerate(BEYOND):
        prev = None
        for t in range(BEYOND_TIERS):
            n = t * len(BEYOND) + f
            cost = _r2(BEYOND_FIRST * 10 ** (n * BEYOND_STEP))
            gain = float("%.3g" % (cost / (BEYOND_PAYBACK * 1.03 ** n)))
            uid = "bey%d_%d" % (f, t + 1)
            ups.append({"id": uid, "family": "bey%d" % f, "tier": t + 1, "name": "%s %s" % (name, roman(t + 1)), "icon": icon, "kind": "gen",
                        "cost": cost, "effect": ("income_flat", gain), "requires": prev,
                        "desc": "Makes %s credits every second." % fmt(gain)})
            prev = uid
    for key, name, icon, tiers, first, growth, eff, per, text in FAMILIES:
        prev = None
        for t in range(tiers):
            cost = _r2(first * growth ** t)
            uid = "%s_%d" % (key, t + 1)
            ups.append({"id": uid, "family": key, "tier": t + 1, "name": "%s %s" % (name, roman(t + 1)), "icon": icon, "kind": "plain",
                        "cost": cost, "effect": (eff, per), "requires": prev, "desc": _describe(text, per) + "."})
            prev = uid
    for key, name, icon, tiers, first, last, eff, per, text in NEW_FAMILIES:
        growth = (float(last) / float(first)) ** (1.0 / (tiers - 1))
        prev = None
        for t in range(tiers):
            cost = _r2(first * growth ** t)
            uid = "%s_%d" % (key, t + 1)
            ups.append({"id": uid, "family": key, "tier": t + 1, "name": "%s %s" % (name, roman(t + 1)), "icon": icon, "kind": "plain",
                        "cost": cost, "effect": (eff, per), "requires": prev, "desc": _describe(text, per) + "."})
            prev = uid
    prev = None
    for sym, name, icon, cost, text in SYMBOL_UPGRADES:
        uid = "sym_" + sym
        ups.append({"id": uid, "family": "symbols", "tier": 1 + sum(1 for x in ups if x["family"] == "symbols"), "name": name, "icon": icon, "kind": "plain", "cost": _r2(cost),
                    "effect": ("add_" + sym, 1), "requires": prev, "desc": text})
        prev = uid
    ups.append({"id": "omega", "family": "omega", "tier": 1, "name": "Omega machine", "icon": "omega", "kind": "plain", "cost": PRICE_TOP,
                "effect": ("omega", 1), "requires": None,
                "desc": "The machine of machines: every win pays double and your income doubles."})
    ups.sort(key=lambda u: (u["cost"], u["id"]))
    for n, u in enumerate(ups):
        u["n"] = n
    return ups


UPGRADES = _build()
UPGRADE = {u["id"]: u for u in UPGRADES}
UPGRADE_IDS = tuple(u["id"] for u in UPGRADES)
GEN_IDS = frozenset(u["id"] for u in UPGRADES if u["kind"] == "gen")


def bonus(owned):
    """What a set of bought upgrades adds up to: {key: total}."""
    b = {"loan_ease": 0.0, "win_pct": 0.0, "cherry": 0, "cashback": 0.0, "lucky": 0.0, "betshare": 0.0, "interest": 0.0, "spin_secs": 0.0,
         "income_pct": 0.0, "income_flat": 0.0, "omega": 0,
         "sym_diamond": 0.0, "sym_seven": 0.0, "sym_bar": 0.0, "sym_bell": 0.0, "sym_fruit": 0.0, "combo": 0.0, "streak": 0.0, "comeback": 0.0,
         "free_spin": 0.0, "jackpot": 0.0, "discount": 0.0, "token_pct": 0.0, "pu_rate": 0.0, "pu_time": 0.0, "pu_power": 0.0, "collector": 0.0,
         "industry": 0.0, "refund": 0.0, "offline_pct": 0.0, "per_ascension": 0.0}
    for sym in ("star", "horseshoe", "heart", "crown", "ruby", "comet"):
        b["add_" + sym] = 0
    for uid in owned:
        u = UPGRADE.get(uid)
        if u:
            k, v = u["effect"]
            b[k] += v
    return b


def locked_by(owned, uid):
    """None when `uid` can be bought (as far as its chain goes), else the id of the upgrade that has to be bought first."""
    u = UPGRADE[uid]
    r = u["requires"]
    return r if r and r not in owned else None


# ================================================================ the prestige web
TOKEN_DIVISOR = 1e12                                        # tokens = (all the credits ever earned / this) ^ (1/3)
TOKEN_PER_LIFETIME = 0.02                                   # every token ever earned adds 2% to the income


def tokens_for(lifetime, token_pct=0.0):
    """The Clover tokens that all the credits earned so far (over all runs) are worth."""
    if lifetime <= TOKEN_DIVISOR:
        return 0
    return int(math.floor(((lifetime / TOKEN_DIVISOR) ** (1.0 / 3.0)) * (1.0 + token_pct)))


# the 8 branches of the web: (name, colour, effect key, value of the ring-n node)
BRANCHES = (
    ("Fortune", "#ffd23f", "income_pct", (0.10, 0.15, 0.20, 0.30, 0.40, 0.60, 0.80, 1.50)),
    ("Winnings", "#ff6b6b", "win_pct", (0.005, 0.005, 0.01, 0.01, 0.015, 0.015, 0.02, 0.03)),
    ("Interest", "#4aa3ff", "interest", (0.0001, 0.0001, 0.0001, 0.0002, 0.0002, 0.0003, 0.0003, 0.0006)),
    ("Luck", "#7bd88f", "luck", (0.01, 0.02, 0.01, 0.02, 0.01, 0.02, 0.02, 0.05)),
    ("Head start", "#c78bff", "start_credits", (1e3, 1e5, 1e7, 1e9, 1e11, 1e13, 1e15, 1e18)),
    ("Ascension", "#ff9a3c", "token_pct", (0.05, 0.05, 0.10, 0.10, 0.15, 0.15, 0.20, 0.40)),
    ("Machine", "#5ee8ff", "machine", (0.05, 0.05, 0.10, 0.10, 0.15, 0.15, 0.20, 0.50)),
    ("Automation", "#ff7ad9", "auto", (1, 2, 3, 4, 5, 6, 7, 8)),
    ("Surge", "#ffe14a", "surge", (0.20, 0.15, 0.15, 0.30, 0.20, 0.20, 0.50, 0.40)),
    ("Trade", "#3ddc84", "discount", (0.02, 0.02, 0.03, 0.03, 0.04, 0.04, 0.05, 0.07)),
    ("Spark", "#e066ff", "spark", (0.005, 0.002, 0.005, 0.003, 0.010, 0.004, 0.015, 0.008)),
    ("Grid", "#ff8a5c", "grid", (1, 1, 1, 1, 1, 1, 1, 1)),
    ("Garden", "#7bd66b", "garden", (1, 1, 1, 1, 1, 1, 1, 1)),
)
RING_COST = (1, 2, 4, 7, 12, 20, 35, 60)                    # tokens for the nodes of ring 1..8
RINGS = 8
BRANCH_NAMES = tuple(b[0] for b in BRANCHES)
AUTO_TEXT = ("Auto lever: the machine pulls its own lever every 4 seconds (a switch in the shop)",
             "Auto lever is faster: every 3 seconds",
             "Auto buyer: buys the cheapest upgrade you can afford by itself (a switch in the shop)",
             "Offline income: 10% of your income is made while the Toolbox is closed (up to 8 hours)",
             "Auto lever: every 2 seconds",
             "Offline income: 25%",
             "Auto lever: every second",
             "Offline income: 50% and up to 24 hours")
AUTO_NAMES = ("Auto lever", "Quick lever", "Auto buyer", "Night shift", "Faster lever", "Night shift II", "Lightning lever", "Night shift III")
MACHINE_NAMES = ("Polished cabinet", "Brass trim", "Neon sign", "Chrome reels", "Marble base", "Gold plating", "Crystal hood", "Platinum throne")
NODE_NAMES = {
    "Fortune": ("Pocket change", "Loose coins", "Tip jar", "Cash cow", "Money tree", "Gold rush", "Fort Knox", "Midas touch"),
    "Winnings": ("Lucky charm", "Four-leaf spare", "Horseshoe", "Rabbit foot", "Wishing well", "Shooting star", "Rainbow end", "Pot of gold"),
    "Interest": ("Piggy bank", "Savings", "Compound", "Dividend", "Portfolio", "Hedge fund", "Index fund", "Eternal return"),
    "Luck": ("Lucky penny", "Spare change", "Safety net", "Fortune cookie", "Lucky number", "Good omen", "Blessing", "Lady luck"),
    "Head start": ("Seed money", "Small loan", "Inheritance", "Trust fund", "Venture round", "Bailout", "Endowment", "Fresh empire"),
    "Ascension": ("Clover seed", "Clover patch", "Clover field", "Clover grove", "Clover forest", "Clover realm", "Clover heaven", "Clover god"),
    "Surge": ("Spark plug", "Static", "Battery", "Capacitor", "Generator", "Reactor", "Storm", "Supernova"),
    "Trade": ("Coupon", "Haggle", "Bulk deal", "Wholesale", "Auction", "Monopoly", "Cartel", "Free market"),
    "Spark": ("Twinkle", "Glitter", "Shimmer", "Glow", "Flare", "Nova", "Blaze", "Starfall"),
    "Garden": ("Greenhouse", "Raised soil", "Grow lamps", "Pollinators", "Wider fields", "Sun dial", "Heirloom seeds", "Eden"),
    "Grid": ("Fourth row", "Fourth reel", "Fifth reel", "Fifth row", "Ruby symbol", "Sixth reel", "Seventh reel", "Comet symbol"),
}
GARDEN_EFFECTS = {1: ("garden", 1), 2: ("garden_plots", 3), 3: ("garden_speed", 0.25), 4: ("garden_mut", 0.08), 5: ("garden_plots", 3),
                  6: ("garden_speed", 0.5), 7: ("garden_yield", 0.5), 8: ("garden_speed", 1.0)}
GRID_EFFECTS = {1: "grid_rows", 2: "grid_cols", 3: "grid_cols", 4: "grid_rows", 5: "add_ruby", 6: "grid_cols", 7: "grid_cols", 8: "add_comet"}
TRANSCEND_NODE = "xfinal"
TRANSCEND_COST = 100
HUB = "hub"
CENTER = "core"


def _node_effect(b, ring):
    name, color, key, vals = BRANCHES[b]
    v = vals[ring - 1]
    if key == "luck":
        # alternate: cashback and lucky spin (the odd rings give cashback, the even rings the chance to double)
        return ("cashback" if ring % 2 == 1 else "lucky", v)
    if key == "machine":
        return ("machine", v)
    if key == "surge":                                      # power-ups: more often (rings 1, 4, 7), longer (2, 5, 8), stronger (3, 6)
        return ({1: "pu_rate", 4: "pu_rate", 7: "pu_rate", 2: "pu_time", 5: "pu_time", 8: "pu_time", 3: "pu_power", 6: "pu_power"}[ring], v)
    if key == "garden":                                     # the garden: the greenhouse (opens it), more plots, faster growth, rare seeds, bigger harvests
        return GARDEN_EFFECTS[ring]
    if key == "grid":                                       # a taller grid, more reels, and two more symbols
        return (GRID_EFFECTS[ring], 1)
    if key == "spark":                                      # odd rings: free spins, even rings: jackpot chance
        return ("free_spin" if ring % 2 == 1 else "jackpot", v)
    return (key, v)


SYMBOL_PAY = {"star": 350, "horseshoe": 850, "heart": 1000, "crown": 5200, "ruby": 5800, "comet": 6300}     # what three of the new symbols pay (x the bet)


def _sym_pay(sym):
    return SYMBOL_PAY[sym]


def _node_text(b, ring, eff):
    k, v = eff
    if k == "income_pct":
        return "Income +%g%%." % round(v * 100, 2)
    if k == "win_pct":
        return "Every win pays %g%% more." % round(v * 100, 2)
    if k == "interest":
        return "Interest +%g%% of your credits a second." % round(v * 100, 3)
    if k == "cashback":
        return "Cashback +%g%% of a lost bet." % round(v * 100, 2)
    if k == "lucky":
        return "Lucky spin +%g%% chance to double a win." % round(v * 100, 2)
    if k == "start_credits":
        return "Every ascension starts you with %s credits." % fmt(v)
    if k == "token_pct":
        return "Ascending gives %g%% more tokens." % round(v * 100, 2)
    if k == "machine":
        return "A bigger, better machine. Income +%g%%." % round(v * 100, 2)
    if k == "pu_rate":
        return "Power-ups show up %g%% more often." % round(v * 100, 2)
    if k == "pu_time":
        return "Power-ups last %g%% longer." % round(v * 100, 2)
    if k == "pu_power":
        return "Power-ups are %g%% stronger." % round(v * 100, 2)
    if k == "discount":
        return "Every upgrade costs %g%% less." % round(v * 100, 2)
    if k == "free_spin":
        return "%g%% chance that a spin costs nothing." % round(v * 100, 2)
    if k == "jackpot":
        return "%g%% chance that a win pays 5 times as much." % round(v * 100, 2)
    if k == "garden":
        return "Opens the garden: exotic crops that grow materials, which some strong upgrades need. The garden stays open for ever."
    if k == "garden_plots":
        return "The garden gets %d more plots." % v
    if k == "garden_speed":
        return "Everything in the garden grows %g%% faster." % round(v * 100, 2)
    if k == "garden_mut":
        return "Harvests have a %g%% bigger chance of a seed of a rarer crop." % round(v * 100, 2)
    if k == "garden_yield":
        return "Every harvest is %g%% bigger." % round(v * 100, 2)
    if k == "grid_rows":
        return "The grid gets one more row, and with it new patterns."
    if k == "grid_cols":
        return "The machine gets one more reel, and with it new patterns (four or more of a kind pay much more)."
    if k.startswith("add_"):
        return "A %s joins the reels (it pays %d times the bet for three in a row)." % (k[4:].capitalize(), _sym_pay(k[4:]))
    if k == "auto":
        return AUTO_TEXT[ring - 1] + "."
    return ""


def _spread(nodes, gap, rounds=80):
    """Push nodes that sit too close apart (a few small steps), so that every node can be clicked and read. The core stays where it is."""
    ids = [n for n in nodes if n != CENTER]
    for _ in range(rounds):
        moved = False
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                na, nb_ = nodes[a], nodes[b]
                dx, dy = nb_["x"] - na["x"], nb_["y"] - na["y"]
                d = math.hypot(dx, dy)
                if d < gap:
                    if d < 1e-6:
                        dx, dy, d = 1.0, 0.0, 1.0
                    push = (gap - d) / 2.0 + 0.1
                    ux, uy = dx / d, dy / d
                    na["x"] -= ux * push
                    na["y"] -= uy * push
                    nb_["x"] += ux * push
                    nb_["y"] += uy * push
                    moved = True
        for n in ids:                                      # never into the core
            d = math.hypot(nodes[n]["x"], nodes[n]["y"])
            if d < 96:
                nodes[n]["x"] *= 96.0 / max(d, 1e-6)
                nodes[n]["y"] *= 96.0 / max(d, 1e-6)
        if not moved:
            break


def _build_web():
    """The web is scattered like a galaxy: every branch is a curved arm, and every node sits a little off its place (always the same, a fixed seed)."""
    rng = random.Random(20261220)
    nodes = {CENTER: {"id": CENTER, "name": "The Core", "branch": -1, "ring": 0, "x": 0.0, "y": 0.0, "cost": 0, "effect": ("none", 0),
                      "desc": "Where every ascension starts. Spend your Clover tokens on the nodes next to it, and then next to those.",
                      "links": [], "color": "#ffffff"}}
    nb = len(BRANCHES)
    for b in range(nb):
        base = -math.pi / 2 + 2 * math.pi * b / nb + rng.uniform(-0.09, 0.09)
        twist = rng.choice((-1, 1)) * rng.uniform(0.05, 0.10)
        prev = CENTER
        for ring in range(1, RINGS + 1):
            r = 70 + ring * 62 + rng.uniform(-14, 14)
            ang = base + twist * ring + rng.uniform(-0.06, 0.06) * (1 + ring / 4.0)
            eff = _node_effect(b, ring)
            nm = BRANCHES[b][0]
            if nm == "Automation":
                name = AUTO_NAMES[ring - 1]
            elif nm == "Machine":
                name = MACHINE_NAMES[ring - 1]
            else:
                name = NODE_NAMES[nm][ring - 1]
            nid = "n%d_%d" % (b, ring)
            nodes[nid] = {"id": nid, "name": name, "branch": b, "ring": ring, "x": r * math.cos(ang), "y": r * math.sin(ang),
                          "cost": RING_COST[ring - 1], "effect": eff, "desc": _node_text(b, ring, eff), "links": [prev],
                          "color": BRANCHES[b][1]}
            prev = nid
    _spread(nodes, 72.0)
    # the strands of the web: neighbouring arms are tied together on rings 2, 4, 6 and 8, and here and there on the others
    for b in range(nb):
        c = (b + 1) % nb
        for ring in range(2, RINGS + 1):
            if ring % 2 == 0 or rng.random() < 0.35:
                nodes["n%d_%d" % (b, ring)]["links"].append("n%d_%d" % (c, ring))
    # the last node, far out: the way to transcend (next to the outer node of every arm)
    fx, fy = 0.0, -(70 + (RINGS + 1) * 62 + 90)
    nodes[TRANSCEND_NODE] = {"id": TRANSCEND_NODE, "name": "The Threshold", "branch": -2, "ring": RINGS + 1, "x": fx, "y": fy, "cost": TRANSCEND_COST,
                             "effect": ("transcend", 1), "desc": "Beyond the web: this opens the Transcend screen (a last reset for Aether and the 10 Aether upgrades).",
                             "links": ["n%d_8" % b for b in range(nb)], "color": "#ffffff"}
    adj = {nid: set() for nid in nodes}
    for nid, n in nodes.items():
        for o in n["links"]:
            adj[nid].add(o)
            adj[o].add(nid)
    return nodes, adj


NODES, ADJ = _build_web()
NODE_IDS = tuple(NODES)


def node_edges():
    """Every thread of the web once: [(a, b)]."""
    out = []
    for nid, n in NODES.items():
        for o in n["links"]:
            out.append((nid, o))
    return out


def can_reach(owned, nid):
    """True when node `nid` is next to the core or to a node in `owned`."""
    return any(o == CENTER or o in owned for o in ADJ[nid])


def prestige_bonus(owned):
    b = {"income_pct": 0.0, "win_pct": 0.0, "interest": 0.0, "cashback": 0.0, "lucky": 0.0, "start_credits": 0, "token_pct": 0.0,
         "machine": 0.0, "machine_nodes": 0, "auto": 0, "lever": 0, "autobuy": False, "offline": 0.0, "offline_hours": 0,
         "pu_rate": 0.0, "pu_time": 0.0, "pu_power": 0.0, "discount": 0.0, "free_spin": 0.0, "jackpot": 0.0, "transcend": False,
         "grid_rows": 0, "grid_cols": 0, "add_ruby": 0, "add_comet": 0,
         "garden": 0, "garden_plots": 0, "garden_speed": 0.0, "garden_mut": 0.0, "garden_yield": 0.0}
    for sym in ("star", "horseshoe", "heart", "crown"):
        b["add_" + sym] = 0
    levers = []
    for nid in owned:
        n = NODES.get(nid)
        if not n or nid == CENTER:
            continue
        k, v = n["effect"]
        if k == "transcend":
            b["transcend"] = True
        elif k == "start_credits":
            b[k] += v
        elif k == "machine":
            b["income_pct"] += v
            b["machine"] += v
            b["machine_nodes"] += 1
        elif k == "auto":
            ring = n["ring"]
            b["auto"] = max(b["auto"], ring)
            if ring in (1, 2, 5, 7):
                levers.append({1: 4.0, 2: 3.0, 5: 2.0, 7: 1.0}[ring])
            if ring == 3:
                b["autobuy"] = True
            if ring == 4:
                b["offline"] = max(b["offline"], 0.10)
                b["offline_hours"] = max(b["offline_hours"], 8)
            if ring == 6:
                b["offline"] = max(b["offline"], 0.25)
            if ring == 8:
                b["offline"] = max(b["offline"], 0.50)
                b["offline_hours"] = max(b["offline_hours"], 24)
        else:
            b[k] += v
    b["lever"] = min(levers) if levers else 0
    return b
