"""The rules of the little games in the Silly window (Minesweeper, Pong, the typing test), with no window in them so they can be
tested on their own. The windows themselves are in tools/silly_games.py."""
import math
import random

# ================================================================ Minesweeper
MIN_W, MAX_W, MIN_H, MAX_H = 5, 50, 5, 40
PRESETS = {"Beginner": (9, 9, 10), "Intermediate": (16, 16, 40), "Expert": (30, 16, 99)}
HIDDEN, OPEN, FLAG = 0, 1, 2


def clamp_config(w, h, mines):
    """A playable (width, height, mines): the size within limits, and room left for a safe first click and its neighbours."""
    w = max(MIN_W, min(MAX_W, int(w)))
    h = max(MIN_H, min(MAX_H, int(h)))
    return w, h, max(1, min(int(mines), w * h - 9))


class Board:
    """x runs 0..w-1 left to right, y runs 0..h-1 top to bottom. The mines are laid out at the first click, so it is never one."""

    def __init__(self, w, h, mines, rng=None):
        self.w, self.h, self.mines = clamp_config(w, h, mines)
        self.rng = rng or random.Random()
        self.mine = [False] * (self.w * self.h)
        self.count = [0] * (self.w * self.h)
        self.state = [HIDDEN] * (self.w * self.h)
        self.placed = False
        self.lost = False
        self.won = False
        self.boom = None                  # the mine that was stepped on
        self.opened = 0

    def idx(self, x, y):
        return y * self.w + x

    def inside(self, x, y):
        return 0 <= x < self.w and 0 <= y < self.h

    def around(self, x, y):
        return [(x + dx, y + dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                if (dx or dy) and 0 <= x + dx < self.w and 0 <= y + dy < self.h]

    @property
    def over(self):
        return self.lost or self.won

    @property
    def flags(self):
        return self.state.count(FLAG)

    @property
    def left(self):
        """The mine counter: mines minus flags (it goes negative if too many flags are down)."""
        return self.mines - self.flags

    def _place(self, x0, y0):
        safe = {(x0, y0), *self.around(x0, y0)}
        cells = [(x, y) for y in range(self.h) for x in range(self.w) if (x, y) not in safe]
        if len(cells) < self.mines:                                   # can't happen with clamp_config, but be safe
            cells = [(x, y) for y in range(self.h) for x in range(self.w) if (x, y) != (x0, y0)]
        for x, y in self.rng.sample(cells, self.mines):
            self.mine[self.idx(x, y)] = True
        for y in range(self.h):
            for x in range(self.w):
                self.count[self.idx(x, y)] = sum(self.mine[self.idx(a, b)] for a, b in self.around(x, y))
        self.placed = True

    def reveal(self, x, y):
        """Open a cell. Returns the cells that changed (an empty list when nothing happened)."""
        if self.over or not self.inside(x, y) or self.state[self.idx(x, y)] != HIDDEN:
            return []
        if not self.placed:
            self._place(x, y)
        changed = []
        stack = [(x, y)]
        while stack:
            a, b = stack.pop()
            i = self.idx(a, b)
            if self.state[i] != HIDDEN:
                continue
            self.state[i] = OPEN
            changed.append((a, b))
            if self.mine[i]:
                self.lost, self.boom = True, (a, b)
                break
            self.opened += 1
            if self.count[i] == 0:
                stack.extend(self.around(a, b))
        if self.lost:
            for yy in range(self.h):                                   # show where the rest were (flags stay, so wrong ones show)
                for xx in range(self.w):
                    i = self.idx(xx, yy)
                    if self.mine[i] and self.state[i] == HIDDEN:
                        self.state[i] = OPEN
                        changed.append((xx, yy))
        elif self.opened == self.w * self.h - self.mines:
            self.won = True
            for yy in range(self.h):
                for xx in range(self.w):
                    i = self.idx(xx, yy)
                    if self.mine[i] and self.state[i] != FLAG:
                        self.state[i] = FLAG
                        changed.append((xx, yy))
        return changed

    def state_data(self):
        """Everything needed to carry on this game later: the size, where the mines are and what is opened / flagged."""
        return {"w": self.w, "h": self.h, "mines": self.mines, "placed": self.placed,
                "mine": [i for i, m in enumerate(self.mine) if m], "cells": "".join(str(v) for v in self.state)}

    @classmethod
    def from_state(cls, data, rng=None):
        """A board picked up where state_data() left off, or None when the saved data does not fit (or the game was over)."""
        try:
            w, h, n = int(data["w"]), int(data["h"]), int(data["mines"])
            if clamp_config(w, h, n) != (w, h, n):
                return None
            b = cls(w, h, n, rng)
            size = w * h
            cells = str(data["cells"])
            mines = sorted({int(i) for i in data["mine"]})
            if len(cells) != size or any(ch not in "012" for ch in cells) or not data.get("placed") or len(mines) != n \
                    or any(not 0 <= i < size for i in mines):
                return None
            for i in mines:
                b.mine[i] = True
            for y in range(h):
                for x in range(w):
                    b.count[b.idx(x, y)] = sum(b.mine[b.idx(a, c)] for a, c in b.around(x, y))
            b.state = [int(ch) for ch in cells]
            if any(b.state[i] == OPEN for i in mines):           # a game that was lost is not a game to carry on
                return None
            b.placed = True
            b.opened = sum(1 for i in range(size) if b.state[i] == OPEN)
            if b.opened == size - n:                              # nothing left to open: it was won
                return None
            return b
        except (KeyError, TypeError, ValueError):
            return None

    def toggle_flag(self, x, y):
        if self.over or not self.inside(x, y):
            return False
        i = self.idx(x, y)
        if self.state[i] == OPEN:
            return False
        self.state[i] = FLAG if self.state[i] == HIDDEN else HIDDEN
        return True

    def chord(self, x, y):
        """On an opened number whose flags add up, open every cell around it that has no flag. Returns the cells that changed."""
        if self.over or not self.inside(x, y):
            return []
        i = self.idx(x, y)
        if self.state[i] != OPEN or self.count[i] == 0 or self.mine[i]:
            return []
        near = self.around(x, y)
        if sum(self.state[self.idx(a, b)] == FLAG for a, b in near) != self.count[i]:
            return []
        changed = []
        for a, b in near:
            if not self.over:
                changed += self.reveal(a, b)
        return changed


# ================================================================ typing test
WORDS = """the be to of and a in that have it for not on with he as you do at this but his by from they we say her she or an will my one
all would there their what so up out if about who get which go me when make can like time no just him know take people into year your
good some could them see other than then now look only come its over think also back after use two how our work first well way even
new want because any these give day most us great between need large often hand high place hold turn small number off always move
live found study still learn should world below point build near self earth father head stand own page should country found answer
school grow study still learn plant cover food sun four thought let keep eye never last door between city tree cross since hard
start might story saw far sea draw left late run press close night real life few stop open seem together next white children begin
got walk example ease paper often group always music those both mark book letter until mile river car feet care second enough plain
girl usual young ready above ever red list though feel talk bird soon body dog family direct pose leave song measure state product
black short numeral class wind question happen complete ship area half rock order fire south problem piece told knew pass farm top
whole king size heard best hour better true during hundred five remember step early hold west ground interest reach fast verb sing
listen six table travel less morning ten simple several vowel toward war lay against pattern slow center love person money serve
appear road map rain rule govern pull cold notice voice unit power town fine certain fly fall lead cry dark machine note wait plan
figure star box noun field rest correct able pound done beauty drive stood contain front teach week final gave green quick develop
ocean warm free minute strong special mind behind clear tail produce fact street inch multiply nothing course stay wheel full force
blue object decide surface deep moon island foot system busy test record boat common gold possible plane stead dry wonder laugh
thousand ago ran check game shape equate hot miss brought heat snow tire bring yes distant fill east paint language among""".split()
WORDS = list(dict.fromkeys(WORDS))
DURATIONS = (15, 30, 60, 120)


def make_words(n, rng=None):
    rng = rng or random.Random()
    out, last = [], None
    while len(out) < n:
        w = rng.choice(WORDS)
        if w != last:
            out.append(w)
            last = w
    return out


class TypingTest:
    """Words to type one after another. A word counts when it is typed exactly and followed by a space."""

    def __init__(self, seconds=60, rng=None, count=400):
        self.seconds = seconds
        self.words = make_words(count, rng)
        self.pos = 0
        self.right, self.wrong = [], []
        self.keys = 0

    @property
    def current(self):
        return self.words[self.pos] if self.pos < len(self.words) else ""

    def submit(self, typed):
        """The word was finished with a space. Returns True when it was right."""
        typed = typed.strip()
        if not typed:
            return None
        ok = typed == self.current
        (self.right if ok else self.wrong).append(self.current)
        self.pos += 1
        return ok

    def stats(self, elapsed=None):
        """wpm counts every correctly typed word with its space as characters / 5 (like 10fastfingers); accuracy is words."""
        secs = max(1e-9, min(self.seconds, elapsed if elapsed is not None else self.seconds))
        chars = sum(len(w) + 1 for w in self.right)
        total = len(self.right) + len(self.wrong)
        return {"wpm": int(round(chars / 5.0 / (secs / 60.0))), "right": len(self.right), "wrong": len(self.wrong),
                "accuracy": int(round(100.0 * len(self.right) / total)) if total else 0, "chars": chars}


# ================================================================ Pong
WIN_SCORE = 7
LEVELS = {"Easy": (0.55, 0.35), "Medium": (0.8, 0.15), "Hard": (1.0, 0.04)}      # (how fast it moves, how far off it aims) per level


class Pong:
    """A court W x H. The left paddle is player 1; the right is player 2 or the computer (`ai`). All speeds are pixels a second."""
    W, H = 640.0, 400.0
    PADDLE_H, PADDLE_W, MARGIN, BALL = 72.0, 10.0, 18.0, 9.0
    PADDLE_SPEED = 360.0
    START, FASTEST, SPEEDUP = 280.0, 720.0, 1.06
    MAX_ANGLE = math.radians(58)

    def __init__(self, rng=None, ai="Medium", win_score=WIN_SCORE):
        self.rng = rng or random.Random()
        self.ai = ai if ai in LEVELS else None
        self.win_score = win_score
        self.score = [0, 0]
        self.left = self.right = (self.H - self.PADDLE_H) / 2
        self.winner = None
        self.hits = 0
        self.aim_error = 0.0
        self.events = []                                 # what just happened, for the sounds: "wall", "paddle", "point" (the game window empties it)
        self.big_paddle = False                          # the cheat button of the arcade: a taller paddle for the player on the left
        self.serve(self.rng.choice((-1, 1)))

    def serve(self, direction):
        self.x, self.y = self.W / 2, self.H / 2
        angle = self.rng.uniform(-0.5, 0.5)
        self.speed = self.START
        self.vx, self.vy = direction * self.speed * math.cos(angle), self.speed * math.sin(angle)
        self.hits = 0
        self.aim_error = self.rng.uniform(-1, 1)
        self.wait = 0.8                                  # a short pause before the ball moves

    def lh(self):
        """The height of the left paddle (taller with the arcade's cheat button)."""
        return self.PADDLE_H * (1.9 if self.big_paddle else 1.0)

    def _paddle_move(self, y, direction, dt, factor=1.0, h=None):
        return max(0.0, min(self.H - (h or self.PADDLE_H), y + direction * self.PADDLE_SPEED * factor * dt))

    def ai_direction(self):
        """-1 / 0 / +1 for the computer's paddle: it follows the ball when it comes its way and drifts home otherwise."""
        speed, error = LEVELS[self.ai]
        target = self.H / 2
        if self.vx > 0:
            target = self.y + self.aim_error * error * self.PADDLE_H * 2
        mid = self.right + self.PADDLE_H / 2
        if abs(target - mid) < 6:
            return 0, speed
        return (1 if target > mid else -1), speed

    def step(self, dt, up1=0, up2=0):
        """Advance by dt seconds. up1 / up2: -1 up, 0 still, +1 down (up2 is ignored when the computer plays). Returns "left" or
        "right" when that side just scored, else None. A long step is cut into small ones so a fast ball can't skip a paddle."""
        if self.winner:
            return None
        dt = min(dt, 0.1)
        parts = max(1, int(math.ceil(dt / 0.01)))
        for _ in range(parts):
            scored = self._advance(dt / parts, up1, up2)
            if scored or self.winner:
                return scored
        return None

    def _advance(self, dt, up1, up2):
        speed2 = 1.0
        if self.ai:
            up2, speed2 = self.ai_direction()
        self.left = self._paddle_move(self.left, up1, dt, 1.0, self.lh())
        self.right = self._paddle_move(self.right, up2, dt, speed2)
        if self.wait > 0:
            self.wait -= dt
            return None
        self.x += self.vx * dt
        self.y += self.vy * dt
        r = self.BALL
        if self.y < r:
            self.y, self.vy = r, abs(self.vy)
            self.events.append("wall")
        elif self.y > self.H - r:
            self.y, self.vy = self.H - r, -abs(self.vy)
            self.events.append("wall")
        lx = self.MARGIN + self.PADDLE_W
        rx = self.W - self.MARGIN - self.PADDLE_W
        if self.vx < 0 and self.x - r <= lx and self.x > self.MARGIN and self.left - r <= self.y <= self.left + self.lh() + r:
            self._bounce(self.left, 1, lx + r, self.lh())
        elif self.vx > 0 and self.x + r >= rx and self.x < self.W - self.MARGIN and self.right - r <= self.y <= self.right + self.PADDLE_H + r:
            self._bounce(self.right, -1, rx - r)
        if self.x < -r * 2:
            return self._point(1)
        if self.x > self.W + r * 2:
            return self._point(0)
        return None

    def _bounce(self, paddle_y, direction, x, h=None):
        h = h or self.PADDLE_H
        offset = max(-1.0, min(1.0, (self.y - (paddle_y + h / 2)) / (h / 2)))
        self.hits += 1
        self.events.append("paddle")
        self.speed = min(self.FASTEST, self.speed * self.SPEEDUP)
        angle = offset * self.MAX_ANGLE
        self.vx, self.vy = direction * self.speed * math.cos(angle), self.speed * math.sin(angle)
        self.x = x
        self.aim_error = self.rng.uniform(-1, 1)

    def _point(self, side):
        self.events.append("point")
        self.score[side] += 1
        if self.score[side] >= self.win_score:
            self.winner = side
        else:
            self.serve(-1 if side == 0 else 1)           # the ball goes toward the one who just lost the point
        return "left" if side == 0 else "right"
