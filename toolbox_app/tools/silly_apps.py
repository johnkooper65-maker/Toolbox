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

from toolbox_app import access, dpi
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
    CELL = 96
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
        size = dpi.px(self.CELL * 3 + 20)
        self.canvas = tk.Canvas(self.frame, width=size, height=size, highlightthickness=0, cursor="hand2")
        self.canvas.pack(pady=8)
        self.canvas.bind("<Button-1>", self.on_click)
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
        self.side_box.config(state="readonly" if self.vs_computer() else "disabled")
        self.level_box.config(state="readonly" if self.vs_computer() else "disabled")
        self.show_score()
        self.draw()
        self.say_turn()
        if self.vs_computer() and self.turn == self.computer():
            self.later(self.THINK_MS, self.computer_move)

    def say_turn(self):
        if self.over:
            return
        if self.vs_computer():
            self.status.config(text="Your turn (%s)" % self.turn if self.turn == self.human() else "The computer is thinking...")
        else:
            self.status.config(text="%s's turn" % self.turn)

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
        self.score[result] = self.score.get(result, 0) + 1
        if result == "draw":
            self.status.config(text="It's a draw.")
        else:
            for line in sm.LINES:
                if all(self.board[i] == result for i in line):
                    self.win_line = line
                    break
            if self.vs_computer():
                self.status.config(text="You win!" if result == self.human() else "The computer wins.")
            else:
                self.status.config(text="%s wins!" % result)
        self.show_score()

    def draw(self):
        c = self.canvas
        c.delete("all")
        pad, cell = dpi.px(10), dpi.px(self.CELL)
        ink = self.tool.palette().get("fg", "#dddddd") if hasattr(self.tool, "palette") else "#dddddd"
        for k in (1, 2):
            c.create_line(pad + k * cell, pad + 6, pad + k * cell, pad + 3 * cell - 6, fill="#888888", width=3)
            c.create_line(pad + 6, pad + k * cell, pad + 3 * cell - 6, pad + k * cell, fill="#888888", width=3)
        m = cell * 0.24
        for i, v in enumerate(self.board):
            x0, y0 = pad + (i % 3) * cell, pad + (i // 3) * cell
            if v == "X":
                c.create_line(x0 + m, y0 + m, x0 + cell - m, y0 + cell - m, fill="#e8505b", width=8, capstyle="round")
                c.create_line(x0 + cell - m, y0 + m, x0 + m, y0 + cell - m, fill="#e8505b", width=8, capstyle="round")
            elif v == "O":
                c.create_oval(x0 + m, y0 + m, x0 + cell - m, y0 + cell - m, outline="#4aa3ff", width=8)
        if self.win_line:
            a, b = self.win_line[0], self.win_line[2]
            ax, ay = pad + (a % 3 + .5) * cell, pad + (a // 3 + .5) * cell
            bx, by = pad + (b % 3 + .5) * cell, pad + (b // 3 + .5) * cell
            c.create_line(ax, ay, bx, by, fill="#f5c542", width=10, capstyle="round")
        self._ink = ink


# ============================================================================================ slot machine
SYMBOL_NAMES = {"cherry": "Cherry", "lemon": "Lemon", "orange": "Orange", "plum": "Plum", "bell": "Bell", "bar": "BAR",
                "seven": "Seven", "diamond": "Diamond"}


def draw_symbol(c, name, cx, cy, s, tag):
    """One slot symbol, drawn with shapes (so it looks the same on every PC) centred at (cx, cy) in a cell of size s."""
    def oval(x0, y0, x1, y1, **kw):
        c.create_oval(cx + x0 * s, cy + y0 * s, cx + x1 * s, cy + y1 * s, tags=tag, **kw)

    def poly(points, **kw):
        flat = []
        for px, py in points:
            flat += [cx + px * s, cy + py * s]
        c.create_polygon(*flat, tags=tag, **kw)

    if name == "cherry":
        c.create_line(cx - .12 * s, cy + .12 * s, cx + .05 * s, cy - .3 * s, fill="#3b7d23", width=max(2, s * .04), tags=tag)
        c.create_line(cx + .17 * s, cy + .18 * s, cx + .05 * s, cy - .3 * s, fill="#3b7d23", width=max(2, s * .04), tags=tag)
        oval(-.3, -.02, -.02, .26, fill="#d62828", outline="#7a0f0f", width=2)
        oval(.04, .04, .32, .32, fill="#d62828", outline="#7a0f0f", width=2)
        poly([(.05, -.3), (.2, -.36), (.26, -.26), (.12, -.22)], fill="#58a832", outline="#3b7d23")
    elif name == "lemon":
        oval(-.34, -.2, .34, .2, fill="#ffe14d", outline="#b8a000", width=2)
        poly([(.3, -.04), (.42, 0), (.3, .04)], fill="#ffe14d", outline="#b8a000")
        poly([(-.3, -.04), (-.42, 0), (-.3, .04)], fill="#ffe14d", outline="#b8a000")
    elif name == "orange":
        oval(-.28, -.26, .28, .3, fill="#ff8c1a", outline="#a85200", width=2)
        poly([(0, -.26), (.14, -.38), (.2, -.28), (.06, -.22)], fill="#58a832", outline="#3b7d23")
    elif name == "plum":
        oval(-.27, -.22, .27, .32, fill="#7b2d8e", outline="#43104f", width=2)
        oval(-.14, -.1, -.02, .02, fill="#b266c6", outline="")
        c.create_line(cx, cy - .22 * s, cx + .04 * s, cy - .36 * s, fill="#3b7d23", width=max(2, s * .04), tags=tag)
    elif name == "bell":
        oval(-.26, -.32, .26, .12, fill="#f5c542", outline="#9a7400", width=2)
        poly([(-.26, -.08), (.26, -.08), (.36, .2), (-.36, .2)], fill="#f5c542", outline="#9a7400", width=2)
        oval(-.08, .17, .08, .33, fill="#9a7400", outline="")
    elif name == "bar":
        c.create_rectangle(cx - .38 * s, cy - .18 * s, cx + .38 * s, cy + .18 * s, fill="#222222", outline="#aaaaaa", width=2, tags=tag)
        c.create_text(cx, cy, text="BAR", fill="#ffffff", font=("Segoe UI", max(8, int(s * .2)), "bold"), tags=tag)
    elif name == "seven":
        f = ("Segoe UI", max(12, int(s * .62)), "bold")
        c.create_text(cx + 2, cy + 2, text="7", fill="#5a0000", font=f, tags=tag)
        c.create_text(cx, cy, text="7", fill="#ff2a2a", font=f, tags=tag)
    elif name == "diamond":
        poly([(0, -.34), (.3, -.08), (0, .34), (-.3, -.08)], fill="#59d8ff", outline="#0b6b8f", width=2)
        c.create_line(cx - .3 * s, cy - .08 * s, cx + .3 * s, cy - .08 * s, fill="#d9f6ff", tags=tag)
        c.create_line(cx, cy - .34 * s, cx - .1 * s, cy - .08 * s, cx, cy + .34 * s, fill="#d9f6ff", tags=tag)
        c.create_line(cx, cy - .34 * s, cx + .1 * s, cy - .08 * s, cx, cy + .34 * s, fill="#d9f6ff", tags=tag)


LINE_COLORS = ("#f5c542", "#ff6b6b", "#4aa3ff", "#7bd88f", "#c78bff")


class SlotsApp(App):
    """A pretend slot machine: fake credits, five lines, a paytable and reels that spin and slow down one by one."""
    CELL = 84
    REEL_W = 112
    GAP = 14
    FRAME = 16

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.machine = sm.SlotMachine()
        self.machine.load(tool.cfg.get("slots"))
        self.spinning = False
        self.shown_credits = self.machine.credits
        self.offsets = [float(p) for p in self.machine.positions]
        self.anim = None
        self.win_lines = []
        self.flash = 0
        left = tk.Frame(self.frame)
        left.pack(side="left", padx=(6, 12), pady=8)
        self.info = tk.Label(left, text="", font=("Segoe UI", 12, "bold"))
        self.info.pack(anchor="w")
        pad = 14
        self.cw = dpi.px(self.CELL)
        self.rw = dpi.px(self.REEL_W)
        self.gap = dpi.px(self.GAP)
        self.pad = dpi.px(pad)
        width = self.pad * 2 + self.rw * 3 + self.gap * 2
        height = self.pad * 2 + self.cw * 3
        self.canvas = tk.Canvas(left, width=width, height=height, bg="#1a1020", highlightthickness=0)
        self.canvas.pack(pady=6)
        self.msg = tk.Label(left, text="Press SPIN (or Space).", font=("Segoe UI", 11), wraplength=width)
        self.msg.pack(anchor="w", pady=(0, 4))
        row = tk.Frame(left)
        row.pack(fill="x")
        self.spin_btn = tk.Button(row, text="SPIN", width=10, font=("Segoe UI", 12, "bold"), command=self.spin)
        self.spin_btn.pack(side="left")
        self.bet_dn = tk.Button(row, text="Bet -", command=lambda: self.change_bet(-1))
        self.bet_dn.pack(side="left", padx=(10, 2))
        self.bet_up = tk.Button(row, text="Bet +", command=lambda: self.change_bet(1))
        self.bet_up.pack(side="left", padx=2)
        self.max_btn = tk.Button(row, text="Max bet", command=self.max_bet)
        self.max_btn.pack(side="left", padx=2)
        row2 = tk.Frame(left)
        row2.pack(fill="x", pady=(4, 0))
        self.lines_dn = tk.Button(row2, text="Lines -", command=lambda: self.change_lines(-1))
        self.lines_dn.pack(side="left")
        self.lines_up = tk.Button(row2, text="Lines +", command=lambda: self.change_lines(1))
        self.lines_up.pack(side="left", padx=4)
        self.refill_btn = tk.Button(row2, text="Refill credits", command=self.refill, state="disabled")
        self.refill_btn.pack(side="left", padx=10)
        tk.Label(row2, text="Fake money only. Nothing here is real.", fg="#888888").pack(side="left", padx=6)
        right = tk.Frame(self.frame)
        right.pack(side="left", anchor="n", pady=8)
        tk.Label(right, text="Paytable (x bet on a line)", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        table = tk.Frame(right)
        table.pack(anchor="w")
        self._mini = []
        for r, name in enumerate(reversed(sm.SYMBOLS)):
            mini = tk.Canvas(table, width=dpi.px(26), height=dpi.px(24), highlightthickness=0)
            mini.grid(row=r, column=0, pady=1)
            self._mini.append((mini, name))
            tk.Label(table, text="3 x %s = %d" % (SYMBOL_NAMES[name], sm.PAYOUT[name])).grid(row=r, column=1, sticky="w", padx=4)
        tk.Label(right, text="2 cherries on the left = %d" % sm.TWO_CHERRIES, fg="#888888").pack(anchor="w", pady=(4, 0))
        self.stats = tk.Label(right, text="", fg="#888888", justify="left")
        self.stats.pack(anchor="w", pady=(8, 0))
        self._key_ids = []
        top = tool.winfo_toplevel()
        for seq in ("<space>", "<Return>"):
            self._key_ids.append((top, seq, top.bind(seq, self.on_key, add="+")))
        self.draw_minis()
        self.draw_reels(self.offsets)
        self.refresh()

    # ---- keys
    def on_key(self, e=None):
        try:
            focus = self.tool.focus_get()
        except (KeyError, tk.TclError):
            focus = None
        if focus is not None and focus.winfo_class() in ("Entry", "TEntry", "Text", "TCombobox", "Spinbox"):
            return None
        if self.ok() and self.spin():
            return "break"
        return None

    def close(self):
        for top, seq, fid in self._key_ids:
            try:
                top.unbind(seq, fid)
            except tk.TclError:
                pass
        self._key_ids = []
        self.save()
        super().close()

    def save(self):
        self.tool.cfg["slots"] = self.machine.state()
        self.tool.save()

    # ---- drawing
    def draw_minis(self):
        for mini, name in self._mini:
            mini.delete("all")
            draw_symbol(mini, name, dpi.px(13), dpi.px(12), dpi.px(22), "s")

    def reel_x(self, r):
        return self.pad + r * (self.rw + self.gap)

    def draw_reels(self, offsets, lit=()):
        c = self.canvas
        c.delete("all")
        top = self.pad
        for r in range(3):
            x0 = self.reel_x(r)
            c.create_rectangle(x0, top, x0 + self.rw, top + self.cw * 3, fill="#f4efe6", outline="#c9a227", width=3)
            strip = self.machine.strips[r]
            n = len(strip)
            o = offsets[r]
            first = int(math.floor(o)) - 2
            for i in range(first, first + 6):
                y = top + self.cw * 1.5 + (i - o) * self.cw
                if y + self.cw / 2 < top or y - self.cw / 2 > top + self.cw * 3:
                    continue
                draw_symbol(c, strip[i % n], x0 + self.rw / 2, y, self.cw * 0.95, "sym")
            # cover the part of the symbols that left the window
            c.create_rectangle(x0, top - self.cw * 2, x0 + self.rw, top, fill="#1a1020", outline="")
            c.create_rectangle(x0, top + self.cw * 3, x0 + self.rw, top + self.cw * 3 + self.cw * 2, fill="#1a1020", outline="")
            c.create_rectangle(x0, top, x0 + self.rw, top + self.cw * 3, outline="#c9a227", width=3)
        for k in range(self.machine.lines):
            line = sm.PAYLINES[k]
            y = top + self.cw * (line[0] + .5)
            c.create_polygon(self.pad - 12, y - 6, self.pad - 2, y, self.pad - 12, y + 6, fill=LINE_COLORS[k], outline="")
        for n in lit:
            line = sm.PAYLINES[n]
            pts = []
            for r in range(3):
                pts += [self.reel_x(r) + self.rw / 2, top + self.cw * (line[r] + .5)]
            c.create_line(*pts, fill=LINE_COLORS[n], width=6, capstyle="round", joinstyle="round")

    def refresh(self):
        m = self.machine
        self.info.config(text="Credits: %d      Bet per line: %d      Lines: %d      Total bet: %d" % (
            self.shown_credits, m.bet, m.lines, m.total_bet()))
        busy = self.spinning
        self.spin_btn.config(state="disabled" if busy or not m.can_spin() else "normal")
        for b in (self.bet_dn, self.bet_up, self.max_btn, self.lines_dn, self.lines_up):
            b.config(state="disabled" if busy else "normal")
        self.refill_btn.config(state="normal" if not busy and not m.can_spin() else "disabled")
        self.stats.config(text="Spins: %d\nBiggest win: %d\nPlayed: %d\nWon: %d" % (m.spins, m.biggest, m.spent, m.won))

    # ---- buttons
    def change_bet(self, d):
        if self.spinning:
            return False
        self.machine.bet_step(d)
        self.machine.set_bet(self.machine.bet)
        self.draw_reels(self.offsets)
        self.refresh()
        return True

    def max_bet(self):
        if self.spinning:
            return False
        best = sm.BETS[0]
        for b in sm.BETS:
            if b * self.machine.lines <= self.machine.credits:
                best = b
        self.machine.bet = best
        self.refresh()
        return True

    def change_lines(self, d):
        if self.spinning:
            return False
        self.machine.lines = max(1, min(sm.MAX_LINES, self.machine.lines + d))
        self.machine.set_bet(self.machine.bet)
        self.draw_reels(self.offsets)
        self.refresh()
        return True

    def refill(self):
        if self.spinning:
            return False
        self.machine.refill()
        self.shown_credits = self.machine.credits
        self.msg.config(text="Here are some fresh pretend credits.")
        self.refresh()
        self.save()
        return True

    # ---- the spin
    def spin(self):
        if self.spinning or not self.ok():
            return False
        m = self.machine
        if not m.can_spin():
            self.msg.config(text="Not enough credits. Lower the bet or refill.")
            return False
        before = list(m.positions)
        result = m.spin()
        self.spinning = True
        self.win_lines = []
        self.result = result
        self.shown_credits = result["credits"] - result["win"]
        self.msg.config(text="Spinning...")
        calm = access.reduce_motion()
        self.anim = []
        for r in range(3):
            length = len(m.strips[r])
            extra = (before[r] - result["positions"][r]) % length
            loops = 0 if calm else 2 + r
            self.anim.append({"from": float(before[r]), "dist": loops * length + extra,
                              "time": 0.25 + 0.1 * r if calm else 1.1 + 0.55 * r})
        self.t0 = time.perf_counter()
        self.refresh()
        self.later(self.FRAME, self.step)
        return True

    @staticmethod
    def ease(x):
        x = max(0.0, min(1.0, x))
        return 1 - (1 - x) ** 3

    def step(self):
        if not self.ok() or not self.spinning:
            return
        t = time.perf_counter() - self.t0
        done = True
        for r, a in enumerate(self.anim):
            k = self.ease(t / a["time"])
            self.offsets[r] = a["from"] - a["dist"] * k
            if t < a["time"]:
                done = False
        self.draw_reels(self.offsets)
        if done:
            for r in range(3):
                self.offsets[r] = float(self.result["positions"][r])
            self.land()
        else:
            self.later(self.FRAME, self.step)

    def land(self):
        res = self.result
        self.spinning = False
        self.shown_credits = res["credits"]
        self.win_lines = [w[0] for w in res["wins"]]
        self.draw_reels(self.offsets, self.win_lines)
        if res["win"]:
            names = ", ".join("%s" % SYMBOL_NAMES[w[1][0]] for w in res["wins"][:3])
            self.msg.config(text="You won %d!  (%s)" % (res["win"], names))
            if not access.reduce_motion():
                self.flash = 6
                self.later(120, self.blink)
        else:
            self.msg.config(text="No win this time.")
        self.refresh()
        self.save()
        if not self.machine.can_spin():
            self.msg.config(text=self.msg.cget("text") + "  You're out of credits - press Refill.")

    def blink(self):
        if not self.ok() or self.spinning or self.flash <= 0:
            return
        self.flash -= 1
        self.draw_reels(self.offsets, self.win_lines if self.flash % 2 == 0 else ())
        self.later(120, self.blink)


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
