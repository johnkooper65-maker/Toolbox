"""The upgrades and the prestige web of the incremental slot machine (no Tk in here, so it can be tested without a window).

Regular upgrades: UPGRADES is a list of one-time purchases, sorted by price, from 60 credits up to the last one for 999 sextillion
(999,000,000,000,000,000,000,000). They come in chains ("families"): tier 2 of a family can be bought only after tier 1. Each upgrade has an
`effect` = (key, value); bonus(owned) adds them all up.

Prestige: the player ascends (everything is reset) and gets Clover tokens from the credits earned in all runs (tokens_for). The tokens are spent
on the nodes of a spider web (NODES): a node can be bought when it is next to one that is owned (the centre is owned for free). Their effects are
permanent. prestige_bonus(nodes) adds them up."""
import math
import random

from toolbox_app import slots_fish as sfi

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


# 36.2: upgrades with their own rules instead of plain percentages (first price, last price, value per tier)
#            key        name                icon      tiers first   last    effect key    value  text of one tier
MECH_FAMILIES = (
    ("rowpay", "Row specialist", "rows", 6, 3000, 4e8, "row_pct", 0.04, "Rows pay {p}% more"),
    ("diagpay", "Diagonal ace", "diag", 6, 9000, 2e9, "diag_pct", 0.05, "Diagonals and the other zigzag patterns pay {p}% more"),
    ("colpay", "Column crusher", "columns", 6, 15000, 9e9, "col_pct", 0.05, "Vertical matches (columns) pay {p}% more"),
    ("pitytune", "Pity tuner", "dice", 5, 20000, 5e11, "pity_pct", 0.25, "The soft pity luck boost is {p}% stronger"),
    ("sevenspins", "Seven heaven", "seven", 5, 1e6, 2e13, "seven_spins", 1, "A winning pattern of sevens also gives {v} free spin(s)"),
    ("bellsecs", "Bell tip", "bell", 6, 5e5, 9e12, "bell_secs", 2, "Every winning pattern of bells also pays {v} seconds of your income"),
    ("afterbuy", "Shopper's luck", "bag", 6, 4e4, 6e15, "after_buy", 0.25, "After you buy an upgrade, your next win pays {p}% more"),
    # 36.3: more rules of their own
    ("tipjar", "Tip jar", "bag", 8, 2e4, 3e14, "lose_secs", 0.5, "A spin that wins nothing still pays {v} seconds of your income"),
    ("bigwin", "Big winner", "star", 8, 5e5, 8e16, "big_win", 0.03, "A win of 25 times the bet or more pays {p}% more"),
    ("diamsecs", "Diamond tip", "gem2", 6, 1e6, 2e14, "diamond_secs", 3, "Every winning pattern of diamonds also pays {v} seconds of your income"),
    ("barsecs", "BAR tip", "bar", 6, 3e5, 5e13, "bar_secs", 2, "Every winning pattern of BARs also pays {v} seconds of your income"),
    ("megajack", "Mega jackpot", "crown", 6, 1e8, 1e19, "jackpot_mult", 0.5, "A jackpot pays {v} times more (5 times at first)"),
    ("tripleluck", "Triple luck", "dice", 5, 5e7, 5e18, "lucky_mult", 0.1, "A lucky double pays {p}% more than double"),
    ("freelunch", "Free lunch", "ticket", 6, 2e6, 3e16, "free_win", 0.10, "Wins from free spins pay {p}% more"),
    ("grandpay", "Grand payouts", "star", 8, 1e9, 5e25, "win_pct", 0.005, "Every win pays {p}% more"),
    ("deposit", "Fixed deposit", "vault", 10, 1e10, 1e44, "interest", 0.0002, "Interest: {r}% of your credits every second"),
    ("tokenvault", "Token vault", "magnet", 8, 1e12, 1e38, "token_pct", 0.05, "Ascending gives {p}% more Clover tokens"),
    ("insureplan", "Insurance plan", "umbrella", 8, 1e9, 1e30, "cashback", 0.015, "{p}% more of a lost bet comes back"),
    ("curator", "Curator", "book", 8, 1e10, 1e34, "collector", 0.0015, "Income +{p}% for every upgrade you own"),
    ("assembly", "Assembly line", "factory", 8, 1e10, 1e36, "industry", 0.004, "Income +{p}% for every generator you own"),
    ("turbo", "Turbocharger", "spiral", 8, 1e15, 1e45, "per_ascension", 0.01, "Income +{p}% for every time you ascended"),
    ("tycoon", "Tycoon", "building", 8, 1e20, 1e40, "income_pct", 8.0, "Income +{p}%"),
    ("conglom", "Conglomerate", "globe", 8, 1e41, 1e58, "income_pct", 30.0, "Income +{p}%"),
    ("empire", "Empire", "galaxy", 6, 1e59, 3e71, "income_pct", 120.0, "Income +{p}%"),
    # 36.3, second wave: more variety (income and offline lines, none of them touch the pay-out of the reels)
    ("nightshift", "Night shift", "moon", 8, 5e11, 5e36, "offline_pct", 0.05, "While the Toolbox is closed you earn {p}% more"),
    ("hoarder", "Hoarder", "bag", 8, 3e11, 3e37, "collector", 0.0012, "Income +{p}% for every upgrade you own"),
    ("foreman", "Foreman", "cog", 8, 4e11, 4e38, "industry", 0.003, "Income +{p}% for every generator you own"),
    ("veteran", "Veteran", "star", 8, 2e16, 2e46, "per_ascension", 0.008, "Income +{p}% for every time you ascended"),
    ("megafranchise", "Mega-franchise", "building", 8, 5e22, 5e42, "income_pct", 5.0, "Income +{p}%"),
    ("monopoly", "Monopoly", "vault", 6, 1e44, 1e57, "income_pct", 25.0, "Income +{p}%"),
    ("hyperloop", "Hyperloop", "bolt", 6, 1e60, 5e70, "income_pct", 90.0, "Income +{p}%"),
    ("savings2", "Savings plan", "vault", 8, 5e10, 5e40, "interest", 0.00015, "Interest: {r}% of your credits every second"),
    ("seedmoney", "Seed money", "magnet", 8, 3e13, 3e40, "token_pct", 0.04, "Ascending gives {p}% more Clover tokens"),
    ("buffer", "Safety net", "umbrella", 8, 5e10, 5e31, "cashback", 0.012, "{p}% more of a lost bet comes back"),
)


# Upgrades that belong to something the prestige web opens (36.2): they are not shown (and cannot be bought) until it is open. gate: "power" (a Powerups node
# was bought), "craft" (the Workbench), "garden" (the Greenhouse) or "fish" (the Fishing licence). Same columns as MECH_FAMILIES plus the gate.
GATED_FAMILIES = (
    ("orbcoil", "Orb coil", "orb", 6, 2e6, 2e15, "pu_rate", 0.10, "Power-ups show up {p}% more often", "power"),
    ("orbtank", "Orb tank", "hourglass", 6, 5e6, 5e15, "pu_time", 0.08, "Power-ups last {p}% longer", "power"),
    ("orbamp", "Orb amplifier", "bolt", 5, 2e7, 1e16, "pu_power", 0.06, "Power-ups are {p}% stronger", "power"),
    ("bench", "Better bench", "n_craft", 6, 1e8, 1e17, "craft_speed", 0.08, "Crafting is {p}% faster", "craft"),
    ("bulk", "Bulk parts", "bag", 5, 3e8, 3e16, "craft_save", 0.02, "Trinkets need {p}% fewer materials (up to 60% in all)", "craft"),
    ("polish", "Trinket polish", "star", 6, 5e8, 5e17, "trinket_power", 0.03, "Worn trinkets are {p}% stronger", "craft"),
    ("gsoil", "Rich soil", "sprout", 6, 1e7, 1e16, "garden_yield", 0.05, "Harvests are {p}% bigger", "garden"),
    ("gwater", "Sprinklers", "umbrella", 6, 2e7, 2e16, "garden_speed", 0.06, "The garden grows {p}% faster", "garden"),
    ("fbox", "Tackle box", "n_fish", 5, 5e7, 5e16, "fish_luck", 0.04, "Rare fish are {p}% more likely", "fish"),
    ("fmonger", "Fishmonger", "fcoin", 5, 1e8, 1e17, "fish_coin", 0.05, "Fish sell for {p}% more", "fish"),
    # 36.3
    ("gmut", "Pollen puffs", "sprout", 6, 3e7, 3e16, "garden_mut", 0.04, "Harvests have {p}% more chance of a seed of a rarer crop", "garden"),
    ("gcold", "Cold frames", "snowflake", 6, 1e9, 1e18, "garden_yield", 0.06, "Harvests are {p}% bigger", "garden"),
    ("glamps", "Sun lamps", "flame", 6, 5e9, 1e19, "garden_speed", 0.08, "The garden grows {p}% faster", "garden"),
    ("fsonar", "Sonar", "n_fish", 6, 1e8, 1e18, "fish_speed", 0.05, "Fish bite {p}% sooner", "fish"),
    ("ftape", "Ticker tape", "percent", 5, 2e8, 5e17, "fish_market", 0.04, "Stocks sell for {p}% more", "fish"),
    ("frobo", "Robo upgrades", "cog", 6, 3e8, 2e18, "fish_auto", 0.06, "The auto-fisher is {p}% faster", "fish"),
    ("fnight", "Night lanterns", "moon", 5, 5e8, 5e18, "fish_offline", 0.08, "The night net catches {p}% more while the Toolbox is closed", "fish"),
    ("fdesk", "Exchange desk", "fcoin", 5, 1e9, 1e19, "fish_xchg", 0.08, "Fish coins turn into {p}% more credits", "fish"),
    ("fmarket2", "Fish markets", "fcoin", 6, 2e9, 3e19, "fish_coin", 0.08, "Fish sell for {p}% more", "fish"),
    ("flure", "Glow lures", "n_fish", 6, 4e9, 4e19, "fish_luck", 0.06, "Rare fish are {p}% more likely", "fish"),
    ("cforge", "Hot forge", "flame", 6, 5e9, 5e18, "craft_speed", 0.10, "Crafting is {p}% faster", "craft"),
    ("cscrap", "Scrap bin", "bag", 5, 1e10, 1e19, "craft_save", 0.02, "Trinkets need {p}% fewer materials (up to 60% in all)", "craft"),
    ("cgem", "Gem setting", "gem", 6, 2e10, 2e20, "trinket_power", 0.04, "Worn trinkets are {p}% stronger", "craft"),
    ("wstub", "Ticket stubs", "ticket", 8, 1e9, 1e22, "gacha_ticket", 0.15, "Wish tickets turn up {p}% more often", "gacha"),
    ("orbfeed", "Orb feeder", "orb", 6, 5e9, 5e18, "pu_rate", 0.12, "Power-ups show up {p}% more often", "power"),
    ("orbdrum", "Orb drum", "hourglass", 6, 8e9, 8e18, "pu_time", 0.10, "Power-ups last {p}% longer", "power"),
    # 36.3, second wave: more farming and fishing
    ("gcompost", "Compost tea", "sprout", 6, 4e9, 4e18, "garden_yield", 0.07, "Harvests are {p}% bigger", "garden"),
    ("gseed", "Seed packets", "sprout", 6, 6e9, 6e18, "garden_mut", 0.05, "Harvests have {p}% more chance of a seed of a rarer crop", "garden"),
    ("gbees", "Beehives", "flame", 6, 1e10, 1e19, "garden_speed", 0.09, "The garden grows {p}% faster", "garden"),
    ("gdrip", "Drip lines", "umbrella", 6, 3e10, 3e19, "garden_yield", 0.08, "Harvests are {p}% bigger", "garden"),
    ("gtractor", "Tractors", "cog", 6, 8e10, 8e19, "garden_speed", 0.10, "The garden grows {p}% faster", "garden"),
    ("gglass", "Greenhouse glass", "snowflake", 6, 2e11, 2e20, "garden_yield", 0.10, "Harvests are {p}% bigger", "garden"),
    ("fnets", "Wide nets", "fcoin", 6, 5e9, 5e18, "fish_coin", 0.09, "Fish sell for {p}% more", "fish"),
    ("fcannon", "Chum cannons", "n_fish", 6, 8e9, 8e18, "fish_luck", 0.07, "Rare fish are {p}% more likely", "fish"),
    ("fboats", "Faster boats", "bolt", 6, 1.5e10, 1.5e19, "fish_speed", 0.06, "Fish bite {p}% sooner", "fish"),
    ("fcrew", "Deck crew", "cog", 6, 2.5e10, 2.5e19, "fish_auto", 0.08, "The auto-fisher is {p}% faster", "fish"),
    ("fcold", "Cold storage", "snowflake", 5, 4e10, 4e19, "fish_market", 0.06, "Stocks sell for {p}% more", "fish"),
    ("fbank", "Fish bank", "vault", 5, 6e10, 6e19, "fish_xchg", 0.09, "Fish coins turn into {p}% more credits", "fish"),
    ("flight", "Lighthouse", "moon", 5, 1e11, 1e20, "fish_offline", 0.10, "The night net catches {p}% more while the Toolbox is closed", "fish"),
    ("fsub", "Submarine", "orb", 6, 2e11, 2e20, "fish_luck", 0.09, "Rare fish are {p}% more likely", "fish"),
    ("wcoins", "Wishing coins", "ticket", 6, 1e11, 1e23, "gacha_ticket", 0.18, "Wish tickets turn up {p}% more often", "gacha"),
    ("cbench2", "Master bench", "n_craft", 6, 3e11, 3e20, "craft_speed", 0.12, "Crafting is {p}% faster", "craft"),
    ("cpolish2", "Mirror finish", "gem", 6, 6e11, 6e20, "trinket_power", 0.05, "Worn trinkets are {p}% stronger", "craft"),
)
# the families of 36.3 (the first 7 of MECH_FAMILIES and the first 10 of GATED_FAMILIES are older): their garden materials are drawn from all crops, the older ones
# keep the materials they always had
NEW_FAMILY_KEYS = frozenset(f[0] for f in MECH_FAMILIES[7:]) | frozenset(f[0] for f in GATED_FAMILIES[10:])
# the older Power-up upgrades only make sense with orbs, so they are gated too
GATE_OF_FAMILY = {"puradar": "power", "pubattery": "power", "pucore": "power"}


# New symbols for the reels (upgrades): (symbol, upgrade name, icon, price, text). Every one has to be bought after the one before it.
SYMBOL_UPGRADES = (
    ("star", "Star symbol", "star", 4000, "A Star joins the reels: three in a row pay 350 times the bet on that pattern."),
    ("horseshoe", "Horseshoe symbol", "horseshoe", 3e6, "A Horseshoe joins the reels: three in a row pay 850 times the bet."),
    ("heart", "Heart symbol", "heart", 2e9, "A Heart joins the reels: three in a row pay 1,000 times the bet."),
    ("crown", "Crown symbol", "crown", 1.5e13, "A Crown joins the reels: three in a row pay 5,200 times the bet."),
)


def _describe(text, v):
    return text.format(v=fmt(v), p=("%g" % round(v * 100, 2)), r=("%g" % round(v * 100, 3)))


GATE_TEXT = {"power": "a Powerups node is bought", "craft": "you have a Workbench", "garden": "the Greenhouse is open", "fish": "Fishing is open", "gacha": "the Shrine is open"}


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
    for key, name, icon, tiers, first, last, eff, per, text in MECH_FAMILIES:
        growth = (float(last) / float(first)) ** (1.0 / (tiers - 1))
        prev = None
        for t in range(tiers):
            cost = _r2(first * growth ** t)
            uid = "%s_%d" % (key, t + 1)
            ups.append({"id": uid, "family": key, "tier": t + 1, "name": "%s %s" % (name, roman(t + 1)), "icon": icon, "kind": "plain",
                        "cost": cost, "effect": (eff, per), "requires": prev, "desc": _describe(text, per) + "."})
            prev = uid
    for key, name, icon, tiers, first, last, eff, per, text, gate in GATED_FAMILIES:
        growth = (float(last) / float(first)) ** (1.0 / (tiers - 1))
        prev = None
        for t in range(tiers):
            cost = _r2(first * growth ** t)
            uid = "%s_%d" % (key, t + 1)
            ups.append({"id": uid, "family": key, "tier": t + 1, "name": "%s %s" % (name, roman(t + 1)), "icon": icon, "kind": "plain",
                        "cost": cost, "effect": (eff, per), "requires": prev, "desc": _describe(text, per) + ".", "gate": gate})
            prev = uid
    ups.append({"id": "vertical", "family": "vertical", "tier": 1, "name": "Vertical matches", "icon": "columns", "kind": "plain", "cost": _r2(6000),
                "effect": ("vertical", 1), "requires": None,
                "desc": "Columns count as winning patterns too: three or more of a kind going down a reel pay. More patterns also cost more per spin."})
    ups.append({"id": "hairtrigger", "family": "pitytune", "tier": 6, "name": "Hair trigger", "icon": "dice", "kind": "plain", "cost": _r2(2e8),
                "effect": ("pity_early", 1), "requires": "pitytune_3",
                "desc": "The soft pity luck boost already starts after one dead spin instead of two."})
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
        if "gate" not in u:
            u["gate"] = GATE_OF_FAMILY.get(u["family"])
        elif u["gate"]:
            u["desc"] += " (Shown once %s.)" % GATE_TEXT[u["gate"]]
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
         "industry": 0.0, "refund": 0.0, "offline_pct": 0.0, "per_ascension": 0.0,
         "vertical": 0, "row_pct": 0.0, "diag_pct": 0.0, "col_pct": 0.0, "pity_pct": 0.0, "pity_early": 0, "seven_spins": 0, "bell_secs": 0.0, "after_buy": 0.0,
         "craft_speed": 0.0, "craft_save": 0.0, "trinket_power": 0.0, "garden_yield": 0.0, "garden_speed": 0.0, "fish_luck": 0.0, "fish_coin": 0.0,
         "lose_secs": 0.0, "big_win": 0.0, "diamond_secs": 0.0, "bar_secs": 0.0, "jackpot_mult": 0.0, "lucky_mult": 0.0, "free_win": 0.0,
         "garden_mut": 0.0, "fish_speed": 0.0, "fish_market": 0.0, "fish_auto": 0.0, "fish_offline": 0.0, "fish_xchg": 0.0, "gacha_ticket": 0.0}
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
TOKEN_DIVISOR = 1e12                                        # the first Clover token needs a run worth this many credits
TOKEN_GROWTH = 1.25                                         # and every next token costs this many times (x1.25) the one before it (36.2: exponential; anywhere between 1.05 and 1.5 is sensible, this is the one number to tune)
TOKEN_PER_LIFETIME = 0.02                                   # every token ever earned adds 2% to the income


def tokens_for(run_credits, token_pct=0.0, owned=0):
    """The Clover tokens that the credits of THIS run are worth when you already own `owned` tokens (36.2: not what you earned over all runs). The next token
    costs TOKEN_DIVISOR x TOKEN_GROWTH^owned credits, the one after that x TOKEN_GROWTH more, and so on, so a rich run gives several at once but the more tokens you
    own the dearer the next one is. The Token magnet etc. multiply the number."""
    first = TOKEN_DIVISOR * TOKEN_GROWTH ** max(0, int(owned))
    if run_credits < first:
        return 0
    n = math.log(run_credits * (TOKEN_GROWTH - 1.0) / first + 1.0) / math.log(TOKEN_GROWTH)
    return int(math.floor((n + 1e-9) * (1.0 + token_pct)))


def credits_for_token(owned, token_pct=0.0):
    """The credits one run must be worth for the next token (you own `owned` of them), with the token bonus counted."""
    first = TOKEN_DIVISOR * TOKEN_GROWTH ** max(0, int(owned))
    return first * (TOKEN_GROWTH ** (1.0 / (1.0 + token_pct)) - 1.0) / (TOKEN_GROWTH - 1.0)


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
    ("Fishing", "#3ad0d8", "fish", (1, 1, 1, 1, 1, 1, 1, 1)),
    ("Powerups", "#ffb020", "powerup", (1, 1, 1, 1, 1, 1, 1, 1)),
    ("Crafting", "#d9a066", "craft", (1, 1, 1, 1, 1, 1, 1, 1)),
    ("Shrine", "#ffe08a", "gacha", (1, 1, 1, 1, 1, 1, 1, 1)),
    # 36.3: six Mastery arms. They grow out of the last node of an older arm, are optional (The Threshold does not ask for them) and every node says what it does
    ("Harvest", "#a8e060", "mastery", (0,) * 8),
    ("Deep sea", "#2fb8ff", "mastery", (0,) * 8),
    ("Artisan", "#e0a050", "mastery", (0,) * 8),
    ("Wishes", "#fff0a0", "mastery", (0,) * 8),
    ("Empire", "#ffc83a", "mastery", (0,) * 8),
    ("Orb mastery", "#ff9a60", "mastery", (0,) * 8),
)
OLD_BRANCHES = 17                                           # the arms before 36.3
RING_COST = (1, 2, 3, 5, 8, 13, 21, 34)                     # tokens for the nodes of ring 1..8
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
    "Fishing": ("Fishing licence", "Sharp hooks", "Fish market", "Stock exchange", "Robo-angler", "Currency swap", "Night nets", "Poseidon's gift"),
    "Powerups": ("Orb radar", "Lucky lantern", "Flash sale", "Frenzy engine", "Time warp", "Vault orb", "Ticket orb", "Orb apex"),
    "Shrine": ("Wishing well", "Offering bowl", "Second altar", "Prayer beads", "Devotion", "Third altar", "Starlight", "Heaven's gate"),
    "Crafting": ("Workbench", "Sharp tools", "Smith's eye", "Spare parts", "Master forge", "Enchanting table", "Rune carving", "Legendary forge"),
    "Grid": ("Fourth row", "Fourth reel", "Fifth reel", "Fifth row", "Ruby symbol", "Sixth reel", "Seventh reel", "Comet symbol"),
}
# Mastery arms (36.3): per arm 8 nodes (name, effect key, value, extra effects). The arm opens when the last node of the arm it grows out of is owned.
MASTERY = {
    "Harvest": (("Compost heap", "garden_yield", 0.25, ()), ("Pollen drift", "garden_mut", 0.05, ()), ("Warm frames", "garden_speed", 0.30, ()),
                ("Terraces", "garden_plots", 2, ()), ("Bumper crops", "garden_yield", 0.50, ()), ("Wild seeds", "garden_mut", 0.10, ()),
                ("Endless summer", "garden_speed", 0.60, ()), ("Horn of plenty", "garden_yield", 1.00, (("garden_mut", 0.10),))),
    "Deep sea": (("Trawler", "fish_luck", 0.30, ()), ("Fish stalls", "fish_coin", 0.30, ()), ("Sonar ping", "fish_speed", 0.15, ()),
                 ("Robo shoal", "fish_auto", 0.30, ()), ("Ticker feed", "fish_market", 0.10, ()), ("Offshore account", "fish_xchg", 0.25, ()),
                 ("Lantern fleet", "fish_offline", 0.30, ()), ("Kraken pact", "fish_luck", 1.00, (("fish_coin", 0.50),))),
    "Artisan": (("Quick hands", "craft_speed", 0.50, ()), ("Scrap hoarding", "craft_save", 0.10, ()), ("Fine polish", "trinket_power", 0.15, ()),
                ("Fourth hook", "trinket_slots", 1, ()), ("Assembly bench", "craft_speed", 1.00, ()), ("Hidden pocket", "craft_save", 0.15, ()),
                ("Fifth hook", "trinket_slots", 1, ()), ("Masterwork", "trinket_power", 0.50, (("craft_speed", 0.50),))),
    "Wishes": (("Wish jar", "gacha_ticket", 0.50, ()), ("Lucky star", "gacha_rate", 0.25, ()), ("Echo of grace", "gacha_power", 0.25, ()),
               ("Free wish", "gacha_free", 0.05, ()), ("Fate thread", "gacha_pity", 8, ()), ("Heavy stars", "gacha_ticket", 1.00, ()),
               ("Second chance", "gacha_free", 0.10, ()), ("Constellation", "gacha_power", 0.50, (("gacha_rate", 0.25),))),
    "Empire": (("Branch office", "income_pct", 3.0, ()), ("Sweet deals", "win_pct", 0.01, ()), ("Savings plan", "interest", 0.0004, ()),
               ("Head hunters", "token_pct", 0.25, ()), ("Holding company", "income_pct", 6.0, ()), ("Big bets", "jackpot", 0.01, ()),
               ("Free ride", "free_spin", 0.02, ()), ("World trade", "income_pct", 15.0, (("win_pct", 0.015),))),
    "Orb mastery": (("Orb magnet", "pu_rate", 0.30, ()), ("Long glow", "pu_time", 0.30, ()), ("Hard hit", "pu_power", 0.20, ()),
                    ("Orb storm", "pu_rate", 0.50, ()), ("Slow burn", "pu_time", 0.50, ()), ("Heavy hit", "pu_power", 0.30, ()),
                    ("Orb swarm", "pu_rate", 0.80, ()), ("Orb crown", "pu_power", 0.60, (("pu_time", 0.50),))),
}
NODE_NAMES.update({arm: tuple(n[0] for n in nodes) for arm, nodes in MASTERY.items()})
GARDEN_EFFECTS = {1: ("garden", 1), 2: ("garden_plots", 3), 3: ("garden_speed", 0.25), 4: ("garden_mut", 0.08), 5: ("garden_plots", 3),
                  6: ("garden_speed", 0.5), 7: ("garden_yield", 0.5), 8: ("garden_speed", 1.0)}
# Fishing (36.2): the licence opens the Fishing tab for good, the Stock exchange opens the market, the Currency swap opens the exchange of Fish coins for credits
FISH_EFFECTS = {1: ("fish_open", 1), 2: ("fish_speed", 0.10), 3: ("fish_coin", 0.25), 4: ("fish_stocks", 1), 5: ("fish_auto", 0.30),
                6: ("fish_exchange", 1), 7: ("fish_offline", 0.25), 8: ("fish_luck", 1.50)}
FISH_EXTRA = {4: (("fish_market", 0.05),), 6: (("fish_xchg", 0.50),), 1: (("fish_luck", 0.15),)}
# Powerups (36.2): every node opens one kind of power-up (the orbs only show up for the kinds that were opened), the later ones are the stronger ones
POWER_EFFECTS = {1: ("pu_unlock", "cash"), 2: ("pu_unlock", "lucky"), 3: ("pu_unlock", "sale"), 4: ("pu_unlock", "frenzy"), 5: ("pu_unlock", "warp"),
                 6: ("pu_unlock", "vault"), 7: ("pu_unlock", "spins"), 8: ("pu_power", 0.5)}
POWER_EXTRA = {8: (("pu_rate", 0.5),)}
# Crafting (36.2): the Workbench opens the crafting page (it needs the Greenhouse); the others make crafting faster and cheaper and open rarer trinkets
CRAFT_EFFECTS = {1: ("craft", 1), 2: ("craft_speed", 0.5), 3: ("craft_tier", 2), 4: ("craft_save", 0.15), 5: ("craft_tier", 3),
                 6: ("trinket_power", 0.25), 7: ("craft_tier", 4), 8: ("craft_tier", 5)}
CRAFT_EXTRA = {8: (("trinket_power", 0.25),)}
# Shrine (36.2): the Wishing well opens the Shrine (a gacha of divine blessings); the others give more tickets, more places for blessings, a kinder pity and stronger blessings
GACHA_EFFECTS = {1: ("gacha", 1), 2: ("gacha_ticket", 0.5), 3: ("gacha_slot", 2), 4: ("gacha_pity", 10), 5: ("gacha_power", 0.25), 6: ("gacha_slot", 3),
                 7: ("gacha_rate", 0.5), 8: ("gacha_free", 0.10)}
GACHA_EXTRA = {8: (("gacha_power", 0.25),)}
PERMANENT = ("n12_1", "n13_1") + tuple("n17_%d" % r for r in range(1, 9))      # 36.3: the whole Harvest Mastery arm stays too (permanent farming upgrades)                              # nodes that a Transcend does not take away: the Greenhouse and the Fishing licence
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
    if key == "fish":                                       # fishing: the licence, faster bites, more Fish coins, the stock market, the auto-fisher, the exchange, night nets
        return FISH_EFFECTS[ring]
    if key == "powerup":
        return POWER_EFFECTS[ring]
    if key == "craft":
        return CRAFT_EFFECTS[ring]
    if key == "gacha":
        return GACHA_EFFECTS[ring]
    if key == "mastery":
        _n, k, v, _x = MASTERY[BRANCHES[b][0]][ring - 1]
        return (k, v)
    if key == "grid":                                       # a taller grid, more reels, and two more symbols
        return (GRID_EFFECTS[ring], 1)
    if key == "spark":                                      # odd rings: free spins, even rings: jackpot chance
        return ("free_spin" if ring % 2 == 1 else "jackpot", v)
    return (key, v)


SYMBOL_PAY = {"star": 350, "horseshoe": 850, "heart": 1000, "crown": 5200, "ruby": 5800, "comet": 6300}     # what three of the new symbols pay (x the bet)


def _sym_pay(sym):
    return SYMBOL_PAY[sym]


POWER_TEXT = {"cash": "Opens power-up orbs, starting with the Cash drop (some seconds of your income, right now).",
              "lucky": "Opens the Lucky streak orb: every win pays more for a while.",
              "sale": "Opens the Flash sale orb: every upgrade costs less for a while.",
              "frenzy": "Opens the Frenzy orb: your income is multiplied for a while.",
              "warp": "Opens the Time warp orb: 10 minutes of your income, right now.",
              "vault": "Opens the Vault orb: a whole hour of your income, right now.",
              "spins": "Opens the Free spins orb: a few spins that cost nothing."}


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
    if k == "fish_open":
        return "Opens the Fishing tab: catch exotic fish, sell them for Fish coins. Fishing stays open for ever, also after a Transcend."
    if k == "fish_stocks":
        return "Opens the Stock market in the Fishing tab (and stocks sell for 5% more)."
    if k == "fish_exchange":
        return "Opens the exchange: one Fish coin turns into 0.01% of your credits (and 50% more than that)."
    if k == "pu_unlock":
        return POWER_TEXT[v]
    if k == "gacha":
        return "Opens the Shrine: wish for divine blessings with the Wish tickets you find (big wins, fishing treasure, harvests). One blessing can be used at first; each has a price too."
    if k == "gacha_ticket":
        return "Wish tickets turn up %g%% more often (big wins, treasure chests, harvests)." % round(v * 100, 2)
    if k == "gacha_slot":
        return "A %s place for a blessing at the Shrine (%d places in all)." % ("second" if v == 2 else "third", v)
    if k == "gacha_pity":
        return "The 5-star soft pity starts %d wishes sooner." % v
    if k == "gacha_power":
        return "Blessings give %g%% more of the good they do (the price stays)." % round(v * 100, 2)
    if k == "gacha_rate":
        return "The base chance of a 5-star is %g%% higher." % round(v * 100, 2)
    if k == "gacha_free":
        return "%g%% of the wishes cost no ticket." % round(v * 100, 2)
    if k == "craft":
        return "Opens the Crafting page: build trinkets from garden materials. Three trinkets can be worn at a time. Needs the Greenhouse."
    if k == "craft_speed":
        return "Crafting is %g%% faster." % round(v * 100, 2)
    if k == "craft_tier":
        return "You can craft %s trinkets." % ("uncommon", "rare", "epic", "legendary")[v - 2]
    if k == "craft_save":
        return "Crafting uses %g%% fewer materials." % round(v * 100, 2)
    if k == "trinket_power":
        return "Worn trinkets are %g%% stronger." % round(v * 100, 2)
    if k == "fish_luck":
        return "Rare fish are %g%% more likely." % round(v * 100, 2)
    if k == "fish_speed":
        return "Fish bite %g%% sooner." % round(v * 100, 2)
    if k == "fish_coin":
        return "Every fish sells for %g%% more Fish coins." % round(v * 100, 2)
    if k == "fish_market":
        return "Stocks sell for %g%% more." % round(v * 100, 2)
    if k == "fish_auto":
        return "The auto-fisher is %g%% faster." % round(v * 100, 2)
    if k == "fish_xchg":
        return "Fish coins turn into %g%% more credits." % round(v * 100, 2)
    if k == "fish_offline":
        return "The night net catches %g%% more while the Toolbox is closed." % round(v * 100, 2)
    if k == "trinket_slots":
        return "One more place to wear a trinket."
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


# How the web grows (36.2): only three nodes touch the core (the starters); every other branch grows out of a node of another branch, so the web expands the
# further you go. {branch: (the branch it grows out of, the ring of that branch it needs)}. The stat branches and the ones that open a system are one tree now.
STARTERS = ("Fortune", "Garden", "Fishing")
GROWS_FROM = {
    "Winnings": ("Fortune", 2), "Interest": ("Fortune", 4), "Luck": ("Winnings", 3), "Head start": ("Interest", 3), "Spark": ("Luck", 4),
    "Crafting": ("Garden", 2), "Shrine": ("Crafting", 3), "Grid": ("Garden", 4), "Ascension": ("Garden", 6),
    "Automation": ("Fishing", 2), "Trade": ("Fishing", 4), "Powerups": ("Automation", 3), "Surge": ("Powerups", 3), "Machine": ("Fishing", 6),
    "Harvest": ("Garden", 8), "Deep sea": ("Fishing", 8), "Artisan": ("Crafting", 8), "Wishes": ("Shrine", 8), "Empire": ("Fortune", 8), "Orb mastery": ("Powerups", 8),
}
STEP = 68.0                                                 # the distance between two depths of the web
FIRST = 84.0                                                # the distance of the first depth from the core


def _build_web():
    """The web is a tree that fans out from the core like a spider web: every branch is an arm, a branch that grows out of another one forks off its arm, and every
    node sits at the depth (distance from the core) of the number of steps from the core, in the wedge of its own part of the tree, so that no thread ever crosses
    another one or runs through a node. Every node sits a little off its place (always the same, a fixed seed)."""
    rng = random.Random(20261221)
    names = [b[0] for b in BRANCHES]
    nodes = {CENTER: {"id": CENTER, "name": "The Core", "branch": -1, "ring": 0, "x": 0.0, "y": 0.0, "cost": 0, "effect": ("none", 0),
                      "desc": "Where every ascension starts. Three nodes touch the core: Pocket change, the Greenhouse and the Fishing licence. Everything else grows out of them. When every node is yours, the core turns into a void.",
                      "links": [], "color": "#ffffff", "coins": 0, "permanent": False, "extra": ()}}
    # 1. the nodes and their parents
    parent = {}
    for b, (nm, color, _key, _vals) in enumerate(BRANCHES):
        prev = CENTER
        if nm in GROWS_FROM:
            pn, pr = GROWS_FROM[nm]
            prev = "n%d_%d" % (names.index(pn), pr)
        for ring in range(1, RINGS + 1):
            eff = _node_effect(b, ring)
            if nm == "Automation":
                name = AUTO_NAMES[ring - 1]
            elif nm == "Machine":
                name = MACHINE_NAMES[ring - 1]
            else:
                name = NODE_NAMES[nm][ring - 1]
            nid = "n%d_%d" % (b, ring)
            extra = {"Fishing": FISH_EXTRA, "Powerups": POWER_EXTRA, "Crafting": CRAFT_EXTRA, "Shrine": GACHA_EXTRA}.get(nm, {}).get(ring, ())
            if nm in MASTERY:
                extra = MASTERY[nm][ring - 1][3]
            coins = sfi.node_coins(ring) if nm == "Fishing" else sfi.other_node_coins(ring)
            nodes[nid] = {"id": nid, "name": name, "branch": b, "ring": ring, "x": 0.0, "y": 0.0,
                          "cost": RING_COST[ring - 1], "effect": eff, "desc": _node_text(b, ring, eff), "links": [prev],
                          "color": color, "coins": coins, "permanent": nid in PERMANENT, "extra": tuple(extra), "optional": nm in MASTERY}
            if nm in MASTERY and extra:
                nodes[nid]["desc"] += " " + " ".join(_node_text(b, ring, e) for e in extra)
            if nm in MASTERY:
                nodes[nid]["desc"] += " (A Mastery node: The Threshold does not need it.)"
            parent[nid] = prev
            if nm == "Fishing" and ring == 6:
                nodes[nid]["desc"] = "Opens the exchange: one Fish coin turns into 0.01% of your credits (50% more with this node)."
            if nm == "Fishing" and ring == 1:
                nodes[nid]["desc"] += " Rare fish are 15% more likely."
            if nm == "Powerups" and ring == 8:
                nodes[nid]["desc"] = "Every power-up is 50% stronger and orbs show up 50% more often."
            if nm == "Shrine" and ring == 8:
                nodes[nid]["desc"] += " Blessings give 25% more good too."
            if nm == "Crafting" and ring == 8:
                nodes[nid]["desc"] += " Worn trinkets are 25% stronger too."
            if nid in PERMANENT:
                nodes[nid]["desc"] += " A Transcend does not take this node away."
            if coins:
                nodes[nid]["desc"] += "  (Costs %s Fish coins too.)" % format(coins, ",")
            prev = nid
    kids = {nid: [] for nid in nodes}
    for nid, par in parent.items():
        kids[par].append(nid)
    # 2. how much room every part of the tree needs (a leaf needs one wedge) and the depth of every node
    weight, depth = {}, {CENTER: 0}

    def measure(nid):
        for c in kids[nid]:
            depth[c] = depth[nid] + 1
            measure(c)
        weight[nid] = max(1, sum(weight[c] for c in kids[nid]))
    measure(CENTER)
    # 3. the wedges: a node splits its wedge between its next node and the branches that fork off it (the next node in the middle, the forks on both sides)
    ang, half = {}, {}

    def place(nid, a0, a1):
        ang[nid] = (a0 + a1) / 2.0
        half[nid] = (a1 - a0) / 2.0
        ch = kids[nid]
        if not ch:
            return
        if nid == CENTER:
            order = [nodes_id for nodes_id in ("n%d_1" % names.index(n) for n in STARTERS)]
            ws = [1.0 for c in order]
        else:
            chain = [c for c in ch if nodes[c]["branch"] == nodes[nid]["branch"]]
            forks = [c for c in ch if c not in chain]
            order, left = [], True
            for f in forks:                                    # forks go left and right of the chain
                (order.insert(0, f) if left else order.append(f))
                left = not left
            for c in chain:
                order.insert(len(order) // 2, c)
            ws = [float(weight[c]) for c in order]
        tot = sum(ws)
        x = a0
        for c, w in zip(order, ws):
            place(c, x, x + (a1 - a0) * w / tot)
            x += (a1 - a0) * w / tot
    place(CENTER, -math.pi / 2 - math.pi, -math.pi / 2 + math.pi)
    for nid, n in nodes.items():
        if nid == CENTER:
            continue
        r = FIRST + (depth[nid] - 1) * STEP + rng.uniform(-6, 6)
        a = ang[nid] + rng.uniform(-0.01, 0.01)
        n["x"], n["y"] = r * math.cos(a), r * math.sin(a)
    _spread(nodes, 62.0)
    # the last node sits IN the core: once every other node of the web is yours the core turns into a void and The Threshold is what is left to buy there
    nodes[TRANSCEND_NODE] = {"id": TRANSCEND_NODE, "name": "The Threshold", "branch": -2, "ring": RINGS + 1, "x": 0.0, "y": 0.0, "cost": TRANSCEND_COST,
                             "effect": ("transcend", 1), "desc": "The core has turned into a void. Buying this opens the Transcend screen (a last reset for Aether and the 10 Aether upgrades).",
                             "links": [CENTER], "color": "#b48cff", "coins": sfi.THRESHOLD_COINS, "permanent": False, "extra": ()}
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


def void_open(owned):
    """True when every node of the web (but The Threshold) is owned: the core is a void then, and The Threshold sits in it."""
    return all(n in owned for n in NODES if n not in (CENTER, TRANSCEND_NODE) and not NODES[n].get("optional"))


def can_reach(owned, nid):
    """True when node `nid` is next to the core or to a node in `owned` (The Threshold: when all the others are owned)."""
    if nid == TRANSCEND_NODE:
        return void_open(owned)
    return any(o == CENTER or o in owned for o in ADJ[nid])


def prestige_bonus(owned):
    b = {"income_pct": 0.0, "win_pct": 0.0, "interest": 0.0, "cashback": 0.0, "lucky": 0.0, "start_credits": 0, "token_pct": 0.0,
         "machine": 0.0, "machine_nodes": 0, "auto": 0, "lever": 0, "autobuy": False, "offline": 0.0, "offline_hours": 0,
         "pu_rate": 0.0, "pu_time": 0.0, "pu_power": 0.0, "discount": 0.0, "free_spin": 0.0, "jackpot": 0.0, "transcend": False,
         "grid_rows": 0, "grid_cols": 0, "add_ruby": 0, "add_comet": 0,
         "garden": 0, "garden_plots": 0, "garden_speed": 0.0, "garden_mut": 0.0, "garden_yield": 0.0,
         "fish_luck": 0.0, "fish_speed": 0.0, "fish_coin": 0.0, "fish_market": 0.0, "fish_auto": 0.0, "fish_xchg": 0.0, "fish_offline": 0.0,
         "fish_open": 0, "fish_stocks": 0, "fish_exchange": 0, "pu_kinds": set(), "craft": 0, "craft_speed": 0.0, "craft_tier": 0, "craft_save": 0.0,
         "trinket_power": 0.0, "breed_speed": 0.0, "gacha": 0, "gacha_slots": 1, "gacha_ticket": 0.0, "gacha_pity": 0, "gacha_power": 0.0, "gacha_rate": 0.0,
         "gacha_free": 0.0, "trinket_slots": 0}
    for sym in ("star", "horseshoe", "heart", "crown"):
        b["add_" + sym] = 0
    levers = []
    for nid in owned:
        n = NODES.get(nid)
        if not n or nid == CENTER:
            continue
        k, v = n["effect"]
        for ek, ev in n.get("extra", ()):
            b[ek] += ev
        if k == "transcend":
            b["transcend"] = True
        elif k == "pu_unlock":
            b["pu_kinds"].add(v)
        elif k == "craft_tier":
            b["craft_tier"] = max(b["craft_tier"], v)
        elif k == "gacha":
            b["gacha"] = 1
        elif k == "gacha_slot":
            b["gacha_slots"] = max(b["gacha_slots"], v)
        elif k == "craft":
            b["craft"] = 1
            b["craft_tier"] = max(b["craft_tier"], 1)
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
