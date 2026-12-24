"""V30 additions for the Silly tool, as plain logic (no windows): more GIF sources (Giphy, Klipy, ducks, anime
reactions), searching Xvideos / Pornhub by tags, Tic-tac-toe with four levels, the slot machine and the "hacker screen"
text. The window code lives in tools/silly.py."""
import math
import random
import time
import re
import urllib.parse

from toolbox_app import slots_upgrades as su
from toolbox_app import slots_meta as meta
from toolbox_app import slots_garden as sg
from toolbox_app import slots_fish as sfi
from toolbox_app import slots_craft as scr
from toolbox_app import slots_gacha as sga
from toolbox_app import slots_arcade as sar
from toolbox_app import slots_house as sho
from toolbox_app.silly_engine import SillyError

# ================================================================ more GIF sources
WAIFU_API = "https://api.waifu.pics/sfw/"
WAIFU_CATEGORIES = ("dance", "hug", "pat", "cuddle", "cry", "smile", "wave", "wink", "blush", "happy", "smug", "bonk",
                    "yeet", "bite", "slap", "kick", "poke", "nom", "highfive", "handhold", "lick", "glomp", "cringe",
                    "kill", "awoo", "bully")
DUCK_API = "https://random-d.uk/api/v2/random?type=gif"
GIPHY_API = "https://api.giphy.com/v1/gifs/"
KLIPY_API = "https://api.klipy.com/api/v1/"
CUSTOMER_ID = "toolbox-silly"

LABEL_ANIME = "Anime reactions (waifu.pics)"
LABEL_DUCKS = "Random duck"
LABEL_GIPHY = "Giphy (search)"
LABEL_KLIPY = "Klipy (search)"
EXTRA_SOURCES = (LABEL_ANIME, LABEL_DUCKS, LABEL_GIPHY, LABEL_KLIPY)
SEARCH_SOURCES = (LABEL_GIPHY, LABEL_KLIPY)
GIPHY_KEY_CFG = "giphy_key"
KLIPY_KEY_CFG = "klipy_key"


def true_random_kinds(has_giphy=False, has_klipy=False):
    """Every source "True random" can use (Giphy and Klipy only when their key is saved)."""
    return ["cats", "reaction", "anime", "duck"] + (["giphy"] if has_giphy else []) + (["klipy"] if has_klipy else [])


def true_random(has_giphy=False, has_klipy=False, rng=random):
    """('cats'|'reaction'|'anime'|'duck'|'giphy'|'klipy', reaction name or None) for "True random": every source that can be
    used has the same chance (Giphy and Klipy only when their key is saved)."""
    kind = rng.choice(true_random_kinds(has_giphy, has_klipy))
    return kind, None


def waifu_url(name=None, rng=random):
    name = name if name in WAIFU_CATEGORIES else rng.choice(WAIFU_CATEGORIES)
    return WAIFU_API + name, name


def parse_url_field(data):
    """The 'url' of a {"url": ...} answer (waifu.pics, random-d.uk) or SillyError."""
    try:
        url = str(data["url"])
    except (KeyError, TypeError):
        raise SillyError("The GIF website sent something unexpected.") from None
    if url.lower().startswith("http://"):
        url = "https://" + url[7:]                         # random-d.uk answers with http:// addresses; its https works too
    if not url.lower().startswith("https://"):
        raise SillyError("The GIF website sent something unexpected.")
    return url


def giphy_url(key, query="", offset=0, limit=25, rating="r"):
    """(address) of a Giphy search, or - with no search words - of a random GIF."""
    key = str(key or "").strip()
    if not key:
        raise SillyError("Giphy needs your own free API key (Settings > Your data).")
    if not str(query).strip():
        return GIPHY_API + "random?" + urllib.parse.urlencode({"api_key": key, "rating": rating})
    return GIPHY_API + "search?" + urllib.parse.urlencode({"api_key": key, "q": str(query).strip()[:50], "limit": limit,
                                                           "offset": max(0, min(4999, int(offset))), "rating": rating,
                                                           "lang": "en"})


def parse_giphy(data):
    """[(gif address, title)] from a Giphy answer (a list for a search, a single GIF for the random endpoint)."""
    try:
        items = data["data"]
        if isinstance(items, dict):
            items = [items]
        out = []
        for it in items:
            imgs = it.get("images") or {}
            url = ""
            for size in ("fixed_height", "downsized", "original"):
                u = (imgs.get(size) or {}).get("url") or ""
                if u:
                    url = u
                    break
            url = url.split("?")[0] if "media" in url and ".gif" in url.split("?")[0] else url
            if url.lower().startswith("https://"):
                out.append((url, str(it.get("title") or "").strip()))
        return out
    except (KeyError, TypeError, AttributeError):
        raise SillyError("Giphy sent something unexpected. Check your API key.") from None


def giphy_total(data):
    try:
        return int(data["pagination"]["total_count"])
    except (KeyError, TypeError, ValueError):
        return 0


def klipy_url(key, query="", page=1, per_page=24):
    key = str(key or "").strip()
    if not key:
        raise SillyError("Klipy needs your own free API key (Settings > Your data).")
    what = "search" if str(query).strip() else "trending"
    params = {"page": max(1, int(page)), "per_page": per_page, "customer_id": CUSTOMER_ID}
    if what == "search":
        params["q"] = str(query).strip()[:80]
    return "%s%s/gifs/%s?%s" % (KLIPY_API, urllib.parse.quote(key, safe=""), what, urllib.parse.urlencode(params))


def _find_gif(obj, depth=0):
    """The first address of a .gif file inside Klipy's nested 'file' description (sizes hd / md / sm / xs)."""
    if depth > 6:
        return ""
    if isinstance(obj, str):
        return obj if obj.lower().split("?")[0].endswith(".gif") and obj.lower().startswith("https://") else ""
    if isinstance(obj, dict):
        for k in ("md", "sm", "hd", "xs", "gif", "url"):
            if k in obj:
                found = _find_gif(obj[k], depth + 1)
                if found:
                    return found
        for v in obj.values():
            found = _find_gif(v, depth + 1)
            if found:
                return found
    if isinstance(obj, list):
        for v in obj:
            found = _find_gif(v, depth + 1)
            if found:
                return found
    return ""


def parse_klipy(data):
    """([(gif address, title)], has another page) from a Klipy answer."""
    try:
        block = data["data"]
        items = block["data"] if isinstance(block, dict) else block
        out = []
        for it in items:
            url = _find_gif(it.get("file") or it.get("files") or it)
            if url:
                out.append((url, str(it.get("title") or "").strip()))
        has_next = bool(block.get("has_next")) if isinstance(block, dict) else False
        return out, has_next
    except (KeyError, TypeError, AttributeError):
        raise SillyError("Klipy sent something unexpected. Check your API key.") from None


# ================================================================ adult sites by tags
def adult_search_url(site, query, page=0):
    """The search page of Xvideos / Pornhub for the tags in `query` (page counts from 0)."""
    words = [w for w in re.split(r"[\s,]+", str(query or "").strip()) if w]
    if not words:
        raise SillyError("Type some tags first.")
    if site == "xvideos":
        url = "https://www.xvideos.com/?" + urllib.parse.urlencode({"k": " ".join(words)})
        return url + ("&p=%d" % page if page else "")
    return "https://www.pornhub.com/video/search?" + urllib.parse.urlencode({"search": " ".join(words)}) + \
        ("&page=%d" % (page + 1) if page else "")


def adult_pick_search(sites, query, get_text, parse, rng=random, max_page=4):
    """(site, video page address, title) for the tags: one of `sites` is searched and a random hit of a random early
    page is picked. `parse(site, html)` -> [(address, title)]."""
    if not sites:
        raise SillyError("Pick a site first.")
    last = None
    order = list(sites)
    rng.shuffle(order)
    for site in order:
        for page in rng.sample(range(max_page + 1), k=min(3, max_page + 1)) + [0]:
            try:
                found = parse(site, get_text(adult_search_url(site, query, page)))
            except SillyError as e:
                last = e
                continue
            if found:
                url, title = rng.choice(found)
                return site, url, title
            if page == 0:
                break                                           # nothing on the first page = nothing for these tags
    raise last or SillyError("Nothing was found for those tags.")


# ================================================================ Tic-tac-toe
LINES = ((0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6))
LEVELS = ("Easy", "Medium", "Hard", "Impossible")
IMPOSSIBLE_MISTAKE = 0.001                                      # the hardest level slips up one move in a thousand


def ttt_winner(board):
    """'X' / 'O' for a win, 'draw' for a full board, None while the game goes on."""
    for a, b, c in LINES:
        if board[a] and board[a] == board[b] == board[c]:
            return board[a]
    return "draw" if all(board) else None


def ttt_free(board):
    return [i for i, v in enumerate(board) if not v]


_MEMO = {}


def _score(board, me, turn, depth=0):
    key = (tuple(board), me, turn)
    hit = _MEMO.get(key)
    if hit is not None:
        return hit
    w = ttt_winner(board)
    if w == me:
        result = 10 - depth
    elif w == "draw":
        result = 0
    elif w:
        result = depth - 10
    else:
        other = "X" if turn == "O" else "O"
        scores = []
        for i in ttt_free(board):
            board[i] = turn
            scores.append(_score(board, me, other, depth + 1))
            board[i] = ""
        result = max(scores) if turn == me else min(scores)
    _MEMO[key] = result
    return result


def ttt_move_scores(board, me):
    """{free square: how good it is for `me` (higher = better)} with perfect play afterwards."""
    other = "X" if me == "O" else "O"
    out = {}
    for i in ttt_free(board):
        board[i] = me
        out[i] = _score(board, me, other, 1)
        board[i] = ""
    return out


def ttt_move(board, me, level, rng=random):
    """The square the computer (`me`) plays. Easy plays mostly at random; Medium wins and blocks but misses plans;
    Hard plays perfectly except now and then; Impossible plays perfectly, with a 0.1% chance of one bad move."""
    free = ttt_free(board)
    if not free:
        raise ValueError("The board is full.")
    other = "X" if me == "O" else "O"
    scores = ttt_move_scores(board, me)
    best = max(scores.values())
    best_moves = [i for i, s in scores.items() if s == best]
    if level == "Easy":
        return rng.choice(best_moves) if rng.random() < 0.15 else rng.choice(free)
    if level == "Medium":
        for who in (me, other):                                 # win if possible, else block
            for i in free:
                board[i] = who
                hit = ttt_winner(board) == who
                board[i] = ""
                if hit and rng.random() < 0.85:
                    return i
        return rng.choice(best_moves) if rng.random() < 0.35 else rng.choice(free)
    if level == "Hard":
        return rng.choice(free) if rng.random() < 0.12 else rng.choice(best_moves)
    # Impossible
    if rng.random() < IMPOSSIBLE_MISTAKE:
        worse = [i for i in free if scores[i] < best]
        if worse:
            return rng.choice(worse)
    return rng.choice(best_moves)


# ================================================================ Slot machine
SYMBOLS = ("cherry", "lemon", "orange", "clover", "bell", "bar", "seven", "diamond")
# the symbols that upgrades and prestige nodes add to the reels (in the order they come), with how many of them sit on a strip
EXTRA_SYMBOLS = ("star", "horseshoe", "heart", "crown", "ruby", "comet")
ALL_SYMBOLS = SYMBOLS + EXTRA_SYMBOLS
# how many of each symbol sit on a reel strip (the strip is what the reel turns through)
STRIP = {"cherry": 5, "lemon": 5, "orange": 4, "clover": 3, "bell": 2, "bar": 2, "seven": 1, "diamond": 1,
         "star": 3, "horseshoe": 2, "heart": 2, "crown": 1, "ruby": 1, "comet": 1}
# paid for three in a row on a line, times the bet on that line
PAYOUT = {"cherry": 12, "lemon": 18, "orange": 30, "clover": 55, "bell": 110, "bar": 210, "seven": 480, "diamond": 1200,
          **su.SYMBOL_PAY}
TWO_CHERRIES = 5                                                # two cherries from the left of a line
# four, five, six or seven of a kind in a row (a bigger grid) pay this many times the three-in-a-row price
RUN_MULT = {3: 1, 4: 2, 5: 5, 6: 12, 7: 30}
MIN_COLS, MIN_ROWS, MAX_COLS, MAX_ROWS = 3, 3, 7, 5
# The patterns of the 3x3 grid, as (row, column) cells: the three rows, the two diagonals and the three columns. A pattern wins when
# its first cells show the same symbol (three or more; two cherries at the start of a pattern pay a little).
PATTERNS = (((1, 0), (1, 1), (1, 2)), ((0, 0), (0, 1), (0, 2)), ((2, 0), (2, 1), (2, 2)),
            ((0, 0), (1, 1), (2, 2)), ((2, 0), (1, 1), (0, 2)),
            ((0, 0), (1, 0), (2, 0)), ((0, 1), (1, 1), (2, 1)), ((0, 2), (1, 2), (2, 2)))
PATTERN_NAMES = ("Middle row", "Top row", "Bottom row", "Diagonal down", "Diagonal up", "Left column", "Middle column", "Right column")
PAYLINES = tuple(tuple(r for r, _c in pat) for pat in PATTERNS)         # (kept for the rows of the old five lines; the cells are in PATTERNS)
BETS = (1, 2, 5, 10, 25, 50, 100)                          # the first steps of the bet ladder (it goes on 250, 500, 1000, ... as far as the credits allow)
MAX_BET_SHARE = 0.75                                       # the whole bet (bet per line x lines) may be this share of the credits, at most
MAX_LINES = len(PATTERNS)
_PAT_CACHE = {}


def pattern_kind(name):
    """"row", "col" or "diag" (every other shape: diagonals, V, peak, zigzags, waves): what the Row specialist, Column crusher and Diagonal ace upgrades look at."""
    n = name.lower()
    if "column" in n:
        return "col"
    if "row" in n:
        return "row"
    return "diag"


def patterns_for(cols, rows, vertical=True):
    """(cells, names) of the patterns of a grid of `cols` reels and `rows` rows. 3x3 keeps its eight; a bigger grid gets its own list:
    every row (the middle one first), diagonals, a V and a peak, zigzags, waves, and the columns. Without `vertical` (the "Vertical matches" upgrade
    is not bought yet) the columns are left out."""
    cols = max(MIN_COLS, min(MAX_COLS, int(cols)))
    rows = max(MIN_ROWS, min(MAX_ROWS, int(rows)))
    if not vertical:
        cells, names = patterns_for(cols, rows, True)
        keep = [i for i, nm in enumerate(names) if pattern_kind(nm) != "col"]
        return tuple(cells[i] for i in keep), tuple(names[i] for i in keep)
    key = (cols, rows)
    if key in _PAT_CACHE:
        return _PAT_CACHE[key]
    if key == (3, 3):
        _PAT_CACHE[key] = (PATTERNS, PATTERN_NAMES)
        return _PAT_CACHE[key]
    cells, names, seen = [], [], set()

    def add(name, pat):
        pat = tuple(pat)
        if pat not in seen:
            seen.add(pat)
            cells.append(pat)
            names.append(name)

    order = sorted(range(rows), key=lambda r: (abs(r - (rows - 1) / 2.0), r))
    for r in order:
        add("Row %d" % (r + 1), [(r, c) for c in range(cols)])
    last = rows - 1
    down = [int(round(c * last / float(cols - 1))) for c in range(cols)]
    tri = [int(round((1 - abs(2.0 * c / (cols - 1) - 1)) * last)) for c in range(cols)]
    mid = last // 2
    add("Diagonal down", [(down[c], c) for c in range(cols)])
    add("Diagonal up", [(last - down[c], c) for c in range(cols)])
    add("V shape", [(last - tri[c], c) for c in range(cols)])
    add("Peak", [(tri[c], c) for c in range(cols)])
    add("Zigzag", [(0 if c % 2 == 0 else last, c) for c in range(cols)])
    add("Zagzig", [(last if c % 2 == 0 else 0, c) for c in range(cols)])
    add("Low wave", [(mid if c % 2 == 0 else min(last, mid + 1), c) for c in range(cols)])
    add("High wave", [(mid if c % 2 == 0 else max(0, mid - 1), c) for c in range(cols)])
    corder = sorted(range(cols), key=lambda c: (abs(c - (cols - 1) / 2.0), c))
    for c in corder:
        add("Column %d" % (c + 1), [(r, c) for r in range(rows)])
    _PAT_CACHE[key] = (tuple(cells), tuple(names))
    return _PAT_CACHE[key]


def rtp_of(strips, patterns, rows, symbols, sym=None, two=TWO_CHERRIES):
    """What one bet on one pattern pays back on average, over all the patterns (1.0 = the money bet comes back)."""
    sym = sym or {}
    freq = [{s: strip.count(s) / float(len(strip)) for s in set(strip)} for strip in strips]
    off0 = -((rows - 1) // 2)
    total = 0.0
    for cells in patterns:
        if len({c for _r, c in cells}) == 1:                    # a column: the cells are next to each other on one strip
            strip = strips[cells[0][1]]
            n = len(strip)
            for pos in range(n):
                syms = [strip[(pos + off0 + r) % n] for r, _c in cells]
                total += line_win(syms, 1, two) * sym.get(syms[0], 1.0) / float(n)
            continue
        for s in symbols:
            f = sym.get(s, 1.0)
            ps = [freq[c].get(s, 0.0) for _r, c in cells]
            pre = 1.0
            for k, pk in enumerate(ps, 1):
                pre *= pk
                nxt = ps[k] if k < len(ps) else 0.0
                exact = pre * (1.0 - nxt)
                if k >= 3:
                    total += exact * PAYOUT[s] * RUN_MULT[min(k, 7)] * f
                elif k == 2 and s == "cherry":
                    total += exact * two
    return total / float(len(patterns))


def make_strip(rng=random, symbols=SYMBOLS, index=0):
    """The strip of one reel. The eight first symbols are shuffled (always the same shuffle for a reel); the symbols that upgrades added are put
    in between at even distances (never next to one of their own kind), so a new symbol never makes a column win by chance."""
    strip = [s for s in SYMBOLS for _ in range(STRIP[s])]
    rng.shuffle(strip)
    for e, sym in enumerate(x for x in symbols if x not in SYMBOLS):
        n = STRIP[sym]
        for j in range(n):
            pos = int(round((j + ((index * 3 + e * 5) % 7) / 7.0) * len(strip) / n)) % (len(strip) + 1)
            while (pos > 0 and strip[pos - 1] == sym) or (pos < len(strip) and strip[pos] == sym):
                pos = (pos + 1) % (len(strip) + 1)
            strip.insert(pos, sym)
    return strip


def run_length(symbols):
    """How many of the first symbols of a pattern are the same."""
    if not symbols:
        return 0
    k = 1
    while k < len(symbols) and symbols[k] == symbols[0]:
        k += 1
    return k


def line_win(symbols, bet, two=None):
    """What one pattern pays for `bet` credits on it (0 for nothing): three or more of a kind from the start, two cherries a little.
    `two` = what two cherries pay (times the bet)."""
    k = run_length(symbols)
    a = symbols[0]
    if k >= 3:
        return PAYOUT[a] * RUN_MULT[min(k, 7)] * bet
    if a == "cherry" and k == 2:
        return (TWO_CHERRIES if two is None else two) * bet
    return 0


# ---- the incremental part (the upgrades and the prestige web are in slots_upgrades.py)
START_CREDITS = 100
LOAN_FACTORS = (1, 3, 8)                                   # the three loans on offer, times the base amount
LOAN_INTEREST = 0.25                                       # what has to be paid back on top (less with the Friendly banker upgrades)
LOAN_MIN_INTEREST = 0.07
LOAN_BASE_SPINS = 30                                       # the spins to pay back a loan of 100 (more for a bigger one)
PITY_AFTER = 2                                         # soft pity: after this many spins in a row that pay nothing ...
PITY_BASE = 0.10                                       # ... the next one is turned into a win with this chance, and it doubles with every dead spin after
PITY_TRIES = 80
PITY_PICK = 6                                          # the luck rolls until it has this many wins and keeps the smallest
SEVEN_SPINS_CAP = 6                                    # the Seven heaven upgrades never pile up more free spins than this
BIG_WIN_TIMES = 25                                          # Big winner (36.3): a win of this many times the total bet or more
LOAN_BELOW = 100                                       # the phone is on the machine when you have less than this many credits
MAX_CREDITS = 10 ** 80


class SlotMachine:
    """Three reels, five lines, fake credits. `strips` are fixed so the odds are the same for the whole session."""

    def __init__(self, credits=START_CREDITS, strips=None, rng=random):
        self.rng = rng
        self._fixed = strips
        self._gnorm = 1.0
        self.cols, self.rows = MIN_COLS, MIN_ROWS
        self.symbols = list(SYMBOLS)
        self.vertical = strips is not None                  # the columns are patterns only after the "Vertical matches" upgrade (a machine with fixed strips, made by a test, has them from the start)
        self.patterns, self.pattern_names = patterns_for(self.cols, self.rows, self.vertical)
        self.strips = strips or [make_strip(random.Random(i + 11)) for i in range(3)]
        if strips is None:                                   # (without the columns the 3x3 grid is scaled to pay back as much as with all eight patterns)
            self._gnorm = (rtp_of(self.strips, patterns_for(3, 3, True)[0], 3, self.symbols)
                           / max(1e-9, rtp_of(self.strips, self.patterns, 3, self.symbols)))
        self.credits = int(credits)
        self.bet = 5
        self.lines = len(self.patterns)                     # the patterns that are on (all of them; the player no longer chooses)
        self.positions = [0] * len(self.strips)
        self.spent = 0
        self.won = 0
        self.spins = 0
        self.biggest = 0
        self.owned = set()                                 # the ids of the upgrades bought in this run (slots_upgrades.UPGRADES)
        self.nodes = set()                                 # the ids of the nodes of the prestige web that are bought (kept for good)
        self.fish = sfi.Fishing(rng)                       # fishing (opened by the Fishing licence upgrade): Fish coins, the market; kept through ascensions and transcends
        self.garden = sg.Garden(rng)                       # the garden (opened by the Greenhouse node): kept through ascensions and transcends
        self.crafting = scr.Crafting()                     # crafting (opened by the Workbench node): trinkets, kept through ascensions and transcends
        self.gacha = sga.Gacha(rng)                        # the Shrine (opened by the Wishing well node): Wish tickets and divine blessings, kept through ascensions and transcends
        self.arcade = sar.Arcade(rng)                      # the Arcade (36.3, opens with the first Clover token): four games that play by themselves, Chips
        self.house = sho.House()                           # the House (36.3, opens with 25 Clover tokens in all): bricks, Renovations, Alpha coins
        self.garden.harvest_hook = self._harvest_hook      # (a harvest may give a Wish ticket)
        self.new_tickets = 0                               # tickets found since the window last looked (it shows a toast)
        self.buy_pending = False                           # an upgrade was bought and the next win has not come yet (the Shopper's luck upgrades)
        self.skips = self.skipped_secs = 0                 # the Fish coin time skips used (and the seconds they jumped)
        self.play_secs = 0                                 # the seconds the machine was open (for the Stats page)
        self.loan = None                                   # {"taken": what was lent, "owed": what has to be paid back, "left": spins left, "spins": spins given}
        self.loans_taken = 0
        self.loans_repaid = 0
        self.games_lost = 0                                # times the loan sharks took the machine (kept when the machine is reset)
        self.seized = False                                # the loan was not paid back: game over (the screen resets the machine)
        self.auto_repay = True                             # pay the loan back by itself as soon as the credits allow it
        self.frac = 0.0                                    # the part of a credit that the auto income and the interest have made so far
        self.passive = 0                                   # credits made by the auto income and the interest in all
        self.run_best = int(credits)                       # the most this run was worth (credits + what the upgrades cost) so far
        self.banked = 0                                    # what the earlier runs were worth in all
        self.claimed = 0                                   # the Clover tokens that were given so far (all ascensions)
        self.tokens = 0                                    # the Clover tokens that can be spent now
        self.ascensions = 0
        self.spent_on_upgrades = 0                         # what the upgrades of this run cost
        self.arcade_offline = 0                            # Chips the Arcade made while the Toolbox was closed (set by load())
        self.fish_offline = 0                              # fish the night net caught while the Toolbox was closed (set by load())
        self.offline_gain = 0                              # credits made while the Toolbox was closed (set by load(), shown once)
        # ---- part 3: power-ups, Transcend, skins, unlocks
        self.clock = time.time                             # (tests put their own clock here)
        self.giga = set()                                  # the giga upgrades that were bought (kept through a Transcend)
        self.aether = 0                                    # the Aether that can be spent now
        self.aether_all = 0
        self.transcends = 0
        self.finale_seen = False
        self.finale_pending = False
        self.asc_total = 0                                 # ascensions over all transcends
        self.tokens_total = 0                              # Clover tokens over all transcends
        self.best_owned = 0                                # the most upgrades owned at once
        self.best_nodes = 0
        self.golden_seen = False                           # the Omega machine was bought once
        self.skin = "classic"
        self.skins = {"classic", "christmas"}
        self.effects = set()                               # effects that an upgrade unlocked (kept for good)
        self.effects_on = set()                            # the ones that are switched on
        self.unlocked = set()                              # Toolbox unlocks earned (slots_meta.UNLOCKS)
        self.xmas_spins = 0
        self.news = []                                     # things to tell the player: ("unlock", id) / ("skin", id) / ("effect", id)
        self.free_left = 0                                 # free spins from a power-up
        self.fx = {}                                       # running power-ups: kind -> (until, value)
        self.orb = None                                    # the orb that is floating around: {"kind", "until", "x", "y"}
        self.next_orb = self.clock() + meta.ORB_FIRST
        self.orbs_taken = 0
        self.orb_kinds = {}
        self.win_run = 0
        self.loss_run = 0
        self._bc = self._pc = self._gc = self._sm = self._tb = self._praw = self._bb = None

    # ---- the bonuses (cached until something is bought)
    def _raw_pbonus(self):
        if self._praw is None:
            self._praw = su.prestige_bonus(self.nodes)
        return self._praw

    GATED_KEYS = ("craft_speed", "craft_save", "trinket_power", "garden_yield", "garden_speed", "fish_luck", "fish_coin",
                  "garden_mut", "fish_speed", "fish_market", "fish_auto", "fish_offline", "fish_xchg", "gacha_ticket")

    def gate_open(self, uid):
        """Upgrades of something the prestige web opens (orbs, crafting, the garden, fishing) are only shown (and bought) once that is open; owned ones always."""
        g = su.UPGRADE[uid].get("gate")
        if not g or uid in self.owned:
            return True
        if g == "power":
            return bool(self._raw_pbonus()["pu_kinds"])
        if g == "craft":
            return bool(self.crafting.unlocked)
        if g == "garden":
            return bool(self.garden.unlocked)
        if g == "fish":
            return bool(self.fish.unlocked)
        if g == "gacha":
            return bool(self.gacha.unlocked)
        return True

    def trinket_bonus(self):
        """What the worn trinkets add (only once the Workbench was bought: the crafting stays open for ever): {effect key: value}."""
        if self._tb is None:
            self._tb = self.crafting.bonus(self._raw_pbonus()["trinket_power"] + su.bonus(self.owned)["trinket_power"]) if self.crafting.unlocked else {}
        return self._tb

    def blessing_bonus(self):
        """What the divine blessings that are switched on add (and take away): {effect key: value}."""
        if self._bb is None:
            raw = self._raw_pbonus()
            self._bb = self.gacha.bonus(raw["gacha_slots"], raw["gacha_power"]) if self.gacha.unlocked else {}
        return self._bb

    def bonus(self):
        if self._bc is None:
            b = su.bonus(self.owned)
            for src in (self.trinket_bonus(), self.blessing_bonus()):
                for k, v in src.items():
                    if k in b:
                        b[k] += v
            self._bc = b
        return self._bc

    def pbonus(self):
        if self._pc is None:
            pb = dict(self._raw_pbonus())
            b = su.bonus(())
            for src in (self.trinket_bonus(), self.blessing_bonus()):
                for k, v in src.items():
                    if k not in b and k in pb:
                        pb[k] += v
            reg = self.bonus()
            for k in self.GATED_KEYS:                          # (the regular upgrades of the Powerups, Crafting, Garden and Fishing add to what the prestige web gives)
                pb[k] += reg[k]
            self._pc = pb
        return self._pc

    def gbonus(self):
        if self._gc is None:
            self._gc = meta.giga_bonus(self.giga)
        return self._gc

    def _changed(self):
        self._bc = self._pc = self._gc = self._sm = self._tb = self._praw = self._bb = None
        raw = self._raw_pbonus()
        if raw["garden"]:
            self.garden.unlocked = True                     # (the garden stays open for ever, also after a transcend)
        if raw["fish_open"]:
            self.fish.unlocked = True                       # (so does fishing: the licence node is only bought once)
        if raw["craft"]:
            self.crafting.unlocked = True                   # (and crafting)
        if raw["gacha"]:
            self.gacha.unlocked = True                      # (and the Shrine)
        self.crafting.max_worn = min(scr.WORN_CAP, scr.MAX_WORN + int(raw["trinket_slots"]))        # (36.3: the places for worn trinkets)
        if len(self.crafting.worn) > self.crafting.max_worn:                                          # (a Transcend takes the extra places away again)
            self.crafting.worn = self.crafting.worn[:self.crafting.max_worn]
        self._bc = self._pc = self._gc = self._sm = self._tb = self._bb = None
        self._regrid()

    # ---- the garden
    def garden_open(self):
        return self.garden.unlocked

    def garden_plots(self):
        return self.garden.plot_count(self.pbonus()["garden_plots"])

    def garden_tick(self, dt):
        """Let the garden grow (call every frame or so)."""
        if self.garden.unlocked:
            self.garden.tick(dt, self.pbonus()["garden_speed"], self.garden_plots(), self.pbonus()["breed_speed"])

    def garden_work(self):
        """The auto-harvester and auto-planter (call every second or so). Returns the harvests."""
        if not self.garden.unlocked:
            return []
        pb = self.pbonus()
        return self.garden.auto_work(self.garden_plots(), pb["garden_yield"], pb["garden_mut"])

    def garden_harvest(self, i):
        pb = self.pbonus()
        r = self.garden.harvest(i, pb["garden_yield"], pb["garden_mut"]) if i < self.garden_plots() else None
        if r:
            self.update_unlocks()
        return r

    def garden_breed(self, a, b, slot=0):
        return self.garden.breed(a, b, slot, self.pbonus()["garden_mut"])

    # ---- fishing
    def fish_open(self):
        return self.fish.unlocked

    def fish_pb(self):
        """What the prestige web adds to fishing."""
        pb = self.pbonus()
        return {k: pb[k] for k in ("fish_luck", "fish_speed", "fish_coin", "fish_market", "fish_auto", "fish_xchg", "fish_offline")}

    def fish_stocks_open(self):
        """The Stock market tab is open (the Stock exchange node of the Fishing branch; a Transcend takes it away, the Fishing licence it does not)."""
        return self.fish.unlocked and bool(self.pbonus()["fish_stocks"])

    def fish_exchange_open(self):
        """Fish coins can be turned into credits (the Currency swap node of the Fishing branch)."""
        return self.fish.unlocked and bool(self.pbonus()["fish_exchange"])

    def fish_tick(self, dt):
        """Advance the market and the auto-fisher (call every frame or so). Returns the auto-fisher's catches."""
        if not self.fish.unlocked:
            return []
        return self.fish.tick(dt, self.fish_pb())

    def fish_exchange_value(self, n):
        """The credits that n Fish coins would give now."""
        return self.fish.exchange_value(n, self.credits, self.fish_pb()["fish_xchg"]) if self.fish_exchange_open() else 0

    def fish_exchange(self, n):
        """Turn n Fish coins into credits: every coin is worth 0.01% of the credits you have now (more with the Exchange rate upgrades). Returns the credits."""
        if not self.fish_exchange_open():
            return 0
        got = self.fish.exchange(n, self.credits, self.fish_pb()["fish_xchg"])
        self.credits = min(MAX_CREDITS, self.credits + got)
        self.note_worth()
        return got

    def can_skip(self, i):
        return self.fish.unlocked and 0 <= i < len(sfi.SKIPS) and self.fish.coins >= sfi.SKIPS[i][2]

    def time_skip(self, i):
        """Pay Fish coins to jump forward in time: the generators earn their income for the time, the garden grows, the bench and the workbench work and
        the night net fishes (not the interest). Returns the credits made (0 = nothing happened)."""
        if not self.can_skip(i):
            return 0
        hours, _name, cost = sfi.SKIPS[i]
        secs = hours * 3600.0
        self.fish.coins -= cost
        self.skips += 1
        self.skipped_secs += int(secs)
        gain = int(self.flat_income() * secs)
        self.credits = min(MAX_CREDITS, self.credits + gain)
        self.passive += gain
        pb = self.pbonus()
        if self.garden.unlocked:
            self.garden.catch_up(secs, pb["garden_speed"], self.garden_plots(), pb["breed_speed"])
        if self.crafting.unlocked:
            self.crafting.catch_up(secs)
        self.fish.catch_up(secs, self.fish_pb())
        self.note_worth()
        self._changed()
        return gain

    def fish_sell_stock(self, sid, n=None):
        return self.fish.sell_stock(sid, n, self.fish_pb()["fish_market"])

    # ---- the Arcade and the House (36.3)
    def arcade_open(self):
        return self.arcade.unlocked

    def house_open(self):
        return self.house.unlocked

    def _arcade_bonus(self):
        return self.house.arcade_bonus()

    def _arcade_reward(self, kind, size):
        """Pay a big reward from the Arcade. Returns the text for the toast."""
        if kind == "credits":
            gain = int(max(50, self.flat_income()) * size)
            self.credits = min(MAX_CREDITS, self.credits + gain)
            self.passive += gain
            self.note_worth()
            return "%s credits" % su.short_number(gain)
        if kind == "ticket":
            self.new_tickets += self.gacha.add_tickets(size, "arcade") if self.gacha.unlocked else 0
            if not self.gacha.unlocked:
                gain = int(max(50, self.flat_income()) * 120)
                self.credits = min(MAX_CREDITS, self.credits + gain)
                return "%s credits" % su.short_number(gain)
            return "a Wish ticket"
        if kind == "fish":
            if not self.fish.unlocked:
                gain = int(max(50, self.flat_income()) * size)
                self.credits = min(MAX_CREDITS, self.credits + gain)
                return "%s credits" % su.short_number(gain)
            self.fish.coins += size
            self.fish.coins_total += size
            return "%d Fish coins" % size
        if not self.garden.unlocked:
            gain = int(max(50, self.flat_income()) * size / 4)
            self.credits = min(MAX_CREDITS, self.credits + gain)
            return "%s credits" % su.short_number(gain)
        self.garden.sprouts += size
        return "%d sprouts" % size

    def _arcade_pay(self, rounds):
        """Pay out the big rewards of some rounds. Returns the texts."""
        out = []
        for r in rounds:
            for kind, size in r["rewards"]:
                out.append(self._arcade_reward(kind, size))
        return out

    def arcade_tick(self, dt):
        """Let the Arcade play (call every frame or so). Returns [(round, [reward texts])]."""
        if not self.arcade.unlocked:
            return []
        rounds = self.arcade.tick(dt, self.flat_income(), self._arcade_bonus())
        out = [(r, self._arcade_pay([r])) for r in rounds]
        got = self.arcade.auto_cash(dt, self.flat_income(), self._arcade_bonus()["cash"])
        if got:
            self.credits = min(MAX_CREDITS, self.credits + got)
            self.passive += got
            self.note_worth()
        return out

    def arcade_play(self, game, now):
        """A round by hand. Returns (round, [reward texts]) or None."""
        if not self.arcade.unlocked:
            return None
        b = self._arcade_bonus()
        r = self.arcade.play_manual(game, now, self.flat_income(), b["power"], b["games"].get(game, 0.0), b["jackpot"])
        return (r, self._arcade_pay([r])) if r else None

    def arcade_cash_in(self):
        """Chips -> credits. Returns the credits."""
        got = self.arcade.cash_in(self.flat_income(), self._arcade_bonus()["cash"])
        if got:
            self.credits = min(MAX_CREDITS, self.credits + got)
            self.passive += got
            self.note_worth()
        return got

    def arcade_chip_value(self):
        return self.arcade.cash_value(self.flat_income(), self._arcade_bonus()["cash"])

    def _arcade_catch_up(self, secs):
        b = self._arcade_bonus()
        chips = self.arcade.catch_up(secs, self.flat_income(), {"power": b["power"], "speed": b["speed"], "jackpot": b["jackpot"], "games": b["games"]})
        return chips

    def house_build(self, n=1):
        """Buy bricks (n = 0: as many as you can). Returns the bricks bought."""
        if not self.house.unlocked:
            return 0
        k, cost = self.house.build(self.credits, n)
        if k:
            self.credits -= int(cost)
            self.note_worth()
        return k

    def house_work(self, dt):
        """The bricklayer (Alpha tree). Returns the bricks bought."""
        n = self.house.autobuild_count()
        if not n or not self.house.unlocked:
            return 0
        self.house.build_acc += dt
        if self.house.build_acc < 1.0:
            return 0
        self.house.build_acc = 0.0
        return self.house_build(n)

    def house_renovate(self):
        """Start the house again for Alpha coins. Returns the coins."""
        g = self.house.renovate() if self.house.unlocked else 0
        if g:
            self.update_unlocks()
        return g

    # ---- the Shrine (gacha)
    def gacha_open(self):
        return self.gacha.unlocked

    def gacha_slots(self):
        return self.gacha.places(self._raw_pbonus()["gacha_slots"])

    def ticket_mult(self):
        return 1.0 + self.pbonus()["gacha_ticket"]

    def _harvest_hook(self, res):
        if self.gacha.unlocked:
            self.new_tickets += self.gacha.roll_harvest(self.ticket_mult())

    def gacha_chest(self):
        """Does a treasure chest turn up in this cast of the fishing minigame?"""
        return self.gacha.unlocked and self.gacha.chest_appears(self.ticket_mult())

    def gacha_chest_found(self):
        """The chest was caught: a Wish ticket (now and then two)."""
        n = 2 if self.gacha.rng.random() < 0.15 else 1
        self.new_tickets += self.gacha.add_tickets(n, "chest")
        return n

    def pop_tickets(self):
        n, self.new_tickets = self.new_tickets, 0
        return n

    def gacha_wish(self, n=1):
        """Wish n times (fewer when the tickets run out). Returns the results."""
        raw = self._raw_pbonus()
        out = self.gacha.wish_many(n, pity_nodes=raw["gacha_pity"], rate_bonus=raw["gacha_rate"], free_chance=raw["gacha_free"])
        if out:
            self._changed()
        return out

    def gacha_rate5(self):
        raw = self._raw_pbonus()
        return self.gacha.rate5(raw["gacha_pity"], raw["gacha_rate"])

    def gacha_take(self, pi, i):
        """Put what a wish gave in a place (what was there is gone). Returns the id that was replaced ("" = nothing) or None."""
        r = self.gacha.take(pi, i, self._raw_pbonus()["gacha_slots"])
        if r is not None:
            self._changed()
        return r

    def gacha_release(self, i):
        r = self.gacha.release(i)
        if r is not None:
            self._changed()
        return r

    def gacha_toggle(self, i):
        r = self.gacha.toggle(i)
        if r is not None:
            self._changed()
        return r

    # ---- crafting
    def craft_open(self):
        return self.crafting.unlocked

    def craft_tier(self):
        return max(self._raw_pbonus()["craft_tier"], 1 if self.crafting.unlocked else 0)

    def craft_cost(self, tid):
        return scr.cost_of(tid, min(0.6, self.pbonus()["craft_save"]))

    def can_craft(self, tid):
        return self.crafting.unlocked and self.crafting.can_start(tid, self.craft_tier(), self.garden, self.fish, min(0.6, self.pbonus()["craft_save"]))

    def craft(self, tid):
        """Start making a trinket (uses the materials and Fish coins). Returns True when it started."""
        if not self.can_craft(tid):
            return False
        return self.crafting.start(tid, self.craft_tier(), self.garden, self.fish, self.pbonus()["craft_speed"], min(0.6, self.pbonus()["craft_save"]))

    def craft_tick(self, dt):
        """Let the crafting go on (call every frame or so). Returns the id of a trinket that was finished."""
        if not self.crafting.unlocked:
            return None
        done = self.crafting.tick(dt, self.pbonus()["craft_speed"])
        if done:
            self._changed()
            self.set_bet(self.bet)
        return done

    def wear(self, tid):
        ok = self.crafting.wear(tid)
        if ok:
            self._changed()
            self.set_bet(self.bet)
        return ok

    def unwear(self, tid):
        ok = self.crafting.remove(tid)
        if ok:
            self._changed()
            self.set_bet(self.bet)
        return ok

    def swap_trinket(self, old, new):
        ok = self.crafting.swap(old, new)
        if ok:
            self._changed()
            self.set_bet(self.bet)
        return ok

    def node_coins(self, nid):
        """The Fish coins a node costs on top of its Clover tokens (only the Fishing branch)."""
        n = su.NODES.get(nid)
        return 0 if n is None or nid in self.nodes else n.get("coins", 0)

    def mats_of(self, kind, ident):
        """The materials something costs on top of its price: {material: count}."""
        return sg.mats_for(kind, ident)

    def has_mats(self, kind, ident):
        return self.garden.has(sg.mats_for(kind, ident))

    def _regrid(self):
        """The grid and the symbols follow the upgrades and the nodes that were bought: more reels, more rows, more symbols."""
        b, p = self.bonus(), self.pbonus()
        cols = max(MIN_COLS, min(MAX_COLS, MIN_COLS + int(p["grid_cols"])))
        rows = max(MIN_ROWS, min(MAX_ROWS, MIN_ROWS + int(p["grid_rows"])))
        syms = list(SYMBOLS) + [e for e in EXTRA_SYMBOLS if b["add_" + e] + p["add_" + e] > 0]
        vertical = bool(b["vertical"]) or self._fixed is not None
        if self._fixed is not None:
            cols, syms = len(self._fixed), list(SYMBOLS)
        if cols == self.cols and rows == self.rows and syms == self.symbols and vertical == self.vertical:
            return
        same_grid = (cols, rows) == (self.cols, self.rows)
        old_n = len(self.patterns)
        self.cols, self.rows, self.symbols, self.vertical = cols, rows, syms, vertical
        self.patterns, self.pattern_names = patterns_for(cols, rows, vertical)
        if not same_grid or len(self.patterns) != old_n:
            self.lines = len(self.patterns) if self.lines >= old_n else min(self.lines, len(self.patterns))
        if self._fixed is None:
            self.strips = [make_strip(random.Random(i + 11), syms, i) for i in range(cols)]
        pos = list(self.positions) + [0] * cols
        self.positions = [pos[i] % len(self.strips[i]) for i in range(cols)]
        # a bigger grid has more patterns, so more wins: its payouts are scaled down so that it pays back the same as a 3x3 with these symbols
        if ((cols, rows) == (3, 3) and vertical) or self._fixed is not None:
            self._gnorm = 1.0
        else:                                                 # (a grid with other patterns, or without the columns, is scaled to pay back as much as the 3x3 grid with all eight)
            base = [make_strip(random.Random(i + 11), syms, i) for i in range(3)]
            self._gnorm = rtp_of(base, patterns_for(3, 3, True)[0], 3, syms) / max(1e-9, rtp_of(self.strips, self.patterns, rows, syms))

    def _now(self, now=None):
        return self.clock() if now is None else now

    def sym_mults(self):
        """What every symbol pays more (the Diamond cut ... Fruit basket upgrades): {symbol: factor}."""
        if self._sm is None:
            b = self.bonus()
            fruit = 1 + b["sym_fruit"]
            self._sm = {"diamond": 1 + b["sym_diamond"], "seven": 1 + b["sym_seven"], "bar": 1 + b["sym_bar"], "bell": 1 + b["sym_bell"],
                        "cherry": fruit, "lemon": fruit, "orange": fruit, "clover": fruit}
        return self._sm

    def kind_mults(self):
        """What the Row specialist, Diagonal ace and Column crusher upgrades add to rows, to the other shapes and to columns: {"row": f, "diag": f, "col": f}."""
        b = self.bonus()
        return {"row": 1.0 + b["row_pct"], "diag": 1.0 + b["diag_pct"], "col": 1.0 + b["col_pct"]}

    # ---- loans (the way out when the credits are too few for a bet)
    def loan_ease(self):
        return self.bonus()["loan_ease"]

    def loan_interest(self):
        return max(LOAN_MIN_INTEREST, LOAN_INTEREST - 0.3 * self.loan_ease())

    def loan_base(self):
        return max(100, int(self.run_best // 200))

    def loan_spins(self, amount):
        digits = math.log10(max(1.0, amount / 100.0))                  # 100 -> 30 spins, +8 for every power of ten
        return int((LOAN_BASE_SPINS + 8 * digits) * (1.0 + self.loan_ease()))

    def loan_offers(self):
        """The three loans on offer: [(credits you get, credits to pay back, spins to do it in)]."""
        base, out = self.loan_base(), []
        for f in LOAN_FACTORS:
            amount = base * f
            out.append((amount, int(math.ceil(amount * (1.0 + self.loan_interest()))), self.loan_spins(amount)))
        return out

    def can_borrow(self):
        return self.loan is None and self.credits < LOAN_BELOW and not self.seized

    def take_loan(self, index):
        """Take one of the loans on offer (only when there is no loan yet and you have under LOAN_BELOW credits). Returns the offer, or None."""
        offers = self.loan_offers()
        if not self.can_borrow() or not (0 <= index < len(offers)):
            return None
        amount, owed, spins = offers[index]
        self.credits = min(MAX_CREDITS, self.credits + amount)
        self.loan = {"taken": amount, "owed": owed, "left": spins, "spins": spins}
        self.loans_taken += 1
        self.set_bet(self.bet)
        self.note_worth()
        return offers[index]

    def can_repay(self):
        return self.loan is not None and self.credits >= self.loan["owed"]

    def repay_loan(self):
        """Pay the loan back (all of it at once). Returns the credits paid, or None."""
        if not self.can_repay():
            return None
        owed = self.loan["owed"]
        self.credits -= owed
        self.loan = None
        self.loans_repaid += 1
        self.set_bet(self.bet)
        return owed

    def loan_check(self):
        """Call after a spin and now and then: pays the loan back by itself (when that is switched on) and takes the machine when the time ran out.
        Returns 'repaid', 'seized' or None."""
        if self.loan is None:
            return None
        if self.auto_repay and self.can_repay():
            self.repay_loan()
            return "repaid"
        broke = (not self.can_spin()) and self.income() <= 0 and self.interest_rate() * self.credits <= 0
        if self.loan["left"] <= 0 or broke:
            self.seized = True
            self.games_lost += 1
            return "seized"
        return None

    def fresh(self):
        """A brand new machine (after the loan sharks came, or when the player resets): nothing is kept but the Toolbox unlocks and the counters of defeats."""
        m = SlotMachine(rng=self.rng)
        m.clock = self.clock
        m.unlocked = set(self.unlocked)
        m.games_lost = self.games_lost
        m.auto_repay = self.auto_repay
        m.update_unlocks()
        return m

    def omega(self):
        return 2 if self.bonus()["omega"] else 1

    def pay_mult(self):
        return ((1 + self.bonus()["win_pct"] + self.pbonus()["win_pct"] + self.gbonus()["win_pct"]) * self.omega() * self.gbonus()["win_mult"]
                * self.grid_factor())

    def grid_factor(self):
        """Pays on a bigger grid are scaled so that more patterns are no free money (the grid steps themselves add a small bonus: +3% each)."""
        steps = (self.cols - MIN_COLS) + (self.rows - MIN_ROWS)
        return self._gnorm * (1.0 + 0.03 * steps)

    def two_cherries(self):
        return TWO_CHERRIES + int(self.bonus()["cherry"])

    def cashback_share(self):
        return self.bonus()["cashback"] + self.pbonus()["cashback"]

    def lucky_chance(self):
        return min(0.9, self.bonus()["lucky"] + self.pbonus()["lucky"] + self.gbonus()["lucky"])

    def share(self):
        return min(1.0, MAX_BET_SHARE + self.bonus()["betshare"])

    def income_mult(self, now=None):
        """Everything that multiplies the income: Marketing, Franchise, the web, the tokens, the Omega machine, Collector, Industry, Overclock,
        the giga upgrades and a running Frenzy."""
        b, pb, gb = self.bonus(), self.pbonus(), self.gbonus()
        extra = b["collector"] * len(self.owned) + b["industry"] * self.generators() + b["per_ascension"] * self.ascensions
        base = (1 + b["income_pct"] + pb["income_pct"] + extra) * (1 + su.TOKEN_PER_LIFETIME * self.claimed) * self.omega() * gb["income_mult"] * self.house.income_mult()
        return base * self.frenzy_mult(now)

    def flat_income(self, now=None):
        """Credits a second from the generators (the interest is not in this)."""
        return self.bonus()["income_flat"] * self.income_mult(now)

    def interest_rate(self):
        return (self.bonus()["interest"] + self.pbonus()["interest"]) * self.gbonus()["interest_mult"]

    def income(self, now=None):
        """Credits a second: the generators plus the interest on the credits."""
        return self.flat_income(now) + self.interest_rate() * self.credits

    def pity_chance(self):
        """The soft pity: 0 until PITY_AFTER dead spins (spins that paid nothing) in a row, then PITY_BASE, doubling with every dead spin more (1.0 = certain)."""
        b = self.bonus()
        after = max(1, PITY_AFTER - int(b["pity_early"]))
        n = self.loss_run - after + 1
        base = PITY_BASE * max(0.1, 1.0 + b["pity_pct"])
        return 0.0 if n <= 0 else min(1.0, base * 2 ** (n - 1))

    def spin_bonus(self):
        """What every spin pays on top: some seconds of the income of the generators."""
        return int(self.bonus()["spin_secs"] * self.flat_income())

    def lever_secs(self):
        """Seconds between two spins of the auto lever (0 = no auto lever)."""
        vals = [v for v in (self.pbonus()["lever"], self.gbonus()["lever"]) if v > 0]
        return min(vals) if vals else 0

    def machine_tier(self):
        """How big and fancy the machine looks: 0 at the start, up to 9 (the nodes of the Machine branch, and one for the first ascension)."""
        return min(9, self.pbonus()["machine_nodes"] + (1 if self.ascensions else 0))

    # ---- buying
    def discount(self, now=None):
        """How much cheaper the upgrades are (0 to 0.9): Haggler, the Trade branch, the giga discount and a Flash sale."""
        now = self._now(now)
        d = min(0.5, self.bonus()["discount"] + self.pbonus()["discount"]) + self.gbonus()["discount"]
        sale = self.fx.get("sale")
        if sale and sale[0] > now:
            d += sale[1] / 100.0
        return max(0.0, min(0.9, d))

    def price(self, uid, now=None):
        """What an upgrade costs now (None for an unknown one)."""
        u = su.UPGRADE.get(uid)
        if u is None:
            return None
        d = int(round(self.discount(now) * 10000))
        return max(1, u["cost"] * (10000 - d) // 10000)

    def cost_of(self, uid):
        u = su.UPGRADE.get(uid)
        return None if u is None or uid in self.owned else self.price(uid)

    def locked_by(self, uid):
        return su.locked_by(self.owned, uid)

    def can_buy(self, uid):
        c = self.cost_of(uid)
        return (c is not None and self.credits >= c and self.locked_by(uid) is None and self.gate_open(uid) and self.has_mats("upgrade", uid)
                and self.fish.has_extra(sfi.extra_cost("upgrade", uid)))

    def extra_of(self, kind, ident):
        """The Fish coins and fish something costs on top of its price: {"coins": n, "fish": {id: n}} ({} for most things)."""
        return sfi.extra_cost(kind, ident)

    def buy(self, uid):
        """Buy an upgrade. Returns the price paid, or None (unknown, bought already, the one before it is missing, not enough credits)."""
        if not self.can_buy(uid):
            return None
        c = self.price(uid)
        self.garden.spend(sg.mats_for("upgrade", uid))
        self.fish.spend_extra(sfi.extra_cost("upgrade", uid))
        self.credits -= c
        self.spent_on_upgrades += c
        self.owned.add(uid)
        self.buy_pending = True
        self._changed()
        self.set_bet(self.bet)
        self.update_unlocks()
        return c

    def buyable(self):
        """The ids of the upgrades that can be bought right now, cheapest first."""
        return [u["id"] for u in su.UPGRADES if self.can_buy(u["id"])]

    def auto_buy(self):
        """The Auto buyer: buy the cheapest upgrade that can be bought. Returns its id (or None)."""
        d = self.discount()
        for u in su.UPGRADES:
            if self.can_buy(u["id"]) and not sg.mats_for("upgrade", u["id"]) and not sfi.extra_cost("upgrade", u["id"]):         # (the auto buyer never uses up materials, Fish coins or fish)
                self.buy(u["id"])
                return u["id"]
            if u["cost"] * (1 - d) > self.credits + 1:
                break
        return None

    def maxed(self):
        return len(self.owned) >= len(su.UPGRADES)

    def generators(self):
        return len(self.owned & su.GEN_IDS)

    def note_worth(self):
        """The best this run was worth so far (credits plus the price of the upgrades): what the tokens are worked out from."""
        self.run_best = max(self.run_best, self.credits + self.spent_on_upgrades)

    def idle(self, seconds):
        """Time went by: the generators and the interest add credits. Returns the whole credits added now."""
        rate = self.income()
        if rate <= 0 or seconds <= 0:
            return 0
        self.frac += rate * seconds
        got = int(self.frac)
        self.frac -= got
        self.credits = min(MAX_CREDITS, self.credits + got)
        self.passive += got
        self.note_worth()
        return got

    # ---- prestige
    def token_gain(self):
        """The Clover tokens an ascension would give now."""
        pct = self.bonus()["token_pct"] + self.pbonus()["token_pct"] + self.gbonus()["token_pct"]
        return su.tokens_for(self.run_best, pct, self.claimed)

    def ascend(self):
        """Start over (credits and upgrades go) for the Clover tokens. Returns the tokens given (0 = nothing happened)."""
        g = self.token_gain()
        if g < 1:
            return 0
        self.banked += self.run_best
        self.claimed += g
        self.tokens += g
        self.ascensions += 1
        self.asc_total += 1
        self.tokens_total += g
        self.owned = set()
        self.spent_on_upgrades = 0
        self._changed()
        self.credits = self.credits_after_ascend()
        self.loan = None                                    # (a fresh start: the debt is gone)
        self.run_best = self.credits
        self.frac = 0.0
        self.bet = 5
        self.free_left = 0
        self.fx = {}
        self.set_bet(self.bet)
        self.update_unlocks()
        return g

    def credits_after_ascend(self):
        """The credits a new run starts with."""
        return START_CREDITS + int(self.pbonus()["start_credits"]) + int(self.gbonus()["start_credits"])

    def node_cost(self, nid):
        n = su.NODES.get(nid)
        return None if n is None or nid in self.nodes or nid == su.CENTER else n["cost"]

    def can_buy_node(self, nid):
        c = self.node_cost(nid)
        return (c is not None and self.tokens >= c and su.can_reach(self.nodes, nid) and self.has_mats("node", nid)
                and self.fish.coins >= self.node_coins(nid))

    def buy_node(self, nid):
        """Spend Clover tokens on a node of the web. Returns the price, or None."""
        if not self.can_buy_node(nid):
            return None
        c = su.NODES[nid]["cost"]
        self.garden.spend(sg.mats_for("node", nid))
        self.fish.coins -= self.node_coins(nid)
        self.tokens -= c
        self.nodes.add(nid)
        self._changed()
        self.set_bet(self.bet)
        self.update_unlocks()
        return c

    def total_bet(self):
        return self.bet * self.lines

    def can_spin(self):
        return self.free_left > 0 or self.credits >= self.total_bet()

    def max_bet(self):
        """The highest bet per line: all lines together may cost 75% of the credits (more with the Higher stakes upgrade) (never less than the smallest bet, so a small
        balance can still play; spinning needs the credits for the whole bet anyway)."""
        share = int(self.credits * self.share()) // max(1, self.lines)
        return max(BETS[0], share)

    def ladder(self):
        """The bets per line that + and - step through: 1, 2, 5, 10, 25, 50, 100, then 250, 500, 1000, 2500, ... up to max_bet()."""
        top = self.max_bet()
        out = [b for b in BETS if b <= top]
        j = 1
        while 25 * 10 ** j <= top:
            out += [v * 10 ** j for v in (25, 50, 100) if v * 10 ** j <= top]
            j += 1
        return sorted(set(out))

    def set_bet(self, bet):
        """Use `bet` per line (any whole number from 1), lowered to what max_bet() allows."""
        if isinstance(bet, int) and not isinstance(bet, bool) and bet >= BETS[0]:
            self.bet = bet
        self.bet = max(BETS[0], min(self.bet, self.max_bet()))
        return self.bet

    def bet_step(self, d):
        """One step up (d > 0) or down (d < 0) the bet ladder from the bet now."""
        steps = self.ladder()
        for _ in range(abs(d)):
            if d > 0:
                up = [b for b in steps if b > self.bet]
                if not up:
                    break
                self.bet = up[0]
            else:
                down = [b for b in steps if b < self.bet]
                self.bet = down[-1] if down else BETS[0]
        self.bet = max(BETS[0], min(self.bet, self.max_bet()))
        return self.bet

    def window(self, positions=None):
        """The picture (rows of symbols, `cols` in a row) the reels show at `positions` (the symbol at the stop is the middle one, or the upper one of the two middle ones)."""
        pos = positions if positions is not None else self.positions
        rows = []
        for r in range(-((self.rows - 1) // 2), self.rows - ((self.rows - 1) // 2)):
            rows.append([self.strips[i][(pos[i] + r) % len(self.strips[i])] for i in range(self.cols)])
        return rows

    def evaluate(self, rows, bet=None, lines=None):
        """[(line number, symbols, win)] and the total win for the picture."""
        bet = self.bet if bet is None else bet
        wins, total = [], 0
        sym = self.sym_mults()
        kinds = self.kind_mults()
        for n in range(min(len(self.patterns), self.lines if lines is None else lines)):
            symbols = [rows[r][c] for r, c in self.patterns[n]]
            w = line_win(symbols, bet, self.two_cherries())
            if w:
                f = sym.get(symbols[0], 1.0) * kinds[pattern_kind(self.pattern_names[n])]
                if f != 1.0:
                    w = int(round(w * f))
                wins.append((n, symbols[:run_length(symbols)], w))
                total += w
        return wins, total

    def spin(self, now=None):
        """Pay for the spin, turn the reels (the result is decided here, the window only animates it).
        Returns {'positions', 'rows', 'wins', 'win', 'credits', 'lucky', 'cash', 'mult', 'bonus', 'free', 'jackpot', 'combo', 'streak', 'refund'};
        raises ValueError without enough credits."""
        now = self._now(now)
        b = self.bonus()
        cost = self.total_bet()
        free = False
        if self.free_left > 0:
            self.free_left -= 1
            free = True
        elif self.credits < cost:
            raise ValueError("Not enough credits.")
        elif self.rng.random() < min(0.5, b["free_spin"] + self.pbonus()["free_spin"]):
            free = True
        paid = 0 if free else cost
        self.credits -= paid
        self.spent += paid
        self.spins += 1
        if self.skin == "christmas":
            self.xmas_spins += 1
        self.positions = [self.rng.randrange(len(s)) for s in self.strips]
        rows = self.window()
        wins, total = self.evaluate(rows)
        pity = 0
        if not total:                                      # soft pity: dead spins in a row raise the luck, exponentially, until something hits
            chance = self.pity_chance()
            if chance > 0 and self.rng.random() < chance:
                best, found = None, 0
                for _ in range(PITY_TRIES):                # (the luck gives the smallest of a few wins: it rescues a bad streak without making gambling pay)
                    pos = [self.rng.randrange(len(s)) for s in self.strips]
                    self.positions = pos
                    r_ = self.window()
                    w_, t_ = self.evaluate(r_)
                    if t_:
                        found += 1
                        if best is None or t_ < best[2]:
                            best = (list(pos), r_, t_, w_)
                        if found >= PITY_PICK:
                            break
                if best is not None:
                    self.positions, rows, total, wins = best
                    pity = self.loss_run
                else:
                    self.positions = [self.rng.randrange(len(s)) for s in self.strips]
                    rows = self.window()
                    wins, total = self.evaluate(rows)
        mult = self.pay_mult()
        if mult != 1:
            total = int(round(total * mult))
        combo = streak = 0.0
        jackpot = lucky = False
        sevens = bells = bars = diamonds = 0
        if total:
            if self.buy_pending and b["after_buy"]:                  # Shopper's luck: the first win after buying an upgrade pays more
                total = int(round(total * (1 + b["after_buy"])))
            self.buy_pending = False
            for _n, syms_, _w in wins:
                if syms_ and syms_[0] == "seven" and b["seven_spins"]:
                    sevens += int(b["seven_spins"])
                elif syms_ and syms_[0] == "bell" and b["bell_secs"]:
                    bells += 1
                elif syms_ and syms_[0] == "bar" and b["bar_secs"]:
                    bars += 1
                elif syms_ and syms_[0] == "diamond" and b["diamond_secs"]:
                    diamonds += 1
            if sevens:
                self.free_left = min(SEVEN_SPINS_CAP, self.free_left + sevens)
            if len(wins) >= 2 and b["combo"]:
                combo = b["combo"]
                total = int(round(total * (1 + combo)))
            if (b["streak"] and self.win_run) or (b["comeback"] and self.loss_run):
                streak = b["streak"] * min(10, self.win_run) + b["comeback"] * min(10, self.loss_run)
                total = int(round(total * (1 + streak)))
            if b["big_win"] and total >= BIG_WIN_TIMES * cost:     # Big winner (36.3): a really big win pays more
                total = int(round(total * (1 + b["big_win"])))
            if free and b["free_win"]:                              # Free lunch (36.3): wins of spins that cost nothing
                total = int(round(total * (1 + b["free_win"])))
            jackpot = self.rng.random() < min(0.5, b["jackpot"] + self.pbonus()["jackpot"])
            if jackpot:
                total = int(round(total * (5.0 + b["jackpot_mult"])))
            lucky = self.rng.random() < self.lucky_chance()
            if lucky:
                total = int(round(total * (2.0 + b["lucky_mult"])))
            run = self.fx.get("lucky")
            if run and run[0] > now:
                total = int(round(total * run[1]))
            self.win_run += 1
            self.loss_run = 0
        else:
            self.loss_run += 1
            self.win_run = 0
        ticket = 0
        if total and self.gacha.unlocked:                  # a big win may drop a Wish ticket
            ticket = self.gacha.roll_win(total, cost, self.ticket_mult())
            self.new_tickets += ticket
        cash = 0 if total else int(paid * self.cashback_share())
        refund = int(paid * min(0.5, b["refund"]))
        extra = self.spin_bonus()
        if bells or bars or diamonds or (not total and b["lose_secs"]):
            inc = self.flat_income(now)
            extra += int((bells * b["bell_secs"] + bars * b["bar_secs"] + diamonds * b["diamond_secs"] + (0 if total else b["lose_secs"])) * inc)
            # (Bell tip, BAR tip, Diamond tip: every winning pattern of that symbol pays seconds of the income; Tip jar: so does a spin that won nothing)
        self.credits = min(MAX_CREDITS, self.credits + total + cash + extra + refund)
        self.won += total
        self.biggest = max(self.biggest, total)
        self.note_worth()
        self.update_unlocks()
        loan_event = None
        if self.loan is not None:
            self.loan["left"] = max(0, self.loan["left"] - 1)
            loan_event = self.loan_check()
        return {"loan": loan_event, "positions": list(self.positions), "rows": rows, "wins": wins, "win": total, "credits": self.credits, "lucky": lucky, "cash": cash,
                "mult": mult, "bonus": extra, "free": free, "jackpot": jackpot, "combo": combo, "streak": streak, "refund": refund, "pity": pity, "dead": self.loss_run, "sevens": sevens, "ticket": ticket, "bells": bells}

    # ---- power-ups
    def pu_strength(self):
        return 1.0 + self.bonus()["pu_power"] + self.pbonus()["pu_power"] + self.gbonus()["pu_power"]

    def pu_longer(self):
        return self.bonus()["pu_time"] + self.pbonus()["pu_time"]

    def pu_interval(self):
        """Seconds between two orbs."""
        return meta.ORB_EVERY / (1.0 + self.bonus()["pu_rate"] + self.pbonus()["pu_rate"] + self.gbonus()["pu_rate"])

    def frenzy_mult(self, now=None):
        run = self.fx.get("frenzy")
        return run[1] if run and run[0] > self._now(now) else 1.0

    def active_powerups(self, now=None):
        """[(kind, seconds left, seconds in all)] of the power-ups that run now."""
        now = self._now(now)
        out = []
        for kind, (until, _v) in list(self.fx.items()):
            if until > now:
                out.append((kind, until - now, meta.power_seconds(kind, self.pu_longer())))
            else:
                del self.fx[kind]
        return out

    def orb_tick(self, now=None):
        """Call every now and then: makes an orb appear when it is time (returns it then) and lets an old one float away."""
        now = self._now(now)
        if self.orb is not None:
            if now >= self.orb["until"]:
                self.orb = None
                self.next_orb = now + self.pu_interval() * self.rng.uniform(0.5, 0.9)
            return None
        kinds = [k for k in meta.POWERUP_ORDER if k in self.pbonus()["pu_kinds"]]
        if not kinds:                                      # (no orbs until the Powerups branch of the prestige web opened one)
            return None
        if now >= self.next_orb:
            kind = self.rng.choices(kinds, weights=[meta.POWERUP_WEIGHT[k] for k in kinds])[0]
            self.orb = {"kind": kind, "until": now + meta.ORB_LIFE, "x": self.rng.uniform(0.12, 0.88), "y": self.rng.uniform(0.18, 0.80), "born": now}
            return self.orb
        return None

    def take_orb(self, now=None):
        """The player clicked the orb: use it. Returns {'kind', 'value', 'text', 'gain'} (None when there was no orb)."""
        if self.orb is None:
            return None
        now = self._now(now)
        kind = self.orb["kind"]
        self.orb = None
        self.next_orb = now + self.pu_interval() * self.rng.uniform(0.7, 1.3)
        strength = self.pu_strength()
        value = meta.power_value(kind, strength)
        secs = meta.power_seconds(kind, self.pu_longer())
        gain = 0
        if kind in ("frenzy", "lucky", "sale"):
            self.fx[kind] = (now + secs, value)
        elif kind == "spins":
            self.free_left += int(value)
        else:                                               # a cash drop / a time warp / a vault: so many seconds of the income at once
            rate = self.flat_income(now) + self.interest_rate() * self.credits
            gain = max(int(rate * value), 10 * self.total_bet())
            self.credits = min(MAX_CREDITS, self.credits + gain)
            self.passive += gain
            self.note_worth()
        self.orbs_taken += 1
        self.orb_kinds[kind] = self.orb_kinds.get(kind, 0) + 1
        self.set_bet(self.bet)
        return {"kind": kind, "value": value, "text": meta.power_text(kind, strength, self.pu_longer()), "gain": gain}

    # ---- Transcend (a last reset, for Aether and the giga upgrades)
    def aether_gain(self):
        return meta.aether_gain(self.claimed)

    def can_transcend(self):
        return bool(self.pbonus()["transcend"]) and self.aether_gain() >= 1

    def transcend(self):
        """Reset everything (credits, upgrades, the prestige web, tokens, ascensions) for Aether. Returns the Aether given (0 = nothing happened)."""
        if not self.can_transcend():
            return 0
        self.update_unlocks()                               # (note what this cycle reached before it is reset)
        g = self.aether_gain()
        self.aether += g
        self.aether_all += g
        self.transcends += 1
        self.owned = set()
        self.nodes = {n for n in self.nodes if su.NODES.get(n, {}).get("permanent")}          # (the Greenhouse and the Fishing licence stay)
        self.tokens = self.claimed = self.banked = self.ascensions = 0
        self.spent_on_upgrades = 0
        self._changed()
        self.credits = self.credits_after_ascend()
        self.loan = None                                    # (a fresh start: the debt is gone)
        self.run_best = self.credits
        self.frac = 0.0
        self.bet = 5
        self.free_left = 0
        self.fx = {}
        self.orb = None
        self.buy_pending = False
        self.win_run = self.loss_run = 0
        self.set_bet(self.bet)
        if self.transcends >= meta.FINALE_AT and not self.finale_seen:
            self.finale_pending = True
        self.update_unlocks()
        return g

    def can_buy_giga(self, gid):
        g = meta.GIGA_BY_ID.get(gid)
        return (g is not None and gid not in self.giga and self.aether >= g[3] and self.has_mats("giga", gid)
                and self.fish.has_extra(sfi.extra_cost("giga", gid)))

    def buy_giga(self, gid):
        if not self.can_buy_giga(gid):
            return None
        c = meta.GIGA_BY_ID[gid][3]
        self.garden.spend(sg.mats_for("giga", gid))
        self.fish.spend_extra(sfi.extra_cost("giga", gid))
        self.aether -= c
        self.giga.add(gid)
        self._changed()
        self.set_bet(self.bet)
        self.update_unlocks()
        return c

    # ---- skins, effects and the Toolbox unlocks
    def facts(self):
        return {"ascensions": self.asc_total, "transcends": self.transcends, "tokens_all": self.tokens_total, "nodes": self.best_nodes,
                "best_owned": self.best_owned, "golden": self.golden_seen, "giga": len(self.giga), "spins": self.spins, "xmas_spins": self.xmas_spins,
                "house_cos": self.house.cosmetic_ids()}

    def update_unlocks(self):
        """Note what was reached and unlock what that earns. New things are put in self.news (the screen tells the player)."""
        self.best_owned = max(self.best_owned, len(self.owned))
        self.best_nodes = max(self.best_nodes, len(self.nodes))
        self.asc_total = max(self.asc_total, self.ascensions)
        self.tokens_total = max(self.tokens_total, self.claimed)
        if "omega" in self.owned:
            self.golden_seen = True
        if self.tokens_total >= 1 and not self.arcade.unlocked:
            self.arcade.unlocked = True
            self.news.append(("arcade", "arcade"))
        if self.tokens_total >= sho.UNLOCK_TOKENS and not self.house.unlocked:
            self.house.unlocked = True
            self.news.append(("arcade", "house"))
        f = self.facts()
        for e in meta.EFFECTS:
            if e[0] not in self.effects and e[2] in self.owned:
                self.effects.add(e[0])
                self.effects_on.add(e[0])
                self.news.append(("effect", e[0]))
        for sk in meta.SKINS:
            if sk[0] not in self.skins and meta.skin_unlocked(sk[0], f):
                self.skins.add(sk[0])
                self.news.append(("skin", sk[0]))
        for uid, _name, _need, check in meta.UNLOCKS:
            if uid not in self.unlocked and check(f):
                self.unlocked.add(uid)
                self.news.append(("unlock", uid))

    def set_skin(self, sid):
        if sid in self.skins and sid in meta.SKIN_BY_ID:
            self.skin = sid
            return True
        return False

    def toggle_effect(self, eid):
        if eid not in self.effects:
            return False
        if eid in self.effects_on:
            self.effects_on.discard(eid)
        else:
            self.effects_on.add(eid)
        return True

    def pop_news(self):
        out, self.news = self.news, []
        return out

    def return_to_player(self, bet=1):
        """The share of the money bet that comes back (before the upgrades that pay more): worked out for every pattern from the strips, exact
        (the cells of a pattern sit on different reels, which turn on their own; a column is worked out on its strip)."""
        return rtp_of(self.strips, self.patterns, self.rows, self.symbols, self.sym_mults(), self.two_cherries())

    def state(self):
        return {"credits": self.credits, "bet": self.bet, "lines": self.lines, "spent": self.spent, "won": self.won,
                "spins": self.spins, "biggest": self.biggest, "owned": sorted(self.owned), "nodes": sorted(self.nodes), "loan": dict(self.loan) if self.loan else None,
                "garden": self.garden.to_dict(), "fish": self.fish.to_dict(), "crafting": self.crafting.to_dict(), "gacha": self.gacha.to_dict(), "arcade": self.arcade.to_dict(), "house": self.house.to_dict(), "tokver": 2, "skips": self.skips, "skipped_secs": self.skipped_secs, "play_secs": int(self.play_secs), "loans_taken": self.loans_taken, "loans_repaid": self.loans_repaid, "games_lost": self.games_lost, "auto_repay": self.auto_repay,
                "passive": self.passive, "run_best": self.run_best, "banked": self.banked, "claimed": self.claimed, "tokens": self.tokens,
                "ascensions": self.ascensions, "spent_up": self.spent_on_upgrades, "at": time.time(),
                "giga": sorted(self.giga), "aether": self.aether, "aether_all": self.aether_all, "transcends": self.transcends,
                "finale_seen": self.finale_seen, "finale_pending": self.finale_pending, "asc_total": self.asc_total, "tokens_total": self.tokens_total,
                "best_owned": self.best_owned, "best_nodes": self.best_nodes, "golden_seen": self.golden_seen, "skin": self.skin,
                "skins": sorted(self.skins), "effects": sorted(self.effects), "effects_on": sorted(self.effects_on),
                "unlocked": sorted(self.unlocked), "xmas_spins": self.xmas_spins, "orbs_taken": self.orbs_taken, "orb_kinds": dict(self.orb_kinds)}

    def load(self, data, now=None):
        if not isinstance(data, dict):
            return

        def whole(key, top=MAX_CREDITS):
            v = data.get(key, 0)
            return max(0, min(top, int(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else 0

        try:
            self.credits = whole("credits") if "credits" in data else START_CREDITS
            bet = data.get("bet")
            self.bet = bet if isinstance(bet, int) and not isinstance(bet, bool) and 1 <= bet <= MAX_CREDITS else 5
            self.spent, self.won = whole("spent"), whole("won")
            self.spins, self.biggest = whole("spins"), whole("biggest")
            self.passive = whole("passive")
            self.loans_taken, self.loans_repaid, self.games_lost = whole("loans_taken"), whole("loans_repaid"), whole("games_lost")
            self.auto_repay = data.get("auto_repay") is not False
            ln = data.get("loan")
            self.loan = None
            if isinstance(ln, dict) and all(isinstance(ln.get(k), (int, float)) and not isinstance(ln.get(k), bool) for k in ("taken", "owed", "left", "spins")):
                self.loan = {k: max(0, min(MAX_CREDITS, int(ln[k]))) for k in ("taken", "owed", "left", "spins")}
                if self.loan["owed"] <= 0:
                    self.loan = None
            self.banked, self.claimed, self.tokens = whole("banked"), whole("claimed"), whole("tokens")
            self.ascensions = whole("ascensions")
            self.spent_on_upgrades = whole("spent_up")
            owned = data.get("owned")
            old_licence = isinstance(owned, list) and "fish_licence" in owned                  # (36.1 saves: the Fishing licence was an upgrade; it is a prestige node now, fishing stays open)
            self.owned = {u for u in owned if isinstance(u, str) and u in su.UPGRADE} if isinstance(owned, list) else set()
            nodes = data.get("nodes")
            self.nodes = {n for n in nodes if isinstance(n, str) and n in su.NODES and n != su.CENTER} if isinstance(nodes, list) else set()
            giga = data.get("giga")
            self.giga = {g for g in giga if isinstance(g, str) and g in meta.GIGA_BY_ID} if isinstance(giga, list) else set()
            self.aether, self.aether_all, self.transcends = whole("aether"), whole("aether_all"), whole("transcends")
            self.asc_total, self.tokens_total = max(whole("asc_total"), self.ascensions), max(whole("tokens_total"), self.claimed)
            self.best_owned, self.best_nodes = max(whole("best_owned"), len(self.owned)), max(whole("best_nodes"), len(self.nodes))
            self.xmas_spins, self.orbs_taken = whole("xmas_spins"), whole("orbs_taken")
            self.finale_seen, self.finale_pending = data.get("finale_seen") is True, data.get("finale_pending") is True
            self.golden_seen = data.get("golden_seen") is True or "omega" in self.owned
            kinds = data.get("orb_kinds")
            self.orb_kinds = {k: int(v) for k, v in kinds.items() if k in meta.POWERUPS and isinstance(v, int) and not isinstance(v, bool) and v > 0} \
                if isinstance(kinds, dict) else {}

            def names(key, allowed, extra=()):
                v = data.get(key)
                return {x for x in v if isinstance(x, str) and x in allowed} | set(extra) if isinstance(v, list) else set(extra)
            self.skins = names("skins", meta.SKIN_BY_ID, ("classic", "christmas"))
            self.effects = names("effects", meta.EFFECT_BY_ID)
            self.effects_on = names("effects_on", meta.EFFECT_BY_ID) & self.effects
            self.unlocked = names("unlocked", meta.UNLOCK_BY_ID)
            sk = data.get("skin")
            self.skin = sk if isinstance(sk, str) and sk in self.skins else "classic"
            self.garden.load(data.get("garden"))
            self.fish.load(data.get("fish"))
            if old_licence:
                self.fish.unlocked = True
            self.crafting.load(data.get("crafting"))
            self.gacha.load(data.get("gacha"))
            self.arcade.load(data.get("arcade"))
            self.house.load(data.get("house"))
            self.skips, self.skipped_secs, self.play_secs = whole("skips"), whole("skipped_secs"), whole("play_secs")
            self._changed()
            if self.credits <= 0:
                self.credits = START_CREDITS
            self.run_best = max(whole("run_best"), self.credits + self.spent_on_upgrades)
            # offline income (the Night shift nodes, Night owl, the giga dreams): a share of the income of the generators for the time the Toolbox was closed
            pb, gb = self.pbonus(), self.gbonus()
            share = min(1.0, max(pb["offline"], gb["offline"]) + self.bonus()["offline_pct"])
            hours = max(pb["offline_hours"], gb["offline_hours"], 8 if self.bonus()["offline_pct"] > 0 else 0)
            at = data.get("at")
            now = time.time() if now is None else now
            self.offline_gain = 0
            if share > 0 and isinstance(at, (int, float)) and not isinstance(at, bool) and 0 < at < now:
                secs = min(now - at, hours * 3600)
                self.offline_gain = int(self.flat_income(now) * secs * share)
                self.credits = min(MAX_CREDITS, self.credits + self.offline_gain)
                self.passive += self.offline_gain
                self.note_worth()
            if self.garden.unlocked and isinstance(at, (int, float)) and not isinstance(at, bool) and 0 < at < now:
                self.garden.catch_up(now - at, pb["garden_speed"], self.garden_plots(), pb["breed_speed"])            # (the plants kept growing while the Toolbox was closed)
            if self.crafting.unlocked and isinstance(at, (int, float)) and not isinstance(at, bool) and 0 < at < now:
                self.crafting.catch_up(now - at)                                                         # (a trinket that was being made went on)
            self.arcade_offline = 0
            if self.arcade.unlocked and isinstance(at, (int, float)) and not isinstance(at, bool) and 0 < at < now:
                self.arcade_offline = self._arcade_catch_up(now - at)                                   # (the games went on while the Toolbox was closed)
            self.fish_offline = 0
            if self.fish.unlocked and isinstance(at, (int, float)) and not isinstance(at, bool) and 0 < at < now:
                self.fish_offline = self.fish.catch_up(now - at, self.fish_pb())                      # (the night net kept fishing)
        except (TypeError, ValueError, OverflowError):
            pass
        if self.credits <= 0:
            self.credits = START_CREDITS
        self.set_bet(self.bet)
        self.next_orb = self._now(now) + meta.ORB_FIRST
        self.update_unlocks()


# ================================================================ hacker screen text
HEX = "0123456789abcdef"
WORDS = ("kernel", "root", "sudo", "ssh", "proxy", "firewall", "bypass", "decrypt", "payload", "socket", "daemon", "token",
         "cipher", "handshake", "buffer", "overflow", "mainframe", "backdoor", "packet", "inject", "exfil", "vector",
         "hash", "checksum", "tunnel", "uplink", "relay", "node", "cluster", "shell", "binary", "stack", "heap")
STATUS = ("ACCESS GRANTED", "ENCRYPTING...", "DECRYPTING...", "UPLOADING", "DOWNLOADING", "SCANNING PORTS", "BREACH DETECTED",
          "FIREWALL DOWN", "ROOT OBTAINED", "SYNCING", "PATCHING", "COMPILING", "CONNECTION ESTABLISHED", "TRACE BLOCKED")


def hacker_line(rng=random, width=100):
    """One line of nonsense that looks like busy computer work."""
    kind = rng.random()
    if kind < 0.25:
        return " ".join("".join(rng.choice(HEX) for _ in range(2)) for _ in range(rng.randint(8, max(9, width // 3))))
    if kind < 0.45:
        return "0x%08X: %s" % (rng.randrange(1 << 32), " ".join("%02x" % rng.randrange(256) for _ in range(rng.randint(6, 16))))
    if kind < 0.60:
        return "[%s] %s %d.%d.%d.%d:%d -> %s" % (rng.choice(("OK", "OK", "OK", "WARN", "FAIL")), rng.choice(("SYN", "ACK", "GET", "POST", "PUSH")),
                                                  rng.randrange(1, 255), rng.randrange(256), rng.randrange(256),
                                                  rng.randrange(1, 255), rng.randrange(1, 65535), rng.choice(WORDS))
    if kind < 0.75:
        return "%s%s(%s, %s) { return %s_%s ^ 0x%x; }" % (rng.choice(("int ", "void ", "static ", "")), rng.choice(WORDS),
                                                           rng.choice(WORDS), rng.choice(("buf", "ctx", "ptr", "len")),
                                                           rng.choice(WORDS), rng.choice(WORDS), rng.randrange(1 << 16))
    if kind < 0.85:
        return ">>> %s" % rng.choice(STATUS)
    if kind < 0.93:
        return "".join(rng.choice(HEX + "ghijklmnopqrstuvwxyz#$%&*") for _ in range(rng.randint(20, max(21, width))))
    return "%s@%s:~$ %s --%s %s" % (rng.choice(("root", "admin", "neo", "ghost")), rng.choice(WORDS),
                                     rng.choice(("nmap", "ssh", "curl", "chmod", "grep", "cat", "tar")), rng.choice(WORDS),
                                     "".join(rng.choice(HEX) for _ in range(rng.randint(4, 12))))


# ================================================================ temporary pictures / videos (never kept)
class TempMedia:
    """One folder in the system's temp area that holds the videos (and anything else) the Silly tool downloads just to
    show them. Rolling a new result, leaving the tool and closing Toolbox all empty it; a crash is cleaned up the next
    time Toolbox starts (`purge_stale`)."""
    ROOT_NAME = "ToolboxSillyMedia"

    def __init__(self, root=None):
        import os
        import tempfile
        self.root = root or os.path.join(tempfile.gettempdir(), self.ROOT_NAME)
        self.dir = None
        self.token = "%d-%06d" % (os.getpid(), random.randrange(10 ** 6))

    def folder(self):
        import os
        if self.dir is None:
            self.dir = os.path.join(self.root, "s" + self.token)
        os.makedirs(self.dir, exist_ok=True)
        return self.dir

    def path(self, name):
        import os
        return os.path.join(self.folder(), os.path.basename(name))

    def files(self):
        import os
        try:
            return [os.path.join(self.dir, n) for n in os.listdir(self.dir)] if self.dir else []
        except OSError:
            return []

    def clear(self, keep=None):
        """Delete every file here (except the path `keep`, if given)."""
        import os
        import shutil
        for p in self.files():
            if keep and os.path.abspath(p) == os.path.abspath(keep):
                continue
            try:
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
            except OSError:
                pass

    def remove(self):
        import shutil
        if self.dir:
            shutil.rmtree(self.dir, ignore_errors=True)
            self.dir = None

    def size(self):
        import os
        total = 0
        for p in self.files():
            try:
                total += os.path.getsize(p)
            except OSError:
                pass
        return total


def purge_stale(root=None, keep=None):
    """Remove every session folder of the temp area except `keep` (a folder path) - leftovers of a crashed run - and the
    old permanent "view" folder of earlier versions. Returns how many folders were removed."""
    import os
    import shutil
    import tempfile
    root = root or os.path.join(tempfile.gettempdir(), TempMedia.ROOT_NAME)
    removed = 0
    try:
        names = os.listdir(root)
    except OSError:
        return 0
    for n in names:
        p = os.path.join(root, n)
        if keep and os.path.abspath(p) == os.path.abspath(keep):
            continue
        try:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
            removed += 1
        except OSError:
            pass
    return removed


def purge_legacy_view(folder):
    """Earlier versions kept opened pictures in <data>/silly/view. They are not needed any more."""
    import os
    import shutil
    if os.path.isdir(folder):
        shutil.rmtree(folder, ignore_errors=True)
        return True
    return False
