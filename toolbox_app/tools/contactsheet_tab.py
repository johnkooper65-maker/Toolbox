"""The 'Video contact sheet' tab of the Slideshow creator: open a video and make one picture of screenshots from different
moments, with the details of the file on top and a time label on every screenshot. You choose how many pictures, how they
are spaced, how big they are and how the labels look. The work goes through the job queue (so it can wait for a set time)."""
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from toolbox_app import contactsheet_engine as ce
from toolbox_app import core
from toolbox_app import jobs, jobs_schedule
from toolbox_app.core import load_config, log_error, open_folder, save_config

SETTINGS_KEY = "contactsheet"
VIDEO_TYPES = [("Videos", "*.mp4 *.mkv *.avi *.mov *.webm *.wmv *.flv *.m4v *.mpg *.mpeg *.ts *.3gp *.gif"), ("All files", "*.*")]
PREVIEW_MAX = (900, 520)


def sheet_name(path, fmt):
    return os.path.splitext(os.path.basename(path or "video"))[0] + "_contact_sheet" + (".jpg" if fmt == "JPEG" else ".png")


def _card(parent, pady=(10, 0)):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="x", padx=10, pady=pady)
    inner = tk.Frame(card)
    inner.pack(fill="x", padx=14, pady=10)
    return inner


class ContactSheetTab(jobs.JobHost, tk.Frame):
    """Own frame with its own message queue so it can live inside another tool's notebook."""
    JOB_TOOL = "Slideshow creator"
    ask_open = staticmethod(lambda **kw: filedialog.askopenfilename(**kw))
    ask_save = staticmethod(lambda **kw: filedialog.asksaveasfilename(**kw))
    ffmpeg = staticmethod(lambda: core.find_ffmpeg())

    def __init__(self, parent):
        super().__init__(parent)
        self.q = queue.Queue()
        self.alive = True
        self._after_id = None
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        d = ce.DEFAULTS
        self.path = None
        self.info = None
        self.sheet = None
        self.busy = False
        self.cancel = threading.Event()
        self.job = None
        self._photo = None
        self.vars = {
            "count": tk.StringVar(value=str(self.cfg.get("count", d["count"]))),
            "spacing": tk.StringVar(value=self.cfg.get("spacing") if self.cfg.get("spacing") in ce.SPACING_MODES else d["spacing"]),
            "interval": tk.StringVar(value=str(self.cfg.get("interval", d["interval"]))),
            "skip_start": tk.StringVar(value=str(self.cfg.get("skip_start", d["skip_start"]))),
            "skip_end": tk.StringVar(value=str(self.cfg.get("skip_end", d["skip_end"]))),
            "columns": tk.StringVar(value=str(self.cfg.get("columns", d["columns"]))),
            "gap": tk.StringVar(value=str(self.cfg.get("gap", d["gap"]))),
            "margin": tk.StringVar(value=str(self.cfg.get("margin", d["margin"]))),
            "size_mode": tk.StringVar(value=self.cfg.get("size_mode") if self.cfg.get("size_mode") in ("each", "sheet") else "each"),
            "thumb_width": tk.StringVar(value=str(self.cfg.get("thumb_width", d["thumb_width"]))),
            "sheet_width": tk.StringVar(value=str(self.cfg.get("sheet_width_px", 1920))),
            "labels": tk.StringVar(value=self.cfg.get("labels") if self.cfg.get("labels") in ce.LABEL_POSITIONS else d["labels"]),
            "font_size": tk.StringVar(value=str(self.cfg.get("font_size", d["font_size"]))),
            "header": tk.BooleanVar(value=bool(self.cfg.get("header", d["header"]))),
            "background": tk.StringVar(value=self.cfg.get("background") if self.cfg.get("background") in ce.BACKGROUNDS else d["background"]),
            "format": tk.StringVar(value=self.cfg.get("format") if self.cfg.get("format") in ce.FORMATS else "PNG"),
        }
        body = self
        top = _card(body)
        row = tk.Frame(top)
        row.pack(fill="x")
        self.open_btn = tk.Button(row, text="Open a video...", command=self.choose)
        self.open_btn.pack(side="left")
        self.file_label = tk.Label(row, text="No video yet.", anchor="w")
        self.file_label.pack(side="left", padx=10, fill="x", expand=True)
        self.info_label = tk.Label(top, text="", fg="#888888", anchor="w")
        self.info_label.pack(fill="x", pady=(4, 0))

        opt = _card(body)
        g = tk.Frame(opt)
        g.pack(fill="x")
        r = 0
        tk.Label(g, text="Number of pictures").grid(row=r, column=0, sticky="w", pady=3)
        tk.Spinbox(g, from_=1, to=ce.MAX_IMAGES, textvariable=self.vars["count"], width=6).grid(row=r, column=1, sticky="w", padx=8)
        tk.Label(g, text="Spacing").grid(row=r, column=2, sticky="w", padx=(18, 0))
        self.spacing_box = ttk.Combobox(g, textvariable=self.vars["spacing"], values=ce.SPACING_MODES, state="readonly", width=24)
        self.spacing_box.grid(row=r, column=3, sticky="w", padx=8)
        self.spacing_box.bind("<<ComboboxSelected>>", lambda e: self.spacing_changed())
        r += 1
        tk.Label(g, text="Every (seconds)").grid(row=r, column=0, sticky="w", pady=3)
        self.interval_entry = tk.Entry(g, textvariable=self.vars["interval"], width=8)
        self.interval_entry.grid(row=r, column=1, sticky="w", padx=8)
        tk.Label(g, text="Skip the first / last (seconds)").grid(row=r, column=2, sticky="w", padx=(18, 0))
        sk = tk.Frame(g)
        sk.grid(row=r, column=3, sticky="w", padx=8)
        tk.Entry(sk, textvariable=self.vars["skip_start"], width=6).pack(side="left")
        tk.Label(sk, text="/").pack(side="left", padx=4)
        tk.Entry(sk, textvariable=self.vars["skip_end"], width=6).pack(side="left")
        r += 1
        tk.Label(g, text="Columns (0 = automatic)").grid(row=r, column=0, sticky="w", pady=3)
        tk.Spinbox(g, from_=0, to=30, textvariable=self.vars["columns"], width=6).grid(row=r, column=1, sticky="w", padx=8)
        tk.Label(g, text="Gap between pictures (px)").grid(row=r, column=2, sticky="w", padx=(18, 0))
        tk.Spinbox(g, from_=0, to=100, textvariable=self.vars["gap"], width=6).grid(row=r, column=3, sticky="w", padx=8)
        r += 1
        tk.Label(g, text="Size").grid(row=r, column=0, sticky="w", pady=3)
        sz = tk.Frame(g)
        sz.grid(row=r, column=1, columnspan=3, sticky="w", padx=8)
        tk.Radiobutton(sz, text="each picture", variable=self.vars["size_mode"], value="each").pack(side="left")
        tk.Entry(sz, textvariable=self.vars["thumb_width"], width=6).pack(side="left", padx=4)
        tk.Label(sz, text="px wide").pack(side="left")
        tk.Radiobutton(sz, text="the whole sheet", variable=self.vars["size_mode"], value="sheet").pack(side="left", padx=(16, 0))
        tk.Entry(sz, textvariable=self.vars["sheet_width"], width=6).pack(side="left", padx=4)
        tk.Label(sz, text="px wide").pack(side="left")
        tk.Label(sz, text="   Margin").pack(side="left", padx=(16, 4))
        tk.Spinbox(sz, from_=0, to=200, textvariable=self.vars["margin"], width=5).pack(side="left")
        r += 1
        tk.Label(g, text="Time labels").grid(row=r, column=0, sticky="w", pady=3)
        ttk.Combobox(g, textvariable=self.vars["labels"], values=ce.LABEL_POSITIONS, state="readonly", width=28).grid(
            row=r, column=1, columnspan=2, sticky="w", padx=8)
        tk.Label(g, text="Text size").grid(row=r, column=2, sticky="e", padx=(18, 0))
        tk.Spinbox(g, from_=8, to=72, textvariable=self.vars["font_size"], width=5).grid(row=r, column=3, sticky="w", padx=8)
        r += 1
        tk.Checkbutton(g, text="Show the file's details at the top", variable=self.vars["header"]).grid(row=r, column=0, columnspan=2, sticky="w")
        tk.Label(g, text="Background").grid(row=r, column=2, sticky="e", padx=(18, 0))
        ttk.Combobox(g, textvariable=self.vars["background"], values=list(ce.BACKGROUNDS), state="readonly", width=12).grid(
            row=r, column=3, sticky="w", padx=8)
        self.spacing_changed()

        act = _card(body)
        row = tk.Frame(act)
        row.pack(fill="x")
        self.make_btn = tk.Button(row, text="Make the sheet", width=16, command=self.make, state="disabled")
        self.make_btn.pack(side="left")
        self.cancel_btn = tk.Button(row, text="Cancel", command=self.cancel_it, state="disabled")
        self.cancel_btn.pack(side="left", padx=6)
        self.sched = jobs_schedule.ScheduleBox(row)
        self.sched.pack(side="left", padx=(14, 0))
        self.save_btn = tk.Button(row, text="Save...", command=self.save, state="disabled")
        self.save_btn.pack(side="left", padx=(18, 0))
        ttk.Combobox(row, textvariable=self.vars["format"], values=ce.FORMATS, state="readonly", width=7).pack(side="left", padx=6)
        self.folder_btn = tk.Button(row, text="Open the folder", command=self.show_folder, state="disabled")
        self.folder_btn.pack(side="left", padx=6)
        self.bar = ttk.Progressbar(act, maximum=1, value=0)
        self.bar.pack(fill="x", pady=(8, 2))
        self.status = tk.Label(act, text="", anchor="w", justify="left", wraplength=700)
        self.status.pack(fill="x")

        pv = _card(body)
        self.preview = tk.Label(pv, text="The sheet appears here.", fg="#888888", compound="center")
        self.preview.pack(fill="both", expand=True, pady=6)
        self.saved_path = None
        self._after_id = self.after(100, self._poll)

    # ---------------------------------------------------------------- off the window's thread
    def post(self, *msg):
        jobs.observe(msg)
        self.q.put(msg)

    def _poll(self):
        if not self.alive:
            return
        while True:
            try:
                msg = self.q.get_nowait()
            except queue.Empty:
                break
            try:
                self.handle_message(msg)
            except Exception:                                    # noqa: BLE001 - one bad message must not stop the tab
                log_error()
        job = self.job
        if self.busy and job is not None and job.status in jobs.FINISHED:          # it never started (cancelled in the queue) or died
            self.built(None, "cancelled" if job.status == "cancelled" else (job.error or "That didn't work."))
        self._after_id = self.after(100, self._poll)

    # ---------------------------------------------------------------- options
    def spacing_changed(self):
        self.interval_entry.config(state="normal" if self.vars["spacing"].get() == ce.SPACING_MODES[1] else "disabled")

    def options(self):
        """The options as numbers (raises ce.SheetError with a message when one is wrong)."""
        v = self.vars
        o = {
            "count": ce.number(v["count"].get(), "The number of pictures", 1, ce.MAX_IMAGES, default=20),
            "spacing": v["spacing"].get(),
            "interval": ce.number(v["interval"].get(), "The interval", 0.1, 36000, default=60.0, as_float=True),
            "skip_start": ce.number(v["skip_start"].get(), "The first-seconds skip", 0, 86400, default=0.0, as_float=True),
            "skip_end": ce.number(v["skip_end"].get(), "The last-seconds skip", 0, 86400, default=0.0, as_float=True),
            "columns": ce.number(v["columns"].get(), "The columns", 0, 30, default=0),
            "gap": ce.number(v["gap"].get(), "The gap", 0, 100, default=6),
            "margin": ce.number(v["margin"].get(), "The margin", 0, 200, default=12),
            "labels": v["labels"].get(),
            "font_size": ce.number(v["font_size"].get(), "The text size", 8, 72, default=16),
            "header": bool(v["header"].get()),
            "background": v["background"].get(),
        }
        if v["size_mode"].get() == "sheet":
            o["sheet_width"] = ce.number(v["sheet_width"].get(), "The sheet width", 300, 12000, default=1920)
            o["thumb_width"] = 320
        else:
            o["sheet_width"] = 0
            o["thumb_width"] = ce.number(v["thumb_width"].get(), "The picture width", ce.MIN_THUMB, ce.MAX_THUMB, default=320)
        return o

    # ---------------------------------------------------------------- file
    def choose(self):
        path = type(self).ask_open(parent=self.winfo_toplevel(), title="Open a video", filetypes=VIDEO_TYPES)
        return self.load(path) if path else False

    def load(self, path):
        """Read the video's details (off the window's thread)."""
        ff = type(self).ffmpeg()

        def work():
            try:
                self.post("loaded", path, ce.probe(ff, path), None)
            except Exception as e:                               # noqa: BLE001 - shown as a sentence
                self.post("loaded", path, None, e)

        threading.Thread(target=work, daemon=True).start()
        return True

    def loaded(self, path, info, error):
        if error is not None:
            self.say(str(error) if isinstance(error, ce.SheetError) else "That file couldn't be read.", True)
            return
        self.path, self.info = path, info
        self.file_label.config(text=os.path.basename(path))
        self.info_label.config(text="%s long, %dx%d, %g fps" % (ce.fmt_time(info["duration"], True), info["width"], info["height"],
                                                                  round(info["fps"], 2)))
        self.make_btn.config(state="normal")
        self.sheet = None
        self.save_btn.config(state="disabled")
        self.preview.config(image="", text="Press \"Make the sheet\".")
        self.say("")

    def say(self, text, bad=False):
        self.status.config(text=text, fg="#d9534f" if bad else "#888888")

    # ---------------------------------------------------------------- making
    def make(self):
        if self.busy or not self.path:
            return False
        try:
            opts = self.options()
        except ce.SheetError as e:
            self.say(str(e), True)
            return False
        ok, when = self.sched.read(self.status)
        if not ok:
            return False
        self.save_settings()
        self.busy = True
        self.cancel.clear()
        self.make_btn.config(state="disabled")
        self.cancel_btn.config(state="normal")
        self.open_btn.config(state="disabled")
        self.bar.config(value=0, maximum=max(1, opts["count"]))
        self.say(jobs_schedule.describe(when) if when is not None else "Taking the pictures...")
        self.job = self.start_job("Contact sheet of %s" % os.path.basename(self.path), self._work, self.path, opts, type(self).ffmpeg(),
                                  self.vars["format"].get(),
                                  start_at=when, result_path=os.path.dirname(self.path))
        return True

    def _work(self, path, opts, ff, fmt):
        """Runs in a worker thread (started by the job queue)."""
        try:
            sheet, info, times = ce.build(ff, path, opts, progress=lambda i, n: self.post("progress", i, n), cancelled=self.cancel.is_set)
            if not self.alive:                                   # the tab was closed while it worked: keep the result next to the video
                ce.save_sheet(sheet, os.path.join(os.path.dirname(path), sheet_name(path, fmt)), fmt)
            self.post("built", sheet, times)
        except ce.Cancelled:
            self.post("built", None, "cancelled")
        except ce.SheetError as e:
            self.post("built", None, str(e))
        except Exception:                                        # noqa: BLE001
            log_error()
            self.post("built", None, "That didn't work.")

    def built(self, sheet, times):
        self.busy = False
        self.job = None
        self.make_btn.config(state="normal")
        self.cancel_btn.config(state="disabled")
        self.open_btn.config(state="normal")
        self.bar.config(value=0)
        if sheet is None:
            self.say("Cancelled." if times == "cancelled" else times, times != "cancelled")
            return
        self.sheet = sheet
        self.save_btn.config(state="normal")
        self.say("Done: %d pictures, %d x %d." % (len(times), sheet.width, sheet.height))
        self.show_preview()

    def handle_message(self, msg):
        if msg and msg[0] == "progress":
            self.bar.config(maximum=max(1, msg[2]), value=msg[1])
            self.status.config(text="Taking the pictures... %d of %d" % (msg[1], msg[2]), fg="#888888")
        elif msg and msg[0] == "loaded":
            self.loaded(*msg[1:])
        elif msg and msg[0] == "built":
            self.built(*msg[1:])

    def cancel_it(self):
        self.cancel.set()
        if self.job is not None:
            jobs.QUEUE.cancel_job(self.job)

    def show_preview(self):
        from PIL import ImageTk
        if self.sheet is None:
            return
        img = self.sheet.copy()
        img.thumbnail(PREVIEW_MAX)
        self._photo = ImageTk.PhotoImage(img)
        self.preview.config(image=self._photo, text="")

    # ---------------------------------------------------------------- saving
    def default_name(self):
        return sheet_name(self.path, self.vars["format"].get())

    def save(self, path=None):
        if self.sheet is None:
            return False
        fmt = self.vars["format"].get()
        ext = ".jpg" if fmt == "JPEG" else ".png"
        path = path or type(self).ask_save(parent=self, title="Save the contact sheet", defaultextension=ext,
                                           initialdir=os.path.dirname(self.path or ""), initialfile=self.default_name(),
                                           filetypes=[("JPEG" if fmt == "JPEG" else "PNG", "*" + ext)])
        if not path:
            return False
        try:
            ce.save_sheet(self.sheet, path, fmt)
        except ce.SheetError as e:
            self.say(str(e), True)
            return False
        self.saved_path = path
        self.folder_btn.config(state="normal")
        self.say("Saved: %s" % path)
        return True

    def show_folder(self):
        if self.saved_path:
            open_folder(os.path.dirname(self.saved_path))
            return True
        return False

    def save_settings(self):
        try:
            o = self.options()
        except ce.SheetError:
            return
        keep = dict(o)
        keep["sheet_width_px"] = self.vars["sheet_width"].get()
        keep["size_mode"] = self.vars["size_mode"].get()
        keep["thumb_width"] = self.vars["thumb_width"].get()
        keep["format"] = self.vars["format"].get()
        save_config({SETTINGS_KEY: keep})

    def destroy(self):
        self.stop_work()                                          # (a queued job that is meant to carry on is left alone)
        self.alive = False
        try:
            self.save_settings()
        except Exception:                                        # noqa: BLE001
            pass
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
        super().destroy()
