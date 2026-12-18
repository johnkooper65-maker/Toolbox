"""The "Physical dice" tab of Dice & Coin: real 3D dice (d4 to d20 and d100) that are thrown across a table, bounce off the walls and each
other, tumble and come to rest - like the dice in D&D Beyond. The number is rolled fairly first (dice_engine); the physics only decides how the
dice get there (see dice3d_engine). Throw them with the Roll button, or flick them yourself: press on the table, drag and let go."""
import time
import tkinter as tk
from tkinter import ttk

from toolbox_app import access
from toolbox_app import dice3d_engine as d3
from toolbox_app import dice_engine as de
from toolbox_app.core import load_config, save_config

PREFS_KEY = "dice_physical"
UI = "Segoe UI"
DICE_COLORS = {                      # name: (die colour, number colour)
    "Ivory": ("#efe6cf", "#2a2118"), "Crimson": ("#b3202a", "#ffffff"), "Royal blue": ("#2b50b0", "#ffffff"),
    "Obsidian": ("#262a33", "#e8c766"), "Amethyst": ("#6d3fa6", "#ffffff"), "Emerald": ("#1f7d50", "#ffffff"),
}
TABLES = {"Green felt": "#1f5d3a", "Dark wood": "#5f3d22", "Slate": "#2b3340", "Night blue": "#142243", "Burgundy": "#561f2c"}
PICKABLE = (4, 6, 8, 10, 12, 20, 100)
MAX_PHYSICAL = 8                     # dice per throw (a d100 counts as one of them but is two bodies)


class PhysicalDice(tk.Frame):
    """The tab. `host` is the DiceTool (it owns the roll history and the random generator)."""

    def __init__(self, parent, host):
        super().__init__(parent)
        self.host = host
        prefs = load_config().get(PREFS_KEY, {})
        prefs = prefs if isinstance(prefs, dict) else {}
        self.die_color = prefs.get("die") if prefs.get("die") in DICE_COLORS else "Crimson"
        self.table_color = prefs.get("table") if prefs.get("table") in TABLES else "Green felt"
        self.sides_var = tk.StringVar(value="20")
        self.count_var = tk.StringVar(value="1")
        self.mod_var = tk.StringVar(value="0")
        self.mode_var = tk.StringVar(value=de.NORMAL)
        self.text_var = tk.StringVar(value="")
        self.world = d3.World(700, 380, rng=None)
        self.result = None
        self.busy = False
        self.alive = True
        self._last = None
        self._token = None
        self._drag = []
        self.frames_drawn = 0
        self._build()

    # ------------------------------------------------------------ layout
    def _build(self):
        left = tk.Frame(self)
        left.pack(side="left", fill="both", expand=True, padx=(12, 6), pady=12)
        bar = tk.Frame(left)
        bar.pack(fill="x")
        self.die_buttons = {}
        for sides in PICKABLE:
            b = tk.Button(bar, text=f"d{sides}", width=5, font=(UI, 10, "bold"), command=lambda s=sides: self.pick(s))
            b.pack(side="left", padx=(0, 6))
            self.die_buttons[sides] = b
        opts = tk.Frame(left)
        opts.pack(fill="x", pady=(8, 6))
        tk.Label(opts, text="Dice:").pack(side="left")
        self.count_spin = tk.Spinbox(opts, from_=1, to=MAX_PHYSICAL, textvariable=self.count_var, width=3, font=(UI, 11), justify="center")
        self.count_spin.pack(side="left", padx=(4, 14))
        tk.Label(opts, text="Modifier:").pack(side="left")
        self.mod_spin = tk.Spinbox(opts, from_=-de.MAX_MODIFIER, to=de.MAX_MODIFIER, textvariable=self.mod_var, width=5, font=(UI, 11), justify="center")
        self.mod_spin.pack(side="left", padx=(4, 14))
        tk.Label(opts, text="Or type:").pack(side="left")
        self.text_entry = tk.Entry(opts, textvariable=self.text_var, width=10, font=(UI, 11))
        self.text_entry.pack(side="left", padx=(4, 4))
        self.text_entry.bind("<Return>", lambda e: self.roll_from_text())
        tk.Label(opts, text="like 2d6+3", font=(UI, 9)).pack(side="left")
        mode = tk.Frame(left)
        mode.pack(fill="x", pady=(0, 6))
        tk.Label(mode, text="One die:").pack(side="left")
        self.mode_buttons = []
        for value, label in ((de.NORMAL, "Normal"), (de.ADVANTAGE, "Advantage"), (de.DISADVANTAGE, "Disadvantage")):
            rb = tk.Radiobutton(mode, text=label, value=value, variable=self.mode_var)
            rb.pack(side="left", padx=(8, 0))
            self.mode_buttons.append(rb)
        look = tk.Frame(mode)
        look.pack(side="right")
        tk.Label(look, text="Dice:").pack(side="left")
        self.die_menu = ttk.Combobox(look, values=list(DICE_COLORS), width=10, state="readonly")
        self.die_menu.set(self.die_color)
        self.die_menu.pack(side="left", padx=(4, 10))
        self.die_menu.bind("<<ComboboxSelected>>", lambda e: self.set_look(die=self.die_menu.get()))
        tk.Label(look, text="Table:").pack(side="left")
        self.table_menu = ttk.Combobox(look, values=list(TABLES), width=10, state="readonly")
        self.table_menu.set(self.table_color)
        self.table_menu.pack(side="left", padx=(4, 0))
        self.table_menu.bind("<<ComboboxSelected>>", lambda e: self.set_look(table=self.table_menu.get()))
        self.roll_btn = tk.Button(left, text="\U0001F3B2  Throw the dice", font=(UI, 13, "bold"), pady=6, command=self.roll)
        self.roll_btn.pack(fill="x", pady=(0, 8))
        self.arena = tk.Canvas(left, height=300, bd=0, highlightthickness=0, cursor="hand2")
        self.arena._own_bg = True
        self.arena.pack(fill="both", expand=True)
        self.arena.bind("<Configure>", self._resized)
        self.arena.bind("<ButtonPress-1>", self._press)
        self.arena.bind("<B1-Motion>", self._motion)
        self.arena.bind("<ButtonRelease-1>", self._release)
        self.total_label = tk.Label(left, text="", font=(UI, 22, "bold"), anchor="w")
        self.total_label.pack(fill="x", pady=(8, 0))
        self.detail_label = tk.Label(left, text="Pick a die and press the button - or flick the dice across the table yourself.",
                                     font=(UI, 10), anchor="w", justify="left", wraplength=560)
        self.detail_label.pack(fill="x")
        right = tk.Frame(self, width=230)
        right.pack(side="right", fill="y", padx=(6, 12), pady=12)
        right.pack_propagate(False)
        hdr = tk.Frame(right)
        hdr.pack(fill="x")
        tk.Label(hdr, text="Roll history", font=(UI, 10, "bold")).pack(side="left")
        tk.Button(hdr, text="Clear", font=(UI, 9), command=self.host.clear_dice_history).pack(side="right")
        self.log = tk.Listbox(right, activestyle="none", font=(UI, 9), exportselection=False)
        self.log.pack(fill="both", expand=True, pady=(6, 0))
        self.sides_var.trace_add("write", lambda *a: self.refresh_buttons())
        self.refresh_buttons()
        self.fill_log()

    # ------------------------------------------------------------ small things
    def pick(self, sides):
        self.sides_var.set(str(sides))

    def refresh_buttons(self):
        pal = self.host.pal or {}
        try:
            chosen = int(self.sides_var.get())
        except ValueError:
            chosen = None
        for sides, b in self.die_buttons.items():
            on = sides == chosen
            if pal:
                b._base_bg = pal["accent"] if on else pal["button"]
                b._hover_bg = pal["accent_hover"] if on else pal["button_hover"]
                b.configure(bg=b._base_bg, activebackground=b._hover_bg, fg=pal["accent_fg"] if on else pal["fg"],
                            activeforeground=pal["accent_fg"] if on else pal["fg"])
            else:
                b.configure(relief="sunken" if on else "raised")

    def set_look(self, die=None, table=None):
        if die in DICE_COLORS:
            self.die_color = die
        if table in TABLES:
            self.table_color = table
        save_config({PREFS_KEY: {"die": self.die_color, "table": self.table_color}})
        self.die_menu.set(self.die_color)
        self.table_menu.set(self.table_color)
        self.draw()

    def fill_log(self):
        self.host._fill_log(self.log, self.host.dice_history)

    def _read(self):
        try:
            count = int(self.count_var.get())
            sides = int(self.sides_var.get())
            mod = int(self.mod_var.get() or 0)
        except ValueError:
            raise de.DiceError("Type whole numbers for the dice, the sides and the modifier.") from None
        de.check_roll(count, sides, mod)
        if sides not in PICKABLE:
            raise de.DiceError("Physical dice come as d4, d6, d8, d10, d12, d20 and d100 (the Dice tab rolls any number of sides).")
        if count > MAX_PHYSICAL:
            raise de.DiceError("The table fits up to %d dice." % MAX_PHYSICAL)
        return count, sides, mod

    def say(self, total, detail):
        self.total_label.configure(text=total)
        self.detail_label.configure(text=detail)

    # ------------------------------------------------------------ rolling
    def roll_from_text(self):
        try:
            count, sides, mod = de.parse_notation(self.text_var.get())
        except de.DiceError as e:
            self.say("", str(e))
            return
        self.count_var.set(str(count))
        self.sides_var.set(str(sides))
        self.mod_var.set(str(mod))
        self.roll()

    def make_bodies(self, result):
        n = len(result.rolls) * (2 if result.sides == 100 else 1)
        size = max(22.0, 47.0 - 2.4 * max(0, n - 2))
        size *= max(0.65, min(1.25, min(self.world.width, self.world.height) / 330))
        bodies = []
        for i, v in enumerate(result.rolls):
            dropped = i == result.dropped
            if result.sides == 100:
                tens, units = d3.d100_parts(v)
                bodies.append(d3.Body(10, size, tens, "tens", dropped))
                bodies.append(d3.Body(10, size, units, "units", dropped))
            else:
                bodies.append(d3.Body(result.sides, size, v, None, dropped))
        return bodies

    def roll(self, flick=None):
        """Throw the dice. `flick` = (x, y, vx, vy) in table coordinates when the person threw them by hand."""
        if self.busy:
            return None
        try:
            count, sides, mod = self._read()
        except de.DiceError as e:
            self.say("", str(e))
            return None
        mode = self.mode_var.get() if count == 1 else de.NORMAL
        result = de.roll(count, sides, mod, mode, rng=self.host.rng)
        self.result = result
        bodies = self.make_bodies(result)
        if flick is None:
            self.world.throw(bodies)
        else:
            self.world.throw_from(bodies, *flick)
        self._token = token = object()
        if not (self.host.animate and not access.reduce_motion()):
            self.world.run(8.0)                                   # no animation (reduced motion): they just lie there
            self.draw()
            self.finish(result)
            return result
        self.busy = True
        self.roll_btn.configure(state="disabled")
        self.say("", "Rolling...")
        self._last = time.perf_counter()
        self._tick(token)
        return result

    def _tick(self, token):
        if not self.alive or token is not self._token:
            return
        now = time.perf_counter()
        dt, self._last = now - self._last, now
        done = self.world.step(dt)
        self.draw()
        if done:
            self.finish(self.result)
        else:
            self.after(16, lambda: self._tick(token))

    def finish(self, result):
        self.busy = False
        self.roll_btn.configure(state="normal")
        extra = ""
        if result.sides == 20 and len(result.rolls) - (1 if result.dropped is not None else 0) == 1:
            kept = result.rolls[1 - result.dropped if result.dropped is not None else 0]
            extra = "   Natural 20!" if kept == 20 else "   Natural 1..." if kept == 1 else ""
        self.say(f"Total: {result.total}", result.summary() + extra)
        self.host.dice_history.add(result.summary() + "  (physical)")
        self.host._fill_log(self.host.dice_log, self.host.dice_history)
        self.fill_log()
        self.draw()

    # ------------------------------------------------------------ flicking by hand
    def _table_xy(self, event):
        return event.x - self.world.width / 2, self.world.height / 2 - event.y

    def _press(self, event):
        if self.busy:
            return
        self._drag = [(time.perf_counter(), event.x, event.y)]

    def _motion(self, event):
        if self._drag:
            self._drag.append((time.perf_counter(), event.x, event.y))
            del self._drag[:-6]

    def _release(self, event):
        drag, self._drag = self._drag, []
        if self.busy or not drag:
            return
        self._drag = []
        if len(drag) < 2:
            return                                              # a plain click does nothing (the button throws)
        t0, x0, y0 = drag[0]
        t1, x1, y1 = drag[-1]
        dt = max(1e-3, t1 - t0)
        vx, vy = (x1 - x0) / dt, -(y1 - y0) / dt
        speed = (vx * vx + vy * vy) ** 0.5
        if speed < 160:
            return
        k = min(1.0, 1800 / speed)                               # the hardest flick is not faster than the hardest throw
        self.roll(flick=(x1 - self.world.width / 2, self.world.height / 2 - y1, vx * k, vy * k))

    # ------------------------------------------------------------ drawing
    def _resized(self, event=None):
        w, h = max(200, self.arena.winfo_width()), max(140, self.arena.winfo_height())
        self.world.resize(w, h)
        self.draw()

    def apply_theme(self, pal):
        self.refresh_buttons()
        self.draw()

    def draw(self):
        c = self.arena
        w, h = self.world.width, self.world.height
        table = TABLES[self.table_color]
        base, ink = DICE_COLORS[self.die_color]
        c.delete("all")
        c.configure(bg=d3.blend(table, "#000000", 0.45))
        c.create_rectangle(6, 6, w - 6, h - 6, fill=table, outline=d3.blend(table, "#000000", 0.55), width=3)
        c.create_rectangle(14, 14, w - 14, h - 14, outline=d3.blend(table, "#ffffff", 0.12), width=1)
        cx, cy = w / 2, h / 2
        bodies = sorted(self.world.bodies, key=lambda b: b.z)
        for b in bodies:                                           # shadows first
            sx, sy, rx, ry, strength = d3.shadow(b, cx, cy)
            c.create_oval(sx - rx, sy - ry * 0.9, sx + rx, sy + ry * 0.9, fill=d3.blend(table, "#000000", strength), outline="")
        for b in bodies:
            fill = base if not b.dropped else d3.blend(base, "#808080", 0.55)
            text = ink if not b.dropped else d3.blend(ink, "#808080", 0.4)
            for f in d3.project(b, cx, cy):
                lit = d3.blend(d3.blend(fill, "#000000", 0.55), fill, f["shade"])
                pts = [v for p in f["pts"] for v in p]
                c.create_polygon(pts, fill=lit, outline=d3.blend(fill, "#000000", 0.62), width=1.4, joinstyle="round")
                if f.get("corners"):                                  # a d4: the numbers sit by the corners, the top one counts
                    px = max(6, int(f["room"] * 1.0))
                    for cx2, cy2, ang2, txt in f["corners"]:
                        c.create_text(cx2, cy2, text=txt, fill=text, angle=ang2, font=(UI, -px, "bold"))
                elif f["view"] > 0.22:
                    px = max(6, int(f["room"] * 1.05 * max(0.4, f["view"])))
                    label = f["label"]
                    if len(label) > 2:
                        px = int(px * 0.8)
                    c.create_text(f["lx"], f["ly"], text=label, fill=text, angle=f["angle"], font=(UI, -px, "bold"))
        self.frames_drawn += 1

    def destroy(self):
        self.alive = False
        self._token = None
        super().destroy()
