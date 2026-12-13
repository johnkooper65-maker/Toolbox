"""The Mini arcade's four newest games: Breakout, Blocks (falling blocks), Flap (the flappy one) and Hopper (cross the road and the river).
The rules are in toolbox_app/arcade_engine2.py; this file is what you see and press (the same way as the games in arcade_games.py)."""
from toolbox_app import arcade_engine2 as e2
from toolbox_app.tools.arcade_games import ARROWS, ArcadeGame

BRICK_COLOURS = ("#ff5a5a", "#ff9f1c", "#ffe94a", "#6bff6b", "#4ac8ff", "#b06bff")


def report(app, key, value=1, add=False):
    """Tell the arcade's achievements about something that happened (never lets a problem there stop the game)."""
    app.achieve(key, value, add)


# ============================================================================================ Breakout
class BreakoutApp(ArcadeGame):
    CHEAT = ("Wide paddle", "A paddle that is almost twice as wide.")
    BASE = (240, 280)
    TITLE = "Breakout"
    ID = "breakout"
    BG = "#08081a"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = e2.Breakout()
        self.state = "ready"
        self.hint.config(text="Left / Right (or A / D) or the mouse move the paddle. Space or a click launches the ball. P pauses.")
        self.canvas.bind("<Motion>", self.mouse)
        self.canvas.bind("<Button-1>", self.click)
        self.set_best(0)
        self.show_info()
        self.start_loop()

    def show_info(self):
        g = self.game
        self.info.config(text=f"Score {g.score}   Lives {max(0, g.lives)}   Level {g.level}")

    def mouse(self, e):
        if self.state == "play" and not self.paused:
            self.game.set_paddle((e.x - self.ox) / self.k)

    def click(self, _e):
        self.canvas.focus_set()
        self.key_down("space")

    def restart(self):
        self.game = e2.Breakout()
        self.state = "ready"
        self.game.wide = self.cheating
        self.show_info()

    def key_down(self, key):
        if key in ("space", "Return"):
            if self.state == "ready":
                self.state = "play"
                self.game.launch()
                self.sfx("launch")
            elif self.state == "play" and self.game.stuck:
                self.game.launch()
                self.sfx("launch")
            elif self.state == "dead":
                self.restart()

    def update(self, dt):
        g = self.game
        g.wide = self.cheating
        if self.state != "play":
            return
        move = self.held.axis(("Left", "a", "A"), ("Right", "d", "D"))
        for ev in g.step(dt, move):
            if ev == "paddle":
                self.sfx("paddle")
            elif ev == "brick":
                self.sfx("hit")
                report(self, "bricks", 1, True)
            elif ev == "wall":
                self.sfx("wall")
            elif ev == "level":
                self.sfx("levelup")
                report(self, "level", g.level)
            elif ev == "lost_life":
                self.sfx("die")
            elif ev == "over":
                self.state = "dead"
                self.set_best(g.score)
                self.sfx("gameover")
                report(self, "score", g.score)
        report(self, "score", g.score)
        self.show_info()

    def draw(self):
        self.frame_start()
        g = self.game
        for (c, r) in g.bricks:
            x0, y0, x1, y1 = g.brick_rect(c, r)
            self.rect(x0 + 0.5, y0 + 0.5, g.BW - 1, g.BH - 1, BRICK_COLOURS[r % len(BRICK_COLOURS)])
        w = g.width()
        self.rect(g.px - w / 2, g.PY, w, g.PH, "#e8f1ff", "#4ac8ff")
        self.oval(g.bx, g.by, g.R, "#ffffff")
        if self.state == "ready":
            self.banner(["BREAKOUT", "Space: launch the ball"], "#4ac8ff")
        elif self.state == "dead":
            self.banner(["GAME OVER", f"score {g.score}   Space: again"], "#f85149")
        elif self.paused:
            self.banner(["PAUSED", "P to go on"])


# ============================================================================================ Blocks
class BlocksApp(ArcadeGame):
    CHEAT = ("Gentle fall", "The blocks fall at half the speed.")
    BASE = (200, 240)
    TITLE = "Blocks"
    ID = "blocks"
    BG = "#0a0a1e"
    CELL = 11
    OX, OY = 8, 10

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = e2.Blocks()
        self.state = "ready"
        self.hint.config(text="Left / Right move, Up (or W) turns, Z turns back, Down drops it a row, Space drops it all the way, C holds a piece. P pauses.")
        self.set_best(0)
        self.show_info()
        self.start_loop()

    def show_info(self):
        g = self.game
        self.info.config(text=f"Score {g.score}   Lines {g.lines}   Level {g.level}")

    def restart(self):
        self.game = e2.Blocks()
        self.game.gentle = self.cheating
        self.state = "ready"
        self.show_info()

    def events(self, ev):
        g = self.game
        for e in ev:
            if e == "lock":
                self.sfx("place")
            elif e.startswith("line"):
                n = int(e[4:])
                self.sfx("explode" if n >= 4 else "good")
                report(self, "lines_at_once", n)
            elif e == "level":
                self.sfx("levelup")
            elif e == "over":
                self.state = "dead"
                self.set_best(g.score)
                self.sfx("gameover")
        report(self, "score", g.score)
        report(self, "lines", g.lines)
        self.show_info()

    def key_down(self, key):
        g = self.game
        if self.state == "ready":
            if key in ("space", "Return"):
                self.state = "play"
                self.sfx("start")
            return
        if self.state == "dead":
            if key in ("space", "Return"):
                self.restart()
            return
        if self.paused:
            return
        if key in ("Left", "a", "A"):
            if g.move(-1):
                self.sfx("tick")
        elif key in ("Right", "d", "D"):
            if g.move(1):
                self.sfx("tick")
        elif key in ("Up", "w", "W", "x", "X"):
            if g.rotate(1):
                self.sfx("tile")
        elif key in ("z", "Z"):
            if g.rotate(-1):
                self.sfx("tile")
        elif key in ("Down", "s", "S"):
            self.events(g.soft())
        elif key == "space":
            self.events(g.hard())
        elif key in ("c", "C", "Shift_L", "Shift_R"):
            if g.hold():
                self.sfx("slide")
        self.show_info()

    def update(self, dt):
        self.game.gentle = self.cheating
        if self.state == "play":
            self.events(self.game.step(dt))

    def block(self, x, y, kind, ghost=False):
        c = self.CELL
        col = e2.COLOURS[kind]
        if ghost:
            self.rect(x + 0.5, y + 0.5, c - 1, c - 1, self.BG, col)
        else:
            self.rect(x, y, c, c, col, "#0a0a1e")
            self.rect(x + 1, y + 1, c - 2, 2, self.light(col))

    @staticmethod
    def light(col):
        r, g, b = int(col[1:3], 16), int(col[3:5], 16), int(col[5:7], 16)
        return "#%02x%02x%02x" % (min(255, r + 70), min(255, g + 70), min(255, b + 70))

    def mini(self, kind, x, y, label):
        self.text(x + 26, y - 4, label, 7, "#8f98e8")
        self.rect(x, y + 2, 52, 30, "#10102a", "#2a2f6e")
        if kind:
            cells = e2.SHAPES[kind][0]
            xs = [a for a, b in cells]
            ys = [b for a, b in cells]
            w, h = (max(xs) - min(xs) + 1) * 7, (max(ys) - min(ys) + 1) * 7
            for a, b in cells:
                self.rect(x + 26 - w / 2 + (a - min(xs)) * 7, y + 17 - h / 2 + (b - min(ys)) * 7, 6.5, 6.5, e2.COLOURS[kind])

    def draw(self):
        self.frame_start()
        g = self.game
        c = self.CELL
        ox, oy = self.OX, self.OY
        self.rect(ox - 2, oy - 2, g.COLS * c + 4, g.ROWS * c + 4, "#2a2f6e")
        self.rect(ox, oy, g.COLS * c, g.ROWS * c, "#05050f")
        for r in range(g.ROWS):
            for col in range(g.COLS):
                kind = g.board[r][col]
                if kind:
                    self.block(ox + col * c, oy + r * c, kind)
        if g.piece and not g.over:
            gy = g.ghost_y()
            for (x, y) in g.cells(g.piece["kind"], g.piece["turn"], g.piece["x"], gy):
                if y >= 0:
                    self.block(ox + x * c, oy + y * c, g.piece["kind"], ghost=True)
            for (x, y) in g.current():
                if y >= 0:
                    self.block(ox + x * c, oy + y * c, g.piece["kind"])
        px = ox + g.COLS * c + 14
        self.mini(g.next_piece, px, 22, "NEXT")
        self.mini(g.hold_piece, px, 72, "HOLD")
        self.text(px + 26, 126, "SCORE", 7, "#8f98e8")
        self.text(px + 26, 138, str(g.score), 9, "#ffffff")
        self.text(px + 26, 160, "LINES", 7, "#8f98e8")
        self.text(px + 26, 172, str(g.lines), 9, "#ffffff")
        self.text(px + 26, 194, "LEVEL", 7, "#8f98e8")
        self.text(px + 26, 206, str(g.level), 9, "#ffffff")
        if self.state == "ready":
            self.banner(["BLOCKS", "Space: start"], "#b06bff")
        elif self.state == "dead":
            self.banner(["GAME OVER", f"score {g.score}   Space: again"], "#f85149")
        elif self.paused:
            self.banner(["PAUSED", "P to go on"])


# ============================================================================================ Flap
class FlapApp(ArcadeGame):
    CHEAT = ("Wide gaps", "The gaps between the pipes are much bigger.")
    BASE = (200, 300)
    TITLE = "Flap"
    ID = "flap"
    BG = "#4ac8ff"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = e2.Flap()
        self.state = "ready"
        self.scroll = 0.0
        self.hint.config(text="Space, Up or a click flaps. Don't touch the pipes or the ground. P pauses.")
        self.canvas.bind("<Button-1>", self.click)
        self.set_best(0)
        self.show_info()
        self.start_loop()

    def show_info(self):
        self.info.config(text=f"Score {self.game.score}")

    def click(self, _e):
        self.canvas.focus_set()
        self.key_down("space")

    def restart(self):
        self.game = e2.Flap()
        self.game.gap = e2.Flap.GAP + (40 if self.cheating else 0)
        self.state = "ready"
        self.show_info()

    def key_down(self, key):
        if key in ("space", "Up", "w", "W", "Return"):
            if self.state == "dead":
                if key in ("space", "Return"):
                    self.restart()
                return
            if self.paused:
                return
            if self.state == "ready":
                self.state = "play"
                self.sfx("start")
            if self.game.flap():
                self.sfx("flipper")
                report(self, "flaps", 1, True)

    def update(self, dt):
        g = self.game
        if self.state == "ready":
            g.gap = e2.Flap.GAP + (40 if self.cheating else 0)
        if self.state not in ("play", "ready", "dying"):
            return
        if self.state == "ready":
            g.step(dt)
            return
        self.scroll = (self.scroll + e2.Flap.SPEED * dt) % 16
        for ev in g.step(dt):
            if ev == "score":
                self.sfx("coin")
            elif ev == "hit":
                self.sfx("hit")
            elif ev == "over":
                self.state = "dead"
                self.set_best(g.score)
                self.sfx("gameover")
                report(self, "score", g.score)
        report(self, "score", g.score)
        self.show_info()

    def draw(self):
        self.frame_start()
        g = self.game
        for (cx, cy) in ((30, 40), (120, 70), (170, 30)):                                # clouds
            self.oval(cx, cy, 9, "#ffffff")
            self.oval(cx + 9, cy + 2, 7, "#ffffff")
            self.oval(cx - 9, cy + 3, 6, "#ffffff")
        for x, top, _p in g.pipes:
            for (y0, y1, cap) in ((0, top, top - 8), (top + g.gap, g.GROUND, top + g.gap)):
                self.rect(x, y0, g.PIPE_W, y1 - y0, "#3fb950", "#1f6e2e")
                self.rect(x - 2, cap, g.PIPE_W + 4, 8, "#5fe36d", "#1f6e2e")
        self.rect(0, g.GROUND, g.W, g.H - g.GROUND, "#d9c27a")
        self.rect(0, g.GROUND, g.W, 6, "#5fe36d")
        for i in range(0, g.W + 16, 16):
            self.rect(i - self.scroll, g.GROUND + 8, 8, 4, "#bfa85a")
        # the chick
        y = g.y
        tilt = max(-0.5, min(0.9, g.vy / 400.0)) if g.started else 0
        self.oval(g.BX, y, g.R + 1, "#ffd23a", "#b8860b")
        self.oval(g.BX + 3, y - 2, 2.6, "#ffffff", "#000000")
        self.oval(g.BX + 4, y - 2, 1.2, "#000000")
        self.poly([(g.BX + 6, y), (g.BX + 12, y + 1.5 + tilt * 2), (g.BX + 6, y + 3.5)], "#ff7a1a")
        wing = -2 if (int(g.t * 10) % 2 and g.started) else 2
        self.poly([(g.BX - 6, y), (g.BX - 1, y + wing), (g.BX - 2, y + 5)], "#e0ad1f")
        self.mask_outside()
        if self.state in ("play", "dead"):
            self.text(g.W / 2, 28, str(g.score), 22, "#ffffff")
        if self.state == "ready":
            self.banner(["FLAP", "Space: flap, to start"], "#ffd23a")
        elif self.state == "dead":
            self.banner(["GAME OVER", f"score {g.score}   Space: again"], "#f85149")
        elif self.paused:
            self.banner(["PAUSED", "P to go on"])


# ============================================================================================ Hopper
CAR_COLOURS = ("#ff5a5a", "#ffd23a", "#4ac8ff", "#ff9f1c", "#b06bff")


class HopperApp(ArcadeGame):
    CHEAT = ("Slow traffic", "The cars and trucks drive at half the speed.")
    BASE = (208, 224)
    TITLE = "Hopper"
    ID = "hopper"
    BG = "#06130a"
    CELL = 16

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = e2.Hopper()
        self.state = "ready"
        self.hint.config(text="Arrow keys (or W A S D) hop. Cross the road, ride the logs and pads, and hop into a green bay at the top. P pauses.")
        self.set_best(0)
        self.show_info()
        self.start_loop()

    def show_info(self):
        g = self.game
        self.info.config(text=f"Score {g.score}   Lives {max(0, g.lives)}   Level {g.level}")

    def restart(self):
        self.game = e2.Hopper()
        self.state = "ready"
        self.show_info()

    def events(self, ev):
        g = self.game
        for e in ev:
            if e == "hop":
                self.sfx("tick")
            elif e == "splat":
                self.sfx("die")
            elif e == "splash":
                self.sfx("drain")
            elif e == "home":
                self.sfx("good")
                report(self, "homes", 1, True)
            elif e == "level":
                self.sfx("levelup")
                report(self, "level", g.level)
            elif e == "time":
                self.sfx("error")
            elif e == "over":
                self.state = "dead"
                self.set_best(g.score)
                self.sfx("gameover")
        report(self, "score", g.score)
        self.show_info()

    def key_down(self, key):
        d = ARROWS.get(key)
        if self.state == "ready":
            if d or key in ("space", "Return"):
                self.state = "play"
                self.sfx("start")
            return
        if self.state == "dead":
            if key in ("space", "Return"):
                self.restart()
            return
        if self.paused or not d:
            return
        dx, dy = {"L": (-1, 0), "R": (1, 0), "U": (0, -1), "D": (0, 1)}[d]
        self.events(self.game.hop(dx, dy))

    def update(self, dt):
        self.game.calm = self.cheating
        if self.state == "play":
            self.events(self.game.step(dt))
        else:
            self.game.t += dt * 0.5                           # the traffic moves a little behind the title

    def draw(self):
        self.frame_start()
        g = self.game
        c = self.CELL
        # the rows: a hedge along the top with a bright green bay for every home (the frog goes in one of them)
        self.rect(0, 0, g.COLS * c, c, "#0b3d1f")
        for x in range(0, g.COLS * c, 8):
            self.rect(x + 1, 3 + (x // 8 % 2) * 5, 5, 3, "#14612f")
        for h in g.HOMES:
            bx, bw = (h + 0.5 - g.BAY) * c, 2 * g.BAY * c
            done = h in g.filled
            self.rect(bx, 1, bw, c - 2, "#16401f" if done else "#2fa84f", "#ffe066")
            if not done:
                self.oval(h * c + c / 2, c / 2, c / 2 - 3.5, "#6bff8a", "#14501e")
                self.line(h * c + c / 2 - 2, c - 5, h * c + c / 2, c - 2, "#ffe066", 1)
                self.line(h * c + c / 2 + 2, c - 5, h * c + c / 2, c - 2, "#ffe066", 1)
        self.rect(0, c, g.COLS * c, 5 * c, "#0a2a66")
        self.rect(0, 6 * c, g.COLS * c, c, "#3a7d3a")
        self.rect(0, 7 * c, g.COLS * c, 5 * c, "#2b2b33")
        self.rect(0, 12 * c, g.COLS * c, c, "#3a7d3a")
        for r in range(7, 11):
            for x in range(0, g.COLS * c, 24):
                self.rect(x + 4, (r + 1) * c - 1, 12, 2, "#8f8f99")
        for r in g.LANES:
            kind = g.LANES[r][0]
            for x, ln in g.objects(r):
                px, py, w = x * c, r * c, ln * c
                if kind == "car":
                    col = CAR_COLOURS[(r + int(ln)) % len(CAR_COLOURS)]
                    self.rect(px + 1, py + 3, w - 2, c - 6, col, "#000000")
                    self.rect(px + 4, py + 5, w - 8, c - 10, "#bfe6ff")
                elif kind == "truck":
                    self.rect(px + 1, py + 2, w - 2, c - 4, "#e8e8f0", "#000000")
                    d = g.LANES[r][1]
                    self.rect(px + (w - 8 if d > 0 else 1), py + 2, 7, c - 4, "#ff5a5a", "#000000")
                elif kind == "log":
                    self.rect(px, py + 2, w, c - 4, "#8a5a2a", "#4a2f12")
                    for i in range(1, int(ln)):
                        self.rect(px + i * c - 1, py + 4, 2, c - 8, "#6a4420")
                else:                                           # turtles
                    for i in range(int(ln)):                       # lily pads: round, with a notch and a flower
                        cx, cy = px + i * c + c / 2, py + c / 2
                        self.oval(cx, cy, c / 2 - 2, "#3fb950", "#14501e")
                        self.poly([(cx, cy), (cx + c / 2 - 2, cy - 3), (cx + c / 2 - 2, cy + 1)], "#0a2a66")
                        self.oval(cx - 2, cy + 1, 1.8, "#ffb6e0")
        for h in g.filled:                                      # the frogs that are home
            self.frog(h * c, 0, "#6bff6b")
        if g.dead > 0:
            x, y = g.fx * c, g.row * c
            self.line(x + 2, y + 2, x + c - 2, y + c - 2, "#ff5a5a", 2)
            self.line(x + c - 2, y + 2, x + 2, y + c - 2, "#ff5a5a", 2)
        elif not g.over:
            self.frog(g.fx * c, g.row * c, "#6bff6b")
        self.mask_outside()
        # the time
        frac = max(0.0, g.timer / g.TIME_LIMIT)
        self.rect(4, 13 * c + 5, (g.COLS * c - 8) * frac, 6, "#ffd23a" if frac > 0.3 else "#ff5a5a")
        if self.state == "ready":
            self.banner(["HOPPER", "Press an arrow to start"], "#6bff6b")
        elif self.state == "dead":
            self.banner(["GAME OVER", f"score {g.score}   Space: again"], "#f85149")
        elif self.paused:
            self.banner(["PAUSED", "P to go on"])

    def frog(self, x, y, col):
        c = self.CELL
        self.oval(x + c / 2, y + c / 2 + 1, c / 2 - 2, col, "#14501e")
        for ex in (-3, 3):
            self.oval(x + c / 2 + ex, y + c / 2 - 3, 2.2, "#ffffff", "#000000")
            self.oval(x + c / 2 + ex, y + c / 2 - 3, 0.9, "#000000")


NEW_GAMES = {"breakout": BreakoutApp, "blocks": BlocksApp, "flap": FlapApp, "hopper": HopperApp}
