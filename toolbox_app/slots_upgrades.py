"""The upgrades and the prestige web of the incremental slot machine (no Tk in here, so it can be tested without a window).

Regular upgrades: UPGRADES is a list of one-time purchases, sorted by price, from 60 credits up to the last one for 999 sextillion
(999,000,000,000,000,000,000,000). They come in chains ("families"): tier 2 of a family can be bought only after tier 1. Each upgrade has an
`effect` = (key, value); bonus(owned) adds them all up.

Prestige: the player ascends (everything is reset) and gets Clover tokens from the credits earned in all runs (tokens_for). The tokens are spent
on the nodes of a spider web (NODES): a node can be bought when it is next to one that is owned (the centre is owned for free). Their effects are
permanent. prestige_bonus(nodes) adds them up."""
import math

PRICE_TOP = 999 * 10 ** 21                                  # the price of the last upgrade: 999 sextillion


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


def fmt(n):
    """A number in words for the text of the upgrades: 1,234 / 5.6 million / 3.2 sextillion."""
    n = float(n)
    for size, word in ((1e24, "septillion"), (1e21, "sextillion"), (1e18, "quintillion"), (1e15, "quadrillion"), (1e12, "trillion"),
                       (1e9, "billion"), (1e6, "million")):
        if abs(n) >= size:
            v = n / size
            return ("%g %s" % (round(v, 2), word)) if v < 1000 else "%g %s" % (round(v, 0), word)
    return format(int(round(n)), ",") if n >= 100 or n == int(n) else ("%g" % round(n, 2))


def short_number(n):
    """A number for small displays: whole up to 99,999,999, then 123.4M, 1.23B, 4.5T, 1.2Qa, 3.4Qi, 5.6Sx, 7.8Sp (1e27 and up: 1.00e+27)."""
    n = int(n)
    if abs(n) < 10 ** 8:
        return "%d" % n
    if abs(n) >= 10 ** 27:
        return "%.2e" % n
    for size, unit in ((1e24, "Sp"), (1e21, "Sx"), (1e18, "Qi"), (1e15, "Qa"), (1e12, "T"), (1e9, "B"), (1e6, "M")):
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

# the other families: (key, name, icon, tiers, first price, price growth, effect key, value per tier, text of one tier)
FAMILIES = (
    ("refill", "Bigger refill", "hand", 6, 90, 3.0, "refill_add", 25, "Refill gives {v} more credits"),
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
    for key, name, icon, tiers, first, growth, eff, per, text in FAMILIES:
        prev = None
        for t in range(tiers):
            cost = _r2(first * growth ** t)
            uid = "%s_%d" % (key, t + 1)
            ups.append({"id": uid, "family": key, "tier": t + 1, "name": "%s %s" % (name, roman(t + 1)), "icon": icon, "kind": "plain",
                        "cost": cost, "effect": (eff, per), "requires": prev, "desc": _describe(text, per) + "."})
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
    b = {"refill_add": 0, "win_pct": 0.0, "cherry": 0, "cashback": 0.0, "lucky": 0.0, "betshare": 0.0, "interest": 0.0, "spin_secs": 0.0,
         "income_pct": 0.0, "income_flat": 0.0, "omega": 0}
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
}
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
    return (key, v)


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
    if k == "auto":
        return AUTO_TEXT[ring - 1] + "."
    return ""


def _build_web():
    nodes = {CENTER: {"id": CENTER, "name": "The Core", "branch": -1, "ring": 0, "x": 0.0, "y": 0.0, "cost": 0, "effect": ("none", 0),
                      "desc": "Where every ascension starts. Spend your Clover tokens on the nodes next to it, and then next to those.",
                      "links": [], "color": "#ffffff"}}
    nb = len(BRANCHES)
    for b in range(nb):
        ang = -math.pi / 2 + 2 * math.pi * b / nb
        prev = CENTER
        for ring in range(1, RINGS + 1):
            r = 46 + ring * 40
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
    # the strands of the web: neighbouring spokes are tied together on rings 2, 4, 6 and 8 (and the nodes in between get a thread)
    for b in range(nb):
        c = (b + 1) % nb
        for ring in (2, 4, 6, 8):
            nodes["n%d_%d" % (b, ring)]["links"].append("n%d_%d" % (c, ring))
    # the neighbour list in both directions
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
         "machine": 0.0, "machine_nodes": 0, "auto": 0, "lever": 0, "autobuy": False, "offline": 0.0, "offline_hours": 0}
    levers = []
    for nid in owned:
        n = NODES.get(nid)
        if not n or nid == CENTER:
            continue
        k, v = n["effect"]
        if k == "start_credits":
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
