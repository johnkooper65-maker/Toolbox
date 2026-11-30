"""Paint > Sprite sheet tab: cut a sheet into frames (or collect frames), tidy them, preview the animation and export a
sheet again (with an atlas file for game engines), a GIF or one picture per frame."""
import os
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from PIL import Image, ImageOps, ImageSequence, ImageTk

from toolbox_app import anim_engine as ae
from toolbox_app import sprite_engine as se
from toolbox_app.paint_anim import load_pictures
from toolbox_app.paint_player import FramePlayer, FrameStrip

GUIDE_NAME = "Guide - previous sprite (not saved)"
TYPES = [("Pictures", "*.png *.gif *.webp *.jpg *.jpeg *.bmp *.apng"), ("All files", "*.*")]
MAX_FRAMES = 2000


class SpriteTab(tk.Frame):
    def __init__(self, parent, paint):
        super().__init__(parent)
        self.paint = paint
        self.sheet, self.path = None, None
        self.frames, self.dirty = [], False
        self.vars = {"cw": tk.StringVar(value="32"), "ch": tk.StringVar(value="32"), "margin": tk.StringVar(value="0"),
                     "spacing": tk.StringVar(value="0"), "cols": tk.StringVar(value="8"), "padding": tk.StringVar(value="0"),
                     "fps": tk.StringVar(value="12")}
        self.skip_empty = tk.BooleanVar(value=True)
        self.pot = tk.BooleanVar(value=False)
        self.atlas = tk.BooleanVar(value=True)
        self.loop = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="Open a sprite sheet, or add pictures to make one.")
        self._sheet_photo = None
        self._build()
        self.refresh()

    # ---------------------------------------------------------------- building
    def _build(self):
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=10, pady=(8, 0))
        for text, cmd in (("Open sheet...", self.open_dialog), ("Add pictures...", self.add_dialog), ("Add blank", self.add_blank)):
            tk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, 4))
        self.export_btn = tk.Menubutton(bar, text="Export  ▾", relief="raised", padx=8)
        menu = tk.Menu(self.export_btn, tearoff=0)
        self.export_btn.configure(menu=menu)
        for label, kind in (("Sprite sheet (PNG)...", "sheet"), ("GIF...", "gif"), ("PNG pictures (one per frame)...", "frames")):
            menu.add_command(label=label, command=lambda k=kind: self.export(k))
        menu.add_separator()
        menu.add_command(label="Send to the Animation tab", command=self.to_animation)
        self.export_btn.pack(side="left", padx=(8, 4))
        self.count_label = tk.Label(bar, text="", fg="#666666")
        self.count_label.pack(side="right")

        mid = tk.Frame(self)
        mid.pack(fill="both", expand=True, padx=10, pady=(8, 0))
        mid.columnconfigure(0, weight=3)
        mid.columnconfigure(1, weight=2)
        mid.rowconfigure(0, weight=1)
        left = tk.Frame(mid)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)
        self.view = tk.Canvas(left, highlightthickness=0, bd=0, width=360, height=240)
        self.view.grid(row=0, column=0, sticky="nsew")
        self.view.bind("<Configure>", lambda e: self.draw_sheet())
        cut = tk.Frame(left)
        cut.grid(row=1, column=0, sticky="we", pady=(6, 0))
        for i, (text, key) in enumerate((("Cell width", "cw"), ("height", "ch"), ("Margin", "margin"), ("Spacing", "spacing"))):
            tk.Label(cut, text=text).grid(row=0, column=i * 2, padx=(0 if i == 0 else 8, 2))
            e = tk.Entry(cut, textvariable=self.vars[key], width=5)
            e.grid(row=0, column=i * 2 + 1)
            e.bind("<Return>", lambda ev: self.draw_sheet())
            e.bind("<FocusOut>", lambda ev: self.draw_sheet())
        cut2 = tk.Frame(left)
        cut2.grid(row=2, column=0, sticky="we", pady=(4, 0))
        tk.Button(cut2, text="Guess the cell size", command=self.guess).pack(side="left")
        tk.Button(cut2, text="Cut into frames", font=("Segoe UI", 10, "bold"), command=self.cut).pack(side="left", padx=6)
        tk.Checkbutton(cut2, text="Skip empty cells", variable=self.skip_empty).pack(side="left")

        right = tk.Frame(mid)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        self.player = FramePlayer(right, lambda: len(self.frames), lambda i: self.frames[i],
                                  lambda: self._fps(), lambda: self.loop.get())
        self.player.on_finished = self._player_done
        self.player.grid(row=0, column=0, sticky="nsew")
        pb = tk.Frame(right)
        pb.grid(row=1, column=0, sticky="we", pady=(6, 0))
        self.play_btn = tk.Button(pb, text="▶ Play", width=8, command=self.toggle_play)
        self.play_btn.pack(side="left")
        tk.Label(pb, text="Speed").pack(side="left", padx=(10, 2))
        tk.Spinbox(pb, from_=1, to=60, width=4, textvariable=self.vars["fps"]).pack(side="left")
        tk.Label(pb, text="per second").pack(side="left", padx=(2, 0))
        tk.Checkbutton(pb, text="Loop", variable=self.loop).pack(side="left", padx=(10, 0))

        ops = tk.Frame(self)
        ops.pack(fill="x", padx=10, pady=(8, 0))
        self.edit_btn = tk.Button(ops, text="Edit in Paint", font=("Segoe UI", 10, "bold"), command=self.edit_in_paint)
        self.edit_btn.pack(side="left")
        for text, cmd in (("Copy", self.duplicate), ("Delete", self.delete), ("◀ Earlier", lambda: self.move(-1)),
                          ("Later ▶", lambda: self.move(1)), ("Flip ↔", lambda: self.transform("flip_h")),
                          ("Flip ↕", lambda: self.transform("flip_v")), ("Turn 90°", lambda: self.transform("rot")),
                          ("Clear", lambda: self.transform("clear"))):
            tk.Button(ops, text=text, command=cmd).pack(side="left", padx=(6, 0))
        self.strip = FrameStrip(self, multi=True)
        self.strip.pack(fill="x", padx=10, pady=(6, 0))
        self.strip.on_select = self.picked
        self.strip.on_open = self.edit_in_paint

        ex = tk.Frame(self)
        ex.pack(fill="x", padx=10, pady=(6, 0))
        tk.Label(ex, text="New sheet: pictures per row").pack(side="left")
        tk.Entry(ex, textvariable=self.vars["cols"], width=4).pack(side="left", padx=(4, 8))
        tk.Label(ex, text="gap").pack(side="left")
        tk.Entry(ex, textvariable=self.vars["padding"], width=4).pack(side="left", padx=(4, 8))
        tk.Checkbutton(ex, text="Power-of-two size", variable=self.pot).pack(side="left")
        tk.Checkbutton(ex, text="Write an atlas (.json)", variable=self.atlas).pack(side="left", padx=(8, 0))
        tk.Label(self, textvariable=self.status_var, anchor="w", fg="#555555").pack(fill="x", padx=10, pady=(4, 8))

    # ---------------------------------------------------------------- helpers
    def recolor(self, pal):
        self.player.recolor(pal)
        self.strip.recolor(pal)
        self.view.configure(bg=pal["surface"])
        self.draw_sheet()

    def say(self, text):
        self.status_var.set(text)

    def _int(self, key, lo, hi, default):
        try:
            return max(lo, min(hi, int(float(self.vars[key].get()))))
        except (ValueError, tk.TclError):
            return default

    def _fps(self):
        return self._int("fps", 1, 60, 12)

    def cells(self):
        return (self._int("cw", 1, 4096, 32), self._int("ch", 1, 4096, 32), self._int("margin", 0, 1000, 0),
                self._int("spacing", 0, 1000, 0))

    def refresh(self, keep=None):
        sel = [i for i in (self.strip.selected if keep is None else keep) if 0 <= i < len(self.frames)]
        self.strip.set_items([(f, str(i + 1)) for i, f in enumerate(self.frames)], sel)
        self.count_label.configure(text="%d frame%s" % (len(self.frames), "" if len(self.frames) == 1 else "s"))
        if not self.player.playing:
            self.player.show(sel[0] if sel else 0)
        self.draw_sheet()

    def picked(self):
        if self.player.playing:
            self.player.stop()
            self._player_done()
        sel = self.strip.selected
        self.player.show(sel[0] if sel else 0)

    def _selected(self):
        return sorted(i for i in self.strip.selected if 0 <= i < len(self.frames))

    # ---------------------------------------------------------------- the sheet view
    def draw_sheet(self):
        c = self.view
        c.delete("all")
        if self.sheet is None:
            return
        w, h = max(20, c.winfo_width()), max(20, c.winfo_height())
        sw, sh = self.sheet.size
        s = min(w / sw, h / sh)
        s = max(1, int(s)) if s >= 1 else s
        nw, nh = max(1, round(sw * s)), max(1, round(sh * s))
        from toolbox_app import paint_engine as pe
        shown = Image.alpha_composite(pe.checkerboard(nw, nh, 8).convert("RGBA"),
                                      self.sheet.resize((nw, nh), Image.NEAREST if s >= 1 else Image.LANCZOS))
        self._sheet_photo = ImageTk.PhotoImage(shown)
        ox, oy = (w - nw) // 2, (h - nh) // 2
        c.create_image(ox, oy, image=self._sheet_photo, anchor="nw")
        cw, ch, mg, sp = self.cells()
        cols, rows = se.grid_size(self.sheet.size, cw, ch, mg, sp)
        if 0 < cols * rows <= se.MAX_CELLS:
            for r in range(rows):
                for col in range(cols):
                    x0, y0, x1, y1 = se.cell_box(col, r, cw, ch, mg, sp)
                    c.create_rectangle(ox + x0 * s, oy + y0 * s, ox + x1 * s, oy + y1 * s, outline="#e11d48")
        self.view_info = (ox, oy, s)

    # ---------------------------------------------------------------- opening
    def confirm_discard(self, closing=False):
        """True when the frames may be replaced (or Paint closed): they are only a working copy until exported."""
        if not (self.dirty and self.frames):
            return True
        return messagebox.askyesno("Sprite frames", "You changed the sprite frames and haven't exported them.\n%s anyway?" %
                                   ("Close Paint" if closing else "Replace them"), parent=self)

    def open_dialog(self):
        path = filedialog.askopenfilename(parent=self, title="Open a sprite sheet", initialdir=self.paint.last_dir(), filetypes=TYPES)
        if path:
            self.open_sheet(path)

    def open_sheet(self, path):
        if not self.confirm_discard():
            return False
        try:
            with Image.open(path) as im:
                if getattr(im, "n_frames", 1) > 1:
                    frames = [f.convert("RGBA").copy() for f in ImageSequence.Iterator(im)][:MAX_FRAMES]
                    sheet = None
                else:
                    if im.width * im.height > 64_000_000:
                        raise ae.AnimError("That picture is too big to use as a sprite sheet.")
                    sheet, frames = ImageOps.exif_transpose(im).convert("RGBA"), None
        except (OSError, ValueError, ae.AnimError) as e:
            messagebox.showwarning("Sprite sheet", "Could not open this picture: %s" % (e if isinstance(e, ae.AnimError) else e.__class__.__name__),
                                   parent=self)
            return False
        self.paint.remember(dir=str(Path(path).parent))
        self.path = path
        self.player.stop()
        self.sheet = sheet
        if frames is not None:
            self.frames, self.dirty = frames, False
            self.refresh([0])
            self.say("Opened %d frames from an animated picture." % len(frames))
            return True
        guess = se.guess_cells(sheet)
        if guess:
            self.vars["cw"].set(str(guess[0]))
            self.vars["ch"].set(str(guess[1]))
        else:
            self.vars["cw"].set(str(min(sheet.width, 32)))
            self.vars["ch"].set(str(min(sheet.height, 32)))
        self.vars["margin"].set("0")
        self.vars["spacing"].set("0")
        if guess:
            self.cut(ask=False)
            self.say("Cut into %d frames using cells of %d x %d. Change the cell size and press Cut into frames to try again." %
                     (len(self.frames), guess[0], guess[1]))
        else:
            self.frames, self.dirty = [], False
            self.refresh([])
            self.say("I couldn't tell the cell size. Type it in (the red grid shows the cells) and press Cut into frames.")
        return True

    def guess(self):
        if self.sheet is None:
            self.say("Open a sprite sheet first.")
            return None
        g = se.guess_cells(self.sheet)
        if g is None:
            self.say("I couldn't tell the cell size - type it in.")
            return None
        self.vars["cw"].set(str(g[0]))
        self.vars["ch"].set(str(g[1]))
        self.draw_sheet()
        self.say("The cells look like %d x %d." % g)
        return g

    def cut(self, ask=True):
        if self.sheet is None:
            self.say("Open a sprite sheet first.")
            return False
        if ask and not self.confirm_discard():
            return False
        cw, ch, mg, sp = self.cells()
        try:
            cells = se.slice_grid(self.sheet, cw, ch, mg, sp, self.skip_empty.get())
        except se.SpriteError as e:
            messagebox.showwarning("Sprite sheet", str(e), parent=self)
            return False
        self.player.stop()
        self.frames, self.dirty = [im for _b, im in cells], False
        self.refresh([0] if self.frames else [])
        self.say("Cut into %d frame%s." % (len(self.frames), "" if len(self.frames) == 1 else "s"))
        return True

    def add_dialog(self):
        paths = filedialog.askopenfilenames(parent=self, title="Add pictures as frames", initialdir=self.paint.last_dir(), filetypes=TYPES)
        if paths:
            self.add_paths(list(paths))

    def add_paths(self, paths):
        try:
            pics = load_pictures(paths, MAX_FRAMES - len(self.frames))
        except ae.AnimError as e:
            messagebox.showwarning("Sprite sheet", str(e), parent=self)
            return False
        self.frames.extend(pics)
        self.dirty = True
        self.refresh([len(self.frames) - 1] if pics else None)
        self.say("Added %d frame%s." % (len(pics), "" if len(pics) == 1 else "s"))
        return True

    def add_blank(self):
        if len(self.frames) >= MAX_FRAMES:
            self.say("That is the most frames there can be (%d)." % MAX_FRAMES)
            return None
        size = self.frames[-1].size if self.frames else (self.cells()[0], self.cells()[1])
        self.frames.append(Image.new("RGBA", size, (0, 0, 0, 0)))
        self.dirty = True
        self.refresh([len(self.frames) - 1])
        return len(self.frames) - 1

    def load_frames(self, frames, fps=None, label="frames"):
        """Take over frames from somewhere else (the Animation tab)."""
        if not self.confirm_discard():
            return False
        self.player.stop()
        self.sheet, self.path = None, None
        self.frames, self.dirty = [f.convert("RGBA") for f in frames][:MAX_FRAMES], True
        if fps:
            self.vars["fps"].set(str(int(fps)))
        self.refresh([0] if self.frames else [])
        self.say("%d frames from the %s are ready." % (len(self.frames), label))
        return True

    # ---------------------------------------------------------------- editing the frames
    def edit_in_paint(self):
        sel = self._selected()
        if len(sel) != 1:
            self.say("Pick one frame to edit in Paint.")
            return False
        i = sel[0]
        img = self.frames[i]
        layers = []
        if i > 0:
            g = self.frames[i - 1]
            if g.size != img.size:
                canvas = Image.new("RGBA", img.size, (0, 0, 0, 0))
                canvas.paste(g, ((img.width - g.width) // 2, (img.height - g.height) // 2))
                g = canvas
            layers.append((GUIDE_NAME, g, 0.5, True))
        layers.append(("Sprite %d" % (i + 1), img.copy(), 1.0, False))
        orig = img
        return self.paint.open_linked("Sprite %d" % (i + 1), img.size, layers, lambda im: self._deliver(orig, i, im), "sprite sheet", self)

    def _deliver(self, orig, index, img):
        j = next((n for n, f in enumerate(self.frames) if f is orig), -1)
        if j < 0:
            j = index if index < len(self.frames) else -1
        if j < 0:
            messagebox.showinfo("Sprite sheet", "That frame isn't in the list any more.", parent=self.paint)
            return False
        self.frames[j] = img.convert("RGBA")
        self.dirty = True
        self.paint.show_mode(self)
        self.refresh([j])
        self.say("Frame %d updated." % (j + 1))
        return True

    def duplicate(self):
        sel = self._selected()
        if not sel or len(self.frames) + len(sel) > MAX_FRAMES:
            return
        for k, i in enumerate(sel):
            self.frames.insert(sel[-1] + 1 + k, self.frames[i].copy())
        self.dirty = True
        self.refresh([sel[-1] + 1 + k for k in range(len(sel))])

    def delete(self):
        sel = self._selected()
        if not sel:
            return
        for i in reversed(sel):
            del self.frames[i]
        self.dirty = True
        self.refresh([min(sel[0], len(self.frames) - 1)] if self.frames else [])

    def move(self, delta):
        sel = self._selected()
        if not sel:
            return
        order = list(range(len(self.frames)))
        for i in (reversed(sel) if delta > 0 else sel):
            j = i + delta
            if 0 <= j < len(order) and j not in sel:
                order[i], order[j] = order[j], order[i]
                sel = [j if s == i else s for s in sel]
        if order == list(range(len(self.frames))):
            return
        self.frames = [self.frames[k] for k in order]
        self.dirty = True
        self.refresh(sorted(sel))

    def transform(self, kind):
        sel = self._selected()
        if not sel:
            self.say("Pick the frames to change first.")
            return
        for i in sel:
            f = self.frames[i]
            if kind == "flip_h":
                self.frames[i] = ImageOps.mirror(f)
            elif kind == "flip_v":
                self.frames[i] = ImageOps.flip(f)
            elif kind == "rot":
                self.frames[i] = f.transpose(Image.ROTATE_270)
            elif kind == "clear":
                self.frames[i] = Image.new("RGBA", f.size, (0, 0, 0, 0))
        self.dirty = True
        self.refresh(sel)

    # ---------------------------------------------------------------- play
    def toggle_play(self):
        if self.player.playing:
            self.player.stop()
            self._player_done()
            return
        if not self.frames:
            self.say("There are no frames to play yet.")
            return
        self.player.play(0)
        self.play_btn.configure(text="■ Stop")

    def _player_done(self):
        self.play_btn.configure(text="▶ Play")
        sel = self._selected()
        self.player.show(sel[0] if sel else 0)

    # ---------------------------------------------------------------- export
    def _frames_to_export(self):
        sel = self._selected()
        return [self.frames[i] for i in sel] if len(sel) > 1 else list(self.frames)

    def export(self, kind, path=None):
        frames = self._frames_to_export()
        if not frames:
            self.say("There are no frames to export yet.")
            return False
        try:
            if kind == "frames":
                folder = path or filedialog.askdirectory(parent=self, title="Save the pictures into", initialdir=self.paint.last_dir())
                if not folder:
                    return False
                os.makedirs(folder, exist_ok=True)
                base = Path(self.path).stem if self.path else "sprite"
                for n, f in enumerate(frames):
                    f.save(os.path.join(folder, "%s_%03d.png" % (base, n + 1)))
                self.say("Saved %d pictures into %s." % (len(frames), folder))
                return True
            ext = ".gif" if kind == "gif" else ".png"
            if path is None:
                path = filedialog.asksaveasfilename(parent=self, title="Export", initialdir=self.paint.last_dir(),
                                                    initialfile=(Path(self.path).stem if self.path else "sprites") + ("" if kind == "gif" else "_sheet") + ext,
                                                    defaultextension=ext, filetypes=[("GIF" if kind == "gif" else "PNG", "*" + ext)])
                if not path:
                    return False
            if kind == "gif":
                anim = ae.Animation.from_images(frames, self._fps())
                anim.loop = self.loop.get()
                anim.export_gif(path)
            else:
                sheet, atlas = se.pack(frames, self._int("cols", 1, 1000, 8), padding=self._int("padding", 0, 64, 0),
                                       power_of_two=self.pot.get())
                sheet.save(path)
                if self.atlas.get():
                    with open(os.path.splitext(path)[0] + ".json", "w", encoding="utf-8") as fh:
                        fh.write(se.atlas_json(atlas, sheet.size, os.path.basename(path), self._fps()))
        except (se.SpriteError, ae.AnimError) as e:
            messagebox.showwarning("Sprite sheet", str(e), parent=self)
            return False
        except OSError as e:
            messagebox.showwarning("Sprite sheet", "Could not save: %s" % e, parent=self)
            return False
        self.paint.remember(dir=str(Path(path).parent))
        self.say("Saved %s." % Path(path).name)
        return True

    def to_animation(self):
        frames = self._frames_to_export()
        if not frames:
            self.say("There are no frames to send yet.")
            return False
        tab = self.paint.animation
        if not tab.confirm_discard():
            return False
        try:
            anim = ae.Animation.from_images(frames, self._fps())
        except ae.AnimError as e:
            messagebox.showwarning("Sprite sheet", str(e), parent=self)
            return False
        anim.dirty = True
        tab.player.stop()
        tab.anim, tab._thumbs, tab.layer, tab.sel = anim, {}, 1, 0
        tab.refresh()
        tab.say("%d frames from the sprite sheet." % anim.count)
        self.paint.show_mode(tab)
        return True

    def destroy(self):
        self.player.stop()
        super().destroy()
