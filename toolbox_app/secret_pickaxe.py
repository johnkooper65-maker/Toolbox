"""A hidden extra on the main menu.

Moving the search bar with Ctrl + drag uncovers a tiny red button under the bar's default place. Pressing it locks the
menu for 30 seconds (only scrolling still works) and drops a small pickaxe, which bounces on the bottom edge. Picking the pickaxe
up swaps the pointer for it; hitting the Minecraft tile with it breaks the menu instead of opening the tool. Behind the
broken menu runs glitchy code and a picture sits behind a computer. Five seconds later a hanging sign drops from the
corner: pressing it puts everything back and hides the red button for good. When the 30 seconds pass without the tile
being broken, the pointer turns back to normal and the red button is gone, as if nothing had happened. Typing RESET into
the admin password prompt brings the red button back."""
import math
import os
import random
import time
import tkinter as tk

from toolbox_app import system
from toolbox_app.core import DATA_DIR

KEY = "secret_pickaxe"           # "" never found | "button" the red button is out | "off" spent (RESET brings it back)
VERSION_KEY = "secret_pickaxe_ver"   # the Toolbox version that last armed the button (a new version arms it again)
HOME_ANCHOR = "b"                # the DEFAULT place of the search bar (bottom middle): the red button always waits under that spot
DONE_KEY = "secret_pickaxe_done"   # "1" once the whole encounter was seen (the sign dropped); "off" alone can also mean it ran out of time
TAG = "pickaxe"
TARGET = "Minecraft Tools"       # id of the tile that can be broken
HITS = 10                        # crack pictures, like the breaking animation in the game
HIT_S = 0.26                     # one swing
SCENE_S = 5.0                    # how long the scene stays before the sign drops
TICK_MS = 40
GRAVITY = 1800.0
REST = 0.38                      # how much speed the pickaxe keeps after a bounce
LOCK_S = 30.0                    # from the red button: the menu is locked this long; no broken tile by then -> all undone
BUTTON_R = 7                     # radius of the red button
LOCK_TAG = "PickaxeLock"         # bindtag that swallows keys and the mouse wheel while the menu is locked
SHARD = 150                      # size of the pieces the menu falls apart into
RAIN_COLS = 22
RAIN_ROWS = 12
GLITCH_EVERY = 4                 # ticks between two glitch pictures
HANDLE = 28.0
GLYPHS = "01ABCDEF{}[]<>/\\|=+*#$%&@;:"
LINES = ("ui.break()", "0xDEADBEEF", "segfault", "NULL deref", "tile.free()", "[ERR] canvas", "while(1);", "ROOT",
         "rm -rf ui/", "stack overflow", "glitch.exe", "??????")
NAME = "Predator"
THANKS = ("Thanks for downloading the toolbox, this is a little passion project of mine "
          "and i appreciate the time for you to find this.")
PFP_NAME = "pfp.png"             # a picture put in the Toolbox data folder is used when the download did not work
DISCORD_ID = "299993050682359818"    # whose picture sits behind the computer: fetched the way the tester list does it


# ---------------------------------------------------------------- pure helpers
def rotate(x, y, deg):
    a = math.radians(deg)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


def pickaxe_shape(angle, scale=1.0):
    """Handle and head of the pickaxe, drawn around its hand (0, 0) and turned `angle` degrees:
    (handle [x0,y0,x1,y1], head [x,y,...], tip (x, y)) where the tip is the point of the left end of the head."""
    l = HANDLE * scale
    head = [(-14, -l + 5), (-9, -l - 2), (0, -l - 5), (9, -l - 2), (14, -l + 5),
            (9, -l), (0, -l - 2), (-9, -l)]
    turned = [rotate(x * scale, y, angle) for x, y in head]
    x1, y1 = rotate(0, -l, angle)
    flat = [v for p in turned for v in p]
    return [0.0, 0.0, x1, y1], flat, turned[0]


def fall_step(y, vy, dt, floor):
    """One step of the falling pickaxe: (y, vy, settled)."""
    vy += GRAVITY * dt
    y += vy * dt
    if y >= floor:
        y = floor
        vy = -vy * REST
        if abs(vy) < 120.0:
            return y, 0.0, True
    return y, vy, False


def crack_segments(seed, w, h, stage):
    """The lines of the crack after `stage` of HITS blows, over a tile of w x h (stage 0 shows nothing)."""
    rng = random.Random(seed)
    cx, cy = w / 2.0, h / 2.0
    segs = []
    for b in range(9):
        a = rng.uniform(0, 2 * math.pi)
        x, y = cx, cy
        for _ in range(4):
            a += rng.uniform(-0.5, 0.5)
            ln = rng.uniform(min(w, h) * 0.12, min(w, h) * 0.26)
            nx = min(max(x + math.cos(a) * ln, 0), w)
            ny = min(max(y + math.sin(a) * ln, 0), h)
            segs.append(((x, y), (nx, ny)))
            x, y = nx, ny
    segs.sort(key=lambda s: (s[0][0] - cx) ** 2 + (s[0][1] - cy) ** 2)
    n = int(len(segs) * max(0, min(stage, HITS)) / HITS)
    return segs[:n]


def shard_cells(w, h, size=SHARD):
    """The pieces the menu falls apart into: (x, y, w, h) boxes covering the width x height area."""
    cols, rows = max(4, round(w / size)), max(3, round(h / size))
    xs = [round(w * i / cols) for i in range(cols + 1)]
    ys = [round(h * j / rows) for j in range(rows + 1)]
    return [(xs[i], ys[j], xs[i + 1] - xs[i], ys[j + 1] - ys[j]) for j in range(rows) for i in range(cols)]


def sign_angle(t):
    """How far the hanging sign leans (degrees) t seconds after it stopped falling."""
    return 22.0 * math.exp(-t / 1.6) * math.cos(2 * math.pi * t / 1.7)


def pfp_path():
    p = os.path.join(DATA_DIR, PFP_NAME)
    return p if os.path.isfile(p) else None


_prefetched = []


def prefetch_avatar():
    """Fetch the Discord picture in the background (the same lookup the tester list uses: the saved bot token if there
    is one, else the public lookup service), once per run."""
    if _prefetched:
        return
    _prefetched.append(True)
    try:
        import queue
        from toolbox_app import avatars
        from toolbox_app.core import load_config
        avatars.refresh_async([DISCORD_ID], avatars.token_or_default(load_config().get("discord_token", "")), queue.Queue())
    except Exception:                                        # noqa: BLE001 - the drawn picture is used instead
        pass


def downloaded_avatar():
    try:
        from toolbox_app import avatars
        path, _fresh = avatars.cached(DISCORD_ID)
        return str(path) if path else None
    except Exception:                                        # noqa: BLE001
        return None


def make_avatar(size):
    """The round picture behind the computer: the downloaded Discord picture, else the picture the person put in the
    data folder, else a simple placeholder drawing. Returns a PIL image or None when Pillow is missing."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    big = size * 3
    img = None
    path = downloaded_avatar() or pfp_path()
    if path:
        try:
            img = Image.open(path).convert("RGBA")
            s = min(img.size)
            img = img.crop(((img.width - s) // 2, (img.height - s) // 2, (img.width + s) // 2, (img.height + s) // 2))
            img = img.resize((big, big))
        except Exception:                                    # noqa: BLE001
            img = None
    if img is None:
        img = Image.new("RGBA", (big, big), "#5865f2")
        d = ImageDraw.Draw(img)
        d.ellipse((big * .33, big * .2, big * .67, big * .54), fill="#e8ebff")
        d.ellipse((big * .17, big * .58, big * .83, big * 1.2), fill="#e8ebff")
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, big - 1, big - 1), fill=255)
    img.putalpha(mask)
    return img.resize((size, size), Image.LANCZOS)


# ---------------------------------------------------------------- the secret
class PickaxeSecret:
    def __init__(self, grid):
        self.grid = grid
        self.c = grid.canvas
        self.mode = "idle"       # idle | falling | resting | armed | breaking | cells | scene | sign
        self.btn = []            # the red button's canvas items
        self.btn_box = None      # where it is, in window coordinates
        self.pk = []             # the pickaxe's two canvas items
        self.photos = []
        self.job = None
        self.t0 = 0.0
        self.last = 0.0
        self.ticks = 0
        self.top = 0.0           # canvasy(0) when the items were placed: the scene follows the menu if it scrolls
        self.fall = {}
        self.deadline = 0.0
        self.hits = 0
        self.seed = 0
        self.tile = None         # canvas box of the tile being broken
        self.chips = []
        self.cells = []
        self.rain = []
        self.glitch = []
        self.sign = {}
        self.hidden_items = {}
        self.locked = False
        self.home = HOME_ANCHOR  # the red button waits under the search bar's default place, wherever the bar is saved now
        self._entry_state = "normal"
        self._hand = False
        self._ptr = None
        self.quiet = False       # the 30 seconds ran out: no button for the rest of this launch
        self._migrate()
        self.c.bind("<Motion>", self._follow, add="+")
        self.c.bind("<Destroy>", lambda e: self._stop(), add="+")
        for seq in ("<Key>", "<KeyRelease>"):                # (the mouse wheel is NOT swallowed: scrolling always works)
            self.c.bind_class(LOCK_TAG, seq, lambda e: "break")
        self.sync()

    # ---- state
    @staticmethod
    def state():
        return str(system.get_setting(KEY, "") or "")

    @staticmethod
    def _migrate():
        """Clients from before the 'done' mark saved "off" also when the 30 seconds ran out. Whoever never saw the whole
        encounter (no done mark) gets the red button back, waiting behind the search bar.
        Every new Toolbox version arms the button again (nobody has to type RESET after an update), and anyone who had
        already moved the bar away from its default place finds the button there at once."""
        if PickaxeSecret.state() == "off" and not system.get_setting(DONE_KEY, ""):
            system.set_setting(KEY, "button")
        try:
            from toolbox_app.about import VERSION
        except Exception:                                    # noqa: BLE001
            return
        if str(system.get_setting(VERSION_KEY, "") or "") != str(VERSION):
            system.set_setting(VERSION_KEY, str(VERSION))
            system.set_setting(KEY, "button")
            system.set_setting(DONE_KEY, "")

    def busy(self):
        """True from the red button until the sign was pressed (or the time ran out): the menu does nothing else."""
        return self.mode != "idle"

    def bar_moved(self, origin=None):
        """The search bar was moved with Ctrl + drag; `origin` is the anchor it was lifted from. The red button stays
        where the bar was when Toolbox opened (it only shows now that the bar is somewhere else)."""
        if self.state() == "":
            system.set_setting(KEY, "button")
        self.sync()

    def reset_code(self):
        """RESET was typed into the admin password prompt."""
        if self.mode in ("idle", "resting"):
            system.set_setting(KEY, "button")
            system.set_setting(DONE_KEY, "")
            self.quiet = False
            self._clear_items()
            self._unlock()
            self.mode = "idle"
            self.sync()

    # ---- the red button
    def _button_centre(self):
        """Middle of the spot the search bar had when Toolbox opened (window coordinates)."""
        anchor = str(self.home or "b")
        try:
            x0, y0, x1, y1 = self.grid._sb_target(anchor, opened=False)
        except Exception:                                    # noqa: BLE001 - an unknown anchor: the usual one
            x0, y0, x1, y1 = self.grid._sb_target("b", opened=False)
        return (x0 + x1) / 2.0, (y0 + y1) / 2.0

    def sync(self):
        """Show, move or hide the red button to match the saved state. It is drawn under the search bar."""
        c = self.c
        want = self.state() == "button" and not self.quiet and self.mode == "idle" and c.winfo_width() >= 40
        if want and (getattr(self.grid, "listing", False) or not getattr(self.grid.host, "search_visible", True)):
            want = False                                     # no search bar, nothing to uncover: the button stays out of sight
        try:
            if not want:
                if self.btn:
                    c.delete("pkbtn")
                    self.btn = []
                self.btn_box = None
                return
            prefetch_avatar()
            cx, cy = self._button_centre()
            r = BUTTON_R
            oy = c.canvasy(0)
            if not self.btn or not c.find_withtag("pkbtn"):
                self.btn = [c.create_oval(0, 0, 1, 1, fill="#e11d2e", outline="#7f0d18", width=2, tags=(TAG, "pkbtn")),
                            c.create_oval(0, 0, 1, 1, fill="#ff8a93", outline="", tags=(TAG, "pkbtn"))]
            c.coords(self.btn[0], cx - r, cy - r + oy, cx + r, cy + r + oy)
            c.coords(self.btn[1], cx - r * .5, cy - r * .55 + oy, cx - r * .05, cy - r * .1 + oy)
            self.btn_box = (cx - r, cy - r, cx + r, cy + r)
            c.tag_raise("pkbtn")
            if c.find_withtag("search"):
                c.tag_raise("search")                        # the bar, when it is back over this spot, covers the button
        except tk.TclError:
            self.btn, self.btn_box = [], None

    def after_redraw(self):
        """The menu was drawn again: put the red button back, and keep the scene clean of the new tiles."""
        if self.mode in ("cells", "scene", "sign"):
            self._hide_grid()
            self.c.tag_raise(TAG)
        else:
            self.sync()

    def _btn_hit(self, x, y):
        b = self.btn_box
        if self.mode != "idle" or not b:
            return False
        if self.grid._sb_hit(x, y):
            return False                                     # the search bar is over it
        return b[0] - 5 <= x <= b[2] + 5 and b[1] - 5 <= y <= b[3] + 5

    # ---- helpers
    def _view(self):
        return self.c.canvasx(0), self.c.canvasy(0)

    def _size(self):
        return max(60, self.c.winfo_width()), max(60, self.c.winfo_height())

    def _stop(self):
        if self.job is not None:
            try:
                self.c.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None

    def _run(self):
        self._stop()
        try:
            self.job = self.c.after(TICK_MS, self._tick)
        except tk.TclError:
            self.job = None

    def _clear_items(self):
        self._stop()
        try:
            self.c.delete(TAG)
            self.c.configure(cursor="")
        except tk.TclError:
            pass
        self.btn, self.btn_box = [], None
        self.pk, self.chips, self.cells, self.rain, self.glitch, self.photos = [], [], [], [], [], []
        self.sign = {}

    def _anchor(self):
        """Keep the items where they are in the window when the menu was scrolled meanwhile."""
        top = self.c.canvasy(0)
        if abs(top - self.top) > 0.5:
            self.c.move(TAG, 0, top - self.top)
            self.top = top

    # ---- the lock: nothing in the menu answers
    def _lock(self):
        if self.locked:
            return
        self.locked = True
        c = self.c
        try:
            entry = self.grid.search_entry
            self._entry_state = str(entry.cget("state"))
            entry.configure(state="disabled")
        except (tk.TclError, AttributeError):
            pass
        try:
            self.grid._set_hover(None)
            self.grid.tip.cancel()
        except (tk.TclError, AttributeError):
            pass
        try:
            c.focus_force()
        except tk.TclError:
            pass
        try:
            self._grab_widget().grab_set()                   # every click in the program goes to the menu (and its scrollbar), which ignore it
        except tk.TclError:
            pass
        tags = c.bindtags()
        if LOCK_TAG not in tags:
            c.bindtags((LOCK_TAG,) + tuple(tags))            # keys and the wheel stop here

    def _grab_widget(self):
        """The widget that holds the grab while the menu is locked: the whole menu (picture area AND scrollbar), so
        scrolling is the one thing that still works and nobody gets stuck behind a part of the menu that went out of view."""
        return self.grid if isinstance(self.grid, tk.Misc) else self.c

    def _unlock(self):
        if not self.locked:
            return
        self.locked = False
        c = self.c
        try:
            self._grab_widget().grab_release()
        except tk.TclError:
            pass
        try:
            c.grab_release()
        except tk.TclError:
            pass
        try:
            c.bindtags(tuple(t for t in c.bindtags() if t != LOCK_TAG))
        except tk.TclError:
            pass
        try:
            self.grid.search_entry.configure(state=self._entry_state or "normal")
        except (tk.TclError, AttributeError):
            pass

    def abort(self):
        """The 30 seconds ran out without the tile being broken: the pointer is normal again and the button is gone for
        now. It is not spent: the next launch has it behind the search bar again."""
        self._clear_items()
        self._unlock()
        self.mode = "idle"
        self.quiet = True
        system.set_setting(KEY, "button")
        self.sync()

    # ---- the pickaxe
    def _make_pickaxe(self):
        self.pk = [self.c.create_line(0, 0, 0, 0, width=4, fill="#8b5a2b", capstyle="round", tags=TAG),
                   self.c.create_polygon(0, 0, 0, 0, 0, 0, fill="#9aa3ad", outline="#2f343a", smooth=False, tags=TAG)]

    def _place(self, x, y, angle, scale=1.0):
        """Draw the pickaxe with its hand at (x, y) in window coordinates."""
        ox, oy = self._view()
        handle, head, _tip = pickaxe_shape(angle, scale)
        self.c.coords(self.pk[0], handle[0] + x + ox, handle[1] + y + oy, handle[2] + x + ox, handle[3] + y + oy)
        self.c.coords(self.pk[1], *[v + (x + ox if i % 2 == 0 else y + oy) for i, v in enumerate(head)])
        self.c.tag_raise(TAG)

    def _place_tip(self, tx, ty, angle):
        """Draw the pickaxe so that the left point of the head is at (tx, ty)."""
        tip = pickaxe_shape(angle)[2]
        self._place(tx - tip[0], ty - tip[1], angle)

    def _drop(self):
        if self.mode != "idle":
            return
        self.mode = "falling"
        w, h = self._size()
        self._clear_items()                                  # the button goes with it
        self._lock()
        self.deadline = time.monotonic() + LOCK_S
        self._make_pickaxe()
        self.top = self.c.canvasy(0)
        self.last = time.perf_counter()
        self.fall = {"x": random.uniform(w * 0.2, w * 0.8), "y": -40.0, "vy": 0.0, "spin": random.choice((-1, 1)) * 540.0,
                     "a": 0.0}
        self._place(self.fall["x"], self.fall["y"], 0.0)
        self._run()

    def _resting_box(self):
        w, h = self._size()
        x = self.fall["x"]
        return x - 36, h - 44, x + 36, h + 4

    def click(self, event):
        """The menu was clicked. Returns True when the menu must not act on the click."""
        if self.mode == "idle":
            if self._btn_hit(event.x, event.y):
                self._drop()
                return True
            return False
        if self.mode == "resting":
            x0, y0, x1, y1 = self._resting_box()
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                self._arm(event.x, event.y)
            return True
        if self.mode == "armed":
            i = self.grid._tile_at(event)
            if i is not None and self._is_target(self.grid.tools[i]):
                self._break(i)
            return True
        if self.mode == "sign" and self._sign_hit(event.x, event.y):
            self.finish()
        return True

    @staticmethod
    def _is_target(entry):
        return entry.get("id", entry.get("name")) == TARGET

    def _arm(self, x, y):
        self.mode = "armed"
        self._ptr = (x, y)
        self._set_cursor()
        self._place_tip(x, y, -35.0)
        self._run()

    def _set_cursor(self):
        try:
            self.c.configure(cursor="none")
        except tk.TclError:
            try:
                self.c.configure(cursor="crosshair")
            except tk.TclError:
                pass

    def _follow(self, event):
        self._ptr = (event.x, event.y)
        if self.mode == "armed":
            self._set_cursor()
            try:
                self._place_tip(event.x, event.y, -35.0)
            except tk.TclError:
                pass
        elif self.mode == "idle" and self.btn_box:
            over = self._btn_hit(event.x, event.y)
            if over != self._hand:
                self._hand = over
                try:
                    self.c.configure(cursor="hand2" if over else "")
                except tk.TclError:
                    pass

    # ---- breaking the tile
    def _break(self, i):
        x1, y1, x2, y2 = self.grid._rects[i]
        self.tile = (x1, y1, x2, y2)
        self.mode = "breaking"
        self.hits = 0
        self.t0 = time.perf_counter()
        self.last = self.t0
        self.seed = random.randrange(1 << 30)
        self.chips = []
        try:
            self.c.configure(cursor="")
        except tk.TclError:
            pass
        self._hide_search(True)
        self._run()

    def _hide_search(self, hide):
        c = self.c
        if hide:
            self.hidden_items = {}
            for it in c.find_withtag("search"):
                self.hidden_items[it] = c.itemcget(it, "state")
                c.itemconfigure(it, state="hidden")
        else:
            for it, st in self.hidden_items.items():
                try:
                    c.itemconfigure(it, state=st or "normal")
                except tk.TclError:
                    pass
            self.hidden_items = {}

    def _hide_grid(self):
        """Everything that is not part of the scene stops being drawn: the scene is all the canvas has to paint."""
        c = self.c
        for it in c.find_all():
            tags = c.gettags(it)
            if TAG not in tags and c.itemcget(it, "state") != "hidden":
                c.itemconfigure(it, state="hidden")

    def _draw_cracks(self):
        c = self.c
        c.delete("pk_crack")
        x1, y1, x2, y2 = self.tile
        segs = crack_segments(self.seed, x2 - x1, y2 - y1, self.hits)
        for (ax, ay), (bx, by) in segs:
            c.create_line(x1 + ax, y1 + ay, x1 + bx, y1 + by, fill="#101010", width=2, tags=(TAG, "pk_crack"))
        c.tag_raise(TAG)

    def _chips_burst(self):
        x1, y1, x2, y2 = self.tile
        colors = ("#6b4a2f", "#3f8f3f", "#7a7a7a", "#8b5a2b")
        for _ in range(5):
            cx, cy = (x1 + x2) / 2 + random.uniform(-10, 10), (y1 + y2) / 2 + random.uniform(-10, 10)
            item = self.c.create_rectangle(cx, cy, cx + 5, cy + 5, fill=random.choice(colors), outline="", tags=TAG)
            self.chips.append({"id": item, "vx": random.uniform(-90, 90), "vy": random.uniform(-220, -60)})

    def _tick_chips(self, dt):
        keep = []
        for ch in self.chips:
            ch["vy"] += GRAVITY * 0.6 * dt
            self.c.move(ch["id"], ch["vx"] * dt, ch["vy"] * dt)
            if self.c.coords(ch["id"])[1] > self.top + self._size()[1] + 20:
                self.c.delete(ch["id"])
            else:
                keep.append(ch)
        self.chips = keep

    # ---- the scene behind the menu
    def _shatter(self):
        """The menu falls apart: a dark backdrop with code rain appears behind the falling pieces."""
        c = self.c
        w, h = self._size()
        ox, oy = self._view()
        self.mode = "cells"
        self.t0 = time.perf_counter()
        self.last = self.t0
        c.delete(TAG)
        self.pk, self.chips = [], []
        self.top = oy
        snap = None
        try:
            from PIL import ImageGrab
            rx, ry = c.winfo_rootx(), c.winfo_rooty()
            snap = ImageGrab.grab(bbox=(rx, ry, rx + w, ry + h))
        except Exception:                                    # noqa: BLE001
            snap = None
        self._build_backdrop(w, h, ox, oy)
        try:
            from PIL import ImageTk
        except ImportError:
            ImageTk = None                                   # noqa: N806
        bg = str(c.cget("bg"))
        bx, by = (self.tile[0] + self.tile[2]) / 2 - ox, (self.tile[1] + self.tile[3]) / 2 - oy
        self.cells = []
        for (cx, cy, cw, ch) in shard_cells(w, h):
            if snap is not None and ImageTk is not None:
                photo = ImageTk.PhotoImage(snap.crop((cx, cy, cx + cw, cy + ch)))
                self.photos.append(photo)
                item = c.create_image(cx + ox, cy + oy, image=photo, anchor="nw", tags=TAG)
            else:
                item = c.create_rectangle(cx + ox, cy + oy, cx + cw + ox, cy + ch + oy, fill=bg, outline="#2a2a2a",
                                          tags=TAG)
            dist = math.hypot(cx + cw / 2 - bx, cy + ch / 2 - by)
            self.cells.append({"id": item, "vx": random.uniform(-60, 60), "vy": 0.0,
                               "delay": dist / 900.0 + random.uniform(0, 0.25), "h": ch})
        for cell in self.cells:
            c.tag_raise(cell["id"])
        self._hide_grid()                                    # the tiles underneath are not drawn any more

    def _rain_text(self):
        return "\n".join(random.choice(GLYPHS) for _ in range(RAIN_ROWS))

    def _build_backdrop(self, w, h, ox, oy):
        c = self.c
        c.create_rectangle(ox, oy, ox + w, oy + h, fill="#03070a", outline="", tags=TAG)
        n = min(RAIN_COLS, max(6, w // 40))
        self.rain = []
        span = RAIN_ROWS * 15
        for k in range(n):
            x = ox + (k + 0.5) * w / n
            item = c.create_text(x, oy, text=self._rain_text(), anchor="n",
                                 fill=random.choice(("#0f6b2f", "#14a145", "#1fd15f")), font=("Consolas", 10), tags=TAG)
            self.rain.append({"id": item, "x": x, "off": random.uniform(-span, h), "sp": random.uniform(60, 160)})
        self._draw_pc(w, h, ox, oy)

    def _draw_pc(self, w, h, ox, oy):
        c = self.c
        cx, cy = ox + w / 2, oy + h / 2
        size = int(min(150, max(70, min(w, h) * 0.26)))
        img = make_avatar(size)
        if img is not None:
            try:
                from PIL import ImageTk
                photo = ImageTk.PhotoImage(img)
                self.photos.append(photo)
                c.create_image(cx, cy - size * 0.55, image=photo, tags=TAG)       # first: the monitor covers its lower half
            except Exception:                                # noqa: BLE001
                img = None
        if img is None:
            c.create_oval(cx - size / 2, cy - size * 1.05, cx + size / 2, cy - size * 0.05, fill="#5865f2",
                          outline="", tags=TAG)
        mw, mh = size * 1.7, size * 1.0
        c.create_rectangle(cx - mw / 2, cy - mh * 0.12, cx + mw / 2, cy - mh * 0.12 + mh, fill="#1b1f27",
                           outline="#4b5563", width=3, tags=TAG)                  # the monitor in front of it
        c.create_rectangle(cx - mw / 2 + 8, cy - mh * 0.12 + 8, cx + mw / 2 - 8, cy - mh * 0.12 + mh - 8,
                           fill="#06222b", outline="", tags=TAG)
        for r in range(5):
            lw = random.uniform(0.3, 0.8) * (mw - 40)
            c.create_line(cx - mw / 2 + 20, cy - mh * 0.12 + 22 + r * mh * 0.14,
                          cx - mw / 2 + 20 + lw, cy - mh * 0.12 + 22 + r * mh * 0.14, fill="#34d399", width=2, tags=TAG)
        base = cy - mh * 0.12 + mh
        c.create_rectangle(cx - 10, base, cx + 10, base + 14, fill="#374151", outline="", tags=TAG)
        c.create_rectangle(cx - 34, base + 14, cx + 34, base + 20, fill="#374151", outline="", tags=TAG)
        c.create_rectangle(cx - mw * 0.95, base + 20, cx + mw * 0.95, base + 28, fill="#5b3a1e", outline="", tags=TAG)
        c.create_rectangle(cx - mw * 0.32, base + 6, cx + mw * 0.12, base + 18, fill="#111827", outline="#4b5563",
                           tags=TAG)                                               # keyboard
        c.create_rectangle(cx + mw * 0.62, base - mh * 0.62, cx + mw * 0.9, base + 20, fill="#1f2937",
                           outline="#4b5563", width=2, tags=TAG)                   # the tower
        c.create_oval(cx + mw * 0.72, base - mh * 0.5, cx + mw * 0.72 + 7, base - mh * 0.5 + 7, fill="#22c55e",
                      outline="", tags=TAG)
        name_y = min(base + 46, oy + h - 70)
        c.create_text(cx, name_y, text=NAME, fill="#e5e7eb", font=("Consolas", 18, "bold"),
                      tags=TAG)                                                    # the name below the desk
        c.create_text(cx, name_y + 20, text=THANKS, fill="#9ca3af", font=("Segoe UI", 10), anchor="n", justify="center",
                      width=int(max(200, min(w - 40, 520))), tags=TAG)             # and a thank-you under the name

    def _tick_rain(self, dt):
        """The code columns glide down (one move each); one of them gets new letters now and then."""
        h = self._size()[1]
        span = RAIN_ROWS * 15
        for col in self.rain:
            col["off"] += col["sp"] * dt
            if col["off"] > h:
                col["off"] = -span
                self.c.itemconfigure(col["id"], text=self._rain_text())
            self.c.coords(col["id"], col["x"], self.top + col["off"])
        if self.rain and self.ticks % 3 == 0:
            self.c.itemconfigure(random.choice(self.rain)["id"], text=self._rain_text())

    def _tick_glitch(self):
        if self.ticks % GLITCH_EVERY:
            return
        c = self.c
        for g in self.glitch:
            c.delete(g)
        self.glitch = []
        w, h = self._size()
        ox, oy = self._view()
        if random.random() < 0.5:
            y = oy + random.uniform(0, h)
            x = ox + random.uniform(0, w * 0.6)
            self.glitch.append(c.create_rectangle(x, y, x + random.uniform(40, w * 0.4), y + random.uniform(2, 9),
                                                   fill=random.choice(("#06b6d4", "#e11d92", "#f8fafc", "#22c55e")),
                                                   outline="", tags=TAG))
        if random.random() < 0.4:
            self.glitch.append(c.create_text(ox + random.uniform(10, w - 100), oy + random.uniform(10, h - 20),
                                             text=random.choice(LINES), fill=random.choice(("#22c55e", "#f87171", "#67e8f9")),
                                             font=("Consolas", random.choice((9, 11, 14))), anchor="w", tags=TAG))

    # ---- the hanging sign
    def _drop_sign(self):
        self.mode = "sign"
        self.t0 = time.perf_counter()
        system.set_setting(KEY, "off")                       # spent: the red button stays away until RESET
        system.set_setting(DONE_KEY, "1")
        try:
            from toolbox_app import achievements
            achievements.secret("pickaxe")                   # the hacker screen was seen to the end
        except Exception:                                    # noqa: BLE001
            pass
        for g in self.glitch:
            self.c.delete(g)
        self.glitch = []
        self.sign = {"phase": "fall", "y": -70.0, "vy": 0.0, "poly": self.c.create_polygon(0, 0, 0, 0, 0, 0, 0, 0, fill="#8b5a2b",
                                                                                        outline="#3b2410", width=2, tags=TAG),
                     "text": self.c.create_text(0, 0, text="Click to reset", fill="#fde68a", font=("Segoe UI", 10, "bold"),
                                                tags=TAG),
                     "chains": [self.c.create_line(0, 0, 0, 0, fill="#9ca3af", width=2, tags=TAG) for _ in range(2)],
                     "arm": self.c.create_rectangle(0, 0, 0, 0, fill="#4b5563", outline="", tags=TAG),
                     "box": (0, 0, 0, 0), "t": 0.0}
        self._place_sign(0.0)

    SIGN_W, SIGN_H, SIGN_X, CHAIN = 128, 40, 14, 46

    def _place_sign(self, angle):
        """The sign hangs from its two chains, which meet at the pivot just below the arm in the corner."""
        s = self.sign
        c = self.c
        ox, oy = self._view()
        px, py = ox + self.SIGN_X + self.SIGN_W / 2, oy + 8 + s["y"]
        c.coords(s["arm"], ox, oy + 2, px + 16, oy + 8)
        half = self.SIGN_W / 2
        corners = [(-half, self.CHAIN), (half, self.CHAIN), (half, self.CHAIN + self.SIGN_H),
                   (-half, self.CHAIN + self.SIGN_H)]
        pts = [(px + x, py + y) for x, y in (rotate(cx, cy, angle) for cx, cy in corners)]
        c.coords(s["poly"], *[v for p in pts for v in p])
        for ch, (x, y) in zip(s["chains"], pts[:2]):
            c.coords(ch, px, py, x, y)
        cx, cy = sum(p[0] for p in pts) / 4, sum(p[1] for p in pts) / 4
        c.coords(s["text"], cx, cy)
        try:
            c.itemconfigure(s["text"], angle=-angle)
        except tk.TclError:
            pass
        s["box"] = (min(p[0] for p in pts) - ox, min(p[1] for p in pts) - oy,
                    max(p[0] for p in pts) - ox, max(p[1] for p in pts) - oy)
        c.tag_raise(TAG)

    def _sign_hit(self, x, y):
        b = self.sign.get("box")
        return bool(b) and b[0] - 4 <= x <= b[2] + 4 and b[1] - 4 <= y <= b[3] + 4

    def finish(self):
        """The sign was pressed: everything goes back."""
        self._clear_items()
        self._hide_search(False)
        self._unlock()
        self.mode = "idle"
        try:
            self.grid.redraw()
        except tk.TclError:
            pass
        self.sync()

    # ---- the loop
    def _tick(self):
        self.job = None
        try:
            self._step()
        except tk.TclError:
            return
        if self.mode != "idle":
            self._run()

    def _step(self):
        now = time.perf_counter()
        dt = min(0.08, max(0.001, now - self.last))
        self.last = now
        self.ticks += 1
        mode = self.mode
        if mode in ("falling", "resting", "armed") and time.monotonic() > self.deadline:
            self.abort()                                     # too slow: it never happened
            return
        if mode in ("breaking", "cells", "scene", "sign"):
            self._anchor()
            for tag in ("search", "plus"):                   # a redraw of the menu may have shown the search box (or the "+" button) again
                for it in self.c.find_withtag(tag):
                    if self.c.itemcget(it, "state") != "hidden":
                        self.c.itemconfigure(it, state="hidden")
        if mode == "resting" and self.pk:
            self._place(self.fall["x"], self.fall["y"], self.fall["a"], 0.8)   # scrolling moves the menu: it stays at the window's bottom edge
        elif mode == "armed" and self.pk and self._ptr:
            self._place_tip(self._ptr[0], self._ptr[1], -35.0)                 # ... and the held pickaxe stays under the pointer
        if mode == "falling":
            f = self.fall
            w, h = self._size()
            f["y"], f["vy"], done = fall_step(f["y"], f["vy"], dt, h - 8)
            f["a"] = f["a"] + f["spin"] * dt if not done else 78.0 * (1 if f["spin"] > 0 else -1)
            f["spin"] *= 0.992
            self._place(f["x"], f["y"], f["a"], 0.8)
            if done:
                self.mode = "resting"
        elif mode == "breaking":
            t = now - self.t0
            cycle = t / HIT_S
            hits = int(cycle)
            if hits > self.hits:
                self.hits = min(hits, HITS)
                self._chips_burst()
                self._draw_cracks()
            f = cycle - int(cycle)
            w_ = 0.5 * (1 - math.cos(2 * math.pi * f))
            ox, oy = self._view()
            cx, cy = (self.tile[0] + self.tile[2]) / 2 - ox, (self.tile[1] + self.tile[3]) / 2 - oy
            if not self.pk:
                self._make_pickaxe()
            self._place_tip(cx + w_ * 30, cy - w_ * 30, -35.0 - 40.0 * w_)
            self._tick_chips(dt)
            if self.hits >= HITS:
                self._shatter()
        elif mode == "cells":
            t = now - self.t0
            keep = []
            h = self._size()[1]
            for cell in self.cells:
                if t < cell["delay"]:
                    keep.append(cell)
                    continue
                cell["vy"] += GRAVITY * dt
                self.c.move(cell["id"], cell["vx"] * dt, cell["vy"] * dt)
                if self.c.coords(cell["id"])[1] > self.top + h + 10:
                    self.c.delete(cell["id"])
                else:
                    keep.append(cell)
            self.cells = keep
            self._tick_rain(dt)
            self._tick_glitch()
            if not self.cells:
                self.mode = "scene"
                self.t0 = now
        elif mode == "scene":
            self._tick_rain(dt)
            self._tick_glitch()
            if now - self.t0 >= SCENE_S:
                self._drop_sign()
        elif mode == "sign":
            s = self.sign
            self._tick_rain(dt)
            self._tick_glitch()
            if s["phase"] == "fall":
                s["vy"] += GRAVITY * 0.5 * dt
                s["y"] += s["vy"] * dt
                if s["y"] >= 0.0:
                    s["y"] = 0.0
                    s["phase"] = "swing"
                    s["t"] = 0.0
                self._place_sign(0.0)
            else:
                s["t"] += dt
                self._place_sign(sign_angle(s["t"]))
