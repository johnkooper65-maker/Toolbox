"""V36: Pac-Man gets random mazes from level 3 (tunnels always work, also up and down), faster ghosts each level, and less predictable ghosts."""
import os, sys, math, random, collections
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
FAILS = []
def check(n, ok, extra=""):
    if not ok: FAILS.append(n); print("FAIL", n, extra)
    else: print("ok  ", n)
from toolbox_app import arcade_engine as ae, pacman_maze as pm

# ---- the maze maker
bad = collections.Counter(); axes = collections.Counter(); lines_seen = set(); pellets = []
for seed in range(1500):
    m = pm.random_maze(random.Random(seed))
    rows = m["rows"]; cells = pm.open_cells(m)
    if len(rows) != 21 or any(len(r) != 19 for r in rows): bad["size"] += 1
    if any(rows[y][x] != rows[y][18 - x] for y in range(21) for x in range(19)): bad["not symmetric"] += 1
    if rows[15][9] != "P" or rows[8][9] != "-" or rows[9][8:11] != "GGG": bad["house/start"] += 1
    inner = {(x, 9) for x in range(7, 12)} | {(9, 8)}
    if cells - pm.reachable(m) - inner: bad["unreachable"] += 1
    for (x, y) in cells:
        if (x, y) in inner: continue
        nb = 0
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (x + dx, y + dy)
            if m["axis"] == "h" and y in m["lines"] and not 0 <= n[0] < 19: n = (n[0] % 19, y)
            if m["axis"] == "v" and x in m["lines"] and not 0 <= n[1] < 21: n = (x, n[1] % 21)
            if n in cells: nb += 1
        if nb < 2: bad["dead end"] += 1; break
    # the tunnel: both mouths are open, and nothing else touches the screen edge
    if m["axis"] == "h":
        edge_open = {y for y in range(21) if rows[y][0] != "#" or rows[y][18] != "#"}
        if edge_open != set(m["lines"]) or any(rows[y][0] == "#" or rows[y][18] == "#" for y in m["lines"]): bad["h tunnel"] += 1
        if any(rows[0][x] != "#" or rows[20][x] != "#" for x in range(19)): bad["h closed top"] += 1
    else:
        edge_open = {x for x in range(19) if rows[0][x] != "#" or rows[20][x] != "#"}
        if edge_open != set(m["lines"]) or any(rows[0][x] == "#" or rows[20][x] == "#" for x in m["lines"]): bad["v tunnel"] += 1
        if any(rows[y][0] != "#" or rows[y][18] != "#" for y in range(21)): bad["v closed sides"] += 1
    axes[m["axis"]] += 1; lines_seen.add((m["axis"], m["lines"]))
    n_p = sum(r.count(".") + r.count("o") for r in rows); pellets.append(n_p)
    if sum(r.count("o") for r in rows) != 4: bad["power"] += 1
check("1500 random mazes are all valid (%s)" % dict(bad), not bad, dict(bad))
check("most have the left-right tunnel, some the up-down one (%s)" % dict(axes), axes["h"] > 700 and axes["v"] > 200, axes)
check("the tunnel is on different rows / columns", len(lines_seen) >= 10, len(lines_seen))
check("the mazes differ from each other", len({pm.random_maze(random.Random(s))["rows"] for s in range(50)}) >= 49)
check("a decent number of dots", min(pellets) >= 150, (min(pellets), max(pellets)))

# ---- the game
p = ae.Pacman(random.Random(5))
check("level 1 is the classic maze", p.maze is ae.MAZE and p.axis == "h" and p.lines == ae.TUNNEL_ROWS)
p.won = True; p.next_level()
check("level 2 is still the classic maze", p.level == 2 and p.maze is ae.MAZE)
p.next_level()
check("level 3 has a random maze", p.level == 3 and p.maze is not ae.MAZE and len(p.pellets) > 100 and p.start == (9, 15), (p.level,))
first = p.maze
p.next_level(); check("level 4 has another one", p.maze != first)
check("score and lives are kept", p.lives == 3 and p.score == 0)

def walk(game, x, y, d, steps):
    """Pac-Man runs in direction d from (x, y); returns where he ends up."""
    game.pac.update(x=float(x), y=float(y), dir=d); game.want = d
    for _ in range(steps):
        game.advance(game.pac, 0.1, game.pac_chooser)
    return game.pac

for axis_wanted in ("h", "v"):
    done = False
    for seed in range(400):
        g = ae.Pacman(random.Random(seed)); g.level = 2; g.next_level()
        if g.axis != axis_wanted: continue
        t = g.lines[0]
        if axis_wanted == "h":
            # he runs left along the tunnel row from the first open cell and comes out on the right edge
            x0 = next(x for x in range(0, 19) if (x, t) not in g.walls)
            pac = walk(g, x0, t, "L", 8)
            ok = pac["x"] > 9 and abs(pac["y"] - t) < 1e-6
            g2 = ae.Pacman(random.Random(seed)); g2.level = 2; g2.next_level()
            x1 = max(x for x in range(0, 19) if (x, t) not in g2.walls)
            pac2 = walk(g2, x1, t, "R", 8)
            ok = ok and pac2["x"] < 9
        else:
            y0 = next(y for y in range(0, 21) if (t, y) not in g.walls)
            pac = walk(g, t, y0, "U", 8)
            ok = pac["y"] > 10 and abs(pac["x"] - t) < 1e-6
            g2 = ae.Pacman(random.Random(seed)); g2.level = 2; g2.next_level()
            y1 = max(y for y in range(0, 21) if (t, y) not in g2.walls)
            pac2 = walk(g2, t, y1, "D", 8)
            ok = ok and pac2["y"] < 10
        check("a %s tunnel brings Pac-Man out on the other side (seed %d)" % ("left-right" if axis_wanted == "h" else "up-down", seed), ok, (pac, ))
        done = True
        break
    check("found a %s maze to test" % axis_wanted, done)

# ghosts can use the tunnel too, and everybody stays on the floor in many random levels
stuck = 0; inside_wall = 0; used_tunnel = 0
for seed in range(40):
    g = ae.Pacman(random.Random(seed)); g.level = 2; g.next_level(); g.ready = 0
    r = random.Random(seed)
    for step in range(900):                              # 45 seconds of random steering
        if step % 8 == 0: g.steer(r.choice("LRUD"))
        before = [(e["x"], e["y"]) for e in g.ghosts]
        ev = g.step(0.05)
        if "died" in ev or g.dead_timer > 0:
            g.dead_timer = 0; g.lives = 3; g.reset_actors(); g.ready = 0
        for e in g.ghosts + [g.pac]:
            cx, cy = round(e["x"]) % 19, round(e["y"]) % 21
            if (cx, cy) in g.walls: inside_wall += 1
            if e is not g.pac and (e["x"] < -0.2 or e["x"] > 18.2 or e["y"] < -0.2 or e["y"] > 20.2): used_tunnel += 1
    if any(e["dir"] is None and e["mode"] in ("scatter", "chase") for e in g.ghosts): stuck += 1
check("nobody ever stands in a wall in 40 random levels", inside_wall == 0, inside_wall)
check("no ghost is stuck", stuck == 0, stuck)
check("ghosts use the tunnels", used_tunnel > 0, used_tunnel)

# ---- speed: +0.005 x per level on top of the old +5 % up to level 7
def ghost_speed(level):
    g = ae.Pacman(random.Random(1)); g.level = level; g.ready = 0
    g.ghosts[0].update(mode="chase", x=1.0, y=1.0, dir=None)
    seen = []
    orig = g.advance
    def spy(e, dist, chooser, ghost=None):
        if ghost is not None and ghost is g.ghosts[0]: seen.append(dist)
        return orig(e, dist, chooser, ghost)
    g.advance = spy
    g.schedule = [(1e9, "chase")]
    g.step(0.05)
    return seen[0] / 0.05
base = ghost_speed(1)
check("level 1: base ghost speed", abs(base - 4.6) < 1e-6, base)
for lv in (2, 5, 9, 15):
    want = 4.6 * (1.0 + 0.05 * min(6, lv - 1) + 0.005 * (lv - 1))
    check("level %d ghost speed is %.3f" % (lv, want), abs(ghost_speed(lv) - want) < 1e-6, ghost_speed(lv))
check("it keeps growing after level 7 (0.005 per level)", ghost_speed(15) > ghost_speed(7))

# ---- the ghosts are not predictable any more
def trail(seed, sec=40):
    g = ae.Pacman(random.Random(seed)); g.ready = 0
    g.pac.update(x=9.0, y=15.0, dir=None)               # Pac-Man stands still
    path = []
    for i in range(int(sec / 0.05)):
        g.step(0.05)
        g.pac.update(x=9.0, y=15.0, dir=None); g.dead_timer = 0; g.lives = 3
        if i % 10 == 0: path.append(tuple((round(e["x"]), round(e["y"])) for e in g.ghosts))
    return path, g
paths = [trail(s)[0] for s in range(6)]
check("the same position leads to different ghost paths", len({tuple(p) for p in paths}) == 6)
# phases: random lengths, not the old 7 s / 20 s
sched = {tuple(round(e[0], 1) for e in ae.Pacman(random.Random(s)).schedule[:4]) for s in range(20)}
check("the scatter / chase phases are random", len(sched) >= 18, len(sched))
g = ae.Pacman(random.Random(2))
scat = [g.schedule[i][0] - (g.schedule[i - 1][0] if i else 0) for i in range(0, 12, 2)]
chas = [g.schedule[i][0] - g.schedule[i - 1][0] for i in range(1, 12, 2)]
check("scatter phases are 3-8 seconds, chase phases 12-24+", all(3.4 <= x <= 7.6 for x in scat) and all(11.9 <= x <= 25 for x in chas), (scat, chas))
# moods change, and they are not all the same
moods = collections.Counter()
for s in range(30):
    g = ae.Pacman(random.Random(s)); g.ready = 0
    for _ in range(600):
        g.step(0.05); g.pac.update(x=9.0, y=15.0, dir=None); g.dead_timer = 0
        for e in g.ghosts: moods[e["mood"]] += 1
check("every mood happens (%s)" % dict(moods), all(moods[m] > 100 for m in ae.Pacman.MOODS), moods)
check("... and 'wander' is the smaller part", moods["wander"] < moods["direct"], moods)
# they still hunt: a chasing blinky gets close to a standing Pac-Man quickly
close = 0
for s in range(20):
    g = ae.Pacman(random.Random(s)); g.ready = 0; g.pac.update(x=9.0, y=15.0, dir=None)
    g.schedule = [(1e9, "chase")]
    g.ghosts[0]["mood"] = "direct"; g.ghosts[0]["mood_left"] = 99
    best = 99
    for i in range(1400):
        g.step(0.05); g.pac.update(x=9.0, y=15.0, dir=None)
        if g.dead_timer > 0: best = 0; break
        best = min(best, math.hypot(g.ghosts[0]["x"] - 9, g.ghosts[0]["y"] - 15))
    close += best < 1.0
check("a chasing ghost still catches a standing Pac-Man (%d of 20)" % close, close >= 17, close)
# a full level can be cleared by an eating bot in a random maze (the dots are all reachable)
g = ae.Pacman(random.Random(11)); g.level = 2; g.next_level(); g.ready = 0; g.ghosts.clear()
import collections as _c
def bfs_dir(game):
    start = (round(game.pac["x"]), round(game.pac["y"]))
    seen = {start: None}; q = _c.deque([start])
    while q:
        c = q.popleft()
        if c in game.pellets or c in game.power:
            while seen[c] and seen[c][0] != start: c = seen[c][0]
            return seen[c][1] if seen[c] else None
        for d, (dx, dy) in ae.DIRS.items():
            n = (c[0] + dx, c[1] + dy)
            if game.axis == "h" and c[1] in game.lines and not 0 <= n[0] < 19: n = (n[0] % 19, n[1])
            if game.axis == "v" and c[0] in game.lines and not 0 <= n[1] < 21: n = (n[0], n[1] % 21)
            if n not in seen and game.open(n[0], n[1]) and 0 <= n[0] < 19 and 0 <= n[1] < 21:
                seen[n] = (c, d); q.append(n)
    return None
steps = 0
while not g.won and steps < 20000:
    cx, cy = round(g.pac["x"]), round(g.pac["y"])
    if abs(g.pac["x"] - cx) < 0.3 and abs(g.pac["y"] - cy) < 0.3 and (g.pac["dir"] is None or abs(g.pac["x"] - cx) + abs(g.pac["y"] - cy) < 0.27):
        d = bfs_dir(g)
        if d and d != g.want: g.steer(d)
    g.step(0.05); steps += 1
check("a bot eats every dot of a random maze (%d steps)" % steps, g.won, (len(g.pellets), len(g.power)))
print("FAILS:", FAILS)
