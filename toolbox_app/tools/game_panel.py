"""The list of added games beside a save editor (Game launcher): a picture and the name of each game of one engine,
with its saves underneath."""
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from toolbox_app import gameengines as ge
from toolbox_app import theme
from toolbox_app.theme import PALETTES

UI = "Segoe UI"


class GamePanel(tk.Frame):
    """The list of added games beside the save editor: a small picture and the name of each game. Clicking a game opens
    its list of saves underneath and opens the newest one; clicking a save opens that one."""
    PIC = 22

    def __init__(self, parent, tool, engine="rpgm", opener=None):
        super().__init__(parent, width=210)
        self.tool = tool
        self.engine = engine                         # only the games of this engine (and their kind of save) are listed
        self.opener = opener or tool.open_save_from_panel
        self.pack_propagate(False)
        self.expanded = None                         # the game (path) whose saves are showing
        self.active_save = None                      # the save file open in the editor (shown bold)
        self._pics = []
        tk.Label(self, text="Your games", font=(UI, 10, "bold"), anchor="w").pack(fill="x", padx=2, pady=(0, 4))
        box = tk.Frame(self)
        box.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(box, highlightthickness=0, bd=0, width=190)
        self.sb = ttk.Scrollbar(box, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        from toolbox_app.formatpicker import bind_wheel
        for w in (self, self.canvas, self.inner):
            bind_wheel(w, lambda steps: self.canvas.yview_scroll(steps * 2, "units"))
        self.buttons = {}                            # game path -> its button
        self.save_buttons = {}                       # save path -> its button

    def refresh(self):
        for child in self.inner.winfo_children():
            child.destroy()
        self._pics, self.buttons, self.save_buttons = [], {}, {}
        lib = self.tool.launcher_tab.library
        games = lib.listing("alpha", engine=self.engine)
        if not games:
            what = "" if self.engine == ge.RPGM else ge.engine_label(self.engine) + " "
            tk.Label(self.inner, text=f"No {what}games yet. Add games in the Launcher tab and they show up here.",
                     anchor="w", justify="left", wraplength=170, fg="#666666", font=(UI, 9)).pack(fill="x", padx=4, pady=6)
        if self.expanded not in lib.games:
            self.expanded = None
        for game in games:
            self._game_row(game)
        self.apply_look()

    def _game_row(self, game):
        path = game["path"]
        row = tk.Frame(self.inner)
        row.pack(fill="x", pady=1)
        try:
            pic = self.tool.launcher_tab.small_picture(game, self.PIC)
            self._pics.append(pic)
            tk.Label(row, image=pic).pack(side="left", padx=(2, 4))
        except Exception:                            # noqa: BLE001 - a picture problem must not hide the game
            pass
        open_ = path == self.expanded
        btn = tk.Button(row, text=("\u25BE " if open_ else "\u25B8 ") + game["title"], anchor="w", justify="left",
                        font=(UI, 9, "bold") if open_ else (UI, 9), padx=6, pady=3, wraplength=140,
                        command=lambda p=path: self.click_game(p))
        btn.pack(side="left", fill="x", expand=True)
        self.buttons[path] = btn
        if open_:
            self._save_rows(game)

    def _save_rows(self, game):
        saves = self.tool.launcher_tab.library.saves_for(game["path"])
        if not saves:
            tk.Label(self.inner, text="No saves found yet. Play the game and save, then open this list again.",
                     anchor="w", justify="left", wraplength=170, fg="#666666", font=(UI, 8)).pack(fill="x", padx=(30, 4))
            if self.engine != ge.RPGM:
                tk.Button(self.inner, text="Pick the save folder…", font=(UI, 8), padx=6, pady=2,
                          command=lambda p=game["path"]: self.tool.pick_save_folder(p)).pack(fill="x", padx=(26, 2), pady=2)
            return
        for n, sv in enumerate(saves):
            when = time.strftime("%b %d, %H:%M", time.localtime(sv["mtime"]))
            text = f"{sv['name']}\n{when}" + ("   \u2022 latest" if n == 0 else "")
            b = tk.Button(self.inner, text=text, anchor="w", justify="left", font=(UI, 8), padx=6, pady=2,
                          command=lambda p=sv["path"]: self.opener(p))
            b.pack(fill="x", padx=(26, 2), pady=1)
            self.save_buttons[sv["path"]] = b

    def click_game(self, path):
        """Open or close the game's list of saves; opening it also opens the newest save."""
        if self.expanded == path:
            self.expanded = None
            self.refresh()
            return True
        self.expanded = path
        self.refresh()
        latest = self.tool.launcher_tab.library.latest_for(path)
        if latest is not None:
            return self.opener(latest["path"])
        return False

    def set_active(self, save_path):
        self.active_save = str(save_path) if save_path else None
        self.apply_look()

    def apply_look(self):
        pal = theme.LAST_PAL or PALETTES["dark"]
        try:
            self.canvas.configure(bg=pal["bg"])
            theme.apply_theme_tree(self.inner, pal)
        except tk.TclError:
            return
        for sp, b in self.save_buttons.items():
            on = self.active_save is not None and Path(sp) == Path(self.active_save)
            b.configure(font=(UI, 8, "bold") if on else (UI, 8))
            if on:
                theme._style_button(b, pal)             # a bold button is drawn in the accent colour
            else:
                theme._style_button(b, pal)
