"""Display Manager: change a screen's resolution and refresh rate, and keep favourites for one-click switching."""
import tkinter as tk
from tkinter import ttk

from toolbox_app import display_engine as de
from toolbox_app import theme
from toolbox_app.core import BaseTool, load_config, save_config

SETTINGS_KEY = "displaymanager"
CONFIRM_SECONDS = 15
FAV_COLUMNS = 3


def _card(parent):
    card = tk.Frame(parent)
    card._card = True
    card.pack(fill="x", padx=10, pady=(10, 0))
    inner = tk.Frame(card)
    inner.pack(fill="x", padx=14, pady=12)
    return inner


class ConfirmDialog(tk.Toplevel):
    """'Keep these display settings?' with a countdown. If nobody answers, the old setting comes back."""

    def __init__(self, parent, text, seconds=CONFIRM_SECONDS):
        super().__init__(parent)
        self.title("Keep these display settings?")
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.keep = False
        self.left = seconds
        self._job = None
        tk.Label(self, text=text, padx=20, pady=14, justify="center").pack()
        self.count_label = tk.Label(self, text="", fg="#888888")
        self.count_label.pack()
        row = tk.Frame(self)
        row.pack(pady=12)
        self.keep_btn = tk.Button(row, text="Keep changes", width=14, command=lambda: self.finish(True))
        self.keep_btn.pack(side="left", padx=6)
        self.revert_btn = tk.Button(row, text="Go back", width=14, command=lambda: self.finish(False))
        self.revert_btn.pack(side="left", padx=6)
        self.revert_btn.focus_set()
        self.protocol("WM_DELETE_WINDOW", lambda: self.finish(False))
        self.bind("<Escape>", lambda e: self.finish(False))
        self._tick()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _tick(self):
        self._job = None
        self.count_label.config(text=f"Going back to the old setting in {self.left} seconds...")
        if self.left <= 0:
            self.finish(False)
            return
        self.left -= 1
        self._job = self.after(1000, self._tick)

    def finish(self, keep):
        if self._job:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        self.keep = bool(keep)
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


class DisplayManagerTool(BaseTool):
    TITLE = "Display Manager"
    backend_factory = staticmethod(de.default_backend)         # replaced in tests
    confirm_seconds = CONFIRM_SECONDS
    ask = None                                                 # tests: a function (text) -> keep? instead of the dialog

    def __init__(self, parent, on_back):
        super().__init__(parent, on_back)
        cfg = load_config().get(SETTINGS_KEY, {})
        cfg = cfg if isinstance(cfg, dict) else {}
        favs = cfg.get("favorites")
        self.favorites = [f for f in favs if de.valid_favorite(f)] if isinstance(favs, list) else []
        self.skip_confirm = tk.BooleanVar(value=bool(cfg.get("skip_confirm_favorites", False)))
        self.backend = None
        self.monitors = []
        self.modes = []
        self.current = None
        self.dev = None
        self.busy = False
        body = self.body

        card = _card(body)
        row = tk.Frame(card)
        row.pack(fill="x")
        tk.Label(row, text="Screen").pack(side="left")
        self.screen_box = ttk.Combobox(row, state="readonly", width=44)
        self.screen_box.pack(side="left", padx=8)
        self.screen_box.bind("<<ComboboxSelected>>", lambda e: self.select_screen())
        tk.Button(row, text="Refresh", command=self.refresh).pack(side="left")
        self.current_label = tk.Label(card, text="", font=("Segoe UI", 12, "bold"), anchor="w")
        self.current_label.pack(fill="x", pady=(10, 0))

        grid = tk.Frame(card)
        grid.pack(fill="x", pady=(8, 0))
        tk.Label(grid, text="Resolution").grid(row=0, column=0, sticky="w", pady=3)
        self.res_box = ttk.Combobox(grid, state="readonly", width=20)
        self.res_box.grid(row=0, column=1, sticky="w", padx=8)
        self.res_box.bind("<<ComboboxSelected>>", lambda e: self.fill_rates())
        tk.Label(grid, text="Refresh rate").grid(row=1, column=0, sticky="w", pady=3)
        self.rate_box = ttk.Combobox(grid, state="readonly", width=20)
        self.rate_box.grid(row=1, column=1, sticky="w", padx=8)
        brow = tk.Frame(card)
        brow.pack(fill="x", pady=(8, 0))
        self.apply_btn = tk.Button(brow, text="Apply", width=12, command=self.apply_selected)
        self.apply_btn.pack(side="left")
        self.fav_btn = tk.Button(brow, text="★ Add to favourites", command=self.add_selected_favorite)
        self.fav_btn.pack(side="left", padx=8)
        self.status = tk.Label(card, text="", anchor="w", justify="left", wraplength=520)
        self.status.pack(fill="x", pady=(8, 0))

        favcard = _card(body)
        head = tk.Frame(favcard)
        head.pack(fill="x")
        tk.Label(head, text="Favourites", font=("Segoe UI", 11, "bold")).pack(side="left")
        tk.Label(head, text="  click one to switch straight to it", fg="#888888").pack(side="left")
        self.skip_box = tk.Checkbutton(favcard, text="Don't ask \"Do you want to keep these changes?\" when I use a favourite",
                                       variable=self.skip_confirm, command=self.save)
        self.skip_box.pack(anchor="w", pady=(6, 0))
        self.fav_frame = tk.Frame(favcard)
        self.fav_frame.pack(fill="x", pady=(8, 0))
        self.main_cards = []
        self.known = {}                                        # screen id -> modes seen earlier this session
        self.start_polling()
        self.after(50, self.load)

    # ---------------------------------------------------------------- reading the screens
    def say(self, text, problem=False):
        self.status.config(text=text, fg="#d9534f" if problem else self.title_label.cget("fg"))

    def refresh(self):
        """The Refresh button: forget what was seen earlier (a different screen may be plugged in now)."""
        self.known = {}
        return self.load()

    def load(self):
        try:
            if self.backend is None:
                self.backend = type(self).backend_factory()
            self.monitors = self.backend.monitors()
        except de.DisplayError as e:
            self.monitors = []
            self.say(str(e), True)
        except Exception:                                      # noqa: BLE001
            self.monitors = []
            self.say("Windows would not tell which screens are connected.", True)
        labels = [f"{m['name']} ({m['id'].split(chr(92))[-1]})" + ("  • main" if m["primary"] else "")
                  for m in self.monitors]
        self.screen_box.config(values=labels)
        if not self.monitors:
            self.screen_box.set("")
            self.dev = None
            self.modes = []
            self.res_box.config(values=[])
            self.res_box.set("")
            self.rate_box.config(values=[])
            self.rate_box.set("")
            self.current_label.config(text="No screen found")
            self.fill_favorites()
            return False
        keep = next((i for i, m in enumerate(self.monitors) if m["id"] == self.dev), None)
        if keep is None:
            keep = next((i for i, m in enumerate(self.monitors) if m["primary"]), 0)
        self.screen_box.current(keep)
        self.select_screen()
        return True

    def select_screen(self):
        idx = self.screen_box.current()
        if not 0 <= idx < len(self.monitors):
            return
        self.dev = self.monitors[idx]["id"]
        try:
            listed = list(self.backend.modes(self.dev))
            self.current = self.backend.current(self.dev)
            # the setting in use always counts, and so does anything seen earlier this session
            fresh = de.clean_modes(listed + [self.current])
            self.modes = de.clean_modes(de.merge_modes(fresh, self.known.get(self.dev, [])))
            self.known[self.dev] = list(self.modes)
        except de.DisplayError as e:
            self.say(str(e), True)
            return
        except Exception:                                      # noqa: BLE001
            self.say("Windows would not list this screen's settings.", True)
            return
        self.current_label.config(text="Now: " + de.describe(self.current))
        resos = de.resolutions(self.modes)
        self.res_box.config(values=[f"{w} × {h}" for w, h in resos])
        cur_res = (self.current.width, self.current.height)
        self.res_box.current(resos.index(cur_res) if cur_res in resos else 0)
        self.fill_rates(prefer=self.current.hz)
        self.fill_favorites()

    def selected_resolution(self):
        resos = de.resolutions(self.modes)
        i = self.res_box.current()
        return resos[i] if 0 <= i < len(resos) else None

    def fill_rates(self, prefer=None):
        res = self.selected_resolution()
        if not res:
            self.rate_box.config(values=[])
            self.rate_box.set("")
            return
        rates = de.rates_for(self.modes, *res)
        self._rates = rates
        self.rate_box.config(values=[f"{r} Hz" for r in rates])
        want = prefer if prefer in rates else rates[0]
        self.rate_box.current(rates.index(want))

    def selected_mode(self):
        res = self.selected_resolution()
        i = self.rate_box.current()
        if not res or not 0 <= i < len(getattr(self, "_rates", [])):
            return None
        return de.find_mode(self.modes, res[0], res[1], self._rates[i])

    # ---------------------------------------------------------------- changing
    def apply_selected(self):
        mode = self.selected_mode()
        if mode is None:
            self.say("Pick a resolution and a refresh rate first.", True)
            return False
        return self.switch_to(mode)

    def switch_to(self, mode, confirm=True):
        if self.busy or self.backend is None or self.dev is None:
            return False
        if self.current and (mode.width, mode.height, mode.hz) == (self.current.width, self.current.height,
                                                                   self.current.hz):
            self.say("The screen is already set to that.")
            return False
        self.busy = True
        try:
            old = self.backend.current(self.dev)
            snap = de.snapshot(self.backend, self.dev)
            if not confirm:                                  # a favourite the person already trusts: no question
                try:
                    de.apply_mode(self.backend, self.dev, mode, persist=True)
                except de.DisplayError as e:
                    self.say(str(e), True)
                    return False
                self.say(f"Now using {de.describe(mode)}.")
                return True
            try:
                de.apply_mode(self.backend, self.dev, mode, persist=False)
            except de.DisplayError as e:
                self.say(str(e), True)
                return False
            keep = self._ask_keep(f"Your screen is now {de.describe(mode)}.\nDo you want to keep this?")
            if keep:
                try:
                    de.apply_mode(self.backend, self.dev, mode, persist=True)
                except de.DisplayError as e:
                    self.say(f"Switched, but it could not be saved for next time. {e}", True)
                else:
                    self.say(f"Now using {de.describe(mode)}.")
            else:
                try:
                    de.restore_mode(self.backend, self.dev, snap, old, persist=False)
                    self.say("Went back to " + de.describe(old) + ".")
                except de.DisplayError as e:
                    self.say(f"Could not go back automatically ({e}). Windows returns to its saved setting "
                             "when you restart or sign in again.", True)
        finally:
            self.busy = False
            if self.alive:
                self.select_screen()
        return True

    def _ask_keep(self, text):
        asker = type(self).ask
        if asker is not None:
            return bool(asker(text))
        dlg = ConfirmDialog(self, text, seconds=self.confirm_seconds)
        self.wait_window(dlg)
        return dlg.keep

    # ---------------------------------------------------------------- favourites
    def add_selected_favorite(self):
        mode = self.selected_mode()
        if mode is None:
            self.say("Pick a resolution and a refresh rate first.", True)
            return False
        if not de.add_favorite(self.favorites, mode):
            self.say("That one is already in your favourites.")
            return False
        self.fill_favorites()
        self.save()
        self.say(f"Added {de.short(mode)} to your favourites.")
        return True

    def remove_favorite(self, fav):
        if fav in self.favorites:
            self.favorites.remove(fav)
            self.fill_favorites()
            self.save()
            return True
        return False

    def use_favorite(self, fav):
        mode = de.find_mode(self.modes, fav["width"], fav["height"], fav["hz"])
        if mode is None:
            self.say("This screen does not support " + f"{fav['width']}×{fav['height']} @ {fav['hz']} Hz.", True)
            return False
        return self.switch_to(mode, confirm=not self.skip_confirm.get())

    def fill_favorites(self):
        for w in self.fav_frame.winfo_children():
            w.destroy()
        if not self.favorites:
            tk.Label(self.fav_frame, text="Nothing here yet. Pick a setting above and press \"Add to favourites\".",
                     fg="#888888").pack(anchor="w")
            self.theme_favorites()
            return
        for i, fav in enumerate(self.favorites):
            cell = tk.Frame(self.fav_frame)
            cell.grid(row=i // FAV_COLUMNS, column=i % FAV_COLUMNS, padx=4, pady=4, sticky="ew")
            supported = de.find_mode(self.modes, fav["width"], fav["height"], fav["hz"]) is not None
            current = bool(self.current) and (self.current.width, self.current.height, self.current.hz) == \
                (fav["width"], fav["height"], fav["hz"])
            btn = tk.Button(cell, text=f"{fav['width']}×{fav['height']}\n{fav['hz']} Hz", width=13,
                            state="normal" if supported and self.modes else "disabled",
                            font=("Segoe UI", 9, "bold") if current else ("Segoe UI", 9),      # bold = the one in use (the theme gives it the accent colour)
                            command=lambda f=fav: self.use_favorite(f))
            btn.pack(side="left")
            tk.Button(cell, text="✕", width=2, command=lambda f=fav: self.remove_favorite(f)).pack(side="left", padx=(2, 0))
        for c in range(FAV_COLUMNS):
            self.fav_frame.columnconfigure(c, weight=1)
        self.theme_favorites()

    def theme_favorites(self):
        """The buttons are made after the tool was themed, so they get the user's theme here (they used to stay light grey)."""
        pal = theme.LAST_PAL
        if pal and "surface" in pal:
            theme.apply_theme_tree(self.fav_frame, pal, pal["surface"])

    def save(self):
        try:
            save_config({SETTINGS_KEY: {"favorites": self.favorites,
                                        "skip_confirm_favorites": bool(self.skip_confirm.get())}})
        except Exception:                                   # noqa: BLE001
            pass

    def destroy(self):
        self.save()
        super().destroy()
