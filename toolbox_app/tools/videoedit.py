"""The "Edit" tab of Video tools: a small video editor laid out like Premiere Pro.

  top        new / open / save project, import, undo / redo, picture size, export
  left       the media bin (what you imported)
  middle     the preview with play, step and the time
  right      the inspector: every setting of what is selected (a clip, a text or the music)
  bottom     the timeline: video track, text track, music track, a ruler and the red playhead

Click a clip to select it, drag it to move it, drag its edges to trim it, S cuts at the playhead, Delete removes the selected piece, Space plays.
The engine is video_edit_engine.py (it can be tested without a window)."""
import os
import queue
import subprocess
import tempfile
import threading
import time
import tkinter as tk
import types
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk
from tkinter import font as tkfont

from PIL import Image, ImageTk

from toolbox_app import filedrop
from toolbox_app import trim_engine as te
from toolbox_app import video_edit_engine as ve
from toolbox_app.core import Cancelled, find_ffmpeg, log_error, open_folder

RULER_H, TRACK_V, TRACK_T, TRACK_A = 24, 62, 26, 26
GAP = 4
EDGE = 7
VIEW_H = {"wide": 270, "square": 340, "tall": 470}                  # how tall the preview is for a wide / square / upright picture size
COL_CLIP, COL_CLIP_SEL = "#3b5bdb", "#5c7cfa"
COL_IMAGE, COL_TEXT, COL_TEXT_SEL, COL_MUSIC, COL_MUSIC_SEL = "#2f9e44", "#e8590c", "#ff922b", "#0c8599", "#22b8cf"
COL_HEAD = "#fa5252"
MEDIA_TYPES = [("Videos, pictures and sounds", " ".join("*" + e for e in te.VIDEO_EXTS + ve.IMAGE_EXTS + ve.AUDIO_EXTS + (".gif",))),
               ("Videos", " ".join("*" + e for e in te.VIDEO_EXTS + (".gif",))), ("Pictures", " ".join("*" + e for e in ve.IMAGE_EXTS)),
               ("Sounds", " ".join("*" + e for e in ve.AUDIO_EXTS)), ("All files", "*.*")]


def _label(parent, text, **kw):
    return tk.Label(parent, text=text, anchor="w", **kw)


class VideoEditor(tk.Frame):
    # Tests (and nothing else) change these:
    ask_media = None                  # (editor) -> [paths]
    ask_export = None                 # (editor, default name) -> path
    ask_project_open = None
    ask_project_save = None
    audio_backend_factory = None      # () -> an audio_engine backend for the sound of the preview (None: no sound)
    confirm = None

    def __init__(self, parent, host):
        super().__init__(parent)
        self.host = host
        self.project = ve.Project()
        self.media = []                                  # [{path, kind, info}]
        self.sel = None                                  # ("clip", i) / ("text", i) / ("music", i)
        self.head = 0.0                                  # the playhead (timeline seconds)
        self.pps = 60.0                                  # timeline pixels per second
        self.q = queue.Queue()
        self.thumbs = {}
        self.frame_photo = None
        self.frame_img = None                            # the last picture of the preview (PIL), drawn at whatever size the box is now
        self._photo_key = None
        self._frame_w = 0                                # the width the last preview picture was made at
        self._rerender_job = None
        self._canvas_user = False                        # the person picked the picture size: a first clip must not change it
        self._ghost = None
        self._font_cache = {}
        self._auto_job = None
        self._last_xy = (0, 0)
        self.pal = None
        self.playing = False
        self.exporting = False
        self.preparing = False
        self.preview_path = None
        self.preview_key = None
        self.play_state = None
        self._frame_token = 0
        self._frame_busy = False
        self._frame_want = None
        self._drag = None
        self.drop_ok = False
        self._building = False
        self.stop = threading.Event()
        self.status_var = tk.StringVar(value="Drop videos, pictures or sounds here from Explorer (or use + Import media), then double-click one in the list to put it on the timeline.")
        self._build()
        self.after(60, self._poll)
        self.refresh()

    # ============================================================================ building the window
    def _build(self):
        top = tk.Frame(self)
        top.pack(fill="x", padx=8, pady=(8, 4))
        for text, cmd, attr in (("New", self.new_project, "new_btn"), ("Open\u2026", self.open_project, "open_btn"), ("Save", self.save_project, "save_btn")):
            b = tk.Button(top, text=text, command=cmd, padx=10)
            b.pack(side="left", padx=(0, 4))
            setattr(self, attr, b)
        tk.Frame(top, width=10).pack(side="left")
        self.import_btn = tk.Button(top, text="+ Import media\u2026", command=self.import_media, padx=10)
        self.import_btn.pack(side="left", padx=4)
        self.undo_btn = tk.Button(top, text="\u21B6 Undo", command=self.undo, padx=8)
        self.undo_btn.pack(side="left", padx=(12, 2))
        self.redo_btn = tk.Button(top, text="\u21B7 Redo", command=self.redo, padx=8)
        self.redo_btn.pack(side="left", padx=2)
        self.export_btn = tk.Button(top, text="Export\u2026", command=self.export_dialog, padx=16, font=("Segoe UI", 9, "bold"))
        self.export_btn._own_style = True
        self.export_btn.pack(side="right")
        self.fps_var = tk.StringVar(value=str(self.project.fps))
        fps = ttk.Combobox(top, state="readonly", width=4, values=[str(f) for f in ve.FPS_CHOICES], textvariable=self.fps_var)
        fps.pack(side="right", padx=(4, 10))
        fps.bind("<<ComboboxSelected>>", lambda e: self.set_canvas(self.canvas_var.get(), int(self.fps_var.get())))
        tk.Label(top, text="fps").pack(side="right")
        self.canvas_var = tk.StringVar(value=self._canvas_name())
        cb = ttk.Combobox(top, state="readonly", width=22, values=list(ve.CANVAS), textvariable=self.canvas_var)
        cb.pack(side="right", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.set_canvas(self.canvas_var.get(), int(self.fps_var.get())))
        tk.Label(top, text="Picture size").pack(side="right", padx=(10, 0))
        # the middle
        mid = tk.Frame(self)
        mid.pack(fill="x", padx=8)
        bin_ = tk.Frame(mid)
        bin_._card = True
        bin_.pack(side="left", fill="y")
        _label(bin_, "Media", font=("Segoe UI", 9, "bold")).pack(fill="x", padx=8, pady=(6, 2))
        self.bin = tk.Listbox(bin_, width=26, height=12, exportselection=False, activestyle="none")
        self.bin.pack(fill="both", expand=True, padx=8)
        self.bin.bind("<Double-Button-1>", lambda e: self.add_selected_media())
        self.bin.bind("<<ListboxSelect>>", lambda e: None)
        tk.Button(bin_, text="Add to the timeline", command=self.add_selected_media, padx=8).pack(fill="x", padx=8, pady=(6, 8))
        center = tk.Frame(mid)
        center.pack(side="left", fill="both", expand=True, padx=8)
        self.view = tk.Canvas(center, width=480, height=VIEW_H["wide"], bg="#0b0b0e", highlightthickness=0, bd=0)
        self.view._keep_colors = True
        self.view.pack(fill="both", expand=True)
        self.view.bind("<Configure>", self._view_configured)
        self.view.bind("<ButtonPress-1>", self._view_press)
        self.view.bind("<B1-Motion>", self._view_drag)
        self.view.bind("<ButtonRelease-1>", self._view_release)
        tr = tk.Frame(center)
        tr.pack(fill="x", pady=(6, 0))
        for text, cmd in (("\u23EE", lambda: self.seek(0)), ("\u25C0", lambda: self.step(-1)), ("\u25B6", self.toggle_play), ("\u25B6\u25B6", lambda: self.step(1)),
                          ("\u23ED", lambda: self.seek(self.project.duration))):
            b = tk.Button(tr, text=text, command=cmd, width=3 if text != "\u25B6\u25B6" else 4)
            b.pack(side="left", padx=2)
            if text == "\u25B6":
                self.play_btn = b
        self.time_label = tk.Label(tr, text="0:00.00 / 0:00.00", font=("Consolas", 10, "bold"))
        self.time_label.pack(side="left", padx=12)
        self.split_btn = tk.Button(tr, text="\u2702 Split (S)", command=self.split_now, padx=8)
        self.split_btn.pack(side="right")
        self.delete_btn = tk.Button(tr, text="Delete (Del)", command=self.delete_selected, padx=8)
        self.delete_btn.pack(side="right", padx=6)
        self.insp = tk.Frame(mid)
        self.insp._card = True
        self.insp.pack(side="left", fill="y")
        self.insp_inner = tk.Frame(self.insp, width=270)
        self.insp_inner.pack(fill="both", expand=True, padx=8, pady=6)
        # the timeline
        tl = tk.Frame(self)
        tl.pack(fill="x", padx=8, pady=(8, 0))
        bar = tk.Frame(tl)
        bar.pack(fill="x")
        tk.Button(bar, text="+ Text", command=self.add_text, padx=8).pack(side="left")
        tk.Button(bar, text="+ Music", command=self.add_music_dialog, padx=8).pack(side="left", padx=4)
        tk.Label(bar, text="  Zoom").pack(side="left")
        self.zoom = tk.Scale(bar, from_=10, to=300, orient="horizontal", showvalue=False, length=140, command=self._zoom_changed)
        self.zoom.set(int(self.pps))
        self.zoom.pack(side="left", padx=4)
        self.snap_var = tk.BooleanVar(value=True)
        tk.Checkbutton(bar, text="Snap", variable=self.snap_var).pack(side="left", padx=8)
        self.tl_hint = tk.Label(bar, text="Space plays \u00b7 S cuts \u00b7 Del removes \u00b7 drag the ruler to scrub \u00b7 drag a clip to move it, its ends to trim \u00b7 Ctrl+wheel zooms", font=("Segoe UI", 8), fg="#666666")
        self.tl_hint.pack(side="right")
        box = tk.Frame(tl)
        box.pack(fill="x", pady=(4, 0))
        self.tl = tk.Canvas(box, height=RULER_H + TRACK_V + TRACK_T + TRACK_A + GAP * 4 + 4, highlightthickness=0, bd=0, bg="#16181d", xscrollincrement=1)
        self.tl._keep_colors = True
        self.tl.pack(fill="x")
        self.hbar = ttk.Scrollbar(box, orient="horizontal", command=self.tl.xview)
        self.hbar.pack(fill="x")
        self.tl.configure(xscrollcommand=self.hbar.set)
        self.tl.bind("<ButtonPress-1>", self._tl_press)
        self.tl.bind("<B1-Motion>", self._tl_motion)
        self.tl.bind("<ButtonRelease-1>", self._tl_release)
        self.tl.bind("<Motion>", self._tl_hover)
        self.tl.bind("<Button-3>", self._tl_menu)
        self.tl.bind("<Control-MouseWheel>", self._tl_ctrl_wheel)
        self.tl.scroll_px = self._tl_wheel_px              # the wheel scrolls the timeline sideways (the shared wheel handler asks this)
        self.tl.bind("<Configure>", lambda e: self.draw_timeline())
        self.status = tk.Label(self, textvariable=self.status_var, anchor="w", justify="left", wraplength=1000, font=("Segoe UI", 9), fg="#666666")
        self.status.pack(fill="x", padx=10, pady=(6, 0))
        self.progress = ttk.Progressbar(self, maximum=1.0)
        self.cancel_btn = tk.Button(self, text="Cancel", command=self.cancel_work)
        for w in (self, self.view, self.tl, self.bin):
            w.bind("<space>", lambda e: (self.toggle_play(), "break")[1])
            w.bind("<Key-s>", lambda e: (self.split_now(), "break")[1])
            w.bind("<Delete>", lambda e: (self.delete_selected(), "break")[1])
            w.bind("<Control-z>", lambda e: (self.undo(), "break")[1])
            w.bind("<Control-y>", lambda e: (self.redo(), "break")[1])
            w.bind("<Left>", lambda e: (self.step(-1), "break")[1])
            w.bind("<Right>", lambda e: (self.step(1), "break")[1])
            w.bind("<Home>", lambda e: (self.seek(0), "break")[1])
            w.bind("<End>", lambda e: (self.seek(self.project.duration), "break")[1])
        self.drop_ok = filedrop.register(self, self._on_drop, self._drop_enter, self._drop_leave, tree=True)

    def _canvas_name(self):
        for name, size in ve.CANVAS.items():
            if tuple(size) == tuple(self.project.canvas):
                return name
        return "%d x %d" % self.project.canvas

    # ============================================================================ the project
    def new_project(self):
        if not self._ask_discard():
            return False
        self.stop_play()
        self.project = ve.Project()
        self.sel, self.head = None, 0.0
        self.preview_key = None
        self.frame_img = None
        self._canvas_user = False
        self.refresh()
        self.status_var.set("A new, empty project.")
        return True

    def _ask_discard(self):
        if not self.project.dirty or not self.project.clips:
            return True
        ask = type(self).confirm or (lambda msg: messagebox.askyesno("Video tools", msg, icon="warning", parent=self))
        return bool(ask("The project has changes that are not saved. Go on and lose them?"))

    def open_project(self, path=None):
        if not self._ask_discard():
            return False
        if path is None:
            fn = type(self).ask_project_open
            path = fn(self) if fn else filedialog.askopenfilename(parent=self, title="Open a project", filetypes=[("Toolbox video project", "*" + ve.EXT)])
        if not path:
            return False
        try:
            pr = ve.Project.load(path)
        except ve.EditError as e:
            messagebox.showwarning("Video tools", str(e), parent=self)
            return False
        self.stop_play()
        self.project = pr
        self.sel, self.head = None, 0.0
        self.frame_img = None
        self._canvas_user = True                                          # a saved project knows its own picture size
        self.media = []
        for p in dict.fromkeys([c.path for c in pr.clips] + [m.path for m in pr.music]):
            self.media.append({"path": p, "kind": self._kind(p), "info": None})
        self.preview_key = None
        self.refresh()
        miss = pr.missing()
        self.status_var.set("Opened %s." % Path(path).name + (f" {len(miss)} file{'s' if len(miss) != 1 else ''} could not be found: " + ", ".join(Path(m).name for m in miss[:3]) if miss else ""))
        return True

    def save_project(self, path=None):
        if path is None:
            path = self.project.path
        if not path:
            fn = type(self).ask_project_save
            path = fn(self) if fn else filedialog.asksaveasfilename(parent=self, title="Save the project", defaultextension=ve.EXT,
                                                                    filetypes=[("Toolbox video project", "*" + ve.EXT)])
        if not path:
            return False
        try:
            saved = self.project.save(path)
        except OSError as e:
            messagebox.showwarning("Video tools", f"The project could not be saved: {e.strerror or e}", parent=self)
            return False
        self.status_var.set(f"Saved {Path(saved).name}.")
        self.refresh_buttons()
        return True

    def needs_saving(self):
        return bool(self.project.dirty and self.project.clips)

    def save_for_close(self):
        return self.save_project()

    # ============================================================================ the media bin
    @staticmethod
    def _kind(path):
        ext = Path(path).suffix.lower()
        if ext in ve.AUDIO_EXTS:
            return "audio"
        if ext in ve.IMAGE_EXTS:
            return "image"
        return "video"

    def import_media(self, paths=None):
        if paths is None:
            fn = type(self).ask_media
            paths = fn(self) if fn else filedialog.askopenfilenames(parent=self, title="Import videos, pictures or sounds", filetypes=MEDIA_TYPES)
        added = []
        for p in paths or []:
            if os.path.isfile(p) and p not in [m["path"] for m in self.media]:
                self.media.append({"path": p, "kind": self._kind(p), "info": None})
                added.append(p)
        self.refresh_bin()
        if added:
            self.bin.selection_clear(0, "end")
            self.bin.selection_set(len(self.media) - 1)
            self.status_var.set(f"Imported {len(added)} file{'s' if len(added) != 1 else ''}. Double-click one to put it on the timeline.")
        return added

    # ---- files dropped from Explorer
    def _drop_enter(self, _w=None):
        try:
            self.view.configure(highlightthickness=3, highlightbackground=COL_HEAD, highlightcolor=COL_HEAD)
        except tk.TclError:
            pass

    def _drop_leave(self, _w=None):
        try:
            self.view.configure(highlightthickness=0)
        except tk.TclError:
            pass

    def _on_drop(self, paths, widget=None, x_root=0, y_root=0):
        """Where it landed decides what happens: on the Media list = import only; on the timeline = at that spot; anywhere else = at the end."""
        where, t = "end", None
        if widget is not None and self._inside(widget, self.bin):
            where = "bin"
        elif widget is not None and self._inside(widget, self.tl):
            where, t = "time", self._t(self.tl.canvasx(x_root - self.tl.winfo_rootx()))
        return self.drop_files(paths, where, t)

    @staticmethod
    def _inside(widget, parent):
        w = widget
        while w is not None:
            if w is parent:
                return True
            w = getattr(w, "master", None)
        return False

    def _is_media(self, path):
        ext = Path(path).suffix.lower()
        if ext in te.VIDEO_EXTS + ve.IMAGE_EXTS + ve.AUDIO_EXTS + (".gif",):
            return True
        try:                                                              # an unusual extension: ask ffmpeg whether it is a video
            te.probe(path)
            return True
        except (te.TrimError, OSError, ValueError):
            return False

    def drop_files(self, paths, where="end", t=None):
        """Import files (and put them on the timeline unless where == "bin"). Folders give the media files inside them. A project file opens.
        Returns the list of files that were taken."""
        if self.exporting:
            self.status_var.set("An export is running: wait for it to finish (or cancel it), then drop the files again.")
            return []
        files, projects = [], []
        for p in paths or []:
            p = str(p)
            if os.path.isdir(p):
                try:
                    inside = sorted(os.path.join(p, n) for n in os.listdir(p))
                except OSError:
                    continue
                files += [q for q in inside if os.path.isfile(q)]
            elif os.path.isfile(p):
                files.append(p)
        take, skipped = [], []
        for p in files:
            if p.lower().endswith(ve.EXT):
                projects.append(p)
            elif self._is_media(p):
                take.append(p)
            else:
                skipped.append(p)
        if projects and not take:
            self.open_project(projects[0])
            return []
        if not take:
            self.status_var.set("Nothing there I can use. Drop videos, pictures or sounds." if skipped else "Nothing was dropped.")
            return []
        self.stop_play()
        self.import_media(take)
        if where == "bin":
            self.status_var.set(f"Imported {len(take)} file{'s' if len(take) != 1 else ''}. Double-click one to put it on the timeline.")
            return take
        index = None
        if where == "time" and t is not None and self.project.clips:
            lay = self.project.layout()
            index = len(lay)
            for j, (_c, a, b) in enumerate(lay):
                if t < (a + b) / 2.0:                                     # the first half of a clip: before it; the second half: after it
                    index = j
                    break
        done = 0
        for p in take:
            kind = self._kind(p)
            if kind == "audio":
                ok = self.add_media(p, start=t if where == "time" and t is not None else None, quiet=True)
            else:
                ok = self.add_media(p, index=index if index is not None else len(self.project.clips), quiet=True)
                if ok and index is not None:
                    index += 1
            done += 1 if ok else 0
        if done:
            self.status_var.set(f"Added {done} file{'s' if done != 1 else ''} to the timeline." + (f" ({len(skipped)} other file{'s' if len(skipped) != 1 else ''} skipped.)" if skipped else ""))
        return take

    def open_file(self, path):
        """A video sent here from the Video trimmer, the Clipper or Explorer: import it and put it on the timeline."""
        self.import_media([path])
        return self.add_media(path, at_end=True)

    def refresh_bin(self):
        self.bin.delete(0, "end")
        icons = {"video": "\u25B6 ", "image": "\u25A3 ", "audio": "\u266A "}
        for m in self.media:
            self.bin.insert("end", icons[m["kind"]] + Path(m["path"]).name)

    def add_selected_media(self):
        sel = self.bin.curselection()
        if not sel:
            self.status_var.set("Pick something in the Media list first.")
            return False
        return self.add_media(self.media[sel[0]]["path"])

    def _info(self, path):
        for m in self.media:
            if m["path"] == path:
                if m["info"] is None:
                    m["info"] = te.probe(path)
                return m["info"]
        return te.probe(path)

    def add_media(self, path, at_end=False, index=None, start=None, quiet=False):
        """Put a file on the timeline. index: the place among the clips (default: after the selected one / at the end),
        start: where music begins (seconds), quiet: say what went wrong in the status line instead of a pop-up."""
        kind = self._kind(path)
        try:
            if kind == "audio":
                info = self._audio_info(path)
                at = start if start is not None else (self.head if self.project.clips else 0.0)
                self.project.add_music(path, info, max(0.0, at))
                self.sel = ("music", len(self.project.music) - 1)
            else:
                if index is None:
                    index = len(self.project.clips) if at_end else self._insert_index()
                info = path if kind == "image" else self._info(path)
                i = self.project.add_clip(info, index=index)
                self.sel = ("clip", i)
        except (te.TrimError, ve.EditError) as e:
            if quiet:
                self.status_var.set(f"{Path(path).name}: {e}")
            else:
                messagebox.showwarning("Video tools", str(e), parent=self)
            return False
        if kind != "audio" and len(self.project.clips) == 1 and self.project.clips[0].width and not self._canvas_user:
            c = self.project.clips[0]                                    # the first clip decides the picture size (like Premiere's "new sequence from clip")
            if c.height > c.width * 1.05:
                self.project.canvas = (1080, 1920)
            elif c.width > c.height * 1.05:
                self.project.canvas = (1920, 1080) if c.width >= 1920 else (1280, 720)
            else:
                self.project.canvas = (1080, 1080)
        self.refresh()
        return True

    @staticmethod
    def _audio_info(path):
        """The length of a sound file."""
        ff = find_ffmpeg()
        if not ff:
            raise ve.EditError("Editing needs ffmpeg. Run build.bat again (it installs imageio-ffmpeg).")
        r = subprocess.run([ff, "-hide_banner", "-i", path], capture_output=True, text=True, errors="replace", creationflags=te.NO_WINDOW)
        facts = te.parse_probe(r.stderr)
        if not facts.get("duration") or not facts.get("has_audio"):
            raise ve.EditError("That doesn't look like a sound file.")
        return facts["duration"]

    def _insert_index(self):
        """Where a new clip goes: after the clip at the playhead if it is not at the very end, else at the end."""
        if not self.project.clips:
            return 0
        i = self.project.index_at(self.head)
        if self.sel and self.sel[0] == "clip":
            return min(self.sel[1] + 1, len(self.project.clips))
        return len(self.project.clips) if i is None or self.head >= self.project.duration - 0.01 else i + 1

    # ============================================================================ editing
    def split_now(self):
        if self.project.split(self.head):
            i = self.project.index_at(self.head + 0.001)
            self.sel = ("clip", i) if i is not None else None
            self.refresh()
            return True
        self.status_var.set("Move the playhead onto a clip (not right at its edge), then split.")
        return False

    def delete_selected(self):
        if not self.sel:
            return False
        kind, i = self.sel
        ok = {"clip": self.project.delete, "text": self.project.delete_text, "music": self.project.delete_music}[kind](i)
        if ok:
            self.sel = None
            self.head = min(self.head, self.project.duration)
            self.refresh()
        return ok

    def undo(self):
        if self.project.undo():
            self.sel = None
            self.refresh()
            return True
        return False

    def redo(self):
        if self.project.redo():
            self.sel = None
            self.refresh()
            return True
        return False

    def set_canvas(self, name, fps):
        size = ve.CANVAS.get(name, self.project.canvas)
        if tuple(size) != tuple(self.project.canvas) or fps != self.project.fps:
            self.project.set_canvas(size, fps)
            self._canvas_user = True
            self.frame_img = None
            self.refresh()

    def add_text(self):
        i = self.project.add_text("Your text", self.head, self.head + 3.0)
        self.sel = ("text", i)
        self.refresh()
        return i

    def add_music_dialog(self):
        paths = type(self).ask_media(self) if type(self).ask_media else filedialog.askopenfilenames(parent=self, title="Pick music or a sound", filetypes=[("Sounds", " ".join("*" + e for e in ve.AUDIO_EXTS))])
        for p in paths or []:
            if p not in [m["path"] for m in self.media]:
                self.media.append({"path": p, "kind": "audio", "info": None})
            self.add_media(p)
        self.refresh_bin()

    def seek(self, t):
        self.head = max(0.0, min(float(t), self.project.duration))
        if self.playing:
            self.stop_play()
        self.update_time()
        self.draw_timeline()
        self._reveal_head()
        self.request_frame()

    def _reveal_head(self):
        """Scroll the timeline so the playhead is in view (jumping to the end of a long project, stepping past the edge)."""
        try:
            width = float(str(self.tl.cget("scrollregion")).split()[2])
            view = self.tl.winfo_width()
            if width <= view + 1:
                return
            left = self.tl.canvasx(0)
            hx = self._x(self.head)
            if hx < left + 16 or hx > left + view - 16:
                self.tl.xview_moveto(max(0.0, min(hx - view / 2.0, width - view)) / width)
        except (tk.TclError, ValueError, IndexError):
            pass

    def step(self, frames):
        self.seek(self.head + frames / float(self.project.fps))

    # ============================================================================ the preview picture
    def request_frame(self):
        self._frame_want = self.head
        if self._frame_busy:
            return
        self._frame_busy = True
        t = self._frame_want
        self._frame_want = None
        proj = ve.Project()
        proj.load_dict(self.project.to_dict())
        width = max(160, min(960, self._box()[0]))                     # as wide as the picture box (not the whole canvas: an upright picture is narrow)
        self._frame_w = width

        def work():
            try:
                img = ve.frame_at(proj, t, width)
            except Exception:                                          # noqa: BLE001
                log_error()
                img = None
            self.q.put(("frame", t, img))
        threading.Thread(target=work, daemon=True).start()

    def _box(self):
        """(width, height) of the picture inside the preview: the picture size, as big as fits (upright ones are narrow)."""
        w, h = max(40, self.view.winfo_width()), max(30, self.view.winfo_height())
        cw, ch = self.project.canvas
        k = min(w / cw, h / ch)
        return max(2, int(cw * k)), max(2, int(ch * k))

    def _fit_view_height(self):
        """An upright picture size needs a taller preview (the page scrolls if the window is short)."""
        cw, ch = self.project.canvas
        want = VIEW_H["tall"] if ch > cw * 1.05 else VIEW_H["wide"] if cw > ch * 1.05 else VIEW_H["square"]
        try:
            if int(float(self.view.cget("height"))) != want:
                self.view.configure(height=want)
        except tk.TclError:
            pass

    def _view_configured(self, _e=None):
        self._draw_view()
        if self._rerender_job:
            try:
                self.after_cancel(self._rerender_job)
            except (tk.TclError, ValueError):
                pass
        self._rerender_job = self.after(150, self._rerender)

    def _rerender(self):
        """The box changed size: make the picture again at the new size when the old one is clearly too small / too big."""
        self._rerender_job = None
        if self.playing:
            return
        try:
            pw = self._box()[0]
        except tk.TclError:
            return
        want = max(160, min(960, pw))
        if self.project.clips and abs(want - self._frame_w) > 0.15 * max(1, self._frame_w):
            self.request_frame()

    def _set_frame(self, img):
        self.frame_img = img
        self._photo_key = None

    def _draw_view(self):
        c = self.view
        c.delete("all")
        w, h = max(40, c.winfo_width()), max(30, c.winfo_height())
        pw, ph = self._box()
        self.view_box = ((w - pw) // 2, (h - ph) // 2, pw, ph)
        x, y = self.view_box[0], self.view_box[1]
        c.create_rectangle(x, y, x + pw, y + ph, fill=self.project.background, outline="#333333")
        if self.frame_img is not None:
            key = (id(self.frame_img), pw, ph)
            if self._photo_key != key or self.frame_photo is None:
                pic = self.frame_img if self.frame_img.size == (pw, ph) else self.frame_img.resize((pw, ph), Image.BILINEAR)
                self.frame_photo = ImageTk.PhotoImage(pic)
                self._photo_key = key
            c.create_image(x, y, anchor="nw", image=self.frame_photo)
        elif not self.project.clips:
            c.create_text(w / 2, h / 2, text="Nothing on the timeline yet\nDrop videos, pictures or sounds here, or use + Import media" if self.drop_ok
                          else "Nothing on the timeline yet\nUse + Import media", fill="#8b8f98", font=("Segoe UI", 11), justify="center", width=max(120, w - 30))
        if self.sel and self.sel[0] == "text" and self.sel[1] < len(self.project.texts):
            t = self.project.texts[self.sel[1]]
            if t.start <= self.head < t.end:
                tx, ty = x + t.x * pw, y + t.y * ph
                c.create_oval(tx - 5, ty - 5, tx + 5, ty + 5, outline=COL_TEXT_SEL, width=2)
                c.create_text(tx, ty - 14, text="drag to move", fill=COL_TEXT_SEL, font=("Segoe UI", 8))

    def _view_press(self, e):
        self.view.focus_set()
        if self.sel and self.sel[0] == "text":
            self._view_drag(e)

    def _view_drag(self, e):
        if not (self.sel and self.sel[0] == "text") or not hasattr(self, "view_box"):
            return
        x, y, pw, ph = self.view_box
        if pw <= 0 or ph <= 0:
            return
        nx, ny = min(1.0, max(0.0, (e.x - x) / pw)), min(1.0, max(0.0, (e.y - y) / ph))
        t = self.project.texts[self.sel[1]]
        if not getattr(self, "_text_drag", False):
            self.project.push()
            self._text_drag = True
        t.x, t.y = nx, ny
        self.project.dirty = True
        self.request_frame()
        self._draw_view()
        self._fill_inspector_positions()

    def _view_release(self, _e):
        self._text_drag = False

    def update_time(self):
        self.time_label.config(text=f"{ve.format_time(self.head)} / {ve.format_time(self.project.duration)}")

    # ============================================================================ the timeline
    def _x(self, t):
        return 10 + t * self.pps

    def _t(self, x):
        return max(0.0, (x - 10) / self.pps)

    def _zoom_changed(self, v):
        if abs(float(v) - self.pps) < 0.5:                                  # zoom_to already did it
            return
        self.pps = float(v)
        self.draw_timeline()

    def draw_timeline(self):
        c = self.tl
        c.delete("all")
        pal = self.pal or {"bg": "#16181d", "fg": "#e6e8eb", "muted": "#9aa3af", "border": "#3a414c", "surface": "#1f232a"}
        c.configure(bg="#14161b")
        total = max(self.project.duration, 5.0)
        width = max(c.winfo_width(), int(self._x(total) + 160))
        c.configure(scrollregion=(0, 0, width, int(c["height"])))
        # ruler
        c.create_rectangle(0, 0, width, RULER_H, fill="#1e2128", outline="")
        step = next((s for s in (0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600) if s * self.pps >= 60), 600)
        t = 0.0
        while t <= total + step:
            x = self._x(t)
            c.create_line(x, RULER_H - 8, x, RULER_H, fill="#6b7280")
            c.create_text(x + 3, 8, text=ve.format_time(t).split(".")[0] if step >= 1 else ve.format_time(t), anchor="w", fill="#9aa3af", font=("Segoe UI", 8))
            t += step
        y0 = RULER_H + GAP
        self.rows = {"v": (y0, y0 + TRACK_V), "t": (y0 + TRACK_V + GAP, y0 + TRACK_V + GAP + TRACK_T), "a": (y0 + TRACK_V + TRACK_T + 2 * GAP, y0 + TRACK_V + TRACK_T + 2 * GAP + TRACK_A)}
        for key, (a, b) in self.rows.items():
            c.create_rectangle(0, a, width, b, fill="#1b1e25", outline="#262a33")
        for key, text in (("v", "Video"), ("t", "Text"), ("a", "Music")):
            a, b = self.rows[key]
            c.create_text(width - 8, (a + b) / 2, text=text, anchor="e", fill="#3f4654", font=("Segoe UI", 8, "bold"))
        # clips
        self.blocks = []
        a, b = self.rows["v"]
        for i, (clip, s, e) in enumerate(self.project.layout()):
            x1, x2 = self._x(s), self._x(e)
            sel = self.sel == ("clip", i)
            colour = (COL_IMAGE if clip.image else COL_CLIP_SEL if sel else COL_CLIP)
            c.create_rectangle(x1, a + 2, x2, b - 2, fill=colour, outline="#ffffff" if sel else "#1b1e25", width=2 if sel else 1)
            th = self._thumb(clip)
            if th is not None and x2 - x1 > th.width() + 8:
                c.create_image(x1 + 3, a + 4, anchor="nw", image=th)
                tx = x1 + th.width() + 8
            else:
                tx = x1 + 6
            room = x2 - tx - 6
            c.create_text(tx, a + 14, text=self._fit_text(clip.label, ("Segoe UI", 9, "bold"), room), anchor="w", fill="#ffffff", font=("Segoe UI", 9, "bold"))
            fx = clip.effect_text()
            if fx:
                c.create_text(tx, a + 30, text=self._fit_text(fx, ("Segoe UI", 8), room), anchor="w", fill="#dbe4ff", font=("Segoe UI", 8))
            c.create_text(tx, b - 12, text=self._fit_text(ve.format_time(clip.duration), ("Segoe UI", 8), room), anchor="w", fill="#c5d0ff", font=("Segoe UI", 8))
            if sel and x2 - x1 > 4 * EDGE:                                  # grips: the ends you can drag to trim
                c.create_rectangle(x1 + 1, a + 4, x1 + 4, b - 4, fill="#ffffff", outline="")
                c.create_rectangle(x2 - 4, a + 4, x2 - 1, b - 4, fill="#ffffff", outline="")
            if clip.trans_kind != "cut" and i > 0:
                c.create_polygon(x1, a + 2, x1 + 14, a + 2, x1, a + 16, fill="#ffd43b", outline="")
            self.blocks.append(("clip", i, x1, x2, a, b))
        # texts
        a, b = self.rows["t"]
        for i, tx in enumerate(self.project.texts):
            x1, x2 = self._x(tx.start), self._x(tx.end)
            sel = self.sel == ("text", i)
            c.create_rectangle(x1, a + 2, x2, b - 2, fill=COL_TEXT_SEL if sel else COL_TEXT, outline="#ffffff" if sel else "")
            c.create_text(x1 + 5, (a + b) / 2, text=self._fit_text(tx.text.replace("\n", " "), ("Segoe UI", 8, "bold"), x2 - x1 - 10), anchor="w", fill="#ffffff", font=("Segoe UI", 8, "bold"))
            self.blocks.append(("text", i, x1, x2, a, b))
        a, b = self.rows["a"]
        for i, m in enumerate(self.project.music):
            x1, x2 = self._x(m.start), self._x(m.start + m.duration)
            sel = self.sel == ("music", i)
            c.create_rectangle(x1, a + 2, x2, b - 2, fill=COL_MUSIC_SEL if sel else COL_MUSIC, outline="#ffffff" if sel else "")
            c.create_text(x1 + 5, (a + b) / 2, text=self._fit_text("\u266A " + m.label, ("Segoe UI", 8, "bold"), x2 - x1 - 10), anchor="w", fill="#ffffff", font=("Segoe UI", 8, "bold"))
            self.blocks.append(("music", i, x1, x2, a, b))
        if self._ghost is not None:                                            # while a clip is dragged: where it would sit under the pointer
            gx1, gx2 = self._x(self._ghost[0]), self._x(self._ghost[1])
            va, vb = self.rows["v"]
            c.create_rectangle(gx1, va + 1, gx2, vb - 1, outline="#ffffff", dash=(4, 3), width=2)
        # the playhead
        hx = self._x(self.head)
        c.create_line(hx, 0, hx, int(c["height"]), fill=COL_HEAD, width=2)
        c.create_polygon(hx - 6, 0, hx + 6, 0, hx, 10, fill=COL_HEAD, outline="")

    def _tkfont(self, spec):
        f = self._font_cache.get(spec)
        if f is None:
            f = self._font_cache[spec] = tkfont.Font(root=self, font=spec)
        return f

    def _fit_text(self, text, spec, px):
        """`text` cut with ... to fit `px` pixels on one line."""
        f = self._tkfont(spec)
        if px <= 0:
            return ""
        if f.measure(text) <= px:
            return text
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if f.measure(text[:mid] + "\u2026") <= px:
                lo = mid
            else:
                hi = mid - 1
        return (text[:lo] + "\u2026") if lo else ""

    def _thumb(self, clip):
        key = (clip.path, clip.start)
        if key in self.thumbs:
            return self.thumbs[key]
        self.thumbs[key] = None
        proj_clip = clip

        def work():
            try:
                img = ve.thumbnail(proj_clip, 96, height=TRACK_V - 8)
            except Exception:                                          # noqa: BLE001
                img = None
            self.q.put(("thumb", key, img))
        threading.Thread(target=work, daemon=True).start()
        return None

    def _block_at(self, x, y):
        cx, cy = self.tl.canvasx(x), self.tl.canvasy(y)
        for kind, i, x1, x2, a, b in reversed(self.blocks):
            if x1 <= cx <= x2 and a <= cy <= b:
                return kind, i, cx - x1, x2 - cx
        return None

    def _snap(self, t, ignore=()):
        if not self.snap_var.get():
            return t
        pts = [p for p in self.project.snap_points() if p not in ignore] + [self.head]
        near = min(pts, key=lambda p: abs(p - t))
        return near if abs(near - t) * self.pps < 8 else t

    def _head_hit(self, cx, cy):
        """On the red line (a few pixels either side) and its flag: grab the playhead."""
        return abs(cx - self._x(self.head)) <= 5 and 0 <= cy <= int(float(self.tl.cget("height")))

    def _tl_press(self, e):
        self.tl.focus_set()
        cx, cy = self.tl.canvasx(e.x), self.tl.canvasy(e.y)
        self._last_xy = (e.x, e.y)
        if cy <= RULER_H or self._head_hit(cx, cy):                        # the ruler / the red line: drag to scrub
            self._drag = {"mode": "head"}
            self.seek(self._snap(self._t(cx)))
            self._auto_scroll_on()
            return
        hit = self._block_at(e.x, e.y)
        if hit is None:                                                    # an empty spot: nothing selected, the playhead goes there (and follows the drag)
            self.sel = None
            self._drag = {"mode": "head"}
            self.seek(self._t(cx))
            self.refresh_inspector()
            self.refresh_buttons()
            self._auto_scroll_on()
            return
        kind, i, left, right = hit
        self.sel = (kind, i)
        mode = "move"
        if left < EDGE:
            mode = "in"
        elif right < EDGE:
            mode = "out"
        d = {"mode": mode, "kind": kind, "i": i, "x0": cx, "pushed": False, "moved": False, "changed": False}
        pr = self.project
        if kind == "clip":
            c, a, b = pr.layout()[i]
            d.update(a0=a, orig_start=c.start, orig_end=c.end, grab=self._t(cx) - a, dur=b - a, solo=len(pr.clips) == 1)
            if mode == "move":
                self.seek(self._t(cx))                                     # a click on a clip puts the playhead there, so S cuts right where you clicked
        elif kind == "text" and mode == "move":
            tx = pr.texts[i]
            if not (tx.start <= self.head < tx.end):
                self.seek(tx.start)
        self._drag = d
        self.refresh_inspector()
        self.refresh_buttons()
        self.draw_timeline()
        self.request_frame()
        self._auto_scroll_on()

    def _tl_motion(self, e):
        d = self._drag
        if not d:
            return
        self._last_xy = (e.x, e.y)
        cx = self.tl.canvasx(e.x)
        if d["mode"] == "head":
            self.seek(self._snap(self._t(cx)))
            return
        if abs(cx - d["x0"]) < 3 and not d["moved"]:
            return
        d["moved"] = True
        kind, i, mode = d["kind"], d["i"], d["mode"]
        pr = self.project
        t = self._t(cx)
        if kind == "clip":
            if mode in ("in", "out"):
                c, a, b = pr.layout()[i]
                t = self._snap(t, ignore=(a, b))
                if not d["pushed"]:
                    pr.push()
                    d["pushed"] = True
                # worked out from where the clip was when the drag began, so the same mouse position always gives the same trim
                if mode == "in":
                    c.start = min(max(0.0, d["orig_start"] + (t - d["a0"]) * c.speed), c.end - ve.MIN_CLIP)
                else:
                    c.end = max(c.start + ve.MIN_CLIP, min(c.src_duration or 1e9, c.start + (t - d["a0"]) * c.speed))
                c.clean()
                d["changed"] = True
            elif d["solo"]:
                self._ghost = None
                self.seek(t)                                               # nothing to reorder with one clip: the drag scrubs instead
                return
            else:
                lay = pr.layout()
                centre = t - d["grab"] + d["dur"] / 2.0                    # where the middle of the dragged clip is now
                self._ghost = (centre - d["dur"] / 2.0, centre + d["dur"] / 2.0)
                at, slots = 0.0, []
                others = [jb - ja for j, (_c, ja, jb) in enumerate(lay) if j != i]
                for k in range(len(others) + 1):                            # the places this clip could take; each is as far along as the clips before it are long
                    slots.append(at + d["dur"] / 2.0)                       # (the middle of the clip if it sat there)
                    if k < len(others):
                        at += others[k]
                target = min(range(len(slots)), key=lambda k: abs(slots[k] - centre))      # the place nearest to where it is held
                if target != i:
                    if not d["pushed"]:
                        pr.push()
                        d["pushed"] = True
                    pr.move(i, target, record=False)
                    d["i"] = target
                    d["changed"] = True
                    self.sel = ("clip", target)
        elif kind == "text":
            tx = pr.texts[i]
            if not d["pushed"]:
                pr.push()
                d["pushed"] = True
            if mode == "move":
                length = tx.end - tx.start
                tx.start = max(0.0, self._snap(self._t(cx) - (d["x0"] - self._x(tx.start)) / self.pps))
                tx.end = tx.start + length
            elif mode == "in":
                tx.start = min(self._snap(t), tx.end - 0.1)
            else:
                tx.end = max(self._snap(t), tx.start + 0.1)
            tx.clean()
            d["changed"] = True
        else:
            m = pr.music[i]
            if not d["pushed"]:
                pr.push()
                d["pushed"] = True
            if mode == "move":
                m.start = max(0.0, self._snap(self._t(cx) - (d["x0"] - self._x(m.start)) / self.pps))
            elif mode == "in":
                nt = min(max(0.0, self._snap(t)), m.start + m.duration - ve.MIN_CLIP)
                delta = nt - m.start
                m.src_start = min(m.src_end - ve.MIN_CLIP, max(0.0, m.src_start + delta))
                m.start = nt
            else:
                m.src_end = max(m.src_start + ve.MIN_CLIP, min(m.src_duration or 1e9, m.src_start + (self._snap(t) - m.start)))
            m.clean()
            d["changed"] = True
        pr.dirty = True
        self.preview_key = None
        self.head = min(self.head, self.project.duration)
        self.draw_timeline()
        self.update_time()
        self.refresh_inspector_values()

    def _tl_release(self, _e):
        d, self._drag = self._drag, None
        self._ghost = None
        self._auto_scroll_off()
        if d and d.get("changed"):
            self.refresh()
        elif d:
            self.draw_timeline()

    # dragging near the left / right edge of the timeline scrolls it along
    def _auto_scroll_on(self):
        if self._auto_job is None:
            self._auto_job = self.after(40, self._auto_scroll)

    def _auto_scroll_off(self):
        if self._auto_job is not None:
            try:
                self.after_cancel(self._auto_job)
            except (tk.TclError, ValueError):
                pass
            self._auto_job = None

    def _auto_scroll(self):
        self._auto_job = None
        if not self._drag:
            return
        try:
            x, y = self._last_xy
            w = self.tl.winfo_width()
            dx = 0
            if x > w - 26:
                dx = min(40, x - (w - 26))
            elif x < 26:
                dx = -min(40, 26 - x)
            if dx:
                before = self.tl.canvasx(0)
                self.tl.xview_scroll(dx, "units")
                if self.tl.canvasx(0) != before:
                    self._tl_motion(types.SimpleNamespace(x=x, y=y))
            self._auto_job = self.after(40, self._auto_scroll)
        except tk.TclError:
            self._auto_job = None

    # the wheel: sideways scroll; Ctrl + wheel zooms around the pointer
    def _tl_wheel_px(self, px):
        try:
            lo, hi = self.tl.xview()
        except tk.TclError:
            return False
        if lo <= 0.0 and hi >= 1.0:
            return False                                                   # it all fits: let the page scroll instead
        self.tl.xview_scroll(int(px), "units")
        return True

    def _tl_ctrl_wheel(self, e):
        step = 1.25 if e.delta > 0 else 0.8
        new = int(round(self.pps * step))
        if new == int(round(self.pps)):
            new += 1 if e.delta > 0 else -1
        self.zoom_to(new, e.x)
        return "break"

    def zoom_to(self, pps, anchor_x=None):
        """Zoom the timeline (pixels per second), keeping the time under `anchor_x` (a window x) where it is."""
        new = int(max(10, min(300, pps)))
        if new == int(round(self.pps)):
            return
        ax = self.tl.winfo_width() / 2.0 if anchor_x is None else anchor_x
        t = self._t(self.tl.canvasx(ax))
        self.pps = float(new)
        self.zoom.set(new)
        self.draw_timeline()
        try:
            width = float(str(self.tl.cget("scrollregion")).split()[2])
            self.tl.xview_moveto(max(0.0, self._x(t) - ax) / max(1.0, width))
        except (tk.TclError, ValueError, IndexError):
            pass

    def _tl_hover(self, e):
        hit = self._block_at(e.x, e.y)
        cur = "arrow"
        cx, cy = self.tl.canvasx(e.x), self.tl.canvasy(e.y)
        if cy <= RULER_H or self._head_hit(cx, cy):
            cur = "hand2" if cy <= RULER_H else "sb_h_double_arrow"
        elif hit is not None:
            _k, _i, left, right = hit
            cur = "sb_h_double_arrow" if (left < EDGE or right < EDGE) else "fleur"
        try:
            self.tl.configure(cursor=cur)
        except tk.TclError:
            pass

    def _tl_menu(self, e):
        hit = self._block_at(e.x, e.y)
        m = tk.Menu(self, tearoff=0)
        if hit is not None:
            self.sel = (hit[0], hit[1])
            self.refresh_inspector()
            self.draw_timeline()
            if hit[0] == "clip":
                m.add_command(label="Split at the playhead", command=self.split_now)
                m.add_command(label="Duplicate", command=lambda: (self.project.duplicate(hit[1]), self.refresh()))
                m.add_command(label="Move earlier", command=lambda: (self.project.move(hit[1], hit[1] - 1), self.refresh()))
                m.add_command(label="Move later", command=lambda: (self.project.move(hit[1], hit[1] + 1), self.refresh()))
            m.add_command(label="Delete", command=self.delete_selected)
        else:
            m.add_command(label="Add text here", command=self.add_text)
            m.add_command(label="Import media\u2026", command=self.import_media)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    # ============================================================================ the inspector
    def refresh_inspector(self):
        for w in self.insp_inner.winfo_children():
            w.destroy()
        self._building = True
        self.vars = {}
        pr = self.project
        sel = self.sel
        if sel is None or (sel[0] == "clip" and sel[1] >= len(pr.clips)) or (sel[0] == "text" and sel[1] >= len(pr.texts)) or (sel[0] == "music" and sel[1] >= len(pr.music)):
            self.sel = None
            _label(self.insp_inner, "Inspector", font=("Segoe UI", 10, "bold")).pack(fill="x")
            _label(self.insp_inner, "Click a clip, a text or the music on the timeline to change it here.", font=("Segoe UI", 9), fg="#666666", wraplength=250, justify="left").pack(fill="x", pady=4)
            _label(self.insp_inner, f"Project: {len(pr.clips)} clip{'s' if len(pr.clips) != 1 else ''}, {ve.format_time(pr.duration)} long", font=("Segoe UI", 9), wraplength=250).pack(fill="x")
            bgr = tk.Frame(self.insp_inner)
            bgr.pack(fill="x", pady=6)
            _label(bgr, "Background colour").pack(side="left")
            self.bg_btn = tk.Button(bgr, text="  ", bg=pr.background, command=self.pick_background, relief="flat", width=3)
            self.bg_btn._own_style = True
            self.bg_btn.pack(side="left", padx=6)
            self._building = False
            return
        kind, i = sel
        if kind == "clip":
            self._inspect_clip(pr.clips[i], i)
        elif kind == "text":
            self._inspect_text(pr.texts[i], i)
        else:
            self._inspect_music(pr.music[i], i)
        self._building = False

    def pick_background(self):
        rgb, hexc = colorchooser.askcolor(color=self.project.background, parent=self, title="Background colour")
        if hexc:
            self.project.push()
            self.project.background = hexc
            self.project.dirty = True
            self.preview_key = None
            self.refresh()

    def _row(self, label):
        r = tk.Frame(self.insp_inner)
        r.pack(fill="x", pady=2)
        tk.Label(r, text=label, width=12, anchor="w").pack(side="left")
        return r

    def _spin(self, label, key, lo, hi, step, value, cb, fmt="%g"):
        r = self._row(label)
        var = tk.StringVar(value=fmt % value)
        sp = tk.Spinbox(r, from_=lo, to=hi, increment=step, textvariable=var, width=8, format="%.2f" if step < 1 else "%.0f", command=lambda: self._spin_done(var, cb))
        sp.pack(side="left")
        sp.bind("<Return>", lambda e: self._spin_done(var, cb))
        sp.bind("<FocusOut>", lambda e: self._spin_done(var, cb))
        self.vars[key] = var
        return sp

    def _spin_done(self, var, cb):
        if self._building:
            return
        try:
            v = float(var.get().replace(",", "."))
        except ValueError:
            self.refresh_inspector_values()
            return
        cb(v)

    def _scale(self, label, key, lo, hi, value, cb):
        r = self._row(label)
        s = tk.Scale(r, from_=lo, to=hi, orient="horizontal", showvalue=True, length=140, resolution=1, command=lambda v: None)
        s.set(value)
        s.pack(side="left")
        s.bind("<ButtonRelease-1>", lambda e: (not self._building) and cb(float(s.get())))
        self.vars[key] = s
        return s

    def _inspect_clip(self, c, i):
        pr = self.project
        _label(self.insp_inner, f"Clip: {c.label}", font=("Segoe UI", 10, "bold"), wraplength=250).pack(fill="x")
        _label(self.insp_inner, f"{ve.format_time(c.start)} \u2192 {ve.format_time(c.end)} of the file", font=("Segoe UI", 8), fg="#666666").pack(fill="x")
        self._spin("Speed", "speed", ve.MIN_SPEED, ve.MAX_SPEED, 0.25, c.speed, lambda v: self._set(i, "speed", v))
        if not c.image:
            self._scale("Volume %", "volume", 0, 400, int(c.volume * 100), lambda v: self._set(i, "volume", v / 100.0))
            mv = tk.BooleanVar(value=c.muted)
            tk.Checkbutton(self.insp_inner, text="Mute this clip's sound", variable=mv, command=lambda: self._set(i, "muted", bool(mv.get()))).pack(anchor="w")
        self._spin("Fade in (s)", "fade_in", 0, 30, 0.25, c.fade_in, lambda v: self._set(i, "fade_in", v))
        self._spin("Fade out (s)", "fade_out", 0, 30, 0.25, c.fade_out, lambda v: self._set(i, "fade_out", v))
        self._scale("Brightness", "brightness", -100, 100, int(c.brightness * 100), lambda v: self._set(i, "brightness", v / 100.0))
        self._scale("Contrast %", "contrast", 0, 300, int(c.contrast * 100), lambda v: self._set(i, "contrast", v / 100.0))
        self._scale("Colour %", "saturation", 0, 300, int(c.saturation * 100), lambda v: self._set(i, "saturation", v / 100.0))
        fv = tk.BooleanVar(value=c.flip)
        r = tk.Frame(self.insp_inner)
        r.pack(fill="x", pady=2)
        tk.Checkbutton(r, text="Flip left\u2194right", variable=fv, command=lambda: self._set(i, "flip", bool(fv.get()))).pack(side="left")
        tk.Button(r, text="\u21BB Turn 90\u00b0", command=lambda: self._set(i, "turn", (c.turn + 90) % 360), padx=6).pack(side="left", padx=8)
        if i > 0:
            r = self._row("Comes in with")
            var = tk.StringVar(value=ve.TRANSITION_NAMES[c.trans_kind])
            cb = ttk.Combobox(r, state="readonly", width=12, values=list(ve.TRANSITION_NAMES.values()), textvariable=var)
            cb.pack(side="left")
            back = {v: k for k, v in ve.TRANSITION_NAMES.items()}
            cb.bind("<<ComboboxSelected>>", lambda e: self._set(i, "trans_kind", back[var.get()]))
            self._spin("  for (s)", "trans_seconds", 0.1, 5, 0.1, c.trans_seconds, lambda v: self._set(i, "trans_seconds", v))
        r = tk.Frame(self.insp_inner)
        r.pack(fill="x", pady=(8, 0))
        tk.Button(r, text="Reset look", command=lambda: self._reset_look(i), padx=6).pack(side="left")
        tk.Button(r, text="Delete clip", command=self.delete_selected, padx=6).pack(side="left", padx=6)

    def _reset_look(self, i):
        for k, v in (("brightness", 0.0), ("contrast", 1.0), ("saturation", 1.0), ("flip", False), ("turn", 0), ("speed", 1.0)):
            self.project.set_prop(i, k, v)
        self.refresh()

    def _set(self, i, key, value):
        if self._building:
            return
        if self.project.set_prop(i, key, value):
            self.preview_key = None
            self.refresh()

    def _inspect_text(self, t, i):
        _label(self.insp_inner, "Text", font=("Segoe UI", 10, "bold")).pack(fill="x")
        box = tk.Text(self.insp_inner, width=30, height=3, wrap="word")
        box.insert("1.0", t.text)
        box.pack(fill="x", pady=4)
        box.bind("<FocusOut>", lambda e: self._set_text(i, text=box.get("1.0", "end-1c")))
        self.vars["text"] = box
        self._spin("Starts (s)", "t_start", 0, 100000, 0.25, t.start, lambda v: self._set_text(i, start=v))
        self._spin("Ends (s)", "t_end", 0, 100000, 0.25, t.end, lambda v: self._set_text(i, end=v))
        self._spin("Size %", "t_size", 1, 40, 0.5, t.size, lambda v: self._set_text(i, size=v))
        self._spin("Left\u2194right", "t_x", 0, 1, 0.05, t.x, lambda v: self._set_text(i, x=v))
        self._spin("Up\u2195down", "t_y", 0, 1, 0.05, t.y, lambda v: self._set_text(i, y=v))
        r = tk.Frame(self.insp_inner)
        r.pack(fill="x", pady=2)
        self.colour_btn = tk.Button(r, text="Colour", bg=t.color, fg="#000000" if t.color > "#888888" else "#ffffff", padx=8, command=lambda: self._pick_text_colour(i))
        self.colour_btn._own_style = True
        self.colour_btn.pack(side="left")
        bv, bov = tk.BooleanVar(value=t.box), tk.BooleanVar(value=t.bold)
        tk.Checkbutton(r, text="Box", variable=bv, command=lambda: self._set_text(i, box=bool(bv.get()))).pack(side="left", padx=6)
        tk.Checkbutton(r, text="Bold", variable=bov, command=lambda: self._set_text(i, bold=bool(bov.get()))).pack(side="left")
        _label(self.insp_inner, "Tip: drag the text in the preview to place it.", font=("Segoe UI", 8), fg="#666666").pack(fill="x", pady=(6, 0))
        tk.Button(self.insp_inner, text="Delete text", command=self.delete_selected, padx=6).pack(anchor="w", pady=6)

    def _fill_inspector_positions(self):
        if self.sel and self.sel[0] == "text" and "t_x" in getattr(self, "vars", {}):
            t = self.project.texts[self.sel[1]]
            self.vars["t_x"].set("%g" % round(t.x, 2))
            self.vars["t_y"].set("%g" % round(t.y, 2))

    def _pick_text_colour(self, i):
        rgb, hexc = colorchooser.askcolor(color=self.project.texts[i].color, parent=self, title="Text colour")
        if hexc:
            self._set_text(i, color=hexc)

    def _set_text(self, i, **kw):
        if self._building or i >= len(self.project.texts):
            return
        t = self.project.texts[i]
        if all(getattr(t, k) == v for k, v in kw.items()):
            return
        self.project.set_text(i, **kw)
        self.preview_key = None
        self.refresh()

    def _inspect_music(self, m, i):
        _label(self.insp_inner, f"Music: {m.label}", font=("Segoe UI", 10, "bold"), wraplength=250).pack(fill="x")
        self._scale("Volume %", "m_volume", 0, 400, int(m.volume * 100), lambda v: self._set_music(i, volume=v / 100.0))
        self._spin("Starts at (s)", "m_start", 0, 100000, 0.5, m.start, lambda v: self._set_music(i, start=v))
        self._spin("From (s)", "m_from", 0, 100000, 0.5, m.src_start, lambda v: self._set_music(i, src_start=v))
        self._spin("To (s)", "m_to", 0, 100000, 0.5, m.src_end, lambda v: self._set_music(i, src_end=v))
        self._spin("Fade in (s)", "m_fi", 0, 60, 0.5, m.fade_in, lambda v: self._set_music(i, fade_in=v))
        self._spin("Fade out (s)", "m_fo", 0, 60, 0.5, m.fade_out, lambda v: self._set_music(i, fade_out=v))
        tk.Button(self.insp_inner, text="Delete music", command=self.delete_selected, padx=6).pack(anchor="w", pady=8)

    def _set_music(self, i, **kw):
        if self._building or i >= len(self.project.music):
            return
        self.project.set_music(i, **kw)
        self.preview_key = None
        self.refresh()

    def refresh_inspector_values(self):
        """While dragging: keep the numbers in the inspector in step without rebuilding it."""
        if not self.sel or not getattr(self, "vars", None):
            return
        kind, i = self.sel
        try:
            if kind == "text" and "t_start" in self.vars:
                t = self.project.texts[i]
                self.vars["t_start"].set("%g" % round(t.start, 2))
                self.vars["t_end"].set("%g" % round(t.end, 2))
            elif kind == "music" and "m_start" in self.vars:
                m = self.project.music[i]
                self.vars["m_start"].set("%g" % round(m.start, 2))
                self.vars["m_from"].set("%g" % round(m.src_start, 2))
                self.vars["m_to"].set("%g" % round(m.src_end, 2))
        except (IndexError, tk.TclError):
            pass

    # ============================================================================ playing
    def toggle_play(self):
        if self.playing or self.preparing:
            self.stop_play()
            return
        if not self.project.clips:
            self.status_var.set("Put a video on the timeline first.")
            return
        if self.head >= self.project.duration - 0.05:
            self.head = 0.0
        key = ve.project_key(self.project)
        if self.preview_key == key and self.preview_path and os.path.isfile(self.preview_path):
            self._start_play()
            return
        self.preparing = True
        self.status_var.set("Preparing the preview\u2026")
        self._show_progress(True)
        proj = ve.Project()
        proj.load_dict(self.project.to_dict())
        out = os.path.join(tempfile.gettempdir(), f"tbx_preview_{os.getpid()}_{int(time.time())}.mp4")
        self.stop.clear()

        def work():
            try:
                ve.export(proj, out, progress=lambda f: self.q.put(("progress", f)), stop=self.stop, preview=True)
                self.q.put(("preview", key, out))
            except Cancelled:
                self.q.put(("preview_cancel",))
            except ve.EditError as e:
                self.q.put(("preview_fail", str(e)))
            except Exception as e:                                       # noqa: BLE001
                log_error()
                self.q.put(("preview_fail", f"The preview could not be made: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def _start_play(self):
        W = max(160, min(960, self._box()[0]))
        cw, ch = self.project.canvas
        H = ve.even(W * ch / float(cw))
        W = ve.even(W)
        fps = min(self.project.fps, 24)
        cmd = ve.video_pcm_command(self.preview_path, W, H, fps, start=self.head)
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=te.NO_WINDOW, bufsize=W * H * 3 * 4)
        except OSError:
            self.status_var.set("The preview could not be played.")
            return
        frames = queue.Queue(maxsize=30)
        st = {"proc": proc, "frames": frames, "t0": time.perf_counter(), "head0": self.head, "W": W, "H": H, "fps": fps, "n": 0, "done": False, "audio": None}
        self.play_state = st
        self.playing = True
        self.play_btn.config(text="\u23F8")
        self.status_var.set("Playing\u2026 (Space stops)")

        def read():
            size = W * H * 3
            try:
                while self.playing and self.play_state is st:
                    raw = proc.stdout.read(size)
                    if len(raw) < size:
                        break
                    frames.put(raw)
            except (OSError, ValueError):
                pass
            st["done"] = True
        threading.Thread(target=read, daemon=True).start()
        self._start_audio(st)
        self.after(10, self._play_tick)

    def _start_audio(self, st):
        factory = type(self).audio_backend_factory
        backend = None
        try:
            if factory is not None:
                backend = factory()
            else:
                from toolbox_app import audio_engine as ae
                if not ae.library_problem():
                    backend = ae.PawBackend()
        except Exception:                                                  # noqa: BLE001
            backend = None
        if backend is None:
            return
        try:
            dev = backend.default_output()
            handle = backend.open_playback(dev, 1024)
        except Exception:                                                  # noqa: BLE001
            return
        cmd = ve.audio_pcm_command(self.preview_path, start=st["head0"])
        try:
            ap = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=te.NO_WINDOW)
        except OSError:
            handle.close()
            return
        st["audio"] = (ap, handle)

        def pump():
            try:
                while self.playing and self.play_state is st:
                    data = ap.stdout.read(4096)
                    if not data:
                        break
                    handle.write(self._to_device(data, dev))
            except Exception:                                              # noqa: BLE001
                pass
        threading.Thread(target=pump, daemon=True).start()

    @staticmethod
    def _to_device(data, dev):
        from toolbox_app import audio_engine as ae
        conv = getattr(dev, "_tbx_conv", None)
        if conv is None:
            conv = ae.Converter(2, 48000, dev.channels, int(dev.rate), 1.0)
            try:
                dev._tbx_conv = conv
            except AttributeError:
                pass
        return conv.convert(bytes(data))

    def _play_tick(self):
        st = self.play_state
        if not self.playing or st is None:
            return
        want = st["head0"] + (time.perf_counter() - st["t0"])
        raw = None
        while True:
            try:
                nxt = st["frames"].get_nowait()
            except queue.Empty:
                break
            st["n"] += 1
            raw = nxt
            if st["head0"] + st["n"] / float(st["fps"]) >= want:
                break
        if raw is not None:
            try:
                self._set_frame(Image.frombytes("RGB", (st["W"], st["H"]), raw))
                self._draw_view()
            except (ValueError, tk.TclError):
                pass
        self.head = min(want, self.project.duration)
        self.update_time()
        self._move_playhead_only()
        if want >= self.project.duration or (st["done"] and st["frames"].empty()):
            self.stop_play()
            return
        self.after(30, self._play_tick)

    def _move_playhead_only(self):
        self.draw_timeline()
        hx = self._x(self.head)
        try:
            lo, hi = self.tl.xview()
            width = float(self.tl.cget("scrollregion").split()[2])
            if hx > hi * width - 40 or hx < lo * width:
                self.tl.xview_moveto(max(0.0, (hx - 80) / max(1.0, width)))
        except (tk.TclError, ValueError, IndexError):
            pass

    def stop_play(self):
        st, self.play_state = self.play_state, None
        was = self.playing or self.preparing
        self.playing = False
        if self.preparing:
            self.stop.set()
            self.preparing = False
            self._show_progress(False)
        if st is not None:
            for p in (st["proc"], (st["audio"] or (None,))[0]):
                if p is not None:
                    try:
                        p.terminate()
                    except OSError:
                        pass
            if st["audio"]:
                try:
                    st["audio"][1].close()
                except Exception:                                          # noqa: BLE001
                    pass
        try:
            self.play_btn.config(text="\u25B6")
        except tk.TclError:
            pass
        if was:
            self.request_frame()

    # ============================================================================ export
    def export_dialog(self, path=None, quality="Medium", fmt=None):
        if self.exporting:
            return False
        if not self.project.clips:
            self.status_var.set("Put a video on the timeline first.")
            return False
        missing = self.project.missing()
        if missing:
            messagebox.showwarning("Video tools", "These files can't be found any more:\n\n" + "\n".join(missing[:6]), parent=self)
            return False
        if path is None:
            default = (Path(self.project.path).stem if self.project.path else Path(self.project.clips[0].path).stem + " edit")
            fn = type(self).ask_export
            path = fn(self, default) if fn else filedialog.asksaveasfilename(
                parent=self, title="Export the video", initialfile=default + ".mp4", defaultextension=".mp4",
                filetypes=[("MP4 video", "*.mp4"), ("MKV video", "*.mkv"), ("WebM video", "*.webm")])
        if not path:
            return False
        fmt = fmt or Path(path).suffix.lstrip(".").lower()
        if fmt not in ve.OUT_FORMATS:
            fmt = "mp4"
            path = str(Path(path).with_suffix(".mp4"))
        self.stop_play()
        self.exporting = True
        self.export_path = path
        self.export_btn.config(state="disabled")
        self._show_progress(True)
        self.status_var.set(f"Exporting {Path(path).name}\u2026")
        proj = ve.Project()
        proj.load_dict(self.project.to_dict())
        self.stop.clear()

        def work():
            try:
                ve.export(proj, path, quality=quality, fmt=fmt, progress=lambda f: self.q.put(("progress", f)), stop=self.stop)
                self.q.put(("exported", path))
            except Cancelled:
                self.q.put(("export_cancel",))
            except ve.EditError as e:
                self.q.put(("export_fail", str(e)))
            except Exception as e:                                       # noqa: BLE001
                log_error()
                self.q.put(("export_fail", f"The video could not be made: {e}"))
        threading.Thread(target=work, daemon=True).start()
        return True

    def cancel_work(self):
        self.stop.set()

    def _show_progress(self, on):
        if on:
            self.progress.configure(value=0)
            self.progress.pack(fill="x", padx=10, pady=(4, 0), after=self.status)
            self.cancel_btn.pack(anchor="e", padx=10, pady=(2, 6))
        else:
            self.progress.pack_forget()
            self.cancel_btn.pack_forget()

    # ============================================================================ messages
    def _poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                try:
                    self._handle(msg)
                except tk.TclError:
                    return
                except Exception:                                        # noqa: BLE001
                    log_error()
        except queue.Empty:
            pass
        try:
            self.after(60, self._poll)
        except tk.TclError:
            pass

    def _handle(self, msg):
        kind = msg[0]
        if kind == "frame":
            self._frame_busy = False
            if msg[2] is not None and not self.playing:
                self._set_frame(msg[2])
                self._draw_view()
            if self._frame_want is not None and not self.playing:
                self.request_frame()
        elif kind == "thumb":
            key, img = msg[1], msg[2]
            if img is not None:
                self.thumbs[key] = ImageTk.PhotoImage(img)
                self.draw_timeline()
        elif kind == "progress":
            if self.exporting or self.preparing:
                self.progress.configure(value=msg[1])
        elif kind == "preview":
            self.preparing = False
            self._show_progress(False)
            if os.path.isfile(msg[2]):
                if self.preview_path and self.preview_path != msg[2]:
                    try:
                        os.remove(self.preview_path)
                    except OSError:
                        pass
                self.preview_path, self.preview_key = msg[2], msg[1]
                if msg[1] == ve.project_key(self.project):
                    self._start_play()
        elif kind == "preview_cancel":
            self.preparing = False
            self._show_progress(False)
            self.status_var.set("Stopped.")
        elif kind == "preview_fail":
            self.preparing = False
            self._show_progress(False)
            self.status_var.set(msg[1])
        elif kind == "exported":
            self.exporting = False
            self.export_btn.config(state="normal")
            self._show_progress(False)
            self.last_export = msg[1]
            size = os.path.getsize(msg[1]) if os.path.isfile(msg[1]) else 0
            self.status_var.set(f"Exported {Path(msg[1]).name} ({size / 1048576:.1f} MB).")
            self._offer_open(msg[1])
        elif kind == "export_cancel":
            self.exporting = False
            self.export_btn.config(state="normal")
            self._show_progress(False)
            self.status_var.set("Export cancelled. Nothing was saved.")
        elif kind == "export_fail":
            self.exporting = False
            self.export_btn.config(state="normal")
            self._show_progress(False)
            self.status_var.set(msg[1])
            messagebox.showwarning("Video tools", msg[1], parent=self)

    def _offer_open(self, path):
        fn = getattr(self.host, "after_export", None)
        if fn:
            fn(path)

    # ============================================================================ drawing everything again
    def refresh(self):
        self.refresh_bin()
        self.refresh_inspector()
        self.refresh_buttons()
        self.canvas_var.set(self._canvas_name())
        self.fps_var.set(str(self.project.fps))
        self.head = max(0.0, min(self.head, self.project.duration))
        if not self.project.clips:
            self.frame_img = None
        self._fit_view_height()
        self.update_time()
        self.draw_timeline()
        self._draw_view()
        self.request_frame()
        if self.drop_ok:
            filedrop.register(self.insp_inner, self._on_drop, self._drop_enter, self._drop_leave, tree=True)

    def refresh_buttons(self):
        pr = self.project
        self.undo_btn.config(state="normal" if pr.undo_stack else "disabled")
        self.redo_btn.config(state="normal" if pr.redo_stack else "disabled")
        self.split_btn.config(state="normal" if pr.clips else "disabled")
        self.delete_btn.config(state="normal" if self.sel else "disabled")

    def apply_theme(self, pal):
        self.pal = pal
        self.export_btn.config(bg=pal["accent"], fg=pal["accent_fg"], activebackground=pal["accent_hover"], activeforeground=pal["accent_fg"], relief="flat", bd=0)
        self.draw_timeline()

    def is_working(self):
        return self.exporting or self.preparing or self.playing

    def shutdown(self):
        self.stop.set()
        self.stop_play()
        if self.preview_path:
            try:
                os.remove(self.preview_path)
            except OSError:
                pass
            self.preview_path = None
