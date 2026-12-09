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
        self.spawn()
        self.spawn()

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
        gained, merged = 0, set()
        for i in range(n):
            if d in "LR":
                line = self.grid[i][:] if d == "L" else self.grid[i][::-1]
            else:
                line = [self.grid[r][i] for r in range(n)]
                if d == "D":
                    line.reverse()
            new, g = merge_line(line)
            gained += g
            for k, (a, b) in enumerate(zip(line, new)):          # where did something merge?
                pass
            if d in "RD":
                new = new[::-1]
            for k in range(n):
                r, c = (i, k) if d in "LR" else (k, i)
                self.grid[r][c] = new[k]
        if self.grid == before:
            return False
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
        self.reset()

    def reset(self):
        cx, cy = self.W // 2, self.H // 2
        self.body = [(cx, cy), (cx - 1, cy), (cx - 2, cy)]
        self.dir = "R"
        self.queue = []
        self.score = 0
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
            if self.walls:
                self.alive = False
                return "dead"
            hx, hy = hx % self.W, hy % self.H
        grows = (hx, hy) == self.food
        tail_moves = [] if grows else [self.body[-1]]
        if (hx, hy) in self.body and (hx, hy) not in tail_moves:
            self.alive = False
            return "dead"
        self.body.insert(0, (hx, hy))
        if grows:
            self.score += 10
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
    POINTS = (30, 20, 20, 10, 10)               # per row from the top

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.level = 1
        self.score = 0
        self.lives = 3
        self.over = False
        self.px = self.W / 2
        self.shot = None                        # [x, y]
        self.start_wave()

    def start_wave(self):
        self.aliens = {(c, r) for c in range(self.COLS) for r in range(self.ROWS)}
        self.ox, self.oy = 18.0, 40.0 + min(5, self.level - 1) * 6.0
        self.dir = 1
        self.bombs = []
        self.shot = None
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

    def speed(self):
        n = len(self.aliens)
        return (14 + (self.ROWS * self.COLS - n) * 1.9 + self.level * 4)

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
        if fire and self.shot is None:
            self.shot = [self.px, self.PLAYER_Y - 6]
        # the formation
        lo, hi = self.bounds()
        self.ox += self.dir * self.speed() * dt
        left = self.ox + lo * self.GAP_X
        right = self.ox + hi * self.GAP_X + self.ALIEN_W
        if (self.dir > 0 and right >= self.W - 4) or (self.dir < 0 and left <= 4):
            self.dir = -self.dir
            self.oy += 8
            self.ox += self.dir * 1.0
        self.march += dt * self.speed() / 10.0
        self.anim = int(self.march) % 2
        # my shot
        if self.shot is not None:
            self.shot[1] -= self.SHOT_SPEED * dt
            sx, sy = self.shot
            if sy < 10:
                self.shot = None
            else:
                hit = None
                for (c, r) in self.aliens:
                    ax, ay = self.alien_pos(c, r)
                    if ax - 1 <= sx <= ax + self.ALIEN_W + 1 and ay <= sy <= ay + self.ALIEN_H:
                        hit = (c, r)
                        break
                if hit:
                    self.aliens.discard(hit)
                    self.score += self.POINTS[hit[1]]
                    self.shot = None
                    events.append("hit")
                elif self.ufo is not None and abs(sx - (self.ufo[0] + 8)) < 9 and 24 <= sy <= 34:
                    self.score += self.rng.choice((50, 100, 150, 300))
                    self.ufo = None
                    self.shot = None
                    events.append("ufo")
                elif self._hit_shield(sx, sy):
                    self.shot = None
        # bombs
        if self.aliens and len(self.bombs) < 2 + min(2, self.level // 2) and self.rng.random() < dt * (0.8 + self.level * 0.15):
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
                self.shot = None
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
SCATTER = {"blinky": (MAZE_W - 2, -2), "pinky": (1, -2), "inky": (MAZE_W - 1, MAZE_H + 1), "clyde": (0, MAZE_H + 1)}


class Pacman:
    SPEED, GHOST_SPEED, FRIGHT_SPEED, EYES_SPEED = 5.2, 4.6, 3.0, 9.0
    FRIGHT_S = 6.0

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.score = 0
        self.lives = 3
        self.level = 1
        self.over = False
        self.won = False
        self.parse()
        self.reset_actors()

    def parse(self):
        self.walls, self.door = set(), set()
        self.pellets, self.power = set(), set()
        self.house = []
        self.start = (9, 15)
        for y, row in enumerate(MAZE):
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
                                "release": 0.0 if i == 0 else 2.5 * i, "eaten_combo": 0})
        self.fright = 0.0
        self.mode_clock = 0.0
        self.combo = 0
        self.dead_timer = 0.0
        self.ready = 1.5

    # ---- cells
    def open(self, cx, cy, ghost=None):
        if cy in TUNNEL_ROWS and (cx < 0 or cx >= MAZE_W):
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
    def ghost_target(self, g):
        px, py = self.pac["x"], self.pac["y"]
        pd = self.pac["dir"] or "L"
        mode = g["mode"]
        if mode == "eyes":
            return self.door_cell[0], self.door_cell[1] - 1
        if mode == "leaving":
            return self.door_cell[0], self.door_cell[1] - 1
        if mode == "scatter":
            return SCATTER[g["name"]]
        name = g["name"]
        if name == "blinky":
            return px, py
        if name == "pinky":
            dx, dy = DIRS[pd]
            return px + dx * 4, py + dy * 4
        if name == "inky":
            b = self.ghosts[0]
            dx, dy = DIRS[pd]
            ax, ay = px + dx * 2, py + dy * 2
            return ax + (ax - b["x"]), ay + (ay - b["y"])
        if math.hypot(px - g["x"], py - g["y"]) > 8:
            return px, py
        return SCATTER["clyde"]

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
            tx, ty = self.ghost_target(g)
            return min(options, key=lambda d: (cx + DIRS[d][0] - tx) ** 2 + (cy + DIRS[d][1] - ty) ** 2)
        return choose

    def base_mode(self):
        phase = self.mode_clock % 27.0
        return "scatter" if phase < 7.0 else "chase"

    # ---- a step
    def step(self, dt):
        """Advance dt seconds. Returns events: 'pellet', 'power', 'ghost', 'died', 'over', 'cleared'."""
        events = []
        if self.over or self.won:
            return events
        dt = min(dt, 0.05)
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
        speed_up = 1.0 + 0.05 * min(6, self.level - 1)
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
                events.append("pellet")
            elif cell in self.power:
                self.power.discard(cell)
                self.score += 50
                self.fright = self.FRIGHT_S
                self.combo = 0
                for g in self.ghosts:
                    if g["mode"] in ("scatter", "chase", "fright"):
                        g["mode"] = "fright"
                        g["turn_back"] = True
                events.append("power")
        for g in self.ghosts:
            if g["mode"] == "house":
                g["release"] -= dt
                g["y"] += math.sin(self.mode_clock * 6 + ORDER.index(g["name"])) * dt * 0.8
                g["y"] = max(self.house[0][1] - 0.4, min(self.house[0][1] + 0.4, g["y"]))
                if g["release"] <= 0:
                    g["x"], g["y"], g["dir"] = float(self.door_cell[0]), float(self.house[0][1]), "U"
                    g["mode"] = "leaving"
                continue
            if g["mode"] in ("scatter", "chase") and g["mode"] != base:
                g["mode"] = base
                g["turn_back"] = True
            if g["mode"] == "fright" and self.fright <= 0:
                g["mode"] = base
            sp = {"fright": self.FRIGHT_SPEED, "eyes": self.EYES_SPEED}.get(g["mode"], self.GHOST_SPEED * speed_up)
            if cell_in_tunnel(g):
                sp *= 0.6
            self.advance(g, sp * dt, self.ghost_chooser(g), g)
        # meetings
        for g in self.ghosts:
            if g["mode"] in ("house", "eyes"):
                continue
            if math.hypot(g["x"] - self.pac["x"], g["y"] - self.pac["y"]) < 0.55:
                if g["mode"] == "fright":
                    self.combo += 1
                    self.score += 200 * (2 ** (self.combo - 1))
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
        self.parse()
        self.reset_actors()
        self.lives, self.score, self.level, self.won = lives, score, level, False


def cell_in_tunnel(g):
    return round(g["y"]) in TUNNEL_ROWS and (g["x"] < 3 or g["x"] > MAZE_W - 4)


# ============================================================================================ Pinball
class Pinball:
    W, H = 300.0, 520.0
    R = 7.0
    GRAVITY = 820.0
    BUMPERS = ((105.0, 150.0, 17.0), (195.0, 150.0, 17.0), (150.0, 215.0, 17.0))
    FLIP_LEN = 40.0
    PIV_L, PIV_R = (108.0, 470.0), (192.0, 470.0)
    REST, UP = math.radians(36), math.radians(-30)             # flipper angles below / above the horizontal
    FLIP_SPEED = math.radians(900)
    WALLS = (((10, 20), (10, 400)), ((290, 20), (290, 400)),                 # the sides
             ((10, 20), (60, 6)), ((60, 6), (240, 6)), ((240, 6), (290, 20)),   # the top
             ((10, 400), (108, 470)), ((290, 400), (192, 470)))                 # the slopes into the flippers

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.score = 0
        self.balls_left = 3
        self.over = False
        self.left_up = self.right_up = False
        self.la, self.ra = self.REST, self.REST
        self.ball = None
        self.flash = {}
        self.serve()

    def serve(self):
        self.ball = {"x": 240.0 + self.rng.uniform(-10, 10), "y": 30.0, "vx": self.rng.uniform(-60, -20), "vy": 40.0}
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
        n = max(1, int(math.ceil(dt / 0.002)))
        h = dt / n
        for _ in range(n):
            self._flippers(h)
            if self.ball is not None:
                self._ball(h, events)
        for k in list(self.flash):
            self.flash[k] -= dt
            if self.flash[k] <= 0:
                del self.flash[k]
        return events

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
        if speed > 900:
            b["vx"], b["vy"] = b["vx"] * 900 / speed, b["vy"] * 900 / speed
        b["x"] += b["vx"] * h
        b["y"] += b["vy"] * h
        for (a, c) in self.WALLS:
            self._segment(a, c, 0.0, None, 0.5, inside=(self.W / 2, 250.0))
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
                self.score += 100
                self.flash[i] = 0.15
                events.append("bumper")
        if b["y"] > 492.0 or b["x"] < -30 or b["x"] > self.W + 30:                 # below the flippers: gone
            self.ball = None
            self.balls_left -= 1
            events.append("lost")
            if self.balls_left <= 0:
                self.over = True
                events.append("over")
            else:
                self.serve()
        else:
            if abs(b["vx"]) + abs(b["vy"]) < 8 and b["y"] < 460:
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
