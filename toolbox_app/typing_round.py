"""Typing-speed rounds from your own decks (no windows in here): a card's question is shown, and you type its answer as fast as you
can until the time runs out. It uses the decks and the answer rules of the rest of E-learning (a back like "a / b (c)" accepts "a",
"b" and "b c").

Words per minute are counted the usual way: every five correct characters are one word.
"""
import random

from toolbox_app import elearning as el

SECONDS = (30, 60, 120, 180)
MAX_ANSWER = 60                          # characters: a longer back is a sentence, not a word to type


def targets(card, flip=False):
    """The texts that count as the answer of a card (lower case, the first is the main one)."""
    back = el.front_text(card) if flip else card["b"]
    out = []
    for a in el.answers_of(back):
        a = " ".join(a.split())
        if a and a.casefold() not in out and len(a) <= MAX_ANSWER:
            out.append(a.casefold())
    return out


def prompt_of(card, flip=False):
    return card["b"] if flip else el.front_text(card)


def typable(cards, flip=False):
    """The cards of a deck that make a good typing card: something to show and a short answer to type."""
    return [c for c in cards if targets(c, flip) and prompt_of(c, flip).strip()]


class Round:
    """One timed round. Call `start()`, then `type(text)` with everything in the entry box after each key press."""

    def __init__(self, cards, seconds=60, flip=False, rng=None):
        self.rng = rng or random.Random()
        self.flip = flip
        self.seconds = int(seconds)
        self.pool = typable(cards, flip)
        if not self.pool:
            raise ValueError("no cards to type")
        self.order = []
        self.card = None
        self.t0 = None
        self.t_end = None
        self.correct_chars = 0
        self.typed_chars = 0
        self.mistakes = 0
        self.done = 0
        self.skipped = 0
        self.slowest = None
        self.card_start = None
        self.times = []
        self.history = []                          # (prompt, answer, seconds) of the cards that were typed
        self.last_text = ""
        self.bad = False
        self.next_card()

    # ---- the cards
    def next_card(self):
        if not self.order:
            self.order = list(self.pool)
            self.rng.shuffle(self.order)
            if self.card is not None and len(self.order) > 1 and self.order[0] is self.card:
                self.order.append(self.order.pop(0))
        self.card = self.order.pop(0)
        self.last_text = ""
        self.bad = False
        self.card_start = None
        return self.card

    @property
    def prompt(self):
        return prompt_of(self.card, self.flip)

    @property
    def answers(self):
        return targets(self.card, self.flip)

    @property
    def main_answer(self):
        # shown with its real capitals
        shown = [" ".join(a.split()) for a in el.answers_of(el.front_text(self.card) if self.flip else self.card["b"])]
        return shown[0] if shown else ""

    # ---- the clock
    def start(self, now):
        self.t0 = now
        self.t_end = now + self.seconds
        self.card_start = now

    def remaining(self, now):
        return 0.0 if self.t0 is None else max(0.0, self.t_end - now)

    def finished(self, now):
        return self.t0 is not None and now >= self.t_end

    # ---- typing
    def type(self, text, now):
        """The entry box now holds `text`. Returns "done" (the card is typed: the next one is up), "mistake" (the last character is
        wrong), "ok" or "late" (the time is over)."""
        if self.t0 is None:
            if not text:
                return "ok"                            # clearing the box does not start the clock
            self.start(now)
        if self.finished(now):
            return "late"
        if self.card_start is None:
            self.card_start = now
        low = text.casefold()
        grew = len(text) > len(self.last_text)
        if grew:
            self.typed_chars += len(text) - len(self.last_text)
        self.last_text = text
        answers = self.answers
        if low in answers:
            self.correct_chars += len(low)
            self.done += 1
            self.times.append(now - self.card_start)
            self.history.append((self.prompt, self.main_answer, now - self.card_start))
            self.next_card()
            self.card_start = now
            return "done"
        on_track = any(a.startswith(low) for a in answers)
        if not on_track:
            if grew:
                self.mistakes += 1
            self.bad = True
            return "mistake" if grew else "ok"
        self.bad = False
        return "ok"

    def skip(self, now):
        if self.t0 is None:
            self.start(now)
        self.skipped += 1
        self.next_card()
        self.card_start = now

    # ---- the result
    def result(self, now):
        used = max(1.0, min(float(self.seconds), (now - self.t0) if self.t0 is not None else 0.0))
        wpm = (self.correct_chars / 5.0) / (used / 60.0)
        accuracy = 100.0 * self.correct_chars / self.typed_chars if self.typed_chars else 0.0
        return {"seconds": round(used, 1), "cards": self.done, "skipped": self.skipped, "wpm": round(wpm, 1),
                "accuracy": round(min(100.0, accuracy), 1), "mistakes": self.mistakes, "typed": self.typed_chars,
                "correct": self.correct_chars}


def record_best(best, deck_id, seconds, result):
    """Keep the best result of each deck and round length. `best` is a dict kept in the settings. Returns the list of records that
    were beaten ("wpm", "cards")."""
    if not isinstance(best, dict):
        return []
    entry = best.setdefault(str(deck_id), {}).setdefault(str(int(seconds)), {"wpm": 0, "cards": 0, "rounds": 0})
    entry["rounds"] = int(entry.get("rounds", 0)) + 1
    broke = []
    if result["cards"] >= 3 and result["wpm"] > float(entry.get("wpm", 0)):
        entry["wpm"] = result["wpm"]
        broke.append("wpm")
    if result["cards"] > int(entry.get("cards", 0)):
        entry["cards"] = result["cards"]
        broke.append("cards")
    return broke
