"""More little apps for the Silly window (V30): the hacker screen, Tic-tac-toe, a slot machine, the DualSense trackpad and
the list of (useless) achievements. The rules and numbers live in toolbox_app/silly_more.py, dualsense.py and
achievements.py; this file is only what you see."""
import atexit
import collections
import math
import random
import time
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont

from toolbox_app import access, arcade_audio, dpi
from toolbox_app import dualsense as ds
from toolbox_app import silly_more as sm
from toolbox_app.silly_base import KEY_POLL_MS, App

# ============================================================================================ the hacker screen
HACKER_COLORS = {"Green": ("#00ff41", "#007a1f"), "Amber": ("#ffb000", "#7a5400"), "Ice blue": ("#5fd7ff", "#1f5f7a"),
                 "Red": ("#ff3b3b", "#7a1717"), "White": ("#f2f2f2", "#6b6b6b")}


class HackerApp(App):
    """A full-screen black window with green nonsense scrolling past, very fast. Any key press closes it."""
    GRACE = 0.8                  # seconds after the start in which a key press doesn't count (the click that started it)
    AUTOSTART = True
    TICK_MS = 16

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        cfg = tool.cfg
        self.win = None
        self.canvas = None
        self.lines = collections.deque(maxlen=400)
        self.started = 0.0
        self.keys_down = set()
        color = cfg.get("hacker_color")
        self.color = tk.StringVar(value=color if color in HACKER_COLORS else "Green")
        try:
            speed = max(1, min(10, int(cfg.get("hacker_speed", 5))))
        except (TypeError, ValueError):
            speed = 5
        self.speed = tk.IntVar(value=speed)
        tk.Label(self.frame, text="Hacker screen", font=("Segoe UI", 14, "bold")).pack(pady=(14, 4))
        tk.Label(self.frame, text="Fills your main screen with green code racing past. Press any key to get out.",
                 wraplength=520, justify="center").pack()
        form = tk.Frame(self.frame)
        form.pack(pady=10)
        tk.Label(form, text="Colour").grid(row=0, column=0, sticky="w", pady=2)
        ttk.Combobox(form, textvariable=self.color, values=list(HACKER_COLORS), state="readonly", width=12).grid(
            row=0, column=1, sticky="w", padx=6)
        tk.Label(form, text="Speed (1-10)").grid(row=1, column=0, sticky="w", pady=2)
        tk.Spinbox(form, from_=1, to=10, textvariable=self.speed, width=5).grid(row=1, column=1, sticky="w", padx=6)
        self.start_btn = tk.Button(self.frame, text="Start the hacker screen", width=26, command=self.start)
        self.start_btn.pack(pady=8)
        self.status = tk.Label(self.frame, text="", fg="#888888")
        self.status.pack()
        if self.AUTOSTART:
            self.later(350, self.start)

    def speed_value(self):
        try:
            return max(1, min(10, int(float(self.speed.get()))))
        except (tk.TclError, ValueError):
            return 5

    def running_now(self):
        return self.win is not None

    def start(self):
        if self.win is not None or not self.ok():
            return False
        tool = self.tool
        tool.cfg.update(hacker_color=self.color.get(), hacker_speed=self.speed_value())
        tool.save()
        fallback = {"x": 0, "y": 0, "w": tool.winfo_screenwidth(), "h": tool.winfo_screenheight(), "primary": True}
        mons = type(tool).monitors(fallback)
        mon = next((m for m in mons if m.get("primary")), mons[0])
        full = type(tool).fullscreen
        w = tk.Toplevel(tool)
        w.configure(bg="#000000", cursor="none" if full else "")
        if full:
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.geometry(f"{mon['w']}x{mon['h']}+{mon['x']}+{mon['y']}")
        else:
            w.geometry(f"{min(mon['w'], 900)}x{min(mon['h'], 560)}+{mon['x'] + 40}+{mon['y'] + 40}")
        c = tk.Canvas(w, bg="#000000", highlightthickness=0, cursor="none" if full else "")
        c.pack(fill="both", expand=True)
        for target in (w, c):
            target.bind("<Key>", self.any_key)
        w.protocol("WM_DELETE_WINDOW", self.stop)
        self.win, self.canvas = w, c
        c.focus_set()
        w.update_idletasks()
        bright, dim = HACKER_COLORS.get(self.color.get(), HACKER_COLORS["Green"])
        size = max(10, min(18, mon["h"] // 55))
        self.font = tkfont.Font(family="Consolas", size=size)
        self.line_px = max(8, self.font.metrics("linespace"))
        self.char_px = max(5, self.font.measure("0"))
        self.dim_item = c.create_text(6, 0, anchor="nw", fill=dim, font=self.font, text="")
        self.bright_item = c.create_text(6, 0, anchor="nw", fill=bright, font=self.font, text="")
        self.banner = None
        self.banner_until = 0.0
        self.next_banner = time.time() + 2.5
        self.lines.clear()
        self.started = time.time()
        self.keys_down = self._keys()                  # keys already held now must be let go of first
        w.focus_force()
        self.status.config(text="")
        self.later(KEY_POLL_MS, self.key_loop)
        self.later(250, lambda: self.win.focus_force() if self.win is not None else None)
        self.later(self.TICK_MS, self.tick)
        return True

    def size(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        if w < 50 or h < 50:
            w, h = c.winfo_reqwidth(), c.winfo_reqheight()
        return w, h

    def tick(self):
        if not self.ok() or self.win is None:
            return
        c = self.canvas
        w, h = self.size()
        cols = max(20, w // self.char_px - 1)
        rows = max(5, h // self.line_px)
        for _ in range(max(1, self.speed_value() * 2 // 3 + random.randint(0, 1))):
            self.lines.append(sm.hacker_line(random, cols)[:cols])
        shown = list(self.lines)[-rows:]
        top = max(0, rows - len(shown)) * self.line_px
        bright_n = min(10, len(shown))
        old, new = shown[:len(shown) - bright_n], shown[len(shown) - bright_n:]
        c.coords(self.dim_item, 6, top)
        c.itemconfigure(self.dim_item, text="\n".join(old))
        c.coords(self.bright_item, 6, top + len(old) * self.line_px)
        c.itemconfigure(self.bright_item, text="\n".join(new))
        now = time.time()
        if self.banner is None and now >= self.next_banner:
            self.banner = random.choice(("ACCESS GRANTED", "ROOT OBTAINED", "FIREWALL DOWN", "DECRYPTION COMPLETE"))
            self.banner_until = now + 0.7
            bright = HACKER_COLORS.get(self.color.get(), HACKER_COLORS["Green"])[0]
            fnt = tkfont.Font(family="Consolas", size=max(20, h // 14), weight="bold")
            self.banner_bg = c.create_rectangle(w * .15, h * .4, w * .85, h * .6, fill="#000000", outline=bright, width=3)
            self.banner_text = c.create_text(w / 2, h / 2, text=self.banner, fill=bright, font=fnt)
        elif self.banner is not None and now >= self.banner_until:
            c.delete(self.banner_bg)
            c.delete(self.banner_text)
            self.banner = None
            self.next_banner = now + random.uniform(2.5, 5.5)
        self.later(self.TICK_MS, self.tick)

    def any_key(self, e=None):
        if self.win is not None and time.time() - self.started >= self.GRACE:
            self.stop()

    def _keys(self):
        try:
            return set(type(self.tool).key_state())
        except Exception:                              # noqa: BLE001
            return set()

    def key_loop(self):
        """Watches the keyboard itself, because a full-screen window without focus never receives key events."""
        if not self.ok() or self.win is None:
            return
        down = self._keys()
        fresh = down - self.keys_down
        self.keys_down &= down
        if fresh:
            self.any_key()
            if self.win is None:
                return
        self.later(KEY_POLL_MS, self.key_loop)

    def stop(self):
        w, self.win, self.canvas = self.win, None, None
        if w is not None:
            try:
                w.destroy()
            except tk.TclError:
                pass
        try:
            self.status.config(text="Welcome back.")
        except tk.TclError:
            pass

    def close(self):
        self.stop()
        super().close()


# ============================================================================================ Tic-tac-toe
class TicTacToeApp(App):
    CHEAT = ("Best move", "The status line names the best square to play.")
    CELL = 120
    THINK_MS = 380

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        cfg = tool.cfg
        self.board = [""] * 9
        self.turn = "X"
        self.over = False
        self.win_line = None
        self.score = {"X": 0, "O": 0, "draw": 0}
        mode = cfg.get("ttt_mode")
        self.mode = tk.StringVar(value=mode if mode in ("Two players", "Vs computer") else "Vs computer")
        level = cfg.get("ttt_level")
        self.level = tk.StringVar(value=level if level in sm.LEVELS else "Medium")
        side = cfg.get("ttt_side")
        self.side = tk.StringVar(value=side if side in ("X", "O") else "X")
        top = tk.Frame(self.frame)
        top.pack(fill="x", pady=(10, 4))
        tk.Label(top, text="Mode").pack(side="left")
        self.mode_box = ttk.Combobox(top, textvariable=self.mode, values=("Vs computer", "Two players"), state="readonly", width=12)
        self.mode_box.pack(side="left", padx=(4, 10))
        tk.Label(top, text="Level").pack(side="left")
        self.level_box = ttk.Combobox(top, textvariable=self.level, values=sm.LEVELS, state="readonly", width=11)
        self.level_box.pack(side="left", padx=(4, 10))
        tk.Label(top, text="You play").pack(side="left")
        self.side_box = ttk.Combobox(top, textvariable=self.side, values=("X", "O"), state="readonly", width=3)
        self.side_box.pack(side="left", padx=4)
        for box in (self.mode_box, self.level_box, self.side_box):
            box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        bar = tk.Frame(self.frame)
        bar.pack(fill="x", pady=2)
        tk.Button(bar, text="New game", command=self.new_game).pack(side="left")
        tk.Button(bar, text="Reset score", command=self.reset_score).pack(side="left", padx=6)
        self.score_label = tk.Label(bar, text="")
        self.score_label.pack(side="right")
        self.bar = bar                                       # (the cheat button of the arcade goes here)
        size = dpi.px(self.CELL * 3 + 20)
        self.canvas = tk.Canvas(self.frame, width=size, height=size, highlightthickness=0, bg="#0e1530")
        self.canvas._own_bg = True
        self.canvas.pack(pady=8)
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Leave>", lambda e: self.set_hover(None))
        self.hover = None
        self.mark_t = {}                                     # cell -> when its mark was drawn (the marks draw themselves in)
        self.win_t0 = 0.0
        self.anim_job = None
        self.status = tk.Label(self.frame, text="", font=("Segoe UI", 12, "bold"))
        self.status.pack()
        self.new_game()

    # ---- who is who
    def vs_computer(self):
        return self.mode.get() == "Vs computer"

    def human(self):
        return self.side.get() if self.vs_computer() else None

    def computer(self):
        return ("O" if self.side.get() == "X" else "X") if self.vs_computer() else None

    def options_changed(self):
        t = self.tool
        t.cfg.update(ttt_mode=self.mode.get(), ttt_level=self.level.get(), ttt_side=self.side.get())
        self.side_box.config(state="readonly" if self.vs_computer() else "disabled")
        self.level_box.config(state="readonly" if self.vs_computer() else "disabled")
        self.new_game()

    def reset_score(self):
        self.score = {"X": 0, "O": 0, "draw": 0}
        self.show_score()

    def show_score(self):
        if self.vs_computer():
            you = self.score[self.human()]
            cpu = self.score[self.computer()]
            text = "You %d   Computer %d   Draws %d" % (you, cpu, self.score["draw"])
        else:
            text = "X %d   O %d   Draws %d" % (self.score["X"], self.score["O"], self.score["draw"])
        self.score_label.config(text=text)

    # ---- game
    def new_game(self):
        self.board = [""] * 9
        self.turn = "X"
        self.over = False
        self.win_line = None
        self.mark_t = {}
        self.side_box.config(state="readonly" if self.vs_computer() else "disabled")
        self.level_box.config(state="readonly" if self.vs_computer() else "disabled")
        self.show_score()
        self.draw()
        self.say_turn()
        if self.vs_computer() and self.turn == self.computer():
            self.later(self.THINK_MS, self.computer_move)

    SQUARES = ("top left", "top middle", "top right", "middle left", "centre", "middle right", "bottom left", "bottom middle", "bottom right")

    def cheat_changed(self):
        self.say_turn()

    def say_turn(self):
        if self.over:
            return
        if self.vs_computer():
            text = "Your turn (%s)" % self.turn if self.turn == self.human() else "The computer is thinking..."
        else:
            text = "%s's turn" % self.turn
        if self.cheating and (not self.vs_computer() or self.turn == self.human()):
            best = sm.ttt_move(list(self.board), self.turn, sm.LEVELS[-1])
            text += "   \u2605 best move: " + self.SQUARES[best]
        self.status.config(text=text)

    def cell_at(self, x, y):
        pad = dpi.px(10)
        cell = dpi.px(self.CELL)
        cx, cy = (x - pad) // cell, (y - pad) // cell
        if 0 <= cx < 3 and 0 <= cy < 3:
            return int(cy * 3 + cx)
        return None

    def on_click(self, e):
        i = self.cell_at(e.x, e.y)
        if i is None:
            return False
        return self.play_human(i)

    def play_human(self, i):
        if self.over or self.board[i]:
            return False
        if self.vs_computer() and self.turn != self.human():
            return False
        self.place(i)
        return True

    def place(self, i):
        self.board[i] = self.turn
        self.mark_t[i] = time.perf_counter()
        arcade_audio.play("place")
        result = sm.ttt_winner(self.board)
        if result:
            self.finish(result)
        else:
            self.turn = "O" if self.turn == "X" else "X"
            self.say_turn()
            if self.vs_computer() and self.turn == self.computer():
                self.later(self.THINK_MS, self.computer_move)
        self.draw()

    def computer_move(self):
        if self.over or not self.vs_computer() or self.turn != self.computer():
            return
        i = sm.ttt_move(list(self.board), self.computer(), self.level.get())
        self.place(i)

    def finish(self, result):
        self.over = True
        self.win_t0 = time.perf_counter()
        self.score[result] = self.score.get(result, 0) + 1
        try:
            if result == "draw":
                self.tool.note("tictactoe", "draws", 1, True)
            elif self.vs_computer() and result == self.human():
                self.tool.note("tictactoe", "wins_cpu", 1, True)
                if self.level.get() == "Impossible":
                    self.tool.note("tictactoe", "win_impossible")
        except Exception:                                    # noqa: BLE001 - (not inside the arcade: nothing to tell)
            pass
        if result == "draw":
            self.status.config(text="It's a draw.")
            arcade_audio.play("tick")
        else:
            lost = self.vs_computer() and result != self.human()
            arcade_audio.play("die" if lost else "win")
            for line in sm.LINES:
                if all(self.board[i] == result for i in line):
                    self.win_line = line
                    break
            if self.vs_computer():
                self.status.config(text="You win!" if result == self.human() else "The computer wins.")
            else:
                self.status.config(text="%s wins!" % result)
        self.show_score()

    # ---- hover and the little animations
    def on_motion(self, e):
        i = self.cell_at(e.x, e.y)
        if i is not None and (self.over or self.board[i] or (self.vs_computer() and self.turn != self.human())):
            i = None
        self.set_hover(i)

    def set_hover(self, i):
        if i != self.hover:
            self.hover = i
            try:
                self.canvas.config(cursor="hand2" if i is not None else "")
            except tk.TclError:
                pass
            self.draw()

    def animating(self):
        now = time.perf_counter()
        return any(now - t < 0.3 for t in self.mark_t.values()) or (self.win_line is not None and now - self.win_t0 < 3.0) or \
            (self.over and self.win_line is None and now - self.win_t0 < 0.6)

    def anim_tick(self):
        self.anim_job = None
        if not self.ok():
            return
        self.draw()                                          # (draw() books the next frame itself while something still moves: booking it here too
                                                             # doubled the number of frame chains every frame, which is what made the end screen lag)

    # ---- drawing: the board is built once (items), after that only what changed is touched, so putting a mark down costs next to nothing
    def _rounded(self, x0, y0, x1, y1, rad, **kw):
        pts = [x0 + rad, y0, x1 - rad, y0, x1, y0, x1, y0 + rad, x1, y1 - rad, x1, y1, x1 - rad, y1, x0 + rad, y1, x0, y1, x0, y1 - rad,
               x0, y0 + rad, x0, y0]
        return self.canvas.create_polygon(pts, smooth=True, splinesteps=4, **kw)

    def build_board(self):
        c = self.canvas
        c.delete("all")
        pad, cell = dpi.px(10), dpi.px(self.CELL)
        full = pad * 2 + cell * 3
        gap, r = dpi.px(5), dpi.px(14)
        cols = ("#0e1530", "#0f1834", "#111b3a", "#121e40", "#131f44", "#111b3c", "#0f1836", "#0e1632", "#0d1430", "#0c122c")
        for i in range(10):                                                      # a soft gradient behind the board
            c.create_rectangle(0, full * i / 10, full, full * (i + 1) / 10 + 1, fill=cols[i], outline="")
        self.cell_items = []
        for i in range(9):
            x0, y0 = pad + (i % 3) * cell + gap, pad + (i // 3) * cell + gap
            x1, y1 = x0 + cell - 2 * gap, y0 + cell - 2 * gap
            self._rounded(x0 + dpi.px(2), y0 + dpi.px(3), x1 + dpi.px(2), y1 + dpi.px(3), r, fill="#080d20", outline="")      # a shadow
            body = self._rounded(x0, y0, x1, y1, r, fill="#18244f", outline="#2a3a78", width=2)
            hl = c.create_rectangle(x0 + dpi.px(8), y0 + dpi.px(4), x1 - dpi.px(8), y0 + dpi.px(8), fill=mix_hex("#18244f", "#ffffff", .08), outline="")
            self.cell_items.append((body, hl))
        self.cell_style = [None] * 9
        self.mark_key = [None] * 9
        self.built = True

    def draw(self):
        c = self.canvas
        if not getattr(self, "built", False):
            self.build_board()
        pad, cell = dpi.px(10), dpi.px(self.CELL)
        now = time.perf_counter()
        calm = access.reduce_motion()
        winset = set(self.win_line) if self.win_line else set()
        for i in range(9):                                                       # the look of each field: normal, hovered, part of the win
            if i in winset:
                pulse = (now - self.win_t0) * 7.0
                style = ("#5a4a12" if math.sin(pulse) > 0 else "#463a0e", "#f5c542")
            elif i == self.hover:
                style = ("#22336f", "#5a7ae0")
            else:
                style = ("#18244f", "#2a3a78")
            if style != self.cell_style[i]:
                self.cell_style[i] = style
                body, hl = self.cell_items[i]
                c.itemconfigure(body, fill=style[0], outline=style[1])
                c.itemconfigure(hl, fill=mix_hex(style[0], "#ffffff", .08))
        m = cell * 0.26
        w = max(4, dpi.px(9))
        for i, v in enumerate(self.board):                                       # a mark is only redrawn while it is drawing itself in
            p = 1.0 if calm else min(1.0, (now - self.mark_t.get(i, 0.0)) / 0.22)
            key = (v, round(p * 10))
            if key == self.mark_key[i]:
                continue
            self.mark_key[i] = key
            c.delete(f"m{i}")
            if not v:
                continue
            x0, y0 = pad + (i % 3) * cell, pad + (i // 3) * cell
            tag = f"m{i}"
            if v == "X":
                a = (x0 + m, y0 + m, x0 + cell - m, y0 + cell - m)
                b = (x0 + cell - m, y0 + m, x0 + m, y0 + cell - m)
                for (ax, ay, bx, by), q in ((a, min(1.0, p * 2)), (b, max(0.0, p * 2 - 1))):
                    if q > 0:
                        ex, ey = ax + (bx - ax) * q, ay + (by - ay) * q
                        c.create_line(ax, ay, ex, ey, fill="#7a1f3a", width=w + dpi.px(6), capstyle="round", tags=tag)
                        c.create_line(ax, ay, ex, ey, fill="#ff5a78", width=w, capstyle="round", tags=tag)
                        c.create_line(ax, ay, ex, ey, fill="#ffb3c0", width=max(1, w // 3), capstyle="round", tags=tag)
            else:
                box = (x0 + m, y0 + m, x0 + cell - m, y0 + cell - m)
                ext = max(1, 359.9 * p)
                for col, wd in (("#1c4f96", w + dpi.px(6)), ("#4aa3ff", w), ("#b8dcff", max(1, w // 3))):
                    if p >= 1.0:                                                 # drawn in: a whole circle (an arc of 359.9 degrees leaves a gap)
                        c.create_oval(*box, outline=col, width=wd, tags=tag)
                    else:
                        c.create_arc(*box, start=90, extent=ext, style="arc", outline=col, width=wd, tags=tag)
        c.delete("ghost")
        if self.hover is not None and not self.over and not self.board[self.hover]:        # a ghost of the mark you would place
            i = self.hover
            x0, y0 = pad + (i % 3) * cell, pad + (i // 3) * cell
            mm = cell * 0.3
            if self.turn == "X":
                for ax, ay, bx, by in ((x0 + mm, y0 + mm, x0 + cell - mm, y0 + cell - mm), (x0 + cell - mm, y0 + mm, x0 + mm, y0 + cell - mm)):
                    c.create_line(ax, ay, bx, by, fill="#4a2a5a", width=w, capstyle="round", tags="ghost")
            else:
                c.create_oval(x0 + mm, y0 + mm, x0 + cell - mm, y0 + cell - mm, outline="#2a4a7a", width=w, tags="ghost")
        c.delete("win")
        if self.win_line:
            a, b = self.win_line[0], self.win_line[2]
            ax, ay = pad + (a % 3 + .5) * cell, pad + (a // 3 + .5) * cell
            bx, by = pad + (b % 3 + .5) * cell, pad + (b // 3 + .5) * cell
            q = 1.0 if calm else min(1.0, (now - self.win_t0) / 0.35)
            ex, ey = ax + (bx - ax) * q, ay + (by - ay) * q
            dx, dy = bx - ax, by - ay
            ln = math.hypot(dx, dy) or 1
            ax, ay = ax - dx / ln * cell * .3, ay - dy / ln * cell * .3                    # the line sticks out a little at both ends
            ex, ey = ex + (dx / ln * cell * .3 if q >= 1 else 0), ey + (dy / ln * cell * .3 if q >= 1 else 0)
            c.create_line(ax, ay, ex, ey, fill="#7a5a10", width=dpi.px(16), capstyle="round", tags="win")
            c.create_line(ax, ay, ex, ey, fill="#f5c542", width=dpi.px(9), capstyle="round", tags="win")
            c.create_line(ax, ay, ex, ey, fill="#fff3b0", width=dpi.px(3), capstyle="round", tags="win")
            if not calm:
                for j in range(5):                                                      # sparkles along the line
                    f = ((now - self.win_t0) * 0.9 + j * .2) % 1.0
                    sx, sy = ax + (bx - ax) * f, ay + (by - ay) * f
                    rr = dpi.px(2 + 3 * abs(math.sin((now - self.win_t0) * 8 + j)))
                    c.create_oval(sx - rr, sy - rr - dpi.px(10), sx + rr, sy + rr - dpi.px(10), fill="#ffffff", outline="", tags="win")
        if self.animating() and self.anim_job is None and not calm:
            self.anim_job = self.later(33, self.anim_tick)


def mix_hex(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ============================================================================================ slot machine
from toolbox_app.tools.slots_ui import SYMBOL_NAMES, SlotsApp, draw_symbol          # noqa: E402,F401 - the slot machine has its own file now


# ============================================================================================ DualSense trackpad
_SESSION = None


def _stop_session():
    global _SESSION
    if _SESSION is not None:
        try:
            _SESSION.stop()
        except Exception:                              # noqa: BLE001
            pass
        _SESSION = None


atexit.register(_stop_session)


def session():
    return _SESSION


class DualSenseApp(App):
    """Use a connected PlayStation DualSense controller's touch pad as a laptop trackpad."""
    POLL_MS = 300

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        cfg = tool.cfg
        try:
            sens = max(ds.SENS_MIN, min(ds.SENS_MAX, float(cfg.get("ds_sens", 1.0))))
        except (TypeError, ValueError):
            sens = 1.0
        self.sens = tk.DoubleVar(value=sens)
        self.reverse = tk.BooleanVar(value=bool(cfg.get("ds_reverse", False)))
        hk = cfg.get("ds_hotkey")
        self.hotkey = tk.StringVar(value=hk if hk in ds.HOTKEYS else ds.DEFAULT_HOTKEY)
        tk.Label(self.frame, text="DualSense trackpad", font=("Segoe UI", 14, "bold")).pack(pady=(12, 2))
        tk.Label(self.frame, justify="left", wraplength=560, text=(
            "Plug in (or pair) a PlayStation DualSense controller and use its touch pad like a laptop trackpad:\n"
            "one finger moves the pointer, a tap clicks, a two-finger tap right-clicks, two fingers scroll.\n"
            "Pressing the pad down is a left-button press (hold it to drag).")).pack()
        self.status = tk.Label(self.frame, text="", font=("Segoe UI", 11, "bold"), wraplength=560)
        self.status.pack(pady=8)
        row = tk.Frame(self.frame)
        row.pack()
        self.start_btn = tk.Button(row, text="Start", width=14, command=self.toggle_running)
        self.start_btn.pack(side="left", padx=4)
        self.enable_btn = tk.Button(row, text="Turn trackpad off", width=18, command=self.toggle_enabled, state="disabled")
        self.enable_btn.pack(side="left", padx=4)
        form = tk.Frame(self.frame)
        form.pack(pady=10)
        tk.Label(form, text="Sensitivity").grid(row=0, column=0, sticky="w", pady=3)
        self.scale = ttk.Scale(form, from_=ds.SENS_MIN, to=ds.SENS_MAX, variable=self.sens, length=220, command=self.sens_changed)
        self.scale.grid(row=0, column=1, padx=8)
        self.sens_label = tk.Label(form, text="", width=6)
        self.sens_label.grid(row=0, column=2)
        tk.Checkbutton(form, text="Reverse scrolling (content follows your fingers)", variable=self.reverse,
                       command=self.reverse_changed).grid(row=1, column=0, columnspan=3, sticky="w", pady=3)
        tk.Label(form, text="Turn trackpad on / off with").grid(row=2, column=0, sticky="w", pady=3)
        box = ttk.Combobox(form, textvariable=self.hotkey, values=list(ds.HOTKEYS), state="readonly", width=20)
        box.grid(row=2, column=1, columnspan=2, sticky="w", padx=8)
        box.bind("<<ComboboxSelected>>", lambda e: self.hotkey_changed())
        tk.Label(self.frame, fg="#888888", wraplength=560, justify="left", text=(
            "The trackpad turns itself off if the controller is disconnected. It keeps working when you leave Silly, "
            "until you press Stop or close Toolbox.")).pack(pady=(4, 0))
        self.sens_changed()
        self.sync()
        self.later(self.POLL_MS, self.poll)

    # ---- session
    def is_running(self):
        s = session()
        return bool(s is not None and s.alive())

    def toggle_running(self):
        global _SESSION
        if self.is_running():
            _stop_session()
            self.sync()
            return False
        cls = type(self.tool)
        _stop_session()
        sess = ds.Session(hid_module=cls.ds_hid(), mouse=cls.ds_mouse_factory(), hotkey=self.hotkey.get(),
                          sensitivity=self.sens.get(), reverse=self.reverse.get())
        try:
            sess.start()
        except ds.NoController as e:
            self.status.config(text=str(e), fg="#d9534f")
            self.start_btn.config(text="Start")
            return False
        except Exception as e:                         # noqa: BLE001
            self.status.config(text="Couldn't start: %s" % e, fg="#d9534f")
            return False
        _SESSION = sess
        self.sync()
        return True

    def toggle_enabled(self):
        s = session()
        if s is None:
            return False
        s.set_enabled(not s.state["enabled"])
        self.sync()
        return True

    def sens_changed(self, _v=None):
        try:
            v = round(float(self.sens.get()), 2)
        except (tk.TclError, ValueError):
            return
        self.sens_label.config(text="%.1fx" % v)
        self.tool.cfg["ds_sens"] = v
        s = session()
        if s is not None:
            s.mapper.set_sensitivity(v)

    def reverse_changed(self):
        self.tool.cfg["ds_reverse"] = bool(self.reverse.get())
        s = session()
        if s is not None:
            s.mapper.reverse_scroll = bool(self.reverse.get())

    def hotkey_changed(self):
        self.tool.cfg["ds_hotkey"] = self.hotkey.get()
        s = session()
        if s is not None:
            s.set_hotkey(self.hotkey.get())

    def sync(self):
        s = session()
        on = self.is_running()
        self.start_btn.config(text="Stop" if on else "Start")
        if s is not None:
            st = s.state
            self.status.config(text=st["status"], fg="#2e8b57" if on and st["enabled"] else
                               ("#d9534f" if st.get("gone") else "#888888"))
            self.enable_btn.config(state="normal" if on else "disabled",
                                   text="Turn trackpad off" if st["enabled"] else "Turn trackpad on")
        else:
            if not self.status.cget("text"):
                self.status.config(text="Not started.", fg="#888888")
            self.enable_btn.config(state="disabled", text="Turn trackpad off")

    def poll(self):
        if not self.ok():
            return
        self.sync()
        self.later(self.POLL_MS, self.poll)

    def close(self):
        self.tool.save()
        super().close()                                # the session keeps running on purpose


# ============================================================================================ achievements
class AchievementsApp(App):
    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        from toolbox_app import achievements as ach
        self.ach = ach
        self.head = tk.Label(self.frame, text="", font=("Segoe UI", 13, "bold"))
        self.head.pack(pady=(12, 2))
        self.note = tk.Label(self.frame, text="", fg="#888888", wraplength=560, justify="center")
        self.note.pack()
        box = tk.Frame(self.frame)
        box.pack(fill="both", expand=True, padx=8, pady=8)
        self.tree = ttk.Treeview(box, columns=("done", "name", "what", "when"), show="headings", height=14)
        for col, text, w in (("done", "", 36), ("name", "Achievement", 200), ("what", "What to do", 320), ("when", "Earned", 120)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, stretch=(col == "what"))
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.refresh()
        ach.CHANGE_LISTENERS.append(self._changed)           # an achievement earned while the list is open shows at once

    def _changed(self):
        try:
            if self.tree.winfo_exists():
                self.refresh()
        except tk.TclError:
            pass

    def close(self):
        if self._changed in self.ach.CHANGE_LISTENERS:
            self.ach.CHANGE_LISTENERS.remove(self._changed)
        super().close()

    def rows(self):
        inst = self.ach.INSTANCE
        if inst is not None:
            return inst.rows()
        adult = bool(type(self.tool).adult_on())
        return [(t, d, False, None) for _i, t, d in self.ach.everything(None, adult)]

    def refresh(self):
        rows = self.rows()
        got = sum(1 for r in rows if r[2])
        self.head.config(text="%d of %d achievements" % (got, len(rows)))
        self.note.config(text="" if self.ach.enabled() else
                         "Achievements are switched off. Turn on \"super secret setting\" in the Testers window to start "
                         "collecting them.")
        self.tree.delete(*self.tree.get_children())
        for title, desc, earned, when in rows:
            stamp = ""
            if earned and when:
                try:
                    stamp = time.strftime("%Y-%m-%d", time.localtime(float(when)))
                except (TypeError, ValueError, OverflowError, OSError):
                    stamp = ""
            self.tree.insert("", "end", values=("✓" if earned else "", title, desc, stamp))


APPS = {"hacker": HackerApp, "tictactoe": TicTacToeApp, "slots": SlotsApp, "dualsense": DualSenseApp,
        "achievements": AchievementsApp}
