"""The 'Lossless compress' tab of the AI Upscaler: smaller files, exactly the same picture / exactly the same data."""
import itertools
import queue
import shutil
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from toolbox_app import compress_engine as ce
from toolbox_app import sizetarget_engine as st
from toolbox_app import jobs_schedule
from toolbox_app.jobs import JobHost
from toolbox_app.core import Cancelled, load_config, log_error, open_folder, save_config

SETTINGS_KEY = "compress"
KINDS = [("pictures", "Pictures (PNG, JPEG, BMP, TIFF)  -  same pixels, smaller file"),
         ("media", "GIFs and MP4s  -  stays a GIF / MP4 (not zipped), same frames / same video"),
         ("archive", "Any files  -  pack into one ZIP / 7z / TAR / TAR.GZ / TAR.BZ2 / TAR.XZ"),
         ("target", "Fit under a size limit (Discord)  -  video, GIF or sound made to fit; this one is NOT lossless")]
WHERE = [("suffix", "Next to the original, ending in _min"),
         ("replace", "Replace the original (same format only)"),
         ("folder", "Into this folder:")]


PICKY = ("pictures", "media", "target")          # kinds that only take files of their own types (no plain folders)


def _label(options, key, default=0):
    for k, text in options:
        if k == key:
            return text
    return options[default][1]


def _key(options, text, default=0):
    for k, label in options:
        if label == text:
            return k
    return options[default][0]


class CompressTab(JobHost, tk.Frame):
    """Own frame with its own message queue so it can live inside another tool's notebook."""

    def __init__(self, parent):
        super().__init__(parent)
        self.items = []                          # {"id", "path", "size", "status"}
        self._ids = itertools.count(1)
        self.busy = False
        self.alive = True
        self.q = queue.Queue()
        self.cancel = threading.Event()
        self.JOB_TOOL = "Lossless compress"
        self._after_id = None
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        cfg = self.cfg
        b = self

        intro = tk.Label(b, anchor="w", justify="left", wraplength=640, fg="#444444",
                         text="Makes files smaller without losing anything. A picture comes out looking exactly the same "
                              "(every pixel is checked afterwards), a GIF keeps every frame, an MP4 keeps its exact "
                              "video and sound; if a file can't be made smaller, it is left alone.")
        intro.pack(fill="x", padx=10, pady=(10, 0))
        row = tk.Frame(b)
        row.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(row, text="What to compress:").pack(side="left")
        self.kind_var = tk.StringVar(value=_label(KINDS, cfg.get("kind", "pictures")))
        self.kind_box = ttk.Combobox(row, textvariable=self.kind_var, state="readonly", width=58,
                                     values=[t for _, t in KINDS])
        self.kind_box.pack(side="left", padx=6)
        self.kind_box.bind("<<ComboboxSelected>>", lambda e: self.update_state())

        top = tk.Frame(b)
        top.pack(fill="x", padx=10, pady=(10, 2))
        tk.Label(top, text="Files:").pack(side="left")
        tk.Button(top, text="Clear", command=self.clear_files).pack(side="right")
        tk.Button(top, text="Remove selected", command=self.remove_selected).pack(side="right", padx=6)
        tk.Button(top, text="Add folder...", command=self.add_folder).pack(side="right")
        tk.Button(top, text="Add files...", command=self.add_files).pack(side="right", padx=6)
        box = tk.Frame(b)
        box.pack(fill="both", expand=True, padx=10)
        cols = ("file", "size", "result", "status")
        self.tree = ttk.Treeview(box, columns=cols, show="headings", height=7, selectmode="extended")
        for col, text, width in (("file", "File", 260), ("size", "Size", 90), ("result", "Now", 90),
                                 ("status", "Result", 220)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="w", stretch=col in ("file", "status"))
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Delete>", lambda e: self.remove_selected())

        # --- picture options
        self.pic_row = tk.Frame(b)
        self.pic_row.pack(fill="x", padx=10, pady=(10, 0))
        tk.Label(self.pic_row, text="Effort:").pack(side="left")
        self.effort_var = tk.StringVar(value=_label(ce.EFFORTS, cfg.get("effort", "balanced"), 1))
        self.effort_box = ttk.Combobox(self.pic_row, textvariable=self.effort_var, state="readonly", width=27,
                                       values=[t for _, t in ce.EFFORTS])
        self.effort_box.pack(side="left", padx=(6, 8))
        self.meta_var = tk.BooleanVar(value=bool(cfg.get("keep_meta", True)))
        self.meta_chk = tk.Checkbutton(self.pic_row, text="Keep photo info + colours", variable=self.meta_var)
        self.meta_chk.pack(side="left")
        self.webp_var = tk.BooleanVar(value=bool(cfg.get("webp", False)))
        self.webp_chk = tk.Checkbutton(self.pic_row, text="Try lossless WebP", variable=self.webp_var)
        self.webp_chk.pack(side="left", padx=(6, 0))
        self.reenc_var = tk.BooleanVar(value=bool(cfg.get("reencode", False)))
        self.reenc_chk = tk.Checkbutton(self.pic_row, text="Re-encode MP4s (much smaller, looks the same, not bit-exact)",
                                        variable=self.reenc_var)
        # --- archive options
        self.arc_row = tk.Frame(b)
        tk.Label(self.arc_row, text="Archive type:").pack(side="left")
        self.arc_var = tk.StringVar(value=_label(ce.ARCHIVES, cfg.get("archive", "zip")))
        self.arc_box = ttk.Combobox(self.arc_row, textvariable=self.arc_var, state="readonly", width=30,
                                    values=[t for _, t in ce.ARCHIVES])
        self.arc_box.pack(side="left", padx=6)
        tk.Label(self.arc_row, text="(checked against your files afterwards)", fg="#444444").pack(
            side="left", padx=8)

        # --- fit-under-a-size options (Discord)
        self.tgt_row = tk.Frame(b)
        tk.Label(self.tgt_row, text="Make it fit under").pack(side="left")
        saved_mb = cfg.get("target_mb", 10)
        self.mb_var = tk.StringVar(value=f"{saved_mb:g}" if isinstance(saved_mb, (int, float)) and saved_mb > 0 else "10")
        self.mb_box = ttk.Combobox(self.tgt_row, textvariable=self.mb_var, width=6, values=[str(m) for m, _t in st.TARGETS])
        self.mb_box.pack(side="left", padx=(6, 2))
        self.mb_box.bind("<<ComboboxSelected>>", lambda e: self.plan_selected())
        self.mb_box.bind("<KeyRelease>", lambda e: self.plan_selected())
        tk.Label(self.tgt_row, text="MB   (10 / 25 / 50, or type your own)").pack(side="left")
        self.mode_var = tk.StringVar(value=_label(st.MODES, cfg.get("mode", "length")))
        self.mode_box = ttk.Combobox(self.tgt_row, textvariable=self.mode_var, state="readonly", width=44,
                                     values=[t for _, t in st.MODES])
        self.mode_box.pack(side="left", padx=(12, 6))
        self.mode_box.bind("<<ComboboxSelected>>", lambda e: self.plan_selected())
        self.audio_var = tk.BooleanVar(value=bool(cfg.get("audio_only", False)))
        self.audio_chk = tk.Checkbutton(self.tgt_row, text="Sound only (M4A)", variable=self.audio_var, command=self.plan_selected)
        self.audio_chk.pack(side="left")
        self.tgt_info = tk.Frame(b)
        self.plan_label = tk.Label(self.tgt_info, anchor="w", justify="left", wraplength=640, fg="#444444",
                                   text="Pick a file in the list to see what it will become.")
        self.plan_label.pack(fill="x")
        prow = tk.Frame(self.tgt_info)
        prow.pack(fill="x", pady=(4, 0))
        self.preview_btn = tk.Button(prow, text="Preview before / after", command=self.start_preview)
        self.preview_btn.pack(side="left")
        self.before_img = tk.Label(prow, text="")
        self.before_img.pack(side="left", padx=(10, 4))
        self.after_img = tk.Label(prow, text="")
        self.after_img.pack(side="left", padx=4)
        self._preview_dir = None
        self._photos = []
        self._plan_token = 0
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.plan_selected(), add="+")

        self.where_row = tk.Frame(b)
        self.where_row.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(self.where_row, text="Save:").pack(side="left")
        self.where_var = tk.StringVar(value=cfg.get("where") if cfg.get("where") in ("suffix", "replace", "folder")
                                      else "suffix")
        self.where_radios = []
        for key, text in WHERE:
            r = tk.Radiobutton(self.where_row, text=text, variable=self.where_var, value=key, command=self.update_state)
            r.pack(side="left", padx=(8, 0))
            self.where_radios.append((key, r))
        self.dest_row = tk.Frame(b)
        self.dest_row.pack(fill="x", padx=10, pady=(4, 0))
        saved = cfg.get("folder")
        self.dest_var = tk.StringVar(value=saved if saved and Path(saved).exists() else str(Path.home() / "Pictures"))
        tk.Label(self.dest_row, text="Folder:").pack(side="left")
        self.dest_entry = tk.Entry(self.dest_row, textvariable=self.dest_var)
        self.dest_entry.pack(side="left", fill="x", expand=True, padx=6)
        self.dest_btn = tk.Button(self.dest_row, text="Browse...", command=self.browse_dest)
        self.dest_btn.pack(side="left")

        btns = tk.Frame(b)
        btns.pack(fill="x", padx=10, pady=10)
        self.go_btn = tk.Button(btns, text="Compress", width=14, font=("Segoe UI", 10, "bold"), command=self.start)
        self.go_btn.pack(side="left")
        self.cancel_btn = tk.Button(btns, text="Cancel", width=10, state="disabled", command=self.cancel_job)
        self.cancel_btn.pack(side="left", padx=6)
        self.sched = jobs_schedule.ScheduleBox(btns)
        self.sched.pack(side="left", padx=(12, 0))
        tk.Button(btns, text="Open folder", command=self.open_dest).pack(side="right")
        self.progress = ttk.Progressbar(b, maximum=100)
        self.progress.pack(fill="x", padx=10)
        self.status = tk.Label(b, text="Ready.", anchor="w", fg="#444444")
        self.status.pack(fill="x", padx=10, pady=(2, 4))
        self.log = scrolledtext.ScrolledText(b, height=5, wrap="word", state="disabled", font=("Segoe UI", 9))
        self.log.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self._last_dir = None
        self.update_state()
        self._after_id = self.after(100, self._poll)

    # ---------- helpers ----------
    def kind(self):
        return _key(KINDS, self.kind_var.get())

    def write(self, text):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n")
        self.log.config(state="disabled")
        self.log.see("end")

    def save_settings(self):
        save_config({SETTINGS_KEY: {
            "kind": self.kind(), "effort": _key(ce.EFFORTS, self.effort_var.get(), 1), "keep_meta": bool(self.meta_var.get()),
            "webp": bool(self.webp_var.get()), "archive": _key(ce.ARCHIVES, self.arc_var.get()),
            "reencode": bool(self.reenc_var.get()), "where": self.where_var.get(), "folder": self.dest_var.get(),
            "target_mb": self.target_mb() or 10, "mode": _key(st.MODES, self.mode_var.get()),
            "audio_only": bool(self.audio_var.get())}})

    def update_state(self):
        kind = self.kind()
        pics = kind in ("pictures", "media")                 # these keep the file's own format (so "replace" works)
        idle = "disabled" if self.busy else "normal"
        ro = "disabled" if self.busy else "readonly"
        rows = {"pictures": self.pic_row, "media": self.pic_row, "archive": self.arc_row, "target": self.tgt_row}
        for row in {self.pic_row, self.arc_row, self.tgt_row}:
            if row is not rows[kind]:
                row.pack_forget()
        if not rows[kind].winfo_ismapped():
            rows[kind].pack(fill="x", padx=10, pady=(10, 0), before=self.where_row)
        if kind == "target":
            if not self.tgt_info.winfo_ismapped():
                self.tgt_info.pack(fill="x", padx=10, pady=(6, 0), before=self.where_row)
        else:
            self.tgt_info.pack_forget()
        if not pics and self.where_var.get() == "replace":      # nothing to replace when packing files / fitting a size
            self.where_var.set("suffix")
        for key, radio in self.where_radios:
            text = {"suffix": "Next to the originals" if not pics else WHERE[0][1],
                    "replace": WHERE[1][1], "folder": WHERE[2][1]}[key]
            if kind == "target" and key == "suffix":
                text = "Next to the original, ending in the size (like _10MB)"
            radio.config(text=text, state="disabled" if self.busy or (key == "replace" and not pics) else "normal")
        self.effort_box.config(state=ro)
        self.arc_box.config(state=ro)
        self.kind_box.config(state=ro)
        self.mode_box.config(state=ro)
        self.mb_box.config(state="disabled" if self.busy else "normal")
        self.audio_chk.config(state=idle)
        self.preview_btn.config(state=idle)
        self.meta_chk.config(state=idle)
        self.webp_chk.config(state=idle)
        self.reenc_chk.config(state=idle)
        if kind == "media":                                  # WebP is for pictures, re-encoding for videos
            self.webp_chk.pack_forget()
            if not self.reenc_chk.winfo_ismapped():
                self.reenc_chk.pack(side="left", padx=(6, 0))
            self.meta_chk.config(text="Keep metadata")
        else:
            self.reenc_chk.pack_forget()
            if not self.webp_chk.winfo_ismapped():
                self.webp_chk.pack(side="left", padx=(6, 0))
            self.meta_chk.config(text="Keep photo info + colours")
        folder = "normal" if self.where_var.get() == "folder" and not self.busy else "disabled"
        self.dest_entry.config(state=folder)
        self.dest_btn.config(state=folder)
        if kind == "target":
            self.plan_selected()

    def set_busy(self, busy):
        self.busy = busy
        self.go_btn.config(state="disabled" if busy else "normal")
        self.cancel_btn.config(state="normal" if busy else "disabled")
        self.update_state()

    # ---------- file list ----------
    def add_paths(self, paths):
        have = {i["path"] for i in self.items}
        kind = self.kind()
        pics = kind in PICKY
        exts = ce.MEDIA_EXTS if kind == "media" else st.ALL_EXTS if kind == "target" else ce.PIC_EXTS
        for p in paths:
            p = Path(p)
            if p in have or not (p.is_file() or (p.is_dir() and not pics)):
                continue
            if pics and p.suffix.lower() not in exts:
                continue
            try:
                size = ce.human(p.stat().st_size) if p.is_file() else "folder"
            except OSError:
                size = "?"
            item = {"id": str(next(self._ids)), "path": p, "size": size, "status": "Waiting"}
            self.items.append(item)
            self.tree.insert("", "end", iid=item["id"], values=(p.name, size, "", "Waiting"))

    def open_files(self, paths):
        """Many files from the right-click menu (the mode follows the first one; the rest of the same kind are added)."""
        if self.busy or not paths:
            return False
        before = len(self.items)
        self.open_file(paths[0])
        kind = self.kind()
        exts = ce.MEDIA_EXTS if kind == "media" else ce.PIC_EXTS if kind == "pictures" else st.ALL_EXTS if kind == "target" else None
        rest = [p for p in paths[1:] if exts is None or Path(str(p)).suffix.lower() in exts]
        self.add_paths(rest)
        return len(self.items) > before

    def open_file(self, path):
        """From Explorer's right-click Toolbox menu: compress this file (the mode follows the kind of file)."""
        suffix = Path(str(path)).suffix.lower()
        kind = "media" if suffix in ce.MEDIA_EXTS else "pictures" if suffix in ce.PIC_EXTS else "archive"
        if self.busy:
            return False
        self.kind_var.set(_label(KINDS, kind))
        self.update_state()
        before = len(self.items)
        self.add_paths([path])
        return len(self.items) > before

    def add_files(self):
        if self.kind() == "target":
            exts = " ".join(f"*{e}" for e in st.ALL_EXTS)
            paths = filedialog.askopenfilenames(parent=self, title="Choose videos, GIFs or sounds",
                                                filetypes=[("Videos, GIFs and sounds", exts), ("All files", "*.*")])
        elif self.kind() == "media":
            exts = " ".join(f"*{e}" for e in ce.MEDIA_EXTS)
            paths = filedialog.askopenfilenames(parent=self, title="Choose GIFs or MP4s",
                                                filetypes=[("GIFs and MP4s", exts), ("All files", "*.*")])
        elif self.kind() == "pictures":
            exts = " ".join(f"*{e}" for e in ce.PIC_EXTS)
            paths = filedialog.askopenfilenames(parent=self, title="Choose pictures",
                                                filetypes=[("Pictures", exts), ("All files", "*.*")])
        else:
            paths = filedialog.askopenfilenames(parent=self, title="Choose files to pack")
        self.add_paths(paths)

    def add_folder(self):
        folder = filedialog.askdirectory(parent=self, title="Choose a folder")
        if not folder:
            return
        if self.kind() == "target":
            self.add_paths(sorted(p for p in Path(folder).rglob("*") if p.is_file() and p.suffix.lower() in st.ALL_EXTS))
        elif self.kind() == "media":
            self.add_paths(ce.list_media(folder))
        elif self.kind() == "pictures":
            self.add_paths(ce.list_pictures(folder))
        else:
            self.add_paths([folder])

    def remove_selected(self):
        if self.busy:
            return
        for iid in self.tree.selection():
            self.tree.delete(iid)
            self.items = [i for i in self.items if i["id"] != iid]

    def clear_files(self):
        if self.busy:
            return
        self.items.clear()
        for iid in self.tree.get_children():
            self.tree.delete(iid)

    def set_row(self, iid, now=None, status=None):
        if not self.tree.exists(iid):
            return
        vals = list(self.tree.item(iid, "values"))
        if now is not None:
            vals[2] = now
        if status is not None:
            vals[3] = status
        self.tree.item(iid, values=vals)

    def browse_dest(self):
        folder = filedialog.askdirectory(parent=self, initialdir=self.dest_var.get() or None, title="Save into")
        if folder:
            self.dest_var.set(folder)

    def open_dest(self):
        target = self._last_dir
        if not target and self.where_var.get() == "folder":
            target = Path(self.dest_var.get())
        elif not target and self.items:
            target = self.items[0]["path"].parent
        if target and Path(target).exists():
            open_folder(Path(target))
        else:
            messagebox.showinfo("Lossless compress", "Nothing to open yet.", parent=self)

    # ---------- running ----------
    def start(self):
        if self.busy:
            return
        if not self.items:
            messagebox.showinfo("Lossless compress", "Add some files first.", parent=self)
            return
        ok, when = self.sched.read(self.status)
        if not ok:
            return
        where = self.where_var.get()
        out_dir = None
        if where == "folder":
            out_dir = Path(self.dest_var.get().strip() or ".")
            try:
                out_dir.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                messagebox.showinfo("Lossless compress", f"I can't use that folder ({exc.strerror or exc}).", parent=self)
                return
        kind = self.kind()
        pics = kind in ("pictures", "media")
        if pics and where == "replace" and not messagebox.askyesno(
                "Replace originals?", "The original files will be overwritten with the smaller versions. " +
                ("A re-encoded video is not identical to the original. " if kind == "media" and self.reenc_var.get() else
                 "The picture stays identical, but ") + "the old files are gone. Continue?", parent=self):
            return
        mb = self.target_mb() if kind == "target" else None
        if kind == "target" and mb is None:
            messagebox.showinfo("Lossless compress", "Type a size between 0.1 and 5000 MB.", parent=self)
            return
        self.save_settings()
        opts = {"where": where, "out_dir": out_dir, "effort": _key(ce.EFFORTS, self.effort_var.get(), 1),
                "keep_meta": bool(self.meta_var.get()), "webp": bool(self.webp_var.get()),
                "reencode": bool(self.reenc_var.get()), "archive": _key(ce.ARCHIVES, self.arc_var.get()),
                "target_mb": mb, "mode": _key(st.MODES, self.mode_var.get()), "audio_only": bool(self.audio_var.get())}
        jobs = list(self.items)
        for it in jobs:
            self.set_row(it["id"], now="", status="Waiting")
        self.cancel.clear()
        if when is None:
            self.set_busy(True)
            self.progress.config(value=0)
            self.status.config(text="Working...")
        target = (self._work_target if kind == "target" else self._work_media if kind == "media"
                  else self._work_pictures if pics else self._work_archive)
        self.start_job("Compress %s" % (jobs[0]["path"].name if len(jobs) == 1 else "%d files" % len(jobs)), target, jobs, opts,
                       result_path=str(out_dir) if out_dir else "", start_at=when)
        if when is not None:
            self.status.config(text=jobs_schedule.describe(when))

    def cancel_job(self):
        self.cancel.set()
        self.status.config(text="Stopping...")

    def _work_pictures(self, jobs, o):
        before = after = done = 0
        total = len(jobs)
        try:
            for it in jobs:
                if self.cancel.is_set():
                    raise Cancelled()
                self.post("row", it["id"], None, "Working...")
                try:
                    r = ce.compress_picture(it["path"], where=o["where"], out_dir=o["out_dir"], effort=o["effort"],
                                            keep_meta=o["keep_meta"], webp=o["webp"])
                except ce.CompressError as exc:
                    self.post("row", it["id"], "", str(exc))
                    self.post("log", f"{it['path'].name}: {exc}")
                else:
                    before += r["before"]
                    after += r["after"]
                    if r["status"] == "ok":
                        cut = int(100 * (1 - r["after"] / max(1, r["before"])))
                        self.post("row", it["id"], ce.human(r["after"]), f"{cut}% smaller" + (f" ({r['note']})" if r["note"] else ""))
                        self.post("log", f"{it['path'].name}: {ce.human(r['before'])} -> {ce.human(r['after'])}  ->  {r['dst'].name}")
                        self.post("dir", str(r["dst"].parent))
                    else:
                        word = "Skipped" if r["status"] == "skipped" else "Already as small as it gets"
                        self.post("row", it["id"], ce.human(r["before"]), f"{word}: {r['note']}" if r["note"] else word)
                done += 1
                self.post("progress", 100 * done / total)
            self.post("done_pics", total, before, after)
        except Cancelled:
            self.post("cancelled")
        except Exception as exc:          # noqa: BLE001
            log_error()
            self.post("failed", f"{exc.__class__.__name__}: {exc}")

    def _work_media(self, jobs, o):
        """GIFs and MP4s: each stays its own kind of file (never put into a ZIP)."""
        before = after = done = 0
        total = len(jobs)
        try:
            for it in jobs:
                if self.cancel.is_set():
                    raise Cancelled()
                self.post("row", it["id"], None, "Working...")
                try:
                    r = ce.compress_media(it["path"], where=o["where"], out_dir=o["out_dir"], effort=o["effort"],
                                          keep_meta=o["keep_meta"], reencode=o["reencode"], cancel=self.cancel,
                                          progress=lambda f, n=done: self.post("progress", 100 * (n + f) / total))
                except ce.CompressError as exc:
                    self.post("row", it["id"], "", str(exc))
                    self.post("log", f"{it['path'].name}: {exc}")
                else:
                    before += r["before"]
                    after += r["after"]
                    if r["status"] == "ok":
                        cut = int(100 * (1 - r["after"] / max(1, r["before"])))
                        how = "same video, bit for bit" if it["path"].suffix.lower() in ce.VIDEO_EXTS and r.get("lossless", True) else ""
                        note = r["note"] or how
                        self.post("row", it["id"], ce.human(r["after"]), f"{cut}% smaller" + (f" ({note})" if note else ""))
                        self.post("log", f"{it['path'].name}: {ce.human(r['before'])} -> {ce.human(r['after'])}  ->  {r['dst'].name}")
                        self.post("dir", str(r["dst"].parent))
                    else:
                        word = "Skipped" if r["status"] == "skipped" else "Already as small as it gets"
                        self.post("row", it["id"], ce.human(r["before"]), f"{word}: {r['note']}" if r["note"] else word)
                done += 1
                self.post("progress", 100 * done / total)
            self.post("done_pics", total, before, after)
        except Cancelled:
            self.post("cancelled")
        except Exception as exc:          # noqa: BLE001
            log_error()
            self.post("failed", f"{exc.__class__.__name__}: {exc}")

    def _work_target(self, jobs, o):
        """Videos, GIFs and sounds made to fit under a size: each one on its own, a failure doesn't stop the rest."""
        before = after = done = 0
        total = len(jobs)
        try:
            for it in jobs:
                if self.cancel.is_set():
                    raise Cancelled()
                self.post("row", it["id"], None, "Working...")
                try:
                    r = st.fit(it["path"], o["target_mb"], mode=o["mode"], audio_only=o["audio_only"], where=o["where"],
                               out_dir=o["out_dir"], cancel=self.cancel,
                               progress=lambda f, n=done: self.post("progress", 100 * (n + f) / total))
                except ce.CompressError as exc:
                    self.post("row", it["id"], "", str(exc))
                    self.post("log", f"{it['path'].name}: {exc}")
                else:
                    before += r["before"]
                    if r["status"] == "ok":
                        after += r["after"]
                        self.post("row", it["id"], ce.human(r["after"]), "Fits" + (f" ({r['note']})" if r["note"] else ""))
                        self.post("log", f"{it['path'].name}: {ce.human(r['before'])} -> {ce.human(r['after'])}  ->  {r['dst'].name}")
                        self.post("dir", str(r["dst"].parent))
                    elif r["status"] == "failed":
                        after += r["before"]
                        self.post("row", it["id"], ce.human(r["before"]), f"Didn't fit: {r['note']}")
                        self.post("log", f"{it['path'].name}: {r['note']}")
                    else:
                        after += r["before"]
                        self.post("row", it["id"], ce.human(r["before"]), f"Left alone: {r['note']}")
                done += 1
                self.post("progress", 100 * done / total)
            self.post("done_pics", total, before, after)
        except Cancelled:
            self.post("cancelled")
        except Exception as exc:          # noqa: BLE001
            log_error()
            self.post("failed", f"{exc.__class__.__name__}: {exc}")

    # ---------- the size limit: plan and preview ----------
    def target_mb(self):
        try:
            v = float(self.mb_var.get().replace(",", ".").strip())
        except ValueError:
            return None
        return v if 0.1 <= v <= 5000 else None

    def selected_item(self):
        sel = self.tree.selection()
        return next((i for i in self.items if sel and i["id"] == sel[0]), None) or (self.items[0] if len(self.items) == 1 else None)

    def plan_selected(self):
        """Show what the picked file becomes at the chosen size (the maths only: nothing is encoded)."""
        if self.kind() != "target":
            return
        self._plan_token += 1
        token = self._plan_token
        it, mb = self.selected_item(), self.target_mb()
        if mb is None:
            self.plan_label.config(text="Type a size between 0.1 and 5000 MB.")
            return
        if it is None:
            self.plan_label.config(text="Pick a file in the list to see what it will become.")
            return
        mode, audio = _key(st.MODES, self.mode_var.get()), bool(self.audio_var.get())
        path = it["path"]

        def work():
            try:
                info = st.probe(path)
                text = st.describe(info, st.plan(info, mb, mode, audio_only=audio or info["kind"] == "audio"))
                if info["size"] <= st.budget_bytes(mb):
                    text = f"Already under {mb:g} MB ({ce.human(info['size'])}): it is left as it is."
            except ce.CompressError as exc:
                text = str(exc)
            except Exception:                                      # noqa: BLE001
                log_error()
                text = "I couldn't read that file."
            self.q.put(("plan", token, text))

        self.plan_label.config(text="Looking...")
        threading.Thread(target=work, daemon=True).start()

    def start_preview(self):
        it, mb = self.selected_item(), self.target_mb()
        if it is None or mb is None:
            messagebox.showinfo("Lossless compress", "Pick a file in the list and a size first.", parent=self)
            return False
        self._clear_preview()
        self.before_img.config(image="", text="Making the preview...")
        mode, path = _key(st.MODES, self.mode_var.get()), it["path"]
        workdir = Path(tempfile.mkdtemp(prefix="tbprev_"))
        self._preview_dir = workdir

        def work():
            try:
                b, a, p = st.preview(path, mb, mode=mode, workdir=workdir, width=300)
                self.q.put(("preview", str(b), str(a), f"{p['width']}x{p['height']}, {p['video_kbps']} kbps"))
            except ce.CompressError as exc:
                self.q.put(("preview_fail", str(exc)))
            except Exception:                                      # noqa: BLE001
                log_error()
                self.q.put(("preview_fail", "The preview couldn't be made."))

        threading.Thread(target=work, daemon=True).start()
        return True

    def _clear_preview(self):
        self._photos = []
        for lab in (self.before_img, self.after_img):
            lab.config(image="", text="")
        if self._preview_dir is not None:
            shutil.rmtree(self._preview_dir, ignore_errors=True)
            self._preview_dir = None

    def _work_archive(self, jobs, o):
        entries = [it["path"] for it in jobs]
        kind = o["archive"]
        base = Path(o["out_dir"]) if o["where"] == "folder" and o["out_dir"] else entries[0].parent
        from toolbox_app.core import unique_path
        name = ce.archive_name(entries, kind)
        ext = ce.ARCHIVE_EXT.get(kind, ".zip")
        dest = unique_path(base, name[:-len(ext)], ext)
        try:
            for it in jobs:
                self.post("row", it["id"], None, "Packing...")
            n, orig, packed = ce.pack_archive(entries, dest, kind, lambda a, b: self.post("progress", 100 * a / max(1, b)),
                                              self.cancel)
            for it in jobs:
                self.post("row", it["id"], None, f"In {dest.name}")
            self.post("dir", str(dest.parent))
            self.post("done_archive", dest, n, orig, packed)
        except Cancelled:
            self.post("cancelled")
        except ce.CompressError as exc:
            self.post("failed", str(exc))
        except Exception as exc:          # noqa: BLE001
            log_error()
            self.post("failed", f"{exc.__class__.__name__}: {exc}")

    # ---------- messages from the worker ----------
    def post(self, *msg):
        from toolbox_app import jobs as job_queue
        job_queue.observe(msg)
        self.q.put(msg)

    def _poll(self):
        if not self.alive:
            return
        while True:
            try:
                msg = self.q.get_nowait()
            except queue.Empty:
                break
            try:
                self.handle_message(msg)
            except Exception:              # noqa: BLE001
                log_error()
        self._after_id = self.after(100, self._poll)

    def handle_message(self, msg):
        kind = msg[0]
        if kind == "plan":
            if msg[1] == self._plan_token and self.kind() == "target":
                self.plan_label.config(text=msg[2])
        elif kind == "preview":
            try:
                a, b = tk.PhotoImage(file=msg[1]), tk.PhotoImage(file=msg[2])
            except tk.TclError:
                self.before_img.config(text="The preview couldn't be shown.")
                return
            self._photos = [a, b]
            self.before_img.config(image=a, text="")
            self.after_img.config(image=b, text="")
            self.plan_label.config(text=self.plan_label.cget("text") + f"\nLeft: the original. Right: at {msg[3]}.")
            if self._preview_dir is not None:
                shutil.rmtree(self._preview_dir, ignore_errors=True)
                self._preview_dir = None
        elif kind == "preview_fail":
            self.before_img.config(image="", text=msg[1])
        elif kind == "row":
            self.set_row(msg[1], now=msg[2], status=msg[3])
        elif kind == "log":
            self.write(msg[1])
        elif kind == "dir":
            self._last_dir = msg[1]
        elif kind == "progress":
            self.progress.config(value=msg[1])
        elif kind == "done_pics":
            _, total, before, after = msg
            self.progress.config(value=100)
            if before > after:
                self.status.config(text=f"Done: {ce.human(before)} -> {ce.human(after)}  "
                                        f"(saved {ce.human(before - after)}, {100 - round(100 * after / before)}%)")
            else:
                self.status.config(text="Done: nothing could be made smaller without changing it.")
            self.set_busy(False)
        elif kind == "done_archive":
            _, dest, n, orig, packed = msg
            self.progress.config(value=100)
            self.write(f"{dest.name}: {n} file(s), {ce.human(orig)} -> {ce.human(packed)}")
            self.status.config(text=f"Done: {dest.name} ({ce.human(orig)} -> {ce.human(packed)}), checked against the originals.")
            self.set_busy(False)
        elif kind == "cancelled":
            self.status.config(text="Cancelled.")
            self.progress.config(value=0)
            self.set_busy(False)
        elif kind == "failed":
            self.status.config(text="That didn't work.")
            self.write(msg[1])
            self.progress.config(value=0)
            self.set_busy(False)

    def destroy(self):
        if self._preview_dir is not None:
            shutil.rmtree(self._preview_dir, ignore_errors=True)
        self.stop_work()
        self.alive = False
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
        super().destroy()
