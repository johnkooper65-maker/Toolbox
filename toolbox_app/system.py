"""Things that touch the operating system: start with Windows, system tray, one-instance lock,
and wiping the saved user data."""
import base64
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from toolbox_app import core
from toolbox_app.core import CONFIG_PATH, DATA_DIR, load_config, save_config

IS_WIN = sys.platform.startswith("win")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Toolbox"
PORT = 47653                       # local port used so a second copy can wake the first one
requests = queue.Queue()           # "show" / "quit" requests from the tray and from other copies


# ------------------------------------------------------------------ settings (saved in the config file)
def get_settings():
    """The settings dict, shared with the memory copy: read it, never change it (set_setting() does the changing)."""
    cfg = core.peek_config().get("settings")
    return cfg if isinstance(cfg, dict) else {}


def get_setting(key, default=False):
    from toolbox_app import safemode               # Safe Mode answers for the background features it holds back
    held, value = safemode.override(key)
    if held:
        return value
    return get_settings().get(key, default)


def set_setting(key, value):
    save_config({"settings": {**get_settings(), key: value}})


# ------------------------------------------------------------------ start with Windows
def app_command():
    """The command Windows should run at login."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --autostart'
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    main_py = Path(__file__).resolve().parent.parent / "main.py"
    return f'"{pythonw if pythonw.exists() else exe}" "{main_py}" --autostart'


def autostart_supported():
    return IS_WIN


APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
_APPROVED_ON = bytes([2, 0, 0, 0]) + bytes(8)       # what Windows itself writes when a start-up app is switched on


def autostart_registered():
    """Is there a Toolbox entry in the Run list at all?"""
    if not IS_WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except OSError:
        return False


def autostart_blocked():
    """Windows has its own on/off switch for every start-up app (Task Manager > Start-up apps, Settings > Apps >
    Start-up). When it was switched off there, the entry stays in the Run list but Windows never starts it."""
    if not IS_WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APPROVED_KEY) as k:
            data, _kind = winreg.QueryValueEx(k, RUN_NAME)
    except OSError:
        return False
    return bool(data) and (data[0] & 1) == 1       # an odd first byte = switched off


def get_autostart():
    """True only when Windows will really start Toolbox at login."""
    return autostart_registered() and not autostart_blocked()


def set_autostart(on, approve=True):
    if not IS_WIN:
        raise OSError("Starting with Windows only works on Windows.")
    import winreg
    if on:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, app_command())
        if approve:                      # also clear Windows' own "disabled" mark, or the entry would do nothing
            try:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, APPROVED_KEY) as k:
                    winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_BINARY, _APPROVED_ON)
            except OSError:
                pass
    else:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, RUN_NAME)
        except OSError:
            pass
        try:                             # drop Windows' own note about it as well
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APPROVED_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, RUN_NAME)
        except OSError:
            pass


def refresh_autostart():
    """If it's on, make sure it points at the program that is running now (after a reinstall/move). A start-up entry
    the person switched off in Windows stays off."""
    try:
        if IS_WIN and autostart_registered():
            set_autostart(True, approve=False)
    except OSError:
        pass


# ------------------------------------------------------------------ tray icon
def refresh_icon_cache():
    """Ask Windows to forget its saved copies of icons, so the taskbar / shortcuts / Explorer show the current
    Toolbox icon instead of an old one it remembered."""
    if not IS_WIN:
        return
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)     # SHCNE_ASSOCCHANGED: refresh all icons
    except Exception:  # noqa: BLE001
        pass
    try:
        import subprocess
        subprocess.Popen(["ie4uinit.exe", "-show"], creationflags=0x08000000, close_fds=True)   # no window
    except Exception:  # noqa: BLE001
        pass


def refresh_icon_cache_once(version):
    """Do the above once after each new version is first started."""
    if get_setting("icon_refreshed", "") != version:
        refresh_icon_cache()
        set_setting("icon_refreshed", version)


def tray_available():
    import importlib.util
    try:
        return importlib.util.find_spec("pystray") is not None
    except Exception:  # noqa: BLE001
        return False


def tray_labels(head, items):
    """What the tray menu shows between 'Open Toolbox' and 'Quit': [(label, tool id or None)].
    A heading (not clickable), then one line per tool. '&' is doubled because Windows reads it as a shortcut key."""
    out = []
    if head and items:
        out.append((head, None))
        out += [(label.replace("&", "&&"), eid) for label, eid in items]
    return out


NOTIFY_KEY = "Control Panel\\NotifyIconSettings"


def promote_tray_icon(exe=None, winreg_mod=None):
    """Ask Windows to show Toolbox's tray icon next to the clock instead of hiding it behind the little arrow.
    Windows keeps that choice per program in HKEY_CURRENT_USER\\Control Panel\\NotifyIconSettings\\<id>\\IsPromoted;
    an entry only exists after the icon has been shown once, so callers try a few times. Returns how many entries
    were changed (0 on older Windows that has no such list, or when the icon isn't registered yet)."""
    w = winreg_mod
    if w is None:
        if not IS_WIN:
            return 0
        import winreg as w
    exe = os.path.normcase(os.path.abspath(exe or sys.executable))
    changed = 0
    try:
        base = w.OpenKey(w.HKEY_CURRENT_USER, NOTIFY_KEY)
    except OSError:
        return 0
    with base:
        i = 0
        while True:
            try:
                name = w.EnumKey(base, i)
            except OSError:
                break
            i += 1
            try:
                with w.OpenKey(base, name, 0, w.KEY_READ | w.KEY_SET_VALUE) as k:
                    path = w.QueryValueEx(k, "ExecutablePath")[0]
                    if os.path.normcase(os.path.abspath(str(path))) != exe:
                        continue
                    try:
                        if int(w.QueryValueEx(k, "IsPromoted")[0]) == 1:
                            continue
                    except OSError:
                        pass
                    w.SetValueEx(k, "IsPromoted", 0, w.REG_DWORD, 1)
                    changed += 1
            except OSError:
                continue
    return changed


def promote_tray_icon_soon(delays=(1.5, 4.0, 9.0)):
    """Try promote_tray_icon a few times shortly after the icon appears (Windows registers it a moment later)."""
    if not IS_WIN or not getattr(sys, "frozen", False) or not get_setting("tray_pinned", True):
        return

    def run():
        for d in delays:
            time.sleep(d)
            try:
                if promote_tray_icon():
                    return
            except Exception:                                    # noqa: BLE001
                return
    threading.Thread(target=run, daemon=True).start()


class Tray:
    """A notification-area icon that is only there while the window is hidden. Right-click it for the menu:
    Open Toolbox, your favorite tools (or the last 3 you used when nothing is a favorite), Quit."""

    def __init__(self):
        self.icon = None

    @staticmethod
    def _opener(eid):
        return lambda icon, item: requests.put("open:" + eid)

    @staticmethod
    def _request(msg):
        return lambda icon, item: requests.put(msg)

    def build_menu(self, head="", items=(), game_items=()):
        """game_items: [(label or a function that returns the label, request)] - the lines for the game that is running,
        shown above 'Open Toolbox'. A request with a label of None is a (greyed out) heading."""
        import pystray
        entries = []
        if game_items:
            for label, req in game_items:
                if req is None:
                    entries.append(pystray.MenuItem(label, None, enabled=False))
                elif isinstance(req, (list, tuple)):                 # a sub-menu: [(label, request)]
                    entries.append(pystray.MenuItem(label, pystray.Menu(
                        *[pystray.MenuItem(sub, self._request(r)) for sub, r in req])))
                else:
                    entries.append(pystray.MenuItem(label, self._request(req)))
            entries.append(pystray.Menu.SEPARATOR)
        entries.append(pystray.MenuItem("Open Toolbox", lambda icon, item: requests.put("show"), default=True))
        lines = tray_labels(head, items)
        if lines:
            entries.append(pystray.Menu.SEPARATOR)
            for label, eid in lines:
                if eid is None:
                    entries.append(pystray.MenuItem(label, None, enabled=False))
                else:
                    entries.append(pystray.MenuItem(label, self._opener(eid)))
        entries.append(pystray.Menu.SEPARATOR)
        entries.append(pystray.MenuItem("Quit", lambda icon, item: requests.put("quit")))
        return pystray.Menu(*entries)

    def update(self, head="", items=(), game_items=()):
        """Swap the menu of the icon that is showing."""
        if self.icon is None:
            return False
        try:
            self.icon.menu = self.build_menu(head, items, game_items)
            self.icon.update_menu()
            return True
        except Exception:  # noqa: BLE001
            return False

    def notify(self, message, title="Toolbox"):
        """A small pop-up above the tray icon."""
        if self.icon is None:
            return False
        try:
            self.icon.notify(message, title)
            return True
        except Exception:  # noqa: BLE001
            return False

    def show(self, head="", items=(), game_items=None):
        if self.icon is not None:
            if game_items is not None:
                self.update(head, items, game_items)
            return True
        try:
            import pystray
            from toolbox_app.appicon import make_icon
            menu = self.build_menu(head, items, game_items or ())
            self.icon = pystray.Icon("Toolbox", make_icon(64, santa=True), "Toolbox", menu)
            icon = self.icon
            # pystray starts its thread as a normal (non-daemon) one, and such a thread keeps a Python program alive after its
            # window is gone. The icon's thread must never decide when Toolbox ends.
            icon._run_detached = lambda: threading.Thread(target=icon._run, daemon=True).start()
            icon.run_detached()
            promote_tray_icon_soon()                      # pinned next to the clock, not behind the arrow
            return True
        except Exception:  # noqa: BLE001
            self.icon = None
            return False

    def hide(self):
        icon, self.icon = self.icon, None
        if icon is not None:
            try:
                icon.stop()
            except Exception:  # noqa: BLE001
                pass


# ------------------------------------------------------------------ only one copy at a time
_server = None


MAX_MESSAGE = 700                  # longest message a running copy accepts ("open:" + a tool id, "openlock:" + a path)


def _tell_running(message):
    """Send a message to an already-running copy. True if one answered."""
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=1.0) as c:
            c.sendall(message.encode())
            c.settimeout(2.0)
            return c.recv(8) == b"ok"
    except OSError:
        return False


def release_instance():
    """Let go of the 'only one Toolbox' port (before starting Toolbox again from itself)."""
    global _server
    srv, _server = _server, None
    if srv is not None:
        try:
            srv.close()
        except OSError:
            pass


def become_only_instance(wake=True, open_id=None, lock_path=None, tool_file=None):
    """True if we are the first copy (and should run). False if another copy is already running
    (it is brought to the front, unless wake=False; with open_id it also opens that tool, with lock_path it
    also opens that .tbxlock file in the File Encryptor, with tool_file=(tool id, file or [files]) it opens that tool with
    the file(s) in it: the right-click Toolbox menu)."""
    global _server
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        srv.bind(("127.0.0.1", PORT))
        srv.listen(5)
    except OSError:
        srv.close()
        if tool_file and not isinstance(tool_file[1], str):
            paths = list(tool_file[1])
            if len(paths) == 1:
                message = ("openfile:" + tool_file[0] + "|" + str(paths[0]))[:MAX_MESSAGE]
            else:                                              # many files: the list travels in a small file
                from toolbox_app import toolfiles
                try:
                    message = ("openfiles:" + tool_file[0] + "|" + toolfiles.stash(paths))[:MAX_MESSAGE]
                except OSError:
                    message = ("openfile:" + tool_file[0] + "|" + str(paths[0]))[:MAX_MESSAGE]
        elif tool_file:
            message = ("openfile:" + tool_file[0] + "|" + tool_file[1])[:MAX_MESSAGE]
        elif lock_path:
            message = "openlock:" + lock_path[:MAX_MESSAGE - 10]
        else:
            message = ("open:" + open_id[:MAX_MESSAGE - 6]) if open_id else ("show" if wake else "ping")
        return not _tell_running(message)                       # nobody answered -> run anyway
    _server = srv

    def serve():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            with conn:
                try:
                    conn.settimeout(2.0)
                    msg = conn.recv(MAX_MESSAGE).decode(errors="ignore").strip()
                    if msg in ("show", "quit") or msg.startswith(("open:", "openlock:", "openfile:", "openfiles:")):
                        requests.put(msg)
                    if msg in ("show", "quit", "ping") or msg.startswith(("open:", "openlock:", "openfile:", "openfiles:")):
                        conn.sendall(b"ok")
                except OSError:
                    pass

    threading.Thread(target=serve, daemon=True).start()
    return True


# ------------------------------------------------------------------ double-click a .tbxlock file to open it here
LOCK_EXT = ".tbxlock"
LOCK_PROGID = "Toolbox.LockedFile"
LOCK_NOTIFY = 0x08000000           # SHCNE_ASSOCCHANGED: tell Explorer the file types changed


def lock_open_command():
    """The command Windows runs when a .tbxlock file is double-clicked."""
    target, args = app_launch_parts()
    return f'"{target}" ' + (args + " " if args else "") + '--open-locked "%1"'


def lock_assoc_keys(command=None, icon=None):
    """[(key path under HKEY_CURRENT_USER, default value)] that make .tbxlock files open with Toolbox. Everything
    is under Software\\Classes of the current user, so no administrator rights are needed."""
    command = command or lock_open_command()
    if icon is None:
        try:
            from toolbox_app import filetypes
            icon = filetypes.ensure_icon("lock")           # the purple padlock page, so locked files stand out
        except Exception:                                  # noqa: BLE001
            icon = None
    icon = icon or (str(sys.executable) + ",0")
    base = "Software\\Classes\\" + LOCK_PROGID
    return [("Software\\Classes\\" + LOCK_EXT, LOCK_PROGID), (base, "Toolbox locked file"),
            (base + "\\DefaultIcon", icon), (base + "\\shell", ""), (base + "\\shell\\open", ""),
            (base + "\\shell\\open\\command", command)]


def _notify_assoc():
    if not IS_WIN:
        return
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(LOCK_NOTIFY, 0, None, None)
    except Exception:                                            # noqa: BLE001
        pass


def lock_assoc_state(winreg_mod=None):
    """'ours' (double-click opens it in Toolbox), 'other' (another program has the file type) or 'none'."""
    w = winreg_mod
    if w is None:
        if not IS_WIN:
            return "none"
        import winreg as w
    try:
        with w.OpenKey(w.HKEY_CURRENT_USER, "Software\\Classes\\" + LOCK_EXT) as k:
            prog = w.QueryValueEx(k, "")[0]
    except OSError:
        return "none"
    if prog != LOCK_PROGID:
        return "other" if prog else "none"
    try:
        with w.OpenKey(w.HKEY_CURRENT_USER, "Software\\Classes\\" + LOCK_PROGID + "\\shell\\open\\command") as k:
            cmd = w.QueryValueEx(k, "")[0]
    except OSError:
        return "none"
    return "ours" if cmd == lock_open_command() else "stale"


def set_lock_assoc(on, winreg_mod=None, notify=None):
    """Make .tbxlock files open with Toolbox (or stop doing so). Only ever touches the keys Toolbox made."""
    w = winreg_mod
    if w is None:
        if not IS_WIN:
            raise OSError("Opening .tbxlock files with a double-click only works on Windows.")
        import winreg as w
    keys = lock_assoc_keys()
    if on:
        for path, value in keys:
            with w.CreateKey(w.HKEY_CURRENT_USER, path) as k:
                w.SetValueEx(k, "", 0, w.REG_SZ, value)
    else:
        if lock_assoc_state(w) == "other":
            raise OSError("Another program has .tbxlock files, so Toolbox leaves them alone.")
        for path, _value in reversed(keys):
            try:
                w.DeleteKey(w.HKEY_CURRENT_USER, path)
            except OSError:
                pass
    (notify or _notify_assoc)()
    return lock_assoc_state(w) if on else "none"


# ------------------------------------------------------------------ desktop shortcut for one tool
SHORTCUT_ICONS = Path.home() / ".toolbox_shortcut_icons"      # kept apart from user data, so shortcuts keep their icon


def _ps_quote(text):
    return "'" + str(text).replace("'", "''") + "'"


def shortcut_file_name(name):
    """A tool's name made safe to use as a file name."""
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", str(name)).strip(" .")
    return (clean or "Toolbox tool")[:80]


def app_launch_parts():
    """(program, arguments) that start Toolbox: the .exe, or pythonw + main.py when running from source."""
    if getattr(sys, "frozen", False):
        return str(sys.executable), ""
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    main_py = Path(__file__).resolve().parent.parent / "main.py"
    return str(pythonw if pythonw.exists() else exe), f'"{main_py}"'


def shortcut_script(name, tool_id, icon_path=None):
    """The PowerShell that makes the .lnk on the desktop (the real Desktop folder, even when OneDrive moved it)."""
    target, args = app_launch_parts()
    full_args = (args + " " if args else "") + f'--open "{tool_id}"'
    workdir = str(Path(target).parent) if getattr(sys, "frozen", False) else str(Path(__file__).resolve().parent.parent)
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "$desktop = [Environment]::GetFolderPath('Desktop')",
        f"$lnk = Join-Path $desktop {_ps_quote(shortcut_file_name(name) + '.lnk')}",
        "$shell = New-Object -ComObject WScript.Shell",
        "$s = $shell.CreateShortcut($lnk)",
        f"$s.TargetPath = {_ps_quote(target)}",
        f"$s.Arguments = {_ps_quote(full_args)}",
        f"$s.WorkingDirectory = {_ps_quote(workdir)}",
        f"$s.Description = {_ps_quote('Open ' + str(name) + ' in Toolbox')}",
    ]
    if icon_path:
        lines.append(f"$s.IconLocation = {_ps_quote(str(icon_path) + ',0')}")
    lines += ["$s.Save()", "Write-Output $lnk"]
    return "\n".join(lines)


def save_shortcut_icon(image, name):
    """Write the tool's picture as a Windows .ico (for the shortcut). Returns its path, or None."""
    if image is None:
        return None
    try:
        SHORTCUT_ICONS.mkdir(parents=True, exist_ok=True)
        path = SHORTCUT_ICONS / (shortcut_file_name(name) + ".ico")
        image = image.convert("RGBA")
        if image.width != image.height:
            side = max(image.size)
            canvas = type(image).new("RGBA", (side, side), (0, 0, 0, 0))
            canvas.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
            image = canvas
        if image.width < 256:
            image = image.resize((256, 256))
        image.save(path, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
        return path
    except Exception:  # noqa: BLE001 - a shortcut without its own picture still works
        return None


def create_desktop_shortcut(name, tool_id, image=None):
    """Put a shortcut for one tool on the desktop. Returns (True, path of the shortcut) or (False, what went wrong).
    Double-clicking it starts Toolbox with `--open <tool id>` (or opens the tool in the copy that is already running)."""
    if not IS_WIN:
        return False, "Desktop shortcuts can only be made on Windows."
    icon = save_shortcut_icon(image, name)
    script = shortcut_script(name, tool_id, icon)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        done = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
            capture_output=True, text=True, timeout=30, creationflags=0x08000000)       # no console window
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"PowerShell could not be started ({e.__class__.__name__})."
    if done.returncode != 0:
        why = (done.stderr or done.stdout or "").strip().splitlines()
        return False, why[0][:200] if why else "PowerShell reported an error."
    lines = [ln for ln in done.stdout.strip().splitlines() if ln.strip()]
    return True, lines[-1].strip() if lines else ""


# ------------------------------------------------------------------ clear user data
KEEP_KEYS = ("settings", "updates", "killswitch")   # start-up / update choices are not "user data"


def wipe_user_data():
    """Delete saved names, pictures, backgrounds, favorites, colours and remembered tool settings."""
    keep = {k: v for k, v in load_config().items() if k in KEEP_KEYS}
    if isinstance(keep.get("settings"), dict):          # 18+ tools go back to hidden, like on a first start
        keep["settings"] = {k: v for k, v in keep["settings"].items() if k != "adult_content"}
    try:
        CONFIG_PATH.write_text(json.dumps(keep, indent=2), encoding="utf-8")
    except OSError:
        pass
    shutil.rmtree(DATA_DIR, ignore_errors=True)


def data_leftovers():
    return DATA_DIR.exists()

