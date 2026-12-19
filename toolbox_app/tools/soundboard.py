"""Soundboard: a grid of sounds you can play with one click, into the output you choose (for example a virtual cable
that Discord or a game hears as a microphone).  Add sounds from a YouTube / SoundCloud link or an mp3 file."""
import os
import shutil
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import audio_engine as ae
from toolbox_app import sfx_engine
from toolbox_app import core
from toolbox_app import soundboard_engine as se
from toolbox_app import soundboard_keys as sk
from toolbox_app import theme
from toolbox_app import voice_engine as ve
from toolbox_app.core import BaseTool, bind_delete, focus_when_idle, load_config, save_config
from toolbox_app.menu import ask_name, popup, themed_menu
from toolbox_app.scroll import install_wheel
from toolbox_app.theme import PALETTES

CONFIG_KEY = "soundboard"
NONE_MIC = "(none - only the sounds)"
CABLE_URL = "https://vb-audio.com/Cable/"
TICK_MS = 100
APPLY_DELAY_MS = 450
PAD = {"padx": 10, "pady": (10, 0)}


def _lighten(color, amount=0.18):
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(int(c + (255 - c) * amount) for c in (r, g, b))


def _mmss(seconds):
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


# ================================================================ the grid of tiles
class TileGrid(tk.Canvas):
    """All the sounds as coloured tiles on one canvas (click = play, star = favorite, right-click = menu)."""
    TILE_W, TILE_H, GAP, PAD = 132, 92, 12, 14

    def __init__(self, parent, on_play, on_fav, on_menu):
        super().__init__(parent, highlightthickness=0, bd=0, height=300, yscrollincrement=20)
        self.on_play, self.on_fav, self.on_menu = on_play, on_fav, on_menu
        self.items = []
        self.keys = {}                       # sound id -> label of its key bind ("Ctrl+F5")
        self.playing = set()
        self.tiles = {}                      # id -> {"x", "y", "rect", "star"}
        self.hover = None
        self.selected = None                 # the tile last clicked (the Delete key acts on it)
        self.on_delete = None                # called with a sound id when Delete is pressed
        self.empty_text = ""
        self.fg = "#9aa0a6"
        self.bg = "#16181d"
        self._content_h = 0
        self.bind("<Configure>", lambda e: self.relayout())
        self.bind("<Button-1>", self._click)
        self.bind("<Button-3>", self._menu)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        install_wheel(self)
        bind_delete(self, self._delete_key)
        focus_when_idle(self)

    # ---- colours (the theme calls this)
    def recolor(self, pal):
        self.bg, self.fg = pal["bg"], pal["muted"]
        self.configure(bg=pal["bg"])
        self.relayout()

    # ---- content
    def set_items(self, items, empty_text=""):
        self.items, self.empty_text = list(items), empty_text
        self.relayout()

    def set_playing(self, ids):
        ids = set(ids)
        if ids == self.playing:
            return
        changed = ids ^ self.playing
        self.playing = ids
        for sid in changed:
            self._style_tile(sid)

    def _tile_size(self):
        k = max(0.8, min(1.6, theme.TEXT_SCALE))
        return int(self.TILE_W * k), int(self.TILE_H * k)

    def relayout(self):
        width = self.winfo_width()
        if width < 40:
            return
        top = self.canvasy(0)
        self.delete("all")
        self.tiles = {}
        tw, th = self._tile_size()
        if not self.items:
            self.create_text(width // 2, 60, text=self.empty_text, fill=self.fg, font=theme.fnt(11), justify="center",
                             width=max(200, width - 80))
            self._content_h = 0
            self.configure(scrollregion=(0, 0, width, 1))
            return
        cols = max(1, (width - 2 * self.PAD + self.GAP) // (tw + self.GAP))
        left = max(self.PAD, (width - (cols * tw + (cols - 1) * self.GAP)) // 2)
        for n, it in enumerate(self.items):
            x = left + (n % cols) * (tw + self.GAP)
            y = self.PAD + (n // cols) * (th + self.GAP)
            self.tiles[it["id"]] = self._draw_tile(it, x, y, tw, th)
        rows = (len(self.items) + cols - 1) // cols
        self._content_h = self.PAD * 2 + rows * th + (rows - 1) * self.GAP
        h = max(self._content_h, self.winfo_height())
        self.configure(scrollregion=(0, 0, width, h))
        self.yview_moveto(min(1.0, top / h) if h else 0)

    def _round(self, x1, y1, x2, y2, r, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2,
               x1, y2 - r, x1, y1 + r, x1, y1]
        return self.create_polygon(pts, smooth=True, **kw)

    def _draw_tile(self, it, x, y, tw, th):
        color = se.kind_color(it["id"])
        rect = self._round(x, y, x + tw, y + th, 14, fill=color, outline="")
        self.create_text(x + tw // 2, y + th // 2 + 3, text=it["name"], fill="#ffffff", width=tw - 26,
                         font=theme.fnt(10, "bold"), justify="center")
        star = self.create_text(x + tw - 16, y + 16, text="★" if it["fav"] else "☆",
                                fill="#ffd54a" if it["fav"] else "#ffffff", font=theme.fnt(14))
        key = self.keys.get(it["id"])
        if key:                                                  # the key that plays this sound from anywhere
            self.create_text(x + 9, y + 9, text="\u2328 " + key, fill="#ffffff", anchor="nw", font=theme.fnt(8, "bold"))
        if it.get("seconds"):
            self.create_text(x + tw - 10, y + th - 10, text=_mmss(it["seconds"]), fill="#ffffff", anchor="se",
                             font=theme.fnt(8))
        tile = {"x": x, "y": y, "w": tw, "h": th, "rect": rect, "star": star, "color": color}
        self.tiles[it["id"]] = tile
        self._style_tile(it["id"])
        return tile

    def _style_tile(self, sid):
        t = self.tiles.get(sid)
        if t is None:
            return
        playing = sid in self.playing
        hover = sid == self.hover
        fill = _lighten(t["color"], 0.16 if hover else 0.0)
        picked = sid == self.selected
        self.itemconfigure(t["rect"], fill=fill, outline="#ffffff" if playing else "#facc15" if picked else "",
                           width=3 if (playing or picked) else 0)
        self.delete("playmark_" + sid)
        if playing:
            self.create_text(t["x"] + 14, t["y"] + t["h"] - 12, text="▶", fill="#ffffff", font=theme.fnt(9),
                             tags=("playmark_" + sid,))

    # ---- mouse
    def _hit(self, event):
        cx, cy = self.canvasx(event.x), self.canvasy(event.y)
        for sid, t in self.tiles.items():
            if t["x"] <= cx <= t["x"] + t["w"] and t["y"] <= cy <= t["y"] + t["h"]:
                return sid, (cx > t["x"] + t["w"] - 34 and cy < t["y"] + 34)
        return None, False

    def _select(self, sid):
        old, self.selected = self.selected, sid
        for s in (old, sid):
            if s is not None:
                self._style_tile(s)

    def _click(self, event):
        sid, star = self._hit(event)
        if sid is None:
            return
        self._select(sid)
        (self.on_fav if star else self.on_play)(sid)

    def _menu(self, event):
        sid, _ = self._hit(event)
        if sid is not None:
            self._select(sid)
            self.on_menu(sid, event.x_root, event.y_root)

    def _delete_key(self):
        """Delete acts on the tile under the pointer, or else the one last clicked."""
        target = self.hover if self.hover in self.tiles else self.selected
        if target is not None and self.on_delete is not None:
            self.on_delete(target)

    def _motion(self, event):
        sid, star = self._hit(event)
        self._set_hover(sid)
        self.configure(cursor="hand2" if sid else "")

    def _set_hover(self, sid):
        if sid == self.hover:
            return
        old, self.hover = self.hover, sid
        for s in (old, sid):
            if s is not None:
                self._style_tile(s)

    # ---- scrolling
    def scroll_by(self, units):
        if self._content_h <= self.winfo_height():
            return False
        self.yview_scroll(units, "units")
        return True

    def scroll_to(self, sid):
        t = self.tiles.get(sid)
        if t is None or self._content_h <= 0:
            return
        h = max(self._content_h, self.winfo_height())
        self.yview_moveto(max(0.0, (t["y"] - self.PAD) / h))


# ================================================================ the tool
class SoundboardTool(BaseTool):
    TITLE = "Mic tools"
    TABS = [("sounds", "Soundboard"), ("voice", "Voice changer"), ("transcribe", "Transcriber"), ("recorder", "Recorder")]
    # Tests (and nothing else) replace these three:
    backend_factory = staticmethod(lambda: ae.PawBackend())
    problem_check = staticmethod(ae.library_problem)
    library_factory = staticmethod(lambda: se.Library())

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.pal = None
        self.lib = self.library_factory()
        self.backend = None
        self.mixer = None
        self.outputs, self.inputs = [], []
        self.adding = False
        self.sfx_meta = {}                      # download link -> (title, page) of the sounds picked in 'Find sounds online'
        self._search_win = None
        self.last_added = []
        self._apply_id = None
        self._save_id = None
        self._tick_id = None
        self._mon_touched = False
        self._default_out = ""                   # the name of the output Windows uses for the speakers
        self._loop_checked = False
        cfg = load_config().get(CONFIG_KEY)
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.problem = ""
        self._gen = 0                       # numbers the attempts to start the mixer: only the newest counts
        self._starting = False              # the mixer is being started in the background
        self._apply_again = False           # another start was asked for while one was still opening the devices
        self._revives = []                  # when the sound was started again by itself after it stopped
        self._pending_play = None           # a sound clicked while the output was still getting ready
        self._audio_busy = False
        self.voice = ve.VoiceState(self.cfg.get("voice"))
        self.binds = sk.clean_binds(self.cfg.get("binds"), {it["id"] for it in self.lib.items})   # sound id -> key bind
        self.tracker = sk.ComboTracker(self._key_pressed)
        self.global_keys = sk.GlobalKeys(self.tracker)
        self.keys_mode = "off"              # "global" (works in every program), "window" (only inside Toolbox) or "off"
        self._capture_sid = None            # the sound that is waiting for its key
        self._capture_job = None
        self._bg_asked = False              # the 'keep it running?' question was asked in this run
        self._build_tabs()
        self._build_output_card()
        self._build_search_row()
        self._build_grid()
        self._build_add_bar()
        self._build_voice_tab()
        self.refresh_grid()
        self.sync_keys()
        # Loading the sound library and listing every device takes a moment on Windows: do it behind the scenes,
        # so the page is there straight away
        self.out_summary.config(text="Getting the sound devices ready...")
        self.refresh_devices(initial=True)
        self.start_polling()
        self._tick_id = self.after(TICK_MS, self._tick)

    def apply_theme_extras(self, pal):
        self.pal = pal
        r = getattr(self, "recorder_page", None)
        if r is not None:
            r.apply_theme(pal)

    # ------------------------------------------------------------------ the two main tabs: Soundboard / Voice changer
    def _build_tabs(self):
        nb = ttk.Notebook(self.body)
        nb.pack(fill="both", expand=True, padx=4, pady=(4, 0))
        self.tab_sounds, self.tab_voice, self.tab_trans, self.tab_rec = tk.Frame(nb), tk.Frame(nb), tk.Frame(nb), tk.Frame(nb)
        nb.add(self.tab_sounds, text="  Soundboard  ")
        nb.add(self.tab_voice, text="  Voice changer  ")
        nb.add(self.tab_trans, text="  Transcriber  ")
        nb.add(self.tab_rec, text="  Recorder  ")
        self.notebook = nb
        self.transcriber = None
        self.recorder_page = None
        self.register_tabs(nb, [("sounds", self.tab_sounds), ("voice", self.tab_voice), ("transcribe", self.tab_trans), ("recorder", self.tab_rec)])
        nb.bind("<<NotebookTabChanged>>", lambda e: self._tab_shown(), add="+")
        self.after_idle(self._tab_shown)

    def _tab_shown(self):
        """The Transcriber is built the first time its tab is opened (the other two tabs open without waiting for it)."""
        try:
            if self.notebook.select() == str(self.tab_trans):
                self.ensure_transcriber()
            elif self.notebook.select() == str(self.tab_rec):
                self.ensure_recorder().shown()
        except tk.TclError:
            pass

    def ensure_transcriber(self):
        if self.transcriber is not None:
            return self.transcriber
        from toolbox_app.tools.transcriber import TranscriberTool
        t = TranscriberTool(self.tab_trans, self.go_back)
        t.top_bar.pack_forget()                                   # the Mic tools header is the one that counts
        t.pack(fill="both", expand=True)
        if theme.LAST_PAL:
            theme.apply_theme_tree(t, theme.LAST_PAL)
        self.transcriber = t
        return t

    def ensure_recorder(self):
        if self.recorder_page is not None:
            return self.recorder_page
        from toolbox_app.tools.recorder import RecorderPage
        page = RecorderPage(self.tab_rec, self)
        page.pack(fill="both", expand=True)
        if theme.LAST_PAL:
            theme.apply_theme_tree(page, theme.LAST_PAL)
            page.apply_theme(theme.LAST_PAL)
        self.recorder_page = page
        return page

    def is_working(self):
        t = getattr(self, "transcriber", None)
        r = getattr(self, "recorder_page", None)
        return super().is_working() or bool(t is not None and t.is_working()) or bool(r is not None and r.is_working())

    def needs_saving(self):
        t = getattr(self, "transcriber", None)
        r = getattr(self, "recorder_page", None)
        return bool(t is not None and t.needs_saving()) or bool(r is not None and r.needs_saving())

    def save_for_close(self):
        r = getattr(self, "recorder_page", None)
        if r is not None and r.needs_saving() and not r.save_for_close():
            return False
        return super().save_for_close()

    def _build_voice_tab(self):
        from toolbox_app.tools.voicepage import VoicePage
        self.voice_page = VoicePage(self.tab_voice, self, self.voice)
        self.voice_page.pack(fill="both", expand=True)

    def mic_is_none(self):
        return self.mic_var.get() in ("", NONE_MIC)

    def voice_changed(self, quiet=False):
        """The voice changer's switch or chain changed: use it on the sound that is playing now, and keep it."""
        self.apply_voice()
        self._save_soon()

    def pick_default_mic(self):
        """Choose the Windows default microphone (or the first real one) and open it. Returns its name, or None when there is none."""
        pick = None
        try:
            pick = self.backend.default_input() if self.backend is not None and hasattr(self.backend, "default_input") else None
        except Exception:  # noqa: BLE001
            pick = None
        if pick is None:
            pick = next((d for d in self.inputs if "cable" not in d.name.lower()), self.inputs[0] if self.inputs else None)
        if pick is None:
            return None
        self.mic_var.set(pick.name)
        self.audio_changed()
        return pick.name

    def raise_mic_volume(self):
        """The voice changer sends the microphone through the 'Microphone volume' slider of this tab: at 0% the voice goes in and nothing
        comes out. Put it to normal. Returns True when it had to be moved."""
        if self.mic_vol.get() >= 1:
            return False
        self.mic_vol.set(100)
        self._mic_vol_moved(100)
        return True

    def voice_path_text(self):
        """The text of the 'Check the way of my voice' button."""
        cable = any("cable input" in d.name.lower() for d in self.outputs)
        problem, lines = se.voice_path_report(self.mixer.report() if self.mixer is not None else None, bool(self.voice.enabled), cable)
        return ("Problem: " + problem + "\n\n" if problem else "Nothing wrong found.\n\n") + "\n".join(lines)

    def voice_monitor_changed(self):
        """The Voice changer's own "hear my changed voice" button: it has its own switch and does not touch the Soundboard's
        "also play the sounds on my speakers" tick (the speakers output is opened for the voice alone)."""
        self.audio_changed()
        self.apply_voice()

    def apply_voice(self):
        m = self.mixer
        if m is not None:
            m.mic_processor = self.voice.chain.mic_processor() if self.voice.enabled else None
            m.monitor_voice = bool(self.voice.enabled and self.voice.monitor)

    def setup_for_discord(self):
        """Send the sounds and the changed voice to the virtual cable, and tell the person what to pick in Discord."""
        cable = next((d for d in self.outputs if "cable input" in d.name.lower()), None)
        if cable is None:
            return "The virtual cable isn't listed yet. If you just installed it, restart Windows and press \"Refresh the lists\"."
        self.out_var.set(cable.name)
        if self.mic_is_none() and self.inputs:
            self.pick_default_mic()
        default = None
        try:
            default = self.backend.default_output() if self.backend is not None else None
        except Exception:  # noqa: BLE001
            default = None
        if default is not None and "cable" not in default.name.lower():
            self.mon_var.set(default.name)
            self.mon_on.set(True)
        self.voice.enabled = True
        self.voice_page.on_var.set(True)
        self.raise_mic_volume()
        self.audio_changed()
        self.voice_page.refresh_live()
        return ("Done. Your voice now goes to \"CABLE Input\". In Discord open Settings > Voice & Video and choose "
                "\"CABLE Output\" as the input device. If Discord still hears nothing, set Input Sensitivity to manual (or lower it) "
                "and turn off its Noise Suppression there.")

    def install_cable(self):
        self.voice_page.install_cable()

    # ------------------------------------------------------------------ the output card
    def _build_output_card(self):
        card = tk.Frame(self.tab_sounds)
        card._card = True
        card.pack(fill="x", **PAD)
        inner = tk.Frame(card)
        inner.pack(fill="x", padx=14, pady=10)
        head = tk.Frame(inner)
        head.pack(fill="x")
        tk.Label(head, text="Output", font=("Segoe UI", 11, "bold")).pack(side="left")
        self.out_summary = tk.Label(head, text="", fg="#666666", anchor="w", font=("Segoe UI", 9))
        self.out_summary.pack(side="left", padx=(10, 0))
        self.panel_open = bool(self.cfg.get("panel_open", True))
        self.panel_btn = tk.Button(head, text="", font=("Segoe UI", 9), padx=8, command=self.toggle_panel)
        self.panel_btn.pack(side="right")
        self.panel = tk.Frame(inner)
        p = self.panel
        self.out_var, self.mic_var, self.mon_var = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.mon_on = tk.BooleanVar(value=bool(self.cfg.get("monitor_on", False)))
        tk.Label(p, text="Play the sounds on:", anchor="w").pack(fill="x", pady=(10, 0))
        self.out_box = ttk.Combobox(p, textvariable=self.out_var, state="readonly", width=60)
        self.out_box.pack(fill="x", pady=(2, 0))
        tk.Label(p, text="Mix in my microphone (so the sounds are added to what you say):", anchor="w").pack(
            fill="x", pady=(8, 0))
        self.mic_box = ttk.Combobox(p, textvariable=self.mic_var, state="readonly", width=60)
        self.mic_box.pack(fill="x", pady=(2, 0))
        mrow = tk.Frame(p)
        mrow.pack(fill="x", pady=(8, 0))
        self.mon_check = tk.Checkbutton(mrow, text="Also play the sounds on my own speakers / headphones:",
                                        variable=self.mon_on, command=self.audio_changed)
        self.mon_check.pack(side="left")
        self.mon_box = ttk.Combobox(p, textvariable=self.mon_var, state="readonly", width=60)
        self.mon_box.pack(fill="x", pady=(2, 0))
        for box in (self.out_box, self.mic_box, self.mon_box):
            box.bind("<<ComboboxSelected>>", lambda e: self.audio_changed())
        vrow = tk.Frame(p)
        vrow.pack(fill="x", pady=(10, 0))
        self.vol = self._slider(vrow, "Sounds volume", self.cfg.get("volume", 100), self._vol_moved)
        self.mic_vol = self._slider(vrow, "Microphone volume", self.cfg.get("mic_volume", 100), self._mic_vol_moved)
        brow = tk.Frame(p)
        brow.pack(fill="x", pady=(10, 0))
        self.refresh_btn = tk.Button(brow, text="Refresh the lists", command=lambda: self.refresh_devices())
        self.refresh_btn.pack(side="left")
        self.cable_btn = tk.Button(brow, text="Install VB-Cable (free, one click)", command=self.install_cable)
        self.cable_btn.pack(side="left", padx=(8, 0))
        self.audio_msg = tk.Label(p, text="", anchor="w", justify="left", wraplength=560, fg="#666666")
        self.audio_msg.pack(fill="x", pady=(8, 0))
        self.feedback_btn = tk.Button(p, text="Unmute the microphone", padx=10, command=self.clear_feedback)   # shown only after a howl
        tk.Label(p, text="To use the sounds as a microphone in Discord, a game or a call: install the free VB-Cable, pick "
                         "\"CABLE Input\" above, pick your real microphone under \"Mix in\", tick the speakers box so "
                         "you hear the sounds too, and choose \"CABLE Output\" as the microphone in that program. "
                         "Windows can't add sound to a microphone without a virtual cable like that.",
                 font=("Segoe UI", 9), fg="#666666", anchor="w", justify="left", wraplength=560).pack(fill="x", pady=(6, 0))
        self._show_panel()

    def _slider(self, parent, title, value, command):
        col = tk.Frame(parent)
        col.pack(side="left", fill="x", expand=True, padx=(0, 14))
        row = tk.Frame(col)
        row.pack(fill="x")
        tk.Label(row, text=title, anchor="w").pack(side="left")
        lab = tk.Label(row, text="", width=6, anchor="e")
        lab.pack(side="right")
        scale = tk.Scale(col, from_=0, to=150, orient="horizontal", showvalue=False,
                         command=lambda v, l=lab, c=command: (l.configure(text=f"{int(float(v))}%"), c(int(float(v)))))
        scale.set(int(value))
        scale.pack(fill="x")
        lab.configure(text=f"{int(value)}%")
        return scale

    def toggle_panel(self):
        self.panel_open = not self.panel_open
        self._show_panel()
        self._save_soon()

    def _show_panel(self):
        if self.panel_open:
            self.panel.pack(fill="x")
        else:
            self.panel.pack_forget()
        self.panel_btn.config(text="Hide settings ▴" if self.panel_open else "Settings ▾")

    # ------------------------------------------------------------------ devices / the mixer
    def refresh_devices(self, initial=False):
        """Look at the sound devices (in a background thread: loading the sound library and asking Windows for every
        device is slow). The first call also loads the library and starts the sound system."""
        if self._audio_busy or (self.backend is None and self.problem and not initial):
            return
        self._audio_busy = True
        self.refresh_btn.config(state="disabled")
        existing = self.backend
        first = existing is None
        if not first and not initial:
            # Looking at the devices again restarts the sound library; with the microphone and the output still open
            # (the voice changer) that crashed the whole program. Close them first: they open again once the lists are in.
            if self._apply_id is not None:
                self.after_cancel(self._apply_id)
                self._apply_id = None
            self._stop_mixer()

        def work():
            backend = existing
            if backend is None:
                problem = self.problem_check()
                if problem:
                    return {"problem": problem}
                backend = self.backend_factory()
            elif not initial:
                backend.refresh()
            outputs = backend.outputs()
            inputs = backend.inputs() if hasattr(backend, "inputs") else []
            try:
                default = backend.default_output()
            except Exception:  # noqa: BLE001
                default = None
            return {"backend": backend, "outputs": outputs, "inputs": inputs, "default": default}

        def done(res, err):
            self._audio_busy = False
            self.refresh_btn.config(state="normal")
            if err is not None:
                if first:
                    self.problem = f"Couldn't start the sound system: {err}"
                    self.audio_msg.config(text=self.problem, fg="#b42318")
                    self.out_summary.config(text="Sounds can't be played here")
                else:
                    self.outputs, self.inputs = [], []
                    self.audio_msg.config(text=f"Couldn't read the sound devices: {err}", fg="#b42318")
                return
            if res.get("problem"):
                self.problem = res["problem"]
                self.audio_msg.config(text=self.problem, fg="#b42318")
                self.out_summary.config(text="Sounds can't be played here")
                return
            self.backend = res["backend"]
            self._fill_devices(res["outputs"], res["inputs"], res["default"])

        def discard(res):                           # the tool was closed before the answer came
            if isinstance(res, dict) and res.get("backend") is not None and res["backend"] is not existing:
                try:
                    res["backend"].close()
                except Exception:  # noqa: BLE001
                    pass

        self.background(work, done, discard)

    def _fill_devices(self, outputs, inputs, default):
        self.outputs, self.inputs = outputs, inputs
        names = [d.name for d in self.outputs]
        in_names = [d.name for d in self.inputs]
        self.out_box.configure(values=names)
        self.mon_box.configure(values=names)
        self.mic_box.configure(values=[NONE_MIC] + in_names)
        if getattr(self, "voice_page", None) is not None:
            self.voice_page.set_devices()
        default_name = default.name if default else (names[0] if names else "")
        out = self.out_var.get() or self.cfg.get("out")
        out = out if out in names else default_name
        mic = self.mic_var.get() or self.cfg.get("mic") or NONE_MIC
        mic = mic if mic in in_names else NONE_MIC
        self._default_out = default_name
        if not self._loop_checked:
            self._loop_checked = True
            if mic != NONE_MIC and out == default_name and "cable" not in out.lower():
                mic = NONE_MIC                            # the microphone into the speakers of a laptop = howling: never at start-up
        mon = self.mon_var.get() or self.cfg.get("monitor")
        mon = mon if mon in names else default_name
        if "monitor_on" not in self.cfg and not self._mon_touched:
            self.mon_on.set(out != default_name)          # sending to a cable: you probably want to hear it too
        self.out_var.set(out)
        self.mic_var.set(mic)
        self.mon_var.set(mon)
        cable = [n for n in names if "cable input" in n.lower()]
        self.cable_btn.config(state="disabled" if cable else "normal")
        if hasattr(self, "voice_page"):
            self.voice_page.refresh_cable()
        note = "A virtual cable was found on this PC." if cable else ""
        self.audio_msg.config(text=note, fg="#16a34a" if cable else "#666666")
        if not names:
            self.audio_msg.config(text="No sound output was found.", fg="#b42318")
            self._summary()
            return
        self.apply_audio()

    def _device(self, devices, name):
        return next((d for d in devices if d.name == name), None)

    def audio_changed(self):
        """A box or tick was changed: use the new devices in a moment (and keep them for next time)."""
        self._mon_touched = True
        if hasattr(self, "voice_page"):
            self.voice_page.refresh_live()
        if self._apply_id is not None:
            self.after_cancel(self._apply_id)
        self._apply_id = self.after(APPLY_DELAY_MS, self.apply_audio)
        self._save_soon()

    def apply_audio(self):
        self._apply_id = None
        if self.backend is None or not self.alive:
            return
        if self._starting:                              # the devices are still being opened: two openings at once can fail each other
            self._apply_again = True                    # (one is made as soon as this one is done)
            return
        self._stop_mixer()
        out = self._device(self.outputs, self.out_var.get())
        if out is None:
            self._summary()
            return
        mic = None if self.mic_var.get() == NONE_MIC else self._device(self.inputs, self.mic_var.get())
        if mic is not None and self.voice.enabled:
            self.raise_mic_volume()                      # a voice changer that is on with the microphone at 0% would be silent
        voice_heard = bool(self.voice.enabled and self.voice.monitor and mic is not None)
        mon = self._device(self.outputs, self.mon_var.get()) if (self.mon_on.get() or voice_heard) else None
        if mon is not None and mon.key == out.key:
            mon = None                                   # the same output twice would only play everything doubled
        if mic is not None and out.name == self._default_out and "cable" not in out.name.lower():
            self.audio_msg.config(text="Your microphone is mixed into your own speakers: you will hear yourself. "
                                       "Pick the virtual cable as the output for Discord, or set the microphone to \"none\".", fg="#b42318")
        mixer = se.Mixer(self.backend, out, mic=mic, monitor=mon, volume=self.vol.get() / 100.0,
                         mic_volume=self.mic_vol.get() / 100.0)
        if self.voice.enabled:
            mixer.mic_processor = self.voice.chain.mic_processor()
            mixer.monitor_voice = bool(self.voice.monitor)
        mixer.monitor_sounds = bool(self.mon_on.get())
        self._gen += 1
        gen = self._gen
        self._starting = True
        self.out_summary.config(text="getting the output ready...", fg="#666666")

        def work():                                 # opening the devices can take a moment: not on the UI thread
            mixer.start()
            return mixer

        def done(m, err):
            if gen != self._gen:                    # something newer was asked for meanwhile
                if m is not None:
                    m.stop()
                return
            self._starting = False
            again, self._apply_again = self._apply_again, False
            if err is not None:
                self.audio_msg.config(text=str(err), fg="#b42318")
                self.mixer = None
            else:
                self.mixer = m
                if not self.audio_msg.cget("text").startswith("A virtual"):
                    self.audio_msg.config(text="", fg="#666666")
            self._summary()
            pending, self._pending_play = self._pending_play, None
            if pending and self.mixer is not None:
                self.play_sound(pending)
            elif pending:
                self.status.config(text="Pick a working output first (Settings above).", fg="#b42318")
            if again and self.alive:
                self.apply_audio()                  # what was asked for while the devices opened (new device, new volume...)

        self.background(work, done, discard=lambda m: m.stop() if m is not None else None)

    def _summary(self):
        if self.mixer is None:
            self.out_summary.config(text="not playing - pick an output", fg="#b42318")
            return
        m = self.mixer
        bits = [f"on {m.out.name}"]
        if m.mic is not None:
            bits.append(f"with {m.mic.name}")
        if m.monitor is not None:
            bits.append(f"and {m.monitor.name}")
        self.out_summary.config(text=" ".join(bits), fg="#666666")

    def _stop_mixer(self):
        self._gen += 1                                  # a start that is still going on is no longer wanted
        self._starting = False
        m, self.mixer = self.mixer, None
        if m is not None:
            m.stop()

    def _vol_moved(self, pct):
        if self.mixer is not None:
            self.mixer.set_volume(pct / 100.0)
        self._save_soon()

    def _mic_vol_moved(self, pct):
        if self.mixer is not None:
            self.mixer.set_mic_volume(pct / 100.0)
        self._save_soon()

    def _save_soon(self):
        if self._save_id is not None:
            self.after_cancel(self._save_id)
        self._save_id = self.after(400, self.save_settings)

    def save_settings(self):
        self._save_id = None
        try:
            save_config({CONFIG_KEY: {
                "out": self.out_var.get(), "mic": self.mic_var.get(), "monitor": self.mon_var.get(),
                "monitor_on": bool(self.mon_on.get()), "volume": int(self.vol.get()),
                "mic_volume": int(self.mic_vol.get()), "panel_open": self.panel_open,
                "fav_only": bool(self.fav_only.get()) if hasattr(self, "fav_only") else False,
                "voice": self.voice.to_cfg(), "binds": dict(self.binds)}})
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ search + grid
    def _build_search_row(self):
        row = tk.Frame(self.tab_sounds)
        row.pack(fill="x", padx=10, pady=(12, 0))
        tk.Label(row, text="Search:").pack(side="left")
        self.search_var = tk.StringVar()
        self.search = tk.Entry(row, textvariable=self.search_var, width=28, font=("Segoe UI", 11))
        self.search.pack(side="left", padx=(6, 10), ipady=3)
        self.search_var.trace_add("write", lambda *a: self.refresh_grid())
        self.fav_only = tk.BooleanVar(value=bool(self.cfg.get("fav_only", False)))
        self.fav_btn = tk.Checkbutton(row, text="★ Favorites only", variable=self.fav_only, indicatoron=False,
                                      padx=10, pady=3, command=self._fav_toggled)
        self.fav_btn.pack(side="left")
        self.stop_btn = tk.Button(row, text="Stop all sounds", padx=10, command=self.stop_all)
        self.stop_btn.pack(side="right")
        self.count_lbl = tk.Label(row, text="", fg="#666666")
        self.count_lbl.pack(side="right", padx=(0, 12))

    def _fav_toggled(self):
        self.refresh_grid()
        self._save_soon()

    def _build_grid(self):
        holder = tk.Frame(self.tab_sounds)
        holder.pack(fill="both", expand=True, padx=10, pady=(8, 0))
        self.grid_canvas = TileGrid(holder, self.play_sound, self.toggle_fav, self.open_menu)
        self.grid_canvas.on_delete = self.delete_sound
        self.vsb = ttk.Scrollbar(holder, orient="vertical", command=self.grid_canvas.yview)
        self.grid_canvas.configure(yscrollcommand=self.vsb.set)
        self.grid_canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="left", fill="y")

    def refresh_grid(self, scroll_to=None):
        query = self.search_var.get().strip()
        items = self.lib.visible(query, bool(self.fav_only.get()))
        if not self.lib.items:
            empty = ("No sounds yet.\n\nPaste a YouTube or SoundCloud link below, or choose an mp3 file, "
                     "to add your first one.")
        elif query:
            empty = f"No sound matches \"{query}\"."
        else:
            empty = "No favorites yet. Click the star in the corner of a sound to add it here."
        self.grid_canvas.keys = {sid: b["label"] for sid, b in self.binds.items()}
        self.grid_canvas.set_items(items, empty)
        total = len(self.lib.items)
        self.count_lbl.config(text=f"{len(items)} of {total}" if len(items) != total else f"{total} sounds")
        if scroll_to:
            self.grid_canvas.scroll_to(scroll_to)

    # ------------------------------------------------------------------ playing
    def play_sound(self, sid):
        if self._starting:                              # the output is still getting ready: play as soon as it is
            self._pending_play = sid
            self.status.config(text="Getting the output ready - the sound plays in a moment.", fg="#666666")
            return
        if self.mixer is None or not self.mixer.running:
            if self.backend is None:
                if self._audio_busy:
                    self._pending_play = sid
                    self.status.config(text="Getting the sound devices ready - the sound plays in a moment.", fg="#666666")
                    return
                self.status.config(text=self.problem or "Sounds can't be played here.", fg="#b42318")
                return
            self.apply_audio()
            if self._starting:
                self._pending_play = sid
                return
            if self.mixer is None:
                self.status.config(text="Pick a working output first (Settings above).", fg="#b42318")
                return
        try:
            data = self.lib.samples(sid)
        except ae.AudioError as e:
            self.status.config(text=str(e), fg="#b42318")
            return
        self.mixer.play(sid, data)

    def stop_all(self):
        if self.mixer is not None:
            self.mixer.stop_all()

    def toggle_fav(self, sid):
        it = self.lib.get(sid)
        if it is None:
            return
        self.lib.set_fav(sid, not it["fav"])
        self.refresh_grid()

    REVIVE_LIMIT = 4                        # a stopped sound is started again by itself this many times a minute, no more

    def _revive(self, m):
        """The mixer stopped on its own (a device hiccup, a cable driver restart...). Somebody speaking into the virtual cable must not
        be left in silence: tell what happened and start it again, a few times at most (a device that is really gone stays stopped)."""
        why = m.error or "The sound stopped."
        now = time.time()
        self._revives = [t for t in self._revives if now - t < 60]
        self._stop_mixer()
        if len(self._revives) < self.REVIVE_LIMIT and self.backend is not None and self.alive:
            self._revives.append(now)
            self.audio_msg.config(text=why + " Starting it again...", fg="#b42318")
            self.apply_audio()
        else:
            self.audio_msg.config(text=why + " Pick the output again (or press \"Refresh the lists\") to start it.", fg="#b42318")
            self._summary()

    def _feedback_alert(self, m):
        """The mixer heard a howl (the microphone picking up its own sound from the speakers) and muted the microphone."""
        m._feedback_told = True
        self.audio_msg.config(text="Feedback! The microphone was picking up its own sound from the speakers, so Toolbox muted it. "
                                   "Use headphones, or turn the speakers (and \"Also play on my speakers\") down, then unmute it.", fg="#b42318")
        if not self.feedback_btn.winfo_ismapped():
            self.feedback_btn.pack(anchor="w", pady=(4, 0), after=self.audio_msg)
        try:
            self.voice_page.live.config(text="The microphone is muted: Toolbox heard feedback (a howl). Unmute it on the Soundboard tab "
                                             "once you use headphones.", fg="#b42318")
        except Exception:                                                # noqa: BLE001
            pass

    def clear_feedback(self):
        m = self.mixer
        if m is not None:
            m.clear_feedback()
            m._feedback_told = False
        self.feedback_btn.pack_forget()
        self.audio_msg.config(text="The microphone is back on.", fg="#666666")

    def _tick(self):
        if not self.alive:
            return
        m = self.mixer
        if m is not None:
            if m.error or not m.running:
                self._revive(m)
            else:
                self.grid_canvas.set_playing(m.playing_ids())
                if m.feedback_muted and not getattr(m, "_feedback_told", False):
                    self._feedback_alert(m)
                if m.monitor_error and not getattr(m, "_monitor_told", False):
                    m._monitor_told = True
                    self.audio_msg.config(text=m.monitor_error + " Your voice and sounds still go to the main output.", fg="#b42318")
        else:
            self.grid_canvas.set_playing(())
        self.voice_page.tick(bool(self.voice.enabled and m is not None))
        self.voice_page.mic_warning(m.mic_silent_seconds() if (m is not None and self.voice.enabled) else 0)
        self._tick_id = self.after(TICK_MS, self._tick)

    # ------------------------------------------------------------------ key binds
    def _key_pressed(self, sid):
        """A bound key was pressed (this runs on the keyboard listener's thread): hand it to the window."""
        self.post("sb_key", sid)

    def _key_play(self, sid):
        bind = self.binds.get(sid)
        if bind is None or self.lib.get(sid) is None or not self.alive:
            return
        if bind["id"].startswith("|"):                           # a bare key: not while you are typing in the Toolbox
            try:
                typing = isinstance(self.focus_get(), (tk.Entry, tk.Text, ttk.Entry))
            except (KeyError, tk.TclError):
                typing = False
            if typing:
                return
        self.play_sound(sid)

    def sync_keys(self):
        """Listen to the keyboard while there is a key bind (or one is being set), and not otherwise."""
        self.tracker.binds = self.binds
        want = bool(self.binds) or self._capture_sid is not None
        if not want or not self.alive:
            self.stop_keys()
            return
        if self.keys_mode != "off":
            return
        if self.global_keys.start():
            self.keys_mode = "global"
        else:                                                    # no pynput: the keys work while the Toolbox is in front
            top = self.winfo_toplevel()
            self._tk_ids = [top.bind("<KeyPress>", lambda e: self._tk_key(e, True), add="+"),
                            top.bind("<KeyRelease>", lambda e: self._tk_key(e, False), add="+")]
            self.keys_mode = "window"

    def stop_keys(self):
        if self.keys_mode == "global":
            self.global_keys.stop()
        elif self.keys_mode == "window":
            try:
                top = self.winfo_toplevel()
                for seq, fid in zip(("<KeyPress>", "<KeyRelease>"), getattr(self, "_tk_ids", [])):
                    top.unbind(seq, fid)                         # only our own bindings
            except tk.TclError:
                pass
            self.tracker.reset()
        self.keys_mode = "off"

    _TK_MODS = {"control_l": "ctrl", "control_r": "ctrl", "alt_l": "alt", "alt_r": "alt", "shift_l": "shift",
                "shift_r": "shift", "super_l": "win", "super_r": "win", "win_l": "win", "win_r": "win"}

    def _tk_key(self, event, down):
        """The same as the global listener, for a Toolbox without pynput (keys only count inside the Toolbox)."""
        ks = (event.keysym or "").lower()
        mod = self._TK_MODS.get(ks)
        if mod:
            token = ("mod", mod, "")
        elif len(ks) == 1 and ks.isalnum():
            token = ("key", "vk:%d" % ord(ks.upper()), ks.upper())
        elif ks.startswith("f") and ks[1:].isdigit():
            token = ("key", "key:" + ks, ks.upper())
        else:
            token = ("key", "key:" + ks, (event.keysym or "?").replace("_", " ").title())
        if down:
            self.tracker.press(*token)
        else:
            self.tracker.release(token[0], token[1])

    def start_bind(self, sid):
        it = self.lib.get(sid)
        if it is None:
            return
        self._cancel_capture(quiet=True)
        self._capture_sid = sid
        self.sync_keys()
        self.tracker.begin_capture(lambda combo, label, s=sid: self.post("sb_captured", s, combo, label))
        self.status.config(text="Press the key you want for \"%s\" (you can hold Ctrl, Alt or Shift too). Esc cancels."
                                % it["name"], fg="#666666")
        self.focus_set()
        self._capture_job = self.after(20000, self._cancel_capture)

    def _cancel_capture(self, quiet=False):
        if self._capture_job is not None:
            try:
                self.after_cancel(self._capture_job)
            except tk.TclError:
                pass
            self._capture_job = None
        if self._capture_sid is not None:
            self.tracker.capture = None
            self._capture_sid = None
            if not quiet:
                self.status.config(text="No key was set.", fg="#666666")
            self.sync_keys()

    def _bind_captured(self, sid, combo, label):
        if self._capture_job is not None:
            try:
                self.after_cancel(self._capture_job)
            except tk.TclError:
                pass
            self._capture_job = None
        if self._capture_sid != sid:
            return
        self._capture_sid = None
        it = self.lib.get(sid)
        if combo is None or it is None:
            self.status.config(text="No key was set.", fg="#666666")
            self.sync_keys()
            return
        moved = ""
        for other, b in list(self.binds.items()):
            if b["id"] == combo and other != sid:
                del self.binds[other]
                o = self.lib.get(other)
                moved = " (it was on \"%s\" before)" % o["name"] if o else ""
        self.binds[sid] = {"id": combo, "label": label}
        self.save_settings()
        self.refresh_grid()
        self.sync_keys()
        scope = ("works in every program" if self.keys_mode == "global"
                 else "works while the Toolbox is in front (the global key helper is missing)")
        self.status.config(text="%s now plays \"%s\" - it %s%s." % (label, it["name"], scope, moved), fg="#16a34a")
        self.after(150, self.ask_keep_running)

    def remove_bind(self, sid):
        if self._drop_bind(sid):
            self.refresh_grid()
            it = self.lib.get(sid)
            self.status.config(text="Key removed from \"%s\"." % (it["name"] if it else "the sound"), fg="#666666")

    def _drop_bind(self, sid):
        if sid not in self.binds:
            return False
        del self.binds[sid]
        self.save_settings()
        self.sync_keys()
        return True

    def ask_keep_running(self):
        """After a key is set: the key only works while the Soundboard is running, so offer to keep it running behind the
        menu. Asked once per run, and not when it already stays open."""
        if self._bg_asked or self.keep_alive or self.keep_open_request is None or not self.alive:
            return
        self._bg_asked = True
        try:
            keep = messagebox.askyesno(
                "Keep the Soundboard running?",
                "Your keys only work while the Soundboard is running.\n\n"
                "Keep it running in the background, so your keys still play sounds after you go back to the menu "
                "or use another tool?\n\n"
                "You can change this any time: right-click the Soundboard in the menu and switch "
                "\"Keep open when I go back to the menu\" on or off.",
                icon="question", default="yes", parent=self.winfo_toplevel())
        except tk.TclError:
            return
        if keep:
            try:
                self.keep_open_request(True)
            except Exception:  # noqa: BLE001
                return
            self.status.config(text="The Soundboard keeps running in the background, so your keys keep working.",
                               fg="#16a34a")

    # ------------------------------------------------------------------ rename / delete
    def open_menu(self, sid, x, y):
        it = self.lib.get(sid)
        if it is None:
            return
        menu = themed_menu(self, self.pal or PALETTES["dark"])
        menu.add_command(label="Play", command=lambda: self.play_sound(sid))
        menu.add_command(label="Remove from favorites" if it["fav"] else "Add to favorites ★",
                         command=lambda: self.toggle_fav(sid))
        menu.add_separator()
        bind = self.binds.get(sid)
        if bind:
            menu.add_command(label="Change key (%s)..." % bind["label"], command=lambda: self.start_bind(sid))
            menu.add_command(label="Remove key", command=lambda: self.remove_bind(sid))
        else:
            menu.add_command(label="Set a key...", command=lambda: self.start_bind(sid))
        menu.add_separator()
        menu.add_command(label="Rename...", command=lambda: self.rename_sound(sid))
        menu.add_command(label="Delete...", command=lambda: self.delete_sound(sid))
        popup(menu, x, y)

    def _theme(self, widget):
        theme.apply_theme_tree(widget, self.pal or PALETTES["dark"])

    def rename_sound(self, sid):
        it = self.lib.get(sid)
        if it is None:
            return
        name = ask_name(self, "Rename sound", "New name for this sound:", it["name"], self._theme,
                        hint=f"Up to {se.MAX_NAME} characters.", max_chars=se.MAX_NAME)
        if name:
            self.lib.rename(sid, name)
            self.refresh_grid()

    def delete_sound(self, sid):
        it = self.lib.get(sid)
        if it is None:
            return
        if not messagebox.askyesno("Delete sound", f"Delete \"{it['name']}\" from your soundboard?\n\n"
                                   "The sound file is removed from Toolbox. Your original file is not touched.",
                                   icon="warning", default="no", parent=self.winfo_toplevel()):
            return
        if self.mixer is not None:
            self.mixer.stop_sound(sid)
        self.lib.delete(sid)
        self.last_added = [i for i in self.last_added if i != sid]
        self._drop_bind(sid)
        self._undo_visibility()
        self.refresh_grid()

    # ------------------------------------------------------------------ adding sounds
    def _build_add_bar(self):
        card = tk.Frame(self.tab_sounds)
        card._card = True
        card.pack(fill="x", padx=10, pady=(10, 10))
        inner = tk.Frame(card)
        inner.pack(fill="x", padx=14, pady=10)
        tk.Label(inner, text="Add a sound", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")
        row = tk.Frame(inner)
        row.pack(fill="x", pady=(6, 0))
        self.src_var = tk.StringVar()
        self.src_entry = tk.Entry(row, textvariable=self.src_var, font=("Segoe UI", 11))
        self.src_entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.src_entry.bind("<Return>", lambda e: self.add_clicked())
        self.add_btn = tk.Button(row, text="Add", width=8, font=("Segoe UI", 10, "bold"), command=self.add_clicked)
        self.add_btn.pack(side="left", padx=(8, 0))
        self.player_btn = tk.Button(row, text="Select from MP3 player", command=self.pick_from_player)
        self.file_btn = tk.Button(row, text="Choose mp3 / file...", command=self.choose_files)
        self.file_btn.pack(side="left", padx=(8, 0))
        self.player_btn.pack(side="left", padx=(8, 0))
        self.online_btn = tk.Button(row, text="Find sounds online...", command=self.open_sound_search)
        self.online_btn.pack(side="left", padx=(8, 0))
        trow = tk.Frame(inner)
        trow.pack(fill="x", pady=(6, 0))
        tk.Label(trow, text="Only the part from", fg="#666666").pack(side="left")
        self.start_var, self.end_var = tk.StringVar(), tk.StringVar()
        tk.Entry(trow, textvariable=self.start_var, width=7, font=("Segoe UI", 10)).pack(side="left", padx=4, ipady=1)
        tk.Label(trow, text="to", fg="#666666").pack(side="left")
        tk.Entry(trow, textvariable=self.end_var, width=7, font=("Segoe UI", 10)).pack(side="left", padx=4, ipady=1)
        tk.Label(trow, text="(optional, like 0:12 or 83 seconds - leave empty for the whole sound)",
                 fg="#666666").pack(side="left", padx=(4, 0))
        srow = tk.Frame(inner)
        srow.pack(fill="x", pady=(8, 0))
        self.status = tk.Label(srow, text="Paste a YouTube or SoundCloud link, or the path of an mp3, then press Add.",
                               anchor="w", justify="left", wraplength=560, fg="#666666")
        self.status.pack(side="left", fill="x", expand=True)
        self.undo_btn = tk.Button(srow, text="Undo", padx=10, command=self.undo_add)
        tk.Label(inner, text="Right-click a sound to rename or delete it. Click the star to make it a favorite.",
                 font=("Segoe UI", 9), fg="#666666", anchor="w").pack(fill="x", pady=(6, 0))

    def _undo_visibility(self):
        if self.last_added and not self.undo_btn.winfo_ismapped():
            self.undo_btn.pack(side="right", padx=(8, 0))
        elif not self.last_added and self.undo_btn.winfo_ismapped():
            self.undo_btn.pack_forget()

    def open_sound_search(self):
        """The window that searches a free library of sound effects and adds the picked ones here."""
        from toolbox_app.tools.soundsearch import SoundSearchWindow
        win = self._search_win
        if win is not None and win.winfo_exists():
            win.lift()
            win.focus_force()
            return win
        self._search_win = SoundSearchWindow(self)
        return self._search_win

    def pick_from_player(self):
        """Open the MP3 Player, click a song, and come back here with it added as a sound."""
        if self.adding:
            return False
        return core.pick_mp3(self, lambda path: self.start_adding([("file", path)]), "a new sound")

    def open_files(self, paths):
        """Many files from the right-click menu: each becomes a sound."""
        files = [str(p) for p in paths if os.path.isfile(str(p))]
        if self.adding or not files:
            return False
        self.start_adding([("file", p) for p in files])
        return True

    def open_file(self, path):
        """From Explorer's right-click Toolbox menu: add this file as a sound."""
        if self.adding or not os.path.isfile(str(path)):
            return False
        self.start_adding([("file", str(path))])
        return True

    def choose_files(self):
        if self.adding:
            return
        paths = filedialog.askopenfilenames(parent=self.winfo_toplevel(), title="Choose sound files",
                                            filetypes=se.AUDIO_TYPES)
        if paths:
            self.start_adding([("file", p) for p in paths])

    def add_clicked(self):
        if self.adding:
            return
        text = self.src_var.get().strip().strip('"')
        if not text:
            self.status.config(text="Paste a link or the path of a file first.", fg="#b42318")
            return
        if se.looks_like_link(text):
            self.start_adding([("url", text)])
        elif os.path.isfile(text):
            self.start_adding([("file", text)])
        else:
            self.status.config(text="That's neither a link (starting with https://) nor a file that exists.",
                               fg="#b42318")

    def start_adding(self, jobs):
        try:
            start, end = se.parse_time(self.start_var.get()), se.parse_time(self.end_var.get())
        except ValueError as e:
            self.status.config(text=str(e), fg="#b42318")
            return
        if start is not None and end is not None and end <= start:
            self.status.config(text="The end time must be after the start time.", fg="#b42318")
            return
        self.adding = True
        self.last_added = []
        self._undo_visibility()
        self.add_btn.config(state="disabled")
        self.file_btn.config(state="disabled")
        self.status.config(text="Adding...", fg="#666666")
        threading.Thread(target=self._add_worker, args=(jobs, start, end), daemon=True).start()

    def _add_worker(self, jobs, start, end):
        tmp = Path(tempfile.mkdtemp(prefix="toolbox_sound_"))
        added = 0
        try:
            for n, (kind, src) in enumerate(jobs, 1):
                label = f"{n}/{len(jobs)} " if len(jobs) > 1 else ""
                source = src
                try:
                    if kind == "url":
                        from toolbox_app.tools.youtube import resolve_link
                        self.post("sb_status", f"{label}Downloading...")
                        real = resolve_link(src)
                        path, title = se.fetch_link(real, tmp, start, end,
                                                    progress=lambda p, l=label: self.post("sb_status", f"{l}Downloading... {p}%"),
                                                    cancelled=self.cancel.is_set)
                        name = se.clean_name(title)
                    elif kind == "sfx":
                        title, landing = self.sfx_meta.get(src, ("Sound", src))
                        self.post("sb_status", f"{label}Downloading...")
                        path = sfx_engine.download(src, tmp, cancelled=self.cancel.is_set)
                        name, source = se.clean_name(title), landing
                    else:
                        path, name = Path(src), se.name_from_path(src)
                    self.post("sb_status", f"{label}Converting...")
                    wav = self.lib.new_wav_path()
                    seconds, cut = se.convert_to_wav(path, wav, start, end)
                    self.post("sb_added", str(wav), name, source, seconds, cut)
                    added += 1
                except (ae.AudioError, sfx_engine.SfxError) as e:
                    shown = self.sfx_meta.get(src, (src,))[0] if kind == "sfx" else (Path(src).name if kind == "file" else src)
                    self.post("sb_error", f"{label}{shown}: {e}")
                except Exception as e:  # noqa: BLE001
                    self.post("sb_error", f"{label}Something went wrong: {e}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            self.post("sb_done", added)

    def handle_message(self, msg):
        if msg and msg[0] == "cable":
            self.voice_page.cable_progress(msg[1], msg[2])
            return
        if msg and msg[0] == "cable_done":
            self.voice_page.cable_done(msg[1], msg[2])
            return
        kind = msg[0]
        if kind == "sb_key":
            self._key_play(msg[1])
        elif kind == "sb_captured":
            self._bind_captured(msg[1], msg[2], msg[3])
        elif kind == "sb_status":
            self.status.config(text=msg[1], fg="#666666")
        elif kind == "sb_added":
            _, wav, name, source, seconds, cut = msg
            item = self.lib.add_wav(wav, name, source, seconds)
            self.last_added.append(item["id"])
            self.search_var.set("")
            self.fav_only.set(False)
            self.refresh_grid(scroll_to=item["id"])
            self.status.config(text=f"Added \"{item['name']}\" ({_mmss(seconds)})."
                                    + (f" Only the first {se.MAX_SECONDS // 60} minutes were kept." if cut else ""),
                               fg="#16a34a")
        elif kind == "sb_error":
            self.status.config(text=msg[1], fg="#b42318")
        elif kind == "sb_done":
            self.adding = False
            self.add_btn.config(state="normal")
            self.file_btn.config(state="normal")
            if msg[1]:
                self.src_var.set("")
                n = len(self.last_added)
                if n > 1:
                    self.status.config(text=f"Added {n} sounds.", fg="#16a34a")
            self._undo_visibility()

    def undo_add(self):
        if self.adding:
            return
        for sid in list(self.last_added):
            if self.mixer is not None:
                self.mixer.stop_sound(sid)
            self.lib.delete(sid)
        n = len(self.last_added)
        self.last_added = []
        self._undo_visibility()
        self.refresh_grid()
        self.status.config(text=f"Removed the sound{'s' if n != 1 else ''} you just added.", fg="#666666")

    # ------------------------------------------------------------------ leaving
    def go_back(self):
        if self.keep_alive:                  # "keep this tool open": sounds and the microphone mix carry on
            self.on_back()
            return
        self.shutdown()
        super().go_back()

    def open_file_in_tab(self, path, tab):
        """Explorer / another tool sends a sound: to the Recorder tab it opens as a track, anywhere else it is added as a sound."""
        if tab == "recorder" and os.path.isfile(str(path)):
            self.notebook.select(self.tab_rec)
            return self.ensure_recorder().open_sound(str(path))
        if tab == "transcribe" and os.path.isfile(str(path)):
            self.notebook.select(self.tab_trans)
            return bool(self.ensure_transcriber().open_file(str(path)))
        return self.open_file(path)

    def shutdown(self):
        r = getattr(self, "recorder_page", None)
        if r is not None:
            r.shutdown()
        self.stop_keys()
        for attr in ("_apply_id", "_save_id", "_capture_job"):
            job = getattr(self, attr, None)
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, attr, None)
        try:
            self.save_settings()
        except tk.TclError:
            pass
        self._stop_mixer()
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
