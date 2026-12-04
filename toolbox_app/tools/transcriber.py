"""Transcriber: turn what is said in a sound file, a video or a link (YouTube and the like) into text and subtitles (.srt / .vtt),
with a Whisper speech model that runs on this PC. The engine (about 200 MB) is installed from inside the tool and the model
(75 MB - 1.5 GB) is downloaded the first time it is used. A video can get the subtitles burned into a copy of it, and the
Video trimmer picks up the .srt that is saved next to a video."""
import shutil
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import transcribe_engine as tre
from toolbox_app import transcribe_setup as ts
from toolbox_app.core import BaseTool, load_config, open_folder, save_config, unique_path

CONFIG_KEY = "transcriber"
MUTED, BAD, GOOD = "#666666", "#b42318", "#16a34a"
PAD = {"padx": 10, "pady": (10, 0)}
NAME_BAD = '<>:"/\\|?*'


def _card(parent):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="x", **PAD)
    inner = tk.Frame(card)
    inner.pack(fill="x", padx=14, pady=12)
    return inner


class TranscriberTool(BaseTool):
    TITLE = "Transcriber"
    # tests replace these
    ask_open = staticmethod(lambda **kw: filedialog.askopenfilename(**kw))
    ask_save = staticmethod(lambda **kw: filedialog.asksaveasfilename(**kw))
    run_program = None               # (cmd, on_line=, cancelled=, env=, cwd=, timeout=) -> (rc, tail); None = the real one
    install_func = staticmethod(ts.install_engine)
    prepare_func = staticmethod(ts.prepare_model)
    fetch_func = staticmethod(tre.fetch_audio)
    burn_func = staticmethod(tre.burn)

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(CONFIG_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.source = None                       # Path of the file to transcribe (or None)
        self.link = ""
        self.busy = False
        self.stop_flag = threading.Event()
        self.result_language = ""
        self.duration = 0.0
        self._tmp = None
        self._build()
        self.refresh_engine()
        self.start_polling()

    # ------------------------------------------------------------ building the window
    def _build(self):
        body = self.body
        box = _card(body)
        tk.Label(box, text="Turn speech into text and subtitles", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x")
        tk.Label(box, text="Open a sound file or a video (or paste a YouTube link). The speech is recognised on this PC with a Whisper "
                           "model; nothing is uploaded. You get the text and a subtitles file.", font=("Segoe UI", 9), fg=MUTED,
                 anchor="w", justify="left", wraplength=520).pack(fill="x", pady=(2, 8))
        self.engine_label = tk.Label(box, text="", anchor="w", justify="left", wraplength=520)
        self.engine_label.pack(fill="x")
        row = tk.Frame(box)
        row.pack(fill="x", pady=(6, 0))
        self.install_btn = tk.Button(row, text="Install the speech engine (about 200 MB)", padx=10, pady=3, command=self.install)
        self.install_btn.pack(side="left")
        self.remove_btn = tk.Button(row, text="Remove", padx=10, pady=3, command=self.remove)
        self.remove_btn.pack(side="left", padx=(8, 0))

        src = _card(body)
        row = tk.Frame(src)
        row.pack(fill="x")
        self.open_btn = tk.Button(row, text="Open a sound or video…", padx=12, pady=3, command=self.choose_file)
        self.open_btn.pack(side="left")
        self.file_label = tk.Label(row, text="Nothing opened yet", anchor="w", justify="left", wraplength=330)
        self.file_label.pack(side="left", padx=(10, 0), fill="x", expand=True)
        lrow = tk.Frame(src)
        lrow.pack(fill="x", pady=(8, 0))
        tk.Label(lrow, text="or a link").pack(side="left")
        self.link_var = tk.StringVar()
        self.link_entry = tk.Entry(lrow, textvariable=self.link_var)
        self.link_entry.pack(side="left", fill="x", expand=True, padx=(8, 6))
        self.link_entry.bind("<Return>", lambda e: self.use_link())
        self.link_btn = tk.Button(lrow, text="Use link", padx=8, pady=1, command=self.use_link)
        self.link_btn.pack(side="left")

        opts = _card(body)
        grid = tk.Frame(opts)
        grid.pack(fill="x")
        tk.Label(grid, text="Model").grid(row=0, column=0, sticky="w")
        self.model_var = tk.StringVar()
        labels = [label for _m, label, _s in tre.MODELS]
        self.model_box = ttk.Combobox(grid, textvariable=self.model_var, state="readonly", width=46, values=labels)
        self.model_box.grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.model_var.set(self._model_label(self.cfg.get("model", tre.DEFAULT_MODEL)))
        self.model_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        tk.Label(grid, text="Language").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.lang_var = tk.StringVar()
        self.lang_box = ttk.Combobox(grid, textvariable=self.lang_var, state="readonly", width=24, values=[n for n, _c in tre.LANGUAGES])
        self.lang_box.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=(6, 0))
        code = self.cfg.get("language", "")
        self.lang_var.set(next((n for n, c in tre.LANGUAGES if c == code), tre.LANGUAGES[0][0]))
        self.lang_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        self.translate_var = tk.BooleanVar(value=bool(self.cfg.get("translate", False)))
        tk.Checkbutton(opts, text="Translate the speech into English", variable=self.translate_var, anchor="w",
                       command=self.options_changed).pack(fill="x", pady=(6, 0))
        self.split_var = tk.BooleanVar(value=bool(self.cfg.get("split", True)))
        tk.Checkbutton(opts, text="Cut long subtitles into shorter ones", variable=self.split_var, anchor="w",
                       command=self.options_changed).pack(fill="x")

        act = _card(body)
        arow = tk.Frame(act)
        arow.pack(fill="x")
        self.go_btn = tk.Button(arow, text="Transcribe", padx=14, pady=4, command=self.start)
        self.go_btn.pack(side="left")
        self.stop_btn = tk.Button(arow, text="Cancel", padx=10, pady=4, command=self.stop_flag.set, state="disabled")
        self.stop_btn.pack(side="left", padx=(8, 0))
        self.progress = ttk.Progressbar(act, maximum=1.0)
        self.progress.pack(fill="x", pady=(8, 0))
        self.status = tk.Label(act, text="", font=("Segoe UI", 9), fg=MUTED, anchor="w", justify="left", wraplength=520)
        self.status.pack(fill="x", pady=(4, 0))

        res = self.result_card = _card(body)
        tk.Label(res, text="Subtitles (you can correct the text before saving; keep the numbers and times as they are)",
                 font=("Segoe UI", 9), fg=MUTED, anchor="w", justify="left", wraplength=520).pack(fill="x")
        wrap = tk.Frame(res)
        wrap.pack(fill="both", expand=True, pady=(4, 0))
        self.text = tk.Text(wrap, height=12, wrap="word", undo=True)
        sb = ttk.Scrollbar(wrap, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        self.text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        brow = tk.Frame(res)
        brow.pack(fill="x", pady=(8, 0))
        self.save_btns = []
        for label, cmd in (("Save .srt", lambda: self.save_as("srt")), ("Save .vtt", lambda: self.save_as("vtt")),
                           ("Save text", lambda: self.save_as("txt")), ("Copy text", self.copy_text)):
            b = tk.Button(brow, text=label, padx=10, pady=2, command=cmd)
            b.pack(side="left", padx=(0, 6))
            self.save_btns.append(b)
        self.burn_btn = tk.Button(brow, text="Burn into the video…", padx=10, pady=2, command=self.burn_into_video)
        self.burn_btn.pack(side="right")
        self.result_note = tk.Label(res, text="", font=("Segoe UI", 9), fg=MUTED, anchor="w", justify="left", wraplength=520)
        self.result_note.pack(fill="x", pady=(6, 0))
        self._buttons()

    @staticmethod
    def _model_label(model):
        for m, label, _s in tre.MODELS:
            if m == model:
                return label
        return tre.MODELS[[m for m, _l, _s in tre.MODELS].index(tre.DEFAULT_MODEL)][1]

    def model_id(self):
        for m, label, _s in tre.MODELS:
            if label == self.model_var.get():
                return m
        return tre.DEFAULT_MODEL

    def language_code(self):
        return dict(tre.LANGUAGES).get(self.lang_var.get(), "")

    def options_changed(self):
        self.cfg.update({"model": self.model_id(), "language": self.language_code(), "translate": bool(self.translate_var.get()),
                         "split": bool(self.split_var.get())})
        save_config({CONFIG_KEY: self.cfg})
        self.refresh_engine()

    # ------------------------------------------------------------ the engine
    def installed(self):
        return ts.is_installed()

    def refresh_engine(self):
        if self.installed():
            have = ts.present_models()
            model = self.model_id()
            if model in have:
                text = f"Speech engine installed. The “{model}” model is on this PC."
            else:
                size = next(s for m, _l, s in tre.MODELS if m == model)
                text = f"Speech engine installed. The “{model}” model ({size}) is downloaded the first time you transcribe."
            self.engine_label.configure(text=text, fg=GOOD)
        else:
            self.engine_label.configure(text="The speech engine is not installed yet. It is downloaded once (Python and the speech "
                                             "library, about 200 MB) and only used by this tool.", fg=MUTED)
        self._buttons()

    def _buttons(self):
        inst = self.installed()
        idle = not self.busy
        self.install_btn.configure(state="normal" if (idle and not inst) else "disabled")
        self.remove_btn.configure(state="normal" if (idle and inst) else "disabled")
        self.go_btn.configure(state="normal" if (idle and inst and (self.source or self.link)) else "disabled")
        self.stop_btn.configure(state="normal" if self.busy else "disabled")
        self.open_btn.configure(state="normal" if idle else "disabled")
        self.link_btn.configure(state="normal" if idle else "disabled")
        has_text = bool(self.text.get("1.0", "end").strip())
        for b in self.save_btns:
            b.configure(state="normal" if (idle and has_text) else "disabled")
        can_burn = idle and has_text and self.source is not None and self.source.suffix.lower() in tre.VIDEO_EXTS
        self.burn_btn.configure(state="normal" if can_burn else "disabled")

    def _start_work(self, text):
        self.busy = True
        self.stop_flag.clear()
        self.progress.configure(value=0)
        self.status.configure(text=text, fg=MUTED)
        self._buttons()

    def _end_work(self):
        self.busy = False
        self._buttons()

    def _say(self, text, color=MUTED):
        self.status.configure(text=text, fg=color)

    def install(self):
        if self.busy:
            return
        self._start_work("Starting...")

        def work():
            self.install_func(lambda frac, text: self.post("prog", frac, text), cancelled=self.stop_flag.is_set)
            return True

        def done(res, err):
            self._end_work()
            self.refresh_engine()
            if err is not None:
                self._say(str(err) if isinstance(err, ts.SetupError) else f"Something went wrong: {err}", BAD)
            else:
                self._say("The speech engine is installed. Open a file and press Transcribe.", GOOD)
        self.background(work, done)

    def remove(self):
        if self.busy:
            return
        if not messagebox.askyesno("Transcriber", "Remove the speech engine and the downloaded speech models?\n\nYou can install "
                                   "them again later.", parent=self):
            return
        ts.remove_engine()
        self.refresh_engine()
        self._say("The speech engine was removed.", MUTED)

    def handle_message(self, msg):
        if not msg:
            return
        if msg[0] == "prog":
            frac, text = msg[1], msg[2]
            if frac is not None:
                self.progress.configure(value=frac)
            if text:
                self._say(text)
        elif msg[0] == "status":
            self._say(msg[1])

    # ------------------------------------------------------------ choosing what to transcribe
    def choose_file(self):
        path = self.ask_open(parent=self, title="Open a sound or video",
                             filetypes=[("Sound and video", " ".join("*" + e for e in tre.MEDIA_EXTS)), ("All files", "*.*")])
        if path:
            self.open_file(path)

    def open_file(self, path):
        p = Path(path)
        if not p.is_file() or p.suffix.lower() not in tre.MEDIA_EXTS:
            if p.suffix.lower() not in tre.MEDIA_EXTS and p.is_file():
                messagebox.showinfo("Transcriber", "Open a sound file or a video.", parent=self)
            return False
        self.source, self.link = p, ""
        self.link_var.set("")
        self.file_label.configure(text=p.name)
        self._buttons()
        return True

    def open_files(self, paths):
        return bool(paths) and self.open_file(list(paths)[0])

    def use_link(self):
        url = self.link_var.get().strip()
        if not tre.is_link(url):
            messagebox.showinfo("Transcriber", "Paste a link that starts with https://", parent=self)
            return
        self.source, self.link = None, url
        self.file_label.configure(text="A link: " + url[:60])
        self._buttons()

    # ------------------------------------------------------------ transcribing
    def start(self):
        if self.busy or not (self.source or self.link) or not self.installed():
            return
        model, lang, translate, split = self.model_id(), self.language_code(), bool(self.translate_var.get()), bool(self.split_var.get())
        source, link = self.source, self.link
        self.options_changed()
        self.text.delete("1.0", "end")
        self.result_note.configure(text="")
        self._start_work("Starting...")
        self._tmp = Path(tempfile.mkdtemp(prefix="toolbox_tr_dl_"))

        def work():
            media, title = source, (source.stem if source else "")
            if link:
                self.post("prog", 0.0, "Getting the sound of the link...")
                media, title = self.fetch_func(link, self._tmp, progress=lambda f: self.post("prog", f * 0.2, None),
                                               cancelled=self.stop_flag.is_set)
            base = 0.2 if link else 0.0
            if not ts.model_present(model):
                self.post("prog", base, "Downloading the speech model (once)...")
                self.prepare_func(model, lambda t: self.post("prog", None, t), cancelled=self.stop_flag.is_set,
                                  **({"run": self.run_program} if self.run_program else {}))
            language, duration, segs = tre.transcribe(
                media, ts.base_dir(), model=model, language=lang, translate=translate,
                progress=lambda f: self.post("prog", base + f * (1 - base), None), cancelled=self.stop_flag.is_set,
                on_status=lambda t: self.post("prog", None, t), **({"run": self.run_program} if self.run_program else {}))
            if split:
                segs = tre.split_long(segs)
            return language, duration, segs, str(title or "")

        self.background(work, self._finished)

    def _finished(self, res, err):
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)
            self._tmp = None
        self._end_work()
        self.refresh_engine()
        if err is not None:
            if self.stop_flag.is_set():
                self._say("Cancelled.", MUTED)
            else:
                self._say(str(err) if isinstance(err, (tre.TranscribeError, ts.SetupError)) else f"Something went wrong: {err}", BAD)
            return
        language, duration, segs, title = res
        self.result_language, self.duration = language, duration
        self.title_text = title
        self.text.delete("1.0", "end")
        self.text.insert("1.0", tre.to_srt(segs))
        self.progress.configure(value=1.0)
        if not segs:
            self._say("No speech was found in that file.", MUTED)
        else:
            lang = f" Language: {language}." if language else ""
            self._say(f"Done: {len(segs)} subtitles.{lang}", GOOD)
        self._buttons()

    # ------------------------------------------------------------ the result
    def current_segments(self):
        return tre.parse_srt(self.text.get("1.0", "end"))

    def _default_stem(self):
        if self.source:
            return self.source.stem
        stem = "".join(ch for ch in getattr(self, "title_text", "") if ch not in NAME_BAD).strip(" .")
        return stem or "transcript"

    def _default_dir(self):
        return str(self.source.parent) if self.source else str(Path.home())

    def save_as(self, kind):
        try:
            segs = self.current_segments()
        except tre.TranscribeError as e:
            messagebox.showwarning("Transcriber", str(e), parent=self)
            return None
        text = {"srt": tre.to_srt, "vtt": tre.to_vtt, "txt": tre.to_text}[kind](segs)
        path = self.ask_save(parent=self, title="Save as", initialdir=self._default_dir(), initialfile=f"{self._default_stem()}.{kind}",
                             defaultextension="." + kind, filetypes=[(kind.upper(), "*." + kind)])
        if not path:
            return None
        try:
            Path(path).write_text(text, encoding="utf-8-sig" if kind == "srt" else "utf-8")
        except OSError as e:
            messagebox.showwarning("Transcriber", f"That could not be saved: {e}", parent=self)
            return None
        self.result_note.configure(text=f"Saved {Path(path).name}." + (
            "  The Video trimmer uses it when it sits next to the video with the same name." if kind == "srt" else ""))
        self.last_saved = Path(path)
        return Path(path)

    def copy_text(self):
        try:
            text = tre.to_text(self.current_segments())
        except tre.TranscribeError:
            text = self.text.get("1.0", "end").strip()
        self.clipboard_clear()
        self.clipboard_append(text)
        self.result_note.configure(text="Text copied.")

    def burn_into_video(self):
        if self.busy or self.source is None:
            return
        try:
            segs = self.current_segments()
        except tre.TranscribeError as e:
            messagebox.showwarning("Transcriber", str(e), parent=self)
            return
        if not tre.burn_supported():
            messagebox.showinfo("Transcriber", "This copy of ffmpeg can't draw subtitles into a video. Save the .srt file and "
                                               "use it in a video player instead.", parent=self)
            return
        dst = unique_path(self.source.parent, self.source.stem + " (subtitled)", ".mp4")
        srt = tre.to_srt(segs)
        seconds = self.duration or tre.duration_of(segs)
        source = self.source
        self._start_work(f"Drawing the subtitles into {dst.name}...")

        def work():
            has_audio = True
            return self.burn_func(source, srt, dst, seconds, progress=lambda f: self.post("prog", f, None),
                                  cancelled=self.stop_flag.is_set, has_audio=has_audio)

        def done(res, err):
            self._end_work()
            if err is not None:
                self._say("Cancelled." if self.stop_flag.is_set() else (str(err) if isinstance(err, tre.TranscribeError) else f"Something went wrong: {err}"),
                          MUTED if self.stop_flag.is_set() else BAD)
            else:
                self.last_saved = Path(res)
                self._say(f"Saved {Path(res).name} next to the original.", GOOD)
        self.background(work, done)

    # ------------------------------------------------------------ leaving
    def is_working(self):
        return self.busy or super().is_working()

    def stop_work(self):
        self.stop_flag.set()

    def go_back(self):
        if self.busy and not self.keep_alive:
            self.stop_flag.set()
        super().go_back()
