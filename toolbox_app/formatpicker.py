"""A compact, scrollable list of format chips (grouped under small headings) for the File Converter. It has a fixed,
small height so that a long list of formats never pushes the rest of the window around: use the mouse wheel (or the
scroll bar) over it to move through the formats, click one to choose it."""
import tkinter as tk

from toolbox_app import dpi, theme

CHIP_FONT = ("Segoe UI", 9)
CHIP_FONT_ON = ("Segoe UI", 9, "bold")          # a bold button is drawn in the accent colour by the theme: that is "selected"
HEAD_FONT = ("Segoe UI", 8, "bold")


def bind_wheel(widget, scroll):
    """Make the mouse wheel over `widget` call scroll(steps) (negative = up). Works on Windows, macOS and Linux."""
    def wheel(event):
        if getattr(event, "num", None) == 4:
            steps = -1
        elif getattr(event, "num", None) == 5:
            steps = 1
        else:
            steps = -1 if event.delta > 0 else 1
            if abs(event.delta) >= 240:
                steps *= abs(event.delta) // 120
        scroll(steps)
        return "break"
    widget.bind("<MouseWheel>", wheel, add="+")
    widget.bind("<Button-4>", wheel, add="+")
    widget.bind("<Button-5>", wheel, add="+")


class FormatPicker(tk.Frame):
    def __init__(self, parent, on_change=None, height=100, columns_width=62):
        super().__init__(parent)
        self.on_change = on_change
        self.value = ""
        self._groups = []                                   # [(title, [format, ...])]
        self._chips = {}                                    # format -> button
        self._enabled = True
        self._cols = 0
        self._after = None
        self._chip_w = dpi.px(columns_width)
        self.canvas = tk.Canvas(self, height=dpi.px(height), highlightthickness=0, bd=0)
        self.scroll = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._scrolled)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas)
        self._window = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self._update_region())
        self.canvas.bind("<Configure>", self._resized)
        for w in (self, self.canvas, self.inner):
            bind_wheel(w, self.scroll_by)
        self.hint = None
        self.canvas.recolor = self._recolor                  # so the theme paints the box like the rest of the window
        self.empty_text = "Add files to start converting."
        self._empty_item = None
        self._empty_fg = "#888888"
        self.canvas.bind("<Configure>", lambda e: (self._resized(e), self._show_empty()), add=None)

    def _recolor(self, pal):
        try:
            self.canvas.configure(bg=pal["surface"])
            self.inner.configure(bg=pal["surface"])
            self._empty_fg = pal["muted"]
            self._show_empty()
        except tk.TclError:
            pass

    def _show_empty(self):
        try:
            if self._empty_item is not None:
                self.canvas.delete(self._empty_item)
                self._empty_item = None
            if not self._chips:
                self._empty_item = self.canvas.create_text(
                    max(self.canvas.winfo_width(), 2) // 2, max(self.canvas.winfo_height(), 2) // 2,
                    text=self.empty_text, fill=self._empty_fg, font=("Segoe UI", 10))
        except tk.TclError:
            pass

    # ---- scrolling
    def scroll_by(self, steps):
        if self._needs_scroll():
            self.canvas.yview_scroll(int(steps) * 2, "units")

    def _needs_scroll(self):
        try:
            return self.inner.winfo_reqheight() > self.canvas.winfo_height() + 1
        except tk.TclError:
            return False

    def _scrolled(self, first, last):
        self.scroll.set(first, last)
        if float(first) <= 0.0 and float(last) >= 1.0:
            if self.scroll.winfo_ismapped():
                self.scroll.pack_forget()
        elif not self.scroll.winfo_ismapped():
            self.scroll.pack(side="right", fill="y", before=self.canvas)

    def _update_region(self):
        self.canvas.configure(scrollregion=(0, 0, self.inner.winfo_reqwidth(), self.inner.winfo_reqheight()))

    # ---- content
    def set_options(self, groups, selected=None):
        """groups: [(title, [format, ...])]. Keeps the current choice when it is still there."""
        flat = [f for _t, fs in groups for f in fs]
        self._groups = [(t, list(fs)) for t, fs in groups if fs]
        if selected is None:
            selected = self.value
        self.value = selected if selected in flat else (flat[0] if flat else "")
        self._build()
        return self.value

    def _build(self):
        for child in self.inner.winfo_children():
            child.destroy()
        self._chips = {}
        self._cols = 0
        for title, formats in self._groups:
            head = tk.Label(self.inner, text=title.upper(), font=HEAD_FONT, anchor="w", fg="#666666")
            head._muted_head = True
            head.group = title
            bind_wheel(head, self.scroll_by)
            for f in formats:
                chip = tk.Button(self.inner, text=f.upper(), width=6, font=CHIP_FONT, padx=2, pady=1,
                                 command=lambda f=f: self.choose(f))
                chip.fmt = f
                bind_wheel(chip, self.scroll_by)
                self._chips[f] = chip
        self.relayout()
        self._paint()
        self._show_empty()
        try:
            theme.apply_theme_tree(self.inner, theme.LAST_PAL) if theme.LAST_PAL else None
            self._paint()
        except tk.TclError:
            pass

    def _resized(self, event):
        self.canvas.itemconfigure(self._window, width=event.width)
        if self._after is not None:
            self.after_cancel(self._after)
        self._after = self.after(40, self.relayout)

    def relayout(self):
        self._after = None
        width = max(self.canvas.winfo_width(), 1)
        cols = max(1, (width - 6) // (self._chip_w + 4))
        if width <= 1:
            cols = 8
        self._cols = cols
        row = 0
        for w in self.inner.winfo_children():
            w.grid_forget()
        for title, formats in self._groups:
            head = [w for w in self.inner.winfo_children() if getattr(w, "group", None) == title]
            if head:
                head[0].grid(row=row, column=0, columnspan=cols, sticky="w", padx=2, pady=(4 if row else 0, 1))
                row += 1
            for i, f in enumerate(formats):
                chip = self._chips.get(f)
                if chip is not None:
                    chip.grid(row=row + i // cols, column=i % cols, padx=2, pady=1, sticky="w")
            row += (len(formats) + cols - 1) // cols
        self.after_idle(self._update_region)

    # ---- choosing
    def choose(self, fmt, notify=True):
        if not self._enabled or fmt not in self._chips:
            return False
        self.value = fmt
        self._paint()
        if notify and self.on_change:
            self.on_change()
        return True

    def get(self):
        return self.value

    def set_enabled(self, enabled):
        self._enabled = bool(enabled)
        for chip in self._chips.values():
            chip.configure(state="normal" if enabled else "disabled")
        self._paint()

    def see(self, fmt):
        """Scroll so that this format's chip is visible."""
        chip = self._chips.get(fmt)
        if chip is None or not self._needs_scroll():
            return
        self.update_idletasks()
        total = max(self.inner.winfo_reqheight(), 1)
        self.canvas.yview_moveto(max(0.0, (chip.winfo_y() - 20) / total))

    def _paint(self):
        for f, chip in self._chips.items():
            on = f == self.value
            chip.configure(font=CHIP_FONT_ON if on else CHIP_FONT)
            if theme.LAST_PAL:
                try:
                    theme._style_button(chip, theme.LAST_PAL)
                except tk.TclError:
                    pass

    def formats(self):
        return [f for _t, fs in self._groups for f in fs]
