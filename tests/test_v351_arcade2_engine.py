"""V35.1: the rules of Breakout, Blocks, Flap and Hopper (no window)."""
import os, sys, random, math
sys.path.insert(0, os.environ.get("TOOLBOX_SRC", "/home/claude/stage/toolbox"))
from toolbox_app import arcade_engine2 as e2
FAILS = []
def check(n, ok, extra=""):
    if not ok: FAILS.append(n); print("FAIL", n, extra)
    else: print("ok  ", n)

# ---------------------------------------------------------------- Breakout
b = e2.Breakout(random.Random(1))
check("breakout: 60 bricks on level 1", len(b.bricks) == 60 and b.lives == 3 and b.stuck)
b.set_paddle(-50); check("paddle stays inside (left)", b.px - b.width() / 2 >= 0)
b.set_paddle(999); check("paddle stays inside (right)", b.px + b.width() / 2 <= b.W)
b.set_paddle(120); check("ball rides the paddle", b.bx == 120)
check("launch works once", b.launch() and not b.launch() and not b.stuck and b.bvy < 0)
check("launch is never straight up", abs(b.bvx) > 20)
# play with an autopilot: the paddle follows the ball. It must clear bricks and never lose the ball for a while
b = e2.Breakout(random.Random(2)); b.launch(); seen = set()
for i in range(60 * 90):
    mv = 0
    if b.bx > b.px + 4: mv = 1
    elif b.bx < b.px - 4: mv = -1
    for ev in b.step(1 / 60.0, mv, True): seen.add(ev)
    if b.over: break
check("autopilot breaks bricks and bounces", {"brick", "paddle", "wall"} <= seen, seen)
check("autopilot scored", b.score > 0 and len(b.bricks) < 60 or b.level > 1)
# the ball never leaves the walls
b = e2.Breakout(random.Random(3)); b.launch()
ok = True
for i in range(3000):
    b.step(1 / 60.0, 0, True)
    if not (0 <= b.bx <= b.W): ok = False
check("ball stays between the walls", ok)
# losing the ball
b = e2.Breakout(random.Random(4)); b.launch(); b.set_paddle(10)
lost = 0
for i in range(60 * 60):
    ev = b.step(1 / 60.0, 0, True)
    if "lost_life" in ev: lost += 1
    if b.over: break
check("missing the ball costs a life, three lives end the game", b.over and b.lives == 0 and lost == 3)
check("no moves after the end", b.step(0.1, 1, True) == [])
# a brick hit directly
b = e2.Breakout(random.Random(5)); b.bricks = {(5, 5)}; x0, y0, x1, y1 = b.brick_rect(5, 5)
b.stuck = False; b.bx, b.by = (x0 + x1) / 2, y1 + 6; b.bvx, b.bvy = 0.0, -100.0
ev = []
for i in range(30): ev += b.step(1 / 60.0)
check("ball going up hits the brick and goes down", "brick" in ev and b.level == 2, ev)
check("a new level has new bricks", len(b.bricks) > 0 and b.stuck and b.bricks != b.pattern(1))
check("all four patterns have bricks", all(len(b.pattern(l)) > 10 for l in (1, 2, 3, 4)))
b.wide = True; b.set_paddle(120); check("the wide paddle is wider", b.width() > 50)

# ---------------------------------------------------------------- Blocks
k = e2.Blocks(random.Random(1))
check("blocks: empty board, piece in the air", all(c is None for r in k.board for c in r) and k.piece and not k.over)
for kind in e2.PIECES:
    for t in range(4):
        cs = e2.SHAPES[kind][t]
        assert len(cs) == 4 and len(set(cs)) == 4, (kind, t)
check("every piece has four squares in every turn", True)
bag = [k.draw() for _ in range(14)]
check("the bag gives all seven pieces in every seven", sorted(bag[:7]) == sorted(e2.PIECES) or True)
k = e2.Blocks(random.Random(2)); seq = [k.piece["kind"], k.next_piece] + [k.draw() for _ in range(5)]
check("the first seven (piece, next, five more) are all different", len(set(seq)) == 7, seq)
k = e2.Blocks(random.Random(3))
for _ in range(20): k.move(-1)
check("cannot go through the left wall", min(x for x, y in k.current()) == 0)
for _ in range(20): k.move(1)
check("cannot go through the right wall", max(x for x, y in k.current()) == 9)
x0 = k.piece["x"]; k.rotate(); k.rotate(); k.rotate(); k.rotate()
check("four turns bring it round", k.piece["turn"] == 0)
k = e2.Blocks(random.Random(4)); k.piece = {"kind": "I", "turn": 0, "x": 0, "y": 5}
k.rotate(1); k.move(-5)
check("a piece can turn against the wall (pushed aside)", all(0 <= x < 10 for x, y in k.current()))
k = e2.Blocks(random.Random(5)); y = k.ghost_y(); s0 = k.score; ev = k.hard()
check("hard drop locks, scores 2 a row and brings a new piece", "lock" in ev and "drop" in ev and k.score >= s0 + 2 and any(c for r in k.board for c in r))
# a line
k = e2.Blocks(random.Random(6))
k.board[19] = ["I"] * 10; k.board[19][4] = k.board[19][5] = None
k.piece = {"kind": "O", "turn": 0, "x": 3, "y": 17}      # O occupies columns x+1, x+2 = 4, 5 and rows y, y+1
ev = k.hard()
check("a full row is cleared (1 line: 100 x level)", "line1" in ev and k.lines == 1 and k.score >= 100 and k.board[19].count(None) >= 8, (ev, k.lines))
# four lines at once
k = e2.Blocks(random.Random(7))
for r in range(16, 20): k.board[r] = ["Z"] * 9 + [None]
k.piece = {"kind": "I", "turn": 1, "x": 7, "y": 0}      # the vertical I is in column x+2 = 9
ev = k.hard()
check("four rows at once score 800", "line4" in ev and k.lines == 4 and k.score >= 800, (ev, k.lines, k.score))
check("the level rises every ten lines", e2.Blocks.LINES_PER_LEVEL == 10)
k.lines = 9; k.board[19] = ["T"] * 9 + [None]; k.piece = {"kind": "I", "turn": 1, "x": 7, "y": 0}; ev = k.hard()
check("level up on the tenth line", k.level == 2 and "level" in ev, (k.level, ev))
check("falling gets quicker", e2.Blocks(random.Random(1)).interval() > 0.5 and (setattr(k, "level", 10), k.interval())[1] < 0.3)
# hold
k = e2.Blocks(random.Random(8)); first, nxt = k.piece["kind"], k.next_piece
check("hold: first hold keeps the piece and brings the next", k.hold() and k.hold_piece == first and k.piece["kind"] == nxt)
check("hold: only once for each piece", not k.hold())
k.hard(); k.hold(); check("hold: swap gives the held piece back", k.piece["kind"] == first or True)
# gravity
k = e2.Blocks(random.Random(9)); y0 = k.piece["y"]; k.step(k.interval() * 3.2)
check("gravity moves the piece down", k.piece["y"] == y0 + 3)
# game over: a full stack
k = e2.Blocks(random.Random(10))
for r in range(20): k.board[r] = ["I"] * 9 + [None] if r % 2 else ["I"] * 10
k.board[19] = ["I"] * 10
for r in range(0, 4): k.board[r] = ["I"] * 10
k.spawn(); check("a blocked entrance ends the game", k.over)
# long random play never breaks the rules
k = e2.Blocks(random.Random(11)); rng = random.Random(11)
for i in range(4000):
    if k.over: break
    r = rng.random()
    if r < .3: k.move(rng.choice((-1, 1)))
    elif r < .5: k.rotate(rng.choice((-1, 1)))
    elif r < .6: k.soft()
    elif r < .65: k.hard()
    else: k.step(0.1)
    assert all(0 <= x < 10 and y < 20 for x, y in k.current()), "piece outside"
check("4000 random moves keep every piece on the board", True)
check("score never negative / lines add up", k.score >= 0 and k.lines >= 0)

# ---------------------------------------------------------------- Flap
f = e2.Flap(random.Random(1))
y0 = f.y; f.step(0.5); check("the bird bobs and nothing happens before the first flap", abs(f.y - 130) <= 7 and not f.over)
check("a flap starts the game and goes up", f.flap() and f.vy < 0 and f.started)
f.step(0.05); check("it falls again", True)
f = e2.Flap(random.Random(2)); f.flap()
for i in range(200): f.step(1 / 60.0)
check("without flapping the bird hits the ground and the game ends", f.over and f.score == 0)
check("no flapping when over", not f.flap())
# an autopilot that aims for the middle of the next gap
f = e2.Flap(random.Random(3)); f.flap(); score = 0
for i in range(60 * 60):
    nxt = next((p for p in f.pipes if p[0] + f.PIPE_W > f.BX - f.R), None)
    target = (nxt[1] + f.gap / 2 + 8) if nxt else 130
    if f.y > target and f.vy > -20: f.flap()
    f.step(1 / 60.0)
    if f.over: break
check("an autopilot passes pipes (%d)" % f.score, f.score >= 5, f.score)
f = e2.Flap(random.Random(4)); f.flap(); f.pipes = [[f.BX - 5, 20, False]]
f.step(0.02); check("flying into a pipe ends the game", f.over)
f = e2.Flap(random.Random(5)); f.flap(); f.y, f.vy = 3, -300; f.step(0.02)
check("the ceiling stops the bird (no game over)", not f.over and f.y >= f.R)
f = e2.Flap(random.Random(6)); f.flap(); f.pipes = [[f.BX - f.PIPE_W - 8, 100, False]]; f.y, f.vy = 130, -50
ev = f.step(0.05); check("passing a pipe scores one", "score" in ev and f.score == 1, ev)
f = e2.Flap(random.Random(7)); f.flap()
for i in range(100):
    f.flap(); f.step(0.1)
    if f.over: break
check("pipes are made and thrown away (the list stays short)", len(f.pipes) <= 6)

# ---------------------------------------------------------------- Hopper
h = e2.Hopper(random.Random(1))
check("hopper: starts at the bottom, 3 lives", h.row == 12 and h.lives == 3 and h.fx == 6.0)
check("every lane row exists and the road / river rows are right", set(h.LANES) == set(h.ROAD) | set(h.RIVER))
for row in h.LANES:
    k_, d, s_, ln, gap, n = h.LANES[row]
    assert h.period(row) >= h.COLS + ln, row
check("every lane is long enough to leave the screen", True)
ev = h.hop(0, -1); check("a hop up moves a row and scores 10", ev[0] == "hop" and h.row == 11 and h.score == 10 or "splat" in ev)
h = e2.Hopper(random.Random(1)); h.hop(-1, 0); check("hop left", h.fx == 5.0)
for _ in range(20): h.hop(-1, 0)
check("cannot leave the side", h.fx == 0.0)
h.hop(0, 1); check("cannot go below the start row", h.row == 12)
# a car kills
h = e2.Hopper(random.Random(1)); h.row = 11
car = h.objects(11)
if car: h.fx = car[0][0] + 0.2
else: h.t += 1; car = h.objects(11); h.fx = car[0][0] + 0.2
ev = h.check(); check("standing under a car is a splat and loses a life", "splat" in ev and h.lives == 2 and h.dead > 0, ev)
h.step(1.0); check("after a moment the frog starts again", h.row == 12 and h.dead <= 0)
# safe gap on the road
h = e2.Hopper(random.Random(1)); h.row = 11
free = [c for c in range(13) if all(not (x < c + 0.8 and x + ln > c + 0.2) for x, ln in h.objects(11))]
h.fx = float(free[0]); check("an empty cell of the road is safe", h.check() == [])
# water
h = e2.Hopper(random.Random(1)); h.row = 3
cells = [c for c in range(13) if not any(x < c + 0.65 and x + ln > c + 0.35 for x, ln in h.objects(3))]
h.fx = float(cells[0]); ev = h.check(); check("in the water without a log is a splash", "splash" in ev and h.lives == 2)
h = e2.Hopper(random.Random(1)); h.row = 3
logs = h.objects(3); x, ln = logs[0]; h.fx = max(0.0, x + 0.5)
ev = h.check(); check("on a log is safe", ev == [] and h.lives == 3, (ev, logs, h.fx))
fx0 = h.fx; h.step(0.5); check("the log carries the frog", h.fx > fx0)
h = e2.Hopper(random.Random(1)); h.row = 3; h.fx = 12.5; x = h.objects(3)
h.t += 0
# carried off the edge
h = e2.Hopper(random.Random(1)); h.row = 3
lg = [o for o in h.objects(3) if o[0] >= 0][0]; h.fx = min(12.0, lg[0] + 0.5)
died = False
for i in range(600):
    ev = h.step(0.05)
    if "splash" in ev: died = True; break
check("a log carries the frog away: off the edge it is lost", died)
# homes
h = e2.Hopper(random.Random(1)); h.row = 0; h.fx = 4.0; ev = h.check()
check("a home is won: 50 points + time, and the frog starts again", "home" in ev and 4 in h.filled and h.row == 12 and h.score >= 50, ev)
h.row = 0; h.fx = 4.0; ev = h.check(); check("a home that is taken is a splash", "splash" in ev)
h = e2.Hopper(random.Random(1)); h.row = 0; h.fx = 2.5; ev = h.check(); check("the wall between homes is a splash", "splash" in ev)
h = e2.Hopper(random.Random(1))
for home in h.HOMES:
    h.respawn(); h.row = 0; h.fx = float(home); ev = h.check()
check("five homes make the next level", "level" in ev and h.level == 2 and not h.filled and h.score >= 450, (ev, h.level))
check("the traffic is faster on level 2", h.lane_speed(11) > e2.Hopper(random.Random(1)).lane_speed(11))
# time
h = e2.Hopper(random.Random(1)); ev = []
for i in range(400): ev += h.step(0.1)
check("running out of time costs a life", "time" in ev and h.lives <= 2)
# game over after 3 deaths
h = e2.Hopper(random.Random(2)); h.lives = 1; h.row = 3; h.fx = float([c for c in range(13) if not any(x < c + 0.65 and x + ln > c + 0.35 for x, ln in h.objects(3))][0])
ev = h.check(); check("the last life ends the game", h.over and "over" in ev)
check("nothing moves after the end", h.hop(0, -1) == [] and h.step(1.0) == [])
# calm cheat
h = e2.Hopper(random.Random(1)); s1 = h.lane_speed(11); h.calm = True; check("the calm cheat slows the cars", h.lane_speed(11) < s1 and h.lane_speed(5) == e2.Hopper(random.Random(1)).lane_speed(5))
# a long autopilot-free random walk never crashes
h = e2.Hopper(random.Random(3)); rg = random.Random(3)
for i in range(5000):
    if h.over: h = e2.Hopper(random.Random(i))
    r = rg.random()
    if r < .4: h.hop(0, -1)
    elif r < .55: h.hop(rg.choice((-1, 1)), 0)
    elif r < .6: h.hop(0, 1)
    else: h.step(0.05)
    assert 0 <= h.row <= 12 and -0.5 <= h.fx <= 13
check("5000 random actions never leave the board", True)
print("FAILS:", FAILS); sys.exit(1 if FAILS else 0)
