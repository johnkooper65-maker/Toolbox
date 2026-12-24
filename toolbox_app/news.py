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
    "36.1": (
        "Calculator", "Calculator::dates",
        "Clipper", "Jeopardy",
        "Video trimmer", "Video trimmer::edit",
        "Mic tools", "Mic tools::recorder",
        "Paint", "Paint::extend",
        "Silly", "Silly/aim",
        "SFTP", "SFTP::server",
    ),
    "36.2": (
        "Mini arcade", "Mini arcade/slots",
    ),
    "36.3": (
        "Paint", "Paint::extend",
        "Mini arcade", "Mini arcade/slots",
    ),
}


# key -> what exactly is new there (shown under the usual line when you hover over the star); keep each to one or two short sentences
CHANGES = {
    "Calculator": "New Dates tab: days between two dates, and adding or subtracting days, weeks, months and years. It sits next to the calculator, the unit converter and Distance.",
    "Calculator::calc": "A real calculator: brackets, powers, percent, roots, sin/cos/tan, logs, your own variables and a history.",
    "Calculator::dates": "New: how many days (and months and years) lie between two dates, and the date after adding or subtracting days, weeks, months or years. Business days too.",
    "Calculator::units": "Convert lengths, weights, temperatures, speeds, data sizes, money (48 currencies, works offline) and more.",
    "Calculator::distance": "Open a picture or a map, tell it what one line is worth, then measure distances, areas and angles on it.",
    "Wiki": "New tool: a grid of wikis in a built-in browser, with a bookmark shelf you can arrange by dragging. Add your own wikis.",
    "Clipper": "Keep the last seconds of your screen with a hotkey. Now the hotkey also works in full-screen games, the default is 60 frames a second with choices up to 240, and you can pick which microphone is recorded. Clips play in the Toolbox viewer.",
    "Jeopardy": "Build your own game board and play it with teams. Now: a tidier start screen, buttons to take money away before a clue is revealed, a host window that shows the answer only to the host, and names and amounts that stay inside their boxes.",
    "Video trimmer": "Now called Video tools, with an Edit tab: a video editor with a timeline. Now you can drop files in from Explorer, and portrait videos and phone photos show upright.",
    "Video trimmer::edit": "Drop videos, pictures and sounds in from Explorer. Portrait videos and phone photos show upright in a taller preview, and the timeline scrubs, trims, reorders, zooms and scrolls properly.",
    "Mic tools": "The Recorder has a spectrogram view, punch-in recording and normalize, compress, equalizer and fade effects. The Soundboard now mutes itself with a message when the microphone and speakers start to howl.",
    "Mic tools::recorder": "New: a spectrogram view, punch-in recording (re-record just a selected part), and Normalize, Compressor, Equalizer and Fade in / out effects for every track.",
    "Paint": "Extend canvas no longer makes a blurry mess: the new edges get your picture's own colour, grain and fine detail, and it works offline too.",
    "Paint::extend": "Much sharper: the new edges match the colour of your picture (no pale frame around it any more) and copy real texture from the picture itself instead of a smooth blur. Anime / cartoon still gives flat colours.",
    "Dice & Coin": "New Physical dice tab: real 3D dice that tumble over their edges across a table.",
    "Dice & Coin::physical": "New: throw d4 to d20 and d100 across a table. They tip over their edges, bounce off the walls and you can flick them with the mouse.",
    "Silly": "The aim trainer is now a 2D Aimlabs-style trainer, and the useless button has lots more tricks.",
    "Silly/aim": "New: a 2D aim trainer with Gridshot, Flick and Tracking, presets, and your own size, speed and length.",
    "Silly/useless": "Lots more to find: try keys, the mouse wheel, right-click, different days of the week and keep pressing.",
    "SFTP": "The Local file server now lets people download a whole folder as one ZIP file.",
    "SFTP::server": "New: a folder on the page has a Download as one ZIP file button, and the Local file transfer window has a Download folder button that packs and downloads it without the host doing anything.",
    "Mini arcade": "Four new games (Breakout, Blocks, Flap, Hopper), achievements with medals you can filter by game, and new menu looks.",
    "Mini arcade/slots": "The slot machine grew a lot more: 957 upgrades, 64 crops, 70 fish, 70 trinkets (wear up to 5), 50 blessings, six new Mastery arms, garden Heirlooms, Fish ascensions with Pearls, auto-sellers, a new Arcade (Coin pusher, Plinko, Keno and Mines that play by themselves), a House with bricks and Alpha coins, and a redrawn fishing pond.",
    "Mini arcade/pacman": "From level 3 every level is a new random maze, and the ghosts hunt in different ways and get faster each level.",
    "Mini arcade/cards": "More streak rewards in the Daily challenge (up to a 365 day streak), Reroll dice, new card backs, table colours and trails, and your own card back.",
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


def change_for(key):
    """What is new for this key (a short sentence), or ""."""
    return CHANGES.get(key, "")


def tip_for(key):
    """The hover note of a star: the usual line, then what changed with that thing in particular."""
    v = version_of(key)
    if not v:
        return ""
    text = TIP % pretty(v)
    extra = change_for(key)
    return text + ("\n" + extra if extra else "")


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
            tk.Label(self.win, text=text, bg="#1e293b", fg="#ffffff", font=("Segoe UI", 9), padx=8, pady=4, bd=1, relief="solid", justify="left", wraplength=340).pack()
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
