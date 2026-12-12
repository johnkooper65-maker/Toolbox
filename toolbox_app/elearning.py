"""E-learning: decks of flash cards with spaced repetition, quizzes and import / export (no windows in here, so it can be tested).

A deck is one JSON file in the data folder: {"id", "name", "new_per_day", "cards": [...], "log": {"2026-12-11": {"reviews": 12, "new": 5, "right": 10}}}.
A card: {"id", "f" (front), "b" (back), "hint", "state" ("new" | "learn" | "review"), "step", "ivl" (days), "ease", "due" (a day number
for review cards, seconds for cards that are being learned), "reps", "lapses"}."""
import csv
import io
import json
import os
import random
import re
import time
import unicodedata
import uuid
from datetime import date, datetime, timedelta

AGAIN, HARD, GOOD, EASY = 0, 1, 2, 3
RATING_NAMES = ("Again", "Hard", "Good", "Easy")
LEARN_STEPS = (60, 600)                     # seconds: a new card comes back after a minute, then after ten
START_EASE = 2.5
MIN_EASE = 1.3
DEFAULT_NEW_PER_DAY = 20
CARD_LIMIT = 100_000


def today(now=None):
    """Today as a day number (days since 1970-01-01, local time)."""
    return (date.fromtimestamp(time.time() if now is None else now)).toordinal()


def day_text(n):
    return date.fromordinal(n).isoformat()


def new_id():
    return uuid.uuid4().hex[:12]


MEDIA_NAME = re.compile(r"^[\w][\w .()\-]{0,119}\.(png|jpe?g|gif|webp|bmp|mp3|wav|ogg|m4a|flac|aac|wma)$", re.I)
PICTURE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")


def media_name(value):
    """A picture or sound file name from a file (just the name, never a path), or "" when it is not usable."""
    name = os.path.basename(str(value or "").replace("\\", "/")).strip()
    return name if MEDIA_NAME.match(name) else ""


def new_card(front, back, hint="", img="", snd="", say=False):
    """A new card. `img` is a picture shown with the front, `snd` a sound played with the back, `say` speaks the back with the
    computer's voice (those three are only in the card when they are used)."""
    card = {"id": new_id(), "f": str(front).strip(), "b": str(back).strip(), "hint": str(hint).strip(), "state": "new", "step": 0,
            "ivl": 0, "ease": START_EASE, "due": 0, "reps": 0, "lapses": 0}
    if media_name(img):
        card["img"] = media_name(img)
    if media_name(snd):
        card["snd"] = media_name(snd)
    if say:
        card["say"] = 1
    return card


def front_text(card):
    """What to show for the front: its text, or a note when the card is only a picture."""
    return card["f"] or ("(picture)" if card.get("img") else "")


def clean_card(raw):
    """A card from a file, made safe (None when it has no front and back)."""
    if not isinstance(raw, dict):
        return None
    f, b = str(raw.get("f", "")).strip(), str(raw.get("b", "")).strip()
    img = media_name(raw.get("img"))
    if not b or (not f and not img):
        return None
    card = new_card(f, b, raw.get("hint", ""), img, raw.get("snd"), bool(raw.get("say")))
    card["id"] = str(raw.get("id") or card["id"])
    st = raw.get("state")
    card["state"] = st if st in ("new", "learn", "review") else "new"
    for key, lo, kind in (("step", 0, int), ("ivl", 0, int), ("reps", 0, int), ("lapses", 0, int)):
        try:
            card[key] = max(lo, kind(raw.get(key, 0)))
        except (TypeError, ValueError):
            card[key] = 0
    try:
        card["ease"] = min(4.0, max(MIN_EASE, float(raw.get("ease", START_EASE))))
    except (TypeError, ValueError):
        card["ease"] = START_EASE
    try:
        card["due"] = float(raw.get("due", 0))
    except (TypeError, ValueError):
        card["due"] = 0
    return card


# ============================================================================================ scheduling
def preview(card, rating, now=None, easy_bonus=1.3):
    """What a rating would do to a card, without doing it: (new fields as a dict, text such as '10m' or '3d')."""
    now = time.time() if now is None else now
    c = dict(card)
    day = today(now)
    if c["state"] in ("new", "learn"):
        relearn = c["ivl"] > 0                                                # a card that was forgotten: it keeps part of its old interval
        step = c["step"] if c["state"] == "learn" else 0
        if rating == AGAIN:
            c.update(state="learn", step=0, due=now + LEARN_STEPS[0])
        elif rating == HARD:
            c.update(state="learn", step=step, due=now + LEARN_STEPS[min(step, len(LEARN_STEPS) - 1)])
        elif rating == GOOD:
            if step + 1 < len(LEARN_STEPS) and not relearn:
                c.update(state="learn", step=step + 1, due=now + LEARN_STEPS[step + 1])
            else:
                ivl = max(1, c["ivl"]) if relearn else 1
                c.update(state="review", step=0, ivl=ivl, due=day + ivl)
        else:
            ivl = max(4, c["ivl"]) if relearn else 4
            c.update(state="review", step=0, ivl=ivl, due=day + ivl)
    else:
        ivl, ease = c["ivl"], c["ease"]
        if rating == AGAIN:
            c.update(state="learn", step=0, due=now + LEARN_STEPS[0], ivl=max(1, int(ivl * 0.5)), ease=max(MIN_EASE, ease - 0.2), lapses=c["lapses"] + 1)
        elif rating == HARD:
            n = max(ivl + 1, round(ivl * 1.2))
            c.update(ivl=n, due=day + n, ease=max(MIN_EASE, ease - 0.15))
        elif rating == GOOD:
            n = max(ivl + 1, round(ivl * ease))
            c.update(ivl=n, due=day + n)
        else:
            n = max(ivl + 2, round(ivl * ease * easy_bonus))
            c.update(ivl=n, due=day + n, ease=min(4.0, ease + 0.15))
    c["reps"] = c["reps"] + 1
    if c["state"] == "learn":
        secs = max(1, int(c["due"] - now))
        text = f"{secs // 60}m" if secs < 3600 else f"{secs // 3600}h"
        text = "<1m" if secs < 60 else text
    else:
        d = c["due"] - day
        text = f"{int(d)}d" if d < 30 else (f"{d / 30:.1f}mo".replace(".0mo", "mo") if d < 365 else f"{d / 365:.1f}y".replace(".0y", "y"))
    return c, text


def is_due(card, now=None):
    now = time.time() if now is None else now
    if card["state"] == "learn":
        return card["due"] <= now
    if card["state"] == "review":
        return card["due"] <= today(now)
    return False


# ============================================================================================ decks
class Deck:
    def __init__(self, name="New deck", deck_id=None):
        self.id = deck_id or new_id()
        self.name = name
        self.new_per_day = DEFAULT_NEW_PER_DAY
        self.cards = []
        self.log = {}
        self.created = int(time.time())
        self.path = None
        self.dirty = False                 # changed since it was last written (the window sets this)

    # ---- cards
    def add(self, front, back, hint="", img="", snd="", say=False):
        card = new_card(front, back, hint, img, snd, say)
        if not card["b"] or (not card["f"] and "img" not in card):
            return None
        self.cards.append(card)
        return card

    def by_id(self, cid):
        for c in self.cards:
            if c["id"] == cid:
                return c
        return None

    def remove(self, cid):
        n = len(self.cards)
        self.cards = [c for c in self.cards if c["id"] != cid]
        return len(self.cards) != n

    def reset_progress(self):
        for c in self.cards:
            c.update(state="new", step=0, ivl=0, ease=START_EASE, due=0, reps=0, lapses=0)

    # ---- the day's numbers
    def day_log(self, now=None):
        key = day_text(today(now))
        return self.log.setdefault(key, {"reviews": 0, "new": 0, "right": 0})

    def counts(self, now=None):
        """{"total", "new", "learning", "young", "mature", "due"}: due = learning cards that are due plus reviews due today."""
        now = time.time() if now is None else now
        out = {"total": len(self.cards), "new": 0, "learning": 0, "young": 0, "mature": 0, "due": 0}
        for c in self.cards:
            if c["state"] == "new":
                out["new"] += 1
            elif c["state"] == "learn":
                out["learning"] += 1
            else:
                out["mature" if c["ivl"] >= 21 else "young"] += 1
            if is_due(c, now):
                out["due"] += 1
        return out

    def new_left_today(self, now=None):
        used = self.log.get(day_text(today(now)), {}).get("new", 0)
        return max(0, self.new_per_day - used)

    # ---- the next card to study
    def queue(self, now=None):
        """The cards to study now, in order: learning cards that are due, reviews that are due (oldest first), then new cards (up to
        the day's limit)."""
        now = time.time() if now is None else now
        learn = sorted((c for c in self.cards if c["state"] == "learn" and c["due"] <= now), key=lambda c: c["due"])
        review = sorted((c for c in self.cards if c["state"] == "review" and c["due"] <= today(now)), key=lambda c: (c["due"], c["id"]))
        new = [c for c in self.cards if c["state"] == "new"][:self.new_left_today(now)]
        return learn + review + new

    def next_card(self, now=None):
        q = self.queue(now)
        return q[0] if q else None

    def wait_seconds(self, now=None):
        """When nothing is due but a card is still being learned: seconds until it is (None when there is no such card)."""
        now = time.time() if now is None else now
        waits = [c["due"] - now for c in self.cards if c["state"] == "learn" and c["due"] > now]
        return int(min(waits)) + 1 if waits else None

    def rate(self, card, rating, now=None):
        """Apply a rating to a card of this deck and write it in the day's log. Returns the text of the next interval."""
        now = time.time() if now is None else now
        was_new = card["state"] == "new"
        fields, text = preview(card, rating, now)
        card.update(fields)
        log = self.day_log(now)
        log["reviews"] += 1
        if rating >= GOOD:
            log["right"] += 1
        if was_new:
            log["new"] += 1
        return text

    # ---- keeping it
    def to_dict(self):
        return {"id": self.id, "name": self.name, "new_per_day": self.new_per_day, "created": self.created, "cards": self.cards, "log": self.log}

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            return None
        deck = cls(str(data.get("name") or "Deck")[:80], re.sub(r"[^0-9a-zA-Z_-]", "", str(data.get("id") or "")) or None)
        try:
            deck.new_per_day = max(0, min(1000, int(data.get("new_per_day", DEFAULT_NEW_PER_DAY))))
        except (TypeError, ValueError):
            pass
        deck.created = int(data.get("created") or time.time()) if str(data.get("created", "")).isdigit() else int(time.time())
        seen = set()
        for raw in (data.get("cards") or [])[:CARD_LIMIT]:
            c = clean_card(raw)
            if c is None or c["id"] in seen:
                continue
            seen.add(c["id"])
            deck.cards.append(c)
        log = data.get("log")
        if isinstance(log, dict):
            for k, v in log.items():
                if isinstance(v, dict) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(k)):
                    deck.log[str(k)] = {"reviews": _int(v.get("reviews")), "new": _int(v.get("new")), "right": _int(v.get("right"))}
        return deck

    def save(self, folder):
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, self.id + ".json")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False)
        os.replace(tmp, path)
        self.path = path
        return path


def _int(v):
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return 0


def load_decks(folder):
    """Every deck in the folder, by name. A damaged file is skipped (and left where it is)."""
    out = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return out
    for name in names:
        if not name.endswith(".json"):
            continue
        path = os.path.join(folder, name)
        try:
            with open(path, "r", encoding="utf-8") as f:
                deck = Deck.from_dict(json.load(f))
        except (OSError, ValueError):
            continue
        if deck is not None:
            deck.path = path
            out.append(deck)
    ids = set()
    for d in out:                                       # two files with the same deck id (a copied file): the second gets its own
        if d.id in ids:
            d.id = new_id()
        ids.add(d.id)
    return sorted(out, key=lambda d: (d.name.casefold(), d.id))


def delete_deck(folder, deck):
    path = os.path.join(folder, deck.id + ".json")
    try:
        os.remove(path)
        return True
    except OSError:
        return False


def sample_deck():
    d = Deck("Welcome to E-learning")
    for f, b, h in (("What are flash cards for?", "Learning facts by asking yourself, then checking the answer", ""),
                    ("How do you show the answer?", "Click the card, or press Space or Enter", "a key"),
                    ("What do Again / Hard / Good / Easy do?", "They tell Toolbox how well you knew it, so it can ask again sooner or later", ""),
                    ("Which keys rate a card?", "1, 2, 3 and 4", ""),
                    ("What is spaced repetition?", "Asking about a card again after longer and longer gaps, just before you would forget it", ""),
                    ("Where do you add your own cards?", "On the Cards tab, or paste a whole list there", "")):
        d.add(f, b, h)
    return d


# ============================================================================================ import / export
DELIMS = {"Auto": None, "Tab": "\t", "Comma": ",", "Semicolon": ";", "Pipe |": "|", "Dash  -  ": " - ", "Equals =": "="}


def detect_delimiter(text):
    """The separator most lines of the text have: tab, semicolon, pipe, ' - ', '=' or comma (a comma last: it is in ordinary sentences)."""
    lines = [l for l in text.splitlines() if l.strip()][:60]
    if not lines:
        return "\t"
    best, best_n = "\t", 0
    for d in ("\t", ";", "|", " - ", "=", ","):
        n = sum(1 for l in lines if d in l)
        if n > best_n and n >= max(1, int(len(lines) * 0.6)):
            best, best_n = d, n
            break
    return best


def parse_cards(text, delim=None, header=False):
    """Cards from pasted or loaded text: one card per line, front and back split by the separator (None = look which one the text uses;
    comma separated text is read as CSV, so quoted fields and commas inside quotes work). A third column is the hint.
    Returns (list of (front, back, hint), number of lines that could not be used)."""
    text = (text or "").lstrip("﻿")
    if delim is None:
        delim = detect_delimiter(text)
    rows = []
    if delim in (",", ";", "\t", "|"):
        for row in csv.reader(io.StringIO(text), delimiter=delim):
            rows.append([c.strip() for c in row])
    else:
        for line in text.splitlines():
            rows.append([p.strip() for p in line.split(delim, 2)] if line.strip() else [])
    if header and rows:
        rows = rows[1:]
    out, bad = [], 0
    for row in rows:
        if not any(row):
            continue
        if len(row) < 2 or not row[0] or not row[1]:
            bad += 1
            continue
        out.append((row[0], row[1], row[2] if len(row) > 2 else ""))
    return out, bad


def import_text(deck, text, delim=None, header=False, skip_duplicates=True):
    """Add the cards in the text to the deck. Returns (added, skipped as duplicates or unusable)."""
    rows, bad = parse_cards(text, delim, header)
    have = {(c["f"].casefold(), c["b"].casefold()) for c in deck.cards}
    added = skipped = 0
    for f, b, h in rows:
        if len(deck.cards) >= CARD_LIMIT:
            skipped += 1
            continue
        key = (f.casefold(), b.casefold())
        if skip_duplicates and key in have:
            skipped += 1
            continue
        if deck.add(f, b, h):
            have.add(key)
            added += 1
    return added, skipped + bad


def import_json(deck, text):
    """Cards of a deck exported as JSON (progress is not taken over: the cards come in as new). Returns (added, skipped)."""
    try:
        data = json.loads(text)
    except ValueError:
        return 0, 0
    raw = data.get("cards") if isinstance(data, dict) else data
    if not isinstance(raw, list):
        return 0, 0
    pairs = []
    for item in raw:
        if isinstance(item, dict):
            f, b, h = item.get("f", item.get("front", "")), item.get("b", item.get("back", "")), item.get("hint", "")
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            f, b, h = item[0], item[1], item[2] if len(item) > 2 else ""
        else:
            continue
        pairs.append(f"{f}".replace("\t", " ") + "\t" + f"{b}".replace("\t", " ") + "\t" + f"{h}".replace("\t", " "))
    return import_text(deck, "\n".join(x.replace("\n", " ") for x in pairs), "\t")


def export_csv(deck, delim=","):
    out = io.StringIO()
    w = csv.writer(out, delimiter=delim, lineterminator="\n")
    for c in deck.cards:
        w.writerow([c["f"], c["b"]] + ([c["hint"]] if c["hint"] else []))
    return out.getvalue()


def export_json(deck):
    return json.dumps({"name": deck.name, "cards": [{"front": c["f"], "back": c["b"], "hint": c["hint"]} for c in deck.cards]}, ensure_ascii=False, indent=1)


# ============================================================================================ answers and quizzes
def fold(text):
    """A text made comparable: lower case, no accents, no punctuation, single spaces."""
    t = unicodedata.normalize("NFKD", str(text).casefold())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def answers_of(back):
    """The accepted answers in a card's back: 'a / b' or 'a; b' are alternatives, and (text in brackets) may be left out."""
    out = []
    for part in re.split(r"\s*(?:/|;|\|)\s*", str(back)):
        p = part.strip()
        if not p:
            continue
        out.append(p)
        short = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", p).strip()
        if short and short != p:
            out.append(short)
    return out or [str(back).strip()]


def edit_distance(a, b, cap=3):
    """How many single-letter changes (a swap of two neighbours counts as one) turn a into b; more than cap just says cap + 1."""
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    rows = [list(range(len(b) + 1))]
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            v = min(rows[-1][j] + 1, cur[j - 1] + 1, rows[-1][j - 1] + (ca != cb))
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                v = min(v, rows[-2][j - 2] + 1)
            cur.append(v)
        rows.append(cur)
        if len(rows) > 2:
            rows.pop(0)
    return rows[-1][-1]


def check_answer(given, back):
    """'right', 'close' (one typing mistake in a longer answer) or 'wrong'."""
    g = fold(given)
    if not g:
        return "wrong"
    best = "wrong"
    for ans in answers_of(back):
        a = fold(ans)
        if not a:
            continue
        if g == a:
            return "right"
        if len(a) >= 5 and edit_distance(g, a, 1) <= 1:
            best = "close"
    return best


def make_quiz(cards, count=10, kind="mixed", direction="front", rng=None, pool=None):
    """Questions from a list of cards. kind: 'choice' (pick from four), 'type' (write it) or 'mixed'; direction: 'front' (see the front,
    give the back), 'back' or 'both'. The wrong choices come from `pool` (default: the cards themselves). Returns a list of dicts: {"id", "q", "a", "kind", "options"(for choice), "hint"}."""
    rng = rng or random.Random()
    chosen = list(cards)
    rng.shuffle(chosen)
    chosen = chosen[:max(0, count)]
    spare = list(pool) if pool is not None else list(cards)
    out = []
    for card in chosen:
        back_first = direction == "back" or (direction == "both" and rng.random() < 0.5)
        q, a = (card["b"], front_text(card)) if back_first else (front_text(card), card["b"])
        k = kind if kind in ("choice", "type") else rng.choice(("choice", "type"))
        item = {"id": card["id"], "q": q, "a": a, "kind": k, "hint": "" if back_first else card.get("hint", ""), "back_first": back_first}
        if k == "choice":
            others, seen = [], {fold(a)}
            order = list(spare)
            rng.shuffle(order)
            for o in order:
                text = o["f"] if back_first else o["b"]
                if o["id"] != card["id"] and fold(text) not in seen and fold(text):
                    seen.add(fold(text))
                    others.append(text)
                if len(others) == 3:
                    break
            if len(others) < 1:
                item["kind"] = "type"                           # nothing to choose between
            else:
                opts = others + [a]
                rng.shuffle(opts)
                item["options"] = opts
        out.append(item)
    return out


# ============================================================================================ numbers
def history(deck, days=14, now=None):
    """[(date text, reviews, right)] for the last `days` days, oldest first."""
    t = today(now)
    out = []
    for n in range(t - days + 1, t + 1):
        k = day_text(n)
        v = deck.log.get(k, {})
        out.append((k, v.get("reviews", 0), v.get("right", 0)))
    return out


def streak(decks, now=None):
    """How many days in a row (ending today, or yesterday if nothing was done yet today) there was at least one review in any deck."""
    t = today(now)
    days = set()
    for d in decks:
        for k, v in d.log.items():
            if v.get("reviews", 0) > 0:
                try:
                    days.add(date.fromisoformat(k).toordinal())
                except ValueError:
                    pass
    n, day = 0, t if t in days else t - 1
    while day in days:
        n += 1
        day -= 1
    return n


def forecast(deck, days=7, now=None):
    """How many reviews fall due on each of the next days (day 0 = today including overdue ones)."""
    t = today(now)
    out = [0] * days
    for c in deck.cards:
        if c["state"] == "review":
            i = max(0, int(c["due"]) - t)
            if i < days:
                out[i] += 1
    return out
