"""The Mini arcade's own games: 2048, Snake, Space Invaders, Pac-Man and Pinball (Minesweeper and Pong come from silly_games.py).
The rules are in toolbox_app/arcade_engine.py; this file is what you see and press. Everything is drawn on one canvas in the
game's own units and scaled to the window, so the picture grows when the window does."""
import math
import random
import time
import tkinter as tk

from toolbox_app import arcade_audio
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
        self.sound_on = tk.BooleanVar(value=bool(tool.cfg.get("arcade_sound", True)))
        arcade_audio.set_enabled(self.sound_on.get())
        tk.Checkbutton(bar, text="Sound", variable=self.sound_on, command=self._sound_changed).pack(side="right", padx=8)
        self.dts = []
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

    # ---- sound
    def _sound_changed(self):
        on = bool(self.sound_on.get())
        arcade_audio.set_enabled(on)
        self.tool.cfg["arcade_sound"] = on
        self.tool.save()
        self.canvas.focus_set()

    @staticmethod
    def sfx(name):
        return arcade_audio.play(name)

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
                                       font=(FONT, -max(8, round(size * k * 1.333)), "bold"))     # pixels, not points: points grow again with the Windows scaling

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
        self.dts = (self.dts + [dt])[-4:]                    # Tk wakes up unevenly (16 ms, 31 ms, 16 ms ...): moving by the average
        smooth = sum(self.dts) / len(self.dts)               # of the last frames keeps the motion even
        if not self.paused:
            self.update(smooth)
        self.draw_now()
        spent = int((time.perf_counter() - now) * 1000)
        self.later(max(1, self.FPS_MS - spent), self._loop)

    def update(self, dt):
        """Advance the game by dt seconds (subclasses)."""

    def leaving(self):
        """The person is leaving the game (subclasses keep what they want to pick up later)."""

    def close(self):
        try:
            self.leaving()
        except Exception:                                    # noqa: BLE001
            pass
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
    SLIDE_S = 0.12                                  # how long the tiles take to slide
    POP_S = 0.14                                    # the pop of a tile that was merged, and the new tile growing in
    CELL, GAP, X0, Y0 = 62, 6, 18, 58

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = ae.Game2048(best=self.best())
        self.keep_going = False
        self.anim = None                            # {"t0", "moves", "merged", "new", "before"} while the last move is still sliding
        saved = tool.cfg.get("game2048")
        if isinstance(saved, dict) and self.game.load(saved):
            self.keep_going = bool(saved.get("keep_going", False))
        tk.Button(self.bar, text="New game", command=self.new_game).pack(side="left", padx=8)
        self.hint.config(text="Arrow keys or W A S D slide the tiles. Equal tiles merge. Reach 2048!")
        self.swipe = None
        self.canvas.bind("<ButtonPress-1>", lambda e: (self.canvas.focus_set(), setattr(self, "swipe", (e.x, e.y))), add="+")
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.after_move()
        self.start_loop()
        self.draw_now()

    # ---- saving: the game is kept when the person leaves, and picked up again next time
    def save_state(self):
        st = self.game.state()
        st["keep_going"] = self.keep_going
        self.tool.cfg["game2048"] = st if not self.game.over else None
        self.tool.save()

    def leaving(self):
        self.save_state()

    def new_game(self):
        self.game.new_game()
        self.keep_going = False
        self.anim = None
        self.after_move()
        self.save_state()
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
        g = self.game
        before = [row[:] for row in g.grid]
        score = g.score
        if g.move(d):
            self.anim = {"t0": time.perf_counter(), "moves": list(g.last_moves), "merged": set(g.last_merged), "new": g.last_new, "before": before}
            self.sfx("merge" if g.score > score else "slide")
            if g.won and not self.keep_going:
                self.sfx("win")
            elif g.over:
                self.sfx("gameover")
            self.after_move()
            self.save_state()
            self.draw_now()

    def after_move(self):
        self.set_best(self.game.best)
        self.info.config(text=f"Score {self.game.score}")

    def update(self, dt):
        a = self.anim
        if a is not None and time.perf_counter() - a["t0"] > self.SLIDE_S + self.POP_S + 0.02:
            self.anim = None

    # ---- drawing
    def tile(self, x, y, v, scale=1.0, outline=""):
        bg, fg = TILE_COLORS.get(v, ("#3c3a32", "#ffffff"))
        cell = self.CELL * scale
        off = (self.CELL - cell) / 2
        self.rect(x + off, y + off, cell, cell, bg, outline)
        size = 20 if v < 100 else 16 if v < 1000 else 13
        self.text(x + self.CELL / 2, y + self.CELL / 2, str(v), size * scale, fg)

    def pos(self, r, c):
        return self.X0 + c * (self.CELL + self.GAP), self.Y0 + r * (self.CELL + self.GAP)

    def draw(self):
        self.frame_start()
        g = self.game
        self.text(150, 22, "2048", 22, "#edc22e")
        self.rect(10, 50, 280, 280, "#16293c", "#2a4a6a")
        for r in range(4):
            for c in range(4):
                x, y = self.pos(r, c)
                self.rect(x, y, self.CELL, self.CELL, TILE_COLORS[0][0])
        a = self.anim
        t = 0.0 if a is None else time.perf_counter() - a["t0"]
        if a is not None and t < self.SLIDE_S:                                  # sliding: every tile on its way
            k = t / self.SLIDE_S
            k = 1 - (1 - k) ** 2
            for (r0, c0), (r1, c1), v in a["moves"]:
                x0, y0 = self.pos(r0, c0)
                x1, y1 = self.pos(r1, c1)
                self.tile(x0 + (x1 - x0) * k, y0 + (y1 - y0) * k, v)
        else:
            q = 0.0 if a is None else (t - self.SLIDE_S) / self.POP_S
            for r in range(4):
                for c in range(4):
                    v = g.grid[r][c]
                    if not v:
                        continue
                    x, y = self.pos(r, c)
                    if a is not None and (r, c) == a["new"] and q < 1.0:        # the new tile grows in
                        self.tile(x, y, v, 0.3 + 0.7 * max(0.0, q), "#ffffff")
                    elif a is not None and (r, c) in a["merged"] and q < 1.0:   # a merged tile pops
                        self.tile(x, y, v, 1.0 + 0.16 * math.sin(math.pi * max(0.0, q)), "#ffffff")
                    else:
                        self.tile(x, y, v)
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
        self.state = "ready"                    # ready / play / dying (blinking) / dead
        self.acc = 0.0
        self.dying = 0.0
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
        self.dying = 0.0
        self.info.config(text="Score 0")

    def key_down(self, key):
        d = ARROWS.get(key)
        if d:
            if self.state == "ready":
                self.state = "play"
                self.sfx("start")
            if self.state == "play":
                self.game.turn(d)
        elif key in ("space", "Return"):
            if self.state in ("ready",):
                self.state = "play"
            elif self.state == "dead":
                self.restart()

    DYING_S = 1.0                               # the snake blinks this long before the end screen

    def update(self, dt):
        if self.state == "dying":
            self.dying += dt
            if self.dying >= self.DYING_S:
                self.state = "dead"
                self.sfx("gameover")
            return
        if self.state != "play":
            return
        self.acc += dt
        while self.acc >= self.game.interval() and self.state == "play":
            self.acc -= self.game.interval()
            r = self.game.step()
            if r == "eat":
                self.info.config(text=f"Score {self.game.score}")
                self.sfx("good")
            if not self.game.alive:
                self.set_best(self.game.score)
                if self.game.won:
                    self.state = "dead"
                    self.sfx("win")
                else:
                    self.state = "dying"
                    self.dying = 0.0
                    self.sfx("die")

    def draw(self):
        self.frame_start()
        g, s = self.game, self.CELL
        ox, oy = 40, 5
        self.rect(ox - 3, oy - 3, g.W * s + 6, g.H * s + 6, "#0a1a0a", "#3fb950" if g.walls else "#1f4d27")
        for x in range(g.W):
            for y in range(g.H):
                if (x + y) % 2 == 0:
                    self.rect(ox + x * s, oy + y * s, s, s, "#0d210d")
        hide = self.state == "dying" and int(self.dying / 0.13) % 2 == 1           # the blink: the snake is there, then it is not
        for i, (x, y) in enumerate(reversed(g.body)):
            head = i == len(g.body) - 1
            if hide:
                break
            self.rect(ox + x * s + 1, oy + y * s + 1, s - 2, s - 2, "#7ee787" if head else "#3fb950" if i % 2 else "#2ea043")
        hx, hy = g.body[0]
        for ex, ey in ((3, 4), (10, 4)) if g.dir in "UD" else ((4, 3), (4, 10)):
            if not hide:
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
        self.hint.config(text="Left / Right (or A / D) move, Space fires (one shot every 0.7 s), P pauses.")
        self.set_best(0)
        self.show_info()
        self.start_loop()

    def show_info(self):
        self.info.config(text=f"Score {self.game.score}   Lives {max(0, self.game.lives)}   Wave {self.game.level}")

    def key_down(self, key):
        if key in ("space", "Return"):
            if self.state == "ready":
                self.state = "play"
                self.sfx("start")
            elif self.state == "dead":
                self.game = ae.Invaders()
                self.state = "play"
                self.sfx("start")
                self.show_info()

    def update(self, dt):
        if self.state != "play":
            return
        h = self.held
        move = h.axis(("Left", "a", "A"), ("Right", "d", "D"))
        fire = "space" in h.keys
        for ev in self.game.step(dt, move, fire):
            if ev == "fire":
                self.sfx("shoot")
            elif ev == "hit":
                self.sfx("hit")
            elif ev == "ufo":
                self.sfx("jackpot")
            elif ev == "wave":
                self.sfx("levelup")
            if ev in ("lost_life",):
                self.flash = 0.4
                self.sfx("boom")
            if ev == "over":
                self.state = "dead"
                self.set_best(self.game.score)
                self.sfx("gameover")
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
        for shot in g.shots:
            self.rect(shot[0] - 0.5, shot[1], 1.5, 6, "#ffffff")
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
        self.chomp = False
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
                self.sfx("start")
            if self.state == "play":
                self.game.steer(d)
        elif key in ("space", "Return"):
            if self.state == "ready":
                self.state = "play"
                self.sfx("start")
            elif self.state == "dead":
                self.game = ae.Pacman()
                self.state = "play"
                self.sfx("start")
            elif self.state == "won":
                self.game.next_level()
                self.state = "play"
                self.sfx("start")

    def update(self, dt):
        if self.state != "play":
            return
        for ev in self.game.step(dt):
            if ev == "pellet":
                self.chomp = not self.chomp
                self.sfx("chomp" if self.chomp else "chomp2")
            elif ev == "power":
                self.sfx("power")
            elif ev == "ghost":
                self.sfx("ghost")
            elif ev == "fruit":
                self.sfx("fruit")
            elif ev == "died":
                self.sfx("die")
            if ev == "over":
                self.state = "dead"
                self.set_best(self.game.score)
                self.sfx("gameover")
            elif ev == "cleared":
                self.state = "won"
                self.set_best(self.game.score)
                self.sfx("win")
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
        if g.fruit is not None:
            self.fruit_sprite(g.fruit["name"], self.FRUIT_X * s + s / 2, self.FRUIT_Y * s + s / 2)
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
        for pop in g.popups:                                                     # "200", "50", "700" ... rising and fading out
            rise = pop["age"] * 14
            col = "#5ee8ff" if pop["age"] < 0.8 else "#2a8da0"
            self.text(pop["x"] * s + s / 2, pop["y"] * s + s / 2 - 8 - rise, pop["text"], 9, col)
        if g.ready > 0 or self.state == "ready":
            self.text(ae.MAZE_W * s / 2, 11 * s + 8, "READY!", 12, "#ffff00")
        if self.state == "dead":
            self.banner(["GAME OVER", f"score {g.score}   Space: again"], "#f85149")
        elif self.state == "won":
            self.banner(["LEVEL CLEARED", "Space: next level"], "#edc22e")
        elif self.paused:
            self.banner(["PAUSED", "P to go on"])

    FRUIT_X, FRUIT_Y = ae.Pacman.FRUIT_CELL

    def fruit_sprite(self, name, x, y):
        if name == "cherry":
            self.line(x - 3, y + 2, x + 1, y - 6, "#4caf50", 1)
            self.line(x + 4, y + 3, x + 1, y - 6, "#4caf50", 1)
            self.oval(x - 3, y + 3, 3.3, "#ff2a2a")
            self.oval(x + 4, y + 4, 3.3, "#ff2a2a")
        elif name == "strawberry":
            self.poly([(x - 5, y - 3), (x + 5, y - 3), (x, y + 7)], "#ff3b3b")
            self.rect(x - 4, y - 5, 8, 2, "#4caf50")
            for dx, dy in ((-2, 0), (2, 0), (0, 3)):
                self.rect(x + dx, y + dy, 1, 1, "#ffee88")
        elif name == "orange":
            self.oval(x, y + 1, 5, "#ff9a1a")
            self.rect(x - 1, y - 6, 3, 2, "#4caf50")
        elif name == "apple":
            self.oval(x - 2, y + 1, 4, "#e02424")
            self.oval(x + 2, y + 1, 4, "#e02424")
            self.rect(x - 1, y - 6, 1, 3, "#8b5a2b")
        elif name == "melon":
            self.oval(x, y, 5.5, "#4caf50")
            self.line(x - 4, y - 1, x + 4, y + 1, "#c8f0c0", 1)
            self.line(x - 3, y + 3, x + 3, y - 3, "#c8f0c0", 1)
        elif name == "galaxian":
            self.poly([(x - 6, y - 4), (x + 6, y - 4), (x, y + 6)], "#2a6aff")
            self.rect(x - 1, y - 6, 2, 5, "#ffe600")
        elif name == "bell":
            self.poly([(x - 5, y + 4), (x - 3, y - 4), (x + 3, y - 4), (x + 5, y + 4)], "#ffe600")
            self.oval(x, y + 5, 1.6, "#ffffff")
        else:                                                                    # the key
            self.oval(x - 1, y - 3, 3, "#5ee8ff")
            self.rect(x - 1.5, y - 1, 2, 8, "#5ee8ff")
            self.rect(x + 0.5, y + 4, 3, 1.5, "#5ee8ff")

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
    BG = "#070418"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = ae.Pinball()
        self.state = "ready"
        rng = random.Random(7)
        self.stars = [(rng.uniform(14, 286), rng.uniform(10, 440), rng.choice((0.6, 0.8, 1.0, 1.3)), rng.random() * 6.3) for _ in range(46)]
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
                self.sfx("start")
            elif self.state == "dead":
                self.game = ae.Pinball()
                self.state = "play"
                self.sfx("start")
                self.show_info()

    def update(self, dt):
        if self.state != "play":
            return
        h = self.held
        g = self.game
        was = (g.left_up, g.right_up)
        g.left_up = any(k in h.keys for k in ("z", "Z", "Left", "Shift_L", "a", "A"))
        g.right_up = any(k in h.keys for k in ("slash", "Right", "Shift_R", "m", "M", "d", "D"))
        if (g.left_up and not was[0]) or (g.right_up and not was[1]):
            self.sfx("flipper")
        for ev in g.step(dt):
            if ev == "bumper":
                self.sfx("bumper")
            elif ev == "sling":
                self.sfx("hit")
            elif ev == "lane":
                self.sfx("good")
            elif ev == "lanes":
                self.sfx("jackpot")
            elif ev == "lost":
                self.sfx("die")
            elif ev == "over":
                self.state = "dead"
                self.set_best(g.score)
                self.sfx("gameover")
        self.show_info()

    def draw(self):
        self.frame_start()
        g = self.game
        t = time.perf_counter()
        for (x, y, r, ph) in self.stars:                                         # a little starfield behind the table
            tw = 0.5 + 0.5 * math.sin(t * 1.6 + ph)
            col = "#" + "".join(f"{int(v):02x}" for v in (70 + 150 * tw, 80 + 150 * tw, 130 + 120 * tw))
            self.oval(x, y, r, col)
        self.oval(60, 330, 26, "#1a0f3d")                                         # a planet with a ring, just decoration
        self.oval(60, 330, 20, "#2b1a66")
        self.line(30, 338, 90, 322, "#4a35a0", 2)
        for (x0, x1), lit in zip(g.LANES, g.lanes):                               # the three lanes at the top
            self.rect(x0 + 6, 18, x1 - x0 - 12, 30, "#ffd23f" if lit else "#1c1448", "#8a5cff")
            self.oval((x0 + x1) / 2, 33, 5, "#fff6c0" if lit else "#3a2a80")
        for (a, c) in g.WALLS + g.GUIDES:
            self.line(a[0], a[1], c[0], c[1], "#3a1f8a", 7)
            self.line(a[0], a[1], c[0], c[1], "#8a5cff", 3)
        for i, ((a, c), (b2, d)) in enumerate(zip(g.SLINGS, g.SLING_BODY[1::2])):  # the kickers: a lit triangle
            on = i in g.sling_flash
            ax, ay = a
            cx, cy = c
            side = 1 if i == 0 else -1
            self.poly([(ax, ay), (ax, cy - 16), (cx, cy)], "#ffe600" if on else "#ff6a00", "#ffffff")
        for i, (bx, by, br) in enumerate(g.BUMPERS):                              # glowing mushroom bumpers
            lit = i in g.flash
            hues = ("#ff3b8d", "#37d9ff", "#a06bff", "#ffd23f", "#4cffb0", "#4cffb0")
            base = hues[i % len(hues)]
            self.oval(bx, by, br + 4, "#2a1860" if not lit else "#fff2a0")
            self.oval(bx, by, br, "#ffffff" if lit else base, "#ffffff")
            self.oval(bx, by, br * 0.55, base if lit else "#12072e")
            self.oval(bx - br * 0.3, by - br * 0.3, br * 0.18, "#ffffff")
        for side in "LR":
            a, c = g.flipper_seg(side)
            self.line(a[0], a[1], c[0], c[1], "#0a5a80", 11)
            self.line(a[0], a[1], c[0], c[1], "#37d9ff", 8)
            self.line(a[0], a[1] - 1, c[0], c[1] - 1, "#c6f6ff", 2)
            self.oval(a[0], a[1], 5, "#ffffff")
        if g.ball is not None and self.state != "dead":
            b = g.ball
            self.oval(b["x"] + 1.2, b["y"] + 1.5, g.R, "#000000")                  # shadow
            self.oval(b["x"], b["y"], g.R, "#dfe3f2", "#ffffff")
            self.oval(b["x"] - 2, b["y"] - 2.2, 2.2, "#ffffff")
        self.text(150, 300, "SPACE PINBALL", 12, "#3a2a8a")
        if self.state == "ready":
            self.banner(["PINBALL", "Space: start"], "#37d9ff")
        elif self.state == "dead":
            self.banner(["GAME OVER", f"score {g.score}   Space: again"], "#f85149")
        elif self.paused:
            self.banner(["PAUSED", "P to go on"])


GAMES = {"2048": Game2048App, "snake": SnakeApp, "invaders": InvadersApp, "pacman": PacmanApp, "pinball": PinballApp}
