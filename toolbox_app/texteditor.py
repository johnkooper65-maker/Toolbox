"""Toolbox's text editor (what the quick viewer shows for text files): tabs, line numbers, colours for many
languages, find / replace, go to line, encodings and line endings, Notepad++-style shortcuts. No Toolbox tile - it
lives inside the viewer window (viewer.py). The non-window parts (reading / writing, colour rules, searching) are in
textlang.py."""
import os
import re
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox

from toolbox_app import textlang as TL

TEXT_CHUNK = 1_000_000
LOAD_MORE_AT = 0.93
SAVE_TYPES = [("Text files", "*.txt"), ("All files", "*.*")]
OPEN_TYPES = [("All files", "*.*"), ("Text files", "*.txt *.log *.md *.ini *.cfg *.json *.xml *.csv"),
              ("Source files", "*.py *.js *.ts *.html *.css *.java *.c *.cpp *.cs *.go *.rs *.php *.bat *.ps1 *.sh *.sql")]


def _pal():
    from toolbox_app import viewer as V
    return V


def pick_font(root):
    have = set(tkfont.families(root))
    for f in ("Consolas", "Cascadia Mono", "DejaVu Sans Mono", "Liberation Mono", "Courier New", "Courier"):
        if f in have:
            return f
    return "TkFixedFont"


_PROXY_TCL = """
proc ::toolbox_textproxy {orig grp w args} {
    set a0 [lindex $args 0]
    if {$a0 eq "edit" && [lindex $args 1] eq "separator"} {
        return [$grp]
    }
    set result [$orig {*}$args]
    switch -- $a0 {
        insert - delete - replace { event generate $w <<Change>> -when tail }
        mark {
            if {[lindex $args 1] eq "set" && [lindex $args 2] eq "insert"} { event generate $w <<Cursor>> -when tail }
        }
        yview - xview {
            set s [lindex $args 1]
            if {$s eq "moveto" || $s eq "scroll"} { event generate $w <<Scroll>> -when tail }
        }
    }
    return $result
}
"""


class ChangeText(tk.Text):
    """A Text that tells us (virtual events) when its content changes, it scrolls or the cursor moves.

    The wrapper is written in Tcl on purpose. A Python wrapper turns every ordinary Tk error (for example "no
    selection" while Tk's own Copy/Cut/Paste bindings look for one) into a Python exception that later pops out of
    mainloop() as a crash, even though Tk itself had already handled it. A Tcl wrapper lets errors behave normally."""

    def __init__(self, master, **kw):
        super().__init__(master, **kw)
        self._orig = self._w + "_orig"
        call = self.tk.call
        if not call("info", "procs", "::toolbox_textproxy"):
            self.tk.eval(_PROXY_TCL)
        grp = self.register(self._group)
        call("rename", self._w, self._orig)
        call("interp", "alias", "", self._w, "", "::toolbox_textproxy", self._orig, grp, self._w)

    def _group(self):
        """Tk starts a new undo step whenever typing switches between inserting and deleting, so a "replace" (delete + insert)
        would take two Ctrl+Z. The code calls edit_separator() before and after such a change; the first call here opens a
        group (automatic steps off) and the second closes it, so the whole change is one undo step."""
        call = self.tk.call
        if getattr(self, "_grouping", False):
            self._grouping = False
            call(self._orig, "edit", "separator")
            call(self._orig, "configure", "-autoseparators", 1)
        else:
            call(self._orig, "edit", "separator")
            call(self._orig, "configure", "-autoseparators", 0)
            self._grouping = True
            self.after_idle(self._ungroup)                  # never left open by an early return

    def _ungroup(self):
        if getattr(self, "_grouping", False):
            self._grouping = False
            try:
                self.tk.call(self._orig, "edit", "separator")
                self.tk.call(self._orig, "configure", "-autoseparators", 1)
            except tk.TclError:
                pass


class Doc:
    """One open file (a tab)."""

    def __init__(self, path):
        self.path = path
        self.name = os.path.basename(path) if path else ""
        self.enc, self.eol = "utf-8", "\r\n" if os.name == "nt" else "\n"
        self.lang = "text"
        self.frame = self.text = self.gutter = self.vbar = self.hbar = None
        self.readonly = False
        self.file = None                     # a big file being shown in pieces
        self.bom = b""
        self.pos = 0
        self.size = 0
        self.mtime = 0.0
        self.indent = ("space", 4)
        self.gutter_w = 0
        self.last_line = 0
        self.search_start = None

    @property
    def modified(self):
        try:
            return bool(self.text.edit_modified())
        except tk.TclError:
            return False

    @property
    def title(self):
        return self.name or "new"


class EditorView:
    def __init__(self, parent, viewer, path=None):
        V = _pal()
        self.V = V
        self.parent, self.v, self.root = parent, viewer, viewer.root
        self.docs = []
        self.cur = None
        self.font_family = pick_font(self.root)
        self.cfg = self._load_cfg()
        self.font_size = int(self.cfg.get("font", 11))
        self.wrap = bool(self.cfg.get("wrap", True))
        self.numbers = bool(self.cfg.get("numbers", True))
        self.autosave = bool(self.cfg.get("autosave", True))         # on by default
        try:
            r, g, b = (int(V.BG[i:i + 2], 16) for i in (1, 3, 5))
            self.dark = (0.299 * r + 0.587 * g + 0.114 * b) < 128
        except (ValueError, IndexError):
            self.dark = True
        self.alive = True
        self.colors = TL.syntax_colors(self.dark)
        self.tag = f"TbxEditor{id(self)}"
        self._root_binds = []
        self._jobs = {}
        self._untitled = 0
        self._note_job = None
        self.find_open = False
        self.var_case = tk.BooleanVar(value=False)
        self.var_word = tk.BooleanVar(value=False)
        self.var_regex = tk.BooleanVar(value=False)
        self.var_wrap_search = tk.BooleanVar(value=True)
        self.var_wrap = tk.BooleanVar(value=self.wrap)
        self.var_numbers = tk.BooleanVar(value=self.numbers)
        self.var_autosave = tk.BooleanVar(value=self.autosave)
        self.var_spaces = tk.BooleanVar(value=True)
        self.var_lang = tk.StringVar(value="text")
        self.var_enc = tk.StringVar(value="utf-8")
        self.var_eol = tk.StringVar(value="\n")
        self._checking = False

        self.frame = tk.Frame(parent, bg=V.BG)
        self.frame.pack(fill="both", expand=True)
        self._build()
        self._bind_keys()
        self.root.bind("<FocusIn>", self._focus_in, add="+")
        if path:
            self.open_path(path)
        else:
            self.new_doc()

    # ------------------------------------------------------------------ settings
    def _load_cfg(self):
        try:
            from toolbox_app import core
            return dict(core.load_config().get("editor") or {})
        except Exception:                                             # noqa: BLE001
            return {}

    def _save_cfg(self):
        try:
            from toolbox_app import core
            cfg = core.load_config()
            cfg["editor"] = {"font": self.font_size, "wrap": self.wrap, "numbers": self.numbers,
                             "autosave": bool(self.var_autosave.get())}
            core.save_config(cfg)
        except Exception:                                             # noqa: BLE001
            pass

    # ------------------------------------------------------------------ the window parts
    def _build(self):
        V = self.V
        bg, surf = V.BG, V.SURFACE
        self.menubar = tk.Frame(self.frame, bg=surf)
        self.menubar.pack(side="top", fill="x")
        self._build_menus()
        self.toolbar = tk.Frame(self.frame, bg=surf)
        self.toolbar.pack(side="top", fill="x")
        self._build_toolbar()
        tk.Frame(self.frame, bg=V.TRACK, height=1).pack(side="top", fill="x")
        self.tabbar = tk.Frame(self.frame, bg=surf)
        self.tabbar.pack(side="top", fill="x")
        self.banner = tk.Frame(self.frame, bg="#7a5b00")
        self.status = tk.Frame(self.frame, bg=surf)
        self.status.pack(side="bottom", fill="x")
        self._build_status()
        self.findbar = tk.Frame(self.frame, bg=surf, highlightthickness=1, highlightbackground=V.TRACK)
        self._build_findbar()
        self.body = tk.Frame(self.frame, bg=bg)
        self.body.pack(side="top", fill="both", expand=True)

    def _menu(self, label):
        V = self.V
        mb = tk.Menubutton(self.menubar, text=label, bg=V.SURFACE, fg=V.FG, activebackground=V.SELECT, activeforeground=V.FG,
                           relief="flat", bd=0, padx=10, pady=4, font=("Segoe UI", 10))
        mb.pack(side="left")
        mb._own_style = True                              # coloured by the editor's own palette, not the app theme
        m = tk.Menu(mb, tearoff=0, bg=V.SURFACE, fg=V.FG, activebackground=V.SELECT, activeforeground=V.FG,
                    selectcolor=V.ACCENT, bd=0)
        m._own_style = True
        mb.configure(menu=m)
        return m

    def _build_menus(self):
        f = self._menu("File")
        for item in (("New", "Ctrl+N", self.new_doc), ("Open...", "Ctrl+O", self.open_dialog),
                                ("Reload from disk", "", self.reload_current), None,
                                ("Save", "Ctrl+S", self.save), ("Save as...", "Ctrl+Alt+S", self.save_as),
                                ("Save all", "Ctrl+Shift+S", self.save_all), None,
                                ("Close tab", "Ctrl+W", self.close_tab), None,
                                ("Copy file path", "", self.copy_path), ("Show in folder", "", self.show_in_folder), None,
                                ("Close the editor", "Alt+F4", self.v.close)):
            if item is None:
                f.add_separator()
            else:
                f.add_command(label=item[0], accelerator=item[1], command=item[2])
        e = self._menu("Edit")
        for item in (("Undo", "Ctrl+Z", self.undo), ("Redo", "Ctrl+Y", self.redo), None,
                                ("Cut", "Ctrl+X", lambda: self.cur.text.event_generate("<<Cut>>")),
                                ("Copy", "Ctrl+C", lambda: self.cur.text.event_generate("<<Copy>>")),
                                ("Paste", "Ctrl+V", self.paste), ("Delete", "Del", self.delete_sel),
                                ("Select all", "Ctrl+A", self.select_all), None,
                                ("Duplicate line", "Ctrl+D", self.duplicate_line), ("Delete line", "Ctrl+L", self.delete_line),
                                ("Move line up", "Ctrl+Shift+Up", lambda: self.move_line(-1)),
                                ("Move line down", "Ctrl+Shift+Down", lambda: self.move_line(1)), None,
                                ("Toggle comment", "Ctrl+/", self.toggle_comment), ("Indent", "Tab", lambda: self.indent(False)),
                                ("Unindent", "Shift+Tab", lambda: self.indent(True)), None,
                                ("UPPERCASE", "Ctrl+Shift+U", lambda: self.change_case(True)),
                                ("lowercase", "Ctrl+U", lambda: self.change_case(False)), None,
                                ("Trim trailing spaces", "", self.trim_trailing), ("Tabs to spaces", "", self.tabs_to_spaces),
                                ("Sort selected lines", "", self.sort_lines)):
            if item is None:
                e.add_separator()
            else:
                e.add_command(label=item[0], accelerator=item[1], command=item[2])
        s = self._menu("Search")
        for item in (("Find...", "Ctrl+F", lambda: self.show_find(False)), ("Replace...", "Ctrl+H", lambda: self.show_find(True)),
                                ("Find next", "F3", lambda: self.find_step(False)), ("Find previous", "Shift+F3", lambda: self.find_step(True)),
                                None, ("Go to line...", "Ctrl+G", self.goto_line)):
            if item is None:
                s.add_separator()
            else:
                s.add_command(label=item[0], accelerator=item[1], command=item[2])
        v = self._menu("View")
        v.add_checkbutton(label="Word wrap", variable=self.var_wrap, command=self.toggle_wrap)
        v.add_checkbutton(label="Line numbers", variable=self.var_numbers, command=self.toggle_numbers)
        v.add_checkbutton(label="Tab key inserts spaces", variable=self.var_spaces, command=self.set_spaces)
        v.add_checkbutton(label="Autosave (saves a moment after you stop typing)", variable=self.var_autosave,
                          command=self.toggle_autosave)
        v.add_separator()
        v.add_command(label="Zoom in", accelerator="Ctrl++", command=lambda: self.zoom(1))
        v.add_command(label="Zoom out", accelerator="Ctrl+-", command=lambda: self.zoom(-1))
        v.add_command(label="Restore zoom", accelerator="Ctrl+0", command=lambda: self.zoom(0))
        v.add_separator()
        v.add_command(label="Full screen", accelerator="F11", command=self.v.toggle_fullscreen)
        v.add_command(label="Next tab", accelerator="Ctrl+Tab", command=lambda: self.next_tab(1))
        v.add_command(label="Previous tab", accelerator="Ctrl+Shift+Tab", command=lambda: self.next_tab(-1))
        n = self._menu("Encoding")
        for label, key in TL.ENCODINGS:
            n.add_radiobutton(label="Save as " + label, variable=self.var_enc, value=key, command=lambda k=key: self.set_encoding(k))
        n.add_separator()
        r = tk.Menu(n, tearoff=0, bg=self.V.SURFACE, fg=self.V.FG, activebackground=self.V.SELECT, activeforeground=self.V.FG)
        for label, key in TL.ENCODINGS:
            r.add_command(label=label, command=lambda k=key: self.reopen_as(k))
        n.add_cascade(label="Reopen the file as...", menu=r)
        n.add_separator()
        for ch, label in TL.EOLS.items():
            n.add_radiobutton(label="Line endings: " + label, variable=self.var_eol, value=ch, command=lambda c=ch: self.set_eol(c))
        self.lang_menu = self._menu("Language")
        for key in TL.ORDER:
            self.lang_menu.add_radiobutton(label=TL.NAMES[key], variable=self.var_lang, value=key,
                                           command=lambda k=key: self.set_language(k))

    def _build_toolbar(self):
        V = self.V
        groups = (("new", "New (Ctrl+N)", self.new_doc), ("open", "Open (Ctrl+O)", self.open_dialog),
                  ("save", "Save (Ctrl+S)", self.save), ("saveall", "Save all (Ctrl+Shift+S)", self.save_all),
                  ("close", "Close tab (Ctrl+W)", self.close_tab), None,
                  ("cut", "Cut", lambda: self.cur.text.event_generate("<<Cut>>")),
                  ("copy", "Copy", lambda: self.cur.text.event_generate("<<Copy>>")), ("paste", "Paste", self.paste), None,
                  ("undo", "Undo (Ctrl+Z)", self.undo), ("redo", "Redo (Ctrl+Y)", self.redo), None,
                  ("find", "Find (Ctrl+F)", lambda: self.show_find(False)),
                  ("replace", "Replace (Ctrl+H)", lambda: self.show_find(True)), None,
                  ("zoomin", "Zoom in (Ctrl++)", lambda: self.zoom(1)), ("zoomout", "Zoom out (Ctrl+-)", lambda: self.zoom(-1)), None,
                  ("wrap", "Word wrap", self.menu_toggle_wrap), ("numbers", "Line numbers", self.menu_toggle_numbers))
        for g in groups:
            if g is None:
                tk.Frame(self.toolbar, bg=V.TRACK, width=1, height=20).pack(side="left", padx=5, pady=4)
                continue
            name, tip, cmd = g
            c = tk.Canvas(self.toolbar, width=26, height=26, bg=V.SURFACE, highlightthickness=0, cursor="hand2")
            c.pack(side="left", padx=1, pady=2)
            self._tool_icon(c, name, V.FG)
            c.bind("<Enter>", lambda e, c=c, n=name, t=tip: (c.configure(bg=V.SELECT), self.say(t, 0)))
            c.bind("<Leave>", lambda e, c=c: c.configure(bg=V.SURFACE))
            c.bind("<Button-1>", lambda e, cmd=cmd: cmd())

    @staticmethod
    def _tool_icon(c, name, col):
        o = {"outline": col, "width": 1.5}
        f = {"fill": col, "outline": ""}
        if name == "new":
            c.create_polygon(7, 4, 15, 4, 19, 8, 19, 22, 7, 22, fill="", outline=col, width=1.5)
            c.create_line(15, 4, 15, 8, 19, 8, fill=col, width=1.5)
        elif name == "open":
            c.create_polygon(4, 9, 10, 9, 12, 11, 21, 11, 21, 21, 4, 21, fill="", outline=col, width=1.5)
        elif name in ("save", "saveall"):
            c.create_rectangle(6, 5, 20, 21, **o)
            c.create_rectangle(9, 5, 17, 10, **o)
            c.create_rectangle(9, 14, 17, 21, **o)
            if name == "saveall":
                c.create_line(3, 8, 3, 23, 18, 23, fill=col, width=1.5)
        elif name == "close":
            c.create_line(8, 8, 18, 18, fill=col, width=2)
            c.create_line(18, 8, 8, 18, fill=col, width=2)
        elif name == "cut":
            c.create_oval(6, 15, 11, 21, **o)
            c.create_oval(15, 15, 20, 21, **o)
            c.create_line(8, 15, 17, 5, fill=col, width=1.5)
            c.create_line(18, 15, 9, 5, fill=col, width=1.5)
        elif name == "copy":
            c.create_rectangle(5, 8, 15, 21, **o)
            c.create_rectangle(10, 4, 20, 17, **o)
        elif name == "paste":
            c.create_rectangle(6, 6, 20, 22, **o)
            c.create_rectangle(10, 3, 16, 8, fill=col, outline="")
        elif name in ("undo", "redo"):
            k = -1 if name == "undo" else 1
            cx = 13
            c.create_arc(7, 9, 20, 22, start=90 if k < 0 else 90, extent=180 * -k, style="arc", outline=col, width=2)
            c.create_polygon(cx - k * 1, 4, cx - k * 1, 14, cx + k * 5, 9, **f) if False else None
            c.create_polygon(13 + k * 2, 5, 13 + k * 2, 13, 13 - k * 5, 9, **f)
        elif name in ("find", "replace"):
            c.create_oval(5, 5, 16, 16, **o)
            c.create_line(15, 15, 21, 21, fill=col, width=2.2)
            if name == "replace":
                c.create_line(8, 10, 13, 10, fill=col, width=1.5)
        elif name in ("zoomin", "zoomout"):
            c.create_oval(5, 5, 16, 16, **o)
            c.create_line(15, 15, 21, 21, fill=col, width=2.2)
            c.create_line(8, 10, 13, 10, fill=col, width=1.5)
            if name == "zoomin":
                c.create_line(10.5, 7.5, 10.5, 12.5, fill=col, width=1.5)
        elif name == "wrap":
            c.create_line(5, 8, 21, 8, fill=col, width=1.5)
            c.create_line(5, 14, 17, 14, 17, 19, 12, 19, fill=col, width=1.5)
            c.create_polygon(12, 16, 12, 22, 8, 19, **f)
        elif name == "numbers":
            for i, y in enumerate((6, 12, 18)):
                c.create_text(7, y, text=str(i + 1), fill=col, font=("Consolas", 7), anchor="c")
                c.create_line(11, y, 21, y, fill=col, width=1.5)

    def _build_status(self):
        V = self.V
        st = self.status

        def lab(side, width=None, cmd=None, pad=8):
            la = tk.Label(st, bg=V.SURFACE, fg=V.MUTED, font=("Segoe UI", 9), anchor="w", padx=pad,
                          cursor="hand2" if cmd else "")
            if width:
                la.configure(width=width)
            la.pack(side=side)
            if cmd:
                la.bind("<Button-1>", lambda e: cmd(e))
            return la
        self.lbl_note = tk.Label(st, bg=V.SURFACE, fg=V.ACCENT, font=("Segoe UI", 9), anchor="w", padx=8)
        self.lbl_note.pack(side="left")
        self.lbl_lang = lab("right", 18, lambda e: self._pop(self.lang_menu, e))
        self.lbl_enc = lab("right", 16, lambda e: self._enc_pop(e))
        self.lbl_eol = lab("right", 16, lambda e: self._eol_pop(e))
        self.lbl_pos = lab("right", 34)
        self.lbl_len = lab("right", 26)

    def _pop(self, menu, e):
        menu.tk_popup(e.x_root, e.y_root)
        menu.grab_release()

    def _enc_pop(self, e):
        m = tk.Menu(self.root, tearoff=0, bg=self.V.SURFACE, fg=self.V.FG, activebackground=self.V.SELECT, activeforeground=self.V.FG)
        for label, key in TL.ENCODINGS:
            m.add_command(label="Save as " + label, command=lambda k=key: self.set_encoding(k))
        self._pop(m, e)

    def _eol_pop(self, e):
        m = tk.Menu(self.root, tearoff=0, bg=self.V.SURFACE, fg=self.V.FG, activebackground=self.V.SELECT, activeforeground=self.V.FG)
        for ch, label in TL.EOLS.items():
            m.add_command(label=label, command=lambda c=ch: self.set_eol(c))
        self._pop(m, e)

    def _build_findbar(self):
        V = self.V
        fb = self.findbar
        r1 = tk.Frame(fb, bg=V.SURFACE)
        r1.pack(fill="x", padx=6, pady=(5, 2))
        r2 = tk.Frame(fb, bg=V.SURFACE)
        r2.pack(fill="x", padx=6, pady=(0, 2))
        self.find_row2 = r2
        r3 = tk.Frame(fb, bg=V.SURFACE)
        r3.pack(fill="x", padx=6, pady=(0, 5))

        def entry(parent):
            e = tk.Entry(parent, bg=V.BG, fg=V.FG, insertbackground=V.FG, relief="flat", highlightthickness=1,
                         highlightbackground=V.TRACK, highlightcolor=V.ACCENT, font=("Segoe UI", 10), width=36)
            return e

        def button(parent, text, cmd, width=12):
            return tk.Button(parent, text=text, command=cmd, bg=V.BG, fg=V.FG, activebackground=V.SELECT, activeforeground=V.FG,
                             relief="flat", bd=0, padx=8, pady=2, width=width, cursor="hand2", font=("Segoe UI", 9))
        tk.Label(r1, text="Find:", bg=V.SURFACE, fg=V.FG, width=9, anchor="w", font=("Segoe UI", 10)).pack(side="left")
        self.find_entry = entry(r1)
        self.find_entry.pack(side="left", padx=4, ipady=2)
        button(r1, "Find next", lambda: self.find_step(False), 10).pack(side="left", padx=2)
        button(r1, "Previous", lambda: self.find_step(True), 10).pack(side="left", padx=2)
        button(r1, "Count", self.count_all, 7).pack(side="left", padx=2)
        tk.Button(r1, text="x", command=self.hide_find, bg=V.SURFACE, fg=V.MUTED, activebackground=V.SELECT, relief="flat", bd=0,
                  cursor="hand2", font=("Segoe UI", 11)).pack(side="right")
        tk.Label(r2, text="Replace with:", bg=V.SURFACE, fg=V.FG, width=9, anchor="w", font=("Segoe UI", 10)).pack(side="left")
        self.repl_entry = entry(r2)
        self.repl_entry.pack(side="left", padx=4, ipady=2)
        button(r2, "Replace", self.replace_one, 10).pack(side="left", padx=2)
        button(r2, "Replace all", self.replace_everything, 10).pack(side="left", padx=2)
        for text, var in (("Match case", self.var_case), ("Whole word", self.var_word), ("Regular expression", self.var_regex),
                          ("Wrap around", self.var_wrap_search)):
            tk.Checkbutton(r3, text=text, variable=var, bg=V.SURFACE, fg=V.FG, selectcolor=V.BG, activebackground=V.SURFACE,
                           activeforeground=V.FG, font=("Segoe UI", 9), command=self.find_changed).pack(side="left", padx=(0, 10))
        self.find_msg = tk.Label(r3, bg=V.SURFACE, fg=V.MUTED, font=("Segoe UI", 9), anchor="w")
        self.find_msg.pack(side="left", padx=6)
        for e in (self.find_entry, self.repl_entry):
            e.bind("<Return>", lambda ev: (self.find_step(False), "break")[1])
            e.bind("<Shift-Return>", lambda ev: (self.find_step(True), "break")[1])
            e.bind("<Escape>", lambda ev: (self.hide_find(), "break")[1])
            e.bind("<F3>", lambda ev: (self.find_step(False), "break")[1])
            e.bind("<Shift-F3>", lambda ev: (self.find_step(True), "break")[1])
        self.find_entry.bind("<KeyRelease>", lambda ev: self.find_changed() if ev.keysym not in ("Return", "Shift_L", "Shift_R", "F3", "Escape") else None)

    # ------------------------------------------------------------------ keys
    def _bind_keys(self):
        r = self.root
        tag = self.tag

        def reg(seq, fn):
            r.bind_class(tag, seq, lambda e, fn=fn: (fn(), "break")[1])

        for seq, fn in (("<Control-n>", self.new_doc), ("<Control-o>", self.open_dialog), ("<Control-s>", self.save),
                        ("<Control-Alt-s>", self.save_as), ("<Control-S>", self.save_all), ("<Control-w>", self.close_tab),
                        ("<Control-f>", lambda: self.show_find(False)), ("<Control-h>", lambda: self.show_find(True)),
                        ("<Control-g>", self.goto_line), ("<F3>", lambda: self.find_step(False)),
                        ("<Shift-F3>", lambda: self.find_step(True)), ("<Control-Tab>", lambda: self.next_tab(1)),
                        ("<Control-Shift-Tab>", lambda: self.next_tab(-1)), ("<Control-ISO_Left_Tab>", lambda: self.next_tab(-1)),
                        ("<Control-Next>", lambda: self.next_tab(1)), ("<Control-Prior>", lambda: self.next_tab(-1)),
                        ("<Control-plus>", lambda: self.zoom(1)), ("<Control-equal>", lambda: self.zoom(1)),
                        ("<Control-KP_Add>", lambda: self.zoom(1)), ("<Control-minus>", lambda: self.zoom(-1)),
                        ("<Control-KP_Subtract>", lambda: self.zoom(-1)), ("<Control-Key-0>", lambda: self.zoom(0)),
                        ("<Control-z>", self.undo), ("<Control-y>", self.redo), ("<Control-Z>", self.redo),
                        ("<Control-a>", self.select_all), ("<Control-d>", self.duplicate_line), ("<Control-l>", self.delete_line),
                        ("<Control-slash>", self.toggle_comment), ("<Control-u>", lambda: self.change_case(False)),
                        ("<Control-U>", lambda: self.change_case(True)), ("<Control-Shift-Up>", lambda: self.move_line(-1)),
                        ("<Control-Shift-Down>", lambda: self.move_line(1)), ("<Shift-Tab>", lambda: self.indent(True)),
                        ("<ISO_Left_Tab>", lambda: self.indent(True)), ("<Control-v>", self.paste), ("<<Paste>>", self.paste)):
            reg(seq, fn)

    def tag_widget(self, w):
        w.bindtags((self.tag,) + tuple(w.bindtags()))

    # ------------------------------------------------------------------ documents
    def _font(self):
        return (self.font_family, self.font_size)

    def new_doc(self, path=None, select=True):
        V = self.V
        doc = Doc(path)
        if not path:
            self._untitled += 1
            doc.name = f"new {self._untitled}"
            doc.untitled = True
        f = tk.Frame(self.body, bg=V.BG)
        doc.frame = f
        f.grid_rowconfigure(0, weight=1)
        f.grid_columnconfigure(1, weight=1)
        gut = tk.Canvas(f, width=40, bg=V.SURFACE, highlightthickness=0, bd=0, cursor="arrow")
        txt = ChangeText(f, bg=V.BG, fg=V.FG, insertbackground=V.FG, selectbackground=V.SELECT, selectforeground=V.FG,
                         inactiveselectbackground=V.SELECT, borderwidth=0, highlightthickness=0, font=self._font(),
                         wrap="word" if self.wrap else "none", undo=True, maxundo=-1, autoseparators=True, padx=8, pady=4,
                         insertwidth=2, spacing1=1, spacing3=1, tabs=(self._tab_px(),))
        vbar = tk.Scrollbar(f, command=lambda *a, d=doc: self._yview(d, *a))
        hbar = tk.Scrollbar(f, orient="horizontal", command=txt.xview)
        txt.configure(yscrollcommand=lambda a, b, d=doc: self._yscroll(d, a, b), xscrollcommand=hbar.set)
        gut.grid(row=0, column=0, sticky="ns")
        txt.grid(row=0, column=1, sticky="nsew")
        vbar.grid(row=0, column=2, sticky="ns")
        if not self.wrap:
            hbar.grid(row=1, column=0, columnspan=3, sticky="ew")
        doc.gutter, doc.text, doc.vbar, doc.hbar = gut, txt, vbar, hbar
        self._configure_tags(doc)
        self._bind_text(doc)
        if not self.numbers:
            gut.grid_remove()
        self.docs.append(doc)
        if select:
            self.select(doc)
        self.refresh_tabs()
        return doc

    def _tab_px(self, width=4):
        return tkfont.Font(font=self._font()).measure("0") * width

    def _configure_tags(self, doc):
        V, t = self.V, doc.text
        for name, col in self.colors.items():
            t.tag_configure("s_" + name, foreground=col)
        t.tag_configure("s_head", foreground=self.colors["head"], font=(self.font_family, self.font_size, "bold"))
        t.tag_configure("curline", background=V.blend(V.BG, V.FG, .07))
        t.tag_configure("find", background="#8a6d00" if self.dark else "#ffe58a", foreground="#ffffff" if self.dark else "#000000")
        t.tag_configure("bracket", background=V.blend(V.BG, V.ACCENT, .45), foreground=V.FG)
        t.tag_configure("selword", background=V.blend(V.BG, V.ACCENT, .22))
        t.tag_lower("curline")
        t.tag_raise("find")
        t.tag_raise("bracket")
        t.tag_raise("sel")

    def _bind_text(self, doc):
        t = doc.text
        self.tag_widget(t)
        t.bind("<<Change>>", lambda e, d=doc: self._changed(d), add="+")
        t.bind("<<Cursor>>", lambda e, d=doc: self._cursor_moved(d), add="+")
        t.bind("<<Scroll>>", lambda e, d=doc: self._scrolled(d), add="+")
        t.bind("<Configure>", lambda e, d=doc: self._schedule("gutter", self._draw_gutter, d, delay=10), add="+")
        t.bind("<<Modified>>", lambda e, d=doc: self._modified_flag(d), add="+")
        t.bind("<Return>", lambda e, d=doc: self._return(d))
        t.bind("<KP_Enter>", lambda e, d=doc: self._return(d))
        t.bind("<Tab>", lambda e, d=doc: self._tab(d))
        t.bind("<Control-MouseWheel>", lambda e: (self.zoom(1 if e.delta > 0 else -1), "break")[1])
        t.bind("<Control-Button-4>", lambda e: (self.zoom(1), "break")[1])
        t.bind("<Control-Button-5>", lambda e: (self.zoom(-1), "break")[1])
        for seq, step in (("<Shift-MouseWheel>", None), ("<Shift-Button-4>", -1), ("<Shift-Button-5>", 1)):   # sideways: Shift + wheel
            t.bind(seq, lambda e, d=doc, st=step: self._scroll_sideways(d, (-1 if e.delta > 0 else 1) if st is None else st))
        t.bind("<Button-3>", lambda e, d=doc: self._context_menu(e, d))
        t.bind("<ButtonRelease-1>", lambda e, d=doc: self._cursor_moved(d), add="+")
        t.bind("<Key>", lambda e, d=doc: self._key_guard(e, d), add="+")
        t.bind("<<Cut>>", lambda e, d=doc: "break" if d.readonly else None)
        d_gut = doc.gutter
        d_gut.bind("<Button-1>", lambda e, d=doc: self._gutter_click(e, d))
        d_gut.bind("<MouseWheel>", lambda e, d=doc: d.text.yview_scroll(-1 if e.delta > 0 else 1, "units"))

    def _scroll_sideways(self, doc, direction):
        """Scroll long lines left / right. Word wrap has no sideways to scroll, so scrolling sideways turns it off."""
        if self.wrap:
            self.var_wrap.set(False)
            self.toggle_wrap()
            self.say("Word wrap is off so long lines can scroll sideways (View > Word wrap turns it back on)")
        doc.text.xview_scroll(direction * 4, "units")
        return "break"

    def _key_guard(self, e, doc):
        if doc.readonly and e.char and e.char.isprintable() and not (e.state & 4):
            self.say("This large file is open read-only (use 'Load everything and edit' above)")
            return "break"
        return None

    def _context_menu(self, e, doc):
        V = self.V
        m = tk.Menu(self.root, tearoff=0, bg=V.SURFACE, fg=V.FG, activebackground=V.SELECT, activeforeground=V.FG)
        for label, cmd in (("Cut", lambda: doc.text.event_generate("<<Cut>>")), ("Copy", lambda: doc.text.event_generate("<<Copy>>")),
                           ("Paste", self.paste), ("Select all", self.select_all), None,
                           ("Find...", lambda: self.show_find(False)), ("Replace...", lambda: self.show_find(True)),
                           ("Go to line...", self.goto_line), None, ("Toggle comment", self.toggle_comment)):
            if cmd is None:
                m.add_separator()
            else:
                m.add_command(label=label, command=cmd)
        m.tk_popup(e.x_root, e.y_root)
        m.grab_release()
        return "break"

    # ------------------------------------------------------------------ opening / reading
    def open_dialog(self):
        paths = filedialog.askopenfilenames(parent=self.root, title="Open", filetypes=OPEN_TYPES,
                                            initialdir=os.path.dirname(self.cur.path) if self.cur and self.cur.path else None)
        for p in paths:
            self.open_path(p)

    def open_path(self, path):
        path = os.path.abspath(str(path))
        for d in self.docs:
            if d.path and os.path.normcase(d.path) == os.path.normcase(path):
                self.select(d)
                return d
        replace = None
        if len(self.docs) == 1 and getattr(self.docs[0], "untitled", False) and not self.docs[0].modified \
                and self.docs[0].text.index("end-1c") == "1.0":
            replace = self.docs[0]
        doc = self.new_doc(path, select=False)
        doc.name = os.path.basename(path)
        ok = self._read_into(doc, path)
        if replace is not None:
            self._drop(replace)
        if not ok:
            self._drop(doc)
            if not self.docs:
                self.new_doc()
            return None
        self.select(doc)
        self.refresh_tabs()
        return doc

    def _read_into(self, doc, path):
        t = doc.text
        try:
            st = os.stat(path)
            doc.size, doc.mtime = st.st_size, st.st_mtime
            doc.readonly_file = not os.access(path, os.W_OK)
            if st.st_size > TL.LARGE:
                return self._read_big(doc, path)
            with open(path, "rb") as f:
                raw = f.read()
        except OSError as e:
            messagebox.showerror("Toolbox editor", f"Couldn't open\n{path}\n\n{e}", parent=self.root)
            return False
        text, doc.enc, doc.eol = TL.decode_file(raw)
        doc.lang = TL.language_for(path, text[:120].split("\n", 1)[0])
        doc.indent = TL.indent_style(text)
        t.configure(undo=False)
        t.insert("1.0", text)
        t.edit_reset()
        t.configure(undo=True)
        t.edit_modified(False)
        t.mark_set("insert", "1.0")
        return True

    def _read_big(self, doc, path):
        """A file over LARGE: read it a piece at a time (read-only) so it opens at once."""
        doc.file = open(path, "rb")
        doc.bom = doc.file.read(4)
        doc.file.seek(0)
        doc.pos = 0
        doc.readonly = True
        doc.lang = "text"
        doc.enc = "utf-16le" if doc.bom.startswith(b"\xff\xfe") else ("utf-16be" if doc.bom.startswith(b"\xfe\xff") else "utf-8")
        doc.eol = "\r\n" if os.name == "nt" else "\n"
        self._load_more(doc)
        doc.text.configure(undo=False)
        doc.text.edit_modified(False)
        doc.text.mark_set("insert", "1.0")
        return True

    def _load_more(self, doc):
        if doc.file is None:
            return
        raw = doc.file.read(TEXT_CHUNK)
        if not raw:
            self._close_file(doc)
            return
        if len(raw) == TEXT_CHUNK:
            cut = raw.rfind(b"\n")
            if cut > 0:
                doc.file.seek(-(len(raw) - cut - 1), 1)
                raw = raw[:cut + 1]
        utf16 = doc.bom.startswith((b"\xff\xfe", b"\xfe\xff"))
        if utf16 and len(raw) % 2:
            raw += doc.file.read(1)
        if doc.pos > 0 and utf16:
            raw = doc.bom[:2] + raw
        doc.pos += len(raw)
        text = self.V.decode_text(raw).replace("\r\n", "\n")
        doc.text.insert("end-1c" if doc.pos > len(raw) else "1.0", text)
        doc.text.edit_modified(False)
        if doc.pos >= doc.size:
            self._close_file(doc)
        self.show_banner(doc)

    def _close_file(self, doc):
        try:
            if doc.file is not None:
                doc.file.close()
        except OSError:
            pass
        doc.file = None

    def maybe_more(self):
        """Called by the viewer's heartbeat: a big file shown in pieces loads the next piece near the end."""
        d = self.cur
        if d is not None and d.file is not None and d.text.yview()[1] > LOAD_MORE_AT:
            self._load_more(d)

    def load_everything(self):
        d = self.cur
        if d is None or d.file is None:
            if d is not None:
                d.readonly = False
                d.text.configure(undo=True)
                self.show_banner(d)
            return
        if d.size > 150_000_000:
            messagebox.showinfo("Toolbox editor", "This file is too big to edit here (over 150 MB). You can still read it.", parent=self.root)
            return
        self.say("Loading the rest of the file...", 0)
        self.root.update_idletasks()
        while d.file is not None:
            self._load_more(d)
        d.readonly = False
        d.text.configure(undo=True)
        d.text.edit_modified(False)
        d.lang = TL.language_for(d.path or "")
        self.show_banner(d)
        self._refresh_all(d)
        self.say("Loaded. You can edit now.")

    def show_banner(self, doc):
        for ch in self.banner.winfo_children():
            ch.destroy()
        if doc is not self.cur or not doc.readonly:
            self.banner.pack_forget()
            return
        self.banner.pack(side="top", fill="x", before=self.body)
        more = "  (more loads as you scroll)" if doc.file is not None else ""
        tk.Label(self.banner, text=f"Large file ({doc.size / 1e6:.1f} MB): shown read-only{more}.", bg="#7a5b00", fg="#ffffff",
                 font=("Segoe UI", 9)).pack(side="left", padx=8, pady=3)
        tk.Button(self.banner, text="Load everything and edit", command=self.load_everything, bg="#a67c00", fg="#ffffff",
                  activebackground="#c99700", relief="flat", bd=0, padx=8, pady=1, cursor="hand2",
                  font=("Segoe UI", 9)).pack(side="left", padx=4)

    def reload_current(self):
        d = self.cur
        if d is None or not d.path:
            return
        if d.modified and not messagebox.askyesno("Toolbox editor", f"Discard your changes to {d.name} and load it again from disk?", parent=self.root):
            return
        self._reload(d)

    def _reload(self, d):
        try:
            with open(d.path, "rb") as f:
                raw = f.read()
            st = os.stat(d.path)
        except OSError as e:
            self.say(f"Couldn't reload: {e}")
            return
        text, d.enc, d.eol = TL.decode_file(raw)
        y = d.text.yview()[0]
        ins = d.text.index("insert")
        d.text.configure(undo=False)
        d.text.delete("1.0", "end")
        d.text.insert("1.0", text)
        d.text.configure(undo=True)
        d.text.edit_reset()
        d.text.edit_modified(False)
        d.mtime, d.size = st.st_mtime, st.st_size
        try:
            d.text.mark_set("insert", ins)
        except tk.TclError:
            pass
        d.text.yview_moveto(y)
        self._refresh_all(d)
        self.refresh_tabs()
        self.say("Reloaded from disk")

    def reopen_as(self, enc):
        d = self.cur
        if d is None or not d.path:
            return
        if d.modified and not messagebox.askyesno("Toolbox editor", "Your changes will be lost. Reopen the file anyway?", parent=self.root):
            return
        try:
            with open(d.path, "rb") as f:
                raw = f.read()
        except OSError as e:
            self.say(f"Couldn't read: {e}")
            return
        bom = {"utf-8-sig": b"\xef\xbb\xbf", "utf-16le": b"\xff\xfe", "utf-16be": b"\xfe\xff"}.get(enc, b"")
        if bom and raw.startswith(bom):
            raw = raw[len(bom):]
        codec = {"utf-8-sig": "utf-8", "utf-16le": "utf-16-le", "utf-16be": "utf-16-be"}.get(enc, enc)
        text = raw.decode(codec, errors="replace")
        d.eol = TL.detect_eol(text)
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        d.enc = enc
        d.text.configure(undo=False)
        d.text.delete("1.0", "end")
        d.text.insert("1.0", text)
        d.text.configure(undo=True)
        d.text.edit_reset()
        d.text.edit_modified(False)
        self._refresh_all(d)
        self.say("Reopened as " + TL.ENC_NAMES.get(enc, enc))

    # ------------------------------------------------------------------ tabs
    def select(self, doc):
        self.cur = doc
        for d in self.docs:
            d.frame.place_forget()
        doc.frame.place(x=0, y=0, relwidth=1, relheight=1)
        doc.frame.lift()
        self.var_lang.set(doc.lang)
        self.var_enc.set(doc.enc)
        self.var_eol.set(doc.eol)
        self.var_spaces.set(doc.indent[0] == "space")
        self.refresh_tabs()
        self.show_banner(doc)
        self._refresh_all(doc)
        self._update_title()
        doc.text.focus_set()
        def focus():
            try:
                if doc.text.winfo_exists():                       # the tab may have been closed in the meantime
                    doc.text.focus_set()
            except tk.TclError:
                pass
        self.root.after(5, focus)

    def _drop(self, doc):
        self._close_file(doc)
        if doc in self.docs:
            self.docs.remove(doc)
        try:
            doc.frame.destroy()
        except tk.TclError:
            pass
        if self.cur is doc:
            self.cur = None

    def close_tab(self, doc=None):
        doc = doc or self.cur
        if doc is None:
            return
        self._autosave(doc)
        if doc.modified and not doc.readonly:
            ans = messagebox.askyesnocancel("Toolbox editor", f"Save changes to {doc.title}?", parent=self.root)
            if ans is None:
                return
            if ans and not self.save(doc):
                return
        i = self.docs.index(doc)
        self._drop(doc)
        if not self.docs:
            self.v.close()
            return
        self.select(self.docs[min(i, len(self.docs) - 1)])

    def next_tab(self, d):
        if len(self.docs) > 1 and self.cur is not None:
            self.select(self.docs[(self.docs.index(self.cur) + d) % len(self.docs)])

    def refresh_tabs(self):
        V = self.V
        for ch in self.tabbar.winfo_children():
            ch.destroy()
        for d in self.docs:
            active = d is self.cur
            bg = V.BG if active else V.SURFACE
            fr = tk.Frame(self.tabbar, bg=bg, highlightthickness=0)
            fr.pack(side="left", padx=(0, 1))
            tk.Frame(fr, bg=V.ACCENT if active else V.SURFACE, height=2).pack(side="top", fill="x")
            name = d.title if len(d.title) <= 28 else d.title[:12] + "..." + d.title[-13:]
            mod = d.modified
            la = tk.Label(fr, text=("● " if mod else "") + name, bg=bg, fg=(V.ACCENT if mod else (V.FG if active else V.MUTED)),
                          font=("Segoe UI", 9), padx=8, pady=3, cursor="hand2")
            la.pack(side="left")
            x = tk.Label(fr, text="×", bg=bg, fg=V.MUTED, font=("Segoe UI", 11), padx=4, cursor="hand2")
            x.pack(side="left")
            for w in (fr, la):
                w.bind("<Button-1>", lambda e, d=d: self.select(d))
                w.bind("<Button-2>", lambda e, d=d: self.close_tab(d))
            x.bind("<Button-1>", lambda e, d=d: self.close_tab(d))
            x.bind("<Enter>", lambda e, x=x: x.configure(fg="#ff6b6b"))
            x.bind("<Leave>", lambda e, x=x: x.configure(fg=V.MUTED))
            la.bind("<Enter>", lambda e, d=d: self.say(d.path or d.title, 0))

    def _update_title(self):
        d = self.cur
        if d is None:
            return
        text = f"{d.title}{' *' if d.modified else ''}  -  Toolbox editor"
        hook = getattr(self.v, "set_title", None)                   # inside a tool the tool's own header shows it
        hook(text) if hook else self.root.title(text)

    def _modified_flag(self, doc):
        self.refresh_tabs()
        self._update_title()

    # ------------------------------------------------------------------ scheduling the (cheap) refreshes
    def _schedule(self, key, fn, *args, delay=30):
        k = (key, id(args[0]) if args else 0)
        if k in self._jobs:
            return
        def run():
            self._jobs.pop(k, None)
            try:
                fn(*args)
            except tk.TclError:
                pass
        self._jobs[k] = self.root.after(delay, run)

    def _changed(self, doc):
        doc.search_start = None
        self._autosave_arm(doc)
        self._schedule("gutter", self._draw_gutter, doc, delay=10)
        self._schedule("hl", self._highlight, doc, delay=90)
        self._schedule("status", self._update_status, doc, delay=40)
        self._schedule("cur", self._mark_cursor, doc, delay=30)

    def _cursor_moved(self, doc):
        self._schedule("status", self._update_status, doc, delay=30)
        self._schedule("cur", self._mark_cursor, doc, delay=20)
        self._schedule("gutter", self._draw_gutter, doc, delay=15)

    def _scrolled(self, doc):
        self._schedule("gutter", self._draw_gutter, doc, delay=5)
        if self._big(doc):
            self._schedule("hl", self._highlight, doc, delay=50)

    def _yview(self, doc, *args):
        doc.text.yview(*args)

    def _yscroll(self, doc, a, b):
        doc.vbar.set(a, b)
        self._scrolled(doc)

    def _refresh_all(self, doc):
        self._draw_gutter(doc)
        self._update_status(doc)
        self._mark_cursor(doc)
        self._schedule("hl", self._highlight, doc, delay=15)

    def _big(self, doc):
        return getattr(doc, "nchars", 0) > TL.FULL_HIGHLIGHT

    @staticmethod
    def _char_count(doc):
        try:
            n = doc.text.count("1.0", "end-1c", "chars")
            return (n[0] if isinstance(n, (tuple, list)) else n) or 0
        except tk.TclError:
            return 0

    # ------------------------------------------------------------------ colours, gutter, status
    def _highlight(self, doc):
        t = doc.text
        lexer = TL.lexer_for(doc.lang)
        doc.nchars = self._char_count(doc)
        total = int(t.index("end-1c").split(".")[0])
        if lexer.regex is None:
            for name in TL.Lexer.TAGS + ("head",):
                t.tag_remove("s_" + name, "1.0", "end")
            self._mark_find(doc)
            return
        if doc.nchars <= TL.FULL_HIGHLIGHT:
            first, last = 1, total
        else:
            top = int(t.index("@0,0").split(".")[0])
            bottom = int(t.index(f"@0,{max(1, t.winfo_height())}").split(".")[0])
            first, last = max(1, top - 150), min(total, bottom + 150)
        start, end = f"{first}.0", f"{last}.end"
        chunk = t.get(start, end)
        for name in TL.Lexer.TAGS:
            t.tag_remove("s_" + name, start, end)
        for tag, idxs in TL.to_indices(lexer.tokens(chunk), chunk, first).items():
            t.tag_add("s_" + tag, *idxs)
        self._mark_find(doc)

    def _draw_gutter(self, doc):
        if not self.numbers:
            return
        V = self.V
        t, g = doc.text, doc.gutter
        lines = int(t.index("end-1c").split(".")[0])
        digits = max(3, len(str(lines)))
        fnt = tkfont.Font(font=self._font())
        w = fnt.measure("0") * digits + 18
        if w != doc.gutter_w:
            g.configure(width=w)
            doc.gutter_w = w
        g.delete("all")
        h = t.winfo_height()
        cur = int(t.index("insert").split(".")[0])
        i = t.index("@0,0")
        small = (self.font_family, max(7, self.font_size - 1))
        while True:
            info = t.dlineinfo(i)
            if info is None:
                break
            y = info[1]
            if y > h:
                break
            ln = int(i.split(".")[0])
            g.create_text(w - 8, y + 1, anchor="ne", text=str(ln), fill=V.FG if ln == cur else V.MUTED, font=small)
            nxt = t.index(f"{i} +1line")
            if nxt == i:
                break
            i = nxt

    def _gutter_click(self, e, doc):
        t = doc.text
        idx = t.index(f"@0,{e.y}")
        line = idx.split(".")[0]
        t.tag_remove("sel", "1.0", "end")
        t.tag_add("sel", f"{line}.0", f"{line}.end+1c")
        t.mark_set("insert", f"{line}.0")
        t.focus_set()

    def _update_status(self, doc):
        if doc is not self.cur:
            return
        t = doc.text
        line, col = t.index("insert").split(".")
        try:
            sel = len(t.get("sel.first", "sel.last"))
            sl = t.get("sel.first", "sel.last").count("\n") + 1
            seltxt = f"Sel : {sel} | {sl}"
        except tk.TclError:
            seltxt = "Sel : 0"
        total_lines = int(t.index("end-1c").split(".")[0])
        chars = self._char_count(doc)
        more = "+" if doc.file is not None else ""
        self.lbl_len.configure(text=f"length : {chars:,}{more}   lines : {total_lines:,}{more}")
        self.lbl_pos.configure(text=f"Ln : {line}   Col : {int(col) + 1}   {seltxt}")
        self.lbl_eol.configure(text=TL.EOLS.get(doc.eol, "Unix (LF)"))
        self.lbl_enc.configure(text=TL.ENC_NAMES.get(doc.enc, doc.enc))
        self.lbl_lang.configure(text=TL.NAMES.get(doc.lang, "Normal text") + ("   [read-only]" if doc.readonly else ""))

    def _mark_cursor(self, doc):
        t = doc.text
        t.tag_remove("curline", "1.0", "end")
        t.tag_remove("bracket", "1.0", "end")
        t.tag_add("curline", "insert linestart", "insert lineend+1c")
        try:
            ins = t.index("insert")
            line, col = (int(x) for x in ins.split("."))
            start = max(1, line - 400)
            base = f"{start}.0"
            chunk = t.get(base, f"{line + 400}.end")
            off = len(t.get(base, ins))
            pair = TL.match_bracket(chunk, off)
            if pair:
                for p in pair:
                    t.tag_add("bracket", f"{base}+{p}c", f"{base}+{p + 1}c")
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ editing commands
    def _text(self):
        return self.cur.text if self.cur else None

    def undo(self):
        t = self._text()
        if t is not None and not self.cur.readonly:
            try:
                t.edit_undo()
            except tk.TclError:
                pass

    def redo(self):
        t = self._text()
        if t is not None and not self.cur.readonly:
            try:
                t.edit_redo()
            except tk.TclError:
                pass

    def select_all(self):
        t = self._text()
        if t is not None:
            t.tag_add("sel", "1.0", "end-1c")
            t.mark_set("insert", "end-1c")

    def paste(self):
        t, d = self._text(), self.cur
        if t is None or d.readonly:
            return
        try:
            data = self.root.clipboard_get()
        except tk.TclError:
            return
        data = data.replace("\r\n", "\n").replace("\r", "\n")
        t.edit_separator()
        try:
            t.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        t.insert("insert", data)
        t.see("insert")
        t.edit_separator()

    def delete_sel(self):
        t = self._text()
        if t is not None and not self.cur.readonly:
            try:
                t.delete("sel.first", "sel.last")
            except tk.TclError:
                t.delete("insert")

    def _unit(self, doc):
        return " " * doc.indent[1] if doc.indent[0] == "space" else "\t"

    def _sel_lines(self, t):
        """(first line, last line) the selection touches, or the cursor's line."""
        try:
            a, b = t.index("sel.first"), t.index("sel.last")
            la, lb = int(a.split(".")[0]), int(b.split(".")[0])
            if b.endswith(".0") and lb > la:
                lb -= 1
            return la, lb
        except tk.TclError:
            ln = int(t.index("insert").split(".")[0])
            return ln, ln

    def _replace_lines(self, t, la, lb, new_lines):
        had_sel = bool(t.tag_ranges("sel"))
        t.edit_separator()
        t.delete(f"{la}.0", f"{lb}.end")
        t.insert(f"{la}.0", "\n".join(new_lines))
        t.edit_separator()
        if had_sel:                                                # the same lines stay selected (press again to undo the change)
            t.tag_remove("sel", "1.0", "end")
            t.tag_add("sel", f"{la}.0", f"{la + len(new_lines) - 1}.end")
            t.mark_set("insert", f"{la + len(new_lines) - 1}.end")

    def _return(self, doc):
        if doc.readonly:
            return "break"
        t = doc.text
        t.edit_separator()
        try:
            t.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        line = t.get("insert linestart", "insert")
        lead = TL.auto_indent(line, doc.lang, self._unit(doc))
        rest = t.get("insert", "insert lineend")
        if rest.strip() and rest.lstrip()[0] in ")]}" and lead != line[:len(line) - len(line.lstrip(" \t"))]:
            t.insert("insert", "\n" + lead + "\n" + line[:len(line) - len(line.lstrip(" \t"))])
            t.mark_set("insert", "insert-1line lineend")
        else:
            t.insert("insert", "\n" + lead)
        t.see("insert")
        t.edit_separator()
        return "break"

    def _tab(self, doc):
        if doc.readonly:
            return "break"
        t = doc.text
        try:
            a, b = t.index("sel.first"), t.index("sel.last")
            if a.split(".")[0] != b.split(".")[0]:
                self.indent(False)
                return "break"
            t.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        unit = self._unit(doc)
        if doc.indent[0] == "space":
            col = int(t.index("insert").split(".")[1])
            n = doc.indent[1] - (col % doc.indent[1])
            unit = " " * n
        t.insert("insert", unit)
        return "break"

    def indent(self, back):
        d = self.cur
        if d is None or d.readonly:
            return
        t = d.text
        la, lb = self._sel_lines(t)
        lines = t.get(f"{la}.0", f"{lb}.end").split("\n")
        self._replace_lines(t, la, lb, TL.indent_lines(lines, self._unit(d), back))
        t.tag_remove("sel", "1.0", "end")
        t.tag_add("sel", f"{la}.0", f"{lb}.end")

    def toggle_comment(self):
        d = self.cur
        if d is None or d.readonly:
            return
        prefix = TL.COMMENT.get(d.lang, "")
        if not prefix:
            self.say("No comment style for this language")
            return
        t = d.text
        la, lb = self._sel_lines(t)
        lines = t.get(f"{la}.0", f"{lb}.end").split("\n")
        self._replace_lines(t, la, lb, TL.toggle_comment(lines, prefix))

    def duplicate_line(self):
        d = self.cur
        if d is None or d.readonly:
            return
        t = d.text
        la, lb = self._sel_lines(t)
        block = t.get(f"{la}.0", f"{lb}.end")
        t.edit_separator()
        t.insert(f"{lb}.end", "\n" + block)
        t.edit_separator()

    def delete_line(self):
        d = self.cur
        if d is None or d.readonly:
            return
        t = d.text
        la, lb = self._sel_lines(t)
        t.edit_separator()
        t.delete(f"{la}.0", f"{lb}.end+1c")
        t.edit_separator()

    def move_line(self, delta):
        d = self.cur
        if d is None or d.readonly:
            return
        t = d.text
        la, lb = self._sel_lines(t)
        total = int(t.index("end-1c").split(".")[0])
        if (delta < 0 and la <= 1) or (delta > 0 and lb >= total):
            return
        block = t.get(f"{la}.0", f"{lb}.end")
        t.edit_separator()
        if delta < 0:
            above = t.get(f"{la - 1}.0", f"{la - 1}.end")
            self._replace_lines(t, la - 1, lb, [block, above])
            t.tag_remove("sel", "1.0", "end")
            t.tag_add("sel", f"{la - 1}.0", f"{lb - 1}.end")
            t.mark_set("insert", f"{la - 1}.0")
        else:
            below = t.get(f"{lb + 1}.0", f"{lb + 1}.end")
            self._replace_lines(t, la, lb + 1, [below, block])
            t.tag_remove("sel", "1.0", "end")
            t.tag_add("sel", f"{la + 1}.0", f"{lb + 1}.end")
            t.mark_set("insert", f"{la + 1}.0")
        t.edit_separator()

    def change_case(self, upper):
        d = self.cur
        if d is None or d.readonly:
            return
        t = d.text
        try:
            a, b = t.index("sel.first"), t.index("sel.last")
        except tk.TclError:
            return
        s = t.get(a, b)
        t.edit_separator()
        t.delete(a, b)
        t.insert(a, s.upper() if upper else s.lower())
        t.tag_add("sel", a, f"{a}+{len(s)}c")
        t.edit_separator()

    def _whole_edit(self, fn, note):
        d = self.cur
        if d is None or d.readonly:
            return
        t = d.text
        text = t.get("1.0", "end-1c")
        new = fn(text)
        if new == text:
            self.say("Nothing to change")
            return
        y = t.yview()[0]
        ins = t.index("insert")
        t.edit_separator()
        t.delete("1.0", "end")
        t.insert("1.0", new)
        t.edit_separator()
        try:
            t.mark_set("insert", ins)
        except tk.TclError:
            pass
        t.yview_moveto(y)
        self.say(note)

    def trim_trailing(self):
        self._whole_edit(lambda s: re.sub(r"[ \t]+$", "", s, flags=re.M), "Trailing spaces removed")

    def tabs_to_spaces(self):
        n = self.cur.indent[1] if self.cur else 4
        self._whole_edit(lambda s: s.expandtabs(n), "Tabs changed to spaces")

    def sort_lines(self):
        d = self.cur
        if d is None or d.readonly:
            return
        t = d.text
        la, lb = self._sel_lines(t)
        if la == lb:
            self.say("Select the lines to sort first")
            return
        lines = t.get(f"{la}.0", f"{lb}.end").split("\n")
        self._replace_lines(t, la, lb, sorted(lines, key=lambda s: s.lower()))

    def goto_line(self):
        d = self.cur
        if d is None:
            return
        total = int(d.text.index("end-1c").split(".")[0])
        s = self.ask("Go to line", f"Line number (1 - {total:,}), or line:column", "")
        if not s:
            return
        m = re.match(r"\s*(\d+)\s*(?:[:,]\s*(\d+))?", s)
        if not m:
            return
        ln = max(1, min(total, int(m.group(1))))
        col = max(0, int(m.group(2) or 1) - 1)
        d.text.mark_set("insert", f"{ln}.{col}")
        d.text.tag_remove("sel", "1.0", "end")
        d.text.see("insert")
        d.text.focus_set()
        self._cursor_moved(d)

    def ask(self, title, label, initial=""):
        """A small themed question box -> the text typed, or None."""
        V = self.V
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=V.SURFACE)
        win.transient(self.root)
        win.resizable(False, False)
        tk.Label(win, text=label, bg=V.SURFACE, fg=V.FG, font=("Segoe UI", 10), padx=14, pady=10).pack()
        e = tk.Entry(win, bg=V.BG, fg=V.FG, insertbackground=V.FG, relief="flat", highlightthickness=1, highlightbackground=V.TRACK,
                     highlightcolor=V.ACCENT, font=("Segoe UI", 11), width=24)
        e.pack(padx=14, ipady=3)
        e.insert(0, initial)
        result = {"v": None}

        def ok(_e=None):
            result["v"] = e.get()
            win.destroy()
        row = tk.Frame(win, bg=V.SURFACE)
        row.pack(pady=10)
        for text, cmd in (("OK", ok), ("Cancel", win.destroy)):
            tk.Button(row, text=text, command=cmd, bg=V.BG, fg=V.FG, activebackground=V.SELECT, activeforeground=V.FG, relief="flat",
                      bd=0, padx=14, pady=3, cursor="hand2").pack(side="left", padx=4)
        e.bind("<Return>", ok)
        win.bind("<Escape>", lambda _e: win.destroy())
        win.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_width()) // 2
        y = self.root.winfo_rooty() + 120
        win.geometry(f"+{max(0, x)}+{max(0, y)}")
        e.focus_set()
        e.select_range(0, "end")
        try:
            win.grab_set()
        except tk.TclError:
            pass
        self.root.wait_window(win)
        return result["v"]

    # ------------------------------------------------------------------ find / replace
    def show_find(self, replace):
        d = self.cur
        if d is None:
            return
        if not self.find_open:
            self.findbar.pack(side="bottom", fill="x", before=self.body)
            self.find_open = True
        if replace:
            self.find_row2.pack(fill="x", padx=6, pady=(0, 2), after=self.find_row2.master.winfo_children()[0])
        else:
            self.find_row2.pack_forget()
        try:
            sel = d.text.get("sel.first", "sel.last")
            if sel and "\n" not in sel:
                self.find_entry.delete(0, "end")
                self.find_entry.insert(0, sel)
        except tk.TclError:
            pass
        self.find_entry.focus_set()
        self.find_entry.select_range(0, "end")
        self.find_changed()

    def hide_find(self):
        if self.find_open:
            self.findbar.pack_forget()
            self.find_open = False
        d = self.cur
        if d is not None:
            d.text.tag_remove("find", "1.0", "end")
            d.text.focus_set()

    def _pattern(self):
        s = self.find_entry.get()
        if not s:
            return None
        try:
            return TL.build_pattern(s, self.var_case.get(), self.var_word.get(), self.var_regex.get())
        except Exception as e:                                        # noqa: BLE001
            self.find_msg.configure(text=f"Not a valid pattern: {e}", fg="#ff6b6b")
            return None

    def find_changed(self):
        d = self.cur
        if d is None:
            return
        self.find_msg.configure(text="", fg=self.V.MUTED)
        d.search_start = d.text.index("insert")
        self._mark_find(d)

    def _mark_find(self, doc):
        t = doc.text
        t.tag_remove("find", "1.0", "end")
        if not self.find_open:
            return
        rx = self._pattern()
        if rx is None:
            return
        total = int(t.index("end-1c").split(".")[0])
        top = int(t.index("@0,0").split(".")[0])
        bottom = int(t.index(f"@0,{max(1, t.winfo_height())}").split(".")[0])
        first, last = max(1, top - 5), min(total, bottom + 5)
        chunk = t.get(f"{first}.0", f"{last}.end")
        toks = []
        for m in rx.finditer(chunk):
            if m.end() > m.start():
                toks.append(("find", m.start(), m.end()))
            if len(toks) > 3000:
                break
        for tag, idxs in TL.to_indices(toks, chunk, first).items():
            t.tag_add(tag, *idxs)

    def _offsets(self, text):
        starts = [0]
        for i, ch in enumerate(text):
            if ch == "\n":
                starts.append(i + 1)
        return starts

    def _to_offset(self, starts, index):
        line, col = (int(x) for x in index.split("."))
        return starts[min(line, len(starts)) - 1] + col

    def _to_index(self, starts, off):
        import bisect
        line = bisect.bisect_right(starts, off)
        return f"{line}.{off - starts[line - 1]}"

    def find_step(self, backwards):
        d = self.cur
        if d is None:
            return
        if not self.find_open:
            self.show_find(False)
            return
        rx = self._pattern()
        if rx is None:
            return
        t = d.text
        text = t.get("1.0", "end-1c")
        starts = self._offsets(text)
        try:
            a = self._to_offset(starts, t.index("sel.first"))
            b = self._to_offset(starts, t.index("sel.last"))
            pos = a if backwards else b
        except tk.TclError:
            pos = self._to_offset(starts, t.index("insert"))
        hit = TL.find_next(rx, text, pos, self.var_wrap_search.get(), backwards)
        if hit is None or (hit[0] == hit[1] and False):
            self.find_msg.configure(text="Not found", fg="#ff6b6b")
            return
        if hit[1] == hit[0]:
            hit = (hit[0], hit[0])
        wrapped = (hit[0] < pos) if not backwards else (hit[0] > pos)
        self._select_range(d, starts, hit)
        self.find_msg.configure(text="Reached the " + ("start" if backwards else "end") + " - went around" if wrapped else "", fg=self.V.MUTED)

    def _select_range(self, d, starts, hit):
        t = d.text
        i0, i1 = self._to_index(starts, hit[0]), self._to_index(starts, hit[1])
        t.tag_remove("sel", "1.0", "end")
        t.tag_add("sel", i0, i1)
        t.mark_set("insert", i1)
        t.see(i0)
        self._cursor_moved(d)

    def count_all(self):
        d = self.cur
        rx = self._pattern()
        if d is None or rx is None:
            return
        n = TL.count_matches(rx, d.text.get("1.0", "end-1c"))
        self.find_msg.configure(text=f"{n:,} match{'es' if n != 1 else ''}" if n < 100000 else "100,000+ matches", fg=self.V.MUTED)

    def replace_one(self):
        d = self.cur
        rx = self._pattern()
        if d is None or rx is None or d.readonly:
            return
        t = d.text
        repl = self.repl_entry.get()
        try:
            a, b = t.index("sel.first"), t.index("sel.last")
            sel = t.get(a, b)
        except tk.TclError:
            sel = None
        if sel is not None and rx.fullmatch(sel) is not None:
            new = rx.sub(repl, sel, count=1) if self.var_regex.get() else repl
            t.edit_separator()
            t.delete(a, b)
            t.insert(a, new)
            t.edit_separator()
            t.mark_set("insert", f"{a}+{len(new)}c")
        self.find_step(False)

    def replace_everything(self):
        d = self.cur
        rx = self._pattern()
        if d is None or rx is None or d.readonly:
            return
        t = d.text
        text = t.get("1.0", "end-1c")
        try:
            new, n = TL.replace_all(rx, text, self.repl_entry.get(), self.var_regex.get())
        except Exception as e:                                        # noqa: BLE001
            self.find_msg.configure(text=f"Couldn't replace: {e}", fg="#ff6b6b")
            return
        if not n:
            self.find_msg.configure(text="Nothing to replace", fg="#ff6b6b")
            return
        y = t.yview()[0]
        ins = t.index("insert")
        t.edit_separator()
        t.delete("1.0", "end")
        t.insert("1.0", new)
        t.edit_separator()
        try:
            t.mark_set("insert", ins)
        except tk.TclError:
            pass
        t.yview_moveto(y)
        self.find_msg.configure(text=f"Replaced {n:,}", fg=self.V.MUTED)

    # ------------------------------------------------------------------ view / settings
    def toggle_wrap(self):
        self.wrap = bool(self.var_wrap.get())
        for d in self.docs:
            d.text.configure(wrap="word" if self.wrap else "none")
            if self.wrap:
                d.hbar.grid_remove()
            else:
                d.hbar.grid(row=1, column=0, columnspan=3, sticky="ew")
        self._save_cfg()
        if self.cur:
            self._refresh_all(self.cur)

    def menu_toggle_wrap(self):
        self.var_wrap.set(not self.var_wrap.get())
        self.toggle_wrap()

    def toggle_numbers(self):
        self.numbers = bool(self.var_numbers.get())
        for d in self.docs:
            if self.numbers:
                d.gutter.grid()
            else:
                d.gutter.grid_remove()
        self._save_cfg()
        if self.cur:
            self._refresh_all(self.cur)

    def menu_toggle_numbers(self):
        self.var_numbers.set(not self.var_numbers.get())
        self.toggle_numbers()

    def set_spaces(self):
        d = self.cur
        if d is not None:
            d.indent = ("space", d.indent[1] if d.indent[0] == "space" else 4) if self.var_spaces.get() else ("tab", 4)

    def zoom(self, d):
        self.font_size = 11 if d == 0 else max(6, min(48, self.font_size + d))
        for doc in self.docs:
            doc.text.configure(font=self._font(), tabs=(self._tab_px(),))
            doc.text.tag_configure("s_head", font=(self.font_family, self.font_size, "bold"))
            doc.gutter_w = 0
        self._save_cfg()
        if self.cur:
            self._refresh_all(self.cur)
        self.say(f"Zoom {round(self.font_size / 11 * 100)}%")

    def set_language(self, lang):
        d = self.cur
        if d is not None:
            d.lang = lang
            for name in TL.Lexer.TAGS:
                d.text.tag_remove("s_" + name, "1.0", "end")
            self._highlight(d)
            self._update_status(d)

    def set_encoding(self, enc):
        d = self.cur
        if d is not None and d.enc != enc:
            d.enc = enc
            d.text.edit_modified(True)
            self._update_status(d)
            self.say("Will be saved as " + TL.ENC_NAMES.get(enc, enc))

    def set_eol(self, eol):
        d = self.cur
        if d is not None and d.eol != eol:
            d.eol = eol
            d.text.edit_modified(True)
            self._update_status(d)

    # ------------------------------------------------------------------ autosave
    AUTOSAVE_MS = 1500

    def toggle_autosave(self):
        self.autosave = bool(self.var_autosave.get())
        self._save_cfg()
        if self.autosave:
            for d in self.docs:
                if d.modified:
                    self._autosave_arm(d)
        self.say("Autosave is " + ("on" if self.autosave else "off"))

    def _autosave_arm(self, doc):
        """Debounced: (re)start the countdown each time the text changes."""
        if not self.autosave or not self.alive or not doc.path or doc.readonly or doc.file is not None:
            return
        k = ("autosave", id(doc))
        old = self._jobs.pop(k, None)
        if old is not None:
            try:
                self.root.after_cancel(old)
            except tk.TclError:
                pass

        def run():
            self._jobs.pop(k, None)
            self._autosave(doc)
        try:
            self._jobs[k] = self.root.after(self.AUTOSAVE_MS, run)
        except tk.TclError:
            pass

    def _autosave(self, doc):
        """Quietly write a file-backed tab to its own file. Never asks anything and never overwrites a file that
        changed on disk in the meantime (the usual 'file changed' prompt handles that)."""
        try:
            if (not self.autosave or not self.alive or doc not in self.docs or not doc.path or doc.readonly
                    or doc.file is not None or getattr(doc, "readonly_file", False) or not doc.modified):
                return False
            if os.path.exists(doc.path) and abs(os.stat(doc.path).st_mtime - doc.mtime) >= 0.001:
                return False
            text = doc.text.get("1.0", "end-1c")
            data = TL.encode_text(text, doc.enc, doc.eol)
            write_file(doc.path, data)
            st = os.stat(doc.path)
            doc.mtime, doc.size = st.st_mtime, st.st_size
            doc.text.edit_modified(False)
        except (OSError, UnicodeEncodeError, tk.TclError):
            return False
        self.refresh_tabs()
        self._update_title()
        self.say("Autosaved " + doc.name, 1.2)
        return True

    def _autosave_all(self):
        for d in list(self.docs):
            if d.modified:
                self._autosave(d)

    # ------------------------------------------------------------------ saving
    def save_all(self):
        for d in list(self.docs):
            if d.modified and not d.readonly:
                if not self.save(d):
                    break

    def save_as(self, doc=None):
        return self.save(doc, ask=True)

    def save(self, doc=None, ask=False):
        d = doc or self.cur
        if d is None:
            return False
        if d.readonly:
            messagebox.showinfo("Toolbox editor", "This large file is open read-only. Use 'Load everything and edit' first.", parent=self.root)
            return False
        path = d.path
        if ask or not path:
            ext = TL and (os.path.splitext(d.name)[1] or ".txt")
            path = filedialog.asksaveasfilename(parent=self.root, title="Save as", initialfile=d.name or "new.txt",
                                                initialdir=os.path.dirname(d.path) if d.path else None, defaultextension=ext,
                                                filetypes=SAVE_TYPES)
            if not path:
                return False
        text = d.text.get("1.0", "end-1c")
        try:
            data = TL.encode_text(text, d.enc, d.eol)
        except UnicodeEncodeError:
            if not messagebox.askyesno("Toolbox editor", f"Some characters can't be stored in {TL.ENC_NAMES.get(d.enc, d.enc)}.\nSave as UTF-8 instead?", parent=self.root):
                return False
            d.enc = "utf-8"
            data = TL.encode_text(text, d.enc, d.eol)
        try:
            write_file(path, data)
        except OSError as e:
            if not ask and messagebox.askyesno("Toolbox editor", f"Couldn't save\n{path}\n\n{e}\n\nSave a copy somewhere else?", parent=self.root):
                return self.save(d, ask=True)
            return False
        changed_name = d.path != path
        d.path = path
        d.name = os.path.basename(path)
        d.untitled = False
        try:
            st = os.stat(path)
            d.mtime, d.size = st.st_mtime, st.st_size
        except OSError:
            pass
        d.text.edit_modified(False)
        if changed_name:
            d.lang = TL.language_for(path, text[:120].split("\n", 1)[0])
            self.var_lang.set(d.lang)
            self._highlight(d)
        self.refresh_tabs()
        self._update_title()
        self._update_status(d)
        self.say("Saved " + d.name)
        return True

    def copy_path(self):
        d = self.cur
        if d is not None and d.path:
            self.root.clipboard_clear()
            self.root.clipboard_append(d.path)
            self.say("Path copied")

    def show_in_folder(self):
        d = self.cur
        if d is None or not d.path:
            return
        try:
            if os.name == "nt":
                import subprocess
                subprocess.Popen(["explorer", "/select,", os.path.normpath(d.path)])
            else:
                self.say(os.path.dirname(d.path))
        except OSError:
            pass

    # ------------------------------------------------------------------ messages / focus
    def say(self, text, seconds=2.8):
        self.lbl_note.configure(text=text)
        if self._note_job is not None:
            try:
                self.root.after_cancel(self._note_job)
            except tk.TclError:
                pass
            self._note_job = None
        if seconds:
            self._note_job = self.root.after(int(seconds * 1000), lambda: self.lbl_note.configure(text=""))

    def _focus_in(self, e):
        if not self.alive or e.widget is not self.root or self._checking or self.cur is None:
            return
        d = self.cur
        if not d.path or d.file is not None:
            return
        try:
            m = os.stat(d.path).st_mtime
        except OSError:
            return
        if abs(m - d.mtime) < 0.001:
            return
        self._checking = True
        try:
            d.mtime = m
            if not d.modified:
                self._reload(d)
                self.say(f"{d.name} changed on disk - reloaded")
            elif messagebox.askyesno("Toolbox editor", f"{d.name} was changed by another program.\nLoad the new version (your changes here are lost)?",
                                     parent=self.root):
                self._reload(d)
        finally:
            self.root.after(300, lambda: setattr(self, "_checking", False))

    # ------------------------------------------------------------------ closing
    def escape(self):
        if self.find_open:
            self.hide_find()
            return True
        if self.v.fullscreen:
            return False
        return True                                                  # Esc never closes an editor by accident

    def can_close(self):
        self._autosave_all()
        for d in list(self.docs):
            if d.modified and not d.readonly:
                self.select(d)
                ans = messagebox.askyesnocancel("Toolbox editor", f"Save changes to {d.title}?", parent=self.root)
                if ans is None:
                    return False
                if ans and not self.save(d):
                    return False
                if not ans:
                    d.text.edit_modified(False)
        return True

    def destroy(self):
        self.alive = False
        for job in list(self._jobs.values()):
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass
        self._jobs.clear()
        for d in self.docs:
            self._close_file(d)
        try:
            self.root.unbind_class(self.tag, "<Control-s>")
        except tk.TclError:
            pass
        try:
            self.frame.destroy()
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ for the viewer / tests
    @property
    def text(self):
        return self.cur.text if self.cur else None

    def toggle_wrap_key(self):
        self.menu_toggle_wrap()


def write_file(path, data):
    """Write bytes next to the file and swap them in (a crash can't leave half a file); falls back to writing in place."""
    tmp = path + ".tbx-tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        try:
            os.replace(tmp, path)
            return
        except OSError:
            pass
    finally:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
    with open(path, "wb") as f:
        f.write(data)
