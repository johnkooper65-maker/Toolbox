"""The "Recorder" tab of Mic tools: record your microphone and edit the sound like in Audacity.

  top        record / stop / play, the time, a level meter, which microphone
  next row   open a sound, project, export, undo / redo, cut / copy / paste, effects, "Change voice"
  middle     the tracks: a waveform each, with a ruler on top and the playhead
  bottom     what is selected, and the loudness

Drag on a track to select a piece, click to place the playhead, Shift+drag to slide a track in time. Right-click for everything,
including "Convert" which sends the track (or the selection) through the voice changer (Autotune, Robot, ...) or an RVC voice.
The engine is recorder_engine.py (it works without a window)."""
import os
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import numpy as np

from toolbox_app import recorder_engine as rec
from toolbox_app import voice_engine as ve
from toolbox_app.core import load_config, log_error, save_config

CONFIG_KEY = "recorder"
HEAD_W, RULER_H, TRACK_H = 168, 26, 104
SOUND_TYPES = [("Sounds and videos", "*.wav *.mp3 *.flac *.ogg *.m4a *.aac *.opus *.wma *.mp4 *.mkv *.webm *.mov"), ("All files", "*.*")]
PROJECT_EXT = ".tbxaud"
COL_SEL, COL_HEAD, COL_CURSOR = "#3b5bdb", "#fa5252", "#ffd43b"
EFFECTS = (("Amplify...", "amplify"), ("Normalize (make as loud as it can be)", "normalize"), ("Normalize...", "normalize_dlg"),
           ("Fade in", "fade_in"), ("Fade out", "fade_out"), ("Fade in / out...", "fade_dlg"),
           ("Compressor (even out the loudness)...", "compress"), ("Equalizer (bass, treble...)...", "eq"),
           ("Reverse", "reverse"), ("Invert", "invert"), ("Noise reduction", "denoise"), ("Change speed...", "speed"),
           ("Shorten long silences", "cut_silence"))
SPEC_H = 64                                    # rows of a spectrogram before it is stretched over the track
# the voices that make sense for a recording come first
VOICE_FIRST = ("Autotune", "Autotune (hard, pop)", "Clean mic (gate + noise reduction)", "Podcast voice", "Deep voice", "High voice",
               "Robot", "Radio", "Telephone", "Chipmunk", "Giant", "Alien", "Demon")


def fmt_time(t, short=False):
    t = max(0.0, float(t))
    m, s = divmod(t, 60.0)
    h, m = divmod(int(m), 60)
    return (f"{h}:{m:02d}:{s:05.2f}" if h else f"{m}:{s:05.2f}")


class RecorderPage(tk.Frame):
    # Tests (and nothing else) change these:
    ask_open = None                  # (page) -> path
    ask_open_project = None
    ask_save_project = None
    ask_export = None                # (page, default name) -> path
    ask_name = None                  # (page, old name) -> new name
    ask_number = None                # (page, title, text, default, low, high) -> float | None
    confirm = None                   # (page, title, text) -> bool
    rvc_provider_factory = None      # () -> a character_engine.Rvc (or a fake)
    rvc_voices_factory = None        # () -> [(name, path)]
    ask_effect = None                # (page, title, fields, note) -> {key: value} | None
    recorder_clipped = 0

    def __init__(self, parent, tool):
        super().__init__(parent)
        self.tool = tool
        self.project = rec.Project()
        self.pal = None
        self.t0 = 0.0                         # time at the left edge of the track area
        self.pps = 90.0                       # pixels per second
        self.y0 = 0                           # pixels scrolled down
        self.cursor = 0.0
        self.sel = None                       # (track, a, b) with a < b
        self.cur_track = 0
        self.recorder = None
        self.player = None
        self.recording = False
        self.playing = False
        self.converting = False
        self.exporting = False
        self.status_text = ""
        self.mic_devices = {}
        self._drag = None
        self._peak_cache = {}
        self.spec_on = False
        self._spec_cache = {}
        self._spec_imgs = []
        self._punch = None
        self._tick_id = None
        self._count = 0
        cfg = load_config().get(CONFIG_KEY)
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.replace_var = tk.BooleanVar(value=bool(self.cfg.get("replace", False)))
        self._build()
        self.bind("<Destroy>", self._destroyed, add="+")
        self._tick_id = self.after(60, self._tick)

    # ------------------------------------------------------------------ building the page
    def _build(self):
        top = tk.Frame(self)
        top.pack(fill="x", padx=8, pady=(8, 2))
        self.rec_btn = tk.Button(top, text="● Record", width=10, command=self.toggle_record)
        self.rec_btn.pack(side="left")
        self.stop_btn = tk.Button(top, text="■ Stop", width=7, command=self.stop_all)
        self.stop_btn.pack(side="left", padx=(6, 0))
        self.play_btn = tk.Button(top, text="▶ Play", width=8, command=self.toggle_play)
        self.play_btn.pack(side="left", padx=(6, 0))
        self.time_lbl = tk.Label(top, text="0:00.00", font=("Consolas", 16, "bold"), width=9)
        self.time_lbl.pack(side="left", padx=(14, 6))
        self.meter = tk.Canvas(top, width=150, height=16, highlightthickness=1)
        self.meter.pack(side="left")
        tk.Label(top, text="Microphone:").pack(side="left", padx=(16, 4))
        self.mic_var = tk.StringVar(value="")
        self.mic_box = ttk.Combobox(top, textvariable=self.mic_var, state="readonly", width=26, values=[])
        self.mic_box.pack(side="left")
        self.mic_box.bind("<<ComboboxSelected>>", lambda e: self._mic_picked())

        bar = tk.Frame(self)
        bar.pack(fill="x", padx=8, pady=(2, 2))
        self.buttons = {}

        def btn(text, cmd, key, pad=(4, 0)):
            b = tk.Button(bar, text=text, command=cmd, padx=6)
            b.pack(side="left", padx=pad)
            self.buttons[key] = b
            return b

        btn("Open sound...", self.open_sound, "open", (0, 0))
        btn("Open project...", self.open_project, "openp")
        btn("Save project", self.save_project, "save")
        btn("Export...", self.export_dialog, "export")
        tk.Label(bar, text="|").pack(side="left", padx=4)
        btn("↶ Undo", self.undo, "undo", (0, 0))
        btn("↷ Redo", self.redo, "redo")
        tk.Label(bar, text="|").pack(side="left", padx=4)
        btn("＋", lambda: self.zoom(1.5), "zin", (0, 0))
        btn("－", lambda: self.zoom(1 / 1.5), "zout")
        btn("Fit", self.zoom_fit, "fit")
        tk.Label(bar, text="|").pack(side="left", padx=4)
        self.spec_btn = btn("Spectrogram", self.toggle_spectrogram, "spec", (0, 0))
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=8, pady=(2, 2))
        btn("Cut", self.cut, "cut", (0, 0))
        btn("Copy", self.copy, "copy")
        btn("Paste", self.paste, "paste")
        btn("Delete", self.delete, "delete")
        btn("Trim", self.trim, "trim")
        btn("Silence", self.silence, "silence")
        tk.Label(bar, text="|").pack(side="left", padx=4)
        btn("● Punch in", self.punch_in, "punch", (0, 0))
        tk.Label(bar, text="|").pack(side="left", padx=4)
        self.fx_btn = tk.Menubutton(bar, text="Effects ▾", relief="raised", padx=6)
        self.fx_btn.pack(side="left")
        self.fx_menu = tk.Menu(self.fx_btn, tearoff=0)
        self.fx_btn.config(menu=self.fx_menu)
        self._fill_effects(self.fx_menu)
        self.voice_btn = tk.Menubutton(bar, text="Change voice ▾", relief="raised", padx=6)
        self.voice_btn.pack(side="left", padx=(4, 0))
        self.voice_menu = tk.Menu(self.voice_btn, tearoff=0, postcommand=lambda: self._fill_convert(self.voice_menu, self.cur_track))
        self.voice_btn.config(menu=self.voice_menu)

        mid = tk.Frame(self)
        mid.pack(fill="x", padx=8, pady=(2, 0))
        self.canvas = tk.Canvas(mid, height=372, highlightthickness=0, cursor="arrow")
        self.vbar = ttk.Scrollbar(mid, orient="vertical", command=self._vscroll)
        self.vbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="x", expand=True)
        self.hbar = ttk.Scrollbar(self, orient="horizontal", command=self._hscroll)
        self.hbar.pack(fill="x", padx=8)
        self.info = tk.Label(self, text="", anchor="w", justify="left", font=("Segoe UI", 9))
        self.info.pack(fill="x", padx=10, pady=(2, 0))
        self.hint = tk.Label(self, anchor="w", justify="left", font=("Segoe UI", 9), wraplength=900,
                             text="Press Record, or open a sound. Drag on a track to select a piece, right-click it to cut, "
                                  "fade or convert it with the voice changer (Autotune!) or an RVC voice. Shift+drag slides a track in time.")
        self.hint.pack(fill="x", padx=10, pady=(0, 6))

        c = self.canvas
        c.bind("<Configure>", lambda e: self.redraw())
        c.bind("<ButtonPress-1>", self._press)
        c.bind("<B1-Motion>", self._motion)
        c.bind("<ButtonRelease-1>", self._release)
        c.bind("<Double-Button-1>", self._double)
        c.bind("<ButtonPress-3>", self._right)
        c.bind("<MouseWheel>", self._wheel)
        c.bind("<Button-4>", lambda e: self._wheel(e, 120))
        c.bind("<Button-5>", lambda e: self._wheel(e, -120))
        for w in (self, c):
            w.bind("<space>", lambda e: self.toggle_play())
            w.bind("<Control-z>", lambda e: self.undo())
            w.bind("<Control-y>", lambda e: self.redo())
            w.bind("<Control-x>", lambda e: self.cut())
            w.bind("<Control-c>", lambda e: self.copy())
            w.bind("<Control-v>", lambda e: self.paste())
            w.bind("<Control-a>", lambda e: self.select_all())
            w.bind("<Control-s>", lambda e: self.save_project())
            w.bind("<Delete>", lambda e: self.delete())
            w.bind("<Home>", lambda e: self.set_cursor(0.0))
            w.bind("<Key-r>", lambda e: self.toggle_record())
        self.refresh_buttons()

    def _fill_effects(self, menu):
        menu.delete(0, "end")
        for label, key in EFFECTS:
            menu.add_command(label=label, command=lambda k=key: self.effect(k))

    # ------------------------------------------------------------------ theme
    def apply_theme(self, pal):
        self.pal = pal
        self.canvas.config(bg=pal["surface"])
        self.meter.config(bg=pal["button"], highlightbackground=pal["border"])
        self.rec_btn.config(bg="#c92a2a", fg="#ffffff", activebackground="#e03131", activeforeground="#ffffff", relief="flat", bd=0)
        self.redraw()

    def _col(self, key, default):
        return self.pal[key] if self.pal else default

    # ------------------------------------------------------------------ devices
    def refresh_devices(self):
        """The microphones of the Mic tools backend (they are looked up by the Soundboard tab in the background)."""
        backend = getattr(self.tool, "backend", None)
        ins = list(getattr(self.tool, "inputs", None) or [])
        if backend is None or not ins:
            return
        names = [d.name for d in ins]
        if list(self.mic_box["values"]) == names:
            return
        self.mic_devices = {d.name: d for d in ins}
        self.mic_box.config(values=names)
        want = self.mic_var.get() if self.mic_var.get() in names else (self.cfg.get("mic") if self.cfg.get("mic") in names else "")
        if not want:
            try:
                d = backend.default_input()
            except Exception:  # noqa: BLE001
                d = None
            want = d.name if d is not None and d.name in names else names[0]
        self.mic_var.set(want)

    def _mic_picked(self):
        self.cfg["mic"] = self.mic_var.get()
        self._save_cfg()

    def _save_cfg(self):
        try:
            save_config({CONFIG_KEY: {"mic": self.cfg.get("mic", ""), "replace": bool(self.replace_var.get())}})
        except Exception:  # noqa: BLE001
            pass

    def _device(self):
        return self.mic_devices.get(self.mic_var.get())

    # ------------------------------------------------------------------ the status line
    def say(self, text, bad=False):
        self.status_text = text
        self.info.config(text=text, fg=("#ff6b6b" if bad else self._col("fg", "black")))

    def refresh_info(self):
        if self.recording:
            return
        p = self.project
        if not p.tracks:
            self.info.config(text=self.status_text or "No sound yet.", fg=self._col("muted", "gray40"))
            return
        if self.sel:
            ti, a, b = self.sel
            st = p.stats(ti, a, b)
            what = f"Selected {fmt_time(a)} to {fmt_time(b)} of \"{p.tracks[ti].name}\" ({b - a:.2f} s)"
        else:
            ti = min(self.cur_track, len(p.tracks) - 1)
            st = p.stats(ti)
            what = f"Track \"{p.tracks[ti].name}\", {st['seconds']:.2f} s long, playhead at {fmt_time(self.cursor)}"
        extra = f"   Loudest: {st['peak_db']:.1f} dB   Average: {st['rms_db']:.1f} dB" + ("   ⚠ it clips (too loud)" if st["clipped"] else "")
        self.info.config(text=(self.status_text + "\n" if self.status_text else "") + what + extra, fg=self._col("fg", "black"))

    def refresh_buttons(self):
        p = self.project
        have = bool(p.tracks)
        busy = self.recording or self.converting or self.exporting
        sel = bool(self.sel)
        state = lambda ok: "normal" if ok and not busy else "disabled"  # noqa: E731
        b = self.buttons
        b["undo"].config(state=state(p.can_undo()))
        b["redo"].config(state=state(p.can_redo()))
        for k in ("cut", "copy", "delete", "trim", "silence"):
            b[k].config(state=state(sel))
        b["paste"].config(state=state(have and p.clipboard is not None))
        b["punch"].config(state=state(sel and have and not self.playing))
        b["spec"].config(state="normal" if have else "disabled")
        b["export"].config(state=state(have))
        b["save"].config(state=state(have))
        b["open"].config(state=state(True))
        b["openp"].config(state=state(True))
        self.fx_btn.config(state=state(have))
        self.voice_btn.config(state=state(have))
        self.play_btn.config(state="normal" if (have and not self.recording) else "disabled", text="⏸ Pause" if self.playing else "▶ Play")
        self.rec_btn.config(text="● Recording" if self.recording else "● Record", state="disabled" if (self.playing or self.converting) else "normal")
        self.stop_btn.config(state="normal" if (self.recording or self.playing) else "disabled")
        self.refresh_info()

    # ------------------------------------------------------------------ coordinates
    def x_of(self, t):
        return HEAD_W + (t - self.t0) * self.pps

    def t_of(self, x):
        return self.t0 + (x - HEAD_W) / self.pps

    def track_at(self, y):
        i = int((y - RULER_H + self.y0) // TRACK_H)
        return i if 0 <= i < len(self.project.tracks) else -1

    def view_seconds(self):
        return max(1.0, (self.canvas.winfo_width() - HEAD_W) / self.pps)

    # ------------------------------------------------------------------ spectrogram
    def toggle_spectrogram(self):
        """Show every track as a spectrogram (pitch up the side, loudness as colour) instead of a waveform."""
        self.spec_on = not self.spec_on
        self.spec_btn.config(relief="sunken" if self.spec_on else "raised")
        self._after_edit("Spectrogram view: low sounds at the bottom, high sounds at the top, louder = brighter." if self.spec_on
                         else "Waveform view.")

    def _spec_pixels(self, i, x0, x1):
        """RGB pixels (SPEC_H rows) of the part of track i that is on screen between x0 and x1."""
        t = self.project.tracks[i]
        lo = max(0, int(round((self.t_of(x0) - t.offset) * rec.RATE)))
        hi = min(len(t.data), int(round((self.t_of(x1) - t.offset) * rec.RATE)))
        if hi - lo < 64:
            return None
        cols = int(max(8, min(1400, x1 - x0)))
        key = (id(t.data), len(t.data), lo, hi, cols)
        got = self._spec_cache.get(key)
        if got is None:
            if len(self._spec_cache) > 24:
                self._spec_cache.clear()
            got = rec.spectrogram_colors(rec.spectrogram(t.data[lo:hi], width=cols, height=SPEC_H, fmax=8000.0))
            self._spec_cache[key] = got
        return got

    def _draw_spectrogram(self, i, x0, x1, y):
        px = self._spec_pixels(i, x0, x1)
        if px is None:
            return
        try:
            from PIL import Image, ImageTk
            im = Image.fromarray(px, "RGB").resize((max(1, int(x1 - x0)), TRACK_H - 6), Image.BILINEAR)
            ph = ImageTk.PhotoImage(im)
        except Exception:                                      # noqa: BLE001 - never lose the page over a picture
            return
        self._spec_imgs.append(ph)
        self.canvas.create_image(x0, y + 3, image=ph, anchor="nw")

    # ------------------------------------------------------------------ drawing
    def _peaks_for(self, i, x0, x1):
        t = self.project.tracks[i]
        lo = int(round((self.t_of(x0) - t.offset) * rec.RATE))
        hi = int(round((self.t_of(x1) - t.offset) * rec.RATE))
        lo, hi = max(lo, 0), min(hi, len(t.data))
        if hi <= lo:
            return None
        bins = max(1, int(x1 - x0))
        key = (id(t.data), len(t.data), lo, hi, bins)
        got = self._peak_cache.get(key)
        if got is None:
            if len(self._peak_cache) > 60:
                self._peak_cache.clear()
            got = rec.peak_pairs(t.data[lo:hi], bins)
            self._peak_cache[key] = got
        return got

    def redraw(self):
        c = self.canvas
        c.delete("all")
        self._spec_imgs = []
        w, h = max(c.winfo_width(), 200), max(c.winfo_height(), 120)
        bg, fg, muted = self._col("surface", "#ffffff"), self._col("fg", "#000000"), self._col("muted", "#777777")
        border, btn = self._col("border", "#999999"), self._col("button", "#dddddd")
        c.create_rectangle(0, 0, w, RULER_H, fill=btn, outline="")
        # ruler
        span = self.view_seconds()
        step = next((s for s in (0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800, 3600) if s * self.pps >= 70), 3600)
        t = (int(self.t0 / step)) * step
        while t <= self.t0 + span + step:
            x = self.x_of(t)
            if x >= HEAD_W:
                c.create_line(x, RULER_H - 8, x, RULER_H, fill=muted)
                c.create_text(x + 3, RULER_H - 13, text=fmt_time(t), anchor="w", fill=muted, font=("Segoe UI", 8))
                c.create_line(x, RULER_H, x, h, fill=border, dash=(1, 5))
            t += step
        # tracks
        p = self.project
        if not p.tracks:
            c.create_text((w + HEAD_W) / 2, h / 2, text="Press ● Record, or \"Open sound...\"", fill=muted, font=("Segoe UI", 14))
        solo = any(tr.solo for tr in p.tracks)
        for i, tr in enumerate(p.tracks):
            y = RULER_H + i * TRACK_H - self.y0
            if y + TRACK_H < RULER_H or y > h:
                continue
            mid = y + TRACK_H / 2
            c.create_line(HEAD_W, y + TRACK_H - 1, w, y + TRACK_H - 1, fill=border)
            muted_now = tr.mute or (solo and not tr.solo)
            # waveform
            x0, x1 = max(HEAD_W, self.x_of(tr.offset)), min(w, self.x_of(tr.end))
            if x1 > x0:
                c.create_rectangle(x0, y + 2, x1, y + TRACK_H - 3, fill=bg, outline=tr.color if not muted_now else border)
                pk = None if self.spec_on else self._peaks_for(i, x0, x1)
                if self.spec_on:
                    self._draw_spectrogram(i, x0, x1, y)
                if pk is not None:
                    half = TRACK_H / 2 - 8
                    col = border if muted_now else tr.color
                    gain = tr.gain
                    for k in range(len(pk)):
                        lo_v, hi_v = pk[k]
                        yl, yh = mid - min(1.0, hi_v * gain) * half, mid - max(-1.0, lo_v * gain) * half
                        if yh - yl < 1:
                            yh = yl + 1
                        c.create_line(x0 + k, yl, x0 + k, yh, fill=col)
                if not self.spec_on:
                    c.create_line(x0, mid, x1, mid, fill=border)
            # the header
            c.create_rectangle(0, y, HEAD_W - 1, y + TRACK_H - 1, fill=btn if i != self.cur_track else self._col("select", "#cde"), outline=border)
            c.create_rectangle(0, y, 6, y + TRACK_H - 1, fill=tr.color, outline="")
            c.create_text(14, y + 12, text=tr.name, anchor="w", fill=fg, font=("Segoe UI", 9, "bold"), width=HEAD_W - 20)
            for k, (lab, on) in enumerate((("Mute", tr.mute), ("Solo", tr.solo))):
                bx = 14 + k * 54
                c.create_rectangle(bx, y + 32, bx + 48, y + 52, fill=(tr.color if on else bg), outline=border, tags=("hbtn", f"{lab.lower()}{i}"))
                c.create_text(bx + 24, y + 42, text=lab, fill=("#000000" if on else fg), font=("Segoe UI", 8), tags=("hbtn", f"{lab.lower()}{i}"))
            c.create_text(14, y + 64, text="Volume", anchor="w", fill=muted, font=("Segoe UI", 8))
            c.create_rectangle(14, y + 78, 14 + 130, y + 84, fill=bg, outline=border, tags=("gain", f"gain{i}"))
            gx = 14 + 130 * min(tr.gain, 2.0) / 2.0
            c.create_rectangle(14, y + 78, gx, y + 84, fill=tr.color, outline="", tags=("gain", f"gain{i}"))
            c.create_text(14, y + 94, text=f"{tr.gain * 100:.0f}%", anchor="w", fill=muted, font=("Segoe UI", 8))
        # the selection, the cursor, the playhead
        if self.sel:
            ti, a, b = self.sel
            y = RULER_H + ti * TRACK_H - self.y0
            xa, xb = max(HEAD_W, self.x_of(a)), min(w, self.x_of(b))
            if xb > xa:
                c.create_rectangle(xa, y + 2, xb, y + TRACK_H - 3, fill=COL_SEL, outline="#91a7ff", stipple="gray50", tags="sel")
        if self.recording:
            c.create_text(w - 12, RULER_H + 12, text="● RECORDING", anchor="e", fill="#ff6b6b", font=("Segoe UI", 11, "bold"))
        c.create_rectangle(0, 0, HEAD_W, RULER_H, fill=btn, outline=border)
        c.create_text(10, RULER_H / 2, text="Tracks", anchor="w", fill=muted, font=("Segoe UI", 9))
        self.draw_head()
        self._set_scrollbars()

    def draw_head(self):
        c = self.canvas
        c.delete("head")
        t = self.cursor
        x = self.x_of(t)
        h = max(c.winfo_height(), 120)
        if HEAD_W <= x <= c.winfo_width():
            c.create_line(x, 0, x, h, fill=(COL_HEAD if (self.playing or self.recording) else COL_CURSOR), width=2, tags="head")
            c.create_polygon(x - 6, 0, x + 6, 0, x, 10, fill=COL_HEAD, outline="", tags="head")

    def _set_scrollbars(self):
        total = max(self.project.length() + 2.0, self.view_seconds())
        lo = self.t0 / total
        hi = min(1.0, (self.t0 + self.view_seconds()) / total)
        self.hbar.set(lo, hi)
        n = len(self.project.tracks)
        full = max(1, n * TRACK_H)
        view = max(1, self.canvas.winfo_height() - RULER_H)
        self.vbar.set(self.y0 / full, min(1.0, (self.y0 + view) / full))

    def _hscroll(self, *args):
        total = max(self.project.length() + 2.0, self.view_seconds())
        if args[0] == "moveto":
            self.t0 = max(0.0, float(args[1]) * total)
        elif args[0] == "scroll":
            self.t0 = max(0.0, self.t0 + int(args[1]) * self.view_seconds() * (0.9 if args[2] == "pages" else 0.1))
        self.redraw()

    def _vscroll(self, *args):
        full = max(1, len(self.project.tracks) * TRACK_H)
        view = max(1, self.canvas.winfo_height() - RULER_H)
        limit = max(0, full - view)
        if args[0] == "moveto":
            self.y0 = int(min(limit, max(0, float(args[1]) * full)))
        elif args[0] == "scroll":
            self.y0 = int(min(limit, max(0, self.y0 + int(args[1]) * TRACK_H * (1 if args[2] == "units" else 3))))
        self.redraw()

    def _wheel(self, e, delta=None):
        d = delta if delta is not None else e.delta
        if e.state & 0x4:                                   # Ctrl + wheel zooms around the pointer
            at = self.t_of(e.x)
            self.zoom(1.25 if d > 0 else 0.8, around=at, x=e.x)
        elif e.state & 0x1:
            self.t0 = max(0.0, self.t0 - d / 120 * self.view_seconds() * 0.15)
            self.redraw()
        else:
            full = len(self.project.tracks) * TRACK_H
            view = self.canvas.winfo_height() - RULER_H
            self.y0 = int(min(max(0, full - view), max(0, self.y0 - d / 120 * TRACK_H)))
            self.redraw()

    def zoom(self, factor, around=None, x=None):
        old = self.pps
        self.pps = min(4000.0, max(2.0, self.pps * factor))
        if around is not None and x is not None:
            self.t0 = max(0.0, around - (x - HEAD_W) / self.pps)
        else:
            centre = self.t0 + (self.canvas.winfo_width() - HEAD_W) / old / 2
            self.t0 = max(0.0, centre - (self.canvas.winfo_width() - HEAD_W) / self.pps / 2)
        self.redraw()

    def zoom_fit(self):
        length = max(self.project.length(), 1.0)
        self.pps = min(4000.0, max(2.0, (self.canvas.winfo_width() - HEAD_W - 20) / length))
        self.t0 = 0.0
        self.redraw()

    # ------------------------------------------------------------------ the mouse
    def set_cursor(self, t, redraw=True):
        self.cursor = max(0.0, t)
        self.time_lbl.config(text=fmt_time(self.cursor))
        if redraw:
            self.draw_head()
            self.refresh_info()

    def _hit_header(self, x, y):
        """Which header control is under the point: ("mute"|"solo"|"gain", i, value) or None."""
        i = self.track_at(y)
        if i < 0 or x >= HEAD_W:
            return None
        ty = y - (RULER_H + i * TRACK_H - self.y0)
        for k, name in enumerate(("mute", "solo")):
            bx = 14 + k * 54
            if bx <= x <= bx + 48 and 32 <= ty <= 52:
                return (name, i, None)
        if 12 <= x <= 146 and 74 <= ty <= 88:
            return ("gain", i, min(2.0, max(0.0, (x - 14) / 130 * 2.0)))
        return ("track", i, None)

    def _press(self, e):
        self.canvas.focus_set()
        if self.recording or self.converting:
            return
        if e.y < RULER_H and e.x >= HEAD_W:                 # the ruler: place the playhead
            self.set_cursor(self.t_of(e.x))
            self.sel = None
            self.refresh_buttons()
            self.redraw()
            return
        hit = self._hit_header(e.x, e.y)
        if hit:
            kind, i, val = hit
            self.cur_track = i
            if kind == "mute":
                self.project.set_track(i, mute=not self.project.tracks[i].mute)
            elif kind == "solo":
                self.project.set_track(i, solo=not self.project.tracks[i].solo)
            elif kind == "gain":
                self.project.set_track(i, gain=val)
                self._drag = ("gain", i)
            self.redraw()
            self.refresh_buttons()
            return
        i = self.track_at(e.y)
        if i < 0 or e.x < HEAD_W:
            return
        self.cur_track = i
        t = self.t_of(e.x)
        if e.state & 0x1:                                   # Shift: slide this track
            self._drag = ("shift", i, t, self.project.tracks[i].offset, False)
        else:
            self._drag = ("select", i, t)
            self.sel = None
            self.set_cursor(t, redraw=False)
        self.redraw()
        self.refresh_buttons()

    def _motion(self, e):
        d = self._drag
        if not d:
            return
        if d[0] == "gain":
            self.project.set_track(d[1], gain=min(2.0, max(0.0, (e.x - 14) / 130 * 2.0)))
            self.redraw()
        elif d[0] == "select":
            t = max(0.0, self.t_of(e.x))
            a, b = min(d[2], t), max(d[2], t)
            self.sel = (d[1], a, b) if b - a > 0.005 else None
            if e.x > self.canvas.winfo_width() - 20:            # at the edges the view follows the mouse
                self.t0 += 0.2 * self.view_seconds() * 0.1
            elif e.x < HEAD_W + 20 and self.t0 > 0:
                self.t0 = max(0.0, self.t0 - 0.2 * self.view_seconds() * 0.1)
            self.set_cursor(a if self.sel else d[2], redraw=False)
            self.redraw()
        elif d[0] == "shift":
            t = self.t_of(e.x)
            new = max(0.0, d[3] + (t - d[2]))
            if abs(new - self.project.tracks[d[1]].offset) > 1e-6:
                if not d[4]:
                    self.project.checkpoint()
                    self._drag = d = (d[0], d[1], d[2], d[3], True)
                self.project.tracks[d[1]].offset = new
                self.redraw()

    def _release(self, e):
        d, self._drag = self._drag, None
        if d and d[0] in ("gain",):
            self.project.dirty = True
        self.refresh_buttons()

    def _double(self, e):
        if e.x < HEAD_W:                                    # a quick second click on a header button is a click, not a double click
            self._press(e)
            return
        i = self.track_at(e.y)
        if i >= 0:
            self.cur_track = i
            self.select_all()

    def _right(self, e):
        if self.recording or self.converting:
            return
        i = self.track_at(e.y)
        if i < 0:
            return
        t = self.t_of(e.x)
        if e.x >= HEAD_W and not (self.sel and self.sel[0] == i and self.sel[1] <= t <= self.sel[2]):
            self.sel = None
            self.set_cursor(t, redraw=False)
        self.cur_track = i
        self.redraw()
        self.refresh_buttons()
        m = self.build_menu(i)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def select_all(self):
        if not self.project.tracks:
            return
        i = min(self.cur_track, len(self.project.tracks) - 1)
        t = self.project.tracks[i]
        if t.duration > 0:
            self.sel = (i, t.offset, t.end)
            self.redraw()
            self.refresh_buttons()

    # ------------------------------------------------------------------ the right-click menu
    def build_menu(self, i):
        m = tk.Menu(self, tearoff=0)
        sel = bool(self.sel and self.sel[0] == i)
        what = "selection" if sel else "whole track"
        st = "normal" if sel else "disabled"
        m.add_command(label="Cut", command=self.cut, state=st)
        m.add_command(label="Copy", command=self.copy, state=st)
        m.add_command(label="Paste", command=self.paste, state="normal" if self.project.clipboard is not None else "disabled")
        m.add_command(label="Delete", command=self.delete, state=st)
        m.add_command(label="Keep only the selection (trim)", command=self.trim, state=st)
        m.add_command(label="Make the selection silent", command=self.silence, state=st)
        m.add_command(label="Split here", command=self.split_here)
        m.add_separator()
        conv = tk.Menu(m, tearoff=0)
        self._fill_convert(conv, i)
        m.add_cascade(label=f"Convert the {what}", menu=conv)
        fx = tk.Menu(m, tearoff=0)
        self._fill_effects(fx)
        m.add_cascade(label=f"Effects on the {what}", menu=fx)
        m.add_separator()
        m.add_command(label="Rename track...", command=lambda: self.rename_track(i))
        m.add_command(label="Duplicate track", command=lambda: self.duplicate_track(i))
        m.add_command(label="Export this track...", command=lambda: self.export_dialog(track=i))
        m.add_command(label="Remove track", command=lambda: self.remove_track(i))
        return m

    def _fill_convert(self, menu, i):
        """Voice changer presets and RVC voices, as a menu that converts track i (or the selection)."""
        menu.delete(0, "end")
        menu.add_checkbutton(label="Replace the original (instead of a new track)", variable=self.replace_var, command=self._save_cfg)
        menu.add_separator()
        menu.add_command(label="With the voice changer:", state="disabled")
        names = [n for n in VOICE_FIRST if n in ve.VOICE_PRESETS] + sorted(n for n in ve.VOICE_PRESETS if n not in VOICE_FIRST and n != "Normal (no change)")
        main = tk.Menu(menu, tearoff=0)
        for n in names[:len(VOICE_FIRST)]:
            main.add_command(label=n, command=lambda n=n: self.convert_voice(i, n))
        more = tk.Menu(main, tearoff=0)
        for n in names[len(VOICE_FIRST):]:
            more.add_command(label=n, command=lambda n=n: self.convert_voice(i, n))
        main.add_separator()
        main.add_cascade(label="More voices", menu=more)
        menu.add_cascade(label="Voice changer", menu=main)
        menu.add_command(label="Autotune now", command=lambda: self.convert_voice(i, "Autotune"))
        menu.add_separator()
        rv = tk.Menu(menu, tearoff=0)
        voices = self.rvc_voices()
        if voices:
            for name, path in voices[:60]:
                rv.add_command(label=name, command=lambda p=path, n=name: self.convert_rvc(i, p, n))
        else:
            rv.add_command(label="No RVC voices yet (see Voice changer > Character voices)", state="disabled")
        menu.add_cascade(label="With an RVC voice", menu=rv)

    def rvc_voices(self):
        fn = type(self).rvc_voices_factory
        if fn:
            return list(fn())
        try:
            from toolbox_app import rvc_setup
            root = rvc_setup.voices_dir()
            return [(p.stem, str(p)) for p in sorted(Path(root).rglob("*.pth"))] if Path(root).is_dir() else []
        except Exception:  # noqa: BLE001
            return []

    # ------------------------------------------------------------------ editing
    def _after_edit(self, msg=None, keep_sel=True):
        self._peak_cache.clear()
        self._spec_cache.clear()
        if not keep_sel:
            self.sel = None
        if self.sel and (self.sel[0] >= len(self.project.tracks)):
            self.sel = None
        self.cur_track = min(self.cur_track, max(0, len(self.project.tracks) - 1))
        if msg:
            self.status_text = msg
        self.redraw()
        self.refresh_buttons()

    def _need_sel(self):
        if not self.sel:
            self.say("Select a piece first: drag on a track.", True)
            return False
        return True

    def cut(self):
        if self.recording or not self._need_sel():
            return
        ti, a, b = self.sel
        if self.project.cut(ti, a, b):
            self.set_cursor(a, redraw=False)
            self._after_edit("Cut. Paste it with Ctrl+V.", keep_sel=False)

    def copy(self):
        if self.recording or not self._need_sel():
            return
        ti, a, b = self.sel
        if self.project.copy(ti, a, b):
            self._after_edit("Copied.")

    def paste(self):
        if self.recording or not self.project.tracks:
            return
        if self.project.clipboard is None:
            self.say("Nothing is copied yet.", True)
            return
        i = min(self.cur_track, len(self.project.tracks) - 1)
        at = self.sel[1] if self.sel else self.cursor
        if self.project.paste(i, at):
            self.set_cursor(at + len(self.project.clipboard) / rec.RATE, redraw=False)
            self._after_edit("Pasted.", keep_sel=False)

    def delete(self):
        if self.recording or not self._need_sel():
            return
        ti, a, b = self.sel
        if self.project.delete(ti, a, b):
            self.set_cursor(a, redraw=False)
            self._after_edit("Deleted.", keep_sel=False)

    def trim(self):
        if not self._need_sel():
            return
        ti, a, b = self.sel
        if self.project.trim_to(ti, a, b):
            self._after_edit("Kept only the selection.", keep_sel=False)

    def silence(self):
        if not self._need_sel():
            return
        ti, a, b = self.sel
        if self.project.silence(ti, a, b):
            self._after_edit("The selection is silent now.")

    def split_here(self):
        if not self.project.tracks:
            return
        i = min(self.cur_track, len(self.project.tracks) - 1)
        if self.project.split(i, self.cursor) >= 0:
            self._after_edit("Split the track in two.", keep_sel=False)
        else:
            self.say("Place the playhead inside the track first (click on it).", True)

    def rename_track(self, i):
        fn = type(self).ask_name
        name = fn(self, self.project.tracks[i].name) if fn else simpledialog.askstring("Rename track", "New name:", initialvalue=self.project.tracks[i].name, parent=self)
        if name:
            self.project.rename_track(i, name)
            self._after_edit()

    def duplicate_track(self, i):
        self.project.duplicate_track(i)
        self._after_edit("Duplicated.")

    def remove_track(self, i):
        if self.project.remove_track(i):
            self.sel = None
            self._after_edit("Track removed.")

    def undo(self):
        if self.recording or self.converting:
            return
        if self.project.undo():
            self.sel = None
            self._after_edit("Undone.")

    def redo(self):
        if self.recording or self.converting:
            return
        if self.project.redo():
            self.sel = None
            self._after_edit("Redone.")

    def _target(self, i=None):
        """(track, a, b) an effect works on: the selection, or the whole track."""
        if self.sel:
            return self.sel
        i = min(self.cur_track if i is None else i, len(self.project.tracks) - 1)
        return (i, None, None)

    def _number(self, title, text, default, low, high):
        fn = type(self).ask_number
        if fn:
            return fn(self, title, text, default, low, high)
        return simpledialog.askfloat(title, text, initialvalue=default, minvalue=low, maxvalue=high, parent=self)

    def effect(self, key):
        if not self.project.tracks or self.recording or self.converting:
            return
        ti, a, b = self._target()
        p = self.project
        done = 0
        if key == "amplify":
            v = self._number("Amplify", "Change the volume by (dB, + louder, - quieter):", 6.0, -40.0, 40.0)
            if v is None:
                return
            done = p.amplify(ti, a, b, v)
        elif key == "normalize":
            done = p.normalize(ti, a, b, -1.0)
        elif key == "normalize_dlg":
            got = self._ask_effect("Normalize", [("peak", "Loudest peak ends at (dB)", "float", -1.0, -24.0, 0.0),
                                                 ("dc", "Remove any steady hum offset (DC)", "bool", True, None, None)],
                                   "Makes the loudest moment of the selection (or the track) exactly this loud.")
            if got is None:
                return
            done = p.normalize(ti, a, b, got["peak"], got["dc"])
        elif key == "fade_dlg":
            got = self._ask_effect("Fade in / out", [("fin", "Fade in over (seconds, 0 = none)", "float", 1.0, 0.0, 30.0),
                                                     ("fout", "Fade out over (seconds, 0 = none)", "float", 1.0, 0.0, 30.0),
                                                     ("curve", "Shape", "choice", "smooth", rec.FADE_CURVES, None)],
                                   "Fades the start and the end of the selection (or of the whole track).")
            if got is None:
                return
            if got["fin"] > 0:
                done += p.fade_in(ti, a, b, got["fin"], got["curve"])
            if got["fout"] > 0:
                done += p.fade_out(ti, a, b, got["fout"], got["curve"])
        elif key == "compress":
            got = self._ask_effect("Compressor", [("threshold", "Turn sound down above (dB)", "float", -18.0, -50.0, -2.0),
                                                  ("ratio", "How much (ratio, 3 = 3:1)", "float", 3.0, 1.0, 20.0),
                                                  ("attack", "Reacts in (ms)", "float", 10.0, 1.0, 100.0),
                                                  ("release", "Lets go in (ms)", "float", 120.0, 20.0, 1000.0),
                                                  ("auto", "Make it as loud as before afterwards", "bool", True, None, None),
                                                  ("makeup", "... or lift by (dB) when that is off", "float", 0.0, 0.0, 24.0)],
                                   "Evens out the loudness: loud parts come down so quiet parts can come up. Good for a talking voice.")
            if got is None:
                return
            done = p.compress(ti, a, b, got["threshold"], got["ratio"], got["attack"], got["release"], None if got["auto"] else got["makeup"])
        elif key == "eq":
            fields = [(f"g{k}", f"{name} ({int(hz)} Hz)  dB", "float", 0.0, -12.0, 12.0) for k, (name, hz) in enumerate(rec.EQ_BANDS)]
            got = self._ask_effect("Equalizer", [("preset", "Start from", "choice", "Flat", {k: k for k in rec.EQ_PRESETS}, None)] + fields,
                                   "Turn the bass, the middle and the treble up or down.")
            if got is None:
                return
            gains = [got[f"g{k}"] for k in range(len(rec.EQ_BANDS))]
            done = p.equalize(ti, a, b, gains)
        elif key == "fade_in":
            done = p.fade_in(ti, a, b)
        elif key == "fade_out":
            done = p.fade_out(ti, a, b)
        elif key == "reverse":
            done = p.reverse(ti, a, b)
        elif key == "invert":
            done = p.invert(ti, a, b)
        elif key == "denoise":
            done = p.remove_noise(ti, a, b, 70.0)
        elif key == "speed":
            v = self._number("Change speed", "Speed (1 = normal, 2 = twice as fast and a higher pitch, 0.5 = half):", 1.5, 0.25, 4.0)
            if v is None:
                return
            done = p.change_speed(ti, a, b, v)
            self.sel = None
        elif key == "cut_silence":
            removed = p.cut_silence(ti)
            self._after_edit(f"Shortened the pauses: {removed:.1f} s removed." if removed else "No long pauses found.")
            return
        self._after_edit("Done." if done else "Nothing to change there.")

    def _ask_effect(self, title, fields, note=""):
        """A small window with sliders / choices / ticks for an effect. fields: (key, label, "float"|"choice"|"bool", default, low, high)
        (for "choice": low is the {value: label} dict). Returns {key: value} or None when cancelled. Tests replace `ask_effect`."""
        fn = type(self).ask_effect
        if fn:
            return fn(self, title, fields, note)
        dlg = tk.Toplevel(self)
        dlg.title(title)
        dlg.transient(self.winfo_toplevel())
        dlg.resizable(False, False)
        if self.pal:
            dlg.configure(bg=self.pal["bg"])
        if note:
            tk.Label(dlg, text=note, wraplength=380, justify="left").pack(anchor="w", padx=12, pady=(10, 4))
        vars_, result = {}, {}
        body = tk.Frame(dlg)
        body.pack(fill="x", padx=12, pady=4)
        for key, label, kind, default, low, high in fields:
            row = tk.Frame(body)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=label, width=34, anchor="w").pack(side="left")
            if kind == "float":
                v = tk.DoubleVar(value=default)
                tk.Scale(row, from_=low, to=high, orient="horizontal", resolution=0.5 if (high - low) > 12 else 0.1, length=170, variable=v).pack(side="left")
            elif kind == "bool":
                v = tk.BooleanVar(value=default)
                tk.Checkbutton(row, variable=v).pack(side="left")
            else:
                v = tk.StringVar(value=low[default])
                ttk.Combobox(row, state="readonly", width=24, values=list(low.values()), textvariable=v).pack(side="left")
            vars_[key] = (v, kind, low)
        if any(k == "preset" for k, *_ in fields):                       # the equaliser's presets move the sliders
            pv = vars_["preset"][0]

            def preset_picked(*_a):
                name = pv.get()
                for k, g in enumerate(rec.EQ_PRESETS.get(name, ())):
                    if f"g{k}" in vars_:
                        vars_[f"g{k}"][0].set(g)
            pv.trace_add("write", preset_picked)
        done = {"ok": False}

        def ok():
            done["ok"] = True
            dlg.destroy()
        row = tk.Frame(dlg)
        row.pack(fill="x", padx=12, pady=(6, 10))
        tk.Button(row, text="Apply", width=10, command=ok).pack(side="right")
        tk.Button(row, text="Cancel", width=10, command=dlg.destroy).pack(side="right", padx=6)
        dlg.bind("<Return>", lambda e: ok())
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.grab_set()
        self.wait_window(dlg)
        if not done["ok"]:
            return None
        for key, (v, kind, low) in vars_.items():
            val = v.get()
            if kind == "choice":
                val = next((k for k, lab in low.items() if lab == val), next(iter(low)))
            result[key] = val
        return result

    # ------------------------------------------------------------------ punch-in recording
    PRE_ROLL = 2.0

    def punch_in(self):
        """Re-record just the selected piece: you hear the two seconds before it (so you come in at the right moment), then the
        microphone records over the selection and it stops by itself at its end. The new take replaces the old piece; Undo brings
        the old one back."""
        if self.recording or self.playing or self.converting:
            return
        if not self.project.tracks or not self._need_sel():
            return
        ti, a, b = self.sel
        backend = getattr(self.tool, "backend", None)
        self.refresh_devices()
        dev = self._device()
        if backend is None or dev is None:
            self.say(getattr(self.tool, "problem", "") or "No microphone was found. Plug one in, then press \"Refresh the lists\" on the Soundboard tab.", True)
            return
        try:
            r = rec.Recorder(backend, dev)
            r.start()
        except rec.RecorderError as e:
            self.say(str(e), True)
            return
        start = max(0.0, a - self.PRE_ROLL)
        s0 = r.seconds
        heard = False
        if a - start > 0.05:                                              # the lead-in plays; the old sound of the selection does not
            others = self.project.mixdown(start, a)
            _backend, out = self._output()
            if out is not None and len(others):
                try:
                    self.player = rec.Player(backend, out)
                    self.player.on_end = None
                    heard = bool(self.player.play(others, 0.0))
                    self.player.start_at = start
                    s0 = r.seconds
                except Exception:                                         # noqa: BLE001 - without the lead-in the punch still works
                    self.player = None
        self.recorder = r
        self.recording = True
        self._punch = {"ti": ti, "a": a, "b": b, "start": start, "s0": s0, "heard": heard}
        self._rec_at = a
        self.set_cursor(start, redraw=False)
        self.say("Punch in: " + ("listen to the lead-in, " if heard else "") + f"start talking at {fmt_time(a)}. It stops by itself at {fmt_time(b)}.")
        self.refresh_buttons()
        self.redraw()

    def _punch_tick(self, r):
        """While punching: the playhead follows, and the recording ends by itself at the end of the selection."""
        info = self._punch
        t = info["start"] + max(0.0, r.seconds - info["s0"])
        self.cursor = min(t, info["b"])
        if t >= info["b"] + 0.05:
            self.stop_all()

    def _finish_punch(self, data):
        info, self._punch = self._punch, None
        pl, self.player = self.player, None
        if pl is not None:
            pl.stop()
        self.playing = False
        lo = int(round((info["s0"] + (info["a"] - info["start"])) * rec.RATE))
        n = int(round((info["b"] - info["a"]) * rec.RATE))
        take = data[lo:lo + n]
        if len(take) < rec.RATE // 20:
            self.say("Nothing was recorded for the selection, so it is unchanged.", True)
            return
        end = info["a"] + len(take) / rec.RATE
        self.project.punch_in(info["ti"], info["a"], end, take)
        self.sel = (info["ti"], info["a"], max(end, info["b"]) if len(take) >= n else end)
        self.set_cursor(info["a"], redraw=False)
        msg = "Punched in: the selection was re-recorded." if len(take) >= n else f"Punched in {len(take) / rec.RATE:.1f} s (you stopped early; the rest is unchanged)."
        if self.recorder_clipped:
            msg += " It was too loud in places: lower the microphone volume and punch in again."
        self._after_edit(msg)

    # ------------------------------------------------------------------ converting (voice changer / RVC)
    def convert_voice(self, i, preset):
        """Send track i (or the selection) through a voice changer preset, in the background."""
        if self.converting or self.recording or not self.project.tracks:
            return
        ti, a, b = self._target(i)
        tr = self.project.tracks[ti]
        lo, hi = self.project._span(ti, a, b)
        if hi - lo <= 0:
            self.say("That track is empty.", True)
            return
        spec = ve.preset_spec(preset)
        data = tr.data[lo:hi].copy()
        self._start_convert(f"Changing the voice to \"{preset}\"...", ti, a, b, preset, lambda: self._run_chain(data, spec))

    @staticmethod
    def _run_chain(data, spec):
        chain = ve.VoiceChain(spec)
        delay = int(chain.latency_ms() * rec.RATE / 1000.0) if chain.active() else 0
        padded = np.concatenate((data, np.zeros(delay + int(rec.RATE * 0.25), dtype=np.float32)))
        out = chain.process_all(padded)[delay:delay + len(data)]
        return out if len(out) >= len(data) else np.concatenate((out, np.zeros(len(data) - len(out), dtype=np.float32)))

    def convert_rvc(self, i, voice_path, name):
        if self.converting or self.recording or not self.project.tracks:
            return
        ti, a, b = self._target(i)
        tr = self.project.tracks[ti]
        lo, hi = self.project._span(ti, a, b)
        if hi - lo < rec.RATE // 5:
            self.say("That piece is too short to convert (pick at least a second).", True)
            return
        data = tr.data[lo:hi].copy()
        fn = type(self).rvc_provider_factory
        prov = fn() if fn else None
        self._start_convert(f"Converting with the RVC voice \"{name}\" (this can take a while)...", ti, a, b, name,
                            lambda: rec.rvc_convert(data, voice_path, prov))

    def _start_convert(self, text, ti, a, b, label, work):
        self.converting = True
        self.say(text)
        self.refresh_buttons()
        replace = bool(self.replace_var.get())

        def done(result, err):
            self.converting = False
            if not self.winfo_exists():
                return
            if err is not None:
                self._after_edit()
                self.say(str(err) if isinstance(err, rec.RecorderError) else f"The conversion failed: {err}", True)
                if not isinstance(err, rec.RecorderError):
                    log_error("recorder convert", err)
                return
            if ti >= len(self.project.tracks):
                self._after_edit()
                return
            if replace:
                self.project.replace_with(ti, a, b, result)
                msg = f"Done: changed with \"{label}\". Undo (Ctrl+Z) brings the old sound back."
            else:
                j = self.project.add_converted(ti, a, b, result, label)
                self.cur_track = j
                msg = (f"Done: the new version is on its own track (\"{self.project.tracks[j].name}\"), and the old sound is muted so you "
                       f"only hear the new one. Press Play. Undo (Ctrl+Z) takes it all back.")
            self.sel = None
            self._after_edit(msg)
        self.tool.background(work, done)

    # ------------------------------------------------------------------ recording
    def toggle_record(self):
        if self.recording:
            self.stop_all()
            return
        if self.playing or self.converting:
            return
        backend = getattr(self.tool, "backend", None)
        self.refresh_devices()
        dev = self._device()
        if backend is None or dev is None:
            problem = getattr(self.tool, "problem", "") or "No microphone was found. Plug one in, then press \"Refresh the lists\" on the Soundboard tab."
            self.say(problem, True)
            return
        try:
            r = rec.Recorder(backend, dev)
            r.start()
        except rec.RecorderError as e:
            self.say(str(e), True)
            return
        self.recorder = r
        self.recording = True
        self._rec_at = self.cursor if self.project.tracks else 0.0
        self.status_text = ""
        self.say("Recording... press Stop when you're done.")
        self.refresh_buttons()
        self.redraw()

    def stop_all(self):
        if self.recording:
            r, self.recorder = self.recorder, None
            self.recording = False
            data = r.stop() if r is not None else np.zeros(0, dtype=np.float32)
            if self._punch is not None:
                self.recorder_clipped = r.clipped if r is not None else 0
                self._finish_punch(data)
                self.refresh_buttons()
                self.redraw()
                return
            if len(data) < rec.RATE // 20:
                self.status_text = ""
                self.say("Nothing was recorded. Check that the right microphone is picked and not muted.", True)
            else:
                self._count += 1
                j = self.project.add_track(f"Recording {self._count}", data, self._rec_at)
                self.cur_track = j
                self.sel = None
                self.set_cursor(self._rec_at, redraw=False)
                msg = f"Recorded {len(data) / rec.RATE:.1f} seconds."
                if r is not None and r.clipped:
                    msg += " It was too loud in places (clipped): lower your microphone volume and record again, or use Effects > Normalize."
                self._after_edit(msg)
                self.zoom_fit() if self.project.length() * self.pps > self.canvas.winfo_width() - HEAD_W else None
            self.refresh_buttons()
            self.redraw()
        if self.playing:
            self.stop_play()

    # ------------------------------------------------------------------ playing
    def _output(self):
        backend = getattr(self.tool, "backend", None)
        if backend is None:
            return None, None
        try:
            return backend, backend.default_output()
        except Exception:  # noqa: BLE001
            return backend, None

    def toggle_play(self):
        if self.recording or not self.project.tracks:
            return
        if self.playing:
            self.stop_play(keep_position=True)
            return
        backend, out = self._output()
        if backend is None or out is None:
            self.say(getattr(self.tool, "problem", "") or "No output device was found to play on.", True)
            return
        if self.sel:
            _, a, b = self.sel
            start, mix = a, self.project.mixdown(a, b)
            pos = 0.0
        else:
            start = self.cursor if self.cursor < self.project.length() - 0.05 else 0.0
            mix = self.project.mixdown(0.0)
            pos = start
        peak = float(np.abs(mix).max()) if len(mix) else 0.0
        if peak > 1.0:
            mix = mix / peak
        self.player = rec.Player(backend, out)
        self.player.on_end = None
        if self.player.play(mix, pos):
            self.playing = True
            self.player.start_at = start
            self.status_text = ""
            self.refresh_buttons()

    def stop_play(self, keep_position=False):
        pl, self.player = self.player, None
        if pl is not None:
            pos = pl.position
            pl.stop()
            if keep_position:
                self.set_cursor(pos, redraw=False)
        self.playing = False
        self.refresh_buttons()
        self.draw_head()

    # ------------------------------------------------------------------ the clock
    def _tick(self):
        self._tick_id = None
        if not self.winfo_exists():
            return
        try:
            if self.recording and self.recorder is not None:
                r = self.recorder
                self.time_lbl.config(text=fmt_time(r.seconds))
                self._meter(r.level)
                if self._punch is not None:
                    self._punch_tick(r)
                    if self.recording:
                        self.draw_head()
                if r.silent_for() > 3.0 and r.seconds < 1.0:
                    self.say("Recording, but no sound is arriving. Is this the right microphone, and is it unmuted?", True)
                elif r.seconds > 0.5 and r.peak < 0.002 and r.seconds > 4:
                    self.say("Recording, but it's completely silent. Check the microphone.", True)
            elif self.playing and self.player is not None:
                pl = self.player
                pos = pl.position
                self.cursor = pos
                self.time_lbl.config(text=fmt_time(pos))
                self._meter(pl.level)
                if pos > self.t0 + self.view_seconds():                    # the view follows the sound
                    self.t0 = pos - 1.0
                    self.redraw()
                else:
                    self.draw_head()
                if not pl.playing:
                    if pl.error:
                        self.say(pl.error, True)
                    self.stop_play()
                    if not self.sel:
                        self.set_cursor(min(pos, self.project.length()))
            else:
                self._meter(0.0)
        except Exception as e:  # noqa: BLE001
            log_error("recorder tick", e)
        self._tick_id = self.after(50, self._tick)

    def _meter(self, level):
        m = self.meter
        m.delete("all")
        w = int(m["width"])
        v = max(0.0, min(1.0, (rec.to_db(level) + 60.0) / 60.0)) if level > 0 else 0.0
        col = "#51cf66" if v < 0.8 else ("#fcc419" if v < 0.95 else "#ff6b6b")
        if v > 0:
            m.create_rectangle(0, 0, int(w * v), 16, fill=col, outline="")

    # ------------------------------------------------------------------ files
    def _sure(self, title, text):
        fn = type(self).confirm
        if fn:
            return fn(self, title, text)
        return messagebox.askyesno(title, text, parent=self)

    def _discard_ok(self):
        if self.project.dirty and self.project.tracks:
            return self._sure("Unsaved recording", "The recording has changes that aren't saved. Throw them away?")
        return True

    def open_sound(self, path=None):
        """Open a sound (or the sound of a video) as a new track."""
        if self.recording or self.converting:
            return False
        if path is None:
            fn = type(self).ask_open
            path = fn(self) if fn else filedialog.askopenfilename(parent=self, title="Open a sound", filetypes=SOUND_TYPES)
        if not path:
            return False
        return self.import_path(str(path))

    def import_path(self, path):
        self.converting = True                       # (busy: reading a long file can take a moment)
        self.say("Reading the sound...")
        self.refresh_buttons()

        def done(data, err):
            self.converting = False
            if not self.winfo_exists():
                return
            if err is not None:
                self._after_edit()
                self.say(str(err) if isinstance(err, rec.RecorderError) else f"Couldn't open that: {err}", True)
                return
            j = self.project.add_track(Path(path).stem[:40], data, 0.0)
            self.cur_track = j
            self.sel = None
            self.set_cursor(0.0, redraw=False)
            self._after_edit(f"Opened {len(data) / rec.RATE:.1f} seconds of sound.")
            self.zoom_fit()
        self.tool.background(lambda: rec.decode_file(path), done)
        return True

    def open_project(self, path=None):
        if self.recording or self.converting:
            return False
        if not self._discard_ok():
            return False
        if path is None:
            fn = type(self).ask_open_project
            path = fn(self) if fn else filedialog.askopenfilename(parent=self, title="Open a recording project", filetypes=[("Recording project", "*" + PROJECT_EXT)])
        if not path:
            return False
        try:
            self.project = rec.Project.load(path)
        except rec.RecorderError as e:
            self.say(str(e), True)
            return False
        self.sel, self.cur_track, self.cursor, self.t0, self.y0 = None, 0, 0.0, 0.0, 0
        self._peak_cache.clear()
        self._after_edit(f"Opened the project ({len(self.project.tracks)} tracks).")
        self.zoom_fit()
        return True

    def save_project(self, path=None):
        if not self.project.tracks:
            return False
        if path is None:
            fn = type(self).ask_save_project
            path = fn(self) if fn else filedialog.asksaveasfilename(parent=self, title="Save the recording project", defaultextension=PROJECT_EXT,
                                                                    initialfile=self.project.path and Path(self.project.path).name or "My recording" + PROJECT_EXT,
                                                                    filetypes=[("Recording project", "*" + PROJECT_EXT)])
        if not path:
            return False
        try:
            self.project.save(path)
        except OSError as e:
            self.say(f"Couldn't save: {e}", True)
            return False
        self.say(f"Saved the project to {path}.")
        self.refresh_buttons()
        return True

    def export_dialog(self, track=None):
        if not self.project.tracks or self.exporting or self.recording:
            return False
        fn = type(self).ask_export
        default = (self.project.tracks[track].name if track is not None else "My recording")
        if fn:
            path = fn(self, default)
        else:
            types = [(label, "*." + ext) for ext, label in rec.EXPORT_FORMATS.items()]
            path = filedialog.asksaveasfilename(parent=self, title="Export the sound", defaultextension=".wav", initialfile=default, filetypes=types)
        if not path:
            return False
        a, b = 0.0, None
        proj = self.project
        if track is not None:
            only = rec.Project()
            only.tracks = [proj.tracks[track].copy()]
            only.tracks[0].offset, only.tracks[0].mute, only.tracks[0].solo = 0.0, False, False
            proj = only
        elif self.sel:
            _, a, b = self.sel
        self.exporting = True
        self.say("Exporting...")
        self.refresh_buttons()

        def done(res, err):
            self.exporting = False
            if not self.winfo_exists():
                return
            self.refresh_buttons()
            if err is not None:
                self.say(str(err) if isinstance(err, rec.RecorderError) else f"Exporting failed: {err}", True)
            else:
                self.say(f"Exported to {res}")
        self.tool.background(lambda: proj.export(path, a, b), done)
        return True

    # ------------------------------------------------------------------ the tool talks to the page
    def is_working(self):
        return self.recording or self.playing or self.converting or self.exporting

    def needs_saving(self):
        return bool(self.project.tracks and self.project.dirty)

    def save_for_close(self):
        return bool(self.save_project())

    def shown(self):
        """The tab was opened."""
        self.refresh_devices()
        self.redraw()

    def shutdown(self):
        if self.recording and self.recorder is not None:
            try:
                self.recorder.stop()
            except Exception:  # noqa: BLE001
                pass
        self.recording = False
        if self.player is not None:
            try:
                self.player.stop()
            except Exception:  # noqa: BLE001
                pass
        self.playing = False
        if self._tick_id is not None:
            try:
                self.after_cancel(self._tick_id)
            except tk.TclError:
                pass
            self._tick_id = None

    def _destroyed(self, e):
        if e.widget is self:
            self.shutdown()
