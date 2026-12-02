"""The "Macros" tab of the Auto Key Presser: record what you do (or build it step by step), save it under a name,
and play it back with a hotkey."""
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from toolbox_app import macros as mc
from toolbox_app.core import bind_delete, load_config, save_config
from toolbox_app.menu import ask_name, popup, themed_menu
from toolbox_app.theme import PALETTES, apply_theme_tree

CONFIG_KEY = "macros"
DEFAULT_PLAY = {"id": "key:f8", "label": "F8"}
DEFAULT_REC = {"id": "key:f9", "label": "F9"}
ADD_CHOICES = [("Press a key", "key", "tap"), ("Hold a key down", "key", "down"), ("Let go of a key", "key", "up"),
               ("Type some text", "text", None), ("Click the mouse", "click", None), ("Move the mouse", "move", None),
               ("Scroll the wheel", "scroll", None), ("Wait", "wait", None)]
PROGRESS_EVERY = 0.08                  # seconds between "which step is it on" updates while playing


class MacroPanel(tk.Frame):
    # the Auto Clicker's "Click recorder" tab is this same panel with other words and fewer kinds of steps
    CONFIG_KEY = CONFIG_KEY
    NOUN = "macro"
    NOUN_TITLE = "Macro"
    LIST_TITLE = "Your macros"
    HUB_RUN = True                 # the Automation Hub can run macros (not the Click recorder's recordings)
    INTRO = ("A macro is a list of steps: key presses, clicks, text and pauses. Record one by doing it "
             "yourself, or add steps by hand, then play it with its hotkey - once, a number of times, "
             "or until you stop it.")
    ADD_CHOICES = ADD_CHOICES
    RECORD_KEYS = True                 # False: only mouse clicks are recorded
    RECORD_SCROLL = True

    def __init__(self, parent, tool):
        super().__init__(parent)
        from toolbox_app.tools import autoinput as ai          # (imported here: autoinput imports this file)
        self.ai, self.tool = ai, tool
        saved = load_config().get(self.CONFIG_KEY)
        saved = saved if isinstance(saved, dict) else {}
        self.items = [m for m in (mc.clean_macro(x) for x in (saved.get("items") or [])) if m]
        if not self.items:
            self.items = [{"name": f"{self.NOUN_TITLE} 1", "steps": []}]
        self.sel = min(max(int(saved.get("selected", 0) or 0), 0), len(self.items) - 1)
        opts = saved.get("options") if isinstance(saved.get("options"), dict) else {}
        self.play_key = self._key_cfg(opts.get("play"), DEFAULT_PLAY)
        self.rec_key = self._key_cfg(opts.get("record"), DEFAULT_REC)
        self.capture = None                  # None, "play", "rec" or "step": what the next key press is for
        self._cap_cb = None
        self._down = set()
        self.recording = False
        self.rec_events = []
        self._rec_down = set()
        self._rec_t0 = 0.0
        self.playing = False
        self.stop_event = threading.Event()
        self.worker = None
        self.listener = None
        self.mouse_listener = None
        self._progress_at = 0.0
        self._dead = False
        self._build(opts)
        self.refresh_list()
        if ai.keyboard is None:
            self.set_status("The 'pynput' library is missing, so recording and playing don't work here.")
            for w in (self.rec_btn, self.play_btn):
                w.config(state="disabled")
        else:
            self._start_listener()

    # ------------------------------------------------------------------ small helpers
    @staticmethod
    def _key_cfg(value, default):
        if isinstance(value, dict) and value.get("id") and value.get("label"):
            return {"id": str(value["id"]), "label": str(value["label"])}
        return dict(default)

    @property
    def macro(self):
        return self.items[self.sel]

    def tool_hotkeys(self):
        """Keys the rest of the tool already uses (so a hotkey here can't clash with them)."""
        return {self.tool.cfg["hotkey"]["id"], self.tool.cfg["key"]["id"]}

    def extra_options(self):
        """More settings a subclass wants saved next to the usual ones."""
        return {}

    def check_extra(self):
        """A message when a subclass's own settings are not usable (None when they are)."""
        return None

    def prepare_steps(self, steps):
        """The steps as they will be played (the click recorder can replace the recorded pauses)."""
        return steps

    def hotkey_ids(self):
        return {self.play_key["id"], self.rec_key["id"]}

    def set_status(self, text):
        try:
            self.status.config(text=text)
        except tk.TclError:
            pass

    def post(self, *msg):
        self.tool.post(*msg)

    # ------------------------------------------------------------------ building the tab
    def _build(self, opts):
        tk.Label(self, anchor="w", justify="left", fg="#666666", wraplength=740,
                 text=self.INTRO).pack(fill="x", padx=12, pady=(8, 0))
        main = tk.Frame(self)
        main.pack(fill="both", expand=True, padx=10, pady=(8, 0))

        left = tk.LabelFrame(main, text=self.LIST_TITLE)
        left.pack(side="left", fill="y")
        self.listbox = tk.Listbox(left, width=22, height=10, exportselection=False, activestyle="none")
        self.listbox.pack(fill="both", expand=True, padx=8, pady=(8, 4))
        self.listbox.bind("<<ListboxSelect>>", self._picked)
        bind_delete(self.listbox, self.delete_macro)
        row = tk.Frame(left)
        row.pack(fill="x", padx=8, pady=(0, 8))
        for text, cmd in (("New", self.new_macro), ("Rename", self.rename_macro), ("Copy", self.copy_macro),
                          ("Delete", self.delete_macro)):
            tk.Button(row, text=text, command=cmd, padx=6).pack(side="left", padx=(0, 3))
        self.list_buttons = row

        right = tk.LabelFrame(main, text="Steps")
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        tbl = tk.Frame(right)
        tbl.pack(fill="both", expand=True, padx=8, pady=(8, 4))
        self.tree = ttk.Treeview(tbl, columns=("n", "action", "detail"), show="headings", height=9,
                                 selectmode="browse")
        for col, text, width in (("n", "#", 40), ("action", "Action", 150), ("detail", "Details", 260)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="w", stretch=(col == "detail"))
        sb = ttk.Scrollbar(tbl, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.edit_step())
        self.tree.bind("<Delete>", lambda e: self.delete_step())

        brow = tk.Frame(right)
        brow.pack(fill="x", padx=8, pady=(0, 8))
        self.rec_btn = tk.Button(brow, text="Record", font=("Segoe UI", 10, "bold"), padx=10,
                                 command=self.toggle_record)
        self.rec_btn.pack(side="left")
        self.add_btn = tk.Menubutton(brow, text="Add step ▾", relief="raised", padx=8, pady=3)
        self.add_menu = tk.Menu(self.add_btn, tearoff=False)
        for label, kind, mode in self.ADD_CHOICES:
            self.add_menu.add_command(label=label, command=lambda k=kind, m=mode: self.add_step(k, m))
        self.add_btn.config(menu=self.add_menu)
        self.add_btn.pack(side="left", padx=(6, 0))
        self.step_buttons = []
        for text, cmd in (("Edit", self.edit_step), ("Delete", self.delete_step),
                          ("↑", lambda: self.move_step(-1)), ("↓", lambda: self.move_step(1)),
                          ("Clear all", self.clear_steps)):
            b = tk.Button(brow, text=text, command=cmd, padx=6)
            b.pack(side="left", padx=(6, 0))
            self.step_buttons.append(b)

        box = tk.LabelFrame(self, text="Playing")
        box.pack(fill="x", padx=10, pady=(8, 0))
        g = tk.Frame(box)
        g.pack(fill="x", padx=10, pady=10)
        tk.Label(g, text="Play / stop hotkey:").grid(row=0, column=0, sticky="w")
        self.play_key_btn = tk.Button(g, width=24, command=lambda: self.begin_capture("play"))
        self.play_key_btn.grid(row=0, column=1, padx=(8, 18), sticky="w")
        tk.Label(g, text="Record hotkey:").grid(row=0, column=2, sticky="w")
        self.rec_key_btn = tk.Button(g, width=24, command=lambda: self.begin_capture("rec"))
        self.rec_key_btn.grid(row=0, column=3, padx=(8, 0), sticky="w")

        self.repeat_var = tk.StringVar(value=str(opts.get("repeat", "1")))
        self.pause_var = tk.StringVar(value=str(opts.get("pause", "0")))
        self.speed_var = tk.StringVar(value=str(opts.get("speed", "100")))
        self.delay_var = tk.StringVar(value=str(opts.get("delay", "0")))
        fields = (("Repeat:", self.repeat_var, "times   (0 = until you stop it)"),
                  ("Pause between repeats:", self.pause_var, "milliseconds"),
                  ("Speed:", self.speed_var, "%   (200 = twice as fast, 50 = half speed)"),
                  ("Start delay:", self.delay_var, "seconds   (time to switch to your game/window)"))
        self.option_entries = []
        for i, (label, var, hint) in enumerate(fields):
            tk.Label(g, text=label).grid(row=1 + i, column=0, sticky="w", pady=(8, 0))
            e = tk.Entry(g, textvariable=var, width=8, font=("Segoe UI", 11))
            e.grid(row=1 + i, column=1, sticky="w", padx=(8, 0), pady=(8, 0), ipady=2)
            tk.Label(g, text=hint, fg="#666666").grid(row=1 + i, column=2, columnspan=2, sticky="w", padx=(10, 0),
                                                      pady=(8, 0))
            self.option_entries.append(e)

        prow = tk.Frame(box)
        prow.pack(fill="x", padx=10, pady=(0, 10))
        self.play_btn = tk.Button(prow, text=f"Play {self.NOUN}", width=14, font=("Segoe UI", 11, "bold"),
                                  command=self.toggle_play)
        self.play_btn.pack(side="left")
        self.play_state = tk.Label(prow, text="Stopped", font=("Segoe UI", 12, "bold"))
        self.play_state.pack(side="left", padx=(16, 0))
        self.round_lbl = tk.Label(prow, text="", fg="#666666")
        self.round_lbl.pack(side="left", padx=(12, 0))
        if self.HUB_RUN:
            self.when_btn = tk.Button(prow, text="Run when...", command=self.run_when)
            self.when_btn.pack(side="right")
        self.status = tk.Label(self, text="", anchor="w", justify="left", wraplength=740, fg="#444444")
        self.status.pack(fill="x", padx=12, pady=(8, 10))
        self.update_key_buttons()

    def _theme(self, widget):
        apply_theme_tree(widget, getattr(self.tool, "pal", None) or PALETTES["dark"])

    def open_add_menu(self):
        if self._busy_check():
            return
        menu = themed_menu(self, getattr(self.tool, "pal", None) or PALETTES["dark"])
        for label, kind, mode in self.ADD_CHOICES:
            menu.add_command(label=label, command=lambda k=kind, m=mode: self.add_step(k, m))
        popup(menu, self.add_btn.winfo_rootx(), self.add_btn.winfo_rooty() + self.add_btn.winfo_height())

    def update_key_buttons(self):
        for btn, key, which in ((self.play_key_btn, self.play_key, "play"), (self.rec_key_btn, self.rec_key, "rec")):
            btn.config(text="Press any key...  (click to cancel)" if self.capture == which
                       else f"{key['label']}   (click to change)")

    # ------------------------------------------------------------------ the macro list
    def refresh_list(self):
        self.listbox.delete(0, "end")
        for m in self.items:
            self.listbox.insert("end", m["name"])
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(self.sel)
        self.listbox.see(self.sel)
        self.refresh_steps()

    def refresh_steps(self, keep=None):
        self.tree.delete(*self.tree.get_children())
        for i, step in enumerate(self.macro["steps"]):
            action, detail = mc.describe(step)
            self.tree.insert("", "end", iid=str(i), values=(i + 1, action, detail))
        if keep is not None and self.macro["steps"]:
            keep = max(0, min(keep, len(self.macro["steps"]) - 1))
            self.tree.selection_set(str(keep))
            self.tree.see(str(keep))
        n = len(self.macro["steps"])
        self.tree.heading("detail", text="Details" + (f"   ({n} steps)" if n else ""))

    def _picked(self, event=None):
        sel = self.listbox.curselection()
        if not sel or self.recording or self.playing:
            self.listbox.selection_clear(0, "end")
            self.listbox.selection_set(self.sel)
            return
        self.sel = sel[0]
        self.refresh_steps()
        self.save()

    def _busy_check(self):
        if self.recording or self.playing:
            self.set_status("Stop recording / playing first.")
            return True
        return False

    def new_macro(self):
        if self._busy_check():
            return
        name = ask_name(self, f"New {self.NOUN}", f"Name of the new {self.NOUN}:",
                        mc.unique_name(self.NOUN_TITLE, {m["name"] for m in self.items}), self._theme,
                        hint="Up to 60 characters.", max_chars=60)
        if not name or not name.strip():
            return
        self.items.append({"name": mc.unique_name(name, {m["name"] for m in self.items}), "steps": []})
        self.sel = len(self.items) - 1
        self.refresh_list()
        self.save()

    def rename_macro(self):
        if self._busy_check():
            return
        name = ask_name(self, f"Rename {self.NOUN}", "New name:", self.macro["name"], self._theme, hint="Up to 60 characters.", max_chars=60)
        if not name or not name.strip():
            return
        taken = {m["name"] for i, m in enumerate(self.items) if i != self.sel}
        self.macro["name"] = mc.unique_name(name, taken)
        self.refresh_list()
        self.save()

    def copy_macro(self):
        if self._busy_check():
            return
        taken = {m["name"] for m in self.items}
        self.items.append({"name": mc.unique_name(self.macro["name"] + " copy", taken),
                           "steps": [dict(s) for s in self.macro["steps"]]})
        self.sel = len(self.items) - 1
        self.refresh_list()
        self.save()

    def delete_macro(self):
        if self._busy_check():
            return
        if not messagebox.askyesno(f"Delete {self.NOUN}", f"Delete the {self.NOUN} \"{self.macro['name']}\"?",
                                   parent=self.winfo_toplevel()):
            return
        del self.items[self.sel]
        if not self.items:
            self.items.append({"name": f"{self.NOUN_TITLE} 1", "steps": []})
        self.sel = min(self.sel, len(self.items) - 1)
        self.refresh_list()
        self.save()

    # ------------------------------------------------------------------ editing steps
    def _selected_index(self):
        sel = self.tree.selection()
        return int(sel[0]) if sel else None

    def add_step(self, kind, mode):
        if self._busy_check():
            return
        step = self.ask_step(kind, mode)
        if step is None:
            return
        steps = self.macro["steps"]
        if len(steps) >= mc.MAX_STEPS:
            self.set_status(f"A {self.NOUN} can have at most {mc.MAX_STEPS} steps.")
            return
        at = self._selected_index()
        at = len(steps) if at is None else at + 1          # after the selected step, else at the end
        steps.insert(at, step)
        self.refresh_steps(keep=at)
        self.save()

    def edit_step(self):
        if self._busy_check():
            return
        i = self._selected_index()
        if i is None:
            self.set_status("Click a step in the list first.")
            return
        old = self.macro["steps"][i]
        new = self.ask_step(old["t"], old.get("mode"), old)
        if new is not None:
            self.macro["steps"][i] = new
            self.refresh_steps(keep=i)
            self.save()

    def delete_step(self):
        if self._busy_check():
            return
        i = self._selected_index()
        if i is None:
            return
        del self.macro["steps"][i]
        self.refresh_steps(keep=i)
        self.save()

    def move_step(self, delta):
        if self._busy_check():
            return
        i = self._selected_index()
        steps = self.macro["steps"]
        if i is None or not 0 <= i + delta < len(steps):
            return
        steps[i], steps[i + delta] = steps[i + delta], steps[i]
        self.refresh_steps(keep=i + delta)
        self.save()

    def clear_steps(self):
        if self._busy_check() or not self.macro["steps"]:
            return
        if messagebox.askyesno("Clear all steps", f"Remove every step from \"{self.macro['name']}\"?",
                               parent=self.winfo_toplevel()):
            self.macro["steps"].clear()
            self.refresh_steps()
            self.save()

    # ---- the little window for one step
    def ask_step(self, kind, mode=None, old=None):
        """Ask for the details of one step. Returns the step, or None if cancelled."""
        top = self.winfo_toplevel()
        d = tk.Toplevel(top)
        d.title("Edit step" if old else "Add step")
        d.transient(top)
        d.resizable(False, False)
        body = tk.Frame(d)
        body.pack(padx=20, pady=16)
        title = {"key": {"tap": "Press a key", "down": "Hold a key down", "up": "Let go of a key"}.get(mode, "Press a key"),
                 "text": "Type some text", "click": "Click the mouse", "move": "Move the mouse",
                 "scroll": "Scroll the wheel", "wait": "Wait"}[kind]
        tk.Label(body, text=title, font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x")
        form = tk.Frame(body)
        form.pack(fill="x", pady=(10, 0))
        vars_ = {}
        result = {"step": None}
        picked = {"key": (old or {}).get("key", ""), "label": (old or {}).get("label", "")}
        cur = old or {}

        if kind == "key":
            tk.Label(form, text="Key:").grid(row=0, column=0, sticky="w")
            key_btn = tk.Button(form, width=30)
            key_btn.grid(row=0, column=1, padx=(8, 0))

            def show():
                key_btn.config(text="Press any key...  (click to cancel)" if self.capture == "step"
                               else (f"{picked['label']}   (click to change)" if picked["key"]
                                     else "Click here, then press a key"))

            def got(kid, label):
                picked.update(key=kid, label=label)
                show()

            def start_capture():
                if self.ai.keyboard is None:
                    return
                if self.capture == "step":
                    self.capture, self._cap_cb = None, None
                else:
                    self.capture, self._cap_cb = "step", got
                self.update_key_buttons()
                show()
            key_btn.config(command=start_capture)
            show()
        elif kind == "text":
            tk.Label(form, text="Text to type:").grid(row=0, column=0, sticky="w")
            vars_["text"] = tk.StringVar(value=cur.get("text", ""))
            e = tk.Entry(form, textvariable=vars_["text"], width=40, font=("Segoe UI", 11))
            e.grid(row=0, column=1, padx=(8, 0), ipady=2)
            e.focus_set()
        elif kind == "click":
            vars_["button"] = tk.StringVar(value=cur.get("button", "left"))
            vars_["double"] = tk.BooleanVar(value=cur.get("count") == 2)
            vars_["here"] = tk.BooleanVar(value=cur.get("x") is None)
            vars_["x"] = tk.StringVar(value="" if cur.get("x") is None else str(cur["x"]))
            vars_["y"] = tk.StringVar(value="" if cur.get("y") is None else str(cur["y"]))
            tk.Label(form, text="Button:").grid(row=0, column=0, sticky="w")
            bf = tk.Frame(form)
            bf.grid(row=0, column=1, sticky="w", padx=(8, 0))
            for text, val in (("Left", "left"), ("Right", "right"), ("Middle", "middle")):
                tk.Radiobutton(bf, text=text, variable=vars_["button"], value=val).pack(side="left", padx=(0, 8))
            tk.Checkbutton(form, text="Double click", variable=vars_["double"]).grid(
                row=1, column=1, sticky="w", padx=(8, 0), pady=(6, 0))
            tk.Checkbutton(form, text="Click wherever the mouse is at that moment", variable=vars_["here"]).grid(
                row=2, column=1, sticky="w", padx=(8, 0), pady=(6, 0))
            self._position_fields(form, vars_, 3)
        elif kind == "move":
            vars_["x"] = tk.StringVar(value=str(cur.get("x", "")))
            vars_["y"] = tk.StringVar(value=str(cur.get("y", "")))
            self._position_fields(form, vars_, 0)
        elif kind == "scroll":
            vars_["dy"] = tk.StringVar(value=str(cur.get("dy", 3)))
            tk.Label(form, text="Scroll by:").grid(row=0, column=0, sticky="w")
            tk.Entry(form, textvariable=vars_["dy"], width=8, font=("Segoe UI", 11)).grid(
                row=0, column=1, sticky="w", padx=(8, 0), ipady=2)
            tk.Label(form, text="notches   (positive = up, negative = down)", fg="#666666").grid(
                row=0, column=2, sticky="w", padx=(8, 0))
        elif kind == "wait":
            vars_["ms"] = tk.StringVar(value=str(cur.get("ms", 500)))
            tk.Label(form, text="Wait for:").grid(row=0, column=0, sticky="w")
            e = tk.Entry(form, textvariable=vars_["ms"], width=10, font=("Segoe UI", 11))
            e.grid(row=0, column=1, sticky="w", padx=(8, 0), ipady=2)
            tk.Label(form, text="milliseconds   (1000 = one second)", fg="#666666").grid(
                row=0, column=2, sticky="w", padx=(8, 0))
            e.focus_set()
        err = tk.Label(body, text="", fg="#b42318", anchor="w", justify="left", wraplength=380)
        err.pack(fill="x", pady=(8, 0))

        def build():
            """The step from the form, or raise ValueError(message)."""
            if kind == "key":
                if not picked["key"]:
                    raise ValueError("Choose a key first: click the button, then press the key.")
                if picked["key"] in self.hotkey_ids():
                    raise ValueError("That key is one of this tab's hotkeys, so a macro can't press it.")
                return mc.key_step(picked["key"], picked["label"], mode or "tap")
            if kind == "text":
                if not vars_["text"].get():
                    raise ValueError("Type the text first.")
                return mc.text_step(vars_["text"].get())
            if kind in ("click", "move"):
                here = kind == "click" and vars_["here"].get()
                x = None if here else mc.parse_int(vars_["x"].get(), -20000, 20000)
                y = None if here else mc.parse_int(vars_["y"].get(), -20000, 20000)
                if not here and (x is None or y is None):
                    raise ValueError("Fill in both position numbers (or use the pick button).")
                if kind == "move":
                    return mc.move_step(x, y)
                return mc.click_step(vars_["button"].get(), 2 if vars_["double"].get() else 1, x, y)
            if kind == "scroll":
                dy = mc.parse_int(vars_["dy"].get(), -100, 100)
                if not dy:
                    raise ValueError("Enter a number of notches other than 0.")
                return mc.scroll_step(dy)
            ms = mc.parse_int(vars_["ms"].get(), 0, 3_600_000)
            if ms is None:
                raise ValueError("Enter the waiting time in milliseconds.")
            return mc.wait_step(ms)

        def ok(event=None):
            try:
                result["step"] = build()
            except ValueError as e:
                err.config(text=str(e))
                return
            close()

        def close():
            if self.capture == "step":
                self.capture, self._cap_cb = None, None
                self.update_key_buttons()
            d.destroy()

        row = tk.Frame(body)
        row.pack(fill="x", pady=(12, 0))
        tk.Button(row, text="Save" if old else "Add", width=10, font=("Segoe UI", 10, "bold"), command=ok).pack(side="right")
        tk.Button(row, text="Cancel", width=10, command=close).pack(side="right", padx=(0, 8))
        d.bind("<Return>", ok)
        d.bind("<Escape>", lambda e: close())
        d.protocol("WM_DELETE_WINDOW", close)
        self._theme(d)
        d.update_idletasks()
        x = top.winfo_rootx() + max(0, (top.winfo_width() - d.winfo_reqwidth()) // 2)
        y = top.winfo_rooty() + max(0, (top.winfo_height() - d.winfo_reqheight()) // 3)
        d.geometry(f"+{x}+{y}")
        try:
            d.grab_set()
        except tk.TclError:
            pass
        d.wait_window()
        return result["step"]

    def _position_fields(self, form, vars_, row):
        tk.Label(form, text="Position:").grid(row=row, column=0, sticky="w", pady=(8, 0))
        pf = tk.Frame(form)
        pf.grid(row=row, column=1, sticky="w", padx=(8, 0), pady=(8, 0))
        tk.Label(pf, text="x").pack(side="left")
        tk.Entry(pf, textvariable=vars_["x"], width=7, font=("Segoe UI", 11)).pack(side="left", padx=(3, 8), ipady=2)
        tk.Label(pf, text="y").pack(side="left")
        tk.Entry(pf, textvariable=vars_["y"], width=7, font=("Segoe UI", 11)).pack(side="left", padx=(3, 8), ipady=2)
        pick = tk.Button(pf, text="Pick in 3 s")
        pick.pack(side="left")
        note = tk.Label(form, text="", fg="#666666", anchor="w")
        note.grid(row=row + 1, column=1, sticky="w", padx=(8, 0))

        def grab(left=3):
            if not pick.winfo_exists():
                return
            if left > 0:
                note.config(text=f"Move the mouse where you want it... {left}")
                pick.after(1000, lambda: grab(left - 1))
                return
            try:
                pos = self.ai.mouse.Controller().position
                vars_["x"].set(str(int(pos[0])))
                vars_["y"].set(str(int(pos[1])))
                if "here" in vars_:
                    vars_["here"].set(False)
                note.config(text="Position taken.")
            except Exception as e:  # noqa: BLE001
                note.config(text=f"Couldn't read the mouse position: {e}")
        pick.config(command=grab)
        if self.ai.mouse is None:
            pick.config(state="disabled")

    # ------------------------------------------------------------------ keys / hotkeys
    def _start_listener(self):
        ai = self.ai

        def on_press(k):
            kid = ai.key_id(k)
            if kid is None or kid in self._down:
                return
            self._down.add(kid)
            label = ai.key_label(k)
            if self.capture:
                self.post("mc_captured", self.capture, kid, label)
            elif kid == self.play_key["id"]:
                self.post("mc_toggle_play")
            elif kid == self.rec_key["id"]:
                self.post("mc_toggle_rec")
            elif self.recording and self.RECORD_KEYS:
                self._rec_down.add(kid)
                self.rec_events.append((time.perf_counter(), "down", kid, label))

        def on_release(k):
            kid = ai.key_id(k)
            self._down.discard(kid)
            if self.recording and self.RECORD_KEYS and kid in self._rec_down:
                self._rec_down.discard(kid)
                self.rec_events.append((time.perf_counter(), "up", kid, ai.key_label(k)))

        self.listener = ai.keyboard.Listener(on_press=on_press, on_release=on_release)
        self.listener.daemon = True
        self.listener.start()

    def begin_capture(self, which):
        if self.ai.keyboard is None or self._busy_check():
            return
        self.capture = None if self.capture == which else which
        self._cap_cb = None
        self.update_key_buttons()
        self.set_status("Press the key you want to use now..." if self.capture else "")

    def finish_capture(self, which, kid, label):
        cb, self._cap_cb = self._cap_cb, None
        self.capture = None
        if which == "step":
            if cb:
                cb(kid, label)
            self.update_key_buttons()
            return
        other = self.rec_key if which == "play" else self.play_key
        used = {other["id"]} | self.tool_hotkeys()
        used_in_macros = mc.keys_used(self.macro["steps"])
        if kid in used:
            self.set_status("That key is already used by something else in this tool. Pick a different one.")
        elif kid in used_in_macros:
            self.set_status(f"This {self.NOUN} presses that key itself. Pick a different hotkey.")
        else:
            target = {"id": kid, "label": label}
            if which == "play":
                self.play_key = target
            else:
                self.rec_key = target
            self.set_status(f"{'Play / stop' if which == 'play' else 'Record'} hotkey set to {label}.")
            self.save()
        self.update_key_buttons()

    # ------------------------------------------------------------------ recording
    def toggle_record(self):
        if self.recording:
            self.stop_record(by_button=True)
        else:
            self.start_record()

    def start_record(self):
        if self.ai.keyboard is None or self.recording:
            return
        if self.playing:
            self.set_status("Stop playing first.")
            return
        if len(self.macro["steps"]) >= mc.MAX_STEPS:
            self.set_status(f"A {self.NOUN} can have at most {mc.MAX_STEPS} steps.")
            return
        self.capture = None
        self.update_key_buttons()
        self.rec_events = []
        self._rec_down = set()
        self._rec_t0 = time.perf_counter()
        self.recording = True
        self._mouse_events()
        self.rec_btn.config(text="Stop recording")
        self.play_btn.config(state="disabled")
        self.play_state.config(text="Recording", fg="#dc2626")
        self.set_status(f"Recording... do what you want to record (in any window), then press {self.rec_key['label']} "
                        f"to stop. The new steps are added to the end of this {self.NOUN}.")

    def _mouse_events(self):
        ai = self.ai

        def on_click(x, y, button, pressed):
            if pressed and self.recording:
                self.rec_events.append((time.perf_counter(), "click", getattr(button, "name", "left"), int(x), int(y)))

        def on_scroll(x, y, dx, dy):
            if not (self.recording and dy and self.RECORD_SCROLL):
                return
            now = time.perf_counter()
            last = self.rec_events[-1] if self.rec_events else None
            if last is not None and last[1] == "scroll" and now - last[0] < 0.15 and (last[2] > 0) == (dy > 0):
                self.rec_events[-1] = (now, "scroll", last[2] + int(dy))     # one wheel turn = one step
            else:
                self.rec_events.append((now, "scroll", int(dy)))

        self.mouse_listener = ai.mouse.Listener(on_click=on_click, on_scroll=on_scroll)
        self.mouse_listener.daemon = True
        self.mouse_listener.start()

    def stop_record(self, by_button=False):
        if not self.recording:
            return
        self.recording = False
        if self.mouse_listener is not None:
            try:
                self.mouse_listener.stop()
            except Exception:  # noqa: BLE001
                pass
            self.mouse_listener = None
        events = list(self.rec_events)
        if by_button:                           # the click on the Stop button itself is not part of the recording
            events = [e for e in events if not (e[1] == "click" and self._over_record_button(e[3], e[4]))]
        steps = mc.merge_recording(events)
        room = mc.MAX_STEPS - len(self.macro["steps"])
        self.macro["steps"].extend(steps[:room])
        self.rec_btn.config(text="Record")
        self.play_btn.config(state="normal")
        self.play_state.config(text="Stopped", fg=self._fg())
        self.refresh_steps(keep=len(self.macro["steps"]) - 1)
        self.save()
        self.set_status(f"Recorded {min(len(steps), room)} steps." if steps else
                        "Nothing was recorded - press a key or click something while recording.")

    def _over_record_button(self, x, y):
        b = self.rec_btn
        try:
            return (b.winfo_rootx() <= x <= b.winfo_rootx() + b.winfo_width()
                    and b.winfo_rooty() <= y <= b.winfo_rooty() + b.winfo_height())
        except tk.TclError:
            return False

    # ------------------------------------------------------------------ playing
    def _fg(self):
        pal = getattr(self.tool, "pal", None)
        return pal["fg"] if pal else "#1f2328"

    def run_when(self):
        """Open the Automation Hub with a rule that plays this macro (the person picks what starts it)."""
        from toolbox_app import automation
        if not automation.open_hub_with(self, "run_macro", {"name": self.macro["name"]}, "Play " + self.macro["name"]):
            from tkinter import messagebox
            messagebox.showinfo("Run when...", "Open the Automation Hub from the menu to make a rule for this macro.", parent=self)

    def toggle_play(self):
        if self.playing:
            self.stop_event.set()
        else:
            self.start_play()

    def start_play(self):
        if self.playing or self.recording or self.ai.keyboard is None:
            return
        steps = self.macro["steps"]
        if not steps:
            self.set_status(f"This {self.NOUN} has no steps yet. Press Record or use Add step.")
            return
        used = mc.keys_used(steps)
        if used & self.hotkey_ids():
            self.set_status(f"This {self.NOUN} presses one of the hotkeys of this tab. Change the hotkey or the step.")
            return
        repeat = mc.parse_int(self.repeat_var.get(), 0, 1_000_000)
        pause = mc.parse_int(self.pause_var.get(), 0, 3_600_000)
        speed = mc.parse_int(self.speed_var.get(), 5, 2000)
        delay = mc.parse_int(self.delay_var.get(), 0, 3600)
        if None in (repeat, pause, speed, delay):
            self.set_status("The repeat, pause, speed and delay boxes must hold whole numbers.")
            return
        problem = self.check_extra()
        if problem:
            self.set_status(problem)
            return
        self.capture = None
        self.update_key_buttons()
        self.save()
        self.stop_event.clear()
        self.playing = True
        self.play_btn.config(text="Stop")
        self.rec_btn.config(state="disabled")
        self._set_editing(False)
        self.play_state.config(text="Running", fg="#16a34a")
        self.round_lbl.config(text="")
        self.set_status(f"Playing \"{self.macro['name']}\". Press {self.play_key['label']} to stop.")
        try:
            ai = self.ai
            player = mc.Player(ai.keyboard.Controller(), ai.mouse.Controller(), ai.key_from_id,
                               {"left": ai.mouse.Button.left, "right": ai.mouse.Button.right,
                                "middle": ai.mouse.Button.middle})
        except Exception as e:  # noqa: BLE001 - the OS wouldn't let us send input
            self.post("mc_finished", f"error: {e}")
            return
        self.worker = threading.Thread(target=self._run, args=(player, self.prepare_steps(list(steps)), repeat, pause, speed / 100.0, delay),
                                       daemon=True)
        self.worker.start()

    def _run(self, player, steps, repeat, pause, speed, delay):
        outcome = "stopped"
        try:
            if delay and not player.sleep(self.stop_event, delay):
                return
            last = [0.0]

            def on_step(i):
                now = time.perf_counter()
                if now - last[0] >= PROGRESS_EVERY:
                    last[0] = now
                    self.post("mc_progress", i, None)

            def on_round(n):
                self.post("mc_progress", None, n)

            outcome = player.run(steps, self.stop_event, repeat=repeat, pause_ms=pause, speed=speed,
                                 on_step=on_step, on_round=on_round)
        except Exception as e:  # noqa: BLE001 - e.g. the OS refused the input
            outcome = f"error: {e}"
        finally:
            self.post("mc_finished", outcome)

    def _set_editing(self, enabled):
        st = "normal" if enabled else "disabled"
        for w in (self.add_btn, *self.step_buttons, *self.option_entries, self.play_key_btn, self.rec_key_btn,
                  self.listbox):
            try:
                w.config(state=st)
            except tk.TclError:
                pass
        for b in self.list_buttons.winfo_children():
            b.config(state=st)

    # ------------------------------------------------------------------ messages from the other threads
    def handle_message(self, msg):
        kind = msg[0]
        if kind == "mc_captured":
            if self.capture == msg[1]:
                self.finish_capture(msg[1], msg[2], msg[3])
        elif kind == "mc_toggle_play":
            if not self.recording:
                self.toggle_play()
        elif kind == "mc_toggle_rec":
            if not self.playing:
                self.toggle_record() if not self.recording else self.stop_record()
        elif kind == "mc_progress":
            step, rnd = msg[1], msg[2]
            if rnd is not None:
                self.round_lbl.config(text=f"round {rnd}")
            if step is not None and self.tree.exists(str(step)):
                self.tree.selection_set(str(step))
                self.tree.see(str(step))
        elif kind == "mc_finished":
            self.playing = False
            self.play_btn.config(text=f"Play {self.NOUN}")
            self.rec_btn.config(state="normal")
            self._set_editing(True)
            self.play_state.config(text="Stopped", fg=self._fg())
            why = msg[1]
            if why.startswith("error"):
                self.set_status("Something went wrong: " + why[7:])
            elif why == "done":
                self.set_status("Finished.")
            else:
                self.set_status("Stopped.")

    # ------------------------------------------------------------------ saving / leaving
    def save(self):
        save_config({self.CONFIG_KEY: {
            "items": self.items, "selected": self.sel,
            "options": {"play": self.play_key, "record": self.rec_key, "repeat": self.repeat_var.get(),
                        "pause": self.pause_var.get(), "speed": self.speed_var.get(), "delay": self.delay_var.get(),
                        **self.extra_options()}}})

    def shutdown(self):
        if self._dead:
            return
        self._dead = True
        self.recording = False
        self.stop_event.set()
        for lst in (self.listener, self.mouse_listener):
            if lst is not None:
                try:
                    lst.stop()
                except Exception:  # noqa: BLE001
                    pass
        self.listener = self.mouse_listener = None
        if self.worker is not None:
            self.worker.join(timeout=1.0)
        try:
            self.save()
        except Exception:  # noqa: BLE001
            pass


CLICK_CHOICES = [("Click the mouse", "click", None), ("Move the mouse", "move", None), ("Wait", "wait", None)]
DEFAULT_FIXED_MS = 500


class ClickPanel(MacroPanel):
    """The Auto Clicker's "Click recorder" tab: record where you click (and how long you wait between clicks), then
    play it back as many times as you like. It is the macro panel without the keyboard: only mouse clicks are
    recorded, and a recording can be played with its own pauses or with the same pause after every click."""
    CONFIG_KEY = "clickrec"
    NOUN = "recording"
    NOUN_TITLE = "Recording"
    LIST_TITLE = "Your recordings"
    INTRO = ("Press Record, then click around on the screen as you normally would (in any window). Toolbox remembers "
             "where you clicked and how long you waited between the clicks. Press Play to repeat it - once, a number "
             "of times, or until you stop it.")
    ADD_CHOICES = CLICK_CHOICES
    HUB_RUN = False
    RECORD_KEYS = False
    RECORD_SCROLL = False

    def tool_hotkeys(self):
        return {self.tool.cfg["hotkey"]["id"]}

    def _build(self, opts):
        super()._build(opts)
        self.timing_var = tk.StringVar(value="same" if opts.get("timing") != "fixed" else "fixed")
        self.fixed_var = tk.StringVar(value=str(opts.get("fixed", DEFAULT_FIXED_MS)))
        row = tk.Frame(self)
        row.pack(fill="x", padx=12, pady=(6, 0), before=self.status)
        tk.Label(row, text="Timing:").pack(side="left")
        tk.Radiobutton(row, text="Wait as long as I did", variable=self.timing_var, value="same").pack(side="left", padx=(8, 0))
        tk.Radiobutton(row, text="Always wait", variable=self.timing_var, value="fixed").pack(side="left", padx=(8, 0))
        self.fixed_entry = tk.Entry(row, textvariable=self.fixed_var, width=7, font=("Segoe UI", 10))
        self.fixed_entry.pack(side="left", padx=(4, 0), ipady=1)
        tk.Label(row, text="ms between clicks").pack(side="left", padx=(4, 0))
        self.timing_row = row
        self.option_entries.append(self.fixed_entry)
        self.summary = tk.Label(self, text="", anchor="w", fg="#666666")
        self.summary.pack(fill="x", padx=12, pady=(2, 0), before=self.status)

    def refresh_steps(self, keep=None):
        super().refresh_steps(keep)
        if hasattr(self, "summary"):
            self.summary.config(text=describe_clicks(self.macro["steps"]))

    def extra_options(self):
        return {"timing": self.timing_var.get(), "fixed": self.fixed_var.get()}

    def check_extra(self):
        if self.timing_var.get() == "fixed" and mc.parse_int(self.fixed_var.get(), 1, 3_600_000) is None:
            return "The wait between clicks must be a whole number of milliseconds."
        return None

    def prepare_steps(self, steps):
        if self.timing_var.get() == "fixed":
            return mc.retime(steps, mc.parse_int(self.fixed_var.get(), 1, 3_600_000, DEFAULT_FIXED_MS))
        return steps


def describe_clicks(steps):
    """'5 clicks, about 12 seconds' for the line under the list."""
    clicks = sum(1 for s in steps if s.get("t") == "click")
    if not clicks:
        return "No clicks recorded yet."
    secs = mc.total_wait_ms(steps) / 1000.0
    length = f"{secs:.0f} seconds" if secs >= 10 else f"{secs:.1f} seconds"
    return f"{clicks} click{'s' if clicks != 1 else ''}, about {length} per round (at normal speed)."
