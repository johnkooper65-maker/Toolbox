"""Audio splitter: pick one sound output and have everything it plays come out of a second output too."""
import tkinter as tk
from tkinter import messagebox, ttk

from toolbox_app import audio_engine as ae
from toolbox_app.core import BaseTool, load_config, save_config

PAD = {"padx": 10, "pady": (10, 0)}
TICK_MS = 100


def _card(parent):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="x", **PAD)
    inner = tk.Frame(card)
    inner.pack(fill="x", padx=14, pady=12)
    return inner


class AudioSplitTool(BaseTool):
    TITLE = "Audio splitter"
    # Tests (and nothing else) replace these two:
    backend_factory = staticmethod(lambda: ae.PawBackend())
    problem_check = staticmethod(ae.library_problem)

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.backend = None
        self.router = None
        self.devices = []
        body = self.body
        intro = _card(body)
        tk.Label(intro, text="Play your sound on two outputs at once", font=("Segoe UI", 12, "bold"),
                 anchor="w").pack(fill="x")
        tk.Label(intro, text="Pick the output your sound normally comes out of and a second output (for example "
                             "headphones or another speaker). Whatever the first one plays is copied to the second "
                             "one while this is on.", font=("Segoe UI", 9), fg="#666666", anchor="w", justify="left",
                 wraplength=520).pack(fill="x", pady=(2, 0))
        self.intro = intro
        self.main_cards = []
        cfg = load_config().get("audiosplit", {})
        box = _card(body)
        tk.Label(box, text="Copy the sound of this output:", anchor="w").pack(fill="x")
        self.src_var, self.dst_var = tk.StringVar(), tk.StringVar()
        self.src_box = ttk.Combobox(box, textvariable=self.src_var, state="readonly", width=60)
        self.src_box.pack(fill="x", pady=(2, 10))
        tk.Label(box, text="and also play it on:", anchor="w").pack(fill="x")
        self.dst_box = ttk.Combobox(box, textvariable=self.dst_var, state="readonly", width=60)
        self.dst_box.pack(fill="x", pady=(2, 6))
        row = tk.Frame(box)
        row.pack(fill="x")
        self.refresh_btn = tk.Button(row, text="Refresh the list", command=self.refresh_devices)
        self.refresh_btn.pack(side="left")
        self.swap_btn = tk.Button(row, text="Swap them", command=self.swap)
        self.swap_btn.pack(side="left", padx=(8, 0))

        opts = _card(body)
        vrow = tk.Frame(opts)
        vrow.pack(fill="x")
        tk.Label(vrow, text="Volume of the copy", anchor="w").pack(side="left")
        self.vol_label = tk.Label(vrow, text="", width=6, anchor="e")
        self.vol_label.pack(side="right")
        self.vol = tk.Scale(opts, from_=ae.VOLUME_RANGE[0], to=ae.VOLUME_RANGE[1], orient="horizontal",
                            showvalue=False, command=self._volume_moved)
        self.vol.set(int(cfg.get("volume", 100)))
        self.vol.pack(fill="x")
        self.vol_label.configure(text=f"{self.vol.get()}%")
        brow = tk.Frame(opts)
        brow.pack(fill="x", pady=(8, 0))
        tk.Label(brow, text="Delay / smoothness", anchor="w").pack(side="left")
        self.buf_var = tk.StringVar(value=cfg.get("buffer") if cfg.get("buffer") in ae.BUFFER_CHOICES
                                    else ae.DEFAULT_BUFFER)
        self.buf_box = ttk.Combobox(brow, textvariable=self.buf_var, state="readonly", width=12,
                                    values=list(ae.BUFFER_CHOICES))
        self.buf_box.pack(side="right")
        tk.Label(opts, text="\"Low delay\" keeps the copy close behind the original but can crackle on a busy PC; "
                            "\"Smooth\" waits a little longer.", font=("Segoe UI", 9), fg="#666666", anchor="w",
                 justify="left", wraplength=520).pack(fill="x", pady=(2, 0))

        run = _card(body)
        self.go_btn = tk.Button(run, text="Start copying", font=("Segoe UI", 11, "bold"), padx=16, pady=4,
                                command=self.toggle)
        self.go_btn.pack(anchor="w")
        self.level = ttk.Progressbar(run, maximum=100, mode="determinate")
        self.level.pack(fill="x", pady=(10, 0))
        self.status = tk.Label(run, text="", anchor="w", justify="left", wraplength=520)
        self.status.pack(fill="x", pady=(6, 0))
        tk.Label(run, text="Tip: set the first output as your Windows sound output (Settings > System > Sound), play "
                           "something, and it comes out of both. The second output can be a tiny bit behind, more "
                           "with Bluetooth.", font=("Segoe UI", 9), fg="#666666", anchor="w", justify="left",
                 wraplength=520).pack(fill="x", pady=(8, 0))

        self.main_cards = [box.master, opts.master, run.master]
        self._busy = False
        self._set_loading("Looking for your sound outputs...")
        self.refresh_devices(initial=(cfg.get("source"), cfg.get("dest")))
        self.start_polling()
        self._tick_id = self.after(TICK_MS, self._tick)

    def _set_loading(self, text):
        """Nothing can be picked while the list of outputs is being read."""
        self._busy = True
        self.status.configure(text=text)
        for w in (self.src_box, self.dst_box, self.refresh_btn, self.swap_btn, self.go_btn):
            w.configure(state="disabled")

    def _loaded(self):
        self._busy = False
        self.src_box.configure(state="readonly")
        self.dst_box.configure(state="readonly")
        self.refresh_btn.configure(state="normal")
        self.swap_btn.configure(state="normal")
        self.go_btn.configure(state="normal")

    # ------------------------------------------------------------------ devices
    def refresh_devices(self, initial=None):
        """Read the list of outputs in a background thread (loading the sound library and asking Windows for every
        device takes a moment, and the window must not stand still meanwhile)."""
        if self.router is not None:
            return
        if not self._busy:
            self._set_loading("Looking for your sound outputs..." if initial is not None else "Reading the list...")
        existing = self.backend
        first = existing is None

        def work():
            backend = existing
            if backend is None:
                problem = self.problem_check()
                if problem:
                    return {"problem": problem}
                backend = self.backend_factory()
            elif initial is None:
                backend.refresh()
            devices = backend.outputs()
            try:
                default = backend.default_output()
            except Exception:  # noqa: BLE001
                default = None
            return {"backend": backend, "devices": devices, "default": default}

        def done(res, err):
            if err is not None:
                self._busy = False
                if first:
                    self.status.configure(text=f"Couldn't start the sound system: {err}")
                    self.go_btn.configure(state="disabled")
                else:
                    self.devices = []
                    self.status.configure(text=f"Couldn't read the list of outputs: {err}")
                    self._loaded()
                return
            if res.get("problem"):                    # e.g. not Windows, or the sound library is missing
                self._busy = False
                lbl = tk.Label(self.intro, text=res["problem"], anchor="w", justify="left", wraplength=520,
                               fg="#b42318", bg=self.intro.cget("bg"))
                lbl._fg_override = "#b42318"          # the theme keeps the warning red
                lbl.pack(fill="x", pady=(10, 0))
                for card in self.main_cards:
                    card.pack_forget()
                return
            self.backend = res["backend"]
            self.devices = res["devices"]
            self._loaded()
            self._show_devices(initial, res["default"])

        def discard(res):                              # the tool was closed before the answer came
            if isinstance(res, dict) and res.get("backend") is not None and res["backend"] is not existing:
                try:
                    res["backend"].close()
                except Exception:  # noqa: BLE001
                    pass

        self.background(work, done, discard)

    def _show_devices(self, initial, default):
        names = [d.name for d in self.devices]
        self.src_box.configure(values=names)
        self.dst_box.configure(values=names)
        want_src = initial[0] if initial else self.src_var.get()
        want_dst = initial[1] if initial else self.dst_var.get()
        src = want_src if want_src in names else (default.name if default else (names[0] if names else ""))
        others = [n for n in names if n != src]
        dst = want_dst if want_dst in names and want_dst != src else (others[0] if others else "")
        self.src_var.set(src)
        self.dst_var.set(dst)
        if len(names) < 2:
            self.status.configure(text="You need at least two sound outputs (plug in or connect another one, "
                                       "then press \"Refresh the list\").")
        elif initial is None:
            self.status.configure(text="List refreshed.")
        else:
            self.status.configure(text="Pick the two outputs and press Start.")

    def swap(self):
        if self.router is not None:
            return
        a, b = self.src_var.get(), self.dst_var.get()
        self.src_var.set(b)
        self.dst_var.set(a)

    def _device(self, name):
        return next((d for d in self.devices if d.name == name), None)

    def _save(self):
        save_config({"audiosplit": {"source": self.src_var.get(), "dest": self.dst_var.get(),
                                    "volume": int(self.vol.get()), "buffer": self.buf_var.get()}})

    # ------------------------------------------------------------------ running
    def _volume_moved(self, value):
        pct = int(float(value))
        self.vol_label.configure(text=f"{pct}%")
        if self.router is not None:
            self.router.set_volume(pct / 100.0)

    def toggle(self):
        if self.router is not None:
            self.stop()
        else:
            self.start()

    def start(self):
        src, dst = self._device(self.src_var.get()), self._device(self.dst_var.get())
        if src is None or dst is None:
            self.status.configure(text="Pick two outputs first.")
            return
        if src.key == dst.key:
            self.status.configure(text="Pick two different outputs.")
            return
        router = ae.Router(self.backend, src, dst, volume=self.vol.get() / 100.0,
                           buffer_ms=ae.BUFFER_CHOICES.get(self.buf_var.get(), 140))
        try:
            router.start()
        except ae.AudioError as e:
            self.status.configure(text=str(e))
            return
        self.router = router
        self._save()
        self._set_controls(False)
        self.go_btn.configure(text="Stop copying")
        self.status.configure(text=f"Copying the sound of \"{src.name}\" to \"{dst.name}\".")

    def stop(self, message="Stopped."):
        router, self.router = self.router, None
        if router is not None:
            router.stop()
        if hasattr(self, "go_btn"):
            self.level["value"] = 0
            self.go_btn.configure(text="Start copying")
            self._set_controls(True)
            self.status.configure(text=message)

    def _set_controls(self, enabled):
        state = "readonly" if enabled else "disabled"
        for w in (self.src_box, self.dst_box, self.buf_box):
            w.configure(state=state)
        for w in (self.refresh_btn, self.swap_btn):
            w.configure(state="normal" if enabled else "disabled")

    def _tick(self):
        if not self.alive:
            return
        r = self.router
        if r is not None:
            if r.error or not r.running:
                self.stop(r.error or "The sound stopped.")
            else:
                peak = r.peak
                self.level["value"] = min(100, (peak ** 0.5) * 100)
                src, dst = r.source.name, r.dest.name
                self.status.configure(
                    text=f"Copying the sound of \"{src}\" to \"{dst}\"." if peak > 0.002
                    else f"Copying on - nothing is playing on \"{src}\" right now.")
        self._tick_id = self.after(TICK_MS, self._tick)

    # ------------------------------------------------------------------ leaving
    def confirm_close(self):
        if self.router is None:
            return True
        return messagebox.askyesno("Audio splitter", "The sound is being copied right now. Close anyway?",
                                   parent=self.winfo_toplevel())

    def go_back(self):
        if self.keep_alive:                 # "keep this tool open" is on: the copying carries on behind the menu
            self.on_back()
            return
        if self.router is not None and not messagebox.askyesno(
                "Audio splitter", "Leaving this page stops copying the sound. Leave anyway?",
                parent=self.winfo_toplevel()):
            return
        self.shutdown()
        super().go_back()

    def shutdown(self):
        try:
            self.stop()
        except tk.TclError:
            pass
        if self.backend is not None:
            try:
                self.backend.close()
            except Exception:  # noqa: BLE001
                pass
            self.backend = None

    def destroy(self):
        self.alive = False
        self.shutdown()
        super().destroy()
