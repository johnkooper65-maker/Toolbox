"""Game launcher > Ren'Py saves and Wolf RPG saves: the same layout as the RPG Maker save editor (your games of that
engine on the left, a file bar, tabs with the values), for the other two engines that have a save editor.

Ren'Py: variables (gold, names, flags ...) and the whole save as a tree. Values are changed in place, the rest of the
file is left exactly as it was. Wolf RPG: its save format isn't documented, so this tab works the way a memory search
does (find a number, compare two saves, change the number) and says plainly when a save can't be read that way."""
import shutil
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import binsave
from toolbox_app import gameengines as ge
from toolbox_app import renpy_save as rps
from toolbox_app.core import load_config, save_config
from toolbox_app.tools.game_panel import GamePanel

UI = "Segoe UI"


class SaveTab(tk.Frame):
    """What the two tabs share: the game list, the file bar, the status line and the 'unsaved changes' rules."""
    ENGINE = ge.OTHER
    NAME = ""
    SETTINGS_KEY = ""
    OPEN_TYPES = [("All files", "*.*")]
    OPEN_TITLE = "Open a save"

    def __init__(self, parent, tool):
        super().__init__(parent)
        self.tool = tool
        self.path = None
        self.dirty = False
        self.panel = GamePanel(self, tool, engine=self.ENGINE, opener=self.open_from_panel)
        self.panel.pack(side="left", fill="y", padx=(10, 0), pady=(10, 6))
        body = tk.Frame(self)
        body.pack(side="left", fill="both", expand=True)
        self.body = body
        bar = tk.Frame(body)
        bar.pack(fill="x", padx=10, pady=(10, 4))
        tk.Button(bar, text="Open save…", font=(UI, 10, "bold"), padx=10, command=self.open_dialog).pack(side="left")
        self.save_btn = tk.Button(bar, text="Save", command=self.save, state="disabled")
        self.save_btn.pack(side="left", padx=(6, 0))
        self.save_as_btn = tk.Button(bar, text="Save as…", command=self.save_as, state="disabled")
        self.save_as_btn.pack(side="left", padx=6)
        self.file_label = tk.Label(body, anchor="w", justify="left", wraplength=720, text="")
        self.file_label.pack(fill="x", padx=10)
        self.note_label = tk.Label(body, anchor="w", justify="left", wraplength=720, fg="#666666", font=(UI, 9), text="")
        self.note_label.pack(fill="x", padx=10, pady=(0, 4))
        self.msg = tk.Label(body, anchor="w", justify="left", wraplength=720, text="", fg="#2e8b57")
        self.msg.pack(fill="x", padx=10)
        self.nb = ttk.Notebook(body)
        self.nb.pack(fill="both", expand=True, padx=10, pady=(4, 6))
        self.build_tabs()
        self.footer = tk.Label(body, anchor="w", justify="left", wraplength=720, fg="#666666", font=(UI, 9),
                               text=self.FOOTER)
        self.footer.pack(fill="x", padx=10, pady=(0, 10))
        self.set_enabled(False)
        self.update_header()

    FOOTER = ""

    # ---------- shared helpers
    def say(self, text, error=False):
        self.msg.configure(text=text, fg="#e5484d" if error else "#2e8b57")

    def last_dir(self):
        saved = load_config().get(self.SETTINGS_KEY)
        d = saved.get("dir") if isinstance(saved, dict) else None
        return d if d and Path(d).is_dir() else str(Path.home())

    def remember_dir(self, path):
        save_config({self.SETTINGS_KEY: {"dir": str(Path(path).parent)}})

    def apply_look(self):
        self.panel.apply_look()

    def mark_dirty(self):
        self.dirty = True
        self.update_header()

    def needs_saving(self):
        return bool(self.dirty and self.path is not None)

    def confirm_discard(self):
        if not self.dirty:
            return True
        return messagebox.askyesno("Unsaved changes", "You have unsaved changes. Open another file anyway?", parent=self)

    def open_from_panel(self, save_path):
        if not self.confirm_discard():
            return False
        return self.open_file(save_path)

    def open_dialog(self):
        if not self.confirm_discard():
            return
        path = filedialog.askopenfilename(parent=self, title=self.OPEN_TITLE, initialdir=self.last_dir(),
                                          filetypes=self.OPEN_TYPES)
        if path:
            self.open_file(path)

    def keep_original(self, target):
        """The first time a save is written over, the file as it was is kept next to it as '<name>.bak'."""
        target = Path(target)
        bak = target.with_name(target.name + ".bak")
        if target.is_file() and not bak.exists():
            try:
                shutil.copy2(target, bak)
                return bak
            except OSError:
                return None
        return None

    def save_for_close(self):
        if not self.needs_saving():
            return True
        self.save()
        return not self.dirty

    def refresh_games(self):
        self.panel.refresh()

    # to be provided
    def build_tabs(self): raise NotImplementedError
    def set_enabled(self, on): raise NotImplementedError
    def update_header(self): raise NotImplementedError
    def open_file(self, path): raise NotImplementedError
    def save(self): raise NotImplementedError
    def save_as(self): raise NotImplementedError


def _tree(parent, columns, headings, widths, height=10, show="headings"):
    frame = tk.Frame(parent)
    frame.pack(fill="both", expand=True, padx=12)
    tree = ttk.Treeview(frame, columns=columns, show=show, height=height, selectmode="browse")
    for col, label, width, anchor in zip(columns, headings, widths, ["w"] * len(columns)):
        tree.heading(col, text=label)
        tree.column(col, width=width, anchor=anchor)
    sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return tree


# =====================================================================================================================
class RenpyTab(SaveTab):
    ENGINE = ge.RENPY
    NAME = "Ren'Py"
    SETTINGS_KEY = "renpy_ui"
    OPEN_TITLE = "Open a Ren'Py save"
    OPEN_TYPES = [("Ren'Py saves", "*.save"), ("All files", "*.*")]
    FOOTER = ("Close the game before you save, then load the save again in the game. The first time you save over a "
              "file, the original is kept as '.bak'. Ren'Py checks saves it didn't write itself: the first time you "
              "load an edited save it may ask whether you trust it - say yes. Typical save folders: <game>/game/saves "
              "and %APPDATA%/RenPy/<game name>.")
    LIMIT = 3000

    def __init__(self, parent, tool):
        self.save_obj = None
        self.pending = {}                        # id(node) -> (node, new value): changes not written yet
        self.tree_nodes = {}                     # iid in the All data tree -> node
        self.var_nodes = {}
        super().__init__(parent, tool)

    def build_tabs(self):
        self.tab_vars = tk.Frame(self.nb)
        self.tab_all = tk.Frame(self.nb)
        self.nb.add(self.tab_vars, text="Variables")
        self.nb.add(self.tab_all, text="All data")
        # --- variables
        top = tk.Frame(self.tab_vars)
        top.pack(fill="x", padx=12, pady=(12, 4))
        tk.Label(top, text="Search").pack(side="left")
        self.var_search = tk.StringVar()
        tk.Entry(top, textvariable=self.var_search, width=24).pack(side="left", padx=6, ipady=2)
        self.show_internal = tk.BooleanVar(value=False)
        tk.Checkbutton(top, text="Show Ren'Py's own too", variable=self.show_internal,
                       command=self.load_vars).pack(side="left", padx=8)
        self.var_tree = _tree(self.tab_vars, ("name", "value", "type"), ("Name", "Value", "Type"), (280, 260, 80))
        row = tk.Frame(self.tab_vars)
        row.pack(fill="x", padx=12, pady=(6, 12))
        tk.Label(row, text="New value").pack(side="left")
        self.var_value = tk.StringVar()
        ve = tk.Entry(row, textvariable=self.var_value, width=24)
        ve.pack(side="left", padx=6, ipady=2)
        ve.bind("<Return>", lambda e: self.set_var())
        self.var_btn = tk.Button(row, text="Set value", state="disabled", command=self.set_var)
        self.var_btn.pack(side="left")
        tk.Label(row, text="numbers, true/false or text, like the one shown", fg="#666666", font=(UI, 9)).pack(
            side="left", padx=8)
        self.var_search.trace_add("write", lambda *a: self.load_vars())
        self.var_tree.bind("<<TreeviewSelect>>", lambda e: self.var_selected())
        # --- all data
        top = tk.Frame(self.tab_all)
        top.pack(fill="x", padx=12, pady=(12, 4))
        tk.Label(top, text="Find").pack(side="left")
        self.find_var = tk.StringVar()
        fe = tk.Entry(top, textvariable=self.find_var, width=24)
        fe.pack(side="left", padx=6, ipady=2)
        fe.bind("<Return>", lambda e: self.find_next())
        tk.Button(top, text="Find next", command=self.find_next).pack(side="left")
        self.find_hits, self.find_pos, self.find_text = [], 0, ""
        self.all_tree = _tree(self.tab_all, ("value",), ("Value",), (300,), show="tree headings")
        self.all_tree.heading("#0", text="Name")
        self.all_tree.column("#0", width=300)
        self.all_tree.bind("<<TreeviewOpen>>", self.on_open_node)
        self.all_tree.bind("<<TreeviewSelect>>", lambda e: self.all_selected())
        row = tk.Frame(self.tab_all)
        row.pack(fill="x", padx=12, pady=(6, 12))
        tk.Label(row, text="Value").pack(side="left")
        self.all_value = tk.StringVar()
        ae = tk.Entry(row, textvariable=self.all_value, width=30)
        ae.pack(side="left", padx=6, ipady=2)
        ae.bind("<Return>", lambda e: self.set_all_value())
        self.all_btn = tk.Button(row, text="Set value", state="disabled", command=self.set_all_value)
        self.all_btn.pack(side="left")
        tk.Label(row, text="only numbers, true/false and text can be changed", fg="#666666", font=(UI, 9)).pack(
            side="left", padx=8)

    # ---------- state
    def set_enabled(self, on):
        state = "normal" if on else "disabled"
        self.save_as_btn.configure(state=state)
        self.save_btn.configure(state=state if self.dirty or not on else "disabled")
        for frame in (self.tab_vars, self.tab_all):
            self.nb.tab(frame, state=state)
        if not on or not self.nb.select():
            self.nb.select(self.tab_vars)

    def update_header(self):
        if self.save_obj is None:
            self.file_label.configure(text="No save is open. Pick one of your Ren'Py games on the left, or press "
                                           "'Open save…' and choose a file like 1-1-LT1.save.")
            self.note_label.configure(text="")
            return
        mark = "   ● unsaved changes" if self.dirty else ""
        ver = self.save_obj.renpy_version()
        self.file_label.configure(text=f"{self.path.name}  -  Ren'Py save{(' (' + ver + ')') if ver else ''}{mark}")
        info = self.save_obj.extra_info().strip().replace("\n", " ")
        note = f"Saved in the game as: {info[:80]}.  " if info else ""
        if not self.save_obj.scan.editable:
            note += "This save can only be looked at: " + self.save_obj.scan.why + "."
        elif self.save_obj.has_signature():
            note += "It is signed by the game; Ren'Py may ask to trust it after you edit it."
        self.note_label.configure(text=note)
        self.save_btn.configure(state="normal" if self.dirty else "disabled")

    def shown_value(self, node):
        hit = self.pending.get(id(node))
        return hit[1] if hit else node.resolved().value

    def kind_of(self, node):
        return node.resolved().kind

    # ---------- opening and saving
    def open_file(self, path):
        try:
            obj = rps.RenpySave(path)
        except rps.RenpySaveError as e:
            self.say(str(e), error=True)
            messagebox.showerror("Ren'Py", str(e), parent=self)
            return False
        self.save_obj, self.path, self.pending, self.dirty = obj, Path(path), {}, False
        self.remember_dir(path)
        self.set_enabled(True)
        self.load_vars()
        self.load_all()
        self.update_header()
        self.panel.set_active(self.path)
        try:
            self.tool.tabs_nb.select(self)
        except tk.TclError:
            pass
        if not obj.scan.editable:
            self.say("Opened for looking only.")
        elif not rps.variables(obj.scan):
            self.say("Opened. No game variables were found at the usual place - try the All data tab.")
        else:
            self.say("Opened. Change what you like, then press Save.")
        return True

    def save(self):
        if self.save_obj is None or self.path is None:
            return
        self.write_to(self.path, first=True)

    def save_as(self):
        if self.save_obj is None:
            return
        target = filedialog.asksaveasfilename(parent=self, title="Save the file as", initialdir=str(self.path.parent),
                                              initialfile=self.path.stem + "-edited.save", defaultextension=".save")
        if target:
            self.write_to(Path(target), first=False)

    def write_to(self, target, first):
        target = Path(target)
        changes = list(self.pending.values())
        kept = self.keep_original(target) if first else None
        try:
            self.save_obj.write(target, changes)
            fresh = rps.RenpySave(target)
        except rps.RenpySaveError as e:
            self.say(str(e), error=True)
            messagebox.showerror("Ren'Py", str(e), parent=self)
            return False
        self.save_obj, self.path, self.pending, self.dirty = fresh, target, {}, False
        self.load_vars()
        self.load_all()
        self.update_header()
        self.panel.set_active(self.path)
        self.say("Saved." + (f" The original was kept as {kept.name}." if kept else ""))
        return True

    # ---------- variables
    def var_rows(self):
        if self.save_obj is None:
            return []
        needle = self.var_search.get().strip().lower()
        rows = []
        for name, node in rps.variables(self.save_obj.scan):
            if not self.show_internal.get() and rps.is_internal(name):
                continue
            value = self.shown_value(node)
            if needle and needle not in name.lower() and needle not in str(value).lower():
                continue
            rows.append((name, node, value))
        rows.sort(key=lambda r: r[0].lower())
        return rows

    def fmt(self, value):
        if isinstance(value, bool):
            return "true" if value else "false"
        return str(value)

    def load_vars(self):
        keep = self.var_tree.selection()
        self.var_tree.delete(*self.var_tree.get_children())
        self.var_nodes = {}
        for n, (name, node, value) in enumerate(self.var_rows()[:5000]):
            iid = f"v{n}"
            self.var_nodes[iid] = (name, node)
            self.var_tree.insert("", "end", iid=iid, values=(name, self.fmt(value), self.kind_of(node)))
        if keep and self.var_tree.exists(keep[0]):
            self.var_tree.selection_set(keep[0])
        self.var_selected()

    def var_selected(self):
        sel = self.var_tree.selection()
        self.var_btn.configure(state="normal" if sel and self.save_obj and self.save_obj.scan.editable else "disabled")
        if sel:
            self.var_value.set(self.var_tree.item(sel[0], "values")[1])

    def apply_value(self, node, text):
        """Queue a new value for `node` from what was typed; returns the value or None (a message is shown)."""
        kind = self.kind_of(node)
        try:
            value = rps.parse_value(kind, text)
        except ValueError as e:
            self.say(str(e), error=True)
            return None
        why = self.save_obj.scan.can_patch(node, value)
        if why:
            self.say(why, error=True)
            return None
        if value == node.resolved().value and type(value) is type(node.resolved().value):
            self.pending.pop(id(node), None)
        else:
            self.pending[id(node)] = (node, value)
        self.dirty = bool(self.pending)
        self.update_header()
        return value

    def set_var(self):
        sel = self.var_tree.selection()
        if not sel or sel[0] not in self.var_nodes:
            return
        name, node = self.var_nodes[sel[0]]
        value = self.apply_value(node, self.var_value.get())
        if value is None:
            return
        self.load_vars()
        self.refresh_all_values()
        self.say(f"{name} is now {self.fmt(value)}. Press Save to write the file.")

    # ---------- all data
    def load_all(self):
        self.all_tree.delete(*self.all_tree.get_children())
        self.tree_nodes = {}
        if self.save_obj is None:
            return
        for label, child in self.save_obj.scan.children(self.save_obj.scan.root):
            self.insert_node("", label, child)
        self.all_selected()

    def summary(self, node):
        r = node.resolved()
        if id(node) in self.pending:
            return self.fmt(self.pending[id(node)][1])
        if r.kind in ("int", "float", "bool"):
            return self.fmt(r.value)
        return self.save_obj.scan.describe(node)

    def insert_node(self, parent, label, node):
        iid = self.all_tree.insert(parent, "end", text=label, values=(self.summary(node),))
        self.tree_nodes[iid] = node
        if self.save_obj.scan.children(node):
            self.all_tree.insert(iid, "end", iid=iid + "#stub", text="…")
        return iid

    def on_open_node(self, event=None):
        iid = self.all_tree.focus()
        stub = iid + "#stub"
        if not iid or not self.all_tree.exists(stub):
            return
        self.all_tree.delete(stub)
        items = self.save_obj.scan.children(self.tree_nodes[iid])
        for label, child in items[:self.LIMIT]:
            self.insert_node(iid, label, child)
        if len(items) > self.LIMIT:
            self.all_tree.insert(iid, "end", text=f"… {len(items) - self.LIMIT} more not shown (use Find)", values=("",))

    def selected_node(self):
        sel = self.all_tree.selection()
        return self.tree_nodes.get(sel[0]) if sel else None

    def all_selected(self):
        node = self.selected_node()
        ok = node is not None and node.resolved().kind in ("int", "float", "bool", "str") and bool(
            self.save_obj and self.save_obj.scan.editable)
        self.all_btn.configure(state="normal" if ok else "disabled")
        if node is not None and ok:
            self.all_value.set(self.fmt(self.shown_value(node)))
        else:
            self.all_value.set("")

    def set_all_value(self):
        node = self.selected_node()
        if node is None or node.resolved().kind not in ("int", "float", "bool", "str"):
            return
        value = self.apply_value(node, self.all_value.get())
        if value is None:
            return
        self.all_tree.set(self.all_tree.selection()[0], "value", self.fmt(value))
        self.load_vars()
        self.say("Value changed. Press Save to write the file.")

    def refresh_all_values(self):
        for iid, node in list(self.tree_nodes.items()):
            if self.all_tree.exists(iid):
                self.all_tree.set(iid, "value", self.summary(node))

    def find_next(self):
        text = self.find_var.get().strip()
        if not text or self.save_obj is None:
            return
        if text != self.find_text:
            self.find_text = text
            self.find_hits = rps.find_nodes(self.save_obj.scan, text)
            self.find_pos = 0
        if not self.find_hits:
            self.say("Nothing found.", error=True)
            return
        path, node = self.find_hits[self.find_pos % len(self.find_hits)]
        self.find_pos += 1
        self.reveal(path)
        self.say(f"Match {(self.find_pos - 1) % len(self.find_hits) + 1} of {len(self.find_hits)}"
                 + (" (first 500 shown)" if len(self.find_hits) >= 500 else ""))

    def reveal(self, path):
        """Open the All data tree down to the item at `path` (a list of labels) and select it."""
        iid = None
        for i, label in enumerate(path):
            siblings = self.all_tree.get_children(iid or "")
            found = next((c for c in siblings if self.all_tree.item(c, "text") == label), None)
            if found is None:
                return False
            iid = found
            if i < len(path) - 1:
                self.all_tree.item(iid, open=True)
                self.all_tree.focus(iid)
                self.on_open_node()
        self.nb.select(self.tab_all)
        self.all_tree.selection_set(iid)
        self.all_tree.focus(iid)
        self.all_tree.see(iid)
        return True


# =====================================================================================================================
class WolfTab(SaveTab):
    ENGINE = ge.WOLF
    NAME = "Wolf RPG"
    SETTINGS_KEY = "wolf_ui"
    OPEN_TITLE = "Open a Wolf RPG save"
    OPEN_TYPES = [("Wolf RPG saves", "*.sav"), ("All files", "*.*")]
    FOOTER = ("Wolf RPG's save format isn't public, so Toolbox can't show names like 'Gold'. Instead: look for the "
              "number you see in the game (Find a value), play a little, save again, open that save and press 'Keep "
              "only matches' with the new number. When one position is left, set it. Close the game before saving. "
              "The first save over a file keeps the original as '.bak'. A save that is compressed or encrypted has no "
              "numbers to find.")
    HEX_ROWS = 28

    def __init__(self, parent, tool):
        self.data = None                  # bytearray of the open save
        self.original = None
        self.hits = []                    # positions kept from the searches
        self.width = None
        self.diffs = []
        self.hex_start = 0
        self.ratio = 1.0
        super().__init__(parent, tool)

    def build_tabs(self):
        self.width = tk.IntVar(value=4)
        self.tab_find = tk.Frame(self.nb)
        self.tab_cmp = tk.Frame(self.nb)
        self.tab_hex = tk.Frame(self.nb)
        self.nb.add(self.tab_find, text="Find a value")
        self.nb.add(self.tab_cmp, text="Compare two saves")
        self.nb.add(self.tab_hex, text="Hex view")
        # --- find
        top = tk.Frame(self.tab_find)
        top.pack(fill="x", padx=12, pady=(12, 4))
        tk.Label(top, text="Number").pack(side="left")
        self.find_var = tk.StringVar()
        fe = tk.Entry(top, textvariable=self.find_var, width=14)
        fe.pack(side="left", padx=6, ipady=2)
        fe.bind("<Return>", lambda e: self.search())
        for n, label in ((4, "4 bytes"), (2, "2 bytes"), (1, "1 byte")):
            tk.Radiobutton(top, text=label, variable=self.width, value=n, command=self.reset_hits).pack(side="left", padx=2)
        tk.Button(top, text="Find", command=self.search).pack(side="left", padx=(8, 0))
        again = tk.Frame(self.tab_find)
        again.pack(fill="x", padx=12, pady=(0, 2))
        self.keep_btn = tk.Button(again, text="Keep only matches", command=self.keep_matches)
        self.keep_btn.pack(side="left")
        tk.Label(again, text="after the number changed in the game: save, open that save, type the new number", fg="#666666",
                 font=(UI, 9)).pack(side="left", padx=8)
        self.hit_label = tk.Label(self.tab_find, anchor="w", fg="#666666", font=(UI, 9), text="")
        self.hit_label.pack(fill="x", padx=12)
        self.hit_tree = _tree(self.tab_find, ("pos", "value"), ("Position", "Value now"), (160, 160))
        row = tk.Frame(self.tab_find)
        row.pack(fill="x", padx=12, pady=(6, 12))
        tk.Label(row, text="New value").pack(side="left")
        self.new_var = tk.StringVar()
        ne = tk.Entry(row, textvariable=self.new_var, width=16)
        ne.pack(side="left", padx=6, ipady=2)
        ne.bind("<Return>", lambda e: self.set_hit())
        self.set_btn = tk.Button(row, text="Set value", state="disabled", command=self.set_hit)
        self.set_btn.pack(side="left")
        tk.Button(row, text="Show in hex view", command=self.show_hit_in_hex).pack(side="left", padx=8)
        self.hit_tree.bind("<<TreeviewSelect>>", lambda e: self.hit_selected())
        # --- compare
        top = tk.Frame(self.tab_cmp)
        top.pack(fill="x", padx=12, pady=(12, 4))
        tk.Button(top, text="Compare with another save…", command=self.compare_dialog).pack(side="left")
        self.cmp_label = tk.Label(top, anchor="w", fg="#666666", font=(UI, 9), text="")
        self.cmp_label.pack(side="left", padx=10)
        self.cmp_tree = _tree(self.tab_cmp, ("pos", "mine", "other"), ("Position", "This save", "Other save"), (160, 140, 140))
        row = tk.Frame(self.tab_cmp)
        row.pack(fill="x", padx=12, pady=(6, 12))
        tk.Label(row, text="Set this save's value to").pack(side="left")
        self.cmp_var = tk.StringVar()
        ce = tk.Entry(row, textvariable=self.cmp_var, width=16)
        ce.pack(side="left", padx=6, ipady=2)
        ce.bind("<Return>", lambda e: self.set_cmp())
        self.cmp_btn = tk.Button(row, text="Set value", state="disabled", command=self.set_cmp)
        self.cmp_btn.pack(side="left")
        tk.Button(row, text="Use these as the search results", command=self.cmp_to_hits).pack(side="left", padx=8)
        self.cmp_tree.bind("<<TreeviewSelect>>", lambda e: self.cmp_selected())
        # --- hex
        top = tk.Frame(self.tab_hex)
        top.pack(fill="x", padx=12, pady=(12, 4))
        tk.Label(top, text="Go to position").pack(side="left")
        self.goto_var = tk.StringVar()
        ge_ = tk.Entry(top, textvariable=self.goto_var, width=12)
        ge_.pack(side="left", padx=6, ipady=2)
        ge_.bind("<Return>", lambda e: self.goto())
        tk.Button(top, text="Go", command=self.goto).pack(side="left")
        tk.Button(top, text="◀ Previous", command=lambda: self.page(-1)).pack(side="left", padx=(12, 2))
        tk.Button(top, text="Next ▶", command=lambda: self.page(1)).pack(side="left")
        tk.Label(top, text="(type a number, or 0x1A for hex)", fg="#666666", font=(UI, 9)).pack(side="left", padx=8)
        frame = tk.Frame(self.tab_hex)
        frame.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.hex_text = tk.Text(frame, font=("Consolas", 10), height=12, wrap="none", state="disabled")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.hex_text.yview)
        self.hex_text.configure(yscrollcommand=sb.set)
        self.hex_text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    # ---------- state
    def set_enabled(self, on):
        state = "normal" if on else "disabled"
        self.save_as_btn.configure(state=state)
        self.save_btn.configure(state=state if self.dirty or not on else "disabled")
        for frame in (self.tab_find, self.tab_cmp, self.tab_hex):
            self.nb.tab(frame, state=state)
        if not on or not self.nb.select():
            self.nb.select(self.tab_find)

    def update_header(self):
        if self.data is None:
            self.file_label.configure(text="No save is open. Pick one of your Wolf RPG games on the left, or press "
                                           "'Open save…' and choose a file like SaveData01.sav.")
            self.note_label.configure(text="")
            return
        mark = "   ● unsaved changes" if self.dirty else ""
        self.file_label.configure(text=f"{self.path.name}  -  Wolf RPG save, {len(self.data):,} bytes{mark}")
        ratio = self.ratio
        self.note_label.configure(
            text=("This save looks compressed or encrypted, so numbers probably can't be found in it. You can still "
                  "back it up with 'Save as…'." if ratio < 0.02 else
                  "Whole numbers are stored as 4 bytes in most Wolf RPG saves; try 2 bytes if 4 finds nothing."))
        self.save_btn.configure(state="normal" if self.dirty else "disabled")

    # ---------- opening and saving
    def open_file(self, path):
        try:
            raw = Path(path).read_bytes()
        except OSError as e:
            self.say(f"The file can't be read ({e.strerror or e.__class__.__name__}).", error=True)
            return False
        if not raw:
            self.say("That file is empty.", error=True)
            return False
        if len(raw) > 64 * 1024 * 1024:
            self.say("That file is too big to be a save.", error=True)
            return False
        same_game = self.path is not None and Path(path).parent == self.path.parent
        self.data, self.original, self.path, self.dirty = bytearray(raw), raw, Path(path), False
        self.ratio = binsave.readable_ratio(raw)
        if same_game and self.hits:
            self.hits = [p for p in self.hits if p + self.width.get() <= len(self.data)]      # the search carries on
        else:
            self.hits = []
        self.diffs = []
        self.remember_dir(path)
        self.set_enabled(True)
        self.show_hits()
        self.cmp_tree.delete(*self.cmp_tree.get_children())
        self.cmp_label.configure(text="")
        self.hex_start = 0
        self.draw_hex()
        self.update_header()
        self.panel.set_active(self.path)
        try:
            self.tool.tabs_nb.select(self)
        except tk.TclError:
            pass
        self.say("Opened. Type the number you see in the game and press Find."
                 if not self.hits else f"Opened. {len(self.hits)} earlier matches kept - type the new number and press "
                                       "'Keep only matches'.")
        return True

    def save(self):
        if self.data is None or self.path is None:
            return
        self.write_to(self.path, first=True)

    def save_as(self):
        if self.data is None:
            return
        target = filedialog.asksaveasfilename(parent=self, title="Save the file as", initialdir=str(self.path.parent),
                                              initialfile=self.path.stem + "-edited" + self.path.suffix,
                                              defaultextension=self.path.suffix or ".sav")
        if target:
            self.write_to(Path(target), first=False)

    def write_to(self, target, first):
        target = Path(target)
        kept = self.keep_original(target) if first else None
        try:
            tmp = target.with_name(target.name + ".tmp")
            tmp.write_bytes(bytes(self.data))
            tmp.replace(target)
        except OSError as e:
            self.say(f"The file couldn't be written ({e.strerror or e.__class__.__name__}).", error=True)
            messagebox.showerror("Wolf RPG", f"The file couldn't be written ({e.strerror or e.__class__.__name__}).",
                                 parent=self)
            return False
        self.path, self.original, self.dirty = target, bytes(self.data), False
        self.update_header()
        self.panel.set_active(self.path)
        self.say("Saved." + (f" The original was kept as {kept.name}." if kept else ""))
        return True

    # ---------- find
    def reset_hits(self):
        self.hits = []
        self.show_hits()

    def parse_number(self, text):
        text = text.strip().replace(",", "").replace("_", "")
        try:
            return int(text, 0) if text.lower().lstrip("-").startswith("0x") else int(text)
        except ValueError:
            self.say("Type a whole number.", error=True)
            return None

    def search(self):
        if self.data is None:
            return
        value = self.parse_number(self.find_var.get())
        if value is None:
            return
        self.hits = binsave.find_int(self.data, value, self.width.get())
        self.show_hits()
        n = len(self.hits)
        self.say("Nothing found. Try 2 bytes, or check the number." if not n else
                 f"{n} position{'s' if n != 1 else ''} hold {value}." + (" Change it in the game, save, open the new "
                 "save here and press 'Keep only matches'." if n > 1 else ""), error=not n)

    def keep_matches(self):
        if self.data is None:
            return
        if not self.hits:
            self.say("Press Find first, then change the number in the game and come back.", error=True)
            return
        value = self.parse_number(self.find_var.get())
        if value is None:
            return
        self.hits = binsave.narrow(self.data, self.hits, value, self.width.get())
        self.show_hits()
        n = len(self.hits)
        self.say("No position holds that number any more. Press Find to start again." if not n else
                 f"{n} position{'s' if n != 1 else ''} left.", error=not n)

    def show_hits(self):
        self.hit_tree.delete(*self.hit_tree.get_children())
        w = self.width.get()
        if self.data is not None:
            for p in self.hits[:2000]:
                try:
                    v = binsave.read_int(self.data, p, w)
                except binsave.BinError:
                    continue
                self.hit_tree.insert("", "end", iid=str(p), values=(f"{p}  (0x{p:X})", v))
        n = len(self.hits)
        self.hit_label.configure(text=f"{n} position{'s' if n != 1 else ''}" + (" (first 2000 shown)" if n > 2000 else "")
                                 if n else "")
        self.hit_selected()

    def hit_selected(self):
        sel = self.hit_tree.selection()
        self.set_btn.configure(state="normal" if sel else "disabled")
        if sel:
            self.new_var.set(str(self.hit_tree.item(sel[0], "values")[1]))

    def set_hit(self):
        sel = self.hit_tree.selection()
        if not sel or self.data is None:
            return
        value = self.parse_number(self.new_var.get())
        if value is None:
            return
        pos = int(sel[0])
        try:
            binsave.set_int(self.data, pos, value, self.width.get())
        except binsave.BinError as e:
            self.say(str(e), error=True)
            return
        self.mark_dirty()
        self.hit_tree.set(sel[0], "value", binsave.read_int(self.data, pos, self.width.get()))
        self.draw_hex()
        self.say(f"Position {pos} is now {value}. Press Save to write the file.")

    def show_hit_in_hex(self):
        sel = self.hit_tree.selection()
        if sel:
            self.hex_start = max(0, int(sel[0]) // 16 * 16 - 16 * 4)
            self.draw_hex()
            self.nb.select(self.tab_hex)

    # ---------- compare
    def compare_dialog(self):
        if self.data is None:
            return
        other = filedialog.askopenfilename(parent=self, title="Pick the other save", initialdir=str(self.path.parent),
                                           filetypes=self.OPEN_TYPES)
        if other:
            self.compare_with(other)

    def compare_with(self, other):
        try:
            raw = Path(other).read_bytes()
        except OSError as e:
            self.say(f"The file can't be read ({e.strerror or e.__class__.__name__}).", error=True)
            return False
        w = self.width.get()
        self.diffs = binsave.diff_ints(bytes(self.data), raw, w)
        self.cmp_tree.delete(*self.cmp_tree.get_children())
        for p, a, b in self.diffs[:2000]:
            self.cmp_tree.insert("", "end", iid=str(p), values=(f"{p}  (0x{p:X})", a, b))
        n = len(self.diffs)
        self.cmp_label.configure(text=f"{n} number{'s' if n != 1 else ''} differ" + (" (first 2000 shown)" if n > 2000 else "")
                                 + f"  -  compared as {w}-byte numbers" + ("; the files are different sizes" if len(raw) != len(self.data) else ""))
        self.cmp_selected()
        self.say("Nothing is different between the two saves." if not n else
                 "Look for the row that matches what changed in the game (like the gold going from 100 to 150).",
                 error=not n)
        return True

    def cmp_selected(self):
        sel = self.cmp_tree.selection()
        self.cmp_btn.configure(state="normal" if sel else "disabled")
        if sel:
            self.cmp_var.set(str(self.cmp_tree.item(sel[0], "values")[2]))

    def set_cmp(self):
        sel = self.cmp_tree.selection()
        if not sel or self.data is None:
            return
        value = self.parse_number(self.cmp_var.get())
        if value is None:
            return
        pos = int(sel[0])
        try:
            binsave.set_int(self.data, pos, value, self.width.get())
        except binsave.BinError as e:
            self.say(str(e), error=True)
            return
        self.mark_dirty()
        self.cmp_tree.set(sel[0], "mine", binsave.read_int(self.data, pos, self.width.get()))
        self.draw_hex()
        self.say(f"Position {pos} is now {value}. Press Save to write the file.")

    def cmp_to_hits(self):
        if not self.diffs:
            return
        self.hits = [p for p, _a, _b in self.diffs]
        self.show_hits()
        self.nb.select(self.tab_find)
        self.say(f"{len(self.hits)} positions copied to Find a value.")

    # ---------- hex
    def draw_hex(self):
        self.hex_text.configure(state="normal")
        self.hex_text.delete("1.0", "end")
        if self.data is not None:
            self.hex_text.insert("1.0", "\n".join(binsave.hex_rows(self.data, self.hex_start, self.HEX_ROWS)))
        self.hex_text.configure(state="disabled")

    def goto(self):
        value = self.parse_number(self.goto_var.get())
        if value is None or self.data is None:
            return
        self.hex_start = max(0, min(value, max(0, len(self.data) - 1)) // 16 * 16)
        self.draw_hex()

    def page(self, direction):
        if self.data is None:
            return
        step = 16 * self.HEX_ROWS
        self.hex_start = max(0, min(self.hex_start + direction * step, max(0, (len(self.data) - 1) // 16 * 16)))
        self.draw_hex()
