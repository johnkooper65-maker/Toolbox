"""The Mini arcade's own games: 2048, Snake, Space Invaders, Pac-Man, Pinball and Solitaire (Klondike, part of the Card games in cardgames.py; Minesweeper and Pong come from silly_games.py).
The rules are in toolbox_app/arcade_engine.py; this file is what you see and press. Everything is drawn on one canvas in the
game's own units and scaled to the window, so the picture grows when the window does."""
import math
import random
import time
import tkinter as tk

from toolbox_app import arcade_audio
from toolbox_app import arcade_engine as ae
from toolbox_app import cards_engine as ce
from toolbox_app import dpi
from toolbox_app.silly_base import App
from toolbox_app.tools import cardart
from toolbox_app.tools.cardanim import CardAnim
from toolbox_app.tools.cardart import CardArt
from toolbox_app.tools.carddaily import DailyMode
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

    # ---- achievements (the arcade keeps them: see arcade_achievements.py)
    undo_used = False
    cell_used = False
    play_start = None

    def achieve(self, key, value=1, add=False):
        """Tell the arcade's achievements what happened in this game (a best number, or add=True for something that adds up)."""
        try:
            self.tool.note(self.ID, key, value, add)
        except Exception:                                    # noqa: BLE001 - never let this stop a game
            pass

    def track_reset(self, undo=False, secs=0.0, cell=False):
        """A card game was dealt (or picked up again): start counting how it is played (Undo used? free cell used? how long?)."""
        self.undo_used, self.cell_used = bool(undo), bool(cell)
        self.play_start = time.time() - float(secs or 0)

    def track_secs(self):
        return 0.0 if self.play_start is None else max(0.0, time.time() - self.play_start)

    def report_win(self):
        """A card game was won: the achievements hear how."""
        self.achieve("wins", 1, True)
        if getattr(self, "level", None) == "hard":
            self.achieve("win_hard")
        if not self.undo_used:
            self.achieve("win_noundo")
        if self.ID == "freecell" and not self.cell_used:
            self.achieve("win_nocells")
        if self.ID == "solitaire" and self.track_secs() < 300:
            self.achieve("win_fast")

    # ---- best score
    def best(self):
        b = self.tool.cfg.setdefault("best", {})
        return int(b.get(self.ID, 0) or 0)

    def set_best(self, score):
        self.achieve("score", score)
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

    def mask_outside(self):
        """Paint the black border again, over things that were drawn past the edge of the playing field (pipes, cars, logs coming in)."""
        c = self.canvas
        w, h = max(40, c.winfo_width()), max(40, c.winfo_height())
        x0, y0 = self.ox, self.oy
        x1, y1 = x0 + self.BASE[0] * self.k, y0 + self.BASE[1] * self.k
        for box in ((0, 0, x0, h), (x1, 0, w, h), (0, 0, w, y0), (0, y1, w, h)):
            if box[2] > box[0] and box[3] > box[1]:
                c.create_rectangle(*box, fill="#000000", outline="")

    def rect(self, x, y, w, h, fill, outline=""):
        k, ox, oy = self.k, self.ox, self.oy
        return self.canvas.create_rectangle(ox + x * k, oy + y * k, ox + (x + w) * k, oy + (y + h) * k, fill=fill, outline=outline)

    def oval(self, cx, cy, r, fill, outline=""):
        k, ox, oy = self.k, self.ox, self.oy
        return self.canvas.create_oval(ox + (cx - r) * k, oy + (cy - r) * k, ox + (cx + r) * k, oy + (cy + r) * k, fill=fill, outline=outline)

    def line(self, x0, y0, x1, y1, fill, width=1):
        k, ox, oy = self.k, self.ox, self.oy
        return self.canvas.create_line(ox + x0 * k, oy + y0 * k, ox + x1 * k, oy + y1 * k, fill=fill, width=max(1, width * k))

    def image(self, x, y, photo):
        """A picture (a Tk PhotoImage already made at the right pixel size) with its top left corner at (x, y)."""
        return self.canvas.create_image(self.ox + x * self.k, self.oy + y * self.k, image=photo, anchor="nw")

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
        try:
            showing = bool(self.frame.winfo_viewable())
        except tk.TclError:
            showing = True
        if not showing:                                      # another tool is on screen or the window is minimised: wait, do not run or paint
            self.last = now
            self.later(250, self._loop)
            return
        dt, self.last = min(0.1, now - self.last), now
        self.dts = (self.dts + [dt])[-4:]                    # Tk wakes up unevenly (16 ms, 31 ms, 16 ms ...): moving by the average
        smooth = sum(self.dts) / len(self.dts)               # of the last frames keeps the motion even
        moving = self.animating()
        if not self.paused:
            self.update(smooth)
        if moving or self.animating():                       # a game that is standing still is not painted 60 times a second for nothing
            self.draw_now()
        spent = int((time.perf_counter() - now) * 1000)
        self.later(max(1, self.FPS_MS - spent), self._loop)

    def animating(self):
        """True while the picture changes by itself (subclasses that wait for the player return False when nothing moves)."""
        return True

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
            self.achieve("moves", 1, True)
            self.achieve("tile", max(max(row) for row in g.grid))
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

    def animating(self):
        return self.anim is not None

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
    CHEAT = ("Ghost snake", "Go through the walls and through yourself.")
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
        self.game.ghost = self.cheating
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
                self.achieve("apples", 1, True)
                self.achieve("apples_game", self.game.apples)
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
    CHEAT = ("Calm aliens", "The aliens hardly ever drop a bomb.")
    BASE = (224, 256)
    TITLE = "Space Invaders"
    ID = "invaders"
    BG = "#000010"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = ae.Invaders()
        self.state = "ready"
        self.flash = 0.0
        self.hint.config(text="Left / Right (or A / D) move, Space fires (one shot every 0.55 s), P pauses.")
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
        self.game.calm = self.cheating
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
                self.achieve("ufo", 1, True)
            elif ev == "wave":
                self.sfx("levelup")
                self.achieve("wave", self.game.level)
            if ev in ("lost_life",):
                self.flash = 0.4
                self.sfx("boom")
            if ev == "over":
                self.state = "dead"
                self.set_best(self.game.score)
                self.sfx("gameover")
        self.flash = max(0.0, self.flash - dt)
        self.achieve("score", self.game.score)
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
    CHEAT = ("Freeze ghosts", "The ghosts stand still and cannot hurt Pac-Man.")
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
        self.hint.config(text="Arrow keys or W A S D steer Pac-Man. Eat every dot. Big dots make the ghosts scared. From level 3 every maze is new. P pauses.")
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
        self.game.cheat_freeze = self.cheating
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
                self.achieve("ghosts", 1, True)
            elif ev == "fruit":
                self.sfx("fruit")
                self.achieve("fruit", 1, True)
            elif ev == "died":
                self.sfx("die")
            if ev == "over":
                self.state = "dead"
                self.set_best(self.game.score)
                self.sfx("gameover")
            elif ev == "cleared":
                self.state = "won"
                self.achieve("clears", 1, True)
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
            body = GHOST_COLORS[gh["name"]] if not g.cheat_freeze else "#8fe3ff"          # frozen: ice blue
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
    CHEAT = ("Ball saver", "The ball cannot drain: it bounces back off the floor.")
    BASE = (330, 520)
    TITLE = "Pinball"
    ID = "pinball"
    BG = "#070418"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = ae.Pinball()
        self.state = "ready"
        rng = random.Random(7)
        self.stars = [(rng.uniform(14, 280), rng.uniform(10, 440), rng.choice((0.6, 0.8, 1.0, 1.3)), rng.random() * 6.3) for _ in range(46)]
        self.trail = []                                                         # where the ball just was (a faint trail behind it)
        self.roll = 0.0                                                         # how far the ball has turned (the reflection on it moves)
        self.armed = False                                                      # the plunger answers a fresh press of Space, not the one that started the game
        self.hint.config(text="Z or Left arrow: left flipper.   / or Right arrow: right flipper.   Hold Space and let go to launch.   P pauses.")
        self.set_best(0)
        self.show_info()
        self.start_loop()

    def show_info(self):
        self.info.config(text=f"Score {self.game.score}   Balls {max(0, self.game.balls_left)}")

    def key_down(self, key):
        if key in ("space", "Return"):
            if self.state == "ready":
                self.state = "play"
                self.armed = False
                self.sfx("start")
            elif self.state == "dead":
                self.game = ae.Pinball()
                self.state = "play"
                self.armed = False
                self.trail = []
                self.sfx("start")
                self.show_info()

    def update(self, dt):
        self.game.saver = self.cheating
        if self.state != "play":
            return
        h = self.held
        g = self.game
        was = (g.left_up, g.right_up)
        g.left_up = any(k in h.keys for k in ("z", "Z", "Left", "Shift_L", "a", "A"))
        g.right_up = any(k in h.keys for k in ("slash", "Right", "Shift_R", "m", "M", "d", "D"))
        space = any(k in h.keys for k in ("space", "Return"))
        if not space:
            self.armed = True                                                   # the key that started the game is up: the plunger can be used
        g.pull = space and self.armed
        if (g.left_up and not was[0]) or (g.right_up and not was[1]):
            self.sfx("flipper")
        for ev in g.step(dt):
            if ev == "bumper":
                self.sfx("bumper")
                self.achieve("bumpers", 1, True)
            elif ev == "sling":
                self.sfx("hit")
            elif ev == "launch":
                self.sfx("launch")
            elif ev == "lane":
                self.sfx("good")
            elif ev == "lanes":
                self.sfx("jackpot")
                self.achieve("lanes", 1, True)
            elif ev == "lost":
                self.sfx("die")
                self.trail = []
            elif ev == "over":
                self.state = "dead"
                self.set_best(g.score)
                self.sfx("gameover")
        b = g.ball
        if b is not None and not g.waiting:
            self.roll += (b["vx"] * dt) / g.R
            self.trail.append((b["x"], b["y"]))
            del self.trail[:-7]
        else:
            self.trail = []
        self.show_info()

    # ---- drawing helpers in game units
    def tube(self, pts, dark="#1a0f4a", mid="#5b3fd0", light="#b9a6ff", width=7.0):
        """A glowing tube along the points (a neon rail)."""
        k, ox, oy = self.k, self.ox, self.oy
        flat = []
        for x, y in pts:
            flat += [ox + x * k, oy + y * k]
        for col, w in ((dark, width), (mid, width * 0.55), (light, width * 0.18)):
            self.canvas.create_line(*flat, fill=col, width=max(1, w * k), capstyle="round", joinstyle="round")

    def shaded(self, cx, cy, r, colors, outline=""):
        """A ball-like shape: rings from dark at the edge to light near a corner (cheap shading)."""
        n = len(colors)
        for i, col in enumerate(colors):
            f = 1.0 - i / n * 0.72
            off = (1.0 - f) * r * 0.45
            self.oval(cx - off, cy - off, r * f, col, outline if i == 0 else "")

    def draw(self):
        self.frame_start()
        g = self.game
        t = time.perf_counter()
        bw, bh = self.BASE
        for i in range(16):                                                       # the sky of the table: a soft gradient
            col = "#%02x%02x%02x" % (8 + i * 1, 4 + i * 1, 28 + i * 3)
            self.rect(0, i * bh / 16, bw, bh / 16 + 1, col)
        for (x, y, r, ph) in self.stars:                                         # a little starfield behind the table
            tw = 0.5 + 0.5 * math.sin(t * 1.6 + ph)
            col = "#" + "".join(f"{int(v):02x}" for v in (70 + 150 * tw, 80 + 150 * tw, 130 + 120 * tw))
            self.oval(x, y, r, col)
        self.oval(60, 330, 28, "#150c33")                                         # a planet with a ring, just decoration
        self.oval(58, 328, 24, "#231659")
        self.oval(52, 322, 17, "#33218a")
        self.oval(47, 316, 7, "#4a35b0")
        self.line(26, 342, 94, 318, "#6a52d0", 2)
        self.rect(g.GATE[0][0] + 1, 0, bw - g.GATE[0][0] - 1, bh, "#0b0626")       # the plunger lane
        for (x0, x1), lit in zip(g.LANES, g.lanes):                               # the three lanes at the top
            self.rect(x0 + 5, 17, x1 - x0 - 10, 32, "#3a2d00" if lit else "#120c33", "#8a5cff")
            self.rect(x0 + 8, 20, x1 - x0 - 16, 26, "#ffd23f" if lit else "#1c1448")
            self.oval((x0 + x1) / 2, 33, 6 if lit else 4.5, "#fff6c0" if lit else "#3a2a80")
            if lit:
                self.oval((x0 + x1) / 2, 33, 10, "#6a5410")
                self.oval((x0 + x1) / 2, 33, 6, "#fff6c0")
        for (a, c) in g.WALLS + g.GUIDES:                                         # the rails: glowing tubes with round ends
            self.tube([a, c])
        if g.gate:
            self.tube(list(g.GATE), "#3a1f8a", "#ff7ab8", "#ffd0e6", 4.0)
        for i, ((a, c), (b2, d)) in enumerate(zip(g.SLINGS, g.SLING_BODY[1::2])):  # the kickers: a lit triangle
            on = i in g.sling_flash
            ax, ay = a
            cx, cy = c
            tri = [(ax, ay), (ax, cy - 16), (cx, cy)]
            self.poly(tri, "#7a2a00" if not on else "#ffffff", "#ffb347" if not on else "#ffffff")
            inner = [(ax + (4 if i == 0 else -4), ay + 12), (ax + (4 if i == 0 else -4), cy - 20), (cx + (-6 if i == 0 else 6), cy - 4)]
            self.poly(inner, "#ff6a00" if not on else "#ffe600")
            self.line(ax + (2 if i == 0 else -2), ay + 6, ax + (2 if i == 0 else -2), cy - 20, "#ffd9a0", 1)
        hues = ("#ff3b8d", "#37d9ff", "#a06bff", "#ffd23f", "#4cffb0", "#4cffb0")
        for i, (bx, by, br) in enumerate(g.BUMPERS):                              # glowing mushroom bumpers, lit from above
            lit = i in g.flash
            base = hues[i % len(hues)]
            self.oval(bx + 1.5, by + 2.5, br + 5, "#05020f")                      # shadow
            self.oval(bx, by, br + 6, "#fff2a0" if lit else "#2a1860")           # glow ring
            self.oval(bx, by, br + 3, "#ffffff" if lit else "#4a2fa0")
            self.oval(bx, by, br, "#ffffff" if lit else base, "#ffffff")
            self.oval(bx, by + br * 0.12, br * 0.72, base if lit else "#12072e")
            self.oval(bx - br * 0.05, by - br * 0.1, br * 0.5, "#ffffff" if lit else base)
            self.oval(bx - br * 0.32, by - br * 0.36, br * 0.2, "#ffffff")
        for side in "LR":                                                         # flippers: tapered, metal blue, with a bright edge
            a, c = g.flipper_seg(side)
            dx, dy = c[0] - a[0], c[1] - a[1]
            ln = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / ln, dx / ln
            w0, w1 = 6.5, 3.6
            quad = [(a[0] + nx * w0, a[1] + ny * w0), (c[0] + nx * w1, c[1] + ny * w1), (c[0] - nx * w1, c[1] - ny * w1), (a[0] - nx * w0, a[1] - ny * w0)]
            self.oval(c[0], c[1], w1, "#0a5a80")
            self.oval(a[0], a[1], w0, "#0a5a80")
            self.poly(quad, "#0a5a80")
            quad2 = [(a[0] + nx * (w0 - 2), a[1] + ny * (w0 - 2)), (c[0] + nx * (w1 - 1.2), c[1] + ny * (w1 - 1.2)),
                     (c[0] - nx * (w1 - 1.2), c[1] - ny * (w1 - 1.2)), (a[0] - nx * (w0 - 2), a[1] - ny * (w0 - 2))]
            self.poly(quad2, "#2fb8ff")
            self.line(a[0] + nx * (w0 - 3.5), a[1] + ny * (w0 - 3.5), c[0] + nx * (w1 - 2), c[1] + ny * (w1 - 2), "#c6f6ff", 1.4)
            self.oval(a[0], a[1], 3.2, "#e8fbff")
            self.oval(a[0], a[1], 1.4, "#37506a")
        self.plunger_draw(g)
        if g.ball is not None and self.state != "dead":
            self.ball_draw(g)
        self.text(150, 300, "SPACE PINBALL", 12, "#2c2070")
        if self.state == "play" and g.waiting and g.ball is not None:
            pw = g.plunger
            self.rect(70, 450, 160, 8, "#1c1448", "#8a5cff")                      # the launch power
            self.rect(71, 451, 158 * pw, 6, "#ffd23f" if pw > 0.75 else "#37d9ff")
            if int(t * 2.5) % 2 == 0 or pw > 0:
                self.text(150, 438, "HOLD SPACE, LET GO TO LAUNCH", 7.5, "#c8bfff")
        if self.state == "ready":
            self.banner(["PINBALL", "Space: start"], "#37d9ff")
        elif self.state == "dead":
            self.banner(["GAME OVER", f"score {g.score}   Space: again"], "#f85149")
        elif self.paused:
            self.banner(["PAUSED", "P to go on"])

    def plunger_draw(self, g):
        x, y0 = g.PLUNGER
        pull = g.plunger * g.PULL if g.waiting else 0.0
        top = y0 + g.R + 1 + pull                                                 # the top of the plunger head
        self.rect(x - 2, 478 + pull, 4, 22, "#8a93a8")                           # rod
        self.rect(x - 8, 500, 16, 8, "#b8c0d4", "#ffffff")                       # knob
        n = 7
        for i in range(n):                                                        # the spring
            ya = top + 3 + (478 + pull - top) * i / n
            yb = top + 3 + (478 + pull - top) * (i + 1) / n
            self.line(x - 7 if i % 2 == 0 else x + 7, ya, x + 7 if i % 2 == 0 else x - 7, yb, "#d0d6e6", 1.2)
        self.rect(x - 9, top, 18, 3, "#dfe4f2")                                  # the head

    def ball_draw(self, g):
        b = g.ball
        x, y, r = b["x"], b["y"], g.R
        for i, (tx, ty) in enumerate(self.trail[:-1]):                            # a faint trail
            q = (i + 1) / len(self.trail)
            self.oval(tx, ty, r * (0.35 + 0.5 * q), "#%02x%02x%02x" % (int(18 + 26 * q), int(14 + 24 * q), int(48 + 50 * q)))
        self.oval(x + 1.8, y + 2.4, r, "#05020f")                                 # shadow
        self.oval(x, y, r + 0.6, "#2c3242")                                       # steel: dark rim, then lighter towards the lit corner
        self.shaded(x, y, r, ["#5d667c", "#7d879e", "#a2abc0", "#c6cde0", "#e4e9f6"])
        k, ox, oy = self.k, self.ox, self.oy
        self.canvas.create_arc(ox + (x - r * 0.78) * k, oy + (y - r * 0.78) * k, ox + (x + r * 0.78) * k, oy + (y + r * 0.78) * k,
                               start=(self.roll * 57.3) % 360, extent=70, style="arc", outline="#3a4256", width=max(1, 1.3 * k))   # the reflection turns with the ball
        self.oval(x - r * 0.38, y - r * 0.42, r * 0.26, "#ffffff")                # the shine
        self.oval(x + r * 0.35, y + r * 0.4, r * 0.12, "#9ad0ff")                 # light from the table on the underside


# ============================================================================================ Solitaire
class SolitaireApp(DailyMode, CardAnim, CardArt, ArcadeGame):
    """Klondike. Drag cards (or double-click / right-click to send one up), click the stock to turn cards over. The picture is only drawn
    when something changes, and a drag just moves the picked-up cards, so the game uses no time while you think."""
    BASE = (700, 520)
    TITLE = "Klondike"
    ID = "solitaire"
    PARENT = "cards"                                # opened from the Card games screen
    BG = "#0d4a2b"
    CW, CH = 80, 108
    X0, PITCH = 20, 96.67
    TOP_Y, TAB_Y, FLOOR = 22, 152, 512
    HID_STEP, UP_STEP, UP_MIN = 10, 26, 15
    FAN = 18                                        # how far each of the three waste cards sticks out in draw-3
    DOUBLE_S = 0.4

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.apply_style()
        self.setup_daily("klondike")
        self.level = self.daily["level"] if self.daily else cardart.get_level(tool.cfg, "klondike")
        self.game = ae.Solitaire(draw_n=ce.level_info("klondike", self.level)["draw_n"],
                                 deal_seed=self.daily["seed"] if self.daily else ce.pick_seed("klondike", self.level))
        saved = None if self.daily else tool.cfg.get("solitaire")
        # a saved game is picked up only when its deal is one of the solved ones (a game saved by an older version has no such deal: it is dropped)
        if isinstance(saved, dict) and saved.get("level") in ce.LEVELS["klondike"] and saved.get("deal_seed") in ce.pool("klondike", saved["level"]):
            keep = ae.Solitaire(draw_n=ce.level_info("klondike", saved["level"])["draw_n"], deal_seed=saved["deal_seed"])
            if keep.load(saved):
                self.game, self.level = keep, saved["level"]
                cardart.set_level(tool.cfg, "klondike", self.level)
                self.track_reset(saved.get("undo", True), saved.get("secs", 0))             # (a game saved by an older version: Undo may have been used)
        self.track_reset()
        self.drag = None
        self.marks = []                             # [(x, y, w, h)] a hint is showing
        self.mark_job = None
        self.fly = None                             # the winning cards on their way
        self.auto = False
        self.save_job = None
        self.stuck = self.game.stuck()
        self.last_click = (0.0, None)
        tk.Button(self.bar, text="Restart" if self.daily else "New game", command=self.new_game).pack(side="left", padx=(8, 2))
        self.undo_btn = tk.Button(self.bar, text="Undo", command=self.undo)
        self.undo_btn.pack(side="left", padx=2)
        self.hint_btn = tk.Button(self.bar, text=self.hint_label(), command=self.show_hint)
        self.hint_btn.pack(side="left", padx=2)
        self.draw_btn = tk.Button(self.bar, command=self.toggle_level)
        if not self.daily:
            self.draw_btn.pack(side="left", padx=2)
        c = self.canvas
        c.bind("<ButtonPress-1>", self.press, add="+")
        c.bind("<B1-Motion>", self.motion)
        c.bind("<ButtonRelease-1>", self.release)
        c.bind("<Button-3>", self.right_click)
        self.refresh_labels()
        self.draw_now()
        if self.game.won():
            self.game.new_game()
            self.refresh_labels()
            self.draw_now()
        elif self.game.can_finish():
            self.start_auto()

    # ------------------------------------------------------------ geometry (game units)
    def colx(self, i):
        return self.X0 + i * self.PITCH

    def waste_cards(self):
        n = self.game.draw_n
        return self.game.waste[-n:] if n == 3 else self.game.waste[-1:]

    def waste_x(self, k):
        return self.colx(1) + k * self.FAN

    def col_ys(self, c):
        """The top of every card of column c, and the step used."""
        g = self.game
        pile = g.tab[c]
        hid = min(g.hidden[c], len(pile))
        ups = len(pile) - hid
        step = self.UP_STEP
        if ups > 1:
            room = self.FLOOR - self.TAB_Y - self.CH - hid * self.HID_STEP
            step = max(self.UP_MIN, min(self.UP_STEP, room / (ups - 1)))
        ys, y = [], self.TAB_Y
        for i in range(len(pile)):
            ys.append(y)
            y += self.HID_STEP if i < hid else step
        return ys

    def src_rect(self, src):
        """(x, y, w, h) of the card(s) at src on screen."""
        g = self.game
        if src[0] == "w":
            return self.waste_x(max(0, len(self.waste_cards()) - 1)), self.TOP_Y, self.CW, self.CH
        if src[0] == "f":
            return self.colx(3 + src[1]), self.TOP_Y, self.CW, self.CH
        if src[0] == "t":
            ys = self.col_ys(src[1])
            top = ys[src[2]]
            return self.colx(src[1]), top, self.CW, ys[-1] + self.CH - top
        return self.colx(0), self.TOP_Y, self.CW, self.CH

    def dst_rect(self, dst):
        if dst[0] == "f":
            return self.colx(3 + dst[1]), self.TOP_Y, self.CW, self.CH
        pile = self.game.tab[dst[1]]
        if not pile:
            return self.colx(dst[1]), self.TAB_Y, self.CW, self.CH
        ys = self.col_ys(dst[1])
        return self.colx(dst[1]), ys[-1], self.CW, self.CH

    def to_units(self, ex, ey):
        return (ex - self.ox) / self.k, (ey - self.oy) / self.k

    def stock_pos(self):
        return self.colx(0), self.TOP_Y

    def hit(self, gx, gy):
        """What is under this point: ("s",), ("w",), ("f", suit), ("t", col, idx), ("tcol", col) for an empty column, or None."""
        g = self.game
        CW, CH = self.CW, self.CH
        if self.colx(0) <= gx <= self.colx(0) + CW and self.TOP_Y <= gy <= self.TOP_Y + CH:
            return ("s",)
        if g.waste:
            x = self.waste_x(max(0, len(self.waste_cards()) - 1))
            if x <= gx <= x + CW and self.TOP_Y <= gy <= self.TOP_Y + CH:
                return ("w",)
        for s in range(4):
            x = self.colx(3 + s)
            if x <= gx <= x + CW and self.TOP_Y <= gy <= self.TOP_Y + CH:
                return ("f", s)
        for c in range(g.COLS):
            if not (self.colx(c) <= gx <= self.colx(c) + CW):
                continue
            pile = g.tab[c]
            if not pile:
                if self.TAB_Y <= gy <= self.TAB_Y + CH:
                    return ("tcol", c)
                continue
            ys = self.col_ys(c)
            for i in range(len(pile) - 1, -1, -1):
                bottom = ys[i] + (CH if i == len(pile) - 1 else ys[i + 1] - ys[i])
                if ys[i] <= gy <= bottom:
                    return ("t", c, i)
        return None

    # ------------------------------------------------------------ what is shown
    def refresh_labels(self):
        g = self.game
        self.info.config(text=f"Score {g.score}   Moves {g.moves}")
        self.draw_btn.config(text="Level: " + self.level.capitalize() + (" (draw 3)" if self.level == "hard" else " (draw 1)"))
        self.undo_btn.config(state="normal" if g.history and not self.fly else "disabled")
        self.best_label.config(text=f"Best {self.best()}")
        self.hint.config(text="Drag cards, or double-click one to send it up. Click the stock to turn over. U undo, H hint, N new game.")

    def toggle_level(self):
        if self.daily:
            return
        self.level = cardart.next_level("klondike", self.level)
        cardart.set_level(self.tool.cfg, "klondike", self.level)
        self.tool.save()
        if self.game.moves == 0:
            self.new_game()
        else:
            self.refresh_labels()
            self.hint.config(text=ce.LEVEL_TEXT["klondike"][self.level] + " - it starts with the next new game.")
        self.canvas.focus_set()

    def draw(self):
        self.frame_start()
        g = self.game
        c = self.canvas
        k, ox, oy = self.k, self.ox, self.oy
        CW, CH = self.CW, self.CH
        # stock and waste
        if g.stock:
            self.back(self.colx(0), self.TOP_Y)
            self.text(self.colx(0) + CW / 2, self.TOP_Y + CH + 11, str(len(g.stock)), 9, "#9fd4b4")
        else:
            self.slot(self.colx(0), self.TOP_Y, "↻" if g.waste else "")
        dragging = self.drag if self.drag and self.drag.get("moved") else None
        shown = self.waste_cards()
        if shown:
            for j, n in enumerate(shown):
                if dragging and dragging["src"] == ("w",) and j == len(shown) - 1:
                    continue
                self.card(self.waste_x(j), self.TOP_Y, n)
            if dragging and dragging["src"] == ("w",) and len(shown) == 1 and len(g.waste) > 1:
                self.card(self.waste_x(0), self.TOP_Y, g.waste[-2])
        # foundations
        for s in range(4):
            x = self.colx(3 + s)
            pile = g.found[s]
            if dragging and dragging["src"] == ("f", s):
                pile = pile[:-1]
            if pile:
                self.card(x, self.TOP_Y, pile[-1])
            else:
                self.slot(x, self.TOP_Y)
                self.suit(x + CW / 2, self.TOP_Y + CH / 2, 16, s, self.SLOT_LINE)
        # the columns
        for col in range(g.COLS):
            pile = g.tab[col]
            if not pile:
                self.slot(self.colx(col), self.TAB_Y)
                continue
            ys = self.col_ys(col)
            stop = len(pile)
            if dragging and dragging["src"][0] == "t" and dragging["src"][1] == col:
                stop = dragging["src"][2]
            for i in range(stop):
                if i < g.hidden[col]:
                    self.back(self.colx(col), ys[i])
                else:
                    self.card(self.colx(col), ys[i], pile[i], (ys[i + 1] - ys[i]) if i + 1 < len(pile) else None)
        # hint
        for (x, y, w, h) in self.marks:
            c.create_rectangle(ox + x * k - 2, oy + y * k - 2, ox + (x + w) * k + 2, oy + (y + h) * k + 2, outline="#ffe94a", width=max(2, int(3 * k)))
        # the picked-up cards, last so they are on top
        if dragging:
            last = max(c.find_all(), default=0)
            for j, n in enumerate(dragging["cards"]):
                self.card(dragging["x"], dragging["y"] + j * min(self.UP_STEP, 28), n)
            for item in c.find_all():
                if item > last:
                    c.addtag_withtag("drag", item)
        if self.fly is not None:
            for f in self.fly["cards"]:
                self.card(f["x"], f["y"], f["n"])
                self.gold_sparkles(f["x"], f["y"])
            self.text(self.BASE[0] / 2, 330, "YOU WON!", 34, "#ffe94a")
            if self.daily:
                for i, line in enumerate(self.daily_lines()):
                    self.text(self.BASE[0] / 2, 368 + i * 22, line, 12 if i == 0 else 13, "#ffffff" if i == 0 else "#6bff6b")
            else:
                self.text(self.BASE[0] / 2, 370, f"Score {g.score}    N: new game", 12, "#ffffff")
        elif self.stuck:
            self.banner(["NO MOVES LEFT", "U: undo   N: new game"], "#f85149")

    # ------------------------------------------------------------ the mouse
    def press(self, e):
        self.canvas.focus_set()
        if self.fly is not None:
            return
        self.end_anim()
        self.clear_marks()
        self.drag = None
        gx, gy = self.to_units(e.x, e.y)
        h = self.hit(gx, gy)
        if h is None:
            return
        now = time.perf_counter()
        if h[0] == "s":
            self.last_click = (0.0, None)
            self.do_draw()
            return
        if h[0] == "tcol":
            return
        src = h
        if not self.game.lift(src):
            return
        double = self.last_click[1] == src and now - self.last_click[0] < self.DOUBLE_S
        self.last_click = (0.0, None) if double else (now, src)
        if double:
            self.send_up(src)
            return
        x, y, _w, _h = self.src_rect(src)
        self.drag = {"src": src, "cards": self.game.lift(src), "dx": gx - x, "dy": gy - y, "x": x, "y": y, "start": (e.x, e.y), "last": (e.x, e.y), "moved": False}

    def motion(self, e):
        d = self.drag
        if not d:
            return
        if not d["moved"]:
            if abs(e.x - d["start"][0]) + abs(e.y - d["start"][1]) < 5:
                return
            d["moved"] = True
            self.last_click = (0.0, None)
            self.draw_now()                                  # the picked-up cards come out of their pile
        gx, gy = self.to_units(e.x, e.y)
        nx, ny = gx - d["dx"], gy - d["dy"]
        try:
            self.canvas.move("drag", (nx - d["x"]) * self.k, (ny - d["y"]) * self.k)
        except tk.TclError:
            return
        d["x"], d["y"] = nx, ny

    def release(self, e):
        d, self.drag = self.drag, None
        if not d or not d["moved"]:
            return
        dst = self.drop_target(d)
        old = self.drag_snap(d, min(self.UP_STEP, 28))
        if dst is not None and self.go(d["src"], dst, old):
            return
        self.sfx("back")
        self.animate(old)                                     # back where they came from

    def drop_target(self, d):
        """The place the picked-up cards were dropped on (the one they cover most of, among the places they may go)."""
        g = self.game
        x, y = d["x"], d["y"]
        best, best_area = None, self.CW * self.CH * 0.12
        cands = [("t", c) for c in range(g.COLS)] + [("f", s) for s in range(4)]
        for dst in cands:
            if not g.can_move(d["src"], dst):
                continue
            rx, ry, rw, rh = self.dst_rect(dst)
            if dst[0] == "t" and g.tab[dst[1]]:
                rh = self.FLOOR - ry                         # anywhere over the pile counts
            w = min(x + self.CW, rx + rw) - max(x, rx)
            h = min(y + self.CH, ry + rh) - max(y, ry)
            if w > 0 and h > 0 and w * h > best_area:
                best, best_area = dst, w * h
        return best

    def right_click(self, e):
        if self.fly is not None:
            return
        h = self.hit(*self.to_units(e.x, e.y))
        if h and h[0] in ("w", "t") and self.game.lift(h):
            self.send_up(h)

    # ------------------------------------------------------------ doing things
    def after_change(self, old=None, undo=False):
        g = self.game
        self.stuck = g.stuck()
        self.refresh_labels()
        self.schedule_save()
        dur = self.animate(old, undo=undo) if old else 0.0
        if not old:
            self.draw_now()
        if g.won():
            self.later(int(dur * 1000) + 60, self.win_after)
        elif g.can_finish():
            self.start_auto(dur)

    def win_after(self):
        if self.game.won() and self.fly is None:
            self.win()

    def go(self, src, dst, old=None):
        self.end_anim()
        old = old or self.snap()
        r = self.game.move(src, dst)
        if not r:
            return False
        self.sfx({"found": "good", "tab": "place", "flip": "tile"}[r])
        self.after_change(old)
        return True

    def send_up(self, src):
        """Double-click: to its foundation if it fits, else onto the first column that takes it."""
        g = self.game
        self.end_anim()
        old = self.snap()
        if g.to_found(src):
            self.sfx("good")
            self.after_change(old)
            return True
        cards = g.lift(src)
        if cards:
            for c in range(g.COLS):
                if g.can_move(src, ("t", c)) and not (not g.tab[c] and src[0] == "t" and src[2] == 0):
                    return self.go(src, ("t", c))
        self.sfx("error")
        return False

    def do_draw(self):
        self.end_anim()
        old = self.snap()
        r = self.game.draw()
        if r:
            self.sfx("slide" if r == "draw" else "back")
            self.after_change(old)
        else:
            self.sfx("error")

    def undo(self):
        if self.fly is not None:
            return
        self.auto = False
        self.end_anim()
        old = self.snap()
        if self.game.undo():
            self.undo_used = True
            self.sfx("back")
            self.after_change(old, undo=True)
        self.canvas.focus_set()

    def new_game(self):
        if not self.daily_ok_to_drop("restart"):
            return
        self.auto = False
        self.fly = None
        self.clear_marks()
        self.end_anim()
        old = self.snap()
        seed = self.daily["seed"] if self.daily else ce.pick_seed("klondike", self.level, avoid=(self.game.deal_seed,))     # always a deal that a solver has won
        self.game.new_game(ce.level_info("klondike", self.level)["draw_n"], deal_seed=seed)
        self.track_reset()
        self.stuck = False
        self.refresh_labels()
        self.save_state()
        self.animate(old, origin=self.stock_pos(), fresh=True, stagger=0.011)
        self.canvas.focus_set()

    def key_down(self, key):
        if key in ("n", "N"):
            self.new_game()
        elif self.fly is not None:
            return
        elif key in ("u", "U"):
            self.undo()
        elif key in ("h", "H"):
            self.show_hint()
        elif key in ("space", "d", "D"):
            self.do_draw()
        elif key in ("a", "A") and self.game.can_finish():
            self.start_auto()

    # ------------------------------------------------------------ the hint
    def clear_marks(self):
        if self.mark_job is not None:
            try:
                self.tool.after_cancel(self.mark_job)
            except tk.TclError:
                pass
            self.mark_job = None
        self.marks = []

    def show_hint(self):
        if self.fly is not None or self.hint_refused():
            return
        self.clear_marks()
        h = self.game.hint()
        if h is None:
            self.sfx("error")
            self.hint.config(text="No moves left. Undo, or start a new game.")
        else:
            self.hint_spent()
            src, dst = h
            if src[0] == "s":
                x, y = self.colx(0), self.TOP_Y
                self.marks = [(x, y, self.CW, self.CH)]
            else:
                self.marks = [self.src_rect(src), self.dst_rect(dst)]
            self.sfx("menu_move")
            self.mark_job = self.later(1800, self._hint_done)
        self.draw_now()
        self.canvas.focus_set()

    def _hint_done(self):
        self.mark_job = None
        self.marks = []
        self.draw_now()

    # ------------------------------------------------------------ the finish
    def start_auto(self, wait=0.0):
        if self.auto:
            return
        self.auto = True
        self.later(int(wait * 1000) + 120, self.auto_step)

    def auto_step(self):
        if not self.auto or not self.ok():
            return
        g = self.game
        old = self.snap()
        src = g.finish_step()
        if src is None:
            self.auto = False
            return
        self.sfx("good")
        self.stuck = False
        self.refresh_labels()
        if g.won():
            self.auto = False
            self.after_change(old)
            return
        dur = self.animate(old, speed=1.5)
        self.later(int(dur * 1000) + 30, self.auto_step)

    def win(self):
        self.auto = False
        g = self.game
        self.set_best(g.score)
        self.report_win()
        self.daily_complete()
        self.sfx("win")
        if not self.daily:
            self.tool.cfg["solitaire"] = None
            self.tool.save()
        self.fly = {"cards": [], "queue": [(s, 12 - i) for i in range(13) for s in range(4)], "t": 0.0, "next": 0.0}
        self.refresh_labels()
        self.start_loop()
        self.draw_now()

    def animating(self):
        return self.fly is not None or self.tw is not None

    def _loop(self):
        if not self.ok():
            return
        if not self.animating():
            self.looping = False
            return
        super()._loop()

    def update(self, dt):
        self.anim_tick()
        f = self.fly
        if f is None:
            return
        f["t"] += dt
        bw, _bh = self.BASE
        if f["queue"] and f["t"] >= f["next"]:
            s, r = f["queue"].pop(0)
            rnd = random.Random(len(f["cards"]) * 7 + s)
            f["cards"].append({"n": s * 13 + r, "x": self.colx(3 + s), "y": self.TOP_Y, "vx": rnd.choice((-1, 1)) * rnd.uniform(90, 260), "vy": -rnd.uniform(40, 220)})
            f["next"] = f["t"] + 0.12
        alive = []
        for c in f["cards"]:
            c["vy"] += 900 * dt
            c["x"] += c["vx"] * dt
            c["y"] += c["vy"] * dt
            if c["y"] > self.FLOOR - self.CH:
                c["y"] = self.FLOOR - self.CH
                c["vy"] = -c["vy"] * 0.78
            if -self.CW < c["x"] < bw:
                alive.append(c)
        f["cards"] = alive
        if not f["queue"] and not alive:
            self.fly = None
            if self.daily:
                self.daily_leave()
                return
            self.new_game()                                   # the show is over: a fresh deal
            self.hint.config(text="Well played! A new game is ready.")

    # ------------------------------------------------------------ keeping the game
    def schedule_save(self):
        if self.save_job is None:
            self.save_job = self.later(1500, self.save_state)

    def save_state(self):
        self.save_job = None
        if self.daily:
            return
        g = self.game
        st = g.state() if not g.won() else None
        if st is not None:
            st["level"] = self.level
            st["undo"] = bool(self.undo_used)
            st["secs"] = int(self.track_secs())
        self.tool.cfg["solitaire"] = st
        self.tool.save()

    def leaving(self):
        self.auto = False
        self.save_state()                                    # (does nothing in a daily challenge)


GAMES = {"2048": Game2048App, "snake": SnakeApp, "invaders": InvadersApp, "pacman": PacmanApp, "pinball": PinballApp, "solitaire": SolitaireApp}
