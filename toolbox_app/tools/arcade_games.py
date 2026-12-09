"""The Mini arcade's own games: 2048, Snake, Space Invaders, Pac-Man and Pinball (Minesweeper and Pong come from silly_games.py).
The rules are in toolbox_app/arcade_engine.py; this file is what you see and press. Everything is drawn on one canvas in the
game's own units and scaled to the window, so the picture grows when the window does."""
import math
import time
import tkinter as tk

from toolbox_app import arcade_engine as ae
from toolbox_app import dpi
from toolbox_app.silly_base import App
from toolbox_app.tools.silly_games import Held

FONT = "Courier New"
ARROWS = {"Left": "L", "Right": "R", "Up": "U", "Down": "D", "a": "L", "d": "R", "w": "U", "s": "D",
          "A": "L", "D": "R", "W": "U", "S": "D"}


class ArcadeGame(App):
    """A game on one canvas. Subclasses set BASE (width, height in game units), TITLE, and fill in draw(), key_down(), update()."""
    BASE = (300, 300)
    BG = "#000000"
    TITLE = ""
    ID = ""
    FPS_MS = 16

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.k, self.ox, self.oy = 1.0, 0.0, 0.0
        self.paused = False
        self.looping = False
        self.last = time.perf_counter()
        self.held = Held(self)
        bar = tk.Frame(self.frame)
        bar.pack(fill="x", pady=(6, 2))
        self.info = tk.Label(bar, text="", font=(FONT, 12, "bold"), anchor="w")
        self.info.pack(side="left", padx=4)
        self.bar = bar
        self.best_label = tk.Label(bar, text="", fg="#888888")
        self.best_label.pack(side="right", padx=4)
        bw, bh = self.BASE
        self.canvas = tk.Canvas(self.frame, width=dpi.px(bw), height=dpi.px(bh), bg=self.BG, highlightthickness=0, takefocus=1)
        self.canvas._own_bg = True
        self.canvas.pack(fill="both", expand=True, pady=4)
        self.hint = tk.Label(self.frame, text="", fg="#888888")
        self.hint.pack(pady=(0, 4))
        c = self.canvas
        c.bind("<KeyPress>", self._press)
        c.bind("<KeyRelease>", lambda e: self.held.release(e.keysym))
        c.bind("<Button-1>", lambda e: c.focus_set())
        c.bind("<FocusOut>", lambda e: self.held.clear())
        c.bind("<Configure>", lambda e: self.draw_now())
        c.focus_set()

    # ---- best score
    def best(self):
        b = self.tool.cfg.setdefault("best", {})
        return int(b.get(self.ID, 0) or 0)

    def set_best(self, score):
        if score > self.best():
            self.tool.cfg.setdefault("best", {})[self.ID] = int(score)
            self.tool.save()
        self.best_label.config(text=f"Best {self.best()}")

    # ---- drawing in game units
    def frame_start(self):
        c = self.canvas
        w, h = max(40, c.winfo_width()), max(40, c.winfo_height())
        bw, bh = self.BASE
        self.k = min(w / bw, h / bh)
        self.ox, self.oy = (w - bw * self.k) / 2, (h - bh * self.k) / 2
        c.delete("all")
        c.create_rectangle(0, 0, w, h, fill="#000000", outline="")
        c.create_rectangle(self.ox, self.oy, self.ox + bw * self.k, self.oy + bh * self.k, fill=self.BG, outline="")

    def rect(self, x, y, w, h, fill, outline=""):
        k, ox, oy = self.k, self.ox, self.oy
        return self.canvas.create_rectangle(ox + x * k, oy + y * k, ox + (x + w) * k, oy + (y + h) * k, fill=fill, outline=outline)

    def oval(self, cx, cy, r, fill, outline=""):
        k, ox, oy = self.k, self.ox, self.oy
        return self.canvas.create_oval(ox + (cx - r) * k, oy + (cy - r) * k, ox + (cx + r) * k, oy + (cy + r) * k, fill=fill, outline=outline)

    def line(self, x0, y0, x1, y1, fill, width=1):
        k, ox, oy = self.k, self.ox, self.oy
        return self.canvas.create_line(ox + x0 * k, oy + y0 * k, ox + x1 * k, oy + y1 * k, fill=fill, width=max(1, width * k))

    def poly(self, pts, fill, outline=""):
        k, ox, oy = self.k, self.ox, self.oy
        flat = []
        for x, y in pts:
            flat += [ox + x * k, oy + y * k]
        return self.canvas.create_polygon(flat, fill=fill, outline=outline)

    def text(self, x, y, s, size, fill="#ffffff", anchor="center"):
        k, ox, oy = self.k, self.ox, self.oy
        return self.canvas.create_text(ox + x * k, oy + y * k, text=s, fill=fill, anchor=anchor,
                                       font=(FONT, max(6, int(size * k)), "bold"))

    def sprite(self, x, y, rows, color, px=1.0):
        """Draw a little picture made of "X" marks: one square per X."""
        for r, row in enumerate(rows):
            c = 0
            while c < len(row):
                if row[c] == "X":
                    e = c
                    while e < len(row) and row[e] == "X":
                        e += 1
                    self.rect(x + c * px, y + r * px, (e - c) * px, px, color)
                    c = e
                else:
                    c += 1

    def banner(self, lines, color="#ffffff"):
        bw, bh = self.BASE
        self.rect(bw * 0.08, bh * 0.38, bw * 0.84, bh * 0.24, "#000000", "#ffffff")
        for i, s in enumerate(lines):
            self.text(bw / 2, bh * (0.45 + 0.07 * i), s, 13 if i == 0 else 9, color if i == 0 else "#bbbbbb")

    def draw(self):
        """Paint the whole picture (subclasses)."""

    def draw_now(self):
        if self.ok():
            try:
                self.draw()
            except tk.TclError:
                pass

    # ---- keys
    def _press(self, e):
        self.held.press(e.keysym)
        if e.keysym in ("p", "P"):
            self.paused = not self.paused
            self.last = time.perf_counter()
            self.draw_now()
            return
        self.key_down(e.keysym)

    def key_down(self, key):
        """A key went down (subclasses)."""

    # ---- the loop
    def start_loop(self):
        if self.looping:
            return
        self.looping = True
        self.last = time.perf_counter()
        self.later(self.FPS_MS, self._loop)

    def _loop(self):
        if not self.ok():
            return
        now = time.perf_counter()
        dt, self.last = min(0.1, now - self.last), now
        if not self.paused:
            self.update(dt)
        self.draw_now()
        self.later(self.FPS_MS, self._loop)

    def update(self, dt):
        """Advance the game by dt seconds (subclasses)."""

    def close(self):
        self.held.clear()
        self.looping = False
        super().close()


# ============================================================================================ 2048
TILE_COLORS = {0: ("#1c2b3a", "#1c2b3a"), 2: ("#eee4da", "#776e65"), 4: ("#ede0c8", "#776e65"), 8: ("#f2b179", "#ffffff"),
               16: ("#f59563", "#ffffff"), 32: ("#f67c5f", "#ffffff"), 64: ("#f65e3b", "#ffffff"), 128: ("#edcf72", "#ffffff"),
               256: ("#edcc61", "#ffffff"), 512: ("#edc850", "#ffffff"), 1024: ("#edc53f", "#ffffff"), 2048: ("#edc22e", "#ffffff")}


class Game2048App(ArcadeGame):
    BASE = (300, 340)
    TITLE = "2048"
    ID = "2048"
    BG = "#0d1b2a"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = ae.Game2048(best=self.best())
        self.keep_going = False
        tk.Button(self.bar, text="New game", command=self.new_game).pack(side="left", padx=8)
        self.hint.config(text="Arrow keys or W A S D slide the tiles. Equal tiles merge. Reach 2048!")
        self.swipe = None
        self.canvas.bind("<ButtonPress-1>", lambda e: (self.canvas.focus_set(), setattr(self, "swipe", (e.x, e.y))), add="+")
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.after_move()
        self.draw_now()

    def new_game(self):
        self.game.new_game()
        self.keep_going = False
        self.after_move()
        self.draw_now()

    def release(self, e):
        if not self.swipe:
            return
        dx, dy = e.x - self.swipe[0], e.y - self.swipe[1]
        self.swipe = None
        if max(abs(dx), abs(dy)) < 24:
            return
        self.go(("R" if dx > 0 else "L") if abs(dx) > abs(dy) else ("D" if dy > 0 else "U"))

    def key_down(self, key):
        d = ARROWS.get(key)
        if d:
            self.go(d)
        elif key in ("n", "N"):
            self.new_game()
        elif key == "Return" and self.game.won and not self.keep_going:
            self.keep_going = True
            self.draw_now()

    def go(self, d):
        if self.game.won and not self.keep_going:
            return
        if self.game.move(d):
            self.after_move()
            self.draw_now()

    def after_move(self):
        self.set_best(self.game.best)
        self.info.config(text=f"Score {self.game.score}")

    def draw(self):
        self.frame_start()
        g = self.game
        self.text(150, 22, "2048", 22, "#edc22e")
        self.rect(10, 50, 280, 280, "#16293c", "#2a4a6a")
        cell, gap = 62, 6
        for r in range(4):
            for c in range(4):
                v = g.grid[r][c]
                bg, fg = TILE_COLORS.get(v, ("#3c3a32", "#ffffff"))
                x, y = 18 + c * (cell + gap), 58 + r * (cell + gap)
                self.rect(x, y, cell, cell, bg, "#ffffff" if (r, c) == g.last_new and v else "")
                if v:
                    size = 20 if v < 100 else 16 if v < 1000 else 13
                    self.text(x + cell / 2, y + cell / 2, str(v), size, fg)
        if g.won and not self.keep_going:
            self.banner(["YOU MADE 2048!", "Enter: keep going   N: new game"], "#edc22e")
        elif g.over:
            self.banner(["NO MOVES LEFT", "N: new game"], "#f85149")


# ============================================================================================ Snake
class SnakeApp(ArcadeGame):
    BASE = (400, 330)
    TITLE = "Snake"
    ID = "snake"
    BG = "#0a1a0a"
    CELL = 16

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = ae.Snake(walls=bool(tool.cfg.get("snake_walls", True)))
        self.walls = tk.BooleanVar(value=self.game.walls)
        tk.Checkbutton(self.bar, text="Walls", variable=self.walls, command=self.walls_changed).pack(side="left", padx=8)
        self.state = "ready"                    # ready / play / dead
        self.acc = 0.0
        self.hint.config(text="Arrow keys or W A S D to steer. Space starts, P pauses.")
        self.info.config(text="Score 0")
        self.set_best(0)
        self.start_loop()

    def walls_changed(self):
        self.tool.cfg["snake_walls"] = bool(self.walls.get())
        self.restart()
        self.canvas.focus_set()

    def restart(self):
        self.game = ae.Snake(walls=bool(self.walls.get()))
        self.state = "ready"
        self.acc = 0.0
        self.info.config(text="Score 0")

    def key_down(self, key):
        d = ARROWS.get(key)
        if d:
            if self.state == "ready":
                self.state = "play"
            if self.state == "play":
                self.game.turn(d)
        elif key in ("space", "Return"):
            if self.state in ("ready",):
                self.state = "play"
            elif self.state == "dead":
                self.restart()

    def update(self, dt):
        if self.state != "play":
            return
        self.acc += dt
        while self.acc >= self.game.interval() and self.state == "play":
            self.acc -= self.game.interval()
            r = self.game.step()
            if r == "eat":
                self.info.config(text=f"Score {self.game.score}")
            if not self.game.alive:
                self.state = "dead"
                self.set_best(self.game.score)

    def draw(self):
        self.frame_start()
        g, s = self.game, self.CELL
        ox, oy = 40, 5
        self.rect(ox - 3, oy - 3, g.W * s + 6, g.H * s + 6, "#0a1a0a", "#3fb950" if g.walls else "#1f4d27")
        for x in range(g.W):
            for y in range(g.H):
                if (x + y) % 2 == 0:
                    self.rect(ox + x * s, oy + y * s, s, s, "#0d210d")
        for i, (x, y) in enumerate(reversed(g.body)):
            head = i == len(g.body) - 1
            self.rect(ox + x * s + 1, oy + y * s + 1, s - 2, s - 2, "#7ee787" if head else "#3fb950" if i % 2 else "#2ea043")
        hx, hy = g.body[0]
        for ex, ey in ((3, 4), (10, 4)) if g.dir in "UD" else ((4, 3), (4, 10)):
            self.rect(ox + hx * s + ex, oy + hy * s + ey, 3, 3, "#000000")
        if g.food:
            fx, fy = g.food
            self.oval(ox + fx * s + s / 2, oy + fy * s + s / 2 + 1, s / 2 - 2, "#f85149")
            self.rect(ox + fx * s + s / 2 - 1, oy + fy * s + 1, 2, 4, "#7ee787")
        if self.state == "ready":
            self.banner(["SNAKE", "press an arrow key"], "#7ee787")
        elif self.state == "dead":
            self.banner(["YOU WON!" if g.won else "GAME OVER", f"score {g.score}   Space: again"], "#f85149" if not g.won else "#edc22e")
        elif self.paused:
            self.banner(["PAUSED", "P to go on"])


# ============================================================================================ Space Invaders
ALIEN_A = (("..X.....X..", "...X...X...", "..XXXXXXX..", ".XX.XXX.XX.", "XXXXXXXXXXX", "X.XXXXXXX.X", "X.X.....X.X", "...XX.XX..."),
           ("..X.....X..", "X..X...X..X", "X.XXXXXXX.X", "XXX.XXX.XXX", "XXXXXXXXXXX", ".XXXXXXXXX.", "..X.....X..", ".X.......X."))
ALIEN_B = ((".....XX.....", "...XXXXXX...", "..XXXXXXXX..", ".XX.XXXX.XX.", "XXXXXXXXXXXX", "...XX..XX...", "..XX.XX.XX..", "XX........XX"),
           (".....XX.....", "...XXXXXX...", "..XXXXXXXX..", ".XX.XXXX.XX.", "XXXXXXXXXXXX", "..XXX..XXX..", ".XX..XX..XX.", "..XX....XX.."))
ALIEN_C = (("....XXXX....", ".XXXXXXXXXX.", "XXXXXXXXXXXX", "XXX..XX..XXX", "XXXXXXXXXXXX", "..XXX..XXX..", ".XX..XX..XX.", "XX........XX"),
           ("....XXXX....", ".XXXXXXXXXX.", "XXXXXXXXXXXX", "XXX..XX..XXX", "XXXXXXXXXXXX", "..XX....XX..", ".XXX.XX.XXX.", "..XX....XX.."))
CANNON = ("......X......", ".....XXX.....", ".XXXXXXXXXXX.", "XXXXXXXXXXXXX", "XXXXXXXXXXXXX")
UFO = ("....XXXXXX....", "..XXXXXXXXXX..", ".XXXXXXXXXXXX.", "XX.XX.XX.XX.XX", "XXXXXXXXXXXXXX", "..XXX....XXX..", "...X......X...")
ROW_SPRITES = (ALIEN_A, ALIEN_B, ALIEN_B, ALIEN_C, ALIEN_C)
ROW_COLORS = ("#f85149", "#d29922", "#d29922", "#3fb950", "#3fb950")


class InvadersApp(ArcadeGame):
    BASE = (224, 256)
    TITLE = "Space Invaders"
    ID = "invaders"
    BG = "#000010"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = ae.Invaders()
        self.state = "ready"
        self.flash = 0.0
        self.hint.config(text="Left / Right (or A / D) move, Space fires, P pauses.")
        self.set_best(0)
        self.show_info()
        self.start_loop()

    def show_info(self):
        self.info.config(text=f"Score {self.game.score}   Lives {max(0, self.game.lives)}   Wave {self.game.level}")

    def key_down(self, key):
        if key in ("space", "Return"):
            if self.state == "ready":
                self.state = "play"
            elif self.state == "dead":
                self.game = ae.Invaders()
                self.state = "play"
                self.show_info()

    def update(self, dt):
        if self.state != "play":
            return
        h = self.held
        move = h.axis(("Left", "a", "A"), ("Right", "d", "D"))
        fire = "space" in h.keys
        for ev in self.game.step(dt, move, fire):
            if ev in ("lost_life",):
                self.flash = 0.4
            if ev == "over":
                self.state = "dead"
                self.set_best(self.game.score)
        self.flash = max(0.0, self.flash - dt)
        self.show_info()

    def draw(self):
        self.frame_start()
        g = self.game
        for i in range(30):                                                  # a few stars
            self.rect((i * 53) % 224, (i * 97) % 240, 1, 1, "#334")
        for (x, y) in g.shields:
            self.rect(x, y, 3, 3, "#3fb950")
        for (c, r) in g.aliens:
            ax, ay = g.alien_pos(c, r)
            self.sprite(ax, ay, ROW_SPRITES[r][g.anim], ROW_COLORS[r], 1.0)
        if g.ufo is not None:
            self.sprite(g.ufo[0], 24, UFO, "#f85149", 1.0)
        for b in g.bombs:
            self.rect(b[0] - 1, b[1], 2, 6, "#ffffff")
        if g.shot is not None:
            self.rect(g.shot[0] - 0.5, g.shot[1], 1.5, 6, "#ffffff")
        if not (self.flash > 0 and int(self.flash * 20) % 2):
            self.sprite(g.px - 6.5, g.PLAYER_Y, CANNON, "#7ee787", 1.0)
        self.line(0, 247, 224, 247, "#3fb950")
        if self.state == "ready":
            self.banner(["SPACE INVADERS", "Space: start"], "#7ee787")
        elif self.state == "dead":
            self.banner(["GAME OVER", f"score {g.score}   Space: again"], "#f85149")
        elif self.paused:
            self.banner(["PAUSED", "P to go on"])


# ============================================================================================ Pac-Man
GHOST_COLORS = {"blinky": "#ff3030", "pinky": "#ffa0d0", "inky": "#30d8ff", "clyde": "#ffa030"}


class PacmanApp(ArcadeGame):
    CELL = 16
    BASE = (ae.MAZE_W * 16, ae.MAZE_H * 16 + 8)
    TITLE = "Pac-Man"
    ID = "pacman"
    BG = "#000000"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = ae.Pacman()
        self.state = "ready"
        self.hint.config(text="Arrow keys or W A S D steer Pac-Man. Eat every dot. Big dots make the ghosts scared. P pauses.")
        self.set_best(0)
        self.show_info()
        self.start_loop()

    def show_info(self):
        g = self.game
        self.info.config(text=f"Score {g.score}   Lives {max(0, g.lives)}   Level {g.level}")

    def key_down(self, key):
        d = ARROWS.get(key)
        if d:
            if self.state == "ready":
                self.state = "play"
            if self.state == "play":
                self.game.steer(d)
        elif key in ("space", "Return"):
            if self.state == "ready":
                self.state = "play"
            elif self.state == "dead":
                self.game = ae.Pacman()
                self.state = "play"
            elif self.state == "won":
                self.game.next_level()
                self.state = "play"

    def update(self, dt):
        if self.state != "play":
            return
        for ev in self.game.step(dt):
            if ev == "over":
                self.state = "dead"
                self.set_best(self.game.score)
            elif ev == "cleared":
                self.state = "won"
                self.set_best(self.game.score)
        self.show_info()

    def draw(self):
        self.frame_start()
        g, s = self.game, self.CELL
        t = time.perf_counter()
        for (x, y) in g.walls:
            self.rect(x * s + 1, y * s + 1, s - 2, s - 2, "#10206a")
            for dx, dy, lx0, ly0, lx1, ly1 in ((0, -1, 0, 0, s, 0), (0, 1, 0, s, s, s), (-1, 0, 0, 0, 0, s), (1, 0, s, 0, s, s)):
                n = (x + dx, y + dy)
                if n not in g.walls and 0 <= n[0] < ae.MAZE_W and 0 <= n[1] < ae.MAZE_H:
                    self.line(x * s + lx0, y * s + ly0, x * s + lx1, y * s + ly1, "#3060ff", 2)
        for (x, y) in g.door:
            self.rect(x * s, y * s + s / 2 - 1, s, 3, "#ffb8de")
        for (x, y) in g.pellets:
            self.rect(x * s + s / 2 - 1, y * s + s / 2 - 1, 3, 3, "#ffd9a0")
        if int(t * 4) % 2 == 0:
            for (x, y) in g.power:
                self.oval(x * s + s / 2, y * s + s / 2, 5, "#ffd9a0")
        # ghosts
        for gh in g.ghosts:
            self.ghost(gh, t)
        p = g.pac
        px, py = p["x"] * s + s / 2, p["y"] * s + s / 2
        if g.dead_timer > 0:
            frac = 1 - g.dead_timer / 1.6
            ang = 360 * frac
            self.pie(px, py, 7, 90 + ang / 2, max(0, 360 - ang))
        else:
            open_ = abs(math.sin(g.mouth * math.pi)) * 40 + 4 if p["dir"] else 28
            face = {"R": 0, "U": 90, "L": 180, "D": 270, None: 0}[p["dir"] or g.want]
            self.pie(px, py, 7, face + open_ / 2, 360 - open_)
        if g.ready > 0 or self.state == "ready":
            self.text(ae.MAZE_W * s / 2, 11 * s + 8, "READY!", 12, "#ffff00")
        if self.state == "dead":
            self.banner(["GAME OVER", f"score {g.score}   Space: again"], "#f85149")
        elif self.state == "won":
            self.banner(["LEVEL CLEARED", "Space: next level"], "#edc22e")
        elif self.paused:
            self.banner(["PAUSED", "P to go on"])

    def pie(self, cx, cy, r, start, extent):
        k, ox, oy = self.k, self.ox, self.oy
        self.canvas.create_arc(ox + (cx - r) * k, oy + (cy - r) * k, ox + (cx + r) * k, oy + (cy + r) * k, start=start, extent=extent,
                               fill="#ffe600", outline="", style="pieslice")

    def ghost(self, gh, t):
        s = self.CELL
        x, y = gh["x"] * s + s / 2, gh["y"] * s + s / 2
        mode = gh["mode"]
        g = self.game
        if mode == "eyes":
            body = None
        elif mode == "fright":
            body = "#2121de" if not (g.fright < 2 and int(t * 6) % 2) else "#ffffff"
        else:
            body = GHOST_COLORS[gh["name"]]
        if body:
            r = 7
            self.oval(x, y - 1, r, body)
            self.rect(x - r, y - 1, 2 * r, r + 1, body)
            wob = int(t * 8) % 2
            for i in range(3):
                self.poly([(x - r + i * 14 / 3 + wob, y + r), (x - r + (i + 0.5) * 14 / 3, y + r - 3), (x - r + (i + 1) * 14 / 3 + wob, y + r)], "#000000")
        dx, dy = ae.DIRS.get(gh["dir"] or "L", (0, 0))
        for ex in (-3, 3):
            self.oval(x + ex, y - 2, 2.5, "#ffffff" if mode != "fright" else "#ffb8b8")
            if mode != "fright":
                self.oval(x + ex + dx, y - 2 + dy, 1.2, "#1010ff")


# ============================================================================================ Pinball
class PinballApp(ArcadeGame):
    BASE = (300, 520)
    TITLE = "Pinball"
    ID = "pinball"
    BG = "#10061e"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = ae.Pinball()
        self.state = "ready"
        self.hint.config(text="Z or Left arrow: left flipper.   / or Right arrow: right flipper.   Space starts.   P pauses.")
        self.set_best(0)
        self.show_info()
        self.start_loop()

    def show_info(self):
        self.info.config(text=f"Score {self.game.score}   Balls {max(0, self.game.balls_left)}")

    def key_down(self, key):
        if key in ("space", "Return"):
            if self.state == "ready":
                self.state = "play"
            elif self.state == "dead":
                self.game = ae.Pinball()
                self.state = "play"
                self.show_info()

    def update(self, dt):
        if self.state != "play":
            return
        h = self.held
        g = self.game
        g.left_up = any(k in h.keys for k in ("z", "Z", "Left", "Shift_L", "a", "A"))
        g.right_up = any(k in h.keys for k in ("slash", "Right", "Shift_R", "m", "M", "d", "D"))
        for ev in g.step(dt):
            if ev == "over":
                self.state = "dead"
                self.set_best(g.score)
        self.show_info()

    def draw(self):
        self.frame_start()
        g = self.game
        for (a, c) in g.WALLS:
            self.line(a[0], a[1], c[0], c[1], "#8a5cff", 4)
        for i, (bx, by, br) in enumerate(g.BUMPERS):
            lit = i in g.flash
            self.oval(bx, by, br, "#ffe600" if lit else "#ff3b8d", "#ffffff")
            self.oval(bx, by, br - 7, "#ffffff" if lit else "#8a1b4f")
        for side in "LR":
            a, c = g.flipper_seg(side)
            self.line(a[0], a[1], c[0], c[1], "#37d9ff", 9)
            self.oval(a[0], a[1], 4, "#ffffff")
        if g.ball is not None and self.state != "dead":
            b = g.ball
            self.oval(b["x"], b["y"], g.R, "#e8e8f0", "#ffffff")
            self.oval(b["x"] - 2, b["y"] - 2, 2, "#ffffff")
        self.text(150, 300, "PINBALL", 18, "#4a2a8a")
        if self.state == "ready":
            self.banner(["PINBALL", "Space: start"], "#37d9ff")
        elif self.state == "dead":
            self.banner(["GAME OVER", f"score {g.score}   Space: again"], "#f85149")
        elif self.paused:
            self.banner(["PAUSED", "P to go on"])


GAMES = {"2048": Game2048App, "snake": SnakeApp, "invaders": InvadersApp, "pacman": PacmanApp, "pinball": PinballApp}
