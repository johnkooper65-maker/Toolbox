"""Clipper: a replay buffer like Medal. Switch it on and Toolbox records the screen in the background; press a key (F8) and the last
seconds become a clip. A second key starts / stops a normal recording. The clips show up as cards with thumbnails, can be favourited,
renamed, opened and cut down with the Video trimmer in one click.

The recording itself is in clipper_engine.py (and can be tested without a screen); this file is the window, the keys and the little
"clip saved" note that slides in over the corner of the screen."""
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import access, clipper_engine as ce, system, theme
from toolbox_app.core import BaseTool, load_config, log_error, open_folder, save_config

CONFIG_KEY = "clipper"
PAGE = 24                                              # cards shown before "Show more"
THUMB_RATIO = 9 / 16
HOTKEY_TITLES = {ce.KEY_SAVE: "Save a clip (the last seconds)", ce.KEY_RECORD: "Start / stop a recording", ce.KEY_SHOW: "Open the Clipper"}
BUFFER_LABELS = {15: "15 seconds", 30: "30 seconds", 60: "1 minute", 120: "2 minutes", 300: "5 minutes"}
HEIGHT_LABELS = {0: "Same as the screen", 1440: "1440p", 1080: "1080p", 720: "720p", 480: "480p"}
QUALITY_LABELS = {"high": "High", "balanced": "Balanced", "small": "Small files"}
TARGET_LABELS = {"screen": "The main screen", "all": "All screens", "window": "One window (by its title)"}
LAYOUT_LABELS = {"grid": "Cards", "list": "List"}
SORT_LABELS = {"newest": "Newest first", "oldest": "Oldest first", "longest": "Longest first", "name": "Name", "favourites": "Favourites first"}
CORNER_LABELS = {"bottom-right": "Bottom right", "bottom-left": "Bottom left", "top-right": "Top right", "top-left": "Top left"}
MAX_REC_LABELS = {10: "10 minutes", 30: "30 minutes", 60: "1 hour", 120: "2 hours"}


def _inverse(labels):
    return {v: k for k, v in labels.items()}


def clock_text(sec):
    sec = int(max(0, round(sec)))
    h, rest = divmod(sec, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def size_text(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def date_text(ts):
    return time.strftime("%d %b %Y, %H:%M", time.localtime(ts))


# =================================================================================== the note that slides in
class ClipToast(tk.Toplevel):
    """'Clip saved' with a picture, in a corner of the screen. It slides in, waits and fades out; it never takes the keyboard from the game."""

    W, H = 330, 96

    def __init__(self, master, title, text, image=None, corner="bottom-right", seconds=4, accent="#7c3aed", actions=(), animate=True, on_close=None):
        super().__init__(master)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.on_close = on_close
        self.corner, self.seconds, self.animate = corner, seconds, animate
        self.closed = False
        self.image = image
        self._after = []
        frame = tk.Frame(self, bg="#14161c", highlightthickness=2, highlightbackground=accent)
        frame.pack(fill="both", expand=True)
        if image is not None:
            tk.Label(frame, image=image, bg="#14161c", bd=0).pack(side="left", padx=(8, 0), pady=8)
        right = tk.Frame(frame, bg="#14161c")
        right.pack(side="left", fill="both", expand=True, padx=10, pady=8)
        self.title_label = tk.Label(right, text=title, bg="#14161c", fg="#ffffff", font=("Segoe UI", 11, "bold"), anchor="w")
        self.title_label.pack(fill="x")
        self.text_label = tk.Label(right, text=text, bg="#14161c", fg="#c9ced8", font=("Segoe UI", 9), anchor="w", justify="left", wraplength=190)
        self.text_label.pack(fill="x")
        row = tk.Frame(right, bg="#14161c")
        row.pack(fill="x", pady=(6, 0))
        self.buttons = []
        for label, cmd in actions:
            b = tk.Button(row, text=label, command=lambda c=cmd: (self.close(), c()), bg=accent, fg="#ffffff", relief="flat", bd=0,
                          activebackground=accent, activeforeground="#ffffff", font=("Segoe UI", 8, "bold"), padx=8, pady=2, cursor="hand2")
            b.pack(side="left", padx=(0, 6))
            self.buttons.append(b)
        for w in (self, frame, right):
            w.bind("<Button-3>", lambda e: self.close())
        self.update_idletasks()
        self.w, self.h = max(self.W, self.winfo_reqwidth()), max(self.H, self.winfo_reqheight())
        self.sx, self.sy = self._target()
        self.geometry(f"{self.w}x{self.h}+{self.sx + (self._dx() if animate else 0)}+{self.sy}")
        if animate:
            self._slide(0)
        self._after.append(self.after(int(seconds * 1000), self._fade))

    def _target(self):
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        m = 24
        x = sw - self.w - m if "right" in self.corner else m
        y = sh - self.h - m - 40 if "bottom" in self.corner else m
        return x, y

    def _dx(self):
        return 60 if "right" in self.corner else -60

    def _slide(self, i):
        if self.closed:
            return
        steps = 8
        k = 1 - (1 - i / steps) ** 3
        dx = int(self._dx() * (1 - k))
        try:
            self.geometry(f"+{self.sx + dx}+{self.sy}")
            self.attributes("-alpha", min(1.0, 0.25 + 0.75 * k))
        except tk.TclError:
            return
        if i < steps:
            self._after.append(self.after(16, lambda: self._slide(i + 1)))

    def _fade(self, i=0):
        if self.closed:
            return
        if not self.animate:
            self.close()
            return
        try:
            self.attributes("-alpha", max(0.0, 1.0 - i / 8))
        except tk.TclError:
            return
        if i >= 8:
            self.close()
        else:
            self._after.append(self.after(30, lambda: self._fade(i + 1)))

    def close(self):
        if self.closed:
            return
        self.closed = True
        for a in self._after:
            try:
                self.after_cancel(a)
            except tk.TclError:
                pass
        try:
            self.destroy()
        except tk.TclError:
            pass
        if self.on_close:
            self.on_close()


# =================================================================================== the tool
class ClipperTool(BaseTool):
    TITLE = "Clipper"
    TABS = [("clips", "Clips"), ("settings", "Settings")]
    # Tests (and nothing else) change these:
    source = None                                       # a made-up picture instead of the screen
    audio_factory = None                                # () -> a sound backend (None: the real one on Windows, no sound elsewhere)
    title_fn = None
    toast_on = True
    opener = None                                       # (path) -> plays a clip
    encoder_cache = None
    keys_factory = None                                 # (on_fire) -> a key watcher

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        raw = load_config().get(CONFIG_KEY)
        self.cfg = ce.clean(raw)
        self.recording = False                          # (the launcher's "busy" flag: the buffer is running, so the tool must not be closed for being idle)
        self.rec = None
        self.starting = False
        self.working = False                            # a clip is being made
        self.keys = None
        self.lib = ce.Library(ce.clips_folder(self.cfg))
        self.thumbs = {}
        self.thumb_q = queue.Queue()
        self.thumb_thread = None
        self.card_widgets = {}                          # path -> {"thumb": Label, "frame": Frame}
        self.shown = PAGE
        self.search_var = tk.StringVar()
        self.fav_var = tk.BooleanVar(value=False)
        self.sort_var = tk.StringVar(value=SORT_LABELS[self.cfg["sort"]])
        self.pal = None
        self.toast = None
        self._loading = False
        self._apply_job = None
        self._lib_job = None
        self._cols = 0
        self.status_text = ""
        self.last_clip = None
        self._build()
        self.apply_keys()
        self.refresh_library()
        self.after(300, self._tick)
        self.start_polling()
        if self.cfg["buffer_on_start"]:
            self.after(600, self.start_buffer)

    # ------------------------------------------------------------------ saving settings
    def save_cfg(self):
        data = load_config()
        data[CONFIG_KEY] = self.cfg
        save_config(data)

    # =============================================================== building the window
    def _build(self):
        body = self.body
        top = tk.Frame(body)
        top._card = True
        top.pack(fill="x", padx=10, pady=(10, 0))
        inner = tk.Frame(top)
        inner.pack(fill="x", padx=14, pady=12)
        row = tk.Frame(inner)
        row.pack(fill="x")
        self.power_btn = tk.Button(row, text="\u25B6  Switch on the replay buffer", font=("Segoe UI", 11, "bold"), padx=16, pady=6, command=self.toggle_buffer)
        self.power_btn._own_style = True
        self.power_btn.pack(side="left")
        info = tk.Frame(row)
        info.pack(side="left", fill="x", expand=True, padx=14)
        self.state_label = tk.Label(info, text="", font=("Segoe UI", 10, "bold"), anchor="w")
        self.state_label.pack(fill="x")
        self.detail_label = tk.Label(info, text="", font=("Segoe UI", 9), fg="#666666", anchor="w", justify="left", wraplength=520)
        self.detail_label.pack(fill="x")
        self.fill = ttk.Progressbar(inner, maximum=100, mode="determinate")
        self.fill.pack(fill="x", pady=(10, 0))
        row2 = tk.Frame(inner)
        row2.pack(fill="x", pady=(10, 0))
        self.save_btn = tk.Button(row2, text="", font=("Segoe UI", 10, "bold"), padx=14, pady=4, command=self.save_clip_now, state="disabled")
        self.save_btn._own_style = True
        self.save_btn.pack(side="left")
        self.rec_btn = tk.Button(row2, text="", padx=12, pady=4, command=self.toggle_recording, state="disabled")
        self.rec_btn.pack(side="left", padx=(8, 0))
        self.rec_label = tk.Label(row2, text="", font=("Segoe UI", 10, "bold"), fg="#e11d48")
        self.rec_label.pack(side="left", padx=10)
        self.meter = tk.Canvas(row2, width=110, height=10, highlightthickness=0, bd=0)
        self.meter.pack(side="right")
        tk.Label(row2, text="Sound", font=("Segoe UI", 8), fg="#666666").pack(side="right", padx=(0, 4))
        # administrator
        self.admin_row = tk.Frame(inner)
        self.admin_row.pack(fill="x", pady=(10, 0))
        self.admin_label = tk.Label(self.admin_row, text="", font=("Segoe UI", 9), anchor="w", justify="left", wraplength=470)
        self.admin_label.pack(side="left", fill="x", expand=True)
        self.admin_btn = tk.Button(self.admin_row, text="Restart Toolbox as administrator", padx=10, pady=2, command=self.ask_admin)
        self.admin_btn.pack(side="right")
        self._show_admin()
        # the tabs
        nb = ttk.Notebook(body)
        nb.pack(fill="both", expand=True, padx=10, pady=10)
        clips, settings = tk.Frame(nb), tk.Frame(nb)
        nb.add(clips, text="  Clips  ")
        nb.add(settings, text="  Settings  ")
        self.notebook = nb
        self.register_tabs(nb, [("clips", clips), ("settings", settings)])
        self._build_clips(clips)
        self._build_settings(settings)
        self._refresh_header()

    def _show_admin(self):
        if ce.is_admin():
            self.admin_label.config(text="Toolbox is running as administrator, so the keys also work in games that run as administrator.")
            self.admin_btn.pack_forget()
        else:
            self.admin_label.config(text="Games that run as administrator (like the Hoyoverse games) ignore keys pressed in programs that don't. "
                                         "If F8 doesn't work in a game, restart Toolbox as administrator.")
            if not self.admin_btn.winfo_manager():
                self.admin_btn.pack(side="right")

    # ------------------------------------------------------------------ the clips tab
    def _build_clips(self, tab):
        bar = tk.Frame(tab)
        bar.pack(fill="x", padx=10, pady=(10, 4))
        tk.Label(bar, text="Search").pack(side="left")
        e = tk.Entry(bar, textvariable=self.search_var, width=22)
        e.pack(side="left", padx=(6, 12))
        self.search_var.trace_add("write", lambda *_: self._later_refresh())
        tk.Checkbutton(bar, text="Favourites", variable=self.fav_var, command=self.refresh_library).pack(side="left", padx=(0, 10))
        self.sort_box = ttk.Combobox(bar, state="readonly", width=16, values=list(SORT_LABELS.values()), textvariable=self.sort_var)
        self.sort_box.pack(side="left")
        self.sort_box.bind("<<ComboboxSelected>>", self._sort_changed)
        self.layout_btn = tk.Button(bar, text="", command=self.toggle_layout, padx=10)
        self.layout_btn.pack(side="right")
        tk.Button(bar, text="Open the folder", command=self.show_folder, padx=10).pack(side="right", padx=6)
        self.size_scale = tk.Scale(bar, from_=140, to=360, orient="horizontal", showvalue=False, length=110, command=self._size_moved)
        self.size_scale.set(self.cfg["card_size"])
        self.size_scale.pack(side="right", padx=6)
        tk.Label(bar, text="Size").pack(side="right")
        self.count_label = tk.Label(tab, text="", font=("Segoe UI", 9), fg="#666666", anchor="w")
        self.count_label.pack(fill="x", padx=12)
        self.lib_frame = tk.Frame(tab)
        self.lib_frame.pack(fill="both", expand=True, padx=8, pady=6)
        self.lib_frame.bind("<Configure>", self._lib_resized)
        self.more_btn = tk.Button(tab, text="Show more", command=self.show_more, padx=12)
        self._set_layout_text()

    def _set_layout_text(self):
        self.layout_btn.config(text="Show as list" if self.cfg["layout"] == "grid" else "Show as cards")

    def _size_moved(self, value):
        if self._loading:
            return
        self.cfg["card_size"] = int(float(value))
        self.save_cfg()
        self._later_refresh(250)

    def _sort_changed(self, _e=None):
        self.cfg["sort"] = _inverse(SORT_LABELS).get(self.sort_var.get(), "newest")
        self.save_cfg()
        self.refresh_library()

    def toggle_layout(self):
        self.cfg["layout"] = "list" if self.cfg["layout"] == "grid" else "grid"
        self.save_cfg()
        self._set_layout_text()
        self.refresh_library()

    def _later_refresh(self, ms=200):
        if self._lib_job is not None:
            try:
                self.after_cancel(self._lib_job)
            except tk.TclError:
                pass
        self._lib_job = self.after(ms, self.refresh_library)

    def _lib_resized(self, _e=None):
        if self.cfg["layout"] != "grid":
            return
        if self._cols and self._columns() != self._cols:
            self._later_refresh(150)

    def _columns(self):
        w = max(200, self.lib_frame.winfo_width())
        return max(1, w // (self.cfg["card_size"] + 16))

    def show_more(self):
        self.shown += PAGE
        self.refresh_library()

    def show_folder(self):
        folder = ce.clips_folder(self.cfg)
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        open_folder(str(folder))

    def refresh_library(self):
        """Draw the clips again (cards or list)."""
        self._lib_job = None
        for w in self.lib_frame.winfo_children():
            w.destroy()
        self.card_widgets = {}
        self.lib.folder = ce.clips_folder(self.cfg)
        rows = self.lib.clips(self.cfg["sort"], self.search_var.get(), self.fav_var.get())
        self.rows = rows
        total = len(rows)
        shown = rows[:self.shown]
        if not rows:
            msg = ("No clips match." if (self.search_var.get().strip() or self.fav_var.get()) else
                   "No clips yet. Switch the replay buffer on, then press %s in your game to keep the last seconds." % self.cfg["hotkeys"][ce.KEY_SAVE]["label"])
            tk.Label(self.lib_frame, text=msg, font=("Segoe UI", 10), fg="#666666", wraplength=520, justify="left").pack(padx=14, pady=24, anchor="w")
        elif self.cfg["layout"] == "grid":
            self._cols = self._columns()
            for i, r in enumerate(shown):
                card = self._make_card(self.lib_frame, r)
                card.grid(row=i // self._cols, column=i % self._cols, padx=6, pady=6, sticky="n")
        else:
            self._cols = 0
            for r in shown:
                self._make_row(self.lib_frame, r).pack(fill="x", padx=4, pady=3)
        self.count_label.config(text=f"{total} clip{'s' if total != 1 else ''}" + (f" (showing {len(shown)})" if total > len(shown) else ""))
        if total > len(shown):
            self.more_btn.pack(pady=(0, 8))
        else:
            self.more_btn.pack_forget()
        self._load_thumbs([r["path"] for r in shown])
        if self.pal is not None:
            theme.apply_theme_tree(self.lib_frame, self.pal)
            self._tint()

    def _meta_text(self, r):
        bits = []
        if r["game"] and self.cfg["show_game"]:
            bits.append(r["game"])
        if r["seconds"]:
            bits.append(clock_text(r["seconds"]))
        bits.append(size_text(r["size"]))
        return "  \u00b7  ".join(bits)

    def _make_card(self, parent, r):
        size = self.cfg["card_size"]
        card = tk.Frame(parent, width=size)
        card._card = True
        inner = tk.Frame(card)
        inner.pack(padx=6, pady=6)
        h = int(size * THUMB_RATIO)
        thumb = tk.Label(inner, image=self._blank(size, h), text="\u25B6", compound="center", font=("Segoe UI", 18), bg="#111111", fg="#555555", cursor="hand2", bd=0)
        thumb._keep_colors = True
        thumb.pack()
        name = tk.Label(inner, text=self._short(r["name"], size), font=("Segoe UI", 9, "bold"), anchor="w", width=0)
        name.pack(fill="x", pady=(6, 0))
        meta = tk.Label(inner, text=self._meta_text(r), font=("Segoe UI", 8), fg="#666666", anchor="w")
        meta.pack(fill="x")
        row = tk.Frame(inner)
        row.pack(fill="x", pady=(4, 0))
        star = tk.Label(row, text="\u2605" if r["favourite"] else "\u2606", font=("Segoe UI", 13), cursor="hand2", fg="#f59e0b" if r["favourite"] else "#888888")
        star._fg_override = "#f59e0b" if r["favourite"] else None
        star.pack(side="left")
        star.bind("<Button-1>", lambda e, p=r["path"], on=not r["favourite"]: self.set_favourite(p, on))
        tk.Button(row, text="\u2702 Trim", padx=6, pady=0, font=("Segoe UI", 8), command=lambda p=r["path"]: self.quick_trim(p)).pack(side="right")
        tk.Button(row, text="\u25B6 Play", padx=6, pady=0, font=("Segoe UI", 8), command=lambda p=r["path"]: self.play(p)).pack(side="right", padx=4)
        self.card_widgets[r["path"]] = {"thumb": thumb, "frame": card, "w": size, "h": h}
        for w in (card, inner, thumb, name, meta):
            w.bind("<Double-Button-1>", lambda e, p=r["path"]: self.play(p))
            w.bind("<Button-3>", lambda e, p=r["path"]: self.clip_menu(e, p))
        thumb.bind("<Button-1>", lambda e, p=r["path"]: self.play(p))
        card.bind("<Enter>", lambda e, c=card: self._hover(c, True))
        card.bind("<Leave>", lambda e, c=card: self._hover(c, False))
        return card

    def _make_row(self, parent, r):
        row = tk.Frame(parent)
        row._card = True
        inner = tk.Frame(row)
        inner.pack(fill="x", padx=8, pady=6)
        w, h = 112, 63
        thumb = tk.Label(inner, text="\u25B6", font=("Segoe UI", 12), bg="#111111", fg="#555555", cursor="hand2", compound="center", image=self._blank(w, h), bd=0)
        thumb._keep_colors = True
        thumb.pack(side="left")
        mid = tk.Frame(inner)
        mid.pack(side="left", fill="x", expand=True, padx=10)
        name = tk.Label(mid, text=r["name"], font=("Segoe UI", 10, "bold"), anchor="w")
        name.pack(fill="x")
        meta = tk.Label(mid, text=self._meta_text(r) + "  \u00b7  " + date_text(r["mtime"]), font=("Segoe UI", 8), fg="#666666", anchor="w")
        meta.pack(fill="x")
        star = tk.Label(inner, text="\u2605" if r["favourite"] else "\u2606", font=("Segoe UI", 14), cursor="hand2", fg="#f59e0b" if r["favourite"] else "#888888")
        star._fg_override = "#f59e0b" if r["favourite"] else None
        star.pack(side="right", padx=6)
        star.bind("<Button-1>", lambda e, p=r["path"], on=not r["favourite"]: self.set_favourite(p, on))
        tk.Button(inner, text="\u2702 Trim", padx=8, command=lambda p=r["path"]: self.quick_trim(p)).pack(side="right", padx=4)
        tk.Button(inner, text="\u25B6 Play", padx=8, command=lambda p=r["path"]: self.play(p)).pack(side="right", padx=4)
        self.card_widgets[r["path"]] = {"thumb": thumb, "frame": row, "w": w, "h": h}
        for wd in (row, inner, mid, thumb, name, meta):
            wd.bind("<Double-Button-1>", lambda e, p=r["path"]: self.play(p))
            wd.bind("<Button-3>", lambda e, p=r["path"]: self.clip_menu(e, p))
        row.bind("<Enter>", lambda e, c=row: self._hover(c, True))
        row.bind("<Leave>", lambda e, c=row: self._hover(c, False))
        return row

    @staticmethod
    def _short(text, size):
        n = max(10, size // 8)
        return text if len(text) <= n else text[:n - 1] + "\u2026"

    def _blank(self, w, h):
        key = ("blank", w, h)
        if key not in self.thumbs:
            self.thumbs[key] = tk.PhotoImage(width=w, height=h)
        return self.thumbs[key]

    def _hover(self, frame, on):
        try:
            pal = self.pal or theme.PALETTES["dark"]
            colour = self.cfg["accent"] if on else pal["border"]
            frame.configure(highlightbackground=colour, highlightcolor=colour, highlightthickness=2 if on else 1)
        except tk.TclError:
            pass

    def _tint(self):
        """The accent colour on the big buttons."""
        acc = self.cfg["accent"]
        on = self.rec is not None
        self.power_btn.config(bg="#dc2626" if on else acc, fg="#ffffff", activebackground="#b91c1c" if on else acc, activeforeground="#ffffff", relief="flat", bd=0)
        self.save_btn.config(bg=acc if self.save_btn["state"] == "normal" else (self.pal or {}).get("button", "#2b313b"),
                             fg="#ffffff" if self.save_btn["state"] == "normal" else (self.pal or {}).get("muted", "#9aa3af"),
                             activebackground=acc, activeforeground="#ffffff", relief="flat", bd=0)
        try:
            self.fill.configure(style="Clipper.Horizontal.TProgressbar")
            s = ttk.Style(self)
            s.configure("Clipper.Horizontal.TProgressbar", background=acc)
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ thumbnails
    def _load_thumbs(self, paths):
        todo = [p for p in paths]
        for p in todo:
            if (p, self.card_widgets[p]["w"]) in self.thumbs:
                self._put_thumb(p)
        need = [p for p in todo if (p, self.card_widgets[p]["w"]) not in self.thumbs]
        for p in need:
            self.thumb_q.put(p)
        if need and (self.thumb_thread is None or not self.thumb_thread.is_alive()):
            self.thumb_thread = threading.Thread(target=self._thumb_worker, daemon=True)
            self.thumb_thread.start()

    def _thumb_worker(self):
        while self.alive:
            try:
                p = self.thumb_q.get(timeout=1.0)
            except queue.Empty:
                return
            try:
                img = self.lib.thumbnail(p)
            except Exception:                                    # noqa: BLE001
                img = None
            self.post("thumb", p, img)

    def _put_thumb(self, path):
        info = self.card_widgets.get(path)
        if not info:
            return
        photo = self.thumbs.get((path, info["w"]))
        if photo is not None:
            try:
                info["thumb"].configure(image=photo, text="")
            except tk.TclError:
                pass

    def _store_thumb(self, path, img):
        info = self.card_widgets.get(path)
        if info is None or img is None:
            return
        from PIL import Image, ImageTk
        w, h = info["w"], info["h"]
        pic = img.copy()
        pic.thumbnail((w, h))
        canvas = Image.new("RGB", (w, h), "#111111")
        canvas.paste(pic, ((w - pic.width) // 2, (h - pic.height) // 2))
        self.thumbs[(path, w)] = ImageTk.PhotoImage(canvas)
        self._put_thumb(path)

    # ------------------------------------------------------------------ one clip
    def clip_menu(self, event, path):
        fav = bool(self.lib.info(path).get("favourite"))
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Play", command=lambda: self.play(path))
        m.add_command(label="Quick trim (Video trimmer)", command=lambda: self.quick_trim(path))
        m.add_separator()
        m.add_command(label="Remove from favourites" if fav else "Add to favourites", command=lambda: self.set_favourite(path, not fav))
        m.add_command(label="Rename\u2026", command=lambda: self.rename(path))
        m.add_command(label="Show in folder", command=lambda: open_folder(str(Path(path).parent)))
        m.add_command(label="Copy the file path", command=lambda: self.copy_path(path))
        m.add_separator()
        m.add_command(label="Delete\u2026", command=lambda: self.delete(path))
        self.menu = m
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    def play(self, path):
        """Open a clip in Toolbox's own viewer, whatever Windows has as the default video program (that setting is never touched)."""
        if type(self).opener is not None:
            return type(self).opener(path)
        try:
            from toolbox_app import viewer
            viewer.spawn_view(path)
        except Exception:                                        # noqa: BLE001
            messagebox.showinfo("Clipper", "That clip could not be opened.", parent=self)
        return True

    def quick_trim(self, path):
        """Open the clip in the Video trimmer (the same tool as always) so it can be cut down."""
        if not os.path.isfile(path):
            self.say("That clip is not there any more.")
            return False
        system.requests.put("openfile:Video trimmer|" + path)
        return True

    def set_favourite(self, path, on):
        self.lib.set_favourite(path, on)
        self.refresh_library()

    def copy_path(self, path):
        try:
            self.clipboard_clear()
            self.clipboard_append(path)
        except tk.TclError:
            pass

    def rename(self, path, new_name=None):
        from tkinter import simpledialog
        if new_name is None:
            new_name = simpledialog.askstring("Rename the clip", "New name:", initialvalue=Path(path).stem, parent=self)
        if not new_name:
            return None
        try:
            new = self.lib.rename(path, new_name)
        except ce.ClipperError as e:
            messagebox.showinfo("Clipper", str(e), parent=self)
            return None
        self.refresh_library()
        return new

    def delete(self, path, confirm=True):
        if confirm and not messagebox.askyesno("Delete the clip?", f"Delete \"{Path(path).name}\" from your computer?\n\nThis cannot be undone.",
                                               icon="warning", default="no", parent=self):
            return False
        try:
            self.lib.delete(path)
        except ce.ClipperError as e:
            messagebox.showinfo("Clipper", str(e), parent=self)
            return False
        self.refresh_library()
        return True

    # =============================================================== the settings tab
    def _build_settings(self, tab):
        self.vars = {}

        def section(title, note=""):
            box = tk.Frame(tab)
            box._card = True
            box.pack(fill="x", padx=10, pady=(10, 0))
            inner = tk.Frame(box)
            inner.pack(fill="x", padx=14, pady=10)
            tk.Label(inner, text=title, font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")
            if note:
                tk.Label(inner, text=note, font=("Segoe UI", 9), fg="#666666", anchor="w", justify="left", wraplength=560).pack(fill="x", pady=(2, 4))
            return inner

        def line(parent, label):
            r = tk.Frame(parent)
            r.pack(fill="x", pady=3)
            tk.Label(r, text=label, width=24, anchor="w").pack(side="left")
            return r

        def choice(parent, label, key, labels, width=26):
            r = line(parent, label)
            var = tk.StringVar(value=labels.get(self.cfg[key], str(self.cfg[key])))
            box = ttk.Combobox(r, state="readonly", width=width, values=list(labels.values()), textvariable=var)
            box.pack(side="left")
            back = _inverse(labels)
            box.bind("<<ComboboxSelected>>", lambda e, k=key, v=var, b=back: self.set_value(k, b[v.get()]))
            self.vars[key] = (var, labels)
            return box

        def check(parent, label, key, note=""):
            var = tk.BooleanVar(value=bool(self.cfg[key]))
            c = tk.Checkbutton(parent, text=label, variable=var, command=lambda k=key, v=var: self.set_value(k, bool(v.get())), anchor="w")
            c.pack(fill="x", pady=1)
            self.vars[key] = (var, None)
            return c

        box = section("The replay buffer", "Toolbox keeps this much of the latest screen in small temporary files and throws the oldest away. Press the key to keep it as a clip.")
        choice(box, "How much to keep", "buffer_seconds", BUFFER_LABELS)
        choice(box, "Smoothness (frames/second)", "fps", {f: str(f) for f in ce.FPS_CHOICES})
        check(box, "Use the fast screen grabber above 60 frames a second", "fast_grabber")
        tk.Label(box, text="Above 60 frames a second the main screen is recorded with Windows' desktop duplication (the normal grabber can't keep up). "
                 "If a recording does not start at 90 - 240, untick this or pick 60.", font=("Segoe UI", 8), fg="#666666", anchor="w", justify="left", wraplength=560).pack(fill="x")
        choice(box, "Picture size", "height", HEIGHT_LABELS)
        choice(box, "Quality", "quality", QUALITY_LABELS)
        self.encoder_box = choice(box, "Video encoder", "encoder", {k: ce.ENCODER_NAMES[k] for k in ce.ENCODER_CHOICES})
        self.encoder_note = tk.Label(box, text="Checking what this PC can do\u2026", font=("Segoe UI", 8), fg="#666666", anchor="w")
        self.encoder_note.pack(fill="x")
        check(box, "Switch the replay buffer on when the Clipper opens", "buffer_on_start")
        tk.Label(box, text="To have it ready as soon as Toolbox starts: right-click the Clipper tile in the menu and choose \"Launch when Toolbox launches\".",
                 font=("Segoe UI", 8), fg="#666666", anchor="w", justify="left", wraplength=560).pack(fill="x")
        choice(box, "A recording stops after", "max_record_minutes", MAX_REC_LABELS)

        box = section("What to record")
        choice(box, "Record", "target", TARGET_LABELS)
        r = line(box, "Window title")
        self.title_var = tk.StringVar(value=self.cfg["window_title"])
        e = tk.Entry(r, textvariable=self.title_var, width=30)
        e.pack(side="left")
        self.title_var.trace_add("write", lambda *_: self.set_value("window_title", self.title_var.get()))
        tk.Label(r, text="(only for \"One window\": the title in the title bar)", font=("Segoe UI", 8), fg="#666666").pack(side="left", padx=8)
        check(box, "Show the mouse pointer", "cursor")

        box = section("Sound")
        check(box, "The computer's sound (what you hear)", "audio_system")
        check(box, "My microphone", "audio_mic")
        r = line(box, "Which microphone")
        self.mic_names = ["The computer's default"]
        self.mic_var = tk.StringVar(value=self.cfg.get("mic_device") or self.mic_names[0])
        self.mic_box = ttk.Combobox(r, state="readonly", width=40, values=self.mic_names, textvariable=self.mic_var)
        self.mic_box.pack(side="left")
        self.mic_box.bind("<<ComboboxSelected>>", lambda e: self.set_value("mic_device", "" if self.mic_var.get() == self.mic_names[0] else self.mic_var.get()))
        tk.Button(r, text="Look again", padx=8, command=self.fill_mics).pack(side="left", padx=6)
        self.fill_mics()
        r = line(box, "Computer sound volume")
        self.sys_gain = tk.Scale(r, from_=0, to=200, orient="horizontal", length=200, showvalue=True, command=lambda v: self.set_value("system_gain", float(v) / 100))
        self.sys_gain.set(int(self.cfg["system_gain"] * 100))
        self.sys_gain.pack(side="left")
        r = line(box, "Microphone volume")
        self.mic_gain = tk.Scale(r, from_=0, to=200, orient="horizontal", length=200, showvalue=True, command=lambda v: self.set_value("mic_gain", float(v) / 100))
        self.mic_gain.set(int(self.cfg["mic_gain"] * 100))
        self.mic_gain.pack(side="left")

        box = section("Keys", "These work in every program while the replay buffer is on. A letter needs Ctrl, Alt or Shift with it; function keys (F1\u2013F12) can be used alone.")
        self.key_labels = {}
        for name, title in HOTKEY_TITLES.items():
            r = line(box, title)
            lab = tk.Label(r, text=self.cfg["hotkeys"][name]["label"], width=14, font=("Segoe UI", 10, "bold"), anchor="w")
            lab.pack(side="left")
            self.key_labels[name] = lab
            tk.Button(r, text="Change\u2026", padx=8, command=lambda n=name: self.change_key(n)).pack(side="left")
            tk.Button(r, text="Reset", padx=8, command=lambda n=name: self.reset_key(n)).pack(side="left", padx=6)
        self.key_note = tk.Label(box, text="", font=("Segoe UI", 8), fg="#666666", anchor="w", justify="left", wraplength=560)
        self.key_note.pack(fill="x")

        box = section("The \"clip saved\" note")
        check(box, "Show a note when a clip is saved", "toast")
        choice(box, "Where", "toast_corner", CORNER_LABELS)
        r = line(box, "Stays for (seconds)")
        self.toast_scale = tk.Scale(r, from_=1, to=15, orient="horizontal", length=200, command=lambda v: self.set_value("toast_seconds", int(float(v))))
        self.toast_scale.set(self.cfg["toast_seconds"])
        self.toast_scale.pack(side="left")
        check(box, "Play a little sound", "toast_sound")
        tk.Button(box, text="Show a test note", padx=10, command=self.test_toast).pack(anchor="w", pady=(4, 0))

        box = section("Looks")
        choice(box, "Clips are shown as", "layout", LAYOUT_LABELS)
        r = line(box, "Accent colour")
        self.swatches = []
        for colour in ce.ACCENTS:
            b = tk.Button(r, bg=colour, activebackground=colour, width=2, relief="flat", bd=0, cursor="hand2", command=lambda c=colour: self.set_value("accent", c))
            b._own_style = True
            b.pack(side="left", padx=2)
            self.swatches.append(b)
        check(box, "Show the game's name on the clips", "show_game")

        box = section("Where the clips go")
        r = tk.Frame(box)
        r.pack(fill="x")
        self.folder_var = tk.StringVar(value=str(ce.clips_folder(self.cfg)))
        tk.Entry(r, textvariable=self.folder_var, state="readonly", width=56).pack(side="left", fill="x", expand=True)
        tk.Button(r, text="Choose\u2026", padx=8, command=self.choose_folder).pack(side="left", padx=6)
        tk.Button(r, text="Default", padx=8, command=lambda: self.set_folder("")).pack(side="left")
        tk.Label(tab, text="", height=1).pack()
        self._show_key_note()
        self.after(200, self._detect_async)

    def _detect_async(self):
        def work():
            try:
                found = type(self).encoder_cache or ce.detect_encoders()
            except Exception:                                    # noqa: BLE001
                found = []
            self.post("encoders", found)
        threading.Thread(target=work, daemon=True).start()

    def set_value(self, key, value):
        """A setting was changed: save it, and apply what needs applying."""
        if self._loading:
            return
        self.cfg[key] = value
        self.cfg = ce.clean(self.cfg)
        self.save_cfg()
        if key in ("accent",):
            self._tint()
            self.refresh_library()
        if key in ("layout", "show_game"):
            self._set_layout_text()
            self.refresh_library()
        if key in ("buffer_seconds", "fps", "height", "quality", "encoder", "target", "window_title", "cursor", "audio_system", "audio_mic", "system_gain", "mic_gain"):
            if key in ("system_gain", "mic_gain") and self.rec is not None and self.rec.mixer is not None:
                self.rec.mixer.set_gain("system" if key == "system_gain" else "mic", value)
            else:
                self._restart_soon()
        self._refresh_header()

    def _restart_soon(self):
        """A setting that changes the recording was changed while the buffer is on: start it again with the new settings (a moment after the last change)."""
        if self.rec is None:
            return
        if self._apply_job is not None:
            try:
                self.after_cancel(self._apply_job)
            except tk.TclError:
                pass
        self._apply_job = self.after(900, self._restart_buffer)

    def _restart_buffer(self):
        self._apply_job = None
        if self.rec is not None and not self.rec.recording:
            self.stop_buffer()
            self.after(250, self.start_buffer)

    # ------------------------------------------------------------------ the keys
    def apply_keys(self):
        """Watch the keyboard while the replay buffer is on."""
        if self.keys is None:
            factory = type(self).keys_factory
            if factory is not None:
                self.keys = factory(self._key_fired)
            elif sys.platform.startswith("win") or os.environ.get("TOOLBOX_CLIPPER_KEYS"):
                self.keys = ce.ClipKeys(self._key_fired)
        if self.keys is not None:
            self.keys.apply(self.cfg["hotkeys"])
            if self.rec is not None or self.starting:
                self.keys.start()

    def _key_fired(self, name):
        self.q.put(("key", name))

    def _show_key_note(self):
        if self.keys is None and not (sys.platform.startswith("win") or os.environ.get("TOOLBOX_CLIPPER_KEYS")):
            self.key_note.config(text="Keys in other programs only work on Windows.")
        elif not ce.ClipKeys.available() and type(self).keys_factory is None:
            self.key_note.config(text="The keyboard library (pynput) isn't available in this build, so the keys only work while the Clipper is in front.")
        else:
            self.key_note.config(text="")

    def change_key(self, name):
        win = tk.Toplevel(self)
        win.title("New key")
        win.transient(self.winfo_toplevel())
        win.geometry("340x130")
        tk.Label(win, text=f"Press the new key for\n\"{HOTKEY_TITLES[name]}\"", font=("Segoe UI", 10)).pack(pady=(14, 4))
        note = tk.Label(win, text="Esc cancels.", fg="#666666")
        note.pack()
        win.grab_set()
        win.focus_force()
        self.key_window = win

        def pressed(e):
            if e.keysym == "Escape":
                win.destroy()
                return "break"
            combo = ce.combo_from_tk(e.keysym, e.state)
            if combo is None:
                note.config(text="Use a function key (F1\u2013F12), or Ctrl / Alt / Shift with a letter.")
                return "break"
            hk = dict(self.cfg["hotkeys"])
            for other, k in hk.items():
                if other != name and k["id"] == combo["id"]:
                    note.config(text=f"{combo['label']} is already used for \"{HOTKEY_TITLES[other]}\".")
                    return "break"
            hk[name] = combo
            self.set_hotkey(name, combo)
            win.destroy()
            return "break"
        win.bind("<KeyPress>", pressed)

    def set_hotkey(self, name, combo):
        hk = dict(self.cfg["hotkeys"])
        hk[name] = combo
        self.cfg["hotkeys"] = hk
        self.cfg = ce.clean(self.cfg)
        self.save_cfg()
        self.key_labels[name].config(text=self.cfg["hotkeys"][name]["label"])
        self.apply_keys()
        self._refresh_header()
        return self.cfg["hotkeys"][name]

    def reset_key(self, name):
        taken = {k["id"] for n, k in self.cfg["hotkeys"].items() if n != name}
        default = ce.DEFAULTS["hotkeys"][name]
        if default["id"] in taken:
            messagebox.showinfo("Clipper", f"{default['label']} is used by another key now. Change that one first.", parent=self)
            return False
        self.set_hotkey(name, dict(default))
        return True

    def choose_folder(self):
        path = filedialog.askdirectory(parent=self, title="Where should the clips go?", initialdir=str(ce.clips_folder(self.cfg)))
        if path:
            self.set_folder(path)

    def set_folder(self, path):
        self.cfg["folder"] = path
        self.save_cfg()
        self.folder_var.set(str(ce.clips_folder(self.cfg)))
        self.shown = PAGE
        self.refresh_library()

    # =============================================================== the buffer
    def toggle_buffer(self):
        if self.rec is not None or self.starting:
            self.stop_buffer()
        else:
            self.start_buffer()

    def start_buffer(self):
        if self.rec is not None or self.starting:
            return
        self.starting = True
        self._refresh_header()
        cfg = dict(self.cfg)

        def work():
            try:
                enc = type(self).encoder_cache
                if enc is None:
                    enc = type(self).encoder_cache = ce.detect_encoders()
                backend = None
                if cfg["audio_system"] or cfg["audio_mic"]:
                    factory = type(self).audio_factory if type(self).audio_factory is not None else self._real_backend
                    backend = factory()
                rec = ce.Recorder(cfg, source=type(self).source, audio_backend=backend, title_fn=self._game_title, encoders=enc)
                rec.start()
                self.post("started", rec)
            except ce.ClipperError as e:
                self.post("start_failed", str(e))
            except Exception as e:                                # noqa: BLE001
                log_error()
                self.post("start_failed", f"The replay buffer could not start: {e}")
        threading.Thread(target=work, daemon=True).start()

    def fill_mics(self):
        """Lists the microphones in the background (opening the sound library can take a moment)."""
        def work():
            names = []
            try:
                factory = type(self).audio_factory if type(self).audio_factory is not None else self._real_backend
                backend = factory()
                if backend is not None:
                    names = [d.name for d in backend.inputs()]
            except Exception:                                     # noqa: BLE001
                names = []
            self.post("mics", names)
        threading.Thread(target=work, daemon=True).start()

    def _show_mics(self, names):
        first = "The computer's default"
        chosen = self.cfg.get("mic_device") or ""
        if chosen and chosen not in names:
            names = names + [chosen]                              # a microphone that is not plugged in right now stays in the list
        self.mic_names = [first] + list(names)
        try:
            self.mic_box.config(values=self.mic_names)
            self.mic_var.set(chosen or first)
        except tk.TclError:
            pass

    @staticmethod
    def _real_backend():
        from toolbox_app import audio_engine as ae
        if ae.library_problem():
            return None
        try:
            return ae.PawBackend()
        except Exception:                                         # noqa: BLE001
            return None

    def _game_title(self):
        fn = type(self).title_fn or ce.foreground_title
        t = fn() or ""
        return "" if t.lower().startswith("toolbox") else t

    def stop_buffer(self):
        rec, self.rec = self.rec, None
        self.recording = False
        self.starting = False
        if rec is not None:
            if rec.recording:
                self._finish_recording(rec)
            threading.Thread(target=rec.cleanup, daemon=True).start()
        if self.keys is not None:
            self.keys.stop()
        self.status_text = "The replay buffer is off."
        self._refresh_header()

    def _finish_recording(self, rec):
        try:
            res = rec.stop_recording()
        except ce.ClipperError:
            res = None
        if res:
            self._after_clip(res[0], res[1], "recording")

    # ------------------------------------------------------------------ clips
    def save_clip_now(self):
        if self.rec is None:
            self.say("The replay buffer is off. Switch it on first.")
            return False
        if self.working:
            return False
        self.working = True
        rec = self.rec

        def work():
            try:
                path, title = rec.save_clip()
                self.post("clip", path, title, "clip")
            except ce.ClipperError as e:
                self.post("clip_failed", str(e))
            except Exception as e:                                # noqa: BLE001
                log_error()
                self.post("clip_failed", f"The clip could not be saved: {e}")
        threading.Thread(target=work, daemon=True).start()
        return True

    def toggle_recording(self):
        rec = self.rec
        if rec is None:
            self.say("The replay buffer is off. Switch it on first.")
            return False
        if self.working:
            return False
        if not rec.recording:
            try:
                rec.start_recording()
            except ce.ClipperError as e:
                self.say(str(e))
                return False
            self._refresh_header()
            return True
        self.working = True

        def work():
            try:
                res = rec.stop_recording()
                if res:
                    self.post("clip", res[0], res[1], "recording")
                else:
                    self.post("clip_failed", "There was no recording to save.")
            except ce.ClipperError as e:
                self.post("clip_failed", str(e))
            except Exception as e:                                # noqa: BLE001
                log_error()
                self.post("clip_failed", f"The recording could not be saved: {e}")
        threading.Thread(target=work, daemon=True).start()
        self._refresh_header()
        return True

    def _after_clip(self, path, title, kind):
        secs = ce.probe_seconds(path)
        self.lib.note(path, title, secs, kind)
        self.last_clip = path
        self.say(("Recording" if kind == "recording" else "Clip") + f" saved: {Path(path).name}")
        self.shown = max(self.shown, PAGE)
        self.refresh_library()
        if self.cfg["toast"] and type(self).toast_on:
            self.show_toast(path, kind, secs)
        if self.cfg["toast_sound"]:
            self._beep()

    @staticmethod
    def _beep():
        try:
            import winsound
            winsound.MessageBeep(0x40)
        except Exception:                                          # noqa: BLE001
            pass

    def show_toast(self, path, kind="clip", secs=0.0):
        if self.toast is not None:
            self.toast.close()
        from PIL import ImageTk
        img = None
        try:
            pic = self.lib.thumbnail(path)
            if pic is not None:
                pic = pic.copy()
                pic.thumbnail((120, 68))
                img = ImageTk.PhotoImage(pic)
        except Exception:                                         # noqa: BLE001
            img = None
        what = "Recording saved" if kind == "recording" else "Clip saved"
        text = (f"{clock_text(secs)}  \u00b7  " if secs else "") + Path(path).name
        try:
            self.toast = ClipToast(self, what, text, img, self.cfg["toast_corner"], self.cfg["toast_seconds"], self.cfg["accent"],
                                   actions=[("\u2702 Trim", lambda p=path: self.quick_trim(p)), ("Show", lambda p=path: open_folder(str(Path(p).parent)))],
                                   animate=not access.reduce_motion(), on_close=lambda: setattr(self, "toast", None))
        except tk.TclError:
            self.toast = None

    def test_toast(self):
        if self.toast is not None:
            self.toast.close()
        try:
            self.toast = ClipToast(self, "Clip saved", "This is how the note looks.", None, self.cfg["toast_corner"], self.cfg["toast_seconds"], self.cfg["accent"],
                                   actions=[("\u2702 Trim", lambda: None)], animate=not access.reduce_motion(), on_close=lambda: setattr(self, "toast", None))
        except tk.TclError:
            self.toast = None

    # ------------------------------------------------------------------ administrator
    def ask_admin(self):
        if ce.is_admin():
            return False
        if not messagebox.askyesno("Restart as administrator?",
                                   "Toolbox will close and start again with administrator rights (Windows asks you to confirm).\n\n"
                                   "Do this when the keys don't work in a game that runs as administrator.\n\nContinue?",
                                   icon="question", parent=self):
            return False
        system.requests.put("restart:admin")
        return True

    # =============================================================== messages and the header
    def say(self, text):
        self.status_text = text
        self._refresh_header()

    def handle_message(self, msg):
        kind = msg[0]
        if kind == "started":
            if self.starting:
                self.rec = msg[1]
                self.recording = True
                self.starting = False
                self.status_text = ""
                self.apply_keys()
                if self.keys is not None:
                    self.keys.start()
                if self.rec.warning:
                    self.status_text = self.rec.warning
                if not self.keep_alive and self.keep_open_request is not None:
                    self.ask_keep_running()
            else:                                               # switched off while it was starting
                threading.Thread(target=msg[1].cleanup, daemon=True).start()
            self._refresh_header()
        elif kind == "start_failed":
            self.starting = False
            self.status_text = msg[1]
            self._refresh_header()
        elif kind == "clip":
            self.working = False
            self._after_clip(msg[1], msg[2], msg[3])
            self._refresh_header()
        elif kind == "clip_failed":
            self.working = False
            self.say(msg[1])
        elif kind == "thumb":
            self._store_thumb(msg[1], msg[2])
        elif kind == "key":
            if msg[1] == ce.KEY_SAVE:
                self.save_clip_now()
            elif msg[1] == ce.KEY_RECORD:
                self.toggle_recording()
            elif msg[1] == ce.KEY_SHOW:
                system.requests.put("open:Clipper")
        elif kind == "mics":
            self._show_mics(msg[1])
        elif kind == "encoders":
            found = msg[1]
            type(self).encoder_cache = type(self).encoder_cache or (found or None)
            names = [ce.ENCODER_NAMES[k] for k in found if k != "cpu"]
            if not found:
                self.encoder_note.config(text="ffmpeg wasn't found, so nothing can be recorded. Run build.bat again.")
            elif names:
                self.encoder_note.config(text="This PC can use: " + ", ".join(names) + ". Automatic picks the best one; the graphics card makes recording nearly free.")
            else:
                self.encoder_note.config(text="No graphics-card encoder was found, so the processor is used (fine for most games at 30 frames/second).")

    def ask_keep_running(self):
        """The keys and the buffer only work while the Clipper runs: offer to keep it running behind the menu (asked once)."""
        if getattr(self, "_bg_asked", False) or not self.alive:
            return
        self._bg_asked = True
        try:
            keep = messagebox.askyesno("Keep the Clipper running?",
                                       "The replay buffer only works while the Clipper is running.\n\nKeep it running in the background, so your keys still "
                                       "save clips after you go back to the menu or use another tool?\n\nYou can change this any time: right-click the Clipper in "
                                       "the menu and switch \"Keep open when I go back to the menu\" on or off.",
                                       icon="question", default="yes", parent=self.winfo_toplevel())
        except tk.TclError:
            return
        if keep:
            try:
                self.keep_open_request(True)
            except Exception:                                      # noqa: BLE001
                pass

    def _refresh_header(self):
        on = self.rec is not None
        save_key = self.cfg["hotkeys"][ce.KEY_SAVE]["label"]
        rec_key = self.cfg["hotkeys"][ce.KEY_RECORD]["label"]
        secs = self.cfg["buffer_seconds"]
        if self.starting:
            self.power_btn.config(text="Starting\u2026", state="disabled")
            self.state_label.config(text="Starting the replay buffer\u2026")
        else:
            self.power_btn.config(text=("\u25A0  Switch off the replay buffer" if on else "\u25B6  Switch on the replay buffer"), state="normal")
            self.state_label.config(text=("Replay buffer is ON" if on else "Replay buffer is off"))
        if on:
            detail = f"Keeping the last {BUFFER_LABELS.get(secs, str(secs) + ' s').lower()}. "
            if self.rec.encoder:
                detail += "Encoder: " + ce.ENCODER_NAMES.get(self.rec.encoder, self.rec.encoder) + ". "
        else:
            detail = "Switch it on, then play. Press %s to keep the last %s." % (save_key, BUFFER_LABELS.get(secs, str(secs) + " s").lower())
        if self.status_text:
            detail = self.status_text + ("  " + detail if on else "")
        self.detail_label.config(text=detail.strip())
        self.save_btn.config(text=f"\u2702  Save the last {BUFFER_LABELS.get(secs, str(secs) + ' s').lower()}  ({save_key})", state="normal" if on and not self.working else "disabled")
        recording = on and self.rec.recording
        self.rec_btn.config(text=(f"\u25A0 Stop recording  ({rec_key})" if recording else f"\u25CF Start recording  ({rec_key})"), state="normal" if on and not self.working else "disabled")
        if not recording:
            self.rec_label.config(text="")
        self._tint()

    def _tick(self):
        if not self.alive:
            return
        try:
            rec = self.rec
            if rec is not None:
                prob = rec.problem()
                if prob:
                    self.stop_buffer()
                    self.status_text = prob
                    self._refresh_header()
                else:
                    have = rec.buffered_seconds()
                    self.fill.configure(value=min(100.0, 100.0 * have / max(1, self.cfg["buffer_seconds"])))
                    if rec.recording:
                        self.rec_label.config(text="\u25CF REC " + clock_text(rec.record_seconds()))
                    elif self.rec_label.cget("text"):
                        self._refresh_header()
                    if rec.warning and rec.warning not in self.status_text:
                        self.status_text = rec.warning
                        self._refresh_header()
                    self._draw_meter(rec.levels())
            else:
                self.fill.configure(value=0)
                self._draw_meter({})
        except tk.TclError:
            return
        self._tick_job = self.after(500, self._tick)

    def _draw_meter(self, levels):
        c = self.meter
        c.delete("all")
        pal = self.pal or theme.PALETTES["dark"]
        c.configure(bg=pal["bg"])
        c.create_rectangle(0, 0, 110, 10, fill=pal["button"], outline="")
        lv = max(levels.values()) if levels else 0.0
        c.create_rectangle(0, 0, int(110 * min(1.0, lv * 1.4)), 10, fill=self.cfg["accent"], outline="")

    # =============================================================== launcher hooks
    def apply_theme_extras(self, pal):
        self.pal = pal
        self._tint()
        for b, colour in zip(self.swatches, ce.ACCENTS):
            b.configure(bg=colour, activebackground=colour, highlightthickness=2 if colour == self.cfg["accent"] else 0,
                        highlightbackground=pal["fg"], highlightcolor=pal["fg"])
        for info in self.card_widgets.values():
            info["thumb"].configure(bg="#111111")

    def is_working(self):
        return bool(self.rec is not None or self.starting or self.working or super().is_working())

    def needs_saving(self):
        return bool(self.rec is not None and self.rec.recording)

    def save_for_close(self):
        rec = self.rec
        if rec is None or not rec.recording:
            return True
        try:
            res = rec.stop_recording()
        except ce.ClipperError:
            return False
        if res:
            self.lib.note(res[0], res[1], ce.probe_seconds(res[0]), "recording")
        return True

    def go_back(self):
        if self.keep_alive or (self.rec is not None and self.keep_open_request is not None and self._ask_leave()):
            self.on_back()
            return
        self.shutdown()
        super().go_back()

    def _ask_leave(self):
        """Leaving with the buffer on: keep it running behind the menu?"""
        try:
            keep = messagebox.askyesno("The replay buffer is on", "Keep the Clipper running in the background, so your keys still save clips?\n\n"
                                       "Choose No to switch the replay buffer off and leave.", icon="question", default="yes", parent=self.winfo_toplevel())
        except tk.TclError:
            return False
        if keep:
            try:
                self.keep_open_request(True)
            except Exception:                                      # noqa: BLE001
                return False
        return keep

    def shutdown(self):
        if self.toast is not None:
            self.toast.close()
        rec, self.rec = self.rec, None
        self.recording = False
        if rec is not None:
            try:
                if rec.recording:
                    res = rec.stop_recording()
                    if res:
                        self.lib.note(res[0], res[1], ce.probe_seconds(res[0]), "recording")
            except Exception:                                      # noqa: BLE001
                pass
            rec.cleanup()
        if self.keys is not None:
            self.keys.stop()
        self.starting = False

    def destroy(self):
        try:
            self.shutdown()
        except Exception:                                          # noqa: BLE001
            pass
        super().destroy()

    def stop_work(self):
        pass
