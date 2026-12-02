"""Collage maker: put several pictures on one canvas. Pick a layout (grid, one row, one column, one big picture), set the
spacing, the corners, a border and the background, look at the result as you change things, then save it as PNG or JPEG
or send it to Paint. The pictures themselves are not changed."""
import itertools
import threading
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

from PIL import ImageTk

from toolbox_app import collage_engine as ce
from toolbox_app import core, resizer
from toolbox_app.core import BaseTool, load_config, log_error, open_folder, save_config

SETTINGS_KEY = "collage"
PREVIEW_W, PREVIEW_H = 560, 380
THUMB_SIDE = 700


def _card(parent, expand=False):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="both" if expand else "x", expand=expand, padx=10, pady=(10, 0))
    inner = tk.Frame(card)
    inner.pack(fill="both" if expand else "x", expand=expand, padx=14, pady=12)
    return inner


class CollageTool(BaseTool):
    TITLE = "Collage maker"
    # replaced in tests so no window opens
    ask_files = staticmethod(lambda **kw: filedialog.askopenfilenames(**kw))
    ask_folder = staticmethod(lambda **kw: filedialog.askdirectory(**kw))
    ask_save = staticmethod(lambda **kw: filedialog.asksaveasfilename(**kw))
    ask_color = staticmethod(lambda **kw: colorchooser.askcolor(**kw))

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg = cfg if isinstance(cfg, dict) else {}
        d = ce.DEFAULTS
        self.items = []                              # {"id", "path"} in collage order
        self._ids = itertools.count(1)
        self.thumbs = {}                             # path -> small RGBA picture for the preview
        self.last_saved = None
        self.busy = False
        self._token = 0
        self._photo = None
        self._after = None
        self.bg = cfg.get("background") if self._is_color(cfg.get("background")) else d["background"]
        self.border_color = cfg.get("border_color") if self._is_color(cfg.get("border_color")) else d["border_color"]
        body = self.body

        def get(k):
            return cfg.get(k, d[k])

        top = _card(body)
        tk.Label(top, text="Put several pictures on one canvas. The pictures themselves are not changed.", anchor="w").pack(fill="x")
        bar = tk.Frame(top)
        bar.pack(fill="x", pady=(8, 0))
        tk.Button(bar, text="Add pictures...", command=self.add_files).pack(side="left")
        tk.Button(bar, text="Add folder...", command=self.add_folder).pack(side="left", padx=6)
        tk.Button(bar, text="Clear", command=self.clear).pack(side="right")
        tk.Button(bar, text="Remove selected", command=self.remove_selected).pack(side="right", padx=6)
        self.down_btn = tk.Button(bar, text="Move down", command=lambda: self.move(1))
        self.down_btn.pack(side="right")
        self.up_btn = tk.Button(bar, text="Move up", command=lambda: self.move(-1))
        self.up_btn.pack(side="right", padx=6)
        box = tk.Frame(top)
        box.pack(fill="x", pady=(8, 0))
        self.tree = ttk.Treeview(box, columns=("n", "file"), show="headings", height=4, selectmode="browse")
        self.tree.heading("n", text="#")
        self.tree.heading("file", text="Picture (the order they go in)")
        self.tree.column("n", width=40, anchor="e", stretch=False)
        self.tree.column("file", width=480, anchor="w")
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="x", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.update_state())
        self.tree.bind("<Delete>", lambda e: self.remove_selected())
        resizer.make_resizable(self.tree, key="collage.list", min_size=(200, 60))

        lay = _card(body)
        row = tk.Frame(lay)
        row.pack(fill="x")
        tk.Label(row, text="Layout").pack(side="left")
        self.layout_box = ttk.Combobox(row, state="readonly", width=28, values=[x[1] for x in ce.LAYOUTS])
        self.layout_box.set(dict(ce.LAYOUTS).get(get("layout"), "Grid"))
        self.layout_box.pack(side="left", padx=6)
        self.layout_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        tk.Label(row, text="   Columns").pack(side="left")
        self.cols_box = ttk.Combobox(row, state="readonly", width=6, values=["Auto"] + [str(i) for i in range(1, 13)])
        self.cols_box.set("Auto" if not int(get("columns") or 0) else str(int(get("columns"))))
        self.cols_box.pack(side="left", padx=6)
        self.cols_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        row = tk.Frame(lay)
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text="Size").pack(side="left")
        self.size_box = ttk.Combobox(row, state="readonly", width=24, values=[x[1] for x in ce.SIZES])
        self.size_box.set(dict(ce.SIZES).get(get("size"), "Square 1080 x 1080"))
        self.size_box.pack(side="left", padx=6)
        self.size_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        self.width_var = tk.StringVar(value=str(get("width")))
        self.height_var = tk.StringVar(value=str(get("height")))
        self.width_entry = tk.Entry(row, textvariable=self.width_var, width=6)
        self.width_entry.pack(side="left")
        tk.Label(row, text="x").pack(side="left")
        self.height_entry = tk.Entry(row, textvariable=self.height_var, width=6)
        self.height_entry.pack(side="left")
        for v in (self.width_var, self.height_var):
            v.trace_add("write", lambda *a: self.options_changed())
        tk.Label(row, text="   Pictures").pack(side="left")
        self.fit_box = ttk.Combobox(row, state="readonly", width=34, values=[x[1] for x in ce.FITS])
        self.fit_box.set(dict(ce.FITS).get(get("fit"), ce.FITS[0][1]))
        self.fit_box.pack(side="left", padx=6)
        self.fit_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        grid = tk.Frame(lay)
        grid.pack(fill="x", pady=(8, 0))
        grid.columnconfigure(1, weight=1)
        self.sliders = {}
        for r, (key, text, hi) in enumerate((("spacing", "Space between pictures", 120), ("margin", "Space around the edge", 200),
                                             ("radius", "Round the corners", 300), ("border", "Border around each picture", 40))):
            tk.Label(grid, text=text, anchor="w").grid(row=r, column=0, sticky="w", pady=1)
            var = tk.IntVar(value=int(get(key)))
            self.sliders[key] = var
            tk.Scale(grid, variable=var, from_=0, to=hi, orient="horizontal", showvalue=True,
                     command=lambda v: self.options_changed()).grid(row=r, column=1, sticky="ew", padx=10)
        self.border_btn = tk.Button(grid, text="Border colour...", command=lambda: self.pick("border"))
        self.border_btn.grid(row=3, column=2, padx=(0, 4))
        self.border_chip = tk.Label(grid, text="     ", relief="solid", bd=1, bg=self.border_color)
        self.border_chip.grid(row=3, column=3)
        row = tk.Frame(lay)
        row.pack(fill="x", pady=(8, 0))
        tk.Button(row, text="Background colour...", command=lambda: self.pick("bg")).pack(side="left")
        self.bg_chip = tk.Label(row, text="     ", relief="solid", bd=1, bg=self.bg)
        self.bg_chip.pack(side="left", padx=6)
        self.trans_var = tk.BooleanVar(value=bool(get("transparent")))
        self.trans_check = tk.Checkbutton(row, text="See-through background (PNG)", variable=self.trans_var, command=self.options_changed)
        self.trans_check.pack(side="left", padx=10)

        pv = _card(body, expand=True)
        self.canvas = core.PreviewCanvas(pv, height=PREVIEW_H + 10, highlightthickness=0)
        self.canvas.pack(fill="x")
        self.preview_note = tk.Label(pv, text="Add pictures to see the collage.", anchor="w", fg="#888888")
        self.preview_note.pack(fill="x", pady=(4, 0))
        out = tk.Frame(pv)
        out.pack(fill="x", pady=(8, 0))
        tk.Label(out, text="Save as").pack(side="left")
        self.format_box = ttk.Combobox(out, state="readonly", width=6, values=["PNG", "JPEG"])
        self.format_box.set(get("format") if get("format") in ("PNG", "JPEG") else "PNG")
        self.format_box.pack(side="left", padx=6)
        self.format_box.bind("<<ComboboxSelected>>", lambda e: self.options_changed())
        tk.Label(out, text="Quality").pack(side="left", padx=(10, 0))
        self.quality_var = tk.IntVar(value=int(get("quality")))
        self.quality_scale = tk.Scale(out, variable=self.quality_var, from_=40, to=100, orient="horizontal", length=130,
                                      command=lambda v: self.options_changed())
        self.quality_scale.pack(side="left", padx=6)
        acts = tk.Frame(pv)
        acts.pack(fill="x", pady=(8, 0))
        self.save_btn = tk.Button(acts, text="Save collage...", width=16, font=("Segoe UI", 10, "bold"), command=self.save_collage)
        self.save_btn.pack(side="left")
        self.paint_btn = tk.Button(acts, text="Send to Paint", command=self.send_to_paint)
        self.paint_btn.pack(side="left", padx=6)
        tk.Button(acts, text="Open folder", command=self.open_dest).pack(side="right")
        self.status = tk.Label(pv, text="Ready.", anchor="w", fg="#888888")
        self.status.pack(fill="x", pady=(6, 0))
        self._ready = True
        self.options_changed(preview=False)
        self.start_polling()

    @staticmethod
    def _is_color(v):
        return isinstance(v, str) and len(v) == 7 and v.startswith("#")

    # ---------------------------------------------------------------- options
    def keys(self):
        layout = next((k for k, t in ce.LAYOUTS if t == self.layout_box.get()), "grid")
        size = next((k for k, t in ce.SIZES if t == self.size_box.get()), "1080x1080")
        fit = next((k for k, t in ce.FITS if t == self.fit_box.get()), "fill")
        return layout, size, fit

    def raw_options(self):
        layout, size, fit = self.keys()
        cols = self.cols_box.get()
        return {"layout": layout, "columns": 0 if cols == "Auto" else cols, "size": size, "width": self.width_var.get(),
                "height": self.height_var.get(), "fit": fit, "spacing": self.sliders["spacing"].get(),
                "margin": self.sliders["margin"].get(), "radius": self.sliders["radius"].get(),
                "border": self.sliders["border"].get(), "border_color": self.border_color, "background": self.bg,
                "transparent": self.trans_var.get(), "format": self.format_box.get(), "quality": self.quality_var.get()}

    def options(self):
        return ce.normalize(self.raw_options())

    def options_changed(self, preview=True):
        if not getattr(self, "_ready", False):
            return
        layout, size, _fit = self.keys()
        grid = layout == "grid"
        self.cols_box.config(state="readonly" if grid else "disabled")
        custom = size == "custom"
        self.width_entry.config(state="normal" if custom else "disabled")
        self.height_entry.config(state="normal" if custom else "disabled")
        png = self.format_box.get() == "PNG"
        self.trans_check.config(state="normal" if png else "disabled")
        self.quality_scale.config(state="disabled" if png else "normal")
        border = self.sliders["border"].get() > 0
        self.border_btn.config(state="normal" if border else "disabled")
        self.update_state()
        self.save()
        if preview:
            self.schedule_preview()

    def update_state(self):
        sel = self.tree.selection()
        idx = self.index_of(sel[0]) if sel else -1
        self.up_btn.config(state="normal" if idx > 0 and not self.busy else "disabled")
        self.down_btn.config(state="normal" if 0 <= idx < len(self.items) - 1 and not self.busy else "disabled")
        self.save_btn.config(state="normal" if self.items and not self.busy else "disabled")
        self.paint_btn.config(state="normal" if self.last_saved and Path(self.last_saved).exists() else "disabled")

    def save(self):
        try:
            data = self.raw_options()
            data["columns"] = 0 if self.cols_box.get() == "Auto" else int(self.cols_box.get())
            save_config({SETTINGS_KEY: data})
        except Exception:                                      # noqa: BLE001
            pass

    def pick(self, which):
        current = self.bg if which == "bg" else self.border_color
        got = type(self).ask_color(parent=self, color=current, title="Background colour" if which == "bg" else "Border colour")
        if got and got[1]:
            if which == "bg":
                self.bg = str(got[1])
                self.bg_chip.config(bg=self.bg)
            else:
                self.border_color = str(got[1])
                self.border_chip.config(bg=self.border_color)
            self.options_changed()

    # ---------------------------------------------------------------- the list
    def index_of(self, iid):
        return next((n for n, i in enumerate(self.items) if i["id"] == iid), -1)

    def renumber(self):
        for n, it in enumerate(self.items, 1):
            if self.tree.exists(it["id"]):
                self.tree.item(it["id"], values=(n, it["path"].name))

    def add_paths(self, paths):
        have = {i["path"] for i in self.items}
        added = 0
        for p in paths:
            p = Path(p)
            if p in have or not p.is_file() or p.suffix.lower() not in ce.READ_EXTS:
                continue
            if len(self.items) >= ce.MAX_PICTURES:
                self.say(f"A collage can hold {ce.MAX_PICTURES} pictures. The rest were left out.", True)
                break
            item = {"id": str(next(self._ids)), "path": p}
            self.items.append(item)
            self.tree.insert("", "end", iid=item["id"], values=(len(self.items), p.name))
            have.add(p)
            added += 1
        if added and not self.tree.selection():
            self.tree.selection_set(self.items[0]["id"])
        self.update_state()
        if added:
            self.schedule_preview()
        return added

    def open_file(self, path):
        return self.add_paths([path]) > 0

    def open_files(self, paths):
        return self.add_paths(paths) > 0

    def add_files(self):
        exts = " ".join(f"*{e}" for e in ce.READ_EXTS)
        self.add_paths(type(self).ask_files(parent=self, title="Choose pictures", filetypes=[("Pictures", exts), ("All files", "*.*")]))

    def add_folder(self):
        folder = type(self).ask_folder(parent=self, title="Choose a folder of pictures")
        if folder:
            self.add_paths(ce.list_pictures(folder))

    def remove_selected(self):
        for iid in self.tree.selection():
            self.tree.delete(iid)
            self.items = [i for i in self.items if i["id"] != iid]
        self.renumber()
        self.update_state()
        self.schedule_preview()

    def clear(self):
        self.items.clear()
        self.thumbs.clear()
        self.tree.delete(*self.tree.get_children())
        self.update_state()
        self.schedule_preview()

    def move(self, step):
        sel = self.tree.selection()
        if not sel:
            return False
        i = self.index_of(sel[0])
        j = i + step
        if i < 0 or not 0 <= j < len(self.items):
            return False
        self.items[i], self.items[j] = self.items[j], self.items[i]
        self.tree.move(sel[0], "", j)
        self.renumber()
        self.update_state()
        self.schedule_preview()
        return True

    # ---------------------------------------------------------------- the preview
    def schedule_preview(self):
        if self._after is not None:
            try:
                self.after_cancel(self._after)
            except tk.TclError:
                pass
        try:
            self._after = self.after(200, self.show_preview)
        except tk.TclError:
            self._after = None

    def show_preview(self):
        self._after = None
        self._token += 1
        self.canvas.delete("all")
        self._photo = None
        if not self.items:
            self.preview_note.config(text="Add pictures to see the collage.")
            return
        try:
            o = self.options()
        except ce.CollageError as exc:
            self.preview_note.config(text=str(exc))
            return
        token = self._token
        paths = [i["path"] for i in self.items]
        known = dict(self.thumbs)
        scale = min(PREVIEW_W / o["width"], PREVIEW_H / o["height"], 1.0)
        self.preview_note.config(text="Working...")

        def work():
            try:
                pics, fresh = [], {}
                for p in paths:
                    pic = known.get(p)
                    if pic is None:
                        pic = ce.load_picture(p, THUMB_SIDE)
                        fresh[p] = pic
                    pics.append(pic)
                img = ce.render(pics, o, scale)
                self.q.put(("preview", token, img, fresh, o["width"], o["height"]))
            except ce.CollageError as exc:
                self.q.put(("preview_fail", token, str(exc)))
            except Exception:                                  # noqa: BLE001
                log_error()
                self.q.put(("preview_fail", token, "The preview couldn't be made."))

        threading.Thread(target=work, daemon=True).start()

    def checker(self, size):
        from PIL import Image
        tile = 12
        img = Image.new("RGB", size, "#bbbbbb")
        dark = Image.new("RGB", (tile, tile), "#999999")
        for y in range(0, size[1], tile):
            for x in range(0, size[0], tile):
                if (x // tile + y // tile) % 2:
                    img.paste(dark, (x, y))
        return img

    def handle_message(self, msg):
        kind = msg[0]
        if kind == "preview":
            _k, token, img, fresh, w, h = msg
            self.thumbs.update(fresh)
            if token != self._token:
                return
            if img.getextrema()[3][0] < 255:
                base = self.checker(img.size).convert("RGBA")
                base.alpha_composite(img)
                img = base
            self._photo = ImageTk.PhotoImage(img.convert("RGB"))
            self.canvas.delete("all")
            cw = max(self.canvas.winfo_width(), 100)
            self.canvas.config(height=img.height + 10)
            self.canvas.create_image(cw // 2, 5, image=self._photo, anchor="n")
            self.preview_note.config(text=f"{w} x {h} pixels, {len(self.items)} picture(s).")
        elif kind == "preview_fail":
            if msg[1] == self._token:
                self.preview_note.config(text=msg[2])
        elif kind == "saved":
            self.busy = False
            self.last_saved = msg[1]
            self.say(f"Saved: {Path(msg[1]).name}")
            self.update_state()
            if len(msg) > 2 and msg[2]:
                self.send_to_paint()
        elif kind == "save_fail":
            self.busy = False
            self.say(msg[1], True)
            self.update_state()

    # ---------------------------------------------------------------- saving
    def say(self, text, problem=False):
        self.status.config(text=text, fg="#d9534f" if problem else "#888888")

    def save_collage(self):
        if self.busy:
            return False
        if not self.items:
            self.say("Add some pictures first.", True)
            return False
        try:
            o = self.options()
        except ce.CollageError as exc:
            self.say(str(exc), True)
            return False
        ext = ce.extension(o)
        first = self.items[0]["path"]
        dst = type(self).ask_save(parent=self, title="Save the collage", defaultextension=ext, initialdir=str(first.parent),
                                  initialfile="collage" + ext,
                                  filetypes=[("PNG picture" if ext == ".png" else "JPEG picture", "*" + ext)])
        if not dst:
            return False
        dst = Path(dst)
        if dst.suffix.lower() != ext:
            dst = dst.with_suffix(ext)
        paths = [i["path"] for i in self.items]
        self.busy = True
        self.update_state()
        self.say("Saving...")

        def work():
            try:
                pics = [ce.load_picture(p) for p in paths]
                out = ce.save(pics, o, dst)
                self.q.put(("saved", str(out)))
            except ce.CollageError as exc:
                self.q.put(("save_fail", str(exc)))
            except OSError as exc:
                self.q.put(("save_fail", f"Couldn't save ({exc.strerror or exc.__class__.__name__})."))
            except Exception as exc:                           # noqa: BLE001
                log_error()
                self.q.put(("save_fail", f"That didn't work: {exc.__class__.__name__}."))

        threading.Thread(target=work, daemon=True).start()
        return True

    def send_to_paint(self):
        if not self.last_saved or not Path(self.last_saved).exists():
            self.say("Save the collage first, then send it to Paint.", True)
            return False
        if not core.send_to_paint(self.last_saved):
            self.say("Paint couldn't be opened from here. The collage is saved: " + self.last_saved, True)
            return False
        return True

    def open_dest(self):
        target = Path(self.last_saved).parent if self.last_saved else (self.items[0]["path"].parent if self.items else None)
        if target and Path(target).exists():
            open_folder(Path(target))
        else:
            messagebox.showinfo(self.TITLE, "Nothing to open yet.", parent=self)

    def destroy(self):
        self.save()
        if self._after is not None:
            try:
                self.after_cancel(self._after)
            except tk.TclError:
                pass
        self.stop_work()
        super().destroy()
