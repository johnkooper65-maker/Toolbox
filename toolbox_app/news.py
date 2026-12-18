"""The little "new" star: things that are new (or were updated) in a version get a star until they are opened for the first time. So people see what an
update brought without reading the patch notes. No window code except the small helpers at the bottom.

A thing has a key: a tool is its menu id ("Calculator"), one tab of a tool is "<tool id>::<tab id>" ("Calculator::units"), something inside a tool is
"<tool id>/<name>" ("Mini arcade/pacman", "Silly/aim"). NEWS says in which version each key got news; `seen` (config key "news_seen") says what was opened.
A fresh install has nothing to catch up on, so everything starts as seen (init()). Opening a thing (the launcher does that for tools and tabs; the tools for
the things inside them) takes its star away for good."""
import tkinter as tk

from toolbox_app import about
from toolbox_app.core import load_config, save_config

SEEN_KEY = "news_seen"
TIP = "Has been updated in V%s. Take a look and see!"
STAR_FILL, STAR_EDGE = "#2563eb", "#ffffff"

# version -> the keys that are new in it (or got something new)
NEWS = {
    "36.0": (
        "Calculator", "Calculator::calc", "Calculator::units", "Calculator::distance",
        "Wiki", "Clipper", "Jeopardy",
        "Video trimmer", "Video trimmer::edit",
        "Mic tools", "Mic tools::recorder",
        "Paint", "Paint::extend",
        "Dice & Coin", "Dice & Coin::physical",
        "Silly", "Silly/aim", "Silly/useless",
        "Mini arcade", "Mini arcade/pacman",
        "Mini arcade/cards",
    ),
}


def pretty(version):
    """"36.0" -> "36", "36.1" -> "36.1"."""
    v = str(version)
    return v[:-2] if v.endswith(".0") else v


def version_of(key):
    """The newest version in which `key` has news, or None."""
    for v in sorted(NEWS, key=lambda s: [int(x) for x in s.split(".")], reverse=True):
        if key in NEWS[v]:
            return v
    return None


def all_keys():
    return {k for keys in NEWS.values() for k in keys}


def _seen():
    raw = load_config().get(SEEN_KEY)
    return {str(k) for k in raw} if isinstance(raw, list) else set()


def init(fresh=None):
    """Call once at start-up. On a fresh install everything counts as seen; for somebody who updates, all the news is unseen (that is the point)."""
    cfg = load_config()
    if SEEN_KEY in cfg:
        return False
    if fresh is None:
        fresh = not any(cfg.get(k) for k in ("firstrun_done", "keys_prompt_done", "apikeys_done", "intro_done")) and not cfg.get("settings")
    save_config({SEEN_KEY: sorted(_keys_with_version()) if fresh else []})
    return True


def _keys_with_version():
    return {f"{v}:{k}" for v, keys in NEWS.items() for k in keys}


def is_new(key):
    """Has this key news that was not opened yet?"""
    v = version_of(key)
    return v is not None and f"{v}:{key}" not in _seen()


def tip_for(key):
    v = version_of(key)
    return TIP % pretty(v) if v else ""


def mark_seen(key):
    """The thing was opened: its star goes. True when it had one."""
    v = version_of(key)
    if v is None:
        return False
    tag = f"{v}:{key}"
    seen = _seen()
    if tag in seen:
        return False
    seen.add(tag)
    save_config({SEEN_KEY: sorted(seen)})
    return True


def reset():
    """Every star comes back (for testing and the 'show me what is new' wish)."""
    save_config({SEEN_KEY: []})


def current():
    return about.VERSION


# ================================================================ small helpers for windows
class Tip:
    """A hover note for one widget or one canvas item: shows `text` after a short wait."""

    def __init__(self, widget, text_fn, delay=350):
        self.widget, self.text_fn, self.delay = widget, text_fn, delay
        self.job = None
        self.win = None

    def schedule(self, x_root, y_root):
        self.cancel()
        self.job = self.widget.after(self.delay, lambda: self.show(x_root, y_root))

    def show(self, x_root, y_root):
        self.job = None
        text = self.text_fn()
        if not text:
            return
        try:
            self.win = tk.Toplevel(self.widget)
            self.win.overrideredirect(True)
            self.win.attributes("-topmost", True)
            tk.Label(self.win, text=text, bg="#1e293b", fg="#ffffff", font=("Segoe UI", 9), padx=8, pady=4, bd=1, relief="solid").pack()
            self.win.geometry(f"+{int(x_root) + 12}+{int(y_root) + 16}")
        except tk.TclError:
            self.win = None

    def cancel(self):
        if self.job is not None:
            try:
                self.widget.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None


def draw_star(canvas, x, y, size=18, tags=()):
    """A round blue badge with a white star, centred on (x, y) of a canvas. Returns the ids of its parts."""
    r = size / 2
    a = canvas.create_oval(x - r, y - r, x + r, y + r, fill=STAR_FILL, outline=STAR_EDGE, width=1, tags=tags)
    b = canvas.create_text(x, y - size * 0.04, text="\u2605", fill="#ffffff", font=("Segoe UI Symbol", max(7, int(size * 0.55)), "bold"), tags=tags)
    return a, b


def star_on_canvas(canvas, x, y, key, size=18, tags=()):
    """A star for `key` at (x, y) when it has news, with its hover note. Returns the star's tag or None."""
    if not is_new(key):
        return None
    tag = "newstar_%d" % abs(hash((key, x, y)))
    draw_star(canvas, x, y, size, tags=tuple(tags) + (tag,))
    tip = Tip(canvas, lambda k=key: tip_for(k) if is_new(k) else "")
    canvas.tag_bind(tag, "<Enter>", lambda e: tip.schedule(e.x_root, e.y_root))
    canvas.tag_bind(tag, "<Leave>", lambda e: tip.cancel())
    canvas.tag_bind(tag, "<ButtonPress-1>", lambda e: tip.cancel(), add="+")
    return tag
