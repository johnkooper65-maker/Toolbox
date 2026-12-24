"""The slot machine, part 3: power-ups, Transcend (Aether and the 10 Aether upgrades), skins, effects and the Toolbox unlocks.
Pure data and small functions (no tkinter); the rules that use them are in silly_more.py (SlotMachine)."""
import math

# ================================================================ power-ups (orbs that show up now and then; click one to use it)
ORB_FIRST = 45.0                                    # seconds until the first orb of a session
ORB_EVERY = 150.0                                   # seconds between orbs (shorter with the Surge branch and Power-up radar)
ORB_LIFE = 14.0                                     # an orb stays this long before it floats away
# kind -> (name, short, colour, base value, base seconds (0 = instant), text with {v} = the value and {s} = the seconds)
POWERUPS = {
    "frenzy": ("Frenzy", "x7", "#ffb020", 7, 30, "Income x{v} for {s} seconds."),
    "lucky": ("Lucky streak", "x2", "#7dff8a", 2, 25, "Every win pays x{v} for {s} seconds."),
    "spins": ("Free spins", "2", "#ff6bd6", 2, 0, "The next {v} spins cost nothing."),
    "cash": ("Cash drop", "$", "#ffe14a", 60, 0, "{v} seconds of your income, right now."),
    "warp": ("Time warp", ">>", "#5ad1ff", 600, 0, "{v} seconds (10 minutes) of your income, right now."),
    "vault": ("Vault orb", "$$", "#ffd23f", 3600, 0, "{v} seconds (an hour) of your income, right now."),
    "sale": ("Flash sale", "%", "#c58bff", 50, 30, "Every upgrade costs {v}% less for {s} seconds."),
}
POWERUP_ORDER = ("cash", "lucky", "sale", "frenzy", "warp", "vault", "spins")        # in the order that the Powerups branch of the prestige web opens them
POWERUP_WEIGHT = {"frenzy": 3, "lucky": 3, "spins": 1, "cash": 4, "warp": 2, "sale": 2, "vault": 1}
FREE_SPIN_SHARE = 0.5                               # a free-spins orb is not as strong as the others: more power adds only this share of it per step (it was far too strong)
FREE_SPIN_CAP = 8                                   # and it never gives more than this many spins


def power_value(kind, strength):
    """What a power-up gives with `strength` (1.0 = normal, 2.0 = twice as strong)."""
    base = POWERUPS[kind][3]
    if kind == "frenzy":
        return 1 + (base - 1) * strength                    # x7 -> x13 at strength 2
    if kind == "lucky":
        return 1 + (base - 1) * strength
    if kind == "sale":
        return min(80, int(round(base * strength)))
    if kind == "spins":
        return max(1, min(FREE_SPIN_CAP, int(round(base * (1.0 + (strength - 1.0) * FREE_SPIN_SHARE)))))
    return int(round(base * strength))


def power_seconds(kind, longer):
    return POWERUPS[kind][4] * (1.0 + longer)


def power_text(kind, strength=1.0, longer=0.0):
    v = power_value(kind, strength)
    s = int(round(power_seconds(kind, longer)))
    return POWERUPS[kind][5].format(v=("%g" % v), s=s)


# ================================================================ Transcend: Aether and the 10 Aether upgrades
TRANSCEND_MIN_TOKENS = 100                          # (the Threshold node costs as much, so this is the real gate)
FINALE_AT = 10                                      # the special animation shows when you transcend this many times


def aether_gain(claimed):
    """The Aether a Transcend gives for the Clover tokens earned in this cycle: their square root (100 tokens: 10, 400: 20). (Tokens are rarer since 36.2.)"""
    return int(math.sqrt(max(0, claimed)))


# id, name, icon key, price in Aether, text, effects
GIGA = (
    ("g1", "Eternal engine", "giga1", 1, "Income x2, for ever.", {"income_mult": 2.0}),
    ("g2", "Fortune's favour", "giga2", 2, "Every win pays 15% more and winning spins double 10% of the time.", {"win_pct": 0.15, "lucky": 0.10}),
    ("g3", "Silver spoon", "giga3", 3, "Every new run begins with 1 billion credits.", {"start_credits": 10 ** 9}),
    ("g4", "Verdant legacy", "giga4", 5, "Clover tokens come x1.5.", {"token_pct": 0.5}),
    ("g5", "Ghost in the machine", "giga5", 8, "The auto lever spins every half second, and power-ups show up twice as often.", {"lever": 0.5, "pu_rate": 1.0}),
    ("g6", "Cosmic bargain", "giga6", 12, "Every upgrade costs 25% less.", {"discount": 0.25}),
    ("g7", "Sleepless dreams", "giga7", 18, "While the Toolbox is closed you earn 100% of your income, for up to 72 hours.", {"offline": 1.0, "offline_hours": 72}),
    ("g8", "Stormcaller", "giga8", 26, "Power-ups are twice as strong.", {"pu_power": 1.0}),
    ("g9", "Time dividend", "giga9", 38, "The interest on your credits is x3.", {"interest_mult": 3.0}),
    ("g10", "Singularity", "giga10", 55, "Every win pays x1.25, and the machine turns into a singularity.", {"win_mult": 1.25}),
)
GIGA_BY_ID = {g[0]: g for g in GIGA}
GIGA_IDS = tuple(g[0] for g in GIGA)


def giga_bonus(owned):
    b = {"income_mult": 1.0, "win_pct": 0.0, "lucky": 0.0, "start_credits": 0, "token_pct": 0.0, "lever": 0.0, "pu_rate": 0.0, "discount": 0.0,
         "offline": 0.0, "offline_hours": 0, "pu_power": 0.0, "interest_mult": 1.0, "win_mult": 1.0}
    for gid in owned:
        g = GIGA_BY_ID.get(gid)
        if not g:
            continue
        for k, v in g[5].items():
            if k in ("income_mult", "interest_mult", "win_mult"):
                b[k] *= v
            elif k in ("lever", "offline", "offline_hours"):
                b[k] = max(b[k], v)
            else:
                b[k] += v
    return b


# ================================================================ skins (how the machine and its room look) and effects
# id -> (name, how you get it, wall top, wall bottom, floor line, cabinet top, cabinet bottom, trim dark, trim light, sign text, sign colour, effect id of the skin)
SKINS = (
    ("classic", "Classic", "Always yours.", "#10131c", "#05060a", "#16301f", "#8c1424", "#4a0a14", "#a37a1a", "#f2c84a", None, None, None),
    ("christmas", "Christmas", "Always yours: it is the season.", "#0b1f33", "#04101c", "#cfe8ff", "#b3122a", "#5e0714", "#0f6b2f", "#ff4d4d", "MERRY CLOVER", "#ffffff", "snow"),
    ("neon", "Neon", "Ascend once.", "#120022", "#05000c", "#ff2bd6", "#25004a", "#0c0020", "#ff2bd6", "#35f2ff", "NEON CLOVER", "#35f2ff", "neon"),
    ("retro", "Retro arcade", "Spin the reels 1,000 times.", "#1a1030", "#080414", "#3b2a6b", "#2c5fd1", "#102a6b", "#7a7a8a", "#e8e8f0", "INSERT COIN", "#ffe14a", "scan"),
    ("royal", "Royal", "Own 150 upgrades at the same time.", "#1b0d2a", "#08030f", "#5a2c7a", "#5b1a8c", "#2a0a4a", "#a37a1a", "#ffd86b", "ROYAL CLOVER", "#ffd86b", "crown"),
    ("midas", "Midas", "Buy the Omega machine.", "#2a1d05", "#0d0801", "#7a5a12", "#d9a300", "#7a5400", "#fff3b0", "#ffe14a", "GOLDEN CLOVER", "#fff3b0", "gold"),
    ("cosmic", "Cosmic", "Transcend once.", "#05001a", "#000008", "#2a1d6b", "#1a1060", "#07032a", "#6a5acd", "#c8b8ff", "COSMIC CLOVER", "#9fe9ff", "stars"),
    ("brick", "Brickwork", "Buy it with Alpha coins in the House.", "#5a2418", "#2a0e08", "#8a3a22", "#a8452a", "#5a2012", "#d9c4a8", "#f4e6d0", "BRICKWORK CLOVER", "#f4e6d0", "gold"),
    ("alpha", "Alpha", "Buy it with Alpha coins in the House.", "#1a1200", "#070400", "#7a5a00", "#e0a800", "#6a4a00", "#fff3b0", "#ffffff", "\u03b1 ALPHA CLOVER \u03b1", "#fff3b0", "stars"),
    ("singularity", "Singularity", "Buy all 10 Aether upgrades.", "#000000", "#000000", "#220033", "#111111", "#000000", "#ffffff", "#ffffff", "S I N G U L A R I T Y", "#ffffff", "hole"),
)
SKIN_IDS = tuple(s[0] for s in SKINS)
SKIN_BY_ID = {s[0]: s for s in SKINS}


def skin(sid):
    return SKIN_BY_ID.get(sid, SKIN_BY_ID["classic"])


# extra effects that some upgrades unlock: id -> (name, what you need, upgrade id that unlocks it, text)
EFFECTS = (
    ("rain", "Coin rain", "interest_6", "Coins fall on the machine while the interest pays."),
    ("sparkle", "Sparkles", "lucky_5", "Sparkles around the reels (Lucky spin V)."),
    ("flames", "Flames", "streak_6", "Flames lick the cabinet while you win in a row (Hot streak VI)."),
    ("lightning", "Lightning", "pucore_6", "Lightning crackles around the machine while a power-up runs (Power-up core VI)."),
    ("orbit", "Orbiting stars", "overclock_6", "Little stars circle the machine (Overclock VI)."),
    ("aura", "Omega aura", "omega", "A golden glow around the whole machine (Omega machine)."),
    ("fireworks", "Fireworks", "jackpot_6", "Fireworks for the big wins (Jackpot chance VI)."),
)
EFFECT_BY_ID = {e[0]: e for e in EFFECTS}
EFFECT_IDS = tuple(e[0] for e in EFFECTS)


# ================================================================ Toolbox unlocks (the rewards for the slot machine)
# id -> (name, what the Toolbox gets, what you need, check). The check gets a dict of facts (see SlotMachine.facts()).
# The reward ids are the ones daily_engine hands out; a few are new, a few are the streak rewards that the slot machine can give too.
UNLOCKS = (
    ("su_trail_coins", "Gold coins cursor trail", "Ascend for the first time.", lambda f: f["ascensions"] >= 1),
    ("su_felt_casino", "Casino felt for the card games", "Ascend 5 times.", lambda f: f["ascensions"] >= 5),
    ("su_back_royale", "Casino royale card back", "Own 150 upgrades at the same time.", lambda f: f["best_owned"] >= 150),
    ("su_scheme_casino", "Casino colours for the Toolbox", "Own 40 nodes of the prestige web.", lambda f: f["nodes"] >= 40),
    ("su_trail_clover", "Lucky clovers cursor trail", "Earn 150 Clover tokens in all.", lambda f: f["tokens_all"] >= 150),
    ("su_fx_jackpot", "Jackpot win effect", "Buy the Omega machine.", lambda f: f["golden"]),
    ("skin_ace", "Ace card faces", "Transcend once.", lambda f: f["transcends"] >= 1),
    ("su_trail_galaxy", "Galaxy cursor trail", "Transcend once.", lambda f: f["transcends"] >= 1),
    ("su_back_cosmic", "Cosmic card back", "Transcend twice.", lambda f: f["transcends"] >= 2),
    ("su_felt_cosmic", "Cosmic felt for the card games", "Transcend twice.", lambda f: f["transcends"] >= 2),
    ("skin_joker", "Joker card faces", "Transcend 3 times.", lambda f: f["transcends"] >= 3),
    ("su_fx_supernova", "Supernova win effect", "Transcend 5 times.", lambda f: f["transcends"] >= 5),
    ("su_scheme_cosmic", "Cosmic colours for the Toolbox", "Buy 5 Aether upgrades.", lambda f: f["giga"] >= 5),
    ("gold_win", "Golden cursor for wins", "Transcend 7 times.", lambda f: f["transcends"] >= 7),
    ("su_scheme_singularity", "Singularity colours for the Toolbox", "Buy all 10 Aether upgrades.", lambda f: f["giga"] >= 10),
    ("logo_rgb", "Rainbow Toolbox logo", "Transcend 10 times (and see what happens).", lambda f: f["transcends"] >= FINALE_AT),
    ("su_trail_snow", "Snowflake cursor trail", "Spin 100 times with the Christmas skin on.", lambda f: f["xmas_spins"] >= 100),
    ("su_scheme_winter", "Winter colours for the Toolbox", "Spin 100 times with the Christmas skin on.", lambda f: f["xmas_spins"] >= 100),
    # bought with Alpha coins in the House (36.3)
    ("su_trail_alpha", "Alpha sparks cursor trail", "Buy it with Alpha coins in the House.", lambda f: "su_trail_alpha" in f.get("house_cos", ())),
    ("su_trail_brick", "Brick dust cursor trail", "Buy it with Alpha coins in the House.", lambda f: "su_trail_brick" in f.get("house_cos", ())),
    ("su_scheme_brick", "Brick colours for the Toolbox", "Buy it with Alpha coins in the House.", lambda f: "su_scheme_brick" in f.get("house_cos", ())),
    ("su_scheme_alpha", "Alpha colours for the Toolbox", "Buy it with Alpha coins in the House.", lambda f: "su_scheme_alpha" in f.get("house_cos", ())),
    ("su_felt_brick", "Brickwork felt for the card games", "Buy it with Alpha coins in the House.", lambda f: "su_felt_brick" in f.get("house_cos", ())),
    ("su_back_alpha", "Alpha card back", "Buy it with Alpha coins in the House.", lambda f: "su_back_alpha" in f.get("house_cos", ())),
)
UNLOCK_IDS = tuple(u[0] for u in UNLOCKS)
UNLOCK_BY_ID = {u[0]: u for u in UNLOCKS}


def skin_unlocked(sid, f):
    """True when the skin is yours, going by the facts in `f`."""
    if sid in ("classic", "christmas"):
        return True
    return {
        "neon": f["ascensions"] >= 1 or f["transcends"] >= 1,
        "retro": f["spins"] >= 1000,
        "royal": f["best_owned"] >= 150,
        "midas": f["golden"],
        "cosmic": f["transcends"] >= 1,
        "singularity": f["giga"] >= 10,
        "brick": "skin:brick" in f.get("house_cos", ()),
        "alpha": "skin:alpha" in f.get("house_cos", ()),
    }.get(sid, False)
