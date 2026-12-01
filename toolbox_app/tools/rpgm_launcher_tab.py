"""Game launcher > Launcher: the games you added (their .exe) as cover tiles you can launch, favorite, rename and give
your own picture. It looks and works like EmuTool's game list. The same games feed the save editor tabs: each save
editor only lists the games of its own engine."""
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import emu_engine as ee
from toolbox_app import fx
from toolbox_app import gameengines as ge
from toolbox_app import gamesession as gs
from toolbox_app import gamewindows as gw
from toolbox_app import rpgm_library as rl
from toolbox_app import theme
from toolbox_app.core import bind_delete, load_config, open_folder, save_config
from toolbox_app.menu import ask_name, popup, themed_menu
from toolbox_app.theme import PALETTES
from toolbox_app.tools.emutool import GameGrid, _art_color, _load_cover, _placeholder_game_art

CFG_KEY = "rpgm_launcher"
PIC_TYPES = [("Pictures", "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff"), ("All files", "*.*")]


class RpgmLauncherTab(tk.Frame):
    # Tests (and nothing else) replace these:
    library_factory = staticmethod(lambda: rl.Library())
    launcher = staticmethod(rl.launch)

    def __init__(self, parent, owner):
        super().__init__(parent)
        self.owner = owner                           # the Game launcher tool (it has post() and the save editor tabs)
        self.library = self.library_factory()
        self.pal = None
        cfg = self._cfg()
        self.favs_only = bool(cfg.get("favs_only"))
        modes = [m for m, _l in rl.SORT_MODES]
        self.sort_mode = cfg.get("sort") if cfg.get("sort") in modes else "alpha"
        self.engine_filter = cfg.get("engine") if cfg.get("engine") in ge.ORDER else None     # None = every engine
        self.on_games_changed = None                 # the save editor's game list follows this
        self._refreshing = False
        self._build()
        self.refresh_games()
        self.after(400, lambda: self.winfo_exists() and self.refresh_folders(quiet=True))     # looked at every time the tool opens

    # ---------- layout ----------
    def _build(self):
        top = tk.Frame(self)
        top.pack(fill="x", padx=10, pady=(10, 0))
        tk.Button(top, text="+ Add game (.exe)", font=("Segoe UI", 10, "bold"), padx=10, command=self.add_game).pack(side="left")
        tk.Button(top, text="+ Add folder of games", font=("Segoe UI", 10), padx=8, command=self.add_folder).pack(
            side="left", padx=(6, 0))
        self.refresh_btn = tk.Button(top, text="\u21bb Refresh folders", font=("Segoe UI", 10), padx=8, command=self.refresh_folders)
        self.refresh_btn.pack(side="left", padx=(6, 0))
        self.count_label = tk.Label(top, text="", font=("Segoe UI", 9), fg="#666666")
        self.count_label.pack(side="left", padx=12)
        find = tk.Frame(self)
        find.pack(fill="x", padx=10, pady=(8, 0))
        tk.Label(find, text="Search:", font=("Segoe UI", 9)).pack(side="left")
        self.search_var = tk.StringVar()
        self.search = tk.Entry(find, textvariable=self.search_var, width=30, font=("Segoe UI", 10))
        self.search.pack(side="left", padx=(6, 4), ipady=2)
        self.search_clear = tk.Button(find, text="✕", font=("Segoe UI", 9), width=2, command=self.clear_search)
        self.search_clear.pack(side="left")
        self.search_var.trace_add("write", lambda *a: self.refresh_games())
        self.search.bind("<Escape>", lambda e: (self.clear_search(), "break")[1])
        self.fav_btn = tk.Button(find, font=("Segoe UI", 9), padx=8, command=self.toggle_favs_only)
        self.fav_btn.pack(side="right")
        self.layout_btn = tk.Button(find, text="", font=("Segoe UI", 9), padx=8, command=self.toggle_layout)
        self.layout_btn.pack(side="right", padx=(0, 6))
        self.sort_btn = tk.Button(find, text="", font=("Segoe UI", 9), padx=8, command=self.cycle_sort)
        self.sort_btn.pack(side="right", padx=(0, 6))
        self.engine_btn = tk.Button(find, text="", font=("Segoe UI", 9), padx=8, command=self.engine_menu)
        self.engine_btn.pack(side="right", padx=(0, 6))
        self._update_engine_button()
        self._update_sort_button()
        self._update_fav_button()
        box = tk.Frame(self)
        box.pack(fill="both", expand=True, padx=10, pady=(8, 10))
        self.grid_widget = GameGrid(box, on_action=self._grid_action, on_menu=self._grid_menu,
                                    art_resolver=self._resolve_art)
        g = self.grid_widget
        g.on_delete = self._remove_one
        g.on_delete_many = self.remove_from_toolbox
        g.on_menu_many = self._games_menu
        g.is_favorite = self.library.is_favorite
        g.sub_text = self._sub_text
        g.listing = self._cfg().get("layout") == "list"
        try:
            g.zoom = max(GameGrid.ZOOM_MIN, min(GameGrid.ZOOM_MAX, float(self._cfg().get("zoom", 1.0))))
        except (TypeError, ValueError):
            pass
        g.on_zoom = lambda z: self._cfg_save(zoom=z)
        g.empty_text = ("No games yet.\n\nPress \"+ Add game (.exe)\" and pick the game's program file, or \"+ Add folder "
                        "of games\" to add every game inside a folder. RPG Maker, Ren'Py, Unity, Unreal, Godot and Wolf "
                        "RPG games are recognized.")
        self._update_layout_button()
        sb = ttk.Scrollbar(box, orient="vertical")
        g.attach_scrollbar(sb)
        sb.configure(command=g.yview)
        sb.pack(side="right", fill="y")
        g.pack(side="left", fill="both", expand=True)
        for w in (g, self.search):
            w.bind("<Control-f>", self._focus_search)
            w.bind("<Control-F>", self._focus_search)

    def _focus_search(self, _e=None):
        self.search.focus_set()
        self.search.select_range(0, "end")
        return "break"

    # ---------- remembered view settings ----------
    def _cfg(self):
        cfg = load_config().get(CFG_KEY)
        return cfg if isinstance(cfg, dict) else {}

    def _cfg_save(self, **changes):
        cfg = dict(self._cfg())
        cfg.update(changes)
        save_config({CFG_KEY: cfg})

    def apply_theme_extras(self, pal):
        self.pal = pal
        self.grid_widget.recolor(pal)

    def _theme(self, widget):
        theme.apply_theme_tree(widget, self.pal or PALETTES["dark"])

    # ---------- the engine filter
    def _update_engine_button(self):
        self.engine_btn.config(text="Engine: " + (ge.engine_label(self.engine_filter) if self.engine_filter else "All"))

    def engine_menu(self):
        menu = themed_menu(self, self.pal or PALETTES["dark"])
        counts = {}
        for g in self.library.games.values():
            counts[g.get("engine") or ge.RPGM] = counts.get(g.get("engine") or ge.RPGM, 0) + 1
        menu.add_command(label=f"All ({len(self.library.games)})", command=lambda: self.set_engine_filter(None))
        for eid in ge.ORDER:
            if counts.get(eid):
                menu.add_command(label=f"{ge.engine_label(eid)} ({counts[eid]})", command=lambda e=eid: self.set_engine_filter(e))
        popup(menu, self.engine_btn.winfo_rootx(), self.engine_btn.winfo_rooty() + self.engine_btn.winfo_height())

    def set_engine_filter(self, engine):
        self.engine_filter = engine if engine in ge.ORDER else None
        self._cfg_save(engine=self.engine_filter or "")
        self._update_engine_button()
        self.refresh_games()

    def _update_sort_button(self):
        self.sort_btn.config(text="Sort: " + dict(rl.SORT_MODES)[self.sort_mode])

    def cycle_sort(self):
        modes = [m for m, _l in rl.SORT_MODES]
        self.sort_mode = modes[(modes.index(self.sort_mode) + 1) % len(modes)]
        self._cfg_save(sort=self.sort_mode)
        self._update_sort_button()
        self.refresh_games()

    def _update_layout_button(self):
        self.layout_btn.configure(text="▦  Grid view" if self.grid_widget.listing else "☰  List view")

    def toggle_layout(self):
        def change():
            on = not self.grid_widget.listing
            self._cfg_save(layout="list" if on else "grid")
            self.grid_widget.set_listing(on)
            self._update_layout_button()
        fx.fade_change(self.grid_widget, change, bg=(self.pal or PALETTES["dark"])["bg"])

    def _update_fav_button(self):
        self.fav_btn.configure(text="★  Favorites only" if not self.favs_only else "★  Showing favorites",
                               relief="sunken" if self.favs_only else "raised")

    def toggle_favs_only(self):
        self.favs_only = not self.favs_only
        self._cfg_save(favs_only=self.favs_only)
        self._update_fav_button()
        self.refresh_games()

    def clear_search(self):
        self.search_var.set("")

    def _sub_text(self, game):
        played = ee.format_playtime(self.library.play_log.get(game["path"])["played"])
        folder = Path(game["path"]).parent.name
        engine = ge.engine_label(game.get("engine") or ge.RPGM)
        text = f"{engine}  ·  {folder}"
        return f"{text}  ·  {played}" if played else text

    # ---------- the list ----------
    def refresh_games(self):
        query = self.search_var.get()
        if self.engine_filter and self.engine_filter not in self.library.engines_present():
            self.engine_filter = None                         # the last game of that engine was removed
            self._update_engine_button()
        games = self.library.listing(self.sort_mode, query, self.favs_only, engine=self.engine_filter)
        total = len(self.library.games)
        if not total:
            empty = None
        elif query.strip():
            empty = f"No games match \"{query.strip()}\"."
        elif self.favs_only:
            empty = "No favorite games yet - right-click a game and choose \"Add to favorites\"."
        else:
            empty = None
        if self.engine_filter:
            sections = [{"label": ge.SECTIONS[self.engine_filter], "games": games}] if games else []
        else:
            sections = []
            for eid in ge.ORDER:
                part = [g for g in games if (g.get("engine") or ge.RPGM) == eid]
                if part:
                    sections.append({"label": ge.SECTIONS[eid], "games": part})
        self.grid_widget.set_sections(sections, empty_text=empty)
        self.count_label.configure(text=f"{total} game{'s' if total != 1 else ''}" if total else "")
        if self.on_games_changed:
            self.on_games_changed()

    def refresh_folders(self, quiet=False):
        """Looks in every added folder again: new games appear, games whose file is gone disappear. Runs while the
        window stays usable; `quiet` (the automatic one when the tool opens) says nothing unless something changed."""
        if self._refreshing or not self.library.folders():
            return False
        self._refreshing = True
        self.refresh_btn.configure(text="\u21bb Refreshing...", state="disabled")

        def done(plan, err):
            self._refreshing = False
            if not self.winfo_exists():
                return
            self.refresh_btn.configure(text="\u21bb Refresh folders", state="normal")
            if err is not None or plan is None:
                return
            added, removed = self.library.apply_folder_scan(plan)
            if added or removed:
                self.refresh_games()
            if not quiet:
                messagebox.showinfo("Game launcher", f"{added} new game{'s' if added != 1 else ''} found, "
                                                     f"{removed} removed (their files are gone).", parent=self)
        self.owner.background(self.library.folder_scan_plan, done)
        return True

    # ---------- adding ----------
    def add_game(self, path=None):
        if path is None:
            path = filedialog.askopenfilename(parent=self, title="Choose the game's program file (.exe)",
                                              filetypes=[("Programs", "*.exe"), ("All files", "*.*")])
            if not path:
                return None
        try:
            game = self.library.add_game(path)
        except rl.RpgmError as e:
            messagebox.showinfo("Game launcher", str(e), parent=self)
            return None
        self.refresh_games()
        return game

    def add_folder(self, folder=None):
        if folder is None:
            folder = filedialog.askdirectory(parent=self, title="Choose a folder with games in it")
            if not folder:
                return 0
        count = self.library.add_folder(folder)
        self.refresh_games()
        if not count:
            messagebox.showinfo("Game launcher", "No RPG Maker, Ren'Py, Unity, Unreal, Godot or Wolf RPG games were found "
                                                 "in that folder. Use \"+ Add game (.exe)\" to pick a game's program "
                                                 "file yourself.", parent=self)
        return count

    # ---------- per-tile actions ----------
    def _grid_action(self, path, zone):
        game = self.library.games.get(path)
        if game is None:
            return
        if zone in ("tile", "launch"):
            self.launch_game(game)
        elif zone == "info":
            self.show_info(game)
        elif zone == "delete":
            self._remove_one(path)

    def _grid_menu(self, path, x, y):
        game = self.library.games.get(path)
        if game is None:
            return
        fav = self.library.is_favorite(path)
        menu = themed_menu(self, self.pal or PALETTES["dark"])
        menu.add_command(label="Launch", command=lambda: self.launch_game(game))
        menu.add_command(label="Info", command=lambda: self.show_info(game))
        engine = game.get("engine") or ge.RPGM
        if engine in ge.EDITABLE:
            menu.add_command(label="Open in the save editor", command=lambda: self.owner.open_game_saves(path))
        if engine in (ge.RENPY, ge.WOLF):
            menu.add_command(label="Set the save folder...", command=lambda: self.owner.pick_save_folder(path))
        menu.add_command(label="Remove from favorites" if fav else "Add to favorites",
                         command=lambda: self.set_favorites([path], not fav))
        menu.add_command(label="Show in folder", command=lambda: open_folder(str(Path(path).parent)))
        nn, ns = gs.Notes().count(path), gs.Shots().count(path)
        menu.add_command(label="Notes..." + (f" ({nn})" if nn else ""), command=lambda: self.open_notes(game))
        menu.add_command(label="Screenshots..." + (f" ({ns})" if ns else ""), command=lambda: self.open_shots(game))
        if self.library.play_log.get(path)["played"]:
            menu.add_command(label="Reset playtime", command=lambda: self.reset_playtime(path))
        menu.add_separator()
        menu.add_command(label="Rename...", command=lambda: self.rename_game(path))
        if game.get("renamed"):
            menu.add_command(label="Use the folder's name again", command=lambda: self.library.reset_title(path)
                             or self.refresh_games())
        menu.add_command(label="Change picture...", command=lambda: self.change_cover(path))
        eng = themed_menu(menu, self.pal or PALETTES["dark"])
        for eid in ge.ORDER:
            eng.add_command(label=("✓ " if eid == engine else "    ") + ge.engine_label(eid),
                            command=lambda e=eid: self.set_game_engine(path, e))
        menu.add_cascade(label=f"Engine: {ge.engine_label(engine)}", menu=eng)
        if self.library.cover_file(path) is not None:
            menu.add_command(label="Use the automatic picture again", command=lambda: self.reset_cover(path))
        menu.add_separator()
        menu.add_command(label="Delete from Toolbox (keeps the game on PC)",
                         command=lambda: self.remove_from_toolbox([path]))
        popup(menu, x, y)

    def _games_menu(self, paths, x, y):
        paths = [p for p in paths if p in self.library.games]
        if not paths:
            return
        all_fav = all(self.library.is_favorite(p) for p in paths)
        menu = themed_menu(self, self.pal or PALETTES["dark"])
        menu.add_command(label=f"{len(paths)} games selected", state="disabled")
        menu.add_separator()
        menu.add_command(label="Remove from favorites" if all_fav else "Add to favorites",
                         command=lambda: self.set_favorites(paths, not all_fav))
        menu.add_command(label="Delete from Toolbox (keeps them on PC)", command=lambda: self.remove_from_toolbox(paths))
        menu.add_command(label="Clear selection", command=self.grid_widget.clear_selection)
        popup(menu, x, y)

    def launch_game(self, game):
        try:
            proc = self.launcher(game["path"])
        except rl.RpgmError as e:
            messagebox.showerror("Game launcher", str(e), parent=self)
            return False
        # the time the game stays open counts as time played (it keeps counting if this tool is closed)
        ee.track_async(proc, game["path"], self.library.play_log,
                       on_done=lambda path, secs: self.owner.post("rpgm_played", path, secs))
        hook = getattr(self.winfo_toplevel(), "toolbox_launcher", None)
        if hook is not None and hasattr(hook, "game_started"):        # Toolbox waits in the tray while the game runs
            hook.game_started(proc, game, self.library, on_change=self._game_changed)
        return True

    def _game_changed(self):
        """A favorite / picture changed from the tray while the game was running."""
        try:
            self.grid_widget.invalidate_photos()
            self.refresh_games()
            if self.on_games_changed:
                self.on_games_changed()
        except tk.TclError:
            pass

    def open_notes(self, game):
        return gw.NotesWindow(self, game, on_change=self._game_changed)

    def open_shots(self, game):
        return gw.ShotsWindow(self, game, library=self.library, on_change=self._game_changed)

    def played(self, _path=None, _secs=None):
        self.refresh_games()

    def show_info(self, game):
        play = self.library.play_log.get(game["path"])
        played = (f"Played: {ee.format_playtime(play['played'])} in {play['launches']} "
                  f"{'launch' if play['launches'] == 1 else 'launches'} (last played {ee.format_last(play['last'])})\n"
                  if play["played"] else "Played: not yet\n")
        engine = game.get("engine") or ge.RPGM
        saves = self.library.saves_for(game["path"])
        newest = ee.format_last(saves[0]["mtime"]) if saves else "none"
        nn, ns = gs.Notes().count(game["path"]), gs.Shots().count(game["path"])
        saves_line = (f"Saves found: {len(saves)} (newest: {newest})\n" if engine in ge.EDITABLE else
                      f"Made with: {ge.engine_label(engine)} (no save editor for this engine)\n")
        messagebox.showinfo(game["title"], f"{played}{saves_line}"
                                           f"Engine: {ge.engine_label(engine)}\n"
                                           f"Notes: {nn}    Screenshots: {ns}\n"
                                           f"Program: {game['path']}", parent=self)

    def rename_game(self, path, name=None):
        game = self.library.games.get(path)
        if game is None:
            return False
        if name is None:
            name = ask_name(self, "Rename game", "New name:", game["title"], self._theme)
        if not name or not name.strip():
            return False
        self.library.set_title(path, name)
        self.refresh_games()
        return True

    def change_cover(self, path, image=None):
        game = self.library.games.get(path)
        if game is None:
            return False
        if image is None:
            image = filedialog.askopenfilename(parent=self, title=f"Choose a picture for {game['title']}",
                                               filetypes=PIC_TYPES)
            if not image:
                return False
        try:
            self.library.set_cover(path, image)
        except rl.RpgmError as e:
            messagebox.showinfo("Game launcher", str(e), parent=self)
            return False
        self.grid_widget.invalidate_photos()
        if self.on_games_changed:
            self.on_games_changed()
        return True

    def set_game_engine(self, path, engine):
        """Say which engine a game uses (when the automatic guess was wrong)."""
        if not self.library.set_engine(path, engine):
            return False
        self.refresh_games()
        return True

    def reset_cover(self, path):
        self.library.clear_cover(path)
        self.grid_widget.invalidate_photos()
        if self.on_games_changed:
            self.on_games_changed()

    def set_favorites(self, paths, on):
        for p in paths:
            self.library.set_favorite(p, on)
        self.refresh_games()

    def reset_playtime(self, path, confirm=None):
        game = self.library.games.get(path)
        title = game["title"] if game else Path(path).stem
        ask = confirm or (lambda: messagebox.askyesno("Reset playtime", f"Set the playtime of \"{title}\" back to zero?",
                                                         parent=self))
        if not ask():
            return False
        self.library.play_log.reset(path)
        self.grid_widget.relayout()
        return True

    def _remove_one(self, path):
        game = self.library.games.get(path)
        if game is None:
            return
        if messagebox.askyesno("Remove game", f"Remove \"{game['title']}\" from the list? The game itself is not "
                                              "deleted.", parent=self):
            self.library.remove_games([path])
            self.refresh_games()

    def remove_from_toolbox(self, paths, confirm=None):
        paths = [p for p in paths if p in self.library.games]
        if not paths:
            return
        if confirm is None:
            confirm = len(paths) > 1
        if confirm and not messagebox.askyesno(
                "Delete from Toolbox", f"Remove {len(paths)} games from the Toolbox? The games stay on your computer.",
                default="no", parent=self):
            return
        self.library.remove_games(paths)
        self.refresh_games()

    # ---------- pictures ----------
    def _resolve_art(self, game, size):
        from PIL import ImageTk
        im = None
        picked = self.library.picture_for(game["path"])
        if picked is not None:
            try:
                im = _load_cover(picked, size)
            except Exception:                                 # noqa: BLE001
                im = None
        if im is None:
            im = _placeholder_game_art(size, _art_color(game["path"]), game.get("title"))
        return ImageTk.PhotoImage(im)

    def small_picture(self, game, size):
        """A tiny tk image for the Save editor's game list."""
        return self._resolve_art(game, size)
