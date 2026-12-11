"""The daily challenge of the Card games (no Tk in here, so it can be tested without a window).

Every day has one challenge: a card game at a level, dealt from a seed that a solver has won (cards_seeds.py), so it can always be solved. The
challenge is decided by the date alone (the same game and deal for everybody). Winning it keeps the streak going; winning on several days in a
row earns rewards that stay unlocked for good, even if the streak is broken later.

State (system setting "daily_challenge"): {"done": ["2026-12-11", ...] the days that were won (the last 120), "last": the last day won,
"streak": days in a row up to `last`, "best": the longest streak ever, "total": days won in all, "shields": streak shields held (at most 2),
"used": shields used up in all}."""
import datetime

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
    (7, "back_gold", "Golden cards", "Gold and onyx card backs."),
    (9, "shield", "Streak shield", "A shield that forgives one missed day, so your streak survives. It is used up by itself."),
    (10, "trail_styles", "More trails", "Stars, hearts and rainbow dots for the cursor trail."),
    (12, "back_neon", "Neon cards", "Neon and sunset card backs."),
    (14, "felts", "Table colours", "Blue, burgundy, purple and black tables for the Card games."),
    (17, "trail_more", "Suit trail", "A trail of card suits and one of snowflakes."),
    (21, "skin_joker", "Joker cursor", "A cursor skin: the jester."),
    (25, "shield2", "Second shield", "Another streak shield. You can keep two at the same time."),
    (30, "gold_win", "Golden victory", "Winning a card game showers the table in gold sparkles. Also: the crown cursor."),
    (40, "faces", "Card faces", "Paper white, parchment, mint and rose card faces."),
    (50, "arcade_gold", "Golden arcade", "The Mini arcade's title shines gold. You are a legend."),
    (60, "rainbow_win", "Rainbow victory", "A confetti-coloured win shower. Pick it in Card customization."),
    (75, "back_royal", "Royal cards", "Royal purple and ivory-and-gold card backs."),
    (100, "centurion", "Centurion", "A hundred days in a row! The prism card back, with a stripe of every colour."),
)
REWARD_SKINS = {"skin_ace": "ace", "skin_joker": "joker", "gold_win": "crown"}     # the cursor skin each reward gives
SKIN_NAMES = {"ace": "Ace of spades", "joker": "Joker", "crown": "Golden crown"}
SHIELD_REWARDS = ("shield", "shield2")                # each of these gives one streak shield, once
MAX_SHIELDS = 2
RANKS = ((0, "Newcomer"), (1, "Rookie"), (3, "Regular"), (7, "Card sharp"), (14, "High roller"), (30, "Ace"), (50, "Grandmaster"),
         (75, "Card legend"), (100, "Centurion"))     # (best streak, title)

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
}
FELTS = {                                              # id -> (name, reward, table colour, empty-slot line)
    "green": ("Green", None, "#0d4a2b", "#1d7a47"),
    "blue": ("Midnight blue", "felts", "#0f2f55", "#2a64a8"),
    "burgundy": ("Burgundy", "felts", "#4a0f1f", "#8a2a40"),
    "purple": ("Purple", "felts", "#34114f", "#6a3a9a"),
    "black": ("Black", "felts", "#101012", "#3a3a42"),
}
FACES = {                                              # id -> (name, reward, face colour)
    "classic": ("Classic cream", None, "#f6f4ea"),
    "paper": ("Paper white", "faces", "#ffffff"),
    "parchment": ("Parchment", "faces", "#efe0b8"),
    "mint": ("Mint", "faces", "#e1f3e6"),
    "rose": ("Rose", "faces", "#f8e1e8"),
}
FOUR_COLOURS = {2: "#1a7f3c", 3: "#1b5fc2"}            # the clubs and the diamonds of the four-colour deck
TRAILS = {                                             # id -> (name, reward, glyph(s) (they take turns), colours)
    "sparkle": ("Sparkles", "trail", ("\u2726",), ("#ffe94a", "#fff6b0", "#ffd23a")),
    "stars": ("Stars", "trail_styles", ("\u2605",), ("#ffd23a", "#ff9f1c", "#fff1a8")),
    "hearts": ("Hearts", "trail_styles", ("\u2665",), ("#ff5c8a", "#ff8fb0", "#d62652")),
    "rainbow": ("Rainbow dots", "trail_styles", ("\u25cf",), ("#ff5a5a", "#ffb03a", "#ffe94a", "#6bff6b", "#4ac8ff", "#a06bff")),
    "suits": ("Card suits", "trail_more", ("\u2660", "\u2665", "\u2663", "\u2666"), ("#ffffff", "#ff5c6c", "#cfd8de", "#ff9fb0")),
    "snow": ("Snowflakes", "trail_more", ("\u2744",), ("#ffffff", "#bfe6ff", "#8fd0ff")),
}
WIN_FX = {"gold": ("Golden", "gold_win"), "rainbow": ("Rainbow", "rainbow_win"), "off": ("No sparkles", None)}   # id -> (name, reward)
RAINBOW = ("#ff5a5a", "#ffb03a", "#ffe94a", "#6bff6b", "#4ac8ff", "#a06bff", "#ff6bd0")
GOLDS = ("#ffd23a", "#fff1a8", "#ffb000")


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


def challenge(day=None):
    """The challenge of a day: {"day", "game" (klondike, ...), "app" (the id of the game window), "name", "level", "seed", "text" (the level's rules)}.
    The games come round in turn (so every game is played every five days), the level and the deal are drawn from the date."""
    day = day_of(day)
    n = to_date(day).toordinal()
    game = GAMES[n % len(GAMES)]
    lvls = ce.levels(game)
    level = lvls[_mix(n * 7 + 1) % len(lvls)]
    seeds = ce.pool(game, level)
    seed = seeds[_mix(n * 13 + 5) % len(seeds)] if seeds else 1
    return {"day": day, "game": game, "app": APP_IDS[game], "name": NAMES[game], "level": level, "seed": int(seed),
            "text": ce.LEVEL_TEXT[game][level]}


# ---------------------------------------------------------------- the saved state
def clean(raw):
    """The saved state, made safe to use whatever was in the file."""
    out = {"done": [], "last": "", "streak": 0, "best": 0, "total": 0, "shields": 0, "used": 0}
    if not isinstance(raw, dict):
        return out
    done = []
    for d in raw.get("done", []) if isinstance(raw.get("done"), list) else []:
        try:
            done.append(day_of(to_date(str(d))))
        except ValueError:
            pass
    out["done"] = sorted(set(done))[-KEEP_DAYS:]
    for k in ("streak", "best", "total", "shields", "used"):
        v = raw.get(k, 0)
        out[k] = int(v) if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0
    last = raw.get("last", "")
    try:
        out["last"] = day_of(to_date(str(last))) if last else (out["done"][-1] if out["done"] else "")
    except ValueError:
        out["last"] = out["done"][-1] if out["done"] else ""
    out["best"] = max(out["best"], out["streak"])
    out["shields"] = min(out["shields"], MAX_SHIELDS)
    out["total"] = max(out["total"], len(out["done"]))
    return out


def is_done(state, day=None):
    return day_of(day) in state["done"]


def day_before(day, n):
    return day_of(to_date(day_of(day)) - datetime.timedelta(days=n))


def streak(state, day=None):
    """The days in a row that count now: the streak goes on until a whole day has been missed (yesterday's win still counts today).
    One missed day is forgiven when a streak shield is held."""
    day = day_of(day)
    if state["last"] in (day, yesterday(day)):
        return state["streak"]
    if state["shields"] > 0 and state["last"] == day_before(day, 2):
        return state["streak"]                              # yesterday was missed: a shield covers it (it is used when today is won)
    return 0


def shield_saves(state, day=None):
    """True when the streak only survives today because of a shield."""
    day = day_of(day)
    return state["shields"] > 0 and state["last"] == day_before(day, 2)


def complete(state, day=None):
    """The day's challenge was won. Returns (new state, [the rewards that this unlocks], already_done)."""
    day = day_of(day)
    state = clean(state)
    if day in state["done"]:
        return state, [], True
    before = state["best"]
    if state["last"] == yesterday(day):
        state["streak"] += 1
    elif state["shields"] > 0 and state["last"] == day_before(day, 2):
        state["streak"] += 1                                # one missed day, forgiven by a shield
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
            state["shields"] = min(MAX_SHIELDS, state["shields"] + 1)
    return state, new, False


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
    return {r[1] for r in REWARDS if r[0] <= best}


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
