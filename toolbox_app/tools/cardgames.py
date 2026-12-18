"""The Card games of the Mini arcade: a screen to pick a game (CardsHubApp) and the games themselves - FreeCell, Spider, Pyramid, TriPeaks, Blackjack
and Higher / Lower. (Klondike is SolitaireApp in arcade_games.py.) The rules are in toolbox_app/cards_engine.py.

Every game with a deal is dealt from a list of seeds that a solver has won (cards_seeds.py), so a deal can always be won - the level picks the list.
A game that is left is saved as its seed + level + the moves made, and played again from the start when it is picked up (so the same saving works
for every game, and it can never hold an impossible position)."""
import math
import random
import time
import tkinter as tk

from toolbox_app import arcade_engine as ae
from toolbox_app import cards_engine as ce
from toolbox_app.silly_base import App
from toolbox_app.tools import cardart
from toolbox_app.tools.arcade_games import ArcadeGame
from toolbox_app.tools.cardanim import CardAnim
from toolbox_app.tools.cardart import CardArt
from toolbox_app.tools.carddaily import DailyMode
from toolbox_app.tools.cardhub import CardsHubApp, CustomizeApp, DailyApp

FELT = "#0d4a2b"
SLOT_LINE = "#1d7a47"
ROOMS = {"freecell": "FreeCell", "spider": "Spider", "pyramid": "Pyramid", "tripeaks": "TriPeaks"}


def tup(x):
    """Lists made by saving (JSON) become tuples again."""
    return tuple(tup(i) for i in x) if isinstance(x, (list, tuple)) else x


# ============================================================================================ the base of the card games
class CardGameApp(DailyMode, CardAnim, CardArt, ArcadeGame):
    """One card game on one canvas. Subclasses set GAME (the key in cards_engine.LEVELS, None when the game has no levels), BASE, and fill in
    make_game(), apply(), draw() and the mouse. Moves go through act(), which logs them (for saving), plays the sound and redraws."""
    PARENT = "cards"                                  # opened from the Card games screen
    GAME = None
    BG = FELT
    FLOOR = 520
    SAVE_AFTER = 1
    WON_TEXT = "YOU WON!"

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.apply_style()
        self.setup_daily(self.GAME)
        self.level = (self.daily["level"] if self.daily else cardart.get_level(tool.cfg, self.GAME)) if self.GAME else None
        self.log = []
        self.marks = []
        self.mark_job = None
        self.fly = None
        self.save_job = None
        self.drag = None
        self.stuck = False
        self.auto = False
        self.last_click = (0.0, None)
        self.game = None
        self.new_btn = tk.Button(self.bar, text="Restart" if self.daily else "New game", command=self.new_game)
        self.new_btn.pack(side="left", padx=(8, 2))
        self.undo_btn = tk.Button(self.bar, text="Undo", command=self.undo)
        self.undo_btn.pack(side="left", padx=2)
        self.hint_btn = tk.Button(self.bar, text=self.hint_label(), command=self.show_hint)
        self.hint_btn.pack(side="left", padx=2)
        self.level_btn = None
        if self.GAME:
            self.level_btn = tk.Button(self.bar, command=self.toggle_level)
            if not self.daily:                              # (the daily challenge is one deal at one level)
                self.level_btn.pack(side="left", padx=2)
        c = self.canvas
        c.bind("<ButtonPress-1>", self.press, add="+")
        c.bind("<B1-Motion>", self.motion)
        c.bind("<ButtonRelease-1>", self.release)
        c.bind("<Button-3>", self.right_click)

    # ---- building / saving
    def start(self):
        """Called by the subclass at the end of its __init__: pick up a saved game, or deal a new one."""
        if not self.resume():
            self.deal_new()
        self.finish_setup()

    def finish_setup(self):
        self.stuck = self.is_stuck()
        self.refresh_labels()
        self.draw_now()

    def make_game(self, seed, level):
        raise NotImplementedError

    def apply(self, item):
        """Do one logged action on the game; returns a result word (truthy) or None."""
        raise NotImplementedError

    def seed_for(self, avoid=()):
        if self.daily:
            try:                                                           # FIXDAILY may have given today's challenge another deal
                from toolbox_app import daily_store
                fresh = daily_store.challenge(self.daily["day"])
                if fresh.get("game") == self.daily.get("game") and fresh.get("level") == self.daily.get("level") and fresh["seed"] != self.daily["seed"]:
                    self.daily = dict(self.daily, seed=fresh["seed"])
            except Exception:                                              # noqa: BLE001 - never block a deal
                pass
            return self.daily["seed"]
        return ce.pick_seed(self.GAME, self.level, avoid=avoid)

    def deal_new(self):
        old = getattr(self.game, "seed", None)
        self.game = self.make_game(self.seed_for(avoid=(old,)), self.level)
        self.log = []
        self.track_reset()

    def saved(self):
        cfg = cardart.cards_cfg(self.tool.cfg)
        sv = cfg.get("save")
        return sv.get(self.GAME) if isinstance(sv, dict) and isinstance(sv.get(self.GAME), dict) else None

    def resume(self):
        if self.daily:
            return False
        sv = self.saved()
        if not sv:
            return False
        try:
            level, seed, log = sv["level"], int(sv["seed"]), [tup(i) for i in sv["log"]]
            if level not in ce.LEVELS[self.GAME] or seed not in ce.pool(self.GAME, level):
                return False
            game = self.make_game(seed, level)
        except (KeyError, TypeError, ValueError):
            return False
        old, self.game, self.log = self.game, game, []
        cell = False
        for item in log:
            r = self.apply(item)
            if not r:
                self.game, self.log = old, []
                return False
            cell = cell or r == "cell"
            self.log.append(item)
        self.track_reset(sv.get("undo", True), sv.get("secs", 0), cell)
        self.level = level
        cardart.set_level(self.tool.cfg, self.GAME, level)
        if self.game.won():
            self.game, self.log = old, []
            return False
        return True

    def schedule_save(self):
        if self.save_job is None:
            self.save_job = self.later(1500, self.save_state)

    def save_state(self):
        self.save_job = None
        if self.daily:
            return                                           # a daily challenge is never kept: leaving it means starting it again
        cfg = cardart.cards_cfg(self.tool.cfg)
        if not isinstance(cfg.get("save"), dict):
            cfg["save"] = {}
        g = self.game
        keep = self.GAME and g is not None and self.log and not g.won() and self.fly is None
        cfg["save"][self.GAME] = ({"level": self.level_of_game(), "seed": g.seed, "log": [list(map(_plain, i)) for i in self.log],
                                   "undo": bool(self.undo_used), "secs": int(self.track_secs())} if keep else None)
        self.tool.save()

    def level_of_game(self):
        return getattr(self.game, "level", self.level)

    def leaving(self):
        self.auto = False
        if self.GAME and not self.daily:
            self.save_state()

    # ---- levels
    def toggle_level(self):
        if self.daily:
            return
        self.level = cardart.next_level(self.GAME, self.level)
        cardart.set_level(self.tool.cfg, self.GAME, self.level)
        self.tool.save()
        if not self.log:
            self.new_game()
        else:
            self.refresh_labels()
            self.hint.config(text=ce.LEVEL_TEXT[self.GAME][self.level] + " - it starts with the next new game.")
        self.canvas.focus_set()

    def level_text(self):
        return "Level: " + self.level.capitalize()

    # ---- what is shown
    def refresh_labels(self):
        g = self.game
        self.info.config(text=self.info_text())
        if self.level_btn is not None:
            self.level_btn.config(text=self.level_text())
        self.undo_btn.config(state="normal" if getattr(g, "history", None) and not self.fly else "disabled")
        self.best_label.config(text=f"Best {self.best()}")
        self.hint.config(text=self.hint_text())

    def info_text(self):
        return f"Score {self.game.score}   Moves {self.game.moves}"

    def hint_text(self):
        return ""

    def is_stuck(self):
        return self.game is not None and self.game.stuck()

    def to_units(self, ex, ey):
        return (ex - self.ox) / self.k, (ey - self.oy) / self.k

    # ---- doing things
    def act(self, item, sound=None, old=None):
        if self.fly is not None:
            return False
        self.end_anim()
        old = old or self.snap()
        r = self.apply(item)
        if not r:
            return False
        if r == "cell":
            self.cell_used = True
        self.log.append(item)
        self.sfx(sound or self.SOUNDS.get(r, "place"))
        self.after_change(old)
        return True

    SOUNDS = {"found": "good", "tab": "place", "cell": "tile", "flip": "tile", "run": "good", "deal": "slide", "draw": "slide",
              "recycle": "back"}

    def after_change(self, old=None, undo=False):
        g = self.game
        self.clear_marks()
        self.stuck = self.is_stuck()
        self.refresh_labels()
        self.schedule_save()
        dur = self.animate(old, undo=undo) if old else 0.0
        if not old:
            self.draw_now()
        if g.won():
            self.later(int(dur * 1000) + 60, self.win_after)
        elif self.can_auto():
            self.start_auto(dur)

    def cheat_changed(self):
        self.draw_now()

    def win_after(self):
        if self.game is not None and self.game.won() and self.fly is None:
            self.win()

    def can_auto(self):
        return False

    def undo(self):
        if self.fly is not None:
            return
        self.auto = False
        self.end_anim()
        old = self.snap()
        if self.game.undo():
            self.undo_used = True
            if self.log:
                self.log.pop()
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
        self.deal_new()
        self.stuck = False
        self.refresh_labels()
        self.save_state()
        self.animate(old, origin=self.deal_origin(), fresh=True, stagger=0.011)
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
        else:
            self.game_key(key)

    def game_key(self, key):
        """Other keys (subclasses)."""

    # ---- the mouse (subclasses)
    def press(self, e):
        self.canvas.focus_set()
        self.end_anim()

    def motion(self, e):
        pass

    def release(self, e):
        pass

    def right_click(self, e):
        pass

    # ---- the hint
    def clear_marks(self):
        if self.mark_job is not None:
            try:
                self.tool.after_cancel(self.mark_job)
            except tk.TclError:
                pass
            self.mark_job = None
        self.marks = []

    def hint_rects(self):
        """The rectangles to outline for the hint (subclasses): a list of (x, y, w, h), or None when there is no move."""
        return None

    def show_hint(self):
        if self.fly is not None or self.hint_refused():
            return
        self.clear_marks()
        rects = self.hint_rects()
        if not rects:
            self.sfx("error")
            self.hint.config(text="No moves left. Undo, or start a new game.")
        else:
            self.hint_spent()
            self.marks = rects
            self.sfx("menu_move")
            self.mark_job = self.later(1800, self._hint_done)
        self.draw_now()
        self.canvas.focus_set()

    def _hint_done(self):
        self.mark_job = None
        self.marks = []
        self.draw_now()

    def draw_marks(self):
        c = self.canvas
        k, ox, oy = self.k, self.ox, self.oy
        for (x, y, w, h) in self.marks:
            c.create_rectangle(ox + x * k - 2, oy + y * k - 2, ox + (x + w) * k + 2, oy + (y + h) * k + 2, outline="#ffe94a", width=max(2, int(3 * k)))

    def draw_banners(self):
        """The end of the picture: the winning cards, or the 'no moves' note."""
        g = self.game
        if self.fly is not None:
            for f in self.fly["cards"]:
                self.card(f["x"], f["y"], f["n"])
                self.gold_sparkles(f["x"], f["y"])
            self.text(self.BASE[0] / 2, self.BASE[1] * 0.58, self.WON_TEXT, 30, "#ffe94a")
            if self.daily:
                for i, line in enumerate(self.daily_lines()):
                    self.text(self.BASE[0] / 2, self.BASE[1] * 0.58 + 36 + i * 22, line, 12 if i == 0 else 13, "#ffffff" if i == 0 else "#6bff6b")
            else:
                self.text(self.BASE[0] / 2, self.BASE[1] * 0.58 + 38, f"{self.win_line()}    N: new game", 12, "#ffffff")
        elif self.stuck:
            self.banner(["NO MOVES LEFT", "U: undo   N: new game"], "#f85149")

    # ---- the win
    def win(self):
        self.auto = False
        self.set_best(getattr(self.game, "score", 0))
        self.report_win()
        self.daily_complete()
        self.sfx("win")
        self.log = []
        self.save_state()
        n = list(range(52))
        random.shuffle(n)
        x0, y0 = self.fountain_from()
        self.fly = {"cards": [], "queue": n[:40], "t": 0.0, "next": 0.0, "x": x0, "y": y0}
        self.refresh_labels()
        self.start_loop()
        self.draw_now()

    def win_line(self):
        return f"Score {self.game.score}"

    def fountain_from(self):
        return self.BASE[0] / 2 - self.CW / 2, 60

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
        bw, bh = self.BASE
        if f["queue"] and f["t"] >= f["next"]:
            n = f["queue"].pop(0)
            f["cards"].append({"n": n, "x": f["x"], "y": f["y"], "vx": random.choice((-1, 1)) * random.uniform(90, 280), "vy": -random.uniform(60, 240)})
            f["next"] = f["t"] + 0.1
        alive = []
        for c in f["cards"]:
            c["vy"] += 900 * dt
            c["x"] += c["vx"] * dt
            c["y"] += c["vy"] * dt
            if c["y"] > bh - self.CH - 4:
                c["y"] = bh - self.CH - 4
                c["vy"] = -c["vy"] * 0.78
            if -self.CW < c["x"] < bw:
                alive.append(c)
        f["cards"] = alive
        if not f["queue"] and not alive:
            self.fly = None
            if self.daily:
                self.daily_leave()
                return
            self.new_game()
            self.hint.config(text="Well played! A new game is ready.")

    # ---- automatic finish (FreeCell)
    def start_auto(self, wait=0.0):
        if self.auto:
            return
        self.auto = True
        self.later(int(wait * 1000) + 120, self.auto_step)

    def auto_step(self):
        if not self.auto or not self.ok():
            return
        old = self.snap()
        if not self.game.finish_step():
            self.auto = False
            return
        self.sfx("good")
        self.log.append(["f"])                               # the saved game replays the same step
        self.refresh_labels()
        if self.game.won():
            self.auto = False
            self.after_change(old)
            return
        dur = self.animate(old, speed=1.5)
        self.later(int(dur * 1000) + 30, self.auto_step)


def _plain(x):
    return [_plain(i) for i in x] if isinstance(x, (list, tuple)) else x


# ============================================================================================ tableau games (FreeCell, Spider): drag cards
class TableauApp(CardGameApp):
    """Games where runs of cards are dragged between columns. Subclasses give hit(), src_rect(), drop_rects() and quick_move()."""
    UP_STEP, UP_MIN, HID_STEP = 28, 14, 8
    TAB_Y = 150
    DOUBLE_S = 0.4
    _drag_step = 28

    def dragging(self):
        return self.drag if self.drag and self.drag.get("moved") else None

    def hit(self, gx, gy):
        raise NotImplementedError

    def src_rect(self, src):
        raise NotImplementedError

    def drop_rects(self, src):
        """[(dst, (x, y, w, h))] where the picked-up cards could go."""
        raise NotImplementedError

    def quick_move(self, src):
        raise NotImplementedError

    def click_special(self, h):
        """A click on something that is not a card (the stock). True when it was dealt with."""
        return False

    def col_step(self, n, hid=0, top=None, floor=None):
        """The step between face-up cards of a column with n cards (hid of them face down)."""
        top = self.TAB_Y if top is None else top
        floor = self.FLOOR if floor is None else floor
        ups = n - hid
        if ups <= 1:
            return self.UP_STEP
        room = floor - top - self.CH - hid * self.HID_STEP
        return max(self.UP_MIN, min(self.UP_STEP, room / (ups - 1)))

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
        if self.click_special(h):
            return
        if h[0] in ("tcol", "cslot", "fslot"):
            return
        src = h
        cards = self.game.lift(src)
        if not cards:
            return
        now = time.perf_counter()
        double = self.last_click[1] == src and now - self.last_click[0] < self.DOUBLE_S
        self.last_click = (0.0, None) if double else (now, src)
        if double:
            self.quick_move(src)
            return
        x, y, _w, _h = self.src_rect(src)
        self.drag = {"src": src, "cards": cards, "dx": gx - x, "dy": gy - y, "x": x, "y": y, "start": (e.x, e.y), "moved": False}

    def motion(self, e):
        d = self.drag
        if not d:
            return
        if not d["moved"]:
            if abs(e.x - d["start"][0]) + abs(e.y - d["start"][1]) < 5:
                return
            d["moved"] = True
            self.last_click = (0.0, None)
            self.draw_now()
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
        old = self.drag_snap(d, self._drag_step)
        if dst is not None and self.go(d["src"], dst, old):
            return
        self.sfx("back")
        self.animate(old)                                    # back where they came from
        if dst is None:
            self.refused(d)

    def refused(self, d):
        """The cards were dropped where they can't go (a game may say why)."""

    def go(self, src, dst, old=None):
        return self.act(["m", src, dst], old=old)

    def drop_target(self, d):
        x, y = d["x"], d["y"]
        best, best_area = None, self.CW * self.CH * 0.12
        for dst, (rx, ry, rw, rh) in self.drop_rects(d["src"]):
            w = min(x + self.CW, rx + rw) - max(x, rx)
            h = min(y + self.CH, ry + rh) - max(y, ry)
            if w > 0 and h > 0 and w * h > best_area:
                best, best_area = dst, w * h
        return best

    def right_click(self, e):
        if self.fly is not None:
            return
        h = self.hit(*self.to_units(e.x, e.y))
        if h and h[0] in ("t", "c") and self.game.lift(h):
            self.quick_move(h)

    def draw_drag(self, step=None):
        d = self.dragging()
        if not d:
            return
        c = self.canvas
        last = max(c.find_all(), default=0)
        self._drag_step = step or min(self.UP_STEP, 28)
        for j, n in enumerate(d["cards"]):
            self.card(d["x"], d["y"] + j * self._drag_step, n)
        for item in c.find_all():
            if item > last:
                c.addtag_withtag("drag", item)


# ============================================================================================ FreeCell
class FreeCellApp(TableauApp):
    """FreeCell: all the cards face up, free cells to park cards in. Drag runs of cards, or double-click a card to send it up (or into a free cell)."""
    BASE = (700, 560)
    TITLE = "FreeCell"
    ID = "freecell"
    GAME = "freecell"
    CW, CH = 78, 104
    X0, PITCH = 14, 84
    TOP_Y, TAB_Y, FLOOR = 14, 148, 552

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.start()

    def make_game(self, seed, level):
        g = ce.FreeCell(seed, ce.level_info("freecell", level)["cells"])
        g.level = level
        return g

    def apply(self, item):
        g = self.game
        if item[0] == "m":
            return g.move(tup(item[1]), tup(item[2]))
        if item[0] == "f":
            return "found" if g.finish_step() else None
        return None

    def info_text(self):
        return f"Moves {self.game.moves}   Cards up {sum(len(p) for p in self.game.found)}/52"

    def hint_text(self):
        return "Drag cards (or double-click one to send it up). U undo, H hint, N new game."

    def level_text(self):
        return "Level: %s (%d cells)" % (self.level.capitalize(), ce.level_info("freecell", self.level)["cells"])

    def set_best(self, score):                           # (the best is the fewest moves: see win())
        pass

    def win_line(self):
        return f"{self.game.moves} moves"

    def best(self):
        return int((cardart.cards_cfg(self.tool.cfg).get("best_moves") or {}).get("freecell", 0) or 0)

    def win(self):
        b = cardart.cards_cfg(self.tool.cfg).setdefault("best_moves", {})
        if not b.get("freecell") or self.game.moves < b["freecell"]:
            b["freecell"] = self.game.moves
        super().win()

    def refresh_labels(self):
        super().refresh_labels()
        b = self.best()
        self.best_label.config(text=f"Fewest moves {b}" if b else "")

    # ---- geometry
    def colx(self, i):
        return self.X0 + i * self.PITCH

    def col_ys(self, c):
        pile = self.game.tab[c]
        step = self.col_step(len(pile))
        return [self.TAB_Y + i * step for i in range(len(pile))]

    def stock_pos(self):
        return None

    def deal_origin(self):
        return self.BASE[0] / 2 - self.CW / 2, -self.CH

    def cell_rect(self, i):
        return self.colx(i), self.TOP_Y, self.CW, self.CH

    def found_rect(self, s):
        return self.colx(4 + s), self.TOP_Y, self.CW, self.CH

    def src_rect(self, src):
        if src[0] == "c":
            return self.cell_rect(src[1])
        ys = self.col_ys(src[1])
        top = ys[src[2]]
        return self.colx(src[1]), top, self.CW, ys[-1] + self.CH - top

    def dst_rect(self, dst):
        if dst[0] == "c":
            return self.cell_rect(dst[1])
        if dst[0] == "f":
            return self.found_rect(dst[1])
        pile = self.game.tab[dst[1]]
        if not pile:
            return self.colx(dst[1]), self.TAB_Y, self.CW, self.CH
        return self.colx(dst[1]), self.col_ys(dst[1])[-1], self.CW, self.CH

    def hit(self, gx, gy):
        g = self.game
        CW, CH = self.CW, self.CH
        if self.TOP_Y <= gy <= self.TOP_Y + CH:
            for i in range(g.ncells):
                x = self.colx(i)
                if x <= gx <= x + CW:
                    return ("c", i) if g.cells[i] is not None else ("cslot", i)
            for s in range(4):
                x = self.colx(4 + s)
                if x <= gx <= x + CW:
                    return ("fslot", s)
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

    def drop_rects(self, src):
        g = self.game
        out = []
        for c in range(g.COLS):
            if g.can_move(src, ("t", c)):
                rx, ry, rw, rh = self.dst_rect(("t", c))
                if g.tab[c]:
                    rh = self.FLOOR - ry
                out.append((("t", c), (rx, ry, rw, rh)))
        for i in range(g.ncells):
            if g.can_move(src, ("c", i)):
                out.append((("c", i), self.cell_rect(i)))
        for s in range(4):
            if g.can_move(src, ("f", s)):
                out.append((("f", s), self.found_rect(s)))
        return out

    def refused(self, d):
        """A run dropped on a column it would fit on, but too long for the free cells and empty columns there are: say so
        (the rule is the same as in the original: a run can be as long as (free cells + 1) x 2 for every empty column)."""
        g = self.game
        cards = d["cards"]
        if len(cards) < 2:
            return
        x, y = d["x"], d["y"]
        best, best_area = None, 0
        for c in range(g.COLS):
            if c == d["src"][1]:
                continue
            pile = g.tab[c]
            if pile and not g.fits(pile[-1], cards[0]):
                continue
            rx, ry, rw, rh = self.dst_rect(("t", c))
            rh = self.FLOOR - ry if pile else rh
            w = min(x + self.CW, rx + rw) - max(x, rx)
            h = min(y + self.CH, ry + rh) - max(y, ry)
            if w > 0 and h > 0 and w * h > best_area:
                best, best_area = c, w * h
        if best is None or best_area <= self.CW * self.CH * 0.12 or len(cards) <= g.capacity(best):
            return
        free = sum(1 for c in g.cells if c is None)
        empty = sum(1 for i, p in enumerate(g.tab) if not p and i != best)
        cap = g.capacity(best)
        self.hint.config(text="Not enough room for %d cards at once: with %d free cell%s and %d other empty column%s you can move %d%s."
                         % (len(cards), free, "" if free == 1 else "s", empty, "" if empty == 1 else "s", cap,
                            " card" if cap == 1 else " cards"))

    def quick_move(self, src):
        g = self.game
        cards = g.lift(src)
        if not cards:
            return False
        if len(cards) == 1 and g.can_found(cards[0]):
            return self.go(src, ("f", ae.card_suit(cards[0])))
        if src[0] == "c":
            for c in range(g.COLS):
                if g.tab[c] and g.can_move(src, ("t", c)):
                    return self.go(src, ("t", c))
            for c in range(g.COLS):
                if g.can_move(src, ("t", c)):
                    return self.go(src, ("t", c))
        else:
            for c in range(g.COLS):
                if g.tab[c] and g.can_move(src, ("t", c)) and not (src[2] > 0 and g.fits(g.tab[src[1]][src[2] - 1], cards[0])):
                    return self.go(src, ("t", c))
            cell = g.free_cell()
            if len(cards) == 1 and cell is not None and src[2] == len(g.tab[src[1]]) - 1:
                return self.go(src, ("c", cell))
        self.sfx("error")
        return False

    def hint_rects(self):
        h = self.game.hint()
        if h is None:
            return None
        return [self.src_rect(h[0]), self.dst_rect(h[1])]

    def can_auto(self):
        return self.game.can_finish() and not self.game.won()

    # ---- drawing
    def draw(self):
        self.frame_start()
        g = self.game
        CW, CH = self.CW, self.CH
        dragging = self.dragging()
        for i in range(g.ncells):
            x, y, _w, _h = self.cell_rect(i)
            n = g.cells[i]
            if n is not None and not (dragging and dragging["src"] == ("c", i)):
                self.card(x, y, n)
            else:
                self.slot(x, y)
        for s in range(4):
            x, y, _w, _h = self.found_rect(s)
            pile = g.found[s]
            if pile:
                self.card(x, y, pile[-1])
            else:
                self.slot(x, y)
                self.suit(x + CW / 2, y + CH / 2, 16, s, self.SLOT_LINE)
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
                self.card(self.colx(col), ys[i], pile[i], (ys[i + 1] - ys[i]) if i + 1 < len(pile) else None)
        self.draw_marks()
        if dragging:
            self.draw_drag(self.col_step(len(g.tab[dragging["src"][1]])) if dragging["src"][0] == "t" else 28)
        self.draw_banners()


# ============================================================================================ Spider
class SpiderApp(TableauApp):
    """Spider: build runs of one suit from king down to ace; a finished run leaves the table. Click the stock to deal a card on every column."""
    BASE = (760, 560)
    TITLE = "Spider"
    ID = "spider"
    GAME = "spider"
    CW, CH = 66, 90
    X0, PITCH = 14, 74.6
    TOP_Y, TAB_Y, FLOOR = 12, 122, 552
    UP_STEP, UP_MIN, HID_STEP = 24, 11, 7

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.start()

    def make_game(self, seed, level):
        g = ce.Spider(seed, ce.level_info("spider", level)["suits"])
        g.level = level
        return g

    def apply(self, item):
        g = self.game
        if item[0] == "m":
            return g.move(tup(item[1]), tup(item[2]))
        if item[0] == "d":
            return g.deal()
        return None

    def info_text(self):
        return f"Score {self.game.score}   Runs {len(self.game.done)}/8   Deals left {self.game.deals_left()}"

    def hint_text(self):
        return "Drag runs of one suit onto a card one higher. Click the stock to deal (no empty columns). U undo, H hint, N new."

    def level_text(self):
        n = ce.level_info("spider", self.level)["suits"]
        return "Level: %s (%d suit%s)" % (self.level.capitalize(), n, "" if n == 1 else "s")

    def colx(self, i):
        return self.X0 + i * self.PITCH

    def col_ys(self, c):
        g = self.game
        pile = g.tab[c]
        hid = min(g.hidden[c], len(pile))
        step = self.col_step(len(pile), hid)
        ys, y = [], self.TAB_Y
        for i in range(len(pile)):
            ys.append(y)
            y += self.HID_STEP if i < hid else step
        return ys

    def stock_rect(self):
        return self.colx(0), self.TOP_Y, self.CW, self.CH

    def stock_pos(self):
        return self.colx(0), self.TOP_Y

    def vanish_pos(self, undo=False):                         # a finished run goes to its place at the top
        i = len(self.game.done) - (0 if undo else 1)
        return self.colx(2) + max(0, i) * 30, self.TOP_Y + 20, 26.0 / self.CW

    def src_rect(self, src):
        ys = self.col_ys(src[1])
        top = ys[src[2]]
        return self.colx(src[1]), top, self.CW, ys[-1] + self.CH - top

    def dst_rect(self, dst):
        pile = self.game.tab[dst[1]]
        if not pile:
            return self.colx(dst[1]), self.TAB_Y, self.CW, self.CH
        return self.colx(dst[1]), self.col_ys(dst[1])[-1], self.CW, self.CH

    def hit(self, gx, gy):
        g = self.game
        CW, CH = self.CW, self.CH
        x, y, w, h = self.stock_rect()
        if g.stock and x <= gx <= x + w + 14 and y <= gy <= y + h:
            return ("s",)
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

    def click_special(self, h):
        if h[0] != "s":
            return False
        self.last_click = (0.0, None)
        if self.game.can_deal():
            self.act(["d"])
        else:
            self.sfx("error")
            self.hint.config(text="Fill every empty column before you deal." if self.game.stock else "The stock is empty.")
        return True

    def drop_rects(self, src):
        g = self.game
        out = []
        for c in range(g.COLS):
            if g.can_move(src, ("t", c)):
                rx, ry, rw, rh = self.dst_rect(("t", c))
                if g.tab[c]:
                    rh = self.FLOOR - ry
                out.append((("t", c), (rx, ry, rw, rh)))
        return out

    def quick_move(self, src):
        g = self.game
        cards = g.lift(src)
        if not cards:
            return False
        best, best_score = None, -1
        for c in range(g.COLS):
            if not g.can_move(src, ("t", c)):
                continue
            pile = g.tab[c]
            if pile:
                score = 10 + (50 if ae.card_suit(pile[-1]) == ae.card_suit(cards[0]) else 0)
            elif src[2] == g.hidden[src[1]] and src[2] == 0:
                continue
            else:
                score = 1
            if score > best_score:
                best, best_score = c, score
        if best is None:
            self.sfx("error")
            return False
        return self.go(src, ("t", best))

    def hint_rects(self):
        h = self.game.hint()
        if h is None:
            return None
        if h[0][0] == "s":
            return [self.stock_rect()]
        return [self.src_rect(h[0]), self.dst_rect(h[1])]

    def game_key(self, key):
        if key in ("space", "d", "D"):
            self.click_special(("s",))

    # ---- drawing
    def draw(self):
        self.frame_start()
        g = self.game
        CW, CH = self.CW, self.CH
        u = CW / 80.0
        dragging = self.dragging()
        x, y, _w, _h = self.stock_rect()
        if g.stock:
            for i in range(g.deals_left()):
                self.back(x + (g.deals_left() - 1 - i) * 3.5, y)
            self.text(x + CW / 2, y + CH + 10, "%d deal%s" % (g.deals_left(), "" if g.deals_left() == 1 else "s"), 9, "#9fd4b4")
        else:
            self.slot(x, y)
        for i in range(8):                                                     # the finished runs
            sx = self.colx(2) + i * 30
            if i < len(g.done):
                self.rect(sx, y + 20, 26, 36, self.FACE, "#2a2a2a")
                s = g.done[i]
                self.suit(sx + 13, y + 38, 8, s, self.suit_col(s))
            else:
                self.rect(sx, y + 20, 26, 36, self.SLOT_FILL, self.SLOT_LINE)
        for col in range(g.COLS):
            pile = g.tab[col]
            if not pile:
                self.slot(self.colx(col), self.TAB_Y)
                continue
            ys = self.col_ys(col)
            stop = len(pile)
            if dragging and dragging["src"][1] == col:
                stop = dragging["src"][2]
            for i in range(stop):
                if i < g.hidden[col]:
                    self.back(self.colx(col), ys[i])
                else:
                    self.card(self.colx(col), ys[i], pile[i], (ys[i + 1] - ys[i]) if i + 1 < len(pile) else None)
        self.draw_marks()
        if dragging:
            self.draw_drag(self.col_step(len(g.tab[dragging["src"][1]]), g.hidden[dragging["src"][1]]))
        self.draw_banners()


# ============================================================================================ Pyramid
class PyramidApp(CardGameApp):
    """Pyramid: click two uncovered cards that add up to 13 (ace 1 ... queen 12) to take them away; a king goes on its own. The top two cards of the
    waste can be used too. Clear the whole pyramid."""
    BASE = (720, 540)
    TITLE = "Pyramid"
    ID = "pyramid"
    GAME = "pyramid"
    CW, CH = 64, 88
    PITCH, ROW = 72, 46
    TOP_Y = 16
    STOCK = (40, 420)
    GAP = 12                                                  # between the two cards on top of the waste (both of them can be played)

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.sel = None
        self.start()

    def make_game(self, seed, level):
        g = ce.Pyramid(seed, ce.level_info("pyramid", level)["redeals"])
        g.level = level
        return g

    def apply(self, item):
        g = self.game
        if item[0] == "r":
            return "found" if g.remove(tup(item[1]), tup(item[2]) if item[2] is not None else None) else None
        if item[0] == "d":
            return g.draw()
        return None

    def info_text(self):
        left = self.game.redeals_left()
        return f"Score {self.game.score}   Redeals {'unlimited' if left is None else left}"

    def hint_text(self):
        return "Click two cards that add up to 13 (a king alone). The two top waste cards count. U undo, H hint, N new game."

    def level_text(self):
        return "Level: " + self.level.capitalize() + {"easy": " (any number of redeals)", "normal": " (2 redeals)", "hard": " (no redeals)"}[self.level]

    def new_game(self):
        self.sel = None
        super().new_game()

    def pos(self, i):
        r = 0
        while (r + 1) * (r + 2) // 2 <= i:
            r += 1
        c = i - r * (r + 1) // 2
        x = self.BASE[0] / 2 - self.CW / 2 + (c - r / 2.0) * self.PITCH
        return x, self.TOP_Y + r * self.ROW

    def stock_rect(self):
        return self.STOCK[0], self.STOCK[1], self.CW, self.CH

    def stock_pos(self):
        return self.STOCK[0], self.STOCK[1]

    def vanish_pos(self, undo=False):                         # the pair goes off to the right
        return self.BASE[0] + 20, 150

    def waste_rect(self):                                     # the top card of the waste
        return self.STOCK[0] + 96 + self.CW + self.GAP, self.STOCK[1], self.CW, self.CH

    def waste2_rect(self):                                    # the card that was turned over before it
        return self.STOCK[0] + 96, self.STOCK[1], self.CW, self.CH

    def place_rect(self, p):
        if p[0] == "w2":
            return self.waste2_rect()
        if p[0] == "w":
            return self.waste_rect()
        x, y = self.pos(p[1])
        return x, y, self.CW, self.CH

    def hit(self, gx, gy):
        g = self.game
        x, y, w, h = self.stock_rect()
        if x <= gx <= x + w and y <= gy <= y + h:
            return ("s",)
        x, y, w, h = self.waste_rect()
        if g.waste and x <= gx <= x + w and y <= gy <= y + h:
            return ("w",)
        x, y, w, h = self.waste2_rect()
        if len(g.waste) >= 2 and x <= gx <= x + w and y <= gy <= y + h:
            return ("w2",)
        for i in range(27, -1, -1):                                          # the lowest rows are drawn last = on top
            if g.gone[i]:
                continue
            x, y = self.pos(i)
            if x <= gx <= x + self.CW and y <= gy <= y + self.CH:
                return ("p", i)
        return None

    def press(self, e):
        self.canvas.focus_set()
        if self.fly is not None:
            return
        self.end_anim()
        self.clear_marks()
        h = self.hit(*self.to_units(e.x, e.y))
        g = self.game
        if h is None:
            self.sel = None
            self.draw_now()
            return
        if h[0] == "s":
            self.sel = None
            if g.can_draw():
                self.act(["d"])
            else:
                self.sfx("error")
                self.draw_now()
            return
        if g.card_at(h) is None:                                              # covered: not yet
            self.sfx("error")
            return
        if g.can_remove(h):                                                   # a king
            self.sel = None
            self.act(["r", h, None], "good")
            return
        if self.sel is None or self.sel == h:
            self.sel = None if self.sel == h else h
            self.sfx("menu_move")
            self.draw_now()
            return
        if g.can_remove(self.sel, h):
            a, self.sel = self.sel, None
            self.act(["r", a, h], "good")
        else:
            self.sel = h
            self.sfx("error")
            self.draw_now()

    def right_click(self, e):
        self.sel = None
        self.draw_now()

    def after_change(self, old=None, undo=False):
        self.sel = None
        super().after_change(old, undo)

    def undo(self):
        self.sel = None
        super().undo()

    def game_key(self, key):
        if key in ("space", "d", "D") and self.game.can_draw():
            self.act(["d"])

    def hint_rects(self):
        h = self.game.hint()
        if h is None:
            return None
        if h[0][0] == "s":
            return [self.stock_rect()]
        out = [self.place_rect(h[0])]
        if h[1] is not None:
            out.append(self.place_rect(h[1]))
        return out

    def draw(self):
        self.frame_start()
        g = self.game
        CW, CH = self.CW, self.CH
        for i in range(28):
            if g.gone[i]:
                continue
            x, y = self.pos(i)
            if g.free(i):
                self.card(x, y, g.pyr[i], 100)
            else:
                self.back(x, y)
        x, y, _w, _h = self.stock_rect()
        if g.stock:
            self.back(x, y)
            self.text(x + CW / 2, y + CH + 11, str(len(g.stock)), 9, "#9fd4b4")
        else:
            self.slot(x, y, "↻" if g.can_draw() else "")
        x, y, _w, _h = self.waste_rect()
        x2, _y2, _w2, _h2 = self.waste2_rect()
        if g.waste:
            for j in range(min(3, len(g.waste) - 2), 0, -1):                  # the rest of the waste is a pile under the second card
                self.rect(x2 - 3 * j, y, CW, CH, self.FACE, "#2a2a2a")
            if len(g.waste) >= 2:
                self.card(x2, y, g.waste[-2])
            else:
                self.slot(x2, y)
            self.card(x, y, g.waste[-1])
            self.text((x2 + x + CW) / 2, y + CH + 11, "%d in the waste" % len(g.waste), 9, "#9fd4b4")
        else:
            self.slot(x2, y)
            self.slot(x, y)
        if self.sel is not None:
            sx, sy, sw, sh = self.place_rect(self.sel)
            c, k, ox, oy = self.canvas, self.k, self.ox, self.oy
            c.create_rectangle(ox + sx * k - 2, oy + sy * k - 2, ox + (sx + sw) * k + 2, oy + (sy + sh) * k + 2, outline="#4ac8ff", width=max(2, int(3 * k)))
        if g.dead_end() and not self.fly:                                     # not a block: you may still draw / redeal, but it cannot be won any more
            self.text(self.BASE[0] / 2, self.BASE[1] - 12, "Dead end: a card can't be matched any more. U: undo", 10, "#ff9a8a")
        self.draw_marks()
        self.draw_banners()

    def fountain_from(self):
        return self.BASE[0] / 2 - self.CW / 2, 200


# ============================================================================================ TriPeaks
class TriPeaksApp(CardGameApp):
    """TriPeaks: click an uncovered card that is one rank above or below the card on the waste. Play a long run before you turn over the stock."""
    BASE = (760, 520)
    TITLE = "TriPeaks"
    ID = "tripeaks"
    GAME = "tripeaks"
    CW, CH = 58, 80
    PITCH = 64
    TOP_Y, ROW = 22, 40

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        x0 = (self.BASE[0] - (9 * self.PITCH + self.CW)) / 2
        self.xs = {}
        for k in range(10):
            self.xs[18 + k] = x0 + k * self.PITCH
        for i in range(17, -1, -1):
            cov = ce.TRI_COVER[i]
            self.xs[i] = sum(self.xs[k] for k in cov) / 2.0
        self.rowof = {}
        for i in range(28):
            self.rowof[i] = 0 if i < 3 else 1 if i < 9 else 2 if i < 18 else 3
        self.start()

    def make_game(self, seed, level):
        g = ce.TriPeaks(seed, ce.level_info("tripeaks", level)["wrap"])
        g.level = level
        return g

    def apply(self, item):
        g = self.game
        if item[0] == "t":
            return "found" if g.take(int(item[1])) else None
        if item[0] == "d":
            return g.draw()
        return None

    def info_text(self):
        return f"Score {self.game.score}   Streak {self.game.streak}   Best streak {self.game.best_streak}"

    def hint_text(self):
        return "Click a free card one up or one down from the card on the right. Stock: click it. U undo, H hint, N new game."

    def level_text(self):
        return "Level: " + self.level.capitalize() + (" (king-ace wraps)" if self.level == "easy" else " (no wrapping)")

    def pos(self, i):
        return self.xs[i], self.TOP_Y + self.rowof[i] * self.ROW

    def stock_rect(self):
        return 250, 330, self.CW, self.CH

    def stock_pos(self):
        return 250, 330

    def waste_rect(self):
        return 340, 330, self.CW, self.CH

    def hit(self, gx, gy):
        g = self.game
        x, y, w, h = self.stock_rect()
        if x <= gx <= x + w and y <= gy <= y + h:
            return ("s",)
        for i in range(27, -1, -1):                                        # the bottom row is drawn last = on top
            if g.gone[i]:
                continue
            x, y = self.pos(i)
            if x <= gx <= x + self.CW and y <= gy <= y + self.CH:
                return ("p", i)
        return None

    def press(self, e):
        self.canvas.focus_set()
        if self.fly is not None:
            return
        self.end_anim()
        self.clear_marks()
        h = self.hit(*self.to_units(e.x, e.y))
        g = self.game
        if h is None:
            return
        if h[0] == "s":
            if g.can_draw():
                self.act(["d"])
            else:
                self.sfx("error")
            return
        i = h[1]
        if g.can_take(i):
            self.act(["t", i], "good")
        else:
            self.sfx("error")

    def game_key(self, key):
        if key in ("space", "d", "D") and self.game.can_draw():
            self.act(["d"])

    def hint_rects(self):
        h = self.game.hint()
        if h is None:
            return None
        if h == "s":
            return [self.stock_rect()]
        x, y = self.pos(h)
        return [(x, y, self.CW, self.CH)]

    def draw(self):
        self.frame_start()
        g = self.game
        CW, CH = self.CW, self.CH
        for i in range(28):                                                # the top peaks first, the free bottom row over them
            if g.gone[i]:
                continue
            x, y = self.pos(i)
            if g.free(i):
                self.card(x, y, g.pyr[i], 100)
            else:
                self.back(x, y)
        x, y, _w, _h = self.stock_rect()
        if g.stock:
            self.back(x, y)
            self.text(x + CW / 2, y + CH + 11, str(len(g.stock)), 9, "#9fd4b4")
        else:
            self.slot(x, y)
        x, y, _w, _h = self.waste_rect()
        self.card(x, y, g.waste[-1], 100)
        self.draw_marks()
        self.draw_banners()

    def fountain_from(self):
        return self.BASE[0] / 2 - self.CW / 2, 200


# ============================================================================================ Blackjack
class BlackjackApp(CardGameApp):
    """Blackjack against the dealer: hit, stand, double down or split a pair. Played for fun, with no chips; the dealer stands on 17."""
    CHEAT = ("See dealer's hand", "The dealer's face-down card is shown.")
    BASE = (700, 500)
    TITLE = "Blackjack"
    ID = "blackjack"
    GAME = None
    CW, CH = 72, 98
    DEALER_Y, PLAYER_Y = 46, 292
    STEP_MS = 420

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        cfg = cardart.cards_cfg(tool.cfg)
        self.game = ce.Blackjack(record=cfg.get("bj_record"), best_streak=cfg.get("bj_streak", 0))
        self.shown = 99                               # how many of the dealer's cards are face up (counted up while the dealer plays)
        self.say = ""
        for w in (self.new_btn, self.undo_btn, self.hint_btn):
            w.pack_forget()
        self.btns = {}
        for key, text, cmd in (("deal", "Deal", self.do_deal), ("hit", "Hit", self.do_hit), ("stand", "Stand", self.do_stand),
                               ("double", "Double", self.do_double), ("split", "Split", self.do_split)):
            b = tk.Button(self.bar, text=text, command=cmd, width=6)
            b.pack(side="left", padx=(8 if key == "deal" else 1, 1))
            self.btns[key] = b
        self.start()

    def start(self):
        self.finish_setup()

    def is_stuck(self):
        return False

    def cheat_toggle(self):                                  # the face-down card turns over (or back) with the usual animation
        self.end_anim()
        old = self.snap()
        self.cheating = not self.cheating
        self.mark_cheat()
        self.cheat_show()
        self.animate(old)
        self.canvas.focus_set()

    # no seeds, no saving of a half-played round: what is kept is the record (rounds won, lost, pushed) and the best streak
    def save_state(self):
        self.save_job = None
        cfg = cardart.cards_cfg(self.tool.cfg)
        cfg["bj_record"] = dict(self.game.record)
        cfg["bj_streak"] = self.game.best_streak
        self.tool.save()

    def leaving(self):
        self.save_state()

    def best(self):
        return self.game.best_streak

    def set_best(self, score):
        pass

    def refresh_labels(self):
        g = self.game
        r = g.record
        self.info.config(text=f"Won {r['win']}   Lost {r['lose']}   Pushed {r['push']}")
        self.best_label.config(text=f"Best streak {g.best_streak}")
        play = g.phase == "play"
        dealing = g.phase == "play" or self.shown < len(g.dealer)
        self.btns["deal"].config(text="Deal", state="normal" if (not dealing and g.can_deal()) else "disabled")
        self.btns["hit"].config(state="normal" if play and g.can_hit() else "disabled")
        self.btns["stand"].config(state="normal" if play and g.can_hit() else "disabled")
        self.btns["double"].config(state="normal" if play and g.can_double() else "disabled")
        self.btns["split"].config(state="normal" if play and g.can_split() else "disabled")
        self.hint.config(text=self.hint_text())

    def hint_text(self):
        return "Press Deal. Keys: Enter deal, H hit, S stand, D double, X split. Just for fun: no chips, no money."

    # ---- the round
    def stock_pos(self):                                      # the shoe
        return self.BASE[0] - self.CW - 24, 14

    def vanish_pos(self, undo=False):                         # the old cards are swept up and away
        return self.BASE[0] - self.CW - 24, -self.CH - 10

    def do_deal(self):
        g = self.game
        if self.shown < 99:                           # the dealer is still turning cards over
            return
        self.end_anim()
        old = self.snap()
        if g.can_deal():
            self.say = ""
            self.shown = 99
            g.deal()
            self.sfx("slide")
            if g.phase == "over":
                self.finish_round(natural=True)
        self.after_action(old, fresh=True)

    def do_hit(self):
        self.end_anim()
        old = self.snap()
        if self.game.hit():
            self.sfx("slide")
            self.after_action(old)

    def do_stand(self):
        self.end_anim()
        old = self.snap()
        if self.game.stand():
            self.sfx("tile")
            self.after_action(old)

    def do_double(self):
        self.end_anim()
        old = self.snap()
        if self.game.double():
            self.sfx("place")
            self.after_action(old)

    def do_split(self):
        self.end_anim()
        old = self.snap()
        if self.game.split():
            self.sfx("place")
            self.after_action(old)

    def after_action(self, old=None, fresh=False):
        g = self.game
        if g.phase == "over" and not self.say:
            self.finish_round()
        self.refresh_labels()
        if old:
            self.animate(old, origin=self.stock_pos(), ghost_to=self.vanish_pos() if fresh else None, fresh=fresh, stagger=0.14 if fresh else 0.1)
        else:
            self.draw_now()
        self.save_state()
        self.canvas.focus_set()

    def finish_round(self, natural=False):
        """The round is settled: the dealer's cards are turned over one by one, then the result is shown."""
        g = self.game
        self.say = "…"
        self.shown = 1 if not natural else 1
        self.later(self.STEP_MS, self._reveal)

    def _reveal(self):
        g = self.game
        if not self.ok():
            return
        old = self.snap()
        self.shown += 1
        self.sfx("tile")
        if self.shown >= len(g.dealer):
            self.shown = 99
            self.say = self.result_text()
            good = sum(1 for r in g.results if r in ("win", "blackjack"))
            bad = sum(1 for r in g.results if r in ("lose", "bust"))
            self.achieve("hands", len(g.results), True)
            self.achieve("wins", good, True)
            self.achieve("naturals", sum(1 for r in g.results if r == "blackjack"), True)
            self.achieve("streak", g.streak)
            self.sfx("win" if good > bad else ("gameover" if bad > good else "menu_move"))
        else:
            self.later(self.STEP_MS, self._reveal)
        self.refresh_labels()
        self.animate(old)

    def result_text(self):
        names = {"win": "WIN", "blackjack": "BLACKJACK", "push": "PUSH", "lose": "LOSE", "bust": "BUST"}
        return "   |   ".join(names[res] for res in self.game.results)

    def game_key(self, key):
        if key in ("Return", "space", "KP_Enter"):
            self.do_deal()
        elif key in ("h", "H"):
            self.do_hit()
        elif key in ("s", "S"):
            self.do_stand()
        elif key in ("d", "D"):
            self.do_double()
        elif key in ("x", "X"):
            self.do_split()

    def key_down(self, key):                                 # (no undo, no new game: a round is the game)
        if self.fly is not None:
            return
        self.game_key(key)

    # ---- drawing
    def hand_x(self, n, count, i):
        """Left edge of card i of a hand of `count` cards, the hand centred on x = n."""
        step = min(self.CW + 8, 330 / max(1, count))
        w = (count - 1) * step + self.CW
        return n - w / 2 + i * step

    def draw_hand(self, cards, cx, y, hidden_from=None):
        for i, n in enumerate(cards):
            x = self.hand_x(cx, len(cards), i)
            if hidden_from is not None and i >= hidden_from:
                self.back(x, y)
            else:
                self.card(x, y, n)

    def draw(self):
        self.frame_start()
        g = self.game
        bw = self.BASE[0]
        self.text(bw / 2, 16, "DEALER STANDS ON 17     BLACKJACK BEATS ALL BUT BLACKJACK", 9, "#9fd4b4")
        sx, sy = self.stock_pos()                                      # the shoe
        self.back(sx + 5, sy + 5)
        self.back(sx, sy)
        if g.dealer:
            hide = 1 if g.phase == "play" else (self.shown if self.shown < len(g.dealer) else None)
            if self.cheating and g.phase == "play":
                hide = None                                                  # the cheat: the dealer's whole hand is face up
            self.draw_hand(g.dealer, bw / 2, self.DEALER_Y, hidden_from=hide)
            if hide is None or hide >= 2:
                total = ce.bj_value(g.dealer[:hide] if hide else g.dealer)[0]
                self.text(bw / 2, self.DEALER_Y + self.CH + 14, "Dealer %d" % total, 11, "#ffffff")
            else:
                self.text(bw / 2, self.DEALER_Y + self.CH + 14, "Dealer", 11, "#ffffff")
        else:
            self.slot(bw / 2 - self.CW / 2, self.DEALER_Y)
        n = len(g.hands)
        for hi, h in enumerate(g.hands):
            cx = bw / 2 if n == 1 else bw * (0.27 if hi == 0 else 0.73)
            self.draw_hand(h["cards"], cx, self.PLAYER_Y)
            total, soft = ce.bj_value(h["cards"])
            label = "%d%s" % (total, " (soft)" if soft and total < 21 else "") + ("  doubled" if h["doubled"] else "")
            col = "#ffe94a" if (g.phase == "play" and hi == g.active and not h["done"]) else "#ffffff"
            self.text(cx, self.PLAYER_Y + self.CH + 14, label, 11, col)
            if g.phase == "over" and self.shown >= 99 and hi < len(g.results):
                res = g.results[hi]
                self.text(cx, self.PLAYER_Y - 16, {"win": "WIN", "blackjack": "BLACKJACK!", "push": "PUSH", "lose": "LOSE", "bust": "BUST"}[res],
                          14, "#6bff6b" if res in ("win", "blackjack") else ("#f85149" if res in ("lose", "bust") else "#ffe94a"))
        if not g.hands:
            self.text(bw / 2, self.PLAYER_Y + 40, "Press Deal to play", 12, "#ffffff")
        if self.say:
            self.text(bw / 2, self.BASE[1] - 22, self.say, 12, "#ffe94a")


# ============================================================================================ Higher / Lower
class HigherLowerApp(CardGameApp):
    """Higher or Lower: is the next card higher or lower than this one (ace low, king high)? A wrong guess ends the run; the same rank is not counted."""
    CHEAT = ("Peek at the next card", "The next card is shown face up.")
    BASE = (600, 440)
    TITLE = "Higher or Lower"
    ID = "highlow"
    GAME = None
    CW, CH = 110, 150

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.game = ce.HigherLower(best=self.best())
        self.flash = None                         # (colour, until)
        self.note = ""
        for w in (self.undo_btn, self.hint_btn):
            w.pack_forget()
        self.hi_btn = tk.Button(self.bar, text="Higher", width=9, command=lambda: self.guess(True))
        self.hi_btn.pack(side="left", padx=(8, 2))
        self.lo_btn = tk.Button(self.bar, text="Lower", width=9, command=lambda: self.guess(False))
        self.lo_btn.pack(side="left", padx=2)
        self.odds_var = tk.BooleanVar(value=bool(cardart.cards_cfg(tool.cfg).get("hl_odds", True)))
        tk.Checkbutton(self.bar, text="Show what is left", variable=self.odds_var, command=self.odds_changed).pack(side="left", padx=8)
        self.start()

    def start(self):
        self.finish_setup()

    def is_stuck(self):
        return False

    def odds_changed(self):
        cardart.cards_cfg(self.tool.cfg)["hl_odds"] = bool(self.odds_var.get())
        self.tool.save()
        self.draw_now()
        self.canvas.focus_set()

    def save_state(self):
        self.save_job = None

    def leaving(self):
        pass

    def stock_pos(self):                                      # the face-down card the next one comes from
        return self.BASE[0] - self.CW - 60, 96

    def new_game(self):
        self.end_anim()
        old = self.snap()
        self.game.new_game()
        self.flash = None
        self.note = ""
        self.refresh_labels()
        self.animate(old, origin=self.stock_pos(), fresh=True)
        self.canvas.focus_set()

    def info_text(self):
        return f"Streak {self.game.streak}"

    def refresh_labels(self):
        g = self.game
        self.info.config(text=self.info_text())
        self.best_label.config(text=f"Best streak {max(self.best(), g.best)}")
        state = "disabled" if g.over else "normal"
        self.hi_btn.config(state=state)
        self.lo_btn.config(state=state)
        self.hint.config(text="Up / H: higher    Down / L: lower    N: new game. The same rank is just turned over.")

    def guess(self, higher):
        g = self.game
        if g.over:
            return
        self.end_anim()
        old = self.snap()
        r = g.guess(higher)
        self.set_best(g.best)
        self.achieve("guesses", 1, True)
        self.achieve("streak", g.streak)
        if r == "right":
            self.flash = ("#6bff6b", time.perf_counter() + 0.6)
            self.note = "Right!"
            self.sfx("good")
        elif r == "same":
            self.flash = ("#ffe94a", time.perf_counter() + 0.6)
            self.note = "The same rank - no change."
            self.sfx("menu_move")
        else:
            self.flash = ("#f85149", time.perf_counter() + 1.0)
            self.note = "Wrong!  Streak %d.   N: new game" % g.streak
            self.sfx("gameover")
        self.refresh_labels()
        self.animate(old, origin=self.stock_pos())
        self.later(700, self._unflash)
        self.canvas.focus_set()

    def _unflash(self):
        if self.flash and time.perf_counter() >= self.flash[1] - 0.01:
            self.flash = None
            self.draw_now()

    def game_key(self, key):
        pass

    def key_down(self, key):
        if key in ("n", "N"):
            self.new_game()
        elif key in ("Up", "h", "H", "w", "W"):
            self.guess(True)
        elif key in ("Down", "l", "L", "s", "S"):
            self.guess(False)

    def draw(self):
        self.frame_start()
        g = self.game
        bw, bh = self.BASE
        CW, CH = self.CW, self.CH
        cx = bw / 2 - CW / 2
        cy = 96
        if g.last is not None:                                          # the card before, small and to the left
            old = CW * 0.62
            saved = (self.CW, self.CH)
            self.CW, self.CH = int(CW * 0.62), int(CH * 0.62)
            self.card(60, cy + 40, g.last)
            self.CW, self.CH = saved
            self.text(60 + old / 2, cy + 40 + CH * 0.62 + 14, "before", 9, "#9fd4b4")
        if self.flash and time.perf_counter() < self.flash[1]:
            self.rect(cx - 6, cy - 6, CW + 12, CH + 12, self.flash[0])
        self.card(cx, cy, g.cur)
        if not g.over:
            if self.cheating and g.deck:
                self.card(bw - CW - 60, cy, g.deck[-1])                      # the cheat: the next card is face up
            else:
                self.back(bw - CW - 60, cy)
                self.text(bw - CW / 2 - 60, cy + CH / 2, "?", 40, "#9fc3ff")
        self.text(bw / 2, 40, "Streak %d" % g.streak, 26, "#ffe94a")
        if self.note:
            self.text(bw / 2, bh - 78, self.note, 14, "#f85149" if g.over else "#ffffff")
        if self.odds_var.get() and not g.over:
            hi, lo, same = g.odds()
            self.text(bw / 2, bh - 46, "Left in the pack:  %d higher    %d lower    %d the same" % (hi, lo, same), 10, "#9fd4b4")
            self.text(bw / 2, bh - 28, "%d cards left" % len(g.deck), 9, "#9fd4b4")
        if g.over:
            self.text(bw / 2, bh - 36, "Best streak %d" % max(self.best(), g.best), 11, "#9fd4b4")


# ============================================================================================ the screen to pick a game
CARD_GAMES = {"cards": CardsHubApp, "daily": DailyApp, "customize": CustomizeApp, "freecell": FreeCellApp, "spider": SpiderApp, "pyramid": PyramidApp, "tripeaks": TriPeaksApp,
              "blackjack": BlackjackApp, "highlow": HigherLowerApp}
