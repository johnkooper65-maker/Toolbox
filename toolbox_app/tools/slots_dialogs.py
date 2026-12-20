"""The windows of the slot machine: the loan (the phone), the settings, and the game-over message."""
import tkinter as tk
from tkinter import messagebox

from toolbox_app import dpi
from toolbox_app import slots_upgrades as su

FONT = "Segoe UI"
BG, FG, DIM, GOLD, RED, GREEN = "#14161e", "#e6e8f0", "#8a90a4", "#ffd86b", "#ff6b6b", "#7dff8a"

# the settings and what they start as (they are kept when the machine is reset)
DEFAULT_SETTINGS = {"calm": False, "noshake": False, "noflash": False, "letters": False, "bignums": False, "speed": "normal", "autorepay": True}
SPEEDS = (("normal", "Normal"), ("fast", "Fast"), ("instant", "Instant"))
SPEED_FACTOR = {"normal": 1.0, "fast": 0.45, "instant": 0.0}


def clean_settings(data):
    out = dict(DEFAULT_SETTINGS)
    if isinstance(data, dict):
        for k, v in DEFAULT_SETTINGS.items():
            if k == "speed":
                if data.get(k) in SPEED_FACTOR:
                    out[k] = data[k]
            elif isinstance(data.get(k), bool):
                out[k] = data[k]
    return out


def _window(app, title, w, h):
    win = tk.Toplevel(app.canvas)
    win.title(title)
    win.configure(bg=BG)
    win.transient(app.canvas.winfo_toplevel())
    win.resizable(False, False)
    ww, hh = dpi.px(w), dpi.px(h)
    try:
        top = app.canvas.winfo_toplevel()
        x = top.winfo_rootx() + max(0, (top.winfo_width() - ww) // 2)
        y = top.winfo_rooty() + max(0, (top.winfo_height() - hh) // 3)
    except tk.TclError:
        x = y = 80
    win.geometry("%dx%d+%d+%d" % (ww, hh, x, y))
    return win


def _label(parent, text, size=10, color=FG, bold=False, **kw):
    return tk.Label(parent, text=text, bg=BG, fg=color, font=(FONT, size, "bold" if bold else "normal"), anchor="w", justify="left", **kw)


def _button(parent, text, command, state="normal", color="#2a3350", width=None):
    return tk.Button(parent, text=text, command=command, state=state, bg=color, fg="#ffffff", activebackground="#3a4670", activeforeground="#ffffff",
                     disabledforeground="#6a6f80", relief="flat", bd=0, padx=12, pady=6, font=(FONT, 10, "bold"), width=width, cursor="hand2")


def n(v):
    v = int(v)
    return format(v, ",") if v < 10 ** 9 else su.short_number(v)


# ------------------------------------------------------------------------------------------------ the loan
class LoanDialog:
    """What the phone opens: the loans on offer, or (with a loan) what is owed and a button to pay it back."""

    def __init__(self, app):
        self.app = app
        self.win = _window(app, "Loan sharks", 470, 420)
        self.body = tk.Frame(self.win, bg=BG)
        self.body.pack(fill="both", expand=True, padx=18, pady=14)
        self.win.bind("<Escape>", lambda e: self.close())
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.build()
        try:
            self.win.grab_set()
        except tk.TclError:
            pass

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self):
        try:
            self.win.grab_release()
            self.win.destroy()
        except tk.TclError:
            pass
        self.app.loan_dialog = None

    def build(self):
        for w in self.body.winfo_children():
            w.destroy()
        m = self.app.machine
        b = self.body
        if m.loan is not None:
            ln = m.loan
            _label(b, "Your loan", 15, GOLD, True).pack(fill="x")
            _label(b, "You borrowed %s credits." % n(ln["taken"]), 10).pack(fill="x", pady=(6, 0))
            _label(b, "You have to pay back %s credits." % n(ln["owed"]), 12, RED, True).pack(fill="x", pady=(8, 0))
            left = ln["left"]
            _label(b, "Spins left: %d of %d" % (left, ln["spins"]), 12, GOLD if left > 8 else RED, True).pack(fill="x", pady=(4, 0))
            bar = tk.Canvas(b, height=dpi.px(14), bg="#0b0d13", highlightthickness=0)
            bar.pack(fill="x", pady=(8, 8))
            bar.update_idletasks()
            wv = max(100, bar.winfo_reqwidth(), dpi.px(430))
            frac = left / float(max(1, ln["spins"]))
            bar.create_rectangle(0, 0, wv * frac, dpi.px(14), fill=GOLD if frac > .3 else RED, outline="")
            can = m.can_repay()
            _label(b, ("You can pay it back right now." if can else "You have %s credits. You need %s." % (n(m.credits), n(ln["owed"]))), 10,
                   GREEN if can else DIM).pack(fill="x", pady=(2, 8))
            _button(b, "Pay back %s now" % n(ln["owed"]), self.repay, "normal" if can else "disabled", "#2d6a3a").pack(fill="x")
            _label(b, "Every spin counts, wins or not. When the spins run out the loan sharks take your slot machine: game over, and all progress is gone.",
                   9, DIM, wraplength=dpi.px(430)).pack(fill="x", pady=(14, 0))
            _button(b, "Close", self.close).pack(side="bottom", anchor="e")
            return
        _label(b, "Ring ring: Big Vinnie's Quick Loans", 15, GOLD, True).pack(fill="x")
        _label(b, "You can't make another bet. Vinnie lends you credits, and he wants them back with interest, within a number of spins. "
                  "Miss the deadline and his people take your slot machine: game over, everything you built is gone.", 10, FG,
               wraplength=dpi.px(430)).pack(fill="x", pady=(6, 10))
        interest = int(round(m.loan_interest() * 100))
        for i, (amount, owed, spins) in enumerate(m.loan_offers()):
            row = tk.Frame(b, bg="#1b1f2c", highlightbackground="#2e3550", highlightthickness=1)
            row.pack(fill="x", pady=4)
            lab = _label(row, "Borrow %s" % n(amount), 12, GREEN, True)
            lab.configure(bg="#1b1f2c")
            lab.pack(side="left", padx=10, pady=8)
            sub = _label(row, "pay back %s  \u00b7  %d spins" % (n(owed), spins), 9, DIM)
            sub.configure(bg="#1b1f2c")
            sub.pack(side="left", padx=4)
            _button(row, "Take it", (lambda k=i: self.take(k)), color="#3a4a8a").pack(side="right", padx=8, pady=6)
        _label(b, "Interest: %d%% (the Friendly banker upgrades lower it and give you more spins)." % interest, 9, DIM,
               wraplength=dpi.px(430)).pack(fill="x", pady=(8, 0))
        _button(b, "No thanks", self.close).pack(side="bottom", anchor="e")

    def take(self, i):
        if self.app.take_loan(i):
            self.close()

    def repay(self):
        if self.app.repay_loan():
            self.close()


# ------------------------------------------------------------------------------------------------ the settings
class SettingsDialog:
    def __init__(self, app):
        self.app = app
        self.win = _window(app, "Slot machine settings", 520, 670)
        self.win.bind("<Escape>", lambda e: self.close())
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        st = app.settings
        outer = tk.Frame(self.win, bg=BG)
        outer.pack(fill="both", expand=True, padx=18, pady=12)
        self.vars = {}

        def section(title):
            _label(outer, title, 12, GOLD, True).pack(fill="x", pady=(10, 2))
            tk.Frame(outer, bg="#2e3550", height=1).pack(fill="x", pady=(0, 4))

        def check(key, text, hint=""):
            var = tk.BooleanVar(value=bool(st[key]))
            self.vars[key] = var
            cb = tk.Checkbutton(outer, text=text, variable=var, command=lambda k=key: self.changed(k), bg=BG, fg=FG, selectcolor="#0b0d13",
                                activebackground=BG, activeforeground=FG, anchor="w", font=(FONT, 10), highlightthickness=0, bd=0)
            cb.pack(fill="x")
            if hint:
                _label(outer, hint, 8, DIM, wraplength=dpi.px(450)).pack(fill="x", padx=(24, 0))
            return cb

        section("Audio")
        self.sound = tk.BooleanVar(value=bool(app.sound_on.get()))
        tk.Checkbutton(outer, text="Sound effects", variable=self.sound, command=self.sound_changed, bg=BG, fg=FG, selectcolor="#0b0d13",
                       activebackground=BG, activeforeground=FG, anchor="w", font=(FONT, 10), highlightthickness=0, bd=0).pack(fill="x")
        vrow = tk.Frame(outer, bg=BG)
        vrow.pack(fill="x", pady=(4, 0))
        _label(vrow, "Volume", 10).pack(side="left")
        self.vol = tk.Scale(vrow, from_=0, to=100, orient="horizontal", showvalue=True, length=dpi.px(260), bg=BG, fg=FG, highlightthickness=0,
                            troughcolor="#0b0d13", command=self.volume_changed)
        self.vol.set(int(app.tool.volume))
        self.vol.pack(side="left", padx=10)
        _button(vrow, "Test", lambda: app.sfx("coin")).pack(side="left")

        section("Accessibility")
        check("calm", "Calm mode (less movement)", "Reels stop quickly, no bouncing, coins or fireworks. (The Toolbox's own 'reduce animations' setting does the same.)")
        check("noshake", "No screen shake")
        check("noflash", "No flashing lights", "Win glows, bulbs and big-win flashes stay steady.")
        check("letters", "Letters on the symbols", "A small letter in the corner of every symbol, for colour blindness.")
        check("bignums", "Bigger numbers", "Credits, bet and win in the hood are drawn larger.")
        srow = tk.Frame(outer, bg=BG)
        srow.pack(fill="x", pady=(6, 0))
        _label(srow, "Spin speed", 10).pack(side="left")
        self.speed = tk.StringVar(value=st["speed"])
        for key, text in SPEEDS:
            tk.Radiobutton(srow, text=text, value=key, variable=self.speed, command=self.speed_changed, bg=BG, fg=FG, selectcolor="#0b0d13",
                           activebackground=BG, activeforeground=FG, font=(FONT, 10), highlightthickness=0, bd=0).pack(side="left", padx=8)

        section("Loans")
        check("autorepay", "Pay loans back by myself", "As soon as you have enough credits the loan is paid back, so you never forget it.")

        section("Start again")
        _label(outer, "Resets the slot machine completely: credits, upgrades, the prestige web, Aether and skins go back to the beginning. "
                      "Your settings, the Toolbox unlocks and the achievements stay.", 9, DIM, wraplength=dpi.px(470)).pack(fill="x")
        _button(outer, "Reset slot machine data...", self.reset, color="#8a2a2a").pack(anchor="w", pady=(8, 0))
        _button(outer, "Close", self.close).pack(side="bottom", anchor="e", pady=(12, 0))

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.app.settings_dialog = None

    def changed(self, key):
        self.app.set_setting(key, bool(self.vars[key].get()))

    def speed_changed(self):
        self.app.set_setting("speed", self.speed.get())

    def sound_changed(self):
        self.app.sound_on.set(bool(self.sound.get()))
        self.app.sound_changed()

    def volume_changed(self, value):
        try:
            self.app.tool.set_volume(value)
        except (tk.TclError, AttributeError):
            pass

    def reset(self):
        if messagebox.askyesno("Reset the slot machine?", "Everything in the slot machine goes back to the beginning:\n\n"
                               "credits, upgrades, prestige, Clover tokens, Aether and skins.\n\nThis cannot be undone. Continue?",
                               icon="warning", default="no", parent=self.win):
            self.close()
            self.app.reset_machine()
