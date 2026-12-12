"""PDF Editor: open a PDF, change its text, add notes / drawings / pictures / signatures, fill in forms,
and rearrange, split or join pages.  The real work is in toolbox_app/pdf_engine.py."""
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from PIL import ImageTk

from toolbox_app import ocr_tab
from toolbox_app import pdf_engine as pe
from toolbox_app import dpi, theme
from toolbox_app import wordedit
from toolbox_app.core import BaseTool, load_config, log_error, open_folder, save_config

SETTINGS_KEY = "pdfeditor"
PAD = 14                                   # space around the page in the viewer
PX_PER_PT = 96 / 72                        # 100% zoom = what you'd see on a normal screen
ZOOMS = [0.25, 0.4, 0.5, 0.67, 0.8, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0]
THUMB_W = 104
SWATCHES = ["#000000", "#d91a1a", "#1a4dd9", "#1f9d47", "#ffe600", "#ff8c00", "#ffffff"]
TK_FAMILY = {"helv": "Helvetica", "tiro": "Times New Roman", "cour": "Courier New", "unicode": "Arial"}
PIC_TYPES = [("Pictures", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff"), ("All files", "*.*")]

# id, label, hint
TOOLS = [
    ("select", "Select", "Click a note, drawing or form field to pick it. Press Delete to remove it, Enter or double-click to edit its text."),
    ("edittext", "Edit text", "Click a line of text on the page, change it, then press Enter."),
    ("text", "Add text", "Drag a box (or just click) where the text should go. Ctrl+Enter places it, Esc cancels."),
    ("picture", "Picture", "Drag a box (or click) to place your picture."),
    ("signature", "Signature", "Pick a photo or scan of your signature - the white background is removed. Drag a box (or click) to place it."),
    ("highlight", "Highlight", "Drag over text to highlight it - or click a single word."),
    ("underline", "Underline", "Drag over text to underline it - or click a single word."),
    ("strike", "Strike-out", "Drag over text to cross it out - or click a single word."),
    ("ink", "Draw", "Hold the mouse button and draw freely."),
    ("rect", "Box", "Drag to draw a rectangle."),
    ("ellipse", "Circle", "Drag to draw a circle / oval."),
    ("arrow", "Arrow", "Drag from the tail to the point."),
    ("line", "Line", "Drag to draw a straight line."),
    ("cover", "White-out", "Drag over something to hide it under a solid box (the colour is yours to pick). "
                           "The hidden content stays in the file - use Redact to delete it for good."),
    ("redact", "Redact", "Drag over text or pictures to black them out AND delete them from the file for good."),
]
HINTS = {t[0]: t[2] for t in TOOLS}
LABELS = {t[0]: t[1] for t in TOOLS}
USES_COLOR = {"edittext", "text", "highlight", "underline", "strike", "ink", "rect", "ellipse", "arrow", "line", "cover"}
USES_FONT = {"edittext", "text"}
USES_WIDTH = {"ink", "rect", "ellipse", "arrow", "line"}
USES_PICTURE = {"picture", "signature"}
DEFAULT_OPTS = {"edittext": {"color": "#000000", "size": 12}, "text": {"color": "#000000", "size": 12},
                "highlight": {"color": "#ffe600", "size": 2}, "underline": {"color": "#d91a1a", "size": 2},
                "strike": {"color": "#d91a1a", "size": 2}, "ink": {"color": "#1a4dd9", "size": 2},
                "rect": {"color": "#d91a1a", "size": 2}, "ellipse": {"color": "#d91a1a", "size": 2},
                "arrow": {"color": "#d91a1a", "size": 2}, "line": {"color": "#d91a1a", "size": 2},
                "cover": {"color": "#ffffff", "size": 2}}


class _ViewCanvas(tk.Canvas):
    """A canvas that follows the theme and scrolls with the mouse wheel when the pointer is over it."""
    _own_bg = True

    def __init__(self, parent, tool, **kw):
        super().__init__(parent, **kw)
        self.tool = tool

    def recolor(self, pal):
        self.configure(bg=theme.mix(pal["bg"], pal["fg"], 0.10))

    def scroll_by(self, n):
        return self.tool.wheel(self, n)


def ask_form(owner, title, fields, ok="OK", pal=None):
    """A small modal form.  fields: [(key, kind, label, default, extra)]; kind = entry | password | combo | check | note.
    Returns {key: value} or None if cancelled."""
    top = tk.Toplevel(owner)
    top.title(title)
    top.transient(owner.winfo_toplevel())
    top.resizable(False, False)
    result = {}
    vars_ = {}
    body = tk.Frame(top)
    body.pack(fill="both", expand=True, padx=16, pady=14)
    first = None
    for row, (key, kind, label, default, extra) in enumerate(fields):
        if kind == "note":
            tk.Label(body, text=label, justify="left", anchor="w", wraplength=380, fg="#666666").grid(
                row=row, column=0, columnspan=2, sticky="w", pady=(0, 8))
            continue
        if kind == "check":
            v = tk.BooleanVar(value=bool(default))
            tk.Checkbutton(body, text=label, variable=v).grid(row=row, column=0, columnspan=2, sticky="w", pady=3)
        else:
            tk.Label(body, text=label, anchor="w").grid(row=row, column=0, sticky="w", pady=4, padx=(0, 10))
            v = tk.StringVar(value=str(default))
            if kind == "combo":
                w = ttk.Combobox(body, textvariable=v, values=list(extra or []), state="readonly", width=26)
            else:
                w = tk.Entry(body, textvariable=v, width=30, show="•" if kind == "password" else "")
            w.grid(row=row, column=1, sticky="we", pady=4)
            first = first or w
        vars_[key] = v
    bar = tk.Frame(top)
    bar.pack(fill="x", padx=16, pady=(0, 14))

    def accept(_e=None):
        for k, v in vars_.items():
            result[k] = v.get()
        top.destroy()

    def cancel(_e=None):
        result.clear()
        top.destroy()

    tk.Button(bar, text=ok, width=12, font=("Segoe UI", 10, "bold"), command=accept).pack(side="right")
    tk.Button(bar, text="Cancel", width=10, command=cancel).pack(side="right", padx=8)
    top.bind("<Return>", accept)
    top.bind("<Escape>", cancel)
    top.protocol("WM_DELETE_WINDOW", cancel)
    theme.apply_theme_tree(top, pal or theme.PALETTES["light"])
    top.update_idletasks()
    try:
        root = owner.winfo_toplevel()
        top.geometry(f"+{root.winfo_rootx() + (root.winfo_width() - top.winfo_reqwidth()) // 2}"
                     f"+{root.winfo_rooty() + max(40, (root.winfo_height() - top.winfo_reqheight()) // 3)}")
    except tk.TclError:
        pass
    top.grab_set()
    if first is not None:
        first.focus_set()
    owner.wait_window(top)
    return dict(result) if result else None


TEXT_EXTS = {".txt", ".md", ".log", ".ini", ".cfg", ".conf", ".json", ".xml", ".csv", ".tsv", ".yaml", ".yml", ".toml",
             ".bat", ".cmd", ".ps1", ".py", ".js", ".html", ".htm", ".css", ".c", ".h", ".cpp", ".java", ".sql", ".srt"}


class TextHost:
    """What the Toolbox text editor needs from the window it sits in: here a tab of the File editors tool."""
    fullscreen = False

    def __init__(self, tool):
        self.tool = tool
        self.root = tool.winfo_toplevel()

    def close(self):                           # the last document was closed: leave a blank one, the tab stays
        view = getattr(self.tool, "txt", None)
        if view is not None and view.alive:
            view.new_doc()

    def toggle_fullscreen(self):
        pass

    def set_title(self, text):
        self.tool.update_title(text)


class PdfEditorTool(BaseTool):
    TITLE = "File editors"
    TABS = [("pdf", "PDF"), ("word", "Word"), ("txt", "Text"), ("ocr", "OCR")]

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.pal = theme.PALETTES["light"]
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.doc = None
        self.cur, self.sel, self.anchor = 0, {0}, 0
        self.zoom, self.fit = 1.0, True
        self.photo, self.ox, self.oy, self.s = None, PAD, PAD, PX_PER_PT
        self.opts = {k: dict(v) for k, v in DEFAULT_OPTS.items()}
        self.family, self.bold, self.italic = tk.StringVar(value=pe.FONT_FAMILIES[0][1]), tk.BooleanVar(), tk.BooleanVar()
        self.tool = tk.StringVar(value="select")
        self.size_var = tk.StringVar(value="12")
        self.pic_path = {}
        self.drag = None
        self.editor = None
        self.selected = None               # the selected note / drawing (dict from engine.annots)
        self.hits, self.hit_i, self.hit_text = [], -1, ""
        self.thumb_cache, self.t_y, self.t_total = {}, [], 0
        self._redact_ok = False
        self._key_ids = []
        self._fit_after = self._thumb_after = self._wheel_block = None
        self._last_size = (0, 0)
        self._build()
        self._bind_keys()
        self.after(60, lambda: self.winfo_exists() and self.text_active() and self.ensure_text_editor())
        self.set_tool("select", ask=False)
        self.show_placeholder()
        self.update_buttons()

    # ------------------------------------------------------------------ building the window
    def _build(self):
        self.nb = ttk.Notebook(self.body)
        self.nb.pack(fill="both", expand=True)
        self.pdf_tab, self.word_tab, self.txt_tab = tk.Frame(self.nb), tk.Frame(self.nb), tk.Frame(self.nb)
        self.nb.add(self.pdf_tab, text="  PDF  ")
        self.nb.add(self.word_tab, text="  Word  ")
        self.nb.add(self.txt_tab, text="  Text  ")
        self.ocr_tab = tk.Frame(self.nb)
        self.nb.add(self.ocr_tab, text="  OCR  ")
        self.ocr = ocr_tab.OcrTab(self.ocr_tab, self)
        self.txt = None                                         # the text editor is built the first time its tab is shown
        self.register_tabs(self.nb, [("pdf", self.pdf_tab), ("word", self.word_tab), ("txt", self.txt_tab),
                                   ("ocr", self.ocr_tab)])
        self.nb.bind("<<NotebookTabChanged>>", lambda e: (self.ensure_text_editor() if self.text_active() else None,
                                                          self.update_title()), add="+")
        b = self.pdf_tab
        bar = tk.Frame(b)
        bar.pack(fill="x", padx=10, pady=(8, 0))
        self.open_btn = tk.Button(bar, text="Open...", width=8, command=self.open_dialog)
        self.save_btn = tk.Button(bar, text="Save", width=7, font=("Segoe UI", 10, "bold"), command=self.save)
        self.saveas_btn = tk.Button(bar, text="Save as...", width=9, command=self.save_as)
        self.undo_btn = tk.Button(bar, text="Undo", width=6, command=self.undo)
        self.redo_btn = tk.Button(bar, text="Redo", width=6, command=self.redo)
        for i, w in enumerate((self.open_btn, self.save_btn, self.saveas_btn)):
            w.pack(side="left", padx=(0, 4))
        tk.Frame(bar, width=10).pack(side="left")
        self.undo_btn.pack(side="left", padx=(0, 4))
        self.redo_btn.pack(side="left", padx=(0, 4))
        tk.Frame(bar, width=10).pack(side="left")
        self.pages_menu_btn = tk.Menubutton(bar, text="Pages  ▾", relief="flat", padx=10, pady=3, cursor="hand2")
        self.pages_menu = tk.Menu(self.pages_menu_btn, tearoff=0)
        self.pages_menu_btn.configure(menu=self.pages_menu)
        self.pages_menu_btn.pack(side="left", padx=(0, 4))
        self.doc_menu_btn = tk.Menubutton(bar, text="Document  ▾", relief="flat", padx=10, pady=3, cursor="hand2")
        self.doc_menu = tk.Menu(self.doc_menu_btn, tearoff=0)
        self.doc_menu_btn.configure(menu=self.doc_menu)
        self.doc_menu_btn.pack(side="left")
        self._fill_menus()

        # tools
        self.tools_frame = tk.Frame(b, height=34)
        self.tools_frame.pack(fill="x", padx=10, pady=(8, 0))
        self.tools_frame.pack_propagate(False)
        self.tool_buttons = {}
        for tid, label, _hint in TOOLS:
            btn = tk.Button(self.tools_frame, text=label, padx=9, pady=3, command=lambda t=tid: self.set_tool(t))
            self.tool_buttons[tid] = btn
        self.tools_frame.bind("<Configure>", self._reflow_tools)

        # options for the chosen tool
        self.opt = tk.Frame(b)
        self.opt.pack(fill="x", padx=10, pady=(6, 0))
        self.g_font = tk.Frame(self.opt)
        tk.Label(self.g_font, text="Font:").pack(side="left")
        self.font_box = ttk.Combobox(self.g_font, textvariable=self.family, state="readonly", width=22,
                                     values=[n for _k, n in pe.FONT_FAMILIES])
        self.font_box.pack(side="left", padx=(4, 4))
        tk.Checkbutton(self.g_font, text="Bold", variable=self.bold).pack(side="left")
        tk.Checkbutton(self.g_font, text="Italic", variable=self.italic).pack(side="left", padx=(0, 8))
        self.g_size = tk.Frame(self.opt)
        self.size_label = tk.Label(self.g_size, text="Size:")
        self.size_label.pack(side="left")
        self.size_spin = tk.Spinbox(self.g_size, from_=1, to=200, width=4, textvariable=self.size_var,
                                    command=self._size_changed)
        self.size_spin.pack(side="left", padx=(4, 10))
        self.size_var.trace_add("write", lambda *a: self._size_changed())
        self.g_color = tk.Frame(self.opt)
        tk.Label(self.g_color, text="Colour:").pack(side="left")
        self.swatch = tk.Canvas(self.g_color, width=len(SWATCHES) * 24 + 30, height=24, highlightthickness=0, cursor="hand2")
        self.swatch.pack(side="left", padx=(4, 0))
        self.swatch.bind("<Button-1>", self._swatch_click)
        self.g_pic = tk.Frame(self.opt)
        self.pic_btn = tk.Button(self.g_pic, text="Choose picture...", command=lambda: self.choose_picture(self.tool.get()))
        self.pic_btn.pack(side="left", padx=(0, 8))
        info = tk.Frame(b)
        info.pack(fill="x", padx=10, pady=(6, 0))
        tk.Label(info, text="Find:").pack(side="left")
        self.find_var = tk.StringVar()
        self.find_entry = tk.Entry(info, textvariable=self.find_var, width=20)
        self.find_entry.pack(side="left", padx=(4, 4))
        self.find_prev_btn = tk.Button(info, text="◀", width=3, command=lambda: self.find(-1))
        self.find_next_btn = tk.Button(info, text="▶", width=3, command=lambda: self.find(1))
        self.find_prev_btn.pack(side="left", padx=(0, 2))
        self.find_next_btn.pack(side="left")
        self.find_count = tk.Label(info, text="", width=10, anchor="w", fg="#666666")
        self.find_count.pack(side="left", padx=(6, 12))
        self.find_entry.bind("<Return>", lambda e: self.find(1))
        self.find_var.trace_add("write", lambda *a: self._find_edited())
        self.hint = tk.Label(info, anchor="w", justify="left", wraplength=440, fg="#555555")
        self.hint.pack(side="left", fill="x", expand=True)
        info.bind("<Configure>", lambda e: self.hint.configure(wraplength=max(200, e.width - 480)))

        # the working area: page thumbnails + the page
        main = tk.Frame(b)
        main.pack(fill="both", expand=True, padx=10, pady=(8, 0))
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)
        left = tk.Frame(main)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        self.tcanvas = _ViewCanvas(left, self, width=THUMB_W + 24, height=300, highlightthickness=0, bd=0)
        tsb = ttk.Scrollbar(left, orient="vertical", command=self.tcanvas.yview)
        self.tcanvas.configure(yscrollcommand=lambda a, b_: (tsb.set(a, b_), self._thumbs_soon()))
        self.tcanvas.pack(side="left", fill="y", expand=True)
        tsb.pack(side="left", fill="y")
        self.tcanvas.bind("<Button-1>", self._thumb_click)
        self.tcanvas.bind("<Control-Button-1>", lambda e: self._thumb_click(e, ctrl=True))
        self.tcanvas.bind("<Shift-Button-1>", lambda e: self._thumb_click(e, shift=True))
        self.tcanvas.bind("<Configure>", lambda e: self._thumbs_soon())
        self.tcanvas.bind("<Button-3>", self._thumb_menu)

        right = tk.Frame(main)
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        self.canvas = _ViewCanvas(right, self, width=560, height=300, highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(right, orient="vertical", command=self.canvas.yview)
        self.hsb = ttk.Scrollbar(right, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.vsb.set, xscrollcommand=self.hsb.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vsb.grid(row=0, column=1, sticky="ns")
        self.hsb.grid(row=1, column=0, sticky="we")
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Double-Button-1>", self._double)
        self.canvas.bind("<Configure>", self._canvas_resized)
        self.canvas.bind("<Control-MouseWheel>", lambda e: self._ctrl_wheel(1 if e.delta > 0 else -1))
        self.canvas.bind("<Control-Button-4>", lambda e: self._ctrl_wheel(1))
        self.canvas.bind("<Control-Button-5>", lambda e: self._ctrl_wheel(-1))

        # status line: page, zoom, messages
        st = tk.Frame(b)
        st.pack(fill="x", padx=10, pady=(6, 8))
        self.prev_btn = tk.Button(st, text="◀", width=3, command=lambda: self.goto(self.cur - 1))
        self.page_var = tk.StringVar(value="")
        self.page_entry = tk.Entry(st, textvariable=self.page_var, width=5, justify="center")
        self.page_total = tk.Label(st, text="/ 0")
        self.next_btn = tk.Button(st, text="▶", width=3, command=lambda: self.goto(self.cur + 1))
        self.prev_btn.pack(side="left")
        self.page_entry.pack(side="left", padx=4)
        self.page_total.pack(side="left")
        self.next_btn.pack(side="left", padx=(4, 12))
        self.page_entry.bind("<Return>", self._page_entered)
        self.zoom_out_btn = tk.Button(st, text="−", width=3, command=lambda: self.zoom_step(-1))
        self.zoom_label = tk.Label(st, text="100%", width=6)
        self.zoom_in_btn = tk.Button(st, text="+", width=3, command=lambda: self.zoom_step(1))
        self.fit_btn = tk.Button(st, text="Fit width", command=self.zoom_fit)
        self.zoom_out_btn.pack(side="left")
        self.zoom_label.pack(side="left")
        self.zoom_in_btn.pack(side="left")
        self.fit_btn.pack(side="left", padx=(6, 12))
        self.status = tk.Label(st, text="", anchor="w", fg="#555555")
        self.status.pack(side="left", fill="x", expand=True)
        self.word = wordedit.WordEditor(self.word_tab, self)
        self.word.pack(fill="both", expand=True)

    def _fill_menus(self):
        m = self.pages_menu
        m.delete(0, "end")
        for label, cmd in (("Rotate left", lambda: self.rotate(-90)), ("Rotate right", lambda: self.rotate(90)),
                           ("Delete page(s)", self.delete_pages), (None, None),
                           ("Move up", lambda: self.move(-1)), ("Move down", lambda: self.move(1)),
                           ("Duplicate", self.duplicate), (None, None),
                           ("Insert a blank page after this one", self.insert_blank),
                           ("Insert pages from another PDF...", self.insert_pdf), (None, None),
                           ("Save the selected pages as a new PDF...", self.extract),
                           ("Split this PDF into several files...", self.split),
                           ("Save pages as pictures...", self.export_images)):
            if label is None:
                m.add_separator()
            else:
                m.add_command(label=label, command=cmd)
        d = self.doc_menu
        d.delete(0, "end")
        d.add_command(label="Document properties...", command=self.properties)
        d.add_command(label="Set a password...", command=self.set_password)
        d.add_command(label="Remove the password", command=self.remove_password)
        d.add_separator()
        d.add_command(label="Join PDF files...", command=self.join_dialog)

    # ------------------------------------------------------------------ theme
    def apply_theme_extras(self, pal):
        self.pal = pal
        try:
            self.word.restyle(pal)
        except (AttributeError, tk.TclError):
            pass
        for m in (self.pages_menu, self.doc_menu):
            m.configure(bg=pal["surface"], fg=pal["fg"], activebackground=pal["accent"], activeforeground=pal["accent_fg"],
                        bd=0, relief="flat")
        for mb in (self.pages_menu_btn, self.doc_menu_btn):
            mb.configure(bg=pal["button"], fg=pal["fg"], activebackground=pal["button_hover"], activeforeground=pal["fg"], bd=0)
        self.swatch.configure(bg=pal["bg"])
        self._paint_tools()
        self._draw_swatches()
        self.tcanvas.recolor(pal)
        self.canvas.recolor(pal)
        self.thumb_cache.clear()
        if self.doc is None:
            self.show_placeholder()
        else:
            self._draw_thumbs()
            self.draw_overlays()

    def _paint_tools(self):
        pal = self.pal
        for tid, btn in self.tool_buttons.items():
            on = tid == self.tool.get()
            btn._base_bg = pal["accent"] if on else pal["button"]
            btn._hover_bg = pal["accent_hover"] if on else pal["button_hover"]
            btn.configure(bg=btn._base_bg, fg=pal["accent_fg"] if on else pal["fg"], activebackground=btn._hover_bg,
                          activeforeground=pal["accent_fg"] if on else pal["fg"], relief="flat", bd=0, cursor="hand2")

    def _reflow_tools(self, event=None):
        w = self.tools_frame.winfo_width()
        if w < 50:
            return
        x = y = rowh = 0
        for btn in self.tool_buttons.values():
            bw, bh = btn.winfo_reqwidth() + 4, btn.winfo_reqheight() + 4
            if x + bw > w and x > 0:
                x, y, rowh = 0, y + rowh, 0
            btn.place(x=x, y=y)
            x += bw
            rowh = max(rowh, bh)
        need = y + rowh
        if int(self.tools_frame.cget("height")) != need:
            self.tools_frame.configure(height=need)

    # ------------------------------------------------------------------ keys
    def _bind_keys(self):
        top = self.winfo_toplevel()

        def typing():
            try:
                return top.focus_get().winfo_class() in ("Entry", "Text", "TEntry", "Spinbox", "TCombobox")
            except (AttributeError, KeyError, tk.TclError):
                return False

        def bind(seq, fn, always=False):
            def run(e):
                if not self.winfo_exists() or not self.winfo_ismapped() or not self.is_foreground():
                    return None
                if self.word_active() or self.text_active():   # the Word and Text tabs have their own keys
                    return None
                if not always and typing():
                    return None
                fn()
                return "break"
            self._key_ids.append((seq, top.bind(seq, run, add="+")))

        bind("<Control-o>", self.open_dialog, True)
        bind("<Control-s>", self.save, True)
        bind("<Control-Shift-S>", self.save_as, True)
        bind("<Control-z>", self.undo)
        bind("<Control-y>", self.redo)
        bind("<Control-f>", lambda: (self.find_entry.focus_set(), self.find_entry.select_range(0, "end")), True)
        bind("<Delete>", self.delete_selection)
        bind("<Prior>", lambda: self.goto(self.cur - 1))
        bind("<Next>", lambda: self.goto(self.cur + 1))
        bind("<Escape>", self._escape)

    def _unbind_keys(self):
        try:
            top = self.winfo_toplevel()
            for seq, fid in self._key_ids:
                top.unbind(seq, fid)
        except tk.TclError:
            pass
        self._key_ids = []

    def _escape(self):
        if self.editor:
            self.close_editor()
        elif self.selected:
            self.selected = None
            self.draw_overlays()
        elif self.tool.get() != "select":
            self.set_tool("select")

    # ------------------------------------------------------------------ helpers
    def say(self, text):
        self.status.configure(text=text)

    def busy(self, on=True):
        try:
            self.winfo_toplevel().configure(cursor="watch" if on else "")
            self.update_idletasks()
        except tk.TclError:
            pass

    def warn(self, text, title="PDF Editor"):
        messagebox.showwarning(title, text, parent=self)

    def run(self, fn, *args, **kw):
        """Call an engine function; show a friendly message instead of crashing.  Returns (True, result) or (False, None)."""
        try:
            return True, fn(*args, **kw)
        except pe.PdfError as exc:
            self.warn(str(exc))
        except Exception as exc:                        # noqa: BLE001
            log_error()
            self.warn(f"Something went wrong: {exc}")
        return False, None

    def remember(self, **kw):
        self.cfg.update(kw)
        save_config({SETTINGS_KEY: self.cfg})

    def last_dir(self):
        d = self.cfg.get("dir")
        return d if d and Path(d).is_dir() else str(Path.home())

    def name(self):
        if self.doc and self.doc.path:
            return self.doc.path.name
        if self.doc and self.doc.suggested:
            return self.doc.suggested.name
        return "Untitled.pdf"

    def word_active(self):
        try:
            return self.nb.select() == str(self.word_tab)
        except (tk.TclError, AttributeError):
            return False

    def remember_open(self, path):
        recent = [str(path)] + [p for p in self.cfg.get("recent", []) if p != str(path)]
        self.remember(dir=str(Path(path).parent), recent=recent[:8])

    def text_active(self):
        try:
            return self.nb.select() == str(self.txt_tab)
        except (tk.TclError, AttributeError):
            return False

    def ensure_text_editor(self, path=None):
        """The Text tab's editor (the Toolbox text editor), created when the tab is first shown or a text file is opened."""
        if self.txt is None or not self.txt.alive:
            from toolbox_app import texteditor
            self.txt = texteditor.EditorView(self.txt_tab, TextHost(self), None)
        if path is not None:
            self.txt.open_path(path)
        return self.txt

    def update_title(self, text=None):
        if text is not None:                                        # the text editor gave its own title
            try:
                self.title_label.configure(text=text)
                self.winfo_toplevel().title(f"Toolbox - {text}")
            except tk.TclError:
                pass
            return
        if self.text_active() and self.txt is not None:
            d = self.txt.cur
            return self.update_title(f"Text editor - {d.title}{' *' if d.modified else ''}" if d else "Text editor")
        if self.word_active() and getattr(self, "word", None) is not None:
            t = f"Word Editor - {self.word.name()}{' *' if self.word.dirty else ''}"
        else:
            t = f"PDF Editor - {self.name()}{' *' if self.doc and self.doc.dirty else ''}" if self.doc else "PDF Editor"
        try:
            self.title_label.configure(text=t)
            self.winfo_toplevel().title(f"Toolbox - {t}")
        except tk.TclError:
            pass

    def update_buttons(self):
        has = self.doc is not None
        st = "normal" if has else "disabled"
        for w in (self.saveas_btn, self.find_entry, self.find_next_btn, self.find_prev_btn, self.prev_btn, self.next_btn,
                  self.page_entry, self.zoom_in_btn, self.zoom_out_btn, self.fit_btn, self.pages_menu_btn, self.doc_menu_btn):
            w.configure(state=st)
        self.save_btn.configure(state="normal" if has and (self.doc.dirty or self.doc.path is None) else "disabled")
        self.undo_btn.configure(state="normal" if has and self.doc.can_undo else "disabled")
        self.redo_btn.configure(state="normal" if has and self.doc.can_redo else "disabled")
        for k, b in self.tool_buttons.items():
            b.configure(state=st)
        if has:
            self.doc_menu.entryconfigure("Remove the password", state="normal" if self.doc.locked else "disabled")
        self.page_total.configure(text=f"/ {self.doc.page_count}" if has else "/ 0")
        self.page_var.set(str(self.cur + 1) if has else "")
        self.zoom_label.configure(text=f"{round(self.zoom * 100)}%" if has else "")
        self.update_title()

    # ------------------------------------------------------------------ tools & options
    def set_tool(self, tid, ask=True):
        self.close_editor()
        if tid in USES_PICTURE and ask and not self.pic_path.get(tid):
            if not self.choose_picture(tid):
                if self.tool.get() in USES_PICTURE or self.tool.get() == tid:
                    tid = "select"
                else:
                    return
        self.tool.set(tid)
        self.selected = None if tid != "select" else self.selected
        self._show_options(tid)
        self._paint_tools()
        self.canvas.configure(cursor={"select": "arrow", "edittext": "xterm"}.get(tid, "crosshair"))
        self.say("")
        self.draw_overlays()

    def _show_options(self, tid):
        for g in (self.g_font, self.g_size, self.g_color, self.g_pic):
            g.pack_forget()
        if tid in USES_FONT:
            self.g_font.pack(side="left")
        if tid in USES_FONT or tid in USES_WIDTH:
            self.size_label.configure(text="Size:" if tid in USES_FONT else "Thickness:")
            self._loading = True
            self.size_var.set(str(self.opts[tid]["size"]))
            self._loading = False
            self.g_size.pack(side="left")
        if tid in USES_COLOR:
            self.g_color.pack(side="left", padx=(0, 10))
        if tid in USES_PICTURE:
            self.g_pic.pack(side="left")
        self.hint.configure(text=HINTS[tid])
        self._draw_swatches()

    def _size_changed(self):
        if getattr(self, "_loading", False):
            return
        t = self.tool.get()
        try:
            n = int(float(self.size_var.get()))
        except ValueError:
            return
        if t in self.opts and 1 <= n <= 400:
            self.opts[t]["size"] = n

    def _cur_color(self):
        return self.opts.get(self.tool.get(), {}).get("color", "#000000")

    def _draw_swatches(self):
        c = self.swatch
        c.delete("all")
        cur = self._cur_color().lower()
        ring = self.pal["fg"]
        for i, col in enumerate(SWATCHES):
            x = 2 + i * 24
            c.create_rectangle(x, 3, x + 18, 21, fill=col, outline=self.pal["border"])
            if col == cur:
                c.create_rectangle(x - 2, 1, x + 20, 23, outline=ring, width=2)
        x = 2 + len(SWATCHES) * 24
        custom = cur not in SWATCHES
        c.create_rectangle(x, 3, x + 26, 21, fill=cur if custom else self.pal["button"], outline=self.pal["border"])
        c.create_text(x + 13, 12, text="" if custom else "...", fill=self.pal["fg"])
        if custom:
            c.create_rectangle(x - 2, 1, x + 28, 23, outline=ring, width=2)

    def _swatch_click(self, e):
        t = self.tool.get()
        if t not in self.opts:
            return
        i = (e.x - 2) // 24
        if 0 <= i < len(SWATCHES):
            self.opts[t]["color"] = SWATCHES[i]
        else:
            res = colorchooser.askcolor(color=self.opts[t]["color"], parent=self, title="Pick a colour")
            if not res or not res[1]:
                return
            self.opts[t]["color"] = res[1]
        self._draw_swatches()

    def choose_picture(self, tid):
        path = filedialog.askopenfilename(parent=self, title="Choose a picture", initialdir=self.last_dir(), filetypes=PIC_TYPES)
        if not path:
            return False
        self.pic_path[tid] = path
        self.remember(dir=str(Path(path).parent)) if self.doc is None else None
        self.say(f"Picture: {Path(path).name}")
        return True

    # ------------------------------------------------------------------ opening / saving
    def confirm_discard(self):
        """True when it's fine to throw what is open (in either tab) away: saved it, or the user doesn't care."""
        return self._confirm_pdf() and self.word.confirm_discard() and self._confirm_text()

    def _confirm_text(self):
        return self.txt is None or not self.txt.alive or bool(self.txt.can_close())

    def _confirm_pdf(self):
        self.close_editor()
        if self.doc is None or not self.doc.dirty:
            return True
        ans = messagebox.askyesnocancel("Unsaved changes", f"Save your changes to {self.name()} first?", parent=self)
        if ans is None:
            return False
        return self.save() if ans else True

    confirm_close = confirm_discard

    def _text_unsaved(self):
        if self.txt is None or not self.txt.alive:
            return False
        try:
            self.txt._autosave_all()
        except Exception:                                           # noqa: BLE001
            pass
        return any(d.modified and not d.readonly for d in self.txt.docs)

    def needs_saving(self):
        return bool((self.doc is not None and self.doc.dirty) or self.word.needs_saving() or self._text_unsaved())

    def save_for_close(self):
        if self.doc is not None and self.doc.dirty:
            if not (self.save() and not self.doc.dirty):
                return False
        if self.word.needs_saving():
            if not (bool(self.word.save()) and not self.word.dirty):
                return False
        return not self._text_unsaved() or self._confirm_text()

    def go_back(self):
        if self.keep_alive:                 # "keep this tool open" is on: just show the menu, nothing is closed
            self.on_back()
            return
        if not self.confirm_discard():
            return
        self._unbind_keys()
        super().go_back()

    def destroy(self):
        self._unbind_keys()
        try:
            self.word.unbind_keys()
        except (AttributeError, tk.TclError):
            pass
        if self.doc is not None:
            self.doc.close()
            self.doc = None
        if self.txt is not None:
            try:
                self.txt.destroy()
            except tk.TclError:
                pass
        super().destroy()

    def open_dialog(self):
        path = filedialog.askopenfilename(parent=self, title="Open a PDF, Word or text file", initialdir=self.last_dir(),
                                          filetypes=[("PDF, Word and text files", "*.pdf *.docx *.doc *.txt *.md *.log *.json"),
                                                     ("PDF files", "*.pdf"),
                                                     ("Word documents", "*.docx *.doc"),
                                                     ("Text files", "*.txt *.md *.log *.json *.xml *.csv *.ini"),
                                                     ("All files", "*.*")])
        if path:
            self.open_path(path)

    def open_file(self, path):
        """From Explorer's right-click Toolbox menu or a double-click when Toolbox is the PDF app."""
        return self.open_path(path)

    def open_path(self, path, password=""):
        if Path(path).suffix.lower() in TEXT_EXTS:               # text files go to the Toolbox text editor, in its own tab
            self.nb.select(self.txt_tab)
            self.ensure_text_editor(path)
            self.update_title()
            return True
        if Path(path).suffix.lower() in ocr_tab.PICTURE_EXTS:       # pictures are read for text in the OCR tab
            self.nb.select(self.ocr_tab)
            return self.ocr.read_path(path)
        if Path(path).suffix.lower() in (".doc", ".docx"):         # Word files are typed in, in their own tab
            self.nb.select(self.word_tab)
            return self.word.open_path(path)
        self.nb.select(self.pdf_tab)
        if not self._confirm_pdf():
            return
        self.busy()
        try:
            ok, doc = self.run(self._open_with_password, path, password)
        finally:
            self.busy(False)
        if not ok or doc is None:
            return
        old, self.doc = self.doc, doc
        if old is not None:
            old.close()
        self.cur, self.sel, self.anchor = 0, {0}, 0
        self.fit, self.selected = True, None
        self.hits, self.hit_i, self.hit_text = [], -1, ""
        self.find_count.configure(text="")
        self.thumb_cache.clear()
        recent = [str(path)] + [p for p in self.cfg.get("recent", []) if p != str(path)]
        self.remember(dir=str(Path(path).parent), recent=recent[:8])
        self.say(f"Opened {Path(path).name}: {doc.page_count} page{'s' if doc.page_count != 1 else ''}."
                 + ("  This PDF has form fields - pick one with the Select tool to fill it in." if self._has_fields() else "")
                 + (f"  {doc.notice}" if getattr(doc, "notice", "") else ""))
        self.structure_changed()

    def _open_with_password(self, path, password):
        try:
            return pe.PdfDocument.open(path, password)
        except pe.NeedPassword as exc:
            pw = simpledialog.askstring("Password", f"{Path(path).name}\n\n{exc}\nType the password:", show="•", parent=self)
            if not pw:
                return None
            return self._open_with_password(path, pw)

    def _has_fields(self):
        try:
            return any(self.doc.fields(i) for i in range(min(self.doc.page_count, 5)))
        except Exception:                               # noqa: BLE001
            return False

    def save(self):
        if self.doc is None:
            return False
        self.close_editor()
        if self.doc.path is None:
            return self.save_as()
        self.busy()
        try:
            ok, size = self.run(self.doc.save)
        finally:
            self.busy(False)
        if ok:
            self.say(f"Saved {self.name()} ({pe.human(size)}).")
            self.update_buttons()
        return ok

    def save_as(self):
        if self.doc is None:
            return False
        self.close_editor()
        start = self.doc.path or self.doc.suggested
        kinds = {"pdf": ("PDF files", "*.pdf"), "docx": ("Word document (.docx)", "*.docx"), "doc": ("Word 97-2003 document (.doc)", "*.doc")}
        first = self.doc.format
        types = [kinds[first]] + [v for k, v in kinds.items() if k != first]
        path = filedialog.asksaveasfilename(parent=self, title="Save as", defaultextension="." + first, initialdir=str(start.parent) if start else self.last_dir(),
                                            initialfile=start.name if start else "Untitled.pdf", filetypes=types)
        if not path:
            return False
        if Path(path).suffix.lower() not in pe.SAVE_EXTS:            # a name typed without one of the three: use the chosen type
            path += "." + first
        self.busy()
        try:
            ok, size = self.run(self.doc.save, path)
        finally:
            self.busy(False)
        if ok:
            self.remember(dir=str(Path(path).parent), recent=([path] + [p for p in self.cfg.get("recent", []) if p != path])[:8])
            self.say(f"Saved {Path(path).name} ({pe.human(size)}).")
            self.update_buttons()
        return ok

    def undo(self):
        if self.doc is None or not self.doc.can_undo:
            return
        self.close_editor()
        view = self._view_state()
        label = self.doc.undo()
        self.say(f"Undid: {label}")
        self.structure_changed(keep_view=view)

    def redo(self):
        if self.doc is None or not self.doc.can_redo:
            return
        self.close_editor()
        view = self._view_state()
        label = self.doc.redo()
        self.say(f"Redid: {label}")
        self.structure_changed(keep_view=view)

    def _view_state(self):
        """Where the page is scrolled to (in pixels), so Undo / Redo can leave the view exactly where it was."""
        try:
            return (self.canvas.canvasx(0), self.canvas.canvasy(0))
        except tk.TclError:
            return None

    def _restore_view(self, view):
        c = self.canvas
        try:
            c.update_idletasks()
            region = [float(v) for v in str(c.cget("scrollregion")).split()]
            if len(region) == 4:
                total_w, total_h = max(1.0, region[2] - region[0]), max(1.0, region[3] - region[1])
                c.xview_moveto(max(0.0, (view[0] - region[0]) / total_w))
                c.yview_moveto(max(0.0, (view[1] - region[1]) / total_h))
        except (tk.TclError, ValueError):
            pass

    # ------------------------------------------------------------------ showing pages
    def show_placeholder(self):
        c = self.canvas
        c.delete("all")
        c.configure(scrollregion=(0, 0, 1, 1))
        w, h = max(c.winfo_width(), 400), max(c.winfo_height(), 240)
        pal = self.pal
        y = max(dpi.px(40), h // 2 - dpi.px(90))
        c.create_text(w // 2, y, text="Open a PDF or Word file to start", font=("Segoe UI", 15, "bold"), fill=pal["fg"], tags="ph")
        c.create_text(w // 2, y + dpi.px(30), text="Change its text, add notes, drawings, pictures and signatures, fill in forms, "
                      "or rearrange, split and join pages.", fill=pal["muted"], width=min(w - 40, dpi.px(520)), justify="center", tags="ph")
        btn = tk.Button(c, text="Open a file...", font=("Segoe UI", 11, "bold"), padx=18, pady=6, command=self.open_dialog)
        theme.apply_theme_tree(btn, pal)
        c.create_window(w // 2, y + dpi.px(80), window=btn, tags="ph")
        recent = [p for p in self.cfg.get("recent", []) if Path(p).exists()][:5]
        if recent:
            c.create_text(w // 2, y + dpi.px(128), text="Recent files", fill=pal["muted"], tags="ph")
            for i, p in enumerate(recent):
                lb = tk.Label(c, text=Path(p).name, fg=pal["link"], bg=pal["bg"], cursor="hand2", font=("Segoe UI", 10, "underline"))
                lb.bind("<Button-1>", lambda e, p=p: self.open_path(p))
                lb.configure(bg=theme.mix(pal["bg"], pal["fg"], 0.10))
                c.create_window(w // 2, y + dpi.px(152) + i * dpi.px(24), window=lb, tags="ph")
        self.tcanvas.delete("all")
        self.tcanvas.configure(scrollregion=(0, 0, 1, 1))
        self.update_buttons()

    def structure_changed(self, keep_view=None):
        """Pages were added / removed / moved (or a file was opened): redo everything.
        With `keep_view` (Undo / Redo) the page stays scrolled where it was instead of jumping back to the top."""
        if self.doc is None:
            self.show_placeholder()
            return
        n = self.doc.page_count
        self.cur = max(0, min(self.cur, n - 1))
        self.sel = {i for i in self.sel if i < n} or {self.cur}
        self.selected = None
        self.hits, self.hit_i = [], -1
        self.find_count.configure(text="")
        self.thumb_cache.clear()
        self._layout_thumbs()
        self.render_page(reset_scroll=keep_view is None)
        if keep_view is not None:
            self._restore_view(keep_view)
        self._draw_thumbs()
        self.update_buttons()

    def page_changed(self, index=None):
        """Something on a page changed (text, a note...): redraw it and its thumbnail."""
        self.thumb_cache.pop(index if index is not None else self.cur, None)
        self.hits, self.hit_i = [], -1
        self.find_count.configure(text="")
        self.render_page()
        self._draw_thumbs()
        self.update_buttons()

    def render_page(self, reset_scroll=False):
        if self.doc is None:
            return
        c = self.canvas
        cw = max(c.winfo_width(), 200)
        pw, ph = self.doc.page_size(self.cur)
        if self.fit:
            self.zoom = max(0.25, min(3.0, (cw - 2 * PAD - 4) / (pw * PX_PER_PT)))
        self.s = self.zoom * PX_PER_PT
        self.busy()
        try:
            img = self.doc.render(self.cur, self.s)
        except Exception:                               # noqa: BLE001
            log_error()
            self.busy(False)
            self.warn("I couldn't draw this page.")
            return
        self.busy(False)
        self.photo = ImageTk.PhotoImage(img)
        w, h = img.size
        self.ox = max(PAD, (cw - w) // 2)
        self.oy = PAD
        c.delete("all")
        c.create_rectangle(self.ox + 3, self.oy + 3, self.ox + w + 3, self.oy + h + 3, fill=theme.mix(self.pal["bg"], "#000000", 0.18),
                           outline="", tags="page")
        c.create_image(self.ox, self.oy, image=self.photo, anchor="nw", tags="page")
        c.configure(scrollregion=(0, 0, max(cw, self.ox + w + PAD), self.oy + h + PAD))
        if reset_scroll:
            c.xview_moveto(0)
            c.yview_moveto(0)
        self._last_size = (c.winfo_width(), c.winfo_height())
        self.draw_overlays()
        self.update_buttons()

    def draw_overlays(self):
        c = self.canvas
        c.delete("ov")
        if self.doc is None or self.photo is None:
            return
        pal, s = self.pal, self.s

        def rc(r):
            return (self.ox + r[0] * s, self.oy + r[1] * s, self.ox + r[2] * s, self.oy + r[3] * s)

        for i, (pg, r) in enumerate(self.hits):
            if pg == self.cur:
                cur = i == self.hit_i
                c.create_rectangle(*rc(r), outline="#ff8c00" if cur else "#e6b800", width=2 if cur else 1,
                                   fill="#ff8c00" if cur else "#ffe600", stipple="gray50" if cur else "gray25", tags="ov")
        if self.tool.get() == "select":
            for f in self.doc.fields(self.cur):
                c.create_rectangle(*rc(f["rect"]), outline="#3b82f6", dash=(3, 2), tags="ov")
            if self.selected:
                c.create_rectangle(*rc(self.selected["rect"]), outline=pal["accent"], width=2, dash=(5, 3), tags="ov")

    def _canvas_resized(self, event=None):
        if self.doc is None:
            self.show_placeholder()
            return
        w = self.canvas.winfo_width()
        if abs(w - self._last_size[0]) < 4 or self.editor:
            return
        if self._fit_after:
            self.after_cancel(self._fit_after)
        self._fit_after = self.after(120, self.render_page)

    def goto(self, index, extend=False, bottom=False):
        if self.doc is None:
            return
        index = max(0, min(index, self.doc.page_count - 1))
        if index == self.cur and not extend:
            return
        self.close_editor()
        self.cur = index
        if not extend:
            self.sel, self.anchor = {index}, index
        self.selected = None
        self.render_page(reset_scroll=True)
        if bottom:
            self.canvas.yview_moveto(1)
        self._ensure_thumb_visible(index)
        self._draw_thumbs()

    def _page_entered(self, e=None):
        try:
            self.goto(int(self.page_var.get()) - 1)
        except ValueError:
            pass
        self.page_var.set(str(self.cur + 1))
        self.canvas.focus_set()

    def zoom_step(self, d):
        if self.doc is None:
            return
        z = self.zoom
        if d > 0:
            self.zoom = next((v for v in ZOOMS if v > z + 0.01), ZOOMS[-1])
        else:
            self.zoom = next((v for v in reversed(ZOOMS) if v < z - 0.01), ZOOMS[0])
        self.fit = False
        self.close_editor()
        self.render_page()

    def zoom_fit(self):
        self.fit = True
        self.close_editor()
        self.render_page()

    def _ctrl_wheel(self, d):
        self.zoom_step(d)
        return "break"

    def wheel(self, widget, n):
        """Mouse wheel over the page / thumbnails.  At the edge of a page the wheel flips to the next / previous one."""
        if widget is self.tcanvas:
            if self.t_total > widget.winfo_height():
                widget.yview_scroll(n, "units")
            return True
        if self.doc is None:
            return True
        lo, hi = widget.yview()
        if n > 0 and hi >= 0.999:
            if self._wheel_block is None and self.cur < self.doc.page_count - 1:
                self._block_wheel()
                self.goto(self.cur + 1)
        elif n < 0 and lo <= 0.001:
            if self._wheel_block is None and self.cur > 0:
                self._block_wheel()
                self.goto(self.cur - 1, bottom=True)
        else:
            widget.yview_scroll(n, "units")
        return True

    def _block_wheel(self):
        self._wheel_block = self.after(260, lambda: setattr(self, "_wheel_block", None))

    # ------------------------------------------------------------------ thumbnails
    def _layout_thumbs(self):
        self.t_y, y = [], 6
        for i in range(self.doc.page_count):
            w, h = self.doc.page_size(i)
            th = int(min(THUMB_W * 1.6, THUMB_W * h / max(w, 1)))
            self.t_y.append((y, th))
            y += th + 26
        self.t_total = y
        self.tcanvas.configure(scrollregion=(0, 0, THUMB_W + 14, y))

    def _thumbs_soon(self):
        if self._thumb_after is None:
            self._thumb_after = self.after(30, self._draw_thumbs)

    def _draw_thumbs(self):
        self._thumb_after = None
        c = self.tcanvas
        c.delete("all")
        if self.doc is None or not self.t_y:
            return
        top, bottom = c.canvasy(0), c.canvasy(c.winfo_height())
        pal = self.pal
        if len(self.thumb_cache) > 150:
            self.thumb_cache.clear()
        for i, (y, th) in enumerate(self.t_y):
            if y + th + 22 < top or y > bottom:
                continue
            x0 = 8
            if i in self.sel:
                c.create_rectangle(2, y - 4, THUMB_W + 14, y + th + 22, fill=pal["select"], outline=pal["accent"] if i == self.cur else "")
            ph = self.thumb_cache.get(i)
            if ph is None:
                try:
                    w, h = self.doc.page_size(i)
                    ph = ImageTk.PhotoImage(self.doc.render(i, THUMB_W / max(w, 1)))
                except Exception:                       # noqa: BLE001
                    ph = None
                self.thumb_cache[i] = ph
            if ph is not None:
                c.create_rectangle(x0 - 1, y - 1, x0 + ph.width(), y + ph.height(), outline=pal["border"])
                c.create_image(x0, y, image=ph, anchor="nw")
            c.create_text(x0 + THUMB_W // 2, y + th + 11, text=str(i + 1), fill=pal["fg"])

    def _ensure_thumb_visible(self, i):
        if not self.t_y or self.t_total <= 0:
            return
        y, th = self.t_y[i]
        c = self.tcanvas
        top, bottom = c.canvasy(0), c.canvasy(c.winfo_height())
        if y < top or y + th + 24 > bottom:
            c.yview_moveto(max(0, (y - 6) / self.t_total))

    def _thumb_at(self, e):
        y = self.tcanvas.canvasy(e.y)
        for i, (ty, th) in enumerate(self.t_y):
            if ty - 4 <= y <= ty + th + 22:
                return i
        return None

    def _thumb_click(self, e, ctrl=False, shift=False):
        i = self._thumb_at(e)
        if i is None or self.doc is None:
            return "break"
        if shift:
            a, b = sorted((self.anchor, i))
            self.sel = set(range(a, b + 1))
            self.goto(i, extend=True)
        elif ctrl:
            self.sel ^= {i}
            if not self.sel:
                self.sel = {i}
            self.anchor = i
            self.goto(i, extend=True)
        else:
            self.goto(i)
            self.sel, self.anchor = {i}, i
        self._draw_thumbs()
        return "break"

    def _thumb_menu(self, e):
        i = self._thumb_at(e)
        if i is None or self.doc is None:
            return
        if i not in self.sel:
            self.goto(i)
        try:
            self.pages_menu.tk_popup(e.x_root, e.y_root)
        finally:
            self.pages_menu.grab_release()

    # ------------------------------------------------------------------ find
    def _find_edited(self):
        if self.find_var.get().strip() != self.hit_text:
            self.hits, self.hit_i, self.hit_text = [], -1, ""
            self.find_count.configure(text="")
            self.draw_overlays()

    def find(self, step=1):
        if self.doc is None:
            return
        text = self.find_var.get().strip()
        if not text:
            return
        if text != self.hit_text or not self.hits:
            self.busy()
            try:
                found = self.doc.search(text)
            finally:
                self.busy(False)
            self.hits = [(p, r) for p in sorted(found) for r in found[p]]
            self.hit_text = text
            self.hit_i = -1
            if not self.hits:
                self.find_count.configure(text="not found")
                self.draw_overlays()
                return
            # start from the first match on this page or later
            self.hit_i = next((i for i, (p, _r) in enumerate(self.hits) if p >= self.cur), 0) - step
        self.hit_i = (self.hit_i + step) % len(self.hits)
        page, r = self.hits[self.hit_i]
        self.find_count.configure(text=f"{self.hit_i + 1} of {len(self.hits)}")
        if page != self.cur:
            self.goto(page)
        self.draw_overlays()
        s = self.s
        c = self.canvas
        sr = c.cget("scrollregion").split()
        if len(sr) == 4 and float(sr[3]) > 0:
            c.yview_moveto(max(0.0, (self.oy + r[1] * s - c.winfo_height() / 3) / float(sr[3])))

    # ------------------------------------------------------------------ mouse on the page
    def to_pt(self, e):
        return ((self.canvas.canvasx(e.x) - self.ox) / self.s, (self.canvas.canvasy(e.y) - self.oy) / self.s)

    def to_px(self, pt):
        return self.ox + pt[0] * self.s, self.oy + pt[1] * self.s

    def _press(self, e):
        self.canvas.focus_set()
        if self.doc is None:
            return
        if self.editor:
            self.commit_editor()
            if self.editor:
                return
        p = self.to_pt(e)
        t = self.tool.get()
        pw, ph = self.doc.page_size(self.cur)
        if not (-5 <= p[0] <= pw + 5 and -5 <= p[1] <= ph + 5):
            return
        if t == "select":
            self._select_at(p)
        elif t == "edittext":
            self._start_line_edit(p)
        elif t == "ink":
            self.drag = {"pts": [p], "last": p}
        else:
            self.drag = {"start": p, "end": p}

    def _motion(self, e):
        d = self.drag
        if not d:
            return
        t = self.tool.get()
        p = self.to_pt(e)
        c = self.canvas
        col = self.opts.get(t, {}).get("color", "#d91a1a")
        if t == "ink":
            x0, y0 = self.to_px(d["last"])
            x1, y1 = self.to_px(p)
            c.create_line(x0, y0, x1, y1, fill=col, width=max(1, self.opts["ink"]["size"] * self.s), capstyle="round", tags="drag")
            d["pts"].append(p)
            d["last"] = p
            return
        d["end"] = p
        c.delete("drag")
        x0, y0 = self.to_px(d["start"])
        x1, y1 = self.to_px(p)
        w = max(1, self.opts.get(t, {}).get("size", 2) * self.s)
        if t in ("line", "arrow"):
            c.create_line(x0, y0, x1, y1, fill=col, width=w, arrow="last" if t == "arrow" else None, tags="drag")
        elif t == "ellipse":
            c.create_oval(x0, y0, x1, y1, outline=col, width=w, tags="drag")
        elif t == "rect":
            c.create_rectangle(x0, y0, x1, y1, outline=col, width=w, tags="drag")
        elif t in ("highlight", "underline", "strike"):
            c.create_rectangle(x0, y0, x1, y1, outline=col, fill=col, stipple="gray25", tags="drag")
        else:
            c.create_rectangle(x0, y0, x1, y1, outline=self.pal["accent"], dash=(4, 3), width=2, tags="drag")

    def _release(self, e):
        d, self.drag = self.drag, None
        self.canvas.delete("drag")
        if not d or self.doc is None:
            return
        t = self.tool.get()
        o = self.opts.get(t, {})
        i = self.cur
        if t == "ink":
            if len(d["pts"]) < 2:
                return
            ok, _ = self.run(self.doc.add_ink, i, d["pts"], o["color"], o["size"])
            if ok:
                self.page_changed(i)
            return
        a, b = d["start"], d["end"]
        moved = abs(a[0] - b[0]) * self.s + abs(a[1] - b[1]) * self.s > 6
        r = (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
        if t == "text":
            size = o["size"]
            if not moved:
                r = (a[0], a[1], a[0] + 220, a[1] + size * 1.6 + 8)
            self._start_new_text(r)
        elif t in USES_PICTURE:
            self._place_picture(t, r, moved, a)
        elif t in ("highlight", "underline", "strike"):
            if not moved:
                r = (a[0] - 1, a[1] - 1, a[0] + 1, a[1] + 1)
            kind = {"highlight": "highlight", "underline": "underline", "strike": "strikeout"}[t]
            try:
                self.doc.add_markup(i, r, kind, o["color"], fallback=moved)
            except pe.PdfError as exc:
                if moved:
                    self.warn(str(exc))
                else:
                    self.say("No text there - drag over the text you want to mark.")
                return
            except Exception as exc:                    # noqa: BLE001
                log_error()
                self.warn(f"Something went wrong: {exc}")
                return
            self.page_changed(i)
        elif t in ("rect", "ellipse", "line", "arrow"):
            if not moved:
                return
            ok, _ = self.run(self.doc.add_shape, i, t, a, b, o["color"], o["size"])
            if ok:
                self.page_changed(i)
        elif t == "cover":
            if not moved:
                return
            ok, _ = self.run(self.doc.cover, i, r, o["color"])
            if ok:
                self.page_changed(i)
        elif t == "redact":
            if not moved:
                return
            if not self._redact_ok:
                if not messagebox.askokcancel("Redact", "This blacks the area out and permanently deletes the text and picture "
                                              "parts underneath it.\n\nYou can still undo it until you save.", parent=self):
                    return
                self._redact_ok = True
            ok, _ = self.run(self.doc.redact, i, r)
            if ok:
                self.page_changed(i)

    def _double(self, e):
        if self.doc is None or self.tool.get() != "select":
            return
        self._edit_selected()

    # ---- select tool
    def _select_at(self, p):
        f = self.doc.field_at(self.cur, p)
        if f:
            self.selected = None
            self.draw_overlays()
            self._fill_field(f)
            return
        a = self.doc.annot_at(self.cur, p)
        self.selected = a
        self.draw_overlays()
        if a:
            self.say(f"{a['kind']} selected. Press Delete to remove it" + (", Enter or double-click to edit it." if a["kind"] == "FreeText" else "."))
        else:
            self.say("")

    def delete_selection(self):
        if self.doc is None or not self.selected:
            return
        a, self.selected = self.selected, None
        ok, _ = self.run(self.doc.delete_annot, self.cur, a["xref"])
        if ok:
            self.page_changed()

    def _edit_selected(self):
        a = self.selected
        if not a or a["kind"] != "FreeText":
            return
        r = a["rect"]
        self._open_text_editor("annot", r, a["text"], size=12, data=a)

    def _fill_field(self, f):
        if f["readonly"]:
            self.say("This field is read-only.")
            return
        t = f["type"]
        if t in ("CheckBox", "RadioButton"):
            on = str(f["value"]) in ("Off", "", "False", "None")
            ok, _ = self.run(self.doc.set_field, self.cur, f["xref"], on)
        elif t in ("ComboBox", "ListBox") and f["choices"]:
            vals = [c if isinstance(c, str) else str(c[-1]) for c in f["choices"]]
            res = ask_form(self, "Choose", [("v", "combo", f["name"] or "Choice", f["value"] if f["value"] in vals else vals[0], vals)], pal=self.pal)
            if not res:
                return
            ok, _ = self.run(self.doc.set_field, self.cur, f["xref"], res["v"])
        elif t == "Text":
            v = simpledialog.askstring("Fill in", f"{f['name'] or 'Text'}:", initialvalue=str(f["value"] or ""), parent=self)
            if v is None:
                return
            ok, _ = self.run(self.doc.set_field, self.cur, f["xref"], v)
        else:
            self.say(f"I can't fill in a {t} field.")
            return
        if ok:
            self.page_changed()

    # ---- in-place text editing
    def _start_line_edit(self, p):
        line = self.doc.line_at(self.cur, p)
        if not line:
            self.say("I can't find editable text there (a scanned picture? text drawn sideways?).")
            return
        o = self.opts["edittext"]
        o["size"], o["color"] = line["size"], "#%02x%02x%02x" % tuple(line["color"])
        self._loading = True
        self.size_var.set(str(int(round(line["size"]))))
        self._loading = False
        o["size"] = line["size"]
        self.family.set(next(n for k, n in pe.FONT_FAMILIES if k == line["family"]))
        self.bold.set(line["bold"])
        self.italic.set(line["italic"])
        self._draw_swatches()
        self._open_text_editor("line", line["rect"], line["text"], size=line["size"], data=line)

    def _start_new_text(self, rect):
        self._open_text_editor("new", rect, "", size=self.opts["text"]["size"], data=None)

    def _open_text_editor(self, kind, rect, text, size, data):
        self.close_editor()
        c = self.canvas
        x0, y0 = self.to_px(rect[:2])
        x1, y1 = self.to_px(rect[2:])
        o = self.opts["edittext" if kind == "line" else "text"]
        col = o["color"] if kind != "annot" else "#000000"
        fam = TK_FAMILY[self._family_key()]
        font = tkfont.Font(family=fam, size=-max(6, int(round(size * self.s))), weight="bold" if self.bold.get() else "normal",
                           slant="italic" if self.italic.get() else "roman")
        bg = "#ffffff" if theme.luminance(col) < 0.8 else "#707070"
        if kind == "line":
            w = tk.Entry(c, font=font, fg=col, bg=bg, insertbackground=col, relief="solid", bd=1, highlightthickness=0)
            w.insert(0, text)
            w.select_range(0, "end")
            w.bind("<Return>", lambda e: self.commit_editor())
            width = max(x1 - x0 + 60, 180)
            win = c.create_window(x0 - 2, y0 - 2, window=w, anchor="nw", width=width, tags="editor")
        else:
            w = tk.Text(c, font=font, fg=col, bg=bg, insertbackground=col, relief="solid", bd=1, wrap="word",
                        highlightthickness=0, undo=True)
            w.insert("1.0", text)
            w.bind("<Control-Return>", lambda e: (self.commit_editor(), "break")[1])
            width = max(x1 - x0, 120)
            win = c.create_window(x0, y0, window=w, anchor="nw", width=width, height=max(y1 - y0, int(size * self.s * 2.6) + 6), tags="editor")
        w.bind("<Escape>", lambda e: (self.close_editor(), "break")[1])
        self.editor = {"kind": kind, "w": w, "win": win, "rect": rect, "data": data, "text": text, "page": self.cur}
        w.focus_set()
        self.say("Enter places your change, Esc cancels." if kind == "line" else "Ctrl+Enter places the text, Esc cancels.")

    def _family_key(self):
        name = self.family.get()
        return next((k for k, n in pe.FONT_FAMILIES if n == name), "helv")

    def _editor_text(self):
        w = self.editor["w"]
        return w.get() if isinstance(w, tk.Entry) else w.get("1.0", "end-1c")

    def close_editor(self):
        ed, self.editor = self.editor, None
        if ed:
            try:
                self.canvas.delete("editor")
                ed["w"].destroy()
            except tk.TclError:
                pass
            self.canvas.focus_set()

    def commit_editor(self):
        ed = self.editor
        if not ed:
            return
        text = self._editor_text()
        kind, i = ed["kind"], ed["page"]
        if kind == "new" and not text.strip():
            self.close_editor()
            return
        if kind in ("line", "annot") and text == ed["text"] and kind == "annot":
            self.close_editor()
            return
        o = self.opts["edittext" if kind == "line" else "text"]
        family, bold, italic = self._family_key(), self.bold.get(), self.italic.get()
        if kind == "line":
            if text == ed["text"] and self._unchanged_style(ed["data"], o, family, bold, italic):
                self.close_editor()
                return
            ok, _ = self.run(self.doc.replace_line, i, ed["data"], text, size=o["size"], color=o["color"], family=family,
                             bold=bold, italic=italic)
        elif kind == "new":
            ok, _ = self.run(self.doc.add_text, i, ed["rect"], text, o["size"], o["color"], family, bold, italic)
        else:
            ok, _ = self.run(self.doc.edit_text_annot, i, ed["data"]["xref"], text)
            self.selected = None
        if ok:
            self.close_editor()
            self.page_changed(i)
        # on failure the editor stays open so nothing typed is lost

    @staticmethod
    def _unchanged_style(line, o, family, bold, italic):
        return (abs(float(o["size"]) - line["size"]) < 0.05 and o["color"].lower() == "#%02x%02x%02x" % tuple(line["color"])
                and family == line["family"] and bold == line["bold"] and italic == line["italic"])

    # ---- pictures
    def _place_picture(self, tid, r, moved, a):
        path = self.pic_path.get(tid)
        if not path:
            if not self.choose_picture(tid):
                return
            path = self.pic_path[tid]
        if not moved:
            try:
                from PIL import Image
                with Image.open(path) as im:
                    ratio = im.height / max(im.width, 1)
            except Exception:                           # noqa: BLE001
                self.warn("I can't open that picture.")
                return
            wpt = 150 if tid == "picture" else 140
            r = (a[0], a[1], a[0] + wpt, a[1] + wpt * ratio)
        ok, _ = self.run(self.doc.add_image, self.cur, r, path, True, tid == "signature")
        if ok:
            self.page_changed()
            if tid == "picture":
                self.set_tool("select", ask=False)

    # ------------------------------------------------------------------ pages menu
    def targets(self):
        return sorted(self.sel) if self.sel else [self.cur]

    def _after_pages(self, select):
        self.cur = select[0] if select else self.cur
        self.sel = set(select) if select else {self.cur}
        self.anchor = self.cur
        self.structure_changed()
        self._ensure_thumb_visible(self.cur)

    def rotate(self, deg):
        if self.doc is None:
            return
        t = self.targets()
        ok, _ = self.run(self.doc.rotate_pages, t, deg)
        if ok:
            self.thumb_cache.clear()
            self._after_pages(t)

    def delete_pages(self):
        if self.doc is None:
            return
        t = self.targets()
        if len(t) >= self.doc.page_count:
            self.warn("A PDF needs at least one page - you can't delete them all.")
            return
        if not messagebox.askyesno("Delete pages", f"Delete {len(t)} page{'s' if len(t) != 1 else ''}?\n\n(You can undo this.)", parent=self):
            return
        ok, _ = self.run(self.doc.delete_pages, t)
        if ok:
            self._after_pages([min(t[0], self.doc.page_count - 1)])

    def move(self, d):
        if self.doc is None:
            return
        ok, new = self.run(self.doc.move_pages, self.targets(), d)
        if ok:
            self.cur = new[0] if new else self.cur
            self.thumb_cache.clear()
            self._after_pages(new)

    def duplicate(self):
        if self.doc is None:
            return
        t = self.targets()
        ok, _ = self.run(self.doc.duplicate_pages, t)
        if ok:
            self._after_pages([t[-1] + 1])

    def insert_blank(self):
        if self.doc is None:
            return
        ok, _ = self.run(self.doc.insert_blank, self.cur)
        if ok:
            self._after_pages([self.cur + 1])

    def insert_pdf(self):
        if self.doc is None:
            return
        path = filedialog.askopenfilename(parent=self, title="Pages from which PDF?", initialdir=self.last_dir(),
                                          filetypes=[("PDF files", "*.pdf")])
        if not path:
            return
        pages = simpledialog.askstring("Insert pages", "Which pages of that PDF? (like 1-3, 5 - leave empty for all of them)", parent=self)
        if pages is None:
            return
        after = max(self.targets())
        password = ""
        for _ in range(3):
            try:
                n = self.doc.insert_pdf(path, after, pages, password)
                break
            except pe.NeedPassword as exc:
                password = simpledialog.askstring("Password", f"{Path(path).name}\n\n{exc}\nType the password:", show="•", parent=self)
                if not password:
                    return
            except pe.PdfError as exc:
                self.warn(str(exc))
                return
            except Exception as exc:                    # noqa: BLE001
                log_error()
                self.warn(f"Something went wrong: {exc}")
                return
        else:
            return
        self.say(f"Inserted {n} page{'s' if n != 1 else ''}.")
        self._after_pages([after + 1])

    def extract(self):
        if self.doc is None:
            return
        t = self.targets()
        start = self.doc.path
        dest = filedialog.asksaveasfilename(parent=self, title="Save the selected pages as", defaultextension=".pdf",
                                            initialdir=str(start.parent) if start else self.last_dir(),
                                            initialfile=f"{start.stem if start else 'pages'} (pages).pdf", filetypes=[("PDF files", "*.pdf")])
        if not dest:
            return
        ok, _ = self.run(self.doc.extract, t, dest)
        if ok:
            self.say(f"Saved {len(t)} page{'s' if len(t) != 1 else ''} to {Path(dest).name}.")

    def split(self):
        if self.doc is None:
            return
        res = ask_form(self, "Split this PDF", [
            ("note", "note", "Type how to cut it up:\n   each   =  every page its own file\n   every 5   =  5 pages per file\n"
             "   1-3, 4-6, 7-   =  one file for each group", None, None),
            ("spec", "entry", "Split:", "each", None)], ok="Split...", pal=self.pal)
        if not res:
            return
        start = self.doc.path
        folder = filedialog.askdirectory(parent=self, title="Put the new files in...", initialdir=str(start.parent) if start else self.last_dir())
        if not folder:
            return
        self.busy()
        try:
            ok, files = self.run(self.doc.split, res["spec"], folder, start.stem if start else "page")
        finally:
            self.busy(False)
        if ok:
            self.say(f"Made {len(files)} file{'s' if len(files) != 1 else ''} in {folder}.")
            if messagebox.askyesno("Split", f"Made {len(files)} files.\n\nOpen the folder?", parent=self):
                open_folder(folder)

    def export_images(self):
        if self.doc is None:
            return
        res = ask_form(self, "Save pages as pictures", [
            ("pages", "combo", "Pages:", "Selected pages", ["Selected pages", "All pages"]),
            ("fmt", "combo", "Type:", "PNG", ["PNG", "JPG"]),
            ("dpi", "combo", "Sharpness (dpi):", "150", ["72", "100", "150", "200", "300"])], ok="Save...", pal=self.pal)
        if not res:
            return
        start = self.doc.path
        folder = filedialog.askdirectory(parent=self, title="Put the pictures in...", initialdir=str(start.parent) if start else self.last_dir())
        if not folder:
            return
        pages = list(range(self.doc.page_count)) if res["pages"] == "All pages" else self.targets()
        self.busy()
        try:
            ok, files = self.run(self.doc.export_images, pages, folder, start.stem if start else "page", int(res["dpi"]),
                                 res["fmt"].lower())
        finally:
            self.busy(False)
        if ok:
            self.say(f"Saved {len(files)} picture{'s' if len(files) != 1 else ''} in {folder}.")
            if messagebox.askyesno("Pictures", f"Saved {len(files)} pictures.\n\nOpen the folder?", parent=self):
                open_folder(folder)

    # ------------------------------------------------------------------ document menu
    def properties(self):
        if self.doc is None:
            return
        md = self.doc.metadata()
        res = ask_form(self, "Document properties", [
            ("title", "entry", "Title:", md["title"], None), ("author", "entry", "Author:", md["author"], None),
            ("subject", "entry", "Subject:", md["subject"], None), ("keywords", "entry", "Keywords:", md["keywords"], None)],
            ok="OK", pal=self.pal)
        if res and any(res[k] != md[k] for k in md):
            ok, _ = self.run(self.doc.set_metadata, **res)
            if ok:
                self.update_buttons()

    def set_password(self):
        if self.doc is None:
            return
        res = ask_form(self, "Set a password", [
            ("note", "note", "Anyone opening the saved file will have to type this password. If you forget it, nobody can open the file.", None, None),
            ("a", "password", "Password:", "", None), ("b", "password", "Again:", "", None)], ok="Set", pal=self.pal)
        if not res:
            return
        if not res["a"]:
            self.warn("Type a password first.")
        elif res["a"] != res["b"]:
            self.warn("The two passwords are different.")
        else:
            self.doc.set_password(res["a"])
            self.say("The password will be applied when you save.")
            self.update_buttons()

    def remove_password(self):
        if self.doc is None or not self.doc.locked:
            return
        self.doc.clear_password()
        self.say("The password will be removed when you save.")
        self.update_buttons()

    def join_dialog(self):
        top = tk.Toplevel(self)
        top.title("Join PDF files")
        top.transient(self.winfo_toplevel())
        files = []
        tk.Label(top, text="Add the PDFs in the order you want them. The pages are put one after the other in a new file.",
                 wraplength=420, justify="left", fg="#666666").pack(padx=14, pady=(14, 6), anchor="w")
        row = tk.Frame(top)
        row.pack(fill="both", expand=True, padx=14)
        lb = tk.Listbox(row, width=52, height=10, activestyle="none", selectmode="browse")
        lb.pack(side="left", fill="both", expand=True)
        col = tk.Frame(row)
        col.pack(side="left", padx=(8, 0), fill="y")

        def refresh(sel=None):
            lb.delete(0, "end")
            for f in files:
                lb.insert("end", Path(f).name)
            if sel is not None and 0 <= sel < len(files):
                lb.selection_set(sel)

        def add():
            new = filedialog.askopenfilenames(parent=top, title="Add PDFs", initialdir=self.last_dir(), filetypes=[("PDF files", "*.pdf")])
            files.extend(new)
            refresh(len(files) - 1)

        def remove():
            s = lb.curselection()
            if s:
                files.pop(s[0])
                refresh(min(s[0], len(files) - 1))

        def shift(d):
            s = lb.curselection()
            if s and 0 <= s[0] + d < len(files):
                i = s[0]
                files[i], files[i + d] = files[i + d], files[i]
                refresh(i + d)

        def join():
            if len(files) < 2:
                self.warn("Add at least two PDF files.")
                return
            dest = filedialog.asksaveasfilename(parent=top, title="Save the joined PDF as", defaultextension=".pdf",
                                                initialdir=str(Path(files[0]).parent), initialfile="Joined.pdf", filetypes=[("PDF files", "*.pdf")])
            if not dest:
                return
            self.busy()
            try:
                ok, n = self.run(pe.merge, files, dest)
            finally:
                self.busy(False)
            if ok:
                top.destroy()
                if messagebox.askyesno("Joined", f"Made {Path(dest).name} with {n} pages.\n\nOpen it now?", parent=self):
                    self.open_path(dest)

        for label, cmd in (("Add...", add), ("Remove", remove), ("Up", lambda: shift(-1)), ("Down", lambda: shift(1))):
            tk.Button(col, text=label, width=9, command=cmd).pack(pady=2)
        bar = tk.Frame(top)
        bar.pack(fill="x", padx=14, pady=14)
        tk.Button(bar, text="Join...", width=12, font=("Segoe UI", 10, "bold"), command=join).pack(side="right")
        tk.Button(bar, text="Close", width=10, command=top.destroy).pack(side="right", padx=8)
        theme.apply_theme_tree(top, self.pal)
        if self.doc is not None and self.doc.path:
            files.append(str(self.doc.path))
            refresh(0)
        top.grab_set()
