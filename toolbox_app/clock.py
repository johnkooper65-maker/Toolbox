"""The clock in the header (between the version number and the buttons) and the stopwatch window that opens when
you double-click it.  Look of the clock (font, size, bold / italic, colour, seconds, 12 / 24 hour) is kept in the
config under "clock" and changed in Settings > Appearance."""
import time
import tkinter as tk

from toolbox_app import rgbmode
from toolbox_app.core import load_config, save_config

DEFAULTS = {"show": True, "seconds": True, "h24": True, "family": "Segoe UI", "size": 14,
            "bold": False, "italic": False, "color": ""}
SIZE_RANGE = (8, 40)
FONT_CHOICES = ["Segoe UI", "Arial", "Calibri", "Consolas", "Courier New", "Georgia", "Verdana", "Tahoma",
                "Times New Roman", "Trebuchet MS", "Comic Sans MS", "Impact"]
COLORS = {"Auto": "", "White": "#ffffff", "Grey": "#9ca3af", "Blue": "#3b82f6", "Green": "#22c55e",
          "Yellow": "#eab308", "Orange": "#f97316", "Pink": "#ec4899", "Red": "#ef4444"}


def load_cfg():
    """The clock settings with every missing / broken value replaced by its default."""
    raw = load_config().get("clock")
    raw = raw if isinstance(raw, dict) else {}
    cfg = dict(DEFAULTS)
    for key, default in DEFAULTS.items():
        val = raw.get(key, default)
        if isinstance(default, bool):
            cfg[key] = bool(val)
        elif key == "size":
            try:
                cfg[key] = max(SIZE_RANGE[0], min(SIZE_RANGE[1], int(val)))
            except (TypeError, ValueError):
                cfg[key] = default
        elif key == "color":
            if rgbmode.is_rgb(val):
                cfg[key] = rgbmode.RGB              # RGB mode: the clock glides through the rainbow
            else:
                cfg[key] = val.lower() if isinstance(val, str) and len(val) == 7 and val.startswith("#") else ""
        else:
            cfg[key] = val if isinstance(val, str) and val.strip() else default
    return cfg


def save_cfg(**changes):
    cfg = load_cfg()
    cfg.update(changes)
    save_config({"clock": cfg})
    return cfg


def format_time(t, cfg):
    """Text of the clock for the time `t` (a time.struct_time, local time)."""
    if cfg.get("h24", True):
        text = time.strftime("%H:%M", t)
    else:
        hour = t.tm_hour % 12 or 12
        text = f"{hour}:{t.tm_min:02d}"
    if cfg.get("seconds", True):
        text += f":{t.tm_sec:02d}"
    if not cfg.get("h24", True):
        text += " AM" if t.tm_hour < 12 else " PM"
    return text


def font_tuple(cfg):
    style = [s for s, on in (("bold", cfg["bold"]), ("italic", cfg["italic"])) if on]
    return (cfg["family"], cfg["size"], *style)


class ClockLabel(tk.Label):
    """Shows the local time of this computer; a click opens the stopwatch.
    `host` is the widget that is placed in the header (the label itself unless it sits inside a box)."""

    COMPACT_SIZE = 12                           # the clock in the workspace taskbar is a smaller one

    def __init__(self, parent, on_click=None, now=time.localtime, host=None, compact=False):
        super().__init__(parent, text="", anchor="center")
        self.host = host or self
        self.compact = compact
        self.pack_kw = {"side": "left", "expand": True, "padx": 8}
        self._now = now
        self._tick_id = None
        self._shown = None
        self.cfg = load_cfg()
        if on_click:
            self.bind("<Button-1>", lambda e: on_click())
        self.configure(cursor="hand2")
        self.apply_cfg()
        self._tick()

    def apply_cfg(self, cfg=None):
        """Use new settings (font, colour ...). The theme keeps the colour and the text-size setting applies to the font."""
        self.cfg = cfg or load_cfg()
        font = font_tuple(self.cfg)
        if self.compact:
            font = (font[0], min(int(font[1]), self.COMPACT_SIZE), *font[2:])
        self._base_font = font                  # theme._apply_font_scale rescales from this
        rgb = rgbmode.is_rgb(self.cfg["color"])
        self._fg_override = None if rgb else (self.cfg["color"] or None)
        self._rgb_shown = None
        try:
            # a fixed width (a little roomy) so the clock doesn't jiggle while the digits change and the click area
            # stays just slightly bigger than the clock
            self.configure(font=font, width=len(format_time(time.struct_time((2026, 1, 1, 12, 0, 0, 3, 1, 0)),
                                                            self.cfg).replace("1", "0")),
                           padx=4, pady=1)
            if self._fg_override:
                self.configure(fg=self._fg_override)
        except tk.TclError:
            pass
        self._shown = None
        self._update_text()
        self.show(self.cfg["show"])
        self._rgb_stop()
        if rgb:
            self._rgb_loop()

    RGB_TICK_MS = 70

    def _rgb_stop(self):
        job = getattr(self, "_rgb_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        self._rgb_job = None

    def _rgb_loop(self):
        """RGB mode: the digits slide smoothly through the colours of the rainbow."""
        self._rgb_job = None
        try:
            if not self.winfo_exists() or not rgbmode.is_rgb(self.cfg["color"]):
                return
            seen = bool(self.winfo_viewable())            # nothing to do while the window is hidden or minimised
            if seen:
                colour = rgbmode.clock_color(time.time())
                if colour != self._rgb_shown:
                    self._rgb_shown = colour
                    self._fg_override = colour             # so a theme repaint keeps it
                    self.configure(fg=colour)
            self._rgb_job = self.after(self.RGB_TICK_MS if seen else 500, self._rgb_loop)
        except tk.TclError:
            pass

    def show(self, on):
        """Show / hide the clock (it fills the free space of the header between the version and the buttons)."""
        host = self.host
        if on and not host.winfo_manager():
            host.pack(**self.pack_kw)                        # centred in the free space, only as big as the clock
        elif not on and host.winfo_manager():
            host.pack_forget()

    def _update_text(self):
        text = format_time(self._now(), self.cfg)
        if text != self._shown:
            self._shown = text
            try:
                self.configure(text=text)
            except tk.TclError:
                pass

    def _tick(self):
        if not self.winfo_exists():
            return
        self._update_text()
        ms = int(time.time() * 1000) % 1000
        self._tick_id = self.after(max(30, 1000 - ms + 5), self._tick)    # just after each full second

    def destroy(self):
        self._rgb_stop()
        if self._tick_id is not None:
            try:
                self.after_cancel(self._tick_id)
            except tk.TclError:
                pass
        super().destroy()


HINT_TEXT = "click me for a stopwatch"
HINT_UNTIL_OPENS = 1          # the hint goes away as soon as the stopwatch has been opened once


def hint_wanted(opens):
    return int(opens or 0) < HINT_UNTIL_OPENS


class ClockBox(tk.Frame):
    """The clock with a tiny hint under it ("click me for a stopwatch") until the stopwatch has been opened once."""

    def __init__(self, parent, on_click=None, now=time.localtime, compact=False):
        super().__init__(parent)
        self.on_click = on_click
        self.compact = compact
        self.clock = ClockLabel(self, on_click=on_click, now=now, host=self, compact=compact)
        self.clock.pack(fill="x")
        self.hint = tk.Label(self, text=HINT_TEXT, font=("Segoe UI", 7), fg="#666666", anchor="center",
                             cursor="hand2")
        if on_click:
            self.hint.bind("<Button-1>", lambda e: on_click())
        self.refresh_hint()
        self.clock.apply_cfg()                 # packs the box (or not) now that the hint exists

    def repack(self, **kw):
        """Put the box where the caller wants it (the taskbar packs it on the right, tightly)."""
        self.clock.pack_kw = dict(kw)
        if self.winfo_manager():
            self.pack_forget()
        self.clock.show(self.clock.cfg["show"])

    def refresh_hint(self):
        want = hint_wanted(load_config().get("stopwatch_opens", 0)) and not self.compact
        if want and not self.hint.winfo_manager():
            self.hint.pack(fill="x")
        elif not want and self.hint.winfo_manager():
            self.hint.pack_forget()


def count_open():
    """Remember that the stopwatch was opened; returns how many times so far."""
    n = int(load_config().get("stopwatch_opens", 0) or 0) + 1
    save_config({"stopwatch_opens": n})
    return n


# --------------------------------------------------------------------------------------------- stopwatch
def stopwatch_text(seconds):
    seconds = max(0.0, seconds)
    cs = int(seconds * 100) % 100
    s = int(seconds) % 60
    m = int(seconds // 60) % 60
    h = int(seconds // 3600)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}" if h else f"{m:02d}:{s:02d}.{cs:02d}"


class Stopwatch:
    """The counting part (no window): click to start / stop. Starts stopped."""

    def __init__(self, clock=time.perf_counter):
        self._clock = clock
        self._base = 0.0            # seconds counted before the current run
        self._since = None          # when the current run started (None = stopped)

    @property
    def running(self):
        return self._since is not None

    def elapsed(self):
        return self._base + (self._clock() - self._since if self._since is not None else 0.0)

    def toggle(self):
        if self._since is None:
            self._since = self._clock()
        else:
            self._base += self._clock() - self._since
            self._since = None
        return self.running

    def reset(self):
        """Stop and go back to zero."""
        self._base = 0.0
        self._since = None


def is_perfect(seconds):
    """The secret: the stopwatch was stopped on exactly .00 (the hundredths show 00) after at least a second."""
    return seconds >= 1.0 and stopwatch_text(seconds).endswith(".00")


# the looks that the "Perfect timing" secret unlocks: id -> (name, text colour, background)
LOOKS = {"classic": ("Classic", "", ""), "neon": ("Neon", "#39ff14", "#0a0f0a"), "gold": ("Gold", "#ffd700", "#1c1608"),
         "retro": ("Retro", "#ff9f1a", "#1a0f00")}
LOOK_KEY = "stopwatch_look"
DRAWER_H = 44                       # how tall the strip behind the clock is when it has slid out


class StopwatchWindow:
    """A small window with a big counter. Click it (or press Space) to start and stop; close and reopen to reset.
    Hidden behind the clock: Reset and Timestamp buttons slide out when the mouse rests on the window (or press R and T)."""

    def __init__(self, root, apply_theme=None):
        self.root = root
        self.apply_theme = apply_theme
        self.watch = Stopwatch()
        self.stamps = []
        self.win = tk.Toplevel(root)
        self.win.title("Stopwatch")
        self.win.resizable(False, False)
        self.win.transient(root)
        self.face = tk.Label(self.win, text=stopwatch_text(0), font=("Consolas", 40, "bold"), padx=36, pady=18,
                             cursor="hand2")
        self.face.pack()
        self.hint = tk.Label(self.win, text="", font=("Segoe UI", 9), fg="#666666")
        self.hint.pack(pady=(0, 6))
        # the strip that is hidden behind the clock: it has no height until the mouse rests on the window
        self.drawer = tk.Frame(self.win, height=0)
        self.drawer.pack(fill="x")
        self.drawer.pack_propagate(False)
        self.reset_btn = tk.Button(self.drawer, text="Reset", width=10, command=self.reset)
        self.stamp_btn = tk.Button(self.drawer, text="Timestamp", width=10, command=self.stamp)
        self.reset_btn.pack(side="left", padx=(36, 6), pady=6)
        self.stamp_btn.pack(side="right", padx=(6, 36), pady=6)
        self.list = tk.Label(self.win, text="", font=("Consolas", 10), justify="left", anchor="w")
        self.drawer_h = 0
        self._slide = None
        self._leave = None
        self.perfect = False
        self.win.bind("<Button-1>", lambda e: self.click(e))      # the labels pass their clicks on to the window
        self.win.bind("<space>", lambda e: self.toggle())
        self.win.bind("<Escape>", lambda e: self.close())
        self.win.bind("<r>", lambda e: self.reset())
        self.win.bind("<t>", lambda e: self.stamp())
        self.win.bind("<Enter>", lambda e: self.hover(True))
        self.win.bind("<Leave>", lambda e: self.hover(False))
        self.win.bind("<Button-3>", self.right_click)
        self._after = None
        self._refresh()
        self.look(load_config().get(LOOK_KEY, "classic"), save=False)
        if apply_theme:
            apply_theme(self.win)
            self.look(load_config().get(LOOK_KEY, "classic"), save=False)
        self.win.update_idletasks()
        x = root.winfo_rootx() + max(20, (root.winfo_width() - self.win.winfo_reqwidth()) // 2)
        y = root.winfo_rooty() + 60
        self.win.geometry(f"+{x}+{y}")
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.focus_force()

    def alive(self):
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False

    def lift(self):
        if self.alive():
            self.win.deiconify()
            self.win.lift()

    # ---- the counting
    def click(self, event):
        w = event.widget
        while w is not None and w is not self.win:                   # a click on a button is the button's, not the clock's
            if w in (self.reset_btn, self.stamp_btn, self.drawer):
                return
            w = getattr(w, "master", None)
        self.toggle()

    def toggle(self):
        was_running = self.watch.running
        self.watch.toggle()
        if was_running and is_perfect(self.watch.elapsed()):
            self.found_perfect()
        self._refresh()

    def found_perfect(self):
        self.perfect = True
        try:
            from toolbox_app import achievements
            achievements.secret("perfect")
        except Exception:                                            # noqa: BLE001 - a secret must never get in the way
            pass

    def reset(self):
        """Back to zero (the timestamps go too)."""
        self.watch.reset()
        self.stamps = []
        self.show_stamps()
        self._refresh()

    def stamp(self):
        """Write down the time now (the clock keeps running)."""
        t = self.watch.elapsed()
        if t <= 0:
            return None
        prev = self.stamps[-1][1] if self.stamps else 0.0
        self.stamps.append((len(self.stamps) + 1, t, t - prev))
        self.show_stamps()
        return t

    def show_stamps(self):
        if not self.stamps:
            self.list.pack_forget()
            self.win.geometry("")
            return
        rows = ["#%-2d %s   +%s" % (n, stopwatch_text(t), stopwatch_text(d)) for n, t, d in self.stamps[-8:]]
        self.list.config(text="\n".join(rows))
        if not self.list.winfo_ismapped():
            self.list.pack(fill="x", padx=14, pady=(0, 10))
        self.win.geometry("")

    # ---- the strip behind the clock
    def hover(self, inside):
        if self._leave is not None:
            try:
                self.win.after_cancel(self._leave)
            except tk.TclError:
                pass
            self._leave = None
        if inside:
            self.slide(DRAWER_H)
        else:
            self._leave = self.win.after(500, lambda: self.slide(0))

    def slide(self, target):
        """The strip with the buttons slides out from behind the clock (or back)."""
        if not self.alive():
            return
        if self._slide is not None:
            try:
                self.win.after_cancel(self._slide)
            except tk.TclError:
                pass
            self._slide = None
        step = 0.35 * (target - self.drawer_h)
        self.drawer_h = target if abs(target - self.drawer_h) < 2 else self.drawer_h + step
        try:
            self.drawer.config(height=max(0, int(self.drawer_h)))
        except tk.TclError:
            return
        if self.drawer_h != target:
            self._slide = self.win.after(16, self.slide, target)

    # ---- the looks that the secret unlocks
    def looks_open(self):
        try:
            from toolbox_app import achievements
            return "perfect" in achievements.secrets_found()
        except Exception:                                            # noqa: BLE001
            return False

    def right_click(self, event):
        if not self.looks_open():
            return
        m = tk.Menu(self.win, tearoff=0)
        for key, (name, _fg, _bg) in LOOKS.items():
            m.add_command(label=name, command=lambda k=key: self.look(k))
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def look(self, key, save=True):
        if key not in LOOKS or (key != "classic" and not self.looks_open()):
            key = "classic"
        _name, fg, bg = LOOKS[key]
        if not self.alive():
            return
        if fg:
            self.face.config(fg=fg, bg=bg)
        else:
            if self.apply_theme:
                self.apply_theme(self.face)
            else:
                self.face.config(fg="black", bg=self.win.cget("bg"))
        self.look_key = key
        if save:
            save_config({LOOK_KEY: key})

    def _refresh(self):
        if not self.alive():
            return
        self.face.configure(text=stopwatch_text(self.watch.elapsed()))
        if self.watch.running:
            self.hint.configure(text="Running - click to stop")
        elif self.watch.elapsed() > 0:
            self.hint.configure(text="Stopped - click to continue")
        else:
            self.hint.configure(text="Click to start")
        if self._after is not None:
            self.win.after_cancel(self._after)
            self._after = None
        if self.watch.running:
            self._after = self.win.after(30, self._refresh)

    def close(self):
        for job in (self._after, self._slide, self._leave):
            if job is not None:
                try:
                    self.win.after_cancel(job)
                except tk.TclError:
                    pass
        try:
            self.win.destroy()
        except tk.TclError:
            pass
