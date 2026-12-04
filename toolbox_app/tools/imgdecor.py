"""Three tabs of Image tools: Watermark (a text or logo on many pictures at once), Caption (meme text or bars of text on one
picture) and PDF (pictures into one PDF, or the pages of a PDF into pictures). The work itself is in
toolbox_app/imgdecor_engine.py; these are the windows."""
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

from PIL import Image, ImageTk

from toolbox_app import imgdecor_engine as ie
from toolbox_app.core import BaseTool, load_config, log_error, open_folder, save_config

PREVIEW_SIDE = 360


def _card(parent, expand=False):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="both" if expand else "x", expand=expand, padx=10, pady=(10, 0))
    inner = tk.Frame(card)
    inner.pack(fill="both" if expand else "x", expand=expand, padx=14, pady=12)
    return inner


def _settings(key):
    cfg = load_config().get(key, {})
    return cfg if isinstance(cfg, dict) else {}


class _DecorBase(BaseTool):
    """What the three tabs share: dialogs tests can replace, a status line, and work in a thread."""
    ask_files = staticmethod(lambda **kw: filedialog.askopenfilenames(**kw))
    ask_file = staticmethod(lambda **kw: filedialog.askopenfilename(**kw))
    ask_folder = staticmethod(lambda **kw: filedialog.askdirectory(**kw))
    ask_save = staticmethod(lambda **kw: filedialog.asksaveasfilename(**kw))
    ask_color = staticmethod(lambda **kw: colorchooser.askcolor(**kw))
    info = staticmethod(lambda title, text, parent: messagebox.showinfo(title, text, parent=parent))
    SETTINGS_KEY = ""

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.cfg = _settings(self.SETTINGS_KEY)
        self.busy = False
        self._progress = 0.0
        self._rows = {}
        self._photo = None
        self._preview_job = None

    # -- status line and progress
    def build_status(self, parent):
        self.progress = ttk.Progressbar(parent, maximum=100)
        self.progress.pack(fill="x", pady=(10, 0))
        self.status = tk.Label(parent, text="", anchor="w", justify="left", wraplength=640)
        self.status.pack(fill="x", pady=(4, 0))

    def say(self, text, error=False):
        self.status.config(text=text, fg="#c0392b" if error else "#555555")

    def save_settings(self, data):
        try:
            save_config({self.SETTINGS_KEY: data})
        except Exception:                                  # noqa: BLE001
            pass

    # -- work in a thread
    def run_work(self, work, done):
        """work() runs in a thread (call self.report(fraction, row_id, text) from it); done(result, error) runs here."""
        self.busy = True
        self._progress = 0.0
        self._rows = {}
        self.cancel.clear()
        self.progress.config(value=0)
        self.state_changed()

        def finished(result, error):
            self.busy = False
            self.progress.config(value=100 if error is None else self.progress["value"])
            self.state_changed()
            done(result, error)

        self.background(work, finished)
        self._tick()

    def report(self, fraction=None, row=None, text=None):
        if fraction is not None:
            self._progress = fraction
        if row is not None:
            self._rows[row] = text

    def _tick(self):
        if not self.busy or not self.winfo_exists():
            return
        self.progress.config(value=self._progress * 100)
        self.apply_rows(dict(self._rows))
        self.after(80, self._tick)

    def apply_rows(self, rows):
        pass

    def state_changed(self):
        pass

    # -- the panel answers the questions every tab of Image tools gets
    def is_working(self):
        return bool(self.busy)

    def needs_saving(self):
        return False

    def stop_work(self):
        self.cancel.set()

    def destroy(self):
        self.stop_work()
        super().destroy()

    def thumb_label(self, parent):
        box = tk.Frame(parent, width=PREVIEW_SIDE, height=int(PREVIEW_SIDE / 1.4))
        box.pack_propagate(False)
        label = tk.Label(box, text="Add a picture to see it here.", anchor="center", justify="center")
        label.pack(fill="both", expand=True)
        return box, label

    def show_image(self, label, img):
        if img is None:
            label.config(image="", text="Add a picture to see it here.")
            self._photo = None
            return
        shown = img.copy()
        shown.thumbnail((PREVIEW_SIDE, int(PREVIEW_SIDE / 1.4)), Image.LANCZOS)
        self._photo = ImageTk.PhotoImage(shown.convert("RGBA"))
        label.config(image=self._photo, text="")

    def choose_color(self, current):
        try:
            result = type(self).ask_color(parent=self, color=current, title="Choose a colour")
        except tk.TclError:
            return None
        rgb = result[1] if result else None
        return rgb if isinstance(rgb, str) and rgb.startswith("#") else None

    def later_preview(self, *_):
        if self._preview_job is not None:
            try:
                self.after_cancel(self._preview_job)
            except tk.TclError:
                pass
        self._preview_job = self.after(150, self.refresh_preview)

    def refresh_preview(self):
        self._preview_job = None


# ---------------------------------------------------------------------------------------------- Watermark
class WatermarkTool(_DecorBase):
    TITLE = "Watermark"
    SETTINGS_KEY = "imgwatermark"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = self.cfg
        self.items = []                                   # Paths
        self.logo_path = None
        self.logo_img = None
        self.last_dir = None
        self.color = cfg.get("color") if isinstance(cfg.get("color"), str) else "#ffffff"
        body = self.body

        top = _card(body)
        tk.Label(top, text="Put your name or a logo on pictures, so they can't be passed off as someone else's. "
                           "The originals are never changed: the new pictures get a new name.", anchor="w", justify="left",
                 wraplength=640).pack(fill="x")
        bar = tk.Frame(top)
        bar.pack(fill="x", pady=(8, 0))
        tk.Button(bar, text="Add pictures...", command=self.add_files).pack(side="left")
        tk.Button(bar, text="Add folder...", command=self.add_folder).pack(side="left", padx=6)
        tk.Button(bar, text="Clear", command=self.clear).pack(side="right")
        tk.Button(bar, text="Remove selected", command=self.remove_selected).pack(side="right", padx=6)
        box = tk.Frame(top)
        box.pack(fill="x", pady=(8, 0))
        self.tree = ttk.Treeview(box, columns=("picture", "result"), show="headings", height=4, selectmode="extended")
        self.tree.heading("picture", text="Picture")
        self.tree.heading("result", text="Result")
        self.tree.column("picture", width=300, anchor="w")
        self.tree.column("result", width=320, anchor="w")
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="x", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.later_preview())
        self.tree.bind("<Delete>", lambda e: self.remove_selected())

        mid = _card(body)
        cols = tk.Frame(mid)
        cols.pack(fill="x")
        left = tk.Frame(cols)
        left.pack(side="left", fill="both", expand=True)
        row = tk.Frame(left)
        row.pack(fill="x")
        tk.Label(row, text="Text", width=9, anchor="w").pack(side="left")
        self.text_var = tk.StringVar(value=cfg.get("text", ""))
        self.text_entry = tk.Entry(row, textvariable=self.text_var)
        self.text_entry.pack(side="left", fill="x", expand=True)
        self.color_btn = tk.Button(row, text="Colour", command=self.pick_color)
        self.color_btn.pack(side="left", padx=(6, 0))
        row = tk.Frame(left)
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text="Logo", width=9, anchor="w").pack(side="left")
        self.logo_btn = tk.Button(row, text="Choose a logo...", command=self.pick_logo)
        self.logo_btn.pack(side="left")
        self.logo_clear = tk.Button(row, text="No logo", command=self.clear_logo)
        self.logo_clear.pack(side="left", padx=6)
        self.logo_label = tk.Label(row, text="none", anchor="w", fg="#777777")
        self.logo_label.pack(side="left")
        row = tk.Frame(left)
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text="Place", width=9, anchor="w").pack(side="left")
        self.pos_var = tk.StringVar(value=cfg.get("position") if cfg.get("position") in ie.POSITIONS else "Bottom right")
        self.pos_box = ttk.Combobox(row, textvariable=self.pos_var, values=ie.POSITIONS, state="readonly", width=14)
        self.pos_box.pack(side="left")
        self.tile_var = tk.BooleanVar(value=bool(cfg.get("tile", False)))
        tk.Checkbutton(row, text="Repeat it all over the picture", variable=self.tile_var, command=self.later_preview).pack(side="left", padx=10)
        self.pos_box.bind("<<ComboboxSelected>>", self.later_preview)
        self.opacity = self.slider(left, "Strength", 5, 100, cfg.get("opacity", 50), "%")
        self.size = self.slider(left, "Size", 5, 90, cfg.get("size", 25), "% of the width")
        self.angle = self.slider(left, "Turn", -90, 90, cfg.get("angle", 0), "°")
        right = tk.Frame(cols)
        right.pack(side="right", padx=(12, 0))
        self.preview_box, self.preview = self.thumb_label(right)
        self.preview_box.pack()
        self.text_var.trace_add("write", lambda *a: (self.later_preview(), self.state_changed()))

        out = _card(body)
        self.where_var = tk.StringVar(value=cfg.get("where") if cfg.get("where") in ("next", "folder") else "next")
        tk.Radiobutton(out, text="Save next to the originals (name_watermarked)", variable=self.where_var, value="next",
                       command=self.state_changed).pack(anchor="w")
        row = tk.Frame(out)
        row.pack(fill="x")
        tk.Radiobutton(row, text="Save in a folder:", variable=self.where_var, value="folder",
                       command=self.state_changed).pack(side="left")
        self.dest_var = tk.StringVar(value=cfg.get("folder", ""))
        self.dest_entry = tk.Entry(row, textvariable=self.dest_var)
        self.dest_entry.pack(side="left", fill="x", expand=True, padx=6)
        self.dest_btn = tk.Button(row, text="Browse...", command=self.pick_dest)
        self.dest_btn.pack(side="left")
        row = tk.Frame(out)
        row.pack(fill="x", pady=(10, 0))
        self.go_btn = tk.Button(row, text="Add the watermark", font=("Segoe UI", 10, "bold"), padx=14, pady=4, command=self.start)
        self.go_btn.pack(side="left")
        self.stop_btn = tk.Button(row, text="Stop", command=self.cancel.set, state="disabled")
        self.stop_btn.pack(side="left", padx=6)
        tk.Button(row, text="Open the folder", command=self.open_dest).pack(side="right")
        self.build_status(out)
        self.state_changed()

    def slider(self, parent, label, lo, hi, value, unit):
        row = tk.Frame(parent)
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text=label, width=9, anchor="w").pack(side="left")
        var = tk.DoubleVar(value=max(lo, min(hi, float(value))))
        scale = tk.Scale(row, from_=lo, to=hi, orient="horizontal", variable=var, showvalue=False, length=220,
                         command=lambda v: self.later_preview())
        scale.pack(side="left")
        shown = tk.Label(row, text="", width=16, anchor="w")
        shown.pack(side="left", padx=6)
        var.trace_add("write", lambda *a: shown.config(text=f"{var.get():.0f} {unit}"))
        shown.config(text=f"{var.get():.0f} {unit}")
        return var

    # -- pictures
    def add_paths(self, paths):
        added = 0
        for p in paths or []:
            p = Path(p)
            if p.is_file() and p.suffix.lower() in ie.READ_EXTS and p not in self.items:
                self.items.append(p)
                self.tree.insert("", "end", iid=str(p), values=(p.name, ""))
                added += 1
        if added:
            if not self.tree.selection():
                self.tree.selection_set(str(self.items[0]))
            self.later_preview()
        self.state_changed()
        return added

    def open_file(self, path):
        return self.add_paths([path]) > 0

    def open_files(self, paths):
        return self.add_paths(paths) > 0

    def add_files(self):
        exts = " ".join(f"*{e}" for e in ie.READ_EXTS)
        self.add_paths(type(self).ask_files(parent=self, title="Choose pictures", filetypes=[("Pictures", exts), ("All files", "*.*")]))

    def add_folder(self):
        folder = type(self).ask_folder(parent=self, title="Choose a folder of pictures")
        if folder:
            self.add_paths(ie.list_pictures(folder))

    def remove_selected(self):
        if self.busy:
            return
        for iid in self.tree.selection():
            self.tree.delete(iid)
            self.items = [p for p in self.items if str(p) != iid]
        self.later_preview()
        self.state_changed()

    def clear(self):
        if self.busy:
            return
        self.tree.delete(*self.tree.get_children())
        self.items = []
        self.later_preview()
        self.state_changed()

    def pick_logo(self):
        path = type(self).ask_file(parent=self, title="Choose a logo", filetypes=[("Pictures", " ".join(f"*{e}" for e in ie.READ_EXTS)), ("All files", "*.*")])
        if not path:
            return
        try:
            self.logo_img = ie.open_picture(path)
        except ie.DecorError as e:
            self.say(str(e), True)
            return
        self.logo_path = Path(path)
        self.logo_label.config(text=self.logo_path.name)
        self.later_preview()
        self.state_changed()

    def clear_logo(self):
        self.logo_path = self.logo_img = None
        self.logo_label.config(text="none")
        self.later_preview()
        self.state_changed()

    def pick_color(self):
        color = self.choose_color(self.color)
        if color:
            self.color = color
            self.later_preview()

    def pick_dest(self):
        folder = type(self).ask_folder(parent=self, title="Where should the new pictures go?")
        if folder:
            self.dest_var.set(folder)

    def open_dest(self):
        target = self.last_dir or (self.dest_var.get() if self.where_var.get() == "folder" else
                                   (str(self.items[0].parent) if self.items else ""))
        if target and Path(target).exists():
            open_folder(Path(target))
        else:
            self.info(self.TITLE, "Nothing to open yet.", self)

    # -- the look
    def options(self):
        return dict(text=self.text_var.get(), logo=self.logo_img, position=self.pos_var.get(), opacity=self.opacity.get() / 100,
                    size_pct=self.size.get(), tile=bool(self.tile_var.get()), angle=self.angle.get(), color=self.color)

    def selected_path(self):
        sel = self.tree.selection()
        if sel:
            return Path(sel[0])
        return self.items[0] if self.items else None

    def refresh_preview(self):
        self._preview_job = None
        path = self.selected_path()
        if path is None:
            self.show_image(self.preview, None)
            return
        try:
            img = ie.open_picture(path)
            img.thumbnail((900, 900), Image.LANCZOS)
            shown = ie.apply_watermark(img, **self.options()) if (self.text_var.get().strip() or self.logo_img is not None) else img
        except ie.DecorError as e:
            self.preview.config(image="", text=str(e))
            return
        self.show_image(self.preview, shown)

    def state_changed(self):
        if not hasattr(self, "go_btn"):
            return
        has_mark = bool(self.text_var.get().strip()) or self.logo_img is not None
        self.go_btn.config(state="normal" if self.items and has_mark and not self.busy else "disabled")
        self.stop_btn.config(state="normal" if self.busy else "disabled")
        folder = "normal" if self.where_var.get() == "folder" and not self.busy else "disabled"
        self.dest_entry.config(state=folder)
        self.dest_btn.config(state=folder)

    def apply_rows(self, rows):
        for iid, text in rows.items():
            if self.tree.exists(iid):
                self.tree.set(iid, "result", text)

    # -- the work
    def start(self):
        if self.busy:
            return False
        if not self.items:
            self.say("Add some pictures first.", True)
            return False
        if not (self.text_var.get().strip() or self.logo_img is not None):
            self.say("Type a text or choose a logo first.", True)
            return False
        out_dir = None
        if self.where_var.get() == "folder":
            out_dir = Path(self.dest_var.get().strip() or ".")
            try:
                out_dir.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                self.say(f"I can't use that folder ({e.strerror or e}).", True)
                return False
        opts = self.options()
        jobs = list(self.items)
        self.save_settings({"text": opts["text"], "position": opts["position"], "tile": opts["tile"], "opacity": self.opacity.get(),
                            "size": self.size.get(), "angle": self.angle.get(), "color": self.color,
                            "where": self.where_var.get(), "folder": self.dest_var.get()})
        for p in jobs:
            self._set_row(p, "Waiting")
        self.say("Working...")

        def work():
            made = fails = 0
            for i, p in enumerate(jobs):
                if self.cancel.is_set():
                    break
                self.report(row=str(p), text="Working...")
                try:
                    dst = ie.watermark_file(p, out_dir, **opts)
                except ie.DecorError as e:
                    fails += 1
                    self.report(row=str(p), text=str(e))
                except Exception as e:                      # noqa: BLE001
                    log_error()
                    fails += 1
                    self.report(row=str(p), text=f"{e.__class__.__name__}: {e}")
                else:
                    made += 1
                    self.report(row=str(p), text=f"Done: {dst.name}")
                    self.last_dir = str(dst.parent)
                self.report(fraction=(i + 1) / len(jobs))
            return made, fails, bool(self.cancel.is_set())

        def done(result, error):
            self.apply_rows(dict(self._rows))
            if error is not None:
                self.say(f"That didn't work: {error}", True)
                return
            made, fails, stopped = result
            self.say(("Stopped. " if stopped else "") + f"{made} picture{'s' if made != 1 else ''} done" +
                     (f", {fails} failed" if fails else "") + ".", bool(fails and not made))

        self.run_work(work, done)
        return True

    def _set_row(self, path, text):
        if self.tree.exists(str(path)):
            self.tree.set(str(path), "result", text)


# ---------------------------------------------------------------------------------------------- Caption
class CaptionTool(_DecorBase):
    TITLE = "Caption"
    SETTINGS_KEY = "imgcaption"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = self.cfg
        self.path = None
        self.img = None
        self.result = None
        self.color = cfg.get("color") if isinstance(cfg.get("color"), str) else "#ffffff"
        body = self.body
        top = _card(body)
        tk.Label(top, text="Write text on a picture: big outlined meme letters at the top and bottom, or plain text on a white "
                           "band above and below it.", anchor="w", justify="left", wraplength=640).pack(fill="x")
        row = tk.Frame(top)
        row.pack(fill="x", pady=(8, 0))
        tk.Button(row, text="Open a picture...", command=self.choose).pack(side="left")
        self.name_label = tk.Label(row, text="no picture yet", anchor="w", fg="#777777")
        self.name_label.pack(side="left", padx=8)
        mid = _card(body)
        cols = tk.Frame(mid)
        cols.pack(fill="x")
        left = tk.Frame(cols)
        left.pack(side="left", fill="both", expand=True)
        self.top_var = tk.StringVar(value=cfg.get("top", ""))
        self.bottom_var = tk.StringVar(value=cfg.get("bottom", ""))
        for label, var in (("Top text", self.top_var), ("Bottom text", self.bottom_var)):
            row = tk.Frame(left)
            row.pack(fill="x", pady=(0, 6))
            tk.Label(row, text=label, width=11, anchor="w").pack(side="left")
            tk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)
            var.trace_add("write", lambda *a: self.later_preview())
        row = tk.Frame(left)
        row.pack(fill="x", pady=(0, 6))
        tk.Label(row, text="Style", width=11, anchor="w").pack(side="left")
        self.style_var = tk.StringVar(value=cfg.get("style") if cfg.get("style") in ("meme", "bar") else "meme")
        tk.Radiobutton(row, text="Meme (on the picture)", variable=self.style_var, value="meme", command=self.later_preview).pack(side="left")
        tk.Radiobutton(row, text="Bars (white band)", variable=self.style_var, value="bar", command=self.later_preview).pack(side="left", padx=8)
        row = tk.Frame(left)
        row.pack(fill="x")
        tk.Label(row, text="Size", width=11, anchor="w").pack(side="left")
        self.size = tk.DoubleVar(value=float(cfg.get("size", 11)))
        tk.Scale(row, from_=4, to=24, orient="horizontal", variable=self.size, showvalue=False, length=200,
                 command=lambda v: self.later_preview()).pack(side="left")
        self.color_btn = tk.Button(row, text="Text colour", command=self.pick_color)
        self.color_btn.pack(side="left", padx=10)
        right = tk.Frame(cols)
        right.pack(side="right", padx=(12, 0))
        self.preview_box, self.preview = self.thumb_label(right)
        self.preview_box.pack()
        out = _card(body)
        row = tk.Frame(out)
        row.pack(fill="x")
        self.save_btn = tk.Button(row, text="Save as...", font=("Segoe UI", 10, "bold"), padx=14, pady=4, command=self.save_as)
        self.save_btn.pack(side="left")
        self.paint_btn = tk.Button(row, text="Open in Paint", command=self.send_to_paint)
        self.paint_btn.pack(side="left", padx=6)
        self.status = tk.Label(out, text="", anchor="w", justify="left", wraplength=640)
        self.status.pack(fill="x", pady=(8, 0))
        self.progress = ttk.Progressbar(out, maximum=100)      # (the shared helpers expect one; never shown)
        self.state_changed()

    def choose(self):
        path = type(self).ask_file(parent=self, title="Choose a picture",
                                   filetypes=[("Pictures", " ".join(f"*{e}" for e in ie.READ_EXTS)), ("All files", "*.*")])
        if path:
            self.open_file(path)

    def open_file(self, path):
        try:
            self.img = ie.open_picture(path)
        except ie.DecorError as e:
            self.say(str(e), True)
            return False
        self.img.thumbnail((3000, 3000), Image.LANCZOS)
        self.path = Path(path)
        self.name_label.config(text=self.path.name)
        self.say("")
        self.refresh_preview()
        return True

    def open_files(self, paths):
        return bool(paths) and self.open_file(list(paths)[0])

    def pick_color(self):
        color = self.choose_color(self.color)
        if color:
            self.color = color
            self.later_preview()

    def render(self, img=None):
        img = img if img is not None else self.img
        return ie.caption_image(img, top=self.top_var.get(), bottom=self.bottom_var.get(), style=self.style_var.get(),
                                size_pct=self.size.get(), color=self.color)

    def refresh_preview(self):
        self._preview_job = None
        if self.img is None:
            self.show_image(self.preview, None)
            self.state_changed()
            return
        small = self.img.copy()
        small.thumbnail((900, 900), Image.LANCZOS)
        try:
            shown = self.render(small) if (self.top_var.get().strip() or self.bottom_var.get().strip()) else small
        except ie.DecorError:
            shown = small
        self.show_image(self.preview, shown)
        self.state_changed()

    def state_changed(self):
        if not hasattr(self, "save_btn"):
            return
        ready = self.img is not None and bool(self.top_var.get().strip() or self.bottom_var.get().strip())
        self.save_btn.config(state="normal" if ready else "disabled")
        self.paint_btn.config(state="normal" if ready else "disabled")

    def save_as(self):
        if self.img is None:
            self.say("Open a picture first.", True)
            return None
        try:
            result = self.render()
        except ie.DecorError as e:
            self.say(str(e), True)
            return None
        suggested = ie.unique_path(self.path.with_name(self.path.stem + "_caption" + (self.path.suffix if self.path.suffix.lower() in ie.READ_EXTS else ".png")))
        dest = type(self).ask_save(parent=self, title="Save the picture", initialdir=str(suggested.parent), initialfile=suggested.name,
                                   defaultextension=suggested.suffix, filetypes=[("Pictures", "*.png *.jpg *.webp"), ("All files", "*.*")])
        if not dest:
            return None
        try:
            ie.save_like(result, dest)
        except (OSError, ValueError) as e:
            self.say(f"Couldn't save it: {e}", True)
            return None
        self.say(f"Saved {Path(dest).name}.")
        return Path(dest)

    def send_to_paint(self):
        from toolbox_app import core
        try:
            result = self.render()
            tmp = Path(tempfile.mkdtemp(prefix="toolbox_caption_")) / ((self.path.stem if self.path else "caption") + ".png")
            ie.save_like(result, tmp)
        except (ie.DecorError, OSError) as e:
            self.say(str(e), True)
            return False
        if not core.send_to_paint(str(tmp)):
            self.say("Paint couldn't be opened from here.", True)
            return False
        return True

    def destroy(self):
        self.save_settings({"top": self.top_var.get(), "bottom": self.bottom_var.get(), "style": self.style_var.get(),
                            "size": self.size.get(), "color": self.color})
        super().destroy()


# ---------------------------------------------------------------------------------------------- PDF
class PdfPicturesTool(_DecorBase):
    TITLE = "PDF"
    SETTINGS_KEY = "imgpdf"
    DPIS = ("72", "100", "150", "200", "300")

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = self.cfg
        self.items = []
        self.pdf_path = None
        self.pdf_pages = 0
        self.last_dir = None
        body = self.body

        a = _card(body)
        tk.Label(a, text="Pictures to a PDF", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")
        tk.Label(a, text="One page per picture, in the order of the list.", anchor="w").pack(fill="x")
        bar = tk.Frame(a)
        bar.pack(fill="x", pady=(8, 0))
        tk.Button(bar, text="Add pictures...", command=self.add_files).pack(side="left")
        tk.Button(bar, text="Add folder...", command=self.add_folder).pack(side="left", padx=6)
        tk.Button(bar, text="Clear", command=self.clear).pack(side="right")
        tk.Button(bar, text="Remove selected", command=self.remove_selected).pack(side="right", padx=6)
        box = tk.Frame(a)
        box.pack(fill="x", pady=(8, 0))
        self.tree = ttk.Treeview(box, columns=("n", "picture"), show="headings", height=5, selectmode="extended")
        self.tree.heading("n", text="#")
        self.tree.heading("picture", text="Picture")
        self.tree.column("n", width=40, anchor="e", stretch=False)
        self.tree.column("picture", width=520, anchor="w")
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="x", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Delete>", lambda e: self.remove_selected())
        mv = tk.Frame(a)
        mv.pack(fill="x", pady=(6, 0))
        tk.Button(mv, text="Move up", command=lambda: self.move(-1)).pack(side="left")
        tk.Button(mv, text="Move down", command=lambda: self.move(1)).pack(side="left", padx=6)
        tk.Button(mv, text="Sort by name", command=self.sort_names).pack(side="left")
        opt = tk.Frame(a)
        opt.pack(fill="x", pady=(10, 0))
        tk.Label(opt, text="Page size").pack(side="left")
        self.page_var = tk.StringVar(value=cfg.get("page") if cfg.get("page") in ie.PAGE_SIZES else "Same as the picture")
        ttk.Combobox(opt, textvariable=self.page_var, values=list(ie.PAGE_SIZES), state="readonly", width=20).pack(side="left", padx=6)
        tk.Label(opt, text="Margin (mm)").pack(side="left", padx=(10, 0))
        self.margin_var = tk.StringVar(value=str(cfg.get("margin", 0)))
        tk.Spinbox(opt, from_=0, to=50, width=4, textvariable=self.margin_var).pack(side="left", padx=6)
        self.make_btn = tk.Button(opt, text="Create the PDF...", font=("Segoe UI", 10, "bold"), padx=12, pady=3, command=self.make_pdf)
        self.make_btn.pack(side="right")

        b = _card(body)
        tk.Label(b, text="PDF to pictures", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x")
        tk.Label(b, text="Save the pages of a PDF as PNG or JPEG pictures.", anchor="w").pack(fill="x")
        row = tk.Frame(b)
        row.pack(fill="x", pady=(8, 0))
        tk.Button(row, text="Choose a PDF...", command=self.choose_pdf).pack(side="left")
        self.pdf_label = tk.Label(row, text="no PDF yet", anchor="w", fg="#777777")
        self.pdf_label.pack(side="left", padx=8)
        row = tk.Frame(b)
        row.pack(fill="x", pady=(8, 0))
        tk.Label(row, text="Pages").pack(side="left")
        self.pages_var = tk.StringVar(value="")
        tk.Entry(row, textvariable=self.pages_var, width=14).pack(side="left", padx=6)
        tk.Label(row, text="(empty = all, or like 1-3, 5)", fg="#777777").pack(side="left")
        tk.Label(row, text="Picture type").pack(side="left", padx=(14, 0))
        self.fmt_var = tk.StringVar(value=cfg.get("format") if cfg.get("format") in ("PNG", "JPG") else "PNG")
        ttk.Combobox(row, textvariable=self.fmt_var, values=["PNG", "JPG"], state="readonly", width=6).pack(side="left", padx=6)
        tk.Label(row, text="Sharpness (dpi)").pack(side="left", padx=(8, 0))
        self.dpi_var = tk.StringVar(value=str(cfg.get("dpi", "150")) if str(cfg.get("dpi", "150")) in self.DPIS else "150")
        ttk.Combobox(row, textvariable=self.dpi_var, values=list(self.DPIS), state="readonly", width=5).pack(side="left", padx=6)
        row = tk.Frame(b)
        row.pack(fill="x", pady=(8, 0))
        tk.Label(row, text="Save in").pack(side="left")
        self.dest_var = tk.StringVar(value="")
        tk.Entry(row, textvariable=self.dest_var).pack(side="left", fill="x", expand=True, padx=6)
        tk.Button(row, text="Browse...", command=self.pick_dest).pack(side="left")
        self.pages_btn = tk.Button(b, text="Save the pages", font=("Segoe UI", 10, "bold"), padx=12, pady=3, command=self.save_pages)
        self.pages_btn.pack(anchor="w", pady=(10, 0))
        row = tk.Frame(b)
        row.pack(fill="x")
        tk.Button(row, text="Stop", command=self.cancel.set).pack(side="left", pady=(8, 0))
        tk.Button(row, text="Open the folder", command=self.open_dest).pack(side="right", pady=(8, 0))
        self.build_status(b)
        self.state_changed()

    # -- pictures list
    def add_paths(self, paths):
        added = 0
        for p in paths or []:
            p = Path(p)
            if p.is_file() and p.suffix.lower() in ie.READ_EXTS:
                self.items.append(p)
                added += 1
        self.refill()
        return added

    def refill(self):
        self.tree.delete(*self.tree.get_children())
        for i, p in enumerate(self.items):
            self.tree.insert("", "end", iid=str(i), values=(i + 1, str(p)))
        self.state_changed()

    def add_files(self):
        exts = " ".join(f"*{e}" for e in ie.READ_EXTS)
        self.add_paths(type(self).ask_files(parent=self, title="Choose pictures", filetypes=[("Pictures", exts), ("All files", "*.*")]))

    def add_folder(self):
        folder = type(self).ask_folder(parent=self, title="Choose a folder of pictures")
        if folder:
            self.add_paths(ie.list_pictures(folder))

    def remove_selected(self):
        drop = {int(i) for i in self.tree.selection()}
        self.items = [p for i, p in enumerate(self.items) if i not in drop]
        self.refill()

    def clear(self):
        self.items = []
        self.refill()

    def sort_names(self):
        self.items.sort(key=lambda p: p.name.lower())
        self.refill()

    def move(self, step):
        sel = sorted(int(i) for i in self.tree.selection())
        if not sel:
            return
        order = list(range(len(self.items)))
        for i in (sel if step < 0 else reversed(sel)):
            j = i + step
            if 0 <= j < len(order) and j not in sel:
                order[i], order[j] = order[j], order[i]
        self.items = [self.items[k] for k in order]
        self.refill()
        self.tree.selection_set([str(max(0, min(len(self.items) - 1, i + step))) for i in sel])

    def open_file(self, path):
        if str(path).lower().endswith(".pdf"):
            return self.set_pdf(path)
        return self.add_paths([path]) > 0

    def open_files(self, paths):
        paths = list(paths or [])
        pdfs = [p for p in paths if str(p).lower().endswith(".pdf")]
        pics = [p for p in paths if p not in pdfs]
        ok = bool(pics) and self.add_paths(pics) > 0
        if pdfs:
            ok = self.set_pdf(pdfs[0]) or ok
        return ok

    # -- pictures to PDF
    def make_pdf(self):
        if self.busy:
            return None
        if not self.items:
            self.say("Add some pictures first.", True)
            return None
        try:
            margin = float(self.margin_var.get() or 0)
        except ValueError:
            self.say("The margin must be a number of millimetres.", True)
            return None
        first = self.items[0]
        dest = type(self).ask_save(parent=self, title="Save the PDF", initialdir=str(first.parent), initialfile=first.stem + ".pdf",
                                   defaultextension=".pdf", filetypes=[("PDF", "*.pdf")])
        if not dest:
            return None
        self.save_settings({"page": self.page_var.get(), "margin": margin, "format": self.fmt_var.get(), "dpi": self.dpi_var.get()})
        pics, page = list(self.items), self.page_var.get()
        self.say("Making the PDF...")

        def work():
            return ie.images_to_pdf(pics, dest, page=page, margin_mm=margin, progress=self.report, cancelled=self.cancel.is_set)

        def done(result, error):
            if error is not None:
                self.say(str(error) if isinstance(error, ie.DecorError) else f"That didn't work: {error}", True)
                return
            self.last_dir = str(Path(result).parent)
            self.say(f"Saved {Path(result).name} ({len(pics)} page{'s' if len(pics) != 1 else ''}).")

        self.run_work(work, done)
        return Path(dest)

    # -- PDF to pictures
    def choose_pdf(self):
        path = type(self).ask_file(parent=self, title="Choose a PDF", filetypes=[("PDF", "*.pdf"), ("All files", "*.*")])
        if path:
            self.set_pdf(path)

    def set_pdf(self, path):
        try:
            count = ie.pdf_page_count(path)
        except ie.DecorError as e:
            self.say(str(e), True)
            return False
        self.pdf_path, self.pdf_pages = Path(path), count
        self.pdf_label.config(text=f"{self.pdf_path.name}  ({count} page{'s' if count != 1 else ''})")
        self.dest_var.set(str(self.pdf_path.with_name(self.pdf_path.stem + "_pages")))
        self.say("")
        self.state_changed()
        return True

    def pick_dest(self):
        folder = type(self).ask_folder(parent=self, title="Where should the pictures go?")
        if folder:
            self.dest_var.set(folder)

    def save_pages(self):
        if self.busy:
            return None
        if self.pdf_path is None:
            self.say("Choose a PDF first.", True)
            return None
        try:
            pages = ie.parse_pages(self.pages_var.get(), self.pdf_pages)
        except ie.DecorError as e:
            self.say(str(e), True)
            return None
        out = Path(self.dest_var.get().strip() or self.pdf_path.with_name(self.pdf_path.stem + "_pages"))
        pdf, fmt, dpi = self.pdf_path, self.fmt_var.get(), int(self.dpi_var.get())
        self.save_settings({"page": self.page_var.get(), "margin": self.margin_var.get(), "format": fmt, "dpi": self.dpi_var.get()})
        self.say("Saving the pages...")

        def work():
            return ie.pdf_to_images(pdf, out, fmt=fmt, dpi=dpi, pages=pages, progress=self.report, cancelled=self.cancel.is_set)

        def done(result, error):
            if error is not None:
                self.say(str(error) if isinstance(error, ie.DecorError) else f"That didn't work: {error}", True)
                return
            self.last_dir = str(out)
            self.say(f"Saved {len(result)} picture{'s' if len(result) != 1 else ''} in {out.name}.")

        self.run_work(work, done)
        return out

    def open_dest(self):
        target = self.last_dir or self.dest_var.get() or (str(self.items[0].parent) if self.items else "")
        if target and Path(target).exists():
            open_folder(Path(target))
        else:
            self.info(self.TITLE, "Nothing to open yet.", self)

    def state_changed(self):
        if not hasattr(self, "make_btn"):
            return
        self.make_btn.config(state="normal" if self.items and not self.busy else "disabled")
        self.pages_btn.config(state="normal" if self.pdf_path is not None and not self.busy else "disabled")
