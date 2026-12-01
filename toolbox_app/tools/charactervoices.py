"""The 'Character voices' card on the Voice changer tab: pick a service, pick a character, record a sentence (or type a line)
and hear it in that character's voice, played into the output of the Soundboard (so Discord / the game hears it too).

Nothing online is shown until the person has added the key of that service (or, for RVC, the folder with their own models):
until then the page only has the built-in voices above it."""
import tkinter as tk
from tkinter import filedialog, ttk

from toolbox_app import apikeys
from toolbox_app import character_engine as ce
from toolbox_app.core import load_config, save_config

MUTED = "#666666"
BAD = "#b42318"
GOOD = "#16a34a"
SOUND_ID = "character-voice"


class CharacterPanel(tk.Frame):
    """`tool` is the Soundboard: it owns the mixer and runs the background work."""
    ask_folder = staticmethod(lambda **kw: filedialog.askdirectory(**kw))
    ask_file = staticmethod(lambda **kw: filedialog.askopenfilename(**kw))
    provider_factory = None            # tests put a function (id) -> provider here

    def __init__(self, parent, tool):
        super().__init__(parent)
        self._card = True
        self.tool = tool
        cfg = load_config()
        self.pid = cfg.get("character_provider") if cfg.get("character_provider") in [c.id for c in ce.PROVIDERS] else ce.PROVIDERS[0].id
        self.voices, self.voice_id = [], None
        self.busy = self.recording = False
        self.last_frames = None
        self._key_row = None
        self._auto_stop = None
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
                      "they are not live: you record a sentence, it is converted, and the result is played into your output. "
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
            from pathlib import Path
            folder = str(load_config().get("rvc_models", "") or "")
            return bool(folder) and Path(folder).is_dir()
        return True

    def _service_picked(self):
        label = self.service_var.get()
        cls = next((c for c in ce.PROVIDERS if c.label == label), None)
        if cls is not None and cls.id != self.pid:
            self.pid = cls.id
            self._provider_changed(save=True)

    def _provider_changed(self, save=True):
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
                text = "Pick the folder that holds your RVC voice models (.pth files) to see them. Until then only the built-in voices are shown."
            self.gate.config(text=text)
            self.gate.pack(fill="x", pady=(8, 0), before=self.msg)
        self.tool._theme(self)

    def _build_rvc_setup(self):
        cfg = load_config()
        self.rvc_folder = tk.StringVar(value=str(cfg.get("rvc_models", "") or ""))
        self.rvc_python = tk.StringVar(value=str(cfg.get("rvc_python", "") or ""))
        self.rvc_gpu = tk.BooleanVar(value=bool(cfg.get("rvc_gpu")))
        for var, label, cmd in ((self.rvc_folder, "Folder with your voice models (.pth):", self._browse_folder),
                                (self.rvc_python, "Python that has rvc-python (empty = the one found on this PC):", self._browse_python)):
            tk.Label(self.setup, text=label, anchor="w").pack(fill="x", pady=(4, 0))
            r = tk.Frame(self.setup)
            r.pack(fill="x")
            e = tk.Entry(r, textvariable=var, font=("Segoe UI", 10))
            e.pack(side="left", fill="x", expand=True, ipady=2)
            tk.Button(r, text="Browse...", command=cmd).pack(side="left", padx=(6, 0))
            var.trace_add("write", lambda *a: self._rvc_saved())
        r = tk.Frame(self.setup)
        r.pack(fill="x", pady=(4, 0))
        tk.Checkbutton(r, text="Use the graphics card (NVIDIA only; otherwise the processor)", variable=self.rvc_gpu,
                       command=self._rvc_saved).pack(side="left")
        self.rvc_check_btn = tk.Button(r, text="Check the install", command=self.check_rvc)
        self.rvc_check_btn.pack(side="left", padx=(12, 0))

    def _rvc_saved(self):
        save_config({"rvc_models": self.rvc_folder.get().strip(), "rvc_python": self.rvc_python.get().strip(),
                     "rvc_gpu": bool(self.rvc_gpu.get())})
        self._refresh_gate()

    def _browse_folder(self):
        d = self.ask_folder(title="The folder with your RVC voice models", parent=self.winfo_toplevel())
        if d:
            self.rvc_folder.set(d)

    def _browse_python(self):
        f = self.ask_file(title="Pick python.exe (the one where rvc-python is installed)", parent=self.winfo_toplevel(),
                          filetypes=[("Python", "python*.exe"), ("All files", "*.*")])
        if f:
            self.rvc_python.set(f)

    def check_rvc(self):
        prov = self.provider()
        self._say("Checking...")

        def done(res, err):
            if not self.winfo_exists():
                return
            if err is not None:
                self._say(str(err), BAD)
            elif res:
                self._say(res, BAD)
            else:
                self._say("rvc-python is installed. Pick a model and record a sentence.", GOOD)
        self.tool.background(prov.check_install, done)

    # ------------------------------------------------------------------ messages and buttons
    def _say(self, text, color=MUTED):
        self.msg.config(text=text, fg=color)

    def _buttons(self):
        idle = not self.busy
        self.search_btn.config(state="normal" if idle and not self.recording else "disabled")
        self.record_btn.config(state="normal" if (idle or self.recording) and self.voice_id else "disabled")
        self.speak_btn.config(state="normal" if idle and self.voice_id else "disabled")
        self.replay_btn.config(state="normal" if idle and self.last_frames is not None else "disabled")

    def _mode_changed(self):
        for w in (self.record_btn, self.text_entry, self.speak_btn, self.replay_btn):
            w.pack_forget()
        if self.mode_var.get() == "change":
            self.record_btn.pack(side="left")
        else:
            self.text_entry.pack(side="left", fill="x", expand=True, ipady=2)
            self.speak_btn.pack(side="left", padx=(8, 0))
        self.replay_btn.pack(side="left", padx=(8, 0))
        self._buttons()

    # ------------------------------------------------------------------ searching
    def search(self):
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
                self._say(str(err) if isinstance(err, ce.CharError) else f"Something went wrong: {err}", BAD)
                return
            self.voices = list(res)
            self.voice_id = None
            self.listbox.delete(0, "end")
            for v in self.voices:
                self.listbox.insert("end", v.name + (f"   -   {v.detail}" if v.detail else ""))
            self.search_btn.config(text="Search")
            self._buttons()
            self._say(f"{len(self.voices)} voice{'s' if len(self.voices) != 1 else ''}. Pick one." if self.voices
                      else "No voices matched. Try other words.", MUTED)
        self.tool.background(lambda: prov.voices(q), done)

    def _picked(self):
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

    def destroy(self):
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
