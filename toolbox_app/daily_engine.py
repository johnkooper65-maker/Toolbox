"""The daily challenge of the Card games (no Tk in here, so it can be tested without a window).

Every day has one challenge: a card game at a level, dealt from a seed that a solver has won (cards_seeds.py), so it can always be solved. The
challenge is decided by the date alone (the same game and deal for everybody). Winning it keeps the streak going; winning on several days in a
row earns rewards that stay unlocked for good, even if the streak is broken later.

State (system setting "daily_challenge"): {"done": ["2026-12-11", ...] the days that were won (the last 120), "last": the last day won,
"streak": days in a row up to `last`, "best": the longest streak ever, "total": days won in all}."""
import datetime

from toolbox_app import cards_engine as ce

KEY = "daily_challenge"
GAMES = ("klondike", "freecell", "spider", "pyramid", "tripeaks")
NAMES = {"klondike": "Klondike", "freecell": "FreeCell", "spider": "Spider", "pyramid": "Pyramid", "tripeaks": "TriPeaks"}
APP_IDS = {"klondike": "solitaire", "freecell": "freecell", "spider": "spider", "pyramid": "pyramid", "tripeaks": "tripeaks"}
KEEP_DAYS = 120

# (days in a row, id, short name, what it is). Unlocked for good once the streak has been that long.
REWARDS = (
    (1, "back_crimson", "Crimson cards", "A red pattern on the back of the cards, and green, in the Card games' style picker."),
    (2, "skin_ace", "Ace cursor", "A cursor skin: the ace of spades."),
    (3, "trail", "Cursor trail", "Sparkles follow your pointer around the Toolbox. Turn it on in the Daily challenge screen."),
    (5, "logo_rgb", "Rainbow logo", "The \"Toolbox by Pred\" title in the corner shimmers in every colour."),
    (7, "back_gold", "Golden cards", "Gold and black backs for the cards."),
    (10, "trail_styles", "More trails", "Stars, hearts and rainbow dots for the cursor trail."),
    (14, "felts", "Table colours", "Blue, burgundy, purple and black tables for the Card games."),
    (21, "skin_joker", "Joker cursor", "A cursor skin: the jester."),
    (30, "gold_win", "Golden victory", "Winning a card game showers the table in gold sparkles. Also: the crown cursor."),
    (50, "arcade_gold", "Golden arcade", "The Mini arcade's title shines gold. You are a legend."),
)
REWARD_SKINS = {"skin_ace": "ace", "skin_joker": "joker", "gold_win": "crown"}     # the cursor skin each reward gives
SKIN_NAMES = {"ace": "Ace of spades", "joker": "Joker", "crown": "Golden crown"}

BACKS = {                                              # id -> (name, reward that unlocks it (None = always), back colour, pattern colour)
    "classic": ("Classic blue", None, "#1f3f9a", "#3a63d6"),
    "crimson": ("Crimson", "back_crimson", "#9a1f2f", "#d6455a"),
    "emerald": ("Emerald", "back_crimson", "#14704a", "#2fb87a"),
    "gold": ("Gold", "back_gold", "#b8860b", "#f2cf5a"),
    "onyx": ("Onyx", "back_gold", "#1a1a1f", "#555566"),
}
FELTS = {                                              # id -> (name, reward, table colour, empty-slot line)
    "green": ("Green", None, "#0d4a2b", "#1d7a47"),
    "blue": ("Midnight blue", "felts", "#0f2f55", "#2a64a8"),
    "burgundy": ("Burgundy", "felts", "#4a0f1f", "#8a2a40"),
    "purple": ("Purple", "felts", "#34114f", "#6a3a9a"),
    "black": ("Black", "felts", "#101012", "#3a3a42"),
}
TRAILS = {                                             # id -> (name, reward, glyph(s), colours)
    "sparkle": ("Sparkles", "trail", ("✦",), ("#ffe94a", "#fff6b0", "#ffd23a")),
    "stars": ("Stars", "trail_styles", ("★",), ("#ffd23a", "#ff9f1c", "#fff1a8")),
    "hearts": ("Hearts", "trail_styles", ("♥",), ("#ff5c8a", "#ff8fb0", "#d62652")),
    "rainbow": ("Rainbow dots", "trail_styles", ("●",), ("#ff5a5a", "#ffb03a", "#ffe94a", "#6bff6b", "#4ac8ff", "#a06bff")),
}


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
    out = {"done": [], "last": "", "streak": 0, "best": 0, "total": 0}
    if not isinstance(raw, dict):
        return out
    done = []
    for d in raw.get("done", []) if isinstance(raw.get("done"), list) else []:
        try:
            done.append(day_of(to_date(str(d))))
        except ValueError:
            pass
    out["done"] = sorted(set(done))[-KEEP_DAYS:]
    for k in ("streak", "best", "total"):
        v = raw.get(k, 0)
        out[k] = int(v) if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0
    last = raw.get("last", "")
    try:
        out["last"] = day_of(to_date(str(last))) if last else (out["done"][-1] if out["done"] else "")
    except ValueError:
        out["last"] = out["done"][-1] if out["done"] else ""
    out["best"] = max(out["best"], out["streak"])
    out["total"] = max(out["total"], len(out["done"]))
    return out


def is_done(state, day=None):
    return day_of(day) in state["done"]


def streak(state, day=None):
    """The days in a row that count now: the streak goes on until a whole day has been missed (yesterday's win still counts today)."""
    day = day_of(day)
    if state["last"] in (day, yesterday(day)):
        return state["streak"]
    return 0


def complete(state, day=None):
    """The day's challenge was won. Returns (new state, [the rewards that this unlocks], already_done)."""
    day = day_of(day)
    state = clean(state)
    if day in state["done"]:
        return state, [], True
    before = state["best"]
    state["streak"] = state["streak"] + 1 if state["last"] == yesterday(day) else 1
    state["last"] = day
    state["done"] = sorted(set(state["done"] + [day]))[-KEEP_DAYS:]
    state["total"] += 1
    state["best"] = max(state["best"], state["streak"])
    new = [r for r in REWARDS if before < r[0] <= state["best"]]
    return state, new, False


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
