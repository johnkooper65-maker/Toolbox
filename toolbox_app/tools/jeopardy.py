"""Jeopardy: build your own game board and play it with a host on a big animated screen.

  My games   every game you made: new, example, edit, play, duplicate, delete, export to one file, import from a file
  Edit       the title and look, the rules (timers, daily doubles, scoring), the teams, every round's board (categories x clues),
             each clue's question / answer / picture / daily double, and the final round
  Play       the animated board (tools/jeopardy_stage.py): tiles zoom open, the question types out, the card flips to the answer,
             scores count up, daily doubles and a final round with wagers, a podium at the end

The rules and the files are in jeopardy_engine.py."""
import copy
import os
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from toolbox_app import jeopardy_engine as je, theme
from toolbox_app.core import BaseTool, log_error

PICTURE_TYPES = [("Pictures", "*.png *.jpg *.jpeg *.gif *.webp *.bmp"), ("All files", "*.*")]
GAME_TYPES = [("Jeopardy game", "*" + je.EXT), ("Plain text game (no pictures)", "*.json"), ("All files", "*.*")]


class JeopardyTool(BaseTool):
    TITLE = "Jeopardy"
    TABS = [("games", "My games"), ("edit", "Edit"), ("play", "Play")]
    # Tests (and nothing else) change these:
    library_factory = staticmethod(lambda: je.Library())
    ask_import = None            # (tool) -> path
    ask_export = None            # (tool, default name) -> path
    ask_picture = None           # (tool) -> path
    ask_score = None             # (tool, team name, old score) -> int | None
    confirm = None               # (tool, title, text) -> bool

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        self.lib = self.library_factory()
        self.game = None                 # the game in the editor
        self.dirty = False
        self.sel = None                  # (cat, row) selected in the editor
        self.round_i = 0
        self._loading = False
        self.ids = []
        self.cell_buttons = {}
        self.status_text = ""
        self.pal = None
        self.stage = None
        self._build()
        self.refresh_games()

    # ------------------------------------------------------------------ building
    def _build(self):
        nb = ttk.Notebook(self.body)
        nb.pack(fill="both", expand=True, padx=4, pady=(4, 0))
        self.tab_games, self.tab_edit, self.tab_play = tk.Frame(nb), tk.Frame(nb), tk.Frame(nb)
        nb.add(self.tab_games, text="  My games  ")
        nb.add(self.tab_edit, text="  Edit  ")
        nb.add(self.tab_play, text="  Play  ")
        self.notebook = nb
        self.register_tabs(nb, [("games", self.tab_games), ("edit", self.tab_edit), ("play", self.tab_play)])
        self._build_games()
        self._build_editor()
        self._build_play()

    def _label(self, parent, text, **kw):
        return tk.Label(parent, text=text, anchor="w", **kw)

    # ---- My games
    def _build_games(self):
        f = self.tab_games
        card = tk.Frame(f)
        card._card = True
        card.pack(fill="x", padx=10, pady=(10, 6))
        inner = tk.Frame(card)
        inner.pack(fill="x", padx=14, pady=10)
        self._label(inner, "Make a new game", font=("Segoe UI", 11, "bold")).grid(row=0, column=0, columnspan=8, sticky="w")
        self.new_title = tk.StringVar(value="My Jeopardy game")
        self.new_cats, self.new_rows, self.new_teams, self.new_rounds = (tk.IntVar(value=v) for v in (6, 5, 3, 1))
        tk.Entry(inner, textvariable=self.new_title, width=28).grid(row=1, column=0, sticky="w", pady=(6, 0), padx=(0, 10))
        col = 1
        for label, var, lo, hi in (("Categories", self.new_cats, 1, je.MAX_CATS), ("Clues each", self.new_rows, 1, je.MAX_ROWS),
                                   ("Teams", self.new_teams, 1, je.MAX_TEAMS), ("Rounds", self.new_rounds, 1, je.MAX_ROUNDS)):
            fr = tk.Frame(inner)
            fr.grid(row=1, column=col, padx=(0, 10), pady=(6, 0))
            tk.Label(fr, text=label, font=("Segoe UI", 8)).pack()
            tk.Spinbox(fr, from_=lo, to=hi, width=4, textvariable=var).pack()
            col += 1
        self.make_btn = tk.Button(inner, text="Create and edit", command=self.create_game, padx=10)
        self.make_btn.grid(row=1, column=col, padx=(6, 0), pady=(6, 0))
        self.example_btn = tk.Button(inner, text="Make an example game", command=self.make_example, padx=10)
        self.example_btn.grid(row=2, column=0, sticky="w", pady=(8, 0))

        lf = tk.Frame(f)
        lf.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self.listbox = tk.Listbox(lf, height=9, activestyle="none", exportselection=False, font=("Segoe UI", 11))
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.listbox.yview)
        self.listbox.config(yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._games_selected())
        self.listbox.bind("<Double-Button-1>", lambda e: self.play_selected())
        side = tk.Frame(lf)
        side.pack(side="left", fill="y", padx=(10, 0))
        self.game_buttons = {}
        for key, text, cmd in (("play", "▶ Play", self.play_selected), ("edit", "Edit", self.edit_selected), ("dup", "Duplicate", self.duplicate_selected),
                               ("export", "Export to a file...", self.export_selected), ("import", "Import a file...", self.import_game),
                               ("delete", "Delete", self.delete_selected)):
            b = tk.Button(side, text=text, command=cmd, width=18, pady=3)
            b.pack(pady=2)
            self.game_buttons[key] = b
        self.games_info = self._label(f, "", justify="left", wraplength=900, font=("Segoe UI", 9))
        self.games_info.pack(fill="x", padx=12, pady=(0, 8))

    # ---- Edit
    def _build_editor(self):
        f = self.tab_edit
        self.edit_empty = self._label(f, "Pick a game in \"My games\" and press Edit (or make a new one).", font=("Segoe UI", 11))
        self.edit_empty.pack(fill="x", padx=14, pady=20)
        self.edit_body = tk.Frame(f)
        # game
        top = tk.Frame(self.edit_body)
        top.pack(fill="x", padx=10, pady=(8, 4))
        self.title_var = tk.StringVar()
        self._label(top, "Title:").pack(side="left")
        tk.Entry(top, textvariable=self.title_var, width=30).pack(side="left", padx=(4, 12))
        self.theme_var = tk.StringVar(value="Classic blue")
        self._label(top, "Look:").pack(side="left")
        self.theme_box = ttk.Combobox(top, textvariable=self.theme_var, values=list(je.THEMES), state="readonly", width=16)
        self.theme_box.pack(side="left", padx=(4, 12))
        self.save_btn = tk.Button(top, text="Save", command=self.save_game, padx=10)
        self.save_btn.pack(side="left")
        self.play_btn = tk.Button(top, text="▶ Play this game", command=self.play_current, padx=10)
        self.play_btn.pack(side="left", padx=(8, 0))
        self.title_var.trace_add("write", lambda *a: self._set_game("title", self.title_var.get()))
        self.theme_box.bind("<<ComboboxSelected>>", lambda e: self._set_game("theme", self.theme_var.get()))
        # rules
        rules = tk.Frame(self.edit_body)
        rules._card = True
        rules.pack(fill="x", padx=10, pady=4)
        ri = tk.Frame(rules)
        ri.pack(fill="x", padx=12, pady=8)
        self._label(ri, "Rules and look", font=("Segoe UI", 10, "bold")).grid(row=0, column=0, columnspan=10, sticky="w")
        self.rule_vars = {}
        specs = (("think_seconds", "Think time (s, 0 = no timer)", 0, 600, 1), ("final_seconds", "Final round time (s)", 5, 600, 1),
                 ("daily_doubles", "Daily doubles per round", 0, 5, 1), ("multiplier", "Later rounds are worth x", 0.5, 10, 0.5))
        for i, (key, label, lo, hi, inc) in enumerate(specs):
            fr = tk.Frame(ri)
            fr.grid(row=1, column=i, padx=(0, 14), pady=(4, 0), sticky="w")
            tk.Label(fr, text=label, font=("Segoe UI", 8)).pack(anchor="w")
            var = tk.StringVar()
            tk.Spinbox(fr, from_=lo, to=hi, increment=inc, width=6, textvariable=var, command=lambda k=key: self._rule_changed(k)).pack(anchor="w")
            var.trace_add("write", lambda *a, k=key: self._rule_changed(k))
            self.rule_vars[key] = var
        row2 = tk.Frame(ri)
        row2.grid(row=2, column=0, columnspan=10, sticky="w", pady=(6, 0))
        for key, label in (("wrong_subtracts", "A wrong answer costs points"), ("sound", "Sounds"), ("animations", "Animations"), ("typewriter", "Type the question out")):
            var = tk.BooleanVar()
            tk.Checkbutton(row2, text=label, variable=var, command=lambda k=key: self._rule_changed(k)).pack(side="left", padx=(0, 12))
            self.rule_vars[key] = var
        fr = tk.Frame(ri)
        fr.grid(row=3, column=0, columnspan=10, sticky="w", pady=(4, 0))
        tk.Label(fr, text="Animation speed").pack(side="left")
        self.speed_var = tk.DoubleVar(value=1.0)
        self.speed_scale = tk.Scale(fr, from_=0.5, to=3.0, resolution=0.25, orient="horizontal", length=140, variable=self.speed_var, showvalue=True,
                                    command=lambda v: self._rule_changed("speed"))
        self.speed_scale.pack(side="left", padx=(6, 0))
        # teams
        tm = tk.Frame(self.edit_body)
        tm._card = True
        tm.pack(fill="x", padx=10, pady=4)
        ti = tk.Frame(tm)
        ti.pack(fill="x", padx=12, pady=8)
        head = tk.Frame(ti)
        head.pack(fill="x")
        self._label(head, "Teams", font=("Segoe UI", 10, "bold")).pack(side="left")
        self.team_count = tk.IntVar(value=3)
        tk.Spinbox(head, from_=1, to=je.MAX_TEAMS, width=4, textvariable=self.team_count, command=self._teams_changed).pack(side="left", padx=(10, 0))
        self.team_count.trace_add("write", lambda *a: self._teams_changed())
        self.team_row = tk.Frame(ti)
        self.team_row.pack(fill="x", pady=(6, 0))
        self.team_widgets = []
        # lifelines
        lf = tk.Frame(self.edit_body)
        lf._card = True
        lf.pack(fill="x", padx=10, pady=4)
        li = tk.Frame(lf)
        li.pack(fill="x", padx=12, pady=8)
        lh = tk.Frame(li)
        lh.pack(fill="x")
        self._label(lh, "Lifelines", font=("Segoe UI", 10, "bold")).pack(side="left")
        self.ll_add_btn = tk.Button(lh, text="Add a lifeline", command=self.add_lifeline)
        self.ll_add_btn.pack(side="left", padx=(10, 0))
        self.ll_info = self._label(lh, "", font=("Segoe UI", 9))
        self.ll_info.pack(side="left", padx=10)
        self.ll_rows = tk.Frame(li)
        self.ll_rows.pack(fill="x", pady=(4, 0))
        self.ll_widgets = []
        # rounds and the board
        bd = tk.Frame(self.edit_body)
        bd._card = True
        bd.pack(fill="x", padx=10, pady=4)
        bi = tk.Frame(bd)
        bi.pack(fill="x", padx=12, pady=8)
        h = tk.Frame(bi)
        h.pack(fill="x")
        self._label(h, "Board", font=("Segoe UI", 10, "bold")).pack(side="left")
        self.round_var = tk.StringVar()
        self.round_box = ttk.Combobox(h, textvariable=self.round_var, state="readonly", width=22)
        self.round_box.pack(side="left", padx=(10, 6))
        self.round_box.bind("<<ComboboxSelected>>", lambda e: self._round_picked())
        tk.Button(h, text="Add a round", command=self.add_round).pack(side="left", padx=2)
        tk.Button(h, text="Remove this round", command=self.remove_round).pack(side="left", padx=2)
        self.round_name = tk.StringVar()
        tk.Entry(h, textvariable=self.round_name, width=20).pack(side="left", padx=(10, 0))
        self.round_name.trace_add("write", lambda *a: self._round_renamed())
        sz = tk.Frame(bi)
        sz.pack(fill="x", pady=(6, 0))
        self.size_cats, self.size_rows, self.fill_base, self.fill_step = tk.IntVar(value=6), tk.IntVar(value=5), tk.IntVar(value=200), tk.IntVar(value=200)
        for label, var, lo, hi in (("Categories", self.size_cats, 1, je.MAX_CATS), ("Clues each", self.size_rows, 1, je.MAX_ROWS)):
            tk.Label(sz, text=label).pack(side="left")
            tk.Spinbox(sz, from_=lo, to=hi, width=4, textvariable=var).pack(side="left", padx=(4, 10))
        tk.Button(sz, text="Resize the board", command=self.resize_board).pack(side="left", padx=(0, 18))
        for label, var in (("First value", self.fill_base), ("Step", self.fill_step)):
            tk.Label(sz, text=label).pack(side="left")
            tk.Spinbox(sz, from_=0, to=100000, increment=100, width=7, textvariable=var).pack(side="left", padx=(4, 10))
        tk.Button(sz, text="Fill in the values", command=self.fill_values).pack(side="left")
        self.grid_frame = tk.Frame(bi)
        self.grid_frame.pack(fill="x", pady=(8, 0))
        # one clue
        self.clue_card = tk.Frame(self.edit_body)
        self.clue_card._card = True
        self.clue_card.pack(fill="x", padx=10, pady=4)
        ci = tk.Frame(self.clue_card)
        ci.pack(fill="x", padx=12, pady=8)
        self.clue_title = self._label(ci, "Click a square above to write its clue", font=("Segoe UI", 10, "bold"))
        self.clue_title.pack(fill="x")
        r1 = tk.Frame(ci)
        r1.pack(fill="x", pady=(4, 0))
        self.value_var = tk.StringVar()
        tk.Label(r1, text="Value $").pack(side="left")
        tk.Spinbox(r1, from_=0, to=100000, increment=100, width=8, textvariable=self.value_var, command=self._clue_value_changed).pack(side="left", padx=(2, 12))
        self.value_var.trace_add("write", lambda *a: self._clue_value_changed())
        self.dd_var = tk.BooleanVar()
        tk.Checkbutton(r1, text="Daily double (a bet)", variable=self.dd_var, command=self._clue_dd_changed).pack(side="left")
        self.pic_label = tk.Label(r1, text="no picture", anchor="w")
        self.pic_label.pack(side="right")
        tk.Button(r1, text="Remove picture", command=lambda: self.remove_picture("clue")).pack(side="right", padx=4)
        tk.Button(r1, text="Add a picture...", command=lambda: self.pick_picture("clue")).pack(side="right", padx=4)
        hr = tk.Frame(ci)
        hr.pack(fill="x", pady=(6, 0))
        tk.Label(hr, text="Hint (for the Hint lifeline, empty = the first letter and the length of the answer):").pack(side="left")
        self.hint_var = tk.StringVar()
        self.hint_entry = tk.Entry(hr, textvariable=self.hint_var, width=40)
        self.hint_entry.pack(side="left", padx=(6, 0), fill="x", expand=True)
        self.hint_var.trace_add("write", lambda *a: self._clue_hint_changed())
        tk.Label(ci, text="Clue (what the host reads):", anchor="w").pack(fill="x", pady=(6, 0))
        self.q_text = tk.Text(ci, height=3, wrap="word", font=("Segoe UI", 11))
        self.q_text.pack(fill="x")
        tk.Label(ci, text="Answer:", anchor="w").pack(fill="x", pady=(4, 0))
        self.a_text = tk.Text(ci, height=2, wrap="word", font=("Segoe UI", 11))
        self.a_text.pack(fill="x")
        self.q_text.bind("<KeyRelease>", lambda e: self._clue_text_changed())
        self.a_text.bind("<KeyRelease>", lambda e: self._clue_text_changed())
        # the final round
        fin = tk.Frame(self.edit_body)
        fin._card = True
        fin.pack(fill="x", padx=10, pady=(4, 10))
        fi = tk.Frame(fin)
        fi.pack(fill="x", padx=12, pady=8)
        fh = tk.Frame(fi)
        fh.pack(fill="x")
        self.final_on = tk.BooleanVar()
        tk.Checkbutton(fh, text="Final round", variable=self.final_on, command=self._final_changed, font=("Segoe UI", 10, "bold")).pack(side="left")
        self.final_cat = tk.StringVar()
        tk.Label(fh, text="Category:").pack(side="left", padx=(14, 4))
        tk.Entry(fh, textvariable=self.final_cat, width=26).pack(side="left")
        self.final_cat.trace_add("write", lambda *a: self._final_changed())
        self.final_pic = tk.Label(fh, text="no picture")
        self.final_pic.pack(side="right")
        tk.Button(fh, text="Remove picture", command=lambda: self.remove_picture("final")).pack(side="right", padx=4)
        tk.Button(fh, text="Add a picture...", command=lambda: self.pick_picture("final")).pack(side="right", padx=4)
        tk.Label(fi, text="Clue:", anchor="w").pack(fill="x", pady=(6, 0))
        self.fq_text = tk.Text(fi, height=3, wrap="word", font=("Segoe UI", 11))
        self.fq_text.pack(fill="x")
        tk.Label(fi, text="Answer:", anchor="w").pack(fill="x", pady=(4, 0))
        self.fa_text = tk.Text(fi, height=2, wrap="word", font=("Segoe UI", 11))
        self.fa_text.pack(fill="x")
        self.fq_text.bind("<KeyRelease>", lambda e: self._final_changed())
        self.fa_text.bind("<KeyRelease>", lambda e: self._final_changed())
        self.edit_status = self._label(self.edit_body, "", justify="left", wraplength=900, font=("Segoe UI", 9))
        self.edit_status.pack(fill="x", padx=12, pady=(0, 8))

    # ---- Play
    def _build_play(self):
        from toolbox_app.tools.jeopardy_stage import Stage
        f = self.tab_play
        bar = tk.Frame(f)
        bar.pack(fill="x", padx=10, pady=(8, 4))
        self.play_title = self._label(bar, "No game picked yet", font=("Segoe UI", 11, "bold"))
        self.play_title.pack(side="left")
        self.undo_btn = tk.Button(bar, text="↶ Undo last points", command=lambda: self.stage and self.stage.do("undo"), padx=8)
        self.undo_btn.pack(side="right", padx=(6, 0))
        self.full_btn = tk.Button(bar, text="⛶ Full screen", command=self.toggle_fullscreen, padx=8)
        self.full_btn.pack(side="right", padx=(6, 0))
        self.host_btn = tk.Button(bar, text="👁 Host window", command=self.open_host_window, padx=8)
        self.host_btn.pack(side="right", padx=(6, 0))
        self.canvas = tk.Canvas(f, height=520, highlightthickness=0, bg="#000000", takefocus=1)
        self.canvas.pack(fill="x", padx=10, pady=(0, 6))
        f.bind("<Configure>", lambda e: self.fit_canvas(), add="+")
        self.stage = Stage(self.canvas, self)
        for seq, name in (("<space>", "space"), ("<Return>", "return"), ("<Escape>", "escape")):
            self.canvas.bind(seq, lambda e, n=name: self.stage.key(n))
        for d in "12345678":
            self.canvas.bind(d, lambda e, n=d: self.stage.key(n))
        self.canvas.bind("h", lambda e: self.stage.key("h"))
        self.host_win = None
        self.canvas.bind("<F11>", lambda e: self.toggle_fullscreen())
        self.fullscreen = False

    def fit_canvas(self):
        """The board is 16:9: the canvas is as tall as that needs, but never taller than the window."""
        try:
            w = self.tab_play.winfo_width() - 20
            avail = self.winfo_toplevel().winfo_height() - (120 if getattr(self, "fullscreen", False) else 230)
            h = int(max(280, min(w * 9 / 16, avail)))
            if abs(int(self.canvas.cget("height")) - h) > 3:
                self.canvas.config(height=h)
        except (tk.TclError, ValueError):
            pass

    def toggle_fullscreen(self):
        top = self.winfo_toplevel()
        self.fullscreen = not self.fullscreen
        try:
            top.attributes("-fullscreen", self.fullscreen)
        except tk.TclError:
            pass
        self.full_btn.config(text="⛶ Leave full screen" if self.fullscreen else "⛶ Full screen")
        self.after(150, self.fit_canvas)
        self.canvas.focus_set()

    # ------------------------------------------------------------------ what the stage asks
    def media_path(self, name):
        gid = self.stage.game["id"] if self.stage and self.stage.game else (self.game or {}).get("id", "")
        return self.lib.image_path(gid, name) if gid else ""

    def stage_event(self, name, **kw):
        if name == "edit":
            if self.stage and self.stage.game:
                self.open_editor(self.lib.load(self.stage.game["id"]) if os.path.isfile(self.lib.path(self.stage.game["id"])) else self.stage.game)
        elif name == "games":
            self.leave_fullscreen()
            self.notebook.select(self.tab_games)
        elif name == "edit_score":
            self.edit_score(kw.get("team", 0))
        elif name == "hostwin":
            self.open_host_window()
        elif name == "settings" and self.stage and self.stage.game and self.game and self.game["id"] == self.stage.game["id"]:
            self.game["settings"].update({k: self.stage.game["settings"][k] for k in ("sound", "animations")})
            self._load_rules()
            self._mark_dirty()

    def edit_score(self, team):
        s = self.stage.session
        name = self.stage.game["teams"][team]["name"]
        fn = type(self).ask_score
        val = fn(self, name, s.scores[team]) if fn else simpledialog.askinteger("Change the score", f"New score for {name}:", initialvalue=s.scores[team], parent=self,
                                                                                  minvalue=-10 ** 7, maxvalue=10 ** 7)
        if val is not None:
            s.adjust(team, val - s.scores[team])
            self.stage.dirty = True

    # ---- the host's own window: the open clue with its answer, on a second screen the players do not look at
    def open_host_window(self):
        win = getattr(self, "host_win", None)
        if win is not None:
            try:
                if win.winfo_exists():
                    win.deiconify()
                    win.lift()
                    return win
            except tk.TclError:
                pass
        win = self.host_win = tk.Toplevel(self)
        win.title("Jeopardy: host window (the players must not see this)")
        win.geometry("900x620+80+80")
        try:
            win.attributes("-topmost", True)
        except tk.TclError:
            pass
        self._host_labels = {}
        col = je.THEMES["Classic blue"]
        win.configure(bg="#10131a")
        top = tk.Frame(win, bg="#10131a")
        top.pack(fill="x", padx=18, pady=(14, 0))
        self._host_labels["cat"] = tk.Label(top, text="", bg="#10131a", fg="#9aa4b2", font=("Segoe UI", 14, "bold"), anchor="w")
        self._host_labels["cat"].pack(side="left")
        self._host_labels["val"] = tk.Label(top, text="", bg="#10131a", fg="#fbbf24", font=("Segoe UI", 14, "bold"), anchor="e")
        self._host_labels["val"].pack(side="right")
        self._host_labels["q"] = tk.Label(win, text="", bg="#10131a", fg="#e5e7eb", font=("Segoe UI", 18), wraplength=840, justify="left", anchor="w")
        self._host_labels["q"].pack(fill="x", padx=18, pady=(18, 8))
        tk.Label(win, text="ANSWER", bg="#10131a", fg="#9aa4b2", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x", padx=18)
        self._host_labels["a"] = tk.Label(win, text="", bg="#10131a", fg="#34d399", font=("Segoe UI", 34, "bold"), wraplength=840, justify="left", anchor="w")
        self._host_labels["a"].pack(fill="x", padx=18, pady=(0, 8))
        self._host_labels["hint"] = tk.Label(win, text="", bg="#10131a", fg="#38bdf8", font=("Segoe UI", 13), wraplength=840, justify="left", anchor="w")
        self._host_labels["hint"].pack(fill="x", padx=18, pady=(0, 4))
        self._host_labels["ll"] = tk.Label(win, text="", bg="#10131a", fg="#fbbf24", font=("Segoe UI", 12), wraplength=840, justify="left", anchor="w")
        self._host_labels["ll"].pack(fill="x", padx=18, pady=(0, 4))
        self._host_labels["scores"] = tk.Label(win, text="", bg="#10131a", fg="#9aa4b2", font=("Segoe UI", 12), wraplength=840, justify="left", anchor="w")
        self._host_labels["scores"].pack(side="bottom", fill="x", padx=18, pady=12)
        self._host_last = None
        self._host_poll()
        return win

    def _host_poll(self):
        win = getattr(self, "host_win", None)
        try:
            if win is None or not win.winfo_exists():
                return
        except tk.TclError:
            return
        info = self.stage.host_info() if self.stage else None
        s = self.stage.session if self.stage else None
        scores = "    ".join(f"{t['name']}: {'-' if sc < 0 else ''}${abs(sc):,}" for t, sc in zip(self.stage.game["teams"], s.scores)) if s and self.stage.game else ""
        key = (repr(info), scores)
        if key != self._host_last:
            self._host_last = key
            L = self._host_labels
            if info:
                L["cat"].config(text=info["category"].upper())
                L["val"].config(text=info["value"])
                L["q"].config(text=info["question"])
                L["a"].config(text=info["answer"] or "(no answer written)")
                L["hint"].config(text=("Hint you can give: " + info["hint"]) if info.get("hint") else "")
                L["ll"].config(text=("Lifelines used: " + info["lifelines"]) if info.get("lifelines") else "")
            else:
                L["hint"].config(text="")
                L["ll"].config(text="")
                L["cat"].config(text="No clue is open")
                L["val"].config(text="")
                L["q"].config(text="")
                L["a"].config(text="")
            L["scores"].config(text=scores)
        win.after(200, self._host_poll)

    def leave_fullscreen(self):
        if getattr(self, "fullscreen", False):
            self.toggle_fullscreen()

    # ------------------------------------------------------------------ My games
    def refresh_games(self, select=None):
        items = self.lib.list()
        self.ids = [x["id"] for x in items]
        self.listbox.delete(0, "end")
        for x in items:
            self.listbox.insert("end", f"{x['title']}    —  {x['cats']} categories, {x['filled']}/{x['clues']} clues written, {x['teams']} teams"
                                       + (f", {x['rounds']} rounds" if x["rounds"] > 1 else ""))
        if select in self.ids:
            self.listbox.selection_set(self.ids.index(select))
        elif self.ids and not self.listbox.curselection():
            self.listbox.selection_set(0)
        self._games_selected()

    def selected_id(self):
        sel = self.listbox.curselection()
        return self.ids[sel[0]] if sel and sel[0] < len(self.ids) else None

    def _games_selected(self):
        gid = self.selected_id()
        for k, b in self.game_buttons.items():
            b.config(state="normal" if (gid or k == "import") else "disabled")
        if not self.ids:
            self.games_info.config(text="No games yet. Make a new one above, press \"Make an example game\", or import a file from a friend.")
        else:
            self.games_info.config(text=self.status_text or "Double-click a game to play it. Export makes one .jeopardy file with the pictures inside, "
                                                            "so you can send it to another PC and press \"Import a file\" there.")

    def say(self, text):
        self.status_text = text
        self.games_info.config(text=text)
        if self.game is not None:
            self.edit_status.config(text=text)

    def create_game(self):
        try:
            g = je.new_game(self.new_title.get().strip() or "My Jeopardy game", self.new_cats.get(), self.new_rows.get(), self.new_teams.get(), self.new_rounds.get())
        except tk.TclError:
            return None
        self.lib.save(g)
        self.refresh_games(g["id"])
        self.open_editor(g)
        return g

    def make_example(self):
        g = je.example_game()
        self.lib.save(g)
        self.refresh_games(g["id"])
        self.say("An example game was added. Press Play to try it.")
        return g

    def edit_selected(self):
        gid = self.selected_id()
        if gid:
            try:
                self.open_editor(self.lib.load(gid))
            except je.GameError as e:
                self.say(str(e))

    def play_selected(self):
        gid = self.selected_id()
        if not gid:
            return
        try:
            self.play_game(self.lib.load(gid))
        except je.GameError as e:
            self.say(str(e))

    def duplicate_selected(self):
        gid = self.selected_id()
        if gid:
            try:
                g = self.lib.duplicate(gid)
            except je.GameError as e:
                self.say(str(e))
                return
            self.refresh_games(g["id"])
            self.say(f"Made a copy: \"{g['title']}\".")

    def delete_selected(self):
        gid = self.selected_id()
        if not gid:
            return
        title = next((x["title"] for x in self.lib.list() if x["id"] == gid), "this game")
        if not self._sure("Delete the game", f"Delete \"{title}\" for good? Its pictures go too. (Export it first if you want to keep a copy.)"):
            return
        self.lib.delete(gid)
        if self.game and self.game["id"] == gid:
            self.game, self.dirty = None, False
            self._show_editor(False)
        self.refresh_games()
        self.say("Deleted.")

    def export_selected(self):
        gid = self.selected_id()
        if not gid:
            return None
        g = self.lib.load(gid)
        fn = type(self).ask_export
        path = fn(self, g["title"]) if fn else filedialog.asksaveasfilename(parent=self, title="Export the game", defaultextension=je.EXT, initialfile=g["title"],
                                                                              filetypes=GAME_TYPES[:2])
        if not path:
            return None
        try:
            self.lib.export(g, path)
        except (OSError, je.GameError) as e:
            self.say(f"Couldn't export: {e}")
            return None
        self.say(f"Exported to {path}. Send that one file to anyone: they press \"Import a file\" in Jeopardy.")
        return path

    def import_game(self):
        fn = type(self).ask_import
        path = fn(self) if fn else filedialog.askopenfilename(parent=self, title="Import a game", filetypes=GAME_TYPES)
        if not path:
            return None
        try:
            g = self.lib.import_file(path)
        except je.GameError as e:
            self.say(str(e))
            return None
        self.refresh_games(g["id"])
        self.say(f"Imported \"{g['title']}\"." + (" Some pictures were missing or not usable, so those clues have none." if g.get("_missing_pictures") else ""))
        return g

    def _sure(self, title, text):
        fn = type(self).confirm
        return fn(self, title, text) if fn else messagebox.askyesno(title, text, parent=self)

    # ------------------------------------------------------------------ the editor
    def _show_editor(self, on):
        if on:
            self.edit_empty.pack_forget()
            self.edit_body.pack(fill="both", expand=True)
        else:
            self.edit_body.pack_forget()
            self.edit_empty.pack(fill="x", padx=14, pady=20)

    def open_editor(self, game):
        """Show a game in the Edit tab (what was being edited is saved first)."""
        if self.game is not None and self.dirty and self.game["id"] != game["id"]:
            self.save_game()
        self.game = je.clean(game)
        self.dirty = False
        self.sel = None
        self.round_i = 0
        self._loading = True
        try:
            self._show_editor(True)
            self.title_var.set(self.game["title"])
            self.theme_var.set(self.game["theme"])
            self._load_rules()
            self._load_teams()
            self._load_lifelines()
            self._load_rounds()
            self._load_final()
            self._load_clue()
        finally:
            self._loading = False
        self.notebook.select(self.tab_edit)
        self._update_status()

    def _load_rules(self):
        st = self.game["settings"]
        was, self._loading = self._loading, True
        for k, var in self.rule_vars.items():
            var.set(st[k] if isinstance(var, tk.BooleanVar) else str(st[k]))
        self.speed_var.set(st["speed"])
        self._loading = was

    def _rule_changed(self, key):
        if self._loading or self.game is None:
            return
        st = self.game["settings"]
        try:
            if key == "speed":
                st["speed"] = float(self.speed_var.get())
            elif isinstance(self.rule_vars[key], tk.BooleanVar):
                st[key] = bool(self.rule_vars[key].get())
            else:
                raw = float(self.rule_vars[key].get())
                st[key] = raw if key == "multiplier" else int(raw)
        except (ValueError, tk.TclError):
            return
        self.game["settings"] = je.clean(self.game)["settings"]
        self._mark_dirty()

    def _set_game(self, key, value):
        if self._loading or self.game is None:
            return
        self.game[key] = value
        self._mark_dirty()

    def _mark_dirty(self):
        if self._loading:
            return
        self.dirty = True
        self._update_status()

    def _update_status(self):
        if self.game is None:
            return
        probs = je.problems(self.game)
        txt = ("● Unsaved changes.  " if self.dirty else "Saved.  ") + (" ".join(probs) if probs else "Everything is filled in: ready to play!")
        self.edit_status.config(text=txt)
        self.save_btn.config(state="normal" if self.dirty else "disabled")

    # ---- teams
    def _load_teams(self):
        was, self._loading = self._loading, True
        self.team_count.set(len(self.game["teams"]))
        self._loading = was
        self._build_team_rows()

    def _retheme(self, widget):
        """Widgets made after the tool was painted (the team rows, the board) get the theme's colours too."""
        pal = self.pal or theme.LAST_PAL
        if not pal:
            return
        if self.pal is None:
            self.pal = pal
        try:
            theme.apply_theme_tree(widget, pal, widget.master.cget("bg") if widget.master is not None else None)
        except tk.TclError:
            pass

    def _build_team_rows(self):
        for w in self.team_row.winfo_children():
            w.destroy()
        self.team_widgets = []
        for i, t in enumerate(self.game["teams"]):
            fr = tk.Frame(self.team_row)
            fr.grid(row=i // 4, column=i % 4, padx=(0, 10), pady=2, sticky="w")
            sw = tk.Button(fr, text="  ", bg=t["color"], activebackground=t["color"], width=2, command=lambda i=i: self.pick_team_colour(i))
            sw._keep_colors = True
            sw.pack(side="left", padx=(0, 4))
            var = tk.StringVar(value=t["name"])
            e = tk.Entry(fr, textvariable=var, width=14)
            e.pack(side="left")
            var.trace_add("write", lambda *a, i=i, v=var: self._team_renamed(i, v.get()))
            self.team_widgets.append((sw, var))
        self._retheme(self.team_row)

    def _teams_changed(self):
        if self._loading or self.game is None:
            return
        try:
            n = int(self.team_count.get())
        except (ValueError, tk.TclError):
            return
        if n == len(self.game["teams"]) or not (1 <= n <= je.MAX_TEAMS):
            return
        je.set_team_count(self.game, n)
        self._build_team_rows()
        self._mark_dirty()

    def _team_renamed(self, i, name):
        if self._loading or self.game is None or i >= len(self.game["teams"]):
            return
        self.game["teams"][i]["name"] = name[:je.MAX_NAME]
        self._mark_dirty()

    def pick_team_colour(self, i, colour=None):
        from tkinter import colorchooser
        if colour is None:
            got = colorchooser.askcolor(color=self.game["teams"][i]["color"], parent=self, title="Team colour")
            colour = got[1] if got else None
        if colour and je.HEX.match(colour):
            self.game["teams"][i]["color"] = colour.lower()
            self.team_widgets[i][0].config(bg=colour, activebackground=colour)
            self._mark_dirty()

    # ---- lifelines (0 to 4: a name, what it does, how often each team can use it, a colour)
    def _load_lifelines(self):
        self._build_lifeline_rows()

    def _build_lifeline_rows(self):
        for w in self.ll_rows.winfo_children():
            w.destroy()
        self.ll_widgets = []
        names = {k: v[0] for k, v in je.LIFELINE_EFFECTS.items()}
        by_name = {v: k for k, v in names.items()}
        for i, ll in enumerate(self.game["lifelines"]):
            outer = tk.Frame(self.ll_rows)
            outer.pack(fill="x", pady=2)
            fr = tk.Frame(outer)
            fr.pack(fill="x")
            sw = tk.Button(fr, text="  ", bg=ll["color"], activebackground=ll["color"], width=2, command=lambda i=i: self.pick_lifeline_colour(i))
            sw._keep_colors = True
            sw.pack(side="left", padx=(0, 4))
            name = tk.StringVar(value=ll["name"])
            tk.Entry(fr, textvariable=name, width=18).pack(side="left")
            eff = tk.StringVar(value=names[ll["effect"]])
            box = ttk.Combobox(fr, textvariable=eff, values=[names[k] for k in je.LIFELINE_ORDER], state="readonly", width=18)
            box.pack(side="left", padx=6)
            tk.Label(fr, text="Uses per team").pack(side="left")
            uses = tk.StringVar(value=str(ll["uses"]))
            tk.Spinbox(fr, from_=1, to=5, width=3, textvariable=uses, command=lambda i=i: self._lifeline_changed(i)).pack(side="left", padx=(2, 8))
            amt_lab = tk.Label(fr, text="")
            amt_lab.pack(side="left")
            amt = tk.StringVar(value="%g" % ll["amount"] if ll["effect"] in ("time", "double") else "")
            amt_box = tk.Spinbox(fr, from_=5, to=300, increment=5, width=5, textvariable=amt, command=lambda i=i: self._lifeline_changed(i))
            amt_box.pack(side="left", padx=(2, 8))
            tk.Button(fr, text="Remove", command=lambda i=i: self.remove_lifeline(i)).pack(side="right")
            desc = tk.Label(outer, text="", anchor="w", font=("Segoe UI", 8))
            desc.pack(fill="x", padx=(36, 0))
            row = {"swatch": sw, "name": name, "eff": eff, "uses": uses, "amt": amt, "amt_box": amt_box, "amt_label": amt_lab, "desc": desc, "by_name": by_name}
            self.ll_widgets.append(row)
            for var in (name, uses, amt):
                var.trace_add("write", lambda *a, i=i: self._lifeline_changed(i))
            box.bind("<<ComboboxSelected>>", lambda e, i=i: self._lifeline_changed(i, effect_changed=True))
            self._show_lifeline_row(i)
        self.ll_add_btn.config(state="normal" if len(self.game["lifelines"]) < je.MAX_LIFELINES else "disabled")
        self.ll_info.config(text=f"{len(self.game['lifelines'])} of {je.MAX_LIFELINES}.  Every team gets the uses of each lifeline; the host clicks one (or presses 1-4) while a clue is showing.")
        self._retheme(self.ll_rows)

    def _show_lifeline_row(self, i):
        row, ll = self.ll_widgets[i], self.game["lifelines"][i]
        eff = ll["effect"]
        row["amt_label"].config(text={"time": "Seconds", "double": "Times"}.get(eff, ""))
        if eff in ("time", "double"):
            row["amt_box"].config(state="normal", from_=5 if eff == "time" else 1.5, to=300 if eff == "time" else 5, increment=5 if eff == "time" else 0.5)
            if not row["amt_box"].winfo_manager():
                row["amt_label"].pack(side="left")
                row["amt_box"].pack(side="left", padx=(2, 8))
        else:
            row["amt_label"].pack_forget()
            row["amt_box"].pack_forget()
        row["desc"].config(text=je.lifeline_detail(ll))

    def add_lifeline(self, effect="hint"):
        if self.game is None or len(self.game["lifelines"]) >= je.MAX_LIFELINES:
            return False
        used = {ll["effect"] for ll in self.game["lifelines"]}
        effect = next((e for e in je.LIFELINE_ORDER if e not in used), effect) if effect == "hint" and "hint" in used else effect
        self.game["lifelines"].append(je.new_lifeline(effect))
        self._build_lifeline_rows()
        self._mark_dirty()
        return True

    def remove_lifeline(self, i):
        if self.game is None or not (0 <= i < len(self.game["lifelines"])):
            return False
        del self.game["lifelines"][i]
        self._build_lifeline_rows()
        self._mark_dirty()
        return True

    def _lifeline_changed(self, i, effect_changed=False):
        if self._loading or self.game is None or i >= len(self.game["lifelines"]) or i >= len(self.ll_widgets):
            return
        row, ll = self.ll_widgets[i], self.game["lifelines"][i]
        old_default = je.LIFELINE_EFFECTS[ll["effect"]][0]
        eff = row["by_name"].get(row["eff"].get(), ll["effect"])
        new = dict(ll, effect=eff, name=row["name"].get()[:je.MAX_LL_NAME])
        if effect_changed and eff != ll["effect"]:
            new["amount"] = je.LIFELINE_EFFECTS[eff][2]
            new["color"] = je.LIFELINE_EFFECTS[eff][1]
            if ll["name"] == old_default:                                  # a name nobody changed follows the effect
                new["name"] = je.LIFELINE_EFFECTS[eff][0]
                row["name"].set(new["name"])
            row["swatch"].config(bg=new["color"], activebackground=new["color"])
        else:
            try:
                new["uses"] = int(float(row["uses"].get()))
                new["amount"] = float(row["amt"].get()) if eff in ("time", "double") else new["amount"]
            except (ValueError, tk.TclError):
                return
        fixed = je.clean_lifeline(new)
        if fixed is None:
            return
        fixed["name"] = new["name"].strip() and fixed["name"] or je.LIFELINE_EFFECTS[eff][0]
        self.game["lifelines"][i] = fixed
        was, self._loading = self._loading, True              # (setting the box must not run this again)
        try:
            show = "%g" % fixed["amount"] if eff in ("time", "double") else ""
            if effect_changed:
                row["amt"].set(show)
            self._show_lifeline_row(i)
            if effect_changed:
                row["amt"].set(show)
        finally:
            self._loading = was
        self._mark_dirty()

    def pick_lifeline_colour(self, i, colour=None):
        from tkinter import colorchooser
        if colour is None:
            got = colorchooser.askcolor(color=self.game["lifelines"][i]["color"], parent=self, title="Lifeline colour")
            colour = got[1] if got else None
        if colour and je.HEX.match(colour):
            self.game["lifelines"][i]["color"] = colour.lower()
            self.ll_widgets[i]["swatch"].config(bg=colour, activebackground=colour)
            self._mark_dirty()

    # ---- rounds and the board
    def _load_rounds(self):
        names = [f"{i + 1}. {r['name']}" for i, r in enumerate(self.game["rounds"])]
        self.round_box.config(values=names)
        self.round_i = min(self.round_i, len(names) - 1)
        self.round_var.set(names[self.round_i])
        was, self._loading = self._loading, True
        self.round_name.set(self.game["rounds"][self.round_i]["name"])
        rnd = self.game["rounds"][self.round_i]
        self.size_cats.set(len(rnd["categories"]))
        self.size_rows.set(len(rnd["categories"][0]["clues"]))
        self.fill_base.set(rnd["categories"][0]["clues"][0]["value"])
        self.fill_step.set(rnd["categories"][0]["clues"][1]["value"] - rnd["categories"][0]["clues"][0]["value"] if len(rnd["categories"][0]["clues"]) > 1 else 200)
        self._loading = was
        self._build_grid()

    def _round_picked(self):
        try:
            self.round_i = self.round_box.current()
        except tk.TclError:
            return
        self.sel = None
        self._load_rounds()
        self._load_clue()

    def _round_renamed(self):
        if self._loading or self.game is None:
            return
        self.game["rounds"][self.round_i]["name"] = self.round_name.get()[:je.MAX_NAME]
        names = [f"{i + 1}. {r['name']}" for i, r in enumerate(self.game["rounds"])]
        self.round_box.config(values=names)
        self.round_var.set(names[self.round_i])
        self._mark_dirty()

    def add_round(self):
        try:
            self.round_i = je.add_round(self.game, copy_from_first=True)
        except je.GameError as e:
            self.say(str(e))
            return
        self.sel = None
        self._load_rounds()
        self._load_clue()
        self._mark_dirty()

    def remove_round(self):
        if len(self.game["rounds"]) <= 1:
            self.say("A game needs at least one round.")
            return
        del self.game["rounds"][self.round_i]
        self.round_i = max(0, self.round_i - 1)
        self.sel = None
        self._load_rounds()
        self._load_clue()
        self._mark_dirty()

    def resize_board(self):
        try:
            cats, rows = int(self.size_cats.get()), int(self.size_rows.get())
        except (ValueError, tk.TclError):
            return
        je.resize_board(self.game["rounds"][self.round_i], cats, rows)
        self.sel = None
        self._build_grid()
        self._load_clue()
        self._mark_dirty()

    def fill_values(self):
        try:
            base, step = int(self.fill_base.get()), int(self.fill_step.get())
        except (ValueError, tk.TclError):
            return
        je.fill_values(self.game["rounds"][self.round_i], base, step)
        self._build_grid()
        self._load_clue()
        self._mark_dirty()

    def _build_grid(self):
        for w in self.grid_frame.winfo_children():
            w.destroy()
        self.cell_buttons = {}
        rnd = self.game["rounds"][self.round_i]
        n = len(rnd["categories"])
        for c, cat in enumerate(rnd["categories"]):
            self.grid_frame.columnconfigure(c, weight=1, uniform="cat")
            var = tk.StringVar(value=cat["name"])
            e = tk.Entry(self.grid_frame, textvariable=var, justify="center", font=("Segoe UI", 10, "bold"))
            e.grid(row=0, column=c, sticky="ew", padx=2, pady=(0, 3), ipady=3)
            var.trace_add("write", lambda *a, c=c, v=var: self._cat_renamed(c, v.get()))
            for k in range(len(cat["clues"])):
                b = tk.Button(self.grid_frame, command=lambda c=c, k=k: self.select_cell(c, k), pady=6)
                b.grid(row=k + 1, column=c, sticky="ew", padx=2, pady=2)
                self.cell_buttons[(c, k)] = b
        _ = n
        self._retheme(self.grid_frame)
        self._refresh_cells()

    def _cat_renamed(self, c, name):
        if self._loading or self.game is None:
            return
        cats = self.game["rounds"][self.round_i]["categories"]
        if c < len(cats):
            cats[c]["name"] = name[:je.MAX_NAME]
            self._mark_dirty()

    def _cell_text(self, c, k):
        q = self.game["rounds"][self.round_i]["categories"][c]["clues"][k]
        mark = ("✓ " if q["question"].strip() else "· ") + ("★ " if q["dd"] else "")
        return f"{mark}${q['value']:,}"

    def _refresh_cells(self):
        for (c, k), b in self.cell_buttons.items():
            q = self.game["rounds"][self.round_i]["categories"][c]["clues"][k]
            b.config(text=self._cell_text(c, k), relief="sunken" if self.sel == (c, k) else "raised")
            if self.pal:
                b.config(fg=self.pal["fg"] if q["question"].strip() else self.pal["muted"])

    def select_cell(self, c, k):
        self.sel = (c, k)
        self._load_clue()
        self._refresh_cells()
        self.q_text.focus_set()

    # ---- one clue
    def _cur(self):
        if self.game is None or self.sel is None:
            return None
        try:
            return self.game["rounds"][self.round_i]["categories"][self.sel[0]]["clues"][self.sel[1]]
        except (IndexError, KeyError):
            return None

    def _load_clue(self):
        q = self._cur()
        was, self._loading = self._loading, True
        for t in (self.q_text, self.a_text):
            t.config(state="normal")
            t.delete("1.0", "end")
        if q is None:
            self.clue_title.config(text="Click a square above to write its clue")
            for t in (self.q_text, self.a_text):
                t.config(state="disabled")
            self.value_var.set("")
            self.dd_var.set(False)
            self.hint_var.set("")
            self.hint_entry.config(state="disabled")
            self.pic_label.config(text="no picture")
        else:
            cat = self.game["rounds"][self.round_i]["categories"][self.sel[0]]["name"]
            self.clue_title.config(text=f"{cat} for ${q['value']:,}")
            self.q_text.insert("1.0", q["question"])
            self.a_text.insert("1.0", q["answer"])
            self.value_var.set(str(q["value"]))
            self.dd_var.set(q["dd"])
            self.hint_entry.config(state="normal")
            self.hint_var.set(q.get("hint", ""))
            self.pic_label.config(text=q["image"] and "picture added" or "no picture")
        self._loading = was

    def _clue_text_changed(self):
        q = self._cur()
        if q is None or self._loading:
            return
        q["question"] = self.q_text.get("1.0", "end").strip()[:je.MAX_TEXT]
        q["answer"] = self.a_text.get("1.0", "end").strip()[:je.MAX_TEXT]
        self._refresh_cells()
        self._mark_dirty()

    def _clue_hint_changed(self):
        q = self._cur()
        if q is None or self._loading:
            return
        q["hint"] = self.hint_var.get()[:je.MAX_HINT]
        self._mark_dirty()

    def _clue_value_changed(self):
        q = self._cur()
        if q is None or self._loading:
            return
        try:
            q["value"] = max(0, min(je.MAX_VALUE, int(float(self.value_var.get()))))
        except (ValueError, tk.TclError):
            return
        self._refresh_cells()
        self._mark_dirty()

    def _clue_dd_changed(self):
        q = self._cur()
        if q is None:
            return
        q["dd"] = bool(self.dd_var.get())
        self._refresh_cells()
        self._mark_dirty()

    # ---- pictures
    def pick_picture(self, where, path=None):
        if self.game is None:
            return False
        target = self._cur() if where == "clue" else self.game["final"]
        if target is None:
            self.say("Click a square first.")
            return False
        if path is None:
            fn = type(self).ask_picture
            path = fn(self) if fn else filedialog.askopenfilename(parent=self, title="Pick a picture", filetypes=PICTURE_TYPES)
        if not path:
            return False
        try:
            name = self.lib.add_image(self.game["id"], path)
        except je.GameError as e:
            self.say(str(e))
            return False
        target["image"] = name
        (self.pic_label if where == "clue" else self.final_pic).config(text="picture added")
        self._mark_dirty()
        return True

    def remove_picture(self, where):
        target = self._cur() if where == "clue" else (self.game["final"] if self.game else None)
        if target is None or not target["image"]:
            return
        target["image"] = ""
        (self.pic_label if where == "clue" else self.final_pic).config(text="no picture")
        self._mark_dirty()

    # ---- the final round
    def _load_final(self):
        f = self.game["final"]
        was, self._loading = self._loading, True
        self.final_on.set(f["enabled"])
        self.final_cat.set(f["category"])
        for t, v in ((self.fq_text, f["clue"]), (self.fa_text, f["answer"])):
            t.delete("1.0", "end")
            t.insert("1.0", v)
        self.final_pic.config(text=f["image"] and "picture added" or "no picture")
        self._loading = was

    def _final_changed(self):
        if self._loading or self.game is None:
            return
        f = self.game["final"]
        f["enabled"] = bool(self.final_on.get())
        f["category"] = self.final_cat.get()[:je.MAX_NAME]
        f["clue"] = self.fq_text.get("1.0", "end").strip()[:je.MAX_TEXT]
        f["answer"] = self.fa_text.get("1.0", "end").strip()[:je.MAX_TEXT]
        self._mark_dirty()

    # ---- saving and playing
    def save_game(self):
        if self.game is None:
            return False
        try:
            self.game = self.lib.save(self.game)
        except OSError as e:
            self.say(f"Couldn't save: {e}")
            return False
        self.dirty = False
        self._update_status()
        self.refresh_games(self.game["id"])
        self.say(f"Saved \"{self.game['title']}\".")
        return True

    def play_current(self):
        if self.game is None:
            return
        if self.dirty and not self.save_game():
            return
        self.play_game(self.game)

    def play_game(self, game):
        g = je.clean(game)
        self.stage.load(g)
        self.play_title.config(text=g["title"])
        self.notebook.select(self.tab_play)
        self.after(50, self.canvas.focus_set)

    # ------------------------------------------------------------------ the tool
    def apply_theme_extras(self, pal):
        self.pal = pal
        if self.game is not None:
            self._refresh_cells()

    def needs_saving(self):
        return bool(self.game is not None and self.dirty)

    def save_for_close(self):
        return self.save_game() if self.dirty else True

    def is_working(self):
        st = self.stage
        return bool(st and st.session is not None and st.phase not in ("title", "none", "end"))

    def go_back(self):
        if self.dirty and self.game is not None and not self.keep_alive:
            self.save_game()
        self.leave_fullscreen()
        if self.stage is not None and not self.keep_alive:
            self.stage.stop()
        super().go_back()

    def destroy(self):
        if self.stage is not None:
            self.stage.stop()
        super().destroy()
