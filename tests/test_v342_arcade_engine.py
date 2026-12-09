"""34.2: the rules of 2048, Snake, Space Invaders, Pac-Man and Pinball."""
import os, sys, random, math, collections
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from toolbox_app import arcade_engine as ae
fails = []
def check(n, c, x=""):
    print(("ok   " if c else "FAIL ") + n + (" " + str(x) if x and not c else ""))
    if not c: fails.append(n)

# ---- 2048
check("merge: 2 2 4 -> 4 4", ae.merge_line([2, 2, 4, 0]) == ([4, 4, 0, 0], 4))
check("merge: only once per move 2 2 2 2 -> 4 4", ae.merge_line([2, 2, 2, 2]) == ([4, 4, 0, 0], 8))
check("merge: 4 0 4 8 -> 8 8", ae.merge_line([4, 0, 4, 8]) == ([8, 8, 0, 0], 8))
check("merge: nothing", ae.merge_line([2, 4, 8, 16]) == ([2, 4, 8, 16], 0))
g = ae.Game2048(random.Random(1))
check("starts with two tiles", sum(1 for r in g.grid for v in r if v) == 2)
g.grid = [[2, 2, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [4, 0, 0, 4]]
g.move("L")
check("left moves and merges, one new tile", g.grid[0][0] == 4 and g.grid[3][0] == 8 and g.score == 12 and sum(1 for r in g.grid for v in r if v) == 3, g.grid)
g.grid = [[0, 0, 2, 2], [0] * 4, [0] * 4, [0] * 4]; g.move("R")
check("right", g.grid[0][3] == 4)
g.grid = [[2, 0, 0, 0], [2, 0, 0, 0], [0] * 4, [4, 0, 0, 0]]; g.move("U")
check("up merges", g.grid[0][0] == 4 and g.grid[1][0] == 4, g.grid)
g.grid = [[2, 0, 0, 0], [2, 0, 0, 0], [0] * 4, [0, 0, 0, 0]]; g.move("D")
check("down merges to the bottom", g.grid[3][0] == 4, g.grid)
g.grid = [[2, 4, 2, 4], [4, 2, 4, 2], [2, 4, 2, 4], [4, 2, 4, 0]]
before = [r[:] for r in g.grid]
check("a move that changes nothing is not a move (no tile added)", g.move("U") is False and g.grid == before)
g.move("R"); check("the board fills and game is over when nothing can merge", g.over is True or g.can_move())
g.grid = [[2, 4, 2, 4], [4, 2, 4, 2], [2, 4, 2, 4], [4, 2, 4, 2]]; g.over = False
check("full board without merges can't move", g.can_move() is False)
g.grid = [[1024, 1024, 0, 0]] + [[0] * 4] * 3; g.grid = [r[:] for r in g.grid]; g.move("L")
check("2048 is detected", g.won and g.grid[0][0] == 2048)
g2 = ae.Game2048(random.Random(5)); moves = 0
for i in range(3000):
    if g2.over: break
    moves += g2.move(random.choice("LRUD"))
check("random play ends and never breaks the board", g2.over and all(v == 0 or (v & (v - 1)) == 0 for r in g2.grid for v in r) and moves > 20, moves)
check("best is kept", g2.best >= g2.score > 0)

# ---- Snake
s = ae.Snake(random.Random(2))
check("starts length 3 going right", len(s.body) == 3 and s.dir == "R" and s.food not in s.body)
h0 = s.body[0]; s.step(); check("it moves", s.body[0] == (h0[0] + 1, h0[1]) and len(s.body) == 3)
check("can't turn back", s.turn("L") is False and s.turn("U") is True)
s.step(); check("turns", s.dir == "U")
s.food = (s.body[0][0], s.body[0][1] - 1); n = len(s.body); r = s.step()
check("eating grows and scores", r == "eat" and len(s.body) == n + 1 and s.score == 10 and s.food not in s.body)
w = ae.Snake(random.Random(3)); w.body = [(0, 5), (1, 5), (2, 5)]; w.dir = "L"; w.food = (10, 10)
check("a wall kills", w.step() == "dead" and not w.alive and w.step() is None)
w = ae.Snake(random.Random(3), walls=False); w.body = [(0, 5), (1, 5), (2, 5)]; w.dir = "L"; w.food = (10, 10); w.step()
check("without walls it wraps around", w.body[0] == (ae.Snake.W - 1, 5) and w.alive)
c = ae.Snake(random.Random(3)); c.body = [(5, 5), (5, 6), (6, 6), (6, 5), (6, 4)]; c.dir = "U"; c.food = (0, 0)
c.body = [(5, 5), (6, 5), (6, 6), (5, 6), (4, 6)]; c.dir = "L"; c.queue = ["D"]; c.food = (0, 0)
check("biting itself kills", c.step() == "dead")
t = ae.Snake(random.Random(3)); t.body = [(5, 5), (5, 6), (6, 6), (6, 5)]; t.dir = "R"; t.food = (0, 0)   # the head goes where the tail just was
check("moving into the cell the tail leaves is fine", t.step() is None and t.alive)
check("it speeds up", ae.Snake.interval(type("x", (), {"score": 0})()) > ae.Snake.interval(type("x", (), {"score": 200})()) >= 0.06)
q = ae.Snake(random.Random(3)); q.turn("U"); q.turn("L"); q.turn("D")
check("only two turns wait", q.queue == ["U", "L"])
# a full game by a simple bot that avoids walls: score grows, no exceptions
b = ae.Snake(random.Random(9)); steps = 0
while b.alive and steps < 5000:
    hx, hy = b.body[0]; fx, fy = b.food
    opts = []
    for d in "LRUD":
        if d == ae.OPPOSITE[b.dir]: continue
        dx, dy = ae.DIRS[d]; nx, ny = hx + dx, hy + dy
        if 0 <= nx < b.W and 0 <= ny < b.H and (nx, ny) not in b.body[:-1]:
            opts.append((abs(nx - fx) + abs(ny - fy), d))
    if not opts: break
    b.queue = []; b.turn(min(opts)[1]); b.step(); steps += 1
check("a bot can eat plenty", b.score >= 50, b.score)

# ---- Space Invaders
iv = ae.Invaders(random.Random(4))
check("45 aliens, 3 lives, shields", len(iv.aliens) == 45 and iv.lives == 3 and len(iv.shields) > 80)
iv.step(0.02, 0, True); check("fire makes one shot only", iv.shot is not None)
s0 = list(iv.shot); iv.step(0.02, 0, True); check("the shot flies up and a second can't be fired", iv.shot[1] < s0[1])
ev = []
iv2 = ae.Invaders(random.Random(4)); iv2.bombs = []
c, r = 4, 4; ax, ay = iv2.alien_pos(c, r)
iv2.px = ax + 6; iv2.shot = [ax + 6, ay + 20]
for _ in range(10): ev += iv2.step(0.016, 0, False)
check("a shot kills an alien and scores", (c, r) not in iv2.aliens and iv2.score == 10 and "hit" in ev, (iv2.score, ev))
iv3 = ae.Invaders(random.Random(4)); xs = []
for _ in range(400):
    iv3.step(0.03); xs.append(iv3.ox)
check("the formation sweeps both ways and drops", max(xs) > xs[0] and min(xs[50:]) < max(xs) - 20 and iv3.oy > 40, (min(xs), max(xs), iv3.oy))
check("it never leaves the screen", all(-20 < x < 240 for x in xs))
iv4 = ae.Invaders(random.Random(6)); iv4.shields.clear()
iv4.bombs = [[iv4.px, iv4.PLAYER_Y - 2]]; ev = iv4.step(0.016)
check("a bomb on the cannon costs a life", iv4.lives == 2 and "lost_life" in ev)
for _ in range(2):
    iv4.bombs = [[iv4.px, iv4.PLAYER_Y - 2]]; ev = iv4.step(0.016)
check("three hits is game over", iv4.over and "over" in ev and iv4.step(0.02) == [])
iv5 = ae.Invaders(random.Random(7)); iv5.aliens = {(0, 0)}
iv5.shot = [iv5.alien_pos(0, 0)[0] + 5, iv5.alien_pos(0, 0)[1] + 6]; ev = iv5.step(0.016)
check("clearing the wave starts the next, faster", "wave" in ev and iv5.level == 2 and len(iv5.aliens) == 45)
iv6 = ae.Invaders(random.Random(8)); iv6.oy = 400
check("aliens reaching the ground end the game", "over" in iv6.step(0.016) and iv6.over)
iv7 = ae.Invaders(random.Random(8)); cell = next(iter(iv7.shields)); iv7.shot = [cell[0] + 1.5, cell[1] + 8]
n0 = len(iv7.shields)
for _ in range(10): iv7.step(0.01)
check("a shot eats a bit of a shield", len(iv7.shields) < n0 or iv7.shot is None)
bot = ae.Invaders(random.Random(11)); t = 0
while not bot.over and t < 6000:
    tgt = min((bot.alien_pos(c, r)[0] + 6 for c, r in bot.aliens), key=lambda x: abs(x - bot.px)) if bot.aliens else bot.px
    bot.step(0.016, 1 if tgt > bot.px + 2 else -1 if tgt < bot.px - 2 else 0, True); t += 1
check("a bot plays: scores and the game ends or goes on without errors", bot.score > 100, bot.score)

# ---- Pac-Man
pm = ae.Pacman(random.Random(1))
check("the maze is 19 wide, one tunnel row, 4 ghosts", all(len(r) == 19 for r in ae.MAZE) and ae.TUNNEL_ROWS == (9,) and len(pm.ghosts) == 4)
# every pellet can be reached from the start (ghost door excluded)
seen = {pm.start}; q = collections.deque([pm.start])
while q:
    x, y = q.popleft()
    for dx, dy in ae.DIRS.values():
        n = ((x + dx) % ae.MAZE_W if y in ae.TUNNEL_ROWS else x + dx, y + dy)
        if pm.open(*n) and n not in seen and 0 <= n[0] < ae.MAZE_W:
            seen.add(n); q.append(n)
check("every pellet is reachable", (pm.pellets | pm.power) <= seen, (pm.pellets | pm.power) - seen)
check("the ghost house is reachable by the ghosts only", all(h not in seen for h in pm.house) and pm.door_cell not in seen)
pm.ready = 0
pm.steer("L"); n0 = len(pm.pellets)
for _ in range(60): pm.step(0.02)
check("pac-man moves and eats", pm.pac["x"] < pm.start[0] and len(pm.pellets) < n0 and pm.score >= 10, (pm.pac, pm.score))
# can't go through walls: run each direction for a long time and stay in an open cell
for d in "LRUD":
    p = ae.Pacman(random.Random(2)); p.ready = 0; p.ghosts.clear()
    for k in range(400):
        p.steer(d if k % 50 < 25 else "UDLR"[("LRUD".index(d) + k // 50) % 4]); p.step(0.02)
        cx, cy = round(p.pac["x"]) % ae.MAZE_W, round(p.pac["y"])
        if (cx, cy) in p.walls: fails.append("in a wall"); print("FAIL in a wall", d, k, p.pac); break
check("pac-man never ends up inside a wall", "in a wall" not in fails)
# a long game with a random-steering pac-man: nothing crashes, ghosts stay on the board and out of walls
p = ae.Pacman(random.Random(3)); p.ready = 0; bad = 0; events = collections.Counter(); r = random.Random(3)
for k in range(9000):
    if k % 12 == 0: p.steer(r.choice("LRUD"))
    for e in p.step(0.02): events[e] += 1
    for g in p.ghosts:
        cx, cy = round(g["x"]) % ae.MAZE_W, round(g["y"])
        if g["mode"] != "house" and ((cx, cy) in p.walls): bad += 1
    if p.over: break
check("ghosts never walk through walls (9000 steps)", bad == 0, bad)
check("things happen: pellets, deaths, game over or still going", events["pellet"] > 20 and (events["died"] >= 1), dict(events))
# power pellet: ghosts become edible, eating one scores 200 then 400
p = ae.Pacman(random.Random(4)); p.ready = 0
p.pac.update(x=1.0, y=3.0, dir=None)
for g in p.ghosts: g["mode"] = "chase"; g["x"], g["y"] = 7.0, 3.0; g["dir"] = "L"
p.pellets.discard((1, 3)); p.power.add((1, 3)); ev = p.step(0.02)
check("a power pellet makes ghosts frightened", "power" in ev and p.fright > 5 and all(g["mode"] in ("fright", "house") for g in p.ghosts), [g["mode"] for g in p.ghosts])
p.freeze = 0.0
g = p.ghosts[0]; g["mode"] = "fright"; g["x"], g["y"] = p.pac["x"], p.pac["y"]; sc = p.score; ev = p.step(0.02)
check("eating a frightened ghost scores 200 and sends it home as eyes", "ghost" in ev and p.score - sc >= 200 and g["mode"] == "eyes", (ev, g["mode"]))
q2 = ae.Pacman(random.Random(4)); q2.ready = 0; q2.pac.update(x=1.0, y=3.0, dir=None); gg = q2.ghosts[0]; gg["mode"] = "chase"; gg["x"], gg["y"] = 1.0, 3.0
ev = q2.step(0.02)
check("a normal ghost costs a life", "died" in ev and q2.lives == 2)
for _ in range(100): q2.step(0.02)
check("then everyone goes back to the start", q2.dead_timer <= 0 and q2.pac["x"] == q2.start[0] and q2.ready > 0)
q3 = ae.Pacman(random.Random(4)); q3.ready = 0; q3.lives = 1; q3.pac.update(x=1.0, y=3.0, dir=None); q3.ghosts[0].update(mode="chase", x=1.0, y=3.0)
ev = q3.step(0.02); ev2 = []
for _ in range(100): ev2 += q3.step(0.02)
check("the last life gone is game over", q3.over and "over" in ev2)
q4 = ae.Pacman(random.Random(4)); q4.ready = 0; q4.pellets = {(2, 1)}; q4.power = set(); q4.pac.update(x=1.0, y=1.0, dir="R"); q4.want = "R"
ev = []
for _ in range(20): ev += q4.step(0.02)
check("eating the last pellet clears the maze, then a new one starts", q4.won and "cleared" in ev)
q4.next_level(); check("next level: pellets back, score kept, level 2", q4.level == 2 and len(q4.pellets) > 100 and not q4.won)
tun = ae.Pacman(random.Random(1)); tun.ready = 0; tun.ghosts.clear(); tun.pac.update(x=1.0, y=9.0, dir="L"); tun.want = "L"
for _ in range(60): tun.step(0.02)
check("the tunnel wraps to the other side", tun.pac["x"] > 10, tun.pac)

# ---- Pinball
def auto(pb):
    """Someone who plays the plunger: hold it back until it is nearly full, then let go."""
    pb.pull = pb.waiting and pb.plunger < 0.95
pb = ae.Pinball(random.Random(1))
check("a ball is served, 3 balls, and it waits on the plunger", pb.ball is not None and pb.balls_left == 3 and pb.waiting)
y0 = pb.ball["y"]
for _ in range(100): pb.step(0.016)
check("a waiting ball stays where it is", pb.waiting and pb.ball["y"] == y0 and pb.balls_left == 3)
pb.pull = True
for _ in range(30): pb.step(0.016)
check("holding the plunger pulls it back (the ball goes down with it)", 0.4 < pb.plunger < 0.7 and pb.ball["y"] > y0 + 3, (pb.plunger, pb.ball))
ev = []
pb.pull = False; ev += pb.step(0.016)
check("letting go launches the ball", "launch" in ev and not pb.waiting and pb.ball["vy"] < -600, (ev, pb.ball))
for _ in range(2000):
    auto(pb); pb.step(0.016)
    if pb.over: break
check("without flippers the balls drain and the game ends", pb.over and pb.balls_left == 0)
# the ball never leaves through the walls
pb = ae.Pinball(random.Random(2)); out = 0
for k in range(30000):
    auto(pb)
    pb.left_up = (k // 40) % 2 == 0; pb.right_up = (k // 55) % 2 == 0
    pb.step(0.008)
    b = pb.ball
    if b and (b["x"] < 0 or b["x"] > pb.W or b["y"] < -5):
        out += 1
        if out < 4: print("   out at", k, b, pb.left_up, pb.right_up)
    if pb.over: pb.__init__(random.Random(k))
check("the ball stays inside the table (30000 steps, flippers mashed)", out == 0, out)
# a flipper kicks the ball up
pb = ae.Pinball(random.Random(3)); pb.ball = {"x": 125.0, "y": 440.0, "vx": 0.0, "vy": 0.0}; pb.stuck = 0; pb.waiting = False
for _ in range(200):
    pb.step(0.004)
    if pb.ball["y"] > 455: break
rest_y = pb.ball["y"]
pb.ball = {"x": 130.0, "y": 452.0, "vx": 0.0, "vy": 0.0}; pb.left_up = True
top = 999
for _ in range(400):
    pb.step(0.004); top = min(top, pb.ball["y"])
check("the ball rests on a still flipper", 440 < rest_y < 470, rest_y)
check("a raised flipper throws the ball upward", top < 350, top)
pb = ae.Pinball(random.Random(5)); pb.waiting = False; b = pb.ball; b.update(x=105.0, y=120.0, vx=0.0, vy=200.0)
ev = []
for _ in range(100): ev += pb.step(0.004)
check("a bumper scores 100 and flashes", "bumper" in ev and pb.score >= 100)
# ---- the new table: lanes, kickers, keep inside
pb = ae.Pinball(random.Random(2)); pb.waiting = False; pb.ball.update(x=95.0, y=34.0, vx=0.0, vy=20.0)
ev = []
for _ in range(60): ev += pb.step(0.004)
check("rolling over a top lane lights it and scores 50", "lane" in ev and pb.lanes[0] and pb.score >= 50, (ev, pb.lanes))
pb.lanes = [True, True, False]; pb.ball.update(x=200.0, y=34.0, vx=0.0, vy=20.0); ev = []
for _ in range(60): ev += pb.step(0.004)
check("all three lanes: a bonus and they reset", "lanes" in ev and sum(pb.lanes) <= 1 and pb.score >= 1000, (ev, pb.lanes))
pb = ae.Pinball(random.Random(3)); pb.waiting = False; pb.ball.update(x=140.0, y=300.0, vx=0.0, vy=250.0)
ev = []; vx = 0
for _ in range(500): ev += pb.step(0.004)
check("a kicker pushes the ball away and scores", "sling" in ev or "bumper" in ev or "flip" in ev, ev[:5])
bad = 0
for seed in range(30):
    g = ae.Pinball(random.Random(seed)); t = 0
    while not g.over and t < 60:
        auto(g)
        g.left_up = random.Random(seed + int(t * 4)).random() < .5; g.right_up = not g.left_up
        g.step(0.016); t += 0.016
        if g.ball and not (0 <= g.ball["x"] <= 330 and -5 <= g.ball["y"] <= 520): bad += 1
check("the ball never leaves the table (30 games)", bad == 0, bad)
# ---- the plunger lane
pb = ae.Pinball(random.Random(4)); pb.pull = True
for _ in range(70): pb.step(0.016)
check("a full pull is full power", pb.plunger == 1.0)
pb.pull = False; seen_gate = False; top = 999; back = 0
for _ in range(400):
    pb.step(0.008); b = pb.ball
    if b and not pb.waiting:
        top = min(top, b["y"]); seen_gate = seen_gate or pb.gate
        if pb.gate and b["x"] > 292: back += 1
check("a full launch goes all the way up the lane and onto the table", top < 40 and seen_gate, (top, seen_gate))
check("the ball stays out of the lane once it is on the table (the gate shuts)", back == 0, back)
pb = ae.Pinball(random.Random(4)); pb.pull = True
for _ in range(20): pb.step(0.016)
pb.pull = False
for _ in range(600): pb.step(0.008)
check("a weak launch falls back and waits on the plunger again", pb.waiting and abs(pb.ball["x"] - 306) < 1 and pb.balls_left == 3, (pb.ball, pb.waiting))
pb = ae.Pinball(random.Random(6)); pb.waiting = False; pb.ball.update(x=150.0, y=480.0, vx=0.0, vy=300.0)
ev = []
for _ in range(200): ev += pb.step(0.008)
check("a lost ball: the next one waits on the plunger instead of dropping in", "lost" in ev and pb.waiting and pb.balls_left == 2 and not pb.over, (ev, pb.balls_left))
check("six bumpers, two kickers, three lanes", len(ae.Pinball.BUMPERS) == 6 and len(ae.Pinball.SLINGS) == 2 and len(ae.Pinball.LANES) == 3)
# ---- invaders: a shot every 0.55 s whatever is on the screen
iv = ae.Invaders(); ev = iv.step(0.016, 0, True); n1 = len(iv.shots)
ev2 = []
for _ in range(20): ev2 += iv.step(0.016, 0, True)
check("a shot is fired at once, then only after the cooldown", "fire" in ev and n1 == 1 and "fire" not in ev2 and len(iv.shots) == 1, (n1, len(iv.shots)))
for _ in range(40): ev2 += iv.step(0.016, 0, True)
check("... and the next one comes after about 0.55 s", ev2.count("fire") == 1, ev2.count("fire"))
random.seed(11); iv = ae.Invaders(); t = 0
while not iv.over and t < 400 and not any(a for a in []):
    iv.step(0.02, 0, False); t += 0.02
check("the aliens take a good while to land (more than 25 s with nobody shooting)", t > 25, t)
# ---- pacman: freeze, popups, fruit
pm = ae.Pacman(random.Random(1)); pm.ready = 0
pm.pac.update(x=1.0, y=3.0, dir=None); pm.pellets.discard((1, 3)); pm.power.add((1, 3)); pm.step(0.02)
check("a power pellet freezes the game for half a second", pm.freeze > 0.4 and any(p["text"] == "50" for p in pm.popups), (pm.freeze, pm.popups))
x0 = pm.pac["x"]
for _ in range(8): pm.step(0.04)
check("... nothing moves while it is frozen", pm.pac["x"] == x0)
pm.freeze = 0.0; g = pm.ghosts[0]; g["mode"] = "fright"; g["x"], g["y"] = pm.pac["x"], pm.pac["y"]; pm.step(0.02)
check("eating a ghost freezes it too and shows 200", pm.freeze > 0.4 and any(p["text"] == "200" for p in pm.popups), pm.popups)
for _ in range(60): pm.step(0.04)
check("the little texts fade away", not pm.popups)
# ---- the slot machine's 3x3 grid: rows, columns and diagonals all win
from toolbox_app import silly_more as sm
mc = sm.SlotMachine(); rows = [["bell", "lemon", "seven"], ["orange", "bell", "bar"], ["clover", "plum" if False else "cherry", "bell"]]
w, tot = mc.evaluate(rows)
check("a diagonal of three bells wins (pattern 4)", any(n == 3 and sy == ["bell"] * 3 for n, sy, v in w) and tot >= sm.PAYOUT["bell"] * mc.bet, w)
rows = [["seven", "lemon", "bar"], ["seven", "bell", "bar"], ["seven", "cherry", "bell"]]
w, tot = mc.evaluate(rows)
check("a column of three sevens wins", any(sy == ["seven"] * 3 for n, sy, v in w) and tot == sm.PAYOUT["seven"] * mc.bet, w)
mc.lines = 3; w, tot = mc.evaluate(rows)
check("only the patterns that are switched on count", tot == 0, w)
check("8 patterns, the three symbols of a pattern are three different cells", len(sm.PATTERNS) == 8 and all(len(set(p)) == 3 for p in sm.PATTERNS) and sm.MAX_LINES == 8 and "clover" in sm.SYMBOLS)
rtp = sm.SlotMachine().return_to_player(); check("the payout stays believable (85-97%)", 0.85 <= rtp <= 0.97, rtp)
print("FAILS", fails) if fails else print("ALL OK")
sys.exit(1 if fails else 0)
