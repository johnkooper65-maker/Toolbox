"""Game launcher: a Launcher tab (add your games - RPG Maker, Ren'Py, Unity, Unreal, Godot, Wolf RPG - and start them
from one place), an RPG Maker save editor, a Ren'Py save editor and a Wolf RPG save tab (see game_saves_tabs).
The RPG Maker tab opens a save of any RPG Maker (2000/2003 .lsd, XP .rxdata, VX .rvdata, VX Ace .rvdata2, MV .rpgsave, MZ .rmmzsave), changes gold, party members, items, switches and
variables (or anything else in the 'All data' tab), and saves it. The first save also keeps a '<file>.bak' copy of the original next to it.
Works offline: the file never leaves the computer. Games added in the Launcher are listed beside the editor: click one
and its newest save opens."""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import gameengines as ge
from toolbox_app import rpgm
from toolbox_app import system
from toolbox_app.core import COMBINE_KEY, BaseTool, load_config, save_config
from toolbox_app.theme import PALETTES
from toolbox_app.tools.game_panel import GamePanel
from toolbox_app.tools.game_saves_tabs import RenpyTab, WolfTab
from toolbox_app.tools.rpgm_launcher_tab import RpgmLauncherTab

SETTINGS_KEY = "rpgm_ui"
UI = "Segoe UI"
KINDS = (("items", "Items"), ("weapons", "Weapons"), ("armors", "Armor"))


class RpgmEditorTool(BaseTool):
    TITLE = "Game launcher"
    TABS = [("launcher", "Launcher"), ("saves", "RPG Maker saves"), ("renpy", "Ren'Py saves"), ("wolf", "Wolf RPG saves")]

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.pal = PALETTES["dark"]
        self.path = None               # the file that is open
        self.fmt = None
        self.data = None               # the save, as Python objects
        self.dirty = False
        self.names = {k: {} for k in ("items", "weapons", "armors", "actors", "switches", "variables")}
        self.data_dir = None
        self.tree_paths = {}           # iid in the "All data" tree -> path of keys
        # The Launcher comes first; the Save editor is the second tab, with the list of added games on its left.
        self.tabs_nb = ttk.Notebook(self.body)
        self.tabs_nb.pack(fill="both", expand=True)
        self.launcher_tab = RpgmLauncherTab(self.tabs_nb, self)
        self.saves_tab = tk.Frame(self.tabs_nb)
        self.tabs_nb.add(self.launcher_tab, text="  Launcher  ")
        self.tabs_nb.add(self.saves_tab, text="  RPG Maker saves  ")
        self.renpy_tab = RenpyTab(self.tabs_nb, self)
        self.wolf_tab = WolfTab(self.tabs_nb, self)
        self.tabs_nb.add(self.renpy_tab, text="  Ren'Py saves  ")
        self.tabs_nb.add(self.wolf_tab, text="  Wolf RPG saves  ")
        tabs = [("launcher", self.launcher_tab), ("saves", self.saves_tab),
                ("renpy", self.renpy_tab), ("wolf", self.wolf_tab)]
        self.emu = None
        if system.get_setting(COMBINE_KEY, False):
            # 'Combine the Game launcher and EmuTool': EmuTool and RetroAchievements become two more tabs here
            from toolbox_app.tools.emutool import EmuTool
            self.emu = EmuTool(self.body, self.go_back, host_nb=self.tabs_nb)
            tabs += self.emu.embedded_tabs
        self.register_tabs(self.tabs_nb, tabs)
        self.panel = GamePanel(self.saves_tab, self, engine=ge.RPGM)
        self.panel.pack(side="left", fill="y", padx=(10, 0), pady=(10, 6))
        self.launcher_tab.on_games_changed = self.panel_refresh
        editor = tk.Frame(self.saves_tab)
        editor.pack(side="left", fill="both", expand=True)
        b = editor

        # --- file bar
        bar = tk.Frame(b)
        bar.pack(fill="x", padx=10, pady=(10, 4))
        tk.Button(bar, text="Open save…", font=(UI, 10, "bold"), padx=10, command=self.open_dialog).pack(side="left")
        self.save_btn = tk.Button(bar, text="Save", command=self.save, state="disabled")
        self.save_btn.pack(side="left", padx=(6, 0))
        self.save_as_btn = tk.Button(bar, text="Save as…", command=self.save_as, state="disabled")
        self.save_as_btn.pack(side="left", padx=6)
        self.names_btn = tk.Button(bar, text="Game folder…", command=self.pick_game_folder, state="disabled")
        self.names_btn.pack(side="left")
        self.file_label = tk.Label(b, anchor="w", justify="left", wraplength=720, text="")
        self.file_label.pack(fill="x", padx=10)
        self.note_label = tk.Label(b, anchor="w", justify="left", wraplength=720, fg="#666666", font=(UI, 9), text="")
        self.note_label.pack(fill="x", padx=10, pady=(0, 4))
        self.msg = tk.Label(b, anchor="w", justify="left", wraplength=720, text="", fg="#2e8b57")
        self.msg.pack(fill="x", padx=10)

        # --- the tabs
        self.nb = ttk.Notebook(b)
        self.nb.pack(fill="both", expand=True, padx=10, pady=(4, 6))
        self.tab_party = tk.Frame(self.nb)
        self.tab_chars = tk.Frame(self.nb)
        self.tab_items = tk.Frame(self.nb)
        self.tab_switches = tk.Frame(self.nb)
        self.tab_vars = tk.Frame(self.nb)
        self.tab_all = tk.Frame(self.nb)
        for frame, label in ((self.tab_party, "Party"), (self.tab_chars, "Characters"), (self.tab_items, "Inventory"),
                             (self.tab_switches, "Switches"), (self.tab_vars, "Variables"), (self.tab_all, "All data")):
            self.nb.add(frame, text=label)
        self.build_party()
        self.build_chars()
        self.build_items()
        self.build_flags(self.tab_switches, "switches")
        self.build_flags(self.tab_vars, "variables")
        self.build_all()

        tk.Label(b, anchor="w", justify="left", wraplength=720, fg="#666666", font=(UI, 9),
                 text="Close the game before you save, then load the save again in the game. Edits can break a "
                      "playthrough (a wrong switch can skip a story part), which is why the original file is kept "
                      "as '.bak' the first time you save. Typical save folders: <game>/www/save (MV) or "
                      "<game>/save (MZ)."
                 ).pack(fill="x", padx=10, pady=(0, 10))
        self.set_enabled(False)
        self.update_header()
        self.panel.refresh()
        self.start_polling()

    # ---------- small helpers
    def apply_theme_extras(self, pal):
        self.pal = pal
        if self.emu is not None:
            self.emu.apply_theme_extras(pal)
        self.launcher_tab.apply_theme_extras(pal)
        self.panel.apply_look()
        self.renpy_tab.apply_look()
        self.wolf_tab.apply_look()

    def tab_label(self, tab_id):
        return {"emutool": "EmuTool", "emu_ra": "RetroAchievements"}.get(tab_id) or super().tab_label(tab_id)

    def handle_message(self, msg):
        if msg and msg[0] == "rpgm_played":
            self.launcher_tab.played(*msg[1:])

    # ---------- the games beside the editor
    def panel_refresh(self):
        self.panel.refresh()
        self.renpy_tab.refresh_games()
        self.wolf_tab.refresh_games()

    def editor_tab_for(self, engine):
        """(tab frame, its game panel) of the save editor for this engine, or (None, None)."""
        return {ge.RPGM: (self.saves_tab, self.panel), ge.RENPY: (self.renpy_tab, self.renpy_tab.panel),
                ge.WOLF: (self.wolf_tab, self.wolf_tab.panel)}.get(engine, (None, None))

    def open_game_saves(self, game_path):
        """Show this game's saves in the save editor of its engine and open the newest one. False when the engine
        has no save editor."""
        tab, panel = self.editor_tab_for(self.launcher_tab.library.engine_of(game_path))
        if tab is None:
            return False
        self.tabs_nb.select(tab)
        panel.expanded = None
        panel.click_game(game_path)
        return True

    def pick_save_folder(self, game_path):
        """Let the person say where a game keeps its saves (for games that keep them somewhere Toolbox can't tell)."""
        lib = self.launcher_tab.library
        d = filedialog.askdirectory(parent=self, title="Choose the folder this game keeps its saves in")
        if not d:
            return False
        folders = lib.save_folders(game_path)
        if d not in folders:
            folders.append(d)
        lib.set_save_folders(game_path, folders)
        self.panel_refresh()
        return True

    def open_save_from_panel(self, save_path):
        if not self.confirm_discard():
            return False
        return self.open_file(save_path)

    def say(self, text, error=False):
        self.msg.configure(text=text, fg="#e5484d" if error else "#2e8b57")

    def last_dir(self):
        saved = load_config().get(SETTINGS_KEY)
        d = saved.get("dir") if isinstance(saved, dict) else None
        return d if d and Path(d).is_dir() else str(Path.home())

    def set_enabled(self, on):
        state = "normal" if on else "disabled"
        self.save_as_btn.configure(state=state)
        self.save_btn.configure(state=state if self.dirty or not on else "disabled")
        self.names_btn.configure(state=state)
        for frame in (self.tab_party, self.tab_chars, self.tab_items, self.tab_switches, self.tab_vars, self.tab_all):
            self.nb.tab(frame, state=state)
        if not on:
            self.nb.select(self.tab_party)

    def update_header(self):
        if self.path is None:
            self.file_label.configure(text="No save is open. Pick one of your games on the left, or press 'Open save…' and "
                                           "choose a save: file1.rpgsave (MV), file1.rmmzsave (MZ), Save1.rvdata2 (VX Ace), Save1.rvdata (VX), "
                                           "Save1.rxdata (XP) or Save01.lsd (2000/2003).")
            self.note_label.configure(text="")
            return
        mark = "   ● unsaved changes" if self.dirty else ""
        self.file_label.configure(text=f"{self.path.name}  -  {rpgm.FORMAT_LABELS.get(self.fmt, self.fmt)}{mark}")
        self.note_label.configure(
            text=("Names of items, characters and switches come from the game's data folder." if self.data_dir else
                  "Only ids are shown, because the game's data folder wasn't found next to the save. "
                  "Press 'Game folder…' and pick the game's 'data' folder to see names."))
        self.save_btn.configure(state="normal" if self.dirty else "disabled")

    def mark_dirty(self):
        self.dirty = True
        self.update_header()

    def name_of(self, kind, i):
        return self.names.get(kind, {}).get(i, "")

    # ---------- opening and saving
    def open_dialog(self):
        if not self.confirm_discard():
            return
        path = filedialog.askopenfilename(
            parent=self, title="Open an RPG Maker save", initialdir=self.last_dir(),
            filetypes=[("RPG Maker saves", "*.rpgsave *.rmmzsave *.rxdata *.rvdata *.rvdata2 *.lsd *.json"), ("All files", "*.*")])
        if path:
            self.open_file(path)

    def needs_saving(self):
        return bool(self.dirty and self.data is not None) or self.renpy_tab.needs_saving() or self.wolf_tab.needs_saving()

    def save_for_close(self):
        ok = True
        if self.dirty and self.data is not None:
            if self.path is None:
                ok = False
            else:
                self.save()
                ok = not self.dirty
        return self.renpy_tab.save_for_close() and self.wolf_tab.save_for_close() and ok

    def confirm_discard(self):
        if not self.dirty:
            return True
        return messagebox.askyesno("Unsaved changes", "You have unsaved changes. Open another file anyway?", parent=self)

    def open_file(self, path):
        try:
            data, fmt = rpgm.load_file(path)
        except rpgm.SaveError as e:
            self.say(str(e), error=True)
            messagebox.showerror("RPG Maker", str(e), parent=self)
            return False
        if not isinstance(data, dict):
            self.say("This file doesn't look like an RPG Maker save (no game data in it).", error=True)
            return False
        self.path, self.fmt, self.data, self.dirty = Path(path), fmt, data, False
        save_config({SETTINGS_KEY: {"dir": str(self.path.parent)}})
        self.data_dir = rpgm.find_data_dir(self.path)
        self.names = rpgm.load_names(self.data_dir) if self.data_dir else {k: {} for k in self.names}
        self.set_enabled(True)
        self.refresh_all()
        self.update_header()
        self.panel.set_active(self.path)
        try:
            self.tabs_nb.select(self.saves_tab)             # a save sent here (or picked from the list) is shown right away
        except tk.TclError:
            pass
        self.say("Opened. Change what you like, then press Save.")
        return True

    def pick_game_folder(self):
        d = filedialog.askdirectory(parent=self, title="Pick the game's 'data' folder (the one with System.json)",
                                    initialdir=str(self.path.parent) if self.path else self.last_dir())
        if not d:
            return
        if not (Path(d) / "System.json").is_file() and not rpgm._ruby_file(Path(d), "System"):
            self.say("That folder has no System file in it. Pick the game's 'data' folder.", error=True)
            return
        self.data_dir = Path(d)
        self.names = rpgm.load_names(self.data_dir)
        self.refresh_all()
        self.update_header()
        self.say("Names loaded.")

    def save(self):
        if self.data is None or self.path is None:
            return
        self.write_to(self.path)

    def save_as(self):
        if self.data is None:
            return
        ext = {"mv": ".rpgsave", "mz": ".rmmzsave", "mzbin": ".rmmzsave", "xp": ".rxdata", "vx": ".rvdata",
               "vxa": ".rvdata2", "lsd": ".lsd"}.get(self.fmt, ".json")
        target = filedialog.asksaveasfilename(parent=self, title="Save the file as", initialdir=str(self.path.parent),
                                              initialfile=self.path.stem + "-edited" + ext, defaultextension=ext)
        if target:
            self.write_to(Path(target))

    def write_to(self, target):
        try:
            kept = rpgm.save_file(target, self.data, self.fmt)
        except rpgm.SaveError as e:
            self.say(str(e), error=True)
            messagebox.showerror("RPG Maker", str(e), parent=self)
            return
        self.path, self.dirty = Path(target), False
        self.update_header()
        self.say("Saved." + (f" The original was kept as {kept.name}." if kept else ""))

    # ---------- generic: a number/text entry row
    def entry_row(self, parent, label, row, width=14):
        tk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=3)
        var = tk.StringVar()
        e = tk.Entry(parent, textvariable=var, width=width)
        e.grid(row=row, column=1, sticky="w", padx=(8, 0), ipady=2)
        return var

    @staticmethod
    def whole(text, what, low=None):
        """A whole number from text, or ValueError with a friendly message."""
        try:
            value = int(str(text).strip().replace(",", ""))
        except ValueError:
            raise ValueError(f"{what} must be a whole number.") from None
        if low is not None and value < low:
            raise ValueError(f"{what} can't be below {low}.")
        return value

    # ---------- Party
    def build_party(self):
        f = tk.Frame(self.tab_party)
        f.pack(fill="x", padx=12, pady=12)
        self.gold_var = self.entry_row(f, "Gold", 0)
        self.steps_var = self.entry_row(f, "Steps", 1)
        tk.Button(f, text="Max gold (99,999,999)", font=(UI, 9),
                  command=lambda: self.gold_var.set("99999999")).grid(row=0, column=2, padx=8)
        tk.Button(f, text="Apply", font=(UI, 10, "bold"), padx=14, command=self.apply_party).grid(
            row=2, column=1, sticky="w", padx=(8, 0), pady=(10, 0))
        tk.Label(self.tab_party, anchor="w", justify="left", wraplength=640, fg="#666666", font=(UI, 9),
                 text="Gold is capped at 99,999,999 by default in RPG Maker, and a few games change that cap.").pack(
            fill="x", padx=12)

    def load_party(self):
        p = rpgm.party(self.data)
        self.gold_var.set(str(int(rpgm.get_number(p, "_gold"))))
        self.steps_var.set(str(int(rpgm.get_number(p, "_steps"))))

    def apply_party(self):
        try:
            gold = self.whole(self.gold_var.get(), "Gold", 0)
            steps = self.whole(self.steps_var.get(), "Steps", 0)
        except ValueError as e:
            self.say(str(e), error=True)
            return
        p = self.data.get("party")
        if not isinstance(p, dict):
            self.say("This save has no party in it.", error=True)
            return
        p["_gold"], p["_steps"] = gold, steps
        self.mark_dirty()
        self.say("Gold and steps changed. Press Save to write the file.")

    # ---------- Characters
    def build_chars(self):
        left = tk.Frame(self.tab_chars)
        left.pack(side="left", fill="y", padx=(12, 6), pady=12)
        self.char_list = tk.Listbox(left, width=24, height=14, exportselection=False)
        self.char_list.pack(side="left", fill="y")
        self.char_list.bind("<<ListboxSelect>>", lambda e: self.load_char())
        right = tk.Frame(self.tab_chars)
        right.pack(side="left", fill="both", expand=True, padx=(6, 12), pady=12)
        self.char_vars = {}
        fields = [("name", "Name"), ("nickname", "Nickname"), ("level", "Level"), ("exp", "Experience"),
                  ("hp", "HP now"), ("mp", "MP now"), ("tp", "TP now")]
        for r, (key, label) in enumerate(fields):
            self.char_vars[key] = self.entry_row(right, label, r, width=22 if key in ("name", "nickname") else 14)
        tk.Label(right, text="Permanent stat bonuses", font=(UI, 10, "bold")).grid(
            row=len(fields), column=0, columnspan=3, sticky="w", pady=(10, 2))
        self.param_rows = []
        for i, label in enumerate(rpgm.PARAM_NAMES):
            self.char_vars[f"p{i}"] = self.entry_row(right, label, len(fields) + 1 + i)
            self.param_rows.append(right.grid_slaves(row=len(fields) + 1 + i))
        self.char_btn = tk.Button(right, text="Apply to this character", font=(UI, 10, "bold"), padx=12,
                                  command=self.apply_char)
        self.char_btn.grid(row=len(fields) + 10, column=1, sticky="w", padx=(8, 0), pady=(10, 0))
        tk.Label(right, anchor="w", justify="left", wraplength=360, fg="#666666", font=(UI, 9),
                 text="HP/MP are their current values: the game limits them to the real maximum when you load. "
                      "To raise the maximum use the stat bonuses (Max HP, Attack...)."
                 ).grid(row=len(fields) + 11, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.char_ids = []

    def load_chars(self):
        keep = self.char_list.curselection()
        self.char_list.delete(0, "end")
        self.char_ids = []
        for i, a in rpgm.actors(self.data):
            label = a.get("_name") or self.name_of("actors", i) or f"Actor {i}"
            self.char_list.insert("end", f"{i}: {label}")
            self.char_ids.append(i)
        if self.char_ids:
            self.char_list.selection_set(keep[0] if keep and keep[0] < len(self.char_ids) else 0)
        self.load_char()

    def current_actor(self):
        sel = self.char_list.curselection()
        if not sel:
            return None
        wanted = self.char_ids[sel[0]]
        return next((a for i, a in rpgm.actors(self.data) if i == wanted), None)

    def load_char(self):
        a = self.current_actor()
        state = "normal" if a is not None else "disabled"
        self.char_btn.configure(state=state)
        for key, var in self.char_vars.items():
            var.set("")
        if a is None:
            return
        v = self.char_vars
        v["name"].set(str(a.get("_name", "")))
        v["nickname"].set(str(a.get("_nickname", "")))
        v["level"].set(str(int(rpgm.get_number(a, "_level"))))
        v["exp"].set(str(int(rpgm.actor_exp(a)[0])))
        for key in ("hp", "mp", "tp"):
            v[key].set(str(int(rpgm.get_number(a, "_" + key))))
        names = rpgm.param_names(a)
        for i, rows in enumerate(self.param_rows):                  # older RPG Maker versions have 6 stats with other names
            for w in rows:
                if int(w.grid_info().get("column", 0)) == 0:
                    w.configure(text=names[i] if i < len(names) else "")
                if i >= len(names):
                    w.grid_remove()
                else:
                    w.grid()
        for i, value in enumerate(rpgm.param_plus(a)):
            v[f"p{i}"].set(str(int(value)))

    def apply_char(self):
        a = self.current_actor()
        if a is None:
            return
        v = self.char_vars
        try:
            level = self.whole(v["level"].get(), "Level", 1)
            exp = self.whole(v["exp"].get(), "Experience", 0)
            hp = self.whole(v["hp"].get(), "HP", 0)
            mp = self.whole(v["mp"].get(), "MP", 0)
            tp = self.whole(v["tp"].get(), "TP", 0)
            plus = [self.whole(v[f"p{i}"].get(), name) for i, name in enumerate(rpgm.param_names(a))]
        except ValueError as e:
            self.say(str(e), error=True)
            return
        a["_name"] = v["name"].get()
        if "_nickname" in a:
            a["_nickname"] = v["nickname"].get()
        a["_level"] = level
        for what, value in (("hp", hp), ("mp", mp), ("tp", tp)):       # not every RPG Maker version has every value
            key = rpgm.actor_key(a, what) or ("_" + what if "_name" in a and "_paramPlus" in a and len(a["_paramPlus"]) == 8 else None)
            if key:
                a[key] = value
        rpgm.set_actor_exp(a, exp)
        for i, value in enumerate(plus):
            rpgm.set_param_plus(a, i, value)
        self.mark_dirty()
        self.load_chars()
        self.say("Character changed. Press Save to write the file.")

    # ---------- Inventory
    def build_items(self):
        top = tk.Frame(self.tab_items)
        top.pack(fill="x", padx=12, pady=(12, 4))
        self.kind_var = tk.StringVar(value="items")
        for key, label in KINDS:
            tk.Radiobutton(top, text=label, value=key, variable=self.kind_var, command=self.load_items).pack(side="left", padx=(0, 10))
        frame = tk.Frame(self.tab_items)
        frame.pack(fill="both", expand=True, padx=12)
        self.item_tree = ttk.Treeview(frame, columns=("id", "name", "count"), show="headings", height=9, selectmode="browse")
        for col, (label, width, anchor) in {"id": ("ID", 60, "e"), "name": ("Name", 300, "w"), "count": ("Amount", 90, "e")}.items():
            self.item_tree.heading(col, text=label)
            self.item_tree.column(col, width=width, anchor=anchor)
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.item_tree.yview)
        self.item_tree.configure(yscrollcommand=sb.set)
        self.item_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.item_tree.bind("<<TreeviewSelect>>", lambda e: self.item_selected())
        row = tk.Frame(self.tab_items)
        row.pack(fill="x", padx=12, pady=(6, 0))
        tk.Label(row, text="Amount").pack(side="left")
        self.count_var = tk.StringVar()
        ce = tk.Entry(row, textvariable=self.count_var, width=8)
        ce.pack(side="left", padx=6, ipady=2)
        ce.bind("<Return>", lambda e: self.set_selected_count())
        self.set_count_btn = tk.Button(row, text="Set amount", command=self.set_selected_count, state="disabled")
        self.set_count_btn.pack(side="left")
        self.max_btn = tk.Button(row, text="Set all to 99", command=self.max_all)
        self.max_btn.pack(side="left", padx=6)
        add = tk.Frame(self.tab_items)
        add.pack(fill="x", padx=12, pady=(6, 12))
        tk.Label(add, text="Add by ID").pack(side="left")
        self.add_id_var, self.add_count_var = tk.StringVar(), tk.StringVar(value="1")
        tk.Entry(add, textvariable=self.add_id_var, width=7).pack(side="left", padx=6, ipady=2)
        tk.Label(add, text="amount").pack(side="left")
        tk.Entry(add, textvariable=self.add_count_var, width=6).pack(side="left", padx=6, ipady=2)
        tk.Button(add, text="Add", command=self.add_item).pack(side="left")
        self.add_name = tk.Label(add, text="", fg="#666666", font=(UI, 9))
        self.add_name.pack(side="left", padx=8)
        self.add_id_var.trace_add("write", lambda *a: self.show_add_name())

    def load_items(self):
        kind = self.kind_var.get()
        keep = self.item_tree.selection()
        self.item_tree.delete(*self.item_tree.get_children())
        for item_id, count in rpgm.inventory(self.data, kind):
            self.item_tree.insert("", "end", iid=str(item_id),
                                  values=(item_id, self.name_of(kind, item_id) or "(unknown)", count))
        if keep and self.item_tree.exists(keep[0]):
            self.item_tree.selection_set(keep[0])
        self.item_selected()

    def item_selected(self):
        sel = self.item_tree.selection()
        self.set_count_btn.configure(state="normal" if sel else "disabled")
        if sel:
            self.count_var.set(str(self.item_tree.item(sel[0], "values")[2]))

    def set_selected_count(self):
        sel = self.item_tree.selection()
        if not sel:
            return
        try:
            count = self.whole(self.count_var.get(), "The amount", 0)
        except ValueError as e:
            self.say(str(e), error=True)
            return
        rpgm.set_inventory(self.data, self.kind_var.get(), int(sel[0]), count)
        self.mark_dirty()
        self.load_items()
        self.say("Amount changed. Press Save to write the file." if count else "Removed. Press Save to write the file.")

    def max_all(self):
        kind = self.kind_var.get()
        rows = rpgm.inventory(self.data, kind)
        if not rows:
            return
        for item_id, _ in rows:
            rpgm.set_inventory(self.data, kind, item_id, 99)
        self.mark_dirty()
        self.load_items()
        self.say(f"{len(rows)} entries set to 99. Press Save to write the file.")

    def show_add_name(self):
        text = self.add_id_var.get().strip()
        name = self.name_of(self.kind_var.get(), int(text)) if text.isdigit() else ""
        self.add_name.configure(text=name)

    def add_item(self):
        try:
            item_id = self.whole(self.add_id_var.get(), "The ID", 1)
            count = self.whole(self.add_count_var.get(), "The amount", 1)
            rpgm.set_inventory(self.data, self.kind_var.get(), item_id, count)
        except (ValueError, rpgm.SaveError) as e:
            self.say(str(e), error=True)
            return
        self.mark_dirty()
        self.load_items()
        if self.item_tree.exists(str(item_id)):
            self.item_tree.selection_set(str(item_id))
            self.item_tree.see(str(item_id))
        self.say("Added. Press Save to write the file.")

    # ---------- Switches and variables
    def build_flags(self, tab, key):
        top = tk.Frame(tab)
        top.pack(fill="x", padx=12, pady=(12, 4))
        tk.Label(top, text="Search").pack(side="left")
        search = tk.StringVar()
        e = tk.Entry(top, textvariable=search, width=24)
        e.pack(side="left", padx=6, ipady=2)
        if key == "switches":
            only = tk.BooleanVar(value=False)
            tk.Checkbutton(top, text="Only the ones that are on", variable=only,
                           command=lambda: self.load_flags(key)).pack(side="left", padx=8)
        else:
            only = None
        frame = tk.Frame(tab)
        frame.pack(fill="both", expand=True, padx=12)
        tree = ttk.Treeview(frame, columns=("id", "name", "value"), show="headings", height=9, selectmode="browse")
        for col, (label, width, anchor) in {"id": ("ID", 60, "e"), "name": ("Name", 300, "w"), "value": ("Value", 140, "w")}.items():
            tree.heading(col, text=label)
            tree.column(col, width=width, anchor=anchor)
        sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        row = tk.Frame(tab)
        row.pack(fill="x", padx=12, pady=(6, 12))
        value_var = tk.StringVar()
        if key == "switches":
            btn = tk.Button(row, text="Turn on / off", state="disabled", command=lambda: self.toggle_switch())
            btn.pack(side="left")
        else:
            tk.Label(row, text="New value").pack(side="left")
            ve = tk.Entry(row, textvariable=value_var, width=18)
            ve.pack(side="left", padx=6, ipady=2)
            ve.bind("<Return>", lambda e: self.set_variable())
            btn = tk.Button(row, text="Set value", state="disabled", command=lambda: self.set_variable())
            btn.pack(side="left")
        hold = {"tree": tree, "search": search, "only": only, "btn": btn, "value": value_var}
        if key == "switches":
            self.sw = hold
        else:
            self.var = hold
        search.trace_add("write", lambda *a, k=key: self.load_flags(k))
        tree.bind("<<TreeviewSelect>>", lambda e, k=key: self.flag_selected(k))

    def flag_rows(self, key):
        hold = self.sw if key == "switches" else self.var
        needle = hold["search"].get().strip().lower()
        only_on = bool(hold["only"].get()) if hold["only"] is not None else False
        values = rpgm.flags(self.data, key)
        rows = []
        for i, v in enumerate(values):
            if i == 0 or (v is None and not self.names[key].get(i)):
                continue
            name = self.names[key].get(i, "")
            if only_on and v is not True:
                continue
            if needle and needle not in name.lower() and needle not in str(i) and needle not in str(v).lower():
                continue
            rows.append((i, name, v))
        return rows

    def load_flags(self, key):
        if self.data is None:
            return
        hold = self.sw if key == "switches" else self.var
        tree = hold["tree"]
        keep = tree.selection()
        tree.delete(*tree.get_children())
        for i, name, v in self.flag_rows(key)[:5000]:
            shown = ("ON" if v else "off") if key == "switches" else ("" if v is None else str(v))
            tree.insert("", "end", iid=str(i), values=(i, name, shown))
        if keep and tree.exists(keep[0]):
            tree.selection_set(keep[0])
        self.flag_selected(key)

    def flag_selected(self, key):
        hold = self.sw if key == "switches" else self.var
        sel = hold["tree"].selection()
        hold["btn"].configure(state="normal" if sel else "disabled")
        if sel and key == "variables":
            hold["value"].set(str(hold["tree"].item(sel[0], "values")[2]))

    def toggle_switch(self):
        sel = self.sw["tree"].selection()
        if not sel:
            return
        i = int(sel[0])
        current = rpgm.flags(self.data, "switches")[i] if i < len(rpgm.flags(self.data, "switches")) else None
        rpgm.set_flag(self.data, "switches", i, not bool(current))
        self.mark_dirty()
        self.load_flags("switches")
        self.say(f"Switch {i} is now {'ON' if not current else 'off'}. Press Save to write the file.")

    def set_variable(self):
        sel = self.var["tree"].selection()
        if not sel:
            return
        i = int(sel[0])
        values = rpgm.flags(self.data, "variables")
        old = values[i] if i < len(values) else None
        try:
            rpgm.set_flag(self.data, "variables", i, rpgm.parse_value(self.var["value"].get(), like=old))
        except rpgm.SaveError as e:
            self.say(str(e), error=True)
            return
        self.mark_dirty()
        self.load_flags("variables")
        self.say(f"Variable {i} changed. Press Save to write the file.")

    # ---------- All data (the whole save as a tree)
    def build_all(self):
        top = tk.Frame(self.tab_all)
        top.pack(fill="x", padx=12, pady=(12, 4))
        tk.Label(top, text="Find").pack(side="left")
        self.find_var = tk.StringVar()
        fe = tk.Entry(top, textvariable=self.find_var, width=24)
        fe.pack(side="left", padx=6, ipady=2)
        fe.bind("<Return>", lambda e: self.find_next())
        tk.Button(top, text="Find next", command=self.find_next).pack(side="left")
        self.find_hits, self.find_pos, self.find_text = [], 0, ""
        frame = tk.Frame(self.tab_all)
        frame.pack(fill="both", expand=True, padx=12)
        self.all_tree = ttk.Treeview(frame, columns=("value",), height=10, selectmode="browse")
        self.all_tree.heading("#0", text="Name")
        self.all_tree.heading("value", text="Value")
        self.all_tree.column("#0", width=300)
        self.all_tree.column("value", width=300)
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.all_tree.yview)
        self.all_tree.configure(yscrollcommand=sb.set)
        self.all_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.all_tree.bind("<<TreeviewOpen>>", self.on_open_node)
        self.all_tree.bind("<<TreeviewSelect>>", lambda e: self.all_selected())
        row = tk.Frame(self.tab_all)
        row.pack(fill="x", padx=12, pady=(6, 12))
        tk.Label(row, text="Value").pack(side="left")
        self.all_value = tk.StringVar()
        ae = tk.Entry(row, textvariable=self.all_value, width=30)
        ae.pack(side="left", padx=6, ipady=2)
        ae.bind("<Return>", lambda e: self.set_all_value())
        self.all_set_btn = tk.Button(row, text="Set value", state="disabled", command=self.set_all_value)
        self.all_set_btn.pack(side="left")
        tk.Label(row, text="numbers, true/false and null work; anything else is text", fg="#666666",
                 font=(UI, 9)).pack(side="left", padx=8)

    def load_all(self):
        self.all_tree.delete(*self.all_tree.get_children())
        self.tree_paths = {}
        for label, key, child in rpgm.children(self.data):
            self.insert_node("", label, (key,), child)
        self.all_selected()

    def insert_node(self, parent, label, path, node):
        iid = self.all_tree.insert(parent, "end", text=label, values=(rpgm.summary(node),))
        self.tree_paths[iid] = path
        if rpgm.is_container(node) and len(node):
            self.all_tree.insert(iid, "end", iid=iid + "#stub", text="…")          # filled when opened
        return iid

    def on_open_node(self, event=None):
        iid = self.all_tree.focus()
        stub = iid + "#stub"
        if not iid or not self.all_tree.exists(stub):
            return
        self.all_tree.delete(stub)
        try:
            node = rpgm.get_path(self.data, self.tree_paths[iid])
        except (KeyError, IndexError, TypeError):
            return
        items = rpgm.children(node)
        for label, key, child in items[:3000]:
            self.insert_node(iid, label, self.tree_paths[iid] + (key,), child)
        if len(items) > 3000:
            self.all_tree.insert(iid, "end", text=f"… {len(items) - 3000} more not shown (use Find)", values=("",))

    def selected_node(self):
        sel = self.all_tree.selection()
        if not sel or sel[0] not in self.tree_paths:
            return None, None
        path = self.tree_paths[sel[0]]
        try:
            return path, rpgm.get_path(self.data, path)
        except (KeyError, IndexError, TypeError):
            return None, None

    def all_selected(self):
        path, node = self.selected_node()
        editable = path is not None and not rpgm.is_container(node)
        self.all_set_btn.configure(state="normal" if editable else "disabled")
        if not editable:
            self.all_value.set("")
        else:
            self.all_value.set(node if isinstance(node, str) else rpgm.summary(node))

    def set_all_value(self):
        path, node = self.selected_node()
        if path is None or rpgm.is_container(node):
            return
        value = rpgm.parse_value(self.all_value.get(), like=node)
        rpgm.set_path(self.data, path, value)
        sel = self.all_tree.selection()[0]
        self.all_tree.set(sel, "value", rpgm.summary(value))
        self.mark_dirty()
        self.refresh_quick_tabs()
        self.say("Value changed. Press Save to write the file.")

    def find_next(self):
        text = self.find_var.get().strip()
        if not text or self.data is None:
            return
        if text != self.find_text:
            self.find_text = text
            self.find_hits = rpgm.search(self.data, text)
            self.find_pos = 0
        if not self.find_hits:
            self.say("Nothing found.", error=True)
            return
        path = self.find_hits[self.find_pos % len(self.find_hits)]
        self.find_pos += 1
        self.reveal(path)
        self.say(f"Match {(self.find_pos - 1) % len(self.find_hits) + 1} of {len(self.find_hits)}"
                 + (" (first 500 shown)" if len(self.find_hits) >= 500 else ""))

    def reveal(self, path):
        """Open the tree down to `path` and select it."""
        iid = None
        for i in range(1, len(path) + 1):
            target = path[:i]
            siblings = self.all_tree.get_children(iid or "")
            found = next((c for c in siblings if self.tree_paths.get(c) == target), None)
            if found is None:
                return
            iid = found
            if i < len(path):
                self.all_tree.item(iid, open=True)
                self.all_tree.focus(iid)
                self.on_open_node()
        self.all_tree.selection_set(iid)
        self.all_tree.focus(iid)
        self.all_tree.see(iid)

    # ---------- refreshing
    def refresh_quick_tabs(self):
        self.load_party()
        self.load_chars()
        self.load_items()
        self.load_flags("switches")
        self.load_flags("variables")

    def refresh_all(self):
        self.refresh_quick_tabs()
        self.load_all()
        self.find_hits, self.find_text = [], ""
