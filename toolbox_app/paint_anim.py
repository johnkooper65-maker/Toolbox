"""Paint > Animation tab: frame-by-frame animation with layers. "New frame" opens a Paint picture that shows the last frame
as a 50% guide; saving it hands the finished frame back here (the guide is not part of it)."""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageSequence

from toolbox_app import anim_engine as ae
from toolbox_app import theme
from toolbox_app.paint_player import FramePlayer, FrameStrip

GUIDE_NAME = "Guide - last frame (not saved)"
CONTEXT_NAME = "Other layers (not saved)"
SCALES = ("1x", "2x", "3x", "4x")
TYPES = [("Toolbox animation", "*" + ae.EXT), ("Pictures and animations", "*.gif *.png *.apng *.webp *.jpg *.jpeg *.bmp"),
         ("All files", "*.*")]


def load_pictures(paths, limit=ae.MAX_FRAMES):
    """Every picture of the files in order (an animated GIF / PNG / WebP gives all of its frames)."""
    out = []
    for p in paths:
        try:
            with Image.open(p) as im:
                for fr in ImageSequence.Iterator(im):
                    out.append(fr.convert("RGBA").copy())
                    if len(out) >= limit:
                        return out
        except (OSError, ValueError) as e:
            raise ae.AnimError("Could not read %s (%s)." % (Path(p).name, e.__class__.__name__)) from None
    return out


class AnimationTab(tk.Frame):
    def __init__(self, parent, paint):
        super().__init__(parent)
        self.paint = paint
        self.anim = ae.Animation(480, 320, 12)
        self.layer = 1                                   # the layer that New frame draws on
        self.sel = None
        self.fps_var = tk.IntVar(value=12)
        self.loop_var = tk.BooleanVar(value=True)
        self.scale_var = tk.StringVar(value=SCALES[0])
        self.keep_alpha = tk.BooleanVar(value=True)
        self.info_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Press New frame to draw the first frame.")
        self._thumbs = {}
        self._build()
        self.refresh()

    # ---------------------------------------------------------------- building
    def _build(self):
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=10, pady=(8, 0))
        for text, cmd in (("New animation...", self.new_dialog), ("Open...", self.open_dialog), ("Save", self.save),
                          ("Save as...", self.save_as)):
            tk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, 4))
        self.export_btn = tk.Menubutton(bar, text="Export  ▾", relief="raised", padx=8)
        self.export_menu = tk.Menu(self.export_btn, tearoff=0)
        self.export_btn.configure(menu=self.export_menu)
        for label, kind in (("GIF...", "gif"), ("Animated PNG...", "apng"), ("Animated WebP...", "webp"),
                            ("PNG pictures (one per frame)...", "frames"), ("Sprite sheet...", "sheet")):
            self.export_menu.add_command(label=label, command=lambda k=kind: self.export(k))
        self.export_menu.add_separator()
        self.export_menu.add_command(label="Send to the Sprite sheet tab", command=self.to_sprites)
        self.export_btn.pack(side="left", padx=(8, 4))
        tk.Label(bar, text="Size").pack(side="left", padx=(8, 2))
        ttk.Combobox(bar, textvariable=self.scale_var, values=SCALES, width=4, state="readonly").pack(side="left")
        tk.Checkbutton(bar, text="Transparent", variable=self.keep_alpha).pack(side="left", padx=(6, 0))
        tk.Label(bar, textvariable=self.info_var, fg="#666666").pack(side="right")

        opts = tk.Frame(self)
        opts.pack(fill="x", padx=10, pady=(6, 0))
        tk.Label(opts, text="Speed").pack(side="left")
        self.fps_spin = tk.Spinbox(opts, from_=1, to=60, width=4, textvariable=self.fps_var, command=self.fps_changed)
        self.fps_spin.pack(side="left", padx=(4, 2))
        self.fps_spin.bind("<Return>", lambda e: self.fps_changed())
        self.fps_spin.bind("<FocusOut>", lambda e: self.fps_changed())
        tk.Label(opts, text="frames per second").pack(side="left")
        tk.Checkbutton(opts, text="Loop", variable=self.loop_var, command=self.loop_changed).pack(side="left", padx=(12, 0))
        self.play_btn = tk.Button(opts, text="▶ Play", width=8, command=self.toggle_play)
        self.play_btn.pack(side="left", padx=(16, 0))

        mid = tk.Frame(self)
        mid.pack(fill="both", expand=True, padx=10, pady=(8, 0))
        mid.columnconfigure(1, weight=1)
        mid.rowconfigure(0, weight=1)
        left = tk.Frame(mid, width=230)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        tk.Label(left, text="Animation layers", anchor="w", font=("Segoe UI", 10, "bold")).pack(fill="x")
        self.layer_tree = ttk.Treeview(left, columns=("shown", "kind"), show="headings", height=7, selectmode="browse")
        self.layer_tree.heading("shown", text="Shown")
        self.layer_tree.heading("kind", text="Layer")
        self.layer_tree.column("shown", width=48, anchor="center", stretch=False)
        self.layer_tree.column("kind", width=170)
        self.layer_tree.pack(fill="both", expand=True)
        self.layer_tree.bind("<<TreeviewSelect>>", lambda e: self.layer_picked())
        lb = tk.Frame(left)
        lb.pack(fill="x", pady=(4, 0))
        for i, (text, cmd) in enumerate((("+ Layer", self.add_layer), ("+ Still", lambda: self.add_layer(True)),
                                         ("Show/Hide", self.toggle_visible), ("Rename", self.rename_layer),
                                         ("▲ Up", lambda: self.move_layer(1)), ("▼ Down", lambda: self.move_layer(-1)),
                                         ("Delete", self.delete_layer), ("Still ⇄ frames", self.toggle_still))):
            tk.Button(lb, text=text, command=cmd).grid(row=i // 2, column=i % 2, sticky="we", padx=1, pady=1)
        lb.columnconfigure(0, weight=1)
        lb.columnconfigure(1, weight=1)
        tk.Label(left, text="A still layer (a background) stays\nthe same in every frame.", justify="left",
                 fg="#666666", font=("Segoe UI", 8)).pack(anchor="w", pady=(4, 0))
        self.player = FramePlayer(mid, lambda: self.anim.count, lambda i: self.anim.compose(i),
                                  lambda: self.anim.fps, lambda: self.anim.loop)
        self.player.on_finished = self._player_done
        self.player.grid(row=0, column=1, sticky="nsew")

        fbar = tk.Frame(self)
        fbar.pack(fill="x", padx=10, pady=(8, 0))
        self.new_btn = tk.Button(fbar, text="New frame", font=("Segoe UI", 10, "bold"), command=self.new_frame)
        self.new_btn.pack(side="left")
        for text, cmd in (("Edit frame", self.edit_frame), ("Copy", self.duplicate), ("Delete", self.delete_frame),
                          ("◀ Earlier", lambda: self.move_frame(-1)), ("Later ▶", lambda: self.move_frame(1))):
            tk.Button(fbar, text=text, command=cmd).pack(side="left", padx=(6, 0))
        self.strip = FrameStrip(self)
        self.strip.pack(fill="x", padx=10, pady=(6, 0))
        self.strip.on_select = self.frame_picked
        self.strip.on_open = self.edit_frame
        tk.Label(self, textvariable=self.status_var, anchor="w", fg="#555555").pack(fill="x", padx=10, pady=(4, 8))

    # ---------------------------------------------------------------- showing it
    def recolor(self, pal):
        self.player.recolor(pal)
        self.strip.recolor(pal)

    def refresh(self, keep_sel=True):
        a = self.anim
        n = a.count
        if self.sel is not None and (not keep_sel or not (0 <= self.sel < n)):
            self.sel = min(self.sel, n - 1) if n else None
        if self.sel is None and n:
            self.sel = 0
        self.layer = max(0, min(self.layer, len(a.layers) - 1))
        self.fps_var.set(a.fps)
        self.loop_var.set(a.loop)
        self.info_var.set("%d x %d px   %d frame%s%s" % (a.width, a.height, n, "" if n == 1 else "s",
                                                         "   *" if a.dirty and n else ""))
        self.layer_tree.delete(*self.layer_tree.get_children())
        for i in range(len(a.layers) - 1, -1, -1):                      # top layer first
            lay = a.layers[i]
            self.layer_tree.insert("", "end", iid=str(i), values=("●" if lay.visible else "○",
                                                                  lay.name + ("  (still)" if lay.still else "")))
        if self.layer_tree.exists(str(self.layer)):
            self.layer_tree.selection_set(str(self.layer))
        self.strip.set_items([(self.thumb(i), str(i + 1)) for i in range(n)], [self.sel] if self.sel is not None else [])
        if self.sel is not None:
            self.strip.ensure_visible(self.sel)
        if not self.player.playing:
            self.player.show(self.sel or 0)
        self.new_btn.configure(state="normal")

    def thumb(self, i):
        a = self.anim
        key = (i, a.size, tuple((id(l.frames[0 if l.still else i]) if (l.still and l.frames) or (not l.still and i < len(l.frames)) else 0,
                                 l.visible) for l in a.layers))
        t = self._thumbs.get(key)
        if t is None:
            t = a.compose(i)
            t.thumbnail((96, 96), Image.BILINEAR)
            if len(self._thumbs) > 800:
                self._thumbs.clear()
            self._thumbs[key] = t
        return t

    def say(self, text):
        self.status_var.set(text)

    # ---------------------------------------------------------------- play
    def toggle_play(self):
        if self.player.playing:
            self.player.stop()
            self._player_done()
            self.player.show(self.sel or 0)
            return
        if not self.anim.count:
            self.say("There is nothing to play yet - make a frame first.")
            return
        self.fps_changed()
        self.player.play(0)
        self.play_btn.configure(text="■ Stop")

    def _player_done(self):
        self.play_btn.configure(text="▶ Play")
        self.player.show(self.sel or 0)

    def fps_changed(self):
        try:
            v = int(self.fps_var.get())
        except (tk.TclError, ValueError):
            v = self.anim.fps
        v = max(1, min(60, v))
        if v != self.anim.fps:
            self.anim.fps = v
            self.anim.dirty = True
        self.fps_var.set(v)

    def loop_changed(self):
        self.anim.loop = bool(self.loop_var.get())
        self.anim.dirty = True

    # ---------------------------------------------------------------- layers
    def layer_picked(self):
        sel = self.layer_tree.selection()
        if sel:
            self.layer = int(sel[0])

    def add_layer(self, still=False):
        name = simpledialog.askstring("New layer", "Name of the layer:", parent=self,
                                      initialvalue=self.anim._free_name("Still" if still else "Layer"))
        if not name or not name.strip():
            return None
        self.layer = self.anim.add_layer(name.strip()[:60], still=still, index=self.layer + 1)
        self.refresh()
        return self.layer

    def rename_layer(self):
        lay = self.anim.layers[self.layer]
        name = simpledialog.askstring("Rename layer", "New name:", parent=self, initialvalue=lay.name)
        if name and name.strip():
            lay.name = name.strip()[:60]
            self.anim.dirty = True
            self.refresh()

    def toggle_visible(self):
        lay = self.anim.layers[self.layer]
        lay.visible = not lay.visible
        self.anim.dirty = True
        self.refresh()

    def toggle_still(self):
        lay = self.anim.layers[self.layer]
        if lay.still and sum(1 for f in lay.frames if f is not None) and self.anim.count and not messagebox.askyesno(
                "Still layer", "Make this layer a normal layer? Its picture will stay in the first frame only.", parent=self):
            return
        if not lay.still and any(f is not None for f in lay.frames[1:]) and not messagebox.askyesno(
                "Still layer", "Make this layer a still layer? Only its first picture is kept and it will show in every frame.",
                parent=self):
            return
        self.anim.set_still(self.layer, not lay.still)
        self.refresh()

    def move_layer(self, delta):
        self.layer = self.anim.move_layer(self.layer, delta)
        self.refresh()

    def delete_layer(self):
        if len(self.anim.layers) < 2:
            self.say("An animation needs at least one layer.")
            return
        if not messagebox.askyesno("Delete layer", "Delete the layer \"%s\" and everything drawn on it?" % self.anim.layers[self.layer].name,
                                   parent=self):
            return
        self.anim.delete_layer(self.layer)
        self.refresh()

    # ---------------------------------------------------------------- frames
    def frame_picked(self):
        sel = self.strip.selected
        self.sel = sel[0] if sel else None
        if self.player.playing:
            self.player.stop()
            self._player_done()
        self.player.show(self.sel or 0)

    def _drawing_layer(self):
        """The layer to draw on: the selected one (a still layer is fine for Edit, not for New frame)."""
        return self.layer

    def _open_in_paint(self, layer_n, index, base, guide, context, new):
        a, lay = self.anim, self.anim.layers[layer_n]
        layers = []
        if context is not None:
            layers.append((CONTEXT_NAME, context, 1.0, True))
        if guide is not None:
            layers.append((GUIDE_NAME, guide, 0.5, True))
        layers.append((lay.name, base if base is not None else a.blank(), 1.0, False))
        orig = None if new else (lay.frames[0] if lay.still and lay.frames else (lay.frames[index] if index < len(lay.frames) else None))
        title = ("Frame %d" % (index + 1)) if not lay.still else lay.name
        return self.paint.open_linked(title, a.size, layers, lambda img: self._deliver(a, lay, index, orig, img, new),
                                      "animation", self)

    def new_frame(self):
        a = self.anim
        lay = a.layers[self.layer]
        if lay.still:
            self.say("Pick a layer that changes from frame to frame first (not a still layer), or use Edit frame to paint the still one.")
            return False
        at = a.count
        if at >= ae.MAX_FRAMES:
            self.say("An animation can have up to %d frames." % ae.MAX_FRAMES)
            return False
        ok = self._open_in_paint(self.layer, at, None, a.guide_for(self.layer, at), a.context_for(self.layer, at), True)
        if ok:
            self.say("Draw the frame in Paint - the faded picture is the last frame. Press Send (Ctrl+S) to add it here.")
        return ok

    def edit_frame(self):
        a = self.anim
        lay = a.layers[self.layer]
        if lay.still:
            base = lay.frames[0].copy() if lay.frames and lay.frames[0] is not None else None
            return self._open_in_paint(self.layer, 0, base, None, a.context_for(self.layer, 0), False)
        if self.sel is None:
            self.say("Pick a frame first (or press New frame).")
            return False
        i = self.sel
        base = lay.frames[i].copy() if lay.frames[i] is not None else None
        return self._open_in_paint(self.layer, i, base, a.guide_for(self.layer, i), a.context_for(self.layer, i), False)

    def _deliver(self, anim, lay, index, orig, img, new):
        """Called by Paint when the person sends the picture back. True when it was taken."""
        if anim is not self.anim:
            messagebox.showinfo("Animation", "This picture belongs to an animation that isn't open any more.", parent=self.paint)
            return False
        try:
            n = anim.layers.index(lay)
        except ValueError:
            messagebox.showinfo("Animation", "The layer this picture was drawn for has been deleted.", parent=self.paint)
            return False
        try:
            if lay.still:
                anim.set_image(n, 0, img)
                self.sel = self.sel if self.sel is not None else (0 if anim.count else None)
                said = "The still layer \"%s\" was updated." % lay.name
            elif new:
                at = anim.insert_frame(min(index, anim.count), {n: img})
                self.sel = at
                said = "Frame %d added." % (at + 1)
            else:
                j = anim.find(n, orig)
                if j < 0:
                    j = min(index, anim.count - 1)
                if j < 0:
                    j = anim.insert_frame(None, {n: img})
                else:
                    anim.set_image(n, j, img)
                self.sel = j
                said = "Frame %d updated." % (j + 1)
        except ae.AnimError as e:
            messagebox.showinfo("Animation", str(e), parent=self.paint)
            return False
        self.paint.show_mode(self)
        self.refresh()
        self.say(said)
        return True

    def duplicate(self):
        if self.sel is None:
            return
        try:
            self.sel = self.anim.duplicate_frame(self.sel)
        except ae.AnimError as e:
            self.say(str(e))
            return
        self.refresh()

    def delete_frame(self):
        if self.sel is None:
            return
        if not messagebox.askyesno("Delete frame", "Delete frame %d?" % (self.sel + 1), parent=self):
            return
        self.anim.delete_frame(self.sel)
        self.refresh()

    def move_frame(self, delta):
        if self.sel is None:
            return
        self.sel = self.anim.move_frame(self.sel, self.sel + delta)
        self.refresh()

    # ---------------------------------------------------------------- files
    def confirm_discard(self):
        """True when the current animation may be replaced / closed."""
        if not (self.anim.dirty and self.anim.count):
            return True
        ans = messagebox.askyesnocancel("Unsaved animation", "Save your animation first?", parent=self)
        if ans is None:
            return False
        return self.save() if ans else True

    def needs_saving(self):
        return bool(self.anim.dirty and self.anim.count)

    def save_for_close(self):
        return self.save() if self.needs_saving() else True

    def create(self, w, h, fps=12):
        self.player.stop()
        self.anim = ae.Animation(w, h, fps)
        self.layer, self.sel = 1, None
        self._thumbs = {}
        self.refresh()
        self.say("New animation. Press New frame to draw the first frame.")

    def new_dialog(self):
        if not self.confirm_discard():
            return
        dlg = tk.Toplevel(self)
        dlg.title("New animation")
        dlg.transient(self.winfo_toplevel())
        vals = {"w": tk.StringVar(value="480"), "h": tk.StringVar(value="320"), "fps": tk.StringVar(value="12")}
        for r, (text, k) in enumerate((("Width (pixels)", "w"), ("Height (pixels)", "h"), ("Frames per second", "fps"))):
            tk.Label(dlg, text=text).grid(row=r, column=0, sticky="w", padx=10, pady=4)
            tk.Entry(dlg, textvariable=vals[k], width=8).grid(row=r, column=1, padx=10)

        def go():
            try:
                w, h, fps = (int(vals[k].get()) for k in ("w", "h", "fps"))
                ae.check_size(w, h)
            except ValueError:
                messagebox.showinfo("New animation", "Please type whole numbers.", parent=dlg)
                return
            except ae.AnimError as e:
                messagebox.showinfo("New animation", str(e), parent=dlg)
                return
            dlg.destroy()
            self.create(w, h, max(1, min(60, fps)))
        tk.Button(dlg, text="Create", command=go).grid(row=3, column=0, columnspan=2, pady=10)
        dlg.bind("<Return>", lambda e: go())
        try:
            theme.apply_theme_tree(dlg, self.paint.pal)
        except tk.TclError:
            pass

    def open_dialog(self):
        paths = filedialog.askopenfilenames(parent=self, title="Open an animation or pictures", initialdir=self.paint.last_dir(),
                                            filetypes=TYPES)
        if paths:
            self.open_paths(list(paths))

    def open_paths(self, paths):
        if not self.confirm_discard():
            return False
        try:
            if len(paths) == 1 and paths[0].lower().endswith(ae.EXT):
                anim = ae.Animation.load(paths[0])
            else:
                anim = ae.Animation.from_images(load_pictures(paths), self.anim.fps)
        except ae.AnimError as e:
            messagebox.showwarning("Animation", str(e), parent=self)
            return False
        self.player.stop()
        self.anim, self._thumbs = anim, {}
        self.layer, self.sel = min(1, len(anim.layers) - 1), 0 if anim.count else None
        self.paint.remember(dir=str(Path(paths[0]).parent))
        self.refresh()
        self.say("Opened %d frame%s." % (anim.count, "" if anim.count == 1 else "s"))
        return True

    def save(self):
        if not self.anim.path:
            return self.save_as()
        return self._write(self.anim.path)

    def save_as(self):
        path = filedialog.asksaveasfilename(parent=self, title="Save the animation", initialdir=self.paint.last_dir(),
                                            initialfile="animation" + ae.EXT, defaultextension=ae.EXT,
                                            filetypes=[TYPES[0]])
        return self._write(path) if path else False

    def _write(self, path):
        try:
            self.anim.save(path)
        except ae.AnimError as e:
            messagebox.showwarning("Animation", str(e), parent=self)
            return False
        self.paint.remember(dir=str(Path(path).parent))
        self.refresh()
        self.say("Saved %s." % Path(path).name)
        return True

    # ---------------------------------------------------------------- export
    def _scale(self):
        try:
            return int(self.scale_var.get().rstrip("x"))
        except ValueError:
            return 1

    def export(self, kind, path=None):
        a = self.anim
        if not a.count:
            self.say("There are no frames to export yet.")
            return False
        bg = None if self.keep_alpha.get() else (255, 255, 255)
        sc = self._scale()
        try:
            if kind == "frames":
                folder = path or filedialog.askdirectory(parent=self, title="Save the pictures into", initialdir=self.paint.last_dir())
                if not folder:
                    return False
                paths = a.export_frames(folder, Path(a.path).stem if a.path else "frame", sc, bg)
                self.say("Saved %d pictures into %s." % (len(paths), folder))
                return True
            ext = {"gif": ".gif", "apng": ".png", "webp": ".webp", "sheet": ".png"}[kind]
            name = {"gif": "GIF", "apng": "Animated PNG", "webp": "Animated WebP", "sheet": "Sprite sheet (PNG)"}[kind]
            if path is None:
                path = filedialog.asksaveasfilename(parent=self, title="Export", initialdir=self.paint.last_dir(),
                                                    initialfile=(Path(a.path).stem if a.path else "animation") + ext,
                                                    defaultextension=ext, filetypes=[(name, "*" + ext)])
                if not path:
                    return False
            if kind == "gif":
                a.export_gif(path, sc, bg)
            elif kind == "apng":
                a.export_apng(path, sc, bg)
            elif kind == "webp":
                a.export_webp(path, sc, bg)
            else:
                cols = simpledialog.askinteger("Sprite sheet", "How many pictures per row?", parent=self, initialvalue=min(8, a.count),
                                               minvalue=1, maxvalue=max(1, a.count)) or None
                if cols is None:
                    return False
                sheet, _atlas = a.sheet(cols)
                sheet.save(path)
        except ae.AnimError as e:
            messagebox.showwarning("Animation", str(e), parent=self)
            return False
        except OSError as e:
            messagebox.showwarning("Animation", "Could not save: %s" % e, parent=self)
            return False
        self.paint.remember(dir=str(Path(path).parent))
        self.say("Saved %s." % Path(path).name)
        return True

    def to_sprites(self):
        if not self.anim.count:
            self.say("There are no frames to send yet.")
            return False
        self.paint.sprites.load_frames(self.anim.all_frames(), self.anim.fps, "animation")
        self.paint.show_mode(self.paint.sprites)
        return True

    def destroy(self):
        self.player.stop()
        super().destroy()
