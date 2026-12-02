"""Batch image tools: crop to a ratio, resize, convert and compress many pictures the same way. The pictures on the list
are all treated with the steps that are switched on; the preview shows what the picked picture will look like and how
big the saved file will be. Originals are not touched unless "Replace the original" is chosen (it asks first)."""
import itertools
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import ImageTk

from toolbox_app import imgbatch_engine as ie
from toolbox_app import core, resizer
from toolbox_app.core import BaseTool, Cancelled, load_config, log_error, open_folder, save_config

SETTINGS_KEY = "imgbatch"
PREVIEW_SIDE = 300


def _card(parent, expand=False):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="both" if expand else "x", expand=expand, padx=10, pady=(10, 0))
    inner = tk.Frame(card)
    inner.pack(fill="both" if expand else "x", expand=expand, padx=14, pady=12)
    return inner


def human(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


class BatchImageTool(BaseTool):
    TITLE = "Batch image tools"
    # replaced in tests so no window opens
    ask_files = staticmethod(lambda **kw: filedialog.askopenfilenames(**kw))
    ask_folder = staticmethod(lambda **kw: filedialog.askdirectory(**kw))
    confirm = staticmethod(lambda title, text, parent: messagebox.askyesno(title, text, parent=parent, icon="warning", default="no"))

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg = cfg if isinstance(cfg, dict) else {}
        self.items = []                              # {"id", "path", "status", "result"}
        self._ids = itertools.count(1)
        self.busy = False
        self.last_dir = None
        self._token = 0
        self._photo = None
        self._after = None
        body = self.body
        d = ie.DEFAULTS

        def get(key, kind=None):
            v = cfg.get(key, d[key])
            return v

        top = _card(body)
        tk.Label(top, text="Do the same thing to many pictures: cut them to a shape, make them smaller, change the format "
                           "or make the files lighter. Your originals are kept.", anchor="w", justify="left",
                 wraplength=640).pack(fill="x")
        bar = tk.Frame(top)
        bar.pack(fill="x", pady=(8, 0))
        tk.Button(bar, text="Add pictures...", command=self.add_files).pack(side="left")
        tk.Button(bar, text="Add folder...", command=self.add_folder).pack(side="left", padx=6)
        tk.Button(bar, text="Clear", command=self.clear).pack(side="right")
        tk.Button(bar, text="Remove selected", command=self.remove_selected).pack(side="right", padx=6)
        box = tk.Frame(top)
        box.pack(fill="x", pady=(8, 0))
        self.tree = ttk.Treeview(box, columns=("file", "size", "status"), show="headings", height=4, selectmode="browse")
        for col, text, w in (("file", "Picture", 260), ("size", "Size", 90), ("status", "Result", 260)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor="w", stretch=col != "size")
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="x", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_preview())
        self.tree.bind("<Delete>", lambda e: self.remove_selected())
        resizer.make_resizable(self.tree, key="imgbatch.list", min_size=(200, 60))

        # ---- crop
        crop = _card(body)
        self.crop_var = tk.BooleanVar(value=bool(get("crop")))
        tk.Checkbutton(crop, text="1. Crop to a ratio", variable=self.crop_var, command=self.options_changed,
                       font=("Segoe UI", 10, "bold")).pack(anchor="w")
        row = tk.Frame(crop)
        row.pack(fill="x", pady=(4, 0))
        tk.Label(row, text="Ratio").pack(side="left")
        names = [r[0] for r in ie.RATIOS]
        self.ratio_box = ttk.Combobox(row, state="readonly", width=8, values=names)
        self.ratio_box.set(get("ratio") if get("ratio") in names else "16:9")
        self.ratio_box.pack(side="left", padx=6)
        self.ratio_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        self.rw_var = tk.StringVar(value=str(get("ratio_w")))
        self.rh_var = tk.StringVar(value=str(get("ratio_h")))
        self.rw_entry = tk.Entry(row, textvariable=self.rw_var, width=5)
        self.rw_entry.pack(side="left")
        tk.Label(row, text=":").pack(side="left")
        self.rh_entry = tk.Entry(row, textvariable=self.rh_var, width=5)
        self.rh_entry.pack(side="left")
        tk.Label(row, text="   Keep the part at").pack(side="left")
        self.anchor_box = ttk.Combobox(row, state="readonly", width=9, values=[a[1] for a in ie.ANCHORS])
        self.anchor_box.set(dict(ie.ANCHORS).get(get("anchor"), "Centre"))
        self.anchor_box.pack(side="left", padx=6)
        self.anchor_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        for v in (self.rw_var, self.rh_var):
            v.trace_add("write", lambda *a: self.options_changed())

        # ---- resize
        rs = _card(body)
        self.resize_var = tk.BooleanVar(value=bool(get("resize")))
        tk.Checkbutton(rs, text="2. Resize", variable=self.resize_var, command=self.options_changed,
                       font=("Segoe UI", 10, "bold")).pack(anchor="w")
        row = tk.Frame(rs)
        row.pack(fill="x", pady=(4, 0))
        modes = [m[1] for m in ie.RESIZE_MODES]
        self.mode_box = ttk.Combobox(row, state="readonly", width=36, values=modes)
        self.mode_box.set(dict(ie.RESIZE_MODES).get(get("mode"), modes[1]))
        self.mode_box.pack(side="left")
        self.mode_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        self.percent_var = tk.StringVar(value=str(get("percent")))
        self.width_var = tk.StringVar(value=str(get("width")))
        self.height_var = tk.StringVar(value=str(get("height")))
        self.percent_entry = tk.Entry(row, textvariable=self.percent_var, width=6)
        self.percent_label = tk.Label(row, text="%")
        self.width_label = tk.Label(row, text="Width")
        self.width_entry = tk.Entry(row, textvariable=self.width_var, width=7)
        self.height_label = tk.Label(row, text="Height")
        self.height_entry = tk.Entry(row, textvariable=self.height_var, width=7)
        for w in (self.percent_entry, self.percent_label, self.width_label, self.width_entry, self.height_label, self.height_entry):
            w.pack(side="left", padx=(6, 0))
        for v in (self.percent_var, self.width_var, self.height_var):
            v.trace_add("write", lambda *a: self.options_changed())
        self.upscale_var = tk.BooleanVar(value=bool(get("upscale")))
        self.upscale_check = tk.Checkbutton(rs, text="Make small pictures bigger too", variable=self.upscale_var,
                                            command=self.options_changed)
        self.upscale_check.pack(anchor="w", pady=(4, 0))

        # ---- format and size
        fm = _card(body)
        tk.Label(fm, text="3. Format and file size", font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
        row = tk.Frame(fm)
        row.pack(fill="x", pady=(4, 0))
        fnames = [f[1] for f in ie.FORMATS]
        self.format_box = ttk.Combobox(row, state="readonly", width=28, values=fnames)
        self.format_box.set(dict(ie.FORMATS).get(get("format"), fnames[0]))
        self.format_box.pack(side="left")
        self.format_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        tk.Label(row, text="   Quality").pack(side="left")
        self.quality_var = tk.IntVar(value=int(get("quality")))
        self.quality_scale = tk.Scale(row, variable=self.quality_var, from_=10, to=100, orient="horizontal", length=140,
                                      showvalue=True, command=lambda v: self.options_changed())
        self.quality_scale.pack(side="left", padx=6)
        row2 = tk.Frame(fm)
        row2.pack(fill="x", pady=(2, 0))
        tk.Label(row2, text="Make each file at most (KB, 0 = off)").pack(side="left")
        self.target_var = tk.StringVar(value=str(int(get("target_kb")) if float(get("target_kb") or 0).is_integer() else get("target_kb")))
        self.target_entry = tk.Entry(row2, textvariable=self.target_var, width=8)
        self.target_entry.pack(side="left", padx=6)
        self.target_var.trace_add("write", lambda *a: self.options_changed())
        self.keep_var = tk.BooleanVar(value=bool(get("keep_info")))
        tk.Checkbutton(row2, text="Keep camera info and colours", variable=self.keep_var, command=self.options_changed).pack(side="left", padx=12)
        self.format_note = tk.Label(fm, text="", anchor="w", fg="#888888", justify="left", wraplength=640)
        self.format_note.pack(fill="x", pady=(4, 0))

        # ---- preview
        pv = _card(body, expand=True)
        self.canvas = core.PreviewCanvas(pv, height=PREVIEW_SIDE + 10, highlightthickness=0)
        self.canvas.pack(fill="x")
        self.preview_note = tk.Label(pv, text="Pick a picture in the list to see how it will come out.", anchor="w", fg="#888888")
        self.preview_note.pack(fill="x", pady=(4, 0))

        # ---- save
        out = tk.Frame(pv)
        out.pack(fill="x", pady=(8, 0))
        tk.Label(out, text="Save:").pack(side="left")
        self.where_var = tk.StringVar(value=cfg.get("where") if cfg.get("where") in ("suffix", "folder", "replace") else "suffix")
        self.suffix_var = tk.StringVar(value=str(cfg.get("suffix") or "_edit"))
        for value, text in (("suffix", "Next to it, name ends in"), ("folder", "Into this folder:"), ("replace", "Replace the original")):
            tk.Radiobutton(out, text=text, variable=self.where_var, value=value, command=self.options_changed).pack(side="left", padx=(8, 0))
            if value == "suffix":
                self.suffix_entry = tk.Entry(out, textvariable=self.suffix_var, width=8)
                self.suffix_entry.pack(side="left", padx=(4, 0))
        saved = cfg.get("out_dir")
        self.dest_var = tk.StringVar(value=saved if saved and Path(saved).exists() else str(Path.home() / "Pictures"))
        frow = tk.Frame(pv)
        frow.pack(fill="x", pady=(4, 0))
        self.dest_entry = tk.Entry(frow, textvariable=self.dest_var)
        self.dest_entry.pack(side="left", fill="x", expand=True)
        self.dest_btn = tk.Button(frow, text="Browse...", command=self.browse_dest)
        self.dest_btn.pack(side="left", padx=(6, 0))
        acts = tk.Frame(pv)
        acts.pack(fill="x", pady=(10, 0))
        self.go_btn = tk.Button(acts, text="Process all", width=14, font=("Segoe UI", 10, "bold"), command=self.start)
        self.go_btn.pack(side="left")
        self.cancel_btn = tk.Button(acts, text="Cancel", width=9, state="disabled", command=self.cancel_job)
        self.cancel_btn.pack(side="left", padx=6)
        tk.Button(acts, text="Open folder", command=self.open_dest).pack(side="right")
        self.progress = ttk.Progressbar(pv, maximum=100)
        self.progress.pack(fill="x", pady=(8, 0))
        self.status = tk.Label(pv, text="Ready.", anchor="w", fg="#888888")
        self.status.pack(fill="x", pady=(2, 0))
        self._ready = True
        self.options_changed(preview=False)
        self.start_polling()

    # ---------------------------------------------------------------- the options
    def ratio_name(self):
        return self.ratio_box.get()

    def anchor_key(self):
        text = self.anchor_box.get()
        return next((a[0] for a in ie.ANCHORS if a[1] == text), "center")

    def mode_key(self):
        text = self.mode_box.get()
        return next((m[0] for m in ie.RESIZE_MODES if m[1] == text), "fit")

    def format_key(self):
        text = self.format_box.get()
        return next((f[0] for f in ie.FORMATS if f[1] == text), "keep")

    def raw_options(self):
        return {"crop": self.crop_var.get(), "ratio": self.ratio_name(), "ratio_w": self.rw_var.get(), "ratio_h": self.rh_var.get(),
                "anchor": self.anchor_key(), "resize": self.resize_var.get(), "mode": self.mode_key(),
                "percent": self.percent_var.get(), "width": self.width_var.get(), "height": self.height_var.get(),
                "upscale": self.upscale_var.get(), "format": self.format_key(), "quality": self.quality_var.get(),
                "target_kb": self.target_var.get().strip() or 0, "keep_info": self.keep_var.get(),
                "where": self.where_var.get(), "suffix": self.suffix_var.get(),
                "out_dir": self.dest_var.get().strip() or None}

    def options(self):
        """The checked options, or raises ie.BatchError."""
        return ie.normalize(self.raw_options())

    def options_changed(self, preview=True):
        if not getattr(self, "_ready", False):
            return
        crop = bool(self.crop_var.get())
        custom = self.ratio_name() == "custom"
        self.ratio_box.config(state="readonly" if crop and not self.busy else "disabled")
        self.anchor_box.config(state="readonly" if crop and not self.busy else "disabled")
        for e in (self.rw_entry, self.rh_entry):
            e.config(state="normal" if crop and custom and not self.busy else "disabled")
        resize = bool(self.resize_var.get())
        mode = self.mode_key()
        self.mode_box.config(state="readonly" if resize and not self.busy else "disabled")
        vis = {"percent": mode == "percent", "width": mode in ("fit", "width", "fill"), "height": mode in ("fit", "height", "fill")}
        for widgets, shown in (((self.percent_entry, self.percent_label), vis["percent"]),
                               ((self.width_label, self.width_entry), vis["width"]),
                               ((self.height_label, self.height_entry), vis["height"])):
            for w in widgets:
                w.config(state="normal" if resize and shown and not self.busy else "disabled")
        self.upscale_check.config(state="normal" if resize and mode in ("fit", "width", "height") and not self.busy else "disabled")
        fmt = self.format_key()
        lossy = fmt in ("JPEG", "WEBP") or (fmt == "keep")
        self.quality_scale.config(state="normal" if lossy and not self.busy else "disabled")
        self.target_entry.config(state="normal" if lossy and not self.busy else "disabled")
        note = []
        if fmt == "keep":
            note.append("Quality and the size limit apply to JPEG and WebP pictures.")
        elif fmt in ("PNG", "BMP", "TIFF"):
            note.append(f"{fmt} has no quality setting, so the file size depends on the picture.")
        if fmt in ("JPEG", "BMP"):
            note.append("See-through parts become white.")
        self.format_note.config(text=" ".join(note))
        folder = self.where_var.get() == "folder" and not self.busy
        self.dest_entry.config(state="normal" if folder else "disabled")
        self.dest_btn.config(state="normal" if folder else "disabled")
        self.suffix_entry.config(state="normal" if self.where_var.get() == "suffix" and not self.busy else "disabled")
        self.update_state()
        self.save()
        if preview:
            self.schedule_preview()

    def update_state(self):
        self.go_btn.config(state="normal" if self.items and not self.busy else "disabled")
        self.cancel_btn.config(state="normal" if self.busy else "disabled")

    def save(self):
        try:
            data = self.raw_options()
            data["target_kb"] = self.target_var.get().strip() or "0"
            save_config({SETTINGS_KEY: data})
        except Exception:                                      # noqa: BLE001
            pass

    # ---------------------------------------------------------------- the list
    def add_paths(self, paths):
        have = {i["path"] for i in self.items}
        added = 0
        for p in paths:
            p = Path(p)
            if p in have or not p.is_file() or p.suffix.lower() not in ie.READ_EXTS:
                continue
            try:
                size = human(p.stat().st_size)
            except OSError:
                continue
            item = {"id": str(next(self._ids)), "path": p, "status": "Waiting", "result": None}
            self.items.append(item)
            self.tree.insert("", "end", iid=item["id"], values=(p.name, size, "Waiting"))
            have.add(p)
            added += 1
        if added and not self.tree.selection():
            self.tree.selection_set(self.items[0]["id"])
        self.update_state()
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
            self.items = [i for i in self.items if i["id"] != iid]
        self.show_preview()
        self.update_state()

    def clear(self):
        if self.busy:
            return
        self.items.clear()
        self.tree.delete(*self.tree.get_children())
        self.show_preview()
        self.update_state()

    def selected_item(self):
        sel = self.tree.selection()
        return next((i for i in self.items if sel and i["id"] == sel[0]), None)

    def set_row(self, iid, status):
        item = next((i for i in self.items if i["id"] == iid), None)
        if item is not None:
            item["status"] = status
        if self.tree.exists(iid):
            vals = list(self.tree.item(iid, "values"))
            vals[2] = status
            self.tree.item(iid, values=vals)

    def set_size(self, iid, text):
        if self.tree.exists(iid):
            vals = list(self.tree.item(iid, "values"))
            vals[1] = text
            self.tree.item(iid, values=vals)

    # ---------------------------------------------------------------- the preview
    def schedule_preview(self):
        if self._after is not None:
            try:
                self.after_cancel(self._after)
            except tk.TclError:
                pass
        try:
            self._after = self.after(250, self.show_preview)
        except tk.TclError:
            self._after = None

    def show_preview(self):
        self._after = None
        self._token += 1
        item = self.selected_item()
        self.canvas.delete("all")
        self._photo = None
        if item is None:
            self.preview_note.config(text="Pick a picture in the list to see how it will come out.")
            return
        try:
            o = self.options()
        except ie.BatchError as exc:
            self.preview_note.config(text=str(exc))
            return
        token = self._token
        path = item["path"]
        self.preview_note.config(text="Working...")

        def work():
            try:
                shown, size, px = ie.preview(path, o, PREVIEW_SIDE)
                self.q.put(("preview", token, shown, size, px, item["path"].stat().st_size))
            except ie.BatchError as exc:
                self.q.put(("preview_fail", token, str(exc)))
            except Exception:                                  # noqa: BLE001
                log_error()
                self.q.put(("preview_fail", token, "The preview couldn't be made."))

        import threading
        threading.Thread(target=work, daemon=True).start()

    def handle_message(self, msg):
        kind = msg[0]
        if kind == "preview":
            _k, token, shown, size, px, before = msg
            if token != self._token:
                return
            self._photo = ImageTk.PhotoImage(shown)
            self.canvas.delete("all")
            w = max(self.canvas.winfo_width(), 100)
            self.canvas.config(height=shown.height + 10)
            self.canvas.create_image(w // 2, 5, image=self._photo, anchor="n")
            after = f"about {human(size)}" if size else "?"
            self.preview_note.config(text=f"{px[0]} x {px[1]} pixels, {after} (now {human(before)}).")
        elif kind == "preview_fail":
            if msg[1] == self._token:
                self.preview_note.config(text=msg[2])
        elif kind == "row":
            self.set_row(msg[1], msg[2])
            if len(msg) > 3 and msg[3]:
                it = next((i for i in self.items if i["id"] == msg[1]), None)
                if it is not None:
                    it["result"] = msg[3]
        elif kind == "dir":
            self.last_dir = msg[1]
        elif kind == "progress":
            self.progress.config(value=msg[1])
        elif kind == "done":
            _k, ok, total, before, after = msg
            self.progress.config(value=100)
            if ok:
                text = f"Done: {ok} of {total} pictures."
                if before and after:
                    text += f" {human(before)} became {human(after)}."
                self.say(text)
            else:
                self.say("Nothing could be processed.", True)
            self.set_busy(False)
        elif kind == "cancelled":
            self.say("Cancelled.")
            self.progress.config(value=0)
            self.set_busy(False)
        elif kind == "failed":
            self.say("That didn't work: " + msg[1], True)
            self.progress.config(value=0)
            self.set_busy(False)

    # ---------------------------------------------------------------- running
    def say(self, text, problem=False):
        self.status.config(text=text, fg="#d9534f" if problem else "#888888")

    def browse_dest(self):
        folder = type(self).ask_folder(parent=self, initialdir=self.dest_var.get() or None, title="Save into")
        if folder:
            self.dest_var.set(folder)

    def open_dest(self):
        target = self.last_dir or (self.dest_var.get() if self.where_var.get() == "folder" else
                                   (str(self.items[0]["path"].parent) if self.items else ""))
        if target and Path(target).exists():
            open_folder(Path(target))
        else:
            messagebox.showinfo(self.TITLE, "Nothing to open yet.", parent=self)

    def set_busy(self, busy):
        self.busy = busy
        self.options_changed(preview=False)

    def start(self):
        if self.busy:
            return False
        if not self.items:
            self.say("Add some pictures first.", True)
            return False
        try:
            o = self.options()
        except ie.BatchError as exc:
            self.say(str(exc), True)
            return False
        if o["where"] == "folder":
            if not o["out_dir"]:
                self.say("Choose a folder to save into.", True)
                return False
            try:
                Path(o["out_dir"]).mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                self.say(f"I can't use that folder ({exc.strerror or exc}).", True)
                return False
        if o["where"] == "replace" and not type(self).confirm(
                "Replace the originals", f"{len(self.items)} original picture(s) are overwritten with the changed version. "
                "The originals can't be brought back. Continue?", self):
            return False
        self.save()
        jobs = [dict(i) for i in self.items]
        for it in jobs:
            self.set_row(it["id"], "Waiting")
        self.cancel.clear()
        self.progress.config(value=0)
        self.say("Working...")
        self.set_busy(True)
        self.start_job("Process %s" % (jobs[0]["path"].name if len(jobs) == 1 else "%d pictures" % len(jobs)),
                       self._work, jobs, o, result_path=str(o["out_dir"]) if o["where"] == "folder" else "")
        return True

    def cancel_job(self):
        self.cancel.set()
        self.say("Stopping...")

    def _work(self, jobs, o):
        done = ok = 0
        before = after = 0
        total = len(jobs)
        try:
            for it in jobs:
                if self.cancel.is_set():
                    raise Cancelled()
                self.post("row", it["id"], "Working...")
                try:
                    size_before = it["path"].stat().st_size
                    r = ie.process_file(it["path"], o, cancel=self.cancel)
                except ie.BatchError as exc:
                    self.post("row", it["id"], str(exc))
                except OSError as exc:
                    self.post("row", it["id"], f"Couldn't save ({exc.strerror or exc.__class__.__name__}).")
                else:
                    ok += 1
                    before += size_before
                    after += r["after"]
                    self.post("row", it["id"], f"Done: {r['dst'].name} ({r['size'][0]} x {r['size'][1]}, {human(r['after'])})",
                              str(r["dst"]))
                    self.post("dir", str(r["dst"].parent))
                done += 1
                self.post("progress", 100 * done / total)
            self.post("done", ok, total, before, after)
        except Cancelled:
            self.post("cancelled")
        except Exception as exc:                              # noqa: BLE001
            log_error()
            self.post("failed", f"{exc.__class__.__name__}: {exc}")

    def destroy(self):
        self.save()
        if self._after is not None:
            try:
                self.after_cancel(self._after)
            except tk.TclError:
                pass
        self.stop_work()
        super().destroy()
