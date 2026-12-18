"""The rules of the Aim trainer (a little osu!-style game in the Silly window): circles pop up one after another, a ring closes in on each of them,
and you click a circle when the ring reaches it. No windows in here, so the tests can play whole games.

You can set the speed (how fast circles come and how fast the ring closes), the size of the circles and the difficulty (how exact the timing has to be
and how much a miss hurts); a game lasts a set time or until your health is gone."""
import math
import random

SPEED_RANGE = (1, 10)
SIZE_RANGE = (1, 10)
DURATIONS = (30, 60, 90, 0)                # seconds; 0 = until the health runs out
PRESETS = {                                # name: (speed, size, difficulty)
    "Easy": (3, 8, "Easy"), "Normal": (5, 6, "Normal"), "Hard": (7, 4, "Hard"), "Insane": (10, 2, "Insane"),
}
DIFFICULTIES = {                           # name: (hit windows in seconds for 300 / 100 / 50, health lost on a miss, health gained per 300)
    "Easy": (0.14, 0.26, 0.40, 0.07, 0.05),
    "Normal": (0.10, 0.20, 0.32, 0.10, 0.04),
    "Hard": (0.07, 0.15, 0.24, 0.13, 0.03),
    "Insane": (0.045, 0.10, 0.17, 0.17, 0.02),
}
MARGIN = 18
JUDGEMENTS = {300: "Perfect", 100: "Good", 50: "OK", 0: "Miss"}


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def approach_time(speed):
    """Seconds from a circle showing up until the ring has closed on it: 2.0 s at speed 1, 0.45 s at speed 10."""
    return 2.0 - (clamp(speed, *SPEED_RANGE) - 1) * (1.55 / 9)


def spawn_interval(speed):
    """Seconds between circles: 1.25 s at speed 1, 0.33 s at speed 10."""
    return 1.25 - (clamp(speed, *SPEED_RANGE) - 1) * (0.92 / 9)


def radius_for(size, arena_min):
    """The circle's radius in pixels: size 10 is big (a tenth of the short side), size 1 is tiny."""
    s = clamp(size, *SIZE_RANGE)
    return max(10.0, arena_min * (0.020 + 0.0105 * s))


class Settings:
    def __init__(self, speed=5, size=6, difficulty="Normal", seconds=60):
        self.speed = int(clamp(speed, *SPEED_RANGE))
        self.size = int(clamp(size, *SIZE_RANGE))
        self.difficulty = difficulty if difficulty in DIFFICULTIES else "Normal"
        self.seconds = seconds if seconds in DURATIONS else 60

    @classmethod
    def from_saved(cls, raw):
        raw = raw if isinstance(raw, dict) else {}
        def num(k, d):
            v = raw.get(k, d)
            return v if isinstance(v, (int, float)) and not isinstance(v, bool) else d
        return cls(num("speed", 5), num("size", 6), raw.get("difficulty", "Normal"), num("seconds", 60))

    def to_saved(self):
        return {"speed": self.speed, "size": self.size, "difficulty": self.difficulty, "seconds": self.seconds}

    def key(self):
        """What a high score is kept under: the same settings compete with each other."""
        return "%d-%d-%s-%d" % (self.speed, self.size, self.difficulty, self.seconds)

    def preset_name(self):
        for name, (sp, sz, df) in PRESETS.items():
            if (sp, sz, df) == (self.speed, self.size, self.difficulty):
                return name
        return "Custom"


class Circle:
    def __init__(self, x, y, born, hit_at, radius, number):
        self.x, self.y, self.born, self.hit_at, self.radius, self.number = x, y, born, hit_at, radius, number
        self.done = False
        self.result = None            # 300 / 100 / 50 / 0 once it was judged
        self.judged_at = None


class Game:
    """One run. Call `update(now)` as time goes by and `click(x, y, now)` when the mouse is pressed; `now` is seconds since the start."""

    def __init__(self, settings, width, height, rng=None):
        self.s = settings
        self.w, self.h = float(width), float(height)
        self.rng = rng or random.Random()
        self.win300, self.win100, self.win50, self.miss_cost, self.gain = DIFFICULTIES[settings.difficulty]
        self.approach = approach_time(settings.speed)
        self.interval = spawn_interval(settings.speed)
        self.radius = radius_for(settings.size, min(width, height))
        self.circles = []
        self.count = 0
        self.next_spawn = 0.5
        self.score = 0
        self.combo = self.max_combo = 0
        self.hits = {300: 0, 100: 0, 50: 0, 0: 0}
        self.clicks = 0
        self.stray = 0                # clicks that hit no circle
        self.health = 1.0
        self.over = False
        self.reason = ""
        self.now = 0.0
        self.last = None              # the last (x, y) so circles don't jump across the whole screen
        self.log = []                 # (time, judgement, x, y): what the screen shows for a moment

    # ---- circles
    def _place(self):
        r = self.radius + MARGIN
        lo_x, hi_x, lo_y, hi_y = r, self.w - r, r + 24, self.h - r
        if hi_x <= lo_x or hi_y <= lo_y:
            return self.w / 2, self.h / 2
        for _ in range(30):
            x, y = self.rng.uniform(lo_x, hi_x), self.rng.uniform(lo_y, hi_y)
            if self.last is None:
                break
            reach = math.hypot(self.w, self.h) * (0.25 + 0.04 * self.s.speed)   # the faster, the farther it may jump
            d = math.hypot(x - self.last[0], y - self.last[1])
            if self.radius * 2.2 < d < reach:
                break
        self.last = (x, y)
        return x, y

    def _spawn(self, at):
        x, y = self._place()
        self.count += 1
        c = Circle(x, y, at, at + self.approach, self.radius, self.count)
        self.circles.append(c)
        return c

    def ring(self, c, now):
        """How closed the ring is: 1.0 right when the circle shows up, 0.0 when you should click."""
        return clamp((c.hit_at - now) / self.approach, 0.0, 1.0)

    def alpha(self, c, now):
        """The circle fades in during the first moments."""
        return clamp((now - c.born) / min(0.25, self.approach * 0.4), 0.0, 1.0)

    def active(self):
        return [c for c in self.circles if not c.done]

    # ---- time
    def update(self, now):
        """Moves the game on to `now`. Returns True when it is over."""
        if self.over:
            return True
        self.now = now
        limit = self.s.seconds
        while self.next_spawn <= now and not (limit and self.next_spawn > limit):
            self._spawn(self.next_spawn)
            self.next_spawn += self.interval
        for c in self.circles:
            if not c.done and now > c.hit_at + self.win50:
                self._judge(c, 0, now)
        if self.health <= 0:
            return self._end("health")
        if limit and now >= limit and not self.active():          # the last circles still get their turn
            return self._end("time")
        return False

    def _end(self, why):
        self.over, self.reason = True, why
        for c in self.circles:
            c.done = True
        return True

    # ---- clicking
    def click(self, x, y, now):
        """A press of the mouse. Returns the judgement of the circle that was hit (300 / 100 / 50 / 0) or None when it hit no circle."""
        if self.over:
            return None
        self.update(now)
        if self.over:
            return None
        self.clicks += 1
        hit = None
        for c in self.circles:                       # the oldest circle that is under the cursor
            if not c.done and math.hypot(x - c.x, y - c.y) <= c.radius:
                hit = c
                break
        if hit is None:
            self.stray += 1
            return None
        delta = now - hit.hit_at
        if delta < -self.win50:                      # much too early: the circle isn't ready yet (counts as a miss, like in osu!)
            self._judge(hit, 0, now)
            return 0
        pts = 300 if abs(delta) <= self.win300 else 100 if abs(delta) <= self.win100 else 50
        self._judge(hit, pts, now)
        return pts

    def _judge(self, c, pts, now):
        c.done, c.result, c.judged_at = True, pts, now
        self.hits[pts] += 1
        if pts:
            self.combo += 1
            self.max_combo = max(self.max_combo, self.combo)
            self.score += int(pts * (1 + self.combo / 25.0))
            self.health = min(1.0, self.health + (self.gain if pts == 300 else self.gain / 2 if pts == 100 else 0.0))
        else:
            self.combo = 0
            self.health = max(0.0, self.health - self.miss_cost)
        self.log.append((now, pts, c.x, c.y))
        del self.log[:-40]

    # ---- the result
    def total(self):
        return sum(self.hits.values())

    def accuracy(self):
        """Like osu!: 300s count full, 100s a third, 50s a sixth; 0 to 100."""
        n = self.total()
        if not n:
            return 0.0
        return 100.0 * (300 * self.hits[300] + 100 * self.hits[100] + 50 * self.hits[50]) / (300.0 * n)

    def grade(self):
        """SS = every circle perfect; S = 95%+ and no miss; then A (90), B (80), C (70), D."""
        if self.total() < 5:
            return "-"
        acc = self.accuracy()
        if acc >= 100 - 1e-9:
            return "SS"
        if acc >= 95 and self.hits[0] == 0:
            return "S"
        return "A" if acc >= 90 else "B" if acc >= 80 else "C" if acc >= 70 else "D"

    def summary(self):
        return {"score": self.score, "accuracy": round(self.accuracy(), 1), "grade": self.grade(), "max_combo": self.max_combo,
                "perfect": self.hits[300], "good": self.hits[100], "ok": self.hits[50], "miss": self.hits[0], "reason": self.reason}


def record(best, settings, summary):
    """Keeps the best score per settings in `best` (a dict). Returns True when this run is a new record."""
    key = settings.key()
    old = best.get(key)
    if not isinstance(old, dict) or summary["score"] > old.get("score", 0):
        best[key] = {"score": summary["score"], "accuracy": summary["accuracy"], "grade": summary["grade"]}
        return summary["score"] > 0
    return False
