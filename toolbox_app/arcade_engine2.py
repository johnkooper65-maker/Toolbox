"""The rules of the Mini arcade's four newest games: Breakout, Blocks (falling blocks), Flap (the flappy one) and Hopper (cross the road and the
river). No Tk in here, so they can be tested without a window. Every game has step(dt, ...) that returns a list of events ("hit", "over" ...)
which the screen turns into sounds. All sizes are in the game's own units; the screens (tools/arcade_games2.py) scale them."""
import math
import random


# ============================================================================================ Breakout
class Breakout:
    W, H = 240, 280
    COLS, ROWS = 10, 6
    BW, BH = 22, 9
    TOP = 40
    LEFT = 10
    PY = 262                                   # the top of the paddle
    PH = 6
    R = 3.0                                    # the radius of the ball
    ROW_POINTS = (7, 7, 5, 5, 3, 3)
    BASE_SPEED = 120.0                         # units a second; grows with the level
    PADDLE_SPEED = 230.0

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.score = 0
        self.lives = 3
        self.level = 1
        self.pw = 36.0
        self.wide = False                       # the cheat: a wide paddle
        self.px = self.W / 2.0
        self.over = False
        self.bricks = set()
        self.combo = 0                          # bricks hit since the paddle was last touched
        self.start_level()

    # ---- levels
    def pattern(self, level):
        """The bricks of a level: a set of (column, row). The pattern changes every level."""
        p = (level - 1) % 4
        out = set()
        for r in range(self.ROWS):
            for c in range(self.COLS):
                if p == 0:
                    keep = True
                elif p == 1:
                    keep = (c + r) % 2 == 0
                elif p == 2:
                    keep = abs(c - 4.5) + r < 7
                else:
                    keep = c % 3 != 1 or r % 2 == 0
                if keep:
                    out.add((c, r))
        return out

    def start_level(self):
        self.bricks = self.pattern(self.level)
        self.reset_ball()

    def reset_ball(self):
        self.stuck = True
        self.bx, self.by = self.px, self.PY - self.R - 0.5
        self.bvx = self.bvy = 0.0
        self.combo = 0

    def speed(self):
        return self.BASE_SPEED * (1 + 0.1 * (self.level - 1)) * (1 + 0.012 * min(30, self.hits_in_level()))

    def hits_in_level(self):
        return len(self.pattern(self.level)) - len(self.bricks)

    def width(self):
        return self.pw * (1.7 if self.wide else 1.0)

    # ---- the paddle
    def set_paddle(self, x):
        w = self.width()
        self.px = max(w / 2, min(self.W - w / 2, float(x)))
        if self.stuck:
            self.bx = self.px

    def launch(self):
        """Let the ball go (a little to the side, so it is never straight up)."""
        if not self.stuck or self.over:
            return False
        self.stuck = False
        a = math.radians(self.rng.choice((-1, 1)) * self.rng.uniform(20, 40))
        s = self.speed()
        self.bvx, self.bvy = s * math.sin(a), -s * math.cos(a)
        return True

    def brick_rect(self, c, r):
        x = self.LEFT + c * self.BW
        y = self.TOP + r * self.BH
        return x, y, x + self.BW, y + self.BH

    # ---- time
    def step(self, dt, move=0, launch=False):
        events = []
        if self.over:
            return events
        self.set_paddle(self.px + move * self.PADDLE_SPEED * dt)
        if launch and self.launch():
            events.append("launch")
        if self.stuck:
            return events
        n = max(1, int(math.ceil(dt / 0.004)))
        h = dt / n
        for _ in range(n):
            events += self.move_ball(h)
            if self.over or self.stuck:
                break
        return events

    def move_ball(self, h):
        ev = []
        self.bx += self.bvx * h
        self.by += self.bvy * h
        R = self.R
        if self.bx < R:
            self.bx, self.bvx = R, abs(self.bvx)
            ev.append("wall")
        elif self.bx > self.W - R:
            self.bx, self.bvx = self.W - R, -abs(self.bvx)
            ev.append("wall")
        if self.by < R:
            self.by, self.bvy = R, abs(self.bvy)
            ev.append("wall")
        # the paddle: where the ball lands on it decides the angle
        w = self.width()
        if self.bvy > 0 and self.PY - R <= self.by <= self.PY + self.PH and self.px - w / 2 - R <= self.bx <= self.px + w / 2 + R:
            off = max(-1.0, min(1.0, (self.bx - self.px) / (w / 2 + R)))
            a = off * math.radians(65)
            s = self.speed()
            self.bvx, self.bvy = s * math.sin(a), -s * math.cos(a)
            self.by = self.PY - R
            self.combo = 0
            ev.append("paddle")
        # the bricks
        c0, c1 = int((self.bx - R - self.LEFT) // self.BW), int((self.bx + R - self.LEFT) // self.BW)
        r0, r1 = int((self.by - R - self.TOP) // self.BH), int((self.by + R - self.TOP) // self.BH)
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                if (c, r) not in self.bricks:
                    continue
                x0, y0, x1, y1 = self.brick_rect(c, r)
                nx, ny = max(x0, min(self.bx, x1)), max(y0, min(self.by, y1))     # the closest point of the brick
                dx, dy = self.bx - nx, self.by - ny
                if dx * dx + dy * dy > R * R:
                    continue
                self.bricks.discard((c, r))
                self.combo += 1
                self.score += self.ROW_POINTS[r % len(self.ROW_POINTS)] * self.level * (2 if self.combo >= 8 else 1)
                ev.append("brick")
                if abs(dx) > abs(dy):                                              # came in from the side
                    self.bvx = abs(self.bvx) if dx > 0 else -abs(self.bvx)
                else:
                    self.bvy = abs(self.bvy) if dy > 0 else -abs(self.bvy)
                if not self.bricks:
                    self.level += 1
                    self.start_level()
                    ev.append("level")
                    return ev
                return ev                                                          # one brick a step is enough
        if self.by > self.H + 6:
            self.lives -= 1
            ev.append("lost_life")
            if self.lives <= 0:
                self.over = True
                ev.append("over")
            else:
                self.reset_ball()
        return ev


# ============================================================================================ Blocks
SHAPES = {                                      # each piece: its four turns, every turn a list of (x, y) squares in a 4 x 4 box
    "I": [[(0, 1), (1, 1), (2, 1), (3, 1)], [(2, 0), (2, 1), (2, 2), (2, 3)], [(0, 2), (1, 2), (2, 2), (3, 2)], [(1, 0), (1, 1), (1, 2), (1, 3)]],
    "O": [[(1, 0), (2, 0), (1, 1), (2, 1)]] * 4,
    "T": [[(1, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (1, 1), (2, 1), (1, 2)], [(0, 1), (1, 1), (2, 1), (1, 2)], [(1, 0), (0, 1), (1, 1), (1, 2)]],
    "S": [[(1, 0), (2, 0), (0, 1), (1, 1)], [(1, 0), (1, 1), (2, 1), (2, 2)], [(1, 1), (2, 1), (0, 2), (1, 2)], [(0, 0), (0, 1), (1, 1), (1, 2)]],
    "Z": [[(0, 0), (1, 0), (1, 1), (2, 1)], [(2, 0), (1, 1), (2, 1), (1, 2)], [(0, 1), (1, 1), (1, 2), (2, 2)], [(1, 0), (0, 1), (1, 1), (0, 2)]],
    "J": [[(0, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (2, 0), (1, 1), (1, 2)], [(0, 1), (1, 1), (2, 1), (2, 2)], [(1, 0), (1, 1), (0, 2), (1, 2)]],
    "L": [[(2, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (1, 1), (1, 2), (2, 2)], [(0, 1), (1, 1), (2, 1), (0, 2)], [(0, 0), (1, 0), (1, 1), (1, 2)]],
}
PIECES = tuple(SHAPES)
COLOURS = {"I": "#4ac8ff", "O": "#ffd23a", "T": "#b06bff", "S": "#6bff6b", "Z": "#ff5a5a", "J": "#4a6bff", "L": "#ff9f1c"}
LINE_POINTS = (0, 100, 300, 500, 800)


class Blocks:
    COLS, ROWS = 10, 20
    LINES_PER_LEVEL = 10

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.board = [[None] * self.COLS for _ in range(self.ROWS)]
        self.score = 0
        self.lines = 0
        self.level = 1
        self.over = False
        self.bag = []
        self.hold_piece = None
        self.hold_used = False
        self.gentle = False                    # the cheat: pieces fall at half the speed
        self.acc = 0.0
        self.lock_delay = 0.0
        self.next_piece = self.draw()
        self.piece = None
        self.spawn()

    # ---- the pieces
    def draw(self):
        """The next piece from the bag (every piece comes once in every seven)."""
        if not self.bag:
            self.bag = list(PIECES)
            self.rng.shuffle(self.bag)
        return self.bag.pop()

    def cells(self, kind, turn, x, y):
        return [(x + a, y + b) for a, b in SHAPES[kind][turn % 4]]

    def fits(self, kind, turn, x, y):
        for cx, cy in self.cells(kind, turn, x, y):
            if cx < 0 or cx >= self.COLS or cy >= self.ROWS:
                return False
            if cy >= 0 and self.board[cy][cx] is not None:
                return False
        return True

    def spawn(self, kind=None):
        if kind is None:                                   # the next piece comes (a piece taken back from the hold box does not use up the next one)
            kind = self.next_piece
            self.next_piece = self.draw()
        self.piece = {"kind": kind, "turn": 0, "x": 3, "y": -1}
        self.hold_used = False
        self.acc = 0.0
        self.lock_delay = 0.0
        if not self.fits(kind, 0, 3, -1):
            self.over = True
            return ["over"]
        return []

    def current(self):
        p = self.piece
        return self.cells(p["kind"], p["turn"], p["x"], p["y"]) if p else []

    def ghost_y(self):
        p = self.piece
        y = p["y"]
        while self.fits(p["kind"], p["turn"], p["x"], y + 1):
            y += 1
        return y

    # ---- moving
    def move(self, dx):
        p = self.piece
        if self.over or not p or not self.fits(p["kind"], p["turn"], p["x"] + dx, p["y"]):
            return False
        p["x"] += dx
        self.lock_delay = 0.0
        return True

    def rotate(self, d=1):
        """Turn the piece (a little push to the side is tried when it does not fit, so it can turn against a wall)."""
        p = self.piece
        if self.over or not p:
            return False
        turn = (p["turn"] + d) % 4
        for dx, dy in ((0, 0), (-1, 0), (1, 0), (-2, 0), (2, 0), (0, -1), (-1, -1), (1, -1)):
            if self.fits(p["kind"], turn, p["x"] + dx, p["y"] + dy):
                p["turn"], p["x"], p["y"] = turn, p["x"] + dx, p["y"] + dy
                self.lock_delay = 0.0
                return True
        return False

    def soft(self):
        """One row down by hand (a point for it). Returns the events."""
        p = self.piece
        if self.over or not p:
            return []
        if self.fits(p["kind"], p["turn"], p["x"], p["y"] + 1):
            p["y"] += 1
            self.score += 1
            self.acc = 0.0
            return []
        return self.lock()

    def hard(self):
        """Drop to the bottom at once (two points a row) and lock."""
        p = self.piece
        if self.over or not p:
            return []
        y = self.ghost_y()
        self.score += 2 * (y - p["y"])
        p["y"] = y
        return ["drop"] + self.lock()

    def hold(self):
        p = self.piece
        if self.over or not p or self.hold_used:
            return False
        kind = p["kind"]
        if self.hold_piece is None:
            self.hold_piece = kind
            self.spawn()
        else:
            self.hold_piece, nxt = kind, self.hold_piece
            self.spawn(nxt)
        self.hold_used = True
        return True

    def interval(self):
        """Seconds between falls at this level (it gets quicker)."""
        return max(0.05, 0.8 * 0.82 ** (self.level - 1)) * (2.0 if self.gentle else 1.0)

    def step(self, dt):
        if self.over or not self.piece:
            return []
        self.acc += dt
        ev = []
        iv = self.interval()
        while self.acc >= iv and not self.over:
            self.acc -= iv
            p = self.piece
            if self.fits(p["kind"], p["turn"], p["x"], p["y"] + 1):
                p["y"] += 1
                self.lock_delay = 0.0
            else:
                self.lock_delay += iv
                if self.lock_delay >= 0.5:
                    ev += self.lock()
        return ev

    def lock(self):
        """Fix the piece on the board, clear the lines that are full, bring the next piece."""
        p = self.piece
        ev = ["lock"]
        for cx, cy in self.current():
            if cy < 0:                                 # locked above the top: that is the end
                self.over = True
                return ev + ["over"]
            self.board[cy][cx] = p["kind"]
        full = [r for r in range(self.ROWS) if all(c is not None for c in self.board[r])]
        if full:
            for r in full:
                del self.board[r]
                self.board.insert(0, [None] * self.COLS)
            n = len(full)
            self.score += LINE_POINTS[n] * self.level
            self.lines += n
            ev.append("line%d" % n)
            new_level = 1 + self.lines // self.LINES_PER_LEVEL
            if new_level > self.level:
                self.level = new_level
                ev.append("level")
        ev += self.spawn()
        return ev


# ============================================================================================ Flap
class Flap:
    W, H = 200, 300
    GROUND = 270
    BX = 60                                    # the bird's x
    R = 7.0
    GRAVITY = 520.0
    IMPULSE = -190.0
    SPEED = 70.0
    GAP = 70.0
    SPACING = 105.0
    PIPE_W = 26.0

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.y = 130.0
        self.vy = 0.0
        self.score = 0
        self.over = False
        self.started = False
        self.t = 0.0
        self.pipes = []                         # [x of the left edge, y of the top of the gap, passed]
        self.gap = self.GAP
        self.add_pipe(self.W + 40)

    def add_pipe(self, x):
        lo, hi = 40, self.GROUND - self.gap - 30
        self.pipes.append([x, self.rng.uniform(lo, hi), False])

    def flap(self):
        if self.over:
            return False
        self.started = True
        self.vy = self.IMPULSE
        return True

    def hit_pipe(self):
        for x, top, _p in self.pipes:
            if self.BX + self.R > x and self.BX - self.R < x + self.PIPE_W:
                if self.y - self.R < top or self.y + self.R > top + self.gap:
                    return True
        return False

    def step(self, dt):
        ev = []
        if self.over:
            return ev
        self.t += dt
        if not self.started:                                  # the bird bobs until the first flap
            self.y = 130 + math.sin(self.t * 4) * 6
            return ev
        n = max(1, int(math.ceil(dt / 0.01)))
        h = dt / n
        for _ in range(n):
            self.vy += self.GRAVITY * h
            self.y += self.vy * h
            for p in self.pipes:
                p[0] -= self.SPEED * h
            if self.pipes and self.pipes[0][0] + self.PIPE_W < -4:
                self.pipes.pop(0)
            if self.pipes[-1][0] < self.W - self.SPACING:
                self.add_pipe(self.pipes[-1][0] + self.SPACING)
            for p in self.pipes:
                if not p[2] and p[0] + self.PIPE_W < self.BX - self.R:
                    p[2] = True
                    self.score += 1
                    ev.append("score")
            if self.y - self.R < 0:
                self.y, self.vy = self.R, 0.0
            if self.y + self.R >= self.GROUND or self.hit_pipe():
                self.over = True
                ev += ["hit", "over"]
                break
        return ev


# ============================================================================================ Hopper (Frogger-style)
class Hopper:
    COLS, ROWS = 13, 13
    HOMES = (1, 4, 6, 8, 11)                   # the columns of the five homes in the top row
    START_ROW = 12
    TIME_LIMIT = 30.0
    # row -> (kind, direction, speed (cells a second), length (cells), gap (cells), objects)
    LANES = {
        11: ("car", -1, 1.6, 1, 3.5, 4), 10: ("car", 1, 2.4, 1, 4.5, 3), 9: ("truck", -1, 1.4, 2, 4.0, 3),
        8: ("car", 1, 3.2, 1, 5.0, 3), 7: ("truck", -1, 1.9, 3, 5.0, 3),
        5: ("turtle", -1, 1.3, 2, 2.5, 4), 4: ("log", 1, 1.6, 3, 3.0, 3), 3: ("log", 1, 2.6, 5, 4.0, 2),
        2: ("log", -1, 1.2, 2, 3.0, 4), 1: ("turtle", 1, 1.8, 3, 2.5, 3),
    }
    ROAD = (7, 8, 9, 10, 11)
    RIVER = (1, 2, 3, 4, 5)
    FRAME = 0.4
    BAY = 0.75                                 # a home takes the frog when it lands within this many cells of its middle (1.5 cells wide)
    DIVE = False                               # turtles that dive made the pads vanish under the frog: off (the "turtle" lanes are lily pads)

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.score = 0
        self.lives = 3
        self.level = 1
        self.over = False
        self.t = 0.0                                          # the world's clock: everything moves by it
        self.filled = set()
        self.calm = False                                     # the cheat: the cars are slow
        self.respawn()

    def respawn(self):
        self.fx = float(self.COLS // 2)
        self.row = self.START_ROW
        self.best_row = self.START_ROW
        self.timer = self.TIME_LIMIT
        self.dead = 0.0                                       # a moment of showing the splat
        self.cause = ""

    # ---- the traffic
    def lane_speed(self, row):
        k, d, s, ln, gap, n = self.LANES[row]
        f = (1 + 0.12 * (self.level - 1)) * (0.5 if (self.calm and k in ("car", "truck")) else 1.0)
        return s * f

    def period(self, row):
        k, d, s, ln, gap, n = self.LANES[row]
        return n * (ln + gap)

    def objects(self, row):
        """The x (left edge, in cells) of every object of a lane that is in view, and its length: [(x, length)]. The traffic is a function of
        the world's clock, so it moves the same way whatever the frame rate is."""
        k, d, s, ln, gap, n = self.LANES[row]
        per = self.period(row)
        out = []
        for i in range(n):
            x = (i * (ln + gap) + d * self.lane_speed(row) * self.t + row * 3.7) % per - ln
            if x < self.COLS and x + ln > 0:
                out.append((x, ln))
        return out

    def submerged(self, row, x=None):
        """Turtles dive now and then: True when the turtles of this row are under water (a frog on them falls in)."""
        if not self.DIVE or self.LANES[row][0] != "turtle":
            return False
        return (self.t + row * 1.7) % 7.0 > 5.0

    def cell_blocked(self, row):
        return False

    # ---- the frog
    def hop(self, dx, dy):
        """Jump one cell: dy -1 is up. Returns the events."""
        if self.over or self.dead > 0:
            return []
        ev = []
        nrow = self.row + dy
        if nrow < 0 or nrow > self.START_ROW:
            return []
        nx = self.fx + dx
        if nrow not in self.RIVER and nrow != 0:           # on land the frog sits on a whole cell; on a log (and into a home) it keeps where it is
            nx = float(round(self.fx) + dx) if dx else float(round(self.fx))
        if not -0.0001 <= nx <= self.COLS - 1 + 0.0001:
            return []
        self.fx, self.row = nx, nrow
        ev.append("hop")
        if self.row < self.best_row:
            self.best_row = self.row
            self.score += 10
        ev += self.check()
        return ev

    def check(self):
        """What is under the frog now: a car, the water, a home."""
        if self.row == 0:
            for h in self.HOMES:
                if abs(self.fx - h) <= self.BAY and h not in self.filled:
                    self.filled.add(h)
                    self.score += 50 + int(self.timer) * 2
                    ev = ["home"]
                    if len(self.filled) == len(self.HOMES):
                        self.level += 1
                        self.score += 200
                        self.filled = set()
                        ev.append("level")
                    self.respawn()
                    return ev
            return self.die("wall" if all(abs(self.fx - h) > self.BAY for h in self.HOMES) else "taken")
        if self.row in self.ROAD:
            for x, ln in self.objects(self.row):
                if x < self.fx + 0.8 and x + ln > self.fx + 0.2:
                    return self.die("car")
        if self.row in self.RIVER:
            if self.submerged(self.row):
                return self.die("water")
            for x, ln in self.objects(self.row):
                if x < self.fx + 0.65 and x + ln > self.fx + 0.35:
                    return []
            return self.die("water")
        return []

    def die(self, cause):
        self.lives -= 1
        self.dead = 0.9
        self.cause = cause
        ev = ["splash" if cause in ("water", "wall", "taken") else "splat"]
        if self.lives <= 0:
            self.over = True
            ev.append("over")
        return ev

    def step(self, dt):
        ev = []
        if self.over:
            return ev
        if self.dead > 0:
            self.t += dt
            self.dead -= dt
            if self.dead <= 0 and not self.over:
                self.respawn()
            return ev
        carried = None                                        # on a log now: it takes the frog along as it moves
        if self.row in self.RIVER:
            for x, ln in self.objects(self.row):
                if x < self.fx + 0.65 and x + ln > self.fx + 0.35:
                    carried = self.LANES[self.row][1] * self.lane_speed(self.row) * dt
                    break
        self.t += dt
        self.timer -= dt
        if self.timer <= 0:
            return ev + self.die("time") + ["time"]
        if carried is not None:
            self.fx += carried
            if self.fx < -0.4 or self.fx > self.COLS - 0.6:
                return ev + self.die("water")
        ev += self.check()
        return ev
