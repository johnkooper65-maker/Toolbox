"""A crack in the matrix. In the hidden apps window (and nowhere else) a small crack sits in a corner. Press it: it cracks the
window more and more with a cracking sound until the window breaks into pieces and falls away. The Toolbox is locked behind a full-window
film of a PC shutting down and starting up again (shutting down, start-up text, the glowing start-up lights, the welcome screen).
When that is over the hammer is unlocked in Silly."""
import math
import random
import time
import tkinter as tk

from toolbox_app import sfx34
from toolbox_app.secret_pickaxe import GRAVITY, shard_cells

SPOT = 64                       # the little crack's square
STAGES = 8                      # how many times it cracks more
STAGE_S = 0.7
FALL_S = 1.7


# ---------------------------------------------------------------- pure helpers
def crack_field(seed, w, h, origin, frac, rays=11):
    """Lines of a crack that spreads from `origin` over a w x h pane: [((x0, y0), (x1, y1))]. frac 0..1 is how far it has got;
    the lines of a smaller frac are always the first lines of a bigger one (the crack only grows)."""
    rng = random.Random(seed)
    ox, oy = origin
    reach = math.hypot(max(ox, w - ox), max(oy, h - oy)) * 1.05
    segs = []
    for r in range(rays):
        a = (2 * math.pi * r / rays) + rng.uniform(-0.25, 0.25)
        x, y, d = ox, oy, 0.0
        while d < reach:
            a += rng.uniform(-0.35, 0.35)
            ln = rng.uniform(reach * 0.04, reach * 0.11)
            nx, ny = x + math.cos(a) * ln, y + math.sin(a) * ln
            segs.append((d / reach, (x, y), (nx, ny)))
            if rng.random() < 0.22:                              # a small branch
                ba = a + rng.choice((-1, 1)) * rng.uniform(0.5, 1.0)
                bl = ln * rng.uniform(0.6, 1.4)
                segs.append(((d + ln) / reach, (nx, ny), (nx + math.cos(ba) * bl, ny + math.sin(ba) * bl)))
            x, y, d = nx, ny, d + ln
    frac = max(0.0, min(1.0, frac))
    return [(a, b) for start, a, b in sorted(segs, key=lambda s: s[0]) if start <= frac]


def spot_lines(seed=1, size=SPOT):
    """The little crack that waits in the corner."""
    return crack_field(seed, size, size, (size * 0.35, size * 0.65), 0.16, rays=5)


# ---------------------------------------------------------------- the crack in the window
class CrackSecret:
    """Lives in one hidden-apps window. `hub` is the launcher's Secrets."""

    def __init__(self, win, hub, rng=random, sound=True):
        self.win, self.hub, self.rng, self.sound = win, hub, rng, sound
        self.seed = rng.randrange(1 << 30)
        self.stage = 0
        self.running = False
        self.spot = None
        self.glass = None
        self.photo = None
        self.cells = []
        self.job = None
        if hub.on("secret_hammer") and not hub.again("matrix"):
            return                                                # already found: the window is just a window
        pal = win.host.pal
        self.spot = tk.Canvas(win, width=SPOT, height=SPOT, bg=pal["bg"], highlightthickness=0, bd=0, cursor="hand2")
        self.spot.place(relx=1.0, rely=1.0, anchor="se", x=-8, y=-6)
        for (a, b) in spot_lines(1):
            self.spot.create_line(a[0], a[1], b[0], b[1], fill="#101010", width=2)
            self.spot.create_line(a[0] + 1, a[1] + 1, b[0] + 1, b[1] + 1, fill="#c8d0d8", width=1)
        self.spot.bind("<Button-1>", self.press)

    # ---- pressed: the window starts to crack
    def press(self, _event=None):
        if self.running:
            return False
        self.running = True
        self.hub.busy_flag = True
        win = self.win
        try:
            win.grab_set()                                        # nothing else in the Toolbox answers now
        except tk.TclError:
            pass
        win.update_idletasks()
        w, h = win.winfo_width(), win.winfo_height()
        self.w, self.h = w, h
        ox = self.spot.winfo_x() + SPOT * 0.35
        oy = self.spot.winfo_y() + SPOT * 0.65
        self.origin = (ox, oy)
        snap = None
        try:
            from PIL import ImageGrab
            rx, ry = win.winfo_rootx(), win.winfo_rooty()
            snap = ImageGrab.grab(bbox=(rx, ry, rx + w, ry + h))
        except Exception:                                         # noqa: BLE001 - no screen grab: a plain pane
            snap = None
        self.snap = snap
        self.glass = tk.Canvas(win, width=w, height=h, bg=win.host.pal["bg"], highlightthickness=0, bd=0)
        self.glass.place(x=0, y=0, relwidth=1, relheight=1)
        if snap is not None:
            try:
                from PIL import ImageTk
                self.photo = ImageTk.PhotoImage(snap)
                self.glass.create_image(0, 0, image=self.photo, anchor="nw")
            except Exception:                                     # noqa: BLE001
                self.photo = None
        self.spot.destroy()
        self.spot = None
        self.t0 = time.perf_counter()
        self.stage = 0
        self._crack_more()
        return True

    def _crack_more(self):
        self.job = None
        if not self.win.winfo_exists():
            return
        self.stage += 1
        frac = self.stage / STAGES
        c = self.glass
        c.delete("crack")
        for a, b in crack_field(self.seed, self.w, self.h, self.origin, frac):
            c.create_line(a[0], a[1], b[0], b[1], fill="#0b0b0b", width=2, tags="crack")
            c.create_line(a[0] + 1, a[1] + 1, b[0] + 1, b[1] + 1, fill="#e6eef5", width=1, tags="crack")
        if self.sound:
            sfx34.play(sfx34.crack(self.stage))
        if self.stage >= STAGES:
            self.job = self.win.after(int(STAGE_S * 1000 * 0.8), self.shatter)
        else:
            self.job = self.win.after(int(STAGE_S * 1000), self._crack_more)

    # ---- the window falls apart
    def shatter(self):
        self.job = None
        c, w, h = self.glass, self.w, self.h
        if self.sound:
            sfx34.play(sfx34.glass_break())
        c.delete("all")
        c.configure(bg="#02060a")
        self.cells = []
        ox, oy = self.origin
        for (cx, cy, cw, ch) in shard_cells(w, h, 90):
            if self.snap is not None:
                try:
                    from PIL import ImageTk
                    ph = ImageTk.PhotoImage(self.snap.crop((cx, cy, cx + cw, cy + ch)))
                    item = c.create_image(cx, cy, image=ph, anchor="nw")
                except Exception:                                 # noqa: BLE001
                    ph, item = None, c.create_rectangle(cx, cy, cx + cw, cy + ch, fill="#44505c", outline="#10161c")
            else:
                ph, item = None, c.create_rectangle(cx, cy, cx + cw, cy + ch, fill="#44505c", outline="#10161c")
            dist = math.hypot(cx + cw / 2 - ox, cy + ch / 2 - oy)
            self.cells.append({"id": item, "ph": ph, "vx": (cx + cw / 2 - ox) / 6.0 + self.rng.uniform(-30, 30), "vy": self.rng.uniform(-120, -20),
                               "delay": dist / 1100.0 + self.rng.uniform(0, 0.2)})
        self.t0 = self.last = time.perf_counter()
        self._fall()

    def _fall(self):
        self.job = None
        if not self.win.winfo_exists():
            return
        now = time.perf_counter()
        dt, self.last = min(0.06, now - self.last), now
        t = now - self.t0
        for cell in self.cells:
            if t < cell["delay"]:
                continue
            cell["vy"] += GRAVITY * dt
            self.glass.move(cell["id"], cell["vx"] * dt, cell["vy"] * dt)
        if t >= FALL_S:
            self.finish()
            return
        self.job = self.win.after(16, self._fall)

    def finish(self):
        """Everything fell: the window closes and the Toolbox goes to sleep behind the film."""
        hub = self.hub
        win = self.win
        try:
            win.grab_release()
        except tk.TclError:
            pass
        try:
            win.close()
        except tk.TclError:
            pass
        hub.start_reboot()


# ---------------------------------------------------------------- the film of a PC restarting
HANG_S, SHUTDOWN_S, BLACK_S, POST_S, BOOT_S, WELCOME_S = 3.0, 2.8, 1.0, 3.2, 4.6, 3.0
TOTAL_S = HANG_S + SHUTDOWN_S + BLACK_S + POST_S + BOOT_S + WELCOME_S
POST_LINES = ("Predator BIOS v34.2   (C) Pred Systems",
              "CPU: Toolbox Core  3.40 GHz   Cores: 8",
              "Memory test: 16384K OK",
              "Detecting drives ... Disk 0: TOOLBOX-SSD  1TB",
              "Detecting keyboard ... OK     Detecting mouse ... OK",
              "Checking the glass ... 1 crack found, ignoring",
              "Booting from disk ...")
LIGHTS = ("#ff5a28", "#7ed321", "#2c8cff", "#ffd400")


def phase(t):
    """(name, progress 0..1) of the film at t seconds."""
    edges = (("hang", HANG_S), ("shutdown", SHUTDOWN_S), ("black", BLACK_S), ("post", POST_S), ("boot", BOOT_S), ("welcome", WELCOME_S))
    acc = 0.0
    for name, length in edges:
        if t < acc + length:
            return name, (t - acc) / length
        acc += length
    return "done", 1.0


def post_lines_shown(p):
    """How many lines of the start-up text are on screen at progress p of that phase."""
    return min(len(POST_LINES), int(p * (len(POST_LINES) + 1.5)) + 1)


def light_positions(p, cx, cy, radius):
    """The four start-up lights at progress p of the boot phase: they circle in from far away and come together in the middle."""
    out = []
    for i in range(4):
        a = p * 5.2 * math.pi + i * math.pi / 2
        r = radius * (1 - min(1.0, p * 1.25)) ** 1.6
        out.append((cx + math.cos(a) * r, cy + math.sin(a) * r * 0.7))
    return out


class RebootFilm:
    """A borderless window over the whole Toolbox window that plays the film. Nothing underneath can be used meanwhile."""

    def __init__(self, app, on_done, sound=True):
        self.app, self.on_done, self.sound = app, on_done, sound
        self.done = False
        root = app.root
        root.update_idletasks()
        self.w, self.h = max(320, root.winfo_width()), max(240, root.winfo_height())
        self.top = tk.Toplevel(root)
        self.top.overrideredirect(True)
        try:
            self.top.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.snap = self.photo = None
        try:                                                      # the window as it was: it freezes (Not Responding) before it shuts down
            from PIL import ImageGrab, ImageTk
            rx, ry = root.winfo_rootx(), root.winfo_rooty()
            self.snap = ImageGrab.grab(bbox=(rx, ry, rx + self.w, ry + self.h))
        except Exception:                                         # noqa: BLE001
            self.snap = None
        self.old_title = ""
        try:
            self.old_title = root.title()
            root.title(self.old_title + " (Not Responding)")
        except tk.TclError:
            pass
        self.top.geometry(f"{self.w}x{self.h}+{root.winfo_rootx()}+{root.winfo_rooty()}")
        self.c = tk.Canvas(self.top, width=self.w, height=self.h, bg="#f0f0f0", highlightthickness=0, cursor="watch")
        if self.snap is not None:
            try:
                from PIL import ImageTk
                self.photo = ImageTk.PhotoImage(self.snap)
            except Exception:                                     # noqa: BLE001
                self.photo = None
        self.c.pack()
        for seq in ("<Key>", "<Button>"):
            self.top.bind(seq, lambda e: "break")
        try:
            self.top.grab_set()
            self.top.focus_force()
        except tk.TclError:
            pass
        self.titled = True
        self.t0 = time.perf_counter()
        self.played = set()
        self.job = None
        self._tick()

    def _tick(self):
        self.job = None
        if self.done:
            return
        t = time.perf_counter() - self.t0
        try:
            name, p = phase(t)
            if name == "done":
                self.finish()
                return
            self.draw(name, p, t)
        except tk.TclError:
            self.finish()
            return
        self.job = self.app.root.after(33, self._tick)

    def draw(self, name, p, t):
        c, w, h = self.c, self.w, self.h
        c.delete("all")
        if name != "hang" and self.old_title is not None and self.titled:
            self.titled = False
            try:
                self.app.root.title(self.old_title)
            except tk.TclError:
                pass
        if name != "hang":
            c.configure(cursor="none")
        if name == "hang":
            if self.photo is not None:
                c.create_image(0, 0, image=self.photo, anchor="nw")
            else:
                c.create_rectangle(0, 0, w, h, fill="#f0f0f0", outline="")
            c.create_rectangle(0, 0, w, h, fill="#ffffff", stipple="gray50", outline="")          # washed out, like a frozen window
            if p > 0.25:                                                                       # then the usual dialog
                bw, bh = min(w - 40, 420), 118
                x0, y0 = (w - bw) / 2, (h - bh) / 2
                c.create_rectangle(x0 + 4, y0 + 4, x0 + bw + 4, y0 + bh + 4, fill="#9a9a9a", outline="")
                c.create_rectangle(x0, y0, x0 + bw, y0 + bh, fill="#ffffff", outline="#6a6a6a")
                c.create_rectangle(x0, y0, x0 + bw, y0 + 24, fill="#dfe8f4", outline="#6a6a6a")
                c.create_text(x0 + 10, y0 + 12, text="Toolbox by Pred", anchor="w", fill="#000000", font=("Segoe UI", 9))
                c.create_text(x0 + 16, y0 + 56, text="Toolbox is not responding", anchor="w", fill="#003399", font=("Segoe UI", 11))
                c.create_text(x0 + 16, y0 + 88, text="Waiting for the program to respond ...", anchor="w", fill="#444444", font=("Segoe UI", 9))
        elif name == "shutdown":
            self._gradient("#2f7fd1", "#0a2f66")
            c.create_text(w / 2, h * 0.46, text="Shutting down", fill="#ffffff", font=("Segoe UI", max(14, w // 34)))
            self._spinner(w / 2, h * 0.58, t)
            if p > 0.8:
                self._fade((p - 0.8) / 0.2)
        elif name == "black":
            pass
        elif name == "post":
            if "beep" not in self.played:
                self.played.add("beep")
                if self.sound:
                    sfx34.play(sfx34.square_notes((1000,), 0.12, 0.2))
            n = post_lines_shown(p)
            for i, line in enumerate(POST_LINES[:n]):
                c.create_text(24, 24 + i * 22, text=line, anchor="nw", fill="#c8c8c8", font=("Consolas", 11))
            if int(t * 2.5) % 2 == 0:
                c.create_rectangle(24, 24 + n * 22 + 2, 36, 24 + n * 22 + 16, fill="#c8c8c8", outline="")
        elif name == "boot":
            cx, cy = w / 2, h * 0.43
            pos = light_positions(p, cx, cy, min(w, h) * 0.42)
            for k, (x, y) in enumerate(pos):
                for tail in range(6):
                    q = max(0.0, p - tail * 0.012)
                    tx, ty = light_positions(q, cx, cy, min(w, h) * 0.42)[k]
                    r = 5 - tail * 0.6
                    c.create_oval(tx - r, ty - r, tx + r, ty + r, fill=LIGHTS[k], outline="")
            if p > 0.55:
                glow = min(1.0, (p - 0.55) / 0.35)
                for r, col in ((90, "#0c1e33"), (62, "#16466f"), (38, "#3c82bb"), (20, "#c9e6ff")):
                    rr = r * glow
                    c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill=col, outline="")
            c.create_text(cx, h * 0.72, text="Starting Toolbox", fill="#d6d6d6", font=("Segoe UI", max(12, w // 44)))
            bw = w * 0.22
            c.create_rectangle(cx - bw / 2, h * 0.78, cx + bw / 2, h * 0.78 + 8, outline="#5a5a5a")
            seg = (t * 0.9) % 1.0
            x0 = cx - bw / 2 + (bw + 40) * seg - 40
            c.create_rectangle(max(cx - bw / 2 + 1, x0), h * 0.78 + 1, min(cx + bw / 2 - 1, x0 + 40), h * 0.78 + 7, fill="#46c35a", outline="")
            if p > 0.9 and "chime" not in self.played:
                self.played.add("chime")
                if self.sound:
                    sfx34.play(sfx34.chime())
        elif name == "welcome":
            self._gradient("#2aa5d9", "#0b4a7a")
            c.create_text(w / 2, h * 0.45, text="Welcome", fill="#ffffff", font=("Segoe UI", max(20, w // 24)))
            self._spinner(w / 2, h * 0.6, t)
            if p > 0.75:
                self._fade((p - 0.75) / 0.25)

    def _gradient(self, top, bottom):
        c, w, h = self.c, self.w, self.h
        r0, g0, b0 = (int(top[i:i + 2], 16) for i in (1, 3, 5))
        r1, g1, b1 = (int(bottom[i:i + 2], 16) for i in (1, 3, 5))
        steps = 24
        for i in range(steps):
            k = i / (steps - 1)
            col = "#%02x%02x%02x" % (int(r0 + (r1 - r0) * k), int(g0 + (g1 - g0) * k), int(b0 + (b1 - b0) * k))
            c.create_rectangle(0, h * i / steps, w, h * (i + 1) / steps + 1, fill=col, outline="")

    def _spinner(self, cx, cy, t):
        for i in range(8):
            a = t * 6 - i * 0.6
            x, y = cx + math.cos(a) * 18, cy + math.sin(a) * 18
            r = 4 - i * 0.4
            c = max(80, 255 - i * 25)
            self.c.create_oval(x - r, y - r, x + r, y + r, fill="#%02x%02x%02x" % (c, c, c), outline="")

    def _fade(self, k):
        self.c.create_rectangle(0, 0, self.w, self.h, fill="#000000", stipple="gray50" if k < 0.5 else "gray75", outline="")

    def finish(self):
        if self.done:
            return
        self.done = True
        if self.job is not None:
            try:
                self.app.root.after_cancel(self.job)
            except tk.TclError:
                pass
        if self.titled:
            self.titled = False
            try:
                self.app.root.title(self.old_title)
            except tk.TclError:
                pass
        try:
            self.top.grab_release()
        except tk.TclError:
            pass
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        try:
            self.on_done()
        except Exception:                                         # noqa: BLE001
            pass
