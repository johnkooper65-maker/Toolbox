"""The Voice changer tab of the Soundboard: switch it on, pick a preset or build your own chain of effects, tune the
equalizer, and (one click) install the virtual audio cable that lets Discord, games and calls hear the changed voice."""
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from toolbox_app import vbcable
from toolbox_app import voice_engine as ve
from toolbox_app.core import DATA_DIR
from toolbox_app.theme import PALETTES
from toolbox_app.menu import ask_name, popup, themed_menu
from toolbox_app.tools import voicegrid
from toolbox_app.tools.soundboard import NONE_MIC

MUTED = "#666666"
BAD = "#b42318"
GOOD = "#16a34a"


class VoicePage(tk.Frame):
    """`tool` is the Soundboard: it owns the sound devices, the mixer and the saving of settings."""
    picture_dir = str(DATA_DIR / "voices")                     # where the pictures people give their voices are kept
    ask_picture = staticmethod(lambda **kw: filedialog.askopenfilename(**kw))
    confirm = staticmethod(lambda *a, **kw: messagebox.askyesno(*a, **kw))

    def __init__(self, parent, tool, state=None):
        super().__init__(parent)
        self.tool = tool
        self.state = state or ve.VoiceState()
        self.char_key = ""                         # the character voice tile that was picked last
        self.sel = -1
        self._param_widgets = []
        self._installing = False
        self._eq_busy = False
        self._build()
        self.refresh_all()

    # ------------------------------------------------------------------ building
    def _build(self):
        top = tk.Frame(self)
        top.pack(fill="x", padx=10, pady=(12, 0))
        self.on_var = tk.BooleanVar(value=self.state.enabled)
        self.on_check = tk.Checkbutton(top, text="Voice changer on", variable=self.on_var, command=self._toggled,
                                       font=("Segoe UI", 11, "bold"))
        self.on_check.pack(side="left")
        self.live = tk.Label(top, text="", fg=MUTED, anchor="w", justify="left", wraplength=520)
        self.live.pack(side="left", padx=(12, 0), fill="x", expand=True)
        self.meter = tk.Canvas(top, width=140, height=16, highlightthickness=1, highlightbackground="#999999")
        self.meter.pack(side="right")
        tk.Label(top, text="level", fg=MUTED).pack(side="right", padx=(0, 6))

        dev = tk.Frame(self)
        dev._card = True
        dev.pack(fill="x", padx=10, pady=(10, 0))
        di = tk.Frame(dev)
        di.pack(fill="x", padx=14, pady=10)
        tk.Label(di, text="Where your voice goes", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")
        grid = tk.Frame(di)
        grid.pack(fill="x", pady=(6, 0))
        grid.columnconfigure(1, weight=1)
        tk.Label(grid, text="Send it to:", anchor="w").grid(row=0, column=0, sticky="w", pady=2)
        self.out_box = ttk.Combobox(grid, textvariable=self.tool.out_var, state="readonly", width=60)
        self.out_box.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        tk.Label(grid, text="My microphone:", anchor="w").grid(row=1, column=0, sticky="w", pady=2)
        self.mic_box = ttk.Combobox(grid, textvariable=self.tool.mic_var, state="readonly", width=60)
        self.mic_box.grid(row=1, column=1, sticky="ew", padx=(8, 0))
        for box in (self.out_box, self.mic_box):
            box.bind("<<ComboboxSelected>>", lambda e: (self.tool.audio_changed(), self.refresh_live()))
        self.set_devices()

        vcard = tk.Frame(self)
        vcard._card = True
        vcard.pack(fill="x", padx=10, pady=(10, 0))
        vi = tk.Frame(vcard)
        vi.pack(fill="x", padx=14, pady=10)
        tk.Label(vi, text="Voices", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")
        tk.Label(vi, text="Click a voice to use it. Click its star to keep it first. Right-click to rename it or give it your own "
                          "picture. Your own voices (from \"Save my chain...\" below) show up here too.",
                 fg=MUTED, anchor="w", justify="left", wraplength=640).pack(fill="x", pady=(0, 6))
        self.grid = voicegrid.VoiceGrid(vi, self.pick_key, self.toggle_fav, self.open_menu, height=250)
        self.grid.pack(fill="x")

        card = tk.Frame(self)
        card._card = True
        card.pack(fill="x", padx=10, pady=(10, 0))
        inner = tk.Frame(card)
        inner.pack(fill="x", padx=14, pady=10)
        row = tk.Frame(inner)
        row.pack(fill="x")
        tk.Label(row, text="Voice:", font=("Segoe UI", 11, "bold")).pack(side="left")
        self.preset_var = tk.StringVar(value=self.state.preset)
        self.preset_box = ttk.Combobox(row, textvariable=self.preset_var, state="readonly", width=38)
        self.preset_box.pack(side="left", padx=8)
        self.preset_box.bind("<<ComboboxSelected>>", lambda e: self.pick_preset())
        self.save_btn = tk.Button(row, text="Save my chain...", command=self.save_chain)
        self.save_btn.pack(side="left", padx=(4, 0))
        self.del_btn = tk.Button(row, text="Delete", command=self.delete_chain)
        self.del_btn.pack(side="left", padx=(4, 0))

        mid = tk.Frame(inner)
        mid.pack(fill="x", pady=(10, 0))
        left = tk.Frame(mid)
        left.pack(side="left", fill="y")
        tk.Label(left, text="Effects, in the order they are applied", anchor="w", fg=MUTED).pack(fill="x")
        self.listbox = tk.Listbox(left, width=30, height=9, exportselection=False, activestyle="none", font=("Segoe UI", 10))
        self.listbox.pack(fill="x")
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._picked())
        b1 = tk.Frame(left)
        b1.pack(fill="x", pady=(6, 0))
        self.add_var = tk.StringVar(value=ve.NODE_TYPES["echo"].LABEL)
        labels = [ve.NODE_TYPES[i].LABEL for i in ve.ORDER]
        self.add_box = ttk.Combobox(b1, textvariable=self.add_var, values=labels, state="readonly", width=16)
        self.add_box.pack(side="left")
        self.add_btn = tk.Button(b1, text="Add", command=self.add_effect)
        self.add_btn.pack(side="left", padx=(4, 0))
        b2 = tk.Frame(left)
        b2.pack(fill="x", pady=(4, 0))
        self.up_btn = tk.Button(b2, text="Up", width=5, command=lambda: self.move(-1))
        self.down_btn = tk.Button(b2, text="Down", width=5, command=lambda: self.move(1))
        self.onoff_btn = tk.Button(b2, text="On / off", command=self.toggle_effect)
        self.rem_btn = tk.Button(b2, text="Remove", command=self.remove_effect)
        for b in (self.up_btn, self.down_btn, self.onoff_btn, self.rem_btn):
            b.pack(side="left", padx=(0, 4))
        right = tk.Frame(mid)
        right.pack(side="left", fill="both", expand=True, padx=(16, 0))
        self.params = tk.Frame(right)
        self.params.pack(fill="both", expand=True)

        # the equalizer
        eq = tk.Frame(self)
        eq._card = True
        eq.pack(fill="x", padx=10, pady=(10, 0))
        ei = tk.Frame(eq)
        ei.pack(fill="x", padx=14, pady=10)
        er = tk.Frame(ei)
        er.pack(fill="x")
        tk.Label(er, text="Equalizer", font=("Segoe UI", 11, "bold")).pack(side="left")
        self.eq_on = tk.BooleanVar(value=True)
        self.eq_check = tk.Checkbutton(er, text="on", variable=self.eq_on, command=self._eq_toggled)
        self.eq_check.pack(side="left", padx=(8, 0))
        tk.Label(er, text="Preset:").pack(side="left", padx=(14, 4))
        self.eq_var = tk.StringVar(value=self.state.eq_preset)
        self.eq_box = ttk.Combobox(er, textvariable=self.eq_var, values=list(ve.EQ_PRESETS), state="readonly", width=26)
        self.eq_box.pack(side="left")
        self.eq_box.bind("<<ComboboxSelected>>", lambda e: self.pick_eq_preset())
        self.eq_reset = tk.Button(er, text="Reset (flat)", command=lambda: self.pick_eq_preset("Flat"))
        self.eq_reset.pack(side="left", padx=(8, 0))
        sl = tk.Frame(ei)
        sl.pack(fill="x", pady=(8, 0))
        self.eq_scales = []
        for i, f in enumerate(ve.EQ_BANDS):
            col = tk.Frame(sl)
            col.pack(side="left", expand=True, fill="x")
            val = tk.Label(col, text="0", width=4)
            val.pack()
            sc = tk.Scale(col, from_=15, to=-15, orient="vertical", length=120, showvalue=False, resolution=0.5,
                          command=lambda v, i=i, l=val: self._eq_moved(i, float(v), l))
            sc.set(0)
            sc.pack()
            tk.Label(col, text=("%d" % f if f < 1000 else "%gk" % (f / 1000.0)), fg=MUTED).pack()
            self.eq_scales.append((sc, val))
        tk.Label(ei, text="Hz. Up = louder, down = quieter. The left sliders are bass, the right ones are treble.", fg=MUTED,
                 font=("Segoe UI", 9), anchor="w").pack(fill="x", pady=(2, 0))

        # character voices (online services or RVC): nothing online is listed until a key is entered
        from toolbox_app.tools.charactervoices import CharacterPanel
        self.characters = CharacterPanel(self, self.tool, page=self)
        self.characters.pack(fill="x", padx=10, pady=(10, 0))

        # discord / the virtual cable
        dc = tk.Frame(self)
        dc._card = True
        dc.pack(fill="x", padx=10, pady=(10, 10))
        di = tk.Frame(dc)
        di.pack(fill="x", padx=14, pady=10)
        tk.Label(di, text="Use it in Discord, games and calls", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")
        self.cable_msg = tk.Label(di, text="", anchor="w", justify="left", wraplength=620, fg=MUTED)
        self.cable_msg.pack(fill="x", pady=(4, 0))
        row = tk.Frame(di)
        row.pack(fill="x", pady=(6, 0))
        self.install_btn = tk.Button(row, text="Install VB-Cable (one click)", command=self.install_cable)
        self.install_btn.pack(side="left")
        self.setup_btn = tk.Button(row, text="Set up for Discord", command=self.setup_discord)
        self.setup_btn.pack(side="left", padx=(8, 0))
        self.check_btn = tk.Button(row, text="Check the way of my voice", command=self.check_path)
        self.check_btn.pack(side="left", padx=(8, 0))
        self.mon_var = tk.BooleanVar(value=self.state.monitor)
        # its own playback button (not the Soundboard's speakers tick); it is always off when Toolbox starts, because on a laptop the
        # microphone would hear the speakers and the voice would howl
        self.mon_check = tk.Checkbutton(row, text="", variable=self.mon_var, indicatoron=False, command=self._monitor_toggled,
                                        padx=10, pady=4, cursor="hand2")
        self.mon_check.pack(side="left", padx=(16, 0))
        self._monitor_label()
        self.progress = ttk.Progressbar(di, mode="determinate", maximum=100)
        self.how = tk.Label(di, anchor="w", justify="left", wraplength=620, fg=MUTED, font=("Segoe UI", 9),
                            text="The changed voice goes out through the output you chose at the top of this tool, together with the "
                                 "sounds. Pick your real microphone under \"Mix in my microphone\", send it to \"CABLE Input\", and "
                                 "in Discord choose \"CABLE Output\" as your microphone (Settings > Voice & Video).")
        self.how.pack(fill="x", pady=(6, 0))

    # ------------------------------------------------------------------ refreshing what is shown
    def set_devices(self):
        """Fill the two device lists from what the Soundboard found (they share the Soundboard's choices)."""
        t = self.tool
        self.out_box.configure(values=[d.name for d in t.outputs])
        self.mic_box.configure(values=[NONE_MIC] + [d.name for d in t.inputs])

    def refresh_all(self):
        self.refresh_grid()
        self.preset_box.configure(values=self.state.all_presets())
        self.preset_var.set(self.state.preset if self.state.preset in self.state.all_presets() else "Normal (no change)")
        self.refresh_list()
        self.refresh_eq()
        self.refresh_cable()
        self.refresh_live()

    def refresh_list(self, keep=None):
        self.listbox.delete(0, "end")
        for n in self.state.chain.nodes:
            self.listbox.insert("end", ("✓  " if n.on else "✗  ") + n.LABEL)
        if self.state.chain.nodes:
            i = min(max(self.sel if keep is None else keep, 0), len(self.state.chain.nodes) - 1)
            self.listbox.selection_set(i)
            self.sel = i
        else:
            self.sel = -1
        self.build_params()
        self.refresh_live()

    def build_params(self):
        self._build_params()
        try:
            self.tool._theme(self.params)               # these widgets are made after the page was painted
        except tk.TclError:
            pass

    def _build_params(self):
        for w in self.params.winfo_children():
            w.destroy()
        self._param_widgets = []
        nodes = self.state.chain.nodes
        if not (0 <= self.sel < len(nodes)):
            tk.Label(self.params, text="No effects yet - the voice is not changed.\nPick a voice above, or add effects with the box on the left.",
                     fg=MUTED, justify="left", anchor="w").pack(fill="x")
            return
        node = nodes[self.sel]
        tk.Label(self.params, text=node.LABEL, font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")
        tk.Label(self.params, text=node.HELP, fg=MUTED, anchor="w", justify="left", wraplength=360).pack(fill="x", pady=(0, 4))
        if node.ID == "eq":
            tk.Label(self.params, text="Use the equalizer sliders below.", fg=MUTED, anchor="w").pack(fill="x")
            return
        for spec in node.PARAMS:
            kind, key = spec[0], spec[1]
            row = tk.Frame(self.params)
            row.pack(fill="x", pady=1)
            if kind == "num":
                _k, _key, label, lo, hi, _d, unit = spec
                lab = tk.Label(row, text="", width=14, anchor="e")
                lab.pack(side="right")
                tk.Label(row, text=label, anchor="w", width=26).pack(side="left")
                res = 0.1 if (hi - lo) <= 60 else 1.0
                sc = tk.Scale(row, from_=lo, to=hi, orient="horizontal", resolution=res, showvalue=False, length=190,
                              command=lambda v, n=node, k=key, l=lab, u=unit: self._param_moved(n, k, float(v), l, u))
                sc.set(node.p[key])
                sc.pack(side="left", fill="x", expand=True)
                lab.config(text=self._fmt(node.p[key], unit))
                self._param_widgets.append(sc)
            elif kind == "choice":
                _k, _key, label, options, _d = spec
                tk.Label(row, text=label, anchor="w", width=26).pack(side="left")
                var = tk.StringVar(value=node.p[key])
                cb = ttk.Combobox(row, textvariable=var, values=options, state="readonly", width=12)
                cb.pack(side="left")
                cb.bind("<<ComboboxSelected>>", lambda e, n=node, k=key, v=var: self._param_set(n, k, v.get()))
                self._param_widgets.append(cb)
            else:
                _k, _key, label, _d = spec
                var = tk.BooleanVar(value=node.p[key])
                cb = tk.Checkbutton(row, text=label, variable=var, command=lambda n=node, k=key, v=var: self._param_set(n, k, v.get()))
                cb.pack(side="left")
                self._param_widgets.append(cb)

    @staticmethod
    def _fmt(v, unit):
        v = float(v)
        return ("%g %s" % (round(v, 1), unit)).strip()

    def refresh_eq(self):
        node = self.state.eq_node()
        self._eq_busy = True
        try:
            gains = node.gains() if node is not None else [0.0] * len(ve.EQ_BANDS)
            for (sc, val), g in zip(self.eq_scales, gains):
                sc.set(g)
                val.config(text="%+g" % g if g else "0")
            self.eq_on.set(bool(node.on) if node is not None else True)
            self.eq_var.set(self.state.eq_preset)
        finally:
            self._eq_busy = False

    def refresh_cable(self):
        names = [d.name for d in getattr(self.tool, "outputs", [])]
        have = vbcable.is_installed(names)
        self.install_btn.config(state="disabled" if (have or self._installing) else "normal",
                                text="VB-Cable is installed" if have else "Install VB-Cable (one click)")
        self.setup_btn.config(state="normal" if have else "disabled")
        if self._installing:
            return
        if have:
            self.cable_msg.config(text="The virtual cable is ready. Press \"Set up for Discord\" to send your voice to it.", fg=GOOD)
        else:
            self.cable_msg.config(text="Discord, games and calls can only hear the changed voice through a virtual audio cable. "
                                       "VB-Cable is free; one click here downloads and installs it (Windows asks for permission, "
                                       "and a restart is usually needed afterwards).", fg=MUTED)

    def refresh_live(self):
        chain = self.state.chain
        n = len(chain.active())
        if not self.state.enabled:
            msg = "Off - your voice is not changed."
        elif self.tool_mic_missing():
            msg = "On, but there is no microphone: pick one under \"Mix in my microphone\" at the top."
        else:
            msg = "On - %d effect%s, about %d ms delay." % (n, "" if n == 1 else "s", round(chain.latency_ms())) if n else \
                "On - no effects yet, so your voice is not changed."
        self.live.config(text=msg, fg=BAD if self.state.enabled and self.tool_mic_missing() else MUTED)

    def tool_mic_missing(self):
        return getattr(self.tool, "mic_is_none", lambda: False)()

    # ------------------------------------------------------------------ actions
    def changed(self):
        """Something in the chain or the switches changed: tell the tool (it applies it to the running sound and saves)."""
        self.tool.voice_changed()
        self.refresh_live()
        self.grid.set_current(self.current_key())

    def _toggled(self):
        self.state.enabled = bool(self.on_var.get())
        picked = None
        if self.state.enabled and self.tool_mic_missing() and getattr(self.tool, "inputs", None):
            picked = self.tool.pick_default_mic()               # switched on without a microphone, it would change nothing: use the default one
        raised = bool(self.state.enabled and getattr(self.tool, "raise_mic_volume", None) and self.tool.raise_mic_volume())
        self.changed()
        if picked:
            self.live.config(text=f"On. The microphone \"{picked}\" is now used (change it under \"Mix in my microphone\" at the top).", fg=MUTED)
        if raised:
            self.live.config(text="On. The Microphone volume on the Soundboard tab was at 0%, so no voice would come out: it is back at 100%.", fg=MUTED)

    def check_path(self):
        """Say where the voice stops on its way from the microphone to the output (what the mixer has seen so far)."""
        from tkinter import messagebox
        messagebox.showinfo("The way of my voice", self.tool.voice_path_text(), parent=self)

    def _monitor_label(self):
        on = bool(self.mon_var.get())
        self.mon_check.config(text="\u25b6 Playback on: I hear my changed voice (use headphones)" if on
                              else "\u25b6 Playback off: press to hear my changed voice (use headphones)")

    def _monitor_toggled(self):
        self.state.monitor = bool(self.mon_var.get())
        self._monitor_label()
        self.tool.voice_monitor_changed()
        self.changed()

    def pick_preset(self):
        name = self.preset_var.get()
        self.char_key = ""
        if self.state.load_preset(name):
            self.sel = 0
            self.refresh_list(keep=0)
            self.refresh_eq()
            self.changed()

    # ------------------------------------------------------------------ the grid of voices
    def refresh_grid(self):
        self.grid.set_items(self.state.tiles(), self.current_key())

    def current_key(self):
        """The tile that is lit: the character voice that was picked last, else the voice effect in use."""
        return self.char_key if self.char_key in self.state.characters else self.state.preset

    def pick_key(self, key):
        """A voice tile was clicked: use that voice. A character voice is not a live effect: it is picked in the Character voices
        card below (record a sentence, it gets converted)."""
        if key in self.state.characters:
            self.pick_character(key)
            return
        self.char_key = ""
        self.preset_var.set(key)
        self.pick_preset()

    def pick_character(self, key):
        entry = self.state.characters.get(key)
        if entry is None:
            return False
        self.char_key = key
        self.refresh_grid()
        return self.characters.select_voice(entry["provider"], entry["voice"], self.state.display_name(key))

    def add_character_voices(self, provider, voices):
        """Keep character voices in the grid: voices is [(voice id, name)]. Returns how many are new tiles."""
        new = 0
        for vid, name in voices:
            before = len(self.state.characters)
            if self.state.add_character(provider, vid, name) and len(self.state.characters) > before:
                new += 1
        if new:
            self.refresh_grid()
            self.tool._save_soon()
        return new

    def remove_character(self, key):
        if self.state.remove_character(key):
            if self.char_key == key:
                self.char_key = ""
            self.refresh_grid()
            self.tool._save_soon()
            return True
        return False

    def toggle_fav(self, key):
        self.state.set_fav(key, not self.state.is_fav(key))
        self.refresh_grid()
        self.tool._save_soon()

    def open_menu(self, key, x, y):
        menu = themed_menu(self, self.tool.pal or PALETTES["dark"])
        is_char = key in self.state.characters
        menu.add_command(label="Use this voice", command=lambda: self.pick_key(key))
        menu.add_command(label="Remove from favorites" if self.state.is_fav(key) else "Add to favorites ★",
                         command=lambda: self.toggle_fav(key))
        menu.add_separator()
        menu.add_command(label="Rename...", command=lambda: self.rename_voice(key))
        menu.add_command(label="Change picture...", command=lambda: self.change_picture(key))
        if self.state.meta.get(key, {}).get("picture"):
            menu.add_command(label="Go back to the drawn picture", command=lambda: self.clear_picture(key))
        if key.startswith("★ "):
            menu.add_separator()
            menu.add_command(label="Delete this voice...", command=lambda: self.delete_voice(key))
        elif is_char:
            menu.add_separator()
            menu.add_command(label="Remove from this grid (the voice file stays)", command=lambda: self.remove_character(key))
        popup(menu, x, y)

    def ask_voice_name(self, key):
        """The new name for a voice (tests replace this). None = cancelled."""
        return ask_name(self, "Rename voice", "New name for this voice:", self.state.display_name(key), self.tool._theme,
                        hint="Up to 40 characters. For the built-in voices, an empty name brings the old one back.", max_chars=40)

    def rename_voice(self, key):
        name = self.ask_voice_name(key)
        if name is None:
            return False
        new_key = self.state.rename(key, name)
        if new_key is None:
            return False
        self.preset_box.configure(values=self.state.all_presets())
        self.preset_var.set(self.state.preset if self.state.preset in self.state.all_presets() else "Normal (no change)")
        self.refresh_grid()
        self.tool._save_soon()
        return True

    def change_picture(self, key):
        path = type(self).ask_picture(parent=self.winfo_toplevel(), title="Choose a picture for this voice",
                                      filetypes=[("Pictures", "*.png *.jpg *.jpeg *.gif *.bmp *.webp"), ("All files", "*.*")])
        if not path:
            return False
        try:
            saved = voicegrid.import_picture(path, self.picture_dir, key)
        except (ValueError, OSError) as e:
            self.live.config(text=str(e), fg=BAD)
            return False
        self._forget_picture(self.state.set_picture(key, saved))
        self.refresh_grid()
        self.tool._save_soon()
        return True

    def clear_picture(self, key):
        self._forget_picture(self.state.set_picture(key, ""))
        self.refresh_grid()
        self.tool._save_soon()

    def _forget_picture(self, old):
        """Delete a picture file Toolbox made (never one that isn't in its own folder)."""
        if old and os.path.dirname(os.path.abspath(old)) == os.path.abspath(self.picture_dir):
            try:
                os.remove(old)
            except OSError:
                pass

    def delete_voice(self, key):
        if not type(self).confirm("Delete voice", "Delete \"%s\"? This can't be undone." % self.state.display_name(key),
                                  parent=self.winfo_toplevel()):
            return False
        picture = self.state.meta.get(key, {}).get("picture", "")
        if not self.state.delete_user(key):
            return False
        self._forget_picture(picture)
        self.preset_box.configure(values=self.state.all_presets())
        self.preset_var.set(self.state.preset)
        self.refresh_grid()
        self.changed()
        return True

    def save_chain(self):
        name = self.ask_chain_name()
        if not name:
            return
        saved = self.state.save_user(name)
        if saved is None:
            return
        self.preset_box.configure(values=self.state.all_presets())
        self.preset_var.set(self.state.preset)
        self.refresh_grid()
        self.changed()

    def ask_chain_name(self):
        """The name for a chain to save (tests replace this)."""
        return ask_name(self, "Save my chain", "Name for this chain:", "My voice", self.tool._theme,
                        hint="Up to 40 characters. Saving with an existing name replaces that chain.", max_chars=40)

    def delete_chain(self):
        picture = self.state.meta.get(self.preset_var.get(), {}).get("picture", "")
        if self.state.delete_user(self.preset_var.get()):
            self._forget_picture(picture)
            self.preset_box.configure(values=self.state.all_presets())
            self.preset_var.set(self.state.preset)
            self.refresh_grid()
            self.changed()

    def _picked(self):
        sel = self.listbox.curselection()
        if sel:
            self.sel = sel[0]
            self.build_params()

    def add_effect(self):
        label = self.add_var.get()
        fx = next((i for i in ve.ORDER if ve.NODE_TYPES[i].LABEL == label), None)
        if fx is None:
            return None
        node = self.state.eq_node(create=True) if fx == "eq" and self.state.eq_node() is None else None
        if node is None:
            node = self.state.chain.add(fx)
        self.state.preset = "Custom"
        i = self.state.chain.nodes.index(node)
        self.refresh_list(keep=i)
        self.refresh_eq()
        self.changed()
        return node

    def remove_effect(self):
        if self.sel >= 0:
            self.state.chain.remove(self.sel)
            self.refresh_list(keep=self.sel)
            self.refresh_eq()
            self.changed()

    def move(self, d):
        if self.sel >= 0:
            j = self.state.chain.move(self.sel, d)
            self.refresh_list(keep=j)
            self.changed()

    def toggle_effect(self):
        if 0 <= self.sel < len(self.state.chain.nodes):
            n = self.state.chain.nodes[self.sel]
            n.on = not n.on
            self.refresh_list(keep=self.sel)
            self.refresh_eq()
            self.changed()

    def _param_moved(self, node, key, value, label, unit):
        node.set(**{key: value})
        label.config(text=self._fmt(node.p[key], unit))
        self.tool.voice_changed(quiet=True)

    def _param_set(self, node, key, value):
        node.set(**{key: value})
        self.tool.voice_changed(quiet=True)

    # ------------------------------------------------------------------ equalizer
    def _eq_moved(self, i, value, label):
        if self._eq_busy:
            return
        node = self.state.eq_node(create=True)
        first = self.listbox.size() != len(self.state.chain.nodes)
        node.set(**{"b%d" % i: value})
        label.config(text="%+g" % value if value else "0")
        if first:
            self.refresh_list(keep=self.sel)
        self.tool.voice_changed(quiet=True)

    def _eq_toggled(self):
        if self._eq_busy:
            return
        node = self.state.eq_node(create=bool(self.eq_on.get()))
        if node is not None:
            node.on = bool(self.eq_on.get())
            self.refresh_list(keep=self.sel)
            self.changed()

    def pick_eq_preset(self, name=None):
        name = name or self.eq_var.get()
        if self.state.apply_eq_preset(name):
            node = self.state.eq_node()
            if node is not None:
                node.on = True
            self.refresh_list(keep=self.sel)
            self.refresh_eq()
            self.changed()

    # ------------------------------------------------------------------ the virtual cable
    def setup_discord(self):
        msg = self.tool.setup_for_discord()
        self.cable_msg.config(text=msg, fg=GOOD if msg.startswith("Done") else BAD)

    def install_cable(self, installer=None):
        """Download and install VB-Cable in the background, showing how far it is."""
        if self._installing:
            return
        self._installing = True
        self.install_btn.config(state="disabled")
        self.progress.pack(fill="x", pady=(6, 0), before=self.how)
        self.progress["value"] = 0
        self.cable_msg.config(text="Starting...", fg=MUTED)
        run = installer or vbcable.install

        def progress(frac, text):
            self.tool.post("cable", float(frac), text)

        def work():
            try:
                self.tool.post("cable_done", run(progress=progress, cancelled=lambda: not self.tool.alive), None)
            except vbcable.InstallError as e:
                self.tool.post("cable_done", None, str(e))
            except Exception as e:  # noqa: BLE001
                self.tool.post("cable_done", None, "The installation failed: %s" % e)

        threading.Thread(target=work, daemon=True).start()

    def cable_progress(self, frac, text):
        if not self.winfo_exists():
            return
        self.progress["value"] = int(frac * 100)
        self.cable_msg.config(text=text, fg=MUTED)

    def cable_done(self, message, error):
        self._installing = False
        try:
            self.progress.pack_forget()
        except tk.TclError:
            pass
        if error:
            self.cable_msg.config(text=error, fg=BAD)
            self.install_btn.config(state="normal")
        else:
            self.cable_msg.config(text=message, fg=GOOD)
            self.tool.refresh_devices()
            self.refresh_cable_later()

    def refresh_cable_later(self):
        self.after(1500, lambda: self.winfo_exists() and self.refresh_cable_keep_message())

    def refresh_cable_keep_message(self):
        text, fg = self.cable_msg.cget("text"), self.cable_msg.cget("fg")
        self.refresh_cable()
        if "restart" in text.lower() and not vbcable.is_installed([d.name for d in getattr(self.tool, "outputs", [])]):
            self.cable_msg.config(text=text, fg=fg)

    # ------------------------------------------------------------------ the level meter
    def mic_warning(self, silent_seconds):
        """The microphone is open but only silence comes in: say so (it is the most common reason Discord hears nothing)."""
        bad = silent_seconds > 5
        if bad:
            self.live.config(text="Toolbox hears nothing from the microphone. Check that the right one is picked under \"Mix in my "
                                  "microphone\", that it isn't muted, and that Windows lets apps use it (Settings > Privacy > Microphone).",
                             fg=BAD)
        if bad != getattr(self, "_mic_bad", False):
            self._mic_bad = bad
            if not bad:
                self.refresh_live()

    def tick(self, mixer_chain_active):
        c = self.meter
        pal = getattr(self.tool, "pal", None)
        if pal:
            c.configure(bg=pal["surface"], highlightbackground=pal["border"])
        c.delete("all")
        if not mixer_chain_active:
            return
        w = 140
        for y0, y1, peak, color in ((1, 7, self.state.chain.in_peak, "#60a5fa"), (9, 15, self.state.chain.out_peak, "#34d399")):
            c.create_rectangle(0, y0, int(w * min(1.0, peak ** 0.5)), y1, fill=color, width=0)
