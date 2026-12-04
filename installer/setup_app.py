"""Toolbox Setup + Uninstaller: a small windowed installer (no console window, no Python needed).

The same program does both jobs:
  "Toolbox Setup.exe"      - carries the program inside (payload.zip) and installs it
  "Uninstall Toolbox.exe"  - lives in the install folder and removes everything again
"""
import ctypes
import hashlib
import json
import os
import queue
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import zipfile
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from toolbox_app import i18n

try:
    from toolbox_app.about import VERSION
except Exception:  # noqa: BLE001
    VERSION = ""

APP = "Toolbox"
EXE = "Toolbox.exe"
UNINSTALLER = "Uninstall Toolbox.exe"
REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Toolbox"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"     # "start with Windows" (set inside Toolbox)
PORT = 47653                                                       # Toolbox listens here (see toolbox_app/system.py)
IS_WIN = sys.platform.startswith("win")
NO_WINDOW = 0x08000000 if IS_WIN else 0
DETACHED = 0x00000008 if IS_WIN else 0
BG, HEAD, ACCENT = "#f6f7f9", "#1f2330", "#3b5bdb"


class InstallError(Exception):
    pass


class Cancelled(Exception):
    pass


# ---------------------------------------------------------------- locations
def here():
    return Path(getattr(sys, "_MEIPASS", None) or Path(__file__).resolve().parent)


def find_resource(name):
    for base in (here(), here().parent / "build", Path.cwd() / "build"):
        if (base / name).is_file():
            return base / name
    return None


def program_files_dir():
    return os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles") or ""


def default_dir(all_users=False):
    if all_users and program_files_dir():
        return Path(program_files_dir()) / APP
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "Programs" / APP


def _known_folder(csidl):
    if IS_WIN:
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(0, csidl, 0, 0, buf) == 0 and buf.value:
            return Path(buf.value)
    return None


def desktop_dir(all_users=False):
    return _known_folder(0x0019 if all_users else 0x0010) or Path.home() / "Desktop"     # (common) desktop folder


def start_menu_dir(all_users=False):
    common = _known_folder(0x0017) if all_users else None                                # the shared Programs folder
    if common:
        return common
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def shortcut_paths(all_users=False):
    return {"desktop": desktop_dir(all_users) / f"{APP}.lnk", "startmenu": start_menu_dir(all_users) / f"{APP}.lnk"}


def user_data_paths():
    return [Path.home() / ".toolbox_config.json", Path.home() / ".toolbox_data"]


def users_root():
    return Path(os.environ.get("SystemDrive") or "C:") / "Users"


def all_user_data_paths():
    """The settings of every person who has a profile on this PC (what "delete the settings of all users" removes)."""
    paths = []
    try:
        for d in sorted(users_root().iterdir()):
            if d.is_dir() and d.name.lower() not in ("public", "default", "default user", "all users"):
                paths += [d / ".toolbox_config.json", d / ".toolbox_data"]
    except OSError:
        pass
    return paths


def same_path(a, b):
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def is_admin():
    """True when this program may write for every user (always True where there is no such thing as UAC)."""
    if not IS_WIN:
        return True
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


def relaunch_elevated(args):
    """Start this program again with administrator rights (Windows asks the person first). False if that didn't happen."""
    if not IS_WIN:
        return False
    if getattr(sys, "frozen", False):
        exe, params = sys.executable, subprocess.list2cmdline(args)
    else:
        exe, params = sys.executable, subprocess.list2cmdline([str(Path(__file__).resolve())] + list(args))
    try:
        return ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1) > 32
    except Exception:  # noqa: BLE001
        return False


def installed_scope(dest):
    """"all" when the Toolbox in `dest` is installed for every user of this PC, otherwise "user"."""
    if IS_WIN:
        import winreg
        for root, scope in ((winreg.HKEY_LOCAL_MACHINE, "all"), (winreg.HKEY_CURRENT_USER, "user")):
            try:
                with winreg.OpenKey(root, REG_PATH) as k:
                    if same_path(winreg.QueryValueEx(k, "InstallLocation")[0], dest):
                        return scope
            except OSError:
                continue
    pf = program_files_dir()
    return "all" if pf and Path(pf).resolve() in Path(dest).resolve().parents else "user"


def shared_install():
    """The folder of a Toolbox that is installed for all users on this PC (None when there is none)."""
    if not IS_WIN:
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, REG_PATH) as k:
            folder = Path(winreg.QueryValueEx(k, "InstallLocation")[0])
    except OSError:
        return None
    return folder if (folder / UNINSTALLER).is_file() else None


def saved_language():
    """The language chosen inside Toolbox (its saved settings), else the language of the PC."""
    try:
        cfg = json.loads((Path.home() / ".toolbox_config.json").read_text(encoding="utf-8"))
        code = cfg["settings"]["language"]
        if code in i18n.CODES:
            return code
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return i18n.system_language()


def remember_language(code):
    """A first install in another language than the PC's: Toolbox starts in it too (only when it has no settings yet)."""
    path = Path.home() / ".toolbox_config.json"
    if code == i18n.system_language() or path.exists():
        return
    try:
        path.write_text(json.dumps({"settings": {"language": code}}), encoding="utf-8")
    except OSError:
        pass


# ---------------------------------------------------------------- windows bits
def _ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def make_shortcut(lnk, target, workdir):
    if not IS_WIN:
        return
    Path(lnk).parent.mkdir(parents=True, exist_ok=True)
    cmd = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({_ps_quote(lnk)});"
           f"$s.TargetPath={_ps_quote(target)};$s.WorkingDirectory={_ps_quote(workdir)};"
           f"$s.IconLocation={_ps_quote(str(target) + ',0')};$s.Description='Toolbox';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                    "-WindowStyle", "Hidden", "-Command", cmd], creationflags=NO_WINDOW,
                   capture_output=True, timeout=60)


def refresh_icons():
    """Make Windows forget cached icons so the new Toolbox icon shows everywhere (taskbar, shortcuts, Explorer)."""
    if not IS_WIN:
        return
    try:
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)      # SHCNE_ASSOCCHANGED
    except Exception:  # noqa: BLE001
        pass
    try:
        subprocess.Popen(["ie4uinit.exe", "-show"], creationflags=NO_WINDOW, close_fds=True)
    except Exception:  # noqa: BLE001
        pass


def register_uninstall(dest, size_kb, all_users=False):
    if not IS_WIN:
        return
    import winreg
    root = winreg.HKEY_LOCAL_MACHINE if all_users else winreg.HKEY_CURRENT_USER
    with winreg.CreateKey(root, REG_PATH) as k:
        for name, val in (("DisplayName", APP), ("DisplayVersion", VERSION), ("Publisher", APP),
                          ("InstallLocation", str(dest)), ("DisplayIcon", str(Path(dest) / EXE)),
                          ("UninstallString", f'"{Path(dest) / UNINSTALLER}"')):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
        for name, val in (("NoModify", 1), ("NoRepair", 1), ("EstimatedSize", int(size_kb))):
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, val)


def _forget_autostart(root, subkey):
    import winreg
    try:
        with winreg.OpenKey(root, subkey, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, APP)
    except OSError:
        pass


def unregister_uninstall(all_users=False):
    if not IS_WIN:
        return
    import winreg
    try:
        winreg.DeleteKey(winreg.HKEY_LOCAL_MACHINE if all_users else winreg.HKEY_CURRENT_USER, REG_PATH)
    except OSError:
        pass
    _forget_autostart(winreg.HKEY_CURRENT_USER, RUN_KEY)           # also switch off "start with Windows"
    if all_users:                                                   # ... for everyone who is signed in right now
        try:
            i = 0
            while True:
                sid = winreg.EnumKey(winreg.HKEY_USERS, i)
                i += 1
                if not sid.endswith("_Classes"):
                    _forget_autostart(winreg.HKEY_USERS, sid + "\\" + RUN_KEY)
        except OSError:
            pass


def close_running_toolbox(wait=8.0):
    """If Toolbox is running (window or tray), ask it to quit so its files can be replaced/removed."""
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=1.0) as c:
            c.sendall(b"quit")
            c.settimeout(2.0)
            if c.recv(8) != b"ok":
                return
    except OSError:
        return                                                      # not running
    end = time.time() + wait
    while time.time() < end:                                        # wait until it has really let go
        try:
            socket.create_connection(("127.0.0.1", PORT), timeout=0.3).close()
        except OSError:
            time.sleep(0.5)                                         # port closed: the program is gone
            return
        time.sleep(0.25)


# ---------------------------------------------------------------- the real work
MANIFEST = "install_manifest.txt"
HASHES = "install_hashes.json"                      # what Repair compares the installed files with


def _prune_dirs(dest, rel_paths):
    """Remove the (now empty) folders that held these files, deepest first, then dest itself."""
    dirs = set()
    for rel in rel_paths:
        parent = Path(rel).parent
        while str(parent) not in ("", "."):
            dirs.add(parent)
            parent = parent.parent
    for d in sorted(dirs, key=lambda x: len(x.parts), reverse=True):
        try:
            (Path(dest) / d).rmdir()
        except OSError:
            pass
    try:
        Path(dest).rmdir()
    except OSError:
        pass


def remove_installed(dest):
    """Delete only what Setup put there (listed in the manifest) - never the whole folder blindly."""
    dest = Path(dest)
    manifest = dest / MANIFEST
    if manifest.is_file():
        rels = [ln.strip() for ln in manifest.read_text(encoding="utf-8").splitlines() if ln.strip()]
    else:                                              # no manifest (very old / damaged install)
        rels = [n for n in (EXE, UNINSTALLER, "_internal") if (dest / n).exists()]
    root = dest.resolve()
    for rel in rels:
        target = (dest / rel).resolve()
        if root not in target.parents:
            continue
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()
    if manifest.exists():
        manifest.unlink()
    _prune_dirs(dest, rels)


DELTA = "delta.json"                                # in the payload of an update file (see installer/make_payload.py)


def read_delta(payload):
    """The delta.json of an update payload, or None for a full payload."""
    if payload is None:
        return None
    try:
        with zipfile.ZipFile(payload) as z:
            if DELTA not in z.namelist():
                return None
            data = json.loads(z.read(DELTA).decode("utf-8"))
        return data if isinstance(data.get("files"), dict) else None
    except (OSError, ValueError, zipfile.BadZipFile):
        return None


def find_installation():
    """Where Toolbox is installed (for an update file that was double-clicked): the per-user or the all-users folder."""
    for all_users in (False, True):
        d = default_dir(all_users)
        if (d / MANIFEST).is_file() and (d / EXE).is_file():
            return d
    return None


def delta_problem(payload, delta, dest):
    """Why this update file cannot be applied to what is installed in `dest` (None when it can). The files the update
    does not carry must already be installed exactly as they were when the update was made."""
    dest = Path(dest)
    try:
        old = json.loads((dest / HASHES).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "This copy of Toolbox cannot be updated with the small update file."
    with zipfile.ZipFile(payload) as z:
        carried = set(z.namelist())
    wrong = [rel for rel, (size, sha) in delta["files"].items()
             if rel not in carried and (old.get(rel) or [None, None])[1] != sha]
    if wrong:
        return (f"This small update is meant for Toolbox {delta.get('from', '?')}, but the installed copy is different "
                f"({len(wrong)} files do not match). Use the full Toolbox Setup.exe instead.")
    return None


def do_update_delta(payload, delta, dest, want_desktop, want_start, progress, status, stop, all_users=False):
    """Apply an update file: write the changed files next to their old versions, swap them in, remove files the new
    version no longer has. Nothing is touched until the check passes and every new file was written."""
    dest = Path(dest)
    status("Preparing...")
    problem = delta_problem(payload, delta, dest)
    if problem:
        raise InstallError(problem)
    close_running_toolbox()
    root = dest.resolve()
    try:
        old_hashes = json.loads((dest / HASHES).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old_hashes = {}
    old_rels = []
    if (dest / MANIFEST).is_file():
        old_rels = [ln.strip() for ln in (dest / MANIFEST).read_text(encoding="utf-8").splitlines() if ln.strip()]
    staged = []                                                   # (temporary file, final file, relative path)
    hashes = {rel: old_hashes[rel] for rel in delta["files"] if rel in old_hashes}
    try:
        with zipfile.ZipFile(payload) as z:
            infos = [i for i in z.infolist() if not i.is_dir() and i.filename != DELTA]
            total = sum(i.file_size for i in infos) or 1
            try:
                free = shutil.disk_usage(dest).free
            except OSError:
                free = None
            if free is not None and free < total + (100 << 20):
                raise InstallError(f"Not enough free disk space: the update needs about {total / 1e6 + 100:.0f} MB "
                                   f"but only {free / 1e6:.0f} MB is free on that drive.")
            done = 0
            for info in infos:
                if stop():
                    raise Cancelled()
                final = (dest / info.filename).resolve()
                if root not in final.parents:
                    continue
                final.parent.mkdir(parents=True, exist_ok=True)
                temp = final.with_name(final.name + ".tbnew")
                digest = hashlib.sha256()
                staged.append((temp, final, final.relative_to(root).as_posix()))
                with z.open(info) as src, open(temp, "wb") as out:
                    while True:
                        chunk = src.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                        digest.update(chunk)
                        done += len(chunk)
                        progress(done / total * 0.85)
                hashes[staged[-1][2]] = [temp.stat().st_size, digest.hexdigest()]
                status(f"Copying files... {int(done / total * 100)}%")
        for rel, (size, sha) in delta["files"].items():           # what was written must be what the update promised
            if rel in hashes and hashes[rel][1] != sha:
                raise InstallError("The update file is damaged (a file does not match its checksum). Download it again.")
        status("Replacing files...")
        for temp, final, rel in staged:
            for attempt in range(20):
                try:
                    os.replace(temp, final)
                    break
                except OSError:
                    if attempt == 19:
                        raise InstallError("Toolbox seems to be running. Close it and try again.") from None
                    time.sleep(0.5)
        progress(0.9)
        gone = [rel for rel in old_rels if rel not in delta["files"] and rel not in (HASHES, MANIFEST)]
        for rel in gone:
            target = (dest / rel).resolve()
            if root in target.parents:
                try:
                    shutil.rmtree(target) if target.is_dir() else target.unlink()
                except OSError:
                    pass
        _prune_dirs_keep(dest, gone)
        (dest / HASHES).write_text(json.dumps(hashes), encoding="utf-8")
        rels = list(delta["files"]) + [HASHES]
        (dest / MANIFEST).write_text("\n".join(rels + [MANIFEST]), encoding="utf-8")
        status("Creating shortcuts...")
        progress(0.93)
        paths = shortcut_paths(True) if all_users else shortcut_paths()
        if want_desktop:
            make_shortcut(paths["desktop"], dest / EXE, dest)
        if want_start:
            make_shortcut(paths["startmenu"], dest / EXE, dest)
        progress(0.97)
        size_kb = sum(v[0] for v in delta["files"].values()) / 1024
        register_uninstall(dest, size_kb, True) if all_users else register_uninstall(dest, size_kb)
        refresh_icons()
        progress(1.0)
        status("Done.")
    except (Cancelled, OSError, zipfile.BadZipFile, InstallError) as e:
        for temp, _final, _rel in staged:
            try:
                temp.unlink()
            except OSError:
                pass
        if isinstance(e, (Cancelled, InstallError)):
            raise
        raise InstallError(f"Updating failed: {e}") from None


def _prune_dirs_keep(dest, rel_paths):
    """Remove the folders that became empty after files were deleted (never the install folder itself)."""
    dirs = set()
    for rel in rel_paths:
        parent = Path(rel).parent
        while str(parent) not in ("", "."):
            dirs.add(parent)
            parent = parent.parent
    for d in sorted(dirs, key=lambda x: len(x.parts), reverse=True):
        try:
            (Path(dest) / d).rmdir()
        except OSError:
            pass


def do_install(payload, dest, want_desktop, want_start, progress, status, stop, all_users=False):
    delta = read_delta(payload)
    if delta:
        return do_update_delta(payload, delta, dest, want_desktop, want_start, progress, status, stop, all_users)
    dest = Path(dest)
    status("Preparing...")
    close_running_toolbox()
    if (dest / EXE).exists() or (dest / MANIFEST).exists():    # upgrading: clear the old program files
        for attempt in range(20):                              # the old copy may still be shutting down
            try:
                remove_installed(dest)
                break
            except OSError:
                if attempt == 19 or stop():
                    raise InstallError("Toolbox seems to be running. Close it and try again.") from None
                status("Waiting for Toolbox to close...")
                time.sleep(0.5)
    try:
        dest.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise InstallError(f"Can't create that folder: {e}") from None
    root = dest.resolve()
    written = []
    hashes = {}
    try:
        with zipfile.ZipFile(payload) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
            total = sum(i.file_size for i in infos) or 1
            try:
                free = shutil.disk_usage(dest).free
            except OSError:
                free = None
            if free is not None and free < total + (200 << 20):
                raise InstallError(f"Not enough free disk space: Toolbox needs about {total / 1e6 + 200:.0f} MB "
                                   f"but only {free / 1e6:.0f} MB is free on that drive.")
            done = 0
            for info in infos:
                if stop():
                    raise Cancelled()
                target = (dest / info.filename).resolve()
                if root not in target.parents:
                    continue                          # never write outside the install folder
                target.parent.mkdir(parents=True, exist_ok=True)
                written.append(target.relative_to(root).as_posix())
                digest = hashlib.sha256()
                with z.open(info) as src, open(target, "wb") as out:
                    while True:
                        chunk = src.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                        digest.update(chunk)
                        done += len(chunk)
                        progress(done / total * 0.9)
                hashes[written[-1]] = [target.stat().st_size, digest.hexdigest()]
                status(f"Copying files... {int(done / total * 100)}%")
        (dest / HASHES).write_text(json.dumps(hashes), encoding="utf-8")
        written.append(HASHES)
        (dest / MANIFEST).write_text("\n".join(written + [MANIFEST]), encoding="utf-8")
        status("Creating shortcuts...")
        progress(0.93)
        paths = shortcut_paths(True) if all_users else shortcut_paths()
        if want_desktop:
            make_shortcut(paths["desktop"], dest / EXE, dest)
        if want_start:
            make_shortcut(paths["startmenu"], dest / EXE, dest)
        status("Finishing up...")
        progress(0.97)
        if all_users:
            register_uninstall(dest, total / 1024, True)
        else:
            register_uninstall(dest, total / 1024)
        refresh_icons()
        progress(1.0)
        status("Done.")
    except (Cancelled, OSError, zipfile.BadZipFile) as e:
        for rel in written + [MANIFEST]:
            try:
                (dest / rel).unlink()
            except OSError:
                pass
        _prune_dirs(dest, written)
        if isinstance(e, Cancelled):
            raise
        raise InstallError(f"Installing failed: {e}") from None


def do_uninstall(dest, remove_data, status, all_users=False, all_data=False):
    dest = Path(dest)
    status("Closing Toolbox if it is running...")
    close_running_toolbox()
    status("Removing shortcuts...")
    shortcuts = list(shortcut_paths().values()) + (list(shortcut_paths(True).values()) if all_users else [])
    for p in shortcuts:
        try:
            p.unlink()
        except OSError:
            pass
    status("Removing registry entry...")
    if all_users:
        unregister_uninstall(True)
    else:
        unregister_uninstall()
    if remove_data:
        status("Removing your settings...")
        for p in (all_user_data_paths() if all_users and all_data else user_data_paths()):
            try:
                shutil.rmtree(p) if p.is_dir() else p.unlink()
            except OSError:
                pass
    status("Removing program files...")
    try:
        remove_installed(dest)
    except OSError:
        return False
    return not (dest / EXE).exists()


# ---------------------------------------------------------------- window plumbing
class Window(tk.Tk):
    def __init__(self, title, width=540, height=380):
        super().__init__()
        i18n.install()                                             # every text below goes through the language table
        self.title(title)
        self.configure(bg=BG)
        self.resizable(False, False)
        ico = find_resource("toolbox.ico")
        if ico and IS_WIN:
            try:
                self.iconbitmap(str(ico))
            except tk.TclError:
                pass
        self.update_idletasks()
        x = (self.winfo_screenwidth() - width) // 2
        y = (self.winfo_screenheight() - height) // 3
        self.geometry(f"{width}x{height}+{x}+{y}")
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Setup.Horizontal.TProgressbar", troughcolor="#dfe3ea", background=ACCENT,
                        bordercolor="#dfe3ea", lightcolor=ACCENT, darkcolor=ACCENT, thickness=18)
        head = tk.Frame(self, bg=HEAD)
        head.pack(fill="x")
        tk.Label(head, text=title, bg=HEAD, fg="white", font=("Segoe UI", 16, "bold"),
                 anchor="w").pack(fill="x", padx=22, pady=(16, 2))
        self.subtitle = tk.Label(head, text="", bg=HEAD, fg="#b7bfd6", font=("Segoe UI", 10), anchor="w")
        self.subtitle.pack(fill="x", padx=22, pady=(0, 14))
        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill="both", expand=True, padx=22, pady=16)
        self.q = queue.Queue()

    def clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def label(self, text, **kw):
        kw.setdefault("font", ("Segoe UI", 10))
        kw.setdefault("fg", "#1f2328")
        return tk.Label(self.body, text=text, bg=BG, anchor="w", justify="left", wraplength=490, **kw)

    def button(self, parent, text, command, primary=False, width=12):
        return tk.Button(parent, text=text, command=command, width=width, relief="flat", cursor="hand2",
                         bg=ACCENT if primary else "#e3e6eb", fg="white" if primary else "#1f2328",
                         activebackground="#2f4ac0" if primary else "#d5d9e0",
                         activeforeground="white" if primary else "#1f2328",
                         font=("Segoe UI", 10, "bold" if primary else "normal"), pady=5)

    def pump(self, handler):
        try:
            while True:
                handler(*self.q.get_nowait())
        except queue.Empty:
            pass
        self.after(60, lambda: self.pump(handler))


# ---------------------------------------------------------------- installer UI
class Installer(Window):
    def __init__(self, update_dest=None, preset=None):
        """`update_dest`: Toolbox started us to update itself. `preset`: the elevated second run of a normal install
        (the choices were already made in the first window, so it goes straight to work)."""
        self.update_dest = update_dest
        self.preset = preset
        i18n.set_language((preset or {}).get("lang") or (saved_language() if update_dest else i18n.system_language()))
        super().__init__(f"{APP} Setup", height=440 if not (update_dest or preset) else 240)
        self.payload = find_resource("payload.zip")
        self.stop = threading.Event()
        self.subtitle.config(text=f"Version {VERSION}" if VERSION else "")
        self.all_users = False
        self.dir_var = tk.StringVar(value=str(default_dir()))
        self.desktop_var = tk.BooleanVar(value=True)
        self.start_var = tk.BooleanVar(value=True)
        self.launch_var = tk.BooleanVar(value=True)
        self.all_var = tk.BooleanVar(value=False)
        self.lang_var = tk.StringVar(value=i18n.name_of(i18n.language()))
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.pump(self.handle)
        if update_dest:
            self.all_users = installed_scope(update_dest) == "all"
            self.dir_var.set(str(update_dest))
            paths = shortcut_paths(True) if self.all_users else shortcut_paths()     # keep exactly the shortcuts that exist now
            self.desktop_var.set(paths["desktop"].exists())
            self.start_var.set(paths["startmenu"].exists())
            self.subtitle.config(text=f"Updating to version {VERSION}" if VERSION else "Updating")
            self.start()
        elif preset:
            self.all_users = bool(preset.get("all_users"))
            self.dir_var.set(preset["dir"])
            self.desktop_var.set(bool(preset.get("desktop")))
            self.start_var.set(bool(preset.get("start")))
            self.start()
        else:
            self.show_options()

    def show_options(self):
        self.clear()
        self.label("This will install Toolbox on your computer. You don't need Python or anything "
                   "else - everything is included.").pack(fill="x")
        self.label("Install to:", font=("Segoe UI", 10, "bold")).pack(fill="x", pady=(14, 2))
        row = tk.Frame(self.body, bg=BG)
        row.pack(fill="x")
        tk.Entry(row, textvariable=self.dir_var, font=("Segoe UI", 10), relief="solid", bd=1).pack(
            side="left", fill="x", expand=True, ipady=3)
        self.button(row, "Browse...", self.browse, width=10).pack(side="left", padx=(8, 0))
        for text, var in (("Create a desktop shortcut", self.desktop_var),
                          ("Add to the Start menu", self.start_var)):
            tk.Checkbutton(self.body, text=text, variable=var, bg=BG, activebackground=BG,
                           font=("Segoe UI", 10), anchor="w").pack(fill="x", pady=(8, 0))
        tk.Checkbutton(self.body, text="Install for all users on this PC", variable=self.all_var, bg=BG,
                       activebackground=BG, font=("Segoe UI", 10), anchor="w",
                       command=self.scope_changed).pack(fill="x", pady=(8, 0))
        self.label("Everyone who uses this PC gets Toolbox, in the Program Files folder. Windows asks for "
                   "administrator permission.", fg="#6a7080", font=("Segoe UI", 9)).pack(fill="x", padx=(24, 0))
        lang = tk.Frame(self.body, bg=BG)
        lang.pack(fill="x", pady=(12, 0))
        self.label_in(lang, "Language:").pack(side="left")
        box = ttk.Combobox(lang, textvariable=self.lang_var, values=[n for _c, n, _r in i18n.LANGUAGES],
                           state="readonly", width=22)
        box.pack(side="left", padx=(8, 0))
        box.bind("<<ComboboxSelected>>", lambda e: self.set_language(i18n.code_for(self.lang_var.get())))
        if self.payload is None:
            self.label("This installer is missing its program files (payload.zip).",
                       fg="#b42318").pack(fill="x", pady=(10, 0))
        bar = tk.Frame(self.body, bg=BG)
        bar.pack(side="bottom", fill="x")
        self.install_btn = self.button(bar, "Install", self.start, primary=True)
        self.install_btn.pack(side="right")
        if self.payload is None:
            self.install_btn.config(state="disabled")
        self.button(bar, "Cancel", self.on_close).pack(side="right", padx=8)

    def label_in(self, parent, text, **kw):
        kw.setdefault("font", ("Segoe UI", 10))
        return tk.Label(parent, text=text, bg=BG, fg="#1f2328", anchor="w", **kw)

    def set_language(self, code):
        i18n.set_language(code)
        i18n.retranslate(self)                                   # the header and the version line
        self.show_options()

    def scope_changed(self):
        """Switching "all users" moves the suggested folder between Program Files and the person's own folder (a folder
        they chose themselves stays)."""
        now = self.all_var.get()
        if same_path(self.dir_var.get(), default_dir(not now)):
            self.dir_var.set(str(default_dir(now)))

    def browse(self):
        folder = filedialog.askdirectory(parent=self, title=i18n.t("Choose where to install Toolbox"),
                                         initialdir=str(Path(self.dir_var.get()).parent))
        if folder:
            p = Path(folder)
            self.dir_var.set(str(p if p.name.lower() == APP.lower() else p / APP))

    def start(self):
        dest = self.dir_var.get().strip()
        if not dest:
            return
        all_users = self.all_users if (self.update_dest or self.preset) else self.all_var.get()
        if all_users and not is_admin():                         # writing to Program Files and HKLM needs the person's OK
            if not self.elevate(dest):
                messagebox.showwarning("Toolbox Setup", "Administrator permission was not given, so nothing was "
                                       "installed. Choose \"Install for all users\" again, or untick it to install "
                                       "just for you.", parent=self)
            return
        self.all_users = all_users
        self.clear()
        self.label("Updating Toolbox..." if self.update_dest else "Installing Toolbox...",
                   font=("Segoe UI", 12, "bold")).pack(fill="x", pady=(10, 8))
        self.bar = ttk.Progressbar(self.body, style="Setup.Horizontal.TProgressbar", maximum=100)
        self.bar.pack(fill="x", pady=(0, 8))
        self.status = self.label("Starting...")
        self.status.pack(fill="x")
        self.cancel_btn = self.button(self.body, "Cancel", self.on_close)
        self.cancel_btn.pack(side="bottom", anchor="e")
        self.working = True
        threading.Thread(target=self.worker, args=(dest, self.desktop_var.get(), self.start_var.get(), all_users),
                         daemon=True).start()

    def elevate(self, dest):
        """Run this install again with administrator rights and close this window (that run does the work)."""
        if self.update_dest:
            args = ["--update", dest]
        else:
            args = ["--install-run", "--all-users", "--dir", dest, "--desktop", str(int(self.desktop_var.get())),
                    "--start", str(int(self.start_var.get())), "--lang", i18n.language()]
        if relaunch_elevated(args):
            self.destroy()
            return True
        return False

    def worker(self, dest, want_desktop, want_start, all_users=False):
        try:
            if all_users:
                do_install(self.payload, dest, want_desktop, want_start, lambda f: self.q.put(("progress", f)),
                           lambda t: self.q.put(("status", t)), self.stop.is_set, all_users=True)
            else:
                do_install(self.payload, dest, want_desktop, want_start, lambda f: self.q.put(("progress", f)),
                           lambda t: self.q.put(("status", t)), self.stop.is_set)
            if not self.update_dest:
                remember_language(i18n.language())
            self.q.put(("done", dest))
        except Cancelled:
            self.q.put(("cancelled",))
        except InstallError as e:
            self.q.put(("error", str(e)))
        except Exception as e:  # noqa: BLE001
            self.q.put(("error", f"Something went wrong: {e}"))

    def handle(self, kind, *args):
        if kind == "progress":
            self.bar["value"] = args[0] * 100
        elif kind == "status":
            self.status.config(text=args[0])
        elif kind == "done":
            self.working = False
            if self.update_dest:
                self.finish(args[0])                            # no questions: restart the updated Toolbox
            else:
                self.show_done(args[0])
        elif kind == "error":
            self.working = False
            messagebox.showerror("Toolbox Setup", args[0], parent=self)
            if self.update_dest:
                self.finish(self.update_dest)                   # try to reopen whatever is still installed
            else:
                self.show_options()
        elif kind == "cancelled":
            self.destroy()

    def show_done(self, dest):
        self.clear()
        self.subtitle.config(text="Installed")
        self.label("Toolbox is installed.", font=("Segoe UI", 12, "bold")).pack(fill="x", pady=(10, 4))
        self.label(f"Location: {dest}").pack(fill="x")
        tk.Checkbutton(self.body, text="Start Toolbox now", variable=self.launch_var, bg=BG,
                       activebackground=BG, font=("Segoe UI", 10), anchor="w").pack(fill="x", pady=(16, 0))
        self.button(self.body, "Finish", lambda: self.finish(dest), primary=True).pack(side="bottom", anchor="e")
        self.protocol("WM_DELETE_WINDOW", lambda: self.finish(dest))

    def finish(self, dest):
        if self.launch_var.get() and (Path(dest) / EXE).exists():
            try:
                if IS_WIN and is_admin():                       # don't hand Toolbox administrator rights: Explorer starts it as the person
                    subprocess.Popen(["explorer.exe", str(Path(dest) / EXE)], creationflags=NO_WINDOW, close_fds=True)
                else:
                    subprocess.Popen([str(Path(dest) / EXE)], cwd=dest, creationflags=DETACHED | NO_WINDOW,
                                     close_fds=True)
            except OSError:
                pass
        self.destroy()

    def on_close(self):
        if getattr(self, "working", False):
            if messagebox.askyesno("Toolbox Setup", "Stop the installation?", parent=self):
                self.stop.set()
            return
        self.destroy()


# ---------------------------------------------------------------- uninstaller UI
class Remover(Window):
    def __init__(self, dest, remove_data, all_users=False, all_data=False):
        i18n.set_language(saved_language())
        super().__init__(f"Uninstall {APP}", height=240)
        self.dest, self.remove_data, self.all_users, self.all_data = dest, remove_data, all_users, all_data
        self.label("Removing Toolbox...", font=("Segoe UI", 12, "bold")).pack(fill="x", pady=(6, 8))
        self.bar = ttk.Progressbar(self.body, style="Setup.Horizontal.TProgressbar", mode="indeterminate")
        self.bar.pack(fill="x", pady=(0, 8))
        self.bar.start(12)
        self.status = self.label("Starting...")
        self.status.pack(fill="x")
        self.protocol("WM_DELETE_WINDOW", lambda: None)
        threading.Thread(target=self.worker, daemon=True).start()
        self.pump(self.handle)

    def worker(self):
        if self.all_users:
            ok = do_uninstall(self.dest, self.remove_data, lambda t: self.q.put(("status", t)), True, self.all_data)
        else:
            ok = do_uninstall(self.dest, self.remove_data, lambda t: self.q.put(("status", t)))
        self.q.put(("done", ok))

    def handle(self, kind, *args):
        if kind == "status":
            self.status.config(text=args[0])
        elif kind == "done":
            self.bar.stop()
            if args[0]:
                messagebox.showinfo("Uninstall Toolbox", "Toolbox has been removed.", parent=self)
            else:
                messagebox.showwarning("Uninstall Toolbox", "Some files couldn't be removed "
                                       "(is Toolbox still running?). Close it and delete the folder:\n"
                                       f"{self.dest}", parent=self)
            self.destroy()


UNINSTALL_GUARD = "Local\\ToolboxUninstaller"       # name of the "an uninstaller is running" marker
UNINSTALL_GUARD_PORT = 47654                        # same idea on systems without Windows mutexes
_guard_handle = None


def acquire_uninstall_guard(wait=0.0):
    """True if no other uninstaller is running (and we now hold the marker), False if one is.
    `wait` keeps trying for that many seconds - used by the second stage, which starts
    just as the first stage (that held the marker) is exiting."""
    global _guard_handle
    deadline = time.time() + wait
    while True:
        if IS_WIN:
            kernel32 = ctypes.windll.kernel32
            kernel32.SetLastError(0)
            kernel32.CreateMutexW.restype = ctypes.c_void_p
            handle = kernel32.CreateMutexW(None, False, UNINSTALL_GUARD)
            if handle and kernel32.GetLastError() != 183:          # 183 = ERROR_ALREADY_EXISTS
                _guard_handle = handle
                return True
            if handle:
                kernel32.CloseHandle(ctypes.c_void_p(handle))
        else:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                sock.bind(("127.0.0.1", UNINSTALL_GUARD_PORT))
                sock.listen(1)
                _guard_handle = sock
                return True
            except OSError:
                sock.close()
        if time.time() >= deadline:
            return False
        time.sleep(0.2)


def release_uninstall_guard():
    global _guard_handle
    handle, _guard_handle = _guard_handle, None
    if handle is None:
        return
    if IS_WIN:
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(handle))
    else:
        handle.close()


def focus_other_uninstaller():
    """Bring the already-running uninstaller's window to the front (best effort)."""
    if not IS_WIN:
        return
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, i18n.t(f"Uninstall {APP}"))
        if hwnd:
            user32.ShowWindow(hwnd, 9)                    # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
    except Exception:  # noqa: BLE001
        pass


def export_settings_copy(parent):
    """Save a copy of the person's settings as a Toolbox backup (the same file Settings > Your data > Backup makes, so
    Toolbox on the other PC can import it). Returns the saved path, "" when they chose not to save one, or None when
    saving failed / was cancelled and they should not lose their data."""
    try:
        from toolbox_app import backup
    except Exception:  # noqa: BLE001 - this uninstaller has no backup code: say so instead of deleting blindly
        messagebox.showwarning("Uninstall Toolbox", "A settings backup can't be made from here. Open Toolbox and use "
                               "Settings > Your data > Backup first, then uninstall again.", parent=parent)
        return None
    start = Path.home() / "Desktop"
    target = filedialog.asksaveasfilename(
        parent=parent, title=i18n.t("Save a copy of your Toolbox settings"), defaultextension=".zip",
        initialdir=str(start if start.exists() else Path.home()), initialfile=backup.default_name(),
        filetypes=[(i18n.t("Toolbox backup"), "*.zip")])
    if not target:
        return ""
    try:
        backup.export_backup(target, include_secrets=True, include_sounds=True)
    except Exception as e:  # noqa: BLE001 - BackupError or anything else: never delete after a failed save
        messagebox.showwarning("Uninstall Toolbox", f"The copy could not be saved:\n{e}", parent=parent)
        return None
    messagebox.showinfo("Uninstall Toolbox", f"Your settings were saved to:\n{target}\n\nOn the other PC open Toolbox "
                        "and use Settings > Your data > Backup > Import. The file also holds your keys and tokens, "
                        "so keep it private.", parent=parent)
    return target


def uninstall_choices(parent, scope="user", info=None, shared=None):
    """The questions of the uninstaller. Returns (go_on, delete_data). Keeping the data is the highlighted (default)
    answer, so a stray Enter never deletes anything; when a person wants their data deleted they are first offered
    a copy of their settings for a move to another PC.
    `scope` is "all" for a Toolbox installed for every user: then the first question says so and, when the settings are
    deleted, it is asked whether those of every user go. `shared` is the folder of an all-users Toolbox found next to a
    personal one (asked about, since removing it needs administrator permission). The extra answers go into `info`
    ("all_data", "remove_shared")."""
    info = info if info is not None else {}
    question = ("Remove Toolbox for all users on this PC?" if scope == "all" else "Remove Toolbox from this computer?")
    if not messagebox.askyesno("Uninstall Toolbox", question, parent=parent):
        return False, False
    if shared is not None and scope != "all":
        info["remove_shared"] = messagebox.askyesno(
            "Uninstall Toolbox", "Toolbox is also installed for all users on this PC. Remove that copy too?\n\n"
            "(Windows asks for administrator permission.)", parent=parent, default="no")
    delete = messagebox.askyesno("Uninstall Toolbox", "Also delete your Toolbox settings and saved menu pictures?\n\n"
                                 "(Choose No to keep them in case you reinstall.)", parent=parent, default="no")
    if not delete:
        return True, False
    if scope == "all":
        info["all_data"] = messagebox.askyesno(
            "Uninstall Toolbox", "Delete the settings of every user on this PC, not only yours?", parent=parent,
            default="no")
    if messagebox.askyesno("Uninstall Toolbox", "Do you want to save a copy of your settings first, so you can use "
                           "them on a different PC?", parent=parent, default="yes"):
        saved = export_settings_copy(parent)
        if saved is None:
            info["all_data"] = False
            return True, False                      # the copy failed: keep the data rather than lose it
        if saved == "":                             # they cancelled the save box: confirm before deleting everything
            if not messagebox.askyesno("Uninstall Toolbox", "No copy was saved. Delete your settings anyway?",
                                       parent=parent, default="no"):
                info["all_data"] = False
                return True, False
    return True, True


def start_uninstall():
    """Run from the install folder: ask, then continue from a temp copy (an exe can't delete itself)."""
    dest = Path(sys.executable).resolve().parent
    scope = installed_scope(dest)
    if scope == "all" and not is_admin():                   # removing it for everyone needs administrator rights
        i18n.set_language(saved_language())
        if not relaunch_elevated(["--uninstall"]):
            root = tk.Tk()
            root.withdraw()
            i18n.install()
            messagebox.showwarning("Uninstall Toolbox", "Administrator permission was not given, so Toolbox was not "
                                   "removed.", parent=root)
            root.destroy()
        return
    if not acquire_uninstall_guard():                       # another uninstaller is already open: just close this one
        focus_other_uninstaller()
        return
    i18n.set_language(saved_language())
    root = tk.Tk()
    i18n.install()
    root.withdraw()
    info = {}
    shared = shared_install() if scope == "user" else None
    if shared is not None and same_path(shared, dest):
        shared = None
    go_on, data = uninstall_choices(root, scope, info, shared)
    if not go_on:
        release_uninstall_guard()
        return
    root.destroy()
    tmp = Path(tempfile.mkdtemp(prefix="toolbox_uninstall_")) / "uninstall_run.exe"
    shutil.copy2(sys.executable, tmp)
    args = [str(tmp), "--uninstall-run", str(dest)] + (["--data"] if data else [])
    if scope == "all":
        args.append("--all-users")
        if info.get("all_data"):
            args.append("--all-data")
    if info.get("remove_shared"):
        args += ["--also", str(shared)]
    release_uninstall_guard()                               # hand over to the second stage
    subprocess.Popen(args, creationflags=DETACHED | NO_WINDOW, close_fds=True)


def run_uninstall(dest, remove_data, all_users=False, all_data=False, also=None):
    if not acquire_uninstall_guard(wait=6.0):               # a different uninstaller is already removing Toolbox
        return
    Remover(Path(dest), remove_data, all_users, all_data).mainloop()
    release_uninstall_guard()
    if also and IS_WIN:                                      # the all-users copy has its own uninstaller (it asks for admin rights)
        try:
            ctypes.windll.shell32.ShellExecuteW(None, "runas", str(Path(also) / UNINSTALLER), "--uninstall", None, 1)
        except Exception:  # noqa: BLE001
            pass
    if IS_WIN:                                                   # delete this temp copy once we've exited
        me = Path(sys.executable)
        subprocess.Popen(f'cmd /c ping -n 3 127.0.0.1 >nul & del /f /q "{me}" & rmdir "{me.parent}"',
                         creationflags=NO_WINDOW | DETACHED, close_fds=True, shell=True)


def silent_install(dest, payload=None):
    """Install (or update) without any window. Returns the exit code: 0 = done, 1 = failed (the reason is printed)."""
    payload = payload or find_resource("payload.zip")
    if payload is None:
        print("This installer is missing its program files (payload.zip).")
        return 1
    try:
        do_install(payload, dest, False, False, lambda f: None, lambda t: None, lambda: False)
    except (InstallError, Cancelled) as e:
        print(f"Install failed: {e}")
        return 1
    print(f"Installed to {dest}")
    return 0


def _option(argv, name):
    return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--uninstall-run" in argv:
        i = argv.index("--uninstall-run")
        run_uninstall(argv[i + 1], "--data" in argv, "--all-users" in argv, "--all-data" in argv, _option(argv, "--also"))
    elif "--install-run" in argv:                                # the administrator run of "install for all users"
        Installer(preset={"all_users": "--all-users" in argv, "dir": _option(argv, "--dir") or str(default_dir(True)),
                          "desktop": _option(argv, "--desktop") != "0", "start": _option(argv, "--start") != "0",
                          "lang": _option(argv, "--lang")}).mainloop()
    elif "--update" in argv and argv.index("--update") + 1 < len(argv):
        dest = _option(argv, "--update")
        if installed_scope(dest) == "all" and not is_admin() and relaunch_elevated(["--update", dest]):
            return                                               # the administrator copy does the update
        Installer(update_dest=dest).mainloop()
    elif "--silent" in argv:                                     # no window: for the automatic test on GitHub
        sys.exit(silent_install(_option(argv, "--dir") or str(default_dir())))
    elif "--uninstall" in argv or "uninstall" in Path(sys.executable).stem.lower():
        start_uninstall()
    elif read_delta(find_resource("payload.zip")) is not None:   # an update file that was double-clicked
        dest = find_installation()
        if dest is None:
            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo("Toolbox update", "This is a small update file for Toolbox, but Toolbox is not "
                                "installed on this PC. Use Toolbox Setup.exe for a fresh install.")
            return
        if installed_scope(dest) == "all" and not is_admin() and relaunch_elevated(["--update", str(dest)]):
            return
        Installer(update_dest=str(dest)).mainloop()
    else:
        Installer().mainloop()


if __name__ == "__main__":
    main()
