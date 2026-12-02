"""Background remover: cut the subject out of a picture and leave the rest transparent, on this PC (nothing is uploaded).
The cutting is done by a small neural network that is downloaded once, on demand. Pictures are added one by one or by the
folder; the sliders change the edge while you look at the result; the finished cutouts are PNGs next to the originals
(or in a folder), and a cutout can be sent to Paint as a transparent layer."""
import itertools
import threading
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

from PIL import Image, ImageTk

from toolbox_app import bgremove_engine as be
from toolbox_app import core, resizer
from toolbox_app.core import BaseTool, Cancelled, load_config, log_error, open_folder, save_config

SETTINGS_KEY = "bgremover"
PREVIEW_SIDE = 340


def _card(parent, expand=False):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="both" if expand else "x", expand=expand, padx=10, pady=(10, 0))
    inner = tk.Frame(card)
    inner.pack(fill="both" if expand else "x", expand=expand, padx=14, pady=12)
    return inner


class BackgroundRemoverTool(BaseTool):
    TITLE = "Background remover"
    # replaced in tests so nothing is downloaded and no files are chosen by a window
    installer = staticmethod(be.install_model)
    ask_files = staticmethod(lambda **kw: filedialog.askopenfilenames(**kw))
    ask_folder = staticmethod(lambda **kw: filedialog.askdirectory(**kw))
    ask_color = staticmethod(lambda **kw: colorchooser.askcolor(**kw))
    confirm = staticmethod(lambda title, text, parent: messagebox.askyesno(title, text, parent=parent))

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg = cfg if isinstance(cfg, dict) else {}
        self.items = []                              # {"id", "path", "status", "result"}
        self._ids = itertools.count(1)
        self.busy = False
        self.downloading = False
        self.cache = {}                              # (path, model) -> (thumbnail, mask of the thumbnail)
        self._token = 0
        self._photo = None
        self.color = cfg.get("color") if isinstance(cfg.get("color"), str) and cfg.get("color", "").startswith("#") else None
        self.last_dir = None
        body = self.body

        top = _card(body)
        tk.Label(top, text="Cut the subject out of a picture. The picture stays on your PC.", anchor="w").pack(fill="x")
        row = tk.Frame(top)
        row.pack(fill="x", pady=(8, 0))
        tk.Label(row, text="Engine").pack(side="left")
        keys = [m[0] for m in be.MODELS]
        self.model_box = ttk.Combobox(row, state="readonly", width=34, values=[m[1] for m in be.MODELS])
        self.model_box.set(be.MODEL_BY_KEY[cfg.get("model") if cfg.get("model") in keys else "quick"][1])
        self.model_box.pack(side="left", padx=8)
        self.model_box.bind("<<ComboboxSelected>>", lambda e: self.model_changed())
        self.dl_btn = tk.Button(row, text="Download", width=11, command=self.download)
        self.dl_btn.pack(side="left")
        self.engine_label = tk.Label(row, text="", anchor="w", fg="#888888")
        self.engine_label.pack(side="left", padx=10, fill="x", expand=True)
        self.dl_bar = ttk.Progressbar(top, maximum=100)

        files = _card(body)
        bar = tk.Frame(files)
        bar.pack(fill="x")
        tk.Label(bar, text="Pictures:").pack(side="left")
        tk.Button(bar, text="Clear", command=self.clear).pack(side="right")
        tk.Button(bar, text="Remove selected", command=self.remove_selected).pack(side="right", padx=6)
        tk.Button(bar, text="Add folder...", command=self.add_folder).pack(side="right")
        tk.Button(bar, text="Add pictures...", command=self.add_files).pack(side="right", padx=6)
        box = tk.Frame(files)
        box.pack(fill="x", pady=(6, 0))
        self.tree = ttk.Treeview(box, columns=("file", "status"), show="headings", height=4, selectmode="browse")
        self.tree.heading("file", text="Picture")
        self.tree.heading("status", text="Result")
        self.tree.column("file", width=300, anchor="w")
        self.tree.column("status", width=320, anchor="w")
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="x", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_preview())
        self.tree.bind("<Delete>", lambda e: self.remove_selected())
        resizer.make_resizable(self.tree, key="bgremover.list", min_size=(200, 60))

        pv = _card(body, expand=True)
        self.canvas = tk.Canvas(pv, height=PREVIEW_SIDE + 10, highlightthickness=0)
        self.canvas.pack(fill="x")
        self.preview_note = tk.Label(pv, text="Add a picture and pick it in the list to see the cutout.", anchor="w", fg="#888888")
        self.preview_note.pack(fill="x", pady=(4, 0))
        grid = tk.Frame(pv)
        grid.pack(fill="x", pady=(8, 0))
        grid.columnconfigure(1, weight=1)
        self.cut_var = tk.DoubleVar(value=float(cfg.get("cutoff", 0.5)))
        self.soft_var = tk.DoubleVar(value=float(cfg.get("softness", 0.3)))
        self.feather_var = tk.DoubleVar(value=float(cfg.get("feather", 0.0)))
        for r, (text, var, lo, hi, step) in enumerate((("Cut closer to the subject", self.cut_var, 0.05, 0.95, 0.01),
                                                       ("Soft edge", self.soft_var, 0.02, 1.0, 0.01),
                                                       ("Blur the edge (pixels)", self.feather_var, 0.0, 6.0, 0.1))):
            tk.Label(grid, text=text, anchor="w").grid(row=r, column=0, sticky="w", pady=2)
            tk.Scale(grid, variable=var, from_=lo, to=hi, resolution=step, orient="horizontal", showvalue=False,
                     command=lambda v: self.sliders_changed()).grid(row=r, column=1, sticky="ew", padx=10)
        opts = tk.Frame(pv)
        opts.pack(fill="x", pady=(6, 0))
        self.trim_var = tk.BooleanVar(value=bool(cfg.get("trim", False)))
        tk.Checkbutton(opts, text="Crop away the empty border", variable=self.trim_var).pack(side="left")
        self.flat_var = tk.BooleanVar(value=self.color is not None)
        tk.Checkbutton(opts, text="Put it on a colour instead of see-through", variable=self.flat_var,
                       command=self.flat_changed).pack(side="left", padx=(14, 0))
        self.color_btn = tk.Button(opts, text="Colour...", command=self.pick_color)
        self.color_btn.pack(side="left", padx=6)
        self.color_chip = tk.Label(opts, text="     ", relief="solid", bd=1)
        self.color_chip.pack(side="left")

        out = tk.Frame(pv)
        out.pack(fill="x", pady=(8, 0))
        tk.Label(out, text="Save:").pack(side="left")
        self.where_var = tk.StringVar(value=cfg.get("where") if cfg.get("where") in ("suffix", "folder") else "suffix")
        tk.Radiobutton(out, text="Next to the original (ending in _cutout)", variable=self.where_var, value="suffix",
                       command=self.update_state).pack(side="left", padx=(8, 0))
        tk.Radiobutton(out, text="Into this folder:", variable=self.where_var, value="folder",
                       command=self.update_state).pack(side="left", padx=(8, 0))
        saved = cfg.get("folder")
        self.dest_var = tk.StringVar(value=saved if saved and Path(saved).exists() else str(Path.home() / "Pictures"))
        self.dest_entry = tk.Entry(out, textvariable=self.dest_var)
        self.dest_entry.pack(side="left", fill="x", expand=True, padx=6)
        self.dest_btn = tk.Button(out, text="Browse...", command=self.browse_dest)
        self.dest_btn.pack(side="left")

        acts = tk.Frame(pv)
        acts.pack(fill="x", pady=(10, 0))
        self.go_btn = tk.Button(acts, text="Remove backgrounds", width=20, font=("Segoe UI", 10, "bold"), command=self.start)
        self.go_btn.pack(side="left")
        self.cancel_btn = tk.Button(acts, text="Cancel", width=9, state="disabled", command=self.cancel_job)
        self.cancel_btn.pack(side="left", padx=6)
        self.paint_btn = tk.Button(acts, text="Send selected to Paint", command=self.send_to_paint)
        self.paint_btn.pack(side="left", padx=6)
        tk.Button(acts, text="Open folder", command=self.open_dest).pack(side="right")
        self.progress = ttk.Progressbar(pv, maximum=100)
        self.progress.pack(fill="x", pady=(8, 0))
        self.status = tk.Label(pv, text="Ready.", anchor="w", fg="#888888")
        self.status.pack(fill="x", pady=(2, 0))
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.refresh_engine()
        self.flat_changed(save=False)
        self.update_state()
        self.start_polling()

    # ---------------------------------------------------------------- the engine
    def model_key(self):
        text = self.model_box.get()
        return next((m[0] for m in be.MODELS if m[1] == text), "quick")

    def model_changed(self):
        self.cache.clear()
        self.refresh_engine()
        self.show_preview()
        self.save()

    def refresh_engine(self):
        key = self.model_key()
        why = be.runtime_problem()
        if why:
            self.engine_label.config(text="Not available in this build of Toolbox.")
            self.dl_btn.config(state="disabled")
            self.status_say(why, True)
        elif be.installed(key):
            self.engine_label.config(text="Downloaded. Ready to use.")
            self.dl_btn.config(text="Remove", command=self.remove_engine, state="normal")
        else:
            mb = be.MODEL_BY_KEY[key][3] / 1e6
            self.engine_label.config(text=f"Not downloaded yet ({mb:.1f} MB, once).")
            self.dl_btn.config(text="Download", command=self.download, state="disabled" if self.downloading else "normal")
        self.update_state()

    def download(self):
        if self.downloading or self.busy:
            return False
        key = self.model_key()
        self.downloading = True
        cancel = self.cancel
        cancel.clear()
        self.dl_btn.config(state="disabled")
        self.dl_bar.config(value=0)
        self.dl_bar.pack(fill="x", pady=(6, 0))
        self.engine_label.config(text="Downloading...")

        def work():
            try:
                type(self).installer(key, progress=lambda d, t: self.post("dlprogress", d, t), cancel=cancel)
                self.post("dldone", "")
            except Cancelled:
                self.post("dldone", "Stopped.")
            except be.BgError as exc:
                self.post("dldone", str(exc))
            except Exception as exc:                          # noqa: BLE001
                log_error()
                self.post("dldone", f"The download failed ({exc.__class__.__name__}).")

        threading.Thread(target=work, daemon=True).start()
        return True

    def remove_engine(self):
        if self.busy:
            return False
        if not type(self).confirm("Remove the engine", "Delete the downloaded background remover? You can download it again later.", self):
            return False
        be.remove_model(self.model_key())
        self.cache.clear()
        self.refresh_engine()
        self.show_preview()
        return True

    # ---------------------------------------------------------------- the list
    def add_paths(self, paths):
        have = {i["path"] for i in self.items}
        added = 0
        for p in paths:
            p = Path(p)
            if p in have or not p.is_file() or p.suffix.lower() not in be.READ_EXTS:
                continue
            item = {"id": str(next(self._ids)), "path": p, "status": "Waiting", "result": None}
            self.items.append(item)
            self.tree.insert("", "end", iid=item["id"], values=(p.name, "Waiting"))
            have.add(p)
            added += 1
        if added and not self.tree.selection():
            self.tree.selection_set(self.items[0]["id"])
        self.update_state()
        return added

    def open_file(self, path):
        """From Explorer's right-click Toolbox menu."""
        return self.add_paths([path]) > 0

    def open_files(self, paths):
        return self.add_paths(paths) > 0

    def add_files(self):
        exts = " ".join(f"*{e}" for e in be.READ_EXTS)
        self.add_paths(type(self).ask_files(parent=self, title="Choose pictures", filetypes=[("Pictures", exts), ("All files", "*.*")]))

    def add_folder(self):
        folder = type(self).ask_folder(parent=self, title="Choose a folder of pictures")
        if folder:
            self.add_paths(be.list_pictures(folder))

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
        self.cache.clear()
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
            self.tree.item(iid, values=(self.tree.item(iid, "values")[0], status))

    # ---------------------------------------------------------------- the preview
    def shape(self):
        return dict(cutoff=float(self.cut_var.get()), softness=float(self.soft_var.get()), feather=float(self.feather_var.get()))

    def sliders_changed(self):
        self.draw()
        self.save()

    def show_preview(self):
        self._token += 1
        self.update_state()
        item = self.selected_item()
        self._photo = None
        self.canvas.delete("all")
        if item is None:
            self.preview_note.config(text="Add a picture and pick it in the list to see the cutout.")
            return
        key = self.model_key()
        if (str(item["path"]), key) in self.cache:
            self.draw()
            return
        if not be.installed(key) or be.runtime_problem():
            self.preview_note.config(text="Download the engine to see the cutout." if not be.runtime_problem() else "")
            self.draw_original_only(item)
            return
        token = self._token
        path = item["path"]
        self.preview_note.config(text="Working...")

        def work():
            try:
                img = be.open_picture(path)
                thumb = img.copy()
                thumb.thumbnail((PREVIEW_SIDE, PREVIEW_SIDE))
                mask = be.predict_mask(thumb, key)
                self.q.put(("preview", token, str(path), key, thumb, mask))
            except be.BgError as exc:
                self.q.put(("preview_fail", token, str(exc)))
            except Exception:                                  # noqa: BLE001
                log_error()
                self.q.put(("preview_fail", token, "The preview couldn't be made."))

        threading.Thread(target=work, daemon=True).start()

    def draw_original_only(self, item):
        try:
            img = be.open_picture(item["path"])
            img.thumbnail((PREVIEW_SIDE, PREVIEW_SIDE))
        except be.BgError:
            return
        self._show(img.convert("RGB"))

    def draw(self):
        item = self.selected_item()
        if item is None:
            return
        hit = self.cache.get((str(item["path"]), self.model_key()))
        if hit is None:
            return
        thumb, mask = hit
        cut = be.remove_background(thumb, mask=mask, **self.shape())
        if self.trim_var.get():
            cut = be.trim_transparent(cut)
        if self.flat_var.get() and self.color:
            right = be.on_background(cut, self.color)
        else:
            right = be.checkerboard(cut.size)
            right.paste(cut, (0, 0), cut)
        left = thumb.convert("RGB")
        sheet = Image.new("RGB", (left.width + right.width + 16, max(left.height, right.height)), self.canvas_bg())
        sheet.paste(left, (0, 0))
        sheet.paste(right, (left.width + 16, 0))
        self._show(sheet)
        self.preview_note.config(text="Left: the picture. Right: the cutout.")

    def canvas_bg(self):
        try:
            return self.canvas.cget("bg")
        except tk.TclError:
            return "#202020"

    def _show(self, img):
        self.canvas.delete("all")
        w = max(self.canvas.winfo_width(), 100)
        if img.width > w - 8:
            img = img.resize((w - 8, max(1, int(img.height * (w - 8) / img.width))), Image.LANCZOS)
        self._photo = ImageTk.PhotoImage(img)
        self.canvas.config(height=min(PREVIEW_SIDE + 10, img.height + 10))
        self.canvas.create_image(w // 2, 5, image=self._photo, anchor="n")

    def handle_message(self, msg):
        kind = msg[0]
        if kind == "preview":
            _k, token, path, key, thumb, mask = msg
            self.cache[(path, key)] = (thumb, mask)
            if token == self._token:
                self.draw()
        elif kind == "preview_fail":
            if msg[1] == self._token:
                self.preview_note.config(text=msg[2])
        elif kind == "dlprogress":
            if msg[2]:
                self.dl_bar.config(value=100 * msg[1] / msg[2])
        elif kind == "dldone":
            self.downloading = False
            self.dl_bar.pack_forget()
            self.refresh_engine()
            if msg[1]:
                self.status_say(msg[1], msg[1] != "Stopped.")
            else:
                self.status_say("The background remover is ready.")
                self.show_preview()
        elif kind == "row":
            self.set_row(msg[1], msg[2])
            if len(msg) > 3 and msg[3]:
                it = next((i for i in self.items if i["id"] == msg[1]), None)
                if it is not None:
                    it["result"] = msg[3]
                    self.update_state()
        elif kind == "dir":
            self.last_dir = msg[1]
        elif kind == "progress":
            self.progress.config(value=msg[1])
        elif kind == "done":
            _k, ok, total = msg
            self.progress.config(value=100)
            self.status_say(f"Done: {ok} of {total} pictures cut out." if ok else "Nothing could be cut out.", not ok)
            self.set_busy(False)
        elif kind == "cancelled":
            self.status_say("Cancelled.")
            self.progress.config(value=0)
            self.set_busy(False)
        elif kind == "failed":
            self.status_say("That didn't work: " + msg[1], True)
            self.progress.config(value=0)
            self.set_busy(False)

    # ---------------------------------------------------------------- running
    def status_say(self, text, problem=False):
        self.status.config(text=text, fg="#d9534f" if problem else "#888888")

    def flat_changed(self, save=True):
        if self.flat_var.get() and not self.color:
            self.color = "#ffffff"
        self.color_chip.config(bg=self.color or "#ffffff")
        self.update_state()
        self.draw()
        if save:
            self.save()

    def pick_color(self):
        got = type(self).ask_color(parent=self, color=self.color or "#ffffff", title="Background colour")
        if got and got[1]:
            self.color = str(got[1])
            self.flat_var.set(True)
            self.flat_changed()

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

    def update_state(self):
        ready = be.installed(self.model_key()) and not be.runtime_problem()
        idle = not self.busy and not self.downloading
        self.go_btn.config(state="normal" if ready and idle and self.items else "disabled")
        self.cancel_btn.config(state="normal" if self.busy else "disabled")
        folder = "normal" if self.where_var.get() == "folder" and not self.busy else "disabled"
        self.dest_entry.config(state=folder)
        self.dest_btn.config(state=folder)
        self.color_btn.config(state="normal" if self.flat_var.get() else "disabled")
        self.model_box.config(state="disabled" if self.busy or self.downloading else "readonly")
        item = self.selected_item()
        self.paint_btn.config(state="normal" if item is not None and item.get("result") else "disabled")

    def set_busy(self, busy):
        self.busy = busy
        self.update_state()
        if not busy:
            self.refresh_engine()

    def save(self):
        try:
            save_config({SETTINGS_KEY: {"model": self.model_key(), "trim": bool(self.trim_var.get()),
                                        "color": self.color if self.flat_var.get() else None,
                                        "where": self.where_var.get(), "folder": self.dest_var.get(), **{
                                            k: round(v, 3) for k, v in self.shape().items()}}})
        except Exception:                                      # noqa: BLE001
            pass

    def start(self):
        if self.busy or self.downloading:
            return False
        if not self.items:
            messagebox.showinfo(self.TITLE, "Add some pictures first.", parent=self)
            return False
        key = self.model_key()
        if not be.installed(key):
            messagebox.showinfo(self.TITLE, "Download the engine first.", parent=self)
            return False
        out_dir = None
        if self.where_var.get() == "folder":
            out_dir = Path(self.dest_var.get().strip() or ".")
            try:
                out_dir.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                messagebox.showinfo(self.TITLE, f"I can't use that folder ({exc.strerror or exc}).", parent=self)
                return False
        self.save()
        opts = dict(key=key, trim=bool(self.trim_var.get()), color=self.color if self.flat_var.get() else None,
                    where=self.where_var.get(), out_dir=out_dir, **self.shape())
        jobs = [dict(i) for i in self.items]
        for it in jobs:
            self.set_row(it["id"], "Waiting")
        self.cancel.clear()
        self.progress.config(value=0)
        self.status_say("Working...")
        self.set_busy(True)
        self.start_job("Remove background of %s" % (jobs[0]["path"].name if len(jobs) == 1 else "%d pictures" % len(jobs)),
                       self._work, jobs, opts, result_path=str(out_dir) if out_dir else "")
        return True

    def cancel_job(self):
        self.cancel.set()
        self.status_say("Stopping...")

    def _work(self, jobs, o):
        done = ok = 0
        total = len(jobs)
        try:
            for it in jobs:
                if self.cancel.is_set():
                    raise Cancelled()
                self.post("row", it["id"], "Working...")
                try:
                    dst = be.process_file(it["path"], key=o["key"], cutoff=o["cutoff"], softness=o["softness"],
                                          feather=o["feather"], trim=o["trim"], color=o["color"], where=o["where"],
                                          out_dir=o["out_dir"], cancel=self.cancel)
                except be.BgError as exc:
                    self.post("row", it["id"], str(exc))
                else:
                    ok += 1
                    self.post("row", it["id"], f"Done: {dst.name}", str(dst))
                    self.post("dir", str(dst.parent))
                done += 1
                self.post("progress", 100 * done / total)
            self.post("done", ok, total)
        except Cancelled:
            self.post("cancelled")
        except Exception as exc:                              # noqa: BLE001
            log_error()
            self.post("failed", f"{exc.__class__.__name__}: {exc}")

    def send_to_paint(self):
        item = self.selected_item()
        if item is None or not item.get("result"):
            self.status_say("Cut out the picture first, then pick it in the list.", True)
            return False
        if not core.send_to_paint(item["result"]):
            self.status_say("Paint couldn't be opened from here. The cutout is saved: " + item["result"], True)
            return False
        return True

    def destroy(self):
        self.stop_work()
        super().destroy()
