"""Explorer Tools: File Unlocker (who is using this file?), Advanced Search (name, type, size, date and what is
written inside), File Encryptor (password-lock a file or folder) and Duplicate Finder (files that are exactly the
same) and Downloads Sorter (scans new downloads and files them into Images, Videos, Documents and Archives)."""
import os
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from toolbox_app import resizer
from toolbox_app import dlsort, dlwatch
from toolbox_app import dupe_engine as de
from toolbox_app import filesearch_engine as fs
from toolbox_app import lock_engine as le
from toolbox_app import malware_engine as me
from toolbox_app import quarantine_engine as qe
from toolbox_app import system
from toolbox_app import unlock_engine as ue
from toolbox_app.core import BaseTool, load_config, open_folder, save_config
from toolbox_app.tools.cleanuptab import CleanupTab
from toolbox_app.tools.diskanalyzer import DiskAnalyzerTab

SETTINGS_KEY = "explorertools"
SHOW_LIMIT = 5000
STRENGTH = ("", "Weak", "Okay", "Good", "Strong")
HOWTO_OPEN = ("1.  Choose \"Open a locked file (.tbxlock)\" above and press \"Find .tbxlock file...\" (or drag the "
              "path in). Or press the button below once, and from then on a double-click on a .tbxlock file opens a small "
              "window that only asks for the password.\n"
              "2.  Type the password it was locked with.\n"
              "3.  Press Unlock. Your file or folder appears next to the locked file.\n"
              "Sending one to a friend? They need Toolbox too (Explorer Tools, File Encryptor) and the password.")


def _card(parent, expand=False):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="both" if expand else "x", expand=expand, padx=6, pady=(8, 0))
    inner = tk.Frame(card)
    inner.pack(fill="both" if expand else "x", expand=expand, padx=12, pady=10)
    return inner


def _when(t):
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(t))
    except (OverflowError, OSError, ValueError):
        return ""


class ExplorerTools(BaseTool):
    TITLE = "Explorer Tools"
    TABS = [("unlocker", "File Unlocker"), ("search", "Advanced Search"), ("encryptor", "File Encryptor"),
            ("duplicates", "Duplicate Finder"), ("sorter", "Downloads Sorter"), ("diskanalyzer", "Disk analyzer"),
            ("cleanup", "Cleanup")]
    # the parts that touch Windows or the disk: tests replace these
    finder = staticmethod(ue.find_lockers)
    closer = staticmethod(ue.close_program)
    searcher = staticmethod(fs.search)
    duplicate_scan = staticmethod(de.scan)
    copies_scan = staticmethod(de.find_copies)
    sort_scan_func = staticmethod(me.scan_file)               # the scan the sorter's "sort what is already there" uses
    locker = staticmethod(le.lock)
    unlocker = staticmethod(le.unlock)
    remover = staticmethod(le.recycle_only)
    confirm = staticmethod(lambda title, text, parent: messagebox.askyesno(title, text, parent=parent))
    opener = staticmethod(open_folder)
    assoc_state = staticmethod(system.lock_assoc_state)
    assoc_set = staticmethod(system.set_lock_assoc)

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.holders = {}
        self.scanning = False
        self.searching = False
        self.search_cancel = None
        self.results = {}
        self.working = False
        self.work_cancel = None
        self.dup_cancel = None
        self.dup_scanning = False
        self.dup_groups = []
        self.dup_rows = {}
        self.dup_folders = []
        self.dup_reference = None                          # the file "look for copies of" started from (it stays)
        self._sort_key = None
        self._build_ui()
        self.start_polling()

    # ---------------------------------------------------------------- layout
    def _build_ui(self):
        nb = ttk.Notebook(self.body)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        self.disk_tab = DiskAnalyzerTab(nb)
        self.cleanup_tab = CleanupTab(nb)
        panels = {"diskanalyzer": self.disk_tab, "cleanup": self.cleanup_tab}
        tabs = [panels.get(tid) or tk.Frame(nb) for tid, _t in self.TABS]
        for (tid, text), frame in zip(self.TABS, tabs):
            nb.add(frame, text=f"  {text}  ")
        self.notebook = nb
        self.register_tabs(nb, [(tid, f) for (tid, _t), f in zip(self.TABS, tabs)])
        self._build_unlocker(tabs[0])
        self._build_search(tabs[1])
        self._build_encryptor(tabs[2])
        self._build_duplicates(tabs[3])
        self._build_sorter(tabs[4])

    def _pick_row(self, parent, var, on_file, on_folder):
        row = tk.Frame(parent)
        row.pack(fill="x", pady=(4, 0))
        e = tk.Entry(row, textvariable=var)
        e.pack(side="left", fill="x", expand=True)
        if on_file:
            tk.Button(row, text="File...", command=on_file).pack(side="left", padx=(6, 0))
        tk.Button(row, text="Folder...", command=on_folder).pack(side="left", padx=(6, 0))
        return e

    def _pick_file(self, var, after=None):
        p = filedialog.askopenfilename(parent=self, title="Choose a file")
        if p:
            var.set(os.path.normpath(p))
            if after:
                after()

    def _pick_folder(self, var, after=None):
        p = filedialog.askdirectory(parent=self, title="Choose a folder")
        if p:
            var.set(os.path.normpath(p))
            if after:
                after()

    # ---------------------------------------------------------------- unlocker
    def _build_unlocker(self, tab):
        card = _card(tab, expand=True)
        tk.Label(card, text="Can't delete, move or change a file because \"it is open in another program\"? Pick it "
                            "here to see which program is holding on to it.", anchor="w", justify="left",
                 wraplength=640).pack(fill="x")
        self.u_path = tk.StringVar()
        self.u_entry = self._pick_row(card, self.u_path, lambda: self._pick_file(self.u_path, self.scan),
                                      lambda: self._pick_folder(self.u_path, self.scan))
        self.u_entry.bind("<Return>", lambda e: self.scan())
        row = tk.Frame(card)
        row.pack(fill="x", pady=(8, 0))
        self.scan_btn = tk.Button(row, text="Find the program", width=16, command=self.scan)
        self.scan_btn.pack(side="left")
        self.force_btn = tk.Button(row, text="Force close", command=lambda: self.close_selected(True))
        self.force_btn.pack(side="right")
        self.close_btn = tk.Button(row, text="Close", command=lambda: self.close_selected(False))
        self.close_btn.pack(side="right", padx=6)
        frame = tk.Frame(card)
        frame.pack(fill="both", expand=True, pady=(8, 0))
        self.u_tree = ttk.Treeview(frame, columns=("name", "pid", "kind", "note"), show="headings", height=10,
                                   selectmode="browse")
        for col, text, w in (("name", "Program", 190), ("pid", "PID", 70), ("kind", "Kind", 80), ("note", "", 300)):
            self.u_tree.heading(col, text=text)
            self.u_tree.column(col, width=w, anchor="e" if col == "pid" else "w")
        self.u_tree.pack(side="left", fill="both", expand=True)
        self.u_tree.bind("<<TreeviewSelect>>", lambda e: self._u_buttons())
        self.u_status = tk.Label(card, text="", anchor="w", justify="left", wraplength=640)
        self.u_status.pack(fill="x", pady=(6, 0))
        tk.Label(card, text="\"Close\" asks the program to close and lets it ask you to save. \"Force close\" ends it "
                            "straight away: anything unsaved in it is lost. Parts of Windows are never offered.",
                 fg="#888888", anchor="w", justify="left", wraplength=640).pack(fill="x", pady=(6, 0))
        self._u_buttons()

    def u_say(self, text, problem=False):
        self.u_status.config(text=text, fg="#d9534f" if problem else self.title_label.cget("fg"))

    def selected_holder(self):
        sel = self.u_tree.selection()
        return self.holders.get(sel[0]) if sel else None

    def _u_buttons(self):
        h = self.selected_holder()
        ok = bool(h and h["can_close"]) and not self.scanning
        for b in (self.close_btn, self.force_btn):
            b.config(state="normal" if ok else "disabled")
        if h and not h["can_close"]:
            self.u_say(h["why_not"] or "That program can't be closed from here.")

    def scan(self):
        if self.scanning or not self.alive:
            return False
        path = self.u_path.get().strip().strip('"')
        if not path:
            self.u_say("Pick a file or folder first.", True)
            return False
        self.scanning = True
        self.scan_btn.config(state="disabled")
        self.u_say("Looking...")
        self.u_tree.delete(*self.u_tree.get_children())
        self.holders = {}
        self._u_buttons()

        def done(result, error):
            self.scanning = False
            self.scan_btn.config(state="normal")
            if error is not None:
                self.u_say(str(error) if isinstance(error, ue.UnlockError) else "Toolbox could not check that.", True)
                return
            for i, h in enumerate(result["holders"]):
                iid = str(i)
                self.holders[iid] = h
                kind = {"app": "Program", "explorer": "Explorer", "console": "Console", "service": "Service",
                        "critical": "Windows"}.get(h["kind"], h["kind"])
                self.u_tree.insert("", "end", iid=iid, values=(h["name"], h["pid"], kind, h["note"]))
            n = len(result["holders"])
            extra = " Only the first part of the folder was checked." if result.get("truncated") else ""
            self.u_say((f"{n} program{'s' if n != 1 else ''} using it. Pick one to close it." if n else
                        "Nothing is using it right now. (Antivirus scans or Windows can hold a file for a second or two: "
                        "try again.)") + extra)
            self._u_buttons()

        self.background(lambda: type(self).finder(path), done)
        return True

    def close_selected(self, force):
        h = self.selected_holder()
        if not h:
            self.u_say("Pick a program in the list first.", True)
            return False
        if not h["can_close"]:
            self.u_say(h["why_not"] or "That program can't be closed from here.", True)
            return False
        text = (f"End {h['name']} straight away?\n\nAnything you have not saved in it will be lost." if force else
                f"Ask {h['name']} to close?\n\nIt may ask you to save your work first.")
        if not type(self).confirm("Force close" if force else "Close", text, self):
            return False
        try:
            result = type(self).closer(h, force=force)
        except ue.UnlockError as e:
            self.u_say(str(e), True)
            return False
        except Exception:                                    # noqa: BLE001
            self.u_say("That program could not be closed.", True)
            return False
        self.u_say(f"{h['name']} {'was already closed' if result == 'gone' else 'closed'}. Checking again...")
        self.after(600, self.scan)
        return True

    # ---------------------------------------------------------------- search
    def _build_search(self, tab):
        card = _card(tab, expand=True)
        self.s_vars = {k: tk.StringVar() for k in ("root", "name", "exts", "min", "max", "after", "before", "text")}
        self.s_flags = {k: tk.BooleanVar(value=bool(self.cfg.get(k, d))) for k, d in
                        (("subfolders", True), ("hidden", False), ("case", False), ("regex", False),
                         ("documents", False), ("folders", False))}
        top = tk.Frame(card)
        top.pack(fill="x")
        tk.Label(top, text="Look in", width=8, anchor="w").pack(side="left")
        tk.Entry(top, textvariable=self.s_vars["root"]).pack(side="left", fill="x", expand=True)
        tk.Button(top, text="Folder...", command=lambda: self._pick_folder(self.s_vars["root"])).pack(side="left", padx=(6, 0))
        grid = tk.Frame(card)
        grid.pack(fill="x", pady=(6, 0))
        fields = (("Name", "name", 0, 0, 22), ("Types", "exts", 0, 2, 16), ("Smallest", "min", 1, 0, 22),
                  ("Biggest", "max", 1, 2, 16), ("Changed after", "after", 2, 0, 22), ("Changed before", "before", 2, 2, 16))
        for label, key, r, c, w in fields:
            tk.Label(grid, text=label, anchor="w").grid(row=r, column=c, sticky="w", padx=(0, 6), pady=2)
            tk.Entry(grid, textvariable=self.s_vars[key], width=w).grid(row=r, column=c + 1, sticky="w", padx=(0, 14), pady=2)
        hint = tk.Label(grid, text="e.g. report*  ·  pdf, docx  ·  10 MB  ·  2024-05-17", fg="#888888", anchor="w")
        hint.grid(row=3, column=0, columnspan=4, sticky="w")
        tk.Label(grid, text="Contains", anchor="w").grid(row=4, column=0, sticky="w", pady=(4, 0))
        e = tk.Entry(grid, textvariable=self.s_vars["text"])
        e.grid(row=4, column=1, columnspan=3, sticky="we", pady=(4, 0))
        e.bind("<Return>", lambda ev: self.toggle_search())
        grid.columnconfigure(3, weight=1)
        opts = tk.Frame(card)
        opts.pack(fill="x", pady=(4, 0))
        for text, key in (("Subfolders", "subfolders"), ("Hidden", "hidden"), ("Match case", "case"),
                          ("Pattern (regex)", "regex"), ("Inside Word/Excel/PDF", "documents"), ("Folders only", "folders")):
            tk.Checkbutton(opts, text=text, variable=self.s_flags[key], command=self.save).pack(side="left", padx=(0, 8))
        row = tk.Frame(card)
        row.pack(fill="x", pady=(6, 0))
        self.search_btn = tk.Button(row, text="Search", width=10, command=self.toggle_search)
        self.search_btn.pack(side="left")
        self.s_label = tk.Label(row, text="", anchor="w", fg="#888888")
        self.s_label.pack(side="left", padx=10)
        tk.Button(row, text="Copy path", command=self.copy_path).pack(side="right")
        tk.Button(row, text="Show in folder", command=self.show_selected).pack(side="right", padx=6)
        frame = tk.Frame(card)
        frame.pack(fill="both", expand=True, pady=(6, 0))
        self.s_tree = ttk.Treeview(frame, columns=("name", "folder", "size", "when", "found"), show="headings", height=9,
                                   selectmode="browse")
        for col, text, w, a in (("name", "Name", 170, "w"), ("folder", "Folder", 230, "w"), ("size", "Size", 80, "e"),
                                ("when", "Changed", 120, "w"), ("found", "Found", 220, "w")):
            self.s_tree.heading(col, text=text)
            self.s_tree.column(col, width=w, anchor=a)
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.s_tree.yview)
        self.s_tree.configure(yscrollcommand=sy.set)
        self.s_tree.pack(side="left", fill="both", expand=True)
        sy.pack(side="right", fill="y")
        self.s_tree.bind("<Double-1>", lambda e: self.show_selected())

    def build_query(self):
        v, f = self.s_vars, self.s_flags
        return fs.Query(v["root"].get(), name=v["name"].get(), exts=v["exts"].get(), min_size=v["min"].get(),
                        max_size=v["max"].get(), after=v["after"].get(), before=v["before"].get(),
                        contains=v["text"].get(), regex=f["regex"].get(), case=f["case"].get(), hidden=f["hidden"].get(),
                        subfolders=f["subfolders"].get(), in_documents=f["documents"].get(), folders=f["folders"].get())

    def toggle_search(self):
        if self.searching:
            if self.search_cancel is not None:
                self.search_cancel.set()
            self.s_label.config(text="Stopping...")
            return False
        return self.start_search()

    def start_search(self):
        if self.searching or not self.alive:
            return False
        try:
            q = self.build_query()
        except fs.SearchError as e:
            self.s_label.config(text=str(e), fg="#d9534f")
            return False
        self.save()
        self.searching = True
        cancel = self.search_cancel = threading.Event()
        self.results = {}
        self._result_n = 0
        self.s_tree.delete(*self.s_tree.get_children())
        self.search_btn.config(text="Stop")
        self.s_label.config(text="Searching...", fg=self.title_label.cget("fg"))
        stats = {"scanned": 0}

        def work():
            batch = []
            for r in type(self).searcher(q, cancel=cancel, progress=lambda s, f, d: stats.update(scanned=s),
                                         limit=SHOW_LIMIT):
                batch.append(r)
                if len(batch) >= 25:
                    self.post("found", list(batch), stats["scanned"])
                    batch.clear()
            if batch:
                self.post("found", list(batch), stats["scanned"])
            return stats["scanned"]

        def done(scanned, error):
            self._drain()                                   # results still waiting in the queue
            self.searching = False
            self.search_btn.config(text="Search")
            n = len(self.results)
            if error is not None:
                self.s_label.config(text="The search stopped because of a problem.", fg="#d9534f")
                return
            if cancel.is_set():
                self.s_label.config(text=f"Stopped. {n} found so far.")
            elif n >= SHOW_LIMIT:
                self.s_label.config(text=f"Showing the first {SHOW_LIMIT}. Make the search more specific to narrow it down.")
            else:
                self.s_label.config(text=f"{n} found ({scanned} files looked at)." if n else
                                    f"Nothing found ({scanned} files looked at).")

        self.background(work, done)
        return True

    def _drain(self):
        while True:
            try:
                msg = self.q.get_nowait()
            except Exception:                               # noqa: BLE001 - queue.Empty
                return
            self.handle_message(msg)

    def handle_message(self, msg):
        if msg[0] == "found" and self.searching:
            _k, batch, scanned = msg
            for r in batch:
                iid = str(self._result_n)
                self._result_n += 1
                self.results[iid] = r
                found = (f"line {r['line']}: {r['snippet']}" if r["line"] else ("folder" if r["is_dir"] else ""))
                self.s_tree.insert("", "end", iid=iid, values=(r["name"], os.path.dirname(r["path"]),
                                                               "" if r["is_dir"] else fs.format_size(r["size"]),
                                                               _when(r["mtime"]), found))
            self.s_label.config(text=f"{len(self.results)} found so far ({scanned} files looked at)...")
        elif msg[0] == "dupprogress" and self.dup_scanning:
            _k, stage, done, total = msg
            text = {"listing": f"Looking through folders... {done} files so far",
                    "checking": f"Checking files of the same size... {done} of {total}",
                    "comparing": f"Comparing contents... {done} of {total}"}.get(stage, "Working...")
            self.d_label.config(text=text, fg="#888888")
        elif msg[0] == "progress" and self.working:
            _k, done, total = msg
            self.e_progress.config(value=100.0 * done / max(1, total))

    def selected_result(self):
        sel = self.s_tree.selection()
        return self.results.get(sel[0]) if sel else None

    def show_selected(self):
        r = self.selected_result()
        if not r:
            self.s_label.config(text="Pick a result first.")
            return False
        target = r["path"] if r["is_dir"] else os.path.dirname(r["path"])
        type(self).opener(target)
        return True

    def copy_path(self):
        r = self.selected_result()
        if not r:
            self.s_label.config(text="Pick a result first.")
            return False
        self.clipboard_clear()
        self.clipboard_append(r["path"])
        self.s_label.config(text="Path copied.")
        return True

    # ---------------------------------------------------------------- encryptor
    def _build_encryptor(self, tab):
        card = _card(tab, expand=True)
        tk.Label(card, text="Lock a file or folder with a password so nobody can open it without it. A locked "
                            "file ends in .tbxlock.", anchor="w", justify="left", wraplength=640).pack(fill="x")
        self.e_mode_var = tk.StringVar(value="lock")
        modes = tk.Frame(card)
        modes.pack(fill="x", pady=(8, 0))
        self.lock_radio = tk.Radiobutton(modes, text="Lock a file or folder", variable=self.e_mode_var, value="lock",
                                         command=self._e_radio)
        self.lock_radio.pack(side="left")
        self.open_radio = tk.Radiobutton(modes, text="Open a locked file (.tbxlock)", variable=self.e_mode_var,
                                         value="open", command=self._e_radio)
        self.open_radio.pack(side="left", padx=(16, 0))
        self.e_path = tk.StringVar()
        self.e_path.trace_add("write", lambda *a: self._e_mode())
        row0 = tk.Frame(card)
        row0.pack(fill="x", pady=(4, 0))
        tk.Entry(row0, textvariable=self.e_path).pack(side="left", fill="x", expand=True)
        self.e_file_btn = tk.Button(row0, text="File...", command=self._e_pick_file)
        self.e_file_btn.pack(side="left", padx=(6, 0))
        self.e_folder_btn = tk.Button(row0, text="Folder...", command=lambda: self._pick_folder(self.e_path))
        self.e_folder_btn.pack(side="left", padx=(6, 0))
        form = tk.Frame(card)
        form.pack(fill="x", pady=(8, 0))
        self.e_pw, self.e_pw2 = tk.StringVar(), tk.StringVar()
        tk.Label(form, text="Password", anchor="w", width=16).grid(row=0, column=0, sticky="w")
        self.pw_entry = tk.Entry(form, textvariable=self.e_pw, show="•", width=30)
        self.pw_entry.grid(row=0, column=1, sticky="w")
        self.pw2_label = tk.Label(form, text="Type it again", anchor="w", width=16)
        self.pw2_label.grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.pw2_entry = tk.Entry(form, textvariable=self.e_pw2, show="•", width=30)
        self.pw2_entry.grid(row=1, column=1, sticky="w", pady=(4, 0))
        self.show_pw = tk.BooleanVar(value=False)
        tk.Checkbutton(form, text="Show", variable=self.show_pw, command=self._e_show).grid(row=0, column=2, padx=8)
        self.strength = ttk.Progressbar(form, maximum=4, length=120)
        self.strength.grid(row=2, column=1, sticky="w", pady=(6, 0))
        self.strength_label = tk.Label(form, text="", anchor="w", width=10)
        self.strength_label.grid(row=2, column=2, sticky="w", padx=8, pady=(6, 0))
        self.e_pw.trace_add("write", lambda *a: self._e_strength())
        self.remove_var = tk.BooleanVar(value=bool(self.cfg.get("remove_original", True)))
        self.remove_check = tk.Checkbutton(card, text="", variable=self.remove_var, command=self.save, anchor="w")
        self.remove_check.pack(fill="x", pady=(8, 0))
        row = tk.Frame(card)
        row.pack(fill="x", pady=(8, 0))
        self.e_btn = tk.Button(row, text="Lock", width=12, command=self.run_crypto)
        self.e_btn.pack(side="left")
        self.e_cancel = tk.Button(row, text="Stop", command=self.stop_crypto, state="disabled")
        self.e_cancel.pack(side="left", padx=8)
        self.e_progress = ttk.Progressbar(row, mode="determinate", maximum=100, length=220)
        self.e_progress.pack(side="left", padx=8)
        self.e_status = tk.Label(card, text="", anchor="w", justify="left", wraplength=640)
        self.e_status.pack(fill="x", pady=(8, 0))
        tk.Label(card, text="Important: there is no way to get a locked file back if you forget the password. Not "
                            "even Toolbox can open it. Keep the password somewhere safe.", fg="#e8a33d", anchor="w",
                 justify="left", wraplength=640).pack(fill="x", pady=(8, 0))
        howto = tk.Frame(card)
        howto._card = True
        howto.pack(fill="x", pady=(10, 0))
        tk.Label(howto, text="How to open a locked file", font=("Segoe UI", 10, "bold"), anchor="w").pack(
            fill="x", padx=10, pady=(8, 0))
        tk.Label(howto, text=HOWTO_OPEN, anchor="w", justify="left", wraplength=620).pack(fill="x", padx=10)
        arow = tk.Frame(howto)
        arow.pack(fill="x", padx=10, pady=(6, 8))
        self.assoc_btn = tk.Button(arow, text="", command=self.toggle_assoc)
        self.assoc_btn.pack(side="left")
        self.assoc_label = tk.Label(arow, text="", anchor="w", fg="#888888", wraplength=420, justify="left")
        self.assoc_label.pack(side="left", padx=10)
        self.refresh_assoc()
        self._e_mode()

    def e_say(self, text, problem=False):
        self.e_status.config(text=text, fg="#d9534f" if problem else self.title_label.cget("fg"))

    def unlocking(self):
        return self.e_mode_var.get() == "open"

    def _e_pick_file(self):
        if self.unlocking():
            p = filedialog.askopenfilename(parent=self, title="Choose a locked file",
                                           filetypes=[("Locked files", "*" + le.EXT), ("All files", "*.*")])
            if p:
                self.e_path.set(os.path.normpath(p))
        else:
            self._pick_file(self.e_path)

    def _e_radio(self):
        """The person picked Lock or Open: a path that does not fit the choice is cleared."""
        fits = self.e_path.get().strip().strip('"').lower().endswith(le.EXT) == self.unlocking()
        if self.e_path.get().strip() and not fits:
            self.e_path.set("")
        self._e_mode()
        self.e_say("Pick the .tbxlock file, then type its password." if self.unlocking() else "")

    def _e_mode(self):
        path = self.e_path.get().strip().strip('"')
        if path:                                       # a .tbxlock file is opened, anything else is locked
            self.e_mode_var.set("open" if path.lower().endswith(le.EXT) else "lock")
        un = self.unlocking()
        self.e_file_btn.config(text="Find .tbxlock file..." if un else "File...")
        self.e_folder_btn.config(state="disabled" if un else "normal")
        self.e_btn.config(text="Unlock" if un else "Lock")
        self.remove_check.config(text="Remove the locked file after opening it (to the Recycle Bin)" if un else
                                 "Remove the original after locking (to the Recycle Bin)")
        state = "disabled" if un else "normal"
        self.pw2_entry.config(state=state)
        self.pw2_label.config(fg="#888888" if un else self.title_label.cget("fg"))
        self.strength_label.config(text="" if un else self.strength_label.cget("text"))

    def _e_show(self):
        ch = "" if self.show_pw.get() else "•"
        self.pw_entry.config(show=ch)
        self.pw2_entry.config(show=ch)

    def _e_strength(self):
        s = le.password_strength(self.e_pw.get())
        self.strength.config(value=s)
        self.strength_label.config(text=STRENGTH[s])

    def run_crypto(self):
        if self.working or not self.alive:
            return False
        path = self.e_path.get().strip().strip('"')
        if not path or not os.path.exists(path):
            self.e_say("Pick the locked file first." if self.unlocking() else "Pick the file or folder first.", True)
            return False
        un = self.unlocking()
        pw = self.e_pw.get()
        try:
            if un:
                if not path.lower().endswith(le.EXT) or os.path.isdir(path):
                    raise le.LockError("That is not a .tbxlock file. Pick the locked file (its name ends in "
                                       ".tbxlock).")
                if not pw:
                    raise le.LockError("Type the password.")
            else:
                le.check_password(pw, self.e_pw2.get())
        except le.LockError as e:
            self.e_say(str(e), True)
            return False
        remove = bool(self.remove_var.get())
        if not un and remove and not type(self).confirm(
                "Lock", "The original will be moved to the Recycle Bin once the locked copy has been checked.\n\n"
                        "Remember: without the password the locked file can't be opened. Go on?", self):
            return False
        self.working = True
        cancel = self.work_cancel = threading.Event()
        self.e_btn.config(state="disabled")
        self.e_cancel.config(state="normal")
        self.e_progress.config(value=0)
        self.e_say("Unlocking..." if un else "Locking... large folders take a while.")
        cls = type(self)

        def work():
            fn = cls.unlocker if un else cls.locker
            return fn(path, pw, remover=cls.remover if remove else None, cancel=cancel,
                      progress=lambda d, t: self.post("progress", d, t))

        def done(result, error):
            self._drain()
            self.working = False
            self.e_btn.config(state="normal")
            self.e_cancel.config(state="disabled")
            self.e_progress.config(value=0)
            if error is not None:
                if isinstance(error, le.Cancelled):
                    self.e_say("Stopped. Nothing was changed.")
                elif isinstance(error, le.LockError):
                    self.e_say(str(error) or "That did not work.", True)
                else:
                    self.e_say("That did not work. Nothing was changed.", True)
                return
            self.e_pw.set("")
            self.e_pw2.set("")
            msg = f"{'Opened' if un else 'Locked'}: {result['output']}"
            if remove:
                msg += ("\nThe " + ("locked file" if un else "original") + " was moved to the Recycle Bin."
                        if result["removed"] else "\n" + (result["kept_reason"] or "The original was kept."))
            self.e_say(msg)
            if not un:
                self.e_path.set(result["output"])

        self.background(work, done)
        return True

    def open_locked(self, path):
        """Show the File Encryptor ready to open this .tbxlock file (a double-click on it, or the tray)."""
        path = os.path.normpath(str(path).strip().strip('"'))
        if not path.lower().endswith(le.EXT) or not os.path.isfile(path):
            self.e_say("That locked file could not be found: " + path, True)
            return False
        try:
            self.notebook.select(self._tab_frames["encryptor"])
        except (tk.TclError, KeyError, AttributeError):
            pass
        self.e_path.set(path)
        self.e_pw.set("")
        self.e_pw2.set("")
        self.e_say("Type the password for " + os.path.basename(path) + " and press Unlock.")
        try:
            self.pw_entry.focus_set()
        except tk.TclError:
            pass
        return True

    def refresh_assoc(self):
        try:
            state = type(self).assoc_state()
        except Exception:                                        # noqa: BLE001
            state = "none"
        self._assoc = state
        if not system.IS_WIN and type(self).assoc_state is system.lock_assoc_state:
            self.assoc_btn.config(state="disabled", text="Double-click to open")
            self.assoc_label.config(text="Opening locked files with a double-click works on Windows.")
            return
        on = state == "ours"
        self.assoc_btn.config(state="normal", text="Stop opening .tbxlock files with Toolbox" if on else
                              "Set the Toolbox as the default to open .tbxlock files")
        self.assoc_label.config(text={"ours": "On: double-click a locked file and Toolbox asks for its password.",
                                      "other": "Another program is set for .tbxlock files; pressing the button makes "
                                               "Toolbox the one.",
                                      "stale": "Set up for an older copy of Toolbox; press the button to fix that.",
                                      "none": "Optional. You can always use Open a locked file above."}[state])
        if state == "other":
            self.assoc_btn.config(text="Set the Toolbox as the default to open .tbxlock files")
        if state == "stale":
            self.assoc_btn.config(text="Fix double-click for this copy of Toolbox")

    def toggle_assoc(self):
        turn_on = self._assoc != "ours"
        try:
            type(self).assoc_set(turn_on)
        except OSError as e:
            self.e_say(str(e) or "Windows would not change that.", True)
            self.refresh_assoc()
            return False
        except Exception:                                        # noqa: BLE001
            self.e_say("Windows would not change that.", True)
            self.refresh_assoc()
            return False
        self.refresh_assoc()
        self.e_say("Done. Double-click a .tbxlock file and it opens here." if turn_on else
                   "Done. Double-clicking a .tbxlock file no longer starts Toolbox.")
        return True

    def stop_crypto(self):
        if self.work_cancel is not None:
            self.work_cancel.set()
        self.e_say("Stopping...")


    def open_file(self, path):
        """A file was sent here (Malware Checker's quarantine, or the right-click menu): show the Duplicate Finder and
        look for files that are exactly the same as it."""
        path = os.path.abspath(str(path))
        if not os.path.isfile(path):
            return False
        self.notebook.select(self.register_frames()["duplicates"])
        folders = []
        entry = qe.lookup_by_file(path)
        if entry is not None:
            folders.append(os.path.dirname(entry.get("orig_path", "")))
        home = os.path.expanduser("~")
        folders += [os.path.join(home, n) for n in ("Downloads", "Desktop", "Documents", "Pictures", "Videos", "Music")]
        folders.append(os.path.dirname(path) if entry is None else "")
        for f in folders:
            if f and os.path.isdir(f):
                self.dup_add_folder(f)
        self.dup_reference = path
        return self.start_copies_scan(path)

    def register_frames(self):
        return self._tab_frames

    def start_copies_scan(self, path):
        if self.dup_scanning or not self.alive:
            return False
        if not self.dup_folders:
            self.dup_say("Add at least one folder first.", True)
            return False
        self.dup_scanning = True
        cancel = self.dup_cancel = threading.Event()
        folders, hidden = list(self.dup_folders), True
        self.d_tree.delete(*self.d_tree.get_children())
        self.dup_groups, self.dup_rows = [], {}
        self.d_btn.config(text="Stop")
        name = os.path.basename(path)
        entry = qe.lookup_by_file(path)
        if entry is not None:
            name = entry.get("name", name)
        self.dup_say(f"Looking for files that are exactly the same as {name}...")

        def work():
            return type(self).copies_scan(path, folders, hidden=hidden, cancel=cancel,
                                          progress=lambda stage, done, total: self.post("dupprogress", stage, done, total))

        def done(group, error):
            self._drain()
            self.dup_scanning = False
            self.d_btn.config(text="Find duplicates")
            if isinstance(error, de.Cancelled) or cancel.is_set():
                self.dup_say("Stopped.")
                return
            if error is not None or group is None:
                self.dup_say("The search stopped because of a problem.", True)
                return
            self.dup_show_groups([group] if len(group["files"]) > 1 else [])
            if len(group["files"]) > 1:
                self.dup_say(f"Found {len(group['files']) - 1} other copies of {name} on this PC. The first line is the "
                             "file you started from; it stays.")
            else:
                self.dup_say(f"No other copies of {name} were found in these folders.")

        self.background(work, done)
        return True


    # ---------------------------------------------------------------- downloads sorter
    def _build_sorter(self, tab):
        sc = dlsort.settings()
        card = _card(tab)
        tk.Label(card, text="Downloads Sorter", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x")
        tk.Label(card, text="Every new file in your Downloads folder is checked by Malware Checker. If nothing "
                            "suspicious is found, Toolbox looks at the file type and moves it into Images, Videos, "
                            "Documents or Archives, and a notification tells you where it went. A file that looks "
                            "bad goes to quarantine. A file the scan can't be sure about stays where it is and "
                            "waits for you in the list below: it is never treated as safe. Toolbox has to be running "
                            "(it can sit in the tray).", fg="#666666", anchor="w", justify="left", wraplength=640
                 ).pack(fill="x", pady=(2, 6))
        self.so_on = tk.BooleanVar(value=sc["on"])
        self.so_scan = tk.BooleanVar(value=sc["scan"])
        tk.Checkbutton(card, text="Sort new downloads automatically", variable=self.so_on, anchor="w",
                       command=self.sorter_changed).pack(fill="x")
        tk.Checkbutton(card, text="Scan each file with Malware Checker before moving it (recommended)",
                       variable=self.so_scan, anchor="w", command=self.sorter_changed).pack(fill="x")
        row = tk.Frame(card)
        row.pack(fill="x", pady=(4, 0))
        tk.Label(row, text="Folder:", anchor="w").pack(side="left")
        self.so_folder = tk.Label(row, text=dlwatch.settings()["folder"], anchor="w", fg="#888888")
        self.so_folder.pack(side="left", padx=6, fill="x", expand=True)
        tk.Button(row, text="Change folder...", command=self.sorter_pick_folder).pack(side="right")
        self.so_note = tk.Label(card, text="", anchor="w", justify="left", wraplength=640, fg="#888888")
        self.so_note.pack(fill="x", pady=(4, 0))

        rules = _card(tab)
        tk.Label(rules, text="Where each kind of file goes", font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
        box = tk.Frame(rules)
        box.pack(fill="x", pady=(4, 0))
        self.so_rules = ttk.Treeview(box, columns=("on", "types", "dest"), show="tree headings", height=6, selectmode="browse")
        self.so_rules.heading("#0", text="Folder")
        self.so_rules.column("#0", width=110, anchor="w")
        for col, text, w in (("on", "On", 40), ("types", "File types", 280), ("dest", "Goes to", 240)):
            self.so_rules.heading(col, text=text)
            self.so_rules.column(col, width=w, anchor="w", stretch=col in ("types", "dest"))
        self.so_rules.pack(side="left", fill="x", expand=True)
        resizer.make_resizable(self.so_rules, key="explorer.sorter_rules", min_size=(200, 80))
        self.so_rules.bind("<Double-1>", lambda e: self.sorter_toggle_rule())
        rb = tk.Frame(rules)
        rb.pack(fill="x", pady=(6, 0))
        tk.Button(rb, text="Switch on / off", command=self.sorter_toggle_rule).pack(side="left")
        tk.Button(rb, text="Change...", command=self.sorter_edit_rule).pack(side="left", padx=6)
        tk.Button(rb, text="Add a folder...", command=lambda: self.sorter_edit_rule(new=True)).pack(side="left")
        tk.Button(rb, text="Back to the standard rules", command=self.sorter_reset_rules).pack(side="right")

        review = _card(tab)
        tk.Label(review, text="Needs your review", font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
        tk.Label(review, text="The scan wasn't sure about these (or could not look at them), so they were left where they "
                              "are.", fg="#888888", anchor="w", justify="left", wraplength=640).pack(fill="x")
        box = tk.Frame(review)
        box.pack(fill="x", pady=(4, 0))
        self.so_review = ttk.Treeview(box, columns=("file", "result", "why"), show="headings", height=4, selectmode="browse")
        for col, text, w in (("file", "File", 200), ("result", "Result", 140), ("why", "Why", 300)):
            self.so_review.heading(col, text=text)
            self.so_review.column(col, width=w, anchor="w", stretch=col in ("file", "why"))
        self.so_review.pack(fill="x", expand=True)
        resizer.make_resizable(self.so_review, key="explorer.sorter_review", min_size=(200, 60))
        rv = tk.Frame(review)
        rv.pack(fill="x", pady=(6, 0))
        tk.Button(rv, text="Sort it anyway", command=self.sorter_review_sort).pack(side="left")
        tk.Button(rv, text="Check it in Malware Checker", command=self.sorter_review_check).pack(side="left", padx=6)
        tk.Button(rv, text="Move to quarantine", command=self.sorter_review_quarantine).pack(side="left")
        tk.Button(rv, text="Leave it", command=self.sorter_review_leave).pack(side="right")
        self.so_review_items = {}

        done = _card(tab)
        tk.Label(done, text="Recently sorted", font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
        box = tk.Frame(done)
        box.pack(fill="x", pady=(4, 0))
        self.so_done = ttk.Treeview(box, columns=("when", "file", "to"), show="headings", height=4, selectmode="browse")
        for col, text, w in (("when", "When", 110), ("file", "File", 200), ("to", "Moved to", 330)):
            self.so_done.heading(col, text=text)
            self.so_done.column(col, width=w, anchor="w", stretch=col in ("file", "to"))
        self.so_done.pack(fill="x", expand=True)
        resizer.make_resizable(self.so_done, key="explorer.sorter_done", min_size=(200, 60))
        dn = tk.Frame(done)
        dn.pack(fill="x", pady=(6, 0))
        tk.Button(dn, text="Undo this move", command=self.sorter_undo).pack(side="left")
        tk.Button(dn, text="Show in folder", command=self.sorter_show).pack(side="left", padx=6)
        self.so_existing_btn = tk.Button(dn, text="Sort the files already in the folder now...", command=self.sorter_existing)
        self.so_existing_btn.pack(side="right")
        self.so_done_items = {}
        self.so_status = tk.Label(done, text="", anchor="w", justify="left", wraplength=640, fg="#888888")
        self.so_status.pack(fill="x", pady=(6, 0))
        self.so_rule_ids = {}
        self.refresh_sorter(force=True)
        self.after(3000, self._sorter_tick)

    def so_say(self, text, problem=False):
        self.so_status.config(text=text, fg="#d9534f" if problem else "#888888")

    def _sorter_tick(self):
        if not self.alive:
            return
        try:
            self.refresh_sorter()
        except Exception:                                    # noqa: BLE001
            pass
        self.after(3000, self._sorter_tick)

    def sorter_changed(self):
        dlsort.set_settings(on=bool(self.so_on.get()), scan=bool(self.so_scan.get()))
        self.refresh_sorter(force=True)

    def sorter_pick_folder(self):
        folder = filedialog.askdirectory(parent=self, title="Folder to sort", initialdir=dlwatch.settings()["folder"])
        if folder:
            dlwatch.set_settings(folder=folder)
            self.refresh_sorter(force=True)

    def refresh_sorter(self, force=False):
        sc = dlsort.settings()
        watch = dlwatch.settings()
        folder = watch["folder"]
        state = dlsort.load_state()
        key = (str(sc), folder, [(r["path"], r.get("when")) for r in state["review"]],
               [(r["dst"], r.get("when")) for r in state["sorted"]])
        if not force and key == self._sort_key:
            return
        self._sort_key = key
        self.so_folder.config(text=folder)
        if not sc["on"]:
            note = "Off. New downloads stay where they are."
        elif not os.path.isdir(folder):
            note = "That folder could not be found."
        else:
            note = "On. New files are handled a few seconds after they finish downloading."
        if sc["on"] and not sc["scan"]:
            note += " Files are moved without being scanned."
        self.so_note.config(text=note)
        # rules
        sel = self.so_rules.selection()
        self.so_rules.delete(*self.so_rules.get_children())
        self.so_rule_ids = {}
        for i, (name, c) in enumerate(sc["categories"].items()):
            iid = f"r{i}"
            self.so_rule_ids[iid] = name
            dest = c["dest"] or os.path.join(folder, name)
            self.so_rules.insert("", "end", iid=iid, text=name, values=("yes" if c["on"] else "no", " ".join(c["exts"]), dest))
        if sel and self.so_rules.exists(sel[0]):
            self.so_rules.selection_set(sel[0])
        # review list
        self.so_review.delete(*self.so_review.get_children())
        self.so_review_items = {}
        for i, r in enumerate(reversed(state["review"])):
            iid = f"v{i}"
            self.so_review_items[iid] = r
            self.so_review.insert("", "end", iid=iid, values=(r.get("name", ""), r.get("label", ""), r.get("reason", "")))
        # recent
        self.so_done.delete(*self.so_done.get_children())
        self.so_done_items = {}
        for i, r in enumerate(reversed(state["sorted"][-30:])):
            iid = f"s{i}"
            self.so_done_items[iid] = r
            self.so_done.insert("", "end", iid=iid, values=(time.strftime("%d %b %H:%M", time.localtime(r.get("when") or 0)),
                                                            r.get("name", ""), r["dst"]))

    # rules
    def _selected_rule(self):
        sel = self.so_rules.selection()
        return self.so_rule_ids.get(sel[0]) if sel else None

    def sorter_toggle_rule(self):
        name = self._selected_rule()
        if name is None:
            self.so_say("Pick a folder in the list first.", True)
            return False
        cur = dlsort.settings()["categories"][name]["on"]
        dlsort.set_category(name, on=not cur)
        self.refresh_sorter(force=True)
        return True

    def sorter_reset_rules(self):
        dlsort.set_settings(categories=dlsort.default_categories())
        self.refresh_sorter(force=True)
        self.so_say("The standard rules are back.")

    def sorter_edit_rule(self, new=False):
        """A small window to change which file types go to a folder, and where that folder is."""
        name = None if new else self._selected_rule()
        if not new and name is None:
            self.so_say("Pick a folder in the list first.", True)
            return None
        sc = dlsort.settings()
        cur = sc["categories"].get(name, {"on": True, "exts": [], "dest": ""})
        dlg = tk.Toplevel(self)
        dlg.title("New folder rule" if new else f"Rule: {name}")
        dlg.transient(self.winfo_toplevel())
        dlg.resizable(False, False)
        name_var = tk.StringVar(value=name or "")
        exts_var = tk.StringVar(value=" ".join(cur["exts"]))
        dest_var = tk.StringVar(value=cur["dest"])
        form = tk.Frame(dlg)
        form.pack(padx=14, pady=12)
        tk.Label(form, text="Name").grid(row=0, column=0, sticky="w", pady=3)
        name_entry = tk.Entry(form, textvariable=name_var, width=34, state="normal" if new else "disabled")
        name_entry.grid(row=0, column=1, columnspan=2, sticky="we", padx=6)
        tk.Label(form, text="File types").grid(row=1, column=0, sticky="w", pady=3)
        tk.Entry(form, textvariable=exts_var, width=34).grid(row=1, column=1, columnspan=2, sticky="we", padx=6)
        tk.Label(form, text="(for example: jpg png gif)", fg="#888888").grid(row=2, column=1, sticky="w", padx=6)
        tk.Label(form, text="Move them to").grid(row=3, column=0, sticky="w", pady=3)
        tk.Entry(form, textvariable=dest_var, width=34).grid(row=3, column=1, sticky="we", padx=6)
        tk.Button(form, text="Browse...", command=lambda: dest_var.set(
            os.path.normpath(filedialog.askdirectory(parent=dlg) or dest_var.get() or ""))).grid(row=3, column=2)
        tk.Label(form, text="Leave empty to use a folder with this name inside the downloads folder.", fg="#888888",
                 wraplength=360, justify="left").grid(row=4, column=0, columnspan=3, sticky="w", pady=(2, 0))
        result = {}

        def ok():
            nm = name_var.get().strip()
            if not nm:
                return
            dlsort.set_category(nm, on=cur["on"], exts=exts_var.get(), dest=dest_var.get().strip())
            result["name"] = nm
            dlg.destroy()
        row = tk.Frame(dlg)
        row.pack(fill="x", padx=14, pady=(0, 12))
        tk.Button(row, text="Cancel", command=dlg.destroy).pack(side="right")
        tk.Button(row, text="Save", command=ok).pack(side="right", padx=6)
        self.edit_dialog = dlg
        try:
            self.winfo_toplevel().toolbox_launcher.apply_theme(dlg)
        except Exception:                                    # noqa: BLE001
            pass
        dlg.grab_set()
        dlg.wait_window()
        self.edit_dialog = None
        self.refresh_sorter(force=True)
        return result.get("name")

    # review list
    def _selected_review(self):
        sel = self.so_review.selection()
        return self.so_review_items.get(sel[0]) if sel else None

    def sorter_review_sort(self):
        r = self._selected_review()
        if r is None:
            self.so_say("Pick a file in the review list first.", True)
            return False
        path = r["path"]
        if not os.path.isfile(path):
            dlsort.drop_review(path)
            self.refresh_sorter(force=True)
            self.so_say("That file is no longer there.", True)
            return False
        cfg = dlsort.settings()
        cat = dlsort.category_of(os.path.basename(path), cfg)
        if cat is None:
            self.so_say("There is no rule for this kind of file, so it stays where it is.", True)
            return False
        try:
            dst = dlsort.move_file(path, dlsort.destination_dir(cat, dlwatch.settings()["folder"], cfg))
        except OSError as e:
            self.so_say(f"It could not be moved ({e.strerror or e}).", True)
            return False
        dlsort.record_sorted(path, dst, cat)
        dlsort.drop_review(path)
        self.refresh_sorter(force=True)
        self.so_say(f"Moved to {cat}.")
        return True

    def sorter_review_check(self):
        r = self._selected_review()
        if r is None:
            self.so_say("Pick a file in the review list first.", True)
            return False
        hook = getattr(self.winfo_toplevel(), "toolbox_launcher", None)
        if hook is None or not os.path.isfile(r["path"]):
            self.so_say("That file can't be opened in Malware Checker.", True)
            return False
        return bool(hook.open_file_in_tool("Malware Checker", r["path"]))

    def sorter_review_quarantine(self):
        r = self._selected_review()
        if r is None:
            self.so_say("Pick a file in the review list first.", True)
            return False
        res = {"path": r["path"], "name": r.get("name"), "verdict": r.get("verdict") or me.SUSPICIOUS,
               "label": r.get("label", ""), "reason": r.get("reason", ""), "findings": []}
        try:
            qe.quarantine(res, source="sorter")
        except qe.QuarantineError as e:
            self.so_say(str(e), True)
            return False
        dlsort.drop_review(r["path"])
        self.refresh_sorter(force=True)
        self.so_say("Moved to quarantine (Malware Checker > Quarantine).")
        return True

    def sorter_review_leave(self):
        r = self._selected_review()
        if r is None:
            self.so_say("Pick a file in the review list first.", True)
            return False
        dlsort.drop_review(r["path"])
        self.refresh_sorter(force=True)
        self.so_say("Left where it is, and taken off the list.")
        return True

    # recent
    def _selected_done(self):
        sel = self.so_done.selection()
        return self.so_done_items.get(sel[0]) if sel else None

    def sorter_undo(self):
        r = self._selected_done()
        if r is None:
            self.so_say("Pick a file in the list first.", True)
            return False
        try:
            back = dlsort.undo(r["dst"])
        except OSError as e:
            self.so_say(str(e), True)
            return False
        self.refresh_sorter(force=True)
        self.so_say(f"Moved back to {back}.")
        return True

    def sorter_show(self):
        r = self._selected_done()
        if r is None:
            self.so_say("Pick a file in the list first.", True)
            return False
        type(self).opener(os.path.dirname(r["dst"]))
        return True

    def sorter_existing(self):
        """Run the same steps over the files that are already in the folder."""
        folder = dlwatch.settings()["folder"]
        watcher = dlwatch.Watcher(self.winfo_toplevel())
        n = watcher.existing_count(folder)
        if not os.path.isdir(folder) or n == 0:
            self.so_say("There are no files in the folder to sort.", True)
            return False
        if not dlsort.settings()["on"]:
            self.so_say("Switch on \"Sort new downloads automatically\" first: the same rules are used.", True)
            return False
        if not type(self).confirm("Sort the files in the folder",
                                  f"Scan and sort the {n} files that are in\n{folder}\nnow? Files are never deleted; "
                                  "anything uncertain stays and is listed for your review.", self):
            return False
        self.so_existing_btn.config(state="disabled")
        self.so_say(f"Scanning and sorting {n} files...")
        watcher.scan_func = type(self).sort_scan_func

        def work():
            return watcher.sort_existing(folder)

        def finished(batch, error):
            self.so_existing_btn.config(state="normal")
            if error is not None or batch is None:
                self.so_say("Sorting stopped because of a problem.", True)
                return
            watcher.deliver(batch)
            moved = sum(1 for b in batch if len(b) > 2 and b[2].get("action") == "sorted")
            held = sum(1 for b in batch if len(b) > 2 and b[2].get("action") == "review")
            bad = sum(1 for b in batch if len(b) > 2 and b[2].get("action") == "quarantined")
            self.refresh_sorter(force=True)
            self.so_say(f"Looked at {len(batch)} files: {moved} sorted, {held} waiting for your review, {bad} quarantined.")

        self.background(work, finished)
        return True

    # ---------------------------------------------------------------- duplicate finder
    def _build_duplicates(self, tab):
        card = _card(tab, expand=True)
        self.d_min = tk.StringVar(value=str(self.cfg.get("dup_min", "1 KB")))
        self.d_hidden = tk.BooleanVar(value=bool(self.cfg.get("dup_hidden", False)))
        top = tk.Frame(card)
        top.pack(fill="x")
        tk.Label(top, text="Look in", width=8, anchor="nw").pack(side="left", anchor="n")
        self.d_list = tk.Listbox(top, height=3, exportselection=False, activestyle="none")
        self.d_list.pack(side="left", fill="x", expand=True)
        resizer.make_resizable(self.d_list, key="explorer.dupe_folders", min_size=(200, 60))
        side = tk.Frame(top)
        side.pack(side="left", padx=(6, 0))
        tk.Button(side, text="Add folder...", command=self.dup_add_dialog).pack(fill="x")
        tk.Button(side, text="Remove", command=self.dup_remove_folder).pack(fill="x", pady=(3, 0))
        opts = tk.Frame(card)
        opts.pack(fill="x", pady=(6, 0))
        tk.Label(opts, text="Ignore files smaller than").pack(side="left")
        tk.Entry(opts, textvariable=self.d_min, width=9).pack(side="left", padx=(6, 12))
        tk.Checkbutton(opts, text="Include hidden files", variable=self.d_hidden, command=self.save).pack(side="left")
        row = tk.Frame(card)
        row.pack(fill="x", pady=(6, 0))
        self.d_btn = tk.Button(row, text="Find duplicates", width=16, command=self.toggle_dup_scan)
        self.d_btn.pack(side="left")
        self.d_label = tk.Label(row, text="Add a folder, then press Find duplicates.", anchor="w", fg="#888888")
        self.d_label.pack(side="left", padx=10)
        frame = tk.Frame(card)
        frame.pack(fill="both", expand=True, pady=(6, 0))
        self.d_tree = ttk.Treeview(frame, columns=("folder", "size", "when"), show="tree headings", height=9,
                                   selectmode="extended")
        self.d_tree.heading("#0", text="File")
        self.d_tree.column("#0", width=230, anchor="w")
        for col, text, w, a in (("folder", "Folder", 270, "w"), ("size", "Size", 90, "e"), ("when", "Changed", 120, "w")):
            self.d_tree.heading(col, text=text)
            self.d_tree.column(col, width=w, anchor=a)
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.d_tree.yview)
        self.d_tree.configure(yscrollcommand=sy.set)
        self.d_tree.pack(side="left", fill="both", expand=True)
        sy.pack(side="right", fill="y")
        self.d_tree.bind("<Double-1>", lambda e: self.dup_show())
        bar = tk.Frame(card)
        bar.pack(fill="x", pady=(6, 0))
        tk.Button(bar, text="Tick extras (keep the oldest)", command=lambda: self.dup_pick_extras("oldest")).pack(side="left")
        tk.Button(bar, text="Tick extras (keep the newest)", command=lambda: self.dup_pick_extras("newest")).pack(side="left", padx=6)
        self.d_remove_btn = tk.Button(bar, text="Move selected to Recycle Bin", command=self.dup_remove)
        self.d_remove_btn.pack(side="right")
        tk.Button(bar, text="Show in folder", command=self.dup_show).pack(side="right", padx=6)
        tk.Button(bar, text="Copy path", command=self.dup_copy).pack(side="right")

    def dup_say(self, text, problem=False):
        self.d_label.config(text=text, fg="#d9534f" if problem else "#888888")

    def dup_add_dialog(self):
        p = filedialog.askdirectory(parent=self, title="Choose a folder to look in")
        if p:
            self.dup_add_folder(p)

    def dup_add_folder(self, path):
        p = os.path.normpath(str(path or "").strip().strip('"'))
        if not p or not os.path.isdir(p):
            self.dup_say("That folder was not found.", True)
            return False
        if any(os.path.normcase(p) == os.path.normcase(f) for f in self.dup_folders):
            return False
        self.dup_folders.append(p)
        self.d_list.insert("end", p)
        return True

    def dup_remove_folder(self):
        for i in reversed(self.d_list.curselection()):
            self.d_list.delete(i)
            del self.dup_folders[i]

    def toggle_dup_scan(self):
        if self.dup_scanning:
            if self.dup_cancel is not None:
                self.dup_cancel.set()
            self.dup_say("Stopping...")
            return False
        return self.start_dup_scan()

    def start_dup_scan(self):
        if self.dup_scanning or not self.alive:
            return False
        if not self.dup_folders:
            self.dup_say("Add at least one folder first.", True)
            return False
        try:
            min_size = fs.parse_size(self.d_min.get()) or 1
        except fs.SearchError as e:
            self.dup_say(str(e), True)
            return False
        self.save()
        self.dup_reference = None
        self.dup_scanning = True
        cancel = self.dup_cancel = threading.Event()
        folders, hidden = list(self.dup_folders), bool(self.d_hidden.get())
        self.d_tree.delete(*self.d_tree.get_children())
        self.dup_groups, self.dup_rows = [], {}
        self.d_btn.config(text="Stop")
        self.dup_say("Looking at the files...")

        def work():
            return type(self).duplicate_scan(folders, min_size=min_size, hidden=hidden, cancel=cancel,
                                             progress=lambda stage, done, total: self.post("dupprogress", stage, done, total))

        def done(groups, error):
            self._drain()
            self.dup_scanning = False
            self.d_btn.config(text="Find duplicates")
            if isinstance(error, de.Cancelled) or cancel.is_set():
                self.dup_say("Stopped.")
                return
            if error is not None:
                self.dup_say("The scan stopped because of a problem.", True)
                return
            self.dup_show_groups(groups)

        self.background(work, done)
        return True

    def dup_show_groups(self, groups):
        self.dup_groups = list(groups)
        self.d_tree.delete(*self.d_tree.get_children())
        self.dup_rows = {}
        for n, g in enumerate(self.dup_groups, 1):
            gid = f"g{n}"
            self.d_tree.insert("", "end", iid=gid, open=True, text=f"Group {n}: {len(g['files'])} copies",
                               values=("", de.format_size(g["size"]) + " each", f"{de.format_size(de.wasted(g))} wasted"))
            for i, f in enumerate(g["files"]):
                iid = f"f{n}_{i}"
                self.dup_rows[iid] = (n - 1, f["path"])
                entry = qe.lookup_by_file(f["path"])
                shown = f"{entry['name']} (in quarantine)" if entry else os.path.basename(f["path"])
                self.d_tree.insert(gid, "end", iid=iid, text=shown,
                                   values=(os.path.dirname(f["path"]), de.format_size(g["size"]), _when(f["mtime"])))
        if not self.dup_groups:
            self.dup_say("No duplicates found.")
        else:
            free = sum(de.wasted(g) for g in self.dup_groups)
            self.dup_say(f"{len(self.dup_groups)} groups of identical files; {de.format_size(free)} could be freed.")

    def dup_selected_paths(self):
        return [self.dup_rows[i][1] for i in self.d_tree.selection() if i in self.dup_rows]

    def dup_pick_extras(self, keep):
        """Select every copy except one in each group (the file "look for copies" started from always stays)."""
        chosen = []
        for n, g in enumerate(self.dup_groups, 1):
            if self.dup_reference and g.get("reference"):
                gone = {os.path.normcase(f["path"]) for f in g["files"]} - {os.path.normcase(g["reference"])}
            else:
                gone = {os.path.normcase(p) for p in de.extras(g, keep)}
            for i, f in enumerate(g["files"]):
                if os.path.normcase(f["path"]) in gone:
                    chosen.append(f"f{n}_{i}")
        self.d_tree.selection_set(chosen)
        self.dup_say(f"{len(chosen)} files ticked. One copy of each stays." if chosen else "Nothing to tick.")
        return chosen

    def dup_remove(self):
        paths = self.dup_selected_paths()
        if self.dup_reference:
            ref = os.path.normcase(self.dup_reference)
            paths = [p for p in paths if os.path.normcase(os.path.abspath(p)) != ref]       # the starting file is not removed here
        if not paths:
            self.dup_say("Select the copies you want to remove first.", True)
            return False
        bad = de.check_removal(self.dup_groups, paths)
        if bad is not None:
            self.dup_say(f"Group {bad} would lose every copy. Leave at least one copy of each file.", True)
            return False
        freed = sum(self.dup_groups[g]["size"] for g, p in (self.dup_rows[i] for i in self.d_tree.selection()
                                                            if i in self.dup_rows))
        if not type(self).confirm("Move to the Recycle Bin",
                                  f"Move {len(paths)} files ({de.format_size(freed)}) to the Recycle Bin?\n"
                                  "You can still restore them from there.", self):
            return False
        moved, failed = [], []
        for p in paths:
            (moved if type(self).remover(p) else failed).append(p)
        gone = {os.path.normcase(p) for p in moved}
        for gi, g in enumerate(self.dup_groups):
            g["files"] = [f for f in g["files"] if os.path.normcase(f["path"]) not in gone]
        left = [g for g in self.dup_groups if len(g["files"]) > 1]
        self.dup_show_groups(left)
        msg = f"Moved {len(moved)} files to the Recycle Bin."
        if failed:
            msg += f" {len(failed)} could not be moved."
        self.dup_say(msg, bool(failed))
        return True

    def dup_show(self):
        paths = self.dup_selected_paths()
        if not paths:
            self.dup_say("Pick a file first.", True)
            return False
        type(self).opener(os.path.dirname(paths[0]))
        return True

    def dup_copy(self):
        paths = self.dup_selected_paths()
        if not paths:
            self.dup_say("Pick a file first.", True)
            return False
        self.clipboard_clear()
        self.clipboard_append(paths[0])
        self.dup_say("Path copied.")
        return True

    # ---------------------------------------------------------------- saving
    def save(self):
        try:
            data = {k: bool(v.get()) for k, v in self.s_flags.items()}
            data["remove_original"] = bool(self.remove_var.get())
            data["dup_min"] = self.d_min.get()
            data["dup_hidden"] = bool(self.d_hidden.get())
            save_config({SETTINGS_KEY: data})
        except Exception:                                   # noqa: BLE001
            pass

    def apply_theme_extras(self, pal):
        self.pal = pal
        self.disk_tab.apply_theme_extras(pal)

    def _stop_all(self):
        for panel in (self.disk_tab, self.cleanup_tab):
            panel.keep_alive = self.keep_alive
            panel.leave()
        for ev in (self.search_cancel, self.work_cancel, self.dup_cancel):
            if ev is not None:
                ev.set()

    def go_back(self):
        self._stop_all()
        self.save()
        super().go_back()

    def destroy(self):
        self._stop_all()
        self.save()
        super().destroy()
