"""The daily challenge of the Card games (no Tk in here, so it can be tested without a window).

Every day has one challenge: a card game at a level, dealt from a seed that a solver has won (cards_seeds.py), so it can always be solved. The
challenge is decided by the date alone (the same game and deal for everybody). Winning it keeps the streak going; winning on several days in a
row earns rewards that stay unlocked for good, even if the streak is broken later.

State (system setting "daily_challenge"): {"done": ["2026-12-11", ...] the days that were won (the last 120), "last": the last day won,
"streak": days in a row up to `last`, "best": the longest streak ever, "total": days won in all, "shields": streak shields held (at most 2),
"used": shields used up in all, "refill": days won since a shield was last added or used (a shield comes back by itself, see REFILL_DAYS)}."""
import datetime
import random

from toolbox_app import cards_engine as ce

KEY = "daily_challenge"
GAMES = ("klondike", "freecell", "spider", "pyramid", "tripeaks")
NAMES = {"klondike": "Klondike", "freecell": "FreeCell", "spider": "Spider", "pyramid": "Pyramid", "tripeaks": "TriPeaks"}
APP_IDS = {"klondike": "solitaire", "freecell": "freecell", "spider": "spider", "pyramid": "pyramid", "tripeaks": "tripeaks"}
KEEP_DAYS = 120

# (days in a row, id, short name, what it is). Unlocked for good once the streak has been that long.
REWARDS = (
    (1, "back_crimson", "Crimson cards", "Crimson and emerald card backs. Pick them in Card customization (the Card games screen)."),
    (2, "skin_ace", "Ace cursor", "A cursor skin: the ace of spades (Settings > Appearance)."),
    (3, "trail", "Cursor trail", "Sparkles follow your pointer around the Toolbox (Settings > Appearance)."),
    (4, "four_colour", "Four-colour deck", "Clubs turn green and diamonds blue, so no suit looks like another. Card customization."),
    (5, "logo_rgb", "Rainbow logo", "Colour every letter of the corner logo, or let it shimmer in every colour (Settings > Appearance, Title colours)."),
    (6, "dice1", "Reroll dice", "A die you can throw to reroll the daily challenge into another game or level, picked at random. Dice stack (up to three) and are used up when thrown."),
    (7, "back_gold", "Golden cards", "Gold and onyx card backs."),
    (8, "back_gem", "Gem cards", "Ruby and jade card backs."),
    (9, "shield", "Streak shield", "A shield that covers a break: if you miss days (one or many, like a holiday), the streak survives when you come back. One shield per break, used up by itself. A used shield comes back by itself: every 7 challenges you win add one, until your shields are full."),
    (10, "trail_styles", "More trails", "Stars, hearts and rainbow dots for the cursor trail."),
    (12, "back_neon", "Neon cards", "Neon and sunset card backs."),
    (14, "felts", "Table colours", "Blue, burgundy, purple and black tables for the Card games."),
    (15, "dice2", "Another die", "One more reroll die (you can keep three at the same time)."),
    (17, "trail_more", "Suit trail", "A trail of card suits and one of snowflakes."),
    (19, "trail_nature", "Nature trail", "Falling leaves and drifting bubbles for the cursor trail (Settings > Appearance)."),
    (21, "skin_joker", "Joker cursor", "A cursor skin: the jester."),
    (25, "shield2", "Second shield", "Another streak shield. Shields stack: you can keep two at the same time, one for each break."),
    (28, "felts3", "Evening tables", "Indigo, olive and copper tables for the Card games."),
    (30, "gold_win", "Golden victory", "Winning a card game showers the table in gold sparkles. Also: the crown cursor."),
    (35, "dice3", "A third die", "Another reroll die."),
    (40, "faces", "Card faces", "Paper white, parchment, mint and rose card faces."),
    (45, "faces3", "Soft card faces", "Ice, sand and blush card faces."),
    (50, "arcade_gold", "Golden arcade", "The Mini arcade's title shines gold. You are a legend."),
    (55, "back_sweet", "Sweet cards", "Candy and mint card backs."),
    (60, "rainbow_win", "Rainbow victory", "A confetti-coloured win shower. Pick it in Card customization."),
    (70, "dice4", "Lucky dice", "Another reroll die."),
    (75, "back_royal", "Royal cards", "Royal purple and ivory-and-gold card backs."),
    (85, "candy_win", "Candy victory", "Winning a card game showers the table in pink, mint and lemon sparkles. Pick it in Card customization."),
    (100, "centurion", "Centurion", "A hundred days in a row! The prism card back, with a stripe of every colour."),
    (110, "trail_sky", "Sky trail", "Lightning bolts, clouds and moons for the cursor trail (Settings > Appearance)."),
    (125, "custom_back", "Your own card back", "Pick any picture and it is cropped into a card back of your own. Card customization, Card backs > Picture."),
    (135, "back_stone", "Stone cards", "Granite and marble card backs."),
    (150, "back_ocean", "Ocean cards", "Ocean and forest card backs."),
    (165, "dice5", "Six-sider", "Another reroll die."),
    (175, "felts2", "More table colours", "Teal, walnut, slate and rose tables for the Card games."),
    (190, "felts4", "Twilight tables", "Plum, ink, moss and sand tables for the Card games."),
    (200, "shield3", "Third shield", "You can keep three streak shields at the same time, to save up for three breaks (one is added right now)."),
    (225, "trail_fire", "Fire and ice trails", "Embers, ice crystals and music notes for the cursor trail (Settings > Appearance)."),
    (235, "dice6", "Loaded dice", "Another reroll die."),
    (250, "back_aurora", "Aurora cards", "Aurora and galaxy card backs."),
    (275, "faces2", "More card faces", "Lavender, sky, peach and lemon card faces."),
    (290, "faces4", "Pastel card faces", "Aqua, lilac, apricot and fog card faces."),
    (300, "fireworks_win", "Fireworks victory", "Winning a card game sets off a burst of fireworks colours. Pick it in Card customization."),
    (325, "back_obsidian", "Obsidian cards", "Obsidian and pearl card backs."),
    (340, "dice7", "Golden die", "The last reroll die."),
    (350, "shield4", "Fourth shield", "You can keep four streak shields at the same time, to save up for four breaks (one is added right now)."),
    (365, "year", "A whole year!", "Every single day for a year. The Solar card back, a golden sunburst."),
)
REWARD_SKINS = {"skin_ace": "ace", "skin_joker": "joker", "gold_win": "crown"}     # the cursor skin each reward gives
SKIN_NAMES = {"ace": "Ace of spades", "joker": "Joker", "crown": "Golden crown"}
SHIELD_UNLOCK = 9                                               # the streak (days) that unlocks the first shield (see REWARDS)
SHIELD_REWARDS = ("shield", "shield2", "shield3", "shield4")      # each of these gives one streak shield, once
DICE_REWARDS = ("dice1", "dice2", "dice3", "dice4", "dice5", "dice6", "dice7")   # each of these gives one reroll die, once
MAX_DICE = 3                                         # how many reroll dice can be held at the same time
REFILL_DAYS = 7                                                 # once the first shield is unlocked, every 7 challenges won give one shield back (until the shields are full)
MAX_SHIELDS = 2                                       # how many shields can be held at first; 3 from day 200, 4 from day 350


def max_shields(best):
    """How many streak shields can be held at the same time, from the longest streak so far."""
    return MAX_SHIELDS + (1 if best >= 200 else 0) + (1 if best >= 350 else 0)


RANKS = ((0, "Newcomer"), (1, "Rookie"), (3, "Regular"), (7, "Card sharp"), (14, "High roller"), (30, "Ace"), (50, "Grandmaster"),
         (75, "Card legend"), (100, "Centurion"), (150, "Card master"), (200, "Card king"),
         (250, "Immortal"), (300, "Mythic"), (365, "Year legend"))     # (best streak, title)

BACKS = {                                              # id -> (name, reward that unlocks it (None = always), back colour, pattern colour)
    "classic": ("Classic blue", None, "#1f3f9a", "#3a63d6"),
    "crimson": ("Crimson", "back_crimson", "#9a1f2f", "#d6455a"),
    "emerald": ("Emerald", "back_crimson", "#14704a", "#2fb87a"),
    "gold": ("Gold", "back_gold", "#b8860b", "#f2cf5a"),
    "onyx": ("Onyx", "back_gold", "#1a1a1f", "#555566"),
    "neon": ("Neon", "back_neon", "#0b1d3a", "#00e5ff"),
    "sunset": ("Sunset", "back_neon", "#7a2a6b", "#ff9a3d"),
    "royal": ("Royal", "back_royal", "#3a1a6b", "#d4af37"),
    "ivory": ("Ivory", "back_royal", "#e8dcc0", "#b8860b"),
    "prism": ("Prism", "centurion", "#23233f", "#ff5ad2"),      # drawn with a stripe of every colour (CardArt.back)
    "custom": ("Picture", "custom_back", "#2b2b33", "#4a4a58"),   # your own picture (card_back_engine); the classic back until one is made
    "ocean": ("Ocean", "back_ocean", "#0b3d5c", "#3aa6c9"),
    "forest": ("Forest", "back_ocean", "#14451f", "#5fbf6a"),
    "aurora": ("Aurora", "back_aurora", "#102a43", "#4be3b0"),
    "galaxy": ("Galaxy", "back_aurora", "#1a1040", "#b06bff"),
    "obsidian": ("Obsidian", "back_obsidian", "#0c0c10", "#8a8aa8"),
    "pearl": ("Pearl", "back_obsidian", "#f1ece6", "#c9bfd6"),
    "ruby": ("Ruby", "back_gem", "#7a0f2a", "#ff6b8e"),
    "jade": ("Jade", "back_gem", "#0f5a43", "#6be0b0"),
    "candy": ("Candy", "back_sweet", "#d94f8f", "#ffd1e6"),
    "mint": ("Mint", "back_sweet", "#2f9e8a", "#c8fff0"),
    "granite": ("Granite", "back_stone", "#3b3f46", "#9aa3ad"),
    "marble": ("Marble", "back_stone", "#d9dde2", "#7f8895"),
    "solar": ("Solar", "year", "#7a4a00", "#ffcc33"),          # drawn as a sunburst of golds (CardArt.back)
    "royale": ("Casino royale", "su_back_royale", "#7a0f1f", "#ffd86b"),   # (won in the slot machine)
    "cosmic": ("Cosmic", "su_back_cosmic", "#07032a", "#9fe9ff"),
    "alpha": ("Alpha", "su_back_alpha", "#2a1c00", "#ffd23a"),       # (bought with Alpha coins in the House)
}
FELTS = {                                              # id -> (name, reward, table colour, empty-slot line)
    "green": ("Green", None, "#0d4a2b", "#1d7a47"),
    "blue": ("Midnight blue", "felts", "#0f2f55", "#2a64a8"),
    "burgundy": ("Burgundy", "felts", "#4a0f1f", "#8a2a40"),
    "purple": ("Purple", "felts", "#34114f", "#6a3a9a"),
    "black": ("Black", "felts", "#101012", "#3a3a42"),
    "teal": ("Teal", "felts2", "#0b3d3f", "#1f7f80"),
    "walnut": ("Walnut", "felts2", "#3b2a1a", "#7a5a3a"),
    "slate": ("Slate", "felts2", "#263040", "#54657f"),
    "rose": ("Rose", "felts2", "#5a1f3a", "#a64a72"),
    "indigo": ("Indigo", "felts3", "#1b1f5a", "#4a55c0"),
    "olive": ("Olive", "felts3", "#3a4a14", "#7f9a2c"),
    "copper": ("Copper", "felts3", "#5a2f14", "#b8733a"),
    "plum": ("Plum", "felts4", "#3f1544", "#8a3f94"),
    "ink": ("Ink", "felts4", "#0a1020", "#2c3f6a"),
    "moss": ("Moss", "felts4", "#16361c", "#4a8a52"),
    "sand": ("Sand", "felts4", "#6a5a3a", "#c2ac7a"),
    "casino": ("Casino red", "su_felt_casino", "#6a0f1a", "#c23a4a"),     # (won in the slot machine)
    "cosmos": ("Cosmic", "su_felt_cosmic", "#0a0630", "#4a3fb0"),
    "brickwork": ("Brickwork", "su_felt_brick", "#5a2a1c", "#a8654a"),   # (bought with Alpha coins in the House)
}
FACES = {                                              # id -> (name, reward, face colour)
    "classic": ("Classic cream", None, "#f6f4ea"),
    "paper": ("Paper white", "faces", "#ffffff"),
    "parchment": ("Parchment", "faces", "#efe0b8"),
    "mint": ("Mint", "faces", "#e1f3e6"),
    "rose": ("Rose", "faces", "#f8e1e8"),
    "lavender": ("Lavender", "faces2", "#ece6f8"),
    "sky": ("Sky", "faces2", "#e1eefa"),
    "peach": ("Peach", "faces2", "#fbe9dc"),
    "lemon": ("Lemon", "faces2", "#fbf6d6"),
    "ice": ("Ice", "faces3", "#e6f4fb"),
    "sand": ("Sand", "faces3", "#f3e6cf"),
    "blush": ("Blush", "faces3", "#fbe4e4"),
    "aqua": ("Aqua", "faces4", "#d9f6f2"),
    "lilac": ("Lilac", "faces4", "#eadff7"),
    "apricot": ("Apricot", "faces4", "#fcdcc2"),
    "fog": ("Fog", "faces4", "#e5e8ec"),
}
FOUR_COLOURS = {2: "#1a7f3c", 3: "#1b5fc2"}            # the clubs and the diamonds of the four-colour deck
TRAILS = {                                             # id -> (name, reward, glyph(s) (they take turns), colours)
    "sparkle": ("Sparkles", "trail", ("\u2726",), ("#ffe94a", "#fff6b0", "#ffd23a")),
    "stars": ("Stars", "trail_styles", ("\u2605",), ("#ffd23a", "#ff9f1c", "#fff1a8")),
    "hearts": ("Hearts", "trail_styles", ("\u2665",), ("#ff5c8a", "#ff8fb0", "#d62652")),
    "rainbow": ("Rainbow dots", "trail_styles", ("\u25cf",), ("#ff5a5a", "#ffb03a", "#ffe94a", "#6bff6b", "#4ac8ff", "#a06bff")),
    "suits": ("Card suits", "trail_more", ("\u2660", "\u2665", "\u2663", "\u2666"), ("#ffffff", "#ff5c6c", "#cfd8de", "#ff9fb0")),
    "snow": ("Snowflakes", "trail_more", ("\u2744",), ("#ffffff", "#bfe6ff", "#8fd0ff")),
    "embers": ("Embers", "trail_fire", ("\u2739",), ("#ff7a1a", "#ffb03a", "#ff4a2a")),
    "ice": ("Ice crystals", "trail_fire", ("\u2745",), ("#e6f6ff", "#9fdcff", "#6ab8ff")),
    "leaves": ("Falling leaves", "trail_nature", ("\u2766", "\u2767"), ("#6fbf4a", "#e8a33a", "#c9582a", "#9ad45a")),
    "bubbles": ("Bubbles", "trail_nature", ("\u25cb", "\u25ef"), ("#bfe9ff", "#8fd0ff", "#e6f8ff")),
    "bolts": ("Lightning", "trail_sky", ("\u26a1",), ("#ffe94a", "#fff6b0", "#ffd23a")),
    "clouds": ("Clouds", "trail_sky", ("\u2601",), ("#ffffff", "#dfe9f2", "#bcd0e0")),
    "moons": ("Moons", "trail_sky", ("\u263e", "\u2606"), ("#fff1a8", "#ffffff", "#cfd8ff")),
    "notes": ("Music notes", "trail_fire", ("\u266a", "\u266b"), ("#ffffff", "#ffd23a", "#9fd4e4", "#ff9fb0")),
    "coins": ("Gold coins", "su_trail_coins", ("$",), ("#ffd23a", "#fff1a8", "#ffb000")),                    # (won in the slot machine)
    "clovers": ("Lucky clovers", "su_trail_clover", ("\u2618",), ("#5adf6a", "#9aff9a", "#2fbf4a")),
    "galaxy": ("Galaxy", "su_trail_galaxy", ("\u2726", "\u2727", "\u00b7"), ("#b06bff", "#6ab8ff", "#ffffff", "#ff8fe0")),
    "flakes": ("Snowfall", "su_trail_snow", ("\u2745", "\u2746"), ("#ffffff", "#d6f0ff", "#a8dcff")),
    "alphas": ("Alpha sparks", "su_trail_alpha", ("\u03b1", "\u00b7"), ("#ffd23a", "#fff3b0", "#ffb000")),         # (bought with Alpha coins in the House)
    "brickdust": ("Brick dust", "su_trail_brick", ("\u25aa", "\u00b7"), ("#c8553a", "#e88a6a", "#8a3a22")),
}
WIN_FX = {"gold": ("Golden", "gold_win"), "rainbow": ("Rainbow", "rainbow_win"), "fireworks": ("Fireworks", "fireworks_win"),
          "candy": ("Candy", "candy_win"), "jackpot": ("Jackpot", "su_fx_jackpot"), "supernova": ("Supernova", "su_fx_supernova"),
          "off": ("No sparkles", None)}   # id -> (name, reward)
RAINBOW = ("#ff5a5a", "#ffb03a", "#ffe94a", "#6bff6b", "#4ac8ff", "#a06bff", "#ff6bd0")
GOLDS = ("#ffd23a", "#fff1a8", "#ffb000")
FIREWORKS = ("#ff4a4a", "#ffffff", "#4ac8ff", "#ffd23a", "#ff9f1c", "#b06bff")
CANDY = ("#ff8fc4", "#8ff0c8", "#fff08a", "#ffffff", "#c6a8ff")
JACKPOT = ("#ffd23a", "#fff1a8", "#ff4a4a", "#5adf6a", "#ffffff")
SUPERNOVA = ("#ffffff", "#9fe9ff", "#b06bff", "#ff8fe0", "#ffd23a")
WIN_COLOURS = {"gold": GOLDS, "rainbow": RAINBOW, "fireworks": FIREWORKS, "candy": CANDY, "jackpot": JACKPOT, "supernova": SUPERNOVA}
WIN_GLYPHS = {"gold": "\u2726", "rainbow": "\u2726", "fireworks": "\u2735", "candy": "\u2665", "jackpot": "$", "supernova": "\u2736"}


def win_colours(fx):
    """The colours of a win shower ("gold", "rainbow", "fireworks")."""
    return WIN_COLOURS.get(fx, GOLDS)


def win_glyph(fx):
    return WIN_GLYPHS.get(fx, "\u2726")


# ---------------------------------------------------------------- the days
def day_of(d=None):
    """A date as the text we keep ("2026-12-11"); today when none is given."""
    if d is None:
        d = datetime.date.today()
    return d.isoformat() if isinstance(d, (datetime.date, datetime.datetime)) else str(d)


def to_date(day):
    return datetime.date.fromisoformat(day)


def yesterday(day):
    return day_of(to_date(day) - datetime.timedelta(days=1))


def _mix(n):
    """A scramble of a number (the same everywhere): the date picks the game, the level and the deal from it."""
    z = (int(n) * 0x9E3779B97F4A7C15 + 0x1234567) & ce.M64
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & ce.M64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & ce.M64
    return z ^ (z >> 31)


def challenge(day=None, reroll=0):
    """The challenge of a day: {"day", "game" (klondike, ...), "app" (the id of the game window), "name", "level", "seed", "text" (the level's rules)}.
    The games come round in turn (so every game is played every five days), the level and the deal are drawn from the date.
    `reroll` (the FIXDAILY code, how often it was used for that day): every time another deal of the same pool, never the one before."""
    day = day_of(day)
    n = to_date(day).toordinal()
    game = GAMES[n % len(GAMES)]
    lvls = ce.levels(game)
    level = lvls[_mix(n * 7 + 1) % len(lvls)]
    seeds = ce.pool(game, level)
    seed = seeds[_mix(n * 13 + 5) % len(seeds)] if seeds else 1
    for k in range(1, max(0, int(reroll)) + 1):
        if len(seeds) < 2:
            break
        pick = _mix(n * 13 + 5 + k * 104729) % len(seeds)
        if seeds[pick] == seed:
            pick = (pick + 1) % len(seeds)
        seed = seeds[pick]
    return build(day, game, level, seed)


def build(day, game, level, seed):
    """A challenge dict for a given game, level and deal."""
    return {"day": day_of(day), "game": game, "app": APP_IDS[game], "name": NAMES[game], "level": level, "seed": int(seed),
            "text": ce.LEVEL_TEXT[game][level]}


def dice_options(game, level):
    """Every (game, level) a reroll die can turn the daily challenge into: any other game, or any other level of the same game."""
    return [(g, lv) for g in GAMES for lv in ce.levels(g) if (g, lv) != (game, level) and ce.pool(g, lv)]


def dice_roll(current, rng=None):
    """Throw a die on the challenge `current`: a different game or a different level, picked at random, with a random deal of that pool.
    Returns the new challenge dict (never the same game+level as before)."""
    rng = rng or random.Random()
    opts = dice_options(current["game"], current["level"])
    game, level = rng.choice(opts)
    seed = rng.choice(ce.pool(game, level))
    return build(current["day"], game, level, seed)


# ---------------------------------------------------------------- the saved state
def clean(raw):
    """The saved state, made safe to use whatever was in the file."""
    out = {"done": [], "last": "", "streak": 0, "best": 0, "total": 0, "shields": 0, "used": 0, "refill": 0, "dice": 0, "dice_used": 0}
    if not isinstance(raw, dict):
        return out
    done = []
    for d in raw.get("done", []) if isinstance(raw.get("done"), list) else []:
        try:
            done.append(day_of(to_date(str(d))))
        except ValueError:
            pass
    out["done"] = sorted(set(done))[-KEEP_DAYS:]
    for k in ("streak", "best", "total", "shields", "used", "refill", "dice", "dice_used"):
        v = raw.get(k, 0)
        out[k] = int(v) if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0
    last = raw.get("last", "")
    try:
        out["last"] = day_of(to_date(str(last))) if last else (out["done"][-1] if out["done"] else "")
    except ValueError:
        out["last"] = out["done"][-1] if out["done"] else ""
    out["best"] = max(out["best"], out["streak"])
    out["shields"] = min(out["shields"], max_shields(out["best"]))
    out["refill"] = out["refill"] % REFILL_DAYS if out["shields"] < max_shields(out["best"]) else 0
    out["dice"] = min(out["dice"], MAX_DICE)
    out["total"] = max(out["total"], len(out["done"]))
    return out


def restore_streak(state, day=None):
    """The FREESHIELD code: a broken streak is put back to the longest one there ever was, as if a shield had covered the break. Returns
    (the streak before, the streak now). If today is not won yet the streak stays alive: its last win becomes yesterday."""
    day = day_of(day)
    before = streak(state, day)
    state["streak"] = max(state["streak"], state["best"])
    if state["last"] < yesterday(day):
        state["last"] = yesterday(day)
    return before, streak(state, day)


def is_done(state, day=None):
    return day_of(day) in state["done"]


def day_before(day, n):
    return day_of(to_date(day_of(day)) - datetime.timedelta(days=n))


def streak(state, day=None):
    """The days in a row that count now: the streak goes on until a whole day has been missed (yesterday's win still counts today).
    A break of any length is forgiven when a streak shield is held (one shield per break, see complete())."""
    day = day_of(day)
    if state["last"] in (day, yesterday(day)):
        return state["streak"]
    if shield_saves(state, day):
        return state["streak"]                              # days were missed: a shield covers the whole break (it is used when today is won)
    return 0


def shield_saves(state, day=None):
    """True when the streak only survives because of a shield: the last win is older than yesterday, however many days ago. The shield does not
    count days: one shield covers the whole break, a day or a fortnight, and is used when the next challenge is won."""
    day = day_of(day)
    return state["shields"] > 0 and bool(state["last"]) and state["last"] < yesterday(day)


def complete(state, day=None):
    """The day's challenge was won. Returns (new state, [the rewards that this unlocks], already_done)."""
    day = day_of(day)
    state = clean(state)
    if day in state["done"]:
        return state, [], True
    before = state["best"]
    if state["last"] == yesterday(day):
        state["streak"] += 1
    elif shield_saves(state, day):
        state["streak"] += 1                                # a break (one day or many), forgiven by ONE shield
        state["shields"] -= 1
        state["used"] += 1
    else:
        state["streak"] = 1
    state["last"] = day
    state["done"] = sorted(set(state["done"] + [day]))[-KEEP_DAYS:]
    state["total"] += 1
    state["best"] = max(state["best"], state["streak"])
    new = [r for r in REWARDS if before < r[0] <= state["best"]]
    for r in new:
        if r[1] in SHIELD_REWARDS:
            state["shields"] = min(max_shields(state["best"]), state["shields"] + 1)
        elif r[1] in DICE_REWARDS:
            state["dice"] = min(MAX_DICE, state["dice"] + 1)
    # a shield comes back by itself: every REFILL_DAYS challenges won, as long as the shields are not full (only once the first one is unlocked)
    if state["best"] >= SHIELD_UNLOCK and state["shields"] < max_shields(state["best"]):
        state["refill"] += 1
        if state["refill"] >= REFILL_DAYS:
            state["refill"] = 0
            state["shields"] += 1
    else:
        state["refill"] = 0
    return state, new, False


def use_die(state):
    """One die is thrown. Returns the new state, or None when there is none."""
    state = clean(state)
    if state["dice"] < 1:
        return None
    state["dice"] -= 1
    state["dice_used"] += 1
    return state


def rank(state):
    """The player's title, from the longest streak."""
    best = state["best"]
    title = RANKS[0][1]
    for days, name in RANKS:
        if best >= days:
            title = name
    return title


# ---------------------------------------------------------------- rewards
def unlocked_ids(state):
    best = state["best"]
    have = {r[1] for r in REWARDS if r[0] <= best}
    try:                                                   # what the slot machine unlocked counts too
        from toolbox_app import slots_unlocks
        have |= slots_unlocks.get()
    except Exception:                                      # noqa: BLE001
        pass
    return have


def need_label(reward_id):
    """Short text for a locked look: "12d" (days in a row) or "slots" (earned in the slot machine)."""
    for r in REWARDS:
        if r[1] == reward_id:
            return "%dd" % r[0]
    return "slots"


def need_words(reward_id):
    for r in REWARDS:
        if r[1] == reward_id:
            return "%d days in a row" % r[0]
    return "win it in the slot machine"


def has(state, reward_id):
    return reward_id in unlocked_ids(state)


def next_reward(state, day=None):
    """(the next reward that is not unlocked yet, days still to go counted from the streak that is running now), or (None, 0) when all are won."""
    now = streak(state, day)
    for r in REWARDS:
        if r[0] > state["best"]:
            return r, max(0, r[0] - now)
    return None, 0


def available(table, state):
    """The ids of a table (BACKS, FELTS, TRAILS) that can be picked: the free ones and those whose reward is unlocked."""
    have = unlocked_ids(state)
    return [k for k, v in table.items() if v[1] is None or v[1] in have]


def skins(state):
    """The ids of the cursor skins the rewards have unlocked."""
    have = unlocked_ids(state)
    return [s for rid, s in REWARD_SKINS.items() if rid in have]


def calendar(state, day=None, n=14):
    """The last n days up to `day`, oldest first: [(day, was won)]."""
    day = day_of(day)
    end = to_date(day)
    return [(day_of(end - datetime.timedelta(days=i)), day_of(end - datetime.timedelta(days=i)) in state["done"]) for i in range(n - 1, -1, -1)]


# ---------------------------------------------------------------- choices (back, table, trail) with a fall-back to what is free
def pick(table, wanted, state, default):
    return wanted if wanted in table and wanted in available(table, state) else default
