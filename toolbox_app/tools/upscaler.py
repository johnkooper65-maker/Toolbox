"""AI Upscaler: make pictures bigger and sharper with Real-ESRGAN (or a plain 'Classic' resize)."""
import itertools
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from PIL import Image, ImageTk

import time

from toolbox_app import jobs_schedule
from toolbox_app import upscale_engine as ue
from toolbox_app.tools.compress_tab import CompressTab
from toolbox_app.core import BaseTool, Cancelled, load_config, log_error, open_folder, save_config, unique_path

SETTINGS_KEY = "upscaler"
MODES = [("ai", "AI upscale  (best quality, uses your graphics card)"),
         ("classic", "Classic resize  (instant, no AI, works anywhere)")]
GPUS = [("auto", "Automatic"), ("0", "Graphics card 1"), ("1", "Graphics card 2"), ("-1", "Processor only (very slow)")]
TILES = [(0, "Automatic (fastest, can freeze the screen)"), (400, "Large (400)"),
         (200, "Balanced (200) - recommended"), (100, "Small (100) - smoothest")]
DEFAULT_TILE = 200
PREVIEW = (300, 210)


def _label_for(options, value, default=0):
    for key, text in options:
        if key == value:
            return text
    return options[default][1]


def _key_for(options, text, default=0):
    for key, label in options:
        if label == text:
            return key
    return options[default][0]


class UpscalerTool(BaseTool):
    TITLE = "AI Upscaler"
    TABS = [("upscale", "AI upscale"), ("compress", "Lossless compress")]

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.items = []                  # {"id", "path", "size", "out", "status"}
        self._ids = itertools.count(1)
        self.busy = False
        self.exe = None
        self._photos = {}
        self._preview_gen = 0
        cfg = load_config().get(SETTINGS_KEY, {})
        if not isinstance(cfg, dict):
            cfg = {}
        self.cfg = cfg
        self._cur = None                 # the picture being upscaled right now (for the live status line)
        self._done_secs = []             # how long finished pictures took (for the time left)
        self._tick_id = None
        self.nb = ttk.Notebook(self.body)
        self.nb.pack(fill="both", expand=True, padx=4, pady=(4, 0))
        b = self.up_tab = tk.Frame(self.nb)
        self.nb.add(b, text="  AI upscale  ")
        self.compress_tab = CompressTab(self.nb)
        self.nb.add(self.compress_tab, text="  Lossless compress  ")
        self.register_tabs(self.nb, [("upscale", self.up_tab), ("compress", self.compress_tab)])

        # --- engine
        eng = tk.Frame(b)
        eng.pack(fill="x", padx=10, pady=(10, 0))
        tk.Label(eng, text="AI engine:", font=("Segoe UI", 10, "bold")).pack(side="left")
        self.engine_label = tk.Label(eng, text="", anchor="w", fg="#444444")
        self.engine_label.pack(side="left", padx=8)
        self.own_btn = tk.Button(eng, text="Use a folder I already have...", command=self.pick_engine_folder)
        self.own_btn.pack(side="right")
        self.dl_btn = tk.Button(eng, text="Download AI engine", command=self.download_engine)
        self.dl_btn.pack(side="right", padx=6)

        # --- files
        top = tk.Frame(b)
        top.pack(fill="x", padx=10, pady=(12, 2))
        tk.Label(top, text="Pictures to upscale:").pack(side="left")
        tk.Button(top, text="Clear", command=self.clear_files).pack(side="right")
        tk.Button(top, text="Remove selected", command=self.remove_selected).pack(side="right", padx=6)
        tk.Button(top, text="Add folder...", command=self.add_folder).pack(side="right")
        tk.Button(top, text="Add pictures...", command=self.add_files).pack(side="right", padx=6)
        box = tk.Frame(b)
        box.pack(fill="both", expand=True, padx=10)
        cols = ("file", "size", "result", "status")
        self.tree = ttk.Treeview(box, columns=cols, show="headings", height=6, selectmode="extended")
        for col, text, width in (("file", "Picture", 250), ("size", "Size", 90), ("result", "Result", 100),
                                 ("status", "Status", 200)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="w", stretch=col in ("file", "status"))
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_preview())
        self.tree.bind("<Delete>", lambda e: self.remove_selected())

        # --- before / after
        cmp_ = tk.Frame(b)
        cmp_.pack(fill="x", padx=10, pady=(8, 0))
        self.before_box, self.before_img, self.before_cap = self._preview_box(cmp_, "Original")
        self.after_box, self.after_img, self.after_cap = self._preview_box(cmp_, "Upscaled")

        # --- options
        row = tk.Frame(b)
        row.pack(fill="x", padx=10, pady=(10, 0))
        tk.Label(row, text="Mode:").pack(side="left")
        self.mode_var = tk.StringVar(value=_label_for(MODES, cfg.get("mode", "ai")))
        self.mode_box = ttk.Combobox(row, textvariable=self.mode_var, state="readonly", width=48,
                                     values=[t for _, t in MODES])
        self.mode_box.pack(side="left", padx=6)
        self.mode_box.bind("<<ComboboxSelected>>", lambda e: self.update_state())
        row = tk.Frame(b)
        row.pack(fill="x", padx=10, pady=(6, 0))
        tk.Label(row, text="Picture type:").pack(side="left")
        saved_model = cfg.get("model") if cfg.get("model") in ue.MODEL_BY_KEY else "photo"
        self.model_var = tk.StringVar(value=ue.MODEL_BY_KEY[saved_model][1])
        self.model_box = ttk.Combobox(row, textvariable=self.model_var, state="readonly", width=36,
                                      values=[m[1] for m in ue.MODELS])
        self.model_box.pack(side="left", padx=(6, 16))
        tk.Label(row, text="Make it:").pack(side="left")
        saved_scale = cfg.get("scale") if cfg.get("scale") in ue.SCALES else 4
        self.scale_var = tk.StringVar(value=f"{saved_scale}x bigger")
        ttk.Combobox(row, textvariable=self.scale_var, state="readonly", width=10,
                     values=[f"{s}x bigger" for s in ue.SCALES]).pack(side="left", padx=6)
        row = tk.Frame(b)
        row.pack(fill="x", padx=10, pady=(6, 0))
        tk.Label(row, text="Save as:").pack(side="left")
        self.fmt_var = tk.StringVar(value=cfg.get("fmt") if cfg.get("fmt") in ue.FORMATS else "PNG")
        fmt_box = ttk.Combobox(row, textvariable=self.fmt_var, state="readonly", width=7, values=list(ue.FORMATS))
        fmt_box.pack(side="left", padx=(6, 16))
        fmt_box.bind("<<ComboboxSelected>>", lambda e: self.update_state())
        self.quality_label = tk.Label(row, text="Quality:")
        self.quality_label.pack(side="left")
        self.quality_var = tk.IntVar(value=int(cfg.get("quality", 95)) if isinstance(cfg.get("quality"), int) else 95)
        self.quality_spin = tk.Spinbox(row, from_=50, to=100, width=5, textvariable=self.quality_var)
        self.quality_spin.pack(side="left", padx=6)
        row = tk.Frame(b)
        row.pack(fill="x", padx=10, pady=(6, 0))
        tk.Label(row, text="Advanced:").pack(side="left")
        tk.Label(row, text="Graphics card").pack(side="left", padx=(8, 4))
        self.gpu_var = tk.StringVar(value=_label_for(GPUS, str(cfg.get("gpu", "auto"))))
        self.gpu_box = ttk.Combobox(row, textvariable=self.gpu_var, state="readonly", width=24,
                                    values=[t for _, t in GPUS])
        self.gpu_box.pack(side="left")
        tk.Label(row, text="Tile size").pack(side="left", padx=(14, 4))
        saved_tile = cfg.get("tile2", DEFAULT_TILE)           # (was "tile" before v15, when Automatic was the default)
        self.tile_var = tk.StringVar(value=_label_for(TILES, saved_tile, default=2))
        self.tile_box = ttk.Combobox(row, textvariable=self.tile_var, state="readonly", width=34,
                                     values=[t for _, t in TILES])
        self.tile_box.pack(side="left")
        self.hint = tk.Label(b, anchor="w", justify="left", wraplength=640, fg="#444444",
                             text="Tip: the picture is processed in small tiles. Smaller tiles keep the rest of your screen smooth "
                                  "and use less graphics memory (fixes 'out of memory' errors), but take a bit longer.")
        self.hint.pack(fill="x", padx=10, pady=(4, 0))

        dest = tk.Frame(b)
        dest.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(dest, text="Save to:").pack(side="left")
        self.save_var = tk.StringVar(value=cfg.get("save", "same") if cfg.get("save") in ("same", "folder") else "same")
        tk.Radiobutton(dest, text="Next to each original", variable=self.save_var, value="same",
                       command=self.update_state).pack(side="left", padx=(8, 0))
        tk.Radiobutton(dest, text="This folder:", variable=self.save_var, value="folder",
                       command=self.update_state).pack(side="left", padx=(8, 0))
        saved = cfg.get("folder")
        self.dest_var = tk.StringVar(value=saved if saved and Path(saved).exists()
                                     else str(Path.home() / "Pictures"))
        self.dest_entry = tk.Entry(dest, textvariable=self.dest_var)
        self.dest_entry.pack(side="left", fill="x", expand=True, padx=6)
        self.dest_btn = tk.Button(dest, text="Browse...", command=self.browse_dest)
        self.dest_btn.pack(side="left")

        btns = tk.Frame(b)
        btns.pack(fill="x", padx=10, pady=10)
        self.go_btn = tk.Button(btns, text="Upscale", width=14, font=("Segoe UI", 10, "bold"), command=self.start)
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

        self.refresh_engine()
        self.update_state()
        self.start_polling()

    # ---------- small helpers ----------
    def _preview_box(self, parent, title):
        col = tk.Frame(parent)
        col.pack(side="left", expand=True, fill="x", padx=4)
        tk.Label(col, text=title, font=("Segoe UI", 9, "bold")).pack()
        frame = tk.Frame(col, width=PREVIEW[0], height=PREVIEW[1])
        frame.pack(pady=2)
        frame.pack_propagate(False)                # both pictures get the same fixed-size slot
        img = tk.Label(frame, text="", anchor="center")
        img.pack(expand=True)
        cap = tk.Label(col, text="", fg="#444444", font=("Segoe UI", 9))
        cap.pack()
        return col, img, cap

    def write(self, text):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n")
        self.log.config(state="disabled")
        self.log.see("end")

    def mode(self):
        return _key_for(MODES, self.mode_var.get())

    def model_key(self):
        for key, label, *_ in ue.MODELS:
            if label == self.model_var.get():
                return key
        return "photo"

    def scale(self):
        try:
            return int(self.scale_var.get().split("x")[0])
        except ValueError:
            return 4

    def save_settings(self):
        save_config({SETTINGS_KEY: {
            "mode": self.mode(), "model": self.model_key(), "scale": self.scale(), "fmt": self.fmt_var.get(),
            "quality": self.quality(), "gpu": _key_for(GPUS, self.gpu_var.get()),
            "tile2": _key_for(TILES, self.tile_var.get(), default=2), "save": self.save_var.get(),
            "folder": self.dest_var.get(), "engine_dir": self.cfg.get("engine_dir", "")}})

    def quality(self):
        try:
            return min(100, max(30, int(self.quality_var.get())))
        except (tk.TclError, ValueError):
            return 95

    def set_busy(self, busy):
        self.busy = busy
        self.go_btn.config(state="disabled" if busy else "normal")
        self.cancel_btn.config(state="normal" if busy else "disabled")
        self.update_state()

    def update_state(self):
        ai = self.mode() == "ai"
        idle = "disabled" if self.busy else "normal"
        ro = "disabled" if self.busy else "readonly"
        self.model_box.config(state=ro if ai else "disabled")
        self.gpu_box.config(state=ro if ai else "disabled")
        self.tile_box.config(state=ro if ai else "disabled")
        self.mode_box.config(state=ro)
        for btn in (self.dl_btn, self.own_btn):
            btn.config(state=idle)
        lossy = self.fmt_var.get() != "PNG"
        self.quality_spin.config(state=idle if lossy else "disabled")
        folder = "normal" if self.save_var.get() == "folder" and not self.busy else "disabled"
        self.dest_entry.config(state=folder)
        self.dest_btn.config(state=folder)

    # ---------- engine ----------
    def refresh_engine(self):
        self.exe = ue.find_engine(self.cfg.get("engine_dir") or None)
        if self.exe:
            have = ue.models_present(self.exe)
            if have:
                self.engine_label.config(text="ready (Real-ESRGAN)")
                self.dl_btn.config(text="Download again")
            else:
                self.engine_label.config(text="found, but its models folder is missing")
                self.exe = None
        else:
            self.engine_label.config(text="not downloaded yet (about 40 MB, one time)")
            self.dl_btn.config(text="Download AI engine")

    def download_engine(self, then_start=False):
        if self.busy:
            return
        self.set_busy(True)
        self.status.config(text="Downloading the AI engine...")
        self.progress.config(mode="determinate", value=0)
        self.cancel.clear()

        def work():
            try:
                ue.install_engine(lambda d, t: self.post("dl", d, t), self.cancel)
                self.post("engine_ok", then_start)
            except Cancelled:
                self.post("engine_fail", "Download cancelled.")
            except ue.UpscaleError as exc:
                self.post("engine_fail", str(exc))
            except Exception as exc:          # noqa: BLE001
                log_error()
                self.post("engine_fail", f"The AI engine couldn't be installed ({exc.__class__.__name__}: {exc}).")

        threading.Thread(target=work, daemon=True).start()

    def pick_engine_folder(self):
        if self.busy:
            return
        folder = filedialog.askdirectory(parent=self, title="Folder with realesrgan-ncnn-vulkan")
        if not folder:
            return
        if not ue.find_engine(folder):
            messagebox.showinfo("AI Upscaler", f"I couldn't find {ue.EXE_NAME} in that folder.", parent=self)
            return
        self.cfg["engine_dir"] = folder
        self.save_settings()
        self.refresh_engine()
        self.write(f"Using the engine in {folder}")

    # ---------- file list ----------
    def add_paths(self, paths):
        have = {i["path"] for i in self.items}
        added = 0
        for p in paths:
            p = Path(p)
            if p in have or p.suffix.lower() not in ue.READ_EXTS or not p.is_file():
                continue
            try:
                w, h = ue.picture_size(p)
                size = f"{w} x {h}"
            except Exception:                 # noqa: BLE001
                size = "?"
            item = {"id": str(next(self._ids)), "path": p, "size": size, "out": None, "outsize": "", "status": "Waiting"}
            self.items.append(item)
            have.add(p)
            self.tree.insert("", "end", iid=item["id"], values=(p.name, size, "", "Waiting"))
            added += 1
        if added:
            self.status.config(text=f"{len(self.items)} picture(s) ready.")
            if len(self.items) == added:
                self.tree.selection_set(self.items[0]["id"])

    def open_file(self, path):
        """From Explorer's right-click Toolbox menu: put this picture in the list."""
        return self.add_paths([path])

    def open_files(self, paths):
        return self.add_paths(paths)

    def open_files_in_tab(self, paths, tab):
        if tab == "compress":
            self.nb.select(self.compress_tab)
            return self.compress_tab.open_files(paths)
        return self.open_files(paths)

    def open_file_in_tab(self, path, tab):
        """From the right-click menu with a tab in mind ('Compress with Toolbox' opens the Lossless compress tab)."""
        if tab == "compress":
            self.nb.select(self.compress_tab)
            return self.compress_tab.open_file(path)
        return self.open_file(path)

    def add_files(self):
        exts = " ".join(f"*{e}" for e in ue.READ_EXTS)
        paths = filedialog.askopenfilenames(parent=self, title="Choose pictures",
                                            filetypes=[("Pictures", exts), ("All files", "*.*")])
        self.add_paths(paths)

    def add_folder(self):
        folder = filedialog.askdirectory(parent=self, title="Choose a folder of pictures")
        if folder:
            self.add_paths(ue.list_pictures(folder))

    def remove_selected(self):
        if self.busy:
            return
        for iid in self.tree.selection():
            self.tree.delete(iid)
            self.items = [i for i in self.items if i["id"] != iid]
        self.show_preview()

    def clear_files(self):
        if self.busy:
            return
        self.items.clear()
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self.show_preview()

    def item(self, iid):
        return next((i for i in self.items if i["id"] == iid), None)

    # ---------- preview ----------
    def show_preview(self):
        sel = self.tree.selection()
        self._preview_gen += 1
        gen = self._preview_gen
        item = self.item(sel[0]) if sel else None
        if item is None:
            self._set_preview(self.before_img, self.before_cap, None, "")
            self._set_preview(self.after_img, self.after_cap, None, "")
            return
        self.before_cap.config(text="loading...")
        self.after_cap.config(text="")
        paths = [("before", item["path"]), ("after", item["out"])]

        def work():
            for which, path in paths:
                if not path:
                    self.post("preview", gen, which, None, "not made yet")
                    continue
                try:
                    with Image.open(path) as im:
                        size = im.size
                        im.draft("RGB", (PREVIEW[0] * 2, PREVIEW[1] * 2))
                        im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
                        im.thumbnail(PREVIEW)
                    self.post("preview", gen, which, im, f"{size[0]} x {size[1]}")
                except Exception:             # noqa: BLE001
                    self.post("preview", gen, which, None, "can't show this")

        threading.Thread(target=work, daemon=True).start()

    def _set_preview(self, label, cap, pil, text):
        if pil is None:
            label.config(image="")
            self._photos.pop(label, None)
        else:
            photo = ImageTk.PhotoImage(pil)
            self._photos[label] = photo
            label.config(image=photo)
        cap.config(text=text)

    # ---------- running ----------
    def browse_dest(self):
        folder = filedialog.askdirectory(parent=self, initialdir=self.dest_var.get() or None)
        if folder:
            self.dest_var.set(folder)

    def open_dest(self):
        done = [i["out"] for i in self.items if i["out"]]
        if done:
            open_folder(str(Path(done[-1]).parent))
        elif self.save_var.get() == "folder" and Path(self.dest_var.get()).is_dir():
            open_folder(self.dest_var.get())
        elif self.items:
            open_folder(str(self.items[0]["path"].parent))

    def cancel_job(self):
        self.cancel.set()
        self.status.config(text="Cancelling...")

    def start(self):
        if self.busy:
            return
        todo = [i for i in self.items if i["status"] not in ("Done",)] or list(self.items)
        if not todo:
            messagebox.showinfo("AI Upscaler", "Add some pictures first.", parent=self)
            return
        ok, when = self.sched.read(self.status)
        if not ok:
            return
        mode = self.mode()
        if mode == "ai" and self.exe is None:
            if messagebox.askyesno("AI Upscaler", "The AI engine isn't downloaded yet (about 40 MB, one time).\n\n"
                                   "Download it now and start?", parent=self):
                self.download_engine(then_start=True)
            return
        if self.save_var.get() == "folder":
            folder = Path(self.dest_var.get())
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError:
                messagebox.showerror("AI Upscaler", "I can't use that save folder.", parent=self)
                return
        self.save_settings()
        opts = dict(mode=mode, exe=self.exe, model_key=self.model_key(), scale=self.scale(), fmt=self.fmt_var.get(),
                    quality=self.quality(), gpu=_key_for(GPUS, self.gpu_var.get()),
                    tile=_key_for(TILES, self.tile_var.get(), default=2))
        dest_mode, dest_dir = self.save_var.get(), Path(self.dest_var.get())
        self.cancel.clear()
        if when is None:
            self.set_busy(True)
        self._cur, self._done_secs = None, []
        self.progress.stop()
        self.progress.config(mode="determinate", value=0)
        for it in todo:
            it["status"] = "Waiting"
            self.tree.set(it["id"], "status", "Waiting")

        def work():
            ok = failed = 0
            cancelled = False
            total = len(todo)
            for n, it in enumerate(todo):
                if self.cancel.is_set():
                    cancelled = True
                    break
                src = it["path"]
                folder = src.parent if dest_mode == "same" else dest_dir
                dst = unique_path(folder, f"{src.stem}_x{opts['scale']}", ue.output_ext(opts["fmt"]))
                self.post("row", it["id"], "Working...", None, "")
                self.post("pic_start", n, total, src.name)
                t_pic = time.time()
                try:
                    _, out_size = ue.upscale_file(
                        src, dst, progress=lambda pct, n=n: self.post("pct", n, pct), cancel=self.cancel, **opts)
                    self.post("pic_done", n, time.time() - t_pic)
                    ok += 1
                    self.post("row", it["id"], "Done", str(dst), f"{out_size[0]} x {out_size[1]}")
                    self.post("log", f"{src.name} -> {dst.name}  ({out_size[0]} x {out_size[1]})")
                except Cancelled:
                    cancelled = True
                    self.post("row", it["id"], "Cancelled", None, "")
                    break
                except ue.UpscaleError as exc:
                    failed += 1
                    self.post("row", it["id"], "Failed", None, "")
                    self.post("log", f"{src.name}: {exc}")
                    if "graphics card" in str(exc) or "isn't installed" in str(exc):
                        break                   # the same thing will go wrong for every picture
                except Exception as exc:        # noqa: BLE001
                    log_error()
                    failed += 1
                    self.post("row", it["id"], "Failed", None, "")
                    self.post("log", f"{src.name}: {exc.__class__.__name__}: {exc}")
            self.post("finished", ok, failed, cancelled)

        from toolbox_app import jobs
        self.start_job(jobs.title_for("Upscale", [it["path"].name for it in todo]), work, can_pause=False,
                       result_path=str(dest_dir) if dest_mode != "same" else "", start_at=when)
        if when is not None:
            self.status.config(text=jobs_schedule.describe(when))

    # ---------- live status line (so a slow picture never looks frozen) ----------
    @staticmethod
    def _clock(seconds):
        seconds = int(max(0, seconds))
        return f"{seconds // 60}:{seconds % 60:02d}" if seconds < 3600 else \
            f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"

    def _show_status(self):
        cur = self._cur
        if cur is None or not self.busy:
            return
        now = time.time()
        elapsed = now - cur["t0"]
        head = f"Picture {cur['n'] + 1} of {cur['total']}: {cur['name']}"
        if cur["pct"] is None:
            tail = f"starting the AI engine... {self._clock(elapsed)}"
        else:
            tail = f"{cur['pct']:.0f}%  -  {self._clock(elapsed)} so far"
            if cur["pct"] >= 3:
                left = elapsed * (100 - cur["pct"]) / cur["pct"]
                if self._done_secs:
                    left += (cur["total"] - cur["n"] - 1) * (sum(self._done_secs) / len(self._done_secs))
                else:
                    left += (cur["total"] - cur["n"] - 1) * elapsed * 100 / cur["pct"]
                tail += f",  about {self._clock(left)} left"
            if now - cur["moved"] > 8:
                tail += "  (still working - big pictures take a while)"
        self.status.config(text=f"{head}  -  {tail}")

    def _schedule_tick(self):
        if self._tick_id is None:
            self._tick_id = self.after(500, self._tick)

    def _tick(self):
        self._tick_id = None
        if not self.alive or not self.busy:
            return
        self._show_status()
        self._schedule_tick()

    # ---------- messages from the worker threads ----------
    def handle_message(self, msg):
        kind = msg[0]
        if kind == "dl":
            _, done, total = msg
            if total:
                self.progress.config(value=done / total * 100)
            self.status.config(text=f"Downloading the AI engine... {ue.human_size(done)}"
                               + (f" of {ue.human_size(total)}" if total else ""))
        elif kind == "engine_ok":
            self.set_busy(False)
            self.progress.config(value=0)
            self.refresh_engine()
            self.status.config(text="AI engine ready.")
            self.write("The AI engine is installed.")
            if msg[1]:
                self.start()
        elif kind == "engine_fail":
            self.set_busy(False)
            self.progress.config(value=0)
            self.refresh_engine()
            self.status.config(text="The AI engine isn't installed.")
            self.write(msg[1])
            messagebox.showerror("AI Upscaler", msg[1], parent=self)
        elif kind == "pic_start":
            _, n, total, name = msg
            self._cur = {"n": n, "total": total, "name": name, "t0": time.time(), "pct": None,
                         "moved": time.time()}
            if n == 0:                                         # until the engine reports its first percentage
                self.progress.config(mode="indeterminate")
                self.progress.start(14)
            else:                                              # later pictures: the bar just carries on from where it was
                self.progress.stop()
                self.progress.config(mode="determinate", value=n / total * 100)
            self._show_status()
            self._schedule_tick()
        elif kind == "pct":
            _, n, pct = msg
            cur = self._cur
            if cur is None or cur["n"] != n:
                return
            if cur["pct"] is None and str(self.progress.cget("mode")) == "indeterminate":
                self.progress.stop()
                self.progress.config(mode="determinate", value=0)
            if cur["pct"] is None or pct > cur["pct"]:         # never moves backwards, whatever the engine prints
                cur["pct"], cur["moved"] = pct, time.time()
            overall = (n + min(cur["pct"], 100.0) / 100) / cur["total"] * 100
            self.progress.config(value=max(overall, float(self.progress["value"])))
            self._show_status()
        elif kind == "pic_done":
            _, n, secs = msg
            self._done_secs.append(secs)
            self.progress.stop()
            self.progress.config(mode="determinate", value=(n + 1) / self._cur["total"] * 100 if self._cur else 0)
            self._cur = None
        elif kind == "prog":
            self.progress.config(value=msg[1])
        elif kind == "status":
            self.status.config(text=msg[1])
        elif kind == "log":
            self.write(msg[1])
        elif kind == "row":
            _, iid, status, out, outsize = msg
            it = self.item(iid)
            if it is not None:
                it["status"] = status
                if out:
                    it["out"], it["outsize"] = out, outsize
                self.tree.set(iid, "status", status)
                if outsize:
                    self.tree.set(iid, "result", outsize)
                if out and self.tree.selection() == (iid,):
                    self.show_preview()
        elif kind == "preview":
            _, gen, which, pil, text = msg
            if gen != self._preview_gen:
                return
            label, cap = ((self.before_img, self.before_cap) if which == "before"
                          else (self.after_img, self.after_cap))
            self._set_preview(label, cap, pil, text)
        elif kind == "finished":
            _, ok, failed, cancelled = msg
            self.set_busy(False)
            self._cur = None
            self.progress.stop()
            self.progress.config(mode="determinate", value=100 if ok and not cancelled else 0)
            text = f"Done: {ok} upscaled" + (f", {failed} failed" if failed else "") + ("." if not cancelled else
                                                                                         " (cancelled).")
            self.status.config(text=text)
            self.write(text)
