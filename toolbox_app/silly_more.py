"""V30 additions for the Silly tool, as plain logic (no windows): more GIF sources (Giphy, Klipy, ducks, anime
reactions), searching Xvideos / Pornhub by tags, Tic-tac-toe with four levels, the slot machine and the "hacker screen"
text. The window code lives in tools/silly.py."""
import random
import time
import re
import urllib.parse

from toolbox_app import slots_upgrades as su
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
# how many of each symbol sit on a reel strip (the strip is what the reel turns through)
STRIP = {"cherry": 5, "lemon": 5, "orange": 4, "clover": 3, "bell": 2, "bar": 2, "seven": 1, "diamond": 1}
# paid for three in a row on a line, times the bet on that line
PAYOUT = {"cherry": 12, "lemon": 18, "orange": 30, "clover": 55, "bell": 110, "bar": 210, "seven": 480, "diamond": 1200}
TWO_CHERRIES = 5                                                # two cherries from the left of a line
# The patterns of the 3x3 grid, as (row, column) cells: the three rows, the two diagonals and the three columns. A pattern wins when
# its three cells show the same symbol (two cherries at the start of a pattern pay a little).
PATTERNS = (((1, 0), (1, 1), (1, 2)), ((0, 0), (0, 1), (0, 2)), ((2, 0), (2, 1), (2, 2)),
            ((0, 0), (1, 1), (2, 2)), ((2, 0), (1, 1), (0, 2)),
            ((0, 0), (1, 0), (2, 0)), ((0, 1), (1, 1), (2, 1)), ((0, 2), (1, 2), (2, 2)))
PATTERN_NAMES = ("Middle row", "Top row", "Bottom row", "Diagonal down", "Diagonal up", "Left column", "Middle column", "Right column")
PAYLINES = tuple(tuple(r for r, _c in pat) for pat in PATTERNS)         # (kept for the rows of the old five lines; the cells are in PATTERNS)
BETS = (1, 2, 5, 10, 25, 50, 100)                          # the first steps of the bet ladder (it goes on 250, 500, 1000, ... as far as the credits allow)
MAX_BET_SHARE = 0.75                                       # the whole bet (bet per line x lines) may be this share of the credits, at most
MAX_LINES = len(PATTERNS)


def make_strip(rng=random):
    strip = [s for s in SYMBOLS for _ in range(STRIP[s])]
    rng.shuffle(strip)
    return strip


def line_win(symbols, bet, two=None):
    """What one line of three symbols pays for `bet` credits on that line (0 for nothing). `two` = what two cherries pay (times the bet)."""
    a, b, c = symbols
    if a == b == c:
        return PAYOUT[a] * bet
    if a == "cherry" and b == "cherry":
        return (TWO_CHERRIES if two is None else two) * bet
    return 0


# ---- the incremental part (the upgrades and the prestige web are in slots_upgrades.py)
START_CREDITS = 100
REFILL_BASE = 50                                           # what "Refill credits" gives (it adds this to what you have, it is no fresh start)
MAX_CREDITS = 10 ** 30


class SlotMachine:
    """Three reels, five lines, fake credits. `strips` are fixed so the odds are the same for the whole session."""

    def __init__(self, credits=START_CREDITS, strips=None, rng=random):
        self.rng = rng
        self.strips = strips or [make_strip(random.Random(i + 11)) for i in range(3)]
        self.credits = int(credits)
        self.bet = 5
        self.lines = MAX_LINES
        self.positions = [0, 0, 0]
        self.spent = 0
        self.won = 0
        self.spins = 0
        self.biggest = 0
        self.owned = set()                                 # the ids of the upgrades bought in this run (slots_upgrades.UPGRADES)
        self.nodes = set()                                 # the ids of the nodes of the prestige web that are bought (kept for good)
        self.refills = 0
        self.frac = 0.0                                    # the part of a credit that the auto income and the interest have made so far
        self.passive = 0                                   # credits made by the auto income and the interest in all
        self.run_best = int(credits)                       # the most this run was worth (credits + what the upgrades cost) so far
        self.banked = 0                                    # what the earlier runs were worth in all
        self.claimed = 0                                   # the Clover tokens that were given so far (all ascensions)
        self.tokens = 0                                    # the Clover tokens that can be spent now
        self.ascensions = 0
        self.spent_on_upgrades = 0                         # what the upgrades of this run cost
        self.offline_gain = 0                              # credits made while the Toolbox was closed (set by load(), shown once)
        self._bc = self._pc = None

    # ---- the bonuses (cached until something is bought)
    def bonus(self):
        if self._bc is None:
            self._bc = su.bonus(self.owned)
        return self._bc

    def pbonus(self):
        if self._pc is None:
            self._pc = su.prestige_bonus(self.nodes)
        return self._pc

    def _changed(self):
        self._bc = self._pc = None

    def refill_amount(self):
        return REFILL_BASE + int(self.bonus()["refill_add"])

    def omega(self):
        return 2 if self.bonus()["omega"] else 1

    def pay_mult(self):
        return (1 + self.bonus()["win_pct"] + self.pbonus()["win_pct"]) * self.omega()

    def two_cherries(self):
        return TWO_CHERRIES + int(self.bonus()["cherry"])

    def cashback_share(self):
        return self.bonus()["cashback"] + self.pbonus()["cashback"]

    def lucky_chance(self):
        return min(0.9, self.bonus()["lucky"] + self.pbonus()["lucky"])

    def share(self):
        return min(1.0, MAX_BET_SHARE + self.bonus()["betshare"])

    def income_mult(self):
        """Everything that multiplies the income: Marketing, Franchise, the web, the tokens, the Omega machine."""
        b, pb = self.bonus(), self.pbonus()
        return (1 + b["income_pct"] + pb["income_pct"]) * (1 + su.TOKEN_PER_LIFETIME * self.claimed) * self.omega()

    def flat_income(self):
        """Credits a second from the generators (the interest is not in this)."""
        return self.bonus()["income_flat"] * self.income_mult()

    def interest_rate(self):
        return self.bonus()["interest"] + self.pbonus()["interest"]

    def income(self):
        """Credits a second: the generators plus the interest on the credits."""
        return self.flat_income() + self.interest_rate() * self.credits

    def spin_bonus(self):
        """What every spin pays on top: some seconds of the income of the generators."""
        return int(self.bonus()["spin_secs"] * self.flat_income())

    def machine_tier(self):
        """How big and fancy the machine looks: 0 at the start, up to 9 (the nodes of the Machine branch, and one for the first ascension)."""
        return min(9, self.pbonus()["machine_nodes"] + (1 if self.ascensions else 0))

    # ---- buying
    def cost_of(self, uid):
        u = su.UPGRADE.get(uid)
        return None if u is None or uid in self.owned else u["cost"]

    def locked_by(self, uid):
        return su.locked_by(self.owned, uid)

    def can_buy(self, uid):
        c = self.cost_of(uid)
        return c is not None and self.credits >= c and self.locked_by(uid) is None

    def buy(self, uid):
        """Buy an upgrade. Returns the price paid, or None (unknown, bought already, the one before it is missing, not enough credits)."""
        if not self.can_buy(uid):
            return None
        c = su.UPGRADE[uid]["cost"]
        self.credits -= c
        self.spent_on_upgrades += c
        self.owned.add(uid)
        self._changed()
        self.set_bet(self.bet)
        return c

    def buyable(self):
        """The ids of the upgrades that can be bought right now, cheapest first."""
        return [u["id"] for u in su.UPGRADES if self.can_buy(u["id"])]

    def auto_buy(self):
        """The Auto buyer: buy the cheapest upgrade that can be bought. Returns its id (or None)."""
        for u in su.UPGRADES:
            if self.can_buy(u["id"]):
                self.buy(u["id"])
                return u["id"]
            if u["cost"] > self.credits:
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
        return max(0, su.tokens_for(self.banked + self.run_best, self.pbonus()["token_pct"]) - self.claimed)

    def ascend(self):
        """Start over (credits and upgrades go) for the Clover tokens. Returns the tokens given (0 = nothing happened)."""
        g = self.token_gain()
        if g < 1:
            return 0
        self.banked += self.run_best
        self.claimed += g
        self.tokens += g
        self.ascensions += 1
        self.owned = set()
        self.spent_on_upgrades = 0
        self._changed()
        self.credits = START_CREDITS + int(self.pbonus()["start_credits"])
        self.run_best = self.credits
        self.frac = 0.0
        self.bet = 5
        self.set_bet(self.bet)
        return g

    def credits_after_ascend(self):
        """The credits a new run starts with."""
        return START_CREDITS + int(self.pbonus()["start_credits"])

    def node_cost(self, nid):
        n = su.NODES.get(nid)
        return None if n is None or nid in self.nodes or nid == su.CENTER else n["cost"]

    def can_buy_node(self, nid):
        c = self.node_cost(nid)
        return c is not None and self.tokens >= c and su.can_reach(self.nodes, nid)

    def buy_node(self, nid):
        """Spend Clover tokens on a node of the web. Returns the price, or None."""
        if not self.can_buy_node(nid):
            return None
        c = su.NODES[nid]["cost"]
        self.tokens -= c
        self.nodes.add(nid)
        self._changed()
        self.set_bet(self.bet)
        return c

    def total_bet(self):
        return self.bet * self.lines

    def can_spin(self):
        return self.credits >= self.total_bet()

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
        """The 3x3 picture (rows of symbols) the reels show at `positions` (the symbol at the stop is the middle one)."""
        pos = positions if positions is not None else self.positions
        rows = []
        for r in (-1, 0, 1):
            rows.append([self.strips[i][(pos[i] + r) % len(self.strips[i])] for i in range(3)])
        return rows

    def evaluate(self, rows, bet=None, lines=None):
        """[(line number, symbols, win)] and the total win for the picture."""
        bet = self.bet if bet is None else bet
        wins, total = [], 0
        for n in range(self.lines if lines is None else lines):
            symbols = [rows[r][c] for r, c in PATTERNS[n]]
            w = line_win(symbols, bet, self.two_cherries())
            if w:
                wins.append((n, symbols, w))
                total += w
        return wins, total

    def spin(self):
        """Pay for the spin, turn the reels (the result is decided here, the window only animates it).
        Returns {'positions', 'rows', 'wins', 'win', 'credits'}; raises ValueError without enough credits."""
        cost = self.total_bet()
        if self.credits < cost:
            raise ValueError("Not enough credits.")
        self.credits -= cost
        self.spent += cost
        self.spins += 1
        self.positions = [self.rng.randrange(len(s)) for s in self.strips]
        rows = self.window()
        wins, total = self.evaluate(rows)
        mult = self.pay_mult()
        if mult != 1:
            total = int(round(total * mult))
        lucky = bool(total) and self.rng.random() < self.lucky_chance()
        if lucky:
            total *= 2
        cash = 0 if total else int(cost * self.cashback_share())
        extra = self.spin_bonus()
        self.credits = min(MAX_CREDITS, self.credits + total + cash + extra)
        self.won += total
        self.biggest = max(self.biggest, total)
        self.note_worth()
        return {"positions": list(self.positions), "rows": rows, "wins": wins, "win": total, "credits": self.credits, "lucky": lucky, "cash": cash,
                "mult": mult, "bonus": extra}

    def refill(self):
        """Out of credits: a few more pretend credits (50 to begin with, more with the Bigger refill upgrade). It adds to what is left."""
        self.credits += self.refill_amount()
        self.refills += 1
        self.set_bet(self.bet)
        return self.credits

    def return_to_player(self, bet=1):
        """The exact share of the money bet that comes back over all possible stops of the three reels."""
        n0, n1, n2 = (len(s) for s in self.strips)
        paid = 0
        for a in range(n0):
            for b in range(n1):
                for c in range(n2):
                    rows = self.window([a, b, c])
                    paid += self.evaluate(rows, bet=bet, lines=MAX_LINES)[1]
        return paid / float(n0 * n1 * n2 * MAX_LINES * bet)

    def state(self):
        return {"credits": self.credits, "bet": self.bet, "lines": self.lines, "spent": self.spent, "won": self.won,
                "spins": self.spins, "biggest": self.biggest, "owned": sorted(self.owned), "nodes": sorted(self.nodes), "refills": self.refills,
                "passive": self.passive, "run_best": self.run_best, "banked": self.banked, "claimed": self.claimed, "tokens": self.tokens,
                "ascensions": self.ascensions, "spent_up": self.spent_on_upgrades, "at": time.time()}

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
            self.refills, self.passive = whole("refills"), whole("passive")
            self.banked, self.claimed, self.tokens = whole("banked"), whole("claimed"), whole("tokens")
            self.ascensions = whole("ascensions")
            self.spent_on_upgrades = whole("spent_up")
            owned = data.get("owned")
            self.owned = {u for u in owned if isinstance(u, str) and u in su.UPGRADE} if isinstance(owned, list) else set()
            nodes = data.get("nodes")
            self.nodes = {n for n in nodes if isinstance(n, str) and n in su.NODES and n != su.CENTER} if isinstance(nodes, list) else set()
            self._changed()
            if self.credits <= 0:
                self.credits = START_CREDITS
            self.run_best = max(whole("run_best"), self.credits + self.spent_on_upgrades)
            # offline income (the Night shift nodes): a share of the income of the generators for the time the Toolbox was closed
            pb = self.pbonus()
            at = data.get("at")
            now = time.time() if now is None else now
            self.offline_gain = 0
            if pb["offline"] > 0 and isinstance(at, (int, float)) and not isinstance(at, bool) and 0 < at < now:
                secs = min(now - at, pb["offline_hours"] * 3600)
                self.offline_gain = int(self.flat_income() * secs * pb["offline"])
                self.credits = min(MAX_CREDITS, self.credits + self.offline_gain)
                self.passive += self.offline_gain
                self.note_worth()
        except (TypeError, ValueError, OverflowError):
            pass
        if self.credits <= 0:
            self.credits = START_CREDITS
        self.set_bet(self.bet)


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
