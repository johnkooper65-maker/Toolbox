"""Silly: a grid of little useless-but-fun apps (fireplace, desktop snow, earthquake, random facts, magic 8 ball,
fidget spinner, fake Windows update, random Wikipedia, a useless button, a confetti cannon, a random GIF, a wheel of
names and - with 18+ on - a random Rule 34 picture)."""
import atexit
import io
import math
import os
import random
import shutil
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import ttk

from toolbox_app import dpi, news, resizer
from toolbox_app import silly_engine as se
from toolbox_app import silly_more as sm
from toolbox_app import theme
from toolbox_app.silly_base import App
from toolbox_app.core import DATA_DIR, BaseTool, load_config, save_config

SETTINGS_KEY = "silly"
KEY_POLL_MS = 50
FRAME_MS = 33
SPIN_FRAME_MS = 16
WIKI_LANGS = ("en", "simple", "de", "fr", "es", "it", "pt", "nl", "sv", "pl", "ru", "ja", "zh", "ko", "ar", "tr")
STAGE_PAD = 8
KEY_COLOR = "#010203"                                          # painted by the overlay, shown as "see-through"

TILES = (("fireplace", "Virtual Fireplace", "A cosy crackling fire for your screen."),
         ("snow", "Desktop Snowfall", "Let it snow over everything on your desktop."),
         ("quake", "Earthquake Simulator", "Shakes Toolbox and (if you want) your desktop icons."),
         ("fact", "Random Fact", "A real fact, from a big library that keeps growing."),
         ("ball", "Magic 8 Ball", "Ask a question, shake the ball, get an answer."),
         ("spinner", "Fidget Spinner", "Flick it. Watch it. Repeat."),
         ("update", "Fake Windows Update", "A full-screen \"updating\" screen. Great for pranks."),
         ("wiki", "Random Wikipedia", "Land on a random article and learn something."),
         ("useless", "The Useless Button", "Does absolutely nothing."),
         ("confetti", "Confetti Cannon", "Shoot confetti all over Toolbox."),
         ("gif", "Random GIF", "A random cat or reaction GIF. Save it or copy the link."),
         ("wheel", "Wheel of Names", "Type some names, spin the wheel, get a winner. Save your own wheels."),
         ("r34", "Random Rule 34 (18+)", "A random picture or video from Rule 34, Xvideos or Pornhub, or by your own tags. "
                                         "Needs 18+ on and your key."),
         ("hacker", "Hacker screen", "Full-screen green code racing past. Any key closes it."),
         ("typing", "Typing test", "How many words a minute? Pick 15 to 120 seconds and keep your best."),
         ("aim", "Aim trainer", "An Aimlabs-style trainer: Gridshot, Flick and Tracking. Set the speed and the size of the targets."),
         ("dualsense", "DualSense trackpad", "Use a connected PlayStation controller's touch pad as a laptop trackpad."),
         ("achievements", "Achievements", "The useless achievements you can collect."),
         ("hammer", "The Hammer", "Put cracks in the Toolbox. They do nothing."))
ADULT_TILES = ("r34",)
SECRET_TILES = ("achievements",)                     # only there while the "super secret setting" is on
FLAG_TILES = {"hammer": "secret_hammer"}             # only there once that secret was found


def _tile_ok(key):
    """May this tile be shown / opened right now (apart from the 18+ one)?"""
    if key in SECRET_TILES and not _secret_on():
        return False
    flag = FLAG_TILES.get(key)
    if flag:
        from toolbox_app import system
        return bool(system.get_setting(flag, False))
    return True


def _secret_on():
    from toolbox_app import achievements
    return achievements.enabled()


# ------------------------------------------------------------------------------------------------ helpers
def _adult_on():
    """"Show 18+ tools" in Settings."""
    from toolbox_app import system
    return bool(system.get_setting("adult_content", False))


def _r34():
    from toolbox_app.tools import r34
    return r34


def _site_text(url):
    return se.http_text(url, headers=se.ADULT_HEADERS)


def _site_info(url):
    """{'title', 'thumb'} of a video page, from yt-dlp (no download)."""
    from toolbox_app import core
    if core.yt_dlp is None:
        raise se.SillyError("The video downloader (yt-dlp) is missing.")
    try:
        with core.yt_dlp.YoutubeDL(se.adult_info_options()) as ydl:
            info = ydl.extract_info(url, download=False) or {}
    except Exception as e:                                       # noqa: BLE001
        raise se.SillyError("That video isn't available right now. Try again.") from e
    thumb = str(info.get("thumbnail") or "")
    if not thumb:
        thumbs = [t.get("url") for t in info.get("thumbnails") or [] if isinstance(t, dict) and t.get("url")]
        thumb = thumbs[-1] if thumbs else ""
    return {"title": str(info.get("title") or "")[:120], "thumb": thumb}


def _site_video(url, dest_dir, stop=None):
    """Download one video page to dest_dir with yt-dlp and return the file's path."""
    from toolbox_app import core
    if core.yt_dlp is None:
        raise se.SillyError("The video downloader (yt-dlp) is missing.")
    os.makedirs(dest_dir, exist_ok=True)
    try:
        with core.yt_dlp.YoutubeDL(se.adult_video_options(dest_dir, core.find_ffmpeg())) as ydl:
            info = ydl.extract_info(url, download=True)
            path = ydl.prepare_filename(info)
            if not os.path.exists(path):
                base = os.path.splitext(path)[0]
                path = next((base + e for e in (".mp4", ".mkv", ".webm") if os.path.exists(base + e)), path)
    except Exception as e:                                       # noqa: BLE001
        raise se.SillyError("That video could not be downloaded. Try again.") from e
    if not os.path.exists(path):
        raise se.SillyError("That video could not be downloaded. Try again.")
    return path


class Sound:
    """Plays wav files (Windows only; elsewhere it quietly does nothing)."""

    def __init__(self):
        self.playing = None

    def _ws(self):
        if not sys.platform.startswith("win"):
            return None
        try:
            import winsound
            return winsound
        except ImportError:
            return None

    def loop(self, path):
        ws = self._ws()
        self.playing = path
        if ws:
            try:
                ws.PlaySound(path, ws.SND_FILENAME | ws.SND_ASYNC | ws.SND_LOOP)
            except Exception:                                    # noqa: BLE001
                pass

    def once(self, path):
        ws = self._ws()
        self.playing = path
        if ws:
            try:
                ws.PlaySound(path, ws.SND_FILENAME | ws.SND_ASYNC)
            except Exception:                                    # noqa: BLE001
                pass

    def stop(self):
        ws = self._ws()
        self.playing = None
        if ws:
            try:
                ws.PlaySound(None, ws.SND_PURGE)
            except Exception:                                    # noqa: BLE001
                pass


def click_through(win):
    """Make a window ignore the mouse completely (Windows)."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        win.update_idletasks()
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        style = user32.GetWindowLongW(hwnd, -20)
        user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x80)       # layered, transparent, tool window
    except Exception:                                            # noqa: BLE001
        pass


class Overlay:
    """A see-through, click-through window laid over part of the screen to draw on."""

    def __init__(self, master, x, y, w, h, allow_opaque=False):
        self.win = tk.Toplevel(master)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.configure(bg=KEY_COLOR)
        self.transparent = True
        try:
            self.win.attributes("-topmost", True)
            self.win.attributes("-transparentcolor", KEY_COLOR)
        except tk.TclError:
            self.transparent = False
        if not self.transparent and not allow_opaque:
            self.win.destroy()
            raise se.SillyError("Drawing over the screen needs Windows.")
        self.canvas = tk.Canvas(self.win, bg=KEY_COLOR, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.w, self.h = w, h
        self.win.geometry(f"{w}x{h}+{x}+{y}")
        self.win.deiconify()
        click_through(self.win)

    def move(self, x, y, w, h):
        self.w, self.h = w, h
        try:
            self.win.geometry(f"{w}x{h}+{x}+{y}")
        except tk.TclError:
            pass

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass


def _mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * max(0.0, min(1.0, t))) for i in range(3))


# ------------------------------------------------------------------------------------------------ fireplace
class FireplaceApp(App):
    SIZE = 480

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.stream = None
        self.photo = None
        self.sound_path = None
        self._pumping = False
        self.sound_var = tk.BooleanVar(value=True)
        self.px = dpi.px(self.SIZE)
        self.video = None
        self._restart_job = None
        self.canvas = tk.Canvas(self.frame, width=self.px, height=self.px, bg="#120805", highlightthickness=0)
        self.canvas.pack(pady=(4, 6))
        self.canvas._own_bg = True
        self.image_item = self.canvas.create_image(0, 0, anchor="nw")
        self.msg = self.canvas.create_text(self.px // 2, self.px // 2, fill="#f3c9a0", font=("Segoe UI", 12), width=dpi.px(380),
                                           text="Lighting the fire...")
        resizer.make_resizable(self.canvas, key="silly.fireplace", min_size=(240, 240), on_resize=self.resized, wheel=True)
        row = tk.Frame(self.frame)
        row.pack(fill="x")
        tk.Checkbutton(row, text="Crackling sound", variable=self.sound_var, command=self.sound_changed).pack(side="left")
        self.retry = tk.Button(row, text="Try again", command=self.begin)
        self.status = tk.Label(self.frame, text="", anchor="w", justify="left", wraplength=480, fg="#888888")
        self.status.pack(fill="x", pady=(4, 0))
        self.credits = tk.Label(self.frame, text="", anchor="w", justify="left", wraplength=480, fg="#888888")
        self.credits.pack(fill="x")
        self.begin()

    def begin(self):
        self.retry.pack_forget()
        media = self.media = self.tool.fire_media()
        v, s, credits = media.ready()
        if v:
            self.play(v, s, credits)
            return
        self.canvas.itemconfig(self.msg, text="Downloading the fireplace video and crackling sound...\n(only the first time)")
        self.status.config(text="")

        def work():
            return media.fetch(progress=lambda t: None)

        def done(note, error):
            if not self.ok():
                return
            v, s, credits = media.ready()
            if v:
                self.play(v, s, credits)
                self.status.config(text=note or "")
                return
            if error is not None or not note:
                note = "The fireplace video could not be downloaded."
            self.canvas.itemconfig(self.msg, text="The fire could not be lit.")
            self.status.config(text=note)
            self.retry.pack(side="right")

        self.tool.background(work, done)

    def resized(self, w, h):
        """The picture was dragged bigger or smaller: the text stays in the middle and the film is re-made at the new size."""
        self.canvas.coords(self.msg, w // 2, h // 2)
        if self._restart_job is not None:
            try:
                self.tool.after_cancel(self._restart_job)
            except tk.TclError:
                pass
        self._restart_job = self.tool.after(350, self.restart_stream)

    def restart_stream(self):
        self._restart_job = None
        if not self.ok() or self.stream is None or not self.video:
            return
        w, h = max(2, self.canvas.winfo_width()), max(2, self.canvas.winfo_height())
        if (w, h) == (self.stream.w, self.stream.h):
            return
        try:
            stream = se.VideoStream(self.video, w, h, fps=24)
        except se.SillyError:
            return
        old, self.stream = self.stream, stream
        old.stop()

    def play(self, video, sound, credits):
        self.video = video
        w, h = max(2, self.canvas.winfo_width()), max(2, self.canvas.winfo_height())
        if w < 60 or h < 60:
            w = h = self.px
        try:
            stream = se.VideoStream(video, w, h, fps=24)
        except se.SillyError as e:
            self.canvas.itemconfig(self.msg, text="The fire could not be lit.")
            self.status.config(text=str(e))
            self.retry.pack(side="right")
            return
        old, self.stream = self.stream, stream
        if old is not None:
            old.stop()
        self.canvas.itemconfig(self.msg, text="")
        self.sound_path = sound
        self.credits.config(text="  ".join(credits))
        self.sound_changed()
        if not self._pumping:
            self._pumping = True
            self.later(40, self.pump)

    def sound_changed(self):
        if self.sound_path and self.sound_var.get():
            self.tool.sound.loop(self.sound_path)
        else:
            self.tool.sound.stop()

    def pump(self):
        if not self.ok() or self.stream is None:
            self._pumping = False
            return
        frame = self.stream.latest()
        if frame is not None:
            try:
                from PIL import Image, ImageTk
                img = Image.frombytes("RGB", (self.stream.w, self.stream.h), frame)
                cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
                if cw > 60 and ch > 60 and (cw, ch) != img.size:          # a frame made for the old size, until the new film starts
                    img = img.resize((cw, ch))
                self.photo = ImageTk.PhotoImage(img)
                self.canvas.itemconfig(self.image_item, image=self.photo)
            except Exception:                                    # noqa: BLE001
                pass
        elif not self.stream.alive:
            self.canvas.itemconfig(self.msg, text="The fire went out. Press the button to light it again.")
            self.retry.config(text="Light it again")
            self.retry.pack(side="right")
            self.tool.sound.stop()
            self._pumping = False
            return
        self.later(25, self.pump)

    def close(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream = None
        self.tool.sound.stop()
        super().close()


# ------------------------------------------------------------------------------------------------ earthquake
class QuakeApp(App):
    DURATION = 6.0
    LOCK_LIMIT = 75.0            # the "can't leave" lock never lasts longer than the quake plus this many seconds (no softlock)

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        cfg = tool.cfg
        self.shuffle_var = tk.BooleanVar(value=bool(cfg.get("quake_icons", True)))
        tk.Label(self.frame, text="Earthquake Simulator", font=("Segoe UI", 14, "bold")).pack(pady=(10, 4))
        tk.Label(self.frame, text="Shakes the Toolbox window with a deep rumbling sound. If you leave the box ticked, the "
                                  "icons on your desktop are then thrown into random places.\n\nYou can put your icons "
                                  "back with one click afterwards: Toolbox remembers where they were.\n\nWhile the earthquake "
                                  "is happening you can't leave this screen. If it is cut short anyway, your icons are put back "
                                  "by themselves.",
                 wraplength=520, justify="center").pack(pady=6)
        self.shuffle_box = tk.Checkbutton(self.frame, text="Also shuffle my desktop icons", variable=self.shuffle_var)
        self.shuffle_box.pack()
        self.go = tk.Button(self.frame, text="START THE EARTHQUAKE", font=("Segoe UI", 13, "bold"), fg="#ffffff",
                            bg="#c0392b", activebackground="#e74c3c", padx=20, pady=12, command=self.start)
        self.go.pack(pady=14)
        self.restore_btn = tk.Button(self.frame, text="Put my desktop icons back", command=self.restore)
        self.status = tk.Label(self.frame, text="", wraplength=520, justify="center")
        self.status.pack(pady=6)
        self.shaking = False
        self.active = False                                      # from START until the last icon is thrown (or it was cut short)
        self.shuffle = False
        self.deadline = 0.0
        self.moved, self.home = False, (0, 0)
        self._abort = threading.Event()
        self.refresh_restore()

    def say(self, text, problem=False):
        self.status.config(text=text, fg="#d9534f" if problem else self.tool.title_label.cget("fg"))

    # ---- failsafe 1: nobody walks out of the earthquake while it is happening
    def locked(self):
        """True while the earthquake is happening: shaking, and then moving the desktop icons. (It lets go by itself after a
        while whatever happens, so a stuck desktop can never keep somebody here.)"""
        return bool(self.active and time.monotonic() < self.deadline)

    def leave_refused(self):
        try:
            self.say("The earthquake is happening: you can't leave until it is over.", True)
            self.frame.bell()
        except tk.TclError:
            pass

    def _set_active(self, on):
        self.active = on
        try:
            self.go.config(state="disabled" if on else "normal")
            self.shuffle_box.config(state="disabled" if on else "normal")
            self.tool.back_btn.config(state="disabled" if on else "normal")
        except tk.TclError:
            pass
        self.refresh_restore()

    def refresh_restore(self):
        if se.has_icon_backup(self.tool.icon_backup()):
            self.restore_btn.pack(pady=4)
            self.restore_btn.config(state="disabled" if self.active else "normal")
        else:
            self.restore_btn.pack_forget()

    def start(self):
        if self.shaking or self.active:
            return False
        shuffle = bool(self.shuffle_var.get())
        self.tool.cfg["quake_icons"] = shuffle
        self.tool.save()
        self.shaking = True
        self.shuffle = shuffle
        self._abort.clear()
        self.deadline = time.monotonic() + self.DURATION + self.LOCK_LIMIT
        self._set_active(True)
        if shuffle:
            se.mark_pending(self.tool.icon_backup())             # failsafe 2 also works after a crash: the next start puts them back
        self.say("Rumble rumble...")
        try:
            path = os.path.join(self.tool.data_dir, "rumble.wav")
            if not os.path.exists(path):
                os.makedirs(self.tool.data_dir, exist_ok=True)
                se.write_rumble(path, self.DURATION)
            self.tool.sound.once(path)
        except Exception:                                        # noqa: BLE001 - no sound is fine
            pass
        top = self.tool.winfo_toplevel()
        try:
            self.moved = top.state() == "normal"
            self.home = (top.winfo_x(), top.winfo_y())
        except tk.TclError:
            self.moved, self.home = False, (0, 0)
        self.t0 = time.time()
        self.step(shuffle)
        return True

    def _window_home(self):
        top = self.tool.winfo_toplevel()
        try:
            if self.moved:
                top.geometry(f"+{self.home[0]}+{self.home[1]}")
        except tk.TclError:
            pass
        self.tool.shake_stage(0, 0)

    def step(self, shuffle):
        if not self.ok() or not self.active or self._abort.is_set():
            return                                               # it was cut short: the failsafe has already put things back
        t = time.time() - self.t0
        top = self.tool.winfo_toplevel()
        if t >= self.DURATION:
            self._window_home()
            self.finish(shuffle)
            return
        dx, dy = se.shake_offset(t, self.DURATION, 16)
        try:
            if self.moved:
                top.geometry(f"+{self.home[0] + dx}+{self.home[1] + dy}")
            else:
                self.tool.shake_stage(dx, dy)
        except tk.TclError:
            pass
        self.later(30, lambda: self.step(shuffle))

    def finish(self, shuffle):
        self.shaking = False
        self.tool.sound.stop()
        if not shuffle:
            self._set_active(False)
            self.say("The earthquake is over.")
            return
        cls = type(self.tool)
        backup = self.tool.icon_backup()
        self.say("The icons are flying...")

        def work():
            with cls.icon_lock:
                if self._abort.is_set():
                    return 0
                desk = cls.desktop_factory()
                try:
                    return se.scramble_icons(desk, backup, should_stop=self._abort.is_set)
                finally:
                    getattr(desk, "close", lambda: None)()

        def done(n, error):
            if not self.ok():
                return
            if self._abort.is_set():
                return                                           # the failsafe already put everything back
            se.clear_pending(backup)                             # it finished properly: nothing to put back by itself
            self._set_active(False)
            if error is not None:
                self.say(str(error) if isinstance(error, se.DesktopError) else "The desktop icons couldn't be moved.", True)
            else:
                self.say(f"The earthquake threw {n} desktop icons around. Use the button below to put them back.")
            self.refresh_restore()

        self.tool.background(work, done)

    # ---- failsafe 2: whoever gets out of the earthquake anyway has their desktop put back at once
    def leave_failsafe(self):
        """The screen is being left (or Toolbox closed) while the earthquake is on: stop it and send the command that puts the
        desktop icons back. Returns True when there was an earthquake to stop."""
        if not self.active:
            return False
        self._abort.set()
        self.active = False
        self.shaking = False
        try:
            self.tool.sound.stop()
        except Exception:                                        # noqa: BLE001
            pass
        self._window_home()
        if self.shuffle:
            cls = type(self.tool)
            got = cls.icon_lock.acquire(timeout=8)               # the mover stops at the next icon; a stuck desktop is not waited for
            try:
                if got:
                    se.revert_quake(cls.desktop_factory, self.tool.icon_backup())
            finally:
                if got:
                    cls.icon_lock.release()
        return True

    def restore(self):
        if self.active:
            return
        cls = type(self.tool)

        def work():
            with cls.icon_lock:
                desk = cls.desktop_factory()
                try:
                    return se.restore_icons(desk, self.tool.icon_backup())
                finally:
                    getattr(desk, "close", lambda: None)()

        def done(n, error):
            if not self.ok():
                return
            if error is not None:
                self.say(str(error) if isinstance(error, se.DesktopError) else "The desktop icons couldn't be moved.", True)
            else:
                self.say(f"All {n} icons are back where they were.")
            self.refresh_restore()

        self.tool.background(work, done)

    def close(self):
        self.leave_failsafe()
        self.tool.sound.stop()
        self.tool.shake_stage(0, 0)
        super().close()


# ------------------------------------------------------------------------------------------------ random fact
class FactApp(App):
    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.lib = tool.fact_library()
        self.fetching = False
        tk.Label(self.frame, text="Did you know?", font=("Segoe UI", 14, "bold")).pack(pady=(14, 6))
        self.text = tk.Label(self.frame, text="", font=("Segoe UI", 13), wraplength=520, justify="center", height=6)
        self.text.pack(padx=20, pady=6)
        row = tk.Frame(self.frame)
        row.pack(pady=6)
        self.next_btn = tk.Button(row, text="Another fact", width=14, command=self.show)
        self.next_btn.pack(side="left", padx=4)
        tk.Button(row, text="Copy", command=self.copy).pack(side="left", padx=4)
        self.info = tk.Label(self.frame, text="", fg="#888888", wraplength=520, justify="center")
        self.info.pack(pady=4)
        self.current = None
        self.show()
        self.top_up()

    def show(self):
        f = self.lib.next_fact()
        if f is None:
            self.current = None
            self.text.config(text="Getting facts from the internet for the first time...")
            if not self.fetching:
                self.top_up(first=True)
            return
        self.current = f
        self.text.config(text=f["text"])
        self.info.config(text=f"Source: {f['source']}   -   {self.lib.size} facts in your library")

    def top_up(self, first=False):
        if self.fetching:
            return
        self.fetching = True
        lib = self.lib

        def work():
            return lib.fetch_more(3 if first else 8, cancel=self.tool.cancel)

        def done(got, error):
            self.fetching = False
            if not self.ok():
                return
            if self.current is None:
                if lib.size:
                    self.show()
                else:
                    self.text.config(text="The first facts have to come from the internet, and it didn't work. Check your "
                                          "connection and press \"Another fact\".")
            else:
                self.info.config(text=f"Source: {self.current['source']}   -   {lib.size} facts in your library")
            if first and self.ok():
                self.top_up()                                   # the first few are in: now grow the library properly

        self.tool.background(work, done)

    def copy(self):
        if self.current:
            self.tool.clipboard_clear()
            self.tool.clipboard_append(self.current["text"])

    def close(self):
        self.lib.save()
        super().close()


# ------------------------------------------------------------------------------------------------ magic 8 ball
class BallApp(App):
    W = 380
    FADE = 1.4

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.detector = se.ShakeDetector()
        self.base = dpi.px(self.W)
        self.canvas = tk.Canvas(self.frame, width=self.base, height=self.base, highlightthickness=0, bg=tool.palette()["surface"])
        self.canvas.pack(pady=(6, 4))
        self.canvas._own_bg = True
        resizer.make_resizable(self.canvas, key="silly.ball", min_size=(200, 200), wheel=True)
        self.hint = tk.Label(self.frame, text="Think of a question, then shake the ball: drag it back and forth with the "
                                              "mouse, or press the button.", wraplength=420)
        self.hint.pack()
        tk.Button(self.frame, text="Shake", width=12, command=self.shake).pack(pady=6)
        self.answer, self.last, self.state = "", None, "idle"        # idle | shaking | fading
        self.offset = (0, 0)
        self.t0 = 0.0
        self.dragging = False
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.motion)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.draw()
        self.later(FRAME_MS, self.tick)

    def press(self, e):
        self.dragging = True
        self.detector.reset()
        self.grab = (e.x, e.y)

    def motion(self, e):
        if not self.dragging:
            return
        dx = max(-40, min(40, e.x - self.grab[0]))
        dy = max(-40, min(40, e.y - self.grab[1]))
        if self.state != "shaking":
            self.offset = (dx, dy)
        if self.detector.feed(e.x, e.y, time.time()):
            self.dragging = False
            self.shake()

    def release(self, e):
        self.dragging = False
        if self.state != "shaking":
            self.offset = (0, 0)

    def shake(self):
        if self.state == "shaking":
            return False
        self.state, self.t0, self.answer = "shaking", time.time(), ""
        return True

    def tick(self):
        if not self.ok():
            return
        now = time.time()
        if self.state == "shaking":
            t = now - self.t0
            if t >= 0.9:
                self.answer = se.pick_answer(random, self.last)
                self.last = self.answer
                self.offset = (0, 0)
                self.state, self.t0 = "fading", now
            else:
                self.offset = (int(math.sin(t * 55) * 26 * (1 - t / 0.9)), int(math.cos(t * 43) * 18 * (1 - t / 0.9)))
        elif self.state == "fading" and now - self.t0 > self.FADE:
            self.state = "idle"
        self.draw()
        self.later(FRAME_MS, self.tick)

    def fade_level(self):
        if self.state == "fading":
            return min(1.0, (time.time() - self.t0) / self.FADE)
        return 1.0 if self.answer else 0.0

    def retheme(self):
        self.canvas.configure(bg=self.tool.palette()["surface"])
        self.draw()

    def draw(self):
        c = self.canvas
        c.delete("all")
        w, h, k = self.view(self.base)
        fk = k / max(1.0, dpi.SCALE)                                 # text sizes are points: Tk already scaled them by the dpi
        ox, oy = self.offset
        cx, cy, r = w / 2 + ox * k, h / 2 + oy * k, 150 * k
        c.configure(bg=self.tool.palette()["surface"])
        c.create_oval(cx - r + 14 * k, cy + r - 26 * k, cx + r - 14 * k, cy + r + 14 * k,
                      fill=_mix(self.tool.palette()["surface"], "#000000", 0.18), outline="")
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#0b0b0f", outline="#2a2a33", width=max(1, 3 * k))
        if self.answer or self.state == "shaking":
            wr = 78 * k
            c.create_oval(cx - wr, cy - wr, cx + wr, cy + wr, fill="#101a52", outline="#050818", width=max(1, 4 * k))
            if self.answer:
                tri = [(cx - 62 * k, cy - 42 * k), (cx + 62 * k, cy - 42 * k), (cx, cy + 66 * k)]
                c.create_polygon(sum(tri, ()), fill="#17247a", outline="")
                col = _mix("#17247a", "#cfe3ff", self.fade_level())
                c.create_text(cx, cy - 6 * k, text=self.answer, fill=col, font=("Segoe UI", max(7, round(12 * fk)), "bold"),
                              width=96 * k, justify="center")
        else:
            c.create_oval(cx - 70 * k, cy - 70 * k, cx + 70 * k, cy + 70 * k, fill="#f4f4f4", outline="")
            c.create_text(cx, cy, text="8", font=("Segoe UI", max(8, round(70 * fk)), "bold"), fill="#0b0b0f")


# ------------------------------------------------------------------------------------------------ fidget spinner
class SpinnerApp(App):
    W = 420

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.spin = se.Spinner()
        self.base = dpi.px(self.W)
        self.canvas = tk.Canvas(self.frame, width=self.base, height=self.base, highlightthickness=0, bg=tool.palette()["surface"])
        self.canvas.pack(pady=(6, 4))
        self.canvas._own_bg = True
        resizer.make_resizable(self.canvas, key="silly.spinner", min_size=(200, 200), wheel=True)
        self.rpm = tk.Label(self.frame, text="0 rpm", font=("Segoe UI", 12, "bold"))
        self.rpm.pack()
        row = tk.Frame(self.frame)
        row.pack(pady=6)
        tk.Button(row, text="Flick", width=10, command=lambda: self.spin.flick(random.choice((-1, 1)) * random.uniform(22, 34))).pack(side="left", padx=4)
        tk.Button(row, text="Stop", width=10, command=self.spin.grab).pack(side="left", padx=4)
        self.custom_btn = tk.Button(row, text="Customize...", width=12, command=self.customize)
        self.custom_btn.pack(side="left", padx=4)
        tk.Label(self.frame, text="Drag it round with the mouse and let go.", fg="#888888").pack()
        saved = tool.cfg.get("spinner")
        saved = saved if isinstance(saved, dict) else {}
        self.picture = saved.get("image") if saved.get("image") and os.path.isfile(str(saved.get("image"))) else ""
        self.mode = saved.get("mode") if saved.get("mode") in se.SPINNER_MODES else "middle"
        self.color = saved.get("color") if isinstance(saved.get("color"), str) and len(saved.get("color")) == 7 and saved.get("color").startswith("#") else ""
        self._disc = (None, None)                              # (path, diameter) -> the round picture that is turned
        self._photo = None
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.motion)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.dragging = False
        self.last_t = time.time()
        self.track = None
        self.later(FRAME_MS, self.tick)

    def _angle(self, e):
        w, h, _k = self.view(self.base)
        return math.atan2(e.y - h / 2, e.x - w / 2)

    def press(self, e):
        self.dragging = True
        self.spin.grab()
        self.track = (self._angle(e), time.time())

    def motion(self, e):
        if not self.dragging or self.track is None:
            return
        a, t = self._angle(e), time.time()
        pa, pt = self.track
        speed = se.drag_speed(pa, a, t - pt)
        self.spin.angle = (self.spin.angle + (a - pa + math.pi) % (2 * math.pi) - math.pi) % (2 * math.pi)
        self.spin.speed = max(-self.spin.MAX_SPEED, min(self.spin.MAX_SPEED, 0.5 * self.spin.speed + 0.5 * speed))
        self.track = (a, t)

    def release(self, e):
        self.dragging = False

    def tick(self):
        if not self.ok():
            return
        now = time.time()
        dt, self.last_t = now - self.last_t, now
        if self.dragging:
            if self.track and now - self.track[1] > 0.08:        # pointer held still: it isn't flung
                self.spin.speed = 0.0
        else:
            self.spin.step(dt)
        self.draw()
        self.rpm.config(text=f"{self.spin.rpm:.0f} rpm")
        self.later(FRAME_MS, self.tick)

    ARM = 118          # centre to the middle of a weight
    LOBE = 52          # radius of a weight
    HUB = 58           # radius of the middle
    ARM_W = 46         # thickness of an arm

    def retheme(self):
        self.canvas.configure(bg=self.tool.palette()["surface"])
        self.draw()

    def draw(self):
        """A three-armed fidget spinner: a body in the theme colour, three weights with a see-through hole, a bearing."""
        pal = self.tool.palette()
        bg, body = pal["surface"], (self.color or pal["accent"])
        edge = _mix(body, "#000000", 0.45)
        light = _mix(body, "#ffffff", 0.35)
        c = self.canvas
        c.configure(bg=bg)
        c.delete("all")
        w, h, k = self.view(self.base)
        cx, cy = w / 2, h / 2
        ARM, LOBE, HUB, ARM_W = self.ARM * k, self.LOBE * k, self.HUB * k, self.ARM_W * k
        a = self.spin.angle
        if self.picture and self.mode == "only":                 # the picture alone, round, turning
            if self.draw_picture(cx, cy, (ARM + LOBE) * 0.92, a, edge, max(2, 5 * k)):
                return

        def tips(angle):
            return [(cx + math.cos(angle + j * 2.0943951) * ARM, cy + math.sin(angle + j * 2.0943951) * ARM)
                    for j in range(3)]

        if abs(self.spin.speed) > 10:                            # a faint blur trailing behind when it goes fast
            ghost = _mix(bg, body, 0.16)
            for j in (3, 2, 1):
                for (x, y) in tips(a - math.copysign(0.09 * j, self.spin.speed)):
                    c.create_line(cx, cy, x, y, width=ARM_W + 6 * k, fill=ghost, capstyle="round")
                    c.create_oval(x - LOBE, y - LOBE, x + LOBE, y + LOBE, fill=ghost, outline="")
        pts = tips(a)
        for (x, y) in pts:                                       # outline layer
            c.create_line(cx, cy, x, y, width=ARM_W + 8 * k, fill=edge, capstyle="round")
        for (x, y) in pts:
            r = LOBE + 4 * k
            c.create_oval(x - r, y - r, x + r, y + r, fill=edge, outline="")
        r = HUB + 4 * k
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=edge, outline="")
        for (x, y) in pts:                                       # body layer
            c.create_line(cx, cy, x, y, width=ARM_W, fill=body, capstyle="round")
        for (x, y) in pts:
            c.create_oval(x - LOBE, y - LOBE, x + LOBE, y + LOBE, fill=body, outline="")
        c.create_oval(cx - HUB, cy - HUB, cx + HUB, cy + HUB, fill=body, outline="")
        for (x, y) in pts:                                       # a shine on each arm
            dx, dy = x - cx, y - cy
            n = math.hypot(dx, dy) or 1
            nx, ny = -dy / n, dx / n
            c.create_line(cx + dx * .42 + nx * 9 * k, cy + dy * .42 + ny * 9 * k, cx + dx * .72 + nx * 9 * k,
                          cy + dy * .72 + ny * 9 * k, width=5 * k, fill=light, capstyle="round")
        ring = max(1, 3 * k)
        for (x, y) in pts:                                       # the weights: a steel ring around a hole you can see through
            c.create_oval(x - 36 * k, y - 36 * k, x + 36 * k, y + 36 * k, fill="#c9d1dc", outline="#6b7686", width=ring)
            c.create_oval(x - 25 * k, y - 25 * k, x + 25 * k, y + 25 * k, fill=bg, outline="#6b7686", width=ring)
        c.create_oval(cx - 40 * k, cy - 40 * k, cx + 40 * k, cy + 40 * k, fill="#d9dee6", outline="#6b7686", width=ring)   # the bearing
        c.create_oval(cx - 27 * k, cy - 27 * k, cx + 27 * k, cy + 27 * k, fill="#9aa4b2", outline="#6b7686", width=max(1, 2 * k))
        c.create_oval(cx - 14 * k, cy - 14 * k, cx + 14 * k, cy + 14 * k, fill=bg, outline="#6b7686", width=ring)
        if self.picture and self.mode == "middle":               # the picture on the middle of the spinner
            self.draw_picture(cx, cy, 42 * k, a, "#6b7686", ring)

    def draw_picture(self, cx, cy, radius, angle, edge, ring):
        """The chosen picture as a disc of this radius, turned with the spinner. False when it cannot be shown."""
        try:
            from PIL import ImageTk
            d = int(radius * 2)
            if self._disc[0] != (self.picture, d):
                self._disc = ((self.picture, d), se.spinner_disc(self.picture, d))
            disc = self._disc[1]
            if disc is None:
                return False
            self._photo = ImageTk.PhotoImage(se.rotate_disc(disc, angle))
        except Exception:                                        # noqa: BLE001 - a picture that fails shows the plain spinner
            return False
        self.canvas.create_image(cx, cy, image=self._photo)
        self.canvas.create_oval(cx - radius, cy - radius, cx + radius, cy + radius, outline=edge, width=ring)
        return True

    # ---- the Customize window
    def save_look(self):
        self.tool.cfg["spinner"] = {"image": self.picture, "mode": self.mode, "color": self.color}
        self.tool.save()

    def customize(self):
        from tkinter import colorchooser, filedialog, messagebox
        win = tk.Toplevel(self.tool)
        win.title("Customize the fidget spinner")
        win.transient(self.tool.winfo_toplevel())
        win.resizable(False, False)
        box = tk.Frame(win)
        box.pack(padx=16, pady=14)
        tk.Label(box, text="Put your own picture on the spinner. It turns with it.", anchor="w").pack(fill="x")
        info = tk.Label(box, anchor="w", fg="#888888")
        info.pack(fill="x", pady=(4, 8))
        mode = tk.StringVar(value=self.mode)

        def refresh():
            info.config(text=("Picture: " + os.path.basename(self.picture)) if self.picture else "No picture chosen yet.")
            state = "normal" if self.picture else "disabled"
            for b in (m1, m2, remove):
                b.config(state=state)
            self.draw()

        def choose():
            path = filedialog.askopenfilename(parent=win, title="Picture for the spinner", filetypes=[
                ("Pictures", "*.png *.jpg *.jpeg *.webp *.bmp *.gif"), ("All files", "*.*")])
            if not path:
                return
            try:
                kept = se.prepare_spinner_picture(path, os.path.join(self.tool.data_dir, "spinner_picture.png"))
            except se.SillyError as e:
                messagebox.showerror("Fidget spinner", str(e), parent=win)
                return
            self.picture, self._disc = kept, (None, None)
            self.save_look()
            refresh()

        def remove_picture():
            self.picture, self._disc = "", (None, None)
            try:
                os.remove(os.path.join(self.tool.data_dir, "spinner_picture.png"))
            except OSError:
                pass
            self.save_look()
            refresh()

        def set_mode():
            self.mode = mode.get()
            self.save_look()
            self.draw()

        def pick_color():
            got = colorchooser.askcolor(color=self.color or self.tool.palette()["accent"], parent=win, title="Colour of the spinner")
            if got and got[1]:
                self.color = got[1]
                self.save_look()
                self.draw()

        def reset_color():
            self.color = ""
            self.save_look()
            self.draw()

        row = tk.Frame(box)
        row.pack(fill="x")
        tk.Button(row, text="Choose a picture...", command=choose).pack(side="left")
        remove = tk.Button(row, text="Remove the picture", command=remove_picture)
        remove.pack(side="left", padx=6)
        m1 = tk.Radiobutton(box, text="On the middle of the spinner", variable=mode, value="middle", command=set_mode, anchor="w")
        m1.pack(fill="x", pady=(10, 0))
        m2 = tk.Radiobutton(box, text="Only the picture (a round disc that spins)", variable=mode, value="only", command=set_mode, anchor="w")
        m2.pack(fill="x")
        crow = tk.Frame(box)
        crow.pack(fill="x", pady=(10, 0))
        tk.Button(crow, text="Colour of the spinner...", command=pick_color).pack(side="left")
        tk.Button(crow, text="Back to the theme colour", command=reset_color).pack(side="left", padx=6)
        tk.Button(box, text="Close", width=10, command=win.destroy).pack(anchor="e", pady=(12, 0))
        win.customize_parts = {"choose": choose, "remove": remove_picture, "mode": mode, "set_mode": set_mode, "color": pick_color,
                               "reset_color": reset_color}
        refresh()
        try:
            from toolbox_app import theme
            if theme.LAST_PAL:
                theme.apply_theme_tree(win, theme.LAST_PAL)
        except Exception:                                        # noqa: BLE001
            pass
        self.custom_win = win
        return win


# ------------------------------------------------------------------------------------------------ random GIF
def bind_enlarge(widget, command):
    """Clicking the picture, or turning the mouse wheel over it, opens it big."""
    widget.bind("<Button-1>", lambda e: command())
    widget.bind("<MouseWheel>", lambda e: command() if e.delta > 0 else None)
    widget.bind("<Button-4>", lambda e: command())                         # Linux wheel up


class PictureView:
    """A picture (or animated GIF) shown in a label, scaled to fit; the animation runs until it is replaced."""

    def __init__(self, app, label, box=(560, 380)):
        self.app, self.label, self.box = app, label, box
        self.frames, self.delays, self.index, self.job = [], [], 0, None
        self.photos = []

    def stop(self):
        if self.job is not None:
            try:
                self.app.tool.after_cancel(self.job)
            except Exception:                                    # noqa: BLE001
                pass
            self.job = None

    def show(self, frames, delays):
        """frames: PIL images (RGBA)."""
        from PIL import ImageTk
        self.stop()
        bw, bh = dpi.px(self.box[0]), dpi.px(self.box[1])
        self.photos = []
        for f in frames:
            k = min(bw / float(f.width), bh / float(f.height))
            g = f.resize((max(1, int(f.width * k)), max(1, int(f.height * k)))) if abs(k - 1) > 0.01 else f
            self.photos.append(ImageTk.PhotoImage(g))
        self.delays, self.index = list(delays), 0
        self.label.config(image=self.photos[0], text="")
        if len(self.photos) > 1:
            self.job = self.app.tool.after(self.delays[0], self._next)

    def _next(self):
        self.job = None
        if not self.app.ok() or len(self.photos) < 2:
            return
        self.index = (self.index + 1) % len(self.photos)
        try:
            self.label.config(image=self.photos[self.index])
        except tk.TclError:
            return
        self.job = self.app.tool.after(self.delays[self.index], self._next)

    def clear(self, text=""):
        self.stop()
        self.photos = []
        self.label.config(image="", text=text)


def _probe_video(path):
    """(ffmpeg path, info) for a video file: size, frame rate, duration, has sound. Raises SillyError."""
    import subprocess
    from toolbox_app import core, viewer
    ffmpeg = core.find_ffmpeg()
    if not ffmpeg:
        raise se.SillyError("Playing videos needs ffmpeg, which wasn't found.")
    try:
        out = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, timeout=20,
                             creationflags=viewer.NO_WINDOW)
    except Exception as e:                                       # noqa: BLE001
        raise se.SillyError("That video couldn't be read.") from e
    info = viewer.parse_probe((out.stderr or b"").decode("utf-8", errors="replace"))
    if not info["video"]:
        raise se.SillyError("There's no picture in that file.")
    return ffmpeg, info


def fmt_clock(seconds):
    seconds = max(0, int(seconds))
    return "%d:%02d" % (seconds // 60, seconds % 60)


class InlineMedia:
    """Where a random picture, GIF or video is shown, right inside the Silly window (no separate viewer).
    A picture or GIF goes through PictureView; a video is decoded by ffmpeg into this label with its sound, and gets a
    small bar (pause, position, volume). The sound is the clock the picture follows."""

    def __init__(self, app, parent, box=(560, 380)):
        self.app = app
        self.box = box
        self.label = tk.Label(parent, text="", compound="center", cursor="hand2")
        self.pictures = PictureView(app, self.label, box)
        self.bar = tk.Frame(parent)
        self.play_btn = tk.Button(self.bar, text="Pause", width=7, command=self.toggle)
        self.play_btn.pack(side="left")
        self.scale = ttk.Scale(self.bar, from_=0, to=1, length=260)
        self.scale.pack(side="left", padx=8)
        self.scale.bind("<ButtonPress-1>", lambda e: setattr(self, "_drag", True))
        self.scale.bind("<ButtonRelease-1>", self._seek_released)
        self.time_label = tk.Label(self.bar, text="0:00 / 0:00", width=12)
        self.time_label.pack(side="left")
        tk.Label(self.bar, text="Volume").pack(side="left", padx=(8, 2))
        vol = app.tool.cfg.get("silly_volume", 60)
        try:
            vol = max(0, min(100, int(vol)))
        except (TypeError, ValueError):
            vol = 60
        self.volume = tk.IntVar(value=vol)
        ttk.Scale(self.bar, from_=0, to=100, variable=self.volume, length=90, command=self._volume_changed).pack(side="left")
        self.path = None
        self.info = None
        self.video = self.audio = None
        self.pending = None
        self.playing = False
        self.base = 0.0
        self._fb_t0 = None
        self._fb_base = 0.0
        self._last_clock = 0.0
        self._job = None
        self._drag = False
        self._ui = 0.0
        self._photo = None
        self.ffmpeg = None
        self.generation = 0

    # ---- pictures / GIFs
    def show_frames(self, frames, delays):
        self.stop_video()
        self.pictures.show(frames, delays)

    def clear(self, text=""):
        self.stop_video()
        self.pictures.clear(text)

    def set_box(self, box):
        self.box = box
        self.pictures.box = box

    def is_video(self):
        return self.video is not None or self.path is not None

    # ---- video
    def play(self, path, done=None):
        """Probe the file (off the window's thread) and start playing it in the label."""
        cls = type(self.app.tool)
        self.stop_video()
        self.pictures.clear("")
        self.path = path
        self.generation += 1
        gen = self.generation

        def work():
            return cls.probe_video(path)

        def finished(result, error):
            if not self.app.ok() or gen != self.generation:
                return
            if error is not None:
                self.path = None
                if done:
                    done(error)
                return
            self.ffmpeg, self.info = result
            self.start(0.0)
            self.bar.pack(pady=(2, 0))
            if done:
                done(None)

        self.app.tool.background(work, finished)

    def video_box(self):
        from toolbox_app import viewer
        return viewer.video_size(self.info, dpi.px(self.box[0]), dpi.px(self.box[1]))

    def start(self, at):
        """(Re)start the picture and sound at `at` seconds."""
        from toolbox_app import viewer
        self._close_streams()
        cls = type(self.app.tool)
        self.base = at
        self.pending = None
        self._fb_t0 = None
        self._fb_base = at
        self._last_clock = at
        self.playing = True
        w, h = self.video_box()
        self.video = viewer.VideoStream(self.ffmpeg, self.path, w, h, self.info["fps"], at)
        if self.info["audio"]:
            self.audio = viewer.AudioStream(self.ffmpeg, self.path, at, self._gain(), backend=cls.audio_backend)
        self.play_btn.config(text="Pause")
        dur = float(self.info.get("duration") or 0)
        self.scale.config(to=max(1.0, dur))
        self._schedule()

    def _gain(self):
        return max(0.0, min(1.0, self.volume.get() / 100.0))

    def _volume_changed(self, _v=None):
        self.app.tool.cfg["silly_volume"] = int(self.volume.get())
        if self.audio is not None:
            self.audio.volume = self._gain()

    def _close_streams(self):
        for s in (self.video, self.audio):
            if s is not None:
                s.close()
        self.video = self.audio = None
        self.pending = None
        if self._job is not None:
            try:
                self.app.tool.after_cancel(self._job)
            except Exception:                                    # noqa: BLE001
                pass
            self._job = None

    def stop_video(self):
        """Stop the video and its sound and hide the bar (what stays in the label is cleared by the caller)."""
        self.generation += 1
        self._close_streams()
        self.playing = False
        self.path = None
        self.info = None
        self._photo = None
        try:
            self.bar.pack_forget()
        except tk.TclError:
            pass

    def toggle(self):
        if self.video is None:
            return False
        self.playing = not self.playing
        if self.audio is not None:
            self.audio.paused = not self.playing
        if not self.playing:
            self._fb_t0 = None
        self.play_btn.config(text="Pause" if self.playing else "Play")
        return True

    def position(self):
        return self._last_clock

    def seek(self, t):
        if self.video is None:
            return False
        dur = float(self.info.get("duration") or 0)
        t = max(0.0, min(t, max(0.0, dur - 0.5))) if dur else max(0.0, t)
        self.start(t)
        return True

    def _seek_released(self, _e=None):
        self._drag = False
        if self.video is not None:
            self.seek(float(self.scale.get()))

    def restart_resized(self):
        """The box changed: run the video again at the new size from where it is."""
        if self.video is not None and self.info:
            was = self.playing
            at = self._last_clock
            self.start(at)
            if not was:
                self.toggle()

    def _clock(self):
        a = self.audio
        if a is not None and not a.error and not a.ended:
            if a.written <= 0:
                return self.base                                  # the sound hasn't started yet: hold the first picture
            return a.position()
        if self._fb_t0 is None:
            self._fb_t0, self._fb_base = time.perf_counter(), self._last_clock
        return self._fb_base + (time.perf_counter() - self._fb_t0)

    def _schedule(self):
        if self._job is None:
            self._job = self.app.tool.after(8, self._tick)

    def _tick(self):
        self._job = None
        if not self.app.ok() or self.video is None:
            return
        import queue
        if self.playing:
            now = self._clock()
            self._last_clock = now
            latest, ended = None, False
            item = self.pending
            while True:
                if item is None:
                    try:
                        item = self.video.frames.get_nowait()
                    except queue.Empty:
                        break
                    if item is None:
                        ended = True
                        break
                if item[0] <= now + 0.004:
                    latest, item = item, None
                    continue
                break
            self.pending = item
            if latest is not None:
                self._draw(latest[1])
            if ended:
                self.start(0.0)                                   # a short clip: play it again
                return
            t = time.perf_counter()
            if t - self._ui > 0.2:
                self._ui = t
                dur = float(self.info.get("duration") or 0)
                self.time_label.config(text="%s / %s" % (fmt_clock(now), fmt_clock(dur)))
                if not self._drag:
                    self.scale.set(min(now, max(1.0, dur)))
        self._schedule()

    def _draw(self, data):
        from PIL import Image, ImageTk
        w, h = self.video_box()
        try:
            img = Image.frombytes("RGB", (w, h), data)
            self._photo = ImageTk.PhotoImage(img)
            self.label.config(image=self._photo, text="")
        except Exception:                                        # noqa: BLE001
            pass

    def close(self):
        self.stop_video()
        self.pictures.stop()


def sniff_ext(data):
    """.gif / .png / .webp / .jpg for the bytes of a picture."""
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ".jpg"


def big_box(app, small):
    """The size the picture may have when it is "Bigger": nearly all of the app's area."""
    try:
        w, h = app.frame.winfo_width(), app.frame.winfo_height()
    except tk.TclError:
        return small
    w, h = int(w / dpi.px(1)), int(h / dpi.px(1))
    return (max(small[0], w - 40), max(small[1], h - 190))


class GifApp(App):
    """A random GIF: a cat, a reaction (nekos.best), anime reactions (waifu.pics), a duck, or a search of Giphy / Klipy
    (those two need your own free key). Everything is shown right here; the file is never kept unless you save it."""
    SMALL = (560, 380)

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.busy, self.data, self.link, self.ext = False, None, "", ".gif"
        self.big = False
        self.small_frames = None
        choices = ([label for _k, label in se.GIF_SOURCES] + [se.TRUE_RANDOM_LABEL] + list(sm.EXTRA_SOURCES)
                   + [r.capitalize() for r in se.REACTIONS])
        saved = tool.cfg.get("gif_source")
        self.source = tk.StringVar(value=saved if saved in choices else choices[0])
        self.query = tk.StringVar(value=str(tool.cfg.get("gif_query", "")))
        top = tk.Frame(self.frame)
        top.pack(fill="x", pady=(8, 4))
        self.new_btn = tk.Button(top, text="Another GIF", width=14, command=self.fetch)
        self.new_btn.pack(side="left")
        self.save_btn = tk.Button(top, text="Save...", command=self.save, state="disabled")
        self.save_btn.pack(side="left", padx=6)
        self.copy_btn = tk.Button(top, text="Copy link", command=self.copy_link, state="disabled")
        self.copy_btn.pack(side="left")
        self.big_btn = tk.Button(top, text="Bigger", command=self.enlarge, state="disabled")
        self.big_btn.pack(side="left", padx=6)
        self.combo = ttk.Combobox(top, textvariable=self.source, values=choices, width=26, state="readonly")
        self.combo.pack(side="right")
        tk.Label(top, text="Kind").pack(side="right", padx=6)
        self.combo.bind("<<ComboboxSelected>>", lambda e: self.source_changed())
        row = tk.Frame(self.frame)
        row.pack(fill="x", pady=(0, 2))
        tk.Label(row, text="Search words (Giphy / Klipy):").pack(side="left")
        self.entry = tk.Entry(row, textvariable=self.query, width=30)
        self.entry.pack(side="left", padx=6)
        self.entry.bind("<Return>", lambda e: self.fetch())
        self.key_note = tk.Label(row, text="", fg="#888888")
        self.key_note.pack(side="left")
        keys = tk.Frame(self.frame)
        keys.pack(fill="x", pady=(0, 2))
        tk.Label(keys, text="Giphy key:").pack(side="left")
        self.giphy_var = tk.StringVar(value=type(tool).gif_key(sm.GIPHY_KEY_CFG))
        self.giphy_entry = tk.Entry(keys, textvariable=self.giphy_var, width=22, show="*")
        self.giphy_entry.pack(side="left", padx=(4, 10))
        tk.Label(keys, text="Klipy key:").pack(side="left")
        self.klipy_var = tk.StringVar(value=type(tool).gif_key(sm.KLIPY_KEY_CFG))
        self.klipy_entry = tk.Entry(keys, textvariable=self.klipy_var, width=22, show="*")
        self.klipy_entry.pack(side="left", padx=(4, 6))
        self.keys_btn = tk.Button(keys, text="Save keys", command=self.save_keys)
        self.keys_btn.pack(side="left")
        tk.Label(keys, text="(free keys: giphy.com/developers, partner.klipy.com)", fg="#888888").pack(side="left", padx=8)
        self.pic_holder = tk.Frame(self.frame)
        self.pic_holder.pack(pady=6, expand=True)
        self.media = InlineMedia(self, self.pic_holder, self.SMALL)
        self.pic = self.media.label
        self.pic.config(text="Press \"Another GIF\".")
        self.pic.pack()
        bind_enlarge(self.pic, self.enlarge)
        self.view_ = self.media.pictures
        self.note = tk.Label(self.frame, text="", fg="#888888", wraplength=520)
        self.note.pack()
        self.status = tk.Label(self.frame, text="", anchor="w", fg="#888888")
        self.status.pack(fill="x")
        self.source_changed(fetch=False)
        self.fetch()

    # ---- what is picked
    def uses_search(self):
        return self.source.get() in sm.SEARCH_SOURCES

    def source_changed(self, fetch=True):
        self.entry.config(state="normal" if self.uses_search() else "disabled")
        label = self.source.get()
        cls = type(self.tool)
        if label in sm.SEARCH_SOURCES:
            cfg_key = sm.GIPHY_KEY_CFG if label == sm.LABEL_GIPHY else sm.KLIPY_KEY_CFG
            self.key_note.config(text="" if cls.gif_key(cfg_key) else "Needs your free key (type it below).")
        else:
            self.key_note.config(text="")

    def save_keys(self):
        """The Giphy and Klipy keys typed here are kept (the same ones Settings > Your data shows)."""
        giphy, klipy = self.giphy_var.get().strip(), self.klipy_var.get().strip()
        save_config({sm.GIPHY_KEY_CFG: giphy, sm.KLIPY_KEY_CFG: klipy})
        self.source_changed(fetch=False)
        self.status.config(text="Keys saved." if giphy or klipy else "Keys cleared.", fg="#2e8b57")
        return True

    def kind(self):
        """What to fetch: ('cats'|'reaction'|'anime'|'duck'|'giphy'|'klipy', reaction name or None)."""
        label = self.source.get()
        if label == se.GIF_SOURCES[0][1]:
            return "cats", None
        if label == se.GIF_SOURCES[1][1]:
            return "reaction", None
        if label == se.TRUE_RANDOM_LABEL:
            cls = type(self.tool)
            return sm.true_random(bool(cls.gif_key(sm.GIPHY_KEY_CFG)), bool(cls.gif_key(sm.KLIPY_KEY_CFG)))
        if label == sm.LABEL_ANIME:
            return "anime", None
        if label == sm.LABEL_DUCKS:
            return "duck", None
        if label == sm.LABEL_GIPHY:
            return "giphy", None
        if label == sm.LABEL_KLIPY:
            return "klipy", None
        return "reaction", label.lower()

    def find(self, kind, name, query, cls):
        """(gif address, note) for one pick - runs on the worker thread."""
        if kind == "cats":
            return se.CAT_GIF_URL + "?t=%d" % int(time.time() * 1000), "A random cat"
        if kind == "reaction":
            api, which = se.reaction_url(name)
            url, who = se.parse_reaction(cls.gif_json(api))
            return url, which.capitalize() + (f" - from {who}" if who else "")
        if kind == "anime":
            api, which = sm.waifu_url(name)
            return sm.parse_url_field(cls.gif_json(api)), "Anime: " + which
        if kind == "duck":
            return sm.parse_url_field(cls.gif_json(sm.DUCK_API)), "A random duck"
        if kind == "giphy":
            key = cls.gif_key(sm.GIPHY_KEY_CFG)
            if not query:
                found = sm.parse_giphy(cls.gif_json(sm.giphy_url(key)))
            else:
                total = sm.giphy_total(cls.gif_json(sm.giphy_url(key, query, 0, limit=1)))
                if total <= 0:
                    raise se.SillyError("Giphy found nothing for \"%s\"." % query)
                off = random.randrange(min(total, 400))
                found = sm.parse_giphy(cls.gif_json(sm.giphy_url(key, query, off, limit=1)))
            if not found:
                raise se.SillyError("Giphy found nothing for \"%s\"." % query if query else "Giphy had nothing to show.")
            url, title = random.choice(found)
            return url, "Powered by GIPHY" + (" - " + title if title else "")
        key = cls.gif_key(sm.KLIPY_KEY_CFG)
        page = random.randint(1, 3)
        found, _more = sm.parse_klipy(cls.gif_json(sm.klipy_url(key, query, page)))
        if not found and page > 1:
            found, _more = sm.parse_klipy(cls.gif_json(sm.klipy_url(key, query, 1)))
        if not found:
            raise se.SillyError("Klipy found nothing for \"%s\"." % query if query else "Klipy had nothing to show.")
        url, title = random.choice(found)
        return url, "Powered by Klipy" + (" - " + title if title else "")

    def fetch(self):
        if self.busy:
            return False
        kind, name = self.kind()
        true_random = self.source.get() == se.TRUE_RANDOM_LABEL
        # the search words belong to the Giphy / Klipy search only: "True random" never uses them (words left over from an
        # earlier search used to make Giphy / Klipy say "found nothing" now and then)
        query = " ".join(self.query.get().split()) if kind in ("giphy", "klipy") and not true_random else ""
        if kind in ("giphy", "klipy") and not type(self.tool).gif_key(sm.GIPHY_KEY_CFG if kind == "giphy" else sm.KLIPY_KEY_CFG):
            self.status.config(text="%s needs your own free API key: type it in the key field and press Save keys." % kind.capitalize(), fg="#d9534f")
            return False
        self.tool.cfg["gif_source"] = self.source.get()
        self.tool.cfg["gif_query"] = self.query.get()
        self.busy = True
        self.new_btn.config(state="disabled")
        self.status.config(text="Finding a GIF...", fg="#888888")
        cls = type(self.tool)
        self.leave_big()

        def one(k, n, q):
            url, note = self.find(k, n, q, cls)
            data = cls.media_get(url)
            if k == "cats" and not se.is_gif_data(data):
                raise se.SillyError("That wasn't a GIF. Try again.")
            frames, delays = se.gif_frames(data)
            return data, url, note, frames, delays

        def work():
            if not true_random:
                try:
                    return one(kind, name, query)
                except se.SillyError as e:
                    if kind != "cats" or "wasn't a GIF" not in str(e):
                        raise
                    return one(kind, name, query)                 # the cat site now and then sends a video: one more try
            # "True random": when one source fails or sends something unusable, the next source is tried, so a bad pick
            # (a slow site, a cat that is not a GIF, a rate limit) never shows up as an error while another source works
            cls_ = type(self.tool)
            order = [kind] + [k for k in sm.true_random_kinds(bool(cls_.gif_key(sm.GIPHY_KEY_CFG)), bool(cls_.gif_key(sm.KLIPY_KEY_CFG))) if k != kind]
            tail = order[1:]
            random.shuffle(tail)
            last = None
            for k in [kind] + tail:
                try:
                    return one(k, None, "")
                except se.SillyError as e:
                    last = e
                except Exception as e:                            # noqa: BLE001 - any odd answer: try the next source
                    last = se.SillyError("That GIF could not be read.")
            raise last if last is not None else se.SillyError("That didn't work.")

        def done(result, error):
            self.busy = False
            if not self.ok():
                return
            self.new_btn.config(state="normal")
            if error is not None:
                self.status.config(text=str(error) if isinstance(error, se.SillyError) else "That didn't work.", fg="#d9534f")
                return
            self.data, self.link, note, frames, delays = result
            self.ext = sniff_ext(self.data)
            self.note.config(text=note)
            self.status.config(text="")
            try:
                self.media.show_frames(frames, delays)
            except Exception:                                    # noqa: BLE001
                self.status.config(text="That GIF could not be shown.", fg="#d9534f")
                return
            self.small_frames = (frames, delays)
            self.save_btn.config(state="normal")
            self.copy_btn.config(state="normal")
            self.big_btn.config(state="normal")

        self.tool.background(work, done)
        return True

    # ---- bigger / smaller (in the window, no other window opens)
    def leave_big(self):
        if self.big:
            self.big = False
            self.media.set_box(self.SMALL)
            self.big_btn.config(text="Bigger")

    def enlarge(self):
        """Make the GIF fill the window (click it again to go back)."""
        if not self.data or self.busy:
            return False
        self.big = not self.big
        box = big_box(self, self.SMALL) if self.big else self.SMALL
        self.big_btn.config(text="Smaller" if self.big else "Bigger")
        self.media.set_box(box)
        if not self.big and self.small_frames:
            self.media.show_frames(*self.small_frames)
            return True
        data = self.data
        side = max(box[0], box[1])

        def work():
            return se.gif_frames(data, max_side=min(1280, int(side * dpi.px(1))))

        def done(result, error):
            if error is None and self.ok() and self.big and data is self.data:
                self.media.show_frames(*result)

        self.tool.background(work, done)
        return True

    def save(self, path=None):
        if not self.data:
            return False
        if path is None:
            from tkinter import filedialog
            path = filedialog.asksaveasfilename(parent=self.tool, title="Save this GIF", defaultextension=self.ext,
                                                filetypes=[("Picture", "*" + self.ext)], initialfile="silly" + self.ext)
        if not path:
            return False
        with open(path, "wb") as f:
            f.write(self.data)
        self.status.config(text="Saved.", fg="#2e8b57")
        return True

    def copy_link(self):
        if self.link:
            self.tool.clipboard_clear()
            self.tool.clipboard_append(self.link)
            self.status.config(text="Link copied.", fg="#2e8b57")
            return True
        return False

    def close(self):
        self.data = None
        self.media.close()
        super().close()


# ------------------------------------------------------------------------------------------------ random Rule 34 (18+)
class R34App(App):
    """A random picture, GIF or video from Rule 34 (needs "Show 18+ tools" on and your own free Rule 34 account key).
    Tick Xvideos / Pornhub to also pick from them: with tags they are searched by those tags, without tags a recent
    video is picked. Videos play inside this window. Nothing is kept: a video is deleted when you roll a new one,
    leave this tool or close Toolbox."""
    SMALL = (560, 400)

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.busy, self.post, self.data, self.kind = False, None, None, None
        self.video_path = None
        self.big = False
        self.small_frames = None
        cls = type(tool)
        if not cls.adult_on():
            tk.Label(self.frame, text="This one is 18+.\nSwitch on \"Show 18+ tools\" in Settings to use it.",
                     font=("Segoe UI", 12), justify="center").pack(pady=40)
            self.pic = None
            return
        if not cls.r34_ready():
            tk.Label(self.frame, text="This needs your own free Rule 34 user ID and API key.\nAdd them in Settings > "
                                      "Your data (or in the 18+ Scraper), then come back.",
                     font=("Segoe UI", 12), justify="center", wraplength=520).pack(pady=40)
            self.pic = None
            return
        top = tk.Frame(self.frame)
        top.pack(fill="x", pady=(8, 2))
        tk.Label(top, text="Tags (optional):").pack(side="left")
        self.tags = tk.StringVar(value=tool.cfg.get("r34_tags", ""))
        self.entry = tk.Entry(top, textvariable=self.tags, width=34)
        self.entry.pack(side="left", padx=6)
        self.entry.bind("<Return>", lambda e: self.fetch())
        from toolbox_app import tagsuggest
        self.suggest = tagsuggest.TagSuggest(self.entry, tool, lambda prefix: type(tool).tag_suggest(prefix))
        self.new_btn = tk.Button(top, text="Random", width=10, command=self.fetch)
        self.new_btn.pack(side="left")
        sites = tool.cfg.get("r34_sites")
        sites = [x for x in (sites if isinstance(sites, list) else []) if x in dict(se.ADULT_SITES)]
        self.site_vars = {key: tk.BooleanVar(value=key in sites) for key, _l in se.ADULT_SITES}
        opt = tk.Frame(self.frame)
        opt.pack(fill="x", pady=(0, 2))
        tk.Label(opt, text="Also pick from (tags are searched there too):", fg="#888888").pack(side="left")
        for key, label in se.ADULT_SITES:
            tk.Checkbutton(opt, text=label, variable=self.site_vars[key], command=self.sites_changed).pack(side="left", padx=(8, 0))
        row = tk.Frame(self.frame)
        row.pack(fill="x", pady=(2, 4))
        self.save_btn = tk.Button(row, text="Save...", command=self.save, state="disabled")
        self.save_btn.pack(side="left")
        self.open_btn = tk.Button(row, text="Open the post", command=self.open_post, state="disabled")
        self.open_btn.pack(side="left", padx=6)
        self.big_btn = tk.Button(row, text="Bigger", command=self.enlarge, state="disabled")
        self.big_btn.pack(side="left")
        self.pic_holder = tk.Frame(self.frame)
        self.pic_holder.pack(pady=6, expand=True)
        self.media = InlineMedia(self, self.pic_holder, self.SMALL)
        self.pic = self.media.label
        self.pic.config(text="Press \"Random\".")
        self.pic.pack()
        bind_enlarge(self.pic, self.enlarge)
        self.view_ = self.media.pictures
        self.status = tk.Label(self.frame, text="", anchor="w", fg="#888888", wraplength=540, justify="left")
        self.status.pack(fill="x")
        self.fetch()

    def chosen_sites(self):
        return [key for key, _l in se.ADULT_SITES if self.site_vars[key].get()]

    def sites_changed(self):
        self.tool.cfg["r34_sites"] = self.chosen_sites()

    # ---- nothing is kept
    def discard(self):
        """Stop playing and delete every temporary file of this tool (the last video)."""
        self.media.stop_video()
        self.video_path = None
        self.tool.temp.clear()

    def fetch(self):
        if self.busy or self.pic is None:
            return False
        cls = type(self.tool)
        if not cls.adult_on():                                   # switched off while this was open
            self.status.config(text="\"Show 18+ tools\" is off.", fg="#d9534f")
            return False
        query = " ".join(self.tags.get().split())
        self.tool.cfg["r34_tags"] = query
        sites = self.chosen_sites()
        self.discard()
        self.leave_big()
        self.busy = True
        self.new_btn.config(state="disabled")
        self.status.config(text="Finding something...", fg="#888888")

        def thumb_of(url):
            if not url:
                return None, None
            try:
                return se.gif_frames(cls.media_get(url), max_side=720)
            except se.SillyError:
                return None, None

        def work():
            note = ""
            pool = ["rule34"] + sites
            which = random.choice(pool)
            if which != "rule34":
                label = dict(se.ADULT_SITES)[which]
                try:
                    if query:
                        site, page, title = sm.adult_pick_search([which], query, cls.site_text, se.adult_parse_listing)
                    else:
                        site, page, title = se.adult_pick([which], cls.site_text)
                    info = cls.site_info(page)
                    frames, delays = thumb_of(info.get("thumb"))
                    post = {"site": site, "page_url": page, "title": info.get("title") or title}
                    return post, "site", None, frames, delays, "From %s: %s" % (label, post["title"] or page)
                except se.SillyError:
                    if "rule34" not in pool:
                        raise
                    note = "%s didn't answer, so this one is from Rule 34. " % label
            post = se.r34_pick(query, cls.r34_total, cls.r34_page, cls.r34_allowed)
            kind, url = se.r34_media(post)
            data = frames = delays = None
            if kind == "video":
                frames, delays = thumb_of(url)
            elif url:
                data = cls.media_get(url)
                frames, delays = se.gif_frames(data, max_side=720)
            return post, kind, data, frames, delays, note

        def done(result, error):
            self.busy = False
            if not self.ok():
                return
            self.new_btn.config(state="normal")
            if error is not None:
                self.status.config(text=str(error) if isinstance(error, (se.SillyError, ValueError)) else
                                   "That didn't work. Check your connection and key.", fg="#d9534f")
                return
            self.post, self.kind, self.data, frames, delays, note = result
            self.open_btn.config(state="normal")
            self.big_btn.config(state="normal", text="Play" if self.kind in ("video", "site") else "Bigger")
            self.save_btn.config(state="normal")
            self.small_frames = None
            if frames:
                try:
                    self.media.show_frames(frames, delays)
                    self.small_frames = (frames, delays)
                except Exception:                                # noqa: BLE001
                    self.media.clear("Couldn't show the picture.")
            else:
                self.media.clear("(no preview)")
            if self.kind in ("video", "site"):
                note += "A video - press \"Play\" (or click the picture) to watch it here."
            self.status.config(text=note.strip(), fg="#888888")

        self.tool.background(work, done)
        return True

    def post_url(self):
        if not self.post:
            return None
        if self.post.get("page_url"):
            return self.post["page_url"]
        return se.R34_PAGE_URL + str(self.post.get("id", ""))

    def open_post(self):
        url = self.post_url()
        if url:
            type(self.tool).opener(url)
            return True
        return False

    # ---- bigger / play (in this window)
    def is_video(self):
        return self.kind in ("video", "site")

    def leave_big(self):
        if self.big:
            self.big = False
            self.media.set_box(self.SMALL)
            if self.pic is not None:
                self.big_btn.config(text="Play" if self.is_video() and self.video_path is None else "Bigger")

    def enlarge(self):
        """A picture or GIF: fill the window (again = back). A video: download it to a temporary file and play it here;
        once it plays, the same button makes it bigger / smaller."""
        if not self.post or self.busy:
            return False
        if self.is_video() and self.video_path is None:
            return self.fetch_video(self.play_video)
        self.big = not self.big
        box = big_box(self, self.SMALL) if self.big else self.SMALL
        self.big_btn.config(text="Smaller" if self.big else "Bigger")
        self.media.set_box(box)
        if self.is_video():
            self.media.restart_resized()
            return True
        if not self.big and self.small_frames:
            self.media.show_frames(*self.small_frames)
            return True
        data = self.data
        if not data:
            return True
        side = max(box[0], box[1])

        def work():
            return se.gif_frames(data, max_side=min(1280, int(side * dpi.px(1))))

        def done(result, error):
            if error is None and self.ok() and self.big and data is self.data:
                self.media.show_frames(*result)

        self.tool.background(work, done)
        return True

    def play_video(self, path):
        self.video_path = path
        self.big_btn.config(text="Bigger")

        def started(error):
            if error is not None:
                self.status.config(text=str(error) if isinstance(error, se.SillyError) else "That video can't be played here.",
                                   fg="#d9534f")
        self.media.play(path, started)

    def fetch_video(self, then):
        """Download the video of this post to the temporary folder, then call then(path) (on the window's thread)."""
        cls = type(self.tool)
        post = self.post
        folder = self.tool.temp.folder()
        self.busy = True
        self.new_btn.config(state="disabled")
        self.status.config(text="Getting the video...", fg="#888888")

        def work():
            os.makedirs(folder, exist_ok=True)
            if post.get("page_url"):
                return cls.site_video(post["page_url"], folder)
            dest = os.path.join(folder, "r34_%s%s" % (post.get("id", int(time.time())), se.r34_file_ext(post)))
            if not os.path.exists(dest) or os.path.getsize(dest) == 0:
                cls.file_get(post["file_url"], dest)
            return dest

        def done(path, error):
            self.busy = False
            if not self.ok():
                return
            self.new_btn.config(state="normal")
            if error is not None:
                self.status.config(text=str(error) if isinstance(error, se.SillyError) else "The video didn't download.",
                                   fg="#d9534f")
                return
            self.status.config(text="")
            then(path)

        self.tool.background(work, done)
        return True

    def save(self, path=None):
        if not self.post:
            return False
        video = self.is_video()
        if not video and not self.data:
            return False
        ext = se.r34_file_ext(self.post) if self.post.get("file_url") else (".mp4" if video else ".jpg")
        if path is None:
            from tkinter import filedialog
            path = filedialog.asksaveasfilename(parent=self.tool, title="Save this video" if video else "Save this picture",
                                                defaultextension=ext, initialfile="silly" + ext)
        if not path:
            return False
        if not video:
            with open(path, "wb") as f:
                f.write(self.data)
            self.status.config(text="Saved.", fg="#2e8b57")
            return True

        def copy(src):
            shutil.copyfile(src, path)
            self.status.config(text="Saved.", fg="#2e8b57")

        if self.video_path and os.path.exists(self.video_path):
            copy(self.video_path)
            return True
        return self.fetch_video(copy)

    def close(self):
        if self.pic is not None:
            self.discard()
            self.media.close()
            self.suggest.close()
        super().close()


# ------------------------------------------------------------------------------------------------ the wheel (like wheelofnames.com)
class WheelApp(App):
    """Type names (one per line), spin the wheel, get a winner. Wheels can be saved under a name and loaded again."""
    W = 460

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        cfg = tool.cfg.get("wheel") if isinstance(tool.cfg.get("wheel"), dict) else {}
        self.saved = se.clean_wheels(cfg.get("saved"))
        schemes = list(se.WHEEL_SCHEMES) + ["Theme"]
        self.scheme = tk.StringVar(value=cfg.get("scheme") if cfg.get("scheme") in schemes else "Vivid")
        self.remove_winner = tk.BooleanVar(value=bool(cfg.get("remove_winner", False)))
        self.show_odds = tk.BooleanVar(value=bool(cfg.get("show_odds", True)))
        self._sig = None                                         # what the canvas items were built for
        self._arcs, self._texts = [], []
        self.rotation = 0.0
        self.spin_state = None                                   # (start, total, seconds, t0) while spinning
        self.winner = None
        self.history = []
        self.base = dpi.px(self.W)

        left = tk.Frame(self.frame)
        left.pack(side="left", fill="y", padx=(4, 8), pady=6)
        tk.Label(left, text="Names (one per line)", font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
        tk.Label(left, text="Odds: put | and a number after a name\n(Pizza | 3 is 3 times as likely)", fg="#888888",
                 anchor="w", justify="left").pack(fill="x")
        box = tk.Frame(left)
        box.pack(fill="both", expand=True, pady=4)
        self.text = tk.Text(box, width=24, height=14, wrap="none", undo=True)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        initial = cfg.get("text") if isinstance(cfg.get("text"), str) else "\n".join(se.WHEEL_DEFAULT)
        self.text.insert("1.0", initial)
        self.text.bind("<KeyRelease>", lambda e: self.changed())
        self.count = tk.Label(left, text="", fg="#888888", anchor="w")
        self.count.pack(fill="x")
        tools = tk.Frame(left)
        tools.pack(fill="x", pady=(4, 0))
        for label, fn in (("Shuffle", self.shuffle), ("Sort A-Z", self.sort), ("Equal odds", self.equal_odds),
                          ("Clear", self.clear)):
            tk.Button(tools, text=label, command=fn).pack(side="left", padx=(0, 4))
        tk.Label(left, text="Colours", anchor="w").pack(fill="x", pady=(8, 0))
        cb = ttk.Combobox(left, textvariable=self.scheme, values=schemes, width=14, state="readonly")
        cb.pack(anchor="w")
        cb.bind("<<ComboboxSelected>>", lambda e: (self.changed(), self.draw()))
        tk.Label(left, text="Saved wheels", anchor="w").pack(fill="x", pady=(8, 0))
        self.pick = tk.StringVar(value="")
        self.pick_cb = ttk.Combobox(left, textvariable=self.pick, values=sorted(self.saved), width=22, state="readonly")
        self.pick_cb.pack(anchor="w")
        self.pick_cb.bind("<<ComboboxSelected>>", lambda e: self.load(self.pick.get()))
        row = tk.Frame(left)
        row.pack(fill="x", pady=(4, 0))
        tk.Button(row, text="Save as...", command=self.save_as).pack(side="left", padx=(0, 4))
        tk.Button(row, text="Delete", command=self.delete_saved).pack(side="left", padx=(0, 4))
        tk.Button(row, text="New", command=self.new_wheel).pack(side="left")

        right = tk.Frame(self.frame)
        right.pack(side="left", fill="both", expand=True, pady=6)
        self.canvas = tk.Canvas(right, width=self.base, height=self.base, highlightthickness=0, bg=tool.palette()["surface"])
        self.canvas.pack(fill="both", expand=True)
        self.canvas._own_bg = True
        self.canvas.bind("<Button-1>", lambda e: self.spin())
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.result = tk.Label(right, text="", font=("Segoe UI", 15, "bold"), wraplength=460)
        self.result.pack(pady=(4, 0))
        ctl = tk.Frame(right)
        ctl.pack(pady=6)
        self.spin_btn = tk.Button(ctl, text="Spin", width=12, font=("Segoe UI", 11, "bold"), command=self.spin)
        self.spin_btn.pack(side="left", padx=4)
        tk.Checkbutton(ctl, text="Remove the winner", variable=self.remove_winner, command=self.changed).pack(side="left", padx=8)
        tk.Checkbutton(ctl, text="Show odds", variable=self.show_odds, command=self.changed).pack(side="left")
        self.past = tk.Label(right, text="", fg="#888888", wraplength=460, justify="left", anchor="w")
        self.past.pack(fill="x")
        self.last_t = time.time()
        self.update_count()
        self.later(FRAME_MS, self.tick)

    # ---- the names
    def lines(self):
        """The lines of the box, as typed (a name may end in "| 3")."""
        return se.wheel_entries(self.text.get("1.0", "end"))

    def items(self):
        return se.wheel_items(self.lines())

    def names(self):
        return [n for n, _ in self.items()]

    def weights(self):
        return [w for _, w in self.items()]

    def set_names(self, names):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", "\n".join(names))
        self.changed()

    def equal_odds(self):
        self.set_names(self.names())

    def changed(self):
        self.update_count()
        self.draw()
        self.persist()

    def update_count(self):
        n = len(self.names())
        odds = any(abs(w - 1.0) > 1e-9 for w in self.weights())
        self.count.config(text=f"{n} name{'s' if n != 1 else ''}" + (", odds set" if odds else "")
                          + ("  (the most is %d)" % se.WHEEL_MAX_ENTRIES if n >= se.WHEEL_MAX_ENTRIES else ""))

    def shuffle(self):
        lines = self.lines()
        random.shuffle(lines)
        self.set_names(lines)

    def sort(self):
        self.set_names(sorted(self.lines(), key=lambda x: se.wheel_item(x)[0].lower()))

    def clear(self):
        self.set_names([])

    # ---- saving
    def persist(self):
        self.tool.cfg["wheel"] = {"text": "\n".join(self.lines()), "scheme": self.scheme.get(),
                                  "remove_winner": bool(self.remove_winner.get()),
                                  "show_odds": bool(self.show_odds.get()), "saved": self.saved}

    def refresh_saved(self):
        self.pick_cb.configure(values=sorted(self.saved))

    def save_as(self, name=None):
        if name is None:
            from toolbox_app.menu import ask_name
            name = ask_name(self.tool, "Save wheel", "Name this wheel:", self.pick.get(), self.tool.theme_it,
                            hint="Saved wheels are kept on this computer.", max_chars=se.WHEEL_NAME_MAX)
        name = " ".join(str(name or "").split())[:se.WHEEL_NAME_MAX]
        if not name:
            return False
        if name not in self.saved and len(self.saved) >= se.WHEEL_MAX_WHEELS:
            return False
        self.saved[name] = {"entries": self.lines(), "scheme": self.scheme.get()}
        self.pick.set(name)
        self.refresh_saved()
        self.persist()
        self.tool.save()
        return True

    def load(self, name):
        item = self.saved.get(name)
        if item is None:
            return False
        self.scheme.set(item["scheme"])
        self.pick.set(name)
        self.set_names(item["entries"])
        self.result.config(text="")
        self.winner = None
        self.draw()
        return True

    def delete_saved(self):
        name = self.pick.get()
        if name in self.saved:
            del self.saved[name]
            self.pick.set("")
            self.refresh_saved()
            self.persist()
            return True
        return False

    def new_wheel(self):
        self.pick.set("")
        self.winner = None
        self.result.config(text="")
        self.set_names([])

    def close(self):
        self.persist()
        self.tool.save()
        super().close()

    # ---- spinning
    def spin(self):
        if self.spin_state is not None:
            return False
        n = len(self.names())
        if n < 2:
            self.result.config(text="Add at least 2 names.")
            return False
        total, seconds = se.wheel_plan()
        self.spin_state = (self.rotation, -total, seconds, time.time())      # minus: it turns clockwise
        self.winner = None
        self.result.config(text="")
        self.spin_btn.config(state="disabled")
        self.draw()
        return True

    def tick(self):
        if not self.ok():
            return
        t0 = time.perf_counter()
        st = self.spin_state
        if st is not None:
            start, total, seconds, began = st
            el = time.time() - began
            self.rotation = se.wheel_rotation_at(start, total, seconds, el)
            if el >= seconds:
                self.spin_state = None
                self.finish()
            else:
                self.draw()
        # a steady ~60 frames a second while turning (the time the drawing took is taken off the wait)
        spent = (time.perf_counter() - t0) * 1000.0
        self.later(max(1, int((SPIN_FRAME_MS if st is not None else FRAME_MS) - spent)), self.tick)

    def finish(self):
        items = self.items()
        i = se.wheel_index_weighted(self.rotation, [w for _, w in items])
        self.spin_btn.config(state="normal")
        if i is None:
            return
        self.winner = i
        name = items[i][0]
        self.result.config(text="\U0001F389 " + name)
        self.history = ([name] + self.history)[:12]
        self.past.config(text="Earlier: " + ", ".join(self.history[1:]) if len(self.history) > 1 else "")
        if self.remove_winner.get():
            self.later(1400, lambda: self.remove_index(i, name))
        self.draw()

    def remove_index(self, i, name):
        lines = self.lines()
        if i < len(lines) and se.wheel_item(lines[i])[0] == name and self.spin_state is None:
            del lines[i]
            self.winner = None
            self.set_names(lines)

    # ---- drawing
    def colors(self, n):
        return se.wheel_colors(self.scheme.get(), n, self.tool.palette()["accent"])

    def retheme(self):
        self.canvas.configure(bg=self.tool.palette()["surface"])
        self._sig = None
        self.draw()

    def draw(self):
        """Redraw the wheel. While it spins only the angles move: the slices and names are built once and then turned
        (deleting and rebuilding everything every frame is what made the old spin stutter)."""
        pal = self.tool.palette()
        w, h, k = self.view(self.base)
        items = self.items()
        spinning = self.spin_state is not None
        sig = (tuple(items), self.scheme.get(), bool(self.show_odds.get()), w, h, pal["surface"], pal["fg"], pal["button"],
               pal["border"], pal["accent"], self.winner if not spinning else None)
        if sig != self._sig:
            self._sig = sig
            self.build(items, pal, w, h, k)
        self.turn(items, w, h, k)

    def build(self, items, pal, w, h, k):
        c = self.canvas
        c.configure(bg=pal["surface"])
        c.delete("all")
        self._arcs, self._texts = [], []
        cx, cy = w / 2, h / 2
        r = max(40, min(w, h) / 2 - 34 * k)
        n = len(items)
        if n == 0:
            c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=pal["button"], outline=pal["border"], width=3)
            c.create_text(cx, cy, text="Type some names\non the left", fill=pal["fg"], font=("Segoe UI", int(14 * k), "bold"),
                          justify="center")
            return
        weights = [wt for _, wt in items]
        cols = self.colors(n)
        pct = se.wheel_percents(weights)
        uneven = max(weights) - min(weights) > 1e-9
        spans = se.wheel_spans(weights)
        for i, (name, _) in enumerate(items):
            start, ext = spans[i]
            win = i == self.winner and self.spin_state is None
            edge = pal["fg"] if win else pal["surface"]
            if n == 1:
                arc = c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=cols[i], outline=edge, width=2)
            else:
                arc = c.create_arc(cx - r, cy - r, cx + r, cy + r, start=start, extent=max(ext, 0.05), fill=cols[i],
                                   outline=edge, width=4 if win else 1, style="pieslice")
            self._arcs.append(arc)
            arc_len = 0.62 * r * math.radians(ext)
            if arc_len < 9:
                self._texts.append(None)
                continue
            size = int(max(6, min(18 * k, arc_len * 0.8)))
            fit = max(3, int((0.72 * r) / (size * 0.62)))
            label = name
            if self.show_odds.get() and uneven:
                tail = " %d%%" % round(pct[i]) if pct[i] >= 1 else " <1%"
                label = (name if len(name) + len(tail) <= fit else name[:max(1, fit - len(tail) - 1)] + "\u2026") + tail
            else:
                label = name if len(name) <= fit else name[:fit - 1] + "\u2026"
            self._texts.append(c.create_text(0, 0, text=label, fill=_ink(cols[i]), font=("Segoe UI", size, "bold")))
        c.create_oval(cx - r * 0.09, cy - r * 0.09, cx + r * 0.09, cy + r * 0.09, fill=pal["surface"], outline=pal["border"], width=2)
        px = cx + r
        c.create_polygon(px - 6 * k, cy, px + 28 * k, cy - 14 * k, px + 28 * k, cy + 14 * k, fill=pal["fg"], outline=pal["surface"],
                         width=2)

    def turn(self, items, w, h, k):
        """Put every slice and name at the wheel's current angle."""
        c = self.canvas
        n = len(items)
        if n == 0 or len(self._arcs) != n:
            return
        cx, cy = w / 2, h / 2
        r = max(40, min(w, h) / 2 - 34 * k)
        spans = se.wheel_spans([wt for _, wt in items])
        for i in range(n):
            start, ext = spans[i]
            if n > 1:
                c.itemconfigure(self._arcs[i], start=(self.rotation + start) % 360.0)
            tid = self._texts[i]
            if tid is None:
                continue
            mid = self.rotation + start + ext / 2.0
            a = math.radians(mid)
            flip = math.cos(a) < 0
            c.coords(tid, cx + math.cos(a) * r * 0.60, cy - math.sin(a) * r * 0.60)
            c.itemconfigure(tid, angle=(mid + 180) % 360 if flip else mid % 360)


def _ink(color):
    """Black or white, whichever reads better on this slice colour."""
    h = color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#111111" if (r * 299 + g * 587 + b * 114) / 1000 > 150 else "#ffffff"


# ------------------------------------------------------------------------------------------------ fake windows update
class UpdateApp(App):
    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        cfg = tool.cfg
        self.wins = []
        self.running_update = False
        self.style_var = tk.StringVar(value=se.UPDATE_STYLES[cfg.get("update_style")]["name"]
                                      if cfg.get("update_style") in se.UPDATE_STYLES else se.UPDATE_STYLES["win10"]["name"])
        self.minutes = tk.StringVar(value=str(cfg.get("update_minutes", 10)))
        self.never = tk.BooleanVar(value=bool(cfg.get("update_never", False)))
        self.percent = tk.BooleanVar(value=bool(cfg.get("update_percent", True)))
        self.custom = tk.StringVar(value=str(cfg.get("update_custom", "")))
        self.blackout = tk.BooleanVar(value=bool(cfg.get("update_blackout", True)))
        tk.Label(self.frame, text="Fake Windows Update", font=("Segoe UI", 14, "bold")).pack(pady=(10, 4))
        tk.Label(self.frame, text="Fills your main screen with an \"updating\" screen. Any other screens go black. Press "
                                  "any key to get out.", wraplength=520, justify="center").pack()
        form = tk.Frame(self.frame)
        form.pack(pady=8)
        tk.Label(form, text="Look").grid(row=0, column=0, sticky="w", pady=2)
        ttk.Combobox(form, textvariable=self.style_var, values=[s["name"] for s in se.UPDATE_STYLES.values()],
                     state="readonly", width=22).grid(row=0, column=1, sticky="w", padx=6)
        tk.Label(form, text="Takes (minutes)").grid(row=1, column=0, sticky="w", pady=2)
        tk.Spinbox(form, from_=1, to=600, textvariable=self.minutes, width=6).grid(row=1, column=1, sticky="w", padx=6)
        tk.Label(form, text="Headline").grid(row=2, column=0, sticky="w", pady=2)
        tk.Entry(form, textvariable=self.custom, width=28).grid(row=2, column=1, sticky="w", padx=6)
        tk.Checkbutton(form, text="Never finish (stay at the same place)", variable=self.never).grid(row=3, column=0, columnspan=2, sticky="w")
        tk.Checkbutton(form, text="Show the percentage", variable=self.percent).grid(row=4, column=0, columnspan=2, sticky="w")
        tk.Checkbutton(form, text="Black out my other screens", variable=self.blackout).grid(row=5, column=0, columnspan=2, sticky="w")
        self.start_btn = tk.Button(self.frame, text="Start the fake update", width=22, command=self.start)
        self.start_btn.pack(pady=8)
        self.status = tk.Label(self.frame, text="", fg="#888888")
        self.status.pack()

    def style_id(self):
        for k, s in se.UPDATE_STYLES.items():
            if s["name"] == self.style_var.get():
                return k
        return "win10"

    def minutes_value(self):
        try:
            return max(1, min(600, int(float(self.minutes.get().replace(",", ".")))))
        except ValueError:
            return 10

    def start(self):
        if self.running_update:
            return False
        cfg = self.tool.cfg
        cfg.update(update_style=self.style_id(), update_minutes=self.minutes_value(), update_never=bool(self.never.get()),
                   update_percent=bool(self.percent.get()), update_custom=self.custom.get(),
                   update_blackout=bool(self.blackout.get()))
        self.tool.save()
        root = self.tool
        fallback = {"x": 0, "y": 0, "w": root.winfo_screenwidth(), "h": root.winfo_screenheight()}
        mons = type(self.tool).monitors(fallback)
        main = next((m for m in mons if m["primary"]), mons[0])
        self.style_key = self.style_id()
        self.style = se.UPDATE_STYLES[self.style_key]
        self.dur = self.minutes_value() * 60
        self.t0 = time.time()
        self.esc = []
        full = type(self.tool).fullscreen
        self.wins = []
        if self.blackout.get():
            for m in mons:
                if m is not main:
                    self.wins.append(self.make_window(m, "#000000", full, blank=True))
        self.main = self.make_window(main, self.style["bg"], full)
        self.wins.append(self.main)
        self.canvas = self.main.canvas
        self.running_update = True
        self.spin = 0.0
        self.started = time.time()
        self.keys_down = self._keys()                            # keys already held now must be let go of first
        self.main.focus_force()
        self.later(KEY_POLL_MS, self.key_loop)
        self.later(250, lambda: self.main.focus_force() if self.running_update and self.wins else None)
        self.later(50, self.tick)
        return True

    def make_window(self, mon, bg, full, blank=False):
        w = tk.Toplevel(self.tool)
        w.configure(bg=bg, cursor="none" if full else "")
        if full:
            w.overrideredirect(True)
            w.attributes("-topmost", True)
            w.geometry(f"{mon['w']}x{mon['h']}+{mon['x']}+{mon['y']}")
        else:
            w.geometry(f"{min(mon['w'], 900)}x{min(mon['h'], 560)}+{mon['x'] + 40}+{mon['y'] + 40}")
        c = tk.Canvas(w, bg=bg, highlightthickness=0, cursor="none" if full else "")
        c.pack(fill="both", expand=True)
        w.canvas = c
        for target in (w, c):
            target.bind("<Key>", self.any_key)
        w.protocol("WM_DELETE_WINDOW", self.stop)               # Alt+F4 also ends it
        c.focus_set()
        return w

    GRACE = 0.8        # seconds after the start in which a key press doesn't count (the click that started it)

    def any_key(self, e=None):
        if self.running_update or self.wins:
            if time.time() - getattr(self, "started", 0) >= self.GRACE:
                self.stop()

    def _keys(self):
        try:
            return set(type(self.tool).key_state())
        except Exception:                                        # noqa: BLE001
            return set()

    def key_loop(self):
        """Watches the keyboard itself, because a full-screen window without focus never receives key events."""
        if not self.ok() or not self.wins:
            return
        down = self._keys()
        fresh = down - self.keys_down
        self.keys_down &= down
        if fresh:
            self.any_key()
            if not self.wins:
                return
        self.later(KEY_POLL_MS, self.key_loop)

    def tick(self):
        if not self.ok() or not self.running_update:
            return
        el = time.time() - self.t0
        pct = se.progress_at(el, self.dur)
        if self.cfg_never():
            pct = min(pct, 99)
        self.draw(pct, el)
        if pct >= 100 and not self.cfg_never():
            self.later(2500, self.stop)
            self.running_update = False
            self.draw_final()
            return
        self.later(60, self.tick)

    def cfg_never(self):
        return bool(self.tool.cfg.get("update_never"))

    def draw(self, pct, el):
        c = self.canvas
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 50:
            w, h = c.winfo_reqwidth(), c.winfo_reqheight()
        s = self.style
        n = 1 + int(pct / 34)
        lines, footer = se.update_text(self.style_key, pct if self.percent.get() else 0, n, 3, self.tool.cfg.get("update_custom", ""))
        if not self.percent.get():
            lines = [ln for ln in lines if "%" not in ln]
        unit = max(10, h // 40)
        y = h * 0.42
        sp = s["spinner"]
        if sp == "dots":
            for i in range(5):
                a = el_angle(el, i)
                c.create_oval(w / 2 + math.cos(a) * unit * 2 - unit * .25, y - unit * 4 + math.sin(a) * unit * 2 - unit * .25,
                              w / 2 + math.cos(a) * unit * 2 + unit * .25, y - unit * 4 + math.sin(a) * unit * 2 + unit * .25,
                              fill=s["fg"], outline="")
        elif sp == "ring":
            start = (el * 260) % 360
            c.create_arc(w / 2 - unit * 2, y - unit * 6, w / 2 + unit * 2, y - unit * 2, start=start, extent=270,
                         style="arc", outline=s["fg"], width=max(3, unit // 3))
        for i, line in enumerate(lines):
            c.create_text(w / 2, y + i * unit * 2.2, text=line, fill=s["fg"],
                          font=("Segoe UI", int(unit * (1.5 if i == 0 else 1.0)), "normal"))
        if footer:
            c.create_text(w / 2, h * 0.9, text=footer, fill=s["fg"], font=("Segoe UI", int(unit * 0.8)))

    def draw_final(self):
        c = self.canvas
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        c.create_text(w / 2, h / 2, text="Restarting...", fill=self.style["fg"], font=("Segoe UI", max(14, h // 22)))

    def stop(self):
        self.running_update = False
        for w in self.wins:
            try:
                w.destroy()
            except tk.TclError:
                pass
        self.wins = []
        try:
            self.status.config(text="The fake update is over.")
        except tk.TclError:
            pass

    def close(self):
        self.stop()
        super().close()


def el_angle(el, i):
    return -el * 3.2 + i * 0.55 + math.sin(el * 1.5 + i) * 0.2


# ------------------------------------------------------------------------------------------------ random wikipedia
class WikiApp(App):
    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.history, self.pos, self.busy = [], -1, False
        self.photo = None
        self.lang = tk.StringVar(value=tool.cfg.get("wiki_lang") if tool.cfg.get("wiki_lang") in WIKI_LANGS else "en")
        top = tk.Frame(self.frame)
        top.pack(fill="x", pady=(8, 4))
        self.new_btn = tk.Button(top, text="Random article", width=16, command=self.fetch)
        self.new_btn.pack(side="left")
        self.back_btn = tk.Button(top, text="Previous", command=self.previous, state="disabled")
        self.back_btn.pack(side="left", padx=6)
        self.open_btn = tk.Button(top, text="Open in browser", command=self.open_page, state="disabled")
        self.open_btn.pack(side="left")
        ttk.Combobox(top, textvariable=self.lang, values=WIKI_LANGS, width=7, state="readonly").pack(side="right")
        tk.Label(top, text="Language").pack(side="right", padx=6)
        self.title = tk.Label(self.frame, text="", font=("Segoe UI", 15, "bold"), wraplength=540, justify="left", anchor="w")
        self.title.pack(fill="x")
        self.desc = tk.Label(self.frame, text="", fg="#888888", wraplength=540, justify="left", anchor="w")
        self.desc.pack(fill="x")
        mid = tk.Frame(self.frame)
        mid.pack(fill="x", pady=6)
        self.pic = tk.Label(mid)
        self.pic.pack(side="left", anchor="n", padx=(0, 10))
        self.extract = tk.Label(mid, text="Press \"Random article\" to land somewhere new.", wraplength=330, justify="left",
                                anchor="nw")
        self.extract.pack(side="left", fill="both", expand=True)
        self.status = tk.Label(self.frame, text="", anchor="w", fg="#888888")
        self.status.pack(fill="x")
        self.fetch()

    def fetch(self):
        if self.busy:
            return False
        lang = self.lang.get()
        self.tool.cfg["wiki_lang"] = lang
        self.busy = True
        self.new_btn.config(state="disabled")
        self.status.config(text="Finding an article...", fg="#888888")
        cls = type(self.tool)

        def work():
            art = se.random_wiki(lang, cls.wiki_json)
            data = None
            if art["thumb"]:
                try:
                    data = cls.wiki_bytes(art["thumb"])
                except se.SillyError:
                    data = None
            return art, data

        def done(result, error):
            self.busy = False
            if not self.ok():
                return
            self.new_btn.config(state="normal")
            if error is not None:
                self.status.config(text=str(error) if isinstance(error, se.SillyError) else "That didn't work.", fg="#d9534f")
                return
            art, data = result
            art["image"] = data
            self.history = self.history[:self.pos + 1] + [art]
            self.pos = len(self.history) - 1
            self.show(art)

        self.tool.background(work, done)
        return True

    def show(self, art):
        self.title.config(text=art["title"])
        self.desc.config(text=art["description"])
        self.extract.config(text=art["extract"])
        self.status.config(text="")
        self.photo = None
        if art.get("image"):
            try:
                from PIL import Image, ImageTk
                im = Image.open(io.BytesIO(art["image"])).convert("RGB")
                im.thumbnail((200, 200))
                self.photo = ImageTk.PhotoImage(im)
            except Exception:                                    # noqa: BLE001
                self.photo = None
        self.pic.config(image=self.photo or "")
        self.open_btn.config(state="normal")
        self.back_btn.config(state="normal" if self.pos > 0 else "disabled")

    def previous(self):
        if self.pos > 0:
            self.pos -= 1
            self.show(self.history[self.pos])
            return True
        return False

    def open_page(self):
        if 0 <= self.pos < len(self.history):
            type(self.tool).opener(self.history[self.pos]["url"])
            return True
        return False


# ------------------------------------------------------------------------------------------------ useless button
class UselessApp(App):
    """The useless button. It does nothing, but it reacts: it changes colour and mood as the count grows, runs away, shakes,
    goes on strike when it is mashed, charges when it is held, answers a right click, and puts on small shows at some
    counts (confetti, a loading bar that gets stuck, a fake self-destruct, emoji rain, a rainbow). The rules are in
    silly_engine.UselessButton."""
    ARENA_H = 250
    EMOJI = ("\U0001F518", "\U0001F5B1", "\U0001F446", "\U0001F6AB", "\U0001F937", "\U0001F4A4", "\U0001F355", "\U0001F954")

    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        self.logic = se.UselessButton(int(tool.cfg.get("useless_count", 0) or 0))
        self.dodges = 0                  # presses in which the button still runs away
        self.pos = (0.5, 0.5)            # where the middle of the button is (share of the width / height)
        self.shift = (0, 0)              # a small shake on top of that, in pixels
        self.sys = None                  # the confetti that is flying
        self.drops = []                  # the emoji that are falling
        self.fx_running = False
        self.strike_left = 0
        self.rainbow_left = 0
        self.hold_job = None
        self._loading = False
        self.arena = tk.Canvas(self.frame, height=dpi.px(self.ARENA_H), highlightthickness=0, bd=0)
        self.arena.pack(fill="x", padx=10, pady=(20, 0))
        try:
            self.arena.configure(bg=tool.palette()["bg"])
        except (tk.TclError, KeyError, AttributeError):
            pass
        label, bg, hover = self.logic.look()
        self.btn = tk.Button(self.arena, text=label, font=("Segoe UI", 20, "bold"), fg="#ffffff", bg=bg, activebackground=hover,
                             padx=36, pady=22, relief="raised", bd=6, command=self.press, disabledforeground="#eeeeee")
        self.btn._keep_colors = True
        self.btn_item = self.arena.create_window(0, 0, window=self.btn, anchor="center")
        self.arena.bind("<Configure>", lambda e: self.place_button())
        self.btn.bind("<Button-3>", self.right_click)
        self.btn.bind("<ButtonPress-1>", self.hold_start, add="+")
        self.btn.bind("<ButtonRelease-1>", self.hold_end, add="+")
        self.btn.bind("<ButtonRelease-1>", self.drag_release, add="+")
        self.btn.bind("<Enter>", self.hover_enter)
        self.btn.bind("<Leave>", self.hover_leave)
        self.btn.bind("<Button-2>", self.middle_click)
        self.btn.bind("<B1-Motion>", self.drag_motion)
        self.btn.bind("<Key>", self.key_pressed)
        self.btn.bind("<ButtonPress-1>", lambda e: self.btn.focus_set(), add="+")
        self.arena.bind("<Button-1>", self.missed)
        self.font_size = se.BUTTON_SCALE_DEFAULT
        self.last_key = 0.0
        for w in (self.btn, self.arena):
            w.bind("<MouseWheel>", self.wheel, add="+")
            w.bind("<Button-4>", self.wheel, add="+")
            w.bind("<Button-5>", self.wheel, add="+")
        self._mods = (False, False, False)
        self._dragged = False
        self._press_xy = None
        self.hover_job = None
        self.sleeping = False
        self.last_act = time.time()
        self.last_wheel = 0.0
        self.last_shy = 0.0
        self.count = tk.Label(self.frame, text=f"Pressed {self.logic.count} times", font=("Segoe UI", 11))
        self.count.pack(pady=(8, 0))
        self.bar = ttk.Progressbar(self.frame, mode="determinate", maximum=100, length=dpi.px(260))     # shown only while something loads
        self.msg = tk.Label(self.frame, text="", font=("Segoe UI", 13, "italic"), wraplength=480, justify="center", height=3)
        self.msg.pack(pady=10)
        self.place_button()
        self.later(3000, self.idle_tick)

    def retheme(self):
        try:
            self.arena.configure(bg=self.tool.palette()["bg"])
        except (tk.TclError, KeyError, AttributeError):
            pass

    # ---- where the button is
    def size(self):
        return max(60, self.arena.winfo_width()), max(60, self.arena.winfo_height())

    def place_button(self):
        w, h = self.size()
        try:
            self.arena.coords(self.btn_item, w * self.pos[0] + self.shift[0], h * self.pos[1] + self.shift[1])
        except tk.TclError:
            pass

    def refresh_look(self):
        if self.strike_left > 0 or self.rainbow_left > 0:
            return
        label, bg, hover = self.logic.look()
        self.btn.config(text=label, bg=bg, activebackground=hover)

    def jump(self):
        """Run away to another spot (the button is always completely inside the box)."""
        self.pos = (random.uniform(0.15, 0.85), random.uniform(0.2, 0.8))
        self.place_button()

    # ---- the press
    def press(self):
        if self._dragged:                                        # the button was carried around, not pressed
            return
        self.touch()
        woke = self.sleeping
        if woke:
            self.sleeping = False
        text = self.logic.press()
        n = self.logic.count
        self.logic.reset_streaks()
        self.count.config(text=f"Pressed {n} time{'s' if n != 1 else ''}")
        if not text:
            shift, ctrl, alt = self._mods
            text = (self.logic.wake_message() if woke else "") or self.logic.modifier_message(shift, ctrl, alt) \
                or self.logic.night_message(time.localtime().tm_hour)
        self._mods = (False, False, False)
        if not text and n == 3:
            text = self.logic.weekday_message(time.localtime().tm_wday)
        if not text and n > 4:                                   # the first few presses stay quiet
            text = self.logic.maybe_hint(self.found_secrets())          # now and then it lets something slip
        if text:
            self.msg.config(text=text)
        self.tool.cfg["useless_count"] = n
        try:
            from toolbox_app import achievements
            achievements.count("useless")
        except Exception:                                        # noqa: BLE001
            pass
        if n % 5 == 0:
            self.tool.save()
        self.btn.config(relief="sunken")
        self.later(90, lambda: self.btn.config(relief="raised"))
        self.refresh_look()
        self.react(self.logic.extras())

    def react(self, extras):
        if self.dodges > 0:
            self.dodges -= 1
            if self.dodges:
                self.jump()
            else:
                self.pos = (0.5, 0.5)
                self.place_button()
                self.msg.config(text="Caught it every time. The button is back in the middle, out of breath.")
        if extras["strike"]:
            self.strike()
            return
        milestone = extras["milestone"]
        if milestone:
            name, text = milestone
            if text:
                self.msg.config(text=text)
            action = {"confetti": self.confetti, "toast": self.confetti, "loading": self.loading, "dodge": self.start_dodge,
                      "selfdestruct": self.selfdestruct, "rain": self.rain, "rainbow": self.rainbow, "spin": self.dizzy,
                      "flip": self.flip, "blink": self.blink, "orbit": self.orbit, "bounce": self.bounce, "tiny": self.tiny,
                      "balloon": self.balloon, "ring": self.ring, "countdown": self.countdown}.get(name)
            if action is not None:
                action()
        elif extras["quick"]:
            self.quick(extras["quick"])

    # ---- small reactions
    def nudge(self, steps):
        for i, step in enumerate(steps):
            self.later(35 * i, lambda st=step: self.set_shift(st))

    def set_shift(self, step):
        self.shift = step
        self.place_button()

    def quick(self, name):
        if name == "shake":
            self.nudge([(-9, 0), (9, 0), (-7, 0), (7, 0), (-4, 0), (4, 0), (0, 0)])
        elif name == "wiggle":
            self.nudge([(0, -7), (0, 7), (0, -5), (0, 5), (0, -2), (0, 2), (0, 0)])
        elif name in ("grow", "shrink"):
            self.btn.config(font=("Segoe UI", self.font_size + 7 if name == "grow" else max(8, self.font_size - 6), "bold"))
            self.later(260, lambda: self.btn.config(font=("Segoe UI", self.font_size, "bold")))

    def right_click(self, event=None):
        self.touch()
        self.msg.config(text=self.logic.right_clicked())
        return "break"

    def key_pressed(self, event):
        """A key while the button has the keyboard. (Space presses it, so that is a press, not a key comment.)"""
        if getattr(event, "keysym", "") in ("space", "Return", "KP_Enter", "Tab", "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R"):
            return
        now = time.time()
        if now - self.last_key < 1.5:
            return
        self.last_key = now
        self.touch()
        self.msg.config(text=self.logic.key_message(getattr(event, "keysym", "")))

    def missed(self, event=None):
        """A click on the empty box around the button."""
        if self.strike_left > 0 or self._loading:
            return
        self.touch()
        self.msg.config(text=self.logic.miss())

    def touch(self):
        """Something happened with the button: it is not asleep and not waiting for anyone."""
        self.last_act = time.time()

    def middle_click(self, event=None):
        self.touch()
        self.msg.config(text=self.logic.middle_message())
        return "break"

    def wheel(self, event=None):
        if event is not None and event.widget is self.btn and self.strike_left <= 0 and self.rainbow_left <= 0:
            up = getattr(event, "delta", 0) > 0 or getattr(event, "num", 0) == 4
            new = self.logic.wheel_scale(self.font_size, up)
            if new != self.font_size:
                self.font_size = new
                self.btn.config(font=("Segoe UI", new, "bold"))
                self.touch()
                if time.time() - self.last_wheel > 2.0:
                    self.last_wheel = time.time()
                    self.msg.config(text=self.logic.scale_message(up))
            return "break"
        now = time.time()
        if now - self.last_wheel < 2.0:
            return
        self.last_wheel = now
        self.touch()
        self.msg.config(text=self.logic.wheel_message())

    # ---- the mouse comes near, stays, or carries the button away
    @staticmethod
    def found_secrets():
        try:
            from toolbox_app import achievements
            return achievements.secrets_found()
        except Exception:                                        # noqa: BLE001
            return set()

    def hover_enter(self, event=None):
        self.touch()
        self.hover_cancel()
        if self.strike_left > 0 or self._loading or self.dodges > 0:
            return
        now = time.time()
        quick = self.logic.peekaboo(now)
        if quick:
            self.msg.config(text=quick)
            return
        if now - self.last_shy > 4.0:
            said = self.logic.shy()
            if said:
                self.last_shy = now
                self.msg.config(text=said)
                self.jump()
                return
        self.hover_job = self.later(int(se.HOVER_SECONDS * 1000), self.hover_say)

    def hover_leave(self, event=None):
        self.hover_cancel()

    def hover_cancel(self):
        if self.hover_job is not None:
            try:
                self.tool.after_cancel(self.hover_job)
            except tk.TclError:
                pass
            self.hover_job = None

    def hover_say(self):
        self.hover_job = None
        if self.strike_left <= 0 and not self._loading and not self.sleeping:
            self.msg.config(text=self.logic.maybe_hint(self.found_secrets(), se.HOVER_HINT_CHANCE) or self.logic.hover_message())

    def drag_motion(self, event):
        if self._press_xy is None:
            return
        if not self._dragged:
            if abs(event.x_root - self._press_xy[0]) + abs(event.y_root - self._press_xy[1]) < 18:
                return
            self._dragged = True
            self.hold_end()
            self.hover_cancel()
            self.msg.config(text=self.logic.drag_start_message())
        w, h = self.size()
        x = (event.x_root - self.arena.winfo_rootx()) / w
        y = (event.y_root - self.arena.winfo_rooty()) / h
        self.pos = (min(0.9, max(0.1, x)), min(0.85, max(0.15, y)))
        self.place_button()
        self.touch()

    def drag_release(self, event=None):
        if self._dragged:
            self.msg.config(text=self.logic.drag_drop_message())
            self.later(120, lambda: setattr(self, "_dragged", False))        # (the press that ends a drag must not count)
        self._press_xy = None

    # ---- waiting too long
    def idle_tick(self):
        if not self.ok():
            return
        if not self.sleeping and time.time() - self.last_act > se.IDLE_SECONDS and self.strike_left <= 0 and not self._loading \
                and self.rainbow_left <= 0:
            self.sleeping = True
            self.msg.config(text=self.logic.idle_message())
            self.btn.config(text="zzz...")
        self.later(3000, self.idle_tick)

    # ---- small shows
    def dizzy(self):
        self.btn.config(text="@_@")
        self.nudge([(-8, 0), (0, 6), (8, 0), (0, -6)] * 3 + [(0, 0)])
        self.later(1400, self.refresh_look)

    def flip(self):
        self.btn.config(text=self.logic_flipped())
        self.later(1600, self.refresh_look)

    FLIPPED = {"a": "\u0250", "b": "q", "c": "\u0254", "d": "p", "e": "\u01DD", "f": "\u025F", "g": "\u0183", "h": "\u0265",
               "i": "\u1D09", "j": "\u027E", "k": "\u029E", "m": "\u026F", "n": "u", "p": "d", "q": "b", "r": "\u0279",
               "t": "\u0287", "u": "n", "v": "\u028C", "w": "\u028D", "y": "\u028E", "?": "\u00BF", "!": "\u00A1",
               ".": "\u02D9", ",": "'"}

    def logic_flipped(self):
        """The label turned upside down (a text turned half a circle: the letters are swapped for their upside-down look)."""
        label = self.logic.look()[0]
        return "".join(self.FLIPPED.get(ch.lower(), ch.lower()) for ch in reversed(label))

    def blink(self):
        for i in range(8):
            self.later(110 * i, lambda k=i: self.btn.config(bg="#8b0000" if k % 2 == 0 else "#000000"))
        self.later(110 * 8 + 60, self.refresh_look)

    # ---- more shows (V36)
    def orbit(self):
        """The button runs a lap around the middle of the box."""
        steps = 40
        def go(i):
            if i > steps:
                self.pos = (0.5, 0.5)
                self.place_button()
                return
            a = 2 * math.pi * i / steps
            self.pos = (0.5 + 0.3 * math.cos(a), 0.5 + 0.28 * math.sin(a))
            self.place_button()
            self.later(45, lambda: go(i + 1))
        go(0)

    def bounce(self):
        """The button bounces off the walls of the box for a few seconds, like a screensaver."""
        state = {"x": self.pos[0], "y": self.pos[1], "vx": 0.022, "vy": 0.017}
        def go(i):
            if i > 90:
                self.pos = (0.5, 0.5)
                self.place_button()
                return
            state["x"] += state["vx"]
            state["y"] += state["vy"]
            if not 0.1 <= state["x"] <= 0.9:
                state["vx"] = -state["vx"]
                state["x"] = min(0.9, max(0.1, state["x"]))
            if not 0.2 <= state["y"] <= 0.8:
                state["vy"] = -state["vy"]
                state["y"] = min(0.8, max(0.2, state["y"]))
            self.pos = (state["x"], state["y"])
            self.place_button()
            self.later(40, lambda: go(i + 1))
        go(0)

    def tiny(self):
        """The button shrinks to a speck and hides somewhere."""
        self.btn.config(font=("Segoe UI", 6, "bold"), padx=4, pady=2, bd=2)
        self.jump()
        def back():
            self.btn.config(font=("Segoe UI", self.font_size, "bold"), padx=36, pady=22, bd=6)
            self.pos = (0.5, 0.5)
            self.place_button()
        self.later(3200, back)

    def balloon(self):
        """The label swells up bit by bit, then pops."""
        sizes = [self.font_size + 2 * k for k in range(1, 9)]
        for i, sz in enumerate(sizes):
            self.later(150 * i, lambda z=sz: self.btn.config(font=("Segoe UI", z, "bold")))
        def pop():
            self.btn.config(font=("Segoe UI", self.font_size, "bold"))
            self.msg.config(text="Pop! That was all it had.")
            self.confetti()
        self.later(150 * len(sizes) + 100, pop)

    def ring(self):
        """The button rings like an old phone."""
        for i in range(14):
            self.later(110 * i, lambda k=i: (self.btn.config(text="\u260e RING \u260e" if k % 2 == 0 else "RING RING"), self.set_shift((-7, 0) if k % 2 == 0 else (7, 0))))
        self.later(110 * 14 + 40, lambda: (self.set_shift((0, 0)), self.refresh_look()))

    def countdown(self):
        """A countdown that ends in nothing."""
        self.msg.config(text="Something is about to happen...")
        for i, step in enumerate(se.COUNTDOWN_STEPS):
            self.later(750 * i, lambda t=step: self.btn.config(text=t))
        def end():
            self.msg.config(text="It wasn't anything. It never is.")
            self.refresh_look()
        self.later(750 * len(se.COUNTDOWN_STEPS) + 500, end)

    # ---- holding the button
    def hold_start(self, event=None):
        self.touch()
        if event is not None:
            st = getattr(event, "state", 0)
            self._mods = (bool(st & 0x1), bool(st & 0x4), bool(st & 0x20000))
            self._press_xy = (event.x_root, event.y_root)
        self.hold_end()
        if not getattr(self, "_loading", False):
            self.hold_job = self.later(300, lambda: self.hold_tick(3))      # a plain click never shows the charge bar

    def hold_tick(self, step):
        self.hold_job = None
        step += 1
        total = int(se.HOLD_SECONDS * 10)
        try:
            if not self.bar.winfo_manager():
                self.bar.pack(pady=(6, 0), before=self.msg)
            self.bar.configure(value=min(100, 100 * step / total))
        except tk.TclError:
            return
        long_total = int(se.LONG_HOLD_SECONDS * 10)
        if step == total:
            self.msg.config(text=self.logic.hold_message())
        if step >= long_total:
            self.msg.config(text=self.logic.long_hold_message())
            return
        self.hold_job = self.later(100, lambda: self.hold_tick(step))

    def hold_end(self, event=None):
        if self.hold_job is not None:
            try:
                self.tool.after_cancel(self.hold_job)
            except tk.TclError:
                pass
            self.hold_job = None
        if not getattr(self, "_loading", False) and self.bar.winfo_manager():
            self.bar.pack_forget()

    # ---- on strike
    def strike(self):
        self.strike_left = se.STRIKE_SECONDS
        self.btn.config(state="disabled", text="ON STRIKE", bg="#616161")
        self.msg.config(text=f"Too much pressing. The button is on strike for {self.strike_left} seconds (union rules).")
        self.later(1000, self.strike_tick)

    def strike_tick(self):
        self.strike_left -= 1
        if self.strike_left <= 0:
            self.btn.config(state="normal")
            self.refresh_look()
            self.msg.config(text="The button is back at work. It is still doing nothing.")
            return
        self.msg.config(text=f"On strike for {self.strike_left} more second{'s' if self.strike_left != 1 else ''}. The button wants a snack.")
        self.later(1000, self.strike_tick)

    # ---- the shows
    def start_dodge(self):
        self.dodges = se.DODGE_PRESSES

    def selfdestruct(self):
        for i, text in enumerate(se.SELFDESTRUCT):
            self.later(900 * i, lambda t=text, k=i: (self.msg.config(text=t), self.quick("shake") if k < 3 else None))

    def loading(self):
        self._loading = True
        self.bar.configure(value=0)
        self.bar.pack(pady=(6, 0), before=self.msg)
        self.msg.config(text="Loading absolutely nothing...")
        self.load_step(0)

    def load_step(self, i):
        try:
            self.bar.configure(value=min(99, i * 3.3))
        except tk.TclError:
            return
        if i < 30:
            self.later(80, lambda: self.load_step(i + 1))
        else:
            self.msg.config(text="Stuck at 99%. As is tradition.")
            self.later(2600, self.load_done)

    def load_done(self):
        self._loading = False
        self.bar.pack_forget()

    def rainbow(self):
        self.rainbow_left = 40
        self.rainbow_step()

    def rainbow_step(self):
        import colorsys
        if self.rainbow_left <= 0:
            self.refresh_look()
            return
        hue = (40 - self.rainbow_left) / 12.0 % 1.0
        r, g, b = (int(c * 255) for c in colorsys.hsv_to_rgb(hue, 0.75, 0.85))
        col = "#%02x%02x%02x" % (r, g, b)
        self.rainbow_left -= 1
        self.btn.config(bg=col, activebackground=col)
        self.later(120, self.rainbow_step)

    def confetti(self):
        w, h = self.size()
        if self.sys is None:
            self.sys = se.Confetti(w, h)
        self.sys.w, self.sys.h = w, h
        self.sys.burst(0, h, 62, count=60)
        self.sys.burst(w, h, 118, count=60)
        self.start_fx()

    def rain(self):
        w, h = self.size()
        for _ in range(45):
            self.drops.append({"x": random.uniform(10, w - 10), "y": -random.uniform(0, 220), "vy": random.uniform(110, 260),
                               "e": random.choice(self.EMOJI), "size": random.choice((14, 16, 18, 22))})
        self.start_fx()

    def start_fx(self):
        if not self.fx_running:
            self.fx_running = True
            self.later(33, self.tick)

    def tick(self):
        if not self.ok():
            return
        c = self.arena
        w, h = self.size()
        alive = self.sys.step(0.033) if self.sys is not None else False
        for d in self.drops:
            d["y"] += d["vy"] * 0.033
        self.drops = [d for d in self.drops if d["y"] < h + 30]
        c.delete("fx")
        if alive:
            for p in self.sys.pieces:
                c.create_rectangle(p["x"] - p["w"] / 2, p["y"] - p["h"] / 2, p["x"] + p["w"] / 2, p["y"] + p["h"] / 2,
                                   fill=p["color"], outline="", tags="fx")
        for d in self.drops:
            c.create_text(d["x"], d["y"], text=d["e"], font=("Segoe UI Emoji", d["size"]), tags="fx")
        if alive or self.drops:
            self.later(33, self.tick)
        else:
            self.sys = None
            self.fx_running = False


# ------------------------------------------------------------------------------------------------ confetti
class ConfettiApp(App):
    def __init__(self, tool, parent):
        super().__init__(tool, parent)
        tk.Label(self.frame, text="Confetti Cannon", font=("Segoe UI", 14, "bold")).pack(pady=(24, 6))
        tk.Label(self.frame, text="Shoots confetti from the bottom corners of the Toolbox window.").pack()
        self.btn = tk.Button(self.frame, text="FIRE!", font=("Segoe UI", 18, "bold"), padx=30, pady=14, bg="#8e44ad",
                             fg="#ffffff", activebackground="#a569bd", command=self.fire)
        self.btn.pack(pady=24)
        self.overlay = None
        self.system = None
        self.last = time.time()

    def fire(self):
        top = self.tool.winfo_toplevel()
        try:
            x, y, w, h = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()
        except tk.TclError:
            return False
        if self.overlay is None:
            try:
                self.overlay = Overlay(top, x, y, w, h, allow_opaque=type(self.tool).allow_opaque_overlay)
            except se.SillyError:
                self.overlay = None
                return False
            self.system = se.Confetti(w, h)
            self.last = time.time()
            self.later(FRAME_MS, self.tick)
        else:
            self.overlay.move(x, y, w, h)
            self.system.w, self.system.h = w, h
        h = self.system.h
        self.system.burst(0, h, 62, 22, 1250, 90)
        self.system.burst(self.system.w, h, 118, 22, 1250, 90)
        self.system.burst(self.system.w / 2, h, 90, 30, 1000, 60)
        return True

    def tick(self):
        if not self.ok() or self.overlay is None:
            return
        now = time.time()
        dt, self.last = now - self.last, now
        alive = self.system.step(dt)
        c = self.overlay.canvas
        c.delete("all")
        for p in self.system.pieces:
            s = abs(math.sin(p["flip"]))
            w2, h2 = p["w"] / 2, max(0.6, p["h"] / 2 * s + 0.6)
            cr, sr = math.cos(p["rot"]), math.sin(p["rot"])
            pts = []
            for dx, dy in ((-w2, -h2), (w2, -h2), (w2, h2), (-w2, h2)):
                pts += [p["x"] + dx * cr - dy * sr, p["y"] + dx * sr + dy * cr]
            c.create_polygon(pts, fill=p["color"], outline="")
        if not alive:
            self.overlay.close()
            self.overlay, self.system = None, None
            return
        self.later(FRAME_MS, self.tick)

    def close(self):
        if self.overlay is not None:
            self.overlay.close()
            self.overlay = None
        super().close()


APPS = {"fireplace": FireplaceApp, "quake": QuakeApp, "fact": FactApp, "ball": BallApp, "spinner": SpinnerApp,
        "update": UpdateApp, "wiki": WikiApp, "useless": UselessApp, "confetti": ConfettiApp, "gif": GifApp,
        "wheel": WheelApp, "r34": R34App}
from toolbox_app.tools import silly_apps as _more_apps                       # noqa: E402 - needs App and APPS above
APPS.update(_more_apps.APPS)
from toolbox_app.tools import silly_games as _games                           # noqa: E402
APPS.update(_games.APPS)
from toolbox_app.tools import silly_hammer as _hammer                          # noqa: E402
APPS.update(_hammer.APPS)


# ------------------------------------------------------------------------------------------------ the tool
class SillyTool(BaseTool):
    TITLE = "Silly"
    # the parts that touch the internet, the screen or the sound: tests replace these
    sound = Sound()
    media_get = staticmethod(se.http_get)
    facts_get = staticmethod(se.http_get)
    wiki_json = staticmethod(se.http_json)
    gif_json = staticmethod(se.http_json)
    adult_on = staticmethod(lambda: _adult_on())
    r34_ready = staticmethod(lambda: _r34().has_credentials())
    r34_total = staticmethod(lambda q: _r34().get_total(q))
    r34_page = staticmethod(lambda q, p: _r34().fetch_page(q, p))
    r34_allowed = staticmethod(lambda post: _r34().is_allowed(post))
    tag_suggest = staticmethod(lambda prefix: __import__("toolbox_app.tagsuggest", fromlist=["x"]).rule34_tags(prefix))
    probe_video = staticmethod(_probe_video)
    audio_backend = None                                         # None = the real sound card
    gif_key = staticmethod(lambda name: str(load_config().get(name, "") or "").strip())
    ds_hid = staticmethod(lambda: __import__("toolbox_app.dualsense", fromlist=["x"]).load_hid())
    ds_mouse_factory = staticmethod(lambda: __import__("toolbox_app.dualsense", fromlist=["x"]).WinMouse())
    temp_root = None                                             # None = the system's temp folder
    file_get = staticmethod(se.http_download)
    site_text = staticmethod(_site_text)
    site_info = staticmethod(_site_info)
    site_video = staticmethod(_site_video)
    wiki_bytes = staticmethod(se.http_get)
    desktop_factory = staticmethod(se.WinDesktop)
    monitors = staticmethod(lambda fallback: se.list_monitors(None, fallback))
    opener = staticmethod(webbrowser.open)
    key_state = staticmethod(se.pressed_keys)
    fullscreen = True
    pal = None
    allow_opaque_overlay = False
    data_dir = str(DATA_DIR / "silly")
    icon_lock = threading.Lock()                                 # one thing at a time moves the desktop icons

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.app, self.app_key = None, None
        self.temp = sm.TempMedia(type(self).temp_root)
        sm.purge_stale(self.temp.root, keep=self.temp.dir)       # what a crashed run left behind
        sm.purge_legacy_view(os.path.join(self.data_dir, "view"))
        atexit.register(self.temp.remove)                        # closing Toolbox deletes the temporary pictures / videos
        self.snow = None
        self.snow_system = None
        self._snow_job = None
        self._facts = None
        self.stage = tk.Frame(self.body)
        self.stage.pack(fill="both", expand=True, padx=STAGE_PAD, pady=STAGE_PAD)
        self.header = tk.Frame(self.stage)
        self.header.pack(fill="x", padx=10, pady=(8, 0))
        self.back_btn = tk.Button(self.header, text="← All the silly things", command=self.show_grid)
        self.content = tk.Frame(self.stage)
        self.content.pack(fill="both", expand=True, padx=10, pady=6)
        self.start_polling()
        self.show_grid()
        from toolbox_app import achievements
        self._secret_listener = self._secret_changed
        achievements.LISTENERS.append(self._secret_listener)

    def _secret_changed(self):
        """The secret setting was flipped while Silly is open: show / hide the Achievements tab."""
        if not self.alive:
            return
        if self.app_key and not _tile_ok(self.app_key):
            self.show_grid()
        elif self.app is None:
            self.show_grid()

    # ------------------------------------------------------------ theme
    def palette(self):
        return self.pal or theme.PALETTES["dark"]

    def theme_it(self, widget=None):
        """Paint widgets built after the launcher themed the tool (the grid, an app) in the user's colours."""
        try:
            theme.apply_theme_tree(widget or self.content, self.palette())
        except tk.TclError:
            pass

    def apply_theme_extras(self, pal):
        self.pal = pal
        if self.app is not None:
            try:
                self.app.retheme()
            except tk.TclError:
                pass

    # ------------------------------------------------------------ shared things the apps use
    def shake_stage(self, dx, dy):
        """Move everything in the window by (dx, dy) pixels (used by the earthquake when the window can't be moved)."""
        try:
            self.stage.pack_configure(padx=(max(0, STAGE_PAD + dx), max(0, STAGE_PAD - dx)),
                                      pady=(max(0, STAGE_PAD + dy), max(0, STAGE_PAD - dy)))
        except tk.TclError:
            pass

    def icon_backup(self):
        return os.path.join(self.data_dir, "desktop_icons.json")

    def fact_library(self):
        if self._facts is None:
            self._facts = se.FactLibrary(os.path.join(self.data_dir, "facts.json"), type(self).facts_get)
        return self._facts

    def fire_media(self):
        return se.FireMedia(os.path.join(self.data_dir, "fire"), type(self).media_get)

    # ------------------------------------------------------------ grid
    def leave_locked(self):
        """True while the earthquake is happening: the menu and the other tools wait (see Launcher.leave_refused)."""
        app = self.app
        return bool(app is not None and getattr(app, "locked", lambda: False)())

    def leave_refused(self):
        if self.app is not None and hasattr(self.app, "leave_refused"):
            self.app.leave_refused()

    def clear_app(self):
        if self.app is not None:
            self.app.close()
            self.app, self.app_key = None, None
        for w in self.content.winfo_children():
            w.destroy()

    def show_grid(self):
        if self.leave_locked():
            self.leave_refused()
            return
        self.clear_app()
        self.back_btn.pack_forget()
        self.tiles = {}
        grid = tk.Frame(self.content)
        grid.pack(anchor="n", pady=(0, 6))
        shown = [t for t in TILES if (t[0] not in ADULT_TILES or type(self).adult_on())
                 and _tile_ok(t[0])]
        from toolbox_app.tools import silly_tiles
        for i, (key, name, desc) in enumerate(shown):
            tile = silly_tiles.Tile(grid, key, name, desc, lambda k=key: self.open_app(k))
            tile.grid(row=i // 4, column=i % 4, sticky="n", padx=6, pady=6)
            self.tiles[key] = tile
        for c in range(4):
            grid.columnconfigure(c, weight=0)
        self.snow_note = tk.Label(self.content, text="", fg="#888888", wraplength=520, justify="left")
        self.snow_note.pack(fill="x", padx=8)
        self._mark_snow()
        self.theme_it()

    def open_app(self, key):
        if key == "snow":
            return self.toggle_snow()
        if key not in APPS or (key in ADULT_TILES and not type(self).adult_on()) \
                or not _tile_ok(key):
            return False
        self.clear_app()
        news.mark_seen("Silly/" + key)                                  # its blue star goes
        self.back_btn.pack(side="left")
        self.app = APPS[key](self, self.content)
        self.app_key = key
        self.app.frame.pack(fill="both", expand=True)
        self.theme_it()
        self.app.retheme()
        return True

    # ------------------------------------------------------------ desktop snow
    def _mark_snow(self):
        b = self.tiles.get("snow")
        if b is not None:
            b.config(text="Desktop Snowfall: ON (click to stop)" if self.snow else "Desktop Snowfall")

    def toggle_snow(self):
        if self.snow is not None:
            self.stop_snow()
            self._mark_snow()
            self.snow_note.config(text="")
            return True
        w, h = self.winfo_screenwidth(), self.winfo_screenheight()
        try:
            self.snow = Overlay(self, 0, 0, w, h, allow_opaque=type(self).allow_opaque_overlay)
        except se.SillyError as e:
            self.snow = None
            self.snow_note.config(text=str(e))
            return False
        self.snow_system = se.Snow(w, h, 150)
        self._snow_last = time.time()
        self._snow_ids = []
        for f in self.snow_system.flakes:
            r = f["size"]
            self._snow_ids.append(self.snow.canvas.create_oval(f["x"] - r, f["y"] - r, f["x"] + r, f["y"] + r,
                                                               fill="#ffffff", outline=""))
        self._mark_snow()
        self.snow_note.config(text="It's snowing on your desktop. It stops when you click the button again or leave Silly.")
        self._snow_job = self.after(FRAME_MS, self._snow_tick)
        return True

    def _snow_tick(self):
        self._snow_job = None
        if self.snow is None or not self.alive:
            return
        now = time.time()
        dt, self._snow_last = now - self._snow_last, now
        self.snow_system.step(dt)
        c = self.snow.canvas
        for item, f in zip(self._snow_ids, self.snow_system.flakes):
            r = f["size"]
            c.coords(item, f["x"] - r, f["y"] - r, f["x"] + r, f["y"] + r)
        self._snow_job = self.after(FRAME_MS, self._snow_tick)

    def stop_snow(self):
        if self._snow_job is not None:
            try:
                self.after_cancel(self._snow_job)
            except Exception:                                    # noqa: BLE001
                pass
            self._snow_job = None
        if self.snow is not None:
            self.snow.close()
            self.snow = None
        self.snow_system = None

    # ------------------------------------------------------------ saving / leaving
    def save(self):
        try:
            save_config({SETTINGS_KEY: dict(self.cfg)})
        except Exception:                                        # noqa: BLE001
            pass

    def _shutdown(self):
        try:
            from toolbox_app import achievements
            achievements.LISTENERS.remove(self._secret_listener)
        except (ValueError, AttributeError, ImportError):
            pass
        self.stop_snow()
        if self.app is not None:
            try:
                self.app.close()
            except Exception:                                    # noqa: BLE001
                pass
            self.app = None
        if self._facts is not None:
            self._facts.save()
        try:
            self.sound.stop()
        except Exception:                                        # noqa: BLE001
            pass
        self.temp.remove()                                       # leaving the tool deletes the temporary pictures / videos
        try:
            atexit.unregister(self.temp.remove)
        except Exception:                                        # noqa: BLE001
            pass
        self.save()

    def go_back(self):
        if self.leave_locked():
            self.leave_refused()
            return
        self._shutdown()
        super().go_back()

    def destroy(self):
        self._shutdown()
        super().destroy()


def recover_quake():
    """Start-up failsafe: an earthquake that was cut short (Toolbox was closed by force, the PC lost power, ...) left a marker
    behind. The desktop icons are put back before anybody notices. Quick when there is nothing to do."""
    path = os.path.join(str(DATA_DIR / "silly"), "desktop_icons.json")
    try:
        if se.has_pending(path):
            threading.Thread(target=lambda: se.revert_quake(se.WinDesktop, path), daemon=True).start()
    except Exception:                                            # noqa: BLE001
        pass
