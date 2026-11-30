"""The little start-up animation (the Toolbox icon pops in, the name types itself, then the screen slides away)
together with a short jingle.  Both can be switched off in Settings > Start-up.

The jingle is an mp3 stored inside the program (jingle_data.py).  On Windows it plays through the system's MCI player
(which understands mp3).  If that fails, or on other systems, a small synthesized chime is used instead."""
import io
import math
import struct
import sys
import tempfile
import threading
import time
import tkinter as tk
import wave

RATE = 22050
JINGLE_SECONDS = 1.7

# (start second, frequency in Hz, length in seconds, loudness 0-1)
NOTES = [
    (0.00, 523.25, 0.45, 0.55),     # C5
    (0.10, 659.25, 0.45, 0.55),     # E5
    (0.20, 783.99, 0.50, 0.55),     # G5
    (0.32, 1046.50, 1.30, 0.60),    # C6, rings out
    (0.32, 523.25, 1.30, 0.30),     # C5 underneath
    (0.32, 1318.51, 1.10, 0.28),    # E6 shimmer
]


def make_jingle_samples():
    """The jingle as a list of 16-bit sample values."""
    total = int(RATE * JINGLE_SECONDS)
    mix = [0.0] * total
    for start, freq, length, level in NOTES:
        first = int(start * RATE)
        count = min(int(length * RATE), total - first)
        for n in range(count):
            t = n / RATE
            attack = min(1.0, t / 0.006)                        # no click at the start of a note
            decay = math.exp(-t * (3.2 if length > 1 else 5.5))   # bell-like fade
            wave_ = math.sin(2 * math.pi * freq * t) + 0.35 * math.sin(4 * math.pi * freq * t) \
                + 0.12 * math.sin(6 * math.pi * freq * t)
            mix[first + n] += level * attack * decay * wave_
    peak = max(1e-9, max(abs(v) for v in mix))
    scale = 0.72 / peak if peak > 0.72 else 1.0                 # never clip
    fade = int(0.08 * RATE)
    out = []
    for i, v in enumerate(mix):
        tail = min(1.0, (total - i) / fade)                     # soft end
        out.append(int(max(-1.0, min(1.0, v * scale * tail)) * 32767))
    return out


def make_jingle_wav():
    """The jingle as the bytes of a .wav file."""
    samples = make_jingle_samples()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack("<%dh" % len(samples), *samples))
    return buf.getvalue()


_keep = []          # sound data must stay alive while it plays (a freed buffer plays as silence)
_MCI_ALIAS = "toolbox_jingle"


def _mci(command):
    import ctypes
    buf = ctypes.create_unicode_buffer(256)
    err = ctypes.windll.winmm.mciSendStringW(command, buf, 255, 0)
    return err, buf.value


def _jingle_file():
    """The mp3 written once to a temp folder (MCI needs a real file)."""
    import os
    from toolbox_app import jingle_data
    path = os.path.join(tempfile.gettempdir(), "toolbox_startup_jingle.mp3")
    data = jingle_data.mp3_bytes()
    try:
        if not os.path.exists(path) or os.path.getsize(path) != len(data):
            with open(path, "wb") as f:
                f.write(data)
    except OSError:
        path = os.path.join(tempfile.mkdtemp(), "toolbox_startup_jingle.mp3")
        with open(path, "wb") as f:
            f.write(data)
    return path


def _play_windows():
    """mp3 through MCI; True when it started."""
    path = _jingle_file()
    _mci("close " + _MCI_ALIAS)
    err, _ = _mci('open "%s" type mpegvideo alias %s' % (path, _MCI_ALIAS))
    if err:
        return False
    err, _ = _mci("play " + _MCI_ALIAS)
    return not err


def play_async(on_ready=None):
    """Play the jingle without blocking. Quietly does nothing if this computer can't play it."""
    def work():
        try:
            ok = False
            if sys.platform.startswith("win"):
                try:
                    ok = _play_windows()
                except Exception:  # noqa: BLE001
                    ok = False
                if not ok:                                   # fall back to the synthesized chime
                    import winsound
                    data = make_jingle_wav()
                    _keep[:] = [data]
                    winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_ASYNC)
                    ok = True
            else:
                import shutil
                import subprocess
                player = shutil.which("paplay") or shutil.which("aplay")
                if player:
                    f = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
                    f.write(make_jingle_wav())
                    f.close()
                    subprocess.Popen([player, f.name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if on_ready:
                on_ready(ok or not sys.platform.startswith("win"))
        except Exception:  # noqa: BLE001 - sound is a bonus, never a problem
            if on_ready:
                on_ready(False)
    threading.Thread(target=work, daemon=True).start()


def stop_sound():
    if sys.platform.startswith("win"):
        try:
            _mci("stop " + _MCI_ALIAS)
            _mci("close " + _MCI_ALIAS)
        except Exception:  # noqa: BLE001
            pass
        try:
            import winsound
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:  # noqa: BLE001
            pass


# ------------------------------------------------------------------------------------------------- the animation
def _hex_to_rgb(color):
    c = color.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _blend(a, b, t):
    ra, rb = _hex_to_rgb(a), _hex_to_rgb(b)
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(round(ra[i] + (rb[i] - ra[i]) * t) for i in range(3))


def _ease_out_back(t, s=1.9):
    t = max(0.0, min(1.0, t)) - 1
    return 1 + t * t * ((s + 1) * t + s)


def _ease_out_cubic(t):
    return 1 - (1 - max(0.0, min(1.0, t))) ** 3


class IntroOverlay:
    """Covers the window for about two seconds: the icon pops in with a ring, "Toolbox by Pred" types in, then the
    whole screen slides up and the menu is there.  Click or press any key to skip it."""
    POP = 0.65            # seconds for the icon to pop in
    TYPE_FROM, TYPE_TO = 0.35, 1.0
    HOLD = 1.45           # the slide-up starts here
    SLIDE = 0.42
    FRAME_MS = 15
    ICON = 132
    TITLE = "Toolbox"

    def __init__(self, root, pal, sound=True, on_done=None):
        from PIL import Image, ImageTk
        self.root, self.pal, self.on_done = root, pal, on_done
        self.done = False
        self.t0 = time.perf_counter()
        self.skipped_at = None
        root.update_idletasks()
        self.frame = tk.Frame(root, bg=pal["bg"], cursor="arrow")
        self.frame.place(x=0, y=0, relwidth=1, relheight=1)
        self.frame.lift()
        self.canvas = tk.Canvas(self.frame, bg=pal["bg"], highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self._photo = None
        self._frames = {}
        try:
            from toolbox_app.appicon import make_icon
            self._icon = make_icon(256)
        except Exception:  # noqa: BLE001 - without the picture there is still the text
            self._icon = None
        self._Image, self._ImageTk = Image, ImageTk
        self.ring = self.canvas.create_oval(0, 0, 0, 0, outline=pal["bg"], width=3)
        self.icon_item = self.canvas.create_image(0, 0, image="")
        import tkinter.font as tkfont
        self.title = self.canvas.create_text(0, 0, text="", font=("Segoe UI", 26, "bold"), fill=pal["fg"], anchor="w")
        self.by = self.canvas.create_text(0, 0, text="", font=("Segoe UI", 16, "bold"), fill=pal["muted"], anchor="w")
        try:                                                  # measure the finished line so the text stays put while typing
            self._title_w = tkfont.Font(root=root, font=("Segoe UI", 26, "bold")).measure(self.TITLE)
            self._by_w = tkfont.Font(root=root, font=("Segoe UI", 16, "bold")).measure("by Pred")
        except tk.TclError:
            self._title_w, self._by_w = 150, 90
        for seq in ("<Button-1>", "<Key>"):
            self.frame.bind(seq, self.skip)
            self.canvas.bind(seq, self.skip)
        self._key_id = root.bind("<Key>", self.skip, add="+")
        self.canvas.focus_set()
        if sound:
            play_async()
        self._tick()

    # ---- helpers
    def skip(self, _e=None):
        if self.skipped_at is None and not self.done:
            now = time.perf_counter() - self.t0
            if now < self.HOLD:
                self.skipped_at = now
                self.t0 -= self.HOLD - now               # jump straight to the slide-up

    def _icon_photo(self, scale, alpha):
        """The icon at a given scale / opacity, mixed onto the background colour (cached per step)."""
        if self._icon is None:
            return None
        key = (round(scale * 40), round(alpha * 20))
        if key not in self._frames:
            Image = self._Image
            size = max(4, round(self.ICON * scale))
            im = self._icon.resize((size, size), Image.LANCZOS)
            bg = Image.new("RGBA", (size, size), _hex_to_rgb(self.pal["bg"]) + (255,))
            r, g, b, a = im.split()
            a = a.point(lambda v: int(v * alpha))
            im.putalpha(a)
            bg.alpha_composite(im)
            self._frames[key] = self._ImageTk.PhotoImage(bg.convert("RGB"))
        return self._frames[key]

    # ---- the animation
    def _tick(self):
        if self.done:
            return
        try:
            self._frame()
        except tk.TclError:
            self._finish()
            return
        if not self.done:
            self.root.after(self.FRAME_MS, self._tick)

    def _frame(self):
        t = time.perf_counter() - self.t0
        c, pal = self.canvas, self.pal
        w, h = max(1, self.frame.winfo_width()), max(1, self.frame.winfo_height())
        cx, cy = w / 2, h / 2 - 36
        # icon: pops in with a little overshoot and fades up
        p = t / self.POP
        scale = 0.25 + 0.75 * _ease_out_back(p)
        photo = self._icon_photo(max(0.2, scale), _ease_out_cubic(p * 1.6))
        if photo is not None:
            self._photo = photo
            c.itemconfigure(self.icon_item, image=photo)
        c.coords(self.icon_item, cx, cy)
        # a ring that grows out of the icon and fades into the background
        rp = (t - 0.18) / 0.8
        if 0 <= rp <= 1:
            r = self.ICON * (0.45 + 0.9 * _ease_out_cubic(rp))
            c.coords(self.ring, cx - r, cy - r, cx + r, cy + r)
            c.itemconfigure(self.ring, outline=_blend(pal["accent"], pal["bg"], rp), width=max(1, round(4 * (1 - rp))))
        else:
            c.coords(self.ring, 0, 0, 0, 0)
        # "Toolbox" types itself in, "by Pred" fades in after it
        tp = (t - self.TYPE_FROM) / (self.TYPE_TO - self.TYPE_FROM)
        shown = self.TITLE[:max(0, min(len(self.TITLE), int(tp * len(self.TITLE) + 0.999)))] if tp > 0 else ""
        ty = cy + self.ICON / 2 + 44
        c.itemconfigure(self.title, text=shown)
        gap = 12
        left = cx - (self._title_w + gap + self._by_w) / 2
        c.coords(self.title, left, ty)
        c.itemconfigure(self.by, text="by Pred" if tp > 0.85 else "",
                        fill=_blend(pal["bg"], pal["muted"], (tp - 0.85) / 0.15))
        c.coords(self.by, left + self._title_w + gap, ty + 5)
        # finally the whole screen slides up
        sp = (t - self.HOLD) / self.SLIDE
        if sp > 0:
            ease = sp * sp * (3 - 2 * sp) if sp < 1 else 1.0
            self.frame.place_configure(rely=-ease)
            if sp >= 1:
                self._finish()

    def _finish(self):
        if self.done:
            return
        self.done = True
        try:
            self.root.unbind("<Key>", self._key_id) if self._key_id else None
        except tk.TclError:
            pass
        try:
            self.frame.destroy()
        except tk.TclError:
            pass
        self._frames.clear()
        if self.on_done:
            try:
                self.on_done()
            except Exception:  # noqa: BLE001
                pass
