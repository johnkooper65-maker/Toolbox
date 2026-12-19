"""Paint > Extend canvas tab: make a picture bigger and let an AI imagine the new edges (the work is in extend_engine.py).

Three steps on the left - pick the picture, say where it should grow (drag its edges on the preview, pick a shape like 16:9, or type pixels), make it -
and the preview on the right shows the result with a "hold to compare" button; the version you like opens in Paint or is saved."""
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path

from PIL import Image, ImageDraw, ImageTk

from toolbox_app import extend_engine as ee
from toolbox_app import paint_engine as pe
from toolbox_app.core import Cancelled, log_error

UI = "Segoe UI"
TYPES = [("Pictures", "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff"), ("All files", "*.*")]
HANDLE = 8
SIDES = ("left", "top", "right", "bottom")


class ExtendTab(tk.Frame):
    # tests (and nothing else) replace these
    ask_open = staticmethod(lambda parent: filedialog.askopenfilename(parent=parent, title="Choose a picture", filetypes=TYPES))
    ask_save = staticmethod(lambda parent, name: filedialog.asksaveasfilename(parent=parent, title="Save the extended picture", initialfile=name,
                                                                              defaultextension=".png", filetypes=[("PNG picture", "*.png"), ("JPEG picture", "*.jpg"), ("WebP picture", "*.webp")]))
    engine = ee

    def __init__(self, parent, paint):
        super().__init__(parent)
        self.paint = paint
        self.src, self.name = None, ""
        self.ext = [0, 0, 0, 0]
        self.results, self.sel = [], 0
        self.mode = "edit"                          # "edit" (drag the edges) or "result" (looking at what the AI made)
        self.compare = False
        self.busy = False
        self.cancel = threading.Event()
        self.q = queue.Queue()
        self.alive = True
        self.vars = {s: tk.StringVar(value="0") for s in SIDES}
        self.method = tk.StringVar(value="ai")
        self.versions = tk.StringVar(value="1")
        self.profile = tk.StringVar(value=ee.PROFILES["auto"]["label"])
        self.profile_note = tk.StringVar(value=ee.PROFILES["auto"]["note"])
        self.anchor = (0.5, 0.5)
        self.status_var = tk.StringVar(value="Pick a picture to begin.")
        self.model_var = tk.StringVar(value="")
        self._photo = None
        self._scale = 1.0
        self._origin = (0, 0)
        self._drag = None
        self._build()
        self.refresh_model()
        self.after(150, self._poll)

    # ------------------------------------------------------------ building
    def _left_resized(self, _e=None):
        """Keep the scroll area as tall as the column, and hide the bar when everything fits."""
        try:
            self.left_canvas.update_idletasks()
            need = self.left_canvas.bbox("all")
            height = self.left_canvas.winfo_height()
            total = max(need[3] if need else 0, height)
            self.left_canvas.configure(scrollregion=(0, 0, 306, total))
            if need and need[3] > height + 1:
                self.left_bar.pack(side="right", fill="y", before=self.left_canvas)
            else:
                self.left_bar.pack_forget()
                self.left_canvas.yview_moveto(0)
        except tk.TclError:
            pass

    def _left_wheel(self, e):
        if self.left_bar.winfo_ismapped():
            self.left_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def show_bottom(self):
        """Scroll the left column down so the progress bar and Cancel show."""
        try:
            self.update_idletasks()
            if self.left_bar.winfo_ismapped():
                self.left_canvas.yview_moveto(1.0)
        except tk.TclError:
            pass

    def _build(self):
        # the left column scrolls, so Cancel and the status line are reachable in a short window too
        holder = tk.Frame(self, width=330)
        holder.pack(side="left", fill="y", padx=(12, 6), pady=12)
        holder.pack_propagate(False)
        self.left_canvas = tk.Canvas(holder, highlightthickness=0, bd=0, width=310)
        self.left_bar = ttk.Scrollbar(holder, orient="vertical", command=self.left_canvas.yview)
        self.left_canvas.configure(yscrollcommand=self.left_bar.set)
        self.left_bar.pack(side="right", fill="y")
        self.left_canvas.pack(side="left", fill="both", expand=True)
        left = tk.Frame(self.left_canvas)
        self.left_win = self.left_canvas.create_window(0, 0, window=left, anchor="nw", width=306)
        left.bind("<Configure>", self._left_resized)
        self.left_canvas.bind("<Configure>", self._left_resized)
        self.left_canvas.bind("<Enter>", lambda e: self.left_canvas.bind_all("<MouseWheel>", self._left_wheel))
        self.left_canvas.bind("<Leave>", lambda e: self.left_canvas.unbind_all("<MouseWheel>"))
        self._step(left, "1", "Your picture")
        row = tk.Frame(left)
        row.pack(fill="x", pady=(2, 2))
        self.use_btn = tk.Button(row, text="Use the picture in Paint", command=self.use_paint)
        self.use_btn.pack(side="left")
        self.open_btn = tk.Button(row, text="Open a file...", command=self.open_file)
        self.open_btn.pack(side="left", padx=6)
        self.src_label = tk.Label(left, text="No picture yet.", anchor="w", justify="left", wraplength=290, fg="#666666")
        self.src_label.pack(fill="x")

        self._step(left, "2", "Where should it grow?")
        tk.Label(left, text="Drag an edge of the picture on the right, or pick a shape:", anchor="w", wraplength=290, justify="left", fg="#666666").pack(fill="x")
        shapes = tk.Frame(left)
        shapes.pack(fill="x", pady=(4, 2))
        self.shape_buttons = []
        for i, (label, ratio) in enumerate(ee.RATIOS):
            b = tk.Button(shapes, text=label, font=(UI, 9), command=lambda r=ratio: self.pick_shape(r))
            b.grid(row=i // 3, column=i % 3, sticky="we", padx=2, pady=2)
            self.shape_buttons.append(b)
        for c in range(3):
            shapes.columnconfigure(c, weight=1)
        arow = tk.Frame(left)
        arow.pack(fill="x", pady=(2, 2))
        tk.Label(arow, text="The picture stays:").pack(side="left")
        grid = tk.Frame(arow)
        grid.pack(side="left", padx=(8, 0))
        self.anchor_buttons = {}
        for r in range(3):
            for c in range(3):
                b = tk.Button(grid, text="\u25a0" if (r, c) == (1, 1) else "\u25a1", width=2, font=(UI, 8),
                              command=lambda rr=r, cc=c: self.set_anchor(cc / 2, rr / 2))
                b.grid(row=r, column=c)
                self.anchor_buttons[(c / 2, r / 2)] = b
        sizes = tk.Frame(left)
        sizes.pack(fill="x", pady=(6, 2))
        self.spins = {}
        for i, side in enumerate(SIDES):
            tk.Label(sizes, text=side.capitalize() + ":").grid(row=i // 2, column=(i % 2) * 2, sticky="e", padx=(0, 3), pady=1)
            sp = tk.Spinbox(sizes, from_=0, to=ee.MAX_SIDE, textvariable=self.vars[side], width=6, command=self.typed)
            sp.grid(row=i // 2, column=(i % 2) * 2 + 1, sticky="w", padx=(0, 10), pady=1)
            sp.bind("<Return>", lambda e: self.typed())
            sp.bind("<FocusOut>", lambda e: self.typed())
            self.spins[side] = sp
        quick = tk.Frame(left)
        quick.pack(fill="x", pady=(2, 0))
        tk.Label(quick, text="All sides:").pack(side="left")
        for pct in (10, 25, 50):
            tk.Button(quick, text="+%d%%" % pct, font=(UI, 9), command=lambda p=pct: self.grow_all(p / 100)).pack(side="left", padx=(4, 0))
        tk.Button(quick, text="Reset", font=(UI, 9), command=self.reset_ext).pack(side="right")

        self._step(left, "3", "Let the AI imagine it")
        prow = tk.Frame(left)
        prow.pack(fill="x", pady=(0, 2))
        tk.Label(prow, text="Picture type").pack(side="left")
        self.profile_box = ttk.Combobox(prow, textvariable=self.profile, values=[ee.PROFILES[k]["label"] for k in ee.PROFILE_ORDER],
                                        width=26, state="readonly")
        self.profile_box.pack(side="left", padx=6)
        self.profile_box.bind("<<ComboboxSelected>>", lambda e: self.profile_changed())
        tk.Label(left, textvariable=self.profile_note, anchor="w", justify="left", wraplength=300, fg="#666666", font=(UI, 8)).pack(fill="x", pady=(0, 2))
        for value, text in (("ai", "AI  (best: sky, walls, ground, water ...)"), ("quick", "Quick  (no download, for plain backgrounds)")):
            tk.Radiobutton(left, text=text, value=value, variable=self.method, anchor="w", justify="left", wraplength=290,
                           command=self.refresh_model).pack(fill="x")
        self.model_label = tk.Label(left, textvariable=self.model_var, anchor="w", justify="left", wraplength=290, fg="#666666")
        self.model_label.pack(fill="x", pady=(2, 0))
        mrow = tk.Frame(left)
        mrow.pack(fill="x", pady=(2, 2))
        self.download_btn = tk.Button(mrow, text="Download the AI (about %d MB)" % ee.MODEL_APPROX_MB, command=self.download)
        self.download_btn.pack(side="left")
        self.remove_btn = tk.Button(mrow, text="Remove", command=self.remove_model)
        self.remove_btn.pack(side="left", padx=6)
        vrow = tk.Frame(left)
        vrow.pack(fill="x", pady=(2, 4))
        tk.Label(vrow, text="Make").pack(side="left")
        self.versions_box = ttk.Combobox(vrow, textvariable=self.versions, values=("1", "2", "3"), width=3, state="readonly")
        self.versions_box.pack(side="left", padx=4)
        tk.Label(vrow, text="version(s) to choose from").pack(side="left")
        self.go_btn = tk.Button(left, text="\u2728  Extend the picture", font=(UI, 12, "bold"), pady=5, command=self.start)
        self.go_btn.pack(fill="x", pady=(2, 2))
        self.cancel_btn = tk.Button(left, text="Cancel", command=self.stop)
        self.progress = ttk.Progressbar(left, mode="determinate", maximum=100)
        tk.Label(left, textvariable=self.status_var, anchor="w", justify="left", wraplength=290, fg="#666666").pack(fill="x", pady=(4, 0))

        right = tk.Frame(self)
        right.pack(side="left", fill="both", expand=True, padx=(6, 12), pady=12)
        self.canvas = tk.Canvas(right, highlightthickness=0, bd=0, width=560, height=380)
        self.canvas._own_bg = True
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Motion>", self._hover)
        self.info = tk.Label(right, text="", anchor="w", justify="left", wraplength=620)
        self.info.pack(fill="x", pady=(6, 0))
        self.bar = tk.Frame(right)
        self.bar.pack(fill="x", pady=(4, 0))
        self.version_buttons = tk.Frame(self.bar)
        self.version_buttons.pack(side="left")
        self.edit_btn = tk.Button(self.bar, text="\u2190 Change the edges", command=self.back_to_edit)
        self.compare_btn = tk.Button(self.bar, text="Hold to compare")
        self.compare_btn.bind("<ButtonPress-1>", lambda e: self.set_compare(True))
        self.compare_btn.bind("<ButtonRelease-1>", lambda e: self.set_compare(False))
        self.paint_btn = tk.Button(self.bar, text="Open in Paint", font=(UI, 10, "bold"), command=self.to_paint)
        self.save_btn = tk.Button(self.bar, text="Save as...", command=self.save_as)
        for b in (self.save_btn, self.paint_btn, self.compare_btn, self.edit_btn):
            b.pack(side="right", padx=(6, 0))
        self.update_controls()

    @staticmethod
    def _step(parent, number, text):
        row = tk.Frame(parent)
        row.pack(fill="x", pady=(12, 3))
        tk.Label(row, text=number, font=(UI, 10, "bold"), width=2, bg="#2563eb", fg="#ffffff").pack(side="left")
        tk.Label(row, text=text, font=(UI, 11, "bold")).pack(side="left", padx=6)
        row._keep_colors = True

    # ------------------------------------------------------------ the picture
    def use_paint(self):
        try:
            self.paint.commit_pending()
            img = self.paint.doc.merged_image()
        except Exception:                                    # noqa: BLE001
            log_error()
            self.say("Paint's picture couldn't be read.")
            return False
        self.set_source(img, Path(self.paint.doc.path).stem if getattr(self.paint.doc, "path", None) else "picture")
        return True

    def open_file(self):
        path = type(self).ask_open(self)
        if not path:
            return False
        try:
            img = self.engine.open_picture(path)
        except ee.ExtendError as exc:
            messagebox.showwarning("Extend canvas", str(exc), parent=self)
            return False
        self.set_source(img, Path(path).stem)
        return True

    def set_source(self, img, name="picture"):
        if self.busy:
            return
        self.src, self.name = img.convert("RGBA"), name
        self.results, self.sel, self.mode = [], 0, "edit"
        self.set_ext(0, 0, 0, 0)
        self.src_label.config(text="%s - %d x %d pixels" % (name, *self.src.size))
        self.say("Now choose where the picture should grow.")
        self.update_controls()
        self.draw()

    # ------------------------------------------------------------ where to grow
    def set_ext(self, left, top, right, bottom, from_spin=False):
        vals = [max(0, int(v)) for v in (left, top, right, bottom)]
        self.ext = vals
        for side, v in zip(SIDES, vals):
            if not from_spin or self.vars[side].get() != str(v):
                self.vars[side].set(str(v))
        self.results, self.sel = ([], 0) if self.mode == "edit" else (self.results, self.sel)
        self.update_info()
        self.update_controls()
        self.draw()

    def typed(self):
        try:
            vals = [int(float(self.vars[s].get() or 0)) for s in SIDES]
        except ValueError:
            vals = list(self.ext)
        self.set_ext(*vals, from_spin=True)

    def reset_ext(self):
        self.set_ext(0, 0, 0, 0)

    def pick_shape(self, ratio):
        if self.src is None:
            self.say("Pick a picture first.")
            return
        self.set_ext(*ee.ratio_extension(self.src.size, ratio, self.anchor))
        self.last_ratio = ratio

    def set_anchor(self, ax, ay):
        self.anchor = (ax, ay)
        for (x, y), b in self.anchor_buttons.items():
            b.config(text="\u25a0" if (x, y) == (ax, ay) else "\u25a1")
        ratio = getattr(self, "last_ratio", None)
        if ratio and self.src is not None and sum(self.ext):
            self.set_ext(*ee.ratio_extension(self.src.size, ratio, self.anchor))

    def grow_all(self, fraction):
        if self.src is None:
            self.say("Pick a picture first.")
            return
        self.set_ext(*ee.grow_all(self.src.size, fraction))

    def update_info(self):
        if self.src is None:
            self.info.config(text="")
            return
        w, h = self.src.size
        l, t, r, b = self.ext
        if not sum(self.ext):
            self.info.config(text="%d x %d pixels. Drag an edge outward to make room." % (w, h))
            return
        passes = len(ee.plan_steps(self.src.size, self.ext))
        text = "New size: %d x %d pixels (was %d x %d)." % (w + l + r, h + t + b, w, h)
        try:
            ee.check_extension(self.src.size, self.ext)
        except ee.ExtendError as exc:
            text = str(exc)
        if passes > 1:
            text += "  It is done in %d steps, so it takes longer." % passes
        self.info.config(text=text)

    # ------------------------------------------------------------ the AI
    def refresh_model(self):
        ready = self.engine.installed()
        problem = self.engine.runtime_problem()
        if self.method.get() == "quick":
            self.model_var.set("The quick version needs nothing to download. It mirrors and softens the edge of your picture.")
        elif problem:
            self.model_var.set(problem)
        elif ready:
            self.model_var.set("The AI is on this PC (runs here, nothing is uploaded). It continues what's in the picture; it can't invent new objects.")
        else:
            self.model_var.set("The AI is downloaded once (about %d MB) and then runs on this PC. Nothing is uploaded." % ee.MODEL_APPROX_MB)
        self.download_btn.config(state="normal" if (not ready and not problem and not self.busy) else "disabled")
        self.remove_btn.config(state="normal" if (ready and not self.busy) else "disabled")
        self.download_btn.pack_forget() if ready else self.download_btn.pack(side="left")
        self.remove_btn.pack_forget() if not ready else self.remove_btn.pack(side="left", padx=6)

    def download(self):
        if self.busy:
            return
        self.busy = True
        self.cancel.clear()
        self.update_controls()
        self.say("Downloading the AI...")
        self.progress_start()

        def work():
            try:
                self.engine.install_model(progress=lambda d, t: self.q.put(("dl", d, t)), cancel=self.cancel)
                self.q.put(("dl_done", None))
            except Cancelled:
                self.q.put(("cancelled", None))
            except ee.ExtendError as exc:
                self.q.put(("error", str(exc)))
            except Exception as exc:                          # noqa: BLE001
                log_error()
                self.q.put(("error", "Something went wrong while downloading (%s)." % exc.__class__.__name__))
        threading.Thread(target=work, daemon=True).start()

    def remove_model(self):
        if self.engine.remove_model():
            self.say("The AI was removed from this PC.")
        self.refresh_model()

    def profile_key(self):
        """"auto", "photo" or "anime": the picture type that is chosen."""
        want = self.profile.get()
        return next((k for k in ee.PROFILE_ORDER if ee.PROFILES[k]["label"] == want or k == want), "auto")

    def set_profile(self, key):
        key = key if key in ee.PROFILES else "auto"
        self.profile.set(ee.PROFILES[key]["label"])
        self.profile_changed()

    def profile_changed(self):
        self.profile_note.set(ee.PROFILES[self.profile_key()]["note"])

    # ------------------------------------------------------------ making it
    def start(self):
        if self.busy:
            return False
        if self.src is None:
            self.say("Pick a picture first.")
            return False
        try:
            ee.check_extension(self.src.size, self.ext)
        except ee.ExtendError as exc:
            self.say(str(exc))
            return False
        mode = self.method.get()
        if mode == "ai":
            problem = self.engine.runtime_problem()
            if problem:
                self.say(problem)
                return False
            if not self.engine.installed():
                self.say("The AI isn't on this PC yet: press \"Download the AI\", or switch to Quick.")
                return False
        try:
            count = max(1, min(3, int(self.versions.get())))
        except ValueError:
            count = 1
        self.busy = True
        self.cancel.clear()
        self.mode = "result"
        self.results, self.sel = [], 0
        src, ext = self.src.copy(), list(self.ext)
        profile = self.profile_key()
        self.update_controls()
        self.progress_start()
        self.say("The AI is imagining the new edges..." if mode == "ai" else "Extending...")

        def work():
            try:
                session = self.engine.load_session() if mode == "ai" else None
                made = []
                for v in range(count):
                    if self.cancel.is_set():
                        raise Cancelled()
                    out = self.engine.extend(src, ext, mode=mode, session=session, variant=v, profile=profile,
                                             progress=lambda i, n, v=v: self.q.put(("p", (v * n + i) / float(count * n))), cancel=self.cancel)
                    if not any(not self.engine.differs(out, m, 0.5) for m in made):          # a version that looks like one we have is no new choice
                        made.append(out)
                    self.q.put(("version", out if made and made[-1] is out else None))
                self.q.put(("done", len(made), count))
            except Cancelled:
                self.q.put(("cancelled", None))
            except ee.ExtendError as exc:
                self.q.put(("error", str(exc)))
            except MemoryError:
                self.q.put(("error", "That picture is too big for this PC's memory. Grow it less."))
            except Exception as exc:                          # noqa: BLE001
                log_error()
                self.q.put(("error", "Something went wrong (%s)." % exc.__class__.__name__))
        threading.Thread(target=work, daemon=True).start()
        return True

    def stop(self):
        self.cancel.set()
        self.say("Stopping...")

    def _poll(self):
        if not self.alive:
            return
        try:
            while True:
                item = self.q.get_nowait()
                self.handle(item)
        except queue.Empty:
            pass
        try:
            self.after(100, self._poll)
        except tk.TclError:
            pass

    def handle(self, item):
        kind = item[0]
        if kind == "dl":
            done, total = item[1], item[2]
            if total:
                self.progress["value"] = 100.0 * done / total
                self.say("Downloading the AI... %d of %d MB" % (done // 1_000_000, total // 1_000_000))
            else:
                self.say("Downloading the AI... %d MB" % (done // 1_000_000))
        elif kind == "dl_done":
            self.busy = False
            self.progress_stop()
            self.say("The AI is ready.")
            self.refresh_model()
            self.update_controls()
        elif kind == "p":
            self.progress["value"] = 100.0 * item[1]
        elif kind == "version":
            if item[1] is not None:
                self.results.append(item[1])
                self.sel = len(self.results) - 1
                self.rebuild_versions()
                self.draw()
        elif kind == "done":
            self.busy = False
            self.progress_stop()
            made, asked = item[1], item[2]
            note = "" if made == asked else "  (%d of the %d versions looked the same, so there are %d.)" % (asked - made, asked, made)
            self.say("Done. Press and hold \"Hold to compare\" to see what is new." + note)
            self.update_controls()
            self.draw()
        elif kind == "cancelled":
            self.busy = False
            self.progress_stop()
            self.say("Stopped.")
            if not self.results:
                self.mode = "edit"
            self.refresh_model()
            self.update_controls()
            self.draw()
        elif kind == "error":
            self.busy = False
            self.progress_stop()
            self.say(item[1])
            if not self.results:
                self.mode = "edit"
            self.refresh_model()
            self.update_controls()
            self.draw()

    # ------------------------------------------------------------ results
    def current(self):
        return self.results[self.sel] if 0 <= self.sel < len(self.results) else None

    def rebuild_versions(self):
        for w in self.version_buttons.winfo_children():
            w.destroy()
        if len(self.results) > 1 or self.busy:
            tk.Label(self.version_buttons, text="Versions:").pack(side="left")
        for i in range(len(self.results)):
            tk.Button(self.version_buttons, text=str(i + 1), width=3, relief="sunken" if i == self.sel else "raised",
                      command=lambda k=i: self.pick_version(k)).pack(side="left", padx=2)

    def pick_version(self, i):
        self.sel = i
        self.rebuild_versions()
        self.draw()

    def back_to_edit(self):
        if self.busy:
            return
        self.mode = "edit"
        self.update_controls()
        self.draw()

    def set_compare(self, on):
        self.compare = on
        self.draw()

    def to_paint(self):
        img = self.current()
        if img is None:
            return False
        try:
            doc = pe.PaintDocument(img.width, img.height, None)
            doc.layers[0].image = img.copy()
            doc.touch()
            ok = self.paint.add_project(doc)
        except Exception:                                    # noqa: BLE001
            log_error()
            self.say("Paint couldn't take the picture.")
            return False
        if ok:
            self.paint.show_mode(self.paint.paint_frame)
            self.paint.say("Extended picture: %d x %d." % img.size)
        return bool(ok)

    def save_as(self):
        img = self.current()
        if img is None:
            return False
        path = type(self).ask_save(self, "%s extended.png" % (self.name or "picture"))
        if not path:
            return False
        try:
            out = img if Path(path).suffix.lower() not in (".jpg", ".jpeg") else img.convert("RGB")
            out.save(path, quality=95)
        except Exception as exc:                             # noqa: BLE001
            messagebox.showwarning("Extend canvas", "Couldn't save the picture (%s)." % exc.__class__.__name__, parent=self)
            return False
        self.say("Saved %s." % Path(path).name)
        return True

    # ------------------------------------------------------------ small helpers
    def say(self, text):
        self.status_var.set(text)

    def progress_start(self):
        self.progress["value"] = 0
        self.progress.pack(fill="x", pady=(4, 0), after=self.go_btn)
        self.cancel_btn.pack(fill="x", pady=(4, 0), after=self.progress)
        self.after(50, self.show_bottom)

    def progress_stop(self):
        self.progress.pack_forget()
        self.cancel_btn.pack_forget()

    def update_controls(self):
        idle = not self.busy
        ok = self.src is not None and sum(self.ext) > 0
        self.go_btn.config(state="normal" if (idle and ok) else "disabled", text="\u2728  Extend the picture" if not self.results or self.mode == "edit" else "\u2728  Try again")
        for b in (self.use_btn, self.open_btn, *self.shape_buttons):
            b.config(state="normal" if idle else "disabled")
        for sp in self.spins.values():
            sp.config(state="normal" if idle else "disabled")
        have = self.current() is not None and self.mode == "result"
        for b in (self.save_btn, self.paint_btn, self.compare_btn):
            b.config(state="normal" if have and idle else "disabled")
        if self.mode == "result" and idle:
            self.edit_btn.config(state="normal")
        else:
            self.edit_btn.config(state="disabled")
        self.rebuild_versions()
        try:
            self.versions_box.config(state="readonly" if idle else "disabled")
        except tk.TclError:
            pass

    # ------------------------------------------------------------ the preview
    def _layout(self, extra=None):
        """Where the picture and the new canvas are on screen: sets self._scale and self._origin (where the picture's top left is)."""
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w < 50 or h < 50:
            w, h = 560, 380
        ow, oh = self.src.size
        l, t, r, b = self.ext
        if extra is not None:                      # while dragging: the scale stays what it was when the drag began
            s = extra
        else:
            room_x, room_y = max(l, r, ow * 0.3), max(t, b, oh * 0.3)
            if self.mode == "result":
                room_x, room_y = max(l, r), max(t, b)
            s = min((w - 40) / float(ow + 2 * room_x), (h - 40) / float(oh + 2 * room_y))
            if self.mode == "result":
                s = min((w - 24) / float(ow + l + r), (h - 24) / float(oh + t + b))
        self._scale = max(0.01, s)
        if self.mode == "result":
            nw, nh = ow + l + r, oh + t + b
            self._origin = ((w - nw * s) / 2 + l * s, (h - nh * s) / 2 + t * s)
        else:
            self._origin = ((w - ow * s) / 2, (h - oh * s) / 2)
        return w, h

    def draw(self):
        c = self.canvas
        try:
            c.delete("all")
        except tk.TclError:
            return
        w, h = self.canvas.winfo_width() or 560, self.canvas.winfo_height() or 380
        c.configure(bg="#1b1f27")
        if self.src is None:
            c.create_text(w / 2, h / 2, text="Pick a picture on the left,\nthen drag its edges outward\nto choose where it should grow.", fill="#9aa4b2", font=(UI, -16), justify="center")
            return
        self._layout(self._drag["scale"] if self._drag else None)
        s, (ox, oy) = self._scale, self._origin
        ow, oh = self.src.size
        l, t, r, b = self.ext
        x0, y0, x1, y1 = ox - l * s, oy - t * s, ox + (ow + r) * s, oy + (oh + b) * s
        self._checker(c, x0, y0, x1, y1)
        shown = self.current() if (self.mode == "result" and not self.compare) else None
        if shown is not None:
            self._put(shown, x0, y0, x1 - x0, y1 - y0)
        else:
            self._put(self.src, ox, oy, ow * s, oh * s)
        if self.mode == "edit" or self.compare:
            c.create_rectangle(x0, y0, x1, y1, outline="#38bdf8", width=2, dash=(6, 4))
            c.create_rectangle(ox, oy, ox + ow * s, oy + oh * s, outline="#ffffff", width=1)
        else:
            c.create_rectangle(ox, oy, ox + ow * s, oy + oh * s, outline="#ffffff", width=1, dash=(3, 3))
        if self.mode == "edit":
            for name, (hx, hy) in self._handles().items():
                c.create_rectangle(hx - HANDLE, hy - HANDLE, hx + HANDLE, hy + HANDLE, fill="#38bdf8", outline="#0c4a6e", width=2)
        if self.busy and self.mode == "result":
            c.create_text((x0 + x1) / 2, (y0 + y1) / 2, text="Imagining...", fill="#ffffff", font=(UI, -22, "bold"))
        if self.compare and shown is None and self.mode == "result":
            c.create_text(x0 + 8, y0 + 8, anchor="nw", text="Your original (the AI's part is hidden)", fill="#ffffff", font=(UI, -12, "bold"))

    def _checker(self, c, x0, y0, x1, y1):
        size = 12
        y = y0
        row = 0
        while y < y1:
            x, col = x0, 0
            while x < x1:
                c.create_rectangle(x, y, min(x + size, x1), min(y + size, y1), fill="#3a404b" if (row + col) % 2 else "#2c313a", outline="")
                x += size
                col += 1
            y += size
            row += 1

    def _put(self, img, x, y, w, h):
        w, h = max(1, int(w)), max(1, int(h))
        small = img.resize((w, h), Image.BILINEAR if w * h > 400 * 400 else Image.LANCZOS)
        self._photo = ImageTk.PhotoImage(small)
        self.canvas.create_image(x, y, anchor="nw", image=self._photo)

    def _handles(self):
        s, (ox, oy) = self._scale, self._origin
        ow, oh = self.src.size
        l, t, r, b = self.ext
        x0, y0, x1, y1 = ox - l * s, oy - t * s, ox + (ow + r) * s, oy + (oh + b) * s
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        return {"left": (x0, my), "right": (x1, my), "top": (mx, y0), "bottom": (mx, y1),
                "topleft": (x0, y0), "topright": (x1, y0), "bottomleft": (x0, y1), "bottomright": (x1, y1)}

    def _hit(self, x, y):
        if self.src is None or self.mode != "edit" or self.busy:
            return None
        self._layout(self._drag["scale"] if self._drag else None)
        for name, (hx, hy) in self._handles().items():
            if abs(x - hx) <= HANDLE + 4 and abs(y - hy) <= HANDLE + 4:
                return name
        return None

    CURSORS = {"left": "sb_h_double_arrow", "right": "sb_h_double_arrow", "top": "sb_v_double_arrow", "bottom": "sb_v_double_arrow",
               "topleft": "size_nw_se", "bottomright": "size_nw_se", "topright": "size_ne_sw", "bottomleft": "size_ne_sw"}

    def _hover(self, e):
        name = self._hit(e.x, e.y)
        try:
            self.canvas.config(cursor=self.CURSORS.get(name, ""))
        except tk.TclError:
            pass

    def _press(self, e):
        name = self._hit(e.x, e.y)
        if name is None:
            return
        self._drag = {"name": name, "scale": self._scale, "origin": self._origin, "start": list(self.ext)}

    def _motion(self, e):
        d = self._drag
        if not d or self.src is None:
            return
        s, (ox, oy) = d["scale"], d["origin"]
        ow, oh = self.src.size
        ext = list(self.ext)
        name = d["name"]
        shift = bool(e.state & 0x1)
        if "left" in name:
            ext[0] = max(0, round((ox - e.x) / s))
            if shift:
                ext[2] = ext[0]
        if "right" in name:
            ext[2] = max(0, round((e.x - (ox + ow * s)) / s))
            if shift:
                ext[0] = ext[2]
        if "top" in name:
            ext[1] = max(0, round((oy - e.y) / s))
            if shift:
                ext[3] = ext[1]
        if "bottom" in name:
            ext[3] = max(0, round((e.y - (oy + oh * s)) / s))
            if shift:
                ext[1] = ext[3]
        # the new canvas can't get bigger than the allowed size
        while ow + ext[0] + ext[2] > ee.MAX_SIDE:
            ext[0 if ext[0] >= ext[2] else 2] -= 1
        while oh + ext[1] + ext[3] > ee.MAX_SIDE:
            ext[1 if ext[1] >= ext[3] else 3] -= 1
        self.set_ext(*ext)

    def _release(self, _e):
        if self._drag:
            self._drag = None
            self.draw()

    def apply_theme(self, pal):
        self.draw()

    def destroy(self):
        self.alive = False
        self.cancel.set()
        super().destroy()
