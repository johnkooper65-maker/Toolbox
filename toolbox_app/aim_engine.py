"""The rules of the Aim trainer (a little Aimlabs-style game in the Silly window): targets appear, you click them as fast and as exactly as you can.
No windows in here, so the tests can play whole games.

Three modes:
  Gridshot   three targets are always up on a 3 x 3 grid; hit one and a new one shows up in a free spot (speed and flicks, no clock on the targets)
  Flick      one target at a time, somewhere far from the last one, and it disappears again if you are too slow (a miss)
  Tracking   one target glides around; keep the cursor on it (no clicking), the score is the time you stay on it

You can set the speed, the size of the targets and the length of a game (30 / 60 / 90 seconds)."""
import math
import random

SPEED_RANGE = (1, 10)
SIZE_RANGE = (1, 10)
DURATIONS = (30, 60, 90)                    # seconds
MODES = ("Gridshot", "Flick", "Tracking")
MODE_HELP = {
    "Gridshot": "Three targets are always up. Click them one after another as fast as you can: a new one appears each time you hit one.",
    "Flick": "One target at a time, far from the last one. Hit it before it fades away. A faster speed gives you less time.",
    "Tracking": "Keep your cursor on the moving target. No clicking: you score for every moment you stay on it.",
}
PRESETS = {                                 # name: (speed, size)
    "Easy": (3, 8), "Normal": (5, 6), "Hard": (7, 4), "Insane": (10, 2),
}
MARGIN = 14
GRID = 3


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def radius_for(size, arena_min):
    """The target's radius in pixels: size 10 is big, size 1 is tiny."""
    s = clamp(size, *SIZE_RANGE)
    return max(8.0, arena_min * (0.020 + 0.0105 * s))


def flick_life(speed):
    """Seconds a Flick target stays: 2.2 s at speed 1, 0.55 s at speed 10."""
    return 2.2 - (clamp(speed, *SPEED_RANGE) - 1) * (1.65 / 9)


def track_speed(speed, arena_min):
    """How fast the Tracking target glides, in pixels per second."""
    return arena_min * (0.12 + 0.055 * (clamp(speed, *SPEED_RANGE) - 1))


class Settings:
    def __init__(self, mode="Gridshot", speed=5, size=6, seconds=60):
        self.mode = mode if mode in MODES else "Gridshot"
        self.speed = int(clamp(speed, *SPEED_RANGE))
        self.size = int(clamp(size, *SIZE_RANGE))
        self.seconds = seconds if seconds in DURATIONS else 60

    @classmethod
    def from_saved(cls, raw):
        raw = raw if isinstance(raw, dict) else {}

        def num(k, d):
            v = raw.get(k, d)
            return v if isinstance(v, (int, float)) and not isinstance(v, bool) else d
        return cls(raw.get("mode", "Gridshot"), num("speed", 5), num("size", 6), num("seconds", 60))

    def to_saved(self):
        return {"mode": self.mode, "speed": self.speed, "size": self.size, "seconds": self.seconds}

    def key(self):
        """What a high score is kept under: the same settings compete with each other."""
        return "%s-%d-%d-%d" % (self.mode, self.speed, self.size, self.seconds)

    def preset_name(self):
        for name, (sp, sz) in PRESETS.items():
            if (sp, sz) == (self.speed, self.size):
                return name
        return "Custom"


class Target:
    def __init__(self, x, y, born, radius, life=None):
        self.x, self.y, self.born, self.radius, self.life = x, y, born, radius, life
        self.vx = self.vy = 0.0
        self.done = False
        self.result = None            # "hit" / "miss" once it was dealt with
        self.cell = None              # the grid cell (Gridshot)


class Game:
    """One run. Call `update(now)` as time goes by, `click(x, y, now)` when the mouse is pressed and `move(x, y)` as the mouse moves;
    `now` is seconds since the start."""

    def __init__(self, settings, width, height, rng=None):
        self.s = settings
        self.w, self.h = float(width), float(height)
        self.rng = rng or random.Random()
        short = min(self.w, self.h)
        self.radius = radius_for(settings.size, short)
        if settings.mode == "Tracking":
            self.radius *= 1.25
        self.targets = []
        self.now = 0.0
        self.score = 0.0
        self.combo = self.max_combo = 0
        self.hits = self.expired = self.clicks = self.stray = 0
        self.react = []               # seconds from a target showing up until you hit it
        self.on_time = 0.0            # Tracking: seconds with the cursor on the target
        self.mouse = None
        self.over = False
        self.reason = ""
        self.last = None
        self.pending = 0.0            # Flick: when the next target shows up
        self.log = []                 # (time, kind, x, y, text): what the screen shows for a moment
        self._cells = self._grid_cells()
        if settings.mode == "Gridshot":
            self.radius = min(self.radius, self._cell_size() * 0.42)
            for _ in range(3):
                self._spawn_grid(0.0)
        elif settings.mode == "Flick":
            self.pending = 0.4
        else:
            self._spawn_tracker()

    # ---- placing targets
    def _bounds(self):
        r = self.radius + MARGIN
        return r, self.w - r, r + 40, self.h - r            # the top 40 px are for the score

    def _grid_cells(self):
        n = GRID
        left, right, top, bottom = self.w * 0.14, self.w * 0.86, 56.0, self.h - 20.0
        cw, ch = (right - left) / n, (bottom - top) / n
        return [(left + (i + 0.5) * cw, top + (j + 0.5) * ch) for j in range(n) for i in range(n)]

    def _cell_size(self):
        n = GRID
        return min((self.w * 0.72) / n, (self.h - 76.0) / n)

    def _spawn_grid(self, at):
        used = {t.cell for t in self.targets if not t.done}
        free = [i for i in range(len(self._cells)) if i not in used]
        i = self.rng.choice(free)
        x, y = self._cells[i]
        t = Target(x, y, at, self.radius)
        t.cell = i
        self.targets.append(t)
        return t

    def _spawn_flick(self, at):
        lo_x, hi_x, lo_y, hi_y = self._bounds()
        if hi_x <= lo_x or hi_y <= lo_y:
            x, y = self.w / 2, self.h / 2
        else:
            x = y = 0.0
            for _ in range(40):
                x, y = self.rng.uniform(lo_x, hi_x), self.rng.uniform(lo_y, hi_y)
                if self.last is None or math.hypot(x - self.last[0], y - self.last[1]) > math.hypot(self.w, self.h) * 0.22:
                    break
        self.last = (x, y)
        t = Target(x, y, at, self.radius, flick_life(self.s.speed))
        self.targets.append(t)
        return t

    def _spawn_tracker(self):
        lo_x, hi_x, lo_y, hi_y = self._bounds()
        t = Target(self.w / 2, (lo_y + hi_y) / 2, 0.0, self.radius)
        self._aim(t)
        self.targets.append(t)
        self._turn_at = self.rng.uniform(0.5, 1.2)
        return t

    def _aim(self, t):
        sp = track_speed(self.s.speed, min(self.w, self.h))
        a = self.rng.uniform(0, 2 * math.pi)
        t.vx, t.vy = math.cos(a) * sp, math.sin(a) * sp

    def active(self):
        return [t for t in self.targets if not t.done]

    # ---- time
    def update(self, now):
        """Moves the game on to `now`. Returns True when it is over."""
        if self.over:
            return True
        dt = max(0.0, min(now - self.now, 0.25))
        self.now = now
        limit = self.s.seconds
        if self.s.mode == "Tracking":
            self._step_tracker(dt)
        elif self.s.mode == "Flick":
            for t in self.targets:
                if not t.done and now >= t.born + t.life:
                    t.done, t.result = True, "miss"
                    self.expired += 1
                    self.combo = 0
                    self.log.append((now, "miss", t.x, t.y, "Too slow"))
                    self.pending = now + 0.18
            if not self.active() and now >= self.pending and now < limit:
                self._spawn_flick(now)
        if len(self.targets) > 40:
            self.targets = [t for t in self.targets if not t.done][-12:] + [t for t in self.targets if not t.done][:0]
        del self.log[:-30]
        if now >= limit:
            return self._end("time")
        return False

    def _step_tracker(self, dt):
        t = self.targets[0]
        lo_x, hi_x, lo_y, hi_y = self._bounds()
        t.x += t.vx * dt
        t.y += t.vy * dt
        if t.x < lo_x or t.x > hi_x:
            t.x = clamp(t.x, lo_x, hi_x)
            t.vx = -t.vx
        if t.y < lo_y or t.y > hi_y:
            t.y = clamp(t.y, lo_y, hi_y)
            t.vy = -t.vy
        if self.now >= self._turn_at:
            self._aim(t)
            self._turn_at = self.now + self.rng.uniform(0.5, 1.3)
        if self.mouse is not None and math.hypot(self.mouse[0] - t.x, self.mouse[1] - t.y) <= t.radius:
            self.on_time += dt
            self.score += dt * 100.0

    def _end(self, why):
        self.over, self.reason = True, why
        for t in self.targets:
            t.done = True
        return True

    # ---- the mouse
    def move(self, x, y):
        self.mouse = (x, y)

    def click(self, x, y, now):
        """A press of the mouse. Returns the target that was hit, or None when it hit nothing (Tracking has no clicking: always None)."""
        if self.over:
            return None
        self.update(now)
        if self.over or self.s.mode == "Tracking":
            return None
        self.clicks += 1
        hit = None
        for t in sorted(self.active(), key=lambda t: math.hypot(x - t.x, y - t.y)):
            if math.hypot(x - t.x, y - t.y) <= t.radius:
                hit = t
                break
        if hit is None:
            self.stray += 1
            self.combo = 0
            return None
        hit.done, hit.result = True, "hit"
        self.hits += 1
        self.combo += 1
        self.max_combo = max(self.max_combo, self.combo)
        age = max(0.0, now - hit.born)
        self.react.append(age)
        # 100 points, up to 100 more for being quick, a little more for a streak
        quick = clamp(1.0 - age / (hit.life if hit.life else 1.6), 0.0, 1.0)
        self.score += (100 + 100 * quick) * (1 + min(self.combo, 25) / 50.0)
        self.log.append((now, "hit", hit.x, hit.y, "%d ms" % round(age * 1000)))
        if self.s.mode == "Gridshot":
            self._spawn_grid(now)
        else:
            self.pending = now + 0.1
        return hit

    # ---- the result
    def total(self):
        return self.hits + self.expired + self.stray if self.s.mode != "Tracking" else 1

    def accuracy(self):
        """Gridshot and Flick: hits out of every click (and every target that got away); Tracking: the share of the time you were on the target."""
        if self.s.mode == "Tracking":
            return 100.0 * self.on_time / max(0.001, min(self.now, self.s.seconds)) if self.now > 0 else 0.0
        n = self.hits + self.expired + self.stray
        return 100.0 * self.hits / n if n else 0.0

    def avg_ms(self):
        return 1000.0 * sum(self.react) / len(self.react) if self.react else 0.0

    def grade(self):
        """SS = 99%+ ; then S (95), A (90), B (80), C (70), D. A run needs a few hits to be graded at all."""
        if self.s.mode != "Tracking" and self.hits < 5:
            return "-"
        acc = self.accuracy()
        return "SS" if acc >= 99 else "S" if acc >= 95 else "A" if acc >= 90 else "B" if acc >= 80 else "C" if acc >= 70 else "D"

    def summary(self):
        return {"mode": self.s.mode, "score": int(round(self.score)), "accuracy": round(self.accuracy(), 1), "grade": self.grade(), "max_combo": self.max_combo,
                "hits": self.hits, "miss": self.expired, "stray": self.stray, "avg_ms": round(self.avg_ms()), "on_target": round(self.on_time, 1),
                "reason": self.reason}


def record(best, settings, summary):
    """Keeps the best score per settings in `best` (a dict). Returns True when this run is a new record."""
    key = settings.key()
    old = best.get(key)
    if not isinstance(old, dict) or summary["score"] > old.get("score", 0):
        best[key] = {"score": summary["score"], "accuracy": summary["accuracy"], "grade": summary["grade"]}
        return summary["score"] > 0
    return False
