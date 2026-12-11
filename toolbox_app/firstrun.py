"""The window that follows the keys window on the very first start (and again after "Clear user data"):
the handful of useful things that are OFF until you ask for them, each with a switch and a line that says what it does.

Every switch works the moment it is flipped (the same code the Settings pages use), so there is nothing to confirm
and closing the window is the same as pressing Done. All of it can be changed later in Settings.

Someone who already used Toolbox before this window existed is never shown it (see migrate()).
TOOLBOX_NO_KEYS_WINDOW switches it off for the automatic tests, like the keys window."""
import os
import threading
import tkinter as tk

from toolbox_app import apikeys, filetypes, notify, system, winintegration
from toolbox_app.core import COMBINE_KEY, load_config, save_config

DONE_KEY = "firstrun_done"                  # top level in the config: "Clear user data" removes it, so the window comes back
UI = "Segoe UI"


# ================================================================ has it been shown?
def migrate():
    """Called once at start-up. A person who already got past the keys window of an older version has seen the
    first-start screens: they don't get this one."""
    try:
        cfg = load_config()
        if DONE_KEY not in cfg and cfg.get(apikeys.DONE_KEY):
            save_config({DONE_KEY: True})
    except Exception:                                            # noqa: BLE001 - never worth a crash
        pass


def done():
    return bool(load_config().get(DONE_KEY))


def pending():
    """Should the window still be shown?"""
    if os.environ.get("TOOLBOX_NO_KEYS_WINDOW"):
        return False
    return not done()


def mark_done():
    save_config({DONE_KEY: True})


# ================================================================ the features
class Feature:
    """One switch: title, a line that explains it, how to read its state and how to change it.
    set(on) returns None when it worked or a short problem text; the switch then goes back."""

    def __init__(self, fid, title, hint, get, set_, available=True, unavailable="Only available on Windows."):
        self.id, self.title, self.hint = fid, title, hint
        self.get, self.set = get, set_
        self.available, self.unavailable = available, unavailable


def _is_win():
    return bool(winintegration.IS_WIN)


def _defaults_get():
    try:
        states = winintegration.groups_state()
    except Exception:                                            # noqa: BLE001
        return False
    return bool(states) and all(s in ("default", "registered", "partial") for s in states.values())


def _defaults_set(on):
    try:
        if on:
            winintegration.register_groups(list(filetypes.ORDER))
        else:
            winintegration.unregister_groups()
    except Exception:                                            # noqa: BLE001
        return "Windows would not change that."
    return None


def _context_get():
    try:
        return winintegration.context_menu_state() == "on"
    except Exception:                                            # noqa: BLE001
        return False


def _context_set(on):
    try:
        system.set_setting("context_menu_off", not on)           # a choice made here is kept
        if on:
            winintegration.install_context_menu()
        else:
            winintegration.remove_context_menu()
    except Exception:                                            # noqa: BLE001
        return "Windows would not change that."
    return None


def _autostart_set(on):
    try:
        system.set_autostart(on)
    except OSError as e:
        return f"Couldn't change this: {e}"
    system.set_setting("autostart", system.get_autostart())
    if bool(system.get_autostart()) != bool(on):
        return "Windows would not change that."
    return None


def _tray_set(on):
    system.set_setting("tray", bool(on))
    return None


def _notif_set(on):
    notify.set_enabled(bool(on))
    return None


def features():
    win = _is_win()
    tray_ok = system.tray_available()
    return [
        Feature("defaults", "Open my files with Toolbox (make it the Windows default)",
                "Puts Toolbox in Windows' list of apps for pictures, GIFs, videos, sound, text, PDF, EPUB and Word files, "
                "so a double-click opens them in Toolbox's own viewers instead of the other programs. Windows wants the "
                "last click from you: when you press Done its Default apps page opens, pick Toolbox there.",
                _defaults_get, _defaults_set, win),
        Feature("context", "Toolbox in the right-click menu",
                "Adds Toolbox to the menu you get when you right-click a file or folder: open a picture, PDF, sound or "
                "video with Toolbox, make an archive, lock a file with a password. (Windows 11: Show more options.)",
                _context_get, _context_set, win),
        Feature("autostart", "Start Toolbox when Windows starts",
                "Toolbox starts by itself when you sign in to Windows, so it is ready (and your reminders and "
                "notifications keep working) without opening it first.",
                lambda: bool(system.get_autostart()), _autostart_set, win),
        Feature("tray", "Keep Toolbox in the tray",
                "Closing the window doesn't quit: Toolbox keeps running as a small icon next to the clock. Click the icon "
                "to open it again or to quit it. Needed for starting hidden with Windows.",
                lambda: bool(system.get_setting("tray", False)), _tray_set, tray_ok,
                "The tray icon library isn't installed in this build."),
        Feature("adult", "Show 18+ tools",
                "Shows the 18+ Scraper and any other adult tools. They stay hidden until you switch this on, and you "
                "are asked once more whether you are 18 or older.",
                lambda: bool(system.get_setting("adult_content", False)), None, True),
        Feature("combine", "Combine the Game launcher and EmuTool",
                "Puts EmuTool and RetroAchievements into the Game launcher as extra tabs, so your games and emulators "
                "are in one place. EmuTool then has no tile of its own.",
                lambda: bool(system.get_setting(COMBINE_KEY, False)), None, True),
        Feature("notifications", "Let Toolbox send notifications",
                "Small Windows pop-ups: a big download is completely finished, your Temp Mail address got a new "
                "e-mail, or a reminder is due. Press Test to see what one looks like.",
                lambda: notify.enabled(), _notif_set, win),
    ]


# ================================================================ the window
class FirstRunWindow:
    def __init__(self, launcher, parent=None, on_close=None):
        from toolbox_app import settings                         # the same switch widget as the Settings pages
        self.app = launcher
        self.on_close = on_close
        self.switches = {}
        self.items = {f.id: f for f in features()}
        self.notif_test = None
        self.defaults_asked = False             # the default-apps switch was turned on in this window
        self.msg = None
        root = parent or launcher.root
        dlg = self.dlg = tk.Toplevel(root)
        dlg.title("Choose your options")
        dlg.transient(root)
        dlg.resizable(False, True)
        head = tk.Frame(dlg)
        head.pack(side="top", fill="x", padx=24, pady=(18, 0))
        tk.Label(head, text="Switch on what you want", font=(UI, 15, "bold"), anchor="w").pack(fill="x")
        tk.Label(head, text="These are off until you ask for them. Every switch works right away, nothing is "
                            "sent anywhere, and you can change all of it later in Settings.",
                 font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=480).pack(fill="x", pady=(4, 10))
        foot = tk.Frame(dlg)                                     # the message line and Done are packed first: they never scroll away
        foot.pack(side="bottom", fill="x", padx=24, pady=(6, 18))
        self.msg = tk.Label(dlg, text="", font=(UI, 9), fg="#666666", anchor="w", justify="left", wraplength=480)
        self.msg.pack(side="bottom", fill="x", padx=24)
        from toolbox_app.scroll import ScrollFrame
        self.scroller = ScrollFrame(dlg)                         # the list is long: wheel / scrollbar when it does not fit the screen
        self.scroller.pack(side="top", fill="both", expand=True, padx=(24, 12))
        body = tk.Frame(self.scroller.inner)
        body.pack(fill="x", padx=(0, 12))
        for n, feat in enumerate(self.items.values()):
            if n:
                tk.Frame(body, height=1, bg="#cccccc").pack(fill="x", pady=4)
            extra = self._test_button if feat.id == "notifications" else None
            hint = feat.hint if feat.available else feat.unavailable
            on = bool(feat.available and feat.get())
            self.switches[feat.id] = settings._switch_row(
                body, feat.title, hint, on, (lambda v, f=feat: self.flip(f, v)), enabled=feat.available, extra=extra)
        self.done_btn = tk.Button(foot, text="Done", width=12, font=(UI, 10, "bold"), command=self.finish)
        self.done_btn.pack(side="right")
        dlg.protocol("WM_DELETE_WINDOW", self.finish)
        dlg.bind("<Escape>", lambda e: self.finish())
        launcher.apply_theme(dlg)
        self.scroller.fit_dialog(dlg)
        w, h = dlg.winfo_reqwidth(), dlg.winfo_reqheight()
        sw, sh = dlg.winfo_screenwidth(), dlg.winfo_screenheight()
        x = root.winfo_rootx() + max(0, (root.winfo_width() - w) // 2)
        y = root.winfo_rooty() + max(0, (root.winfo_height() - h) // 3)
        dlg.geometry(f"+{min(max(x, 0), max(0, sw - w - 10))}+{min(max(y, 0), max(0, sh - h - 60))}")
        dlg.minsize(w, min(h, 320))
        try:
            dlg.lift()
            dlg.focus_force()
        except tk.TclError:
            pass

    # ---- the test button next to "notifications"
    def _test_button(self, row):
        win = _is_win()
        self.notif_test = tk.Button(row, text="Test", font=(UI, 9), padx=10, command=self.test_notification,
                                    state="normal" if win else "disabled")
        self.notif_test.pack(side="right", padx=(8, 0))

    def say(self, text, bad=False):
        try:
            self.msg.configure(text=text, fg="#c0392b" if bad else "#666666")
        except tk.TclError:
            pass

    def test_notification(self):
        self.say("Sending a test notification...")
        self.notif_test.configure(state="disabled")
        result = {}

        def work():
            result["r"] = notify.send("Toolbox", "This is a test notification. It works!", force=True, wait=True)

        t = threading.Thread(target=work, daemon=True)
        t.start()

        def poll():
            if not self.alive():
                return
            if t.is_alive():
                self.app.root.after(100, poll)
                return
            ok, problem = result.get("r", (False, "No answer."))
            self.notif_test.configure(state="normal")
            self.say("Sent. If you don't see it, check Windows' Focus assist / Do not disturb." if ok
                     else f"It could not be shown: {problem}", bad=not ok)
        self.app.root.after(100, poll)

    # ---- flipping a switch
    def _put(self, fid, on):
        sw = self.switches[fid]
        sw.on, sw._pos = bool(on), 1.0 if on else 0.0
        sw.draw()

    def flip(self, feat, on):
        if feat.id == "adult":
            self._flip_adult(on)
            return
        if feat.id == "combine":
            system.set_setting(COMBINE_KEY, bool(on))
            try:
                self.app.combine_changed()
            except Exception:                                    # noqa: BLE001
                pass
            self.say("")
            return
        problem = feat.set(bool(on))
        if feat.id == "defaults" and not problem:
            self.defaults_asked = bool(on)
        if problem:
            self._put(feat.id, not on)
            self.say(problem, bad=True)
            return
        if feat.id == "notifications":
            try:
                self.app.notifications_changed()
            except Exception:                                    # noqa: BLE001
                pass
        self.say("")

    def _flip_adult(self, on):
        from toolbox_app import settings
        if on and not settings.confirm_age(self.dlg, self.app.apply_theme):
            self._put("adult", False)                            # said no (or closed the window): stays off
            return
        system.set_setting("adult_content", bool(on))
        try:
            self.app.content_changed()
        except Exception:                                        # noqa: BLE001
            pass
        if on:
            self.app.ask_for_adult_keys(parent=self.dlg)
        self.say("")

    # ---- leaving
    def finish(self):
        mark_done()
        system.set_setting("context_menu_default_done", True)   # left off here = it is not added by itself later
        want_defaults = bool(self.defaults_asked and self.switches["defaults"].on)
        try:
            self.dlg.destroy()
        except tk.TclError:
            pass
        if want_defaults:                                        # Windows keeps the last click: open its page for it
            try:
                winintegration.open_default_apps()
            except Exception:                                    # noqa: BLE001
                pass
        if self.on_close:
            self.on_close()

    def alive(self):
        try:
            return bool(self.dlg.winfo_exists())
        except tk.TclError:
            return False
