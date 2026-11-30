"""The Word tab of the PDF editor: a typing editor for .docx and .doc files (a white page you type on, like Word).

What it does: type, select, copy and paste; fonts, sizes, bold / italic / underline / strike-out, colours and highlight;
headings and other paragraph styles; left / centre / right / justified; bullet and numbered lists (Tab / Shift+Tab change the
level); tables (type in the cells, add and remove rows and columns); pictures; find and replace; undo and redo; zoom.

How it keeps your document safe: the file is edited in place by toolbox_app/wordmodel.py, so headers, footers, page setup,
styles and everything the editor doesn't show stay in the file, and a paragraph or table you didn't touch is written back
exactly as it was.  An old .doc is read instantly as text, and its formatting arrives a few seconds later (Word or LibreOffice
converts it in the background; the result is remembered so the next opening is instant).

How the page is drawn: one Tk Text widget.  Looks are Text tags:
  characters  b i u s  sz:<pt>  ff:<font>  fg:<rrggbb>  hl:<rrggbb>      (fd:... = the composite font actually shown)
  paragraphs  al:<align>  st:<style>  ls:<kind><level>:<numId>:<format>  src:<n>  (whole line, including its line end)
Tk's own undo can't restore tags, so undo here goes back to a saved copy of the whole document.
"""
import hashlib
import queue
import shutil
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from toolbox_app import theme
from toolbox_app import wordmodel as wm
from toolbox_app import word_engine

PX = 96 / 72                                   # screen pixels per point at 100%
ZOOMS = [0.5, 0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0]
FONTS = ["Calibri", "Arial", "Times New Roman", "Cambria", "Courier New", "Georgia", "Verdana", "Segoe UI", "Tahoma",
         "Trebuchet MS", "Comic Sans MS", "Consolas", "Garamond", "Palatino Linotype"]
SIZES = [8, 9, 10, 10.5, 11, 12, 14, 16, 18, 20, 24, 28, 32, 36, 48, 72]
COLORS = [("Black", "000000"), ("Dark red", "c00000"), ("Red", "ff0000"), ("Orange", "ff8c00"), ("Green", "00a050"),
          ("Blue", "0070c0"), ("Dark blue", "1f3864"), ("Purple", "7030a0"), ("Gray", "7f7f7f"), ("White", "ffffff")]
HIGHLIGHTS = [("Yellow", "ffff00"), ("Bright green", "00ff00"), ("Cyan", "00ffff"), ("Pink", "ff00ff"), ("Light gray", "c0c0c0")]
CHAR_PREFIXES = ("sz:", "ff:", "fg:", "hl:")
PARA_PREFIXES = ("al:", "st:", "ls:", "src:")
BULLETS = ["•", "◦", "▪"]
PAGE_COLOR, PAGE_TEXT = "#ffffff", "#000000"
GROUP_SECONDS = 1.0                            # typing inside this gap is one step for Undo
CACHE_KEEP = 25                                # converted .doc copies kept


def tag_text(name):
    return name.replace(" ", "~")


def untag_text(name):
    return name.replace("~", " ")


def fmt_to_tags(fmt):
    d = dict(fmt)
    tags = []
    for k in ("b", "i", "u", "s"):
        if d.get(k):
            tags.append(k)
    if d.get("sz"):
        tags.append(f"sz:{float(d['sz']):g}")
    if d.get("ff"):
        tags.append("ff:" + tag_text(d["ff"]))
    if d.get("fg"):
        tags.append("fg:" + d["fg"])
    if d.get("hl"):
        tags.append("hl:" + d["hl"])
    return tags


def tags_to_fmt(tags):
    f = {}
    for t in tags:
        if t in ("b", "i", "u", "s"):
            f[t] = True
        elif t.startswith("sz:"):
            try:
                f["sz"] = float(t[3:])
            except ValueError:
                pass
        elif t.startswith("ff:"):
            f["ff"] = untag_text(t[3:])
        elif t.startswith("fg:"):
            f["fg"] = t[3:]
        elif t.startswith("hl:"):
            f["hl"] = t[3:]
    return wm.fmt_tuple(f)


def roman(n):
    out = ""
    for v, s in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"),
                 (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= v:
            out += s
            n -= v
    return out


def letters(n):
    out = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        out = chr(97 + r) + out
    return out


def number_text(fmt, n):
    if fmt == "lowerLetter":
        return letters(n) + "."
    if fmt == "upperLetter":
        return letters(n).upper() + "."
    if fmt == "lowerRoman":
        return roman(n) + "."
    if fmt == "upperRoman":
        return roman(n).upper() + "."
    return f"{n}."


def cache_dir():
    from toolbox_app.core import DATA_DIR
    return Path(DATA_DIR) / "word_cache"


def cache_key(path):
    p = Path(path)
    st = p.stat()
    return hashlib.sha1(f"{p.resolve()}|{st.st_size}|{int(st.st_mtime)}".encode("utf-8", "replace")).hexdigest()[:20]


def tidy_cache(keep=CACHE_KEEP):
    root = cache_dir()
    try:
        files = sorted(root.glob("*.docx"), key=lambda f: f.stat().st_mtime, reverse=True)
        for f in files[keep:]:
            f.unlink(missing_ok=True)
    except OSError:
        pass


class PageText(tk.Text):
    """A text area that keeps its own look (white page, black text, its own fonts) when the theme is applied: the
    theme's attempts to recolour it are ignored.  Use force() to change those options on purpose."""
    _own_bg = True
    _LOCKED = {"bg", "background", "fg", "foreground", "insertbackground", "selectbackground", "selectforeground",
               "relief", "highlightthickness", "highlightbackground", "highlightcolor", "font"}

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = {**cnf, **kw}
            cnf = None
        if cnf is not None:                                      # a query: configure("bg")
            return super().configure(cnf)
        kw = {k: v for k, v in kw.items() if k not in self._LOCKED}
        if not kw:
            return None
        return super().configure(**kw)

    config = configure

    def force(self, **kw):
        args = []
        for k, v in kw.items():
            args += ["-" + k, v]
        self.tk.call(self._w, "configure", *args)


# ====================================================================================== tables
class TableView(tk.Frame):
    """A table inside the page: a grid of small text boxes, one per cell."""

    def __init__(self, parent, editor, grid, tid):
        super().__init__(parent, bg="#8a8a8a", bd=0, highlightthickness=0)
        self.ed, self.tid = editor, tid
        self.cells = []
        for r, row in enumerate(grid):
            line = []
            for c, text in enumerate(row):
                cell = PageText(self, wrap="word", height=1, width=8, bd=0, highlightthickness=0, padx=4, pady=2,
                                undo=False, relief="flat", exportselection=False)
                cell.insert("1.0", text)
                cell.grid(row=r, column=c, sticky="nsew", padx=1, pady=1)
                cell.bind("<FocusIn>", lambda e, rc=(r, c): editor._cell_focus(self, rc))
                cell.bind("<Key>", lambda e, w=cell: editor._cell_key(self, w, e), add="+")
                cell.bind("<KeyRelease>", lambda e: self.fit(), add="+")
                cell.bind("<Tab>", lambda e, rc=(r, c): self._tab(rc, 1))
                cell.bind("<ISO_Left_Tab>", lambda e, rc=(r, c): self._tab(rc, -1))
                cell.bind("<Shift-Tab>", lambda e, rc=(r, c): self._tab(rc, -1))
                for seq in ("<Control-z>", "<Control-y>", "<Control-Z>"):
                    cell.bind(seq, lambda e, s=seq: editor._cell_undo(s))
                cell.bind("<MouseWheel>", editor._wheel)
                cell.bind("<Button-4>", editor._wheel)
                cell.bind("<Button-5>", editor._wheel)
                line.append(cell)
            self.cells.append(line)
        for c in range(max((len(r) for r in grid), default=1)):
            self.columnconfigure(c, weight=1, uniform="col")
        self.restyle()

    def grid_data(self):
        return [[c.get("1.0", "end-1c") for c in row] for row in self.cells]

    def restyle(self):
        font = self.ed.cell_font
        ncols = max((len(r) for r in self.cells), default=1)
        avail = max(120, self.ed.content_px() - 8)
        charw = max(4, font.measure("0"))
        chars = max(4, int(avail / ncols / charw) - 1)
        for row in self.cells:
            for cell in row:
                cell.force(font=font, bg=PAGE_COLOR, fg=PAGE_TEXT, insertbackground=PAGE_TEXT, width=chars,
                           selectbackground="#3390ff", selectforeground="#ffffff")
        self.fit()

    def fit(self):
        for row in self.cells:
            need = 1
            for cell in row:
                try:
                    res = cell.count("1.0", "end-1c", "displaylines")
                    res = res[0] if isinstance(res, (tuple, list)) else res
                    need = max(need, int(res or 1))
                except (tk.TclError, TypeError, IndexError, ValueError):
                    pass
            for cell in row:
                cell.configure(height=min(need, 60))

    def _tab(self, rc, step):
        r, c = rc
        flat = [(i, j) for i, row in enumerate(self.cells) for j in range(len(row))]
        k = flat.index((r, c)) + step
        if k >= len(flat):
            self.ed.table_add_row(self, after=r)
            flat = [(i, j) for i, row in enumerate(self.cells) for j in range(len(row))]
            k = len(flat) - len(self.cells[-1])
        if 0 <= k < len(flat):
            i, j = flat[k]
            self.cells[i][j].focus_set()
            self.cells[i][j].mark_set("insert", "end-1c")
        return "break"


# ====================================================================================== the editor
class WordEditor(tk.Frame):
    def __init__(self, parent, tool):
        super().__init__(parent)
        self.tool = tool
        self.model = None
        self.path = None                      # where Save writes (.docx or .doc)
        self.dirty = False
        self.zoom = 1.0
        self.typing = set()                   # the look new typing gets
        self._typing_fixed = False
        self.undo_stack, self.redo_stack = [], []
        self._last_kind, self._last_edit_t = None, 0.0
        self._loading = False
        self._readonly = False
        self.tables, self.img_names, self._photos = {}, {}, {}
        self._tid, self._img_n = 0, 0
        self._fonts, self._fd_done = {}, set()
        self._configured = set()
        self._after_job = self._sync_job = None
        self._edit_from = 1
        self._open_gen = 0
        self._queue = queue.Queue()
        self._focus_cell = None
        self._key_ids = []
        self._busy_text = ""
        self.cell_font = tkfont.Font(family="Calibri", size=-int(11 * PX))
        self.find_pos = "1.0"
        self._pal = dict(theme.LAST_PAL) if theme.LAST_PAL else dict(theme.PALETTES["light"])
        self._build()
        self._install_proxy()
        self._bind_all()
        self.new_blank(ask=False)
        self.after(150, self._poll)

    # ------------------------------------------------------------------ building the window
    def _build(self):
        bar = tk.Frame(self)
        bar.pack(fill="x", padx=10, pady=(8, 0))
        self.open_btn = tk.Button(bar, text="Open...", width=8, command=self.open_dialog)
        self.new_btn = tk.Button(bar, text="New", width=5, command=self.new_blank)
        self.save_btn = tk.Button(bar, text="Save", width=7, font=("Segoe UI", 10, "bold"), command=self.save)
        self.saveas_btn = tk.Button(bar, text="Save as...", width=9, command=self.save_as)
        self.undo_btn = tk.Button(bar, text="Undo", width=6, command=self.undo)
        self.redo_btn = tk.Button(bar, text="Redo", width=6, command=self.redo)
        for w in (self.open_btn, self.new_btn, self.save_btn, self.saveas_btn):
            w.pack(side="left", padx=(0, 4))
        tk.Frame(bar, width=10).pack(side="left")
        self.undo_btn.pack(side="left", padx=(0, 4))
        self.redo_btn.pack(side="left", padx=(0, 4))
        tk.Frame(bar, width=10).pack(side="left")
        self.insert_btn = tk.Menubutton(bar, text="Insert  ▾", relief="flat", padx=10, pady=3, cursor="hand2")
        self.insert_menu = tk.Menu(self.insert_btn, tearoff=0)
        self.insert_btn.configure(menu=self.insert_menu)
        self.insert_btn.pack(side="left", padx=(0, 4))
        self.table_btn = tk.Menubutton(bar, text="Table  ▾", relief="flat", padx=10, pady=3, cursor="hand2")
        self.table_menu = tk.Menu(self.table_btn, tearoff=0)
        self.table_btn.configure(menu=self.table_menu)
        self.table_btn.pack(side="left", padx=(0, 4))
        self.insert_menu.add_command(label="Picture...", command=self.insert_picture)
        self.insert_menu.add_command(label="Page break", command=self.insert_page_break)
        self.insert_menu.add_command(label="Tab character", command=lambda: self._type_text("\t"))
        self.table_menu.add_command(label="Insert a table...", command=self.insert_table)
        self.table_menu.add_separator()
        for label, cmd in (("Add a row below", self.table_add_row), ("Add a column to the right", self.table_add_col),
                           ("Delete this row", self.table_del_row), ("Delete this column", self.table_del_col),
                           ("Delete the table", self.table_delete)):
            self.table_menu.add_command(label=label, command=cmd)

        fmt = tk.Frame(self)
        fmt.pack(fill="x", padx=10, pady=(6, 0))
        self.style_var, self.font_var, self.size_var = tk.StringVar(value="Normal"), tk.StringVar(value="Calibri"), tk.StringVar(value="11")
        self.style_box = ttk.Combobox(fmt, textvariable=self.style_var, width=14, state="readonly", values=["Normal"])
        self.style_box.pack(side="left", padx=(0, 4))
        self.style_box.bind("<<ComboboxSelected>>", lambda e: self.set_style(self.style_var.get()))
        self.font_box = ttk.Combobox(fmt, textvariable=self.font_var, width=18, values=FONTS)
        self.font_box.pack(side="left", padx=(0, 4))
        self.font_box.bind("<<ComboboxSelected>>", lambda e: self.set_font(self.font_var.get()))
        self.font_box.bind("<Return>", lambda e: self.set_font(self.font_var.get()))
        self.size_box = ttk.Combobox(fmt, textvariable=self.size_var, width=5, values=[f"{s:g}" for s in SIZES])
        self.size_box.pack(side="left", padx=(0, 8))
        self.size_box.bind("<<ComboboxSelected>>", lambda e: self.set_size(self.size_var.get()))
        self.size_box.bind("<Return>", lambda e: self.set_size(self.size_var.get()))
        self.fmt_btns = {}
        self._btn_fonts = [tkfont.Font(family="Segoe UI", size=10, weight="bold"),
                           tkfont.Font(family="Segoe UI", size=10, slant="italic"),
                           tkfont.Font(family="Segoe UI", size=10, underline=True),
                           tkfont.Font(family="Segoe UI", size=10, overstrike=True)]
        for key, text, font in zip("bius", "BIUS", self._btn_fonts):     # named fonts: the theme must not read "bold" as "main action"
            b = tk.Button(fmt, text=text, width=3, font=font, command=lambda k=key: self.toggle(k))
            b.pack(side="left", padx=1)
            self.fmt_btns[key] = b
        self.color_btn = tk.Menubutton(fmt, text="A  ▾", relief="raised", padx=6, cursor="hand2")
        self.color_menu = tk.Menu(self.color_btn, tearoff=0)
        self.color_btn.configure(menu=self.color_menu)
        self.color_btn.pack(side="left", padx=(8, 1))
        self.hl_btn = tk.Menubutton(fmt, text="▮  ▾", relief="raised", padx=6, cursor="hand2")
        self.hl_menu = tk.Menu(self.hl_btn, tearoff=0)
        self.hl_btn.configure(menu=self.hl_menu)
        self.hl_btn.pack(side="left", padx=1)
        for name, hexv in COLORS:
            self.color_menu.add_command(label=name, command=lambda h=hexv: self.set_color(h))
        self.color_menu.add_command(label="More colours...", command=self.pick_color)
        for name, hexv in HIGHLIGHTS:
            self.hl_menu.add_command(label=name, command=lambda h=hexv: self.set_highlight(h))
        self.hl_menu.add_command(label="No highlight", command=lambda: self.set_highlight(None))
        para = tk.Frame(self)                                       # paragraph buttons get their own row: no clipping in a narrow window
        para.pack(fill="x", padx=10, pady=(4, 0))
        self.align_btns = {}
        for key, text in (("left", "≡L"), ("center", "≡C"), ("right", "≡R"), ("both", "≡J")):
            b = tk.Button(para, text=text, width=3, command=lambda k=key: self.set_align(k))
            b.pack(side="left", padx=1)
            self.align_btns[key] = b
        tk.Frame(para, width=10).pack(side="left")
        self.bullet_btn = tk.Button(para, text="• List", width=7, command=lambda: self.toggle_list("b"))
        self.number_btn = tk.Button(para, text="1. List", width=7, command=lambda: self.toggle_list("n"))
        self.bullet_btn.pack(side="left", padx=1)
        self.number_btn.pack(side="left", padx=1)
        tk.Button(para, text="⇥  Indent", width=9, command=lambda: self.change_level(1)).pack(side="left", padx=(6, 1))
        tk.Button(para, text="⇤  Outdent", width=10, command=lambda: self.change_level(-1)).pack(side="left", padx=1)

        # find and replace (hidden until Ctrl+F / Ctrl+H)
        self.find_bar = tk.Frame(self)
        tk.Label(self.find_bar, text="Find:").pack(side="left")
        self.find_var, self.repl_var, self.case_var = tk.StringVar(), tk.StringVar(), tk.BooleanVar()
        self.find_entry = tk.Entry(self.find_bar, textvariable=self.find_var, width=22)
        self.find_entry.pack(side="left", padx=(4, 4))
        tk.Button(self.find_bar, text="◀", width=3, command=lambda: self.find_next(-1)).pack(side="left")
        tk.Button(self.find_bar, text="▶", width=3, command=lambda: self.find_next(1)).pack(side="left", padx=(2, 8))
        tk.Label(self.find_bar, text="Replace with:").pack(side="left")
        self.repl_entry = tk.Entry(self.find_bar, textvariable=self.repl_var, width=18)
        self.repl_entry.pack(side="left", padx=(4, 4))
        tk.Button(self.find_bar, text="Replace", command=self.replace_one).pack(side="left", padx=2)
        tk.Button(self.find_bar, text="Replace all", command=self.replace_all).pack(side="left", padx=2)
        tk.Checkbutton(self.find_bar, text="Match case", variable=self.case_var).pack(side="left", padx=6)
        self.find_info = tk.Label(self.find_bar, text="", fg="#666666", anchor="w")
        self.find_info.pack(side="left", padx=6)
        tk.Button(self.find_bar, text="✕", width=2, command=self.hide_find).pack(side="right")
        self.find_entry.bind("<Return>", lambda e: self.find_next(1))
        self.find_entry.bind("<Escape>", lambda e: self.hide_find())
        self.repl_entry.bind("<Escape>", lambda e: self.hide_find())

        # the desk with the white page
        self.desk = tk.Frame(self, bg="#7d7d7d")
        self.desk.pack(fill="both", expand=True, padx=10, pady=(8, 0))
        self.vsb = ttk.Scrollbar(self.desk, orient="vertical")
        self.vsb.pack(side="right", fill="y")
        self.page = tk.Frame(self.desk, bg=PAGE_COLOR, bd=0, highlightthickness=0)
        self.t = PageText(self.page, wrap="word", undo=False, bd=0, highlightthickness=0, relief="flat",
                          exportselection=False, cursor="xterm", insertwidth=2, insertbackground=PAGE_TEXT,
                          yscrollcommand=self.vsb.set, font=tkfont.Font(family="Calibri", size=-int(11 * PX)))
        self.t.pack(fill="both", expand=True)
        self.vsb.configure(command=self.t.yview)
        self.page.place(relx=0.5, y=14, anchor="n", relheight=1.0, height=-28, width=800)
        self.desk.bind("<Configure>", self._desk_resized)

        st = tk.Frame(self)
        st.pack(fill="x", padx=10, pady=(6, 8))
        self.zoom_out_btn = tk.Button(st, text="−", width=3, command=lambda: self.zoom_step(-1))
        self.zoom_label = tk.Label(st, text="100%", width=6)
        self.zoom_in_btn = tk.Button(st, text="+", width=3, command=lambda: self.zoom_step(1))
        self.zoom_out_btn.pack(side="left")
        self.zoom_label.pack(side="left")
        self.zoom_in_btn.pack(side="left")
        self.count_label = tk.Label(st, text="", width=26, anchor="w", fg="#555555")
        self.count_label.pack(side="left", padx=(12, 0))
        self.status = tk.Label(st, text="", anchor="w", fg="#555555")
        self.status.pack(side="left", fill="x", expand=True)

    # ------------------------------------------------------------------ the widget with typing-look and edit hooks
    def _install_proxy(self):
        """Every insert/delete goes through a small Tcl procedure: before it a restore point is saved for Undo, a plain
        insert gets the look that is being typed, and afterwards the page is tidied up.  (In Tcl rather than Python on
        purpose: a Python function that raises inside a Tcl command comes back later from the main loop.)"""
        t = self.t
        w = str(t)
        self._raw = w + "_raw"
        before = t.register(self._tcl_before)
        tags = t.register(self._tcl_typing_tags)
        edited = t.register(self._tcl_edited)
        self.tk.call("rename", w, self._raw)
        self.tk.eval("""
proc %(w)s {args} {
    set op [lindex $args 0]
    set edit [expr {$op eq "insert" || $op eq "delete" || $op eq "replace"}]
    if {$edit} { %(before)s $op }
    if {$op eq "insert" && [llength $args] == 3} {
        set r [%(raw)s insert [lindex $args 1] [lindex $args 2] [%(tags)s]]
    } else {
        set r [%(raw)s {*}$args]
    }
    if {$edit} { %(edited)s }
    return $r
}
""" % {"w": w, "raw": self._raw, "before": before, "tags": tags, "edited": edited})
        t.bind("<Destroy>", lambda e: self._drop_proxy(w), add="+")

    def _drop_proxy(self, w):
        try:
            self.tk.call("rename", w, "")
        except tk.TclError:
            pass

    def rc(self, *args):
        """A Text command that skips the proxy (no restore point, no typing look)."""
        return self.tk.call(self._raw, *args)

    def _tcl_before(self, op=""):
        try:
            if self._loading:
                return ""
            self._push_undo(op or "edit")
            try:
                self._edit_from = int(str(self.t.index("sel.first" if self.rc("tag", "ranges", "sel") else "insert")).split(".")[0])
            except (tk.TclError, ValueError):
                self._edit_from = 1
        except Exception:                                          # noqa: BLE001 - see _install_proxy
            pass
        return ""

    def _tcl_typing_tags(self):
        try:
            ln = self._cur_line()
            names = set(self.typing)
            names.add(self._fd_for(self._line_style(ln), names))
            names.update(self._ptags_of(ln))
            return " ".join(sorted(n for n in names if n))
        except Exception:                                          # noqa: BLE001
            return ""

    def _tcl_edited(self):
        try:
            if not self._loading:
                self._set_dirty()
                self._schedule_after()
        except Exception:                                          # noqa: BLE001
            pass
        return ""

    # ------------------------------------------------------------------ small helpers
    def say(self, text):
        self.status.configure(text=text)

    def _cur_line(self):
        return int(str(self.rc("index", "insert")).split(".")[0])

    def _last_line(self):
        return int(str(self.rc("index", "end-1c")).split(".")[0])

    def _line_end(self, ln):
        """The index just after a line's end-of-line character (the start of the next line)."""
        return str(self.rc("index", f"{ln}.end+1c" if ln < self._last_line() else "end"))

    def _tags_at(self, index):
        return [str(x) for x in self.rc("tag", "names", index)]

    def content_px(self):
        try:
            return max(200, self.page.winfo_width() - 2 * self._pad_px())
        except tk.TclError:
            return 600

    def _pad_px(self):
        return int(self._margin_pt() * PX * self.zoom)

    def _margin_pt(self):
        try:
            sec = self.model.doc.sections[0]
            return max(18.0, min(120.0, sec.left_margin.pt))
        except Exception:                                          # noqa: BLE001
            return 72.0

    def _page_px(self):
        try:
            sec = self.model.doc.sections[0]
            return max(300, int(sec.page_width.pt * PX * self.zoom))
        except Exception:                                          # noqa: BLE001
            return int(595 * PX * self.zoom)

    def _desk_resized(self, event=None):
        self._place_page()

    def _place_page(self):
        try:
            avail = max(300, self.desk.winfo_width() - self.vsb.winfo_width() - 16)
            width = min(self._page_px(), avail)
            self.page.place_configure(width=width)
            pad = min(self._pad_px(), max(10, width // 6))
            self.rc("configure", "-padx", pad, "-pady", 16)
            for tv in self.tables.values():
                tv.restyle()
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ fonts, tags
    def _font_for(self, family, size_pt, bold, italic):
        key = (family, round(size_pt * self.zoom * PX), bool(bold), bool(italic))
        font = self._fonts.get(key)
        if font is None:
            font = tkfont.Font(root=self, family=family, size=-max(4, key[1]), weight="bold" if bold else "normal",
                               slant="italic" if italic else "roman")
            self._fonts[key] = font
        return key, font

    def _style_look(self, style):
        d = self.model.defaults if self.model else {"ff": "Calibri", "sz": 11.0}
        p = self.model.style_props(style) if self.model else {}
        return {"ff": p.get("ff") or d["ff"], "sz": p.get("sz") or d["sz"], "b": bool(p.get("b")), "i": bool(p.get("i"))}

    def _fd_for(self, style, tags):
        """The composite font tag for a paragraph style plus the look a run asks for."""
        look = self._style_look(style)
        f = dict(tags_to_fmt(tags))
        key, font = self._font_for(untag_text(untag_text(f.get("ff", look["ff"]))), f.get("sz", look["sz"]),
                                   f.get("b", look["b"]), f.get("i", look["i"]))
        name = "fd:" + "|".join(str(x) for x in (tag_text(key[0]), key[1], int(key[2]), int(key[3])))
        if name not in self._fd_done:
            self.rc("tag", "configure", name, "-font", font)
            self._fd_done.add(name)
        return name

    def _ensure_tag(self, name):
        if name in self._configured:
            return
        self._configured.add(name)
        z = self.zoom * PX
        if name == "u":
            self.rc("tag", "configure", name, "-underline", 1)
        elif name == "s":
            self.rc("tag", "configure", name, "-overstrike", 1)
        elif name.startswith("fg:"):
            self.rc("tag", "configure", name, "-foreground", "#" + name[3:])
        elif name.startswith("hl:"):
            self.rc("tag", "configure", name, "-background", "#" + name[3:])
            self.rc("tag", "raise", "sel")
        elif name.startswith("al:"):
            self.rc("tag", "configure", name, "-justify", {"center": "center", "right": "right"}.get(name[3:], "left"))
        elif name.startswith("st:"):
            style = untag_text(name[3:])
            p = self.model.style_props(style) if self.model else {}
            after = p.get("after", self.model.defaults.get("after", 6.0) if self.model else 6.0)
            self.rc("tag", "configure", name, "-spacing1", int(p.get("before", 0) * z), "-spacing3", int(after * z))
            if p.get("fg") and p["fg"] not in ("000000",):
                self.rc("tag", "configure", name, "-foreground", "#" + p["fg"])
            if p.get("align") in ("center", "right"):
                self.rc("tag", "configure", name, "-justify", p["align"])
        elif name.startswith("ls:"):
            lvl = int(name[4]) if name[4:5].isdigit() else 0
            left = int((36 * (lvl + 1)) * z)
            self.rc("tag", "configure", name, "-lmargin1", int(left - 18 * z), "-lmargin2", left, "-tabs", (str(left), "left"),
                    "-spacing3", int(3 * z))
        elif name == "brk":
            self.rc("tag", "configure", name, "-foreground", "#9a9a9a")
        elif name.startswith("opq") or name == "mk":
            self.rc("tag", "configure", name, "-foreground", "#7a7a7a")
        elif name == "find":
            self.rc("tag", "configure", name, "-background", "#ffe680")
            self.rc("tag", "raise", "sel")

    def _reconfigure_all_tags(self):
        """After a zoom change: forget the sizes and rebuild them."""
        for name in list(self._configured):
            if name.startswith(("st:", "ls:")):
                self._configured.discard(name)
                self._ensure_tag(name)
        for name in list(self._fd_done):
            self.rc("tag", "delete", name)
        self._fd_done.clear()
        self._fonts.clear()
        self.cell_font = tkfont.Font(root=self, family=self.model.defaults["ff"] if self.model else "Calibri",
                                     size=-max(5, int((self.model.defaults["sz"] if self.model else 11) * self.zoom * PX)))
        self._refresh_fonts(1, self._last_line())
        self.rc("tag", "raise", "sel")

    def _line_style(self, ln):
        for t in self._tags_at(f"{ln}.0"):
            if t.startswith("st:"):
                return untag_text(t[3:])
        return "Normal"

    def _ptags_of(self, ln):
        """The paragraph tags of a line: those on its first character, else on its line end, else the line above."""
        for idx in (f"{ln}.0", f"{ln}.end"):
            found = [t for t in self._tags_at(idx) if t.startswith(PARA_PREFIXES)]
            if found:
                return found
        if ln > 1:
            return [t for t in self._ptags_of(ln - 1) if not t.startswith("src:")]
        return []

    # ------------------------------------------------------------------ putting blocks on the page / reading them back
    def _set_readonly(self, on):
        self._readonly = on
        self.rc("configure", "-state", "disabled" if on else "normal")

    def _load_blocks(self, blocks, keep_view=False):
        self._loading = True
        frac = self.t.yview()[0] if keep_view else 0.0
        try:
            self.rc("configure", "-state", "normal")
            self.rc("delete", "1.0", "end")
            for tv in self.tables.values():
                tv.destroy()
            self.tables, self.img_names, self._photos = {}, {}, {}
            self.rc("mark", "set", "insert", "1.0")
            prev = ()
            for i, b in enumerate(blocks):
                if i:
                    self.rc("insert", "end-1c", "\n", prev)
                ln = i + 1
                if isinstance(b, wm.Para):
                    prev = self._put_para(b, ln)
                elif isinstance(b, wm.TableB):
                    prev = self._put_table(b, ln)
                else:
                    prev = self._put_opaque(b, ln)
            last = len(blocks)
            for t in prev:
                if t.startswith(PARA_PREFIXES):
                    self.rc("tag", "add", t, f"{last}.0", "end")
            self._relayout_markers()
        finally:
            self._loading = False
        self.rc("mark", "set", "insert", "1.0")
        self._place_page()
        self.t.update_idletasks()
        self.t.yview_moveto(frac)
        self._sync_toolbar()
        self._update_counts()

    def _put_para(self, p, ln):
        style = p.style if p.style and p.style != "Normal" else "Normal"
        base = self._fd_for(style, [])
        if not p.items:
            self.rc("insert", "end-1c", "", ())
        for item in p.items:
            if item[0] == "t":
                tags = fmt_to_tags(item[2])
                names = tags + [self._fd_for(style, tags)]
                for t in tags:
                    self._ensure_tag(t)
                text = item[1]
                self._insert_text(text, names)
            elif item[0] == "img":
                self._put_image(item[1], base)
            else:
                self._ensure_tag("opq")
                self.rc("insert", "end-1c", wm.OBJ_CHAR, (f"opq:{item[1]}", "opq", base))
        ptags = []
        if p.align:
            ptags.append(f"al:{p.align}")
        if style != "Normal":
            ptags.append("st:" + tag_text(style))
        if p.lst:
            kind, lvl, num_id, fmt = p.lst
            ptags.append(f"ls:{kind}{lvl}:{num_id if num_id is not None else 'x'}:{fmt}")
        if p.src is not None:
            ptags.append(f"src:{p.src}")
        for t in ptags:
            self._ensure_tag(t)
            self.rc("tag", "add", t, f"{ln}.0", f"{ln}.end")
        return tuple(ptags) + (base,)

    def _insert_text(self, text, names):
        """Insert text; the characters that stand for a line break / page break get their own grey look."""
        pos = 0
        for i, ch in enumerate(text):
            if ch in (wm.SOFT_BREAK, wm.PAGE_BREAK):
                if i > pos:
                    self.rc("insert", "end-1c", text[pos:i], tuple(names))
                self._ensure_tag("brk")
                self.rc("insert", "end-1c", ch, tuple(names) + ("brk",))
                pos = i + 1
        if pos < len(text):
            self.rc("insert", "end-1c", text[pos:], tuple(names))

    def _put_image(self, ref, base):
        self._img_n += 1
        name = f"tbximg{self._img_n}"
        photo = self._photo(ref)
        if photo is None:
            self.rc("insert", "end-1c", wm.OBJ_CHAR, (f"opq:{ref}", base))
            return
        self.img_names[name] = ref
        self.rc("image", "create", "end-1c", "-image", photo, "-name", name, "-padx", 1, "-align", "bottom")
        self.rc("tag", "add", f"img:{ref}", "end-2c", "end-1c")

    def _photo(self, ref):
        from PIL import ImageTk
        key = (ref, self.zoom)
        if key in self._photos:
            return self._photos[key]
        img = self.model.image(ref) if self.model else None
        if img is None:
            return None
        info = self.model.refs[ref]
        w = (info.get("w") or img.width) * self.zoom
        w = max(8, min(w, self.content_px() - 10))
        h = max(8, int(w * img.height / max(img.width, 1)))
        try:
            photo = ImageTk.PhotoImage(img.convert("RGBA").resize((int(w), h)), master=self)
        except Exception:                                          # noqa: BLE001
            return None
        self._photos[key] = photo
        return photo

    def _put_table(self, b, ln):
        self._tid += 1
        tid = self._tid
        grid = b.grid if b.grid and b.grid[0] else [[""]]
        tv = TableView(self.t, self, grid, tid)
        self.tables[tid] = tv
        tv.src = b.src
        self.rc("window", "create", "end-1c", "-window", tv, "-stretch", 0, "-padx", 2, "-pady", 4)
        self._ensure_tag(f"tbl:{tid}")
        self.rc("tag", "add", f"tbl:{tid}", "end-2c", "end-1c")
        return ()

    def _put_opaque(self, b, ln):
        self._ensure_tag("opq")
        label = f"[{b.label} - kept as it is]"
        self.rc("insert", "end-1c", label, (f"opqb:{b.src}", "opq"))
        return ()

    # ---- reading the page back
    def _serialize(self):
        """The blocks the page shows now (what Save writes and what Undo keeps)."""
        self._sync_tables()
        items = self.rc("dump", "-text", "-tag", "-window", "-image", "1.0", "end-1c")
        items = [str(x) for x in items]
        active = set()
        blocks = []
        cur = {"items": [], "ptags": None, "first": None, "nl": None, "special": None, "tbl": None, "text": False}

        def finish(newline_tags):
            ptags = cur["ptags"] or newline_tags
            if cur["special"] and cur["special"][0] == "tbl":
                tv = self.tables.get(cur["special"][1])
                blocks.append(wm.TableB(tv.grid_data() if tv else [[""]], getattr(tv, "src", None)))
            elif cur["special"]:
                blocks.append(wm.OpaqueB(cur["special"][2], cur["special"][1]))
            else:
                blocks.append(self._para_from(cur["items"], [t for t in ptags if t.startswith(PARA_PREFIXES)] if ptags else []))
            cur.update(items=[], ptags=None, first=None, special=None, text=False)

        def note_first(tags):
            if cur["ptags"] is None:
                found = [t for t in tags if t.startswith(PARA_PREFIXES)]
                if found:
                    cur["ptags"] = found

        i = 0
        while i < len(items):
            key, val, idx = items[i], items[i + 1], items[i + 2]
            i += 3
            if key == "tagon":
                active.add(val)
            elif key == "tagoff":
                active.discard(val)
            elif key == "text":
                pieces = val.split("\n")
                for k, piece in enumerate(pieces):
                    if k:
                        finish([t for t in active if t.startswith(PARA_PREFIXES)])
                    if not piece:
                        continue
                    if "mk" in active:
                        continue
                    note_first(active)
                    opqb = next((t for t in active if t.startswith("opqb:")), None)
                    if opqb:
                        cur["special"] = ("opq", int(opqb[5:]), piece.strip("[]").replace(" - kept as it is", ""))
                        continue
                    ref = next((t for t in active if t.startswith("opq:")), None)
                    if ref and piece == wm.OBJ_CHAR:
                        cur["items"].append(("opq", int(ref[4:])))
                        continue
                    cur["items"].append(("t", piece, tags_to_fmt(active)))
                    cur["text"] = True
            elif key == "window":
                note_first(active)
                tid = next((int(t[4:]) for t in active if t.startswith("tbl:")), None)
                cur["special"] = ("tbl", tid)
            elif key == "image":
                note_first(active)
                ref = self.img_names.get(val)
                if ref is not None:
                    cur["items"].append(("img", ref))
        finish([t for t in active if t.startswith(PARA_PREFIXES)])
        seen = set()
        for b in blocks:                                           # a split paragraph keeps its source once
            if b.src is not None:
                if b.src in seen:
                    b.src = None
                seen.add(b.src)
        return blocks

    def _para_from(self, items, ptags):
        style, align, lst, src = "Normal", None, None, None
        for t in ptags:
            if t.startswith("st:"):
                style = untag_text(t[3:])
            elif t.startswith("al:"):
                align = t[3:]
            elif t.startswith("ls:"):
                kind, lvl = t[3], int(t[4]) if t[4:5].isdigit() else 0
                parts = t.split(":")
                num = None if len(parts) < 3 or parts[2] == "x" else parts[2]
                lst = (kind, lvl, num, parts[3] if len(parts) > 3 else ("bullet" if kind == "b" else "decimal"))
            elif t.startswith("src:") and t[4:].isdigit():
                src = int(t[4:])
        return wm.Para(style, align, lst, items, src)

    def _sync_tables(self):
        pass

    # ------------------------------------------------------------------ keeping the page tidy after each edit
    def _schedule_after(self):
        if self._after_job:
            try:
                self.after_cancel(self._after_job)
            except tk.TclError:
                pass
        self._after_job = self.after(40, self._after_edit)

    def _after_edit(self):
        self._after_job = None
        if self._loading or not self.winfo_exists():
            return
        cur = self._cur_line()
        lo, hi = max(1, min(self._edit_from, cur) - 1), min(self._last_line(), max(self._edit_from, cur) + 1)
        self._normalize(lo, hi)
        self._relayout_markers()
        self._refresh_fonts(lo, hi)
        self._clamp_cursor()
        self._sync_toolbar()
        self._update_counts()

    def _normalize(self, lo, hi):
        """Every line carries ONE set of paragraph tags over its whole length (a split or joined paragraph, pasted text...)."""
        for ln in range(lo, hi + 1):
            want = sorted(self._ptags_of(ln))
            start, end = f"{ln}.0", self._line_end(ln)
            have = set(t for t in self._line_ptags_all(ln))
            if set(want) == have and self._covers(ln, want):
                continue
            for t in have:
                self.rc("tag", "remove", t, start, end)
            for t in want:
                self._ensure_tag(t)
                self.rc("tag", "add", t, start, end)

    def _line_ptags_all(self, ln):
        found = set()
        dump = [str(x) for x in self.rc("dump", "-tag", f"{ln}.0", self._line_end(ln))]
        for k in range(0, len(dump), 3):
            if dump[k] == "tagon" and dump[k + 1].startswith(PARA_PREFIXES):
                found.add(dump[k + 1])
        found.update(t for t in self._tags_at(f"{ln}.0") if t.startswith(PARA_PREFIXES))
        return found

    def _covers(self, ln, want):
        end = f"{ln}.end"
        for t in want:
            if not self._tags_at(end) or t not in self._tags_at(end):
                return False
            if t not in self._tags_at(f"{ln}.0"):
                return False
        return True

    def _refresh_fonts(self, lo, hi):
        """Give every stretch of text on these lines the composite font that matches its look and its style."""
        for ln in range(lo, hi + 1):
            style = self._line_style(ln)
            start, end = f"{ln}.0", self._line_end(ln)
            marks = {start, end}
            dump = [str(x) for x in self.rc("dump", "-tag", start, end)]
            for k in range(0, len(dump), 3):
                marks.add(dump[k + 2])
            idxs = sorted(marks, key=lambda s: (int(s.split(".")[0]), int(s.split(".")[1])))
            for a, b in zip(idxs, idxs[1:]):
                if a == b or str(self.rc("compare", a, ">=", end)) == "1":
                    continue
                names = self._tags_at(a)
                chars = [t for t in names if t in ("b", "i") or t.startswith(CHAR_PREFIXES)]
                want = self._fd_for(style, chars)
                have = [t for t in names if t.startswith("fd:")]
                if have == [want]:
                    continue
                for t in have:
                    self.rc("tag", "remove", t, a, b)
                self.rc("tag", "add", want, a, b)

    # ---- list markers (the bullet / number at the start of a list line)
    def _marker_texts(self):
        """{line: marker text} for every list line, numbering as Word does."""
        out = {}
        counters = {}
        names = [n for n in self._configured if n.startswith("ls:")]
        lines = {}
        for name in names:
            rng = [str(x) for x in self.rc("tag", "ranges", name)]
            for k in range(0, len(rng), 2):
                a, b = rng[k], rng[k + 1]
                la, lb = int(a.split(".")[0]), int(b.split(".")[0])
                if b.endswith(".0") and lb > la:
                    lb -= 1
                for ln in range(la, lb + 1):
                    lines[ln] = name
        for ln in sorted(lines):
            parts = lines[ln].split(":")
            kind, lvl = parts[1][0], int(parts[1][1:] or 0)
            num_id = parts[2] if len(parts) > 2 else "x"
            fmt = parts[3] if len(parts) > 3 else "decimal"
            for key in [k for k in counters if k[0] == num_id and k[1] > lvl]:
                del counters[key]
            if kind == "b":
                out[ln] = (BULLETS[lvl % 3] + "\t", lines[ln])
                continue
            key = (num_id, lvl)
            if key not in counters:
                start = 1
                if self.model is not None and num_id != "x":
                    try:
                        start = self.model.num_format(num_id, lvl)[1]
                    except Exception:                              # noqa: BLE001
                        start = 1
                counters[key] = start - 1
            counters[key] += 1
            out[ln] = (number_text(fmt, counters[key]) + "\t", lines[ln])
        return out

    def _relayout_markers(self):
        self._ensure_tag("mk")
        want = self._marker_texts()
        have = {}
        rng = [str(x) for x in self.rc("tag", "ranges", "mk")]
        stray = []
        for k in range(0, len(rng), 2):
            a, b = rng[k], rng[k + 1]
            ln, col = (int(x) for x in a.split("."))
            if col == 0 and ln not in have:
                have[ln] = (b, str(self.rc("get", a, b)))
            else:
                stray.append((a, b))
        for a, b in sorted(stray, key=lambda r: (int(r[0].split(".")[0]), int(r[0].split(".")[1])), reverse=True):
            self.rc("delete", a, b)
        if stray:
            rng = [str(x) for x in self.rc("tag", "ranges", "mk")]
            have = {}
            for k in range(0, len(rng), 2):
                a, b = rng[k], rng[k + 1]
                if a.endswith(".0"):
                    have[int(a.split(".")[0])] = (b, str(self.rc("get", a, b)))
        for ln in sorted(set(have) | set(want), reverse=True):
            if ln in have and (ln not in want or have[ln][1] != want[ln][0]):
                self.rc("delete", f"{ln}.0", have[ln][0])
            if ln in want and (ln not in have or have[ln][1] != want[ln][0]):
                ptags = [t for t in self._ptags_of(ln)]
                style = self._line_style(ln)
                names = tuple(ptags) + ("mk", self._fd_for(style, []))
                self.rc("insert", f"{ln}.0", want[ln][0], names)

    def _marker_len(self, ln):
        for t in self._tags_at(f"{ln}.0"):
            if t == "mk":
                rng = [str(x) for x in self.rc("tag", "nextrange", "mk", f"{ln}.0", f"{ln}.end")]
                if rng and rng[0] == f"{ln}.0":
                    return int(rng[1].split(".")[1])
        return 0

    def _clamp_cursor(self):
        ln = self._cur_line()
        m = self._marker_len(ln)
        if m and int(str(self.rc("index", "insert")).split(".")[1]) < m:
            self.rc("mark", "set", "insert", f"{ln}.{m}")

    # ------------------------------------------------------------------ selection / formatting commands
    def _sel(self):
        r = [str(x) for x in self.rc("tag", "ranges", "sel")]
        return (r[0], r[-1]) if r else None

    def _sel_lines(self):
        s = self._sel()
        if s:
            a, b = int(s[0].split(".")[0]), int(s[1].split(".")[0])
            if s[1].endswith(".0") and b > a:
                b -= 1
            return a, b
        ln = self._cur_line()
        return ln, ln

    def _covered(self, tag, a, b):
        pos = a
        while str(self.rc("compare", pos, "<", b)) == "1":
            r = [str(x) for x in self.rc("tag", "nextrange", tag, pos, b)]
            if not r or str(self.rc("compare", r[0], ">", pos)) == "1":
                return False
            pos = r[1]
        return True

    def _changed(self, kind="format"):
        self._set_dirty()
        self._schedule_after()

    def _real_ranges(self, a, b):
        """The text between a and b without the list markers."""
        return [(a, b)]

    def toggle(self, tag):
        s = self._sel()
        if s is None:
            if tag in self.typing:
                self.typing.discard(tag)
            else:
                self.typing.add(tag)
            self._typing_fixed = True
            self._sync_toolbar(keep_typing=True)
            self.t.focus_set()
            return
        self._push_undo("format", force=True)
        self._ensure_tag(tag)
        a, b = s
        if self._covered(tag, a, b):
            self.rc("tag", "remove", tag, a, b)
        else:
            self.rc("tag", "add", tag, a, b)
        self._after_format(a, b)

    def _set_value(self, prefix, value):
        """Set (or with value None remove) one of the 'one value only' looks: size, font, colour, highlight."""
        s = self._sel()
        name = f"{prefix}{value}" if value is not None else None
        if s is None:
            self.typing = {t for t in self.typing if not t.startswith(prefix)}
            if name:
                self.typing.add(name)
            self._typing_fixed = True
            self._sync_toolbar(keep_typing=True)
            self.t.focus_set()
            return
        self._push_undo("format", force=True)
        a, b = s
        for t in [t for t in self._configured if t.startswith(prefix)] + [t for t in self._tags_in(a, b) if t.startswith(prefix)]:
            self.rc("tag", "remove", t, a, b)
        if name:
            self._ensure_tag(name)
            self.rc("tag", "add", name, a, b)
        self._after_format(a, b)

    def _tags_in(self, a, b):
        out = set()
        dump = [str(x) for x in self.rc("dump", "-tag", a, b)]
        for k in range(0, len(dump), 3):
            out.add(dump[k + 1])
        out.update(self._tags_at(a))
        return out

    def _after_format(self, a, b):
        lo, hi = int(a.split(".")[0]), int(b.split(".")[0])
        self._refresh_fonts(lo, min(hi, self._last_line()))
        self._set_dirty()
        self._sync_toolbar()
        self.t.focus_set()

    def set_font(self, name):
        name = (name or "").strip()
        if name:
            self._set_value("ff:", tag_text(name))

    def set_size(self, text):
        try:
            v = float(str(text).replace(",", "."))
        except ValueError:
            return
        if 1 <= v <= 400:
            self._set_value("sz:", f"{v:g}")

    def set_color(self, hexv):
        self._set_value("fg:", hexv)

    def set_highlight(self, hexv):
        self._set_value("hl:", hexv)

    def pick_color(self):
        res = colorchooser.askcolor(parent=self, title="Pick a colour")
        if res and res[1]:
            self.set_color(res[1].lstrip("#").lower())

    def _set_para_tags(self, prefix, tag_name, lines=None):
        """Replace the paragraph tag of one kind on the chosen lines (tag_name None = remove it)."""
        a, b = lines or self._sel_lines()
        self._push_undo("format", force=True)
        for ln in range(a, b + 1):
            start, end = f"{ln}.0", self._line_end(ln)
            for t in self._line_ptags_all(ln):
                if t.startswith(prefix):
                    self.rc("tag", "remove", t, start, end)
            if tag_name:
                self._ensure_tag(tag_name)
                self.rc("tag", "add", tag_name, start, end)
        self._relayout_markers()
        self._refresh_fonts(a, b)
        self._set_dirty()
        self._sync_toolbar()
        self._update_counts()
        self.t.focus_set()

    def set_style(self, name):
        if name and name != "Normal":
            self._set_para_tags("st:", "st:" + tag_text(name))
        else:
            self._set_para_tags("st:", None)

    def set_align(self, align):
        self._set_para_tags("al:", f"al:{align}" if align != "left" else None)

    def toggle_list(self, kind):
        a, b = self._sel_lines()
        cur = self._list_of(a)
        if cur and cur[0] == kind:
            self._set_para_tags("ls:", None, (a, b))
        else:
            fmt = "bullet" if kind == "b" else "decimal"
            lvl = cur[1] if cur else 0
            self._set_para_tags("ls:", f"ls:{kind}{lvl}:x:{fmt}", (a, b))

    def _list_of(self, ln):
        for t in self._tags_at(f"{ln}.0"):
            if t.startswith("ls:"):
                parts = t.split(":")
                return parts[1][0], int(parts[1][1:] or 0), parts[2], parts[3] if len(parts) > 3 else ""
        return None

    def change_level(self, step):
        a, b = self._sel_lines()
        self._push_undo("format", force=True)
        for ln in range(a, b + 1):
            cur = self._list_of(ln)
            if not cur:
                continue
            kind, lvl, num, fmt = cur
            lvl = max(0, min(8, lvl + step))
            start, end = f"{ln}.0", self._line_end(ln)
            for t in self._line_ptags_all(ln):
                if t.startswith("ls:"):
                    self.rc("tag", "remove", t, start, end)
            name = f"ls:{kind}{lvl}:{num}:{fmt}"
            self._ensure_tag(name)
            self.rc("tag", "add", name, start, end)
        self._relayout_markers()
        self._set_dirty()
        self._sync_toolbar()

    def _ensure_text_line(self):
        """Pictures and typed characters can't go on the line that holds a table: move the cursor below it."""
        ln = self._cur_line()
        if any(t.startswith("tbl:") for t in self._tags_at(f"{ln}.0")):
            self._leave_table_line(ln)

    def _type_text(self, text):
        self._ensure_text_line()
        self.t.focus_set()
        self.t.insert("insert", text)

    def insert_page_break(self):
        self._type_text(wm.PAGE_BREAK)

    # ---- toolbar state
    def _sync_toolbar(self, keep_typing=False):
        if self._loading or not self.winfo_exists():
            return
        try:
            ln = self._cur_line()
            marker = self._marker_len(ln)
            col = int(str(self.rc("index", "insert")).split(".")[1])
            probe = f"{ln}.{max(col - 1, marker)}" if col > marker else f"{ln}.{marker}"
            names = [t for t in self._tags_at(probe) if t in ("b", "i", "u", "s") or t.startswith(CHAR_PREFIXES)]
            s = self._sel()
            if s:
                names = [t for t in self._tags_at(s[0]) if t in ("b", "i", "u", "s") or t.startswith(CHAR_PREFIXES)]
                show = set(names)
            elif keep_typing or self._typing_fixed:
                show = set(self.typing)
            else:
                self.typing = set(names)
                show = set(self.typing)
            style = self._line_style(ln)
            look = self._style_look(style)
            f = dict(tags_to_fmt(show))
            self.style_var.set(style)
            self.font_var.set(f.get("ff", look["ff"]))
            self.size_var.set(f"{f.get('sz', look['sz']):g}")
            for k, btn in self.fmt_btns.items():
                self._mark(btn, bool(f.get(k)))
            ptags = set(self._ptags_of(ln))
            align = next((t[3:] for t in ptags if t.startswith("al:")), None) or self.model.style_props(style).get("align") or "left"
            for k, btn in self.align_btns.items():
                self._mark(btn, k == align)
            lst = self._list_of(ln)
            self._mark(self.bullet_btn, bool(lst and lst[0] == "b"))
            self._mark(self.number_btn, bool(lst and lst[0] == "n"))
        except tk.TclError:
            pass
        self._update_buttons()

    def _mark(self, btn, on):
        """Show a toggle button as pressed: the theme paints buttons flat, so the pressed look is the accent colour."""
        pal = self._pal
        bg, fg = (pal["accent"], pal["accent_fg"]) if on else (pal["button"], pal["fg"])
        btn._base_bg = bg
        btn._hover_bg = pal["accent_hover"] if on else pal["button_hover"]
        btn.configure(bg=bg, fg=fg, activebackground=btn._hover_bg, activeforeground=fg)

    def _update_buttons(self):
        self.undo_btn.configure(state="normal" if self.undo_stack else "disabled")
        self.redo_btn.configure(state="normal" if self.redo_stack else "disabled")
        self.save_btn.configure(state="normal" if self.model is not None and not self._readonly else "disabled")
        self.tool.update_title()

    def _update_counts(self):
        try:
            text = str(self.rc("get", "1.0", "end-1c"))
            words = len(text.replace(wm.OBJ_CHAR, " ").split())
            self.count_label.configure(text=f"{words} word{'s' if words != 1 else ''}, {len(text)} characters")
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ undo / redo (whole-document restore points)
    def _snapshot(self):
        return {"blocks": self._serialize(), "cursor": str(self.rc("index", "insert")), "yview": self.t.yview()[0]}

    def _push_undo(self, kind, force=False):
        if self._loading or self._readonly:
            return
        now = time.time()
        if not force and kind == self._last_kind and now - self._last_edit_t < GROUP_SECONDS:
            self._last_edit_t = now
            return
        if not force and now - self._last_edit_t < 0.05 and self.undo_stack:
            self._last_edit_t = now
            return
        self.undo_stack.append(self._snapshot())
        del self.undo_stack[:-80]
        self.redo_stack.clear()
        self._last_kind, self._last_edit_t = kind, now
        self._update_buttons()

    def _restore(self, snap):
        self._load_blocks(snap["blocks"], keep_view=False)
        try:
            self.rc("mark", "set", "insert", snap["cursor"])
        except tk.TclError:
            self.rc("mark", "set", "insert", "1.0")
        self._clamp_cursor()
        self.t.yview_moveto(snap["yview"])
        self.t.see("insert")
        self._set_dirty()
        self._sync_toolbar()

    def undo(self):
        if not self.undo_stack or self._readonly:
            return
        self.redo_stack.append(self._snapshot())
        self._restore(self.undo_stack.pop())
        self._last_kind = None
        self.say("Undone.")
        self._update_buttons()

    def redo(self):
        if not self.redo_stack or self._readonly:
            return
        self.undo_stack.append(self._snapshot())
        self._restore(self.redo_stack.pop())
        self._last_kind = None
        self.say("Redone.")
        self._update_buttons()

    def _cell_undo(self, seq):
        (self.redo if seq == "<Control-y>" or seq == "<Control-Z>" else self.undo)()
        return "break"

    # ------------------------------------------------------------------ tables
    def _cell_focus(self, view, rc):
        self._focus_cell = (view, rc)

    def _cell_key(self, view, widget, event):
        if event.keysym in ("Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Tab", "ISO_Left_Tab",
                            "Left", "Right", "Up", "Down", "Home", "End", "Prior", "Next", "Caps_Lock"):
            return None
        if event.state & 0x4 and event.keysym.lower() not in ("v", "x"):
            return None
        self._push_undo("cell")
        self._set_dirty()
        self.after(10, self._update_counts)
        return None

    def _table_at_cursor(self):
        if self._focus_cell and self._focus_cell[0].winfo_exists():
            return self._focus_cell
        ln = self._cur_line()
        for t in self._tags_at(f"{ln}.0"):
            if t.startswith("tbl:") and int(t[4:]) in self.tables:
                return self.tables[int(t[4:])], (0, 0)
        return None

    def _rebuild_table(self, view, grid, focus=(0, 0)):
        """Replace a table's cells with a new grid (rows / columns added or removed)."""
        tid = view.tid
        rng = [str(x) for x in self.rc("tag", "ranges", f"tbl:{tid}")]
        if not rng:
            return
        pos = rng[0]
        self._push_undo("table", force=True)
        src = getattr(view, "src", None)
        view.destroy()
        self.rc("delete", pos, str(self.rc("index", pos + "+1c")))
        self._tid += 1
        new = TableView(self.t, self, grid, self._tid)
        new.src = src
        self.tables[self._tid] = new
        self.tables.pop(tid, None)
        self.rc("window", "create", pos, "-window", new, "-stretch", 0, "-padx", 2, "-pady", 4)
        name = f"tbl:{self._tid}"
        self._ensure_tag(name)
        self.rc("tag", "add", name, pos, str(self.rc("index", pos + "+1c")))
        ln = int(pos.split(".")[0])
        self._normalize(ln, ln)
        self._focus_cell = None
        r, c = min(focus[0], len(new.cells) - 1), min(focus[1], len(new.cells[0]) - 1)
        new.cells[r][c].focus_set()
        self._set_dirty()
        self._update_counts()

    def table_add_row(self, view=None, after=None):
        cur = self._table_at_cursor()
        if view is None and cur is None:
            self.say("Click in a table cell first.")
            return
        view = view or cur[0]
        r = after if after is not None else (cur[1][0] if cur and cur[0] is view else len(view.cells) - 1)
        grid = view.grid_data()
        grid.insert(r + 1, [""] * len(grid[r]))
        self._rebuild_table(view, grid, (r + 1, 0))

    def table_add_col(self):
        cur = self._table_at_cursor()
        if cur is None:
            self.say("Click in a table cell first.")
            return
        view, (r, c) = cur
        grid = view.grid_data()
        for row in grid:
            row.insert(min(c + 1, len(row)), "")
        self._rebuild_table(view, grid, (r, c + 1))

    def table_del_row(self):
        cur = self._table_at_cursor()
        if cur is None:
            self.say("Click in a table cell first.")
            return
        view, (r, c) = cur
        grid = view.grid_data()
        if len(grid) <= 1:
            self.table_delete()
            return
        del grid[r]
        self._rebuild_table(view, grid, (min(r, len(grid) - 1), c))

    def table_del_col(self):
        cur = self._table_at_cursor()
        if cur is None:
            self.say("Click in a table cell first.")
            return
        view, (r, c) = cur
        grid = view.grid_data()
        if max(len(row) for row in grid) <= 1:
            self.table_delete()
            return
        for row in grid:
            if len(row) > c:
                del row[c]
        self._rebuild_table(view, grid, (r, max(0, c - 1)))

    def table_delete(self):
        cur = self._table_at_cursor()
        if cur is None:
            self.say("Click in a table cell first.")
            return
        view = cur[0]
        rng = [str(x) for x in self.rc("tag", "ranges", f"tbl:{view.tid}")]
        if not rng:
            return
        self._push_undo("table", force=True)
        view.destroy()
        self.tables.pop(view.tid, None)
        self.rc("delete", rng[0], str(self.rc("index", rng[0] + "+1c")))
        self._focus_cell = None
        self._set_dirty()
        self._schedule_after()

    def insert_table(self):
        rows = simpledialog.askinteger("Insert a table", "How many rows?", parent=self, initialvalue=3, minvalue=1, maxvalue=60)
        if not rows:
            return
        cols = simpledialog.askinteger("Insert a table", "How many columns?", parent=self, initialvalue=3, minvalue=1, maxvalue=12)
        if not cols:
            return
        self._push_undo("table", force=True)
        ln = self._cur_line()
        # a table sits on a line of its own: a new empty line below the one the cursor is on
        end = f"{ln}.end"
        ptags = [t for t in self._ptags_of(ln) if not t.startswith("src:")]
        self.rc("insert", end, "\n", tuple(ptags))
        row_ln = ln + 1
        self.rc("mark", "set", "insert", f"{row_ln}.0")
        self._tid += 1
        tv = TableView(self.t, self, [[""] * cols for _ in range(rows)], self._tid)
        tv.src = None
        self.tables[self._tid] = tv
        self.rc("window", "create", f"{row_ln}.0", "-window", tv, "-stretch", 0, "-padx", 2, "-pady", 4)
        name = f"tbl:{self._tid}"
        self._ensure_tag(name)
        self.rc("tag", "add", name, f"{row_ln}.0", f"{row_ln}.1")
        for t in self._line_ptags_all(row_ln):
            self.rc("tag", "remove", t, f"{row_ln}.0", self._line_end(row_ln))
        self.rc("insert", f"{row_ln}.end", "\n", ())            # a normal line follows, so there is room to keep typing
        self._set_dirty()
        self._schedule_after()
        self.after(60, lambda: tv.cells[0][0].focus_set())

    # ------------------------------------------------------------------ pictures
    def insert_picture(self):
        path = filedialog.askopenfilename(parent=self, title="Choose a picture",
                                          filetypes=[("Pictures", "*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff"), ("All files", "*.*")])
        if not path or self.model is None:
            return
        try:
            ref = self.model.add_picture(path)
        except Exception as exc:                                   # noqa: BLE001
            messagebox.showerror("Picture", f"That picture couldn't be opened ({exc}).", parent=self)
            return
        self._push_undo("picture", force=True)
        self._ensure_text_line()
        self._img_n += 1
        name = f"tbximg{self._img_n}"
        photo = self._photo(ref)
        if photo is None:
            return
        self.img_names[name] = ref
        at = str(self.rc("index", "insert"))
        self.rc("image", "create", at, "-image", photo, "-name", name, "-padx", 1, "-align", "bottom")
        self.rc("tag", "add", f"img:{ref}", at, at + "+1c")
        self._set_dirty()
        self._schedule_after()

    # ------------------------------------------------------------------ find and replace
    def show_find(self, replace=False):
        if not self.find_bar.winfo_ismapped():
            self.find_bar.pack(fill="x", padx=10, pady=(6, 0), before=self.desk)
        s = self._sel()
        if s and "\n" not in str(self.rc("get", s[0], s[1])):
            self.find_var.set(str(self.rc("get", s[0], s[1])))
        (self.repl_entry if replace else self.find_entry).focus_set()
        (self.repl_entry if replace else self.find_entry).select_range(0, "end")

    def hide_find(self):
        self.find_bar.pack_forget()
        self.rc("tag", "remove", "find", "1.0", "end")
        self.t.focus_set()

    def _search(self, start, backwards=False, stop=None):
        text = self.find_var.get()
        if not text:
            return None
        args = ["search", "-count", self._cnt_var()]
        if not self.case_var.get():
            args.append("-nocase")
        if backwards:
            args.append("-backwards")
        args += ["--", text, start]
        if stop:
            args.append(stop)
        try:
            found = str(self.rc(*args))
        except tk.TclError:
            return None
        if not found:
            return None
        n = int(str(self.tk.globalgetvar(self._cnt_name)) or len(text))
        return found, str(self.rc("index", f"{found}+{n}c"))

    def _cnt_var(self):
        if not hasattr(self, "_cnt_name"):
            self._cnt_name = "tbx_find_count_" + str(id(self))
            self.tk.globalsetvar(self._cnt_name, "0")
        return self._cnt_name

    def find_next(self, direction=1):
        self.rc("tag", "remove", "find", "1.0", "end")
        if not self.find_var.get():
            return None
        self._ensure_tag("find")
        s = self._sel()
        if direction > 0:
            start = s[1] if s else str(self.rc("index", "insert"))
            hit = self._search(start, stop="end") or self._search("1.0", stop=start)
        else:
            start = s[0] if s else str(self.rc("index", "insert"))
            hit = self._search(start, backwards=True, stop="1.0") or self._search("end-1c", backwards=True, stop=start)
        if not hit:
            self.find_info.configure(text="Not found")
            return None
        self.find_info.configure(text="")
        self.rc("tag", "remove", "sel", "1.0", "end")
        self.rc("tag", "add", "sel", hit[0], hit[1])
        self.rc("mark", "set", "insert", hit[1])
        self.t.see(hit[0])
        return hit

    def replace_one(self):
        s = self._sel()
        want = self.find_var.get()
        if not want:
            return
        cur = str(self.rc("get", s[0], s[1])) if s else ""
        same = cur == want or (not self.case_var.get() and cur.lower() == want.lower())
        if not s or not same:
            self.find_next(1)
            return
        self._push_undo("replace", force=True)
        self._replace_range(s[0], s[1], self.repl_var.get())
        self._set_dirty()
        self._schedule_after()
        self.find_next(1)

    def _replace_range(self, a, b, text):
        tags = [t for t in self._tags_at(a) if t in ("b", "i", "u", "s") or t.startswith(CHAR_PREFIXES + ("fd:",))]
        self.rc("delete", a, b)
        self.rc("insert", a, text, tuple(tags))

    def replace_all(self):
        want = self.find_var.get()
        if not want:
            return
        self._push_undo("replace", force=True)
        count, pos = 0, "1.0"
        while True:
            hit = self._search(pos, stop="end")
            if not hit:
                break
            self._replace_range(hit[0], hit[1], self.repl_var.get())
            pos = str(self.rc("index", f"{hit[0]}+{len(self.repl_var.get())}c"))
            count += 1
            if count > 100000:
                break
        self.find_info.configure(text=f"Replaced {count}")
        if count:
            self._set_dirty()
            self._schedule_after()
            self._relayout_markers()
            self._refresh_fonts(1, self._last_line())

    # ------------------------------------------------------------------ zoom
    def zoom_step(self, step):
        i = min(range(len(ZOOMS)), key=lambda k: abs(ZOOMS[k] - self.zoom)) + step
        self.set_zoom(ZOOMS[max(0, min(len(ZOOMS) - 1, i))])

    def set_zoom(self, z):
        if abs(z - self.zoom) < 1e-6:
            return
        view = self.t.yview()[0]
        self.zoom = z
        self.zoom_label.configure(text=f"{round(z * 100)}%")
        self._photos.clear()
        self._reconfigure_all_tags()
        self._place_page()
        self._reload_images()
        self.t.yview_moveto(view)

    def _reload_images(self):
        """Pictures are drawn at the zoom they were made for: redo them."""
        if not self.img_names:
            return
        blocks = self._serialize()
        cursor = str(self.rc("index", "insert"))
        view = self.t.yview()[0]
        self._load_blocks(blocks)
        try:
            self.rc("mark", "set", "insert", cursor)
        except tk.TclError:
            pass
        self.t.yview_moveto(view)

    # ------------------------------------------------------------------ keys and mouse
    def _bind_all(self):
        t = self.t
        t.bind("<<Cut>>", lambda e: self._push_undo("cut", force=True), add="+")
        t.bind("<<Paste>>", lambda e: self._push_undo("paste", force=True), add="+")
        t.bind("<Return>", self._on_return)
        t.bind("<KP_Enter>", self._on_return)
        t.bind("<BackSpace>", self._on_backspace)
        t.bind("<Left>", self._on_left)
        t.bind("<Home>", self._on_home)
        t.bind("<Tab>", lambda e: self._on_tab(1))
        t.bind("<ISO_Left_Tab>", lambda e: self._on_tab(-1))
        t.bind("<Shift-Tab>", lambda e: self._on_tab(-1))
        t.bind("<KeyRelease>", self._on_nav, add="+")
        t.bind("<ButtonRelease-1>", self._on_nav, add="+")
        t.bind("<Control-b>", lambda e: (self.toggle("b"), "break")[1])
        t.bind("<Control-i>", lambda e: (self.toggle("i"), "break")[1])
        t.bind("<Control-u>", lambda e: (self.toggle("u"), "break")[1])
        t.bind("<Control-a>", lambda e: (self.rc("tag", "add", "sel", "1.0", "end-1c"), "break")[1])
        t.bind("<Control-z>", lambda e: (self.undo(), "break")[1])
        t.bind("<Control-y>", lambda e: (self.redo(), "break")[1])
        t.bind("<Control-Z>", lambda e: (self.redo(), "break")[1])
        t.bind("<Control-l>", lambda e: (self.set_align("left"), "break")[1])
        t.bind("<Control-e>", lambda e: (self.set_align("center"), "break")[1])
        t.bind("<Control-r>", lambda e: (self.set_align("right"), "break")[1])
        t.bind("<Control-j>", lambda e: (self.set_align("both"), "break")[1])
        t.bind("<Control-MouseWheel>", lambda e: (self.zoom_step(1 if e.delta > 0 else -1), "break")[1])
        t.bind("<Control-Button-4>", lambda e: (self.zoom_step(1), "break")[1])
        t.bind("<Control-Button-5>", lambda e: (self.zoom_step(-1), "break")[1])
        t.bind("<Key>", self._on_key_guard, add="+")
        t.bind("<<Selection>>", lambda e: self.after_idle(self._sync_toolbar), add="+")
        top = self.winfo_toplevel()

        def bind(seq, fn):
            def run(e):
                if not self._active():
                    return None
                fn()
                return "break"
            self._key_ids.append((seq, top.bind(seq, run, add="+")))
        bind("<Control-s>", self.save)
        bind("<Control-Shift-S>", self.save_as)
        bind("<Control-o>", self.open_dialog)
        bind("<Control-f>", lambda: self.show_find(False))
        bind("<Control-h>", lambda: self.show_find(True))
        bind("<F3>", lambda: self.find_next(1))
        t.bind("<Escape>", lambda e: self.hide_find() if self.find_bar.winfo_ismapped() else None, add="+")

    def _active(self):
        try:
            return bool(self.winfo_exists() and self.winfo_ismapped() and self.tool.is_foreground())
        except tk.TclError:
            return False

    def unbind_keys(self):
        try:
            top = self.winfo_toplevel()
            for seq, fid in self._key_ids:
                top.unbind(seq, fid)
        except tk.TclError:
            pass
        self._key_ids = []

    def _wheel(self, event):
        step = -1 if (getattr(event, "delta", 0) > 0 or getattr(event, "num", 0) == 4) else 1
        mag = max(1, abs(getattr(event, "delta", 120)) // 120) if getattr(event, "delta", 0) else 1
        self.t.yview_scroll(step * mag * 3, "units")
        return "break"

    def _on_key_guard(self, event):
        """A key typed on the line that holds a table: move to a normal line first."""
        if self._readonly:
            return None
        ln = self._cur_line()
        if not any(t.startswith("tbl:") for t in self._tags_at(f"{ln}.0")):
            return None
        printable = len(event.char) == 1 and event.char.isprintable() or event.keysym in ("Return", "KP_Enter")
        if printable and not (event.state & 0x4):
            self._leave_table_line(ln)
        return None

    def _leave_table_line(self, ln):
        """The cursor is on the line that holds a table: move it to a normal line below (made if needed)."""
        below = ln + 1
        if below > self._last_line() or any(t.startswith("tbl:") for t in self._tags_at(f"{below}.0")):
            self._push_undo("typing", force=True)
            self.rc("insert", f"{ln}.end", "\n", ())
        self.rc("mark", "set", "insert", f"{ln + 1}.0")

    NAV_KEYS = {"Left", "Right", "Up", "Down", "Home", "End", "Prior", "Next"}

    def _on_nav(self, event=None):
        if self._readonly:
            return None
        if event is not None and event.type == tk.EventType.KeyRelease and event.keysym not in self.NAV_KEYS:
            return None                       # releasing Ctrl+B etc. must not forget the pending bold/italic
        self._typing_fixed = False
        self._clamp_cursor()
        self._sync_toolbar()
        return None

    def _on_return(self, event):
        if self._readonly:
            return "break"
        ln = self._cur_line()
        if any(t.startswith("tbl:") for t in self._tags_at(f"{ln}.0")):
            self._leave_table_line(ln)
            ln = self._cur_line()
        self._push_undo("return", force=True)
        s = self._sel()
        if s:
            self.rc("delete", s[0], s[1])
        lst = self._list_of(ln)
        marker = self._marker_len(ln)
        col = int(str(self.rc("index", "insert")).split(".")[1])
        line_text = str(self.rc("get", f"{ln}.{marker}", f"{ln}.end"))
        if lst and not line_text:                                  # Enter on an empty bullet: the list ends
            self._set_para_tags("ls:", None, (ln, ln))
            return "break"
        at_end = str(self.rc("compare", "insert", "==", f"{ln}.end")) == "1"
        ptags = [t for t in self._ptags_of(ln) if not t.startswith("src:")]
        look = tuple(sorted(self.typing)) + (self._fd_for(self._line_style(ln), self.typing),)
        self.rc("insert", "insert", "\n", tuple(ptags) + look)
        style = self._line_style(ln)
        if at_end and (style.startswith("Heading") or style in ("Title", "Subtitle")):
            nxt = ln + 1
            for t in self._line_ptags_all(nxt):
                if t.startswith("st:"):
                    self.rc("tag", "remove", t, f"{nxt}.0", self._line_end(nxt))
            self._refresh_fonts(nxt, nxt)
        self._set_dirty()
        self._schedule_after()
        self.rc("see", "insert")
        return "break"

    def _on_backspace(self, event):
        if self._readonly or self._sel():
            return None
        ln = self._cur_line()
        m = self._marker_len(ln)
        col = int(str(self.rc("index", "insert")).split(".")[1])
        if m and col <= m:                                         # at the start of a list item: take the list away
            self._set_para_tags("ls:", None, (ln, ln))
            return "break"
        return None

    def _on_left(self, event):
        ln = self._cur_line()
        m = self._marker_len(ln)
        col = int(str(self.rc("index", "insert")).split(".")[1])
        if m and col <= m and ln > 1 and not (event.state & 0x1):
            self.rc("mark", "set", "insert", f"{ln - 1}.end")
            return "break"
        return None

    def _on_home(self, event):
        ln = self._cur_line()
        m = self._marker_len(ln)
        if m and not (event.state & 0x4):
            self.rc("mark", "set", "insert", f"{ln}.{m}")
            if event.state & 0x1:
                return None
            self.rc("tag", "remove", "sel", "1.0", "end")
            return "break"
        return None

    def _on_tab(self, step):
        if self._readonly:
            return "break"
        ln = self._cur_line()
        if self._list_of(ln):
            self.change_level(step)
            return "break"
        if step > 0:
            return None
        return "break"

    # ------------------------------------------------------------------ files
    def _poll(self):
        """Results from the background threads (a .doc being converted)."""
        try:
            while True:
                fn = self._queue.get_nowait()
                fn()
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(150, self._poll)

    def _set_dirty(self, on=True):
        if on and self._readonly:
            return
        self.dirty = bool(on)
        self.tool.update_title()
        try:
            self.save_btn.configure(text="Save *" if self.dirty else "Save")
        except tk.TclError:
            pass

    def name(self):
        return self.path.name if self.path else "Untitled.docx"

    def needs_saving(self):
        return bool(self.dirty and not self._readonly and self.model is not None)

    def confirm_discard(self):
        if not self.needs_saving():
            return True
        ans = messagebox.askyesnocancel("Unsaved changes", f"Save your changes to {self.name()} first?", parent=self)
        if ans is None:
            return False
        return self.save() if ans else True

    def new_blank(self, ask=True):
        if ask and not self.confirm_discard():
            return
        self._open_gen += 1
        model = wm.DocModel.blank() if wm.available() else None
        self._adopt(model, None, None)
        self.say("A new document." if ask else "")

    def _adopt(self, model, path, fmt, readonly=False, keep_view=False):
        self.model = model
        self.path = Path(path) if path else None
        self.src_format = fmt
        self.undo_stack, self.redo_stack = [], []
        self._last_kind = None
        self.typing, self._typing_fixed = set(), False
        self._focus_cell = None
        if model is None:
            self.rc("configure", "-state", "disabled")
            self.say("The Word editor needs the python-docx library, which isn't in this build.")
            return
        self.cell_font = tkfont.Font(root=self, family=model.defaults["ff"], size=-max(5, int(model.defaults["sz"] * self.zoom * PX)))
        defaults = model.doc.styles.element.xpath("w:docDefaults/w:pPrDefault/w:pPr/w:spacing")
        model.defaults.setdefault("after", 8.0)
        if defaults:
            try:
                model.defaults["after"] = int(defaults[0].get(wm.qn("w:after"), "160")) / 20
            except ValueError:
                pass
        self.style_box.configure(values=model.style_names())
        for name in [n for n in self._configured if n.startswith("st:")]:
            self._configured.discard(name)
        self._fonts.clear()
        for name in list(self._fd_done):
            self.rc("tag", "delete", name)
        self._fd_done.clear()
        self._load_blocks(model.blocks, keep_view=keep_view)
        self._set_readonly(readonly)
        self._set_dirty(False)
        self._update_buttons()

    def open_dialog(self):
        path = filedialog.askopenfilename(parent=self, title="Open a Word document", initialdir=self.tool.last_dir(),
                                          filetypes=[("Word documents", "*.docx *.doc"), ("All files", "*.*")])
        if path:
            self.open_path(path)

    def open_path(self, path):
        path = Path(path)
        if not self.confirm_discard():
            return False
        self._open_gen += 1
        gen = self._open_gen
        ext = path.suffix.lower()
        if not wm.available():
            self._adopt(None, None, None)
            return False
        self.tool.busy()
        try:
            if ext == ".docx" or self._is_zip(path):
                model = wm.DocModel.open(path)
                self._adopt(model, path, "docx")
                self.say(f"Opened {path.name}.")
            else:
                return self._open_doc(path, gen)
        except (wm.WordModelError, OSError) as exc:
            self.say("")
            messagebox.showerror("Word editor", str(exc), parent=self)
            return False
        finally:
            self.tool.busy(False)
        self.tool.remember_open(path)
        return True

    @staticmethod
    def _is_zip(path):
        try:
            with open(path, "rb") as fh:
                return fh.read(4) == b"PK\x03\x04"
        except OSError:
            return False

    def _open_doc(self, path, gen):
        """An old .doc: the text at once, the formatting when Word / LibreOffice has converted it (remembered for next time)."""
        cached = cache_dir() / (cache_key(path) + ".docx")
        if cached.is_file():
            try:
                model = wm.DocModel.open(cached)
                self._adopt(model, path, "doc")
                self.say(f"Opened {path.name}.")
                self.tool.remember_open(path)
                return True
            except wm.WordModelError:
                cached.unlink(missing_ok=True)
        try:
            paras = word_engine.doc_text(path)
        except word_engine.WordError as exc:
            paras, why = None, str(exc)
        if paras is not None:
            model = wm.DocModel.from_paragraphs(paras)
            self._adopt(model, path, "doc", readonly=True)
            self.say("Opened as text - loading the layout and fonts...")
        else:
            self._adopt(wm.DocModel.blank(), None, None, readonly=True)
            self.say(f"Opening {path.name}...")
        self.tool.remember_open(path)
        self._convert_async(path, gen, text_ok=paras is not None)
        return True

    def _convert_async(self, path, gen, text_ok):
        def work():
            import tempfile
            tmp = Path(tempfile.mkdtemp(prefix="tbx_wd"))
            try:
                out = word_engine.doc_to_docx(path, tmp)
                dest = cache_dir() / (cache_key(path) + ".docx")
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(out, dest)
                tidy_cache()
                result = ("ok", dest)
            except Exception as exc:                               # noqa: BLE001
                result = ("err", str(exc))
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            self._queue.put(lambda: self._converted(path, gen, result, text_ok))
        threading.Thread(target=work, daemon=True).start()

    def _converted(self, path, gen, result, text_ok):
        if gen != self._open_gen or not self.winfo_exists():
            return
        kind, value = result
        if kind == "ok":
            try:
                model = wm.DocModel.open(value)
            except wm.WordModelError as exc:
                kind, value = "err", str(exc)
            else:
                self._adopt(model, path, "doc", keep_view=True)
                self.say(f"Opened {path.name}.")
                return
        if text_ok:
            self._set_readonly(False)
            self._set_dirty(False)
            self._update_buttons()
            self.say("Only the text could be read (Word or LibreOffice is needed for fonts and layout). You can edit it and "
                     "save it as a new .docx.")
            self.path = None
        else:
            self._set_readonly(False)
            messagebox.showerror("Word editor", f"This file couldn't be opened ({value}).", parent=self)
            self.say("")

    def save(self):
        if self.model is None or self._readonly:
            return False
        if self.path is None:
            return self.save_as()
        return self._save_to(self.path)

    def save_as(self):
        if self.model is None or self._readonly:
            return False
        start = self.path
        want = (self.src_format or "docx")
        path = filedialog.asksaveasfilename(
            parent=self, title="Save as", defaultextension="." + want, initialdir=str(start.parent) if start else self.tool.last_dir(),
            initialfile=start.name if start else "Untitled.docx",
            filetypes=[("Word document (.docx)", "*.docx"), ("Word 97-2003 document (.doc)", "*.doc")] if want == "docx"
            else [("Word 97-2003 document (.doc)", "*.doc"), ("Word document (.docx)", "*.docx")])
        if not path:
            return False
        if Path(path).suffix.lower() not in (".docx", ".doc"):
            path += "." + want
        return self._save_to(Path(path))

    def _save_to(self, path):
        self.tool.busy()
        try:
            blocks = self._serialize()
            if path.suffix.lower() == ".doc":
                import tempfile
                tmp = Path(tempfile.mkdtemp(prefix="tbx_sv")) / (path.stem + ".docx")
                try:
                    self.model.save(tmp, blocks)
                    word_engine.convert(tmp, path, "doc")
                finally:
                    shutil.rmtree(tmp.parent, ignore_errors=True)
                size = path.stat().st_size
                fmt = "doc"
            else:
                size = self.model.save(path, blocks)
                fmt = "docx"
        except (wm.WordModelError, word_engine.WordError, OSError) as exc:
            messagebox.showerror("Save", str(exc) or "Saving failed.", parent=self)
            return False
        finally:
            self.tool.busy(False)
        self.path, self.src_format = path, fmt
        self._relabel_sources(blocks)
        self._set_dirty(False)
        self.tool.remember_open(path)
        self.say(f"Saved {path.name} ({size / 1024:.0f} KB).")
        return True

    def _relabel_sources(self, blocks):
        """After a save the document in the file IS the page: draw it again from the saved blocks (same cursor and view)."""
        cursor = str(self.rc("index", "insert"))
        view = self.t.yview()[0]
        self._load_blocks(blocks, keep_view=False)
        try:
            self.rc("mark", "set", "insert", cursor)
        except tk.TclError:
            pass
        self._clamp_cursor()
        self.t.yview_moveto(view)

    # ------------------------------------------------------------------ theme
    def restyle(self, pal):
        """The page stays white like paper; only the desk and the toolbars follow the theme."""
        self._pal = dict(pal)
        try:
            self.desk.configure(bg=theme.mix(pal["bg"], pal["fg"], 0.35))
            self.page.configure(bg=PAGE_COLOR)
            self.rc("configure", "-bg", PAGE_COLOR, "-fg", PAGE_TEXT, "-insertbackground", PAGE_TEXT,
                    "-selectbackground", "#3390ff", "-selectforeground", "#ffffff", "-relief", "flat", "-highlightthickness", 0)
            for m in (self.insert_menu, self.table_menu, self.color_menu, self.hl_menu):
                m.configure(bg=pal["surface"], fg=pal["fg"], activebackground=pal["accent"], activeforeground=pal["accent_fg"],
                            bd=0, relief="flat")
            for mb in (self.insert_btn, self.table_btn):
                mb.configure(bg=pal["button"], fg=pal["fg"], activebackground=pal["button_hover"], activeforeground=pal["fg"], bd=0)
            for tv in self.tables.values():
                tv.configure(bg="#8a8a8a")
                tv.restyle()
        except tk.TclError:
            pass
        self._sync_toolbar()

    def destroy(self):
        self.unbind_keys()
        super().destroy()
