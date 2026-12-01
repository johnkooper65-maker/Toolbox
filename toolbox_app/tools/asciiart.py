"""ASCII Art Generator: pick a picture and see it as text. Copy it, or save it as .txt, .html or a picture."""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import resizer
from toolbox_app import ascii_engine as ae
from toolbox_app.core import BaseTool, load_config, save_config

SETTINGS_KEY = "asciiart"
PICTURES = [("Pictures", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff *.ico"), ("All files", "*.*")]
PREVIEW_FONT = "Consolas"
RENDER_DELAY_MS = 220


def _card(parent, grow=False):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="both" if grow else "x", expand=grow, padx=10, pady=(10, 10 if grow else 0))
    inner = tk.Frame(card)
    inner.pack(fill="both" if grow else "x", expand=grow, padx=14, pady=12)
    return inner


class AsciiArtTool(BaseTool):
    TITLE = "ASCII Art Generator"

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        cfg = cfg if isinstance(cfg, dict) else {}
        self.image = None
        self.source = ""
        self.result = None
        self._job = None
        self._token = 0
        self.pal = None
        body = self.body

        top = _card(body)
        tk.Label(top, text="Turn a picture into text", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x")
        row = tk.Frame(top)
        row.pack(fill="x", pady=(8, 0))
        tk.Button(row, text="Open picture...", command=self.open_picture).pack(side="left")
        tk.Button(row, text="Paste picture", command=self.paste_picture).pack(side="left", padx=6)
        self.file_label = tk.Label(row, text="No picture yet", anchor="w", fg="#666666")
        self.file_label.pack(side="left", padx=8, fill="x", expand=True)

        opts = _card(body)
        self.width_var = tk.IntVar(value=self._int(cfg.get("width"), 100, 20, ae.MAX_WIDTH))
        self.contrast_var = tk.DoubleVar(value=self._num(cfg.get("contrast"), 1.0, 0.2, 3.0))
        self.bright_var = tk.DoubleVar(value=self._num(cfg.get("brightness"), 1.0, 0.3, 2.5))
        self.font_var = tk.IntVar(value=self._int(cfg.get("font"), 6, 3, 16))
        self.invert_var = tk.BooleanVar(value=bool(cfg.get("invert", False)))
        self.color_var = tk.BooleanVar(value=bool(cfg.get("color", False)))
        self.dark_var = tk.BooleanVar(value=bool(cfg.get("dark", True)))
        self.discord_var = tk.BooleanVar(value=bool(cfg.get("discord", False)))
        self.nitro_var = tk.BooleanVar(value=bool(cfg.get("nitro", False)))
        self.charset_var = tk.StringVar(value=cfg.get("charset") if cfg.get("charset") in list(ae.CHARSETS) + [ae.CUSTOM]
                                        else ae.DEFAULT_CHARSET)
        self.custom_var = tk.StringVar(value=str(cfg.get("custom", " .:-=+*#%@")))
        grid = tk.Frame(opts)
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        for r, (text, var, lo, hi, step) in enumerate((("Width (characters)", self.width_var, 20, ae.MAX_WIDTH, 1),
                                                       ("Contrast", self.contrast_var, 0.2, 3.0, 0.05),
                                                       ("Brightness", self.bright_var, 0.3, 2.5, 0.05),
                                                       ("Preview text size", self.font_var, 3, 16, 1))):
            tk.Label(grid, text=text, anchor="w").grid(row=r, column=0, sticky="w", pady=2)
            sc = tk.Scale(grid, variable=var, from_=lo, to=hi, resolution=step, orient="horizontal", showvalue=True,
                          command=lambda v, name=text: self._changed(name == "Preview text size"))
            sc.grid(row=r, column=1, sticky="ew", padx=(10, 0))
            if r == 0:
                self.width_scale = sc
        crow = tk.Frame(opts)
        crow.pack(fill="x", pady=(6, 0))
        tk.Label(crow, text="Characters:").pack(side="left")
        self.charset_box = ttk.Combobox(crow, textvariable=self.charset_var, state="readonly", width=12,
                                        values=list(ae.CHARSETS) + [ae.CUSTOM])
        self.charset_box.pack(side="left", padx=6)
        self.charset_box.bind("<<ComboboxSelected>>", lambda e: self._changed())
        self.custom_entry = tk.Entry(crow, textvariable=self.custom_var, width=24)
        self.custom_entry.pack(side="left")
        self.custom_var.trace_add("write", lambda *a: self._changed() if self.charset_var.get() == ae.CUSTOM else None)
        self.ramp_label = tk.Label(crow, text="", fg="#666666")
        self.ramp_label.pack(side="left", padx=8)
        orow = tk.Frame(opts)
        orow.pack(fill="x", pady=(6, 0))
        for text, var in (("Invert", self.invert_var), ("Colour", self.color_var), ("Dark background", self.dark_var)):
            tk.Checkbutton(orow, text=text, variable=var, command=self._changed).pack(side="left", padx=(0, 12))
        drow = tk.Frame(opts)
        drow.pack(fill="x", pady=(6, 0))
        tk.Checkbutton(drow, text="Fit one Discord message", variable=self.discord_var,
                       command=self._changed).pack(side="left", padx=(0, 12))
        tk.Checkbutton(drow, text="Nitro (4000 characters)", variable=self.nitro_var,
                       command=self._nitro_changed).pack(side="left", padx=(0, 12))
        self.discord_note = tk.Label(drow, text="", fg="#666666", anchor="w")
        self.discord_note.pack(side="left", padx=4)

        out = _card(body, grow=True)                 # the result takes all the room the window has
        head = tk.Frame(out)
        head.pack(fill="x")
        self.info_label = tk.Label(head, text="", anchor="w", fg="#666666")
        self.info_label.pack(side="left")
        tk.Button(head, text="Save...", command=self.save_as).pack(side="right")
        tk.Button(head, text="Copy text", command=self.copy_text).pack(side="right", padx=6)
        box = tk.Frame(out)
        box.pack(fill="both", expand=True, pady=(8, 0))
        self.text = tk.Text(box, height=12, wrap="none", state="disabled", relief="flat", cursor="arrow")
        xs = ttk.Scrollbar(box, orient="horizontal", command=self.text.xview)
        ys = ttk.Scrollbar(box, orient="vertical", command=self.text.yview)
        self.text.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.text.pack(side="left", fill="both", expand=True)
        resizer.make_resizable(self.text, key="ascii.result", min_size=(200, 120), vertical=True, horizontal=False)
        self.grip = tk.Label(out, text="\u22ef  drag here to make the result taller  \u22ef", cursor="sb_v_double_arrow",
                             fg="#888888", font=("Segoe UI", 8))
        self.grip.pack(fill="x", pady=(2, 0))
        self.grip.bind("<ButtonPress-1>", self._grip_press)
        self.grip.bind("<B1-Motion>", self._grip_drag)
        self.grip.bind("<ButtonRelease-1>", self._grip_release)
        self.grip.bind("<Double-Button-1>", lambda e: self.text._resizer.reset())
        self.main_cards = [c.master for c in (top, opts, out)]
        self._update_font()
        self._update_ramp_state()
        self._update_discord_state()
        self.start_polling()

    # ---------------------------------------------------------------- the grip under the result
    def _grip_press(self, e):
        self.update_idletasks()
        self._grip = (e.y_root, self.text.winfo_height())

    def _grip_drag(self, e):
        g = getattr(self, "_grip", None)
        if g:
            self.text._resizer.set_size(self.text.winfo_width(), g[1] + e.y_root - g[0])

    def _grip_release(self, e):
        if getattr(self, "_grip", None):
            self._grip = None
            size = self.text._resizer.size()
            if size:
                resizer.remember("ascii.result", size)

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _int(value, default, lo, hi):
        try:
            return max(lo, min(hi, int(value)))
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _num(value, default, lo, hi):
        try:
            return max(lo, min(hi, float(value)))
        except (TypeError, ValueError):
            return default

    def settings(self):
        return {"width": int(self.width_var.get()), "contrast": round(float(self.contrast_var.get()), 2),
                "brightness": round(float(self.bright_var.get()), 2), "font": int(self.font_var.get()),
                "invert": bool(self.invert_var.get()), "color": bool(self.color_var.get()),
                "dark": bool(self.dark_var.get()), "charset": self.charset_var.get(),
                "custom": self.custom_var.get(), "discord": bool(self.discord_var.get()),
                "nitro": bool(self.nitro_var.get())}

    def _nitro_changed(self):
        """Nitro only means something for a picture that is fitted to one message, so ticking it turns that on."""
        if self.nitro_var.get() and not self.discord_var.get():
            self.discord_var.set(True)
        self._changed()

    def discord_limit(self):
        return ae.DISCORD_NITRO_LIMIT if self.nitro_var.get() else ae.DISCORD_LIMIT

    def _update_discord_state(self):
        """With the Discord option on, the width is picked for you: as big as one message allows."""
        on = bool(self.discord_var.get())
        self.width_scale.config(state="disabled" if on else "normal")
        self.discord_note.config(text=(f"Up to {self.discord_limit():,} characters. Copy text adds the ``` lines for Discord."
                                       if on else ""))
        if on and self.image is not None:
            try:
                self.width_var.set(ae.discord_width(self.image.size, self.discord_limit()))
            except ae.AsciiError as e:
                self.info_label.config(text=str(e))

    def _update_ramp_state(self):
        custom = self.charset_var.get() == ae.CUSTOM
        self.custom_entry.config(state="normal" if custom else "disabled")
        if custom:
            self.ramp_label.config(text="dark → light, as typed")
        else:
            self.ramp_label.config(text="")

    def _update_font(self):
        self.text.configure(font=(PREVIEW_FONT, int(self.font_var.get())))

    def _changed(self, font_only=False):
        if font_only:
            self._update_font()
            return
        self._update_ramp_state()
        self._update_discord_state()
        if self.image is None:
            return
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(RENDER_DELAY_MS, self.render)

    # ---------------------------------------------------------------- loading
    def set_image(self, image, label):
        self.image = image
        self.source = label
        self.file_label.config(text=label)
        self._update_discord_state()
        self.render()

    def open_picture(self, path=None):
        path = path or filedialog.askopenfilename(parent=self, title="Choose a picture", filetypes=PICTURES)
        if not path:
            return False
        try:
            im = ae.open_image(path)
        except ae.AsciiError as e:
            messagebox.showinfo("ASCII Art Generator", str(e), parent=self)
            return False
        self.set_image(im, Path(path).name)
        return True

    def paste_picture(self):
        try:
            from PIL import ImageGrab
            got = ImageGrab.grabclipboard()
        except Exception:                                   # noqa: BLE001 - no clipboard support on this system
            got = None
        if isinstance(got, list) and got:
            return self.open_picture(got[0])
        if got is not None and hasattr(got, "convert"):
            self.set_image(got.convert("RGB"), "Pasted picture")
            return True
        messagebox.showinfo("ASCII Art Generator", "There is no picture on the clipboard. Copy one first.", parent=self)
        return False

    # ---------------------------------------------------------------- converting + showing
    def render(self):
        self._job = None
        if self.image is None:
            return
        try:
            ramp = ae.ramp_for(self.charset_var.get(), self.custom_var.get())
        except ae.AsciiError as e:
            self.info_label.config(text=str(e))
            return
        self._update_discord_state()
        s = self.settings()
        self._token += 1
        token = self._token
        image = self.image

        def work():
            return ae.convert(image, width=s["width"], ramp=ramp, invert=s["invert"], contrast=s["contrast"],
                              brightness=s["brightness"], color=s["color"], dark_background=s["dark"])

        def done(result, error):
            if token != self._token:
                return                                    # a newer render is already on its way
            if error is not None:
                self.info_label.config(text=str(error) if isinstance(error, ae.AsciiError) else "That didn't work.")
                return
            self.result = result
            self.show(result)

        self.background(work, done)

    def show(self, result):
        dark = bool(self.dark_var.get())
        bg, fg = ("#000000", "#e6e6e6") if dark else ("#ffffff", "#111111")
        t = self.text
        t.configure(state="normal", bg=bg, fg=fg)
        t.delete("1.0", "end")
        colors = result.get("colors")
        made = set()
        for y, line in enumerate(result["lines"]):
            if not colors:
                t.insert("end", line + "\n")
                continue
            x = 0
            while x < len(line):
                tag = self._tag(colors[y][x], made)
                end = x + 1
                while end < len(line) and self._tag(colors[y][end], made) == tag:
                    end += 1
                t.insert("end", line[x:end], tag)
                x = end
            t.insert("end", "\n")
        t.configure(state="disabled")
        self.info_label.config(text=f"{result['width']} × {result['height']} characters")

    def _tag(self, rgb, made):
        r, g, b = (c >> 5 for c in rgb)
        name = f"c{r}{g}{b}"
        if name not in made:
            self.text.tag_configure(name, foreground="#%02x%02x%02x" % (r * 36 + 18, g * 36 + 18, b * 36 + 18))
            made.add(name)
        return name

    # ---------------------------------------------------------------- output
    def copy_text(self):
        if self.result is None:
            messagebox.showinfo("ASCII Art Generator", "Open a picture first.", parent=self)
            return False
        self.clipboard_clear()
        if self.discord_var.get():
            text = ae.discord_text(self.result)
            if len(text) > self.discord_limit():
                self.info_label.config(text="Too long for one Discord message. Turn the width down or pick another set.")
            else:
                self.info_label.config(text=f"Copied for Discord ({len(text)} of {self.discord_limit()} characters).")
        else:
            text = ae.to_text(self.result)
            self.info_label.config(text="Copied to the clipboard.")
        self.clipboard_append(text)
        return True

    def save_as(self, path=None):
        if self.result is None:
            messagebox.showinfo("ASCII Art Generator", "Open a picture first.", parent=self)
            return False
        stem = Path(self.source).stem if self.source and self.source != "Pasted picture" else "ascii-art"
        path = path or filedialog.asksaveasfilename(
            parent=self, title="Save the ASCII art", defaultextension=".txt", initialfile=f"{stem}-ascii.txt",
            filetypes=[("Text", "*.txt"), ("Web page (keeps colours)", "*.html"), ("Picture", "*.png")])
        if not path:
            return False
        try:
            ae.save(self.result, path, dark=bool(self.dark_var.get()))
        except ae.AsciiError as e:
            messagebox.showinfo("ASCII Art Generator", str(e), parent=self)
            return False
        self.info_label.config(text=f"Saved to {path}")
        return True

    def apply_theme_extras(self, pal):
        self.pal = pal
        if self.result is not None:
            self.show(self.result)

    def _save_settings(self):
        try:
            save_config({SETTINGS_KEY: self.settings()})
        except Exception:                                   # noqa: BLE001
            pass

    def go_back(self):
        self._save_settings()
        super().go_back()

    def destroy(self):
        self._save_settings()
        super().destroy()
