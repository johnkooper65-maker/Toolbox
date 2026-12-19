"""Version number and the list of testers (edit the two values below)."""
import tkinter as tk

# Versioning:  new tool -> next main version (11.0)  |  update without a new tool -> +0.1 (10.1)
#              hotfix / patch -> main version stays, add a patch number (10.1.1)
VERSION = "36.1"

# Where updates come from: your GitHub repository as "owner/name" (publish Toolbox Setup.exe as a release there,
# see publish_release.bat). Leave it empty to turn update checks off.
UPDATE_REPO = "johnkooper65-maker/Toolbox"

# (name, handle, Discord user ID) - shown when you click the version number 3 times.
# The ID is used to show their Discord profile picture next to the name (optional).
TESTERS = [
    ("Adam", "@great.deciever", "1461182882121908420"),
    ("Kane", "@kanethekid", "194181287534133249"),
    ("Kawox", "", "464844450892611584"),
]

# shown under the testers as "and a special thanks to:" - same (name, handle, Discord user ID) format
# an optional 4th value adds an effect to that name: "glitter"
SPECIAL_THANKS = [
    ("BFF", "@ewugh", "852657232516743178", "glitter"),
    ("Owen", "@plague12445", "220212568419991562"),
]


class FloatingPicture(tk.Canvas):
    """The little pixel drawing in the Testers window. It bobs a few pixels up and down; its background is
    transparent, so it takes on whatever colours the user's theme has."""
    SCALE = 1               # the picture is stored at its display size
    AMPLITUDE = 3           # pixels up / down
    PERIOD_MS = 2600
    FRAME_MS = 40

    def __init__(self, parent):
        from PIL import ImageTk

        from toolbox_app import testers_art
        im = testers_art.load()
        if self.SCALE != 1:
            im = im.resize((im.width * self.SCALE, im.height * self.SCALE), resample=0)    # nearest
        self.photo = ImageTk.PhotoImage(im)
        super().__init__(parent, width=im.width + 8, height=im.height + 2 * self.AMPLITUDE + 4,
                         highlightthickness=0, bd=0)
        self._y0 = self.AMPLITUDE + 2
        self._img = self.create_image((im.width + 8) // 2, self._y0, image=self.photo, anchor="n")
        self._t0 = None
        self._job = None
        self.bind("<Destroy>", self._stop)
        self.after(50, self._tick)

    def recolor(self, pal):                 # the theme code calls this: paint the canvas like the window
        self.configure(bg=pal["bg"])

    def _stop(self, _event=None):
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def _tick(self):
        import math
        import time
        if not self.winfo_exists():
            return
        if self._t0 is None:
            self._t0 = time.monotonic()
        phase = (time.monotonic() - self._t0) * 1000 / self.PERIOD_MS * 2 * math.pi
        offset = round(math.sin(phase) * self.AMPLITUDE)                  # whole pixels keep the art crisp
        self.coords(self._img, self.coords(self._img)[0], self._y0 + offset)
        self._job = self.after(self.FRAME_MS, self._tick)


GLITTER_COLORS = ("#fff4a3", "#ffd6f5", "#ffffff", "#aeeaff", "#ffe08a")


class WaveText(tk.Canvas):
    """A line of text whose letters hover one after the other, so a wave runs through it (like the Teto picture
    bobs, but a letter at a time).  When the wave has passed through the whole name it rests for a moment, so the
    name is just shown normally, and then the wave starts again.  With effect="glitter" tiny stars twinkle around it."""
    AMPLITUDE = 2           # pixels up / down
    BOB_MS = 2600           # one letter goes up and down once in this time
    LETTER_DELAY_MS = 230   # the next letter starts this much later (this is what makes it a wave)
    REST_MS = 500           # the pause between two runs of the wave
    FRAME_MS = 25
    PAD_X = 6

    def __init__(self, parent, text, effect="", size=11):
        import tkinter.font as tkfont

        from toolbox_app.theme import fnt
        self.text, self.effect = text, effect
        self.font = fnt(size)
        f = tkfont.Font(root=parent, font=self.font)
        self._xs = [f.measure(text[:i]) for i in range(len(text))]          # where each letter starts
        width = f.measure(text) + 2 * self.PAD_X
        self._line = f.metrics("linespace")
        self._base = self.AMPLITUDE + 3 + (4 if effect == "glitter" else 0)
        height = self._line + 2 * self._base
        super().__init__(parent, width=width, height=height, highlightthickness=0, bd=0)
        self._fg = "#000000"
        self._ids = []
        for i, ch in enumerate(text):
            if ch == " ":
                self._ids.append(None)
                continue
            self._ids.append(self.create_text(self.PAD_X + self._xs[i], self._base, text=ch, anchor="nw",
                                              font=self.font, fill=self._fg))
        self._stars = []                                  # [x, y, born_ms, life_ms, size, color]
        self._t0 = None
        self._job = None
        self.bind("<Destroy>", self._stop)
        self.after(30, self._tick)

    def recolor(self, pal):
        self._fg = pal["fg"]
        self.configure(bg=pal["bg"])
        for item in self._ids:
            if item is not None:
                self.itemconfigure(item, fill=self._fg)

    def _stop(self, _event=None):
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def cycle_ms(self):
        """Length of one run of the wave through this text plus the rest afterwards."""
        letters = max(0, len(self.text) - 1)
        return letters * self.LETTER_DELAY_MS + self.BOB_MS + self.REST_MS

    def offsets(self, t_ms):
        """The vertical offset (whole pixels) of every letter at time t_ms: each letter makes one smooth up-and-down
        bob, starting a little after the one before it; after the last one the text rests flat for REST_MS."""
        import math
        t = t_ms % self.cycle_ms()
        out = []
        for i in range(len(self.text)):
            u = (t - i * self.LETTER_DELAY_MS) / self.BOB_MS
            out.append(round(-math.sin(2 * math.pi * u) * self.AMPLITUDE) if 0 < u < 1 else 0)
        return out

    def _tick(self):
        import time
        if not self.winfo_exists():
            return
        if self._t0 is None:
            self._t0 = time.monotonic()
        now = (time.monotonic() - self._t0) * 1000
        for i, dy in enumerate(self.offsets(now)):
            item = self._ids[i]
            if item is not None:
                self.coords(item, self.PAD_X + self._xs[i], self._base + dy)
        if self.effect == "glitter":
            self._glitter(now)
        self._job = self.after(self.FRAME_MS, self._tick)

    def _glitter(self, now):
        import random
        self.delete("star")
        self._stars = [st for st in self._stars if now - st[2] < st[3]]
        if len(self._stars) < 9 and random.random() < 0.55:
            w, h = int(self.cget("width")), int(self.cget("height"))
            self._stars.append([random.uniform(2, w - 2), random.uniform(2, h - 2), now,
                                random.uniform(350, 800), random.choice((2, 3, 4)), random.choice(GLITTER_COLORS)])
        for x, y, born, life, size, color in self._stars:
            k = (now - born) / life
            r = size * (1 - abs(2 * k - 1))                   # grows then shrinks: a twinkle
            if r < 0.6:
                continue
            self.create_line(x - r * 1.6, y, x + r * 1.6, y, fill=color, tags="star")
            self.create_line(x, y - r * 1.6, x, y + r * 1.6, fill=color, tags="star")
            self.create_oval(x - r * .45, y - r * .45, x + r * .45, y + r * .45, fill=color, outline=color, tags="star")


def show_testers(root, apply_theme, on_admin=None):
    """Small themed window listing everyone who is testing the program (with their Discord picture)."""
    import queue

    from toolbox_app import avatars
    from toolbox_app.core import load_config

    dlg = tk.Toplevel(root)
    dlg.title("Testers")
    dlg.transient(root)
    dlg.resizable(False, False)
    body = tk.Frame(dlg)
    body.pack(padx=24, pady=18)
    mascot = FloatingPicture(body)
    mascot.pack(pady=(0, 10))
    tk.Label(body, text="Current testers:", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")

    photos, labels, waves = {}, {}, []                   # keep references or Tk drops the pictures
    people = list(TESTERS) + list(SPECIAL_THANKS)        # one index per person, testers first

    def show_picture(index, path):
        from PIL import ImageTk
        name = people[index][0]
        photos[index] = ImageTk.PhotoImage(avatars.circle_image(path, 34, name, index))
        labels[index].configure(image=photos[index])

    def add_person(i):
        tester = people[i]
        name, handle = tester[0], tester[1]
        uid = tester[2] if len(tester) > 2 else ""
        effect = tester[3] if len(tester) > 3 else ""
        row = tk.Frame(body)
        row.pack(fill="x", pady=(8, 0))
        pic = tk.Label(row)
        pic.pack(side="left", padx=(0, 10))
        labels[i] = pic
        wave = WaveText(row, f"{name} / {handle}" if handle else name, effect=effect)
        wave.pack(side="left")
        waves.append(wave)
        try:
            show_picture(i, avatars.cached(uid)[0] if uid else None)
        except Exception:                                # noqa: BLE001 - pictures are optional
            pass

    for i in range(len(TESTERS)):
        add_person(i)
    if SPECIAL_THANKS:
        tk.Label(body, text="and a special thanks to:", font=("Segoe UI", 11, "bold"),
                 anchor="w").pack(fill="x", pady=(18, 0))
        for i in range(len(TESTERS), len(people)):
            add_person(i)
    from toolbox_app import achievements
    from toolbox_app.theme import ToggleSwitch
    secret = tk.Frame(body)
    secret.pack(fill="x", pady=(16, 0))
    tk.Label(secret, text="super secret setting", font=("Segoe UI", 10, "bold"), anchor="w").pack(side="left")
    secret_switch = ToggleSwitch(secret, on=achievements.enabled(), command=lambda on: achievements.set_enabled(on))
    secret_switch.pack(side="right")
    version = tk.Label(body, text=f"Toolbox v{VERSION}", font=("Segoe UI", 9), fg="#666666", anchor="w")
    version.pack(fill="x", pady=(14, 10))
    if on_admin is not None:
        version.bind("<Triple-Button-1>", lambda e: on_admin())
    tk.Button(body, text="Close", width=10, command=dlg.destroy).pack(anchor="e")
    tk.Label(body, text="Teto art credit: BobArt", font=("Segoe UI", 8), fg="#666666", anchor="e").pack(
        fill="x", pady=(6, 0))
    dlg.bind("<Escape>", lambda e: dlg.destroy())
    apply_theme(dlg)
    dlg.update_idletasks()
    x = root.winfo_rootx() + (root.winfo_width() - dlg.winfo_reqwidth()) // 2
    y = root.winfo_rooty() + max(10, (root.winfo_height() - dlg.winfo_reqheight()) // 3)
    dlg.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    # fetch new/missing pictures in the background and swap them in when they arrive
    ids = {t[2]: i for i, t in enumerate(people) if len(t) > 2 and t[2]}
    incoming = queue.Queue()
    try:
        avatars.refresh_async(list(ids), avatars.token_or_default(load_config().get("discord_token", "")), incoming)
    except Exception:                                    # noqa: BLE001
        return dlg

    def poll():
        if not dlg.winfo_exists():
            return
        try:
            while True:
                uid, path = incoming.get_nowait()
                show_picture(ids[uid], path)
        except queue.Empty:
            pass
        except Exception:                                # noqa: BLE001
            pass
        dlg.after(200, poll)

    dlg.after(200, poll)
    return dlg
