"""The windows of the MP3 Player's extras: the lyrics panel, the equalizer window and the always-on-top mini player."""
import tkinter as tk
from tkinter import ttk

from toolbox_app import mp3_engine as me
from toolbox_app import mp3_extras as mx
from toolbox_app import theme
from toolbox_app.theme import PALETTES

LYRICS_WIDTH = 300


def clip(text, n):
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[:max(1, n - 1)].rstrip() + "…"


# ---------------------------------------------------------------------------------------------- lyrics
class LyricsPanel(tk.Frame):
    """A column next to the songs: the lyrics of the song that plays, the line being sung highlighted and scrolled to
    the middle; a click on a line jumps to it (when the lyrics are synced)."""

    def __init__(self, tool):
        super().__init__(tool._split if hasattr(tool, "_split") else tool, width=LYRICS_WIDTH)
        self.tool = tool
        self.pack_propagate(False)
        self.lyrics = None
        self.current = -1
        self.token = 0
        head = tk.Frame(self)
        head.pack(fill="x")
        tk.Label(head, text="Lyrics", font=("Segoe UI", 11, "bold"), anchor="w").pack(side="left")
        tk.Button(head, text="✕", width=2, command=tool.toggle_lyrics_panel).pack(side="right")
        self.source = tk.Label(self, text="", font=("Segoe UI", 8), anchor="w", fg="#888888")
        self.source.pack(fill="x")
        self.online_var = tk.BooleanVar(value=bool(tool.cfg.get("lyrics_online", True)))
        tk.Checkbutton(self, text="Look for lyrics online (LRCLIB)", variable=self.online_var, font=("Segoe UI", 8),
                       anchor="w", command=self.online_changed).pack(fill="x")
        box = tk.Frame(self)
        box.pack(fill="both", expand=True, pady=(6, 0))
        self.text = tk.Text(box, wrap="word", width=10, height=10, relief="flat", cursor="arrow", padx=8, pady=8,
                            font=("Segoe UI", 11), spacing1=3, spacing3=3, takefocus=0)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set, state="disabled")
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.tag_configure("center", justify="center")
        self.text.tag_configure("note", justify="center", foreground="#888888")
        self.text.bind("<Button-1>", self.clicked)

    def online_changed(self):
        self.tool.cfg["lyrics_online"] = bool(self.online_var.get())
        self.tool.save_cfg()
        self.tool.load_lyrics()

    def colors(self):
        pal = self.tool.pal or PALETTES["dark"]
        self.text.configure(bg=pal["surface"], fg=pal["muted"], selectbackground=pal["surface"])
        self.text.tag_configure("line", foreground=pal["muted"], font=("Segoe UI", 11))
        self.text.tag_configure("now", foreground=pal["accent"], font=("Segoe UI", 13, "bold"))
        self.text.tag_configure("plain", foreground=pal["fg"], font=("Segoe UI", 11))

    def set_note(self, message, source=""):
        self.lyrics, self.current = None, -1
        self.source.config(text=source)
        self._fill(lambda t: t.insert("end", message, ("note",)))

    def set_lyrics(self, lyr):
        self.lyrics, self.current = lyr, -1
        self.source.config(text=("Synced - from " if lyr.synced else "Not synced - from ") + (lyr.source or "?"))
        self.colors()

        def put(t):
            for i, (_secs, line) in enumerate(lyr.lines):
                t.insert("end", (line or " ") + ("\n" if i < len(lyr.lines) - 1 else ""),
                         ("center", "line" if lyr.synced else "plain"))
        self._fill(put)

    def _fill(self, fn):
        self.colors()
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        fn(self.text)
        self.text.configure(state="disabled")
        self.text.yview_moveto(0)

    def follow(self, position):
        """Highlight the line that is sung at `position` and scroll it to the middle."""
        lyr = self.lyrics
        if lyr is None or not lyr.synced:
            return
        idx = lyr.index_at(position)
        if idx == self.current:
            return
        self.text.configure(state="normal")
        if self.current >= 0:
            self.text.tag_remove("now", f"{self.current + 1}.0", f"{self.current + 1}.end+1c")
        if idx >= 0:
            self.text.tag_add("now", f"{idx + 1}.0", f"{idx + 1}.end+1c")
            total = max(1, len(lyr.lines))
            try:
                visible = max(3, int(self.text.winfo_height() / 26))
            except tk.TclError:
                visible = 8
            self.text.yview_moveto(max(0.0, (idx - visible // 2) / total))
        self.text.configure(state="disabled")
        self.current = idx

    def clicked(self, event):
        lyr = self.lyrics
        if lyr is None or not lyr.synced:
            return
        line = int(self.text.index(f"@{event.x},{event.y}").split(".")[0]) - 1
        if 0 <= line < len(lyr.lines):
            self.tool.seek_to(lyr.lines[line][0])


# ---------------------------------------------------------------------------------------------- equalizer
class EqWindow(tk.Toplevel):
    def __init__(self, tool):
        super().__init__(tool.winfo_toplevel())
        self.tool = tool
        self.title("Equalizer")
        self.transient(tool.winfo_toplevel())
        self.resizable(False, False)
        self.eq = tool.player.eq
        saved = tool.cfg.get("eq") if isinstance(tool.cfg.get("eq"), dict) else {}
        body = tk.Frame(self)
        body.pack(padx=16, pady=14)
        top = tk.Frame(body)
        top.pack(fill="x")
        self.on_var = tk.BooleanVar(value=bool(saved.get("enabled", True)))
        tk.Checkbutton(top, text="Equalizer on", variable=self.on_var, command=self.changed).pack(side="left")
        tk.Label(top, text="Preset").pack(side="left", padx=(16, 4))
        self.preset_var = tk.StringVar(value=saved.get("preset", "Flat") if saved.get("preset") in mx.PRESETS else "Custom")
        self.combo = ttk.Combobox(top, textvariable=self.preset_var, state="readonly", width=14,
                                  values=list(mx.PRESETS) + ["Custom"])
        self.combo.pack(side="left")
        self.combo.bind("<<ComboboxSelected>>", self.preset_picked)
        tk.Button(top, text="Reset", command=lambda: self.set_gains(mx.PRESETS["Flat"], "Flat")).pack(side="right")
        bands = tk.Frame(body)
        bands.pack(pady=(10, 0))
        self.vars = []
        gains = mx.clamp_gains(saved.get("gains", [0] * 10))
        for i, label in enumerate(mx.BAND_LABELS):
            col = tk.Frame(bands)
            col.pack(side="left", padx=4)
            v = tk.DoubleVar(value=gains[i])
            self.vars.append(v)
            tk.Label(col, textvariable=v, width=4, font=("Segoe UI", 8)).pack()
            sc = tk.Scale(col, from_=mx.MAX_GAIN, to=-mx.MAX_GAIN, resolution=0.5, orient="vertical", length=150, width=14,
                          variable=v, showvalue=False, command=lambda _v: self.slid())
            sc.pack()
            tk.Label(col, text=label, font=("Segoe UI", 8)).pack()
        tk.Label(body, text="Dragging the sliders changes the sound right away. The loudest boost is taken off everything "
                            "else, so boosting never makes the music crackle.", font=("Segoe UI", 8), fg="#888888",
                 wraplength=480, justify="left").pack(fill="x", pady=(10, 0))
        theme.apply_theme_tree(self, tool.pal or PALETTES["dark"])
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.apply()

    def gains(self):
        return [v.get() for v in self.vars]

    def apply(self):
        self.eq.set_gains(self.gains())
        self.eq.set_enabled(self.on_var.get())

    def save(self):
        self.tool.cfg["eq"] = {"enabled": bool(self.on_var.get()), "gains": self.gains(), "preset": self.preset_var.get()}
        self.tool.save_cfg()

    def changed(self):
        self.apply()
        self.save()

    def slid(self):
        name = next((n for n, g in mx.PRESETS.items() if [float(x) for x in g] == [float(x) for x in self.gains()]), "Custom")
        self.preset_var.set(name)
        self.changed()

    def preset_picked(self, _event=None):
        name = self.preset_var.get()
        if name in mx.PRESETS:
            self.set_gains(mx.PRESETS[name], name)

    def set_gains(self, gains, name):
        for v, g in zip(self.vars, mx.clamp_gains(gains)):
            v.set(g)
        self.preset_var.set(name)
        self.changed()

    def close(self):
        self.save()
        self.tool.eq_window = None
        self.destroy()


# ---------------------------------------------------------------------------------------------- mini player
class MiniPlayer(tk.Toplevel):
    """A small window that stays on top of everything else: the song, previous / play / next and the position."""

    def __init__(self, tool):
        super().__init__(tool.winfo_toplevel())
        self.tool = tool
        self.title("Toolbox - now playing")
        self.attributes("-topmost", True)
        self.resizable(False, False)
        body = tk.Frame(self)
        body.pack(padx=12, pady=10)
        self.title_lbl = tk.Label(body, text="Nothing playing", font=("Segoe UI", 10, "bold"), anchor="w", width=36)
        self.title_lbl.pack(fill="x")
        self.artist_lbl = tk.Label(body, text="", font=("Segoe UI", 9), anchor="w")
        self.artist_lbl.pack(fill="x")
        row = tk.Frame(body)
        row.pack(pady=(6, 0))
        tk.Button(row, text="⏮", font=("Segoe UI Symbol", 12), width=3, command=tool.previous_track).pack(side="left", padx=3)
        self.play_btn = tk.Button(row, text="▶", font=("Segoe UI Symbol", 12), width=3, command=tool.toggle_play)
        self.play_btn.pack(side="left", padx=3)
        tk.Button(row, text="⏭", font=("Segoe UI Symbol", 12), width=3, command=tool.next_track).pack(side="left", padx=3)
        self.pos_var = tk.DoubleVar(value=0)
        self.scale = ttk.Scale(body, from_=0, to=100, variable=self.pos_var, orient="horizontal", length=290)
        self.scale.pack(pady=(8, 0))
        self.dragging = False
        self.scale.bind("<Button-1>", lambda e: setattr(self, "dragging", True))
        self.scale.bind("<ButtonRelease-1>", self.released)
        self.time_lbl = tk.Label(body, text="0:00 / 0:00", font=("Segoe UI", 8))
        self.time_lbl.pack()
        theme.apply_theme_tree(self, tool.pal or PALETTES["dark"])
        self.protocol("WM_DELETE_WINDOW", tool.close_mini)
        try:
            self.update_idletasks()
            x = self.winfo_screenwidth() - self.winfo_reqwidth() - 24
            y = self.winfo_screenheight() - self.winfo_reqheight() - 96
            self.geometry(f"+{max(0, x)}+{max(0, y)}")
        except tk.TclError:
            pass
        self.refresh()

    def released(self, _event=None):
        self.dragging = False
        self.tool.seek_to(self.pos_var.get())

    def refresh(self):
        tool = self.tool
        track = tool.library.tracks.get(tool.now_path or tool.queue.current())
        self.title_lbl.config(text=clip(track["title"], 40) if track else "Nothing playing")
        self.artist_lbl.config(text=clip((track.get("artist") or "") if track else "", 44))
        self.play_btn.config(text="⏸" if tool.player.playing else "▶")
        length = float(track["duration"]) if track else 0.0
        self.scale.configure(to=max(1.0, length))
        if tool.player.frames is not None and not self.dragging:
            pos = tool.player.position()
            self.pos_var.set(pos)
            self.time_lbl.config(text=f"{me.mmss(pos)} / {me.mmss(length)}")
