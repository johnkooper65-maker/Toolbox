"""Jeopardy: the boards, the game rules, saving, and export / import. No tkinter in here (the window is tools/jeopardy.py).

A game is a plain dict (so it is easy to save as JSON and to share):

    {"version": 1, "id": "...", "title": "Friday quiz", "theme": "Classic blue",
     "settings": {think_seconds, final_seconds, daily_doubles, multiplier, wrong_subtracts, sound, animations, speed},
     "teams": [{"name": "Team 1", "color": "#..."}],
     "rounds": [{"name": "Jeopardy!", "categories": [{"name": "Space", "clues": [{"value": 200, "question": "...", "answer": "...",
                                                                                  "dd": false, "image": "", "hint": ""}]}]}],
     "lifelines": [{"name": "Hint", "effect": "hint", "uses": 1, "amount": 0, "color": "#38bdf8"}],      (0 to 4; every team has `uses` of each)
     "final": {"enabled": true, "category": "...", "clue": "...", "answer": "...", "image": ""}}

`clean()` makes any loaded dict safe (limits, types, colours), so a file from someone else can never break the window.
Pictures live in a media folder next to the game and are stored by file name; an exported game is a .jeopardy file (a zip with
game.json and the pictures), so it moves to another PC in one piece. Plain .json files work too (without pictures).
"""
import copy
import io
import json
import math
import os
import random
import re
import shutil
import struct
import time
import uuid
import wave
import zipfile
from pathlib import Path

VERSION = 1
EXT = ".jeopardy"
MAX_CATS, MAX_ROWS, MAX_TEAMS, MAX_ROUNDS = 8, 10, 8, 3
MAX_TEXT, MAX_NAME, MAX_TITLE = 800, 60, 80
MAX_VALUE = 1_000_000
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")
MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_PACK_BYTES = 120 * 1024 * 1024
MAX_PACK_FILES = 300
MAX_JSON_BYTES = 6 * 1024 * 1024
IMAGE_MAX_SIDE = 1600

THEMES = {
    "Classic blue": {"bg": "#060ce9", "tile": "#0b1ba8", "tile_text": "#ffcc33", "cat": "#0a1470", "cat_text": "#ffffff",
                     "accent": "#ffcc33", "panel": "#0a1470", "panel_text": "#ffffff", "dd": "#ff7a00", "good": "#34d399", "bad": "#f87171",
                     "used": "#0a0f5c", "score": "#0a1470"},
    "Midnight": {"bg": "#0b0f1a", "tile": "#1e293b", "tile_text": "#38bdf8", "cat": "#0f172a", "cat_text": "#e2e8f0",
                 "accent": "#38bdf8", "panel": "#111827", "panel_text": "#f1f5f9", "dd": "#f472b6", "good": "#34d399", "bad": "#fb7185",
                 "used": "#0b1220", "score": "#111827"},
    "Sunset": {"bg": "#3b0a45", "tile": "#9d174d", "tile_text": "#fde68a", "cat": "#6b21a8", "cat_text": "#ffffff",
               "accent": "#fbbf24", "panel": "#581c87", "panel_text": "#ffffff", "dd": "#22d3ee", "good": "#86efac", "bad": "#fca5a5",
               "used": "#2e0a35", "score": "#581c87"},
    "Forest": {"bg": "#052e16", "tile": "#166534", "tile_text": "#fef08a", "cat": "#14532d", "cat_text": "#f0fdf4",
               "accent": "#facc15", "panel": "#14532d", "panel_text": "#f0fdf4", "dd": "#fb923c", "good": "#bbf7d0", "bad": "#fecaca",
               "used": "#03200f", "score": "#14532d"},
    "Candy": {"bg": "#fdf2f8", "tile": "#f472b6", "tile_text": "#ffffff", "cat": "#a855f7", "cat_text": "#ffffff",
              "accent": "#7c3aed", "panel": "#fbcfe8", "panel_text": "#4a044e", "dd": "#f59e0b", "good": "#16a34a", "bad": "#dc2626",
              "used": "#f5d0e6", "score": "#fbcfe8"},
    "Black and white": {"bg": "#000000", "tile": "#222222", "tile_text": "#ffffff", "cat": "#444444", "cat_text": "#ffffff",
                        "accent": "#ffffff", "panel": "#1a1a1a", "panel_text": "#ffffff", "dd": "#cccccc", "good": "#ffffff", "bad": "#999999",
                        "used": "#0d0d0d", "score": "#1a1a1a"},
}
TEAM_COLORS = ("#ef4444", "#3b82f6", "#22c55e", "#eab308", "#a855f7", "#f97316", "#06b6d4", "#ec4899")
DEFAULT_SETTINGS = {"think_seconds": 30, "final_seconds": 30, "daily_doubles": 1, "multiplier": 2.0, "wrong_subtracts": True,
                    "sound": True, "animations": True, "speed": 1.0, "typewriter": True}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
MAX_LIFELINES, MAX_HINT, MAX_LL_NAME = 4, 200, 24
# What a lifeline can do: key -> (what it is called by default, default colour, default amount, what the editor tells the host)
LIFELINE_EFFECTS = {
    "hint": ("Hint", "#38bdf8", 0, "Shows a hint: the one you wrote for the clue, or else the first letter and the length of the answer."),
    "time": ("More time", "#22c55e", 15, "Adds seconds to the timer of this clue."),
    "double": ("Double or nothing", "#f59e0b", 2.0, "The team's points on this clue are multiplied: more if it is right, more lost if it is wrong."),
    "safe": ("Safety net", "#a855f7", 0, "If the team is wrong, it loses nothing on this clue."),
    "pass": ("Pass", "#94a3b8", 0, "The team skips this clue without losing anything. The other teams go on."),
    "reroll": ("New clue", "#f472b6", 0, "The clue goes back on the board, not used up, and the team chooses again."),
}
LIFELINE_ORDER = tuple(LIFELINE_EFFECTS)


class GameError(Exception):
    """Something to tell the person in plain words."""


# ============================================================================================ building and cleaning
def _s(v, limit, default=""):
    if not isinstance(v, str):
        v = default if v is None else str(v)
    return v.replace("\x00", "").strip()[:limit]


def _int(v, low, high, default):
    try:
        return int(min(max(int(float(v)), low), high))
    except (TypeError, ValueError):
        return default


def _num(v, low, high, default):
    try:
        f = float(v)
        return default if math.isnan(f) else min(max(f, low), high)
    except (TypeError, ValueError):
        return default


def _img(v):
    """A picture is a plain file name inside the game's media folder, nothing else."""
    name = os.path.basename(_s(v, 120))
    return name if name and name == _s(v, 120) and name.lower().endswith(IMAGE_EXTS) and not name.startswith(".") else ""


def new_clue(value=200, question="", answer="", dd=False, image="", hint=""):
    return {"value": int(value), "question": question, "answer": answer, "dd": bool(dd), "image": image, "hint": hint}


def new_lifeline(effect="hint", name=None, uses=1, amount=None, color=None):
    """One lifeline of a game. `uses` is how often EACH team can use it; `amount` is the seconds (More time) or the factor (Double or nothing)."""
    effect = effect if effect in LIFELINE_EFFECTS else "hint"
    dname, dcol, damount, _ = LIFELINE_EFFECTS[effect]
    return clean_lifeline({"effect": effect, "name": name or dname, "uses": uses, "amount": damount if amount is None else amount, "color": color or dcol})


def clean_lifeline(ll):
    """Any dict -> a safe lifeline, or None when it is not one."""
    if not isinstance(ll, dict) or ll.get("effect") not in LIFELINE_EFFECTS:
        return None
    eff = ll["effect"]
    dname, dcol, damount, _ = LIFELINE_EFFECTS[eff]
    if eff == "time":
        amount = _int(ll.get("amount", damount), 5, 300, damount)
    elif eff == "double":
        amount = round(_num(ll.get("amount", damount), 1.5, 5.0, damount) * 2) / 2.0
    else:
        amount = damount
    col = ll.get("color") if isinstance(ll.get("color"), str) and HEX.match(ll.get("color")) else dcol
    return {"name": _s(ll.get("name"), MAX_LL_NAME) or dname, "effect": eff, "uses": _int(ll.get("uses", 1), 1, 5, 1), "amount": amount, "color": col.lower()}


def lifeline_detail(ll):
    """A short sentence for what a lifeline does with its numbers (tooltips, the editor)."""
    eff = ll["effect"]
    if eff == "time":
        return f"+{int(ll['amount'])} seconds on the timer"
    if eff == "double":
        return f"points on this clue x{ll['amount']:g}, right or wrong"
    return LIFELINE_EFFECTS[eff][3]


def auto_hint(answer):
    """The hint when the host wrote none: the first letter, the number of letters and of words in the answer."""
    a = re.sub(r"\([^)]*\)", " ", answer or "").strip()
    letters = sum(ch.isalnum() for ch in a)
    if not letters:
        return ""
    words = len(a.split())
    first = next(ch for ch in a if ch.isalnum()).upper()
    return f"Starts with {first}  -  {letters} letters" + (f" in {words} words" if words > 1 else "")


def new_round(name="Jeopardy!", cats=6, rows=5, base=200, step=None, cat_names=None):
    cats, rows = _int(cats, 1, MAX_CATS, 6), _int(rows, 1, MAX_ROWS, 5)
    step = base if step is None else step
    return {"name": name, "categories": [{"name": (cat_names[i] if cat_names and i < len(cat_names) else f"Category {i + 1}"),
                                          "clues": [new_clue(base + step * r) for r in range(rows)]} for i in range(cats)]}


def new_game(title="My Jeopardy game", cats=6, rows=5, teams=3, rounds=1):
    g = {"version": VERSION, "id": uuid.uuid4().hex[:12], "title": title, "theme": "Classic blue", "settings": dict(DEFAULT_SETTINGS),
         "teams": [{"name": f"Team {i + 1}", "color": TEAM_COLORS[i % len(TEAM_COLORS)]} for i in range(_int(teams, 1, MAX_TEAMS, 3))],
         "rounds": [], "lifelines": [], "final": {"enabled": False, "category": "", "clue": "", "answer": "", "image": ""}}
    for r in range(_int(rounds, 1, MAX_ROUNDS, 1)):
        g["rounds"].append(new_round("Jeopardy!" if r == 0 else ("Double Jeopardy!" if r == 1 else f"Round {r + 1}"), cats, rows, 200 * (r + 1)))
    return clean(g)


def example_game():
    """A small finished game, so there is something to play straight away."""
    g = new_game("Example: General knowledge", cats=5, rows=5, teams=3)
    data = {
        "Space": [("This planet is known as the Red Planet.", "Mars"), ("The force that keeps planets in orbit around the Sun.", "Gravity"),
                  ("Our galaxy is called this.", "The Milky Way"), ("In 1969 this mission first put people on the Moon.", "Apollo 11"),
                  ("This is the largest planet of our solar system.", "Jupiter")],
        "Food": [("This Italian dish is topped with tomato sauce and cheese.", "Pizza"), ("Sushi is traditionally wrapped in this seaweed.", "Nori"),
                 ("The main ingredient of guacamole.", "Avocado"), ("This spice makes curry yellow.", "Turmeric"),
                 ("This French pastry is shaped like a crescent.", "Croissant")],
        "Geography": [("The capital of Australia.", "Canberra"), ("The longest river in South America.", "The Amazon"),
                      ("This is the smallest country in the world.", "Vatican City"), ("Mount Kilimanjaro is in this country.", "Tanzania"),
                      ("The only continent without a desert-free coast... it's covered in ice.", "Antarctica")],
        "Games": [("This plumber has a brother called Luigi.", "Mario"), ("The block-building game with creepers.", "Minecraft"),
                  ("The yellow circle that eats dots in a maze.", "Pac-Man"), ("In chess this piece can only move diagonally.", "The bishop"),
                  ("This Nintendo hero wears green and plays an ocarina.", "Link")],
        "Science": [("H2O is the chemical formula for this.", "Water"), ("The powerhouse of the cell.", "The mitochondria"),
                    ("Sound can't travel through this.", "A vacuum"), ("The hardest natural substance.", "Diamond"),
                    ("The gas plants take in from the air.", "Carbon dioxide")]}
    rnd = g["rounds"][0]
    for cat, (name, items) in zip(rnd["categories"], data.items()):
        cat["name"] = name
        for clue, (q, a) in zip(cat["clues"], items):
            clue["question"], clue["answer"] = q, a
    rnd["categories"][2]["clues"][3]["dd"] = True
    rnd["categories"][0]["clues"][1]["hint"] = "Starts with a G and it keeps you on the ground too."
    g["lifelines"] = [new_lifeline("hint"), new_lifeline("time"), new_lifeline("double"), new_lifeline("safe")]
    g["final"] = {"enabled": True, "category": "Famous firsts", "clue": "This animal was the first to orbit the Earth, aboard Sputnik 2 in 1957.",
                  "answer": "Laika (the dog)", "image": ""}
    return clean(g)


def clean(game):
    """Any dict (a file from somebody else, an old save) -> a safe, complete game."""
    if not isinstance(game, dict):
        raise GameError("That isn't a Jeopardy game.")
    g = {"version": VERSION, "id": re.sub(r"[^a-zA-Z0-9]", "", _s(game.get("id"), 24)) or uuid.uuid4().hex[:12],
         "title": _s(game.get("title"), MAX_TITLE) or "My Jeopardy game"}
    g["theme"] = game.get("theme") if game.get("theme") in THEMES else "Classic blue"
    st = game.get("settings") if isinstance(game.get("settings"), dict) else {}
    d = DEFAULT_SETTINGS
    g["settings"] = {"think_seconds": _int(st.get("think_seconds", d["think_seconds"]), 0, 600, d["think_seconds"]),
                     "final_seconds": _int(st.get("final_seconds", d["final_seconds"]), 5, 600, d["final_seconds"]),
                     "daily_doubles": _int(st.get("daily_doubles", d["daily_doubles"]), 0, 5, d["daily_doubles"]),
                     "multiplier": _num(st.get("multiplier", d["multiplier"]), 0.5, 10.0, d["multiplier"]),
                     "wrong_subtracts": bool(st.get("wrong_subtracts", d["wrong_subtracts"])),
                     "sound": bool(st.get("sound", d["sound"])), "animations": bool(st.get("animations", d["animations"])),
                     "speed": _num(st.get("speed", d["speed"]), 0.25, 4.0, d["speed"]), "typewriter": bool(st.get("typewriter", d["typewriter"]))}
    teams = []
    for i, t in enumerate((game.get("teams") if isinstance(game.get("teams"), list) else [])[:MAX_TEAMS]):
        t = t if isinstance(t, dict) else {}
        col = t.get("color") if isinstance(t.get("color"), str) and HEX.match(t.get("color")) else TEAM_COLORS[i % len(TEAM_COLORS)]
        teams.append({"name": _s(t.get("name"), MAX_NAME) or f"Team {i + 1}", "color": col.lower()})
    g["teams"] = teams or [{"name": "Team 1", "color": TEAM_COLORS[0]}]
    rounds = []
    for ri, r in enumerate((game.get("rounds") if isinstance(game.get("rounds"), list) else [])[:MAX_ROUNDS]):
        r = r if isinstance(r, dict) else {}
        cats = []
        rows = max([len(c.get("clues", [])) for c in r.get("categories", []) if isinstance(c, dict) and isinstance(c.get("clues"), list)] or [0])
        rows = min(max(rows, 1), MAX_ROWS)
        for ci, c in enumerate((r.get("categories") if isinstance(r.get("categories"), list) else [])[:MAX_CATS]):
            c = c if isinstance(c, dict) else {}
            clues = []
            raw = c.get("clues") if isinstance(c.get("clues"), list) else []
            for k in range(rows):
                q = raw[k] if k < len(raw) and isinstance(raw[k], dict) else {}
                clues.append({"value": _int(q.get("value", 200 * (k + 1)), 0, MAX_VALUE, 200 * (k + 1)), "question": _s(q.get("question"), MAX_TEXT),
                              "answer": _s(q.get("answer"), MAX_TEXT), "dd": bool(q.get("dd", False)), "image": _img(q.get("image")),
                              "hint": _s(q.get("hint"), MAX_HINT)})
            cats.append({"name": _s(c.get("name"), MAX_NAME) or f"Category {ci + 1}", "clues": clues})
        if cats:
            rounds.append({"name": _s(r.get("name"), MAX_NAME) or f"Round {ri + 1}", "categories": cats})
    g["rounds"] = rounds or [new_round()]
    lls = []
    for ll in (game.get("lifelines") if isinstance(game.get("lifelines"), list) else []):
        ll = clean_lifeline(ll)
        if ll and len(lls) < MAX_LIFELINES:
            lls.append(ll)
    g["lifelines"] = lls
    f = game.get("final") if isinstance(game.get("final"), dict) else {}
    g["final"] = {"enabled": bool(f.get("enabled", False)), "category": _s(f.get("category"), MAX_NAME), "clue": _s(f.get("clue"), MAX_TEXT),
                  "answer": _s(f.get("answer"), MAX_TEXT), "image": _img(f.get("image"))}
    return g


def resize_board(rnd, cats, rows):
    """Change the size of a round, keeping what is already written. New cells get values that continue the pattern."""
    cats, rows = _int(cats, 1, MAX_CATS, 6), _int(rows, 1, MAX_ROWS, 5)
    old = rnd["categories"]
    base = old[0]["clues"][0]["value"] if old and old[0]["clues"] else 200
    step = (old[0]["clues"][1]["value"] - base) if old and len(old[0]["clues"]) > 1 else base
    step = step if step > 0 else max(base, 100)
    for i in range(cats):
        if i >= len(old):
            old.append({"name": f"Category {i + 1}", "clues": []})
    del old[cats:]
    for c in old:
        while len(c["clues"]) < rows:
            c["clues"].append(new_clue(base + step * len(c["clues"])))
        del c["clues"][rows:]
    return rnd


def fill_values(rnd, base, step):
    for c in rnd["categories"]:
        for k, clue in enumerate(c["clues"]):
            clue["value"] = int(max(0, min(MAX_VALUE, base + step * k)))


def add_round(game, copy_from_first=False):
    if len(game["rounds"]) >= MAX_ROUNDS:
        raise GameError(f"A game can have at most {MAX_ROUNDS} rounds.")
    n = len(game["rounds"])
    first = game["rounds"][0]
    r = new_round("Double Jeopardy!" if n == 1 else f"Round {n + 1}", len(first["categories"]), len(first["categories"][0]["clues"]),
                  int(200 * game["settings"]["multiplier"] ** n))
    if copy_from_first:
        r = copy.deepcopy(first)
        r["name"] = "Double Jeopardy!" if n == 1 else f"Round {n + 1}"
        for c in r["categories"]:
            for clue in c["clues"]:
                clue["value"] = int(clue["value"] * game["settings"]["multiplier"] ** n)
    game["rounds"].append(r)
    return len(game["rounds"]) - 1


def set_team_count(game, n):
    n = _int(n, 1, MAX_TEAMS, 3)
    while len(game["teams"]) < n:
        i = len(game["teams"])
        game["teams"].append({"name": f"Team {i + 1}", "color": TEAM_COLORS[i % len(TEAM_COLORS)]})
    del game["teams"][n:]


def count_clues(game):
    return sum(len(c["clues"]) for r in game["rounds"] for c in r["categories"])


def count_filled(game):
    return sum(1 for r in game["rounds"] for c in r["categories"] for q in c["clues"] if q["question"].strip())


def problems(game):
    """What is still missing before the game can be played properly (a list of plain sentences; empty = ready)."""
    out = []
    empty = count_clues(game) - count_filled(game)
    if empty:
        out.append(f"{empty} clue{'s have' if empty != 1 else ' has'} no question yet (they show up empty and can be skipped).")
    noans = sum(1 for r in game["rounds"] for c in r["categories"] for q in c["clues"] if q["question"].strip() and not q["answer"].strip())
    if noans:
        out.append(f"{noans} clue{'s have' if noans != 1 else ' has'} a question but no answer.")
    f = game["final"]
    if f["enabled"] and not (f["clue"].strip() and f["answer"].strip()):
        out.append("The final round is on but its clue or answer is empty.")
    return out


# ============================================================================================ a game being played
class Session:
    """The state of one game: scores, which clues are used, daily doubles, the current clue. All the rules, no drawing."""

    def __init__(self, game, rng=None):
        self.game = clean(game)
        self.rng = rng or random.Random()
        self.round_i = 0
        self.scores = [0] * len(self.game["teams"])
        self.used = set()                    # (round, cat, row)
        self.picker = 0                      # the team that chooses the next clue
        self.cur = None                      # (cat, row) of the clue being played
        self.wager = 0
        self.dd_cells = {}
        self.final_wagers = [0] * len(self.scores)
        self.final_result = [None] * len(self.scores)
        self.history = []                    # (team, delta) so a slip can be undone
        self.left = [[ll["uses"] for ll in self.game["lifelines"]] for _ in self.scores]       # lifelines each team still has
        self.fx = self._new_fx()
        for r in range(len(self.game["rounds"])):
            self.dd_cells[r] = self._place_dd(r)

    @staticmethod
    def _new_fx():
        """What the lifelines did to the clue that is open now."""
        return {"extra": 0, "boost": {}, "safe": set(), "passed": set(), "answered": set(), "used": set(), "reroll": False, "log": []}

    # ---- the board
    @property
    def board(self):
        return self.game["rounds"][self.round_i]

    def _place_dd(self, r):
        rnd = self.game["rounds"][r]
        cells = [(c, k) for c, cat in enumerate(rnd["categories"]) for k, q in enumerate(cat["clues"]) if q["question"].strip()]
        manual = {(c, k) for c, k in cells if rnd["categories"][c]["clues"][k]["dd"]}
        want = self.game["settings"]["daily_doubles"]
        pool = [x for x in cells if x not in manual and x[1] > 0]               # random ones are never on the cheapest row
        self.rng.shuffle(pool)
        while len(manual) < want and pool:
            manual.add(pool.pop())
        return manual

    def clue(self, c, k):
        return self.board["categories"][c]["clues"][k]

    def is_used(self, c, k):
        return (self.round_i, c, k) in self.used

    def playable(self, c, k):
        return not self.is_used(c, k) and bool(self.clue(c, k)["question"].strip())

    def is_dd(self, c, k):
        return (c, k) in self.dd_cells.get(self.round_i, ())

    def remaining(self):
        return sum(1 for c in range(len(self.board["categories"])) for k in range(len(self.board["categories"][c]["clues"])) if self.playable(c, k))

    def round_done(self):
        return self.remaining() == 0

    def max_value(self):
        return max((q["value"] for cat in self.board["categories"] for q in cat["clues"]), default=0)

    # ---- playing a clue
    def open(self, c, k):
        if self.cur is not None or not self.playable(c, k):
            return False
        self.cur = (c, k)
        self.wager = 0
        self.fx = self._new_fx()
        return True

    def stake(self):
        """What the current clue is worth: the wager on a daily double, the value otherwise."""
        if self.cur is None:
            return 0
        return self.wager if self.is_dd(*self.cur) else self.clue(*self.cur)["value"]

    def stake_for(self, team):
        """What the open clue is worth to ONE team (Double or nothing changes it for the team that used it)."""
        return int(round(self.stake() * self.fx["boost"].get(team, 1)))

    def wager_limit(self, team=None):
        t = self.picker if team is None else team
        return max(self.scores[t], self.max_value(), 0)

    def set_wager(self, amount):
        self.wager = _int(amount, 5, max(self.wager_limit(), 5), 5)
        return self.wager

    def mark(self, team, correct):
        """A team answered. Right: it gets the points and picks next. Wrong: it may lose them (setting)."""
        if self.cur is None or not (0 <= team < len(self.scores)) or team in self.fx["passed"]:
            return 0
        s = self.stake_for(team)
        loses = self.game["settings"]["wrong_subtracts"] and team not in self.fx["safe"]
        delta = s if correct else (-s if loses else 0)
        self.fx["answered"].add(team)
        self.scores[team] += delta
        self.history.append((team, delta))
        if correct:
            self.picker = team
        return delta

    def close(self):
        """The clue is over (answered or skipped): it is used up."""
        if self.cur is None:
            return False
        self.used.add((self.round_i, *self.cur))
        self.cur = None
        self.wager = 0
        self.fx = self._new_fx()
        return True

    # ---- lifelines
    @property
    def lifelines(self):
        return self.game["lifelines"]

    def extra_time(self):
        return self.fx["extra"]

    def hint_text(self):
        """The hint of the open clue: the one the host wrote, or one made from the answer ('' when there is nothing to say)."""
        if self.cur is None:
            return ""
        q = self.clue(*self.cur)
        return q["hint"].strip() or auto_hint(q["answer"])

    def why_not(self, team, i):
        """'' when the team can use lifeline i right now, else the reason in a plain sentence."""
        if not (0 <= i < len(self.lifelines)) or not (0 <= team < len(self.scores)):
            return "There is no such lifeline."
        ll = self.lifelines[i]
        if self.cur is None:
            return "Lifelines are used while a clue is open."
        dd = self.is_dd(*self.cur)
        if dd and team != self.picker:
            return "Only the team that found the daily double plays it."
        if self.left[team][i] <= 0:
            return "No use left."
        if (team, i) in self.fx["used"]:
            return "Already used on this clue."
        if team in self.fx["passed"]:
            return "This team passed."
        if team in self.fx["answered"]:
            return "This team has answered already."
        eff = ll["effect"]
        if eff == "double" and dd:
            return "A daily double is a bet already."
        if eff == "reroll" and dd:
            return "A daily double cannot be swapped."
        if eff == "pass" and len(self.scores) < 2:
            return "There is nobody to pass to."
        if eff == "hint" and not self.hint_text():
            return "This clue has no hint and no answer to make one from."
        if eff == "reroll" and self.fx["reroll"]:
            return "Already swapped."
        return ""

    def can_use(self, team, i):
        return not self.why_not(team, i)

    def teams_for(self, i):
        return [t for t in range(len(self.scores)) if self.can_use(t, i)]

    def use_lifeline(self, team, i):
        """Use it. Returns {"ok": True, "effect", "text", ...} or {"ok": False, "why"}."""
        why = self.why_not(team, i)
        if why:
            return {"ok": False, "why": why}
        ll = self.lifelines[i]
        eff = ll["effect"]
        name = self.game["teams"][team]["name"]
        if eff == "hint":
            text = "Hint: " + self.hint_text()
        elif eff == "time":
            self.fx["extra"] += int(ll["amount"])
            text = f"+{int(ll['amount'])} seconds"
        elif eff == "double":
            self.fx["boost"][team] = ll["amount"]
            text = f"{name} plays for x{ll['amount']:g}"
        elif eff == "safe":
            self.fx["safe"].add(team)
            text = f"{name} cannot lose points here"
        elif eff == "pass":
            self.fx["passed"].add(team)
            text = f"{name} passes"
        else:
            self.fx["reroll"] = True
            text = "The clue goes back on the board"
        self.left[team][i] -= 1
        self.fx["used"].add((team, i))
        self.fx["log"].append({"team": team, "i": i, "effect": eff, "name": ll["name"], "text": text})
        return {"ok": True, "effect": eff, "text": text, "team": team, "i": i}

    def release(self):
        """The clue goes back on the board without being used up (the New clue lifeline), and nothing of it stays."""
        if self.cur is None:
            return False
        self.cur = None
        self.wager = 0
        self.fx = self._new_fx()
        return True

    def undo_last(self):
        if not self.history:
            return False
        team, delta = self.history.pop()
        self.scores[team] -= delta
        return True

    def adjust(self, team, delta):
        if 0 <= team < len(self.scores):
            self.scores[team] += int(delta)
            return True
        return False

    # ---- rounds and the end
    def has_next_round(self):
        return self.round_i + 1 < len(self.game["rounds"])

    def next_round(self):
        if not self.has_next_round() or self.cur is not None:
            return False
        self.round_i += 1
        if self.scores:                                   # the team in last place picks first in the next round
            self.picker = min(range(len(self.scores)), key=lambda i: self.scores[i])
        return True

    def final_ready(self):
        f = self.game["final"]
        return bool(f["enabled"] and f["clue"].strip())

    def final_wager(self, team, amount):
        if 0 <= team < len(self.scores):
            self.final_wagers[team] = _int(amount, 0, max(self.scores[team], 0), 0)

    def final_mark(self, team, correct):
        if not (0 <= team < len(self.scores)) or self.final_result[team] is not None:
            return 0
        w = self.final_wagers[team]
        delta = w if correct else -w
        self.scores[team] += delta
        self.final_result[team] = bool(correct)
        return delta

    def ranking(self):
        return sorted(range(len(self.scores)), key=lambda i: -self.scores[i])

    def winners(self):
        top = max(self.scores) if self.scores else 0
        return [i for i, s in enumerate(self.scores) if s == top]


# ============================================================================================ time and easing (for the animations)
def clamp01(x):
    return 0.0 if x < 0 else (1.0 if x > 1 else x)


def ease_out_cubic(t):
    t = clamp01(t)
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    t = clamp01(t)
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_out_back(t, s=1.4):
    t = clamp01(t)
    return 1 + (s + 1) * (t - 1) ** 3 + s * (t - 1) ** 2


def lerp(a, b, t):
    return a + (b - a) * t


def mix_colour(c1, c2, t):
    t = clamp01(t)
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(round(lerp(x, y, t))) for x, y in zip(a, b))


def text_at(text, progress):
    """The first part of a text for a typewriter effect (cut at a space when it can be)."""
    n = int(len(text) * clamp01(progress))
    if n >= len(text):
        return text
    return text[:n]


# ============================================================================================ little sounds
def tone_wav(kind):
    """A short sound as wav bytes: select, reveal, correct, wrong, daily, tick, end."""
    seqs = {"select": [(520, .06), (780, .08)], "reveal": [(392, .07), (523, .07), (659, .12)], "correct": [(523, .09), (659, .09), (784, .18)],
            "wrong": [(220, .14), (165, .26)], "daily": [(330, .1), (392, .1), (494, .1), (660, .1), (880, .3)], "tick": [(900, .03)],
            "end": [(523, .15), (392, .15), (330, .15), (262, .4)]}
    notes = seqs.get(kind, seqs["select"])
    rate = 22050
    out = []
    for f, d in notes:
        n = int(rate * d)
        t = [i / rate for i in range(n)]
        for i, x in enumerate(t):
            env = min(1.0, i / 120.0) * min(1.0, (n - i) / 400.0)
            out.append(int(9000 * env * math.sin(2 * math.pi * f * x)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<%dh" % len(out), *out))
    return buf.getvalue()


_TONES = {}


def play_tone(kind, enabled=True):
    """Play a little sound without waiting (Windows only; elsewhere nothing happens)."""
    if not enabled:
        return False
    try:
        import winsound
    except ImportError:
        return False
    try:
        data = _TONES.get(kind) or _TONES.setdefault(kind, tone_wav(kind))
        winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_ASYNC)
        return True
    except Exception:  # noqa: BLE001
        return False


# ============================================================================================ the library (saved games)
def default_root():
    from toolbox_app import core
    return core.DATA_DIR / "jeopardy"


class Library:
    def __init__(self, root=None):
        self.root = Path(root) if root else default_root()
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, gid):
        return self.root / f"{re.sub(r'[^a-zA-Z0-9]', '', gid)}.json"

    def media_dir(self, gid):
        return self.root / "media" / re.sub(r"[^a-zA-Z0-9]", "", gid)

    def save(self, game):
        g = clean(game)
        tmp = self.path(g["id"]).with_suffix(".tmp")
        tmp.write_text(json.dumps(g, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path(g["id"]))
        self.prune_media(g)
        return g

    def load(self, gid):
        try:
            return clean(json.loads(self.path(gid).read_text(encoding="utf-8")))
        except (OSError, ValueError, GameError):
            raise GameError("That game can't be opened (the file is gone or damaged).") from None

    def list(self):
        out = []
        for p in sorted(self.root.glob("*.json")):
            try:
                g = clean(json.loads(p.read_text(encoding="utf-8")))
            except (OSError, ValueError, GameError):
                continue
            out.append({"id": g["id"], "title": g["title"], "mtime": p.stat().st_mtime, "cats": len(g["rounds"][0]["categories"]),
                        "rounds": len(g["rounds"]), "clues": count_clues(g), "filled": count_filled(g), "teams": len(g["teams"])})
        out.sort(key=lambda x: -x["mtime"])
        return out

    def delete(self, gid):
        try:
            self.path(gid).unlink()
        except OSError:
            return False
        shutil.rmtree(self.media_dir(gid), ignore_errors=True)
        return True

    def duplicate(self, gid):
        g = self.load(gid)
        new = copy.deepcopy(g)
        new["id"] = uuid.uuid4().hex[:12]
        new["title"] = (g["title"] + " (copy)")[:MAX_TITLE]
        if self.media_dir(gid).is_dir():
            shutil.copytree(self.media_dir(gid), self.media_dir(new["id"]))
        return self.save(new)

    def add_image(self, gid, src):
        """Copy a picture into the game's media folder (shrunk to a sensible size). Returns the stored file name."""
        from PIL import Image
        src = str(src)
        if not os.path.isfile(src) or not src.lower().endswith(IMAGE_EXTS):
            raise GameError("Pick a picture (png, jpg, gif, webp or bmp).")
        try:
            with Image.open(src) as im:
                im.load()
                im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
                if max(im.size) > IMAGE_MAX_SIDE:
                    im.thumbnail((IMAGE_MAX_SIDE, IMAGE_MAX_SIDE))
                folder = self.media_dir(gid)
                folder.mkdir(parents=True, exist_ok=True)
                png = im.mode == "RGBA"
                name = f"{uuid.uuid4().hex[:10]}{'.png' if png else '.jpg'}"
                im.save(folder / name, "PNG" if png else "JPEG", **({} if png else {"quality": 90}))
        except (OSError, ValueError) as e:
            raise GameError(f"That picture can't be opened ({e}).") from None
        return name

    def image_path(self, gid, name):
        name = _img(name)
        p = self.media_dir(gid) / name if name else None
        return str(p) if p is not None and p.is_file() else ""

    def used_images(self, game):
        names = {q["image"] for r in game["rounds"] for c in r["categories"] for q in c["clues"] if q["image"]}
        if game["final"]["image"]:
            names.add(game["final"]["image"])
        return names

    def prune_media(self, game):
        """Pictures no clue uses any more are removed from the media folder."""
        folder = self.media_dir(game["id"])
        if not folder.is_dir():
            return
        keep = self.used_images(game)
        for p in folder.iterdir():
            if p.is_file() and p.name not in keep:
                try:
                    p.unlink()
                except OSError:
                    pass

    # ---- export / import
    def export(self, game, path):
        """A .jeopardy file (zip: game.json + pictures) or a plain .json (no pictures)."""
        g = clean(game)
        path = str(path)
        if path.lower().endswith(".json"):
            Path(path).write_text(json.dumps(g, indent=1, ensure_ascii=False), encoding="utf-8")
            return path
        tmp = path + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("game.json", json.dumps(g, indent=1, ensure_ascii=False))
            for name in sorted(self.used_images(g)):
                p = self.image_path(g["id"], name)
                if p:
                    z.write(p, "media/" + name)
        os.replace(tmp, path)
        return path

    def import_file(self, path):
        """Open a .jeopardy or .json file as a NEW game (so nothing is ever overwritten). Returns the saved game."""
        path = str(path)
        if not os.path.isfile(path):
            raise GameError("That file isn't there any more.")
        media = {}
        if zipfile.is_zipfile(path):
            try:
                with zipfile.ZipFile(path) as z:
                    infos = z.infolist()
                    if len(infos) > MAX_PACK_FILES or sum(i.file_size for i in infos) > MAX_PACK_BYTES:
                        raise GameError("That file is too big to be a game.")
                    names = {i.filename: i for i in infos}
                    if "game.json" not in names or names["game.json"].file_size > MAX_JSON_BYTES:
                        raise GameError("That isn't a Jeopardy game file.")
                    data = json.loads(z.read("game.json").decode("utf-8"))
                    for fn, info in names.items():
                        base = os.path.basename(fn)
                        if fn.startswith("media/") and fn == "media/" + base and _img(base) and info.file_size <= MAX_IMAGE_BYTES:
                            media[base] = z.read(fn)
            except (zipfile.BadZipFile, ValueError, UnicodeDecodeError, KeyError):
                raise GameError("That isn't a Jeopardy game file.") from None
        else:
            try:
                if os.path.getsize(path) > MAX_JSON_BYTES:
                    raise GameError("That file is too big to be a game.")
                data = json.loads(Path(path).read_text(encoding="utf-8"))
            except (OSError, ValueError, UnicodeDecodeError):
                raise GameError("That isn't a Jeopardy game file.") from None
        game = clean(data)
        game["id"] = uuid.uuid4().hex[:12]
        folder = self.media_dir(game["id"])
        missing = False
        for name in sorted(self.used_images(game)):
            blob = media.get(name)
            if blob is None or not self._valid_image(blob):
                missing = True
                self._drop_image(game, name)
                continue
            folder.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(blob)
        saved = self.save(game)
        saved["_missing_pictures"] = missing
        return saved

    @staticmethod
    def _valid_image(blob):
        from PIL import Image
        try:
            with Image.open(io.BytesIO(blob)) as im:
                im.verify()
            return True
        except Exception:  # noqa: BLE001
            return False

    @staticmethod
    def _drop_image(game, name):
        for r in game["rounds"]:
            for c in r["categories"]:
                for q in c["clues"]:
                    if q["image"] == name:
                        q["image"] = ""
        if game["final"]["image"] == name:
            game["final"]["image"] = ""
