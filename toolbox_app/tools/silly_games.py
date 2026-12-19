"""Three more little games for the Silly window: Minesweeper (any size, any number of mines), Pong and a typing test. The rules
live in toolbox_app/games_engine.py; this file is what you see and press."""
import math
import time
import tkinter as tk
from tkinter import ttk

from toolbox_app import arcade_audio, dpi
from toolbox_app import aim_engine as ae
from toolbox_app import games_engine as ge
from toolbox_app.silly_base import App

PONG_W, PONG_H = int(ge.Pong.W), int(ge.Pong.H)
HELD_RELEASE_MS = 40                                  # X11 reports a key that repeats as release + press: wait before believing it



def tell(app, game, key, value=1, add=False):
    """Tell the Mini arcade's achievements what happened (nothing happens when the game is not inside the arcade)."""
    try:
        app.tool.note(game, key, value, add)
    except Exception:                                    # noqa: BLE001 - never let this stop a game
        pass


class Held:
    """The keys that are down right now (a key that is still repeating counts as down)."""

    def __init__(self, app):
        self.app = app
        self.keys = {}

    def press(self, key):
        job = self.keys.get(key)
        if job is not None:
            self.app.tool.after_cancel(job)
        self.keys[key] = None

    def release(self, key):
        if key in self.keys and self.keys[key] is None:
            self.keys[key] = self.app.tool.after(HELD_RELEASE_MS, lambda: self.keys.pop(key, None))

    def clear(self):
        for job in self.keys.values():
            if job is not None:
                try:
                    self.app.tool.after_cancel(job)
                except tk.TclError:
                    pass
        self.keys.clear()

    def axis(self, up_keys, down_keys):
        up = any(k in self.keys for k in up_keys)
        down = any(k in self.keys for k in down_keys)
        return (1 if down else 0) - (1 if up else 0)


# ============================================================================================ Minesweeper
NUMBER_COLORS = {1: "#4c8dff", 2: "#3fb950", 3: "#f85149", 4: "#a371f7", 5: "#d29922", 6: "#39c5cf", 7: "#e6edf3", 8: "#8b949e"}
CUSTOM = "Custom"


class MinesApp(App):
    CHEAT = ("Show mines", "A small red dot marks every mine.")

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        saved = tool.cfg.get("mines")
        saved = saved if isinstance(saved, dict) else {}
        self.best = saved.get("best") if isinstance(saved.get("best"), dict) else {}
        preset = saved.get("preset")
        self.preset = tk.StringVar(value=preset if preset in ge.PRESETS or preset == CUSTOM else "Beginner")
        w, h, n = ge.PRESETS.get(self.preset.get(), (saved.get("w", 9), saved.get("h", 9), saved.get("n", 10)))
        if self.preset.get() == CUSTOM:
            try:
                w, h, n = ge.clamp_config(saved.get("w", 9), saved.get("h", 9), saved.get("n", 10))
            except (TypeError, ValueError):
                w, h, n = ge.PRESETS["Beginner"]
        self.vars = {"w": tk.IntVar(value=w), "h": tk.IntVar(value=h), "n": tk.IntVar(value=n)}
        top = tk.Frame(self.frame)
        top.pack(fill="x", pady=(8, 2))
        tk.Label(top, text="Size").pack(side="left")
        self.preset_box = ttk.Combobox(top, textvariable=self.preset, values=list(ge.PRESETS) + [CUSTOM], state="readonly", width=12)
        self.preset_box.pack(side="left", padx=(4, 10))
        self.preset_box.bind("<<ComboboxSelected>>", lambda e: self.preset_changed())
        self.spins = {}
        for key, label, lo, hi in (("w", "Width", ge.MIN_W, ge.MAX_W), ("h", "Height", ge.MIN_H, ge.MAX_H), ("n", "Mines", 1, ge.MAX_W * ge.MAX_H)):
            tk.Label(top, text=label).pack(side="left")
            sp = tk.Spinbox(top, from_=lo, to=hi, width=5, textvariable=self.vars[key], command=self.custom_edit)
            sp.pack(side="left", padx=(4, 8))
            sp.bind("<KeyRelease>", lambda e: self.custom_edit())
            self.spins[key] = sp
        tk.Button(top, text="New game", command=self.new_game).pack(side="left", padx=4)
        tk.Button(top, text="Save & quit", command=self.save_and_quit).pack(side="left", padx=4)
        self.bar = top                                       # (the cheat button of the arcade goes here)
        info = tk.Frame(self.frame)
        info.pack(fill="x", pady=2)
        self.left_label = tk.Label(info, text="", font=("Segoe UI", 11, "bold"))
        self.left_label.pack(side="left", padx=6)
        self.time_label = tk.Label(info, text="", font=("Segoe UI", 11, "bold"))
        self.time_label.pack(side="left", padx=12)
        self.best_label = tk.Label(info, text="")
        self.best_label.pack(side="right", padx=6)
        self.canvas = tk.Canvas(self.frame, width=dpi.px(440), height=dpi.px(380), bg="#14171c", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, pady=4)
        self.status = tk.Label(self.frame, text="", font=("Segoe UI", 11))
        self.status.pack()
        tk.Label(self.frame, text="Click: open   Right-click: flag   Middle-click or double-click a number: open around it\n"
                 "Save & quit keeps a game that is going (the timer waits until you carry on)", fg="#888888").pack(pady=(0, 4))
        c = self.canvas
        c.bind("<Button-1>", lambda e: self.click(e, "open"))
        c.bind("<Double-Button-1>", lambda e: self.click(e, "chord"))
        c.bind("<Button-3>", lambda e: self.click(e, "flag"))
        c.bind("<Button-2>", lambda e: self.click(e, "chord"))
        c.bind("<Configure>", lambda e: self.later(60, self.draw_all))
        self.board = None
        self.started = None
        self.elapsed = 0
        self.tick_job = None
        self.cell = 24
        self.org = (0, 0)
        self.resume_base = None                       # seconds already played in a game that was picked up again (the clock waits for the next move)
        self.saved_at = 0.0
        if not self.resume_saved(saved.get("save")):
            self.new_game()

    # ---- saving: a game that is going is kept when the person leaves, with the time it took so far, and picked up again next time
    def played(self):
        """Seconds played in this game so far (the clock does not run while the game is away or waiting)."""
        if self.started is not None:
            return max(0.0, time.time() - self.started)
        return float(self.resume_base or 0.0)

    def in_progress(self):
        b = self.board
        return b is not None and b.placed and not b.over

    def save_game(self):
        """Keep the game that is going (or forget the saved one when there is none)."""
        saved = self.tool.cfg.get("mines")
        saved = dict(saved) if isinstance(saved, dict) else {}
        saved.update({"preset": self.preset.get(), "w": self.board.w, "h": self.board.h, "n": self.board.mines, "best": self.best})
        if self.in_progress():
            saved["save"] = {"board": self.board.state_data(), "elapsed": round(self.played(), 1)}
        else:
            saved.pop("save", None)
        self.tool.cfg["mines"] = saved
        self.saved_at = time.time()
        write = getattr(self.tool, "save", None)
        if write:
            write()

    def resume_saved(self, data):
        """Pick up a kept game. Returns False (and changes nothing) when there is none or it does not fit."""
        if not isinstance(data, dict):
            return False
        board = ge.Board.from_state(data.get("board") or {})
        if board is None:
            return False
        try:
            elapsed = max(0.0, min(float(data.get("elapsed", 0)), 99 * 3600.0))
        except (TypeError, ValueError):
            elapsed = 0.0
        self.board = board
        for key, val in (("w", board.w), ("h", board.h), ("n", board.mines)):
            self.vars[key].set(val)
        if ge.PRESETS.get(self.preset.get()) != (board.w, board.h, board.mines):
            self.preset.set(next((k for k, v in ge.PRESETS.items() if v == (board.w, board.h, board.mines)), CUSTOM))
        self.started = None
        self.resume_base = elapsed
        self.elapsed = int(elapsed)
        self.status.config(text="Your game is back. The timer waits until your next move.")
        self.show_counts()
        self.draw_all()
        return True

    def save_and_quit(self):
        """Keep the game (the timer stops here) and go back to the list of games."""
        if self.board is not None:
            self.save_game()
        leave = getattr(self.tool, "show_menu", None)
        if leave:
            leave()

    def leaving(self):
        if self.board is not None:
            self.save_game()

    def close(self):
        try:
            self.leaving()
        except Exception:                                    # noqa: BLE001
            pass
        super().close()

    # ---- the setup
    def preset_changed(self):
        if self.preset.get() in ge.PRESETS:
            w, h, n = ge.PRESETS[self.preset.get()]
            self.vars["w"].set(w)
            self.vars["h"].set(h)
            self.vars["n"].set(n)
        self.new_game()

    def custom_edit(self):
        if self.preset.get() != CUSTOM:
            self.preset.set(CUSTOM)

    def read_size(self):
        try:
            w, h, n = (int(self.vars[k].get()) for k in ("w", "h", "n"))
        except (tk.TclError, ValueError):
            w, h, n = ge.PRESETS["Beginner"]
        w, h, n = ge.clamp_config(w, h, n)
        for key, val in (("w", w), ("h", h), ("n", n)):
            self.vars[key].set(val)
        return w, h, n

    def new_game(self):
        w, h, n = self.read_size()
        if self.preset.get() in ge.PRESETS and ge.PRESETS[self.preset.get()] != (w, h, n):
            self.preset.set(CUSTOM)
        self.board = ge.Board(w, h, n)
        self.started = None
        self.resume_base = None
        self.elapsed = 0
        self.status.config(text="")
        self.tool.cfg["mines"] = {"preset": self.preset.get(), "w": w, "h": h, "n": n, "best": self.best}
        self.show_counts()
        self.draw_all()

    def show_counts(self):
        b = self.board
        self.left_label.config(text="Mines left: %d" % b.left)
        self.time_label.config(text="Time: %d" % self.elapsed)
        best = self.best.get(self.preset.get())
        self.best_label.config(text=("Best: %d s" % best) if isinstance(best, int) else "")

    # ---- playing
    def cell_at(self, e):
        x, y = int((e.x - self.org[0]) // self.cell), int((e.y - self.org[1]) // self.cell)
        return (x, y) if self.board.inside(x, y) and e.x >= self.org[0] and e.y >= self.org[1] else None

    def click(self, e, what):
        pos = self.cell_at(e)
        if pos is None or self.board.over:
            return
        b = self.board
        was_placed = b.placed
        if what == "open":
            changed = b.reveal(*pos)
        elif what == "chord":
            changed = b.chord(*pos)
        else:
            changed = [pos] if b.toggle_flag(*pos) else []
        if self.started is None and b.placed and (not was_placed or self.resume_base is not None):
            self.started = time.time() - float(self.resume_base or 0.0)     # a picked-up game carries on from the time it had
            self.resume_base = None
            self.status.config(text="")
            self.tick_job = self.later(250, self.tick)
        self.after_move(changed)
        if self.in_progress() and time.time() - self.saved_at > 4:           # now and then, in case the program is closed in a hurry
            self.save_game()

    def after_move(self, changed):
        b = self.board
        for x, y in changed:
            self.draw_cell(x, y)
        if b.over:
            self.finish()
        self.show_counts()

    def tick(self):
        self.tick_job = None
        if self.started is None or self.board.over or not self.ok():
            return
        self.elapsed = int(time.time() - self.started)
        self.time_label.config(text="Time: %d" % self.elapsed)
        self.tick_job = self.later(250, self.tick)

    def finish(self):
        b = self.board
        if self.started is not None:
            self.elapsed = max(1, int(round(time.time() - self.started)))
        if b.won:
            name = self.preset.get()
            tell(self, "mines", "wins", 1, True)
            if name == "Beginner" and self.elapsed <= 30:
                tell(self, "mines", "fast_beginner")
            if name == "Intermediate":
                tell(self, "mines", "win_intermediate")
            if name == "Expert":
                tell(self, "mines", "win_expert")
            note = "You cleared the field in %d s." % self.elapsed
            if name in ge.PRESETS and (not isinstance(self.best.get(name), int) or self.elapsed < self.best[name]):
                self.best[name] = self.elapsed
                note += " New best!"
            self.status.config(text=note)
        else:
            self.status.config(text="Boom. Press New game to try again.")
        self.save_game()                                      # (a finished game is not kept: this also forgets the saved one)

    # ---- drawing
    def cheat_changed(self):
        self.draw_all()

    def draw_all(self):
        if not self.ok() or self.board is None:
            return
        c = self.canvas
        w, h = max(c.winfo_width(), 100), max(c.winfo_height(), 100)
        b = self.board
        self.cell = max(12, min((w - 8) // b.w, (h - 8) // b.h))
        self.org = ((w - self.cell * b.w) // 2, (h - self.cell * b.h) // 2)
        c.delete("all")
        for y in range(b.h):
            for x in range(b.w):
                self.draw_cell(x, y)

    def draw_cell(self, x, y):
        b, c, s = self.board, self.canvas, self.cell
        i = b.idx(x, y)
        tag = "c%d" % i
        c.delete(tag)
        x0, y0 = self.org[0] + x * s, self.org[1] + y * s
        state = b.state[i]
        font = ("Segoe UI", max(8, int(s * 0.5)), "bold")
        if state == ge.OPEN:
            boom = b.boom == (x, y)
            c.create_rectangle(x0, y0, x0 + s, y0 + s, fill="#a02020" if boom else "#2a2f38", outline="#1b1f26", tags=tag)
            if b.mine[i]:
                c.create_text(x0 + s / 2, y0 + s / 2, text="✹", fill="#ffd0d0" if boom else "#e6edf3", font=font, tags=tag)
            elif b.count[i]:
                c.create_text(x0 + s / 2, y0 + s / 2, text=str(b.count[i]), fill=NUMBER_COLORS.get(b.count[i], "#fff"), font=font, tags=tag)
        else:
            c.create_rectangle(x0, y0, x0 + s, y0 + s, fill="#5b6575", outline="#14171c", tags=tag)
            c.create_line(x0 + 1, y0 + 1, x0 + s - 1, y0 + 1, fill="#8794a8", tags=tag)
            c.create_line(x0 + 1, y0 + 1, x0 + 1, y0 + s - 1, fill="#8794a8", tags=tag)
            if state == ge.FLAG:
                wrong = b.lost and not b.mine[i]
                c.create_text(x0 + s / 2, y0 + s / 2, text="✗" if wrong else "⚑", fill="#ff6b6b" if not wrong else "#ffd0d0", font=font, tags=tag)
            elif self.cheating and b.placed and b.mine[i]:
                r = max(2, s * 0.14)
                c.create_oval(x0 + s / 2 - r, y0 + s / 2 - r, x0 + s / 2 + r, y0 + s / 2 + r, fill="#ff5050", outline="", tags=tag)


# ============================================================================================ Pong
class PongApp(App):
    FRAME = 16
    CHEAT = ("Big paddle", "Your paddle is almost twice as long.")

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        saved = tool.cfg.get("pong")
        saved = saved if isinstance(saved, dict) else {}
        mode = saved.get("mode")
        self.mode = tk.StringVar(value=mode if mode in ("Vs computer", "Two players") else "Vs computer")
        level = saved.get("level")
        self.level = tk.StringVar(value=level if level in ge.LEVELS else "Medium")
        top = tk.Frame(self.frame)
        top.pack(fill="x", pady=(8, 2))
        tk.Label(top, text="Mode").pack(side="left")
        self.mode_box = ttk.Combobox(top, textvariable=self.mode, values=("Vs computer", "Two players"), state="readonly", width=12)
        self.mode_box.pack(side="left", padx=(4, 10))
        tk.Label(top, text="Level").pack(side="left")
        self.level_box = ttk.Combobox(top, textvariable=self.level, values=list(ge.LEVELS), state="readonly", width=8)
        self.level_box.pack(side="left", padx=(4, 10))
        for box in (self.mode_box, self.level_box):
            box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        self.go_btn = tk.Button(top, text="Start", width=8, command=self.toggle)
        self.go_btn.pack(side="left", padx=4)
        tk.Button(top, text="New match", command=self.new_match).pack(side="left", padx=4)
        self.bar = top                                       # (the cheat button of the arcade goes here)
        self.sound_on = tk.BooleanVar(value=bool(tool.cfg.get("arcade_sound", True)))
        arcade_audio.set_enabled(self.sound_on.get())
        tk.Checkbutton(top, text="Sound", variable=self.sound_on, command=self.sound_changed).pack(side="right", padx=8)
        self.canvas = tk.Canvas(self.frame, width=dpi.px(PONG_W), height=dpi.px(PONG_H), bg="#000000", highlightthickness=0, takefocus=1)
        self.canvas.pack(fill="both", expand=True, pady=6)
        self.hint = tk.Label(self.frame, text="", fg="#888888")
        self.hint.pack(pady=(0, 4))
        c = self.canvas
        c.bind("<KeyPress>", self.key_down)
        c.bind("<KeyRelease>", self.key_up)
        c.bind("<Button-1>", lambda e: (c.focus_set(), None)[1])
        c.bind("<Motion>", self.mouse)
        c.bind("<FocusOut>", lambda e: self.held.clear())
        c.bind("<Configure>", lambda e: self.draw())
        self.held = Held(self)
        self.game = None
        self.running_game = False
        self.last = time.perf_counter()
        self.loop_job = None
        self.new_match()
        c.focus_set()

    def sound_changed(self):
        on = bool(self.sound_on.get())
        arcade_audio.set_enabled(on)
        self.tool.cfg["arcade_sound"] = on
        self.tool.save()
        self.canvas.focus_set()

    def play_sounds(self):
        """A little ting when the ball hits a paddle or the wall, a coin sound when somebody scores."""
        events, self.game.events = self.game.events, []
        for ev in events[-3:]:
            arcade_audio.play({"paddle": "paddle", "wall": "tick", "point": "coin"}.get(ev, "tick"))

    # ---- setup
    def options_changed(self):
        self.tool.cfg["pong"] = {"mode": self.mode.get(), "level": self.level.get()}
        self.level_box.config(state="readonly" if self.vs_computer() else "disabled")
        self.new_match()

    def vs_computer(self):
        return self.mode.get() == "Vs computer"

    def cheat_changed(self):
        self.game.big_paddle = bool(self.cheating)
        self.draw()

    def new_match(self):
        self.game = ge.Pong(ai=self.level.get() if self.vs_computer() else None)
        self.game.big_paddle = bool(getattr(self, "cheating", False))
        self.running_game = False
        self.level_box.config(state="readonly" if self.vs_computer() else "disabled")
        self.go_btn.config(text="Start")
        self.hint.config(text=("W / S or the mouse: your paddle." if self.vs_computer() else "Left: W / S.   Right: Up / Down.")
                         + "   Space: start / pause.   First to %d wins." % self.game.win_score)
        self.draw()
        self.canvas.focus_set()

    def toggle(self):
        if self.game.winner is not None:
            return self.new_match_and_go()
        self.running_game = not self.running_game
        self.go_btn.config(text="Pause" if self.running_game else "Resume")
        if self.running_game:
            self.last = time.perf_counter()
            if self.loop_job is None:
                self.loop_job = self.later(self.FRAME, self.loop)
        self.draw()
        self.canvas.focus_set()

    def new_match_and_go(self):
        self.new_match()
        self.toggle()

    # ---- keys and mouse
    def key_down(self, e):
        k = (e.keysym or "").lower()
        if k in ("space", "p", "return"):
            self.toggle()
        elif k in ("w", "s", "up", "down"):
            self.held.press(k)
        return "break"

    def key_up(self, e):
        self.held.release((e.keysym or "").lower())

    def mouse(self, e):
        if not self.vs_computer() or not self.running_game or self.game is None:
            return
        k = self.scale()
        g = self.game
        g.left = max(0.0, min(g.H - g.lh(), (e.y - self.offset()[1]) / k - g.lh() / 2))

    def inputs(self):
        if self.vs_computer():
            return self.held.axis(("w", "up"), ("s", "down")), 0
        return self.held.axis(("w",), ("s",)), self.held.axis(("up",), ("down",))

    # ---- the loop
    def loop(self):
        self.loop_job = None
        if not self.ok():
            return
        now = time.perf_counter()
        dt, self.last = now - self.last, now
        if self.running_game:
            a, b = self.inputs()
            self.game.step(dt, a, b)
            self.play_sounds()
            self.draw()
            if self.game.winner is not None:
                self.running_game = False
                self.go_btn.config(text="Play again")
                if self.vs_computer() and self.game.winner == 0:
                    tell(self, "pong", "wins_cpu", 1, True)
                    if self.level.get() == "Hard":
                        tell(self, "pong", "win_hard")
                    if self.game.score[1] == 0:
                        tell(self, "pong", "shutout")
        if self.running_game:
            self.loop_job = self.later(self.FRAME, self.loop)

    # ---- drawing
    def scale(self):
        c = self.canvas
        return max(0.2, min(max(c.winfo_width(), 50) / self.game.W, max(c.winfo_height(), 50) / self.game.H))

    def offset(self):
        c, k, g = self.canvas, self.scale(), self.game
        return (max(c.winfo_width(), 50) - g.W * k) / 2, (max(c.winfo_height(), 50) - g.H * k) / 2

    def draw(self):
        if not self.ok() or self.game is None:
            return
        g, c, k = self.game, self.canvas, self.scale()
        ox, oy = self.offset()
        c.delete("all")
        c.create_rectangle(ox, oy, ox + g.W * k, oy + g.H * k, outline="#333333")
        for y in range(0, int(g.H), 24):
            c.create_line(ox + g.W * k / 2, oy + y * k, ox + g.W * k / 2, oy + (y + 12) * k, fill="#444444")
        for x, y, ph in ((g.MARGIN, g.left, g.lh()), (g.W - g.MARGIN - g.PADDLE_W, g.right, g.PADDLE_H)):
            c.create_rectangle(ox + x * k, oy + y * k, ox + (x + g.PADDLE_W) * k, oy + (y + ph) * k, fill="#f0f0f0", outline="")
        r = g.BALL
        c.create_oval(ox + (g.x - r) * k, oy + (g.y - r) * k, ox + (g.x + r) * k, oy + (g.y + r) * k, fill="#f0f0f0", outline="")
        big = ("Consolas", max(14, int(34 * k)), "bold")
        c.create_text(ox + g.W * k * 0.4, oy + 36 * k, text=str(g.score[0]), fill="#cccccc", font=big)
        c.create_text(ox + g.W * k * 0.6, oy + 36 * k, text=str(g.score[1]), fill="#cccccc", font=big)
        msg = ""
        if g.winner is not None:
            who = ("You win!" if g.winner == 0 else "The computer wins.") if self.vs_computer() else ("Player %d wins!" % (g.winner + 1))
            msg = who + "  Press Space to play again."
        elif not self.running_game:
            msg = "Press Space to start." if g.score == [0, 0] and g.hits == 0 else "Paused. Press Space."
        if msg:
            c.create_text(ox + g.W * k / 2, oy + g.H * k / 2 + 50 * k, text=msg, fill="#ffffff", font=("Segoe UI", max(10, int(14 * k)), "bold"))

    def close(self):
        self.held.clear()
        self.running_game = False
        super().close()


# ============================================================================================ typing test
class TypingApp(App):
    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        saved = tool.cfg.get("typing")
        saved = saved if isinstance(saved, dict) else {}
        self.best = saved.get("best") if isinstance(saved.get("best"), dict) else {}
        secs = saved.get("seconds")
        self.seconds = tk.StringVar(value="%d seconds" % (secs if secs in ge.DURATIONS else 60))
        top = tk.Frame(self.frame)
        top.pack(fill="x", pady=(8, 2))
        tk.Label(top, text="Time").pack(side="left")
        self.box = ttk.Combobox(top, textvariable=self.seconds, values=["%d seconds" % s for s in ge.DURATIONS], state="readonly", width=12)
        self.box.pack(side="left", padx=(4, 10))
        self.box.bind("<<ComboboxSelected>>", lambda e: self.restart())
        tk.Button(top, text="Restart", command=self.restart).pack(side="left")
        self.clock = tk.Label(top, text="", font=("Segoe UI", 14, "bold"))
        self.clock.pack(side="right", padx=8)
        self.live = tk.Label(top, text="", font=("Segoe UI", 11))
        self.live.pack(side="right", padx=8)
        self.text = tk.Text(self.frame, height=5, wrap="word", font=("Segoe UI", 16), relief="flat", padx=14, pady=10, cursor="arrow",
                            takefocus=0)
        self.text.pack(fill="x", pady=8)
        self.text.tag_configure("current", background="#2f6fdb", foreground="#ffffff")
        self.text.tag_configure("bad", background="#b3261e", foreground="#ffffff")
        self.text.tag_configure("right", foreground="#3fb950")
        self.text.tag_configure("wrong", foreground="#f85149", overstrike=True)
        self.entry = tk.Entry(self.frame, font=("Segoe UI", 16), justify="center")
        self.entry.pack(fill="x", padx=60, pady=4, ipady=6)
        self.entry.bind("<space>", self.word_done)
        self.entry.bind("<Return>", self.word_done)
        self.entry.bind("<Escape>", lambda e: self.restart())
        self.entry.bind("<KeyRelease>", self.typed)
        self.entry.bind("<Key>", self.first_key, add="+")
        self.result = tk.Label(self.frame, text="", font=("Segoe UI", 12), justify="center")
        self.result.pack(pady=8)
        tk.Label(self.frame, text="Type the highlighted word and press Space. The clock starts with your first key. Esc restarts.",
                 fg="#888888").pack()
        self.restart()

    def length(self):
        try:
            return int(self.seconds.get().split()[0])
        except (ValueError, IndexError):
            return 60

    def restart(self):
        self.test = ge.TypingTest(self.length())
        self.started = None
        self.finished = False
        self.starts = []
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        pos = 0
        for w in self.test.words:
            self.text.insert("end", w + " ")
            self.starts.append(pos)
            pos += len(w) + 1
        self.text.config(state="disabled")
        self.entry.config(state="normal")
        self.entry.delete(0, "end")
        self.result.config(text="")
        self.live.config(text="")
        self.clock.config(text="%d" % self.test.seconds)
        self.mark()
        self.entry.focus_set()
        self.tool.cfg["typing"] = {"seconds": self.test.seconds, "best": self.best}

    def span(self, i):
        w = self.test.words[i]
        return "1.0+%dc" % self.starts[i], "1.0+%dc" % (self.starts[i] + len(w))

    def mark(self, typed=""):
        t = self.test
        self.text.tag_remove("current", "1.0", "end")
        self.text.tag_remove("bad", "1.0", "end")
        if t.pos < len(t.words):
            a, b = self.span(t.pos)
            self.text.tag_add("bad" if typed and not t.current.startswith(typed) else "current", a, b)
            self.text.see(a)

    def first_key(self, e):
        if self.started is None and not self.finished and len(e.char) == 1 and e.char.strip():
            self.started = time.perf_counter()
            self.later(100, self.tick)

    def typed(self, _e=None):
        if not self.finished:
            self.mark(self.entry.get().strip())

    def word_done(self, _e):
        if self.finished:
            return "break"
        word = self.entry.get()
        if self.started is None or not word.strip():
            self.entry.delete(0, "end")
            return "break"
        i = self.test.pos
        ok = self.test.submit(word)
        if ok is not None:
            a, b = self.span(i)
            self.text.tag_add("right" if ok else "wrong", a, b)
        self.entry.delete(0, "end")
        self.mark()
        return "break"

    def tick(self):
        if self.finished or self.started is None or not self.ok():
            return
        spent = time.perf_counter() - self.started
        left = self.test.seconds - spent
        if left <= 0:
            return self.finish()
        self.clock.config(text="%d" % int(left + 0.999))
        self.live.config(text="%d WPM" % self.test.stats(spent)["wpm"] if spent >= 3 else "")
        self.later(100, self.tick)

    def finish(self):
        self.finished = True
        if self.entry.get().strip() and self.entry.get().strip() == self.test.current:     # the word being typed when time ran out counts if complete
            self.test.submit(self.entry.get())
        self.entry.config(state="disabled")
        s = self.test.stats()
        key = str(self.test.seconds)
        old = self.best.get(key)
        record = not isinstance(old, int) or s["wpm"] > old
        if record:
            self.best[key] = s["wpm"]
        self.tool.cfg["typing"] = {"seconds": self.test.seconds, "best": self.best}
        self.clock.config(text="0")
        self.live.config(text="")
        self.result.config(text="%d WPM\n%d words right, %d wrong - accuracy %d%%\n%s" % (
            s["wpm"], s["right"], s["wrong"], s["accuracy"], "New personal best!" if record else "Your best for %d seconds: %d WPM" % (self.test.seconds, old)))


# ------------------------------------------------------------------------------------------------ aim trainer
class AimApp(App):
    """A little Aimlabs-style game: Gridshot (three targets up at all times), Flick (one far-away target at a time) and Tracking (stay on a moving target).
    Click with the mouse (or the Z and X keys). Speed, size and the length of a game are yours to set."""
    BASE_W, BASE_H = 780, 440

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        saved = tool.cfg.get("aim")
        saved = saved if isinstance(saved, dict) else {}
        self.s = ae.Settings.from_saved(saved.get("settings"))
        self.best = saved.get("best") if isinstance(saved.get("best"), dict) else {}
        self.clock = time.perf_counter                      # the tests give it their own clock
        self.game, self.phase, self.t0, self.mouse = None, "ready", 0.0, (0, 0)
        self.summary, self.record = None, False
        self.mode_var = tk.StringVar(value=self.s.mode)
        self.speed_var = tk.IntVar(value=self.s.speed)
        self.size_var = tk.IntVar(value=self.s.size)
        self.time_var = tk.StringVar(value=self._time_text(self.s.seconds))
        self.preset_var = tk.StringVar(value=self.s.preset_name())
        self._building = True
        bar = tk.Frame(self.frame)
        bar.pack(fill="x", pady=(6, 2))
        tk.Label(bar, text="Mode").pack(side="left")
        self.mode_box = ttk.Combobox(bar, textvariable=self.mode_var, values=list(ae.MODES), state="readonly", width=10)
        self.mode_box.pack(side="left", padx=(4, 12))
        self.mode_box.bind("<<ComboboxSelected>>", lambda e: self.changed())
        tk.Label(bar, text="Preset").pack(side="left")
        self.preset_box = ttk.Combobox(bar, textvariable=self.preset_var, values=list(ae.PRESETS) + ["Custom"], state="readonly", width=8)
        self.preset_box.pack(side="left", padx=(4, 12))
        self.preset_box.bind("<<ComboboxSelected>>", lambda e: self.pick_preset())
        tk.Label(bar, text="Speed").pack(side="left")
        self.speed_scale = tk.Scale(bar, from_=ae.SPEED_RANGE[0], to=ae.SPEED_RANGE[1], orient="horizontal", variable=self.speed_var, length=110,
                                    showvalue=True, command=lambda v: self.changed())
        self.speed_scale.pack(side="left", padx=(4, 12))
        tk.Label(bar, text="Size").pack(side="left")
        self.size_scale = tk.Scale(bar, from_=ae.SIZE_RANGE[0], to=ae.SIZE_RANGE[1], orient="horizontal", variable=self.size_var, length=110,
                                   showvalue=True, command=lambda v: self.changed())
        self.size_scale.pack(side="left", padx=(4, 12))
        tk.Label(bar, text="Game").pack(side="left")
        self.time_box = ttk.Combobox(bar, textvariable=self.time_var, values=[self._time_text(d) for d in ae.DURATIONS], state="readonly", width=12)
        self.time_box.pack(side="left", padx=(4, 12))
        self.time_box.bind("<<ComboboxSelected>>", lambda e: self.changed())
        self.start_btn = tk.Button(bar, text="Start", width=8, font=("Segoe UI", 10, "bold"), command=self.start)
        self.start_btn.pack(side="right")
        self.base = (dpi.px(self.BASE_W), dpi.px(self.BASE_H))
        self.canvas = tk.Canvas(self.frame, width=self.base[0], height=self.base[1], highlightthickness=0, bg="#0d1117", cursor="crosshair")
        self.canvas._own_bg = True
        self.canvas.pack(fill="both", expand=True, pady=(4, 4))
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<Motion>", self.moved)
        self.canvas.bind("<Configure>", lambda e: self.draw())
        for key in ("z", "x", "Z", "X"):
            self.canvas.bind("<KeyPress-%s>" % key, self.key_click)
        self.canvas.focus_set()
        self._building = False
        self.draw()
        self.later(16, self.tick)

    # ---- settings
    @staticmethod
    def _time_text(seconds):
        return "%d seconds" % seconds

    def read(self):
        secs = next((d for d in ae.DURATIONS if self._time_text(d) == self.time_var.get()), 60)
        return ae.Settings(self.mode_var.get(), self.speed_var.get(), self.size_var.get(), secs)

    def changed(self):
        if self._building:
            return
        self.s = self.read()
        self.preset_var.set(self.s.preset_name())
        self.save()
        if self.phase != "playing":
            self.draw()

    def pick_preset(self):
        name = self.preset_var.get()
        if name in ae.PRESETS:
            sp, sz = ae.PRESETS[name]
            self.speed_var.set(sp)
            self.size_var.set(sz)
            self.changed()
            self.preset_var.set(name)

    def save(self):
        self.tool.cfg["aim"] = {"settings": self.s.to_saved(), "best": self.best}

    # ---- playing
    def arena(self):
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        return (w, h) if w > 120 and h > 120 else self.base

    def _controls(self, state, combo_state):
        for widget in (self.speed_scale, self.size_scale):
            widget.config(state=state)
        for widget in (self.mode_box, self.preset_box, self.time_box):
            widget.config(state=combo_state)

    def start(self):
        self.s = self.read()
        w, h = self.arena()
        self.game = ae.Game(self.s, w, h)
        self.game.move(*self.mouse)
        self.phase, self.summary, self.record = "playing", None, False
        self.t0 = self.clock()
        self.start_btn.config(text="Restart")
        self._controls("disabled", "disabled")
        self.save()
        self.canvas.focus_set()
        self.draw()

    def stop_playing(self):
        self._controls("normal", "readonly")
        self.start_btn.config(text="Play again")

    def now(self):
        return self.clock() - self.t0

    def moved(self, e):
        self.mouse = (e.x, e.y)
        if self.game is not None and self.phase == "playing":
            self.game.move(e.x, e.y)

    def press(self, e):
        self.canvas.focus_set()
        self.mouse = (e.x, e.y)
        self.hit(e.x, e.y)

    def key_click(self, _e):
        self.hit(*self.mouse)

    def hit(self, x, y):
        if self.phase != "playing" or self.game is None:
            return None
        res = self.game.click(x, y, self.now())
        self.after_step()
        return res

    def tick(self):
        if not self.ok():
            return
        if self.phase == "playing" and self.game is not None:
            self.game.update(self.now())
            self.after_step()
            self.draw()
        self.later(16, self.tick)

    def after_step(self):
        g = self.game
        if g is not None and g.over and self.phase == "playing":
            self.phase = "over"
            self.summary = g.summary()
            self.record = ae.record(self.best, self.s, self.summary)
            self.save()
            self.stop_playing()
            tell(self, "aim", "score", self.summary["score"])
            self.draw()

    # ---- drawing
    def draw(self):
        c = self.canvas
        try:
            c.delete("all")
        except tk.TclError:
            return
        w, h = self.arena()
        c.configure(bg="#0d1117")
        for gx in range(0, int(w), 40):
            c.create_line(gx, 0, gx, h, fill="#141b24")
        for gy in range(0, int(h), 40):
            c.create_line(0, gy, w, gy, fill="#141b24")
        g = self.game
        if g is not None and self.phase in ("playing", "over"):
            self.draw_game(c, g, w, h)
        if self.phase == "ready":
            self.draw_ready(c, w, h)
        elif self.phase == "over":
            self.draw_over(c, w, h)

    @staticmethod
    def _ball(c, x, y, r, body, rim):
        """A target: a shaded ball with a bright dot, like the ones in Aimlabs."""
        c.create_oval(x - r, y - r, x + r, y + r, fill=rim, outline="")
        c.create_oval(x - r * 0.84, y - r * 0.84, x + r * 0.84, y + r * 0.84, fill=body, outline="")
        c.create_oval(x - r * 0.52, y - r * 0.52, x + r * 0.52, y + r * 0.52, fill=_mix(body, "#ffffff", 0.35), outline="")
        c.create_oval(x - r * 0.2, y - r * 0.2, x + r * 0.2, y + r * 0.2, fill=_mix(body, "#ffffff", 0.8), outline="")

    def draw_game(self, c, g, w, h):
        now = g.now
        for t in g.active():
            if g.s.mode == "Tracking":
                on = g.mouse is not None and math.hypot(g.mouse[0] - t.x, g.mouse[1] - t.y) <= t.radius
                self._ball(c, t.x, t.y, t.radius, "#22c55e" if on else "#38bdf8", "#0f766e" if on else "#0c4a6e")
            else:
                fade = 1.0
                if t.life:                                           # a Flick target fades away as its time runs out
                    fade = ae.clamp(1.0 - max(0.0, (now - t.born) / t.life - 0.55) / 0.45 * 0.65, 0.35, 1.0)
                pop = ae.clamp((now - t.born) / 0.08, 0.35, 1.0)    # it grows in for a moment
                self._ball(c, t.x, t.y, t.radius * pop, _mix("#0d1117", "#38bdf8", fade), _mix("#0d1117", "#0c4a6e", fade))
        # what you just did
        for t0, kind, x, y, text in g.log:
            age = now - t0
            if age < 0.5:
                f = age / 0.5
                if kind == "hit":
                    rr = g.radius * (1 + 0.8 * f)
                    c.create_oval(x - rr, y - rr, x + rr, y + rr, outline=_mix("#4ade80", "#0d1117", f), width=3)
                c.create_text(x, y - g.radius - 8 - 22 * f, text=text, fill=_mix("#4ade80" if kind == "hit" else "#f87171", "#0d1117", f * 0.9), font=("Segoe UI", -15, "bold"))
        # score, accuracy, time
        c.create_text(12, 20, anchor="w", text="%s" % format(int(g.score), ","), fill="#ffffff", font=("Segoe UI", -22, "bold"))
        c.create_text(w - 12, 20, anchor="e", text="%.0f%%" % g.accuracy() if (g.total() > 1 or g.s.mode == "Tracking") and now > 0.5 else "", fill="#cbd5e1",
                      font=("Segoe UI", -16, "bold"))
        left = max(0.0, g.s.seconds - now)
        c.create_text(w / 2, 20, text="%d" % int(left + 0.999), fill="#cbd5e1", font=("Segoe UI", -20, "bold"))
        c.create_rectangle(10, 36, w - 10, 40, fill="#1f2937", outline="")
        c.create_rectangle(10, 36, 10 + (w - 20) * (left / g.s.seconds), 40, fill="#38bdf8", outline="")
        if g.combo > 1 and g.s.mode != "Tracking":
            c.create_text(12, h - 14, anchor="sw", text="%dx" % g.combo, fill="#fbbf24", font=("Segoe UI", -26, "bold"))

    def draw_ready(self, c, w, h):
        c.create_text(w / 2, h / 2 - 90, text="Aim trainer", fill="#ffffff", font=("Segoe UI", -34, "bold"))
        c.create_text(w / 2, h / 2 - 36, justify="center", fill="#cbd5e1", font=("Segoe UI", -16),
                      text="%s: %s\nClick with the mouse (or press Z or X). Pick the mode, speed and size above, then press Start." % (self.s.mode, ae.MODE_HELP[self.s.mode]),
                      width=max(300, w - 80))
        best = self.best.get(self.s.key())
        if isinstance(best, dict):
            c.create_text(w / 2, h / 2 + 52, fill="#fbbf24", font=("Segoe UI", -16, "bold"),
                          text="Your best with these settings: %s  (%s, %.1f%%)" % (format(best.get("score", 0), ","), best.get("grade", "-"), best.get("accuracy", 0)))
        self._ball(c, w / 2, h / 2 + 124, 30, "#38bdf8", "#0c4a6e")
        for item in c.find_all()[-4:]:
            c.addtag_withtag("startcircle", item)
        c.tag_bind("startcircle", "<ButtonPress-1>", lambda e: self.start())

    def draw_over(self, c, w, h):
        s = self.summary
        c.create_rectangle(w / 2 - 230, h / 2 - 150, w / 2 + 230, h / 2 + 150, fill="#111827", outline="#38bdf8", width=3)
        c.create_text(w / 2 - 150, h / 2 - 70, text=s["grade"], fill={"SS": "#fde047", "S": "#fde047", "A": "#4ade80", "B": "#60a5fa"}.get(s["grade"], "#cbd5e1"),
                      font=("Segoe UI", -86, "bold"))
        c.create_text(w / 2 + 40, h / 2 - 100, anchor="w", text=format(s["score"], ","), fill="#ffffff", font=("Segoe UI", -34, "bold"))
        c.create_text(w / 2 + 40, h / 2 - 60, anchor="w", text="%.1f%% %s" % (s["accuracy"], "on target" if s["mode"] == "Tracking" else "accuracy"), fill="#cbd5e1", font=("Segoe UI", -16))
        if s["mode"] == "Tracking":
            c.create_text(w / 2 + 40, h / 2 - 36, anchor="w", text="%.1f s on the target" % s["on_target"], fill="#cbd5e1", font=("Segoe UI", -16))
            line = "%s  (%d seconds)" % (s["mode"], self.s.seconds)
        else:
            c.create_text(w / 2 + 40, h / 2 - 36, anchor="w", text="average %d ms  •  best streak %d" % (s["avg_ms"], s["max_combo"]), fill="#cbd5e1", font=("Segoe UI", -16))
            line = "Hits %d    Missed clicks %d    Too slow %d" % (s["hits"], s["stray"], s["miss"])
        c.create_text(w / 2, h / 2 + 10, text=line, fill="#e5e7eb", font=("Segoe UI", -16, "bold"))
        c.create_text(w / 2, h / 2 + 46, text="Time's up." + ("  New best!" if self.record else ""), fill="#fbbf24" if self.record else "#9ca3af", font=("Segoe UI", -16, "bold"))
        c.create_text(w / 2, h / 2 + 100, text="Press Play again (above) to go again.", fill="#9ca3af", font=("Segoe UI", -14))

    def retheme(self):
        self.draw()


def _mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(x + (y - x) * max(0.0, min(1.0, t))))) for x, y in zip(a, b))


APPS = {"typing": TypingApp, "pong": PongApp, "mines": MinesApp, "aim": AimApp}
