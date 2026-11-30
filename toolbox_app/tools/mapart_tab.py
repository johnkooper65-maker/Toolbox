"""The "Map art" tab of the Minecraft tools: turn a picture into a Minecraft map art build."""
import queue
import threading
import tkinter as tk

from toolbox_app import dpi
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from toolbox_app import mapart as M
from toolbox_app.core import load_config, open_folder, save_config

PREVIEW_W, PREVIEW_H = 400, 400
FITS = {"Stretch to fill": "stretch", "Keep the shape (add a border)": "fit", "Crop to fill": "crop"}
BORDERS = {"White border": (255, 255, 255), "Black border": (0, 0, 0)}
FORMATS = {"Structure (.nbt)": "nbt", "WorldEdit schematic (.schem)": "schem"}
IMAGE_TYPES = [("Pictures", "*.png *.jpg *.jpeg *.jfif *.webp *.bmp *.gif *.tif *.tiff"), ("All files", "*.*")]
MAX_SOURCE_PX = 4096


class ColourDialog:
    """A checklist of the map colours (with the block each one is built from)."""

    def __init__(self, parent, selected, apply_theme):
        self.result = None
        dlg = self.dlg = tk.Toplevel(parent)
        dlg.title("Choose the colours (blocks) to use")
        dlg.transient(parent)
        dlg.geometry(f"{dpi.px(430)}x{dpi.px(560)}")
        tk.Label(dlg, text="Tick the blocks you are willing to build with.", anchor="w").pack(
            fill="x", padx=12, pady=(10, 4))
        row = tk.Frame(dlg)
        row.pack(fill="x", padx=12)
        self.vars = {}
        for text, ids in (("All", M.ALL_IDS), ("Survival-friendly", M.PRESETS[M.DEFAULT_PRESET]), ("None", [])):
            tk.Button(row, text=text, command=lambda i=ids: self.set_all(i)).pack(side="left", padx=(0, 6))
        from toolbox_app.scroll import ScrollFrame
        sf = ScrollFrame(dlg)
        sf.pack(fill="both", expand=True, padx=12, pady=8)
        for base, name, rgb, block, _ in M.BASE_COLORS:
            var = tk.BooleanVar(value=base in selected)
            self.vars[base] = var
            line = tk.Frame(sf.inner)
            line.pack(fill="x")
            tk.Label(line, text="  ", bg="#%02x%02x%02x" % rgb, width=3).pack(side="left", padx=(0, 6))
            tk.Checkbutton(line, text=f"{name}  —  {block.replace('_', ' ')}", variable=var,
                           anchor="w").pack(side="left", fill="x")
        foot = tk.Frame(dlg)
        foot.pack(fill="x", padx=12, pady=(0, 10))
        tk.Button(foot, text="OK", width=10, font=("Segoe UI", 10, "bold"), command=self.ok).pack(side="right")
        tk.Button(foot, text="Cancel", width=10, command=dlg.destroy).pack(side="right", padx=8)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        apply_theme(dlg)
        try:
            dlg.grab_set()
        except tk.TclError:
            pass
        dlg.wait_window()

    def set_all(self, ids):
        for base, var in self.vars.items():
            var.set(base in ids)

    def ok(self):
        chosen = [b for b, v in self.vars.items() if v.get()]
        if not chosen:
            messagebox.showinfo("Colours", "Tick at least one block.", parent=self.dlg)
            return
        self.result = chosen
        self.dlg.destroy()


class MapArtTab(tk.Frame):
    def __init__(self, parent, apply_theme=None):
        super().__init__(parent)
        self.apply_theme = apply_theme or (lambda w: None)
        self.q = queue.Queue()
        self.alive = True
        self.src = None                  # the picture (PIL image)
        self.src_name = ""
        self.art = None                  # the last conversion
        self.gen = 0                     # bumped on every request; older answers are dropped
        self._after = None
        self._photo = None
        self.ids = list(M.PRESETS[M.DEFAULT_PRESET])
        self.busy = False

        top = tk.Frame(self)
        top.pack(fill="x", padx=10, pady=(10, 4))
        tk.Button(top, text="Choose picture…", font=("Segoe UI", 10, "bold"),
                  command=self.choose_picture).pack(side="left")
        self.name_lbl = tk.Label(top, text="Pick a picture to turn into map art.", anchor="w", fg="#666666")
        self.name_lbl.pack(side="left", padx=10)

        mid = tk.Frame(self)
        mid.pack(fill="both", expand=True, padx=10)
        left = tk.Frame(mid)
        left.pack(side="left", fill="y", anchor="n")
        right = tk.Frame(mid)
        right.pack(side="left", fill="both", expand=True, padx=(14, 0), anchor="n")

        # ---- options
        row = tk.Frame(left)
        row.pack(fill="x", pady=(2, 0))
        tk.Label(row, text="Size:").pack(side="left")
        self.w_var, self.h_var = tk.StringVar(value="1"), tk.StringVar(value="1")
        tk.Spinbox(row, from_=1, to=10, width=3, textvariable=self.w_var, command=self.changed).pack(side="left", padx=4)
        tk.Label(row, text="×").pack(side="left")
        tk.Spinbox(row, from_=1, to=10, width=3, textvariable=self.h_var, command=self.changed).pack(side="left", padx=4)
        tk.Label(row, text="maps").pack(side="left")
        for v in (self.w_var, self.h_var):
            v.trace_add("write", lambda *a: self.changed())
        self.size_lbl = tk.Label(left, text="", anchor="w", fg="#666666")
        self.size_lbl.pack(fill="x")

        self.fit_var = tk.StringVar(value=list(FITS)[0])
        self._combo(left, "Picture:", self.fit_var, list(FITS), 26)
        self.border_var = tk.StringVar(value=list(BORDERS)[0])
        self._combo(left, "Border:", self.border_var, list(BORDERS), 16)

        self.stair_var = tk.BooleanVar(value=False)
        tk.Radiobutton(left, text="Flat (2D): one block high, easiest to build", variable=self.stair_var,
                       value=False, anchor="w", command=self.changed).pack(fill="x", pady=(8, 0))
        tk.Radiobutton(left, text="Staircase (3D): more colours, goes up and down", variable=self.stair_var,
                       value=True, anchor="w", command=self.changed).pack(fill="x")
        hrow = tk.Frame(left)
        hrow.pack(fill="x")
        tk.Label(hrow, text="Tallest column (blocks):").pack(side="left", padx=(22, 4))
        self.maxh_var = tk.StringVar(value="128")
        tk.Spinbox(hrow, from_=10, to=300, width=5, textvariable=self.maxh_var, command=self.changed).pack(side="left")
        self.maxh_var.trace_add("write", lambda *a: self.changed())

        self.dither_var = tk.BooleanVar(value=True)
        tk.Checkbutton(left, text="Smooth colours (dithering)", variable=self.dither_var, anchor="w",
                       command=self.changed).pack(fill="x", pady=(6, 0))

        self.preset_var = tk.StringVar(value=M.DEFAULT_PRESET)
        self._combo(left, "Blocks:", self.preset_var, list(M.PRESETS) + ["Custom"], 30, self.pick_preset)
        tk.Button(left, text="Choose blocks…", command=self.choose_colours).pack(anchor="w", pady=(2, 0))

        self.adjust = {}
        for key, label in (("brightness", "Brightness"), ("contrast", "Contrast"), ("saturation", "Colour")):
            r = tk.Frame(left)
            r.pack(fill="x", pady=(6 if key == "brightness" else 0, 0))
            tk.Label(r, text=label, width=10, anchor="w").pack(side="left")
            sc = tk.Scale(r, from_=50, to=150, orient="horizontal", showvalue=False, length=140,
                          command=lambda v: self.changed())
            sc.set(100)
            sc.pack(side="left")
            tk.Button(r, text="Reset", font=("Segoe UI", 8), command=lambda s=sc: s.set(100)).pack(side="left", padx=4)
            self.adjust[key] = sc

        # ---- preview
        self.preview = tk.Label(right, text="No picture yet", width=50, height=18, anchor="center")
        self.preview.pack(anchor="n")
        self.info = tk.Label(right, text="", anchor="w", justify="left", fg="#666666", wraplength=PREVIEW_W)
        self.info.pack(fill="x", pady=(6, 0))

        # ---- save
        bottom = tk.Frame(self)
        bottom.pack(fill="x", padx=10, pady=(10, 4))
        self.fmt_var = tk.StringVar(value=list(FORMATS)[0])
        self.save_btn = tk.Button(bottom, text="Save build file…", font=("Segoe UI", 10, "bold"),
                                  command=self.save_build, state="disabled")
        self.save_btn.pack(side="left")
        ttk.Combobox(bottom, state="readonly", width=26, textvariable=self.fmt_var, values=list(FORMATS)).pack(
            side="left", padx=6)
        self.split_var = tk.BooleanVar(value=False)
        tk.Checkbutton(bottom, text="One file per map", variable=self.split_var).pack(side="left", padx=(4, 0))
        row2 = tk.Frame(self)
        row2.pack(fill="x", padx=10, pady=(0, 4))
        self.png_btn = tk.Button(row2, text="Save preview picture…", command=self.save_png, state="disabled")
        self.png_btn.pack(side="left")
        self.mat_btn = tk.Button(row2, text="Materials list…", command=self.show_materials, state="disabled")
        self.mat_btn.pack(side="left", padx=6)
        self.status = tk.Label(self, text="", anchor="w", wraplength=760, justify="left")
        self.status.pack(fill="x", padx=12, pady=(2, 2))
        self._status_fg = self.status.cget("fg")
        tk.Label(self, anchor="w", justify="left", fg="#666666", wraplength=760, text=(
            "For Minecraft Java 1.20.1 or newer. Build it where the ground is flat; maps read the block colours from "
            "above. Load the .schem with WorldEdit (//schem load) or Litematica, and the .nbt with Litematica or a "
            "structure block. A map made from this picture needs an empty map for each 128 × 128 area.")
                 ).pack(fill="x", padx=12, pady=(0, 10))
        self.update_size_label()
        self.bind("<Destroy>", self._on_destroy)
        self._poll_id = self.after(100, self._poll)

    # ------------------------------------------------------------------ small helpers
    def _combo(self, parent, label, var, values, width, command=None):
        r = tk.Frame(parent)
        r.pack(fill="x", pady=(6, 0))
        tk.Label(r, text=label, width=8, anchor="w").pack(side="left")
        cb = ttk.Combobox(r, state="readonly", textvariable=var, values=values, width=width)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: (command() if command else None, self.changed()))
        return cb

    def _on_destroy(self, event):
        if event.widget is self:
            self.alive = False
            self.gen += 1

    def maps(self):
        def val(v):
            try:
                return max(1, min(10, int(v.get())))
            except ValueError:
                return 1
        return val(self.w_var), val(self.h_var)

    def update_size_label(self):
        w, h = self.maps()
        self.size_lbl.config(text=f"= {w * 128} × {h * 128} blocks, {w * h} map{'s' if w * h != 1 else ''}")

    def set_status(self, text, error=False):
        self.status.config(text=text, fg="#c0392b" if error else self._status_fg)

    # ------------------------------------------------------------------ picking things
    def choose_picture(self):
        start = load_config().get("mapart_dir")
        path = filedialog.askopenfilename(parent=self.winfo_toplevel(), title="Choose a picture",
                                          filetypes=IMAGE_TYPES, initialdir=start if start and Path(start).exists() else None)
        if path:
            self.load_picture(path)

    def load_picture(self, path):
        from PIL import Image
        try:
            with Image.open(path) as im:
                im.load()
                img = im.copy()
        except Exception as e:  # noqa: BLE001
            self.set_status(f"Couldn't open that picture: {e}", True)
            return False
        if max(img.size) > MAX_SOURCE_PX:
            scale = MAX_SOURCE_PX / max(img.size)
            img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))))
        self.src, self.src_name = img, Path(path).stem
        save_config({"mapart_dir": str(Path(path).parent)})
        self.name_lbl.config(text=f"{Path(path).name}  ({img.width} × {img.height})")
        self.set_status("")
        # suggest a map layout that fits the picture's shape
        if self.w_var.get() == "1" and self.h_var.get() == "1" and img.width != img.height:
            ratio = img.width / img.height
            if ratio >= 1:
                self.w_var.set(str(min(10, max(1, round(ratio)))))
            else:
                self.h_var.set(str(min(10, max(1, round(1 / ratio)))))
        self.changed(now=True)
        return True

    def pick_preset(self):
        name = self.preset_var.get()
        if name in M.PRESETS:
            self.ids = list(M.PRESETS[name])

    def choose_colours(self):
        dlg = ColourDialog(self.winfo_toplevel(), set(self.ids), self.apply_theme)
        if dlg.result:
            self.ids = dlg.result
            self.preset_var.set("Custom")
            self.changed()

    # ------------------------------------------------------------------ converting
    def changed(self, now=False):
        self.update_size_label()
        if self.src is None or not self.alive:
            return
        if self._after:
            try:
                self.after_cancel(self._after)
            except tk.TclError:
                pass
        self._after = self.after(10 if now else 350, self.convert)

    def convert(self):
        self._after = None
        if self.src is None or not self.alive:
            return
        self.gen += 1
        gen = self.gen
        w, h = self.maps()
        try:
            max_h = max(10, min(300, int(self.maxh_var.get())))
        except ValueError:
            max_h = 128
        params = dict(src=self.src, w=w, h=h, fit=FITS[self.fit_var.get()], border=BORDERS[self.border_var.get()],
                      stair=bool(self.stair_var.get()), dither=bool(self.dither_var.get()), ids=list(self.ids),
                      max_h=max_h, adj={k: s.get() / 100 for k, s in self.adjust.items()})
        self.set_status("Converting…")
        threading.Thread(target=self._worker, args=(gen, params), daemon=True).start()

    def _worker(self, gen, p):
        try:
            prep = M.prepare_image(p["src"], p["w"], p["h"], p["fit"], p["border"], p["adj"]["brightness"],
                                   p["adj"]["contrast"], p["adj"]["saturation"])
            art = M.convert(prep, p["ids"], p["stair"], p["dither"], p["max_h"] if p["stair"] else None)
            self.q.put(("done", gen, art, art.preview()))
        except Exception as e:  # noqa: BLE001
            self.q.put(("error", gen, str(e)))

    def _poll(self):
        if not self.alive:
            return
        try:
            while True:
                msg = self.q.get_nowait()
                self.handle(msg)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        self._poll_id = self.after(100, self._poll)

    def handle(self, msg):
        kind = msg[0]
        if kind == "done" and msg[1] == self.gen:
            self.show_result(msg[2], msg[3])
        elif kind == "error" and msg[1] == self.gen:
            self.set_status(msg[2], True)
        elif kind == "saved":
            self.busy = False
            self.save_btn.config(state="normal")
            files = msg[1]
            self.set_status(f"Saved {len(files)} file{'s' if len(files) != 1 else ''}: "
                            + ", ".join(p.name for p in files[:3]) + (" …" if len(files) > 3 else ""))
            if files:
                open_folder(files[0].parent)
        elif kind == "save_error":
            self.busy = False
            self.save_btn.config(state="normal")
            self.set_status(f"Saving failed: {msg[1]}", True)

    def show_result(self, art, preview):
        from PIL import Image, ImageTk
        self.art = art
        scale = min(PREVIEW_W / preview.width, PREVIEW_H / preview.height)
        size = (max(1, round(preview.width * scale)), max(1, round(preview.height * scale)))
        resample = getattr(Image, "Resampling", Image)
        shown = preview.resize(size, resample.NEAREST if scale >= 1 else resample.BOX)
        self._photo = ImageTk.PhotoImage(shown)
        self.preview.config(image=self._photo, text="", width=size[0], height=size[1])
        mats = art.materials()
        top = sorted(mats.items(), key=lambda kv: -kv[1])[:3]
        w, h = art.width // M.MAP_SIZE, art.height // M.MAP_SIZE
        self.info.config(text=(f"{w} × {h} map{'s' if w * h != 1 else ''}  •  {sum(mats.values()):,} blocks"
                               f"  •  {len({art.palette[i][0] for i in set(art.indices)})} different blocks"
                               + (f"  •  up to {art.max_height()} high" if art.staircase else "")
                               + "\nMost used: " + ", ".join(f"{n.replace('_', ' ')} ({c:,})" for n, c in top)))
        for b in (self.save_btn, self.png_btn, self.mat_btn):
            b.config(state="normal")
        self.set_status("")

    # ------------------------------------------------------------------ saving
    def _default_name(self):
        return (self.src_name or "map_art") + "_mapart"

    def save_build(self):
        if self.art is None or self.busy:
            return
        fmt = FORMATS[self.fmt_var.get()]
        split = bool(self.split_var.get()) and (self.art.width > 128 or self.art.height > 128)
        start = load_config().get("mapart_dir")
        path = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(), title="Save the build file", defaultextension="." + ("nbt" if fmt == "nbt" else "schem"),
            initialfile=self._default_name() + ("." + ("nbt" if fmt == "nbt" else "schem")),
            initialdir=start if start and Path(start).exists() else None,
            filetypes=[("Minecraft build", "*." + ("nbt" if fmt == "nbt" else "schem"))])
        if not path:
            return
        base = Path(path).with_suffix("")
        save_config({"mapart_dir": str(base.parent)})
        self.busy = True
        self.save_btn.config(state="disabled")
        self.set_status("Saving… (big pictures take a little while)")
        art = self.art

        def work():
            try:
                self.q.put(("saved", M.save_build(art, base, fmt, split)))
            except Exception as e:  # noqa: BLE001
                self.q.put(("save_error", str(e)))
        threading.Thread(target=work, daemon=True).start()

    def save_png(self):
        if self.art is None:
            return
        path = filedialog.asksaveasfilename(parent=self.winfo_toplevel(), title="Save the preview picture",
                                            defaultextension=".png", initialfile=self._default_name() + ".png",
                                            filetypes=[("PNG picture", "*.png")])
        if path:
            try:
                self.art.preview().save(path)
                self.set_status(f"Saved {Path(path).name}")
            except OSError as e:
                self.set_status(f"Saving failed: {e}", True)

    def show_materials(self):
        if self.art is None:
            return
        text = M.materials_text(self.art)
        dlg = tk.Toplevel(self.winfo_toplevel())
        dlg.title("Materials")
        dlg.transient(self.winfo_toplevel())
        box = scrolledtext.ScrolledText(dlg, width=70, height=26, font=("Consolas", 10))
        box.pack(fill="both", expand=True, padx=10, pady=(10, 4))
        box.insert("1.0", text)
        box.config(state="disabled")
        row = tk.Frame(dlg)
        row.pack(fill="x", padx=10, pady=(0, 10))

        def save():
            path = filedialog.asksaveasfilename(parent=dlg, title="Save the materials list", defaultextension=".txt",
                                                initialfile=self._default_name() + "_materials.txt",
                                                filetypes=[("Text file", "*.txt")])
            if path:
                Path(path).write_text(text, encoding="utf-8")

        tk.Button(row, text="Save as .txt…", command=save).pack(side="left")
        tk.Button(row, text="Close", width=10, command=dlg.destroy).pack(side="right")
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        self.apply_theme(dlg)
