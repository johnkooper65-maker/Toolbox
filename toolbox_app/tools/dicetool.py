"""Dice & Coin: roll one or many dice (d4 to d100, or any number of sides) with a quick tumble animation, and flip
one or more coins. Every roll lands in a little history list next to it."""
import math
import random
import time
import tkinter as tk
from tkinter import ttk

from toolbox_app import access
from toolbox_app import dice_engine as de
from toolbox_app import theme
from toolbox_app.core import BaseTool
from toolbox_app.scroll import install_wheel
from toolbox_app.theme import PALETTES

DIE = 66                    # size of one die face on the canvas
DIE_GAP = 14
COIN = 86
GOLD, GOLD_DARK, GOLD_LIGHT = "#f5c542", "#b8860b", "#ffe28a"
SHAKE = 7                   # the most a die jiggles (pixels) while it is rolling
SETTLE_SHAKE = (4, 3, 2, 1)  # little wobbles after it lands


def shake_offsets(count, amount, rng=random):
    """A small (dx, dy) jiggle for each die; amount 0 means standing still."""
    if amount <= 0:
        return [(0, 0)] * count
    return [(rng.uniform(-amount, amount), rng.uniform(-amount, amount)) for _ in range(count)]


FRAME_DELAYS = (35, 35, 40, 40, 50, 55, 65, 75, 90, 110)      # the tumble slows down like a real roll


class _FaceCanvas(tk.Canvas):
    """A canvas that remembers the palette; the tool paints dice or coins on it. When there are more faces than
    fit (50 dice), it scrolls: mouse wheel, or the scrollbar that appears next to it."""

    def __init__(self, parent, height):
        super().__init__(parent, height=height, bd=0, highlightthickness=0, yscrollincrement=20)
        self.pal = PALETTES["dark"]
        self._own_bg = True
        self.redraw = lambda: None
        self.content_h = 0
        self._sb = None
        self.configure(yscrollcommand=self._on_scroll)

    def attach_scrollbar(self, sb):
        self._sb = sb
        sb.configure(command=self.yview)

    def _on_scroll(self, lo, hi):
        if self._sb is not None:
            self._sb.set(lo, hi)
            if float(lo) <= 0.0 and float(hi) >= 1.0:
                self._sb.pack_forget()
            elif not self._sb.winfo_manager():
                self._sb.pack(side="right", fill="y", before=self)

    def set_content(self, bottom):
        """The faces reach down to `bottom` pixels: let the canvas scroll when that is more than it shows."""
        self.content_h = bottom
        h = max(self.winfo_height(), int(bottom))
        self.configure(scrollregion=(0, 0, max(1, self.winfo_width()), h))
        if bottom <= self.winfo_height():
            self.yview_moveto(0)

    def scroll_by(self, units):
        if self.content_h <= self.winfo_height():
            return False
        self.yview_scroll(units, "units")
        return True

    def recolor(self, pal):
        self.pal = pal
        self.configure(bg=pal["surface"])
        self.redraw()


class DiceTool(BaseTool):
    TITLE = "Dice & Coin"
    TABS = [("dice", "Dice"), ("physical", "Physical dice"), ("coin", "Coin")]
    # Tests (and nothing else) change these:
    animate = True

    def _animating(self):
        return self.animate and not access.reduce_motion()          # Settings > Accessibility: reduced animations
    rng = None

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.pal = None
        self.dice_history, self.coin_history = de.History(), de.History()
        self.sides_var = tk.StringVar(value="6")
        self.count_var = tk.StringVar(value="1")
        self.mod_var = tk.StringVar(value="0")
        self.mode_var = tk.StringVar(value=de.NORMAL)
        self.text_var = tk.StringVar(value="")
        self.coins_var = tk.StringVar(value="1")
        self.heads_total = self.tails_total = 0
        self.busy = False
        self.shake = None             # [(dx, dy)] jiggle of each die while it rolls
        self._settle_token = None
        self.shown_dice = []          # [(value, sides, kept, state)] currently drawn on the dice canvas
        self.shown_coins = []         # [(face, scale, lift)] currently drawn on the coin canvas
        self.last_roll = None
        self.last_flips = []
        self._build_ui()
        self.start_polling()

    # ---------------------------------------------------------------- layout
    def _build_ui(self):
        nb = ttk.Notebook(self.body)
        nb.pack(fill="both", expand=True, padx=10, pady=10)
        dice_tab, coin_tab = tk.Frame(nb), tk.Frame(nb)
        from toolbox_app.tools.dice_physical import PhysicalDice
        nb.add(dice_tab, text="  Dice  ")
        self.phys = PhysicalDice(nb, self)
        nb.add(self.phys, text="  Physical dice  ")
        nb.add(coin_tab, text="  Coin  ")
        self.notebook = nb
        self.register_tabs(nb, [("dice", dice_tab), ("physical", self.phys), ("coin", coin_tab)])
        self._build_dice(dice_tab)
        self._build_coin(coin_tab)

    def _spin(self, parent, var, lo, hi, width=5):
        return tk.Spinbox(parent, from_=lo, to=hi, textvariable=var, width=width, font=("Segoe UI", 11),
                          justify="center")

    def _build_dice(self, tab):
        left = tk.Frame(tab)
        left.pack(side="left", fill="both", expand=True, padx=(12, 6), pady=12)
        tk.Label(left, text="Pick a die", font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
        row = tk.Frame(left)
        row.pack(fill="x", pady=(4, 10))
        self.die_buttons = {}
        for sides in de.PRESET_SIDES:
            b = tk.Button(row, text=f"d{sides}", width=5, font=("Segoe UI", 10, "bold"),
                          command=lambda s=sides: self.pick_sides(s))
            b.pack(side="left", padx=(0, 6))
            self.die_buttons[sides] = b

        opts = tk.Frame(left)
        opts.pack(fill="x", pady=(0, 10))
        tk.Label(opts, text="Dice:").pack(side="left")
        self.count_spin = self._spin(opts, self.count_var, 1, de.MAX_DICE, 4)
        self.count_spin.pack(side="left", padx=(4, 14))
        tk.Label(opts, text="Sides:").pack(side="left")
        self.sides_spin = self._spin(opts, self.sides_var, de.MIN_SIDES, de.MAX_SIDES, 5)
        self.sides_spin.pack(side="left", padx=(4, 14))
        tk.Label(opts, text="Modifier:").pack(side="left")
        self.mod_spin = self._spin(opts, self.mod_var, -de.MAX_MODIFIER, de.MAX_MODIFIER, 5)
        self.mod_spin.pack(side="left", padx=(4, 0))
        for var in (self.sides_var, self.count_var):
            var.trace_add("write", lambda *a: self._on_options_changed())

        self.mode_row = tk.Frame(left)
        self.mode_row.pack(fill="x", pady=(0, 10))
        tk.Label(self.mode_row, text="One die:").pack(side="left")
        self.mode_buttons = []
        for value, label in ((de.NORMAL, "Normal"), (de.ADVANTAGE, "Advantage (best of 2)"),
                             (de.DISADVANTAGE, "Disadvantage (worst of 2)")):
            rb = tk.Radiobutton(self.mode_row, text=label, value=value, variable=self.mode_var)
            rb.pack(side="left", padx=(8, 0))
            self.mode_buttons.append(rb)

        quick = tk.Frame(left)
        quick.pack(fill="x", pady=(0, 10))
        tk.Label(quick, text="Or type a roll:").pack(side="left")
        self.text_entry = tk.Entry(quick, textvariable=self.text_var, width=14, font=("Segoe UI", 11))
        self.text_entry.pack(side="left", padx=6)
        self.text_entry.bind("<Return>", lambda e: self.roll_from_text())
        tk.Label(quick, text="like 2d6+3", font=("Segoe UI", 9)).pack(side="left")

        self.roll_btn = tk.Button(left, text="\U0001F3B2  Roll", font=("Segoe UI", 13, "bold"), pady=6,
                                  command=self.roll_dice)
        self.roll_btn.pack(fill="x", pady=(0, 10))

        dice_box = tk.Frame(left)
        dice_box.pack(fill="both", expand=True)
        self.dice_canvas = _FaceCanvas(dice_box, height=170)
        self.dice_canvas.attach_scrollbar(ttk.Scrollbar(dice_box, orient="vertical"))
        self.dice_canvas.pack(side="left", fill="both", expand=True)
        install_wheel(self.dice_canvas)
        self.dice_canvas.redraw = self._draw_dice
        self.dice_canvas.bind("<Configure>", lambda e: self._draw_dice())
        self.total_label = tk.Label(left, text="", font=("Segoe UI", 22, "bold"), anchor="w")
        self.total_label.pack(fill="x", pady=(10, 0))
        self.detail_label = tk.Label(left, text="Pick a die and press Roll.", font=("Segoe UI", 10), anchor="w",
                                     justify="left", wraplength=520)
        self.detail_label.pack(fill="x")

        right = tk.Frame(tab, width=230)
        right.pack(side="right", fill="y", padx=(6, 12), pady=12)
        right.pack_propagate(False)
        self.dice_log = self._build_log(right, self.dice_history, "Roll history", self.clear_dice_history)
        self._on_options_changed()

    def _build_coin(self, tab):
        left = tk.Frame(tab)
        left.pack(side="left", fill="both", expand=True, padx=(12, 6), pady=12)
        opts = tk.Frame(left)
        opts.pack(fill="x", pady=(0, 10))
        tk.Label(opts, text="Coins:").pack(side="left")
        self.coins_spin = self._spin(opts, self.coins_var, 1, de.MAX_COINS, 4)
        self.coins_spin.pack(side="left", padx=(4, 0))
        self.flip_btn = tk.Button(left, text="\U0001FA99  Flip", font=("Segoe UI", 13, "bold"), pady=6,
                                  command=self.flip_coins)
        self.flip_btn.pack(fill="x", pady=(0, 10))
        coin_box = tk.Frame(left)
        coin_box.pack(fill="both", expand=True)
        self.coin_canvas = _FaceCanvas(coin_box, height=170)
        self.coin_canvas.attach_scrollbar(ttk.Scrollbar(coin_box, orient="vertical"))
        self.coin_canvas.pack(side="left", fill="both", expand=True)
        install_wheel(self.coin_canvas)
        self.coin_canvas.redraw = self._draw_coins
        self.coin_canvas.bind("<Configure>", lambda e: self._draw_coins())
        self.coin_label = tk.Label(left, text="", font=("Segoe UI", 22, "bold"), anchor="w")
        self.coin_label.pack(fill="x", pady=(10, 0))
        self.coin_detail = tk.Label(left, text="Press Flip.", font=("Segoe UI", 10), anchor="w", justify="left",
                                    wraplength=520)
        self.coin_detail.pack(fill="x")
        tally = tk.Frame(left)
        tally.pack(fill="x", pady=(10, 0))
        self.tally_label = tk.Label(tally, text="", font=("Segoe UI", 10, "bold"))
        self.tally_label.pack(side="left")
        tk.Button(tally, text="Reset count", font=("Segoe UI", 9), command=self.reset_tally).pack(side="right")

        right = tk.Frame(tab, width=230)
        right.pack(side="right", fill="y", padx=(6, 12), pady=12)
        right.pack_propagate(False)
        self.coin_log = self._build_log(right, self.coin_history, "Flip history", self.clear_coin_history)
        self._update_tally()

    def _build_log(self, parent, history, title, clear_cmd):
        hdr = tk.Frame(parent)
        hdr.pack(fill="x")
        tk.Label(hdr, text=title, font=("Segoe UI", 10, "bold")).pack(side="left")
        tk.Button(hdr, text="Clear", font=("Segoe UI", 9), command=clear_cmd).pack(side="right")
        box = tk.Listbox(parent, activestyle="none", font=("Segoe UI", 9), exportselection=False)
        box.pack(fill="both", expand=True, pady=(6, 0))
        return box

    # ---------------------------------------------------------------- theme
    def apply_theme_extras(self, pal):
        self.pal = pal
        theme.apply_theme_tree(self, pal)
        self.dice_canvas.recolor(pal)
        self.coin_canvas.recolor(pal)
        self._refresh_die_buttons()
        self.phys.apply_theme(pal)

    def _refresh_die_buttons(self):
        pal = self.pal or PALETTES["dark"]
        try:
            chosen = int(self.sides_var.get())
        except ValueError:
            chosen = None
        for sides, b in self.die_buttons.items():
            on = sides == chosen
            b._base_bg = pal["accent"] if on else pal["button"]
            b._hover_bg = pal["accent_hover"] if on else pal["button_hover"]
            b.configure(bg=b._base_bg, activebackground=b._hover_bg, fg=pal["accent_fg"] if on else pal["fg"],
                        activeforeground=pal["accent_fg"] if on else pal["fg"])

    # ---------------------------------------------------------------- options
    def pick_sides(self, sides):
        self.sides_var.set(str(sides))

    def _on_options_changed(self):
        """Advantage / disadvantage only make sense for one die; the die buttons show which die is chosen."""
        self._refresh_die_buttons()
        single = self.count_var.get().strip() == "1"
        for rb in self.mode_buttons:
            rb.configure(state="normal" if single else "disabled")
        if not single:
            self.mode_var.set(de.NORMAL)

    def _read_options(self):
        """-> (count, sides, modifier) from the boxes, or raises DiceError with a message for the person."""
        try:
            count = int(self.count_var.get())
            sides = int(self.sides_var.get())
            mod = int(self.mod_var.get() or 0)
        except ValueError:
            raise de.DiceError("Dice, sides and modifier must be whole numbers.") from None
        de.check_roll(count, sides, mod)
        return count, sides, mod

    # ---------------------------------------------------------------- rolling dice
    def roll_from_text(self):
        try:
            count, sides, mod = de.parse_notation(self.text_var.get())
        except de.DiceError as e:
            self._say_dice_error(str(e))
            return
        self.count_var.set(str(count))
        self.sides_var.set(str(sides))
        self.mod_var.set(str(mod))
        self.roll_dice()

    def _say_dice_error(self, message):
        self.total_label.configure(text="")
        self.detail_label.configure(text=message)

    def roll_dice(self):
        if self.busy:
            return
        try:
            count, sides, mod = self._read_options()
        except de.DiceError as e:
            self._say_dice_error(str(e))
            return
        mode = self.mode_var.get() if count == 1 else de.NORMAL
        self.dice_canvas.yview_moveto(0)
        result = de.roll(count, sides, mod, mode, rng=self.rng)
        self.last_roll = result
        if not self._animating():
            self._finish_dice(result)
            return
        self.busy = True
        self.roll_btn.configure(state="disabled")
        self.total_label.configure(text="")
        self.detail_label.configure(text="Rolling...")
        self._tumble_dice(result, 0)

    def _tumble_dice(self, result, frame):
        if not self.alive:
            return
        if frame >= len(FRAME_DELAYS):
            self._finish_dice(result)
            return
        shuffle = random.Random()
        self.shown_dice = [(shuffle.randint(1, result.sides), result.sides, True, "rolling") for _ in result.rolls]
        calm = 1 - frame / (len(FRAME_DELAYS) * 1.6)            # the shaking eases off as the dice slow down
        self.shake = shake_offsets(len(self.shown_dice), SHAKE * calm, shuffle)
        self._draw_dice()
        self.after(FRAME_DELAYS[frame], lambda: self._tumble_dice(result, frame + 1))

    def _finish_dice(self, result):
        self.busy = False
        self.roll_btn.configure(state="normal")
        self.shown_dice = []
        for i, value in enumerate(result.rolls):
            state = "normal"
            if result.sides >= 4:
                state = "max" if value == result.sides else "min" if value == 1 else "normal"
            self.shown_dice.append((value, result.sides, i != result.dropped, state))
        self.shake = None
        self._draw_dice()
        if self._animating():
            self._settle_dice(0)
        self.total_label.configure(text=f"Total: {result.total}")
        extra = ""
        if result.sides == 20 and len(result.rolls) - (1 if result.dropped is not None else 0) == 1:
            kept = result.rolls[1 - result.dropped if result.dropped is not None else 0]
            extra = "   Natural 20!" if kept == 20 else "   Natural 1..." if kept == 1 else ""
        detail = result.summary() + extra
        self.detail_label.configure(text=detail)
        self.dice_history.add(result.summary())
        self._fill_log(self.dice_log, self.dice_history)
        self.phys.fill_log()

    def _settle_dice(self, step, token=None):
        """A few small wobbles after the dice land, so they look like they came to rest."""
        if token is None:
            self._settle_token = token = object()
        if not self.alive or token is not self._settle_token or self.busy:
            return
        if step >= len(SETTLE_SHAKE):
            self.shake = None
        else:
            self.shake = shake_offsets(len(self.shown_dice), SETTLE_SHAKE[step])
        self._draw_dice()
        if step < len(SETTLE_SHAKE):
            self.after(45, lambda: self._settle_dice(step + 1, token))

    def _draw_dice(self):
        c = self.dice_canvas
        pal = c.pal
        c.delete("all")
        if not self.shown_dice:
            c.create_text(c.winfo_width() / 2, c.winfo_height() / 2, text="Your dice show up here",
                          fill=pal["muted"], font=("Segoe UI", 11))
            c.set_content(0)
            return
        width = max(c.winfo_width(), DIE + 2 * DIE_GAP)
        per_row = max(1, int((width - DIE_GAP) // (DIE + DIE_GAP)))
        rows = math.ceil(len(self.shown_dice) / per_row)
        top = max(DIE_GAP, (c.winfo_height() - rows * (DIE + DIE_GAP) + DIE_GAP) / 2)
        for i, (value, sides, kept, state) in enumerate(self.shown_dice):
            r, col = divmod(i, per_row)
            n_in_row = min(per_row, len(self.shown_dice) - r * per_row)
            left = (width - (n_in_row * (DIE + DIE_GAP) - DIE_GAP)) / 2 + col * (DIE + DIE_GAP)
            dx, dy = self.shake[i] if self.shake and i < len(self.shake) else (0, 0)
            self._draw_face(c, left + dx, top + r * (DIE + DIE_GAP) + dy, value, sides, kept, state, pal)
        c.set_content(top + rows * (DIE + DIE_GAP))

    def _draw_face(self, c, x, y, value, sides, kept, state, pal):
        edge = {"max": "#22c55e", "min": "#ef4444"}.get(state, pal["border"])
        fill = pal["button"] if kept else pal["surface"]
        text = pal["fg"] if kept else pal["muted"]
        r = 12
        pts = [x + r, y, x + DIE - r, y, x + DIE, y, x + DIE, y + r, x + DIE, y + DIE - r, x + DIE, y + DIE,
               x + DIE - r, y + DIE, x + r, y + DIE, x, y + DIE, x, y + DIE - r, x, y + r, x, y]
        c.create_polygon(pts, smooth=True, fill=fill, outline=edge, width=3 if state in ("max", "min") else 2)
        if sides == 6 and 1 <= value <= 6:
            for col, row in de.pip_positions(value):
                px = x + DIE * (0.25 + 0.25 * col)
                py = y + DIE * (0.25 + 0.25 * row)
                c.create_oval(px - 6, py - 6, px + 6, py + 6, fill=text, outline=text)
        else:
            size = 22 if value < 100 else 18 if value < 1000 else 14
            c.create_text(x + DIE / 2, y + DIE / 2, text=str(value), fill=text, font=("Segoe UI", size, "bold"))
        if not kept:
            c.create_line(x + 10, y + DIE - 10, x + DIE - 10, y + 10, fill=pal["muted"], width=3)

    # ---------------------------------------------------------------- flipping coins
    def flip_coins(self):
        if self.busy:
            return
        try:
            n = int(self.coins_var.get())
            flips = de.flip(n, rng=self.rng)
        except ValueError as e:
            self.coin_label.configure(text="")
            self.coin_detail.configure(text=str(e) if isinstance(e, de.DiceError) else "Coins must be a whole number.")
            return
        self.last_flips = flips
        if not self._animating():
            self._finish_flip(flips)
            return
        self.busy = True
        self.flip_btn.configure(state="disabled")
        self.coin_label.configure(text="")
        self.coin_detail.configure(text="Flipping...")
        shuffle = random.Random()
        # every coin turns over a different number of half-turns that ends on its real face
        turns = [shuffle.randint(5, 9) for _ in flips]
        turns = [t if (t % 2 == 0) == (f == de.HEADS) else t + 1 for t, f in zip(turns, flips)]
        self._spin_coins(flips, turns, time.perf_counter())

    COIN_FLIP_SECONDS = 1.15

    def _spin_coins(self, flips, turns, started):
        """The coins turn for a fixed time (so a slow frame never makes the flip drag); the letter on each coin is
        drawn squashed with it, and the face that shows changes at the moment the coin is edge-on."""
        if not self.alive:
            return
        p = min(1.0, (time.perf_counter() - started) / self.COIN_FLIP_SECONDS)
        if p >= 1.0:
            self._finish_flip(flips)
            return
        eased = 1 - (1 - p) ** 2
        self.shown_coins = []
        for t in turns:
            phase = eased * t * math.pi
            scale = abs(math.cos(phase))
            face = de.HEADS if int((phase + math.pi / 2) // math.pi) % 2 == 0 else de.TAILS
            self.shown_coins.append((face, max(scale, 0.06), math.sin(p * math.pi) * 22))
        self._draw_coins()
        self.after(16, lambda: self._spin_coins(flips, turns, started))

    def _finish_flip(self, flips):
        self.busy = False
        self.flip_btn.configure(state="normal")
        self.shown_coins = [(f, 1.0, 0.0) for f in flips]
        self._draw_coins()
        heads = flips.count(de.HEADS)
        self.heads_total += heads
        self.tails_total += len(flips) - heads
        self.coin_label.configure(text=flips[0] if len(flips) == 1 else f"{heads} heads, {len(flips) - heads} tails")
        self.coin_detail.configure(text=de.coin_summary(flips))
        self.coin_history.add(de.coin_summary(flips))
        self._fill_log(self.coin_log, self.coin_history)
        self._update_tally()

    def _draw_coins(self):
        c = self.coin_canvas
        pal = c.pal
        c.delete("all")
        if not self.shown_coins:
            c.create_text(c.winfo_width() / 2, c.winfo_height() / 2, text="Your coins show up here",
                          fill=pal["muted"], font=("Segoe UI", 11))
            c.set_content(0)
            return
        width = max(c.winfo_width(), COIN + 2 * DIE_GAP)
        per_row = max(1, int((width - DIE_GAP) // (COIN + DIE_GAP)))
        rows = math.ceil(len(self.shown_coins) / per_row)
        top = max(DIE_GAP + 24, (c.winfo_height() - rows * (COIN + DIE_GAP) + DIE_GAP) / 2)
        for i, (face, scale, lift) in enumerate(self.shown_coins):
            r, col = divmod(i, per_row)
            n_in_row = min(per_row, len(self.shown_coins) - r * per_row)
            cx = (width - (n_in_row * (COIN + DIE_GAP) - DIE_GAP)) / 2 + col * (COIN + DIE_GAP) + COIN / 2
            cy = top + r * (COIN + DIE_GAP) + COIN / 2 - lift
            self._draw_coin(c, cx, cy, face, scale)
        c.set_content(top + rows * (COIN + DIE_GAP))

    def _draw_coin(self, c, cx, cy, face, scale):
        rx, ry = COIN / 2 * scale, COIN / 2
        c.create_oval(cx - rx, cy - ry, cx + rx, cy + ry, fill=GOLD, outline=GOLD_DARK, width=3)
        rx2, ry2 = rx * 0.78, ry * 0.78
        if rx2 > 2:
            c.create_oval(cx - rx2, cy - ry2, cx + rx2, cy + ry2, fill=GOLD_LIGHT, outline=GOLD_DARK, width=1)
        self._draw_letter(c, cx, cy, face, scale)

    @staticmethod
    def _letter_boxes(face):
        """The strokes of an H or a T as rectangles (x1, y1, x2, y2) in a box from -1..1 across, -1..1 down. The
        letter is built from shapes, not text, so it can be squashed sideways with the coin as it turns."""
        t = 0.34                                                  # stroke thickness
        if face == de.HEADS:
            return [(-1.0, -1.0, -1.0 + t, 1.0), (1.0 - t, -1.0, 1.0, 1.0), (-1.0, -t / 2, 1.0, t / 2)]
        return [(-1.0, -1.0, 1.0, -1.0 + t), (-t / 2, -1.0, t / 2, 1.0)]

    def _draw_letter(self, c, cx, cy, face, scale):
        half_w, half_h = COIN * 0.19 * scale, COIN * 0.25          # the letter is only as wide as the coin is
        if half_w < 0.8:
            return
        for x1, y1, x2, y2 in self._letter_boxes(face):
            c.create_rectangle(cx + x1 * half_w, cy + y1 * half_h, cx + x2 * half_w, cy + y2 * half_h,
                               fill=GOLD_DARK, outline=GOLD_DARK, width=0)

    def _update_tally(self):
        self.tally_label.configure(text=f"Total so far:  {self.heads_total} heads   {self.tails_total} tails")

    def reset_tally(self):
        self.heads_total = self.tails_total = 0
        self._update_tally()

    # ---------------------------------------------------------------- history
    def _fill_log(self, box, history):
        box.delete(0, "end")
        for item in history.items:
            box.insert("end", item)

    def clear_dice_history(self):
        self.dice_history.clear()
        self._fill_log(self.dice_log, self.dice_history)
        self.phys.fill_log()

    def clear_coin_history(self):
        self.coin_history.clear()
        self._fill_log(self.coin_log, self.coin_history)
