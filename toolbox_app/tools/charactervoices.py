"""The 'Character voices' card on the Voice changer tab: pick a service, pick a character, record a sentence (or type a line)
and hear it in that character's voice, played into the output of the Soundboard (so Discord / the game hears it too).

Nothing online is shown until the person has added the key of that service (or, for RVC, the folder with their own models):
until then the page only has the built-in voices above it."""
import collections
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

import numpy as np

from toolbox_app import apikeys
from toolbox_app import character_engine as ce
from toolbox_app import character_live as cl
from toolbox_app import rvc_setup as rs
from toolbox_app.core import load_config, save_config

MUTED = "#666666"
BAD = "#b42318"
GOOD = "#16a34a"
SOUND_ID = "character-voice"
LIVE_ID = "character-voice-live"


class CharacterPanel(tk.Frame):
    """`tool` is the Soundboard: it owns the mixer and runs the background work."""
    ask_folder = staticmethod(lambda **kw: filedialog.askdirectory(**kw))
    ask_file = staticmethod(lambda **kw: filedialog.askopenfilename(**kw))
    provider_factory = None            # tests put a function (id) -> provider here
    session_factory = None             # tests put a function (provider, voice_id, on_frames, on_problem) -> a LiveSession here
    ask_save = staticmethod(lambda **kw: filedialog.asksaveasfilename(**kw))

    def __init__(self, parent, tool, page=None):
        super().__init__(parent)
        self._card = True
        self.tool = tool
        self.page = page                         # the Voice changer tab (it owns the grid of voices); None when used alone
        self._want = None                        # a voice id to pick again when the list is next loaded
        cfg = load_config()
        self.pid = cfg.get("character_provider") if cfg.get("character_provider") in [c.id for c in ce.PROVIDERS] else ce.PROVIDERS[0].id
        self.voices, self.voice_id = [], None
        self.busy = self.recording = False
        self.last_frames = None
        self.live = None                         # the running LiveSession (Live mode, experimental)
        self.live_starting = False
        self._inbox = collections.deque()        # converted phrases / problems from the worker, taken by the window's own loop
        self._live_job = None
        self._play_until = 0.0
        self.last_delay = 0.0
        self._problem_until = 0.0
        self._key_row = None
        self._auto_stop = None
        self.working = False                     # the engine install or a voice download is running
        self._prog = (0.0, "")
        self._cancel = threading.Event()
        self.online_voices = []
        self.mode_var = tk.StringVar(value="change")
        self._build()
        self._provider_changed(save=False)

    # ------------------------------------------------------------------ building
    def _build(self):
        inner = tk.Frame(self)
        inner.pack(fill="x", padx=14, pady=10)
        tk.Label(inner, text="Character voices", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")
        tk.Label(inner, anchor="w", justify="left", wraplength=640, fg=MUTED, font=("Segoe UI", 9),
                 text="Sound like a character from a game or a show. These use an online AI voice service (or RVC on this PC), so "
                      "they are not live by default: you record a sentence, it is converted, and the result is played into your output. "
                      "RVC also has an experimental Live mode (a short delay, see below). "
                      "The voices above work offline; online voices only show up here after you add your key. Voices are made by "
                      "other people: respect the rules of the service and of the people who own the characters.").pack(fill="x", pady=(2, 8))
        row = tk.Frame(inner)
        row.pack(fill="x")
        tk.Label(row, text="Service:").pack(side="left")
        self.service_var = tk.StringVar(value=ce.provider_class(self.pid).label)
        self.service_box = ttk.Combobox(row, textvariable=self.service_var, state="readonly", width=24,
                                        values=[c.label for c in ce.PROVIDERS])
        self.service_box.pack(side="left", padx=(8, 0))
        self.service_box.bind("<<ComboboxSelected>>", lambda e: self._service_picked())
        self.blurb = tk.Label(inner, anchor="w", justify="left", wraplength=640, fg=MUTED, font=("Segoe UI", 9))
        self.blurb.pack(fill="x", pady=(6, 0))
        self.setup = tk.Frame(inner)
        self.setup.pack(fill="x", pady=(8, 0))
        self.gate = tk.Label(inner, anchor="w", justify="left", wraplength=640, fg=MUTED)
        self.body = tk.Frame(inner)

        srow = tk.Frame(self.body)
        srow.pack(fill="x")
        self.query_var = tk.StringVar()
        self.query = tk.Entry(srow, textvariable=self.query_var, font=("Segoe UI", 10))
        self.query.pack(side="left", fill="x", expand=True, ipady=2)
        self.query.bind("<Return>", lambda e: self.search())
        self.search_btn = tk.Button(srow, text="Show voices", command=self.search)
        self.search_btn.pack(side="left", padx=(8, 0))
        lrow = tk.Frame(self.body)
        lrow.pack(fill="x", pady=(6, 0))
        self.listbox = tk.Listbox(lrow, height=7, exportselection=False, activestyle="none")
        sb = ttk.Scrollbar(lrow, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="x", expand=True)
        sb.pack(side="left", fill="y")
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._picked())
        # RVC only: find voices online and download them
        self.online = tk.Frame(self.body)
        tk.Label(self.online, text="Get voices online", font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", pady=(10, 0))
        tk.Label(self.online, anchor="w", justify="left", wraplength=640, fg=MUTED, font=("Segoe UI", 9),
                 text="Free community voices from Hugging Face (search a character, a game or a name). They are made by other people. "
                      "Every voice file is checked before it is kept and a file that holds anything but a voice is deleted.").pack(fill="x")
        orow = tk.Frame(self.online)
        orow.pack(fill="x", pady=(4, 0))
        self.online_var = tk.StringVar()
        self.online_entry = tk.Entry(orow, textvariable=self.online_var, font=("Segoe UI", 10))
        self.online_entry.pack(side="left", fill="x", expand=True, ipady=2)
        self.online_entry.bind("<Return>", lambda e: self.search_online())
        self.online_search_btn = tk.Button(orow, text="Search online", command=self.search_online)
        self.online_search_btn.pack(side="left", padx=(8, 0))
        lrow2 = tk.Frame(self.online)
        lrow2.pack(fill="x", pady=(4, 0))
        self.online_list = tk.Listbox(lrow2, height=6, exportselection=False, activestyle="none", selectmode="extended")
        sb2 = ttk.Scrollbar(lrow2, orient="vertical", command=self.online_list.yview)
        self.online_list.configure(yscrollcommand=sb2.set)
        self.online_list.pack(side="left", fill="x", expand=True)
        sb2.pack(side="left", fill="y")
        self.online_list.bind("<<ListboxSelect>>", lambda e: self._buttons())
        self.online_get_btn = tk.Button(self.online, text="Download the picked voices", command=self.download_online, state="disabled")
        self.online_get_btn.pack(anchor="w", pady=(4, 0))
        self.mode_row = tk.Frame(self.body)
        self.mode_row.pack(fill="x", pady=(8, 0))
        self.change_radio = tk.Radiobutton(self.mode_row, text="Change my voice (record a sentence)", variable=self.mode_var,
                                           value="change", command=self._mode_changed)
        self.speak_radio = tk.Radiobutton(self.mode_row, text="Say a line I type", variable=self.mode_var, value="speak",
                                          command=self._mode_changed)
        self.change_radio.pack(side="left")
        self.speak_radio.pack(side="left", padx=(12, 0))
        self.act = tk.Frame(self.body)
        self.act.pack(fill="x", pady=(8, 0))
        self.record_btn = tk.Button(self.act, text="Record", width=18, font=("Segoe UI", 10, "bold"), command=self.toggle_record)
        self.text_var = tk.StringVar()
        self.text_entry = tk.Entry(self.act, textvariable=self.text_var, font=("Segoe UI", 10))
        self.text_entry.bind("<Return>", lambda e: self.speak())
        self.speak_btn = tk.Button(self.act, text="Say it", width=10, font=("Segoe UI", 10, "bold"), command=self.speak)
        self.replay_btn = tk.Button(self.act, text="Play again", command=self.replay, state="disabled")
        self.live_btn = tk.Button(self.act, text="Live (experimental)", command=self.toggle_live)
        self.keep_row = tk.Frame(self.body)
        self.save_btn = tk.Button(self.keep_row, text="Save as MP3...", command=self.save_audio, state="disabled")
        self.add_sb_btn = tk.Button(self.keep_row, text="Add to the soundboard", command=self.add_to_soundboard, state="disabled")
        self.save_btn.pack(side="left")
        self.add_sb_btn.pack(side="left", padx=(8, 0))
        self.live_note = tk.Label(self.body, anchor="w", justify="left", wraplength=640, fg=MUTED, font=("Segoe UI", 9),
                                  text="Live (experimental): your microphone is cut into phrases when you pause; every phrase is converted and played "
                                       "as soon as it is ready, so the other side hears the character a moment after you speak (about the length of the "
                                       "phrase plus the conversion time: short with a graphics card, several seconds on a processor). Your real voice "
                                       "is not sent while Live is on. Use headphones, so the microphone doesn't hear the speakers.")
        self.grid_btn = tk.Button(self.body, text="Add the picked voice to the voice grid above", command=self.add_picked_to_grid,
                                  state="disabled")
        if self.page is not None:
            self.grid_btn.pack(anchor="w", pady=(8, 0))
        self.msg = tk.Label(inner, anchor="w", justify="left", wraplength=640, fg=MUTED)
        self.msg.pack(fill="x", pady=(8, 0))

    # ------------------------------------------------------------------ the provider
    def provider(self):
        if self.provider_factory is not None:
            return self.provider_factory(self.pid)
        cls = ce.provider_class(self.pid)
        if cls is ce.Rvc:
            cfg = load_config()
            return ce.Rvc(cfg.get("rvc_models", ""), cfg.get("rvc_python", ""), bool(cfg.get("rvc_gpu")))
        return cls(self.key_value())

    def key_entry(self):
        kid = ce.provider_class(self.pid).key_id
        return next((k for k in apikeys.KEYS if k["id"] == kid), None) if kid else None

    def key_value(self):
        if self._key_row is not None:
            return self._key_row.var.get().strip()
        k = self.key_entry()
        return apikeys.value_of(k) if k else ""

    def ready(self):
        cls = ce.provider_class(self.pid)
        if cls.needs_key:
            return bool(self.key_value())
        if cls is ce.Rvc:
            return rs.is_installed() or bool(str(load_config().get("rvc_python", "") or "").strip())
        return True

    def _service_picked(self):
        label = self.service_var.get()
        cls = next((c for c in ce.PROVIDERS if c.label == label), None)
        if cls is not None and cls.id != self.pid:
            self.pid = cls.id
            self._provider_changed(save=True)

    def _provider_changed(self, save=True):
        self.stop_live()
        if save:
            save_config({"character_provider": self.pid})
        cls = ce.provider_class(self.pid)
        self.voices, self.voice_id = [], None
        self.listbox.delete(0, "end")
        self.blurb.config(text=cls.blurb)
        for w in self.setup.winfo_children():
            w.destroy()
        self._key_row = None
        if cls is ce.Rvc:
            self._build_rvc_setup()
        else:
            k = self.key_entry()
            if k is not None:
                self._key_row = apikeys.KeyRow(self.setup, k, on_change=lambda kid, v: self._refresh_gate(), wrap=620)
                self._key_row.pack(fill="x")
        self.online.pack_forget()
        if cls is ce.Rvc:
            self.online.pack(fill="x", before=self.mode_row)
        modes = cls.modes
        self.change_radio.pack_forget()
        self.speak_radio.pack_forget()
        if "change" in modes:
            self.change_radio.pack(side="left")
        if "speak" in modes:
            self.speak_radio.pack(side="left", padx=(12, 0))
        self.mode_var.set(modes[0])
        self.search_btn.config(text="Show voices")
        self._mode_changed()
        self._refresh_gate()
        self.tool._theme(self)

    def _refresh_gate(self):
        if not self.winfo_exists():
            return
        cls = ce.provider_class(self.pid)
        if self.ready():
            self.gate.pack_forget()
            if not self.body.winfo_ismapped():
                self.body.pack(fill="x", pady=(8, 0), before=self.msg)
        else:
            self.body.pack_forget()
            if cls.needs_key:
                text = (f"Add your {cls.label} key above to see its voices. Until then only the built-in voices on this page "
                        f"are shown.")
            else:
                text = "Install the voice engine above to use RVC. Until then only the built-in voices are shown."
            self.gate.config(text=text)
            self.gate.pack(fill="x", pady=(8, 0), before=self.msg)
        self.tool._theme(self)

    def _build_rvc_setup(self):
        cfg = load_config()
        self.rvc_folder = tk.StringVar(value=str(cfg.get("rvc_models", "") or ""))
        self.rvc_gpu = tk.BooleanVar(value=bool(cfg.get("rvc_gpu")))
        self.rvc_status = tk.Label(self.setup, anchor="w", justify="left", wraplength=620, font=("Segoe UI", 9, "bold"))
        self.rvc_status.pack(fill="x")
        row = tk.Frame(self.setup)
        row.pack(fill="x", pady=(4, 0))
        self.rvc_install_btn = tk.Button(row, text="Install the voice engine (about 3 GB, once)", command=self.install_rvc)
        self.rvc_install_btn.pack(side="left")
        self.rvc_cancel_btn = tk.Button(row, text="Cancel", command=self.cancel_work)
        self.rvc_remove_btn = tk.Button(row, text="Remove the engine", command=self.remove_rvc)
        self.rvc_gpu_row = tk.Frame(self.setup)
        self.rvc_gpu_check = tk.Checkbutton(self.rvc_gpu_row, text="I have an NVIDIA graphics card (bigger download, much faster)",
                                            variable=self.rvc_gpu, command=self._rvc_saved)
        self.rvc_gpu_check.pack(side="left")
        self.rvc_bar = ttk.Progressbar(self.setup, mode="determinate", maximum=100)
        self.rvc_progress_text = tk.Label(self.setup, anchor="w", justify="left", wraplength=620, fg=MUTED, font=("Segoe UI", 9))
        tk.Label(self.setup, text="Folder with your voices (.pth). Empty = Toolbox's own folder:", anchor="w").pack(fill="x", pady=(6, 0))
        r = tk.Frame(self.setup)
        r.pack(fill="x")
        e = tk.Entry(r, textvariable=self.rvc_folder, font=("Segoe UI", 10))
        e.pack(side="left", fill="x", expand=True, ipady=2)
        tk.Button(r, text="Browse...", command=self._browse_folder).pack(side="left", padx=(6, 0))
        self.rvc_folder.trace_add("write", lambda *a: self._rvc_saved())
        self._rvc_refresh()

    def _rvc_refresh(self):
        """What the engine part shows: not installed / installing / installed."""
        if not hasattr(self, "rvc_status") or not self.rvc_status.winfo_exists():
            return
        installed = rs.is_installed()
        info = rs.engine_info() if installed else {}
        if self.working:
            text, color = "Working...", MUTED
        elif installed:
            how = ("graphics card version" + ("" if info.get("cuda_works") else ", but no usable graphics card was found: the processor is used")
                   if info.get("gpu_build") else "processor version")
            text, color = f"The voice engine is installed ({how}).", GOOD
        elif str(load_config().get("rvc_python", "") or "").strip():
            text, color = "Using the Python you chose earlier for RVC.", MUTED
        else:
            text, color = "The voice engine is not installed. Toolbox can download it for you: a private Python and the RVC engine, about 3 GB, kept in Toolbox's own folder.", BAD
        self.rvc_status.config(text=text, fg=color)
        for w in (self.rvc_install_btn, self.rvc_cancel_btn, self.rvc_remove_btn):
            w.pack_forget()
        if self.working:
            self.rvc_cancel_btn.pack(side="left")
        elif installed:
            self.rvc_remove_btn.pack(side="left")
        else:
            self.rvc_install_btn.pack(side="left")
        self.rvc_gpu_row.pack_forget()
        if not installed and not self.working:
            self.rvc_gpu_row.pack(fill="x", pady=(2, 0), after=self.rvc_install_btn.master)
        self._refresh_gate()

    def _rvc_saved(self):
        save_config({"rvc_models": self.rvc_folder.get().strip(), "rvc_gpu": bool(self.rvc_gpu.get())})
        self._refresh_gate()

    def _browse_folder(self):
        d = self.ask_folder(title="The folder with your RVC voice models", parent=self.winfo_toplevel())
        if d:
            self.rvc_folder.set(d)

    # ------------------------------------------------------------------ long work with a progress bar
    def _set_prog(self, frac, text=None):
        """Called from the worker thread: only stores; the interface reads it in _poll."""
        self._prog = (frac if frac is not None else self._prog[0], self._prog[1] if text is None else text)

    def _start_work(self, first_text):
        self.working = True
        self._cancel.clear()
        self._prog = (0.0, first_text)
        self.rvc_bar.pack(fill="x", pady=(6, 0))
        self.rvc_progress_text.pack(fill="x")
        self._rvc_refresh()
        self._buttons()
        self._poll()

    def _poll(self):
        if not self.winfo_exists():
            return
        if self.working:
            frac, text = self._prog
            self.rvc_bar.config(value=max(0.0, min(1.0, frac)) * 100)
            self.rvc_progress_text.config(text=text)
            self.after(200, self._poll)

    def _end_work(self):
        self.working = False
        self.rvc_bar.pack_forget()
        self.rvc_progress_text.pack_forget()
        self._rvc_refresh()
        self._buttons()

    def cancel_work(self):
        self._cancel.set()
        self._set_prog(None, "Cancelling...")

    def install_rvc(self):
        if self.working:
            return
        gpu = bool(self.rvc_gpu.get())
        self._start_work("Starting...")

        def work():
            return rs.install_engine(self._set_prog, cancelled=self._cancel.is_set, gpu=gpu)

        def done(res, err):
            if not self.winfo_exists():
                return
            self._end_work()
            if err is not None:
                self._say(str(err) if isinstance(err, rs.SetupError) else f"Something went wrong: {err}", BAD)
            else:
                note = "" if not gpu or res.get("cuda_works") else " No usable graphics card was found, so the processor is used."
                self._say("The voice engine is installed. Download a voice below, pick it and press Record." + note, GOOD)
        self.tool.background(work, done)

    def remove_rvc(self):
        if self.working:
            return
        from tkinter import messagebox
        if not messagebox.askyesno("Remove the voice engine", "Remove the RVC voice engine (about 3 GB)?\n\nYour downloaded voices stay. "
                                   "You can install the engine again later.", parent=self.winfo_toplevel()):
            return
        self._start_work("Removing...")
        self.tool.background(rs.remove_engine, lambda res, err: (self._end_work(), self._say("The voice engine was removed.", MUTED)) if self.winfo_exists() else None)

    # ------------------------------------------------------------------ voices online
    def search_online(self):
        if self.working or self.busy:
            return
        q = self.online_var.get().strip()
        self.busy = True
        self._buttons()
        self._say("Searching Hugging Face...")

        def done(res, err):
            self.busy = False
            if not self.winfo_exists():
                return
            self._buttons()
            if err is not None:
                self._say(str(err) if isinstance(err, rs.SetupError) else f"Something went wrong: {err}", BAD)
                return
            self.online_voices = list(res)
            self.online_list.delete(0, "end")
            for v in self.online_voices:
                self.online_list.insert("end", f"{v.name}   -   {v.author}, {v.size / 1048576:.0f} MB")
            self._buttons()
            self._say(f"{len(self.online_voices)} voice{'s' if len(self.online_voices) != 1 else ''} found. Pick one or more, then press "
                      "\"Download the picked voices\"." if self.online_voices else "No voices found for that. Try other words (a character's name works best).")
        self.tool.background(lambda: rs.search_voices(q), done)

    def download_online(self):
        if self.working or self.busy:
            return
        picked = [self.online_voices[i] for i in self.online_list.curselection() if i < len(self.online_voices)]
        if not picked:
            return
        cfg_dir = str(load_config().get("rvc_models", "") or "").strip()
        dest = cfg_dir or str(rs.voices_dir())
        self._start_work(f"Downloading {picked[0].name}...")

        def work():
            added = []
            for n, v in enumerate(picked, 1):
                label = f"{n}/{len(picked)} " if len(picked) > 1 else ""
                added += rs.download_voice(v, dest, progress=lambda d, t, v=v, label=label: self._set_prog(
                    (d / t) if t else 0.5, f"{label}Downloading {v.name}... {d / 1048576:.0f}" + (f" of {t / 1048576:.0f}" if t else "") + " MB"),
                    cancelled=self._cancel.is_set)
            return added

        def done(res, err):
            if not self.winfo_exists():
                return
            self._end_work()
            if err is not None:
                self._say(str(err) if isinstance(err, rs.SetupError) else f"Something went wrong: {err}", BAD)
                return
            self.query_var.set("")
            on_grid = self.page.add_character_voices("rvc", [(str(p), Path(p).stem) for p in res]) if self.page is not None else 0
            self.search(note=f"Added {len(res)} voice{'s' if len(res) != 1 else ''}"
                             + (f" and put {'it' if on_grid == 1 else 'them'} in the voice grid above." if on_grid else "."))
        self.tool.background(work, done)

    # ------------------------------------------------------------------ messages and buttons
    def _say(self, text, color=MUTED):
        self.msg.config(text=text, fg=color)

    def _buttons(self):
        idle = not self.busy and not self.working
        if hasattr(self, "online_get_btn"):
            self.online_get_btn.config(state="normal" if idle and self.online_list.curselection() else "disabled")
            self.online_search_btn.config(state="normal" if idle else "disabled")
        self.search_btn.config(state="normal" if idle and not self.recording else "disabled")
        live = self.live_on
        self.record_btn.config(state="normal" if (idle or self.recording) and self.voice_id and not live and not self.live_starting else "disabled")
        self.speak_btn.config(state="normal" if idle and self.voice_id and not live else "disabled")
        self.live_btn.config(text="Stop Live" if live else ("Starting Live..." if self.live_starting else "Live (experimental)"),
                             state="normal" if (live or (idle and self.voice_id and not self.recording and not self.live_starting)) else "disabled")
        have = self.last_frames is not None and len(self.last_frames) > 0
        self.save_btn.config(state="normal" if have and not self.busy else "disabled")
        self.add_sb_btn.config(state="normal" if have and not self.busy and getattr(self.tool, "lib", None) is not None else "disabled")
        self.grid_btn.config(state="normal" if idle and self.voice_id and self.page is not None else "disabled")
        self.replay_btn.config(state="normal" if idle and self.last_frames is not None and not live else "disabled")

    def _mode_changed(self):
        if self.live_on or self.live_starting:
            self.stop_live()
        for w in (self.record_btn, self.text_entry, self.speak_btn, self.replay_btn, self.live_btn):
            w.pack_forget()
        self.keep_row.pack_forget()
        self.live_note.pack_forget()
        if self.mode_var.get() == "change":
            self.record_btn.pack(side="left")
        else:
            self.text_entry.pack(side="left", fill="x", expand=True, ipady=2)
            self.speak_btn.pack(side="left", padx=(8, 0))
        self.replay_btn.pack(side="left", padx=(8, 0))
        if self.has_live():
            self.live_btn.pack(side="left", padx=(8, 0))
        self.keep_row.pack(fill="x", pady=(6, 0), after=self.act)
        if self.has_live():
            self.live_note.pack(fill="x", pady=(6, 0), after=self.keep_row)
        self._buttons()

    def has_live(self):
        return ce.provider_class(self.pid) is ce.Rvc and self.mode_var.get() == "change"

    # ------------------------------------------------------------------ searching
    def search(self, note=""):
        if self.busy or not self.ready():
            return
        prov, q = self.provider(), self.query_var.get().strip()
        self.busy = True
        self._buttons()
        self._say("Loading voices...")

        def done(res, err):
            self.busy = False
            if not self.winfo_exists():
                return
            self._buttons()
            if err is not None:
                self._say((note + " " if note else "") + (str(err) if isinstance(err, ce.CharError) else f"Something went wrong: {err}"), BAD)
                return
            self.voices = list(res)
            self.stop_live()
            self.voice_id = None
            self.listbox.delete(0, "end")
            for v in self.voices:
                self.listbox.insert("end", v.name + (f"   -   {v.detail}" if v.detail else ""))
            want, self._want = self._want, None
            for n, v in enumerate(self.voices):
                if want is not None and v.id == want:
                    self.listbox.selection_set(n)
                    self.listbox.see(n)
                    self.voice_id = v.id
            self.search_btn.config(text="Search")
            self._buttons()
            counted = (f"{len(self.voices)} voice{'s' if len(self.voices) != 1 else ''}. Pick one." if self.voices
                       else "No voices matched. Try other words.")
            if want is not None:
                counted = ((f"\"{next(v.name for v in self.voices if v.id == self.voice_id)}\" is picked. "
                            + ("Press Record, speak, then press Stop." if self.mode_var.get() == "change" else "Type a line and press Say it."))
                           if self.voice_id else "That voice is not in the list any more (was its file moved or deleted?). " + counted)
            self._say((note + " " if note else "") + counted, GOOD if note else (BAD if want is not None and not self.voice_id else MUTED))
        self.tool.background(lambda: prov.voices(q), done)

    def select_voice(self, pid, voice_id, name=""):
        """A character voice tile in the grid was clicked: switch to its service and pick the voice. False when that can't be done."""
        if pid not in [c.id for c in ce.PROVIDERS]:
            return False
        if self.busy or self.working or self.recording:
            self._say("Wait until the current job is finished, then pick the voice again.", BAD)
            return False
        self.stop_live()
        if pid != self.pid:
            self.pid = pid
            self.service_var.set(ce.provider_class(pid).label)
            self._provider_changed(save=True)
        if not self.ready():
            self._say(f"\"{name or 'This voice'}\" needs this service to be set up first: " +
                      ("press \"Install the voice engine\" above." if pid == "rvc" else "enter its key above."), BAD)
            return False
        self._want = str(voice_id)
        self.query_var.set("")
        self.search()
        return True

    def add_picked_to_grid(self):
        if self.page is None or not self.voice_id:
            return
        v = next((v for v in self.voices if v.id == self.voice_id), None)
        if v is None:
            return
        added = self.page.add_character_voices(self.pid, [(v.id, v.name)])
        self._say(f"\"{v.name}\" is now in the voice grid above." if added else f"\"{v.name}\" is already in the voice grid.", GOOD if added else MUTED)

    def _picked(self):
        self.stop_live()
        sel = self.listbox.curselection()
        self.voice_id = self.voices[sel[0]].id if sel and sel[0] < len(self.voices) else None
        self._buttons()
        if self.voice_id:
            self._say(f"\"{self.voices[sel[0]].name}\" is picked. " + ("Press Record, speak, then press Stop." if self.mode_var.get() == "change"
                                                                          else "Type a line and press Say it."))

    # ------------------------------------------------------------------ recording / typing -> converted sound
    def _mixer(self, need_mic=False):
        m = getattr(self.tool, "mixer", None)
        if m is None:
            self._say("Pick an output at the top of the Soundboard first (\"CABLE Input\" for Discord), then try again.", BAD)
            return None
        if need_mic and getattr(m, "mic", None) is None:
            self._say("Pick your microphone under \"Mix in my microphone\" at the top of the Soundboard first.", BAD)
            return None
        return m

    def toggle_record(self):
        if self.recording:
            self.stop_record()
            return
        if self.busy or not self.voice_id:
            return
        m = self._mixer(need_mic=True)
        if m is None:
            return
        m.begin_capture()
        self.recording = True
        self.record_btn.config(text="Stop and convert")
        self._buttons()
        self._say(f"Recording... speak now, then press the button again (it stops by itself after {ce.MAX_RECORD_SECONDS} seconds). "
                  "Your normal voice is not sent while you record.", MUTED)
        self._auto_stop = self.after(ce.MAX_RECORD_SECONDS * 1000, self.stop_record)

    def stop_record(self):
        if not self.recording:
            return
        if self._auto_stop is not None:
            self.after_cancel(self._auto_stop)
            self._auto_stop = None
        self.recording = False
        self.record_btn.config(text="Record")
        m = getattr(self.tool, "mixer", None)
        frames = m.end_capture() if m is not None else None
        if frames is None:
            self._buttons()
            return
        try:
            wav = ce.frames_to_wav16k(frames)
        except ce.CharError as e:
            self._buttons()
            self._say(str(e), BAD)
            return
        prov, vid = self.provider(), self.voice_id
        self._convert(lambda: prov.change(vid, wav), "Converting your voice (this takes a few seconds)...")

    def speak(self):
        if self.busy or not self.voice_id:
            return
        text = self.text_var.get().strip()
        if not text:
            self._say("Type the line first.", BAD)
            return
        if self._mixer() is None:
            return
        prov, vid = self.provider(), self.voice_id
        self._convert(lambda: prov.speak(vid, text), "Making the line (this takes a few seconds)...")

    def _convert(self, call, text):
        self.busy = True
        self._buttons()
        self._say(text)

        def work():
            data, kind = call()
            return ce.decode_reply(data, kind)

        def done(frames, err):
            self.busy = False
            if not self.winfo_exists():
                return
            if err is not None:
                self._buttons()
                self._say(str(err) if isinstance(err, ce.CharError) else f"Something went wrong: {err}", BAD)
                return
            self.last_frames = frames
            self._buttons()
            self._play(frames)
        self.tool.background(work, done)

    def _play(self, frames):
        m = self._mixer()
        if m is None:
            return
        m.play(SOUND_ID, frames, 1.0)
        self._say(f"Playing ({len(frames) / ce.RATE:.1f} s). Press \"Play again\" to hear it once more.", GOOD)

    def replay(self):
        if self.last_frames is not None and not self.busy:
            self._play(self.last_frames)

    # ------------------------------------------------------------------ Live (experimental) and keeping the result
    @property
    def live_on(self):
        return self.live is not None

    def make_session(self, prov, vid, on_frames, on_problem):
        if self.session_factory is not None:
            return self.session_factory(prov, vid, on_frames, on_problem)
        return cl.LiveSession(cl.live_command(prov, vid), on_frames, on_problem, env=rs.child_env(), cwd=str(rs.base_dir()))

    def toggle_live(self):
        if self.live_on or self.live_starting:
            self.stop_live("Live is off.")
            return
        if self.busy or self.recording or not self.voice_id or not self.has_live():
            return
        m = self._mixer(need_mic=True)
        if m is None:
            return
        prov, vid = self.provider(), self.voice_id
        name = next((v.name for v in self.voices if v.id == vid), "this voice")
        self.live_starting = True
        self._inbox.clear()
        self._buttons()
        self._say(f"Starting Live with \"{name}\"... the first start loads the voice, which can take half a minute.")

        def on_frames(frames, delay):
            self._inbox.append(("frames", frames, delay))

        def on_problem(text):
            self._inbox.append(("problem", text))

        def work():
            sess = self.make_session(prov, vid, on_frames, on_problem)
            sess.start()
            if not sess.wait_ready():
                tail = " ".join(list(getattr(sess, "stderr_tail", []))[-2:])
                sess.stop()
                raise ce.CharError("The voice could not be loaded for Live" + (f" ({tail[:200]})." if tail else "."))
            return sess

        def done(sess, err):
            self.live_starting = False
            if not self.winfo_exists():
                if sess is not None:
                    sess.stop()
                return
            if err is not None:
                self._buttons()
                self._say(str(err) if isinstance(err, ce.CharError) else f"Something went wrong: {err}", BAD)
                return
            mm = getattr(self.tool, "mixer", None)
            if mm is None or not self.voice_id:
                sess.stop()
                self._buttons()
                return
            self.live = sess
            self.cutter = cl.PhraseCutter()
            self.pq = cl.PhraseQueue()
            self.log = cl.SessionLog()
            self.last_delay = 0.0
            self.last_frames = None
            mm.begin_tap(self._mic_block)
            self._buttons()
            self._say(f"Live is on with \"{name}\": speak, and pause between sentences. Your real voice is not sent. "
                      "Press \"Stop Live\" to finish.", GOOD)
            self._live_job = self.after(60, self._live_tick)
        self.tool.background(work, done)

    def _mic_block(self, data):
        """Called by the mixer for every block from the microphone (not on the Tk thread)."""
        sess, cutter = self.live, getattr(self, "cutter", None)
        if sess is None or cutter is None:
            return
        frames = np.frombuffer(data, dtype=np.int16).reshape(-1, ce.CHANNELS)
        for phrase in cutter.feed(frames):
            sess.send_phrase(phrase)

    def _live_tick(self):
        self._live_job = None
        if not self.live_on or not self.winfo_exists():
            return
        problem = None
        while self._inbox:
            item = self._inbox.popleft()
            if item[0] == "frames":
                self.pq.add(item[1])
                self.log.add(item[1])
                self.last_frames = self.log.frames()
                self.last_delay = item[2]
            else:
                problem = item[1]
        m = getattr(self.tool, "mixer", None)
        if m is not None and time.time() >= self._play_until - 0.02:
            nxt = self.pq.next()
            if nxt is not None:
                m.play(LIVE_ID, nxt, 1.0)
                self._play_until = time.time() + len(nxt) / ce.RATE
        sess = self.live
        if sess is not None and sess.closed.is_set():
            self.stop_live("Live stopped: " + (problem or "the voice worker ended."), BAD)
            return
        if problem:
            self._say("One phrase could not be converted: " + problem[:160], BAD)
            self._problem_until = time.time() + 6
        elif sess is not None and time.time() >= self._problem_until:
            done_n = getattr(sess, "converted", 0)
            skipped = getattr(sess, "skipped", 0) + self.pq.dropped
            self._say(f"Live is on: {done_n} phrase{'s' if done_n != 1 else ''} converted"
                      + (f", last delay {self.last_delay:.1f} s" if done_n else "")
                      + (f", {skipped} skipped because the voice was too slow (a graphics card helps)" if skipped else "") + ".", GOOD)
        self._buttons()
        self._live_job = self.after(80, self._live_tick)

    def stop_live(self, note="", colour=MUTED):
        was = self.live is not None or self.live_starting
        sess, self.live = self.live, None
        if self._live_job is not None:
            try:
                self.after_cancel(self._live_job)
            except Exception:                                  # noqa: BLE001
                pass
            self._live_job = None
        m = getattr(self.tool, "mixer", None)
        if sess is not None:
            if m is not None:
                m.end_tap()
            threading.Thread(target=sess.stop, daemon=True).start()
        if not was:
            return
        self._inbox.clear()
        self.live_starting = False
        if self.winfo_exists():
            if note:
                keep = self.last_frames is not None and len(self.last_frames) > 0 and colour == MUTED
                self._say(note + (" What was said is kept: use \"Save as MP3...\" or \"Add to the soundboard\"." if keep else ""), colour)
            self._buttons()

    def _keep_name(self):
        v = next((v for v in self.voices if v.id == self.voice_id), None)
        return (v.name if v is not None else "Character voice").strip()[:40] or "Character voice"

    def save_audio(self):
        if self.last_frames is None or not len(self.last_frames):
            return
        frames, base = self.last_frames, self._keep_name()
        safe = "".join(c for c in base if c.isalnum() or c in " -_").strip() or "voice"
        path = self.ask_save(title="Save the voice as", defaultextension=".mp3", initialfile=f"{safe}.mp3",
                             filetypes=[("MP3 sound", "*.mp3"), ("WAV sound", "*.wav")])
        if not path:
            return
        self._say("Saving...")

        def done(res, err):
            if not self.winfo_exists():
                return
            if err is not None:
                self._say(str(err) if isinstance(err, ce.CharError) else f"Something went wrong: {err}", BAD)
            else:
                self._say(f"Saved {Path(res).name} ({len(frames) / ce.RATE:.1f} s).", GOOD)
        self.tool.background(lambda: str(ce.export_audio(frames, path)), done)

    def add_to_soundboard(self):
        lib = getattr(self.tool, "lib", None)
        if lib is None or self.last_frames is None or not len(self.last_frames):
            return
        frames = self.last_frames
        try:
            wav = ce.frames_to_wav48(frames)
            tmp = lib.new_wav_path()
            tmp.write_bytes(wav)
            item = lib.add_wav(tmp, self._keep_name(), "character voice", len(frames) / ce.RATE)
        except (ce.CharError, OSError) as e:
            self._say(f"It could not be added to the soundboard ({e}).", BAD)
            return
        refresh = getattr(self.tool, "refresh_grid", None)
        if refresh is not None:
            try:
                self.tool.last_added = [item["id"]]
                refresh(scroll_to=item["id"])
            except Exception:                                  # noqa: BLE001
                pass
        self._say(f"Added \"{item['name']}\" ({len(frames) / ce.RATE:.1f} s) to the soundboard.", GOOD)

    def destroy(self):
        self.stop_live()
        self._cancel.set()                      # an install or a download in progress stops with the window
        if self.recording:
            m = getattr(self.tool, "mixer", None)
            if m is not None:
                m.end_capture()
            self.recording = False
        if self._auto_stop is not None:
            try:
                self.after_cancel(self._auto_stop)
            except Exception:                                  # noqa: BLE001
                pass
        super().destroy()
