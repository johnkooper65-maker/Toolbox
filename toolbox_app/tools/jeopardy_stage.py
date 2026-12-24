"""The Jeopardy stage: the animated board you play on. One canvas, drawn 60 times a second while something moves.

Everything is drawn in a made-up 1600 x 900 space and scaled to the window, so it looks the same at any size.
Screens (phases):  title -> intro (the board builds up) -> board -> open (the tile zooms to full size) -> [dd -> wager] -> clue (the question
types out, a timer runs) -> flip (the card turns over) -> answer (mark the teams) -> close (the card shrinks back into its tile) -> board ...
then roundend -> next round / final (final_intro, final_wager, final_clue, final_reveal) -> end (podium and confetti).
The menu is a panel that slides in over the board at any time.

Clicking while something is animating skips to the end of that animation, so a host is never kept waiting.
The rules are in jeopardy_engine.Session; this file only shows them."""
import math
import random
import time
import tkinter as tk
import tkinter.font as tkfont

from PIL import Image, ImageTk

from toolbox_app import jeopardy_engine as je

VW, VH = 1600, 900
FULL = (60, 30, 1540, 705)                     # the card when a clue is open
BOARD = (40, 30, 1560, 705)
SCORE_Y = (735, 880)
FAMILY = "Segoe UI"
MENU_W = 520


class Stage:
    # Tests (and nothing else) change these:
    clock = staticmethod(time.monotonic)

    def __init__(self, canvas, host):
        self.c = canvas
        self.host = host
        self.session = None
        self.game = None
        self.col = je.THEMES["Classic blue"]
        self.phase = "none"
        self.t0 = 0.0
        self.dur = 0.0
        self.nxt = None
        self.hits = []
        self.hover = None
        self.hover_hit = None
        self.scale, self.ox, self.oy = 1.0, 0.0, 0.0
        self.disp = []
        self.pops = []                      # floating "+200" notes: [team, text, colour, t0]
        self.menu_open = False
        self.menu_t0 = -10.0
        self.cur_rect = FULL
        self.clue_t0 = 0.0
        self.timer_start = None
        self.marks = {}
        self.isl_p = 0.0                    # how far the side island is open (0 pill .. 1 open), smoothed
        self.isl_t = 0.0
        self.isl_pin = None                 # None = opens on hover, True = kept open, False = kept closed
        self.mouse = None                   # the mouse in the 1600 x 900 space (None = outside)
        self.ll_pick = None                 # the lifeline waiting for the host to say which team uses it
        self.ll_note = None                 # (text, colour, t0): what the last lifeline did, shown for a moment
        self.final_marks = {}
        self.confetti = []
        self.images = {}
        self.dirty = True
        self.sound_last = 0.0
        self.tick_last = -1
        self.last_frame = 0.0
        self._anim_prev = False
        self._rng = random.Random()
        self._job = None
        self.alive = True
        canvas.bind("<Configure>", lambda e: self.invalidate())
        canvas.bind("<Motion>", self._motion)
        canvas.bind("<Leave>", lambda e: (setattr(self, "mouse", None), self._set_hover(None, None), setattr(self, "dirty", True)))
        canvas.bind("<Button-1>", self._click)
        self.loop()

    # ------------------------------------------------------------------ time and phases
    @property
    def settings(self):
        return self.game["settings"] if self.game else je.DEFAULT_SETTINGS

    def speed(self):
        return max(0.25, float(self.settings.get("speed", 1.0)))

    def now(self):
        return self.clock()

    def go(self, phase, dur=0.0, nxt=None):
        """Change screen. With animations off (or a 0 length) it is instant."""
        if not self.settings.get("animations", True):
            dur = 0.0
        self.phase, self.t0, self.dur, self.nxt = phase, self.now(), dur, nxt
        self.dirty = True
        if dur <= 0 and nxt:
            self._finish()

    def p(self):
        """How far the current animation is (0..1; 1 when it is not an animation)."""
        if self.dur <= 0:
            return 1.0
        return je.clamp01((self.now() - self.t0) * self.speed() / self.dur)

    def animating(self):
        return (self.dur > 0 and self.p() < 1.0) or self.island_moving() or self.menu_moving() or bool(self.pops) or bool(self.confetti) or self.phase in ("end",)

    def skip(self):
        """Jump to the end of the animation that is running. True when there was one."""
        if self.dur > 0 and self.p() < 1.0 and self.nxt:
            self._finish()
            return True
        if self.menu_moving():
            self.menu_t0 = self.now() - 10
            self.dirty = True
            return True
        return False

    def _finish(self):
        nxt, self.nxt = self.nxt, None
        self.dur = 0.0
        if nxt:
            nxt()
        self.dirty = True

    def invalidate(self):
        self.dirty = True

    def loop(self):
        self._job = None
        if not self.alive:
            return
        try:
            if self.c.winfo_exists() and self.c.winfo_viewable():
                if self.dur > 0 and self.p() >= 1.0 and self.nxt:
                    self._finish()
                self._tick_things()
                anim = self.animating()
                if self.dirty or anim or self._anim_prev or self.timer_running():
                    self.draw()
                self._anim_prev = anim
        except tk.TclError:
            return
        except Exception as e:  # noqa: BLE001 - the picture must never stop the game
            try:
                from toolbox_app.core import log_error
                log_error("jeopardy stage", e)
            except Exception:  # noqa: BLE001
                pass
        if self.alive:
            try:
                self._job = self.c.after(16, self.loop)
            except tk.TclError:
                pass

    def stop(self):
        self.alive = False
        if self._job is not None:
            try:
                self.c.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def _tick_things(self):
        t = self.now()
        dt = max(0.0, min(0.1, t - self.last_frame)) if self.last_frame else 0.016
        self.last_frame = t
        if self.session:
            for i, s in enumerate(self.session.scores):                                   # scores count up and down
                if i >= len(self.disp):
                    self.disp.append(s)
                d = s - self.disp[i]
                if abs(d) > 0.5:
                    self.disp[i] += d * min(1.0, dt * 6.0) if self.settings.get("animations", True) else d
                    if abs(s - self.disp[i]) < 1:
                        self.disp[i] = s
                    self.dirty = True
        self.pops = [x for x in self.pops if t - x[3] < 1.4]
        for q in self.confetti:
            q[0] += q[2] * dt * 60
            q[1] += q[3] * dt * 60
            q[3] += 0.12 * dt * 60
            q[6] += q[7] * dt * 60
        self.confetti = [q for q in self.confetti if q[1] < VH + 40]
        if self.phase == "end" and len(self.confetti) < 90 and self.settings.get("animations", True) and self.winners_shown():
            for _ in range(3):
                self.confetti.append([self._rng.uniform(0, VW), -20, self._rng.uniform(-1.5, 1.5), self._rng.uniform(1, 4), self._rng.choice(je.TEAM_COLORS),
                                      self._rng.uniform(8, 16), self._rng.uniform(0, 6), self._rng.uniform(-.2, .2)])
        # the clue timer: a tick for the last seconds, a buzz at zero
        if self.timer_running():
            left = self.time_left()
            sec = int(math.ceil(left))
            if left <= 0 and self.tick_last != 0:
                self.tick_last = 0
                self.sound("wrong")
            elif 0 < sec <= 5 and sec != self.tick_last:
                self.tick_last = sec
                self.sound("tick")

    def sound(self, kind):
        je.play_tone(kind, bool(self.settings.get("sound", True)))
        self.host_event("sound", kind=kind)

    def host_event(self, name, **kw):
        fn = getattr(self.host, "stage_event", None)
        if fn:
            fn(name, **kw)

    # ------------------------------------------------------------------ starting a game
    def load(self, game):
        """Show a game's title screen."""
        self.game = je.clean(game)
        self.col = je.THEMES[self.game["theme"]]
        self.session = je.Session(self.game)
        self.disp = [0] * len(self.session.scores)
        self.marks, self.final_marks, self.pops, self.confetti = {}, {}, [], []
        self.timer_start = None
        self.menu_open = False
        self.images = {}
        self.go("title")

    def restart(self):
        if self.game:
            self.load(self.game)

    def start_game(self):
        if not self.session:
            return
        self.sound("reveal")
        self.begin_round()

    def begin_round(self):
        self.go("intro", 3.0, lambda: self.go("board"))
        self.sound("reveal")

    # ------------------------------------------------------------------ geometry
    def board_dims(self):
        rnd = self.session.board
        return len(rnd["categories"]), len(rnd["categories"][0]["clues"])

    def cat_rect(self, c):
        n, rows = self.board_dims()
        gap = 10
        w = (BOARD[2] - BOARD[0] - gap * (n - 1)) / n
        x = BOARD[0] + c * (w + gap)
        return (x, BOARD[1], x + w, BOARD[1] + 120)

    def tile_rect(self, c, k):
        n, rows = self.board_dims()
        gap = 10
        w = (BOARD[2] - BOARD[0] - gap * (n - 1)) / n
        top = BOARD[1] + 120 + gap
        h = (BOARD[3] - top - gap * (rows - 1)) / rows
        x = BOARD[0] + c * (w + gap)
        y = top + k * (h + gap)
        return (x, y, x + w, y + h)

    def score_rect(self, i):
        n = len(self.session.scores)
        gap = 12
        w = (BOARD[2] - BOARD[0] - gap * (n - 1)) / n
        x = BOARD[0] + i * (w + gap)
        return (x, SCORE_Y[0], x + w, SCORE_Y[1])

    # ------------------------------------------------------------------ canvas helpers
    def fs(self, size):
        return (FAMILY, max(7, int(size * self.scale)), "bold")

    def X(self, x):
        return self.ox + x * self.scale

    def Y(self, y):
        return self.oy + y * self.scale

    def rect(self, r, fill, outline="", width=0, radius=0):
        x0, y0, x1, y1 = self.X(r[0]), self.Y(r[1]), self.X(r[2]), self.Y(r[3])
        if radius > 0 and x1 - x0 > 8 and y1 - y0 > 8:
            rr = min(radius * self.scale, (x1 - x0) / 2, (y1 - y0) / 2)
            pts = [x0 + rr, y0, x1 - rr, y0, x1, y0, x1, y0 + rr, x1, y1 - rr, x1, y1, x1 - rr, y1, x0 + rr, y1, x0, y1, x0, y1 - rr, x0, y0 + rr, x0, y0]
            return self.c.create_polygon(pts, smooth=True, fill=fill, outline=outline, width=width)
        return self.c.create_rectangle(x0, y0, x1, y1, fill=fill, outline=outline, width=width)

    def c_oval(self, r, fill, outline):
        return self.c.create_oval(self.X(r[0]), self.Y(r[1]), self.X(r[2]), self.Y(r[3]), fill=fill or "", outline=outline, width=2)

    _fonts = {}

    def measure(self, s, size):
        """How wide (in screen pixels) the longest line of s is at this size."""
        font = self.fs(size)
        f = Stage._fonts.get(font)
        if f is None:
            try:
                f = Stage._fonts[font] = tkfont.Font(root=self.c, font=font)
            except tk.TclError:
                return 0
        return max((f.measure(line) for line in str(s).split("\n")), default=0)

    def fit_size(self, s, size, width, words=False, least=10):
        """The biggest size (down to `least`) at which s fits `width` (virtual pixels): the whole text, or with words=True just its longest word
        (the text is wrapped, but a word is never cut in two)."""
        if not width:
            return size
        pieces = str(s).split() if words else [str(s)]
        longest = max(pieces, key=len) if pieces else ""
        limit = width * self.scale
        while size > least and self.measure(longest, size) > limit:
            size -= 1
        return size

    def text(self, x, y, s, size=40, fill="#ffffff", anchor="center", width=None, shadow=False, justify="center", fit=False):
        if fit and width:
            size = self.fit_size(s, size, width)
        kw = {"text": s, "font": self.fs(size), "anchor": anchor, "justify": justify}
        if width:
            kw["width"] = max(20, int(width * self.scale))
        if shadow:
            self.c.create_text(self.X(x) + 2 * self.scale, self.Y(y) + 2 * self.scale, fill="#000000", **kw)
        return self.c.create_text(self.X(x), self.Y(y), fill=fill, **kw)

    def button(self, r, label, action, data=None, fill=None, fg=None, size=26, enabled=True):
        hov = self.hover_hit == (action, data) and enabled
        base = fill or self.col["accent"]
        col = je.mix_colour(base, "#ffffff", 0.25) if hov else base
        if not enabled:
            col = je.mix_colour(base, self.col["bg"], 0.6)
        self.rect(r, col, outline="#000000" if self.col["bg"] != "#000000" else "#ffffff", width=1, radius=14)
        self.text((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, label, size, fg or self.contrast(base), width=max(20, r[2] - r[0] - 14), fit=True)
        if enabled:
            self.hits.append((r, action, data))

    @staticmethod
    def contrast(colour):
        r, g, b = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
        return "#000000" if (r * 299 + g * 587 + b * 114) / 1000 > 150 else "#ffffff"

    def picture(self, name, box):
        """The clue's picture fitted into box (virtual coordinates), or None."""
        path = self.host.media_path(name) if name else ""
        if not path:
            return None
        w, h = max(20, int((box[2] - box[0]) * self.scale)), max(20, int((box[3] - box[1]) * self.scale))
        key = (path, w // 8, h // 8)
        photo = self.images.get(key)
        if photo is None:
            try:
                with Image.open(path) as im:
                    im = im.convert("RGBA")
                    im.thumbnail((w, h))
                    photo = ImageTk.PhotoImage(im)
            except (OSError, ValueError):
                photo = False
            if len(self.images) > 12:
                self.images.clear()
            self.images[key] = photo
        if not photo:
            return None
        self.c.create_image(self.X((box[0] + box[2]) / 2), self.Y((box[1] + box[3]) / 2), image=photo)
        return photo

    # ------------------------------------------------------------------ the mouse
    def to_virtual(self, x, y):
        return (x - self.ox) / self.scale, (y - self.oy) / self.scale

    def hit_at(self, x, y):
        vx, vy = self.to_virtual(x, y)
        for r, action, data in reversed(self.hits):
            if r[0] <= vx <= r[2] and r[1] <= vy <= r[3]:
                return action, data
        return None

    def _motion(self, e):
        self.mouse = self.to_virtual(e.x, e.y)
        if self.phase in ("clue", "answer", "flip"):
            self.dirty = True
        h = self.hit_at(e.x, e.y)
        self._set_hover(h[0] if h else None, h[1] if h else None)

    def _set_hover(self, action, data):
        new = (action, data) if action else None
        if new != self.hover_hit:
            self.hover_hit = new
            self.hover = data if action == "tile" else None
            try:
                self.c.config(cursor="hand2" if new else "arrow")
            except tk.TclError:
                pass
            self.dirty = True

    def _click(self, e):
        self.c.focus_set()
        h = self.hit_at(e.x, e.y)
        if self.menu_open and not self.menu_moving():
            vx, _ = self.to_virtual(e.x, e.y)
            if h is None and vx < VW - MENU_W:
                self.toggle_menu()
                return
        if self.skip() and not (h and h[0] in ("menu_item",)):
            return
        if h:
            self.do(h[0], h[1])

    def do(self, action, data=None):
        """Every click and key ends up here (tests call it too)."""
        s = self.session
        if s is None:
            return False
        fn = getattr(self, "a_" + action, None)
        if fn is None:
            return False
        self.dirty = True
        fn(data)
        return True

    # ------------------------------------------------------------------ what the buttons do
    def a_start(self, _):
        self.start_game()

    def a_tile(self, data):
        c, k = data
        if self.phase != "board" or not self.session.open(c, k):
            return
        self.cur_rect = self.tile_rect(c, k)
        self.marks = {}
        self.ll_pick = None
        self.ll_note = None
        self.isl_pin = None
        self.isl_p = 0.0
        self.timer_start = None
        self.tick_last = -1
        self.sound("select")
        self.go("open", 0.6, self._after_open)

    def _after_open(self):
        if self.session.is_dd(*self.session.cur):
            self.sound("daily")
            self.go("dd", 2.4, lambda: self._enter_wager())
        else:
            self._enter_clue()

    def _enter_wager(self):
        self.session.set_wager(max(5, min(self.session.wager_limit(), 100)))
        self.go("wager")

    def a_wager(self, delta):
        s = self.session
        s.set_wager(s.wager + int(delta))

    def a_wager_min(self, _):
        self.session.set_wager(5)

    def a_wager_max(self, _):
        self.session.set_wager(self.session.wager_limit())

    def a_wager_ok(self, _):
        self._enter_clue()

    def _enter_clue(self):
        self.clue_t0 = self.now()
        self.timer_start = None
        self.go("clue")

    def a_reveal(self, _):
        if self.phase == "clue":
            self.timer_start = None
            self.isl_pin = None
            self.ll_pick = None
            self.sound("reveal")
            self.go("flip", 0.7, lambda: self.go("answer"))

    def a_mark(self, data):
        team, ok = data
        s = self.session
        if team in s.fx["passed"]:
            return
        if team in self.marks or not (self.phase == "answer" or (self.phase == "clue" and not ok)):
            return                                   # before the answer is shown a team can only lose the money (a wrong answer)
        delta = s.mark(team, ok)
        self.marks[team] = ok
        self.sound("correct" if ok else "wrong")
        self.pops.append([team, ("+" if delta >= 0 else "") + f"{delta:,}" if (delta or ok) else "0", self.col["good"] if ok else self.col["bad"], self.now()])
        if self.session.is_dd(*s.cur):                      # a daily double is for one team only
            for t in range(len(s.scores)):
                self.marks.setdefault(t, None)

    def a_done(self, _):
        if self.phase not in ("answer", "clue", "wager"):
            return
        self.timer_start = None
        self.ll_pick = None
        self.go("close", 0.55, self._after_close)

    # ---- lifelines (the host clicks one while a clue is showing; with several teams it asks which team uses it)
    def a_lifeline(self, i):
        s = self.session
        if self.phase != "clue" or not (0 <= i < len(s.lifelines)):
            return
        teams = s.teams_for(i)
        if not teams:
            reason = next((s.why_not(t, i) for t in range(len(s.scores)) if s.why_not(t, i)), "")
            self._ll_say(reason or "Nobody can use that now.", self.col["bad"])
            return
        if len(teams) == 1:
            self.a_lifeline_team((i, teams[0]))
        else:
            self.ll_pick = i
            self.sound("select")

    def a_lifeline_team(self, data):
        i, team = data
        s = self.session
        if self.phase != "clue":
            return
        res = s.use_lifeline(team, i)
        self.ll_pick = None
        if not res["ok"]:
            self._ll_say(res["why"], self.col["bad"])
            return
        ll = s.lifelines[i]
        self._ll_say(f"{self.game['teams'][team]['name']} used {ll['name']}.  {res['text']}", ll["color"])
        self.sound("reveal" if res["effect"] == "hint" else "select")
        if res["effect"] == "reroll":
            self.timer_start = None
            self.go("close", 0.55, self._after_reroll)

    def a_island(self, _):
        """A click on the pill keeps it open; a click on the open island closes it."""
        self.isl_pin = False if self.island_target() else True

    def a_lifeline_cancel(self, _):
        self.ll_pick = None

    def _after_reroll(self):
        s = self.session
        s.release()
        self.marks = {}
        self.go("board")

    def _ll_say(self, text, colour):
        self.ll_note = (text, colour, self.now())

    def _after_close(self):
        s = self.session
        s.close()
        self.marks = {}
        if s.round_done():
            self.sound("end")
            self.go("roundend", 1.6, None)
        else:
            self.go("board")

    def a_next_round(self, _):
        if self.session.next_round():
            self.begin_round()

    def a_go_final(self, _):
        self.sound("reveal")
        self.go("final_intro", 2.6, self._enter_final_wager)

    def _enter_final_wager(self):
        s = self.session
        for i in range(len(s.scores)):
            s.final_wagers[i] = min(s.final_wagers[i], max(s.scores[i], 0))
        self.go("final_wager")

    def a_fwager(self, data):
        team, delta = data
        s = self.session
        s.final_wager(team, s.final_wagers[team] + int(delta))

    def a_fwager_max(self, team):
        s = self.session
        s.final_wager(team, s.scores[team])

    def a_final_clue(self, _):
        self.clue_t0 = self.now()
        self.timer_start = None
        self.tick_last = -1
        self.sound("reveal")
        self.go("final_clue", 0.0)

    def too_soon(self, secs):
        """A double click or a held key must not push the final round through two screens at once (the answer used to flash by)."""
        return self.dur <= 0 and self.now() - self.t0 < secs

    def a_final_reveal(self, _):
        if self.phase == "final_clue" and not self.too_soon(0.25):
            self.timer_start = None
            self.sound("reveal")
            self.go("final_flip", 0.7, lambda: self.go("final_reveal"))

    def a_fmark(self, data):
        team, ok = data
        if self.phase != "final_reveal":
            return
        if self.session.final_mark(team, ok) is not None and self.session.final_result[team] is not None:
            self.final_marks[team] = ok
            d = self.session.final_wagers[team]
            self.pops.append([team, ("+" if ok else "-") + f"{d:,}", self.col["good"] if ok else self.col["bad"], self.now()])
            self.sound("correct" if ok else "wrong")

    def a_results(self, _):
        if self.phase == "final_reveal" and self.too_soon(0.25):
            return
        self.sound("end")
        self.go("end", 2.2, None)

    def a_again(self, _):
        self.restart()

    def a_edit(self, _):
        self.host_event("edit")

    def a_games(self, _):
        self.host_event("games")

    def a_score(self, team):
        self.host_event("edit_score", team=team)

    def a_undo(self, _):
        if self.session.undo_last():
            self.dirty = True

    # ---- the menu
    def menu_moving(self):
        return self.now() - self.menu_t0 < 0.45 / self.speed() and self.settings.get("animations", True)

    def toggle_menu(self):
        if self.session is None:
            return
        self.menu_open = not self.menu_open
        self.menu_t0 = self.now()
        self.sound("select")
        self.dirty = True

    def a_menu_item(self, name):
        s = self.session
        if name == "resume":
            self.toggle_menu()
        elif name == "restart":
            self.menu_open = False
            self.restart()
        elif name == "next_round" and s.cur is None and s.has_next_round():
            self.menu_open = False
            self.a_next_round(None)
        elif name == "final" and s.cur is None and s.final_ready():
            self.menu_open = False
            self.a_go_final(None)
        elif name == "sound":
            self.settings["sound"] = not self.settings.get("sound", True)
            self.host_event("settings")
        elif name == "anim":
            self.settings["animations"] = not self.settings.get("animations", True)
            self.host_event("settings")
        elif name == "hostwin":
            self.menu_open = False
            self.host_event("hostwin")
        elif name == "edit":
            self.a_edit(None)
        elif name == "games":
            self.a_games(None)

    def key(self, name):
        """The host's keys: space/enter = the main button of the screen, escape = menu."""
        if self.session is None:
            return
        if name == "escape":
            if self.menu_open:
                self.toggle_menu()
            elif self.phase in ("wager",):
                self.a_done(None)
            else:
                self.toggle_menu()
            return
        if name == "h":
            self.host_event("hostwin")
            return
        if self.skip():
            return
        if self.menu_open:
            return
        ph = self.phase
        if name in ("space", "return"):
            if ph == "title":
                self.start_game()
            elif ph == "clue":
                self.a_reveal(None)
            elif ph == "answer":
                self.a_done(None)
            elif ph == "wager":
                self.a_wager_ok(None)
            elif ph == "final_wager":
                self.a_final_clue(None)
            elif ph == "final_clue":
                self.a_final_reveal(None)
            elif ph == "final_reveal" and len(self.final_marks) + sum(1 for w in self.session.final_wagers if w == 0) >= len(self.session.scores):
                self.a_results(None)
            elif ph == "roundend":
                self._roundend_default()
        elif name.isdigit() and ph == "clue":
            self.a_lifeline(int(name) - 1)
        elif name.isdigit() and ph == "answer":
            t = int(name) - 1
            if 0 <= t < len(self.session.scores):
                self.a_mark((t, True))

    def _roundend_default(self):
        s = self.session
        if s.has_next_round():
            self.a_next_round(None)
        elif s.final_ready():
            self.a_go_final(None)
        else:
            self.a_results(None)

    # ------------------------------------------------------------------ the timer
    def timer_len(self):
        if self.phase == "final_clue":
            return self.settings.get("final_seconds", 30)
        base = self.settings.get("think_seconds", 0)
        s = self.session
        return base + s.extra_time() if base > 0 and s is not None and s.cur is not None else base

    def type_dur(self, text):
        if not self.settings.get("typewriter", True) or not self.settings.get("animations", True):
            return 0.0
        return min(2.5, 0.25 + len(text) / 70.0) / self.speed()

    def timer_running(self):
        return self.phase in ("clue", "final_clue") and self.timer_len() > 0 and self.clue_ready()

    def clue_ready(self):
        text = self.current_text()
        return self.now() - self.clue_t0 >= self.type_dur(text)

    def time_left(self):
        if self.timer_start is None:
            self.timer_start = self.clue_t0 + self.type_dur(self.current_text())
        return max(0.0, self.timer_len() - (self.now() - self.timer_start))

    def host_info(self):
        """What the host needs to see (and the players must not): the open clue with its answer, or the final round's. None when nothing is open."""
        s = self.session
        if s is None or self.game is None:
            return None
        if self.phase.startswith("final") and self.game["final"]["enabled"]:
            f = self.game["final"]
            return {"category": f["category"] or "Final round", "value": "Final round", "question": f["clue"], "answer": f["answer"], "dd": False}
        if s.cur is not None:
            c, k = s.cur
            clue = s.clue(c, k)
            dd = s.is_dd(c, k)
            return {"category": s.board["categories"][c]["name"], "value": (f"Daily double: ${s.wager:,}" if dd and s.wager else ("Daily double" if dd else f"${clue['value']:,}")),
                    "question": clue["question"], "answer": clue["answer"], "dd": dd,
                    "hint": s.hint_text(), "lifelines": "   ".join(f"{self.game['teams'][e['team']]['name']}: {e['name']}" + (f" ({e['text']})" if e["effect"] in ("hint", "time", "double") else "") for e in s.fx["log"])}
        return None

    def current_text(self):
        s = self.session
        if s is None:
            return ""
        if self.phase in ("final_clue",):
            return self.game["final"]["clue"]
        if s.cur is not None:
            return s.clue(*s.cur)["question"]
        return ""

    def winners_shown(self):
        return self.phase == "end" and self.p() >= 0.8

    # ------------------------------------------------------------------ drawing
    def draw(self):
        c = self.c
        self.dirty = False
        w, h = max(c.winfo_width(), 200), max(c.winfo_height(), 120)
        self.scale = min(w / VW, h / VH)
        self.ox, self.oy = (w - VW * self.scale) / 2, (h - VH * self.scale) / 2
        c.delete("all")
        self.hits = []
        col = self.col
        c.create_rectangle(0, 0, w, h, fill=col["bg"], outline="")
        s = self.session
        if s is None:
            self.text(VW / 2, VH / 2, "Pick a game in \"My games\" and press Play.", 36, col["panel_text"])
            return
        ph = self.phase
        drawn_board = False
        if ph == "title":
            self.draw_title()
        elif ph in ("intro", "board", "open", "close", "roundend"):
            self.draw_board()
            drawn_board = True
            if ph in ("open", "close"):
                self.draw_card_anim()
            elif ph == "roundend":
                self.draw_roundend()
        elif ph in ("dd", "wager", "clue", "flip", "answer"):
            self.draw_clue_screen()
        elif ph in ("final_intro", "final_wager", "final_clue", "final_flip", "final_reveal"):
            self.draw_final()
        elif ph == "end":
            self.draw_end()
        if ph not in ("title", "end", "final_intro") and ph != "intro":
            self.draw_scores()
        elif ph == "intro":
            self.draw_scores(alpha=self.p())
        self.draw_pops()
        for q in self.confetti:
            r = q[5] * self.scale
            x, y = self.X(q[0]), self.Y(q[1])
            c.create_polygon(x, y - r, x + r, y, x, y + r, x - r, y, fill=q[4], outline="")
        if self.menu_open or self.menu_moving():
            self.draw_menu()
        if ph not in ("title", "none"):
            self.button((VW - 190, 3, VW - 40, 27), "☰ Menu", "menu_toggle", None, fill=je.mix_colour(col["bg"], "#ffffff", 0.18), fg=col["panel_text"], size=14)
        _ = drawn_board

    def a_menu_toggle(self, _):
        self.toggle_menu()

    def draw_title(self):
        col, s = self.col, self.session
        t = self.now() - self.t0
        pulse = 0.5 + 0.5 * math.sin(t * 2.0)
        title = self.game["title"]
        size = 96 if len(title) <= 16 else (72 if len(title) <= 28 else 54)
        size = self.fit_size(title, size, 1450, words=True, least=30)
        one_line = self.measure(title, size) <= 1450 * self.scale
        lines = 1 if one_line else 2
        gap = (size * 1.35) * (lines - 1)                    # a title on two lines pushes everything under it down
        self.text(VW / 2, 230 + gap / 2, title, size, col["tile_text"], shadow=True, width=1450)
        y = 230 + gap + size * 0.9 + 40
        n_cat = len(self.game["rounds"][0]["categories"])
        self.text(VW / 2, y, f"{n_cat} categories  •  {je.count_clues(self.game)} clues  •  {len(self.game['rounds'])} round(s)"
                  + ("  •  final round" if s.final_ready() else ""), 30, col["panel_text"], width=1450, fit=True)
        names = "   ".join(f"● {t_['name']}" for t_ in self.game["teams"])
        self.text(VW / 2, y + 62, names, 26, col["panel_text"], width=1400, fit=True)
        top = max(540, y + 150)
        r = (VW / 2 - 200, top, VW / 2 + 200, top + 100)
        self.button(r, "▶  Start", "start", None, fill=je.mix_colour(col["accent"], "#ffffff", pulse * 0.25), size=44)
        self.text(VW / 2, top + 160, "Space starts  •  Esc opens the menu", 20, je.mix_colour(col["panel_text"], col["bg"], 0.4))
        if self.animating():
            self.dirty = True

    # ---- the board
    def draw_board(self):
        col, s = self.col, self.session
        n, rows = self.board_dims()
        ph, p = self.phase, self.p()
        intro = ph == "intro"
        total = 3.0
        t_el = p * total
        if intro:                                                  # the round's name first
            ban = je.clamp01(1.0 - (t_el - 0.9) / 0.5)
            if ban > 0:
                self.rect((0, 0, VW, VH), je.mix_colour(col["bg"], col["accent"], 0.0))
                sc = je.ease_out_back(je.clamp01(t_el / 0.6))
                self.text(VW / 2, VH / 2, s.board["name"], int(110 * (0.6 + 0.4 * sc)), col["tile_text"], shadow=True, width=1500)
                return
        base = 1.4 if intro else 0.0
        for ci, cat in enumerate(s.board["categories"]):
            r = self.cat_rect(ci)
            if intro:
                q = je.clamp01((t_el - base - ci * 0.12) / 0.5)
                if q <= 0:
                    continue
                dy = -(1.0 - je.ease_out_back(q)) * 220
                r = (r[0], r[1] + dy, r[2], r[3] + dy)
            self.rect(r, col["cat"], outline="#000000", width=2)
            csz = self.fit_size(cat["name"].upper(), 28 if len(cat["name"]) < 14 else 22, r[2] - r[0] - 24, words=True, least=10)
            self.text((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, cat["name"].upper(), csz, col["cat_text"], width=r[2] - r[0] - 16)
        for ci, cat in enumerate(s.board["categories"]):
            for k in range(rows):
                r = self.tile_rect(ci, k)
                used = s.is_used(ci, k)
                empty = not cat["clues"][k]["question"].strip()
                if ph in ("open", "close") and s.cur == (ci, k):
                    used = True if ph == "open" else False
                    if ph == "open":
                        continue
                    if ph == "close":
                        continue
                if intro:
                    q = je.clamp01((t_el - base - 0.7 - ci * 0.12 - k * 0.07) / 0.45)
                    if q <= 0:
                        continue
                    z = je.ease_out_back(q)
                    cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
                    hw, hh = (r[2] - r[0]) / 2 * z, (r[3] - r[1]) / 2 * z
                    r = (cx - hw, cy - hh, cx + hw, cy + hh)
                if used or empty:
                    self.rect(r, col["used"], outline=col["used"], width=1)
                    continue
                hov = self.hover == (ci, k) and ph == "board"
                fill = je.mix_colour(col["tile"], "#ffffff", 0.18) if hov else col["tile"]
                self.rect(r, fill, outline="#000000", width=2)
                if not intro or (r[2] - r[0]) > 80:
                    val = f"${cat['clues'][k]['value']:,}"
                    self.text((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, val, 52 if rows <= 5 else 42, col["tile_text"], shadow=True, width=r[2] - r[0] - 14, fit=True)
                if ph == "board":
                    self.hits.append((r, "tile", (ci, k)))

    def draw_card_anim(self):
        col, s = self.col, self.session
        p = je.ease_in_out(self.p())
        if self.phase == "close":
            p = 1.0 - p
        r0, r1 = self.cur_rect, FULL
        r = tuple(je.lerp(a, b, p) for a, b in zip(r0, r1))
        fill = je.mix_colour(col["tile"], col["panel"], p)
        self.rect(r, fill, outline="#000000", width=3)
        c, k = s.cur
        val = f"${s.clue(c, k)['value']:,}"
        self.text((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, val, int(je.lerp(52, 120, p)), col["tile_text"], shadow=True)

    def draw_roundend(self):
        col, s = self.col, self.session
        p = je.ease_out_back(je.clamp01(self.p() * 1.4))
        self.c.create_rectangle(0, 0, max(self.c.winfo_width(), 200), max(self.c.winfo_height(), 120), fill="#000000", stipple="gray50", outline="")
        self.rect((200, 200, VW - 200, 640), col["panel"], outline=col["accent"], width=4, radius=30)
        self.text(VW / 2, 300, "Round complete!", int(80 * (0.5 + 0.5 * p)), col["tile_text"], shadow=True)
        if self.p() >= 1.0:
            if s.has_next_round():
                label, act = f"Start: {s.game['rounds'][s.round_i + 1]['name']}", "next_round"
            elif s.final_ready():
                label, act = "Go to the final round", "go_final"
            else:
                label, act = "Show the results", "results"
            lead = s.ranking()[0]
            self.text(VW / 2, 410, f"In the lead: {self.game['teams'][lead]['name']}  (${s.scores[lead]:,})", 34, col["panel_text"], width=1100)
            self.button((VW / 2 - 330, 480, VW / 2 + 330, 580), label, act, None, size=34)

    # ---- the clue screens
    def draw_clue_screen(self):
        col, s = self.col, self.session
        ph, p = self.phase, self.p()
        c, k = s.cur
        clue = s.clue(c, k)
        r = FULL
        if ph == "dd":
            self.rect(r, col["panel"], outline=col["accent"], width=4, radius=12)
            t = self.now() - self.t0
            z = je.ease_out_back(je.clamp01(t * self.speed() / 0.6))
            blink = int(t * 6) % 2 == 0
            self.text(VW / 2, 330, "DAILY", int(150 * z), col["dd"] if blink else col["tile_text"], shadow=True)
            self.text(VW / 2, 480, "DOUBLE!", int(150 * z), col["tile_text"] if blink else col["dd"], shadow=True)
            for i in range(14):
                a = t * 1.5 + i * (2 * math.pi / 14)
                rad = 330 + 40 * math.sin(t * 4 + i)
                self.text(VW / 2 + math.cos(a) * rad * 1.9, 400 + math.sin(a) * rad * 0.6, "★", 36, col["dd"] if i % 2 else col["tile_text"])
            return
        if ph == "wager":
            self.rect(r, col["panel"], outline=col["accent"], width=4, radius=12)
            team = self.game["teams"][s.picker]
            self.text(VW / 2, 120, "DAILY DOUBLE", 54, col["dd"], shadow=True)
            self.text(VW / 2, 200, f"{team['name']}: how much do you want to wager?", 40, col["panel_text"], width=1300)
            self.text(VW / 2, 340, f"${s.wager:,}", 140, col["tile_text"], shadow=True)
            self.text(VW / 2, 440, f"(from $5 up to ${s.wager_limit():,})", 24, je.mix_colour(col["panel_text"], col["panel"], 0.35))
            xs = [(-100, "-100"), (-10, "-10"), (10, "+10"), (100, "+100")]
            for i, (d, lab) in enumerate(xs):
                x0 = 330 + i * 230
                self.button((x0, 480, x0 + 200, 560), lab, "wager", d, size=34)
            self.button((470, 585, 780, 665), "Minimum", "wager_min", None, fill=col["tile"], fg=col["tile_text"], size=28)
            self.button((820, 585, 1130, 665), "All in", "wager_max", None, fill=col["tile"], fg=col["tile_text"], size=28)
            self.button((1170, 585, 1500, 665), "Lock it in ▸", "wager_ok", None, fill=col["good"], size=28)
            return
        flip_w = 1.0
        showing_answer = ph == "answer"
        if ph == "flip":
            flip_w = abs(math.cos(math.pi * p))
            showing_answer = p >= 0.5
        cx = (r[0] + r[2]) / 2
        hw = (r[2] - r[0]) / 2 * max(0.02, flip_w)
        card = (cx - hw, r[1], cx + hw, r[3])
        self.rect(card, col["accent"] if showing_answer and False else (col["panel"] if not showing_answer else je.mix_colour(col["panel"], col["accent"], 0.18)),
                  outline=col["accent"] if showing_answer else "#000000", width=4, radius=12)
        if ph == "flip" and flip_w < 0.35:
            return
        z = max(0.0, flip_w)
        pic = clue["image"]
        text_w = 1160 if not pic else 740
        text_x = VW / 2 - 40 if not pic else 440
        if ph == "clue":
            full = clue["question"]
            if self.settings.get("typewriter", True) and self.settings.get("animations", True):
                dur = self.type_dur(full)
                shown = je.text_at(full, (self.now() - self.clue_t0) / dur if dur > 0 else 1.0)
            else:
                shown = full
            self.text(text_x, 330, shown, 52 if len(full) < 120 else 40, col["panel_text"], width=text_w, shadow=True)
        elif ph == "flip" and not showing_answer:
            self.text(text_x, 330, clue["question"], int(52 * z) if len(clue["question"]) < 120 else int(40 * z), col["panel_text"], width=text_w)
        elif showing_answer:
            q_short = clue["question"] if len(clue["question"]) < 140 else clue["question"][:137] + "..."
            self.text(text_x, 130, q_short, 26, je.mix_colour(col["panel_text"], col["panel"], 0.4), width=text_w)
            self.text(text_x, 330, clue["answer"] or "(no answer written)", int(72 * z) if len(clue["answer"]) < 50 else int(52 * z), col["accent"], width=text_w, shadow=True)
        if pic and z > 0.5:
            self.picture(pic, (840, 90, 1420, 560))
        val = f"${clue['value']:,}" if not s.is_dd(c, k) else f"Daily double: ${s.wager:,}"
        self.text(cx - 40, 62, val, 30, col["tile_text"], shadow=True)
        # the buttons are in the island on the side; only what the lifelines did is written on the card
        if ph in ("clue", "flip", "answer"):
            self.draw_notes()
            self.draw_island()

    # ---- the island: a pill on the side of the card that grows into the panel with every button of the clue
    PILL = (1452, 250, 1526, 490)
    OPEN = (1112, 62, 1526, 690)

    def island_target(self):
        if self.phase not in ("clue", "answer"):
            return False
        if self.isl_pin is not None:
            return self.isl_pin
        if self.ll_pick is not None:
            return True
        m = self.mouse
        if m is None:
            return False
        r = self.OPEN if self.isl_p > 0.5 else self.PILL
        return r[0] - 12 <= m[0] <= r[2] + 12 and r[1] - 12 <= m[1] <= r[3] + 12

    def island_moving(self):
        if self.phase not in ("clue", "answer", "flip"):
            return False
        return abs(self.isl_p - (1.0 if self.island_target() else 0.0)) > 0.003

    def island_jump(self):
        """No animation (tests, and when animations are off)."""
        self.isl_p = 1.0 if self.island_target() else 0.0
        self.isl_t = self.now()

    def island_step(self):
        now = self.now()
        dt = max(0.0, min(0.1, now - (self.isl_t or now)))
        self.isl_t = now
        tgt = 1.0 if self.island_target() else 0.0
        if not self.settings.get("animations", True):
            self.isl_p = tgt
        else:
            self.isl_p += (tgt - self.isl_p) * (1.0 - math.exp(-dt * 12.0 * self.speed()))
            if abs(self.isl_p - tgt) < 0.003:
                self.isl_p = tgt
        return je.ease_in_out(je.clamp01(self.isl_p))

    def draw_island(self):
        col, s = self.col, self.session
        ph = self.phase
        e = self.island_step()
        a, b = self.PILL, self.OPEN
        r = tuple(je.lerp(a[i], b[i], e) for i in range(4))
        radius = je.lerp(34, 26, e)
        self.hits.append((r, "island", None))
        self.rect((r[0] + 5, r[1] + 7, r[2] + 5, r[3] + 7), je.mix_colour(col["bg"], "#000000", 0.55), radius=radius)
        glow = je.mix_colour(col["panel"], "#000000", 0.55)
        self.rect(r, glow, outline=col["accent"], width=3, radius=radius)
        if e < 0.2:
            self.draw_pill(r)
        elif e > 0.9 and ph in ("clue", "answer"):
            self.draw_island_body(r)

    def draw_pill(self, r):
        col, s = self.col, self.session
        ph = self.phase
        cx = (r[0] + r[2]) / 2
        y = r[1] + 20
        if ph == "clue" and self.timer_len() > 0:
            left = self.time_left() if self.clue_ready() else float(self.timer_len())
            frac = je.clamp01(left / max(1, self.timer_len()))
            colr = col["good"] if frac > 0.4 else (col["dd"] if frac > 0.15 else col["bad"])
            self.ring((cx, y + 36), 28, frac, colr, je.mix_colour(col["panel"], "#000000", 0.4))
            self.text(cx, y + 36, f"{int(math.ceil(left))}", 24, colr)
            y += 86
        else:
            self.text(cx, y + 18, "◂", 30, col["accent"])
            y += 56
        if ph == "clue":
            for i, ll in enumerate(s.lifelines):
                have = sum(s.left[t][i] for t in range(len(s.scores)))
                can = bool(s.teams_for(i))
                self.c_oval((cx - 12, y - 12, cx + 12, y + 12), ll["color"] if can else None, ll["color"] if have else je.mix_colour(ll["color"], col["panel"], 0.7))
                self.text(cx, y, str(i + 1), 15, self.contrast(ll["color"]) if can else je.mix_colour(ll["color"], col["panel"], 0.5))
                y += 34
            self.text(cx, r[3] - 22, "◂", 22, col["accent"])
        else:
            todo = [t for t in ([s.picker] if s.is_dd(*s.cur) else range(len(s.scores))) if t not in self.marks and t not in s.fx["passed"]]
            self.text(cx, y + 20, "✓ ✗", 28, col["good"])
            self.text(cx, y + 60, f"{len(todo)} to mark", 14, je.mix_colour(col["panel_text"], col["panel"], 0.3), width=64, fit=True)

    def ring(self, c, rad, frac, colour, back):
        x, y = c
        box = (self.X(x - rad), self.Y(y - rad), self.X(x + rad), self.Y(y + rad))
        self.c.create_oval(*box, outline=back, width=max(3, int(8 * self.scale)))
        if frac > 0.001:
            self.c.create_arc(*box, start=90, extent=-359.9 * frac, style="arc", outline=colour, width=max(3, int(8 * self.scale)))

    def draw_island_body(self, r):
        col, s = self.col, self.session
        x0, x1 = r[0] + 20, r[2] - 20
        w = x1 - x0
        ph = self.phase
        y = r[1] + 18
        if ph == "answer":
            self.text((x0 + x1) / 2, y + 14, "Who got it right?", 26, col["accent"], shadow=True)
            y += 46
            teams = [s.picker] if s.is_dd(*s.cur) else list(range(len(s.scores)))
            avail = r[3] - 20 - 64 - y
            rh = min(60, avail / max(1, len(teams)))
            for t in teams:
                team = self.game["teams"][t]
                nm = (x0, y, x0 + w * 0.46, y + rh - 6)
                self.rect(nm, team["color"], outline="#000000", width=1, radius=10)
                self.text((nm[0] + nm[2]) / 2, (nm[1] + nm[3]) / 2, team["name"], 20 if len(teams) <= 5 else 15, self.contrast(team["color"]), width=nm[2] - nm[0] - 8, fit=True)
                bx = nm[2] + 8
                if t in s.fx["passed"]:
                    self.text((bx + x1) / 2, (nm[1] + nm[3]) / 2, "passed", 20, je.mix_colour(col["panel_text"], col["panel"], 0.4))
                elif t in self.marks and self.marks[t] is not None:
                    ok = self.marks[t]
                    self.rect((bx, nm[1], x1, nm[3]), col["good"] if ok else col["bad"], radius=10)
                    sign = ("+" if ok else "-" if s.game["settings"]["wrong_subtracts"] and t not in s.fx["safe"] else "")
                    self.text((bx + x1) / 2, (nm[1] + nm[3]) / 2, ("✓ " if ok else "✗ ") + f"{sign}{s.stake_for(t):,}", 20, "#000000", width=x1 - bx - 6, fit=True)
                else:
                    half = (x1 - bx - 8) / 2
                    self.button((bx, nm[1], bx + half, nm[3]), "✓", "mark", (t, True), fill=col["good"], size=30)
                    self.button((bx + half + 8, nm[1], x1, nm[3]), "✗", "mark", (t, False), fill=col["bad"], size=30)
                y += rh
            self.button((x0, r[3] - 20 - 54, x1, r[3] - 20), "Back to the board ▸", "done", None, fill=col["tile"], fg=col["tile_text"], size=24)
            return
        # the clue: timer, show the answer, lifelines, wrong buttons, skip
        lls = s.lifelines
        teams = [s.picker] if s.is_dd(*s.cur) else list(range(len(s.scores)))
        need = 40 + 64 + (30 + 46 * len(lls) if lls else 0) + 30 + 42 * len(teams) + 54 + 30
        k = min(1.0, (r[3] - r[1] - 20) / need)
        if self.timer_len() > 0:
            left = self.time_left() if self.clue_ready() else float(self.timer_len())
            frac = je.clamp01(left / max(1, self.timer_len()))
            colr = col["good"] if frac > 0.4 else (col["dd"] if frac > 0.15 else col["bad"])
            bar = (x0, y + 6, x1 - 56, y + 24)
            self.rect(bar, je.mix_colour(col["panel"], "#000000", 0.4), radius=9)
            if frac > 0:
                self.rect((bar[0], bar[1], bar[0] + (bar[2] - bar[0]) * frac, bar[3]), colr, radius=9)
            self.text(x1, y + 15, f"{int(math.ceil(left))}", 28, colr, anchor="e")
        y += 40 * k
        self.button((x0, y, x1, y + 58 * k), "Show the answer", "reveal", None, size=24)
        y += 68 * k
        if lls:
            if self.ll_pick is not None and 0 <= self.ll_pick < len(lls):
                i = self.ll_pick
                ll = lls[i]
                ts = s.teams_for(i)
                self.text((x0 + x1) / 2, y + 12, f"Who uses {ll['name']}?", 22, ll["color"], width=w, fit=True)
                y += 30 * k
                rh = 46 * k
                for t in ts:
                    team = self.game["teams"][t]
                    self.button((x0, y, x1 - 90, y + rh - 6), f"{team['name']}  ({s.left[t][i]})", "lifeline_team", (i, t), fill=team["color"], size=20)
                    y += rh
                self.button((x1 - 84, y - rh * len(ts), x1, y - 6), "✕", "lifeline_cancel", None, fill=col["tile"], fg=col["tile_text"], size=22) if ts else None
                y += 6
            else:
                self.text(x0, y + 10, "LIFELINES", 14, je.mix_colour(col["panel_text"], col["panel"], 0.4), anchor="w")
                y += 24 * k
                for i, ll in enumerate(lls):
                    left = sum(s.left[t][i] for t in range(len(s.scores)) if s.can_use(t, i)) if s.teams_for(i) else sum(s.left[t][i] for t in range(len(s.scores)))
                    self.button((x0, y, x1, y + 42 * k), f"{i + 1}  {ll['name']}  ({left})", "lifeline", i, fill=ll["color"], size=19, enabled=bool(s.teams_for(i)))
                    y += 46 * k
        self.text(x0, y + 12, "WRONG ANSWER", 14, je.mix_colour(col["panel_text"], col["panel"], 0.4), anchor="w")
        y += 26 * k
        n = len(s.scores)
        for t in teams:
            team = self.game["teams"][t]
            rr = (x0, y, x1, y + 38 * k)
            lose = f"-${s.stake_for(t):,}" if s.game["settings"]["wrong_subtracts"] and t not in s.fx["safe"] else ("safe" if t in s.fx["safe"] else "wrong")
            if t in s.fx["passed"]:
                self.rect(rr, je.mix_colour(col["panel"], "#000000", 0.35), outline=team["color"], width=2, radius=10)
                self.text((rr[0] + rr[2]) / 2, (rr[1] + rr[3]) / 2, f"{team['name']}  passed", 18, je.mix_colour(col["panel_text"], col["panel"], 0.4), width=w - 10, fit=True)
            elif t in self.marks:
                self.rect(rr, col["bad"], outline="#000000", width=1, radius=10)
                self.text((rr[0] + rr[2]) / 2, (rr[1] + rr[3]) / 2, f"✗ {team['name']}  {lose}", 18, "#000000", width=w - 10, fit=True)
            else:
                self.button(rr, f"{team['name']}   {lose}", "mark", (t, False), fill=team["color"], size=18 if n <= 5 else 15)
            y += 42 * k
        self.button((x0, r[3] - 20 - 44 * k, x1, r[3] - 20), "Skip", "done", None, fill=col["tile"], fg=col["tile_text"], size=22)

    def draw_notes(self):
        """What the lifelines did to this clue (one quiet line at the bottom of the card), or why one could not be used."""
        col, s = self.col, self.session
        if not s.lifelines:
            return
        notes = [e["text"] if e["effect"] == "hint" else f"{self.game['teams'][e['team']]['name']}: {e['name']}" + (f"  ({e['text']})" if e["effect"] in ("time", "double") else "") for e in s.fx["log"]]
        if self.ll_note and self.ll_note[1] == col["bad"] and self.now() - self.ll_note[2] < 3.0:
            self.text(600, 655, self.ll_note[0], 22, col["bad"], width=960, fit=True)
        elif notes:
            self.text(600, 655, "   ·   ".join(notes), 22, col["accent"], width=960, fit=True)

    # ---- scores
    def draw_scores(self, alpha=1.0):
        col, s = self.col, self.session
        n = len(s.scores)
        t = self.now()
        for i in range(n):
            r = self.score_rect(i)
            if alpha < 1.0:
                dy = (1.0 - je.ease_out_cubic(alpha)) * 200
                r = (r[0], r[1] + dy, r[2], r[3] + dy)
            team = self.game["teams"][i]
            picker = i == s.picker and self.phase in ("board", "open", "close", "intro", "roundend")
            glow = 0.5 + 0.5 * math.sin(t * 5) if picker else 0
            self.rect(r, col["score"], outline=je.mix_colour(team["color"], "#ffffff", glow * 0.6) if picker else "#000000", width=5 if picker else 2, radius=14)
            self.rect((r[0], r[1], r[2], r[1] + 34), team["color"], radius=14)
            self.text((r[0] + r[2]) / 2, r[1] + 17, team["name"] + ("  ◀ picks" if picker else ""), 20 if n <= 5 else 15, self.contrast(team["color"]), width=r[2] - r[0] - 10, fit=True)
            sc = int(round(self.disp[i] if i < len(self.disp) else s.scores[i]))
            self.text((r[0] + r[2]) / 2, r[1] + 88, f"{'-' if sc < 0 else ''}${abs(sc):,}", 52 if n <= 4 else 40, col["bad"] if sc < 0 else col["tile_text"], shadow=True, width=r[2] - r[0] - 16, fit=True)
            lls = s.lifelines
            for j, ll in enumerate(lls):                          # one dot per lifeline: lit while the team still has one
                have = s.left[i][j] if i < len(s.left) else 0
                cx = r[0] + 22 + j * 34
                cy = r[3] - 20
                self.c_oval((cx - 11, cy - 11, cx + 11, cy + 11), ll["color"] if have > 0 else None, ll["color"])
                if have > 1:
                    self.text(cx, cy, str(have), 14, self.contrast(ll["color"]))
            if self.phase in ("board", "roundend"):
                self.hits.append((r, "score", i))

    def draw_pops(self):
        t = self.now()
        for team, txt, colr, t0 in self.pops:
            if team >= len(self.session.scores):
                continue
            r = self.score_rect(team)
            age = (t - t0) / 1.4
            self.text((r[0] + r[2]) / 2, r[1] - 20 - 90 * je.ease_out_cubic(age), txt, 46, colr, shadow=True)

    # ---- the final round
    def draw_final(self):
        col, s, g = self.col, self.session, self.game
        f = g["final"]
        ph, p = self.phase, self.p()
        self.rect(BOARD[:2] + (BOARD[2], 705), col["panel"], outline=col["accent"], width=4, radius=14)
        n = len(s.scores)
        if ph == "final_intro":
            z = je.ease_out_back(je.clamp01(p * 2.0))
            self.text(VW / 2, 250, "FINAL ROUND", int(90 * z), col["tile_text"], shadow=True)
            if p > 0.35:
                z2 = je.ease_out_back(je.clamp01((p - 0.35) * 2.0))
                self.text(VW / 2, 450, f["category"].upper() or "THE FINAL CLUE", int(100 * z2), col["accent"], shadow=True, width=1400)
            return
        self.text(VW / 2, 80, f["category"].upper() or "FINAL ROUND", 40, col["accent"], shadow=True, width=1300)
        if ph == "final_wager":
            self.text(VW / 2, 150, "Everyone secretly wagers part of their score.", 26, col["panel_text"])
            rowh = min(70, 480 / max(1, n))
            for i in range(n):
                y = 195 + i * rowh
                team = g["teams"][i]
                self.rect((140, y, 1460, y + rowh - 8), je.mix_colour(col["panel"], "#000000", 0.25), radius=10)
                self.rect((140, y, 170, y + rowh - 8), team["color"], radius=10)
                self.text(190, y + (rowh - 8) / 2, team["name"], 24, col["panel_text"], anchor="w", width=360)
                self.text(560, y + (rowh - 8) / 2, f"score ${s.scores[i]:,}", 22, je.mix_colour(col["panel_text"], col["panel"], 0.3), anchor="w")
                can = s.scores[i] > 0
                self.text(860, y + (rowh - 8) / 2, f"wager ${s.final_wagers[i]:,}" if can else "can't wager", 28, col["tile_text"] if can else col["bad"], anchor="w")
                if can:
                    hgt = rowh - 20
                    for j, (d, lab) in enumerate(((-100, "-100"), (100, "+100"))):
                        self.button((1130 + j * 100, y + 2, 1220 + j * 100, y + 2 + hgt), lab, "fwager", (i, d), size=16)
                    self.button((1340, y + 2, 1450, y + 2 + hgt), "All in", "fwager_max", i, size=16)
            self.button((520, 625, 1080, 695), "Show the clue  (Space)", "final_clue", None, size=28)
            return
        if ph == "final_clue":
            full = f["clue"]
            dur = self.type_dur(full)
            shown = je.text_at(full, (self.now() - self.clue_t0) / dur if dur > 0 else 1.0)
            pic = f["image"]
            self.text(460 if pic else VW / 2, 330, shown, 50 if len(full) < 120 else 38, col["panel_text"], width=760 if pic else 1300, shadow=True)
            if pic:
                self.picture(pic, (860, 130, 1500, 560))
            if self.timer_len() > 0:
                left = self.time_left() if self.clue_ready() else float(self.timer_len())
                frac = left / max(1, self.timer_len())
                bar = (180, 575, 1420, 600)
                self.rect(bar, je.mix_colour(col["panel"], "#000000", 0.4), radius=10)
                colr = col["good"] if frac > 0.4 else (col["dd"] if frac > 0.15 else col["bad"])
                if frac > 0:
                    self.rect((bar[0], bar[1], bar[0] + (bar[2] - bar[0]) * frac, bar[3]), colr, radius=10)
                self.text(1480, 605, f"{int(math.ceil(left))}", 30, colr, anchor="e")
            self.button((520, 625, 1080, 695), "Show the answer  (Space)", "final_reveal", None, size=28)
            return
        if ph == "final_flip":
            flip_w = abs(math.cos(math.pi * p))
            if p < 0.5:
                self.text(VW / 2, 330 - 180 * p * 2, f["clue"], int(48 * flip_w), col["panel_text"], width=1300)
            else:
                self.text(VW / 2, 150 + 0 * flip_w, f["answer"] or "(no answer written)", int(60 * flip_w), col["accent"], width=1400, shadow=True)
            return
        if ph == "final_reveal":
            self.text(VW / 2, 150, f["answer"] or "(no answer written)", 60, col["accent"], width=1400, shadow=True)
            rowh = min(66, 400 / max(1, n))
            for i in range(n):
                y = 220 + i * rowh
                team = g["teams"][i]
                w = s.final_wagers[i]
                self.rect((140, y, 1460, y + rowh - 8), je.mix_colour(col["panel"], "#000000", 0.25), radius=10)
                self.rect((140, y, 170, y + rowh - 8), team["color"], radius=10)
                self.text(190, y + (rowh - 8) / 2, team["name"], 24, col["panel_text"], anchor="w", width=360)
                self.text(620, y + (rowh - 8) / 2, f"wagered ${w:,}", 24, col["tile_text"], anchor="w")
                hgt = rowh - 20
                if w == 0:
                    self.text(1100, y + (rowh - 8) / 2, "nothing at stake", 20, je.mix_colour(col["panel_text"], col["panel"], 0.4), anchor="w")
                elif i in self.final_marks:
                    ok = self.final_marks[i]
                    self.text(1100, y + (rowh - 8) / 2, ("✓ right" if ok else "✗ wrong"), 28, col["good"] if ok else col["bad"], anchor="w")
                else:
                    self.button((1130, y + 2, 1260, y + 2 + hgt), "✓", "fmark", (i, True), fill=col["good"], size=24)
                    self.button((1280, y + 2, 1410, y + 2 + hgt), "✗", "fmark", (i, False), fill=col["bad"], size=24)
            pending = [i for i in range(n) if s.final_wagers[i] > 0 and i not in self.final_marks]
            self.button((520, 625, 1080, 695), "Show the results  (Space)" if not pending else "Mark every team first", "results", None, size=28, enabled=not pending)

    # ---- the end
    def draw_end(self):
        col, s, g = self.col, self.session, self.game
        p = self.p()
        self.text(VW / 2, 70, "Final scores", 56, col["tile_text"], shadow=True)
        order = s.ranking()
        n = len(order)
        top = max(1, max(s.scores[i] for i in order), 1)
        slot = 1400 / n
        base_y = 760
        for rank, i in enumerate(order):
            team = g["teams"][i]
            x0 = 100 + rank * slot
            q = je.ease_out_back(je.clamp01((p * 1.6 - rank * 0.15)))
            frac = max(0.04, max(s.scores[i], 0) / top)
            hgt = 520 * frac * q
            self.rect((x0 + 10, base_y - hgt, x0 + slot - 10, base_y), team["color"], outline="#000000", width=2, radius=12)
            self.text(x0 + slot / 2, base_y - hgt - 40, f"{'-' if s.scores[i] < 0 else ''}${abs(s.scores[i]):,}", 40 if n <= 5 else 30, col["bad"] if s.scores[i] < 0 else col["tile_text"], shadow=True)
            self.text(x0 + slot / 2, base_y + 40, team["name"], 28 if n <= 5 else 20, col["panel_text"], width=slot - 20)
            if rank == 0 and s.scores[i] == max(s.scores) and q > 0.8:
                self.text(x0 + slot / 2, base_y - hgt - 110, "🏆", 64, col["accent"])
        if p >= 1.0:
            win = s.winners()
            self.text(VW / 2, 150, ("Winner: " + g["teams"][win[0]]["name"]) if len(win) == 1 else "It's a tie: " + " and ".join(g["teams"][i]["name"] for i in win), 40, col["accent"], shadow=True, width=1400)
            self.button((380, 810, 780, 880), "Play again", "again", None, size=28)
            self.button((820, 810, 1220, 880), "Back to my games", "games", None, fill=col["tile"], fg=col["tile_text"], size=26)

    # ---- the menu panel
    def draw_menu(self):
        col, s = self.col, self.session
        raw = je.clamp01((self.now() - self.menu_t0) * self.speed() / 0.45) if self.settings.get("animations", True) else 1.0
        q = je.ease_out_cubic(raw if self.menu_open else 1.0 - raw)
        if q <= 0.001:
            return
        self.c.create_rectangle(0, 0, self.c.winfo_width(), self.c.winfo_height(), fill="#000000", stipple="gray25" if q < 1 else "gray50", outline="")
        x0 = VW - MENU_W * q
        self.rect((x0, 0, VW + 20, VH), col["panel"], outline=col["accent"], width=4)
        self.hits.append(((0, 0, x0, VH), "menu_close", None))
        self.text(x0 + MENU_W / 2, 80, "Menu", 50, col["tile_text"], shadow=True)
        items = [("resume", "Resume", True), ("restart", "Restart the game", True)]
        if s.cur is None and s.has_next_round() and self.phase in ("board", "roundend"):
            items.append(("next_round", "Skip to the next round", True))
        if s.cur is None and s.final_ready() and not s.has_next_round() and self.phase in ("board", "roundend"):
            items.append(("final", "Go to the final round", True))
        items += [("sound", "Sound: " + ("on" if self.settings.get("sound", True) else "off"), True),
                  ("anim", "Animations: " + ("on" if self.settings.get("animations", True) else "off"), True),
                  ("hostwin", "Host window (shows the answer)", True), ("edit", "Edit this game", True), ("games", "Back to my games", True)]
        for i, (key, label, ok) in enumerate(items):
            y = 150 + i * 88
            self.button((x0 + 40, y, x0 + MENU_W - 40, y + 72), label, "menu_item", key, fill=col["tile"], fg=col["tile_text"], size=26, enabled=ok)

    def a_menu_close(self, _):
        if self.menu_open:
            self.toggle_menu()
