"""Registry Explorer: browse the Windows registry with quick access to the places you use most, change values
safely (every change can be undone), and switch common Windows settings on and off with Quick fixes."""
import subprocess
import sys
import threading
import time
import tkinter as tk

from toolbox_app import dpi
from tkinter import filedialog, messagebox, ttk

from toolbox_app import registry_engine as re_
from toolbox_app import startup_engine as se
from toolbox_app.core import BaseTool, load_config, save_config

SETTINGS_KEY = "regexplorer"
SEP = "\x1f"
DENIED_TEXT = ("Windows does not allow this change. Close Toolbox and start it again with \"Run as administrator\" "
               "to change this part of the registry.")
ASK_ADMIN_TEXT = ("This change needs administrator permission.\n\nWindows will ask you to approve it, and then "
                  "Toolbox carries on. You do not have to restart anything.\n\nContinue?")
DECLINED_TEXT = "Cancelled. Windows did not get administrator permission, so nothing was changed."
RESTART_TEXT = {"explorer": "Some changes show up after File Explorer restarts.",
                "signout": "Some changes show up after you sign out and back in."}


def _card(parent):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="x", padx=6, pady=(8, 0))
    inner = tk.Frame(card)
    inner.pack(fill="x", padx=12, pady=10)
    return inner


def restart_explorer(run=subprocess.run, popen=subprocess.Popen, sleep=time.sleep, platform=None):
    """Close File Explorer's shell so Windows starts it again (it picks up changed settings). If Windows does not
    bring it back by itself within a few seconds, start it."""
    if (platform or sys.platform) != "win32":
        raise re_.RegError("File Explorer can only be restarted on Windows.")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    run(["taskkill", "/f", "/im", "explorer.exe"], capture_output=True, creationflags=flags)
    for _ in range(8):
        sleep(0.5)
        out = run(["tasklist", "/fi", "imagename eq explorer.exe", "/nh"], capture_output=True, text=True,
                  creationflags=flags)
        if "explorer.exe" in (getattr(out, "stdout", "") or "").lower():
            return "restarted"
    popen(["explorer.exe"])
    return "started"


class ValueDialog(tk.Toplevel):
    """Create or edit a value: name, type and data. `result` is (name, type, data) or None."""

    def __init__(self, parent, name="", vtype="REG_SZ", data=None, editing=False):
        super().__init__(parent)
        self.title("Edit value" if editing else "New value")
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.result = None
        self.editing = editing
        pad = {"padx": 12, "pady": 4}
        tk.Label(self, text="Name").grid(row=0, column=0, sticky="w", **pad)
        self.name_var = tk.StringVar(value=name)
        self.name_entry = tk.Entry(self, textvariable=self.name_var, width=44, state="disabled" if editing else "normal")
        self.name_entry.grid(row=0, column=1, sticky="ew", **pad)
        tk.Label(self, text="(leave empty for the default value)", fg="#888888").grid(row=1, column=1, sticky="w", padx=12)
        tk.Label(self, text="Type").grid(row=2, column=0, sticky="w", **pad)
        self.type_var = tk.StringVar(value=vtype)
        self.type_box = ttk.Combobox(self, textvariable=self.type_var, values=re_.TYPES, state="disabled" if editing else "readonly",
                                     width=20)
        self.type_box.grid(row=2, column=1, sticky="w", **pad)
        self.type_box.bind("<<ComboboxSelected>>", lambda e: self._type_changed())
        tk.Label(self, text="Data").grid(row=3, column=0, sticky="nw", **pad)
        self.data_text = tk.Text(self, width=44, height=6, wrap="word")
        self.data_text.grid(row=3, column=1, sticky="ew", **pad)
        self.hint = tk.Label(self, text="", fg="#888888", justify="left", wraplength=360)
        self.hint.grid(row=4, column=1, sticky="w", padx=12)
        row = tk.Frame(self)
        row.grid(row=5, column=0, columnspan=2, pady=10)
        self.ok_btn = tk.Button(row, text="OK", width=10, command=self.ok)
        self.ok_btn.pack(side="left", padx=6)
        tk.Button(row, text="Cancel", width=10, command=self.destroy).pack(side="left", padx=6)
        self.bind("<Escape>", lambda e: self.destroy())
        if data is not None:
            self.data_text.insert("1.0", re_.edit_text(vtype, data))
        self._type_changed(keep_text=True)
        (self.data_text if editing else self.name_entry).focus_set()

    def _type_changed(self, keep_text=False):
        t = self.type_var.get()
        self.hint.config(text={"REG_DWORD": "A whole number, like 1 or 0x1F.", "REG_QWORD": "A whole number, like 1 or 0x1F.",
                               "REG_BINARY": "Pairs of hex digits, like: 0a ff 10", "REG_NONE": "Pairs of hex digits.",
                               "REG_MULTI_SZ": "One line per entry.", "REG_EXPAND_SZ": "Text that can use %variables%."}.get(t, ""))
        if not keep_text and not self.editing:
            self.data_text.delete("1.0", "end")

    def ok(self):
        try:
            name = self.name_var.get()
            re_.check_name(name)
            vtype = self.type_var.get()
            raw = self.data_text.get("1.0", "end-1c")
            data = re_.parse_value(vtype, raw)
        except re_.RegError as e:
            messagebox.showinfo("Registry Explorer", str(e), parent=self)
            return False
        self.result = (name, vtype, data)
        self.destroy()
        return True


class ResultsWindow(tk.Toplevel):
    """The hits of a search. Double-click one to go there."""

    def __init__(self, tool, hits, text, truncated):
        super().__init__(tool)
        self.title(f"Search: {text}")
        self.geometry(f"{dpi.px(720)}x{dpi.px(380)}")
        self.transient(tool.winfo_toplevel())
        self.tool = tool
        self.hits = hits
        note = f"{len(hits)} result(s)" + (" (stopped at the limit; narrow the search for more)" if truncated else "")
        tk.Label(self, text=note, anchor="w").pack(fill="x", padx=10, pady=(8, 0))
        self.tree = ttk.Treeview(self, columns=("where", "name", "data"), show="headings")
        for col, label, w in (("where", "Key", 330), ("name", "Name", 130), ("data", "Data", 220)):
            self.tree.heading(col, text=label)
            self.tree.column(col, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True, padx=10, pady=8)
        for i, (hive, path, name, vtype, data) in enumerate(hits):
            self.tree.insert("", "end", iid=str(i), values=(re_.format_address(hive, path),
                                                            "" if name is None else (name or "(Default)"),
                                                            "" if vtype is None else re_.format_value(vtype, data, 60)))
        self.tree.bind("<Double-1>", lambda e: self.go())
        self.tree.bind("<Return>", lambda e: self.go())

    def go(self):
        sel = self.tree.selection()
        if not sel:
            return False
        hive, path, _n, _t, _d = self.hits[int(sel[0])]
        self.tool.go(re_.format_address(hive, path))
        return True


class RegistryExplorerTool(BaseTool):
    TITLE = "Registry Explorer"
    TABS = [("browse", "Browse"), ("fixes", "Quick fixes"), ("startup", "Startup")]
    backend_factory = staticmethod(re_.default_backend)         # replaced in tests
    restarter = staticmethod(restart_explorer)
    elevator = None                                            # tests: a function (ops) -> exit code
    value_dialog = None            # tests: function(name, vtype, data, editing) -> (name, type, data) or None
    show_windows = True

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        cfg = cfg if isinstance(cfg, dict) else {}
        self.quick = re_.QuickAccess(cfg.get("quick"))
        journal = cfg.get("journal")
        self.journal = [g for g in journal if isinstance(g, dict) and isinstance(g.get("steps"), list)
                        and isinstance(g.get("label"), str)][-re_.JOURNAL_GROUPS:] if isinstance(journal, list) else []
        self.backend = None
        self.changer = None
        self.cur = None                       # (hive, path) shown on the right
        self.value_rows = {}
        self.quick_map = {}
        self.fix_rows = {}
        self.pending_restart = set()
        self.search_results = []
        self.startup_items = []
        self.startup_folders = None            # tests: [(source id, folder)]; None = the real Startup folders
        self.startup_lister = None             # tests: function(folder) -> [file names]
        self.results_win = None
        self._search_cancel = None
        self._visits_unsaved = 0
        self._navigating = False
        self._build_ui()
        self.start_polling()
        self.after(50, self.open_registry)

    # ---------------------------------------------------------------- layout
    def _build_ui(self):
        nb = ttk.Notebook(self.body)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        browse, fixes, startup = tk.Frame(nb), tk.Frame(nb), tk.Frame(nb)
        nb.add(fixes, text="  Quick fixes  ")                # the first thing people want: the common switches
        nb.add(browse, text="  Registry  ")
        nb.add(startup, text="  Startup  ")
        self.notebook = nb
        self.register_tabs(nb, [("fixes", fixes), ("browse", browse), ("startup", startup)])
        self._build_browse(browse)
        self._build_fixes(fixes)
        self._build_startup(startup)

    def _build_browse(self, tab):
        card = _card(tab)
        top = tk.Frame(card)
        top.pack(fill="x")
        self.address_var = tk.StringVar()
        self.address_entry = tk.Entry(top, textvariable=self.address_var, font=("Consolas", 10))
        self.address_entry.pack(side="left", fill="x", expand=True)
        self.address_entry.bind("<Return>", lambda e: self.go(self.address_var.get()))
        tk.Button(top, text="Go", width=5, command=lambda: self.go(self.address_var.get())).pack(side="left", padx=(6, 0))
        self.pin_btn = tk.Button(top, text="☆ Pin", width=7, command=self.toggle_pin)
        self.pin_btn.pack(side="left", padx=(6, 0))
        tk.Button(top, text="Copy path", command=self.copy_path).pack(side="left", padx=(6, 0))

        panes = tk.Frame(card)
        panes.pack(fill="both", expand=True, pady=(10, 0))
        left = tk.Frame(panes)
        left.pack(side="left", fill="y")
        tk.Label(left, text="Quick access", font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
        self.quick_tree = ttk.Treeview(left, show="tree", height=8, selectmode="browse")
        self.quick_tree.column("#0", width=300)
        self.quick_tree.pack(fill="x")
        self.quick_tree.bind("<<TreeviewSelect>>", self._quick_selected)
        tk.Label(left, text="Keys", font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", pady=(8, 0))
        kframe = tk.Frame(left)
        kframe.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(kframe, show="tree", height=12, selectmode="browse")
        self.tree.column("#0", width=282)
        ks = ttk.Scrollbar(kframe, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ks.set)
        self.tree.pack(side="left", fill="both", expand=True)
        ks.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewOpen>>", self._tree_open)
        self.tree.bind("<<TreeviewSelect>>", self._tree_selected)

        right = tk.Frame(panes)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        tk.Label(right, text="Values", font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
        vframe = tk.Frame(right)
        vframe.pack(fill="both", expand=True)
        self.values = ttk.Treeview(vframe, columns=("name", "type", "data"), show="headings", height=14,
                                   selectmode="browse")
        for col, label, w in (("name", "Name", 140), ("type", "Type", 100), ("data", "Data", 260)):
            self.values.heading(col, text=label)
            self.values.column(col, width=w, anchor="w")
        vs = ttk.Scrollbar(vframe, orient="vertical", command=self.values.yview)
        self.values.configure(yscrollcommand=vs.set)
        self.values.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        self.values.bind("<Double-1>", lambda e: self.edit_selected())
        self.values.bind("<Delete>", lambda e: self.delete_selected_value())
        for w in (self.values, self.tree):
            w.bind("<F5>", lambda e: self.refresh())

        row1 = tk.Frame(right)
        row1.pack(fill="x", pady=(8, 0))
        for text, cmd in (("New value", self.new_value), ("Edit", self.edit_selected), ("Delete value", self.delete_selected_value),
                          ("New key", self.new_key), ("Delete key", self.delete_current_key)):
            tk.Button(row1, text=text, command=cmd).pack(side="left", padx=(0, 6))
        row2 = tk.Frame(right)
        row2.pack(fill="x", pady=(6, 0))
        tk.Button(row2, text="Refresh", command=self.refresh).pack(side="left", padx=(0, 6))
        tk.Button(row2, text="Export key...", command=self.export_key).pack(side="left", padx=(0, 6))
        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(row2, textvariable=self.search_var, width=18)
        self.search_entry.pack(side="left", padx=(6, 4))
        self.search_entry.bind("<Return>", lambda e: self.search_here(self.search_var.get()))
        tk.Button(row2, text="Search in this key", command=lambda: self.search_here(self.search_var.get())).pack(side="left")
        self.undo_btn = tk.Button(row2, text="Undo", command=self.undo_last)
        self.undo_btn.pack(side="right")
        self.status = tk.Label(card, text="", anchor="w", justify="left", wraplength=640)
        self.status.pack(fill="x", pady=(8, 0))
        self.admin_note = tk.Label(card, text="", anchor="w", fg="#888888", wraplength=640, justify="left")
        self.admin_note.pack(fill="x")

    def _build_fixes(self, tab):
        head = _card(tab)
        tk.Label(head, text="Switch common Windows settings on or off. Each one can be changed back, and Undo takes "
                            "back your last change.", anchor="w", justify="left", wraplength=640).pack(fill="x")
        row = tk.Frame(head)
        row.pack(fill="x", pady=(8, 0))
        self.restart_btn = tk.Button(row, text="Restart File Explorer", command=self.restart_explorer_now)
        self.restart_btn.pack(side="left")
        self.fix_undo_btn = tk.Button(row, text="Undo", command=self.undo_last)
        self.fix_undo_btn.pack(side="left", padx=8)
        self.restart_note = tk.Label(row, text="", fg="#888888", anchor="w")
        self.restart_note.pack(side="left", padx=8)
        self.fix_status = tk.Label(head, text="", anchor="w", justify="left", wraplength=640)
        self.fix_status.pack(fill="x", pady=(6, 0))
        frow = tk.Frame(head)
        frow.pack(fill="x", pady=(6, 0))
        tk.Label(frow, text="Find a setting").pack(side="left")
        self.fix_filter = tk.StringVar()
        self.fix_filter.trace_add("write", lambda *a: self.filter_fixes())
        self.fix_filter_entry = tk.Entry(frow, textvariable=self.fix_filter, width=30)
        self.fix_filter_entry.pack(side="left", padx=8)
        self.fix_cards = {}
        self.fix_holder = tk.Frame(tab)
        self.fix_holder.pack(fill="x")
        for fix in re_.QUICK_FIXES:
            card = _card(self.fix_holder)
            self.fix_cards[fix["id"]] = card.master
            left = tk.Frame(card)
            left.pack(side="left", fill="x", expand=True)
            tk.Label(left, text=fix["title"], font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
            tk.Label(left, text=fix["desc"], fg="#888888", anchor="w", justify="left", wraplength=470).pack(fill="x")
            state = tk.Label(card, text="", width=9)
            state.pack(side="left", padx=8)
            btn = tk.Button(card, text="Turn on", width=10, command=lambda f=fix: self.toggle_fix(f["id"]))
            btn.pack(side="left")
            self.fix_rows[fix["id"]] = {"state": state, "btn": btn}

    # ---------------------------------------------------------------- startup
    def _build_startup(self, tab):
        head = _card(tab)
        tk.Label(head, text="See what starts when Windows starts, and turn off what you do not need. Nothing is deleted: "
                            "a program you turn off can be turned on again, and Undo takes back your last change.",
                 anchor="w", justify="left", wraplength=640).pack(fill="x")
        row = tk.Frame(head)
        row.pack(fill="x", pady=(8, 0))
        tk.Button(row, text="Refresh", command=self.fill_startup).pack(side="left")
        self.startup_undo_btn = tk.Button(row, text="Undo", command=self.undo_last)
        self.startup_undo_btn.pack(side="left", padx=8)
        tk.Label(row, text="Find").pack(side="left", padx=(12, 0))
        self.startup_filter = tk.StringVar()
        self.startup_filter.trace_add("write", lambda *a: self.show_startup())
        tk.Entry(row, textvariable=self.startup_filter, width=22).pack(side="left", padx=6)
        self.startup_summary = tk.Label(head, text="", anchor="w", justify="left", wraplength=640, font=("Segoe UI", 9, "bold"))
        self.startup_summary.pack(fill="x", pady=(6, 0))
        self.startup_summary_note = tk.Label(head, text="", anchor="w", justify="left", wraplength=640)
        self.startup_summary_note.pack(fill="x")
        card = _card(tab)
        frame = tk.Frame(card)
        frame.pack(fill="both", expand=True)
        cols = ("state", "name", "where", "program")
        self.startup_tree = ttk.Treeview(frame, columns=cols, show="headings", height=9, selectmode="browse")
        for cid, text, width, anchor in (("state", "Starts", 60, "center"), ("name", "Name", 170, "w"),
                                         ("where", "From", 210, "w"), ("program", "Program", 300, "w")):
            self.startup_tree.heading(cid, text=text)
            self.startup_tree.column(cid, width=width, anchor=anchor, stretch=cid == "program")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.startup_tree.yview)
        self.startup_tree.configure(yscrollcommand=sb.set)
        self.startup_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.startup_tree.tag_configure("off", foreground="#888888")
        self.startup_tree.bind("<<TreeviewSelect>>", lambda e: self.startup_selected())
        info = _card(tab)
        self.startup_title = tk.Label(info, text="What is this?", font=("Segoe UI", 10, "bold"), anchor="w")
        self.startup_title.pack(fill="x")
        self.startup_text = tk.Label(info, text="Pick something in the list to see what it is.", anchor="w", justify="left",
                                     wraplength=640)
        self.startup_text.pack(fill="x")
        self.startup_advice = tk.Label(info, text="", anchor="w", justify="left", wraplength=640, font=("Segoe UI", 9, "bold"))
        self.startup_advice.pack(fill="x", pady=(4, 0))
        self.startup_command = tk.Label(info, text="", anchor="w", justify="left", wraplength=640, fg="#888888",
                                        font=("Consolas", 9))
        self.startup_command.pack(fill="x", pady=(4, 0))
        brow = tk.Frame(info)
        brow.pack(fill="x", pady=(8, 0))
        self.startup_toggle_btn = tk.Button(brow, text="Turn off", width=14, state="disabled", command=self.toggle_startup)
        self.startup_toggle_btn.pack(side="left")
        self.startup_open_btn = tk.Button(brow, text="Open location", state="disabled", command=self.open_startup_location)
        self.startup_open_btn.pack(side="left", padx=8)

    def fill_startup(self):
        """Read what starts with Windows and show it."""
        if self.backend is None:
            self.startup_items = []
            self.startup_summary.config(text="The registry is not available, so the list of start-up programs can't be read.")
            self.show_startup()
            return
        keep = self.selected_startup_id()
        try:
            kwargs = {}
            if self.startup_folders is not None:
                kwargs["folders"] = self.startup_folders
            if self.startup_lister is not None:
                kwargs["lister"] = self.startup_lister
            self.startup_items = se.entries(self.backend, **kwargs)
        except re_.RegError as e:
            self.startup_items = []
            self.say(str(e), True)
        self.show_startup(keep)

    def visible_startup(self):
        words = self.startup_filter.get().lower().split()
        out = []
        for e in self.startup_items:
            text = " ".join((e["name"], e["command"], e["where"], e["title"])).lower()
            if all(w in text for w in words):
                out.append(e)
        return out

    def show_startup(self, keep=None):
        tree = self.startup_tree
        tree.delete(*tree.get_children())
        for e in self.visible_startup():
            tree.insert("", "end", iid=e["id"], tags=() if e["enabled"] else ("off",),
                        values=("On" if e["enabled"] else "Off", e["name"], e["where"], e["command"]))
        self.startup_summary.config(text=se.summary(self.startup_items) if self.backend is not None else
                                    "The registry is not available, so the list of start-up programs can't be read.")
        if keep and tree.exists(keep):
            tree.selection_set(keep)
        self.startup_selected()

    def selected_startup_id(self):
        sel = self.startup_tree.selection()
        return sel[0] if sel else None

    def selected_startup(self):
        return se.find(self.startup_items, self.selected_startup_id() or "")

    def startup_selected(self):
        e = self.selected_startup()
        if e is None:
            self.startup_title.config(text="What is this?")
            self.startup_text.config(text="Pick something in the list to see what it is.")
            self.startup_advice.config(text="")
            self.startup_command.config(text="")
            self.startup_toggle_btn.config(text="Turn off", state="disabled")
            self.startup_open_btn.config(state="disabled")
            return
        self.startup_title.config(text=e["title"] if e["title"] == e["name"] else "%s  (%s)" % (e["title"], e["name"]))
        self.startup_text.config(text=e["text"])
        colour = {"keep": "#3fb950", "off": "#d29922", "maybe": "#58a6ff", "unknown": "#f0883e"}.get(e["advice"], "#888888")
        self.startup_advice.config(text=se.ADVICE_TEXT.get(e["advice"], ""), fg=colour)
        self.startup_command.config(text=e["command"])
        self.startup_toggle_btn.config(text="Turn off" if e["enabled"] else "Turn on", state="normal")
        self.startup_open_btn.config(state="normal" if e["program"] else "disabled")

    def toggle_startup(self):
        e = self.selected_startup()
        if e is None or self.changer is None:
            return False
        turn_on = not e["enabled"]
        label = se.label_for(e, turn_on)
        if not self._change(label, lambda c: se.set_enabled(c, e, turn_on)):
            return False
        self.say(label + ". It takes effect the next time Windows starts.")
        self.fill_startup()
        return True

    def open_startup_location(self):
        e = self.selected_startup()
        args = se.explorer_args(e) if e else None
        if not args:
            self.say("Showing the file's folder only works on Windows.", True)
            return False
        try:
            subprocess.Popen(args)
        except OSError as ex:
            self.say(str(ex), True)
            return False
        return True

    def filter_fixes(self):
        """Show only the quick fixes that match what was typed (title or description)."""
        words = self.fix_filter.get().lower().split()
        for fix in re_.QUICK_FIXES:
            self.fix_cards[fix["id"]].pack_forget()
        shown = 0
        for fix in re_.QUICK_FIXES:
            text = (fix["title"] + " " + fix["desc"]).lower()
            if all(w in text for w in words):
                self.fix_cards[fix["id"]].pack(fill="x", padx=6, pady=(8, 0))
                shown += 1
        return shown

    # ---------------------------------------------------------------- messages
    def say(self, text, problem=False):
        color = "#d9534f" if problem else self.title_label.cget("fg")
        for lab in (self.status, self.fix_status, self.startup_summary_note):
            lab.config(text=text, fg=color)

    def open_registry(self):
        """Connect to the registry and fill the tree, the quick access and the quick fixes."""
        try:
            if self.backend is None:
                self.backend = type(self).backend_factory()
                self.changer = re_.Changer(self.backend, self.journal)
        except re_.RegError as e:
            self.say(str(e), True)
            self.refresh_undo()
            return False
        self.admin_note.config(text="" if re_.is_admin() else
                               "Some changes need administrator rights. When one does, Toolbox asks Windows for "
                               "permission and carries on, no restart needed.")
        self.fill_roots()
        self.fill_quick()
        self.refresh_fixes()
        self.fill_startup()
        self.refresh_undo()
        return True

    # ---------------------------------------------------------------- the key tree
    @staticmethod
    def _iid(hive, path):
        return f"K{SEP}{hive}{SEP}{path}"

    @staticmethod
    def _parse_iid(iid):
        kind, hive, path = iid.split(SEP, 2)
        return kind, hive, path

    def fill_roots(self):
        self.tree.delete(*self.tree.get_children())
        for hive in re_.HIVES:
            iid = self._iid(hive, "")
            self.tree.insert("", "end", iid=iid, text=hive, open=False)
            self.tree.insert(iid, "end", iid=f"D{SEP}{hive}{SEP}", text="")

    def populate(self, iid):
        """Fill a node with its subkeys (first time it is opened)."""
        kids = self.tree.get_children(iid)
        if not kids or not self._parse_iid(kids[0])[0] == "D":
            return True
        _k, hive, path = self._parse_iid(iid)
        self.tree.delete(kids[0])
        try:
            subs = self.backend.subkeys(hive, path)
        except re_.RegError as e:
            self.say(str(e), True)
            return False
        for name in subs:
            child = self._iid(hive, re_.join_path(path, name))
            if self.tree.exists(child):
                continue
            self.tree.insert(iid, "end", iid=child, text=name)
            self.tree.insert(child, "end", iid=f"D{SEP}{hive}{SEP}{re_.join_path(path, name)}", text="")
        return True

    def _tree_open(self, event=None):
        sel = self.tree.focus()
        if sel:
            self.populate(sel)

    def _tree_selected(self, event=None):
        if self._navigating:
            return
        sel = self.tree.selection()
        if not sel:
            return
        kind, hive, path = self._parse_iid(sel[0])
        if kind == "K" and (hive, path) != self.cur:          # a programmatic selection of what is already shown
            self.show_key(hive, path)

    def reveal(self, hive, path):
        """Open the tree down to a key and select it. False if some level does not exist."""
        iid = self._iid(hive, "")
        parts = re_.split_path(path)
        self._navigating = True
        try:
            for part in parts:
                self.populate(iid)
                self.tree.item(iid, open=True)
                nxt = next((c for c in self.tree.get_children(iid)
                            if self._parse_iid(c)[0] == "K" and self._parse_iid(c)[2].split("\\")[-1].lower() == part.lower()), None)
                if nxt is None:
                    return False
                iid = nxt
            self.populate(iid)
            self.tree.item(iid, open=True)
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.tree.see(iid)
            return True
        finally:
            self._navigating = False

    # ---------------------------------------------------------------- showing a key
    def go(self, address):
        if self.backend is None:
            return False
        try:
            hive, path = re_.parse_address(address)
        except re_.RegError as e:
            self.say(str(e), True)
            return False
        if path and not self.backend.key_exists(hive, path):
            self.say("That key does not exist.", True)
            return False
        self.reveal(hive, path)
        return self.show_key(hive, path)

    def show_key(self, hive, path, visit=True):
        try:
            vals = self.backend.values(hive, path)
        except re_.RegError as e:
            self.say(str(e), True)
            return False
        self.cur = (hive, path)
        self.address_var.set(re_.format_address(hive, path))
        self.values.delete(*self.values.get_children())
        self.value_rows = {}
        names = {v[0] for v in vals}
        rows = list(vals)
        if "" not in names:
            rows.insert(0, ("", None, None))
        for i, (name, t, d) in enumerate(rows):
            iid = f"v{i}"
            self.value_rows[iid] = (name, t, d)
            self.values.insert("", "end", iid=iid, values=(name or "(Default)", t or "", re_.format_value(t, d) if t else "(value not set)"))
        if visit:
            self.quick.visit(hive, path)
            self._visits_unsaved += 1
            if self._visits_unsaved >= 8:
                self.save()
            self.fill_quick()
        self.pin_btn.config(text="★ Pinned" if re_.format_address(hive, path) in self.quick.favorites else "☆ Pin")
        self.say("")
        return True

    def refresh(self):
        if self.cur:
            self.show_key(*self.cur, visit=False)

    def selected_value(self):
        sel = self.values.selection()
        return self.value_rows.get(sel[0]) if sel else None

    # ---------------------------------------------------------------- quick access
    def fill_quick(self):
        self.quick_tree.delete(*self.quick_tree.get_children())
        self.quick_map = {}

        def group(gid, label, items):
            if not items:
                return
            self.quick_tree.insert("", "end", iid=gid, text=label, open=True)
            for i, (text, address) in enumerate(items):
                iid = f"{gid}{SEP}{i}"
                self.quick_map[iid] = address
                self.quick_tree.insert(gid, "end", iid=iid, text=text)

        def short(address):
            parts = address.split("\\")
            tail = "\\".join(parts[-2:]) if len(parts) > 2 else address
            return tail

        group("fav", "★ Pinned", [(short(a), a) for a in self.quick.favorites])
        group("freq", "Places you open often", [(short(a), a) for a in self.quick.frequent()])
        group("recent", "Recent", [(short(a), a) for a in self.quick.recent()])
        group("handy", "Handy places", list(re_.HANDY_PLACES))

    def _quick_selected(self, event=None):
        sel = self.quick_tree.selection()
        if sel and sel[0] in self.quick_map:
            self.go(self.quick_map[sel[0]])
            self.quick_tree.selection_remove(sel[0])

    def toggle_pin(self):
        if not self.cur:
            return False
        address = re_.format_address(*self.cur)
        pinned = self.quick.toggle_favorite(address)
        self.pin_btn.config(text="★ Pinned" if pinned else "☆ Pin")
        self.fill_quick()
        self.save()
        self.say("Pinned to quick access." if pinned else "Removed from quick access.")
        return pinned

    def copy_path(self):
        if not self.cur:
            return False
        self.clipboard_clear()
        self.clipboard_append(re_.format_address(*self.cur))
        self.say("Path copied.")
        return True

    # ---------------------------------------------------------------- making changes
    def _change(self, label, fn):
        """Run one undoable change. If Windows says no, offers to ask for administrator permission and makes the
        change that way. Shows a plain message if it still can't be done. True when it worked."""
        if self.changer is None:
            self.say("The registry is not available.", True)
            return False
        try:
            self.changer.run(label, fn)
        except re_.RegDenied:
            if not self._as_admin(label, lambda ch: ch.run(label, fn), adopt=True):
                return False
        except re_.RegError as e:
            self.say(str(e), True)
            return False
        self.save()
        self.refresh_undo()
        return True

    def _ask_value(self, name, vtype, data, editing):
        hook = type(self).value_dialog
        if hook is not None:
            return hook(name, vtype, data, editing)
        dlg = ValueDialog(self, name, vtype, data, editing)
        self.wait_window(dlg)
        return dlg.result

    def new_value(self):
        if not self.cur:
            return False
        res = self._ask_value("", "REG_SZ", None, False)
        if res is None:
            return False
        return self.set_value(*res)

    def edit_selected(self):
        row = self.selected_value()
        if not row or not self.cur:
            return False
        name, t, d = row
        res = self._ask_value(name, t or "REG_SZ", d if t else re_.default_data("REG_SZ"), t is not None)
        if res is None:
            return False
        return self.set_value(*res)

    def set_value(self, name, vtype, data):
        hive, path = self.cur
        if not path:
            self.say("Values can't be added to a root. Open one of the keys inside it first.", True)
            return False
        shown = name or "(Default)"
        ok = self._change(f"Changed {shown} in {path.split(chr(92))[-1]}",
                          lambda c: c.set_value(hive, path, name, vtype, data))
        if ok:
            self.refresh()
            self.say(f"Saved {shown}.")
        return ok

    def delete_selected_value(self):
        row = self.selected_value()
        if not row or row[1] is None or not self.cur:
            return False
        name = row[0]
        hive, path = self.cur
        if not messagebox.askyesno("Delete value", f"Delete the value \"{name or '(Default)'}\"?\n\nYou can undo this "
                                   "afterwards.", parent=self):
            return False
        ok = self._change(f"Deleted {name or '(Default)'} from {path.split(chr(92))[-1]}",
                          lambda c: c.delete_value(hive, path, name))
        if ok:
            self.refresh()
            self.say("Deleted. Press Undo to bring it back.")
        return ok

    def new_key(self, name=None):
        if not self.cur:
            return False
        hive, path = self.cur
        if name is None:
            from tkinter import simpledialog
            name = simpledialog.askstring("New key", "Name of the new key:", parent=self)
            if name is None:
                return False
        try:
            re_.check_key_name(name)
        except re_.RegError as e:
            self.say(str(e), True)
            return False
        new_path = re_.join_path(path, name.strip())
        if self.backend.key_exists(hive, new_path):
            self.say("A key with that name already exists.", True)
            return False
        ok = self._change(f"Created key {name.strip()}", lambda c: c.create_key(hive, new_path))
        if ok:
            iid = self._iid(hive, path)
            if self.tree.exists(iid):
                for kid in list(self.tree.get_children(iid)):
                    self.tree.delete(kid)
                self.tree.insert(iid, "end", iid=f"D{SEP}{hive}{SEP}{path}", text="")
                self.populate(iid)
            self.go(re_.format_address(hive, new_path))
            self.say("Key created.")
        return ok

    def delete_current_key(self):
        if not self.cur:
            return False
        hive, path = self.cur
        if re_.protected_key(hive, path):
            self.say("That key is too important to delete.", True)
            return False
        extra = "\n\nThis key is part of Windows or its programs: only delete it if you are sure." \
            if hive in ("HKEY_LOCAL_MACHINE", "HKEY_USERS") else ""
        if not messagebox.askyesno("Delete key", f"Delete the key and everything inside it?\n\n"
                                   f"{re_.format_address(hive, path)}{extra}\n\nYou can undo this afterwards.", parent=self):
            return False
        parent = re_.parent_of(hive, path)
        ok = self._change(f"Deleted key {path.split(chr(92))[-1]}", lambda c: c.delete_key(hive, path))
        if ok:
            self._forget_node(hive, path)
            self.go(re_.format_address(*parent))
            self.say("Deleted. Press Undo to bring it back.")
        return ok

    def _forget_node(self, hive, path):
        iid = self._iid(hive, path)
        if self.tree.exists(iid):
            self.tree.delete(iid)

    def export_key(self, target=None):
        if not self.cur:
            return False
        hive, path = self.cur
        if target is None:
            leaf = (path.split("\\")[-1] if path else hive) or "registry"
            target = filedialog.asksaveasfilename(parent=self, title="Export this key", defaultextension=".reg",
                                                  initialfile=f"{leaf}.reg", filetypes=[("Registry file", "*.reg")])
            if not target:
                return False
        try:
            text = re_.to_reg(self.backend, hive, path)
            re_.write_reg_file(text, target)
        except re_.RegError as e:
            self.say(str(e), True)
            return False
        except OSError:
            self.say("The file could not be saved there.", True)
            return False
        self.say(f"Saved {target}")
        return True

    # ---------------------------------------------------------------- searching
    def search_here(self, text, keys=True, names=True, data=True):
        text = (text or "").strip()
        if not text:
            self.say("Type what to look for.", True)
            return False
        if not self.cur:
            return False
        if self._search_cancel is not None:
            self._search_cancel.set()
        cancel = threading.Event()
        self._search_cancel = cancel
        hive, path = self.cur
        self.say("Searching...")

        def work():
            hits = list(re_.search(self.backend, hive, path, text, keys=keys, names=names, data=data, cancel=cancel))
            return hits

        def done(hits, error):
            if cancel.is_set() and error is None and self._search_cancel is not cancel:
                return
            if error is not None:
                self.say("The search could not be finished.", True)
                return
            self.search_results = hits
            truncated = len(hits) >= re_.SEARCH_LIMIT
            self.say(f"Found {len(hits)} result(s)." if hits else "Nothing found.")
            if hits and self.show_windows:
                if self.results_win is not None and self.results_win.winfo_exists():
                    self.results_win.destroy()
                self.results_win = ResultsWindow(self, hits, text, truncated)

        self.background(work, done)
        return True

    # ---------------------------------------------------------------- administrator permission
    def _as_admin(self, label, plan, adopt=False, journal=None):
        """Make a change that Windows refused by asking for administrator permission, without leaving Toolbox.
        `plan(changer)` works the change out on a changer that writes nothing; the writes it noted are then made
        by the helper. True when they were made."""
        if re_.is_admin() or not self.can_elevate():
            self.say(DENIED_TEXT, True)
            messagebox.showinfo("Registry Explorer", DENIED_TEXT, parent=self)
            return False
        rec = re_.RecordingBackend(self.backend)
        planned = list(journal or [])
        try:
            ch = re_.Changer(rec, planned)
            plan(ch)
        except re_.RegError as e:
            self.say(str(e), True)
            return False
        if not rec.ops:
            return True
        try:
            re_.encode_job(rec.ops)
        except re_.RegError:
            self.say("This change is too big to do with a quick permission prompt. " + DENIED_TEXT, True)
            return False
        if not messagebox.askyesno("Administrator permission", ASK_ADMIN_TEXT, parent=self):
            self.say(DECLINED_TEXT)
            return False
        try:
            code = self._run_helper(rec.ops)
        except re_.ElevationDeclined:
            self.say(DECLINED_TEXT)
            return False
        except re_.RegError as e:
            self.say(str(e), True)
            return False
        if code != re_.EXIT_OK:
            self.say(re_.elevated_error(code), True)
            return False
        if adopt and planned:
            self.changer.adopt(planned[-1])
        return True

    def can_elevate(self):
        return sys.platform == "win32" or type(self).elevator is not None

    def _run_helper(self, ops):
        """Run the helper while a small window says what is going on. Returns its exit code."""
        box = {}
        runner = type(self).elevator or re_.run_elevated

        def work():
            try:
                box["code"] = runner(ops)
            except Exception as e:                              # noqa: BLE001
                box["error"] = e
            box["done"] = True

        win = tk.Toplevel(self)
        win.title("Waiting for Windows")
        win.transient(self.winfo_toplevel())
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", lambda: None)
        tk.Label(win, padx=24, pady=18, justify="center",
                 text="Waiting for you to approve the change in the Windows permission window...").pack()
        try:
            win.grab_set()
        except tk.TclError:
            pass
        var = tk.BooleanVar(self, False)
        threading.Thread(target=work, daemon=True).start()

        def poll():
            if box.get("done"):
                var.set(True)
            else:
                self.after(60, poll)
        poll()
        try:
            self.wait_variable(var)
        except tk.TclError:
            pass
        try:
            win.grab_release()
            win.destroy()
        except tk.TclError:
            pass
        if "error" in box:
            raise box["error"]
        return box["code"]

    # ---------------------------------------------------------------- undo
    def refresh_undo(self):
        can = bool(self.changer and self.changer.can_undo())
        label = self.changer.last_label() if can else ""
        text = "Undo" if not can else "Undo: " + (label if len(label) <= 34 else label[:33] + "…")
        for btn in (self.undo_btn, self.fix_undo_btn, self.startup_undo_btn):
            btn.config(text=text, state="normal" if can else "disabled")

    def undo_last(self):
        if not (self.changer and self.changer.can_undo()):
            return False
        try:
            label = self.changer.undo()
        except re_.RegDenied:
            group = self.changer.journal[-1]
            label = group["label"]
            if not self._as_admin("Undo: " + label, lambda ch: ch.undo(), adopt=False, journal=[group]):
                return False
            self.changer.journal.pop()
        except re_.RegError as e:
            self.say(str(e), True)
            return False
        self.save()
        self.refresh_undo()
        self.refresh_fixes()
        self.fill_startup()
        self.fill_roots()                       # keys may have come back or gone: rebuild down to where we were
        target = self.cur
        while target and target[1] and not self.backend.key_exists(*target):
            target = re_.parent_of(*target)
        if target:
            self.go(re_.format_address(*target))
        self.say(f"Undone: {label}")
        return True

    # ---------------------------------------------------------------- quick fixes
    def refresh_fixes(self):
        if self.backend is None:
            return
        for fix in re_.QUICK_FIXES:
            row = self.fix_rows[fix["id"]]
            state = re_.fix_state(self.backend, fix)
            row["state"].config(text={"on": "On", "off": "Off", "partly": "Partly on"}[state])
            row["btn"].config(text="Turn off" if state == "on" else "Turn on")
        self.update_restart_note()

    def update_restart_note(self):
        order = [k for k in ("explorer", "signout") if k in self.pending_restart]
        self.restart_note.config(text=RESTART_TEXT[order[0]] if order else "")

    def toggle_fix(self, fix_id):
        fix = re_.FIX_BY_ID.get(fix_id)
        if fix is None or self.backend is None:
            return False
        turn_on = re_.fix_state(self.backend, fix) != "on"
        ok = self._change(re_.fix_label(fix, turn_on), lambda c: re_.apply_fix_ops(c, fix, turn_on))
        self.refresh_fixes()
        if ok:
            if fix.get("restart"):
                self.pending_restart.add(fix["restart"])
            self.update_restart_note()
            self.say(re_.fix_label(fix, turn_on))
        return ok

    def restart_explorer_now(self, ask=True):
        if ask and not messagebox.askyesno("Restart File Explorer", "This closes all File Explorer windows and the "
                                           "taskbar for a moment, then brings them back.\n\nContinue?", parent=self):
            return False
        try:
            type(self).restarter()
        except re_.RegError as e:
            self.say(str(e), True)
            return False
        except Exception:                                   # noqa: BLE001
            self.say("File Explorer could not be restarted.", True)
            return False
        self.pending_restart.discard("explorer")
        self.update_restart_note()
        self.say("File Explorer restarted.")
        return True

    # ---------------------------------------------------------------- saving
    def save(self):
        self._visits_unsaved = 0
        try:
            save_config({SETTINGS_KEY: {"quick": self.quick.to_dict(), "journal": self.journal[-re_.JOURNAL_GROUPS:]}})
        except Exception:                                   # noqa: BLE001
            pass

    def go_back(self):
        if self._search_cancel is not None:
            self._search_cancel.set()
        self.save()
        super().go_back()

    def destroy(self):
        if self._search_cancel is not None:
            self._search_cancel.set()
        self.save()
        super().destroy()
