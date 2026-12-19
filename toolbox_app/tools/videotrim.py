"""Video trimmer: open a video or a GIF, drag the two handles to choose the piece you want to keep and save it as a
new file (the original is never touched). Works for GIFs too, and can turn a video piece into a GIF or the other way."""
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import dpi, filedrop, resizer
from toolbox_app import trim_engine as te
from toolbox_app import transcribe_engine as tre
from toolbox_app.core import BaseTool, Cancelled, load_config, log_error, open_folder, save_config

CONFIG_KEY = "videotrim"
PREVIEW_W, PREVIEW_H = 480, 270
PREVIEW_DELAY_MS = 120                         # wait for the mouse to stop before making a new preview picture
NAME_BAD = '<>:"/\\|?*'
PAD = {"padx": 10, "pady": (10, 0)}
SAVE_FOLDER_SAME = "Next to the original"
SUBS_NONE = "Don't use subtitles"
SUBS_FILE_LABEL = "Save a matching .srt file"
SUBS_BURN_LABEL = "Draw them into the video"


def _card(parent):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="x", **PAD)
    inner = tk.Frame(card)
    inner.pack(fill="x", padx=14, pady=12)
    return inner


class _Either:
    """Something that says 'stop' when any of its events is set."""

    def __init__(self, *events):
        self.events = events

    def is_set(self):
        return any(e.is_set() for e in self.events)


# ====================================================================== the bar with the two handles
class RangeBar(tk.Canvas):
    """The whole length of the file as a bar. The two square handles mark the piece to keep; the thin line is the
    spot shown in the preview. Calls on_move(which, seconds) with which = 'start', 'end' or 'pos' while you drag."""
    HEIGHT, PAD, GRAB = 52, 14, 10

    def __init__(self, parent, on_move):
        super().__init__(parent, height=self.HEIGHT, highlightthickness=0, bd=0, cursor="hand2")
        self.on_move = on_move
        self.duration, self.start, self.end, self.pos = 0.0, 0.0, 0.0, 0.0
        self.colors = {"bg": "#ffffff", "track": "#d0d0d8", "keep": "#4f46e5", "handle": "#1f2937", "head": "#e11d48",
                       "dim": "#e8e8ee"}
        self.drag = None
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag", None))

    def set(self, duration=None, start=None, end=None, pos=None):
        if duration is not None:
            self.duration = float(duration)
        if start is not None:
            self.start = float(start)
        if end is not None:
            self.end = float(end)
        if pos is not None:
            self.pos = float(pos)
        self.redraw()

    def x_of(self, t):
        width = max(1, self.winfo_width() - 2 * self.PAD)
        return self.PAD + width * (t / self.duration if self.duration else 0)

    def t_of(self, x):
        width = max(1, self.winfo_width() - 2 * self.PAD)
        return min(max((x - self.PAD) / width, 0.0), 1.0) * self.duration

    def redraw(self):
        self.delete("all")
        c = self.colors
        self.configure(bg=c["bg"])
        h, top, bot = self.HEIGHT, 16, 36
        xs, xe, xp = self.x_of(self.start), self.x_of(self.end), self.x_of(self.pos)
        left, right = self.x_of(0), self.x_of(self.duration)
        self.create_rectangle(left, top, right, bot, fill=c["track"], outline="")
        if self.duration:
            self.create_rectangle(left, top, xs, bot, fill=c["dim"], outline="")
            self.create_rectangle(xe, top, right, bot, fill=c["dim"], outline="")
            self.create_rectangle(xs, top, xe, bot, fill=c["keep"], outline="")
            for x, tag in ((xs, "start"), (xe, "end")):
                self.create_rectangle(x - 5, top - 8, x + 5, bot + 8, fill=c["handle"], outline=c["bg"], tags=(tag,))
            self.create_line(xp, 6, xp, h - 6, fill=c["head"], width=2)
            self.create_polygon(xp - 5, 2, xp + 5, 2, xp, 9, fill=c["head"], outline="")

    def _press(self, e):
        if not self.duration:
            return
        xs, xe = self.x_of(self.start), self.x_of(self.end)
        near_s, near_e = abs(e.x - xs), abs(e.x - xe)
        if min(near_s, near_e) <= self.GRAB:
            self.drag = "start" if near_s < near_e or (near_s == near_e and e.x < xs) else "end"
        else:
            self.drag = "pos"
        self._motion(e)

    def _motion(self, e):
        if self.drag:
            self.on_move(self.drag, self.t_of(e.x))


# ====================================================================== the tool
class VideoTrimTool(BaseTool):
    TITLE = "Video tools"
    NEWS_ID = "Video trimmer"                          # (the tool keeps its old id, so saved settings, shortcuts and the menu position stay)
    TABS = [("trim", "Trim"), ("edit", "Edit")]

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.info = None
        self.start = self.end = self.pos = 0.0
        self.photo = None
        self.saving = False
        self.last_path = None
        self.job_stop = threading.Event()
        self._pv_after, self._pv_busy, self._pv_want = None, False, None
        self.pal = None
        self.subs, self.subs_path = None, None             # subtitles of the opened video (list of Segment) and where they came from
        cfg = load_config().get(CONFIG_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.scroller.pack_forget()                        # every tab scrolls (or fits) by itself
        from toolbox_app.scroll import ScrollFrame
        from toolbox_app.tools.videoedit import VideoEditor
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        self.trim_scroll = ScrollFrame(self.nb)
        self.edit_scroll = ScrollFrame(self.nb)
        self.nb.add(self.trim_scroll, text="  Trim  ")
        self.nb.add(self.edit_scroll, text="  Edit  ")
        self.register_tabs(self.nb, [("trim", self.trim_scroll), ("edit", self.edit_scroll)])
        self._build(self.trim_scroll.inner)
        self.editor = VideoEditor(self.edit_scroll.inner, self)
        self.editor.pack(fill="both", expand=True)
        filedrop.register(self.trim_scroll.inner, self._trim_drop, tree=True)      # a video dropped from Explorer opens here too
        self.start_polling()

    # ------------------------------------------------------------ building the window
    def _build(self, body):
        box = _card(body)
        tk.Label(box, text="Cut a piece out of a video or a GIF", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x")
        tk.Label(box, text="Open a file, drag the two square handles to the part you want to keep and save it. You "
                           "get a new file; the original isn't changed.", font=("Segoe UI", 9), fg="#666666",
                 anchor="w", justify="left", wraplength=520).pack(fill="x", pady=(2, 8))
        row = tk.Frame(box)
        row.pack(fill="x")
        self.open_btn = tk.Button(row, text="Open a video or GIF…", padx=12, pady=3, command=self.choose_file)
        self.open_btn.pack(side="left")
        self.file_label = tk.Label(row, text="Nothing opened yet", anchor="w", justify="left", wraplength=330)
        self.file_label.pack(side="left", padx=(10, 0), fill="x", expand=True)
        self.facts_label = tk.Label(box, text="", font=("Segoe UI", 9), fg="#666666", anchor="w", justify="left",
                                    wraplength=520)
        self.facts_label.pack(fill="x", pady=(6, 0))

        self.edit_card = _card(body)
        ed = self.edit_card
        self.canvas = tk.Canvas(ed, width=dpi.px(PREVIEW_W), height=dpi.px(PREVIEW_H), highlightthickness=1, bd=0, bg="#111111")
        self.canvas.pack()
        resizer.make_resizable(self.canvas, key="videotrim.preview", min_size=(240, 135), on_resize=self._pv_resized)
        self.time_label = tk.Label(ed, text="", font=("Segoe UI", 9), anchor="center")
        self.time_label.pack(fill="x", pady=(4, 2))
        self.bar = RangeBar(ed, self._bar_moved)
        self.bar.pack(fill="x", pady=(2, 4))
        step = tk.Frame(ed)
        step.pack()
        self.step_buttons = []
        for text, delta in (("◀◀ 1 s", -1.0), ("◀ 0.1 s", -0.1), ("0.1 s ▶", 0.1), ("1 s ▶▶", 1.0)):
            b = tk.Button(step, text=text, padx=6, pady=1, command=lambda d=delta: self.nudge(d))
            b.pack(side="left", padx=2)
            self.step_buttons.append(b)

        trow = tk.Frame(ed)
        trow.pack(fill="x", pady=(10, 0))
        self.start_var, self.end_var = tk.StringVar(), tk.StringVar()
        tk.Label(trow, text="Start").grid(row=0, column=0, sticky="w")
        self.start_entry = tk.Entry(trow, textvariable=self.start_var, width=11, justify="center")
        self.start_entry.grid(row=0, column=1, padx=(6, 4))
        self.start_here = tk.Button(trow, text="Use the red line", padx=6, pady=1, command=lambda: self.set_from_head("start"))
        self.start_here.grid(row=0, column=2)
        tk.Label(trow, text="End").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.end_entry = tk.Entry(trow, textvariable=self.end_var, width=11, justify="center")
        self.end_entry.grid(row=1, column=1, padx=(6, 4), pady=(6, 0))
        self.end_here = tk.Button(trow, text="Use the red line", padx=6, pady=1, command=lambda: self.set_from_head("end"))
        self.end_here.grid(row=1, column=2, pady=(6, 0))
        self.length_label = tk.Label(trow, text="", font=("Segoe UI", 10, "bold"))
        self.length_label.grid(row=0, column=3, rowspan=2, padx=(18, 0))
        for entry, which in ((self.start_entry, "start"), (self.end_entry, "end")):
            entry.bind("<Return>", lambda e, w=which: self.typed(w))
            entry.bind("<FocusOut>", lambda e, w=which: self.typed(w))

        opts = self.opts_card = _card(body)
        grid = tk.Frame(opts)
        grid.pack(fill="x")
        tk.Label(grid, text="Save as").grid(row=0, column=0, sticky="w")
        self.fmt_var = tk.StringVar()
        self.fmt_box = ttk.Combobox(grid, textvariable=self.fmt_var, state="readonly", width=34)
        self.fmt_box.grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.fmt_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        tk.Label(grid, text="Quality").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.q_var = tk.StringVar(value=self._quality_label(self.cfg.get("quality", 1)))
        self.q_box = ttk.Combobox(grid, textvariable=self.q_var, state="readonly", width=14,
                                  values=[label for label, _ in te.QUALITY])
        self.q_box.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=(6, 0))
        self.q_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())

        self.mode_var = tk.StringVar(value=self.cfg.get("mode", "exact") if self.cfg.get("mode") in ("fast", "exact") else "exact")
        self.exact_rb = tk.Radiobutton(opts, text="Exact: starts and ends exactly where you put the handles (takes a "
                                                  "little while)", variable=self.mode_var, value="exact",
                                       anchor="w", justify="left", wraplength=500, command=self.options_changed)
        self.exact_rb.pack(fill="x", pady=(10, 0))
        self.fast_rb = tk.Radiobutton(opts, text="Fast: no re-encoding, nearly instant and no quality loss, but a video "
                                                 "can only start at its nearest keyframe (a bit before your start)",
                                      variable=self.mode_var, value="fast", anchor="w", justify="left", wraplength=500,
                                      command=self.options_changed)
        self.fast_rb.pack(fill="x")
        self.mute_var = tk.BooleanVar(value=bool(self.cfg.get("mute", False)))
        self.mute_cb = tk.Checkbutton(opts, text="Remove the sound", variable=self.mute_var, anchor="w",
                                      command=self.options_changed)
        self.mute_cb.pack(fill="x", pady=(6, 0))
        srow = tk.Frame(opts)
        srow.pack(fill="x", pady=(8, 0))
        tk.Label(srow, text="Subtitles").pack(side="left")
        self.subs_var = tk.StringVar(value=SUBS_NONE)
        self.subs_box = ttk.Combobox(srow, textvariable=self.subs_var, state="disabled", width=30,
                                     values=[SUBS_NONE, SUBS_FILE_LABEL, SUBS_BURN_LABEL])
        self.subs_box.pack(side="left", padx=(8, 0))
        self.subs_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        self.subs_btn = tk.Button(srow, text="Choose .srt…", padx=8, pady=1, command=self.choose_subs)
        self.subs_btn.pack(side="left", padx=(8, 0))
        self.subs_label = tk.Label(opts, text="", font=("Segoe UI", 9), fg="#666666", anchor="w", justify="left", wraplength=500)
        self.subs_label.pack(fill="x", pady=(2, 0))
        self.mode_note = tk.Label(opts, text="", font=("Segoe UI", 9), fg="#666666", anchor="w", justify="left",
                                  wraplength=500)
        self.mode_note.pack(fill="x", pady=(4, 0))

        out = _card(body)
        self.name_var = tk.StringVar()
        nrow = tk.Frame(out)
        nrow.pack(fill="x")
        tk.Label(nrow, text="File name").pack(side="left")
        tk.Entry(nrow, textvariable=self.name_var, width=38).pack(side="left", padx=(8, 0), fill="x", expand=True)
        frow = tk.Frame(out)
        frow.pack(fill="x", pady=(6, 0))
        tk.Label(frow, text="Save in").pack(side="left")
        saved = self.cfg.get("folder")
        self.folder_var = tk.StringVar(value=saved if saved and Path(saved).is_dir() else SAVE_FOLDER_SAME)
        tk.Label(frow, textvariable=self.folder_var, anchor="w", wraplength=300, justify="left").pack(side="left", padx=(8, 0))
        tk.Button(frow, text="Change…", padx=8, pady=1, command=self.choose_folder).pack(side="right")
        tk.Button(frow, text="Same folder", padx=8, pady=1,
                  command=lambda: (self.folder_var.set(SAVE_FOLDER_SAME), self.options_changed())).pack(side="right", padx=(0, 6))

        act = _card(body)
        arow = tk.Frame(act)
        arow.pack(fill="x")
        self.save_btn = tk.Button(arow, text="Save the trimmed copy", padx=14, pady=4, command=self.save)
        self.save_btn.pack(side="left")
        self.stop_btn = tk.Button(arow, text="Cancel", padx=10, pady=4, command=self.job_stop.set, state="disabled")
        self.stop_btn.pack(side="left", padx=(8, 0))
        self.show_btn = tk.Button(arow, text="Show in folder", padx=10, pady=4, command=self.show_in_folder, state="disabled")
        self.show_btn.pack(side="right")
        self.progress = ttk.Progressbar(act, maximum=1.0)
        self.progress.pack(fill="x", pady=(8, 0))
        self.status = tk.Label(act, text="", font=("Segoe UI", 9), fg="#666666", anchor="w", justify="left", wraplength=520)
        self.status.pack(fill="x", pady=(4, 0))
        self.main_cards = [self.edit_card, self.opts_card, out, act]
        self.show_editor(False)
        self._draw_empty()

    @staticmethod
    def _quality_label(q):
        for label, value in te.QUALITY:
            if value == q:
                return label
        return te.QUALITY[1][0]

    def show_editor(self, on):
        """The editing part only appears once a file is open."""
        for card in self.main_cards:
            if on:
                card.master.pack(fill="x", **PAD)
            else:
                card.master.pack_forget()

    def apply_theme_extras(self, pal):
        self.pal = pal
        self.editor.apply_theme(pal)
        self.canvas.configure(bg="#111111", highlightbackground=pal["border"], highlightcolor=pal["border"])
        self.bar.colors.update({"bg": pal["bg"], "track": pal["border"], "keep": pal["accent"],
                                "handle": pal["fg"], "dim": pal.get("button", pal["bg"])})
        self.bar.redraw()
        self._draw_preview()

    # ------------------------------------------------------------ opening a file
    def choose_file(self):
        if self.saving:
            return
        path = filedialog.askopenfilename(parent=self, title="Choose a video or a GIF", filetypes=te.OPEN_TYPES,
                                          initialdir=self.cfg.get("last_dir") or str(Path.home()))
        if path:
            self.open_file(path)

    def _trim_drop(self, paths, _widget=None, _x=0, _y=0):
        for p in paths:
            if Path(p).is_file() and Path(p).suffix.lower() in te.VIDEO_EXTS + (te.GIF_EXT,):
                self.open_file(p)
                return
        self.status.configure(text="Drop a video or a GIF here to trim it.", fg="#666666")

    def open_file(self, path):
        """Open this video or GIF (also what the launcher calls when a file is sent here)."""
        if self.saving:
            return False
        try:
            self.nb.select(self.trim_scroll)
        except tk.TclError:
            pass
        self.status.configure(text="Reading the file…", fg="#666666")
        self.open_btn.configure(state="disabled")
        self.background(lambda: te.probe(path), lambda info, err: self._opened(path, info, err))
        return True

    def _opened(self, path, info, err):
        self.open_btn.configure(state="normal")
        if err is not None:
            self.status.configure(text="")
            messagebox.showwarning("Video trimmer", str(err) if isinstance(err, te.TrimError)
                                   else "That file could not be opened.", parent=self)
            if not isinstance(err, te.TrimError):
                log_error()
            return
        self.info = info
        self.start, self.end, self.pos = 0.0, info.duration, 0.0
        self.last_path = None
        self.show_btn.configure(state="disabled")
        self.progress.configure(value=0)
        self.status.configure(text="", fg="#666666")
        self.file_label.configure(text=Path(path).name)
        kind = "GIF" if info.is_gif else "video"
        bits = [f"{kind}, {te.format_time(info.duration)} long"]
        if info.width and info.height:
            bits.append(f"{info.width} × {info.height}")
        if info.frames:
            bits.append(f"{info.frames} pictures")
        elif info.fps:
            bits.append(f"{info.fps:g} frames a second")
        if not info.is_gif:
            bits.append("with sound" if info.has_audio else "no sound")
        self.facts_label.configure(text=" · ".join(bits))
        choices = te.output_choices(info)
        self.fmt_choices = {label: ext for label, ext in choices}
        self.fmt_box.configure(values=[label for label, _ in choices])
        want = self.cfg.get("format", te.SAME)
        chosen = next((label for label, ext in choices if ext == want), choices[0][0])
        self.fmt_var.set(chosen)
        self.name_var.set(Path(path).stem + " (trimmed)")
        self._find_subs(path)
        self.cfg["last_dir"] = str(Path(path).parent)
        self.show_editor(True)
        self.bar.set(duration=info.duration, start=0, end=info.duration, pos=0)
        self.options_changed()
        self._sync_times()
        self.request_preview(0.0, now=True)
        self.after(50, self.fit_window)

    def fit_window(self):
        try:
            self.scroller.fit_request()
        except Exception:                                    # noqa: BLE001 - only a layout nicety
            pass

    # ------------------------------------------------------------ the times
    def _bar_moved(self, which, t):
        if not self.info or self.saving:
            return
        d = self.info.duration
        if which == "start":
            self.start = min(max(0.0, t), max(0.0, self.end - te.MIN_CLIP))
            self.pos = self.start
        elif which == "end":
            self.end = max(min(d, t), min(d, self.start + te.MIN_CLIP))
            self.pos = self.end
        else:
            self.pos = min(max(0.0, t), d)
        self._sync_times()
        self.request_preview(self.pos)

    def nudge(self, delta):
        if self.info and not self.saving:
            self.pos = min(max(0.0, self.pos + delta), self.info.duration)
            self._sync_times()
            self.request_preview(self.pos, now=True)

    def set_from_head(self, which):
        if not self.info or self.saving:
            return
        if which == "start":
            self.start = min(self.pos, max(0.0, self.end - te.MIN_CLIP))
        else:
            self.end = max(self.pos, min(self.info.duration, self.start + te.MIN_CLIP))
        self._sync_times()

    def typed(self, which):
        """A time was typed in a box: take it (kept inside the file and the other handle), or restore the old one."""
        if not self.info or self.saving:
            return
        sec = te.parse_time((self.start_var if which == "start" else self.end_var).get())
        if sec is not None:
            if which == "start":
                self.start = min(max(0.0, sec), max(0.0, self.end - te.MIN_CLIP))
                self.pos = self.start
            else:
                self.end = max(min(self.info.duration, sec), min(self.info.duration, self.start + te.MIN_CLIP))
                self.pos = self.end
            self.request_preview(self.pos, now=True)
        self._sync_times()

    def _sync_times(self):
        if not self.info:
            return
        self.start_var.set(te.format_time(self.start, 2))
        self.end_var.set(te.format_time(self.end, 2))
        self.length_label.configure(text=f"Keeps {te.format_time(self.end - self.start, 2)}")
        self.time_label.configure(text=f"Preview at {te.format_time(self.pos, 2)} of {te.format_time(self.info.duration, 2)}")
        self.bar.set(start=self.start, end=self.end, pos=self.pos)

    # ------------------------------------------------------------ the preview picture
    def request_preview(self, t, now=False):
        self._pv_want = t
        if self._pv_after is not None:
            try:
                self.after_cancel(self._pv_after)
            except tk.TclError:
                pass
        self._pv_after = self.after(0 if now else PREVIEW_DELAY_MS, self._start_preview)

    def _start_preview(self):
        self._pv_after = None
        if self._pv_busy or self._pv_want is None or not self.info or not self.alive:
            return
        t, self._pv_want, info = self._pv_want, None, self.info
        self._pv_busy = True
        width = max(PREVIEW_W, self._view_size()[0])
        self.background(lambda: te.frame_at(info, t, width), lambda img, err: self._preview_done(info, img, err))

    def _preview_done(self, info, img, err):
        self._pv_busy = False
        if info is self.info and img is not None:
            self.preview_image = img
            self._draw_preview()
        if self._pv_want is not None:                        # the handle moved on while this one was being made
            self._pv_after = self.after(0, self._start_preview)

    def _view_size(self):
        """The preview box as it is now (the person can drag its edges)."""
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        return (w, h) if w > 60 and h > 60 else (dpi.px(PREVIEW_W), dpi.px(PREVIEW_H))

    def _pv_resized(self, w, h):
        if getattr(self, "preview_image", None) is not None and self.info is not None:
            self._draw_preview()
        else:
            self._draw_empty()

    def _draw_empty(self):
        pw, ph = self._view_size()
        self.canvas.delete("all")
        self.canvas.create_text(pw // 2, ph // 2, text="Open a video or a GIF to start",
                                fill="#9ca3af", font=("Segoe UI", 11))

    def _draw_preview(self):
        img = getattr(self, "preview_image", None)
        if img is None or self.info is None:
            return
        from PIL import Image, ImageTk
        pw, ph = self._view_size()
        scale = min(pw / img.width, ph / img.height)
        size = (max(1, int(img.width * scale)), max(1, int(img.height * scale)))
        shown = img if img.size == size else img.resize(size, Image.LANCZOS)
        back = Image.new("RGB", (pw, ph), (17, 17, 17))
        back.paste(shown, ((pw - size[0]) // 2, (ph - size[1]) // 2), shown)
        self.photo = ImageTk.PhotoImage(back)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")

    # ------------------------------------------------------------ options
    def current_format(self):
        return self.fmt_choices.get(self.fmt_var.get(), te.SAME) if self.info else te.SAME

    def current_quality(self):
        return dict(te.QUALITY).get(self.q_var.get(), 1)

    def options_changed(self):
        """Some choices only make sense together: fast copying only works for a video saved in its own format."""
        if not self.info:
            return
        fmt = self.current_format()
        fast_ok = te.fast_possible(self.info, fmt)
        burn = self.subs_mode() == "burn"
        if burn:
            fast_ok = False                                  # drawing subtitles means the pictures are made again
        self.fast_rb.configure(state="normal" if fast_ok else "disabled")
        if not fast_ok and self.mode_var.get() == "fast":
            self.mode_var.set("exact")
        reencode = self.mode_var.get() == "exact"
        self.q_box.configure(state="readonly" if reencode else "disabled")
        self.mute_cb.configure(state="normal" if (self.info.has_audio and te.resolve_format(self.info, fmt) != "gif") else "disabled")
        if self.info.is_gif:
            note = "A GIF is always saved again (exactly), keeping its size, speed and see-through parts."
        elif te.resolve_format(self.info, fmt) == "gif":
            note = "Saved as a GIF: small and silent, 12 pictures a second."
        elif burn:
            note = "Drawing the subtitles into the pictures means the video is saved again (exactly)."
        elif not fast_ok:
            note = "Saving in another format means the video is saved again (exactly)."
        elif self.mode_var.get() == "fast":
            note = "Fast copies the video as it is. If the start looks a little early, use Exact."
        else:
            note = ""
        self.mode_note.configure(text=note)
        self._subs_state()
        self.cfg.update({"format": fmt, "mode": self.mode_var.get(), "quality": self.current_quality(),
                         "mute": bool(self.mute_var.get())})
        folder = self.folder_var.get()
        self.cfg["folder"] = "" if folder == SAVE_FOLDER_SAME else folder
        save_config({CONFIG_KEY: self.cfg})

    # ------------------------------------------------------------ subtitles
    def subs_mode(self):
        if not self.subs:
            return ""
        return {SUBS_FILE_LABEL: "file", SUBS_BURN_LABEL: "burn"}.get(self.subs_var.get(), "")

    def _subs_state(self):
        """What the subtitles row shows: enabled once subtitles are loaded; drawing them is not possible into a GIF."""
        gif_out = bool(self.info) and te.resolve_format(self.info, self.current_format()) == "gif"
        if self.subs and gif_out and self.subs_var.get() == SUBS_BURN_LABEL:
            self.subs_var.set(SUBS_FILE_LABEL)
        self.subs_box.configure(state="readonly" if (self.subs and self.info and not self.info.is_gif) else "disabled")
        if self.subs and self.subs_path:
            self.subs_label.configure(text=f"{Path(self.subs_path).name}: {len(self.subs)} subtitles")
        elif self.info and not self.info.is_gif:
            self.subs_label.configure(text="Choose an .srt file (or make one with the Transcriber) to cut the subtitles along with "
                                           "the video. An .srt next to the video with the same name is found by itself.")
        else:
            self.subs_label.configure(text="")

    def load_subs(self, path):
        """Read an .srt file as this video's subtitles. Returns True when it worked."""
        try:
            raw = Path(path).read_bytes()
            text = raw.decode("utf-8-sig", errors="replace")
            self.subs = tre.parse_srt(text)
        except (OSError, tre.TranscribeError) as e:
            messagebox.showwarning("Video trimmer", str(e) if isinstance(e, tre.TranscribeError) else "That file could not be read.",
                                   parent=self)
            return False
        self.subs_path = str(path)
        if self.subs_var.get() == SUBS_NONE:
            self.subs_var.set(SUBS_FILE_LABEL)
        self.options_changed()
        return True

    def choose_subs(self):
        start = self.cfg.get("subs_dir") or (str(Path(self.info.path).parent) if self.info else str(Path.home()))
        path = filedialog.askopenfilename(parent=self, title="Choose the subtitles", initialdir=start,
                                          filetypes=[("Subtitles", "*.srt *.vtt"), ("All files", "*.*")])
        if path:
            self.cfg["subs_dir"] = str(Path(path).parent)
            self.load_subs(path)

    def _find_subs(self, video_path):
        """Pick up the .srt that sits next to the video (same name) without being asked."""
        self.subs, self.subs_path = None, None
        self.subs_var.set(SUBS_NONE)
        cand = Path(video_path).with_suffix(".srt")
        if cand.is_file() and not (self.info and self.info.is_gif):
            try:
                self.subs = tre.parse_srt(cand.read_bytes().decode("utf-8-sig", errors="replace"))
                self.subs_path = str(cand)
                self.subs_var.set(SUBS_FILE_LABEL)
            except (OSError, tre.TranscribeError):
                self.subs = None

    def choose_folder(self):
        start = self.cfg.get("folder") or (str(Path(self.info.path).parent) if self.info else str(Path.home()))
        folder = filedialog.askdirectory(parent=self, title="Where should the trimmed file go?", initialdir=start)
        if folder:
            self.folder_var.set(folder)
            self.options_changed()

    # ------------------------------------------------------------ saving
    def out_path(self):
        fmt = self.current_format()
        ext = te.resolve_format(self.info, fmt)
        folder = self.folder_var.get()
        out_dir = Path(self.info.path).parent if folder == SAVE_FOLDER_SAME else Path(folder)
        stem = "".join(ch for ch in self.name_var.get() if ch not in NAME_BAD).strip(" .")
        stem = stem or (Path(self.info.path).stem + " (trimmed)")
        from toolbox_app.core import unique_path
        return unique_path(out_dir, stem, "." + ext)

    def save(self):
        if not self.info or self.saving:
            return
        if not te.find_ffmpeg():
            messagebox.showwarning("Video trimmer", "Trimming needs ffmpeg. Run build.bat again "
                                                    "(it installs imageio-ffmpeg).", parent=self)
            return
        start, end = te.clamp_range(self.start, self.end, self.info.duration)
        if end - start < te.MIN_CLIP:
            messagebox.showinfo("Video trimmer", "Choose a piece that is a bit longer.", parent=self)
            return
        info, fmt, mode = self.info, self.current_format(), self.mode_var.get()
        quality, mute = self.current_quality(), bool(self.mute_var.get())
        subs, subs_mode = self.subs, self.subs_mode()
        try:
            dst = self.out_path()
        except OSError:
            messagebox.showwarning("Video trimmer", "That folder can't be used.", parent=self)
            return
        self.options_changed()
        self.saving = True
        self.job_stop.clear()
        self.save_btn.configure(state="disabled")
        self.open_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.show_btn.configure(state="disabled")
        self.progress.configure(value=0)
        self.status.configure(text=f"Saving {dst.name}…", fg="#666666")
        stop = _Either(self.job_stop, self.cancel)

        def work():
            return te.trim(info, start, end, dst, fmt, mode, quality, mute, stop=stop,
                           progress=lambda f: self.post("progress", f), subs=subs, subs_mode=subs_mode)

        self.background(work, self._saved)

    def handle_message(self, msg):
        if msg and msg[0] == "progress" and self.saving:
            self.progress.configure(value=msg[1])

    def _saved(self, path, err):
        self.saving = False
        self.save_btn.configure(state="normal")
        self.open_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        if err is None:
            self.last_path = Path(path)
            self.progress.configure(value=1.0)
            size = self.last_path.stat().st_size if self.last_path.exists() else 0
            self.status.configure(text=f"Saved {self.last_path.name} ({self._size_text(size)}) in {self.last_path.parent}",
                                  fg="#666666")
            self.show_btn.configure(state="normal")
        elif isinstance(err, Cancelled):
            self.progress.configure(value=0)
            self.status.configure(text="Cancelled. Nothing was saved.", fg="#666666")
        else:
            self.progress.configure(value=0)
            text = str(err) if isinstance(err, te.TrimError) else "That could not be saved."
            if not isinstance(err, te.TrimError):
                log_error()
            self.status.configure(text=text, fg="#c0392b")
            messagebox.showwarning("Video trimmer", text, parent=self)

    @staticmethod
    def _size_text(n):
        for unit in ("bytes", "KB", "MB", "GB"):
            if n < 1024 or unit == "GB":
                return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
            n /= 1024.0

    def show_in_folder(self):
        if self.last_path is not None:
            open_folder(str(self.last_path.parent))

    # ------------------------------------------------------------ leaving
    def open_file_in_tab(self, path, tab):
        """A file sent to one tab ("Video trimmer#edit": the editor puts it on its timeline)."""
        if tab == "edit":
            try:
                self.nb.select(self.edit_scroll)
            except tk.TclError:
                pass
            return self.editor.open_file(path)
        return self.open_file(path)

    def is_working(self):
        return self.saving or self.editor.is_working() or super().is_working()

    def needs_saving(self):
        return self.editor.needs_saving()

    def save_for_close(self):
        return self.editor.save_for_close() if self.editor.needs_saving() else True

    def go_back(self):
        if self.saving and not self.keep_alive:
            self.job_stop.set()
        if not self.keep_alive:
            self.editor.shutdown()
        super().go_back()

    def destroy(self):
        try:
            self.editor.shutdown()
        except Exception:                                  # noqa: BLE001
            pass
        super().destroy()
