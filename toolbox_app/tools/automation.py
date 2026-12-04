"""Automation Hub: rules of the form "WHEN this happens, DO these things". One place for what Workflow, the Event Scheduler
and Macros each do on their own: pick a trigger (a time, a new file, a USB stick, a program, a hotkey, a Discord message, a Steam
game, a tool finishing a job), then chain actions (move or convert files, play a sound, notify, run a macro, a workflow, a scheduled
task...). "Dry run" shows what would happen without doing anything; the Activity tab remembers every run.
The engine is automation.py; the rules run in the background while Toolbox is open (the launcher's Hub)."""
import copy
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from toolbox_app import automation as au
from toolbox_app import theme
from toolbox_app.core import BaseTool
from toolbox_app.launchswitch import LaunchSwitchRow
from toolbox_app.menu import popup, themed_menu
from toolbox_app.theme import PALETTES
from toolbox_app.tools.workflow import WorkflowTool

SAVE_DELAY_MS = 400
TICK_MS = 400
CATEGORY_ORDER = ("Files", "Pictures", "Safety", "Actions", "Soundboard", "Macros", "Workflow", "Event Scheduler", "Hub")
COMMON_VARS = "{count} {names} {date} {time}"
OFF_TEXT = "Rules only run while Toolbox is open (it can sit in the tray). Close it and they wait."


def when_text(ts):
    try:
        return time.strftime("%d %b %H:%M:%S", time.localtime(float(ts)))
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


class AutomationTool(BaseTool):
    TITLE = "Automation Hub"
    TABS = [("rules", "Rules"), ("activity", "Activity"), ("workflow", "Workflow")]

    # tests replace these
    ask_folder = staticmethod(lambda parent, initial="": filedialog.askdirectory(parent=parent, title="Choose a folder", initialdir=initial or None))
    ask_file = staticmethod(lambda parent: filedialog.askopenfilename(parent=parent, title="Choose a file"))
    ask_files = staticmethod(lambda parent: filedialog.askopenfilenames(parent=parent, title="Choose files"))
    confirm = staticmethod(lambda title, text, parent: messagebox.askyesno(title, text, parent=parent))
    info = staticmethod(lambda title, text, parent: messagebox.showinfo(title, text, parent=parent))

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.pal = None
        self.hub = self._find_hub()
        self.rules = au.load_rules()
        self.cur = None
        self._building = False
        self._save_job = None
        self._tick_job = None
        self._pending_run = None
        self._vars = []
        self._act_index = None
        self.entries = []
        self._build()
        self.hub.listeners.append(self._on_entry)
        self.refresh_list()
        if self.rules:
            self.select_rule(self.rules[0]["id"])
        else:
            self._fill_form()
        self.refresh_activity()
        self._tick_job = self.after(TICK_MS, self._tick)

    # ------------------------------------------------------------------ the hub
    def _find_hub(self):
        host = getattr(self.winfo_toplevel(), "toolbox_launcher", None)
        hub = getattr(host, "automation", None) or au.HUB
        if hub is None:                      # opened without the launcher (tests): a hub of our own that is only run by hand
            hub = au.Hub(None)
        return hub

    def _tick(self):
        self._tick_job = None
        if not self.alive:
            return
        try:
            self.hub.drain()
        except Exception:                    # noqa: BLE001
            from toolbox_app.core import log_error
            log_error()
        self._tick_job = self.after(TICK_MS, self._tick)

    def _on_entry(self, entry):
        """A rule just ran (the hub tells us on the main thread)."""
        if not self.alive:
            return
        for r in self.rules:
            if r["id"] == entry["rule_id"] and not entry.get("noted"):
                r["last"] = {"when": entry["when"], "ok": entry["ok"], "text": entry["problem"] or f"{entry['changes']} change(s)"}
        self.refresh_activity()
        self.refresh_list(keep=True)
        if self._pending_run == entry["rule_id"]:
            self._pending_run = None
            self.show_output(entry["lines"])

    # ------------------------------------------------------------------ layout
    def _theme(self, widget):
        theme.apply_theme_tree(widget, self.pal or PALETTES["dark"])

    def apply_theme_extras(self, pal):
        self.pal = pal
        wf = getattr(self, "workflow", None)
        if wf is not None:
            wf.apply_theme_extras(pal)

    def _build(self):
        self.scroller.pack_forget()                   # the tabs fit by themselves (the Workflow editor has its own scrolling)
        nb = self.nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=2, pady=2)
        self.tab_rules, self.tab_activity = tk.Frame(nb), tk.Frame(nb)
        self.workflow = WorkflowTool(nb, self.on_back)
        self.workflow.top_bar.pack_forget()
        self.workflow.run_when = self.workflow_run_when           # (it is already in the Hub: no need to open the Hub again)
        nb.add(self.tab_rules, text="  Rules  ")
        nb.add(self.tab_activity, text="  Activity  ")
        nb.add(self.workflow, text="  Workflow  ")
        self.register_tabs(nb, [("rules", self.tab_rules), ("activity", self.tab_activity), ("workflow", self.workflow)])
        self._build_rules(self.tab_rules)
        self._build_activity(self.tab_activity)

    def select_tab(self, tab_id):
        frame = self._tab_frames.get(tab_id)
        if frame is not None and self.only_tab in (None, tab_id):
            try:
                self.nb.select(frame)
            except tk.TclError:
                pass

    def workflow_run_when(self):
        """The Workflow tab's "Run when..." button: a new rule that runs this workflow, on the Rules tab."""
        wf = self.workflow.wf
        self.select_tab("rules")
        self.add_rule_with("run_workflow", {"name": wf["name"]}, "Run " + wf["name"])

    def _build_rules(self, tab):
        self.launch_row = LaunchSwitchRow(tab, "Automation Hub")           # the same setting as Settings > Tools > Launch when Toolbox launches
        self.launch_row.pack(fill="x", padx=10, pady=(8, 0))
        bar = tk.Frame(tab)
        bar.pack(fill="x", padx=8, pady=(8, 2))
        tk.Label(bar, text="When something happens, do these things. " + OFF_TEXT, anchor="w", justify="left", wraplength=620,
                 fg="#888888", font=("Segoe UI", 9)).pack(side="left", fill="x", expand=True)
        self.pause_var = tk.BooleanVar(value=self.hub.paused)
        tk.Checkbutton(bar, text="Pause all rules", variable=self.pause_var, command=self.toggle_pause).pack(side="right")
        self.hub_note = tk.Label(tab, text="", anchor="w", justify="left", wraplength=700, fg="#b45309", font=("Segoe UI", 9))
        self.hub_note.pack(fill="x", padx=10)

        main = tk.Frame(tab)
        main.pack(fill="both", expand=True, padx=8, pady=6)
        left = tk.Frame(main)
        left.pack(side="left", fill="y")
        tk.Label(left, text="Your rules", anchor="w", font=("Segoe UI", 10, "bold")).pack(fill="x")
        self.rule_list = tk.Listbox(left, width=26, height=14, exportselection=False, activestyle="none", font=("Segoe UI", 10))
        self.rule_list.pack(fill="y", expand=True)
        self.rule_list.bind("<<ListboxSelect>>", self._picked)
        row = tk.Frame(left)
        row.pack(fill="x", pady=(4, 0))
        tk.Button(row, text="New rule", command=self.new_rule).pack(side="left")
        tk.Button(row, text="Copy", command=self.copy_rule).pack(side="left", padx=4)
        tk.Button(row, text="Delete", command=self.delete_rule).pack(side="left")

        self.editor = tk.Frame(main)
        self.editor.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.empty_note = tk.Label(self.editor, text="No rule yet. Press \"New rule\" to make one.", fg="#888888", anchor="w")
        self.form = tk.Frame(self.editor)

        head = tk.Frame(self.form)
        head.pack(fill="x")
        tk.Label(head, text="Name").pack(side="left")
        self.name_var = tk.StringVar()
        ent = tk.Entry(head, textvariable=self.name_var, font=("Segoe UI", 10))
        ent.pack(side="left", fill="x", expand=True, padx=6, ipady=2)
        self.name_var.trace_add("write", lambda *a: self._name_changed())
        self.on_var = tk.BooleanVar()
        self.on_check = tk.Checkbutton(head, text="Rule is on", variable=self.on_var, command=self._on_toggled)
        self.on_check.pack(side="left")

        tk.Label(self.form, text="WHEN", anchor="w", font=("Segoe UI", 9, "bold"), fg="#888888").pack(fill="x", pady=(10, 0))
        self.trigger_var = tk.StringVar()
        self.trigger_box = ttk.Combobox(self.form, textvariable=self.trigger_var, state="readonly",
                                        values=[au.TRIGGERS[t]["name"] for t in au.TRIGGER_ORDER])
        self.trigger_box.pack(fill="x")
        self.trigger_box.bind("<<ComboboxSelected>>", self._trigger_picked)
        self.trigger_desc = tk.Label(self.form, text="", anchor="w", justify="left", wraplength=560, fg="#888888", font=("Segoe UI", 9))
        self.trigger_desc.pack(fill="x")
        self.trigger_params = tk.Frame(self.form)
        self.trigger_params.pack(fill="x")

        tk.Label(self.form, text="THEN DO (in this order; the files go from one step to the next)", anchor="w",
                 font=("Segoe UI", 9, "bold"), fg="#888888").pack(fill="x", pady=(10, 0))
        arow = tk.Frame(self.form)
        arow.pack(fill="x")
        self.action_list = tk.Listbox(arow, height=5, exportselection=False, activestyle="none", font=("Segoe UI", 10))
        self.action_list.pack(side="left", fill="x", expand=True)
        self.action_list.bind("<<ListboxSelect>>", self._action_picked)
        col = tk.Frame(arow)
        col.pack(side="left", padx=(6, 0))
        self.add_btn = tk.Button(col, text="Add step ▾", command=self.add_menu)
        self.add_btn.pack(fill="x")
        tk.Button(col, text="Remove", command=self.remove_action).pack(fill="x", pady=2)
        tk.Button(col, text="▲", command=lambda: self.move_action(-1)).pack(side="left")
        tk.Button(col, text="▼", command=lambda: self.move_action(1)).pack(side="left", padx=2)
        self.action_desc = tk.Label(self.form, text="", anchor="w", justify="left", wraplength=560, fg="#888888", font=("Segoe UI", 9))
        self.action_desc.pack(fill="x")
        self.action_params = tk.Frame(self.form)
        self.action_params.pack(fill="x")

        self.problem_label = tk.Label(self.form, text="", anchor="w", justify="left", wraplength=560, fg="#dc2626", font=("Segoe UI", 9))
        self.problem_label.pack(fill="x", pady=(8, 0))
        btns = tk.Frame(self.form)
        btns.pack(fill="x", pady=(4, 0))
        self.dry_btn = tk.Button(btns, text="Dry run (change nothing)", command=self.dry_run)
        self.dry_btn.pack(side="left")
        self.run_btn = tk.Button(btns, text="Run now", command=self.run_now)
        self.run_btn.pack(side="left", padx=6)
        self.last_label = tk.Label(btns, text="", anchor="w", fg="#888888", font=("Segoe UI", 9))
        self.last_label.pack(side="left", padx=6)
        self.output = tk.Text(self.form, height=8, wrap="word", font=("Consolas", 9), state="disabled")
        self.output.pack(fill="both", expand=True, pady=(4, 0))

    def _build_activity(self, tab):
        top = tk.Frame(tab)
        top.pack(fill="x", padx=8, pady=(8, 2))
        tk.Label(top, text="Every time a rule ran (newest first).", anchor="w", fg="#888888").pack(side="left")
        tk.Button(top, text="Clear the list", command=self.clear_activity).pack(side="right")
        cols = (("when", "When", 120), ("rule", "Rule", 170), ("trigger", "Started by", 120), ("result", "Result", 300))
        self.act_tree = ttk.Treeview(tab, columns=[c[0] for c in cols], show="headings", height=9, selectmode="browse")
        for key, label, width in cols:
            self.act_tree.heading(key, text=label)
            self.act_tree.column(key, width=width, anchor="w")
        self.act_tree.pack(fill="both", expand=True, padx=8)
        self.act_tree.bind("<<TreeviewSelect>>", self._activity_picked)
        self.act_text = tk.Text(tab, height=8, wrap="word", font=("Consolas", 9), state="disabled")
        self.act_text.pack(fill="both", expand=True, padx=8, pady=8)

    # ------------------------------------------------------------------ the list of rules
    def refresh_list(self, select=None, keep=False):
        cur_id = select or (self.cur["id"] if self.cur else None)
        self.rule_list.delete(0, "end")
        for r in self.rules:
            self.rule_list.insert("end", ("● " if r["enabled"] else "○ ") + r["name"])
        if cur_id:
            for i, r in enumerate(self.rules):
                if r["id"] == cur_id:
                    self.rule_list.selection_set(i)
                    self.rule_list.see(i)
        self._show_hub_note()

    def _show_hub_note(self):
        bits = []
        if self.hub.paused:
            bits.append("All rules are paused.")
        prob = getattr(self.hub.hotkeys, "problem", "")
        if prob and any(r["enabled"] and r["trigger"]["type"] == "hotkey" for r in self.rules):
            bits.append(prob)
        self.hub_note.config(text=" ".join(bits))

    def _picked(self, event=None):
        sel = self.rule_list.curselection()
        if sel and sel[0] < len(self.rules) and self.rules[sel[0]] is not self.cur:
            self.flush_save()
            self.select_rule(self.rules[sel[0]]["id"])

    def toggle_pause(self):
        self.hub.paused = bool(self.pause_var.get())
        self._show_hub_note()

    # ------------------------------------------------------------------ editing a rule
    def select_rule(self, rid):
        self.cur = next((r for r in self.rules if r["id"] == rid), None)
        self._act_index = None
        self.refresh_list(select=rid)
        self._fill_form()

    def _fill_form(self):
        self._building = True
        try:
            self.empty_note.pack_forget()
            self.form.pack_forget()
            if self.cur is None:
                self.empty_note.pack(fill="x", pady=20)
                return
            self.form.pack(fill="both", expand=True)
            r = self.cur
            self.name_var.set(r["name"])
            self.on_var.set(bool(r["enabled"]))
            spec = au.TRIGGERS.get(r["trigger"]["type"])
            self.trigger_var.set(spec["name"] if spec else r["trigger"]["type"] + " (not known)")
            self._fill_trigger()
            self._fill_actions()
            self.last_label.config(text=self._last_text())
            self.show_output([])
            self.refresh_problems()
        finally:
            self._building = False

    def _last_text(self):
        last = (self.cur or {}).get("last")
        if not last:
            return "Has not run yet."
        return f"Last run {when_text(last.get('when'))}: {'ok' if last.get('ok') else 'problem'} - {last.get('text', '')}"

    def _fill_trigger(self):
        for w in self.trigger_params.winfo_children():
            w.destroy()
        t = self.cur["trigger"]
        spec = au.TRIGGERS.get(t["type"])
        if spec is None:
            self.trigger_desc.config(text="This version does not know that trigger, so the rule cannot run.")
            return
        extra = []
        try:
            extra = sorted((spec["sample"](t["params"]) or {}).get("vars", {}))
        except Exception:                                        # noqa: BLE001
            pass
        words = " ".join("{" + v + "}" for v in extra if v not in ("folder", "clock")) + " " + COMMON_VARS
        self.trigger_desc.config(text=spec["desc"] + "\nYou can use these words in texts and folder names of the steps: " + words.strip())
        self._build_params(self.trigger_params, spec["params"], t["params"], self._params_changed)

    def _fill_actions(self):
        self.action_list.delete(0, "end")
        for i, a in enumerate(self.cur["actions"], 1):
            spec = au.ACTIONS.get(a["type"])
            self.action_list.insert("end", f"{i}. " + (spec["name"] if spec else a["type"] + " (not known)"))
        if self.cur["actions"]:
            idx = self._act_index if self._act_index is not None and self._act_index < len(self.cur["actions"]) else 0
            self.action_list.selection_set(idx)
            self._act_index = idx
        else:
            self._act_index = None
        self._fill_action_form()

    def _fill_action_form(self):
        for w in self.action_params.winfo_children():
            w.destroy()
        self.action_desc.config(text="")
        if self._act_index is None or self.cur is None:
            return
        a = self.cur["actions"][self._act_index]
        spec = au.ACTIONS.get(a["type"])
        if spec is None:
            self.action_desc.config(text="This version does not know that step, so the rule cannot run.")
            return
        self.action_desc.config(text=spec["desc"])
        self._build_params(self.action_params, spec["params"], a["params"], self._params_changed)

    def _action_picked(self, event=None):
        sel = self.action_list.curselection()
        if sel and self.cur and sel[0] < len(self.cur["actions"]):
            self._act_index = sel[0]
            self._fill_action_form()

    def _trigger_picked(self, event=None):
        if self._building or not self.cur:
            return
        tid = next((t for t in au.TRIGGER_ORDER if au.TRIGGERS[t]["name"] == self.trigger_var.get()), None)
        if tid is None or tid == self.cur["trigger"]["type"]:
            return
        self.cur["trigger"] = {"type": tid, "params": au.default_params(au.TRIGGERS[tid]["params"])}
        self._building = True
        try:
            self._fill_trigger()
        finally:
            self._building = False
        self._changed()

    def _name_changed(self):
        if self._building or not self.cur:
            return
        self.cur["name"] = au.clean_text(self.name_var.get(), 60) or "New rule"
        self._changed()
        self.refresh_list(keep=True)

    def _on_toggled(self):
        if self._building or not self.cur:
            return
        want = bool(self.on_var.get())
        if want:
            bad = au.problems(self.cur)
            if bad:
                self.on_var.set(False)
                self.info("Automation Hub", "This rule cannot be switched on yet:\n\n" + "\n".join(bad[:4]), self)
                return
        self.cur["enabled"] = want
        self._changed()
        self.refresh_list(keep=True)

    def _params_changed(self):
        if self._building:
            return
        self._changed()

    def _changed(self):
        self.refresh_problems()
        if self.cur and self.cur["enabled"] and au.problems(self.cur):     # a rule that got a hole switches itself off
            self.cur["enabled"] = False
            self._building = True
            self.on_var.set(False)
            self._building = False
            self.refresh_list(keep=True)
        self.save_soon()

    def refresh_problems(self):
        bad = au.problems(self.cur) if self.cur else []
        self.problem_label.config(text=("Not ready yet: " + " ".join(bad[:3])) if bad else "")

    # ---- the form of parameters (shared by the trigger and the steps)
    def _build_params(self, frame, specs, values, changed):
        for p in specs:
            key, kind = p["key"], p["kind"]
            val = values.get(key, p["default"])
            box = tk.Frame(frame)
            box.pack(fill="x", pady=(4, 0))
            if kind != "bool":
                tk.Label(box, text=p["label"], anchor="w", font=("Segoe UI", 9)).pack(fill="x")

            def put(v, key=key):
                if values.get(key) != v:
                    values[key] = v
                    changed()
            if kind in ("text", "number"):
                var = tk.StringVar(value="" if val is None else str(val))
                e = tk.Entry(box, textvariable=var, font=("Segoe UI", 10))
                e.pack(fill="x", ipady=2)
                var.trace_add("write", lambda *a, var=var, put=put, kind=kind: put(self._number(var.get()) if kind == "number" else var.get()))
            elif kind == "bool":
                var = tk.BooleanVar(value=bool(val))
                tk.Checkbutton(box, text=p["label"], variable=var, anchor="w", command=lambda var=var, put=put: put(bool(var.get()))).pack(fill="x")
            elif kind == "choice":
                var = tk.StringVar(value=str(val))
                cb = ttk.Combobox(box, textvariable=var, values=p["options"], state="readonly")
                cb.pack(fill="x")
                cb.bind("<<ComboboxSelected>>", lambda e, var=var, put=put: put(var.get()))
            elif kind in ("folder", "file"):
                var = tk.StringVar(value="" if val is None else str(val))
                row = tk.Frame(box)
                row.pack(fill="x")
                tk.Entry(row, textvariable=var, font=("Segoe UI", 10)).pack(side="left", fill="x", expand=True, ipady=2)
                var.trace_add("write", lambda *a, var=var, put=put: put(var.get()))

                def browse(var=var, kind=kind):
                    got = self.ask_folder(self, var.get()) if kind == "folder" else self.ask_file(self)
                    if got:
                        var.set(got)
                tk.Button(row, text="…", width=3, command=browse).pack(side="left", padx=(4, 0))
            elif kind == "files":
                files = list(val or [])
                lab = tk.Label(box, text=f"{len(files)} file(s) chosen" if files else "No files chosen yet", anchor="w", fg="#666666")
                lab.pack(fill="x")

                def choose(lab=lab, put=put):
                    got = self.ask_files(self)
                    if got:
                        put(list(got))
                        lab.config(text=f"{len(got)} file(s) chosen")
                tk.Button(box, text="Choose files...", command=choose).pack(anchor="w")
            if p.get("hint"):
                tk.Label(box, text=p["hint"], anchor="w", justify="left", wraplength=540, fg="#888888", font=("Segoe UI", 8)).pack(fill="x")
        self._theme(frame)

    @staticmethod
    def _number(text):
        t = str(text).strip().replace(",", ".")
        try:
            v = float(t)
        except ValueError:
            return t
        return int(v) if v == int(v) else v

    # ---- steps
    def add_menu(self):
        if not self.cur:
            return
        menu = themed_menu(self, self.pal or PALETTES["dark"])
        cats = {}
        for aid in au.ACTION_ORDER:
            cats.setdefault(au.ACTIONS[aid]["cat"], []).append(aid)
        for cat in sorted(cats, key=lambda c: (CATEGORY_ORDER.index(c) if c in CATEGORY_ORDER else 99, c)):
            sub = themed_menu(menu, self.pal or PALETTES["dark"])
            for aid in cats[cat]:
                sub.add_command(label=au.ACTIONS[aid]["name"], command=lambda a=aid: self.add_action(a))
            menu.add_cascade(label=cat, menu=sub)
        self.add_menu_widget = menu
        popup(menu, self.add_btn.winfo_rootx(), self.add_btn.winfo_rooty() + self.add_btn.winfo_height())

    def add_action(self, aid, params=None):
        if not self.cur or aid not in au.ACTIONS or len(self.cur["actions"]) >= au.MAX_ACTIONS:
            return False
        spec = au.ACTIONS[aid]
        p = au.default_params(spec["params"])
        p.update(params or {})
        self.cur["actions"].append({"type": aid, "params": p})
        self._act_index = len(self.cur["actions"]) - 1
        self._building = True
        try:
            self._fill_actions()
        finally:
            self._building = False
        self._changed()
        return True

    def remove_action(self):
        if not self.cur or self._act_index is None:
            return
        del self.cur["actions"][self._act_index]
        self._building = True
        try:
            self._fill_actions()
        finally:
            self._building = False
        self._changed()

    def move_action(self, step):
        i = self._act_index
        if not self.cur or i is None or not 0 <= i + step < len(self.cur["actions"]):
            return
        acts = self.cur["actions"]
        acts[i], acts[i + step] = acts[i + step], acts[i]
        self._act_index = i + step
        self._building = True
        try:
            self._fill_actions()
        finally:
            self._building = False
        self._changed()

    # ---- rules
    def new_rule(self, trigger="manual", actions=(), name="New rule"):
        self.flush_save()
        r = au.new_rule(au.unique_name(name, [x["name"] for x in self.rules]), trigger, actions)
        if len(self.rules) >= au.MAX_RULES:
            self.info("Automation Hub", f"That is the most rules ({au.MAX_RULES}). Delete one first.", self)
            return None
        self.rules.append(r)
        self.save_now()
        self.select_rule(r["id"])
        return r

    def add_rule_with(self, action_id, params=None, name=""):
        """Another tool's "Run when..." button: a new rule that already has that step (pick the trigger, switch it on)."""
        spec = au.ACTIONS.get(action_id)
        r = self.new_rule("manual", [], name or (spec["name"] if spec else "New rule"))
        if r is not None and spec is not None:
            self.add_action(action_id, params)
            self.save_now()
        return r

    def copy_rule(self):
        if not self.cur:
            return
        self.flush_save()
        r = copy.deepcopy(self.cur)
        r["id"] = au.new_id()
        r["name"] = au.unique_name(self.cur["name"] + " copy", [x["name"] for x in self.rules])
        r["enabled"], r["last"] = False, None
        self.rules.append(au.clean_rule(r))
        self.save_now()
        self.select_rule(self.rules[-1]["id"])

    def delete_rule(self):
        if not self.cur:
            return
        if not self.confirm("Delete rule", f"Delete the rule \"{self.cur['name']}\"? Its steps are lost (your files are not touched).", self):
            return
        self.rules = [r for r in self.rules if r["id"] != self.cur["id"]]
        self.cur = None
        self.save_now()
        self.refresh_list()
        if self.rules:
            self.select_rule(self.rules[0]["id"])
        else:
            self._fill_form()

    # ---- saving
    def save_soon(self):
        if self._save_job is not None:
            try:
                self.after_cancel(self._save_job)
            except tk.TclError:
                pass
        self._save_job = self.after(SAVE_DELAY_MS, self.save_now)

    def save_now(self):
        if self._save_job is not None:
            try:
                self.after_cancel(self._save_job)
            except tk.TclError:
                pass
            self._save_job = None
        keep = {r["id"]: r.get("last") for r in au.load_rules()}              # (the hub may have noted a run since)
        for r in self.rules:
            if keep.get(r["id"]) and (not r.get("last") or keep[r["id"]].get("when", 0) > r["last"].get("when", 0)):
                r["last"] = keep[r["id"]]
        au.save_rules(self.rules)
        self.hub.reload()

    def flush_save(self):
        if self._save_job is not None:
            self.save_now()

    # ------------------------------------------------------------------ trying a rule
    def show_output(self, lines):
        self.output.config(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("end", "\n".join(lines))
        self.output.config(state="disabled")

    def dry_run(self):
        if not self.cur:
            return
        self.flush_save()
        rule = copy.deepcopy(self.cur)
        self.dry_btn.config(state="disabled")
        self.show_output(["Looking..."])

        def done(res, err):
            self.dry_btn.config(state="normal")
            self.show_output(res["lines"] if res else [f"Problem: {err}"])
        self.background(lambda: au.preview(rule), done)

    def run_now(self):
        if not self.cur:
            return
        self.flush_save()
        bad = au.problems(self.cur)
        if bad:
            self.info("Automation Hub", "This rule is not ready:\n\n" + "\n".join(bad[:4]), self)
            return
        ev = au.sample_event(self.cur)
        files = ev.get("files") or []
        text = f"Run \"{self.cur['name']}\" once now?"
        if files:
            text += "\n\nIt will work on these files:\n" + "\n".join("  " + str(f) for f in files[:5])
        text += "\n\nTip: Dry run shows what would happen first."
        if not self.confirm("Run now", text, self):
            return
        self._pending_run = self.cur["id"]
        self.show_output(["Running..."])
        self.hub.run_now(copy.deepcopy(self.cur), dict(ev, manual=True))

    # ------------------------------------------------------------------ the activity tab
    def refresh_activity(self):
        self.entries = list(reversed(au.load_log()))
        self.act_tree.delete(*self.act_tree.get_children())
        for i, e in enumerate(self.entries):
            result = "Worked" if e.get("ok") else ("Problem: " + str(e.get("problem", ""))[:80])
            if e.get("ok"):
                result += f" ({e.get('changes', 0)} change{'s' if e.get('changes', 0) != 1 else ''})"
            self.act_tree.insert("", "end", iid=str(i), values=(when_text(e.get("when")), e.get("rule", ""), self._trigger_name(e.get("trigger")), result))

    @staticmethod
    def _trigger_name(tid):
        spec = au.TRIGGERS.get(tid)
        return spec["name"] if spec else str(tid or "")

    def _activity_picked(self, event=None):
        sel = self.act_tree.selection()
        lines = self.entries[int(sel[0])]["lines"] if sel and int(sel[0]) < len(self.entries) else []
        self.act_text.config(state="normal")
        self.act_text.delete("1.0", "end")
        self.act_text.insert("end", "\n".join(str(x) for x in lines))
        self.act_text.config(state="disabled")

    def clear_activity(self):
        if not self.entries or not self.confirm("Clear the list", "Clear the list of runs? Your rules stay.", self):
            return
        au.clear_log()
        self.refresh_activity()
        self._activity_picked()

    # ------------------------------------------------------------------ closing
    def is_working(self):
        return self.workflow.is_working() or super().is_working()

    def stop_work(self):
        self.workflow.stop_work()
        super().stop_work()

    def go_back(self):
        self.flush_save()
        self.workflow.flush_save()
        if not self.keep_alive:
            self.workflow.stop_work()
        super().go_back()

    def destroy(self):
        self.flush_save()
        try:
            self.hub.listeners.remove(self._on_entry)
        except ValueError:
            pass
        if self._tick_job is not None:
            try:
                self.after_cancel(self._tick_job)
            except tk.TclError:
                pass
        super().destroy()
