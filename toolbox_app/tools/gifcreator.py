"""GIF creator: drag a box around part of your screen, say how long to record and when to start, then
trim / speed up / shrink the result in the Toolbox and save it as a GIF (straight to the desktop if you like)."""
import math
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import dpi, resizer
from toolbox_app import capture_engine as cap
from toolbox_app import gif_engine as ge
from toolbox_app.core import (BaseTool, bind_delete, focus_when_idle, load_config, log_error, open_folder,
                              save_config, unique_path)

DEFAULTS = {"seconds": 5, "delay": 3, "fps": 15, "size": "Full size", "cursor": True, "auto": True,
            "colors": 256, "loop": "Forever", "dither": False, "limit": "No limit"}
PREVIEW_W, PREVIEW_H = 460, 290
FRAME_RATE_SAME = "As recorded"
BORDER = 3                                  # thickness of the red outline drawn around the recorded area ...
GAP = 3                                     # ... and the free space between it and the area (display scaling rounds positions)
START_GRACE_MS = 450                        # time the Toolbox window needs to get out of the way before we look at the screen


# ====================================================================== choosing the area
class RegionPicker:
    """A dimmed copy of the whole desktop to drag a box on. Calls on_done((x, y, w, h)) or on_done(None)."""

    def __init__(self, root, on_done, hint="Drag a box around what you want to record     Esc = cancel"):
        from PIL import ImageEnhance, ImageTk
        self.root, self.on_done, self.region_text = root, on_done, None
        self.vx, self.vy = root.winfo_vrootx(), root.winfo_vrooty()
        self.vw, self.vh = root.winfo_vrootwidth(), root.winfo_vrootheight()
        shot = ge.grab_screen()
        # real pixels per window-system unit (1.25 at Windows display scaling of 125%)
        self.scale = (shot.width / max(1, self.vw), shot.height / max(1, self.vh))
        if shot.size != (self.vw, self.vh):
            shot = shot.resize((self.vw, self.vh))
        self.photo = ImageTk.PhotoImage(ImageEnhance.Brightness(shot).enhance(0.45))
        top = self.top = tk.Toplevel(root)
        top.overrideredirect(True)
        top.geometry(f"{self.vw}x{self.vh}{self.vx:+d}{self.vy:+d}")
        try:
            top.attributes("-topmost", True)
        except tk.TclError:
            pass
        c = self.canvas = tk.Canvas(top, width=self.vw, height=self.vh, highlightthickness=0, bd=0, cursor="crosshair")
        c.pack()
        c.create_image(0, 0, image=self.photo, anchor="nw")
        tx = self.vw // 2
        c.create_rectangle(tx - 260, 24, tx + 260, 58, fill="#111111", outline="")
        c.create_text(tx, 41, text=hint, fill="#ffffff", font=("Segoe UI", 11))
        self.rect = c.create_rectangle(0, 0, 0, 0, outline="#ffffff", width=2, state="hidden")
        self.rect2 = c.create_rectangle(0, 0, 0, 0, outline="#000000", width=1, dash=(4, 4), state="hidden")
        self.tag_bg = c.create_rectangle(0, 0, 0, 0, fill="#111111", outline="", state="hidden")
        self.tag = c.create_text(0, 0, text="", fill="#ffffff", font=("Segoe UI", 10, "bold"), anchor="nw", state="hidden")
        self.start = None
        c.bind("<ButtonPress-1>", self._press)
        c.bind("<B1-Motion>", self._drag)
        c.bind("<ButtonRelease-1>", self._release)
        c.bind("<Button-3>", lambda e: self._finish(None))
        for w in (top, c):
            w.bind("<Escape>", lambda e: self._finish(None))
        top.update_idletasks()
        top.focus_force()
        c.focus_set()

    def _press(self, e):
        self.start = (e.x, e.y)
        self._drag(e)

    def _drag(self, e):
        if self.start is None:
            return
        c = self.canvas
        x1, y1, x2, y2 = self.start[0], self.start[1], e.x, e.y
        for item in (self.rect, self.rect2):
            c.coords(item, x1, y1, x2, y2)
            c.itemconfigure(item, state="normal")
        w, h = abs(x2 - x1), abs(y2 - y1)
        c.itemconfigure(self.tag, text=f" {w} × {h} ", state="normal")
        tx, ty = min(x1, x2), max(y1, y2) + 6
        if ty > self.vh - 28:
            ty = min(y1, y2) - 26
        c.coords(self.tag, tx, ty)
        bb = c.bbox(self.tag)
        c.coords(self.tag_bg, bb)
        c.itemconfigure(self.tag_bg, state="normal")
        c.tag_raise(self.tag)

    def _release(self, e):
        if self.start is None:
            return
        x, y, w, h = ge.normalize_region(self.start[0], self.start[1], e.x, e.y)
        self.start = None
        if w < ge.MIN_REGION or h < ge.MIN_REGION:
            self._finish(None, too_small=True)
            return
        self._finish((x + self.vx, y + self.vy, w, h))

    def _finish(self, region, too_small=False):
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        self.on_done(region, too_small, self.scale)


# ====================================================================== the outline + countdown while recording
class RecordingOverlay:
    """A red frame drawn just OUTSIDE the recorded area, and a small bar with the countdown and a Stop button.
    (Nothing of it lands in the recording: the frame is outside, and the bar goes outside too when there is
    room - otherwise Windows is asked to leave it out of screen captures.)"""

    def __init__(self, root, region, on_stop, on_pause=None):
        self.root, self.region = root, region
        x, y, w, h = region
        vx, vy, vw, vh = root.winfo_vrootx(), root.winfo_vrooty(), root.winfo_vrootwidth(), root.winfo_vrootheight()
        self.windows = []
        t, gap = BORDER, GAP
        o = t + gap
        for gx, gy, gw, gh in ((x - o, y - o, w + 2 * o, t), (x - o, y + h + gap, w + 2 * o, t),
                               (x - o, y - gap, t, h + 2 * gap), (x + w + gap, y - gap, t, h + 2 * gap)):
            self.windows.append(self._plain(f"{gw}x{gh}{gx:+d}{gy:+d}", "#ff3b30"))
        bar = self.bar = tk.Toplevel(root)
        bar.overrideredirect(True)
        bar.configure(bg="#1c1c1e")
        try:
            bar.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.dot = tk.Label(bar, text="", bg="#1c1c1e", fg="#ffffff", font=("Segoe UI", 10, "bold"), padx=10, pady=5)
        self.dot.pack(side="left")
        self.stop_btn = tk.Button(bar, text="Stop", command=on_stop, bg="#ff3b30", fg="#ffffff", relief="flat",
                                  activebackground="#ff6a60", activeforeground="#ffffff", padx=10, cursor="hand2")
        self.stop_btn.pack(side="left", padx=(0, 6), pady=4)
        self.pause_btn = None
        if on_pause is not None:
            self.pause_btn = tk.Button(bar, text="Pause", command=on_pause, bg="#3a3a3c", fg="#ffffff", relief="flat",
                                       activebackground="#55555a", activeforeground="#ffffff", padx=10, cursor="hand2")
            self.pause_btn.pack(side="left", padx=(0, 6), pady=4)
        self.hint = tk.Label(bar, text="or press Esc", bg="#1c1c1e", fg="#9a9aa0", font=("Segoe UI", 9), padx=2)
        self.hint.pack(side="left", padx=(0, 8))
        self.set_text("Getting ready...")
        bar.update_idletasks()
        bw, bh = bar.winfo_reqwidth(), bar.winfo_reqheight()
        bx = max(vx, min(x + w // 2 - bw // 2, vx + vw - bw))
        if y + h + o + 6 + bh <= vy + vh:
            by = y + h + o + 6
        elif y - o - 6 - bh >= vy:
            by = y - o - 6 - bh
        else:
            bx, by = x + 8, y + 8                        # no room outside: it sits inside, hidden from the capture below
        bar.geometry(f"{bw}x{bh}{bx:+d}{by:+d}")
        self.exclude_from_capture(bar)

    def _plain(self, geometry, color):
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.configure(bg=color)
        win.geometry(geometry)
        try:
            win.attributes("-topmost", True)
        except tk.TclError:
            pass
        return win

    @staticmethod
    def exclude_from_capture(win):
        """Windows 10 (2004+): keep this window out of screenshots and screen recordings."""
        try:
            import ctypes
            win.update_idletasks()
            hwnd = ctypes.windll.user32.GetAncestor(win.winfo_id(), 2)
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)
        except Exception:                                # noqa: BLE001 - not Windows, or an older Windows
            pass

    def set_paused(self, paused):
        if self.pause_btn is not None:
            self.pause_btn.configure(text="Resume" if paused else "Pause")

    def set_text(self, text, recording=False):
        self.dot.configure(text=text, fg="#ff453a" if recording else "#ffffff")

    def destroy(self):
        for w in self.windows + [self.bar]:
            try:
                w.destroy()
            except tk.TclError:
                pass
        self.windows = []


# ====================================================================== the tool
def _int(var, lo, hi, default):
    try:
        value = int(float(str(var.get()).strip().replace(",", ".")))
    except (ValueError, tk.TclError):
        return default
    return max(lo, min(hi, value))


class GifCreatorTool(BaseTool):
    TITLE = "GIF creator"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.cfg = dict(DEFAULTS)
        self.cfg.update({k: v for k, v in load_config().get("gifcreator", {}).items() if k in DEFAULTS})
        self.region = None
        self.screen_scale = (1.0, 1.0)       # real screen pixels per window-system unit (> 1 with Windows display scaling)
        self._hidden = False
        self.rec_frames, self.frames, self.history = [], [], []
        self.a = self.b = self.cur = 0
        self.saved = True                    # nothing recorded yet = nothing to lose
        self.phase = "idle"                  # idle / picking / countdown / recording / saving
        self.recorder = self.overlay = None
        self.listener = None
        self._esc = threading.Event()
        self._prev_state = "normal"
        self._photo = None
        self._plan, self._plan_pos, self._play_job = [], 0, None
        self.playing = False
        self._lock_ui = False
        self.last_path = None
        self.pal = None
        self._build()
        self.start_polling()

    # ------------------------------------------------------------ building the screen
    def _card(self, parent):
        f = tk.Frame(parent)
        f._card = True
        return f

    def _combo(self, parent, var, values, width=16):
        cb = ttk.Combobox(parent, textvariable=var, values=values, state="readonly", width=width)
        return cb

    def _build(self):
        body = self.body
        tk.Label(body, text="Record part of your screen, tidy it up here, then save it as a GIF.",
                 fg="#666666", anchor="w").pack(fill="x", padx=12, pady=(10, 0))

        # ---- 1. record
        rec = self.rec_card = self._card(body)
        rec.pack(fill="x", padx=12, pady=(10, 0))
        inner = tk.Frame(rec)
        inner.pack(fill="x", padx=12, pady=10)
        tk.Label(inner, text="1.  Record", font=("Segoe UI", 11, "bold"), anchor="w").grid(row=0, column=0, columnspan=6, sticky="w")
        self.area_btn = tk.Button(inner, text="Select area...", command=self.select_area)
        self.area_btn.grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.area_label = tk.Label(inner, text="Nothing selected yet - click the button, then drag a box on your screen.",
                                   fg="#666666", anchor="w")
        self.area_label.grid(row=1, column=1, columnspan=5, sticky="w", padx=(10, 0), pady=(8, 0))

        self.v_seconds = tk.StringVar(value=str(self.cfg["seconds"]))
        self.v_delay = tk.StringVar(value=str(self.cfg["delay"]))
        self.v_fps = tk.StringVar(value=str(self.cfg["fps"]))
        self.v_size = tk.StringVar(value=self.cfg["size"] if self.cfg["size"] in dict(ge.SIZE_CHOICES) else "Full size")
        self.v_cursor = tk.BooleanVar(value=bool(self.cfg["cursor"]))
        tk.Label(inner, text="Record for").grid(row=2, column=0, sticky="w", pady=(10, 0))
        row = tk.Frame(inner)
        row.grid(row=2, column=1, sticky="w", padx=(10, 0), pady=(10, 0))
        self.sp_seconds = tk.Spinbox(row, from_=1, to=ge.MAX_SECONDS, width=5, textvariable=self.v_seconds)
        self.sp_seconds.pack(side="left")
        tk.Label(row, text="seconds").pack(side="left", padx=(6, 0))
        tk.Label(inner, text="Start delay").grid(row=2, column=2, sticky="w", padx=(26, 0), pady=(10, 0))
        row = tk.Frame(inner)
        row.grid(row=2, column=3, sticky="w", padx=(10, 0), pady=(10, 0))
        self.sp_delay = tk.Spinbox(row, from_=0, to=60, width=5, textvariable=self.v_delay)
        self.sp_delay.pack(side="left")
        tk.Label(row, text="seconds").pack(side="left", padx=(6, 0))

        tk.Label(inner, text="Frames per second").grid(row=3, column=0, sticky="w", pady=(8, 0))
        self.cb_fps = self._combo(inner, self.v_fps, [str(f) for f in ge.FPS_CHOICES], 6)
        self.cb_fps.grid(row=3, column=1, sticky="w", padx=(10, 0), pady=(8, 0))
        tk.Label(inner, text="Picture size").grid(row=3, column=2, sticky="w", padx=(26, 0), pady=(8, 0))
        self.cb_size = self._combo(inner, self.v_size, [n for n, _ in ge.SIZE_CHOICES], 14)
        self.cb_size.grid(row=3, column=3, sticky="w", padx=(10, 0), pady=(8, 0))
        self.chk_cursor = tk.Checkbutton(inner, text="Show the mouse pointer", variable=self.v_cursor, anchor="w")
        self.chk_cursor.grid(row=3, column=4, columnspan=2, sticky="w", padx=(26, 0), pady=(8, 0))

        self.v_auto = tk.BooleanVar(value=bool(self.cfg["auto"]))
        self.chk_auto = tk.Checkbutton(inner, text="Start recording as soon as I have selected the area (after the delay above)",
                                       variable=self.v_auto, anchor="w")
        self.v_auto.trace_add("write", lambda *a: self._auto_changed())
        self.chk_auto.grid(row=4, column=0, columnspan=6, sticky="w", pady=(8, 0))
        bottom = tk.Frame(inner)
        bottom.grid(row=5, column=0, columnspan=6, sticky="we", pady=(12, 0))
        self.rec_btn = tk.Button(bottom, text="●  Start recording", command=self.start_recording, padx=12, pady=3)
        self.rec_btn.pack(side="left")
        self.rec_note = tk.Label(bottom, text="", fg="#666666", anchor="w", justify="left", wraplength=520)
        self.rec_note.pack(side="left", padx=12)
        for var in (self.v_seconds, self.v_fps, self.v_size):
            var.trace_add("write", lambda *a: self._update_note())
        self._auto_changed()
        self._update_note()

        # ---- 2. edit
        ed = self.edit_card = self._card(body)
        ed.pack(fill="x", padx=12, pady=(10, 12))
        tk.Label(ed, text="2.  Edit and save", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x", padx=12, pady=(10, 0))
        self.placeholder = tk.Label(ed, text="Your recording shows up here when it is done, so you can shorten it, "
                                             "change its speed or size, and then save it.",
                                    fg="#666666", anchor="w", justify="left", wraplength=700)
        self.placeholder.pack(fill="x", padx=12, pady=(6, 12))
        self.editor = tk.Frame(ed)                      # packed after the first recording
        self._build_editor()

    def _build_editor(self):
        e = self.editor
        left = tk.Frame(e)
        left.pack(side="left", anchor="n", padx=(12, 8), pady=(6, 12))
        self.canvas = tk.Canvas(left, width=dpi.px(PREVIEW_W), height=dpi.px(PREVIEW_H), highlightthickness=1, bd=0)
        self.canvas.pack()
        resizer.make_resizable(self.canvas, key="gif.preview", min_size=(240, 150), on_resize=lambda w, h: self._show(self.cur), wheel=True)
        bind_delete(self.canvas, self.remove_frame)         # Delete removes the frame you are looking at
        focus_when_idle(self.canvas)
        ctl = tk.Frame(left)
        ctl.pack(fill="x", pady=(6, 0))
        self.play_btn = tk.Button(ctl, text="▶  Play", width=9, command=self.toggle_play)
        self.play_btn.pack(side="left")
        self.scrub = ttk.Scale(ctl, from_=0, to=1, orient="horizontal", command=self._scrub)
        self.scrub.pack(side="left", fill="x", expand=True, padx=8)
        self.frame_label = tk.Label(ctl, text="", width=16, anchor="e")
        self.frame_label.pack(side="left")
        row = tk.Frame(left)
        row.pack(fill="x", pady=(6, 0))
        self.remove_btn = tk.Button(row, text="Remove this frame", command=self.remove_frame)
        self.remove_btn.pack(side="left")
        self.undo_btn = tk.Button(row, text="Undo", command=self.undo)
        self.undo_btn.pack(side="left", padx=6)
        self.reset_btn = tk.Button(row, text="Reset all edits", command=self.reset_edits)
        self.reset_btn.pack(side="left")

        right = tk.Frame(e)
        right.pack(side="left", fill="both", expand=True, anchor="n", padx=(8, 12), pady=(6, 12))
        tk.Label(right, text="Shorten", font=("Segoe UI", 10, "bold"), anchor="w").grid(row=0, column=0, columnspan=2, sticky="w")
        self.lbl_a = tk.Label(right, text="Start", anchor="w", width=16)
        self.lbl_a.grid(row=1, column=0, sticky="w")
        self.scale_a = ttk.Scale(right, from_=0, to=1, orient="horizontal", command=self._trim_a)
        self.scale_a.grid(row=1, column=1, sticky="we", padx=(6, 0))
        self.lbl_b = tk.Label(right, text="End", anchor="w", width=16)
        self.lbl_b.grid(row=2, column=0, sticky="w")
        self.scale_b = ttk.Scale(right, from_=0, to=1, orient="horizontal", command=self._trim_b)
        self.scale_b.grid(row=2, column=1, sticky="we", padx=(6, 0))

        tk.Label(right, text="Change", font=("Segoe UI", 10, "bold"), anchor="w").grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.v_speed = tk.StringVar(value="1×")
        self.v_maxfps = tk.StringVar(value=FRAME_RATE_SAME)
        self.v_scale = tk.StringVar(value="100%")
        self.v_colors = tk.StringVar(value=f"{self.cfg['colors']} colours" if self.cfg["colors"] in ge.COLOR_CHOICES else "256 colours")
        self.v_loop = tk.StringVar(value=self.cfg["loop"] if self.cfg["loop"] in dict(ge.LOOP_CHOICES) else "Forever")
        self.v_dither = tk.BooleanVar(value=bool(self.cfg["dither"]))
        self.v_reverse = tk.BooleanVar(value=False)
        self.v_boomerang = tk.BooleanVar(value=False)
        rows = [("Speed", self.v_speed, [self._speed_text(s) for s in ge.SPEED_CHOICES]),
                ("Frame rate", self.v_maxfps, [FRAME_RATE_SAME] + [f"{f} per second" for f in reversed(ge.FPS_CHOICES)]),
                ("Size", self.v_scale, [f"{int(s * 100)}%" for s in ge.SCALE_CHOICES]),
                ("Colours", self.v_colors, [f"{c} colours" for c in ge.COLOR_CHOICES]),
                ("Repeat", self.v_loop, [n for n, _ in ge.LOOP_CHOICES])]
        self.combos = {}
        for i, (label, var, values) in enumerate(rows, start=4):
            tk.Label(right, text=label, anchor="w").grid(row=i, column=0, sticky="w", pady=2)
            cb = self._combo(right, var, values, 20)
            cb.grid(row=i, column=1, sticky="w", padx=(6, 0), pady=2)
            self.combos[label] = cb
        self.chk_reverse = tk.Checkbutton(right, text="Play backwards", variable=self.v_reverse, anchor="w")
        self.chk_reverse.grid(row=9, column=0, columnspan=2, sticky="w")
        self.chk_boom = tk.Checkbutton(right, text="Play forwards, then backwards", variable=self.v_boomerang, anchor="w")
        self.chk_boom.grid(row=10, column=0, columnspan=2, sticky="w")
        self.chk_dither = tk.Checkbutton(right, text="Smoother colours (bigger file)", variable=self.v_dither, anchor="w")
        self.chk_dither.grid(row=11, column=0, columnspan=2, sticky="w")
        for var in (self.v_speed, self.v_maxfps, self.v_scale, self.v_colors, self.v_loop, self.v_dither,
                    self.v_reverse, self.v_boomerang):
            var.trace_add("write", lambda *a: self._options_changed())
        right.grid_columnconfigure(1, weight=1)

        self.info_label = tk.Label(right, text="", anchor="w", justify="left", font=("Segoe UI", 10, "bold"), wraplength=300)
        self.info_label.grid(row=12, column=0, columnspan=2, sticky="we", pady=(12, 0))
        self.size_btn = tk.Button(right, text="Check file size", command=self.check_size)
        self.size_btn.grid(row=13, column=0, sticky="w", pady=(6, 0))
        self.size_label = tk.Label(right, text="", fg="#666666", anchor="w")
        self.size_label.grid(row=13, column=1, sticky="w", padx=(6, 0), pady=(6, 0))
        tk.Label(right, text="Keep it under", anchor="w").grid(row=14, column=0, sticky="w", pady=(8, 0))
        limit_names = [name for name, _mb in cap.DISCORD_TARGETS]
        self.v_limit = tk.StringVar(value=self.cfg["limit"] if self.cfg["limit"] in limit_names else limit_names[0])
        self.cb_limit = self._combo(right, self.v_limit, limit_names, 28)
        self.cb_limit.grid(row=14, column=1, sticky="w", padx=(6, 0), pady=(8, 0))
        save = tk.Frame(right)
        save.grid(row=15, column=0, columnspan=2, sticky="we", pady=(12, 0))
        self.save_btn = tk.Button(save, text="Save to desktop", command=self.save_to_desktop, padx=12, pady=3)
        self.save_btn.pack(side="left")
        self.saveas_btn = tk.Button(save, text="Save as...", command=self.save_as)
        self.saveas_btn.pack(side="left", padx=6)
        self.discard_btn = tk.Button(save, text="Discard", command=self.discard)
        self.discard_btn.pack(side="left")
        self.status = tk.Label(right, text="", anchor="nw", justify="left", wraplength=300, height=3)
        self.status.grid(row=16, column=0, columnspan=2, sticky="we", pady=(8, 0))
        self.show_btn = tk.Button(right, text="Show in folder", command=self.show_in_folder)
        self.show_btn.grid(row=17, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.show_btn.grid_remove()

    @staticmethod
    def _speed_text(s):
        return f"{s:g}×"

    def apply_theme_extras(self, pal):
        self.pal = pal
        self.canvas.configure(bg=pal["bg"], highlightbackground=pal["border"], highlightcolor=pal["border"])
        if self.frames and self.phase in ("idle", "saving"):
            self._show(self.cur)
        else:
            self._draw_empty()

    # ------------------------------------------------------------ reading the settings
    def settings(self):
        seconds = _int(self.v_seconds, 1, ge.MAX_SECONDS, DEFAULTS["seconds"])
        delay = _int(self.v_delay, 0, 60, DEFAULTS["delay"])
        fps = _int(self.v_fps, 1, 60, DEFAULTS["fps"])
        scale = dict(ge.SIZE_CHOICES).get(self.v_size.get(), 1.0)
        return seconds, delay, fps, scale

    def _auto_changed(self):
        self.area_btn.configure(text="Select area and record" if self.v_auto.get() else "Select area...")
        self.rec_btn.configure(text="\u25cf  Record this area again" if self.v_auto.get() and ge.valid_region(self.region)
                               else "\u25cf  Start recording")

    # the main monitor's real size: tests replace this
    monitor_size = staticmethod(lambda root: dpi.primary_resolution(root))

    def limits(self):
        """(warn, max) bytes for a recording: higher on a 4K monitor, where the pictures are naturally big."""
        try:
            w, h = type(self).monitor_size(self.winfo_toplevel())
        except Exception:                                    # noqa: BLE001
            w, h = 1920, 1080
        return ge.limits(w, h)

    def _update_note(self):
        seconds, delay, fps, scale = self.settings()
        if not ge.valid_region(self.region):
            self.rec_note.configure(text="")
            return
        pw, ph = ge.physical_size(self.region, self.screen_scale)
        est = ge.estimate_bytes(pw, ph, fps, seconds, scale)
        w, h = ge.scaled_size(pw, ph, scale)
        text = f"{w} × {h} pixels, about {fps * seconds} pictures - needs about {ge.human_size(est)} of memory."
        if est > self.limits()[1]:
            text += "  That is too much: shorten it, lower the frame rate or pick a smaller size."
        self.rec_note.configure(text=text)

    def _save_cfg(self):
        seconds, delay, fps, scale = self.settings()
        cfg = {"seconds": seconds, "delay": delay, "fps": fps, "size": self.v_size.get(), "cursor": bool(self.v_cursor.get()), "auto": bool(self.v_auto.get()),
               "colors": self._colors(), "loop": self.v_loop.get(), "dither": bool(self.v_dither.get()),
               "limit": self.v_limit.get()}
        save_config({"gifcreator": cfg})

    # ------------------------------------------------------------ the window gets out of the way
    def _hide_window(self):
        root = self.winfo_toplevel()
        try:
            self._prev_state = root.state()
            root.iconify()
            self._hidden = True
        except tk.TclError:
            pass

    def _show_window(self):
        root = self.winfo_toplevel()
        try:
            self._hidden = False
            root.deiconify()
            root.lift()
            root.focus_force()
        except tk.TclError:
            pass

    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        for w in (self.area_btn, self.rec_btn, self.sp_seconds, self.sp_delay, self.cb_fps, self.cb_size, self.chk_cursor, self.chk_auto):
            try:
                w.configure(state=state if w is not self.cb_fps and w is not self.cb_size else ("disabled" if busy else "readonly"))
            except tk.TclError:
                pass

    # ------------------------------------------------------------ 1. picking the area
    def select_area(self):
        if self.phase != "idle":
            return
        if self.v_auto.get() and self.frames and not self.saved and not messagebox.askyesno(
                "GIF creator", "Your current recording has not been saved. Replace it with a new one?", parent=self):
            return
        self.phase = "picking"
        self._pause()
        self._set_busy(True)
        self._hide_window()
        self.after(START_GRACE_MS, self._open_picker)

    def _open_picker(self):
        if not self.alive:
            return
        try:
            RegionPicker(self.winfo_toplevel(), self._picked)
        except Exception as exc:                          # noqa: BLE001
            log_error()
            self._picked(None, False, error=f"{exc.__class__.__name__}: {exc}")

    def _picked(self, region, too_small=False, scale=(1.0, 1.0), error=None):
        self.phase = "idle"
        self._set_busy(False)
        if error or too_small or region is None or not self.v_auto.get():
            self._show_window()
        if error:
            messagebox.showerror("GIF creator", f"The screen could not be read:\n\n{error}", parent=self)
            return
        if too_small:
            messagebox.showinfo("GIF creator", f"That box is too small. Pick an area of at least {ge.MIN_REGION} × {ge.MIN_REGION} pixels.",
                                parent=self)
            return
        if region is None:
            return
        self.region, self.screen_scale = region, scale
        pw, ph = ge.physical_size(region, scale)
        self.area_label.configure(text=f"Area: {pw} × {ph} pixels   (top-left corner at {region[0]}, {region[1]})", fg="#666666")
        self._auto_changed()
        self._update_note()
        if self.v_auto.get():                             # the Toolbox window is still out of the way: go straight on
            self.start_recording(from_picker=True)

    # ------------------------------------------------------------ recording
    def start_recording(self, from_picker=False):
        if self.phase != "idle":
            return
        if not ge.valid_region(self.region):
            self._show_window()
            messagebox.showinfo("GIF creator", "Choose the area to record first: click \"Select area...\" and drag a box on your screen.",
                                parent=self)
            return
        seconds, delay, fps, scale = self.settings()
        pw, ph = ge.physical_size(self.region, self.screen_scale)
        est = ge.estimate_bytes(pw, ph, fps, seconds, scale)
        warn_at, max_at = self.limits()
        if est > max_at:
            self._show_window()
            messagebox.showwarning("GIF creator", f"This would need about {ge.human_size(est)} of memory. Record for a shorter time, "
                                                  "use a lower frame rate or a smaller picture size.", parent=self)
            return
        if est > warn_at:
            self._show_window()
            if not messagebox.askyesno(
                    "GIF creator", f"This recording will need about {ge.human_size(est)} of memory, and the computer may get slow. "
                                   "Record anyway?", parent=self):
                return
        if not from_picker and self.frames and not self.saved and not messagebox.askyesno(
                "GIF creator", "Your current recording has not been saved. Replace it with a new one?", parent=self):
            return
        self._save_cfg()
        self._pause()
        self.phase = "countdown"
        self._esc.clear()
        self._set_busy(True)
        self.status.configure(text="")
        if self._hidden:                                  # already out of the way (we come straight from picking the area)
            self.after(80, lambda: self._begin_countdown(delay))
        else:
            self._hide_window()
            self.after(START_GRACE_MS, lambda: self._begin_countdown(delay))

    def _begin_countdown(self, delay):
        if not self.alive or self.phase != "countdown":
            return
        try:
            self.overlay = RecordingOverlay(self.winfo_toplevel(), self.region, self.stop_recording)
        except Exception:                                 # noqa: BLE001
            log_error()
            self.overlay = None
        self._start_listener()
        self._t_start = time.perf_counter() + delay
        self._tick()

    def _start_listener(self):
        """Esc stops the recording even though another program has the keyboard (needs pynput; optional)."""
        self.listener = None
        try:
            from pynput import keyboard
            esc = self._esc

            def on_press(key):
                if key == keyboard.Key.esc:
                    esc.set()
            self.listener = keyboard.Listener(on_press=on_press)
            self.listener.daemon = True
            self.listener.start()
        except Exception:                                 # noqa: BLE001
            self.listener = None

    def _stop_listener(self):
        if self.listener is not None:
            try:
                self.listener.stop()
            except Exception:                             # noqa: BLE001
                pass
            self.listener = None

    def stop_recording(self):
        """The Stop button: cancels during the countdown, keeps what was recorded so far while recording."""
        self._esc.set()

    def _tick(self):
        if not self.alive:
            return
        esc = self._esc.is_set()
        if self.phase == "countdown":
            if esc:
                self._end_recording(cancelled=True)
                return
            left = self._t_start - time.perf_counter()
            if left > 0:
                if self.overlay is not None:
                    self.overlay.set_text(f"Recording starts in {math.ceil(left)}...")
                self.after(100, self._tick)
                return
            self._begin_capture()
        if self.phase == "recording":
            rec = self.recorder
            if esc:
                rec.stop.set()
            if not rec.is_alive():
                self._end_recording()
                return
            shown = min(time.perf_counter() - self._cap_start, self._seconds)
            if self.overlay is not None:
                self.overlay.set_text(f"● REC  {shown:0.1f} / {self._seconds} s", True)
            self.after(100, self._tick)

    def _begin_capture(self):
        seconds, delay, fps, scale = self.settings()
        self._seconds = seconds
        self.recorder = ge.Recorder(ge.physical_bbox(self.region, self.screen_scale), fps=fps, seconds=seconds, scale=scale,
                                    cursor=bool(self.v_cursor.get()), grab=ge.grab_region, pointer_scale=self.screen_scale)
        self.phase = "recording"
        self._cap_start = time.perf_counter()
        self.recorder.start()

    def _end_recording(self, cancelled=False):
        rec, self.recorder = self.recorder, None
        self._stop_listener()
        if self.overlay is not None:
            self.overlay.destroy()
            self.overlay = None
        self.phase = "idle"
        self._esc.clear()
        self._set_busy(False)
        self._show_window()
        if cancelled or rec is None:
            self.status.configure(text="Recording cancelled.")
            return
        rec.join(2)
        frames = rec.frames()
        if rec.error:
            messagebox.showerror("GIF creator", f"Recording stopped because the screen could not be read:\n\n{rec.error}", parent=self)
        if not frames:
            if not rec.error:
                messagebox.showinfo("GIF creator", "Nothing was recorded.", parent=self)
            return
        self.load_recording(frames)

    def load_recording(self, frames):
        """Put a finished recording into the editor."""
        self.rec_frames = list(frames)
        self.history = []
        self.saved = False
        self.last_path = None
        self.show_btn.grid_remove()
        self.reset_edits(first=True)
        self.placeholder.pack_forget()
        self.editor.pack(fill="x")
        self.status.configure(text=f"Recorded {len(frames)} pictures. Play it, trim it, then save.")
        self.size_label.configure(text="")
        self.apply_theme_extras(self.pal) if self.pal else None
        self.play()

    # ------------------------------------------------------------ the preview
    def _view_size(self):
        """The preview box as it is now (the person can drag its edges)."""
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        return (w, h) if w > 60 and h > 60 else (dpi.px(PREVIEW_W), dpi.px(PREVIEW_H))

    def _draw_empty(self):
        self.canvas.delete("all")

    def _show(self, idx):
        if not self.frames:
            self._draw_empty()
            return
        from PIL import Image, ImageTk
        idx = max(0, min(idx, len(self.frames) - 1))
        self.cur = idx
        im = self.frames[idx].img
        pw, ph = self._view_size()
        s = min(pw / im.width, ph / im.height, 1.0)
        if s < 1.0:
            im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.BILINEAR)
        self._photo = ImageTk.PhotoImage(im)
        self.canvas.delete("all")
        self.canvas.create_image(pw // 2, ph // 2, image=self._photo)
        self._lock_ui = True
        try:
            self.scrub.set(idx)
        finally:
            self._lock_ui = False
        self.frame_label.configure(text=f"Picture {idx + 1} of {len(self.frames)}")

    def _scrub(self, value):
        if self._lock_ui or not self.frames:
            return
        self._pause()
        self._show(int(round(float(value))))

    def toggle_play(self):
        self._pause() if self.playing else self.play()

    def play(self):
        if not self.frames:
            return
        self._plan = self.make_plan()
        self.playing = True
        self.play_btn.configure(text="❚❚  Pause")
        self._plan_pos = 0
        self._play_step()

    def _pause(self):
        self.playing = False
        if self._play_job is not None:
            try:
                self.after_cancel(self._play_job)
            except tk.TclError:
                pass
            self._play_job = None
        try:
            self.play_btn.configure(text="▶  Play")
        except tk.TclError:
            pass

    def _play_step(self):
        self._play_job = None
        if not self.playing or not self.alive or not self._plan:
            return
        idx, ms = self._plan[self._plan_pos % len(self._plan)]
        self._show(idx)
        self._plan_pos = (self._plan_pos + 1) % len(self._plan)
        self._play_job = self.after(ms, self._play_step)

    # ------------------------------------------------------------ the edits
    def _colors(self):
        try:
            return int(self.v_colors.get().split()[0])
        except (ValueError, IndexError):
            return 256

    def _speed(self):
        try:
            return float(self.v_speed.get().replace("×", ""))
        except ValueError:
            return 1.0

    def _max_fps(self):
        text = self.v_maxfps.get()
        return None if text == FRAME_RATE_SAME else int(text.split()[0])

    def _scale(self):
        try:
            return int(self.v_scale.get().replace("%", "")) / 100.0
        except ValueError:
            return 1.0

    def _loop(self):
        return dict(ge.LOOP_CHOICES).get(self.v_loop.get(), 0)

    def make_plan(self):
        return ge.build_plan(self.frames, self.a, self.b, self._speed(), self._max_fps(),
                             bool(self.v_reverse.get()), bool(self.v_boomerang.get()))

    def _times(self):
        return ge.frame_start_times(self.frames)

    def _set_trim_scales(self):
        n = len(self.frames)
        self._lock_ui = True
        try:
            for sc in (self.scale_a, self.scale_b, self.scrub):
                sc.configure(to=max(1, n - 1))
            self.scale_a.set(self.a)
            self.scale_b.set(self.b)
        finally:
            self._lock_ui = False

    def _trim_labels(self):
        if not self.frames:
            return
        t = self._times()
        self.lbl_a.configure(text=f"Start: {ge.seconds_text(t[self.a])}")
        self.lbl_b.configure(text=f"End: {ge.seconds_text(t[self.b] + self.frames[self.b].dur)}")

    def _trim_a(self, value):
        if self._lock_ui or not self.frames:
            return
        self.a = min(int(round(float(value))), self.b)
        self._trim_moved(self.a)

    def _trim_b(self, value):
        if self._lock_ui or not self.frames:
            return
        self.b = max(int(round(float(value))), self.a)
        self._trim_moved(self.b)

    def _trim_moved(self, show):
        self._lock_ui = True
        try:
            self.scale_a.set(self.a)
            self.scale_b.set(self.b)
        finally:
            self._lock_ui = False
        self._pause()
        self._show(show)
        self._options_changed(restart=False)

    def _options_changed(self, restart=True):
        if not self.frames:
            return
        self._trim_labels()
        plan = self.make_plan()
        scale = self._scale()
        w, h = ge.scaled_size(self.frames[0].img.width, self.frames[0].img.height, scale)
        self.info_label.configure(text=f"{len(plan)} pictures  ·  {ge.seconds_text(ge.plan_seconds(plan))}  ·  {w} × {h} pixels")
        self.size_label.configure(text="")
        if self.playing and restart:
            self.play()
        elif self.playing is False:
            self._plan = plan

    def _push_history(self):
        self.history.append((list(self.frames), self.a, self.b))
        if len(self.history) > 30:
            self.history.pop(0)

    def remove_frame(self):
        if len(self.frames) <= 1:
            messagebox.showinfo("GIF creator", "A GIF needs at least one picture.", parent=self)
            return
        self._pause()
        self._push_history()
        idx = self.cur
        del self.frames[idx]
        n = len(self.frames)
        if idx < self.a:
            self.a -= 1
        if idx <= self.b:
            self.b -= 1
        self.a = max(0, min(self.a, n - 1))
        self.b = max(self.a, min(self.b, n - 1))
        self._set_trim_scales()
        self._show(min(idx, n - 1))
        self._options_changed(restart=False)

    def undo(self):
        if not self.history:
            return
        self._pause()
        self.frames, self.a, self.b = self.history.pop()
        self.frames = list(self.frames)
        self._set_trim_scales()
        self._show(min(self.cur, len(self.frames) - 1))
        self._options_changed(restart=False)

    def reset_edits(self, first=False):
        self._pause()
        if not first:
            self._push_history()
        self.frames = list(self.rec_frames)
        self.a, self.b = 0, max(0, len(self.frames) - 1)
        self._lock_ui = True
        try:
            self.v_speed.set("1×")
            self.v_maxfps.set(FRAME_RATE_SAME)
            self.v_scale.set("100%")
            self.v_reverse.set(False)
            self.v_boomerang.set(False)
        finally:
            self._lock_ui = False
        self._set_trim_scales()
        self._show(0)
        self._options_changed(restart=False)

    def discard(self):
        if self.frames and not self.saved and not messagebox.askyesno(
                "GIF creator", "Throw this recording away without saving it?", parent=self):
            return
        self._pause()
        self.rec_frames, self.frames, self.history = [], [], []
        self.saved = True
        self.editor.pack_forget()
        self.placeholder.pack(fill="x", padx=12, pady=(6, 12))
        self.status.configure(text="")

    # ------------------------------------------------------------ saving
    def _encode_async(self, path):
        """Encode in the background. With a path the GIF is saved there; without one only its size is measured."""
        if self.phase != "idle" or not self.frames:
            return
        self._pause()
        snapshot, plan = list(self.frames), self.make_plan()
        opts = {"scale": self._scale(), "colors": self._colors(), "dither": bool(self.v_dither.get()), "loop": self._loop()}
        self._save_cfg()
        limit = cap.limit_from_label(self.v_limit.get()) if path is not None else 0
        self.phase = "saving"
        for b in (self.save_btn, self.saveas_btn, self.size_btn, self.remove_btn, self.undo_btn, self.reset_btn, self.discard_btn):
            b.configure(state="disabled")
        self.cb_limit.configure(state="disabled")
        self.status.configure(text="Working...")

        def work():
            try:
                data = ge.encode_to_bytes(snapshot, plan, progress=lambda d, t: self.post("progress", d, t),
                                          cancelled=self.cancel.is_set, **opts)
                if data is None:
                    return
                note = ""
                if path is not None and limit:
                    full = Path(path).with_name(Path(path).stem + ".tbfull.gif")
                    full.write_bytes(data)
                    try:
                        note = cap.fit_file(full, path, limit, cancel=self.cancel)
                    finally:
                        full.unlink(missing_ok=True)
                    data = Path(path).read_bytes()
                elif path is not None:
                    Path(path).write_bytes(data)
                self.post("encoded", path, len(data), note)
            except Exception as exc:                      # noqa: BLE001
                log_error()
                self.post("failed", str(exc) if isinstance(exc, cap.CaptureError) else f"{exc.__class__.__name__}: {exc}")
        threading.Thread(target=work, daemon=True).start()

    def _idle_buttons(self):
        self.phase = "idle"
        for b in (self.save_btn, self.saveas_btn, self.size_btn, self.remove_btn, self.undo_btn, self.reset_btn, self.discard_btn):
            b.configure(state="normal")
        self.cb_limit.configure(state="readonly")

    def handle_message(self, msg):
        kind = msg[0]
        if kind == "progress":
            if self.phase == "saving":
                self.status.configure(text=f"Working... {msg[1]} of {msg[2]}")
        elif kind == "encoded":
            _, path, size = msg[:3]
            note = msg[3] if len(msg) > 3 else ""
            self._idle_buttons()
            if path is None:
                self.status.configure(text="")
                self.size_label.configure(text=f"About {ge.human_size(size)}")
            else:
                self.saved = True
                self.last_path = Path(path)
                self.status.configure(text=f"Saved: {self.last_path.name}  ({ge.human_size(size)})\nin {self.last_path.parent}"
                                           + (f"\nMade smaller to fit: {note}" if note else ""))
                self.show_btn.grid()
        elif kind == "failed":
            self._idle_buttons()
            self.status.configure(text="")
            messagebox.showerror("GIF creator", f"The GIF could not be made:\n\n{msg[1]}", parent=self)

    def check_size(self):
        self._encode_async(None)

    def save_to_desktop(self):
        folder = ge.desktop_folder()
        self._encode_async(unique_path(folder, ge.default_name(), ".gif"))

    def save_as(self):
        if not self.frames:
            return
        path = filedialog.asksaveasfilename(parent=self, title="Save GIF", defaultextension=".gif",
                                            filetypes=[("GIF", "*.gif")], initialdir=str(ge.desktop_folder()),
                                            initialfile=ge.default_name() + ".gif")
        if path:
            self._encode_async(path)

    def show_in_folder(self):
        if self.last_path is not None:
            open_folder(str(self.last_path.parent))

    # ------------------------------------------------------------ leaving
    def is_working(self):
        return self.phase != "idle" or super().is_working()

    def needs_saving(self):
        return bool(self.frames) and not self.saved

    def save_for_close(self):
        """The GIF is saved to the Desktop in the background; the tool is closed once that has finished."""
        if not self.needs_saving():
            return True
        if self.phase == "idle":
            self.save_to_desktop()
        return False

    def confirm_close(self):
        if not self.frames or self.saved:
            return True
        return messagebox.askyesno("GIF creator", "Your GIF has not been saved yet. Leave without saving it?", parent=self)

    def go_back(self):
        if self.phase in ("countdown", "recording", "picking"):
            return
        if self.keep_alive:
            self.on_back()
            return
        if not self.confirm_close():
            return
        self._pause()
        super().go_back()

    def destroy(self):
        self.alive = False
        self._pause()
        self._stop_listener()
        if self.recorder is not None:
            self.recorder.stop.set()
        if self.overlay is not None:
            self.overlay.destroy()
            self.overlay = None
        super().destroy()
