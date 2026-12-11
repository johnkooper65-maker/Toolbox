"""Everything hidden in the Toolbox that needs the whole window to watch for it, in one place: the cheat code (only inside the Mini arcade),
the windy cursor, the cursor skins and the unlock flags the other secrets use. Created by the launcher as `launcher.secrets`.

Unlock flags (system settings): secret_arcade_cheats (the cheat buttons in the Mini arcade), secret_cursor, secret_plus_free, secret_title_colours,
secret_hammer. (The Mini arcade itself is open to everybody now; secret_arcade is no longer used.)"""
import random
import tkinter as tk

from toolbox_app import achievements, cursor_skins, system
from toolbox_app.secret_konami import KonamiDetector, KonamiOverlay
from toolbox_app.secret_crack import RebootFilm
from toolbox_app.hammer import HammerMode
from toolbox_app.secret_windy import WindyCursor, spawn_chance

ARCADE, SKINS, PLUS, TITLE, HAMMER = "secret_arcade_cheats", "secret_cursor", "secret_plus_free", "secret_title_colours", "secret_hammer"
AGAIN = "secret_again"                           # secrets the RESET code opened for another try: "windy", "matrix", "plus", "title"
SPAWN_WAIT_MS = 10 * 1000                        # the SPAWN_CURSOR code: this long, then the next roll is a sure thing
ROLL_EVERY_MS = 5 * 60 * 1000                    # also roll now and then while one screen stays open


class Secrets:
    def __init__(self, app, rng=random):
        self.app = app
        self.rng = rng
        self.konami = KonamiDetector()
        self.windy = WindyCursor(app, rng=rng, on_caught=self.unlock_cursor_skins)
        self.overlay = None
        self.reboot = None                         # the crack secret's reboot film while it plays
        self.busy_flag = False
        self.force_spawn = False
        self.hammer = HammerMode(app, restore_cursor=self.apply_cursor_skin)
        root = app.root
        root.bind_all("<KeyPress>", self._key, add="+")
        root.after(ROLL_EVERY_MS, self._roll_loop)

    # ---- flags
    @staticmethod
    def on(flag):
        return bool(system.get_setting(flag, False))

    # ---- RESET: every secret can be tried again (what was unlocked stays unlocked)
    def again(self, name):
        raw = system.get_setting(AGAIN, [])
        return isinstance(raw, list) and name in raw

    def clear_again(self, name):
        raw = system.get_setting(AGAIN, [])
        if isinstance(raw, list) and name in raw:
            system.set_setting(AGAIN, [n for n in raw if n != name])

    def reset_all(self):
        """The RESET code: the pickaxe, the crack, the windy cursor, the + button and the title letters can all be found once more."""
        system.set_setting(AGAIN, ["windy", "matrix", "plus", "title"])
        system.set_setting("title_found", [])
        grid = getattr(self.app, "grid_widget", None)
        try:
            if grid is not None:
                grid.secret.reset_code()
                grid.plus_secret_reset()
        except Exception:                                    # noqa: BLE001
            pass
        return True

    def spawn_cursor_soon(self):
        """The SPAWN_CURSOR code: in 10 seconds the next roll (a screen change, or the timer) is guaranteed to send the cursor."""
        def arm():
            self.force_spawn = True
        self.app.root.after(SPAWN_WAIT_MS, arm)
        return True

    def busy(self):
        grid = getattr(self.app, "grid_widget", None)
        picking = bool(grid is not None and getattr(grid, "secret", None) is not None and grid.secret.busy())
        return picking or self.busy_flag or self.overlay is not None or self.reboot is not None

    # ---- the cheat code
    def in_arcade(self):
        """The cheat code only counts while the Mini arcade is open."""
        return bool(getattr(getattr(self.app, "tool", None), "KONAMI", False))

    def _key(self, event):
        if not self.in_arcade():
            self.konami.keys = []                              # typed anywhere else: nothing happens, and the keys do not add up
            return
        try:
            if event.widget.winfo_class() == "Text":          # typing a document is not the cheat code
                return
        except (tk.TclError, AttributeError):
            pass
        if self.konami.feed(event.keysym):
            self.konami_entered()

    def konami_entered(self):
        """The code was typed inside the arcade. First time: the animation, the cheat buttons appear, the achievement. Later: the animation again."""
        if self.busy() or not self.in_arcade():
            return False
        first = not self.on(ARCADE)
        system.set_setting(ARCADE, True)
        self.overlay = KonamiOverlay(self.app, on_done=lambda: self._konami_done(first))
        return True

    def _konami_done(self, first):
        self.overlay = None
        tool = getattr(self.app, "tool", None)
        try:
            if tool is not None and hasattr(tool, "cheats_changed"):
                tool.cheats_changed()
        except Exception:                                    # noqa: BLE001
            pass
        if first:
            achievements.secret("konami")

    # ---- the windy cursor
    def screen_changed(self):
        """The person went to another screen (menu, a tool). 1 in 100: a cursor dashes across."""
        if self.windy.active() or self.busy():
            return False
        if self.force_spawn:
            self.force_spawn = False
            self.app.root.after(900, self.windy.spawn)
            return True
        if self.on(SKINS) and not self.again("windy"):
            return False
        if spawn_chance(self.rng):
            self.app.root.after(900, self.windy.spawn)
            return True
        return False

    def _roll_loop(self):
        try:
            self.screen_changed()
        except Exception:                                    # noqa: BLE001
            pass
        try:
            self.app.root.after(ROLL_EVERY_MS, self._roll_loop)
        except tk.TclError:
            pass

    def unlock_cursor_skins(self, by_code=False):
        system.set_setting(SKINS, True)
        self.clear_again("windy")
        achievements.secret("windy")
        self._settings_changed()
        return True

    def skin_allowed(self, sid):
        """A skin from the cursor secret needs the secret; a skin from the Daily challenge needs its reward."""
        if sid in cursor_skins.REWARD_IDS:
            from toolbox_app import daily_engine, daily_store
            return sid in daily_engine.skins(daily_store.state())
        return self.on(SKINS)

    def apply_cursor_skin(self):
        sid = str(system.get_setting(cursor_skins.SETTING, "") or "")
        if sid and not self.skin_allowed(sid):
            sid = ""
        if sid and cursor_skins.skin(sid) is None:
            sid = ""
        return cursor_skins.apply(self.app.root, sid)

    def set_cursor_skin(self, sid):
        system.set_setting(cursor_skins.SETTING, sid if cursor_skins.skin(sid) else "")
        return self.apply_cursor_skin()

    # ---- the crack in the matrix
    def start_reboot(self):
        """The window broke: the film of a PC restarting plays over the Toolbox, then the hammer is unlocked."""
        if self.reboot is not None:
            return False
        self.busy_flag = True
        self.reboot = RebootFilm(self.app, on_done=self._reboot_done)
        return True

    def _reboot_done(self):
        self.reboot = None
        self.busy_flag = False
        self.clear_again("matrix")
        self.unlock(HAMMER, "matrix")

    # ---- the other unlocks
    def unlock(self, flag, secret_id):
        first = not self.on(flag)
        system.set_setting(flag, True)
        self._settings_changed()
        achievements.secret(secret_id)
        return first

    def _settings_changed(self):
        win = getattr(self.app, "_settings", None)
        try:
            if win is not None and win.dlg.winfo_exists():
                win.secrets_changed()
        except Exception:                                    # noqa: BLE001
            pass
