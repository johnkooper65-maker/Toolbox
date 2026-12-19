"""Event Scheduler: every Windows scheduled task in one friendly list, with buttons to add a new one, switch one
on or off, start one now or remove it."""
import ntpath
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from toolbox_app import sched_engine as se
from toolbox_app import theme
from toolbox_app.core import DATA_DIR, BaseTool, load_config, save_config
from toolbox_app.theme import PALETTES

SETTINGS_KEY = "scheduler"
COLUMNS = (("name", "Task", 190, "w"), ("state", "Status", 70, "w"), ("when", "When it runs", 230, "w"),
           ("next", "Next run", 110, "w"), ("last", "Last run", 110, "w"), ("result", "Last result", 130, "w"),
           ("folder", "Folder", 140, "w"))
ADMIN_ASK = ("Windows only lets an administrator do this.\n\nToolbox can ask Windows for permission right now. "
             "You will see the usual Yes/No window. Nothing else is changed.\n\nContinue?")


def _card(parent, **pack):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="x", padx=6, pady=(8, 0), **pack)
    inner = tk.Frame(card)
    inner.pack(fill="x", padx=12, pady=10)
    return inner


BLANK_TEMPLATE = "Blank task (fill everything in yourself)"
WHY_HINT = "Click a line in the list to see what happened and, for a problem (red), why it was flagged."
HISTORY_OFF = ("Windows is not keeping a history of its tasks right now. Until you turn it on, this list only has the runs "
               "Toolbox noticed while it was open.")


class SchedulerTool(BaseTool):
    TITLE = "Event Scheduler"
    TABS = [("tasks", "Tasks"), ("history", "Run history")]
    scheduler_factory = staticmethod(se.Scheduler)             # tests replace these
    notes_factory = staticmethod(lambda: se.HistoryNotes(str(DATA_DIR / "scheduler_history.json")))
    program_picker = staticmethod(lambda parent: filedialog.askopenfilename(
        parent=parent, title="Choose a program or script",
        filetypes=[("Programs and scripts", "*.exe *.bat *.cmd *.ps1 *.vbs *.py *.lnk"), ("All files", "*.*")]))
    confirm = staticmethod(lambda title, text, parent: messagebox.askyesno(title, text, parent=parent, icon="warning"))
    info = staticmethod(lambda title, text, parent: messagebox.showinfo(title, text, parent=parent))
    opener = staticmethod(lambda: subprocess.Popen(["mmc.exe", "taskschd.msc"]))

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        self.cfg = cfg if isinstance(cfg, dict) else {}
        self.sched = type(self).scheduler_factory()
        self.notes = type(self).notes_factory()
        self.h_loading = False
        self.h_loaded = False
        self.h_enabled = None
        self.h_events = []
        self.h_shown = []
        self.tasks = []
        self.shown = {}
        self.loading = False
        self.working = False
        self.dialog = None
        self.pal = None
        self.search_var = tk.StringVar()
        self.hide_ms = tk.BooleanVar(value=bool(self.cfg.get("hide_microsoft", False)))
        self.mine_only = tk.BooleanVar(value=bool(self.cfg.get("mine_only", False)))
        self.h_task = tk.StringVar(value="All tasks")
        self.h_problems = tk.BooleanVar(value=False)
        self.h_hide_ms = tk.BooleanVar(value=bool(self.cfg.get("history_hide_microsoft", True)))
        self._build_ui()
        self.start_polling()
        self.after(100, self.refresh)

    def apply_theme_extras(self, pal):
        self.pal = pal
        if self.dialog is not None and self.dialog.winfo_exists():
            self._theme(self.dialog)

    def _theme(self, widget):
        theme.apply_theme_tree(widget, self.pal or PALETTES["dark"])

    # ------------------------------------------------------------ layout
    def _build_ui(self):
        nb = ttk.Notebook(self.body)
        nb.pack(fill="both", expand=True, padx=2, pady=2)
        self.tab_tasks, self.tab_history = tk.Frame(nb), tk.Frame(nb)
        nb.add(self.tab_tasks, text="  Tasks  ")
        nb.add(self.tab_history, text="  Run history  ")
        self.notebook = nb
        self.register_tabs(nb, [("tasks", self.tab_tasks), ("history", self.tab_history)])
        self._build_tasks(self.tab_tasks)
        self._build_history(self.tab_history)
        nb.bind("<<NotebookTabChanged>>", lambda e: self._tab_shown(), add="+")

    def _tab_shown(self):
        try:
            on_history = self.notebook.select() == str(self.tab_history)
        except tk.TclError:
            return
        if on_history and not self.h_loaded and not self.h_loading:
            self.load_history()

    def _build_tasks(self, tab):
        top = _card(tab)
        row = tk.Frame(top)
        row.pack(fill="x")
        tk.Label(row, text="Find").pack(side="left")
        self.search_entry = tk.Entry(row, textvariable=self.search_var, width=28)
        self.search_entry.pack(side="left", padx=8)
        self.search_var.trace_add("write", lambda *a: self.fill())
        tk.Button(row, text="Refresh", command=self.refresh).pack(side="left")
        self.new_btn = tk.Button(row, text="+ New task", font=("Segoe UI", 10, "bold"), command=self.new_task)
        self.new_btn.pack(side="right")
        row2 = tk.Frame(top)
        row2.pack(fill="x", pady=(6, 0))
        tk.Checkbutton(row2, text="Hide Windows' own tasks (Microsoft)", variable=self.hide_ms, command=self.filters_changed).pack(side="left")
        tk.Checkbutton(row2, text="Only the ones made here", variable=self.mine_only, command=self.filters_changed).pack(side="left", padx=12)
        self.count_label = tk.Label(row2, text="", fg="#888888")
        self.count_label.pack(side="right")

        listcard = _card(tab)
        frame = tk.Frame(listcard)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=[c[0] for c in COLUMNS], show="headings", height=12, selectmode="browse")
        for key, title, width, anchor in COLUMNS:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor=anchor, stretch=key in ("name", "when"))
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sy.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sy.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_detail())
        self.tree.bind("<Delete>", lambda e: self.delete_selected())

        det = _card(tab)
        self.detail = tk.Label(det, text="Pick a task to see what it does.", anchor="w", justify="left", wraplength=720)
        self.detail.pack(fill="x")
        row3 = tk.Frame(det)
        row3.pack(fill="x", pady=(8, 0))
        self.run_btn = tk.Button(row3, text="Run now", command=self.run_selected)
        self.run_btn.pack(side="left")
        self.toggle_btn = tk.Button(row3, text="Turn off", command=self.toggle_selected)
        self.toggle_btn.pack(side="left", padx=8)
        self.del_btn = tk.Button(row3, text="Delete", command=self.delete_selected)
        self.del_btn.pack(side="left")
        self.when_btn = tk.Button(row3, text="Run when...", command=self.run_when)
        self.when_btn.pack(side="left", padx=8)
        tk.Button(row3, text="Open Windows' Task Scheduler", command=self.open_windows).pack(side="right")
        self.status = tk.Label(tab, text="", anchor="w", justify="left", wraplength=720)
        self.status.pack(fill="x", padx=12, pady=(8, 0))
        self.set_buttons()

    def say(self, text, problem=False):
        colour = "#d9534f" if problem else self.title_label.cget("fg")
        self.status.config(text=text, fg=colour)
        self.h_status.config(text=text, fg=colour)

    # ------------------------------------------------------------ run history
    def _build_history(self, tab):
        top = _card(tab)
        row = tk.Frame(top)
        row.pack(fill="x")
        tk.Label(row, text="Task").pack(side="left")
        self.h_task_box = ttk.Combobox(row, textvariable=self.h_task, state="readonly", width=34, values=["All tasks"])
        self.h_task_box.pack(side="left", padx=8)
        self.h_task_box.bind("<<ComboboxSelected>>", lambda e: self.fill_history())
        tk.Button(row, text="Refresh", command=self.load_history).pack(side="left")
        self.h_count = tk.Label(row, text="", fg="#888888")
        self.h_count.pack(side="right")
        row2 = tk.Frame(top)
        row2.pack(fill="x", pady=(6, 0))
        tk.Checkbutton(row2, text="Only problems", variable=self.h_problems, command=self.fill_history).pack(side="left")
        tk.Checkbutton(row2, text="Hide Windows' own tasks (Microsoft)", variable=self.h_hide_ms,
                       command=self.history_filters_changed).pack(side="left", padx=12)
        self.h_info = tk.Frame(tab)
        self.h_info_label = tk.Label(self.h_info, text=HISTORY_OFF, anchor="w", justify="left", wraplength=640)
        self.h_info_label.pack(side="left", fill="x", expand=True, padx=(12, 8))
        self.h_on_btn = tk.Button(self.h_info, text="Turn on Windows' history", command=self.enable_history)
        self.h_on_btn.pack(side="right", padx=12)
        listcard = _card(tab)
        frame = tk.Frame(listcard)
        frame.pack(fill="both", expand=True)
        self.h_tree = ttk.Treeview(frame, columns=("when", "task", "what", "folder"), show="headings", height=14,
                                   selectmode="browse")
        for key, title, width, anchor in (("when", "When", 150, "w"), ("task", "Task", 220, "w"),
                                          ("what", "What happened", 280, "w"), ("folder", "Folder", 160, "w")):
            self.h_tree.heading(key, text=title)
            self.h_tree.column(key, width=width, anchor=anchor, stretch=key in ("task", "what"))
        self.h_tree.tag_configure("problem", foreground="#d9534f")
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.h_tree.yview)
        self.h_tree.configure(yscrollcommand=sy.set)
        self.h_tree.pack(side="left", fill="both", expand=True)
        sy.pack(side="right", fill="y")
        self.h_tree.bind("<<TreeviewSelect>>", lambda e: self.show_why())
        self.h_tree.bind("<Double-1>", lambda e: self.show_why())
        self.h_why = tk.Label(tab, text=WHY_HINT, anchor="w", justify="left", wraplength=720, bd=1, relief="solid", padx=8, pady=6)
        self.h_why.pack(fill="x", padx=12, pady=(8, 0))
        self.h_status = tk.Label(tab, text="", anchor="w", justify="left", wraplength=720)
        self.h_status.pack(fill="x", padx=12, pady=(8, 0))

    def selected_record(self):
        sel = self.h_tree.selection()
        if not sel:
            return None
        i = self.h_tree.index(sel[0])
        return self.h_shown[i] if 0 <= i < len(self.h_shown) else None

    def why_text(self):
        r = self.selected_record()
        if r is None:
            return WHY_HINT
        head = f"{r['when']}  -  {r['task']}\n{se.record_text(r)}"
        why = se.explain_record(r, next((t for t in self.tasks if t.get("path") == r["task"]), None))
        return head + ("\n\n" + why if why else "\n\nNothing wrong with this line.")

    def show_why(self):
        r = self.selected_record()
        self.h_why.config(text=self.why_text(), fg="#d9534f" if r is not None and se.record_is_problem(r) else self.title_label.cget("fg"))

    def history_filters_changed(self):
        self.cfg["history_hide_microsoft"] = bool(self.h_hide_ms.get())
        self.save()
        self.fill_history()

    def load_history(self):
        """Read Windows' task history (when it is switched on) and mix in Toolbox's own notes."""
        if self.h_loading:
            return False
        self.h_loading = True
        self.say("Reading the history...")
        sched = self.sched

        def done(result, error):
            self.h_loading = False
            if error is not None:
                self.h_enabled, self.h_events = False, []
                self.say(str(error) if isinstance(error, se.SchedError) else "The history could not be read.", True)
            else:
                self.h_enabled, self.h_events = result
                self.h_loaded = True
                self.say("")
            self.fill_history()

        self.background(sched.history, done)
        return True

    def history_records(self):
        return se.merge_history(self.h_events, self.notes.records())

    def fill_history(self):
        records = self.history_records()
        paths = sorted({r["task"] for r in records if not (self.h_hide_ms.get() and r["task"].lower().startswith("\\microsoft\\"))},
                       key=str.lower)
        self.h_task_box.config(values=["All tasks"] + paths)
        if self.h_task.get() not in paths:
            self.h_task.set("All tasks")
        want = self.h_task.get()
        self.h_tree.delete(*self.h_tree.get_children())
        self.h_shown = []
        for r in records:
            if want != "All tasks" and r["task"] != want:
                continue
            if self.h_hide_ms.get() and r["task"].lower().startswith("\\microsoft\\"):
                continue
            problem = se.record_is_problem(r)
            if self.h_problems.get() and not problem:
                continue
            folder, _sep, name = r["task"].rpartition("\\")
            self.h_shown.append(r)
            self.h_tree.insert("", "end", values=(r["when"], name or r["task"], se.record_text(r), (folder or "\\") + ("\\" if folder else "")),
                               tags=("problem",) if problem else ())
        self.h_count.config(text=f"{len(self.h_shown)} lines")
        self.show_why()
        if self.h_enabled is False:
            self.h_info_label.config(text=HISTORY_OFF)
            self.h_info.pack(fill="x", padx=6, pady=(8, 0), before=self.h_tree.master.master.master)
        else:
            self.h_info.pack_forget()

    def enable_history(self):
        return self._do("Turning on Windows' history", lambda admin: self.sched.set_history_enabled(True, admin),
                        "Windows now keeps a history of task runs from here on.", after=lambda: setattr(self, "h_loaded", False))

    # ------------------------------------------------------------ the list
    def refresh(self):
        if self.loading:
            return False
        self.loading = True
        self.say("Reading the scheduled tasks...")
        sched = self.sched

        def done(result, error):
            self.loading = False
            if error is not None:
                self.say(str(error) if isinstance(error, se.SchedError) else "The tasks could not be read.", True)
                return
            keep = self.selected()["path"] if self.selected() else None
            self.tasks = result
            try:
                self.notes.observe(result)
            except Exception:                                    # noqa: BLE001 - the notes are a bonus
                pass
            self.fill(select=keep)
            self.say("")

        self.background(sched.list, done)
        return True

    def filters_changed(self):
        self.cfg.update(hide_microsoft=bool(self.hide_ms.get()), mine_only=bool(self.mine_only.get()))
        self.save()
        self.fill()

    def visible(self):
        words = self.search_var.get().lower().split()
        out = []
        for t in self.tasks:
            if self.hide_ms.get() and t["microsoft"]:
                continue
            if self.mine_only.get() and not t["folder"].lower().startswith("\\toolbox"):
                continue
            hay = " ".join((t["name"], t["folder"], t["program"], t["args"], t["description"], t["when"], t["author"])).lower()
            if all(w in hay for w in words):
                out.append(t)
        return out

    def fill(self, select=None):
        if select is None and self.selected():
            select = self.selected()["path"]
        self.tree.delete(*self.tree.get_children())
        self.shown = {}
        rows = self.visible()
        for i, t in enumerate(rows):
            iid = str(i)
            self.shown[iid] = t
            self.tree.insert("", "end", iid=iid, values=(t["name"], t["state"], t["when"], t["next"], t["last"], t["result"],
                                                         t["folder"]))
            if select and t["path"] == select:
                self.tree.selection_set(iid)
                self.tree.see(iid)
        self.count_label.config(text=f"{len(rows)} of {len(self.tasks)} tasks")
        self.show_detail()

    def selected(self):
        sel = self.tree.selection()
        return self.shown.get(sel[0]) if sel else None

    def show_detail(self):
        t = self.selected()
        if t is None:
            self.detail.config(text="Pick a task to see what it does." if self.tasks or self.loading else
                               "There are no scheduled tasks to show.")
        else:
            prog = (t["program"] + (" " + t["args"] if t["args"] else "")).strip() or "(nothing)"
            lines = [f"{t['name']}   -   {t['state']}", f"Runs: {prog}", f"When: {t['when']}"]
            if t["start_in"]:
                lines.append(f"Starts in: {t['start_in']}")
            if t["user"]:
                lines.append("Runs as: " + t["user"] + ("  (with the highest rights)" if t["highest"] else ""))
            if t["author"]:
                lines.append("Made by: " + t["author"])
            if t["description"] and not t["description"].startswith("@"):
                lines.append(t["description"][:300])
            if t["actions"] > 1:
                lines.append(f"It does {t['actions']} things in a row; only the first is shown here.")
            self.detail.config(text="\n".join(lines))
        self.set_buttons()

    def set_buttons(self):
        t = self.selected()
        on = "normal" if t is not None and not self.working else "disabled"
        for b in (self.run_btn, self.toggle_btn, self.del_btn):
            b.config(state=on)
        self.toggle_btn.config(text="Turn on" if t is not None and not t["enabled"] else "Turn off")

    # ------------------------------------------------------------ doing things
    def _do(self, what, action, done_text, after=None):
        """Run action(as_admin) in the background. If Windows wants an administrator, ask first, then do it again with
        permission. `what` is for the messages."""
        if self.working:
            return False
        self.working = True
        self.set_buttons()
        self.say(what + "...")

        def finish(error, admin):
            if error is None:
                self.working = False
                self.say(done_text)
                if after:
                    after()
                self.refresh()
                self.set_buttons()
                return
            if isinstance(error, se.NeedsAdmin) and not admin:
                if type(self).confirm("Administrator permission", ADMIN_ASK, self):
                    self.say("Waiting for Windows to ask for permission...")
                    self.background(lambda: action(True), lambda r, e: finish(e, True))
                    return
                self.working = False
                self.say("Cancelled. Nothing was changed.")
                self.set_buttons()
                return
            self.working = False
            if isinstance(error, se.Declined):
                self.say("Cancelled. Nothing was changed.")
            elif isinstance(error, se.SchedError):
                self.say(str(error), True)
            else:
                self.say("That did not work.", True)
            self.set_buttons()

        self.background(lambda: action(False), lambda r, e: finish(e, False))
        return True

    def run_selected(self):
        t = self.selected()
        if t is None:
            return False
        return self._do(f"Starting {t['name']}", lambda admin: self.sched.run_now(t["path"], admin),
                        f"Started {t['name']}. It runs in the background.")

    def run_when(self):
        """Open the Automation Hub with a rule that starts the picked task (a USB stick, a program, a hotkey... as the trigger)."""
        t = self.selected()
        if t is None:
            self.info("Run when...", "Pick a task in the list first.", self)
            return False
        from toolbox_app import automation
        if not automation.open_hub_with(self, "run_task", {"name": t["name"]}, "Start " + t["name"]):
            self.info("Run when...", "Open the Automation Hub from the menu to make a rule for this task.", self)
            return False
        return True

    def toggle_selected(self):
        t = self.selected()
        if t is None:
            return False
        on = not t["enabled"]
        return self._do(("Turning on " if on else "Turning off ") + t["name"],
                        lambda admin: self.sched.set_enabled(t["path"], on, admin),
                        f"{t['name']} is now {'on' if on else 'off'}.")

    def delete_selected(self):
        t = self.selected()
        if t is None or self.working:
            return False
        text = f"Delete the task \"{t['name']}\"?\n\nIt will never run again. This can't be undone."
        if t["microsoft"]:
            text += ("\n\nThis is one of Windows' own tasks. Windows may need it for updates, security or "
                     "maintenance. Only delete it if you know why.")
        if not type(self).confirm("Delete task", text, self):
            return False
        return self._do(f"Deleting {t['name']}", lambda admin: self.sched.delete(t["path"], admin), f"Deleted {t['name']}.")

    def open_windows(self):
        try:
            type(self).opener()
        except Exception:                                        # noqa: BLE001
            self.say("Windows' Task Scheduler could not be opened from here.", True)
            return False
        return True

    # ------------------------------------------------------------ new task
    def new_task(self):
        if self.dialog is not None and self.dialog.winfo_exists():
            self.dialog.lift()
            return self.dialog
        self.dialog = NewTaskDialog(self)
        return self.dialog

    def create_task(self, spec):
        """Called by the dialog. Returns '' when started, or a sentence about what to fix."""
        bad = se.check_spec(spec)
        if bad:
            return bad
        name = spec["name"].strip()
        if any(t["path"].lower() == (se.FOLDER + name).lower() for t in self.tasks):
            return f"There is already a task called \"{name}\". Pick another name."
        self._do(f"Making {name}", lambda admin: self.sched.create(spec, admin),
                 f"Made the task \"{name}\". It is in the Toolbox folder of Windows' Task Scheduler.")
        return ""

    def save(self):
        try:
            save_config({SETTINGS_KEY: {"hide_microsoft": bool(self.hide_ms.get()), "mine_only": bool(self.mine_only.get())}})
        except Exception:                                        # noqa: BLE001
            pass

    def go_back(self):
        self.save()
        super().go_back()

    def destroy(self):
        self.save()
        try:
            if self.dialog is not None and self.dialog.winfo_exists():
                self.dialog.destroy()
        except tk.TclError:
            pass
        super().destroy()


class NewTaskDialog(tk.Toplevel):
    def __init__(self, tool):
        super().__init__(tool)
        self.tool = tool
        self.title("New scheduled task")
        self.transient(tool.winfo_toplevel())
        self.resizable(False, False)
        import datetime as dt
        soon = dt.datetime.now() + dt.timedelta(hours=1)
        self.name = tk.StringVar()
        self.program = tk.StringVar()
        self.args = tk.StringVar()
        self.start_in = tk.StringVar()
        self.when = tk.StringVar(value=dict(se.WHENS)["daily"])
        self.time = tk.StringVar(value=soon.strftime("%H:%M"))
        self.date = tk.StringVar(value=soon.date().isoformat())
        self.every = tk.StringVar(value="30")
        self.unit = tk.StringVar(value="minutes")
        self.dom = tk.StringVar(value="1")
        self.days = [tk.BooleanVar(value=i < 5) for i in range(7)]
        self.highest = tk.BooleanVar(value=False)
        self.catch_up = tk.BooleanVar(value=True)
        self.wake = tk.BooleanVar(value=False)
        body = tk.Frame(self)
        body.pack(fill="both", expand=True, padx=14, pady=12)
        self.templates = se.templates()
        self.template = tk.StringVar(value=BLANK_TEMPLATE)
        tk.Label(body, text="Start from a template").pack(anchor="w")
        self.template_box = ttk.Combobox(body, textvariable=self.template, state="readonly", width=58,
                                         values=[BLANK_TEMPLATE] + [t["name"] for t in self.templates])
        self.template_box.pack(anchor="w", pady=(2, 0))
        self.template_box.bind("<<ComboboxSelected>>", lambda e: self.template_changed())
        self.template_note = tk.Label(body, text="", anchor="w", justify="left", wraplength=480, fg="#888888")
        self.template_note.pack(fill="x", pady=(2, 8))
        g = tk.Frame(body)
        g.pack(fill="x")
        tk.Label(g, text="Name").grid(row=0, column=0, sticky="w", pady=3)
        self.name_entry = tk.Entry(g, textvariable=self.name, width=40)
        self.name_entry.grid(row=0, column=1, columnspan=2, sticky="we", padx=8)
        tk.Label(g, text="Program or script").grid(row=1, column=0, sticky="w", pady=3)
        tk.Entry(g, textvariable=self.program, width=40).grid(row=1, column=1, sticky="we", padx=8)
        tk.Button(g, text="Browse...", command=self.browse).grid(row=1, column=2)
        tk.Label(g, text="Extra options (optional)").grid(row=2, column=0, sticky="w", pady=3)
        tk.Entry(g, textvariable=self.args, width=40).grid(row=2, column=1, columnspan=2, sticky="we", padx=8)
        tk.Label(g, text="Start in folder (optional)").grid(row=3, column=0, sticky="w", pady=3)
        tk.Entry(g, textvariable=self.start_in, width=40).grid(row=3, column=1, columnspan=2, sticky="we", padx=8)
        tk.Label(g, text="Run it").grid(row=4, column=0, sticky="w", pady=(10, 3))
        self.when_box = ttk.Combobox(g, textvariable=self.when, state="readonly", width=44, values=[n for _w, n in se.WHENS])
        self.when_box.grid(row=4, column=1, columnspan=2, sticky="w", padx=8, pady=(10, 3))
        self.when_box.bind("<<ComboboxSelected>>", lambda e: self.when_changed())
        self.opts = tk.Frame(body)
        self.opts.pack(fill="x", pady=(4, 0))
        self.time_row = tk.Frame(self.opts)
        tk.Label(self.time_row, text="At (24 hour time)").pack(side="left")
        tk.Entry(self.time_row, textvariable=self.time, width=7).pack(side="left", padx=8)
        self.date_row = tk.Frame(self.opts)
        tk.Label(self.date_row, text="On (year-month-day)").pack(side="left")
        tk.Entry(self.date_row, textvariable=self.date, width=12).pack(side="left", padx=8)
        self.week_row = tk.Frame(self.opts)
        for i, name in enumerate(se.DAYS):
            tk.Checkbutton(self.week_row, text=name[:3], variable=self.days[i]).pack(side="left")
        self.month_row = tk.Frame(self.opts)
        tk.Label(self.month_row, text="On day of the month").pack(side="left")
        tk.Spinbox(self.month_row, from_=1, to=31, textvariable=self.dom, width=4).pack(side="left", padx=8)
        self.repeat_row = tk.Frame(self.opts)
        tk.Label(self.repeat_row, text="Every").pack(side="left")
        tk.Entry(self.repeat_row, textvariable=self.every, width=6).pack(side="left", padx=6)
        ttk.Combobox(self.repeat_row, textvariable=self.unit, state="readonly", width=8, values=["minutes", "hours", "days"]).pack(side="left")
        tk.Label(self.repeat_row, text="starting at the time above").pack(side="left", padx=6)
        tk.Checkbutton(body, text="Catch up: run it as soon as possible if the computer was off at that time", variable=self.catch_up).pack(anchor="w", pady=(8, 0))
        tk.Checkbutton(body, text="Wake the computer to run it", variable=self.wake).pack(anchor="w")
        tk.Checkbutton(body, text="Run with the highest rights (Windows asks for administrator permission)", variable=self.highest).pack(anchor="w")
        self.message = tk.Label(body, text="", anchor="w", justify="left", wraplength=480, fg="#d9534f")
        self.message.pack(fill="x", pady=(8, 0))
        row = tk.Frame(body)
        row.pack(fill="x", pady=(8, 0))
        self.ok_btn = tk.Button(row, text="Make the task", font=("Segoe UI", 10, "bold"), command=self.submit)
        self.ok_btn.pack(side="left")
        tk.Button(row, text="Cancel", command=self.destroy).pack(side="left", padx=8)
        self.when_changed()
        tool._theme(self)
        self.name_entry.focus_set()

    def template_changed(self):
        name = self.template.get()
        for t in self.templates:
            if t["name"] == name:
                self.apply_template(t["id"])
                return
        self.apply_template(None)

    def apply_template(self, tid):
        """Fill the window from a template (or empty it for None)."""
        t = se.template_by_id(tid) if tid else None
        spec = t["spec"] if t else {}
        self.template.set(t["name"] if t else BLANK_TEMPLATE)
        self.template_note.config(text=t["note"] if t else "")
        self.name.set(spec.get("name", ""))
        self.program.set(spec.get("program", ""))
        self.args.set(spec.get("args", ""))
        self.start_in.set(spec.get("start_in", ""))
        self.when.set(dict(se.WHENS)[spec.get("when", "daily")])
        if spec.get("time"):
            self.time.set(spec["time"])
        days = spec.get("days", [0, 1, 2, 3, 4])
        for i, v in enumerate(self.days):
            v.set(i in days)
        self.dom.set(str(spec.get("day_of_month", 1)))
        every = int(spec.get("every", 30))
        if every % 1440 == 0:
            self.every.set(str(every // 1440)); self.unit.set("days")
        elif every % 60 == 0:
            self.every.set(str(every // 60)); self.unit.set("hours")
        else:
            self.every.set(str(every)); self.unit.set("minutes")
        self.highest.set(bool(spec.get("highest", False)))
        self.when_changed()

    def when_id(self):
        names = {n: w for w, n in se.WHENS}
        return names.get(self.when.get(), "daily")

    def when_changed(self):
        w = self.when_id()
        for r in (self.time_row, self.date_row, self.week_row, self.month_row, self.repeat_row):
            r.pack_forget()
        if w in ("once", "daily", "weekly", "monthly", "repeat"):
            self.time_row.pack(anchor="w", pady=2)
        if w == "once":
            self.date_row.pack(anchor="w", pady=2)
        if w == "weekly":
            self.week_row.pack(anchor="w", pady=2)
        if w == "monthly":
            self.month_row.pack(anchor="w", pady=2)
        if w == "repeat":
            self.repeat_row.pack(anchor="w", pady=2)
        if w == "startup":
            self.highest.set(True)

    def browse(self):
        path = type(self.tool).program_picker(self)
        if path:
            path = ntpath.normpath(path.replace("/", "\\"))
            self.program.set(path)
            if not self.name.get().strip():
                self.name.set(ntpath.splitext(ntpath.basename(path))[0])
            if not self.start_in.get().strip():
                self.start_in.set(ntpath.dirname(path))

    def spec(self):
        unit = {"minutes": 1, "hours": 60, "days": 1440}.get(self.unit.get(), 1)
        try:
            every = int(float(self.every.get().replace(",", "."))) * unit
        except ValueError:
            every = ""
        return {"name": self.name.get(), "program": self.program.get(), "args": self.args.get(), "start_in": self.start_in.get(),
                "when": self.when_id(), "time": self.time.get(), "date": self.date.get(),
                "days": [i for i, v in enumerate(self.days) if v.get()], "day_of_month": self.dom.get(), "every": every,
                "highest": bool(self.highest.get()), "catch_up": bool(self.catch_up.get()), "wake": bool(self.wake.get())}

    def submit(self):
        problem = self.tool.create_task(self.spec())
        if problem:
            self.message.config(text=problem)
            return False
        self.destroy()
        return True
