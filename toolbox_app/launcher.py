"""The main window: header, icon grid, and the customization (rename / picture / background)."""
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

from datetime import datetime

from toolbox_app import core
from toolbox_app import fx
from toolbox_app.core import COMBINE_KEY, delete_config_keys, load_config, log_error, save_config
from toolbox_app import dpi, palette, pictures, portable, rewards_apply, rgbmode, taskbar
from toolbox_app import menulayout as ml
from toolbox_app import menuwidgets, menupanels, widgets_extra
from toolbox_app.secrets_hub import Secrets
from toolbox_app.title_colors import TitleBar
from toolbox_app import windowstate
from toolbox_app import pagedl
from toolbox_app import workspace
from toolbox_app import i18n
from toolbox_app import themes
from toolbox_app import access, achievements, apikeys, dlwatch, extbridge, firstrun, jobs, killswitch, mailstate, mailwatch, media, notify, reminders, safemode, system, update, winintegration, workflow_runtime, automation
from toolbox_app import calc_engine, news, quick_launcher, tool_tips
from toolbox_app.about import VERSION, show_testers
from toolbox_app.clock import ClockBox, StopwatchWindow, count_open
from toolbox_app.menu import (REORDER_TIP, WidgetTip, ICON_PX, IMAGE_FILETYPES, ReorderDialog, ToolGrid, ask_name, delete_quietly, make_tool_icon,
                              popup, render_folder_icon, render_icon_image, run_task, store_background, store_custom_icon, themed_menu,
                              MAX_NAME_CHARS)
from toolbox_app.registry import MOVED_TOOLS, TOOLS, entry_parent, expand_tab_entries, saved_data, settings_keys
from toolbox_app import theme
from toolbox_app.theme import PALETTES, SCHEMES, apply_theme_tree, build_palette, configure_ttk, valid_color

WORKSPACE_HINT = ("Press \uFF0B Open tool (or double-click the desktop)  \u2022  drag a title bar to move a window, and to a "
                  "screen edge or corner to snap it  \u2022  right-click a title bar or a dock button for more")
HINT = ("Click a tool to open it  •  hover for details  •  "
        "right-click for favorite, hide, rename, picture, desktop shortcut  •  "
        "Ctrl+click to select several  •  Shift+drag to move an app, drop it on another to make a folder")
CLASSIC_HINT = ("Click a tool to open it  •  hover for details  •  "
                "right-click for favorite, hide, rename, picture, desktop shortcut  •  "
                "Ctrl+click to select several  •  Shift+drag to rearrange (or to move the search bar)")
CLASSIC_KEY = "classic_view"
FEEDBACK_URL = "https://forms.gle/8xXm4DoH7Z2srMbS6"
SWAP_SHOWN = 3                      # quick-swap buttons in the top right: the last three tools used
SWAP_KEEP = 8                       # how many earlier tools are remembered for them
RECENT_COUNT = 3                    # how many recently opened tools the tray menu offers when nothing is a favorite
TRAY_FAVORITES_MAX = 15


GAME_LAUNCHER_ID = "RPG Maker save editor"       # the id of the Game launcher's tile
CAPTURE_ID = "GIF creator"                       # the id of the Capture Tool's tile (it was the GIF creator)
VIDEO_TRIMMER_ID = "Video trimmer"
CAPTURE_MERGE_KEY = "capture_merge"


def entry_id(entry):
    return entry.get("id", entry["name"])


WEBCAM_ID = "Webcam Filters"
WEBCAM_ALWAYS_KEY = "webcam_always"


# tools that start out with "Keep open when I go back to the menu" switched on (the person can switch it off)
DEFAULT_KEEP_OPEN = ("Reminders",)


IDLE_CLOSE_MINUTES = 30      # a tool in the background that has nothing to do for this long closes itself (the person can switch that off)
RECENT_TICK_MS = 15_000     # how often tools waiting in the background are checked ("Recently used tools" setting)
RECENT_DEFAULT = {"on": False, "count": 3, "minutes": 10}
WARM_UP_MS = 4000       # when the heavy libraries start loading in the background (after the opening animation)


ARROW_KEYS = ("Up", "Down", "Left", "Right", "KP_Up", "KP_Down", "KP_Left", "KP_Right")
SEARCH_LOCK_S = 30.0                                                # after an arrow key, typing on the home screen does not start a search this long


class Launcher:
    admin_bypass = False            # set when the administrator started this copy: the whole-program switch doesn't close it

    def __init__(self, root):
        self.root = root
        try:
            news.init()                                      # (a fresh install has no news to catch up on)
        except Exception:                                    # noqa: BLE001 - a star must never stop Toolbox from starting
            log_error("news init")
        self.start_achievements()
        self.root.after(self.JOBS_TICK_MS, self.jobs_tick)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{min(dpi.px(820), sw - 60)}x{min(dpi.px(790), sh - 140)}")       # never taller than the screen
        root.minsize(min(dpi.px(540), sw - 60), min(dpi.px(320), sh - 140))              # small windows are fine: it scrolls
        self.window_keeper = windowstate.Keeper(root, min_size=(min(dpi.px(540), sw - 60), min(dpi.px(320), sh - 140)),
                                                default_size=(min(dpi.px(820), sw - 60), min(dpi.px(790), sh - 140)))
        self.window_keeper.restore()                         # same screen, place and size as when it was closed
        self.window_keeper.watch()
        self._icons = {}
        self._bg_loaded = (None, None)     # (path, PIL image)
        self.tool = None                    # the tool screen that is open right now (None = menu)
        self._last_entry = None             # the tool that was open most recently (also after going back to the menu)
        self._prev_entry = None             # the tool used before the one that is open: the first quick-swap button's target
        self._history = []                  # tools used before the open one, most recent first: the quick-swap buttons
        self.tray = system.Tray()
        self.game_sessions = []
        self.page_watch = self.page_loop = None
        self.page_results = []
        self.ext_downloads = []
        self.ext = extbridge.Bridge(on_open=lambda eid: system.requests.put("open:" + eid), on_show=lambda: system.requests.put("show"),
                                    on_download=self.ext_download, on_ll_cookies=self.ext_ll_cookies)
        self.ext.refresh_snapshot = lambda: self.ext.set_snapshot(*self._tray_items())
        extbridge.CURRENT = self.ext
        self.game_hid_window = False
        self.workspace_view = None          # the Workspace display mode's desktop (kept alive while hidden)
        self.body_area = None
        self._opened_tool = None            # the tool the last open_entry brought up (also when it is a workspace window)
        self._load_user_state(load_config())
        self.rgb_sync()
        self.query = ""                     # what the floating search box is looking for
        self.stopwatch = menuwidgets.Stopwatch()                  # the clock widget's stopwatch
        self.task_cache = menuwidgets.TaskCache(menuwidgets.scheduler_loader())
        self._panels = []                   # folder / "+" / App screen windows that are open over the menu
        self.kept = {}                      # tools left running behind the menu: {tool id: tool screen}
        self.recent_hold = {}               # tools kept by the "Recently used tools" setting: {id: close time, None = on screen}
        self.idle_since = {}                # background tools that have nothing to do: {tool id: since when}
        self.recent_saving = set()          # of those, the ones that were asked to save and are not finished yet
        self._pick = None                   # a tool waiting for a song chosen in the MP3 Player
        core.mp3_picker = self.pick_from_mp3
        core.mp3_sender = self.send_to_mp3
        core.paint_sender = self.send_to_paint
        self.size_listeners = []            # called when menu size / text size change (the Settings sliders)
        access.apply()                      # Settings > Accessibility: motion, contrast, keyboard rings
        theme.set_text_scale(self.text_scale * access.text_boost())
        theme.apply_named_fonts(root)
        self.style = ttk.Style()
        try:
            self.style.theme_use("clam")  # lets us recolor dropdowns, tables, progress bars
        except tk.TclError:
            pass
        self.safe_bar = None
        if safemode.active():
            self.build_safe_bar()
        self.container = tk.Frame(root)
        self.container.pack(fill="both", expand=True)
        self.grid_widget = None
        self.tip_card = None                              # the first-open tour card of a tool, while there is one
        self.secrets = Secrets(self)                           # the cheat code, the windy cursor, cursor skins ...
        root.after(300, self.secrets.apply_cursor_skin)
        root.after(700, lambda: rewards_apply.apply_all(self))          # the Daily challenge rewards: rainbow logo, cursor trail, cursor skin
        root.after(2500, self._warm_settings)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.bind("<Destroy>", self._root_destroyed, add="+")
        self.pending_update = None          # an update found while the window was hidden
        self.update_report = None           # where "Check now" in Settings wants its answer
        self.killed = killswitch.cached()   # tools the maintainer has switched off: {id: message}
        self.webcam_found = None            # None = not looked yet / could not look, True / False = cameras were / were not found at start
        self.current_entry = None
        root.toolbox_launcher = self            # tools reach the launcher through the window (notifications switch, dots)
        self.autolaunch_listeners = []          # called (no arguments) when "Launch when Toolbox launches" changed for any tool
        self._badge_ids = self._compute_badges()
        self.scheduler = reminders.Scheduler(on_change=self.refresh_badges)
        self.mailwatch = mailwatch.Watcher(root, on_change=self.refresh_badges)
        self.dlwatch = dlwatch.Watcher(root, on_warn=self.show_download_warning)
        self.workflow_runtime = workflow_runtime.Runtime(root, open_tool=lambda eid, path: self.open_file_in_tool(eid, path))
        self.automation = automation.Hub(root, hooks={"notify": lambda t, b: notify.send(t, b),
                                                      "open_tool": lambda eid, path: self.open_file_in_tool(eid, path)})
        automation.set_hub(self.automation)
        self.warning_window = None
        self.show_menu()
        self.poll_requests()
        self.quick_keys = quick_launcher.QuickKeys(lambda: system.requests.put("quick"))
        self.root.after(1500, self._start_quick_keys_safely)
        try:
            if (core.DATA_DIR / "silly" / "desktop_icons.json").exists():      # only then is there anything to put back (the Silly tool is not loaded for nothing)
                from toolbox_app.tools import silly as _silly
                _silly.recover_quake()               # an earthquake that was cut short last time: the icons are put back
        except Exception:                            # noqa: BLE001
            pass
        quiet = safemode.active()                    # Safe Mode: none of the background watchers
        if not quiet:
            root.after(1500, self.reminder_tick)
            root.after(3000, self.mailwatch.sync)
        root.after(RECENT_TICK_MS, self.recent_tick)
        if system.get_setting("ext_enabled", False):
            root.after(2500, self.start_ext_bridge)
        if not quiet:
            root.after(6000, self.dlwatch.start)
            root.after(8000, self.workflow_runtime.start)
            root.after(9000, self.automation.start)
            root.after(20000, self.mod_watch_start)
        root.after(safemode.HEALTHY_AFTER_S * 1000, safemode.mark_healthy)   # it ran fine: a normal start next time
        root.after(WARM_UP_MS, core.warm_up)         # load the heavy libraries while the menu is idle
        for seq, step in (("<Control-plus>", 1), ("<Control-equal>", 1), ("<Control-KP_Add>", 1),
                          ("<Control-minus>", -1), ("<Control-KP_Subtract>", -1)):
            root.bind(seq, lambda e, st=step: self.zoom_menu(st))
        root.bind("<Control-Key-0>", lambda e: self.tool is None and self.layout != "workspace" and self.set_sizes(menu=1.0))
        root.bind("<Key>", self._menu_key, add="+")                 # typing on the home screen starts a search
        if sys.platform.startswith("win"):                          # the taskbar may slide over the bottom: keep the search bar and + above it
            root.bind("<Configure>", self._inset_soon, add="+")
            root.after(1500, self._inset_loop)
        root.bind("<Control-f>", self.focus_search)
        self._idle_tray = False                      # the tray icon is only there because Toolbox is in the background
        self._idle_job = None
        root.bind("<FocusIn>", self._focus_moved, add="+")
        root.bind("<FocusOut>", self._focus_moved, add="+")
        for cls in ("Text", "Entry", "TEntry", "Spinbox", "TSpinbox", "TCombobox"):   # these use Ctrl+K themselves
            root.bind_class(cls, "<Control-k>", self.open_palette)
        root.bind("<Control-k>", self.open_palette)
        for cls in ("Text", "Entry", "TEntry"):                                       # Ctrl+T opens a tool in the workspace
            root.bind_class(cls, "<Control-t>", self._workspace_new_tool)
        root.bind("<Control-t>", self._workspace_new_tool)
        root.after(1200, self.ask_for_keys)
        root.after(1500, self.ask_for_firstrun)         # after the keys window: the options that are off until asked for
        if update.configured() and system.get_setting("update_check", True):
            root.after(2500, lambda: update.check_async(manual=False))
        if killswitch.configured():
            root.after(killswitch.CHECK_EVERY_MS, self.killswitch_tick)   # the home screen itself checks too
        root.after(900, self.auto_look_loop)            # light/dark by itself and the seasonal colours

    # ---------- notifications, reminders and the red "unread" dots ----------
    REMINDER_CHECK_MS = 15_000

    def reminder_tick(self):
        """Look for reminders that came due (also the first time right after start-up: missed ones go off then)."""
        try:
            self.scheduler.check()
        except Exception:                       # noqa: BLE001 - a broken config must not stop the timer
            log_error()
        try:
            self.root.after(self.REMINDER_CHECK_MS, self.reminder_tick)
        except tk.TclError:
            pass

    def show_download_warning(self, entries):
        """The Downloads watch found something suspicious: show (or add to) the warning window."""
        win = self.warning_window
        if win is not None:
            try:
                if win.winfo_exists():
                    win.add(entries)
                    win.lift()
                    return win
            except tk.TclError:
                pass
        self.warning_window = dlwatch.WarningWindow(
            self.root, entries, show_in_folder=core.open_folder,
            open_in_checker=lambda path: self.open_file_in_tool("Malware Checker", path),
            open_quarantine=lambda: self.open_tool_tab("Malware Checker", "quarantine"))
        try:
            apply_theme_tree(self.warning_window, self.pal)
        except Exception:                                        # noqa: BLE001
            pass
        return self.warning_window

    def notifications_changed(self):
        """The notifications switch was flipped (Settings, or the banner in Reminders)."""
        self.mailwatch.sync()
        if notify.enabled():
            self.mailwatch.check_now()
        self.refresh_badges()

    @staticmethod
    def _compute_badges():
        ids = set()
        try:
            if reminders.unread_count() > 0:
                ids.add("Reminders")
            if mailstate.unread_count() > 0:
                ids.add("Temp Mail")
        except Exception:                       # noqa: BLE001
            log_error()
        return ids

    def has_badge(self, entry):
        return entry_id(entry) in self._badge_ids

    def _news_keys(self, entry):
        """The keys that decide whether a tile gets the blue "new" star: its own, or - for a folder - those of the tools inside it."""
        if entry.get("widget"):
            return []
        if entry.get("folder"):
            f = ml.folder_by_id(self.custom, entry["folder"])
            return list(f["keys"]) if f else []
        if entry.get("secret") and not system.get_setting(entry["secret"], False):
            return []
        return [entry_id(entry)]

    def is_new(self, entry):
        try:
            return any(news.is_new(k) for k in self._news_keys(entry))
        except Exception:                                    # noqa: BLE001
            return False

    def new_tip(self, entry):
        for k in self._news_keys(entry):
            if news.is_new(k):
                return news.tip_for(k)
        return ""

    def refresh_badges(self):
        """Recompute which tools have something unread; repaint the menu when that changed and tell open tools."""
        ids = self._compute_badges()
        changed = ids != self._badge_ids
        self._badge_ids = ids
        if changed and self.tool is None and self.grid_widget is not None:
            self.refresh_grid()
        seen = {id(t): t for t in list(self.kept.values()) + ([self.tool] if self.tool is not None else [])}
        for tool in seen.values():
            hook = getattr(tool, "external_change", None)
            if hook is not None and self._tool_alive(tool):
                try:
                    hook()
                except Exception:               # noqa: BLE001
                    log_error()

    def _load_user_state(self, cfg):
        """Colours, names, pictures, favorites... from the saved settings (at start-up and after an import)."""
        self.mode = cfg.get("theme", "dark")
        if self.mode not in PALETTES:
            self.mode = "dark"
        self.scheme = cfg.get("scheme") if cfg.get("scheme") in SCHEMES or cfg.get("scheme") == "Custom" else "Default"
        self.scheme_color = cfg.get("scheme_color") if valid_color(cfg.get("scheme_color")) else ""
        self.text_color = cfg.get("text_color") if valid_color(cfg.get("text_color")) else ""
        if self.scheme == "Custom" and not self.scheme_color:
            self.scheme = "Default"
        self.snow_mode = cfg.get("snow") if cfg.get("snow") in themes.SNOW_MODES else "december"
        acc = cfg.get("accent")
        self.accent = acc if isinstance(acc, str) and len(acc) == 7 and acc.startswith("#") else ""
        if rgbmode.is_rgb(acc):
            self.accent = rgbmode.RGB                       # RGB mode: the accent glides through the rainbow
        menu = cfg.get("menu")
        self.custom = menu if isinstance(menu, dict) else {}
        for key in ("names", "icons"):
            if not isinstance(self.custom.get(key), dict):
                self.custom[key] = {}
        if not isinstance(self.custom.get("favorites"), list):
            self.custom["favorites"] = []
        if not isinstance(self.custom.get("hidden"), list):
            self.custom["hidden"] = []
        for key in ("keep_open", "keep_open_seen", "recent", "autolaunch"):
            if not isinstance(self.custom.get(key), list):
                self.custom[key] = []
        self.apply_keep_open_defaults()
        self.fav_only = bool(self.custom.get("fav_only")) and bool(self.custom["favorites"])
        self.plugins_refresh(redraw=False)

    def apply_keep_open_defaults(self):
        """Switch 'keep open' on - once - for the tools that should start that way (Reminders). 'Once' is
        remembered in keep_open_seen, so turning it off again later sticks."""
        seen = self.custom.setdefault("keep_open_seen", [])
        keep = self.custom.setdefault("keep_open", [])
        for eid in DEFAULT_KEEP_OPEN:
            if eid not in seen:
                seen.append(eid)
                if eid not in keep:
                    keep.append(eid)

    # ---------- the keys window (first start, and after the saved data was cleared) ----------
    def ask_for_keys(self, wait=True):
        """Open the 'set up your keys' window if it hasn't been dealt with yet and a slot is still empty.
        With wait it holds back until the opening animation is over and the window is on screen."""
        if not apikeys.should_prompt():
            return None
        win = getattr(self, "_keys_window", None)
        if win is not None and win.alive():
            return win
        if wait:
            intro = getattr(self, "_intro", None)
            try:
                hidden = not self.root.winfo_viewable()
            except tk.TclError:
                return None
            if hidden or (intro is not None and not intro.done):
                self.root.after(700, self.ask_for_keys)
                return None
        self._keys_window = apikeys.KeysWindow(self)
        return self._keys_window

    def ask_for_firstrun(self, wait=True):
        """The options window that follows the keys window on a first start (and after the data was cleared)."""
        if not firstrun.pending():
            return None
        win = getattr(self, "_firstrun_window", None)
        if win is not None and win.alive():
            return win
        if wait:
            keys = getattr(self, "_keys_window", None)
            intro = getattr(self, "_intro", None)
            try:
                hidden = not self.root.winfo_viewable()
            except tk.TclError:
                return None
            busy = (keys is not None and keys.alive()) or apikeys.should_prompt()
            if hidden or busy or (intro is not None and not intro.done):
                self.root.after(700, self.ask_for_firstrun)
                return None
        self._firstrun_window = firstrun.FirstRunWindow(self)
        return self._firstrun_window

    def ask_for_adult_keys(self, parent=None, on_close=None):
        """Turning 'Show 18+ tools' on: a small popup for the keys the 18+ tools need (only when a slot is empty).
        Those keys are never part of the normal first-start window."""
        if os.environ.get("TOOLBOX_NO_KEYS_WINDOW") or not apikeys.adult_on():
            return None
        keys = apikeys.adult_keys()
        if not apikeys.missing(keys):
            return None
        win = getattr(self, "_adult_keys_window", None)
        if win is not None and win.alive():
            return win
        self._adult_keys_window = apikeys.KeysWindow(
            self, keys=keys, parent=parent, on_close=on_close, title="Keys for the 18+ tools",
            intro="The 18+ tools need your own free account details to work. Press the button next to a slot, copy "
                  "the value from the page that opens and paste it in. They are saved on this computer only, and you "
                  "can fill them in later in Settings > Your data.")
        return self._adult_keys_window

    # ---------- achievements (the "super secret setting") ----------
    ACH_TICK_MS = 60000

    def start_achievements(self):
        self.ach = achievements.Achievements(announce=self.show_achievement, adult=self.adult_enabled)
        achievements.INSTANCE = self.ach
        achievements.HIDDEN_LISTENERS.append(self.on_hidden_code)
        self.ach.on_change = self.refresh_gold
        self._ach_last = time.time()
        self._ach_toast = None
        self.root.after(1500, self.refresh_gold)
        self.root.after(self.ACH_TICK_MS, self.achievement_tick)

    def achievement_tick(self):
        now = time.time()
        try:
            self.ach.tick(min(now - self._ach_last, 600))
        except Exception:                                    # noqa: BLE001 - a useless feature must never get in the way
            pass
        self._ach_last = now
        self.refresh_gold()
        self.root.after(self.ACH_TICK_MS, self.achievement_tick)

    def on_hidden_code(self, action):
        """A code typed into the admin password prompt: it opens something hidden. Nothing is announced."""
        if not self.root.winfo_exists():
            return
        if action == "cyoc":
            system.set_setting("secret_cyoc", True)
            self.refresh_grid(animate=True)
        elif action == "spicychat":
            system.set_setting("secret_spicychat", True)
            self.refresh_grid(animate=True)
        elif action == "pickaxe":                              # the RESET code: every secret can be tried again
            self.secrets.reset_all()
        elif action == "cursor":
            self.secrets.unlock_cursor_skins(by_code=True)
        elif action == "spawn_cursor":
            self.secrets.spawn_cursor_soon()
        elif action == "jeopardy":
            system.set_setting("secret_jeopardy", True)
            self.refresh_grid(animate=True)
        elif action == "modmanager":
            system.set_setting("secret_modmanager", True)
            self.refresh_grid(animate=True)
        elif action == "freeshield":                           # a broken daily streak goes back to the longest one
            from toolbox_app import daily_store
            before, now = daily_store.restore_streak()
            try:
                self.show_achievement("Daily challenge", "Your streak is back: %d -> %d days." % (before, now) if now > before else "Your streak is already at its longest (%d days)." % now)
            except Exception:                                  # noqa: BLE001
                pass
        elif action == "fixdaily":                             # today's daily challenge gets another deal (same game and level)
            from toolbox_app import daily_store
            ch = daily_store.reroll()
            try:
                self.show_achievement("Daily challenge", "Today's %s (%s) has a new deal. Press Restart in the game, or open it again." % (ch["name"], ch["level"]))
            except Exception:                                  # noqa: BLE001
                pass

    def refresh_gold(self):
        """The title bar turns gold once every achievement is earned, or the colour picked in Settings (Windows 11 only)."""
        try:
            achievements.set_caption_color(self.root, achievements.caption_color())
        except Exception:                                    # noqa: BLE001
            pass
        win = getattr(self, "_settings", None)
        try:
            if win is not None and win.dlg.winfo_exists():
                win.achievements_changed()                   # its "Window bar colour" card appears right away
        except Exception:                                    # noqa: BLE001
            pass

    def show_achievement(self, title, text, header=None):
        """A small pop-up in the corner of the window (stays 4 seconds; 6 when it says what a secret unlocked)."""
        try:
            old = getattr(self, "_ach_toast", None)
            if old is not None and old.winfo_exists():
                old.destroy()
            root = self.root
            pal = self.pal or {}
            top = tk.Toplevel(root)
            top.overrideredirect(True)
            top.attributes("-topmost", True)
            frame = tk.Frame(top, bg=pal.get("surface", "#202020"), highlightthickness=2,
                             highlightbackground=achievements.GOLD)
            frame.pack()
            tk.Label(frame, text="\U0001F3C6  " + (header or "Achievement unlocked"), font=("Segoe UI", 9, "bold"), fg=achievements.GOLD,
                     bg=pal.get("surface", "#202020")).pack(anchor="w", padx=12, pady=(8, 0))
            tk.Label(frame, text=title, font=("Segoe UI", 11, "bold"), fg=pal.get("fg", "#ffffff"),
                     bg=pal.get("surface", "#202020")).pack(anchor="w", padx=12)
            tk.Label(frame, text=text, font=("Segoe UI", 9), fg=pal.get("muted", "#aaaaaa"), bg=pal.get("surface", "#202020"),
                     wraplength=300, justify="left").pack(anchor="w", padx=12, pady=(0, 8))
            top.update_idletasks()
            x = root.winfo_rootx() + root.winfo_width() - top.winfo_reqwidth() - 20
            y = root.winfo_rooty() + root.winfo_height() - top.winfo_reqheight() - 24
            top.geometry(f"+{max(0, x)}+{max(0, y)}")
            self._ach_toast = top
            top.after(6500 if header else 4000, lambda: top.winfo_exists() and top.destroy())
        except tk.TclError:
            pass
        self.refresh_gold()

    # ---------- kill switch ----------
    def killswitch_tick(self):
        killswitch.check_async()            # covers a tool that stays open for a long time
        self.root.after(killswitch.CHECK_EVERY_MS, self.killswitch_tick)

    def entry_key(self, entry):
        return entry_id(entry)

    def all_tools(self):
        return list(TOOLS)

    def tabs_separate(self):
        """Settings > Content > 'Show tabs as separate tools' (off by default)."""
        return bool(system.get_setting("tabs_separate", False))

    def tool_entries(self):
        """Everything the menu can show: the tools, or - with tabs shown as tools - one entry per tab."""
        return expand_tab_entries(TOOLS) if self.tabs_separate() else list(TOOLS)

    def _id_killed(self, eid):
        """Switched off by the maintainer: the tool itself, or (for 'tool::tab') the whole tool it belongs to."""
        return eid in self.killed or eid.split(killswitch.TAB_SEP)[0] in self.killed

    def is_disabled(self, entry):
        return self._id_killed(entry_id(entry))

    def disabled_notice(self, entry):
        eid = entry_id(entry)
        why = self.killed.get(eid) or self.killed.get(eid.split(killswitch.TAB_SEP)[0], "")
        return "This tool has been switched off by the Toolbox administrator." + (f"\n\n{why}" if why else "")

    def tab_locks(self, entry):
        """{tab id: message} of the single tabs of this tool that are switched off ('<tool id>::<tab id>')."""
        prefix = entry_parent(entry) + killswitch.TAB_SEP
        return {k[len(prefix):]: v for k, v in self.killed.items() if k.startswith(prefix) and len(k) > len(prefix)}

    def push_tab_locks(self, notify=False):
        """Hand the switched-off tabs to the open tool (greys them out). With notify, say so when the tab
        the person is looking at was just switched off."""
        tool, entry = self.tool, self.current_entry
        if tool is None or entry is None or not hasattr(tool, "apply_locks"):
            return
        before = tool.selected_tab_id() if hasattr(tool, "selected_tab_id") else None
        newly = tool.apply_locks(self.tab_locks(entry))
        self.apply_theme(tool)
        if notify and newly and before in newly:
            messagebox.showinfo(self.title_for(entry), tool.lock_notice(before), parent=self.root)

    def apply_killswitch(self, disabled):
        """Use a new kill-switch state: remember it, repaint the menu, close a tool that was just switched off
        (or grey out a single tab of it). If the whole program was switched off: say why and close."""
        reason = killswitch.whole_program_off(disabled)
        if reason is not None and not self.admin_bypass:
            self.killed = dict(disabled)
            killswitch.save_cache(self.killed)
            self.close_for_killswitch(reason)
            return
        if disabled == self.killed:
            return
        self.killed = dict(disabled)
        killswitch.save_cache(self.killed)
        for eid in [k for k in self.kept if self._id_killed(k) and self.kept[k] is not self.tool]:
            self.drop_kept(eid, ask=False)          # a tool that was switched off must not keep running in the background
        if self.workspace_view is not None:
            self.workspace_view.apply_killswitch()
        entry = self.current_entry
        if self.tool is not None and entry is not None and self.is_disabled(entry):
            notice = self.disabled_notice(entry)
            self.show_menu()
            messagebox.showinfo(self.title_for(entry), notice, parent=self.root)
        else:
            self.push_tab_locks(notify=True)
            self.refresh_grid()

    def close_for_killswitch(self, reason):
        """Tell people why Toolbox is switched off, then close it (without asking about unsaved work)."""
        if getattr(self, "_closing_for_killswitch", False):
            return
        self._closing_for_killswitch = True
        try:
            self.show_window()
        except Exception:  # noqa: BLE001
            pass
        messagebox.showinfo("Toolbox", killswitch.closed_text(reason), parent=self.root)
        self.quit(force=True)

    # ---------- updates ----------
    def check_updates_now(self, report):
        self.update_report = report
        update.check_async(manual=True)

    def on_update_result(self, manual, info, err):
        report = self.update_report if manual else None
        if report is not None:
            try:
                if err:
                    report(err, True)
                elif info is None:
                    report(f"You're up to date (v{VERSION}).", False)
                else:
                    report(f"Version {info.version} is available.", False)
            except tk.TclError:
                pass                        # the settings window was closed
        if err or info is None:
            return
        if not manual and update.state().get("skip") == info.tag:
            return
        if self.root.state() == "withdrawn":
            self.pending_update = info      # show it when the window comes back from the tray
        else:
            self.show_update(info, auto=not manual and system.get_setting("update_auto", False)
                             and self.tool is None)

    def show_update(self, info, auto=False):
        win = getattr(self, "_update_win", None)
        if win is not None and win.dlg.winfo_exists():
            win.dlg.lift()
            return
        self._update_win = update.UpdateWindow(self, info, auto=auto)

    # ---------- window closing / tray ----------
    # ---------- Safe Mode ----------
    def build_safe_bar(self):
        bar = self.safe_bar = tk.Frame(self.root, bg="#b45309")
        bar.pack(side="top", fill="x")
        tk.Label(bar, text="SAFE MODE  " + safemode.notice(), bg="#b45309", fg="#ffffff", anchor="w", justify="left",
                 wraplength=900, font=("Segoe UI", 9, "bold")).pack(side="left", fill="x", expand=True, padx=10, pady=4)
        tk.Button(bar, text="Restart normally", font=("Segoe UI", 9), relief="flat", bg="#ffffff", fg="#7c2d12",
                  padx=10, command=self.restart_app).pack(side="right", padx=8, pady=3)
        bar._keep_colors = True            # the theme must not repaint it

    def restart_in_safe_mode(self):
        safemode.request_next()
        self.restart_app()

    def _root_destroyed(self, event):
        """However the window goes away, the tray icon goes with it. Its thread (pystray) keeps a Python process alive after the
        window is gone, so a copy of Toolbox that was closed in an unusual way would stay in the task manager."""
        if event.widget is self.root:
            try:
                self.tray.hide()
            except Exception:                                # noqa: BLE001 - closing must never fail because of the icon
                pass

    def on_close(self):
        self.window_keeper.save_now()
        if self.workspace_view is not None:
            self.workspace_view.save_now()
        if system.get_setting("tray", False) and self.show_tray():
            self.root.withdraw()            # keep running; the tray icon brings it back
        else:
            self.quit()

    def quit(self, force=False):
        shown = [(self.current_entry, self.tool)] if self.tool is not None and not force else []
        hidden = [(self.entry_by_id(eid), t) for eid, t in list(self.kept.items())
                  if t is not self.tool and not force]
        for entry, tool in shown + hidden:
            confirm = getattr(tool, "confirm_close", None)
            if confirm is None:
                continue
            try:
                if tool is not self.tool and entry is not None:
                    self.show_window()
                    self.open_entry(entry)       # bring it to the front, so the question about it makes sense
                if not confirm():                # e.g. the PDF editor asking about unsaved changes
                    self.show_window()
                    return
            except Exception:                    # noqa: BLE001
                pass
        view = self.workspace_view
        if view is not None and not force:
            try:
                if not view.confirm_all():                   # a tool in a workspace window had unsaved work: cancel
                    self.show_window()
                    return
            except tk.TclError:
                pass
        if view is not None:
            try:
                view.save_now()
            except tk.TclError:
                pass
        n = jobs.QUEUE.live_count()
        if n and not getattr(self, "restart_requested", False):
            word = "job is" if n == 1 else "jobs are"
            if not messagebox.askyesno("Jobs still running", f"{n} {word} still running in the background (see Jobs). "
                                       "Closing Toolbox stops them. Close anyway?", default="no", parent=self.root):
                self.show_window()
                return
        jobs.QUEUE.cancel_all()
        jobs.QUEUE.save()
        try:
            self.quick_keys.stop()
        except Exception:                                    # noqa: BLE001
            pass
        self.window_keeper.save_now()
        self.window_keeper.stop()
        self.stop_page_watch()
        self.ext.stop()
        self.finish_portable()
        self.tray.hide()
        self.root.destroy()

    def finish_portable(self):
        """Portable mode may have been switched while Toolbox ran: bring the last changes over to the other place."""
        try:
            portable.finish(core.PORTABLE, core.DATA_DIR, core.CONFIG_PATH)
        except Exception:                                # noqa: BLE001 - closing must never fail because of this
            pass

    def restart_app(self, admin=False):
        """Close Toolbox (asking about unsaved work as usual) and start it again once it is gone (admin=True: with administrator rights)."""
        self.restart_requested = "admin" if admin else True
        self.quit()
        try:
            if self.root.winfo_exists():                 # somebody said "cancel": stay open, no restart
                self.restart_requested = False
        except tk.TclError:
            pass

    IDLE_TRAY_DELAY_MS = 500

    def _focus_moved(self, _event=None):
        """Focus changed somewhere in Toolbox: look again (a moment later, so moving between our own windows doesn't flicker)."""
        if self._idle_job is None:
            self._idle_job = self.root.after(self.IDLE_TRAY_DELAY_MS, self.sync_idle_tray)

    def sync_idle_tray(self):
        """The tray icon follows focus: shown while another program has it (Toolbox still open), gone when Toolbox is back."""
        self._idle_job = None
        try:
            if self.root.state() == "withdrawn" or self.active_games() or not system.tray_available():
                return                                      # hidden in the tray / waiting for a game: that tray is its own
            want = bool(system.get_setting("tray_unfocused", True)) and self.root.focus_displayof() is None
            if want and self.tray.icon is None:
                self._idle_tray = self.show_tray()
            elif not want and self._idle_tray:
                self._idle_tray = False
                self.tray.hide()
                self.stop_page_watch()
        except tk.TclError:
            pass

    def show_tray(self):
        """Put the icon in the notification area. Its menu lists the favorites (or the last tools you opened)."""
        head, items = self.tray_items()
        ok = self.tray.show(head, items, self.tray_extra_items())
        if ok:
            self.start_page_watch()
        return ok

    # ---------- the video page open in the browser (tray: "Download video as") ----------
    def page_menu_items(self):
        if not system.get_setting("tray_download", True) or self.page_watch is None:
            return []
        return pagedl.menu_items(self.page_watch.page)

    def tray_extra_items(self):
        return self.jobs_menu_items() + self.game_menu_items() + self.page_menu_items()

    def start_page_watch(self):
        if not system.get_setting("tray_download", True):
            return False
        if self.page_watch is None:
            self.page_watch = pagedl.PageWatcher(on_change=lambda page: system.requests.put("page:changed"))
        if self.page_loop is None:
            self.page_loop = pagedl.PageLoop(self.page_watch)
        return self.page_loop.start()

    def stop_page_watch(self):
        if self.page_loop is not None:
            self.page_loop.stop()

    def page_changed(self):
        head, items = self.tray_items()
        self.tray.update(head, items, self.tray_extra_items())

    def start_page_download(self, kind):
        """The tray's "Download video as > MP4 / MP3": download the page that was open in the browser."""
        page = self.page_watch.page if self.page_watch is not None else None
        if page is None:
            self.tray.notify("Open a video page in your browser first.", "Toolbox")
            return False
        self.tray.notify(f"Downloading {kind.upper()}... you'll get a message when it is done.", page.get("title") or page["site"])

        def done(ok, message, folder, page=page, kind=kind):
            self.page_results.append((ok, message, folder, kind))
            system.requests.put("dl:done")
        pagedl.run_as_job(page, kind, done, tool="Tray download")
        return True

    def page_download_done(self):
        while self.page_results:
            ok, message, folder, kind = self.page_results.pop(0)
            if ok:
                title, body = "Download finished", f"{message}  ({kind.upper()}) was saved to {folder}"
            else:
                title, body = "The download didn't work", message
            self.tray.notify(body, title)
            try:
                notify.send(title, body)
            except Exception:                                    # noqa: BLE001
                pass

    # ---------- a game is running (started from EmuTool or the Game launcher) ----------
    def active_games(self):
        return [s for s in self.game_sessions if not s.ended]

    def game_menu_items(self):
        """The tray lines for the game that is running ([] when none): a heading and the four quick actions."""
        games = self.active_games()
        if not games:
            return []
        g = games[-1]
        return [(f"Playing: {g.title}"[:60], None),
                ("Add a quick note to this game", "game:note"),
                ("Kill the process of the game", "game:kill"),
                (lambda item, g=g: "Remove from favorites" if g.is_favorite() else "Add to favorites", "game:fav"),
                ("Take a screenshot", "game:shot")]

    def game_started(self, proc, game, library, on_change=None):
        """EmuTool / the Game launcher started a game. Toolbox waits in the tray while it runs (unless that is
        switched off) and comes back when the game closes. Returns the GameSession."""
        from toolbox_app import gamesession as gs
        if proc is None or not game or "path" not in game:
            return None
        session = gs.GameSession(proc, game, library, on_change)
        self.game_sessions.append(session)
        sid = id(session)
        gs.watch(proc, lambda: system.requests.put(f"game:ended:{sid}"))
        if not system.get_setting("game_tray", True) or not system.tray_available():
            return session
        session.hid_window = self.root.state() != "withdrawn"
        if session.hid_window:
            self.window_keeper.save_now()
        head, items = self.tray_items()
        if not self.tray.show(head, items, self.tray_extra_items()):
            session.hid_window = False
            return session
        if session.hid_window:
            self.game_hid_window = True                             # whichever game ends last brings the window back
            self.root.withdraw()
        if not system.get_setting("game_tray_intro", False):          # the very first time: say where Toolbox went
            system.set_setting("game_tray_intro", True)
            self.root.after(900, lambda: self.tray.notify(gs.INTRO_TEXT, gs.INTRO_TITLE))
        return session

    def game_ended(self, sid):
        session = next((s for s in self.game_sessions if str(id(s)) == str(sid)), None)
        if session is None:
            return False
        session.ended = True
        self.game_sessions.remove(session)
        if self.active_games():
            head, items = self.tray_items()
            self.tray.update(head, items, self.tray_extra_items())
            return True
        hid, self.game_hid_window = self.game_hid_window, False
        if hid and self.root.state() == "withdrawn":
            self.show_window()                                      # back in the window the person was in
        elif self.root.state() == "withdrawn":
            self.tray.hide()
            self.show_tray()                                        # the normal tray menu again
        return True

    def game_action(self, name):
        from toolbox_app import gamewindows as gw
        games = self.active_games()
        if not games:
            return False
        g = games[-1]
        if name == "note":
            gw.QuickNote(self.root, g.game, on_saved=lambda: self.tray.notify("Note saved.", g.title))
        elif name == "kill":
            if g.kill():
                self.tray.notify("The game was closed.", g.title)
        elif name == "fav":
            on = g.toggle_favorite()
            head, items = self.tray_items()
            self.tray.update(head, items, self.tray_extra_items())
            self.tray.notify("Added to your favorites." if on else "Removed from your favorites.", g.title)
        elif name == "shot":
            path, became = g.take_screenshot()
            if path is None:
                self.tray.notify("The screenshot couldn't be taken.", g.title)
            else:
                self.tray.notify("Screenshot saved. You can see it in the launcher."
                                 + (" It is now the game's picture." if became else ""), g.title)
        else:
            return False
        return True

    def start_ext_bridge(self):
        """The browser extension's local server (only when the person switched it on in the Browser extension tool)."""
        ok = self.ext.start()
        if ok:
            self.ext.set_snapshot(*self.tray_items())
        return ok

    def ext_ll_cookies(self, cookies, user_agent):
        """The browser extension hands over the browser's LoversLab login (captcha and 2-step sign-in were done there).
        Called from the extension server's thread; returns the member's name."""
        from toolbox_app.tools import modmanager
        sess = modmanager.ll_session()
        sess.import_cookies(cookies, user_agent)
        return sess.member_name()

    def ext_download(self, url, title, kind):
        """A download asked for by the browser extension (called from the extension server's thread)."""
        self.ext_downloads.append((url, title, kind))
        system.requests.put("ext:dl")

    def run_ext_downloads(self):
        while self.ext_downloads:
            url, title, kind = self.ext_downloads.pop(0)
            site = pagedl.site_of(url) or "Web"
            if site in pagedl.ADULT and not system.get_setting("adult_content", False):
                self.tray.notify("Downloads from that site are only offered when 18+ is switched on in Settings.", "Toolbox")
                continue
            page = {"site": site, "url": url, "title": title, "seen": time.time()}
            self.tray.notify(f"Downloading {kind.upper()}... you'll get a message when it is done.", title or site)

            def done(ok, message, folder, page=page, kind=kind):
                self.page_results.append((ok, message, folder, kind))
                system.requests.put("dl:done")
            pagedl.run_as_job(page, kind, done, tool="Browser extension")

    def tray_items(self):
        """(heading, [(label, tool id)]) for the tray menu: favorites if there are any, else the last 3 opened tools."""
        head, items = self._tray_items()
        self.ext.set_snapshot(head, items)
        return head, items

    def _tray_items(self):
        pool = [e for e in self.visible_pool() if not self.is_disabled(e)]
        favs = [e for e in pool if self.is_favorite(e)]
        if favs:
            return "Favorites", [(self.label_for(e), entry_id(e)) for e in favs[:TRAY_FAVORITES_MAX]]
        by_id = {entry_id(e): e for e in pool}
        recent = [by_id[eid] for eid in self.custom.get("recent", []) if eid in by_id][:RECENT_COUNT]
        return ("Recently opened", [(self.label_for(e), entry_id(e)) for e in recent]) if recent else ("", [])

    def entry_by_id(self, eid):
        entries = self.tool_entries()
        for e in entries:
            if entry_id(e) == eid:
                return e
        parent = eid.split(killswitch.TAB_SEP)[0]       # a shortcut to a tab, but tabs aren't tools right now
        if parent != eid:
            for e in entries:
                if entry_id(e) == parent:
                    return e
        for e in entries:                               # the id of a whole tool (a favourite, a shortcut, a saved workspace window) while its tabs are tiles:
            if e.get("parent") == eid:                  # the first tab stands in for it
                return e
        return None

    def open_share(self, link):
        """A toolbox://share?u=... link (or a share address): the file share opens in its own window."""
        from toolbox_app import shareopen
        base = shareopen.parse_link(link)
        if base is None:
            return False
        try:
            self.root.deiconify()
            self.root.lift()
        except tk.TclError:
            pass
        shareopen.ShareWindow(self.root, base, lambda w: apply_theme_tree(w, self.pal))
        return True

    def open_mod_link(self, text):
        """A mod link (Thunderstore install button, Nexus 'Mod Manager Download', modpack link): the Mod manager opens and takes it."""
        if text.startswith(MODLINK_FILE):
            text = take_stashed_link()
        if not text or not self.open_by_id("Mod manager"):
            return False
        tool = self.tool
        fn = getattr(tool, "handle_link", None) if getattr(tool, "TITLE", "") == "Mod manager" else None
        if fn is None:
            return False
        try:
            fn(text)
        except Exception as e:                                       # noqa: BLE001 - a link must never take the launcher down
            log_error(f"mod link: {e}")
            return False
        return True

    def open_by_id(self, eid):
        """Open a tool by its id (from the tray menu or a desktop shortcut). False if there is no such tool."""
        if eid.startswith("share:"):
            return self.open_share(eid[6:])
        if eid.startswith("modlink:"):
            return self.open_mod_link(eid[8:])
        if eid in MOVED_TOOLS:                       # a tool that is a tab of another tool now
            return self.open_tool_tab(*MOVED_TOOLS[eid])
        entry = self.entry_by_id(eid)
        if eid == VIDEO_TRIMMER_ID and self.capture_merged():
            return self.open_tool_tab(CAPTURE_ID, "trim")          # the Video trimmer is a tab of the Capture Tool now
        if entry is not None and self.combine_enabled() and entry_parent(entry) == "EmuTool":
            # EmuTool is a tab of the Game launcher now: a shortcut or tray entry for it opens that tab
            tab = entry.get("tab") or eid.partition(killswitch.TAB_SEP)[2]          # "EmuTool::ra" works in either layout
            return self.open_tool_tab(GAME_LAUNCHER_ID, "emu_ra" if tab == "ra" else "emutool")
        if entry is None or not self.adult_allowed(entry):
            return False
        self.open_entry(entry)
        return True

    def open_locked_file(self, path):
        """A .tbxlock file was double-clicked (or sent by a second copy): open the File Encryptor ready for it."""
        if not self.open_by_id("Explorer Tools"):
            return False
        tool = self.tool
        fn = getattr(tool, "open_locked", None) if getattr(tool, "TITLE", "") == "Explorer Tools" else None
        return bool(fn and fn(path))

    # ---------- MP3 Player integration ----------
    def pick_from_mp3(self, origin, callback, purpose="this"):
        """Show the MP3 Player in 'choose a song' mode. The tool that asked stays alive underneath; when a song is
        clicked (or Cancel is pressed) it comes back and gets the path. False if that cannot be done."""
        entry = self.current_entry
        mp3 = self.entry_by_id("MP3 Player")
        if entry is None or mp3 is None or origin is not self.tool or entry_id(entry) == "MP3 Player":
            return False
        eid = entry_id(entry)
        was_kept = eid in self.kept
        origin.keep_alive = True
        self.kept[eid] = origin
        self._pick = {"entry": entry, "origin": origin, "cb": callback, "was_kept": was_kept}
        self.open_entry(mp3)
        tool = self.tool
        if not hasattr(tool, "begin_pick"):
            self._abandon_pick()
            return False
        tool.begin_pick(self._finish_pick, purpose)
        return True

    def _finish_pick(self, path):
        pick = getattr(self, "_pick", None)
        self._pick = None
        if not pick:
            return
        self.open_entry(pick["entry"])                       # the tool comes back exactly as it was left
        self._release_pick(pick)
        if path:
            try:
                pick["cb"](path)
            except Exception:                                # noqa: BLE001
                pass

    def _release_pick(self, pick):
        """The tool is no longer held open for the picker (unless it was kept open anyway)."""
        entry, origin = pick["entry"], pick["origin"]
        if not pick["was_kept"] and not self.is_keep_open(entry):
            origin.keep_alive = False
            if self.kept.get(entry_id(entry)) is origin:
                self.kept.pop(entry_id(entry), None)

    def _abandon_pick(self):
        """The person left the MP3 Player without choosing (Back, or another tool): let go of the waiting tool."""
        pick = getattr(self, "_pick", None)
        self._pick = None
        if not pick:
            return
        self._release_pick(pick)
        mp3 = self.kept.get("MP3 Player")
        if mp3 is not None and hasattr(mp3, "end_pick"):
            mp3.end_pick()

    def send_to_mp3(self, paths):
        """Open the MP3 Player with these songs added (from the YouTube / SoundCloud converter)."""
        mp3 = self.entry_by_id("MP3 Player")
        if mp3 is None:
            return False
        if getattr(self, "_pick", None):
            self._abandon_pick()
        self.open_entry(mp3)
        fn = getattr(self.tool, "receive_files", None)
        return bool(fn and fn(list(paths)))

    def send_to_paint(self, path):
        """Open Paint with a picture from another tool (the background remover, the collage maker)."""
        if getattr(self, "_pick", None):
            self._abandon_pick()
        if not os.path.isfile(path) or not self.open_by_id("Paint"):
            return False
        fn = getattr(self._opened_tool, "import_cutout", None)
        return bool(fn and fn(path))

    def open_tool_tab(self, eid, tab_id):
        """Open a tool and jump to one of its tabs (the other tabs stay available)."""
        if not self.open_by_id(eid):
            return False
        tool = self._opened_tool
        nb = getattr(tool, "_tab_notebook", None)
        frame = (getattr(tool, "_tab_frames", None) or {}).get(tab_id)
        if nb is None or frame is None:
            return False
        try:
            nb.select(frame)
        except tk.TclError:
            return False
        return True

    def open_file_in_tool(self, eid, path):
        """A file was sent here from Explorer's right-click Toolbox menu: open that tool with the file in it."""
        path = os.path.normpath(str(path).strip().strip('"'))
        eid, _hash, tab = str(eid).partition("#")                # "AI Upscaler#compress": that tool, on that tab
        if not os.path.isfile(path):
            messagebox.showinfo("Toolbox", "That file could not be found:\n" + path, parent=self.root)
            return False
        if not self.open_by_id(eid):
            return False
        fn = getattr(self._opened_tool, "open_file", None)
        tab_fn = getattr(self._opened_tool, "open_file_in_tab", None) if tab else None
        if tab_fn is not None:
            fn = lambda p: tab_fn(p, tab)                        # noqa: E731
        if fn is None:
            return False
        try:
            fn(path)
        except Exception:                                        # noqa: BLE001
            messagebox.showinfo("Toolbox", "That file could not be opened here.", parent=self.root)
            return False
        palette.remember_file(f"{eid}#{tab}" if tab else eid, path)
        return True

    def open_automation_with(self, action_id, params=None, name=""):
        """A tool's "Run when..." button: open the Automation Hub with a new rule that already has that step."""
        if not self.open_by_id("Automation Hub"):
            return False
        fn = getattr(self._opened_tool, "add_rule_with", None)
        if fn is None:
            return False
        fn(action_id, params or {}, name)
        return True

    def open_files_in_tool(self, eid, paths):
        """Several files sent from Explorer's right-click Toolbox menu: that tool opens once, with all of them in it."""
        paths = [os.path.normpath(str(p).strip().strip('"')) for p in paths]
        found = [p for p in dict.fromkeys(paths) if os.path.isfile(p)]
        if len(paths) == 1 or len(found) <= 1:
            return self.open_file_in_tool(eid, found[0] if found else (paths[0] if paths else ""))
        tool_id, _hash, tab = str(eid).partition("#")
        if not self.open_by_id(tool_id):
            return False
        tool = self._opened_tool
        fn = None
        if tab and getattr(tool, "open_files_in_tab", None):
            fn = lambda ps: tool.open_files_in_tab(ps, tab)       # noqa: E731
        elif getattr(tool, "open_files", None):
            fn = tool.open_files
        try:
            if fn is not None:
                fn(found)
            elif getattr(tool, "open_file", None):               # a tool that holds one file at a time: the first one
                tool.open_file(found[0])
            else:
                return False
        except Exception:                                        # noqa: BLE001
            messagebox.showinfo("Toolbox", "Those files could not be opened here.", parent=self.root)
            return False
        return True

    def ensure_context_menu(self):
        """The right-click Toolbox menu is on by default (Windows only; once switched off in Settings it stays off)."""
        if firstrun.pending():                                   # the first-run window decides (it is off until asked for)
            return "skipped"
        try:
            return winintegration.ensure_default(system.get_setting, system.set_setting)
        except Exception:                                        # noqa: BLE001 - the menu is a nicety, never a crash
            return "skipped"

    @staticmethod
    def open_in_menu_enabled():
        return bool(system.get_setting("open_in_menu", True))

    def return_to_menu(self):
        """Bring the main menu up in place of the tool on screen. The tool keeps running behind the menu, so whatever
        was open in it is still there when it is opened again. Does nothing in the Workspace view (its windows
        stay as they are) or when no tool is open. Returns True when the menu was brought up."""
        tool, entry = self.tool, self.current_entry
        if self.layout == "workspace" or tool is None or entry is None:
            return False
        eid = entry_id(entry)
        if not getattr(tool, "keep_alive", False):
            tool.keep_alive = True
            self.kept[eid] = tool
        try:
            tool.go_back()
        except tk.TclError:
            return False
        return True

    def show_window(self, to_menu=False):
        """Bring the window back. `to_menu`: when it was hidden (tray) or minimised and the setting 'Always open in
        the main menu' is on, land in the main menu instead of in the tool that was open."""
        was_hidden = self.root.state() in ("withdrawn", "iconic")
        self.stop_page_watch()
        self._idle_tray = False
        self.tray.hide()
        self.root.deiconify()
        if to_menu and was_hidden and self.open_in_menu_enabled():
            self.return_to_menu()
        self.window_keeper.apply_zoom()
        self.root.lift()
        try:
            self.root.focus_force()
        except tk.TclError:
            pass
        if self.pending_update is not None:
            info, self.pending_update = self.pending_update, None
            self.show_update(info)

    def poll_requests(self):
        """Handle update results and 'open' / 'quit' asked for by the tray icon or a second copy."""
        while True:
            try:
                item = update.results.get_nowait()
            except queue.Empty:
                break
            self.on_update_result(*item)
        while True:
            try:
                kind, data = killswitch.results.get_nowait()
            except queue.Empty:
                break
            if kind == "ok":                # a failed check changes nothing: the last known state stays
                self.apply_killswitch(data)
        while True:
            try:
                req = system.requests.get_nowait()
            except queue.Empty:
                break
            if req == "quit":
                self.quit()
                return
            if req == "show":
                self.show_window(to_menu=True)
            elif req == "restart:admin":
                self.restart_app(admin=True)
                return
            elif req == "quick":
                try:
                    self.quick_bar()
                except Exception:                                    # noqa: BLE001 - the tray must keep working
                    log_error("quick launcher")
            elif isinstance(req, str) and req.startswith("openlock:"):
                self.show_window()
                self.open_locked_file(req[9:])
            elif isinstance(req, str) and req.startswith("openfiles:"):
                eid, _bar, stash = req[10:].partition("|")
                self.show_window()
                from toolbox_app import toolfiles
                self.open_files_in_tool(eid, toolfiles.unstash(stash))
            elif isinstance(req, str) and req.startswith("openfile:"):
                eid, _bar, path = req[9:].partition("|")
                self.show_window()
                self.open_file_in_tool(eid, path)
            elif isinstance(req, str) and req.startswith("open:"):
                self.show_window()
                self.open_by_id(req[5:])
            elif req == "jobs:open":
                self.show_window()
                self.open_jobs()
            elif req == "page:changed":
                self.page_changed()
            elif req in ("dl:mp4", "dl:mp3"):
                self.start_page_download(req[3:])
            elif req == "dl:done":
                self.page_download_done()
            elif req == "ext:dl":
                self.run_ext_downloads()
            elif isinstance(req, str) and req.startswith("game:ended:"):
                self.game_ended(req[11:])
            elif isinstance(req, str) and req.startswith("game:"):
                try:
                    self.game_action(req[5:])
                except Exception:                                    # noqa: BLE001 - the tray must keep working
                    log_error()
        self.root.after(250, self.poll_requests)

    # ---------- theme ----------
    @property
    def pal(self):
        return build_palette(self.mode, self.scheme, self.live_accent() or None, self.scheme_color, self.active_text_color())

    def active_text_color(self):
        """The text colour the person picked (Settings > Appearance; found with the title letters), '' for the theme's own."""
        tc = getattr(self, "text_color", "")
        return tc if tc and system.get_setting("secret_title_colours", False) else ""

    RGB_TICK_MS = 70

    def live_accent(self):
        """The accent colour in use right now: the chosen one, or in RGB mode the current colour of the rainbow."""
        if rgbmode.is_rgb(self.accent):
            if access.reduce_motion():                  # reduced animations: the rainbow stands still
                return rgbmode.accent_color(0)
            if not getattr(self, "_rgb_accent", ""):
                self._rgb_accent = rgbmode.accent_color(time.time())
            return self._rgb_accent
        return self.accent

    def rgb_sync(self):
        """Start or stop the smooth colour change so that it matches the accent setting."""
        job = getattr(self, "_rgb_job", None)
        if rgbmode.is_rgb(self.accent) and not access.reduce_motion():
            self._rgb_accent = rgbmode.accent_color(time.time())
            if job is None:
                self._rgb_job = self.root.after(self.RGB_TICK_MS, self._rgb_tick)
        else:
            self._rgb_accent = ""
            if job is not None:
                try:
                    self.root.after_cancel(job)
                except tk.TclError:
                    pass
                self._rgb_job = None

    def _rgb_tick(self):
        self._rgb_job = None
        if not rgbmode.is_rgb(self.accent) or access.reduce_motion():
            return
        try:
            shown = bool(self.root.winfo_viewable()) and self.root.state() not in ("iconic", "withdrawn")
            if shown:                                   # nothing to repaint while the window is hidden or minimised
                colour = rgbmode.accent_color(time.time())
                if colour != getattr(self, "_rgb_accent", ""):
                    self._rgb_accent = colour
                    self.repaint_accent()
            self._rgb_job = self.root.after(self.RGB_TICK_MS if shown else 500, self._rgb_tick)
        except tk.TclError:
            pass

    def repaint_accent(self):
        """Only the accent colour is painted again (no new menu, no pictures): cheap enough for RGB mode."""
        pal = self.pal
        theme.configure_accent_ttk(self.style, pal)
        theme.refresh_accent(self.root, pal)
        if self.workspace_view is not None and self.workspace_view.winfo_ismapped():
            self.workspace_view.restyle(pal)

    # ---------- sizes: menu size (tiles / icons) and text size (all text) ----------
    MENU_SCALE = (0.5, 2.5)
    TEXT_SCALE = (0.7, 1.8)

    @property
    def menu_scale(self):
        v = self.custom.get("menu_scale", 1.0)
        return min(max(float(v), self.MENU_SCALE[0]), self.MENU_SCALE[1]) if isinstance(v, (int, float)) else 1.0

    @property
    def text_scale(self):
        v = self.custom.get("text_scale", 1.0)
        return min(max(float(v), self.TEXT_SCALE[0]), self.TEXT_SCALE[1]) if isinstance(v, (int, float)) else 1.0

    def set_sizes(self, menu=None, text=None):
        """Change the menu size and/or text size (1.0 = normal), save it and repaint."""
        changed_text = False
        if menu is not None:
            self.custom["menu_scale"] = round(min(max(menu, self.MENU_SCALE[0]), self.MENU_SCALE[1]), 2)
        if text is not None:
            value = round(min(max(text, self.TEXT_SCALE[0]), self.TEXT_SCALE[1]), 2)
            changed_text = value != self.text_scale
            self.custom["text_scale"] = value
        self._save_custom()
        if changed_text:
            self.apply_text_size()
        self.refresh_grid()
        for cb in list(self.size_listeners):
            try:
                cb()
            except tk.TclError:
                self.size_listeners.remove(cb)

    def apply_text_size(self):
        theme.set_text_scale(self.text_scale * access.text_boost())
        theme.apply_named_fonts(self.root)
        self.apply_theme()
        if self.tool is not None and hasattr(self.tool, "apply_theme_extras"):
            self.tool.apply_theme_extras(self.pal)
        self.apply_workspace_theme()

    def zoom_menu(self, steps):
        """Ctrl + mouse wheel (or Ctrl + / -) on the home screen: bigger or smaller tiles."""
        if self.tool is not None or self.layout == "workspace":
            return
        self.set_sizes(menu=round(self.menu_scale + 0.1 * steps, 2))

    def apply_theme(self, widget=None):
        configure_ttk(self.style, self.root, self.pal)
        self.root.configure(bg=self.pal["bg"])
        apply_theme_tree(widget or self.root, self.pal)
        if widget is None and self.workspace_view is not None:
            try:
                self.workspace_view.restyle(self.pal)           # the desktop paints its own windows, dock and tabs
            except tk.TclError:
                pass

    def set_look(self, mode=None, scheme=None, accent=None, scheme_color=None, save=True, text=None):
        """Change dark mode / colour scheme / accent colour (None = leave as it is) and repaint.
        scheme "Custom" uses `scheme_color`, any colour. save=False is for the automatic changes (time of day, season):
        the look the person chose stays what is saved."""
        if mode is not None:
            self.mode = mode
        if scheme is not None:
            self.scheme = scheme
        if scheme_color is not None:
            self.scheme_color = scheme_color
        if accent is not None:
            self.accent = accent
        if text is not None:
            self.text_color = text if valid_color(text) else ""
        if save:
            save_config({"theme": self.mode, "scheme": self.scheme, "accent": self.accent,
                         "scheme_color": self.scheme_color, "text_color": self.text_color})
        self.ach.event("client")
        self.rgb_sync()
        self.apply_theme()
        if self.tool is not None and hasattr(self.tool, "apply_theme_extras"):
            self.tool.apply_theme_extras(self.pal)
        self.apply_workspace_theme()
        self.refresh_grid()

    # ---------- automatic look: light/dark by itself, a colour scheme per season, snow, theme files ----------
    AUTO_LOOK_MS = 60_000

    def look_settings(self):
        cfg = load_config()
        return {"auto_mode": cfg.get("auto_mode") if cfg.get("auto_mode") in themes.AUTO_MODES else "off",
                "auto_light_from": str(cfg.get("auto_light_from") or themes.DEFAULT_LIGHT_FROM),
                "auto_dark_from": str(cfg.get("auto_dark_from") or themes.DEFAULT_DARK_FROM),
                "season_themes": cfg.get("season_themes") is True,
                "season_schemes": themes.season_schemes(cfg.get("season_schemes")),
                "snow": self.snow_mode}

    def set_look_setting(self, **changes):
        """Save one or more of the automatic-look settings and apply them now."""
        allowed = {"auto_mode", "auto_light_from", "auto_dark_from", "season_themes", "season_schemes", "snow"}
        changes = {k: v for k, v in changes.items() if k in allowed}
        if changes.get("auto_mode", "off") not in themes.AUTO_MODES:
            changes.pop("auto_mode")
        if "snow" in changes:
            if changes["snow"] not in themes.SNOW_MODES:
                changes.pop("snow")
            else:
                self.snow_mode = changes["snow"]
        if not changes:
            return
        save_config(changes)
        if "snow" in changes:
            self.refresh_grid()
        self.auto_look(restore=True)

    def snow_active(self):
        return themes.snow_active(getattr(self, "snow_mode", "december"))

    def auto_look(self, now=None, restore=False):
        """Apply light/dark by the clock or Windows, and the colour scheme of this season, when those are switched on.
        Nothing automatic is saved: what the person picked in Settings stays what is stored. Returns True when the look
        changed. restore=True also puts the saved look back when an automatic setting was just switched off."""
        s = self.look_settings()
        now = now or datetime.now()
        want_mode = themes.auto_mode(s["auto_mode"], now, s["auto_light_from"], s["auto_dark_from"])
        want_scheme = themes.scheme_for_day(s["season_themes"], s["season_schemes"], now.date())
        cfg = load_config() if restore else {}
        if restore:
            if want_mode is None and cfg.get("theme") in PALETTES:
                want_mode = cfg["theme"]
            if want_scheme is None and (cfg.get("scheme") in SCHEMES or cfg.get("scheme") == "Custom"):
                want_scheme = cfg["scheme"]
        mode = want_mode if want_mode and want_mode != self.mode else None
        scheme = want_scheme if want_scheme and want_scheme != self.scheme else None
        if mode is None and scheme is None:
            return False
        self.set_look(mode=mode, scheme=scheme, save=False)
        return True

    def auto_look_loop(self):
        try:
            self.auto_look()
        except Exception:                                     # noqa: BLE001 - never let a timer stop the menu
            log_error()
        self.root.after(self.AUTO_LOOK_MS, self.auto_look_loop)

    def export_theme(self, path, name=None):
        accent = self.accent if valid_color(self.accent) else ""            # (RGB mode is no fixed colour)
        look = themes.export_look(name or self.scheme, self.mode, self.scheme, accent, self.scheme_color)
        themes.save_look(path, look)
        return look

    def import_theme(self, path):
        """Read a .toolboxtheme file and use it. Raises ValueError (a sentence for the person) when it isn't one."""
        look = themes.read_look(path)
        self.set_look(mode=look["mode"], scheme=look["scheme"], accent=look["accent"], scheme_color=look["scheme_color"])
        return look

    # ---------- customization data ----------
    def _save_custom(self):
        self._clean_places()
        save_config({"menu": self.custom})

    def _clean_places(self):
        """Forget the spots of folders, widgets and tools that no longer exist."""
        if not isinstance(self.custom.get("place"), dict):
            return
        valid = {entry_id(e) for e in TOOLS} | {entry_id(e) for e in expand_tab_entries(TOOLS)}
        valid |= {ml.FOLDER + f["id"] for f in ml.folders(self.custom)}
        valid |= {ml.WIDGET + w["id"] for w in ml.widgets(self.custom)}
        ml.clean_places(self.custom, valid)

    def label_for(self, entry):
        return self.custom["names"].get(entry_id(entry)) or i18n.tr(entry.get("short", entry["name"]))

    def title_for(self, entry):
        return self.custom["names"].get(entry_id(entry)) or i18n.tr(entry["name"])

    def language_changed(self):
        """The language was switched in Settings: redraw what is on screen in the new language."""
        i18n.retranslate(self.root)
        try:
            if getattr(self, "tool", None) is None:
                self.show_menu()
        except tk.TclError:
            pass

    def tool_icon(self, entry, size=ICON_PX):
        eid = entry_id(entry)
        if entry.get("folder"):
            return self._folder_icon(entry, size)
        path = self.custom["icons"].get(eid)
        key = (eid, path, size)
        if key not in self._icons:
            self._icons[key] = make_tool_icon(entry, path, size)
        return self._icons[key]

    # ---------- layout (grid / list) and order ----------
    LAYOUTS = ("grid", "list", "workspace")

    @property
    def layout(self):
        value = self.custom.get("layout")
        return value if value in ("list", "workspace") else "grid"

    def next_layout(self):
        return self.LAYOUTS[(self.LAYOUTS.index(self.layout) + 1) % len(self.LAYOUTS)]

    def toggle_layout(self):
        """Grid -> list -> workspace -> grid, always with the same fade."""
        self.set_layout(self.next_layout())

    def set_layout(self, new, animate=True):
        if new not in self.LAYOUTS:
            return
        self.ach.view_style(new)

        def change():
            prev = self.layout
            self.custom["layout"] = new
            self._tabs_for_layout(prev, new)
            self._save_custom()
            self.update_layout_button()
            self.apply_layout_controls()
            if self.grid_widget is None:
                return
            if prev == "workspace" and new != "workspace" and self.workspace_view is not None:
                try:                                         # the menu takes the 1st workspace's wallpaper; the workspaces keep theirs
                    self.workspace_view.save_now()
                    self.workspace_view.sync_menu_background()
                    self._save_custom()
                except tk.TclError:
                    pass
            if "workspace" in (prev, new) and prev != new:
                self._swap_body()
            else:
                self.grid_widget.canvas.yview_moveto(0)
                self.refresh_grid()

        target = self.body_area if self.body_area is not None and self.grid_widget is not None else None
        if target is None or not animate:
            change()
        else:                                                # the old look fades out, the new one fades in
            fx.fade_change(target, change, bg=self.pal["bg"])

    def _tabs_for_layout(self, prev, new):
        """Workspace mode wants every tab as its own tool (so the same tool can be open twice, tab by tab). It switches
        that setting on by itself - and off again when you leave, unless you had switched it on yourself."""
        changed = False
        if new == "workspace" and prev != "workspace":
            if not self.tabs_separate():
                system.set_setting("tabs_separate", True)
                self.custom["tabs_auto"] = True
                changed = True
        elif prev == "workspace" and new != "workspace":
            if self.custom.pop("tabs_auto", False):
                system.set_setting("tabs_separate", False)
                changed = True
        if changed:
            self._save_custom()
            sw = getattr(getattr(self, "_settings", None), "tabs_switch", None)
            setter = getattr(getattr(self, "_settings", None), "_set_switch", None)
            if sw is not None and setter is not None:
                try:
                    setter(sw, self.tabs_separate())
                except tk.TclError:
                    pass
            shown = {entry_id(e) for e in self.tool_entries()}
            for eid in [k for k in self.kept if k not in shown and self.kept[k] is not self.tool]:
                self.drop_kept(eid, ask=True)

    def tabs_set_by_user(self):
        """The person switched 'Show tabs as separate tools' themselves: workspace mode no longer owns that setting."""
        if self.custom.pop("tabs_auto", None) is not None:
            self._save_custom()

    # ---------- the body of the menu screen: the tile grid / list, or the workspace desktop ----------
    def _build_body(self):
        if self.layout == "workspace":
            if self.workspace_view is None or not self.workspace_view.winfo_exists():
                self.workspace_view = workspace.WorkspaceView(self.root, self)
            view = self.workspace_view
            view.place(in_=self.body_area, x=0, y=0, relwidth=1, relheight=1)
            view.lift()
            self.grid_widget = view
            self._pack_taskbar(True)             # the tabs and the dock need the view to exist
            self.apply_theme()
        else:
            self.grid_widget = ToolGrid(self.body_area, self)
            self.grid_widget.pack(fill="both", expand=True)

    def _swap_body(self):
        old = self.grid_widget
        if old is not None and old is self.workspace_view:
            old.save_now()
            old.place_forget()
        elif old is not None:
            old.destroy()
        self.grid_widget = None
        self._build_body()

    # ---------- the search bar: shown or hidden, and where it sits ----------
    @property
    def search_visible(self):
        return self.custom.get("search_visible", True) is not False

    @property
    def search_anchor(self):
        from toolbox_app.menu import SEARCH_ANCHORS
        a = self.custom.get("search_anchor")
        return a if a in SEARCH_ANCHORS else "b"

    def set_search_anchor(self, anchor):
        """Where the search bar sits in the grid view (saved). The menu moves the bar itself."""
        from toolbox_app.menu import SEARCH_ANCHORS
        if anchor in SEARCH_ANCHORS and anchor != self.custom.get("search_anchor"):
            self.custom["search_anchor"] = anchor
            self._save_custom()

    @property
    def plus_anchor(self):
        return self.custom.get("plus_anchor")

    def plus_free(self):
        """The + button broke free (a secret): it can be carried to any anchor."""
        return bool(system.get_setting("secret_plus_free", False))

    def set_plus_anchor(self, anchor):
        from toolbox_app.menu import SEARCH_ANCHORS
        if anchor in SEARCH_ANCHORS and anchor != self.custom.get("plus_anchor"):
            self.custom["plus_anchor"] = anchor
            self._save_custom()

    def toggle_search(self, on=None):
        """Hide or show the search bar (and its rainbow) in both the grid and the list view."""
        want = (not self.search_visible) if on is None else bool(on)
        if want == self.search_visible:
            return

        def change():
            self.custom["search_visible"] = want
            self._save_custom()
            self.update_search_button()
            if not want and self.query:
                self.query = ""
            if self.grid_widget is not None:
                if not want:
                    self.grid_widget.clear_search()
                self.grid_widget.redraw()
            sw = getattr(getattr(self, "_settings", None), "search_sw", None)
            if sw is not None:
                try:
                    sw.on, sw._pos = want, 1.0 if want else 0.0
                    sw.draw()
                except tk.TclError:
                    pass

        if self.grid_widget is None:
            change()
        else:
            fx.fade_change(self.grid_widget.canvas, change, bg=self.pal["bg"])

    def update_search_button(self):
        btn = getattr(self, "_search_button", None)
        if btn is not None:
            btn.config(text="\U0001F50D  Show search" if not self.search_visible else "\U0001F50D  Hide search")

    def update_layout_button(self):
        nxt = self.next_layout()
        text = {"grid": "\u25A6  Android view", "list": "\u2630  List view", "workspace": "\U0001F5D4  Workspace"}[nxt]
        short = {"grid": "\u25A6  Android"}.get(nxt, text)          # (the slim bar of the workspace mode has little room)
        for name in ("_layout_button", "_tb_layout"):
            btn = getattr(self, name, None)
            if btn is not None:
                try:
                    btn.config(text=short if name == "_tb_layout" else text)
                except tk.TclError:                  # that menu / bar has been rebuilt since
                    setattr(self, name, None)

    def _build_taskbar(self):
        """Workspace mode folds the header into one slim bar along the bottom: title, view button, workspace tabs, the
        window dock, then the clock and the buttons - so the tools get the room the header used to take."""
        tb = tk.Frame(self.container)
        self.taskbar = tb
        left = tk.Frame(tb)
        title = tk.Frame(left)
        title.pack(side="left", padx=(8, 6))
        self.title_bar_small = TitleBar(title, self.secrets, sizes=(11, 9))
        self.title_bar_small.pack(side="left")
        self._tb_version = tk.Label(title, text=f"v{VERSION}", font=("Segoe UI", 8), fg="#666666")
        self._tb_version.pack(side="left", padx=(4, 0), pady=(3, 0))
        self._tb_version.bind("<Triple-Button-1>", lambda e: self.open_testers())
        self._tb_layout = tk.Button(left, text="", font=("Segoe UI", 9), padx=8, pady=1, command=self.toggle_layout)
        self._tb_layout.pack(side="left", padx=(0, 6))
        right = tk.Frame(tb)
        self._tb_gear = tk.Button(right, text="\u2699", font=("Segoe UI Symbol", 11), padx=6, pady=0,
                                  command=self.open_settings)
        self._tb_gear.pack(side="right", padx=(0, 6))
        self._tb_feedback = tk.Button(right, text="\U0001F4AC  Feedback", font=("Segoe UI", 9), padx=6, pady=1,
                                      command=self.open_feedback)
        self._tb_feedback.pack(side="right", padx=(0, 6))
        self._tb_tutorial = tk.Button(right, text="\U0001F6E0  Build a tool", font=("Segoe UI", 9), padx=6, pady=1,
                                      command=self.open_tutorial)
        self._tb_tutorial.pack(side="right", padx=(0, 6))
        self._tb_import = tk.Button(right, text="\U0001F4E5  Import new tools", font=("Segoe UI", 9), padx=6, pady=1,
                                    command=self.open_import_panel)
        self._tb_jobs = tk.Button(right, text="\u23F3", font=("Segoe UI Symbol", 10), padx=6, pady=0, command=self.open_jobs)   # icon only: the slim bar is tight
        # (shown only while jobs are running, see update_jobs_button: the slim bar has no room to spare)
        self.tb_clock_box = ClockBox(right, on_click=self.open_stopwatch, compact=True)
        self.tb_clock_box.repack(side="right", padx=(0, 8))
        self._tb_left, self._tb_right = left, right
        self.update_import_button()
        self.update_layout_button()

    def _pack_taskbar(self, on):
        tb = getattr(self, "taskbar", None)
        if tb is None:
            return
        if not on:
            tb.pack_forget()
            return
        for w in tb.winfo_children():
            w.pack_forget()
        self._tb_right.pack(side="right")
        self._tb_left.pack(side="left")
        view = self.workspace_view
        if view is not None and view.winfo_exists():
            tabs, dock = view.attach_bars(tb)
            tabs.pack(side="left")
            dock.pack(side="left", fill="x", expand=True)
        tb.pack(side="bottom", fill="x", before=self.body_area)

    def apply_layout_controls(self):
        """The buttons under the title: workspace mode only keeps the one that changes the view."""
        ws = self.layout == "workspace"
        for row in getattr(self, "_header_rows", ()):
            row.pack_forget()
        if not ws:
            self._pack_taskbar(False)
            bar, controls, hint = self._header_rows
            bar.pack(fill="x", padx=16, pady=(12, 0), before=self.body_area)
            controls.pack(fill="x", padx=16, pady=(8, 0), before=self.body_area)
            hint.pack(fill="x", padx=18, pady=(8, 0), before=self.body_area)
        for name in ("_bg_button", "_fav_button", "_layout_button", "_search_button", "_reorder_button", "_hidden_button"):
            btn = getattr(self, name, None)
            if btn is not None:
                btn.pack_forget()
        if not ws:
            self._bg_button.pack(side="left", padx=(0, 8))
        self._layout_button.pack(side="left", padx=(0, 8))
        if not ws:
            self._search_button.pack(side="left", padx=(0, 8))
            if self.classic_view():
                self._reorder_button.pack(side="left", padx=(0, 8))
        self.update_fav_button()
        self.update_hidden_button()
        hint = getattr(self, "_hint_label", None)
        if hint is not None:
            hint.config(text=CLASSIC_HINT if self.classic_view() else HINT)
        if ws:
            self._pack_taskbar(True)

    def ordered_tools(self):
        """All tools in the user's own order (new tools that aren't in it yet go at the end).
        18+ tools are left out while "Show 18+ tools" is off in Settings."""
        order = self.custom.get("order")
        order = order if isinstance(order, list) else []
        rank = {eid: n for n, eid in enumerate(order)}
        entries = self.tool_entries()
        tools = [(n, e) for n, e in enumerate(entries) if self.adult_allowed(e)]
        # a tab shown as a tool sits where its tool was, unless it has been moved on its own
        def key(item):
            n, e = item
            eid, parent = entry_id(e), entry_parent(e)
            return (rank.get(eid, rank.get(parent, len(rank) + n)), n)
        return [e for _n, e in sorted(tools, key=key)]

    # ---------- 18+ tools and hidden tools ----------
    @staticmethod
    def adult_enabled():
        return bool(system.get_setting("adult_content", False))

    @staticmethod
    def combine_enabled():
        """'Combine the Game launcher and EmuTool' (Settings > Content): EmuTool and RetroAchievements become tabs of the
        Game launcher and EmuTool has no tile of its own."""
        return bool(system.get_setting(COMBINE_KEY, False))

    @staticmethod
    def capture_merged():
        """'Put the Video trimmer into the Capture Tool' (Settings > Content): the Video trimmer is a tab of the Capture
        Tool and has no tile of its own."""
        return bool(system.get_setting(CAPTURE_MERGE_KEY, False))

    @staticmethod
    def webcam_always():
        """'Always show Webcam Filters' (Settings > Content): the tool stays in the menu even when no camera was found."""
        return bool(system.get_setting(WEBCAM_ALWAYS_KEY, False))

    def webcam_wanted(self):
        return self.webcam_always() or self.webcam_found is not False

    def start_webcam_check(self, lister=None):
        """When Toolbox starts: look (in the background, no camera is opened) for connected webcams. With none, the Webcam Filters
        tile is taken out of the menu. A switch in Settings > Content puts it back if the detection was wrong."""
        if self.webcam_always() or safemode.active():
            return None

        box = {}

        def work():
            try:
                from toolbox_app import camera_engine
                box["found"] = bool(camera_engine.list_cameras() if lister is None else lister())
            except Exception:                                    # noqa: BLE001 - could not look (no ffmpeg, not Windows...): the tool stays
                box["found"] = None
            box["done"] = True

        def poll():                                              # the answer is taken over here, in the window's own thread
            if not box.get("done"):
                self.root.after(200, poll)
                return
            self.webcam_checked(box["found"])
        t = threading.Thread(target=work, daemon=True)
        t.start()
        self.root.after(200, poll)
        return t

    def webcam_checked(self, found):
        before = self.webcam_wanted()
        self.webcam_found = found
        if self.webcam_wanted() != before:
            self._after_hide_change()

    def webcam_always_changed(self):
        """The 'Always show Webcam Filters' switch was changed: the tile comes or goes at once (a new look is taken when it is off)."""
        if not self.webcam_always() and self.webcam_found is None:
            self.start_webcam_check()
        self._after_hide_change()

    def adult_allowed(self, entry):
        if entry_parent(entry) == WEBCAM_ID and not self.webcam_wanted():
            return False                                         # no webcam is plugged in
        if self.combine_enabled() and entry_parent(entry) == "EmuTool":
            return False                                         # it lives inside the Game launcher now
        eid = entry_id(entry)
        if eid == VIDEO_TRIMMER_ID and self.capture_merged():
            return False                                         # it lives inside the Capture Tool now
        if eid == CAPTURE_ID + killswitch.TAB_SEP + "trim" and not self.capture_merged():
            return False                                         # the Capture Tool has no trim tab unless they are merged
        if entry.get("secret") and not system.get_setting(entry["secret"], False):
            return False                                         # a hidden tool that its code hasn't opened yet
        return self.adult_enabled() or not entry.get("adult")

    def is_hidden(self, entry):
        return entry_id(entry) in self.custom["hidden"] or entry_parent(entry) in self.custom["hidden"]

    def hidden_tools(self):
        return [e for e in self.ordered_tools() if self.is_hidden(e)]

    def hide_entry(self, entry):
        if entry_id(entry) not in self.custom["hidden"]:
            self.custom["hidden"].append(entry_id(entry))
        self._after_hide_change()

    def unhide_entry(self, entry):
        if entry_id(entry) in self.custom["hidden"]:
            self.custom["hidden"].remove(entry_id(entry))
        self._after_hide_change()

    def unhide_all(self):
        self.custom["hidden"] = []
        self._after_hide_change()

    def _after_hide_change(self):
        if not any(self.is_favorite(e) for e in self.visible_pool()):
            self.fav_only = False
            self.custom["fav_only"] = False
        self._save_custom()
        self.update_fav_button()
        self.update_hidden_button()
        self.refresh_grid(animate=True)

    def content_changed(self):
        """The 'Show 18+ tools' setting was switched: update the menu (and drop a favorites-only view that is now empty)."""
        self._after_hide_change()

    def combine_changed(self):
        """'Combine the Game launcher and EmuTool' was switched: a Game launcher or EmuTool left running in the background
        has the old layout, so it is closed (it asks first when there is unsaved work); the menu is redrawn without
        or with the EmuTool tiles. A Game launcher that is open right now picks the change up the next time it opens."""
        for eid in [k for k in self.kept if k.split(killswitch.TAB_SEP)[0] in ("EmuTool", GAME_LAUNCHER_ID)
                    and self.kept[k] is not self.tool]:
            self.drop_kept(eid, ask=True)
        self._after_hide_change()

    def capture_merge_changed(self):
        """'Put the Video trimmer into the Capture Tool' was switched: a Capture Tool or Video trimmer left running in
        the background has the old layout, so it is closed (it asks first when there is unsaved work); the menu is
        redrawn with or without the Video trimmer tile."""
        for eid in [k for k in self.kept if k.split(killswitch.TAB_SEP)[0] in (CAPTURE_ID, VIDEO_TRIMMER_ID)
                    and self.kept[k] is not self.tool]:
            self.drop_kept(eid, ask=True)
        self._after_hide_change()

    def tabs_setting_changed(self):
        """'Show tabs as separate tools' was switched: tools running in the background under the other layout
        are closed (they would have no tile any more), then the menu is redrawn."""
        shown = {entry_id(e) for e in self.tool_entries()}
        for eid in [k for k in self.kept if k not in shown and self.kept[k] is not self.tool]:
            self.drop_kept(eid, ask=True)
        self._after_hide_change()

    def unhide_menu(self):
        """The 'hidden apps' button: pick one to bring back, or all of them."""
        hidden = self.hidden_tools()
        if not hidden:
            return
        m = themed_menu(self.root, self.pal)
        for e in hidden:
            m.add_command(label=f"Unhide  {self.label_for(e)}", command=lambda e=e: self.unhide_entry(e))
        if len(hidden) > 1:
            m.add_separator()
            m.add_command(label="Unhide all", command=self.unhide_all)
        b = self._hidden_button
        popup(m, b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def update_hidden_button(self):
        """The 'unhide' button only exists while at least one app is hidden."""
        btn = getattr(self, "_hidden_button", None)
        if btn is None:
            return
        n = len(self.hidden_tools())
        if n and self.layout != "workspace" and self.classic_view():
            btn.config(text=f"\U0001F441  Hidden apps ({n}) ▾")
            if not btn.winfo_ismapped():
                btn.pack(side="left", padx=(0, 8))
        else:
            btn.pack_forget()

    def set_order(self, ids):
        self.custom["order"] = list(ids)
        self._save_custom()
        self.refresh_grid(animate=True)

    def reset_order(self):
        self.custom.pop("order", None)
        self._save_custom()
        self.refresh_grid(animate=True)

    def open_reorder(self):
        win = getattr(self, "_reorder", None)
        if win is not None and win.dlg.winfo_exists():
            win.dlg.lift()
            return
        self._reorder = ReorderDialog(self)

    # ---------- Android view: folders, widgets, the "+" button and the App screen ----------
    @staticmethod
    def classic_view():
        """Settings > Content > 'Classic view': no widgets, no folders, the Reorder and hidden-apps buttons are back."""
        return bool(system.get_setting(CLASSIC_KEY, False))

    def android_active(self):
        """Free placement with empty cells (and widgets): the Android view, unless something is being searched for or only
        the favorites are shown (then the matching tools simply fill the grid)."""
        return self.layout == "grid" and not self.classic_view() and not self.query and not self.fav_only

    def plus_visible(self):
        return self.layout in ("grid", "list") and not self.classic_view()

    def classic_changed(self):
        """'Classic view' was switched: the menu is rebuilt (header buttons, widgets, folders), open panels are closed."""
        self.close_panels()
        if self.grid_widget is not None:
            self.apply_layout_controls()
            self.update_hidden_button()
            self.refresh_grid()

    def close_panels(self):
        for win in list(self._panels):
            try:
                if isinstance(win, menupanels.FolderWindow):
                    win.close(animate=False)
                else:
                    win.close()
            except tk.TclError:
                pass
        self._panels = []

    def folder_entry(self, f):
        kids = self.folder_children(f["id"])
        n = len(kids)
        return {"id": ml.FOLDER + f["id"], "name": f["name"], "short": f["name"], "folder": f["id"], "icon": "folder",
                "colors": ml.folder_colors(f.get("color")), "keywords": f["name"],
                "desc": f"A folder with {n} app{'s' if n != 1 else ''}. Click to open it, drag an app onto it to add it."}

    def widget_entry(self, w):
        title, _size, desc = ml.WIDGET_KINDS[w["kind"]]
        return {"id": ml.WIDGET + w["id"], "name": title, "short": title, "widget": w["kind"], "wid": w["id"], "size": w.get("size"), "desc": desc,
                "icon": "widget", "colors": ("#64748b", "#334155")}

    def folder_children(self, fid):
        """The tools of a folder that may be shown (not hidden, not switched off in Settings), in the folder's order."""
        f = ml.folder_by_id(self.custom, fid)
        if f is None:
            return []
        by_key = {entry_id(e): e for e in self.visible_pool()}
        return [by_key[k] for k in f["keys"] if k in by_key]

    def menu_entries(self):
        """What the menu draws: the tools, with the folders in place of the tools inside them and (Android view) the
        widgets. Searching, 'favorites only', the Workspace view and the classic view show the plain list of tools."""
        tools = self.visible_tools()
        if self.classic_view() or self.layout == "workspace" or self.query or self.fav_only:
            return tools
        flds = ml.folders(self.custom)
        out, done = [], set()
        member = {k: f for f in flds for k in f["keys"]}
        listing = self.layout == "list"
        for e in tools:
            f = member.get(entry_id(e))
            if f is None:
                out.append(e)
            elif f["id"] not in done:
                done.add(f["id"])
                out.append(self.folder_entry(f))
                if listing and f["open"]:
                    out.extend(dict(k, _indent=1) for k in self.folder_children(f["id"]))
        if not listing:
            out.extend(self.widget_entry(w) for w in ml.widgets(self.custom))
        return out

    def _folder_icon(self, entry, size):
        f = ml.folder_by_id(self.custom, entry["folder"])
        path = (f or {}).get("icon") or ""
        kids = [(e, self.custom["icons"].get(entry_id(e))) for e in self.folder_children(entry["folder"])][:9]
        key = (entry_id(entry), path, size, tuple(entry["colors"]), tuple((entry_id(e), p) for e, p in kids))
        if key not in self._icons:
            icon = None
            if path and os.path.isfile(path):
                icon = make_tool_icon(entry, path, size)
            if icon is None:
                try:
                    from PIL import ImageTk
                    icon = ImageTk.PhotoImage(render_folder_icon(kids, size, entry["colors"]))
                except Exception:                                  # noqa: BLE001 - the tile shows a letter instead
                    icon = None
            self._icons[key] = icon
        return self._icons[key]

    def default_folder_name(self):
        taken = {f["name"] for f in ml.folders(self.custom)}
        name, n = ml.DEFAULT_FOLDER_NAME, 1
        while name in taken:
            n += 1
            name = f"{ml.DEFAULT_FOLDER_NAME} {n}"
        return name

    def android_drop(self, key, target):
        """A tile was dropped in the Android view: ('cell', row, col) moves it there, ('swap', other) trades places,
        ('merge', other) makes a folder of the two (or adds the tile to the folder it was dropped on)."""
        grid = self.grid_widget
        if grid is None:
            return
        resolved = grid.resolved_places()
        ml.freeze(self.custom, resolved)                     # the first move pins everything, so nothing else jumps
        kind = target[0]
        if kind == "cell":
            ml.move(self.custom, key, target[1], target[2])
        elif kind == "swap":
            ml.swap(self.custom, key, target[1], resolved)
        elif kind == "merge":
            other = target[1]
            if ml.is_folder_key(other):
                ml.add_to_folder(self.custom, ml.folder_id(other), key)
            else:
                ml.make_folder(self.custom, key, other, self.default_folder_name())
        self._save_custom()
        self.refresh_grid(animate=True)

    # -- folders
    def open_folder(self, fid, origin=None):
        for win in list(self._panels):
            if isinstance(win, menupanels.FolderWindow) and win.fid == fid:
                try:
                    win.lift()
                    return
                except tk.TclError:
                    self._panels.remove(win)
        if ml.folder_by_id(self.custom, fid) is None or self.grid_widget is None:
            return
        self._panel_watch()
        for win in list(self._panels):                     # one folder open at a time: the others shrink back
            if isinstance(win, menupanels.FolderWindow):
                win.close()
        self._panels.append(menupanels.FolderWindow(self, fid, origin=origin))

    def _panel_watch(self):
        """An opened folder is part of the menu: a click anywhere else, or Escape, shrinks it back into its tile."""
        if getattr(self, "_panel_watching", False):
            return
        self._panel_watching = True
        self.root.bind_all("<ButtonPress-1>", self._panel_click, add="+")
        self.root.bind_all("<Escape>", self._panel_escape, add="+")

    def folder_panels(self):
        out = []
        for win in list(self._panels):
            try:
                if isinstance(win, menupanels.FolderWindow) and win.winfo_exists() and not win.closing:
                    out.append(win)
            except tk.TclError:
                pass
        return out

    def _panel_click(self, event):
        wins = self.folder_panels()
        if not wins:
            return
        w = event.widget
        try:
            if not isinstance(w, tk.Misc) or w.winfo_toplevel() is not self.root:
                return                                     # a menu, a dialog or another window: not a click on the menu
        except tk.TclError:
            return
        for win in wins:
            if not win.fresh and not win.contains(w):
                win.close()

    def _panel_escape(self, event=None):
        wins = self.folder_panels()
        if not wins:
            return
        try:
            if event is not None and isinstance(event.widget, tk.Misc) and event.widget.winfo_toplevel() is not self.root:
                return
        except tk.TclError:
            return
        wins[-1].close()

    def toggle_folder(self, fid):
        """List view: a folder row opens / closes its tools."""
        f = ml.folder_by_id(self.custom, fid)
        if f is None:
            return
        ml.set_folder_open(self.custom, fid, not f["open"])
        self._save_custom()
        self.refresh_grid(animate=True)

    def rename_folder(self, fid, name):
        if ml.rename_folder(self.custom, fid, name):
            self._save_custom()
            self.refresh_grid()

    def change_folder_icon(self, fid):
        f = ml.folder_by_id(self.custom, fid)
        if f is None:
            return
        path = filedialog.askopenfilename(parent=self.root, title="Choose a picture, GIF or video for this folder",
                                          filetypes=IMAGE_FILETYPES)
        if not path:
            return
        entry = self.folder_entry(f)

        def work():
            stored = store_custom_icon(path, "folder_" + fid)
            render_icon_image(entry, stored)                # make sure it can actually be shown
            return stored

        def done(stored, err):
            if err is not None:
                messagebox.showerror("Picture", f"Couldn't use that file as a picture:\n{err}", parent=self.root)
                return
            old = (ml.folder_by_id(self.custom, fid) or {}).get("icon")
            ml.set_folder_icon(self.custom, fid, stored)
            if old:
                delete_quietly(old)
            self._save_custom()
            self._icons.clear()
            self.refresh_grid()

        if media.is_animated_file(path):
            run_task(self.root, "Preparing your animated picture...", work, done, self.apply_theme)
        else:
            try:
                done(work(), None)
            except Exception as e:                          # noqa: BLE001
                done(None, e)

    def reset_folder_icon(self, fid):
        old = (ml.folder_by_id(self.custom, fid) or {}).get("icon")
        ml.set_folder_icon(self.custom, fid, "")
        if old:
            delete_quietly(old)
        self._save_custom()
        self._icons.clear()
        self.refresh_grid()

    def disband_folder(self, fid):
        ml.disband(self.custom, fid)
        self._save_custom()
        self.close_folder_windows(fid)
        self.refresh_grid(animate=True)

    def close_folder_windows(self, fid=None):
        for win in list(self._panels):
            if isinstance(win, menupanels.FolderWindow) and (fid is None or win.fid == fid):
                win.close(animate=False)

    def take_out_of_folder(self, key):
        ml.remove_from_folder(self.custom, key)
        self._save_custom()
        for win in list(self._panels):
            if isinstance(win, menupanels.FolderWindow) and ml.folder_by_id(self.custom, win.fid) is None:
                win.close(animate=False)
        self.refresh_grid(animate=True)

    # -- widgets
    def widget_content(self, entry):
        return menuwidgets.content(self, entry["widget"])

    def widget_act(self, entry, action):
        return menuwidgets.act(self, entry["widget"], action)

    def widget_open(self, entry):
        menuwidgets.open_related(self, entry["widget"])

    calendar_month = None                      # the month the Calendar widget shows (None = this one)
    quote_mode = "quote"                       # the Quote widget shows a "quote" or a "fact"

    def drag_out(self, paths):
        """Take real files out of the menu (the Downloads widget) with the mouse, like dragging from Explorer. Falls back to
        putting them on the clipboard when the drag cannot be started."""
        paths = [str(p) for p in paths if os.path.isfile(str(p))]
        if not paths:
            return False
        from toolbox_app import virtualdrag, fileclip
        folder = os.path.dirname(paths[0])
        try:
            if virtualdrag.available() and all(os.path.dirname(p) == folder for p in paths):
                items, tops = [], []
                for p in paths:
                    st = os.stat(p)
                    t = time.localtime(st.st_mtime)
                    name = os.path.basename(p)
                    items.append({"rel": name, "arc": name, "is_dir": False, "size": st.st_size,
                                  "mtime": (t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec)})
                    tops.append(name)
                if virtualdrag.start_drag(virtualdrag.Offer(items, tops, lambda: folder)):
                    return True
        except Exception:                                    # noqa: BLE001
            log_error()
        try:
            return bool(fileclip.copy_files(paths))
        except Exception:                                    # noqa: BLE001
            return False

    def choose_downloads_folder(self):
        path = filedialog.askdirectory(parent=self.root, title="Folder for the Downloads widget",
                                       initialdir=widgets_extra.downloads_folder())
        if not path:
            return False
        save_config({"downloads_widget_folder": path})
        return True

    def countdown_dialog(self):
        """Add or remove countdown dates (game releases, birthdays ...)."""
        from toolbox_app.countdown_ui import CountdownWindow
        CountdownWindow(self)
        return True

    def add_widget(self, kind):
        if ml.add_widget(self.custom, kind) is None:
            messagebox.showinfo("Widgets", f"You can have up to {ml.MAX_WIDGETS} widgets.", parent=self.root)
            return False
        self._save_custom()
        self.refresh_grid(animate=True)
        return True

    def set_widget_size(self, wid, w, h):
        if ml.set_widget_size(self.custom, wid, w, h):
            self._save_custom()
            self.refresh_grid(animate=True)
            return True
        return False

    def remove_widget(self, wid):
        if ml.remove_widget(self.custom, wid):
            self._save_custom()
            self.refresh_grid(animate=True)

    # -- the "+" button
    def open_add_panel(self):
        for win in self._panels:
            if isinstance(win, menupanels.AddPanel):
                win.lift()
                return
        self._panels.append(menupanels.AddPanel(self))

    def open_app_screen(self):
        for win in self._panels:
            if isinstance(win, menupanels.AppScreen):
                win.lift()
                return
        self._panels.append(menupanels.AppScreen(self))

    # ---------- favorites ----------
    def is_favorite(self, entry):
        return entry_id(entry) in self.custom["favorites"]

    def visible_pool(self):
        """Every tool that may be shown: not hidden by the user and not an 18+ tool that is switched off."""
        return [e for e in self.ordered_tools() if not self.is_hidden(e)]

    def matches_query(self, entry, query):
        """Does this tool match what was typed in the search box? Looks at the name it has now (maybe renamed by
        the user), its original name and its short name; every word typed has to appear."""
        hay = " ".join((self.label_for(entry), self.title_for(entry), entry["name"], entry.get("short", ""),
                        entry.get("id", ""), entry.get("keywords", ""))).lower()
        return all(word in hay for word in query.lower().split())

    def set_query(self, text):
        text = (text or "").strip()
        if text == self.query:
            return
        self.query = text
        self.refresh_grid(animate=True)

    def open_first_match(self):
        """Enter in the search box: open the first tool that matches."""
        for entry in self.visible_tools():
            if not self.is_disabled(entry):
                self.open_entry(entry)
                return
        # nothing matched: stay where we are

    def visible_tools(self):
        """Favorites first, then the rest (unless 'favorites only'); each group in the user's order.
        Tools the administrator switched off can't be used anyway, so they always sit at the very end.
        While something is typed in the search box, only the tools matching it are shown (all non-hidden tools are
        searched, even when 'favorites only' is on); names that start with the search come first."""
        tools = self.visible_pool()
        if self.query:
            words = self.query.lower().split()
            found = [e for e in tools if self.matches_query(e, self.query)]
            found.sort(key=lambda e: 0 if self.label_for(e).lower().startswith(words[0]) else 1)
            return [e for e in found if not self.is_disabled(e)] + [e for e in found if self.is_disabled(e)]
        favs = [e for e in tools if self.is_favorite(e)]
        shown = favs if self.fav_only and favs else favs + [e for e in tools if not self.is_favorite(e)]
        return [e for e in shown if not self.is_disabled(e)] + [e for e in shown if self.is_disabled(e)]

    def toggle_favorite(self, entry):
        eid = entry_id(entry)
        favs = self.custom["favorites"]
        if eid in favs:
            favs.remove(eid)
        else:
            favs.append(eid)
        if not favs:
            self.fav_only = False
        self.custom["fav_only"] = self.fav_only
        self._save_custom()
        self.update_fav_button()
        self.refresh_grid(animate=True)

    def toggle_fav_only(self):
        self.fav_only = not self.fav_only
        self.custom["fav_only"] = self.fav_only
        self._save_custom()
        self.update_fav_button()
        self.refresh_grid(animate=True)

    def update_fav_button(self):
        """The 'hide non-favorites' button only exists while at least one app is a favorite."""
        btn = getattr(self, "_fav_button", None)
        if btn is None:
            return
        if self.layout != "workspace" and any(self.is_favorite(e) for e in self.visible_pool()):
            btn.config(text="\u2605 Show all apps" if self.fav_only else "\u2605 Hide non-favorites")
            if not btn.winfo_ismapped():
                btn.pack(side="left", padx=(0, 8), after=self._bg_button)
        else:
            btn.pack_forget()

    def background_source(self):
        """('video', path) for an MP4 background, ('image', PIL image) for a picture, or None."""
        path = self.custom.get("background")
        if not path:
            return None
        if media.is_animated_file(path):
            return ("video", path) if os.path.isfile(path) else None
        img = self.background_image()
        return ("image", img) if img is not None else None

    def background_image(self):
        path = self.custom.get("background")
        if not path:
            return None
        if self._bg_loaded[0] != path:
            img = None
            try:
                from PIL import Image
                with Image.open(path) as im:
                    img = im.convert("RGB")
            except Exception:
                img = None
            self._bg_loaded = (path, img)
        return self._bg_loaded[1]

    def refresh_grid(self, animate=False):
        """Repaint the menu. With animate=True, tiles that move (favorite, hide, reorder, search) glide there."""
        if self.grid_widget is not None:
            self.grid_widget.redraw(animate=animate)
        for win in list(self._panels):
            try:
                if win.winfo_exists() and hasattr(win, "redraw"):
                    win.redraw()
            except tk.TclError:
                pass

    # ---------- right-click menu ----------
    def context_menu(self, entry, x, y, folder=None):
        if entry.get("folder"):
            return self._folder_context(entry, x, y)
        if entry.get("widget"):
            return self._widget_context(entry, x, y)
        eid = entry_id(entry)
        m = themed_menu(self.root, self.pal)
        m.add_command(label="Open", command=lambda: self.open_entry(entry))
        if ml.folder_of(self.custom, eid) is not None:
            m.add_command(label="Take out of the folder", command=lambda: self.take_out_of_folder(eid))
        if self.is_open(entry):                              # running behind the menu: it can be closed from here
            m.add_command(label="\u23FB Close background process", command=lambda: self.close_background(entry))
        m.add_command(label="\u2606 Remove from favorites" if self.is_favorite(entry)
                      else "\u2605 Add to favorites", command=lambda: self.toggle_favorite(entry))
        m.add_command(label="Hide this app", command=lambda: self.hide_entry(entry))
        m.add_separator()
        m.add_command(label="Create desktop shortcut", command=lambda: self.create_shortcut(entry))
        keep = tk.BooleanVar(value=self.is_keep_open(entry))
        m._keep_var = keep                                  # the menu must hold on to it
        m.add_checkbutton(label="Keep open when I go back to the menu", variable=keep,
                          command=lambda: self.set_keep_open(entry, keep.get()))
        m.add_separator()
        m.add_command(label="Rename…", command=lambda: self.rename(entry))
        m.add_command(label="Change picture…", command=lambda: self.change_picture(entry))
        m.add_separator()
        m.add_command(label="Reset name", command=lambda: self.reset_name(entry),
                      state="normal" if eid in self.custom["names"] else "disabled")
        m.add_command(label="Reset picture", command=lambda: self.reset_picture(entry),
                      state="normal" if eid in self.custom["icons"] else "disabled")
        popup(m, x, y)

    def _folder_context(self, entry, x, y):
        fid = entry["folder"]
        f = ml.folder_by_id(self.custom, fid)
        m = themed_menu(self.root, self.pal)
        m.add_command(label="Open" if self.layout != "list" else ("Close" if f and f["open"] else "Open"),
                      command=lambda: self.open_entry(entry))
        m.add_separator()
        m.add_command(label="Rename\u2026", command=lambda: self.rename_folder_dialog(fid))
        m.add_command(label="Change picture\u2026", command=lambda: self.change_folder_icon(fid))
        m.add_command(label="Reset picture", command=lambda: self.reset_folder_icon(fid),
                      state="normal" if f and f.get("icon") else "disabled")
        colours = themed_menu(m, self.pal)
        now = (f or {}).get("color", "")
        colours.add_command(label=("\u2713 " if not now else "    ") + "Standard", command=lambda: self.set_folder_color(fid, ""))
        for name in ml.FOLDER_COLORS:
            colours.add_command(label=("\u2713 " if now == name else "    ") + name,
                                command=lambda n=name: self.set_folder_color(fid, n))
        m.add_cascade(label="Colour", menu=colours)
        m.add_separator()
        m.add_command(label="Break up the folder", command=lambda: self.disband_folder(fid))
        popup(m, x, y)

    def set_folder_color(self, fid, name):
        if ml.set_folder_color(self.custom, fid, name):
            self._save_custom()
            self.refresh_grid(animate=True)
            return True
        return False

    def rename_folder_dialog(self, fid):
        f = ml.folder_by_id(self.custom, fid)
        if f is None:
            return
        new = ask_name(self.root, "Rename", f'New name for the folder "{f["name"]}":', f["name"], self.apply_theme)
        if new:
            self.rename_folder(fid, new)
            for win in self._panels:
                if isinstance(win, menupanels.FolderWindow) and win.fid == fid:
                    win.name_var.set(ml.folder_by_id(self.custom, fid)["name"])
                    win.title(win.name_var.get())

    def _widget_context(self, entry, x, y):
        m = themed_menu(self.root, self.pal)
        m.add_command(label="Open", command=lambda: self.widget_open(entry))
        sizes = themed_menu(m, self.pal)
        now = ml.widget_size(entry["widget"], 99, entry.get("size"))
        for label, (w, h) in ml.WIDGET_SIZES.items():
            sizes.add_command(label=("\u2713 " if (w, h) == now else "    ") + f"{label} ({w} x {h})",
                              command=lambda w=w, h=h: self.set_widget_size(entry["wid"], w, h))
        m.add_cascade(label="Size", menu=sizes)
        m.add_separator()
        m.add_command(label="Remove widget", command=lambda: self.remove_widget(entry["wid"]))
        popup(m, x, y)

    # ---------- right-click menu: several tools selected at once (Ctrl+click) ----------
    def clear_selection(self):
        if self.grid_widget is not None:
            self.grid_widget.clear_selection()

    def selection_context_menu(self, entries, x, y):
        m = themed_menu(self.root, self.pal)
        m.add_command(label=f"{len(entries)} tools selected", state="disabled")
        m.add_separator()
        m.add_command(label="★ Add to favorites", command=lambda: self.bulk_favorite(entries, True))
        m.add_command(label="☆ Remove from favorites", command=lambda: self.bulk_favorite(entries, False))
        m.add_command(label="Hide these apps", command=lambda: self.bulk_hide(entries))
        if any(self.is_open(e) for e in entries):
            m.add_command(label="\u23FB Close background processes", command=lambda: self.close_background(*entries))
        m.add_separator()
        m.add_command(label="Create desktop shortcuts", command=lambda: self.bulk_shortcuts(entries))
        popup(m, x, y)

    def bulk_favorite(self, entries, on):
        favs = self.custom["favorites"]
        for entry in entries:
            eid = entry_id(entry)
            if on and eid not in favs:
                favs.append(eid)
            elif not on and eid in favs:
                favs.remove(eid)
        if not favs:
            self.fav_only = False
        self.custom["fav_only"] = self.fav_only
        self._save_custom()
        self.clear_selection()
        self.update_fav_button()
        self.refresh_grid(animate=True)

    def bulk_hide(self, entries):
        for entry in entries:
            eid = entry_id(entry)
            if eid not in self.custom["hidden"]:
                self.custom["hidden"].append(eid)
        self.clear_selection()
        self._after_hide_change()

    def bulk_shortcuts(self, entries):
        made, failed = [], []
        for entry in entries:
            eid = entry_id(entry)
            title = self.title_for(entry)
            try:
                image = render_icon_image(entry, self.custom["icons"].get(eid), size=256)
            except Exception:                               # noqa: BLE001 - no picture is better than no shortcut
                image = None
            ok, info = system.create_desktop_shortcut(title, eid, image)
            (made if ok else failed).append(title)
        self.clear_selection()
        if not failed:
            messagebox.showinfo("Desktop shortcuts", f"{len(made)} shortcut(s) were added to your desktop.",
                                parent=self.root)
        else:
            text = f"{len(made)} shortcut(s) created." if made else "No shortcuts could be made."
            messagebox.showwarning("Desktop shortcuts", f"{text}\nCouldn't create: {', '.join(failed)}",
                                   parent=self.root)

    def rename(self, entry):
        new = ask_name(self.root, "Rename", f'New name for "{self.title_for(entry)}":',
                       self.title_for(entry), self.apply_theme)
        if new is None:
            return                          # cancelled
        eid = entry_id(entry)
        if not new or new == entry["name"]:
            self.custom["names"].pop(eid, None)
        else:
            self.custom["names"][eid] = new[:MAX_NAME_CHARS]
        self._save_custom()
        self.refresh_grid()

    def reset_name(self, entry):
        if self.custom["names"].pop(entry_id(entry), None) is not None:
            self._save_custom()
            self.refresh_grid()

    def change_picture(self, entry):
        path = filedialog.askopenfilename(parent=self.root, title="Choose a picture, GIF or video for this tool",
                                          filetypes=IMAGE_FILETYPES)
        if not path:
            return
        eid = entry_id(entry)

        def work():
            stored = store_custom_icon(path, eid)
            render_icon_image(entry, stored)                # make sure it can actually be shown
            return stored

        def done(stored, err):
            if err is not None:
                messagebox.showerror("Picture", f"Couldn't use that file as a picture:\n{err}",
                                     parent=self.root)
                return
            old = self.custom["icons"].get(eid)
            self.custom["icons"][eid] = stored
            if old:
                delete_quietly(old)
            self._save_custom()
            self.refresh_grid()

        if media.is_animated_file(path):
            run_task(self.root, "Preparing your animated picture...", work, done, self.apply_theme)
        else:
            try:
                done(work(), None)
            except Exception as e:                          # noqa: BLE001
                done(None, e)

    def reset_picture(self, entry):
        old = self.custom["icons"].pop(entry_id(entry), None)
        if old:
            delete_quietly(old)
            self._save_custom()
            self.refresh_grid()

    # ---------- background ----------
    def drop_background_file(self, path):
        """Delete a background file - unless a workspace is still using it as its wallpaper."""
        try:
            if path in workspace.used_wallpapers(self.workspace_view if self.workspace_view is not None
                                                 and self.workspace_view.winfo_exists() else None):
                return
        except tk.TclError:
            pass
        delete_quietly(path)

    def choose_background(self):
        path = filedialog.askopenfilename(parent=self.root, title="Choose a background picture, GIF or video",
                                          filetypes=IMAGE_FILETYPES)
        if not path:
            return

        def done(stored, err):
            if err is not None:
                messagebox.showerror("Background", f"Couldn't use that file as a background:\n{err}",
                                     parent=self.root)
                return
            old = self.custom.get("background")
            self.ach.event("background")
            self.custom["background"] = stored
            self._bg_loaded = (None, None)
            if old and old != stored:
                self.drop_background_file(old)
            self._save_custom()
            self.refresh_grid()

        if media.is_animated_file(path):
            run_task(self.root, "Preparing your background (the sound is removed)...\nThis can take a little while for long videos.",
                     lambda: store_background(path), done, self.apply_theme)
        else:
            try:
                done(store_background(path), None)
            except Exception as e:                          # noqa: BLE001
                done(None, e)

    def random_folder(self):
        """The folder 'Surprise me' picks from: the one chosen with 'Change the folder...', else the Pictures library."""
        chosen = self.custom.get("random_folder")
        if chosen and os.path.isdir(str(chosen)):
            return Path(chosen)
        return pictures.pictures_folder()

    def choose_random_folder(self):
        start = self.custom.get("random_folder")
        folder = filedialog.askdirectory(parent=self.root, title="Folder the random background is picked from",
                                         initialdir=start if start and os.path.isdir(str(start)) else str(pictures.pictures_folder() or Path.home()),
                                         mustexist=True)
        if not folder:
            return False
        self.custom["random_folder"] = os.path.normpath(folder)
        self._save_custom()
        return True

    def reset_random_folder(self):
        if self.custom.pop("random_folder", None) is not None:
            self._save_custom()

    def random_background(self):
        """'Surprise me': a random picture, GIF or video from the chosen folder (Pictures by default)."""
        folder = self.random_folder()
        if folder is None:
            messagebox.showinfo("Background", "I couldn't find your Pictures folder. Use \"Change the folder\" to pick one.", parent=self.root)
            return

        def work():
            last = None
            for attempt in range(4):             # a GIF or video that cannot be used (broken, or no ffmpeg) is skipped for another pick
                path = pictures.pick_random(folder, animated=attempt < 3)
                if path is None:
                    break
                try:
                    return store_background(path)
                except Exception as e:           # noqa: BLE001
                    last = e
            if last is not None:
                raise last
            raise FileNotFoundError(f"There are no pictures, GIFs or videos in {folder}.")

        def done(stored, err):
            if err is not None:
                messagebox.showinfo("Background", f"Couldn't pick a picture.\n\n{err}", parent=self.root)
                return
            old = self.custom.get("background")
            self.ach.event("background")
            self.custom["background"] = stored
            self._bg_loaded = (None, None)
            if old and old != stored:
                self.drop_background_file(old)
            self._save_custom()
            self.refresh_grid()

        run_task(self.root, f"Picking a random picture, GIF or video from\n{folder}...", work, done, self.apply_theme)

    def remove_background(self):
        old = self.custom.pop("background", None)
        if old:
            self.drop_background_file(old)
            self._bg_loaded = (None, None)
            self._save_custom()
            self.refresh_grid()

    def background_menu(self):
        btn = self._bg_button
        m = themed_menu(self.root, self.pal)
        m.add_command(label="Choose picture, GIF or video\u2026", command=self.choose_background)
        chosen = self.custom.get("random_folder")
        m.add_command(label="\U0001F3B2 Surprise me - a random picture, GIF or video" + ("" if chosen else " from my Pictures"),
                      command=self.random_background)
        m.add_command(label="\U0001F4C1 Change the folder Surprise me picks from\u2026", command=self.choose_random_folder)
        if chosen:
            m.add_command(label="Go back to my Pictures folder", command=self.reset_random_folder)
        m.add_command(label="Remove background", command=self.remove_background,
                      state="normal" if self.custom.get("background") else "disabled")
        popup(m, btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height())

    # ---------- desktop shortcut ----------
    def create_shortcut(self, entry):
        """Right-click > Create desktop shortcut: a shortcut that opens Toolbox straight into this tool,
        with the tool's picture as its icon and the name the person gave it."""
        eid = entry_id(entry)
        title = self.title_for(entry)
        try:
            image = render_icon_image(entry, self.custom["icons"].get(eid), size=256)
        except Exception:                                   # noqa: BLE001 - no picture is better than no shortcut
            image = None
        ok, info = system.create_desktop_shortcut(title, eid, image)
        if ok:
            messagebox.showinfo("Desktop shortcut", f"A shortcut for \u201c{title}\u201d was added to your desktop.\n\n"
                                "Double-click it to open Toolbox straight in this tool.", parent=self.root)
        else:
            messagebox.showwarning("Desktop shortcut", f"Couldn't make the shortcut.\n\n{info}", parent=self.root)

    # ---------- tools that stay open behind the menu ----------
    def is_keep_open(self, entry):
        return entry_id(entry) in self.custom.get("keep_open", [])

    @staticmethod
    def _tool_alive(tool):
        try:
            return bool(tool.alive and tool.winfo_exists())
        except tk.TclError:
            return False

    def is_open(self, entry):
        """True while this tool is running in the background (it was kept open when you went back)."""
        tool = self.kept.get(entry_id(entry))
        return tool is not None and tool is not self.tool and self._tool_alive(tool)

    def is_autolaunch(self, entry):
        if safemode.active():
            return False
        return entry_id(entry) in self.custom.get("autolaunch", [])

    def set_autolaunch(self, entry, on):
        """'Launch when Toolbox launches' for one tool. Turning it on also turns on 'keep this tool open in the
        background' (a tool that starts quietly has to be allowed to stay)."""
        eid = entry_id(entry)
        ids = self.custom.setdefault("autolaunch", [])
        if on:
            if eid not in ids:
                ids.append(eid)
            if not self.is_keep_open(entry):
                self.set_keep_open(entry, True)
        elif eid in ids:
            ids.remove(eid)
        self._save_custom()
        self.autolaunch_changed()
        return True

    def autolaunch_changed(self):
        """Tell every switch that shows this setting (Settings > Tools, the ones inside Reminders and Automation Hub)."""
        for fn in list(self.autolaunch_listeners):
            try:
                fn()
            except Exception:                                    # noqa: BLE001 - a switch whose window is gone must not stop the others
                if fn in self.autolaunch_listeners:
                    self.autolaunch_listeners.remove(fn)

    def launch_at_start(self):
        """Start the tools that are set to launch with Toolbox, quietly behind the menu (one after the other, so the
        window never freezes). Returns the ids that are going to be started."""
        todo = []
        for entry in self.ordered_tools():
            eid = entry_id(entry)
            if self.is_autolaunch(entry) and eid not in self.kept and not self.is_disabled(entry):
                todo.append(entry)

        def start(rest):
            if not rest:
                return
            entry, rest = rest[0], rest[1:]
            try:
                self.start_in_background(entry)
            except Exception:                                    # noqa: BLE001 - one tool failing must not stop the rest
                log_error()
            if rest:
                try:
                    self.root.after(200, lambda: start(rest))
                except tk.TclError:
                    pass
        start(todo)
        return [entry_id(e) for e in todo]

    def start_in_background(self, entry):
        """Create a tool that stays hidden behind the menu until it is opened."""
        eid = entry_id(entry)
        if eid in self.kept and self._tool_alive(self.kept[eid]):
            return self.kept[eid]
        tool = entry["cls"](self.container, on_back=self.show_menu)
        tool.keep_open_request = lambda on=True, e=entry: self.set_keep_open(e, on)
        if entry.get("tab"):
            tool.show_only_tab(entry["tab"])
        tool.keep_alive = True
        self.kept[eid] = tool
        if hasattr(tool, "title_label"):
            tool.title_label.configure(text=self.title_for(entry))
        self.apply_theme()
        if hasattr(tool, "apply_theme_extras"):
            tool.apply_theme_extras(self.pal)
        tool.pack_forget()
        return tool

    def set_keep_open(self, entry, on):
        """Turn 'keep this tool open when I go back to the menu' on or off for one tool.
        Returns False if switching it off was cancelled (e.g. unsaved work)."""
        eid = entry_id(entry)
        ids = self.custom.setdefault("keep_open", [])
        if on:
            if eid not in ids:
                ids.append(eid)
            self.recent_hold.pop(eid, None)                  # kept for good now, not for a while
            if self.tool is not None and self.current_entry is not None and entry_id(self.current_entry) == eid:
                self.tool.keep_alive = True                  # it is open right now: it will stay when you go back
                self.kept[eid] = self.tool
        else:
            if eid in self.kept and not self.drop_kept(eid, ask=True):
                return False
            if eid in ids:
                ids.remove(eid)
            auto = self.custom.setdefault("autolaunch", [])
            if eid in auto:
                auto.remove(eid)                             # it can't start with Toolbox if it may not stay open
        self._save_custom()
        self.refresh_grid()
        self.autolaunch_changed()
        return True

    # ---------- "Recently used tools": the last few tools wait in the background for a while ----------
    @staticmethod
    def recent_keep_settings():
        """The setting as {"on", "count", "minutes"}, always with sensible numbers."""
        cfg = system.get_setting("recent_keep", None)
        cfg = cfg if isinstance(cfg, dict) else {}
        out = dict(RECENT_DEFAULT)
        out["on"] = bool(cfg.get("on", False))
        for key, low, high in (("count", 1, 10), ("minutes", 1, 240)):
            try:
                out[key] = max(low, min(high, int(cfg.get(key, RECENT_DEFAULT[key]))))
            except (TypeError, ValueError):
                pass
        return out

    def set_recent_keep(self, on=None, count=None, minutes=None):
        """Change the setting (None = leave as it is) and apply it to the tools that are waiting right now."""
        cur = self.recent_keep_settings()
        new = {"on": cur["on"] if on is None else bool(on), "count": cur["count"] if count is None else count,
               "minutes": cur["minutes"] if minutes is None else minutes}
        system.set_setting("recent_keep", new)
        new = self.recent_keep_settings()
        if not new["on"]:
            self.release_recent()
        else:
            if minutes is not None and new["minutes"] != cur["minutes"]:     # a new waiting time counts from now
                for eid, when in list(self.recent_hold.items()):
                    if when is not None:
                        self.recent_hold[eid] = time.time() + new["minutes"] * 60
            self._trim_recent()
        return new

    def release_recent(self):
        """The setting was switched off: tools that were only waiting because of it close (asking about unsaved work)
        and the one on screen goes back to closing normally when you leave it."""
        for eid in list(self.recent_hold):
            tool = self.kept.get(eid)
            if tool is None:
                self.recent_hold.pop(eid, None)
            elif tool is self.tool:
                tool.keep_alive = False
                self.kept.pop(eid, None)
                self.recent_hold.pop(eid, None)
            elif not self.drop_kept(eid, ask=True):
                self.recent_hold.pop(eid, None)              # the person wanted it to stay: it stays like a kept tool
        self.refresh_grid()

    def _note_left(self, tool):
        """A tool was just hidden behind the menu: start its waiting time and make room if too many are waiting."""
        if tool is None:
            return
        for eid, t in list(self.kept.items()):
            if t is tool and eid in self.recent_hold and self.recent_hold[eid] is None:
                self.recent_hold[eid] = time.time() + self.recent_keep_settings()["minutes"] * 60
                self._trim_recent()
                return

    def _trim_recent(self):
        """Only the last `count` tools may wait: the ones that were left longest ago are due right away."""
        waiting = sorted((when, eid) for eid, when in self.recent_hold.items() if when is not None)
        extra = len(waiting) - self.recent_keep_settings()["count"]
        if extra > 0:
            for _when, eid in waiting[:extra]:
                self.recent_hold[eid] = 0.0
            try:
                self.root.after(300, self._recent_check)
            except tk.TclError:
                pass

    def recent_tick(self):
        try:
            from toolbox_app import convert_trash
            convert_trash.purge_expired()                    # originals the converter removed more than 15 minutes ago
            from toolbox_app import quarantine_engine
            quarantine_engine.purge_expired()                # quarantined files past the chosen number of days
        except Exception:                                    # noqa: BLE001
            log_error()
        try:
            self._recent_check()
            self._idle_check()
        except Exception:                                    # noqa: BLE001 - a hiccup must never stop the timer
            log_error()
        try:
            self.root.after(RECENT_TICK_MS, self.recent_tick)
        except tk.TclError:
            pass

    # ---------- Mod manager: links, update watch ----------
    @staticmethod
    def mod_link_on(scheme):
        from toolbox_app import modmgr_v34
        return modmgr_v34.links_registered(scheme)

    def set_mod_link(self, scheme, on):
        """Settings: let Windows open ror2mm:// (Thunderstore) or nxm:// (Nexus Mods) links in Toolbox, or give them back."""
        from toolbox_app import modmgr_v34
        try:
            ok = modmgr_v34.register_link(scheme) if on else modmgr_v34.unregister_link(scheme)
        except Exception:                                               # noqa: BLE001
            ok = False
        if not ok:
            messagebox.showinfo("Mod links", "This could not be changed (it only works on Windows, for the current user).", parent=self.root)
        return ok

    @staticmethod
    def lazy_loading_enabled():
        return bool(system.get_setting("lazy_loading", False))

    @staticmethod
    def set_lazy_loading(on):
        system.set_setting("lazy_loading", bool(on))

    @staticmethod
    def mod_watch_enabled():
        return bool(system.get_setting("mod_update_watch", True))

    @staticmethod
    def set_mod_watch(on):
        system.set_setting("mod_update_watch", bool(on))

    def mod_watch_start(self):
        """A little after the Toolbox started: the mods of the games used before are looked at (at most every 12 hours) and
        what has a newer version is announced with a notification. Runs in a helper thread."""
        if not self.mod_watch_enabled():
            return

        def work():
            try:
                from toolbox_app import modmgr_v34
                found = modmgr_v34.check_watched()
                if found:
                    title, body = modmgr_v34.update_notice(found)
                    notify.send(title, body)
            except Exception as e:                                       # noqa: BLE001 - a background look must never bother anyone
                log_error(f"mod update watch: {e}")
        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def idle_close_enabled():
        return bool(system.get_setting("idle_close", True))

    def set_idle_close(self, on):
        system.set_setting("idle_close", bool(on))
        if not on:
            self.idle_since.clear()

    def _idle_check(self, now=None):
        """Tools that run in the background without being asked to stay (no 'keep open for good', not launched at start, not waiting
        under 'Recently used tools') close after IDLE_CLOSE_MINUTES with nothing to do. A tool that is working is never closed and
        its time starts again when it is done. A tool with unsaved work asks first, like the waiting tools do.
        Returns {tool id: "closed" | "saved" | "kept"} for the ones that were due."""
        now = time.time() if now is None else now
        out = {}
        if not self.idle_close_enabled():
            self.idle_since.clear()
            return out
        for eid in [k for k in self.idle_since if k not in self.kept]:
            self.idle_since.pop(eid, None)
        for eid, tool in list(self.kept.items()):
            entry = self.entry_by_id(eid)
            if (tool is self.tool or not self._tool_alive(tool) or eid in self.recent_hold or entry is None
                    or self.is_keep_open(entry) or self.is_autolaunch(entry) or eid in self.recent_saving):
                self.idle_since.pop(eid, None)
                continue
            try:
                busy = bool(tool.is_working())
            except Exception:                                # noqa: BLE001 - a tool that can't say is left alone
                busy = True
            if busy:
                self.idle_since.pop(eid, None)
                continue
            since = self.idle_since.setdefault(eid, now)
            if now - since < IDLE_CLOSE_MINUTES * 60:
                continue
            self.idle_since.pop(eid, None)
            try:
                needs = bool(tool.needs_saving())
            except Exception:                                # noqa: BLE001
                out[eid] = "kept"
                continue
            if needs:
                title = self.title_for(entry)
                if not self.ask_close_and_save(title, IDLE_CLOSE_MINUTES):
                    out[eid] = "kept"
                    self.idle_since[eid] = now               # asked: not again for another full period
                    continue
                try:
                    done = bool(tool.save_for_close()) or not tool.needs_saving()
                except Exception:                            # noqa: BLE001
                    log_error()
                    done = False
                if not done:
                    out[eid] = "kept"
                    self.idle_since[eid] = now
                    continue
                self.drop_kept(eid, ask=False)
                out[eid] = "saved"
            else:
                self.drop_kept(eid, ask=False)
                out[eid] = "closed"
        if out:
            self.refresh_grid()
        return out

    def _recent_check(self, now=None):
        """Handle the waiting tools whose time is up. Returns {tool id: what happened}."""
        now = time.time() if now is None else now
        out = {}
        for eid, when in list(self.recent_hold.items()):
            if when is None or when > now:
                continue
            tool = self.kept.get(eid)
            if tool is None or tool is self.tool or not self._tool_alive(tool):
                if tool is None or not self._tool_alive(tool):
                    self.recent_hold.pop(eid, None)
                continue
            out[eid] = self._recent_expire(eid, tool)
        if out:
            self.refresh_grid()
        return out

    def ask_close_and_save(self, title, minutes):
        return messagebox.askyesno(
            "Toolbox", f"{title} has been waiting in the background and still has work that is not saved.\n\n"
                       f"Close it and save your work now?", parent=self.root)

    def _recent_expire(self, eid, tool):
        """One waiting tool is due. "busy" (still in use, waits another round), "closed" (nothing to save), "saved"
        (closed after saving), "saving" (saving started, it closes when that is done), "kept" (the person said no,
        or it could not be saved: it stays open and is not closed automatically any more)."""
        minutes = self.recent_keep_settings()["minutes"]
        try:
            if tool.is_working():
                self.recent_hold[eid] = time.time() + minutes * 60
                return "busy"
            needs = tool.needs_saving()
        except Exception:                                    # noqa: BLE001 - a tool that can't say stays open
            self.recent_hold.pop(eid, None)
            return "kept"
        if not needs:
            self.drop_kept(eid, ask=False)
            return "closed"
        if eid in self.recent_saving:                        # it was asked to save and still has work: leave it alone
            self.recent_saving.discard(eid)
            self.recent_hold.pop(eid, None)
            return "kept"
        entry = self.entry_by_id(eid)
        title = self.title_for(entry) if entry is not None else eid
        if not self.ask_close_and_save(title, minutes):
            self.recent_hold.pop(eid, None)
            return "kept"
        try:
            done = bool(tool.save_for_close())
            done = done or not tool.needs_saving()
        except Exception:                                    # noqa: BLE001
            log_error()
            done = False
        if done:
            self.drop_kept(eid, ask=False)
            return "saved"
        self.recent_saving.add(eid)
        self.recent_hold[eid] = time.time() + 20             # saving may take a moment: look again shortly
        return "saving"

    # ---------- a tool's remembered settings ----------
    def saved_settings_of(self, entry):
        """The remembered-settings keys this tool has in the settings file right now (empty: nothing to clear)."""
        saved = load_config()
        return [k for k in settings_keys(entry) if k in saved]

    def saved_data_count(self, entry):
        """How many downloaded items the tool keeps on this computer (CYOC reader: chapters); 0 when it keeps none."""
        data = saved_data(entry)
        return data[1]() if data else 0

    def _release_tool(self, entry):
        """Get a tool out of the way before its saved things are cleared: a copy running behind the menu is closed first
        (it would write its old settings back). None when it is free, else "cancelled" (the person said no when asked
        about unsaved work) or "open" (the tool is on screen right now)."""
        parent = entry_parent(entry)
        running = [eid for eid in list(self.kept) if eid == parent or eid.split("::")[0] == parent]
        for eid in running:
            if not self.drop_kept(eid, ask=True):
                return "cancelled"
        if self.tool is not None and self.current_entry is not None and entry_parent(self.current_entry) == parent:
            return "open"                                    # it is on screen right now
        return None

    def clear_tool_settings(self, entry):
        """Forget what one tool remembers, so it starts like the first time (and empty what it downloaded, if it keeps
        such a thing). Returns "ok", "cancelled" or "open" (the tool is on screen right now, so nothing was cleared)."""
        blocked = self._release_tool(entry)
        if blocked:
            return blocked
        delete_config_keys(settings_keys(entry))
        data = saved_data(entry)
        if data:
            data[2]()
        return "ok"

    def erase_tool_data(self, entry):
        """Delete what a tool downloaded (CYOC reader: the saved chapters), nothing else. Same answers as above."""
        blocked = self._release_tool(entry)
        if blocked:
            return blocked
        data = saved_data(entry)
        if data:
            data[2]()
        return "ok"

    def drop_kept(self, eid, ask=True):
        """Close a tool that was left running in the background. With ask, a tool with unsaved work asks first.
        Returns False if the person said no."""
        tool = self.kept.get(eid)
        if tool is None:
            self.recent_hold.pop(eid, None)
            return True
        if tool is self.tool:                                # on screen: it simply closes the normal way next time
            tool.keep_alive = False
            self.kept.pop(eid, None)
            self.recent_hold.pop(eid, None)
            return True
        if ask and self._tool_alive(tool):
            confirm = getattr(tool, "confirm_close", None)
            if confirm is not None:
                try:
                    if not confirm():
                        return False
                except Exception:                            # noqa: BLE001
                    pass
        self.kept.pop(eid, None)
        self.recent_hold.pop(eid, None)
        self.recent_saving.discard(eid)
        tool.keep_alive = False
        try:
            tool.stop_work() if hasattr(tool, "stop_work") else tool.cancel.set()
            tool.alive = False
            tool.destroy()
        except tk.TclError:
            pass
        return True

    def close_background(self, *entries):
        """Stop tools that are running behind the menu (the green dot) without opening them again. A tool with
        unsaved work asks first. 'Keep open' stays switched on, so the next time it opens it stays again."""
        closed = False
        for entry in entries:
            if self.is_open(entry):
                closed = self.drop_kept(entry_id(entry), ask=True) or closed
        if closed:
            self.refresh_grid()
        return closed

    def drop_all_kept(self):
        for eid in list(self.kept):
            self.drop_kept(eid, ask=False)

    def _note_recent(self, entry):
        eid = entry_id(entry)
        recent = self.custom.setdefault("recent", [])
        if recent[:1] != [eid]:
            if eid in recent:
                recent.remove(eid)
            recent.insert(0, eid)
            del recent[10:]
            self._save_custom()

    # ---------- the two buttons next to settings ----------
    # ---------- the job queue ----------
    JOBS_TICK_MS = 800

    def open_jobs(self):
        win = getattr(self, "_jobs_win", None)
        if win is not None and win.alive and win.dlg.winfo_exists():
            win.dlg.deiconify()
            win.dlg.lift()
            return win
        from toolbox_app.jobs_window import JobsWindow
        self._jobs_win = JobsWindow(self.root, pal=self.pal)
        return self._jobs_win

    def update_jobs_button(self):
        n = jobs.QUEUE.live_count()
        for name in ("_jobs_btn", "_tb_jobs"):
            btn = getattr(self, name, None)
            if name == "_tb_jobs":
                text = "\u23F3" if not n else f"\u23F3 {n}"
            else:
                text = "\u23F3  Jobs" if not n else f"\u23F3  Jobs ({n})"
            if btn is not None:
                try:
                    if btn.winfo_exists() and btn.cget("text") != text:
                        btn.config(text=text)
                    if name == "_tb_jobs":
                        shown = bool(btn.winfo_manager())
                        if n and not shown:
                            btn.pack(side="right", padx=(0, 6), before=self.tb_clock_box)
                        elif not n and shown:
                            btn.pack_forget()
                except tk.TclError:
                    pass
        return n

    def jobs_tick(self):
        try:
            n = self.update_jobs_button()
            if n != getattr(self, "_jobs_seen", 0):
                self._jobs_seen = n
                head, items = self.tray_items()
                self.tray.update(head, items, self.tray_extra_items())
        except Exception:                                            # noqa: BLE001 - a button label must never break the app
            pass
        self.root.after(self.JOBS_TICK_MS, self.jobs_tick)

    def jobs_menu_items(self):
        n = jobs.QUEUE.live_count()
        if not n:
            return []
        return [(f"Jobs: {n} running - open", "jobs:open")]

    def open_feedback(self):
        try:
            webbrowser.open(FEEDBACK_URL)
        except Exception:                                   # noqa: BLE001
            messagebox.showinfo("Feedback", f"Open this link in your browser:\n\n{FEEDBACK_URL}", parent=self.root)

    def open_tutorial(self):
        win = getattr(self, "_tutorial", None)
        if win is not None and win.dlg.winfo_exists():
            win.dlg.lift()
            return
        from toolbox_app.tutorial import TutorialWindow
        self._tutorial = TutorialWindow(self)

    # ---------- plugins ----------
    plugins, plugin_problems = (), ()

    def plugins_refresh(self, redraw=True):
        """Read the plugins folder again and put its tools into the menu (a switched-off plugin system adds none)."""
        from toolbox_app import plugin_engine, pluginui
        try:
            self.plugins, self.plugin_problems = plugin_engine.refresh(TOOLS, pluginui.factory)
        except Exception:                                    # noqa: BLE001 - a broken folder must never stop the menu
            log_error()
            self.plugins, self.plugin_problems = [], []
        self.update_import_button()
        if redraw and getattr(self, "container", None) is not None:
            shown = {entry_id(e) for e in TOOLS}
            for eid in [k for k in self.kept if k.startswith("plugin:") and k not in shown and self.kept[k] is not self.tool]:
                self.drop_kept(eid, ask=True)                # a plugin that was removed or switched off stops running
            self._after_hide_change()

    def show_import(self):
        """The Import button takes the tutorial button's place once the tutorial has been read, or a plugin has been found."""
        return bool(system.get_setting("tutorial_read", False)) or bool(self.plugins) or bool(self.plugin_problems)

    def update_import_button(self):
        for tut, imp, after in (("_tb_tutorial", "_tb_import", "_tb_feedback"), ("_tutorial_btn", "_import_btn", "_feedback_btn")):
            t, i, a = getattr(self, tut, None), getattr(self, imp, None), getattr(self, after, None)
            if t is None or i is None or a is None:
                continue
            try:
                if not (t.winfo_exists() and i.winfo_exists() and a.winfo_exists()):
                    continue
                want = i if self.show_import() else t
                other = t if want is i else i
                if other.winfo_manager():
                    other.pack_forget()
                if not want.winfo_manager():
                    want.pack(side="right", padx=(0, 6 if tut == "_tb_tutorial" else 8), after=a)
            except tk.TclError:
                pass

    def open_import_panel(self):
        win = getattr(self, "_import_panel", None)
        if win is not None and win.winfo_exists():
            win.lift()
            return win
        from toolbox_app.pluginui import ImportPanel
        self._import_panel = ImportPanel(self)
        return self._import_panel

    def open_plugins_window(self):
        win = getattr(self, "_plugins_window", None)
        if win is not None and win.winfo_exists():
            win.lift()
            return win
        from toolbox_app.pluginui import PluginsWindow
        self._plugins_window = PluginsWindow(self)
        return self._plugins_window

    def import_plugin_dialog(self):
        from tkinter import filedialog
        from toolbox_app import plugin_engine
        path = filedialog.askopenfilename(parent=self.root, title="Import a plugin",
                                          filetypes=[("Toolbox plugin", "*" + plugin_engine.EXT), ("All files", "*.*")])
        if path:
            self.import_plugin_file(path)

    def import_plugin_file(self, path, parent=None):
        """Put a .tbxplugin file into the plugins folder. It is not run until the person allows it when they open it."""
        from toolbox_app import plugin_engine
        parent = parent or self.root
        if not plugin_engine.enabled():
            messagebox.showinfo("Plugins", "Plugins are switched off. Switch them on in Settings > Content first.", parent=parent)
            return None
        try:
            manifest, _code = plugin_engine.read_shared(path)
        except plugin_engine.PluginError as e:
            messagebox.showwarning("Plugins", str(e), parent=parent)
            return None
        known = {p.id for p in self.plugins}
        again = manifest["id"] in known
        who = manifest["author"] or "someone"
        if not messagebox.askyesno("Plugins", f"Add the plugin \"{manifest['name']}\" (version {manifest['version']}, from {who})?"
                                   + ("\n\nIt replaces the plugin you have with the same id." if again else "")
                                   + "\n\nIt is not run now: it asks you once before it runs for the first time.", parent=parent):
            return None
        try:
            plugin = plugin_engine.import_file(path, replace=again)
        except (plugin_engine.PluginError, OSError) as e:
            messagebox.showwarning("Plugins", str(e), parent=parent)
            return None
        self.plugins_refresh()
        messagebox.showinfo("Plugins", f"\"{plugin.name}\" is in your menu now.", parent=parent)
        return plugin

    # ---------- the opening animation ----------
    def play_intro(self):
        """The short start-up animation with its jingle (Settings > Start-up can switch it off)."""
        if not system.get_setting("intro", True) or access.reduce_motion():
            return None
        from toolbox_app.intro import IntroOverlay
        self._intro = IntroOverlay(self.root, self.pal, sound=bool(system.get_setting("intro_sound", True)))
        return self._intro

    # ---------- the taskbar over the bottom of the window ----------
    def bottom_inset(self):
        """How many pixels at the bottom of the menu the taskbar covers (or would, sliding up): the search bar and + stay above."""
        return getattr(self, "_inset", 0)

    def _check_inset(self, _event=None):
        """Ask where the taskbar is (the window may have moved, the taskbar may have been resized) and move the bar and + when it changed."""
        self._inset_job = None
        grid = self.grid_widget
        try:
            if grid is None or self.tool is not None or not self.root.winfo_viewable():
                return
            c = grid.canvas
            view = (c.winfo_rootx(), c.winfo_rooty(), c.winfo_rootx() + c.winfo_width(), c.winfo_rooty() + c.winfo_height())
            new = taskbar.inset_for(view, dpi.system_dpi() / 96.0)
        except Exception:                                    # noqa: BLE001
            return
        if new != getattr(self, "_inset", 0):
            self._inset = new
            try:
                grid.redraw()
            except Exception:                                # noqa: BLE001
                pass

    def _inset_soon(self, event=None):
        if event is not None and event.widget is not self.root:
            return
        if getattr(self, "_inset_job", None) is None:
            self._inset_job = self.root.after(250, self._check_inset)

    def _inset_loop(self):
        self._check_inset()
        self.root.after(2000, self._inset_loop)

    # ---------- typing starts a search ----------
    def _menu_key(self, event):
        """On the home screen, typing a letter starts searching (Ctrl+F also jumps to the search box)."""
        if self.tool is not None or self.grid_widget is None or not self.root.winfo_viewable():
            return None
        if str(getattr(event, "keysym", "")) in ARROW_KEYS:           # an arrow key: typing does not start a search for a while
            self.search_lock_until = time.time() + SEARCH_LOCK_S
            return None
        if time.time() < getattr(self, "search_lock_until", 0.0):
            return None
        try:
            if self.secrets.konami.is_next(event.keysym):
                return None                                 # the cheat code is being typed: B and A must not start a search
        except Exception:                                    # noqa: BLE001
            pass
        if self.layout == "workspace":
            return None                                     # typing goes to the tools in the windows
        if not self.search_visible:
            return None                                     # no search bar: typing does nothing
        intro = getattr(self, "_intro", None)
        if intro is not None and not intro.done:
            return None                                     # the opening animation is still on screen
        try:
            if self.root.focus_get() is not None and self.root.focus_get().winfo_toplevel() is not self.root:
                return None                                 # a dialog is open
            focus_class = self.root.focus_get().winfo_class() if self.root.focus_get() is not None else ""
        except (KeyError, tk.TclError):
            return None
        if focus_class in ("Entry", "Text", "TEntry", "Spinbox", "TCombobox"):
            return None
        char = getattr(event, "char", "")
        ctrl = bool(event.state & 0x4) or bool(event.state & 0x20000 and sys.platform.startswith("win"))
        if ctrl or len(char) != 1 or not char.isprintable() or char.isspace():
            return None
        self.grid_widget.focus_search(char)
        return "break"

    def focus_search(self, _event=None):
        if self.tool is None and self.grid_widget is not None and self.search_visible and self.layout != "workspace":
            self.grid_widget.focus_search()
            return "break"
        return None

    # ---------- settings ----------
    def _warm_settings(self):
        """A head start for the Settings window: its file-type icons are drawn in the background, so it opens quickly."""
        import threading
        from toolbox_app import filetypes
        threading.Thread(target=filetypes.warm_icons, daemon=True).start()

    def open_settings(self):
        win = getattr(self, "_settings", None)
        if win is not None and win.dlg.winfo_exists():
            win.dlg.lift()
            return win
        from toolbox_app.settings import SettingsWindow
        self._settings = SettingsWindow(self)
        return self._settings

    def open_settings_page(self, key):
        self.open_settings().show_page(key)

    def open_settings_search(self, query):
        win = self.open_settings()
        win.search_var.set(query)
        self.root.after(250, lambda: win.dlg.winfo_exists() and win._search_changed())

    def _workspace_new_tool(self, event=None):
        """Ctrl+T in the workspace view: the "Open a tool" list (the same as double-clicking the desktop)."""
        view = self.workspace_view
        if self.layout != "workspace" or self.tool is not None or view is None or not view.winfo_ismapped():
            return None
        view.open_picker()
        return "break"

    def open_palette(self, event=None):
        """Ctrl+K: the command palette (pressing it again closes it)."""
        old = getattr(self, "_palette", None)
        if old is not None and old.top.winfo_exists():
            old.close()
        else:
            self._palette = palette.Palette(self)
        return "break"

    def release_user_data(self):
        """Let go of everything that is about to change: close kept tools, forget names/pictures/colours in
        memory and show the plain menu (which also stops animated backgrounds/icons from using their files)."""
        self.drop_all_kept()
        self.custom = {"names": {}, "icons": {}, "favorites": [], "hidden": [], "keep_open": [],
                       "keep_open_seen": [], "recent": [], "autolaunch": []}
        self.apply_keep_open_defaults()
        self.query = ""
        self.fav_only = False
        win = getattr(self, "_reorder", None)
        if win is not None and win.dlg.winfo_exists():
            win.dlg.destroy()
        self.mode, self.scheme, self.accent, self.scheme_color = "dark", "Default", "", ""
        self.text_color = ""
        self.rgb_sync()
        theme.set_text_scale(1.0)
        theme.apply_named_fonts(self.root)
        self._icons.clear()
        self._bg_loaded = (None, None)
        self.show_menu()
        self.root.update()

    def clear_user_data(self):
        """Forget names, pictures, background, favorites, colours and remembered tool settings."""
        self.release_user_data()
        system.wipe_user_data()
        self.refresh_badges()

    def reload_user_data(self):
        """Read the saved settings again (after Import) and show the menu the way they say."""
        self.drop_all_kept()
        win = getattr(self, "_reorder", None)
        if win is not None and win.dlg.winfo_exists():
            win.dlg.destroy()
        self._load_user_state(load_config())
        self.rgb_sync()
        theme.set_text_scale(self.text_scale)
        theme.apply_named_fonts(self.root)
        self._icons.clear()
        self._bg_loaded = (None, None)
        self.query = ""
        self._badge_ids = self._compute_badges()
        self.show_menu()
        self.root.update()
        self.mailwatch.sync()

    # ---------- screens ----------
    def clear(self):
        """Empty the window. A tool that is set to stay open is only hidden (it keeps running); the rest is closed."""
        self._note_left(self.tool)
        self.tool = None
        self.current_entry = None
        self.grid_widget = None
        kept = {id(t) for t in self.kept.values() if self._tool_alive(t)}
        if self.workspace_view is not None:                    # the workspace desktop keeps its windows while hidden
            try:
                self.workspace_view.place_forget()
            except tk.TclError:
                self.workspace_view = None
        self.body_area = None
        for child in self.container.winfo_children():
            if id(child) in kept:
                child.pack_forget()
            else:
                child.destroy()
        for eid in [k for k, t in self.kept.items() if not self._tool_alive(t)]:
            self.kept.pop(eid, None)

    def leave_refused(self):
        """True when the tool on screen can't be left right now (the earthquake is happening). The tool says why."""
        tool = getattr(self, "tool", None)
        check = getattr(tool, "leave_locked", None)
        if check is None:
            return False
        try:
            locked = bool(check())
        except Exception:                                    # noqa: BLE001 - a tool that can't say can always be left
            return False
        if locked:
            try:
                tool.leave_refused()
            except Exception:                                # noqa: BLE001
                pass
        return locked

    def show_menu(self):
        if self.leave_refused():
            return
        self._abandon_pick()
        self.clear()
        self.query = ""
        self.plugins_refresh(redraw=False)                     # a plugin dropped into the folder shows up
        self.root.title("Toolbox")
        self.secrets.screen_changed()
        if killswitch.configured():
            killswitch.check_async()        # start-up and every return to the home screen

        bar = tk.Frame(self.container)
        bar.pack(fill="x", padx=16, pady=(12, 0))
        self.title_bar = TitleBar(bar, self.secrets)            # "Toolbox by Pred", a label per letter
        self.title_bar.pack(side="left")
        self.version_label = tk.Label(bar, text=f"v{VERSION}", font=("Segoe UI", 10), fg="#666666")
        self.version_label.pack(side="left", padx=(8, 0), anchor="s", pady=(0, 3))
        self.version_label.bind("<Triple-Button-1>", lambda e: self.open_testers())
        self._gear = tk.Button(bar, text="\u2699", font=("Segoe UI Symbol", 14), padx=8, pady=0,
                               command=self.open_settings)
        self._gear.pack(side="right")
        self._feedback_btn = tk.Button(bar, text="\U0001F4AC  Feedback", font=("Segoe UI", 10), padx=8, pady=2,
                                       command=self.open_feedback)
        self._feedback_btn.pack(side="right", padx=(0, 8))
        self._tutorial_btn = tk.Button(bar, text="\U0001F6E0  Build a tool", font=("Segoe UI", 10), padx=8, pady=2,
                                       command=self.open_tutorial)
        self._tutorial_btn.pack(side="right", padx=(0, 8))
        self._import_btn = tk.Button(bar, text="\U0001F4E5  Import new tools", font=("Segoe UI", 10), padx=8, pady=2,
                                     command=self.open_import_panel)
        self._jobs_btn = tk.Button(bar, text="\u23F3  Jobs", font=("Segoe UI", 10), padx=8, pady=2, command=self.open_jobs)
        self._jobs_btn.pack(side="right", padx=(0, 8))
        self.update_jobs_button()
        self.update_import_button()
        self.clock_box = ClockBox(bar, on_click=self.open_stopwatch)       # fills the gap in the middle
        self.clock_label = self.clock_box.clock
        controls = tk.Frame(self.container)             # second row: view / arrange / background buttons
        controls.pack(fill="x", padx=16, pady=(8, 0))
        self._bg_button = tk.Button(controls, text="\U0001F5BC  Background ▾", font=("Segoe UI", 10),
                                    padx=10, pady=3, command=self.background_menu)
        self._bg_button.pack(side="left", padx=(0, 8))
        self._fav_button = tk.Button(controls, text="", font=("Segoe UI", 10), padx=10, pady=3,
                                     command=self.toggle_fav_only)
        self._layout_button = tk.Button(controls, text="", font=("Segoe UI", 10), padx=10, pady=3,
                                        command=self.toggle_layout)
        self._layout_button.pack(side="left", padx=(0, 8))
        self._search_button = tk.Button(controls, text="", font=("Segoe UI", 10), padx=10, pady=3,
                                        command=self.toggle_search)
        self._search_button.pack(side="left", padx=(0, 8))
        self._reorder_button = tk.Button(controls, text="\u21C5  Reorder", font=("Segoe UI", 10),
                                         padx=10, pady=3, command=self.open_reorder)
        self._reorder_button.pack(side="left", padx=(0, 8))
        WidgetTip(self._reorder_button, REORDER_TIP, lambda: self.pal)
        self._hidden_button = tk.Button(controls, text="", font=("Segoe UI", 10), padx=10, pady=3,
                                        command=self.unhide_menu)
        self.update_layout_button()
        self.update_search_button()
        self.update_fav_button()
        self.update_hidden_button()
        self._hint_label = tk.Label(self.container, text=HINT, font=("Segoe UI", 9), fg="#666666", anchor="w")
        self._hint_label.pack(fill="x", padx=18, pady=(8, 0))
        self._header_rows = (bar, controls, self._hint_label)
        self.body_area = tk.Frame(self.container)
        self.body_area.pack(fill="both", expand=True, padx=8, pady=(10, 8))
        self._build_taskbar()
        self.apply_layout_controls()
        self._build_body()
        self.apply_theme()

    # ---------- the quick launcher (Alt + Shift + T in any program; see quick_launcher.py) ----------
    def quick_enabled(self):
        return bool(system.get_setting(quick_launcher.SETTING_ON, True))

    def quick_combo(self):
        return quick_launcher.clean_combo(system.get_setting(quick_launcher.SETTING_COMBO, None))

    def start_quick_keys(self):
        """Starts watching for the shortcut (Windows; elsewhere only when TOOLBOX_QUICK_KEYS is set, so tests never grab a keyboard)."""
        self.quick_keys.apply(self.quick_combo())
        if not self.quick_enabled():
            self.quick_keys.stop()
            return False
        if sys.platform != "win32" and not os.environ.get("TOOLBOX_QUICK_KEYS"):
            return False
        return self.quick_keys.start()

    def _start_quick_keys_safely(self):
        try:
            self.start_quick_keys()
        except Exception:                                    # noqa: BLE001 - the shortcut is a bonus, never a reason not to start
            log_error("quick keys")

    def set_quick(self, on=None, combo=None):
        """Settings: switch the shortcut on/off and/or give it other keys."""
        if on is not None:
            system.set_setting(quick_launcher.SETTING_ON, bool(on))
        if combo is not None:
            system.set_setting(quick_launcher.SETTING_COMBO, quick_launcher.clean_combo(combo))
        return self.start_quick_keys()

    def quick_tools(self):
        out = []
        for entry in self.ordered_tools():
            if self.is_hidden(entry) or self.is_disabled(entry) or entry.get("widget"):
                continue
            colors = entry.get("colors")
            color = colors[0] if isinstance(colors, (list, tuple)) and colors and isinstance(colors[0], str) else ""
            out.append({"id": entry_id(entry), "title": self.title_for(entry), "desc": entry.get("desc", ""),
                        "keywords": entry.get("keywords", "") + " " + entry["name"] + " " + entry.get("short", ""), "color": color})
        return out

    def quick_rates(self):
        r = getattr(self, "_quick_rates", None)
        if r is None:
            path = str(core.DATA_DIR / "calculator" / "rates.json")
            r = self._quick_rates = calc_engine.Rates(path)             # (what the Calculator saved last; else the built-in table)
        return r

    def quick_bar(self):
        """Opens the search bar (a second press of the shortcut closes it)."""
        bar = getattr(self, "_quick_bar", None)
        if bar is not None and not bar.closed:
            bar.close()
            return None
        search = quick_launcher.Search(self.quick_tools, self.quick_rates(), lambda: list(self.custom.get("recent", [])))
        self._quick_bar = quick_launcher.QuickBar(self.root, search, self.pal, {
            "open": self.quick_open, "command": self.quick_command, "copy": self.quick_copy})
        return self._quick_bar

    def quick_open(self, eid):
        self.show_window()
        self.open_by_id(eid)

    def quick_copy(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()

    def quick_command(self, name):
        if name == "settings":
            self.show_window()
            self.open_settings()
        elif name == "menu":
            self.show_window()
            self.return_to_menu()
        elif name == "stopwatch":
            self.open_stopwatch()
        elif name == "quit":
            self.quit()

    def open_stopwatch(self):
        """A click on the clock: a stopwatch window (one at a time; closing it resets it)."""
        win = getattr(self, "_stopwatch", None)
        if win is not None and win.alive():
            win.lift()
            return
        count_open()
        self.ach.event("stopwatch")
        self._stopwatch = StopwatchWindow(self.root, self.apply_theme)
        box = getattr(self, "clock_box", None)
        if box is not None and box.winfo_exists():
            box.refresh_hint()                  # gone for good after the first click

    def refresh_clock(self):
        """The clock settings changed (Settings > Appearance)."""
        for box in (getattr(self, "clock_box", None), getattr(self, "tb_clock_box", None)):
            try:
                if box is not None and box.winfo_exists():
                    box.clock.apply_cfg()
                    apply_theme_tree(box, self.pal)
            except tk.TclError:
                pass

    def open_testers(self, parent=None):
        dlg = getattr(self, "_testers", None)
        if dlg is not None and dlg.winfo_exists():
            dlg.lift()                 # already open - don't stack a second one
            return
        self._testers = show_testers(parent or self.root, self.apply_theme, on_admin=self.open_admin)

    def open_admin(self):
        """Triple-click on the version in the testers window: password, then the admin window."""
        win = getattr(self, "_admin", None)
        if win is not None and win.dlg.winfo_exists():
            win.dlg.lift()
            return
        parent = getattr(self, "_testers", None)
        parent = parent if parent is not None and parent.winfo_exists() else self.root
        if killswitch.ask_password(parent, self.apply_theme):
            self.admin_bypass = True           # the administrator's own copy is never closed by the whole-program switch
            testers = getattr(self, "_testers", None)
            if testers is not None and testers.winfo_exists():
                testers.destroy()              # the testers window has done its job
            self._admin = killswitch.AdminWindow(self)

    def _first_open_tips(self, tool, entry, eid, title):
        """The tour of a tool that was just opened for the first time (a few small cards, with a Skip button)."""
        try:
            if self.tool is tool and tool.winfo_exists():
                tool_tips.maybe_show(self, tool, entry, eid, title)
        except tk.TclError:
            pass

    def open_entry(self, entry):
        if entry.get("folder"):
            if self.layout == "list":
                self.toggle_folder(entry["folder"])
            else:
                grid = self.grid_widget
                self.open_folder(entry["folder"], origin=grid.tile_origin(entry_id(entry)) if grid is not None else None)
            return
        if entry.get("widget"):
            self.widget_open(entry)
            return
        if self.leave_refused():
            return
        if not self.adult_allowed(entry):
            return
        if self.is_disabled(entry):
            messagebox.showinfo(self.title_for(entry), self.disabled_notice(entry), parent=self.root)
            return
        eid = entry_id(entry)
        self.ach.tool_opened(eid)
        if news.mark_seen(eid):                              # its blue star goes (the menu is drawn again when it comes back)
            pass
        self.secrets.screen_changed()
        pick = getattr(self, "_pick", None)
        if pick and eid not in (entry_id(pick["entry"]), "MP3 Player"):
            self._abandon_pick()                                 # went somewhere else instead of choosing a song
        if self.layout == "workspace":
            return self._open_in_workspace(entry)
        again = self.kept.get(eid)
        if again is not None and not self._tool_alive(again):
            self.kept.pop(eid, None)
            again = None
        self.clear()
        last = self._last_entry
        if last is not None and entry_id(last) != entry_id(entry):
            self._history = [last] + [h for h in self._history if entry_id(h) not in (entry_id(last), entry_id(entry))]
            del self._history[SWAP_KEEP:]
        else:
            self._history = [h for h in self._history if entry_id(h) != entry_id(entry)]
        self._prev_entry = self._history[0] if self._history else None   # what was used before this one
        self._last_entry = entry
        self.current_entry = entry
        title = self.title_for(entry)
        self.root.title(f"Toolbox - {title}")
        if again is not None:                                # it was left running: show it again as it was
            tool = again
            if eid in self.recent_hold:
                self.recent_hold[eid] = None                 # it is on screen again: its waiting time starts over later
                self.recent_saving.discard(eid)
        else:
            tool = entry["cls"](self.container, on_back=self.show_menu)
            tool.keep_open_request = lambda on=True, e=entry: self.set_keep_open(e, on)
            if entry.get("tab"):                             # opened from its own tile: just that one tab
                tool.show_only_tab(entry["tab"])
            if self.is_keep_open(entry):
                tool.keep_alive = True
                self.kept[eid] = tool
            elif self.recent_keep_settings()["on"]:
                tool.keep_alive = True                       # goes behind the menu for a while instead of closing
                self.kept[eid] = tool
                self.recent_hold[eid] = None
        tool.pack(fill="both", expand=True)
        self.tool = tool
        self._opened_tool = tool
        self.root.after(450, lambda t=tool, e=entry, i=eid, n=title: self._first_open_tips(t, e, i, n))
        self._note_recent(entry)
        if hasattr(tool, "title_label"):
            tool.title_label.configure(text=title)
        self.install_swap_button(tool)
        self.apply_theme()
        if hasattr(tool, "apply_theme_extras"):
            tool.apply_theme_extras(self.pal)
        self.push_tab_locks()

    # ---------- workspace mode: tools open as windows on a desktop ----------
    def _open_in_workspace(self, entry):
        view = self.workspace_view
        if self.grid_widget is None or view is None or self.grid_widget is not view:
            self.show_menu()                                     # the desktop is not on screen: bring it up first
            view = self.workspace_view
        win = view.open_entry(entry) if view is not None else None
        if win is None:
            self._opened_tool = None
        return win

    def note_workspace_open(self, entry, tool):
        """A window was opened on the desktop: remember it as recently used (tray menu) and as the tool just opened."""
        self._opened_tool = tool
        self._note_recent(entry)

    def setup_workspace_tool(self, tool, entry):
        """Give a tool in a workspace window what open_entry gives a full-screen one: its theme and switched-off tabs."""
        if tool is None:
            return
        if hasattr(tool, "apply_locks"):
            tool.apply_locks(self.tab_locks(entry))
        self.apply_theme(tool)
        if hasattr(tool, "apply_theme_extras"):
            tool.apply_theme_extras(self.pal)

    def apply_workspace_theme(self):
        view = self.workspace_view
        if view is None:
            return
        try:
            view.restyle(self.pal)
            for tool in view.all_tools():
                if hasattr(tool, "apply_theme_extras"):
                    tool.apply_theme_extras(self.pal)
        except tk.TclError:
            pass

    # ---------- the quick-swap button (top right of every tool) ----------
    def swap_targets(self):
        """The tools the quick-swap buttons would open: up to SWAP_SHOWN of the tools used before this one, most recent
        first (skipping any that are switched off or not allowed right now)."""
        cur = self.current_entry
        out = []
        for e in self._history:
            if cur is not None and entry_id(e) == entry_id(cur):
                continue
            if self.is_disabled(e) or not self.adult_allowed(e):
                continue
            out.append(e)
            if len(out) >= SWAP_SHOWN:
                break
        return out

    def swap_target(self):
        """The first (most recent) swap target, or None."""
        found = self.swap_targets()
        return found[0] if found else None

    def install_swap_button(self, tool):
        """(Re)build the little buttons in the tool's header: one per recently used tool (the last three, side by
        side, newest nearest the edge), each showing that tool's icon; a click swaps straight to it."""
        for old in getattr(tool, "_swap_btns", []) or ([getattr(tool, "_swap_btn", None)] if getattr(tool, "_swap_btn", None) else []):
            try:
                old.destroy()
            except tk.TclError:
                pass
        tool._swap_btn, tool._swap_btns = None, []
        bar = getattr(tool, "top_bar", None)
        targets = self.swap_targets()
        if bar is None or not targets:
            return None
        for target in targets:                               # first packed = rightmost = the most recent
            icon = self.tool_icon(target, dpi.px(28))
            image = getattr(icon, "frames", [icon])[0] if icon is not None else None
            title = self.title_for(target)
            btn = tk.Button(bar, command=lambda t=target: self.open_entry(t), relief="flat", bd=0, cursor="hand2",
                            padx=4, pady=2, takefocus=0, **({"image": image} if image is not None
                                                              else {"text": title[:1].upper(), "width": 2}))
            btn.image = image                                # Tk forgets a picture nobody holds on to
            btn.pack(side="right", padx=(0, 2))
            btn._swap_target = target
            WidgetTip(btn, f"Swap to {title}", lambda: self.pal)
            tool._swap_btns.append(btn)
        tool._swap_btn = tool._swap_btns[0]
        return tool._swap_btn


def set_window_icon(root):
    """Give every Toolbox window (and its taskbar button) the Toolbox icon instead of Tk's default feather.
    The picture is drawn here at several sizes, so it doesn't depend on any file being found."""
    try:
        from PIL import ImageTk
        from toolbox_app.appicon import make_icon
        root._toolbox_icons = [ImageTk.PhotoImage(make_icon(n, santa=True)) for n in (16, 32, 48, 64)]
        root.iconphoto(True, *root._toolbox_icons)
        return
    except Exception:                       # noqa: BLE001 - fall back to the bundled .ico below
        pass
    if sys.platform.startswith("win"):
        for base in (getattr(sys, "_MEIPASS", None), os.path.dirname(sys.executable)):
            path = os.path.join(base, "toolbox.ico") if base else ""
            if path and os.path.isfile(path):
                try:
                    root.iconbitmap(default=path)
                    return
                except tk.TclError:
                    pass


def admin_bypass_ok(root):
    """`Toolbox.exe --admin` while the whole program is switched off: the admin password lets this one run start."""
    root.attributes("-alpha", 0.0)          # the password prompt needs a (see-through) window to hang on
    root.geometry("1x1+200+200")
    root.deiconify()
    root.update()
    try:
        return killswitch.ask_password(root, lambda w: apply_theme_tree(w, PALETTES["dark"]))
    finally:
        root.withdraw()
        root.attributes("-alpha", 1.0)


def locked_file_arg(argv):
    """The .tbxlock file this copy was started for ('--open-locked <file>', or just the file as Windows passes
    it), as a full path; None if there is none."""
    args = list(argv[1:])
    cand = None
    if "--open-locked" in args:
        at = args.index("--open-locked")
        cand = args[at + 1] if at + 1 < len(args) else None
    else:
        cand = next((a for a in args if not a.startswith("--") and a.lower().endswith(system.LOCK_EXT)), None)
    if not cand or not cand.lower().endswith(system.LOCK_EXT):
        return None
    return os.path.abspath(cand)


def lock_file_arg(argv):
    """'--lock <file or folder>' (what the right-click "Lock with password" runs) as a full path, or None."""
    args = list(argv[1:])
    if "--lock" not in args:
        return None
    at = args.index("--lock")
    if at + 1 >= len(args) or not args[at + 1]:
        return None
    return os.path.abspath(args[at + 1])


def tool_file_arg(argv):
    """'--tool <tool id> <file>' (what the right-click Toolbox menu runs) as (tool id, full path), or None."""
    args = list(argv[1:])
    if "--tool" not in args:
        return None
    at = args.index("--tool")
    if at + 2 >= len(args):
        return None
    return args[at + 1], os.path.abspath(args[at + 2])


def tool_files_arg(argv):
    """'--tool <tool id> <file> [<file> ...]' as (tool id, [full paths]), or None."""
    from toolbox_app import toolfiles
    tool_id, paths = toolfiles.tool_args(argv)
    return (tool_id, paths) if tool_id and paths else None


MODLINK_FILE = "file!"                      # in place of a link too long for the message to the running copy: the link is in a small file


def _stash_path():
    return core.DATA_DIR / "pending_modlink.txt"


def stash_long_link(link, limit=500):
    """A link as it travels to a running copy of the Toolbox (messages are short): long links go through a file."""
    if len(link) <= limit:
        return link
    try:
        _stash_path().parent.mkdir(parents=True, exist_ok=True)
        _stash_path().write_text(link, encoding="utf-8")
    except OSError:
        return link[:limit]
    return MODLINK_FILE


def take_stashed_link():
    path = _stash_path()
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    try:
        path.unlink()
    except OSError:
        pass
    return text


def main():
    # A windowed .exe has no console; make sure libraries can still "print".
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    dpi.enable(dpi.setting_on())            # sharp text on 4K screens: before the first window is made
    autostart = "--autostart" in sys.argv
    open_id = None                          # "--open <tool id>": a desktop shortcut that opens one tool directly
    if "--open" in sys.argv:
        at = sys.argv.index("--open")
        open_id = sys.argv[at + 1] if at + 1 < len(sys.argv) else None
    from toolbox_app import shareopen
    share_link = shareopen.share_arg(sys.argv)   # a toolbox://share link (QR code of a file share)
    mod_link = shareopen.mod_link_arg(sys.argv)  # a link for the Mod manager (--mod-link, or a toolbox://modpack link)
    if not mod_link and share_link.lower().startswith("toolbox://modpack"):
        mod_link, share_link = share_link, ""
    if share_link:
        open_id = "share:" + share_link
    elif mod_link:
        open_id = "modlink:" + stash_long_link(mod_link)
    lock_path = locked_file_arg(sys.argv)     # a double-clicked .tbxlock file
    if lock_path:                           # only the small password window: no Toolbox behind it
        from toolbox_app import lockwindow
        lockwindow.run(lock_path)
        return
    new_lock = lock_file_arg(sys.argv)        # right-click > Lock with password: only the small lock window
    if new_lock:
        from toolbox_app import lockwindow
        lockwindow.run_lock(new_lock)
        return
    tool_file = tool_files_arg(sys.argv)      # the file(s) sent from the right-click Toolbox menu
    if not system.become_only_instance(wake=not autostart, open_id=open_id, tool_file=tool_file):
        return                              # Toolbox is already running (it has been brought to the front)
    safemode.init(sys.argv)                 # --safe-mode, "Restart in Safe Mode", or after failed starts
    if not system.get_setting("lazy_loading", False):
        from toolbox_app import registry
        registry.load_all()                 # the normal way: all tools are loaded now, so opening one never waits
    system.refresh_autostart()
    firstrun.migrate()                      # someone who used an older version doesn't get the first-run window
    system.refresh_icon_cache_once(VERSION)           # stale icons in the taskbar / shortcuts after an update
    root = tk.Tk()
    i18n.install()                          # the language chosen in Settings (English until then)
    i18n.set_language(system.get_setting("language", i18n.system_language()))
    dpi.apply(root)
    set_window_icon(root)
    bypass = False
    reason = killswitch.boot_gate()
    if reason is not None:                  # the whole program is switched off: say why, then close
        root.withdraw()
        bypass = "--admin" in sys.argv and admin_bypass_ok(root)
        if not bypass:
            messagebox.showinfo("Toolbox", killswitch.closed_text(reason), parent=root)
            root.destroy()
            return
    app = Launcher(root)
    if not safemode.active():
        root.after(2500, app.ensure_context_menu)
        root.after(1200, app.launch_at_start)
    root.after(1500, app.start_webcam_check)                                # no webcam plugged in: the Webcam Filters tile is left out
    threading.Thread(target=update.cleanup_temp, daemon=True).start()     # installers left in %TEMP% by earlier updates
    threading.Thread(target=lambda: __import__("toolbox_app.silly_more", fromlist=["x"]).purge_stale(), daemon=True).start()  # Silly videos a crash left in %TEMP%
    app.admin_bypass = bypass
    if bypass:
        root.deiconify()
    if autostart and system.get_setting("tray", False) and app.show_tray():
        root.withdraw()                     # started with Windows: wait quietly in the tray
    elif tool_file:
        root.after(60, lambda: app.open_files_in_tool(*tool_file))   # straight into the tool, with the file(s) in it
    elif open_id:
        root.after(60, lambda: app.open_by_id(open_id))     # straight into the tool, no intro in the way
    else:
        root.after(80, app.play_intro)      # the little opening animation + jingle
    if not (autostart and system.get_setting("tray", False)):
        root.after(100, app.window_keeper.apply_zoom)
    root.mainloop()
    safemode.mark_healthy()                 # it was closed normally
    if getattr(app, "restart_requested", False):
        system.release_instance()
        if app.restart_requested == "admin":
            from toolbox_app import clipper_engine
            if clipper_engine.relaunch_as_admin():       # Windows asked for the OK (UAC): the new copy runs with administrator rights
                return
        program, args = system.app_launch_parts()
        try:
            subprocess.Popen([program] + ([args.strip('"')] if args else []), close_fds=True,
                             creationflags=0x00000008 | 0x00000200 if os.name == "nt" else 0)
        except OSError:
            pass
