"""The rules of the Mini arcade games (no windows in here, so they can be tested): 2048, Snake, Space Invaders, Pac-Man and
Pinball. Minesweeper and Pong live in games_engine.py."""
import math
import random

DIRS = {"L": (-1, 0), "R": (1, 0), "U": (0, -1), "D": (0, 1)}
OPPOSITE = {"L": "R", "R": "L", "U": "D", "D": "U"}


# ============================================================================================ 2048
def merge_line(line):
    """Slide one row to the left and merge equal neighbours once. Returns (new line, points gained)."""
    tiles = [v for v in line if v]
    out, gained, i = [], 0, 0
    while i < len(tiles):
        if i + 1 < len(tiles) and tiles[i] == tiles[i + 1]:
            out.append(tiles[i] * 2)
            gained += tiles[i] * 2
            i += 2
        else:
            out.append(tiles[i])
            i += 1
    return out + [0] * (len(line) - len(out)), gained


def merge_line_tracked(line):
    """Like merge_line, and also where every tile went: (new line, points gained, [(from index, to index, value)], merged target indexes)."""
    tiles = [(i, v) for i, v in enumerate(line) if v]
    out, gained, moves, merged, k = [], 0, [], set(), 0
    while k < len(tiles):
        i, v = tiles[k]
        if k + 1 < len(tiles) and tiles[k + 1][1] == v:
            moves.append((i, len(out), v))
            moves.append((tiles[k + 1][0], len(out), v))
            merged.add(len(out))
            out.append(v * 2)
            gained += v * 2
            k += 2
        else:
            moves.append((i, len(out), v))
            out.append(v)
            k += 1
    return out + [0] * (len(line) - len(out)), gained, moves, merged


class Game2048:
    def __init__(self, rng=None, size=4, best=0):
        self.rng = rng or random.Random()
        self.size = size
        self.best = best
        self.new_game()

    def new_game(self):
        self.grid = [[0] * self.size for _ in range(self.size)]
        self.score = 0
        self.won = False                  # a 2048 tile was made
        self.over = False
        self.last_new = None              # (row, col) of the tile that just appeared
        self.last_merged = set()
        self.last_moves = []              # [((row, col) before, (row, col) after, value)] of the last move: what slid where
        self.spawn()
        self.spawn()

    def state(self):
        """Everything needed to carry on later (saved when the person leaves the game)."""
        return {"grid": [row[:] for row in self.grid], "score": self.score, "best": self.best, "won": self.won, "over": self.over}

    def load(self, st):
        """Pick up where state() left off. Returns False (and changes nothing) when the saved data does not fit."""
        try:
            grid = [[int(v) for v in row] for row in st["grid"]]
            if len(grid) != self.size or any(len(row) != self.size for row in grid) or any(v < 0 for row in grid for v in row):
                return False
            self.grid = grid
            self.score = max(0, int(st.get("score", 0)))
            self.best = max(self.best, int(st.get("best", 0)), self.score)
            self.won = bool(st.get("won", False))
            self.over = bool(st.get("over", False)) or not self.can_move()
            self.last_new, self.last_merged, self.last_moves = None, set(), []
            return True
        except (KeyError, TypeError, ValueError, AttributeError):
            return False

    def empty(self):
        return [(r, c) for r in range(self.size) for c in range(self.size) if not self.grid[r][c]]

    def spawn(self):
        cells = self.empty()
        if not cells:
            return None
        r, c = self.rng.choice(cells)
        self.grid[r][c] = 2 if self.rng.random() < 0.9 else 4
        self.last_new = (r, c)
        return r, c

    def move(self, d):
        """d is 'L', 'R', 'U' or 'D'. Returns True when something moved."""
        if self.over or d not in DIRS:
            return False
        n = self.size
        before = [row[:] for row in self.grid]
        gained, merged_cells, moves = 0, set(), []
        for i in range(n):
            if d in "LR":
                line = self.grid[i][:] if d == "L" else self.grid[i][::-1]
            else:
                line = [self.grid[r][i] for r in range(n)]
                if d == "D":
                    line.reverse()
            new, g, mv, mg = merge_line_tracked(line)
            gained += g
            rev = d in "RD"

            def cell(k, i=i):
                k = n - 1 - k if rev else k
                return (i, k) if d in "LR" else (k, i)
            for src, dst, val in mv:
                moves.append((cell(src), cell(dst), val))
            for k in mg:
                merged_cells.add(cell(k))
            if rev:
                new = new[::-1]
            for k in range(n):
                r, c = (i, k) if d in "LR" else (k, i)
                self.grid[r][c] = new[k]
        if self.grid == before:
            return False
        self.last_moves, self.last_merged = moves, merged_cells
        self.score += gained
        self.best = max(self.best, self.score)
        if any(v >= 2048 for row in self.grid for v in row):
            self.won = True
        self.spawn()
        if not self.can_move():
            self.over = True
        return True

    def can_move(self):
        if self.empty():
            return True
        n = self.size
        for r in range(n):
            for c in range(n):
                v = self.grid[r][c]
                if (c + 1 < n and self.grid[r][c + 1] == v) or (r + 1 < n and self.grid[r + 1][c] == v):
                    return True
        return False


# ============================================================================================ Snake
class Snake:
    W, H = 20, 15

    def __init__(self, rng=None, walls=True):
        self.rng = rng or random.Random()
        self.walls = walls                       # False: the snake comes out on the other side
        self.ghost = False                       # the arcade's cheat button: the snake goes through walls and through itself
        self.reset()

    def reset(self):
        cx, cy = self.W // 2, self.H // 2
        self.body = [(cx, cy), (cx - 1, cy), (cx - 2, cy)]
        self.dir = "R"
        self.queue = []
        self.score = 0
        self.apples = 0                          # apples eaten in this game (the achievements count these, not the score)
        self.alive = True
        self.won = False
        self.food = None
        self.place_food()

    def place_food(self):
        free = [(x, y) for x in range(self.W) for y in range(self.H) if (x, y) not in set(self.body)]
        if not free:
            self.food = None
            self.won = True
            self.alive = False
            return
        self.food = self.rng.choice(free)

    def turn(self, d):
        """Ask for a turn; two turns can wait in line. A turn straight back is ignored."""
        last = self.queue[-1] if self.queue else self.dir
        if d in DIRS and d != last and d != OPPOSITE[last] and len(self.queue) < 2:
            self.queue.append(d)
            return True
        return False

    def interval(self):
        """Seconds between two steps: it speeds up as the score grows."""
        return max(0.06, 0.16 - 0.004 * (self.score // 10))

    def step(self):
        """One move. Returns "eat", "dead" or None."""
        if not self.alive:
            return None
        if self.queue:
            self.dir = self.queue.pop(0)
        dx, dy = DIRS[self.dir]
        hx, hy = self.body[0][0] + dx, self.body[0][1] + dy
        if not (0 <= hx < self.W and 0 <= hy < self.H):
            if self.walls and not self.ghost:
                self.alive = False
                return "dead"
            hx, hy = hx % self.W, hy % self.H
        grows = (hx, hy) == self.food
        tail_moves = [] if grows else [self.body[-1]]
        if (hx, hy) in self.body and (hx, hy) not in tail_moves and not self.ghost:
            self.alive = False
            return "dead"
        self.body.insert(0, (hx, hy))
        if grows:
            self.score += 10
            self.apples += 1
            self.place_food()
            return "eat"
        self.body.pop()
        return None


# ============================================================================================ Space Invaders
class Invaders:
    W, H = 224.0, 256.0
    COLS, ROWS = 9, 5
    GAP_X, GAP_Y = 20.0, 17.0
    ALIEN_W, ALIEN_H = 12.0, 8.0
    PLAYER_Y, PLAYER_W, PLAYER_SPEED = 232.0, 13.0, 110.0
    SHOT_SPEED, BOMB_SPEED = 260.0, 90.0
    FIRE_COOLDOWN = 0.55                         # seconds between two shots, whatever is still on its way
    POINTS = (30, 20, 20, 10, 10)               # per row from the top

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.level = 1
        self.score = 0
        self.lives = 3
        self.over = False
        self.px = self.W / 2
        self.shots = []                         # [[x, y], ...]: shots on their way up (several can be)
        self.cooldown = 0.0
        self.calm = False                       # the arcade's cheat button: the aliens drop far fewer bombs
        self.start_wave()

    def start_wave(self):
        self.aliens = {(c, r) for c in range(self.COLS) for r in range(self.ROWS)}
        self.ox, self.oy = 18.0, 40.0 + min(5, self.level - 1) * 6.0
        self.dir = 1
        self.bombs = []
        self.shots = []
        self.ufo = None                         # [x, direction]
        self.ufo_wait = self.rng.uniform(12, 25)
        self.anim = 0
        self.march = 0.0
        self.shields = set()
        for s in range(4):
            bx = 28 + s * 56
            for cx in range(8):
                for cy in range(4):
                    if not (cy == 3 and 2 <= cx <= 5):
                        self.shields.add((bx + cx * 3, 196 + cy * 3))
        self.won_wave = False

    # ---- helpers
    def alien_pos(self, c, r):
        return self.ox + c * self.GAP_X, self.oy + r * self.GAP_Y

    @property
    def shot(self):
        """The oldest shot still flying (None when there is none)."""
        return self.shots[0] if self.shots else None

    @shot.setter
    def shot(self, value):
        self.shots = [] if value is None else [value]

    def speed(self):
        """How fast the formation moves: slow at first, faster as it thins out (never so fast that it cannot be shot in time)."""
        n = len(self.aliens)
        return 9 + (self.ROWS * self.COLS - n) * 0.75 + min(5, self.level) * 2.0

    def bounds(self):
        xs = [c for c, r in self.aliens]
        return min(xs), max(xs)

    # ---- a step
    def step(self, dt, move=0, fire=False):
        """Advance dt seconds. move: -1 / 0 / +1. Returns a list of events: 'hit', 'lost_life', 'wave', 'over', 'ufo'."""
        events = []
        if self.over:
            return events
        dt = min(dt, 0.05)
        self.px = max(self.PLAYER_W / 2 + 4, min(self.W - self.PLAYER_W / 2 - 4, self.px + move * self.PLAYER_SPEED * dt))
        self.cooldown = max(0.0, self.cooldown - dt)
        if fire and self.cooldown <= 0.0:
            self.shots.append([self.px, self.PLAYER_Y - 6])
            self.cooldown = self.FIRE_COOLDOWN
            events.append("fire")
        # the formation
        lo, hi = self.bounds()
        self.ox += self.dir * self.speed() * dt
        left = self.ox + lo * self.GAP_X
        right = self.ox + hi * self.GAP_X + self.ALIEN_W
        if (self.dir > 0 and right >= self.W - 4) or (self.dir < 0 and left <= 4):
            self.dir = -self.dir
            self.oy += 6
            self.ox += self.dir * 1.0
        self.march += dt * self.speed() / 10.0
        self.anim = int(self.march) % 2
        # my shots
        for shot in self.shots[:]:
            shot[1] -= self.SHOT_SPEED * dt
            sx, sy = shot
            if sy < 10:
                self.shots.remove(shot)
                continue
            hit = None
            for (c, r) in self.aliens:
                ax, ay = self.alien_pos(c, r)
                if ax - 1 <= sx <= ax + self.ALIEN_W + 1 and ay <= sy <= ay + self.ALIEN_H:
                    hit = (c, r)
                    break
            if hit:
                self.aliens.discard(hit)
                self.score += self.POINTS[hit[1]]
                self.shots.remove(shot)
                events.append("hit")
            elif self.ufo is not None and abs(sx - (self.ufo[0] + 8)) < 9 and 24 <= sy <= 34:
                self.score += self.rng.choice((50, 100, 150, 300))
                self.ufo = None
                self.shots.remove(shot)
                events.append("ufo")
            elif self._hit_shield(sx, sy):
                self.shots.remove(shot)
        # bombs
        calm = 0.12 if self.calm else 1.0
        if self.aliens and len(self.bombs) < (1 if self.calm else 2 + min(2, self.level // 2)) and self.rng.random() < dt * (0.8 + self.level * 0.15) * calm:
            cols = {}
            for (c, r) in self.aliens:
                cols[c] = max(cols.get(c, -1), r)
            c = self.rng.choice(list(cols))
            ax, ay = self.alien_pos(c, cols[c])
            self.bombs.append([ax + self.ALIEN_W / 2, ay + self.ALIEN_H])
        for b in self.bombs[:]:
            b[1] += self.BOMB_SPEED * dt
            if self._hit_shield(b[0], b[1]):
                self.bombs.remove(b)
            elif b[1] >= self.PLAYER_Y - 4 and abs(b[0] - self.px) <= self.PLAYER_W / 2 and b[1] <= self.PLAYER_Y + 8:
                self.bombs.remove(b)
                self.lives -= 1
                events.append("lost_life")
                self.bombs.clear()
                self.shots = []
                if self.lives <= 0:
                    self.over = True
                    events.append("over")
                break
            elif b[1] > self.H:
                self.bombs.remove(b)
        # the saucer
        if self.ufo is None:
            self.ufo_wait -= dt
            if self.ufo_wait <= 0:
                d = self.rng.choice((-1, 1))
                self.ufo = [-16.0 if d > 0 else self.W, d]
                self.ufo_wait = self.rng.uniform(15, 30)
        else:
            self.ufo[0] += self.ufo[1] * 50 * dt
            if self.ufo[0] < -20 or self.ufo[0] > self.W + 4:
                self.ufo = None
        # they got down, or all dead
        if self.aliens:
            lowest = max(self.alien_pos(c, r)[1] for c, r in self.aliens) + self.ALIEN_H
            if lowest >= self.PLAYER_Y - 2 and not self.over:
                self.lives = 0
                self.over = True
                events.append("over")
        elif not self.over:
            self.level += 1
            self.start_wave()
            events.append("wave")
        return events

    def _hit_shield(self, x, y):
        for cell in list(self.shields):
            if abs(cell[0] + 1.5 - x) <= 2.0 and abs(cell[1] + 1.5 - y) <= 2.5:
                self.shields.discard(cell)
                return True
        return False


# ============================================================================================ Pac-Man
MAZE = ("###################",
        "#........#........#",
        "#o##.###.#.###.##o#",
        "#.................#",
        "#.##.#.#####.#.##.#",
        "#....#...#...#....#",
        "####.### # ###.####",
        "   #.#       #.#   ",
        "####.# ##-## #.####",
        "    .  #GGG#  .    ",
        "####.# ##### #.####",
        "   #.#       #.#   ",
        "####.# ##### #.####",
        "#........#........#",
        "#.##.###.#.###.##.#",
        "#o.#.....P.....#.o#",
        "##.#.#.#####.#.#.##",
        "#....#...#...#....#",
        "#.######.#.######.#",
        "#.................#",
        "###################")
MAZE_W, MAZE_H = len(MAZE[0]), len(MAZE)
TUNNEL_ROWS = tuple(y for y, row in enumerate(MAZE) if row[0] == " " and row[-1] == " " and row.strip() == "." or (row[0] == " " and row[-1] == " " and "." in row[:6] and y == 9))
ORDER = ("blinky", "pinky", "inky", "clyde")
RANDOM_MAZE_FROM = 3                                 # level 1 and 2 are the classic maze, every level from here on has a random one (pacman_maze.py)
SCATTER = {"blinky": (MAZE_W - 2, -2), "pinky": (1, -2), "inky": (MAZE_W - 1, MAZE_H + 1), "clyde": (0, MAZE_H + 1)}


class Pacman:
    SPEED, GHOST_SPEED, FRIGHT_SPEED, EYES_SPEED = 5.2, 4.6, 3.0, 9.0
    LEVEL_SPEEDUP = 0.005                           # every level the ghosts are this much faster (times their speed), on top of the old +5 % per level up to level 7
    MOODS = ("direct", "ambush", "flank", "wander")  # what a ghost is up to while it chases (it changes its mind every few seconds)
    FRIGHT_S = 6.0
    FREEZE_S = 0.5                                  # the whole game stops this long when a big dot or a ghost is eaten
    FRUIT_CELL = (9, 11)
    FRUITS = (("cherry", 100), ("strawberry", 300), ("orange", 500), ("apple", 700), ("melon", 1000), ("galaxian", 2000), ("bell", 3000), ("key", 5000))
    FRUIT_AT = (70, 170)                            # a fruit shows up after this many dots were eaten
    FRUIT_S = 9.0

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.score = 0
        self.lives = 3
        self.level = 1
        self.over = False
        self.won = False
        self.cheat_freeze = False                # the arcade's cheat button: the ghosts stand still and cannot hurt Pac-Man
        self.set_maze()
        self.parse()
        self.reset_actors()

    def set_maze(self):
        """The maze of this level: the classic one for the first levels, a random one (with a working tunnel) after that."""
        if self.level >= RANDOM_MAZE_FROM:
            from toolbox_app import pacman_maze
            m = pacman_maze.random_maze(self.rng)
            self.maze, self.axis, self.lines = m["rows"], m["axis"], tuple(m["lines"])
        else:
            self.maze, self.axis, self.lines = MAZE, "h", TUNNEL_ROWS

    def parse(self):
        self.walls, self.door = set(), set()
        self.pellets, self.power = set(), set()
        self.house = []
        self.start = (9, 15)
        for y, row in enumerate(self.maze):
            for x, ch in enumerate(row):
                if ch == "#":
                    self.walls.add((x, y))
                elif ch == "-":
                    self.door.add((x, y))
                elif ch == ".":
                    self.pellets.add((x, y))
                elif ch == "o":
                    self.power.add((x, y))
                elif ch == "G":
                    self.house.append((x, y))
                elif ch == "P":
                    self.start = (x, y)
        self.total = len(self.pellets) + len(self.power)
        self.fruit_at = (self.FRUIT_AT[0], min(self.FRUIT_AT[1], self.total - 8))      # a smaller maze still shows its second fruit
        self.eaten = 0
        self.fruit = None                               # {"name", "points", "left"} while a fruit waits in the middle
        self.fruits_shown = 0
        self.freeze = 0.0
        self.popups = []                                # [{"x", "y", "text", "age"}]: the little score texts

    def fruit_kind(self):
        return self.FRUITS[min(len(self.FRUITS) - 1, self.level - 1)]

    def popup(self, x, y, points):
        self.popups.append({"x": float(x), "y": float(y), "text": str(points), "age": 0.0})

    def reset_actors(self):
        self.pac = {"x": float(self.start[0]), "y": float(self.start[1]), "dir": None}
        self.want = None
        self.mouth = 0.0
        door = next(iter(self.door))
        self.door_cell = door
        self.ghosts = []
        for i, name in enumerate(ORDER):
            hx, hy = (door[0], door[1] - 1) if i == 0 else self.house[(i - 1) % len(self.house)]
            self.ghosts.append({"name": name, "x": float(hx), "y": float(hy), "dir": "L" if i == 0 else "U", "mode": "house" if i else "scatter",
                                "release": 0.0 if i == 0 else 2.5 * i, "eaten_combo": 0,
                                "mood": self.rng.choice(self.MOODS), "mood_left": self.rng.uniform(3.0, 7.0), "way": None})
        self.fright = 0.0
        self.mode_clock = 0.0
        self.schedule = self.new_schedule()
        self.combo = 0
        self.dead_timer = 0.0
        self.ready = 1.5

    # ---- cells
    def open(self, cx, cy, ghost=None):
        if self.axis == "h":
            if cy in self.lines and (cx < 0 or cx >= MAZE_W):
                return True
        elif cx in self.lines and (cy < 0 or cy >= MAZE_H):
            return True
        if not (0 <= cx < MAZE_W and 0 <= cy < MAZE_H):
            return False
        if (cx, cy) in self.walls:
            return False
        if (cx, cy) in self.door:
            return ghost is not None and ghost["mode"] in ("house", "leaving", "eyes")
        return True

    def wrap(self, e):
        if e["x"] < -0.5:
            e["x"] += MAZE_W
        elif e["x"] > MAZE_W - 0.5:
            e["x"] -= MAZE_W
        if e["y"] < -0.5:
            e["y"] += MAZE_H
        elif e["y"] > MAZE_H - 0.5:
            e["y"] -= MAZE_H

    # ---- movement of one actor
    def advance(self, e, dist, chooser, ghost=None):
        while dist > 1e-9:
            cx, cy = round(e["x"]), round(e["y"])
            at = abs(e["x"] - cx) < 1e-6 and abs(e["y"] - cy) < 1e-6
            if at:
                e["x"], e["y"] = float(cx), float(cy)
                if cx < 0:
                    cx += MAZE_W
                    e["x"] = float(cx)
                elif cx >= MAZE_W:
                    cx -= MAZE_W
                    e["x"] = float(cx)
                if cy < 0:
                    cy += MAZE_H
                    e["y"] = float(cy)
                elif cy >= MAZE_H:
                    cy -= MAZE_H
                    e["y"] = float(cy)
                e["dir"] = chooser(e, cx, cy)
                if e["dir"] is None:
                    return
                dx, dy = DIRS[e["dir"]]
                if not self.open(cx + dx, cy + dy, ghost):
                    e["dir"] = None
                    return
                dist_to = 1.0
            else:
                dx, dy = DIRS[e["dir"]]
                nx = e["x"] + dx
                ny = e["y"] + dy
                tx = math.ceil(e["x"] - 1e-9) if dx > 0 else math.floor(e["x"] + 1e-9) if dx < 0 else e["x"]
                ty = math.ceil(e["y"] - 1e-9) if dy > 0 else math.floor(e["y"] + 1e-9) if dy < 0 else e["y"]
                dist_to = abs(tx - e["x"]) + abs(ty - e["y"])
            dx, dy = DIRS[e["dir"]]
            s = min(dist, dist_to)
            e["x"] += dx * s
            e["y"] += dy * s
            dist -= s
            self.wrap(e)
            if dist_to - s < 1e-9:
                e["x"], e["y"] = float(round(e["x"])), float(round(e["y"]))

    def pac_chooser(self, e, cx, cy):
        for d in (self.want, e["dir"]):
            if d is None:
                continue
            dx, dy = DIRS[d]
            if self.open(cx + dx, cy + dy):
                return d
        return None

    def steer(self, d):
        """The player asked to go L / R / U / D. Turning back works at once, even between two cells."""
        self.want = d
        p = self.pac
        if p["dir"] and d == OPPOSITE[p["dir"]]:
            p["dir"] = d
        elif p["dir"] is None:
            cx, cy = round(p["x"]), round(p["y"])
            dx, dy = DIRS[d]
            if self.open(cx + dx, cy + dy):
                p["dir"] = d

    # ---- the ghosts
    # The classic ghosts walk the same corner-to-corner loop in "scatter" and then all home in on Pac-Man at once, which makes them easy to
    # read. These are less predictable: the phases between scattering and chasing have random lengths, a scattering ghost wanders to random
    # places (not its corner), a chasing ghost keeps changing its mind (head for Pac-Man / cut him off / come at him from the other side /
    # wander off for a few seconds), and now and then it takes a random turn at a crossing.
    def new_schedule(self):
        """The ends of the scatter / chase phases, in seconds: [(end time, "scatter" or "chase"), ...] (random, a bit more chasing every level)."""
        t, out = 0.0, []
        shorter = max(0.5, 1.0 - 0.05 * (self.level - 1))
        for _ in range(40):
            t += self.rng.uniform(3.5, 7.5) * shorter
            out.append((t, "scatter"))
            t += self.rng.uniform(12.0, 24.0) + 0.8 * min(10, self.level - 1)
            out.append((t, "chase"))
        return out

    def floor_cells(self):
        if getattr(self, "_floor", None) is None or self._floor_for is not self.maze:
            self._floor = [c for c in ((x, y) for y in range(MAZE_H) for x in range(MAZE_W)) if c not in self.walls and c not in self.door
                           and not (6 <= c[0] <= 12 and 8 <= c[1] <= 10)]
            self._floor_for = self.maze
        return self._floor

    def pick_way(self, g):
        """A random place for a ghost to walk to (when it is scattering or wandering)."""
        g["way"] = self.rng.choice(self.floor_cells())
        g["way_left"] = self.rng.uniform(4.0, 8.0)
        return g["way"]

    def new_mood(self, g):
        w = {"blinky": (5, 1.5, 1.5, 2), "pinky": (2.5, 4, 1.5, 2), "inky": (2, 2, 4, 2), "clyde": (3, 1.5, 2, 3.5)}[g["name"]]
        wander = max(0.8, w[3] - 0.1 * (self.level - 1))
        g["mood"] = self.rng.choices(self.MOODS, weights=(w[0], w[1], w[2], wander))[0]
        g["mood_left"] = self.rng.uniform(2.0, 4.0) if g["mood"] == "wander" else self.rng.uniform(3.0, 7.0)
        g["ahead"] = self.rng.randint(3, 6)
        if g["mood"] == "wander":
            self.pick_way(g)

    def wander_target(self, g):
        way = g.get("way")
        if way is None or g.get("way_left", 0) <= 0 or math.hypot(way[0] - g["x"], way[1] - g["y"]) < 1.5:
            way = self.pick_way(g)
        return way

    def ghost_target(self, g):
        px, py = self.pac["x"], self.pac["y"]
        pd = self.pac["dir"] or "L"
        mode = g["mode"]
        if mode == "eyes":
            return self.door_cell[0], self.door_cell[1] - 1
        if mode == "leaving":
            return self.door_cell[0], self.door_cell[1] - 1
        if mode == "scatter":
            return self.wander_target(g)
        name, mood = g["name"], g.get("mood", "direct")
        if mood == "wander":
            return self.wander_target(g)
        if name == "clyde" and mood == "direct" and math.hypot(px - g["x"], py - g["y"]) <= 8:
            return self.wander_target(g)                  # the shy one: too close to Pac-Man, so it looks away for a moment
        if mood == "ambush":
            dx, dy = DIRS[pd]
            n = g.get("ahead", 4)
            return px + dx * n, py + dy * n
        if mood == "flank":
            b = self.ghosts[0] if name != "blinky" else g
            dx, dy = DIRS[pd]
            ax, ay = px + dx * 2, py + dy * 2
            return ax + (ax - b["x"]), ay + (ay - b["y"])
        return px, py

    def ghost_chooser(self, g):
        def choose(e, cx, cy):
            options = []
            for d, (dx, dy) in DIRS.items():
                if e["dir"] and d == OPPOSITE[e["dir"]] and not g.get("turn_back"):
                    continue
                if self.open(cx + dx, cy + dy, g):
                    options.append(d)
            g["turn_back"] = False
            if g["mode"] == "leaving" and (cx, cy) == (self.door_cell[0], self.door_cell[1] - 1):
                g["mode"] = self.base_mode()
            if g["mode"] == "eyes" and (cx, cy) == (self.door_cell[0], self.door_cell[1] - 1):
                g["mode"] = "house"
                g["release"] = 1.0
                options = [d for d in options if d == "D"] or options
            if not options:
                options = [OPPOSITE[e["dir"]]] if e["dir"] else []
                if not options:
                    return None
            if g["mode"] == "fright":
                return self.rng.choice(options)
            if len(options) > 1 and g["mode"] in ("scatter", "chase") and self.rng.random() < self.RANDOM_TURN + 0.01 * min(8, self.level - 1):
                return self.rng.choice(options)               # now and then a ghost simply takes any turn
            tx, ty = self.ghost_target(g)
            return min(options, key=lambda d: ((cx + DIRS[d][0] - tx) ** 2 + (cy + DIRS[d][1] - ty) ** 2, self.rng.random()))
        return choose

    RANDOM_TURN = 0.08

    def base_mode(self):
        for end, mode in self.schedule:
            if self.mode_clock < end:
                return mode
        return "chase"

    # ---- a step
    def step(self, dt):
        """Advance dt seconds. Returns events: 'pellet', 'power', 'ghost', 'died', 'over', 'cleared'."""
        events = []
        if self.over or self.won:
            return events
        dt = min(dt, 0.05)
        for pop in self.popups[:]:
            pop["age"] += dt
            if pop["age"] > 1.1:
                self.popups.remove(pop)
        if self.freeze > 0:                              # the little pause that makes a big dot or a ghost feel like something
            self.freeze = max(0.0, self.freeze - dt)
            return events
        if self.dead_timer > 0:
            self.dead_timer -= dt
            if self.dead_timer <= 0:
                if self.lives <= 0:
                    self.over = True
                    events.append("over")
                else:
                    self.reset_actors()
            return events
        if self.ready > 0:
            self.ready -= dt
            return events
        speed_up = 1.0 + 0.05 * min(6, self.level - 1) + self.LEVEL_SPEEDUP * (self.level - 1)
        self.mode_clock += dt
        base = self.base_mode()
        if self.fright > 0:
            self.fright = max(0.0, self.fright - dt)
            if self.fright == 0.0:
                self.combo = 0
        self.advance(self.pac, self.SPEED * dt, self.pac_chooser)
        if self.pac["dir"]:
            self.mouth = (self.mouth + dt * 7) % 1.0
        cell = (round(self.pac["x"]), round(self.pac["y"]))
        if abs(self.pac["x"] - cell[0]) < 0.45 and abs(self.pac["y"] - cell[1]) < 0.45:
            if cell in self.pellets:
                self.pellets.discard(cell)
                self.score += 10
                self.eaten += 1
                events.append("pellet")
            elif cell in self.power:
                self.power.discard(cell)
                self.score += 50
                self.eaten += 1
                self.popup(cell[0], cell[1], 50)
                self.freeze = self.FREEZE_S
                self.fright = self.FRIGHT_S
                self.combo = 0
                for g in self.ghosts:
                    if g["mode"] in ("scatter", "chase", "fright"):
                        g["mode"] = "fright"
                        g["turn_back"] = True
                events.append("power")
            if self.fruit is not None and math.hypot(self.pac["x"] - self.FRUIT_CELL[0], self.pac["y"] - self.FRUIT_CELL[1]) < 0.6:
                self.score += self.fruit["points"]
                self.popup(self.FRUIT_CELL[0], self.FRUIT_CELL[1], self.fruit["points"])
                self.fruit = None
                events.append("fruit")
        if self.fruit is not None:
            self.fruit["left"] -= dt
            if self.fruit["left"] <= 0:
                self.fruit = None
        elif self.fruits_shown < len(self.fruit_at) and self.eaten >= self.fruit_at[self.fruits_shown]:
            name, points = self.fruit_kind()
            self.fruit = {"name": name, "points": points, "left": self.FRUIT_S}
            self.fruits_shown += 1
        for g in self.ghosts:
            if g["mode"] == "house":
                g["release"] -= dt
                g["y"] += math.sin(self.mode_clock * 6 + ORDER.index(g["name"])) * dt * 0.8
                g["y"] = max(self.house[0][1] - 0.4, min(self.house[0][1] + 0.4, g["y"]))
                if g["release"] <= 0:
                    g["x"], g["y"], g["dir"] = float(self.door_cell[0]), float(self.house[0][1]), "U"
                    g["mode"] = "leaving"
                continue
            if self.cheat_freeze:
                continue
            if g["mode"] in ("scatter", "chase") and g["mode"] != base:
                g["mode"] = base
                g["turn_back"] = True
            if g["mode"] == "fright" and self.fright <= 0:
                g["mode"] = base
            sp = {"fright": self.FRIGHT_SPEED, "eyes": self.EYES_SPEED}.get(g["mode"], self.GHOST_SPEED * speed_up)
            if self.in_tunnel(g):
                sp *= 0.6
            g["mood_left"] = g.get("mood_left", 0) - dt
            g["way_left"] = g.get("way_left", 0) - dt
            if g["mood_left"] <= 0:
                self.new_mood(g)
            self.advance(g, sp * dt, self.ghost_chooser(g), g)
        # meetings
        for g in self.ghosts:
            if g["mode"] in ("house", "eyes"):
                continue
            if self.cheat_freeze and g["mode"] != "fright":
                continue
            if math.hypot(g["x"] - self.pac["x"], g["y"] - self.pac["y"]) < 0.55:
                if g["mode"] == "fright":
                    self.combo += 1
                    pts = 200 * (2 ** (self.combo - 1))
                    self.score += pts
                    self.popup(g["x"], g["y"], pts)
                    self.freeze = self.FREEZE_S
                    g["mode"] = "eyes"
                    events.append("ghost")
                else:
                    self.lives -= 1
                    self.dead_timer = 1.6
                    events.append("died")
                    break
        if not self.pellets and not self.power:
            self.won = True
            events.append("cleared")
        return events

    def next_level(self):
        self.level += 1
        lives, score, level = self.lives, self.score, self.level
        self.set_maze()
        self.parse()
        self.reset_actors()
        self.lives, self.score, self.level, self.won = lives, score, level, False

    def in_tunnel(self, g):
        """Is this actor in a tunnel mouth (ghosts slow down there)?"""
        if self.axis == "h":
            return round(g["y"]) in self.lines and (g["x"] < 3 or g["x"] > MAZE_W - 4)
        return round(g["x"]) in self.lines and (g["y"] < 3 or g["y"] > MAZE_H - 4)


def cell_in_tunnel(g):
    return round(g["y"]) in TUNNEL_ROWS and (g["x"] < 3 or g["x"] > MAZE_W - 4)


# ============================================================================================ Pinball
class Pinball:
    """A small space table: six bumpers, three rollover lanes at the top, two slingshots above the flippers and two side lanes, and a plunger
    lane on the right: the ball waits on the plunger, you hold it back and let it go."""
    W, H = 330.0, 520.0
    R = 7.0
    GRAVITY = 820.0
    MAX_SPEED = 1000.0
    BUMPERS = ((105.0, 150.0, 17.0), (195.0, 150.0, 17.0), (150.0, 215.0, 17.0),
               (150.0, 92.0, 12.0), (62.0, 232.0, 11.0), (238.0, 232.0, 11.0))
    FLIP_LEN = 40.0
    PIV_L, PIV_R = (108.0, 470.0), (192.0, 470.0)
    REST, UP = math.radians(36), math.radians(-30)             # flipper angles below / above the horizontal
    FLIP_SPEED = math.radians(900)
    PLUNGER = (306.0, 466.0)                                   # where the ball waits (x, y)
    PULL = 12.0                                                # how far the plunger goes back
    CHARGE_S = 0.9                                             # holding it for this long is full power
    WALLS = (((10, 20), (10, 400)),                                          # the left side
             ((10, 20), (60, 6)), ((60, 6), (240, 6)), ((240, 6), (296, 8)),  # the top
             ((296, 8), (316, 20)), ((316, 20), (322, 40)), ((322, 40), (322, 490)),   # round the top of the plunger lane and down its outer side
             ((290, 490), (322, 490)),                                        # the floor of the plunger lane
             ((10, 400), (108, 470)))                                         # the slope into the left flipper
    GUIDES = (((290, 90), (290, 400)), ((290, 400), (290, 490)),            # the wall between the table and the plunger lane
              ((290, 400), (192, 470)),                                       # the slope into the right flipper
              ((34, 335), (34, 385)), ((34, 385), (94, 428)),                   # the left side lane
              ((266, 335), (266, 385)), ((266, 385), (206, 428)),               # the right side lane
              ((122, 24), (122, 52)), ((178, 24), (178, 52)),                   # the posts between the top lanes
              ((70, 24), (70, 52)), ((230, 24), (230, 52)))                     # (the ball can touch these from both sides)
    GATE = ((290, 14), (290, 90))                                           # shuts behind the ball once it is on the table
    SLINGS = (((52, 318), (92, 396)), ((248, 318), (208, 396)))              # the kickers: their long edge pushes the ball away
    SLING_BODY = (((52, 318), (52, 380)), ((52, 380), (92, 396)), ((248, 318), (248, 380)), ((248, 380), (208, 396)))
    LANES = ((70, 122), (122, 178), (178, 230))                              # x range of the three rollover lanes at the top
    LANE_Y = 44.0

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.score = 0
        self.balls_left = 3
        self.over = False
        self.left_up = self.right_up = False
        self.la, self.ra = self.REST, self.REST
        self.ball = None
        self.flash = {}
        self.lanes = [False, False, False]                      # which rollover lanes are lit
        self.sling_flash = {}
        self.pull = False                                       # the plunger is held back
        self.saver = False                                      # the arcade's cheat button: the ball cannot drain
        self.serve()

    def serve(self):
        """A new ball: it waits on the plunger."""
        x, y = self.PLUNGER
        self.ball = {"x": x, "y": y, "vx": 0.0, "vy": 0.0}
        self.waiting = True
        self.plunger = 0.0                                      # 0 .. 1: how far the plunger is pulled back
        self.gate = False
        self.stuck = 0.0

    def flipper_seg(self, side):
        if side == "L":
            px, py = self.PIV_L
            a = self.la
            return (px, py), (px + math.cos(a) * self.FLIP_LEN, py + math.sin(a) * self.FLIP_LEN)
        px, py = self.PIV_R
        a = self.ra
        return (px, py), (px - math.cos(a) * self.FLIP_LEN, py + math.sin(a) * self.FLIP_LEN)

    def step(self, dt):
        """Advance dt seconds (cut into small steps inside). Returns events: 'bumper', 'lost', 'over', 'flip'."""
        events = []
        if self.over:
            return events
        dt = min(dt, 0.05)
        if self.ball is not None and self.waiting:
            self._plunger(dt, events)
        n = max(1, int(math.ceil(dt / 0.002)))
        h = dt / n
        for _ in range(n):
            self._flippers(h)
            if self.ball is not None and not self.waiting:
                self._ball(h, events)
        for table in (self.flash, self.sling_flash):
            for k in list(table):
                table[k] -= dt
                if table[k] <= 0:
                    del table[k]
        return events

    def _plunger(self, dt, events):
        """Holding it pulls the plunger back, letting go throws the ball up the lane (a small pull only makes the ball hop)."""
        b = self.ball
        if self.pull:
            self.plunger = min(1.0, self.plunger + dt / self.CHARGE_S)
        elif self.plunger > 0.0:
            power = self.plunger
            self.plunger = 0.0
            self.waiting = False
            b["vx"], b["vy"] = 0.0, -(480.0 + 520.0 * power)
            events.append("launch")
            return
        b["x"], b["y"] = self.PLUNGER[0], self.PLUNGER[1] + self.PULL * self.plunger

    def launch_speed(self):
        return 480.0 + 520.0 * self.plunger

    def _flippers(self, h):
        self.lw = self.rw = 0.0
        for side in "LR":
            up = self.left_up if side == "L" else self.right_up
            a = self.la if side == "L" else self.ra
            target = self.UP if up else self.REST
            if abs(target - a) < 1e-9:
                continue
            step = self.FLIP_SPEED * h
            new = min(target, a + step) if target > a else max(target, a - step)
            w = (new - a) / h
            if side == "L":
                self.la, self.lw = new, w
            else:
                self.ra, self.rw = new, w

    def _ball(self, h, events):
        b = self.ball
        b["vy"] += self.GRAVITY * h
        speed = math.hypot(b["vx"], b["vy"])
        if speed > self.MAX_SPEED:
            b["vx"], b["vy"] = b["vx"] * self.MAX_SPEED / speed, b["vy"] * self.MAX_SPEED / speed
        b["x"] += b["vx"] * h
        b["y"] += b["vy"] * h
        for (a, c) in self.WALLS:
            self._segment(a, c, 0.0, None, 0.5, inside=(self.W / 2, 250.0))
        if not self.gate and b["x"] < self.GATE[0][0] - self.R - 2 and b["y"] < self.GATE[1][1] + 8:
            self.gate = True                                                      # the ball is on the table: the gate behind it shuts
        for (a, c) in self.GUIDES + self.SLING_BODY + ((self.GATE,) if self.gate else ()):
            self._segment(a, c, 0.0, None, 0.5)
        for i, (a, c) in enumerate(self.SLINGS):
            if self._segment(a, c, 0.0, None, 0.5):
                nx, ny = self._normal
                b["vx"] += nx * 230.0
                b["vy"] += ny * 230.0
                self.score += 10
                self.sling_flash[i] = 0.12
                events.append("sling")
        if b["y"] < self.LANE_Y:                                                  # rolling over the lanes at the top
            for i, (x0, x1) in enumerate(self.LANES):
                if x0 < b["x"] < x1 and not self.lanes[i]:
                    self.lanes[i] = True
                    self.score += 50
                    events.append("lane")
                    if all(self.lanes):
                        self.score += 1000
                        self.lanes = [False, False, False]
                        events.append("lanes")
        for side in "LR":
            a, c = self.flipper_seg(side)
            w = (self.lw if side == "L" else self.rw)
            piv = self.PIV_L if side == "L" else self.PIV_R
            if self._segment(a, c, w if side == "L" else -w, piv, 0.35):
                events.append("flip")
        for i, (bx, by, br) in enumerate(self.BUMPERS):
            dx, dy = b["x"] - bx, b["y"] - by
            d = math.hypot(dx, dy)
            if d < br + self.R:
                d = d or 0.001
                nx, ny = dx / d, dy / d
                b["x"], b["y"] = bx + nx * (br + self.R + 0.1), by + ny * (br + self.R + 0.1)
                vn = b["vx"] * nx + b["vy"] * ny
                if vn < 0:
                    b["vx"] -= 2 * vn * nx
                    b["vy"] -= 2 * vn * ny
                kick = 330.0
                b["vx"] += nx * kick * 0.5
                b["vy"] += ny * kick * 0.5
                self.score += 100 if br > 12 else 150
                self.flash[i] = 0.15
                events.append("bumper")
        if self.saver and b["y"] > 488.0 and 12 < b["x"] < 288:                     # the arcade's cheat button: the floor is shut, the ball bounces back
            b["y"] = 484.0
            b["vy"] = -abs(b["vy"]) * 0.9 - 260.0
            events.append("flip")
        elif b["y"] > 492.0 or b["x"] < -30 or b["x"] > self.W + 30:                 # below the flippers: gone
            self.ball = None
            self.balls_left -= 1
            events.append("lost")
            if self.balls_left <= 0:
                self.over = True
                events.append("over")
            else:
                self.serve()
        elif b["x"] > self.GATE[0][0] and b["y"] > self.PLUNGER[1] and abs(b["vx"]) + abs(b["vy"]) < 40:
            self.waiting = True                                                   # it fell back down the lane: back on the plunger
            self.plunger = 0.0
            b["x"], b["y"], b["vx"], b["vy"] = self.PLUNGER[0], self.PLUNGER[1], 0.0, 0.0
        else:
            if abs(b["vx"]) + abs(b["vy"]) < 8 and b["y"] < 460 and b["x"] < self.GATE[0][0]:
                self.stuck += h
                if self.stuck > 1.5:
                    b["vx"] += self.rng.uniform(-80, 80)
                    self.stuck = 0.0
            else:
                self.stuck = 0.0

    def _segment(self, a, c, omega, pivot, bounce, inside=None):
        """Push the ball out of the line a-c and bounce it. omega: how fast the line turns (rad/s) around `pivot`."""
        b = self.ball
        ax, ay = a
        cx, cy = c
        sx, sy = cx - ax, cy - ay
        ln2 = sx * sx + sy * sy
        raw = ((b["x"] - ax) * sx + (b["y"] - ay) * sy) / ln2
        if inside is not None and 0.0 <= raw <= 1.0:              # a wall: a ball that got to its far side is put back
            m = math.sqrt(ln2)
            px, py = -sy / m, sx / m
            if px * (inside[0] - ax) + py * (inside[1] - ay) < 0:
                px, py = -px, -py
            sd = (b["x"] - ax) * px + (b["y"] - ay) * py
            if sd < 0:
                b["x"] += px * (self.R - sd + 0.05)
                b["y"] += py * (self.R - sd + 0.05)
                self._normal = (px, py)
                vn = b["vx"] * px + b["vy"] * py
                if vn < 0:
                    b["vx"] -= (1 + bounce) * vn * px
                    b["vy"] -= (1 + bounce) * vn * py
                return True
        t = max(0.0, min(1.0, raw))
        qx, qy = ax + sx * t, ay + sy * t
        dx, dy = b["x"] - qx, b["y"] - qy
        d = math.hypot(dx, dy)
        if d >= self.R:
            return False
        if d < 1e-6:
            nx, ny = -sy, sx
            m = math.hypot(nx, ny)
            nx, ny = nx / m, ny / m
        else:
            nx, ny = dx / d, dy / d
        b["x"], b["y"] = qx + nx * (self.R + 0.05), qy + ny * (self.R + 0.05)
        self._normal = (nx, ny)
        wx = wy = 0.0
        if omega and pivot is not None:
            rx, ry = qx - pivot[0], qy - pivot[1]
            wx, wy = -omega * ry, omega * rx
        rvx, rvy = b["vx"] - wx, b["vy"] - wy
        vn = rvx * nx + rvy * ny
        if vn < 0:
            rvx -= (1 + bounce) * vn * nx
            rvy -= (1 + bounce) * vn * ny
            b["vx"], b["vy"] = rvx + wx, rvy + wy
        return True


# ============================================================================================ Solitaire (Klondike)
SUITS = "SHCD"                                    # spades, hearts, clubs, diamonds: a card is a number 0-51, suit = n // 13, rank = n % 13 (0 = ace)
RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")


def card_rank(n):
    return n % 13


def card_suit(n):
    return n // 13


def card_red(n):
    return (n // 13) in (1, 3)


def card_name(n):
    return RANKS[n % 13] + SUITS[n // 13]


class Solitaire:
    """Klondike: seven columns (the top card of each face up), a stock, a waste and four foundations (one per suit, built up from the ace).
    Places are written ("w",) the waste, ("t", column, index) a card in a column (everything under it comes along), ("f", suit) a foundation,
    ("s",) the stock."""
    COLS = 7

    def __init__(self, seed=None, draw_n=1, rng=None, deal_seed=None):
        self.rng = rng or random.Random(seed)
        self.draw_n = 3 if draw_n == 3 else 1
        self.history = []
        self.deal_seed = None
        self.new_game(deal_seed=deal_seed)

    # ---- dealing
    def new_game(self, draw_n=None, deal_seed=None):
        """Deal. With deal_seed the deal is decided by that number alone (cards_engine.det_shuffle): the seeds in cards_seeds.py are the ones
        that a solver has won; without it the deal is random."""
        if draw_n is not None:
            self.draw_n = 3 if draw_n == 3 else 1
        deck = list(range(52))
        self.deal_seed = deal_seed
        if deal_seed is None:
            self.rng.shuffle(deck)
        else:
            from toolbox_app.cards_engine import det_shuffle
            deck = det_shuffle(deck, deal_seed)
        self.tab = []
        self.hidden = []
        for c in range(self.COLS):
            self.tab.append([deck.pop() for _ in range(c + 1)])
            self.hidden.append(c)
        self.stock = deck                                  # the top is the last one
        self.waste = []
        self.found = [[], [], [], []]
        self.score = 0
        self.moves = 0
        self.recycles = 0
        self.history = []

    # ---- the rules
    def can_found(self, n):
        return len(self.found[card_suit(n)]) == card_rank(n)

    def can_tab(self, n, col):
        pile = self.tab[col]
        if not pile:
            return card_rank(n) == 12
        top = pile[-1]
        return card_red(top) != card_red(n) and card_rank(top) == card_rank(n) + 1

    def face_up(self, col, idx):
        return 0 <= col < self.COLS and self.hidden[col] <= idx < len(self.tab[col])

    def lift(self, src):
        """The cards that would come along from src (a list, the first one is the one pointed at), or [] when it cannot be picked up."""
        kind = src[0]
        if kind == "w":
            return self.waste[-1:]
        if kind == "f":
            pile = self.found[src[1]]
            return pile[-1:]
        if kind == "t":
            col, idx = src[1], src[2]
            return self.tab[col][idx:] if self.face_up(col, idx) else []
        return []

    def won(self):
        return all(len(p) == 13 for p in self.found)

    def can_move(self, src, dst):
        cards = self.lift(src)
        if not cards:
            return False
        first = cards[0]
        if dst[0] == "f":
            return len(cards) == 1 and card_suit(first) == dst[1] and self.can_found(first) and src[0] != "f"
        if dst[0] == "t":
            if src[0] == "t" and src[1] == dst[1]:
                return False
            return self.can_tab(first, dst[1])
        return False

    # ---- doing things
    def _snap(self):
        return ([p[:] for p in self.tab], self.hidden[:], self.stock[:], self.waste[:], [p[:] for p in self.found], self.score, self.moves, self.recycles)

    def _push(self):
        self.history.append(self._snap())
        del self.history[:-300]

    def undo(self):
        if not self.history:
            return False
        self.tab, self.hidden, self.stock, self.waste, self.found, self.score, self.moves, self.recycles = self.history.pop()
        return True

    def draw(self):
        """Turn over from the stock (the waste goes back under it when the stock is empty). Returns "draw", "recycle" or None."""
        if not self.stock and not self.waste:
            return None
        self._push()
        self.moves += 1
        if self.stock:
            for _ in range(min(self.draw_n, len(self.stock))):
                self.waste.append(self.stock.pop())
            return "draw"
        self.stock = self.waste[::-1]
        self.waste = []
        self.recycles += 1
        if self.draw_n == 1:
            self.score = max(0, self.score - 100)
        elif self.recycles > 3:
            self.score = max(0, self.score - 20)
        return "recycle"

    def move(self, src, dst):
        """Move what is at src onto dst. Returns "found", "tab" or "flip" (a card was turned face up as well), or None when it is not allowed."""
        if not self.can_move(src, dst):
            return None
        self._push()
        cards = self.lift(src)
        gain = 0
        if src[0] == "w":
            self.waste.pop()
        elif src[0] == "f":
            self.found[src[1]].pop()
            gain -= 15
        else:
            col = src[1]
            del self.tab[col][src[2]:]
        flipped = False
        if dst[0] == "f":
            self.found[dst[1]].extend(cards)
            gain += 10
        else:
            self.tab[dst[1]].extend(cards)
            if src[0] == "w":
                gain += 5
        if src[0] == "t":
            col = src[1]
            if self.tab[col] and self.hidden[col] >= len(self.tab[col]):
                self.hidden[col] = len(self.tab[col]) - 1                # the card that is now on top turns face up
                gain += 5
                flipped = True
        self.score = max(0, self.score + gain)
        self.moves += 1
        return "flip" if flipped else ("found" if dst[0] == "f" else "tab")

    def to_found(self, src):
        """Send a card to its foundation if it fits. Returns what move() returns."""
        cards = self.lift(src)
        if len(cards) != 1 or src[0] == "f":
            return None
        return self.move(src, ("f", card_suit(cards[0])))

    def bottom_sources(self):
        """The cards that could go up to a foundation: the waste and the last card of each column."""
        out = [("w",)] if self.waste else []
        for c in range(self.COLS):
            if self.tab[c]:
                out.append(("t", c, len(self.tab[c]) - 1))
        return out

    def can_finish(self):
        """True when nothing is face down and the stock and waste are empty (or just have to be played): the rest is routine."""
        return not self.won() and not self.stock and not self.waste and all(self.hidden[c] == 0 for c in range(self.COLS))

    def finish_step(self):
        """One move of the automatic finish. Returns the move's result or None when nothing could go up."""
        for src in self.bottom_sources():
            if self.to_found(src):
                return src
        return None

    def hint(self):
        """A sensible move as (src, dst), (("s",), None) for 'turn over the stock', or None when nothing is left."""
        for src in self.bottom_sources():                                   # up to a foundation first
            cards = self.lift(src)
            if cards and self.can_found(cards[0]):
                return src, ("f", card_suit(cards[0]))
        for c in range(self.COLS):                                           # a move inside the columns that turns a card over (or empties a column)
            i = self.hidden[c]
            if i >= len(self.tab[c]):
                continue
            for d in range(self.COLS):
                if d != c and self.can_tab(self.tab[c][i], d) and (self.tab[d] or self.hidden[c] > 0):
                    return ("t", c, i), ("t", d)
        for d in range(self.COLS):                                           # the waste onto a column
            if self.waste and self.can_tab(self.waste[-1], d):
                return ("w",), ("t", d)
        if self.stock or self.waste:
            return ("s",), None
        return None

    def stuck(self):
        """No move left at all (and turning over the stock again would not help): a lost game, as far as this can tell."""
        if self.won():
            return False
        if self.stock:
            return False
        for src in self.bottom_sources():
            cards = self.lift(src)
            if cards and self.can_found(cards[0]):
                return False
        for c in range(self.COLS):
            for i in range(self.hidden[c], len(self.tab[c])):
                for d in range(self.COLS):
                    if d != c and self.can_tab(self.tab[c][i], d) and not (not self.tab[d] and i == 0):
                        return False
        # the waste can still be played if any of its cards could go somewhere (cycle through it)
        for n in self.waste:
            if self.can_found(n) or any(self.can_tab(n, d) for d in range(self.COLS)):
                return False
        return True

    # ---- keeping the game
    def state(self):
        return {"tab": [p[:] for p in self.tab], "hidden": self.hidden[:], "stock": self.stock[:], "waste": self.waste[:],
                "found": [p[:] for p in self.found], "score": self.score, "moves": self.moves, "recycles": self.recycles, "draw_n": self.draw_n,
                "deal_seed": self.deal_seed}

    def load(self, st):
        """Pick up a saved game. Returns False (changing nothing) when the data is not a whole deck."""
        try:
            tab = [[int(n) for n in p] for p in st["tab"]]
            hidden = [int(n) for n in st["hidden"]]
            stock = [int(n) for n in st["stock"]]
            waste = [int(n) for n in st["waste"]]
            found = [[int(n) for n in p] for p in st["found"]]
            if len(tab) != self.COLS or len(hidden) != self.COLS or len(found) != 4:
                return False
            every = sorted([n for p in tab for n in p] + stock + waste + [n for p in found for n in p])
            if every != list(range(52)):
                return False
            for c in range(self.COLS):
                if not 0 <= hidden[c] <= max(0, len(tab[c]) - 1) and tab[c]:
                    return False
                if not tab[c]:
                    hidden[c] = 0
            for s, p in enumerate(found):
                if any(card_suit(n) != s or card_rank(n) != i for i, n in enumerate(p)):
                    return False
            self.tab, self.hidden, self.stock, self.waste, self.found = tab, hidden, stock, waste, found
            self.score = max(0, int(st.get("score", 0)))
            self.moves = max(0, int(st.get("moves", 0)))
            self.recycles = max(0, int(st.get("recycles", 0)))
            self.draw_n = 3 if st.get("draw_n") == 3 else 1
            self.deal_seed = st.get("deal_seed") if isinstance(st.get("deal_seed"), int) else None
            self.history = []
            return True
        except (KeyError, TypeError, ValueError):
            return False
